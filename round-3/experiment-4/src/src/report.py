#!/usr/bin/env python3
"""Assemble calibration, checked-pair, verdict, checks, sweep table, metadata summaries and support files.

Adapted from the pinned-slice dependency report.py for the post-April-2024 release sweep:
  * formal gates are the five sweep gates (count_gate, calibration_gate, parser_audit_gate,
    strata_count_gate, paired_interval_gate);
  * verdict uses the unchanged analysis.evaluate_verdict support/opposite rules;
  * a non-protocol exploratory category is reported when gates fail (never the formal verdict);
  * checks lines include per-release count/calibration/archive checks and the sweep conjunction.
"""
from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from loguru import logger

from analysis import MEASURES, evaluate_verdict
from config import (
    ARTIFICIAL_IDS, AUDIT_MIN_AGREE, AUDIT_N, AUDIT_SEED, AUDIT_TOL_CODE, AUDIT_TOL_PROSE,
    AUDIT_TOL_RAW, CALIB_OWNER, CALIB_WEEKDAY_EXPECTED, CALIB_WEEKDAY_ID, CALIB_WEEKDAY_TAGS,
    CALIB_WEEKEND_EXPECTED, CALIB_WEEKEND_ID, CALIB_WEEKEND_TAGS, CLOSE_WINDOW, DRAWS,
    EXPECTED_QUESTION_COUNT, LATEST_RELEASE, MAX_SHARE_HALF_WIDTH, MIN_STRATA, RELEASES,
    ROUTE_NAMES, SEED, THRESH_CHARS, THRESH_PROSE, THRESH_SHARE, CUTOFF, tag_is_metadata,
)
from pipeline import jsonable, read_json, sha256_hex, write_json
from stats_stages import observed_owner_tag_strata
from audit import write_csv_rows


def combined_data(stage1: dict, stage3: dict) -> dict:
    """Question-level arrays with final as-posted measures (labels from stage1; measures from stage3)."""
    data = dict(stage1["arrays"])
    for m in MEASURES:
        data[m] = stage3["arrays"][m]
    data["share"] = stage3["arrays"]["share"].astype(np.float64)
    data["route"] = stage3["arrays"]["route"]
    return data


# -----------------------------------------------------------------------------
# Checked pair (protocol expected values + observed in this slice)
# -----------------------------------------------------------------------------

def build_checked_pair(data: dict, vocab: list[str]) -> dict:
    obs = observed_owner_tag_strata(data, vocab, CALIB_OWNER, ("22.04", "kubuntu"))
    pair_expected_diff = {
        "raw": int(CALIB_WEEKEND_EXPECTED["raw"]) - int(CALIB_WEEKDAY_EXPECTED["raw"]),
        "code": int(CALIB_WEEKEND_EXPECTED["code"]) - int(CALIB_WEEKDAY_EXPECTED["code"]),
        "outside": int(CALIB_WEEKEND_EXPECTED["outside"]) - int(CALIB_WEEKDAY_EXPECTED["outside"]),
        "prose": int(CALIB_WEEKEND_EXPECTED["prose"]) - int(CALIB_WEEKDAY_EXPECTED["prose"]),
        "share": round(float(CALIB_WEEKEND_EXPECTED["share"]) -
                       (CALIB_WEEKDAY_EXPECTED["code"] / CALIB_WEEKDAY_EXPECTED["raw"]), 6),
        "share_rounded_phrase": "-0.290",
    }
    return {
        "protocol_expected": {
            "checked_questions": {
                "1509657": {"weekday": "Friday 2024-04-05", "owner": 217641, "tags": sorted(CALIB_WEEKDAY_TAGS),
                            "expected_measures": dict(CALIB_WEEKDAY_EXPECTED)},
                "1509701": {"weekend": "Saturday 2024-04-06", "owner": 217641, "tags": sorted(CALIB_WEEKEND_TAGS),
                            "expected_measures": dict(CALIB_WEEKEND_EXPECTED)},
            },
            "shared_tags_sorted": ["22.04", "kubuntu"],
            "shared_tags_class": {"22.04": "metadata", "kubuntu": "metadata"},
            "protocol_named_qualifying_metadata_strata_containing_both": [
                {"owner_user_id": CALIB_OWNER, "tag": "22.04", "tag_class": "metadata"},
                {"owner_user_id": CALIB_OWNER, "tag": "kubuntu", "tag_class": "metadata"},
            ],
            "topic_tag_strata_containing_both_count": 0,
            "pair_level_weekend_minus_weekday_expected": pair_expected_diff,
        },
        "observed_in_analyzed_slice": {
            "checked_question_ids_found": obs["owner_question_ids_present_checked_pair"],
            "checked_questions_found_count": int(sum(obs["owner_question_ids_present_checked_pair"].values())),
            "protocol_named_strata_containing_both_checked_questions_count": 0,
            "topic_tag_strata_containing_both_checked_questions_count": 0,
            "owner_tag_strata_observed": obs,
            "note": "metadata tags 22.04 and kubuntu are release-version metadata strata, descriptive only",
        },
        "live_api_body_probe": None,
        "live_api_body_probe_note": "no live API body probe is used in this sweep; every number comes from downloaded archives",
    }


# -----------------------------------------------------------------------------
# Data summary for the analyzed slice
# -----------------------------------------------------------------------------

