#!/usr/bin/env python3
"""Dataset example block for exp_gen_sol_out.json (schema: datasets[*].examples[*] input/output strings
plus optional metadata_* / predict_* keys only; predict_* values must be strings)."""
from __future__ import annotations

import json
import time

import numpy as np

from config import (
    AUDIT_MIN_AGREE, AUDIT_N, AUDIT_TOL_CODE, AUDIT_TOL_PROSE, AUDIT_TOL_RAW, CALIB_IDS,
    CALIB_OWNER, DRAWS, EXPECTED_QUESTION_COUNT, RELEASES, ROUTE_NAMES, SEED, tag_is_metadata,
)

RESEARCH_QUESTION_TEXT = "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."


def _bool_s(x) -> str:
    return "true" if bool(x) else "false"


def _num_s(x) -> str:
    if x is None:
        return "null"
    if isinstance(x, bool):
        return _bool_s(x)
    if isinstance(x, float):
        return repr(float(x))
    return str(int(x))


def _share_s(x) -> str:
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "null"
    return repr(float(x))


def _summary_example(verdict: dict, sweep_summary: dict, data_summary: dict, prose_summary: str,
                     audit: dict, cal: dict) -> dict:
    gate_pass = verdict.get("gate_pass", {})
    exp_category = verdict.get("exploratory_nonprotocol_category")
    qualifying = sweep_summary.get("qualifying_release")
    role = data_summary.get("slice_role")
    ex = {
        "input": RESEARCH_QUESTION_TEXT,
        "output": prose_summary,
        "predict_protocol_verdict": str(verdict.get("category")),
        "predict_nonprotocol_exploratory_category_if_gates_ignored": str(exp_category),
        "predict_count_gate": _bool_s(gate_pass.get("count_gate", False)),
        "predict_calibration_gate": _bool_s(gate_pass.get("calibration_gate", False)),
        "predict_parser_audit_gate": _bool_s(gate_pass.get("parser_audit_gate", False)),
        "predict_strata_count_gate": _bool_s(gate_pass.get("strata_count_gate", False)),
        "predict_paired_interval_gate": _bool_s(gate_pass.get("paired_interval_gate", False)),
        "predict_qualifying_release": str(qualifying) if qualifying else "none",
        "predict_analyzed_slice_role": "formal" if role == "formal_candidate" else "exploratory",
        "predict_sweep_gate_conjunction_answer": str(sweep_summary.get("gate_conjunction_answer")),
        "metadata_eligible_question_count": int(data_summary.get("eligible_question_count", 0)),
        "metadata_expected_question_count": int(EXPECTED_QUESTION_COUNT),
        "metadata_delta_vs_expected": int(data_summary.get("delta_vs_expected", 0)),
        "metadata_analyzed_slice_item": str(data_summary.get("slice_item")),
        "metadata_slice_role": str(role),
        "metadata_sweep_releases_requested": int(sweep_summary.get("n_releases_requested", 0)),
        "metadata_sweep_releases_checked": int(sweep_summary.get("n_releases_checked", 0)),
        "metadata_sweep_archives_verified": int(sweep_summary.get("n_archives_verified", 0)),
        "metadata_sweep_complete": bool(sweep_summary.get("sweep_complete", False)),
        "metadata_qualifying_release": str(qualifying) if qualifying else "none",
        "metadata_calibration_found_count": int(cal.get("found_count", 0)),
        "metadata_calibration_pass": bool(cal.get("pass", False)),
        "metadata_parser_audit_agree_count": int(audit.get("agree_count", 0)),
        "metadata_parser_audit_audited_count": int(audit.get("audited_count", 0)),
        "metadata_parser_audit_gate_passed": bool(audit.get("audit_gate_passed", False)),
        "metadata_sample_fingerprint": str(data_summary.get("sample_fingerprint")),
        "metadata_sample_fingerprint_definition": str(data_summary.get("sample_fingerprint_definition")),
        "metadata_audit_ids_fingerprint": str(audit.get("audit_ids_fingerprint")),
        "metadata_seed": int(SEED),
        "metadata_draws": int(DRAWS),
        "metadata_audit_n": int(AUDIT_N),
        "metadata_formal_origin": "gate-first stop rule; exploratory category never changes the formal verdict",
    }
    return ex


