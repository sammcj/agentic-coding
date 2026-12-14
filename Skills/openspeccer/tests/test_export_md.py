import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

WEB = Path(__file__).resolve().parent.parent / "assets" / "web"

# Same import-map hook as test_md.py. Calls `module.fn(...args)` for the JSON job in argv.
RUN = """
import { registerHooks } from "node:module";
import { pathToFileURL } from "node:url";
const web = pathToFileURL(process.argv[1] + "/");
const vendor = { preact: "preact.mjs", "preact/hooks": "hooks.mjs", htm: "htm.mjs", marked: "marked.esm.js" };
registerHooks({
  resolve: (s, c, next) =>
    s in vendor ? { url: new URL("vendor/" + vendor[s], web).href, shortCircuit: true } : next(s, c),
});
const { module, fn, args } = JSON.parse(process.argv[2]);
const mod = await import(new URL(module, web).href);
console.log(JSON.stringify(mod[fn](...args)));
"""


def call(module: str, fn: str, *args) -> Any:
    job = json.dumps({"module": module, "fn": fn, "args": args})
    cmd = ["node", "--input-type=module", "-e", RUN, str(WEB), job]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


def cmd(path: list[str], desc: str) -> dict:
    return {"path": path, "usage": "", "aliases": [], "description": desc, "arguments": [], "options": []}


