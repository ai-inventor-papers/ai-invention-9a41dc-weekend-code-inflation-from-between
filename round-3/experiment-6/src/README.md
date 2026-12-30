# Validation of the 30 September 2026 Ask Ubuntu dump passes provenance but fails the count gate

This repository runs single-release instrument validation for the official Ask Ubuntu data dump dated 30 September 2026. The wider research project asks whether people ask longer questions at weekends on a public question-and-answer site, but this artifact checks only archive provenance, two fixed calibration questions, a 200-question parser audit, and all listed question-count rules for one release. No weekday-weekend contrast, no bootstrap, and no other dump release is run here.

## Provenance

The archive.org item is `stackexchange_20260930` and the archive file is `askubuntu.com.7z`, pinned at 1,150,048,747 bytes with SHA-1 `9180981127c1df58b1380ed3b110550ee320f522` and metadata timestamp 1791750892. The download used 549 Range chunks of at most 2,097,152 bytes with 24 workers, and the downloaded SHA-1 matched the pinned value. SHA-256 was recorded as `b4b09bbb780b04dfcb2a7938a09c5108126b83afcc84f439454b6ee8e62d7ff6`. Extraction with py7zr produced `Posts.xml` (1,464,654,738 bytes, SHA-256 `02a7e2bfaafc07d329e5e1b0f081632c4bca3031654f022b4881569af3541247`) and `PostHistory.xml` (3,047,129,812 bytes, SHA-256 `b2abadad975946c482b77ac522e557c9490227ae98f35bd5aedf4cbe71c58af5`). Extracted sizes matched the archive member listing. After verification, each XML file was split into row-aligned standalone parts below 100 MB each (15 parts for `Posts.xml`, 31 for `PostHistory.xml`), and the original single files were removed. Archive metadata, archive download, extraction and split-source provenance checks all passed.

## Posts census and count rules

The `Posts.xml` source (stored as 15 row-aligned parts) holds 972,849 rows, of which 425,349 have question post type 1. Neither artificial post id 1000000001 nor 1000000010 appears, so raw and artificial-excluded counts are equal. The protocol-eligible count before the cutoff epoch 1712475834 (2024-04-07 07:43:54 Coordinated Universal Time (UTC)) is 408,157. The protocol requires exactly 408,150, so the count gate fails: the observed count is seven above the required value. No listed rule variant reaches 408,150, and no variant has absolute difference seven from 408,157. Question epochs range from 2009-01-08 to 2024-04-07, with question ids from 1 to 1,509,739.

## Calibration

Two calibration questions reproduce their fixed expectations exactly, with 16 true checks out of 16 for each. Question 1509657 is a weekday (Friday 2024-04-05 UTC) post with tags 22.04, kde, kubuntu, plasma, and measures are code-block 146 characters, raw 504, outside-code 358, prose words 72, code share rounded to 0.290. Question 1509701 is a weekend (Saturday 2024-04-06 UTC) post with tags 22.04, internet, kubuntu, network-manager and networking, and measures are code-block 0, raw 584, outside-code 584, prose words 114, code share 0. Both questions had only one initial type-2 body revision in PostHistory, so the as-posted body route used Posts body HTML directly.

## Parser audit

The audit drew 200 question ids from the pool of 190,184 single-body-revision questions, ordered by SHA-256 of the string `'20261229:<question Id>'` ascending with question-id tie-break. The primary mask, route-consistent-single mask and strict-type-2-only mask give the same pool, the same sample ids and the same fingerprint. Of 200 audited questions, 194 agree within tolerance (code-block difference at most 2 characters, raw difference at most 2 characters, prose difference at most 1 word). The agreement gate requires at least 190, so the parser audit passes. Six mismatches (question ids 1071847, 1334171, 1404105, 1068664, 898718, 1456329) have mismatch reason counts 2 code-block differences, 4 raw differences and 6 prose differences, with zero missing Posts rows and zero missing type-2 text rows. The audit sample fingerprint is `ecac19e3df62277af1b7fe74d98a56e25e99525a59efc23b51000a8a691386e8`.

## Gates and verdict

Provenance verified: pass. Calibration exact: pass. Parser audit: pass. Protocol count gate: fail. The protocol conjunction is therefore false, and the formal verdict is "cannot tell." Because the count gate failed, the protocol stop rule returns "cannot tell" and no weekday-weekend contrast is run.

## Repository layout

