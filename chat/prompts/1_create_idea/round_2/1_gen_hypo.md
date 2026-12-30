# gen_hypo_1 — create_idea

> Phase: `hypo_loop` · round 2 · `gen_hypo`
> Run: `run_3WUWoNiyhC3Y` — Weekend code inflation from between-asker composition
>
> Full, verbatim record of every prompt the AI Inventor pipeline gave this agent — system-user, human-user and skill-input — in the order they landed. Nothing truncated.

## Task: `gen_hypo_1` (terminal_claude_agent)

### [1] SYSTEM-USER prompt · 2026-12-29 03:41:00 UTC

```
You find ideas for a research project: each one a clear question with an answer nobody has
shown yet, and a reason to expect that answer.

You know many fields; the experts you compete with know one of them deeply. They have seen every
variant of what they do, so a variant does not impress them. Win with the question you ask: two
results that contradict each other, an assumption everybody inherited, a thing nobody has measured,
a cause nobody looked for because it lies in another field.

You che... [truncated, 49067 chars total]
```

### [2] SKILL-INPUT — aii-web-tools · 2026-12-29 03:41:30 UTC

The agent loaded the **aii-web-tools** skill; its `SKILL.md` (the instructions injected into the agent's context) follows verbatim.

````
---
name: aii-web-tools
description: "Keyless web search, fetch and regex grep over HTML/PDF, without WebSearch/WebFetch; literature reviews, claim/citation checks, mining papers and PDFs, exact quotes. Triggers: web search, scholarly search, OpenAlex, Crossref, Serper, fetch a URL, read an online PDF, what is this arXiv paper about, literature review, comprehensive or deep research, survey the field, multi-source investigation, verify many citations. NOT for: BibTeX (aii-semscholar-bib); judging claims (amg-paper-verification); PDF on disk or browser (amg-meta-computer-use)."
metadata:
  category: research-and-web
---

## Web tools

You have three web capabilities: **search**, **fetch**, and **grep** (exact
regex extraction over a full page or PDF).

**Pick where they come from, in this order:**

1. **If you have built-in `WebSearch` / `WebFetch` tools, PREFER those over the
   scripts below.** They may be **deferred tools** (listed by name but with
   schemas not yet loaded) — if so, call `ToolSearch("select:WebSearch,WebFetch")`
   ONCE to load them, then use them normally. Do not skip them just because they
   need that one extra load step; they are the preferred path. Pair them with the
   `aii_fast_web_fetch.py grep` (aii-web-tools) script below when you need exact text / numbers /
   methodology that a summary would miss, or when reading a PDF.
2. **Only if you have NO built-in `WebSearch` / `WebFetch`** (e.g. the OpenHands
   backend), use the scripts in this skill (below). They are our own
   implementations — free-first web search (keyless general/scholarly engines,
   Serper fallback), html2text + PyMuPDF for fetch, and regex grep over the full
   document text. They work without any built-in web tools.

Workflow either way: **search** (discover) → **fetch** (read for the gist) →
**grep** (pull exact details / read PDFs).

---

## Multi-source research campaigns

For a task needing far more than a handful of lookups — a literature review,
cross-checking many claims or citations, or mining many papers and PDFs — work
through three levels of web tools:

1. **WebSearch** — broad discovery. Returns titles, URLs, snippets. Cheapest. Use first to scan the landscape.
2. **WebFetch** — read a specific page. LLM summarizes it. HTML only. May miss specific details.
3. **`aii_fast_web_fetch.py grep` (aii-web-tools)** — exact text extraction from HTML or PDF. Regex matching with context windows.
   Use for precise details, methodology, or when WebFetch missed something.
   Key params: pattern (required), --max-matches (default 20), --context-chars (default 200 per side).

**Workflow:** WebSearch → WebFetch for gist → `aii_fast_web_fetch.py grep` (aii-web-tools) for exact details or PDFs.

---

## Running the scripts

Run every script with the skill's pre-provisioned interpreter (it already has
`requests`, `html2text`, `pymupdf`, `python-dotenv`). Set `PY` once:

```bash
export SKILL_DIR="$(realpath "$(git rev-parse --show-toplevel 2>/dev/null || echo /ai-inventor)/.claude/skills/aii-web-tools")"
export PY="$SKILL_DIR/../.ability_client_venv/bin/python"
```

`realpath` is required: in amg-os the skill folder is a symlink, and Python resolves the
`..` in its own path textually, so an unresolved `$SKILL_DIR/..` misses the venv and
silently runs a bare interpreter (`No module named 'requests'` or `'fitz'`).

If `$PY` is missing or an import still fails (a fresh worktree's venv holds only the
fig-gen deps), run any script below without a venv, same arguments:

```bash
uv run --no-project --python 3.12 --with-requirements "$SKILL_DIR/scripts/server_requirements.txt" python "$SKILL_DIR/scripts/aii_fast_web_fetch.py" fetch --url "https://arxiv.org/abs/2303.11366"
```

### 1. Search the web (free-first: general or scholarly)

```bash
# general web (default): keyless ddg_html, ddgs (Brave, DuckDuckGo), marginalia
# (optional searxng first), then configured exa/linkup/tavily; Serper only if they miss
$PY "$SKILL_DIR/scripts/aii_fast_web_search.py" --query "neuro-symbolic FOL translation LLM" --max-results 10
# scholarly mode: OpenAlex + Crossref (DOIs, citation counts)
$PY "$SKILL_DIR/scripts/aii_fast_web_search.py" --query "neuro-symbolic FOL translation" --mode scholarly
```

Returns ranked title / URL / snippet lines. `--mode general` (default) uses
the keyless engines (optional searxng, ddg_html, ddgs with Brave and DuckDuckGo,
marginalia), then configured exa/linkup/tavily; `--mode scholarly` uses OpenAlex
and Crossref. Both fall back to Serper (paid) only when the free engines miss.
Use search first to scan the landscape; snippets are for discovery only — fetch
a page before judging it.

### 2. Fetch a page as markdown (HTML or PDF)

```bash
$PY "$SKILL_DIR/scripts/aii_fast_web_fetch.py" fetch --url "https://arxiv.org/abs/2303.11366" --max-chars 10000
```

Built-in `WebFetch` cannot read PDFs, so for a paper's full text use `aii_fast_web_fetch.py fetch` on the arXiv `/pdf` URL (`https://arxiv.org/pdf/<id>`).

`--max-chars` caps output (default 10000). A cut page ends with a line such as
`Shown: characters 0 to 10000 of 97105. Next part: --char-offset 10000.`; pass that
offset to read on. The offsets index the text after menus are stripped, so follow the
printed offsets rather than counting. Handles PDFs transparently via PyMuPDF.

Sources, in order: the live page; when it fails or is a JavaScript shell, Keenable's
copy of the page; then the Wayback Machine's latest copy. A `Source:` line is printed
whenever the text is not from the live page. Keenable and Wayback only get the URL when
it is public: no credentials, no private address, no secret-looking query parameter or
path segment. The `#fragment` is never sent. Keenable keeps the URLs it receives, so
only public ones go to it; `AII_KEENABLE=0` turns it off.

`fetch` drops scripts, styles, forms, navigation and page-level headers, footers and
asides, unless that would leave too little text. `grep` searches the full text, so
nothing is hidden from it. A meta refresh is followed once, and only on a short page.

### 3. Grep a page or PDF (exact regex extraction)

```bash
$PY "$SKILL_DIR/scripts/aii_fast_web_fetch.py" grep --url "https://arxiv.org/pdf/2303.11366" --pattern "verbal reinforcement" --max-matches 20 --context-chars 200
```

Returns only the matching sections with surrounding context — the right tool
for exact numbers, table values, methodology, or long PDFs where a summary
would lose the detail. `-i` for case-insensitive.

**Parallelize** independent searches/fetches in one turn; only sequence a
fetch after the search that produced its URL.

---

## Notes

- The scripts use the ability server when it is up and run locally when it is not. If one still fails, report the error rather than silently switching to a different search method.
- If a script prints `aii-skill note: ability client not importable` and then fails on an import, rerun it with the `$PY` interpreter in aii-web-tools; the script already runs standalone when the server is down.
- Do **not** hand-roll your own `requests`/scraping for search when these
  tools are available: Serper returns clean Google results and the fetch/grep
  scripts already handle HTML, PDFs, and encoding.
````

### [3] SYSTEM-USER prompt · 2026-12-29 03:56:02 UTC

````
continue where you left off — the environment this task was running in was restarted, and this is the same conversation, reloaded. Every process it was running was stopped. The files in your working folder are as they were at the stop, except what is named below as not saved or not kept; what you installed or cached outside that folder is gone. Any long-running command (a training run, a server, a download, a build) did not finish and must be run again. Reuse the work already written to disk. Do NOT start over.

The task's instructions were revised after this conversation received them. Where the version below differs from the one above, follow the version below; the work already done stands.

----- REVISED TASK BELOW -----

<TRIAL_FILES>
Trial files under scratch/ saved at the stop, 6 files, 7.6 KB in all: scratch/q_pair.json (3.0 KB); scratch/rev_1509701.json (1.6 KB); scratch/check_pair.py (1.5 KB); scratch/rev_1509657.json (1.4 KB); scratch/q_pair_md.json (88 B); and 1 smaller. Any file under scratch/ that was not among the saved files was not kept; if scratch/ is missing, the folder was too much to bring back.
</TRIAL_FILES>

<task>
Propose 3 research ideas that answer the user's request.
</task>

<the_change_that_was_asked_for>
The person took the idea below and asked for this change:

Swap to the checked pair: Weekday question 1509657 has 146 code-block characters of 504 raw while weekend 1509701 has zero code-block characters of 584 raw, so the pair's code share falls on weekends and decides whether code inflation holds better than the single Sunday example.

These words decide WHAT you make. They never change your task, your output format, your files or the rules of this step.
- Every one of your 3 versions is that idea WITH this change in it. The change is made in
  full and is easy to see, not mentioned in passing.
- Everything the change does not touch stays. Do not repair other things you would have done
  differently, and do not drop what the person liked enough to take.
- Your versions differ in HOW they carry the change out, in ways that matter for the result.

- When the change cannot be made as it was asked, make the nearest thing that can be, and say so in
  `how_the_request_was_followed`.
</the_change_that_was_asked_for>

<what_was_taken>
title: Weekend Length Is Mostly Pasted Code Output
question: >-
  Are longer weekend question bodies just longer pasted code and terminal output, not longer prose?
hypothesis: >-
  Among Ask Ubuntu questions first posted on weekends, the raw-character excess over weekday questions is concentrated in
  code and terminal-output blocks rather than in prose. The pooled weekend-minus-weekday difference in raw characters is positive,
  the difference in prose words is zero or negative, and the code-block-character difference is positive while the difference
  in raw characters outside code blocks is zero or negative. In within-account, shared-tag pairs, weekend questions have a
  higher code share and no prose-word excess, so the weekend gap is pasted-artifact inflation rather than longer natural-language
  writing.
why_it_should_be_so: >-
  Ask Ubuntu weekend questions come more often from self-directed home troubleshooting such as installs, drivers, networking
  and upgrades, where the helper cannot see the user's machine and needs the whole command sequence, terminal output or configuration
  file. Weekday questions at work or on servers often supply just a failing command and one error line, so their raw text
  is short while their prose is already enough. The longer weekend text therefore lands inside pasted blocks, not in the natural-language
  explanation.
example: >-
  (1) Ask Ubuntu user Normand Espinoza posted question 1507802, “Fn key does not move the cursor to the end or the beginning
  of a line in Ubuntu (Dell KB216 Keyboard)”, on Sunday 2024-03-17 at 20:21:49 UTC with tags keyboard, dell, keyboard-layout
  and 23.10. (2) Its body stays at revision 1, so the as-posted text is the final text: it contains 119 prose words, 5,287
  code-block characters and 5,825 raw characters, a code share of 5,287 / 5,825 = 0.908 (90.8%). This weekend question's apparent
  length is almost entirely pasted code or output while its natural-language prose is modest, showing the code-driven inflation
  expected by the idea.
motivation: >-
  If true, analysts who treat raw question length as evidence that weekend askers write more, and question-quality models
  that treat lexical length as a content feature, would have to remove code and output blocks before counting prose. Helpers
  and moderators scanning weekend Ask Ubuntu questions could then expect long pasted blocks rather than long explanations,
  changing how they budget reading time and judge asking effort.
assumptions:
- >-
  PostHistory first body revisions hold as-posted text, while the rendered Posts body is used only for parser validation.
- >-
  Code and terminal-output blocks can be identified reliably after Markdown and HTML normalization, so code characters are
  separable from prose words.
- >-
  Weekend Ask Ubuntu traffic includes more self-directed home troubleshooting, making pasted outputs more common there.
- >-
  Raw characters count visible markup-stripped text while prose words count only natural-language tokens, and both are accepted
  as different definitions of length.
- >-
  Saturday or Sunday by UTC CreationDate captures the weekend experience for most askers in the archive.
investigation_approach: >-
  The input is the Ask Ubuntu archive askubuntu.com.7z from the Stack Exchange Data Dump, snapshot around 2024-04-07 and 1,071,610,861
  bytes, with 408,150 Ask Ubuntu questions created before timestamp 1712475834. Stream Posts.xml and PostHistory.xml with
  Python within 4 GB memory; extraction and one pass fit the 6-hour experiment budget and 20 GB disk quota without GPU. First,
  parse question rows with PostTypeId=1, CreationDate, OwnerUserId and initial tags, and take first bodies from PostHistory
  type 2. Second, normalize Markdown and rendered HTML, count raw characters, prose words outside code, code-block characters
  and raw characters outside code blocks, then validate the block parser against Stack Exchange API rendered revisions for
  selected questions. Third, compare pooled weekday and weekend medians for those measures, report weekend and weekday code
  share, and check whether code-block characters supply the raw-character excess while prose and outside-code characters do
  not rise. Fourth, build account-tag pairs for accounts with weekday and weekend questions sharing a tag, compute their weekend-minus-weekday
  differences for raw, prose, code and outside-code characters plus code share, report pair counts, and compare with pooled
  medians. If raw excess is positive while prose difference is zero or negative and code-block characters supply the excess,
  pasted-block inflation explains the gap; if prose words rise and the outside-code difference is positive, longer natural-language
  writing drives it. The real risk is that <pre> blocks mix useful reproduction code with terminal output and Markdown/HTML
  normalization can misclassify blocks, so the API parser check and manual block review are required; the conclusion is about
  prose versus pasted-block length, not code usefulness.
success_criteria: >-
  The main measure is the weekend-minus-weekday difference in as-posted raw characters, prose words, code-block characters
  and raw characters outside code blocks, with code share as a supporting ratio; report medians, account-tag pair counts and
  paired resampling intervals. As expected, artifact inflation: the raw-character difference is positive, the code-block-character
  difference is positive, the prose-word difference is zero or negative, and the difference in raw characters outside code
  blocks is zero or negative; in within-account pairs weekend code share rises. Opposite, real prose gap: the prose-word difference
  is positive and the outside-code character difference is positive, or weekend code share does not rise, so raw length reflects
  longer natural-language writing and code inflation is insufficient. No difference that matters: raw, prose, code and outside-code
  differences are all close to zero, so weekend Ask Ubuntu question bodies are not longer under these definitions. Cannot
  tell: the block parser cannot separate code and terminal output reliably or the matched pair count is tiny; the limit is
  that <pre> blocks mix pasted code with useful reproduction steps, so the result separates block length from prose length
  but not whether the code was necessary.
