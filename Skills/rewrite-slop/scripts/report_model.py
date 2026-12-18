"""What render_report's page shows, minus the HTML: each finding and how it ranks, the reviewer's findings, and the
brief. The page and the copied brief both read these, so neither can say something the other does not."""

import json
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_output as co
import syntax

# How sure the checker is, per rule. SAFE and REVIEW are mechanical (a smart quote is a smart quote), REPORT is a
# pattern the reader confirms, and POSSIBLE carries a caveat whatever list the rule came from. The sentence-shape rules
# from syntax.py are only in POSSIBLE.
CONFIDENCE: dict[str, str] = {}
for _rules, _how in ((co.SAFE, "certain"), (co.REVIEW, "certain"), (co.REPORT, "probable")):
    for _rule in _rules:
        CONFIDENCE.setdefault(_rule[0], _how)
for _name in co.POSSIBLE:
    CONFIDENCE[_name] = "possible"

# The key under the findings, pale to red. The page is read away from the rubric.
LEGEND = [
    ("possible", "maybe"),
    ("probable", "likely"),
    ("certain", "slopperific"),
]

# The copied brief is read by an agent with a context budget, so it stays about a page: the kinds worth acting on, with
# a few instances of each to find them by.
BRIEF_MAX, BRIEF_EXAMPLES = 12, 6

# Line-level rule names say nothing to someone reading the page without the rubric open beside it.
EXPLAIN = {
    "break-before-heading": "--- rule sitting directly above a heading",
    "title-case-heading": "heading Written In Title Case",
    "wide-table-cell": "table cell holding prose",
}

