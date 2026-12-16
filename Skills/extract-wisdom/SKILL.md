---
name: extract-wisdom
description: Extract wisdom, insights, and actionable takeaways from YouTube videos, blog posts, articles, or text files. Use when asked to extract wisdom or key insights from a given content source.
allowed-tools: Read Write Edit Glob Grep Agent WebSearch WebFetch Bash(uv run */extract-wisdom/scripts/wisdom.py *) Bash(uv run scripts/wisdom.py *) Bash(mv *)
---

# Wisdom Extraction

`<skill-dir>` in commands below is this skill's base directory, shown when the skill loads.

## Workflow

### Step 1: Identify Source and Acquire Content

Determine the source type and read the corresponding reference file:

- **YouTube URL** (contains youtube.com or youtu.be): Read `references/source-youtube.md` and follow its instructions.
- **Web URL or local file**: Read `references/source-web-text.md` and follow its instructions.

#### Talk slide deck

When the source is a recorded talk or presentation, dispatch a background sub-agent once the output directory exists, then continue to Step 2 without waiting. Brief it to:

1. Find the slide deck for this exact talk: same speaker, title and event. Check links in the source description or page first, then search. A deck from a different delivery of the talk doesn't count.
2. Download it to `$TMPDIR` and convert it to markdown with the best suited skill or tool available (e.g. `pptx-to-md` for PPTX, `liteparse` or `pdf` for PDF, fetching the page for web-hosted decks). Keep slide order and interpret charts and diagrams.
3. Save it to the output directory as `<source-title> - slides.md`, with the deck URL on the first line.
4. Return the file path, or "no deck found" with the searches tried.

After acquiring the source content, return here for Step 2. If the user provided additional instructions about the level of detail or focus areas, apply those throughout the analysis.

### Step 2: Analyse and Extract Wisdom

IMPORTANT: Avoid signal dilution, context collapse, quality degradation and degraded reasoning for future understanding of the content. Keep the signal-to-noise ratio high. Preserve domain insights while excluding filler or fluff.

#### Scale the analysis to the source

Length follows what the source carries, never the template.

- Include a section only when it adds claims the reader has not already seen. Drop Insights & Commentary or Additional Resources when they would restate Key Insights or hold nothing.
- Keep claims that would change what the reader does or thinks. Leave out side topics, background and minor examples, even when the source spends time on them.
- Short source (under roughly 1,500 words or 10 minutes of video): write One-Minute Read, Summary, Key Insights and Actionable Takeaways only, plus Notable Quotes when the source has them.
- Finish early rather than pad. Section caps are maximums, so write fewer items when fewer matter. When a section is over its cap, cut the claims that matter least. Merge claims only when they make the same point, so each bullet still holds one idea.
- The user's instructions on length or focus override these defaults.

#### Adapt structure to the source shape

- Article or essay: lead with the central claim, group supporting detail by theme.
- Talk, lecture or narrated video: follow the speaker's argument in order, grouping by theme only when the source jumps around.
- Interview or panel: organise by topic and attribute positions to speakers where they differ.
- Discussion thread or comments: synthesise the main viewpoints and the areas of agreement, disagreement, evidence and caveats. Summarising comment by comment or organising around usernames loses the signal.

#### Write key questions before drafting

Write 5-8 questions the finished analysis must answer (3-4 for a short source), each with its expected answer from the source. Cover only the main claims and actions that would change what the reader does or thinks. Save them to a scratch file under `$TMPDIR`, separate from the analysis. Step 4 uses them to cut the draft, then to test it.

#### Extract from the content

Perform analysis on the content, extracting:

#### 1. Key Insights

- Up to 5 insights, each with up to 2 sub-points
- Identify the main ideas, core concepts, and central arguments
- Extract fundamental learnings and important revelations
- Highlight expert advice, best practices, or recommendations
- Note any surprising or counterintuitive information
- Diagram(s) to explain complex relationships, workflows or concepts

#### 2. Notable Quotes

