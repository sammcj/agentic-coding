#!/usr/bin/env python3
"""Behaviour tests for render_report: the checks a screenshot cannot show. Standard library only."""

import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import check_output as co
import render_report as rr
import report_model as rm
from report_assets import CSS

SCRIPTS = os.path.dirname(os.path.abspath(rr.__file__))

SENTENCES = [
    "The worker reads a batch from the queue and writes each row to the table before it acks.",
    "A failed write puts the batch back with its attempt count raised by one.",
    "Each attempt waits twice as long as the one before, up to a cap of thirty seconds.",
    "Operators see the attempt count on the dashboard beside the queue depth.",
    "When the count reaches five the batch moves to a separate queue for review.",
    "Nobody pages for that queue during the night shift.",
    "Rows that fail validation are logged with their offset and skipped.",
    "Most weeks the review queue holds fewer than ten batches.",
]
FIXTURE = (
    "# Release Notes For The Cache\n\n"
    "Let me explain the change. We leverage a cache \u2014 it is fast.\n\n"
    "This paragraph is wrapped by hand so that it runs over several lines in the\n"
    "source file, and the report has to show a glyph at each break it finds in\n"
    "this paragraph of ordinary prose about the queue and its retry behaviour.\n\n"
    + " ".join(SENTENCES * 2) + "\n\n"
    "| Option | What it does |\n|---|---|\n| cache | Keeps the last forty responses in memory for reuse |\n"
)
CLEAN = "The cache keeps forty responses.\n"


class Tags(HTMLParser):
    """Every non-void element closes, in order."""

    VOID = frozenset({"meta", "input", "br", "hr", "img", "link"})

    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.ids = [], [], set()

    def handle_starttag(self, tag, attrs):
        self.ids.update(v for k, v in attrs if k == "id")
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.errors.append("unexpected </%s> with %s open" % (tag, self.stack[-3:]))
        else:
            self.stack.pop()


def page(text=FIXTURE, agent=(), themes=(), path="doc.md"):
    return rr.render([(path, text)], None, list(agent), list(themes))


def body(html):
    return html[html.index('<div class="board'):html.index("<script>")]


def finding(**kw):
    return rm.AgentFinding(**dict({"grade": "probable", "finding": "Restates the sentence before it."}, **kw))


class Page(unittest.TestCase):
    def test_marks_equal_the_checkers_spans(self):
        spans = rm.all_spans(FIXTURE)
        self.assertFalse(any(a[1] > b[0] for a, b in itertools.pairwise(spans)), "fixture spans must not overlap")
        self.assertEqual(len(re.findall(r'<mark class="" ', body(page()))), len(spans))

    def test_blocks_and_wraps_equal_the_checkers_counts(self):
        html = body(page())
        self.assertEqual(html.count('<div class="block '), len(rm.blocks(FIXTURE)))
        self.assertGreater(len(rm.blocks(FIXTURE)), 1, "fixture must shade a blob and a table")
        self.assertEqual(html.count('<i class="wrap"'), len(co.wraps(FIXTURE)[0]))

    def test_every_tag_closes(self):
        parser = Tags()
        parser.feed(page(agent=[finding(where="L3")], themes=["Adjectives stand in for numbers."]))
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])

    def test_no_grid_span_left(self):
        self.assertNotIn("grid-column: span", CSS)

    def test_every_jump_lands_on_an_id(self):
        html = page(agent=[finding(where="L3")])
        parser = Tags()
        parser.feed(html)
        targets = re.findall(r'data-(?:goto|back)="([^"]+)"', html)
        self.assertTrue(re.search(r'data-goto="f0L1" data-term="title-case-heading"', html), "line rows must jump")
        self.assertTrue(re.search(r'data-back="', html), "shaded blocks must jump back to their row")
        self.assertEqual([t for t in targets if t not in parser.ids], [])

    def test_wrap_glyphs_select_with_their_row(self):
        html = body(page())
        self.assertEqual(html.count('<i class="wrap" data-term="hard-wrapped"'), len(co.wraps(FIXTURE)[0]))
        self.assertIn('<tr class="pick" data-term="hard-wrapped"', html)

    def test_dense_run_is_possible_on_page_and_in_brief(self):
        para = " ".join(SENTENCES[:4] * 2)
        text = "\n\n".join([para] * 3) + "\n"
        self.assertTrue(co.dense_runs(text), "fixture must hold a dense run")
        html = page(text)
        self.assertIn('data-conf="possible"', html[html.index('<div class="block dense'):][:400])
        brief = html[html.index('<pre class="brief"'):]
        self.assertGreater(brief.index("dense"), brief.index("Possible, read before changing"))

    def test_text_carries_no_native_tooltips(self):
        self.assertNotIn(' title="', body(page()))

    def test_text_inside_a_mark_is_written_once(self):
        text = ("The retry path was reviewed in detail this morning by the team, and You're\n"
                "absolutely right that the cap of thirty seconds is too long for the queue.\n")
        spans = rm.all_spans(text)
        inside = [p for p in co.wraps(text)[0] if any(s < p < en for s, en, _, _ in spans)]
        self.assertTrue(inside, "fixture must hard-wrap inside a flagged phrase")
        html = page(text)
        doc = html[html.index('<section class="cell doc"'):]
        doc = re.sub(r"<[^>]+>", "", doc[:doc.index("</section>")])
        self.assertEqual(doc.count("absolutely"), 1)


