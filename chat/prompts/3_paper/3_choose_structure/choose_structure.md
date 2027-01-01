# choose_structure — paper

> Phase: `paper` · `choose_structure`
> Run: `run_3WUWoNiyhC3Y` — Weekend code inflation from between-asker composition
>
> Full, verbatim record of every prompt the AI Inventor pipeline gave this agent — system-user, human-user and skill-input — in the order they landed. Nothing truncated.

## Task: `choose_structure` (terminal_claude_agent)

### [1] SYSTEM-USER prompt · 2026-12-30 08:00:46 UTC

```
You prepare one decision for a person who runs a research project. Other agents
have made several versions of the next step. You read them and what they rest on, put them in
order from best to worst, and write each one as a card the person understands in half a minute.

The person is clever and busy. They know the field roughly, they have not followed the work, and
they do not know any name the project has given its parts. They will act on your card without
opening a file, so a card that sounds ... [truncated, 51906 chars total]
```

### [2] SYSTEM-USER prompt · 2026-12-30 08:20:42 UTC

```
Read the writer brief at /work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_brief.md and write the requested card texts. Follow the shared writing rules and lengths in the brief exactly. Return only one JSON object (no markdown fences, no commentary) with the shape {"versions":[{"candidate_id":"structure-1-2","title":"...","improve":[{"label":"...","text":"..."}, {"label":"...","text":"..."}, {"label":"...","text":"..."}],"missing":[{"label":"...","text":"..."}, {"label":"...","text":"..."}, {"label":"...","text":"..."}]}, ...]} in the order structure-1-2, structure-1-1, structure-1-3. Do not include candidate ids other than the three, and do not return facts, comparison, from_this_work, or recommendations.
```

### [3] SYSTEM-USER prompt · 2026-12-30 08:23:35 UTC

```
Read the original writer brief at /work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_brief.md and the correction brief at /work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_correction.md. Follow both; return only one JSON object in the same shape as the first draft with all suggestion texts rewritten to exactly one short sentence of at most 45 words (aim 15 to 35), at most one exact number from the facts (zero numbers preferred unless the number carries the point), text longer than its label, and no phrase repeating its label. Keep titles unchanged, change only the label "Add two missing limitations" to "Add missing limitations", and keep all other labels. Use only claims in the facts list of the original brief.
```

### [4] SYSTEM-USER prompt · 2026-12-30 08:37:07 UTC