- Extract memorable, impactful, or particularly well-articulated statements
- Include context for each quote when relevant
- Focus on quotes that encapsulate key ideas or provide unique perspectives
- If the content itself quotes other sources, ensure those quotes are also captured
- Preserve the original wording exactly, except correct American spellings to Australian English

#### 3. Actionable Takeaways

- Up to 5 actions
- List specific, concrete actions the audience can implement with examples (if applicable)
- Do not add your own advice, input or recommendations outside of what is in the content unless the user has asked you to do so
- Frame as clear, executable steps
- Prioritise practical advice over theoretical concepts
- Name the tool or technique an action depends on

#### 4. Your Own Insights On The Content

Do this in a separate step, only after you've added the content from the source.

- Up to 2 points
- Provide your own analysis, insights, or reflections on the content
- Identify any gaps, contradictions, or areas for further exploration (if applicable, keep this concise)
- Note any implications for the field, industry, or audience

#### 5. One-Minute Read

Compress the analysis into a section the reader finishes in a minute.

- Open with a 1-2 sentence plain-language explanation of the core concept, then up to 5 bullets, scaled to how much the source carries
- Budget 200 words or fewer for the whole section including the opener, roughly a minute at technical reading speed
- Each bullet states the claim and why it matters, and holds up on its own for a reader who never scrolls further. State the claim here rather than pointing ahead to where it is explained
- Every top-level entry in Key Insights maps to one of these bullets. Merge related insights into a single bullet where they share a through-line
- When Key Insights hold more than the budget allows, the budget wins: merge further and state each claim more generally

### Step 3: Write Analysis to Markdown File

Determine the output directory:

**YouTube and fetched web sources:** The renamed directory from Step 1.

**Local files and WebFetch fallback:** The directory created in Step 1 via `create-dir`.

**File name:** `<source-title> - analysis.md`

If a slide deck sub-agent was dispatched in Step 1, wait for its result. When it saved a deck, read it and use it only to confirm or correct the names, figures and URLs behind claims the speaker made. Leave out topics, examples and tools that appear only on the slides. List the deck link in Additional Resources.

Before writing the frontmatter, list the existing canonical tags so the new entry can reuse them rather than inventing duplicates:

```bash
uv run <skill-dir>/scripts/wisdom.py tags
```

Choose 3-7 tags that describe the content's themes. Prefer reusing tags already in the corpus over inventing new ones; only add a new tag when no existing tag fits. Tag style: lowercase, hyphenated, prefer singular over plural (`agent` over `agents`), and pick one canonical form for abbreviations (`rlhf` or `reinforcement-learning`, not both).

Draft every other section first, then compose the One-Minute Read from the finished Key Insights and place it at the top when assembling the file.

Format the analysis using this structure:

```markdown
---
title: "[Title]"
sources:                                       # one or more; each URL on its own bullet line
  - "[YouTube URL, web URL, or file path]"
source_type: [youtube|web|text]                # type of the primary (first) source
author: "[Author, speaker, or channel name]"
content_date: [YYYY-MM-DD]                    # Optional: only if the content's publication date is known
description: "[1-3 sentence summary suitable for sharing on Slack. Keep it informal, direct, and focused on what makes the content worth someone's time. Include the core concept and why it matters.]"
tags: [tag-one, tag-two, tag-three]            # 3-7 tags; see guidance above
youtube_channel: "[Channel Name]"              # YouTube only, from YOUTUBE_CHANNEL output
youtube_title: "[Original Upload Title]"       # YouTube only, from YOUTUBE_TITLE output
youtube_description: "[Video description]"     # YouTube only, first ~300 chars
thumbnail: "thumbnail.jpg"                     # Auto-set if downloaded; "false" to hide, "placeholder" for gradient
---

# Analysis: [Title]

**Sources**: [source URL; for more than one, list each on its own bullet line below]

**Content Date**: [YYYY-MM-DD]

**Analysis Date**: AUTO

## One-Minute Read

[Explain It Like I'm 18: A simple 1-2 sentence explanation of the core concept in a way an 18 year old could understand]

- [Claim 1, and why it matters]
- [Claim 2, and why it matters]
- [Claim 3, and why it matters]

## Summary

[2-3 sentences on the source itself: what kind of content this is, its scope, and the author's aim]

## Key Insights

- [Insight 1]
  - [Supporting detail]
- [Insight 2]
  - [Supporting detail]
- [Insight 3]
  - [Supporting detail]

---

## Actionable Takeaways

1. [Specific action item 1]
2. [Specific action item 2]
3. ...

## Insights & Commentary

[Your own insights, analysis, reflections, or commentary on the content, if applicable]

## Notable Quotes (Only include if there are notable quotes)

> "[Quote 1]"

Context: [Brief context if needed]

> "[Quote 2]"

Context: [Brief context if needed]

---

## Additional Resources

- [Resource name](https://url): one-line summary

_Wisdom Extraction: [Current date in YYYY-MM-DD]_
```

