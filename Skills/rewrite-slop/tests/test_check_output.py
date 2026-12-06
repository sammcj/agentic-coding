#!/usr/bin/env python3
"""Behaviour tests for check_output rules reconciled with skill-creator-primer. Standard library only."""

import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import check_output as co


def rules(text):
    return {name for _, name, _ in co.scan(text, co.REPORT)}


class OpenerFiller(unittest.TestCase):
    def test_catches_sentence_initial_filler(self):
        for text in ("Importantly, the cache is warm.", "That said, it works.", "Having said that, it works.",
                     "It is worth noting the cap.", "In light of this, we stop.", "With this in mind, we stop.",
                     "Building on this, we add a retry.", "Does it scale? Additionally, it is cheap.",
                     "It shipped! Moreover, it is cheap.", "- Additionally, it is cheap.",
                     'He said "it works." Additionally, it is cheap.', "It works.  Moreover, it is cheap.",
                     "It is important to note, the cap is low."):
            with self.subTest(text=text):
                self.assertIn("opener-filler", rules(text))

    def test_leaves_mid_sentence_and_literal_use(self):
        for text in ("He left. That said nothing about the cache.", "The test that said nothing passed.",
                     "We kept it, and importantly it held.", "Building on this site began in 1990.",
                     "In light of this ruling, the court adjourned.", "With this in mind the team rewrote it."):
            with self.subTest(text=text):
                self.assertNotIn("opener-filler", rules(text))


class Residue(unittest.TestCase):
    def test_catches_agentic_and_honest_residue(self):
        for text, rule in (("I'll go ahead and add the test.", "chat-residue"),
                           ("Now I'll examine the cache.", "chat-residue"),
                           ("Here is an honest look at the cache.", "honest-framing")):
            with self.subTest(text=text):
                self.assertIn(rule, rules(text))

    def test_double_dash_in_every_prose_shape_is_replaced(self):
        dash = [r for r in co.REVIEW if r[0] == "double-dash"]
        for text, want in (("**Label** -- text", "**Label**, text"), ("See [it](x.md) -- then", "See [it](x.md), then"),
                           ("Line ends --\nnext", "Line ends,\nnext"), ("warm--it", "warm, it")):
            with self.subTest(text=text):
                self.assertEqual(co.apply(text, dash, Counter()), want)
        for text in ("Pass -- --watch to it", "| -- | -- |", "Pages 10--20"):
            with self.subTest(text=text):
                self.assertEqual(co.apply(text, dash, Counter()), text)

    def test_unspaced_double_dash_between_words(self):
        hits = {name for _, name, _ in co.scan("The cache is warm--it holds forty rows.", co.REVIEW)}
        self.assertIn("double-dash", hits)
        for text in ("Run it with check --write first.", "See pages 10--20."):
            with self.subTest(text=text):
                self.assertNotIn("double-dash", {name for _, name, _ in co.scan(text, co.REVIEW)})


class DenseRun(unittest.TestCase):
    def test_dense_run_is_a_read_not_a_fix(self):
        para = " ".join(["The worker reads a batch from the queue and writes each row to the table before acking."] * 7)
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write("\n\n".join([para] * 3) + "\n")
        try:
            out = subprocess.run([sys.executable, co.__file__, fh.name], capture_output=True, text=True).stdout
        finally:
            os.unlink(fh.name)
        dense = [ln for ln in out.splitlines() if "dense-run" in ln and "L" not in ln.split("dense-run")[0][-3:]]
        self.assertTrue(any("? dense-run" in ln for ln in out.splitlines()), out)
        self.assertTrue(dense)
        self.assertTrue(out.splitlines()[-1].endswith("possible"), out.splitlines()[-1])


class Invisible(unittest.TestCase):
    def test_zero_width_characters_are_deleted(self):
        counts = {}
        text = "\ufeffcache\u200b hit\u2060 rate"
        self.assertEqual(co.apply(text, co.SAFE, counts), "cache hit rate")
        self.assertEqual(counts.get("invisible"), 3)

    def test_emoji_joiner_is_kept(self):
        family = "\U0001F468\u200d\U0001F469"
        self.assertEqual(co.apply(family, co.SAFE, {}), family)


