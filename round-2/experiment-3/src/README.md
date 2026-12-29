# Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset

`method.py` runs a pre-registered quantile-tail protocol on the Ask Ubuntu data dump from the Internet Archive. `restore.sh` handles setup, download, and extraction of the archive. `method.py` verifies the already-extracted archive metadata, streams Posts.xml and PostHistory.xml from the dump directory, counts raw visible characters and code-block characters for every eligible question body, splits questions into weekday and weekend groups by UTC creation date, computes six quantiles (10th through 99th percentile), bootstraps confidence intervals, and applies a gate-based decision procedure whose outcome is a final verdict of `cannot tell`, `no difference`, `decided positive`, or `decided negative`.

## What it found

The final protocol verdict is **cannot tell**.

The calibration gate failed because the two planned checked questions (Ids 1509657 and 1509701, posted 2024-04-05 and 2024-04-06) are absent from the archived snapshot. The archive's question creation dates end at 2024-03-31 and its maximum question Id is 1509153. Extractor calibration was reproduced on live Stack Exchange API bodies as a diagnostic, but the protocol requires archived bodies, so the gate remains failed.

All other protocol gates passed: archive bytes/MD5/SHA-1/IA-mtime verified, parser audit 194 of 200 (threshold 190), day-count floor weekday 309,157 and weekend 105,294 (threshold 500), required median/Q25 bootstrap half-widths 2, 3, 0, 0 characters (threshold 20).

A data-integrity discrepancy was flagged: 414,451 eligible questions versus the expected 408,150. The archive metadata subject says "Stack Exchange Data Dump - 2024-04-02" while the file mtime epoch 1712475834 corresponds to 2024-04-07 07:43:54 UTC. Posts creation dates stop at 2024-03-31 and PostHistory creation dates for question rows also stop at 2024-03-31, while Posts LastEditDate reaches 2024-04-07.

After calibration failure the pipeline continued through steps 6 through 8 and computed the pooled quantile and tail profile as descriptive supplementary exploratory analysis. These results are not protocol-decided.

Descriptive profile (weekend minus weekday gaps, in characters):

| Quantile | Raw gap | Code-block gap |
|----------|---------|----------------|
| 10%      | -2      | 0              |
| 25%      | -3      | 0              |
| 50%      | -6      | 0              |
| 75%      | -3      | 0              |
| 90%      | -4      | -26            |
| 99%      | -155    | -204           |

Required median and Q25 verdicts: no difference for both raw and code-block measures. The code-block Q90 is the only supplementary interval classified as decided negative; all other supplementary intervals are no difference. Overall descriptive classification: mixed/partial for both measures.

Weekend exceedance of weekday Q99: raw 1,012 of 105,294 (0.961%), expected ratio 0.961; code-block 990 of 105,294 (0.940%), ratio 0.940.

## Repository layout

```
README.md                              This file
pyproject.toml                         Pinned Python environment (17 distributions)
reproducibility.md                    Step-by-step reproduction instructions
full_method_out.json                   61 KB; schema exp_gen_sol_out; metadata,
                                         gate checks, fingerprints, verdict,
                                         deviations, dataset, 15 exhaustive
                                         examples (verdict, 12 quantile rows,
                                         2 tail rows)
mini_method_out.json                  48 KB; first 3 examples (schema exp_gen_sol_out)
preview_method_out.json               19 KB; first 3 examples, strings truncated
method.py                              Root entrypoint with CLI flags
restore.sh                             Setup, download, extract, and run
code/extractor.py                      Body extraction and character counting
code/analysis.py                       Bootstrap, classification, gate logic
code/test_extractor.py                 Extractor unit tests
code/test_analysis.py                  Analysis unit tests
code/make_synthetic_fixture.py         Synthetic fixture generator for tests
code/verify_bootstrap.py               Bootstrap reproducibility checker
code/fixtures/checked_live_api_bodies.json
                                       Live API bodies for diagnostic calibration
results/
  quantile_profile.json                53 KB; full profile with all gates
  quantile_table.csv                   1.2 KB; quantile rows both measures
  tail_summary.csv                     1.2 KB; tail diagnostics both measures
  calibration.json                     5.8 KB; calibration gate details
  parser_audit.json                    91 KB; 200-row audit with per-row counts
  question_measures.csv.gz             6.12 MB; 414,451 rows, per-question measures
  question_measures_csv_info.json      Small helper describing CSV columns
  method_notes.md                      Technical method notes
  summary_text.json                    One-paragraph summary for metadata
  independent_audit.py                 Independent re-derivation audit script
  independent_audit.json              37 KB; 223 checks, 0 failures
logs/
  run.log                              Loguru structured log
  full_run.stdout.log                  Standard-output capture of full run
  final_rerun.stdout.log               Standard-output capture of final resumed run
  verify_bootstrap.stdout.log          Bootstrap verification output
  independent_audit.stdout.log         Independent audit output
.aii/manifest.yaml                     Module-end manifest
```