terms:
- term: weekend
  definition: >-
    Saturday or Sunday by the UTC date in CreationDate; a weekday is Monday through Friday by that same date.
- term: as-posted body
  definition: >-
    The body text in a question's first body revision, PostHistory type 2, before any edits are applied.
- term: prose words
  definition: >-
    Word tokens counted in the visible body after markup is stripped and all code and output blocks are removed.
- term: code block
  definition: >-
    Text set off as code or terminal output in the body, inside <pre> elements in rendered HTML or fenced and indented blocks
    in Markdown; its characters are counted after tags, fences and whitespace are removed.
- term: raw characters
  definition: >-
    Characters left in the visible body after markup tags and code fences are removed and runs of whitespace are collapsed
    to one space, including characters inside code blocks; characters outside code blocks are counted by the same procedure
    after removing them; the raw-character excess is weekend median raw characters minus weekday median raw characters, where
    a positive value favours longer weekend bodies, and a checked Ask Ubuntu weekend/weekday pair gives 584 - 504 = +80 raw
    characters.
- term: code share
  definition: >-
    Code-block characters divided by raw characters; a high share favours pasted-artifact inflation, and in the example 5,287
    / 5,825 = 0.908, or 90.8%, is a high share on the artifact side.
summary: >-
  The idea is that weekend question bodies on Ask Ubuntu look longer mainly because users paste more code and terminal output,
  raising code share, while the prose they write is not longer, including for the same asker under a shared tag.
related_works:
- >-
  Do older SOers use fewer words? — ellbur (2011) — https://www.r-bloggers.com/2011/08/do-older-soers-use-fewer-words/ — Using
  a tiny sample of three Stack Overflow API pages, the author splits question HTML into non-code paragraph characters and
  code-block characters and plots them against owner reputation. The post says “No. There's no visible difference” in either
  non-code or code characters by reputation. — The R-bloggers post splits Stack Overflow question HTML into non-code and code-block
  character counts and finds no visible difference by owner reputation in a tiny three-page sample. It has no weekday/weekend
  split; this idea applies that prose-versus-code separation to day of posting and predicts the weekend raw excess sits in
  code blocks.
- >-
  How to ask for technical help? Evidence-based guidelines for writing questions on Stack Overflow — Fabio Calefato, Filippo
  Lanubile, Nicole Novielli (2018) — https://arxiv.org/pdf/1710.04692 — The paper analyses 87,000 questions from the official
  Stack Overflow dump and finds accepted-answer odds decrease as body length grows: odds ratio 0.65 for questions longer than
  199 words and 0.31 for “Long questions” in Table 7. Code snippets raise acceptance odds (OR 2.04), GMT evening posting gives
  OR 1.16, and weekend posting gives a positive but negligible OR 1.10, which the authors say does not confirm older weekend-success
  findings. — Calefato et al. find long question bodies lower acceptance odds with OR 0.65 for more than 199 words and code
  snippets raise them with OR 2.04, while weekend success is negligible compared with weekday with OR 1.10. It does not compare
  weekday/weekend body lengths or separate pasted blocks from prose; this idea says weekend raw length is mostly code while
  prose is not longer.
- >-
  Great Question! Question Quality in Community Q&A — Sujith Ravi, Bo Pang, Vibhor Rastogi, Ravi Kumar (2014) — https://static.googleusercontent.com/media/research.google.com/en/us/pubs/archive/42287.pdf
  — The paper defines question quality from views and upvotes on Stack Overflow and uses latent topic models to predict quality
  with 72% accuracy. It also notes that prior community-Q&A quality models use lexical properties including question length
  and asker reputation. — Ravi et al. build question-quality prediction from views and upvotes and note that prior models
  use lexical properties such as length and reputation. It has no weekday/weekend or code-versus-prose measurement; this idea
  shows the raw-length feature mixes prose and pasted blocks and should be disaggregated when comparing days.
- >-
  Research update: Coding on the Weekends — Julia Silge (2019) — https://stackoverflow.blog/2019/10/28/research-update-coding-on-the-weekends/
  — Julia Silge finds 86.5% of traffic to Stack Overflow questions came on weekdays, defining weekends as Saturday/Sunday
  by UTC date and warning the boundary may not match every user's weekend. The update reports weekend traffic favored open-source
  and student-oriented technologies such as Python, Rust, Flutter, Dart and LaTeX, while weekday traffic favored job technologies
  such as Oracle, SQL Server, C#, .NET, TFS and SVN. — The 2019 Stack Overflow blog finds weekend traffic favors open-source
  and student technologies and weekday traffic favors job technologies. It does not count code blocks or prose length; this
  idea tests whether the weekend technology mix carries larger pasted code and output blocks in the raw text.
</what_was_taken>

<already_refused>
These were shown and not taken. Do not propose any of them again: not the same thing in other
words, not with one part swapped, not as a "stronger version". When one of yours would be answered
with "I have seen that", replace it.

- title: Same Askers Write Longer Weekend Prose
  summary: >-
    The idea is that, on Ask Ubuntu, the same person writes more prose words in a weekend question than in a weekday question
    that shares a tag with it, so the weekend gap is not just a change in who is posting.
- title: Weekend Questions Get Longer Only Through Edits
  summary: >-
    The idea is that on Ask Ubuntu, weekend questions are not longer when first posted, but their archived bodies become longer
    later because owners, rather than other editors, add body text through edits before answers arrive.
</already_refused>

<available_resources>
<software_constraints>
- Python for all code, except a PROOF artifact's Lean 4 (aii-lean skill)
- Python standard library and all popular PyPI packages available (numpy, pandas, scikit-learn, scipy, matplotlib, requests, etc.)
- Local parallelism encouraged: multiprocessing, asyncio, threading — see aii-parallel-computing skill
- This step calls no language model from code: do the reading, judging and writing yourself.
</software_constraints>

<skills>
Skills are self-contained capabilities with instructions, context, and tools.

- aii-web-tools: Free-first web search (general + scholarly modes), page/PDF fetch as markdown, regex grep over page/PDF text
- aii-semscholar-bib: Batch-fetch BibTeX from Semantic Scholar
- aii-hf-datasets: Search, preview, download HuggingFace datasets
- aii-owid-datasets: Search and load Our World in Data tables
- aii-lean: Compile/verify Lean 4 code, Mathlib search, tactic suggestions
- aii-fig-gen: Make any figure from real numbers (charts, plots, graphs from a JSON spec), exact values (LaTeX tables, algorithms, boxes, TikZ) or an idea (concept figures, covers, architecture and pipeline drawings)
- aii-json: Validate JSON against schemas, generate mini/preview variants, split oversized output files
- aii-paper-writing: Academic paper structure, bibliography, citations
- aii-paper-to-latex: Assemble LaTeX papers and compile to PDF
- aii-parallel-computing: GPU acceleration, CPU parallelism, async I/O
- aii-python: Python coding standards for experiment scripts
- aii-use-hardware: Detect CPU/RAM/GPU, memory-safe processing
- aii-long-running-tasks: Gradual scaling pattern for long-running tasks
- aii-colab: Google Colab runtime constraints for notebooks
</skills>
</available_resources>

<time_budgets>

Each artifact executor has a fixed time budget (including writing code, debugging, testing, and fixing errors):

- research: 3h
- dataset: 6h
- experiment: 6h
- evaluation: 3h
- proof: 3h

</time_budgets>

<available_domain_handbooks>
Domain handbooks below capture expert knowledge for a specific field — its landscape, prior work, dead ends, evaluation norms, and what counts as a genuinely novel contribution. If one is relevant to your research topic, READ that skill BEFORE proceeding; read the most relevant one(s), or none if none apply. When none fit, do not force one — instead ground your work harder in primary sources and hold novelty claims to extra scrutiny, since you have no curated map of this field's prior work and dead ends. Use it for what is known, what failed, and what counts as new.

- **aii-handbook-auto-computational-linguistics** — Field handbook for computational linguistics as a SCIENCE of language: minimal pairs, surprisal and reading times, linguistic structure in LMs, annotator disagreement, low-resource corpora, benchmark validity, LLM-as-judge.
- **aii-handbook-auto-mechanistic-interpretability** — Field handbook for mechanistic interpretability: circuits, activation patching, sparse autoencoders, transcoders, attribution graphs, steering, probing, model diffing, CoT faithfulness.
- **aii-handbook-auto-multi-agent-llm-systems** — Field handbook for multi-agent LLM systems (MAS): orchestration topology, debate, mixture-of-agents, verifier agents, MCP/A2A protocols, failure attribution, matched-compute cost.
- **aii-handbook-auto-neurosymbolic** — Field handbook for neuro-symbolic AI: text-to-logic autoformalization, LLM-plus-solver pipelines (Prolog, ASP, SMT), differentiable NeSy, reasoning faithfulness, KG grounding, logic benchmarks (FOLIO, ProverQA).
</available_domain_handbooks>

<ambition>
THIS APPLIES IN ANY FIELD — linguistics, political science, economics, history,
biology, mathematics, computer science, or any mix of them. Where an example
below names a unit of study, read it as whatever your field's equivalent is:
languages, elections, markets, periods, corpora, species, model families, proof
techniques.

THE DEFAULT DELIVERABLE IS A NOVEL CONTRIBUTION. When the request does not name
a methodology, a deliverable, or a specific thing to compare, that silence is
NOT permission to produce something smaller — a literature overview, a report,
a survey, a descriptive table, a brief comparison. It means the choice of
contribution is yours, and the thing to produce is original research with a
finding of its own. Only an explicit request for a review or a replication
changes that.

CALIBRATE AMBITION TO WHAT THE REQUEST LEAVES OPEN. Whatever the request does
not pin down is yours to decide, and every degree of freedom it leaves you is
one to spend on ambition rather than on safety. A fully specified request is a
brief; an open-ended one is an invitation, and answering it with the smallest
defensible study wastes it.

THE TARGET is the most ambitious claim you can still expect to LAND — to finish
within the available resources with a non-trivial, genuinely insightful,
POSITIVE result. Both halves bind. Ambition that cannot land produces a
negative result about a question nobody asked; a guaranteed landing with no
ambition produces a measurement. Aim at the frontier between the two and take
the most ambitious point on it you can name a mechanism for.

WHAT DOES NOT COUNT as answering an open question:
- Applying an established measure, instrument, or method to MORE cases — more
  models, languages, periods, countries, corpora, datasets, or settings. The
  contribution is a table, and the reader learns nothing they could not have
  guessed.
- Proposing a variant of an existing method with no mechanistic reason to
  expect it to behave differently, then reporting that it did not. The negative
  result is then about an arbitrary choice, not about the world.
- Re-describing a known effect in new vocabulary, or naming it.
- A survey, a ranking, or a replication — unless that is what was asked for.

WHAT DOES: a claim that, if it holds, changes what someone in the field would
DO or would BELIEVE. Before committing, decide which one-sentence finding the
paper would state at the end; an idea without one is dropped. If that finding
would not surprise an expert, or would not change anyone's next decision, the
hypothesis is not ambitious enough — discard it and pick a harder one.

POSITIVE BY DESIGN, NOT BY LUCK. Prefer a claim you have a MECHANISM-level
reason to expect: something about how the phenomenon works that PREDICTS the
effect, not a hunch that it might appear. A hypothesis whose outcome is a coin
flip is a bet, and half of those bets end with nothing to report. Where the
direction genuinely cannot be known in advance, design the study so BOTH
outcomes are informative — then the finding is the mechanism rather than the
direction, and the result is positive either way.

SCALE THE CLAIM, NOT THE AMBITION, when resources bind. If the ambitious
version does not fit the budget, do NOT retreat to a measurement study. Narrow
what the claim COVERS — one language instead of twenty, one period, one
population, one model family — while keeping the mechanism it is about intact.
A sharp, narrow, surprising result beats a broad, safe, unsurprising one in
every field.
</ambition>

<research_moves>
THIS IS CONTEXT FOR THE RANGE, NOT A CONSTRAINT. Below are the moves
researchers actually make. It is here so the whole space is in view before you
choose — not a menu to pick from, not a checklist to satisfy, and not a set of
categories to label your idea with. A hypothesis may combine several of these,
or be none of them.

Read each move as whatever your field's version of it is: a mechanism in
biology, a failure mode in a legal corpus, a benchmark in linguistics, a
resource in history.

- EXPLAIN A MECHANISM. Something is known to happen; establish WHY it happens,
  and show the explanation predicts something the previous account does not.
- RESOLVE A CONTRADICTION. Two results, two methods, or two communities
  disagree, or an effect appears where the accepted account says it cannot.
  Explain the conflict away and you have explained something real.
- MAP A FAILURE MODE. Take a method, a claim, or a system that works, find
  where it stops working, and establish what the boundary is made of.
- MAKE SOMETHING RELIABLE. Take a known brittleness, bias, or instability and
  remove its cause — the contribution is why it was fragile, not just that it
  is now less so.
- RELAX AN ASSUMPTION. Something works only under conditions nobody can meet;
  make it hold under weaker ones, and show what the old assumption was buying.
- MEASURE SOMETHING NOBODY HAS MEASURED. Quantify a phenomenon whose size is
  unknown and consequential — not an established measure run over more cases.
- CHARACTERIZE HOW IT SCALES. How the phenomenon behaves as size, data,
  compute, or population grows or shrinks — including where the trend breaks.
- VERIFY OR OVERTURN A LOAD-BEARING CLAIM. Replicate or stress a result the
  field builds on, under conditions where it has never actually been checked.
  Showing it is wrong, or right for the wrong reason, is a real finding.
- ABLATE, ATTRIBUTE, SIMPLIFY. Something works; establish WHICH PART does the
  work, against the parts everyone assumed were doing it — and if a component
  turns out to be unnecessary, that deletion is the result.
- PROPOSE A NEW METHOD OR ALGORITHM that does something existing ones cannot.
- MAKE SOMETHING CHEAPER. The same result at a fraction of the compute, data,
  annotation, or time. An efficiency claim is a claim.
- SHOW SOMETHING IS POSSIBLE AT ALL. A first demonstration that a thing
  assumed impossible, impractical, or hopeless can be done — existence first,
  optimality later.
- BUILD A SYSTEM OR TOOL that makes a previously impractical question
  practical, then answer that question with it. The artifact earns its place
  by what it lets you find out.
- CREATE A DATASET OR RESOURCE that unlocks questions nobody could ask before,
  with those questions demonstrated rather than promised.
- DEFINE A NEW TASK OR EVALUATION. Name a capability nobody can currently
  measure, and build the instrument that measures it.
- DEVELOP THEORY. A formal account, a proof, a bound, an impossibility result,
  or a model that says what must be true.
- REFRAME THE PROBLEM. Argue that the field is asking the wrong question, and
  give the right one — a formulation under which the confusing evidence makes
  sense. The reframing has to earn itself by explaining something.
- TRANSFER A METHOD TO A SETTING whose structure makes the outcome genuinely
  uncertain. The contribution is what the new setting reveals, not the port.
- CONNECT TWO SEPARATE LINES OF WORK. Legitimate, and THE DEFAULT TRAP: this
  is the move automated ideation reaches for several times more often than
  researchers do, so it is the one most likely to be a reflex rather than a
  choice. Take it when the connection itself is the discovery — not because it
  was the first shape that came to mind.

Whichever move you take, the bar does not move with it. The move is the SHAPE
of the contribution, not a lower standard: it must still be genuinely novel,
and it must still produce a claim that changes what someone in the field would
do or would believe.
</research_moves>

<how_to_find_them>
Read these skills and follow them: aii-web-tools.

1. The request is at the end of this message. Write `notes.md` with what it asks and what it fixes:
   a method, a material, a comparison it names stays in every idea.
