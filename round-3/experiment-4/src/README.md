# Weekend versus weekday question length on Ask Ubuntu: a ten-release sweep

## What was studied and what the result is

The research request is: "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset." The study asks whether weekend Ask Ubuntu questions are longer and more code-heavy than weekday questions, and whether that pattern reverses when the same asker posts under the same topic tag. The data source is the official Internet Archive Ask Ubuntu Stack Exchange data dump releases published after the cutoff epoch 1712475834 (2024-04-07T07:43:54Z). Every number is computed from downloaded archives; no live API body is used as a gate input.

The formal verdict is **cannot_tell**, with reason `gate failure(s): count_gate`. Ten chronological releases were swept. No release has exactly 408150 eligible questions, so no release satisfies the gate conjunction (eligible count exactly 408150, both calibration records exact, parser audit at least 190 of 200). The qualifying release is none. The latest release `stackexchange_20260930` is analyzed only as an exploratory fallback slice; its contrasts are exploratory nonprotocol results, thresholds unchanged and no gate waived, and they do not change the formal verdict. If the gates are ignored, the exploratory category is `no_difference_if_gates_ignored`. No contrast is decided under the protocol. The pooled raw interval excludes zero, but its magnitude of 5 characters is below the 20-character threshold, so it is not a decided contrast.

## Protocol and sweep

### Eligible questions and the body measurement convention

An eligible question is a Posts row with `PostTypeId=1` and `CreationDate < 1712475834`. The artificial post Ids 1000000001 and 1000000010 are excluded if present. Weekend is Saturday or Sunday in the UTC date of `CreationDate`; weekday is Monday-Friday.

The as-posted body is the lowest-Id PostHistory row with `PostHistoryTypeId=2` (the initial body). If that is the only body revision, the study measures `Posts.Body` HTML; otherwise it renders the initial Markdown body with python-markdown `fenced_code`, removes tags, decodes entities and fence lines. The primary measurement convention is `block_only`. Under `block_only`, raw characters are non-whitespace visible characters; code-block characters are non-whitespace characters inside `<pre>`; outside-code characters are raw characters minus code-block characters; prose words are whitespace-separated tokens outside `<pre>`; and code share is code-block characters divided by raw characters when raw is above zero.

### Calibration and parser audit

Two calibration records were evaluated for every release, and all ten releases pass. Question 1509657 is weekday Friday 2024-04-05, OwnerUserId 217641, tags 22.04, kde, kubuntu, plasma, with code-block 146, raw 504, outside-code 358, prose 72, share 0.290 (146/504 = 0.289683, rounded to three decimals). Question 1509701 is weekend Saturday 2024-04-06, the same owner, tags 22.04, internet, kubuntu, network-manager, networking, with code-block 0, raw 584, outside-code 584, prose 114, share 0.0.

The parser audit orders single-body-revision eligible question Ids by the SHA-256 of the string `20261229:<question Id>`, ascending, and takes the first 200. A match requires `|code-block difference| <= 2` characters, `|raw difference| <= 2` characters, and `|prose difference| <= 1` word between the `Posts.Body` HTML measures and the rendered lowest-Id type-2 Markdown measures. The gate passes if at least 190 of exactly 200 agree. The audit was run on the latest slice `stackexchange_20260930`: 200 audited, 194 agree, 6 disagree, gate PASS. The audit sample fingerprint is `ecac19e3df62277af1b7fe74d98a56e25e99525a59efc23b51000a8a691386e8`; the six mismatch question Ids are 1071847, 1334171, 1404105, 1068664, 898718 and 1456329.

### Strata and bootstraps

For account-tag strata, each eligible question with owner at least 0 is bucketed by deduped tag into an `(OwnerUserId, tag)` pair; buckets without both a weekday and weekend question are skipped. A topic tag is any tag that is not a release-version metadata tag under the staged taxonomy (codenames list, flavors list, regex `^[0-9]{2}\.[0-9]{2}(\.[0-9]+)?$`). The topic strata set (`topic_all`) uses qualifying topic strata. Temporally close topic strata (`topic_close`) retain weekday questions that have some weekend question within 1,209,600 seconds and weekend questions that have some weekday question within 1,209,600 seconds (inclusive), then recompute the per-stratum differences on the retained subsets. Release-version metadata strata (`metadata`) are descriptive only.

