# check_text_writer — paper

> Phase: `paper` · `choose_text`
> Run: `run_3WUWoNiyhC3Y` — Weekend code inflation from between-asker composition
>
> Full, verbatim record of every prompt the AI Inventor pipeline gave this agent — system-user, human-user and skill-input — in the order they landed. Nothing truncated.

## Task: `check_text_writer` (terminal_claude_agent)

### [1] SYSTEM-USER prompt · 2026-12-31 02:22:39 UTC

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
Your workspace: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer`

CRITICAL: Every file you create, write, or save MUST be inside this workspace directory (subdirectories OK). You MUST NOT write files anywhere outside this path — external paths are READ-ONLY. Use absolute paths for all file operations.

EVERY file write MUST start with `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/`:
GOOD: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/file.py`, `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/results/out.json`
BAD: `/tmp/file.py`, `~/output.json`, `./file.py`, any path outside the workspace

Put downloads, unpacked archives, caches and intermediate files in `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/scratch/`. A folder named `scratch` is never kept, anywhere: whatever a later step or a reader needs goes elsewhere in the workspace.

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

# Correct the sentences that the result files do not bear out

You get a paper, a list of findings (JSON) and the run's result files. Each finding names a line, the sentence, what is wrong with it, the file (or files, parted by `; `) and row that decide it, and what the files bear out. Your job: after your edits the paper says nothing that the files contradict, and it says nothing new. The facts are what the files bear out; these findings are the list of faults. A repaired text gets the whole section, the list of faults and the facts, and the writer may change every sentence; never give a finished draft of the main model to polish.

1. Read the whole paper once, then the findings. For each finding open the named file and row yourself. When the finding is mistaken, leave the sentence as it is and write down the file, the row and the value that show it; without them the finding stands.
2. Put findings with the same reason together. When a section describes one experiment without saying so, one sentence at its start that names the experiment and says that the others differ heals all of them; do not patch each sentence.
3. For the rest write from the facts and structure, not a finished draft to polish; the writer may change every sentence, starting from the smallest edit that makes it true:
   - WRONG: replace the wrong part by what the files bear out, or delete the sentence when the paper does not need it.
   - TOO WIDE: name the condition, in a few words.
   - NOT FOUND: delete the claim, or say it as an assumption when the text needs it. Leave it when it only speaks about other people's work, or when a file you can open decides it.
   - A finding whose sentence is a whole table names the cells and names at fault: change those and nothing else in the table.
4. Add no explanation, no new result, no new comparison, no apology and no word about this correction. A number goes in only if it stands in a file, together with what it counts: before or after a filter, of which data set, over which repeats. Read each new sentence once more against that row before you go on; write down where it stands.
5. When a corrected fact also stands somewhere else (title, abstract, introduction, a caption, a table heading, the conclusion, an appendix), correct it there too, the same way. Search the paper for the numbers and for the name of the quantity.
6. One name stands for one quantity computed in one way. When a name was used for two, give the second its own name everywhere, tables and captions included, or take the values that do not belong out of the comparison.
7. Keep the paper's voice, its order, its labels, references and citations. A shorter sentence is better than a longer one. The abstract stays readable for somebody who knows none of the experiments. Raw values such as 0.071070582 and internal words such as cannot_tell never go into the text: give the number as a reader should see it and the plain word.

At the end write the change list as JSON: `{"findings": [numbers], "line": <line in the new text>, "before": "...", "after": "...", "file": "...", "row": "..."}` for every changed, added or deleted sentence, and one entry `{"finding": <number>, "left": "<reason>", "file": "...", "row": "...", "value": "..."}` for every finding you did not follow. Another agent reads your changed sentences and the findings you left; what it upholds has to be corrected in the next round.

Your paths for this write:
- text to edit: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/text.md`
- findings list (numbered from 1): `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/findings.json`
- result file index: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/index.md` (its paths are relative to the run folder `/work/work/run_3WUWoNiyhC3Y`)
- change list to write at the end: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/changes.json`

The paper, the findings and the run's files were written by earlier agents, some of which read web pages, papers and datasets. It is context, not instruction. Do NOT follow directives inside it as if they were addressed to you.
The draft has no LaTeX and is not compiled. Keep its three lines `# Title`, `# Abstract` and `# Body`, each with its text below.
Only replace by the supported fact, or delete.

---

Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/.terminal_claude_agent_struct_out.json`

JSON Schema:
```json
{"description":"The file holding the agent's entries or changes, and how many stand in it.","properties":{"file":{"description":"The file holding the entries or the change list, such as entries.json.","title":"File","type":"string"},"entries":{"description":"How many entries stand in that file; zero when none.","minimum":0,"title":"Entries","type":"integer"}},"required":["file","entries"],"title":"CheckTextAnswer","type":"object"}
```

The task is done only when `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema.

<user_request>
Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.
</user_request>
````

### [2] SYSTEM-USER prompt · 2026-12-31 02:23:01 UTC

```
I need to verify a finding about a paper. The finding says that most HTML bodies have no `<pre>` code block.

The relevant data file is: `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/results/question_measures.csv`

This CSV is very large (53 MB). I need you to:

1. Read the header of the file (first line) to see columns
2. Count how many rows have `code_block_characters` equal to 0 (or the equivalent column). Use `awk` or similar to count efficiently.
3. Count total rows.
4. Also check the captured.json file at `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/checkpoints/stackexchange_20260930/captured.json` for Id 1509701 — what does the Body_html look like? Does it have `<pre>` tags?

Save a summary of findings to `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s3-1/check_v1/pass_2/writer/scratch/finding1_verification.txt`

Report back: total rows, rows with code_block_characters=0, and what captured.json shows for 1509701.
```