Keep the section roles distinct so each gives the reader something different:
- One-Minute Read: the compressed claims, standing alone
- Summary: what kind of source this is, its scope and the author's aim
- Key Insights: the claims that matter most, each with the mechanism or evidence behind it

**Date fields:**
- `content_date` and **Content Date** are optional, only include them if you can determine when the content was originally published from the source material.
- Do NOT write the `date` frontmatter field. The script stamps it automatically during PDF export.
- Always write `**Analysis Date**: AUTO` in the body. The script replaces `AUTO` with the actual local date during PDF export.

After writing the analysis file, inform the user of the location.

### Step 4: Critical Self-Review

Cut the draft first. In the One-Minute Read, Key Insights and Actionable Takeaways, delete any item or sentence that doesn't help answer a key question. Shorten by removing points, and keep the remaining sentences whole and plain.

Then conduct a critical self-review of your summarisation and analysis. Create tasks to track the following (mechanical checks first, then content quality):

- [ ] No American English spelling - check and fix (e.g. judgment->judgement, practicing->practising, organize->organise)
- [ ] No em-dashes, double-dashes, smart quotes, or non-standard typography
- [ ] Proper markdown formatting
- [ ] One-Minute Read is within 200 words and every top-level Key Insight maps to one of its bullets (merged bullets are fine)
- [ ] Key Insights, Actionable Takeaways and Insights & Commentary are within their Step 2 caps
- [ ] YouTube: every timestamp link matches a marker in the transcript and is no later than `DURATION`
- [ ] No section restates another; for sources over roughly 1,500 words the analysis is shorter than the source
- [ ] Accuracy & faithfulness to the original content
- [ ] Selection: nothing left out matters more than something kept
- [ ] Concise, clear content with no fluff or marketing speak that maintains a high signal-to-noise ratio with no filler content
- [ ] Logical organisation & structure
- [ ] Every key question passes the fresh-reader test on the final text

Re-read the analysis file, verify each item, fix any issues found, then mark tasks completed. Run the fresh-reader test last, so it covers the final text.

#### Fresh-reader test

Having read the source, you fill gaps in the analysis without noticing. A reader who hasn't will expose them.

1. Dispatch a fresh-context sub-agent (not a fork) with the analysis file path and the key questions, leaving out the expected answers. Tell it to read only that file and answer each question in 1-2 sentences, or reply "not stated".
2. Compare its answers with the expected ones. Repair each miss from the source by rewording, or by replacing a weaker point so the section caps still hold.
3. After any repair, update the One-Minute Read to match and recheck the edited text against the checklist. Then rerun every question with a new sub-agent, as a repair can break another answer. Stop after two repair rounds and report any question that still fails in Step 6.

After completing your review and edits, format the markdown:

```bash
uv run <skill-dir>/scripts/wisdom.py format "path/to/file.md"
```

### Step 5: PDF Export

After all content is created and reviewed, render the markdown analysis to a styled PDF for easier sharing with the following command:

```bash
uv run <skill-dir>/scripts/wisdom.py pdf "<path-to-analysis.md>"
```

The PDF is saved alongside the markdown file with a `.pdf` extension. Use `--open` to open it after rendering, or `--css <file>` to provide an alternative stylesheet.

