# Reproducing the 30 September 2026 Ask Ubuntu dump check

This document gives the steps actually used to produce this artifact from the published repository on Ubuntu-style Linux. It reproduces provenance verification, the Posts and PostHistory scans, calibration, the parser audit, the count rules, gate assembly, and the independent re-derivation. Every path below is relative to the artifact folder unless marked as an `aii-json` skill path.

## 1. Get the artifact and enter its folder

Clone the public GitHub repository that holds this artifact, then change into the published artifact folder (the folder containing `method.py`). No server path or workspace folder name is needed. Run every command below from that folder.

The run used Ubuntu-style Linux with Bash, `uv` 0.6.14 on the path, and CPython 3.12.14; a Git client is required for the clone step. No extra Ubuntu packages were installed. The run was CPU only: the allocation was 2 vCPUs, 16 GB RAM, 100 GB disk, no GPU and no VRAM. It used no model checkpoint and no GPU call.

## 2. Create the virtual environment and install pinned libraries

The actual setup command is:

```bash
bash install.sh
```

`install.sh` runs:

```bash
uv venv .venv --python=3.12
uv pip install --python .venv/bin/python -r requirements.lock
```

Use `uv` and `.venv/bin/python`; do not use `pip`. `pyproject.toml` requires Python `>=3.12` and pins the same packages as `requirements.lock`. The 20 installed versions are:

```text
backports-zstd==1.9.0
brotli==1.2.1
certifi==2026.11.20
charset-normalizer==3.5.3
idna==3.22
inflate64==1.1.1
loguru==0.8.0
lxml==6.2.1
markdown==3.11.5
multivolumefile==0.2.3
numpy==2.6.0
psutil==7.2.2
py7zr==1.1.5
pybcj==1.0.8
pycryptodome==4.8.1
pyflakes==4.1.0
pyppmd==1.3.3
requests==2.34.2
texttable==1.7.7
urllib3==2.8.1
```

The main libraries used are numpy 2.6.0, requests 2.34.2, py7zr 1.1.5, lxml 6.2.1, Markdown 3.11.5 and loguru 0.8.0.

## 3. Downloads, variables and archive identity

No API key, token, secret environment variable, model download or checkpoint is needed. The run needs ordinary network access to archive.org. `method.py` itself sets BLAS, OpenMP, MKL and NUMEXPR thread counts to 1 and enforces CPU-only memory and CPU-time limits.

The method requests archive.org metadata for item `stackexchange_20260930`, finds member `askubuntu.com.7z`, and requires the pinned metadata size 1,150,048,747 bytes, SHA-1 `9180981127c1df58b1380ed3b110550ee320f522` and timestamp 1791750892. The downloaded archive has the same size and SHA-1; its recorded SHA-256 is `b4b09bbb780b04dfcb2a7938a09c5108126b83afcc84f439454b6ee8e62d7ff6`. The download uses HTTP Range requests in 549 chunks of at most 2,097,152 bytes with 24 workers.

`py7zr` extracts `Posts.xml` (1,464,654,738 bytes, SHA-256 `02a7e2bfaafc07d329e5e1b0f081632c4bca3031654f022b4881569af3541247`) and `PostHistory.xml` (3,047,129,812 bytes, SHA-256 `b2abadad975946c482b77ac522e557c9490227ae98f35bd5aedf4cbe71c58af5`). Their extracted sizes match the archive member listing. After size/hash verification, each file is split into row-aligned standalone XML parts below 100 MB each: 15 parts under `data/extracted/Posts.xml.parts/` and 31 parts under `data/extracted/PostHistory.xml.parts/`. One original header, all row regions in part order and one footer reconstruct the original bytes, size and SHA-256 exactly; `results/xml_split_parts.json` records each part and header/footer hash. The original single XML files are deleted only after that verification, the archive and chunk parts are deleted after extraction verification, and the split parts remain under `data/extracted/`.

## 4. Commands to run, in order

Run these from the artifact folder:

```bash
bash install.sh
.venv/bin/python tests/test_units.py
.venv/bin/python method.py
.venv/bin/python -I results/rederive_release_check.py
```

`tests/test_units.py` tests counting, SHA ordering, tolerance agreement, lowest type-2 selection, route logic, and byte-exact row-aligned XML splitting with single-file-versus-parts scan parity; it passes and ends with `ALL UNIT TESTS PASSED`.

`method.py` performs the full experiment. The clean final run before the split post-processing took 1206.34 seconds of wall time: download 1039.32 seconds, extraction 65.98 seconds, Posts scan 20.42 seconds, PostHistory scan 32.46 seconds, calibration 0.004 seconds and parser-audit computation 41.34 seconds. It wrote `full_method_out.json` and the result files under `results/`. Afterward the verified XML files were split separately in this workspace in about 37 seconds; the stored outputs were rebuilt from saved experiment results while keeping those original run timings. A fresh run of the updated repository method performs the split inside the extraction phase, so its extraction time includes that additional split work. The method removes the archive and its chunk parts after extraction verification.

The independent check needs about 231 seconds (230.72 seconds measured). It reads the original-size XML sources from either single files or verified row-aligned parts with the standard library plus python-markdown and uses its own HTML counter, recomputes the counts, calibration, audit and gates, compares 119 fields against `full_method_out.json`, and writes `results/independent_check.json`. It matched all 119 fields with zero discrepancies. It is verification only, not a gate input.

After `full_method_out.json` exists, regenerate the two smaller outputs and validate the schema with these optional commands:

```bash
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_format_mini_preview.py --input full_method_out.json
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py --format exp_gen_sol_out --file full_method_out.json
```

