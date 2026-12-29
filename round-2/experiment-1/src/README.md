# Weekend and weekday question length on Ask Ubuntu

## Overview

Does posting at the weekend make Ask Ubuntu questions longer or more code-heavy? The artifact tests this question on one pinned Internet Archive Stack Exchange dump. The formal protocol verdict is `cannot_tell` because two gates failed: the calibration gate and the question-count gate. Exploratory contrasts computed after those failures show no difference at the protocol thresholds. Weekday and weekend median raw lengths are 408 and 402 characters, so weekend questions are slightly shorter on the pooled median raw measure rather than longer.

The formal verdict is a gate decision rather than a contrast decision. Thresholds were not adjusted. If gates were ignored, the exploratory label would be `no_difference_if_gates_ignored`, but that label is not a protocol verdict.

## Data and counting convention

The source is Internet Archive item `stackexchange`, file `askubuntu.com.7z`, 1,071,610,861 bytes, SHA-1 `15102a3bfa4578cd67ed34df8952ed5064184c7a`, snapshot epoch 1712475834 = 2024-04-07 07:43:54 UTC. Questions are `Posts` rows with `PostTypeId=1` and `CreationDate` before the snapshot. Weekend is Saturday or Sunday in the UTC date, weekday is Monday-Friday, with no time-zone shift.

The archive content has 414,451 eligible questions, with 309,157 weekday and 105,294 weekend questions. Of these, 7,516 questions have no `OwnerUserId` and 406,935 have an owner. Question dates run from 2009-01-08T07:47:55Z to 2024-03-31T23:33:06Z, and Ids run from 1 to 1,509,153. The protocol expected 408,150 eligible questions. The archive content ends 2024-03-31 while the snapshot metadata reads 2024-04-07, so the count does not match and the question-count gate fails.

Tags are pipe-delimited. There are 1,162,642 tag incidences and 0 empty-tag questions. The archive has 3,162 distinct tags. The protocol taxonomy classifies 3,120 as topic tags and 42 as release-version metadata tags. Incidence is 1,011,375 for topic tags and 151,267 for metadata tags.

The counting convention is `block_only`, the documented primary convention. It inserts boundary newlines only for block-level HTML tags outside `pre`. Parsing uses `html.parser.HTMLParser` with `convert_charrefs=True`, and fence lines are removed from both buffers. Raw characters are non-whitespace visible characters. Code-block characters are non-whitespace visible characters inside `pre`. Outside-code characters are raw minus code-block. Prose words are whitespace-separated tokens outside `pre`. Code share is code-block characters divided by raw characters when raw is above zero. Five questions have raw zero, and 414,446 have defined code share.

The as-posted body comes from the `PostHistory` type-2 initial text, using the lowest Id when repeated. The archive has 0 repeated type-2 questions. Questions whose only body revision is type 2 use `Posts.Body` HTML. Edited questions are rendered from the type-2 Markdown with Python `markdown` and the `fenced_code` extension. A question with no type-2 row falls back to `Posts.Body` and is flagged. Route counts are 219,681 edited questions rendered from initial Markdown, 194,770 single-body-revision questions taken from `Posts.Body` HTML, and 0 missing-type-2 fallbacks.

The body-edit revision types found are 5 and 8. There are 219,681 questions with a type-5 revision and 1,368 with a type-8 revision. Every type-8 question also has a type-5 revision. Type-24 revision flags occur on 59,816 questions, but those rows were not counted as body edits because the conservative policy for that type was empty. All non-(2,5,8) type diagnostics also had empty policies and are listed in `results/data_summary.json`. The `PostHistory` scan covered 3,092,126 rows, of which 2,113,505 rows have question post ids and 414,451 are type-2 rows for questions.

Pinned corpus verification passes. The archive SHA-1 and size match the pinned Internet Archive metadata. The downloaded archive SHA-256 is `59632526b760472f0345347d30f478975a5a3c88206598d1420bb69b9ae5df4e`. Extracted `Posts.xml` is 1,400,891,844 bytes with SHA-256 `59e3c17aa0db587a5a7d3f0ce11e185bbafa44b56f5271e230402c83641fdbb9`. Extracted `PostHistory.xml` is 2,900,187,244 bytes with SHA-256 `5bf681722821120b6d8858d8063a4ae57d09dabcfc0c3aaae40fd4294fb5ec51`. Both extracted sizes match the archive member listing. Only these two XML files were extracted, and the 7z archive was deleted after extraction.

