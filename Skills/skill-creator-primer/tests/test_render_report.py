#!/usr/bin/env python3
"""Tests for scripts/render_report.py.

Stdlib unittest, no third-party runner. The renderer itself is stdlib-only, so
every test here runs under plain python3; the one PyYAML-dependent path (the
spec cell) is exercised by forcing the absent-dependency branch rather than by
requiring the dependency.

Run: python3 -m unittest discover -s tests -v
"""

import contextlib
import html
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from html.parser import HTMLParser
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import render_report as rr  # noqa: E402  # pyright: ignore[reportMissingImports]
import report_model as rm  # noqa: E402  # pyright: ignore[reportMissingImports]
import validate_skill as vs  # noqa: E402  # pyright: ignore[reportMissingImports]
from test_validate_skill import build_skill  # noqa: E402  # pyright: ignore[reportMissingImports]

# The real void set only. The page's bars, ticks and gauge markers are <i>, <b>, <s>, <u> and <em>, which do carry end
# tags, so exempting them would let an unclosed one through the balance check unseen.
VOID = {"meta", "br", "hr", "img", "link", "input"}

# A paragraph past BLOB_WORDS, wrapped over several source lines, so the blob it produces spans a line range rather than
# a single line.
BLOB = "\n".join(["filler words repeated to clear the blob threshold on purpose"] * 14)

# A fence past CODE_FENCE_LINES, so the code finding also spans a range.
FENCE = "```python\n" + "\n".join(f"x{n} = {n}" for n in range(12)) + "\n```"


class Balance(HTMLParser):
    """Minimal tag-balance check: the page is written by string concatenation,
    so an unclosed cell is a real regression the browser would silently absorb."""

    def __init__(self):
        super().__init__()
        self.stack: list[str] = []
        self.mismatched: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.mismatched.append(tag)


def shaded(page: str, kind: str) -> list[int]:
    """The SKILL.md line numbers the page shades with the given class.

    Anchors are keyed by load order; SKILL.md sorts ahead of references/, so a
    fixture's SKILL.md is always file 0.
    """
    # The block's first line also carries `lead`, which holds the margin label.
    return sorted(int(n) for n in re.findall(r'class="l %s(?: lead)?" id="L-0-(\d+)"' % kind, page))


class MarkCountTests(unittest.TestCase):
    """The page must agree with the text report, or the two disagree about the
    same skill and the reader cannot tell which is wrong."""

    def render(self, body: str) -> tuple[str, Path]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), body)
        return rr.render(skill_dir), skill_dir

    def test_mark_count_equals_the_filler_finding_count(self):
        body = "# H\n\nA comprehensive and robust and seamless line.\n\nAnother robust line.\n"
        page, skill_dir = self.render(body)
        self.assertEqual(len(re.findall(r"<mark ", page)), len(vs._filler(skill_dir)))

    def test_repeated_term_marks_every_occurrence_on_one_line(self):
        page, _ = self.render("# H\n\nrobust and robust and robust.\n")
        self.assertEqual(len(re.findall(r"<mark ", page)), 3)

    def test_a_term_inside_inline_code_is_not_marked(self):
        # _filler blanks inline code before matching, so a page that re-located terms by searching the raw line would
        # flag an identifier as a no-op.
        page, skill_dir = self.render("# H\n\nUse `robust` mode and the robust option.\n")
        self.assertEqual(len(vs._filler(skill_dir)), 1)
        self.assertEqual(len(re.findall(r"<mark ", page)), 1)
        self.assertIn(">robust</mark> option", page)
        self.assertIn('data-term="robust"', page)

    def test_a_sentence_initial_rule_does_not_mark_mid_sentence(self):
        # The opener rule is anchored to a sentence start; the second occurrence here is not a finding and must not be
        # marked.
        page, skill_dir = self.render("# H\n\nAdditionally we go. We additionally note.\n")
        self.assertEqual(len(vs._filler(skill_dir)), 1)
        self.assertEqual(len(re.findall(r"<mark ", page)), 1)

    def test_mark_spans_the_matched_text_exactly(self):
        page, _ = self.render("# H\n\nIt is a comprehensive plan.\n")
        self.assertIn("It is a <mark ", page)
        self.assertIn(">comprehensive</mark> plan.", page)

    def test_overlapping_rules_share_one_mark_carrying_both_terms(self):
        # "robust" sits inside the negation-antithesis span. Both are findings and both get a frequency row, so both
        # must resolve to a mark - a row with nothing to highlight fades the whole document and selects nothing.
        page, skill_dir = self.render("# H\n\nIt is not just robust but fast.\n")
        self.assertEqual(len(vs._filler(skill_dir)), 2)
        marks = re.findall(r'<mark [^>]*data-term="([^"]+)"', page)
        self.assertEqual(len(marks), 1)
        rows = re.findall(r'<tr class="pick [a-z]+" data-term="([^"]+)"', page)
        for term in rows:
            self.assertIn(term, marks[0].split("|"))

    def test_a_term_is_marked_and_ranked_under_the_same_key(self):
        page, _ = self.render("# H\n\nA comprehensive line.\n")
        marked = re.search(r'<mark [^>]*data-term="([^"]+)"', page)
        assert marked is not None
        self.assertIn('<tr class="pick probable" data-term="%s"' % marked.group(1), page)

    def test_clean_skill_says_so_and_keeps_the_caption(self):
        # The page's JS binds unconditionally to #why; dropping it on a clean skill would break every other interaction.
        page, _ = self.render("# H\n\nA plain line of body text.\n")
        self.assertIn("No lexical no-ops, American spellings, bold abuse, invisible characters or smart punctuation "
                      "found.", page)
        self.assertIn('id="why"', page)
        self.assertNotIn("<input", page)


class SpanShadingTests(unittest.TestCase):
    """Blobs and code fences are shaded across their whole span, which is what
    the end line added to _structure exists for."""

    def render(self, body: str) -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body))

    # The fixture's frontmatter and heading put the first body line at 8.
    def test_blob_shades_every_line_of_the_unit(self):
        page = self.render("# H\n\n" + BLOB + "\n")
        self.assertEqual(shaded(page, "blob"), list(range(8, 22)))

    def test_code_fence_shades_opening_through_closing_line(self):
        page = self.render("# H\n\n" + FENCE + "\n")
        self.assertEqual(shaded(page, "code"), list(range(8, 22)))

    def test_short_paragraph_and_short_fence_are_not_shaded(self):
        page = self.render("# H\n\nA short paragraph.\n\n```\none\ntwo\n```\n")
        self.assertEqual(shaded(page, "blob"), [])
        self.assertEqual(shaded(page, "code"), [])

    def test_each_finding_row_jumps_to_the_line_it_names(self):
        page = self.render("# H\n\n" + BLOB + "\n")
        # The fixture is hard-wrapped as well as a blob, so both rows jump to its first line.
        goto = re.findall(r'<tr[^>]* data-goto="([^"]+)"', page)
        self.assertEqual(goto, ["L-0-8", "L-0-8"])
        self.assertIn('id="L-0-8"', page)


