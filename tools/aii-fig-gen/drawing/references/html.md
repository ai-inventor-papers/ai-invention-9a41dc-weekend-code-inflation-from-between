# Tool set `html`: you write HTML and CSS

Main file: `src/figure.html`, a fragment: one `<style>` and one `<div id="figure">`. Chromium lays it out (flex, grid, absolute), arrows between boxes are routed for you, formulas are set by KaTeX.
The house style `tools/html/lib/base.css` is put in before your styles (short, read it once; yours win). No network, no script of your own in the page; you may write a Python script
(`/usr/bin/python3`, standard library) that makes `src/figure.html`; keep it in `src/` as well.

    <style>
      #figure { height: 1152px; padding: 16px; display: grid; grid-template-columns: 1fr 1fr; column-gap: 78px; }
    </style>
    <div id="figure" class="serif">
      <div class="panel" data-box="encoder"> <div class="title">(a) Encoder</div> ... </div>
      <x-arrow from="tokens" to="mixer" ports="right,left"></x-arrow>
    </div>

## Size

`#figure` is always **2048 px** wide; you set the height, then one px is one pixel of the source picture and all numbers in STYLE.md hold as they are: 16:9 = `1152px`, 21:9 = `878px`, 3:2 = `1365px`,
4:3 = `1536px`, 1:1 = `2048px`. Text sizes follow README.md section 6 at the width named in the prompt (`print_width_in`, 5.5 in when none is named); 7 pt only for ticks and single letters. What sticks out of `#figure` is cut off.

## Commands

- `fig plan` — checks `plan.json` against the prompt.
- `fig look [FILE]` — draws only, no check (14 times).
- `fig render` — draws, checks, cuts out the dense panels (8 times).
- `measure --size 44 "words" "more words"` — width of texts before you draw; `--font "Latin Modern Roman"`, `--weight 700`, `--wrap 300` shows the line breaks.

## Marks the check reads

- `data-box="encoder"` on every box, panel and drawn part that is in `plan.json`; the id is the id there. Its size is that of the element.
- **One element with text in it is one label**, whatever its number of lines (`<br>`, `<b>`, `<i>`, `<sub>` and formulas belong to it). Two labels are two elements.
- `data-skip` on numbers and single letters inside a drawn part (ticks, cells, token ids). Never on words: words in there are reported.
- `data-kind="part"` on badges, tabs and insets that stick out of their box or lie over another on purpose.
- `data-role="arrow"` on words that you set beside an arrow yourself.
- Bars, marks and thresholds that stand for numbers: put `data-value="0.7"` on their `data-box`; inside
  their group put `data-scale="0:120,1:420"` (value:y place, two or more pairs), or `data-scale-x="0:100,1:500"` for x.
  Their height, length or place is checked against the scale, within 1.5 units; a number beside a bar without `data-value` is a look.

## Looks (classes)

- Boxes: `panel` (ground), `card` (white, border), `chip` (pill), `choice` (diamond), `drum` (cylinder), `step` (round number). `tint` fills a box lightly, `strong` makes it the focal one.
- Tones: `blue teal amber purple red grey`. **Colours given by the prompt:** a class of your own, `.ours { --line: #0173B2; --fill: #E3F0F8; }`, then `class="card ours tint"`.
- Texts: `title` (panel title), `box-title` (box title), body, `muted`; sizes from README.md section 6 at the printed width named in the prompt, `code` or `mono` for code and tokens, `nowrap`.
- Arrangement: `row`, `col`, `grid`, `center`, `between`, `grow`. The gaps are yours: `style="gap:28px"`.
- `card` and `panel` are the frame of absolute children (`position:absolute; left; top; width; height`). Fixed heights for peers, so that ports share a height.

## Arrows

    <x-arrow from="tide" to="mean" ports="right,left"></x-arrow>
    <x-arrow from="mean" to="store" ports="bottom,top:1/3" style="dashed" colour="#0173B2" width="8" label="hourly"></x-arrow>

