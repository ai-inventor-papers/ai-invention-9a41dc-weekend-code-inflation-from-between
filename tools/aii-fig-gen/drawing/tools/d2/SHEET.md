# Tool set `graph`: you write what joins what, D2 finds the places

Main file: `src/figure.d2`, the language D2: boxes, boxes in boxes, arrows. A second file `src/parts.json` says what the boxes look like (a strip of tokens, a matrix, a drawing of your own) and
holds the shape of the picture. D2 places everything, our own parts are drawn into these places, and the arrows find their way. **You never write a coordinate.**

## Commands

- `fig plan`: checks `plan.json` against the prompt
- `fig look [FILE]`: draws only, no check (14 times); a FILE is a `figure.d2` too (put its `parts.json` beside it), so sketches cost little
- `fig render`: draws, checks, cuts out the dense panels (8 times)

A wrong name, a wrong field or a picture that doesn't fit stops the drawing with numbers and a proposal: read it, it is exact.

## The two files

`src/figure.d2`:

```
direction: right
grid-columns: 3

sense: (a) Sense {
  grid-columns: 1
  tide: Tide gauge
  wind: Wind mast
}
estimate: (b) Estimate {
  grid-columns: 1
  estimator: Storm estimator {
    direction: down
    mean -> trend -> score
    mean: Running mean
    trend: Trend of one hour
    score: Storm score
  }
}
decide: (c) Decide {
  direction: down
  test: Score above\nthe mark? {shape: diamond}
  horn: Sound horn {style.stroke: "#C2453D"}
  calm: Stay silent
  test -> horn: yes
  test -> calm: no
}
sense.tide -> estimate.estimator {style.stroke-width: 4}
sense.wind -> estimate.estimator {style.stroke-width: 4}
estimate.estimator -> decide.test {style.stroke-width: 4}
decide.horn -> estimate.estimator: every night {style.stroke-dash: 5}
```

`src/parts.json`:

```json
{
  "size": "16:9",
  "style": {"font": "Latin Modern Roman", "palette": "colorblind"},
  "parts": {
    "tide": {"part": "drawing", "file": "drawings/strip.svg", "body": "metres, one a minute", "frame": true, "tone": "blue"},
    "estimator": {"tone": "amber"},
    "score": {"tone": "amber", "strong": true}
  },
  "same": [["mean", "trend", "score"], ["horn", "calm"]],
  "around": [{"from": "horn", "to": "estimator", "edge": "below"}]
}
```

**Names.** The id of a box is its last name in D2 (`estimate.estimator` is `estimator`): the id in `plan.json`, in `parts` and in `same`. Each name only once in the whole figure; letters, digits,
`-` and `_`. Outside its own block a box is written with its whole way: `decide.horn`.

## Boxes in D2

- `a: Encoder`: a card with the title "Encoder"
- `a: Encoder\nblock`: the title on two lines
- `a: Encoder\n\n12 layers`: title "Encoder", below it the text "12 layers" (an empty line parts them; two labels in the plan)
- `a: (a) Read { ... }`: a panel with its title and with boxes inside; panels may stand in panels
- `{shape: diamond}`, `circle`, `text`, `document`, `cylinder`: decision, circle, words without a box, sheet, database
- `{style.stroke: "#DE8F05"}`: frame in that colour, light ground
- `{style.stroke-dash: 4}`: dashed frame
- `a: "" { style.opacity: 0; ... }`: a group you don't see: only for order

A label with `:`, `#`, `{`, `}`, `;`, `|`, `->` or a leading number of brackets stands in quotes: `a: "P(x | y): 0.4"`.

## Order: what stands where

- **The whole figure and every panel need one of two things.** `direction: right` or `down` with arrows inside: D2 puts them in layers along the arrows. Or `grid-columns: N` (or `grid-rows: N`): the
  boxes stand in N columns in the order you write them, whatever the arrows do.
