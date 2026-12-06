# rewrite-slop Rules

## Check the upstream sources when updating this skill

When asked to update or improve this skill, check whichever of these are available before deciding what to change. Each moves on its own schedule. None is required: skip any that is missing rather than trying to obtain it.

- If the `skill-creator-primer` skill is installed, its `scripts/validate_skill.py` holds detection this skill borrows from (`_FILLER_RULES`, blob and structure analysis, grouped findings). Reconcile any rule that exists in both.

- `references/refresh-vocabulary.md` describes the procedure and the traps. Follow it rather than re-deriving from scratch.
- `references/html-report.md` instructs the agent on how to generate a static HTML report if requested. What constrains a change to the renderer is in `scripts/render_report.py`'s module docstring.

## Tests for the bundled scripts

`tests/` holds stdlib tests for `scripts/`. They are development tooling: the skill never runs them, so they stay out of SKILL.md.

After changing any Python under `scripts/`, before reporting the work done:

- Run them all from the skill directory: `python3 -m unittest discover -s tests`. All must pass.
- Add a test for the behaviour you changed, and check it fails without the change.
- Assert on what an agent reading the output depends on (which rule fires, what the page links to, the verdict), not on wording.

## External resources

- `github.com/louisabraham/load-bearing`, the ranking behind Tier 2. Re-fits daily.
- `github.com/berenslab/llm-excess-vocab`, the excess ratios behind Tier 3.

## Update CHANGELOG.md after changes

After making any change to this skill (SKILL.md, resources, scripts): You MUST update `CHANGELOG.md`:

- Add a concise TLDR of the change(s) as bullet point(s) under today's date heading (`## YYYY-MM-DD`, newest first), creating the heading if it doesn't exist. No versioning is required.
- Squash changes within the same day (do not add changes to changes).
