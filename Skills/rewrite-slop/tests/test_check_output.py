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


if __name__ == "__main__":
    unittest.main()