For a stratum, the weekend-minus-weekday difference for raw characters, code-block characters, outside-code characters and prose words is median of the weekend subset minus median of the weekday subset. For code share, subsets are limited to questions with raw above zero, and the difference is defined only when both subsets are nonempty. The pooled contrast uses 10,000 bootstrap draws at seed 20261229; weekday and weekend questions are resampled independently for each measure, and the 95% interval is computed by linear interpolation at percentiles 2.5 and 97.5, with half-width = (hi - lo) / 2. The account-cluster paired bootstrap uses one vote per stratum at the point statistic, which is the median over strata of the per-stratum weekend-minus-weekday differences; each draw resamples OwnerUserId clusters with replacement and keeps all strata of a sampled owner, with duplicate owners counting duplicate votes, using a fresh `default_rng(20261229)` per `(set, measure)` and 10,000 draws. The draw statistic is the weighted median of sorted stratum differences, and the 95% interval uses the same percentile rule.

Thresholds are pooled raw and code-block differences at least +20 characters with interval above 0; pooled prose difference below +5 words; pooled outside-code difference below +20 characters; topic and temporally close paired code-share median difference at most -0.02 with the interval entirely below 0 and half-width at most 0.02, over at least 300 strata each.

### Gates and verdict rule

The reported gate conjunction has five gates: `count_gate` (eligible questions exactly 408150); `calibration_gate` (both calibration records exact); `parser_audit_gate` (exactly 200 sampled and agree count at least 190); `strata_count_gate` (topic qualifying strata at least 300 AND topic share-defined strata at least 300 AND close qualifying strata at least 300 AND close share-defined strata at least 300); and `paired_interval_gate` (topic code-share half-width at most 0.02 AND close-topic code-share half-width at most 0.02). Any gate failure returns the formal verdict `cannot_tell`; contrasts cannot change that verdict. If gates pass, support needs all positive conditions; a decisive opposite contrast counts against; all contrasts inside thresholds mean no difference; too few strata or a half-width above 0.02 also means `cannot_tell`.

## Ten-release sweep

The ten releases, in chronological order, were verified against Internet Archive metadata (size, SHA-1 and mtime present and published after cutoff), downloaded, size and SHA-1 verified, extracted only `Posts.xml` and `PostHistory.xml`, extracted sizes verified against the listing, Posts-scanned and calibration-evaluated. All ten archive verifications pass, all ten calibration evaluations pass, ten of ten releases were checked and the sweep is complete with no unavailable items and no near-candidate failures. Eligible counts range from 402854 to 412383, and no release equals 408150.

| release | eligible | delta vs 408150 | q_all | post-cutoff | weekday | weekend |
|---|---:|---:|---:|---:|---:|---:|
| `stackexchange_20240630_revised` | 412383 | +4233 | 415987 | 3604 | 307565 | 104818 |
| `stackexchange_20240930` | 411830 | +3680 | 419518 | 7688 | 307148 | 104682 |
| `stackexchange_20241231` | 402854 | -5296 | 414012 | 11158 | 300500 | 102354 |
| `stackexchange_20250331` | 409492 | +1342 | 423665 | 14173 | 305337 | 104155 |
| `stackexchange_20250630_rev2` | 409020 | +870 | 424258 | 15238 | 304994 | 104026 |
| `stackexchange_20250930` | 408824 | +674 | 425051 | 16227 | 304840 | 103984 |
| `stackexchange_20251231` | 408637 | +487 | 425076 | 16439 | 304704 | 103933 |
| `stackexchange_20260331` | 408427 | +277 | 424860 | 16433 | 304549 | 103878 |
| `stackexchange_20260630` | 408283 | +133 | 425387 | 17104 | 304441 | 103842 |
| `stackexchange_20260930` | 408157 | +7 | 425349 | 17192 | 304354 | 103803 |

