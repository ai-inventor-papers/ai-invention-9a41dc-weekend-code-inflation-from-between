#!/usr/bin/env python3
"""Quantile/tail statistics, pooled bootstrap, and verdict classification.

Implements STEP 7-9 of the artifact plan exactly:
  * pooled weekday/weekend quantiles at 10, 25, 50, 75, 90, 99%
  * weekend-minus-weekday gaps at each quantile
  * 10% trimmed means (drop floor(0.10 n) from each tail)
  * top-1% share of each day's mean and mean after dropping each day's top 1%
  * exceedance of weekend questions above weekday Q99
  * 10,000 bootstrap draws with seed 20261229, weekday and weekend questions
    resampled separately, same row draws shared by raw and code-block measures
  * interval verdicts and per-measure classifications, broad/tail conditions.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

PROBS = [0.10, 0.25, 0.50, 0.75, 0.90, 0.99]
QUANTILE_LABELS = ["10%", "25%", "50%", "75%", "90%", "99%"]
I10, I25, I50, I75, I90, I99 = 0, 1, 2, 3, 4, 5
CHAR_THRESHOLD = 20.0
MEASURE_NAMES = ("raw_characters", "code_block_characters")


def _finite_or_none(v: float | None) -> float | None:
    if v is None:
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def point_quantiles(x: np.ndarray) -> list[float]:
    """Linear-interpolation quantiles (numpy method='linear')."""
    if x.size == 0:
        return [float("nan")] * len(PROBS)
    return [float(np.quantile(x, p, method="linear")) for p in PROBS]


def quantile_indices(n: int, probs: list[float]) -> list[tuple[int, int, float]]:
    """Precompute (lo, hi, frac) order-statistic positions for linear quantiles."""
    specs: list[tuple[int, int, float]] = []
    for p in probs:
        h = (n - 1) * p
        lo = int(math.floor(h))
        hi = int(math.ceil(h))
        frac = float(h - lo)
        specs.append((lo, hi, frac))
    return specs


def quantiles_from_partition(x: np.ndarray, specs: list[tuple[int, int, float]]) -> list[float]:
    """Linear quantiles for precomputed specs using O(n) np.partition per draw."""
    if x.size == 0:
        return [float("nan")] * len(specs)
    ks = sorted({lo for lo, hi, frac in specs} | {hi for lo, hi, frac in specs})
    part = np.partition(x, ks)
    out: list[float] = []
    for lo, hi, frac in specs:
        lo_v = float(part[lo])
        hi_v = float(part[hi])
        out.append(lo_v + (hi_v - lo_v) * frac)
    return out


def day_stats(x: np.ndarray) -> dict[str, Any]:
    """Mean, 10% trimmed mean, top-1% share and top-1%-removed mean for one day."""
    n = int(x.size)
    if n == 0:
        nan = float("nan")
        return {
            "n": 0, "mean": nan, "trimmed10_mean": nan,
            "top1_count": 0, "top_sum": nan, "top1_share": nan,
            "mean_drop_top1": nan, "total_sum": 0.0,
            "min": None, "max": None,
        }
    xs = np.sort(x.astype(np.float64))
    total = float(np.sum(xs))
    mean = float(np.mean(xs))
    k = int(math.floor(0.10 * n))
    trimmed10 = float(np.mean(xs[k:n - k])) if n > 2 * k else float("nan")
    mtop = max(1, int(math.floor(0.01 * n)))
    top_sum = float(np.sum(xs[n - mtop:]))
    top1_share = (top_sum / total) if total > 0 else float("nan")
    mean_drop_top1 = float(np.mean(xs[:n - mtop])) if n - mtop > 0 else float("nan")
    return {
        "n": n,
        "mean": mean,
        "trimmed10_mean": trimmed10,
        "top1_count": mtop,
        "top_sum": top_sum,
        "top1_share": top1_share,
        "mean_drop_top1": mean_drop_top1,
        "total_sum": total,
        "min": float(xs[0]),
        "max": float(xs[-1]),
    }


def interval_verdict(
    point: float | None, ci_low: float | None, ci_high: float | None,
    threshold: float = CHAR_THRESHOLD,
) -> str:
    """STEP 9 interval verdict for one quantile gap."""
    if point is None or ci_low is None or ci_high is None:
        return "cannot tell"
    if not (math.isfinite(point) and math.isfinite(ci_low) and math.isfinite(ci_high)):
        return "cannot tell"
    half = (ci_high - ci_low) / 2.0
    if ci_low <= 0.0 <= ci_high:
        return "no difference"
    if abs(point) < threshold:
        return "no difference"
    if point > 0.0 and ci_low > 0.0:
        return "decided positive" if half <= threshold else "cannot tell"
    if point < 0.0 and ci_high < 0.0:
        return "decided negative" if half <= threshold else "cannot tell"
    return "no difference"


def bootstrap_quantile_differences(
    raw_arr: np.ndarray,
    code_arr: np.ndarray,
    is_weekend: np.ndarray,
    draws: int,
    seed: int,
) -> dict[str, Any]:
    """10,000-draw pooled bootstrap of the six weekend-minus-weekday quantile gaps.

    Each draw resamples weekday questions and weekend questions separately with
    replacement; the same weekday/weekend row-index draw is reused for both
    measures.  Linear quantiles use precomputed order-statistic positions and
    np.partition.
    """
    weekday_mask = ~is_weekend
    raw_wkd = raw_arr[weekday_mask]
    raw_wknd = raw_arr[is_weekend]
    code_wkd = code_arr[weekday_mask]
    code_wknd = code_arr[is_weekend]
    n_wkd = int(raw_wkd.size)
    n_wknd = int(raw_wknd.size)
    if n_wkd == 0 or n_wknd == 0 or draws <= 0:
        return {
            "draws": 0,
            "seed": int(seed),
            "boot_raw": None,
            "boot_code_block": None,
            "specs": None,
        }
    spec_wkd = quantile_indices(n_wkd, PROBS)
    spec_wknd = quantile_indices(n_wknd, PROBS)
    boot_raw = np.empty((draws, len(PROBS)), dtype=np.float64)
    boot_code = np.empty((draws, len(PROBS)), dtype=np.float64)
    rng = np.random.default_rng(seed)
    for b in range(draws):
        idx_wkd = rng.integers(0, n_wkd, size=n_wkd, dtype=np.int32)
        idx_wknd = rng.integers(0, n_wknd, size=n_wknd, dtype=np.int32)
        xd = raw_wkd[idx_wkd]
        xw = raw_wknd[idx_wknd]
        q_wknd = quantiles_from_partition(xw, spec_wknd)
        q_wkd = quantiles_from_partition(xd, spec_wkd)
        boot_raw[b, :] = np.asarray(q_wknd, dtype=np.float64) - np.asarray(q_wkd, dtype=np.float64)

        xd = code_wkd[idx_wkd]
        xw = code_wknd[idx_wknd]
        q_wknd = quantiles_from_partition(xw, spec_wknd)
        q_wkd = quantiles_from_partition(xd, spec_wkd)
        boot_code[b, :] = np.asarray(q_wknd, dtype=np.float64) - np.asarray(q_wkd, dtype=np.float64)
    return {
        "draws": int(draws),
        "seed": int(seed),
        "specs": {"weekday": spec_wkd, "weekend": spec_wknd},
        "boot_raw": boot_raw,
        "boot_code_block": boot_code,
    }


def _ci_summary(boot: np.ndarray) -> dict[str, list]:
    ci_low: list[float] = []
    ci_high: list[float] = []
    half_width: list[float] = []
    excludes_zero: list[bool] = []
    for i in range(len(PROBS)):
        vals = boot[:, i]
        low = float(np.percentile(vals, 2.5))
        high = float(np.percentile(vals, 97.5))
        ci_low.append(low)
        ci_high.append(high)
        half_width.append((high - low) / 2.0)
        excludes_zero.append(bool(low > 0.0 or high < 0.0))
    return {
        "ci_low": ci_low,
        "ci_high": ci_high,
        "half_width": half_width,
        "excludes_zero": excludes_zero,
    }


def classify_measure(
    diff_q: list[float],
    ci_low: list[float] | None,
    ci_high: list[float] | None,
    stats_wknd: dict[str, Any],
    stats_wkd: dict[str, Any],
    exceedance: dict[str, Any],
) -> dict[str, Any]:
    """STEP 9 per-measure conditions and classification (exact rule texts)."""
    mean_gap = stats_wknd["mean"] - stats_wkd["mean"]
    drop_gap = stats_wknd["mean_drop_top1"] - stats_wkd["mean_drop_top1"]
    top_contrib_gap = (stats_wknd["top_sum"] / stats_wknd["n"]) - (
        stats_wkd["top_sum"] / stats_wkd["n"]
    ) if stats_wknd["n"] and stats_wkd["n"] else float("nan")
    top_fraction = (
        top_contrib_gap / mean_gap
        if mean_gap is not None and math.isfinite(mean_gap) and abs(mean_gap) > 0.0
        else float("nan")
    )
    top1_share_w = stats_wknd["top1_share"]
    top1_share_d = stats_wkd["top1_share"]

    has_ci = ci_low is not None and ci_high is not None
    if has_ci:
        excludes = [bool(low > 0.0 or high < 0.0) for low, high in zip(ci_low, ci_high)]
        halfs = [(high - low) / 2.0 for low, high in zip(ci_low, ci_high)]
    else:
        excludes = [False] * len(PROBS)
        halfs = [float("nan")] * len(PROBS)

    broad_q = bool(
        diff_q[I50] > CHAR_THRESHOLD and diff_q[I25] > CHAR_THRESHOLD
        and excludes[I50] and excludes[I25]
        and halfs[I50] <= CHAR_THRESHOLD and halfs[I25] <= CHAR_THRESHOLD
    )
    mean_not_top1_dominated = bool(
        math.isfinite(mean_gap) and mean_gap > CHAR_THRESHOLD
        and math.isfinite(drop_gap) and drop_gap > CHAR_THRESHOLD
        and math.isfinite(top1_share_w) and top1_share_w < 0.50
        and math.isfinite(top1_share_d) and top1_share_d < 0.50
        and math.isfinite(top_fraction) and top_fraction < 0.50
    )
    broad_m = broad_q and mean_not_top1_dominated

    tail_only_m = bool(
        all(abs(diff_q[i]) <= CHAR_THRESHOLD for i in (I10, I25, I50, I75))
        and (diff_q[I90] > CHAR_THRESHOLD or diff_q[I99] > CHAR_THRESHOLD)
    )
    # Setup-answer wording: gaps at 10/25/50/75 do not exceed 20 (not absolute),
    # upper tail exceedance above 20, OR dropping top 1% collapses mean gap <=20.
    lower_four_not_above = bool(all(diff_q[i] <= CHAR_THRESHOLD for i in (I10, I25, I50, I75)))
    tail_only_setup = bool(
        lower_four_not_above and (diff_q[I90] > CHAR_THRESHOLD or diff_q[I99] > CHAR_THRESHOLD)
    )
    top1_collapsed_mean_gap = bool(
        math.isfinite(mean_gap) and mean_gap > CHAR_THRESHOLD
        and math.isfinite(drop_gap) and drop_gap <= CHAR_THRESHOLD
    )
    tail_driven_setup = bool(tail_only_setup or top1_collapsed_mean_gap)
    all_within_threshold = bool(all(abs(d) <= CHAR_THRESHOLD for d in diff_q))

    v50 = interval_verdict(diff_q[I50], ci_low[I50] if has_ci else None,
                           ci_high[I50] if has_ci else None)
    v25 = interval_verdict(diff_q[I25], ci_low[I25] if has_ci else None,
                           ci_high[I25] if has_ci else None)

    if broad_m:
        class_m = "distribution-wide inflation"
    elif broad_q:
        class_m = "central quantile gaps pass but mean gap dominated by top 1%"
    elif v50 == "decided negative" or v25 == "decided negative":
        class_m = "opposite sign (weekend shorter)"
    elif tail_only_m:
        class_m = "tail-driven inflation (upper quantiles only)"
    elif top1_collapsed_mean_gap:
        class_m = "tail-driven inflation (mean gap collapses after dropping top 1%)"
    elif all_within_threshold:
        class_m = "no material difference"
    else:
        class_m = "mixed/partial"

    verdicts_required = {"median_Q50": v50, "Q25": v25}
    verdicts_supplementary = {
        label: interval_verdict(diff_q[i], ci_low[i] if has_ci else None,
                                ci_high[i] if has_ci else None)
        for i, label in enumerate(QUANTILE_LABELS)
    }
    return {
        "mean_gap": mean_gap,
        "trimmed10_gap": stats_wknd["trimmed10_mean"] - stats_wkd["trimmed10_mean"],
        "mean_drop_top1_gap": drop_gap,
        "top1_contrib_gap": top_contrib_gap,
        "top1_gap_fraction": _finite_or_none(top_fraction),
        "top1_share_weekday": _finite_or_none(top1_share_d),
        "top1_share_weekend": _finite_or_none(top1_share_w),
        "conditions": {
            "broad_quantile_gaps_pass_median_q25": broad_q,
            "mean_gap_not_top1_dominated": mean_not_top1_dominated,
            "broad_full": broad_m,
            "tail_only_quantile_rule": tail_only_m,
            "tail_only_setup_rule": tail_only_setup,
            "top1_collapsed_mean_gap": top1_collapsed_mean_gap,
            "tail_driven_setup_rule": tail_driven_setup,
            "lower_four_gaps_not_above_threshold": lower_four_not_above,
            "all_quantile_gaps_within_abs_threshold": all_within_threshold,
        },
        "max_abs_lower_four_gap": float(max(abs(diff_q[i]) for i in (I10, I25, I50, I75))),
        "classification": class_m,
        "classification_setup_rule": (
            "distribution-wide inflation" if broad_m else
            ("tail-driven inflation" if tail_driven_setup else class_m)
        ),
        "verdicts": {
            "required": verdicts_required,
            "supplementary": verdicts_supplementary,
        },
    }


def compute_profile(
    raw_arr: np.ndarray,
    code_arr: np.ndarray,
    is_weekend: np.ndarray,
    *,
    bootstrap_draws: int = 10000,
    seed: int = 20261229,
    run_bootstrap: bool = True,
    boot_override: dict[str, np.ndarray] | None = None,
) -> dict[str, Any]:
    """Compute per-measure profile tables, bootstrap intervals and classes."""
    weekday_mask = ~is_weekend
    n_wkd = int(weekday_mask.sum())
    n_wknd = int(is_weekend.sum())
    measures: dict[str, Any] = {}
    for name, arr in (("raw_characters", raw_arr), ("code_block_characters", code_arr)):
        arr_wkd = arr[weekday_mask]
        arr_wknd = arr[is_weekend]
        q_wkd = point_quantiles(arr_wkd)
        q_wknd = point_quantiles(arr_wknd)
        diff_q = [q_wknd[i] - q_wkd[i] for i in range(len(PROBS))]
        stats_wkd = day_stats(arr_wkd)
        stats_wknd = day_stats(arr_wknd)
        wkd_q99 = q_wkd[I99]
        exceed_count = int(np.sum(arr_wknd > wkd_q99)) if n_wknd else 0
        exceed_prop = (exceed_count / n_wknd) if n_wknd else float("nan")
        expected = 0.01 * n_wknd
        ratio = (exceed_prop / 0.01) if n_wknd else float("nan")
        exceedance = {
            "weekday_q99": float(wkd_q99),
            "weekend_count_above_weekday_q99": exceed_count,
            "weekend_proportion_above_weekday_q99": _finite_or_none(exceed_prop),
            "expected_count_under_equal_distribution": float(expected),
            "observed_to_expected_ratio": _finite_or_none(ratio),
        }
        measures[name] = {
            "n_weekday": n_wkd,
            "n_weekend": n_wknd,
            "threshold_characters": CHAR_THRESHOLD,
            "quantile_probabilities": PROBS,
            "weekday": {**stats_wkd, "quantiles": q_wkd},
            "weekend": {**stats_wknd, "quantiles": q_wknd},
            "gap": {
                "quantiles": diff_q,
                "mean_gap": stats_wknd["mean"] - stats_wkd["mean"],
                "trimmed10_gap": stats_wknd["trimmed10_mean"] - stats_wkd["trimmed10_mean"],
                "mean_drop_top1_gap": stats_wknd["mean_drop_top1"] - stats_wkd["mean_drop_top1"],
            },
            "exceedance": exceedance,
            "bootstrap": None,
            "conditions": None,
            "classification": None,
            "verdicts": None,
        }

    boot_map = None
    boot_out = None
    if boot_override is not None and n_wkd > 0 and n_wknd > 0:
        br = boot_override.get("raw_characters")
        bc = boot_override.get("code_block_characters")
        if br is None or bc is None or br.shape != (bootstrap_draws, len(PROBS)) or bc.shape != (bootstrap_draws, len(PROBS)):
            raise ValueError("boot_override has wrong shape for the requested bootstrap settings")
        boot_map = {"raw_characters": br, "code_block_characters": bc}
        boot_out = {"boot_raw": br, "boot_code_block": bc}
    elif run_bootstrap and bootstrap_draws > 0 and n_wkd > 0 and n_wknd > 0:
        boot_out = bootstrap_quantile_differences(raw_arr, code_arr, is_weekend,
                                                  bootstrap_draws, seed)
        boot_map = {
            "raw_characters": boot_out["boot_raw"],
            "code_block_characters": boot_out["boot_code_block"],
        }
    if boot_map is not None:
        for name in MEASURE_NAMES:
            boot = boot_map[name]
            ci = _ci_summary(boot)
            m = measures[name]
            m["bootstrap"] = {
                "draws": int(bootstrap_draws),
                "seed": int(seed),
                "quantile_probabilities": PROBS,
                "ci_low": ci["ci_low"],
                "ci_high": ci["ci_high"],
                "half_width": ci["half_width"],
                "excludes_zero": ci["excludes_zero"],
                "point_gap": m["gap"]["quantiles"],
            }
            class_info = classify_measure(
                m["gap"]["quantiles"], ci["ci_low"], ci["ci_high"],
                m["weekend"], m["weekday"], m["exceedance"],
            )
            # merge derived gap/tail fields produced by classify_measure
            m["gap"].update({
                "top1_contrib_gap": class_info["top1_contrib_gap"],
                "top1_gap_fraction": class_info["top1_gap_fraction"],
            })
            m["conditions"] = class_info["conditions"]
            m["classification"] = class_info["classification"]
            m["classification_setup_rule"] = class_info["classification_setup_rule"]
            m["verdicts"] = class_info["verdicts"]
    return {
        "n_weekday": n_wkd,
        "n_weekend": n_wknd,
        "measures": measures,
        "_boot": boot_out,
    }


def overall_classification(measures: dict[str, Any]) -> str:
    """STEP 9 overall classification from the two per-measure classes."""
    raw_class = measures["raw_characters"].get("classification")
    code_class = measures["code_block_characters"].get("classification")
    classes = [raw_class, code_class]
    if raw_class == "distribution-wide inflation" and code_class == "distribution-wide inflation":
        return "distribution-wide inflation (ordinary posts longer on weekends)"
    if raw_class == "tail-driven inflation (upper quantiles only)" and \
            code_class == "tail-driven inflation (upper quantiles only)":
        return "tail-driven inflation (upper tail only)"
    if raw_class == "no material difference" and code_class == "no material difference":
        return "no material difference"
    if any(c is not None and c.startswith("opposite sign") for c in classes):
        return f"opposite sign (weekend shorter) alongside per-measure classes: raw={raw_class}; code-block={code_class}"
    return f"mixed/partial: raw={raw_class}; code-block={code_class}"


def median_verdicts(measures: dict[str, Any]) -> dict[str, str]:
    out = {}
    for name in MEASURE_NAMES:
        v = measures[name].get("verdicts")
        out[name] = v["required"]["median_Q50"] if v else "cannot tell"
    return out


def gate_interval_ok(measures: dict[str, Any], threshold: float = CHAR_THRESHOLD) -> bool:
    """All four required intervals (raw/code-block median and Q25) half-width <=20."""
    for name in MEASURE_NAMES:
        boot = measures[name].get("bootstrap")
        if not boot:
            return False
        halfs = boot["half_width"]
        if not (math.isfinite(halfs[I50]) and halfs[I50] <= threshold
                and math.isfinite(halfs[I25]) and halfs[I25] <= threshold):
            return False
    return True