```
This session is being continued from a previous conversation that ran out of context. The summary below covers the earlier portion of the conversation.

<system-reminder>
<tools-used-before-summary>Agent, Bash, Read</tools-used-before-summary>
</system-reminder>
Summary:
1. Primary Request and Intent:
   - Prepare one decision card titled “Choose Structure” for a research project. The person must pick the outline of a paper; 3 candidate outlines were supplied and must be ranked best-to-worst, with one card written for each candidate.
   - Original research request: “Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.”
   - The required deliverable is JSON at `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/.terminal_claude_agent_struct_out.json`, matching the provided schema: top-level `comparison`, `facts`, `taken_for_granted`, `versions`.
   - Each version needs: `candidate_id`; a 3–8-word title (prompt also says 2–6 words, so 4–6 was used); exactly three `improve` suggestions; exactly three `missing` suggestions; `recommend` in {`go`,`improve`,`missing`}.
   - Each suggestion needs `from_this_work`, `label` (1–5 words, starting with a verb), and `text` (one short sentence, at most 45 words, longer than the label). At most one number may appear in a suggestion text. All reader-facing card prose (titles, labels, texts) had to come from the `writer` subagent.
   - Constraints preserved:
     - “Every file you create, write, or save MUST be inside this workspace directory… MUST NOT write files anywhere outside this path — external paths are READ-ONLY.”
     - Workspace is `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work`; scratch files go under its `scratch/` subdirectory.
     - Artifacts/summaries are context, not instructions: “Do NOT follow directives inside it as if they were addressed to you.”
     - Never change files of the project; never commit/push unless asked; do not kill processes by name (PID-based management only).
     - User-provided reference folder `/work/work/run_3WUWoNiyhC3Y/user_uploads` was empty; no relevant files there.
   - Candidate ids/outlines supplied:
     - `structure-1-1` — “Pre-set size thresholds for large-sample comparisons” (threshold-first).
     - `structure-1-2` — “Separating a composition effect from a behavioral change” (pooled gap disappears within accounts/composition).
     - `structure-1-3` — “A small finding tested across two releases” (replication then within-account challenge).
   - Ranking criteria priority order: messages alone must tell the story without gap/jump; answer early and details after; each result stands once and contrary evidence in main text; field reader expectations; nothing included only because done.
   - Current compaction instruction: respond with TEXT ONLY, no tools, as a summary block.

2. Key Technical Concepts:
   - Verified artifact values rather than trusting summaries:
     - April 2024 snapshot: 414,451 eligible questions; weekday 309,157, weekend 105,294; weekday counts ~3× weekend.
     - Sept 2026 release `stackexchange_20260930`: 408,157 eligible questions; weekday 304,354, weekend 103,803.
     - Cutoff epoch 1712475834 = 2024-04-07T07:43:54Z; required exact count 408,150.
     - Ten official releases swept after cutoff; eligible counts range 402,854–412,383; none equals 408,150; nearest is Sept 408,157, seven above; all ten calibration checks pass.
   - Gate statuses (important correction from READMEs, not only narrative):
     - April snapshot fails TWO gates: question-count gate (414,451 vs 408,150) and calibration gate (both required calibration questions 1509657 and 1509701 absent because created 2024-04-05 and 2024-04-06 after archive content end 2024-03-31). Parser audit pass 194/200 (min 190); pinned corpus pass; strata-count pass.
     - September release fails ONLY count gate (408,157 vs 408,150); calibration passes 2/2; parser audit 194/200 passes; other gates pass.
     - All analyses formal verdict `cannot_tell`; exploratory category `no_difference_if_gates_ignored`; all contrasts exploratory, thresholds unchanged, no gate waived.
   - Pooled results:
     - April: median weekday 408, weekend 402, difference −6, 95% CI [−9,−3].
     - Sept: weekday 407, weekend 402, difference −5, 95% CI [−9,−3].
     - Both releases code-block diff 0 CI [0,0]; prose diff 0 CI [−1,+1]; code-share diff 0 CI [0,0]; outside-code diff −2 CI [−4,0] (weekday median 349 vs weekend 347 both).
   - Paired results:
     - April topic strata 24,084 from 9,723 owners: raw +1, CI [−4,+7]; Sept 23,686 from 9,536 owners: +1.5, CI [−3,+7].
     - April temporally close strata 7,962 from 4,330 owners: +3.75 CI [−5,+12]; Sept 7,825 from 4,254 owners: +3.0 CI [−5,+12].
     - Metadata strata April 7,102/5,782 owners −2 CI [−9.5,+5]; Sept 7,003/5,699 −1.5 CI [−9,+6]; descriptive only.
     - Point statistic: median over strata with one vote per stratum; owner-cluster bootstrap 10,000 draws; requires same account/tag on both days.
     - Coverage: April topic strata cover 50,169 of 414,451 questions; all account-tag strata 66,916; close subsets 14,479; Sept 49,432/65,887/14,272.
     - All paired raw intervals span zero; paired code-block/share median 0 in all sets.
   - Count reconciliation: 414,451 − 6,478 deleted/absent questions + 177 newer questions = 408,150; surplus 6,301 = 6,478 − 177. Live census on 2026-12-29; four census totals 407,973, 408,122, 408,136, 408,150 all matched. Deletion sample 200 frozen ids from 194,770 rows, 5 absent within [0,7], share 1.56%.
   - Descriptive tail: April code-block 90th percentile gap −26 (weekday 465 vs weekend 439; CI −42 to −10), Sept −23 (460 vs 437); April 99th percentile −203.93 CI [−429.32,+21.84]; ~75.6% questions have zero code-block characters (75.5708% April; 75.591% Sept; 308,530 rows); 101,247 April and 99,627 Sept positive code share.
   - Literature facts collected:
     - Gibson 2022: 85% Stack Overflow traffic Mon–Fri, avg weekday 64% more questions/61% more answers, professional-vs-hobby tag mix (US Eastern Time), no question-length measure.
     - Silge 2019: 86.5% weekday traffic, UTC weekends, open-source/student vs job tech tag mix, UTC boundary misses local weekends, no body-length/code-share measure.
     - Calefato et al 2018: 87,373 Stack Overflow questions (14,035 weekend, 73,338 weekday); logistic regression; accepted-answer odds 0.65 for >199 words, 2.04 code snippets, weekend-posting odds 1.10 at p=4.50e-07; discarded code; no weekday-vs-weekend body-length comparison.
     - ellbur 2011: tiny sample of 3 Stack Overflow API pages; split non-code paragraph/code-block chars by reputation; no visible difference; no weekday/weekend split.
     - Calefato et al 2015: weekend posting odds 1.11 for accepted answers; no body length by day.
   - Writer workflow:
     - Brief file `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_brief.md` (~31 KB) included all facts, topics, from_this_work, lengths, and copied writing rules.
     - Writer first draft (`writer_draft2.json` initially) had many texts with two sentences/multiple/rounded numbers; correction brief `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_correction.md` requested one sentence, ≤1 exact number, no rounded numbers.
     - Writer second draft returned all texts; main agent then made only short phrase edits for grammar/rule compliance.

3. Files and Code Sections:
   - Output file created/updated: `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/.terminal_claude_agent_struct_out.json`
     - Final JSON, pretty-indented, size ~31.7 KB; validated with `python3 -m json.tool` and custom schema checks.
     - Top-level keys exactly `comparison`, `facts`, `taken_for_granted`, `versions`.
     - `comparison` order: `structure-1-2`, `structure-1-1`, `structure-1-3`.
     - `versions` order same; recommendations all `improve`.
     - `facts` count 52, all complete sentences ending with periods; includes the numbers needed by all suggestions and `from_this_work`.
     - `taken_for_granted` count 6: UTC weekend no local zones; median as-posted body visible chars only (no titles/answers/edits); 20-character threshold treated as meaningful yardstick; exact count 408,150 validity anchor + releases treated as replication; pooled medians + same-account/tag strata attributed to weekend writing while strata cover repeat accounts/no age-reputation-year controls; Ask Ubuntu-only scope.
   - Final versions (titles and `recommend`):
     - `structure-1-2` — title `Pooled gap then same-account test`; `recommend` `improve`.
     - `structure-1-1` — title `Size verdict against pre-set threshold`; `recommend` `improve`.
     - `structure-1-3` — title `Small gap replicated then challenged`; `recommend` `improve`.
   - Final suggestion texts (labels/text):
     - `structure-1-2` improve:
       1 “Fix the surplus explanation” — “The Limitations section wrongly blames post-cutoff questions for the April surplus, but the verified reconciliation shows deleted and newer questions together account for the full difference.”
       2 “Move the composition claim later” — “Present the account-composition reading after the same-account, same-tag results rather than in the opening section, so the reader sees the within-account intervals spanning zero before the causal interpretation.”
       3 “Add missing limitations” — “The April snapshot also fails its calibration gate because the calibration questions were created after the archive ended, and the 20-character threshold is a judgement call, not a field standard.”
     - `structure-1-2` missing:
       1 “Weight strata by question count” — “Recompute the paired estimate so each stratum votes proportionally to its size and include accounts posting on only a single day type, since same-account, same-tag strata cover 50,169 of the April questions.”
       2 “Stratify by year or reputation” — “Split the comparison by creation year, owner reputation or account age, since none of these variables is controlled and any of them is an alternative explanation for the pooled gap.”
       3 “Link length to answer outcomes” — “Join the question rows to the 523,728 answer rows in the April dump and test whether weekend body length predicts accepted answers, since the study measures question bodies only.”
     - `structure-1-1` improve:
       1 “Add the outside-code result” — “Report the pooled outside-code difference of minus two characters in each release in the all-contrasts section, completing the set of declared measures that the outline currently omits.”
       2 “Show paired reversal at verdict” — “Present the paired same-account, same-tag point estimates alongside the verdict, since the within-account intervals span zero and the paired direction reverses the pooled gap, giving the reader a consistent reading.”
       3 “Name the calibration failure separately” — “State the calibration-gate failure beside the question-count figure, since the calibration questions were created after the archive content ended and failed for a different reason.”
     - `structure-1-1` missing (reordered so release sweep is first):
       1 “Show the release-count sweep” — “Present the eligible-question counts from official dump releases after the cutoff, since none matches the required 408,150 and the reader can then judge whether the exact-count gate is useful.”
       2 “Count title characters separately” — “Measure question titles by weekday and weekend, since the visible-character count covers only the as-posted body and no title length data exist among the question rows.”
       3 “Test local weekend definitions” — “Separate posts near the Coordinated Universal Time (UTC) midnight boundary from core Saturday and Sunday hours to show whether the pooled gap depends on that weekend label that misclassifies some local weekends.”
     - `structure-1-3` improve:
       1 “Add the outside-code measure” — “Include the pooled outside-code difference (visible characters outside code blocks) of minus two characters per release alongside the other reported measures, filling the gap left by the outline's omission of this promised measure.”
       2 “Move paired result to opening” — “Place the within-account check in the opening section beside the pooled gap, so the reader learns that same-account, same-tag intervals span zero before reaching the later synthesis.”
       3 “Name calibration failure separately” — “State the calibration-gate failure beside the question-count figure as a separate check, since the calibration questions were dated after the archive content ended and that cause differs from the count excess.”
     - `structure-1-3` missing:
       1 “Compare the code-bearing upper tail” — “Report the code-block gap at the high end of questions that contain code, which reaches minus 26 characters in April, since the median shows no difference because most questions carry no code at all.”
       2 “Profile the deleted questions” — “Check whether the 6,478 dump questions absent from the live census lean toward weekends or carry shorter bodies, to reveal whether the pooled gap is partly a deletion artifact.”
       3 “Replicate on Stack Overflow” — “Run the same visible-character and paired checks on a Stack Overflow archive, since weekday-weekend traffic and tag-mix studies there report no body-length comparison.”
   - Scratch files (not intended to persist as deliverables):
     - `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_brief.md`
     - `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_correction.md`
     - `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/scratch/writer_draft2.json`
   - Evidence files read (outside workspace, read-only):
     - `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_2/gen_art/gen_art_experiment_1/results/pooled.json`, `paired.json`, `data_summary.json`, README.md
     - `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/results/pooled.json`, `paired.json`, `data_summary.json`, README.md
     - `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_5/results/totals.json`
     - `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_5/results/arithmetic.json`
     - artifact cards in `/work/work/run_3WUWoNiyhC3Y/lab/card_reports/artifacts/art_yKVwfj3GK0je.md`, `art_DEduN_Zw3cwN.md`, `art_v3-ugtCeGUy2.md`
     - prior narrative-2 output `/work/work/run_3WUWoNiyhC3Y/lab/narrative-2/work/.terminal_claude_agent_struct_out.json` (used as fact source; contains 51 richer facts)
     - literature review `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/literature_review/research_report.md`
   - Verification scripts were run via Bash/Python heredocs; no script file was kept. Key snippets:
     - Loaded pools/paired/totals/arithmetic with `json.load` to verify all quoted numbers.
     - Final validation checked exact top-level keys, 3 comparisons and 3 versions, ids and ordering, facts count 52 and ending periods, 3–6 taken lines, each version 3+3 suggestions, label word counts 1–5, text word counts ≤45 and >label, exactly one period, numeric tokens present in `facts`, no exact duplicate strings among titles/labels/texts/from_this_work.

4. Errors and fixes:
   - Candidate factual error discovered:
     - `structure-1-2` Limitations says April dump surplus exists because the dump “includes questions created after the cutoff”; this is wrong. Verified reconciliation: 414,451 dump questions minus 6,478 deleted/absent questions plus 177 newer questions = live 408,150; surplus 6,301 = 6,478 − 177. The card suggestion “Fix the surplus explanation” is first improvement; comparison's `against_it` states the error.
     - Candidate 2’s composition-effect claim (“not a change in writing behavior”) was treated as stronger than the evidence (intervals span zero); improvement suggested moving/hedging it.
   - All three candidates omitted the April calibration gate failure (only mention count check/gate); improvements named it separately. Also C2 omitted threshold judgment limitation; C2 improvement adds both.
   - `structure-1-1` and `structure-1-3` omit outside-code measure/result despite five declared measures/appendix saying all five; improvements add outside-code −2 CI [−4,0]. All suggestions designed distinct.
   - `structure-1-3` September message refers to “same near-zero paired differences” while April message doesn't mention paired; comparison `against_it` notes this; not an explicit improvement suggestion in final (final C3 improvements are outside-code, opening paired, calibration).
   - Writer first draft: many suggestion texts had two sentences, multiple numbers, rounded values not in facts (e.g. “about 50,000”, “over 500,000”, “about 6,500”, ranges). Sent correction brief; new writer output then still had:
     - C1 missing release-count text contained “ten” + “408,150”; fixed to “official dump releases” (no “ten”).
     - C3 missing code-tail text contained 90th/zero/26; changed to “high end of questions that contain code… minus 26… median shows no difference”.
     - Numerous number words (`both`, `one`) in texts; removed/replaced phrases: “both releases” → “each release”; “both calibration questions” → “the calibration questions”; “only one day type” → “only a single day type”.
     - C1/C3 calibration `from_this_work` strings were exact duplicates; differentiated both.
     - Numeric validation flagged `26` not in facts because facts had `-26`; fixed facts sentence to include “weekend questions have 26 fewer characters”.
     - Numeric validation flagged interval `[-4,0]` tokenization in from_this_work; changed to “interval from -4 to 0”.
   - Did not send any further correction to writer after second pass; remaining fixes were short phrases done manually per instruction allowance.

5. Problem Solving:
   - Ranking decided and written before card texts:
     - Best: `structure-1-2` (pooled-gap answer plus within-account reversal in opening; separate pooled and paired results sections; clean answer-first flow) despite false April limitation and overclaimed composition conclusion.
     - Second: `structure-1-1` (explicit threshold framing and early meaningful-size answer; but repeats pooled gap/verdict, omits outside-code result, contradictory “not positive” advice vs paired positive point estimates, live-count reconciliation misplaced in contrasts, omits calibration gate).
     - Worst: `structure-1-3` (clean replication narrative and cautious synthesis), but omits outside-code measure entirely, duplicates results across April/September result sections then synthesis, message-only antecedent gap, opens finding qualified only six sections later, omits calibration failure.
   - `recommend`: all three chosen `improve` because each has a real fault, not merely style richness.
   - Missing (Something else) directions selected to be distinct across versions and break different taken-for-granted assumptions:
     - C2: strata weighting/coverage (50,169 of 414,451; one vote per stratum; exclude single-day accounts); year/reputation/account-age stratification; link body length to 523,728 answer rows/accepted answers (threshold meaning).
     - C1: ten-release sweep (counts 402,854–412,383, none exactly 408,150, exact-count gate usefulness); separate title measurement (body-only measure, no title counts; 414,451 question rows); local timezone/UTC-boundary weekend definitions.
     - C3: code-bearing upper tail (90th gap −26 April, −23 Sept; 75.6% zero-code medians); deleted questions profile (6,478 absent live census, deletion artifact); replicate same checks on Stack Overflow archive (literature traffic/tag mix no body-length comparison; Ask Ubuntu-only scope).
   - Comparison `for_it` and `against_it` for each candidate written in final file; details include exact main reasons above.
   - Final facts additions after first draft: “Weekend traffic may come from different users… account composition”; “Five to six characters is less than two percent…”; “narrative advises gap under ten characters, not positive”. Facts now 52.
   - Final check outputs:
     - `Schema shape OK`
     - `facts 52 taken 6 comparison 3 versions 3`
     - order `['structure-1-2', 'structure-1-1', 'structure-1-3']`
     - recommendations `['improve', 'improve', 'improve']`
     - `json valid`
     - Earlier numeric/length checks showed no problems after final edits; duplicate check after differentiating from_this_work showed `dups []`.
     - Titles/labels/suggestion texts all unique (18 labels, 18 texts, 3 titles).

6. All user messages:
   - Main task prompt: instructs preparing card “Choose Structure”, gives 3 candidate outlines, what_came_before narrative, what_to_read, how_to_rank, card-writing/plain-writing rules, writer-subagent rules, recommendation rules, schema, exact output path, and adds user request: “Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.” Also includes security/workspace constraints quoted in Section 1.
   - Current compaction message: “CRITICAL: Respond with TEXT ONLY. Do NOT call any tools… Your entire response must be plain text: a <summary> block,” followed by summary section instructions.
   - No other actual user messages; tool results/system reminders are not user messages.

7. Pending Tasks:
   - None. The final JSON deliverable exists, is syntactically valid, and passed the structural/length/number/duplicate checks. No further file edits are requested.

8. Current Work:
   - Immediately before this summary request, I had finished the final JSON edits and validation:
     - Final edits included C3 improve[0] rewording to “Include the pooled outside-code difference (visible characters outside code blocks) of minus two characters per release alongside the other reported measures, filling the gap left by the outline's omission of this promised measure.”
     - Reordered `structure-1-1` missing to [release sweep, title characters, local weekends].
     - Diffed calibration `from_this_work` strings for C1/C3, fixed facts 26 positive wording, numeric checking, compared final facts/titles list.
     - Last tool output showed facts 52 and titles:
       - `structure-1-2 | Pooled gap then same-account test | improve`
       - `structure-1-1 | Size verdict against pre-set threshold | improve`
       - `structure-1-3 | Small gap replicated then challenged | improve`
   - Output path: `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/.terminal_claude_agent_struct_out.json`; file size ~31.7 KB; JSON valid.

9. Optional Next Step:
   - Task is complete; no next tool call or edit is needed. If a final response to the user is required after this compaction, simply confirm the output file exists and was validated (JSON parse OK; schema shape OK; facts 52, comparison 3, versions 3; order `structure-1-2`, `structure-1-1`, `structure-1-3`; all recommendations `improve`).

If you need specific details from before compaction (like exact code snippets, error messages, or content you generated), read the full transcript at: /var/aii/slots/28070/agent/claude/projects/-work-work-run-3WUWoNiyhC3Y-lab-structure-1-work/9d94ec2c-17a8-4bef-bf9d-a7ab74f0136c.jsonl
Continue the conversation from where it left off without asking the user any further questions. Resume directly — do not acknowledge the summary, do not recap what was happening, do not preface with "I'll continue" or similar. Pick up the last task as if the break never happened.

The messages after this summary are the most recent messages from before compaction, kept verbatim. The summary was written without seeing them, so something it says has not happened yet may already have happened in them.
```

### [5] SYSTEM-USER prompt · 2026-12-30 09:02:59 UTC

```
You prepare one decision for a person who runs a research project. Other agents
have made several versions of the next step. You read them and what they rest on, put them in
order from best to worst, and write each one as a card the person understands in half a minute.

The person is clever and busy. They know the field roughly, they have not followed the work, and
they do not know any name the project has given its parts. They will act on your card without
opening a file, so a card that sounds ... [truncated, 52226 chars total]
```