All ten releases have missing-date count 0. Artificial rows appear only in `stackexchange_20250630_rev2` (2 rows) and not in the latest release. The first nine releases have status `count_only_complete`; the latest has status `exploratory_fallback_analyzed`. The `raw_zero_count` field in the sweep table is a preliminary stage 1 Posts scan count of 2 for every release. On the analyzed latest slice, the final route-aware measurement counts raw=0 questions = 5 after edited bodies are rendered; share is defined on 408152 questions.

## Analyzed latest slice: stackexchange_20260930

Archive provenance: metadata size 1150048747 bytes, SHA-1 9180981127c1df58b1380ed3b110550ee320f522, mtime epoch 1791750892 = 2026-10-11T20:34:52Z; downloaded SHA-256 b4b09bbb780b04dfcb2a7938a09c5108126b83afcc84f439454b6ee8e62d7ff6; 10 members in the archive; extracted `Posts.xml` 1464654738 bytes with SHA-256 02a7e2bfaafc07d329e5e1b0f081632c4bca3031654f022b4881569af3541247; extracted `PostHistory.xml` 3047129812 bytes with SHA-256 b2abadad975946c482b77ac522e557c9490227ae98f35bd5aedf4cbe71c58af5.

Counts: eligible questions 408157 against expected 408150, delta +7, count gate FAIL. `q_all` 425349 = eligible 408157 + post-cutoff 17192 + missing creation date 0. Weekday 304354; weekend 103803; missing owner count 8189; raw=0 questions 5; share-defined questions 408152 (weekday 304350, weekend 103802). Boundary window 604800 seconds: last 7 days before cutoff 190 questions, first 7 days after 162, exactly at cutoff 0. Artificial rows seen 0. Minimum creation epoch 1231400875 (2009-01-08T07:47:55Z); maximum 1712475214 (2024-04-07T07:33:34Z). Distinct tags 3164; tag incidence total 1145217; distinct topic tags 3121 and metadata tags 43.

Routes: rendered_initial_markdown 217973, posts_body_single_body_revision 190184, fallback_posts_body_no_type2 0; route sum 408157. Body-edit types counted are [5, 8]; questions with type 2 = 408157, type 5 = 217973, type 8 = 1378, type 24 = 59755 (type-24 rows are present but their text is not body-like under the mean-text-length policy and they are not counted as body revisions); any body edit 217973; repeated type-2 questions 0. The PostHistory scan has rows_total 3202472, rows_for_question_postids 2109661, and type2_rows_for_questions 408157.

Gate results on this slice: `count_gate` FAIL (408157 vs exactly 408150); `calibration_gate` PASS (found 2/2, both exact); `parser_audit_gate` PASS (194/200, at least 190, tolerances code-block at most 2, raw at most 2, prose at most 1); `strata_count_gate` PASS (topic qualifying 23686, topic share-defined 23686, close qualifying 7825, close share-defined 7825, all at least 300); `paired_interval_gate` PASS (topic share half-width 0, close share half-width 0, both at most 0.02). The formal verdict stays `cannot_tell`.

Data invariants PASS: raw = code-block + outside-code on every row; weekday+weekend = 304354+103803 = 408157; routes sum 408157; `q_all` = 408157+17192+0. The analyzed archive provenance check PASS: metadata fields present, published after cutoff, size and SHA-1 match, download verified, HEAD content-length and last-modified match when present, extraction verified. The expected latest smoke anchors `q_all=425349` and `eligible=408157` match the scan, so there is no latest anchor mismatch. The sample fingerprint is the SHA-256 hex digest of all eligible question Ids on the analyzed slice sorted ascending and joined by newline with no trailing newline: `06d581977a0753eb9302f5b3d961543ebd2c41fbe10ad2be060165a8be39969a`.

## Exploratory contrasts on the latest slice

All contrasts below are exploratory nonprotocol results computed after the count gate failure. Thresholds were unchanged and no gate was waived; the formal verdict remains `cannot_tell`.

### Pooled bootstrap, 10,000 draws at seed 20261229

