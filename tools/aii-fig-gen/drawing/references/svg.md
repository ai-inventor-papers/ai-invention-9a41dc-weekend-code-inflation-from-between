# Tool set `svg`: you write the SVG yourself

Main file: `src/figure.svg`. You place everything; arrows between boxes are routed for you. Chromium draws it, so CSS, `<use>`, clip paths and transforms work.
You may write a Python script of your own (`/usr/bin/python3`, standard library) that makes `src/figure.svg`; keep it in `src/` as well.

## Size

`viewBox` with a long side of **2048**; then one unit is one pixel of the source picture and all numbers in STYLE.md hold as they are:
16:9 = `0 0 2048 1152`, 21:9 = `0 0 2048 878`, 3:2 = `0 0 2048 1365`, 4:3 = `0 0 2048 1536`, 1:1 = `0 0 2048 2048`. Text sizes follow the README.md section 6 table, at the width named in the prompt (`print_width_in`, 5.5 in when none is named). White ground first.

## Commands

- `fig plan` — checks `plan.json` against the prompt.
- `fig look [FILE]` — draws only, no check (14 times).
- `fig render` — draws, checks, cuts out the dense panels (8 times).
- `measure --size 44 "words" "more words"` — width of texts before you draw; `--font "Latin Modern Roman"`, `--weight 700`, `--wrap 300` shows the line breaks.
- `ports --svg src/figure.svg` — every box with its named ports and their coordinates.
- `arrow --svg src/figure.svg --from a:right --to b:left` — prints one routed arrow to paste, if you want to change its way by hand.

## Marks the check reads

- `<g data-box="encoder">`: a box, a panel, a drawn part that arrows go to. The id is the id in `plan.json`. Its size is that of the shapes in the group (texts, arrows and inner
  `data-box` groups do not count), so give every group its own frame or ground. Boxes lie in each other by nesting or by position.
- Words without a frame: a group holding only words has no shape to measure, so surround them with an invisible rectangle before an arrow can point to the box:
    <g data-box="query"><rect x="120" y="236" width="160" height="56" fill="none"/>
      <text x="200" y="260" text-anchor="middle">query</text></g>
- A box can be a group of polygons of your own: its size is their bounding box, and arrows name it with `data-from`/`data-to` as usual:
    <g data-box="tensor"><polygon points="100,80 180,80 180,116 100,116"/><polygon points="100,116 180,116 180,140 100,140"/></g>
    <path data-from="tensor" data-to="score" data-ports="right,left"/>
- `data-kind="part"` on badges, tabs and insets that stick out of their box or lie over another on purpose.
- `<text>`: **one `<text>` is one label**, whatever its number of lines:
  `<text x="260" y="270" text-anchor="middle">Tide gauge<tspan x="260" dy="50">every 5 min</tspan></text>`. Two labels are two `<text>`. Never break a word.
- `data-skip=""` on numbers and single letters inside a drawn part (ticks, cells of a matrix, token ids). Never on words: words in there are reported.
- `data-role="arrow"` on words that you set beside an arrow yourself.
- Bars, marks and thresholds that stand for numbers: put `data-value="0.7"` on their `data-box`; inside
  their group put `data-scale="0:120,1:420"` (value:y place, two or more pairs), or `data-scale-x="0:100,1:500"` for x.
  Their height, length or place is checked against the scale, within 1.5 units; a number beside a bar without `data-value` is a look.
- A caption under an icon stands beside the group of the icon, not in it.

## Arrows

Without `d`: name the boxes and the sides, the way round the other boxes is found for you:

    <path data-from="tide" data-to="mean" data-ports="right,left"/>
    <path data-from="mean" data-to="store" data-ports="bottom,top" data-style="dashed" data-label="hourly" data-colour="#0173B2" data-width="8"/>

- Ports: `left`, `right`, `top`, `bottom`, or a part of a side: `right:1/3`, `left:4/5` (from the top or from the left).
- `data-style` solid, dashed, dotted; `data-heads` end, start, both, none; `data-colour` any `#rrggbb` (the head takes it too); `data-width` 5 as a rule, 8 for the main path;
  `data-round` the radius of the corners; `data-label` sets the words beside the line on the ground of the panel.
- **A straight arrow needs its two ports at the same height** (or one below the other). Lay the boxes out so, or take `right:1/5` and the like. Otherwise the line bends
  close to the box where it starts.
