# Tool set `tikz`: you write TikZ (LuaLaTeX)

Main file: `src/figure.tex`, class `standalone`, package `paperfig` (house style, colours, arrows, drawn parts; read `tools/tikz/tex/paperfig.sty` once, it is short). TeX Live is complete for TikZ and maths,
there is no shell escape and no network. You may write a Python script of your own (`/usr/bin/python3`, standard library) that makes `src/figure.tex`; keep it in `src/` as well.

    \documentclass[tikz,border=0pt]{standalone}
    \usepackage{paperfig}            % Inter; [serif] = Latin Modern (LaTeX's Computer Modern); [source] = Source Sans 3
    \begin{document}
    \begin{paperpicture}{396}{223}   % width and height; nothing outside it
      ...
    \end{paperpicture}
    \end{document}

## Size

**1 unit = 1 pt of the printed figure**, origin at the lower left, y upwards. Long side 396: 16:9 = `{396}{222.75}`, 21:9 = `{396}{169.7}`, 3:2 = `{396}{264}`, 4:3 = `{396}{297}`, 1:1 = `{396}{396}`,
3:4 = `{297}{396}`. Text sizes follow README.md section 6 at the width named in the prompt (`print_width_in`, 5.5 in when none is named); `\paneltitle`, `\boxtitle` and `\body` name its panel title, box title and body tiers, and 7 pt only for ticks and single letters. Write lengths of options with `bp` (`minimum width=60bp`); a TeX `pt` is a little smaller.

## Commands

- `fig plan` — checks `plan.json` against the prompt.
- `fig look [FILE]` — draws only, no check (14 times).
- `fig render` — draws, checks, cuts out the dense panels (8 times).
- `measure --size 8.5 "words" "more words"` — width of texts in units before you draw; `--font "Latin Modern Roman"`, `--weight 700`, `--wrap 60` shows the line breaks.

LaTeX errors come back with their line; a source with errors does not count as a render.

## Marks the check reads (they come from the names)

- **Every node with a name is a box**, and the name is the id in `plan.json`: `\node[card] (encoder) at (60,120) {Encoder};`. Boxes lie in each other by position.
- **One `\node` is one label**, whatever its number of lines (`\\`). Two labels are two nodes. A text that is only a label gets no name: `\node[plain text] at (x,y) {words};`.
- `skip` on numbers and single letters inside a drawn part (ticks, cells, token ids). Never on words.
- `words` on words that you set beside an arrow yourself.
- `kind=part` on badges, tabs and insets that stick out of their box or lie over another on purpose.
- An arrow drawn with a plain `\draw[->]` is reported, since nobody knows its ends: use `\Arrow` or `\draw[flow={a}{b}]`.

## Looks

- `card` white with a border, `chip` pill, `choice` diamond, `drum` cylinder, `panel` ground without a border, `plain text`. Fonts: `font=\paneltitle`, `font=\boxtitle`, `\body` is the rule.
- `tone=blue|teal|amber|purple|red|grey` sets border and fill; the colours are `blueline`, `bluefill` and so on, texts `ink` and `muted`. **Colours given by the prompt:**
  `\tonecolors{ours}{0173B2}{E3F0F8}`, then `tone=ours`, `oursline`, `oursfill`.
- `\Panel[options]{id}(left,bottom)(right,top){title}`: ground and title in the corner; `[fill=white, draw=greyline, line width=.6bp]` for a frame; empty title possible.
- A card with a title and more in it: draw the empty `card` with `minimum width` and `minimum height`, then the title with `at ($(id.north west)+(6,-6)$)`, `anchor=north west`, `inner sep=0pt`.

## Arrows

    \Arrow{tide.east}{mean.west}
    \Arrow[way=-|-, words=tokens]{a.east}{b.west}
    \Arrow[dashed, draw=oursline, line width=1.6bp, via={(300,14) (200,14)}, words=every night]{horn.south}{mean.south}

- The two ends are box and side: `.east .west .north .south`, or a point of a side at another height: `b.west |- a.east` (**this makes a straight arrow between boxes at different heights**).
- `way`: `--` straight (the rule), `-|` or `|-` one bend, `-|-` or `|-|` two bends (`bend at=.5` says where), `curve={out=0,in=180}` one curve, `via={(x,y) (x,y)}` corners of your own.
  Nothing finds the way for you: look at each picture whether a line runs through a box or a word.
- `words=...` stand on the line in the colour of the ground: `on=white` or `on=bluefill` where the ground is not the panel's. `words at=0..1` moves them, `words leg=k` puts them on piece k of a way with `via`.
- `heads=end|start|both|none`, `dashed`, `dotted`, and any TikZ option (`draw=`, `line width=`). `from=id, to=id` when an end is a coordinate.
- Write the arrows last. Two arrows into one side: `($(b.west)+(0,5)$)` and `($(b.west)+(0,-5)$)` with `to=b`.

## Drawn parts (each is one box with the given id; x,y is its lower left corner)

- `\TokenStrip[tone=blue, cell=17, height=14, gap=2.5, strong=5]{id}(x,y){The,cat,sat}`: a row of cells, number `strong` filled strongly; its texts are skipped by the check, so if they are words of the
  prompt draw the cells as `\node`s of your own.
- `\Slabs[tone=teal, count=4, width=40, height=26, shift=4]{id}(x,y)`: layers of a network, one behind the other.
- `\Heat[tone=purple, cell=9]{id}(x,y){{.9,.2,.1},{.3,.8,.1}}`: matrix; here x,y is the **upper** left corner.

## Fonts

Inter, Source Sans 3 (`[source]`) and Latin Modern (`[serif]`), always with `\texttt` (Latin Modern Mono) for code and `$...$` for maths. **If the prompt asks for a serif font like Computer Modern, use
`[serif]`** and `\texttt{}` for code and tokens. No other families.

## Draw the thing, not a box with its name

- tokens, a sequence: `\TokenStrip`, or nodes in a `\foreach`.
- layers of a network: `\Slabs`, or three to five flat cards one above the other.
- tensor, feature map: front rectangle, top and side as parallelograms in two darker tints (`blueline!30!white`).
- matrix, attention: `\Heat` with invented values that look real (strong diagonal, falling off).
- small network: circles in two `\foreach`, thin grey lines under them.
- probabilities: five bars on one line, the chosen one in the strong colour.
- database, memory: `drum`.
- document, code: sheet with a folded corner, grey lines of uneven length; real code in `\texttt`.
- zoom into a part: thin dashed lines from its corners to a larger panel, and the inside there.
- step numbers: `\node[skip, circle, fill=blueline, text=white, inner sep=0pt, minimum size=11bp, font=\body\bfseries]`.

## Known traps

1. Decide columns and rows first (x of each column, y of each row, one gap) and compute positions from them; a `\foreach` keeps peers equal.
2. `minimum width` grows with a long text: measure labels that fill more than two thirds of their box. Give peers the same `minimum width` and `minimum height`.
3. `text width=60bp` breaks lines for you, but a long word sticks out: prefer `\\` where you want the break.
4. In text write `\_`, `\%`, `\&`, `\#`; a comma inside an option needs braces: `words={$K$, $V$}`.
5. A name must not hold a dot, comma or bracket.
6. `every node/.append style` in a `scope` also hits the words of arrows drawn in that scope: draw arrows outside.
7. White words on amber have too little contrast: `fill=amberline!85!black`.

## Example (invented subject; read its source): `tools/tikz/examples/harbour/`

`figure.tex`, `plan.json`, `PROMPT.md`, `figure.png`. Three panels, drawn data in the two sources, one focal box, straight arrows because the ends share a height, a fork of the decision, one dashed way back.
0 faults in the first render.