- Direct children of `#figure`, written last, always with the closing tag. `from` and `to` are `data-box` names.
- Ports: `left`, `right`, `top`, `bottom`, or a part of a side: `right:1/3`, `left:4/5` (from the top or from the left). `style` solid, dashed, dotted; `heads` end, start, both, none;
  `colour` a tone or `#rrggbb`; `width` 5 as a rule, 8 for the main path; `label` sets the words beside the line.
- **A straight arrow needs its two ports at the same height** (or one below the other). Lay the boxes out so, or take `right:1/5` and the like. Otherwise the line bends.
- The way round other boxes is found for you. A way of your own: `d="M100,200 H284 V400"` in px of the figure, from edge to edge; then set the words yourself with `data-role="arrow"`.
- Two arrows into one side: two ports (`left:1/3`, `left:2/3`), or let them meet on purpose in one point.

## Drawn parts

- `<div class="tokens" data-box="ids"><span>The</span><span class="on">cat</span></div>`: a row of cells, `on` filled strongly. `data-skip` on the row if it holds only numbers.
- `<x-heat class="blue" data-box="att" rows=".9 .2 .1; .3 .8 .1" cell="44" gap="4"></x-heat>`: matrix, values from 0 to 1.
- `<x-slabs class="purple" data-box="layers" n="4" w="220" h="140" shift="18"></x-slabs>`: layers one behind the other.
- `<x-bars class="amber" data-box="probs" values=".1 .7 .2" on="2" w="200" h="110"></x-bars>`: bars on one line, `on` is the strong one (counted from 1).
- Everything else as inline `<svg width="480" height="80">...</svg>`: curves, networks, icons, small plots, tensors. Colours there with `var(--line)` or `#rrggbb`.

## Fonts

Inter (the rule), Source Sans 3, Latin Modern Roman and Latin Modern Mono. **If the prompt asks for a serif font like Computer Modern, write `<div id="figure" class="serif">`** and `<code>` for code and
tokens. Formulas between `\(` and `\)`: `Input \(x_t \in \mathbb{R}^d\)`; a dollar sign is just a dollar sign. No other families.

## Draw the thing, not a box with its name

- tokens, a sequence: `tokens`, one cell `on`.
- layers of a network: `x-slabs`, or three to five flat cards in a `col`.
- tensor, feature map: svg: front rectangle, top and side as parallelograms in two darker tints.
- matrix, attention: `x-heat` with invented values that look real (strong diagonal, falling off).
- small network: svg: two or three columns of circles, thin grey lines under them.
- probabilities: `x-bars`.
- a curve, a signal: svg `<polyline>` with a thin axis line, no numbers the prompt does not give.
- database, memory: `drum`.
- document, code: card with a folded corner, grey lines of uneven length; real code in `<code>`.
- zoom into a part: thin dashed svg lines from its corners to a larger panel, and the inside there.

## Known traps

1. Decide columns and rows first (`grid-template-columns`, one gap) and write each size once in `<style>`; peers share one class.
2. Text that is too long makes a flex box grow or break: measure labels that fill more than two thirds of their box, and put `<br>` where you want the break.
3. In a `grid` or `row`, a child needs `min-width: 0` (class `grow` has it), otherwise a long word widens its column.
4. `gap` in a `col` with a fixed height leaves the rest empty at the bottom: `between`, or let one child `grow`.
5. An absolute child is measured from the nearest `panel` or `card`, not from the figure.
6. `&` is `&amp;`, `<` is `&lt;`. Empty custom elements need their closing tag.
7. White words on amber have too little contrast: `amber strong` is already darker; with a colour of your own take a darker shade.

## Example (invented subject; read its source): `tools/html/examples/harbour/`

`figure.html`, `plan.json`, `PROMPT.md`, `figure.png`. Three panels, drawn data in the two sources, one focal box, straight arrows because the ends share a height, a fork of the decision, one dashed way back.
0 faults in the first render.
