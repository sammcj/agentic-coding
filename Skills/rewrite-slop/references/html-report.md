# The HTML report

Read this only when the user has said "slopsummary", or asked for a report, a page, or a visual of what was flagged. The rewrite phases never call it, and it changes no text.

## Running it

```
python3 scripts/render_report.py FILE [FILE ...] [--against ORIG] [--findings JSON] [-o OUT]
```

Stdlib only, no network. It writes one self-contained HTML file and prints its absolute path; `--help` covers each argument.

- `FILE` is the text the user wants read. After a rewrite that is the rewrite, with the original as `--against ORIG` for the before-and-after block.
- Several files share one page, a tab each. `--against` compares every one to the same original, which suits two candidate rewrites of one draft.
- Output goes to `~/Downloads`, else the temp directory. Pass `-o` only when the user names a path.

## Passing your findings

Read the text against SKILL.md's tiers first, as in Phase 2. Pass what no pattern catches with `--findings`, a JSON file or `-` for stdin:

```json
{"themes": ["Each claim arrives twice, once as an adjective and once as a fact."],
 "findings": [{"grade": "probable", "finding": "Paragraph two restates paragraph one.", "where": "L9-14", "fix": "Cut paragraph two.", "rule": "Paraphrase repetition"},
  {"grade": "keep", "finding": "'Robust' is the product's name here.", "where": "L3"}]}
```

- `grade` is `probable` (a tell you are sure of), `possible` (a read), or `keep` (a script finding that is right in context). `grade` and `finding` are required.
- `where` as a line (`L12`, `L12-14`) makes the row jump to it. With several files, `file` names which one.
- Themes: up to 5, each one sentence naming a habit several findings share. None when they share none.
- Leave out what `check_output.py` already reports. Good candidates: paraphrase repetition, synonym cycling, false ranges, unearned significance, generic sentences, decorative triads, "-ing" tails, a contrast the regex missed, a flagged word that is correct in context, a long paragraph worth its length.

## What to hand back

Give the user the path and stop. Do not open it: `open` is often sandboxed, and a failed launch reads as a failed report. Do not paste the HTML, restate the themes or findings, or walk through the layout.

Add one line naming the finding you would fix first, and why. When the user's aim is to hand the work to another agent, mention the Copy brief button once: it puts every finding on the clipboard as text with its reason, the reviewer's findings first and the keep list telling that agent what to leave alone.

If the text renders in a narrow column, the source is hard-wrapped and the page shows it as written. That is not a fault.

## Reading the page

- The verdict is the register band when there is one, MINOR SLOP while anything is found, and CLEAN only when nothing is. A `probable` reviewer finding counts; a `keep` does not.
- Marks and shaded blocks sit on one ramp by confidence: yellow possible, orange probable, red certain. Mid-sentence bold is blue, since no single bold is the defect. Hovering the text shows the rule and its reason at the cursor.
- Clicking a row jumps to its place in the text, clicking a shaded block selects its row, and clicking a term holds every use of it.
