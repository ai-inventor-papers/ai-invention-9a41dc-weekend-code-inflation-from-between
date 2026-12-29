# Reproducing the Ask Ubuntu weekday-versus-weekend question profile

These instructions reproduce the exact files and numbers recorded for this artifact. All commands run from the artifact root, the folder containing this README-style documentation; every path below is relative to that folder. The recorded run used Debian GNU/Linux 12 (bookworm), but the commands are portable to Ubuntu when the same tools and CPython version are available.

## 1. Getting the artifact

The workspace is published as one folder of a public GitHub repository. Clone that repository using its published URL, then change into the artifact folder that contains `README.md`. The remaining commands use relative paths only. No files outside this folder are needed.

## 2. System tools, Python and the virtual environment

The recording container provided these tools; no extra OS packages were installed by the artifact, and the Python packages are installed as binary wheels so no compiler is required:

- GNU bash 5.2.15
- curl 7.88.1
- uv 0.6.14
- CPython 3.12.14 (`python3 --version` reported `Python 3.12.14`)
- CPU-only container: 2 CPUs (cgroup quota `200000 100000`), 16 GiB RAM, 100 GB disk budget, no GPU

On an Ubuntu host, provide `bash`, `curl`, `uv` 0.6.14 and a CPython 3.12 interpreter; the commands below select it through uv. Create the virtual environment and install every pinned dependency from `pyproject.toml`:

```bash
uv venv .venv --python=3.12
uv pip install --python .venv/bin/python -r pyproject.toml
```

`pyproject.toml` lists all 17 installed distributions at exact versions. For verification, run:

```bash
uv pip freeze --python .venv/bin/python
```

The recorded environment resolved exactly these versions (the same list as `pyproject.toml`):

```
backports-zstd==1.9.0
brotli==1.2.1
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
pyppmd==1.3.3
python-dateutil==4.0.0
scipy==1.18.1
texttable==1.7.7
tzdata==2026.6
```

Use `uv` only; do not use `pip`.

## 3. Downloads, extractor environment and external values

No API keys, environment variables, or model checkpoints are needed. Only two public Internet Archive URLs are read:

- Archive: `https://archive.org/download/stackexchange/askubuntu.com.7z` saved to `scratch/askubuntu.com.7z`. Expected size 1,071,610,861 bytes; MD5 `eb73b916968b8580e10f208941991eb3`; SHA-1 `15102a3bfa4578cd67ed34df8952ed5064184c7a`; Internet Archive file mtime epoch `1712475834` (2024-04-07 07:43:54 UTC).
- Internet Archive metadata: `https://archive.org/metadata/stackexchange` saved to `scratch/meta/ia_meta.json`. Its subject is `Stack Exchange Data Dump - 2024-04-02`.

Create directories and download the two files (the recorded full download took about 73 seconds):

```bash
mkdir -p scratch/dump scratch/meta logs results
curl -L --fail --retry 3 --continue-at - -o scratch/askubuntu.com.7z "https://archive.org/download/stackexchange/askubuntu.com.7z"
curl -L --fail --retry 3 -o scratch/meta/ia_meta.json "https://archive.org/metadata/stackexchange"
```

Extract only the two needed members, `Posts.xml` and `PostHistory.xml`, into `scratch/dump/`; the recorded extraction took 43.5 seconds and produced `Posts.xml` (1,400,891,844 bytes) and `PostHistory.xml` (2,900,187,244 bytes). The extraction code used by `restore.sh` is:

```bash
.venv/bin/python -I - <<'PY'
from pathlib import Path
from py7zr import SevenZipFile

out = Path("scratch/dump")
out.mkdir(parents=True, exist_ok=True)
with SevenZipFile("scratch/askubuntu.com.7z") as z:
    names = set(z.getnames())
    targets = ["Posts.xml", "PostHistory.xml"]
    missing = [t for t in targets if t not in names]
    if missing:
        raise SystemExit(f"archive is missing expected members: {missing}")
    z.extract(path=str(out), targets=targets, recursive=False)
PY
```

Run Python on these untrusted extracted files with `-I`; do not run an interpreter from inside `scratch/dump/`.

