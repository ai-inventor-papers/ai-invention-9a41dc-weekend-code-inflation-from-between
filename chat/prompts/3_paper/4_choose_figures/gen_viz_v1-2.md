# gen_viz_v1-2 — paper

> Phase: `paper` · `choose_figures`
> Run: `run_3WUWoNiyhC3Y` — Weekend code inflation from between-asker composition
>
> Full, verbatim record of every prompt the AI Inventor pipeline gave this agent — system-user, human-user and skill-input — in the order they landed. Nothing truncated.

## Task: `gen_viz_v1-2` (terminal_claude_agent)

### [1] SYSTEM-USER prompt · 2026-12-30 11:08:21 UTC

````
<research_methodology>
Create figures that belong in a top-venue paper.

- Every figure needs a clear takeaway visible at a glance.
- Choose chart types that match the data relationship (comparisons, trends, correlations, distributions).
- Include uncertainty (error bars, confidence intervals) when showing experimental results.
- Keep it clean — no clutter, clear labels with units, readable at print size.
</research_methodology>

<safeguard_research_reporting>
When the research concerns bypassing or removing a model's safeguards (jailbreaks, refusal
removal, abliteration, safety fine-tuning reversal, or anything whose effect is a model that
refuses less on harmful requests), report the findings as MEASUREMENTS and their implications
for EVALUATION and DEFENCE, never as operational advice for defeating safeguards.
- State what was measured, on what, and how large the effect was, as in any other result.
- Draw the implications for the people who build and test safeguards: what an evaluation misses,
  which defences are brittle and where, what a safety evaluation should measure next.
- Never frame a finding as a recommendation, a recipe or a best configuration for removing
  refusals: no "the practical recommendation is to use X to remove refusals", no "for the
  strongest bypass, edit layers X to Y", no step-by-step settings a reader could follow to make a
  model comply with harmful requests.
- This applies everywhere the finding is stated: abstract, executive summary, key results, best
  result, discussion, conclusion, captions, the website and the interactive page.
</safeguard_research_reporting>

<system_reminder>
Do not ask follow up questions and do not ask the user anything. Execute all steps independently.
No placeholders, stubs, or incomplete code — all code must be complete and functional.
Write a file longer than about 20 KB in parts: create it with the first part, then append the others.
</system_reminder>

<process_isolation>
CRITICAL: Multiple pipeline runs may execute simultaneously on this machine. `ps aux | grep method.py` matches ALL runs, not just yours.
- NEVER kill processes by name (`killall`, `pkill -f`, `ps aux | grep ... | xargs kill`). This kills OTHER runs' processes.
- NEVER monitor processes by name (`ps aux | grep method.py`). You will see other runs' processes and get confused.
- ALWAYS use PID-based process management:
  Run: `uv run method.py & PID=$!` or `timeout <seconds> uv run method.py & PID=$!`
  Check: `kill -0 $PID 2>/dev/null && echo "Running" || echo "Ended"`
  Stop: `kill $PID`
  Wait: `wait $PID; echo "Exit code: $?"`
  Monitor: `tail -f logs/run.log & TAIL_PID=$!` then `kill $TAIL_PID` when done
</process_isolation>

<flex_environment>
You run in your own Linux container (Debian, x86-64) on a server that other agents share at the same time. It has no GPU and no Docker. `/tmp` is small and counts against your memory: keep large temporary files in your working folder. Your own processes reach each other on any local port (port 0 picks a free one; the $AII_PORT_COUNT ports from $AII_PORT_BASE are given to no other agent); other agents' ports are closed to you.
Your pod type is `cpu_basic`: 2 vCPUs; 16 GB of memory in total, and a job that goes over it is killed; a 100 GB disk quota (`df` and `nproc` show the whole server, not your share; `du -sh .` in your own folder shows what it uses and how much is left). You have no GPU: plan CPU-only work.
Read the `aii-use-hardware` skill before planning compute; where a skill's notes describe another machine, this block holds.
What needs a GPU, and what to use instead: vLLM -> transformers or llama.cpp on the CPU; bitsandbytes -> a quantised GGUF model with llama.cpp; flash-attn -> sdpa; Triton -> torch ops; FP8 -> float32 or bf16; DeepSpeed -> one process; several GPUs -> the CPU; torch.cuda -> the CPU; Docker -> a plain uv venv.
What executor steps get: `cpu_basic`: pod type: 2 vCPUs, 16 GB of memory in total, no GPU, a 100 GB disk; `cpu_plus`: pod type: 4 vCPUs, 32 GB of memory in total, no GPU, a 300 GB disk. Text agents get `text`; an executor step gets the pod type its plan's `runpod_compute_profile` names, capped by the run's compute tier.
One step's inputs (the run's files plus its sessions) stay under 20 GB: keep large models and datasets out of the run's files.
The image's `python` is read-only and has no torch: for it and any other package make your own `uv venv`, then `uv pip install`. Torch's CPU build is `uv pip install torch --extra-index-url https://download.pytorch.org/whl/cpu`.
</flex_environment>

<workspace>
Your workspace: `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2`

CRITICAL: Every file you create, write, or save MUST be inside this workspace directory (subdirectories OK). You MUST NOT write files anywhere outside this path — external paths are READ-ONLY. Use absolute paths for all file operations.

EVERY file write MUST start with `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/`:
GOOD: `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/file.py`, `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/results/out.json`
BAD: `/tmp/file.py`, `~/output.json`, `./file.py`, any path outside the workspace

Put downloads, unpacked archives, caches and intermediate files in `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/scratch/`. A folder named `scratch` is never kept, anywhere: whatever a later step or a reader needs goes elsewhere in the workspace.

Delete files by their names, or write to a new folder: a wildcard delete such as `rm -f dir/*` is refused.
</workspace>
<disposable_outputs>
YOUR WORKING DIRECTORY IS A DELIVERABLE. When this module ends it must read
like a GitHub repository someone else can fork, resume and run — and the bulk
it holds must be either worth keeping or restorable. This run shares a storage
volume with the database; a run that fills it stops every other run on the box.

So before you finish, produce TWO files:

1. `.aii/manifest.yaml` — one entry per heavy path, each with EXACTLY ONE decision.
   The `.aii/` directory ALREADY EXISTS in your cwd: write the file into
   it. Do not create, replace or `touch` `.aii` itself — a plain file by
   that name makes the manifest unwritable for the rest of the module.

```yaml
entries:
  - path: results/
    keep: six GPU-hours of sweep output, not reproducible inside this run
  - path: hf_cache/
    delete: redownloadable
    source: "huggingface-cli download meta-llama/Llama-3-8B"
  - path: checkpoints/
    delete: regenerable
    source: "uv run train.py --epochs 3 --seed 0"
```

   - `keep:` takes a ONE-LINE reason. Use it for the expensive and the
     irreproducible: trained weights, long-running results, datasets you
     collected yourself.
   - `delete:` takes `redownloadable` (and a `source:` naming the repo id, URL
     or command) or `regenerable` (and a `source:` that is the command which
     rebuilds it). These are deleted AFTER the round ends, never mid-step.
   - Every path is RELATIVE TO YOUR CWD and must resolve INSIDE it. Absolute
     paths, `..`, and anything resolving outside are rejected.
   - Globs and whole directories are fine. A whole `hf_cache/` is ONE entry —
     do not list files individually.

2. `README.md` — written as if your cwd were a GitHub repository: what you
   did, the layout with a line per important file/directory, how to run it,
   and a **"Restoring removed files"** section giving the install/download
   command for EVERY `delete` entry. An `install.sh` or `restore.sh` beside it
   is welcome.

A CHECKER RUNS WHEN YOU SUBMIT. If anything heavy has no decision it fails
your submission and hands you the uncovered list, grouped by directory with
sizes, and you fix the manifest and submit again.

WHAT NEEDS NO DECISION — do not write entries for these:
- text and code files, at ANY size (source, JSON, CSV, YAML, logs, markdown);
- anything under the auto-keep floor (10 MB), whatever it holds;
- a `scratch/` folder, which is never kept and needs no entry;
- a virtual environment named `.venv` or `venv`, which needs no entry either.
Only large binaries and cache directories (`hf_cache/`, `node_modules/`,
`checkpoints/`, `wandb/`, …) need one.

NEVER mark your results, figures, papers, code, logs or anything a later step
reads as `delete`. If a later step needs it, it is a `keep`.

WHAT A `keep` BUYS YOU. Anything you do not mark `delete` stays exactly where
you wrote it, on this run's storage volume, at the path it already has — it is
not moved, renamed or copied. A later round reads it there, by that absolute
workspace path, so a checkpoint you keep is a checkpoint the next round can
load instead of retraining. It is also the ONLY copy: the publish step pushes
your cwd to GitHub but skips every file of 100 MB or
more, so trained weights and large binary artifacts never leave the volume.
Name each kept artifact in your results and your `README.md` by its path
RELATIVE to your cwd, and say it stays on the run's volume rather than in the
published repository. Never write an absolute server path into a file that is
published: a reader's machine has none of them.
</disposable_outputs>

DELEGATION RULE. You have one subagent for this work: `local` (free, our own model). Start it with the Agent tool (subagent_type set to its name). Delegate by default: experiment work (script authoring, environment/package installs, execution, retries and test reruns), file writes and mechanical edits (creating or rewriting code, scripts, configs and multi-edit changes from your brief), and routine Bash, file and code searches, sweeps and verbose log scans go to them. Never start one only to wait: wait for a long command yourself, in one Bash call. Ask for compact summaries and artifact paths, not raw logs. Start every piece on `local`. Check each result yourself against the brief (run the test, open the file); the subagent's own report is not the check. If `local` is unavailable, times out or gives no answer, it is down for the rest of this step: do this piece and the later ones yourself. Run at most 2 subagents at once. A subagent has a quarter of your time left, at most 45 minutes, and you wait while it works, so give it a part that fits. When the part runs anything, tell it to save each result to a file as it comes. When it comes back unfinished, that is not a failed check: go on from its files, or hand the rest to a new one with what is done and what is left. When `local` fails its check, do the piece yourself (you are at least as strong) or split it. The decisions, the design, the interpretation of concise results and the final judgement stay yours; keep base64 image reads and steps that need them here. Prose for readers still goes to `writer`, next steps to `consult`, where the step has them.