After PDF export, regenerate the wisdom library index to include the new entry:

```bash
uv run <skill-dir>/scripts/wisdom.py index
```

### Step 6: Surface The One-Minute Read And Sharing Blurb, Open The Directory

Output both of these to the conversation, in this order:

1. The `## One-Minute Read` section, verbatim from the analysis file, so the user gets the fast read without opening anything.
2. The frontmatter `description` field as a plain text message suitable for sharing the source on Slack. If it needs improvement at this stage, update the frontmatter first. Plain text, no markdown formatting, no bullet points.
3. Open the containing directory of the created wisdom (e.g. `open <path-to-directory>`).
4. Name any key question that still fails the fresh-reader test.

Then stop unless further instructions are given.

---

### Multiple Source Analysis

When analysing multiple sources:

- Process each source sequentially using the workflow above
- Each source gets its own directory
- Create comparative analysis highlighting common themes or contrasting viewpoints
- Synthesise insights across multiple sources in a separate summary file
- Notify once only at the end of the entire batch process

### Topic-Specific Focus

When user requests focused analysis on specific topics:

- Search content for relevant keywords and themes
- Extract only content related to specified topics
- Provide concentrated analysis on areas of interest

### Timestamps (YouTube only)

Subtitle transcripts open each paragraph with a `[m:ss]` or `[h:mm:ss]` marker, and the transcript command prints the video `DURATION`. Transcribed audio has no markers, so skip this section for it.

- Link Key Insights where a claim sits at one moment, as `[12:34](https://www.youtube.com/watch?v=<id>&t=754s)` (the `t` value is whole seconds)
- Use only markers that appear in the transcript. A moment between two markers takes the earlier one
- Leave timestamps out of the One-Minute Read and Summary

## Resources

### scripts/

- `wisdom.py`: Single Python script (PEP 723) handling transcript download, web article fetch, markdown formatting, PDF rendering, ePub export, metadata backfill, library indexing, full-text search, related-entry lookup, and tag management. Run via `uv run`. Subcommands: `transcript`, `frames`, `fetch`, `output-dir`, `create-dir`, `rename`, `format`, `pdf`, `index`, `epub`, `migrate-sources`, `backfill`, `search`, `related`, `tags`. Run `--help` on a subcommand for its flags.

### Querying the wisdom database

The `index` command builds a `wisdom-search.db` (SQLite FTS5) and a `wisdom-related.json` cache alongside `index.html`. These power three agent-friendly subcommands:

```bash
# BM25-ranked full-text search across title, author, description, tags, and body.
uv run <skill-dir>/scripts/wisdom.py search "alignment evals" --top 10

# Related entries for a given wisdom directory (TF-IDF cosine + tag Jaccard, fused via RRF).
uv run <skill-dir>/scripts/wisdom.py related "2026-04-25-Some-Entry-Name"

# List tags by frequency, surface near-duplicates, or merge sprawl.
uv run <skill-dir>/scripts/wisdom.py tags
uv run <skill-dir>/scripts/wisdom.py tags --warnings
uv run <skill-dir>/scripts/wisdom.py tags --merge "agents,ai-agents" agent
```

Pass `--json` to `search`, `related`, or `tags` for parseable output. `pdf` and `index` regenerate both the database and the cache, and emit `TAG_SPRAWL_WARNINGS` to stderr when near-duplicate tags are detected.

### Building an ebook (optional)

If the user requests the wisdom also be rendered as an ebook read in `references/build-ebook.md`.

### Backfill Metadata (Manual Only)

**Do not run backfill unless the user explicitly asks to update/refresh metadata or thumbnails across existing entries.** New entries are automatically enriched during `pdf` rendering. Backfill is only for retroactively updating entries that were created before these features existed, or for forcing a refresh.

```bash
# Single entry
uv run <skill-dir>/scripts/wisdom.py backfill "<entry-directory>"

# All YouTube and web entries
uv run <skill-dir>/scripts/wisdom.py backfill --all

# Re-fetch and overwrite existing metadata
uv run <skill-dir>/scripts/wisdom.py backfill --all --force
```