## 4. Running the pipeline

From a fresh clone, the single canonical command is:

```bash
bash restore.sh
```

`restore.sh` creates `.venv` if absent, runs the pinned `uv pip install --python .venv/bin/python -r pyproject.toml` install, downloads the archive and metadata only if absent, extracts only the two XML members if absent, and finally runs `exec .venv/bin/python -I method.py "$@"`. The recorded full pipeline was launched equivalently as:

```bash
.venv/bin/python -I method.py > logs/full_run.stdout.log 2>&1
```

Defaults used for the protocol are fixed: `--dump-dir scratch/dump`, `--results-dir results`, `--checkpoint-dir checkpoints`, `--full-out full_method_out.json`, `--bootstrap-draws 10000`, `--seed 20261229`, `--min-day 500`, `--expected-questions 408150`. The snapshot constant is epoch 1712475834 and the character threshold is 20 characters; the remaining gate limits are fixed in `method.py`. If naming the flags explicitly, the command is:

```bash
.venv/bin/python -I method.py --dump-dir scratch/dump --results-dir results --checkpoint-dir checkpoints --full-out full_method_out.json --bootstrap-draws 10000 --seed 20261229 --min-day 500 --expected-questions 408150
```

The pipeline sets `RLIMIT_AS` to 12 GiB and `RLIMIT_CPU` to 21,600 seconds. Recorded peak resident memory was about 655 MB. The uncached full pipeline took 494.9 seconds (about 8.25 minutes; measured before deterministic gzip checkpoint serialization was added, a change that only affects the stage-2 text checkpoint write/read) including: archive checksum verification about 3 s; stage 1 streaming Posts.xml 17.1 s (945,111 rows, 414,451 eligible questions, weekday 309,157, weekend 105,294); stage 2 streaming PostHistory.xml 44.1 s (3,092,126 rows scanned, 2,113,505 question rows, routes html 194,770, markdown 219,681, fallback 0, audit pool 194,770); stage 3 counting 223.5 s (414,451 counted, 219,681 Markdown-rendered, raw-zero 5); stage 4 resampling 203.2 s (10,000 draws saved to `checkpoints/stage4_boot.npz`); output writing about 3 s. The stage-2 type-2 texts are stored as a deterministic gzip-compressed pickle `checkpoints/stage2_texts.pkl.gz` (about 74 MB; the digest is SHA-256 of the uncompressed pickle payload). Other stage checkpoints are npz/JSON files of 15 MB or less. Checkpoints make later runs resumable; after the gzip migration the final checkpoint-resumed rerun took about 10 seconds (method log 9.5–9.8 s), including deterministic decompression, payload digesting and unpickling of the compressed stage-2 texts.

## 5. Tests, verifier and independent audit

Run these commands against the final files:

```bash
.venv/bin/python code/test_extractor.py
.venv/bin/python code/test_analysis.py
.venv/bin/python code/verify_bootstrap.py
.venv/bin/python -I results/independent_audit.py
```

Recorded outcomes:

- Extractor unit tests PASSED.
- Analysis unit tests PASSED.
- `code/verify_bootstrap.py` reran all 10,000 draws in 258.726 seconds on the final check (an earlier isolated rerun took 210.844 seconds); both saved bootstrap arrays were exactly equal (maximum absolute difference 0.0), CI differences were 0.0, and the data fingerprint was `1d44efe19bd2b6a7cc44ec32f4d492373b150f7ae91a1ed891b48979fcdc17e9`.
- `results/independent_audit.py` reads the raw per-question CSV, saved bootstrap draws, all 200 audit rows, calibration evidence, raw Internet Archive metadata and the archive directly; it uses a separate pure-Python computation path and passed 223 checks with 0 failures, writing `results/independent_audit.json` and printing the headline recomputed values.

`code/make_synthetic_fixture.py` builds a small synthetic XML dump (1,100 questions: weekday 550, weekend 550, 200 audit-pool questions) and is not part of the production pipeline. The recorded small-scale checks were run with:

```bash
mkdir -p scratch/test_out_final/results scratch/test_out_final/checkpoints scratch/test_out_dayfail_final/results scratch/test_out_dayfail_final/checkpoints
.venv/bin/python code/make_synthetic_fixture.py --out-dir scratch/test_fixture_full
.venv/bin/python -I method.py --dump-dir scratch/test_fixture_full --results-dir scratch/test_out_final/results --checkpoint-dir scratch/test_out_final/checkpoints --full-out scratch/test_out_final/full_method_out.json --bootstrap-draws 100 --seed 20261229 --min-day 500 --expected-questions 1100 --assume-snapshot-verified --skip-archive-verification
.venv/bin/python -I method.py --dump-dir scratch/test_fixture_full --results-dir scratch/test_out_dayfail_final/results --checkpoint-dir scratch/test_out_dayfail_final/checkpoints --full-out scratch/test_out_dayfail_final/full_method_out.json --bootstrap-draws 100 --seed 20261229 --min-day 600 --expected-questions 1100 --assume-snapshot-verified --skip-archive-verification
```

The fresh checkpoint-free first synthetic pipeline took about 1.3 seconds of shell wall time and gave the gate-passing verdict `distribution-wide inflation (ordinary posts longer on weekends)` with parser audit 200/200. The fresh second run took about 1.0 second (method log), skipped bootstrap because weekday/weekend 550 each are below the 600 floor, and returned `cannot tell` for the day floor and interval gates. After the mandatory gzip checkpoint change, rerunning these commands on the synthetic fixture recomputed stage 2 (the old uncompressed synthetic checkpoint is ignored because the code requires `stage2_texts.pkl.gz`) and wrote a 5 KB gzipped pickle in each synthetic checkpoint directory; the following rerun resumed stage 2 directly from that `.pkl.gz` and produced the same outputs. Both synthetic outputs pass `exp_gen_sol_out` schema validation.

The derived `mini_method_out.json` and `preview_method_out.json` were produced from `full_method_out.json` with the aii-json formatting script; the command is:

```bash
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_format_mini_preview.py --input full_method_out.json
```

Validate `full_method_out.json` against the `exp_gen_sol_out` schema with the aii-json validator; the recorded run passed:

```bash
python3 /ai-inventor/.claude/skills/aii-json/scripts/aii_json_validate_schema.py --format exp_gen_sol_out --file full_method_out.json
```

## 6. Output files and expected numbers

The main outputs are at the artifact root and under `results/`:

- `full_method_out.json` (about 61 KB; 15 examples: one verdict bundle, 12 quantile rows and 2 tail rows); its `metadata` carries verdict, gate checks, fingerprints and deviations.
- `mini_method_out.json` (first 3 examples, about 48 KB) and `preview_method_out.json` (first 3 examples with string previews, about 19 KB).
- `results/quantile_profile.json` (about 53 KB), `results/quantile_table.csv` (12 rows), `results/tail_summary.csv` (2 rows), `results/calibration.json`, `results/parser_audit.json` (200 audit rows), `results/question_measures.csv.gz` (414,451 rows, about 6.12 MB), `results/method_notes.md`, and `results/summary_text.json`.
- `results/independent_audit.py` and `results/independent_audit.json` (about 37 KB; 223 checks, 0 failures).
- Logs under `logs/`: `run.log`, `full_run.stdout.log`, `final_rerun.stdout.log`, `verify_bootstrap.stdout.log` and `independent_audit.stdout.log`.

A reader should get the following recorded results (numbers are also stated in `README.md` under "What it found", in `results/method_notes.md`, and in the JSON/CSV tables; there is no separate paper file, and for a downstream report these values come from `full_method_out.json` metadata):

