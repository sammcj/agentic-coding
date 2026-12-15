# bento-slides skill

Bento source, when cloned, lives at `~/git/bento`; `slides/src/model.ts` is the format and `docs/agents.md` is the source of bento.page/agents.md.

## Conventions

- `references/agents-<version>.md` is a pruned copy of bento.page/agents.md. On refresh: curl the URL, re-apply the cuts listed in its header, rename to the new Bento version, log the read date in CHANGELOG.md.
- To see what changed upstream, `git -C ~/git/bento fetch --tags`, then diff `git -C ~/git/bento show v<previous>:docs/agents.md` (it prints `__APP_VERSION__` where the guide prints the version) against the download. New text in a cut section may still belong in `format-reference.md`.
- `scripts/bento_file.mjs` decodes the runtime blocks (`type="bento/<packing>"`) and throws on a packing it does not know. When a release changes it, port the decoder from the deck's plain loader `<script>`, then check the output with `node --check` and the `__bentoRuntime` version marker.
- `references/format-reference.md` holds what agents.md lacks or gets wrong; correct it there rather than editing the vendored copy beyond `[version]`-tagged fixes.
- Each rule lives in one file. SKILL.md "Critical gotchas" holds the rules that bite most; everything else goes in a reference, and other files point to it.
- A rule a script can check belongs in `scripts/render_check.mjs` as a warning, not in the SKILL.md self-audit.
- `render_check.mjs` reads the latest version from the release manifest and the skill's version from the `agents-<version>.md` filename. It prints a note when a deck is behind the release, or differs from the references, so the rename on refresh also updates that check.

## Trigger evals

`evals/trigger.json`; run outside the sandbox after any description change:

```bash
~/.claude/skills/skill-creator-primer/scripts/eval_triggering.py --skill-path ~/.claude/skills/bento-slides --eval-set ~/.claude/skills/bento-slides/evals/trigger.json --model claude-sonnet-5
```

## Update CHANGELOG.md after changes

After a change that alters how this skill behaves - SKILL.md, references, scripts - you MUST add a bullet to `CHANGELOG.md` under today's date heading (`## YYYY-MM-DD`, newest first), creating the heading if absent.

- One line, under 15 words. What changed, not how it was built.
- Skip trivia: wording, formatting, typos, file moves, no-behaviour refactors. Git history covers those.
- Write more than one line only if a future agent couldn't recover the reasoning from the source.
- Squash changes within the same day (do not add changes to changes).
- No version numbers.
