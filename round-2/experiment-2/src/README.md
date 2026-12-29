# Weekend code share on Ask Ubuntu

Do people ask longer questions at the weekend? This small study tests whether weekend code share falls relative to weekday code share for the same asker and topic tag, beyond what random within-stratum weekday/weekend relabeling would produce. The comparison uses a single pinned Stack Exchange data dump of Ask Ubuntu.

**Verdict: `cannot_tell`.** Gates failed because two calibration questions are absent from the pinned dump and the filtered question count (414,451) differs from the planned count (408,150). No support claim is made. Descriptive diagnostics were computed after the gate failure for deliverable completeness, but they do not change the verdict.

## Data

The study uses the pinned Internet Archive item `stackexchange`, file `askubuntu.com.7z`.

| Property | Value |
|---|---|
| URL | `https://archive.org/download/stackexchange/askubuntu.com.7z` |
| Expected size | 1,071,610,861 bytes |
| Archive mtime epoch | 1712475834 (2024-04-07T07:43:54Z) |
| SHA-1 | `15102a3bfa4578cd67ed34df8952ed5064184c7a` |
| MD5 | `eb73b916968b8580e10f208941991eb3` |
| Members used | Posts.xml (about 1.4 GB), PostHistory.xml (about 2.9 GB) |

The archive byte count, SHA-1, and MD5 match the pinned values; the pinned metadata timestamp is recorded as epoch 1712475834 (2024-04-07T07:43:54Z). The dump's question content ends 2024-03-31; the archive metadata labels the snapshot at epoch 1712475834 (2024-04-07).

## Gates and verdict

The pipeline runs 27 gate checks: ten pass, eleven fail, four are informational, and two are applied decision rules. Two gates are decisive for the failure.

- **Parser audit: pass.** 194 agreements out of 200 audited single-body-revision questions, 6 disagreements, 0 errors. The threshold is at least 190 of 200, so the audit passes.
- **Calibration: fail.** Both calibration question IDs (1509657, 1509701) are absent from the dump, whose maximum question ID is 1,509,153. A live Stack Exchange API check confirmed the questions exist on the site, but the pinned dump predates them. The live check is external-only and not used for gates, measures, or verdict.
- **Question-count match: fail.** Actual 414,451 filtered questions vs. planned 408,150 (difference +6,301). Zero rows were filtered by the snapshot date filter, and no rows were fabricated or altered.

Because gates fail, the verdict rule fixes the outcome to `cannot_tell` and stops all support claims. Descriptive strata placement and permutation diagnostics were still computed (see deviation 4 below), and all null summaries show observed 0.0 with null median 0.0 across all three stratum sets (topic, close-topic, metadata).

## Measures

Body routing over 414,451 measured questions: 194,770 use archived `Posts.Body` HTML (single-body-revision questions) and 219,681 render the lowest-ID type-2 Initial Body raw Markdown. Zero fallback, zero measure errors. Measure definitions: raw chars are non-whitespace visible characters after HTML stripping; code chars are non-whitespace inside `<pre>` blocks; prose words are whitespace tokens outside `<pre>`; code share equals code divided by raw for raw > 0, NaN otherwise. Five questions have raw = 0. About 75.6% of questions have zero code characters. Measure invariants (raw equals code plus outside, share in [0, 1] when raw > 0) all passed.

## Strata and permutation null

Eligible questions (owner present, raw > 0): 406,930. Qualifying topic strata: 24,084 (9,723 owners, 1,421 topic tags). Close-topic strata (14-day window): 7,962 (4,330 owners, 947 tags). Metadata strata: 7,102 (5,782 owners, 40 metadata tags), descriptive only. The permutation null ran 10,000 draws with seed 20261229, reshuffling day labels within each stratum while preserving sample size and weekday count. Exact enumeration applied for strata where the combinatorial count was at most 252; vectorized grouped sampling applied otherwise. All three sets produced observed median 0.0, null median 0.0, and 95% null interval [0.0, 0.0]. These null percentiles are randomization-tail diagnostics, not confidence intervals.

## Deviations

Five deviations from the original plan occurred during the run.

1. **tags_attribute_format_adaptation.** The plan's pseudocode expected angle-bracket tags matched by regex `<([^<>]+)>`. The actual dump uses pipe-delimited format (e.g. `|power-management|notification|`) on all 414,451 questions. The parser splits on `|` first and falls back to the angle regex if no pipe is found. Without this adaptation the plan regex would extract zero tags.
2. **question_count_mismatch.** Planned 408,150 questions; actual 414,451 (+6,301). Zero rows fell outside the snapshot date filter. The actual count is used throughout and the count gate fails.
3. **calibration_questions_absent_from_pinned_snapshot.** Question IDs 1509657 and 1509701 are absent (dump max ID 1,509,153). The calibration gate fails. No external body is used for calibration rows or measures.
4. **post_gate_descriptive_diagnostics_continued.** Gates failed before strata and null computation. Descriptive strata placement and permutation diagnostics were still computed for deliverable completeness. The verdict remained fixed at `cannot_tell` and support claims stopped. Metadata strata remain descriptive only.
5. **sample_fingerprint_uses_actual_sample.** The sample fingerprint hashes the actual 414,451 frozen question IDs, not the hypothetical 408,150 set. Fingerprint: `5ac4545df98080757704004bbd9b9e78b01f33a5e5f0b22cde41326a822edec9`.

