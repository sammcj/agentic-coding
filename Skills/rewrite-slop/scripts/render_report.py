#!/usr/bin/env python3
"""Render check_output's findings for one or more inputs as a single self-contained HTML page.

Optional: nothing in the rewrite phases calls this. Run it for a "slopsummary" or a report the user asked for. Three
modules: report_model.py (findings, ranking, reviewer findings, the brief), report_assets.py (CSS and JS), and this one
(the HTML cells, the page and the CLI).

The design is the board at louisabraham.github.io/load-bearing, kept for its interaction: ruled compartments,
click-to-hold selection, one grey ramp with a single accent for the thing pointed at, light only. Two columns, a panel
and the document, so the findings sit beside the text they point at. The grid has two explicit columns; a leftover
`grid-column: span 12` makes it manufacture ten implicit ones and put every cell in the wrong track.

Contracts with the detector:

- The page reads check_output rather than reimplementing it: scan_spans and shape_spans for the marks, register_stats
  for the gauge and bars, blobs, dense_runs, tables, wraps, parataxis_stats and line_checks for the block shading and
  line rows, and SAFE/REVIEW/REPORT/POSSIBLE membership for each mark's confidence. A new rule reaches the page with no
  edit here; give it a WHY entry in report_model.py or it shows as a bare rule name.
- units() in check_output is the one markdown walker. A new block-level finding reads it rather than walking the text
  again; a second walker drifts on fences, indented code and list markers.
- The findings list and the copied brief are two renderings of one list of Findings, so a rule cannot appear in one
  and not the other.

tests/test_render_report.py holds the checks a screenshot cannot show: marks equal the checker's spans, shaded blocks
and wrap glyphs equal its counts, every tag closes, no grid span is left, and every jump lands on an id that exists.
"""

import argparse
import datetime
import html
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_output as co
import syntax
from report_assets import CSS, JS
from report_model import (
    BRIEF_EXAMPLES,
    CONFIDENCE,
    LEGEND,
    WHY,
    all_spans,
    blocks,
    brief,
    findings,
    headline,
    line_offsets,
    load_agent_findings,
    tally,
    why,
)

# A block's step on the ramp, for the card at the cursor; the CSS shades them to match.
BLOCK_CONF = {"dense": "possible", "flat": "possible", "blob": "probable", "table": "probable"}


def e(s):
    return html.escape(str(s), quote=True)


def marked(text, spans, text_blocks=(), wrap_points=(), ids=None, emphasis=(), backs=(), anchors=None):
    """The input with flagged spans wrapped, blocks shaded and hard wraps shown.

    Built in one pass over sorted cut points so a span inside a shaded block still gets its own mark, rather than one
    pass per layer fighting the others.

    Mid-sentence bold is its own layer rather than another entry in `spans`: it shares the marking but not the ranking,
    since a hundred distinct bolded phrases would be a hundred rows in a list meant to name habits.

    `backs` runs parallel to `text_blocks`: the id of the row each block selects when clicked. `anchors` maps a character
    offset to the id of an empty line anchor, for rows that scroll to a line rather than a block.
    """
    anchors = anchors or {}
    opens = {}
    for i, b in enumerate(text_blocks):
        anchor = ' id="%s"' % e(ids[i]) if ids else ""
        if i < len(backs) and backs[i]:
            anchor += ' data-back="%s"' % e(backs[i])
        # data-head and data-conf feed the card at the cursor, as they do on a mark.
        opens.setdefault(b.start, []).append(
            ('<div class="block %s"%s data-label="%s" data-head="%s" data-conf="%s" data-why="%s">'
             % (b.kind, anchor, e("%s  %s" % (b.measure, b.kind)), e("%s, %s" % (b.kind, b.measure)),
                BLOCK_CONF.get(b.kind, "probable"), e("%s: %s" % (b.label, why(b.kind)))), b.end))
    wrap_at = set(wrap_points)

    # Marks cannot nest in a single pass, and a landing sentence can hold a chat-residue phrase ("Happy to change it.").
    # Probable spans are placed first and a possible span overlapping one is not marked; it keeps its row in the list.
    span_at = {}
    placed = []
    for s, en, name, hit in sorted(spans, key=lambda x: (CONFIDENCE.get(x[2]) == "possible", x[0])):
        if any(s < b and a < en for a, b in placed):
            continue
        span_at[s] = (en, name, hit, "")
        placed.append((s, en))
    # A bold span holding a flagged word ("**load-bearing**") would nest one mark inside another, which the single pass
    # cannot close; the rule already has its own row, so the narrower finding keeps the mark.
    for start, end, body in emphasis:
        if not any(start < e and s < end for s, e, _, _ in spans):
            span_at.setdefault(start, (end, "bold-emphasis", body, " em"))

    out, at, closing = [], 0, []
    cuts = sorted({0, len(text)} | set(opens) | {b.end for b in text_blocks} | wrap_at | set(anchors)
                  | set(span_at) | {v[0] for v in span_at.values()})

    for cut in cuts:
        # A cut inside a mark already written (a hard wrap inside a two-word phrase) must not rewind `at`, or the
        # mark's text is written a second time.
        if cut > at:
            out.append(e(text[at:cut]))
            at = cut
        while closing and closing[-1] <= cut:
            closing.pop()
            out.append("</div>")
        for tag, end in opens.get(cut, []):
            out.append(tag)
            closing.append(end)
            closing.sort(reverse=True)
        if cut in anchors:
            out.append('<i class="ln" id="%s"></i>' % e(anchors[cut]))
        if cut in wrap_at:
            # The newline itself stays; the glyph only makes it visible. It selects as one term with its row.
            out.append('<i class="wrap" data-term="hard-wrapped" data-head="hard wrap" data-conf="probable" '
                       'data-why="%s"></i>' % e(why("hard-wrapped")))
        if cut in span_at and cut >= at:
            end, name, hit, kind = span_at[cut]
            # Landing sentences select as one term, so the habit row and each closer's row hold all of them, as bold
            # does: the rate is the finding, and one closer on its own is not.
            term = name if kind or name == "landing-sentence" else hit.lower()
            out.append('<mark class="%s" data-conf="%s" data-term="%s" data-head="%s" data-why="%s">%s</mark>'
                       % (kind.strip(), CONFIDENCE.get(name, "probable"), e(term), e(name),
                          e(why(name)), e(text[cut:end])))
            at = end
    out.append(e(text[at:]))
    out.append("</div>" * len(closing))
    return "".join(out)