| measure | weekday median | weekend median | weekend-minus-weekday difference | 95% interval | half-width | weekday n | weekend n |
|---|---:|---:|---:|---|---:|---:|---:|
| raw characters | 407.0 | 402.0 | -5.0 | [-9.0, -3.0] | 3.0 | 304354 | 103803 |
| code-block characters | 0.0 | 0.0 | 0.0 | [0.0, 0.0] | 0.0 | 304354 | 103803 |
| outside-code characters | 349.0 | 347.0 | -2.0 | [-4.0, 0.0] | 2.0 | 304354 | 103803 |
| prose words | 74.0 | 74.0 | 0.0 | [-1.0, 1.0] | 1.0 | 304354 | 103803 |
| code share | 0.0 | 0.0 | 0.0 | [0.0, 0.0] | 0.0 | 304350 | 103802 |

The pooled raw characters difference of -5.0 has an interval excluding zero, but its magnitude is below the 20-character threshold, so this contrast is not decided under the protocol. All other pooled contrasts fail the interval-excludes-zero or threshold condition.

### Account-cluster paired strata bootstrap, 10,000 draws at seed 20261229

For raw characters: account-tag topic strata (`topic_all`, 23686 strata, 9536 owners) have median difference +1.5 with interval [-3, 7] and half-width 5.0; temporally close topic strata (`topic_close`, 7825 strata, 4254 owners) have +3.0 with interval [-5, 12] and half-width 8.5; release-version metadata strata (descriptive, 7003 strata, 5699 owners) have -1.5 with interval [-9, 6] and half-width 7.5. Code share has median difference 0.0 with interval [0, 0] in all three stratum sets. The paired measures for code-block characters, outside-code characters and prose words also show zero median differences in all three sets (all measures are in `results/paired.json`). The two topic sets' raw intervals span zero. Both topic and close code-share half-widths are 0, at most 0.02, and stratum counts 23686 and 7825 are at least 300.

### Strata diagnostics and checked-pair observation

Topic strata owners 9536, tags 1409; top owner 45156 with 99 strata (share 0.00417968); top tag wireless with 994 strata (share 0.0419657). Close strata owners 4254, tags 937; top owner 45156 with 44 strata (share 0.005623); top tag drivers with 392 strata (share 0.05009). Metadata strata owners 5699, tags 40; top owner 4272 with 10 strata; top tag 16.04 with 988 strata (share 0.14108). Total account-tag buckets 995306; buckets with both weekday and weekend 30689. Questions covered by any qualifying stratum 65887; topic_all 49432; close subset 14272; distinct tags in strata total 1449; topic strata without a close pair 15861. Tag-balanced and account-balanced paired code-share medians are all 0.0. The checked-pair diagnostic found both calibration questions; no protocol-named strata contain both. Owner 217641 has 48 questions; observed owner-tag strata are tag 22.04 (3 weekday, 2 weekend; raw weekday median 315, weekend 521, difference 206; code share 0) and tag kubuntu (19 weekday, 6 weekend; raw 386 vs 521, difference 135; outside-code -2; prose +2; code share 0), both metadata-class descriptive strata and not used for the verdict. Descriptive pooled quartile differences (non-verdict) are: raw p25 weekday 239 vs weekend 236, difference -3; p75 718 vs 715, difference -3; p90 1335 vs 1332, difference -3; code-block p90 460 vs 437, difference -23; outside-code p90 +9; prose p90 +2; code share p90 0.548005 vs 0.532404, difference -0.015601.

The exploratory category is `no_difference_if_gates_ignored`. The support-condition failures are pooled raw difference at least 20, pooled raw interval lower bound above 0, pooled code-block difference at least 20, pooled code-block interval lower bound above 0, topic code-share median at most -0.02, topic code-share interval upper bound below 0, close code-share median at most -0.02 and close code-share interval upper bound below 0. The conditions pooled prose difference below 5, pooled outside-code difference below 20, topic and close code-share half-width at most 0.02, and strata counts at least 300 are true. A decisive opposite contrast is absent; `any_decided_contrast` is false.

## Recorded deviations and rule adaptations

Five deviations are recorded in the output metadata and in `results/writer_facts.json`:

