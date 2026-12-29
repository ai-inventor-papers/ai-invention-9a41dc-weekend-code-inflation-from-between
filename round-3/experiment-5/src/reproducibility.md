# Reproducing the Ask Ubuntu question-count audit

## 1. Get the artifact

The finished artifact folder is published as one folder in a public GitHub
repository. Clone that repository, then `cd` into the published artifact folder
(the folder that contains `method.py`, `install.sh`, `restore.sh`,
`pyproject.toml`, and this file):

```bash
git clone <PUBLIC_REPOSITORY_URL> repo
cd repo/<PUBLISHED_ARTIFACT_FOLDER>
```

Every command below is run from that artifact folder. All paths in the scripts,
README, this file, and output files are relative to it; code anchors paths on
`Path(__file__)` or the current directory.

## 2. Environment and setup actually used

The recorded run was on Debian GNU/Linux 12 (bookworm), Linux kernel
6.8.0-155-generic, x86_64. It used CPython 3.12.14 (`main, Sep 19 2026, GCC
12.2.0`), uv 0.6.14, and bash. No apt package was installed during the recorded
run, and no compiler or GPU toolchain was used. The host exposed 112 logical
CPUs and 1 TiB RAM; the computation is tiny and CPU-only. There was no GPU,
CUDA, or VRAM (`nvidia-smi` was absent).