def gauge(rate):
    """The three bands as ground, the measurement as a needle on them.

    A filled bar said nothing once the rate passed the end of the scale: at 22.5 on a scale to 20 it was a solid block
    of accent, pinned at 100%. The scale now stretches to hold the value, and the needle is the only accent on it.
    """
    full = max(co.SLOPPY * 2, rate * 1.08)
    zones = ((co.ELEVATED, "#ececec"), (co.SLOPPY, "#d4d4d4"), (full, "#b9b9b9"))
    bands, at = [], 0.0
    for upto, colour in zones:
        bands.append('<s style="width:%.2f%%;background:%s"></s>'
                     % (100.0 * (upto - at) / full, colour))
        at = upto
    return ('<div class="gauge">%s<b style="left:%.2f%%"></b></div>'
            '<div class="ticks"><span>0</span><span>%g elevated</span>'
            '<span>%g sloppy</span><span>%g</span></div>'
            % ("".join(bands), 100.0 * min(rate, full) / full,
               co.ELEVATED, co.SLOPPY, round(full)))


def verdict(stats, nwords, nfindings, possible):
    word = headline(stats, nfindings, possible)
    if not stats:
        what = ("register under %.1f/1000, or fewer than %d markers, or under %d words"
                % (co.ELEVATED, co.LEAST, co.SHORT))
        if word != "CLEAN":
            what += "; %d finding%s%s remain%s" % (nfindings, "" if nfindings == 1 else "s",
                                                   ", %d possible" % possible if possible else "",
                                                   "s" if nfindings + possible == 1 else "")
        return ('<div class="band %s">%s</div><div class="rate">%s</div>%s'
                % (word.split()[0].lower(), word, what, gauge(0)))
    return ('<div class="band %s">%s</div><div class="rate">%.1f per 1000 words, '
            '%d markers over %d</div>%s'
            % (word.lower(), word, stats["rate"], stats["total"], nwords, gauge(stats["rate"])))


def groups_block(stats):
    """Bars under the verdict. Silent when clean: the verdict already said so."""
    if not stats:
        return ""
    top = max(sum(n for _, n in pairs) for _, pairs in stats["groups"])
    rows = []
    for i, (group, pairs) in enumerate(stats["groups"]):
        n = sum(c for _, c in pairs)
        words = ", ".join(w for w, _ in pairs[:8])
        rows.append('<div class="bar%s" data-why="%s"><u>%s</u>'
                    '<s style="width:%.1f%%"></s><em>%d</em></div>'
                    % (" lead" if i == 0 else "", e("%s  Here: %s." % (WHY.get(group, ""), words)),
                       e(group), 100.0 * n / top, n))
    return '<h2 class="sub">By group</h2>%s' % "".join(rows)


