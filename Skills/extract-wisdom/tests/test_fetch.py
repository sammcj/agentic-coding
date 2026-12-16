"""Tests for the fetch command's article extraction (no network)."""

import argparse
import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_spec = importlib.util.spec_from_file_location(
    "wisdom", Path(__file__).resolve().parent.parent / "scripts" / "wisdom.py"
)
assert _spec and _spec.loader
wisdom = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wisdom)

URL = "https://example.com/post/"
PARAGRAPH = (
    "<p>The cache stores compiled artifacts on three nodes, and a read succeeds when any one of "
    "them responds, so the service stays available while a node restarts for maintenance.</p>"
)
# GitHub-style footnotes: short entries that each end in a return-arrow link back to the text.
FOOTNOTES = """
<section data-footnotes class="footnotes"><h2 class="sr-only">Footnotes</h2><ol>
<li id="fn-1"><p>See the earlier post. <a href="#fnref-1" data-footnote-backref>&#8617;</a></p></li>
<li id="fn-2"><p>The example article is synthetic. <a href="#fnref-2">&#8617;&#65038;</a></p></li>
<li id="fn-3"><p>The feed is <a href="https://example.com/log">abridged</a>.
<a href="#fnref-3"><sup>&#8617;</sup></a> Still a real run.</p></li>
</ol></section>
"""


def _page(article: str, *, outside: str = "") -> bytes:
    return (
        f"<html><head><title>Post</title></head><body>{outside}<main><article><h1>Post</h1>"
        f'{PARAGRAPH * 6}<p>As noted<sup><a href="#fn-1">1</a></sup> before, see '
        f'<a href="#limits">the limits section</a>.</p>{article}</article></main></body></html>'
    ).encode()


@unittest.skipUnless(importlib.util.find_spec("trafilatura"), "needs trafilatura")
class ExtractArticleTest(unittest.TestCase):
    def test_footnotes_survive_extraction(self) -> None:
        body, _ = wisdom._extract_article(_page(FOOTNOTES), URL)
        self.assertIn("See the earlier post.", body)
        self.assertIn("The example article is synthetic.", body)
        self.assertIn("[abridged](https://example.com/log)", body)

    def test_text_after_a_backlink_is_kept(self) -> None:
        body, _ = wisdom._extract_article(_page(FOOTNOTES), URL)
        self.assertIn("Still a real run.", body)

    def test_in_page_links_with_words_are_kept(self) -> None:
        body, _ = wisdom._extract_article(_page(FOOTNOTES), URL)
        self.assertIn("the limits section", body)
        self.assertIn("#fn-1)", body)

    def test_footnotes_cited_more_than_once_survive(self) -> None:
        repeat = '<a href="#fnref-1">&#8617;</a> <a href="#fnref-1-2">&#8617;<sup>2</sup></a>'
        notes = "".join(f"<li><p>Short note {n}. {repeat}</p></li>" for n in "abcdef")
        body, _ = wisdom._extract_article(_page(f'<section class="footnotes"><ol>{notes}</ol></section>'), URL)
        for n in "abcdef":
            self.assertIn(f"Short note {n}.", body)

    def test_symbol_footnote_markers_are_kept(self) -> None:
        claim = '<p>Revenue grew 40%<sup><a href="#n1">*</a></sup> over the whole of last year.</p>'
        body, _ = wisdom._extract_article(_page(claim), URL)
        self.assertIn("#n1)", body)

    def test_empty_page_yields_nothing(self) -> None:
        self.assertEqual(wisdom._extract_article(b"", URL), ("", []))

    def test_embeds_in_the_article_are_listed_once_with_absolute_urls(self) -> None:
        widget = '<astro-island component-export="Replay" component-url="/js/r.js"></astro-island>'
        video = '<iframe src="https://player.example.com/v/1"></iframe>'
        _, embeds = wisdom._extract_article(_page(widget + video + widget), URL)
        self.assertEqual(embeds, [
            "astro-island Replay https://example.com/js/r.js",
            "iframe https://player.example.com/v/1",
        ])

    def test_trackers_blanks_and_embeds_outside_the_article_are_ignored(self) -> None:
        article = (
            '<iframe src="https://www.googletagmanager.com/ns.html?id=X"></iframe>'
            '<iframe src="about:blank"></iframe><canvas id="chart"></canvas>'
        )
        outside = '<iframe src="https://ads.example.com/"></iframe>'
        _, embeds = wisdom._extract_article(_page(article, outside=outside), URL)
        self.assertEqual(embeds, ["canvas chart"])

    def test_lazy_and_inline_iframes_are_listed(self) -> None:
        article = (
            '<iframe src="about:blank" data-src="https://player.example.com/1"></iframe>'
            '<iframe data-lazy-src="https://player.example.com/2"></iframe>'
            '<iframe title="Chart" srcdoc="&lt;p&gt;Hi&lt;/p&gt;"></iframe>'
        )
        _, embeds = wisdom._extract_article(_page(article), URL)
        self.assertEqual(embeds, [
            "iframe https://player.example.com/1",
            "iframe https://player.example.com/2",
            "iframe Chart (inline)",
        ])

    def test_page_is_searched_when_the_article_element_has_no_embeds(self) -> None:
        page = (
            f'<html><body><div class="post">{PARAGRAPH * 6}<iframe src="https://charts.example.com/1">'
            "</iframe></div><article><h3>Related post</h3></article></body></html>"
        ).encode()
        _, embeds = wisdom._extract_article(page, URL)
        self.assertEqual(embeds, ["iframe https://charts.example.com/1"])

    def test_thin_page_reports_embeds_resolved_against_the_final_url(self) -> None:
        page = b'<html><body><main><h1>Demo</h1><iframe src="chart.html"></iframe></main></body></html>'
        out, _, _ = _run_fetch(page)
        self.assertIn("FETCH_STATUS: thin", out)
        self.assertIn("EMBED: iframe https://example.com/post/chart.html", out)

    def test_custom_elements_outside_the_article_are_ignored(self) -> None:
        _, embeds = wisdom._extract_article(_page("", outside="<cookie-consent></cookie-consent>"), URL)
        self.assertEqual(embeds, [])

    def test_only_empty_custom_elements_are_listed(self) -> None:
        article = (
            "<price-chart></price-chart><my-note>Text that extraction already has.</my-note>"
            "<svg><font-face></font-face></svg>"
        )
        _, embeds = wisdom._extract_article(_page(article), URL)
        self.assertEqual(embeds, ["price-chart"])


