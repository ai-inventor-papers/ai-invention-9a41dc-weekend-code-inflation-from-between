# Reproducing the weekend code-share study

This document reproduces one small study on a pinned Ask Ubuntu Stack Exchange dump. It tests whether weekend code share falls relative to weekday code share for the same asker and topic tag, beyond what random within-stratum weekday/weekend label reassignment produces. The final verdict is `cannot_tell` because two decisive gates failed.

All paths below are relative to the repository root, the folder containing this file. They are anchored to `Path(__file__)` for any reimplementation; no machine-specific path is required. Run every command from that folder.

## Environment and data

Recorded run environment: Linux x86_64 kernel 6.8.0-155-generic, 2 CPU quota, 16 GiB RAM limit, no GPU. No apt packages were installed. `uv` and `curl` are required; the project's `.venv` uses Python 3.12.14. A full pinned run took 502.34 s wall time (the log reports 502.4 s), with 1.57 GB peak resident memory, from 2026-12-29T14:45:04Z to 2026-12-29T14:53:26Z.

`pyproject.toml` and `requirements.txt` pin all installed dependencies to exact versions:

```text
backports-zstd==1.9.0
brotli==1.2.1
inflate64==1.1.1
loguru==0.8.0
markdown==3.11.5
multivolumefile==0.2.3
numpy==2.6.0
pandas==3.1.2
psutil==7.2.2
py7zr==1.1.5
pyarrow==27.0.0
pybcj==1.0.8
pycryptodome==4.8.1
pyppmd==1.3.3
python-dateutil==4.0.0
texttable==1.7.7
tzdata==2026.6
```

`uv.lock` records the resolved dependency graph. The reproduced pipeline needs no API key or credential name; its only network download is the plain public pinned archive at `https://archive.org/download/stackexchange/askubuntu.com.7z`, expected to be 1,071,610,861 bytes with SHA-1 `15102a3bfa4578cd67ed34df8952ed5064184c7a`, MD5 `eb73b916968b8580e10f208941991eb3`, and metadata epoch 1712475834 (2024-04-07T07:43:54Z). A separate live Stack Exchange API check was diagnostic-only during preparation and is not part of this reproduction; it does not enter any gate, measure, or verdict. The archive download goes to `scratch/`, and extraction creates `scratch/extracted/Posts.xml` and `scratch/extracted/PostHistory.xml`; the scratch directory is disposable and is not published.

## Step 1: Install and enter the project

Clone the public GitHub repository that contains this folder, then change into that folder (the repository root containing this file). Create the environment and install the pinned dependencies with either of these equivalent commands:

```bash
uv sync
```

```bash
uv venv --python 3.12 .venv
uv pip install -r requirements.txt
```

Verify the interpreter and a key import:

```bash
.venv/bin/python --version
.venv/bin/python -c "import numpy, pandas, pyarrow, markdown, py7zr, loguru, psutil; print('imports ok')"
```

## Step 2: Run unit tests

```bash
uv run python -m unittest discover -s tests -v
```

All 20 component tests should pass.

## Step 3: Run the small synthetic test

This is the small test setting used to check the complete pipeline without downloading the archive:

```bash
uv run python tests/make_fixture.py
uv run method.py --posts-xml tests/fixture/Posts.xml \
  --posthistory-xml tests/fixture/PostHistory.xml \
  --expected-questions 644 --out-dir tests/test_outputs \
  --checkpoint-dir tests/test_checkpoints \
  --log-file tests/test_outputs/method_test.log \
  --run-label synthetic_fixture
```

The synthetic fixture has 644 kept questions, passes the prerequisite gates (including calibration, question count, and parser audit), returns verdict `no_difference`, and writes its JSON, parquet, CSV, NPZ, and audit files under `tests/test_outputs/`. It took about 2.5 s with 0.14 GB peak memory when its checkpoints were rebuilt; the final rerun with matching checkpoints took 0.4 s with 0.16 GB peak memory.