## Scope limitations

- Single site (Ask Ubuntu), one pinned snapshot.
- Weekend defined as UTC Saturday/Sunday; weekday as UTC Monday through Friday; no timezone adjustment.
- Comparison is within (OwnerUserId, tag) strata; each stratum contributes one vote (unweighted median). Prolific accounts contribute many strata, and owner dependence is not resampled.
- Pooled contrasts, account-cluster bootstrap intervals, and half-width checks belong to a sibling paired artifact and are not computed here.
- The permutation null is a conditional label reassignment preserving sample size and weekday count, not a causal model or independent-question bootstrap. Null percentiles are not confidence intervals.
- Metadata strata are descriptive only and never support the hypothesis.
- Gate failures force `cannot_tell`.

## Repository layout

| Path | Role |
|---|---|
| `method.py` | Pipeline orchestrator: provenance, parse, measures, calibration, parser audit, strata, nulls, validations, verdict, report |
| `provenance.py` | Pinned archive download, byte count/SHA-1/MD5 verification, metadata timestamp recording, XML extraction |
| `stackexchange_parse.py` | Streaming XML parse of Posts and PostHistory |
| `text_measures.py` | HTML/Markdown stripping, code-block and prose measures |
| `measure_stage.py` | Resumable chunked measure computation, parquet output |
| `tag_taxonomy.py` | Metadata vs. topic tag classification and audit |
| `strata_analysis.py` | Eligibility, day medians, paired diffs, close-window subsets |
| `permutation_null.py` | Exact/vectorized within-stratum label permutation null |
| `gates_verdict.py` | Calibration gate, hash-ordered parser audit, verdict rules |
| `analysis_stage.py` | Strata/null orchestration, validation, determinism subset check |
| `report_stage.py` | Metadata, gate lines, sample fingerprint, deliverable assembly |
| `artifacts.py` | JSON/CSV/NPZ writers, metadata builders |
| `results/` | Final deliverables: `full_method_out.json` (64 example records, 187,089 bytes), `question_measures.parquet` (414,451 rows), `strata_summary.csv` (31,186 rows), `parser_audit.csv` (200 rows), `permutation_null_statistics.npz` |
| Root method JSONs | Verification copies `full_method_out.json`, `mini_method_out.json`, `preview_method_out.json`, byte-identical to their `results/` versions |
| `tests/` | `make_fixture.py` (synthetic 644-question fixture), `test_components.py` (20 unit tests), `fixture/`, `test_outputs/` |
| `.aii/manifest.yaml` | Keep/delete decisions for heavy paths |

## Reproducing the study

Install dependencies from the repository root:

```
uv sync
```

Or create a virtual environment and install pinned packages:

```
uv venv --python 3.12 .venv
uv pip install -r requirements.txt
```

Run the full pipeline (downloads about 1 GB, needs about 5 GB scratch space and 1.6 GB RAM):

```
uv run method.py
```

Then copy the three method JSON deliverables to the repository root for verification:

```
cp results/full_method_out.json full_method_out.json
cp results/mini_method_out.json mini_method_out.json
cp results/preview_method_out.json preview_method_out.json
```

All protocol defaults match the study (seed 20261229, 10,000 draws, snapshot 1712475834, expected questions 408,150, minimum strata 300, tail threshold 0.025, share threshold -0.02, close window 14 days, audit 200/190). The pipeline resumes from matching checkpoints when settings and code signatures agree. Use `--no-resume-measure` and `--no-resume-progress` to force recomputation. Run `uv run method.py --help` for all flags.

A full run took about 502 s with 1.57 GB peak RSS on 2 CPUs and 16 GB RAM (Python 3.12, NumPy 2.6.0, pandas 3.1.2).

Run tests:

```
uv run python -m unittest discover -s tests -v
```

Reproduce the synthetic fixture:

```
uv run python tests/make_fixture.py
uv run method.py --posts-xml tests/fixture/Posts.xml \
  --posthistory-xml tests/fixture/PostHistory.xml \
  --expected-questions 644 --out-dir tests/test_outputs \
  --checkpoint-dir tests/test_checkpoints \
  --log-file tests/test_outputs/method_test.log \
  --run-label synthetic_fixture
```

The synthetic run passes the prerequisite gates (including calibration, question count, and parser audit) and produces verdict `no_difference`.

## Restoring removed files

After the round, the manifest (`.aii/manifest.yaml`) marks no paths for deletion: it keeps both `results/` and `checkpoints/`. The checkpoint tree is kept because the retention keep list always keeps `checkpoints/measure_chunks/chunk_080000_100000.meta.json`. Nothing needs restoring for the published deliverables.

The `scratch/` directory is disposable working space (not published); if it is absent, running `uv run method.py` re-downloads and extracts the pinned archive and recreates `checkpoints/measure_chunks/` and `checkpoints/perm_progress/`.

## Upload exclusions

The following bulk and cache paths are excluded from repository publishing:

```
(^|/)scratch/
(^|/)checkpoints/
(^|/)\.venv/
(^|/)__pycache__/
(^|/)tests/test_checkpoints/
```

Results, source files, test fixture outputs, README, and logs remain in the published repository.