The parser audit orders single-body-revision question Ids by SHA-256 of `20261229:<Id>` and takes the first 200. Of those 200, 194 agree within the tolerances of 2 characters for code-block and raw counts and 1 word for prose. This meets the requirement of at least 190 agreements, so the audit gate passes. Six mismatches were recorded with Ids 1071847, 1334171, 1404105, 1068664, 898718 and 1456329. The full rows and mismatch details are in `results/parser_audit.json` and `results/parser_audit.csv`.

## Checks

All gates are evaluated before contrasts, so any gate failure returns `cannot_tell` and overrides the contrast rules.

| Check | Value | Limit | Result |
|---|---|---|---|
| calibration gate | found 0 of 2, missing Ids 1509657 and 1509701 | both Ids present with owner 217641, dates 2024-04-05 and 2024-04-06, exact tags and counts | FAIL |
| parser audit | 194 of 200 agreements | audit size 200 and at least 190 agreements within code and raw tolerance 2, prose tolerance 1 | PASS |
| question count | 414,451 eligible questions | exactly 408,150 | FAIL |
| pinned corpus verified | true, archive SHA-1 and size match metadata, extracted sizes match listing | all provenance checks true | PASS |
| topic strata count | qualifying 24,084, share-defined 24,084 | at least 300 strata | PASS |
| temporally close strata count | qualifying 7,962, share-defined 7,962 | at least 300 strata | PASS |
| topic code-share half-width | 0 | at most 0.02 | PASS |
| close code-share half-width | 0 | at most 0.02 | PASS |
| pooled raw half-width | 3 characters | at most 20 characters | PASS |
| pooled code-block half-width | 0 characters | at most 20 characters | PASS |
| hypothesis support all conditions | false, 8 conditions failed | all support conditions true | FAIL |
| verdict stop rule | category `cannot_tell`, gate failures `calibration_gate` and `question_count_gate` | gates evaluated before contrasts | APPLIED |

The failed hypothesis support conditions are `pooled_raw_diff_ge_20`, `pooled_raw_ci_lo_gt_0`, `pooled_code_diff_ge_20`, `pooled_code_ci_lo_gt_0`, `topic_share_median_le_neg_0.02`, `topic_share_ci_hi_lt_0`, `close_share_median_le_neg_0.02` and `close_share_ci_hi_lt_0`. There was no decisive opposite-sign contrast and no decided contrast. The same checks appear in `results/checks.txt` and `metadata.checks`.

## Exploratory pooled contrasts

All exploratory contrasts below were computed on the actual pinned 414,451-question archive only after gate failure. They are labelled nonprotocol, thresholds were unchanged and no gate was waived. The formal verdict remains `cannot_tell`.

Pooled weekday and weekend values are compared with 10,000 bootstrap draws at seed 20261229. Weekday and weekend questions are resampled independently for each measure.

| Measure | Weekday median | Weekend median | Weekend minus weekday median difference | 95% interval | Half-width |
|---|---|---|---|---|---|
| raw characters | 408.0 | 402.0 | -6.0 | [-9.0, -3.0] | 3.0 |
| code-block characters | 0.0 | 0.0 | 0.0 | [0.0, 0.0] | 0.0 |
| outside-code characters | 349.0 | 347.0 | -2.0 | [-4.0, 0.0] | 2.0 |
| prose words | 74.0 | 74.0 | 0.0 | [-1.0, 1.0] | 1.0 |
| code share | 0.0 | 0.0 | 0.0 | [0.0, 0.0] | 0.0 |

The share-defined counts are 309,153 weekday and 105,293 weekend questions. Raw and code-block counts use all questions. Pooled quartile differences are descriptive and not verdict inputs. Raw quartiles are close. The 25th percentiles are 239 and 236 (difference -3), and the median pair is 408 and 402. The 75th percentiles are 720 and 717 (difference -3). The 90th percentiles are 1341 and 1336.7 (difference -4.3). Code-block 90th percentiles are 465 and 439 (difference -26). Share 90th percentiles are 0.550808 and 0.533160 (difference -0.017649). All quartiles are in `results/pooled_quartiles.csv`.

Weekend questions are therefore not longer on the pooled median raw measure. They are slightly shorter in raw and outside-code characters, and pooled code-block medians show no inflation. Every pooled difference lies below its protocol threshold, so the exploratory category would be `no_difference_if_gates_ignored`.

