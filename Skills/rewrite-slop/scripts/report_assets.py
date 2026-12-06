"""The page's CSS and JS, kept apart from render_report.py so neither file outgrows a single read."""

CSS = """
:root {
  color-scheme: only light;
  --grotesk: "Helvetica Neue", Helvetica, Roboto, ui-sans-serif, system-ui, Arial, sans-serif;
  --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace;
  --ground: #fff; --ink: #0d0d0d; --muted: #5f5f5f;
  --accent: #de301e; --fill: #de301e1f; --rule: 2px;
  /* the mark ramp by confidence: possible in pale yellow, probable in orange, certain in the accent red */
  --maybe: #fff4c2; --maybe-rule: #e6c200;
  --likely: #ffc978; --likely-rule: #e07a0c;
}
* { box-sizing: border-box; }
/* `hidden` alone loses to the display rules below, and the panel is a flex box. */
[hidden] { display: none !important; }
html { -webkit-text-size-adjust: 100%; -moz-text-size-adjust: 100%; text-size-adjust: 100%; }
body { margin: 0; background: var(--ground); color: var(--ink);
       font: 400 16px/1.5 var(--grotesk); -webkit-font-smoothing: antialiased;
       overflow: hidden; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }

/* The panel beside the document, not above it: a term is clicked in the findings
   and read in the text, and a stacked board put the two an entire screen apart.
   Each column scrolls on its own so neither scrolls the other away. */
/* The panel takes a third and the text the rest. */
.board { display: grid; grid-template-columns: minmax(440px, 33%) 1fr;
         grid-template-rows: auto minmax(0, 1fr) auto;
         gap: var(--rule); padding: var(--rule); height: 100vh; }
.cell { border: var(--rule) solid var(--ink); padding: 14px 16px; min-width: 0; }
/* The panel does not scroll; the findings cell inside it takes the slack and
   scrolls, so each column shows exactly one scrollbar and the register stays put. */
.panel { display: flex; flex-direction: column; gap: var(--rule);
         min-height: 0; overflow: hidden; }
.grow { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.doc { min-height: 0; overflow: auto; }
header, footer, .tabs { grid-column: 1 / -1; }
header { display: flex; align-items: center; justify-content: space-between; gap: 32px; }
header .stats { flex: 1; max-width: 680px; }
/* Several files share one board: a tab each, one file on screen at a time, the
   tab carrying the verdict so the set can be compared without switching. */
.board.many { grid-template-rows: auto auto minmax(0, 1fr) auto; }
.tabs { display: flex; flex-wrap: wrap; gap: 6px; padding: 8px 16px; }
.tabs button { text-transform: none; letter-spacing: 0; font-size: 12px; }
.tabs button em { font-style: normal; margin-left: 8px; color: var(--muted);
                  font-size: 10px; letter-spacing: 0.1em; text-transform: uppercase; }
.tabs button em.sloppy, .tabs button em.elevated { color: var(--accent); }
.tabs button.on, .tabs button:hover { background: var(--ink); border-color: var(--ink); color: #fff; }
.tabs button.on em, .tabs button:hover em { color: #fff; opacity: 0.7; }

@media (max-width: 900px) {
  body { overflow: auto; }
  .board, .board.many { grid-template-columns: 1fr; grid-template-rows: none; height: auto; }
  .panel, .doc, .scroll { overflow: visible; }
  .grow { flex: none; }
  header { display: block; }
  header .stats { max-width: none; margin-top: 16px; }
}

h1 { font: 700 27px/1.1 var(--grotesk); margin: 0; letter-spacing: -0.02em;
     text-transform: uppercase; }
h1 span { background: var(--accent); color: #fff; padding: 0 6px; }
h2 { font: 700 11px/1 var(--grotesk); letter-spacing: 0.14em; text-transform: uppercase;
     margin: 0 0 12px; color: var(--muted); }
h2.sub { margin: 20px 0 10px; padding-top: 14px; border-top: 1px solid #ececec; }

/* the stat strip: a coloured rule over each figure, small caps under it */
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 22px; }
.stats div i { display: block; height: 5px; margin-bottom: 10px; }
.stats div b { font: 700 25px/1 var(--grotesk); letter-spacing: -0.01em; }
.stats div u { display: block; text-decoration: none; margin-top: 5px;
               font: 400 10px var(--mono); letter-spacing: 0.1em; color: var(--muted); }

button { border: 1px solid var(--ink); background: var(--ground); color: var(--ink);
         font: 400 10px/1 var(--mono); letter-spacing: 0.1em; text-transform: uppercase;
         padding: 4px 9px; cursor: pointer; white-space: nowrap; }
button:hover { background: var(--accent); border-color: var(--accent); color: #fff; }
button.done { background: var(--ink); border-color: var(--ink); color: #fff; }

input { width: 100%; border: var(--rule) solid var(--ink); background: var(--ground);
        color: var(--ink); font: 400 12px var(--mono); padding: 7px 9px;
        margin-bottom: 10px; letter-spacing: 0.08em; }
input::placeholder { color: var(--muted); text-transform: uppercase; }
tr.gone { display: none; }

footer { display: flex; align-items: center; gap: 14px;
         font: 400 10px var(--mono); letter-spacing: 0.1em; color: var(--muted);
         padding: 7px 16px; border: var(--rule) solid var(--ink); text-transform: uppercase; }
footer .end { margin-left: auto; }

/* the verdict, set at the size of the finding it is */
.band { font: 700 46px/1 var(--grotesk); letter-spacing: -0.02em; }
.band.sloppy, .band.elevated { color: var(--accent); }
.band.minor { color: var(--likely-rule); }
.rate { font: 400 13px var(--mono); color: var(--muted); margin-top: 6px; }
.gauge { display: flex; height: 22px; border: var(--rule) solid var(--ink);
         margin-top: 14px; position: relative; }
.gauge s { text-decoration: none; display: block; height: 100%; }
.gauge b { position: absolute; top: -5px; bottom: -5px; width: 3px; margin-left: -1px;
           background: var(--accent); }
.ticks { display: flex; justify-content: space-between;
         font: 400 11px var(--mono); color: var(--muted); margin-top: 4px; }

/* group bars: one grey ramp, the accent reserved for the group that leads */
.bar { display: grid; grid-template-columns: 108px 1fr 34px; align-items: center;
       gap: 8px; margin-bottom: 7px; font: 400 12px var(--mono); }
.bar { cursor: help; }
.bar u { text-decoration: none; color: var(--muted);
         border-bottom: 1px dotted #c4c4c4; }
.bar s { text-decoration: none; height: 13px; background: #d4d4d4; display: block; }
/* The accent marks the group to thin. Set explicitly: as `:first-of-type` it
   matched the verdict div above these rows and never reached a bar at all. */
.bar.lead s { background: var(--accent); }
.bar em { font-style: normal; text-align: right; color: var(--muted); }

table { border-collapse: collapse; width: 100%; font: 400 13px var(--mono); }
td { padding: 3px 6px 3px 0; vertical-align: top; border-bottom: 1px solid #ececec; }
td.n { width: 34px; color: var(--muted); text-align: right; }
td.r { color: var(--muted); text-align: right; white-space: nowrap; }
tr.pick { cursor: pointer; }
/* Only rows that do something on click answer the hover. */
tr.pick:is([data-goto], [data-term]):hover td { background: var(--fill); }
/* The row traced back to from a shaded block in the text. */
tr.here td { background: var(--fill); box-shadow: inset 2px 0 0 var(--accent); }
.scroll { flex: 1; min-height: 90px; overflow: auto; }

/* The frequency chart sits in its own narrow column. At 30% it was mostly empty
   space on every block row, which carries no bar, and squeezed the description
   it was supposed to sit beside into three words a line. */
td.f { width: 76px; }
td.f s { display: block; height: 11px; background: #d4d4d4; text-decoration: none; }
tr.pick:first-child td.f s { background: var(--accent); }
/* The description takes whatever the three measured columns leave. */
td.d { width: 100%; overflow-wrap: anywhere; }
/* A reviewer finding is a sentence rather than a term: its location and fix sit under it, since a long location
   cannot wrap in a column of its own. */
tr.agent td.n { font-size: 10px; letter-spacing: 0.06em; text-transform: uppercase; }
tr.agent.probable td.n { color: var(--likely-rule); }
tr.agent.possible td.n { color: var(--maybe-rule); }
tr.agent.keep td { color: var(--muted); }
tr.agent small { display: block; color: var(--muted); font-size: 12px; }
.themes ul { margin: 0; padding-left: 18px; font: 400 13px/1.5 var(--mono); }
.themes li { margin: 6px 0; }

/* before and after: a glance, so a small table rather than a bar per figure */
table.diff { width: auto; font: 400 12px var(--mono); }
table.diff th { font-weight: 400; color: var(--muted); text-align: right; padding: 0 12px 3px 0; }
table.diff td { padding: 2px 12px 2px 0; border: 0; text-align: right; }
table.diff td:first-child { text-align: left; color: var(--muted); }
.cut { color: var(--accent); }
.diff-head { font: 400 12px var(--mono); color: var(--muted); margin: 10px 0 0; }
.added { margin: 4px 0 0; padding-left: 18px; color: var(--ink); font: 400 12px var(--mono); }
.added b { color: var(--accent); font-weight: 700; }

/* The caption under the list: the reason for whatever is hovered or chosen. It shares one fixed-height slot with the
   legend, showing the legend until something is hovered and the reason after, so a hover never resizes the cell. The
   reasons run from one line to five, so the slot scrolls rather than grows. */
.foot { flex: none; height: 4.6em; margin-top: 10px; padding-top: 6px; border-top: 1px solid #ececec;
        font: 400 12px/1.45 var(--mono); overflow: hidden; }
.why { display: none; margin: 0; height: 100%; overflow: auto; }
.foot.live .why { display: block; }
.foot.live .legend { display: none; }
/* flex: none, or a wrapped second row is shrunk away and the legend loses half its keys. */
.legend { display: flex; gap: 8px 16px; font: 400 11px var(--mono);
          color: var(--muted); flex-wrap: wrap; flex: none; }
.legend span { white-space: nowrap; }
.key { display: inline-block; width: 22px; height: 11px; margin-right: 5px;
       vertical-align: -1px; }
/* One ramp from pale yellow to red by confidence. The key swatches match the marks;
   the underline is the same rule in each step's colour and carries no meaning of
   its own. */
.k-possible { background: var(--maybe); box-shadow: inset 0 -3px 0 var(--maybe-rule); }
.k-probable { background: var(--likely); box-shadow: inset 0 -3px 0 var(--likely-rule); }
.k-certain { background: var(--fill); box-shadow: inset 0 -3px 0 var(--accent); }
.legend b { font-weight: 700; color: var(--ink); letter-spacing: 0.1em; text-transform: uppercase; }

pre { margin: 0; font: 400 13px/1.65 var(--mono); white-space: pre-wrap;
      word-wrap: break-word; }
/* A line a reviewer finding or a line-level rule points at: an arrow in the margin, kept until the next jump, since
   an empty anchor has no extent to flash. */
.ln { display: inline-block; width: 0; position: relative; }
.ln.here::before { content: "\\25B8"; position: absolute; left: -13px; color: var(--accent); }
/* The card at the cursor over the text: the cells' ink frame, with the finding's step on the ramp down its left. */
#card { position: fixed; z-index: 10; max-width: 340px; pointer-events: none; background: var(--ground);
        border: var(--rule) solid var(--ink); border-left-width: 6px; padding: 7px 10px;
        box-shadow: 4px 4px 0 #0d0d0d26; font: 400 12px/1.45 var(--mono); }
#card.possible { border-left-color: var(--maybe-rule); }
#card.probable { border-left-color: var(--likely-rule); }
#card.certain { border-left-color: var(--accent); }
#card i { float: right; margin-left: 12px; font: 400 10px/1.8 var(--mono); letter-spacing: 0.08em;
          text-transform: uppercase; color: var(--muted); }
#card b { font: 700 13px var(--grotesk); }
#card p { margin: 4px 0 0; }
/* The brief, kept hidden as the copy source and revealed only if the clipboard
   refuses, so there is still something to select by hand. */
.brief { margin: var(--rule); padding: 14px 16px; border: var(--rule) solid var(--ink); }
body.spill { overflow: auto; }
/* A block finding is shaded rather than underlined, and named in its own margin,
   because what is wrong with it is its extent. */
.block { display: block; border-left: var(--rule) solid #b9b9b9; padding-left: 10px;
         margin: 2px 0 2px -12px; position: relative; }
.block::after { content: attr(data-label); position: absolute; right: 0; top: 0;
                font: 400 10px var(--mono); letter-spacing: 0.08em; color: var(--muted);
                background: var(--ground); padding-left: 8px; text-transform: uppercase; }
/* Block shades sit on the same ramp as the marks, lighter so the paragraph inside
   stays readable: a dense run and an unjoined paragraph are possible (yellow), a
   long paragraph and a prose table are probable (orange). A run often contains a
   blob, which keeps its own deeper shade inside it. The margin label says which. */
.block.dense, .block.flat { background: #fffbe6; border-left-color: var(--maybe-rule); }
.block.blob, .block.table { background: #ffe4bd; border-left-color: var(--likely-rule); }
.block.flash { animation: flash 1.1s ease-out; }
@keyframes flash { from { background: var(--fill); border-left-color: var(--accent); } }
@media (prefers-reduced-motion: reduce) { .block.flash { animation: none; } }
/* the block kinds keep their step of the ramp where they are listed, too */
tr.pick.blob td.n, tr.pick.table td.n { color: var(--likely-rule); }
tr.pick.dense td.n, tr.pick.flat td.n { color: var(--maybe-rule); }

/* The hard wrap, shown where it happens: invisible in rendered markdown, and it
   reflows the whole paragraph in every later diff. */
.wrap { display: inline-block; width: 0; overflow: visible; font-style: normal; }
.wrap::before { content: "\\21B5"; color: var(--accent); font-weight: 700;
                padding-left: 4px; font-size: 1.1em; cursor: pointer; }
body.sel .wrap::before { color: #a8a8a8; }
body.sel .wrap.on::before { color: #fff; background: var(--accent); }

mark { color: inherit; padding: 0 1px; cursor: pointer; }
/* Filled at every step, pale to red: a dotted rule on plain ground could not be
   seen at reading distance. */
mark[data-conf="possible"] { background: var(--maybe); box-shadow: inset 0 -3px 0 var(--maybe-rule); }
mark[data-conf="probable"] { background: var(--likely); box-shadow: inset 0 -3px 0 var(--likely-rule); }
mark[data-conf="certain"] { background: var(--fill); box-shadow: inset 0 -3px 0 var(--accent); }
tr.pick.possible td.n::before { content: "?"; color: var(--muted); margin-right: 3px; }
/* Mid-sentence bold is a density, not a defect at the span, so it takes the
   blue of the findings count rather than competing with the severity ramp. */
mark.em { background: #e9eff9; box-shadow: inset 0 -3px 0 #1a4fa0; }
/* a chosen term holds; everything else recedes rather than disappears */
body.sel mark { background: transparent; box-shadow: none; color: #a8a8a8; }
body.sel mark.on { background: var(--accent); color: #fff; box-shadow: none; }
body.sel tr.pick { opacity: 0.35; }
body.sel tr.pick.on { opacity: 1; }
body.sel tr.pick.on td { background: var(--fill); }
.empty { color: var(--muted); font: 400 13px var(--mono); }
"""