- **No release meets the gate conjunction** (`no_release_meets_gate_conjunction`): the conjunction requires eligible exactly 408150, both calibration records exact and parser audit at least 190 of 200. Across ten verified releases, all ten calibration evaluations pass, no release has eligible 408150, no near-candidate failures exist, and the qualifying release is null. Effect: formal verdict `cannot_tell`, latest slice exploratory nonprotocol only, thresholds unchanged, no gate waived.
- **Latest slice question count exceeds the expected count** (`latest_slice_question_count_exceeds_expected`): latest eligible 408157 versus expected 408150, delta +7; `q_all` 425349 = eligible + post-cutoff 17192 + missing 0; boundary counts 190 before, 162 after, 0 at cutoff. The expected latest anchors match. Effect: `count_gate` FAIL, formal verdict `cannot_tell`, all contrasts exploratory.
- **Exploratory fallback gate failure on the latest slice** (`exploratory_fallback_gate_failures_stackexchange_20260930`): status `exploratory_fallback_analyzed`; eligible 408157, delta 7; calibration passes; audit 194/200 passes; the only gate failure is `count_gate`. Effect: exploratory-only analysis, formal verdict remains `cannot_tell`, thresholds unchanged.
- **Parser-audit single-body-revision mask definition adapted** (`audit_single_body_revision_mask_definition`): the protocol wording is at least one type-2 row and no type-5 Edit Body row. The mask actually used is a type-2 row and no counted body-edit revision type; the counted body-edit types are [5, 8], including type-8 Rollback Body. Questions with type 5 = 217973, type 8 = 1378, type 24 = 59755 but type-24 rows are present with text not body-like under the mean-text-length policy and are not counted as body revisions; any body edit = 217973. The route-consistent single-body-revision mask has 190184 questions, and the literal "type-2 and no type 5" mask also has 190184 questions; the audited 200 Ids are identical (overlap 200/200). Effect: no sampling difference.
- **Exploratory contrasts were computed after gate failure** (`exploratory_contrasts_computed_after_gate_failure`): pooled 10,000-draw bootstraps, all strata, the 14-day close strata, account-cluster bootstraps and diagnostics were computed on the latest slice after the count gate failed. Thresholds were not adjusted, no gate was waived, and every contrast is labelled exploratory nonprotocol; formal verdict remains `cannot_tell`.

The final route-aware `raw_zero_count` of 5 on the analyzed slice differs from the preliminary stage 1 Posts scan value of 2 shown in the per-release sweep table; both are recorded and the final value is used in the measures. The final measured `raw_zero_count` and the preliminary scan count are not gate inputs.

## Repository layout