def _release_example(r: dict) -> dict:
    item = r["requested_item"]
    av = r.get("archive_verification") or {}
    c = r.get("counts") or {}
    cal = r.get("calibration") or {}
    au = r.get("audit_summary") or {}
    status = r.get("status")
    routes = {k: ((cal.get("observed") or {}).get(k) or {}).get("route")
              for k in (str(CALIB_IDS[0]), str(CALIB_IDS[1]))}
    payload = {
        "item": item,
        "resolved_item": r.get("resolved_item"),
        "archive_size": av.get("size"),
        "archive_sha1": av.get("sha1"),
        "archive_mtime_epoch": av.get("mtime_epoch"),
        "archive_mtime_utc": av.get("mtime_utc"),
        "published_after_cutoff": av.get("published_after_cutoff"),
        "download_verified": av.get("download_verified"),
        "download_sha256": av.get("download_sha256"),
        "download_sha1_matches_metadata": av.get("download_sha1_matches_metadata"),
        "head_content_length_matches": av.get("head_content_length_matches"),
        "head_last_modified_matches": av.get("head_last_modified_matches"),
        "extraction_verified": av.get("extraction_verified"),
        "posts_size_extracted": av.get("posts_size_extracted"),
        "posthistory_size_extracted": av.get("posthistory_size_extracted"),
        "posts_sha256": av.get("posts_sha256"),
        "posthistory_sha256": av.get("posthistory_sha256"),
        "q_all": c.get("q_all"),
        "eligible_question_count": c.get("eligible_question_count"),
        "delta_vs_expected": c.get("delta_vs_expected"),
        "postcutoff_question_count": c.get("postcutoff_question_count"),
        "missing_creationdate": c.get("missing_creationdate"),
        "epoch_eq_cutoff_count": c.get("epoch_eq_cutoff_count"),
        "q_last7_before_cutoff": c.get("q_last7_before_cutoff"),
        "q_first7_after_cutoff": c.get("q_first7_after_cutoff"),
        "artificial_rows_seen": c.get("artificial_rows_seen"),
        "artificial_ids_seen": c.get("artificial_ids_seen"),
        "weekday_count": c.get("weekday_count"),
        "weekend_count": c.get("weekend_count"),
        "missing_owner_count": c.get("missing_owner_count"),
        "raw_zero_count": c.get("raw_zero_count"),
        "distinct_tags": c.get("distinct_tags"),
        "min_epoch": c.get("min_epoch"),
        "max_epoch": c.get("max_epoch"),
        "calibration_found_count": cal.get("found_count"),
        "calibration_pass": cal.get("pass"),
        "calibration_routes": routes,
        "calibration_mismatch_details": cal.get("mismatch_details"),
        "audit_run": bool(au),
        "audit_agree_count": au.get("agree_count") if au else None,
        "audit_audited_count": au.get("audited_count") if au else None,
        "audit_gate_passed": au.get("audit_gate_passed") if au else None,
        "audit_ids_fingerprint": au.get("audit_ids_fingerprint") if au else None,
        "status": status,
        "qualifying": status == "qualified_and_analyzed",
        "analyzed": status in ("qualified_and_analyzed", "exploratory_fallback_analyzed"),
        "near_candidate_failure_reason": r.get("near_candidate_failure_reason"),
    }
    input_s = (
        f"Official Ask Ubuntu data-dump release {item} (archive mtime {av.get('mtime_utc')}, size {av.get('size')} bytes, "
        f"sha1 {av.get('sha1')}): verify Internet Archive metadata/download/extraction, count eligible questions "
        f"(PostTypeId=1, CreationDate<1712475834, excluding artificial ids 1000000001 and 1000000010), evaluate both "
        f"calibration questions, run the parser audit only on an eligible-count candidate or the latest fallback, and "
        f"report the release status and gate conjunction outcome."
    )
    output_s = json.dumps(payload, ensure_ascii=False, sort_keys=False)
    audit_gate = au.get("audit_gate_passed") if au else None
    ex = {
        "input": input_s,
        "output": output_s,
        "predict_release_status": str(status),
        "predict_eligible_count": _num_s(c.get("eligible_question_count")),
        "predict_count_gate": _bool_s(c.get("eligible_question_count") == EXPECTED_QUESTION_COUNT),
        "predict_calibration_gate": _bool_s(cal.get("pass")),
        "predict_parser_audit_gate": _bool_s(audit_gate) if au else "not_run",
        "predict_qualifying": _bool_s(status == "qualified_and_analyzed"),
        "predict_analyzed": _bool_s(status in ("qualified_and_analyzed", "exploratory_fallback_analyzed")),
        "metadata_release_item": str(item),
        "metadata_resolved_item": str(r.get("resolved_item")),
        "metadata_release_mtime_utc": str(av.get("mtime_utc")),
        "metadata_archive_size": str(av.get("size")),
        "metadata_archive_sha1": str(av.get("sha1")),
        "metadata_download_verified": _bool_s(av.get("download_verified")),
        "metadata_extraction_verified": _bool_s(av.get("extraction_verified")),
        "metadata_calibration_pass": _bool_s(cal.get("pass")),
        "metadata_audit_run": _bool_s(bool(au)),
        "metadata_audit_agree_count": _num_s(au.get("agree_count")) if au else "null",
        "metadata_audit_audited_count": _num_s(au.get("audited_count")) if au else "null",
        "metadata_sweep_position": str(r.get("_sweep_position", "")),
        "metadata_output_rule": "status is the per-release sweep classification; formal verdict is assembled only after the full sweep",
    }
    return ex