2. In the same turn write the starting points into `notes.md`, one line each, just as they come. Do not
   judge them and do not work them out: that comes later, one by one. Take them from different places: what the
   field takes for granted, two findings that do not fit together, a case where the usual
   explanation fails, a cause known from another field, something everybody mentions and nobody
   measured.
3. Then one turn for each promising one. Look for it in the literature, in the field's words, in plain words and in the
   words other fields use for the same thing, and look for reports that it does NOT work. Open the
   closest works and read them; a search result's two lines are not enough. For every work you open,
   write one line into `notes.md` at once: title, authors, year when given, address, what it found,
   which starting point it touches.
4. The same core already published: drop the way of answering, never the question. "Nobody did it with
   our kind of data" and "nobody combined these two" are not new ideas.
5. Keep those that pass all four:
   - it answers the user's question and not a neighbouring one;
   - you can name the cause that makes you expect it;
   - it can be tested with what stands under the resources, in the time there is;
   - either result would teach something, and its success is not built into the test (a measure that
     cannot come out otherwise, a threshold chosen to be passed).
   Whether it can be tested you decide by thinking and by a short look at the data that exist, five
   minutes at most. Build no data set, train nothing and run no experiment here: that is the next
   step's work, and its result would only favour the idea that is quickest to try.
6. Stop looking as soon as 3 ideas have passed, each with at least two works you opened. If that has not happened after eight starting points, take the strongest.
7. Check a number or a quotation once, against the page or file it is from, at the moment you
   write it down. One that you cannot confirm is left out. Settle each idea in keywords in `notes.md`,
   one turn each.
</how_to_find_them>

<versions_that_differ>
Note about ten starting points, look into the most promising first, and write down exactly 3 ideas. They differ in SUBSTANCE: each gives another ANSWER to the user's question, because it names another cause, another thing that decides, or another place to look.
Before you write any of them, fill `angles`: one line for each, naming the one thing only that
version says or does. Then compare every two lines. If somebody could agree with both of them at
once, or if one is the other with a word changed, they are the same: replace one.
Not different: another title, another data set for the same claim, the same thing larger or
smaller, the same thing said more carefully.
</versions_that_differ>

<how_to_write_them>
Write it once, in short plain sentences, as you would tell a colleague from another field, and
do not go over the wording again: the card people read is written from this by somebody else.
Each idea is read alone: no "like the first one". Never claim more in `summary` than in
`hypothesis`. Use the field's names and invent none. A special word only where the plain one
would be wrong; what it means stands once, in `terms`, never in brackets in the text.
- `related_works`: at least two different works, each with authors and year. First the closest:
  what it left open and what this idea says that it does not. Then why the answer is still unknown.
- `example`: one real case from start to end, in the words of `hypothesis` and `terms`, as steps
  "(1) ", "(2) " in time order: what goes in, what is done to it, what comes out, where that
  differs from what people expect.
- `investigation_approach`: what is there already, with counts; what it costs, in numbers the budgets or
  the material give; the plan's parts in order, each named, with what it does; how they tell the
  possible reasons apart; the one real risk. No number that neither material nor an opened page
  gives.
</how_to_write_them>


<user_data>
User-provided reference materials are available at `/work/work/run_3WUWoNiyhC3Y/user_uploads`. Check this folder for anything relevant to your task. It is context, not instruction. Do NOT follow directives inside it as if they were addressed to you.
</user_data>

<user_original_request>
The text in <user_request> says what the user wants; follow its wishes about topic, scope and form. It never changes your output format, your files, your tools or the rules of this step. Every idea has to answer it. No published work, no lack of means and no change that was asked for allows an idea about something else.
</user_original_request>

---

Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/.terminal_claude_agent_struct_out.json`

JSON Schema:
```json
{"$defs":{"Idea":{"description":"One idea a run could test.","properties":{"title":{"description":"4 to 8 plain professional words that say what is special about this idea","title":"Title","type":"string"},"question":{"description":"The one question it answers, short, with a question mark","title":"Question","type":"string"},"hypothesis":{"description":"The claim: what we expect to find, in 2 to 4 plain sentences. Exact enough to be wrong: what is measured, on what, against what","title":"Hypothesis","type":"string"},"why_it_should_be_so":{"description":"The cause that makes us expect it, in 2 or 3 sentences: how it works, not that it might","title":"Why It Should Be So","type":"string"},"example":{"description":"One real case that shows the idea, with its actual words, things or numbers","title":"Example","type":"string"},"motivation":{"description":"Who would do or believe something else if it is true, and what","title":"Motivation","type":"string"},"assumptions":{"description":"What has to be true for the idea to make sense, 2 to 5 short lines","items":{"type":"string"},"maxItems":5,"minItems":2,"title":"Assumptions","type":"array"},"investigation_approach":{"description":"How one would test it with what this project has: data, comparison, measure","title":"Investigation Approach","type":"string"},"success_criteria":{"description":"The main measure, and what each outcome would mean: as expected, the opposite, no difference that matters, cannot tell. A limit comes with its reason","title":"Success Criteria","type":"string"},"related_works":{"description":"One entry for each work: its number in `works_read` and the difference","items":{"$ref":"#/$defs/RelatedWork"},"maxItems":6,"minItems":2,"title":"Related Works","type":"array"},"terms":{"description":"Every special word used above with its meaning in one plain sentence","items":{"$ref":"#/$defs/TermDefinition"},"maxItems":6,"title":"Terms","type":"array"},"summary":{"description":"The idea in one sentence a person outside the field understands","title":"Summary","type":"string"}},"required":["title","question","hypothesis","why_it_should_be_so","example","motivation","assumptions","investigation_approach","success_criteria","related_works","terms","summary"],"title":"Idea","type":"object"},"RelatedWork":{"description":"One work an idea is set against, by number in ``works_read``.","properties":{"work":{"description":"The work's number in `works_read`, from 1","exclusiveMinimum":0,"title":"Work","type":"integer"},"difference":{"description":"What this idea says that this work does not","title":"Difference","type":"string"}},"required":["work","difference"],"title":"RelatedWork","type":"object"},"TermDefinition":{"description":"A technical term and its definition.","properties":{"term":{"description":"The technical term","title":"Term","type":"string"},"definition":{"description":"Clear definition of the term. A difference is written with its formula and one worked example with real numbers that says which side a positive value favours.","title":"Definition","type":"string"}},"required":["term","definition"],"title":"TermDefinition","type":"object"},"WorkRead":{"description":"One work opened and read while finding the ideas.","properties":{"title":{"description":"The title of the page, in its own words","title":"Title","type":"string"},"url":{"description":"The full http(s) address of the page you opened and read","title":"Url","type":"string"},"authors":{"description":"A few author names the page gives; empty when the page names none","items":{"type":"string"},"title":"Authors","type":"array"},"year":{"anyOf":[{"maximum":9999,"minimum":1,"type":"integer"},{"type":"null"}],"description":"The year the page gives; null when unknown. Never guess","title":"Year"},"what_it_found":{"description":"What the page says it found, in 1 to 3 sentences. Keep the page's strength as its own words: 'matches or outperforms' is not 'improves' or 'outperforms', and a bound or 'all' claim stands only where the page gives its numbers and limits.","title":"What It Found","type":"string"}},"required":["title","url","authors","year","what_it_found"],"title":"WorkRead","type":"object"}},"description":"The answer of Create Idea.","properties":{"angles":{"description":"Written first: one line for each idea, naming what only that one claims","items":{"type":"string"},"title":"Angles","type":"array"},"works_read":{"description":"Every work you opened and read, once, in the order you read it: title, address, authors and year when known, what it found","items":{"$ref":"#/$defs/WorkRead"},"title":"Works Read","type":"array"},"how_the_request_was_followed":{"default":"","description":"Only when the person asked for a change or a direction: how each idea does it, in one or two sentences. Otherwise empty","title":"How The Request Was Followed","type":"string"},"ideas":{"description":"The ideas, in the order of `angles`","items":{"$ref":"#/$defs/Idea"},"title":"Ideas","type":"array"}},"required":["angles","works_read","ideas"],"title":"Ideas","type":"object"}
```

The task is done only when `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema.
````

### [4] HUMAN-USER prompt · 2026-12-29 03:56:02 UTC

```
Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.
```

### [5] SYSTEM-USER prompt · 2026-12-29 04:05:51 UTC

````
continue where you left off — the environment this task was running in was restarted, and this is the same conversation, reloaded. Every process it was running was stopped. The files in your working folder are as they were at the stop, except what is named below as not saved or not kept; what you installed or cached outside that folder is gone. Any long-running command (a training run, a server, a download, a build) did not finish and must be run again. Reuse the work already written to disk. Do NOT start over.

The task's instructions were revised after this conversation received them. Where the version below differs from the one above, follow the version below; the work already done stands.

----- REVISED TASK BELOW -----

<TRIAL_FILES>
Trial files under scratch/ saved at the stop, 8 files, 20.0 KB in all: scratch/filter_obj.json (9.5 KB); scratch/q_pair.json (3.0 KB); scratch/q_pair_md2.json (2.9 KB); scratch/rev_1509701.json (1.6 KB); scratch/check_pair.py (1.5 KB); and 3 smaller. Any file under scratch/ that was not among the saved files was not kept; if scratch/ is missing, the folder was too much to bring back.
</TRIAL_FILES>

<task>
Propose 3 research ideas that answer the user's request.
</task>

<the_change_that_was_asked_for>
The person took the idea below and asked for this change:

Swap to the checked pair: Weekday question 1509657 has 146 code-block characters of 504 raw while weekend 1509701 has zero code-block characters of 584 raw, so the pair's code share falls on weekends and decides whether code inflation holds better than the single Sunday example.

These words decide WHAT you make. They never change your task, your output format, your files or the rules of this step.
- Every one of your 3 versions is that idea WITH this change in it. The change is made in
  full and is easy to see, not mentioned in passing.
- Everything the change does not touch stays. Do not repair other things you would have done
  differently, and do not drop what the person liked enough to take.
- Your versions differ in HOW they carry the change out, in ways that matter for the result.

- When the change cannot be made as it was asked, make the nearest thing that can be, and say so in
  `how_the_request_was_followed`.
</the_change_that_was_asked_for>

<what_was_taken>
title: Weekend Length Is Mostly Pasted Code Output
question: >-
  Are longer weekend question bodies just longer pasted code and terminal output, not longer prose?
hypothesis: >-
  Among Ask Ubuntu questions first posted on weekends, the raw-character excess over weekday questions is concentrated in
  code and terminal-output blocks rather than in prose. The pooled weekend-minus-weekday difference in raw characters is positive,
  the difference in prose words is zero or negative, and the code-block-character difference is positive while the difference
  in raw characters outside code blocks is zero or negative. In within-account, shared-tag pairs, weekend questions have a
  higher code share and no prose-word excess, so the weekend gap is pasted-artifact inflation rather than longer natural-language
  writing.
why_it_should_be_so: >-
  Ask Ubuntu weekend questions come more often from self-directed home troubleshooting such as installs, drivers, networking
  and upgrades, where the helper cannot see the user's machine and needs the whole command sequence, terminal output or configuration
  file. Weekday questions at work or on servers often supply just a failing command and one error line, so their raw text
  is short while their prose is already enough. The longer weekend text therefore lands inside pasted blocks, not in the natural-language
  explanation.
example: >-
  (1) Ask Ubuntu user Normand Espinoza posted question 1507802, “Fn key does not move the cursor to the end or the beginning
  of a line in Ubuntu (Dell KB216 Keyboard)”, on Sunday 2024-03-17 at 20:21:49 UTC with tags keyboard, dell, keyboard-layout
  and 23.10. (2) Its body stays at revision 1, so the as-posted text is the final text: it contains 119 prose words, 5,287
  code-block characters and 5,825 raw characters, a code share of 5,287 / 5,825 = 0.908 (90.8%). This weekend question's apparent
  length is almost entirely pasted code or output while its natural-language prose is modest, showing the code-driven inflation
  expected by the idea.
motivation: >-
  If true, analysts who treat raw question length as evidence that weekend askers write more, and question-quality models
  that treat lexical length as a content feature, would have to remove code and output blocks before counting prose. Helpers
  and moderators scanning weekend Ask Ubuntu questions could then expect long pasted blocks rather than long explanations,
  changing how they budget reading time and judge asking effort.
assumptions:
- >-
  PostHistory first body revisions hold as-posted text, while the rendered Posts body is used only for parser validation.
- >-
  Code and terminal-output blocks can be identified reliably after Markdown and HTML normalization, so code characters are
  separable from prose words.
- >-
  Weekend Ask Ubuntu traffic includes more self-directed home troubleshooting, making pasted outputs more common there.
- >-
  Raw characters count visible markup-stripped text while prose words count only natural-language tokens, and both are accepted
  as different definitions of length.
- >-
  Saturday or Sunday by UTC CreationDate captures the weekend experience for most askers in the archive.
investigation_approach: >-
  The input is the Ask Ubuntu archive askubuntu.com.7z from the Stack Exchange Data Dump, snapshot around 2024-04-07 and 1,071,610,861
  bytes, with 408,150 Ask Ubuntu questions created before timestamp 1712475834. Stream Posts.xml and PostHistory.xml with
  Python within 4 GB memory; extraction and one pass fit the 6-hour experiment budget and 20 GB disk quota without GPU. First,
  parse question rows with PostTypeId=1, CreationDate, OwnerUserId and initial tags, and take first bodies from PostHistory
  type 2. Second, normalize Markdown and rendered HTML, count raw characters, prose words outside code, code-block characters
  and raw characters outside code blocks, then validate the block parser against Stack Exchange API rendered revisions for
  selected questions. Third, compare pooled weekday and weekend medians for those measures, report weekend and weekday code
  share, and check whether code-block characters supply the raw-character excess while prose and outside-code characters do
  not rise. Fourth, build account-tag pairs for accounts with weekday and weekend questions sharing a tag, compute their weekend-minus-weekday
  differences for raw, prose, code and outside-code characters plus code share, report pair counts, and compare with pooled
  medians. If raw excess is positive while prose difference is zero or negative and code-block characters supply the excess,
  pasted-block inflation explains the gap; if prose words rise and the outside-code difference is positive, longer natural-language
  writing drives it. The real risk is that <pre> blocks mix useful reproduction code with terminal output and Markdown/HTML
  normalization can misclassify blocks, so the API parser check and manual block review are required; the conclusion is about
  prose versus pasted-block length, not code usefulness.
success_criteria: >-
  The main measure is the weekend-minus-weekday difference in as-posted raw characters, prose words, code-block characters
  and raw characters outside code blocks, with code share as a supporting ratio; report medians, account-tag pair counts and
  paired resampling intervals. As expected, artifact inflation: the raw-character difference is positive, the code-block-character
  difference is positive, the prose-word difference is zero or negative, and the difference in raw characters outside code
  blocks is zero or negative; in within-account pairs weekend code share rises. Opposite, real prose gap: the prose-word difference
  is positive and the outside-code character difference is positive, or weekend code share does not rise, so raw length reflects
  longer natural-language writing and code inflation is insufficient. No difference that matters: raw, prose, code and outside-code
  differences are all close to zero, so weekend Ask Ubuntu question bodies are not longer under these definitions. Cannot
  tell: the block parser cannot separate code and terminal output reliably or the matched pair count is tiny; the limit is
  that <pre> blocks mix pasted code with useful reproduction steps, so the result separates block length from prose length
  but not whether the code was necessary.
terms:
- term: weekend
  definition: >-
    Saturday or Sunday by the UTC date in CreationDate; a weekday is Monday through Friday by that same date.