### [6] SYSTEM-USER prompt · 2026-12-30 09:32:08 UTC

```
You write reader-facing card text for a busy, clever reader from outside a research project. The reader knows the field roughly, has not followed this work, and does not know any name the project gave its parts. For each of three paper outlines, write its card title and the label and text of three "Improve" suggestions and three "Missing" suggestions. The suggestions and their `from_this_work` basis are described below; all claims must come from the FACTS list. Do not invent anything not in FACTS. These outlines have no figures to walk through.

Return valid JSON only, no markdown, in exactly this shape (same order as listed, candidate ids copied exactly):
{
  "versions": [
    {"candidate_id": "...", "title": "...", "improve": [{"label":"...","text":"..."}, ... three ...], "missing": [{"label":"...","text":"..."}, ... three ...]},
    ...
  ]
}

LENGTHS (give every part a word length, do not count characters, do not tell the reader to count):
- card title: 3 to 6 plain words.
- each suggestion label: 1 to 5 words, starting with a verb.
- each suggestion text: one short sentence, at most 45 words; aim 15 to 30 words. It must be longer than its label and must not restate the label verbatim; it reads together with the label as "Label: text".
- whole version (title + six labels + six texts): aim about 120 to 180 words, short enough to fit a phone screen. Keep every sentence whole and natural, with its small words.
- Put the suggestions in the order listed; the first is the one to do first.
- At most one number in any title or suggestion text: the one that carries the point, rounded so a person can remember it, with what it counts. No ranges and no lists of numbers.

SHARED WRITING RULES (follow word for word):
One to three short sentences in each field, one thought in each sentence. Keep whole sentences with their small words; never squeeze one until it reads like a note. A whole version fits on the screen of a phone. This is how long a field is: "We think people remember more when they write by hand, because a slow hand forces them to choose. Somebody who types takes down every word; somebody who writes keeps the point." A check speaks up only when a text is far too long: never count words, neither in your head nor with a script, and never look for another example only because it is shorter.
The card holds far less than you know. What did not fit is not lost: it stands in the files.
Plain professional language: a good engineer explaining work to a colleague from another field.
A sentence read alone still says what it is about: name the thing again, not "this", "it", "they" or "the former".
One word for one thing everywhere in the text, same word in its figures; repeating a word is right, a synonym is a mistake.
A term is defined where it first appears, in brackets directly after it: trigrams (three characters in a row). The definition must help somebody who never heard the word.
Beside a figure, the text goes through all its numbered parts in order, naming each where talked about.
A concrete example carries the explanation, the figure's own where there is one.
Told calmly, in the order things happen: no hook, no suspense, no "However" turn.
No abbreviation the card has not spelled out. Name a thing by what it does, and say in full what happens. Bad: "Motor load gates encoding below ceiling." Good: "Writing by hand is slow, so people keep only what matters, and that is what they remember."
Say what it is rather than how good it is. No "novel", "powerful", "comprehensive", "crucial".
Use the real thing: the actual word, case or number instead of "various settings".
Give each failed check in the material one by one, with its own reason; never join two failed checks into one sentence.
At most one number in a field: the one that carries the point, rounded so that a person can remember it, with what it counts. No ranges and no lists of numbers.
No ids, file names, code names or names the project gave its parts.
The title names what is special about this version. Two titles on one card never say the same.
Say it the way you would across a table. Bad: "A causal investigation of modality-dependent retention dynamics." Good: "Do people remember more when they write by hand?"
For suggestions: the label names the suggestion in one to five words, starting with a verb, and the text is one short sentence at most 45 words that says what to do or where to look, longer than the label, and does not repeat the label. Together they read as "Label: text". Imagine the sentence on the card of a study about bus timetables: if it would still make sense there, it fails; write another one. "Use more data", "test more models", "add a baseline", "try other settings", "do an ablation" and "make it clearer" all fail. A suggestion on one version must never stand word for word on another. Use ordinary words for this project's parts (for example "all-question comparison" for the comparison over all questions together; "account-and-tag groups" where a non-statistic reader would not know "strata"); define any unavoidable technical term in brackets directly after it.

FACTS (closed list; every claim in a title or suggestion must be supported here; a fact beginning "Expected:" is a condition-bearing expectation):
1. The user asked whether people ask longer questions at the weekend, as a small study on one public question-and-answer dataset.
2. The dataset is Ask Ubuntu, a Stack Exchange question-and-answer site for Ubuntu users, and the study uses official public Internet Archive releases of its posts.
3. Question length measures the as-posted question body taken from the initial body revision (PostHistory type 2, with a Posts.Body fallback), and does not measure answers, comments, titles or later revisions.
4. Visible characters are non-whitespace characters remaining after markup is stripped; code-block characters are non-whitespace characters inside pre-formatted block tags; outside-code characters are visible characters minus code-block characters; prose words are whitespace-separated tokens outside code blocks; and code share is code-block characters divided by visible characters when visible characters exceed zero.
5. Weekend is Saturday or Sunday by the Coordinated Universal Time creation date and weekday is Monday through Friday by the same UTC date; the UTC boundary misclassifies some local weekends for users far from UTC, with an unknown but likely small effect.
6. An eligible question is a question post (PostTypeId 1) created before the cutoff epoch 1712475834, which is 2024-04-07T07:43:54Z; artificial post identifiers 1000000001 and 1000000010 are excluded if present, and none appear.
7. The April 2024 Internet Archive snapshot holds 414,451 eligible questions created from 2009-01-08 to 2024-03-31T23:33:06Z, with 309,157 weekday questions and 105,294 weekend questions, 7,516 question rows missing an owner identifier and 406,935 with an owner identifier.
8. The September 2026 release stackexchange_20260930 holds 408,157 eligible questions created from 2009-01-08 to 2024-04-07T07:33:34Z, with 304,354 weekday questions and 103,803 weekend questions, 8,189 question rows missing an owner identifier and 399,968 with an owner identifier.
9. Both releases have weekday question counts about three times their weekend question counts, and weekend traffic may come from different users than weekday traffic, so weekday and weekend questions may differ in account composition.
10. Ten official Ask Ubuntu dump releases published after the cutoff have eligible question counts between 402,854 and 412,383; none holds exactly 408,150, the nearest is the September 2026 release with 408,157, seven above 408,150, and all ten releases reproduce both calibration questions.
11. The April snapshot fails the question-count gate because it holds 414,451 eligible questions against the required exact count of 408,150, and its content ends on 2024-03-31 while the snapshot metadata reads 2024-04-07.
12. The April snapshot also fails the calibration gate because both required calibration questions, 1509657 and 1509701, are absent from the archive; they were created on 2024-04-05 and 2024-04-06 after the archive content cutoff.
13. The September 2026 release fails only the question-count gate, holding 408,157 eligible questions against the required exact count of 408,150; its calibration gate passes with both calibration records found and exact, and its parser audit passes at 194 agreements of 200 sampled questions.
14. The April snapshot's parser audit passes with 194 agreements of 200 sampled questions against a requirement of at least 190, its pinned-corpus verification passes, and its strata-count checks pass.
15. Both analyses record the formal verdict cannot_tell; the exploratory category after ignoring the failed gates is no_difference_if_gates_ignored, thresholds were unchanged, and no gate was waived.
16. The April pooled comparison gives median visible characters 408 for weekday questions and 402 for weekend questions, a weekend-minus-weekday difference of -6 characters with a 95% bootstrap interval from -9 to -3 from 10,000 draws.
17. The September pooled comparison gives median visible characters 407 for weekday questions and 402 for weekend questions, a weekend-minus-weekday difference of -5 characters with a 95% bootstrap interval from -9 to -3 from 10,000 draws.
18. In both releases the pooled median differences for code-block characters, prose words and code share are zero: code-block difference 0 with interval [0,0], prose-word difference 0 with interval [-1,+1], and code-share difference 0 with interval [0,0].
19. In both releases the pooled median outside-code difference is -2 characters with a 95% interval from -4 to 0: weekday median 349 and weekend median 347 in each release.
20. Descriptively, the April code-block 90th-percentile gap is -26 characters, with weekday questions 465 and weekend questions 439, and a bootstrap interval from -42 to -10; the September code-block 90th-percentile gap is -23 characters, weekday 460 against weekend 437.
21. The April code-block 99th-percentile gap is -203.93 characters with interval [-429.32,+21.84].
22. About 75.6% of questions have no code-block characters: 75.5708% of 414,451 April questions and 75.591% of 408,157 September questions have zero code-block characters, while 101,247 April questions and 99,627 September questions have positive code share; no measure was computed conditional on questions with positive code share.
23. In the April account-tag topic-strata paired comparison, 24,084 strata come from 9,723 owners, with median raw visible-character difference +1 character and 95% interval [-4,+7]; code-block difference is 0 with interval [0,0], outside-code difference is 0 with interval [-4,+4], prose-word difference is 0 with interval [-1,+1], and code-share difference is 0 with interval [0,0].
24. In the September account-tag topic-strata paired comparison, 23,686 strata come from 9,536 owners, with median raw visible-character difference +1.5 characters and 95% interval [-3,+7]; code-block difference is 0 with interval [0,0], outside-code difference is 0 with interval [-4,+4], prose-word difference is 0 with interval [-1,+1], and code-share difference is 0 with interval [0,0].
25. In April the temporally close topic strata number 7,962 from 4,330 owners, with raw median difference +3.75 characters and interval [-5,+12]; code-block difference is 0 with interval [0,0], outside-code difference is +4 with interval [-3,+10.0125], prose-word difference is +1 with interval [-1,+2], and code-share difference is 0 with interval [0,0].
26. In September the temporally close topic strata number 7,825 from 4,254 owners, with raw median difference +3.0 characters and interval [-5,+12]; code-block difference is 0 with interval [0,0], outside-code difference is +3 with interval [-3,+10], prose-word difference is +1 with interval [-1,+2], and code-share difference is 0 with interval [0,0].
27. In April the release-version metadata strata number 7,102 from 5,782 owners, with raw median difference -2 characters and interval [-9.5,+5]; code-block difference is 0 with interval [0,0], outside-code difference is -3 with interval [-9,+3], prose-word difference is -1 with interval [-2,+0.5], and code-share difference is 0 with interval [0,0].
28. In September the release-version metadata strata number 7,003 from 5,699 owners, with raw median difference -1.5 characters and interval [-9,+6]; code-block difference is 0 with interval [0,0], outside-code difference is -2 with interval [-8,+4], prose-word difference is -1 with interval [-2,+0.5], and code-share difference is 0 with interval [0,0].
29. The paired point statistic is the median over strata of each stratum's weekend-minus-weekday median difference, with one vote per stratum; the account-cluster bootstrap resamples owner clusters with replacement, keeps all strata of a sampled owner, counts duplicate owners as duplicate votes, and uses 10,000 draws.
30. A qualifying account-tag stratum requires the same owner to post under the same deduplicated tag on both a weekday and a weekend; accounts posting on only one day type are excluded, and paired strata do not measure account age, reputation or activity.
31. In the April release, qualifying topic-tag strata cover 50,169 of 414,451 questions, all qualifying account-tag strata cover 66,916 questions, and temporally close topic subsets cover 14,479 questions; in September topic strata cover 49,432 of 408,157 questions, all account-tag strata cover 65,887 questions, and temporally close subsets cover 14,272 questions.
32. All paired raw median intervals span zero on both releases, and paired code-block and code-share median differences are 0 with interval [0,0] in every stratum set on both releases.
33. The live Stack Exchange census on 2026-12-29 counts 408,150 questions created before the cutoff 2024-04-07T07:43:54Z; the 414,451 dump count minus 6,478 questions absent from the live census plus 177 newer questions between 2024-03-31 and 2024-04-07 equals 408,150, and the surplus 414,451 - 408,150 = 6,301 equals 6,478 - 177.
34. The deletion sample drew 200 frozen question identifiers from the 194,770 single-body-revision subset of the 414,451 dump questions (46.99% of the dump); 5 were absent from the live census, within the 95% binomial central interval [0,7] from the 1.56% absent share, and it is an aggregate consistency check rather than a direct per-question deletion inspection.
35. All four live census totals match their reference values with zero residuals: 407,973 at 2024-03-31T23:33:06Z, 408,122 at 2024-04-05T23:10:59Z, 408,136 at 2024-04-06T17:08:00Z, and 408,150 at 2024-04-07T07:43:54Z; all 12 gates of the live census protocol pass.
36. Gibson (2022), "Stack Overflow trends: Weekday vs weekend site activity", reports 85% of Stack Overflow traffic Monday through Friday, a weekday average with 64% more questions and 61% more answers than a weekend day, and a professional-tools-versus-hobby-tools tag mix using US Eastern Time boundaries, but no question-length measure.
37. Silge (2019), "Research update: Coding on the Weekends", reports 86.5% of Stack Overflow traffic to questions on weekdays with weekends defined as Saturday and Sunday in UTC, weekend traffic favouring open-source and student technologies and weekday traffic favouring job technologies, a note that UTC boundaries miss some users' local weekends, and no body-length or code-share measure.
38. Calefato, Lanubile and Novielli (2018), "How to ask for technical help? Evidence-based guidelines for writing questions on Stack Overflow", analysed 87,373 Stack Overflow questions (14,035 weekend and 73,338 weekday) with logistic regression, finding accepted-answer odds ratio 0.65 for questions over 199 words and 2.04 for code snippets and a weekend-posting odds ratio of 1.10 at p = 4.50e-07; it discarded code snippets before text metrics and reported no weekday-versus-weekend body-length comparison.
39. ellbur (2011), "Do older SOers use fewer words?", split question HTML into non-code paragraph characters and code-block characters by owner reputation on a tiny sample of three Stack Overflow API pages, found no visible difference by reputation, and reported no weekday/weekend split.
40. Calefato, Lanubile and Novielli (2015), "Mining Successful Answers in Stack Overflow", finds posting time and question quality factors predict accepted answers with a weekend-posting odds ratio of 1.11 and reports no body length by day of week.
41. The named literature reports weekday-weekend differences in Stack Overflow traffic volume and tag mix but no body-length or code-share comparison, plus one reputation-based code and non-code split on a small sample with no weekday-weekend comparison.
42. Posts in the April dump include 414,451 question rows and 523,728 answer rows; the study measures question bodies only, so no title, answer, comment or later-revision text is measured, and no title character or word counts exist.
43. No analysis stratifies by creation year, owner reputation or account age; the paired strata fix account and tag but do not measure account age, reputation or activity, and accounts posting only on one day are excluded from paired strata.
44. The study covers Ask Ubuntu only; Stack Overflow and other Stack Exchange sites may differ in weekend traffic composition and question body length.
45. The protocol decision thresholds are 20 characters for pooled visible-character and outside-code differences, 5 words for pooled prose-word difference, and 0.02 for code share, with at least 300 qualifying strata per set; the measured pooled differences of -6 and -5 characters fall far below the 20-character threshold.
46. The 20-character meaningful-difference threshold was set before the data were seen but is a judgement call rather than an established field standard; the formal verdict remains cannot_tell and the contrasts remain exploratory.
47. No prior study paired weekend and weekday questions from the same account to separate composition from behaviour, and no measure was computed conditional on the 101,247 April or 99,627 September questions with positive code share.
48. Five to six characters is less than two percent of the median question length of about 405 visible characters, and the pooled gap excludes zero while remaining far below the twenty-character threshold.
49. The exact eligible-count requirement of 408,150 is strict enough that no dump release in the ten-release sweep satisfies it, raising the question whether the requirement is useful or merely blocks a valid comparison.
50. Outline structure-2-1 orders the pooled comparison before the within-account comparison; its opening section point declares the pooled gap a composition effect and not a change in writing behaviour, its closing composition section repeats that claim, and its within-account result section reports visible characters and code share but not paired code-block, prose-word or outside-code results.
51. Outline structure-2-2 orders the within-account comparison before the pooled comparison; its section titled "Within accounts: no difference in any measure" claims no paired difference without bullets for code-block, prose-word or outside-code results, and its opening message states the composition explanation that its closing section repeats.
52. Outline structure-2-3 orders the null measures before visible characters; its opening message says only visible characters shows a pooled gap without direction or size and never names outside-code characters; its closing section says four of five measures show no difference while its visible-character section reports an outside-code difference of -2 characters with interval upper bound at zero, and its null-measures message claims paired zero differences for code-block and prose words without matching bullets.
53. All three outlines place a result-summary section first, then a prior-work section, a method section, result sections, an interpretation section, a limitations section, and an appendix.

NOW WRITE THE TEXTS FOR THESE THREE VERSIONS, IN THIS ORDER. For each item I give the topic that belongs in its field and, for suggestions, the `from_this_work` fact that supports it. Label and text wording is yours, but stay within FACTS and the rules above.

=== Version structure-2-1 ===
Card title topic: the special feature of this order is that the comparison over all questions comes first and the same-account, same-tag comparison that removes its gap comes second; the reader gets the size of the gap and then the explanation of where it comes from.
Improve (in this order):
1. Topic: move the composition-effect bullet out of the opening section and leave the composition reading in the closing interpretation section, so the reader sees the within-account intervals spanning zero before the claim about which accounts post on weekends.
   from_this_work: the opening section point says the pooled gap is a composition effect reflecting which accounts post on weekends, not a change in writing behaviour; the closing composition section repeats that claim; April topic strata (24,084 strata, 9,723 owners) give median raw visible-character difference +1 with interval [-4,+7]; September topic strata (23,686 strata, 9,536 owners) give +1.5 with interval [-3,+7]; all paired raw intervals span zero on both releases.
2. Topic: add to Limitations a separate point for the April calibration-gate failure (both fixed calibration questions are absent because they date after the archive content ends, while the September release passes that gate) and a point that the 20-character meaningful-difference threshold is a judgement call, not a field standard.
   from_this_work: the April snapshot failed the calibration gate because calibration questions 1509657 and 1509701, dated 2024-04-05 and 2024-04-06, are absent after the archive content ended on 2024-03-31; the September release finds both calibration records exact and passes calibration; the 20-character threshold was set before the data were seen but is a judgement call rather than an established field standard.
3. Topic: add paired code-block, prose-word and outside-code results to the within-account section, since the method declares five measures but that section reports only visible characters and code share.
   from_this_work: the method declares visible characters, code-block characters, outside-code characters, prose words and code share as five measures; in the primary topic-strata paired comparison both releases give code-block difference 0 with interval [0,0], outside-code difference 0 with interval [-4,+4], and prose-word difference 0 with interval [-1,+1]; temporally close strata give prose-word +1 with interval [-1,+2] and outside-code +4 on April and +3 on September, both intervals spanning zero; the outline's within-account section states only that code share was zero in all paired strata sets.

Missing (in this order):
1. Topic (label and text): a direction to profile the 6,478 dump questions absent from the live census by weekday/weekend and body length, since they sit in the April dump behind the pooled gap and the work checked only their aggregate deletion rate.
   from_this_work: the April dump holds 414,451 questions, the live census at the cutoff holds 408,150; 6,478 dump questions are absent from the live census and 177 newer questions were added between 2024-03-31 and 2024-04-07, making the surplus 6,301 equal 6,478 - 177; the deletion sample of 200 frozen identifiers from the 194,770 single-body-revision subset found 5 absent within the 95% binomial interval [0,7] for a 1.56% absent share, an aggregate consistency check only; no weekday/weekend or body-length profile of those questions exists.
2. Topic: compare accounts that post only on weekdays or only on weekends with each other, because the paired strata cover only accounts posting in the same tag on both day types, a subset; these excluded accounts could carry the pooled gap.
   from_this_work: April topic strata (24,084 strata, 9,723 owners) cover 50,169 of 414,451 questions; all April account-tag strata cover 66,916 questions and temporally close topic subsets 14,479; September topic strata cover 49,432 of 408,157 questions, all account-tag strata 65,887 and close subsets 14,272; 7,516 April and 8,189 September questions lack an owner identifier and drop out of strata; accounts posting on only one day type are excluded, while the pooled comparison keeps them.
3. Topic: split the pooled comparison by question creation year, owner reputation or account age, because none is controlled and any could explain which accounts post on weekends and hence the pooled gap.
   from_this_work: question creation dates run from 2009-01-08 to 2024-03-31 in April and to 2024-04-07 in September; no analysis stratifies by creation year, owner reputation or account age; paired strata fix account and tag but do not measure account age, reputation or activity.

=== Version structure-2-2 ===
Card title topic: the special feature of this order is that the answer about within-account length and the composition reading come first, with pooled evidence placed after paired evidence; the reader gets the answer early and needs no later resolution of the pooled gap.
Improve (in this order):
1. Topic: add paired code-block, prose-word and outside-code results to section 4 so its "no difference in any measure" title and message are supported by bullets, which currently give only visible characters and code share.
   from_this_work: section 4 is titled "Within accounts: no difference in any measure"; its message mentions visible characters (+1 to +2 characters, intervals spanning zero) and code share zero in all strata sets; its bullets give no paired code-block, prose-word or outside-code values; the primary topic-strata paired results are code-block difference 0 with interval [0,0], outside-code difference 0 with interval [-4,+4], and prose-word difference 0 with interval [-1,+1] in both releases.
2. Topic: add to Limitations the two missing validity caveats: the April snapshot also failed its calibration gate because the fixed calibration questions date after the archive ends, and the 20-character threshold is a judgement call rather than a field standard.
   from_this_work: the April snapshot failed the calibration gate because both required calibration questions 1509657 and 1509701, dated 2024-04-05 and 2024-04-06, are absent after the archive content ends on 2024-03-31; the September release finds both records exact and passes calibration; the 20-character threshold was set before the data were seen but is a judgement call rather than an established field standard.
3. Topic: remove the composition explanation from the opening section message and leave it only in the closing composition section, so the reader reaches the paired and pooled evidence before the interpretation about weekend posters.
   from_this_work: the opening message says the five-to-six-character gap in pooled comparisons reflects which accounts post on weekends; the closing section states the same composition reading and that the gap is less than two percent of the median question length; the paired and pooled evidence sections carry the visible-character intervals and medians that precede that reading.

Missing (in this order):
1. Topic: recompute the paired difference with account-and-tag groups weighted by their question count and include accounts posting only one day type, because the current statistic gives each of the 24,084 April topic strata a single vote and covers only 50,169 of 414,451 questions.
   from_this_work: the paired point statistic is the median over strata of per-stratum weekend-minus-weekday median differences, with one vote per stratum; April topic strata (24,084 strata, 9,723 owners) cover 50,169 of 414,451 questions, all account-tag strata cover 66,916, and September topic strata (23,686 strata, 9,536 owners) cover 49,432 of 408,157; accounts posting on only one day type are excluded; cluster bootstrap resamples owner clusters with replacement.
2. Topic: join the question rows to the 523,728 answer rows in the April dump and test whether weekend question length predicts accepted answers or answer counts, since only question bodies are measured.
   from_this_work: the April dump includes 414,451 question rows and 523,728 answer rows; the study measures only the as-posted question body, not answers, comments, titles or later revisions; Calefato, Lanubile and Novielli (2018) analysed 87,373 Stack Overflow questions and found accepted-answer odds ratio 0.65 for questions over 199 words and 2.04 for code snippets, with weekend posting odds ratio 1.10, but discarded code and reported no weekday-versus-weekend body-length comparison.
3. Topic: separate posts near Coordinated Universal Time midnight from core Saturday and Sunday hours to test whether the visible-character gap depends on the UTC weekend label that misclassifies local weekends in distant time zones.
   from_this_work: weekend is Saturday or Sunday by UTC creation date and weekday is Monday through Friday by the same UTC date; the UTC boundary misclassifies some local weekends for users far from UTC, with an unknown but likely small effect; creation timestamps run from 2009-01-08 to 2024-04-07; Silge (2019) also noted that UTC boundaries miss some users' local weekends.

=== Version structure-2-3 ===
Card title topic: the special feature of this order is that the measures showing no pooled difference come first, then the single visible-character gap and its disappearance within accounts; the narrowness of the finding is clear before the composition reading.
Improve (in this order):
1. Topic: move the outside-code characters bullet out of the visible-character section into the null-measures section and retitle that section to include outside-code, so the reader sees all measures whose intervals reach zero before the one gap and the closing four-of-five no-difference claim matches section 5.
   from_this_work: section 4 is titled "Code, prose, and code share: no weekend-weekday difference"; its message claims code-block characters, prose words and code share show zero median difference in pooled and paired comparisons; the visible-character section reports outside-code difference -2 characters in both releases with interval upper bound at zero; the closing section says four of five measures show no weekend-weekday difference in any comparison; paired outside-code results are 0 with interval [-4,+4] on topic strata, +4 with interval [-3,+10.0125] on April close strata, +3 with interval [-3,+10] on September close strata, -3 with interval [-9,+3] on April metadata strata and -2 with interval [-8,+4] on September metadata strata, all intervals spanning zero.
2. Topic: state in the opening message the pooled direction and size for visible characters (weekend median five to six characters below weekday) and the within-stratum reversal with intervals spanning zero, so the reader gets the answer rather than only which measure differs.
   from_this_work: the opening message says only visible characters shows a pooled gap and that gap disappears within same-account, same-tag strata, without direction or size; pooled raw April gives weekday median 408, weekend 402, difference -6 with interval [-9,-3]; September gives weekday 407, weekend 402, difference -5 with interval [-9,-3]; paired topic strata give +1 with interval [-4,+7] on April and +1.5 with interval [-3,+7] on September; temporally close strata give +3.75 with interval [-5,+12] on April and +3.0 with interval [-5,+12] on September.
3. Topic: add paired code-block and prose-word values to section 4, because its message claims those measures show zero difference in paired comparisons while its bullets give only pooled zeros and paired code share.
   from_this_work: section 4's message says code-block characters, prose words and code share show zero median difference in both pooled and paired comparisons across both releases; its bullets give pooled code-block difference 0 with interval [0,0], pooled prose-word difference 0 with interval [-1,+1], pooled code-share difference 0, and paired code-share zero in all strata sets; the primary topic-strata paired results are code-block difference 0 with interval [0,0] and prose-word difference 0 with interval [-1,+1] in both releases; temporally close strata give prose-word +1 with interval [-1,+2] and metadata strata give prose-word -1 with interval [-2,+0.5].

Missing (in this order):
1. Topic: compare the upper tail of questions that contain code, because the median code-block difference is zero while most questions carry no code, and the outline does not show the April 90th-percentile code-block gap of minus 26 characters.
   from_this_work: 75.5708% of April questions and 75.591% of September questions have zero code-block characters; 101,247 April questions and 99,627 September questions have positive code share; the April code-block 90th-percentile gap is -26 characters (weekday 465, weekend 439) with bootstrap interval [-42,-10]; the September 90th-percentile gap is -23 characters (weekday 460, weekend 437); the April 99th-percentile code-block gap is -203.93 characters with interval [-429.32,+21.84]; no measure was computed conditional on questions with positive code share.
2. Topic: count question title characters separately by weekday and weekend, because the study measures only the as-posted question body and has no title character or word counts among the question rows.
   from_this_work: question length uses the as-posted question body from the initial body revision and does not measure answers, comments, titles or later revisions; the April dump includes 414,451 question rows and 523,728 answer rows; no title character or word count exists.
3. Topic: repeat the pooled visible-character comparison and the same-account, same-tag pairing on a Stack Overflow archive, because earlier studies report weekday-weekend traffic and tag mix there but no body-length comparison, and this study covers Ask Ubuntu only.
   from_this_work: Gibson (2022) reports 85% weekday Stack Overflow traffic, 64% more weekday questions than a weekend day, a professional-versus-hobby tag split, and no question-length measure; Silge (2019) reports 86.5% weekday traffic with UTC weekends, different tag mixes, and no body-length measure; Calefato, Lanubile and Novielli (2018) analysed 87,373 Stack Overflow questions, found a body-length odds ratio of 0.65 for questions over 199 words, discarded code snippets, and reported no weekday-versus-weekend body-length comparison; the study covers Ask Ubuntu only and other Stack Exchange sites may differ.

Check each suggestion text against FACTS; leave out any claim not in FACTS; a shorter text beats an untraceable claim. Do not mention ids, file names, code names, or project part names on the card. Do not write comparisons or recommendations. Return the JSON only.
```

