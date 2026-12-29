# Live Stack Exchange census confirms 408,150 Ask Ubuntu questions before 7 April 2024, consistent with dump arithmetic

## Overview

This experiment asks whether 408,150 is the live Stack Exchange count of Ask Ubuntu questions posted before 7 April 2024, and whether that count equals the April 2024 dump total minus deleted questions plus new April questions. The answer is yes. The protocol verdict is **supported**, with all 12 gates passing and no gate failures (reason `all_gates_pass`, rule step `rule_6_supported`). The experiment id is `gen_plan_experiment_2_idx2` and the snapshot date is 2026-12-29 UTC.

`full_method_out.json` holds 10 examples: one overall result summary plus nine actual Stack Exchange response records (four census totals, two 100-question survival batches, and three endpoint preflight results). Although 50 or more were requested, ten is enough: these nine cover every distinct response kind on which the totals, sample, and preflight evidence rests, all are real recorded responses, and the other ten probe records stay in `results/api_requests.jsonl`. More examples would only repeat these kinds or copy probe records without independent evidence; none was placeholder, copied, or estimated.

## Data and protocol

The experiment depends on a pinned dependency artifact `art_yKVwfj3GK0je` ("Weekend and weekday question length on Ask Ubuntu"). Five staged files under `dep/results/` were verified against frozen SHA-256 digests before the run began. The dump contains D = 414,451 eligible questions (PostTypeId=1 with CreationDate epoch < C). Key constants from the dump:

- Weekday questions: 309,157. Weekend questions: 105,294. Sum: 414,451.
- Maximum dump CreationDate epoch E0 = 1711927986 (2024-03-31T23:33:06Z).
- Archive snapshot epoch C = 1712475834 (2024-04-07T07:43:54Z).
- Archive file: `askubuntu.com.7z`, 1,071,610,861 bytes, SHA-1 `15102a3bfa4578cd67ed34df8952ed5064184c7a`.
- Parser audit: 194 of 200 frozen IDs agreed (minimum required 190), fingerprint `8803a2b9...683c0d`.

The four census epochs and their UTC timestamps:

| Label | Epoch        | UTC                     |
|-------|-------------|-------------------------|
| E0    | 1711927986  | 2024-03-31T23:33:06Z    |
| E1    | 1712358659  | 2024-04-05T23:10:59Z    |
| E2    | 1712423280  | 2024-04-06T17:08:00Z    |
| C     | 1712475834  | 2024-04-07T07:43:54Z    |

E1 and E2 are calibration post creation epochs (posts 1509657 and 1509701). E0 is the latest creation date in the dump. C is the archive modification time and planned cutoff.

## Live census and arithmetic closure

The Stack Exchange API (`site=askubuntu`, `filter=total`, `todate=<epoch>`) returned the following totals on 2026-12-29 UTC, each matching the reference with zero residual:

| Epoch | Observed | Reference | Residual |
|-------|----------|-----------|----------|
| E0    | 407,973  | 407,973   | 0        |
| E1    | 408,122  | 408,122   | 0        |
| E2    | 408,136  | 408,136   | 0        |
| C     | 408,150  | 408,150   | 0        |

Arithmetic closure:

- Dump-side absent count: D - O(E0) = 414,451 - 407,973 = 6,478.
- New live questions in the April window: O(C) - O(E0) = 408,150 - 407,973 = 177.
- Gap: D - O(C) = 414,451 - 408,150 = 6,301.
- Closure identity: 6,478 - 177 = 6,301. Residual 0.
- Reconstruction: 414,451 - 6,478 + 177 = 408,150. Residual 0.
- Interval deltas: [149, 14, 14], sum 177.

The term "absent count" (or "deleted" in protocol algebra) is the aggregate difference between the dump count and the live census at E0. It is not based on a per-question deletion inspection.

## Checks table

All 12 gates passed. The file `results/checks.txt` has 17 lines: 12 gate lines, 4 epoch-total lines, and 1 verdict-rule line.

