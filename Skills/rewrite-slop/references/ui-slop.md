# Slop in user interfaces

Read this when the input is an interface: a screenshot, a page, or component and style code. The tells below are visual and structural. Interface copy (headings, taglines, badges, empty states) is text, so it still goes through Phases 0 to 4.

## Steps

1. Create a task per step, each with its completion criterion.
2. Take stock of the interface. View screenshots; for code, read the components and styles, then run `rg -n 'gradient|backdrop-(filter|blur)|animate-(pulse|ping|bounce|in\b|fade|slide)|animation(-name)?:|@keyframes|hover:-?(scale|translate)|whileHover|whileInView|initial=\{|transform: *(scale|translateY\(-[0-9.]+(px|rem))|border-l-[0-9\[]|border-?[lL]eft(-?[wW]idth)?: *\W?([2-9]|1[0-9])|glow|\bInter\b|JetBrains|Fraunces|Playfair|Cormorant|(?i:fbf9f5)' <dir> | head -100` to find candidate tells.
3. Judge each candidate against the tells below. For every one, ask what information the element gives the user. An element that gives none is slop. Before cutting any element, keep or move whatever it holds that the user needs: a distinction ("2 of 8" explains a filter), an instruction, an accessible name, or a way to recover from an error.
4. Collect the interface copy and run it through the text phases.
5. Report or fix, whichever the user asked for. A review lists each finding as element, tell and fix, grouped by the headings below. A rewrite edits the code and keeps behaviour and data unchanged. If a rewrite is asked for but only a screenshot is supplied, give the review and ask for the code. SKILL.md's text-only output rule does not apply to an interface: return the findings, or what changed and what is untested.
6. After a rewrite, check the running screen when the environment allows it. Take screenshots at phone and desktop widths. Try long labels and the empty, filtered and error states. Try the main action only against test data. Report anything you could not check as untested.

## Tells and their fixes

### Colour and surface

- Gradients everywhere: buttons, backgrounds, headline text, big numbers. Purple or blue to pink is the default. Use flat colour, and keep a gradient only where it encodes something, such as a heat scale.
- A different hue per card, stat or field, with no meaning behind it (green, blue and red KPI tiles for plain counts). Keep a neutral base, one secondary colour and one accent. Give a hue one meaning (error, warning, category) and hold it everywhere.
- Radial glow blobs behind the content, dark navy with coloured haze. Use a plain background.
- Glassmorphism: translucent blurred panels over glowing gradients. Use opaque surfaces with enough contrast.
- The stock brutalist variant: yellow and black, hard offset shadows, an ASCII-art banner, SCREAMING_SNAKE labels. Every model produces the same one. If brutalism is the brief, design it for this product.
- The stock tasteful variant, which models reach for when steered off purple: cream paper (`#FBF9F5`), an editorial serif (Fraunces, Playfair, Cormorant) beside JetBrains Mono, terracotta, clay or sage accents. It is as much a default as the gradient. Pick the look from the product and its users, so an inventory tracker does not read as an apothecary catalogue.

### Decoration without state

- Status badges that can only ever show one value: "Active" on an ID that logs you out when inactive, "Active Student", "Verified" beside a logo, a green dot on an avatar. Test: can the badge ever show something else? If not, delete it.
- Badges for the normal state: "LIVE", "SYNCED", "SYSTEM READY" on a page that is working as expected. Show a badge only for a state the user has to notice, such as "Disconnected", "Error" or "Syncing (3 left)".
- Pulsing dots and pills (`animate-pulse`, `animate-ping`) on static content. Save motion for something that is changing, such as a live connection or a running job.
- Motion on everything: cards that lift or scale on hover, bounce and spring easing, sections that fade or slide in on page load. Change the colour or border on hover, and show content immediately.
- Fingernail cards: a rounded card with a thick coloured stripe down the left edge. Remove the stripe unless its colour encodes a category the user reads.
- An icon before every line of metadata (clock, person, door) where the value already says what it is. Keep an icon only where it reads faster than the label.
- A grid of cards, each topped with the same rounded-square icon tile over a title and a two-line grey description. Size cards by how much they hold, and cut descriptions that repeat the title.
- Emoji as icons: one per list item or heading, often the wrong object (a lollipop for sugar, a test tube for baking powder), or an emoji standing in for a logo. Use the project's icon set, or text alone.
- Chips on everything: tag pills that repeat the heading, corner chips on stat cards ("+2", "Score 75"). Keep a chip only when the user filters or acts on it.