class PageIntegrityTests(unittest.TestCase):
    def test_every_tag_closes(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\n" + BLOB + "\n\n" + FENCE + "\n\nrobust.\n")
            parser = Balance()
            parser.feed(rr.render(skill_dir))
        self.assertEqual(parser.stack, [])
        self.assertEqual(parser.mismatched, [])

    def test_source_text_is_escaped(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nUse <script>alert(1)</script> here.\n")
            page = rr.render(skill_dir)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)

    def test_paths_differing_only_in_punctuation_get_distinct_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nSee references/a_b.md and references/a-b.md.\n")
            for name in ("a_b.md", "a-b.md"):
                (skill_dir / "references" / name).write_text("# X\n", encoding="utf-8")
            page = rr.render(skill_dir)
        ids = re.findall(r'id="(L-\d+-\d+)"', page)
        self.assertEqual(len(ids), len(set(ids)))

    def test_reference_files_are_rendered_alongside_skill_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nSee references/extra.md for detail.\n")
            (skill_dir / "references" / "extra.md").write_text("# Extra\n\nrobust.\n", encoding="utf-8")
            page = rr.render(skill_dir)
        self.assertIn("references/extra.md", page)
        self.assertIn("<mark ", page)


class BudgetCellTests(unittest.TestCase):
    def render(self, body: str, metadata: str = "") -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body, metadata=metadata))

    def test_band_matches_the_validator_rating(self):
        page = self.render("# H\n\n" + "word " * 40000 + "\n")
        self.assertIn('<span class="band poor">Poor</span>', page)

    def test_a_small_skill_rates_great(self):
        self.assertIn('<span class="band great">Great</span>', self.render("# H\n\nShort.\n"))

    def test_justified_ceiling_is_shown_instead_of_the_cure(self):
        page = self.render(
            "# H\n\n" + "word " * 5000 + "\n",
            metadata="metadata:\n  skill-lint:\n    max-load-tokens: 20000 # fixture\n",
        )
        self.assertIn("Within the declared max-load-tokens 20000.", page)

    def test_a_justified_ceiling_is_not_painted_as_a_failure(self):
        # The validator passes a skill inside a justified ceiling, so the band must not contradict the note sitting
        # under it. The body is sized to rate OK on its own, or the assertion would hold without the fix.
        page = self.render(
            "# H\n\n" + "word " * 9000 + "\n",
            metadata="metadata:\n  skill-lint:\n    max-load-tokens: 20000 # fixture\n",
        )
        self.assertIn('<span class="band good">OK</span>', page)
        self.assertNotIn('<span class="band ok">', page)

    @unittest.skipIf(importlib.util.find_spec("tiktoken") is None, "tiktoken not installed")
    def test_tiktoken_counts_differ_from_the_heuristic(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\n" + "word " * 800 + "\n")
        loads = [re.search(r"(\d+) tokens worst-case load", rr.render(skill_dir, use_tiktoken=flag))
                 for flag in (False, True)]
        self.assertTrue(all(loads))
        self.assertNotEqual(loads[0].group(1), loads[1].group(1))  # pyright: ignore

    def test_every_loadable_file_gets_a_bar(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nSee references/extra.md.\n")
        (skill_dir / "references" / "extra.md").write_text("# Extra\n", encoding="utf-8")
        page = rr.render(skill_dir)
        self.assertEqual(len(re.findall(r'<div class="bar', page)), 2)

    def test_the_largest_file_is_the_one_marked_as_leading(self):
        # `.bar:first-of-type` matched the band div above these rows and reached no bar at all, so the accent never
        # rendered.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nSee references/extra.md.\n" + "word " * 400)
        (skill_dir / "references" / "extra.md").write_text("# Extra\n", encoding="utf-8")
        page = rr.render(skill_dir)
        lead = re.search(r'<div class="bar lead"[^>]*><u>([^<]+)</u>', page)
        self.assertIsNotNone(lead)
        self.assertEqual(lead.group(1), "SKILL.md")  # pyright: ignore

    def test_each_bar_jumps_to_its_file_and_names_it_in_full_on_hover(self):
        # The label is cut to fit its column, so a long reference path is only readable from the hover title.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        rel = "references/a-rather-long-reference-file-name-that-gets-cut.md"
        skill_dir = build_skill(Path(tmp.name), "# H\n\nSee %s.\n" % rel)
        (skill_dir / "references" / rel.split("/")[1]).write_text("# Extra\n", encoding="utf-8")
        page = rr.render(skill_dir)
        bars = dict(re.findall(r'<div class="bar[^"]*" data-goto="([^"]+)" title="([^"]+)"', page))
        heads = dict(re.findall(r'<h3 class="file" id="([^"]+)">([^<]+)</h3>', page))
        self.assertEqual(sorted(bars.values()), sorted(["SKILL.md", rel]))
        self.assertEqual(bars, heads)


class SpecCellTests(unittest.TestCase):
    def test_missing_dependency_is_named_rather_than_failing(self):
        original, vs.yaml = vs.yaml, None
        self.addCleanup(lambda: setattr(vs, "yaml", original))
        with tempfile.TemporaryDirectory() as tmp:
            page = rr.render(build_skill(Path(tmp), "# H\n\nShort.\n"))
        self.assertIn("PyYAML is not installed", page)
        self.assertIn("uv run", page)

    def test_lint_exiting_degrades_the_cell_instead_of_killing_the_render(self):
        # lint() calls sys.exit on a missing or partial skills-ref. Catching the exit, rather than probing for the
        # import, is what keeps the page alive.
        def explode(_skill_dir):
            print("Error: dependencies not found. Run this script with uv:")
            raise SystemExit(1)

        original, vs.lint = vs.lint, explode
        self.addCleanup(lambda: setattr(vs, "lint", original))
        leaked = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(leaked):
            page = rr.render(build_skill(Path(tmp), "# H\n\nShort.\n"))
        self.assertIn("skills-ref is not installed", page)
        # The CLI's stdout is the report path alone, so lint's hint stays swallowed.
        self.assertEqual(leaked.getvalue(), "")

    def test_a_partial_skills_ref_degrades_rather_than_killing_the_render(self):
        # A present-but-incomplete skills-ref raises ImportError, not ModuleNotFoundError, so it escapes lint()'s own
        # handler.
        def partial(_skill_dir):
            raise ImportError("cannot import name 'validator' from 'skills_ref'")

        original, vs.lint = vs.lint, partial
        self.addCleanup(lambda: setattr(vs, "lint", original))
        with tempfile.TemporaryDirectory() as tmp:
            page = rr.render(build_skill(Path(tmp), "# H\n\nShort.\n"))
        self.assertIn("skills-ref is not installed", page)

    @unittest.skipIf(vs.yaml is None, "PyYAML not installed")
    def test_spec_findings_returns_findings_or_the_missing_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = rr.spec_findings(build_skill(Path(tmp), "# H\n\nShort.\n"))
        self.assertTrue(isinstance(result, (str, tuple)))


class CompareCellTests(unittest.TestCase):
    def pairs(self, page):
        """{label: (before, after)} from the before-and-after cell."""
        found = {}
        for block in re.findall(r'<div class="pair">.*?(?=<div class="pair">|$)', page, re.DOTALL):
            label = re.search(r"<u>([^<]+)</u>", block)
            was = re.search(r"<em>(\d+)[^<]* before</em>", block)
            now = re.search(r"<em>(\d+)[^<]* after", block)
            if label and was and now:
                found[label.group(1)] = (int(was.group(1)), int(now.group(1)))
        return found

    def test_against_reports_the_baseline_before_and_the_subject_after(self):
        # Asserting the direction, not just the cell's presence: swapping was/now would leave every string on the page
        # intact.
        with tempfile.TemporaryDirectory() as tmp:
            before = build_skill(Path(tmp), "# H\n\n" + BLOB + "\n\nrobust.\n", name="before")
            after = build_skill(Path(tmp), "# H\n\nShort.\n", name="after")
            page = rr.render(after, against=before)
        pairs = self.pairs(page)
        self.assertEqual(pairs["blobs"], (1, 0))
        self.assertEqual(pairs["lexical no-ops"], (1, 0))
        self.assertGreater(pairs["SKILL.md tokens"][0], pairs["SKILL.md tokens"][1])

    def test_no_op_count_matches_the_text_report_and_punctuation_counts_apart(self):
        # Possible rules and punctuation are not no-ops in the text report, so the cell must not count them as such.
        with tempfile.TemporaryDirectory() as tmp:
            before = build_skill(Path(tmp), "# H\n\nFeel free to ask. Run it\u2014now -- then robust.\n",
                                 name="before")
            after = build_skill(Path(tmp), "# H\n\nShort.\n", name="after")
            pairs = self.pairs(rr.render(after, against=before))
        self.assertEqual(pairs["lexical no-ops"], (1, 0))
        self.assertEqual(pairs["smart punctuation"], (2, 0))

    def test_no_compare_cell_without_against(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = rr.render(build_skill(Path(tmp), "# H\n\nShort.\n"))
        self.assertNotIn("Before and after", page)


class BriefTests(unittest.TestCase):
    """The copied brief is the page's findings as text, for pasting into another
    agent. It must agree with the page and stay small enough to be worth pasting."""

    def brief_of(self, body, metadata=""):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        page = rr.render(build_skill(Path(tmp.name), body, metadata=metadata))
        found = re.search(r'<pre id="brief" hidden>(.*?)</pre>', page, re.DOTALL)
        self.assertIsNotNone(found)
        return html.unescape(found.group(1)), page  # pyright: ignore

    def test_brief_opens_by_telling_the_agent_what_to_do(self):
        text, _ = self.brief_of("# H\n\nA comprehensive plan.\n")
        self.assertTrue(text.startswith("Skill report for fixture."))
        self.assertIn("Load the skill-creator-primer skill", text)
        self.assertIn("Cut words, not behaviour", text)
        self.assertNotIn("except where", text)

    def test_the_brief_matches_its_work_to_the_users_request(self):
        text, _ = self.brief_of("# H\n\nA comprehensive plan.\n")
        opening = text.split("\n\n")[0]
        self.assertIn("If the user asked for changes, fix the following", opening)
        self.assertIn("if they asked for a review or feedback, report on it without editing", opening)

    def test_every_finding_kind_carries_its_reason(self):
        text, _ = self.brief_of("# H\n\n" + BLOB + "\n\n" + FENCE + "\n\nA robust plan.\n")
        for rule in ("blob", "code", "puffery"):
            self.assertIn(rule, text)
            self.assertIn(rr.WHY[rule], text)

    def test_one_rule_is_one_line_however_often_it_fired(self):
        text, _ = self.brief_of("# H\n\nrobust and robust and comprehensive.\n")
        self.assertEqual(len(re.findall(r"^- puffery,", text, re.MULTILINE)), 1)
        self.assertIn("puffery, 3 uses", text)

    def test_brief_counts_agree_with_the_page(self):
        body = "# H\n\n" + BLOB + "\n\nA robust plan.\n"
        text, page = self.brief_of(body)
        rows = len(re.findall(r'<tr class="pick', page))
        listed = len(re.findall(r"^- ", text, re.MULTILINE))
        self.assertEqual(rows, 3)  # one blob, one hard-wrap (the fixture is wrapped), one term
        self.assertEqual(listed, 3)

    def test_examples_are_capped_per_rule(self):
        fences = "\n\n".join(FENCE for _ in range(rm.BRIEF_EXAMPLES + 3))
        text, _ = self.brief_of("# H\n\n" + fences + "\n")
        line = next(x for x in text.splitlines() if x.startswith("- code,"))
        self.assertIn("code, %d code blocks" % (rm.BRIEF_EXAMPLES + 3), line)
        self.assertEqual(line.count("SKILL.md:"), rm.BRIEF_EXAMPLES)

    def test_budget_cure_appears_only_when_over(self):
        over, _ = self.brief_of("# H\n\n" + "word " * 40000 + "\n")
        self.assertIn(rr.WHY["load"], over)
        under, _ = self.brief_of("# H\n\nShort.\n")
        self.assertNotIn(rr.WHY["load"], under)

    def test_a_justified_ceiling_is_stated_instead_of_the_cure(self):
        text, _ = self.brief_of(
            "# H\n\n" + "word " * 9000 + "\n",
            metadata="metadata:\n  skill-lint:\n    max-load-tokens: 20000 # fixture\n",
        )
        self.assertIn("Within the declared max-load-tokens 20000.", text)
        self.assertNotIn(rr.WHY["load"], text)

    def test_a_clean_skill_says_so(self):
        text, _ = self.brief_of("# H\n\nA plain line of body text.\n")
        self.assertIn("Nothing else flagged.", text)

    def test_brief_is_escaped_into_the_page(self):
        _, page = self.brief_of("# H\n\nUse <script>alert(1)</script> robustly.\n")
        stash = re.search(r'<pre id="brief" hidden>(.*?)</pre>', page, re.DOTALL)
        self.assertNotIn("<script>", stash.group(1))  # pyright: ignore

    def test_the_copy_button_and_its_source_are_both_present(self):
        _, page = self.brief_of("# H\n\nShort.\n")
        self.assertIn('<button id="copy"', page)
        self.assertIn('<pre id="brief" hidden>', page)
        # The fallback path needs execCommand when file:// is not a secure context.
        self.assertIn("navigator.clipboard", page)
        self.assertIn("execCommand", page)


class WhyCaptionTests(unittest.TestCase):
    def render(self, body):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body))

    def test_every_rule_the_renderer_reports_has_a_reason(self):
        for _category, _pattern in vs._ALL_TEXT_RULES:
            self.assertIn(_category, rr.WHY, f"no WHY entry for {_category}")
        for rule in ("blob", "code", "load", "spec-error", "spec-warning",
                     "bold-emphasis"):
            self.assertIn(rule, rr.WHY)

    def test_marks_in_the_document_carry_their_reason(self):
        # Clicking a highlighted word has to answer why it is flagged; the mark carried a term but no reason, so the
        # caption fell back to idle.
        page = self.render("# H\n\nA comprehensive plan.\n")
        mark = re.search(r'<mark [^>]*data-term="[^"]*" data-why="([^"]+)"', page)
        self.assertIsNotNone(mark)
        self.assertEqual(html.unescape(mark.group(1)), rr.WHY["puffery"])  # pyright: ignore

    def test_a_shared_mark_carries_both_reasons(self):
        page = self.render("# H\n\nIt is not just robust but fast.\n")
        mark = re.search(r'<mark [^>]*data-term="[^"]*" data-why="([^"]+)"', page)
        why = html.unescape(mark.group(1))  # pyright: ignore
        self.assertIn(rr.WHY["negation-antithesis"], why)
        self.assertIn(rr.WHY["puffery"], why)

    def test_rows_carry_their_reason(self):
        page = self.render("# H\n\n" + BLOB + "\n\nA robust plan.\n")
        self.assertIn('data-why="%s"' % rr.WHY["blob"].replace("'", "&#x27;"), page)
        self.assertIn("puffery", page)
        self.assertIn('<p id="why" class="why">', page)

    def test_an_american_spelling_is_marked_and_ranked_like_any_term(self):
        page = self.render("# H\n\nNormalize the color before analyzing it.\n")
        self.assertEqual(len(re.findall(r"<mark ", page)), 3)
        self.assertIn('<tr class="pick possible" data-term="normalize"', page)
        self.assertIn("americanism", page)

    def test_the_spec_cell_still_checks_the_description_without_skills_ref(self):
        # The description rule is the primer's own and needs only PyYAML. Routing it
        # solely through lint() lost it wherever skills-ref was not installed.
        long_desc = " ".join(["trigger word"] * 60)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nShort.\n")
        (skill_dir / "SKILL.md").write_text(
            "---\nname: fixture\ndescription: %s\n---\n\n# H\n\nShort.\n" % long_desc,
            encoding="utf-8")
        with unittest.mock.patch.object(vs, "lint", side_effect=SystemExit(1)):
            findings = rr.spec_findings(skill_dir)
        self.assertIsInstance(findings, tuple)
        errors, warnings = findings
        self.assertTrue(any("120 words" in x for x in errors))
        self.assertTrue(any("skills-ref" in x for x in warnings))

    def test_the_copy_button_sits_in_the_footer(self):
        # It belongs on the footer rule beside the date, not over the stat strip:
        # the brief is what you leave with, so it reads at the end of the page.
        page = self.render("# H\n\nA robust plan.\n")
        footer = page.split("<footer>")[1].split("</footer>")[0]
        self.assertIn('id="copy"', footer)
        self.assertNotIn('id="copy"', page.split("</header>")[0])

    def test_the_caption_survives_a_clean_skill(self):
        # The JS binds to #why unconditionally; dropping it would break the page.
        page = self.render("# H\n\nA plain line of body text.\n")
        self.assertIn('id="why"', page)


class BoldReportTests(unittest.TestCase):
    """Bold reaches the page as one row and many marks. The row is the finding;
    the marks are the only way to see the density the row names."""

    BODY = ("# H\n\n"
            + "\n\n".join("Line %d carries **phrase %d** mid-sentence." % (n, n)
                          for n in range(vs.BOLD_LEAST))
            + "\n\n- **Lead.** An exempt bullet lead.\n\n" + "word " * 700 + "\n")

    def render(self, body: str) -> tuple[str, Path]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), body)
        return rr.render(skill_dir), skill_dir

    def test_every_counted_span_is_marked_and_nothing_else_is(self):
        page, skill_dir = self.render(self.BODY)
        stats = vs._bold(skill_dir)
        assert stats is not None
        self.assertEqual(len(re.findall(r'<mark class="em"', page)), stats["total"])

    def test_the_exempt_bullet_lead_is_not_marked(self):
        # The page marks the spans the scan handed it, so an exemption the detector applied cannot come back on the
        # page.
        page, _ = self.render(self.BODY)
        self.assertIn("- **Lead.** An exempt bullet lead.", page)
        self.assertNotRegex(page, r'<mark [^>]*data-term="bold-emphasis"[^>]*>\*\*Lead\.\*\*')

    def test_the_row_and_the_marks_share_one_selection_key(self):
        page, _ = self.render(self.BODY)
        self.assertIn('<tr class="pick em" data-term="bold-emphasis"', page)
        self.assertIn('<mark class="em" data-conf="" data-term="bold-emphasis"', page)

    def test_the_row_names_the_band_and_the_thresholds(self):
        page, _ = self.render(self.BODY)
        self.assertIn("SLOPPY: ", page)
        self.assertIn("abused at %.0f" % vs.BOLD_ABUSED, page)

    def test_a_no_op_inside_a_bold_shares_one_mark_carrying_both_keys(self):
        # Nesting a mark inside a mark cannot be closed by the single pass, and a row with no mark to reach fades the
        # document and selects nothing.
        body = self.BODY.replace("**phrase 0**", "**a comprehensive phrase**")
        page, _ = self.render(body)
        marks = re.findall(r'<mark [^>]*data-term="([^"]+)"[^>]*>\*\*a comprehensive', page)
        self.assertEqual(len(marks), 1)
        self.assertIn("bold-emphasis", marks[0].split("|"))
        self.assertIn("comprehensive", marks[0].split("|"))

    def test_a_shared_mark_spans_both_findings(self):
        # Here the bold opens first and the no-op runs past it. Merging without extending the end cut the mark off at
        # the closing asterisks, so the rest of the flagged phrase lost its highlight.
        body = self.BODY.replace("Line 0 carries **phrase 0** mid-sentence.",
                                 "It is **not just robust** but fast.")
        page, _ = self.render(body)
        mark = re.search(r'<mark [^>]*data-term="[^"]*"[^>]*>([^<]+)</mark>', page)
        assert mark is not None
        self.assertEqual(html.unescape(mark.group(1)), "**not just robust** but")

    def test_the_brief_carries_the_band_not_just_the_count(self):
        page, _ = self.render(self.BODY)
        brief = html.unescape(re.search(r'<pre id="brief" hidden>(.*?)</pre>',
                                        page, re.DOTALL).group(1))  # pyright: ignore
        self.assertIn("bold-emphasis", brief)
        self.assertIn("SLOPPY", brief)
        self.assertIn(rr.WHY["bold-emphasis"], brief)

    def test_a_clean_skill_shows_no_bold_row(self):
        page, _ = self.render("# H\n\nA plain line of body text.\n")
        self.assertNotIn("bold-emphasis", page.split("<style>")[0]
                         + page.split("</style>")[-1])


