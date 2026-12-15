---
name: html-design-examples
description: Reference gallery of polished single-file HTML artifacts demonstrating effective ways to communicate ideas through HTML. Use when the user wants to explain, showcase, demo, plan, review, or present an idea within an HTML file.
---

# HTML Design Examples

A library of self-contained `.html` files showing how a static HTML artifact can carry more signal than the same content as markdown. Use them as structural references when building an HTML deliverable for a similar task.

## Why HTML, not markdown

The bottleneck is human attention, not what the agent can produce. A 500-line markdown plan goes unread; the same content as one HTML page with diagrams, tables and inline controls gets engaged with. HTML carries tables, SVG, CSS layout, scripts and spatial composition in a single file, opens in any browser, and shares as a URL rather than an attachment. The token and latency cost is real, and worth it for any artifact that needs to be read by a human.

Prefer HTML for human-facing, ephemeral artifacts (specs, plans, reports, writeups, prototypes, throwaway editors). Stay with markdown or source for things that need durable, line-by-line review in a repo (RFCs, ADRs, runbooks) - HTML diffs are noisy.

## How to use this skill

1. Pick the example that most closely matches the user's intent (catalogue below).
2. Read that file in full before writing your own. Take its structure, density and interactions.
3. Match the shared conventions (see "Conventions").
4. Adapt to the user's real content. The examples use a fictional "Birchline" brand and fixture data - do not carry that across. Choose the look per "Visual direction".
5. If the artifact is an editor or any interactive surface, end it with a "copy as JSON" or "copy as prompt" button so the user's work flows back into the agent loop.
6. Work through "Before finishing".

## Resource catalogue

Files live in `resources/`. Open `resources/index.html` for the rendered gallery with thumbnails.

### Exploration & Planning
- `01-exploration-code-approaches.html` - side-by-side comparison of three implementation approaches with trade-offs called out inline.
- `02-exploration-visual-designs.html` - layout and palette options rendered live for visual comparison.
- `16-implementation-plan.html` - milestones on a timeline, data-flow diagram, inline mockups, risky code, risk table.

### Code Review & Understanding
- `03-code-review-pr.html` - annotated diff with margin notes, severity tags, jump links.
- `17-pr-writeup.html` - author-side PR description with motivation, before/after, file-by-file tour.
- `04-code-understanding.html` - unfamiliar package drawn as boxes and arrows with the hot path highlighted.

### Design
- `05-design-system.html` - colours, type scale, and spacing tokens rendered as copyable swatches.
- `06-component-variants.html` - every size, state, and intent of one component on a single contact sheet.

### Prototyping
- `07-prototype-animation.html` - a transition in isolation with sliders for duration and easing.
- `08-prototype-interaction.html` - four linked screens, enough fidelity to feel the interaction.

### Illustrations & Diagrams
- `10-svg-illustrations.html` - inline SVG figure sheet suitable for a blog post.
- `13-flowchart-diagram.html` - annotated flowchart with click-to-reveal step detail.
- For an animated diagram, see `21-scroll-walkthrough.html` (scroll-driven) or `22-looping-diagram.html` (always moving) under Research & Learning.

### Decks
- For a slide deck, use the `bento-slides` skill instead.
- `09-slide-deck.html` - arrow-key navigable slides as one HTML file, no build step. Use it only when the user asks for plain HTML slides.

### Research & Learning
- `14-research-feature-explainer.html` - TL;DR, collapsible request-path steps, tabbed config snippets, FAQ.
- `15-research-concept-explainer.html` - interactive demo, comparison table, hover-linked glossary.
- `21-scroll-walkthrough.html` - monospaced technical explainer, light by default with a dark toggle, built around a pinned diagram that scroll drives (camera, dimming, step rail, live read-out). Also has a looping comparison with a phase scrubber, a prose-linked strip, draw-in charts and a canvas dropcap. Use it when a system has an order to walk through. About 16k tokens, so skip step 2 and read the `<style>` block, the HTML body and the `helpers` script block, then only the `/* ---------- name` blocks you need.
- `22-looping-diagram.html` - same style and themes, always animated with no scrolling. A simulated job queue plays on a loop with no visible restart (phase rail, pause, speed, draggable timeline, live counts), plus three small loops (cycle, fan-out, hit or miss). Use it when a system runs continuously or has many things in flight.

### Reports
- `11-status-report.html` - weekly status: what shipped, what slipped, small chart.
- `12-incident-report.html` - post-mortem with minute-by-minute timeline, log excerpts, follow-up checklist.

### Custom Editing Interfaces
- `18-editor-triage-board.html` - drag tickets across Now / Next / Later / Cut, then export the ordering as markdown.
- `19-editor-feature-flags.html` - grouped toggles with dependency warnings and a copy-diff button for changed keys.
- `20-editor-prompt-tuner.html` - editable template with highlighted variable slots; three sample inputs re-render live as you type.

## Conventions across all examples

- One `.html` file, opens directly in a browser. No build, no npm, no CDN scripts, no external stylesheets.
- CSS custom properties at `:root` for the colour palette and font stacks.
- Any interactivity is vanilla JS in a single `<script>` tag.
- Restrained accent colour and generous whitespace. Use the available screen width rather than a narrow column of information.
- `21-scroll-walkthrough.html` and `22-looping-diagram.html` are the exceptions to the no-external-stylesheet rule, with one Google Fonts link each and a `ui-monospace` fallback. They are mono throughout, with light and dark themes from one set of tokens. If the user asks for their look, take it whole.
- Interactive surfaces export their state - a "copy as JSON" or "copy as prompt" button is the closing affordance.

## Visual direction

Borrow structure from the gallery, not its look. Take the look from the first of these that applies:

1. The user's request, including the gallery look if they ask for it.
2. The project's own brand and tokens. For a series of artifacts, generate or reference a single design-system HTML file (see `05-design-system.html` for the shape) and use it as the style anchor.
3. The subject or audience. Pick one concrete cue from the brief or source material and build the type, colour and accent around it.

Most examples share a cream, serif and clay look with small uppercase labels above headings. It has become a stock AI style, so a page that copies it looks generic.

## Before finishing

Open the page in a browser if one is available, then work through the checks that apply:

- The main action works, and so does recovering from a mistake (undo, reset, invalid input).
- The layout holds at phone and desktop widths, with long labels and empty states.
- Keyboard focus is visible, and motion respects `prefers-reduced-motion`. Most examples lack a reduced-motion rule, so add one.
- Every chart, number and badge answers a question the reader has. Cut the rest.
- Before/after comparisons use the same data and starting state.
- The look and visible copy avoid the tells in the `rewrite-slop` skill's `references/ui-slop.md`. Read that file for this check. A look the user or project asked for is exempt.

Tell the user which checks you ran and what is untested.

## Gotchas

- HTML diffs are noisy. If the artifact will live in a repo and be reviewed line-by-line over time, write markdown instead.
- An editor without an export button is half a tool. Always finish interactive artifacts with a way to get the result back into text.
