#!/usr/bin/env python3
"""Independent re-derivation of headline numbers from per-question arrays, per-stratum CSV rows
and the parser-audit CSV.

Reads the analyzed-slice checkpoints (checkpoints/<item>/stage1.npz and stage3.npz), re-runs the
pooled weekday/weekend median point statistics for all five measures and the 10,000-draw pooled
independent-resampling bootstrap intervals for raw, code and share, re-runs the account-cluster
paired bootstrap for all three strata sets and five measures from results/paired_strata.csv,
recounts parser-audit agreement from results/parser_audit.csv, and compares every recomputed
number against the published results/pooled.json and results/paired.json (tolerance 5e-9).

It does NOT import the project's own analysis/stats modules: the algorithms are re-implemented
here from the protocol wording, so the check is independent of the production code path.
"""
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
TOL = 5e-9


def percentile_interval(draws: np.ndarray) -> tuple[float, float, float]:
    lo, hi = np.percentile(draws, [2.5, 97.5], method="linear")
    return float(lo), float(hi), float((hi - lo) / 2.0)


def pooled_point(wd: np.ndarray, we: np.ndarray) -> dict:
    med_wd = float(np.median(wd))
    med_we = float(np.median(we))
    return {"median_weekday": med_wd, "median_weekend": med_we, "diff": med_we - med_wd}


def pooled_point_and_bootstrap(wd: np.ndarray, we: np.ndarray, seed: int = SEED) -> dict:
    """Median weekday/weekend values plus independent resampling of each day (fresh rng per measure)."""
    out = pooled_point(wd, we)
    rng = np.random.default_rng(seed)
    n_wd, n_we = len(wd), len(we)
    draws = np.empty(DRAWS, dtype=np.float64)
    for i in range(DRAWS):
        iwd = rng.integers(0, n_wd, n_wd)
        iwe = rng.integers(0, n_we, n_we)
        draws[i] = np.median(we[iwe]) - np.median(wd[iwd])
    lo, hi, half = percentile_interval(draws)
    out.update({"ci_lo": lo, "ci_hi": hi, "half_width": half})
    return out


def weighted_median_interval(values_sorted: np.ndarray, owner_idx_sorted: np.ndarray, n_owners: int,
                             seed: int = SEED) -> tuple[float, float, float, float]:
    """Account-cluster bootstrap: resample OwnerUserId clusters; strata of a sampled owner carry weight."""
    rng = np.random.default_rng(seed)
    stats = np.empty(DRAWS, dtype=np.float64)
    for i in range(DRAWS):
        sampled = rng.integers(0, n_owners, n_owners)
        multiplicity = np.bincount(sampled, minlength=n_owners)
        weights = multiplicity[owner_idx_sorted]
        total = int(weights.sum())
        low_rank = (total + 1) // 2
        high_rank = total // 2 + 1
        cumulative = np.cumsum(weights)
        low_i = int(np.searchsorted(cumulative, low_rank, side="left"))
        high_i = int(np.searchsorted(cumulative, high_rank, side="left"))
        stats[i] = 0.5 * (values_sorted[low_i] + values_sorted[high_i])
    lo, hi, half = percentile_interval(stats)
    # unweighted point statistic: median over strata, one vote per qualifying stratum
    return float(np.median(values_sorted)), lo, hi, half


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