# What Apple's documentation returns before its JavaScript runs: too little, but not nothing.
JS_SHELL = (
    "<html><head><title>View</title></head><body><main><h1>This page requires JavaScript.</h1>"
    "<p>Please turn on JavaScript in your browser and refresh the page to view its content.</p>"
    "<p>Automated tools can read the plain text version of every page on this site, which is "
    "listed in the site index together with a link to each of the available languages.</p>"
    "</main></body></html>"
).encode()
RENDERED = "# View\n\n" + "A type that represents part of your app's user interface. " * 30


def _run_fetch(
    page: bytes, *, binary: str | None = None, result: object = None
) -> tuple[str, str, mock.Mock]:
    """Run cmd_fetch on a canned page, returning its output, the saved article and the subprocess mock."""
    out = io.StringIO()
    with (
        tempfile.TemporaryDirectory() as tmp,
        mock.patch.object(wisdom, "_fetch_html", return_value=(page, "text/html", URL)),
        mock.patch.object(wisdom, "detect_base_dir", return_value=Path(tmp)),
        mock.patch.object(wisdom.shutil, "which", return_value=binary),
        mock.patch.object(wisdom.subprocess, "run", side_effect=[result]) as run,
        contextlib.redirect_stdout(out),
    ):
        with contextlib.suppress(SystemExit):
            wisdom.cmd_fetch(argparse.Namespace(url="https://example.com/post"))
        saved = [p.read_text(encoding="utf-8") for p in Path(tmp).rglob("article.md")]
    return out.getvalue(), "".join(saved), run


class FetchHtmlTest(unittest.TestCase):
    def _fetch(self, page: bytes, limit: int) -> tuple[bytes | None, str]:
        resp = mock.MagicMock(url=URL, headers={"Content-Type": "text/html"})
        resp.__enter__.return_value = resp
        resp.read.side_effect = lambda size=-1: page if size < 0 else page[:size]
        out = io.StringIO()
        body = None
        with (
            mock.patch.object(wisdom.urllib.request, "urlopen", return_value=resp),
            mock.patch.object(wisdom, "_MAX_PAGE_BYTES", limit, create=True),
            contextlib.redirect_stdout(out),
            contextlib.suppress(SystemExit),
        ):
            body = wisdom._fetch_html(URL)[0]
        return body, out.getvalue()

    def test_page_at_the_limit_is_returned_whole(self) -> None:
        self.assertEqual(self._fetch(b"x" * 100, 100), (b"x" * 100, ""))

    def test_page_over_the_limit_fails_instead_of_being_cut(self) -> None:
        body, out = self._fetch(b"x" * 101, 100)
        self.assertIsNone(body)
        self.assertIn("FETCH_STATUS: error page is larger than", out)


@unittest.skipUnless(importlib.util.find_spec("trafilatura"), "needs trafilatura")
class RenderFallbackTest(unittest.TestCase):
    def test_javascript_shell_is_rendered_without_telemetry(self) -> None:
        done = subprocess.CompletedProcess([], 0, stdout=RENDERED.encode())
        out, saved, run = _run_fetch(JS_SHELL, binary="/bin/lightpanda", result=done)
        self.assertIn("FETCH_STATUS: ok", out)
        self.assertIn("RENDER: lightpanda", out)
        self.assertIn("part of your app's user interface", saved)
        self.assertEqual(run.call_args.args[0][-1], URL)
        self.assertIn("--block-private-networks", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["env"]["LIGHTPANDA_DISABLE_TELEMETRY"], "true")

    def test_javascript_shell_is_thin_when_lightpanda_is_missing(self) -> None:
        out, saved, run = _run_fetch(JS_SHELL)
        self.assertRegex(out, "FETCH_STATUS: (thin|blocked)")
        self.assertIn("RENDER: lightpanda is not installed", out)
        self.assertEqual(saved, "")
        run.assert_not_called()

    def test_failed_or_empty_render_is_not_an_article(self) -> None:
        for result in (
            subprocess.CompletedProcess([], 22, stdout=RENDERED.encode()),
            subprocess.CompletedProcess([], 0, stdout=b"Just a moment..."),
            subprocess.TimeoutExpired("lightpanda", 60),
        ):
            with self.subTest(result=result):
                out, saved, _ = _run_fetch(JS_SHELL, binary="/bin/lightpanda", result=result)
                self.assertRegex(out, "FETCH_STATUS: (thin|blocked)")
                self.assertEqual(saved, "")

    def test_full_article_is_not_rendered(self) -> None:
        words = "".join(f"<p>Paragraph {n} explains one more part of how the cache works.</p>" for n in range(40))
        out, saved, run = _run_fetch(_page(words), binary="/bin/lightpanda")
        self.assertIn("FETCH_STATUS: ok", out)
        self.assertNotIn("RENDER", out)
        self.assertIn("Paragraph 39", saved)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
