#!/usr/bin/env python3
"""Behaviour tests for the label-shaped rules: coined labels, slogan labels, clipped antithesis, setup colons."""

import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
CHECKER = os.path.join(SCRIPTS, "check_output.py")
sys.path.insert(0, SCRIPTS)
import check_output as co  # noqa: E402

DOC = """# Payments rebuild

- **Thin core.** The account spine holds keys and limits. Every service links to the account spine.
- **Edge products.** Each team owns its edge products.
- **Notification Hub.** Sends push messages.

The account spine resolves three account keys. Teams read the thin core through views, and the thin core stays small.
New edge products start from a template. One edge product per use case.

| Component | Purpose |
| --- | --- |
| Trust fabric | Signs requests |

The trust fabric signs requests and the trust fabric rotates keys.

We send direct mail weekly. Direct mail costs more than email, so direct mail is for older customers.
The retry queue drains every minute. The retry queue is capped and the retry queue alerts on lag.
The Notification Hub retries twice. The Notification Hub logs each send.
The golden path is documented once. `thin core` is the module name.
"""


def coined(text):
    return {hit for _, _, name, hit in co.shape_spans(text) if name == "coined-label"}


def names(text):
    return {name for _, name, _ in co.scan(text, co.REPORT)}


class CoinedLabel(unittest.TestCase):
    def test_repeated_metaphor_or_label_phrases_are_reported(self):
        found = coined(DOC)
        for phrase in ("thin core", "account spine", "trust fabric"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, found)
        # Singular and plural count as one phrase.
        self.assertEqual(len({p for p in found if p.startswith("edge product")}), 1)
        self.assertIn("coined-label", co.POSSIBLE)

    def test_ordinary_repeated_phrases_and_proper_names_are_left_alone(self):
        found = coined(DOC)
        for phrase in ("direct mail", "retry queue", "notification hub", "golden path"):
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, found)

    def test_every_use_is_located_and_code_is_skipped(self):
        hits = [s for s in co.shape_spans(DOC) if s[2] == "coined-label" and s[3] == "thin core"]
        # Bullet lead and two prose uses; the inline-code one does not count.
        self.assertEqual(len(hits), 3)

    def test_two_uses_is_below_the_floor(self):
        text = "The account spine holds keys. Every service reads the account spine.\n"
        self.assertEqual(coined(text), set())

    def test_a_preposition_after_the_borrowed_word_is_no_phrase(self):
        text = "The backbone throughout is steady. A backbone throughout helps. Keep the backbone throughout.\n"
        self.assertEqual(coined(text), set())

    def test_plural_borrowed_words_keep_their_form(self):
        text = ("Cards settle over payment rails. The payment rails close at five. New payment rails need approval.\n"
                "Read it through a customer lens. The customer lens is new. Apply the customer lens.\n")
        self.assertEqual(coined(text), {"payment rails", "customer lens"})

    def test_title_case_label_is_counted(self):
        text = "## The Identity Spine\n\nThe Identity Spine maps keys. Teams read the Identity Spine. It is small.\n"
        self.assertIn("identity spine", coined(text))

    def test_borrowed_word_in_the_wrong_position_is_left_alone(self):
        text = ("The product supports SSO. The product supports SAML. The product supports OIDC.\n"
                "A signal handler runs. The signal handler exits. Add a signal handler.\n")
        self.assertEqual(coined(text), set())

    def test_hard_wrapped_phrase_is_counted(self):
        text = "The identity\nspine maps keys. The identity spine is small. Each app reads the identity spine.\n"
        self.assertIn("identity spine", coined(text))

    def test_cli_prints_it_under_the_possible_marker(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write(DOC)
        try:
            out = subprocess.run([sys.executable, CHECKER, fh.name], capture_output=True, text=True).stdout
        finally:
            os.unlink(fh.name)
        hits = [ln for ln in out.splitlines() if "coined-label" in ln and "(L" in ln]
        self.assertTrue(hits, out)
        self.assertTrue(all(": ? " in ln for ln in hits), out)


class SloganLabel(unittest.TestCase):
    def test_slogans_in_label_position(self):
        for text in ("- **Compliance by design.** Exclusions apply first.\n", "## Secure by default\n",
                     "• Measured by default. Every campaign has a holdout.\n",
                     "- Built for people and AI. Every product is described.\n",
                     "- **One source of truth.** Audiences are built in one place.\n",
                     "Built to hand over\n", "## Compliance by Design\n", "## One Source of Truth\n",
                     "## Privacy by Design\n", "| **Compliance by design** | Exclusions apply first |\n",
                     "#### 3. Compliance by design\n", "- Compliance by design - exclusions apply first.\n"):
            with self.subTest(text=text):
                self.assertIn("slogan-label", names(text))
        self.assertIn("slogan-label", co.POSSIBLE)

    def test_literal_use_in_a_sentence_is_left_alone(self):
        for text in ("The flag is off by default.\n", "Records are append-only by design, so edits add a row.\n",
                     "## Default settings\n", "It was built for speed and it shows.\n",
                     "- **Hidden slides are excluded by default.** They stay in the file.\n",
                     "Workers scale out when the queue grows.\nDesigned to handle bursts and\nretries, they never block.\n"):
            with self.subTest(text=text):
                self.assertNotIn("slogan-label", names(text))


    def test_a_label_never_joins_two_lines(self):
        hits = [hit for _, name, hit in co.scan("Status\nEnabled by default\n", co.REPORT) if name == "slogan-label"]
        self.assertTrue(hits)
        self.assertFalse(any("status" in hit.lower() for hit in hits), hits)

    def test_a_plain_finding_inside_a_label_is_kept(self):
        self.assertTrue({"slogan-label", "marketing-adjective"} <= names("## Robust by design\n"))
        self.assertTrue({"clipped-antithesis", "marketing-adjective"} <= names("It is a robust tool, not a toy.\n"))


class ClippedAntithesis(unittest.TestCase):
    def test_label_and_copula_forms(self):
        for text in ("## Built by demand, not up front\n", "Built by demand, not up front\n",
                     "- **Embedded, not thrown over the fence.** Work alongside the team.\n",
                     "- Embedded, not thrown over the fence. Work alongside the team.\n",
                     "One View is a lens, not a store.\n", "It's a guide, not a rulebook.\n",
                     "## Built by Demand, Not Up Front\n"):
            with self.subTest(text=text):
                self.assertIn("clipped-antithesis", names(text))
        self.assertIn("clipped-antithesis", co.POSSIBLE)

    def test_ordinary_contrast_is_left_alone(self):
        for text in ("Send it to Sam, not the team lead.\n", "It ran, but not fast.\n", "Is it cached or not?\n",
                     "The cache is warm, not cold, after a restart.\n",
                     ("The job reads from the replica.\nWrites go to the old primary, not the replica that clients read from\n"
                      "during a failover.\n")):
            with self.subTest(text=text):
                self.assertNotIn("clipped-antithesis", names(text))


class SetupColon(unittest.TestCase):
    def test_announcing_setups_are_flagged(self):
        for text in ("The rule is simple: build only what a campaign needs.",
                     "The key design move: files come from one place.",
                     "The short answer: no.", "Here's the thing: it never shipped.", "The bottom line: it works."):
            with self.subTest(text=text):
                self.assertIn("setup-colon", names(text))
        self.assertNotIn("setup-colon", co.POSSIBLE)

    def test_plain_colons_are_left_alone(self):
        for text in ("The rule is simple to state.", "Here's the file: notes.md", "The key rotates daily: check it.",
                     "The answer is 42."):
            with self.subTest(text=text):
                self.assertNotIn("setup-colon", names(text))


class NeverGuessed(unittest.TestCase):
    def test_never_guessed_is_the_same_rigour_claim(self):
        self.assertIn("measured-not-guessed", names("Links are deterministic, never guessed."))
        self.assertNotIn("measured-not-guessed", names("I never guessed the ending."))
        self.assertNotIn("measured-not-guessed", names("She tried twice and never guessed the answer."))


class HtmlReport(unittest.TestCase):
    def test_every_new_rule_explains_itself_on_the_page(self):
        import report_model as rm

        for name in ("coined-label", "slogan-label", "clipped-antithesis", "setup-colon"):
            with self.subTest(name=name):
                self.assertIn(name, rm.WHY)


if __name__ == "__main__":
    unittest.main()