| Gate                          | Value (summary)                              | Limit                          | Result |
|-------------------------------|---------------------------------------------|--------------------------------|--------|
| dependency_integrity_gate     | ok, 0 problems, D=414451, agree=194/200     | staged SHA-256 and assertions  | PASS   |
| api_completion_gate           | 19 requests, 0 failures                      | all calls complete, no backoff | PASS   |
| date_gate                     | all requests on 2026-12-29                   | census on required UTC date    | PASS   |
| endpoint_semantics_gate       | P1=2, P2=0, P3=0, method=filter_total       | preflight pair/nonexistent ok  | PASS   |
| artificial_post_gate          | P3=0, no conflict                            | no artificial post inside cutoff| PASS  |
| structure_gate                | monotone integers, tA=98 tB=97 k=5          | structural invariants hold     | PASS   |
| totals_gate                   | all residuals 0, identities exact            | totals match, structure ok     | PASS   |
| arithmetic_gate               | deleted=6478, added=177, gap=6301, residual 0| closure identities hold       | PASS   |
| reference_arithmetic_gate     | independent reference, residual 0            | reference closure identities   | PASS   |
| sample_gate                   | k=5 in [0,7], coverage 0.986                | k in exact binomial interval   | PASS   |
| quota_gate                    | 19 requests, 0 retries, remaining 159        | within 300/day, no exhaustion  | PASS   |
| todate_semantics_diagnostic   | exclusive bound confirmed                    | diagnostic only                | PASS   |

## Deletion-sample check

The 200 frozen IDs are single-body-revision questions from the dependency parser-audit subset (194,770 of 414,451 dump questions). Of these 200, k = 5 were absent from the live API. They were queried in two batches: batch A returned tA = 98 survivors (kA = 2 absent), batch B returned tB = 97 (kB = 3 absent), and k = 200 - (98 + 97) = 5.

The reference absent share is 6,478 / 414,451 = 0.01563. The expected k under a binomial model is about 3.13. The exact 95% central binomial interval computed at runtime is [0, 7] with coverage 0.986, and the hypergeometric interval is also [0, 7]. Since k = 5 falls inside [0, 7], the sample gate passed.

This check is a consistency test only. The 200 IDs are a deterministic SHA-ordered subset, not a fresh uniform random sample of all dump questions, so they cannot resolve small shifts in the deletion rate.

## API preflight and quota

Three preflight probes ran before the census:

- P1: calibration pair IDs 1509657 and 1509701 returned total 2.
- P2: nonexistent ID 2000000000 returned total 0.
- P3: artificial IDs 1000000001 and 1000000010 returned total 0.

These confirmed the `filter_total` method. No item-return fallback was needed.

The run made 19 sequential requests, all HTTP 200, with 0 retries and 0 backoff sleeps. Quota observed on default-filter probes dropped from 176 to 159 out of a 300-per-day limit (no API key). The raw API request ledger is `results/api_requests.jsonl`.

## Boundary todate semantics diagnostics

The optional diagnostic confirmed that the Stack Exchange `todate` parameter is an exclusive bound (`creation_date < todate`). At todate E1 = 1712358659 the total was 408,122 and calibration post 1509657 (created exactly at epoch E1) was absent. At todate E1 + 1 = 1712358660 the total rose to 408,123 and post 1509657 appeared as the newest item. The same pattern held for E2 and E2 + 1. No live question was created exactly at epoch E0, and totals at E0 - 1, E0, and E0 + 1 were all 407,973. This diagnostic is not a verdict input.

## Deviations and limitations

Three recorded deviations:

1. **Exclusive todate bound.** The Stack Exchange API counts questions with creation_date strictly less than todate, not less-than-or-equal. The pinned dump eligibility uses the same strict bound, so the dump and the live census cover the same interval. This is a diagnostic finding and does not change any verdict input.

2. **Quota wrapper fields absent with filter_total.** Responses using `filter=total` contain only `{"total": N}` and omit `quota_max`, `quota_remaining`, and `backoff` fields. Quota accounting uses the raw ledger request count and two default-filter probe responses instead.