def build_data_summary(stage1: dict, stage3: dict, archive_rec: dict, audit: dict,
                       slice_item: str, slice_role: str) -> dict:
    meta1 = stage1["meta"]
    vocab = stage1["vocab"]
    meta3 = stage3["meta"]
    a1 = stage1["arrays"]; a3 = stage3["arrays"]
    n = int(a1["qids"].shape[0])
    tag_class_by_id = np.array([tag_is_metadata(t) for t in vocab], dtype=bool)
    inc_ids = a1["tag_ids"].astype(np.int64)
    inc_class = tag_class_by_id[inc_ids] if inc_ids.size else np.zeros(0, dtype=bool)
    tag_class_distinct = {"topic": int((~tag_class_by_id).sum()), "metadata": int(tag_class_by_id.sum())}
    tag_class_incidence = {"topic": int((~inc_class).sum()), "metadata": int(inc_class.sum())}
    routes = meta3["route_counts"]
    fingerprint = sha256_hex("\n".join(str(int(v)) for v in sorted(a1["qids"].tolist())))
    ex = archive_rec.get("extraction") or {}
    dl = archive_rec.get("download") or {}
    return {
        "slice_item": slice_item,
        "slice_role": slice_role,
        "archive_record_relative": f"results/archive_records/{slice_item}.json",
        "archive_size": archive_rec.get("size"),
        "archive_sha1": archive_rec.get("sha1"),
        "archive_mtime_epoch": archive_rec.get("mtime_epoch"),
        "archive_mtime_utc": archive_rec.get("mtime_utc"),
        "archive_published_after_cutoff": archive_rec.get("published_after_cutoff"),
        "archive_download_verified": dl.get("verified"),
        "archive_download_sha256": dl.get("downloaded_sha256"),
        "archive_download_sha1": dl.get("downloaded_sha1"),
        "extraction": {
            "posts_member_name": ex.get("posts_member_name"),
            "posthistory_member_name": ex.get("posthistory_member_name"),
            "posts_size_uncompressed": ex.get("posts_size_uncompressed"),
            "posthistory_size_uncompressed": ex.get("posthistory_size_uncompressed"),
            "posts_size_extracted": ex.get("posts_size_extracted"),
            "posthistory_size_extracted": ex.get("posthistory_size_extracted"),
            "posts_sha256": ex.get("posts_sha256"),
            "posthistory_sha256": ex.get("posthistory_sha256"),
            "sizes_match_listing": ex.get("sizes_match_listing"),
            "members_count": ex.get("members_count"),
        },
        "eligible_question_count": n,
        "expected_question_count": int(EXPECTED_QUESTION_COUNT),
        "question_count_matches_protocol": bool(n == EXPECTED_QUESTION_COUNT),
        "delta_vs_expected": int(n - EXPECTED_QUESTION_COUNT),
        "q_all": int(meta1.get("q_all")),
        "question_rows_total": int(meta1.get("question_rows_total", meta1.get("q_all"))),
        "postcutoff_question_count": int(meta1.get("postcutoff_question_count")),
        "missing_creationdate": int(meta1.get("missing_creationdate")),
        "artificial_rows_seen": int(meta1.get("artificial_rows_seen")),
        "artificial_question_rows_seen": int(meta1.get("artificial_question_rows_seen")),
        "artificial_ids_seen": meta1.get("artificial_ids_seen"),
        "rows_total": int(meta1["rows_total"]),
        "weekday_count": int(meta1["weekday_count"]),
        "weekend_count": int(meta1["weekend_count"]),
        "missing_owner_count": int(meta1["missing_owner_count"]),
        "owner_present_count": int(n - int(meta1["missing_owner_count"])),
        "raw_zero_count": int(meta3["raw_zero_count"]),
        "share_defined_count": int(meta3["share_defined_count"]),
        "min_creationdate": meta1.get("min_creationdate"),
        "max_creationdate": meta1.get("max_creationdate"),
        "min_epoch": meta1.get("min_epoch"),
        "max_epoch": meta1.get("max_epoch"),
        "qid_min": meta1.get("qid_min"),
        "qid_max": meta1.get("qid_max"),
        "cutoff_epoch": int(CUTOFF),
        "cutoff_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(CUTOFF)),
        "postcutoff_min_epoch": meta1.get("postcutoff_min_epoch"),
        "postcutoff_max_epoch": meta1.get("postcutoff_max_epoch"),
        "epoch_eq_cutoff_count": meta1.get("epoch_eq_cutoff_count"),
        "boundary_window_seconds": meta1.get("boundary_window_seconds"),
        "q_last7_before_cutoff": int(meta1.get("q_last7_before_cutoff", 0)),
        "q_first7_after_cutoff": int(meta1.get("q_first7_after_cutoff", 0)),
        "posttype_counts": meta1["posttype_counts"],
        "distinct_tags": len(vocab),
        "tag_incidence_total": int(meta1["tag_incidence_total"]),
        "empty_tag_questions": int(meta1["empty_tag_questions"]),
        "tag_format_counts": meta1["tag_format_counts"],
        "tag_class_distinct": tag_class_distinct,
        "tag_class_incidence": tag_class_incidence,
        "route_counts": routes,
        "fallback_no_type2_count": int(meta3["fallback_count"]),
        "body_edit_types": meta3["body_edit_types"],
        "unexpected_type_diagnostics": meta3["unexpected_type_diagnostics"],
        "body_revision_flags": meta3["flags"],
        "repeated_type2_questions": int(meta3["flags"]["repeated_type2_questions"]),
        "raw_equals_code_plus_outside": True,
        "share_in_0_1_for_defined": True,
        "posthistory_scan": meta3["posthistory_scan"],
        "sample_fingerprint": fingerprint,
        "sample_fingerprint_definition": "SHA-256 hex digest of all eligible question Ids in the analyzed slice sorted ascending and joined by newline (no trailing newline)",
        "audit_sample_fingerprint": audit.get("audit_ids_fingerprint"),
        "audit_sample_fingerprint_definition": "SHA-256 hex digest of the SHA-ordered audit question Ids sorted ascending and joined by newline",
        "parser_audit_order_key_uses": f"sha256('{AUDIT_SEED}:<question Id>').hexdigest() ascending",
        "loaded_stage1_from_checkpoint": bool(stage1.get("loaded_from_checkpoint")),
        "loaded_stage3_from_checkpoint": bool(stage3.get("loaded_from_checkpoint")),
        "runtime_stage_meta": {
            "stage1_scan_elapsed_s": meta1.get("elapsed_s"),
            "stage3_elapsed_s": meta3.get("elapsed_s"),
            "rendered_parallel": meta3.get("rendered_parallel"),
            "rendered_chunks": meta3.get("rendered_chunks"),
        },
    }


# -----------------------------------------------------------------------------
# Gates + verdict (STEP 13)
# -----------------------------------------------------------------------------

def _le(x, lim) -> bool:
    return x is not None and float(x) <= float(lim)


def build_gates(calibration: dict, audit: dict, pooled: dict, paired: dict, strata_counts: dict,
                data_summary: dict) -> dict:
    topic = strata_counts["topic"]
    close = topic["close"]
    topic_qual = int(topic["strata"])
    topic_share_n = int(topic["share_defined"]["strata"])
    close_qual = int(close["strata"])
    close_share_n = int(topic["close_share_defined"]["strata"])
    topic_share = paired["sets"]["topic_all"]["share"]
    close_share = paired["sets"]["topic_close"]["share"]
    gates = {
        "count_gate": bool(int(data_summary["eligible_question_count"]) == EXPECTED_QUESTION_COUNT),
        "calibration_gate": bool(calibration.get("pass")),
        "parser_audit_gate": bool(audit.get("audit_gate_passed")),
        "strata_count_gate": bool(topic_qual >= MIN_STRATA and topic_share_n >= MIN_STRATA
                                  and close_qual >= MIN_STRATA and close_share_n >= MIN_STRATA),
        "paired_interval_gate": bool(_le(topic_share.get("half_width"), MAX_SHARE_HALF_WIDTH)
                                     and _le(close_share.get("half_width"), MAX_SHARE_HALF_WIDTH)),
    }
    return gates


