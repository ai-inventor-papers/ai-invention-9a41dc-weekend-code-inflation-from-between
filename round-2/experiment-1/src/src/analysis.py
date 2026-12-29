#!/usr/bin/env python3
"""Pooled bootstrap, account-tag strata construction, account-cluster bootstrap, diagnostics, verdict."""
from __future__ import annotations

import math
import time
from collections import defaultdict

import numpy as np

from config import (
    SEED, DRAWS, CLOSE_WINDOW, THRESH_CHARS, THRESH_PROSE, THRESH_SHARE,
    MIN_STRATA, MAX_SHARE_HALF_WIDTH, MAX_POOLED_CHARS_HALF_WIDTH, tag_is_metadata,
)

MEASURES = ("raw", "code", "outside", "prose", "share")
MEASURE_THRESHOLDS = {"raw": THRESH_CHARS, "code": THRESH_CHARS, "outside": THRESH_CHARS,
                      "prose": THRESH_PROSE, "share": THRESH_SHARE}


def _median_inplace(arr: np.ndarray) -> float:
    """Median of a disposable copy using in-place quickselect (same semantics as np.median)."""
    n = arr.shape[0]
    if n == 0:
        raise ValueError("empty array")
    k1 = (n - 1) // 2
    k2 = n // 2
    arr.partition([k1, k2])
    if k1 == k2:
        return float(arr[k1])
    return (float(arr[k1]) + float(arr[k2])) / 2.0


def percentile_ci(draws: np.ndarray) -> tuple[float, float, float]:
    """Linear-interpolated percentile 95% interval and half-width."""
    finite = draws[np.isfinite(draws)]
    lo, hi = np.percentile(finite, [2.5, 97.5], method="linear")
    lo_f, hi_f = float(lo), float(hi)
    return lo_f, hi_f, (hi_f - lo_f) / 2.0


def pooled_measure_stats(we_vals: np.ndarray, wd_vals: np.ndarray, measure: str,
                         draws: int = DRAWS, seed: int = SEED) -> dict:
    """Point weekday/weekend medians + 10,000-draw independent bootstrap interval."""
    n_wd = int(wd_vals.shape[0])
    n_we = int(we_vals.shape[0])
    med_wd = float(np.median(wd_vals))
    med_we = float(np.median(we_vals))
    diff = med_we - med_wd
    rng = np.random.default_rng(seed)  # fresh generator per measure stream
    b_draws = np.empty(draws, dtype=np.float64)
    for b in range(draws):
        iwd = rng.integers(0, n_wd, n_wd)
        iwe = rng.integers(0, n_we, n_we)
        a_wd = wd_vals[iwd]
        m_wd = _median_inplace(a_wd)
        a_we = we_vals[iwe]
        m_we = _median_inplace(a_we)
        b_draws[b] = m_we - m_wd
    lo, hi, half = percentile_ci(b_draws)
    return {
        "measure": measure,
        "n_weekday": n_wd,
        "n_weekend": n_we,
        "median_weekday": med_wd,
        "median_weekend": med_we,
        "diff": diff,
        "ci_lo": lo,
        "ci_hi": hi,
        "half_width": half,
        "draws": draws,
        "seed": seed,
    }


def pooled_quartile_diffs(we_vals: np.ndarray, wd_vals: np.ndarray, percentiles=(25, 75, 90)) -> dict:
    """Descriptive pooled percentile differences (weekend minus weekday); never verdict inputs."""
    out = {}
    for p in percentiles:
        wd_p = float(np.percentile(wd_vals, p, method="linear"))
        we_p = float(np.percentile(we_vals, p, method="linear"))
        out[f"p{p}"] = {"weekday": wd_p, "weekend": we_p, "diff": we_p - wd_p}
    return out


# -----------------------------------------------------------------------------
# Account-tag strata
# -----------------------------------------------------------------------------