### Typography and naming

- Inter for all text, and JetBrains Mono for anything near technology. Pick type for the product. If Inter is the house font, it stays.
- Letter-spaced mono capitals as eyebrow labels, often numbered ("02 · CLOUDFLARE EDGE", "THE SOLUTION"). Use a plain heading, or drop the label.
- `//` as a separator and fake-system naming on ordinary software: "CYBER_BAKE // PROTOCOL", "SYS.REQ", "PURGE_DATA", "EXECUTION_IN_PROGRESS", a "v2.0.26" pill on a recipe app. Name things in the user's words: "Reset", "Sponge cake", "3 of 13 steps done".
- Metadata strung together with middle dots: "2h ago · 3 files · Sam". Use spacing, alignment or short labels, so the values stay distinct when the line wraps.
- A headline with one word picked out in the accent colour or a gradient. Set the headline in one colour.

### Layout and alignment

- Elements outside a box drift out of alignment: SVGs, ASCII art, timeline dots against their rail, time labels against their markers, icons against the text baseline. Measure rather than judge by eye: inspect the computed boxes, or overlay a grid on the screenshot.
- The landing-page template: an announcement pill, a headline with a coloured word, a grey subtitle, a code block or CTA pair, a strip of mono caps stats, and a glow behind it all. Build the page around what the product does.
- The stock dashboard: a hero section inside an internal tool, a grid of KPI cards as the default first screen, charts that fill space, a sidebar floating in a rounded shell. Open on the records or task the user came for, keep a metric or chart only when it informs a decision, and fix the sidebar to the edge with a plain border.
- Vanity numbers and gauges: "50,000+ combinations", "335+ CITIES · ~3S TO URL", a 0% progress bar with "(0/13 TASKS)" on a checklist, an unrequested "SFX: ON" toggle. Show a number only when the user acts on it.
- Cards inside cards: every block wrapped in the same bordered, rounded, shadowed box (`border rounded-xl p-4 shadow-sm`), nested two or three deep. Separate content with spacing, a divider or type size, and give the main workspace more room than the secondary details.

### Copy

- Prompt leakage: text that repeats what the builder told the agent. "Built with Hugo. Written from Neovim", "Built with modern C++20", "One campus. One app." (the brief to merge three campus apps shows through). Test: would a user of this screen care? If not, cut it.
- System and data-model leakage: copy that reports the server's state or a database field instead of the user's task. "Your upload is in the queue", "Not processed yet", or `[Save 3 contacts as known people]` built from a field `relation: known`. Write it from the user's side: what they have, or what they can do next.
- A hint beside a button that repeats the button: `[Add a reference]` with "Add a reference to something whose value you know, then type its value". Make the label exact (`[Add a known value]`) and drop the hint.
- A disabled button labelled with an instruction: `[Select items to import]`. Label it with its action (`[Import]`) and let the disabled state show that nothing is selected.
- Hype vocabulary: elevate, seamless, next-generation, supercharge, unleash, empower, revolutionise. Tier 3 covers these; replace each with what the feature does.
- A grey subtitle under every H1 ("Experience the power of task management with our intuitive interface"), and greetings like "Welcome to your Dashboard, [Name] ✨". Title a working screen with what is on it, and drop the subtitle.

## Not slop on their own

- One gradient, one accent, or one badge showing a state that is not the default
- Inter, a mono font in a code view, a dark theme, rounded corners
- A stripe or icon that encodes a category the user filters by
- A row of metrics on a screen people open to read those metrics
- Brutalism or glass chosen on purpose and applied consistently

Flag a pattern when it is a default with no reason behind it, and weigh it higher when several stack on one screen.