## Step 4: Run the full pinned study

The full run automatically downloads and extracts the pinned archive when `scratch/` is absent, verifies byte count, SHA-1, and MD5 and records the pinned metadata epoch, streams the XML files, measures bodies, runs the calibration and parser audits, evaluates gates, computes strata and permutation diagnostics, validates, and writes `results/`. It needs roughly 1 GB for the archive download and about 5 GB of scratch space; checkpoints are reusable.

```bash
uv run method.py \
  --seed 20261229 --draws 10000 \
  --snapshot-epoch 1712475834 --expected-questions 408150 \
  --min-strata 300 --tail-threshold 0.025 --code-share-threshold -0.02 \
  --close-window-seconds 1209600 --audit-n 200 --audit-min-agree 190 \
  --audit-code-tol 2 --audit-prose-tol 1 \
  --run-label full_pinned_dump
```

These flags equal the protocol defaults. The recorded production run used `.venv/bin/python method.py --run-label full_pinned_dump` in the background after the same installation; the explicit command above is equivalent and also restores any missing checkpoints. In pinned or archive mode the pipeline reads `metadata_summary.txt` and `metadata_method_notes.txt` automatically and places their prose in `metadata.summary` and `metadata.method_notes`. Use `uv run method.py --help` for all options; `--no-resume-measure` and `--no-resume-progress` force full recomputation.

A complete run should finish with verdict `cannot_tell` and these decisive results: both calibration question numbers (1509657 and 1509701) are absent from the dump; the filtered question count is 414,451 versus planned 408,150 (surplus 6,301); the parser audit agrees on 194 of 200 audited questions against a threshold of 190 and passes; the 10,000-draw permutation null (seed 20261229) has median, mean, minimum, maximum, and 2.5th/97.5th percentiles equal to 0.0 for every stratum set; the observed unweighted median paired difference is 0.0 for every set.

## Step 5: Independently re-derive headline numbers

Run the separate audit script, which reads raw result tables and the archive rather than aggregated metadata fields:

```bash
uv run python results/verify_headline_numbers.py > results/independent_headline_check.stdout.log 2> results/independent_headline_check.stderr.log
```

It takes about 30 s and writes `results/independent_headline_check.json` (6,197 bytes). Independently re-derived from raw files are: archive byte count, SHA-1 and MD5; extracted member sizes; raw XML question row count, tag format, owner missing count, and creation bounds; parquet row count, missing owner, zero raw rows, eligible count, tag membership and owner-tag key totals, distinct tags, zero code-character fraction, positive code-share rows, route and fallback counts, measure invariants, sample fingerprint, and absent calibration question numbers; parser-audit tolerance counts (194 agreements of 200, threshold 190); strata counts, observed medians, nonzero paired-difference counts, required checked-pair strata, and their sorted indices; null-array summary statistics and inclusive tail fractions from the NPZ; verdict and gate rules; a separate seed-314159 placebo shuffle of weekday/weekend labels inside topic strata (placebo observed 0.0, low-tail fraction 1.0, fails the support rule); and runtime from the log. Not independently re-derived: per-question code-share, raw, code, and prose word values and body routing from original bodies (the audit reads measured parquet columns); each parser-audit agreement from original bodies (the audit uses tolerance columns); generation of the 10,000 permutation draws (the audit reads NPZ arrays and summarizes them); a complete rebuild of every stratum or close-window composition from individual questions (the audit reads the strata CSV and uses its topic keys for the placebo); and calibration target body measures, because both calibration questions are absent from the pinned dump.

## Step 6: Regenerate mini and preview JSON variants

```bash
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_format_mini_preview.py --input results/full_method_out.json --output-dir results
```

This leaves the full file in place and creates `results/mini_method_out.json` and `results/preview_method_out.json`. The aii-json script path is the only absolute skill path used here.