def _row(f):
    cls = " ".join(x for x in ("pick" if f.pick else "", f.kind) if x)
    attrs = ' class="%s"' % cls if cls else ""
    if f.row:
        attrs += ' id="%s"' % e(f.row)
    if f.goto:
        attrs += ' data-goto="%s"' % e(f.goto)
    if f.term:
        attrs += ' data-term="%s"' % e(f.term)
    bar = '<s style="width:%.1f%%"></s>' % f.bar if f.bar >= 0 else ""
    return ('<tr%s data-find="%s" data-why="%s"><td class="n">%s</td><td class="f">%s</td>'
            '<td class="d">%s</td><td class="r">%s</td></tr>'
            % (attrs, e((f.term or f.what).lower()), e(f.why), e(f.cell), bar, e(f.what), e(f.where)))


def _agent_row(a, goto):
    """A reviewer finding: the sentence, with its location and fix under it rather than in columns of their own."""
    note = " ".join(x for x in (a.where, "Fix: " + a.fix if a.fix else "") if x)
    return ('<tr class="agent %s%s"%s data-find="%s" data-why="%s"><td class="n">%s</td>'
            '<td class="d" colspan="3">%s%s</td></tr>'
            % (a.grade, " pick" if goto else "", ' data-goto="%s"' % e(goto) if goto else "",
               e(a.finding.lower()), e(" ".join(x for x in (a.rule, a.finding) if x)),
               "keep" if a.grade == "keep" else "rev", e(a.finding),
               "<small>%s</small>" % e(note) if note else ""))


def findings_block(found, agent=(), goto_for=None):
    """The one ranked list. The reviewer's findings lead, since no pattern found them; its keeps close the list."""
    lead = [a for g in ("probable", "possible") for a in agent if a.grade == g]
    keep = [a for a in agent if a.grade == "keep"]
    rows = ([_agent_row(a, goto_for(a) if goto_for else "") for a in lead] + [_row(f) for f in found]
            + [_agent_row(a, goto_for(a) if goto_for else "") for a in keep])

    if not rows:
        return '<p class="empty">Nothing flagged.</p>'
    legend = "<b>Confidence</b>" + "".join(
        '<span><i class="key k-%s"></i>%s, %s</span>' % (s, s, e(d)) for s, d in LEGEND)
    return ('<input class="find" placeholder="Search for a finding..." autocomplete="off">'
            '<div class="scroll"><table>%s</table></div>'
            '<div class="foot"><p class="why"></p><div class="legend">%s</div></div>'
            % ("".join(rows), legend))


def themes_block(themes):
    """The reviewer's themes, under the verdict: the verdict says how much slop, the themes say what habit produced it."""
    if not themes:
        return ""
    return ('<section class="cell themes"><h2>Themes</h2><ul>%s</ul></section>'
            % "".join("<li>%s</li>" % e(t) for t in themes))


def _delta(was, now):
    if not was:
        return ""
    pct = (now - was) / was * 100
    return '<span class="%s">%+.0f%%</span>' % ("cut" if now < was else "", pct)


def compare_block(orig, new):
    """Before and after as one small table: words, hits by confidence, register rate.

    Only rendered when an original was passed. A row of figures, not a bar per row: at five pairs of bars it took the
    height of the register cell for a comparison the reader glances at once.
    """
    before = tally(all_spans(orig))
    after = tally(all_spans(new))

    def by_conf(terms, how):
        return sum(n for name, n in terms.values() if CONFIDENCE.get(name) == how)

    rows = [("words", len(orig.split()), len(new.split()))]
    for how, _ in reversed(LEGEND):
        was, now = by_conf(before, how), by_conf(after, how)
        if was or now:
            rows.append((how + " hits", was, now))
    ob, nb = co.register_stats(orig), co.register_stats(new)
    if ob or nb:
        rows.append(("register per 1000", round(ob["rate"] if ob else 0), round(nb["rate"] if nb else 0)))
    out = ['<table class="diff"><tr><th></th><th>before</th><th>after</th><th></th></tr>%s</table>'
           % "".join('<tr><td>%s</td><td>%d</td><td>%d</td><td>%s</td></tr>'
                     % (e(label), was, now, _delta(was, now)) for label, was, now in rows)]
    # Specifics the rewrite added are listed, not counted: each is a fact to check against the original.
    added = syntax.new_specifics(orig, new)
    if added:
        at = line_offsets(new)
        items = "".join("<li><b>%s</b> %s, L%d</li>"
                        % (e(hit), e(name), max(n for n, off in at.items() if off <= start))
                        for start, _, name, hit in added[:BRIEF_EXAMPLES * 2])
        more = len(added) - BRIEF_EXAMPLES * 2
        out.append('<p class="diff-head">not in the original</p><ul class="added">%s%s</ul>'
                   % (items, "<li>and %d more</li>" % more if more > 0 else ""))
    return "".join(out)


