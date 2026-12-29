"""Phases 5-9: strata placement, permutation null runs, and final validations."""

from __future__ import annotations

import hashlib
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from strata_analysis import (
    build_strata, strata_distinct_counts, observed_median_paired_diff, Stratum,
)
from permutation_null import run_permutation_null, summarize_null
from tag_taxonomy import classify_tag
from stackexchange_parse import parse_creation_date

_EPOCH0 = datetime(1970, 1, 1)


def epoch_us_to_iso(epoch_us: int) -> str:
    dt = _EPOCH0 + timedelta(microseconds=int(epoch_us))
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def strata_digest(strata: list[Stratum]) -> str:
    h = hashlib.sha256()
    for s in strata:
        h.update(f"{s.owner}|{s.tag}|{s.n}|{s.k_weekday}|{s.paired_diff:.17g}\n".encode("utf-8"))
    return h.hexdigest()


def build_checked_pair_info(qids, owners, epoch_us, weekend, tags, raw_chars, code_share,
                            strata_res, topic_strata, metadata_strata) -> dict:
    """Record dump-based placement and checks for the protocol's checked pair 1509657/1509701."""
    checked_ids = [1509657, 1509701]
    dump_presence = {}
    found_idx = {}
    for q in checked_ids:
        hits = np.flatnonzero(qids == q)
        present = bool(len(hits) > 0)
        dump_presence[str(q)] = {
            "present_in_pinned_snapshot": present,
            "n_matching_rows": int(len(hits)),
        }
        if present:
            idx = int(hits[0])
            found_idx[q] = idx
            dump_presence[str(q)].update({
                "owner_id": int(owners[idx]),
                "day_label": "weekend" if bool(weekend[idx]) else "weekday",
                "creation_utc": epoch_us_to_iso(int(epoch_us[idx])),
                "tags": list(tags[idx]),
                "raw_chars": int(raw_chars[idx]),
                "code_chars": int(round(code_share[idx] * raw_chars[idx])) if raw_chars[idx] > 0 else None,
                "code_share": float(code_share[idx]) if raw_chars[idx] > 0 else None,
            })

    both_present = len(found_idx) == 2
    shared_tags = None
    shared_topic_tags = None
    topic_tags_pair = None
    metadata_tags_pair = None
    if both_present:
        ta = set(tags[found_idx[1509657]]); tb = set(tags[found_idx[1509701]])
        shared = sorted(ta & tb)
        shared_tags = shared
        shared_topic_tags = [t for t in shared if classify_tag(t) == "topic"]
        topic_tags_pair = {"1509657": sorted([t for t in ta if classify_tag(t) == "topic"]),
                           "1509701": sorted([t for t in tb if classify_tag(t) == "topic"])}
        metadata_tags_pair = {"1509657": sorted([t for t in ta if classify_tag(t) == "metadata"]),
                              "1509701": sorted([t for t in tb if classify_tag(t) == "metadata"])}

    required_keys = [(217641, "22.04"), (217641, "kubuntu")]
    meta_index = {(s.owner, s.tag): i for i, s in enumerate(metadata_strata)}
    topic_index = {(s.owner, s.tag): i for i, s in enumerate(topic_strata)}
    required = {}
    exists_flags = []
    class_flags = []
    for key in required_keys:
        owner, tag = key
        rec = strata_res["strata_keys"].get(key)
        exists = rec is not None
        exists_flags.append(exists)
        class_flags.append(classify_tag(tag) == "metadata")
        entry = {
            "owner": int(owner),
            "tag": tag,
            "tag_class_by_taxonomy": classify_tag(tag),
            "qualified_stratum_exists_in_dump": bool(exists),
        }
        if exists:
            entry.update({
                "n_total": int(rec["n_total"]),
                "n_weekday": int(rec["n_weekday"]),
                "n_weekend": int(rec["n_weekend"]),
                "weekday_median_share": float(rec["weekday_median_share"]),
                "weekend_median_share": float(rec["weekend_median_share"]),
                "paired_diff_share": float(rec["paired_diff_share"]),
                "sorted_metadata_strata_index": meta_index.get(key),
                "sorted_topic_strata_index": topic_index.get(key),
            })
        required[f"{owner}|{tag}"] = entry

    both_metadata_exists = bool(all(exists_flags) and all(class_flags))

    def _count_strata_containing_both(strata_list):
        if not both_present:
            return {"evaluable_in_dump": False, "count": 0,
                    "reason": "checked questions 1509657/1509701 absent from pinned snapshot"}
        q1, q2 = checked_ids
        cnt = 0
        for s in strata_list:
            a = bool(np.any(s.qids == q1))
            b = bool(np.any(s.qids == q2))
            if a and b:
                cnt += 1
        return {"evaluable_in_dump": True, "count": int(cnt)}

    topic_contain = _count_strata_containing_both(topic_strata)
    meta_contain = _count_strata_containing_both(metadata_strata)

    # External diagnostic: live Stack Exchange API bodies for the two referenced
    # questions, queried during preparation.  Clearly NOT part of the pinned dump
    # and NOT used for any gate or verdict.
    ext_epoch_1509657 = 1712358659
    ext_epoch_1509701 = 1712423280
    ext = {
        "role": "external_live_api_diagnostic_only_not_used_in_gate_or_verdict",
        "source": "Stack Exchange API /2.3/questions/1509657;1509701?site=askubuntu&filter=withbody (queried during preparation)",
        "owner_user_id": 217641,
        "questions": {
            "1509657": {
                "creation_date_unix": ext_epoch_1509657,
                "creation_utc": epoch_us_to_iso(ext_epoch_1509657 * 1_000_000),
                "day_label": "weekend" if parse_creation_date(epoch_us_to_iso(ext_epoch_1509657 * 1_000_000))[1] else "weekday",
                "tags": ["22.04", "kubuntu", "kde", "plasma"],
                "live_body_measure": {"raw_chars": 504, "code_chars": 146, "outside_chars": 358,
                                      "prose_words": 72, "code_share": 146 / 504},
            },
            "1509701": {
                "creation_date_unix": ext_epoch_1509701,
                "creation_utc": epoch_us_to_iso(ext_epoch_1509701 * 1_000_000),
                "day_label": "weekend" if parse_creation_date(epoch_us_to_iso(ext_epoch_1509701 * 1_000_000))[1] else "weekday",
                "tags": ["networking", "22.04", "kubuntu", "network-manager", "internet"],
                "live_body_measure": {"raw_chars": 584, "code_chars": 0, "outside_chars": 584,
                                      "prose_words": 114, "code_share": 0.0},
            },
        },
        "shared_tags": ["22.04", "kubuntu"],
        "shared_metadata_tags": ["22.04", "kubuntu"],
        "shared_topic_tags": [],
    }

    return {
        "checked_question_ids": checked_ids,
        "dump_question_presence": dump_presence,
        "both_checked_questions_present_in_dump": bool(both_present),
        "shared_tags_of_checked_pair_in_dump": shared_tags,
        "shared_topic_tags_of_checked_pair_in_dump": shared_topic_tags,
        "topic_tag_partition_of_checked_pair_in_dump": topic_tags_pair,
        "metadata_tag_partition_of_checked_pair_in_dump": metadata_tags_pair,
        "required_strata_owner_217641_tags_22_04_and_kubuntu": required,
        "both_metadata_strata_exist_in_dump": bool(both_metadata_exists),
        "required_strata_metadata_class_by_taxonomy": bool(all(class_flags)),
        "metadata_strata_placement_sorted_index": {k: required[k].get("sorted_metadata_strata_index")
                                                   for k in required},
        "topic_strata_containing_both_checked_qids": topic_contain,
        "metadata_strata_containing_both_checked_qids": meta_contain,
        "external_live_api_diagnostic": ext,
    }