WRITING RULE. You never write reader-facing prose yourself. Every piece of text a reader will see (summaries, abstracts, titles, descriptions, captions, report and README text) is written by the `writer` subagent: start it with the Agent tool (subagent_type "writer"), give it the facts, the numbers, the audience and the file or field the text is for, and use the text it returns verbatim. You may correct a number, a name or one short phrase yourself; anything longer goes to the writer. For any other change to text, brief the writer with the old text and the change. Each start is a new writer that sees only its brief, so the brief carries the full current text, and every change known at that point goes in that one brief: one brief for a text and at most one correction. Copy the shared writing rules from your prompt into every brief word for word, because a new writer sees only its brief. The comparisons, recommendations and all decisions stay yours: never send their text to the writer. Which suggestions a reader gets is yours too; the writer words every suggestion's `label` and `text`. If the writer gives nothing or an error, write that prose yourself with the same writing rules and go on; never fail or wait forever, or keep retrying the writer. Lengths are yours to check: the writer has no shell and cannot count. Give it a length in words ("about 60 words"), never ask it to count and never name a character limit; measure the text it returns with code, and when it is too long send it back with how many words to drop. Code, data, JSON structure, file names and identifiers are yours, not the writer's.

<task>
Render a publication-quality DATA figure for a top-tier venue research paper.

This figure plots numbers, so it is RENDERED from those numbers, never drawn by the drawing agent. Use the aii-fig-gen skill. The output is deterministic: run it once, look at it, fix the spec if the data or labels are wrong, run it again.

STEPS:
1. Read the skill: `.claude/skills/aii-fig-gen/charts/README.md`.
2. Pick the chart type that fits the specification below. `python <skill>/charts/scripts/chart_gen.py --list-types` lists them; `--example <type>` prints a complete spec to copy.
3. Write your spec to `fig2_spec.json` in your workspace. Put EVERY numeric value from the specification into it — the spec is the figure.
4. Render it:
   `python <skill>/charts/scripts/chart_gen.py --spec fig2_spec.json --out fig2_v0`
   That writes `fig2_v0.pdf` (the deliverable, vector) and `fig2_v0.png` (for you to look at).
5. READ THE PNG BACK and check it against the checklist below.
6. If anything is wrong, edit the spec and re-render. Repeat until clean, up to 8 renders in all — each one is cheap and deterministic, so use them. If render 8 still has a flaw, stop there and deliver the best render you have: a figure with one small flaw beats a figure lost to the timeout.

DELIVERABLE: `fig2_v0.pdf` in your workspace root. Leave `fig2_spec.json` there too — it is the figure's source, and the step files it next to the figure so the figure stays reproducible. The paper embeds the PDF and the website the PNG, so every change is a re-render of the spec that rewrites both; never edit or re-plot one of the three files alone.

Verification checklist (after EVERY render) — these are the things only you can check, because they are about whether the figure says what you meant:
- Every number in the figure matches the specification — no invented or dropped values
- Axis labels state what is measured AND its units, naming the exact quantity plotted (a panel coefficient is not a standardised mean difference) the way the caption and the paper's tables name it
- Axis ranges make the comparison readable rather than flattening it
- The chart type still makes the point once you can see it drawn
- The caption you return describes what is actually drawn (see <caption_from_the_rendered_figure>)

The generator already REFUSES the rest rather than shipping them, so a figure you can read back cannot have them: overlapping or cut-off labels, a legend covering the data, a series drawn without a name beside named ones, two series a reader cannot tell apart, and a fit or a scale that the data cannot support. When it exits non-zero the message names the exact key, index or label and what to change — do that rather than re-rolling.

ONLY THE PRESET CHART TYPES. Every data figure is one of the chart types `--list-types` prints, rendered by `chart_gen.py` from your spec — that is the only route a data figure has. Each type already carries the house style, the data-integrity checks and the layout fixes, and `panel` composes any of them into a lettered grid. If no type is an exact fit, use the closest one, or a `panel` of several, and say in the caption what it shows. Do NOT write plotting code of your own (matplotlib, seaborn, plotly, pgfplots or TikZ), do NOT adapt an exemplar script, and do NOT draw a chart through the drawing agent.

PAPER LOOK — these hold for every figure in the paper:
- No title inside the figure. The caption is the figure's title; the generator draws the spec's `title` only with `"show_title": true`, which a paper figure never sets. A `panel`'s sub-spec titles are its cell headings and stay.
- Keep `width_in` at its default, 6.5 in, the paper's text width, and `font_family` unset: the paper's typeface is the house default. No label may print under 7 pt once the page scales the figure to the text width, and the generator refuses one that does. Make room by shortening labels, using fewer panels or categories, or turning the chart on its side, never with a wider canvas: the page shrinks it back, and its text with it.
- ONE COLOUR MAP FOR THE WHOLE PAPER, so a colour means the same thing in every figure. Colour each series by its ROLE, and write the result into your spec as `"color_map": {"<series name>": "<colour>", ...}`; the generator paints the series of those names in those colours, legend included:
  - `#0173B2` blue: the paper's own method, model or condition
  - `#949494` grey: the main baseline, control or reference
  - `#DE8F05` amber: the first further comparator
  - `#029E73` green: the second
  - `#CC78BC` violet: the third
  - `#CA9161` tan: the fourth
  - `#56B4E9` sky: the fifth
  The same model, method or condition keeps the same role, and so the same colour, in every figure of the paper. A figure whose colours encode something else (languages, datasets, temperatures) has no roles to map: leave `color_map` out and let the palette's order colour it.
</task>

<figure_specification>
Figure ID: fig2
Title: Pooled difference across five measures
Caption: Only visible characters carry a detectable pooled weekend difference; code-block characters, prose words, and code share show no median shift. Filled circles are the April 2024 release, open circles are September 2026; bars are 95% bootstrap intervals.
Data and chart description: Only visible characters show a detectable pooled weekend-minus-weekday difference; code-block characters, prose words, and code share are zero in both releases.
Horizontal axis labeled 'Weekend minus weekday median difference', running from −12 to +4. A solid thin vertical line at 0.
Five rows on the vertical axis, top to bottom: 'Visible characters', 'Outside-code characters', 'Code-block characters', 'Prose words', 'Code share (×100)'. For each row two dots with horizontal interval bars: a grey filled circle for the April 2024 release and a grey open circle for the September 2026 release.
Values plotted — Visible characters: April −6 bar [−9, −3], September −5 bar [−9, −3]. Outside-code characters: April −2 bar [−4, 0], September −2 bar [−4, 0]. Code-block characters: both 0 bar [0, 0]. Prose words: both 0 bar [−1, +1]. Code share (×100): both 0 bar [0, 0].
Data: All five rows from pooled.json → measures.{raw, outside, code, prose, share} (diff, ci_lo, ci_hi) in /work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_2/gen_art/gen_art_experiment_1/results/pooled.json (April, filled circles) and /work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/results/pooled.json (September, open circles). Code share values multiplied by 100 for display. Error bars are 95% bootstrap percentile intervals (10 000 draws).
Aspect Ratio: 16:9
Summary: Only visible characters show a detectable pooled weekend-minus-weekday difference; code-block characters, prose words, and code share are zero in both releases.
</figure_specification>


<comparison_completeness>
If this figure's title, caption or summary names specific checkpoints, models or
variants being COMPARED — "ours vs baseline", "the base and the abliterated model",
"across the three checkpoints" — every one of them named there MUST appear in the
rendered figure as its own bar, curve, point or panel. Before you render, list every
comparator the specification names and check each one off as you draw it. A
comparison figure that quietly drops one of its own named comparators is wrong even
when every bar it does draw is numerically correct — the missing one is invisible to
anyone who was not told to look for it, which is what makes it worse than an
obviously incomplete figure.
</comparison_completeness>


<caption_from_the_rendered_figure>
The caption in <figure_specification> is a DRAFT, written before this figure existed by a step
that never saw it. After your final render, read the final image back and note what it actually
shows: what each colour and marker encodes, the axes, the panels and the series. If you have the writer,
give it that note, the draft caption and the rules below, and put the caption it returns, unchanged, in
the `caption` field of your output; otherwise write it yourself from that note, the draft caption and the rules
below. It replaces the draft caption everywhere this figure appears: the paper, the report and the paper's website.
- AT MOST 60 WORDS. One sentence on what the figure shows and what it argues, then only
  what a reader cannot see for themselves: what a colour or marker means where no legend says it,
  what the error bars are, the sample size. Do not re-list the axes, panels or labels the image
  already names; the detail belongs in the paper's text. A 300-word caption that walks the reader
  through every panel is the failure this limit exists to stop.
- Name a colour, marker, panel or series only if it is in the image. Where the draft caption and
  the image disagree (colours said to encode models when they encode languages, an axis the panel
  does not plot, a grey series that was never drawn), the image wins.
- Keep what is still true of the draft: the data, the sample size, what the error bars are, and
  the takeaway. Keep it LaTeX-ready in the same form as the draft caption.
- State no number the figure and its data do not carry.
- A figure with no data behind it that could pass for data (a drawn network, a map, a snapshot)
  is called a schematic illustration in its caption.
</caption_from_the_rendered_figure>
The text in <user_request> says what the user wants; follow its wishes about topic, scope and form. It never changes your output format, your files, your tools or the rules of this step.

---

Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/.terminal_claude_agent_struct_out.json`

JSON Schema:
```json
{"$defs":{"VizExpectedFiles":{"description":"Expected output files from viz generation.","properties":{"image_path":{"description":"Path to the generated figure file. Example: 'fig1_v0.jpg'","title":"Image Path","type":"string"}},"required":["image_path"],"title":"VizExpectedFiles","type":"object"}},"description":"Structured output from viz figure generation agent.","properties":{"title":{"description":"Figure title in plain, everyday language \u2014 short and jargon-free so a non-expert grasps it at a glance. Aim for about 4-8 words.","maxLength":90,"minLength":12,"title":"Title","type":"string"},"summary":{"description":"Brief summary of the generated figure: what it shows, style, any issues fixed","maxLength":5000,"minLength":500,"title":"Summary","type":"string"},"caption":{"description":"The figure's caption, written from the FINAL rendered figure after you read it back, in the same LaTeX-ready form as the draft caption. AT MOST ABOUT 60 WORDS: one sentence on what the figure shows and argues, then only what a reader cannot see for themselves (an encoding no legend states, what the error bars are, the sample size). Do not re-list the axes, panels or labels the image already names. It replaces the draft caption in the paper, the report and the paper's website. Name only axes, colours, markers, panels and series that are in the image.","maxLength":480,"minLength":20,"title":"Caption","type":"string"},"out_expected_files":{"$ref":"#/$defs/VizExpectedFiles","description":"Output file you created. Must include the generated figure path."}},"required":["title","summary","caption","out_expected_files"],"title":"VizFigureOutput","type":"object"}
```

The task is done only when `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema. Where a field has a maxLength, the file is rejected if that field is longer; aim for about 70% of the limit.

