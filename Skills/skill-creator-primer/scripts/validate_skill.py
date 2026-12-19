#!/usr/bin/env python3
# /// script
# dependencies = [
#   "skills-ref @ git+https://github.com/agentskills/agentskills.git#subdirectory=skills-ref",
#   "pyyaml>=6",
# ]
# requires-python = ">=3.11"
# ///
"""Validate skills against the Agent Skills specification via skills-ref (https://github.com/agentskills/agentskills) and report their token budget and structure."""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

# yaml is only needed for the spec checks (lint); the token/structure reports are stdlib-only so --report-only runs with
# plain python3 (the post-edit hook relies on this). The missing-dep error is raised where lint needs it.
try:
    import yaml
except ModuleNotFoundError:
    yaml = None

import loader_checks  # pyright: ignore[reportMissingImports]  # sibling module

_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---", re.DOTALL)

# Description word-count rule from the primer's Skill Description Checklist: soft ceiling 55 words, hard cap 70.
# Descriptions share the agent's always-loaded token budget with every other skill, so length is policed mechanically
# here rather than by eyeballing. The bounds are ceilings only - a stated aim reads as a quota and gets padded up to, so
# the messages never name a target. MIN is set low enough to catch a description with no triggers in it, not to demand
# length.
DESCRIPTION_WORDS_MIN = 15
DESCRIPTION_WORDS_WARN = 55
DESCRIPTION_WORDS_FAIL = 70


def description_word_count(description: str) -> int:
    """Count words as whitespace tokens containing at least one alphanumeric
    character, so markdown dashes and bare punctuation don't inflate the count."""
    return sum(1 for token in str(description).split() if any(c.isalnum() for c in token))


def description_findings(description: str) -> tuple[list[str], list[str]]:
    """Length findings for a description as (errors, warnings). Split out from
    lint() so the wording is testable without skills-ref installed."""
    words = description_word_count(description)
    if words > DESCRIPTION_WORDS_FAIL:
        return [(
            f"Description is {words} words; the checklist caps it at {DESCRIPTION_WORDS_FAIL} "
            "- cut a trigger branch rather than trimming to the cap"
        )], []
    if words > DESCRIPTION_WORDS_WARN:
        return [], [(
            f"Description is {words} words; over the {DESCRIPTION_WORDS_WARN}-word ceiling "
            f"(hard cap {DESCRIPTION_WORDS_FAIL}) - cut a trigger branch or synonym padding"
        )]
    if 0 < words < DESCRIPTION_WORDS_MIN:
        return [], [(
            f"Description is {words} words - check each distinct branch has a trigger, "
            "rather than padding the wording"
        )]
    return [], []

# Token-budget estimate. The chars/N heuristic is a dependency-free stand-in for a real tokeniser; N is calibrated
# against tiktoken's o200k_base BPE (a reproducible proxy for Claude's unpublished tokeniser), measured at ~4.12
# chars/token over ~60 sampled skills. This is the single calibration source: toolkit's corpus checks import
# estimate_tokens from here rather than keeping their own. Pass --tiktoken to count with the real tokeniser instead
# (needs tiktoken: run via `uv run --with tiktoken`).
CHARS_PER_TOKEN = 4.12
TIKTOKEN_ENCODING = "o200k_base"
_TOKEN_RATINGS = ((5_000, "Great"), (9_000, "Good"), (12_000, "OK"))
_MD_REF = re.compile(r"[\w./-]+\.md")

# Fence handling follows CommonMark: an opener is 3+ backticks or tildes (info string allowed), the closer is the same
# character, at least as long, alone on its line. Matching opener to closer stops ``` examples inside a ````/~~~ fence
# from toggling state.
_FENCE_OPEN = re.compile(r"^(`{3,}|~{3,})")


def _fence_open(stripped: str) -> str | None:
    """The fence marker if this stripped line opens a fence, else None."""
    m = _FENCE_OPEN.match(stripped)
    return m.group(1) if m else None


def _fence_close(stripped: str, marker: str) -> bool:
    """True if this stripped line closes a fence opened with `marker`."""
    return stripped.startswith(marker) and stripped == stripped[:1] * len(stripped)

# Repo housekeeping files are never loaded as skill content, so prose mentions of them (e.g. a "DO NOT create README.md,
# CHANGELOG.md..." list) must not drag them into the token count. Matched on basename, case-insensitively.
IGNORED_MD_BASENAMES = {"changelog.md", "contributing.md", "claude.md", "agents.md", "readme.md"}


def referenced_md_files(skill_dir: Path) -> list[Path]:
    """Markdown files reachable from SKILL.md by following .md references.

    Starts at SKILL.md and transitively adds any .md path it mentions, resolved
    against the skill root and the referencing file. Markdown that nothing links to
    (a stray README.md, scratch notes beside the skill) is excluded, matching what
    actually loads into an agent's context.
    """
    skill_dir = Path(skill_dir).resolve()
    seen: set[Path] = set()
    queue = [skill_dir / "SKILL.md"]
    while queue:
        current = queue.pop().resolve()
        if current in seen or not current.is_file():
            continue
        seen.add(current)
        text = current.read_text(encoding="utf-8-sig", errors="ignore")
        fence: str | None = None
        for line in text.splitlines():
            stripped = line.strip()
            if fence is not None:
                # .md mentions inside fenced code are example text, not loads
                if _fence_close(stripped, fence):
                    fence = None
                continue
            if (opened := _fence_open(stripped)) is not None:
                fence = opened
                continue
            for match in _MD_REF.finditer(line):
                ref = match.group(0)
                if Path(ref).name.lower() in IGNORED_MD_BASENAMES:
                    continue
                hits = [c for base in (skill_dir, current.parent) if (c := (base / ref).resolve()).is_file()]
                if not hits and "/" not in ref:
                    # Bare-basename fallback: prose often names a reference without its directory ("see api-design.md"
                    # with references/ implied). The agent would find and load it, so count every match. Compared by
                    # name, not passed to rglob as a pattern, so glob metacharacters in a filename can't break the walk.
                    hits = [p.resolve() for p in skill_dir.rglob("*") if p.name == ref and p.is_file()]
                for candidate in hits:
                    if candidate not in seen:
                        queue.append(candidate)
    return sorted(seen)


def skill_md_files(skill_dir: Path) -> list[Path]:
    """referenced_md_files limited to the skill directory.

    A reference that resolves outside it (../shared.md, an absolute path) does not ship with the skill, so it must
    not count toward the budget or prose findings. Loader checks take the unfiltered walk so they can still flag it.
    SKILL.md is always kept, even when symlinked from elsewhere.
    """
    root = Path(skill_dir).resolve()
    manifest = (root / "SKILL.md").resolve()
    return [p for p in referenced_md_files(root) if p == manifest or p.is_relative_to(root)]


def estimate_tokens(text: str) -> int:
    """Estimate tokens for a string via the calibrated chars/N heuristic."""
    return round(len(text) / CHARS_PER_TOKEN)


def _tiktoken_encoding():
    """The o200k_base encoder, or exit with the install hint. tiktoken caches
    the encoder, so repeat calls are free."""
    try:
        import tiktoken  # pyright: ignore[reportMissingImports]  # opt-in: uv run --with tiktoken
    except ModuleNotFoundError:
        print("Error: tiktoken not installed. Run it with the package available:")
        print(f"  uv run --with tiktoken {sys.argv[0]} <skill_directory> --tiktoken")
        sys.exit(1)
    return tiktoken.get_encoding(TIKTOKEN_ENCODING)


def tiktoken_tokens(text: str) -> int:
    """Count tokens exactly with tiktoken's o200k_base BPE."""
    return len(_tiktoken_encoding().encode(text))


def token_rating(tokens: int) -> str:
    """Map a token count to a budget rating label."""
    for ceiling, label in _TOKEN_RATINGS:
        if tokens <= ceiling:
            return label
    return "Poor"