- A way of your own: write `d` yourself, from edge to edge, keep the marks, and add `fill="none" stroke="..." stroke-width="5" marker-end="url(#arrow)"` (`marker-start` for the
  other end). Round corners: `M100,200 H284 Q300,200 300,216 V400`. Dashed: `stroke-dasharray="14 10"`, dotted: `stroke-dasharray="3 9" stroke-linecap="round"`.
- Write the arrows last, so they lie on top. Two arrows into one side: two ports (`left:1/3`, `left:2/3`), or let them meet on purpose in one point.
- Several arrows that merge into one: draw each to the same port, or end them at a small `data-box` (a dot of 12 units) from which one arrow goes on.

## Fonts (only these; anything else is reported as replaced)

- `Inter`, `Source Sans 3`: 400, 500, 600, 700, italic 400.
- `Latin Modern Roman` (LaTeX's Computer Modern): 400, 700, both also italic.
- `Latin Modern Mono` (its typewriter face, for code and tokens): 400, 700, italic 400.
- `Latin Modern Math`, `STIX Two Math`: 400, all Greek letters and operators.

- Set the family once, on the `<svg>` element. **If the prompt asks for a serif font like Computer Modern, use Latin Modern** for every label; it has thin strokes: body at README.md section 6's body size, titles in 700, text colour `#1F2933` or darker, never light grey.
- Index: `x<tspan dy="12" font-size="S">t</tspan><tspan dy="-12"> + 1</tspan>`, where `S` is the ticks and single-letter size in README.md section 6; exponent with `dy="-16"`. Formulas in the text font or in a math font, variables in italic.
- The middle of a line of capitals lies 0.35 of the size above the baseline: for a box centre at y = 300 and size 42 write `y="315"`; for two lines with distance 50
  `y="290"` and `dy="50"`.
- `&` is `&amp;`, `<` is `&lt;`.

## Ready parts (put in for you, use them by name)

- Markers: `arrow` (takes the colour of its line and grows with its width: always at least 3.2 times as wide as the shaft, which ends under it; let the path itself run to the edge of the box).
- `<use href="#chip-blue" x="" y="" width="120" height="40"/>`: pills `chip-neutral|blue|teal|amber|purple`; cells 60 x 34 `token`, `token-blue`, `token-amber`; layers 180 x 34
  `slab-neutral|blue|teal|amber`. They have fixed colours: with colours given by the prompt, draw your own `<symbol>` in `<defs>` instead (an id of yours wins over ours).

## Draw the thing, not a box with its name

- tokens, a sequence: a row of cells with a gap of 8 to 14, one of them filled strongly.
- layers of a network: three to five slabs one above the other, or four rounded rectangles each shifted by (10, -10).
- tensor, feature map: three faces: front rectangle, top and side as parallelograms in two darker tints.
- matrix, attention: a grid of 5 x 5 cells with four steps of one colour; written by a short script.
- small network: two or three columns of circles joined by thin grey lines (under the circles).
- probabilities: five bars on one line, the chosen one in the strong colour.
- database, memory: a cylinder: rectangle with an ellipse above and an arc below.
- document, code: sheet with a folded corner, grey lines of uneven length; real code in Latin Modern Mono.
- decision: diamond `M cx,y1 L x2,cy L cx,y2 L x1,cy Z`; its text may use only the middle half of its width.
- zoom into a part: the part, two thin dashed lines from its corners to a larger panel, and the inside there.
- step numbers: filled circles of radius 22 with a white 600 digit (`data-skip` if the prompt has no numbers).

## Known traps

1. Texts are wider than you think: measure every label that fills more than two thirds of its box.
2. A box that is as large as its longest text looks cramped: 30 units of air on each side, 24 above and below.
3. Boxes placed by eye end up 3 units off. Decide the columns and rows first (x of each column, y of each row, one gap), then write numbers from them.
4. A box in the outline colour of another meaning confuses: one colour, one meaning.
5. White words on amber or light blue have too little contrast: take a darker fill or dark words.
6. In `<g transform>` the ports are still right, but your own numbers for `d` are those of the group: write arrows outside transformed groups.
7. A comment must not contain `--`.

## Example (invented subject; read its source): `tools/svg/examples/harbour/`

`figure.svg`, `plan.json`, `PROMPT.md`. Three panels with tint only, drawn data in the two sources, one focal box, straight arrows because the ports line up,
a fork of the decision, one dashed way back with a `d` of its own. 0 faults in the first render.
