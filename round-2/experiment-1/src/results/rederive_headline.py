#!/usr/bin/env python3
"""Independent re-derivation of headline numbers from per-question and per-stratum rows."""
from __future__ import annotations

import csv
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SEED = 20261229
DRAWS = 10000
SETS = ("topic_all", "topic_close", "metadata")
MEASURES = ("raw", "code", "outside", "prose", "share")


def percentile_interval(draws: np.ndarray) -> tuple[float, float, float]:
    lo, hi = np.percentile(draws, [2.5, 97.5], method="linear")
    return float(lo), float(hi), float((hi - lo) / 2.0)


def pooled_point_and_bootstrap(wd: np.ndarray, we: np.ndarray, seed: int = SEED) -> dict:
    """Median weekday/weekend values plus independent resampling of each day."""
    med_wd = float(np.median(wd))
    med_we = float(np.median(we))
    rng = np.random.default_rng(seed)
    n_wd, n_we = len(wd), len(we)
    draws = np.empty(DRAWS, dtype=np.float64)
    for i in range(DRAWS):
        iwd = rng.integers(0, n_wd, n_wd)
        iwe = rng.integers(0, n_we, n_we)
        draws[i] = np.median(we[iwe]) - np.median(wd[iwd])
    lo, hi, half = percentile_interval(draws)
    return {
        "median_weekday": med_wd,
        "median_weekend": med_we,
        "diff": med_we - med_wd,
        "ci_lo": lo,
        "ci_hi": hi,
        "half_width": half,
    }


def pooled_point(wd: np.ndarray, we: np.ndarray) -> dict:
    med_wd = float(np.median(wd))
    med_we = float(np.median(we))
    return {"median_weekday": med_wd, "median_weekend": med_we, "diff": med_we - med_wd}


def weighted_median_interval(values: np.ndarray, owner_idx: np.ndarray, n_owners: int,
                             seed: int = SEED) -> tuple[float, float, float, float]:
    """Account-cluster bootstrap: each resampled owner carries its strata as multiplicity weights."""
    rng = np.random.default_rng(seed)
    stats = np.empty(DRAWS, dtype=np.float64)
    for i in range(DRAWS):
        sampled = rng.integers(0, n_owners, n_owners)
        multiplicity = np.bincount(sampled, minlength=n_owners)
        weights = multiplicity[owner_idx]
        total = int(weights.sum())
        low_rank = (total + 1) // 2
        high_rank = total // 2 + 1
        cumulative = np.cumsum(weights)
        low_i = int(np.searchsorted(cumulative, low_rank, side="left"))
        high_i = int(np.searchsorted(cumulative, high_rank, side="left"))
        stats[i] = 0.5 * (values[low_i] + values[high_i])
    lo, hi, half = percentile_interval(stats)
    return float(np.median(values)), lo, hi, half


def paired_set_stats(rows: list[dict[str, str]]) -> dict:
    owners = sorted({int(r["owner_id"]) for r in rows})
    owner_to_index = {owner: i for i, owner in enumerate(owners)}
    tags = sorted({r["tag"] for r in rows})
    per_measure = {}
    for measure in MEASURES:
        col = f"diff_{measure}"
        usable = [r for r in rows if r[col] != ""]
        values = np.array([float(r[col]) for r in usable], dtype=np.float64)
        owner_idx = np.array([owner_to_index[int(r["owner_id"])] for r in usable], dtype=np.int64)
        order = np.argsort(values, kind="stable")
        sorted_values = values[order]
        sorted_owner_idx = owner_idx[order]
        median_diff, lo, hi, half = weighted_median_interval(sorted_values, sorted_owner_idx, len(owners))
        per_measure[measure] = {
            "n_strata_used": len(usable),
            "median_diff": median_diff,
            "ci_lo": lo,
            "ci_hi": hi,
            "half_width": half,
        }
    return {
        "n_strata": len(rows),
        "n_owners": len(owners),
        "n_tags": len(tags),
        "measures": per_measure,
    }