CHANGE = {
    "name": "add-login",
    "slug": "add-login",
    "lane": "in_progress",
    "status": "active",
    "updated": "2026-10-01T10:00:00Z",
    "tasks": {"done": 1, "total": 3},
}


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ExportMarkdownTest(unittest.TestCase):
    def test_dashboard_lists_stats_lanes_and_specs_in_flight(self) -> None:
        stats = dict(specs=2, requirements=5, active=1, tasks_done=1, tasks_total=3, archived=10, stale=0)
        old = {"lane": "archived", "status": "archived", "archived": "2026-01-01", "spec_topics": []}
        archived = [{**old, "name": f"old-{i}", "slug": f"old-{i}"} for i in range(10)]
        snap = {
            "repo": {"name": "demo"},
            "stats": {**stats, "avg_lifecycle_days": None},
            "changes": [{**CHANGE, "spec_topics": ["auth", "billing"]}, *archived],
            "specs": [
                {"topic": "auth", "requirement_count": 3, "in_flight": ["add-login"]},
                {"topic": "ui", "requirement_count": 2, "in_flight": []},
            ],
        }
        out = call("views/dashboard.js", "dashboardMarkdown", snap)
        self.assertIn("# demo dashboard", out)
        self.assertIn("| Active tasks | 33% (1 of 3 done) |", out)
        self.assertIn("## In progress (1)\n\n- add-login (updated 2026-10-01, tasks 1/3)", out)
        self.assertIn("## Proposed (0)\n\nNone", out)
        self.assertIn("## Recently archived (10)", out)
        self.assertIn("- old-7 (archived 2026-01-01)\n- 2 more archived", out)
        self.assertNotIn("old-8", out)
        self.assertIn("| auth | 3 | add-login |", out)
        self.assertIn("| billing (new) |  | add-login |", out)
        self.assertNotIn("| ui |", out)

    def test_agents_lists_skills_and_commands(self) -> None:
        agent = {"tools": ["Claude Code"], "root": ".claude", "commands": []}
        agents = [{**agent, "skills": ["openspec-propose"]}]
        out = call("views/agents.js", "agentsMarkdown", "demo", agents)
        self.assertIn("## Claude Code\n\n`.claude/`", out)
        self.assertIn("### Skills (1)\n\n- `openspec-propose`", out)
        self.assertNotIn("### Commands", out)

    def test_schema_list_escapes_pipes_and_notes_unresolved(self) -> None:
        schema = dict(name="spec-driven", source="package", is_default=True, artifact_count=4)
        data = {
            "schemas": [{**schema, "active_changes": 2, "description": "a | b"}],
            "unresolved": {"custom": 1},
        }
        out = call("views/schemas.js", "schemaListMarkdown", "demo", data)
        self.assertIn("| spec-driven | package | yes | 4 | 2 | a \\| b |", out)
        self.assertIn("- `custom` (1)", out)

    def test_schema_detail_draws_graph_as_mermaid(self) -> None:
        apply = {"key": "apply", "label": "Apply", "kind": "apply"}
        data = {
            "name": "spec-driven",
            "source": "package",
            "tracks": "tasks.md",
            "path": "/x/schema.yaml",
            "description": "",
            "nodes": [
                {"key": "proposal", "label": 'Pro"posal', "kind": "artifact", "requires": []},
                {**apply, "generates": "tasks.md", "requires": ["proposal"]},
            ],
            "edges": [
                {"source": "proposal", "target": "apply"},
                {"source": "apply", "target": "proposal", "derived": True},
            ],
        }
        out = call("views/schemas.js", "schemaMarkdown", data)
        graph = '```mermaid\nflowchart LR\n  n0["Pro#quot;posal"]\n  n1["Apply"]\n'
        self.assertIn(graph + "  n0 --> n1\n  n1 -. derived .-> n0\n```", out)
        self.assertIn("| Apply | apply | tasks.md | proposal |  |", out)

    def test_schema_graph_survives_awkward_labels_and_dangling_edges(self) -> None:
        data = {
            "name": "odd",
            "source": "project",
            "tracks": None,
            "path": "/x/schema.yaml",
            "description": "",
            "nodes": [{"key": "a", "label": "Two\nlines ```fence```", "kind": "artifact", "requires": []}],
            "edges": [{"source": "a", "target": "gone"}],
        }
        out = call("views/schemas.js", "schemaMarkdown", data)
        graph = out.split("```mermaid\n", 1)[1].split("\n```", 1)[0]
        self.assertEqual(graph, 'flowchart LR\n  n0["Two lines #96;#96;#96;fence#96;#96;#96;"]')
        self.assertNotIn("undefined", out)

    def test_commands_follow_filter_and_keep_matching_parents(self) -> None:
        data = {
            "version": "1.2.0",
            "global_options": [{"term": "--json", "desc": "JSON output"}],
            "commands": [cmd(["list"], "List things"), cmd(["spec"], "Spec"), cmd(["spec", "show"], "Show")],
        }
        full = call("views/commands.js", "commandsMarkdown", data)
        self.assertIn("## Global options\n\n- `--json` JSON output", full)
        self.assertIn("### `openspec spec show`", full)
        filtered = call("views/commands.js", "commandsMarkdown", data, "show")
        self.assertIn("## `openspec spec`", filtered)
        self.assertIn("### `openspec spec show`", filtered)
        self.assertNotIn("openspec list", filtered)
        self.assertNotIn("Global options", filtered)

    def test_minify_html_drops_whitespace_between_blocks_only(self) -> None:
        src = "<ul>\n<li>a</li>\n  <li><b>x</b> <i>y</i></li>\n</ul>\n<p>one\ntwo</p>\n"
        out = call("export.js", "minifyHtml", src)
        self.assertEqual(out, "<ul><li>a</li><li><b>x</b> <i>y</i></li></ul><p>one\ntwo</p>\n")

    def test_minify_html_leaves_preformatted_and_diagram_markup_alone(self) -> None:
        pre = "<pre><code>a\n\n<div>  </div>\n  b</code></pre>"
        svg = "<svg><foreignObject><div> <p>x</p> </div></foreignObject></svg>"
        out = call("export.js", "minifyHtml", f"<div>\n{pre}\n{svg}\n</div>")
        self.assertEqual(out, f"<div>{pre}\n{svg}</div>")

    def test_minify_css_drops_comments_and_layout_whitespace(self) -> None:
        src = '/* note */\n.a b,\n.c {\n  content: "x y";\n  margin: 0 1px;\n}\n@media (width < 9px) {\n  .d { top: 0; }\n}\n'  # noqa: E501
        out = call("export.js", "minifyCss", src)
        want = '.a b,.c{content: "x y";margin: 0 1px;}@media (width < 9px){.d{top: 0;}}'
        self.assertEqual(out, want)

    def test_without_archived_keeps_other_changes_and_snapshot_fields(self) -> None:
        old = {**CHANGE, "slug": "old", "status": "archived"}
        snap = {"repo": {"name": "demo"}, "changes": [CHANGE, old]}
        out = call("site-export.js", "withoutArchived", snap)
        self.assertEqual([c["slug"] for c in out["changes"]], ["add-login"])
        self.assertEqual(out["repo"], {"name": "demo"})

    def test_site_css_shows_one_page_and_marks_its_nav_entry(self) -> None:
        out = call("site-export.js", "siteCss", [{"id": ""}, {"id": "specs"}])
        self.assertIn(".site-page { display: none; }", out)
        self.assertIn(".main:not(:has(.site-page:target)) > .site-page:first-child { display: block; }", out)
        specs = '[data-nav="specs"]'
        self.assertIn(f".static-site:has(.site-page{specs}:target) .nav-item{specs}", out)
        # With no fragment the dashboard is the page on screen.
        self.assertIn('.static-site:not(:has(.site-page:target)) .nav-item[data-nav=""]', out)

    def test_nav_drops_entries_whose_section_was_left_out(self) -> None:
        nav = [{"id": ""}, {"id": "schemas"}, {"id": "commands"}, {"id": "guide"}]
        out = call("site-export.js", "navWithPages", nav, ["#/", "#/schemas/loop", "#/guide"])
        self.assertEqual([n["id"] for n in out], ["", "schemas", "guide"])

    def test_change_markdown_includes_only_given_tabs(self) -> None:
        arts = [
            {"kind": "markdown", "path": "proposal.md", "content": "# Proposal\n"},
            {"kind": "data", "path": "meta.yaml", "content": "a: 1\n"},
        ]
        one = call("views/changes.js", "changeMarkdown", CHANGE, "sub", arts[:1])
        self.assertIn("**`proposal.md`**", one)
        self.assertNotIn("meta.yaml", one)
        both = call("views/changes.js", "changeMarkdown", CHANGE, "sub", arts)
        self.assertIn("**`meta.yaml`**\n\n```yaml\na: 1\n```", both)

    def test_workflow_sort_orders_stages_then_schema_then_path(self) -> None:
        def art(id: str, kind: str = "markdown", schema: str | None = None) -> dict:
            return {"id": id, "kind": kind, "path": id, "title": id, "schema_artifact": schema}

        arts = [
            art("notes"),
            art("tasks", "tasks"),
            art("research", schema="research"),
            art("specs", "specs"),
            art("design"),
            art("proposal"),
        ]
        order = ["research", "proposal"]
        got = call("views/changes.js", "sortArtifacts", arts, "workflow", order)
        want = ["proposal", "design", "specs", "tasks", "research", "notes"]
        self.assertEqual([a["id"] for a in got], want)

    def test_default_tab_is_furthest_stage(self) -> None:
        def ids(*arts: tuple[str, str]) -> list[dict]:
            return [{"id": i, "kind": k, "path": i} for i, k in arts]

        p, d, s, t = ("proposal", "markdown"), ("design", "markdown"), ("specs", "specs"), ("plan", "tasks")

        def pick(arts: list[dict]) -> str | None:
            return (call("views/changes.js", "furthestStage", arts) or {}).get("id")

        self.assertEqual(pick(ids(p, d, s, t)), "plan")
        self.assertEqual(pick(ids(p, d, s)), "specs")
        self.assertEqual(pick(ids(p, d)), "design")
        self.assertEqual(pick(ids(p)), "proposal")
        # An untracked tasks.md is a plain document, so it doesn't win over specs.
        self.assertEqual(pick(ids(p, s, ("tasks", "markdown"))), "specs")
        self.assertIsNone(pick(ids(("notes", "markdown"))))


if __name__ == "__main__":
    unittest.main()