# One line per rule, saying what it caught and why that is worth changing. The page is read away from the rubric, and a
# rule name alone leaves the reader to guess whether a hit is a typographic artefact or a habit of thought.
WHY = {
    "arrow-bullet": "An arrow used as a bullet. Use a list.",
    "chat-residue": "Assistant talk left in the draft. The reader is not in a chat.",
    "cite-marker": "A citation marker from the tool that generated this, not from the source.",
    "corpus-noun": "\"Corpus\" for an ordinary set of documents. Say what they are.",
    "emphasis-verb": "Underscores, emphasises: a verb standing in for \"shows\". Say what it shows.",
    "landing-sentence": "A short closing sentence performing profundity after longer ones. Cut it, "
                        "or fold it into the sentence before.",
    "contrast-pair": "\"X is Y. Z is not.\" with the predicate clipped off for effect. Say what Z is.",
    "tag-clause": "A sentence ending on \", and we should\": an afterthought tagged on for "
                  "rhythm. End on the claim.",
    "anaphora": "Three or more sentences in a row opening on the same word. Vary one.",
    "landing-habit": "Short closers at a rate that makes them the habit rather than the "
                     "emphasis: over %.1f per 1000 words." % syntax.LANDING_RATE,
    "flat": "A paragraph with no subordinate clause: one idea per sentence, set side by side. "
            "A third of paragraphs like this is ordinary; the tell is most of them.",
    "new-number": "A number the original does not contain. The rewrite may not add facts.",
    "new-time": "A \"last week\" the original does not contain. The rewrite may not add facts.",
    "new-anecdote": "An \"I noticed\" the original does not contain. The rewrite may not add facts.",
    "new-name": "A name the original does not contain. The rewrite may not add facts.",
    "double-dash": "Two hyphens standing in for a dash. Repunctuate the sentence.",
    "ellipsis": "A trailing-off ellipsis. Finish the sentence or cut it.",
    "em-dash": "An em dash. Comma, full stop or brackets, as the sentence needs.",
    "emoji": "An emoji in expository prose.",
    "en-dash": "An en dash outside a numeric range.",
    "en-dash-range": "An en dash in a numeric range. A hyphen carries it.",
    "filler-verb": "A verb that sounds like work and does none. Say the action.",
    "honest-framing": "Framing an answer as the honest one implies the others were not.",
    "json-tail": "A fragment of the generating tool's output, left in the text.",
    "marketing-adjective": "Praise in place of a fact. State what it does.",
    "math-unicode": "Unicode maths characters used as bold or italic. Use markdown.",
    "metaphor-tic-carries": "\"Carries the\" giving a document or check the work: say holds, lists or describes.",
    "vague-referent": "\"Some of these things\": the reader has to ask which. Name them, or cut the sentence.",
    "odd-heading": "A heading in chat register (\"Files worth knowing\", \"Short version\"). Use the plain label: "
                   "\"Key files\", \"Summary\".",
    "measured-not-guessed": "\"Measured rather than guessed\": rigour claimed by contrast with a method nobody proposed. "
                            "Give the method or the number.",
    "coined-label": "A name the document made up for its own part (\"identity spine\", \"thin core\") and reuses as if "
                    "the reader knew it. Use the plain description.",
    "slogan-label": "A slogan as a heading or bullet lead (\"Compliance by design\"). Say what the section says.",
    "clipped-antithesis": "\"X, not Y\" as a label or definition, with Y a straw man. Say what X is.",
    "setup-colon": "A phrase announcing the next clause (\"The rule is simple:\"). State the rule.",
    "metaphor-tic": "A figure this model reaches for by habit rather than by fit.",
    "byte-identical": "\"Byte-identical\" more than once. Say it once, or say what was compared.",
    "nbsp": "A non-breaking space where an ordinary one belongs.",
    "invisible": "A zero-width space, word joiner or byte-order mark: renders as nothing, "
                 "and breaks search and copy.",
    "negation-antithesis": "\"Not X, it's Y\". Reversing it reads as well, so it carries "
                           "no information. Make the positive claim.",
    "opener-filler": "An opening that delays the sentence. Start at the claim.",
    "padding": "Collapses to one word, or none, with nothing lost.",
    "phrase-swap": "A long phrase with a one-word equivalent.",
    "placeholder": "A placeholder that was never filled in.",
    "us-spelling": "American spelling. A model writes it whatever convention "
                   "the document is in. Ignore this on a document written for "
                   "an American reader; otherwise match the rest of the text.",
    "private-use": "A private-use codepoint, which renders differently everywhere.",
    "puffery": "Says the thing is impressive instead of saying what it does.",
    "smart-quote": "A curly quote. Straight quotes survive copy and paste.",
    "sycophancy": "Praise for the reader's question. Answer it instead.",
    "times-sign": "A multiplication sign in prose. Use x.",
    "utm-llm": "A tracking parameter naming the model that wrote this.",
    "weasel-source": "Attribution to nobody. Name the source or drop the claim.",
    # Tier 2 groups. None of these words is wrong on its own, which is the whole point of measuring them as a rate, so
    # each line says what the concentration of them is doing rather than condemning the word.
    "code-as-agent": "Code given intent, as though it decides and refuses: \"the check "
                     "refuses\", \"the cache holds\", \"the contract survives\". Occasionally "
                     "apt, tiring in quantity. Say what runs.",
    "adverbs": "Adverbs asserting that a claim is solid: plainly, genuinely, precisely, "
               "demonstrably. Delete one. If the claim survives intact, it was emphasis "
               "rather than evidence.",
    "negation": "Absolute negation: never, nothing, nobody, none. Each is a total claim, "
                "and in quantity they promise more certainty than the text has.",
    "adjudication": "The vocabulary of a court, applied to code: verdict, ruling, premise, "
                    "refusal, remedy. Fine in a document about decisions, a costume "
                    "elsewhere.",
    "structural": "Building and machinery metaphors: load-bearing, seam, chokepoint, "
                  "backstop, lever. Literal use is exempt; the tell is reaching for them "
                  "to describe abstractions.",
    # block and line findings
    "blob": "A paragraph long enough to hide its own argument. Cut or split it.",
    "dense": "Long paragraphs or bullets back to back, with no heading or table "
             "between them for the eye to rest on. Usually none is long enough to "
             "report on its own: %d paragraphs of %d words, or %d bullets of %d, "
             "since a bullet promised to be short. Cut inside the run, or break it "
             "where the argument turns."
             % (co.DENSE_RUN, co.DENSE_WORDS, co.DENSE_LIST_RUN, co.DENSE_LIST_WORDS),
    "table": "A table holding prose. Tables are for structured data.",
    "hard-wrapped": "Line breaks inserted by hand. They reflow the whole paragraph "
                    "in every later diff, and markdown ignores them.",
    "bold-emphasis": "Bold dropped into running sentences. Emphasis works by being "
                     "rare, so when everything is bold nothing is. Bold that opens a "
                     "line is a label and does not count. HEAVY is more than %.0f per "
                     "1000 words; ABUSED is %.0f, or paragraphs and table rows that "
                     "carry two bolds each, where neither can stand out."
                     % (co.BOLD_RATE, co.BOLD_ABUSED),
    "break-before-heading": "A --- above heading after heading is a claude.ai habit.",
    "title-case-heading": "Title case in a heading. Sentence case reads as written, "
                          "not as published.",
}