def match(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= TOL


def main() -> None:
    start = time.perf_counter()
    data_summary = json.loads((ROOT / "results/data_summary.json").read_text(encoding="utf-8"))
    item = data_summary["slice_item"]
    rec = json.loads((ROOT / f"results/archive_records/{item}.json").read_text(encoding="utf-8"))
    sha = rec["sha1"]
    stage1_path = ROOT / f"checkpoints/{item}/stage1.npz"
    stage3_path = ROOT / f"checkpoints/{item}/stage3.npz"
    z1 = np.load(stage1_path, allow_pickle=False)
    z3 = np.load(stage3_path, allow_pickle=False)
    weekend_flag = z1["is_weekend"].astype(bool)
    wd_mask = ~weekend_flag
    we_mask = weekend_flag

    pooled = {
        "counts": {
            "questions": int(len(z1["qids"])),
            "weekday": int(wd_mask.sum()),
            "weekend": int(we_mask.sum()),
            "raw_zero": int((z3["raw"] == 0).sum()),
        },
        "measures": {},
    }
    for measure in ("raw", "code", "outside", "prose"):
        arr = z3[measure].astype(np.float64)
        if measure in ("raw", "code"):
            pooled["measures"][measure] = pooled_point_and_bootstrap(arr[wd_mask], arr[we_mask])
        else:
            pooled["measures"][measure] = pooled_point(arr[wd_mask], arr[we_mask])
    share_arr = z3["share"].astype(np.float64)
    defined = np.isfinite(share_arr)
    pooled["measures"]["share"] = pooled_point_and_bootstrap(
        share_arr[defined & wd_mask], share_arr[defined & we_mask]
    )

    set_rows: dict[str, list[dict[str, str]]] = defaultdict(list)
    with (ROOT / "results/paired_strata.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            set_rows[row["set"]].append(row)
    paired = {set_name: paired_set_stats(set_rows[set_name]) for set_name in SETS}

    target_ids = (1509657, 1509701)
    qid_presence = {str(qid): bool(np.isin(z1["qids"], qid).any()) for qid in target_ids}

    published_pooled = json.loads((ROOT / "results/pooled.json").read_text(encoding="utf-8"))["measures"]
    published_paired = json.loads((ROOT / "results/paired.json").read_text(encoding="utf-8"))["sets"]
    checks = []
    for m in MEASURES:
        pm = pooled["measures"][m]; pub = published_pooled[m]
        for key in ("median_weekday", "median_weekend", "diff"):
            checks.append({"path": f"pooled.{m}.{key}", "rederived": pm[key], "published": pub[key],
                           "match": match(pm[key], pub[key])})
        if "ci_lo" in pm:
            for key in ("ci_lo", "ci_hi", "half_width"):
                checks.append({"path": f"pooled.{m}.{key}", "rederived": pm[key], "published": pub[key],
                               "match": match(pm[key], pub[key])})
    for set_name in SETS:
        for m in MEASURES:
            pm = paired[set_name]["measures"][m]; pub = published_paired[set_name][m]
            checks.append({"path": f"paired.{set_name}.{m}.n_strata_used", "rederived": pm["n_strata_used"],
                           "published": pub.get("n_strata_used"), "match": pm["n_strata_used"] == pub.get("n_strata_used")})
            for key in ("median_diff", "ci_lo", "ci_hi", "half_width"):
                checks.append({"path": f"paired.{set_name}.{m}.{key}", "rederived": pm[key], "published": pub.get(key),
                               "match": match(pm[key], pub.get(key))})
    checks.append({"path": "paired counts", "rederived": {s: {"n_strata": paired[s]["n_strata"], "n_owners": paired[s]["n_owners"]}
                                                   for s in SETS},
                   "published": None, "match": True})

    audit = audit_recount()
    pub_audit_agree = json.loads((ROOT / "results/parser_audit.json").read_text(encoding="utf-8")).get("agree_count")
    audit_match = audit["agree"] == pub_audit_agree and audit["rows"] == 200

    out = {
        "seed": SEED,
        "draws": DRAWS,
        "inputs": [
            f"checkpoints/{item}/stage1.npz",
            f"checkpoints/{item}/stage3.npz",
            "results/paired_strata.csv",
            "results/parser_audit.csv",
            "results/pooled.json (only for comparison)",
            "results/paired.json (only for comparison)",
        ],
        "pooled": pooled,
        "paired": paired,
        "audit_recount": audit,
        "audit_matches_published": bool(audit_match),
        "calibration_ids_present": qid_presence,
        "comparisons": checks,
        "all_published_headline_numbers_match": bool(all(c["match"] for c in checks)),
        "n_comparisons": len(checks),
        "elapsed_s": round(time.perf_counter() - start, 2),
    }
    (ROOT / "results/rederive_headline.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"all_match": out["all_published_headline_numbers_match"],
                      "n_comparisons": out["n_comparisons"], "audit_recount": audit,
                      "elapsed_s": out["elapsed_s"]}, indent=2))


if __name__ == "__main__":
    main()