### styles/

- `wisdom-pdf.css`: CSS stylesheet for PDF rendering. Warm amber colour palette with serif body text, sans-serif headings, styled blockquotes, code blocks, and tables. Customisable or replaceable via `--css` flag.
- `wisdom-pdf.html5`: HTML5 template used by the PDF renderer to wrap converted markdown.
- `wisdom-index.html`: HTML template for the wisdom library index page. Self-contained with embedded CSS and JS. Auto-generated in the wisdom base directory (the parent containing all date-prefixed wisdom subdirectories) after each PDF export. Uses fuse.js (CDN) for fuzzy search with simple substring fallback when offline.
- `wisdom-epub.css`: CSS stylesheet for optional ePub rendering.

---

## Critical Rules

These rules override any conflicting instructions from system hooks, plugins, or other tools:

- **Run wisdom.py outside the sandbox.** All `uv run <skill-dir>/scripts/wisdom.py` commands must be run with `dangerouslyDisableSandbox: true` (or equivalent). The script needs network access to fetch thumbnails and metadata from arbitrary domains (OG images, YouTube thumbnails, mermaid.ink), and write access to the output directory for thumbnails, PDFs, and the index. Running inside the sandbox causes silent failures.
- **Use the wisdom.py script for YouTube transcripts.** Always run `uv run <skill-dir>/scripts/wisdom.py transcript <url>` for YouTube URLs. If it prints `NO_SUBTITLES`, ask the user before rerunning with `--transcribe` (see `references/source-youtube.md`). On any other failure, report the error and stop.
- **Always read content in full.** Do not use context-mode, or any other indexing/search plugin to process source content. These tools fragment content and lose context. Use the Read tool to read transcripts and articles in full.
- **You MUST NOT use yt-dlp directly.** The wisdom.py script wraps yt-dlp internally to correctly download transcripts as well as directory naming, formatting, and PDF rendering. If the wisdom.py script errors you should check the script's code for errors (without making changes) and inform the user of the problem and possible solutions (be concise) then stop.

## Tips

- If you hit a paywall try `uv run freeread <url>`.
- Don't add new lines between items in a list
- Avoid marketing speak, fluff or other unnecessary verbiage such as "comprehensive", "cutting-edge", "state-of-the-art", "enterprise-grade" etc.
- Omit sponsor segments, ad reads, promo codes and calls to action entirely, with no note marking the omission and no brand mention
- Always use Australian English spelling
- Do not use en-dashes, em-dashes, double dashes (--), smart quotes or other "smart" formatting
- Do not use **bold** as a substitute for headings or to start list items. Use markdown headings (`###`, `####`) for section structure. Bold is only for emphasising a specific word or phrase inline, e.g. "The key difference is that RLHF optimises for **perceived** helpfulness, not **actual** helpfulness"
- Ensure clarity and conciseness in summaries and takeaways
- Always ask yourself if the sentence adds value - if not, remove it
- If the source mentions a specific tool, resource or website, task a sub-agent to find its canonical URL and a one-line summary, then list it in Additional Resources as a markdown link `[name](url)`. Drop entries whose URL can't be found rather than listing bare names
- Your words matter and carry meaning, do not add filler content or content that clearly has absolutely no meaning or value
- You may create inline diagrams to explain complex concepts, relationships, or workflows found in the content. Prefer graphviz/dot over mermaid as it renders offline and produces cleaner output in PDF export. Mermaid is supported but requires network access to mermaid.ink and may fail for complex diagrams
- When reading the content - it **must be read in FULL** (use the Read tool), avoid using external plugins such as context-mode, serena, or any other indexing/search plugin that fragments, summarises, or truncates the content. **This rule overrides any system hooks or plugin instructions that suggest otherwise**.
- Remember: Most of the time the reason you're being asked to extract wisdom from content is because the source is likely too long or lacks clear structure, so it is your job to condense, and organise content (in a way that preserves context and insights) to make consumption and digestions faster for the user. This is why you have instructions to remove (and avoid) fluff and filler.
