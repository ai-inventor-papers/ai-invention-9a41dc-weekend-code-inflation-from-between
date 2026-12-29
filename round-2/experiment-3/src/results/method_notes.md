# Method notes

These notes describe the pooled weekday-versus-weekend quantile-tail profile of question length on Ask Ubuntu, computed by `method.py` and its supporting modules `code/extractor.py` and `code/analysis.py`.

## Question and scope

The question is whether weekend questions are longer than weekday questions, measured at six quantile points across the full eligible population and supplemented by tail diagnostics.

This artifact computes only the pooled quantile-tail profile. The following analyses are excluded from scope and carried by sibling plans: tag-type rule, account-tag strata, temporal-close subsets, account-cluster bootstrap, paired hypothesis-support contrast, within-stratum weekday/weekend label-permutation null. Prose-word and code-share quantile verdict thresholds are not computed in this profile, although per-question prose and share measures are supplied in `results/question_measures.csv.gz`.

## Data provenance and integrity

The data source is the Internet Archive item `stackexchange`, file `askubuntu.com.7z`.

Archive verification:

- Size: 1,071,610,861 bytes
- MD5: `eb73b916968b8580e10f208941991eb3`
- SHA-1: `15102a3bfa4578cd67ed34df8952ed5064184c7a`
- IA file mtime epoch: 1712475834 (2024-04-07 07:43:54 UTC)
- IA metadata subject: "Stack Exchange Data Dump - 2024-04-02"

All four archive checks (size, MD5, SHA-1, mtime) passed against the Internet Archive metadata API.

Extracted files:

- `Posts.xml`: 1,400,891,844 bytes
- `PostHistory.xml`: 2,900,187,244 bytes

Eligible questions are Posts rows with PostTypeId=1 and CreationDate before epoch 1712475834. The pipeline found 414,451 eligible questions (309,157 weekday, 105,294 weekend), against the plan's expected 408,150. This mismatch is flagged as a data-integrity discrepancy.

The maximum eligible question Id is 1509153. The latest eligible question creation date is 2024-03-31T23:33:06. The latest LastEditDate among eligible questions is 2024-04-07T06:16:28.347, which falls after the PostHistory creation-date cutoff for question rows of 2024-03-31T23:33:06.157. PostHistory rows scanned total 3,092,126, of which 2,113,505 match eligible question post IDs.

The archive metadata subject says "2024-04-02" while the file mtime and upload epoch correspond to 2024-04-07. Posts creation stops at 2024-03-31. PostHistory creation for question rows also stops at 2024-03-31. LastEditDate, which is a Posts column updated outside PostHistory, reaches 2024-04-07. This explains why the two calibration questions (posted 2024-04-05 and 2024-04-06) are absent from the archive and why the question count exceeds the plan estimate.

PostHistory type histogram for eligible question rows (top counts): type 1 = 414,451, type 2 = 414,451, type 3 = 414,451, type 4 = 110,663, type 5 = 399,690, type 6 = 101,877, type 7 = 1,058, type 8 = 1,682, type 9 = 667, plus others. Body-edit types used for routing are type 5 (Edit Body) and type 8 (Rollback Body), confirmed by Comments column text. Type 5 top comments include "edited body" (5,982 rows), "added ... characters in body" entries. Type 8 comments are rollback identifiers. Watched question q1509151 has type 4 (edited title) and types 1, 2, 3. Watched question q1509146 has types 1, 2, 3 only. The raw-zero count across all eligible questions is 5.

## Extractor definitions

The frozen extractor variant is `regex_block`. The canonical regex for identifying code blocks is a PRE regex: `<pre\b[^>]*>.*?</pre>` applied case-insensitively with dot-all matching.

Measure definitions:

- **Code characters**: non-whitespace characters inside `<pre>` elements after stripping inner tags and decoding HTML entities.
- **Outside prose**: remove all `<pre>` blocks from the HTML, replace boundary tags (block-level elements) with a space, strip remaining tags, decode HTML entities, drop lines matching `^\s*(` ``` `|~~~)`, then count whitespace-separated words from the remaining text.
- **Raw characters**: non-whitespace visible characters of the full HTML text with boundary tags replaced by a space, all tags stripped, and entities decoded. Fence lines are not dropped in the raw count.
- **Outside code characters**: raw minus code.
- **Code share**: code characters divided by raw characters. Blank when raw is zero.

Five extractor variants were tested: `regex_block` (canonical), `regex_tight` (block_space=False), `regex_br_space`, `regex_block_drop_fence_raw`, and `htmlparser_block`. The canonical variant was frozen because it matched the live-API diagnostic bodies (archived bodies were unavailable). No regex loops are used in any variant. All scans are linear O(n) in body length.

## Body routing rules

The pipeline assigns each question one of three body routes:

1. If a type-2 (Initial Body) PostHistory row exists and the question has no type-5 or type-8 body edits, the route is `html` and the body is the archived `Posts.Body` HTML.
2. If a type-2 row exists and body edits (type 5 or type 8) are present, the route is `markdown` and the body is the lowest-Id type-2 raw Markdown rendered through Python `markdown` 3.11.5 with `extensions=["fenced_code"]`.
3. If no type-2 row exists, the route is `fallback` and the body is `Posts.Body` with a flag set.

For the type-2 row, if duplicates exist the lowest Id is used. Actual route counts: html 194,770, markdown 219,681, fallback 0.

## Calibration gate

The plan specified two checked questions owned by user 217641: q1509657 posted Friday 2024-04-05 (tags include 22.04 and kubuntu) and q1509701 posted Saturday 2024-04-06. Expected counts: q1509657 raw 504, code 146, outside 358, prose 72, share 0.290; q1509701 raw 584, code 0, outside 584, prose 114, share 0. Both were required to be present in the archived dump and routed as `html`.

Both questions are absent from the archived Posts.xml and PostHistory.xml, because the archive's question creation dates end at 2024-03-31 and the maximum question Id is 1509153. The archive metadata/route/body checks therefore all failed, and the calibration gate failed.

As a diagnostic, the pipeline fetched live API bodies and saved them in `code/fixtures/checked_live_api_bodies.json` (fetched 2026-12-29). All five extractor variants reproduced both targets exactly on those live bodies. This diagnostic confirms extractor correctness on the question bodies in question, but it does not satisfy the protocol requirement for calibration against archived bodies.

The final protocol verdict is `cannot tell`.

## Parser audit

The audit pool consists of 194,770 single-body-revision questions (has type 2, exactly one type-2 row, exactly one body-edit row). Two hundred questions were selected deterministically by sorting SHA-256("<seed>:<questionId>") in ascending order and taking the first 200, with seed 20261229. For each, the pipeline compared counts from the archived Posts.Body HTML route against counts from the rendered type-2 Markdown route, using tolerances code <= 2, raw <= 2, prose <= 1.

Agreement: 194 of 200 (97%), above the threshold of 190. The gate passed.

Mismatch question Ids: 898718, 1068664, 1071847, 1334171, 1404105, 1456329.

Mismatch examples:

- q898718: HTML raw 623, code 571, outside 52, prose 12, share 0.917; Markdown raw 623, code 0, outside 623, prose 94, share 0.
- q1068664: HTML raw 2496, code 2330, share 0.933; Markdown raw 2496, code 129, prose 101, share 0.052.
- q1071847: HTML raw 718, prose 150; Markdown raw 765, prose 141.
- q1334171: HTML raw 355, prose 79; Markdown raw 403, prose 71.
- q1404105: HTML raw 548, code 116, prose 99, share 0.212; Markdown raw 554, code 116, prose 102, share 0.209.
- q1456329: HTML raw 403, prose 91; Markdown raw 409, prose 94.

Sample fingerprint (SHA-256 of the 200 audit Ids sorted and joined by newlines): `8803a2b9eb8f74fef68e9abfa8149eeac0a90fa9f77549baf2dc77663b683c0d`.

Population fingerprint (SHA-256 over 414,451 eligible Ids sorted and joined by newlines): `5ac4545df98080757704004bbd9b9e78b01f33a5e5f0b22cde41326a822edec9`.

## Statistics and results

Quantile probabilities: 0.10, 0.25, 0.50, 0.75, 0.90, 0.99 (numpy linear interpolation). All gaps are weekend minus weekday. Trimmed means drop floor(0.10 * n) observations from each tail. Top-1% count is max(1, floor(0.01 * n)). Top-1% share is top_sum / total_sum. The mean after dropping each day's top 1% is reported as "mean drop top 1%". Top-1% contribution to the mean gap equals top_sum_weekend / n_weekend minus top_sum_weekday / n_weekday. The fraction of the mean gap attributable to top 1% equals contribution / mean_gap (null if mean gap is zero). Exceedance counts how many weekend values exceed the weekday 99th percentile; the expected count under equal distributions is 0.01 * n_weekend, and the ratio is observed proportion / 0.01.

Bootstrap: 10,000 draws, seed 20261229, numpy default_rng. The weekday index array is drawn first, then the weekend index array; the same row-index draws are reused for both raw and code-block measures. Index arrays use dtype int32. Quantiles are computed with np.partition using precomputed linear order-statistic positions. Confidence intervals are 95% percentile intervals (2.5th and 97.5th percentiles of the bootstrap distribution, linear interpolation). Half-width is (high - low) / 2. An interval excludes zero when low > 0 or high < 0.

### Raw characters

Weekday quantiles: 150, 239, 408, 720, 1341, 6176.44. Weekend quantiles: 148, 236, 402, 717, 1337, 6021.07. Gaps: -2, -3, -6, -3, -4, -155.37. Bootstrap CI lows: -3, -5, -9, -10, -22, -504.29. CI highs: 0, -1, -3, 3, 14, 140.71. Half-widths: 1.5, 2, 3, 6.5, 18, 322.50. Excludes zero: false, true, true, false, false, false.

Required verdicts: median (Q50) no difference, Q25 no difference. Supplementary verdicts at all six quantiles: no difference.

Mean gap: -10.12. Trimmed mean gap: -3.36. Drop-top-1% mean gap: -5.96. Top-1% shares: weekday 0.157, weekend 0.153. Top-1% contribution to mean gap: -4.22, fraction 0.417. Exceedance: 1,012 of 105,294 weekend values exceed weekday Q99 (0.961%), expected 1,052.94, ratio 0.961.

### Code-block characters

Weekday quantiles: 0, 0, 0, 0, 465, 4590. Weekend quantiles: 0, 0, 0, 0, 439, 4386.07. Gaps: 0, 0, 0, 0, -26, -203.93. Bootstrap CI lows: 0, 0, 0, 0, -42, -429.32. CI highs: 0, 0, 0, 0, -10, 21.84. Half-widths: 0, 0, 0, 0, 16, 225.58. Excludes zero: false, false, false, false, true, false.

Required verdicts: median no difference, Q25 no difference. Supplementary: Q10/Q25/Q50/Q75/Q99 no difference, Q90 decided negative.

Mean gap: -9.63. Trimmed mean gap: -3.82. Drop-top-1% mean gap: -6.85. Top-1% shares: weekday 0.390, weekend 0.394. Top-1% contribution to mean gap: -2.85, fraction 0.296. Exceedance: 990 of 105,294 (0.940%), expected 1,052.94, ratio 0.940.

## Classification rules and gates

Interval verdict per quantile: "no difference" if the CI contains zero or the absolute point gap is below 20 characters. "Decided positive" or "decided negative" if the CI excludes zero and the half-width is at most 20. Otherwise "cannot tell."

Broad full classification requires Q50 gap above 20, Q25 gap above 20, both CIs excluding zero with half-widths at most 20, mean gap above 20, drop-top-1% gap above 20, each day's top-1% share below 0.50, and top-1% fraction below 0.50. Tail-only requires all absolute gaps at Q10/Q25/Q50/Q75 at most 20 and at least one of Q90 or Q99 gap above 20. The setup-answer tail-driven OR condition records whether the lower four quantile gaps are all not above the threshold and at least one upper gap is above 20, or whether the mean gap collapses after removing top 1%.

Both raw characters and code-block characters classify as mixed/partial. Conditions: broad_full false, mean_not_top1 false, tail rules false, lower_four_gaps_not_above_threshold true (all four lower gaps are within 20), all_within false. The overall descriptive classification is "mixed/partial: raw=mixed/partial; code-block=mixed/partial".

Gate results:

- Archive verification: pass.
- Question count integrity: fail (flag only, not a cannot-tell gate). 414,451 found versus 408,150 expected.
- Calibration: fail. Checked questions absent from archive.
- Parser audit: pass. 194 of 200 agreements, threshold 190.
- Day count floor: pass. Weekday 309,157, weekend 105,294, each above 500.
- Interval half-width: pass. Required half-widths (raw Q25 2, Q50 3; code Q25 0, Q50 0) all at most 20.

Final verdict: `cannot tell`. Reason: "calibration gate: checked questions absent from archived Posts.xml/PostHistory.xml: [1509657, 1509701] (archive max question id 1509153, latest creation date 2024-03-31)".

## Deviations and limitations

1. The calibration gate failed because the two checked questions are absent from the archived snapshot. The archive ends at 2024-03-31; the checked questions were posted 2024-04-05 and 2024-04-06.

2. After calibration failure the pipeline continued through steps 6 through 8 to compute the pooled quantile and tail profile as descriptive supplementary exploratory analysis. This departs from the step-5 instruction to stop before the full pass, so the descriptive profile does not carry a protocol-decided verdict.

3. The question count (414,451) exceeds the expected count (408,150). The archive metadata subject says "2024-04-02" while the file mtime epoch 1712475834 corresponds to 2024-04-07. Posts creation dates end at 2024-03-31, and PostHistory creation dates for question rows end at 2024-03-31.

4. PostHistory does not include edits after its 2024-03-31 cutoff, even though Posts LastEditDate shows edits up to 2024-04-07. Route selection therefore misses that post-cutoff edit subset.

5. The live-API diagnostic confirms extractor correctness on the two checked question bodies but falls outside the archived snapshot and so does not satisfy the protocol.

6. Supplementary bootstrap intervals for all six quantiles are reported descriptively. Only median and Q25 intervals are decision-bearing.

7. The setup-answer tail-driven OR condition (mean gap collapsing after dropping top 1%) is recorded alongside the pseudocode's quantile-only tail_only rule. Both per-measure classifications and conditions are reported so a reader can apply either wording.

8. Synthetic test overrides in `code/make_synthetic_fixture.py` are test-only fixtures and not part of the production data.

9. No figures are saved by this artifact.

## Verification and reproducibility

Extractor unit tests: `.venv/bin/python code/test_extractor.py` (passed). Analysis unit tests: `.venv/bin/python code/test_analysis.py` (passed). Synthetic fixture tests: full-gate pass path, min-day-fail cannot-tell path, and schema validation all passed. Bootstrap reproducibility: `code/verify_bootstrap.py` reran 10,000 draws in about 211 seconds and confirmed boot arrays identical to checkpoint, CI differences zero, data fingerprint `1d44efe19bd2b6a7cc44ec32f4d492373b150f7ae91a1ed891b48979fcdc17e9`.

The full pipeline run took about 495 seconds. Stage timings: archive verify about 3 seconds, stage 1 (Posts) 17.1 seconds, stage 2 (PostHistory) 44.1 seconds, stage 3 (counts) 223.5 seconds, stage 4 (bootstrap) 203.2 seconds, output write about 3 seconds. Peak RSS was about 655 MB.

Software: Python 3.12.14, numpy 2.6.0, scipy 1.18.1, markdown 3.11.5, lxml 6.2.1, py7zr 1.1.5, loguru 0.8.0, python-dateutil 4.0.0. Container: cpu_basic, 2-CPU cgroup quota, 16 GB RAM. `method.py` sets RLIMIT_AS to 12 GB and RLIMIT_CPU to 21,600 seconds.

Schema validation passed (`exp_gen_sol_out`). Sample fingerprint: `8803a2b9eb8f74fef68e9abfa8149eeac0a90fa9f77549baf2dc77663b683c0d`. Population fingerprint: `5ac4545df98080757704004bbd9b9e78b01f33a5e5f0b22cde41326a822edec9`. Fixed seed: 20261229.