def _topic_tags_str(vocab, tag_ids, offs, i) -> str:
    lo = int(offs[i]); hi = int(offs[i + 1])
    return "|".join(str(vocab[int(t)]) for t in tag_ids[lo:hi].tolist())


def _question_example(i: int, item: str, stage1: dict, stage3: dict, selected_counts: dict) -> dict:
    a1 = stage1["arrays"]; a3 = stage3["arrays"]; vocab = stage1["vocab"]
    qid = int(a1["qids"][i])
    ts = int(a1["ts"][i])
    wk = bool(a1["is_weekend"][i])
    owner = int(a1["owner"][i])
    tags = _topic_tags_str(vocab, a1["tag_ids"], a1["tag_offsets"], i)
    raw = int(a3["raw"][i]); code = int(a3["code"][i]); outside = int(a3["outside"][i])
    prose = int(a3["prose"][i])
    share = float(a3["share"][i]) if np.isfinite(float(a3["share"][i])) else None
    route = ROUTE_NAMES.get(int(a3["route"][i]), str(int(a3["route"][i])))
    day = "weekend" if wk else "weekday"
    utc_date = time.strftime("%Y-%m-%d", time.gmtime(ts))
    measure_obj = {
        "raw_characters": raw,
        "code_block_characters": code,
        "outside_code_characters": outside,
        "prose_words": prose,
        "code_share": share,
    }
    input_s = (
        f"Ask Ubuntu question Id {qid} ({day} UTC date {utc_date}, owner {owner}, tags {tags}): "
        f"report the as-posted block_only raw, code-block, outside-code, prose-word and code-share measures."
    )
    ex = {
        "input": input_s,
        "output": json.dumps(measure_obj, ensure_ascii=False),
        "predict_raw_characters": str(raw),
        "predict_code_block_characters": str(code),
        "predict_outside_code_characters": str(outside),
        "predict_prose_words": str(prose),
        "predict_code_share": _share_s(share),
        "metadata_question_id": str(qid),
        "metadata_owner_user_id": str(owner),
        "metadata_weekday_or_weekend": day,
        "metadata_utc_date": utc_date,
        "metadata_utc_epoch": str(ts),
        "metadata_tags": tags,
        "metadata_tag_class_counts": (
            f"topic={sum(1 for t in tags.split('|') if t and not tag_is_metadata(t))};"
            f"metadata={sum(1 for t in tags.split('|') if t and tag_is_metadata(t))}"
        ),
        "metadata_route": route,
        "metadata_measure_convention": "block_only",
        "metadata_has_type2": _bool_s(bool(a3["has_type2"][i])),
        "metadata_has_body_edit": _bool_s(bool(a3["has_edit"][i])),
        "metadata_n_type2_rows": str(int(a3["n_type2"][i])),
        "metadata_type2_lowest_id": str(int(a3["type2_lowest_id"][i])),
        "metadata_source": f"stackexchange official releases sweep; analyzed slice {item}; arrays read directly from checkpoints",
        "metadata_seed": str(SEED),
        "metadata_selection_rule": (
            "25 weekday and 25 weekend eligible questions picked at evenly spaced positions after sorting "
            "the analyzed slice by question Id ascending; weekday and weekend picks separately"
        ),
    }
    return ex


