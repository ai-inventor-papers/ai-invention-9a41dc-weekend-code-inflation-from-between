#!/usr/bin/env python3
"""Ask Ubuntu weekend question-length study: chronological ten-release sweep + final output build.

Usage:
  uv run method.py --sweep [--workers 2] [--draws 10000] [--seed 20261229] [--audit-n 200]
  uv run method.py --finalize
  uv run method.py --all
  uv run method.py --preflight          # metadata-only archive.org checks for the ten releases

Sweep semantics (artifact plan): process the ten official dumps in chronological order. Every
release is downloaded + verified + extracted + Posts-scanned and its two calibration questions are
evaluated. The deep PostHistory join / routing / parser audit / contrasts run only on a release
whose eligible count equals 408,150 (count candidate), or on the latest release when no earlier
release qualified. A release qualifies iff eligible count == 408,150 AND both calibration records
are exact AND the parser audit on its slice passes (>=190 of the exact 200 SHA-ordered single-body
revision questions). If exactly one (first) qualifying release exists it is analyzed formally;
otherwise the latest release stackexchange_20260930 is analyzed as exploratory-only and the formal
verdict is cannot_tell (gate stop rule).

Resume: finished per-release results in results/releases/<item>.json and stage checkpoints in
checkpoints/<item>/ make reruns continue from the last finished piece.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import AUDIT_N, CHECKPOINTS, DRAWS, LATEST_RELEASE, RELEASES, RESULTS, ROOT as CFG_ROOT, SEED  # noqa: E402

RELEASES_DIR = RESULTS / "releases"
FINAL_STATUSES = {
    "count_only_complete", "near_candidate_failure_calibration", "near_candidate_failure_audit",
    "qualifying_but_prior_analyzed", "qualified_and_analyzed", "exploratory_fallback_analyzed",
}
QUALIFYING_STATUSES = {"qualified_and_analyzed"}


def configure_logging(logfile: str = "method.log") -> None:
    logs = ROOT / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    logger.add(logs / logfile, rotation="20 MB", retention=5, level="INFO")


def read_release(item: str) -> dict | None:
    p = RELEASES_DIR / f"{item}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Unreadable release result {}: {}", p, exc)
        return None


def write_release(item: str, result: dict) -> None:
    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    p = RELEASES_DIR / f"{item}.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


def prior_qualified_exists(before_item: str) -> bool:
    for item in RELEASES:
        if item == before_item:
            break
        r = read_release(item)
        if r and r.get("status") in QUALIFYING_STATUSES:
            return True
    return False


def run_release_step(item: str, prior: bool, draws: int, seed: int, audit_n: int, workers: int,
                     force: bool = False) -> tuple[int, dict | None]:
    """Run one release sweep in a fresh Python process (keeps peak memory bounded)."""
    out_log = ROOT / "logs" / f"release_{item}.out"
    cmd = [sys.executable, str(SRC / "release_sweep.py"), item,
           "--prior-qualified", "1" if prior else "0",
           "--draws", str(draws), "--seed", str(seed), "--audit-n", str(audit_n),
           "--workers", str(workers)]
    if force:
        cmd.append("--force")
    logger.info("Run release step {} (prior_qualified={}): {}", item, prior, " ".join(cmd))
    with out_log.open("w", encoding="utf-8") as fh:
        proc = subprocess.run(cmd, cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT, timeout=2400)
    r = read_release(item)
    status = r.get("status") if r else None
    tail = ""
    if out_log.exists():
        lines = out_log.read_text(encoding="utf-8", errors="replace").splitlines()
        tail = "\n".join(lines[-12:])
    logger.info("Release step {} rc={} status={}", item, proc.returncode, status)
    if proc.returncode != 0:
        logger.warning("Release step {} failed rc={} status={}; tail:\n{}", item, proc.returncode, status, tail)
    return proc.returncode, r


def sweep_all(draws: int, seed: int, audit_n: int, workers: int, force: bool = False) -> dict:
    summary = {"complete": True, "items": {}, "unavailable": [], "qualifying": None}
    t0 = time.time()
    for idx, item in enumerate(RELEASES):
        prev = read_release(item)
        status = prev.get("status") if prev else None
        if not force and status in FINAL_STATUSES:
            logger.info("[{}/{}] {} already finished: {} -> skip", idx + 1, len(RELEASES), item, status)
            summary["items"][item] = status
            if status in QUALIFYING_STATUSES and summary["qualifying"] is None:
                summary["qualifying"] = item
            continue
        prior = prior_qualified_exists(item)
        rc, r = run_release_step(item, prior, draws, seed, audit_n, workers, force=force)
        status = r.get("status") if r else "unavailable"
        if rc != 0 and status == "unavailable":
            logger.info("Retrying unavailable release {} once", item)
            rc, r = run_release_step(item, prior, draws, seed, audit_n, workers, force=force)
            status = r.get("status") if r else "unavailable"
        summary["items"][item] = status
        if status == "unavailable":
            summary["complete"] = False
            summary["unavailable"].append(item)
        if status in QUALIFYING_STATUSES and summary["qualifying"] is None:
            summary["qualifying"] = item
        logger.info("[{}/{}] {} -> {} (elapsed total {:.1f}s)", idx + 1, len(RELEASES), item,
                    status, time.time() - t0)
    try:
        from release_sweep import cleanup_all_scratch_xml
        cleanup = cleanup_all_scratch_xml()
        logger.info("Leftover scratch XML cleanup after sweep: files={} bytes={}",
                    len(cleanup["files_removed"]), cleanup["bytes_removed"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Scratch cleanup failed: {}", exc)
    summary["elapsed_s"] = round(time.time() - t0, 1)
    logger.info("Sweep summary complete={} qualifying={} unavailable={} items={}",
                summary["complete"], summary["qualifying"], summary["unavailable"], summary["items"])
    return summary


def preflight() -> None:
    import download_release
    download_release.preflight_all()


def finalize() -> int:
    import finalize as fin
    p = fin.finalize_all(ROOT)
    logger.info("Finalized full_method_out.json ({})", p)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sweep", action="store_true", help="run chronological release sweep")
    ap.add_argument("--finalize", action="store_true", help="build full_method_out.json from completed sweep")
    ap.add_argument("--all", action="store_true", help="sweep then finalize")
    ap.add_argument("--preflight", action="store_true", help="metadata-only checks for all ten releases")
    ap.add_argument("--draws", type=int, default=DRAWS)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--audit-n", type=int, default=AUDIT_N)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--force", action="store_true", help="recompute finished releases as well")
    args = ap.parse_args()
    configure_logging("method.log")
    if args.preflight:
        preflight()
        return 0
    do_sweep = args.sweep or args.all
    do_final = args.finalize or args.all
    if not (do_sweep or do_final):
        ap.error("choose --sweep, --finalize, --all or --preflight")
    rc = 0
    if do_sweep:
        rs = _run_sweep(args)
        rc = rc or (0 if rs.get("complete") else 1)
    if do_final:
        try:
            rc = rc or finalize()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Finalize failed: {}", exc)
            rc = rc or 1
    return rc


def _run_sweep(args) -> dict:
    # Inline sweep loop so crashed subprocess errors are logged in method.log (see sweep_all above).
    return sweep_all(args.draws, args.seed, args.audit_n, args.workers, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