The first command writes `mini_method_out.json` and `preview_method_out.json`. The second validates `full_method_out.json` against `exp_gen_sol_out`.

## 5. Fixed settings, seeds and controls

- Count gate: eligible questions are Posts rows with post type 1 and CreationDate before epoch 1712475834 (2024-04-07 07:43:54 UTC), excluding artificial post ids 1000000001 and 1000000010. The required count is exactly 408,150.
- Calibration questions: 1509657 is expected weekday Friday 2024-04-05 UTC with owner 217641, tags 22.04, kde, kubuntu and plasma, and code-block 146, raw 504, outside-code 358, prose 72 and code share 0.290. Question 1509701 is expected weekend Saturday 2024-04-06 UTC with owner 217641, tags 22.04, internet, kubuntu, network-manager and networking, and code-block 0, raw 584, outside-code 584, prose 114 and code share 0. Each question has 16 checks.
- Parser audit: seed 20261229, sample size 200, one selection per eligible single-body-revision question id. Selection orders ids by SHA-256 of the string `20261229:<question Id>` ascending with a question-id tie-break and takes the first 200. A match allows at most 2 code-block characters difference, at most 2 raw characters difference and at most 1 prose word difference. The gate needs at least 190 matches.
- Body route and counting convention: the lowest-Id PostHistory type-2 row is the as-posted body; when it is the only body revision, Posts body HTML is measured; otherwise the initial Markdown text is rendered with python-markdown fenced_code. The `block_only` count and renderer are in `src/measures.py`.
- Protocol bootstrap thresholds (10,000 draws at seed 20261229) are fixed settings in the shared protocol but are not exercised because no weekday-weekend contrast or bootstrap is run.

All seeds, constants and tolerances are in `src/config.py`; the manifest `.aii/manifest.yaml` has no entries and no delete entries; the row-aligned split XML parts need no decision.

## 6. Outputs, key numbers and where they appear

`full_method_out.json` is at the artifact folder root, contains 357,567 bytes, and has SHA-256 `b1eef2a661a3c453be3f261e9464b59bfb115589d319e40dc4a244a4ac34592d`. Its top-level `metadata` and `datasets` fields carry 213 examples, including the summary and calibration/audit records. `mini_method_out.json` and `preview_method_out.json` are smaller derived views of the same file.

The result files in `results/` include `archive_identity.json`, `archive_download_record.json`, `archive_members.json`, `extracted_members.json`, `xml_split_parts.json`, `posts_count_rules.json`, `posts_count_rules.csv`, `posthistory_diagnostics.json`, `calibration_pair.json`, `parser_audit.json`, `parser_audit.csv`, `summary.json`, `gates_verdict.json`, `checks.txt`, `settings.json` and `independent_check.json`.

The headline results are repeated in the README sections Provenance, Posts census and count rules, Calibration, Parser audit, and Gates and verdict, and in `metadata.checks`, `metadata.gates`, `metadata.outcome` and `metadata.deviations` of `full_method_out.json`; `results/gates_verdict.json` and `results/checks.txt` repeat the verdict and checks. The numbers are:

- Provenance passes: archive size and SHA-1 match pinned values, and extracted member sizes and hashes are recorded.
- Calibration passes: both fixed questions reproduce 16 of 16 expected checks each.
- The primary parser audit passes: 194 of 200 audited questions agree from a pool of 190,184, above the gate of 190. Six mismatches are listed; two other audit masks here give the same pool, sample and 194 agreements.
- The protocol count gate fails: the eligible count is 408,157, seven above the required 408,150. No listed rule variant reaches 408,150 and no variant has absolute difference seven from 408,157.
- The protocol conjunction is false, so the formal verdict is `cannot_tell` and the outcome is `measurement_route_pass_protocol_count_gate_fail_count_408157_unexplained`.
- No weekday-weekend contrast, bootstrap or other dump release was run.

This artifact step produced no paper. The paper-facing result fields are the structured output's summary and the README sections named above.

## 7. Deviations and limits to disclose

The artifact verifies only release `stackexchange_20260930`, not the ten-release sweep. No weekday-weekend contrast or bootstrap is run. Calendar-day boundary counts and exact-epoch counts are supplementary nonprotocol diagnostics. The primary audit mask follows the protocol wording while two sensitivity masks are reported and, here, all three select the same pool and sample. Artificial post ids 1000000001 and 1000000010 are absent. The protocol count gate fails by seven. The extracted XML is stored as published row-aligned standalone parts under `data/extracted/<member>.parts/`, each below 100 MB; the original single XML files were removed after exact reconstruction verification.

## 8. Restoring removed files

The manifest `.aii/manifest.yaml` has no entries and no delete entries. The verified XML stays as row-aligned standalone parts under `data/extracted/Posts.xml.parts/` (15 parts) and `data/extracted/PostHistory.xml.parts/` (31 parts), each below 100 MB and totaling 4,511,798,418 bytes; these parts are published in the repository. The original single XML files (`data/extracted/Posts.xml` and `data/extracted/PostHistory.xml`) were removed after the parts were verified to reconstruct their original bytes, size and SHA-256. The compressed archive `scratch/download/askubuntu.com.7z` and its chunk directory are created during the method run and deleted after extraction verification. Running `.venv/bin/python method.py` downloads the archive again from archive.org item `stackexchange_20260930`, extracts both XML files, splits and verifies them, and checks their pinned size, SHA-1 and metadata timestamp. Running `bash install.sh` restores the environment under `.venv`. No other removed file needs a separate download command.