- `full_method_out.json` — primary output in the `exp_gen_sol_out` schema: top-level `metadata` plus one dataset entry with 61 examples (1 study-summary example, 10 per-release sweep examples, 50 actual question-level measurement examples: 25 weekday and 25 weekend). Metadata carries protocol, data summary, corpus verification, sweep, gates and checks, calibration, parser-audit summary, pooled, paired, diagnostics, checked-pair, verdict, exploratory analysis, deviations, settings, environment, runtime, evidence_files, sample fingerprint, title, summary, figures and writer references. It is written once by the assemble step.
- `mini_method_out.json`, `preview_method_out.json` — aii-json mini and preview renditions of `full_method_out.json`.
- `.terminal_claude_agent_struct_out.json` — structured artifact metadata with title, layman summary, summary, card text, card figure path, review passes, expected output paths, and upload exclusions.
- `reproducibility.md` — complete step-by-step Ubuntu reproduction instructions: prerequisites, pinned environment, data sources, exact commands for preflight, sweep, finalization, figures, card rendering, re-derivation, mini/preview and schema validation, seeds and draws, hardware and runtime notes, and expected headline results. Paths are relative, apart from the named aii skill script paths.
- `install.sh` — creates `.venv` with Python 3.12 using uv and installs `requirements.lock`.
- `pyproject.toml`, `requirements.lock` — pinned Python 3.12 dependency set.
- `method.py` — command-line entry point: `--preflight` (metadata-only archive.org checks), `--sweep` (chronological ten-release sweep), `--finalize` (aggregate and assemble), `--all` (sweep then finalize), options for draws, seed, audit-n, workers and force; resumes finished per-release results and checkpoints.
- `src/config.py` — fixed protocol constants: cutoff 1712475834, expected eligible 408150, seed and audit seed 20261229, draws 10000, close window 1209600 seconds, audit n 200 and minimum agree 190, tolerances, thresholds, artificial Ids, calibration values and release list.
- `src/download_release.py` — Internet Archive metadata verification (size, SHA-1, mtime) and range download of `askubuntu.com.7z` into `scratch/download`.
- `src/extract_release.py` — lists archive members, extracts only `Posts.xml` and `PostHistory.xml` into `scratch/extract`, verifies extracted sizes and SHA-256, records provenance, and deletes the archive after verified extraction.
- `src/scan.py` — streaming `Posts.xml` and `PostHistory.xml` scans (eligibility, boundary counts, weekday/weekend, missing owner, artificial Ids, calibration capture, tag parsing, body-edit diagnostics).
- `src/measures.py` — documented `block_only` HTML and Markdown measurement counting convention.
- `src/pipeline.py` — rendered edited-body Markdown, stage checkpoints, stage 1 and stage 3 arrays and masks.
- `src/stats_stages.py` — pooled bootstrap, account-tag strata, account-cluster bootstrap and diagnostics arrays.
- `src/calib.py` — calibration gate evaluation for one release.
- `src/audit.py` — SHA-ordered 200-question parser audit and CSV/JSON rows.
- `src/analysis.py` — pooled contrasts, strata counts, paired bootstrap, diagnostics and verdict/gate evaluation.
- `src/release_sweep.py` — per-release sweep orchestration and status recording.
- `src/report.py` — verification checks, sweep summary, verdict and supporting summaries.
- `src/output.py` — dataset example block builder.
- `src/finalize.py` — aggregate support files and assemble `full_method_out.json`; CLI `--aggregate`, `--assemble`, `--all`.
- `src/smoke_harness.py` — synthetic smoke fixture and test run confined to `test_run/`.
- `results/sweep_summary.json`, `results/sweep_summary.csv` — ten-release sweep summary and per-release table.
- `results/releases/<item>.json` — one record per release (10 files): provenance, q_all, eligible, delta, boundary counts, artificial rows seen, weekday/weekend, missing owner, calibration pass, audit fields when run, status and qualifying/analyzed flags.
- `results/archive_records/<item>.json` — per-release archive metadata, download and extraction provenance (10 files).
- `results/release_artifacts/stackexchange_20260930/parser_audit.json`, `parser_audit.csv` — detailed 200-row audit for the latest slice; also `results/parser_audit.json` and `results/parser_audit.csv`.
- `results/calibration.json` — both calibration records with every check and pass per release.
- `results/pooled.json`, `results/pooled_summary.csv`, `results/pooled_quartiles.csv` — pooled bootstrap results and descriptive quartiles.
- `results/paired.json`, `results/paired_summary.csv`, `results/paired_strata.csv` — account-cluster paired bootstrap results and per-stratum rows (38514 rows).
- `results/diagnostics.json`, `results/checked_pair.json` — stratum diagnostics, balance checks and checked-pair observed strata.
- `results/verdict.json` — formal verdict, five gates, support and opposite condition booleans and exploratory category.
- `results/checks.txt` — 53 one-line checks of the form `value=... | limit=... | result=...`, including the five gate lines (count FAIL, calibration PASS, parser audit PASS, strata PASS, paired interval PASS), the per-release archive/count/calibration checks, and the sweep conjunction FAIL_NO_QUALIFYING_RELEASE.
- `results/data_summary.json` — analyzed-slice counts, routes, tag classes, boundary, fingerprints, PostHistory scan and extraction SHA-256 values.
- `results/settings.json` — fixed constants and settings hashes for pooled, paired and strata.
- `results/question_measures.csv` — 408157 rows (one per eligible question on the latest slice, about 53 MB) with route and `block_only` measures.
- `results/weekend_raw_length_contrasts.csv` — plotted values for the figure; `results/weekend_code_share_contrasts.csv` — numeric code-share contrast table (all differences zero; no figure rendered for it).
- `results/writer_prose.json` — title, summary and figure captions; `results/writer_facts.json`, `results/publication_context.json` — factual context bundles for the prose.
- `results/rederive_headline.py` — independent re-derivation that reads kept stage arrays, archive records, `paired_strata.csv` and `parser_audit.csv`; `results/rederive_headline.json` reports `all_published_headline_numbers_match` true, 100 comparisons, audit recount 200 rows and 194 agree, elapsed 231.89 seconds; `results/rederive_headline.log`.
- `figures/weekend_raw_length_contrasts.spec.json`, `.pdf`, `.png` — one forest plot of weekend-minus-weekday median raw-character differences for pooled, account-tag topic, temporally close topic and descriptive metadata strata. Plotted values are -5.0, +1.5, +3.0 and -1.5 with half-widths 3.0, 5.0, 8.5 and 7.5 and exact intervals [-9, -3], [-3, 7], [-5, 12], [-9, 6]. The pooled row is a filled blue marker because its interval excludes zero; the other three rows are hollow grey markers because their intervals span zero. The error bar is drawn symmetrically as the interval half-width around the point and the annotation prints point plus/minus half-width. The pooled magnitude 5 is below the protocol threshold, so it is not a decided contrast. `figures/figures_manifest.json` maps the figure id `weekend_raw_length_contrasts` to its files, spec and plotted-values CSV; captions are in `results/writer_prose.json`.
- `card/figure_spec.json`, `card/figure.pdf`, `card/figure.png` — the slide card figure rendered with the aii-fig-gen chart generator in card mode. Its top panel uses the Questions axis to compare the latest archive count 408,157 with the required count 408,150; its bottom panel uses the Characters without spaces axis to compare typical weekday and weekend question lengths, 407 and 402 characters without spaces. The figure labels use plain words and no undefined jargon.
- `checkpoints/stackexchange_20260930/` — kept files `stage1.npz`, `stage1_meta.json`, `vocab.json`, `captured.json`, `stage3.npz`, `stage3_meta.json`, `audit_texts.json`; `checkpoints/analysis/pooled_partial.json` and `paired_partial.json`. These expensive intermediates are kept on the run's volume rather than in the published repository because `results/rederive_headline.py` reads them.
- `test_run/` — synthetic smoke fixture `Posts.xml` and `PostHistory.xml`, synthetic results, checkpoints and `full_method_out_test.json` (not the production output). The smoke run uses deliberately small synthetic data (68 eligible questions, 40 pooled draws, 20 paired draws, audit_n 20, calibration constants deliberately unmatched), exercises the pipeline and its test output passes the schema check.
- `test_run/checkpoints/` — regenerable synthetic smoke-run cache (about 7 KB: `analysis/pooled_partial.json` and `analysis/paired_partial.json`); marked `delete: regenerable` in `.aii/manifest.yaml`, restorable by the smoke harness command below.
- `logs/` — text run logs (`method.out`, `release_sweep.log`, per-release logs, `finalize.log`, `finalize_recheck.out`, chart logs, `smoke.out`, and `smoke_recheck.out`) recording the sweep, assembly, and final checks.
- `scratch/` — transient working area for downloads and extracted XML during a sweep; never kept, not published, and needs no manifest entry; no files remain there after verified cleanup.
- `.aii/manifest.yaml` — the decisions file: one `keep` entry for `checkpoints/` and one `delete: regenerable` entry for `test_run/checkpoints/` with the smoke-harness restore source.
- `.aii_claude_session.json`, `run_*.pid`, `run_*.exit` — small session and runner bookkeeping files, not part of the study artifacts.