- Final protocol verdict: `cannot tell`. The calibration gate failed because checked question Ids 1509657 and 1509701 are absent from archived Posts.xml/PostHistory.xml. The archive has 414,451 eligible questions rather than the planner's expected 408,150 (integrity discrepancy flag); its latest eligible question creation date is 2024-03-31 and maximum eligible question Id 1509153. The checked questions were dated 2024-04-05 and 2024-04-06. Live Stack Exchange API bodies reproduce the calibrations exactly as a diagnostic only: 1509657 code 146, raw 504, outside 358, prose 72, share 0.290; 1509701 code 0, raw 584, outside 584, prose 114, share 0.
- Archive verification passed: size 1,071,610,861 bytes, MD5 `eb73b916968b8580e10f208941991eb3`, SHA-1 `15102a3bfa4578cd67ed34df8952ed5064184c7a`, IA mtime epoch 1712475834; IA subject is "Stack Exchange Data Dump - 2024-04-02". PostHistory latest question-row creation date was 2024-03-31T23:33:06.157; Posts latest LastEditDate was 2024-04-07T06:16:28.347.
- Other gates passed: parser audit agreement 194 of 200 (threshold 190; mismatch Ids 898718, 1068664, 1071847, 1334171, 1404105, 1456329); weekday 309,157 and weekend 105,294 (each above 500); required median and Q25 bootstrap half-widths were 3 and 2 raw characters and 0 and 0 code-block characters (all at most 20).
- Supplementary descriptive profile (not protocol-decided): raw weekday quantiles 150, 239, 408, 720, 1341, 6176.44; weekend 148, 236, 402, 717, 1337, 6021.07; weekend-minus-weekday gaps -2, -3, -6, -3, -4, -155.37 characters. Code-block weekday quantiles 0, 0, 0, 0, 465, 4590; weekend 0, 0, 0, 0, 439, 4386.07; gaps 0, 0, 0, 0, -26, -203.93. Required median/Q25 verdicts are no difference for both measures; code-block Q90 supplementary interval is decided negative, all others no difference. Per-measure classification is mixed/partial for both; overall descriptive classification is "mixed/partial: raw=mixed/partial; code-block=mixed/partial".
- Tail diagnostics in `results/tail_summary.csv`: raw mean gap -10.118413, trimmed gap -3.358082, drop-top-1 gap -5.963584, top-1 shares weekday 0.156592 / weekend 0.152913; code-block mean gap -9.627793, trimmed -3.821620, drop-top-1 -6.850066, shares 0.389685 / 0.393560. Weekend exceedance of weekday Q99 is raw 1,012 of 105,294 (0.961%, expected ratio 0.961) and code-block 990 of 105,294 (0.940%, ratio 0.940).
- Fingerprints: parser-audit sample SHA-256 `8803a2b9eb8f74fef68e9abfa8149eeac0a90fa9f77549baf2dc77663b683c0d`; population SHA-256 `5ac4545df98080757704004bbd9b9e78b01f33a5e5f0b22cde41326a822edec9`; bootstrap data fingerprint `1d44efe19bd2b6a7cc44ec32f4d492373b150f7ae91a1ed891b48979fcdc17e9`.

No figures were produced. `scratch/` is transient and is not published; `checkpoints/` is regenerable and handled by `.aii/manifest.yaml`.

## 7. Last check

Every command named in this document was run against the final files (the bootstrap verifier and independent audit were rerun before the gzip serialization change, which does not alter the measures or bootstrap draws; all other checks were rerun after it). After adding `pyproject.toml`, `bash restore.sh` was executed in checkpoint-resumed mode, installed the pinned environment, skipped existing downloads/extraction and reran `method.py` successfully in about 8 seconds of shell wall time (the method log reported 7.4 seconds). Following the mandatory gzip-checkpoint change, the final reruns measured: `bash restore.sh` 10.590 seconds of shell wall time (method log 9.8 seconds); the explicit-flag command 10.472 seconds (method log 9.8 seconds); and the default-output command `.venv/bin/python -I method.py > logs/full_run.stdout.log 2>&1` 10.125 seconds (method log 9.5 seconds). All three resumed stage 1, decompressed and resumed stage 2 from `checkpoints/stage2_texts.pkl.gz`, resumed stages 3 and 4, and rewrote the same 61 KB `full_method_out.json`. The two unit-test scripts passed, `code/verify_bootstrap.py` passed all 10,000-draw comparisons in 258.726 seconds, `results/independent_audit.py` passed all 223 checks, the aii-json formatting command regenerated `mini_method_out.json` and `preview_method_out.json`, and schema validation passed again.