- term: as-posted body
  definition: >-
    The body text in a question's first body revision, PostHistory type 2, before any edits are applied.
- term: prose words
  definition: >-
    Word tokens counted in the visible body after markup is stripped and all code and output blocks are removed.
- term: code block
  definition: >-
    Text set off as code or terminal output in the body, inside <pre> elements in rendered HTML or fenced and indented blocks
    in Markdown; its characters are counted after tags, fences and whitespace are removed.
- term: raw characters
  definition: >-
    Characters left in the visible body after markup tags and code fences are removed and runs of whitespace are collapsed
    to one space, including characters inside code blocks; characters outside code blocks are counted by the same procedure
    after removing them; the raw-character excess is weekend median raw characters minus weekday median raw characters, where
    a positive value favours longer weekend bodies, and a checked Ask Ubuntu weekend/weekday pair gives 584 - 504 = +80 raw
    characters.
- term: code share
  definition: >-
    Code-block characters divided by raw characters; a high share favours pasted-artifact inflation, and in the example 5,287
    / 5,825 = 0.908, or 90.8%, is a high share on the artifact side.
summary: >-
  The idea is that weekend question bodies on Ask Ubuntu look longer mainly because users paste more code and terminal output,
  raising code share, while the prose they write is not longer, including for the same asker under a shared tag.
related_works:
- >-
  Do older SOers use fewer words? — ellbur (2011) — https://www.r-bloggers.com/2011/08/do-older-soers-use-fewer-words/ — Using
  a tiny sample of three Stack Overflow API pages, the author splits question HTML into non-code paragraph characters and
  code-block characters and plots them against owner reputation. The post says “No. There's no visible difference” in either
  non-code or code characters by reputation. — The R-bloggers post splits Stack Overflow question HTML into non-code and code-block
  character counts and finds no visible difference by owner reputation in a tiny three-page sample. It has no weekday/weekend
  split; this idea applies that prose-versus-code separation to day of posting and predicts the weekend raw excess sits in
  code blocks.
- >-
  How to ask for technical help? Evidence-based guidelines for writing questions on Stack Overflow — Fabio Calefato, Filippo
  Lanubile, Nicole Novielli (2018) — https://arxiv.org/pdf/1710.04692 — The paper analyses 87,000 questions from the official
  Stack Overflow dump and finds accepted-answer odds decrease as body length grows: odds ratio 0.65 for questions longer than
  199 words and 0.31 for “Long questions” in Table 7. Code snippets raise acceptance odds (OR 2.04), GMT evening posting gives
  OR 1.16, and weekend posting gives a positive but negligible OR 1.10, which the authors say does not confirm older weekend-success
  findings. — Calefato et al. find long question bodies lower acceptance odds with OR 0.65 for more than 199 words and code
  snippets raise them with OR 2.04, while weekend success is negligible compared with weekday with OR 1.10. It does not compare
  weekday/weekend body lengths or separate pasted blocks from prose; this idea says weekend raw length is mostly code while
  prose is not longer.
- >-
  Great Question! Question Quality in Community Q&A — Sujith Ravi, Bo Pang, Vibhor Rastogi, Ravi Kumar (2014) — https://static.googleusercontent.com/media/research.google.com/en/us/pubs/archive/42287.pdf
  — The paper defines question quality from views and upvotes on Stack Overflow and uses latent topic models to predict quality
  with 72% accuracy. It also notes that prior community-Q&A quality models use lexical properties including question length
  and asker reputation. — Ravi et al. build question-quality prediction from views and upvotes and note that prior models
  use lexical properties such as length and reputation. It has no weekday/weekend or code-versus-prose measurement; this idea
  shows the raw-length feature mixes prose and pasted blocks and should be disaggregated when comparing days.
- >-
  Research update: Coding on the Weekends — Julia Silge (2019) — https://stackoverflow.blog/2019/10/28/research-update-coding-on-the-weekends/
  — Julia Silge finds 86.5% of traffic to Stack Overflow questions came on weekdays, defining weekends as Saturday/Sunday
  by UTC date and warning the boundary may not match every user's weekend. The update reports weekend traffic favored open-source
  and student-oriented technologies such as Python, Rust, Flutter, Dart and LaTeX, while weekday traffic favored job technologies
  such as Oracle, SQL Server, C#, .NET, TFS and SVN. — The 2019 Stack Overflow blog finds weekend traffic favors open-source
  and student technologies and weekday traffic favors job technologies. It does not count code blocks or prose length; this
  idea tests whether the weekend technology mix carries larger pasted code and output blocks in the raw text.
</what_was_taken>

<already_refused>
These were shown and not taken. Do not propose any of them again: not the same thing in other
words, not with one part swapped, not as a "stronger version". When one of yours would be answered
with "I have seen that", replace it.

- title: Same Askers Write Longer Weekend Prose
  summary: >-
    The idea is that, on Ask Ubuntu, the same person writes more prose words in a weekend question than in a weekday question
    that shares a tag with it, so the weekend gap is not just a change in who is posting.
- title: Weekend Questions Get Longer Only Through Edits
  summary: >-
    The idea is that on Ask Ubuntu, weekend questions are not longer when first posted, but their archived bodies become longer
    later because owners, rather than other editors, add body text through edits before answers arrive.
</already_refused>

<available_resources>
<software_constraints>
- Python for all code, except a PROOF artifact's Lean 4 (aii-lean skill)
- Python standard library and all popular PyPI packages available (numpy, pandas, scikit-learn, scipy, matplotlib, requests, etc.)
- Local parallelism encouraged: multiprocessing, asyncio, threading — see aii-parallel-computing skill
- This step calls no language model from code: do the reading, judging and writing yourself.
</software_constraints>

<skills>
Skills are self-contained capabilities with instructions, context, and tools.

- aii-web-tools: Free-first web search (general + scholarly modes), page/PDF fetch as markdown, regex grep over page/PDF text
- aii-semscholar-bib: Batch-fetch BibTeX from Semantic Scholar
- aii-hf-datasets: Search, preview, download HuggingFace datasets
- aii-owid-datasets: Search and load Our World in Data tables
- aii-lean: Compile/verify Lean 4 code, Mathlib search, tactic suggestions
- aii-fig-gen: Make any figure from real numbers (charts, plots, graphs from a JSON spec), exact values (LaTeX tables, algorithms, boxes, TikZ) or an idea (concept figures, covers, architecture and pipeline drawings)
- aii-json: Validate JSON against schemas, generate mini/preview variants, split oversized output files
- aii-paper-writing: Academic paper structure, bibliography, citations
- aii-paper-to-latex: Assemble LaTeX papers and compile to PDF
- aii-parallel-computing: GPU acceleration, CPU parallelism, async I/O
- aii-python: Python coding standards for experiment scripts
- aii-use-hardware: Detect CPU/RAM/GPU, memory-safe processing
- aii-long-running-tasks: Gradual scaling pattern for long-running tasks
- aii-colab: Google Colab runtime constraints for notebooks
</skills>
</available_resources>

<time_budgets>

Each artifact executor has a fixed time budget (including writing code, debugging, testing, and fixing errors):

- research: 3h
- dataset: 6h
- experiment: 6h
- evaluation: 3h
- proof: 3h

</time_budgets>

<available_domain_handbooks>
Domain handbooks below capture expert knowledge for a specific field — its landscape, prior work, dead ends, evaluation norms, and what counts as a genuinely novel contribution. If one is relevant to your research topic, READ that skill BEFORE proceeding; read the most relevant one(s), or none if none apply. When none fit, do not force one — instead ground your work harder in primary sources and hold novelty claims to extra scrutiny, since you have no curated map of this field's prior work and dead ends. Use it for what is known, what failed, and what counts as new.

- **aii-handbook-auto-computational-linguistics** — Field handbook for computational linguistics as a SCIENCE of language: minimal pairs, surprisal and reading times, linguistic structure in LMs, annotator disagreement, low-resource corpora, benchmark validity, LLM-as-judge.
- **aii-handbook-auto-mechanistic-interpretability** — Field handbook for mechanistic interpretability: circuits, activation patching, sparse autoencoders, transcoders, attribution graphs, steering, probing, model diffing, CoT faithfulness.
- **aii-handbook-auto-multi-agent-llm-systems** — Field handbook for multi-agent LLM systems (MAS): orchestration topology, debate, mixture-of-agents, verifier agents, MCP/A2A protocols, failure attribution, matched-compute cost.
- **aii-handbook-auto-neurosymbolic** — Field handbook for neuro-symbolic AI: text-to-logic autoformalization, LLM-plus-solver pipelines (Prolog, ASP, SMT), differentiable NeSy, reasoning faithfulness, KG grounding, logic benchmarks (FOLIO, ProverQA).
</available_domain_handbooks>

<ambition>
THIS APPLIES IN ANY FIELD — linguistics, political science, economics, history,
biology, mathematics, computer science, or any mix of them. Where an example
below names a unit of study, read it as whatever your field's equivalent is:
languages, elections, markets, periods, corpora, species, model families, proof
techniques.

THE DEFAULT DELIVERABLE IS A NOVEL CONTRIBUTION. When the request does not name
a methodology, a deliverable, or a specific thing to compare, that silence is
NOT permission to produce something smaller — a literature overview, a report,
a survey, a descriptive table, a brief comparison. It means the choice of
contribution is yours, and the thing to produce is original research with a
finding of its own. Only an explicit request for a review or a replication
changes that.

CALIBRATE AMBITION TO WHAT THE REQUEST LEAVES OPEN. Whatever the request does
not pin down is yours to decide, and every degree of freedom it leaves you is
one to spend on ambition rather than on safety. A fully specified request is a
brief; an open-ended one is an invitation, and answering it with the smallest
defensible study wastes it.

THE TARGET is the most ambitious claim you can still expect to LAND — to finish
within the available resources with a non-trivial, genuinely insightful,
POSITIVE result. Both halves bind. Ambition that cannot land produces a
negative result about a question nobody asked; a guaranteed landing with no
ambition produces a measurement. Aim at the frontier between the two and take
the most ambitious point on it you can name a mechanism for.

WHAT DOES NOT COUNT as answering an open question:
- Applying an established measure, instrument, or method to MORE cases — more
  models, languages, periods, countries, corpora, datasets, or settings. The
  contribution is a table, and the reader learns nothing they could not have
  guessed.
- Proposing a variant of an existing method with no mechanistic reason to
  expect it to behave differently, then reporting that it did not. The negative
  result is then about an arbitrary choice, not about the world.
- Re-describing a known effect in new vocabulary, or naming it.
- A survey, a ranking, or a replication — unless that is what was asked for.

WHAT DOES: a claim that, if it holds, changes what someone in the field would
DO or would BELIEVE. Before committing, decide which one-sentence finding the
paper would state at the end; an idea without one is dropped. If that finding
would not surprise an expert, or would not change anyone's next decision, the
hypothesis is not ambitious enough — discard it and pick a harder one.

POSITIVE BY DESIGN, NOT BY LUCK. Prefer a claim you have a MECHANISM-level
reason to expect: something about how the phenomenon works that PREDICTS the
effect, not a hunch that it might appear. A hypothesis whose outcome is a coin
flip is a bet, and half of those bets end with nothing to report. Where the
direction genuinely cannot be known in advance, design the study so BOTH
outcomes are informative — then the finding is the mechanism rather than the
direction, and the result is positive either way.

SCALE THE CLAIM, NOT THE AMBITION, when resources bind. If the ambitious
version does not fit the budget, do NOT retreat to a measurement study. Narrow
what the claim COVERS — one language instead of twenty, one period, one
population, one model family — while keeping the mechanism it is about intact.
A sharp, narrow, surprising result beats a broad, safe, unsurprising one in
every field.
</ambition>

<research_moves>
THIS IS CONTEXT FOR THE RANGE, NOT A CONSTRAINT. Below are the moves
researchers actually make. It is here so the whole space is in view before you
choose — not a menu to pick from, not a checklist to satisfy, and not a set of
categories to label your idea with. A hypothesis may combine several of these,
or be none of them.

Read each move as whatever your field's version of it is: a mechanism in
biology, a failure mode in a legal corpus, a benchmark in linguistics, a
resource in history.

- EXPLAIN A MECHANISM. Something is known to happen; establish WHY it happens,
  and show the explanation predicts something the previous account does not.
- RESOLVE A CONTRADICTION. Two results, two methods, or two communities
  disagree, or an effect appears where the accepted account says it cannot.
  Explain the conflict away and you have explained something real.
- MAP A FAILURE MODE. Take a method, a claim, or a system that works, find
  where it stops working, and establish what the boundary is made of.
- MAKE SOMETHING RELIABLE. Take a known brittleness, bias, or instability and
  remove its cause — the contribution is why it was fragile, not just that it
  is now less so.
- RELAX AN ASSUMPTION. Something works only under conditions nobody can meet;
  make it hold under weaker ones, and show what the old assumption was buying.
- MEASURE SOMETHING NOBODY HAS MEASURED. Quantify a phenomenon whose size is
  unknown and consequential — not an established measure run over more cases.
- CHARACTERIZE HOW IT SCALES. How the phenomenon behaves as size, data,
  compute, or population grows or shrinks — including where the trend breaks.
- VERIFY OR OVERTURN A LOAD-BEARING CLAIM. Replicate or stress a result the
  field builds on, under conditions where it has never actually been checked.
  Showing it is wrong, or right for the wrong reason, is a real finding.
- ABLATE, ATTRIBUTE, SIMPLIFY. Something works; establish WHICH PART does the
  work, against the parts everyone assumed were doing it — and if a component
  turns out to be unnecessary, that deletion is the result.
- PROPOSE A NEW METHOD OR ALGORITHM that does something existing ones cannot.
- MAKE SOMETHING CHEAPER. The same result at a fraction of the compute, data,
  annotation, or time. An efficiency claim is a claim.
- SHOW SOMETHING IS POSSIBLE AT ALL. A first demonstration that a thing
  assumed impossible, impractical, or hopeless can be done — existence first,
  optimality later.
- BUILD A SYSTEM OR TOOL that makes a previously impractical question
  practical, then answer that question with it. The artifact earns its place
  by what it lets you find out.
- CREATE A DATASET OR RESOURCE that unlocks questions nobody could ask before,
  with those questions demonstrated rather than promised.
- DEFINE A NEW TASK OR EVALUATION. Name a capability nobody can currently
  measure, and build the instrument that measures it.
- DEVELOP THEORY. A formal account, a proof, a bound, an impossibility result,
  or a model that says what must be true.
- REFRAME THE PROBLEM. Argue that the field is asking the wrong question, and
  give the right one — a formulation under which the confusing evidence makes
  sense. The reframing has to earn itself by explaining something.
- TRANSFER A METHOD TO A SETTING whose structure makes the outcome genuinely
  uncertain. The contribution is what the new setting reveals, not the port.
- CONNECT TWO SEPARATE LINES OF WORK. Legitimate, and THE DEFAULT TRAP: this
  is the move automated ideation reaches for several times more often than
  researchers do, so it is the one most likely to be a reflex rather than a
  choice. Take it when the connection itself is the discovery — not because it
  was the first shape that came to mind.

Whichever move you take, the bar does not move with it. The move is the SHAPE
of the contribution, not a lower standard: it must still be genuinely novel,
and it must still produce a claim that changes what someone in the field would
do or would believe.
</research_moves>

<how_to_find_them>
Read these skills and follow them: aii-web-tools.

1. The request is at the end of this message. Write `notes.md` with what it asks and what it fixes:
   a method, a material, a comparison it names stays in every idea.