def build_strata(data: dict, vocab: list[str]) -> dict:
    """Build (OwnerUserId, tag) account-tag strata; split topic vs metadata; close subsets.

    data arrays must all be indexed by the same question position (n questions):
      owner (int64, -1 missing), tag_offsets (int32 n+1), tag_ids (int32),
      is_weekend (uint8), ts (int64), raw/code/outside/prose (int32), share (float64 NaN if raw 0).
    """
    n = int(data["owner"].shape[0])
    ntags = len(vocab)
    owner = data["owner"]
    tag_offsets = data["tag_offsets"]
    tag_ids = data["tag_ids"]
    is_weekend = data["is_weekend"]
    ts = data["ts"]
    arrs = {m: data[m] for m in MEASURES}  # share may be float64 with NaN

    # Buckets keyed by owner*ntags + tag_id
    buckets: dict[int, list[int]] = {}
    for i in range(n):
        o = int(owner[i])
        if o < 0:
            continue
        lo = int(tag_offsets[i]); hi = int(tag_offsets[i + 1])
        for k in range(lo, hi):
            key = o * ntags + int(tag_ids[k])
            lst = buckets.get(key)
            if lst is None:
                buckets[key] = [i]
            else:
                lst.append(i)

    t0 = time.time()
    # Record lists per set
    topic_all_rec: list[dict] = []
    topic_close_rec: list[dict] = []
    meta_rec: list[dict] = []

    coverage_topic_all = np.zeros(n, dtype=bool)
    coverage_topic_close = np.zeros(n, dtype=bool)
    coverage_any = np.zeros(n, dtype=bool)

    unique_tag_ids_in_strata = set()  # for metadata tag class checks
    n_buckets = len(buckets)
    n_buckets_both_days = 0
    n_close_pairs_topic = 0
    n_no_close_pair_topic = 0

    def day_stats(ids_wd: np.ndarray, ids_we: np.ndarray) -> tuple[np.ndarray, int, int]:
        """Return diffs array (5,) with NaN for undefined share, and share-defined day counts."""
        diffs = np.empty(5, dtype=np.float64)
        for mi, m in enumerate(MEASURES):
            if m == "share":
                continue
            diffs[mi] = float(np.median(arrs[m][ids_we])) - float(np.median(arrs[m][ids_wd]))
        wd_raw_ok = ids_wd[data["raw"][ids_wd] > 0]
        we_raw_ok = ids_we[data["raw"][ids_we] > 0]
        n_wd_ok = int(wd_raw_ok.shape[0]); n_we_ok = int(we_raw_ok.shape[0])
        if n_wd_ok > 0 and n_we_ok > 0:
            diffs[4] = float(np.median(arrs["share"][we_raw_ok])) - float(np.median(arrs["share"][wd_raw_ok]))
        else:
            diffs[4] = np.nan
        return diffs, n_wd_ok, n_we_ok

    for key, ids_list in buckets.items():
        ids_arr = np.asarray(ids_list, dtype=np.int64)
        wk = is_weekend[ids_arr] == 1
        wd = ids_arr[~wk]
        we = ids_arr[wk]
        if wd.shape[0] == 0 or we.shape[0] == 0:
            continue
        n_buckets_both_days += 1
        o = key // ntags
        tg_id = key % ntags
        tg = vocab[tg_id]
        unique_tag_ids_in_strata.add(tg_id)
        diffs, n_wd_ok, n_we_ok = day_stats(wd, we)
        rec = {
            "owner": int(o), "tag_id": int(tg_id), "tag": tg,
            "n_wd": int(wd.shape[0]), "n_we": int(we.shape[0]),
            "n_wd_share": n_wd_ok, "n_we_share": n_we_ok,
            "diff": diffs,
        }
        if tag_is_metadata(tg):
            meta_rec.append(rec)
            coverage_any[ids_arr] = True
        else:
            rec["close"] = None
            topic_all_rec.append(rec)
            coverage_topic_all[ids_arr] = True
            coverage_any[ids_arr] = True
            # Temporal-close subset: questions with an opposite-day question within CLOSE_WINDOW
            ts_wd = np.sort(ts[wd]); ts_we = np.sort(ts[we])
            lo_w = np.searchsorted(ts_we, ts[wd] - CLOSE_WINDOW, side="left")
            hi_w = np.searchsorted(ts_we, ts[wd] + CLOSE_WINDOW, side="right")
            m_wd = hi_w > lo_w
            lo_e = np.searchsorted(ts_wd, ts[we] - CLOSE_WINDOW, side="left")
            hi_e = np.searchsorted(ts_wd, ts[we] + CLOSE_WINDOW, side="right")
            m_we = hi_e > lo_e
            wd_c = wd[m_wd]; we_c = we[m_we]
            if wd_c.shape[0] > 0 and we_c.shape[0] > 0:
                diffs_c, n_wd_c_ok, n_we_c_ok = day_stats(wd_c, we_c)
                close_rec = {
                    "owner": int(o), "tag_id": int(tg_id), "tag": tg,
                    "n_wd": int(wd_c.shape[0]), "n_we": int(we_c.shape[0]),
                    "n_wd_share": n_wd_c_ok, "n_we_share": n_we_c_ok,
                    "diff": diffs_c,
                }
                rec["close"] = close_rec
                topic_close_rec.append(close_rec)
                coverage_topic_close[wd_c] = True
                coverage_topic_close[we_c] = True
                n_close_pairs_topic += 1
            else:
                n_no_close_pair_topic += 1

    def pack(recs: list[dict]) -> dict:
        s = len(recs)
        owner_a = np.array([r["owner"] for r in recs], dtype=np.int64)
        tag_a = np.array([r["tag_id"] for r in recs], dtype=np.int32)
        n_wd = np.array([r["n_wd"] for r in recs], dtype=np.int32)
        n_we = np.array([r["n_we"] for r in recs], dtype=np.int32)
        n_wd_share = np.array([r["n_wd_share"] for r in recs], dtype=np.int32)
        n_we_share = np.array([r["n_we_share"] for r in recs], dtype=np.int32)
        diffs = np.array([r["diff"] for r in recs], dtype=np.float64) if s else np.empty((0, 5))
        tag_names = [r["tag"] for r in recs]
        return {
            "owner": owner_a, "tag_id": tag_a, "tag_name": tag_names,
            "n_wd": n_wd, "n_we": n_we, "n_wd_share": n_wd_share, "n_we_share": n_we_share,
            "diffs": diffs,
            "share_defined": np.isfinite(diffs[:, 4]) if s else np.zeros(0, dtype=bool),
            "n": s,
        }

    topic_all = pack(topic_all_rec)
    topic_close = pack(topic_close_rec)
    metadata = pack(meta_rec)

    def owner_tag_counts(p: dict) -> dict:
        if p["n"] == 0:
            return {"strata": 0, "owners": 0, "tags": 0}
        owners, owner_cnts = np.unique(p["owner"], return_counts=True)
        tags, tag_cnts = np.unique(p["tag_id"], return_counts=True)
        top_idx = int(np.argmax(owner_cnts))
        top_owner_cnt = int(owner_cnts[top_idx])
        top_owner = int(owners[top_idx])
        tag_names = p["tag_name"]
        top_tag_idx = int(np.argmax(tag_cnts))
        return {
            "strata": int(p["n"]),
            "share_defined_strata": int(p["share_defined"].sum()),
            "owners": int(owners.shape[0]),
            "tags": int(tags.shape[0]),
            "top_owner": top_owner,
            "top_owner_stratum_count": top_owner_cnt,
            "top_owner_stratum_share": top_owner_cnt / p["n"],
            "top_tag": tag_names[int(tags[top_tag_idx])],
            "top_tag_stratum_count": int(tag_cnts[top_tag_idx]),
            "top_tag_stratum_share": int(tag_cnts[top_tag_idx]) / p["n"],
        }

    def share_defined_owner_tag(p: dict) -> dict:
        sd = p["share_defined"]
        if sd.sum() == 0:
            return {"strata": 0, "owners": 0, "tags": 0}
        owners = np.unique(p["owner"][sd])
        tags = np.unique(p["tag_id"][sd])
        return {"strata": int(sd.sum()), "owners": int(owners.shape[0]), "tags": int(tags.shape[0])}

    counts = {
        "question_count": n,
        "becomes_buckets": {
            "total_account_tag_buckets": n_buckets,
            "buckets_with_both_days": n_buckets_both_days,
        },
        "topic": {
            **owner_tag_counts(topic_all),
            "share_defined": share_defined_owner_tag(topic_all),
            "close": owner_tag_counts(topic_close),
            "close_share_defined": share_defined_owner_tag(topic_close),
            "close_qualifying_topic_strata": int(topic_close["n"]),
            "topic_strata_without_close_pair": n_no_close_pair_topic,
            "topic_tags_with_close_stratum": int(np.unique(topic_close["tag_id"]).shape[0]) if topic_close["n"] else 0,
            "topic_owners_with_close_stratum": int(np.unique(topic_close["owner"]).shape[0]) if topic_close["n"] else 0,
            "topic_tags_all_qualifying": int(owner_tag_counts(topic_all)["tags"]) if topic_all["n"] else 0,
        },
        "metadata": {
            **owner_tag_counts(metadata),
            "share_defined": share_defined_owner_tag(metadata),
        },
        "coverage": {
            "questions_in_any_qualifying_account_tag_stratum": int(coverage_any.sum()),
            "questions_in_qualifying_topic_tag_strata": int(coverage_topic_all.sum()),
            "questions_in_close_topic_subsets": int(coverage_topic_close.sum()),
        },
        "distinct_tags_in_strata_total": len(unique_tag_ids_in_strata),
        "elapsed_s": round(time.time() - t0, 2),
    }
    return {"topic_all": topic_all, "topic_close": topic_close, "metadata": metadata,
            "counts": counts}


