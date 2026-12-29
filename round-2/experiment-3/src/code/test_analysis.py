#!/usr/bin/env python3
"""Unit tests for code/analysis.py quantile/tail/bootstrap/classification logic."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

CODE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE_DIR))
import analysis as A  # noqa: E402

THRESHOLD = 20.0


def make_stats(n: int, values: list[float], top_n: int | None = None) -> dict:
    x = np.asarray(values, dtype=np.float64)
    # day_stats uses the actual array; for direct classification tests pass arrays-like stats
    return A.day_stats(x)


def check_interval_verdict() -> None:
    assert A.interval_verdict(50.0, 40.0, 60.0) == "decided positive"
    assert A.interval_verdict(50.0, 20.0, 60.0) == "decided positive"  # half = 20 exactly allowed
    assert A.interval_verdict(50.0, 19.0, 60.0) == "cannot tell"       # half = 20.5 > 20
    assert A.interval_verdict(50.0, -10.0, 60.0) == "no difference"    # CI contains 0
    assert A.interval_verdict(10.0, 5.0, 15.0) == "no difference"      # |point| < 20
    assert A.interval_verdict(-50.0, -60.0, -40.0) == "decided negative"
    assert A.interval_verdict(-50.0, -60.0, -19.0) == "cannot tell"    # half = 20.5 > 20
    assert A.interval_verdict(None, None, None) == "cannot tell"
    assert A.interval_verdict(float("nan"), 1.0, 2.0) == "cannot tell"
    assert A.interval_verdict(-30.0, 1.0, 2.0) == "no difference"      # CI excludes zero on the wrong sign
    print("interval_verdict tests PASSED")


def check_quantiles_and_day_stats() -> None:
    x = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], dtype=np.int64)
    q = A.point_quantiles(x)
    specs = A.quantile_indices(len(x), A.PROBS)
    part_q = A.quantiles_from_partition(x, specs)
    for a, b in zip(q, part_q):
        assert abs(a - b) < 1e-12, (q, part_q)
    # Compare with numpy linear quantile for 100 random draws
    rng = np.random.default_rng(123)
    arr = rng.integers(0, 500, size=1000)
    specs = A.quantile_indices(len(arr), A.PROBS)
    q1 = A.point_quantiles(arr)
    q2 = A.quantiles_from_partition(arr, specs)
    for a, b in zip(q1, q2):
        assert abs(a - b) < 1e-9, (a, b)

    s = A.day_stats(np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 100], dtype=np.int64))
    n = 10
    k = int(math.floor(0.10 * n))  # 1
    assert s["n"] == 10
    assert abs(s["mean"] - 13.6) < 1e-12
    assert abs(s["trimmed10_mean"] - (1 + 2 + 3 + 4 + 5 + 6 + 7 + 8) / 8) < 1e-12
    mtop = max(1, int(math.floor(0.01 * n)))  # 1
    assert s["top1_count"] == 1
    assert abs(s["top_sum"] - 100.0) < 1e-12
    assert abs(s["top1_share"] - 100.0 / 136.0) < 1e-12
    assert abs(s["mean_drop_top1"] - (0 + 1 + 2 + 3 + 4 + 5 + 6 + 7 + 8) / 9) < 1e-12
    print("quantile/day_stats tests PASSED")


def _stats_from_summary(n: int, total: float, top_sum: float, top1_count: int,
                       mean_gap: float) -> tuple[dict, dict]:
    """Construct minimal stats dicts with exact fields read by classify_measure."""
    wknd = {
        "n": n, "mean": mean_gap + 100.0, "trimmed10_mean": mean_gap + 100.0,
        "mean_drop_top1": 100.0 + mean_gap - (top_sum / n),
        "top_sum": top_sum, "top1_share": top_sum / total,
    }
    wkd = {
        "n": n, "mean": 100.0, "trimmed10_mean": 100.0, "mean_drop_top1": 100.0,
        "top_sum": 0.0, "top1_share": 0.0,
    }
    return wknd, wkd


def check_classification_rules() -> None:
    # 1) distribution-wide inflation both measures (from proper arrays with uniform spread)
    wkd = np.full(550, 140, dtype=np.int64)
    wknd = np.full(550, 230, dtype=np.int64)
    # add checked calibration outliers similar to synthetic fixture
    wkd[-1] = 504
    wknd[-1] = 584
    raw = np.concatenate([wkd, wknd])
    weekend = np.array([False] * 550 + [True] * 550)
    ci_full = [50.0] * 6
    boot_map = {"raw_characters": np.tile(np.array([90.0] * 6), (10, 1)),
                "code_block_characters": np.tile(np.array([30.0] * 6), (10, 1))}
    prof = A.compute_profile(raw, raw, weekend, bootstrap_draws=10, seed=1,
                             run_bootstrap=False, boot_override=boot_map)
    m = prof["measures"]["raw_characters"]
    assert m["classification"] == "distribution-wide inflation", m["classification"]
    assert m["conditions"]["broad_quantile_gaps_pass_median_q25"] is True
    assert m["conditions"]["mean_gap_not_top1_dominated"] is True
    assert m["verdicts"]["required"]["median_Q50"] == "decided positive"
    assert A.gate_interval_ok(prof["measures"], THRESHOLD) is True
    assert A.overall_classification(prof["measures"]) == "distribution-wide inflation (ordinary posts longer on weekends)"
    # note code measure also uses same uniform arrays -> both distribution-wide

    # 2) tail-driven upper quantiles only (pseudocode tail_only): lower four gaps within ±20, upper gap >20
    diff = [0.0, 0.0, 0.0, 0.0, 30.0, 35.0]
    ci_lo = [-1.0, -1.0, -1.0, -1.0, -2.0, -2.0]
    ci_hi = [1.0, 1.0, 1.0, 1.0, 32.0, 37.0]
    wknd_s, wkd_s = _stats_from_summary(100, 10000.0, 100.0, 1, 10.0)
    out = A.classify_measure(diff, ci_lo, ci_hi, wknd_s, wkd_s,
                             {"weekday_q99": 0.0, "weekend_count_above_weekday_q99": 0,
                              "weekend_proportion_above_weekday_q99": 0.0,
                              "expected_count_under_equal_distribution": 1.0,
                              "observed_to_expected_ratio": 0.0})
    assert out["classification"] == "tail-driven inflation (upper quantiles only)", out["classification"]
    assert out["conditions"]["tail_only_quantile_rule"] is True
    assert out["conditions"]["tail_only_setup_rule"] is True

    # 3) setup-rule extra: gaps all <=20 at lower four (including negative) and drop-top-1 collapse
    diff = [10.0, 5.0, 5.0, 5.0, 10.0, 10.0]
    wknd_s, wkd_s = _stats_from_summary(100, 20000.0, 5000.0, 1, 50.0)
    # construct drop gap <=20: wknd drop mean = 100 + mean_gap - top_sum/n = 100+50-50=100 -> gap 0
    out = A.classify_measure(diff, [-1.0] * 6, [11.0] * 6, wknd_s, wkd_s,
                             {"weekday_q99": 0.0, "weekend_count_above_weekday_q99": 0,
                              "weekend_proportion_above_weekday_q99": 0.0,
                              "expected_count_under_equal_distribution": 1.0,
                              "observed_to_expected_ratio": 0.0})
    assert out["conditions"]["top1_collapsed_mean_gap"] is True
    assert out["conditions"]["tail_driven_setup_rule"] is True
    assert out["classification"] == "tail-driven inflation (mean gap collapses after dropping top 1%)"

    # 4) central quantile gaps pass but mean gap dominated by top 1%
    diff = [5.0, 25.0, 25.0, 25.0, 10.0, 10.0]
    wknd_s, wkd_s = _stats_from_summary(100, 20000.0, 6000.0, 1, 100.0)
    out = A.classify_measure(diff, [-1.0, 15.0, 15.0, 15.0, -1.0, -1.0],
                             [11.0, 35.0, 35.0, 35.0, 11.0, 11.0], wknd_s, wkd_s,
                             {"weekday_q99": 0.0, "weekend_count_above_weekday_q99": 0,
                              "weekend_proportion_above_weekday_q99": 0.0,
                              "expected_count_under_equal_distribution": 1.0,
                              "observed_to_expected_ratio": 0.0})
    assert out["conditions"]["broad_quantile_gaps_pass_median_q25"] is True
    assert out["conditions"]["mean_gap_not_top1_dominated"] is False
    assert out["classification"] == "central quantile gaps pass but mean gap dominated by top 1%"

    # 5) opposite sign (weekend shorter) for median
    diff = [-30.0, -30.0, -30.0, -30.0, -30.0, -30.0]
    wknd_s, wkd_s = _stats_from_summary(100, 10000.0, 100.0, 1, -30.0)
    out = A.classify_measure(diff, [-45.0] * 6, [-15.0] * 6, wknd_s, wkd_s,
                             {"weekday_q99": 0.0, "weekend_count_above_weekday_q99": 0,
                              "weekend_proportion_above_weekday_q99": 0.0,
                              "expected_count_under_equal_distribution": 1.0,
                              "observed_to_expected_ratio": 0.0})
    assert out["verdicts"]["required"]["median_Q50"] == "decided negative"
    assert out["classification"] == "opposite sign (weekend shorter)"

    # 6) all gaps within ±20 -> no material difference
    diff = [0.0] * 6
    wknd_s, wkd_s = _stats_from_summary(100, 10000.0, 100.0, 1, 0.0)
    out = A.classify_measure(diff, [-1.0] * 6, [1.0] * 6, wknd_s, wkd_s,
                             {"weekday_q99": 0.0, "weekend_count_above_weekday_q99": 0,
                              "weekend_proportion_above_weekday_q99": 0.0,
                              "expected_count_under_equal_distribution": 1.0,
                              "observed_to_expected_ratio": 0.0})
    assert out["classification"] == "no material difference"

    # 7) gate_interval_ok false when one required half-width >20
    prof2 = A.compute_profile(raw, raw, weekend, bootstrap_draws=10, seed=1,
                              run_bootstrap=False,
                              boot_override={"raw_characters": np.tile(np.array([90.0] * 6), (10, 1)),
                                             "code_block_characters": np.tile(np.array([30.0] * 6), (10, 1))})
    prof2["measures"]["raw_characters"]["bootstrap"]["half_width"][A.I25] = 21.0
    assert A.gate_interval_ok(prof2["measures"], THRESHOLD) is False
    print("classification/conditions tests PASSED")


def check_bootstrap_determinism() -> None:
    raw = np.array([10, 20, 30, 40, 50, 60, 70, 80, 100, 120,
                    20, 30, 40, 50, 60, 70, 80, 90, 110, 130], dtype=np.int64)
    code = np.array([2, 3, 4, 5, 6, 7, 8, 9, 10, 12,
                     3, 4, 5, 6, 7, 8, 9, 10, 11, 13], dtype=np.int64)
    weekend = np.array([False] * 10 + [True] * 10)
    b1 = A.bootstrap_quantile_differences(raw, code, weekend, draws=200, seed=20261229)
    b2 = A.bootstrap_quantile_differences(raw, code, weekend, draws=200, seed=20261229)
    assert np.array_equal(b1["boot_raw"], b2["boot_raw"])
    assert np.array_equal(b1["boot_code_block"], b2["boot_code_block"])
    # Same row index draws shared by both measures: verify by direct recompute for draw 0
    rng = np.random.default_rng(20261229)
    idx_wkd = rng.integers(0, 10, size=10, dtype=np.int32)
    idx_wknd = rng.integers(0, 10, size=10, dtype=np.int32)
    specs_wkd = A.quantile_indices(10, A.PROBS)
    specs_wknd = A.quantile_indices(10, A.PROBS)
    q_wknd_raw = A.quantiles_from_partition(raw[10:][idx_wknd], specs_wknd)
    q_wkd_raw = A.quantiles_from_partition(raw[:10][idx_wkd], specs_wkd)
    q_wknd_code = A.quantiles_from_partition(code[10:][idx_wknd], specs_wknd)
    q_wkd_code = A.quantiles_from_partition(code[:10][idx_wkd], specs_wkd)
    assert np.allclose(b1["boot_raw"][0], np.asarray(q_wknd_raw) - np.asarray(q_wkd_raw))
    assert np.allclose(b1["boot_code_block"][0], np.asarray(q_wknd_code) - np.asarray(q_wkd_code))
    # Different seed should usually differ
    b3 = A.bootstrap_quantile_differences(raw, code, weekend, draws=200, seed=7)
    assert not np.array_equal(b1["boot_raw"], b3["boot_raw"])
    print("bootstrap determinism/shared-index tests PASSED")


def main() -> int:
    check_interval_verdict()
    check_quantiles_and_day_stats()
    check_classification_rules()
    check_bootstrap_determinism()
    print("analysis unit tests PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
