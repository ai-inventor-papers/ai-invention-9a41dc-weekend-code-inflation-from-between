# Reproducing the Ask Ubuntu weekend question-length study

This file gives the complete command sequence used to build the published outputs from the ten public Internet Archive releases of the Ask Ubuntu Stack Exchange archive. All commands are run from the top-level repository folder that contains `README.md`, `method.py`, `install.sh`, and `pyproject.toml`. Paths below are relative to that folder. The only absolute paths are the paths of the published aii skill scripts used for validation and rendering.

The reproduction downloads public archives, inspects their XML, counts eligible questions posted before the April 7, 2024 cutoff, runs two fixed calibration records, runs one 200-question parser audit when the deep analysis slice is analyzed, and computes bootstrap contrasts. It needs network access to Internet Archive (`archive.org`). No API key, credentials, or study environment variable is required, and no provider or live site API call is made.

## Environment and hardware recorded in the run

- Operating environment: Linux kernel `6.8.0-155-generic`, `x86_64`, Debian GNU/Linux 12 userland inside a container. The Ubuntu instructions below use only portable Python and apt prerequisites and apply to Ubuntu 22.04 or 24.04.
- Hardware: CPU-only, no GPU and no VRAM. The run's cgroup quota was 2 CPU cores and 16 GiB RAM (the host exposed 112 logical cores). The observed workspace volume was ample; allow at least about 10 GB free disk, because the largest compressed archive is about 1.15 GB and its extracted `Posts.xml` plus `PostHistory.xml` is about 4.5 GB.
- Python: CPython `3.12.14` in `.venv`.
- Environment manager: `uv 0.6.14`.
- Packages: 31 exact pinned distributions in `pyproject.toml` and `requirements.lock`: `backports-zstd==1.9.0`, `brotli==1.2.1`, `certifi==2026.11.20`, `charset-normalizer==3.5.3`, `contourpy==1.4.0`, `cycler==0.12.1`, `fonttools==4.69.1`, `idna==3.22`, `inflate64==1.1.1`, `kiwisolver==1.5.1`, `loguru==0.8.0`, `lxml==6.2.1`, `markdown==3.11.5`, `matplotlib==3.11.2`, `multivolumefile==0.2.3`, `numpy==2.6.0`, `packaging==26.4`, `pillow==13.0.0`, `psutil==7.2.2`, `py7zr==1.1.5`, `pybcj==1.0.8`, `pycryptodome==4.8.1`, `pyparsing==3.3.4`, `pyppmd==1.3.3`, `python-dateutil==4.0.0`, `requests==2.34.2`, `scipy==1.18.1`, `tenacity==9.2.1`, `texttable==1.7.7`, `tzdata==2026.6`, and `urllib3==2.8.1`. `uv pip freeze --python .venv/bin/python` matched the lock file exactly; `jsonschema==4.25.1` was additionally present in the system Python used only for schema validation, not as a study dependency.
- Parallelism: the sweep command used `--workers 2`; the range downloader used 96 concurrent HTTP workers. These are fixed settings, not hardware demands.
- No extra system service, database, GPU driver, CUDA, or browser is needed. `python3-jsonschema` is used only by the aii-json schema checker.

## 1. Ubuntu prerequisites, clone, and environment

On an Ubuntu machine with network access:

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3-jsonschema

# Install uv, then select the version recorded in the run.
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv self update 0.6.14
uv --version

# Clone the published repository and enter its top-level folder.
git clone REPOSITORY_URL askubuntu-weekend-question-length
cd askubuntu-weekend-question-length
```

Replace `REPOSITORY_URL` with the published repository address. The folder name above is only a suggestion; any checkout folder works.

Create the recorded environment. `bash install.sh` runs `uv venv .venv --python 3.12` and installs `requirements.lock`; the commands below show the same creation with the recorded CPython patch `3.12.14`:

```bash
uv python install 3.12.14
uv venv .venv --python 3.12.14
uv pip install --python .venv/bin/python -r requirements.lock