# -----------------------------------------------------------------------------
# Account-cluster bootstrap
# -----------------------------------------------------------------------------

def paired_cluster_bootstrap(p: dict, measure_idx: int, measure: str,
                             draws: int = DRAWS, seed: int = SEED) -> dict:
    """Account-cluster bootstrap of per-stratum paired differences.

    Strata with undefined share (NaN) are dropped only from the share contrast.
    Point statistic = median over strata (one vote per stratum).
    Each draw resamples Owners with replacement, keeps all strata of each resampled
    owner (duplicate owner draws count duplicate votes), and takes the weighted median.
    A fresh default_rng(SEED) is used per (set, measure) stream.
    """
    diffs = p["diffs"][:, measure_idx]
    valid = np.isfinite(diffs)
    n_used = int(valid.sum())
    if n_used == 0:
        return {"measure": measure, "n_strata_used": 0, "n_owners": 0, "defined": False,
                "median_diff": None, "ci_lo": None, "ci_hi": None, "half_width": None}
    v = diffs[valid].astype(np.float64)
    o_raw = p["owner"][valid]
    owners = np.unique(o_raw)
    M = int(owners.shape[0])
    # map owner -> 0..M-1
    owner_pos = np.searchsorted(owners, o_raw)  # owners sorted
    order = np.argsort(v, kind="stable")
    V = v[order].astype(np.float64)
    O = owner_pos[order].astype(np.int64)
    point = float(np.median(V))
    rng = np.random.default_rng(seed)
    stats = np.empty(draws, dtype=np.float64)
    for b in range(draws):
        sampled = rng.integers(0, M, M)
        c = np.bincount(sampled, minlength=M)
        w = c[O]
        W = int(w.sum())
        if W == 0:
            stats[b] = np.nan
            continue
        cum = np.cumsum(w)
        lo_pos = (W + 1) // 2
        hi_pos = W // 2 + 1
        i_lo = int(np.searchsorted(cum, lo_pos, side="left"))
        i_hi = int(np.searchsorted(cum, hi_pos, side="left"))
        stats[b] = (V[i_lo] + V[i_hi]) / 2.0
    lo, hi, half = percentile_ci(stats)
    return {
        "measure": measure,
        "n_strata_used": n_used,
        "n_strata_total_in_set": int(p["n"]),
        "n_owners": M,
        "defined": True,
        "median_diff": point,
        "ci_lo": lo,
        "ci_hi": hi,
        "half_width": half,
        "draws": draws,
        "seed": seed,
    }