For a fresh Ubuntu host, install only the standard tools needed to clone and
fetch packages if they are missing:

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates
```

Install the pinned uv 0.6.14 from the official standalone uv release, and check
`uv --version` prints `0.6.14`. Python 3.12.14 is then supplied by uv for the
project virtual environment; a system Python or build toolchain is not needed
because the pinned dependencies are wheels. uv may download its CPython 3.12.14
toolchain and the wheels if they are absent; no data archive, model, or
checkpoint is downloaded.

Create the virtual environment and install all 18 pinned packages:

```bash
bash install.sh
```

`install.sh` runs, from its own directory:

```bash
uv venv .venv --python 3.12.14
uv pip install --python .venv/bin/python -r requirements.lock
```

Verify the interpreter and that the installed versions exactly match
`pyproject.toml` and `requirements.lock`:

```bash
.venv/bin/python --version
uv pip freeze --python .venv/bin/python
```

Expected interpreter line: `Python 3.12.14`. A final re-check of `bash install.sh`
exited 0 in 0.46 s and left the 18 pins unchanged. Expected freeze (18 packages,
sorted below; the recorded `.venv` was 283 MB, and the final reinstall measured
273 MB on disk):

```
certifi==2026.11.20
charset-normalizer==3.5.3
contourpy==1.4.0
cycler==0.12.1
fonttools==4.69.1
idna==3.22
kiwisolver==1.5.1
loguru==0.8.0
matplotlib==3.11.2
numpy==2.6.0
packaging==26.4
pillow==13.0.0
pyparsing==3.3.4
python-dateutil==4.0.0
requests==2.34.2
scipy==1.18.1
tzdata==2026.6
urllib3==2.8.1
```

The same 18 pins appear in `[project].dependencies` in `pyproject.toml`
(`name = "askubuntu-count-reconciliation"`, `version = "1.0.0"`,
`requires-python = ">=3.12,<3.13"`).

### Data, downloads, keys, environment variables

- No dataset archive, model, or checkpoint was downloaded during the recorded
  run. The 1.07 GB `askubuntu.com.7z` archive was not fetched.
- Five staged files from dependency artifact `art_yKVwfj3GK0je` are already
  present under `dep/results/`, read through the relative constant
  `DEP_SUBDIR = "dep/results"` in `src/config.py`:
  `data_summary.json`, `archive_identity.json`,
  `calibration_live_api_probe.json`, `parser_audit.json`, `parser_audit.csv`.
  Their SHA-256 digests are checked at run start and must be:
  ```
  983c34a0f33def7c1018aa69368f512d1000782407d8c49ea0b9f66beff9fecc  data_summary.json
  c75918d3abeb3f8c6d3d71e18215464ad924c4d958cc5519416ec76ba5f99894  archive_identity.json
  49e552c11a3dbe274213e080272bf9df754c79965dd83a2b24d0317b6d9cf546  calibration_live_api_probe.json
  337d75a33d92a974aa9e41d8e0765c47418480d481d9614d7015fb3f599db942  parser_audit.csv
  e6ba0bb01fa3acf5e60e1e6e8392cca357407b332ed827ff8ad59b0aa8fe8936  parser_audit.json
  ```
- No API key was used, and no experiment-specific environment variables were
  set. In particular, no Stack Exchange key is required: the public quota is
  300 requests/day per IP. Standard HTTPS network access is needed for the 19
  Stack Exchange requests (and for uv setup if anything must be fetched).
- No user-uploaded data was used. The seed is fixed at `20261229` in
  `src/config.py`; the 200 sample IDs are deterministic SHA-256 order keys
  `sha256("20261229:<question Id>")`. All protocol constants live in
  `src/config.py`.

## 3. Commands in the recorded order, with results and runtimes

Run these from the artifact folder after `bash install.sh`.

### Offline unit tests

```bash
.venv/bin/python tests/test_offline.py
```

Final last-check output ends with `Ran 22 tests in 1.200s` and `OK` (total wall
time 3.36 s). The tests use synthetic fixtures covering every verdict branch and
exact reconstruction parity; they make no API calls.

### Smoke test (small test setting; no live traffic)

```bash
.venv/bin/python method.py --smoke
```

Final output: `smoke verdict=supported reason=all_gates_pass`, `smoke
examples=10 out_file=test_run/full_method_out.json`; its log records
`elapsed_s=0.048 verdict=supported reason=all_gates_pass fixture_calls=19`.
Total wall time 5.65 s. It writes only `test_run/`, which is transient and
ignored.

### Production live census (recorded once on 2026-12-29 UTC)

```bash
.venv/bin/python method.py
```

The recorded run started at 2026-12-29T22:07:41Z, completed at 22:07:47Z, and
logged `elapsed_s=6.142 verdict=supported reason=all_gates_pass
rule_step=rule_6_supported`. It made 19 sequential requests, all HTTP 200, all
attempt 1, 0 retries, and 0 backoff sleeps. Observed quota went from 176 to
159, with minimum 159, out of the 300-per-day limit.

Expected headline results (exactly as recorded):

- Census totals: O(E0)=407,973, O(E1)=408,122, O(E2)=408,136, O(C)=408,150,
  each matching its reference with residual 0.
- Dump D=414,451; absent D-O(E0)=6,478; added O(C)-O(E0)=177; gap
  D-O(C)=6,301; deltas [149,14,14], sum 177; all closure residuals 0.
- Deletion sample: k=5; reference share 0.015630315767123256; expected count
  3.126063153424651; exact binomial 95% interval [0,7] (coverage
  0.9859019833169893); exact hypergeometric interval [0,7] (coverage
  0.9859248775543671); both contain k.
- Verdict: `supported`, reason `all_gates_pass`, rule step `rule_6_supported`,
  12 of 12 gates passing, no gate failures.

This writes `results/` and `logs/run.log`: `api_requests.jsonl` (19 raw records),
`settings.json`, `totals.json`, `arithmetic.json`, `deletion_sample.json`,
`boundary_diagnostics.json`, `gates.json`, `verdict.json`, `quota_ledger.json`,
`preflight.json`, `artificial.json`, `provenance.json`, `metadata_core.json`,
`api_status.json`, `dep_info.json`, and `checks.txt` (17 lines: 12 gates, 4 epoch
totals, 1 verdict-rule line). It also writes the metadata title/summary files
and figure metadata used at finalization.

The run is valid only on UTC date 2026-12-29 and while the live public counts
still match the reference totals. Rerunning consumes quota and can return
`cannot_tell` on a different date, quota exhaustion, backoff, or changed live
totals. The retained raw ledger and offline audit do not need live calls.

### Finalization

```bash
.venv/bin/python method.py --finalize
```

The recorded finalize run wrote `full_method_out.json` (98 KB; exact 100,208
bytes), containing 10 examples: 1 summary example and 9 actual API response
examples. Its metadata has the title, the long reader-facing summary, all 17
check lines, the 3 recorded deviations, the paper figure list, and evidence file
hashes. Schema validation must print `Validation PASSED`.

### Offline audit

```bash
.venv/bin/python results/audit_from_logs.py
```

Final run output: `audit ok=true verdict=supported reason=all_gates_pass
ledger_records=19 checks=40`, wall time 1.77 s. It recomputes totals, arithmetic,
sample, boundary, gates, verdict, checks, metadata, and evidence hashes from the
raw ledger and staged dependency files with no API calls; it writes
`results/audit_result.json` and `results/audit_result.sha256`. All 40 equalities
pass.

### Independent raw-ledger re-derivation (stdlib-only, different code path)

```bash
.venv/bin/python results/rederive_headline.py
```

Final run output (wall time 0.11 s):

```
rederive headline: verdict=supported/all_gates_pass rule=rule_6_supported gates=12/12 k=5 intervals=binom [0, 7] hyper [0, 7] all_statement_checks=True published_crosschecks=True placebos_failed_as_expected=True
```

It reads `results/api_requests.jsonl` and the five raw dependency files directly,
uses no pipeline/scipy quantile code, and computes both 95% intervals with exact
`fractions.Fraction` probabilities. It writes `results/rederive_headline.json`
(17 KB). All 38 statement checks and all published cross-checks are true; the
largest published floating-point difference is 7.9678e-13. Negative controls
must fail: k=15 falls outside [0,7] and fails the sample gate
(`not_supported absent_count_outside_exact_95pct_interval`); constant totals
408,150 at all four dates fail the totals gate (`cannot_tell totals_mismatch`).
It also independently confirms the boundary evidence, quota counts, all 12 gate
booleans, the verdict, and the 3 recorded deviations.

### Paper figure regeneration

```bash
.venv/bin/python /ai-inventor/.claude/skills/aii-fig-gen/charts/scripts/chart_gen.py \
  --spec figures/askubuntu_count_reconciliation.spec.json \
  --out figures/askubuntu_count_reconciliation