# Block kinds named apart from the checker's rule, so the caveat is found under either name.
CHECKER_NAME = {"dense": "dense-run"}


def caveat(rule):
    """The checker's caveat for a rule that is only possibly a tell, or None."""
    return co.POSSIBLE.get(CHECKER_NAME.get(rule) or rule)


def why(rule):
    """The reason, with the caveat appended for a rule that is only possibly a tell."""
    text = WHY.get(rule, "")
    if caveat(rule):
        text = "%s Possible only: %s." % (text, caveat(rule))
    return text.strip()


def all_spans(text):
    """Regex spans and sentence-shape spans together, one list for the marks and the tally."""
    return sorted(co.scan_spans(text, co.SAFE, co.REVIEW, co.REPORT) + co.shape_spans(text))


line_offsets = syntax.line_offsets


class Block(NamedTuple):
    """A finding with a line range instead of a word: shaded, and listed once."""

    start: int  # character offsets, for marking the text
    end: int
    kind: str  # blob | table
    label: str  # what it is, in the margin of the document
    measure: str  # its extent, which is why it is worth fixing
    where: str


def blocks(text):
    """Long paragraphs and prose tables, as ranges to shade.

    Listing a wide table once per row, as the per-line rule did, buried a 776-line document under 135 identical entries.
    """
    at = line_offsets(text)

    def end_of(ln):
        return at.get(ln + 1, len(text))

    out = []
    for words, start, opening, last in co.blobs(text):
        out.append(Block(at[start], end_of(last), "blob", opening,
                         "%dw" % words, "L%d-%d" % (start, last)))
    for start, last, count, words, longest, listed in co.dense_runs(text):
        out.append(Block(at[start], end_of(last), "dense",
                         "%d consecutive long %s, longest %dw"
                         % (count, "bullets" if listed else "paragraphs", longest),
                         "%dw" % words, "L%d-%d" % (start, last)))
    for start, last, wide in co.tables(text):
        out.append(Block(at[start], end_of(last), "table",
                         "table, %d prose cell%s" % (wide, "" if wide == 1 else "s"),
                         "%dc" % wide, "L%d-%d" % (start, last)))
    # Shaded only once the document bands: below that, a third of paragraphs unjoined is what prose looks like.
    if (flat := co.parataxis_stats(text)) and flat["band"]:
        for start, last, n, _ in flat["flat"]:
            out.append(Block(at[start], end_of(last), "flat",
                             "no subordinate clause, %d sentences" % n,
                             "%ds" % n, "L%d-%d" % (start, last)))
    return sorted(out)


def headline(stats, nfindings, possible):
    """The document's verdict: the register band when it has one, else MINOR SLOP while anything at all was found,
    and CLEAN only when nothing was. A register below its gate said CLEAN over a page of findings."""
    if stats:
        return stats["band"]
    return "MINOR SLOP" if nfindings or possible else "CLEAN"


def tally(spans):
    """{term: (rule name, count)}, one entry per term rather than per hit."""
    terms = {}
    for _, _, name, hit in spans:
        key = hit.lower()
        seen, count = terms.get(key, (name, 0))
        terms[key] = (seen, count + 1)
    return terms