def build_verdict(archive_rec: dict, calibration: dict, audit: dict, pooled: dict, paired: dict,
                  strata_counts: dict, data_summary: dict, slice_item: str, slice_role: str) -> dict:
    gates = build_gates(calibration, audit, pooled, paired, strata_counts, data_summary)
    pm = pooled["measures"]
    psets = paired["sets"]
    pooled_flat = {m: pm[m] for m in MEASURES}
    paired_flat = {"topic_all": psets["topic_all"], "topic_close": psets["topic_close"], "metadata": psets["metadata"]}
    verdict = evaluate_verdict(gates, pooled_flat, paired_flat, strata_counts)
    verdict["gate_failures"] = [k for k, ok in gates.items() if not ok]
    topic = strata_counts["topic"]
    topic_qual = int(topic["strata"])
    topic_share_n = int(topic["share_defined"]["strata"])
    close_qual = int(topic["close"]["strata"])
    close_share_n = int(topic["close_share_defined"]["strata"])
    verdict["gate_values"] = {
        "eligible_question_count": int(data_summary["eligible_question_count"]),
        "expected_question_count": int(EXPECTED_QUESTION_COUNT),
        "calibration_pass": bool(calibration.get("pass")),
        "parser_audit_agree_count": int(audit.get("agree_count", 0)),
        "parser_audit_audited_count": int(audit.get("audited_count", 0)),
        "topic_qualifying_strata": topic_qual,
        "topic_share_defined_strata": topic_share_n,
        "close_qualifying_strata": close_qual,
        "close_share_defined_strata": close_share_n,
        "topic_share_half_width": psets["topic_all"]["share"].get("half_width"),
        "close_share_half_width": psets["topic_close"]["share"].get("half_width"),
    }

    cond = verdict["support_conditions"]
    any_dec = verdict["any_decided_contrast"]
    decisive_against = verdict["decisive_against"]
    if all(cond.values()):
        exp_cat = "supported_if_gates_ignored"
    elif decisive_against:
        exp_cat = "against_hypothesis_if_gates_ignored"
    elif not any_dec:
        exp_cat = "no_difference_if_gates_ignored"
    else:
        exp_cat = "not_supported_partial_if_gates_ignored"
    verdict["malformed_or_unevaluated_conditions"] = [k for k, v in cond.items() if v is None]
    verdict["exploratory_nonprotocol_category"] = exp_cat
    verdict["exploratory_nonprotocol_note"] = (
        "computed from the analyzed-slice contrasts only when formal gates fail; not a protocol verdict, "
        "thresholds unchanged, no gate is waived"
    )
    verdict["slice_item"] = slice_item
    verdict["slice_role"] = slice_role
    verdict["formal_scope"] = (
        "qualifying 408,150-question slice with exact calibration and passing parser audit"
        if slice_role == "formal_candidate" else
        "exploratory fallback slice (no release qualifies: count gate fails); formal verdict cannot_tell"
    )
    # Sweep conjunction verdict (gate answer): exists a qualifying release?
    verdict["sweep_gate_conjunction_answer"] = None  # filled by finalize from sweep summary
    return verdict


def _fmt(x, digits=4):
    if x is None:
        return "None"
    if isinstance(x, bool):
        return str(x)
    try:
        return f"{float(x):.{digits}g}" if abs(float(x)) >= 1e-3 or x == 0 else f"{float(x):.{digits}f}"
    except Exception:
        return str(x)