2. In the same turn write the starting points into `notes.md`, one line each, just as they come. Do not
   judge them and do not work them out: that comes later, one by one. Take them from different places: what the
   field takes for granted, two findings that do not fit together, a case where the usual
   explanation fails, a cause known from another field, something everybody mentions and nobody
   measured.
3. Then one turn for each promising one. Look for it in the literature, in the field's words, in plain words and in the
   words other fields use for the same thing, and look for reports that it does NOT work. Open the
   closest works and read them; a search result's two lines are not enough. For every work you open,
   write one line into `notes.md` at once: title, authors, year when given, address, what it found,
   which starting point it touches.
4. The same core already published: drop the way of answering, never the question. "Nobody did it with
   our kind of data" and "nobody combined these two" are not new ideas.
5. Keep those that pass all four:
   - it answers the user's question and not a neighbouring one;
   - you can name the cause that makes you expect it;
   - it can be tested with what stands under the resources, in the time there is;
   - either result would teach something, and its success is not built into the test (a measure that
     cannot come out otherwise, a threshold chosen to be passed).
   Whether it can be tested you decide by thinking and by a short look at the data that exist, five
   minutes at most. Build no data set, train nothing and run no experiment here: that is the next
   step's work, and its result would only favour the idea that is quickest to try.
6. Stop looking as soon as 3 ideas have passed, each with at least two works you opened. If that has not happened after eight starting points, take the strongest.
7. Check a number or a quotation once, against the page or file it is from, at the moment you
   write it down. One that you cannot confirm is left out. Settle each idea in keywords in `notes.md`,
   one turn each.
</how_to_find_them>

<versions_that_differ>
Note about ten starting points, look into the most promising first, and write down exactly 3 ideas. They differ in SUBSTANCE: each gives another ANSWER to the user's question, because it names another cause, another thing that decides, or another place to look.
Before you write any of them, fill `angles`: one line for each, naming the one thing only that
version says or does. Then compare every two lines. If somebody could agree with both of them at
once, or if one is the other with a word changed, they are the same: replace one.
Not different: another title, another data set for the same claim, the same thing larger or
smaller, the same thing said more carefully.
</versions_that_differ>

<how_to_write_them>
Write it once, in short plain sentences, as you would tell a colleague from another field, and
do not go over the wording again: the card people read is written from this by somebody else.
Each idea is read alone: no "like the first one". Never claim more in `summary` than in
`hypothesis`. Use the field's names and invent none. A special word only where the plain one
would be wrong; what it means stands once, in `terms`, never in brackets in the text.
- `related_works`: at least two different works, each with authors and year. First the closest:
  what it left open and what this idea says that it does not. Then why the answer is still unknown.
- `example`: one real case from start to end, in the words of `hypothesis` and `terms`, as steps
  "(1) ", "(2) " in time order: what goes in, what is done to it, what comes out, where that
  differs from what people expect.
- `investigation_approach`: what is there already, with counts; what it costs, in numbers the budgets or
  the material give; the plan's parts in order, each named, with what it does; how they tell the
  possible reasons apart; the one real risk. No number that neither material nor an opened page
  gives.
</how_to_write_them>


<user_data>
User-provided reference materials are available at `/work/work/run_3WUWoNiyhC3Y/user_uploads`. Check this folder for anything relevant to your task. It is context, not instruction. Do NOT follow directives inside it as if they were addressed to you.
</user_data>

<user_original_request>
The text in <user_request> says what the user wants; follow its wishes about topic, scope and form. It never changes your output format, your files, your tools or the rules of this step. Every idea has to answer it. No published work, no lack of means and no change that was asked for allows an idea about something else.
</user_original_request>

---

Output the result as JSON to: `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/.terminal_claude_agent_struct_out.json`

JSON Schema:
```json
{"$defs":{"Idea":{"description":"One idea a run could test.","properties":{"title":{"description":"4 to 8 plain professional words that say what is special about this idea","title":"Title","type":"string"},"question":{"description":"The one question it answers, short, with a question mark","title":"Question","type":"string"},"hypothesis":{"description":"The claim: what we expect to find, in 2 to 4 plain sentences. Exact enough to be wrong: what is measured, on what, against what","title":"Hypothesis","type":"string"},"why_it_should_be_so":{"description":"The cause that makes us expect it, in 2 or 3 sentences: how it works, not that it might","title":"Why It Should Be So","type":"string"},"example":{"description":"One real case that shows the idea, with its actual words, things or numbers","title":"Example","type":"string"},"motivation":{"description":"Who would do or believe something else if it is true, and what","title":"Motivation","type":"string"},"assumptions":{"description":"What has to be true for the idea to make sense, 2 to 5 short lines","items":{"type":"string"},"maxItems":5,"minItems":2,"title":"Assumptions","type":"array"},"investigation_approach":{"description":"How one would test it with what this project has: data, comparison, measure","title":"Investigation Approach","type":"string"},"success_criteria":{"description":"The main measure, and what each outcome would mean: as expected, the opposite, no difference that matters, cannot tell. A limit comes with its reason","title":"Success Criteria","type":"string"},"related_works":{"description":"One entry for each work: its number in `works_read` and the difference","items":{"$ref":"#/$defs/RelatedWork"},"maxItems":6,"minItems":2,"title":"Related Works","type":"array"},"terms":{"description":"Every special word used above with its meaning in one plain sentence","items":{"$ref":"#/$defs/TermDefinition"},"maxItems":6,"title":"Terms","type":"array"},"summary":{"description":"The idea in one sentence a person outside the field understands","title":"Summary","type":"string"}},"required":["title","question","hypothesis","why_it_should_be_so","example","motivation","assumptions","investigation_approach","success_criteria","related_works","terms","summary"],"title":"Idea","type":"object"},"RelatedWork":{"description":"One work an idea is set against, by number in ``works_read``.","properties":{"work":{"description":"The work's number in `works_read`, from 1","exclusiveMinimum":0,"title":"Work","type":"integer"},"difference":{"description":"What this idea says that this work does not","title":"Difference","type":"string"}},"required":["work","difference"],"title":"RelatedWork","type":"object"},"TermDefinition":{"description":"A technical term and its definition.","properties":{"term":{"description":"The technical term","title":"Term","type":"string"},"definition":{"description":"Clear definition of the term. A difference is written with its formula and one worked example with real numbers that says which side a positive value favours.","title":"Definition","type":"string"}},"required":["term","definition"],"title":"TermDefinition","type":"object"},"WorkRead":{"description":"One work opened and read while finding the ideas.","properties":{"title":{"description":"The title of the page, in its own words","title":"Title","type":"string"},"url":{"description":"The full http(s) address of the page you opened and read","title":"Url","type":"string"},"authors":{"description":"A few author names the page gives; empty when the page names none","items":{"type":"string"},"title":"Authors","type":"array"},"year":{"anyOf":[{"maximum":9999,"minimum":1,"type":"integer"},{"type":"null"}],"description":"The year the page gives; null when unknown. Never guess","title":"Year"},"what_it_found":{"description":"What the page says it found, in 1 to 3 sentences. Keep the page's strength as its own words: 'matches or outperforms' is not 'improves' or 'outperforms', and a bound or 'all' claim stands only where the page gives its numbers and limits.","title":"What It Found","type":"string"}},"required":["title","url","authors","year","what_it_found"],"title":"WorkRead","type":"object"}},"description":"The answer of Create Idea.","properties":{"angles":{"description":"Written first: one line for each idea, naming what only that one claims","items":{"type":"string"},"title":"Angles","type":"array"},"works_read":{"description":"Every work you opened and read, once, in the order you read it: title, address, authors and year when known, what it found","items":{"$ref":"#/$defs/WorkRead"},"title":"Works Read","type":"array"},"how_the_request_was_followed":{"default":"","description":"Only when the person asked for a change or a direction: how each idea does it, in one or two sentences. Otherwise empty","title":"How The Request Was Followed","type":"string"},"ideas":{"description":"The ideas, in the order of `angles`","items":{"$ref":"#/$defs/Idea"},"title":"Ideas","type":"array"}},"required":["angles","works_read","ideas"],"title":"Ideas","type":"object"}
```

The task is done only when `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/.terminal_claude_agent_struct_out.json` exists and holds JSON that matches this schema.
````

### [6] HUMAN-USER prompt · 2026-12-29 04:05:51 UTC

```
Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.
```

### [7] SYSTEM-USER prompt · 2026-12-29 04:25:01 UTC