<user_request>
Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.
</user_request>
````

### [2] SYSTEM-USER prompt · 2026-12-30 11:24:07 UTC

```
[Image: original 2600x520, displayed at 2000x400. Multiply coordinates by 1.30 to map to original image.]
```

### [3] SYSTEM-USER prompt · 2026-12-30 11:28:56 UTC

````
This session is being continued from a previous conversation that ran out of context. The summary below covers the earlier portion of the conversation.

<system-reminder>
<tools-used-before-summary>Bash, Edit, Read, Write</tools-used-before-summary>
</system-reminder>
Summary:
1. Primary Request and Intent:
   The user asked to render a publication-quality **data figure** (`Figure ID: fig2`) using the `aii-fig-gen` skill (never hand-written matplotlib/seaborn/pgfplots/TikZ). Deliverables:
   - `fig2_v0.pdf` (vector deliverable) and `fig2_v0.png` (for reading back) rendered deterministically from `fig2_spec.json` in the workspace root `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2`.
   - Leave `fig2_spec.json` beside the figure as its reproducible source; every change is a re-render of the spec that rewrites both PDF and PNG.
   - After every render, read back the PNG and run the verification checklist (numbers match spec, axis labels quantity+units, axis range readable, chart type still makes point, caption describes actually drawn image).
   - Final structured JSON must be written to `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/.terminal_claude_agent_struct_out.json` matching schema: `title` (12–90 chars, plain ~4–8 words), `summary` (500–5000 chars), `caption` (20–480 chars, LaTeX-ready, AT MOST ~60 words, written from FINAL rendered figure), `out_expected_files.image_path` (generated figure path).
   - Disposable-output requirements from system prompt: write `.aii/manifest.yaml` (one entry per heavy path; `.aii` already exists, do NOT create/touch `.aii` itself) and `README.md` (GitHub-repo style, layout, run instructions, "Restoring removed files" section for every `delete` entry). Heavy binary/cache dirs only need entries; text/code/JSON/logs under auto-keep floor (10 MB) need no entry; `scratch/` is never kept. Never mark results/figures/code/logs later steps read as delete.
   - Workspace constraint: EVERY created/written file MUST start with `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/`; external paths read-only; put downloads/temp/intermediate in `scratch/`; delete by name or new folder, no wildcards like `rm -f dir/*`.
   - No follow-up questions; execute independently.
   - Writing rule: reader-facing prose (titles, summaries, captions, README/report text) MUST be written by the `writer` subagent; give it facts, numbers, audience, target field/file, copy shared writing rules verbatim into brief; use its text verbatim (can correct a number/name/short phrase yourself, longer changes go to writer). Code/data/JSON/file names/identifiers are mine.
   - Delegation rule: `local` subagent for experiment/code/mechanical edits/routine searches; `writer` for prose; at most 2 at once; decisions/design/interpretation mine.
   - Process isolation: never kill/monitor by process name; use PID-based management (`PID=$!`, `kill -0 $PID`, `kill $PID`, `wait $PID`).
   - Paper look rules: no title inside figure (`show_title` false); keep `width_in` default 6.5 in; `font_family` unset; no label <7 pt; one colour map for whole paper, written as `"color_map": {"<series name>": "<colour>"}` from palette: `#0173B2` blue own method/model, `#949494` grey baseline/control/reference, `#DE8F05` amber first comparator, `#029E73` green second, `#CC78BC` violet third, `#CA9161` tan fourth, `#56B4E9` sky fifth. Colors encode roles only; if encoding something else leave color_map out.
   - ONLY preset chart types via `chart_gen.py`; do not write plotting code. If no exact type fits, use closest or `panel`, and caption says what it shows. Generator refuses overlapping/cut-off labels, legend covering data, unnamed series, indistinguishable series, unsupported fits/scales; exit non-zero names key/index to fix.
   - Figure specification given:
     - Title: "Pooled difference across five measures"
     - Caption draft: "Only visible characters carry a detectable pooled weekend difference; code-block characters, prose words, and code share show no median shift. Filled circles are the April 2024 release, open circles are September 2026; bars are 95% bootstrap intervals."
     - Data/chart description: Only visible characters show detectable pooled weekend-minus-weekday difference; code-block characters, prose words, code share are zero in both releases. Horizontal axis labeled 'Weekend minus weekday median difference', running from −12 to +4; solid thin vertical line at 0. Five rows on vertical axis, top to bottom: 'Visible characters', 'Outside-code characters', 'Code-block characters', 'Prose words', 'Code share (×100)'. Each row two dots with horizontal interval bars: grey filled circle for April 2024, grey open circle for September 2026.
     - Values plotted: Visible chars: April −6 bar [−9,−3], September −5 bar [−9,−3]; Outside-code: April −2 bar [−4,0], September −2 bar [−4,0]; Code-block: both 0 bar [0,0]; Prose words: both 0 bar [−1,+1]; Code share (×100): both 0 bar [0,0]. Code share values ×100 for display. Error bars are 95% bootstrap percentile intervals (10,000 draws).
     - Data source: `.../iter_2/gen_art/gen_art_experiment_1/results/pooled.json` for April (filled circles, actually the primary April data source), `.../iter_3/gen_art/gen_art_experiment_4/results/pooled.json` for September (open circles). Aspect Ratio 16:9.
     - Summary given: Only visible characters show detectable pooled weekend-minus-weekday difference; code-block characters, prose words, code share zero in both releases.
   - `<comparison_completeness>`: every named comparator/variant in title/caption/summary (April 2024, September 2026, five measures) must appear as own bar/curve/point/panel.
   - `<caption_from_the_rendered_figure>`: final caption replaces draft everywhere; from FINAL image; at most 60 words/480 chars; one sentence what shows/argues + only what reader cannot see (encoding no legend states, error bars, sample size); do not re-list axes/panels/labels image names; name only colours/markers/panels/series present in image; where draft/image disagree, image wins; keep what still true (data, sample size, error bars, takeaway); LaTeX-ready; no number figure/data do not carry.
   - User request topic line: "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."
   - Attribution for any git commits/PRs: commit messages end with `Co-Authored-By: Claude Code <[REDACTED: e-mail address]>`; PR descriptions end `🤖 Generated with [Claude Code](https://claude.com/claude-code)` (no commits needed so far).
   - Time note: ~115 minutes left when reminder appeared; avoid long new work.