def run_strata_and_nulls(qids, owners, epoch_us, weekend, tags, raw_chars, code_share,
                         close_window_seconds: int, checkpoint_dir: Path, out_dir: Path,
                         signature: str, seed: int, draws: int,
                         max_enum_comb: int, max_stored_diffs: int,
                         progress_checkpoint_every: int, resume_progress: bool,
                         logger=None, save_csv: bool = True,
                         perm_npz_relative: str = "results/permutation_null_statistics.npz",
                         progress_checkpoint_dir_relative: str = "checkpoints/perm_progress") -> dict:
    t0 = time.time()
    strata_res = build_strata(
        qids=qids, owners=owners, epochs_us=epoch_us, weekend=weekend,
        tags_list=tags, shares=code_share, raw_chars=raw_chars,
        close_window_seconds=close_window_seconds,
    )
    topic_strata = strata_res["topic_strata"]
    close_strata = strata_res["close_topic_strata"]
    meta_strata = strata_res["metadata_strata"]

    if save_csv:
        from artifacts import write_strata_summary_csv
        csv_path = out_dir / "strata_summary.csv"
        write_strata_summary_csv(csv_path, strata_res["summary_rows"])
    else:
        csv_path = None

    n_topic = len(topic_strata); n_close = len(close_strata); n_meta = len(meta_strata)
    dist_topic = strata_distinct_counts(topic_strata)
    dist_close = strata_distinct_counts(close_strata)
    dist_meta = strata_distinct_counts(meta_strata)
    all_owners = set(); all_tags = set()
    for lst in (topic_strata, meta_strata):
        for s in lst:
            all_owners.add(s.owner); all_tags.add(s.tag)

    obs_all = observed_median_paired_diff(topic_strata) if topic_strata else float("nan")
    obs_close = observed_median_paired_diff(close_strata) if close_strata else float("nan")
    obs_meta = observed_median_paired_diff(meta_strata) if meta_strata else float("nan")

    checked_pair = build_checked_pair_info(
        qids, owners, epoch_us, weekend, tags, raw_chars, code_share,
        strata_res, topic_strata, meta_strata,
    )

    progress_dir = checkpoint_dir / "perm_progress"
    progress_dir.mkdir(parents=True, exist_ok=True)

    null_stats: dict[str, np.ndarray] = {}
    perm_summaries: dict[str, dict] = {}
    specs = [
        ("all_topic", topic_strata, obs_all, n_topic),
        ("close_topic", close_strata, obs_close, n_close),
        ("metadata", meta_strata, obs_meta, n_meta),
    ]
    for set_name, strata_list, observed, n_count in specs:
        if len(strata_list) == 0:
            null_stats[set_name] = np.asarray([], dtype=np.float64)
            perm_summaries[set_name] = {
                "available": False, "n_strata": int(n_count), "observed": None,
                "draws": int(draws), "seed": int(seed),
                "reason": "no qualifying strata for this set",
            }
            continue
        digest = strata_digest(strata_list)
        progress_sig = hashlib.sha256(
            f"{signature}|perm_null|{set_name}|{digest}".encode("utf-8")
        ).hexdigest()
        prefix = str(progress_dir / f"null_{set_name}")
        res = run_permutation_null(
            strata_list, seed=int(seed), draws=int(draws),
            max_comb=int(max_enum_comb), max_stored_diffs=int(max_stored_diffs),
            logger=logger, progress_prefix=prefix, progress_signature=progress_sig,
            checkpoint_every=int(progress_checkpoint_every), resume=bool(resume_progress),
        )
        arr = res["null_statistics"]
        null_stats[set_name] = arr
        summary = summarize_null(arr, float(observed), int(draws))
        summary.update({
            "available": True,
            "set_name": set_name,
            "n_strata": int(n_count),
            "enum_comb_threshold": int(res["enum_comb_threshold"]),
            "stored_diffs_count": int(res["stored_diffs_count"]),
            "n_small_strata": int(res["n_small_strata"]),
            "n_large_strata": int(res["n_large_strata"]),
            "elapsed_seconds": float(res["elapsed_seconds"]),
            "resumed_from_draw": int(res["resumed_from_draw"]),
            "resumed": bool(res["resumed"]),
            "null_draws_array_path_relative": perm_npz_relative,
            "progress_checkpoint_relative": f"{progress_checkpoint_dir_relative}/null_{set_name}",
            "statistic_definition": (
                "unweighted median over strata of (median weekend code share - median weekday code share)"
                if set_name != "metadata" else
                "descriptive only; unweighted median over release-version metadata strata of paired code-share diff"
            ),
            "rng_order": ("per set: per draw: small-L enumeration groups ascending L, "
                          "then large (n,k) groups ascending (n,k); strata lists sorted by (owner, tag)"),
        })
        perm_summaries[set_name] = summary

    elapsed = time.time() - t0
    if logger is not None:
        logger.info(
            f"strata+nulls done: topic={n_topic} close={n_close} metadata={n_meta} "
            f"obs all={obs_all:.6f} close={obs_close:.6f} meta={obs_meta:.6f} elapsed={elapsed:.1f}s"
        )

    return {
        "strata_res": strata_res,
        "topic_strata": topic_strata,
        "close_topic_strata": close_strata,
        "metadata_strata": meta_strata,
        "strata_summary_csv_path": str(csv_path) if csv_path else None,
        "strata_summary_rows_count": len(strata_res["summary_rows"]) if save_csv else len(strata_res["summary_rows"]),
        "counts_strata": {
            "n_topic_strata": int(n_topic),
            "n_close_topic_strata": int(n_close),
            "n_metadata_strata": int(n_meta),
            "n_topic": int(n_topic),
            "n_close": int(n_close),
            "n_metadata": int(n_meta),
            "distinct_owners_topic": int(dist_topic["distinct_owners"]),
            "distinct_topic_tags": int(dist_topic["distinct_tags"]),
            "distinct_owners_close_topic": int(dist_close["distinct_owners"]),
            "distinct_topic_tags_close_topic": int(dist_close["distinct_tags"]),
            "distinct_owners_metadata": int(dist_meta["distinct_owners"]),
            "distinct_metadata_tags": int(dist_meta["distinct_tags"]),
            "distinct_owners_all_qualified_strata": int(len(all_owners)),
            "distinct_tags_all_qualified_strata": int(len(all_tags)),
            "strata_diagnostics": strata_res["diagnostics"],
        },
        "observed_statistics": {
            "all_topic": float(obs_all),
            "close_topic": float(obs_close),
            "metadata": float(obs_meta),
            "sign": "weekend minus weekday",
            "definition": "unweighted median over strata (each stratum one vote) of paired weekend-minus-weekday code-share differences",
        },
        "checked_pair_strata": checked_pair,
        "null_stats": null_stats,
        "perm_summaries": perm_summaries,
        "elapsed_seconds": float(elapsed),
    }