- **Panels side by side: `grid-columns: 3` at the top**, `direction: down` inside each panel. Without the grid a chain of ten boxes with `direction: right` becomes far too wide for 16:9.
- `direction` counts only for the whole figure and for blocks that are cells of a grid. In a block that isn't one it follows the figure.
- Boxes with no arrow between them stand side by side: put them into a block with `grid-columns: 1` to get them one above the other.
- The order in which you write boxes and arrows is the order D2 prefers. If two arrows cross, change the order of the lines first.
- An arrow only for order, not drawn: `a -> b {style.opacity: 0}`.
- `grid-gap: 60` in a grid sets its gaps (left out: 40, at the top 80).
- `"engine": "dagre"` in `parts.json` takes the other placer: looser, often better for trees. Left out: `elk`.

## Arrows in D2

`a -> b`, `a <-> b`, `a -- b` (no heads); several in a row `a -> b -> c`; words `a -> b: yes`.

| Style | Meaning |
|---|---|
| `{style.stroke-width: 4}` | thick: the main path |
| `{style.stroke-dash: 5}` | dashed; `2` is dotted |
| `{style.stroke: "#029E73"}` | colour |

- Ends may be panels too. Several arrows at one side spread by themselves; lines keep off each other, off boxes and off titles.
- **Ways back and long ways round** go into a lane of their own at the edge of the picture: draw the arrow in `figure.d2` and add `"around": [{"from": "horn", "to": "estimator", "edge": "below"}]`
  (`above`, `below`, `left`, `right`) in `parts.json`. Between the two boxes and that edge nothing should stand. The label stands on the line.

## `parts.json`