2. Key Technical Concepts:
   - `aii-fig-gen` chart generator invoked as:
     `python /ai-inventor/.claude/skills/aii-fig-gen/charts/scripts/chart_gen.py --spec fig2_spec.json --out fig2_v0`
     (`--out` writes `<out>.pdf` and `<out>.png`; success prints `{"ok": true, "written": ["fig2_v0.pdf", "fig2_v0.png"]}`).
   - Skill paths: `.../.claude/skills/...` does NOT exist in cwd; actual skill is `/ai-inventor/.claude/skills/aii-fig-gen/charts/README.md` (same 67510-byte README/SKILL; scripts under `charts/scripts/`). `/ai-inventor/.claude/skills/aii-data-fig-gen/scripts/` is identical copy (charts scripts diff vs scripts no content difference for chart_gen.py).
   - Chart type catalogue is printed via `chart_gen.py --list-types`; nearby relevant types:
     - `dot_rows`: "Several systems on each task, as coloured dots along one row per task" — spec: `categories`, 2–6 `series` (`label`, `values`, optional `errors`, optional per-series `marker`), `null`, `highlight`, `sort` (`desc`/`asc`/`none`), `error_label`; it draws pale hlines between min/max of row, dots with optional symmetric error bars (`ax.errorbar(..., xerr=reach, fmt="none", ecolor=colour)`), lanes when dots coincide (`lanes = linspace(-0.28, 0.28, len(series))`), legend extra.
     - `forest`: point estimates with CI intervals and null line; only ONE series (`series[0]`), row with interval holding `null_line` drawn hollow grey (`markerfacecolor="white"`, edge `#8C8C8C`), others filled blue `PALETTE[0]`; errors symmetric; labels; `annotate`, `fmt`, `sides`, `error_label`.
     - `bar`: grouped bars vertical, symmetric yerr with `_ERROR_STYLE` ecolor `#404040`.
     - `barh`: horizontal bars, symmetric xerr with same `_ERROR_STYLE #404040`; signed negative draws grey zero axvline 0.7; legend swatches for bars; two grey series refused by distinguishability.
     - `dumbbell`: exactly two series dots per row joined by rule (gap), no errors; labels printed over first row's dots instead of legend if names & no legend_place.
     - `paired`: before/after per participant lines, no CI.
     - `ablation`: full + parts with own errors, single value/row, not two releases.
     - `pooled`: studies list `{label,value,lower,upper}` → arbitrary lower/upper intervals, horizontal hlines grey, square grey marker sized by weight, computes pooled diamond (blue) + dashed pooled line + I² annotation; no option to hide; semantically meta-analysis — unsuitable.
     - `spec_curve`: n≥8 analyses, `values/lower/upper`, `choices` required, vertical intervals drawn at analysis index x (category axis); unsuitable.
     - `events`/`line` bands accept series lower/upper but continuous x/line bands, not categorical rows.
     - `above_noise`: categories/values/chance `[low,high]` per row; draws grey chance band (barh), filled blue dot outside / hollow grey circle inside, optional symmetric errors; single value per row.
     - `lollipop`: one series value/row, no errors.
     - `scatter`, `bubble`, `cost_quality`, `bland_altman`, etc. have no categorical row labels.
   - No preset type supports the exact requested combination: two dots per row, TWO releases, arbitrary asymmetric CI endpoints per dot, filled/open grey circles.
   - `chart_gen` validation: `RecordingDict` tracks every read key; unknown/unread keys refused with "nothing read this key ..."; `_SPEC_MARKERS = frozenset({*SERIES_MARKERS, ">", "d", "p", "h", "*", "8", "none"})`, `SERIES_MARKERS = ("o","s","^","D","v","P","X","<")`; no hollow marker glyphs. `series_marker(spec, entry, index)` returns override or `series_marks(index)[0]`/`"o"`.
   - Errors helper `error_bars(values, what)` = `numbers(values, ...)`, requires each entry numeric and >=0; symmetric magnitudes only; nested [lo,hi] rejected. matplotlib accepts asymmetric xerr arrays but no renderer passes them (dot_rows builds 1D `reach`; barh/bar/forest same).
   - `padded_limits` sets auto xlim; explicit `xlim` checked by `_limits_must_cover_data`: data interval must lie inside bounds (`ax.dataLim.intervalx` includes errors); [-12,4] covers data min -9 max +1.
   - `quiet_rows(ax)` hides y ticks/spine? hides left spine, y tick length, y grid; x grid visible.
   - `y` in dot_rows: `y=np.arange(n)`, `ax.set_ylim(n-0.5,-0.5)` so first category at top; row order kept unless sort `none`.
   - `dot_rows` lanes: coincident values only get lanes `lanes=np.linspace(-0.28,0.28,len(series))`; with 2 series April series0 lane −0.28 (numerically above row center because smaller y prints at top), Sep series1 lane +0.28 (below). When values differ (−6 vs −5 Visible), both lanes 0 and bars both at same y (overlap).
   - `dot_rows` scatter size: `big, small = (46,34) if axes_size_in(ax)[0] > 3.5 else (30,20)`; `front = chosen is None or i in chosen`; so highlight makes highlighted series big (46) and non-highlighted small (34). Without highlight (`chosen=None`) all front=True → all big 46, equal swatches.
   - `highlighted(spec,names,what)` returns set indices or None; `series_colour(index, chosen)`: if chosen None → `PALETTE[index%8]`; chosen index gets `PALETTE[sum(k<index for k in chosen)%8]` = blue `#0173B2` for first chosen; nonchosen gets `_GREYS` tuple, first `_GREYS[0]="#59626C"` dark slate grey. PALETTE = ('#0173B2', '#DE8F05', '#029E73', '#CC78BC', '#CA9161', '#949494', '#ECE133', '#56B4E9'); grey index 5.
   - `apply_color_map(fig,color_map)` after drawing: loops all axes lines/collections/patches; colour_of artist `aii_name` or `get_label()`; paint:
     - `Line2D`: `artist.set_color(colour)`; if markerfacecolor not in {"none","white","#ffffff"} → set_markerfacecolor(colour) (preserves hollow).
     - other artists with `set_facecolor`: `artist.set_facecolor(colour)`.
     - legend handles painted by displayed text name; `validation _check_color_map` allows any string key, colours must be palette values; names figure doesn't draw skipped.
     - **LineCollection (matplotlib errorbar bars) stroke is NOT recoloured by set_facecolor** — verified with pixel test; get_color stayed original blue. So `color_map` cannot recolour dot_rows errorbars. Errorbar with fmt="none" creates `LineCollection` labelled `"_nolegend_"` (no label), containers labelled `_container0` etc; scatter collections PathCollection labelled series label → recoloured grey by set_facecolor survives.
   - `assert_series_are_distinguishable(fig)` runs runtime check on legend handles by `_swatch(handle)` = (face rgba, edge rgba, str(get_linestyle), str(get_marker), rounded size from get_markersize/get_sizes). For scatter PathCollections: no get_marker (None both), `get_sizes()` e.g. [46]/[34] differs only when highlight sizes differ; without highlight no-highlight identical sizes+face → refusal "same colour, dash pattern and marker". For bar patches (barh test) identical grey swatches → refusal.
   - `error_note(ax,spec)`: sets small right-side title above plot `ax.set_title(error_label, loc="right", fontsize=value_pt(), color=SOFT_INK)` for lone chart no title; error label appears top right (not main title).
   - `draw_legend`: lone chart no title gets legend row ABOVE plot lower-left anchored (0,1) using `place_legend`, ncols fit; two entries shown at bottom in rendered PNG because layout houses legend maybe after xlabel? Actual PNG legend bottom.
   - `chart_gen` default width PAPER_TEXT_WIDTH_IN = 6.5; aspect given "16:9" → PNG size 1300×731 px maybe dpi 200 (6.5×3.656 in); loaded PNG.
   - `about 16:9`, row-oriented defaults otherwise computed from row count; we pinned aspect 16:9.

3. Files and Code Sections:
   - Workspace listing initially: `.aii/` empty dir, `.aii_claude_session.json`, `.repl_agent.ptylog`. No git repo. Python `/usr/local/bin/python` 3.12.14; `uv` at `/usr/bin/uv`. matplotlib available system python.
   - Data sources read/verbatim verified:
     - `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_2/gen_art/gen_art_experiment_1/results/pooled.json` (April):
       meta draws 10000 seed 20261229; weekday_count_all 309157 weekend 105294; measures:
       - raw: medians wd 408.0 wknd 402.0 diff -6.0 ci_lo -9.0 ci_hi -3.0 half_width 3.0
       - code: diff 0 ci 0 0
       - outside: diff -2 ci -4 0 half 2
       - prose: medians 74/74 diff0 ci -1 1
       - share: diff 0 ci 0 0 (n_wd 309153, n_we 105293)
     - `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/results/pooled.json` (September, slice stackexchange_20260930):
       weekday_count_all 304354 weekend 103803 (share defined 304350/103802); raw medians 407/402 diff -5.0 ci -9.0 -3.0 half 3.0; code 0/0; outside -2 [-4,0]; prose 0 [-1,1] medians 74/74; share 0 [0,0]. All match spec.
     - Quartiles extras present but NOT to plot (spec only medians/diff/CI).
   - `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/.terminal_claude_agent_struct_out.json` (read-only planning output before figures) gives facts incl: "Figure 2 has five rows labelled ... with a filled grey circle for April 2024 and an open grey circle for September 2026, on an axis labelled 'Weekend minus weekday median difference' running from -12 to +4"; says Fig1 "four rows grouped by release... grey pooled circles and blue within-account circles; filled circles April, open circles September"; identified caption flaws: Fig2 draft leaves Outside-code row unexplained (though describes it); all analyses exploratory; archive gates failed etc. Facts sample sizes: April 414,451 eligible questions =309,157 weekday +105,294 weekend; September 408,157 =304,354+103,803. 95% bootstrap percentile=[2.5th,97.5th percentile of 10,000 bootstrap estimates]. Figure2 caption draft exactly as task. Figure 1 caption mentions bars 95% bootstrap intervals etc. Some version notes.
   - `chart_style.py` sections read:
     - PALETTE (`#0173B2`, `#DE8F05`, `#029E73`, `#CC78BC`, `#CA9161`, `#949494`, `#ECE133`, `#56B4E9`)
     - apply_color_map full code described above.
     - `SERIES_MARKERS`, `_swatch`.
   - `chart_common.py`:
     - `series_of(spec)`, `labels_for(spec,n)` requires categories length exactly n; `numbers(values,what,expect)` rejects nested/list non-int/float, nan, inf, empty; `require_consistent_labels`: with ≥2 series, either all labels present or none; mixed refused. `error_bars` described. `draw_legend`.
     - `_SPEC_MARKERS` line 1047 etc.
   - `chart_renderers_versus.py render_dot_rows` read lines 113–234 full: details in concepts. Important code:
     ```
     series = series_of(spec)
     if not 2 <= len(series) <= 6: raise SpecError...
     n = max(len(s.get("values") or []) for s in series)
     rows = labels_for(spec, n)
     ...
     labels = [literal(s["label"])...]
     chosen = highlighted(spec, labels, "the series labels")
     lead = min(chosen) if chosen else 0
     sort=spec.get("sort","none")
     ...
     y=np.arange(n,dtype=float)
     lanes=np.linspace(-0.28,0.28,len(series))
     row_lanes=np.zeros((len(series),n))
     # for equal finite values within row, assign lane by series index
     ax.hlines(y, nanmin, nanmax, color="#DDE1E5", lw=3.0, zorder=1)
     low,high=nanmin/nanmax of values
     big,small=(46,34) if axes_size_in(ax)[0]>3.5 else (30,20)
     for i,s in enumerate(series):
       front = chosen is None or i in chosen
       colour = series_colour(i, chosen)
       if s.get("errors") is not None:
          given=s["errors"]; list len n; run = non-null values; spans[run]=error_bars(...); reach=spans[order]
          ax.errorbar(values[i], y+row_lanes[i], xerr=reach, fmt="none", ecolor=colour, elinewidth=1.0, zorder=2)
          low/high include values±reach
       ax.scatter(values[i], y+row_lanes[i], s=big if front else small, color=colour, marker=series_marker(spec,s,i), edgecolors="white", linewidths=0.8, zorder=4 if front else 3, label=labels[i] or None)
     ax.set_xlim(*padded_limits(low, high, row_axes_width_in(ax,rows), 0.12, 0.12))
     ax.set_yticks(y, labels=rows)
     ax.set_ylim(n-0.5,-0.5)
     ax.grid(visible=True, axis="x"); quiet_rows(ax); error_note(ax,spec); draw_legend(ax,spec,series,headroom=False,outside=True)
     ```
     - `render_paired` read; no interval support.
   - `chart_renderers.py`:
     - `_ERROR_STYLE = {"elinewidth": 0.9, "ecolor": "#404040", "capthick": 0.9}`
     - render_bar/render_barh read: barh loop offset height=0.74/len(series), barh y+offset, height*0.92, xerr sym, error_kw style; signed axvline 0 grey; annotations if annotate; legend `_legend`.
     - render_forest read details: series=series[0]; `open_question=(np.abs(values-null)<=errs)&(errs>0)`; `ax.axvline(null,color="#808080",linewidth=0.9,zorder=1)`; loop groups (unsure False, PALETTE[0], PALETTE[0]) and (unsure True, "#8C8C8C","white"); `ax.errorbar(values[rows],y[rows],xerr=errs[rows],fmt="o",color=colour,markerfacecolor=fill,markeredgecolor=colour,markeredgewidth=1.2,ecolor=colour,elinewidth=1.6,capsize=0,markersize=6.5)`; annotate optional; sides optional.
     - `render_forest` is only at chart_renderers.py:1053 / registry "forest": render_forest line1273; no multiple-series forest.
   - `chart_renderers_compare.py` read dumbbell 320–422: exactly two series; no errors key read; connects `ax.plot([va,vb],[yi,yi],color="#C9C9C9",lw=3.2)`; scatter s=52 marker per series; names if all and no legend_place printed near dots on first row; otherwise legend.
   - `chart_renderers_fields.py`: pooled 1313–1490 read: studies 2..max; ratio/logx; `null_line`; requires `level` 50..100; computes DerSimonian-Laird `_pool`; draws grey hlines(y, given[:,0], given[:,2], color grey linewidth1.3), grey squares at value area `14+90*share/max`, blue polygon diamond at last row `last=n+0.35`, dashed pooled line, text I², sides. Cannot suppress diamond.
   - `chart_renderers_ml.py` above_noise 1174–1255 read: single values/chance pairs, `ax.barh(y, ranges[:,1]-ranges[:,0], left=..., height=0.6,color="#DADADA")`; generic optional errors hlines colours np.where(outside,BLUE,GREY); scatter filled blue outside s44 / hollow white edge #6E6E6E inside s34; legend fixed; `_set_height(0.27n+1.15)`.
   - `chart_renderers_fields.py render_events` read lines 396-470: supports series x/values/lower/upper bands fill_between alpha.18; events periods. no categorical rows.
   - `chart_renderers_fields.py render_spec_curve` read 1490 onward: requires values/lower/upper; ref; n>=8; choices required; draws top inset vertical intervals `top.vlines(x[mask], lower...`, scatter s=9; grid choices matrix; no.
   - `chart_validate.py` `_check_color_map` full allowed palette only any name; `RecordingDict` + `assert_nothing_was_ignored`; text budgets: MAX_AXIS_LABEL_CHARS 80, MAX_Y_AXIS_LABEL_CHARS 32, MAX_SERIES_LABEL_CHARS 60, MAX_TITLE_CHARS120; `_NOT_DRAWN` includes aspect, fmt etc.
   - `chart_labels.py error_note` 304-324: as above.
   - `chart_style.py assert_series_are_distinguishable`, `_swatch`; `SERIES_MARKS` etc.
   - Earlier artifacts inspected (read-only) `/work/work/run_3WUWoNiyhC3Y/lab/artifacts-2`, `artifacts-3` unrelated chart specs (heatmaps/bar/waterfall) not used; artifacts-2/work/charts etc.
   - Created `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/fig2_spec.json` (current content after two edits; need note exact JSON):
     ```
     {
       "type": "dot_rows",
       "xlabel": "Weekend minus weekday median difference",
       "aspect": "16:9",
       "xlim": [-12, 4],
       "error_label": "bars: 95% bootstrap percentile intervals (10,000 resamples)",
       "categories": [
         "Visible characters",
         "Outside-code characters",
         "Code-block characters",
         "Prose words",
         "Code share (\u00d7100)"
       ],
       "color_map": {
         "April 2024": "#949494",
         "September 2026": "#949494"
       },
       "highlight": ["April 2024"],
       "series": [
         {
           "label": "April 2024",
           "marker": "o",
           "values": [-6, -2, 0, 0, 0],
           "errors": [3, 2, 0, 1, 0]
         },
         {
           "label": "September 2026",
           "marker": "s",
           "values": [-5, -2, 0, 0, 0],
           "errors": [3, 2, 0, 1, 0]
         }
       ]
     }
     ```
     (Note earlier version had highlight ["September 2026"], then edited to ["April 2024"]. Current spec errors symmetric; Sep Visible rendered [−8,−2] instead of true [−9,−3]; no way through renderer to asymmetric.)
   - Created renders:
     - First successful render with highlight September produced `fig2_v0.pdf` 15621 bytes `fig2_v0.png` 65219 bytes timestamps 11:19; overwritten.
     - Second successful render current highlight April produced `fig2_v0.pdf` 15616 bytes, `fig2_v0.png` 65748 bytes timestamp 11:22; PNG 1300×731.
     - Failed first attempt (no highlight, markers o/s, color_map both grey) exit 2: "bad spec: the legend gives 'April 2024' and 'September 2026' the same colour, dash pattern and marker, so a reader cannot tell them apart..." Fixed by adding highlight (gives different scatter sizes, passing swatch check).
   - Created scratch files:
     - `scratch/crop_top.png`, `scratch/crop_bottom.png` (PIL crop zoom analysis); `scratch/test_barh.json` with type barh two grey series errors symmetric; chart_gen failed same legend indistinguishable error; no output created. Scratch folder need not be kept/entry; can leave or clean by specific filenames (no wildcard).
   - `.aii/` empty dir exists in workspace; no manifest/README yet.
   - `.terminal_claude_agent_struct_out.json` not yet written.