def validate_measures(qids, raw_chars, code_chars, outside_chars, prose_words, code_share,
                      measure_error, fallback_flag) -> dict:
    raw = np.asarray(raw_chars); code = np.asarray(code_chars); out = np.asarray(outside_chars)
    prose = np.asarray(prose_words); share = np.asarray(code_share); err = np.asarray(measure_error)
    n = len(raw)
    defined = raw > 0
    checks = {
        "n_rows": int(n),
        "raw_equals_code_plus_outside_violations": int(np.sum(raw != code + out)),
        "code_gt_raw_violations": int(np.sum(code > raw)),
        "negative_count_violations": int(np.sum((raw < 0) | (code < 0) | (out < 0) | (prose < 0))),
        "defined_share_not_finite_violations": int(np.sum(defined & ~np.isfinite(share))),
        "share_outside_0_1_violations": int(np.sum(defined & ((share < 0) | (share > 1)))),
        "undefined_share_not_nan_violations": int(np.sum((~defined) & ~np.isnan(share))),
        "raw_zero_count": int(np.sum(~defined)),
        "measure_error_count": int(np.sum(err)),
        "fallback_flag_count": int(np.sum(np.asarray(fallback_flag, dtype=bool))),
        "qid_duplicate_count": int(n - len(np.unique(qids))),
    }
    checks["all_count_invariants_ok"] = bool(
        checks["raw_equals_code_plus_outside_violations"] == 0
        and checks["code_gt_raw_violations"] == 0
        and checks["negative_count_violations"] == 0
        and checks["defined_share_not_finite_violations"] == 0
        and checks["share_outside_0_1_violations"] == 0
        and checks["undefined_share_not_nan_violations"] == 0
    )
    return checks


