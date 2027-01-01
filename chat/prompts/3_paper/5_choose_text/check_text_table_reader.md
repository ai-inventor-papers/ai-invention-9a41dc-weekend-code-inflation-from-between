# check_text_table_reader — paper

> Phase: `paper` · `choose_text`
> Run: `run_3WUWoNiyhC3Y` — Weekend code inflation from between-asker composition
>
> Full, verbatim record of every prompt the AI Inventor pipeline gave this agent — system-user, human-user and skill-input — in the order they landed. Nothing truncated.

## Task: `check_text_table_reader` (terminal_claude_agent)

### [1] SYSTEM-USER prompt · 2026-12-31 06:10:29 UTC

````
<flex_environment>
You run in your own Linux container (Debian, x86-64) on a server that other agents share at the same time. It has no GPU and no Docker. `/tmp` is small and counts against your memory: keep large temporary files in your working folder. Your own processes reach each other on any local port (port 0 picks a free one; the $AII_PORT_COUNT ports from $AII_PORT_BASE are given to no other agent); other agents' ports are closed to you.
Your pod type is `text`: 2 vCPUs; 4 GB of memory in total, and a job that goes over it is killed; a 20 GB disk quota (`df` and `nproc` show the whole server, not your share; `du -sh .` in your own folder shows what it uses and how much is left). You have no GPU: plan CPU-only work.
Read the `aii-use-hardware` skill before planning compute; where a skill's notes describe another machine, this block holds.
What needs a GPU, and what to use instead: vLLM -> transformers or llama.cpp on the CPU; bitsandbytes -> a quantised GGUF model with llama.cpp; flash-attn -> sdpa; Triton -> torch ops; FP8 -> float32 or bf16; DeepSpeed -> one process; several GPUs -> the CPU; torch.cuda -> the CPU; Docker -> a plain uv venv.
What executor steps get: `cpu_basic`: pod type: 2 vCPUs, 16 GB of memory in total, no GPU, a 100 GB disk; `cpu_plus`: pod type: 4 vCPUs, 32 GB of memory in total, no GPU, a 300 GB disk. Text agents get `text`; an executor step gets the pod type its plan's `runpod_compute_profile` names, capped by the run's compute tier.
One step's inputs (the run's files plus its sessions) stay under 20 GB: keep large models and datasets out of the run's files.
The image's `python` is read-only and has no torch: for it and any other package make your own `uv venv`, then `uv pip install`. Torch's CPU build is `uv pip install torch --extra-index-url https://download.pytorch.org/whl/cpu`.
</flex_environment>

<workspace>
Your workspace: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1`

CRITICAL: Every file you create, write, or save MUST be inside this workspace directory (subdirectories OK). You MUST NOT write files anywhere outside this path — external paths are READ-ONLY. Use absolute paths for all file operations.

EVERY file write MUST start with `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/`:
GOOD: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/file.py`, `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/results/out.json`
BAD: `/tmp/file.py`, `~/output.json`, `./file.py`, any path outside the workspace

Put downloads, unpacked archives, caches and intermediate files in `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/scratch/`. A folder named `scratch` is never kept, anywhere: whatever a later step or a reader needs goes elsewhere in the workspace.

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
  - path: data/extracted/
    delete: redownloadable
    source: "https://archive.org/download/stackexchange/askubuntu.com.7z"
    checksum: "sha256:4e5d...the checksum recorded at download"
  - path: checkpoints/
    delete: regenerable
    source: "uv run train.py --epochs 3 --seed 0"