class Reviewer(unittest.TestCase):
    def test_probable_finding_moves_a_clean_verdict_and_keep_does_not(self):
        self.assertIn(">CLEAN<", body(page(CLEAN)))
        self.assertIn(">MINOR SLOP<", body(page(CLEAN, [finding()])))
        self.assertIn(">CLEAN<", body(page(CLEAN, [finding(grade="keep")])))

    def test_brief_and_page_agree_on_the_verdict(self):
        for agent, word in (([finding()], "MINOR SLOP"), ([finding(grade="possible")], "MINOR SLOP"), ([], "CLEAN")):
            with self.subTest(agent=agent):
                html = page(CLEAN, agent)
                start = html.index('<pre class="brief"')
                self.assertIn(">%s<" % word, body(html))
                self.assertIn("Verdict: %s." % word, html[start:html.index("</pre>", start)])

    def test_possible_reviewer_finding_is_counted_apart(self):
        self.assertIn("1 possible", body(page(CLEAN, [finding(grade="possible")])))

    def test_themes_and_findings_reach_page_and_brief(self):
        html = page(CLEAN, [finding(fix="Cut it."), finding(grade="keep", finding="The word names the product.")],
                    ["Adjectives stand in for numbers."])
        brief = html[html.index('<pre class="brief"'):]
        for text in ("Adjectives stand in for numbers.", "Restates the sentence before it.", "Cut it."):
            self.assertIn(text, body(html))
            self.assertIn(text, brief)
        self.assertLess(brief.index("Reviewer findings"), brief.index("Leave as written"))

    def test_a_file_the_run_was_not_given_is_refused(self):
        with self.assertRaises(ValueError):
            page(agent=[finding(file="other.md")])

    def test_bad_findings_are_refused_by_name(self):
        cases = [
            [{"grade": "certain", "finding": "x"}],
            [{"grade": "probable", "finding": "x", "line": 3}],
            [{"grade": "probable"}],
            {"themes": ["t"] * (rm.MAX_THEMES + 1), "findings": []},
            {"theme": ["t"]},
        ]
        for data in cases:
            with self.subTest(data=data):
                with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
                    json.dump(data, fh)
                try:
                    with self.assertRaises(ValueError):
                        rm.load_agent_findings(fh.name)
                finally:
                    os.unlink(fh.name)

    def test_where_names_a_line(self):
        self.assertEqual(finding(where="L12-14").line, 12)
        self.assertEqual(finding(where="doc.md:7").line, 7)
        self.assertIsNone(finding(where="").line)


class Output(unittest.TestCase):
    def run_main(self, home, tmp, *args):
        src = os.path.join(tmp, "draft.md")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(CLEAN)
        env = dict(os.environ, HOME=home, TMPDIR=tmp)
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "render_report.py"), src, *args],
                              capture_output=True, text=True, env=env)

    def test_unwritable_downloads_falls_back_to_temp(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as tmp:
            downloads = os.path.join(home, "Downloads")
            os.mkdir(downloads, 0o500)
            try:
                run = self.run_main(home, tmp)
            finally:
                os.chmod(downloads, 0o700)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(os.path.realpath(os.path.dirname(run.stdout.strip())), os.path.realpath(tmp))

    def test_out_naming_a_new_directory_creates_it(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as tmp:
            for target in (os.path.join(tmp, "reports") + os.sep, os.path.join(tmp, "more")):
                with self.subTest(target=target):
                    run = self.run_main(home, tmp, "-o", target)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(os.path.basename(run.stdout.strip()), "draft.slop-report.html")

    def test_default_falls_back_to_temp_without_downloads(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "draft.md")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(CLEAN)
            env = dict(os.environ, HOME=home, TMPDIR=tmp)
            run = subprocess.run([sys.executable, os.path.join(SCRIPTS, "render_report.py"), src],
                                 capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            out = run.stdout.strip()
            self.assertEqual(os.path.basename(out), "draft.slop-report.html")
            self.assertEqual(os.path.realpath(os.path.dirname(out)), os.path.realpath(tmp))


if __name__ == "__main__":
    unittest.main()