- `size`: the shape the prompt asks for, as `W:H`; the long side is 2,048 units, one unit is one pixel
- `style`: `font`: `Inter`, `Source Sans 3`, `Latin Modern Roman` (LaTeX's Computer Modern: take it if the prompt asks for a serif font like that; code and tokens then stand in its typewriter face by themselves). `palette`: `quietBlue`, `warm`, `green`, `grey`, `colorblind` (#0173B2 blue, #029E73 teal, #DE8F05 amber, #CC78BC purple, #D55E00 red, frames #949494). `scale`: a fixed size of the texts; left out they are as large as they fit; text sizes follow the README.md section 6 table at the width named in the prompt (`print_width_in`, 5.5 in when none is named)
- `parts`: what a box is, by its name: the fields of the table below; without `part` the box stays what D2 says and only gets the fields. For panels only `title`, `tone`, `ground: "none"`
- `same`: lists of boxes that get the same width and height: **boxes of equal rank always**
- `legend`: `{"entries": [{"label": "data", "style": "solid"}, {"label": "reset", "style": "dashed"}]}`
- `around`: see above
- `grow`: `"none"`: boxes keep their size; left out, cards and drawings take up to 35 % of the spare room

`tone`: `neutral`, `blue`, `teal`, `amber`, `purple`, `red` or `"#rrggbb"`. `"strong": true` on a card or circle: full colour with white words, once or twice in a figure. One colour, one meaning.

### Parts

Words: `title` (semibold), `body` (regular); `\n` breaks a line, else lines break at 28 characters (`"wrap": 18` changes it). **One field is one label of the plan.** The label in `figure.d2` is the
title if you give none here; a box whose part has no title (a strip, a matrix) gets the empty label `""` in D2.

- `card`: `title`, `body`, `tone`, `strong`, `dashed`, `align: "left"`, `shape: "pill"` or `"plain"`, `min_w`, `min_h`
- `text`: `title`, `body`, `tone`, `align: "left"`, `title_px`, `body_px`: words without a box
- `chip`: `text`, `tone`: a small pill
- `badge`: `n` (number in a circle), `label`, `tone`
- `diamond`: `title`, `tone`, `wrap`: a decision; short words, break them by hand
- `circle`: `title` or `body` (a letter, `+`), `tone`, `strong`, `d`; without words a dot in which arrows meet
- `operator`: `op`: `plus`, `times`, `concat`, `softmax` or a word
- `token_strip`: `tokens` (list), `marked`, `masked` (lists of positions from 0), `tone`
- `layer_stack`: `title`, `body`, `n` (sheets behind each other), `repeat: true` (a sign "x n"), `tone`
- `tensor_slab`: `sizes`: three short words for width, height, depth; `tone`
- `matrix`: `values` (rows of numbers 0 to 1, drawn as tints), `rows`, `cols`, `markedRows`, `markedCols`, `markedCells` `[[row, col]]`, `title`, `tone`
- `small_network`: `layers` `[3, 4, 2]`, `tone`
- `bars`: `bars`: `[{"name": "8k", "value": 0.44, "text": "0.44", "tone": "blue", "group": "BPE"}]`, to scale; `base` value of the ground line, `height` 260, `bar_w` 84, `title`
- `plot`: `kind` `line`, `bar`, `distribution`, `heatmap`; `values`, `width` 260, `height` 150, `title`: the shape of a curve, without numbers
- `drawing`: **your own SVG**: `file` `"drawings/name.svg"` in `src/`, `title` above, `body` below, `frame: true`, `scale`, `tone`
- `database`, `document`: `title`, `body`, `tone`: a cylinder or a sheet beside the words
- `code_block`: `lines` (list; leading spaces stay), `title`, `tone`
- `bubble`, `note`: `title`, `text` or `body`, `tone`
- `equation`: `tex`, `caption`, `tone`: real fractions, sums, indices. Short formulas are better words in a `card` or `text`, so that the check reads them
- `brace`, `divider`: `side` and `label`; `orientation` or `label`

`token_strip`, `matrix`, `small_network`, `tensor_slab`, `plot`, `equation` stand without a frame; `"frame": true` gives them one.

**Your own drawings.** What the table doesn't have you draw yourself: `<svg viewBox="0 0 300 160">` in units of the figure (300 units are 300 pixels), with rects, paths, circles and `<text>` at the README.md section 6 size; no arrows between boxes in there. Words in it are checked like all others: `data-skip=""` only on ticks, numbers and single letters. Use it for everything the prompt
describes as a concrete thing: a strip with highlighted cells, a curve with a threshold, an axis with points, a table. This is what makes the figure look made for its paper.

## Draw the thing, not a box with its name

Tokens are a `token_strip`, a network is a `layer_stack` or `small_network`, probabilities are `bars`, attention is a `matrix`, a file is a `document`, a decision is a `diamond`. A figure of twelve
equal cards is the sign of a generated picture: let one box be the focus (larger, `strong`), let the inputs show what they are, keep captions as `text`.

## Known traps

1. "too wide" or "too high": change the grid (`grid-columns`), turn a panel's `direction`, break words by hand, or put two panels one above the other. Don't cut words of the prompt.
2. An arrow that would run past a whole panel to the next but one takes a long way round it: put the panels in another order, or name it in `around`.
3. A box you expected below stands beside: there is no arrow between the two. `grid-columns: 1`, or an arrow with `opacity: 0`.
4. Unequal boxes of the same kind look careless: `same`.
5. Two arrows from one point of a diamond share their first piece. If they have different colours, let them leave in different directions by placing one target below and one beside it.
6. A panel with little in it beside a full one: give it a larger drawing or larger bars (`height`, `scale`), or put two small panels into one group with `grid-columns: 1`.
7. A name used twice ("name x stands for two boxes"): rename one, also in the plan.
8. D2's own `near`, `icon`, `|md ... |`, `classes`, `width`, `height`, `tooltip` and `link` do nothing good here: the parts are measured and drawn by the kit.

## Example (invented subject; read its sources): `examples/harbour/`

`figure.d2`, `parts.json`, `drawings/*.svg`, `plan.json`, `PROMPT.md`, `figure.png`: three panels, own drawings in the two sources, a focal box, a decision with two answers, a dashed way back round
the outside; 0 faults in the first render.