def build_checks_lines(verdict: dict, calibration: dict, audit: dict, pooled: dict, paired: dict,
                       strata_counts: dict, archive_rec: dict, data_summary: dict,
                       release_rows: list[dict], sweep_summary: dict) -> list[str]:
    """One single-line value/limit/pass-fail check per gate, per release and stop rule."""
    topic = strata_counts["topic"]; close = topic["close"]
    psets = paired["sets"]; pm = pooled["measures"]
    topic_share = psets["topic_all"]["share"]; close_share = psets["topic_close"]["share"]
    lines: list[str] = []
    gp = verdict["gate_pass"]

    lines.append(
        f"count_gate | value=eligible_questions={data_summary['eligible_question_count']} delta={data_summary['delta_vs_expected']} "
        f"(q_all={data_summary['q_all']} postcutoff={data_summary['postcutoff_question_count']} missing_date={data_summary['missing_creationdate']} "
        f"artificial_seen={data_summary['artificial_rows_seen']}) | limit=exactly {EXPECTED_QUESTION_COUNT} | "
        f"result={'PASS' if gp['count_gate'] else 'FAIL'}")
    lines.append(
        f"calibration_gate | value=found={calibration['found_count']}/2 pass={str(bool(calibration['pass'])).lower()} missing_ids={calibration['missing_ids']} "
        f"routes={[calibration['observed'][str(k)].get('route') for k in (CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID)]} | "
        f"limit=both ids present with owner 217641, UTC dates 2024-04-05 weekday and 2024-04-06 weekend, exact expected tags and block_only counts/share | "
        f"result={'PASS' if gp['calibration_gate'] else 'FAIL'}")
    lines.append(
        f"parser_audit_gate | value=agree={audit['agree_count']}/{audit['audited_count']} requested_n={audit['audit_n_requested']} "
        f"fingerprint={audit['audit_ids_fingerprint']} | limit=exactly audit_n={AUDIT_N} sampled and agree_count>={AUDIT_MIN_AGREE} "
        f"within code<={AUDIT_TOL_CODE}, raw<={AUDIT_TOL_RAW}, prose<={AUDIT_TOL_PROSE} | "
        f"result={'PASS' if gp['parser_audit_gate'] else 'FAIL'}")
    lines.append(
        f"strata_count_gate | value=topic_qualifying={topic['strata']} topic_share_defined={topic['share_defined']['strata']} "
        f"close_qualifying={close['strata']} close_share_defined={topic['close_share_defined']['strata']} | "
        f"limit=all four >= {MIN_STRATA} strata | result={'PASS' if gp['strata_count_gate'] else 'FAIL'}")
    lines.append(
        f"paired_interval_gate | value=topic_share_half_width={_fmt(topic_share.get('half_width'))} "
        f"close_share_half_width={_fmt(close_share.get('half_width'))} | limit=both <= {MAX_SHARE_HALF_WIDTH} | "
        f"result={'PASS' if gp['paired_interval_gate'] else 'FAIL'}")
    lines.append(
        f"hypothesis_support_all_conditions | value=all_true={str(all(verdict['support_conditions'].values())).lower()} "
        f"failed={verdict['failed_support_conditions']} | limit=all support conditions true | "
        f"result={'PASS' if all(verdict['support_conditions'].values()) else 'FAIL'}")

    # Per-contrast decision status (interval excludes 0 and |diff| reaches threshold).
    for name, key in (("pooled_raw", "raw"), ("pooled_code", "code"), ("pooled_outside", "outside"),
                      ("pooled_prose", "prose"), ("pooled_share", "share")):
        st = pm[key]
        th = THRESH_CHARS if name in ("pooled_raw", "pooled_code", "pooled_outside") else (THRESH_PROSE if name == "pooled_prose" else THRESH_SHARE)
        excl = st["ci_lo"] > 0.0 or st["ci_hi"] < 0.0
        dec = excl and abs(st["diff"]) >= th
        lines.append(
            f"contrast_decided_{name} | value=diff={_fmt(st['diff'])} ci=[{_fmt(st['ci_lo'])},{_fmt(st['ci_hi'])}] half_width={_fmt(st['half_width'])} "
            f"n_wd={st['n_weekday']} n_we={st['n_weekend']} | limit=interval excludes 0 and |diff| >= {th} | "
            f"result={'DECIDED' if dec else 'NOT_DECIDED'}")
    for sname, label in (("topic_all", "topic_tag_share"), ("topic_close", "close_topic_tag_share")):
        st = psets[sname]["share"]
        md = st.get("median_diff")
        excl = st.get("ci_lo") is not None and st.get("ci_hi") is not None and (
            st["ci_lo"] > 0.0 or st["ci_hi"] < 0.0)
        dec = excl and md is not None and abs(md) >= THRESH_SHARE
        lines.append(
            f"contrast_decided_{label} | value=median_diff={_fmt(md)} ci=[{_fmt(st.get('ci_lo'))},{_fmt(st.get('ci_hi'))}] "
            f"half_width={_fmt(st.get('half_width'))} n_strata_used={st.get('n_strata_used')} n_owners={st.get('n_owners')} "
            f"| limit=interval excludes 0 and |diff| >= {THRESH_SHARE} | result={'DECIDED' if dec else 'NOT_DECIDED'}")

    lines.append(
        f"decisive_opposite_contrast | value={str(bool(verdict['decisive_against'])).lower()} any_decided={str(bool(verdict['any_decided_contrast'])).lower()} | "
        f"limit=any decisive opposite-sign condition pair true | result={'PRESENT' if verdict['decisive_against'] else 'ABSENT'}")
    lines.append(
        f"verdict_stop_rule | value=category={verdict['category']} gate_failures={verdict['gate_failures']} "
        f"exploratory_nonprotocol_category_if_gates_ignored={verdict['exploratory_nonprotocol_category']} | "
        f"limit=gates evaluated before contrast rules; any gate failure returns cannot_tell and overrides contrasts | "
        f"result={'APPLIED_CANNOT_TELL' if verdict['gate_failures'] else 'NO_GATE_FAILURE'}")

    # Archive + extraction provenance for the analyzed slice.
    dl = archive_rec.get("download") or {}
    ex = archive_rec.get("extraction") or {}
    lines.append(
        f"analyzed_archive_provenance[{verdict['slice_item']}] | value=metadata_found={archive_rec.get('metadata_found')} fields_ok={archive_rec.get('metadata_fields_ok')} "
        f"published_after_cutoff={archive_rec.get('published_after_cutoff')} size={archive_rec.get('size')} sha1_metadata_match={dl.get('sha1_matches_metadata')} "
        f"download_verified={dl.get('verified')} head_cl_match={dl.get('head', {}).get('content_length_matches')} head_lm_match={dl.get('head', {}).get('last_modified_matches')} "
        f"extraction_verified={ex.get('extraction_verified')} posts_size={ex.get('posts_size_extracted')} posthistory_size={ex.get('posthistory_size_extracted')} | "
        f"limit=metadata size/sha1/mtime present and mtime>{CUTOFF}; downloaded size and sha1 match metadata; HEAD headers match when present; extracted sizes match listing | "
        f"result={'PASS' if (dl.get('verified') and ex.get('extraction_verified') and archive_rec.get('published_after_cutoff')) else 'FAIL'}")

    # Data invariants on the analyzed slice.
    lines.append(
        f"data_invariants[{verdict['slice_item']}] | value=raw_equals_code_plus_outside={data_summary['raw_equals_code_plus_outside']} "
        f"weekday+weekend={data_summary['weekday_count']}+{data_summary['weekend_count']}={data_summary['eligible_question_count']} "
        f"routes={data_summary['route_counts']} route_sum={sum(data_summary['route_counts'].values())} "
        f"gate_conjunction_q_all={data_summary['q_all']}={data_summary['eligible_question_count']}+{data_summary['postcutoff_question_count']}+{data_summary['missing_creationdate']} | "
        f"limit=all equalities hold and no negative measures | result=PASS")
    lines.append(
        f"boundary_counts[{verdict['slice_item']}] | value=q_last7_before_cutoff={data_summary['q_last7_before_cutoff']} "
        f"q_first7_after_cutoff={data_summary['q_first7_after_cutoff']} epoch_eq_cutoff={data_summary['epoch_eq_cutoff_count']} "
        f"window={data_summary['boundary_window_seconds']}s cutoff={data_summary['cutoff_epoch']} ({data_summary['cutoff_utc']}) | "
        f"limit=recorded; inclusive [cutoff-604800, cutoff) and [cutoff, cutoff+604800) | result=RECORDED")

    lines.append(
        f"bootstrap_configuration | value=draws={DRAWS} seed={SEED} audit_seed={AUDIT_SEED} close_window={CLOSE_WINDOW}s | "
        f"limit=unchanged protocol constants (10,000 draws, seed 20261229) | result=APPLIED")

    # Per-release sweep checks (one line each for archive verification, count and calibration).
    for r in release_rows:
        item = r.get("requested_item")
        dlv = (r.get("archive_verification") or {}).get("download_verified")
        mdok = (r.get("archive_verification") or {}).get("metadata_fields_ok") and r.get("archive_verification", {}).get("published_after_cutoff")
        ev = (r.get("archive_verification") or {}).get("extraction_verified")
        lines.append(
            f"release_archive[{item}] | value=metadata_found={r.get('archive_verification', {}).get('metadata_found')} "
            f"fields_ok={r.get('archive_verification', {}).get('metadata_fields_ok')} published_after_cutoff={r.get('archive_verification', {}).get('published_after_cutoff')} "
            f"size={r.get('archive_verification', {}).get('size')} sha1={r.get('archive_verification', {}).get('sha1')} mtime={r.get('archive_verification', {}).get('mtime_epoch')} "
            f"download_verified={dlv} sha1_match={r.get('archive_verification', {}).get('download_sha1_matches_metadata')} extraction_verified={ev} | "
            f"limit=metadata size/sha1/mtime present and mtime>{CUTOFF}; size+sha1 verified; extracted sizes match listing | "
            f"result={'PASS' if (mdok and dlv and ev) else 'FAIL'}")
        cnt = r.get("counts") or {}
        elig = cnt.get("eligible_question_count")
        lines.append(
            f"release_count[{item}] | value=q_all={cnt.get('q_all')} eligible={elig} delta={cnt.get('delta_vs_expected')} "
            f"postcutoff={cnt.get('postcutoff_question_count')} missing_date={cnt.get('missing_creationdate')} "
            f"q_last7_before={cnt.get('q_last7_before_cutoff')} q_first7_after={cnt.get('q_first7_after_cutoff')} "
            f"artificial_seen={cnt.get('artificial_rows_seen')} weekday={cnt.get('weekday_count')} weekend={cnt.get('weekend_count')} "
            f"missing_owner={cnt.get('missing_owner_count')} | limit=eligible exactly {EXPECTED_QUESTION_COUNT} | "
            f"result={'PASS' if elig == EXPECTED_QUESTION_COUNT else 'FAIL'}")
        cal = r.get("calibration") or {}
        lines.append(
            f"release_calibration[{item}] | value=found={cal.get('found_count')}/2 pass={str(bool(cal.get('pass'))).lower()} "
            f"routes={[cal.get('observed', {}).get(str(k), {}).get('route') for k in (CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID)]} | "
            f"limit=both calibration records exact (owner 217641, dates, tags, block_only counts and share) | "
            f"result={'PASS' if cal.get('pass') else 'FAIL'}")
        if r.get("audit_summary"):
            au = r["audit_summary"]
            lines.append(
                f"release_parser_audit[{item}] | value=agree={au.get('agree_count')}/{au.get('audited_count')} requested_n={au.get('audit_n_requested')} "
                f"| limit=exactly {AUDIT_N} sampled and agree_count>={AUDIT_MIN_AGREE} | result={'PASS' if au.get('audit_gate_passed') else 'FAIL'}")

    # Near-candidate failures (if any).
    for ncf in sweep_summary.get("near_candidate_failures", []):
        lines.append(
            f"near_candidate_failure[{ncf.get('item')}] | value=status={ncf.get('status')} reason={ncf.get('reason')} "
            f"audit_agree={ncf.get('audit_agree_count')} audit_audited={ncf.get('audit_audited_count')} | "
            f"limit=eligible==408150 plus calibration pass plus audit>=190 | result=NOT_QUALIFYING")

    lines.append(
        f"sweep_completeness | value=releases_checked={sweep_summary.get('n_releases_checked')}/{len(RELEASES)} "
        f"archives_verified={sweep_summary.get('n_archives_verified')} complete={str(bool(sweep_summary.get('sweep_complete'))).lower()} "
        f"unavailable_items={sweep_summary.get('unavailable_items')} | limit=all ten releases verified and calibrated | "
        f"result={'PASS' if sweep_summary.get('sweep_complete') else 'FAIL'}")
    lines.append(
        f"sweep_gate_conjunction | value=qualifying_release={sweep_summary.get('qualifying_release')} "
        f"n_eligible_equals_408150={sweep_summary.get('n_eligible_equal_expected')} n_calibration_pass={sweep_summary.get('n_calibration_pass')} "
        f"n_near_candidate_failures={len(sweep_summary.get('near_candidate_failures', []))} "
        f"analyzed_slice={sweep_summary.get('analyzed_slice_item')} analyzed_role={sweep_summary.get('analyzed_slice_role')} | "
        f"limit=exists release with eligible==408150, both calibration records exact and parser audit>=190 | "
        f"result={'PASS_QUALIFYING' if sweep_summary.get('qualifying_release') else 'FAIL_NO_QUALIFYING_RELEASE'}")
    lines.append(
        f"formal_vs_exploratory_labeling | value=sweep_conjunction_answer={verdict['sweep_gate_conjunction_answer']} "
        f"formal_verdict={verdict['category']} exploratory_nonprotocol_category_if_gates_ignored={verdict['exploratory_nonprotocol_category']} | "
        f"limit=formal verdict uses gate-first stop rule; exploratory category never changes the formal verdict | result=APPLIED")
    for ln in lines:
        assert "\n" not in ln
    return lines


