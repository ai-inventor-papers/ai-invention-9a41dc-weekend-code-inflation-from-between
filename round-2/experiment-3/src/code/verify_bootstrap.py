#!/usr/bin/env python3
"""Independently rerun the pooled bootstrap from stage-3 arrays and compare.

The checkpoint writes the per-draw quantile gaps and settings (seed, draws,
data fingerprint, n_weekday, n_weekend).  This verifier recomputes the same
10,000-draw bootstrap from the saved stage3_measures.npz arrays, checks the
data fingerprint and draw count/seed, and compares recomputed gaps and
percentile intervals with the saved checkpoint and quantile_profile.json.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

CODE_DIR = Path(__file__).resolve().parent
BASE_DIR = CODE_DIR.parent
sys.path.insert(0, str(CODE_DIR))
import analysis as A  # noqa: E402


def array_fingerprint(raw: np.ndarray, code: np.ndarray, weekend: np.ndarray) -> str:
    import hashlib
    h = hashlib.sha256()
    for arr in (raw.astype(np.int64), code.astype(np.int64), weekend.astype(np.uint8)):
        h.update(np.ascontiguousarray(arr).tobytes())
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkpoint-dir", default=str(BASE_DIR / "checkpoints"))
    p.add_argument("--results-dir", default=str(BASE_DIR / "results"))
    p.add_argument("--draws", type=int, default=None,
                   help="override draws (default: checkpoint settings)")
    p.add_argument("--seed", type=int, default=None,
                   help="override seed (default: checkpoint settings)")
    args = p.parse_args(argv)
    ckpt = Path(args.checkpoint_dir).resolve()
    res = Path(args.results_dir).resolve()

    bs_path = ckpt / "stage4_bootstrap_summary.json"
    boot_path = ckpt / "stage4_boot.npz"
    measures_path = ckpt / "stage3_measures.npz"
    profile_path = res / "quantile_profile.json"
    for path in (bs_path, boot_path, measures_path, profile_path):
        if not path.exists():
            print(f"missing required file: {path}", file=sys.stderr)
            return 2

    bs = json.loads(bs_path.read_text())
    settings = bs["settings"]
    draws = int(args.draws) if args.draws is not None else int(settings["bootstrap_draws"])
    seed = int(args.seed) if args.seed is not None else int(settings["seed"])
    z = np.load(measures_path)
    raw = z["raw_characters"].astype(np.int64)
    code = z["code_block_characters"].astype(np.int64)
    weekend = z["weekend"].astype(np.bool_)
    fp = array_fingerprint(raw, code, weekend)
    if fp != settings["data_fingerprint"]:
        print(f"FAIL data fingerprint mismatch: {fp} != {settings['data_fingerprint']}")
        return 3
    n_wkd = int((~weekend).sum())
    n_wknd = int(weekend.sum())
    if n_wkd != int(settings["n_weekday"]) or n_wknd != int(settings["n_weekend"]):
        print("FAIL day counts mismatch with checkpoint settings")
        return 3
    saved = np.load(boot_path)
    saved_raw = saved["boot_raw"].astype(np.float64)
    saved_code = saved["boot_code_block"].astype(np.float64)
    if saved_raw.shape != (draws, len(A.PROBS)) or saved_code.shape != (draws, len(A.PROBS)):
        print(f"FAIL saved boot shape {saved_raw.shape}/{saved_code.shape} != {(draws, len(A.PROBS))}")
        return 4

    t0 = time.time()
    print(f"rerunning bootstrap: draws={draws} seed={seed} n_wkd={n_wkd} n_wknd={n_wknd} "
          f"data_fingerprint={fp}")
    rerun = A.bootstrap_quantile_differences(raw, code, weekend, draws, seed)
    elapsed = time.time() - t0
    rr_raw = np.asarray(rerun["boot_raw"], dtype=np.float64)
    rr_code = np.asarray(rerun["boot_code_block"], dtype=np.float64)
    max_raw = float(np.max(np.abs(rr_raw - saved_raw))) if rr_raw.size else 0.0
    max_code = float(np.max(np.abs(rr_code - saved_code))) if rr_code.size else 0.0
    equal_raw = bool(np.array_equal(rr_raw, saved_raw))
    equal_code = bool(np.array_equal(rr_code, saved_code))

    profile = json.loads(profile_path.read_text())
    ci_checks = {}
    ci_max_diff = 0.0
    ci_all_equal = True
    for name, rr in (("raw_characters", rr_raw), ("code_block_characters", rr_code)):
        m = profile["measures"][name]
        boot = m["bootstrap"]
        ci = A._ci_summary(rr)
        saved_ci = A._ci_summary(saved_raw if name == "raw_characters" else saved_code)
        diffs = {
            "ci_low": float(np.max(np.abs(np.asarray(ci["ci_low"]) - np.asarray(boot["ci_low"])))),
            "ci_high": float(np.max(np.abs(np.asarray(ci["ci_high"]) - np.asarray(boot["ci_high"])))),
            "half_width": float(np.max(np.abs(np.asarray(ci["half_width"]) - np.asarray(boot["half_width"])))),
            "point_gap_profile_vs_recomputed": float(np.max(np.abs(
                np.asarray(m["gap"]["quantiles"]) - np.asarray(boot["point_gap"])))),
            "recomputed_vs_saved_ci": float(np.max(np.abs(
                np.asarray(ci["ci_low"]) - np.asarray(saved_ci["ci_low"])))),
            "recomputed_saved_ci_high": float(np.max(np.abs(
                np.asarray(ci["ci_high"]) - np.asarray(saved_ci["ci_high"])))),
        }
        ci_checks[name] = diffs
        ci_max_diff = max(ci_max_diff, *diffs.values())
        if diffs["ci_low"] > 1e-12 or diffs["ci_high"] > 1e-12 or diffs["half_width"] > 1e-12:
            ci_all_equal = False
        if diffs["recomputed_vs_saved_ci"] > 1e-12 or diffs["recomputed_saved_ci_high"] > 1e-12:
            ci_all_equal = False

    ok = equal_raw and equal_code and ci_all_equal and max_raw <= 1e-12 and max_code <= 1e-12
    report = {
        "ok": ok,
        "draws": draws,
        "seed": seed,
        "elapsed_seconds": round(elapsed, 3),
        "data_fingerprint": fp,
        "n_weekday": n_wkd,
        "n_weekend": n_wknd,
        "boot_raw_equal": equal_raw,
        "boot_code_block_equal": equal_code,
        "max_abs_diff_raw": max_raw,
        "max_abs_diff_code_block": max_code,
        "ci_checks": ci_checks,
    }
    print(json.dumps(report, indent=2))
    print("bootstrap reproducibility PASSED" if ok else "bootstrap reproducibility FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