JS = """
var body = document.body, sel = null, cur = '0', pinned = '';
/* Everything about one file carries its index, so the file on screen is a
   selector prefix and a switch is one pass over the page. */
function q(s) { return document.querySelector('[data-file="' + cur + '"] ' + s); }
function brief() { return document.querySelector('.brief[data-brief="' + cur + '"]'); }
/* The reason and the legend swap within one fixed slot, so the legend comes back
   once nothing is hovered or pinned. A clean file has no slot. */
function say(text) {
  var why = q('.why'), foot = q('.foot');
  if (!why) return;
  why.textContent = text || pinned;
  foot.classList.toggle('live', why.textContent !== '');
}
function show(i) {
  if (sel) choose(sel);
  cur = i;
  pinned = '';
  document.querySelectorAll('[data-file]').forEach(function (el) { el.hidden = el.dataset.file !== i; });
  document.querySelectorAll('[data-tab]').forEach(function (el) { el.classList.toggle('on', el.dataset.tab === i); });
  document.querySelectorAll('.brief').forEach(function (el) { el.hidden = true; });
  body.classList.remove('spill');
  hideCard();
  say('');
}
document.addEventListener('mouseover', function (e) {
  var el = e.target.closest('.panel [data-why], footer [data-why]');
  if (el) say(el.dataset.why);
});
document.addEventListener('mouseout', function (e) {
  if (e.target.closest('.panel [data-why], footer [data-why]')) say('');
});
/* A flagged span or block in the text shows its rule and reason in a card at the
   cursor, so reading the text does not mean looking away to the caption. */
var card = document.createElement('div');
card.id = 'card'; card.hidden = true;
card.innerHTML = '<i></i><b></b><p></p>';
body.appendChild(card);
function hideCard() { card.hidden = true; }
document.addEventListener('mousemove', function (e) {
  var el = e.target.closest('.doc [data-head]');
  if (!el) { hideCard(); return; }
  card.className = el.dataset.conf || '';
  card.children[0].textContent = el.dataset.conf || '';
  card.children[1].textContent = el.dataset.head;
  card.children[2].textContent = el.dataset.why || '';
  card.hidden = false;
  // Below right of the pointer, flipped at the window's edges so it never runs off screen.
  var gap = 16, x = e.clientX + gap, y = e.clientY + gap;
  if (x + card.offsetWidth > innerWidth - 8) x = e.clientX - gap - card.offsetWidth;
  if (y + card.offsetHeight > innerHeight - 8) y = e.clientY - gap - card.offsetHeight;
  card.style.left = Math.max(8, x) + 'px';
  card.style.top = Math.max(8, y) + 'px';
});
document.addEventListener('scroll', hideCard, true);
function choose(term) {
  sel = (sel === term) ? null : term;
  body.classList.toggle('sel', sel !== null);
  document.querySelectorAll('[data-term]').forEach(function (el) {
    el.classList.toggle('on', sel !== null && el.dataset.term === sel);
  });
  if (sel) {
    var first = q('mark.on') || q('i.wrap.on');
    if (first) first.scrollIntoView({block: 'center', behavior: 'smooth'});
  }
}
/* Landing is not arriving: on a document of forty shaded blocks, scrolling one to
   the centre says nothing about which was asked for. A block flashes (removing the
   class and reading offsetWidth restarts the animation on a second pick); a line
   anchor has no extent to flash, so it keeps an arrow until the next jump. */
function land(el) {
  if (!el) return;
  el.scrollIntoView({block: 'center', behavior: 'smooth'});
  if (el.classList.contains('ln')) {
    document.querySelectorAll('.ln.here').forEach(function (x) { x.classList.remove('here'); });
    el.classList.add('here');
  } else if (el.tagName !== 'TR') {
    el.classList.remove('flash');
    void el.offsetWidth;
    el.classList.add('flash');
  }
}
function here(row) {
  document.querySelectorAll('tr.here').forEach(function (el) { el.classList.remove('here'); });
  if (row && row.tagName === 'TR') row.classList.add('here');
}
document.addEventListener('click', function (e) {
  var tab = e.target.closest('[data-tab]');
  if (tab) { show(tab.dataset.tab); return; }
  // The jump back: a shaded block in the text selects the row that explains it.
  // A mark or wrap glyph inside the block keeps its own click.
  var back = e.target.closest('[data-back]');
  if (back && !e.target.closest('[data-term]')) {
    var row = document.getElementById(back.dataset.back);
    if (row) { here(row); pinned = row.dataset.why || ''; say(''); land(row); }
    return;
  }
  var go = e.target.closest('[data-goto]');
  if (go) {
    pinned = go.dataset.why || '';
    say('');
    here(go);
    land(document.getElementById(go.dataset.goto));
    return;
  }
  var el = e.target.closest('mark[data-term], tr.pick[data-term], i.wrap[data-term]');
  if (el) {
    choose(el.dataset.term);
    pinned = sel ? (el.dataset.why || '') : '';
    say('');
  } else reset();
});
/* A click on nothing, or Escape, drops every trace of the last pick: the selection,
   the pinned reason (so the legend comes back), the traced row and the line arrow. */
function reset() {
  if (sel) choose(sel);
  pinned = '';
  here(null);
  document.querySelectorAll('.ln.here').forEach(function (x) { x.classList.remove('here'); });
  say('');
}
document.addEventListener('keydown', function (e) {
  var box = q('.find');
  if (e.key === 'Escape') reset();
  else if (e.key === '/' && box && document.activeElement !== box) { e.preventDefault(); box.focus(); }
});
document.querySelectorAll('.find').forEach(function (box) {
  var rows = box.parentNode.querySelectorAll('tr[data-find]');
  box.addEventListener('input', function () {
    var want = box.value.trim().toLowerCase();
    rows.forEach(function (tr) {
      tr.classList.toggle('gone', want !== '' && tr.dataset.find.indexOf(want) === -1);
    });
  });
  box.addEventListener('click', function (e) { e.stopPropagation(); });
});

var copy = document.getElementById('copy');
function flashed(ok) {
  var stash = brief();
  if (!ok) { stash.hidden = false; body.classList.add('spill'); stash.scrollIntoView(); }
  copy.textContent = ok ? 'Copied' : 'Copy failed, brief below';
  copy.classList.add('done');
  setTimeout(function () {
    copy.textContent = 'Copy brief';
    copy.classList.remove('done');
  }, 1800);
}
/* file:// is not a secure context in every browser, so the clipboard API is not
   always there to call. */
function bySelection() {
  var ta = document.createElement('textarea'), ok = false;
  ta.value = brief().textContent;
  ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
  document.body.appendChild(ta);
  ta.select();
  try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
  document.body.removeChild(ta);
  flashed(ok);
}
copy.addEventListener('click', function (e) {
  e.stopPropagation();
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(brief().textContent).then(function () { flashed(true); },
                                                          bySelection);
  } else bySelection();
});
"""