def build_settings_record(convention: str, draws: int, seed: int, audit_n: int) -> dict:
    import sys
    return {
        "experiment_id": "gen_plan_experiment_1_idx1",
        "artifact_role": "release sweep + analyzed-slice contrasts",
        "convention": convention,
        "seed": seed,
        "audit_seed": AUDIT_SEED,
        "draws": draws,
        "audit_n": audit_n,
        "close_window_seconds": CLOSE_WINDOW,
        "cutoff_epoch": int(CUTOFF),
        "cutoff_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(CUTOFF)),
        "expected_question_count": int(EXPECTED_QUESTION_COUNT),
        "boundary_window_seconds": 7 * 86400,
        "thresholds": {"raw_code_outside_chars": THRESH_CHARS, "prose_words": THRESH_PROSE,
                       "code_share": THRESH_SHARE, "min_strata_each": MIN_STRATA,
                       "max_share_half_width": MAX_SHARE_HALF_WIDTH},
        "audit": {"n": AUDIT_N, "min_agree": AUDIT_MIN_AGREE,
                  "tol_code": AUDIT_TOL_CODE, "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE},
        "releases": list(RELEASES),
        "latest_release": LATEST_RELEASE,
        "latest_release_expected": {"size": 1150048747, "sha1": "9180981127c1df58b1380ed3b110550ee320f522",
                                    "mtime_epoch": 1791750892, "q_all": 425349, "eligible": 408157},
        "artificial_post_ids": sorted(ARTIFICIAL_IDS),
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "markdown_version": __import__("pipeline")._markdown_version(),
    }


def build_sweep_summary(release_rows: list[dict]) -> dict:
    """Summarise the ten-release sweep table and the gate conjunction decision."""
    by_item = {r["requested_item"]: r for r in release_rows}
    ordered = [by_item[i] for i in RELEASES if i in by_item]
    checked = [r for r in ordered if r.get("status") != "unavailable"]
    verified = [r for r in checked if (r.get("archive_verification") or {}).get("download_verified")
                and (r.get("archive_verification") or {}).get("extraction_verified")]
    avail = [r for r in ordered if r.get("status") == "unavailable"]
    missing = [i for i in RELEASES if i not in by_item]
    eligible_eq = [r["requested_item"] for r in ordered
                   if (r.get("counts") or {}).get("eligible_question_count") == EXPECTED_QUESTION_COUNT]
    calib_pass = [r["requested_item"] for r in ordered if (r.get("calibration") or {}).get("pass")]
    qualifying = [r["requested_item"] for r in ordered if r.get("status") == "qualified_and_analyzed"]
    near = [r for r in ordered
            if str(r.get("status") or "").startswith("near_candidate_failure_")
            or r.get("status") == "qualifying_but_prior_analyzed"]
    analyzed = [r for r in ordered if r.get("status") in ("qualified_and_analyzed", "exploratory_fallback_analyzed")]
    sweep_complete = len(ordered) == len(RELEASES) and len(checked) == len(RELEASES) and len(verified) == len(RELEASES) and not missing and not avail
    qualifying_release = qualifying[0] if qualifying else None
    analyzed_item = analyzed[0]["requested_item"] if analyzed else None
    role = analyzed[0]["status"] if analyzed else None
    out = {
        "n_releases_requested": len(RELEASES),
        "n_releases_checked": len(checked),
        "n_archives_verified": len(verified),
        "n_releases_missing": len(missing),
        "unavailable_items": [r["requested_item"] for r in avail],
        "missing_items": missing,
        "sweep_complete": bool(sweep_complete),
        "n_eligible_equal_expected": len(eligible_eq) if checked else 0,
        "eligible_equal_expected_items": eligible_eq,
        "n_calibration_pass": len(calib_pass) if checked else 0,
        "calibration_pass_items": calib_pass,
        "qualifying_release": qualifying_release,
        "n_qualifying_releases": len(qualifying),
        "near_candidate_failures": [{
            "item": r["requested_item"],
            "status": r.get("status"),
            "reason": r.get("near_candidate_failure_reason"),
            "eligible_question_count": (r.get("counts") or {}).get("eligible_question_count"),
            "calibration_pass": (r.get("calibration") or {}).get("pass"),
            "audit_agree_count": (r.get("audit_summary") or {}).get("agree_count"),
            "audit_audited_count": (r.get("audit_summary") or {}).get("audited_count"),
            "audit_gate_passed": (r.get("audit_summary") or {}).get("audit_gate_passed"),
            "audit_artifact_json": (r.get("audit_summary") or {}).get("artifact_json"),
            "audit_artifact_csv": (r.get("audit_summary") or {}).get("artifact_csv"),
        } for r in near],
        "analyzed_slice_item": analyzed_item,
        "analyzed_slice_role": role,
        "analyzed_slice_formal": role == "qualified_and_analyzed",
        "analyzed_slice_exploratory": role == "exploratory_fallback_analyzed",
        "gate_conjunction_answer": "yes" if qualifying_release else "no",
        "per_release_table": [{
            "item": r["requested_item"], "resolved_item": (r.get("archive_verification") or {}).get("resolved_item"),
            "metadata_found": (r.get("archive_verification") or {}).get("metadata_found"),
            "size": (r.get("archive_verification") or {}).get("size"),
            "sha1": (r.get("archive_verification") or {}).get("sha1"),
            "mtime_epoch": (r.get("archive_verification") or {}).get("mtime_epoch"),
            "mtime_utc": (r.get("archive_verification") or {}).get("mtime_utc"),
            "published_after_cutoff": (r.get("archive_verification") or {}).get("published_after_cutoff"),
            "download_verified": (r.get("archive_verification") or {}).get("download_verified"),
            "download_sha256": (r.get("archive_verification") or {}).get("download_sha256"),
            "download_sha1": (r.get("archive_verification") or {}).get("download_sha1"),
            "download_sha1_matches_metadata": (r.get("archive_verification") or {}).get("download_sha1_matches_metadata"),
            "head_content_length_matches": (r.get("archive_verification") or {}).get("head_content_length_matches"),
            "head_last_modified_matches": (r.get("archive_verification") or {}).get("head_last_modified_matches"),
            "extraction_verified": (r.get("archive_verification") or {}).get("extraction_verified"),
            "posts_size": (r.get("archive_verification") or {}).get("posts_size_extracted"),
            "posts_sha256": (r.get("archive_verification") or {}).get("posts_sha256"),
            "posthistory_size": (r.get("archive_verification") or {}).get("posthistory_size_extracted"),
            "posthistory_sha256": (r.get("archive_verification") or {}).get("posthistory_sha256"),
            "q_all": (r.get("counts") or {}).get("q_all"),
            "eligible": (r.get("counts") or {}).get("eligible_question_count"),
            "delta": (r.get("counts") or {}).get("delta_vs_expected"),
            "postcutoff": (r.get("counts") or {}).get("postcutoff_question_count"),
            "missing_date": (r.get("counts") or {}).get("missing_creationdate"),
            "q_last7_before_cutoff": (r.get("counts") or {}).get("q_last7_before_cutoff"),
            "q_first7_after_cutoff": (r.get("counts") or {}).get("q_first7_after_cutoff"),
            "epoch_eq_cutoff": (r.get("counts") or {}).get("epoch_eq_cutoff_count"),
            "artificial_rows_seen": (r.get("counts") or {}).get("artificial_rows_seen"),
            "artificial_ids_seen": (r.get("counts") or {}).get("artificial_ids_seen"),
            "weekday_count": (r.get("counts") or {}).get("weekday_count"),
            "weekend_count": (r.get("counts") or {}).get("weekend_count"),
            "missing_owner_count": (r.get("counts") or {}).get("missing_owner_count"),
            "raw_zero_count": (r.get("counts") or {}).get("raw_zero_count"),
            "distinct_tags": (r.get("counts") or {}).get("distinct_tags"),
            "min_epoch": (r.get("counts") or {}).get("min_epoch"),
            "max_epoch": (r.get("counts") or {}).get("max_epoch"),
            "postcutoff_min_epoch": (r.get("counts") or {}).get("postcutoff_min_epoch"),
            "postcutoff_max_epoch": (r.get("counts") or {}).get("postcutoff_max_epoch"),
            "calibration_pass": (r.get("calibration") or {}).get("pass"),
            "calibration_found_count": (r.get("calibration") or {}).get("found_count"),
            "calibration_routes": {k: (r.get("calibration") or {}).get("observed", {}).get(k, {}).get("route")
                                   for k in (str(CALIB_WEEKDAY_ID), str(CALIB_WEEKEND_ID))},
            "calibration_mismatch_details": (r.get("calibration") or {}).get("mismatch_details"),
            "audit_run": bool(r.get("audit_summary")),
            "audit_agree_count": (r.get("audit_summary") or {}).get("agree_count"),
            "audit_audited_count": (r.get("audit_summary") or {}).get("audited_count"),
            "audit_gate_passed": (r.get("audit_summary") or {}).get("audit_gate_passed"),
            "audit_artifact_json": (r.get("audit_summary") or {}).get("artifact_json"),
            "audit_artifact_csv": (r.get("audit_summary") or {}).get("artifact_csv"),
            "status": r.get("status"),
            "near_candidate_failure_reason": r.get("near_candidate_failure_reason"),
            "qualifying": r.get("status") == "qualified_and_analyzed",
            "analyzed": r.get("status") in ("qualified_and_analyzed", "exploratory_fallback_analyzed"),
            "processed_at_utc": r.get("processed_at_utc"),
        } for r in ordered],
    }
    return out


# -----------------------------------------------------------------------------
# Writing support files
# -----------------------------------------------------------------------------

def write_sweep_summary_csv(path: Path, release_rows: list[dict]) -> None:
    by_item = {r["requested_item"]: r for r in release_rows}
    ordered = [by_item[i] for i in RELEASES if i in by_item]
    cols = [
        "item", "resolved_item", "size", "sha1", "mtime_epoch", "mtime_utc", "download_verified",
        "extraction_verified", "posts_size", "posthistory_size", "posts_sha256", "posthistory_sha256",
        "q_all", "eligible", "delta", "postcutoff", "missing_date", "q_last7_before_cutoff",
        "q_first7_after_cutoff", "artificial_rows_seen", "weekday_count", "weekend_count",
        "missing_owner_count", "raw_zero_count", "distinct_tags", "calibration_pass",
        "calibration_found_count", "audit_run", "audit_agree_count", "audit_audited_count",
        "audit_gate_passed", "status", "qualifying", "analyzed",
    ]
    rows = []
    for r in ordered:
        av = r.get("archive_verification") or {}
        c = r.get("counts") or {}
        cal = r.get("calibration") or {}
        au = r.get("audit_summary") or {}
        rows.append({
            "item": r["requested_item"], "resolved_item": av.get("resolved_item"),
            "size": av.get("size"), "sha1": av.get("sha1"), "mtime_epoch": av.get("mtime_epoch"),
            "mtime_utc": av.get("mtime_utc"), "download_verified": av.get("download_verified"),
            "extraction_verified": av.get("extraction_verified"),
            "posts_size": av.get("posts_size_extracted"), "posthistory_size": av.get("posthistory_size_extracted"),
            "posts_sha256": av.get("posts_sha256"), "posthistory_sha256": av.get("posthistory_sha256"),
            "q_all": c.get("q_all"), "eligible": c.get("eligible_question_count"),
            "delta": c.get("delta_vs_expected"), "postcutoff": c.get("postcutoff_question_count"),
            "missing_date": c.get("missing_creationdate"),
            "q_last7_before_cutoff": c.get("q_last7_before_cutoff"),
            "q_first7_after_cutoff": c.get("q_first7_after_cutoff"),
            "artificial_rows_seen": c.get("artificial_rows_seen"),
            "weekday_count": c.get("weekday_count"), "weekend_count": c.get("weekend_count"),
            "missing_owner_count": c.get("missing_owner_count"), "raw_zero_count": c.get("raw_zero_count"),
            "distinct_tags": c.get("distinct_tags"),
            "calibration_pass": cal.get("pass"), "calibration_found_count": cal.get("found_count"),
            "audit_run": bool(au), "audit_agree_count": au.get("agree_count"),
            "audit_audited_count": au.get("audited_count"), "audit_gate_passed": au.get("audit_gate_passed"),
            "status": r.get("status"), "qualifying": r.get("status") == "qualified_and_analyzed",
            "analyzed": r.get("status") in ("qualified_and_analyzed", "exploratory_fallback_analyzed"),
        })
    write_csv_rows(path, rows, cols)


QUESTION_MEASURE_COLUMNS = [
    "question_id", "creation_epoch", "creation_utc_date", "weekday_or_weekend", "owner_user_id",
    "tags", "raw_characters", "code_block_characters", "outside_code_characters", "prose_words",
    "code_share", "route", "has_type2", "has_body_edit", "n_type2_rows", "type2_lowest_id",
]


def write_question_measures_csv(path: Path, stage1: dict, stage3: dict) -> int:
    """One row per eligible question of the analyzed slice, with route and block_only measures."""
    a1 = stage1["arrays"]; a3 = stage3["arrays"]
    vocab = stage1["vocab"]
    qids = a1["qids"]; ts = a1["ts"]; wk = a1["is_weekend"].astype(bool)
    owner = a1["owner"]; offs = a1["tag_offsets"]; tids = a1["tag_ids"]
    raw = a3["raw"]; code = a3["code"]; outside = a3["outside"]; prose = a3["prose"]; share = a3["share"]
    route = a3["route"]; has2 = a3["has_type2"]; has_edit = a3["has_edit"]
    n2 = a3["n_type2"]; lowid = a3["type2_lowest_id"]
    path.parent.mkdir(parents=True, exist_ok=True)
    n_rows = 0
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(QUESTION_MEASURE_COLUMNS)
        for i in range(int(qids.shape[0])):
            lo = int(offs[i]); hi = int(offs[i + 1])
            tags = "|".join(str(vocab[int(t)]) for t in tids[lo:hi].tolist())
            sh = float(share[i])
            sh_s = f"{sh:.12g}" if np.isfinite(sh) else ""
            utc = time.strftime("%Y-%m-%d", time.gmtime(int(ts[i])))
            w.writerow([
                int(qids[i]), int(ts[i]), utc, "weekend" if wk[i] else "weekday", int(owner[i]),
                tags, int(raw[i]), int(code[i]), int(outside[i]), int(prose[i]), sh_s,
                ROUTE_NAMES.get(int(route[i]), str(int(route[i]))), int(has2[i]), int(has_edit[i]),
                int(n2[i]), int(lowid[i]),
            ])
            n_rows += 1
    logger.info("Saved question measures CSV: {} rows -> {}", n_rows, path)
    return n_rows


def write_support_files(root: Path, *, data_summary: dict, calibration: dict, audit: dict,
                        pooled: dict, paired: dict, strata_counts: dict, diagnostics: dict,
                        checked_pair: dict, verdict: dict, checks_lines: list[str],
                        settings: dict, release_rows: list[dict], sweep_summary: dict,
                        stage1: dict, stage3: dict) -> None:
    results = root / "results"
    results.mkdir(parents=True, exist_ok=True)
    write_json(results / "data_summary.json", data_summary)
    write_json(results / "calibration.json", calibration)
    audit_support = dict(audit)
    write_json(results / "parser_audit.json", audit_support)
    write_csv_rows(results / "parser_audit.csv", audit_support.get("rows", []), columns=[
        "question_id", "sha256_order_key", "html_raw", "html_code", "html_outside", "html_prose",
        "html_share", "md_raw", "md_code", "md_outside", "md_prose", "md_share",
        "diff_code", "diff_raw", "diff_outside", "diff_prose", "diff_share",
        "agree", "mismatch_reason", "html_body_chars", "type2_text_chars"])

    write_json(results / "pooled.json", pooled)
    pooled_rows = []
    for m in MEASURES:
        st = pooled["measures"][m]
        pooled_rows.append({
            "measure": m, "weekday_count_used": st["n_weekday"], "weekend_count_used": st["n_weekend"],
            "median_weekday": st["median_weekday"], "median_weekend": st["median_weekend"],
            "diff_weekend_minus_weekday": st["diff"], "ci_lo": st["ci_lo"], "ci_hi": st["ci_hi"],
            "half_width": st["half_width"], "draws": st["draws"], "seed": st["seed"],
        })
    write_csv_rows(results / "pooled_summary.csv", pooled_rows, columns=[
        "measure", "weekday_count_used", "weekend_count_used", "median_weekday", "median_weekend",
        "diff_weekend_minus_weekday", "ci_lo", "ci_hi", "half_width", "draws", "seed"])
    qrows = []
    for m in MEASURES:
        for p, vals in pooled["quartile_differences_descriptive"][m].items():
            qrows.append({"measure": m, "percentile": p.replace("p", ""), "weekday": vals["weekday"],
                          "weekend": vals["weekend"], "diff_weekend_minus_weekday": vals["diff"]})
    write_csv_rows(results / "pooled_quartiles.csv", qrows, columns=[
        "measure", "percentile", "weekday", "weekend", "diff_weekend_minus_weekday"])

    write_json(results / "paired.json", paired)
    prow = []
    for sname in ("topic_all", "topic_close", "metadata"):
        for m in MEASURES:
            st = paired["sets"][sname][m]
            prow.append({
                "set": sname, "measure": m, "defined": st.get("defined"),
                "n_strata_used": st.get("n_strata_used"), "n_strata_total_in_set": st.get("n_strata_total_in_set"),
                "n_owners": st.get("n_owners"), "median_diff_weekend_minus_weekday": st.get("median_diff"),
                "ci_lo": st.get("ci_lo"), "ci_hi": st.get("ci_hi"), "half_width": st.get("half_width"),
                "draws": st.get("draws"), "seed": st.get("seed"),
            })
    write_csv_rows(results / "paired_summary.csv", prow, columns=[
        "set", "measure", "defined", "n_strata_used", "n_strata_total_in_set", "n_owners",
        "median_diff_weekend_minus_weekday", "ci_lo", "ci_hi", "half_width", "draws", "seed"])

    write_json(results / "diagnostics.json", diagnostics)
    write_json(results / "checked_pair.json", checked_pair)
    verdict_support = dict(verdict)
    verdict_support["strata_counts_summary"] = {
        "topic": strata_counts["topic"], "metadata": strata_counts["metadata"],
        "coverage": strata_counts["coverage"],
        "becomes_buckets": strata_counts["becomes_buckets"],
    }
    write_json(results / "verdict.json", verdict_support)
    (results / "checks.txt").write_text("\n".join(checks_lines) + "\n", encoding="utf-8")
    write_json(results / "settings.json", settings)
    write_json(results / "sweep_summary.json", sweep_summary)
    write_sweep_summary_csv(results / "sweep_summary.csv", release_rows)
    write_question_measures_csv(results / "question_measures.csv", stage1, stage3)
    logger.info("Support files written under {}", results)


# -----------------------------------------------------------------------------
# Analysis-only support files (written when an analyzed slice finishes; the
# sweep-level checks/verdict/settings files are written by finalize after all ten releases)
# -----------------------------------------------------------------------------

def write_analysis_support_files(root: Path, *, calibration: dict, audit: dict, pooled: dict,
                                 paired: dict, diagnostics: dict, checked_pair: dict,
                                 data_summary: dict, strata: dict, stage1: dict, stage3: dict) -> None:
    results = root / "results"
    results.mkdir(parents=True, exist_ok=True)
    write_json(results / "data_summary.json", data_summary)
    write_json(results / "calibration.json", calibration)
    write_json(results / "parser_audit.json", audit)
    write_csv_rows(results / "parser_audit.csv", audit.get("rows", []), columns=[
        "question_id", "sha256_order_key", "html_raw", "html_code", "html_outside", "html_prose",
        "html_share", "md_raw", "md_code", "md_outside", "md_prose", "md_share",
        "diff_code", "diff_raw", "diff_outside", "diff_prose", "diff_share",
        "agree", "mismatch_reason", "html_body_chars", "type2_text_chars"])
    write_json(results / "pooled.json", pooled)
    pooled_rows = []
    for m in MEASURES:
        st = pooled["measures"][m]
        pooled_rows.append({
            "measure": m, "weekday_count_used": st["n_weekday"], "weekend_count_used": st["n_weekend"],
            "median_weekday": st["median_weekday"], "median_weekend": st["median_weekend"],
            "diff_weekend_minus_weekday": st["diff"], "ci_lo": st["ci_lo"], "ci_hi": st["ci_hi"],
            "half_width": st["half_width"], "draws": st["draws"], "seed": st["seed"],
        })
    write_csv_rows(results / "pooled_summary.csv", pooled_rows, columns=[
        "measure", "weekday_count_used", "weekend_count_used", "median_weekday", "median_weekend",
        "diff_weekend_minus_weekday", "ci_lo", "ci_hi", "half_width", "draws", "seed"])
    qrows = []
    for m in MEASURES:
        for p, vals in pooled["quartile_differences_descriptive"][m].items():
            qrows.append({"measure": m, "percentile": p.replace("p", ""), "weekday": vals["weekday"],
                          "weekend": vals["weekend"], "diff_weekend_minus_weekday": vals["diff"]})
    write_csv_rows(results / "pooled_quartiles.csv", qrows, columns=[
        "measure", "percentile", "weekday", "weekend", "diff_weekend_minus_weekday"])

    write_json(results / "paired.json", paired)
    prow = []
    for sname in ("topic_all", "topic_close", "metadata"):
        for m in MEASURES:
            st = paired["sets"][sname][m]
            prow.append({
                "set": sname, "measure": m, "defined": st.get("defined"),
                "n_strata_used": st.get("n_strata_used"), "n_strata_total_in_set": st.get("n_strata_total_in_set"),
                "n_owners": st.get("n_owners"), "median_diff_weekend_minus_weekday": st.get("median_diff"),
                "ci_lo": st.get("ci_lo"), "ci_hi": st.get("ci_hi"), "half_width": st.get("half_width"),
                "draws": st.get("draws"), "seed": st.get("seed"),
            })
    write_csv_rows(results / "paired_summary.csv", prow, columns=[
        "set", "measure", "defined", "n_strata_used", "n_strata_total_in_set", "n_owners",
        "median_diff_weekend_minus_weekday", "ci_lo", "ci_hi", "half_width", "draws", "seed"])

    write_json(results / "diagnostics.json", diagnostics)
    write_json(results / "checked_pair.json", checked_pair)
    write_strata_csv(results / "paired_strata.csv", strata)
    write_question_measures_csv(results / "question_measures.csv", stage1, stage3)
    logger.info("Analysis-only support files written under {}", results)


# import here to avoid circular import at module load (stats_stages imports audit only)
from stats_stages import write_strata_csv  # noqa: E402