def _budget(skill_dir: Path, use_tiktoken: bool = False) -> tuple[list[str], str, str, bool, bool]:
    """Token-budget estimate across a skill's referenced Markdown.

    Returns (report lines, rating label, advice, driver_is_main). The rating
    judges the worst-case load - SKILL.md plus the largest single reference,
    a lower bound on what one branch firing costs (a branch chaining several
    references costs more) - not the corpus total, which would penalise
    progressive disclosure (many small branch-gated references are the cure). The rating doubles as the verbosity gate: main()
    downgrades "OK" to a warning and "Poor" to a hard error, so the budget is
    enforced by exit code rather than by the agent's discipline. advice names
    the file driving an OK/Poor rating and its cure; empty at Great/Good.
    """
    count = tiktoken_tokens if use_tiktoken else estimate_tokens
    method = f"tiktoken {TIKTOKEN_ENCODING}" if use_tiktoken else f"estimate, chars/{CHARS_PER_TOKEN} heuristic"
    skill_root = Path(skill_dir).resolve()
    skill_md = skill_root / "SKILL.md"
    per_file = {
        f: count(f.read_text(encoding="utf-8-sig", errors="ignore"))
        for f in skill_md_files(skill_dir)
    }
    main = per_file.get(skill_md, 0)
    refs = {f: n for f, n in per_file.items() if f != skill_md}
    total = main + sum(refs.values())
    big_rel: Path | str = ""
    if refs:
        big_path, big_tokens = max(refs.items(), key=lambda kv: kv[1])
        big_rel = big_path.relative_to(skill_root) if big_path.is_relative_to(skill_root) else big_path
        load = main + big_tokens
        rating = token_rating(load)
        lines = [
            f"Tokens: worst-case load {load} [{rating}] = SKILL.md {main} + largest reference {big_rel} {big_tokens}",
        ]
        # With one reference the line above already names every file counted, so a corpus line would only restate it.
        # The count includes SKILL.md.
        if len(refs) > 1:
            lines.append(
                f"  corpus total {total} across {len(refs) + 1} .md file(s), SKILL.md included ({method})"
            )
        driver_is_main = main >= big_tokens
    else:
        load = main
        rating = token_rating(load)
        lines = [f"Tokens: SKILL.md {main} [{rating}], no referenced .md files ({method})"]
        driver_is_main = True
    budget, justified = declared_token_budget(skill_md.read_text(encoding="utf-8-sig", errors="ignore"))
    within_budget = budget is not None and justified and load <= budget
    if within_budget:
        lines[0] += f" - within the declared max-load-tokens {budget}"
    elif budget is not None and not justified:
        lines.append(
            f"  Declared max-load-tokens {budget} ignored: add a trailing `#` comment "
            "justifying the ceiling, or the normal bands apply"
        )
    elif budget is not None:
        lines.append(
            f"  Over the declared max-load-tokens {budget} - raise it with a reason, or cut to fit"
        )

    advice = ""
    if rating in ("OK", "Poor") and not within_budget:
        cure = (
            "move branch-only content out of SKILL.md into references/ and delete no-op lines"
            if driver_is_main
            else f"{big_rel} loads whole when its branch fires - split it by sub-branch or thin it"
        )
        bound = "(>12k)" if rating == "Poor" else "(9k-12k; aim for Good, <9k)"
        advice = f"Worst-case load rating is {rating} {bound}: {cure}"
    return lines, rating, advice, driver_is_main, within_budget


# Structure measurement: how much of the body is paragraph prose vs structured text (lists, tables, headings,
# blockquotes). Purely informational - no threshold gate - because prose-shape gates are gameable and legitimate skills
# differ in how much conceptual prose they need. Surfacing the measurement lets the reviewing agent judge; the hard gate
# stays on total tokens above.
#
# Blob detection is form-invariant per unit: the unit is any contiguous run of non-fence body text, and each list
# marker, table row, and blockquote line starts a new unit. Moving a whole unit between a paragraph, a bullet, a quote,
# or a table cell never changes its size, so no container is an exempt hiding place. Splitting one unit into several
# smaller ones does clear the threshold - that is a real limit, not a dodge the check catches.
_LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
_HEADING = re.compile(r"^#{1,6}\s")

# A text unit this size (~6-8 sentences) is a "blob": prose long enough that instructions are likely buried in it.
# Calibrated against real skills: the 80-95 band flagged mostly dense-but-earned units, unambiguous waffle started past
# ~100. Reported as compression targets, never gated - see above.
BLOB_WORDS = 100
# The agent reading this report is the one fixing the findings, so the list has to be long enough to act on; 20 clears
# every real skill measured while still capping a pathological file's output.
BLOB_LIST_MAX = 20

# The load rating deliberately trusts references (only the largest one counts), so this is the counterweight: a blob or
# two in references is normal conceptual prose, three or more signals systemic waffle rather than an outlier, and earns
# a warning pointing at the compression pass.
REF_BLOB_WARN = 3

# Single commands and short examples belong inline; a fenced block past this many lines is script-shaped, and the
# primer's "Do not add inline scripts within markdown" rule puts scripts in scripts/ (templates in assets/). A signal,
# not a fact: a long example or template can be legitimate.
CODE_FENCE_LINES = 10

# A standalone sentence or two carries one instruction - structurally a bullet without the marker - so counting it as
# prose makes a skill of one-line directives read as ~96% prose when it needs no work at all. Only a longer run is the
# wall of prose the percentage exists to surface.
PROSE_UNIT_MIN = 40

# Consecutive units each dense but typically none a blob: three paragraphs at 90 words, or two list items at 70, with
# nowhere for the eye to rest. A heading, fence, table row or quote between them ends the run; a blank line does not,
# since a run of paragraphs is the finding. List items count sooner and at a lower floor - a bullet promises to be
# short. A blob does not end a run (the stretch is a wall either way), so the run carries its longest member and the
# two are told apart; a run made only of blobs is left to the blob list. Flags 2% of installed skills, most of them
# runs of list items.
DENSE_WORDS, DENSE_RUN = 90, 3
DENSE_LIST_WORDS, DENSE_LIST_RUN = 70, 2

# Bold dropped into a running sentence, which claude.ai's own system prompt asks for outright ("bold key facts for
# scannability"). Emphasis works by being rare, so this is a rate over the whole load rather than a list of spans to fix
# one at a time: no single one of them is the defect.
#
# Bold that OPENS its line is a label and is exempt at any volume - a bullet lead ("- **Structure over prose.** ..."),
# "**Date:** 2026-09-01", a bold line standing in for a heading, a task-list checkbox. That is the shape this primer
# teaches, and it is what separates the habit from ordinary use.
BOLD = re.compile(r"\*\*(?!\s)((?:[^*]|\*(?!\*))+?)(?<!\s)\*\*|__(?!\s)([^_]+?)(?<!\s)__")
# Structure only before the bold: indent, blockquote, list marker, and a task-list checkbox after it, so "- [ ] **Clear
# audience**:" reads as the bullet lead it is.
BOLD_OPENS = re.compile(r"[\s>]*(?:(?:[-*+]|\d+[.)])\s*(?:\[[ xX]\]\s*)?)?\s*")
# Both gates trip before anything is said, as with the blob threshold: a rate per 1000 words, and an absolute count so a
# short file cannot band on one span. Calibrated over 110 installed skills, where 6.0 flags 4% and 12.0 calls 2% abused,
# and every skill flagged carried the same shape - arbitrary phrases bolded mid-sentence for scannability, not terms of
# art. Set at 5.0 first, which caught two more sitting right on the line and read as nagging; the count gate does no
# work at either setting, since every skill near the threshold carries nine spans or more.
BOLD_RATE, BOLD_LEAST, BOLD_ABUSED, BOLD_SHORT = 6.0, 6, 12.0, 200
# Phrases shown, ranked by repetition: one phrase bolded six times is the habit at its plainest, and is what the agent
# should be shown first.
BOLD_LIST_MAX = 8

# Escape hatch for a deliberately branchy skill whose branch test keeps nearly everything inline (the primer itself is
# the case it exists for). Declared as `metadata.skill-lint.max-load-tokens: <int>` in SKILL.md frontmatter and honoured
# only when a trailing `#` comment justifies the ceiling - an undefended number is how a ceiling becomes a way to dodge
# the compression pass rather than a considered trade.
#
# Parsed by regex, not PyYAML, so the stdlib-only --report-only path the post-edit hook runs keeps working. The nesting
# is matched rather than assumed: the key is only honoured under a `skill-lint:` parent, so a same-named key belonging
# to another tool is ignored instead of silently raising this skill's ceiling.
_SKILL_LINT_BLOCK_RE = re.compile(
    r"^(?P<indent>[ \t]*)skill-lint:[ \t]*(?:#[^\n]*)?\n"
    r"(?P<body>(?:(?P=indent)[ \t]+[^\n]*\n?|[ \t]*\n)*)",
    re.MULTILINE,
)
_MAX_LOAD_TOKENS_RE = re.compile(
    r"^[ \t]+max-load-tokens:[ \t]*(\d+)[ \t]*(#[^\n]*)?$", re.MULTILINE
)


def declared_token_budget(skill_md_text: str) -> tuple[int | None, bool]:
    """Read `metadata.skill-lint.max-load-tokens` from SKILL.md frontmatter.

    Returns (ceiling, justified). ceiling is None when unset; justified is False
    when the declaration carries no trailing comment, in which case callers
    apply the normal bands and say why."""
    match = _FRONTMATTER_RE.match(skill_md_text)
    if match is None:
        return None, False
    block = _SKILL_LINT_BLOCK_RE.search(match.group(1))
    if block is None:
        return None, False
    found = _MAX_LOAD_TOKENS_RE.search(block.group("body"))
    if found is None:
        return None, False
    return int(found.group(1)), bool(found.group(2) and found.group(2)[1:].strip())


def _dense_runs(seq: list) -> list[tuple[int, str, int, int, str, int, int, bool]]:
    """Dense runs over one file's unit sequence, where None marks a wall break (heading, fence, table row, quote).
    Entries are (words, rel path, first line, last line, opening, listed); a run is
    (words, rel path, first line, last line, opening, unit count, longest unit, all list items)."""
    out: list[tuple[int, str, int, int, str, int, int, bool]] = []
    run: list = []

    def flush() -> None:
        listed = all(u[5] for u in run)
        # A run made entirely of blobs says nothing the blob list does not; a run with a blob in it is still a wall.
        if run and len(run) >= (DENSE_LIST_RUN if listed else DENSE_RUN) and any(u[0] < BLOB_WORDS for u in run):
            out.append((sum(u[0] for u in run), run[0][1], run[0][2], run[-1][3], run[0][4],
                        len(run), max(u[0] for u in run), listed))

    for u in seq:
        if u is None or u[0] < (DENSE_LIST_WORDS if u[5] else DENSE_WORDS):
            flush()
            run.clear()
            continue
        run.append(u)
    flush()
    return out