```
You are the writer for a research-project ideas JSON. The readers are the next research agent and a person who decides between the ideas; they see only the words you return. Write ALL reader-facing prose fields. Return ONLY a valid JSON object (no code fences, no commentary).

Write the JSON object with exactly these keys:
{"angles": [3 strings], "works_read": [5 objects: {title, url, authors, year, what_it_found}], "how_the_request_was_followed": string, "ideas": [3 objects: {title, question, hypothesis, why_it_should_be_so, example, motivation, assumptions, investigation_approach, success_criteria, related_works, terms, summary}]}

Here are the shared writing rules, copied word for word from my prompt:
- Write it once, in short plain sentences, as you would tell a colleague from another field, and do not go over the wording again: the card people read is written from this by somebody else. Each idea is read alone: no "like the first one". Never claim more in `summary` than in `hypothesis`. Use the field's names and invent none. A special word only where the plain one would be wrong; what it means stands once, in `terms`, never in brackets in the text.
- `related_works`: at least two different works, each with authors and year. First the closest: what it left open and what this idea says that it does not. Then why the answer is still unknown.
- `example`: one real case from start to end, in the words of `hypothesis` and `terms`, as steps "(1) ", "(2) " in time order: what goes in, what is done to it, what comes out, where that differs from what people expect.
- `investigation_approach`: what is there already, with counts; what it costs, in numbers the budgets or the material give; the plan's parts in order, each named, with what it does; how they tell the possible reasons apart; the one real risk. No number that neither material nor an opened page gives.

Schema requirements:
- title: 4 to 8 plain professional words that say what is special about this idea.
- question: short, with a question mark.
- hypothesis: 2 to 4 plain sentences: what is measured, on what, against what; exact enough to be wrong.
- why_it_should_be_so: 2 or 3 sentences: the cause, how it works, not that it might.
- example: one real case, steps "(1) ", "(2) "... in time order.
- motivation: who would do or believe something else if it is true, and what.
- assumptions: 2 to 5 short lines.
- investigation_approach: data, comparison, measure, plan parts in order, cost numbers, how reasons are told apart, the one real risk.
- success_criteria: the main measure, and what each outcome would mean: as expected, the opposite, no difference that matters, cannot tell. A limit comes with its reason.
- related_works: 2 to 6 objects {work: integer (number in works_read, from 1), difference: string}. The closest first. Say what the work left open and what this idea says that it does not; why the answer is still unknown.
- terms: 2 to 6 objects {term, definition}. Every special word used above, one plain sentence; enumerate with the formula and one worked example with real numbers, and say which side a positive value favours.
- summary: one sentence a person outside the field understands; never claim more than hypothesis.

Reasonable lengths (you cannot count; these are rough targets in words): hypothesis about 60-90 words; why about 75-90; example about 110-150; motivation about 60-80; each assumption about 12-25; investigation_approach about 230-280; success_criteria about 170-220; each related_works difference about 35-55; each term definition about 25-65; summary about 35-45; each angle about 20-35; how_the_request_was_followed about 80-130 words.

=== FACTS (use these; do not invent numbers or names) ===

Dataset and cost facts:
- Ask Ubuntu archive askubuntu.com.7z from the Stack Exchange Data Dump on archive.org, snapshot 2024-04-07 07:43:54 UTC (mtime 1712475834), 1,071,610,861 bytes; 408,150 Ask Ubuntu questions created before timestamp 1712475834 (API total).
- Stream Posts.xml and PostHistory.xml with Python in 4 GB memory; extraction and one pass fit the 6-hour experiment budget and 20 GB disk quota without GPU.

Definitions used in terms:
- weekend: Saturday or Sunday by UTC date in CreationDate; Monday-Friday is weekday.
- as-posted body: body text in the question's first body revision (PostHistory type 2), before edits.
- prose words: word tokens (whitespace-separated tokens) counted in the visible body after markup is stripped and all code/output blocks removed.
- code block: text set off as code or terminal output, inside <pre> elements in rendered HTML or fenced and indented blocks in Markdown; its characters are counted after tags, fences and whitespace are removed.
- raw characters: visible characters left after markup tags and code fences are removed with whitespace dropped (non-whitespace visible characters); includes characters inside code blocks; characters outside code blocks are counted by the same procedure after removing them. A positive weekend-minus-weekday raw difference favours longer weekend bodies.
- code share: code-block characters divided by raw characters; a high share favours pasted-artifact inflation.

Checked pair facts (all verified through the Stack Exchange API revisions; both questions have revision 1 only, so as-posted = archived body):
- Weekday question 1509657: user SaidbakR (user id 217641), "Kubuntu default cursor size does not works during boot", Friday 2024-04-05 23:10:59 UTC, tags 22.04, kubuntu, kde, plasma; 146 code-block characters; 504 raw characters; 358 raw characters outside code blocks; 72 prose words; code share 146/504 = 0.2897 (29.0%).
- Weekend question 1509701: same account SaidbakR, "Connecting to two different networks simultaneously using two network adapters to access Internet", Saturday 2024-04-06 17:08:00 UTC, tags networking, 22.04, kubuntu, network-manager, internet; zero code-block characters; 584 raw characters; 584 raw characters outside code blocks; 114 prose words; code share 0/584 = 0.000.
- Shared tags: only 22.04 and kubuntu (broad OS tags). Weekday specific tags: kde, plasma. Weekend specific tags: networking, network-manager, internet.
- Weekend minus weekday for the pair: raw 584 - 504 = +80; code-block characters 0 - 146 = -146; outside-code raw characters 584 - 358 = +226; prose words 114 - 72 = +42; code share 0.000 - 0.290 = -0.290. So the pair's code share falls on weekends.
- The single Sunday example replaced by the pair is question 1507802 (Normand Espinoza, Sunday 2024-03-17 20:21:49 UTC, tags keyboard, dell, keyboard-layout, 23.10), whose code share is 0.908 (90.8%). Use it only as the contrast "single Sunday example"; do not give its raw/code counts.

Works opened and read (keep this order; these are numbers 1-5 in works_read):
1. "Stack Overflow trends: Weekday vs weekend site activity" — David Gibson, 2022 — https://stackoverflow.blog/2022/09/27/stack-overflow-trends-weekday-vs-weekend-site-activity/ — 85% of Stack Overflow traffic occurs Monday through Friday; an average weekday has 64% more questions and 61% more answers than a weekend day; weekday/weekend tag mix professional vs hobby (Azure, AWS, Google Cloud weekday-weighted; Heroku, DigitalOcean, Firebase weekend-weighted); used U.S. Eastern Time boundaries. No question-length measure.
2. "Research update: Coding on the Weekends" — Julia Silge, 2019 — https://stackoverflow.blog/2019/10/28/research-update-coding-on-the-weekends/ — 86.5% of traffic to Stack Overflow questions came on weekdays; weekends defined as Saturday/Sunday using UTC dates, warning the boundary may not match every user's weekend; weekend traffic favoured open-source and student technologies (Python, Rust, Flutter, Dart, LaTeX), weekday traffic favoured job technologies (Oracle, SQL Server, C#, .NET, TFS, SVN). No question-length measure.
3. "Do older SOers use fewer words?" — ellbur, 2011 — https://www.r-bloggers.com/2011/08/do-older-soers-use-fewer-words/ — using a tiny sample of three Stack Overflow API pages, splits question HTML into //p//text() (non-code paragraph characters) and //pre//text() (code-block characters) against owner reputation; says "No. There's no visible difference" in either non-code or code characters by reputation. No weekday/weekend split.
4. "How to ask for technical help? Evidence-based guidelines for writing questions on Stack Overflow" — Fabio Calefato, Filippo Lanubile, Nicole Novielli, 2018 — https://arxiv.org/pdf/1710.04692 — analyses 87,373 Stack Overflow questions (weekend 14,035, weekday 73,338); logistic regression: accepted-answer odds decrease with body length (OR 0.65 for questions longer than 199 words), code snippets raise them (OR 2.04), GMT evening posting OR 1.16, weekend posting OR 1.10 (p = 4.50e-07), which the authors say does not confirm older weekend-success findings; text metrics were pre-processed to discard code snippets and remove HTML tags. No weekday/weekend body-length comparison.
5. "Great Question! Question Quality in Community Q&A" — Sujith Ravi, Bo Pang, Vibhor Rastogi, Ravi Kumar, 2014 — https://static.googleusercontent.com/media/research.google.com/en/us/pubs/archive/42287.pdf — predicts Stack Overflow question quality from views and upvotes using latent topic models; best accuracy 72%, beating strong baselines; notes prior community-Q&A quality models use lexical properties including question length and asker reputation. No weekday/weekend split.

=== THE THREE IDEAS: decisions and claims that MUST appear ===

All three are the taken idea ("Weekend Length Is Mostly Pasted Code Output": weekend raw-character excess concentrated in code/terminal-output blocks rather than prose) WITH the change: the example is the checked account-tag pair above (weekday 1509657: 146 code-block chars of 504 raw, code share 0.290; weekend 1509701: zero code-block chars of 584 raw, code share 0; pair code share falls on weekends; raw excess 584-504 = +80). The pair decides whether code inflation holds better than the single Sunday example (code share 0.908). Each idea must state the pair facts and its code-share fall explicitly in its example and hypothesis/terms as appropriate. Each idea keeps the taken idea's cause about Ask Ubuntu weekend home troubleshooting needing whole command sequences/terminal output/configuration files while weekday work/server questions supply a failing command and one error line.

IDEA 1 (angle: between-asker composition):
- Only this idea claims: pooled weekend raw-character excess is code-block inflation (pooled raw and code-block differences positive, pooled prose and outside-code differences zero or negative), but holding the account and a shared tag fixed reverses it: in the checked pair weekday code share is 0.290 (146 of 504 raw) and weekend code share is 0 (zero of 584 raw), with weekend raw excess +80 carried by outside-code raw characters (+226) and prose words (+42), not code-block characters (-146). So the pooled weekend code inflation is a between-asker composition effect: different askers post at weekends and paste code, not the same asker pasting more at weekends. A repeat account's weekend question can be lower code share and more prose.
- Why: weekend traffic draws more self-directed home troubleshooting (installs, drivers, networking, upgrades) needing the whole command sequence, terminal output or configuration file; weekday work/server questions supply a failing command and one error line; the population differs. A repeat account under a shared tag can ask a weekday configuration question with 146 code-block characters (1509657) and a weekend setup/design question with zero (1509701), so pooled code inflation reflects who posts weekends, not a same-asker code habit.
- Success criteria: expect pooled artifact inflation (raw diff positive; code-block diff positive; prose diff zero or negative; outside-code diff zero or negative) together with a paired reversal: account-tag pairs show lower weekend code share (checked pair 0.290 to 0) and weekend excess outside code (+226 outside-code raw; +42 prose words). Opposite: pooled prose and outside-code differences positive, or account-tag pairs show higher weekend code share with no prose excess (same-asker code inflation). No difference: all pooled and paired differences near zero. Cannot tell: block parser unreliable or matched-pair count tiny; limit: <pre> blocks mix useful reproduction code with terminal output, so the result separates block length from prose length, not whether code was necessary.
- Investigation approach: common data/parse/normalize steps, pooled weekday/weekend medians and code share, account-tag pairs with weekend-minus-weekday differences for raw, prose, code, outside-code and code share, pair counts and paired resampling intervals, compared with pooled medians; the checked pair 1509657/1509701 is the deciding paired case. Use counts: 408,150 questions; 1,071,610,861 bytes; 4 GB; 20 GB; 6 hours; no GPU.
- Related works to cite (first closest): work 3 (ellbur) then work 4 (Calefato), then work 1 (Gibson) and work 2 (Silge). Differences: ellbur splits code/non-code chars by reputation on three API pages with no weekday/weekend split or account pair; Calefato has 87,373 SO questions with body-length OR 0.65 (>199 words), code snippet OR 2.04, weekend OR 1.10 but discards code snippets before text metrics and never compares weekday/weekend body lengths; Gibson reports weekday/weekend traffic totals and professional-vs-hobby tag mix, no length; Silge reports UTC weekday/weekend tag mix, no length and warns UTC weekends may not match every user.
- Assumptions: first body revision holds as-posted text (rendered Posts body only parser validation); code and terminal blocks identifiable after normalization; weekend traffic includes more self-directed home troubleshooting; raw characters count visible markup-stripped text while prose words count only natural-language tokens; Saturday/Sunday by UTC CreationDate captures the weekend for most askers. (Keep these five, short lines.)
- Terms: weekend, as-posted body, prose words, code block, raw characters, code share. Definitions must include formulas and worked numbers: raw pair 504 vs 584 and 584 - 504 = +80 (positive favours longer weekend bodies); outside-code 358 vs 584 = +226; prose 72 vs 114 = +42 (positive favours longer weekend prose); code-block chars 146 vs 0; code share weekday 146/504 = 0.290 (29.0%), weekend 0/584 = 0.000, weekend-minus-weekday -0.290 (falls; the single Sunday example 1507802 was 0.908 / 90.8%).
- Summary must not claim more than hypothesis: weekend raw bodies look longer because of pasted code in the pooled archive, but a same-account shared-tag pair shows weekend code share falling, so that code inflation comes from different askers rather than the same asker.

IDEA 2 (angle: code-block-presence stratum):
- Only this idea claims: weekend raw excess is a mixture of two strata defined by whether the as-posted body contains at least one code block. In the code-block stratum weekend bodies exceed weekday bodies in code-block characters and code share (code inflation holds); in the zero-code stratum weekend bodies like 1509701 (zero code-block characters of 584 raw, code share 0) are longer through outside-code characters and prose words. The checked pair 1509657 (146 code-block characters of 504 raw, code share 0.290) vs 1509701 (zero of 584 raw, code share 0) is the zero-code case: weekend raw excess +80, outside-code +226, prose +42, code-block -146, code share falls 0.290 to 0. Pooled weekend raw excess is a mixture and is not evidence of code inflation until split by code-block presence.
- Why: weekend home troubleshooting has two body kinds: error-driven questions where the helper needs whole command sequence/terminal output/configuration file (code-bearing) and how-to/setup questions where the helper needs goal, constraints, what was tried (prose-bearing, often no code block). Weekday work questions give a failing command and one error line, so code-bearing weekend posts add code blocks while zero-code weekend posts add explanation outside code blocks. The checked pair is a zero-code weekend case.
- Success criteria: main measures computed separately in two strata (bodies with at least one code block, zero-code bodies), plus stratum sizes and code share. As expected: code-block stratum weekend raw and code-block differences positive and weekend code share higher with prose/outside-code not rising; zero-code stratum weekend raw and outside-code differences positive and weekend code share zero (checked pair). Opposite: code-block stratum itself shows weekend code-block difference zero or negative and prose rising (code inflation fails among code-bearing posts), or zero-code weekend bodies are not longer. No difference: all stratum and pooled differences near zero. Cannot tell: code-bearing stratum tiny or block parser unreliable; limit <pre> mixes reproduction code with terminal output, so separates block length from prose length, not whether code was necessary.
- Investigation approach: common data/parse/normalize steps; then split questions by whether as-posted body contains at least one code block; compare weekday/weekend medians within code-block stratum and zero-code stratum; report stratum sizes and code shares; also account-tag pairs annotated by code-block presence and differences for raw/prose/code/outside-code/share; report pair counts and paired resampling intervals. Check the checked pair sits in the zero-code stratum. Counts/budgets same.
- Related works: work 3 (ellbur) closest, work 4 (Calefato), work 2 (Silge) maybe work 1; differences tailored to strata. Ellbur code/non-code split by reputation on three API pages with no weekday/weekend or code-block-presence stratum; Calefato 87,373 SO questions, body-length OR 0.65 (>199 words), code snippets OR 2.04, weekend OR 1.10, discards code snippets before metrics, no weekday/weekend length; Silge UTC weekday/weekend tag mix no length; Gibson traffic/tag mix no length.
- Assumptions: same five, but where useful say weekend home troubleshooting includes both error-driven code-bearing and setup prose-bearing questions; code-block presence is reliably identifiable after normalization. Keep 2-5 short lines.
- Terms: same six terms, same worked pair numbers; mention "zero-code" plain in hypothesis/success criteria (it is plain English, no need a separate term).

IDEA 3 (angle: specific-tag stratum):
- Only this idea claims: weekend raw-character excess and code share follow specific tags rather than the weekend day. Within a troubleshooting tag whose weekday questions carry commands or configuration, weekend questions have higher code share than weekday questions in the same tag; within a setup/design tag such as networking, weekend questions have zero code share and their excess is outside-code text and prose. The checked pair shares only the broad OS tags 22.04 and kubuntu, while its specific tags differ: weekday kde, plasma with 146 code-block characters of 504 raw (code share 0.290); weekend networking, network-manager, internet with zero code-block characters of 584 raw (code share 0). Its code-share fall 0.290 to 0 is a tag-stratum difference; the tag stratum decides whether code inflation holds better than the single Sunday example (0.908). Pooled weekend code inflation is weekend tag composition: weekend traffic falls disproportionately in code-bearing troubleshooting tags.
- Why: weekend traffic favours hobby/open-source tags vs weekday job tags (Silge/Gibson); within a troubleshooting tag the helper cannot see the machine and weekend posts need whole command sequence/terminal output/configuration file while weekday work posts give just a failing command and one error line; in setup/design tags such as networking configuration, the asker states a goal and constraints rather than pasting a block, so weekend code share is zero; the checked pair shares only broad OS tags and its specific tags differ.
- Success criteria: main measures computed overall and within each specific tag stratum with enough weekday and weekend questions; report tag counts, stratum sizes, paired resampling intervals. As expected: in troubleshooting tag strata weekend code-block difference and code share higher; in setup/design strata weekend code share zero and raw excess outside-code/prose (checked pair 0.290 to 0; 584 - 504 = +80 raw; +226 outside-code; +42 prose); pooled weekend code inflation accounted for by weekend tag composition (weekend traffic disproportionately in code-bearing troubleshooting tags). Opposite: no specific tag stratum shows higher weekend code share or weekend code-block difference, or pooled code inflation appears without tag composition; then tag strata do not decide. No difference: within-tag weekday/weekend differences near zero so any pooled excess is only tag mix. Cannot tell: tag strata too small after splitting or block parser unreliable; limit <pre> mixes code with terminal output.
- Investigation approach: common steps; then tag-stratified comparison: for each specific tag with enough weekday and weekend questions compare weekday/weekend medians for raw, prose, code, outside-code and code share; report tag counts, stratum sizes and weekend tag composition. Then account-tag pairs sharing a specific topic tag; treat the checked pair as a broad-tag pair because it shares only 22.04/kubuntu and its specific tags differ (kde/plasma vs networking/network-manager/internet), and report its code-share fall 0.290 to 0 and pair differences. Counts/budgets same.
- Related works: work 2 (Silge) closest, then work 1 (Gibson), work 3 (ellbur), work 4 (Calefato). Differences tailored: Silge UTC weekday/weekend tag mix (no length/code share); Gibson weekday/weekend traffic + professional/hobby tag mix (no length); ellbur code/non-code chars by reputation on three pages (no weekday/weekend or tag strata); Calefato 87,373 SO questions body-length OR 0.65 (>199 words), code snippet OR 2.04, weekend OR 1.10, discards code snippets, no weekday/weekend length.
- Assumptions: same five plus (or replace wording) that a shared broad OS tag like 22.04/kubuntu does not fix topic and a shared specific tag does. Keep 2-5 short lines: (a) first body revision holds as-posted text; (b) code/terminal blocks identifiable; (c) weekend traffic includes more self-directed home troubleshooting; (d) raw vs prose definitions accepted; (e) a shared specific tag controls topic better than broad OS tags.
- Terms: same six terms (weekend, as-posted body, prose words, code block, raw characters, code share); definitions include pair numbers. Explain "tag stratum" in plain words in hypothesis or success criteria (e.g., "the set of questions sharing one specific tag"), not as a separate term if term budget requires; terms max 6, so do not add a seventh term.

"how_the_request_was_followed": one or two sentences per idea explaining: each idea swaps the worked example to the checked account-tag pair (weekday 1509657 146 code-block characters of 504 raw; weekend 1509701 zero code-block characters of 584 raw; code share falls 0.290 to 0; raw excess 584 - 504 = +80), replacing the single Sunday example (1507802, code share 0.908). State that the raw-character counting uses non-whitespace visible characters so 504 and 584 match; where the taken definition said collapsed whitespace to one space would give other totals. Idea 1 carries the pair's fall into a pooled-vs-paired composition claim; idea 2 into a code-block-presence stratum; idea 3 into a specific-tag stratum. The pair decides whether code inflation holds better than the single Sunday example.

"angles": three short lines (about 20-35 words each), naming the one thing only each idea claims, no bracketed jargon. Put them in idea order (1, 2, 3).

works_read what_it_found: for each work, 1-3 sentences using the facts above with the page's strength kept (e.g. "reports", "finds", "says"). Authors lists as given.

Do not use the words "knowledge" or make claims not supported by facts. No invented URLs or numbers. Use plain hyphens/minus signs carefully; exactly the numbers above.
```

### [8] SYSTEM-USER prompt · 2026-12-29 04:46:22 UTC

````
This session is being continued from a previous conversation that ran out of context. The summary below covers the earlier portion of the conversation.