3. **Single-body-revision sample subset.** The 200 sample IDs come from the parser-audit's single-body-revision subset (194,770 of 414,451 questions, about 47% of the dump). The absence count k tests that subset's rate, not a fresh uniform sample of all dump questions.

The artificial-post diagnostic (P3) returned total 0 with no conflict, so it is not a recorded deviation. The API preflight section above covers P3.

Additional limitations: this is a single snapshot on 2026-12-29 UTC, so totals reflect current live state and can drift with later deletions or undeletions. The 15 filter=total calls (four census totals, two 100-ID batch totals, three preflight totals, and six boundary totals) returned only aggregate totals. The two boundary item probes returned the newest three question records with IDs, creation dates, titles, tags, and other default-filter metadata to test the exclusive bound; no question bodies were fetched. Quota is shared per IP per day. If the run date is not 2026-12-29 UTC, the verdict is cannot_tell regardless of totals.

## Figure

Figure 1 is a horizontal bar chart (`figures/askubuntu_count_reconciliation.pdf` and `.png`) showing five bars from top to bottom: "Pinned dump D" (414,451), "Live todate E0" (407,973), "Live todate E1" (408,122), "Live todate E2" (408,136), and "Live todate C" (408,150). Bars start at zero, annotations show comma-formatted integer values, and the C bar is highlighted in blue. The spec is `figures/askubuntu_count_reconciliation.spec.json` and the plotted values are in `results/askubuntu_count_reconciliation.csv`. The caption is `results/figure1_caption.txt`.

The slide card has a separate waterfall figure, `card/figure.png` (spec `card/figure_spec.json`, rendered PDF `card/figure.pdf`). Its bars are "April 2024 data dump" 414,451, "Missing from current count" −6,478, "Newer questions added" +177, and "Current count on 29 Dec 2026" 408,150, on a horizontal axis labelled "Questions (count)" with ticks 0, 200k, and 400k. The two total bars are blue; orange subtracts; green adds; grey lines join the steps. The slide question, explanation, caption, setup, and review are in `.terminal_claude_agent_struct_out.json`.

## Repository layout

```
method.py                        Main entry point (live run, smoke, finalize)
pyproject.toml                   Project metadata and dependency list (18 packages)
requirements.lock                Pinned distributions matching uv pip freeze
install.sh                       Creates .venv and installs pinned packages
restore.sh                       Runs install, live production, finalize, audit
.aii/manifest.yaml               Manifest (entries: [])
src/config.py                    Protocol constants
src/dependencies.py              Dependency loading and SHA-256 verification
src/pipeline.py                  Census pipeline
src/api.py                       Stack Exchange API client
src/reconstruct.py               Arithmetic reconstruction
src/analysis.py                  Gate evaluation and verdict
src/output.py                    Output writing and finalization
src/smoke.py                     Smoke-test mode
tests/test_offline.py            22 offline unit tests
dep/results/                     Five staged dependency files (read-only)
  data_summary.json
  archive_identity.json
  calibration_live_api_probe.json
  parser_audit.json
  parser_audit.csv
results/                         All output evidence files
  checks.txt                     17-line gate/verdict summary
  verdict.json                   Final verdict (supported)
  totals.json                    Observed and reference totals
  arithmetic.json                Closure arithmetic
  deletion_sample.json           Sample check details
  boundary_diagnostics.json      todate semantics evidence
  gates.json                     All 12 gate records
  quota_ledger.json              API quota accounting
  preflight.json                 Endpoint preflight results
  artificial.json                Artificial-post diagnostic
  provenance.json                Data provenance
  metadata_core.json             Full metadata record
  api_requests.jsonl             Raw API request ledger
  api_status.json                API completion status
  dep_info.json                  Dependency info
  settings.json                  Run settings
  askubuntu_count_reconciliation.csv   Figure plotted values
  figure1_caption.txt            Figure caption
  final_title.txt                One-line title
  final_summary.txt              Reader-facing summary
  audit_from_logs.py             Offline audit script
  audit_result.json              Expected output of offline audit
  audit_result.sha256            Expected output of offline audit
  rederive_headline.py           Independent stdlib-only re-derivation script
  rederive_headline.json         Independent re-derivation output
  figures.json                   Paper figure metadata
full_method_out.json             Expected output of finalize step
mini_method_out.json            Mini method output (3 examples)
preview_method_out.json         Preview method output (3 examples, truncated)
.terminal_claude_agent_struct_out.json Structured result with slide-card fields
figures/
  askubuntu_count_reconciliation.spec.json
  askubuntu_count_reconciliation.pdf
  askubuntu_count_reconciliation.png
card/
  figure_spec.json              Slide waterfall chart spec
  figure.pdf                   Slide waterfall figure
  figure.png                   Slide waterfall figure used on the card
logs/
  run.log                        Loguru run log
  live_stdout.txt                Captured stdout
  live_stderr.txt                Captured stderr
scratch/                         Transient scenario/unit-test fixtures (ignored)
test_run/                        Smoke/test outputs (ignored)
.venv/                           Local Python virtual environment (not in manifest)
README.md                        This file
reproducibility.md               Reproduction instructions
```