def _structure(skill_dir: Path) -> tuple[int | None, list, list, list, list, list]:
    """Scan a skill's referenced Markdown for prose shape. Returns
    (percent of body words in paragraph prose or None if no body,
    blobs in SKILL.md, blobs in referenced files, over-length code blocks,
    dense runs, hard-wrapped units); blob and code entries are (size, relative
    path, 1-based first line, 1-based last line, opening text), largest first,
    and a dense run is the same five fields followed by (unit count, longest
    unit, all list items). A hard-wrapped unit is a paragraph or list item
    spread over several source lines, sized in lines, in file order.
    The line span is inclusive, so a caller rendering the source can mark the
    whole unit rather than its opening."""
    para_words = struct_words = 0
    units: list[tuple[int, str, int, int, str]] = []  # (words, rel path, first line, last line, opening words)
    long_code: list[tuple[int, str, int, int, str]] = []  # (lines, rel path, first line, last line, first code line)
    dense: list[tuple[int, str, int, int, str, int, int, bool]] = []
    wrapped: list[tuple[int, str, int, int, str]] = []  # (lines, rel path, first line, last line, opening words)
    skill_root = Path(skill_dir).resolve()
    for path in skill_md_files(skill_dir):
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        match = _FRONTMATTER_RE.match(text)
        body = text[match.end():] if match else text
        first_line = (text[: match.end()].count("\n") + 1) if match else 1
        rel = path.relative_to(skill_root) if path.is_relative_to(skill_root) else path
        fence: str | None = None  # open fence marker, None outside fences
        seq: list = []  # this file's units in order, None where a wall breaks, for _dense_runs
        unit = 0  # words in the unit being accumulated
        unit_line = 0
        unit_end = 0  # last line the unit covers, so callers can mark the span
        unit_kind = "para"  # para | list | row, since a run counts paragraphs and list items differently
        unit_open = ""  # first words of the unit, for the report quote

        # B023 below is the point of the closure, not a bug: close() reads the unit being accumulated in the enclosing
        # loop, and is only ever called from inside the iteration that set it. Binding the values as defaults would
        # freeze them at the first line of the file.
        def close() -> None:
            """Bank the accumulated unit. Words are attributed per unit, not per
            line, so a wrapped list item lands wholly in structure and a short
            standalone sentence is not mistaken for a wall of prose."""
            nonlocal unit, para_words, struct_words
            if unit:
                units.append((unit, str(rel), unit_line, unit_end, unit_open))  # noqa: B023
                if unit_kind != "row" and unit_end > unit_line:  # noqa: B023
                    wrapped.append((unit_end - unit_line + 1, str(rel), unit_line, unit_end, unit_open))  # noqa: B023
                if unit_kind != "row":  # noqa: B023
                    seq.append((unit, str(rel), unit_line, unit_end, unit_open, unit_kind == "list"))  # noqa: B023
                if unit_kind == "para" and unit >= PROSE_UNIT_MIN:  # noqa: B023
                    para_words += unit
                else:
                    struct_words += unit
            unit = 0

        fence_start = fence_lines = lineno = 0
        fence_first = ""
        for lineno, line in enumerate(body.splitlines(), start=first_line):
            stripped = line.strip()
            if fence is not None:
                if _fence_close(stripped, fence):
                    if fence_lines > CODE_FENCE_LINES:
                        long_code.append((fence_lines, str(rel), fence_start, lineno, fence_first))
                    fence = None
                else:
                    fence_lines += 1
                    if not fence_first and stripped:
                        fence_first = stripped
                continue
            if (opened := _fence_open(stripped)) is not None:
                fence = opened
                fence_start, fence_lines, fence_first = lineno, 0, ""
                close()
                seq.append(None)
                continue
            if not stripped:
                close()
                continue
            words = len(stripped.split())
            if _HEADING.match(stripped):
                close()
                seq.append(None)
                struct_words += words
            elif _LIST_MARKER.match(line):
                close()
                unit, unit_line, unit_kind, unit_open = words, lineno, "list", stripped
                unit_end = lineno
            elif stripped.startswith(("|", ">")):
                close()
                unit, unit_line, unit_kind, unit_open = words, lineno, "row", stripped
                unit_end = lineno
                close()  # one unit per row/quote line
                seq.append(None)
            else:
                # a wrapped continuation belongs to its list item, not to prose
                if unit == 0:
                    unit_line, unit_kind, unit_open = lineno, "para", stripped
                unit += words
                unit_end = lineno
        close()
        dense.extend(_dense_runs(seq))
        if fence is not None and fence_lines > CODE_FENCE_LINES:
            # unterminated fence: still report it rather than losing it silently
            long_code.append((fence_lines, str(rel), fence_start, lineno, fence_first))
    body_words = para_words + struct_words
    pct = round(100 * para_words / body_words) if body_words else None
    blobs = sorted((u for u in units if u[0] >= BLOB_WORDS), reverse=True)
    skill_blobs = [b for b in blobs if b[1] == "SKILL.md"]
    ref_blobs = [b for b in blobs if b[1] != "SKILL.md"]
    return pct, skill_blobs, ref_blobs, sorted(long_code, reverse=True), sorted(dense, reverse=True), wrapped


# Lexical no-ops: words and shapes that spend always-loaded tokens without changing what the agent does, so they fail
# the primer's deletion test on sight. Kept in the script rather than SKILL.md for two reasons: a banned-word list is
# dead weight in an always-loaded file, and naming unwanted behaviour in prose primes it (the primer's own pink-elephant
# rule).
#
# Detection only, never gated: a skill may legitimately say "robust error handling", and precision matters more than
# recall for a finding an agent has to read. Terms with a common literal technical sense (critical, reflect, powerful)
# are deliberately absent.
# Up to three words, then a noun no one can physically carry: "carrying more than one idea", "carry the sentence's
# grammar". Shared by the certain and possible "carries" rules so they never both fire on one phrase.
_CARRY_ABSTRACT = (
    r"(?:[a-z'\N{RIGHT SINGLE QUOTATION MARK}-]+\s+){0,3}?(?:claim|weight|meaning|information|intent|intention"
    r"|emphasis|decision|verdict|procedure|burden|idea|point|message|argument|logic|nuance|context|insight"
    r"|implication|assumption|uncertainty|grammar|truth|knowledge|judge?ment|instruction|detail|exemption)(?:s|es)?\b"
)

