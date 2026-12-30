# Tool set `kit`: you describe the figure, the kit places and draws it

Main file: `src/figure.json` (or `src/figure.yaml` with the same fields). You write which parts there are and how they stand together (rows, columns, panels) and which arrows
join them. The kit measures every text, computes all sizes and places, spreads the room, and finds the way of every arrow. **You never write a coordinate.**

## Commands

- `fig plan` — checks `plan.json` against the prompt.
- `fig look [FILE]` — draws only, no check (14 times); a FILE is a copy of src/'s main figure source of the same kind (json or yaml); keep its drawings and parts in `src/`, so sketches cost little.
- `fig render` — draws, checks, cuts out the dense panels (8 times).

A wrong field, a part that doesn't fit or an arrow without room stops the drawing with file, line, numbers and a proposal: read it, it is exact.

## The form

```json
{
  "size": "16:9",
  "style": {"font": "Latin Modern Roman", "palette": "colorblind"},
  "root": {"id": "all", "row": [
    {"id": "sense", "panel": {"title": "(a) Sense"}, "column": [
      {"id": "tide", "part": "card", "title": "Tide gauge", "body": "every 5 min", "tone": "blue"},
      {"id": "wind", "part": "drawing", "file": "drawings/gusts.svg", "title": "Wind mast"}]},
    {"id": "decide", "panel": {"title": "(b) Decide", "tone": "amber"}, "column": [
      {"id": "test", "part": "diamond", "title": "Above\nthe mark?"},
      {"id": "answers", "row": [
        {"id": "horn", "part": "card", "title": "Sound horn", "tone": "red", "strong": true},
        {"id": "calm", "part": "card", "title": "Stay silent"}]}]}]},
  "arrows": [
    {"from": "tide.right", "to": "test.left", "weight": "main"},
    {"from": "test.bottom", "to": "horn.top", "label": "yes"},
    {"from": "horn.bottom", "to": "wind.bottom", "style": "dashed", "label": "every night", "via": "below"}],
  "legend": {"entries": [{"label": "data", "style": "solid"}, {"label": "reset", "style": "dashed"}]}
}
```

- `size`: the shape the prompt asks for, as `W:H`. The long side is 2,048 units; one unit is one pixel. Text sizes follow the README.md section 6 table at the width named in the prompt (`print_width_in`, 5.5 in when none is named); other numbers in STYLE.md hold as they are.
- Every node has an `id`: the id in `plan.json`. A node is a **part** (`"part": "card"`) or a **group** (`row`, `column`, `grid` with `cols`, `stack`: a list of nodes).
- A group is invisible unless it has `"panel": {"title": "...", "tone": "blue", "ground": "none"}` (all three may be left out: `"panel": true`). Panels may stand in panels.

### Group fields

- `gap`: least distance between the children (50; between panels 60).
- `align`: `start`, `center`, `end`, `stretch` across the direction of the group. Left out: groups and panels fill, boxes stay centred and grow a little.
- `same`: `"width"` or `"height"`: all children as wide or as tall as the largest. **For boxes of equal rank in a column always `"same": "width"`**.
- `grow`: left out: spare room goes into gaps, boxes (at most 35 % more) and panels by itself. `true`: the children share all of it. `"id"` or `["id", ...]`: only these. `"none"`: only the gaps.

### Style fields

