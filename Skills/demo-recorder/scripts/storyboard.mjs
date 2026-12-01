#!/usr/bin/env node
// Lays narration scripts and their screens out as one click-through storyboard page, for review before recording or voicing.
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const usage = [
  "usage: storyboard.mjs <out.html> <script.md>...",
  "",
  'Each "## N. Title" section of each script becomes a beat, in the order given. A beat shows its',
  "shots with the section's spoken text as subtitles: paragraph 1 under shot 1, paragraph 2 under",
  "shot 2, and any further paragraphs under the last shot.",
  "",
  "A section's shots come from the first of:",
  "  1. an italic line in the section: _Shots: page.html, page.html?step=2, picture.png, http://localhost:3000/x_",
  "     Paths are relative to the script. Pages show in a frame at SIZE; pictures show as they are.",
  "  2. the scene's still from an earlier recording: <ROOT>/<script name>[-TAKE]/stills/NN-*.png",
  "  3. neither: a placeholder carrying the section's _On screen: ..._ note.",
  "narrate.sh skips italic lines, so a Shots line is never spoken.",
  "",
  "Prints a row per beat with its estimated length and exits 1 if a shot's file is missing.",
  "",
  "Environment:",
  "  TITLE     page title (default: the working directory's name)",
  "  WPS       words per second used for the estimate; voices run 2 to 3.5 (default 2.8)",
  "  TAIL      seconds of quiet after each spoken beat, as fit.mjs leaves (default 1.0)",
  "  SILENT    seconds given to a beat with no spoken text (default 2.5)",
  "  CAP       target length in seconds; the estimate turns red past it (default: none)",
  "  SIZE      viewport the pages are laid out for, as WIDTHxHEIGHT (default 1920x1080)",
  "  ROOT      demo-recorder output root searched for stills (default ~/Downloads/demo-recorder)",
  "  TAKE      take label of the recording whose stills to use (default: none)",
  "  TEMPLATE  page template (default: the skill's assets/storyboard.html)",
  "  PREVIEWS  directory to write a PNG of every shot into (BB-S.png), for checking layouts; needs Chromium",
].join("\n");

const [, , outArg, ...scripts] = process.argv;
if (outArg === "-h" || outArg === "--help") {
  console.log(usage);
  process.exit(0);
}
if (!outArg || !scripts.length) {
  console.error(usage);
  process.exit(2);
}

const env = process.env;
const out = resolve(outArg);
const outDir = dirname(out);
const root = env.ROOT || join(homedir(), "Downloads", "demo-recorder");
const template = env.TEMPLATE || join(dirname(fileURLToPath(import.meta.url)), "../assets/storyboard.html");
const [width, height] = (env.SIZE || "1920x1080").split("x").map(Number);
const isImage = (p) => /\.(png|jpe?g|gif|webp|svg)$/i.test(p);
const missing = [];