## How to run

Prerequisites: Python 3.12 and uv. From the repository root:

```bash
bash install.sh
./.venv/bin/python method.py --preflight
./.venv/bin/python method.py --sweep --workers 2
./.venv/bin/python method.py --finalize
./.venv/bin/python src/smoke_harness.py
./.venv/bin/python results/rederive_headline.py
```

`bash install.sh` runs `uv venv .venv --python 3.12` and `uv pip install --python .venv/bin/python -r requirements.lock`. `--preflight` performs metadata-only archive.org checks for the ten releases. `--sweep` downloads and extracts archives under `scratch/`, verifies each archive, scans eligible questions, evaluates both calibration records, and analyzes a candidate or the latest fallback slice; finished per-release results in `results/releases/<item>.json` and stage checkpoints in `checkpoints/` let a rerun continue from the last finished piece. `--finalize` aggregates supporting files and assembles `full_method_out.json` using the committed `results/writer_prose.json` and `figures/figures_manifest.json`. `--all` runs sweep then finalize. `src/smoke_harness.py` writes only synthetic outputs under `test_run/` and never writes the production `full_method_out.json`. `results/rederive_headline.py` reads the kept `checkpoints/` arrays and support files and writes `results/rederive_headline.json`.

In the recorded run the sweep elapsed about 4196.6 seconds. Analysis compute times were: stage 1 Posts scan 82.44 s, full PostHistory scan 35.82 s, stage 3 build and render 74.67 s, parser audit 15.72 s, pooled contrasts 206.53 s, strata 10.0 s, paired bootstrap 10.04 s and analysis 236.79 s; rederive took 231.89 s. The pipeline uses local parallelism and caches stage arrays keyed by analyzed release item and archive SHA-1; `checkpoints/` stays on the run's volume.