def paired_set_summary(p: dict, draws: int = DRAWS, seed: int = SEED) -> dict:
    """All five measures for one strata set; each measure a fresh SEED stream."""
    res = {}
    for mi, m in enumerate(MEASURES):
        res[m] = paired_cluster_bootstrap(p, mi, m, draws=draws, seed=seed)
    return res


def strata_diff_quartiles(p: dict, percentiles=(25, 50, 75, 90)) -> dict:
    out = {}
    for mi, m in enumerate(MEASURES):
        v = p["diffs"][:, mi]
        v = v[np.isfinite(v)]
        if v.shape[0] == 0:
            out[m] = None
            continue
        q = np.percentile(v, percentiles, method="linear")
        out[m] = {"n": int(v.shape[0]), **{f"p{p}": float(q[i]) for i, p in enumerate(percentiles)}}
    return out


def balance_diagnostics(p: dict, measure_idx: int = 4) -> dict:
    """Tag-balanced and account-balanced paired code-share medians (descriptive only)."""
    diffs = p["diffs"][:, measure_idx]
    valid = np.isfinite(diffs)
    if not valid.any():
        return {"tag_balanced": None, "account_balanced": None, "tags_used": 0, "owners_used": 0}
    d_v = diffs[valid]; tag_v = p["tag_id"][valid]; own_v = p["owner"][valid]
    tag_meds = []
    for t in np.unique(tag_v):
        tag_meds.append(float(np.median(d_v[tag_v == t])))
    own_meds = []
    for o in np.unique(own_v):
        own_meds.append(float(np.median(d_v[own_v == o])))
    return {
        "tag_balanced": float(np.median(np.asarray(tag_meds))),
        "account_balanced": float(np.median(np.asarray(own_meds))),
        "tags_used": len(tag_meds),
        "owners_used": len(own_meds),
    }