The file `results/question_measures.csv.gz` contains one row per eligible question with columns: `question_id`, `weekday_or_weekend`, `owner_userid`, `route`, `raw_characters`, `code_block_characters`, `outside_code_characters`, `prose_words`, `code_share`, `fallback_flag`, `raw_zero_flag`.

The 15 examples in `full_method_out.json` are exhaustive rather than a sample: one verdict bundle, 12 quantile rows (two length measures times six quantile levels), and two tail diagnostic rows (one per measure). These are all distinct protocol report units, so adding examples would only duplicate these results or require unsupported values.

Test outputs under `scratch/` are transient and excluded from the published repository.

## How to run

From a fresh clone:

```bash
bash restore.sh
```

This creates a `.venv` via uv (Python 3.12), installs all pinned dependencies from `pyproject.toml` with `uv pip install --python .venv/bin/python -r pyproject.toml`, downloads `https://archive.org/download/stackexchange/askubuntu.com.7z` to `scratch/askubuntu.com.7z`, downloads `https://archive.org/metadata/stackexchange` to `scratch/meta/ia_meta.json`, extracts `Posts.xml` and `PostHistory.xml` into `scratch/dump/`, and runs `method.py`. See `reproducibility.md` for the complete step-by-step instructions and expected numbers.

Without `restore.sh`, run those steps equivalently and then:

```bash
.venv/bin/python -I method.py
```

Default arguments: `--dump-dir scratch/dump`, `--results-dir results/`, `--checkpoint-dir checkpoints/`, `--full-out full_method_out.json`, `--expected-questions 408150`, `--bootstrap-draws 10000`, `--seed 20261229`, `--min-day 500`. Checkpoints make stages resumable and are hash-integrity checked on reload.

### Tests

```bash
.venv/bin/python code/test_extractor.py
.venv/bin/python code/test_analysis.py
.venv/bin/python code/verify_bootstrap.py
.venv/bin/python -I results/independent_audit.py
```

The synthetic fixture test (`code/make_synthetic_fixture.py`) generates a small dataset that exercises the full-gate pass path and the min-day-fail cannot-tell path.

## Restoring removed files

The `.aii/manifest.yaml` marks one directory for deletion as regenerable:

- **`checkpoints/`** (delete, regenerable). Source command: `.venv/bin/python -I method.py`.

To restore from a fresh clone, run `bash restore.sh`. This installs dependencies, downloads the archive and IA metadata, extracts Posts.xml and PostHistory.xml, and runs `method.py`. If the environment and `scratch/dump/` are already in place, run `.venv/bin/python -I method.py` directly.

The pipeline recreates all checkpoint files: `stage1_meta.npz`, `stage1_checked.json`, `stage1_summary.json`, `stage2_routes.npz`, `stage2_texts.pkl.gz` (gzip-compressed pickle, about 74 MB), `stage2_summary.json`, `stage3_measures.npz`, `stage3_audit_rows.json`, `stage3_summary.json`, `stage4_boot.npz`, `stage4_bootstrap_summary.json` (about 107 MB total). It also rewrites `results/` outputs and `full_method_out.json`. Stages are resumable from checkpoints.