class ConfidenceTests(unittest.TestCase):
    """One ramp by confidence: possible marks are yellow and ranked last, certain ones red and first."""

    def render(self, body: str) -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body))

    def test_a_no_op_is_probable_and_a_spelling_is_possible(self):
        page = self.render("# H\n\nA comprehensive plan to normalize.\n")
        self.assertIn('data-conf="probable" data-term="comprehensive"', page)
        self.assertIn('data-conf="possible" data-term="normalize"', page)

    def test_possible_rows_rank_below_probable_ones_whatever_their_count(self):
        page = self.render("# H\n\nNormalize the color and the colors. A comprehensive plan.\n")
        rows = re.findall(r'<tr class="pick ([a-z]+)" data-term="([^"]+)"', page)
        self.assertEqual(rows[0], ("probable", "comprehensive"))
        self.assertEqual({c for c, _ in rows[1:]}, {"possible"})

    def test_a_possible_reason_ends_with_its_caveat_everywhere(self):
        page = self.render("# H\n\nNormalize it.\n")
        text = html.unescape(re.search(r'<pre id="brief" hidden>(.*?)</pre>', page, re.DOTALL).group(1))
        self.assertIn("Possible, read before changing:", text)
        self.assertIn(vs.POSSIBLE["americanism"], text)
        self.assertNotIn("Findings, fix these:", text)
        self.assertIn('data-why="%s' % html.escape(rr.WHY["americanism"], quote=True)[:40], page)
        self.assertIn("Possible only: %s." % html.escape(vs.POSSIBLE["americanism"], quote=True), page)

    def test_the_brief_splits_fixes_from_reads(self):
        page = self.render("# H\n\nA comprehensive plan to normalize.\n")
        text = html.unescape(re.search(r'<pre id="brief" hidden>(.*?)</pre>', page, re.DOTALL).group(1))
        fix, maybe = text.index("Findings, fix these:"), text.index("Possible, read before changing:")
        self.assertLess(fix, maybe)
        self.assertLess(text.index("- puffery,"), maybe)
        self.assertGreater(text.index("- americanism,"), maybe)

    def test_the_strip_counts_possible_findings_apart(self):
        page = self.render("# H\n\nA comprehensive plan to normalize the color.\n")
        self.assertIn("<b>1</b><u>findings, 2 possible</u>", page)

    def test_the_strip_counts_hard_wrapped_units_as_possible_and_never_goes_negative(self):
        # Wrapped units were subtracted as possible but never added, so 50 of them turned 11 findings into -39.
        page = self.render("# H\n\nA comprehensive plan.\n\nOne sentence\ncarried on.\n\nAnother\nwrapped one.\n")
        self.assertIn("<b>1</b><u>findings, 2 possible</u>", page)

    def test_the_legend_is_headed_confidence_with_every_step(self):
        page = self.render("# H\n\nA comprehensive plan.\n")
        self.assertIn("<b>Confidence</b>", page)
        for step in ("possible", "probable", "certain"):
            self.assertIn('class="key k-%s"' % step, page)

    def test_a_shared_mark_takes_the_higher_confidence(self):
        body = ("# H\n\n"
                + "\n\n".join("Line %d carries **phrase %d** mid-sentence." % (n, n) for n in range(vs.BOLD_LEAST))
                + "\n\n" + "word " * 700 + "\n").replace("**phrase 0**", "**a comprehensive phrase**")
        page = self.render(body)
        self.assertRegex(page, r'<mark class="" data-conf="probable" data-term="[^"]*comprehensive[^"]*"')