def audit_recount() -> dict:
    with (ROOT / "results/parser_audit.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    agree = 0
    for row in rows:
        if abs(int(row["diff_code"])) <= 2 and abs(int(row["diff_raw"])) <= 2 and abs(int(row["diff_prose"])) <= 1:
            agree += 1
    return {"rows": len(rows), "agree": agree}


def main() -> None:
    start = time.perf_counter()
    stage1 = np.load(ROOT / "checkpoints/stage1_posts.npz")
    stage3 = np.load(ROOT / "checkpoints/stage3_final.npz")
    weekend_flag = stage1["is_weekend"].astype(bool)
    wd_mask = ~weekend_flag
    we_mask = weekend_flag

    pooled = {
        "counts": {
            "questions": int(len(stage1["qids"])),
            "weekday": int(wd_mask.sum()),
            "weekend": int(we_mask.sum()),
            "raw_zero": int((stage3["raw"] == 0).sum()),
        },
        "measures": {},
    }
    for measure in ("raw", "code", "outside", "prose"):
        arr = stage3[measure].astype(np.float64)
        pooled["measures"][measure] = pooled_point(arr[wd_mask], arr[we_mask])
    share_arr = stage3["share"].astype(np.float64)
    defined = np.isfinite(share_arr)
    pooled["measures"]["share"] = pooled_point(share_arr[defined & wd_mask], share_arr[defined & we_mask])
    for measure in ("raw", "code"):
        arr = stage3[measure].astype(np.float64)
        pooled["measures"][measure].update(
            pooled_point_and_bootstrap(arr[wd_mask], arr[we_mask])
        )

    # Placebo: randomly permute the weekday/weekend labels, preserving day counts.
    perm_rng = np.random.default_rng(SEED + 1)
    permuted_flag = perm_rng.permutation(weekend_flag)
    raw_arr = stage3["raw"].astype(np.float64)
    placebo_raw = pooled_point_and_bootstrap(raw_arr[~permuted_flag], raw_arr[permuted_flag])
    check_seed = np.random.default_rng(SEED + 2).permutation(weekend_flag)
    shuffled_diffs = []
    for flag in (check_seed, permuted_flag):
        shuffled_diffs.append(float(np.median(raw_arr[flag]) - np.median(raw_arr[~flag])))
    placebo = {
        "permutation_seed": SEED + 1,
        "shuffled_labels_raw_diff": placebo_raw["diff"],
        "shuffled_labels_ci": [placebo_raw["ci_lo"], placebo_raw["ci_hi"]],
        "shuffled_labels_half_width": placebo_raw["half_width"],
        "second_permutation_diff": shuffled_diffs[1],
    }

    set_rows: dict[str, list[dict[str, str]]] = defaultdict(list)
    with (ROOT / "results/paired_strata.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            set_rows[row["set"]].append(row)
    paired = {set_name: paired_set_stats(set_rows[set_name]) for set_name in SETS}

    target_ids = (1509657, 1509701)
    qid_presence = {str(qid): bool(np.isin(stage1["qids"], qid).any()) for qid in target_ids}

    out = {
        "seed": SEED,
        "draws": DRAWS,
        "inputs": [
            "checkpoints/stage1_posts.npz",
            "checkpoints/stage3_final.npz",
            "results/paired_strata.csv",
            "results/parser_audit.csv",
        ],
        "pooled": pooled,
        "paired": paired,
        "audit_recount": audit_recount(),
        "calibration_ids_present": qid_presence,
        "placebo_shuffled_labels_raw": placebo,
        "elapsed_s": round(time.perf_counter() - start, 2),
    }
    output_path = ROOT / "results/rederive_headline.json"
    output_path.write_text(json.dumps(out, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, sort_keys=False))


if __name__ == "__main__":
    main()