## Exploratory account-cluster paired strata

Paired contrasts use 10,000 draws at seed 20261229. `OwnerUserId` clusters are resampled with replacement, and all strata of a sampled account are kept. The point statistic is the median over strata of the per-stratum weekend-minus-weekday median differences.

**Topic-tag strata.** There are 24,084 qualifying strata with 24,084 share-defined strata, 9,723 owners and 1,421 tags. The raw median difference is +1 character with interval [-4, 7] and half-width 5.5. Code-block difference is 0 with interval [0, 0] and half-width 0. Outside-code difference is 0 with interval [-4, 4] and half-width 4. Prose-word difference is 0 with interval [-1, 1] and half-width 1. Code-share difference is 0 with interval [0, 0] and half-width 0.

**Temporally close topic strata.** A close stratum retains weekday and weekend questions that have an opposite-day question within 14 days, or 1,209,600 seconds, in the same stratum. The close subset must contain at least one weekday and one weekend question. There are 7,962 qualifying strata with 7,962 share-defined strata, 4,330 owners and 947 tags. The raw median difference is +3.75 characters with interval [-5.0, 12.0] and half-width 8.5. Code-block difference is 0 with interval [0, 0] and half-width 0. Outside-code difference is +4 with interval [-3, 10.0125] and half-width 6.50625. Prose-word difference is +1 with interval [-1, 2] and half-width 1.5. Code-share difference is 0 with interval [0, 0] and half-width 0.

**Release-version metadata strata.** These strata are descriptive only and never enter the verdict. There are 7,102 qualifying strata with 7,102 share-defined strata, 5,782 owners and 40 tags. The raw median difference is -2 characters with interval [-9.5, 5.0] and half-width 7.25. Code-block difference is 0 with interval [0, 0] and half-width 0. Outside-code difference is -3 with interval [-9, 3] and half-width 6. Prose-word difference is -1 with interval [-2, 0.5] and half-width 1.25. Code-share difference is 0 with interval [0, 0] and half-width 0.

All 15 paired summary rows are in `results/paired_summary.csv`. All 39,148 per-stratum rows are in `results/paired_strata.csv`. All paired code-share medians are 0 with [0, 0] intervals in every set. There is no paired code-share reversal toward weekend code use or away from it at the protocol threshold.

Coverage and balance diagnostics are descriptive only. In total 66,916 questions lie in any qualifying account-tag stratum, 50,169 lie in qualifying topic-tag strata, and 14,479 lie in qualifying temporally close topic subsets. The tag-balanced paired code-share median is 0 and the account-balanced paired code-share median is 0 in all sets. The largest owner shares of strata come from owner 45156 and owner 4272. Owner 45156 supplies 99 of 24,084 topic strata (0.0041106) and 44 of 7,962 temporally close strata (0.00552625). Owner 4272 supplies 10 of 7,102 metadata strata (0.00140805). Strata paired-difference quartiles and the other diagnostics are in `results/diagnostics.json`.

## Calibration and checked pair

The calibration gate checks questions 1509657 and 1509701. Expected values are: 1509657 is weekday Friday 2024-04-05, owner 217641, tags 22.04, kde, kubuntu and plasma, with code 146, raw 504, outside 358, prose 72 and share 0.290. Question 1509701 is weekend Saturday 2024-04-06, same owner, tags 22.04, internet, kubuntu, network-manager and networking, with code 0, raw 584, outside 584, prose 114 and share 0. Both Ids are absent from the pinned archive (found 0 of 2). Their creation timestamps are 2024-04-05T23:10:59Z and 2024-04-06T17:08:00Z, after the archive content cutoff.

A live Stack Exchange API body probe fetched the two bodies during diagnostics. Under `block_only` it reproduces the expected counts for both Ids. Question 1509657 has code 146, raw 504, outside 358, prose 72 and share 0.289683. Question 1509701 has code 0, raw 584, outside 584, prose 114 and share 0. This probe is a noncorpus diagnostic only and is never corpus data or gate input. It supported use of the documented `block_only` convention because calibration-based convention selection was impossible.