class DenseRunReportTests(unittest.TestCase):
    PARA = "dense words that stop just short of the blob threshold " * 9

    def render(self, body: str) -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body))

    def test_a_run_is_shaded_across_every_unit_and_listed_as_possible(self):
        page = self.render("# H\n\n" + "\n\n".join([self.PARA] * vs.DENSE_RUN) + "\n")
        self.assertEqual(shaded(page, "dense"), [8, 9, 10, 11, 12])
        self.assertRegex(page, r'<tr class="pick dense possible" id="R\d+" data-goto="L-0-8"')
        self.assertIn("3 units, longest 90w:", page)

    def test_a_blob_inside_a_run_keeps_its_own_shade(self):
        blob = "blob words " * 80
        page = self.render("# H\n\n" + self.PARA + "\n\n" + blob + "\n\n" + self.PARA + "\n")
        self.assertEqual(shaded(page, "dense"), [8, 9, 11, 12])
        self.assertEqual(shaded(page, "blob"), [10])

    def test_a_shaded_line_carries_its_reason(self):
        page = self.render("# H\n\n" + BLOB + "\n")
        # The rule name leads the reason, so the shaded block says which rule fired, not only why it matters.
        self.assertRegex(page, r'<span class="l blob lead" id="L-0-8" data-why="blob: %s'
                         % re.escape(html.escape(rr.WHY["blob"], quote=True)[:30]))

    def test_the_first_line_of_a_block_carries_a_margin_label(self):
        page = self.render("# H\n\n" + BLOB + "\n")
        self.assertRegex(page, r'id="L-0-8"[^>]*data-label="140w blob"')
        # one label per block, not one per shaded line
        self.assertEqual(len(re.findall(r'data-label="140w blob"', page)), 1)


class HoverCardTests(unittest.TestCase):
    """Hovering a flagged line or word in the preview shows a card at the cursor naming the rule, its step on the
    ramp and the reason. The card reads these off the element, so each one has to carry all three."""

    def render(self, body: str) -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body))

    def test_a_shaded_line_names_its_rule_and_confidence(self):
        page = self.render("# H\n\n" + BLOB + "\n")
        self.assertRegex(page, r'id="L-0-8" data-why="[^"]+" data-head="blob" data-conf="probable"')

    def test_a_mark_names_its_rules_and_drops_the_native_tooltip(self):
        page = self.render("# H\n\nIt is not just robust but fast.\n")
        mark = re.search(r'<mark [^>]*>', page).group(0)  # pyright: ignore
        self.assertIn('data-conf="', mark)
        head = re.search(r'data-head="([^"]+)"', mark).group(1)  # pyright: ignore
        self.assertIn("puffery", head)
        self.assertIn("negation-antithesis", head)
        # A native title would pop up over the card a second later with the same text.
        self.assertNotIn("title=", mark)

    def test_the_page_builds_the_card(self):
        page = self.render("# H\n\nA robust plan.\n")
        self.assertIn("#card", page)
        self.assertIn("card.id = 'card'", page)


class JumpTests(unittest.TestCase):
    """The jump has to work both ways, or a finding read in one pane cannot be
    found in the other: the row scrolls to the block, and the block traces back
    to the row that names its rule."""

    def render(self, body: str) -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body))

    def test_every_goto_target_exists_on_the_page(self):
        page = self.render("# H\n\n" + BLOB + "\n\n" + FENCE + "\n")
        ids = set(re.findall(r'id="(L-\d+-\d+)"', page))
        gotos = re.findall(r'data-goto="([^"]+)"', page)
        self.assertTrue(gotos)
        self.assertEqual([g for g in gotos if g not in ids], [])

    def test_every_shaded_block_traces_back_to_a_real_row(self):
        page = self.render("# H\n\n" + BLOB + "\n\n" + FENCE + "\n")
        rows = set(re.findall(r'<tr class="pick[^"]*" id="(R\d+)"', page))
        backs = set(re.findall(r'data-back="([^"]+)"', page))
        self.assertTrue(backs)
        self.assertEqual(backs - rows, set())

    def test_the_back_link_covers_every_line_of_the_block(self):
        page = self.render("# H\n\n" + BLOB + "\n")
        shaded_lines = shaded(page, "blob")
        linked = re.findall(r'class="l blob(?: lead)?" id="L-0-(\d+)"[^>]*data-back=', page)
        self.assertEqual(sorted(int(n) for n in linked), shaded_lines)

    def test_two_blocks_get_distinct_row_ids(self):
        page = self.render("# H\n\n" + BLOB + "\n\n" + FENCE + "\n")
        rows = re.findall(r'<tr class="pick[^"]*" id="(R\d+)"', page)
        self.assertEqual(len(rows), len(set(rows)))
        self.assertGreaterEqual(len(rows), 2)

    def test_the_compression_list_scrolls_rather_than_growing(self):
        # 40-odd structure rows previously squeezed the spec and findings cells out of the panel entirely.
        page = self.render("# H\n\n" + ((BLOB + "\n\n") * 6))
        self.assertIn('<div class="scroll"><table>', page)
        self.assertIn('<section class="cell grow rated"><h2>Structure</h2>', page)
        # The list shrinks and scrolls inside its cell; the panel scrolls only once every cell is at its floor.
        self.assertIn(".panel { display: flex; flex-direction: column; gap: var(--rule);\n"
                      "         min-height: 0; overflow-y: auto; }", page)
        self.assertIn(".scroll { flex: 1 1 auto; min-height: 0; overflow: auto; }", page)
        # A cell never stretches past its content, so a short list leaves no gap under itself.
        self.assertRegex(page, r"\.grow \{ flex: 0 1 auto;")
        # The no-shrink rule has to exclude the list cells. As a bare `.panel > .cell` it outweighs `.grow` on
        # specificity, pins them at full content height, and the panel clips everything below the first long table.
        self.assertNotRegex(page, r"\n\.panel > \.cell \{")
        self.assertIn(".panel > .cell:not(.grow) { flex: none; }", page)

    def test_the_caption_swaps_with_the_legend_in_one_fixed_slot(self):
        # The standing "Hover or click a finding..." line spent a row explaining the interface rather than the skill,
        # and a caption sized to its text resized the cell on every hover.
        page = self.render("# H\n\nA comprehensive line.\n")
        self.assertNotIn("Hover or click a finding", page)
        self.assertIn('<div class="foot" id="foot"><p id="why" class="why"></p><div class="legend">', page)
        self.assertRegex(page, r"\.foot \{ flex: none; height: [\d.]+em; margin-top: auto;")
        # Only the list scrolls; the cell holding the footer never does.
        # A floor on the cell, or a long list in another cell keeps every row and pushes this one off the column.
        self.assertRegex(page, r"\.grow \{ flex: 0 1 auto;[^}]*min-height: \d+px; overflow: hidden; \}")
        self.assertRegex(page, r"\.grow:has\(\.foot\) \{ min-height: \d+px; \}")
        self.assertIn(".foot.live .legend { display: none; }", page)
        self.assertIn("foot.classList.toggle('live'", page)

    def test_the_row_names_its_rule(self):
        page = self.render("# H\n\n" + FENCE + "\n")
        self.assertIn('data-rule="code"', page)

    def test_arrival_is_marked_rather_than_only_scrolled(self):
        page = self.render("# H\n\n" + BLOB + "\n")
        self.assertIn("@keyframes flash", page)
        self.assertIn("classList.add('flash')", page)
        # the reflow that lets the same target flash twice
        self.assertIn("void el.offsetWidth", page)


