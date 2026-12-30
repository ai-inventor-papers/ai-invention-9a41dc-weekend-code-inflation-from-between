# STYLE.md — what a figure of a leading conference looks like

Same guide for every tool set and run. **The figure's own prompt wins wherever it says otherwise.** Work in units of the 2,048 px long side. Text sizes come from the table in README.md section 6, at the printed width named in the prompt and at height if taller than wide. Geometry numbers below are in these units.

*README.md section 6 holds the text sizes and the full-panel rule; this guide points to them.*

## 1. Three tiers of text (no other tiers)

| Role | Size | Weight |
|---|---|---|
| Panel title | README.md section 6, bold | semibold 600 |
| Box title | README.md section 6, body | semibold 600 |
| Body / edge label | README.md section 6, body | regular 400 |

- Use exactly these three tiers (title, box title, body), and the README.md section 6 table for ticks and single letters; never flat single-size text, and never a size under README.md section 6's least.
- One sans family only (Inter or Source Sans 3), weights 400 and 600; sentence case; no rotated text; math set as math.
- Put at most about 28 characters per line inside a box; wrap only at word boundaries.

## 2. Colours

- At most 3 accents plus neutrals; **one colour means one thing** across the whole figure; never encode meaning by colour alone; contrast at least 4.5:1.
- Text `#1F2933`; secondary text `#52606D`; connectors `#5F6B7A`; panel ground `#F5F7FA`; boxes white.
- Fill/border pairs: blue `#E8F0FB`/`#3B6FB6`; teal `#E3F4F1`/`#1F7A6F`; amber `#FDF1DC`/`#B5731A`; purple `#F0EBF8`/`#7A5AA6`.
- Red `#FBEAEA`/`#C2453D` only for failure or loss. Strong marks from Okabe-Ito: `#0072B2 #E69F00 #009E73 #D55E00 #CC79A7 #56B4E9`.
- Palette discipline: light neutral canvas, low-saturation tinted washes, crisp white inner cards, 2–3 purposeful accents — never rainbow fills.

## 3. Grid, gaps, strokes, breathing room

- Snap to a 4 pt grid (= 21 px); peers share equal width, height and spacing; one reading direction; the main path is one straight line.
- Border 0.75 pt = 4 px; connector 1 pt = 5 px; main-path emphasis 1.6 pt = 8 px; arrowhead length 5 pt = 26 px.
- Corner radius one value, 3 pt = 16 px; an inner box has a smaller radius than the box around it.
- Padding inside a box 6 pt = 31 px; gap between boxes 12 pt = 62 px; gap between panels 18 pt = 93 px; arrow port clearance 1 pt = 5 px; visible arrow shaft at least 10 pt = 52 px.
- Balanced whitespace: fill each panel as README.md section 6 requires; no edge-to-edge cramming; at most about 7 groups per panel; group by space first, tint second, border last.
- Vary box form by role (panel, operation, data object); distinct container weights; keep gaps even.

## 4. Arrows

- One style in a figure; orthogonal or one gentle curve; at most 2 bends; rounded elbow corners; consistent stroke weight.
- Start and end on a box edge at a named port, not typed coordinates; never run through a box or a label; arrows must visibly meet both boxes.
- Solid = data flow; dashed = training or optional, and then include a legend. Labels sit beside the line on a ground-colour halo or pill backing, never sliced by the line; arrowheads compact (5 pt = 26 px) and never hidden under a box.
- Give the arrows names (box + side where they start and end); check every arrow by eye from start to end.

## 5. Parts, icons, variety

- Icons: one family, one stroke weight, one size, only where they add meaning; use the bundled icon library when an icon fits.
- Hybrid parts: at most about 6 per figure; parts never carry text, labels, arrows, structure or frames; a part is one centred subject on pure white with wide margin.
- One focal element gets the strongest colour; rest stays muted. Do not make everything equally loud.

## 6. Words — word for word

- Copy every label from the prompt character-for-character, verbatim; no paraphrase, abbreviation or synonym; quoted words in the prompt are labels.
- Invent no labels or boxes; only add an own word when essential (record it with a reason); best none. No title that repeats the caption; no watermark; no extra paragraphs where a drawing belongs.

## 7. What looks machine-made — and what to do about it

- Flat single-size text, uniform rectangles everywhere -> three tiers; vary box form; numbered step chips, stacked-layer silhouettes, badges, legend, icons.
- Default Mermaid/Graphviz chrome, CSS web cards, drop shadows, gradients, 3D, emoji -> own style: white cards, tinted panel washes, thin borders, no shadows/gradients/3D/emoji.
- Rainbow boxes or one loud colour everywhere -> 3 accents + neutrals, paired fills, one focal element strongest.
- Paragraphs describing a mechanism instead of drawing it -> draw the mechanism: token strip, tensor slab, matrix/heat cells, stack, tiny worked example.
- Cramped boxes, holes, edge-to-edge use, uneven gaps -> 12/18 pt gaps (62/93 px), equal peers, and panels filled as README.md section 6 requires.
- Text touching borders, labels cut at canvas edge, garbled glyphs -> 31 px padding, margin ≥ 18 pt from edge, embedded fonts only.

## 8. Check before finishing (common mistakes)

1. Text overflows or touches a border; label cut at canvas edge; glyph missing.
2. Arrowhead hidden under a box; arrow ends in empty space; two edges drawn as one; near-aligned edges off by 1–3 px.
3. Arrow through a box or label; label without halo/pill; arrows cross each other.
4. More than 3 text tiers; a size under README.md section 6's least; rainbow fills; shadow, gradient, 3D, emoji.
5. Invented box or word; wrong word; title repeating caption; panel too empty under README.md section 6.
6. Text overflow or touch borders, mechanism missing, missing legend for dashed arrows.

## 9. Two worked examples (invented subjects)

**Example A — two boxes, one arrow.** Box `"Sensor reading"` and box `"Filtered value"` in one row, both 420 × 126 px, 62 px apart, 16 px radius, 4 px `#3B6FB6` border, white fill; both labels in the box-title tier of README.md section 6, `#1F2933` semibold with 31 px padding. One arrow from the right port of the first to the left port of the second, 1 pt clearance, 5 px `#5F6B7A` shaft, 26 px arrowhead, no bends, no label; the panel follows README.md section 6's full-panel rule.

**Example B — two panels with a dashed legend.** Two panels 93 px apart on `#F5F7FA`, each filled as README.md section 6 requires; a solid arrow `"data"` joins their focal boxes, a dashed arrow `"retraining"` joins a separate box to the focal box, with one legend line `"dashed = retraining"`; one teal focal box `#E3F4F1`/`#1F7A6F` gets the strongest colour, the rest muted; one icon from one family at one size; panel titles, box titles and body as README.md section 6 sets them.