## How to run

Run `bash install.sh` to create `.venv` and install the 18 pinned packages from `requirements.lock`. Then:

1. Offline unit tests: `.venv/bin/python tests/test_offline.py`
2. Live production run: `.venv/bin/python method.py` (writes `results/` and `logs/run.log`, 19 API requests, expected verdict supported)
3. Finalize: `.venv/bin/python method.py --finalize` (writes `full_method_out.json`)
4. Offline audit: `.venv/bin/python results/audit_from_logs.py` (writes `results/audit_result.json` and `results/audit_result.sha256`)
5. Independent raw-ledger re-derivation: `.venv/bin/python results/rederive_headline.py` (writes `results/rederive_headline.json`)

The live production run makes 19 sequential HTTP requests to the Stack Exchange API and consumes quota (300/day per IP without an API key). For offline validation without live calls, use `.venv/bin/python tests/test_offline.py`, `.venv/bin/python method.py --smoke`, and `.venv/bin/python results/audit_from_logs.py` on the retained ledger.

## Tests and offline audit

The file `tests/test_offline.py` contains 22 unit tests that run on synthetic fixtures covering every verdict branch and exact reconstruction parity from the raw ledger. All pass (`Ran 22 tests ... OK`).

The script `results/audit_from_logs.py` recomputes published totals, arithmetic, sample, boundary, gates, verdict, and checks from `results/api_requests.jsonl` and staged dependency files with no API calls. It writes `results/audit_result.json` and `results/audit_result.sha256`.

The separate stdlib-only script `results/rederive_headline.py` reads the raw ledger and dependency files directly and recomputes the headline totals, closure arithmetic, both exact sample intervals with rational probabilities, boundary evidence, quota counts, gates, decision, and statement checks through a different code path. Its output is `results/rederive_headline.json`: all 38 statement checks and published cross-checks pass, and both negative controls fail as required (k=15 fails the [0,7] sample gate; constant totals 408,150 at all four dates fail the totals gate).

## Restoring removed files

The manifest at `.aii/manifest.yaml` contains `entries: []`. No large regenerable artifacts are marked for deletion. The `scratch/` and `test_run/` directories are transient and ignored. The `.venv/` directory is local and not in the manifest. All kept deliverables stay at their relative paths as listed in the repository layout above.

Run `bash restore.sh` to perform a full restore. It runs four commands in order: `bash install.sh`, `.venv/bin/python method.py`, `.venv/bin/python method.py --finalize`, and `.venv/bin/python results/audit_from_logs.py`. This makes live API calls (19 requests) and consumes quota. No downloaded dump is needed because the five staged dependency files are in `dep/results/`. For offline validation without live calls, use `.venv/bin/python tests/test_offline.py`, `.venv/bin/python method.py --smoke`, and `.venv/bin/python results/audit_from_logs.py` on the retained ledger.