class PossibleRigourAndCarries(unittest.TestCase):
    """Signals for the reader to weigh, never fixes: each has a literal use the regex cannot tell apart."""

    def names(self, text):
        return {name for _, name, _ in co.scan(text, co.REPORT)}

    def test_carries_an_abstract_noun_is_a_certain_metaphor_tic(self):
        for text in ("Every sentence carries a claim.", "Drop the clause carrying no information.",
                     "Clauses carrying more than one idea.", "These carry the sentence's grammar.",
                     "The reference carries the procedure.", "Cut what carries nothing.", "It carries the weight of it."):
            with self.subTest(text=text):
                self.assertEqual(self.names(text), {"metaphor-tic"})
        self.assertNotIn("metaphor-tic", co.POSSIBLE)

    def test_carries_any_other_object_is_a_possible_read(self):
        for text in ("The van carries a heavy load.", "The bullet carries the label."):
            with self.subTest(text=text):
                self.assertEqual(self.names(text), {"metaphor-tic-carries"})
        self.assertIn("metaphor-tic-carries", co.POSSIBLE)
        self.assertEqual(self.names("Carry on as before."), set())

    def test_measured_rather_than_guessed_shapes(self):
        for text in ("The threshold was measured rather than guessed.",
                     "The limits are measured, not guessed.",
                     "We counted them instead of guessing.",
                     "Every figure was benchmarked, and not guessed.",
                     "The cap was guessed rather than measured."):
            with self.subTest(text=text):
                self.assertIn("measured-not-guessed", self.names(text))
        self.assertIn("measured-not-guessed", co.POSSIBLE)

    def test_plain_guess_and_measure_are_left_alone(self):
        for text in ("I guessed the answer on the first try.", "We measured the voltage at each pin.",
                     "Take a guess at the total."):
            with self.subTest(text=text):
                self.assertNotIn("measured-not-guessed", self.names(text))

    def test_cli_prints_both_under_the_possible_marker(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write("The van carries a heavy load. The cap was measured rather than guessed.\n")
        try:
            out = subprocess.run([sys.executable, co.__file__, fh.name], capture_output=True, text=True).stdout
        finally:
            os.unlink(fh.name)
        for name in ("metaphor-tic-carries", "measured-not-guessed"):
            hits = [ln for ln in out.splitlines() if name in ln and "(L" in ln]
            self.assertTrue(hits, out)
            self.assertTrue(all(": ? " in ln for ln in hits), out)


class VagueReferentsAndHeadings(unittest.TestCase):
    def names(self, text):
        return {name for _, name, _ in co.scan(text, co.REPORT)}

    def test_vague_referent_is_a_possible_read(self):
        for text in ("The codebase uses multiple names for some of these things.", "Various things can go wrong.",
                     "Some of these are renamed."):
            with self.subTest(text=text):
                self.assertIn("vague-referent", self.names(text))
        self.assertIn("vague-referent", co.POSSIBLE)
        for text in ("Some of these files are generated.", "Things changed after the rename."):
            with self.subTest(text=text):
                self.assertNotIn("vague-referent", self.names(text))

    def test_odd_heading_is_flagged_only_in_a_heading(self):
        for text in ("## Files worth knowing\n", "### The short version\n", "## What you need to know\n",
                     "**Short version:** it works.\n"):
            with self.subTest(text=text):
                self.assertIn("odd-heading", self.names(text))
        self.assertNotIn("odd-heading", co.POSSIBLE)
        for text in ("## Summary\n", "That detail is worth knowing.\n", "## Key files\n"):
            with self.subTest(text=text):
                self.assertNotIn("odd-heading", self.names(text))

    def test_invariant_counts_in_the_adjudication_group(self):
        self.assertIn("invariant", co.GROUPS["adjudication"].split())
        self.assertIn("invariants", co.GROUPS["adjudication"].split())


if __name__ == "__main__":
    unittest.main()