class InvisibleMarkTests(unittest.TestCase):
    def render(self, body: str) -> str:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body))

    def test_the_mark_shows_the_code_point_and_is_certain(self):
        page = self.render("# H\n\nRun\u00a0this.\n")
        self.assertIn('<mark class="inv" data-conf="certain" data-term="u+00a0 no-break space"', page)
        self.assertRegex(page, r'<mark class="inv"[^>]*>U\+00A0</mark>')

    def test_it_ranks_above_every_other_term(self):
        page = self.render("# H\n\nA comprehensive, comprehensive plan.\u00a0\n")
        rows = re.findall(r'<tr class="pick ([a-z]+)" data-term="([^"]+)"', page)
        self.assertEqual(rows[0], ("certain", "u+00a0 no-break space"))

    def test_an_invisible_inside_a_bold_leaves_the_visible_text_alone(self):
        body = ("# H\n\n"
                + "\n\n".join("Line %d carries **phrase %d** mid-sentence." % (n, n) for n in range(vs.BOLD_LEAST))
                + "\n\n" + "word " * 700 + "\n").replace("**phrase 0**", "**bold\u00a0phrase**")
        page = self.render(body)
        self.assertIn('data-conf="certain" data-term="bold-emphasis|u+00a0 no-break space"', page)
        self.assertIn(">**boldU+00A0phrase**</mark>", page)
        self.assertNotIn("U+002A", page)

    def test_a_leading_bom_shows_its_code_point(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nShort.\n")
        path = skill_dir / "SKILL.md"
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        page = rr.render(skill_dir)
        self.assertRegex(page, r'<mark class="inv" data-conf="certain" data-term="u\+feff byte-order mark"[^>]*>U\+FEFF</mark>')

    def test_smart_punctuation_is_marked_probable_as_itself(self):
        page = self.render("# H\n\n```\nRun it\u2014now.\n```\n")
        self.assertRegex(page, r'<mark class="" data-conf="probable" data-term="u\+2014 em dash"[^>]*>\u2014</mark>')

    def test_smart_punctuation_gets_a_row_a_brief_line_and_leaves_the_verdict_a_pass(self):
        page = html.unescape(self.render("# H\n\nRun it\u2014now.\n"))
        self.assertIn('<tr class="pick probable" data-term="u+2014 em dash"', page)
        fix = page.split("Findings, fix these:")[1].split("Possible, read before changing:")[0]
        self.assertIn("- smart-punctuation,", fix)
        self.assertRegex(page, r'<div class="verdict[^"]*">Pass')

    def test_a_marked_character_in_code_does_not_mark_the_wording_around_it(self):
        # The detector skips fences and frontmatter for wording, so the page must too, even on a line it marks.
        page = self.render("# H\n\n```\ngit checkout -- f  # \u201cx\u201d, prior to commit\n```\n")
        self.assertIn('data-term="u+201c left double quote"', page)
        self.assertNotIn('data-head="padding"', page)
        self.assertNotIn('data-head="double-dash"', page)

    def test_it_is_found_inside_a_fence_the_no_ops_skip(self):
        page = self.render("# H\n\n```\nls\u00a0-la\n```\n")
        self.assertIn('data-term="u+00a0 no-break space"', page)


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args, home=None, stdin=None):
        # HOME is pointed at a scratch directory so the default output never lands in the real ~/Downloads.
        env = dict(os.environ, HOME=home or tempfile.mkdtemp())
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "render_report.py"), *args],
            capture_output=True, text=True, env=env, input=stdin,
        )

    def test_default_output_lands_in_downloads_named_for_the_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Downloads").mkdir()
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n", name="named")
            result = self.run_cli(str(skill_dir), home=tmp)
            out = Path(result.stdout.strip())
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(out, (Path(tmp) / "Downloads" / "named.skill-report.html").resolve())
            self.assertTrue(out.is_file())

    def test_default_output_falls_back_to_the_temp_dir_without_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n", name="named")
            result = self.run_cli(str(skill_dir), home=tmp)
        out = Path(result.stdout.strip())
        self.addCleanup(lambda: out.unlink(missing_ok=True))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(out.parent, Path(tempfile.gettempdir()).resolve())
        self.assertTrue(out.is_file())

    def test_an_unwritable_downloads_falls_back_to_the_temp_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            downloads = Path(tmp) / "Downloads"
            downloads.mkdir()
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n", name="named")
            downloads.chmod(0o500)
            try:
                result = self.run_cli(str(skill_dir), home=tmp)
            finally:
                downloads.chmod(0o700)
        out = Path(result.stdout.strip())
        self.addCleanup(lambda: out.unlink(missing_ok=True))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(out.parent, Path(tempfile.gettempdir()).resolve())

    def test_findings_are_read_from_stdin(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n")
            target = Path(tmp) / "report.html"
            result = self.run_cli(str(skill_dir), "--findings", "-", "-o", str(target),
                                  stdin='[{"grade": "primer", "finding": "Duplicates the reference."}]')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Duplicates the reference.", target.read_text())

    def test_a_bad_grade_exits_2_naming_the_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n")
            result = self.run_cli(str(skill_dir), "--findings", "-",
                                  stdin='[{"grade": "major", "finding": "x"}]')
        self.assertEqual(result.returncode, 2)
        self.assertIn("entry 0", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_out_flag_writes_where_it_is_told(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n")
            target = Path(tmp) / "nested" / "report.html"
            result = self.run_cli(str(skill_dir), "-o", str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(target.resolve()))

    def test_out_pointing_at_a_directory_names_the_file_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n", name="named")
            target = Path(tmp) / "reports"
            target.mkdir()
            result = self.run_cli(str(skill_dir), "-o", str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(result.stdout.strip()), (target / "named.skill-report.html").resolve())

    def test_out_naming_a_new_directory_puts_the_file_inside(self):
        # A directory that does not exist yet is named by a trailing separator or by having no suffix; without this the
        # report was written as an extensionless file called "reports".
        for given in ("reports/", "reports"):
            with self.subTest(given=given), tempfile.TemporaryDirectory() as tmp:
                skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n", name="named")
                result = self.run_cli(str(skill_dir), "-o", str(Path(tmp)) + "/" + given)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(Path(result.stdout.strip()), (Path(tmp) / "reports" / "named.skill-report.html").resolve())

    def test_out_naming_an_existing_extensionless_file_writes_that_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n")
            target = Path(tmp) / "report"
            target.write_text("old")
            result = self.run_cli(str(skill_dir), "-o", str(target))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()), target.resolve())
            self.assertTrue(target.read_text().startswith("<!doctype html>"))

    def test_an_unwritable_output_path_is_one_line_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = build_skill(Path(tmp), "# H\n\nShort.\n")
            blocker = Path(tmp) / "file.txt"
            blocker.write_text("not a directory")
            result = self.run_cli(str(skill_dir), "-o", str(blocker / "report.html"))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1)
        self.assertIn("cannot write", result.stderr)
        self.assertIn("Pass -o", result.stderr)

    def test_a_directory_without_skill_md_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_cli(tmp)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no SKILL.md", result.stderr)


