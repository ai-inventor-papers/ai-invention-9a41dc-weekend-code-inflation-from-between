---
name: aii-fig-gen/drawing
description: "Draws concept figures, architecture and pipeline diagrams, method figures and covers in 4K: Opus 5.6 at low effort draws them alone. Use when a figure must be DRAWN (no dataset behind it), with only Bash, Read, Write and Edit. Triggers: concept figure, figure_type='concept', cover image, image generation or editing, sunburst, nano banana, method figure, architecture diagram, pipeline diagram, flow chart. For a person's rounds (never a run's agent): image variants, 6 variants of the cover figure, another round, refine my picks, regenerate with feedback. NOT for: charts of numbers (aii-fig-gen/charts), slides (amg-diagrams), LaTeX tables (aii-fig-gen/latex)."
metadata:
  category: writing-and-figures
---

# aii-fig-gen/drawing: a 4K figure drawn by Opus at low effort

Read `references/style.md` and the sheet of the tool you use first. The figure's own prompt wins wherever it says otherwise. Where the prompt contradicts itself, its paragraph on the style of the whole paper (fonts, colours) wins over its words for this one figure, and your report names the choice. A font that is not here is replaced by the nearest one: Inter for a sans-serif, Latin Modern for a serif. The rules in section 6 below win over any smaller text size or emptier panel named in a sheet or style.md.

## 1. Who draws it and what counts

**Opus 5.6 at low effort draws every figure, alone, with all the tools of this skill.** No design plan is written first, by it or by anyone else, and no other model draws or plans. This holds in every project.

- **You are that Opus:** work in one session without subagents, with only Bash, Read, Write and Edit, as the sections below say. One goal: the best-looking figure in which every word and every arrow is right.
- **You are anyone else** (another model, or Opus at another effort): don't draw. Make the work folder with `PROMPT.md` (section 2) and start one agent of the type `opus56-low` for each figure, all side by side, with this brief: "Draw one figure. PROMPT.md in <work folder> is the whole order, word for word. Read <this folder>/README.md first and follow it. Work only in the work folder. Your last act is `fig done`. Report the path of out/figure.png, the renders and looks used, and what held you up." Then look at `out/figure.png` yourself.

Why low: on six figures that Opus drew at both efforts, a blind judge gave low effort 9.0 of 10 and high effort 9.1 on average, too close to call.

## 2. Setup

Run `scripts/setup.sh` once from this skill folder. It fetches Chromium headless shell, node, npm packages, fonts, icons, D2, the TeX packages and Python packages from official releases, pinned by version and sha256, into `${AMG_LLM_TO_IMAGE_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/amg-llm-to-image}/<version>`, side by side, and does nothing when all is there. It ends with `SETUP READY <folder>` or one line `SETUP FAILED <part>: <reason>`; `LICENCES.md` names every part.

- `scripts/setup.sh --list` prints every package with version, size and sha256, the TeX packages by name.
- `scripts/setup.sh --check` draws one small picture with each tool in a temporary folder and prints one line per tool (`svg ok`, ...), in under a minute, code 1 when one fails.
- If Chromium and TeX already exist, set `AMG_LLM_TO_IMAGE_CHROMIUM` and `AMG_LLM_TO_IMAGE_TEX` to their paths before setup; setup leaves those two out.
- When setup is complete, programs work offline and write only inside `FIG_WORK` and the temporary folder.

Then make a work folder with `PROMPT.md` (the prompt word for word, its size and shape), and set `FIG_WORK` to it. The commands live in this skill's `scripts/` folder: put it on PATH or call `scripts/fig` by its path. The tool is learned from the main source in `src/`: `figure.svg`, `figure.html`, `figure.tex`, `figure.d2`, `figure.json`, `figure.yaml`, or a piece's main file in `src/pieces/NAME/`.

## 3. The tools

A starting point and not a rule; the choice is free at every point. Measured on eight figures, one run each, all without a mistake; the first three differ by less than chance:

- **SVG** — 9.5 of 10. Start here when nothing speaks for another: exact geometry, bars to scale, brackets, forks. `references/svg.md`.
- **TikZ** — 9.4 of 10. Formulas, grids, many aligned cells, or when the paper needs LaTeX code. `references/tikz.md`.
- **HTML and CSS** — 9.4 of 10. Much text, tables, cards, even rows. `references/html.md`.
- **kit** — 9.1 of 10. Ready parts of machine learning (token strips, layer stacks, matrices, small networks). `references/kit.md`.
- **D2** — 9.1 of 10. Many boxes and links whose order is the problem; mostly as a sketch that is then redrawn. `references/d2.md`.

There is no image model in this skill: people, houses, animals and covers are drawn from shapes too.

## 4. The way

**a. List the words and arrows.** `plan.json` is no design, only the list the check compares the picture with. Write it first: the printed width in inches named in the prompt as `print_width_in` (5.5 when none is named), the reading direction, the panels, every label copied letter by letter from the prompt with the box it stands in, every arrow with from, to, style, heads and words, the colours and what they stand for, and `own_words` only when a word is essential (with a reason; best none). Ids of the list are the ids in the picture; without panels, `panels` is an empty list. `fig plan` until it shows no fault.

    {"reading": "left to right", "print_width_in": 5.5, "panels": [{"id": "p1", "title": "..." or null, "holds": ["encoder", "decoder"]}],
     "labels": [{"text": "...", "in": "encoder"}], "arrows": [{"from": "encoder", "to": "decoder", "style": "solid|dashed|dotted", "heads": "end|start|both|none",
     "label": "..." or null}], "colours": [{"colour": "#2f6fbd", "for": "..."}], "own_words": [{"text": "...", "why": "..."}]}

**b. Picture idea, before any layout.** For every box and panel decide what can be drawn there instead of a box with words: a strip, a matrix, a curve, a small plot, a device, a tiny worked example with the prompt's own values. A drawn picture of something the prompt names is wanted; a new claim, number or label is not (section 6).

**c. Layout attempts.** Sketch two or three rough layouts that differ in their picture idea, not only in the tool; draw each with `fig look FILE` and look at it; choose one and say why.

**d. Build panel by panel.** The source lies in `src/`; the sheet of your tool names the main file. Draw one panel, `fig look`, look, correct; then put the whole together. Arrows name the box and the side where they start and end, never typed coordinates where the tool allows it.

**e. First get it right.** `fig render` draws, checks and cuts out the dense panels: one draft and at most 7 repairs, leaving at least 2 of the 8 renders for the beauty rounds below. Read `view.png` (the whole picture, 2048 on the long side), `print.png` (the print size) and every cut; look at the whole first. Follow each arrow with your eyes from start to end: does it visibly join the right two boxes without running through something else? Write down what is wrong, with its place, also what the check does not see: cramped boxes, ugly line breaks, uneven gaps, holes, blank areas, nearly aligned things. Repair all of it in one go, locally; do not draw everything anew. A repair with more faults than the best render is taken back by itself. Stop repairs when the check shows no fault.

**f. Then make it beautiful.** At least two rounds only for looks, with the question "what looks machine-made, empty, thin or generic here?"; keep at least 2 renders for this. A round that breaks a word or an arrow is taken back. Fix all of it at once locally, render, then read the whole, print size and cuts again; a round that adds faults is taken back by render. The last look in section 7 counts as one of these beauty rounds.

## 5. When to change or combine

- The tool cannot draw a part well: draw that part with another tool as a piece (see `references/combine.md`).
- The same weakness survives two repairs, or the whole looks plain or machine-made: start a second attempt with another tool (`fig new NAME`), put both side by side with `fig compare`, keep the better one, or bring the best parts of both together.
- Judge the attempts like a stranger: only the prompt and the pictures, first at print size, then large.

## 6. Rules