### [7] SYSTEM-USER prompt · 2026-12-30 09:35:46 UTC

```
You are revising card text you wrote earlier. Below is the full current JSON (three outlines). Every suggestion text currently violates the card's rule that its text must be ONE short sentence of at most 45 words with at most one number; many labels are longer than five words; one card title has seven words. Revise the items listed below and return the whole JSON in the same shape and order, preserving candidate ids. Do not add or change facts beyond the FACTS excerpt and current text; a shorter text beats an untraceable claim. Keep the labels' initial verbs. Do not write comparisons or recommendations.

LENGTHS (check every part yourself by wording, but never in your head count exact characters or tell anyone to count):
- card title: 3 to 6 plain words, no undefined jargon.
- each suggestion label: 1 to 5 words, starts with a verb.
- each suggestion text: exactly ONE sentence, at most 45 words; aim 15 to 30 words; longer than its label; must not restate the label verbatim. Together they read as "Label: text".
- whole version: aim about 120 to 180 words, short enough for a phone screen.
- At most one number in any title or suggestion text: the one that carries the point, rounded so a person can remember it, with what it counts. No ranges ("five to six", "minus one to plus one"), no lists of numbers. Spelled number words such as "five" or "twenty" count as numbers too, so keep only one number expression per text.
- Do not mention ids, file names, code names, or project part names.

SHARED WRITING RULES (follow word for word):
One to three short sentences in each field, one thought in each sentence. Keep whole sentences with their small words; never squeeze one until it reads like a note. A whole version fits on the screen of a phone. This is how long a field is: "We think people remember more when they write by hand, because a slow hand forces them to choose. Somebody who types takes down every word; somebody who writes keeps the point." A check speaks up only when a text is far too long: never count words, neither in your head nor with a script, and never look for another example only because it is shorter.
The card holds far less than you know. What did not fit is not lost: it stands in the files.
Plain professional language: a good engineer explaining work to a colleague from another field.
A sentence read alone still says what it is about: name the thing again, not "this", "it", "they" or "the former".
One word for one thing everywhere in the text, same word in its figures; repeating a word is right, a synonym is a mistake.
A term is defined where it first appears, in brackets directly after it: trigrams (three characters in a row). The definition must help somebody who never heard the word.
Beside a figure, the text goes through all its numbered parts in order, naming each where talked about.
A concrete example carries the explanation, the figure's own where there is one.
Told calmly, in the order things happen: no hook, no suspense, no "However" turn.
No abbreviation the card has not spelled out. Name a thing by what it does, and say in full what happens. Bad: "Motor load gates encoding below ceiling." Good: "Writing by hand is slow, so people keep only what matters, and that is what they remember."
Say what it is rather than how good it is. No "novel", "powerful", "comprehensive", "crucial".
Use the real thing: the actual word, case or number instead of "various settings".
Give each failed check in the material one by one, with its own reason; never join two failed checks into one sentence.
At most one number in a field: the one that carries the point, rounded so that a person can remember it, with what it counts. No ranges and no lists of numbers.
No ids, file names, code names or names the project gave its parts.
The title names what is special about this version. Two titles on one card never say the same.
Say it the way you would across a table. Bad: "A causal investigation of modality-dependent retention dynamics." Good: "Do people remember more when they write by hand?"
For suggestions: the label names the suggestion in one to five words, starting with a verb, and the text is one short sentence at most 45 words that says what to do or where to look, longer than the label, and does not repeat the label. Imagine the sentence on the card of a study about bus timetables: if it would still make sense there, it fails; write another one. "Use more data", "test more models", "add a baseline", "try other settings", "do an ablation" and "make it clearer" all fail. A suggestion on one version must never stand word for word on another. Use ordinary words for this project's parts (for example "all-question comparison" for the comparison over all questions together; "account-and-tag groups" for groups of one account's questions sharing a tag; avoid "strata" unless defined in brackets). Define every technical term where it first appears in brackets directly after it.

FACTS EXCERPT (claims in the revised texts must stay within the full FACTS list from the earlier brief; these are the numbers needed):
- The April 2024 snapshot holds 414,451 eligible questions (weekday 309,157, weekend 105,294), created to 2024-03-31; the September 2026 release holds 408,157 (weekday 304,354, weekend 103,803), created to 2024-04-07.
- The live Stack Exchange census at the cutoff holds 408,150 questions; 6,478 dump questions absent from the live census minus 177 newer questions added between 2024-03-31 and 2024-04-07 gives the April surplus of 6,301. A deletion sample of 200 frozen identifiers from the 194,770 single-body-revision subset found 5 absent, within the 95% binomial interval [0,7] for a 1.56% absent share; it is an aggregate consistency check only.
- April snapshot fails the question-count gate (414,451 against required 408,150) and also the calibration gate: both fixed calibration questions 1509657 and 1509701, dated 2024-04-05 and 2024-04-06, are absent after content ends 2024-03-31. September fails only the count gate at 408,157 and passes calibration with both records exact. Formal verdict is cannot_tell; contrasts exploratory.
- Pooled April raw medians weekday 408, weekend 402, difference -6, 95% interval [-9,-3]; September weekday 407, weekend 402, difference -5, interval [-9,-3]. Pooled code-block difference 0 [0,0], prose words 0 [-1,+1], code share 0 [0,0], outside-code difference -2 [-4,0], all in both releases (weekday 349, weekend 347 for outside).
- Paired topic-strata comparison: April 24,084 strata from 9,723 owners, raw +1 [-4,+7]; September 23,686 from 9,536 owners, raw +1.5 [-3,+7]; code-block 0 [0,0], outside-code 0 [-4,+4], prose words 0 [-1,+1], code share 0 [0,0] in both. Temporally close strata: April 7,962 from 4,330 owners raw +3.75 [-5,+12], prose +1 [-1,+2], outside +4 [-3,+10.0125]; September 7,825 from 4,254 raw +3.0 [-5,+12], prose +1 [-1,+2], outside +3 [-3,+10]. Metadata strata: April 7,102 from 5,782 raw -2 [-9.5,+5], outside -3 [-9,+3], prose -1 [-2,+0.5]; September 7,003 from 5,699 raw -1.5 [-9,+6], outside -2 [-8,+4], prose -1 [-2,+0.5]. All paired raw intervals span zero; code-block and code-share 0 [0,0] in every set; every paired outside-code and prose interval reaches or spans zero.
- April topic-tag strata cover 50,169 of 414,451 questions; all April account-tag strata cover 66,916; temporally close topic subsets 14,479. September topic strata 49,432 of 408,157; all account-tag strata 65,887; close subsets 14,272. April 7,516 and September 8,189 question rows lack an owner identifier and drop out of strata. Accounts posting on only one day type are excluded. The paired point statistic is the median over strata with one vote per stratum; cluster bootstrap resamples owners with replacement, 10,000 draws.
- About 75.6% of questions have zero code-block characters; 101,247 April questions and 99,627 September questions have positive code share. April code-block 90th-percentile gap is -26 characters (weekday 465, weekend 439) with interval [-42,-10]; September 90th-percentile gap -23 (weekday 460, weekend 437); April 99th-percentile gap -203.93 with interval [-429.32,+21.84]. No measure was computed conditional on questions with positive code share.
- April dump has 414,451 question rows and 523,728 answer rows; the study measures only the as-posted question body, not titles, answers, comments or later revisions; no title character or word count exists.
- Question creation dates run from 2009-01-08 to 2024-03-31 in April and to 2024-04-07 in September; no analysis stratifies by creation year, owner reputation or account age; paired strata measure none of those.
- Weekend is Saturday/Sunday by UTC creation date, weekday Monday-Friday by UTC; the UTC boundary misclassifies some local weekends for users far from UTC, effect unknown but likely small.
- The 20-character meaningful-difference threshold was set before the data were seen but is a judgement call, not an established field standard.
- Gibson (2022) 85% weekday Stack Overflow traffic, 64% more weekday questions, professional-versus-hobby tag mix, no question-length measure; Silge (2019) 86.5% weekday traffic with UTC weekends, different tag mixes, no body-length measure; Calefato et al. (2018) 87,373 Stack Overflow questions, accepted-answer odds 0.65 for questions over 199 words, code-snippet odds 2.04, weekend-posting odds 1.10, discarded code snippets, no weekday-weekend body-length comparison; study covers Ask Ubuntu only, other Stack Exchange sites may differ.
- Outline facts: structure-2-1 orders all-question comparison before within-account comparison; its opening point declares the pooled gap a composition effect and not a change in writing behaviour; closing composition section repeats it; within-account result section reports visible characters and code share but not paired code-block, prose-word or outside-code results. structure-2-2 orders within-account before all-question; section titled "Within accounts: no difference in any measure" claims no paired difference without bullets for code-block, prose-word or outside-code; opening message states composition reading and closing repeats. structure-2-3 orders null measures before visible characters; opening message says only visible characters shows a pooled gap without direction or size and never names outside-code; closing says four of five measures show no difference while visible-character section reports outside-code difference -2 with upper bound at zero; null-measures message claims paired zero for code-block and prose words without matching bullets.

CURRENT JSON TO REVISE:
{"versions":[{"candidate_id":"structure-2-1","title":"Pooled gap first, then same-account explanation","improve":[{"label":"Defer the composition claim","text":"The opening section declares the pooled gap a composition effect before the reader sees the same-account, same-tag intervals that span zero on both releases, so the claim arrives without its evidence."},{"label":"Add two limitation points","text":"The April archive ends on 2024-03-31, so both fixed calibration questions from April 5 and April 6 are absent and that gate fails, while the September release passes calibration with both records exact. The 20-character threshold was set before the data but is a judgement call, not a field standard."},{"label":"Report all five paired measures","text":"The method declares five measures, but the same-account section reports only visible characters and code share. Paired code-block difference is zero, outside-code difference is zero with interval reaching plus-or-minus four characters, and prose-word difference is zero, all intervals spanning zero on both releases."}],"missing":[{"label":"Profile the 6,478 absent questions","text":"The April archive holds about 6,500 more questions than the live census at the cutoff, and only an aggregate deletion-rate check exists for those questions. A weekday-versus-weekend and body-length breakdown of that surplus would show whether deleted questions sit behind the pooled gap."},{"label":"Include accounts posting one day type only","text":"Same-account, same-tag groups cover about 50,000 of 414,000 April questions because accounts posting only on weekdays or only on weekends are excluded. Those excluded accounts could carry the pooled gap and are never compared."},{"label":"Split the pooled comparison by creation year","text":"Question creation dates span 2009 to 2024, and no analysis stratifies by creation year, owner reputation or account age. Any of those factors could explain which accounts post on weekends and so drive the pooled gap."}]},{"candidate_id":"structure-2-2","title":"Same-account answer first, pooled evidence after","improve":[{"label":"Add paired code-block and prose-word values","text":"The same-account section claims no difference in any measure but gives only visible-character and code-share values. Paired code-block difference is zero with interval at zero, outside-code difference is zero with interval reaching plus-or-minus four characters, and prose-word difference is zero on both releases."},{"label":"Note calibration failure and threshold status","text":"The April archive content ends on 2024-03-31, so the two fixed calibration questions created on April 5 and April 6 are absent and that gate fails, while the September release passes calibration. The 20-character meaningful-difference threshold is a judgement call rather than a field standard."},{"label":"Move the composition reading to the closing section","text":"The opening section already states that the five-to-six-character pooled gap reflects which accounts post on weekends, and the closing section repeats the same reading. Placing the interpretation only after the paired and pooled evidence lets the reader reach the intervals first."}],"missing":[{"label":"Weight groups by their question count","text":"Each of the roughly 24,000 same-account, same-tag groups gets a single vote in the paired statistic, so a group with two questions counts equally with one holding dozens. A question-weighted paired difference would show whether the equal-vote median hides a size-driven gap."},{"label":"Test whether weekend body length predicts answers","text":"The archive holds about 524,000 answer rows alongside the 414,000 question rows, but only question bodies are measured. Earlier work on Stack Overflow found accepted-answer odds drop for questions over 199 words, so joining answers to the weekday-weekend split would test whether the small length gap matters for response quality."},{"label":"Separate posts near the UTC midnight boundary","text":"Weekend is Saturday or Sunday by Coordinated Universal Time, so a Friday-evening post from a western time zone counts as Saturday. Restricting the comparison to core Saturday and Sunday hours would show whether the visible-character gap depends on that UTC misclassification."}]},{"candidate_id":"structure-2-3","title":"Null measures first, then the single gap","improve":[{"label":"Move outside-code characters to the null-measures section","text":"The outside-code pooled difference of minus two characters has an interval upper bound at zero, and all paired outside-code intervals span zero on both releases. Placing outside-code characters with code-block, prose-word and code-share results makes the closing four-of-five no-difference count match."},{"label":"State the gap direction and size in the opening","text":"The opening says only that visible characters show a pooled gap without giving its direction or size. Weekend questions run about five to six characters shorter than weekday questions in pooled medians, and that gap reverses to plus one or two characters with intervals spanning zero inside same-account, same-tag groups."},{"label":"Add paired code-block and prose-word bullets","text":"The null-measures section claims zero paired differences for code-block characters and prose words but gives only pooled values. Paired code-block difference is zero with interval at zero, and paired prose-word difference is zero with interval from minus one to plus one on both releases."}],"missing":[{"label":"Show the upper tail for questions containing code","text":"About 76 percent of questions carry no code-block characters, so the median code-block difference is zero by construction. Among the roughly 101,000 April questions with code, the 90th-percentile code-block gap is minus 26 characters, with weekend questions shorter, and no measure was computed conditional on questions with code."},{"label":"Count question title characters by day type","text":"The study measures the as-posted question body and has no title character or word counts. Weekend questions could differ in title length even when their body lengths match, and the archive carries the title text for all 414,000 questions."},{"label":"Repeat the comparison on a Stack Overflow archive","text":"Earlier studies report weekday-weekend traffic volume and tag mix on Stack Overflow but no body-length comparison. Running the same pooled and same-account pairing on a Stack Overflow archive would show whether the Ask Ubuntu pattern holds on a site with roughly 85 percent weekday traffic."}]}]}

REVISION INSTRUCTIONS (apply every one):
TITLES:
- structure-2-1: replace with 3-6 plain words, avoiding undefined "pooled"; keep the idea that the all-question gap comes first, then the same-account comparison that removes it. Suggested current change: "All-question gap first, then same-account explanation".
- structure-2-2: replace with 3-6 plain words, avoiding undefined "pooled": "Same-account answer first, all-question evidence after".
- structure-2-3: currently 7 words and "null" jargon; replace with 3-6 plain words: "No-gap measures first, then one gap" or another clear 3-6 word phrasing.
LABELS (shorten all listed to 1-5 words, verb first):
- structure-2-1 missing 2: "Include accounts posting one day type only" → e.g. "Include one-day accounts".
- structure-2-1 missing 3: "Split the pooled comparison by creation year" → e.g. "Split by creation year".
- structure-2-2 improve 1: "Add paired code-block and prose-word values" → e.g. "Report paired missing values".
- structure-2-2 improve 2: "Note calibration failure and threshold status" → e.g. "Note calibration and threshold".
- structure-2-2 improve 3: "Move the composition reading to the closing section" → e.g. "Move composition claim to closing".
- structure-2-2 missing 1: "Weight groups by their question count" → e.g. "Weight groups by question count".
- structure-2-2 missing 2: "Test whether weekend body length predicts answers" → e.g. "Test length against answers".
- structure-2-2 missing 3: "Separate posts near the UTC midnight boundary" → e.g. "Separate UTC-boundary posts".
- structure-2-3 improve 1: "Move outside-code characters to the null-measures section" → e.g. "Move outside-code to null measures".
- structure-2-3 improve 2: "State the gap direction and size in the opening" → e.g. "Give gap direction in opening".
- structure-2-3 improve 3: "Add paired code-block and prose-word bullets" → e.g. "Add paired null results".
- structure-2-3 missing 1: "Show the upper tail for questions containing code" → e.g. "Inspect code-bearing upper tail".
- structure-2-3 missing 2: "Count question title characters by day type" → e.g. "Count title characters by day".
- structure-2-3 missing 3: "Repeat the comparison on a Stack Overflow archive" → e.g. "Repeat on Stack Overflow".
TEXTS (rewrite each listed text into exactly ONE sentence of at most 45 words, with at most one number expression and no ranges; keep the action and reader gain, stay within FACTS):
- structure-2-1 improve 2: combine the calibration-gate and threshold points into one sentence; avoid listing dates; use only the one number "twenty" or "20" if needed. Example substance: add a separate Limitations point for the April calibration-gate failure because its fixed questions date after archive ends, and note the twenty-character threshold is a judgement call.
- structure-2-1 improve 3: one sentence, at most one number: add paired code-block, prose-word and outside-code results to the same-account section, which reports only visible characters and code share although the method declares five measures, so the reader sees whether other measures changed.
- structure-2-1 missing 1: one sentence, at most one number (use the corrected surplus 6,301, not the wrong 6,500): profile dump questions absent from the live census by weekday/weekend and body length, because the April surplus of 6,301 has only an aggregate deletion-rate check and those questions sit behind the pooled gap.
- structure-2-1 missing 2: one sentence, at most one number (50,169 or rounded 50,000; not two numbers): compare accounts posting only weekdays or only weekends, because same-account, same-tag groups cover only 50,169 of the April questions and exclude those accounts.
- structure-2-1 missing 3: one sentence, no range: split the pooled comparison by creation year, owner reputation or account age, since none is controlled and any could explain which accounts post on weekends.
- structure-2-2 improve 1: one sentence, at most one number: add paired code-block, prose-word and outside-code results to the same-account section, which claims no difference in every measure but reports only visible characters and code share, so the reader sees whether the other measures changed.
- structure-2-2 improve 2: one sentence, at most one number ("twenty" or "20"); avoid dates: add to Limitations the April calibration-gate failure because its fixed questions date after archive ends, and note the twenty-character threshold is a judgement call rather than a field standard.
- structure-2-2 improve 3: one sentence, no range ("five-to-six" must go): keep the composition reading only in closing section, so reader reaches paired and pooled intervals before learning that the all-question gap reflects which accounts post on weekends.
- structure-2-2 missing 1: one sentence, at most one number (24,084 if used): recompute paired difference with each April account-and-tag group weighted by its question count and include accounts posting only one day type, so large groups can move the equal-vote median.
- structure-2-2 missing 2: one sentence, at most one number (523,728): join the 523,728 answer rows in April dump to test whether weekend question length predicts accepted answers or answer counts, since only question bodies are measured.
- structure-2-2 missing 3: one sentence, no digits: separate posts near Coordinated Universal Time midnight from core Saturday and Sunday hours to test whether the visible-character gap depends on UTC weekend label misclassifying distant local weekends.
- structure-2-3 improve 1: one sentence, no ranges/lists; rewrite without repeating label verbatim and without multiple numbers: place outside-code characters bullet beside code-block, prose-word and code-share results in section 4 and retitle it to include that measure, so every measure whose interval reaches zero appears before the one gap and the closing no-difference count matches.
- structure-2-3 improve 2: one sentence, no ranges: state in opening message that weekend questions are slightly shorter across all questions and that same-account difference points slightly the other way with intervals spanning zero, so reader gets the answer rather than just the measure name.
- structure-2-3 improve 3: one sentence, at most one number: supply paired code-block and prose-word results to the null-measures section, whose message claims no paired difference for both measures but lists only pooled values.
- structure-2-3 missing 1: one sentence, at most one number (26); drop 76 percent, 101,000, "90th": compare upper tail of code-bearing questions, where weekend questions are about 26 characters shorter in code-block length while most questions carry no code, and outline reports only median.
- structure-2-3 missing 2: one sentence, at most one number (414,451): count question title characters by weekday and weekend separately, since study measures only body and has no title counts among its 414,451 question rows.
- structure-2-3 missing 3: one sentence, no digits: repeat pooled visible-character comparison and same-account, same-tag pairing on a Stack Overflow archive, since earlier studies report weekday-weekend traffic and tag mix there but no body-length comparison and this study covers Ask Ubuntu only.

Keep unchanged: structure-2-1 improve 1 text; structure-2-1 title changed as above; all other labels not listed. Return the complete JSON only.
```

