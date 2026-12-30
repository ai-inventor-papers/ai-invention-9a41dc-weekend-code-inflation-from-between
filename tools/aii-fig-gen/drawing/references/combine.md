# Combining tools, changing attempts and handing over

The tool cannot draw a part well: draw that part with another tool as a piece. The same weakness survives two repairs, or the whole looks plain or machine-made: start a second attempt with another tool, put both side by side with `fig compare`, keep the better one, or bring the best parts of both together. Judge the attempts like a stranger: only the prompt and the pictures, first at print size, then large. Choice of tools is free at every point.

## Pieces

A piece is its own folder `src/pieces/NAME/` with one main source, drawn by that source's own tool:

- `figure.svg`, `figure.html`, `figure.tex`, `figure.d2`, `figure.json` or `figure.yaml` (the sheet of that tool).
- a ready picture `picture.svg`, `picture.pdf` or `picture.png`, for example a picture that belongs to the figure.

`fig piece NAME` draws `src/pieces/NAME/` with that file's tool, for looking and for use.

Put a piece into another figure in one line:

- in SVG: `<g data-piece="NAME" data-x=".." data-y=".." data-width=".."></g>`
- in HTML: `<div data-piece="NAME" style="width:..;height:.."></div>`

`fig look` and `fig render` draw the changed pieces first, put them in as vector (a `.png` stays a pixel picture), then draw the whole. A piece's ids, fonts and styles never touch the rest of the figure; its scene is moved and scaled to its place and joined with the scene of the figure, with its ids as `NAME/id`. So `figcheck` sees every word, box and arrow of the piece: in `plan.json` a piece's word stands in its joined box id, `NAME/id`, and an arrow of the figure can end at a box of a piece.

A ready `picture.svg` or `picture.pdf` gives its text to the check; `picture.png` has no words. A pixel picture needs at least as many pixels as the place it fills in the 4K figure; otherwise `figcheck` reports the fault `blurred: <name> has 1024 px for 1800 px`.

## Attempts

- `fig new NAME` puts the present source and its renders aside as an attempt with a name and starts an empty `src/`, with 8 renders of its own; at most 3 attempts in all.
- `fig compare` puts the best render of every attempt side by side in one picture; read it at print size first and then large, with only the prompt and the pictures.
- Keep the better attempt for the hand-over; or bring the best parts of both together by putting the preferred part or piece from one attempt into the source of the attempt you keep, then rendering it again.

## Last look and done

With 0 faults on the attempt you keep, look like a stranger who has only the prompt. Write `eye.md` (at least 40 words): what you still see at full size and print width, and the two or three things that make the picture look machine-made, and what you will improve. Improve them, render once more, look again, then `fig done`. `fig done` ends the run with the attempt given, else the one with the fewest faults; it accepts with 0 faults (or when no render is left) and needs `eye.md` written before the last render. If `eye.md` is newer than the last render and renders are left, it asks you to improve, render once more, look, then call `fig done` again.

The hand-over is:

- `out/figure.pdf` — vector, with all fonts embedded as CID TrueType, for the paper; Chromium writes text that carries an SVG stroke as Type 3 glyph outlines instead.
- `out/figure.png` — 4K, 3840 pixels on its long side.
- `out/source/` — the source files.
- `out/result.json` — `{"chosen": attempt, "why": one sentence, "attempts": [{"name", "tools": [main tool and tools of the pieces], "renders", "faults", "looks"}], "size": [w, h], "faults": [...], "eye": the text of eye.md}`. The tools come from the sources, not from the model's word.

Every other attempt stays beside it as `out/other/<attempt>/` with its own png, pdf and source. `fig done --to FOLDER --name NAME` writes them as well under that folder as `FOLDER/NAME.png`, `FOLDER/NAME.pdf` and `FOLDER/NAME-source/`.