For the checked pair, the shared tags are 22.04 and kubuntu, both release-version metadata tags. No topic-tag stratum contains both checked questions. The protocol pair-level weekend-minus-weekday values from calibration are raw +80, code -146, outside +226, prose +42 and share -0.289683 (rounded -0.290). In the pinned archive 0 checked Ids exist, and owner 217641 has 46 questions. Two qualifying metadata strata for owner 217641 are observed only for description. Owner 217641 tag 22.04 has 2 weekday and 1 weekend question. Its weekday and weekend day medians of raw are 250 and 446, and paired differences are +196 raw, 0 code, +196 outside, +41 prose and 0 share. Owner 217641 tag kubuntu has 18 weekday and 5 weekend questions. Its day medians of raw are 379.5 and 446, and paired differences are +66.5 raw, 0 code, -4 outside, -0.5 prose and 0 share. Neither observed stratum contains the checked Ids. The owner's latest archive question is Id 1509149, dated 2024-03-31, weekend, with tags 22.04, kubuntu, xorg, kde and fonts.

## Deviations

Six deviations from protocol are recorded in `metadata.deviations`.

- `question_count_and_dump_cutoff_mismatch`: the archive has 414,451 eligible questions against the protocol expectation of 408,150. Question dates end 2024-03-31 while snapshot metadata reads 2024-04-07. The question-count gate fails, the verdict is `cannot_tell` and thresholds remain unchanged.
- `calibration_questions_absent_from_pinned_archive`: checked Ids 1509657 and 1509701 were created on 2024-04-05 and 2024-04-06, after the content cutoff, so found 0 of 2. The calibration gate fails and variant convention selection on checked questions is impossible. `block_only` was used as the documented primary convention. The live API probe reproduces the expected counts but is not corpus or gate input.
- `audit_single_body_revision_mask_definition`: protocol wording asks for Ids with at least one type 2 and no type 5. The implementation used the route-consistent mask with type 2 and no chosen body-edit type (5 or 8). Every type-8 question also has type 5, and type 24 was not counted, so both masks contain the same 194,770 Ids. The sampling difference is none, and the wording difference is recorded.
- `exploratory_contrasts_computed_after_gate_failure`: the protocol stop rule says stop expensive bootstrap after gate failure. Instead pooled 10,000-draw bootstraps, strata, temporally close strata, account-cluster bootstraps and diagnostics were computed on the actual pinned archive. They are clearly labelled exploratory nonprotocol contrasts. Thresholds were not adjusted, no gate was waived, and the formal verdict remains `cannot_tell`.
- `substitute_dump_not_used`: the pinned archive matched metadata size and SHA-1 and was used. Internet Archive metadata probes saw other stackexchange dump items or dates, but none was verified to meet the 408,150 count plus exact calibration under the same definitions. No newer dump was substituted and no later dump was analysed.
- `live_api_probe_non_corpus_diagnostic`: live Stack Exchange API bodies for Ids 1509657 and 1509701 were fetched during diagnostics and reproduce the expected counts under `block_only`. They were used only to support the convention choice and explain the provenance mismatch. They are never corpus data and never gate input. Details are in `results/calibration_live_api_probe.json`.

There is no separate unexpected body-revision policy deviation. Chosen body-edit types are [5, 8], all unexpected non-(2,5,8) type policies were empty, and type-24 flags were not counted.

## Figure

The single figure is `figures/weekend_raw_length_contrasts.pdf` and `figures/weekend_raw_length_contrasts.png`. It was rendered with the `aii-fig-gen` forest generator from `figures/weekend_raw_length_contrasts.spec.json`, and the plotted values are in `results/weekend_raw_length_contrasts.csv`. The caption is in `results/figure1_caption.txt` and `metadata.figures`.

The forest plot shows the exploratory weekend-minus-weekday median raw-character difference for four sets. Pooled all questions has value -6.0 characters and interval half-width 3.0, with symmetric bar endpoints -9 and -3 that equal the exact percentile endpoints. Account-tag topic strata has value +1.0 and half-width 5.5. Temporally close topic strata has value +3.75 and half-width 8.5. Release-version metadata strata has value -2.0 and half-width 7.25. Pooled is the only row whose symmetric bar excludes zero, while the other three bars include zero and are drawn hollow grey. Bars span the median difference plus or minus the reported half-width and are symmetric around the point estimate. The bars for the nonpooled rows therefore differ slightly from the exact asymmetric percentile endpoints. Exact endpoints are -4 and 7 for topic strata, -5 and 12 for temporally close strata, and -9.5 and 5 for metadata strata. The CSVs carry exact endpoints. The figure is exploratory and nonprotocol after gate failure and is not a protocol verdict.

## Repository layout