class DeleteFirstTests(unittest.TestCase):
    """The two certain, deletable findings. Both are shaded on the source and
    both sit above the compression rows, since neither is a rewrite."""

    def render(self, body: str, description: str | None = None) -> tuple[str, Path]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), body)
        if description is not None:
            path = skill_dir / "SKILL.md"
            path.write_text(
                re.sub(r"(?m)^description: .*$", "description: " + description,
                       path.read_text(encoding="utf-8")),
                encoding="utf-8")
        return rr.render(skill_dir), skill_dir

    def over_cap(self) -> str:
        return " ".join(f"trigger{n} phrase" for n in range(vs.DESCRIPTION_WORDS_FAIL))

    def test_when_to_use_section_is_shaded_over_its_whole_span(self):
        page, _ = self.render("# H\n\n## When to use\n\nUse it for X.\nUse it for Y.\n\n## Go\n\nRun.\n")
        self.assertEqual(shaded(page, "redundant"), [8, 9, 10, 11, 12])

    def test_when_to_use_section_is_listed_as_certain(self):
        page, _ = self.render("# H\n\n## When to use\n\nUse it.\n")
        self.assertIn('class="pick redundant certain"', page)

    def test_when_not_to_use_is_neither_shaded_nor_listed(self):
        page, _ = self.render("# H\n\n## When not to use\n\nSkip it.\n")
        self.assertEqual(shaded(page, "redundant"), [])
        self.assertNotIn('class="pick redundant', page)

    def test_over_cap_description_is_shaded_and_listed(self):
        page, _ = self.render("# H\n\nRun it.\n", self.over_cap())
        self.assertEqual(shaded(page, "desc"), [3])
        self.assertIn('class="pick desc certain"', page)
        self.assertIn("hard cap", page)

    def test_description_inside_the_ceiling_is_not_shaded(self):
        page, _ = self.render("# H\n\nRun it.\n")
        self.assertEqual(shaded(page, "desc"), [])
        self.assertNotIn('class="pick desc', page)

    def test_the_worst_finding_leads_the_one_ranked_list(self):
        # One list, no headed groups: a certain finding tops it whatever kind it is, and a possible one sits last.
        page, _ = self.render("# H\n\n## When to use\n\n" + BLOB + "\n")
        self.assertNotIn('class="sub">Fix first', page)
        self.assertNotIn('class="sub">Units to compress', page)
        kinds = re.findall(r'<tr class="pick \w+ (\w+)"', page.split('<h2>Structure')[1])
        self.assertEqual(kinds, sorted(kinds, key=lambda c: rr.RANK[c]))
        self.assertEqual(kinds[0], "certain")

    def test_both_rules_reach_the_brief_with_their_reason(self):
        page, _ = self.render("# H\n\n## When to use\n\nUse it.\n", self.over_cap())
        brief = html.unescape(re.search(r'<pre id="brief" hidden>(.*?)</pre>', page, re.DOTALL).group(1))
        self.assertIn("description-length", brief)
        self.assertIn("when-to-use", brief)
        self.assertIn("every turn of every session", brief)

    def test_spec_findings_list_with_the_rest_rather_than_in_their_own_cell(self):
        page, _ = self.render("# H\n\nRun it.\n", self.over_cap())
        self.assertNotIn("<h2>Spec</h2>", page)
        self.assertNotIn('<ul class="spec">', page)
        # The brief is text for another agent and states the spec result in full; the page itself must not print the
        # description error twice, once as its own row and once as a spec line beside it.
        visible = page.split('<pre id="brief"')[0]
        self.assertEqual(len(re.findall(r"the checklist caps it at", visible)), 0)
        self.assertEqual(len(re.findall(r'class="pick desc certain"', visible)), 1)

    def test_a_spec_row_is_not_clickable_since_it_has_nowhere_to_jump(self):
        page, _ = self.render("# H\n\nRun it.\n")
        for row in re.findall(r'<tr class="pick spec[w]? \w+"[^>]*>', page):
            self.assertNotIn("data-goto", row)

    def test_both_are_certain_rather_than_possible(self):
        page, _ = self.render("# H\n\n## When to use\n\nUse it.\n", self.over_cap())
        self.assertNotIn('class="pick redundant possible"', page)
        self.assertNotIn('class="pick desc possible"', page)

    def test_a_prose_table_is_shaded_and_labelled(self):
        cell = "a sentence long enough to be prose, not a value"
        page, _ = self.render("# H\n\n| a | b |\n| --- | --- |\n| %s | x |\n\nAfter.\n" % cell)
        self.assertEqual(shaded(page, "table"), [8, 9, 10])
        self.assertIn('data-label="1 prose cells, table"', page)
        self.assertIn('class="pick table probable"', page)
        # The count column is fixed-width; a multi-word suffix wrapped and doubled the row height.
        self.assertIn('<td class="n">1c</td>', page)

    def test_a_table_of_short_values_is_not_shaded(self):
        page, _ = self.render("# H\n\n| a | b |\n| --- | --- |\n| Read | Write |\n\nAfter.\n")
        self.assertEqual(shaded(page, "table"), [])

    def test_a_long_fence_shades_on_the_probable_step(self):
        # The pale grey it used to take was invisible at reading distance; blob, table and code now share the
        # orange step and are told apart by the margin label.
        page, _ = self.render("# H\n\n" + FENCE + "\n")
        self.assertIn(".l.blob, .l.code, .l.table, .l.descw { background: #ffe4bd;", page)
        self.assertNotIn(".l.code { background: #f4f4f4", page)
        self.assertIn('data-label="12L code"', page)

    def test_the_page_stays_balanced_with_both_findings(self):
        page, _ = self.render("# H\n\n## When to use\n\nUse it.\n", self.over_cap())
        parser = Balance()
        parser.feed(page)
        self.assertEqual(parser.mismatched, [])