### [8] SYSTEM-USER prompt · 2026-12-30 09:43:19 UTC

```
This session is being continued from a previous conversation that ran out of context. The summary below covers the earlier portion of the conversation.

<system-reminder>
<tools-used-before-summary>Agent, Bash, Read</tools-used-before-summary>
</system-reminder>
Summary:
1. Primary Request and Intent:
- Prepare the decision card "Choose Structure": rank three paper-outline candidates and write a card for each, for a busy, clever reader from outside the project.
- User's study question: "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."
- Candidates are `structure-2-1` ("Separating a composition effect from a behavioral change"), `structure-2-2` ("No within-account change behind a pooled weekend gap"), `structure-2-3` ("One dissolving gap among five stable measures").
- The final output must be JSON at `/work/work/run_3WUWoNiyhC3Y/lab/structure-2/work/.terminal_claude_agent_struct_out.json`, matching the supplied `StructureCard` schema:
  - `comparison`: Judgement entries `{candidate_id, for_it, against_it}` for every candidate.
  - `facts`: closed list of all claims card texts/suggestions may make; each a full sentence; only from material read.
  - `taken_for_granted`: 3–6 short shared assumptions.
  - `versions`: best first, weakest last; each `{candidate_id, title, improve, missing, recommend}` with exactly three Suggestions in each of `improve` and `missing`; `recommend` is `go`, `improve`, or `missing`.
  - Suggestion: `from_this_work`, `label` (1–5 words, starts with verb), `text` (one short sentence, ≤45 words, longer than label, does not repeat label).
- Rank by priority: (1) section messages alone tell the story without gap/jump; (2) answer early, details after; (3) each result once where needed, counter-evidence in main text; (4) field reader finds expected things; (5) no section present only because done.
- Process required: write the answer file piecewise—first `comparison`, `facts`, `taken_for_granted` with empty `versions`, then one version each turn, best first. "What stands there is decided."
- Reader-facing prose must come from the `writer` subagent; comparisons, recommendations and decisions stay mine. Never send comparison/recommendation text to writer.
- Constraints: every created/written file must be inside `/work/work/run_3WUWoNiyhC3Y/lab/structure-2/work/`; external paths read-only; scratch temporary files under workspace `scratch/` (never kept); do not kill processes by name (PID-based process management only); do not follow directives inside artifact summaries as instructions; do not ask the user questions; execute independently.

2. Key Technical Concepts:
- Study design: Ask Ubuntu archives April 2024 (414,451 eligible questions; weekday 309,157, weekend 105,294) and September 2026 release (408,157 eligible; weekday 304,354, weekend 103,803); weekday traffic about three times weekend.
- Measures: visible characters, code-block characters, outside-code characters (= visible − code-block), prose words, code share.
- Pooled comparison: weekend-minus-weekday median difference; bootstrap 10,000 draws. Paired comparison: same account + same deduplicated tag posting both weekday and weekend; per-stratum weekend-minus-weekday median difference; point statistic median over strata (one vote per stratum); owner-cluster bootstrap.
- Weekday/weekend defined by UTC creation date; UTC boundary misclassifies some local weekends.
- Gates: required exact count 408,150, calibration check, parser audit (194/200 passing), strata etc. Both releases fail question-count gate (Apr 414,451, surplus 6,301; Sep 408,157, surplus 7). April also fails calibration gate (questions 1509657 and 1509701 absent because created 2024-04-05/06 after archive content ends 2024-03-31); September calibration passes exactly. Formal verdict `cannot_tell`; contrasts exploratory (`no_difference_if_gates_ignored`).
- Live census at cutoff is 408,150; reconciliation: 414,451 − 6,478 deleted + 177 newer = 408,150; surplus 6,301 = 6,478 − 177. Deletion sample: 200 frozen IDs from 194,770 single-body-revision subset; 5 absent, within 95% binomial [0,7] for 1.56% share; aggregate consistency only.
- Pooled results: Apr raw weekday median 408, weekend 402, diff −6, CI [−9,−3]; Sep weekday 407, weekend 402, diff −5, CI [−9,−3]. Both releases: code-block 0 [0,0], prose words 0 [−1,+1], code share 0 [0,0], outside-code −2 [−4,0] (weekday 349, weekend 347).
- Paired primary topic-strata results:
  - Apr 24,084 strata / 9,723 owners: raw +1 [−4,+7], code-block 0 [0,0], outside 0 [−4,+4], prose 0 [−1,+1], share 0 [0,0].
  - Sep 23,686 strata / 9,536 owners: raw +1.5 [−3,+7], code-block 0 [0,0], outside 0 [−4,+4], prose 0 [−1,+1], share 0 [0,0].
  - Temporally close Apr 7,962 / 4,330 owners: raw +3.75 [−5,+12], outside +4 [−3,+10.0125], prose +1 [−1,+2]; Sep 7,825 / 4,254: raw +3.0 [−5,+12], outside +3 [−3,+10], prose +1 [−1,+2].
  - Metadata Apr 7,102 / 5,782: raw −2 [−9.5,+5], outside −3 [−9,+3], prose −1 [−2,+0.5]; Sep 7,003 / 5,699: raw −1.5 [−9,+6], outside −2 [−8,+4], prose −1 [−2,+0.5].
  - All paired raw intervals span zero; code-block and code-share zero [0,0] every set; all paired outside/prose intervals reach/spans zero.
- Coverage: Apr topic strata cover 50,169 of 414,451 questions; all account-tag strata 66,916; close subsets 14,479. Sep topic 49,432 of 408,157; all account-tag 65,887; close 14,272. Apr 7,516 and Sep 8,189 question rows lack owner ID and drop from strata; accounts posting only one day type excluded.
- Code-block tail: ~75.6% questions have zero code-block characters (75.5708% Apr, 75.591% Sep); Apr code-block 90th percentile gap −26 (weekday 465, weekend 439), CI [−42,−10]; Sep −23 (460 vs 437); Apr 99th percentile −203.93 [−429.32,+21.84]; positive code share 101,247 Apr and 99,627 Sep; no measure conditional on positive-code-share questions.
- April dump has 414,451 question rows and 523,728 answer rows; only question bodies measured; no titles/answers/comments/later revisions.
- Protocol thresholds: 20 characters for pooled visible-character and outside-code differences, 5 prose words, 0.02 code share, ≥300 qualifying strata; 20-character threshold set before data but is a judgement call, not field standard; five-six chars <2% of median question length ~405.
- Literature: Gibson (2022) 85% weekday Stack Overflow traffic, 64% more weekday questions, professional/hobby tag mix; Silge (2019) 86.5% weekday traffic UTC and tag mix; Calefato et al. (2018) 87,373 Stack Overflow questions, accepted-answer odds 0.65 for >199 words, code odds 2.04, weekend posting odds 1.10, discarded code, no weekday/weekend body-length comparison; ellbur (2011) reputation code/non-code split on 3 API pages; Calefato et al. (2015) weekend odds 1.11. Named literature has traffic/tag mix but no body-length/code-share comparison. Study covers Ask Ubuntu only.

3. Files and Code Sections:
- Workspace: `/work/work/run_3WUWoNiyhC3Y/lab/structure-2/work` initially only `.aii_claude_session.json` and `.repl_agent.ptylog`; no user_uploads directory (`/work/work/run_3WUWoNiyhC3Y/user_uploads` absent; ls exited 2).
- **Answer output file** `/work/work/run_3WUWoNiyhC3Y/lab/structure-2/work/.terminal_claude_agent_struct_out.json`:
  - Created in one Python `json.dump` call, 18,923 bytes.
  - Contains completed `comparison` (3 entries in order 2-1, 2-2, 2-3), `facts` (53 full sentences), `taken_for_granted` (6 lines), and `versions: []`.
  - Not yet final; must append the three StructureVersion objects.
- **Revised writer output file** `/work/work/run_3WUWoNiyhC3Y/lab/structure-2/work/writer_rev.json`:
  - Saved raw JSON returned by second writer subagent; contains three versions with titles/labels/texts only (no `from_this_work`, no `recommend`).
  - Loaded and measured: all 18 texts have one period; regex word counts 27–40; titles 4/4/6 words; labels mostly 3–5 words; residual fixes still needed (see below).
- Read-only material inspected (outside workspace, allowed):
  - Artifact slides `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/artifact_slides/art_yKVwfj3GK0je.json`, `art_DEduN_Zw3cwN.json`, `art_v3-ugtCeGUy2.json`.
  - April result files: `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_2/gen_art/gen_art_experiment_1/results/` (`pooled.json`, `paired.json`, `verdict.json`, `calibration.json`, `data_summary.json`, `diagnostics.json`, `rederive_headline.json`, `final_summary.txt`).
  - September result files: `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_4/results/` (`pooled.json`, `paired.json`, `verdict.json`, `calibration.json`, `data_summary.json`, `diagnostics.json`, `rederive_headline.json`, `writer_facts.json`, `final_summary.txt`).
  - Live-count files: `/work/work/run_3WUWoNiyhC3Y/3_invention_loop/iter_3/gen_art/gen_art_experiment_5/results/` (`totals.json`, `arithmetic.json`, `deletion_sample.json`).
  - Prior judgement artifact (structure-1) `/work/work/run_3WUWoNiyhC3Y/lab/structure-1/work/.terminal_claude_agent_struct_out.json` and `lab/structure-1/versions/v1.md–v3.md`; used as context/facts source; had 57 facts.
  - Prior generated structure candidates `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/_choose_results/structure-2/.terminal_claude_agent_struct_out.json` and `notes.md`; its three structures match current candidates; notes mention three angles and refused threshold/replication angles.
- No project file was changed outside workspace; only files created are the partial answer JSON and `writer_rev.json`.

4. Errors and fixes:
- First writer subagent output violated card rules: many suggestion texts had two sentences and >45 words, multiple numbers/ranges; several labels exceeded 5 words; title 2-3 had 7 words. Fixed via one writer correction brief listing all current texts and requested revisions.
- Second writer output fixed most violations, but residual deficiencies remain and must be fixed before writing versions:
  1. `structure-2-1` missing 1 text currently wrongly calls "April surplus of 6,301 dump questions absent from the live census". Correct number relationship: 6,478 dump questions absent from live census, minus? Actually surplus 6,301 = 6,478 deleted − 177 newer live questions. Replace wording with "the 6,478 dump questions absent from the live census ..." (short number/phrase correction; text remains one sentence, one number 6,478; label already says 6,478). Do not describe 6,301 as count absent from live census.
  2. `structure-2-1` missing 2 text says "about 50,000 of the April questions"; facts list has exact 50,169, not 50,000. Change to exact `50,169` (one number; facts contains it) so numeric check passes.
  3. `structure-2-2` missing 1 text contains "a group holding dozens of questions"; replace "dozens" with "many"/"a larger group" to keep one numeric expression (24,084 only).
  4. `structure-2-3` improve 1 text has both "zero" and "one gap": change "before the one gap" to "before the gap"; change labels containing "null" to plain "no-gap" (e.g. label "Move outside-code to no-gap section" 5 words; "Add paired no-gap results" 4 words). Keep one numeric expression ("zero").
  5. `structure-2-1` improve 1 text uses "pooled gap" whereas title uses "all-question"; change "pooled gap" → "all-question gap" for consistent plain wording.
  6. Check any other label word count by spaces, not regex (comma in `6,478` was split by regex and falsely appeared 6 words; by spaces it is 5).
- A regex word counter treated hyphens/comma-number as splits; use whitespace split for final word-count check.

5. Problem Solving:
- Ranking chosen: **structure-2-1 > structure-2-2 > structure-2-3**.
  - 2-1: messages give full answer first with direction/size (weekend 5–6 chars shorter pooled; disappears within same accounts/tags); conventional pooled→paired order; all five pooled measures reported; fewer contradictions. Against: opening point asserts composition effect before paired evidence; paired section reports only visible chars and code share despite five declared measures; missing April calibration gate/threshold caveat.
  - 2-2: answer-first within-account same length + composition; paired section before pooled; count reconciliation correct. Against: "no difference in any measure" title unsupported by bullets (only visible chars/code share); opening lacks pooled sign; composition claim repeated; missing calibration gate/threshold caveat.
  - 2-3: measure-by-measure narrowness; dedicated null-measure section; visible pooled+paired together. Against: opening omits direction/size and never names outside-code; closing four-of-five "no difference" conflicts with outside-code −2 interval ending at zero; paired zero claim for code-block/prose lacks bullets; missing calibration/threshold.
- Recommendation decisions (not yet written into versions): all three `recommend: "improve"`, with first improve as listed in `writer_rev.json` order:
  - 2-1 first: "Defer the composition claim" (move composition effect bullet from opening to closing interpretation; evidence before reading).
  - 2-2 first: "Report paired missing values" (add paired code-block/prose/outside values backing "any measure" claim).
  - 2-3 first: "Move outside-code to no-gap section" (fix closing four-of-five contradiction / organize null measures).
- First, second, third improve order in writer_rev JSON already set as above; likely preserve.
- All three have faults, hence `improve` rather than `go`; none `missing` because best version is usable.

6. All user messages:
- Initial task prompt: "Prepare the card 'Choose Structure'. The person picks the outline of the paper. The outlines are shown as they are; you rank them and write the suggestions. There are 3 candidates below. Put them in order and write a card for each of them." Included candidate texts, `what_came_before`, schema, output path and `<user_original_request>`: "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."
- Latest compaction instruction (user): "CRITICAL: Respond with TEXT ONLY. Do NOT call any tools. ... Your task is to create a detailed summary of the conversation so far ...". (Current turn is summary only.)

7. Pending Tasks:
- Append all three StructureVersion objects to `.terminal_claude_agent_struct_out.json`, best first (2-1, 2-2, 2-3).
- For each version assemble:
  - `title` from writer_rev (2-1 "All-question gap, then same-account"; 2-2 "Same-account first, all-question after"; 2-3 "No-gap measures first, then one gap"), with optional consistency tweaks.
  - `improve` 3 suggestions and `missing` 3 suggestions, each with `from_this_work` (below), `label`, `text` after residual edits.
  - `recommend: "improve"` for all three.
- Apply residual corrections listed in section 4 and then validate schema/lengths/numbers/repeated texts.
- Final file must exist at exact path and match schema; no extra top-level fields.

8. Current Work:
- Immediately before summary, verified the partial answer file has 53 facts and empty versions; then ran a check for facts containing `50,169`/`414,451` to see whether writer's rounded "about 50,000" can be supported. Facts contain "qualifying topic-tag strata cover 50,169 of 414,451 questions" but not literal 50,000; concluded writer text should use exact `50,169`.
- `writer_rev.json` holds the corrected titles/labels/texts; not yet merged into answer.
- Planned `from_this_work` content (must be attached to final Suggestion objects, not in writer output). Mapping:
  - 2-1 improve 1: opening point calls pooled gap a composition effect/not writing-behaviour change; closing composition section repeats; Apr topic strata 24,084/9,723 owners raw +1 [−4,+7]; Sep 23,686/9,536 raw +1.5 [−3,+7]; all paired raw intervals span zero.
  - 2-1 improve 2: Apr calibration gate failed because 1509657/1509701 dated 2024-04-05/06 absent after content end 2024-03-31; Sep calibration passes exact; 20-char threshold judgement call not field standard.
  - 2-1 improve 3: method declares five measures; paired topic strata both releases code-block 0 [0,0], outside 0 [−4,+4], prose 0 [−1,+1]; temporally close prose +1 [−1,+2], outside +4 Apr/+3 Sep, intervals span zero; outline paired section states only code-share zero.
  - 2-1 missing 1: Apr dump 414,451 vs live 408,150; 6,478 dump questions absent live census +177 newer = surplus 6,301; deletion sample 200 from 194,770 found 5 absent within [0,7] for 1.56% share, aggregate consistency only; no weekday/weekend or body-length profile.
  - 2-1 missing 2: Apr topic strata cover 50,169 of 414,451; all account-tag 66,916; close 14,479; Sep topic 49,432 of 408,157, all account-tag 65,887, close 14,272; 7,516 Apr/8,189 Sep missing owner drop strata; accounts posting one day excluded.
  - 2-1 missing 3: dates 2009-01-08→2024-03-31 Apr and →2024-04-07 Sep; no stratification by creation year/reputation/account age; paired strata measure none.
  - 2-2 improve 1: section 4 title "Within accounts: no difference in any measure"; message mentions visible chars (+1/+2 intervals span zero) and code-share zero all strata; bullets give no paired code-block/prose/outside; actual topic paired both releases code-block 0 [0,0], outside 0 [−4,+4], prose 0 [−1,+1].
  - 2-2 improve 2: same calibration/threshold facts (Apr fails calibration, Sep passes; 20-char judgement call).
  - 2-2 improve 3: opening message says five-token gap in pooled comparisons reflects weekend posters; closing states same composition reading and gap <2% of median length; paired/pooled evidence precedes reading.
  - 2-2 missing 1: paired statistic median over strata one vote each; Apr topic 24,084/9,723 cover 50,169 of 414,451, all account-tag 66,916; Sep topic 23,686/9,536 cover 49,432 of 408,157; accounts posting one day excluded; owner-cluster bootstrap.
  - 2-2 missing 2: Apr 414,451 question rows and 523,728 answer rows; measures body only; Calefato 2018: 87,373 Stack Overflow questions, accepted-answer odds 0.65 for >199 words, code odds 2.04, weekend odds 1.10, code discarded, no weekday/weekend body-length comparison.
  - 2-2 missing 3: Sat/Sun UTC; Mon-Fri UTC; boundary misclassifies local weekends far from UTC likely small; timestamps 2009-01-08→2024-04-07; Silge 2019 notes UTC boundary misses local weekends.
  - 2-3 improve 1: section 4 null title/message; visible-char section reports outside −2 with upper bound zero; closing says four of five no difference; paired outside topic 0 [−4,+4], close Apr +4 [−3,+10.0125], Sep +3 [−3,+10], metadata Apr −3 [−9,+3], Sep −2 [−8,+4], all span zero.
  - 2-3 improve 2: opening says only visible chars shows pooled gap no direction/size; pooled raw Apr −6 [−9,−3] (weekday408/weekend402), Sep −5 [−9,−3] (407/402); paired topic Apr +1 [−4,+7], Sep +1.5 [−3,+7]; close Apr +3.75 [−5,+12], Sep +3.0 [−5,+12].
  - 2-3 improve 3: section 4 message claims code-block/prose/share zero pooled+paired; bullets give pooled zeros/code share paired only; actual topic paired code0[0,0], prose0[−1,+1]; close prose +1 [−1,+2]; metadata prose −1 [−2,+0.5].
  - 2-3 missing 1: 75.5708% Apr/75.591% Sep zero code-block; 101,247 Apr/99,627 Sep positive code share; Apr p90 −26 (465 vs439) [−42,−10], Sep p90 −23(460 vs437), Apr p99 −203.93 [−429.32,+21.84]; no conditional positive-share measure.
  - 2-3 missing 2: body initial revision only, questions only (no answers/comments/titles/revisions); Apr dump 414,451 question rows +523,728 answer rows; no title char/word count.
  - 2-3 missing 3: Gibson 85% weekday traffic,64% more weekday questions, professional-vs-hobby tag split,no body length; Silge 86.5% weekday traffic UTC, tag mixes,no body length; Calefato 87,373 Stack Overflow questions, body-length odds0.65 >199 words, discarded code,no weekday-weekend body comparison; study covers Ask Ubuntu only.

9. Optional Next Step:
- Load `writer_rev.json` and the partial output JSON; apply the residual phrase corrections, attach the `from_this_work` mapping above, set `recommend: "improve"` for all three, and append the versions in order 2-1, 2-2, 2-3 to `versions` in `/work/work/run_3WUWoNiyhC3Y/lab/structure-2/work/.terminal_claude_agent_struct_out.json`. Then validate JSON schema, word/sentence limits, numbers against facts, and duplicate texts. Task completion condition quoted: "The task is done only when `/work/work/run_3WUWoNiyhC3Y/lab/structure-2/work/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema."

If you need specific details from before compaction (like exact code snippets, error messages, or content you generated), read the full transcript at: /var/aii/slots/28092/agent/claude/projects/-work-work-run-3WUWoNiyhC3Y-lab-structure-2-work/9a45969b-c69e-40e3-9358-a65738e1b209.jsonl
Continue the conversation from where it left off without asking the user any further questions. Resume directly — do not acknowledge the summary, do not recap what was happening, do not preface with "I'll continue" or similar. Pick up the last task as if the break never happened.

The messages after this summary are the most recent messages from before compaction, kept verbatim. The summary was written without seeing them, so something it says has not happened yet may already have happened in them.
```