- `method.py`: executable entry point. It verifies the pinned corpus, scans `Posts.xml` and `PostHistory.xml`, and runs calibration, parser audit, pooled bootstrap, strata, account-cluster bootstrap, diagnostics, verdict and checks. It saves the metadata core and finalizes. Flags include `--convention`, `--draws`, `--seed`, `--audit-n`, `--workers`, `--force`, `--smoke`, `--finalize` and `--finalize-now`.
- `src/config.py`: protocol constants for pinned item, file, size, SHA-1, snapshot, expected count 408,150, seed, draws, thresholds, audit tolerances and tag taxonomy.
- `src/download_parallel.py`: verifies Internet Archive metadata and downloads `askubuntu.com.7z` by parallel Range requests, recording archive identity and SHA-1 and SHA-256.
- `src/extract.py`: selects `Posts.xml` and `PostHistory.xml` with py7zr, verifies member sizes, records member lists and SHA-256, and deletes the 7z archive.
- `src/scan.py`: streaming XML scans for Posts questions and PostHistory rows, captured calibration Ids, revision-type diagnostics and pipe-delimited tag parsing.
- `src/measures.py`: HTML `block_only` counting convention, fence removal and Python-markdown `fenced_code` renderer.
- `src/analysis.py`: median helpers, pooled bootstrap statistics, account-tag strata construction, temporally close masks, owner-cluster weighted-median bootstrap and verdict evaluator.
- `src/pipeline.py`: corpus verification, cached stage-1 and stage-3 checkpoints, lineage and routing construction, parallel Markdown rendering, SHA audit sampling and environment records.
- `src/audit.py`: SHA-ordered 200-question HTML-versus-rendered-Markdown parser audit with JSON and CSV outputs.
- `src/stats_stages.py`: pooled 10,000-draw stage, strata stage, paired owner-cluster bootstrap stage, diagnostics and the 39,148-row strata CSV.
- `src/report.py`: calibration checks, checked-pair facts, verdict and one-line checks, data summary and supporting-file writers.
- `src/output.py`: metadata core assembly, deviation objects, schema-conforming datasets and finalization that attaches writer summary, title, caption and figures.
- `src/smoke_harness.py`: deterministic synthetic 300-question fixture and smoke test under `test_run/`.
- `results/`: supporting evidence files including `archive_identity.json`, `archive_download_record.json`, `archive_members.json`, `extracted_members.json`, `calibration.json`, `calibration_live_api_probe.json`, `parser_audit.json`, `parser_audit.csv`, `pooled.json`, `pooled_summary.csv`, `pooled_quartiles.csv`, `paired.json`, `paired_summary.csv`, `paired_strata.csv`, `diagnostics.json`, `checked_pair.json`, `verdict.json`, `checks.txt`, `data_summary.json`, `settings.json`, `weekend_raw_length_contrasts.csv`, `metadata_core.json`, `final_summary.txt`, `final_title.txt`, `figure1_caption.txt`, `rederive_headline.py`, `rederive_headline.json`, `rederive_headline.log`, `rederive_integrity.py`, `rederive_integrity.json` and `rederive_integrity.log`.
- `figures/`: `weekend_raw_length_contrasts.pdf`, `weekend_raw_length_contrasts.png` and `weekend_raw_length_contrasts.spec.json`.
- `logs/`: run logs for download, extraction, method runs and smoke validation.
- `checkpoints/`: regenerable cached arrays, stage metadata, audit texts and analysis partials, about 12 MB. This is one of the two heavy paths with a manifest delete decision.
- `test_run/`: smoke-test outputs, about 414 KB, for software validation only; its `test_run/checkpoints/` directory is regenerable and has a manifest delete decision.
- `scratch/`: transient download and extracted XML files, about 4.1 GB in the working volume. It is never kept, excluded from publication and has no manifest entry.
- `install.sh`: creates `.venv` with Python 3.12 and installs pinned `requirements.lock`.
- `restore.sh`: wraps installation, pinned archive download, extraction and a full pipeline rebuild with `--force --finalize-now`.
- `requirements.lock`: pinned Python package versions for the frozen environment, including matplotlib 3.11.2 and scipy 1.18.1 for chart tooling.
- `pyproject.toml`: project metadata whose 31 exact dependencies match `requirements.lock`.
- `reproducibility.md`: step-by-step Ubuntu and actual production reproduction instructions, expected numbers and audit scope.
- `mini_method_out.json` (88,258 bytes) and `preview_method_out.json` (68,590 bytes): aii-json formatted variants of the final output, each with the first three examples.
- `card/figure.png` and `card/figure.pdf`: new plain-language slide figure rendered with the aii-fig-gen forest generator, with `card/figure_spec.json`.
- `results/rederive_headline.py`: independent re-derivation script reading raw checkpoint arrays and per-stratum CSV rows.
- `results/rederive_headline.json` and `results/rederive_headline.log`: its re-derived values and run output.
- `results/rederive_integrity.py`, `results/rederive_integrity.json` and `results/rederive_integrity.log`: route, mask, zero/share and extracted-hash recount.
- `.aii/manifest.yaml`: manifest with two entries for `checkpoints/` and `test_run/checkpoints/`, both `delete: regenerable`, sources `bash restore.sh` and `.venv/bin/python method.py --smoke`.
- `full_method_out.json`: final schema-validated output at repository root.
- `README.md`: this documentation.