./.venv/bin/python --version
uv pip freeze --python .venv/bin/python | LC_ALL=C sort -f \
  | diff -u <(LC_ALL=C sort -f requirements.lock) -
```

Expected: Python `3.12.14`, `uv 0.6.14`, and an empty diff with exit code 0. On a fresh machine, `bash install.sh` is the simpler equivalent front door command; it asks for Python `3.12` and resolved to `3.12.14` in the recorded run. `python3` on Ubuntu 24.04 is Python 3.12; the aii-json validation script needs `jsonschema`, which `python3-jsonschema` supplies.

## 2. Data sources and fixed settings

The sweep processes these ten official Internet Archive identifiers in this chronological order:

1. `stackexchange_20240630_revised`
2. `stackexchange_20240930`
3. `stackexchange_20241231`
4. `stackexchange_20250331`
5. `stackexchange_20250630_rev2`
6. `stackexchange_20250930`
7. `stackexchange_20251231`
8. `stackexchange_20260331`
9. `stackexchange_20260630`
10. `stackexchange_20260930`

For each identifier, `src/download_release.py` reads the item metadata at `https://archive.org/metadata/ITEM` and the public `askubuntu.com.7z` download from Internet Archive item servers in 2 MiB ranges. `src/extract_release.py` lists the 7z members, extracts only `Posts.xml` and `PostHistory.xml`, records listing sizes and SHA-256 hashes of the extracted files, and removes the compressed archive after verified extraction. `scratch/download` and `scratch/extract` are transient; no downloaded archive or extracted XML remains after a completed sweep. Downloaded bytes are untrusted data: the pipeline only parses the XML with `lxml`, never executes anything from `scratch/`, and keeps the repository scripts separate from the download folders.

Fixed settings in `src/config.py` and `results/settings.json`:

- cutoff epoch `1712475834` (UTC `2024-04-07T07:43:54Z`); eligible questions are `PostTypeId=1` with `CreationDate` epoch strictly below that cutoff, excluding artificial Ids `1000000001` and `1000000010`.
- required eligible count `408150`.
- weekend means Saturday or Sunday in the UTC date of `CreationDate`; weekday is Monday through Friday.
- bootstrap seed `20261229`, audit sample seed `20261229`, pooled bootstrap draws `10000`, paired account-cluster bootstrap draws `10000`.
- parser audit sample size `200`, minimum agreement `190`, tolerances code at most 2, raw at most 2, prose at most 1; sampled from single-body-revision questions by ascending SHA-256 of the string `<seed>:<question Id>`.
- temporally close strata window `1209600` seconds (14 days); boundary window `604800` seconds (7 days).
- contrast thresholds: raw, code, or outside difference at least 20 characters, prose at least 5 words, code-share difference at least 0.02; each stratum set needs at least 300 qualifying strata; paired share interval half-width at most 0.02.
- body-edit types chosen for this slice: `[5, 8]`; literal type-2 rows route to Posts.Body when there is no chosen body edit, and an edited route renders the lowest-id type-2 Markdown body with python-markdown `fenced_code` then counts HTML. Type 24 is not treated as a body revision here because its measured text length is below the 100-character policy. The analyzed route counts are 217973 rendered initial Markdown, 190184 Posts.Body single-body-revision, and 0 fallback rows.

The protocol requires a release to qualify only when its eligible count is exactly `408150`, both calibration records are exact, and its parser audit has at least 190 agreements among exactly 200 audited questions. If no release qualifies, the formal verdict is `cannot_tell`; the latest release `stackexchange_20260930` is then analyzed only as exploratory. These rules are not waived during exploratory analysis.

## 3. Preflight, sweep, and finalization commands

Run the metadata-only preflight first. It reads the Internet Archive metadata for all ten identifiers and writes `results/preflight.json`:

```bash
./.venv/bin/python method.py --preflight
```

Run the chronological ten-release sweep. The recorded invocation was:

```bash
./.venv/bin/python method.py --sweep --workers 2
```