def page(path, text, against, prefix, agent=(), themes=()):
    """One file's share of the board: everything that is about the file rather than the run."""
    spans = all_spans(text)
    stats = co.register_stats(text)
    nwords = len(text.split())
    text_blocks = blocks(text)
    ids = ["%sb%d" % (prefix, i) for i in range(len(text_blocks))]
    # Line anchors only where a row points: the first line of each line-level rule, and each reviewer finding's line.
    at = line_offsets(text)

    def line_id(n):
        return "%sL%d" % (prefix, n) if n in at else ""

    found = findings(text, spans, text_blocks, ids, line_id)
    wanted = {ln for ln, _ in co.line_checks(text)} | {a.line for a in agent if a.line in at}
    anchors = {at[n]: line_id(n) for n in wanted}
    # Each block selects its row when clicked; unjoined paragraphs share the one aggregate row.
    flat_row = next((f.row for f in found if f.rule == "flat"), "")
    backs = [flat_row if b.kind == "flat" else "r" + ids[i] for i, b in enumerate(text_blocks)]

    extra = ""
    if against is not None:
        extra = ('<section class="cell"><h2>Before and after</h2>%s</section>'
                 % compare_block(against, text))

    # Markers rather than distinct terms in the third slot: on a document whose problem is register rather than
    # vocabulary, "4 flagged spans, 2 terms" read as a clean bill while the register line underneath said SLOPPY.
    # Possible spans are counted apart, as check_output prints them: a page of reads is not a page of defects.
    # A reviewer's finding counts on its grade; a keep is a finding withdrawn, so it counts as nothing.
    maybe = sum(1 for s in spans if s[2] in co.POSSIBLE) + sum(1 for a in agent if a.grade == "possible")
    maybe += sum(1 for b in text_blocks if b.kind == "dense")
    nfindings = len(spans) - sum(1 for s in spans if s[2] in co.POSSIBLE) + sum(
        1 for b in text_blocks if b.kind not in ("flat", "dense")) + len(co.line_checks(text)) + sum(
        1 for f in found if f.rule in ("hard-wrapped", "bold-emphasis", "landing-habit")) + sum(
        1 for a in agent if a.grade == "probable")
    strip = "".join(
        '<div><i style="background:%s"></i><b>%s</b><u>%s</u></div>' % (colour, e(n), e(label))
        for colour, n, label in (
            ("#de301e", "%d" % nwords, "words"),
            ("#1a4fa0", "%d" % nfindings, "findings" + (", %d possible" % maybe if maybe else "")),
            ("#e8b400", "%d" % (stats["total"] if stats else 0), "register markers"),
        ))

    return {
        "name": e(os.path.basename(path)),
        "band": headline(stats, nfindings, maybe),
        "strip": strip,
        "verdict": verdict(stats, nwords, nfindings, maybe),
        "groups": groups_block(stats),
        "themes": themes_block(themes),
        "findings": findings_block(found, agent, lambda a: line_id(a.line) if a.line else ""),
        "brief": e(brief(path, stats, nwords, found, agent, themes)),
        "extra": extra,
        "text": marked(text, spans, text_blocks, co.wraps(text)[0], ids,
                       (co.bold_stats(text) or {}).get("spans", ()), backs, anchors),
    }