- `method.py` sets BLAS, OpenMP, MKL and NUMEXPR thread counts to 1, caps address-space memory at 12 GiB and CPU time at 7200 seconds, calls `src.experiment.main`, and writes `full_method_out.json` at workspace root.
- `src/config.py` pinned protocol constants and paths.
- `src/measures.py` shared `block_only` HTMLParser counter and Markdown renderer with self-test.
- `src/utils.py` JSON writing, SHA and fingerprint helpers, logging setup.
- `src/download.py` archive.org metadata verification and chunked Range download.
- `src/extract.py` archive member listing, py7zr extraction, size and hash verification, row-aligned XML splitting below 100 MB per part, and archive/download-part cleanup.
- `src/xmlparts.py` row-aligned XML splitter, split manifest writer and single-file-or-parts source resolution.
- `src/scan.py` lxml streaming Posts census and PostHistory diagnostics over either a single XML file or sorted `part_*.xml` files.
- `src/audit.py` candidate masks, SHA-ordered sample selection and tolerance comparison.
- `src/calibration.py` 16-check calibration evaluation and as-posted route.
- `src/gates.py` count-rule table, rule sensitivity and gate assembly.
- `src/outputs.py` checks, summary, gates verdict, example builder and full output builder.
- `src/experiment.py` orchestration from step 0 through step 8.
- `tests/test_units.py` unit tests for counting, SHA ordering, tolerance agreement, lowest type-2 and route logic.
- `results/` holds evidence files: `archive_identity.json`, `archive_download_record.json`, `archive_members.json`, `extracted_members.json`, `xml_split_parts.json`, `posts_count_rules.json`, `posts_count_rules.csv`, `posthistory_diagnostics.json`, `calibration_pair.json`, `parser_audit.json`, `parser_audit.csv`, `summary.json`, `gates_verdict.json`, `checks.txt`, `settings.json`, `independent_check.json`, `final_title.txt` and `final_summary.txt`.
- `results/rederive_release_check.py` independent re-derivation script using only the Python standard library plus python-markdown, with its own HTMLParser counter. It recomputes counts, calibration, audit rows, rule sensitivity and gates from the extracted XML sources (single files or row-aligned parts), compares 119 fields against `full_method_out.json`, and matched all 119 with zero discrepancies. Run time is about 231 seconds.
- `logs/` run logs including `fresh_method.stdout`, `method.log`, `unit_tests.log`, `xml_split.log`, `rederive.stdout`, `rebuild_after_split.log` and `final_checks.log`.
- `data/extracted/Posts.xml.parts/` (15 parts) and `data/extracted/PostHistory.xml.parts/` (31 parts) hold row-aligned standalone XML files below 100 MB each; together they contain 4,511,798,418 bytes, and one original header, all row regions and one footer reconstruct each original member.
- `.aii/manifest.yaml` has no entries and no delete entries; the split XML parts need no decision.

## How to run

From the repository root with uv installed:

```bash
bash install.sh
```

This creates `.venv` with Python 3.12 and installs the pinned packages: numpy 2.6.0, requests 2.34.2, py7zr 1.1.5, lxml 6.2.1, Markdown 3.11.5 and loguru 0.8.0, plus their pinned transitive packages listed in `requirements.lock`.

Run unit tests:

```bash
.venv/bin/python tests/test_units.py
```

Run the full experiment:

```bash
.venv/bin/python method.py
```

The method fetches archive.org metadata, downloads the 1,150,048,747-byte archive in 549 chunks, extracts `Posts.xml` and `PostHistory.xml`, verifies their sizes and hashes, splits them into row-aligned standalone XML parts below 100 MB each, scans all parts, computes calibration, audit and gates, writes all results and `full_method_out.json`, and removes the archive and chunk parts after verification. A clean run before the row-aligned split took about 1206 seconds of wall time: download 1039 seconds, extraction 66 seconds, Posts scan 20 seconds, PostHistory scan 32 seconds, calibration under 1 second, parser-audit computation 41 seconds. The verified files were then split separately in this workspace in about 37 seconds; the stored output was rebuilt from saved results and keeps those original run timings. A fresh run of this updated method performs the split inside extraction, so its extraction phase includes that extra split time. The run uses CPU only.

Run the independent re-derivation check:

```bash
.venv/bin/python -I results/rederive_release_check.py
```

This writes `results/independent_check.json` and takes about 231 seconds.

## Restoring removed files

The manifest `.aii/manifest.yaml` has no entries and no delete entries. The verified XML is kept as row-aligned standalone parts under `data/extracted/Posts.xml.parts/` (15 parts) and `data/extracted/PostHistory.xml.parts/` (31 parts), each below 100 MB and totaling 4,511,798,418 bytes; these split parts are published in the repository. The original single XML files were removed after the parts were verified to reconstruct the original member bytes, size and SHA-256, and the split manifest records every part and header/footer hashes. The compressed archive `scratch/download/askubuntu.com.7z` and its chunk directory were created during the method run and deleted after extraction verification. Rerunning `.venv/bin/python method.py` downloads the archive again from the archive.org item `stackexchange_20260930`, extracts both XML files, splits and verifies them, and checks their pinned size, SHA-1 and metadata timestamp. Running `bash install.sh` restores the Python environment under `.venv`. No other removed file needs a separate download command.