class Finding(NamedTuple):
    """One entry in the findings list, in the form the page and the brief share.

    Both read this list rather than each walking the checker again, so the brief cannot disagree with the page it was
    copied from.
    """

    rule: str  # what fired; also the grouping key in the brief
    n: int  # how many, counted in `unit`
    unit: str  # what n counts, so the brief can say "3 paragraphs"
    example: str  # the term itself, or the lines it sits on
    cell: str  # the count as the page prints it: 412w, 3p, 12
    what: str  # middle column
    where: str  # right column
    note: str = ""  # a band or verdict the count alone does not carry
    term: str = ""  # selection and search key
    goto: str = ""  # block id, for rows that scroll the document
    kind: str = ""  # blob | table | flat | possible, so the row keeps its colour
    pick: bool = False  # clickable
    bar: float = -1.0  # frequency bar width, terms only
    row: str = ""  # the row's own id, so a shaded block in the text can select it

    @property
    def why(self):
        return why(self.rule)

    @property
    def possible(self):
        return caveat(self.rule) is not None or self.kind == "possible"


def findings(text, spans, text_blocks, ids, line_id=None):
    """Every finding in one ranked list, blocks above terms.

    Split across two cells, a document whose problem was structure showed two rows under "findings" and eighteen under
    "structure". They are one list of things to fix, so they are one list.

    Terms carry a frequency bar in the row they label, rather than a chart beside it: two views of the same counts is
    the duplication this skill exists to flag. Blocks carry their extent instead, which is what makes them worth fixing.

    line_id maps a line number to the anchor the page places there, so a line-level row scrolls to its first line.
    """
    out = []
    for i, b in enumerate(text_blocks):
        if b.kind == "flat":
            continue  # listed once as the aggregate row below, since the share is the finding
        out.append(Finding(rule=b.kind, n=1,
                           unit={"blob": "paragraph", "dense": "run"}.get(
                               b.kind, "prose table"),
                           example=b.where, cell=b.measure, what=b.label, where=b.where,
                           term=b.label.lower(), goto=ids[i], kind=b.kind, pick=True,
                           row="r" + ids[i]))

    if (em := co.bold_stats(text)):
        where = ", ".join("L%d" % n for n in em["lines"][:co.LOCATIONS_MAX])
        if len(em["lines"]) > co.LOCATIONS_MAX:
            where += ", +%d" % (len(em["lines"]) - co.LOCATIONS_MAX)
        out.append(Finding(rule="bold-emphasis", n=em["total"], unit="span",
                           example=", ".join(w for w, _ in em["worst"][:4]),
                           cell="%dx" % em["total"],
                           what="%s: %.1f mid-sentence bolds per 1000 words "
                                "(heavy over %.0f, abused at %.0f), %d of %d "
                                "paragraphs and table rows carrying two or more"
                                % (em["band"], em["rate"], co.BOLD_RATE,
                                   co.BOLD_ABUSED, em["crowded"], em["units"]),
                           note=em["band"], where=where,
                           term="bold-emphasis", pick=True))

    if (lb := syntax.landing_stats(text, co.units(text), spans)):
        out.append(Finding(rule="landing-habit", n=lb["total"], unit="short closer",
                           example="%d closers" % lb["total"], cell="%dx" % lb["total"],
                           what="%s: %.1f short closing sentences per 1000 words (habit at %.1f)"
                                % (lb["band"], lb["rate"], syntax.LANDING_RATE),
                           note=lb["band"], where="landing-sentence", term="landing-sentence",
                           pick=True))

    # Listed whenever there is enough to measure and something measured flat; banded only past the share, and below
    # the band it is a possible row. Banded, it scrolls to the first shaded paragraph.
    if (flat := co.parataxis_stats(text)) and flat["flat"]:
        where = ", ".join("L%d" % s for s, _, _, _ in flat["flat"][:co.LOCATIONS_MAX])
        first = next((ids[i] for i, b in enumerate(text_blocks) if b.kind == "flat"), "")
        out.append(Finding(rule="flat", n=len(flat["flat"]), unit="paragraph",
                           example=where, cell="%dp" % len(flat["flat"]),
                           what="%s%d of %d measured paragraphs with no subordinate clause "
                                "(a third is ordinary)"
                                % (flat["band"] + ": " if flat["band"] else "",
                                   len(flat["flat"]), flat["measured"]),
                           note=flat["band"], where=where, term="flat", goto=first,
                           kind="flat" if flat["band"] else "possible", pick=bool(first),
                           row="r" + first if first else ""))

    points, wrapped, total = co.wraps(text)
    if wrapped:
        out.append(Finding(rule="hard-wrapped", n=wrapped, unit="paragraph",
                           example="%d breaks" % len(points), cell="%dp" % wrapped,
                           what="paragraphs wrapped by hand, of %d, at %d breaks"
                                % (total, len(points)),
                           where="hard-wrapped", term="hard-wrapped", pick=True))

    # Grouped by rule, like the terms below: five title-case headings are one habit to drop, not five findings.
    at_line: dict[str, list[int]] = {}
    for line, name in co.line_checks(text):
        at_line.setdefault(name, []).append(line)
    for name, lines in sorted(at_line.items()):
        where = ", ".join("L%d" % n for n in lines[:co.LOCATIONS_MAX])
        if len(lines) > co.LOCATIONS_MAX:
            where += ", +%d" % (len(lines) - co.LOCATIONS_MAX)
        goto = line_id(lines[0]) if line_id else ""
        out.append(Finding(rule=name, n=len(lines), unit="occurrence", example=where,
                           cell="%d" % len(lines), what=EXPLAIN.get(name, name),
                           where=where, term=name, goto=goto, pick=bool(goto)))

    terms = tally(spans)
    # Possible terms rank below every probable one, whatever their count: a page of "?" rows above the defects would
    # invert what the split is for.
    ranked = sorted(terms.items(), key=lambda kv: (kv[1][0] in co.POSSIBLE, -kv[1][1], kv[0]))
    top = max((c for _, (_, c) in ranked), default=1)
    for term, (name, count) in ranked:
        out.append(Finding(rule=name, n=count, unit="use", example=term,
                           cell="%d" % count, what=term, where=name,
                           term=name if name == "landing-sentence" else term,
                           kind="possible" if name in co.POSSIBLE else "",
                           pick=True, bar=100.0 * count / top))
    return out