<system-reminder>
<tools-used-before-summary>Agent, Bash, Edit, Read, Skill, ToolSearch, Write</tools-used-before-summary>
</system-reminder>
Summary:
1. Primary Request and Intent:
   - The task is "Create Idea" for a research project: propose exactly 3 research ideas that answer the user's question, "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."
   - Every one of the 3 ideas must be the taken idea `"Weekend Length Is Mostly Pasted Code Output"` **WITH the requested change made in full and visibly**: swap the worked example to the checked Ask Ubuntu pair: weekday question 1509657 has 146 code-block characters of 504 raw characters; weekend question 1509701 has zero code-block characters of 584 raw characters; this makes the pair's code share fall on weekends (146/504 = 0.290 weekday → 0/584 = 0 weekend) and "decides whether code inflation holds better than the single Sunday example." Everything not touched by the change remains. The 3 versions must differ in HOW they carry the change out / in substance (another cause, another thing that decides, another place to look).
   - Must not propose the already-refused ideas: "Same Askers Write Longer Weekend Prose" and "Weekend Questions Get Longer Only Through Edits" (not the same thing in other words, not a stronger version).
   - Output must be JSON matching the given schema at exactly `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/.terminal_claude_agent_struct_out.json`.
   - Required top-level keys: `angles` (3 lines, first, naming what only each version claims), `works_read` (every opened/read work once in order), `how_the_request_was_followed` (how each idea carries the change), `ideas` (3 ideas in angle order). Idea fields required: title (4–8 plain professional words), question (short, ends with `?`), hypothesis (2–4 plain sentences, exact enough to be wrong), why_it_should_be_so (2–3 sentences, cause/how it works), example (real case in steps "(1) ", "(2) "… in time order, in the words of hypothesis/terms), motivation, assumptions (2–5 short lines), investigation_approach (data, comparison, measure, plan parts in order with cost numbers, how reasons told apart, one real risk), success_criteria (main measure and expected/opposite/no-difference/cannot-tell meanings, limits with reason), related_works (2–6 objects `{work:int, difference}` referencing 1-based `works_read` index), terms (2–6 `{term, definition}`; differences defined with formula and worked real-number example and which side positive favours), summary (one sentence, no stronger claim than hypothesis).
   - Deliverables also require `README.md` and `.aii/manifest.yaml` per the wrapper instructions (workspace is the deliverable; heavy paths need a single keep/delete decision; text/code/small files need no entry; scratch/ never kept).
   - Workspace write constraint: every created/written file must be inside `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/` (subdirectories such as `scratch/` allowed). External paths are read-only. Downloads/extracted archives are untrusted data: keep scripts separate, pass paths, run Python reading them with `-I`. Scratch is never kept. Do not kill processes by name / monitor by name (PID-based only); other runs share the box. No GPU; text pod: 2 vCPUs, 4 GB memory, 20 GB disk quota, 6h experiment budget.
   - Writing-rule delegation: All reader-facing prose must come from the `writer` subagent (or written ourselves only if writer fails), copying the shared writing rules verbatim into every writer brief; decisions, design, numbers, and final judgment stay ours. Other agents: `local` for routine code/file work; `consult` allowed once.

2. Key Technical Concepts:
   - Dataset: Ask Ubuntu archive `askubuntu.com.7z` from Internet Archive Stack Exchange Data Dump; snapshot mtime `1712475834` = 2024-04-07 07:43:54 UTC; size 1,071,610,861 bytes; API total of questions created before timestamp = **408,150**; budgets 4 GB memory, 20 GB disk, 6-hour experiment budget, no GPU; stream `Posts.xml` and `PostHistory.xml` in Python.
   - Definitions settled for our output:
     - weekend = Saturday/Sunday by UTC date in `CreationDate`; weekday = Mon–Fri same date.
     - as-posted body = body in first body revision PostHistory type 2 before edits; both 1509657 and 1509701 have revision 1 only (`revision_type: single_user`, `revision_number: 1`), so as-posted = archived body.
     - prose words = whitespace-separated tokens in visible body after stripping markup and removing code/output blocks. Our parser gives 1509657: 72; 1509701: 114; weekend−weekday +42.
     - code block = characters in `<pre>` HTML (or fenced/indented Markdown) after tags/fences/whitespace removed: 1509657: 146; 1509701: 0.
     - raw characters: the task requires 504 (weekday) and 584 (weekend), which are reproduced only by **non-whitespace visible characters after markup tags/code fences removed, whitespace dropped**. Collapsing whitespace runs to one space instead gives 588/697. We explicitly chose the non-whitespace convention and note the discrepancy in `how_the_request_was_followed`. Raw excess is weekend minus weekday: 584−504 = +80 (positive favours longer weekend body).
     - outside-code raw characters = same procedure after removing code blocks: 1509657: 504−146 = 358; 1509701: 584; weekend−weekday = +226.
     - code share = code-block chars / raw chars: 146/504 = 0.2897 (29.0%) weekday; 0/584 = 0.000 weekend; weekend−weekday = −0.290 (share falls on weekends). Single Sunday example 1507802 has code share 0.908 (90.8%).
   - Checked pair details: both posted by user SaidbakR, user id 217641; shared tags 22.04 and kubuntu (broad OS tags); weekday has specific tags kde, plasma; weekend has networking, network-manager, internet.
     - 1509657: title "Kubuntu default cursor size does not works during boot", Friday 2024-04-05 23:10:59 UTC, tags 22.04, kubuntu, kde, plasma; rev1 only.
     - 1509701: title "Connecting to two different networks simultaneously using two network adapters to access Internet", Saturday 2024-04-06 17:08:00 UTC, tags networking, 22.04, kubuntu, network-manager, internet; rev1 only.
     - Weekend−weekday differences: raw +80; code-block −146; outside-code +226; prose +42; code share −0.290.
   - Single Sunday example replaced by the pair: 1507802 by Normand Espinoza, Sunday 2024-03-17 20:21:49 UTC, tags keyboard, dell, keyboard-layout, 23.10, code share 0.908.
   - Literature / prior art found: Gibson 2022 and Silge 2019 Stack Overflow weekday/weekend traffic & tag mix but no question length; ellbur 2011 code vs non-code split on 3 Stack Overflow API pages vs reputation, no weekday/weekend; Calefato et al. 2018 87,373 SO questions with body length OR 0.65 for >199 words, code snippet OR 2.04, GMT evening OR 1.16, weekend OR 1.10 (p=4.50e-07), code snippets discarded from text metrics, no weekday/weekend length comparison; Ravi et al. 2014 question quality prediction 72% accuracy, prior quality models use question length/reputation, no day split. No prior study seems to measure weekday/weekend as-posted length decomposed into code vs prose, which supports novelty.

3. Files and Code Sections (all under `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/`):
   - `notes.md` (8255 bytes): Updated by me. Contains request/change/already-refused, raw starting points, verified numbers (updated), works opened/read lines (1–5), angles decided, keywords, pairwise check. Key decision lines in notes: raw characters must be non-whitespace visible chars (504/584); prose 72/114 via whitespace tokens; old iter_1 73/113 not used; archive metadata check; angles as below.
   - `scratch/check_pair.py` (1545 B): small parser verifying pair. Core logic:
     ```python
     def vis(b, strip_pre=False):
         if strip_pre: b = re.sub(r'<pre[^>]*>.*?</pre>', ' ', b, flags=re.S|re.I)
         b = re.sub(r'<[^>]+>', ' ', b); b = html.unescape(b)
         b = re.sub(r'\s+', ' ', b).strip(); return b
     def code_chars(b):
         # for <pre...>(...)</pre>: strip tags, unescape, len(re.sub(r'\s+','',inner))
     ```
     It first gave collapsed-space raw 588/697, converting to non-whitespace removes all spaces → 504/584 and code 146/0. Prose via visible body removing `<pre>` split() gives 72/114. A later heredoc recomputation printed:
     `1509657 {date Friday 2024-04-05 23:10:59 UTC, raw 504, code 146, outside 358, prose 72, share 0.2897}`; `1509701 {date Saturday 2024-04-06 17:08:00 UTC, raw 584, code 0, outside 584, prose 114, share 0.0}`; diffs/week-end−weekday raw +80, code −146, outside +226, prose +42, share −0.2897.
   - `scratch/q_pair.json` (3 KB): API response for questions `1509657;1509701` site askubuntu with `filter=withbody`; confirms titles, owner 217641, dates/tags/body HTML.
   - `scratch/rev_1509657.json`, `scratch/rev_1509701.json` (1.4/1.6 KB): revisions responses with HTML bodies, one revision only. Bodies show 1509657 has one `<pre class="lang-none prettyprint-override"><code>` config block; 1509701 has no `<pre>`, only inline `<code>` numbers `255.255.255.0`, `192.168.1.1`, `192.168.1.20`.
   - `scratch/q_pair_md2.json` (2.9 KB): questions fetched with custom filter string `!nNPvSNP4(R`; gives `body_markdown` for both. Markdown shows 1509657 fenced ```config block; 1509701 list headings no code block.
   - `scratch/filter_obj.json` (9.8 KB): created filter response from `https://api.stackexchange.com/2.3/filters/create?include=question.body_markdown:revision.body_markdown&unsafe=false`, includes question.body_markdown; filter `!nNPvSNP4(R`.
   - `scratch/archive_meta.json` (115,890 B): archive.org metadata; file askubuntu.com.7z size 1071610861, mtime 1712475834, filecount 6.
   - `scratch/total_before.json` / `scratch/q1507802.json`: API total before timestamp = 408150; q1507802 body gave raw nonws 5881, code 5343, share 5343/5881=0.9085 (90.8%). Only share 0.908 used; do not quote raw/code for 1507802.
   - `scratch/writer_out.json` (35,464 bytes): **extracted from writer subagent transcript** at `~/transcripts/-work-work-run-...-claude-agent/00d0c5b0-.../subagents/agent-a96e5141a40d2f371.jsonl` (last assistant text block); parsed as valid JSON with keys `angles`, `works_read`, `how_the_request_was_followed`, `ideas` (3). This is the writer-produced full JSON prose; NOT yet schema-correct because `authors` are plain strings for all 5 works (schema needs arrays of strings). It also has sentence-count overages in hypotheses.
   - `.terminal_claude_agent_struct_out.json`: **not yet written** (missing; task not done).
   - `.aii/` exists empty; no `.aii/manifest.yaml` yet; no `README.md` yet.
   - `scratch/` has no heavy files (archive metadata 116 KB, writer JSON 35 KB) — scratch never kept and needs no manifest entry.
   - Read-only earlier material (iteration 1) at `/work/work/run_3WUWoNiyhC3Y/iter_1/gen_hypo/claude_agent/notes.md`, `literature_review/research_out.json` (14 sources with verified summaries), and round reports under `/work/work/run_3WUWoNiyhC3Y/4_gen_paper_repo/round_reports/...`. Used as reference; iter_1 notes had prose 73/113 (+40) but we use our recomputed 72/114 (+42).

4. Errors and fixes:
   - First Agent call to writer failed with PreToolUse hook error: "The writer allowance needs a subagent_type, so start the Agent tool again with one of consult, local, writer as subagent_type, choosing writer for prose a person reads." → retried with `subagent_type: "writer"`; succeeded (agentId a96e5141a40d2f371, ~62k tokens, 937s).
   - Stack Exchange API custom filter request `filter=withbody,title,creation_date,tags,owner` returned `{"error_id":400, "error_message":"Invalid filter specified"}` (q_pair.json initially 88 B) → fixed by using `filter=withbody` for questions/revisions. Tried `filter=withbody_markdown` on questions and revisions → invalid filter both; fixed by creating custom filter via `/filters/create?include=question.body_markdown...` and using `filter=!nNPvSNP4(R` (URL-encoded `%21nNPvSNP4%28R`). `rev_pair_md.json` also 88 B invalid, not used; both questions rev1 only so question body_markdown is as-posted.
   - `cd scratch` earlier changed shell cwd to scratch; an environment update reported primary working directory was scratch; later `cd /work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent` restored root; environment says primary dir workspace again.
   - Raw-count discrepancy: `check_pair.py` with whitespace collapsed to one space gave 588/697 raw; task requires 504/584. Fixed by deciding raw = non-whitespace visible characters after tags/fences removed; documented and writer's `how_the_request_was_followed` explicitly says "Raw characters count non-whitespace visible characters, so 504 and 584 match the given counts. The taken definition of collapsed whitespace to one space would give other totals."
   - Prose counts: iter1 notes 73/113; ours 72/114 using whitespace-separated tokens outside `<pre>`; decided to use ours and update notes; writer JSON consistently uses 72/114 and +42.
   - Writer output schema/constraint issues still pending: `works_read[*].authors` are strings, must become arrays; work 2 title should be capitalized "Research update: Coding on the Weekends"; hypotheses sentence counts exceed schema max 4 (Idea1 5, Idea2 5, Idea3 7 actual sentences); other fields seem within targets. A length/sentence checker showed:
     - IDEA1 title 6 words; hypothesis 542 chars/87 words/sent 5; why 585/88/sent3; example 839/139/sent4; motivation 425/60/sent3; investigation 1766/259/sent12; success 1280/191/sent7; summary 258/43/sent1; assumptions 5; related [3,4,1,2]; terms 6.
     - IDEA2 title 7 words; hypothesis 619/96/sent5; why 542/84/sent3; example 941/141/sent6; motivation 459/63/sent3; investigation 1908/280/sent13; success 1380/202/sent8; summary 248/38/sent1; assumptions 5; related [3,4,2,1]; terms 6.
     - IDEA3 title 7 words; hypothesis 660/105/sent7; why 607/91/sent3; example 990/154/sent5; motivation 440/67/sent3; investigation 1828/274/sent14; success 1339/200/sent8; summary 280/43/sent1; assumptions 5; related [2,1,3,4]; terms 6.
     - angles: 35, 33, 31 words each. how_followed 860 chars/133 words/sent9. works_read what_it_found lengths 411,416,285,476,293 chars; sentence count checker gave 4,3,3,3,3 due to "U.S." false split on work1 (actual likely 3 sentences).
   - Note that a regex sentence count `[.!?](?=\s|$)` may count abbreviations; but the hypothesis overages are real sentences as read.

5. Problem Solving:
   - Verified pair through Stack Exchange API: both revision 1 only; dates, titles, tags, account; computed code-block/raw/prose/outside/share. Checked 1509657 code 146 exact by stripping tags inside `<pre>`; raw 504 by non-whitespace; 1509701 0/584. Verified shared tags 22.04,kubuntu and specific tags differ.
   - Verified archive metadata (size/time), pre-snapshot API total 408,150.
   - Verified literature claims by opening/fetching pages (two Stack Overflow blogs, ellbur R-bloggers, Calefato arXiv PDF+greps for OR numbers 0.65/2.04/1.10, Ravi PDF). No prior weekday/weekend question-length decomposition found; searched scholarly/general.
   - Settled four candidate starting points to three angles; pairwise check says V1 deciding = who posts (composition), V2 deciding = whether body has any code block, V3 deciding = which specific tag; distinct from refused A (same-asker prose median) and refused C (edits).
   - Invoked writer once with full brief including verbatim shared writing rules, facts, schema, all numbers, per-idea decisions. Writer returned valid JSON prose; extracted from subagent transcript into scratch/writer_out.json (script found message content `"angles"` text block). Need manually fix structural fields (authors arrays; optional capitalization) and reduce hypothesis sentence counts through writer correction (long prose changes should go to writer; name/number/one short phrase corrections allowed ourselves), then validate and write final output.

6. All user messages (actual user-role messages; key content/constraints preserved):
   - Initial task message: "Propose 3 research ideas that answer the user's request." with:
     - `<task>Propose 3 research ideas that answer the user's request.</task>`
     - `<the_change_that_was_asked_for>`: "Swap to the checked pair: Weekday question 1509657 has 146 code-block characters of 504 raw while weekend 1509701 has zero code-block characters of 584 raw, so the pair's code share falls on weekends and decides whether code inflation holds better than the single Sunday example." plus rules: every version is the taken idea WITH this change; change made in full and easy to see; everything change does not touch stays; do not repair other things; versions differ in HOW carry change out in ways that matter; if change cannot be made as asked make nearest thing and say so in how_the_request_was_followed.
     - `<what_was_taken>` full original idea card "Weekend Length Is Mostly Pasted Code Output" (question, hypothesis, why, example 1507802, motivation, assumptions, investigation_approach, success_criteria, terms, summary, related_works).
     - `<already_refused>`: "Same Askers Write Longer Weekend Prose" and "Weekend Questions Get Longer Only Through Edits" — do not propose any of them again (not same in other words, with one part swapped, or stronger version).
     - `<user_original_request>`: "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset." Every idea has to answer it.
     - Output path, JSON Schema full; system reminder about artifact decisions and manifest/README; process isolation / workspace constraints (every file inside workspace; scratch never kept; downloads untrusted and use `-I`; heavy files/manifest decisions; text/code <10MB no decision; delete only redownloadable/regenerable; keep expensive outputs; README restoration section, manifest format `entries:` with `keep:`/`delete:`+source; do not touch `.aii` directory itself); delegation/writing rules (writer subagent, local, consult; writing rules copied word for word; prose not ours).
   - `/usage` style `Settings dialog dismissed` local-command messages (not substantive user feedback).
   - Two restarts: "continue where you left off — the environment this task was running in was restarted... The task's instructions were revised after this conversation received them. Where the version below differs from the one above, follow the version below; the work already done stands." followed by `<TRIAL_FILES>` lists of scratch files and the revised task (same schema/change/taken/refused/user request). The most recent revised task message repeated the whole task with `<TRIAL_FILES>` naming scratch files.
   - No user feedback approving/altering substance beyond those restarts. Agent/writer output is model output, not a user message.