# -----------------------------------------------------------------------------
# Verdict evaluation (protocol STEP 13)
# -----------------------------------------------------------------------------

def decided(diff: float | None, ci_lo: float | None, ci_hi: float | None,
            threshold: float) -> bool:
    """Direction decided iff 95% interval excludes 0 and |diff| reaches threshold."""
    if diff is None or ci_lo is None or ci_hi is None:
        return False
    excl_zero = (ci_lo > 0.0) or (ci_hi < 0.0)
    return excl_zero and abs(diff) >= threshold


def evaluate_verdict(gates: dict, pooled: dict, paired: dict, strata_counts: dict) -> dict:
    """Protocol verdict: gates first -> cannot_tell; otherwise supported / against / no_difference / partial."""
    gate_pass = {k: bool(v) for k, v in gates.items()}
    gate_failures = [k for k, ok in gate_pass.items() if not ok]

    pr = pooled["raw"]; pc = pooled["code"]; pp = pooled["prose"]; po = pooled["outside"]
    ps = pooled["share"]

    topic_share = paired["topic_all"]["share"]
    close_share = paired["topic_close"]["share"]
    topic_qual = strata_counts["topic"]["strata"]
    topic_share_n = strata_counts["topic"]["share_defined"]["strata"]
    close_qual = strata_counts["topic"]["close"]["strata"]
    close_share_n = strata_counts["topic"]["close_share_defined"]["strata"]

    cond = {
        "pooled_raw_diff_ge_20": pr["diff"] >= THRESH_CHARS,
        "pooled_raw_ci_lo_gt_0": pr["ci_lo"] > 0.0,
        "pooled_code_diff_ge_20": pc["diff"] >= THRESH_CHARS,
        "pooled_code_ci_lo_gt_0": pc["ci_lo"] > 0.0,
        "pooled_prose_diff_lt_5": pp["diff"] < THRESH_PROSE,
        "pooled_outside_diff_lt_20": po["diff"] < THRESH_CHARS,
        "topic_share_median_le_neg_0.02": topic_share["median_diff"] is not None and topic_share["median_diff"] <= -THRESH_SHARE,
        "topic_share_ci_hi_lt_0": topic_share["ci_hi"] is not None and topic_share["ci_hi"] < 0.0,
        "topic_share_half_width_le_0.02": topic_share["half_width"] is not None and topic_share["half_width"] <= MAX_SHARE_HALF_WIDTH,
        "topic_strata_ge_300": topic_qual >= MIN_STRATA and topic_share_n >= MIN_STRATA,
        "close_share_median_le_neg_0.02": close_share["median_diff"] is not None and close_share["median_diff"] <= -THRESH_SHARE,
        "close_share_ci_hi_lt_0": close_share["ci_hi"] is not None and close_share["ci_hi"] < 0.0,
        "close_share_half_width_le_0.02": close_share["half_width"] is not None and close_share["half_width"] <= MAX_SHARE_HALF_WIDTH,
        "close_strata_ge_300": close_qual >= MIN_STRATA and close_share_n >= MIN_STRATA,
    }
    support = all(cond.values())

    opposite = {
        "topic_share_median_ge_pos_0.02": topic_share["median_diff"] is not None and topic_share["median_diff"] >= THRESH_SHARE,
        "topic_share_ci_lo_gt_0": topic_share["ci_lo"] is not None and topic_share["ci_lo"] > 0.0,
        "close_share_median_ge_pos_0.02": close_share["median_diff"] is not None and close_share["median_diff"] >= THRESH_SHARE,
        "close_share_ci_lo_gt_0": close_share["ci_lo"] is not None and close_share["ci_lo"] > 0.0,
        "pooled_raw_diff_le_neg_20": pr["diff"] <= -THRESH_CHARS,
        "pooled_raw_ci_hi_lt_0": pr["ci_hi"] < 0.0,
        "pooled_code_diff_le_neg_20": pc["diff"] <= -THRESH_CHARS,
        "pooled_code_ci_hi_lt_0": pc["ci_hi"] < 0.0,
        "pooled_prose_diff_ge_pos_5": pp["diff"] >= THRESH_PROSE,
        "pooled_prose_ci_lo_gt_0": pp["ci_lo"] > 0.0,
        "pooled_outside_diff_ge_pos_20": po["diff"] >= THRESH_CHARS,
        "pooled_outside_ci_lo_gt_0": po["ci_lo"] > 0.0,
    }
    decisive_against = (
        (opposite["topic_share_median_ge_pos_0.02"] and opposite["topic_share_ci_lo_gt_0"])
        or (opposite["close_share_median_ge_pos_0.02"] and opposite["close_share_ci_lo_gt_0"])
        or (opposite["pooled_raw_diff_le_neg_20"] and opposite["pooled_raw_ci_hi_lt_0"])
        or (opposite["pooled_code_diff_le_neg_20"] and opposite["pooled_code_ci_hi_lt_0"])
        or (opposite["pooled_prose_diff_ge_pos_5"] and opposite["pooled_prose_ci_lo_gt_0"])
        or (opposite["pooled_outside_diff_ge_pos_20"] and opposite["pooled_outside_ci_lo_gt_0"])
    )

    contrasts = [
        ("pooled_raw", pr["diff"], pr["ci_lo"], pr["ci_hi"], THRESH_CHARS),
        ("pooled_code", pc["diff"], pc["ci_lo"], pc["ci_hi"], THRESH_CHARS),
        ("pooled_outside", po["diff"], po["ci_lo"], po["ci_hi"], THRESH_CHARS),
        ("pooled_prose", pp["diff"], pp["ci_lo"], pp["ci_hi"], THRESH_PROSE),
        ("pooled_share", ps["diff"], ps["ci_lo"], ps["ci_hi"], THRESH_SHARE),
        ("topic_tag_share", topic_share["median_diff"], topic_share["ci_lo"], topic_share["ci_hi"], THRESH_SHARE),
        ("close_topic_tag_share", close_share["median_diff"], close_share["ci_lo"], close_share["ci_hi"], THRESH_SHARE),
    ]
    any_decided = any(decided(d, l, h, th) for (_, d, l, h, th) in contrasts)

    if gate_failures:
        category = "cannot_tell"
        reason = f"gate failure(s): {', '.join(gate_failures)}"
    elif support:
        category = "supported"
        reason = "all support conditions satisfied; no gate failure"
    elif decisive_against:
        category = "against_hypothesis"
        reason = "hypothesis support conditions failed and at least one decisive opposite-sign contrast"
    elif not any_decided:
        category = "no_difference"
        reason = "no contrast is decided (interval contains 0 or magnitude below threshold)"
    else:
        category = "not_supported_partial"
        failed = [k for k, v in cond.items() if not v]
        reason = "some contrasts are decided but support conditions failed: " + ", ".join(failed)

    return {
        "category": category,
        "reason": reason,
        "gate_pass": gate_pass,
        "gate_failures": gate_failures,
        "support_conditions": cond,
        "opposite_sign_conditions": opposite,
        "decisive_against": bool(decisive_against),
        "any_decided_contrast": bool(any_decided),
        "failed_support_conditions": [k for k, v in cond.items() if not v],
    }