# The reviewing agent's own findings, passed with --findings: the tells no pattern sees (paraphrase repetition, synonym
# cycling, a sentence that could sit in any document), and the flagged terms it judged right in context. Graded on the
# page's ramp; nothing from a reader is certain, and "keep" is listed but never counted.
GRADES = ("probable", "possible", "keep")
MAX_THEMES = 5  # more stops being a summary of causes and becomes a second findings list


class AgentFinding(NamedTuple):
    """One finding from the agent that read the text, passed in with --findings."""

    grade: str  # probable | possible | keep
    finding: str
    where: str = ""  # a line, as L12 or 12, or a range L12-14
    fix: str = ""
    rule: str = ""  # the SKILL.md tier or pattern it rests on
    file: str = ""  # which input, by path or basename; the first when omitted

    @property
    def line(self):
        """The first line number `where` names, or None."""
        m = re.match(r"^(?:.*:)?L?(\d+)", self.where)
        return int(m.group(1)) if m else None


def load_agent_findings(path):
    """([AgentFinding], [theme]) from a JSON file, or "-" for stdin: a bare array of findings, or an object
    {"themes": [str], "findings": [...]}. Raises ValueError naming the first bad entry, since the agent that wrote the
    file is the one reading the error."""
    # Bytes, so json detects the encoding: a BOM or a console code page on stdin would otherwise garble it.
    raw = sys.stdin.buffer.read() if path == "-" else Path(path).read_bytes()
    try:
        data = json.loads(raw)
    except ValueError as err:
        raise ValueError("--findings is not valid JSON: %s" % err) from None
    themes = []
    if isinstance(data, dict):
        unknown = sorted(set(data) - {"themes", "findings"})
        if unknown:
            raise ValueError("--findings: unknown key %s, expected themes, findings" % ", ".join(unknown))
        themes = data.get("themes") or []
        if not isinstance(themes, list) or not all(isinstance(t, str) and t.strip() for t in themes):
            raise ValueError("--findings: \"themes\" must be an array of non-empty strings")
        if len(themes) > MAX_THEMES:
            raise ValueError("--findings: %d themes, at most %d" % (len(themes), MAX_THEMES))
        themes = [t.strip() for t in themes]
        data = data.get("findings", [])
    if not isinstance(data, list):
        raise ValueError("--findings must be a JSON array of finding objects, or {\"themes\": [...], \"findings\": [...]}")
    out = []
    for i, item in enumerate(data):
        if not isinstance(item, dict) or not str(item.get("finding", "")).strip():
            raise ValueError("--findings entry %d needs a non-empty \"finding\"" % i)
        if item.get("grade") not in GRADES:
            raise ValueError("--findings entry %d: \"grade\" must be one of %s" % (i, ", ".join(GRADES)))
        unknown = sorted(set(item) - set(AgentFinding._fields))
        if unknown:
            raise ValueError("--findings entry %d: unknown key %s, expected %s"
                             % (i, ", ".join(unknown), ", ".join(AgentFinding._fields)))
        out.append(AgentFinding(**{k: str(item.get(k) or "").strip() for k in AgentFinding._fields}))
    return out, themes