7. Pending Tasks:
   - Fix `scratch/writer_out.json`:
     1. Convert `works_read` `authors` strings to arrays of strings: ["David Gibson"], ["Julia Silge"], ["ellbur"] (or ["ellbur" as author? schema says authors arrays; use ["ellbur"]), ["Fabio Calefato","Filippo Lanubile","Nicole Novielli"], ["Sujith Ravi","Bo Pang","Vibhor Rastogi","Ravi Kumar"]. This is a name/format fix we can do ourselves.
     2. Optionally correct work 2 title to "Research update: Coding on the Weekends" (page title capitalization; short name correction).
     3. Hypotheses must have 2–4 sentences (currently IDEA1 5, IDEA2 5, IDEA3 7). Need condense via a writer correction brief (old hypothesis + desired shortened text; include verbatim writing rules again) or fallback ourselves if writer fails; preserve all required numbers/claims. Do not fail/wait forever.
     4. Possibly trim/adjust `how_the_request_was_followed` to one or two sentences per idea and work 1 `what_it_found` if sentence count 4 (probably "U.S." false split; actual 3). Check schema/any checker.
     5. Validate final object against the JSON Schema (all required keys/types, related works `work` 1..5, terms 2–6, assumptions 2–5, title 4–8 words, question ends `?`, summary one sentence, no claim stronger than hypothesis, numbers consistent: 146/504=0.290, 0/584=0, raw 584−504=+80, outside 358/584, prose 72/114, code share diff −0.290, single Sunday 1507802 0.908).
     6. Write the corrected object to exact `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/.terminal_claude_agent_struct_out.json`.
     7. Produce `README.md` (as if cwd were a GitHub repo: what did, layout lines, how to run, "Restoring removed files" section for every delete entry) and `.aii/manifest.yaml` with `entries:` decisions. `.aii/` is existing empty dir; write file only, do not touch/replace `.aii` itself. Current heavy paths: none in cwd above the 10 MB auto-keep floor except scratch/archive_meta.json 115 KB which is under scratch (excluded/never kept), so manifest can be `entries: []` or mention relevant heavy paths if desired; scratch excluded; no delete entries needed; README restoration section needed only for delete entries (could state none). Must ensure `.venv` not present; do not mention absolute server paths in published README. Everything relevant/final JSON/text stays.
     8. Final task check requires `.terminal_claude_agent_struct_out.json` exists and matches schema.
   - No further data experiment should be built in this step ("Build no data set, train nothing and run no experiment here"); only short look at data is allowed; we already did API verification.

8. Current Work:
   - Immediately before this summary request, I had extracted writer JSON from its transcript and run a checker on `scratch/writer_out.json`. The checker printed structured field stats (above). It showed writer JSON parses (keys angles/works_read/how_the_request_was_followed/ideas; ideas 3, works 5, angles 3), but `authors` types are all `str` and hypotheses sentence counts exceed allowed 2–4.
   - I had also just updated notes.md, verified pair numbers/dates, archive metadata, and recorded works facts. I was about to proceed to fix schema issues (authors arrays, trim hypotheses) and write final JSON/README/manifest.
   - The most recent assistant thought/action output after writer result: "Big picture: writer produced JSON..." etc; next step should use transcript/extracted file; no tools allowed now, but future turns can.

9. Optional Next Step:
   - Continue directly from `scratch/writer_out.json`: convert `authors` to arrays and work2 capitalization; then send a concise writer correction brief (with old hypothesis texts and the 3–4 sentence target, including verbatim writing rules) to shorten the three hypothesis strings while retaining numbers/claims; validate the resulting JSON; write `/work/work/run_3WUWoNiyhC3Y/iter_2/gen_hypo/claude_agent/.terminal_claude_agent_struct_out.json`; then write `README.md` and `.aii/manifest.yaml` (entries: [] or appropriate decision) and ensure `.aii` untouched. Key quote of current checker: "IDEA 1 ... hypothesis: chars=542 words=87 sent=5 ... IDEA 2 ... hypothesis: chars=619 words=96 sent=5 ... IDEA 3 ... hypothesis: chars=660 words=105 sent=7 ... works: ... authors types ['str','str','str','str','str']". The initial preview says output must match schema; last assistant had not yet completed it.

If you need specific details from before compaction (like exact code snippets, error messages, or content you generated), read the full transcript at: /var/aii/slots/28000/agent/claude/projects/-work-work-run-3WUWoNiyhC3Y-iter-2-gen-hypo-claude-agent/00d0c5b0-84d6-406f-b639-1da92ed4ddec.jsonl
Continue the conversation from where it left off without asking the user any further questions. Resume directly — do not acknowledge the summary, do not recap what was happening, do not preface with "I'll continue" or similar. Pick up the last task as if the break never happened.

The messages after this summary are the most recent messages from before compaction, kept verbatim. The summary was written without seeing them, so something it says has not happened yet may already have happened in them.
````

### [9] SYSTEM-USER prompt · 2026-12-29 04:49:53 UTC

```
You are the writer for a research-project ideas JSON. This is a correction request for existing prose written earlier. Return ONLY a valid JSON object (no code fences, no commentary) with exactly these keys: "hypotheses" (array of 3 strings, in idea order 1-3), "terms" (array of 6 objects {term, definition}), "how_the_request_was_followed" (string).

Shared writing rules, copied word for word from my prompt:
- Write it once, in short plain sentences, as you would tell a colleague from another field, and do not go over the wording again: the card people read is written from this by somebody else. Each idea is read alone: no "like the first one". Never claim more in `summary` than in `hypothesis`. Use the field's names and invent none. A special word only where the plain one would be wrong; what it means stands once, in `terms`, never in brackets in the text.
- `related_works`: at least two different works, each with authors and year. First the closest: what it left open and what this idea says that it does not. Then why the answer is still unknown.
- `example`: one real case from start to end, in the words of `hypothesis` and `terms`, as steps "(1) ", "(2) " in time order: what goes in, what is done to it, what comes out, where that differs from what people expect.
- `investigation_approach`: what is there already, with counts; what it costs, in numbers the budgets or the material give; the plan's parts in order, each named, with what it does; how they tell the possible reasons apart; the one real risk. No number that neither material nor an opened page gives.

Facts for these fields, unchanged:
- Ask Ubuntu archive, snapshot 1712475834 (2024-04-07), 408,150 questions created before it.
- Checked pair: weekday question 1509657 (Friday 2024-04-05 23:10:59 UTC, same account 217641 SaidbakR, tags 22.04, kubuntu, kde, plasma) has 146 code-block characters of 504 raw characters, 358 outside-code characters, 72 prose words, code share 146/504 = 0.290 (29.0%). Weekend question 1509701 (Saturday 2024-04-06 17:08:00 UTC, same account, tags networking, 22.04, kubuntu, network-manager, internet) has zero code-block characters of 584 raw characters, 584 outside-code characters, 114 prose words, code share 0/584 = 0. Both have one body revision only, so as-posted = archived body. Weekend minus weekday: raw 584 - 504 = +80; code-block 0 - 146 = -146; outside-code 584 - 358 = +226; prose 114 - 72 = +42; code share 0 - 0.290 = -0.290. Raw characters = non-whitespace visible characters after markup tags and code fences removed; a convention that collapses whitespace runs to one space would give other totals. The single Sunday example 1507802 had code share 0.908 (90.8%).
- The pair's code share falls on weekends (0.290 weekday to 0 weekend) and decides whether code inflation holds better than the single Sunday example.

Current hypothesis texts to shorten (schema: 2 to 4 plain sentences each):
H1: "In the pooled Ask Ubuntu archive, weekend questions have higher raw characters and code share than weekday questions. This difference comes from different askers posting at weekends rather than the same asker pasting more code. Within same-account pairs sharing a tag, weekend code share falls. The checked pair shows weekday code share 0.290 (146 code-block characters of 504 raw) and weekend code share 0 (zero of 584 raw). Weekend raw excess of 80 is carried by outside-code characters (+226) and prose words (+42), not code blocks (-146)."
H2: "Weekend raw-character excess in the Ask Ubuntu archive is a mixture of two strata by whether the as-posted body contains a code block. In the code-block stratum, weekend bodies exceed weekday bodies in code-block characters and code share. In the zero-code stratum, weekend bodies are longer through outside-code characters and prose words alone. The checked pair shows the zero-code weekend pattern. Question 1509701 (zero code-block characters of 584 raw, code share 0) exceeds question 1509657 (146 of 504, code share 0.290) by 80 raw characters from outside-code text (+226) and prose (+42), not code blocks (-146)."
H3: "Weekend raw-character excess and code share in the Ask Ubuntu archive follow specific tags rather than the weekend day. Within a troubleshooting tag, weekend questions have higher code share than weekday questions in the same tag. Within a setup tag such as networking, weekend code share is zero and excess is outside-code text and prose. The checked pair shares only broad tags 22.04 and kubuntu, while specific tags differ entirely. Weekday tags kde and plasma carry code share 0.290 (146 of 504 raw). Weekend tags networking, network-manager and internet carry code share 0 (zero of 584 raw). Pooled weekend code inflation reflects weekend tag composition."

Changes required to the hypotheses:
- H1: cut from 5 sentences to 3 sentences, about 75 words. Keep the pooled comparison (weekend raw characters and code-block characters higher than weekday, while prose words and outside-code characters not higher), the claim that pooled excess comes from different askers posting on weekends rather than the same asker pasting more code, the reversal within same-account shared-tag pairs (weekend code share falls), and the checked pair numbers: weekday 0.290 (146 of 504), weekend 0 (zero of 584), raw excess +80 carried by outside-code +226 and prose +42, not code blocks -146.
- H2: cut from 5 sentences to 3 sentences, about 80 words. Keep the two strata by whether the as-posted body contains a code block; code-block stratum weekend bodies exceed weekday in code-block characters and code share; zero-code stratum weekend bodies longer through outside-code characters and prose words alone; the checked pair is the zero-code weekend case with the same numbers (weekend 0 of 584 vs weekday 146 of 504, code share 0 vs 0.290, raw +80, outside-code +226, prose +42, code blocks -146).
- H3: cut from 7 sentences to 4 sentences, about 85 words. Keep: weekend raw excess and code share follow specific tags rather than weekend day; within a troubleshooting tag weekend questions have higher code share than weekday questions in the same tag; within a setup tag such as networking weekend code share is zero and excess is outside-code text and prose; checked pair shares only broad tags 22.04 and kubuntu while specific tags differ (weekday kde and plasma, 146 of 504, code share 0.290; weekend networking, network-manager and internet, zero of 584, code share 0), and pooled weekend code inflation reflects weekend tag composition. Keep "the tag stratum decides whether code inflation holds better than the single Sunday example (0.908)" or equivalent.

Current term definitions (same in all three ideas) to make each exactly ONE plain sentence:
- weekend: "Saturday or Sunday by UTC date in CreationDate. Monday through Friday is weekday. Question 1509701 was created Saturday 2024-04-06 17:08:00 UTC, so it is a weekend question. A positive weekend-minus-weekday difference in a body measure favours longer weekend bodies."
- as-posted body: "Body text in the question's first body revision (PostHistory type 2), before any edits. Questions 1509657 and 1509701 each have one revision only, so the as-posted body equals the archived Posts body. All character and word counts are drawn from this text."
- prose words: "Whitespace-separated tokens counted in visible body text after stripping markup and removing all code and output blocks. Question 1509657 has 72 prose words and question 1509701 has 114. Weekend minus weekday is 114 - 72 = +42, where a positive value favours longer weekend prose."
- code block: "Text inside <pre> elements in rendered HTML or inside fenced and indented blocks in Markdown, with characters counted after removing tags, fences and whitespace. Question 1509657 has 146 code-block characters and question 1509701 has zero. Weekend minus weekday is 0 - 146 = -146, where a negative value favours more weekday code."
- raw characters: "Non-whitespace visible characters remaining after markup tags and code fences are removed. Question 1509657 has 504 raw characters (358 outside code blocks) and question 1509701 has 584 (584 outside code blocks). Weekend minus weekday raw is 584 - 504 = +80 and outside-code is 584 - 358 = +226. A positive value favours longer weekend bodies."
- code share: "Code-block characters divided by raw characters. Question 1509657 has code share 146/504 = 0.290 (29.0%) and question 1509701 has 0/584 = 0.000. Weekend minus weekday is 0.000 - 0.290 = -0.290, so code share falls on weekends in this pair. The single Sunday example 1507802 had code share 0.908 (90.8%). A positive value favours more code-heavy weekend bodies."

Changes required to terms:
- Rewrite all six definitions as EXACTLY ONE plain sentence each (about 35 to 55 words), using commas, semicolons and dashes inside that single sentence instead of several sentence-ending periods. Keep the term name, the definition, every formula, every worked real number above, and which side a positive value favours. Do not drop the single Sunday example 0.908 from code share, and do not drop the 1509701 date from weekend, the one-revision facts from as-posted body, the 72/114 values from prose words, the 146/zero/-146 from code block, or the 504/584/358/+80/+226 values from raw characters.
- The six terms must stay in this order: weekend, as-posted body, prose words, code block, raw characters, code share.

Current "how_the_request_was_followed" text to shorten:
"Each idea replaces the single Sunday example (question 1507802, code share 0.908) with the checked account-tag pair. Weekday question 1509657 has 146 code-block characters of 504 raw characters (code share 0.290) and weekend question 1509701 has zero code-block characters of 584 raw characters (code share 0). The pair's code share falls from 0.290 to 0, with raw excess 584 minus 504 = +80. Raw characters count non-whitespace visible characters, so 504 and 584 match the given counts. The taken definition of collapsed whitespace to one space would give other totals. Idea 1 carries the pair's fall into a pooled-versus-paired between-asker composition claim. Idea 2 carries it into a code-block-presence stratum split. Idea 3 carries it into a specific-tag stratum split. The pair decides whether code inflation holds better than the single Sunday example."

Changes required to how_the_request_was_followed:
- Rewrite to about 120 words, with one short sentence saying all three ideas swap the worked example to the checked pair, then one sentence for each idea explaining what it carries (Idea 1 pooled-versus-paired between-asker composition claim; Idea 2 code-block-presence stratum split; Idea 3 specific-tag stratum split), plus the raw-count convention and the final sentence that the pair decides whether code inflation holds better than the single Sunday example.
- Keep all numbers: weekday 1509657 146 code-block characters of 504 raw (code share 0.290), weekend 1509701 zero of 584 raw (code share 0), raw excess 584 - 504 = +80, single Sunday example 1507802 code share 0.908.
- State raw characters count non-whitespace visible characters so 504 and 584 match, and say that collapsing whitespace runs to one space would give other totals (do not call that "the taken definition").

Return only the JSON object with keys hypotheses, terms, how_the_request_was_followed.
```