_FILLER_RULES: list[tuple[str, re.Pattern]] = [
    (
        "opener",
        re.compile(
            # After a list marker too: skills are mostly bullets. The phrases ending in "this" or "that" count only
            # before their comma, so "In light of this change" stays a sentence.
            r"(?:^|(?<=^[-*+] )|(?<=[.!?]\s)|(?<=[.!?][\"'] ))\s*(?:Additionally|Furthermore|Moreover|Notably"
            r"|Importantly|Consequently|Accordingly|Overall|In conclusion|In summary|It is important to note"
            r"|It is worth noting|It is worth mentioning|It should be noted"
            r"|(?:That said|Having said that|In light of this|With this in mind|Building on this)(?=,))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "puffery",
        re.compile(
            r"\b(?:comprehensive|robust|seamless(?:ly)?|pivotal|multifaceted|cutting[- ]edge"
            r"|best[- ]in[- ]class|feature[- ]rich|production[- ]ready|enterprise[- ]grade"
            r"|groundbreaking|innovative)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "metaphor-tic",
        re.compile(
            # "the contract" only after a copula, so a legal or API contract in ordinary use is left alone. "corpus" is
            # literal in linguistics and NLP; a skill about anything else has documents.
            r"\b(?:smoking[- ]gun|load[- ]bearing|honest take|corp(?:us|ora)"
            r"|(?:is|are|was|were|becomes?|remains?|as) the contract)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "padding",
        re.compile(
            # Each has a shorter form that says the same: "to", "because", "if", "now", "before", "many", "use".
            # "A range of" and "in terms of" are left out: a range of lines or addresses, cost in terms of tokens.
            r"\b(?:in order (?:to|for)|due to the fact that|in the event that|at this point in time|prior to"
            r"|numerous|utilis(?:e|es|ed|ing)|with respect to|for the purpose of|a myriad of"
            r"|a wide (?:variety|range) of|a variety of|it goes without saying|needless to say|each and every"
            r"|first and foremost|various different|basic fundamentals?|end result|advance planning)\b",
            re.IGNORECASE,
        ),
    ),
    # Case-sensitive: "happy to" mid-sentence is often a component that accepts something.
    (
        "chat-residue",
        re.compile(
            r"\b(?:Let me|I'll help you|I'll go ahead and|Now I'll|I hope this helps|Happy to|I'd be happy to"
            r"|Feel free to|Would you like me to)\b|\b(?:Perfect|Excellent|Great question)!"
        ),
    ),
    (
        "honest-framing",
        re.compile(
            r"\b(?:to be honest|being honest|in all honesty|honest truth|if I'm honest|honestly"
            r"|honest (?:feedback|account|review|assessment|answer|opinion|look|recommendation|reasoning"
            r"|analysis|limits?|view|thoughts?|appraisal|verdict|summary|breakdown))\b",
            re.IGNORECASE,
        ),
    ),
    # "each bullet carries a claim", "the reference carries the procedure": an abstract object nobody can lift. Certain.
    ("metaphor-tic", re.compile(r"\bcarr(?:ies|y|ied|ying)\s+(?:nothing\b|%s)" % _CARRY_ABSTRACT, re.IGNORECASE)),
    # Any other object may be a literal load, signal or payload, so POSSIBLE caveats it.
    (
        "metaphor-tic-carries",
        re.compile(
            r"\bcarr(?:ies|y|ied|ying)\s+(?!nothing\b|%s)(?:the|a|an|its|their|this|that)\b" % _CARRY_ABSTRACT,
            re.IGNORECASE,
        ),
    ),
    # "measured rather than guessed", "tested, not guessed": rigour asserted by contrast with a method nobody proposed.
    (
        "measured-not-guessed",
        re.compile(
            r"\b(?:rather than|instead of|in place of)\s+(?:by\s+)?(?:guess(?:ed|es|ing|work)?|eyeball(?:ed|ing)?)\b"
            r"|(?:,\s*(?:and\s+)?not|,\s*never|\band\s+not)\s+(?:by\s+)?(?:guess(?:ed|ing|work)|eyeball(?:ed|ing))\b"
            r"|\bguess(?:ed|ing|work)?,?\s+(?:rather than|instead of|not)\s+"
            r"(?:measur|test|check|verif|count|benchmark|profil)\w*",
            re.IGNORECASE,
        ),
    ),
    # "multiple names for some of these things": a referent the agent cannot resolve. "some of these" only where it
    # stands as a pronoun, so "some of these files" is left alone.
    (
        "vague-referent",
        re.compile(
            r"\b(?:these|those|certain|various|some|other|such) things\b"
            r"|\bsome of (?:these|those)\b(?=\s+(?:are|is|were|was|have|has|can|may|might|need|needs|will|do|does)\b"
            r"|\s*[.,;:])",
            re.IGNORECASE,
        ),
    ),
    # A heading in chat register ("Files worth knowing", "Short version") where a plain label fits ("Key files",
    # "Summary"). Headings and bold line leads only, so "worth knowing" mid-sentence is left alone.
    (
        "odd-heading",
        re.compile(
            r"(?m)^(?:#{1,6}[ \t]+|\*\*)(?:the[ \t]+)?(?:short version|long version|in a nutshell"
            r"|(?:[a-z]+[ \t]+){0,3}worth (?:knowing|reading|noting|remembering|a look)"
            r"|(?:what|things) you (?:need|should|must) (?:to )?know|need to know)\b",
            re.IGNORECASE,
        ),
    ),
    # Two hyphens standing in for a dash, between words. A command-line flag (--out) or an option terminator inside
    # backticks is never scanned, and neither shape matches a flag in bare prose.
    # Standalone between spaces or at a line end, or unspaced between letters ("warm--it"). Not when the next token
    # starts with - or | (an option terminator before a flag, a table delimiter row), nor between digits (a range).
    ("double-dash", re.compile(r"(?<!\S)--(?!\S)(?!\s+[-|])|(?<=[^\W\d])--(?=[^\W\d])")),
    # A finding only from the second use across the skill (_FILLER_FLOOR): once is a claim about a build.
    ("byte-identical", re.compile(r"\b(?:byte|bit)[- ]identical\b|\bbyte[- ]for[- ]byte\b", re.IGNORECASE)),
    (
        "filler-verb",
        re.compile(
            # "harness" only in its verb-with-object shape: a test harness or an eval harness is the literal noun, and
            # skills name those constantly
            r"\b(?:delv(?:e|ing)|dive into|leverag(?:e|ing)|harness(?:ing)? the|foster(?:ing)?"
            r"|bolster(?:ing)?|underscor(?:e|ing)|streamlin(?:e|ing)|facilitat(?:e|ing)"
            r"|empower(?:ing)?|showcas(?:e|ing)|garner(?:ing)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "negation-antithesis",
        re.compile(
            r"\bnot (?:just|only|merely|simply)\b[^.\n]{1,60}?\bbut\b"
            r"|\b(?:it'?s|it is|this is|that'?s) not\b[^.\n]{1,60}?[,.]\s*(?:it'?s|it is)\b"
            r"|\bthe question is(?:n'?t| not)\b[^.\n]{1,60}?[,.]\s*it'?s\b",
            re.IGNORECASE,
        ),
    ),
]

# Australian spelling, which this primer's author writes in and which no skill's prose has a reason to depart from. A
# separate table from the no-ops above because it is a different kind of finding: a no-op is a word to cut, an
# Americanism is a word to respell, and the report says which is which.
#
# The stems are explicit rather than a general \w+ize pattern, which eats "sizes", "prized" and "capsized". Same
# precision-over-recall rule as the no-ops, each measured over the installed skills: deliberately absent are `dialog`
# (Claude Code's own permission dialog, and the HTML element), `catalog` (names a published thing, e.g.
# schemastore.org's) and the rest of the -log family with them, `tokenize`/`tokenizer` (spelled -iz- everywhere in ML),
# `program` (the computing sense is Australian too), `license`/`practice`, where the correct form turns on noun versus
# verb and a checker cannot see which, `math` (LaTeX math, and a name), `harbor` (the registry, and Safe Harbor) and
# `distill` (the DeepSeek-R1-Distill model names). tests/test_validate_skill.py holds the words the rule must catch
# and the words it must not; add to the second list before widening a pattern.
_IZE_STEMS = (
    r"apolog|author|categor|central|critic|custom|digit|emphas|final|formal|general|ideal|initial|legal|local"
    r"|maxim|memor|minim|mobil|modern|modular|neutral|normal|optim|organ|parallel|parameter|personal|priorit|real"
    r"|recogn|sanit|serial|special|standard|summar|synchron|util|visual"
)
_SPELLING_RULES: list[tuple[str, re.Pattern]] = [
    (
        "americanism",
        re.compile(
            # -ise verbs and their derivatives, with the prefixes that hide the stem from a word boundary.
            # The agent nouns (-izer, -izers, -yzer) are left out on purpose: measured over the corpus they are
            # almost always a component's name carried into prose - kicad's `analyzer` output, an `optimizer`,
            # a `serializer` - where respelling would rename the thing rather than fix the spelling.
            r"\b(?:re|de|un)?(?:" + _IZE_STEMS + r")iz(?:e|es|ed|ing|ation|ations|ational|able|ability)\b"
            # the -yse family, which takes no `i`: analyse, paralyse, catalyse
            r"|\b(?:anal|paral|catal)yz(?:e|es|ed|ing)\b"
            # -our. No -ous suffix: humorous, vigorous and laborious drop the u in Australian English too
            r"|\b(?:behavio|colo|favo|hono|labo|neighbo|flavo|humo|armo|rumo|endeavo|rigo|vigo|clamo|vapo|odo"
            r"|cando|splendo|valo|savo|parlo|tumo|ardo|glamo|demeano|fervo)"
            r"r(?:s|ed|ing|al|ally|able|ably|ful|fully|less|ite|ites|scale|hood|y|ies)?\b"
            # -ll- before a suffix, which American English single-ls; only the forms that differ, since installed,
            # fulfilled and enrolled are spelled the same in both
            r"|\b(?:cancel|label|model|travel|signal|fuel|total|marvel|level)(?:ed|ing|er|ers)\b"
            r"|\bcounsel(?:ed|ing|or|ors)\b"
            r"|\b(?:cancelation|marvelous(?:ly)?|woolen|enrollments?|fulfillments?|installments?|willful(?:ly)?"
            r"|instill|enrolls?|fulfills?|skillful(?:ly)?)\b"
            # -re. No bare `meter`: a parking meter keeps that spelling here
            r"|\b(?:cent|calib|fib|theat|lit|kilomet|centimet|millimet|millilit|somb|spect|scept|lust)er(?:s|ed|ing)?\b"
            r"|\b(?:gray(?:ish|scale)?|maneuver|aluminum|jewelry|defense|offense|pretense|judgment|acknowledgment"
            r"|sizable|aging|airplane|mold|plow|smolder|practicing|practiced)(?:s|es|ed|ing|less|y)?\b",
            re.IGNORECASE,
        ),
    ),
]

# Both tables are scanned in one pass so a term is placed and marked the same way whichever it came from; the report
# splits them again by category, since the fix differs.
_ALL_TEXT_RULES = _FILLER_RULES + _SPELLING_RULES

# Categories reported only from the Nth hit across the skill's referenced Markdown.
_FILLER_FLOOR = {"byte-identical": 2}

# Rules whose hit is as often right as wrong, keyed by the caveat the reader needs before deciding. The text report
# carries the caveat on the rule's header line and the HTML page marks the rule `?`, ranks it below the rest and
# splits it out of the brief; a rule not listed here is a fix.
POSSIBLE = {
    "americanism": "right as a proper noun (the Labor Party, the World Health Organization)",
    "dense-run": "earned when each unit carries a distinct instruction; a wall when the units restate one",
    "hard-wrap": "right where the break is meant to render, as in an address or a two-space hard break",
    "chat-residue": "right inside an example of what the agent says to the user",
    "honest-framing": "right where honesty is the subject rather than a frame; still say what to report",
    "metaphor-tic-carries": "literal for a load, a signal or a payload (the cable carries the signal); a tell when a "
                            "document, rule or check is given the job",
    "vague-referent": "fine when the things were named in the sentence before; a tell when the agent has to ask which",
    "measured-not-guessed": "literal when it reports a real method or tells the agent to check; a tell when it asserts "
                            "rigour with no method or number beside it",
}
# Rules that cannot be argued with, reported under FACTS and marked red on the page. Everything in neither set is
# probable: reported, never gated, since a skill may mean the word literally.
CERTAIN = {"invisible", "when-to-use", "description-length", "spec-error"}
# Punctuation the house style forbids: a warning that never blocks, reported apart from the no-ops and never counted
# toward their rate.
PLAIN_ONLY = ("smart-punctuation", "double-dash")

# Characters that render as nothing, or as an ordinary space, and arrive by copy from a web page: a no-break space in
# a command breaks the command, one in a description breaks the trigger phrase, and no editor shows either. Written as
# escapes, because the literal form is invisible and does not survive a round trip through anything that normalises
# whitespace. The joiners U+200C and U+200D are left out: emoji sequences carry them.
_INVISIBLE = re.compile("[\u00a0\u2007\u202f\u200b\u2060\ufeff\ue000-\uf8ff]")
_INVISIBLE_NAMES = {
    0x00A0: "no-break space", 0x2007: "figure space", 0x202F: "narrow no-break space",
    0x200B: "zero-width space", 0x2060: "word joiner", 0xFEFF: "byte-order mark",
}


def invisible_name(char: str) -> str:
    """'U+00A0 no-break space', the form the report and the page both print for a character nobody can see."""
    return "U+%04X %s" % (ord(char), _INVISIBLE_NAMES.get(ord(char), "private-use character"))


# Typographic punctuation. Skills are written with plain -, " and ', so these are flagged in prose, code and frontmatter
# alike, as a warning and never a fact; a curly quote pasted into a command breaks it too. Scripts are never scanned, so a detector can still name
# them. Escapes for the same reason as _INVISIBLE: an editor can silently swap the literal forms.
_SMART = re.compile("[\u2013\u2014\u2018\u2019\u201c\u201d\u2026]")
_SMART_NAMES = {
    0x2013: "en dash", 0x2014: "em dash", 0x2018: "left single quote", 0x2019: "right single quote",
    0x201C: "left double quote", 0x201D: "right double quote", 0x2026: "ellipsis",
}


def smart_name(char: str) -> str:
    """'U+2014 em dash', printed by the report and the page alike."""
    return "U+%04X %s" % (ord(char), _SMART_NAMES[ord(char)])


def _chars(skill_dir: Path, pattern: re.Pattern, name, bom: bool = False) -> list[tuple[str, int, int, int, str]]:
    """Every character matching pattern across a skill's referenced Markdown, frontmatter and fenced code included.
    Returns (relative path, 1-based line, start column, end column, name) per character, in file order."""
    found: list[tuple[str, int, int, int, str]] = []
    skill_root = Path(skill_dir).resolve()
    for path in skill_md_files(skill_dir):
        rel = path.relative_to(skill_root) if path.is_relative_to(skill_root) else path
        raw = path.read_bytes()
        # utf-8-sig strips a leading BOM, which is where one lands and what breaks a frontmatter parser, so it is
        # reported from the bytes as an empty span at the top of the file.
        if bom and raw.startswith(b"\xef\xbb\xbf"):
            found.append((str(rel), 1, 0, 0, name("\ufeff")))
        text = raw.decode("utf-8-sig", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            found.extend((str(rel), lineno, hit.start(), hit.end(), name(hit.group(0)))
                         for hit in pattern.finditer(line))
    return found


def _invisible(skill_dir: Path) -> list[tuple[str, int, int, int, str]]:
    """Invisible characters wherever they sit, since a no-break space does its damage in a command or a description
    as surely as in prose."""
    return _chars(skill_dir, _INVISIBLE, invisible_name, bom=True)


def _smart(skill_dir: Path) -> list[tuple[str, int, int, int, str]]:
    """Typographic dashes, quotes and ellipses wherever they sit."""
    return _chars(skill_dir, _SMART, smart_name)

# Findings are grouped one line per distinct term, not one per occurrence: the agent fixes a word everywhere at once, so
# ten hits on "comprehensive" is one action, not ten. These cap the grouped lines and the locations shown per line.
FILLER_LIST_MAX = 10
FILLER_LOCATIONS_MAX = 6

# A "When to use" section in the body. The body is only read once the description has already fired, so a section
# telling the agent when to use the skill is guidance for a decision made before the file was opened. It spends
# always-loaded tokens restating the frontmatter, and the restatement is usually looser than the description it copies.
# Anchored so it fires only when the heading stops at the skill itself. "When not to use", "When to use X instead of Y"
# and "When to use <a tool or branch>" narrow or pick something the description could not carry, and are read at the
# point they still change behaviour. The tail class absorbs punctuation and an ATX closing sequence ("## When to use ##")
# but not "C#" or "#1", which need a non-class character first. Backtracking stays linear: each optional `\s+` must be
# followed by a fixed word, and the tail is a single class anchored to the end.
_REDUNDANT_HEADING = re.compile(
    r"^#{1,6}\s+(?:when\s+(?:to|you\s+should|i\s+should|should\s+(?:i|you))\s+"
    r"(?:use|apply|invoke|trigger|reach\s+for)"
    r"(?:\s+(?:this|the|it|them|these))?(?:\s+(?:skill|primer))?"
    r"|when\s+this\s+skill\s+applies)[\s:?.#]*$",
    re.IGNORECASE)


def _redundant_sections(skill_dir: Path) -> list[tuple[int, str, int, int, str]]:
    """"When to use" sections across a skill's loadable Markdown, largest first.

    Returns (lines the section spans, relative path, 1-based heading line, 1-based
    last line, heading text) - the shape the other block findings share, so the
    report shades the whole section rather than the heading alone. The span is what
    the finding is about: the cost is the section, not the title on it.
    """
    found: list[tuple[int, str, int, int, str]] = []
    skill_root = Path(skill_dir).resolve()
    for path in skill_md_files(skill_dir):
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        match = _FRONTMATTER_RE.match(text)
        body = text[match.end():] if match else text
        first_line = (text[: match.end()].count("\n") + 1) if match else 1
        rel = str(path.relative_to(skill_root) if path.is_relative_to(skill_root) else path)
        lines = list(enumerate(body.splitlines(), start=first_line))
        fence: str | None = None
        open_at: tuple[int, int, str] | None = None  # (heading line, heading depth, heading text)
        for lineno, line in lines:
            stripped = line.strip()
            if fence is not None:
                if _fence_close(stripped, fence):
                    fence = None
                continue
            if (opened := _fence_open(stripped)) is not None:
                fence = opened
                continue
            if not _HEADING.match(stripped):
                continue
            depth = len(stripped) - len(stripped.lstrip("#"))
            if open_at is not None and depth <= open_at[1]:
                found.append((lineno - open_at[0], rel, open_at[0], lineno - 1, open_at[2]))
                open_at = None
            if open_at is None and _REDUNDANT_HEADING.match(stripped):
                open_at = (lineno, depth, stripped)
        if open_at is not None:
            end = lines[-1][0] if lines else open_at[0]
            found.append((end - open_at[0] + 1, rel, open_at[0], end, open_at[2]))
    return sorted(found, reverse=True)


# A table cell longer than this is prose, not data. Tables are read as a grid: a sentence in a cell has to be read
# linearly, so the reader pays the grid's cost and gets none of its benefit, and the row wraps or overflows the moment
# the column is narrow. Matches rewrite-slop's threshold, since the two tools judge the same shape.
TABLE_CELL_MAX = 20


def _prose_tables(skill_dir: Path) -> list[tuple[int, str, int, int, str]]:
    """Tables holding a cell over TABLE_CELL_MAX across a skill's loadable Markdown.

    Returns (prose cells, relative path, 1-based first row, 1-based last row,
    opening row) - the block findings' shape - largest first. One finding per
    table, not per row: a table full of prose is one decision, and reporting each
    row would bury a page under identical entries.
    """
    found: list[tuple[int, str, int, int, str]] = []
    skill_root = Path(skill_dir).resolve()
    rule_row = re.compile(r"^[|\s:-]+$")
    for path in skill_md_files(skill_dir):
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        match = _FRONTMATTER_RE.match(text)
        body = text[match.end():] if match else text
        first_line = (text[: match.end()].count("\n") + 1) if match else 1
        rel = str(path.relative_to(skill_root) if path.is_relative_to(skill_root) else path)
        fence: str | None = None
        start = end = wide = 0
        opening = ""
        for lineno, line in enumerate([*body.splitlines(), ""], start=first_line):
            stripped = line.strip()
            if fence is not None:
                if _fence_close(stripped, fence):
                    fence = None
                continue
            if (opened := _fence_open(stripped)) is not None:
                fence = opened
                continue
            if stripped.startswith("|"):
                if not start:
                    start, opening = lineno, stripped
                end = lineno
                if not rule_row.fullmatch(stripped):
                    wide += sum(1 for cell in stripped.strip("|").split("|")
                                if len(cell.strip()) > TABLE_CELL_MAX)
            elif start:
                if wide:
                    found.append((wide, rel, start, end, opening))
                start = end = wide = 0
                opening = ""
    return sorted(found, reverse=True)


def description_span(skill_dir: Path) -> tuple[int, int] | None:
    """(1-based first line, 1-based last line) of the description in SKILL.md's
    frontmatter, or None if there is no frontmatter or no description key.

    Read off the raw lines rather than from the parsed mapping, because the report
    marks the source the reader is looking at, and a folded scalar runs over lines
    the parser has already joined into one.
    """
    path = Path(skill_dir) / "SKILL.md"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    match = _FRONTMATTER_RE.match(text)
    if match is None:
        return None
    lines = match.group(1).splitlines()
    key = re.compile(r"^[A-Za-z_][\w-]*\s*:")
    for i, line in enumerate(lines):
        if not line.lower().startswith("description:"):
            continue
        end = i
        for j in range(i + 1, len(lines)):
            if key.match(lines[j]):
                break
            end = j
        return i + 2, end + 2  # +2: the opening --- line, plus 1-based counting
    return None


_INLINE_CODE = re.compile(r"`[^`\n]*`")


def _blank_inline_code(line: str) -> str:
    """Inline code blanked to equal-length spaces, so a term inside backticks is
    not matched while every offset into the result still maps onto the raw line."""
    return _INLINE_CODE.sub(lambda m: " " * len(m.group(0)), line)


# A link target, reference definition, href or bare URL is an address, not a sentence: a heading slug doubles its
# hyphens where the heading had an ampersand (#metal--rock), and a path segment can spell any word. A URL stops before
# trailing punctuation, so the sentence after it is still scanned.
_ADDRESS = re.compile(r'^\[[^\]]+\]:\s*\S+|(?<=\])\([^)]*\)|\bhref="[^"]*"|\bhttps?://\S+?(?=[.,;:!?)]*(?:\s|$))')


def _filler_scan(line: str) -> str:
    """The text the filler rules match against: one line stripped, with inline
    code, link targets and URLs blanked, so sentence boundaries either side of a span stay intact.

    Shared with anything that needs to place a finding rather than just count it
    - a caller that rebuilt this preprocessing itself would drift silently the
    first time a step is added here.
    """
    return _ADDRESS.sub(lambda m: " " * len(m.group(0)), _blank_inline_code(line.strip()))


def _filler(skill_dir: Path) -> list[tuple[str, str, int, str]]:
    """Scan referenced Markdown for lexical no-ops. Returns
    (category, relative path, 1-based line, matched text), in file order.
    Fenced blocks, inline code, and frontmatter are skipped."""
    found: list[tuple[str, str, int, str]] = []
    skill_root = Path(skill_dir).resolve()
    for path in skill_md_files(skill_dir):
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        match = _FRONTMATTER_RE.match(text)
        body = text[match.end():] if match else text
        first_line = (text[: match.end()].count("\n") + 1) if match else 1
        rel = path.relative_to(skill_root) if path.is_relative_to(skill_root) else path
        fence: str | None = None
        for lineno, line in enumerate(body.splitlines(), start=first_line):
            stripped = line.strip()
            if fence is not None:
                if _fence_close(stripped, fence):
                    fence = None
                continue
            if (opened := _fence_open(stripped)) is not None:
                fence = opened
                continue
            scan = _filler_scan(line)
            for category, pattern in _ALL_TEXT_RULES:
                for hit in pattern.finditer(scan):
                    found.append((category, str(rel), lineno, hit.group(0).strip()))
    tally: dict[str, int] = {}
    for category, *_ in found:
        tally[category] = tally.get(category, 0) + 1
    return [f for f in found if tally[f[0]] >= _FILLER_FLOOR.get(f[0], 1)]


def _bold(skill_dir: Path) -> dict | None:
    """Mid-sentence bold across a skill's referenced Markdown, or None under the gates.

    Returns the rate per 1000 words, the band, the spans, and the phrases ranked
    by repetition. Spans are (relative path, 1-based line, start column, end
    column, phrase) against the raw line, so the HTML report marks the ones this
    counted rather than searching the text again and finding the exempt ones too.

    Table rows are skipped entirely, matching how _structure already classes them:
    a `|` row is structured data, and a trailing badge in a cell ("**macOS only**")
    is labelling rather than emphasis inside a sentence. Counting them flagged
    reference tables of keybindings and config options - the densest true
    negatives in the corpus this was calibrated against.

    Words are counted over the same lines the spans come from. A denominator that
    included fenced code and tables would hide the habit in a script-heavy skill.
    """
    spans: list[tuple[str, int, int, int, str]] = []
    words = 0
    skill_root = Path(skill_dir).resolve()
    for path in skill_md_files(skill_dir):
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        match = _FRONTMATTER_RE.match(text)
        body = text[match.end():] if match else text
        first_line = (text[: match.end()].count("\n") + 1) if match else 1
        rel = path.relative_to(skill_root) if path.is_relative_to(skill_root) else path
        fence: str | None = None
        for lineno, line in enumerate(body.splitlines(), start=first_line):
            stripped = line.strip()
            if fence is not None:
                if _fence_close(stripped, fence):
                    fence = None
                continue
            if (opened := _fence_open(stripped)) is not None:
                fence = opened
                continue
            if stripped.startswith("|"):
                continue
            scan = _blank_inline_code(line)
            words += len(scan.split())
            for hit in BOLD.finditer(scan):
                if BOLD_OPENS.fullmatch(scan[: hit.start()]):
                    continue
                # The phrase is read off the raw line: blanking is length-preserving, so the offsets hold, and the
                # report shows the backticked identifier rather than the gap left where it was blanked out.
                inner = hit.span(1) if hit.group(1) is not None else hit.span(2)
                spans.append((str(rel), lineno, hit.start(), hit.end(),
                              line[inner[0]:inner[1]].strip()))

    if words < BOLD_SHORT or len(spans) < BOLD_LEAST:
        return None
    rate = 1000 * len(spans) / words
    if rate < BOLD_RATE:
        return None
    return {
        "rate": rate,
        "total": len(spans),
        "words": words,
        "band": "ABUSED" if rate >= BOLD_ABUSED else "SLOPPY",
        "spans": spans,
        "where": sorted({(rel, lineno) for rel, lineno, _s, _e, _p in spans}),
        "worst": Counter(p.lower() for *_at, p in spans).most_common(BOLD_LIST_MAX),
    }


def _bold_listing(stats: dict) -> list[str]:
    """The bold finding as report lines: the band, then the phrases behind it."""
    spots = list(dict.fromkeys(f"{rel}:{lineno}" for rel, lineno in stats["where"]))
    shown = ", ".join(spots[:FILLER_LOCATIONS_MAX])
    if len(spots) > FILLER_LOCATIONS_MAX:
        shown += f", +{len(spots) - FILLER_LOCATIONS_MAX} more"
    phrases = ", ".join(f'"{w}" x{n}' if n > 1 else f'"{w}"' for w, n in stats["worst"])
    return [f"    {shown}", f"    bolded: {phrases}"]


def _filler_listing(group: list[tuple[str, str, int, str]]) -> list[str]:
    """One line per distinct term, most frequent first:
    '[category] "term" x3 - SKILL.md:12, references/a.md:3'."""
    terms: dict[tuple[str, str], list[str]] = {}
    for category, path, lineno, hit in group:
        key = (category, " ".join(hit.split()[:8]).lower())
        terms.setdefault(key, []).append(f"{path}:{lineno}")
    ordered = sorted(terms.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    out = []
    for (category, term), hits in ordered[:FILLER_LIST_MAX]:
        spots = list(dict.fromkeys(hits))  # two hits on one line are one place to look
        shown = ", ".join(spots[:FILLER_LOCATIONS_MAX])
        if len(spots) > FILLER_LOCATIONS_MAX:
            shown += f", +{len(spots) - FILLER_LOCATIONS_MAX} more"
        count = f" x{len(hits)}" if len(hits) > 1 else ""
        out.append(f'    [{category}] "{term}"{count} - {shown}')
    if len(ordered) > FILLER_LIST_MAX:
        out.append(f"    ... +{len(ordered) - FILLER_LIST_MAX} more terms")
    return out


def _listing(group: list, unit: str) -> list[str]:
    """Indented finding lines: 'path:line (Nw) "opening words..."'."""
    out = [
        f'    {path}:{lineno} ({size}{unit}) "{" ".join(opening.split()[:8])}..."'
        for size, path, lineno, _end, opening, *_ in group[:BLOB_LIST_MAX]
    ]
    if len(group) > BLOB_LIST_MAX:
        out.append(f"    ... +{len(group) - BLOB_LIST_MAX} more")
    return out


def _dense_listing(group: list) -> list[str]:
    """One line per run: 'path:first-last (3 units, 310w, longest 120w) "opening words..."'."""
    out = [
        f'    {path}:{first}-{last} ({count} {"list items" if listed else "units"}, {size}w, '
        f'longest {longest}w) "{" ".join(opening.split()[:8])}..."'
        for size, path, first, last, opening, count, longest, listed in group[:BLOB_LIST_MAX]
    ]
    if len(group) > BLOB_LIST_MAX:
        out.append(f"    ... +{len(group) - BLOB_LIST_MAX} more")
    return out


def build_report(skill_dir: Path, use_tiktoken: bool = False,
                 report_only: bool = False) -> tuple[str, str, str, bool]:
    """Sectioned report that routes the reading agent's attention: FACTS are
    always-loaded costs to fix, SIGNALS are branch-loaded findings to judge,
    INFO is context. Returns (text, rating, advice); main() enforces the
    rating by exit code (Poor fails, OK warns)."""
    budget_lines, rating, advice, driver_is_main, within_budget = _budget(skill_dir, use_tiktoken)
    pct, skill_blobs, ref_blobs, long_code, dense, wrapped = _structure(skill_dir)
    filler = _filler(skill_dir)
    emphasis = _bold(skill_dir)
    invisible = _invisible(skill_dir)
    smart = _smart(skill_dir)
    redundant = _redundant_sections(skill_dir)
    prose_tables = _prose_tables(skill_dir)

    facts: list[str] = []
    # The description is the one string loaded on every turn of every session, whether the skill fires or not, so an
    # over-long one is the most expensive finding the report can carry. It leads FACTS for that reason.
    desc_errors, desc_warnings = description_findings(skill_description(skill_dir))
    for line in desc_errors + desc_warnings:
        facts.append(f"  {line}")
    # A section answering a question the agent already answered by loading the file. Certain, and first: it is the
    # cheapest large cut on the page, and it says the skill was written by someone who had not worked out that the
    # description is what does the deciding.
    if redundant:
        facts.append(
            f"  \"When to use\" sections ({len(redundant)}) - the body only loads after the description "
            "already fired, so this restates the trigger to an agent that has acted on it. Delete the "
            "section; move any trigger it names into the description:"
        )
        facts.extend(_listing(redundant, " lines"))
    # Certain wherever it sits, so it goes under the heading that says fix rather than judge.
    if invisible:
        facts.append(f"  Invisible characters ({len(invisible)}) - replace with a plain space, or delete:")
        facts.extend(_filler_listing([("invisible", rel, lineno, name) for rel, lineno, _s, _e, name in invisible]))
    loader_facts, portability = loader_checks.findings(
        skill_dir, referenced_md_files(skill_dir), portable=not report_only
    )
    facts.extend(loader_facts)
    # A reference driving the rating is a branch-loaded cost, so its cure belongs under SIGNALS - FACTS is labelled
    # always-loaded.
    if advice and driver_is_main:
        facts.append(f"  {advice}")
    if skill_blobs:
        facts.append(f"  Blobs in SKILL.md ({len(skill_blobs)} text units of {BLOB_WORDS}+ words):")
        facts.extend(_listing(skill_blobs, "w"))

    signals: list[str] = []
    if advice and not driver_is_main:
        signals.append(f"  {advice}")
    if ref_blobs:
        signals.append(f"  Blobs in references ({len(ref_blobs)} text units of {BLOB_WORDS}+ words):")
        signals.extend(_listing(ref_blobs, "w"))
        if len(ref_blobs) >= REF_BLOB_WARN:
            signals.append(
                "  References must stay tight - the load rating trusts them; "
                "run the compression pass over the waffle."
            )
    if long_code:
        signals.append(
            f"  Code blocks over {CODE_FENCE_LINES} lines ({len(long_code)}) - "
            "inline scripts belong in scripts/, templates in assets/:"
        )
        signals.extend(_listing(long_code, " lines"))
    if prose_tables:
        signals.append(
            f"  Prose tables ({len(prose_tables)}) - a cell over {TABLE_CELL_MAX} characters is read "
            "linearly, so the grid costs a wrap and buys nothing. Use bullets for text, and keep "
            "tables for short structured values:"
        )
        signals.extend(_listing(prose_tables, " prose cells"))
    if dense:
        signals.append(
            f"  Dense runs ({len(dense)}) - {DENSE_RUN}+ consecutive units of {DENSE_WORDS}+ words, or "
            f"{DENSE_LIST_RUN}+ list items of {DENSE_LIST_WORDS}+, with nowhere to rest "
            f"(? {POSSIBLE['dense-run']}):"
        )
        signals.extend(_dense_listing(dense))
    # One line, and none on the post-edit hook's run: a hand-wrapped skill would otherwise reprint a listing after every
    # edit, spending context on a cosmetic finding and inviting a rewrap nobody asked for. The HTML page shades each unit.
    if wrapped and not report_only:
        per_file = Counter(str(w[1]) for w in wrapped)
        signals.append(
            f"  Hard-wrapped text ({len(wrapped)} paragraphs or list items: "
            f"{', '.join(f'{rel} {n}' for rel, n in per_file.items())}) - Markdown joins the lines anyway, so put each "
            f"on one line (? {POSSIBLE['hard-wrap']})"
        )
    # One scan, four findings: a no-op is a word to cut, a possible one a word to read in context first, a dash a
    # character to replace, an Americanism a word to respell.
    no_ops = [f for f in filler if f[0] not in POSSIBLE and f[0] not in PLAIN_ONLY]
    maybe = [f for f in filler if f[0] in POSSIBLE and f[0] != "americanism"]
    spellings = [f for f in filler if f[0] == "americanism"]
    plain = ([("smart-punctuation", rel, lineno, name) for rel, lineno, _s, _e, name in smart]
             + [f for f in filler if f[0] in PLAIN_ONLY])
    if no_ops:
        signals.append(
            f"  Lexical no-ops ({len(no_ops)}) - cut the word or state the claim plainly:"
        )
        signals.extend(_filler_listing(no_ops))
    for rule in dict.fromkeys(f[0] for f in maybe):
        group = [f for f in maybe if f[0] == rule]
        signals.append(f"  Possible no-ops, {rule} ({len(group)}) - read in context before cutting "
                       f"(? {POSSIBLE[rule]}):")
        signals.extend(_filler_listing(group))
    # A warning, never a fact: the house style forbids it, but it changes nothing the agent does.
    if plain:
        signals.append(f"  Smart punctuation ({len(plain)}) - use plain -, \" and '. Dash, quote and ellipsis "
                       "characters are found anywhere in the Markdown, code and frontmatter included; -- only in prose:")
        signals.extend(_filler_listing(plain))
    if spellings:
        signals.append(
            f"  American spellings ({len(spellings)}) - use the Australian form (-ise, -our, -re, doubled l) "
            f"(? {POSSIBLE['americanism']}):"
        )
        signals.extend(_filler_listing(spellings))
    if emphasis:
        signals.append(
            f"  Bold {emphasis['band']} ({emphasis['rate']:.1f} mid-sentence bolds per "
            f"1000 words, sloppy over {BOLD_RATE:.0f}, abused at {BOLD_ABUSED:.0f}); "
            f"{emphasis['total']} over {emphasis['words']} words - keep bold for the "
            "lead of a bullet or a label, and let the sentence carry the rest:"
        )
        signals.extend(_bold_listing(emphasis))

    out = list(budget_lines)
    if facts:
        out.append("FACTS (always-loaded cost - fix these):")
        out.extend(facts)
    if signals:
        out.append("SIGNALS (branch-loaded - judge each: earned detail or waffle?):")
        out.extend(signals)
    # Empty on the post-edit hook's run: a Claude Code-only skill would otherwise be told about Codex after every edit.
    if portability:
        out.append("PORTABILITY (Codex and GitHub Copilot - act on these only when the skill must run there):")
        out.extend(portability)
    out.append("INFO:")
    if pct is not None:
        out.append(f"  Structure: {pct}% of body words in paragraph prose")
    if skill_blobs or ref_blobs:
        out.append(
            f"  A blob is any text unit of {BLOB_WORDS}+ words, any shape (paragraph, "
            "list item, quote, table row); shrink by deleting words, not by reshaping."
        )
    if not facts and not signals:
        out.append("  No blobs, dense runs, oversized code blocks, lexical no-ops, American spellings, bold abuse, "
                   "invisible characters or smart punctuation found.")
    return "\n".join(out), rating, advice, within_budget


def parse_frontmatter(text: str) -> dict:
    """Parse a SKILL.md's leading YAML frontmatter with a standard YAML loader.

    PyYAML rather than skills-ref's StrictYAML: StrictYAML rejects flow-style arrays
    ("allowed-tools: [Read]") on style grounds, while the real loaders (Claude Code,
    Copilot) accept them.

    Raises ValueError if there is no frontmatter block or it is not a mapping, and
    propagates yaml.YAMLError for malformed YAML (e.g. an unquoted description with a
    bare colon, which is a genuine error the real loaders would also reject).
    """
    assert yaml is not None  # callers guard via lint()'s dependency check
    match = _FRONTMATTER_RE.match(text)
    if match is None:
        raise ValueError("No YAML frontmatter block found at the top of SKILL.md")
    data = yaml.safe_load(match.group(1))
    if not isinstance(data, dict):
        raise ValueError("Frontmatter is not a YAML mapping")
    return data


# Claude Code extension fields documented at code.claude.com/docs/en/skills (verified 2026-07). Valid in Claude Code but
# outside the cross-vendor spec.
CLAUDE_CODE_FIELDS = {
    "when_to_use",
    "argument-hint",
    "arguments",
    "disable-model-invocation",
    "user-invocable",
    "allowed-tools",  # also in the spec; listed for completeness
    "disallowed-tools",
    "model",
    "effort",
    "context",
    "agent",
    "paths",
    "hooks",
    "shell",
}


def skill_description(skill_dir: Path) -> str:
    """The description from SKILL.md frontmatter, or "" if it cannot be read.

    Needs PyYAML, because the field is regularly a folded scalar (`>-`) running to
    a dozen lines, and a regex reader gets its word count wrong. Reporting no
    finding beats reporting a wrong one, so every failure returns "".
    """
    if yaml is None:
        return ""
    path = Path(skill_dir) / "SKILL.md"
    if not path.is_file():
        return ""
    try:
        metadata = parse_frontmatter(path.read_text(encoding="utf-8-sig", errors="ignore"))
    except (yaml.YAMLError, ValueError):
        return ""
    return str(metadata.get("description") or "")


def _load_skills_ref():
    """Import skills-ref lazily, so the token estimator and frontmatter parser
    work without it; only the spec validation needs it. Exit with the run-via-uv
    hint when it is missing."""
    try:
        from skills_ref import validator  # pyright: ignore[reportMissingImports]  # PEP 723 dep
        from skills_ref.parser import find_skill_md  # pyright: ignore[reportMissingImports]
    except ModuleNotFoundError:
        print("Error: dependencies not found. Run this script with uv:")
        print(f"  uv run {sys.argv[0]} <skill_directory>")
        sys.exit(1)
    return validator, find_skill_md


def _require_yaml() -> None:
    """Exit with the run-via-uv hint when PyYAML is absent."""
    if yaml is None:
        print("Error: dependencies not found. Run this script with uv:")
        print(f"  uv run {sys.argv[0]} <skill_directory>")
        sys.exit(1)


def lint(skill_dir: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a skill directory."""
    _require_yaml()
    assert yaml is not None  # narrowed by the check above

    skill_dir = Path(skill_dir)

    if not skill_dir.exists():
        return [f"Path does not exist: {skill_dir}"], []
    if not skill_dir.is_dir():
        return [f"Not a directory: {skill_dir}"], []

    validator, find_skill_md = _load_skills_ref()

    # Agent Skills spec fields (cross-vendor), sourced from skills-ref's own allowlist so it tracks the reference
    # library: name, description, license, allowed-tools, metadata, compatibility.
    spec_fields = set(validator.ALLOWED_FIELDS)
    known_fields = spec_fields | CLAUDE_CODE_FIELDS

    skill_md = find_skill_md(skill_dir)
    if skill_md is None:
        return ["Missing required file: SKILL.md"], []

    try:
        metadata = parse_frontmatter(skill_md.read_text(encoding="utf-8-sig", errors="ignore"))
    except (yaml.YAMLError, ValueError) as e:
        return [f"Invalid YAML frontmatter: {e}"], []

    # Unknown fields are warnings, not errors: a typo, or a field newer than this linter. Either way, surface it without
    # failing the build.
    unknown = sorted(set(metadata) - known_fields)
    warnings = [
        f"Unrecognised frontmatter field '{field}' "
        "(typo, or newer than this linter knows). "
        "See https://code.claude.com/docs/en/skills#frontmatter-reference"
        for field in unknown
    ]
    values = (metadata[field] for field in unknown)
    chars = sum(len(value if isinstance(value, str) else yaml.safe_dump(value)) for value in values)
    if chars > loader_checks.FRONTMATTER_FIELD_CHARS:
        warnings.append(
            f"Unrecognised frontmatter fields hold {chars} characters: Claude Code and Copilot strip frontmatter "
            "before the agent reads the skill, so none of that text reaches it - move instructions into the body "
            "[CC-FM-STRIPPED]"
        )

    # Run the spec's real checks as hard errors. Strip non-spec fields first so skills-ref's own allowlist doesn't
    # re-flag the extensions we just allowed.
    spec_metadata = {k: v for k, v in metadata.items() if k in spec_fields}
    errors = validator.validate_metadata(spec_metadata, skill_dir)

    desc_errors, desc_warnings = description_findings(metadata.get("description") or "")
    errors.extend(desc_errors)
    warnings.extend(desc_warnings)

    return errors, warnings


def validate_one(
    skill_dir: Path, use_tiktoken: bool = False, report_only: bool = False
) -> tuple[list[str], bool]:
    """Validate one skill; return (output lines, passed). Returns rather than
    exiting, so one unusable path fails only itself in a batch."""
    skill_dir = Path(skill_dir)
    if not skill_dir.is_dir():
        return [f"Error: directory does not exist: {skill_dir}"], False
    # Before the existence check: on a case-sensitive filesystem a wrongly cased manifest is otherwise reported missing.
    if (actual := loader_checks.manifest_name(skill_dir)) is not None:
        casing = (
            f"Error: manifest is named '{actual}', not SKILL.md, in {skill_dir} - Codex never loads another casing, "
            "and Claude Code and Copilot load it only on a case-insensitive filesystem [CC-CASING]"
        )
        return [casing], False
    if not (skill_dir / "SKILL.md").is_file():
        return [f"Error: no SKILL.md in {skill_dir}"], False

    report_text, rating, advice, within_budget = build_report(skill_dir, use_tiktoken=use_tiktoken,
                                                              report_only=report_only)
    # Token-budget gate on the worst-case load (see _budget): "Poor" fails the build; "OK" warns via the report's FACTS
    # section. A justified metadata.skill-lint.max-load-tokens the load fits inside clears both. Ratings and cures live
    # in the primer's "Validating a Skill" and "Failure Modes" sections.
    over_budget = rating == "Poor" and not within_budget

    if report_only:
        # The description rule is the primer's own, not the spec's, and needs only PyYAML. Routing it solely through
        # lint() meant the stdlib path the post-edit hook runs never checked it, so a 119-word description passed
        # unremarked on every edit - the one finding that costs every agent context on every turn.
        desc_errors, desc_warnings = description_findings(skill_description(skill_dir))
        out = [f"Warning: {warning}" for warning in desc_warnings]
        out.append(report_text)
        if desc_errors:
            out.append(f"Validation failed ({len(desc_errors)} error(s)):")
            out.extend(f"  - {error}" for error in desc_errors)
        return out, not over_budget and not desc_errors

    errors, warnings = lint(skill_dir)
    if over_budget:
        errors.append(advice)

    out = [f"Warning: {warning}" for warning in warnings]
    out.append(report_text)
    if errors:
        out.append(f"Validation failed ({len(errors)} error(s)):")
        out.extend(f"  - {error}" for error in errors)
        return out, False

    clean = not warnings and (rating in ("Great", "Good") or within_budget)
    out.append("Skill is valid!" if clean else "Skill is valid (with warnings).")
    return out, True


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate one or more skills against the Agent Skills spec "
        "and report their token budgets."
    )
    parser.add_argument("skill_directory", nargs="+", help="skill directories to validate")
    parser.add_argument(
        "--tiktoken",
        action="store_true",
        help="count tokens with the tiktoken BPE tokeniser instead of the chars/N "
        "heuristic (needs the tiktoken package; run via `uv run --with tiktoken`)",
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="print the token-budget and structure reports and skip the spec "
        "checks; stdlib-only, so it runs with plain python3 (used by the "
        "post-edit hook)",
    )
    if len(sys.argv) == 1:
        parser.print_help()
        sys.exit(2)
    args = parser.parse_args()
    # Resolved so `.` works: skills-ref matches the directory basename against the skill name, and Path(".") has none.
    # Report headers echo the argument as given so a batch reads back in the caller's own terms.
    skill_dirs = [(d, Path(d).resolve()) for d in args.skill_directory]

    # Resolve optional dependencies before the first report prints, so a missing one fails immediately instead of
    # part-way through a batch.
    if args.tiktoken:
        _tiktoken_encoding()
    if not args.report_only:
        _require_yaml()
        _load_skills_ref()

    failures = 0
    multi = len(skill_dirs) > 1
    # Serial on purpose: GIL-bound regex over small files (~200ms for a 60-skill corpus); a thread pool measured 50%
    # slower.
    for given, skill_dir in skill_dirs:
        lines, ok = validate_one(
            skill_dir, use_tiktoken=args.tiktoken, report_only=args.report_only
        )
        if multi:
            print(f"=== {given} ===")
        print("\n".join(lines))
        if multi:
            print()
        failures += not ok

    if multi:
        print(f"{len(skill_dirs) - failures}/{len(skill_dirs)} skill(s) passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