Its defaults and every logged per-release step used `--draws 10000 --seed 20261229 --audit-n 200 --workers 2`; the fully explicit equivalent is:

```bash
./.venv/bin/python method.py --sweep --workers 2 --draws 10000 --seed 20261229 --audit-n 200
```

The sweep checks each archive's declared size, SHA-1, and modification time, verifies the downloaded SHA-256, extracts only the two XML members, scans eligible questions, checks both calibration records, and records one JSON result per release under `results/releases/`. It resumes finished releases from those files and stage arrays in `checkpoints/`; add `--force` only to recompute finished releases. The recorded sweep reported elapsed `4196.6` seconds. Known analysis stage times were 82.44 s for the Posts scan, 35.82 s for the full PostHistory scan, 74.67 s for stage-3 build and render, 15.72 s for the parser audit, 206.53 s for pooled contrasts, 10.0 s for strata, 10.04 s for paired bootstrap, and 236.79 s for analysis (sum 672.01 s). All stage arrays are keyed by analyzed release item and archive SHA-1.

Build the aggregate support files and the full output. The recorded run called the two stages directly:

```bash
./.venv/bin/python src/finalize.py --aggregate
./.venv/bin/python src/finalize.py --assemble
```

The front-door equivalent, named in README, runs both:

```bash
./.venv/bin/python method.py --finalize
```

`--assemble` reads the committed `results/writer_prose.json` and `figures/figures_manifest.json` and writes `full_method_out.json` once. It also writes the aggregate support files used by later checks. The final recheck of `method.py --finalize` wrote `full_method_out.json` at 293,549 bytes with relative evidence paths and no checkout root string. If regeneration from another checkout emits your checkout path in JSON or log text (the smoke run does so for paths under `test_run/`), replace that checkout root string by `.` in the generated JSON and log files before publication. This only shortens path strings and does not change any count, statistic, or verdict. Check that no checkout path remains with a text search for the current folder name before submitting.

## 4. Synthetic small test run

The smoke harness executes the scan, routing, calibration, parser audit, pooled bootstrap, strata, paired bootstrap, diagnostics, verdict, checks, and output-example stages on a tiny synthetic fixture inside `test_run/`. It never writes the production `full_method_out.json`. It uses 68 synthetic eligible questions, 40 pooled draws, 20 paired draws, and audit size 20, with deliberately unmatched calibration constants so the synthetic audit gate cannot pass. The original recorded harness run took 16.0 seconds; the final recheck took 1.89 seconds.

```bash
./.venv/bin/python src/smoke_harness.py
```

Expected: `test_run/full_method_out_test.json` (160,350 bytes after checkout-path sanitation in the final recheck) and synthetic results under `test_run/`. `test_run/checkpoints/` is the regenerable synthetic smoke-run cache marked `delete: regenerable` in the manifest; this same smoke command restores it. This is the small-setting check of the full pipeline for machines that should not repeat the multi-minute archive sweep.

## 5. Figures and card rendering

Render the main forest figure from the committed spec. `chart_gen.py` is an aii-fig-gen skill script, so its command names the script by its full skill path:

```bash
./.venv/bin/python /ai-inventor/.claude/skills/aii-fig-gen/charts/scripts/chart_gen.py \
  --spec figures/weekend_raw_length_contrasts.spec.json \
  --out figures/weekend_raw_length_contrasts
```

This writes `figures/weekend_raw_length_contrasts.pdf` and `.png` from `results/weekend_raw_length_contrasts.csv` values. The four plotted rows are pooled raw difference `-5.0` with interval `[-9, -3]` (half-width 3.0), topic-all `+1.5` with `[-3, 7]` (half-width 5.0), topic-close `+3.0` with `[-5, 12]` (half-width 8.5), and metadata strata `-1.5` with `[-9, 6]` (half-width 7.5). Only the pooled row is a filled blue point because its interval excludes zero; the other rows are hollow grey points. The pooled magnitude is below the 20-character threshold, so no protocol-decided contrast exists. The code-share contrasts are all zero with zero-width intervals, and the misleading zero-width forest was deliberately not rendered; `results/weekend_code_share_contrasts.csv` holds their numeric table.