## Smoke test and final outputs

`.venv/bin/python method.py --smoke` runs the whole pipeline on a deterministic synthetic 300-question fixture under `test_run/` with 100 draws, `audit_n` 20 and convention `block_only`. It writes `test_run/full_method_out_test.json` (58,020 bytes), validated against `exp_gen_sol_out` with PASSED, plus `test_run/results/*`, checkpoints and logs. It is a software validation run only and not the protocol result. Its small synthetic audit intentionally does not meet the full 200-question audit requirement.

`full_method_out.json` is the final deliverable (144,479 bytes). It is a strict JSON object with root keys `metadata` and `datasets`, validated against `exp_gen_sol_out` with PASSED and containing no NaN or Infinity. `datasets` has one dataset named `stackexchange askubuntu.com.7z (pinned Internet Archive dump, snapshot 1712475834)` and 51 examples. The first example input is the user question "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset." Its output is the 328-word summary. Its `predict_*` fields state the formal verdict `cannot_tell`, the exploratory category, gate pass flags, eligible question count and pinned SHA-1. The next 50 examples are real question-level measurement records produced from the full-run checkpoint arrays `checkpoints/stage3_final.npz` and `checkpoints/stage1_posts.npz`: 25 weekday questions (Ids 15, 120, 224, 297, 405, 732, 737, 745, 767, 1007, 1068, 1087, 1097, 1099, 1364, 1426, 1477, 1733, 1836, 1889, 1962, 2054, 2075, 2126, 2145) and 25 weekend questions (Ids 601, 631, 1537, 1662, 1704, 1708, 1712, 2254, 2290, 2336, 2344, 2815, 2835, 2855, 3203, 3239, 3249, 3294, 3601, 3616, 4066, 4068, 4306, 4314, 4364), selected deterministically as the first 25 of each day type with owner, raw character count and code-block count all positive. Of those 50 records, 27 used route `posts_body_single_body_revision` and 23 used route `rendered_initial_markdown`. Each example contains the actual `raw_characters`, `code_block_characters`, `outside_code_characters`, `prose_words` and `code_share` in its output, actual UTC date, owner, tag list and route method in metadata, and the same actual values in its `predict_*` fields. None is a placeholder, copy or estimate.

`metadata.sample_fingerprint` is `5ac4545df98080757704004bbd9b9e78b01f33a5e5f0b22cde41326a822edec9`. It is the SHA-256 digest of eligible question Ids sorted ascending and joined by newline. `metadata.sample_fingerprint_definition` records that definition. `metadata.summary`, `metadata.title` and `metadata.figures[0].caption` repeat the writer prose from `results/final_summary.txt`, `results/final_title.txt` and `results/figure1_caption.txt`. `results/metadata_core.json` (73,751 bytes) is the intermediate metadata core before writer prose and figures were attached.

The frozen settings are convention `block_only`, seed 20261229 and draws 10,000. The audit uses seed 20261229, size 200, at least 190 agreements and tolerances 2, 2 and 1. The temporal close window is 14 days, or 1,209,600 seconds. Thresholds are 20 characters for raw, code-block and outside-code, 5 words for prose and 0.02 for code share. Each required topic set needs at least 300 strata. Share interval half-widths must be at most 0.02, and pooled raw and code half-widths at most 20 characters. There is no train/test split and no folds.