def brief(path, stats, nwords, found, agent=(), themes=()):
    """The findings as text, sized to paste into another agent.

    Grouped by rule and carrying each rule's reason. A list of bare rule names leaves the receiving agent guessing, and
    one rule is one habit to drop however many times it fired.

    Lines are separated by a blank one, never wrapped: the brief is pasted into something that may render it as
    markdown, where a wrap reflows anyway.
    """
    out = ["Slop check of %s. Rewrite to fix the following. Keep the facts and the "
           "meaning, and do not make it longer." % os.path.basename(path), ""]
    # Themes lead: the receiving agent fixes causes, and each finding below is evidence for one of them.
    if themes:
        out += ["Themes:"] + ["- %s" % t for t in themes] + [""]
    if stats:
        group, pairs = stats["groups"][0]
        out += ["Register: %s. %.1f marker words per 1000 (elevated at %.1f, sloppy at "
                "%.1f), %d markers over %d words."
                % (stats["band"], stats["rate"], co.ELEVATED, co.SLOPPY,
                   stats["total"], nwords), "",
                "Heaviest group: %s, %d hits (%s). %s"
                % (group, sum(n for _, n in pairs), ", ".join(w for w, _ in pairs[:6]),
                   WHY.get(group, ""))]
    else:
        out.append("Verdict: %s. Register under %.1f marker words per 1000 over %d words."
                   % (headline(stats,
                               sum(1 for f in found if not f.possible) + sum(1 for a in agent if a.grade == "probable"),
                               sum(1 for f in found if f.possible) + sum(1 for a in agent if a.grade == "possible")),
                      co.ELEVATED, nwords))

    groups: dict[str, tuple] = {}
    for f in found:
        n, unit, note, seen, maybe = groups.get(f.rule, (0, f.unit, f.note, [], f.possible))
        if f.example not in seen and len(seen) < BRIEF_EXAMPLES:
            seen.append(f.example)
        groups[f.rule] = (n + f.n, unit, note, seen, maybe)

    # The reviewer's findings come first: no pattern found them, so the receiving agent has nothing else to go on.
    # The keep list stops it fixing what the reviewer already judged right in context.
    for wanted, head in ((("probable", "possible"), "Reviewer findings, read in context:"),
                         (("keep",), "Flagged, but right in context. Leave as written:")):
        rows = [a for a in agent if a.grade in wanted]
        if rows:
            out += ["", head]
            out += ["- [%s]%s %s%s" % (a.grade, " %s:" % a.where if a.where else "", a.finding,
                                        " Fix: %s" % a.fix if a.fix else "") for a in rows]

    if not groups:
        out += ["", "Nothing else flagged."]
        return "\n".join(out)

    # Two lists, so the receiving agent fixes one and reads the other. The caveat travels with each possible rule,
    # since the agent has the file but not this page.
    for maybe, head in ((False, "Findings, fix these:"), (True, "Possible, read before changing:")):
        rows = [(r, g) for r, g in groups.items() if g[4] == maybe]
        if not rows:
            continue
        out += ["", head]
        for rule, (n, unit, note, seen, _) in rows[:BRIEF_MAX]:
            out.append("- %s, %d %s%s (%s): %s"
                       % (rule, n, unit if n == 1 else unit + "s",
                          ", " + note if note else "", ", ".join(seen), why(rule)))
        if len(rows) > BRIEF_MAX:
            out.append("- and %d further kinds, listed in the report." % (len(rows) - BRIEF_MAX))
    return "\n".join(out)