Render the slide card from `card/figure_spec.json`:

```bash
./.venv/bin/python /ai-inventor/.claude/skills/aii-fig-gen/charts/scripts/chart_gen.py \
  --card --spec card/figure_spec.json --out card/figure
```

This writes `card/figure.pdf` and `card/figure.png`. The top bars use the Questions axis to show the latest archive count 408,157 beside the required count 408,150; the bottom bars use the Characters without spaces axis to show typical weekday and weekend question lengths, 407 and 402 characters without spaces. A font-weight warning for CMU Serif is harmless; the renderer still writes both files and exits 0.

## 6. Independent headline re-derivation

The re-derivation script reads the kept stage arrays in `checkpoints/`, archive records, `results/paired_strata.csv`, and `results/parser_audit.csv`, recomputes the published headline numbers directly, and compares them. Recorded elapsed time was 231.89 seconds and all 100 comparisons matched; the parser-audit recount read 200 rows with 194 agreements.

```bash
./.venv/bin/python results/rederive_headline.py
```

Expected output file: `results/rederive_headline.json`, with `all_published_headline_numbers_match` equal to `true`, `n_comparisons` equal to `100`, `audit_recount.rows` equal to `200`, `audit_recount.agree` equal to `194`, and `elapsed_s` about `231.89`. The log is `results/rederive_headline.log` and the recorded process exit file records value 0. The script needs the kept `checkpoints/stackexchange_20260930/` arrays (`stage1.npz`, `stage3.npz`, metadata, vocab, captured calibration records, and audit texts). Those expensive arrays stay on the run volume and are excluded from repository upload by the manifest keep decision; after a fresh sweep they are regenerated. If a checkout omits them, the re-derivation command cannot run until the sweep recreates them.

## 7. Mini and preview files, and schema validation

Generate the mini and preview renditions from the full output. These commands name the aii-json script by its full skill path as required:

```bash
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_format_mini_preview.py \
  --format exp_gen_sol_out --input full_method_out.json

python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py \
  --format exp_gen_sol_out --file full_method_out.json

python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py \
  --format exp_gen_sol_out --file test_run/full_method_out_test.json
```

Expected files in the final recheck: `mini_method_out.json` (181,892 bytes), `preview_method_out.json` (101,853 bytes), and the unchanged full output (293,549 bytes). Both schema checks must print `Validation PASSED` and exit 0. In the recorded run the checker was executed with the aii-json skill's supplied Python environment because its bundled `jsonschema` dependency was present there; on Ubuntu the `python3-jsonschema` package plus `python3` gives the same check. If `python3` on an older Ubuntu lacks Python 3.12 syntax support, run the checker with Ubuntu's Python 3.12. The formatter has no third-party runtime requirement beyond its standard-library fallback. No schema validation failure is present in the recorded run.

## 8. What a successful reproduction produces

After the ten-release sweep, no release equals the required 408,150 eligible questions. The chronological eligible counts are:

| Release | Eligible questions before cutoff | Difference from 408,150 |
|---|---:|---:|
| `stackexchange_20240630_revised` | 412,383 | +4,233 |
| `stackexchange_20240930` | 411,830 | +3,680 |
| `stackexchange_20241231` | 402,854 | -5,296 |
| `stackexchange_20250331` | 409,492 | +1,342 |
| `stackexchange_20250630_rev2` | 409,020 | +870 |
| `stackexchange_20250930` | 408,824 | +674 |
| `stackexchange_20251231` | 408,637 | +487 |
| `stackexchange_20260331` | 408,427 | +277 |
| `stackexchange_20260630` | 408,283 | +133 |
| `stackexchange_20260930` | 408,157 | +7 |

All ten releases pass both calibration records (10 of 10 calibrations pass). No release satisfies the qualifying conjunction of exact count, exact calibration, and parser audit, so the sweep conjunction check is `FAIL_NO_QUALIFYING_RELEASE`. The formal verdict is `cannot_tell` with sole gate failure `count_gate`; the exploratory nonprotocol category if gates are ignored is `no_difference_if_gates_ignored`.