## Reproducibility and validation

Every number is computed from downloaded archives; no live API body probe is used as a gate input. The complete reproduction procedure is in `reproducibility.md`. The forest figure is rendered from `figures/weekend_raw_length_contrasts.spec.json` with the aii-fig-gen chart generator by running `/ai-inventor/.claude/skills/aii-fig-gen/charts/scripts/chart_gen.py --spec figures/weekend_raw_length_contrasts.spec.json --out figures/weekend_raw_length_contrasts`; the PDF and PNG are committed. The slide-card figure is rendered from `card/figure_spec.json` by running the same aii-fig-gen script with `--card --spec card/figure_spec.json --out card/figure`. `full_method_out.json` is validated against the `exp_gen_sol_out` schema; `mini_method_out.json` and `preview_method_out.json` are generated from it by aii-json. The synthetic `test_run/full_method_out_test.json` also passes the schema check. `results/checks.txt` holds 53 checks: the required five gate lines read `count_gate` FAIL (408157 vs exactly 408150), `calibration_gate` PASS (2/2), `parser_audit_gate` PASS (194/200 at least 190), `strata_count_gate` PASS (23686/23686/7825/7825 at least 300), `paired_interval_gate` PASS (half-width 0/0 at most 0.02). Sweep completeness PASS; sweep conjunction FAIL_NO_QUALIFYING_RELEASE; formal versus exploratory labeling APPLIED (sweep conjunction answer no, formal verdict `cannot_tell`, exploratory category `no_difference_if_gates_ignored`); analyzed archive provenance PASS; data invariants PASS; boundary counts recorded (190/162/0, 604800-second window); bootstrap configuration unchanged (draws 10000, seed 20261229, audit seed 20261229, close window 1209600 seconds).

## Restoring removed files

`.aii/manifest.yaml` has one `delete` entry: `test_run/checkpoints/` is a regenerable synthetic smoke-run cache holding `analysis/pooled_partial.json` and `analysis/paired_partial.json` (about 7 KB). After the environment setup described under How to run (`bash install.sh`), restore it with the command named in its `source` field:

```bash
./.venv/bin/python src/smoke_harness.py
```

That recreates `test_run/checkpoints/` and the synthetic `test_run/` outputs, without touching the production `full_method_out.json`. `checkpoints/` (the production stage arrays and audit texts) is kept on the run's volume, not in the published repository, because it is expensive to recompute and `results/rederive_headline.py` reads it. `scratch/` is transient and never kept; running `method.py --sweep` recreates downloads and extracted XML under `scratch/`, so no restoration command is needed for it.
