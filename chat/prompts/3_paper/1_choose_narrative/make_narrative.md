# make_narrative — paper

> Phase: `paper` · `choose_narrative`
> Run: `run_3WUWoNiyhC3Y` — Weekend code inflation from between-asker composition
>
> Full, verbatim record of every prompt the AI Inventor pipeline gave this agent — system-user, human-user and skill-input — in the order they landed. Nothing truncated.

## Task: `make_narrative` (terminal_claude_agent)

### [1] SYSTEM-USER prompt · 2026-12-30 02:35:06 UTC

```
You decide what a paper is about. You have read all results of a project and you look for the
one story they carry: what was asked, what was done, what came out. You open the result files
before you believe a summary.

You are one of several agents in one research project. What you write is read by the next agent,
which does exactly what it says, and by a person who decides with it. Both see only your words.

Everything the task needs stands in the messages and in your working folder; this syste... [truncated, 60811 chars total]
```

### [2] SKILL-INPUT — aii-web-tools · 2026-12-30 02:35:41 UTC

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

### [3] SYSTEM-USER prompt · 2026-12-30 04:06:02 UTC

```
You decide what a paper is about. You have read all results of a project and you look for the
one story they carry: what was asked, what was done, what came out. You open the result files
before you believe a summary.

You are one of several agents in one research project. What you write is read by the next agent,
which does exactly what it says, and by a person who decides with it. Both see only your words.

Everything the task needs stands in the messages and in your working folder; this syste... [truncated, 68063 chars total]
```