The analyzed latest archive `stackexchange_20260930` records 425,349 total question rows, 408,157 eligible pre-cutoff questions, 17,192 post-cutoff question rows, 0 missing-date rows, and 0 artificial rows seen. Weekday and weekend counts are 304,354 and 103,803; 8,189 rows have no owner; 408,152 questions have a share-defined measure (304,350 weekday, 103,802 weekend). Boundary counts are 190 questions in the last 7 days before cutoff, 162 in the first 7 days after cutoff, and 0 exactly at cutoff. The analyzed archives pass the calibration gate 2 of 2, parser audit 194 of 200 agreements (mismatch Ids 1071847, 1334171, 1404105, 1068664, 898718, 1456329), strata counts 23,686 topic qualifying and share-defined, and 7,825 close qualifying and share-defined, all at least 300; paired share half-widths are 0 and 0, at most 0.02. These are the five one-line gates in `results/checks.txt`: `count_gate` FAIL, `calibration_gate` PASS, `parser_audit_gate` PASS, `strata_count_gate` PASS, `paired_interval_gate` PASS. There are 53 checks in total, all other checks pass.

Exploratory pooled results, with 10,000 draws at seed 20261229:

- raw visible characters: weekday median 407, weekend 402, difference -5, interval `[-9, -3]`, half-width 3;
- code characters: both medians 0, difference 0, interval `[0, 0]`, half-width 0;
- outside characters: weekday 349, weekend 347, difference -2, interval `[-4, 0]`, half-width 2;
- prose words: weekday 74, weekend 74, difference 0, interval `[-1, 1]`, half-width 1;
- code share: both 0, difference 0, interval `[0, 0]`, half-width 0.

Exploratory account-cluster paired raw differences, also 10,000 draws at seed 20261229:

- topic-all: difference +1.5, interval `[-3, 7]`, half-width 5, 23,686 strata and 9,536 owners;
- topic-close: difference +3.0, interval `[-5, 12]`, half-width 8.5, 7,825 strata and 4,254 owners;
- metadata: difference -1.5, interval `[-9, 6]`, half-width 7.5, 7,003 strata and 5,699 owners;
- all paired code-share differences and half-widths are 0.

No exploratory contrast is protocol-decided; `decisive_against` is false and `any_decided_contrast` is false. Five recorded deviations are listed in the metadata and README: no release meets the gate conjunction; the latest slice question count exceeds the required 408,150 by 7; the exploratory fallback gate failure remains on `stackexchange_20260930`; the single-body-revision audit mask uses body-edit types `[5, 8]` with the literal type-2 mask also checking 190,184 ids identically; and exploratory contrasts were computed after the gate failure without waiving thresholds or changing the formal verdict. These deviations are not errors and do not alter the formal conclusion.

## 9. Final quick checks against the final files

The following are cheap checks that do not repeat the archive sweep:

```bash
grep -E '^(count_gate|calibration_gate|parser_audit_gate|strata_count_gate|paired_interval_gate|sweep_completeness|sweep_gate_conjunction|formal_vs_exploratory_labeling)' results/checks.txt
./.venv/bin/python src/smoke_harness.py
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py --format exp_gen_sol_out --file full_method_out.json
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py --format exp_gen_sol_out --file test_run/full_method_out_test.json
```

Expected gate lines are the five shown above plus `sweep_completeness` PASS (10 of 10 verified and calibrated), `sweep_gate_conjunction` FAIL_NO_QUALIFYING_RELEASE, and `formal_vs_exploratory_labeling` APPLIED. The smoke harness took 16.0 seconds in the original recorded run and 1.89 seconds in the final recheck, and both schema checks passed. No command in this list modifies the production numeric results. The larger sweep and re-derivation commands are deterministic given the fixed seeds, archive metadata hashes, and the pinned environment; they are described in sections 3 and 6 above and were run once against the final files during the recorded session.