def _pick25(indices_sorted: np.ndarray, k: int = 25) -> list[int]:
    n = int(indices_sorted.shape[0])
    if n == 0:
        return []
    if n <= k:
        return [int(v) for v in indices_sorted.tolist()]
    pos = np.linspace(0, n - 1, k)
    ints = [int(np.floor(p + 0.5)) for p in pos.tolist()]
    # guarantee distinct, strictly increasing selection within range
    out = []
    last = -1
    for j, v in enumerate(ints):
        v = max(v, last + 1)
        rem = k - j - 1
        v = min(v, n - 1 - rem)
        out.append(v)
        last = v
    return [int(indices_sorted[v]) for v in out]


def select_question_indices(stage1: dict, k_each: int = 25) -> tuple[list[int], dict]:
    qids = stage1["arrays"]["qids"]
    wk = stage1["arrays"]["is_weekend"].astype(bool)
    order = np.argsort(qids, kind="stable")
    wd = order[~wk[order]]
    we = order[wk[order]]
    wd_pick = _pick25(wd, k_each)
    we_pick = _pick25(we, k_each)
    # Interleave weekday/weekend by question Id so the example list shows both days in order.
    combined = sorted(wd_pick + we_pick, key=lambda i: int(qids[i]))
    counts = {"weekday": sum(1 for i in wd_pick), "weekend": sum(1 for i in we_pick),
              "weekday_available": int(wd.shape[0]), "weekend_available": int(we.shape[0]),
              "selection_rule": "25 weekday + 25 weekend at evenly spaced positions after sorting by question Id ascending"}
    return combined, counts


def build_dataset_block(*, analyzed_item: str, stage1: dict, stage3: dict, verdict: dict,
                        sweep_summary: dict, data_summary: dict, prose_summary: str, audit: dict,
                        cal: dict, release_rows: list[dict], k_each: int = 25) -> tuple[list[dict], dict]:
    """Return (datasets list, selection metadata)."""
    ordered = sorted(release_rows, key=lambda r: RELEASES.index(r["requested_item"]) if r.get("requested_item") in RELEASES else 999)
    n = int(data_summary.get("eligible_question_count", 0))
    role_word = "formal protocol analysis" if data_summary.get("slice_role") == "formal_candidate" else "exploratory nonprotocol contrasts"
    dataset_name = (
        f"stackexchange Ask Ubuntu official data-dump releases stackexchange_20240630_revised..stackexchange_20260930 "
        f"(10 releases swept; analyzed slice {analyzed_item}, {n} eligible questions, {role_word})"
    )
    examples: list[dict] = [_summary_example(verdict, sweep_summary, data_summary, prose_summary, audit, cal)]
    for pos, r in enumerate(ordered, start=1):
        rr = dict(r); rr["_sweep_position"] = pos
        examples.append(_release_example(rr))
    indices, sel_counts = select_question_indices(stage1, k_each)
    for i in indices:
        examples.append(_question_example(i, analyzed_item, stage1, stage3, sel_counts))
    sel_meta = {
        "k_each_requested": k_each,
        "weekday_selected": sel_counts["weekday"],
        "weekend_selected": sel_counts["weekend"],
        "weekday_available": sel_counts["weekday_available"],
        "weekend_available": sel_counts["weekend_available"],
        "question_example_indices": [int(i) for i in indices],
        "question_example_ids": [int(stage1["arrays"]["qids"][i]) for i in indices],
        "selection_rule": sel_counts["selection_rule"],
        "n_release_examples": len(ordered),
        "n_examples_total": len(examples),
        "example_layout": "1 study-summary example + 10 per-release sweep examples + 50 question-level measurement examples (25 weekday, 25 weekend)",
    }
    return [{"dataset": dataset_name, "examples": examples}], sel_meta