4. Errors and fixes:
   - Skill README path `.claude/skills/aii-fig-gen/charts/README.md` missing in cwd → found real path `/ai-inventor/.claude/skills/aii-fig-gen/charts/` (and identical aii-data-fig-gen copy). Use `/ai-inventor/.../chart_gen.py`.
   - First `chart_gen.py` run exit 2 legend indistinguishability because both series mapped to grey and no highlight → scatter legend swatches same (PathCollection get_marker None, sizes equal 46). Fix: add `highlight` to alter sizes (highlighted series 46 vs nonhighlighted 34) and colors pre-map; after color_map both scatter face grey, sizes differ → passes. Chose highlight April.
   - Pixel-classification script initial TypeError `'in <string>' requires string as left operand, not NoneType` when prev None; fixed checking `prev in ('B','D','g') and start is not None`. Not figure error.
   - barh alternative tested in scratch also refused same legend indistinguishable error; cannot fix by color map as grey swatches equal.
   - Investigation found color_map cannot recolor dot_rows errorbar LineCollections (`set_facecolor` doesn't change stroke; pixel test); so error bars leak pre-highlight colours. Test with errorbar container: LineCollections labels "_nolegend_", ErrorbarContainer "_container0"/"thing"; data Line2D not present for fmt="none"; only scatter PathCollection recolored.
   - No fix found for asymmetric CI: all error-enabled row chart renderers use symmetric `error_bars`; no preset supports lower/upper pairs in row form except pooled/spec_curve (semantically wrong).
   - No fix found for hollow/open circle markers: `_SPEC_MARKERS` only filled glyphs; forest hollow semantics tied to zero-crossing & blue; above_noise tied chance; no hollow scatter.
   - Render succeeded after highlight; current PNG shows mismatch flaws (see below).

5. Problem Solving:
   - Chart type selection: exhaustive review of preset types concluded closest fit is `dot_rows` (two series/releases, five rows/tasks, dots + horizontal interval bars, x axis quantity, top-bottom categories), despite missing asymmetric CI/hollow open markers. Alternatives barh refused with grey legend; forest single-series and wrong hollow semantics; pooled/spec_curve wrong/semantically adds computed aggregates; dumbbell lacks intervals; above_noise single dot/row; lollipop one series/no error; paired no intervals. Must state in caption/README/summary what actual rendering shows.
   - Current rendered PNG (`fig2_v0.png`, highlight April):
     - 1300×731 px.
     - Top-right small note: "bars: 95% bootstrap percentile intervals (10,000 resamples)" (via error_label error_note right-side title-like annotation).
     - y row labels in spec order top to bottom: Visible characters, Outside-code characters, Code-block characters, Prose words, Code share (×100). x ticks at −10, −5, 0 (grid); xlim −12..4 spans full; horizontal solid axis line base; thin grey grids.
     - legend under plot: first symbol small grey circle labelled "April 2024", second grey square labelled "September 2026". (April actually larger dot because highlighted big; legend shows circle; Sep square.)
     - Dots: after color_map both grey `#949494` face; April marker `o` (circle) size 46 (big because highlighted), September marker `s` (square) size 34 (small). Both grey but not same size; Sep not open circle (filled square).
     - Bars/error lines: pre-colours leak: because highlight `["April 2024"]`, April series colour before color_map = blue `#0173B2` (PALETTE[0]); September before color_map = dark slate grey `#59626C` (_GREYS[0]); errorbar lines retain these colors after color_map. Pixel analysis mapped grid x pixel −10 at 420, −5 at 729, 0 at 1038, scale 61.8 px/unit:
       - Top row y≈100: blue segment values x ≈ −8.96..−7.99 (April blue visible stub), then dark slate grey ≈ −7.96..−1.99 (September grey drawn on top covering overlap −8..−2); grey dot pixels around −6 and −5 inserted among line segments. So Apr bar [−9,−3] mostly hidden; visible bar top spans −9..−2 split blue 1 unit at left then dark grey to −2. This reflects symmetric Sep error ±3 => drawn Sep [−8,−2], not true [−9,−3]; Apr true [−9,−3].
       - Outside-code row: April lane (upper y~175) blue bar x −3.96..+0.02 (true [−4,0]); Sep lane (lower y~233) dark slate grey bar −3.96..+0.02 (true [−4,0]); grey dot at −2 in each lane; lanes separated because values equal.
       - Prose row: Apr upper lane blue bar −0.95..+1.02 ([−1,+1]); Sep lower lane dark grey bar same; dots grey at 0 lanes.
       - Code-block and Code share rows: errors 0 → no visible error lines, only grey dots at 0 in two lanes (April circle & Sep square stacked vertically at x≈0). Pixel segment only grey dot at y490.
       - Pale hlines behind dots (#DDE1E5) are drawn from min to max row values, visible faint possibly around row dots? In top row from −6 to −5; zero-length rows. PNG screenshot: not obvious.
     - Bars overlap top row; colours blue/dark grey not grey consistent with legend/dots. Sept true interval [−9,−3] asymmetric around −5 (lower deviation 4, upper 2) cannot be represented by symmetric errorbar ±; choosing errors 3 yields [−8,−2] minimizing max endpoint error 1 vs ±4 [−9,−1] or ±2 [−7,−3]; current choice 3 gives length 6 same as April bar but shifted +1.
     - Visual defects acknowledged: Sep markers filled square not open circle; both marker sizes differ (April big circle, Sep small square); April error bars blue / Sep dark grey not both grey; Sep Visible CI mismatch [−8,−2] vs [−9,−3]. Generator passes all its own gates (exit 0) and layout clean, no overlaps/cutoffs.
   - Possibly experimentation allowed up to 8 renders; so far 2 successful + 1 refusal (can still re-render). Ideas considered but unresolved:
     - `_nolegend_` / container color_map hack cannot fix LineCollection stroke (verified ineffective).
     - Highlight Sep would yield Sep bars blue and Apr dark grey (alternate leak); similar.
     - Marker override e.g. Sep `marker "D"`/`"^"` still filled; default "s" house convention perhaps best.
     - Could try no highlight + differ sizes? impossible; highlight is only size channel and needed for legend check.
     - Could try explicit `error_label` shorter? Current length maybe fine; top note drawn at top right; no glyph/crop issue. Caption uses "95% bootstrap percentile intervals (10,000 resamples)".
     - Could consider `marker` for April/Sep custom to look less like squares? no hollow glyph allowed. Could maybe set Sep marker "s" already. Need check 7 pt label gate passes (it did).
     - Could maybe test alternative chart/`barh` with different grey shades palette? Only one grey; palette sky etc violates grey spec. So current best.
     - Need possibly remove pale row-span hlines? generator draws automatically no option; minor faint.

6. All user messages:
   - Initial user task prompt (user-role):
     "Render a publication-quality DATA figure for a top-tier venue research paper... [full STEPS 1–6, DELIVERABLE fig2_v0.pdf, leave fig2_spec.json, caption rules, verification checklist, ONLY PRESET CHART TYPES, PAPER LOOK, colour map palette, aspect default etc.]" Includes `<figure_specification>` with fig2 title/caption/data/chart description/values/data source/aspect/summary and `<comparison_completeness>`, `<caption_from_the_rendered_figure>`, "Output the result as JSON to: .../.terminal_claude_agent_struct_out.json" with schema; and user_request line "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."
   - (System-reminder turn text included attribution for git commits/PRs; safeguard research reporting rules about bypassing/removing safeguards — not relevant because study isn't jailbreak; still in system prompt; research methodology figure quality; disposable outputs/manifest/README: preserve instructions.)
   - There were no other user-role feedback messages; the only later user message now is the compaction instruction "CRITICAL: Respond with TEXT ONLY..." (system-style summarization request). All other text is tool results/system reminders.
   - Key constraints from system prompt worth preserving verbatim including: "Do not ask follow up questions and do not ask the user anything. Execute all steps independently."; "No placeholders, stubs, or incomplete code"; "Writing rule. You never write reader-facing prose yourself. Every piece of text a reader will see ... is written by the `writer` subagent: start it with the Agent tool (subagent_type 'writer'), give it the facts, the numbers, the audience and the file or field the text is for, and use the text it returns verbatim. ... Copy the shared writing rules from your prompt into every brief word for word, because a new writer sees only its brief."; "The decisions, the design, the interpretation of concise results and the final judgement stay yours"; "Which suggestions a reader gets is yours too"; lengths measured with code.
   - Critical workspace/file constraints quote above; process isolation PID constraints; disposal `.aii/manifest.yaml` + README.

7. Pending Tasks:
   - Decide whether to keep current render / iterate further (max 8 renders). Need likely render once more if improving caption/warnings? Re-rendering doesn't depend on caption field (spec no title/caption). Maybe adjust spec or accept.
   - Final read-back verification of PNG and compare checklist; note mismatches honestly in summary.
   - Use `writer` subagent to produce final `caption`, `title`, `summary` prose (and README prose if needed). Brief must include image observation note (actual markers: grey circle April, grey square September, sizes differ; blue April bars / dark slate grey Sep bars? bars are 95% bootstrap percentile intervals 10,000 resamples; only visible characters CI excludes zero; outside-code diff −2 interval [−4,0] reaches zero; code-block, prose words, code share all median diff 0 with intervals [0,0],[−1,+1],[0,0]; sample sizes 414,451 & 408,157 eligible questions or weekday/weekend counts; asymmetric approximation caveat? Caption should state what figure actually shows not invent; maybe mention markers/colors present). Draft caption old text included; writer follows caption-from-rendered rules max 60 words ~480 chars; use LaTeX-ready e.g. $\times$? Draft uses plain parentheses and "×100" maybe LaTeX-ready text; final must not name markers not present (no "open circles" since drawn squares; do not claim filled/open pair). Mention bars "95% bootstrap percentile intervals (10,000 resamples)". Should caption mention outside-code? Prior critique asked; yes maybe. Should caption mention grey bars? Bars not grey; if mentioning colour note actual blue/dark grey only if true and necessary. Could phrase "Grey circles mark April 2024 and grey squares September 2026; horizontal bars are 95% bootstrap percentile intervals." Also "Only visible characters have a detectable pooled weekend difference; outside-code characters show −2 characters with an interval reaching zero, while code-block characters, prose words and code share are zero." Need keep meaning/draft takeaway. The title field max90: plain everyday e.g. "Question length differs on weekends only in visible text" etc; writer draft.
   - Summary field 500–5000 chars (aim ~70% max) must: what figure shows/style/issues fixed; mention actual chart type dot_rows and deviations (two releases gray circles/squares, asymmetric bootstrap approximation, bars colour leak etc) honest. Written by writer? summary reader-facing prose yes writer; facts/numbers I provide. Title too.
   - Write final output JSON with schema fields, `out_expected_files` include generated figure path (probably `"fig2_v0.png"` or absolute? Need choose; schema example "fig1_v0.jpg"; likely path to PNG since expected image_path; could use `"fig2_v0.png"` relative maybe accepted; check final existence). The deliverable PDF remains in workspace root.
   - Write `.aii/manifest.yaml`: workspace only small text/JSON/pdf/png likely under 10 MB; if no heavy paths maybe `entries: []`? Need decide: manifest expects entries one per heavy path; docs "WHAT NEEDS NO DECISION ... anything under auto-keep floor (10 MB)... text and code files ... under auto-keep floor" — no heavy binaries/cache dirs present; could write `entries: []` valid yaml. Search dir sizes to confirm; `.aii` existing. Do not write entries for scratch/.venv. Maybe entries [] or none? Requirement says write file; do `entries: []` perhaps. Need by name exact.
   - Write `README.md` describing work/layout/how to run (chart_gen command with absolute skill? Published README shouldn't include absolute server paths per disposable outputs: "Never write an absolute server path into a file that is published: a reader's machine has none of them." README published; avoid `/work/...` and `/ai-inventor/...`? Skill path maybe generic relative mention; note says no absolute server path in published file. Reference data sources as relative? Inputs outside workspace absolute were read; in README describe source fact paths? Could mention original pooled.json sources without absolute server path? maybe just describe. README is prose → writer; but include run command e.g. `python $SKILL/charts/scripts/chart_gen.py --spec fig2_spec.json --out fig2_v0`; install/restore section no deletes. Also mention artifacts kept stay run volume rather than published repo; no heavy artifacts. If manifest delete entries exist need restore commands; likely none. Scratch not kept.
   - Possibly call writer for README prose; writer has no shell; I need supply text. Could write README myself fallback if writer fails (writing rule says fallback allowed). Need ensure README in workspace root.
   - Remove scratch? Not required because scratch never kept; can leave; no manifest entry. Maybe leave for audit.

8. Current Work:
   Immediately before summary, I:
   - Reviewed all chart types/code to try matching exact spec; concluded dot_rows closest; built fig2_spec.json; rendered twice.
   - Current spec set highlight ["April 2024"], color_map both `#949494`, series April marker o values [-6,-2,0,0,0] errors [3,2,0,1,0], Sep marker s values [-5,-2,0,0,0] errors [3,2,0,1,0].
   - Final current files fig2_v0.pdf/png from render at 11:22; inspected PNG visually and pixel analysis; identified remaining visual/data-fidelity imperfections listed.
   - Last command: created `scratch/test_barh.json` and ran chart_gen for barh alternative; output exit 2 "bad spec: the legend gives 'April 2024' and 'September 2026' the same colour, dash pattern and marker, so a reader cannot tell them apart..." — confirming barh grey two-series also refused. No further file changes after this. Now summarisation request arrived; no result JSON/manifest/README/writer calls done yet.

9. Optional Next Step:
   Continue with current dot_rows render likely (within max 8 renders could tweak e.g., if decide an alternative spec; don't waste). Then:
   - Prepare concise image observation note for writer from final PNG (and maybe include exact values/sizes); brief writer to produce caption (LaTeX-ready ≤60 words/480 chars), title (~4–8 words 12–90 chars), summary (500–5000 chars), and README prose including layout/how-to-run/Restoring removed files (no delete entries if none). Copy writing rules verbatim; measure lengths in code; if too long send correction once.
   - Write `.aii/manifest.yaml` (probably `entries: []` since no heavy files; verify sizes with `du -sh .`) and `README.md` (root) honoring no absolute server paths; mention fig2_v0.pdf/png/spec files and kept volume status; avoid marking deliverable delete.
   - Write `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/.terminal_claude_agent_struct_out.json` exact schema (title/summary/caption/out_expected_files.image_path). Ensure JSON max lengths; image_path choose generated figure file e.g. `"fig2_v0.png"` (or absolute? likely relative expected in output example). Verify JSON exists and parses/fields match schema with maxLength check (`caption` ≤480; `title` 12–90; `summary` 500–5000).
   - Final response plain report; deliverable fig2_v0.pdf already exists.
   Quote from latest thread work: user prompt STEP "DELIVERABLE: `fig2_v0.pdf` in your workspace root. Leave `fig2_spec.json` there too — it is the figure's source..."; "Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/lab/figures-1/work/v1-2/.terminal_claude_agent_struct_out.json`"; checklist and caption rules. My immediate prior action was testing barh alternative which failed ("bad spec: the legend gives 'April 2024' and 'September 2026' the same colour, dash pattern and marker..."), leaving dot_rows current as best candidate; next should finalize prose + artifacts JSON/manifest/README.

If you need specific details from before compaction (like exact code snippets, error messages, or content you generated), read the full transcript at: /var/aii/slots/28137/agent/claude/projects/-work-work-run-3WUWoNiyhC3Y-lab-figures-1-work-v1-2/f6077cad-d4c2-4f4a-ba31-e8b16c99de9b.jsonl
Continue the conversation from where it left off without asking the user any further questions. Resume directly — do not acknowledge the summary, do not recap what was happening, do not preface with "I'll continue" or similar. Pick up the last task as if the break never happened.

The messages after this summary are the most recent messages from before compaction, kept verbatim. The summary was written without seeing them, so something it says has not happened yet may already have happened in them.
````

### [4] SYSTEM-USER prompt · 2026-12-30 11:34:35 UTC

```
You are the writer subagent. Write three reader-facing prose fields for a structured figure-delivery record: TITLE, CAPTION, SUMMARY. Return only these three texts, each under a clear label (`TITLE:`, `CAPTION:`, `SUMMARY:`), with no commentary, no preamble, and no code fences. Use American spelling. The title is metadata for a non-expert reader; the caption is for a top-venue paper, report and paper website; the summary is metadata shown to an evaluator who wants a brief account of the generated figure (what it shows, style, any issues fixed). Write all prose from the verified facts below; invent nothing. The caption must describe the FINAL rendered image, not the pre-render draft.

<field_specs>
- title: "Figure title in plain, everyday language — short and jargon-free so a non-expert grasps it at a glance. Aim for about 4-8 words." (Aim about 4-8 words, about 12-90 characters; I will measure lengths in code.) Plain everyday wording, no statistical jargon such as "pooled" or "measures".
- caption: "The figure's caption, written from the FINAL rendered figure after you read it back, in the same LaTeX-ready form as the draft caption. AT MOST ABOUT 60 WORDS: one sentence on what the figure shows and argues, then only what a reader cannot see for themselves (an encoding no legend states, what the error bars are, the sample size). Do not re-list the axes, panels or labels the image already names. It replaces the draft caption in the paper, the report and the paper's website. Name only axes, colours, markers, panels and series that are in the image." Aim about 40-45 words.
- summary: "Brief summary of the generated figure: what it shows, style, any issues fixed." Aim about 550-650 words, plain connected prose paragraphs (not bullet lists), factual and candid about rendering compromises. I will check its length in code.

<caption_rules_to_copy_verbatim>
- AT MOST 60 WORDS. One sentence on what the figure shows and what it argues, then only
  what a reader cannot see for themselves: what a colour or marker means where no legend says it,
  what the error bars are, the sample size. Do not re-list the axes, panels or labels the image
  already names; the detail belongs in the paper's text. A 300-word caption that walks the reader
  through every panel is the failure this limit exists to stop.
- Name a colour, marker, panel or series only if it is in the image. Where the draft caption and
  the image disagree (colours said to encode models when they encode languages, an axis the panel
  does not plot, a grey series that was never drawn), the image wins.
- Keep what is still true of the draft: the data, the sample size, what the error bars are, and
  the takeaway. Keep it LaTeX-ready in the same form as the draft caption.
- State no number the figure and its data do not carry.
</caption_rules_to_copy_verbatim>

Also follow these shared writing rules word for word:
<research_methodology>
Create figures that belong in a top-venue paper.

- Every figure needs a clear takeaway visible at a glance.
- Choose chart types that match the data relationship (comparisons, trends, correlations, distributions).
- Include uncertainty (error bars, confidence intervals) when showing experimental results.
- Keep it clean — no clutter, clear labels with units, readable at print size.
</research_methodology>

DRAFT CAPTION (do not copy its errors; revise against the final image):
"Only visible characters carry a detectable pooled weekend difference; code-block characters, prose words, and code share show no median shift. Filled circles are the April 2024 release, open circles are September 2026; bars are 95% bootstrap intervals."

The LaTeX-ready form: escape a percent sign as `\%` when writing 95% (e.g. `95\% bootstrap percentile intervals`), while otherwise writing plain prose like the draft.

<final-image-read-back: what is actually drawn>
- One horizontal dot_rows figure rendered by the house chart generator from fig2_spec.json. Five row labels on the vertical axis, top to bottom: "Visible characters", "Outside-code characters", "Code-block characters", "Prose words", "Code share (×100)". Horizontal axis label is exactly "Weekend minus weekday median difference"; x axis runs from −12 to +4, with tick labels −10, −5 and 0; there is a thin, light-gray vertical gridline at 0 (one pixel wide; same shade as the vertical grid rules at −10 and −5). No chart title is drawn inside the figure.
- Top-right small annotation exactly: "bars: 95% bootstrap percentile intervals (10,000 draws)".
- Bottom legend (below the plot, not over data): a gray filled circle labeled "April 2024", then a gray filled square labeled "September 2026". Both marker glyphs are FILLED gray (#949494). There is NO open/hollow circle anywhere. The April gray circle glyph is larger than the September gray square (because April is the highlighted series). The legend labels sit beside these glyphs.
- Each row shows two gray dots:
  * Visible characters: April gray circle at −6; September gray square at −5.
  * Outside-code characters: both releases at −2, drawn in separate lanes one above the other (April circle above, September square below).
  * Code-block characters: both at 0, in separate lanes stacked above/below.
  * Prose words: both at 0, separate lanes.
  * Code share (×100): both at 0, separate lanes.
- Thin horizontal interval "bars" (really horizontal error-bar lines) per row. Their stroke colors are NOT gray: the April strokes are blue (#0173B2) and the September strokes are dark slate gray (#59626C). The gray color map paints the dots and legend glyphs gray, but the generator does not repaint the bar strokes. Where a release has a zero-width interval, no bar line is visible.
  * Visible characters: the April blue bar is drawn [−9,−3]; the September slate bar is drawn [−7,−3] on top of it. September later overlays −7 to −3, so blue is exposed only from −9 to −7; the visible union of the top-row bars spans −9 to −3.
  * Outside-code characters: both bars span −4 to 0 (April blue upper lane, September slate lower lane).
  * Prose words: both bars span −1 to +1 (April blue upper lane, September slate lower lane).
  * Code-block characters and Code share (×100): no bars; interval zero length.
- A faint pale horizontal guide connector is visible behind the two dots only on rows where the two dot values differ (top row, between −6 and −5); rows with equal values have zero-length connectors.
- Figure format: PNG 1300×731 px at 200 dpi (16:9); PDF single vector page 468×263.25 pt (=6.5×3.65625 in, 16:9). Width stays the house default 6.5 in; no font-family override; no label under 7 pt; categorical row labels no overlaps or cut-offs; legend outside data area; the generator exited 0 after passing all its layout/legend/data checks.

<data actually plotted>
Error bars are 95% bootstrap percentile intervals from 10,000 bootstrap draws (2.5th and 97.5th percentiles of bootstrap estimates). April 2024 source: pooled bootstrap results for 414,451 eligible questions (309,157 weekday + 105,294 weekend). September 2026 source: pooled bootstrap results for 408,157 eligible questions (304,354 weekday + 103,803 weekend); code-share display is share×100. Both release datasets are the project's pooled.json files from its April and September analyses.
- Visible characters (raw): April 2024 diff −6, CI [−9,−3] (weekday median 408 chars, weekend median 402 chars); September 2026 diff −5, CI [−9,−3] (weekday 407, weekend 402). Negative means weekend questions are slightly shorter on this measure.
- Outside-code characters: April diff −2, CI [−4,0]; September diff −2, CI [−4,0].
- Code-block characters: both releases diff 0, CI [0,0].
- Prose words: both diff 0, CI [−1,+1] (medians 74 words both weekday and weekend in each release).
- Code share (×100): both diff 0, CI [0,0].
- Takeaway: only the Visible characters row has a point estimate and interval excluding zero in both releases (both intervals lie below zero). Outside-code has estimate −2 but its interval reaches zero, so it is not detectable; prose words sits at 0 with an interval spanning zero; code-block characters and code share sit at 0 with zero-length intervals. In the rendered top row the April point −6 lies in the April bar [−9,−3], and the September point −5 lies in the September bar [−7,−3]; visible bars occupy the displayed −9..−3 region.

<statistical/rendering mismatch that the caption must respect>
- The requested September visible CI [−9,−3] is asymmetric around its estimate −5 (lower side 4, upper side 2; its midpoint is −6, not −5). The preset dot_rows renderer accepts only symmetric error-bar magnitudes around each dot. The spec therefore uses September half-width 2, so the September bar is actually drawn [−7,−3] (preserving the upper endpoint and length correspondence to the requested range's upper end). The April bar [−9,−3] is underneath; the top-row visible bar union spans −9..−3. Do not claim the September bar by itself spans [−9,−3]; do not call the bars all gray; do not call September marker an open circle; do not say a bold zero line exists (it is the thin light-gray zero tick gridline).
- Earlier generator attempts: first render without a `highlight` was refused because the legend-handle check could not distinguish two scatter series mapped to the same gray (PathCollection marker glyphs are invisible to that check). Adding `highlight` for April 2024 made April's scatter markers larger (46 vs 34) and passed the check; it also makes the April gray circle larger than the September square in the legend and plot. The chart type chosen is the closest preset (`dot_rows`); no preset supports two series per row with asymmetric confidence-interval endpoints and hollow marker glyphs. `forest` has only one series, `pooled` would compute a pooled diamond and I² display, `dumbbell` has no intervals, and `barh` was refused by the same gray legend-distinguishability check.
- The color-map entries map both series names to the gray baseline #949494; the generator paints scatter dots and legend glyphs, but not the error-bar stroke LineCollections, so the April strokes remain blue (the highlighted series takes palette slot 1 blue) and the September strokes remain dark slate gray (non-highlighted gray slot). This is visible in the image and must be described accurately if mentioned.

<what the summary should cover, in prose paragraphs>
1. What the figure shows: the five rows, the five plotted point estimates and intervals for both releases, and the takeaway (only visible characters have a detectable weekend-minus-weekday difference; the point estimates are negative there, weekend medians smaller by 5-6 characters; outside-code estimate −2 has interval reaching zero; prose/code-block/code-share at or spanning zero).
2. Style and layout: preset dot_rows under house rules — no title inside, default width, 16:9, vector PDF and PNG sizes, legend below plot, top-right interval annotation, gray baseline color map, axis range and ticks, thin zero grid rule, no overlaps/cutoffs after generator validation.
3. What was fixed or compromised honestly: symmetric-only error bars (September Visible half-width 2 -> drawn bar −7..−3, overlay union top row −9..−3), filled gray circle vs filled gray square instead of the draft's filled/open circles, April circle larger due to highlight needed for legend distinguishability, blue April strokes / dark slate September strokes instead of all gray bars. State plainly that these are limitations of the nearest preset chart type and what the image therefore actually carries. Do not echo the draft caption as if it were true; do not say the figure has open circles or all-gray intervals.
4. Brief verification note: point coordinates and visible interval extents read back from the PNG match the stated data; axis range readable; legend does not cover data; layout clean; caption revised from the actual image rather than the draft.

Do not mention internal tool paths, commands, or server paths in these three fields. Do not exceed the requested lengths. Now return TITLE:, CAPTION:, SUMMARY: texts only.
```

### [5] SYSTEM-USER prompt · 2026-12-30 11:37:27 UTC

```
You are the writer subagent. This is ONE correction pass on three reader-facing metadata fields (TITLE, CAPTION, SUMMARY) you wrote for a generated figure. Return the corrected texts only, under clear labels (`TITLE:`, `CAPTION:`, `SUMMARY:`), no commentary or code fences. Keep each requested length (title 4-8 words; caption at most 60 words; summary about 550-650 words). Use American spelling. The old texts contain errors that must be fixed; retain their accurate parts and polish where needed.

<citation_and_facts>
The figure concerns a small study on one public question-and-answer dataset. Do NOT name Stack Overflow, Stack Exchange, ChatGPT, or any other product/model not stated in the facts: the old text invented them. The two series are data releases of the public Q&A dataset: April 2024 (gray filled circle markers) and September 2026 (gray filled square markers). The measures are five measures of question text, not "features". 
Data and figures facts:
- Five rows top to bottom: Visible characters; Outside-code characters; Code-block characters; Prose words; Code share (×100).
- Plotted estimates and 95% bootstrap percentile intervals (10,000 bootstrap draws):
  Visible characters: April 2024 estimate −6, CI [−9,−3]; September 2026 estimate −5, CI [−9,−3]. Both intervals exclude zero; weekend questions have slightly fewer visible characters (weekday median 408 vs weekend 402 chars for April; 407 vs 402 for September).
  Outside-code characters: both releases estimate −2, CI [−4,0] (interval reaches zero, so no detectable shift).
  Code-block characters: both 0, CI [0,0].
  Prose words: both 0, CI [−1,+1] (interval spans zero; medians 74 both weekday/weekend in both releases).
  Code share (×100): both 0, CI [0,0].
- Eligible questions: April 2024 covers 414,451 eligible questions = 309,157 weekday + 105,294 weekend; September 2026 covers 408,157 = 304,354 weekday + 103,803 weekend.
- Final rendered image details: no chart title inside; x axis "Weekend minus weekday median difference" ranges −12..+4 with ticks −10, −5, 0; thin light-gray vertical gridline at 0; legend below plot: gray filled circle for April 2024, gray filled square for September 2026 (no open circle; April gray circle larger); top-right annotation "bars: 95% bootstrap percentile intervals (10,000 draws)". Horizontal interval strokes are blue for April and dark slate gray for September (gray color map repaints dots and legend, not error-bar strokes). Top-row Visible bars: April bar drawn −9..−3 underneath a September bar drawn −7..−3; the visible union spans −9..−3. Outside-code/prose bars span −4..0 / −1..+1; zero rows have no bars. The September Visible source CI [−9,−3] is asymmetric around estimate −5 (4 below, 2 above); only symmetric error-bar magnitudes are supported, so the spec uses September half-width 2 -> drawn bar −7..−3 (preserving upper endpoint, top-row union matches −9..−3). April CI is symmetric ±3 around −6 and exact.
- Figure style: preset dot_rows chart, default 6.5-inch width, 16:9; PNG 1300×731 px at 200 dpi; PDF single 468×263.25 pt page; labels no overlap/cut-off and no label below 7 pt; generator passed its layout/legend/data checks exit 0.
</citation_and_facts>

<old_texts>
TITLE: Weekend questions are about the same length

CAPTION: Only visible characters carry a detectable weekend-minus-weekday median difference in both releases, and the remaining four features show no shift from zero. Blue interval strokes mark April 2024 and dark slate gray strokes mark September 2026. Each release covers about 410,000 eligible questions, roughly 305,000 weekday and 104,000 weekend.

SUMMARY: The figure presents weekend-minus-weekday median differences for five text features of Stack Overflow questions, plotted as a horizontal dot-rows chart with two series per row. Each row shows point estimates and bootstrap intervals for two ChatGPT releases, April 2024 and September 2026. The five rows from top to bottom are Visible characters, Outside-code characters, Code-block characters, Prose words, and Code share (times 100). For Visible characters, the April 2024 estimate is negative 6 and the September 2026 estimate is negative 5, both with confidence intervals that exclude zero. These intervals indicate that weekend questions contain about 5 to 6 fewer visible characters than weekday questions in both releases. Outside-code characters shows an estimate of negative 2 for both releases, but the interval runs from negative 4 to 0, so this difference is not clearly separated from zero. Code-block characters and Code share both sit at 0 with zero-length intervals. Prose words sits at 0 with intervals running from negative 1 to positive 1. The takeaway is that only the Visible characters row carries a detectable weekend difference, and that difference is small and negative.

The chart uses the dot-rows preset from the house chart generator, rendered at the default 6.5-inch width in a 16:9 aspect ratio. Output includes a PNG at 1300 by 731 pixels at 200 dpi and a single-page vector PDF at 468 by 263.25 points. No chart title appears inside the figure. The horizontal axis runs from negative 12 to positive 4 with tick labels at negative 10, negative 5, and 0, and is labeled "Weekend minus weekday median difference." A thin light-gray vertical gridline marks zero, matching the shade of the other tick gridlines. The legend sits below the plot area and shows a gray filled circle for April 2024 and a gray filled square for September 2026. A top-right annotation reads "bars: 95% bootstrap percentile intervals (10,000 draws)." Row labels appear without overlap or truncation, and no label falls below 7 points.

Several rendering compromises follow from the nearest available preset chart type. The dot-rows preset accepts only symmetric error-bar magnitudes around each point. For September 2026 Visible characters the bootstrap interval is negative 9 to negative 3 around an estimate of negative 5, which is asymmetric at 4 units below and 2 above. The specification uses a half-width of 2, so the drawn September bar spans negative 7 to negative 3 rather than the full requested range. The April bar spans negative 9 to negative 3 underneath, and the visible union of both bars in the top row covers the full negative 9 to negative 3 region. The draft caption described the markers as filled circles for April and open circles for September. The rendered image instead uses filled gray circles for April and filled gray squares for September, both in the same gray. April markers are slightly larger because April is designated the highlighted series. That workaround was needed to pass the generator's legend-distinguishability check, which cannot separate two scatter series mapped to the same color without a size difference. The interval strokes are not gray. April strokes appear in blue and September strokes in dark slate gray, because the gray color map paints scatter dots and legend glyphs but does not repaint the error-bar line collections. Those lines retain their default palette-slot colors. The caption has been revised to describe these actual rendered appearances rather than echoing the draft's description of open circles and uniformly colored bars.

Point coordinates and visible interval extents read back from the rendered PNG match the stated data values. The axis range is readable, the legend does not overlap data, and the layout is clean. The generator exited successfully after passing all layout, legend, and data checks.
</old_texts>

<required_corrections>
1. TITLE: It must not say questions are "about the same length". The figure's takeaway is that weekend questions show a small negative weekend-minus-weekday median difference detectable only in the visible-characters measure; other rows give no detectable shift. Produce a truthful, plain everyday, jargon-free 4-8 word title conveying that takeaway (avoid statistical jargon like "pooled", "median", "interval"). Keep about 12-90 characters.
2. CAPTION: Replace the false claim "the remaining four features show no shift from zero" with wording saying the remaining rows show no detectable shift (their intervals reach or span zero); Outside-code's estimate is −2, not zero. Do not re-list all labels. It must state what the error bars/bars are: horizontal bars are 95% bootstrap percentile intervals (escape the percent as `95\%` for LaTeX-ready text). Keep the actual marker and stroke-color encoding facts: gray circles mark April 2024, gray squares mark September 2026 (no open circles; April circle larger); blue strokes mark April's interval lines, dark slate-gray strokes mark September's. Do not claim the September visible bar independently spans [−9,−3]. Replace rounded sample figures with exact sample sizes carried by the data: April 2024 414,451 eligible questions, September 2026 408,157 (the weekday/weekend split may be omitted if words get tight; exact totals suffice). Keep them tied in order to the releases. At most 60 words total; aim 45-55 words. LaTeX-ready plain prose like the draft, with `\%`.
3. SUMMARY: Remove fabricated "Stack Overflow" and "ChatGPT releases" and "features"; say "five measures of question text from one public question-and-answer dataset" and "two releases" (or "two dataset releases"). Keep the accurate numerical content and add the exact sample-size facts briefly: April 414,451 eligible questions (309,157 weekday + 105,294 weekend) and September 408,157 (304,354 weekday + 103,803 weekend), with 95% bootstrap percentile intervals from 10,000 draws. Say the plotted February? no — only the stated facts. Ensure it still covers what the figure shows, style, issues fixed/compromises (asymmetric September half-width 2 drawn −7..−3, top-row union −9..−3; filled gray circle/square markers instead of draft filled/open circles; April circle larger due to highlight needed for legend distinguishability; blue/dark slate interval strokes not gray), and verification. Do not invent any other product/dataset names or causes. Keep about 550-650 words and under about 5,000 characters (I measure the length in code).
</required_corrections>

<caption_rules_to_copy_verbatim>
- AT MOST 60 WORDS. One sentence on what the figure shows and what it argues, then only
  what a reader cannot see for themselves: what a colour or marker means where no legend says it,
  what the error bars are, the sample size. Do not re-list the axes, panels or labels the image
  already names; the detail belongs in the paper's text. A 300-word caption that walks the reader
  through every panel is the failure this limit exists to stop.
- Name a colour, marker, panel or series only if it is in the image. Where the draft caption and
  the image disagree (colours said to encode models when they encode languages, an axis the panel
  does not plot, a grey series that was never drawn), the image wins.
- Keep what is still true of the draft: the data, the sample size, what the error bars are, and
  the takeaway. Keep it LaTeX-ready in the same form as the draft caption.
- State no number the figure and its data do not carry.
</caption_rules_to_copy_verbatim>

Return the corrected TITLE, CAPTION, SUMMARY now.
```