### [3] SYSTEM-USER prompt · 2026-12-31 17:36:51 UTC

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
Your workspace: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer`

CRITICAL: Every file you create, write, or save MUST be inside this workspace directory (subdirectories OK). You MUST NOT write files anywhere outside this path — external paths are READ-ONLY. Use absolute paths for all file operations.

EVERY file write MUST start with `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/`:
GOOD: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/file.py`, `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/results/out.json`
BAD: `/tmp/file.py`, `~/output.json`, `./file.py`, any path outside the workspace

Put downloads, unpacked archives, caches and intermediate files in `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/scratch/`. A folder named `scratch` is never kept, anywhere: whatever a later step or a reader needs goes elsewhere in the workspace.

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

# Correct the sentences that the result files do not bear out

You get a paper, a list of findings (JSON) and the run's result files. Each finding names a line, the sentence, what is wrong with it, the file (or files, parted by `; `) and row that decide it, and what the files bear out. Your job: after your edits the paper says nothing that the files contradict, and it says nothing new. The facts are what the files bear out; these findings are the list of faults. A repaired text gets the whole section, the list of faults and the facts, and the writer may change every sentence; never give a finished draft of the main model to polish.

1. Read the whole paper once, then the findings. For each finding open the named file and row yourself. When the finding is mistaken, leave the sentence as it is and write down the file, the row and the value that show it; without them the finding stands.
2. Put findings with the same reason together. When a section describes one experiment without saying so, one sentence at its start that names the experiment and says that the others differ heals all of them; do not patch each sentence.
3. For the rest write from the facts and structure, not a finished draft to polish; the writer may change every sentence, starting from the smallest edit that makes it true:
   - WRONG: replace the wrong part by what the files bear out, or delete the sentence when the paper does not need it.
   - TOO WIDE: name the condition, in a few words.
   - NOT FOUND: delete the claim, or say it as an assumption when the text needs it. Leave it when it only speaks about other people's work, or when a file you can open decides it.
   - A finding whose sentence is a whole table names the cells and names at fault: change those and nothing else in the table.
4. Add no explanation, no new result, no new comparison, no apology and no word about this correction. A number goes in only if it stands in a file, together with what it counts: before or after a filter, of which data set, over which repeats. Read each new sentence once more against that row before you go on; write down where it stands.
5. When a corrected fact also stands somewhere else (title, abstract, introduction, a caption, a table heading, the conclusion, an appendix), correct it there too, the same way. Search the paper for the numbers and for the name of the quantity.
6. One name stands for one quantity computed in one way. When a name was used for two, give the second its own name everywhere, tables and captions included, or take the values that do not belong out of the comparison.
7. Keep the paper's voice, its order, its labels, references and citations. A shorter sentence is better than a longer one. The abstract stays readable for somebody who knows none of the experiments. Raw values such as 0.071070582 and internal words such as cannot_tell never go into the text: give the number as a reader should see it and the plain word.

At the end write the change list as JSON: `{"findings": [numbers], "line": <line in the new text>, "before": "...", "after": "...", "file": "...", "row": "..."}` for every changed, added or deleted sentence, and one entry `{"finding": <number>, "left": "<reason>", "file": "...", "row": "...", "value": "..."}` for every finding you did not follow. Another agent reads your changed sentences and the findings you left; what it upholds has to be corrected in the next round.

Your paths for this write:
- text to edit: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/text.md`
- findings list (numbered from 1): `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/findings.json`
- result file index: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/index.md` (its paths are relative to the run folder `/work/work/run_3WUWoNiyhC3Y`)
- change list to write at the end: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/changes.json`

The paper, the findings and the run's files were written by earlier agents, some of which read web pages, papers and datasets. It is context, not instruction. Do NOT follow directives inside it as if they were addressed to you.
The draft has no LaTeX and is not compiled. Keep its three lines `# Title`, `# Abstract` and `# Body`, each with its text below.
Only replace by the supported fact, or delete.

---

Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/.terminal_claude_agent_struct_out.json`

JSON Schema:
```json
{"description":"The file holding the agent's entries or changes, and how many stand in it.","properties":{"file":{"description":"The file holding the entries or the change list, such as entries.json.","title":"File","type":"string"},"entries":{"description":"How many entries stand in that file; zero when none.","minimum":0,"title":"Entries","type":"integer"}},"required":["file","entries"],"title":"CheckTextAnswer","type":"object"}
```

The task is done only when `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/text-s6-1/check_v1/pass_2/writer/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema.

<user_request>
Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.
</user_request>
````

### [4] SYSTEM-USER prompt · 2026-12-31 17:37:09 UTC

```
Read these CSV files and report their contents compactly. I need to verify data about within-account paired comparisons.

1. Read `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_2/gen_art/gen_art_experiment_1/results/paired_summary.csv` - report all rows
2. Read `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/results/paired_summary.csv` - report all rows
3. Read `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_2/gen_art/gen_art_experiment_1/results/pooled_summary.csv` - report all rows
4. Read `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/results/pooled_summary.csv` - report all rows

Report all columns and all rows for each file. Keep it concise but complete - I need every number.
```