class VerdictTests(unittest.TestCase):
    """The headline judges every cell, so a great budget cannot read as a great skill."""

    def render(self, body, agent=None, spec=([], [])):
        # Spec checks are stubbed, or a machine without skills-ref would note its skipped checks under every verdict.
        patch = unittest.mock.patch.object(rr, "spec_findings", return_value=spec)
        patch.start()
        self.addCleanup(patch.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body), agent=agent)

    def verdict(self, page):
        found = re.search(r'<div class="verdict[^"]*">([^<]+?)(?: <small>|</div>)', page)
        self.assertIsNotNone(found)
        return found.group(1)  # pyright: ignore

    def test_a_clean_skill_passes(self):
        self.assertEqual(self.verdict(self.render("# H\n\nShort.\n")), "Pass")

    def test_a_great_budget_with_a_spec_error_fails(self):
        page = self.render("# H\n\nShort.\n", spec=(["name does not match the directory"], []))
        self.assertIn('<span class="band great">Great</span>', page)
        self.assertEqual(self.verdict(page), "Fail")
        self.assertIn("<li><b>structure</b> name does not match the directory</li>", page)

    def test_a_description_over_the_hard_cap_fails(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nShort.\n")
        md = skill_dir / "SKILL.md"
        md.write_text(md.read_text().replace(vs.skill_description(skill_dir), "word " * 130))
        with unittest.mock.patch.object(rr, "spec_findings", return_value=([], [])):
            self.assertEqual(self.verdict(rr.render(skill_dir)), "Fail")

    def test_an_always_loaded_fact_needs_work(self):
        page = self.render("# H\n\nls" + chr(0xA0) + "-la\n")
        self.assertEqual(self.verdict(page), "Needs work")
        self.assertIn("<b>wording</b> invisible character", page)

    def test_one_flagged_phrase_passes_as_a_judgement(self):
        page = self.render("# H\n\nA comprehensive plan.\n")
        self.assertEqual(self.verdict(page), "Pass")
        self.assertIn("1 to judge, none blocking", page)

    def test_below_the_hit_floor_a_high_rate_still_passes(self):
        self.assertEqual(self.verdict(self.render("# H\n\nA comprehensive plan, comprehensive.\n")), "Pass")

    def test_a_no_op_habit_needs_work(self):
        page = self.render("# H\n\nA comprehensive plan. A comprehensive test. A comprehensive fix.\n")
        self.assertEqual(self.verdict(page), "Needs work")
        self.assertIn("3 lexical no-ops", page)

    def test_a_signal_in_a_reference_never_lowers_the_verdict(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nRead [ref](references/ref.md).\n")
        (skill_dir / "references" / "ref.md").write_text("# R\n\n" + BLOB + "\n")
        with unittest.mock.patch.object(rr, "spec_findings", return_value=([], [])):
            self.assertEqual(self.verdict(rr.render(skill_dir)), "Pass")

    def test_a_blob_in_skill_md_needs_work(self):
        self.assertEqual(self.verdict(self.render("# H\n\n" + BLOB + "\n")), "Needs work")

    def test_skipped_spec_checks_are_noted_rather_than_counted(self):
        page = self.render("# H\n\nShort.\n", spec="PyYAML")
        self.assertEqual(self.verdict(page), "Pass")
        self.assertIn("Spec checks did not run here", page)

    def test_without_findings_there_is_no_agent_cell_or_chip(self):
        page = self.render("# H\n\nShort.\n")
        self.assertNotIn("<u>agent review</u>", page)
        self.assertNotIn("<h2>Agent review</h2>", page)

    def test_a_too_short_description_needs_work(self):
        # The validator lists it under FACTS; spec_rows used to drop it as a duplicate of a description row that only
        # exists for a long description.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nShort.\n")
        md = skill_dir / "SKILL.md"
        md.write_text(md.read_text().replace(vs.skill_description(skill_dir), "Use when doing things."))
        _, warnings = vs.description_findings(vs.skill_description(skill_dir))
        with unittest.mock.patch.object(rr, "spec_findings", return_value=([], warnings)):
            page = rr.render(skill_dir)
        self.assertEqual(self.verdict(page), "Needs work")
        self.assertIn("Description is 4 words", page.split('<pre id="brief"')[0])

    def test_the_verdict_and_its_reasons_are_in_the_brief(self):
        page = self.render("# H\n\nShort.\n", spec=(["bad name"], []))
        self.assertIn("Verdict: Fail (structure: bad name).", html.unescape(page))


class AgentFindingTests(unittest.TestCase):
    def render(self, body, agent, themes=(), approach=""):
        patch = unittest.mock.patch.object(rr, "spec_findings", return_value=([], []))
        patch.start()
        self.addCleanup(patch.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return rr.render(build_skill(Path(tmp.name), body), agent=agent, themes=themes, approach=approach)

    def test_the_approach_sits_under_the_verdict_above_the_themes(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("judgement", "x")], ["Too long."],
                           approach="Solves X. I would use one script; the skill chains three skills.")
        panel = page[page.index('<div class="panel">'):]
        self.assertLess(panel.index("<h2>Verdict</h2>"), panel.index('<section class="cell approach">'))
        self.assertLess(panel.index('<section class="cell approach">'), panel.index('<section class="cell themes">'))
        self.assertIn("I would use one script; the skill chains three skills.", panel)

    def test_no_approach_cell_without_one(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "x")])
        self.assertNotIn('class="cell approach"', page)
        self.assertNotIn("Approach:", html.unescape(page))

    def test_the_approach_is_escaped(self):
        page = self.render("# H\n\nShort.\n", [], approach="<script>x</script>")
        self.assertNotIn("<script>x</script>", page)

    def test_the_brief_leads_with_the_approach_before_the_themes(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "Dup.")], ["Too long."],
                           approach="Matches how I would solve it.")
        text = html.unescape(page[page.index('<pre id="brief"'):])
        self.assertLess(text.index("Approach: Matches how I would solve it."), text.index("Themes:"))

    def test_the_brief_asks_before_a_judgement_call_that_changes_behaviour(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("judgement", "Replace the chain with one script.")])
        text = html.unescape(page[page.index('<pre id="brief"'):])
        header = next(line for line in text.splitlines() if line.startswith("Agent review findings"))
        self.assertIn("ask the user before applying one that changes what the skill does", header)

    def test_themes_sit_under_the_verdict_above_the_evidence(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "x")], ["Too long.", "Repeats itself."])
        panel = page[page.index('<div class="panel">'):]
        self.assertLess(panel.index("<h2>Verdict</h2>"), panel.index('<section class="cell themes">'))
        self.assertLess(panel.index('<section class="cell themes">'), panel.index("<h2>Token budget</h2>"))
        self.assertIn("<li>Too long.</li><li>Repeats itself.</li>", page)

    def test_under_themes_the_verdict_counts_its_reasons_by_cell(self):
        agent = [rm.AgentFinding("primer", "One."), rm.AgentFinding("spec", "Two.")]
        themed = self.render("# H\n\nShort.\n", agent, ["Too long."])
        self.assertIn('<div class="rate">2 agent review</div>', themed)
        self.assertNotIn('<ul class="reasons">', themed)
        self.assertIn('<ul class="reasons">', self.render("# H\n\nShort.\n", agent))

    def test_no_themes_cell_without_themes(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "x")])
        self.assertNotIn('class="cell themes"', page)
        self.assertNotIn("Themes:", html.unescape(page))

    def test_agent_findings_may_change_behaviour_in_the_brief(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "Step 3 reads a file step 2 never writes.")])
        self.assertIn("has to survive, except where an agent review finding below says the behaviour is wrong.",
                      html.unescape(page))

    def test_themes_are_escaped(self):
        page = self.render("# H\n\nShort.\n", [], ["<script>x</script>"])
        self.assertNotIn("<li><script>", page)

    def test_the_brief_leads_with_themes_before_the_findings(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "Dup.")], ["Too long."])
        text = html.unescape(page[page.index('<pre id="brief"'):])
        self.assertLess(text.index("Themes:\n- Too long."), text.index("Agent review findings"))

    def test_a_spec_grade_fails_an_otherwise_clean_skill(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("spec", "Name does not match the directory.")])
        self.assertIn('<div class="verdict certain">Fail <small>with 1 finding</small></div>', page)
        self.assertIn("<li><b>agent review</b> Name does not match the directory.</li>", page)

    def test_a_primer_grade_blocks_as_the_primer_says(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "Duplicates the reference.")])
        self.assertIn('<div class="verdict certain">Fail <small>', page)

    def test_fails_counts_only_the_findings_it_rests_on(self):
        page = self.render("# H\n\nA comprehensive plan.\n", [rm.AgentFinding("spec", "One."),
                                                              rm.AgentFinding("primer", "Two."),
                                                              rm.AgentFinding("judgement", "Three.")])
        self.assertIn("Fail <small>with 2 findings</small>", page)

    def test_only_fails_carries_a_count(self):
        page = self.render("# H\n\n" + BLOB + "\n", [])
        self.assertIn('<div class="verdict probable">Needs work</div>', page)

    def test_a_judgement_call_alone_passes(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("judgement", "Could split the branch.")])
        self.assertRegex(page, r'<div class="verdict[^"]*">Pass</div>')

    def test_rows_rank_worst_grade_first_and_jump_to_their_line(self):
        page = self.render("# H\n\nShort.\n", [
            rm.AgentFinding("judgement", "Later.", where="SKILL.md:6"),
            rm.AgentFinding("spec", "First.", where="SKILL.md:8", fix="Rename it.", cite="Spec"),
        ])
        self.assertLess(page.index(">First.<"), page.index(">Later.<"))
        self.assertIn('<tr class="pick agent certain" data-goto="L-0-8">', page)
        self.assertIn("<small><b>Spec</b> Rename it.</small>", page)

    def test_a_where_outside_the_loaded_files_is_not_clickable(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "Stray.", where="notes.md:3")])
        self.assertIn('<tr class="pick agent probable"><td class="n">primer</td>', page)

    def test_the_location_sits_under_the_finding_not_in_a_column(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "Stray.", where="assets/a_long_template_name.tex:142")])
        self.assertIn('<td>Stray.<small class="at">assets/a_long_template_name.tex:142</small></td>', page)

    def test_findings_are_escaped(self):
        page = self.render("# H\n\nShort.\n", [rm.AgentFinding("primer", "<script>x</script>")])
        self.assertNotIn("<script>x</script>", page)

    def test_the_brief_lists_each_finding_with_its_fix(self):
        page = self.render("# H\n\nShort.\n", [
            rm.AgentFinding("primer", "Duplicates the reference.", where="SKILL.md:6", fix="Cut it.",
                            cite="Failure Modes: Duplication")])
        self.assertIn("- [primer] SKILL.md:6: Duplicates the reference. Fix: Cut it. "
                      "(Failure Modes: Duplication)", html.unescape(page))

    def test_an_empty_array_still_shows_the_cell(self):
        page = self.render("# H\n\nShort.\n", [])
        self.assertIn("The agent passed no findings.", page)
        self.assertIn("<b>Pass</b><u>agent review</u><em>clean</em>", page)


class HardWrapPageTests(unittest.TestCase):
    def render(self, body):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with unittest.mock.patch.object(rr, "spec_findings", return_value=([], [])):
            return rr.render(build_skill(Path(tmp.name), body))

    def test_one_possible_row_per_file_shading_every_unit(self):
        page = self.render("# H\n\nOne sentence\ncarried on.\n\nAnother\nwrapped one.\n")
        self.assertEqual(len(re.findall(r'<tr class="pick wrap possible"', page)), 1)
        self.assertIn("2 paragraphs or list items wrapped by hand", page)
        self.assertEqual(shaded(page, "wrap"), [8, 9, 11, 12])
        self.assertIn('data-label="2L wrapped"', page)

    def test_every_shaded_unit_jumps_back_to_the_one_row(self):
        page = self.render("# H\n\nOne sentence\ncarried on.\n\nAnother\nwrapped one.\n")
        row = re.search(r'<tr class="pick wrap possible" id="(R\d+)"', page)
        self.assertIsNotNone(row)
        self.assertEqual(len(re.findall(r'data-back="%s"' % row.group(1), page)), 4)  # pyright: ignore

    def test_it_never_lowers_the_verdict(self):
        page = self.render("# H\n\nOne sentence\ncarried on.\n")
        self.assertRegex(page, r'<div class="verdict[^"]*">Pass</div>')