```

This writes `figures/askubuntu_count_reconciliation.pdf` and `.png` from the
five values [414451,407973,408122,408136,408150]. The plotted values are in
`results/askubuntu_count_reconciliation.csv`; the caption is
`results/figure1_caption.txt`; figure metadata is `results/figures.json`. The
spec is `figures/askubuntu_count_reconciliation.spec.json`.

### Card figure regeneration

```bash
.venv/bin/python /ai-inventor/.claude/skills/aii-fig-gen/charts/scripts/chart_gen.py \
  --spec card/figure_spec.json \
  --out card/figure --card
```

Final run printed `{"ok": true, "written": ["card/figure.pdf", "card/figure.png"]}`
in 2.55 s. `card/figure.png` (83 KB) is the slide figure: a horizontal waterfall
with April 2024 data dump 414,451, missing from current count -6,478, newer
questions added +177, and current count on 29 Dec 2026 408,150. Blue bars mark
the two totals; orange subtracts; green adds; grey lines join the steps; the
horizontal axis is labelled `Questions (count)` with ticks 0, 200k, 400k.

### Mini and preview outputs

```bash
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_format_mini_preview.py \
  --input full_method_out.json
```

Final run printed `Generated 3 versions`, with Full (10 items),
Mini (3 items), Preview (3 items, truncated), wall time 1.01 s. Sizes after the
run: `full_method_out.json` 98 KB, `mini_method_out.json` 76 KB,
`preview_method_out.json` 59 KB. All are far below the 100 MB File Size Check
limit, so no splitting was needed.

### Schema validation

These use the aii-json skill's validator; on the recorded host it ran with
Python 3.12.14 and had jsonschema 4.25.1 available outside the experiment venv.
The experiment's own pinned dependency list remains the 18 packages above.

```bash
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py \
  --format exp_gen_sol_out --file full_method_out.json
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py \
  --format exp_gen_sol_out --file mini_method_out.json
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py \
  --format exp_gen_sol_out --file preview_method_out.json
```

Final runs printed `Format: exp_gen_sol_out` and `Validation PASSED` for each
(wall times 1.43, 1.42, and 1.38 s). The same command on
`test_run/full_method_out.json` after the smoke test also printed `Validation
PASSED` in 1.42 s.

### Last-check commands and file sizes

Final checks also ran:

```bash
bash -n install.sh
bash -n restore.sh
ls -lh full_method_out.json mini_method_out.json preview_method_out.json
```

All three method outputs stay under 100 MB (98 KB, 76 KB, 59 KB). Offline tests
ran with input only from staged dependencies; smoke used synthetic responses;
the final live output is the recorded 19-request run, and audit/rederive check
it without live calls.

### Full restore wrapper

`restore.sh` contains, from its own directory:

```bash
bash install.sh
.venv/bin/python method.py
.venv/bin/python method.py --finalize
.venv/bin/python results/audit_from_logs.py
```

Its syntax was checked. The wrapper itself was not rerun during the final checks,
because it repeats the live 19-request census and consumes quota; the smaller
test setting (`--smoke`) and the offline checks above verify the non-live path.
On a date and quota where the live census is allowed, the wrapper reproduces the
full sequence.

## 4. Where the numbers and outputs appear

There is no separate paper PDF; the reader-facing report is `README.md`, and the
machine-readable report is `full_method_out.json`.

- `README.md` Overview, Data and protocol, Live census and arithmetic closure,
  Checks table, Deletion-sample check, API preflight and quota, Boundary todate
  diagnostics, Deviations and limitations, and Figure sections contain the same
  totals, 6,478/177/6,301 closure, k=5 and [0,7] intervals, 19 requests, quota
  176 to 159, and the 3 deviations.
- `full_method_out.json` metadata carries the title, summary, 17 checks,
  deviations, paper figure metadata, and evidence file hashes; its 10 examples
  are the actual census/batch/preflight responses.
- `results/verdict.json`, `totals.json`, `arithmetic.json`,
  `deletion_sample.json`, `boundary_diagnostics.json`, `gates.json`, and
  `checks.txt` hold the detailed evidence; `results/audit_result.json` records
  the 40 equality checks; `results/rederive_headline.json` records the 38
  independent statement checks and the two failed negative controls.
- Figure 1 appears in `README.md` (Figure section) and in
  `full_method_out.json` metadata (figure metadata and caption): horizontal bars
  for dump D=414,451 and live census E0=407,973, E1=408,122, E2=408,136, C=408,150.
- The slide card is `card/figure.png` (waterfall) with question, explanation,
  caption, setup, and review fields in `.terminal_claude_agent_struct_out.json`.
- The final structured output is
  `.terminal_claude_agent_struct_out.json`, with expected files `method.py`,
  `full_method_out.json`, `mini_method_out.json`, `preview_method_out.json`,
  and `reproducibility.md`.