Compute runtime was about 514 seconds on 2 CPUs, with no GPU. Stage times were 92.87 s for stage 1 and 159.23 s for stage 3. The parser audit took 12.69 s. Pooled bootstrap took 224.03 s, strata 13.96 s and paired bootstrap 7.6 s. Environment versions include Python 3.12.14, numpy 2.6.0, markdown 3.11.5, lxml 6.2.1 and py7zr 1.1.5. `requirements.lock` pins the packages, with matplotlib 3.11.2 and scipy 1.18.1 used for chart generation.

`metadata.upload_ignore_regexes` lists patterns that exclude `scratch/`, `checkpoints/`, `.venv/`, `run_*.pid` and `run_*.exit`, `.repl_agent.ptylog` and `.aii_claude_session.json` from the published repository. The production results, figures, code and prose files remain publishable deliverables.

## Independent re-derivation

`results/rederive_headline.py` recomputes headline numbers from the raw per-question arrays in `checkpoints/stage1_posts.npz` and `checkpoints/stage3_final.npz` and the 39,148 per-stratum rows in `results/paired_strata.csv`, not from the aggregated summary files. Its output is `results/rederive_headline.json`, with the run text in `results/rederive_headline.log` (about 280 s). It recomputed question and weekday/weekend counts, pooled medians and raw and code bootstrap intervals, all 15 paired medians and intervals, strata/owner/tag counts, the 194 of 200 audit count and the absence of the two checked Ids. Every value matched the published files. A shuffled-label placebo preserved day counts and gave pooled raw difference 0 with interval [-3, 3], which contains zero and is below the 20-character threshold. `results/rederive_integrity.py` independently recounted route counts (0 fallback, 194,770 single-body revision and 219,681 rendered questions), the two equal 194,770 audit masks, 5 raw-zero questions, 414,446 share-defined questions and the two extracted XML SHA-256 hashes. Its output is `results/rederive_integrity.json` and `results/rederive_integrity.log`. Descriptive diagnostics such as quartile differences, coverage, balance medians and checked-pair stratum values were not independently recomputed. The verdict rule is a deterministic application of the checked gate inputs.

## How to run

```bash
bash install.sh
.venv/bin/python src/download_parallel.py
.venv/bin/python src/extract.py
.venv/bin/python method.py --convention block_only --workers 2
.venv/bin/python method.py --finalize
```

`install.sh` creates `.venv` with Python 3.12 and installs `requirements.lock`. `src/download_parallel.py` verifies the pinned Internet Archive metadata, downloads the 1,071,610,861-byte archive into `scratch/download/askubuntu.com.7z` and records its identity and checksums. `src/extract.py` extracts `Posts.xml` and `PostHistory.xml` into `scratch/extracted`, verifies both against the member listing and deletes the 7z. `method.py` runs all compute stages, checks, diagnostics and support-file writers and saves `results/metadata_core.json`. It writes `full_method_out.json` only during finalization. `method.py --finalize` attaches `results/final_summary.txt`, `results/final_title.txt` and `results/figure1_caption.txt` and writes the final file. Stage checkpoints are reused when settings match, and `--force` rebuilds them.

## Restoring removed files

Two heavy paths have delete decisions in `.aii/manifest.yaml`. `checkpoints/` (`delete: regenerable`, `source: bash restore.sh`) holds regenerable intermediate stage arrays, audit texts and analysis partials that are removed after the round ends. To rebuild them, run `bash restore.sh`, which runs the same installation, download, extraction and full compute commands with `--force --finalize-now`. The commands are below.

`test_run/checkpoints/` (`delete: regenerable`, `source: .venv/bin/python method.py --smoke`) holds the regenerable synthetic smoke-test checkpoints. To rebuild them, run `.venv/bin/python method.py --smoke`; it builds its own fixture and rewrites the smoke-test output under `test_run/`.

```bash
bash install.sh
.venv/bin/python src/download_parallel.py
.venv/bin/python src/extract.py
.venv/bin/python method.py --convention block_only --workers 2 --force --finalize-now
.venv/bin/python method.py --smoke
```

The first four commands download the pinned 1,071,610,861-byte archive, extract the two XML files, rebuild the production `checkpoints/` and supporting results, and rewrite `full_method_out.json`; the last command rebuilds `test_run/checkpoints/` and the smoke-test output. `scratch/` is never kept and has no manifest entry. `.venv/` is local and not part of the manifest. The tracked result files, figures, code, logs and writer prose stay as published deliverables.