class DescriptionCapTests(unittest.TestCase):
    """Past the soft ceiling is a warning on the probable step; past the hard cap the validator fails it."""

    def render(self, words):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        skill_dir = build_skill(Path(tmp.name), "# H\n\nShort.\n")
        md = skill_dir / "SKILL.md"
        md.write_text(md.read_text().replace(vs.skill_description(skill_dir), " ".join(["word"] * words)))
        with unittest.mock.patch.object(rr, "spec_findings", return_value=([], [])):
            return rr.render(skill_dir)

    def test_the_caps_are_55_and_70(self):
        self.assertEqual((vs.DESCRIPTION_WORDS_WARN, vs.DESCRIPTION_WORDS_FAIL), (55, 70))

    def test_at_the_hard_cap_it_is_a_warning(self):
        page = self.render(vs.DESCRIPTION_WORDS_FAIL)
        self.assertIn('<tr class="pick descw probable"', page)
        self.assertIn('class="l descw lead"', page)
        self.assertRegex(page, r'<div class="verdict probable">Needs work</div>')

    def test_past_the_hard_cap_it_fails(self):
        page = self.render(vs.DESCRIPTION_WORDS_FAIL + 1)
        self.assertIn('<tr class="pick desc certain"', page)
        self.assertRegex(page, r'<div class="verdict certain">Fail <small>')

    def test_the_validator_agrees(self):
        self.assertEqual(vs.description_findings(" ".join(["w"] * 70))[0], [])
        self.assertNotEqual(vs.description_findings(" ".join(["w"] * 71))[0], [])


class AssessTests(unittest.TestCase):
    """Each branch of assess(), fed hand-built findings, so a level change shows here before it shows on a page."""

    GREAT = ("Great", True, False, 3000)

    def levels(self, found=(), budget=GREAT, agent=None, emphasis=None, words=1000):
        return [(i.level, i.cell) for i in rr.assess(budget, list(found), agent, emphasis, words)]

    def block(self, kind, where="SKILL.md:6", size=120):
        return rm.Finding(rule=rr.BLOCK_RULE.get(kind, kind), n=1, unit="u", example=where, kind=kind,
                          what="x", size=size, where=where)

    def term(self, rule, n=1):
        return rm.Finding(rule=rule, n=n, unit="use", example="t", kind="filler", what="t", size=n, term="t")

    def test_budget_levels_follow_the_validator(self):
        self.assertEqual(self.levels(budget=("Poor", True, False, 13000)), [("fail", "budget")])
        self.assertEqual(self.levels(budget=("OK", True, False, 10000)), [("work", "budget")])
        self.assertEqual(self.levels(budget=("OK", False, False, 10000)), [("judge", "budget")])
        self.assertEqual(self.levels(budget=("Poor", True, True, 13000)), [])

    def test_description_over_the_ceiling_needs_work_and_over_the_cap_fails(self):
        self.assertEqual(self.levels([self.block("descw", size=vs.DESCRIPTION_WORDS_FAIL)]), [("work", "structure")])
        self.assertEqual(self.levels([self.block("desc", size=vs.DESCRIPTION_WORDS_FAIL + 1)]),
                         [("fail", "structure")])

    def test_facts_need_work(self):
        for f in (self.block("redundant"), self.block("blob"), self.block("specw"), self.term("invisible")):
            self.assertEqual(self.levels([f])[0][0], "work", f.kind)

    def test_possible_rules_and_punctuation_never_raise_the_verdict(self):
        for rule in ("chat-residue", "honest-framing", "metaphor-tic-carries", "measured-not-guessed", "vague-referent",
                     "smart-punctuation", "double-dash"):
            self.assertEqual(self.levels([self.term(rule, 40)], words=100), [("judge", "wording")], rule)

    def test_reference_blobs_need_work_only_from_the_warning_count(self):
        ref = self.block("blob", where="references/r.md:3")
        self.assertEqual(self.levels([ref] * (vs.REF_BLOB_WARN - 1)), [("judge", "structure")] * (vs.REF_BLOB_WARN - 1))
        self.assertIn(("work", "structure"), self.levels([ref] * vs.REF_BLOB_WARN))

    def test_bold_needs_work_only_when_abused(self):
        self.assertEqual(self.levels(emphasis={"band": "ABUSED", "rate": 13.0}), [("work", "wording")])
        self.assertEqual(self.levels(emphasis={"band": "SLOPPY", "rate": 7.0}), [("judge", "wording")])

    def test_no_ops_need_work_by_rate_and_floor(self):
        self.assertEqual(self.levels([self.term("puffery", 3)], words=1500), [("work", "wording")])
        self.assertEqual(self.levels([self.term("puffery", 3)], words=2000), [("judge", "wording")])
        self.assertEqual(self.levels([self.term("puffery", 2)], words=100), [("judge", "wording")])

    def test_signals_are_judged(self):
        for f in (self.block("code"), self.block("table"), self.block("dense"), self.term("americanism")):
            self.assertEqual([lvl for lvl, _ in self.levels([f])], ["judge"], f.kind)


class LoadAgentFindingsTests(unittest.TestCase):
    def load(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write(text)
        self.addCleanup(lambda: os.unlink(fh.name))
        return rr.load_agent_findings(fh.name)

    def test_optional_fields_default_empty(self):
        self.assertEqual(self.load('[{"grade": "spec", "finding": "x"}]'),
                         ([rm.AgentFinding("spec", "x")], [], ""))

    def test_rejects_an_unknown_grade(self):
        with self.assertRaisesRegex(ValueError, "entry 0.*grade"):
            self.load('[{"grade": "major", "finding": "x"}]')

    def test_rejects_a_non_string_grade_without_a_traceback(self):
        with self.assertRaisesRegex(ValueError, "entry 0.*grade"):
            self.load('[{"grade": ["spec"], "finding": "x"}]')

    def test_rejects_a_missing_finding(self):
        with self.assertRaisesRegex(ValueError, "entry 1"):
            self.load('[{"grade": "spec", "finding": "x"}, {"grade": "spec"}]')

    def test_an_object_carries_themes_beside_the_findings(self):
        self.assertEqual(self.load('{"themes": [" Too long. "], "findings": [{"grade": "spec", "finding": "x"}]}'),
                         ([rm.AgentFinding("spec", "x")], ["Too long."], ""))

    def test_an_object_carries_an_approach_summary(self):
        self.assertEqual(self.load('{"approach": " Fits the problem. ", "findings": []}'), ([], [], "Fits the problem."))

    def test_rejects_an_approach_that_is_not_a_string(self):
        with self.assertRaisesRegex(ValueError, '"approach" must be a string'):
            self.load('{"approach": ["x"], "findings": []}')

    def test_rejects_an_unknown_top_level_key(self):
        with self.assertRaisesRegex(ValueError, "unknown key summary"):
            self.load('{"summary": [], "findings": []}')

    def test_rejects_themes_that_are_not_strings(self):
        with self.assertRaisesRegex(ValueError, "themes"):
            self.load('{"themes": [{"theme": "x"}], "findings": []}')

    def test_rejects_more_themes_than_the_cap(self):
        with self.assertRaisesRegex(ValueError, "6 themes, at most 5"):
            self.load('{"themes": ["a", "b", "c", "d", "e", "f"], "findings": []}')

    def test_rejects_a_scalar_at_the_top(self):
        with self.assertRaisesRegex(ValueError, "array"):
            self.load('"x"')

    def test_rejects_invalid_json(self):
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            self.load("[")

    def test_rejects_invalid_utf8_as_bad_json(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as fh:
            fh.write(b'[{"grade": "spec", "finding": "\xff"}]')
        self.addCleanup(lambda: os.unlink(fh.name))
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            rr.load_agent_findings(fh.name)

    def test_rejects_an_unknown_key_by_name(self):
        with self.assertRaisesRegex(ValueError, "entry 0.*location"):
            self.load('[{"grade": "spec", "finding": "x", "location": "SKILL.md:9"}]')

    def test_a_byte_order_mark_is_accepted(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as fh:
            fh.write(b'\xef\xbb\xbf[{"grade": "spec", "finding": "x"}]')
        self.addCleanup(lambda: os.unlink(fh.name))
        self.assertEqual(rr.load_agent_findings(fh.name), ([rm.AgentFinding("spec", "x")], [], ""))

    def test_stdin_is_utf8_whatever_the_console_code_page(self):
        raw = '[{"grade": "spec", "finding": "café"}]'.encode()
        with unittest.mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(raw), encoding="cp1252")):
            self.assertEqual(rr.load_agent_findings("-"), ([rm.AgentFinding("spec", "café")], [], ""))


class GotoForTests(unittest.TestCase):
    def test_a_forward_slash_finding_lands_on_a_backslash_key(self):
        with unittest.mock.patch.object(rr.os, "sep", "\\"):
            goto = rr.goto_for("references/x.md:12", {"SKILL.md": 0, "references\\x.md": 1})
        self.assertEqual(goto, rr.anchor(1, 12))


if __name__ == "__main__":
    unittest.main()