def validate_null_summaries(null_stats: dict, perm_summaries: dict, draws: int) -> dict:
    per_set = {}
    all_ok = True
    for set_name in ("all_topic", "close_topic", "metadata"):
        arr = np.asarray(null_stats.get(set_name, np.asarray([], dtype=np.float64)), dtype=np.float64)
        s = perm_summaries.get(set_name) or {}
        rec = {"available": bool(s.get("available", True))}
        if not rec["available"] or len(arr) == 0:
            rec.update({"length": int(len(arr)), "ok": True, "skipped": True})
            per_set[set_name] = rec
            continue
        obs = float(s["observed"])
        rec["length"] = int(len(arr)); rec["length_equals_draws"] = bool(len(arr) == int(draws))
        rec["all_finite"] = bool(np.all(np.isfinite(arr)))
        rec["observed_finite"] = bool(np.isfinite(obs))
        tlc = int(np.sum(arr <= obs)); thc = int(np.sum(arr >= obs))
        rec["tail_low_count_matches"] = bool(tlc == int(s["tail_low_count"]))
        rec["tail_high_count_matches"] = bool(thc == int(s["tail_high_count"]))
        rec["tail_low_fraction_matches"] = bool(abs(s["tail_low_fraction"] - tlc / float(draws)) <= 1e-12)
        rec["tail_high_fraction_matches"] = bool(abs(s["tail_high_fraction"] - thc / float(draws)) <= 1e-12)
        rec["percentiles_ordered"] = bool(s["null_p025"] <= s["null_median"] <= s["null_p975"])
        rec["null_min_le_p025_le_p975_le_max"] = bool(
            s["null_min"] <= s["null_p025"] and s["null_p975"] <= s["null_max"]
        )
        rec["ok"] = bool(all(v is True for k, v in rec.items()
                            if k.endswith("_matches") or k in (
                                "length_equals_draws", "all_finite", "observed_finite",
                                "percentiles_ordered", "null_min_le_p025_le_p975_le_max")))
        all_ok = all_ok and rec["ok"]
        per_set[set_name] = rec
    return {"all_ok": bool(all_ok), "draws": int(draws), "per_set": per_set}


