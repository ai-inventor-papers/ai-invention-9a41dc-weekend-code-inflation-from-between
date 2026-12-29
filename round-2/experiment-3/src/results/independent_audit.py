#!/usr/bin/env python3
"""Independent re-derivation audit for headline numbers in this artifact.

Reads raw per-question CSV rows, raw bootstrap draws, raw audit rows, Internet
Archive metadata and the archive itself, recomputes quantiles/tail statistics
with a separate pure-Python code path, and compares the results with the
published tables/profile. It does not import method.py, analysis.py or
extractor.py. All workspace paths are anchored on this file's parent directory.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROBS = [0.10, 0.25, 0.50, 0.75, 0.90, 0.99]
THRESHOLD = 20.0
MIN_DAY = 500
TOL = 1e-8


def linear_quantile_from_sorted(xs: list[int | float], p: float) -> float:
    """Linear interpolation quantile implemented directly on sorted values."""
    n = len(xs)
    if n == 1:
        return float(xs[0])
    h = (n - 1) * p
    lo = int(math.floor(h))
    hi = int(math.ceil(h))
    frac = h - lo
    return float(xs[lo]) + (float(xs[hi]) - float(xs[lo])) * frac


def percentile_from_values(values: list[float], p: float) -> float:
    ys = sorted(values)
    h = (len(ys) - 1) * p
    lo = int(math.floor(h))
    hi = int(math.ceil(h))
    frac = h - lo
    return float(ys[lo]) + (float(ys[hi]) - float(ys[lo])) * frac


def day_stats(arr: list[int]) -> dict[str, Any]:
    xs = sorted(arr)
    n = len(xs)
    total = sum(xs)
    mean = total / n
    k = (n * 10) // 100  # floor(0.10 n) using integer arithmetic
    trimmed = sum(xs[k:n - k]) / (n - 2 * k)
    mtop = max(1, n // 100)  # floor(0.01 n)
    top_sum = sum(xs[n - mtop:])
    return {
        "n": n,
        "total_sum": total,
        "mean": mean,
        "trimmed10_mean": trimmed,
        "top1_count": mtop,
        "top_sum": top_sum,
        "top1_share": top_sum / total if total else float("nan"),
        "mean_drop_top1": sum(xs[:n - mtop]) / (n - mtop),
    }


def interval_verdict(point: float, ci_low: float, ci_high: float) -> str:
    half = (ci_high - ci_low) / 2.0
    if ci_low <= 0.0 <= ci_high:
        return "no difference"
    if abs(point) < THRESHOLD:
        return "no difference"
    if point > 0.0 and ci_low > 0.0:
        return "decided positive" if half <= THRESHOLD else "cannot tell"
    if point < 0.0 and ci_high < 0.0:
        return "decided negative" if half <= THRESHOLD else "cannot tell"
    return "no difference"


def classify_measure(
    gaps: list[float], ci_low: list[float], ci_high: list[float],
    weekday_stats: dict[str, Any], weekend_stats: dict[str, Any],
) -> dict[str, Any]:
    mean_gap = weekend_stats["mean"] - weekday_stats["mean"]
    drop_gap = weekend_stats["mean_drop_top1"] - weekday_stats["mean_drop_top1"]
    top_contrib_gap = (weekend_stats["top_sum"] / weekend_stats["n"] - weekday_stats["top_sum"] / weekday_stats["n"])
    fraction = top_contrib_gap / mean_gap if abs(mean_gap) > 0 else float("nan")
    excludes = [lo > 0.0 or hi < 0.0 for lo, hi in zip(ci_low, ci_high)]
    halfs = [(hi - lo) / 2.0 for lo, hi in zip(ci_low, ci_high)]
    broad_q = (
        gaps[2] > THRESHOLD and gaps[1] > THRESHOLD
        and excludes[2] and excludes[1] and halfs[2] <= THRESHOLD and halfs[1] <= THRESHOLD
    )
    mean_not_top1 = (
        mean_gap > THRESHOLD and drop_gap > THRESHOLD
        and weekend_stats["top1_share"] < 0.50 and weekday_stats["top1_share"] < 0.50
        and math.isfinite(fraction) and fraction < 0.50
    )
    broad = broad_q and mean_not_top1
    tail_only_q = all(abs(gaps[i]) <= THRESHOLD for i in (0, 1, 2, 3)) and (
        gaps[4] > THRESHOLD or gaps[5] > THRESHOLD
    )
    lower_not_above = all(gaps[i] <= THRESHOLD for i in (0, 1, 2, 3))
    tail_only_setup = lower_not_above and (gaps[4] > THRESHOLD or gaps[5] > THRESHOLD)
    collapsed = mean_gap > THRESHOLD and drop_gap <= THRESHOLD
    all_within = all(abs(g) <= THRESHOLD for g in gaps)
    v50 = interval_verdict(gaps[2], ci_low[2], ci_high[2])
    v25 = interval_verdict(gaps[1], ci_low[1], ci_high[1])
    if broad:
        cls = "distribution-wide inflation"
    elif broad_q:
        cls = "central quantile gaps pass but mean gap dominated by top 1%"
    elif v50 == "decided negative" or v25 == "decided negative":
        cls = "opposite sign (weekend shorter)"
    elif tail_only_q:
        cls = "tail-driven inflation (upper quantiles only)"
    elif collapsed:
        cls = "tail-driven inflation (mean gap collapses after dropping top 1%)"
    elif all_within:
        cls = "no material difference"
    else:
        cls = "mixed/partial"
    verdicts = [interval_verdict(gaps[i], ci_low[i], ci_high[i]) for i in range(len(gaps))]
    return {
        "mean_gap": mean_gap,
        "trimmed10_gap": weekend_stats["trimmed10_mean"] - weekday_stats["trimmed10_mean"],
        "mean_drop_top1_gap": drop_gap,
        "top1_contrib_gap": top_contrib_gap,
        "top1_gap_fraction": fraction,
        "broad_q": broad_q,
        "mean_not_top1_dominated": mean_not_top1,
        "broad_full": broad,
        "tail_only_quantile_rule": tail_only_q,
        "tail_only_setup_rule": tail_only_setup,
        "top1_collapsed_mean_gap": collapsed,
        "tail_driven_setup_rule": tail_only_setup or collapsed,
        "lower_four_gaps_not_above_threshold": lower_not_above,
        "all_quantile_gaps_within_abs_threshold": all_within,
        "classification": cls,
        "verdicts": verdicts,
    }


def file_hashes(path: Path) -> tuple[int, str, str]:
    md5 = hashlib.md5()
    sha1 = hashlib.sha1()
    size = 0
    with path.open("rb") as stream:
        while True:
            block = stream.read(4 * 1024 * 1024)
            if not block:
                break
            size += len(block)
            md5.update(block)
            sha1.update(block)
    return size, md5.hexdigest(), sha1.hexdigest()


def check(name: str, recomputed: Any, expected: Any, match: bool) -> dict[str, Any]:
    return {"name": name, "recomputed": recomputed, "expected": expected, "match": bool(match)}


def close(a: float, b: float, tol: float = TOL) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=tol)


def main() -> int:
    checks: list[dict[str, Any]] = []

    # ---------- Per-question raw CSV ----------
    raw_wkd: list[int] = []
    raw_wknd: list[int] = []
    code_wkd: list[int] = []
    code_wknd: list[int] = []
    qids: list[int] = []
    weekday_count = weekend_count = fallback_count = raw_zero_count = 0
    route_counts: dict[str, int] = {}
    csv_path = ROOT / "results/question_measures.csv.gz"
    with gzip.open(csv_path, "rt", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            qid = int(row["question_id"])
            raw = int(row["raw_characters"])
            code = int(row["code_block_characters"])
            qids.append(qid)
            route_counts[row["route"]] = route_counts.get(row["route"], 0) + 1
            fallback_count += int(row["fallback_flag"])
            raw_zero_count += int(row["raw_zero_flag"])
            if row["weekday_or_weekend"] == "weekend":
                weekend_count += 1
                raw_wknd.append(raw)
                code_wknd.append(code)
            elif row["weekday_or_weekend"] == "weekday":
                weekday_count += 1
                raw_wkd.append(raw)
                code_wkd.append(code)
            else:
                raise ValueError(f"unexpected weekday_or_weekend value: {row['weekday_or_weekend']}")
    n_total = len(qids)
    checks.append(check("eligible CSV rows", n_total, 414451, n_total == 414451))
    checks.append(check("unique question ids", len(set(qids)), n_total, len(set(qids)) == n_total))
    checks.append(check("weekday rows", weekday_count, 309157, weekday_count == 309157))
    checks.append(check("weekend rows", weekend_count, 105294, weekend_count == 105294))
    checks.append(check("weekday+weekend rows", weekday_count + weekend_count, n_total, weekday_count + weekend_count == n_total))
    checks.append(check("fallback rows", fallback_count, 0, fallback_count == 0))
    checks.append(check("raw-zero rows", raw_zero_count, 5, raw_zero_count == 5))
    checks.append(check("route counts", route_counts, {"html": 194770, "markdown": 219681}, route_counts == {"html": 194770, "markdown": 219681}))

    # Population fingerprint from raw CSV ids, sorted and joined by newlines.
    population_fp = hashlib.sha256("\n".join(str(q) for q in sorted(qids)).encode("ascii")).hexdigest()
    profile = json.loads((ROOT / "results/quantile_profile.json").read_text())
    checks.append(check("population fingerprint", population_fp, profile["population_fingerprint"],
                        population_fp == profile["population_fingerprint"]))

    # ---------- Quantiles and tail statistics from raw CSV ----------
    weekend_arrays = {"raw_characters": raw_wknd, "code_block_characters": code_wknd}
    sorted_raw_wkd = sorted(raw_wkd)
    sorted_raw_wknd = sorted(raw_wknd)
    sorted_code_wkd = sorted(code_wkd)
    sorted_code_wknd = sorted(code_wknd)
    quantiles: dict[str, dict[str, list[float]]] = {}
    stats: dict[str, dict[str, dict[str, Any]]] = {}
    gaps: dict[str, list[float]] = {}
    for name, weekday_sorted, weekend_sorted in (
        ("raw_characters", sorted_raw_wkd, sorted_raw_wknd),
        ("code_block_characters", sorted_code_wkd, sorted_code_wknd),
    ):
        quantiles[name] = {
            "weekday": [linear_quantile_from_sorted(weekday_sorted, p) for p in PROBS],
            "weekend": [linear_quantile_from_sorted(weekend_sorted, p) for p in PROBS],
        }
        gaps[name] = [quantiles[name]["weekend"][i] - quantiles[name]["weekday"][i] for i in range(len(PROBS))]
        stats[name] = {
            "weekday": day_stats(weekday_sorted),
            "weekend": day_stats(weekend_sorted),
        }

    # ---------- Bootstrap intervals from raw saved draws ----------
    boot_npz = np.load(ROOT / "checkpoints/stage4_boot.npz")
    boot_arrays = {"raw_characters": boot_npz["boot_raw"], "code_block_characters": boot_npz["boot_code_block"]}
    ci_low: dict[str, list[float]] = {}
    ci_high: dict[str, list[float]] = {}
    half_width: dict[str, list[float]] = {}
    excludes: dict[str, list[bool]] = {}
    for name, boot in boot_arrays.items():
        shape_ok = tuple(boot.shape) == (10000, 6)
        checks.append(check(f"{name} bootstrap shape", tuple(boot.shape), [10000, 6], shape_ok))
        ci_low[name] = []
        ci_high[name] = []
        half_width[name] = []
        excludes[name] = []
        for i in range(len(PROBS)):
            column = [float(v) for v in boot[:, i].tolist()]
            low = percentile_from_values(column, 0.025)
            high = percentile_from_values(column, 0.975)
            ci_low[name].append(low)
            ci_high[name].append(high)
            half_width[name].append((high - low) / 2.0)
            excludes[name].append(low > 0.0 or high < 0.0)

    # Compare the independent recomputation with the profile and CSV tables.
    csv_rows: dict[tuple[str, float], dict[str, str]] = {}
    with (ROOT / "results/quantile_table.csv").open("r", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            csv_rows[(row["measure"], float(row["quantile_probability"]))] = row
    tail_csv: dict[str, dict[str, str]] = {}
    with (ROOT / "results/tail_summary.csv").open("r", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            tail_csv[row["measure"]] = row

    for name in ("raw_characters", "code_block_characters"):
        p_mean = profile["measures"][name]
        # Point quantiles and gaps against profile lists.
        for i, p in enumerate(PROBS):
            label = f"{round(p * 100)}%"
            qrow = csv_rows[(name, p)]
            wkd_val = quantiles[name]["weekday"][i]
            wknd_val = quantiles[name]["weekend"][i]
            gap_val = gaps[name][i]
            checks.append(check(f"{name} {label} weekday quantile", round(wkd_val, 6),
                                float(qrow["weekday_value"]), round(wkd_val, 6) == float(qrow["weekday_value"])))
            checks.append(check(f"{name} {label} weekend quantile", round(wknd_val, 6),
                                float(qrow["weekend_value"]), round(wknd_val, 6) == float(qrow["weekend_value"])))
            checks.append(check(f"{name} {label} gap", round(gap_val, 6),
                                float(qrow["gap_weekend_minus_weekday"]), round(gap_val, 6) == float(qrow["gap_weekend_minus_weekday"])))
            checks.append(check(f"{name} {label} CI low", round(ci_low[name][i], 6),
                                float(qrow["bootstrap_ci_low"]), round(ci_low[name][i], 6) == float(qrow["bootstrap_ci_low"])))
            checks.append(check(f"{name} {label} CI high", round(ci_high[name][i], 6),
                                float(qrow["bootstrap_ci_high"]), round(ci_high[name][i], 6) == float(qrow["bootstrap_ci_high"])))
            checks.append(check(f"{name} {label} half-width", round(half_width[name][i], 6),
                                float(qrow["half_width"]), round(half_width[name][i], 6) == float(qrow["half_width"])))
            checks.append(check(f"{name} {label} excludes zero", excludes[name][i],
                                qrow["ci_excludes_zero"].lower() == "true", excludes[name][i] == (qrow["ci_excludes_zero"].lower() == "true")))
            ep = p_mean["gap"]["quantiles"][i] if isinstance(p_mean["gap"]["quantiles"], list) else None
            checks.append(check(f"{name} {label} profile gap", round(gap_val, 6), round(float(ep), 6),
                                round(gap_val, 6) == round(float(ep), 6)))

        wkd_stats = stats[name]["weekday"]
        wknd_stats = stats[name]["weekend"]
        classified = classify_measure(gaps[name], ci_low[name], ci_high[name], wkd_stats, wknd_stats)
        # Tail statistics against profile + tail_summary.csv.
        trow = tail_csv[name]
        tail_fields = {
            "weekday_mean": wkd_stats["mean"],
            "weekend_mean": wknd_stats["mean"],
            "mean_gap": wknd_stats["mean"] - wkd_stats["mean"],
            "weekday_trimmed10_mean": wkd_stats["trimmed10_mean"],
            "weekend_trimmed10_mean": wknd_stats["trimmed10_mean"],
            "trimmed10_gap": wknd_stats["trimmed10_mean"] - wkd_stats["trimmed10_mean"],
            "weekday_top1_share": wkd_stats["top1_share"],
            "weekend_top1_share": wknd_stats["top1_share"],
            "weekday_mean_drop_top1": wkd_stats["mean_drop_top1"],
            "weekend_mean_drop_top1": wknd_stats["mean_drop_top1"],
            "mean_drop_top1_gap": wknd_stats["mean_drop_top1"] - wkd_stats["mean_drop_top1"],
            "top1_contrib_gap": wknd_stats["top_sum"] / wknd_stats["n"] - wkd_stats["top_sum"] / wkd_stats["n"],
            "top1_gap_fraction": classified["top1_gap_fraction"],
            "top1_count_weekday": wkd_stats["top1_count"],
            "top1_count_weekend": wknd_stats["top1_count"],
            "weekday_q99": quantiles[name]["weekday"][5],
            "weekend_count_above_weekday_q99": sum(1 for v in weekend_arrays[name] if v > quantiles[name]["weekday"][5]),
            "weekend_proportion_above_weekday_q99": sum(1 for v in weekend_arrays[name] if v > quantiles[name]["weekday"][5]) / wknd_stats["n"],
            "expected_count_under_equal_distribution": 0.01 * wknd_stats["n"],
            "observed_to_expected_ratio": (sum(1 for v in weekend_arrays[name] if v > quantiles[name]["weekday"][5]) / wknd_stats["n"]) / 0.01,
        }
        for field, recomputed in tail_fields.items():
            expected_csv = trow[field]
            recomputed_round6 = round(float(recomputed), 6)
            matches_csv = close(recomputed_round6, float(expected_csv), 1e-9)
            checks.append(check(f"{name} {field} (tail_summary.csv)", recomputed_round6, float(expected_csv), matches_csv))

        # Point/tail values also compared against profile measures.
        p_wkd = p_mean["weekday"]
        p_wknd = p_mean["weekend"]
        checks.append(check(f"{name} weekday n", wkd_stats["n"], p_wkd["n"], wkd_stats["n"] == p_wkd["n"]))
        checks.append(check(f"{name} weekend n", wknd_stats["n"], p_wknd["n"], wknd_stats["n"] == p_wknd["n"]))
        checks.append(check(f"{name} mean gap", round(tail_fields["mean_gap"], 6), round(float(p_mean["gap"]["mean_gap"]), 6),
                            close(tail_fields["mean_gap"], float(p_mean["gap"]["mean_gap"]), 1e-6)))
        checks.append(check(f"{name} trimmed gap", round(tail_fields["trimmed10_gap"], 6), round(float(p_mean["gap"]["trimmed10_gap"]), 6),
                            close(tail_fields["trimmed10_gap"], float(p_mean["gap"]["trimmed10_gap"]), 1e-6)))
        checks.append(check(f"{name} drop-top1 mean gap", round(tail_fields["mean_drop_top1_gap"], 6), round(float(p_mean["gap"]["mean_drop_top1_gap"]), 6),
                            close(tail_fields["mean_drop_top1_gap"], float(p_mean["gap"]["mean_drop_top1_gap"]), 1e-6)))
        checks.append(check(f"{name} top-1 contribution gap", round(tail_fields["top1_contrib_gap"], 6), round(float(p_mean["gap"]["top1_contrib_gap"]), 6),
                            close(tail_fields["top1_contrib_gap"], float(p_mean["gap"]["top1_contrib_gap"]), 1e-6)))
        checks.append(check(f"{name} top-1 gap fraction", round(tail_fields["top1_gap_fraction"], 6), round(float(p_mean["gap"]["top1_gap_fraction"]), 6),
                            close(tail_fields["top1_gap_fraction"], float(p_mean["gap"]["top1_gap_fraction"]), 1e-6)))
        ex = p_mean["exceedance"]
        checks.append(check(f"{name} weekend above weekday Q99 count", tail_fields["weekend_count_above_weekday_q99"],
                            ex["weekend_count_above_weekday_q99"],
                            tail_fields["weekend_count_above_weekday_q99"] == ex["weekend_count_above_weekday_q99"]))
        checks.append(check(f"{name} exceedance proportion", round(tail_fields["weekend_proportion_above_weekday_q99"], 6),
                            round(float(ex["weekend_proportion_above_weekday_q99"]), 6),
                            close(tail_fields["weekend_proportion_above_weekday_q99"], float(ex["weekend_proportion_above_weekday_q99"]), 1e-6)))
        checks.append(check(f"{name} expected count", round(tail_fields["expected_count_under_equal_distribution"], 6),
                            round(float(ex["expected_count_under_equal_distribution"]), 6),
                            close(tail_fields["expected_count_under_equal_distribution"], float(ex["expected_count_under_equal_distribution"]), 1e-6)))
        checks.append(check(f"{name} observed/expected ratio", round(tail_fields["observed_to_expected_ratio"], 6),
                            round(float(ex["observed_to_expected_ratio"]), 6),
                            close(tail_fields["observed_to_expected_ratio"], float(ex["observed_to_expected_ratio"]), 1e-6)))
        checks.append(check(f"{name} classification", classified["classification"], p_mean["classification"],
                            classified["classification"] == p_mean["classification"]))
        checks.append(check(f"{name} Q50 verdict", classified["verdicts"][2], p_mean["verdicts"]["required"]["median_Q50"],
                            classified["verdicts"][2] == p_mean["verdicts"]["required"]["median_Q50"]))
        checks.append(check(f"{name} Q25 verdict", classified["verdicts"][1], p_mean["verdicts"]["required"]["Q25"],
                            classified["verdicts"][1] == p_mean["verdicts"]["required"]["Q25"]))
        condition_keys = ("broad_q", "mean_not_top1_dominated", "broad_full", "tail_only_quantile_rule",
                          "tail_only_setup_rule", "top1_collapsed_mean_gap", "tail_driven_setup_rule",
                          "lower_four_gaps_not_above_threshold", "all_quantile_gaps_within_abs_threshold")
        p_conditions = {
            "broad_q": p_mean["conditions"]["broad_quantile_gaps_pass_median_q25"],
            "mean_not_top1_dominated": p_mean["conditions"]["mean_gap_not_top1_dominated"],
            "broad_full": p_mean["conditions"]["broad_full"],
            "tail_only_quantile_rule": p_mean["conditions"]["tail_only_quantile_rule"],
            "tail_only_setup_rule": p_mean["conditions"]["tail_only_setup_rule"],
            "top1_collapsed_mean_gap": p_mean["conditions"]["top1_collapsed_mean_gap"],
            "tail_driven_setup_rule": p_mean["conditions"]["tail_driven_setup_rule"],
            "lower_four_gaps_not_above_threshold": p_mean["conditions"]["lower_four_gaps_not_above_threshold"],
            "all_quantile_gaps_within_abs_threshold": p_mean["conditions"]["all_quantile_gaps_within_abs_threshold"],
        }
        for k in condition_keys:
            checks.append(check(f"{name} condition {k}", classified[k], p_conditions[k], classified[k] == p_conditions[k]))
        supplied_labels = ["10%", "25%", "50%", "75%", "90%", "99%"]
        recomputed_supp = dict(zip(supplied_labels, classified["verdicts"]))
        checks.append(check(f"{name} supplementary verdicts", recomputed_supp, p_mean["verdicts"]["supplementary"],
                            recomputed_supp == p_mean["verdicts"]["supplementary"]))

    required_halves = {
        "raw_characters Q25": half_width["raw_characters"][1],
        "raw_characters Q50": half_width["raw_characters"][2],
        "code_block_characters Q25": half_width["code_block_characters"][1],
        "code_block_characters Q50": half_width["code_block_characters"][2],
    }
    expected_halves = {"raw_characters Q25": 2.0, "raw_characters Q50": 3.0,
                       "code_block_characters Q25": 0.0, "code_block_characters Q50": 0.0}
    recomputed_halves = {k: round(v, 6) for k, v in required_halves.items()}
    halves_match = all(close(recomputed_halves[k], expected_halves[k], 1e-9) for k in expected_halves)
    checks.append(check("required half-width values", recomputed_halves, expected_halves, halves_match))
    interval_gate = all(v <= THRESHOLD for v in required_halves.values())
    day_gate = weekday_count >= MIN_DAY and weekend_count >= MIN_DAY
    checks.append(check("day-count floor gate", day_gate, True, day_gate))
    checks.append(check("required interval half-width gate", interval_gate, True, interval_gate))

    # Overall descriptive classification from the two measures.
    both_classes = [profile["measures"][n]["classification"] for n in ("raw_characters", "code_block_characters")]
    expected_classes = ["mixed/partial", "mixed/partial"]
    checks.append(check("per-measure classes", both_classes, expected_classes, both_classes == expected_classes))
    overall = f"mixed/partial: raw={both_classes[0]}; code-block={both_classes[1]}"
    checks.append(check("overall descriptive classification", overall, profile["overall_classification"],
                        overall == profile["overall_classification"]))

    # ---------- Parser audit from raw 200 rows ----------
    audit = json.loads((ROOT / "results/parser_audit.json").read_text())
    rows = audit["rows"]
    recomputed_agree = 0
    mismatch_ids: list[int] = []
    for row in rows:
        h = row["html"]
        m = row["markdown_route"]
        ok = abs(int(h["raw"]) - int(m["raw"])) <= 2 and abs(int(h["code"]) - int(m["code"])) <= 2 \
            and abs(int(h["prose"]) - int(m["prose"])) <= 1
        recomputed_agree += int(ok)
        if not ok:
            mismatch_ids.append(int(row["qid"]))
    checks.append(check("audit rows compared", len(rows), 200, len(rows) == 200))
    checks.append(check("audit agreement count", recomputed_agree, 194, recomputed_agree == 194))
    checks.append(check("audit mismatch ids", sorted(mismatch_ids), [898718, 1068664, 1071847, 1334171, 1404105, 1456329],
                        sorted(mismatch_ids) == [898718, 1068664, 1071847, 1334171, 1404105, 1456329]))
    audit_gate = len(rows) == 200 and recomputed_agree >= 190
    checks.append(check("parser audit gate", audit_gate, True, audit_gate))
    audit_ids_sorted = sorted(int(q) for q in audit["audit_ids_sorted"])
    audit_fp = hashlib.sha256("\n".join(str(q) for q in audit_ids_sorted).encode("ascii")).hexdigest()
    checks.append(check("parser audit sample fingerprint", audit_fp, audit["audit_sample_fingerprint"],
                        audit_fp == audit["audit_sample_fingerprint"]))
    checks.append(check("profile sample fingerprint", profile["sample_fingerprint"], audit_fp,
                        profile["sample_fingerprint"] == audit_fp))

    # ---------- Calibration / archive absence evidence from raw stage summary + calibration ----------
    calibration = json.loads((ROOT / "results/calibration.json").read_text())
    stage1 = json.loads((ROOT / "checkpoints/stage1_summary.json").read_text())
    archive_absent = all(v is False for v in calibration["archive"]["questions_present"].values())
    checks.append(check("calibration archive questions absent", archive_absent,
                        calibration["archive"]["questions_present"], archive_absent))
    checks.append(check("calibration gate passed", calibration["calibration_passed"], False,
                        calibration["calibration_passed"] is False))
    diag = calibration["diagnostic_live_api"]
    checks.append(check("live diagnostic canonical exact", bool(diag["canonical_matches_expected"]), True,
                        bool(diag["canonical_matches_expected"])))
    checks.append(check("live diagnostic all variants exact", bool(diag["all_variants_match"]), True,
                        bool(diag["all_variants_match"])))
    checks.append(check("stage1 checked ids found", stage1["checked_ids_found"],
                        {"1509657": False, "1509701": False},
                        stage1["checked_ids_found"] == {"1509657": False, "1509701": False}))
    checks.append(check("stage1 max question id", stage1["max_question_id"], 1509153, stage1["max_question_id"] == 1509153))
    checks.append(check("stage1 latest creation date", stage1["latest_creation_date"], "2024-03-31",
                        stage1["latest_creation_date"] == "2024-03-31"))
    count_integrity_flag = n_total != 408150
    checks.append(check("question-count integrity flag", count_integrity_flag, True, count_integrity_flag))

    # ---------- Archive checksums from raw archive + raw IA metadata ----------
    meta_path = ROOT / "scratch/meta/ia_meta.json"
    archive_path = ROOT / "scratch/askubuntu.com.7z"
    if meta_path.exists() and archive_path.exists():
        ia = json.loads(meta_path.read_text())
        entry = next(f for f in ia["files"] if f.get("name") == "askubuntu.com.7z")
        ia_subject = ia["metadata"].get("subject")
        size, md5, sha1 = file_hashes(archive_path)
        checks.append(check("archive byte size", size, int(entry["size"]), size == int(entry["size"])))
        checks.append(check("archive md5", md5, entry["md5"], md5 == entry["md5"]))
        checks.append(check("archive sha1", sha1, entry["sha1"], sha1 == entry["sha1"]))
        checks.append(check("archive IA mtime", int(entry["mtime"]), 1712475834, int(entry["mtime"]) == 1712475834))
        checks.append(check("archive IA subject", ia_subject, "Stack Exchange Data Dump - 2024-04-02",
                            ia_subject == "Stack Exchange Data Dump - 2024-04-02"))
        checks.append(check("archive checksum values", {"size": size, "md5": md5, "sha1": sha1},
                            {"size": 1071610861, "md5": "eb73b916968b8580e10f208941991eb3",
                             "sha1": "15102a3bfa4578cd67ed34df8952ed5064184c7a"},
                            size == 1071610861 and md5 == "eb73b916968b8580e10f208941991eb3"
                            and sha1 == "15102a3bfa4578cd67ed34df8952ed5064184c7a"))
    else:
        checks.append(check("archive raw files available", False, True,
                            meta_path.exists() and archive_path.exists()))

    # ---------- Verdict gate composition ----------
    all_pass_gates = calibration["calibration_passed"] and audit_gate and day_gate and interval_gate
    verdict = "cannot tell" if not all_pass_gates else overall
    checks.append(check("protocol verdict", verdict, profile["verdict"], verdict == profile["verdict"]))
    checks.append(check("profile verdict", profile["verdict"], "cannot tell", profile["verdict"] == "cannot tell"))
    checks.append(check("profile verdict status", profile["verdict_status"], "cannot tell", profile["verdict_status"] == "cannot tell"))
    failures = [c for c in checks if not c["match"]]
    result = {
        "script": "results/independent_audit.py",
        "root_anchor": "Path(__file__).resolve().parents[1]",
        "inputs": [
            "results/question_measures.csv.gz",
            "checkpoints/stage4_boot.npz",
            "results/parser_audit.json",
            "results/calibration.json",
            "checkpoints/stage1_summary.json",
            "scratch/meta/ia_meta.json",
            "scratch/askubuntu.com.7z",
        ],
        "comparison_targets": [
            "results/quantile_profile.json",
            "results/quantile_table.csv",
            "results/tail_summary.csv",
        ],
        "checks_total": len(checks),
        "checks_failed": len(failures),
        "all_checks_passed": not failures,
        "failures": failures,
        "checks": checks,
        "headline_values_recomputed": {
            "eligible_questions": n_total,
            "weekday_questions": weekday_count,
            "weekend_questions": weekend_count,
            "raw_weekday_quantiles": quantiles["raw_characters"]["weekday"],
            "raw_weekend_quantiles": quantiles["raw_characters"]["weekend"],
            "raw_gaps": gaps["raw_characters"],
            "code_block_weekday_quantiles": quantiles["code_block_characters"]["weekday"],
            "code_block_weekend_quantiles": quantiles["code_block_characters"]["weekend"],
            "code_block_gaps": gaps["code_block_characters"],
            "raw_ci_low": ci_low["raw_characters"],
            "raw_ci_high": ci_high["raw_characters"],
            "raw_half_width": half_width["raw_characters"],
            "code_block_ci_low": ci_low["code_block_characters"],
            "code_block_ci_high": ci_high["code_block_characters"],
            "code_block_half_width": half_width["code_block_characters"],
            "raw_exceedance_count": sum(1 for v in raw_wknd if v > quantiles["raw_characters"]["weekday"][5]),
            "code_block_exceedance_count": sum(1 for v in code_wknd if v > quantiles["code_block_characters"]["weekday"][5]),
            "parser_audit_agree": recomputed_agree,
            "parser_audit_rows": len(rows),
            "verdict": verdict,
            "overall_classification": overall,
            "required_half_widths": {k: round(v, 6) for k, v in required_halves.items()},
            "population_fingerprint": population_fp,
            "sample_fingerprint": audit_fp,
        },
    }
    out_path = ROOT / "results/independent_audit.json"
    out_path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"independent audit: {len(checks)} checks, {len(failures)} failures")
    if failures:
        for failure in failures[:20]:
            print("FAIL", failure["name"], "recomputed=", failure["recomputed"], "expected=", failure["expected"])
        return 1
    print("ALL INDEPENDENT AUDIT CHECKS PASSED")
    print("headline:", json.dumps(result["headline_values_recomputed"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
