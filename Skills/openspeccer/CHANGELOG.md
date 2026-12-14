# Changelog

<!-- AI agents: After completing changes to this project, add a terse TLDR style bullet describing the change under today's date heading (## YYYY-MM-DD), newest date first. Create the date heading if it does not exist. Log only changes a reader would care about - new capability, changed or broken behaviour, removals, real fixes. Skip cosmetic and housekeeping edits (wording, formatting, typos, file moves); git history covers those. One line per change, aim under 15 words - say what changed, not how it was implemented. Write more only when the change is genuinely complex and the reasoning cannot be recovered from the source or git history. No versioning is required. -->

## 2026-12-14

- Change tabs default to workflow order (proposal, design, specs, tasks), opening on the furthest stage.
- Page back arrow returns to the previous in-app page, e.g. the dashboard.

## 2026-11-16

- Symlinked `.openspec.yaml` files are no longer read, so a link can't expose outside files.
- Archived changes rescan when their `.openspec.yaml` is edited.
- Average lifecycle no longer counts negative days when created follows the archive date.
- Schema detail honours the worktree scope, so jj-only schemas open.
- Page CSP also closes plugins, `<base>`, form posts and framing.
- SKILL.md workflow splits into status-question and dashboard branches.

## 2026-11-12

- "Export all" HTML shows one page at a time, navigated from the sidebar.
- "Export all" leaves out Commands and Schemas when the OpenSpec CLI gives them no content.
- OpenSpec CLI calls run with telemetry and update check off, no stdin, and a 30s timeout (Windows).

## 2026-11-10

- Config page refreshes live when agent instruction files change.
- Instruction files symlinked to elsewhere in the repo now show on the Config page.
- Instruction symlinks to non-markdown targets (e.g. `.env`) are no longer read or exported.
- Schema usage no longer counts schema-less worktree changes against main's default schema.

## 2026-11-06

- "Export all (HTML)" can exclude archived change pages.
- Change export always covers every tab; the "This tab" and "All tabs" groups are gone.
- Static HTML exports show a change's artifacts as working tabs, without JavaScript.
- Static HTML exports are minified and smaller.

## 2026-11-04

- Config page ignores config files and instruction dirs symlinked out of the repo.
- `CLAUDE.local.md` no longer appears on the Config page or in exports.

## 2026-10-30

- Changes in a worktree resolve schemas and the default schema from that worktree.

## 2026-10-22

- Guide shows every core `/opsx:` command, with opt-in expanded commands in a collapsed section.
- Config page: context, artifact rules, operation guidance, settings OpenSpec ignores, agent instruction files.
- Schemas and Agents pages open the item directly when there is only one.
- Default schema is also read from `openspec/config.yml`.

## 2026-10-21

- Guide page: OpenSpec concepts and workflow, using live repo counts and installed agent commands.
- Change Specs tab diffs each MODIFIED requirement against the main spec, flagging names archive won't match.
- Spec Diff tab no longer drops changed lines starting with `--` or `++`.
- Guide page fills the full panel width instead of a 1000px column.
- Fixed XSS: text after a raw `<pre>`, `<code>`, `<kbd>` or `<script>` tag rendered unescaped.
- Static HTML exports carry a CSP that blocks scripts and network loads.
- Schema Markdown export no longer breaks Mermaid on newlines, backticks or dangling edges.
- 0.0.0.0 binds refuse unknown Host names; `--allow-host NAME` adds one. IP literals always pass.

## 2026-10-20

- Export menu on dashboard, schemas, schema detail, agents and commands pages.
- Schema detail Markdown export includes the dependency graph as a Mermaid flowchart.
- Change detail export offers "This tab" and "All tabs"; default Markdown is now the current tab.
- Sidebar "Export all (HTML)" saves every page as one static HTML file with in-file links.
- Static HTML exports keep click-to-copy command text instead of dropping it.
- Specs page with no main specs lists active changes proposing specs, linking to their Specs tab.
- Spec tree pane border now runs full height when the tree is short.
- Added CHANGELOG.md and CLAUDE.md to track future changes.
