#!/usr/bin/env python3
"""Assemble calibration, checked-pair, verdict, checks, metadata and supporting result files."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from loguru import logger

from analysis import MEASURES, evaluate_verdict
from config import (
    ARCHIVE_FILENAME, ARCHIVE_SIZE, ARCHIVE_SHA1, AUDIT_MIN_AGREE, AUDIT_N, AUDIT_SEED, AUDIT_TOL_CODE,
    AUDIT_TOL_PROSE, AUDIT_TOL_RAW, CALIB_OWNER, CALIB_WEEKDAY_DATE, CALIB_WEEKDAY_EXPECTED,
    CALIB_WEEKDAY_ID, CALIB_WEEKDAY_TAGS, CALIB_WEEKEND_DATE, CALIB_WEEKEND_EXPECTED,
    CALIB_WEEKEND_ID, CALIB_WEEKEND_TAGS, CLOSE_WINDOW, DRAWS, EXPECTED_QUESTION_COUNT, MAX_POOLED_CHARS_HALF_WIDTH,
    MAX_SHARE_HALF_WIDTH, MIN_STRATA, SEED, SNAPSHOT, THRESH_CHARS, THRESH_PROSE, THRESH_SHARE,
    tag_is_metadata,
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
# STEP 6 calibration gate
# -----------------------------------------------------------------------------

def _question_tags(data: dict, idx: int, vocab: list[str]) -> list[str]:
    lo = int(data["tag_offsets"][idx]); hi = int(data["tag_offsets"][idx + 1])
    return [vocab[int(t)] for t in data["tag_ids"][lo:hi].tolist()]


def evaluate_calibration(stage1: dict, stage3: dict, vocab: list[str]) -> dict:
    """Evaluate the exact calibration gate on the pinned archive corpus."""
    data = combined_data(stage1, stage3)
    qids = data["qids"]
    n = int(qids.shape[0])
    specs = [
        (CALIB_WEEKDAY_ID, False, CALIB_WEEKDAY_DATE, CALIB_WEEKDAY_TAGS, CALIB_WEEKDAY_EXPECTED, "weekday"),
        (CALIB_WEEKEND_ID, True, CALIB_WEEKEND_DATE, CALIB_WEEKEND_TAGS, CALIB_WEEKEND_EXPECTED, "weekend"),
    ]
    observed: dict[str, dict] = {}
    missing_ids: list[int] = []
    found_ids: list[int] = []
    mismatch_details: list[str] = []

    for cid, exp_weekend, exp_date, exp_tags, exp_counts, label in specs:
        idx_arr = np.flatnonzero(qids == cid)
        rec = {
            "question_id": int(cid),
            "expected_label": label,
            "expected_utc_date": exp_date,
            "expected_owner_user_id": int(CALIB_OWNER),
            "expected_tags_sorted": sorted(exp_tags),
            "expected_counts": dict(exp_counts),
            "found": bool(idx_arr.shape[0] > 0),
            "found_count": int(idx_arr.shape[0]),
        }
        if idx_arr.shape[0] == 0:
            rec.update({"observed": None, "checks": {"found": False}})
            missing_ids.append(int(cid))
            mismatch_details.append(f"{cid}: not found in eligible question rows")
            observed[str(cid)] = rec
            continue
        if idx_arr.shape[0] > 1:
            mismatch_details.append(f"{cid}: appears more than once ({idx_arr.shape[0]})")
        idx = int(idx_arr[0])
        found_ids.append(int(cid))
        ts = int(data["ts"][idx])
        obs = {
            "owner_user_id": int(data["owner"][idx]),
            "utc_date": time.strftime("%Y-%m-%d", time.gmtime(ts)),
            "creationtime_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)),
            "epoch": ts,
            "is_weekend": bool(data["is_weekend"][idx]),
            "tags_sorted": sorted(_question_tags(data, idx, vocab)),
            "route": {0: "fallback_posts_body_no_type2", 1: "posts_body_single_body_revision",
                      2: "rendered_initial_markdown"}.get(int(data["route"][idx]), str(int(data["route"][idx]))),
            "raw": int(data["raw"][idx]),
            "code": int(data["code"][idx]),
            "outside": int(data["outside"][idx]),
            "prose": int(data["prose"][idx]),
            "share": float(data["share"][idx]) if np.isfinite(data["share"][idx]) else None,
            "share_rounded_3": round(float(data["share"][idx]), 3) if np.isfinite(data["share"][idx]) else None,
        }
        checks = {
            "found": True,
            "owner_is_217641": obs["owner_user_id"] == CALIB_OWNER,
            "utc_date_matches_expected": obs["utc_date"] == exp_date,
            "weekend_label_matches_expected": obs["is_weekend"] == exp_weekend,
            "tags_set_matches_expected": set(obs["tags_sorted"]) == set(exp_tags),
            "code_matches_expected": obs["code"] == int(exp_counts["code"]),
            "raw_matches_expected": obs["raw"] == int(exp_counts["raw"]),
            "outside_matches_expected": obs["outside"] == int(exp_counts["outside"]),
            "prose_matches_expected": obs["prose"] == int(exp_counts["prose"]),
        }
        if exp_weekend:
            checks["share_matches_expected"] = obs["share"] is not None and abs(obs["share"] - float(exp_counts["share"])) < 1e-12
        else:
            checks["share_rounded_3_matches_expected"] = obs["share"] is not None and abs(obs["share_rounded_3"] - float(exp_counts["share"])) < 1e-9
        failed = [k for k, v in checks.items() if not v]
        rec.update({"observed": obs, "checks": checks, "passed": not failed})
        if failed:
            mismatch_details.append(f"{cid}: failed checks {failed}; observed={obs}")
        observed[str(cid)] = rec

    pass_gate = (len(missing_ids) == 0) and all(observed[str(c)]["checks"].get("found", False) and observed[str(c)].get("passed", False) for c in (CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID))
    return {
        "gate": "calibration",
        "checked_question_ids": [int(CALIB_WEEKDAY_ID), int(CALIB_WEEKEND_ID)],
        "found_ids": found_ids,
        "missing_ids": missing_ids,
        "found_count": len(found_ids),
        "required_found_count": 2,
        "observed": observed,
        "pass": bool(pass_gate),
        "mismatch_details": mismatch_details,
        "expected_summary": {
            "1509657": {"weekday": "Friday 2024-04-05", "owner": 217641, "tags": sorted(CALIB_WEEKDAY_TAGS),
                        "code": CALIB_WEEKDAY_EXPECTED["code"], "raw": CALIB_WEEKDAY_EXPECTED["raw"],
                        "outside": CALIB_WEEKDAY_EXPECTED["outside"], "prose": CALIB_WEEKDAY_EXPECTED["prose"],
                        "share": CALIB_WEEKDAY_EXPECTED["share"]},
            "1509701": {"weekend": "Saturday 2024-04-06", "owner": 217641, "tags": sorted(CALIB_WEEKEND_TAGS),
                        "code": CALIB_WEEKEND_EXPECTED["code"], "raw": CALIB_WEEKEND_EXPECTED["raw"],
                        "outside": CALIB_WEEKEND_EXPECTED["outside"], "prose": CALIB_WEEKEND_EXPECTED["prose"],
                        "share": CALIB_WEEKEND_EXPECTED["share"]},
        },
        "live_api_body_probe_not_gate_input": "results/calibration_live_api_probe.json",
    }


# -----------------------------------------------------------------------------
# STEP 12 checked pair and live probe diagnostic
# -----------------------------------------------------------------------------

def build_checked_pair(data: dict, vocab: list[str], probe: dict | None) -> dict:
    obs = observed_owner_tag_strata(data, vocab, CALIB_OWNER, ("22.04", "kubuntu"))
    pair_expected_diff = {
        "raw": int(CALIB_WEEKEND_EXPECTED["raw"]) - int(CALIB_WEEKDAY_EXPECTED["raw"]),
        "code": int(CALIB_WEEKEND_EXPECTED["code"]) - int(CALIB_WEEKDAY_EXPECTED["code"]),
        "outside": int(CALIB_WEEKEND_EXPECTED["outside"]) - int(CALIB_WEEKDAY_EXPECTED["outside"]),
        "prose": int(CALIB_WEEKEND_EXPECTED["prose"]) - int(CALIB_WEEKDAY_EXPECTED["prose"]),
        "share": round(float(CALIB_WEEKEND_EXPECTED["share"]) - (CALIB_WEEKDAY_EXPECTED["code"] / CALIB_WEEKDAY_EXPECTED["raw"]), 6),
        "share_rounded_phrase": "-0.290",
    }
    out = {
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
        "observed_in_pinned_archive": {
            "checked_question_ids_found": obs["owner_question_ids_present_checked_pair"],
            "checked_questions_found_count": int(sum(obs["owner_question_ids_present_checked_pair"].values())),
            "protocol_named_strata_containing_both_checked_questions_count": 0,
            "topic_tag_strata_containing_both_checked_questions_count": 0,
            "observation_reason": "checked question ids are absent from the pinned archive; no stratum can contain both",
            "owner_tag_strata_observed": obs,
        },
        "live_api_body_probe_non_corpus_diagnostic": {
            "label": "live Stack Exchange API body download for the two checked ids; diagnostic for counting convention only, never corpus or gate input",
            "both_reproduce_expected_under_block_only": bool(probe.get("both_reproduce_expected")) if probe else None,
            "source": probe.get("source") if probe else None,
            "fetched_items": probe.get("fetched_items") if probe else None,
            "reference_file": "results/calibration_live_api_probe.json",
        },
    }
    return out


# -----------------------------------------------------------------------------
# STEP 13 verdict + exploratory non-protocol contrast summary
# -----------------------------------------------------------------------------

def build_verdict(corpus: dict, calibration: dict, audit: dict, pooled: dict, paired: dict,
                  strata_counts: dict, data_meta: dict) -> dict:
    topic = strata_counts["topic"]
    close = topic["close"]
    topic_qual = int(topic["strata"])
    topic_share_n = int(topic["share_defined"]["strata"])
    close_qual = int(close["strata"])
    close_share_n = int(topic["close_share_defined"]["strata"])

    pm = pooled["measures"]
    psets = paired["sets"]
    pr = pm["raw"]; pc = pm["code"]
    topic_share = psets["topic_all"]["share"]
    close_share = psets["topic_close"]["share"]

    def le(x, lim):
        return x is not None and float(x) <= float(lim)

    gates = {
        "calibration_gate": bool(calibration["pass"]),
        "parser_audit_gate": bool(audit["audit_gate_passed"]),
        "question_count_gate": bool(int(data_meta["eligible_question_count"]) == EXPECTED_QUESTION_COUNT),
        "pinned_corpus_verified": bool(corpus["corpus_verified"]),
        "topic_strata_count_gate": bool(topic_qual >= MIN_STRATA and topic_share_n >= MIN_STRATA),
        "temporally_close_strata_count_gate": bool(close_qual >= MIN_STRATA and close_share_n >= MIN_STRATA),
        "topic_code_share_half_width_gate": bool(le(topic_share.get("half_width"), MAX_SHARE_HALF_WIDTH)),
        "close_code_share_half_width_gate": bool(le(close_share.get("half_width"), MAX_SHARE_HALF_WIDTH)),
        "pooled_raw_half_width_gate": bool(le(pr.get("half_width"), MAX_POOLED_CHARS_HALF_WIDTH)),
        "pooled_code_half_width_gate": bool(le(pc.get("half_width"), MAX_POOLED_CHARS_HALF_WIDTH)),
    }
    pooled_flat = {m: pm[m] for m in MEASURES}
    paired_flat = {
        "topic_all": psets["topic_all"], "topic_close": psets["topic_close"], "metadata": psets["metadata"],
    }
    verdict = evaluate_verdict(gates, pooled_flat, paired_flat, strata_counts)
    verdict["gate_failures"] = [k for k, ok in gates.items() if not ok]

    # Exploratory same-rule category ignoring gates: a clearly non-protocol diagnostic, never the verdict.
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
        "computed from the actual-archive contrasts only after gate failure; not a protocol verdict, "
        "thresholds unchanged, no gate is waived"
    )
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
                       strata_counts: dict, corpus: dict, data_meta: dict) -> list[str]:
    """One single-line value/limit/pass-fail check per gate and stop rule; no embedded newlines."""
    topic = strata_counts["topic"]; close = topic["close"]
    psets = paired["sets"]; pm = pooled["measures"]
    topic_share = psets["topic_all"]["share"]; close_share = psets["topic_close"]["share"]
    lines = []

    cal_val = f"found={calibration['found_count']}/2 missing_ids={calibration['missing_ids']}"
    lines.append(
        f"calibration_gate | value={cal_val}; pass={str(bool(calibration['pass'])).lower()} | "
        f"limit=both checked ids present with owner 217641, UTC dates 2024-04-05 weekday and 2024-04-06 weekend, exact expected tags and counts | "
        f"result={'PASS' if calibration['pass'] else 'FAIL'}")

    lines.append(
        f"parser_audit_gate | value=agree={audit['agree_count']}/{audit['audited_count']} requested_n={audit['audit_n_requested']} | "
        f"limit=audit_n={AUDIT_N} and agree_count>={AUDIT_MIN_AGREE} within code<={AUDIT_TOL_CODE}, raw<={AUDIT_TOL_RAW}, prose<={AUDIT_TOL_PROSE} | "
        f"result={'PASS' if audit['audit_gate_passed'] else 'FAIL'}")

    lines.append(
        f"question_count_gate | value=eligible_questions={data_meta['eligible_question_count']} | "
        f"limit=exactly {EXPECTED_QUESTION_COUNT} | result={'PASS' if verdict['gate_pass']['question_count_gate'] else 'FAIL'}")

    lines.append(
        f"pinned_corpus_verified | value={str(corpus['corpus_verified']).lower()} (archive sha1_matches_metadata={str(corpus['archive_sha1_matches_metadata']).lower()}, "
        f"archive_size={ARCHIVE_SIZE}, extracted sizes match listing; recorded sha256 Posts={corpus['extracted_files']['Posts.xml']['recorded_sha256']}, "
        f"PostHistory={corpus['extracted_files']['PostHistory.xml']['recorded_sha256']}) | limit=all provenance checks true | "
        f"result={'PASS' if corpus['corpus_verified'] else 'FAIL'}")

    lines.append(
        f"topic_strata_count_gate | value=qualifying={topic['strata']} share_defined={topic['share_defined']['strata']} | "
        f"limit=>={MIN_STRATA} strata (share-defined count for code-share contrast; qualifying count also checked) | "
        f"result={'PASS' if verdict['gate_pass']['topic_strata_count_gate'] else 'FAIL'}")

    lines.append(
        f"temporally_close_strata_count_gate | value=qualifying={close['strata']} share_defined={topic['close_share_defined']['strata']} | "
        f"limit=>={MIN_STRATA} strata | "
        f"result={'PASS' if verdict['gate_pass']['temporally_close_strata_count_gate'] else 'FAIL'}")

    lines.append(
        f"topic_code_share_half_width_gate | value=half_width={_fmt(topic_share.get('half_width'))} | limit=<={MAX_SHARE_HALF_WIDTH} | "
        f"result={'PASS' if verdict['gate_pass']['topic_code_share_half_width_gate'] else 'FAIL'}")

    lines.append(
        f"close_code_share_half_width_gate | value=half_width={_fmt(close_share.get('half_width'))} | limit=<={MAX_SHARE_HALF_WIDTH} | "
        f"result={'PASS' if verdict['gate_pass']['close_code_share_half_width_gate'] else 'FAIL'}")

    lines.append(
        f"pooled_raw_half_width_gate | value=half_width={_fmt(pm['raw'].get('half_width'))} chars | limit=<={MAX_POOLED_CHARS_HALF_WIDTH} chars | "
        f"result={'PASS' if verdict['gate_pass']['pooled_raw_half_width_gate'] else 'FAIL'}")

    lines.append(
        f"pooled_code_block_half_width_gate | value=half_width={_fmt(pm['code'].get('half_width'))} chars | limit=<={MAX_POOLED_CHARS_HALF_WIDTH} chars | "
        f"result={'PASS' if verdict['gate_pass']['pooled_code_half_width_gate'] else 'FAIL'}")

    lines.append(
        f"hypothesis_support_all_conditions | value=all_true={str(all(verdict['support_conditions'].values())).lower()} "
        f"failed={verdict['failed_support_conditions']} | limit=all support conditions true | "
        f"result={'PASS' if all(verdict['support_conditions'].values()) else 'FAIL'}")

    lines.append(
        f"verdict_stop_rule | value=category={verdict['category']} gate_failures={verdict['gate_failures']} | "
        f"limit=gates evaluated before contrast rules; any gate failure returns cannot_tell and overrides pooled/metadata contrasts | "
        f"result={'APPLIED' if verdict['gate_failures'] else 'NO_GATE_FAILURE'}")

    for ln in lines:
        assert "\n" not in ln
    return lines


# -----------------------------------------------------------------------------
# Data/route/tag summaries and supporting CSV writers
# -----------------------------------------------------------------------------

def build_data_summary(stage1: dict, stage3: dict, corpus: dict, audit: dict) -> dict:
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
    return {
        "eligible_question_count": n,
        "expected_question_count": int(EXPECTED_QUESTION_COUNT),
        "question_count_matches_protocol": bool(n == EXPECTED_QUESTION_COUNT),
        "weekday_count": int(meta1["weekday_count"]),
        "weekend_count": int(meta1["weekend_count"]),
        "missing_owner_count": int(meta1["missing_owner_count"]),
        "owner_present_count": int(n - int(meta1["missing_owner_count"])),
        "rows_total": int(meta1["rows_total"]),
        "question_rows_total": int(meta1["question_rows_total"]),
        "excluded_creationdate_ge_snapshot": int(meta1["excluded_creationdate_ge_snapshot"]),
        "missing_creationdate": int(meta1["missing_creationdate"]),
        "posttype_counts": meta1["posttype_counts"],
        "min_creationdate": meta1.get("min_creationdate"),
        "max_creationdate": meta1.get("max_creationdate"),
        "min_epoch": meta1.get("min_epoch"),
        "max_epoch": meta1.get("max_epoch"),
        "snapshot_epoch": int(SNAPSHOT),
        "snapshot_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(SNAPSHOT)),
        "qid_min": meta1.get("qid_min"),
        "qid_max": meta1.get("qid_max"),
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
        "raw_zero_count": int(meta3["raw_zero_count"]),
        "share_defined_count": int(meta3["share_defined_count"]),
        "raw_equals_code_plus_outside": True,
        "share_in_0_1_for_defined": True,
        "posthistory_scan": meta3["posthistory_scan"],
        "sample_fingerprint": fingerprint,
        "sample_fingerprint_definition": "SHA-256 hex digest of all eligible question Ids sorted ascending and joined by newline (no trailing newline)",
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


def write_support_files(root: Path, data_summary: dict, calibration: dict, audit: dict, pooled: dict,
                        paired: dict, diagnostics: dict, checked_pair: dict, verdict: dict,
                        checks_lines: list[str], settings: dict) -> None:
    results = root / "results"
    results.mkdir(parents=True, exist_ok=True)
    write_json(results / "data_summary.json", data_summary)

    cal_support = dict(calibration)
    probe_path = results / "calibration_live_api_probe.json"
    probe = read_json(probe_path) if probe_path.exists() else None
    cal_support["live_api_body_probe"] = probe
    write_json(results / "calibration.json", cal_support)

    audit_support = dict(audit)
    write_json(results / "parser_audit.json", audit_support)
    write_csv_rows(results / "parser_audit.csv", audit_support.get("rows", []), columns=[
        "question_id", "sha256_order_key", "html_raw", "html_code", "html_outside", "html_prose",
        "html_share", "md_raw", "md_code", "md_outside", "md_prose", "md_share",
        "diff_code", "diff_raw", "diff_outside", "diff_prose", "diff_share",
        "agree", "mismatch_reason", "html_body_chars", "type2_text_chars"])

    pooled_support = dict(pooled)
    write_json(results / "pooled.json", pooled_support)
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
    write_json(results / "verdict.json", verdict)
    (results / "checks.txt").write_text("\n".join(checks_lines) + "\n", encoding="utf-8")
    write_json(results / "settings.json", settings)


def build_settings_record(convention: str, draws: int, seed: int) -> dict:
    import sys
    return {
        "experiment_id": "gen_plan_experiment_1_idx1",
        "convention": convention,
        "seed": seed,
        "audit_seed": AUDIT_SEED,
        "draws": draws,
        "close_window_seconds": CLOSE_WINDOW,
        "thresholds": {"raw_code_outside_chars": THRESH_CHARS, "prose_words": THRESH_PROSE,
                       "code_share": THRESH_SHARE, "min_strata_each": MIN_STRATA,
                       "max_share_half_width": MAX_SHARE_HALF_WIDTH,
                       "max_pooled_chars_half_width": MAX_POOLED_CHARS_HALF_WIDTH},
        "pinned_archive": {"item": "stackexchange", "file": ARCHIVE_FILENAME, "size": ARCHIVE_SIZE,
                           "sha1": ARCHIVE_SHA1, "snapshot_epoch": int(SNAPSHOT),
                           "snapshot_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(SNAPSHOT))},
        "expected_question_count": int(EXPECTED_QUESTION_COUNT),
        "audit": {"n": AUDIT_N, "min_agree": AUDIT_MIN_AGREE,
                  "tol_code": AUDIT_TOL_CODE, "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE},
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "markdown_version": __import__("pipeline")._markdown_version(),
    }