The three method JSON deliverables read by verification are also stored at the repository root as `full_method_out.json`, `mini_method_out.json`, and `preview_method_out.json`. They are byte-identical copies of the files in `results/` (187,089, 152,283, and 49,730 bytes). Make or refresh those copies with:

```bash
cp results/full_method_out.json full_method_out.json
cp results/mini_method_out.json mini_method_out.json
cp results/preview_method_out.json preview_method_out.json
```

## Output files and where the numbers appear

| Path | Size or rows | Role and paper/report location |
|---|---|---|
| `results/full_method_out.json` | 187,089 bytes, 64 examples | Complete structured record. Abstract and verdict use `cannot_tell` and the gate failures; dataset section uses 414,451 actual versus 408,150 planned; methods/QA uses 194 of 200 agreements versus 190; results use 24,084 topic, 7,962 close-topic, and 7,102 metadata strata (31,186 total), 14,615 nonzero paired differences, observed median 0.0, null median 0.0, and tail fractions 1.0; deviations list the five named deviations; scope limitations list the remaining limits; the fingerprint is in provenance/reproducibility text. The 64 examples are 14 study summary records plus 50 actual evenly spaced rows from the full strata summary table; the summary records report full Posts completeness counts, PostHistory and measure-route counts, the 27-gate status tally, archive and extraction verification, qualified-strata eligibility diagnostics, and checked-pair stratum detail. |
| `results/mini_method_out.json` | 152,283 bytes | Three-example mini test version. |
| `results/preview_method_out.json` | 49,730 bytes | Preview version with strings truncated to 200 characters. |
| `results/question_measures.parquet` | 19,256,330 bytes, 414,451 rows, 16 columns | One measured row per kept question: owner, creation time, weekend label, tags, raw/code/outside character counts, prose word count, code share, body route, and flags. |
| `results/strata_summary.csv` | 2,418,185 bytes, 31,186 rows, 16 columns | One row per qualified owner-tag stratum with weekday/weekend medians, paired difference, close-window counts and medians, and tag class. |
| `results/parser_audit.csv` | 21,057 bytes, 200 rows, 13 columns | Sampled single-body-revision questions with two route measurements, agreement flag, deltas, and error field. |
| `results/permutation_null_statistics.npz` | 2,210 bytes | Arrays `null_all_topic`, `null_close_topic`, and `null_metadata` (10,000 draws each), three observed scalars, and integer stratum counts 24,084/7,962/7,102. |
| `results/independent_headline_check.json` | 6,197 bytes | Independent audit output; stdout and stderr logs sit beside it. |
| `card/figure.png` | 82,466 bytes | Card figure showing 0 of 2 check questions found, 414,451 questions versus required 408,150, and 194 text checks agreed versus required 190. |

The same headline numbers appear in `README.md`: verdict and gate failure in the opening summary, actual and planned counts under Gates, 194 of 200 under the parser audit, stratum counts and all-zero median/null figures under Strata and permutation null, and the five deviations under Deviations. `card/figure.png` is generated from `card/figure_spec.json`; regenerate it with:

```bash
python3 /ai-inventor/.claude/skills/aii-fig-gen/charts/scripts/chart_gen.py --spec card/figure_spec.json --out card/figure --card --format png
```

The three row values are 0 reached against 2 required check questions, 414,451 questions reached against a ceiling of 408,150, and 194 text checks agreed reached against a floor of 190.

The five recorded deviations are `tags_attribute_format_adaptation` (the dump's tags are pipe-delimited on all 414,451 questions rather than angle-bracketed; splitting on pipe first avoids extracting zero tags), `question_count_mismatch`, `calibration_questions_absent_from_pinned_snapshot`, `post_gate_descriptive_diagnostics_continued`, and `sample_fingerprint_uses_actual_sample` (SHA-256 `5ac4545df98080757704004bbd9b9e78b01f33a5e5f0b22cde41326a822edec9` over the 414,451 frozen question numbers).