```

   - `keep:` takes a ONE-LINE reason. Use it for the expensive and the
     irreproducible: trained weights, long-running results, datasets you
     collected yourself.
   - `delete:` takes `redownloadable` (a `source:` naming the repo id, URL
     or command, plus the `checksum:` recorded at download for raw data) or
     `regenerable` (a `source:` that is the command which rebuilds it). These
     are deleted AFTER the round ends, never mid-step.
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
- text and code files under 20 MB each, and folders of text files under
  20 MB together (source, JSON, CSV, YAML, logs, markdown);
- anything under the auto-keep floor (10 MB), whatever it holds;
- a `scratch/` folder, which is never kept and needs no entry;
- a virtual environment named `.venv` or `venv`, which needs no entry either.
Large binaries, cache directories (`hf_cache/`, `node_modules/`,
`checkpoints/`, `wandb/`, …), and large text need one.

A text file over 20 MB, or a folder of text files over 20 MB
together, DOES need an entry. If the run made it (results, outputs), `keep:` it
with a one-line reason. If the run downloaded it — raw data, an archive, or a
copy unpacked, cut into parts or converted without changing it — mark its file
or folder `delete: redownloadable` with `source:` and `checksum:`; a download
is marked, not split to get under the 100 MB publish
limit. If a file the run made sits inside a downloaded folder, give that file
its own `keep:` line — the nearest mark wins, and without it the file is not
published.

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

# Check one table of a paper against its result files

You get one table (caption, head, rows, notes), the paper it stands in, an index of the run's result files and an output path. Your one job: find every cell and every name in this table that the files do not bear out. Change nothing in the paper or in the run.

1. Decide what the table is: `result` (values of this run), `setup` (settings of this run) or `literature` (values of other people's work). A literature table needs no more than one entry that says so.
2. Read the paragraph that speaks about the table, and the part of the paper that defines the quantities in it.
3. Find the file each row comes from. A script the author left behind only shows you where to look; it is no proof. Neither is a README, a report or a summary.
4. Write one short Python script that loads these files, computes every value of the table anew (differences, means and percentages too) and compares it with the printed value within its printed digits. Print one line for every cell that differs, with both values. Do not compare by eye.
5. Then judge the names, over all rows:
   - Each column head, row label, unit, note and the caption names what the code really computes there. Look up the definition in the code when the name in the file does not settle it.
   - One column holds one quantity, computed in one way. When some rows hold another quantity (a raw difference beside a difference in gain, another data set, another number of repeats, another kind of interval), the head is WRONG, even if every number is right by itself.
   - "Full", "all" and "each" in the caption: every row the files have is there, or the caption says what is left out.
   - Marks (bold, daggers, dashes) mean in every row what the note says.
6. Rounding to the printed digits, an order of rows you would not have chosen and things you would like to see in addition are never a fault.

Write the output as one JSON object:
`{"table": "<label>", "kind": "result", "cells_checked": 48, "cells_wrong": [{"row": "...", "column": "...", "printed": "...", "file_value": "...", "file": "...", "where": "<how to find the row>"}], "names": [{"what": "caption | column | row label | note", "quote": "...", "verdict": "RIGHT | WRONG | TOO WIDE | NOT FOUND", "file": "...", "row": "...", "value": "...", "supported": "<what it should say; empty for RIGHT>"}]}`
A cell whose file you cannot find goes into `cells_wrong` with `"file_value": "not found"`. Every column head and the caption has an entry in `names`. Plan about 20 tool calls. Your script goes beside the output file, never into the run's folders.

Your paths for this task:
- table: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/table.json` (JSON object with `label`, `caption`, `heads`, `cells`, `notes` and `raw`, its source, all there is when `heads` and `cells` are empty; it may carry `finding` and `left`: an earlier reader's fault and why the writer kept the text, neither a proof)
- paper it stands in: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/text.md`
- result file index: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/index.md` (its paths are relative to the run folder `/work/work/run_3WUWoNiyhC3Y`)
- output file: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/table_entries.json`


---

Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/.terminal_claude_agent_struct_out.json`

JSON Schema:
```json
{"description":"The file holding the agent's entries or changes, and how many stand in it.","properties":{"file":{"description":"The file holding the entries or the change list, such as entries.json.","title":"File","type":"string"},"entries":{"description":"How many entries stand in that file; zero when none.","minimum":0,"title":"Entries","type":"integer"}},"required":["file","entries"],"title":"CheckTextAnswer","type":"object"}
```

The task is done only when `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-1/check_v1/pass_1/table_1/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema.

<user_request>
Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.
</user_request>
````

### [2] SYSTEM-USER prompt · 2026-12-31 06:29:58 UTC

```
Your table_entries.json has problems:
- names 1: quote is empty.
- names 1: table.json does not exist as a file in the run; name a file that is there.
- names 1: text.md does not exist as a file in the run; name a file that is there.
Fix every line and save table_entries.json again.

How to write the evidence:
- "file" holds paths and nothing else, from the run folder /work/work/run_3WUWoNiyhC3Y, written as index.md lists them: no notes, no brackets, no bare file name, no folder. Part several files with "; ". What you looked at goes into "row" and "value" (in "where" for a wrong cell).
- Allowed: the result, code and configuration files of the experiments in the run folder. Not allowed: anything under 4_gen_paper_repo/ (the paper's own files and previews), the files of your own folder (table.json, the text, index.md) and files outside the run folder.
```

### [3] SYSTEM-USER prompt · 2026-12-31 08:01:03 UTC

````
<flex_environment>
You run in your own Linux container (Debian, x86-64) on a server that other agents share at the same time. It has no GPU and no Docker. `/tmp` is small and counts against your memory: keep large temporary files in your working folder. Your own processes reach each other on any local port (port 0 picks a free one; the $AII_PORT_COUNT ports from $AII_PORT_BASE are given to no other agent); other agents' ports are closed to you.
Your pod type is `text`: 2 vCPUs; 4 GB of memory in total, and a job that goes over it is killed; a 20 GB disk quota (`df` and `nproc` show the whole server, not your share; `du -sh .` in your own folder shows what it uses and how much is left). You have no GPU: plan CPU-only work.
Read the `aii-use-hardware` skill before planning compute; where a skill's notes describe another machine, this block holds.
What needs a GPU, and what to use instead: vLLM -> transformers or llama.cpp on the CPU; bitsandbytes -> a quantised GGUF model with llama.cpp; flash-attn -> sdpa; Triton -> torch ops; FP8 -> float32 or bf16; DeepSpeed -> one process; several GPUs -> the CPU; torch.cuda -> the CPU; Docker -> a plain uv venv.
What executor steps get: `cpu_basic`: pod type: 2 vCPUs, 16 GB of memory in total, no GPU, a 100 GB disk; `cpu_plus`: pod type: 4 vCPUs, 32 GB of memory in total, no GPU, a 300 GB disk. Text agents get `text`; an executor step gets the pod type its plan's `runpod_compute_profile` names, capped by the run's compute tier.
One step's inputs (the run's files plus its sessions) stay under 20 GB: keep large models and datasets out of the run's files.
The image's `python` is read-only and has no torch: for it and any other package make your own `uv venv`, then `uv pip install`. Torch's CPU build is `uv pip install torch --extra-index-url https://download.pytorch.org/whl/cpu`.
</flex_environment>

<workspace>
Your workspace: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1`

CRITICAL: Every file you create, write, or save MUST be inside this workspace directory (subdirectories OK). You MUST NOT write files anywhere outside this path — external paths are READ-ONLY. Use absolute paths for all file operations.

EVERY file write MUST start with `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/`:
GOOD: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/file.py`, `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/results/out.json`
BAD: `/tmp/file.py`, `~/output.json`, `./file.py`, any path outside the workspace

Put downloads, unpacked archives, caches and intermediate files in `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/scratch/`. A folder named `scratch` is never kept, anywhere: whatever a later step or a reader needs goes elsewhere in the workspace.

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
  - path: data/extracted/
    delete: redownloadable
    source: "https://archive.org/download/stackexchange/askubuntu.com.7z"
    checksum: "sha256:4e5d...the checksum recorded at download"
  - path: checkpoints/
    delete: regenerable
    source: "uv run train.py --epochs 3 --seed 0"
```

   - `keep:` takes a ONE-LINE reason. Use it for the expensive and the
     irreproducible: trained weights, long-running results, datasets you
     collected yourself.
   - `delete:` takes `redownloadable` (a `source:` naming the repo id, URL
     or command, plus the `checksum:` recorded at download for raw data) or
     `regenerable` (a `source:` that is the command which rebuilds it). These
     are deleted AFTER the round ends, never mid-step.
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
- text and code files under 20 MB each, and folders of text files under
  20 MB together (source, JSON, CSV, YAML, logs, markdown);
- anything under the auto-keep floor (10 MB), whatever it holds;
- a `scratch/` folder, which is never kept and needs no entry;
- a virtual environment named `.venv` or `venv`, which needs no entry either.
Large binaries, cache directories (`hf_cache/`, `node_modules/`,
`checkpoints/`, `wandb/`, …), and large text need one.

A text file over 20 MB, or a folder of text files over 20 MB
together, DOES need an entry. If the run made it (results, outputs), `keep:` it
with a one-line reason. If the run downloaded it — raw data, an archive, or a
copy unpacked, cut into parts or converted without changing it — mark its file
or folder `delete: redownloadable` with `source:` and `checksum:`; a download
is marked, not split to get under the 100 MB publish
limit. If a file the run made sits inside a downloaded folder, give that file
its own `keep:` line — the nearest mark wins, and without it the file is not
published.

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

# Check one table of a paper against its result files

You get one table (caption, head, rows, notes), the paper it stands in, an index of the run's result files and an output path. Your one job: find every cell and every name in this table that the files do not bear out. Change nothing in the paper or in the run.

1. Decide what the table is: `result` (values of this run), `setup` (settings of this run) or `literature` (values of other people's work). A literature table needs no more than one entry that says so.
2. Read the paragraph that speaks about the table, and the part of the paper that defines the quantities in it.
3. Find the file each row comes from. A script the author left behind only shows you where to look; it is no proof. Neither is a README, a report or a summary.
4. Write one short Python script that loads these files, computes every value of the table anew (differences, means and percentages too) and compares it with the printed value within its printed digits. Print one line for every cell that differs, with both values. Do not compare by eye.
5. Then judge the names, over all rows:
   - Each column head, row label, unit, note and the caption names what the code really computes there. Look up the definition in the code when the name in the file does not settle it.
   - One column holds one quantity, computed in one way. When some rows hold another quantity (a raw difference beside a difference in gain, another data set, another number of repeats, another kind of interval), the head is WRONG, even if every number is right by itself.
   - "Full", "all" and "each" in the caption: every row the files have is there, or the caption says what is left out.
   - Marks (bold, daggers, dashes) mean in every row what the note says.
6. Rounding to the printed digits, an order of rows you would not have chosen and things you would like to see in addition are never a fault.

Write the output as one JSON object:
`{"table": "<label>", "kind": "result", "cells_checked": 48, "cells_wrong": [{"row": "...", "column": "...", "printed": "...", "file_value": "...", "file": "...", "where": "<how to find the row>"}], "names": [{"what": "caption | column | row label | note", "quote": "...", "verdict": "RIGHT | WRONG | TOO WIDE | NOT FOUND", "file": "...", "row": "...", "value": "...", "supported": "<what it should say; empty for RIGHT>"}]}`
A cell whose file you cannot find goes into `cells_wrong` with `"file_value": "not found"`. Every column head and the caption has an entry in `names`. Plan about 20 tool calls. Your script goes beside the output file, never into the run's folders.

Your paths for this task:
- table: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/table.json` (JSON object with `label`, `caption`, `heads`, `cells`, `notes` and `raw`, its source, all there is when `heads` and `cells` are empty; it may carry `finding` and `left`: an earlier reader's fault and why the writer kept the text, neither a proof)
- paper it stands in: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/text.md`
- result file index: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/index.md` (its paths are relative to the run folder `/work/work/run_3WUWoNiyhC3Y`)
- output file: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/table_entries.json`


---

Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/.terminal_claude_agent_struct_out.json`

JSON Schema:
```json
{"description":"The file holding the agent's entries or changes, and how many stand in it.","properties":{"file":{"description":"The file holding the entries or the change list, such as entries.json.","title":"File","type":"string"},"entries":{"description":"How many entries stand in that file; zero when none.","minimum":0,"title":"Entries","type":"integer"}},"required":["file","entries"],"title":"CheckTextAnswer","type":"object"}
```

The task is done only when `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s4-2/check_v1/pass_1/table_1/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema.

<user_request>
Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.
</user_request>
````