function sections(file) {
  const found = [];
  let cur = null;
  let para = null;
  for (const line of readFileSync(file, "utf8").split("\n")) {
    const head = line.match(/^## (\d+)\.\s*(.*)$/);
    if (head) {
      // A trailing "(0:12 - 0:25)" is a note to the writer, not part of the title.
      cur = { n: Number(head[1]), title: head[2].replace(/\s*\([\d:.\s-]+\)\s*$/, ""), onScreen: "", shots: null, paras: [] };
      found.push(cur);
      para = null;
    } else if (/^## /.test(line)) {
      cur = null;
    } else if (!cur) {
      continue;
    } else if (!line.trim()) {
      para = null;
    } else if (/^_.*_\s*$/.test(line)) {
      const note = line.trim().slice(1, -1);
      if (/^On screen:/i.test(note)) cur.onScreen = note.replace(/^On screen:\s*/i, "");
      if (/^Shots:/i.test(note)) cur.shots = note.replace(/^Shots:\s*/i, "").split(",").map((s) => s.trim()).filter(Boolean);
      para = null;
    } else if (para === null) {
      para = cur.paras.push(line.trim()) - 1;
    } else {
      cur.paras[para] += " " + line.trim();
    }
  }
  return found;
}

function shot(ref, file, n) {
  if (/^[a-z]+:\/\//i.test(ref)) return { src: ref, kind: isImage(ref.split(/[?#]/)[0]) ? "image" : "page" };
  const [, path, rest] = ref.match(/^([^?#]*)(.*)$/);
  const abs = isAbsolute(path) ? path : resolve(dirname(file), path);
  if (!existsSync(abs)) {
    missing.push(ref + "  (" + file + " section " + n + ")");
    return { kind: "none", note: "Missing: " + ref };
  }
  // Relative links keep the storyboard working when the project folder moves.
  return { src: encodeURI(relative(outDir, abs).split(sep).join("/")) + rest, kind: isImage(path) ? "image" : "page" };
}

function stills(file, n) {
  const dir = join(root, basename(file, ".md") + (env.TAKE ? "-" + env.TAKE : ""), "stills");
  if (!existsSync(dir)) return [];
  const prefix = String(n).padStart(2, "0") + "-";
  return readdirSync(dir)
    .filter((f) => f.startsWith(prefix) && f.endsWith(".png") && !f.endsWith(".sheet.png"))
    .map((f) => ({ src: pathToFileURL(join(dir, f)).href, kind: "image" }));
}

const beats = [];
for (const file of scripts) {
  if (!existsSync(file)) {
    console.error("storyboard: no such script: " + file);
    process.exit(1);
  }
  for (const s of sections(file)) {
    let shots = s.shots ? s.shots.map((ref) => shot(ref, file, s.n)) : stills(file, s.n);
    if (!shots.length) shots = [{ kind: "none", note: s.onScreen || "No shot yet" }];
    shots.forEach((sh) => (sh.text = ""));
    s.paras.forEach((p, i) => {
      const sh = shots[Math.min(i, shots.length - 1)];
      sh.text += (sh.text ? " " : "") + p;
    });
    beats.push({ file: relative(process.cwd(), resolve(file)), title: s.title || "Section " + s.n, onScreen: s.onScreen, shots });
  }
}
if (!beats.length) {
  console.error('storyboard: no "## N. Title" sections in ' + scripts.join(", "));
  process.exit(1);
}

const story = {
  title: env.TITLE || basename(process.cwd()) + " storyboard",
  wps: Number(env.WPS || 2.8),
  tail: Number(env.TAIL || 1),
  silent: Number(env.SILENT || 2.5),
  cap: env.CAP ? Number(env.CAP) : null,
  width,
  height,
  beats,
};
const page = readFileSync(template, "utf8");
const slot = /window\.STORY = null;.*/;
if (!slot.test(page)) {
  console.error("storyboard: " + template + ' has no "window.STORY = null;" line to fill');
  process.exit(1);
}
// A "<" in the data could end the script element early, so it is written as its escape.
const data = JSON.stringify(story).replace(/</g, "\\" + "u003c");
mkdirSync(outDir, { recursive: true });
writeFileSync(out, page.replace(slot, () => "window.STORY = " + data + ";"));

const words = (b) => b.shots.reduce((n, s) => n + (s.text ? s.text.split(/\s+/).length : 0), 0);
const secs = (b) => (words(b) ? words(b) / story.wps + story.tail : story.silent);
const mmss = (s) => Math.floor(Math.round(s) / 60) + ":" + String(Math.round(s) % 60).padStart(2, "0");
const rows = [["beat", "title", "shots", "words", "about"]];
beats.forEach((b, i) => rows.push([String(i + 1), b.title, String(b.shots.filter((s) => s.kind !== "none").length), String(words(b)), mmss(secs(b))]));
const widths = rows[0].map((_, c) => Math.max(...rows.map((r) => r[c].length)));
for (const r of rows) console.log(r.map((v, c) => v.padEnd(widths[c])).join("  ").trimEnd());
const total = beats.reduce((n, b) => n + secs(b), 0);
console.log("about " + mmss(total) + (story.cap ? " of " + mmss(story.cap) + (total > story.cap ? " (over)" : "") : "") + ", " + beats.reduce((n, b) => n + words(b), 0) + " words");
console.log(out);

if (env.PREVIEWS) {
  const { chromium } = await import("playwright");
  const dir = resolve(env.PREVIEWS);
  mkdirSync(dir, { recursive: true });
  for (const f of readdirSync(dir)) if (/^\d\d-\d+\.png$/.test(f)) rmSync(join(dir, f)); // a removed shot must not leave its old picture behind
  const browser = await chromium.launch();
  const tab = await browser.newPage({ viewport: { width, height } });
  let n = 0;
  for (const [b, beat] of beats.entries()) {
    for (const [s, sh] of beat.shots.entries()) {
      if (sh.kind === "none") continue;
      await tab.goto(new URL(sh.src, pathToFileURL(out)).href);
      await tab.waitForLoadState("networkidle");
      await tab.screenshot({ path: join(dir, String(b + 1).padStart(2, "0") + "-" + (s + 1) + ".png") });
      n++;
    }
  }
  await browser.close();
  console.log(n + " previews in " + dir);
}
if (missing.length) {
  console.error("storyboard: missing shots:\n  " + missing.join("\n  "));
  process.exit(1);
}