`font`: `Inter`, `Source Sans 3`, `Latin Modern Roman` (LaTeX's Computer Modern: take it if the prompt asks for a serif font like that; tokens and code then stand in its typewriter
face by themselves). `palette`: `quietBlue`, `warm`, `green`, `grey`, `colorblind` (#0173B2 blue, #029E73 teal, #DE8F05 amber, #CC78BC purple, #D55E00 red, frames #949494).
**The texts are drawn as large as they fit** (up to 1.35 times the body text size in README.md section 6); `"scale": 1.1` fixes the factor. If you need larger texts, use fewer words a line, not less room.

### Colours

`tone` on a part or panel: `neutral`, `blue`, `teal`, `amber`, `purple`, `red`, or any `"#rrggbb"`: the frame in that colour, the ground in a light tint. `"strong": true` on a card or
circle fills it with the full colour and sets white words: one or two in a figure, for what matters most. One colour, one meaning.

## Arrows

- `from`, `to`: `id.side` with `right`, `left`, `top`, `bottom`. Several arrows on one side are spread by themselves, and facing ends are put on one line when they can be; a place of
  your own: `encoder.right@1/3` (from the top or from the left). At a diamond and a circle every arrow ends at the point.
- `style` solid, dashed, dotted; `heads` end, start, both, none; `weight` `main` (thick, the main path) or `side`; `label` words beside the line; `colour` a tone or `"#rrggbb"`.
- **Ways back and long ways round: `"via": "below"`** (or `above`, `left`, `right`): the arrow runs in a lane of its own at that edge of the smallest group that holds both boxes, with its
  label on the line. Leave and arrive at that side (`horn.bottom`, `wind.bottom`), from boxes with nothing between them and that edge.
- An arrow to a panel is an arrow to its id. An arrow from a box deep in one panel to a box deep in another is fine when nothing stands between them on that height.
- Three things that merge: a `circle` without words is a dot in which arrows meet.

## Parts

Words: `title` (semibold), `body` (regular). `\n` breaks a line by hand, else lines break at 28 characters (`"wrap": 18` changes it). **One field is one label of the plan.**

- `card`: `title`, `body`, `tone`, `strong`, `dashed`, `align: "left"`, `shape: "pill"` or `"plain"`, `min_w`, `min_h`.
- `text`: `title`, `body`, `tone` (colour of the title), `align: "left"`, `title_px`, `body_px`: words without a box, for captions and row names.
- `chip`: `text`, `tone`: a small pill.
- `badge`: `n` (number in a circle), `label`, `tone`.
- `diamond`: `title`, `tone`, `wrap`: a decision; short words, break them by hand.
- `circle`: `title` or `body` (a letter, `+`, a short word), `tone`, `strong`, `d`; without words a dot.
- `operator`: `op`: `plus`, `times`, `concat`, `softmax` or a word.
- `token_strip`: `tokens` (list), `marked`, `masked` (lists of positions from 0), `tone`.
- `layer_stack`: `title`, `body`, `n` (sheets behind each other), `repeat: true` (a sign "x n"), `tone`.
- `tensor_slab`: `sizes`: three short words for width, height, depth; `tone`.
- `matrix`: `values` (rows of numbers 0 to 1, drawn as tints), `rows`, `cols`, `markedRows`, `markedCols`, `markedCells` `[[row, col]]`, `title`, `tone`.
- `small_network`: `layers` `[3, 4, 2]`, `tone`.
- `bars`: `bars`: `[{"name": "8k", "value": 0.44, "text": "0.44", "tone": "blue", "group": "BPE"}]`, drawn to scale; `base` value of the ground line, `height` 260, `bar_w` 84, `title`.
- `plot`: `kind` `line`, `bar`, `distribution`, `heatmap`; `values`, `width` 260, `height` 150, `title`: the shape of a curve, without numbers.
- `drawing`: **your own SVG**: `file` `"drawings/name.svg"` in `src/`, `title` above, `body` below, `frame: true`, `scale`, `tone`.
- `database`, `document`: `title`, `body`, `tone`: a cylinder or a sheet beside the words.
- `code_block`: `lines` (list; leading spaces stay), `title`, `tone`.
- `bubble`, `note`: `title`, `text` or `body`, `tone`.
- `equation`: `tex`, `caption`, `tone`: real fractions, sums, indices. Short formulas are better words in a `card` or `text`, so that the check reads them.
- `brace`: `side` `over`, `under`, `left`, `right`, `label`.
- `divider`: `orientation` `horizontal` or `vertical`; or `label`.

`token_strip`, `matrix`, `small_network`, `tensor_slab`, `plot`, `equation` stand without a frame; `"frame": true` gives them one.

**Your own drawings.** What the list doesn't have you draw yourself: `<svg viewBox="0 0 300 160">` in units of the figure (300 units are 300 pixels), with rects, paths, circles and `<text>` at the README.md section 6 size; no arrows between boxes in there. Words in it are checked like all others: `data-skip=""` only on ticks, numbers and single letters. Use it for everything the prompt
describes as a concrete thing: a strip with highlighted cells, a curve with a threshold, an axis with points, a table. This is what makes the figure look made for its paper.

**More**: `"inset": [{"node": {...}, "into": "panel-id", "corner": "bottom-right"}]` puts a small group into the corner of a panel; `"align": ["a", "b"]` puts the centres of boxes in different
panels on one height; `"zoom": [{"from": "a.right", "to": "b.left", "style": "dashed"}]` joins a part with its enlarged view.

## Draw the thing, not a box with its name

Tokens are a `token_strip`, a network is a `layer_stack` or `small_network`, probabilities are `bars`, attention is a `matrix`, a file is a `document`, a decision is a `diamond`. A figure of twelve equal
cards is the sign of a generated picture: let one box be the focus (larger, `strong`), let the inputs show what they are, keep captions as `text`.

## Known traps

1. "needs 2,227 of 2,012 units wide": too much in one row. Break words by hand, put two boxes one above the other, or make a `grid` with `cols`. Don't cut words of the prompt.
2. A panel with little in it beside a full one: give it a larger drawing or larger bars (`height`, `scale`), or put it below another one (`column` of panels) instead of leaving a hole.
3. Boxes side by side with unequal heights look careless: `"same": "height"`, or `"align": "stretch"`.
4. An arrow that bends right before its target: the two boxes don't stand on one height. `"align": ["a", "b"]`, or leave at another side.
5. An arrow into a panel from above runs through the title of the panel: end it at the panel (`memory.top`) or come from the side.
6. A label on an arrow makes the gap between two neighbours wider by itself; write it short.
7. A row of panels is as tall as the picture: for a wide figure with little height take the shape from the prompt, not a taller one.

## Examples (invented subjects; read their sources): `tools/kit/examples/`

`harbour/` (`figure.json`, `drawings/*.svg`, `plan.json`, `PROMPT.md`, `figure.png`): three panels, own drawings in the two sources, a focal box, a decision with two answers, a dashed way back
with `via`; 0 faults in the first render. `gallery/` (`figure.json`, `figure.png`): every part once, in Latin Modern with the palette `colorblind`.
