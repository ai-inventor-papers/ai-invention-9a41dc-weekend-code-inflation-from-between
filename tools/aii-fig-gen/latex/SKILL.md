---
name: aii-fig-gen/latex
description: "Ready LaTeX elements for a paper, as code and never as a picture: tables (main results with the best value marked, grouped data sets, ablation, mean and spread, significance notes, shaded grid, turned, over several pages), algorithms, code listings, theorems and equations, boxes, TikZ diagrams, page layouts, appendix forms. Prints a template to fill in, and checks the filled one on a real paper page: margin, 7 pt type, caption and label, packages. Use whenever a .tex needs a table, algorithm, theorem, box or small exact diagram. Triggers: LaTeX table, booktabs, siunitx, longtable, sidewaystable, tabularx, algorithm, listing, tcolorbox, TikZ, notation table, checklist. NOT for: charts of numbers (aii-fig-gen/charts), drawn figures (aii-fig-gen/drawing), assembling and compiling the paper (aii-paper-to-latex), Word or Excel tables (amg-meta-computer-use)."
metadata:
  category: writing-and-figures
---

# LaTeX elements: tables, algorithms, boxes, diagrams

Each element is one file, `templates/<group>/<id>.tex`: the piece that goes into the paper, with a
comment head that says when to take it and what to fill in. The words inside a template say what
belongs in their place.

## Use it

```bash
SKILL_DIR="$(git rev-parse --show-toplevel 2>/dev/null || echo /ai-inventor)/.claude/skills/aii-fig-gen/latex"
G="$SKILL_DIR/scripts/latex_gen.py"

python "$G" --list                              # every element; * = most papers need it
mkdir -p tables
python "$G" --example tab-main > tables/main.tex  # copy, then fill in
python "$G" --preamble tab-main > pre.tex       # what the paper's preamble needs for it
python "$G" --check tables/main.tex --png main.png
python "$G" --check paper.tex                   # the same checks on the whole paper
```

1. Pick by the question the reader has, not by looks. No element where a sentence does the job.
2. Replace every word of the template. `--check` refuses words that were left standing.
3. Paste the lines of `--preamble` (name all elements of the paper in one call) after the paper's
   own `\usepackage` lines, once.
4. Run `--check`, look at the picture, then put the element where the text first speaks of it.

`--frame springer` checks inside the Springer Nature class, `--frame all` in both setups of
`aii-paper-to-latex`.

## What `--check` refuses

- LaTeX errors, and packages the agents' TeX does not have
- `minted`, `wrapfig`, `subfig`, `pgfplots`; vertical and double rules
- anything beyond the margin, or taller than the page
- type under 7 pt (small indices in formulas are fine), `\resizebox`, `\scalebox`
- a table of more than 7 columns
- a float without a caption, a caption without its `\label` right after it, a caption over 80 words
- the template's own words, and `\picturehere`, the stand-in for a picture

## Which table

Most papers need only these:

| The reader asks                              | Element         |
|----------------------------------------------|-----------------|
| Who wins, on several measures?               | `tab-main`      |
| Does the order hold on every data set?       | `tab-groups`    |
| Is the difference larger than the spread?    | `tab-spread`    |
| What is each part of the method worth?       | `tab-ablation`  |
| What are the data, and how many?             | `tab-data`      |
| What did earlier work leave open?            | `tab-related`   |

These are for one special case each:

| The reader asks                              | Element         |
|----------------------------------------------|-----------------|
| How do many rows differ, kind by kind?       | `tab-rows`      |
| Who is ahead, seen as bars and numbers?      | `tab-bars`      |
| Which pair of two choices works best?        | `tab-shaded`    |
| What do two settings do, one at a time?      | `tab-pair`      |
| What does the model fit say, how surely?     | `tab-notes`     |
| How was the experiment run?                  | `tab-setup`     |
| Which few settings change the result?        | `tab-settings`  |
| Who took part?                               | `tab-people`    |
| What does a right or wrong answer look like? | `tab-examples`  |
| Where is each question answered?             | `tab-findings`  |
| How do ideas or cases differ, in words?      | `tab-text`      |
| What are the numbers behind this curve?      | `tab-beside`    |
| Where is every single result?                | `tab-long`      |
| How do the studies compare, in many words?   | `tab-wide`      |

More than three data sets: `tab-rows`, not `tab-groups`. A pattern without exact numbers: a chart of
`aii-fig-gen/charts`. All settings: `app-settings`.

## The other elements

| Kind                                         | Ids start with  |
|----------------------------------------------|-----------------|
| Algorithms, code, Lean                       | `alg` `code` `lean` |
| Equations, theorems, proofs, notation        | `eq` `thm` `proof`  |
| Boxes: finding, prompt, example, dialogue    | `box`           |
| Diagrams with exact words                    | `dia`           |
| Pictures and tables arranged on the page     | `lay`           |
| Appendix: checklist, data, prompts, settings | `app`           |

Most papers need only `alg-main`, `code-short`, `eq-parts`, `eq-notation`, `thm-proof`,
`box-prompt`, `box-example`, `dia-steps`, `lay-grid` and `app-settings`.

Steps in a line: `dia-steps`; side by side: `dia-branches`; in a circle: `dia-loop`; yes or no
questions: `dia-decision`; messages between parties: `dia-messages`. One picture alone needs no
`lay` element.

## House rules for tables

- Rules above, below and under the head only; no vertical lines, no grid.
- Numbers align at the point (`S` columns), with the same digits in a column; the unit stands once,
  in the head, by `\elunit`.
- Bold is for the best value. The tint (`\elmark`) is for one row: yours, or the chosen setting.
- Colour has one meaning each: blue is yours, green a gain, amber a loss, and a gain or loss also
  carries its sign. In `tab-shaded` the shade is the value.
- An arrow in the head says which way is better.
- State what the spread is: two standard deviations unless the paper says otherwise.
- Under a table of results, `\elscope` says which data and how many runs the numbers cover.
- A missing value is `{--}` in an `S` column, and the scope note says why it is missing.
- Digits enough to show the difference that counts: 0.8712 against 0.8718, not 0.87 twice.
- Names longer than about 25 characters: `P{2.9cm}` in place of `l`, so that they wrap, and `\addlinespace`
  between the rows.

## Commands of the preamble

| Command                          | What it sets                    |
|----------------------------------|---------------------------------|
| `\elunit{ms}`                    | the unit in a head, grey        |
| `\elgroup{4}{words}`             | a heading; first column `@{}l`  |
| `\elmark`                        | the tint, first in the row      |
| `\elyes` `\elno` `\elpart`       | tick, cross, partly             |
| `\elgain{+7.5}` `\elloss{-2.4}`  | a better, a worse difference    |
| `\elrange{0}{88.3}`              | the span of bars and shades     |
| `\elbar{71.4}`                   | your bar; `[elRest]` for others |
| `\elheat{71.4}`                  | a number on its shade           |
| `\elgood{words}` `\elbad{words}` | right and wrong words           |
| `\elnote{a}`                     | a mark that `\elscope` explains |
| `\elscope{words}`                | the note, as wide as the table  |

Columns: `S` for numbers, `Y` wraps, `Z` wraps and centres, `R` wraps flush right, `P{3cm}` has a
fixed width. `Y`, `Z` and `R` need `tabularx`.

## Adding an element

One file in the group's folder. Its head carries `Name`, `Group`, `Tier` (`core` or `special`),
`Use`, `Fill in`, `Preamble`
(`base`, or a family's part `preamble-<part>.tex`) and `Packages`. Its text says what belongs there.
It must pass `--example <id> --frame all`.