The `scratch/` directory is a transient download and extraction workspace, never kept in the published repository. The archive URL is `https://archive.org/download/stackexchange/askubuntu.com.7z` and the IA metadata URL is `https://archive.org/metadata/stackexchange`.

Checkpoint and bootstrap reproducibility: the bootstrap stage takes about 3.4 minutes to rerun. `code/verify_bootstrap.py` confirmed identical arrays after a full 10,000-draw rerun.

## Kept artifacts

The kept deliverables at their relative paths (`results/quantile_profile.json`, `results/quantile_table.csv`, `results/tail_summary.csv`, `results/calibration.json`, `results/parser_audit.json`, `results/question_measures.csv.gz`, `results/method_notes.md`, `results/summary_text.json`, `results/independent_audit.py`, `results/independent_audit.json`, `mini_method_out.json`, `preview_method_out.json`, and `full_method_out.json`) stay on the run's storage volume at those relative paths. Later steps read them there rather than from the published repository. These files are not marked for deletion.

## Data integrity and deviations

Key deviations and limitations:

1. **Question count mismatch.** 414,451 eligible questions found versus 408,150 expected. Flagged but not itself a cannot-tell gate.

2. **Checked questions absent from archive.** Questions 1509657 and 1509701 were posted after the archive's content cutoff of 2024-03-31. The calibration gate failed and the final verdict is cannot tell.

3. **Live diagnostic outside archive.** The extractor reproduced both checked question targets exactly on live Stack Exchange API bodies, confirming extractor logic. This is diagnostic only and does not satisfy the protocol's archived-body requirement.

4. **Continued descriptive profile after step 5 failure.** The pipeline ran steps 6 through 8 to produce the quantile and tail profile as supplementary exploratory analysis. The descriptive results do not carry a protocol-decided verdict.

5. **Archive subject versus mtime and content cutoff.** The IA metadata subject says "2024-04-02" while the file mtime is 2024-04-07. Posts and PostHistory creation dates stop at 2024-03-31. LastEditDate in Posts reaches 2024-04-07, indicating that Posts.xml includes LastEditDate updates beyond the PostHistory cutoff.

6. **PostHistory missing post-cutoff edits.** Route selection uses types 5 (Edit Body) and 8 (Rollback Body) from PostHistory. Edits after 2024-03-31 are not represented in PostHistory even though Posts LastEditDate records them. This affects route assignment for questions whose only edits occurred after 2024-03-31.

7. **Supplementary intervals.** All six quantile intervals are reported descriptively from the same 10,000 bootstrap draws. Only median and Q25 are decision-bearing in the protocol.

8. **Setup tail OR wording.** The setup-answer tail-driven OR condition is recorded alongside the pseudocode quantile-only tail_only rule. Both per-measure classifications are reported.

9. **Synthetic test overrides** in `code/make_synthetic_fixture.py` are tests only and do not affect production data.

10. **No figures** are produced by this artifact.

## Reproducibility

All random operations use a fixed seed of 20261229 with numpy default_rng. Schema validation passed (`exp_gen_sol_out`).

- Sample fingerprint (SHA-256 of 200 audit Ids sorted, joined by newlines): `8803a2b9eb8f74fef68e9abfa8149eeac0a90fa9f77549baf2dc77663b683c0d`
- Population fingerprint (SHA-256 of 414,451 eligible Ids sorted, joined by newlines): `5ac4545df98080757704004bbd9b9e78b01f33a5e5f0b22cde41326a822edec9`
- Bootstrap data fingerprint: `1d44efe19bd2b6a7cc44ec32f4d492373b150f7ae91a1ed891b48979fcdc17e9`

Final verdict: **cannot tell**. Reason: calibration gate failed because checked questions are absent from the archived Posts.xml and PostHistory.xml (archive max question Id 1509153, latest creation date 2024-03-31).