def determinism_subset_check(topic_strata: list[Stratum], seed: int, draws: int,
                             max_enum_comb: int, max_stored_diffs: int, subset_size: int = 200,
                             subset_draws: int = 25) -> dict:
    if not topic_strata:
        return {"available": False, "ok": False, "reason": "no topic strata"}
    subset = topic_strata[:min(int(subset_size), len(topic_strata))]
    d = max(1, min(int(subset_draws), int(draws)))
    r1 = run_permutation_null(subset, seed=int(seed), draws=d, max_comb=int(max_enum_comb),
                              max_stored_diffs=int(max_stored_diffs), logger=None)
    r2 = run_permutation_null(subset, seed=int(seed), draws=d, max_comb=int(max_enum_comb),
                              max_stored_diffs=int(max_stored_diffs), logger=None)
    equal = bool(np.array_equal(r1["null_statistics"], r2["null_statistics"]))
    return {
        "available": True,
        "ok": equal,
        "subset_size": int(len(subset)),
        "subset_draws": int(d),
        "seed": int(seed),
        "first_run_null_head": [float(x) for x in r1["null_statistics"][:5]],
        "second_run_null_head": [float(x) for x in r2["null_statistics"][:5]],
        "note": "two identical seeded reruns on the first topic strata subset must match exactly",
    }