These rules win where a sheet or style.md names another size or emptier panel.

Text size is points against units of the picture 2,048 on its long side, at the printed width named in the prompt (`print_width_in`, 5.5 in when none is named):

| Points | Units at 3.3 in | Units at 5.5 in | Units at 6.5 in |
|---|---|---|
| 10 | 86.2 | 51.7 | 43.8 |
| 9 | 77.6 | 46.5 | 39.4 |
| 8.5 | 73.3 | 44.0 | 37.2 |
| 8 | 69.0 | 41.4 | 35.0 |
| 7 | 60.3 | 36.2 | 30.6 |

- 4K always: `figure.png` is exactly 3840 pixels on its long side (16:9 = 3840 x 2160), drawn at that size by render, never enlarged from a smaller picture; there is no option for a smaller final picture.
- Smallest text 8 pt (7 pt only for ticks and single letters); box titles and body 8.5 to 9 pt; panel titles at least 10 pt and bold; but the text size never costs something that should be drawn.
- Full panels: `fig render` names as a `look` every panel whose blank places add up to 45% or more; fill them with larger parts and larger text or give the panel less room and the others more, never with content, words or ornaments the prompt does not ask for.
- Draw the thing, not a box with its name: where the prompt describes something that can be seen (a strip, a small plot, a table, example tokens, a word cut into pieces, a threshold on an axis), draw exactly that with the values and words the prompt gives, at a size at which it can be read; a new claim, number or label is not wanted; plain boxes only for steps with no shape of their own.
- No word that is not in the prompt: copy every label character-for-character from the prompt (quoted words in the prompt are labels); an essential added word goes in `own_words` with a reason, best none.

## 7. The last look

With 0 faults, look at the figure like a stranger who has only the prompt. Write `eye.md` (at least 40 words): what you still see at full size and print width, and the two or three things that make the picture look machine-made, and what you will improve. Improve them, render once more, look again; then `fig done`. This last look counts as a beauty round. `fig done` ends the run: it accepts with 0 faults (or when no render is left) and `eye.md` written before the last render; it ends with the attempt given, else the one with fewest faults. Hand over `out/figure.pdf` (for the paper) and `out/figure.png` (4K); `out/source/` and `out/result.json` stay beside them.

## Commands

Run them from this skill's `scripts/` folder, for example `scripts/fig plan`.

- `fig plan` — checks `plan.json` against the prompt; no fault means it is right.
- `fig look [FILE]` — draws only, no check; FILE replaces src/'s existing main source of the same kind (pieces stay in src/); a sketch (`figure.json` or `figure.d2`) needs src/'s main source of that kind first; at most 14 looks.
- `fig piece NAME` — draws `src/pieces/NAME/` (its own `figure.svg`, `.html`, `.tex`, `.d2`, `.json` or `.yaml`, or a ready `picture.svg`, `.pdf` or `.png`) with that file's tool, for looking and for use.
- `fig render` — draws the changed pieces first, puts them in as vector (a `.png` stays pixel), then draws and checks the whole, cuts the dense panels, and writes `figure.png` (4K), `view.png`, `print.png`, `figure.pdf` and `scene.json`; at most 8 renders per attempt.
- `fig new NAME` — puts the present source and its renders aside as an attempt with a name and starts an empty `src/` with 8 renders of its own; at most 3 attempts in all.
- `fig compare` — puts the best render of every attempt side by side in one picture.
- `fig status` — shows the attempts, renders used, best render and its faults, and renders and looks left.
- `fig done` — ends with the attempt given, else the one with fewest faults; accepts only with 0 faults (or when no render is left) and `eye.md` written before the last render; writes `out/figure.png`, `out/figure.pdf`, `out/source/` and `out/result.json`; `--to FOLDER --name NAME` also writes `FOLDER/NAME.png`, `FOLDER/NAME.pdf` and `FOLDER/NAME-source/`; every other attempt stays as `out/other/<attempt>/` with its own png, pdf and source.
