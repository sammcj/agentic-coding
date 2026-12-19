#!/usr/bin/env python3
"""Label-shaped checks for the rewrite-slop skill: names and slogans a document coins instead of saying the plain thing.

check_output.py imports this. RULES joins its REPORT list, so the regexes get the same code skipping and wrap handling as
every other rule. spans() is the coined-label check, which counts phrases across the whole document and so is no regex.
"""

import itertools
import re
from collections import Counter, defaultdict

from syntax import CODE

_LIST = r"(?:[-*+\N{BULLET}]|\d+[.)])[ \t]+"


def _label(phrase):
    """A phrase in label position: a heading, a bold lead (in a list or a table), a table's first cell, a bullet lead
    followed by its sentence, or a short line on its own with no full stop (a heading in text extracted from a PDF or a
    Word file). The short-line form must not run on into a lowercase line, which is hard-wrapped prose."""
    return (r"(?m)^[ \t]*(?:#{1,6}[ \t]+(?:\d+[.)][ \t]+)?%(p)s[ \t]*$"
            r"|(?:%(l)s|\|[ \t]*)?(?:\*\*|__)%(p)s[.:]?(?:\*\*|__)"
            r"|\|[ \t]*%(p)s[ \t]*\|"
            r"|%(l)s%(p)s(?=[.:][ \t]+[A-Z]|[ \t]+-[ \t]+\w)"
            r"|(?=[^\n]{1,45}$)%(p)s[ \t]*$(?!\n[ \t]*[a-z]))") % {"p": phrase, "l": _LIST}


# Spaces are written [ \t] because check_output widens a literal space to match a hard wrap, and a label is one line.
# At most two words before "by": "Compliance by design" and "No persistence by default" are slogans, while "Hidden
# slides are excluded by default" is a sentence.
_SLOGAN = (r"(?:[A-Z][\w'-]*(?:[ \t][\w'-]+)?[ \t](?i:by[ \t](?:design|default))"
           r"|(?:Built|Designed|Made)[ \t](?i:for|to)[ \t][\w' \t-]{1,30}?"
           r"|(?:One|A[ \t][Ss]ingle|Single)[ \t](?i:source[ \t]of[ \t]truth))")
# "X, not Y" in label position. The position is what keeps it apart from a sentence such as "Send it to Sam, not the
# team lead."
_CLIPPED = r"[A-Z][\w'/ \t-]{0,40}?,[ \t](?i:not)[ \t][\w'/ \t-]{1,40}?"

RULES = [
    ("slogan-label", _label(_SLOGAN), None),
    ("clipped-antithesis", _label(_CLIPPED), None),
    # The copula form can sit mid-sentence: "One View is a lens, not a store."
    ("clipped-antithesis", (r"(?i)\b(?:is|are|was|were|it['\N{RIGHT SINGLE QUOTATION MARK}]s) (?:a|an|the) [\w-]+(?: [\w-]+)?, "
                            r"not (?:a|an|the) [\w-]+"), None),
    # A phrase that announces the next clause instead of stating it. Narrow on purpose, since a colon after "the key"
    # or "the rule" is otherwise ordinary.
    ("setup-colon", (r"(?i)\b(?:the (?:rule|answer|fix|idea|logic|reason|test) is (?:simple|this|straightforward)"
                     r"|the key (?:[a-z]+ )?(?:move|insight|idea|point|thing|shift|takeaway|difference|question|lesson)"
                     r"|the (?:short|simple) answer|the bottom line"
                     r"|here['\N{RIGHT SINGLE QUOTATION MARK}]s the (?:thing|deal|catch|kicker|twist))[ \t]*:"), None),
]

# A phrase used once or twice is a description. By the third use the document is treating it as a name.
LABEL_LEAST = 3

# Words borrowed from another field to name a part of a system: a body part, a physical structure or a record book
# ("identity spine", "trust fabric", "demand ledger"), and product, which data-mesh writing applies to any table
# ("audience product"). Lever and seam are absent: Tier 2's register density counts them. A noun counts only as the
# phrase's second word and a modifier only as its first, so "signal handler" and "product supports" stay out.
#
# A borrowed word is the whole test. Also counting phrases a document sets up as a name (a bold lead, a table's first
# column) flagged 187 of 600 markdown files on this machine, nearly all of them the document's ordinary subject
# vocabulary ("bounding boxes", "mcp server").
BORROWED_NOUNS = frozenset("""spine backbone ledger lens fabric rail rails runway flywheel muscle glue plumbing scaffold
    scaffolding bedrock playbook guardrail pillar cornerstone keystone compass blueprint signal moat dna
    product""".split())
BORROWED_MODIFIERS = frozenset("thin golden nervous".split())

STOP = frozenset("""a an the and or but nor of to in on at by for with from as into onto over under after before about
    per via than then so if is are was were be been being it its this that these those we our you your they their them
    he she his her not no all any each every some such only own same other more most less least very also just there
    here can will would should could may might must do does did has have had one two three new first last which who
    what when where why how out up off throughout across within between through without against around along
    behind beyond during toward towards upon while because though although""".split())

_WORD = re.compile(r"[A-Za-z][A-Za-z-]*")
# Between two words of one phrase: spaces, or a single hard wrap. Anything else (punctuation, a list marker, a table
# pipe, a blank line) ends the phrase.
_JOIN = re.compile(r"[ \t]+|[ \t]*\n[ \t]*")


def _singular(word):
    if word in BORROWED_NOUNS:  # "rails" and "lens" are the borrowed forms already
        return word
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")) else word


def _key(first, second):
    return first.lower(), _singular(second.lower())


def spans(text):
    """Coined labels as [(start, end, "coined-label", phrase)], one span per use.

    A two-word phrase qualifies when it is used LABEL_LEAST times or more and ends on a borrowed noun or opens on a
    borrowed modifier.
    """
    masked = CODE.sub(lambda m: " " * (m.end() - m.start()), text)
    words = list(_WORD.finditer(masked))
    uses, forms = defaultdict(list), defaultdict(Counter)
    for a, b in itertools.pairwise(words):
        first, second = a.group(), b.group()
        if not _JOIN.fullmatch(masked, a.end(), b.start()):
            continue
        if min(len(first), len(second)) < 3 or first.lower() in STOP or second.lower() in STOP:
            continue
        key = _key(first, second)
        uses[key].append((a.start(), b.end()))
        forms[key][" ".join((first.lower(), second.lower()))] += 1
    out = []
    for key, where in uses.items():
        if len(where) < LABEL_LEAST or not (key[1] in BORROWED_NOUNS or key[0] in BORROWED_MODIFIERS):
            continue
        phrase = forms[key].most_common(1)[0][0]
        out += [(start, end, "coined-label", phrase) for start, end in where]
    return sorted(out)