def render(inputs, against=None, agent=(), themes=()):
    """One board for every (path, text) given.

    Several files share the page rather than getting one each: a tab per file, one on screen at a time, the tab
    carrying the verdict so the set reads at a glance. Merging the texts was the other way, and it has no honest
    register: a rate over three documents describes none of them.

    A reviewer finding names its file by path or basename, or goes to the first file when it names none. Themes describe
    the set, so they sit on every tab.
    """
    def mine(i, path):
        return [a for a in agent if a.file in (path, os.path.basename(path)) or (not a.file and i == 0)]

    unclaimed = [a.file for a in agent if a.file and all(a.file not in (p, os.path.basename(p)) for p, _ in inputs)]
    if unclaimed:
        raise ValueError("--findings names a file not given: %s" % ", ".join(sorted(set(unclaimed))))
    pages = [page(path, text, against, "f%d" % i, mine(i, path), themes) for i, (path, text) in enumerate(inputs)]
    many = len(pages) > 1

    def each(fmt):
        return "".join(fmt % dict(p, i=i, hide=" hidden" if i else "") for i, p in enumerate(pages))

    tabs = ""
    if many:
        tabs = '<nav class="cell tabs">%s</nav>' % "".join(
            '<button data-tab="%d"%s>%s<em class="%s">%s</em></button>'
            % (i, ' class="on"' if i == 0 else "", p["name"], p["band"].split()[0].lower(), p["band"])
            for i, p in enumerate(pages))

    return """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>slop report: %(title)s</title>
<style>%(css)s</style>
<div class="board%(many)s">
  <header class="cell">
    <h1>The <span>slop</span> in %(title)s</h1>
    %(strips)s
  </header>
  %(tabs)s
  %(files)s
  <footer><span>generated %(when)s</span>
    <button id="copy" data-why="Copies these findings as text, each with its reason, to paste into a coding agent.">Copy brief</button>
    <span class="end">rewrite-slop</span></footer>
</div>
%(briefs)s
<script>%(js)s</script>
""" % {
        "title": "%d files" % len(pages) if many else pages[0]["name"],
        "many": " many" if many else "",
        "css": CSS, "js": JS,
        "when": datetime.datetime.now().astimezone().date().isoformat(),
        "strips": each('<div class="stats" data-file="%(i)d"%(hide)s>%(strip)s</div>'),
        "tabs": tabs,
        "files": each('<div class="panel" data-file="%(i)d"%(hide)s>'
                      '<section class="cell"><h2>Verdict</h2>%(verdict)s%(groups)s</section>%(themes)s%(extra)s'
                      '<section class="cell grow"><h2>Findings</h2>%(findings)s</section></div>'
                      '<section class="cell doc" data-file="%(i)d"%(hide)s><h2>The text</h2><pre>%(text)s</pre></section>'),
        "briefs": each('<pre class="brief" data-brief="%(i)d" hidden>%(brief)s</pre>'),
    }


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("files", nargs="+", help="text to report on; several share one page, a tab each")
    ap.add_argument("--against", metavar="ORIG", help="original file, for the before-and-after block")
    ap.add_argument("--findings", metavar="JSON",
                    help="your own findings from reading the text, a JSON file (or - for stdin): an array of "
                         '{"grade": "probable|possible|keep", "finding": ..., "where": "L12", "fix": ..., '
                         '"rule": ..., "file": ...}, only grade and finding required; or '
                         '{"themes": ["..."], "findings": [...]} to lead the page with up to 5 themes. '
                         '"keep" marks a flagged term that is right in context')
    ap.add_argument("-o", "--out", help="output path or directory (default: ~/Downloads, else the temp directory)")
    args = ap.parse_args()

    try:
        against = None
        if args.against:
            with open(args.against, encoding="utf-8") as fh:
                against = fh.read()
        inputs = []
        for path in args.files:
            with open(path, encoding="utf-8") as fh:
                inputs.append((path, fh.read()))
    except OSError as err:
        ap.error("%s: %s" % (err.filename, err.strerror))

    agent, themes = [], []
    if args.findings is not None:
        try:
            agent, themes = load_agent_findings(args.findings)
        except (OSError, ValueError) as err:
            ap.error(str(err))
    try:
        page_html = render(inputs, against, agent, themes)
    except ValueError as err:
        ap.error(str(err))

    name = ("slop-report.html" if len(inputs) > 1
            else os.path.splitext(os.path.basename(args.files[0]))[0] + ".slop-report.html")
    # Downloads is where the user looks for a file they did not ask to keep anywhere in particular, and it keeps the
    # report out of the repo the input sits in. The temp directory covers a machine without one, and a sandbox that
    # can see Downloads but not write to it. An explicit -o is the user's choice and is never second-guessed.
    downloads = Path.home() / "Downloads"
    out = Path(args.out) if args.out else (downloads if downloads.is_dir() else Path(tempfile.gettempdir())) / name
    # -o naming a directory, existing or not (a trailing separator, or no suffix): the report goes inside it.
    if args.out and (out.is_dir() or args.out.endswith(("/", os.sep)) or not out.suffix):
        out = out / name
    targets = [out] if args.out else [out, Path(tempfile.gettempdir()) / name]
    for target in targets:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(page_html, encoding="utf-8")
            out = target
            break
        except OSError as err:
            if target == targets[-1]:
                ap.error("cannot write %s: %s. Pass -o to choose another path." % (target, err.strerror))
    print(out.resolve())


if __name__ == "__main__":
    main()
