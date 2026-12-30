#!/usr/bin/env python3
"""Per-release sweep step for one official Ask Ubuntu dump.

Statuses written to results/releases/<item>.json:
  count_only_complete                    eligible != 408150, not latest fallback
  near_candidate_failure_calibration     eligible == 408150, calibration failed, not analyzed
  near_candidate_failure_audit           eligible == 408150, calibration passed, audit failed, not analyzed
  qualifying_but_prior_analyzed          count candidate passes gates after an earlier qualifying release
  qualified_and_analyzed                 eligible == 408150 + calibration + audit pass; formal analysis
  exploratory_fallback_analyzed          latest release analyzed after no earlier qualifying release
  unavailable                            archive metadata/download/extraction could not be verified

Deep processing (PostHistory join, routing/render, parser audit, pooled/strata/paired contrasts)
runs only for an eligible==408150 candidate, or for the latest release when no earlier release
qualified. Count-only releases run the fast calibration-only PostHistory pass.

Usage: uv run src/release_sweep.py <item> [--prior-qualified 0|1] [--draws 10000]
       [--seed 20261229] [--audit-n 200] [--workers 2] [--force]
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from loguru import logger

from config import (
    ARTIFICIAL_IDS, AUDIT_N, AUDIT_SEED, CALIB_IDS, CUTOFF, DRAWS, EXPECTED_QUESTION_COUNT,
    LATEST_RELEASE, RELEASES, RESULTS, ROOT, SEED,
)
from download_release import download_item, record_path
from extract_release import (
    archive_path, canonical_paths, extract_dir, extract_item, read_record,
)
from scan import (
    body_edit_types_from_calibration_pass, body_edit_types_from_diagnostics,
    scan_posthistory_calibration, scan_posthistory_full, scan_posts_release,
)
from calib import (
    calibration_infos_from_calibration_pass, calibration_infos_from_full_scan,
    evaluate_calibration, evaluate_calibration_from_data,
)
from audit import compute_parser_audit, save_parser_audit, write_csv_rows
from pipeline import (
    STAGE1_ARRAY_KEYS, assert_stage_invariants, build_stage3_from_scan, jsonable,
    load_stage1_checkpoint, load_stage3_checkpoint, read_json, save_stage1_checkpoint,
    save_stage3_checkpoint, write_json,
)
from report import (
    build_checked_pair, build_data_summary, build_settings_record, build_verdict,
    combined_data, write_analysis_support_files,
)
from stats_stages import compute_diagnostics, run_paired, run_pooled, run_strata

CONVENTION = "block_only"
FINAL_STATUSES = {
    "count_only_complete", "near_candidate_failure_calibration", "near_candidate_failure_audit",
    "qualifying_but_prior_analyzed", "qualified_and_analyzed", "exploratory_fallback_analyzed",
}
OWNERSHIP_RESULTS = RESULTS
OWNERSHIP_RELEASES = RESULTS / "releases"
OWNERSHIP_ARTIFACTS = RESULTS / "release_artifacts"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def release_path(item: str) -> Path:
    return OWNERSHIP_RELEASES / f"{item}.json"


def archive_ver_block(rec: dict) -> dict:
    dl = rec.get("download") or {}
    ex = rec.get("extraction") or {}
    head = dl.get("head") or {}
    return {
        "metadata_found": bool(rec.get("metadata_found")),
        "metadata_fields_ok": bool(rec.get("metadata_fields_ok")),
        "published_after_cutoff": bool(rec.get("published_after_cutoff")),
        "metadata_mtime_after_cutoff_ok": rec.get("metadata_mtime_after_cutoff_ok"),
        "metadata_url": rec.get("metadata_url"),
        "metadata_status": rec.get("metadata_status"),
        "resolved_item": rec.get("resolved_item"),
        "tried_items": rec.get("tried_items"),
        "file_name": rec.get("file_name"),
        "size": rec.get("size"),
        "sha1": rec.get("sha1"),
        "mtime_raw": rec.get("mtime_raw"),
        "mtime_epoch": rec.get("mtime_epoch"),
        "mtime_utc": rec.get("mtime_utc"),
        "download_verified": dl.get("verified"),
        "download_failed": bool(rec.get("verification_failed")),
        "download_failure_reason": rec.get("failure_reason"),
        "download_size": dl.get("downloaded_size"),
        "download_sha256": dl.get("downloaded_sha256"),
        "download_sha1": dl.get("downloaded_sha1"),
        "download_sha1_matches_metadata": dl.get("sha1_matches_metadata"),
        "download_size_matches_metadata": dl.get("size_matches_metadata"),
        "download_chunks_total": dl.get("chunks_total"),
        "download_chunks_done": dl.get("chunks_done"),
        "download_bytes_transferred": dl.get("bytes_transferred"),
        "download_elapsed_s": dl.get("download_elapsed_s"),
        "download_workers": dl.get("workers"),
        "download_cycles": dl.get("cycles"),
        "download_hash_elapsed_s": dl.get("hash_elapsed_s"),
        "head_status": head.get("status"),
        "head_final_url": head.get("final_url"),
        "head_content_length_header": head.get("content_length_header"),
        "head_content_length_matches": head.get("content_length_matches"),
        "head_last_modified_header": head.get("last_modified_header"),
        "head_last_modified_epoch": head.get("last_modified_epoch"),
        "head_last_modified_matches": head.get("last_modified_matches"),
        "head_error": head.get("error"),
        "extraction_verified": ex.get("extraction_verified"),
        "extraction_error": ex.get("error"),
        "members_count": ex.get("members_count"),
        "member_names": ex.get("member_names"),
        "posts_member_name": ex.get("posts_member_name"),
        "posthistory_member_name": ex.get("posthistory_member_name"),
        "posts_size_uncompressed": ex.get("posts_size_uncompressed"),
        "posthistory_size_uncompressed": ex.get("posthistory_size_uncompressed"),
        "posts_size_extracted": ex.get("posts_size_extracted"),
        "posthistory_size_extracted": ex.get("posthistory_size_extracted"),
        "posts_sha256": ex.get("posts_sha256"),
        "posthistory_sha256": ex.get("posthistory_sha256"),
        "sizes_match_listing": ex.get("sizes_match_listing"),
        "archive_sha256_recorded_before_deletion": rec.get("archive_sha256_recorded_before_deletion"),
        "archive_deleted_after_extraction": rec.get("archive_deleted_after_extraction"),
        "extraction_elapsed_s": ex.get("list_and_extract_elapsed_s"),
        "extraction_hash_elapsed_s": ex.get("hashes_elapsed_s"),
    }


def counts_block(meta: dict) -> dict:
    return {
        "rows_total": int(meta.get("rows_total", 0)),
        "posttype_counts": meta.get("posttype_counts", {}),
        "q_all": int(meta.get("q_all", 0)),
        "question_rows_total": int(meta.get("question_rows_total", meta.get("q_all", 0))),
        "eligible_question_count": int(meta.get("eligible_question_count", 0)),
        "delta_vs_expected": int(meta.get("delta_vs_expected", meta.get("eligible_question_count", 0) - EXPECTED_QUESTION_COUNT)),
        "postcutoff_question_count": int(meta.get("postcutoff_question_count", 0)),
        "missing_creationdate": int(meta.get("missing_creationdate", 0)),
        "epoch_eq_cutoff_count": int(meta.get("epoch_eq_cutoff_count", 0)),
        "cutoff": int(meta.get("cutoff", CUTOFF)),
        "cutoff_utc": meta.get("cutoff_utc"),
        "boundary_window_seconds": int(meta.get("boundary_window_seconds", 7 * 86400)),
        "q_last7_before_cutoff": int(meta.get("q_last7_before_cutoff", 0)),
        "q_first7_after_cutoff": int(meta.get("q_first7_after_cutoff", 0)),
        "weekday_count": int(meta.get("weekday_count", 0)),
        "weekend_count": int(meta.get("weekend_count", 0)),
        "missing_owner_count": int(meta.get("missing_owner_count", 0)),
        "raw_zero_count": int(meta.get("raw_zero_count", 0)),
        "distinct_tags": int(meta.get("distinct_tags", 0)),
        "tag_incidence_total": int(meta.get("tag_incidence_total", 0)),
        "empty_tag_questions": int(meta.get("empty_tag_questions", 0)),
        "tag_format_counts": meta.get("tag_format_counts", {}),
        "min_epoch": meta.get("min_epoch"),
        "max_epoch": meta.get("max_epoch"),
        "min_creationdate": meta.get("min_creationdate"),
        "max_creationdate": meta.get("max_creationdate"),
        "qid_min": meta.get("qid_min"),
        "qid_max": meta.get("qid_max"),
        "postcutoff_min_epoch": meta.get("postcutoff_min_epoch"),
        "postcutoff_max_epoch": meta.get("postcutoff_max_epoch"),
        "artificial_rows_seen": int(meta.get("artificial_rows_seen", 0)),
        "artificial_question_rows_seen": int(meta.get("artificial_question_rows_seen", 0)),
        "artificial_ids_seen": meta.get("artificial_ids_seen", []),
        "scan_elapsed_s": meta.get("elapsed_s"),
    }


def _extraction_files_valid(item: str, rec: dict) -> bool:
    ex = rec.get("extraction") or {}
    if ex.get("extraction_verified") is not True:
        return False
    posts, ph = canonical_paths(item)
    if not posts.exists() or not ph.exists():
        return False
    return (posts.stat().st_size == ex.get("posts_size_extracted")
            and ph.stat().st_size == ex.get("posthistory_size_extracted"))


def ensure_extracted(item: str) -> dict:
    """Return an archive record whose download and two-member extraction are verified and present."""
    rec = None
    if record_path(item).exists():
        rec = read_record(item)
    if rec is None:
        rec = download_item(item)
    if not rec.get("metadata_found") or not rec.get("metadata_fields_ok") or not rec.get("published_after_cutoff"):
        raise RuntimeError(f"{item}: metadata not usable for download (found={rec.get('metadata_found')}, fields={rec.get('metadata_fields_ok')}, after_cutoff={rec.get('published_after_cutoff')})")
    if _extraction_files_valid(item, rec):
        return rec
    dl = rec.get("download") or {}
    ap = archive_path(item)
    have_verified_archive = (dl.get("verified") is True and rec.get("verification_failed") is not True
                             and ap.exists() and ap.stat().st_size == int(rec.get("size") or -1))
    if not have_verified_archive:
        rec = download_item(item)
        # download_item already persisted the full record; use its return value directly
    if rec.get("download", {}).get("verified") is not True:
        raise RuntimeError(f"{item}: archive download verification failed: {rec.get('failure_reason')}")
    rec = extract_item(item)
    if not _extraction_files_valid(item, rec):
        raise RuntimeError(f"{item}: extraction verification did not produce the two canonical XML files")
    return rec


def _clean_xml(item: str) -> dict:
    posts, ph = canonical_paths(item)
    deleted = []
    bytes_deleted = 0
    for p in (posts, ph):
        if p.exists():
            size = p.stat().st_size
            p.unlink()
            bytes_deleted += size
            deleted.append({"name": p.name, "bytes": int(size)})
    d = extract_dir(item)
    dir_removed = False
    if d.exists():
        try:
            d.rmdir()
            dir_removed = True
        except OSError as exc:
            logger.warning("Extracted directory for {} not empty; leaving {} ({})", item, d, exc)
    return {"files_deleted": deleted, "bytes_deleted": int(bytes_deleted), "dir_removed": dir_removed}


def _save_release_result(result: dict, cleanup: dict) -> None:
    OWNERSHIP_RELEASES.mkdir(parents=True, exist_ok=True)
    tmp = result.copy()
    tmp["xml_cleanup"] = cleanup
    write_json(release_path(result["requested_item"]), tmp)


def _audit_summary(item: str, audit: dict) -> dict:
    rel_json = f"results/release_artifacts/{item}/parser_audit.json"
    rel_csv = f"results/release_artifacts/{item}/parser_audit.csv"
    return {
        "artifact_json": rel_json, "artifact_csv": rel_csv,
        "convention": audit.get("convention"),
        "seed": audit.get("seed"),
        "audit_n_requested": audit.get("audit_n_requested"),
        "audited_count": audit.get("audited_count"),
        "agree_count": audit.get("agree_count"),
        "agree_fraction": audit.get("agree_fraction"),
        "min_agree_required": audit.get("min_agree_required"),
        "audit_gate_passed": audit.get("audit_gate_passed"),
        "tolerances": audit.get("tolerances"),
        "audit_order_rule": audit.get("audit_order_rule"),
        "audit_ids_generated": audit.get("audit_ids_generated"),
        "audit_ids_fingerprint": audit.get("audit_ids_fingerprint"),
        "audit_text_source": audit.get("audit_text_source"),
        "posts_source": audit.get("posts_source"),
        "missing_posts_ids": audit.get("missing_posts_ids"),
        "type2_text_missing_ids": audit.get("type2_text_missing_ids"),
        "mismatch_ids": audit.get("mismatch_ids"),
        "mismatch_count": len(audit.get("mismatches") or []),
        "mismatches": audit.get("mismatches") or [],
        "elapsed_s": audit.get("elapsed_s"),
    }


def _audit_failure_reason(cal: dict, audit: dict, audit_n: int) -> str:
    return (f"parser audit gate failed: agree={audit.get('agree_count')}/{audit.get('audited_count')} "
            f"(requested n={audit.get('audit_n_requested')}, protocol n={AUDIT_N}); "
            f"need exactly {AUDIT_N} sampled and agree>={audit.get('min_agree_required')}")


def _cal_failure_reason(cal: dict) -> str:
    return (f"calibration gate failed: found={cal.get('found_count')}/2 pass={cal.get('pass')} "
            f"details={cal.get('mismatch_details')}")


def _verify_calibration_early_vs_final(cal_early: dict | None, cal_data: dict) -> bool | None:
    if cal_early is None:
        return None
    if bool(cal_early.get("pass")) != bool(cal_data.get("pass")):
        raise RuntimeError(f"early calibration pass {cal_early.get('pass')} != final data calibration pass {cal_data.get('pass')}")
    for cid in (str(c) for c in CALIB_IDS):
        e = (cal_early.get("observed") or {}).get(cid) or {}
        d = (cal_data.get("observed") or {}).get(cid) or {}
        if (e.get("found") and d.get("found")):
            eo = e.get("observed") or {}
            do = d.get("observed") or {}
            for k in ("raw", "code", "outside", "prose"):
                if eo.get(k) != do.get(k):
                    raise RuntimeError(f"calibration {cid} early/final mismatch on {k}: {eo.get(k)} vs {do.get(k)}")
    return True


def analyze_slice(item: str, role: str, stage1: dict, stage3: dict, rec: dict, cal_data: dict,
                  audit: dict, draws: int, seed: int, audit_n: int, workers: int,
                  force: bool = False) -> dict:
    """Pooled + strata + paired + diagnostics + support files for the one analyzed slice."""
    t0 = time.time()
    sha1 = rec.get("sha1")
    vocab = stage1["vocab"]
    data = combined_data(stage1, stage3)
    pooled = run_pooled(ROOT, data, CONVENTION, item, sha1, draws=draws, seed=seed,
                        force=force, workers=workers)
    strata = run_strata(data, vocab, CONVENTION, item, sha1)
    paired = run_paired(ROOT, strata, CONVENTION, item, sha1, draws=draws, seed=seed,
                        force=force, workers=workers)
    strata_counts = strata["counts"]
    diagnostics = compute_diagnostics(strata, pooled, data, vocab)
    checked_pair = build_checked_pair(data, vocab)
    data_summary = build_data_summary(stage1, stage3, rec, audit, item, role)
    verdict = build_verdict(rec, cal_data, audit, pooled, paired, strata_counts, data_summary, item, role)
    write_analysis_support_files(ROOT, calibration=cal_data, audit=audit, pooled=pooled,
                                 paired=paired, diagnostics=diagnostics, checked_pair=checked_pair,
                                 data_summary=data_summary, strata=strata, stage1=stage1, stage3=stage3)
    write_json(RESULTS / "verdict.json", verdict)
    settings = build_settings_record(CONVENTION, draws, seed, audit_n)
    write_json(RESULTS / "settings.json", settings)
    verdict_summary = {
        "category": verdict["category"],
        "gate_pass": verdict["gate_pass"],
        "gate_failures": verdict["gate_failures"],
        "gate_values": verdict["gate_values"],
        "exploratory_nonprotocol_category": verdict["exploratory_nonprotocol_category"],
        "slice_role": role,
        "formal_scope": verdict["formal_scope"],
        "any_decided_contrast": verdict["any_decided_contrast"],
        "decisive_against": verdict["decisive_against"],
        "failed_support_conditions": verdict["failed_support_conditions"],
        "analysis_elapsed_s": round(time.time() - t0, 2),
    }
    logger.info("ANALYZED {} role={} verdict={} gates={} failures={} exploratory_if_ignored={} elapsed={:.1f}s",
                item, role, verdict["category"], verdict["gate_pass"], verdict["gate_failures"],
                verdict["exploratory_nonprotocol_category"], time.time() - t0)
    return verdict_summary


def process_release(item: str, prior_qualified: bool, draws: int = DRAWS, seed: int = SEED,
                    audit_n: int = AUDIT_N, workers: int = 2, *, force: bool = False) -> dict:
    rp = release_path(item)
    if not force and rp.exists():
        prev = read_json(rp)
        if prev.get("status") in FINAL_STATUSES:
            logger.info("Release {} already final ({}) -> skipping", item, prev.get("status"))
            return prev

    t_start = time.time()
    logger.info("=== RELEASE SWEEP {} (prior_qualified={} draws={} seed={} audit_n={} workers={}) ===",
                item, prior_qualified, draws, seed, audit_n, workers)
    rec = ensure_extracted(item)
    sha1 = rec.get("sha1")
    posts, ph = canonical_paths(item)
    n = None
    counts = None
    stage1 = load_stage1_checkpoint(item, sha1, CONVENTION)
    stage1_loaded = stage1 is not None
    scan = None
    if stage1 is not None:
        meta1 = stage1["meta"]
        n = int(meta1.get("eligible_question_count"))
        counts = counts_block(meta1)
        logger.info("Loaded stage1 checkpoint for {}: eligible={}", item, n)
    else:
        t_scan = time.time()
        scan = scan_posts_release(str(posts), CONVENTION, CUTOFF, set(CALIB_IDS), frozenset(ARTIFICIAL_IDS))
        n = int(scan["meta"]["eligible_question_count"])
        counts = counts_block(scan["meta"])
        logger.info("Posts scan for {}: eligible={} q_all={} postcutoff={} missing_date={} "
                    "weekday={} weekend={} elapsed={:.1f}s",
                    item, n, counts["q_all"], counts["postcutoff_question_count"],
                    counts["missing_creationdate"], counts["weekday_count"], counts["weekend_count"],
                    time.time() - t_scan)

    count_ok = bool(n == EXPECTED_QUESTION_COUNT)
    latest = item == LATEST_RELEASE
    deep = bool(count_ok or (latest and not prior_qualified))

    base = {
        "requested_item": item,
        "resolved_item": rec.get("resolved_item"),
        "processed_at_utc": utc_now(),
        "archive_verification": archive_ver_block(rec),
        "counts": counts,
        "convention": CONVENTION,
        "draws": draws,
        "seed": seed,
        "audit_n": audit_n,
        "expected_question_count": EXPECTED_QUESTION_COUNT,
        "count_gate_pass": count_ok,
    }

    if not deep:
        t_ph = time.time()
        phscan = scan_posthistory_calibration(str(ph), stage1["arrays"]["qids"] if stage1 is not None else scan["qids"],
                                              CALIB_IDS)
        body_types, edit_diag = body_edit_types_from_calibration_pass(phscan)
        infos = calibration_infos_from_calibration_pass(phscan, body_types)
        cal = evaluate_calibration(stage1["captured"] if stage1 is not None else scan["captured"],
                                   infos, convention=CONVENTION)
        logger.info("Calibration-only PostHistory pass for {} in {:.1f}s: pass={} found={}/2 routes={} details={}",
                    item, time.time() - t_ph, cal["pass"], cal["found_count"],
                    {k: v.get("route") for k, v in cal["observed"].items()}, cal["mismatch_details"])
        result = dict(base)
        result.update({
            "status": "count_only_complete",
            "slice_kind": "count_only",
            "calibration": cal,
            "calibration_source": "calibration_only_posthistory_pass_with_posts_body_capture",
            "calibration_scan": {
                "meta": phscan["meta"],
                "body_edit_types": sorted(int(t) for t in body_types),
                "unexpected_type_diagnostics": edit_diag,
                "type24_rows_eligible": phscan["type24_rows_eligible"],
                "type24_rows_nonempty": phscan["type24_rows_nonempty"],
                "type24_len_sum": phscan["type24_len_sum"],
            },
            "near_candidate_failure_reason": None,
            "audit_summary": None,
            "analysis": None,
            "stage1_checkpoint_relpath": f"checkpoints/{item}/stage1.npz" if stage1 is not None else None,
            "stage1_loaded_from_checkpoint": stage1_loaded,
        })
        write_dict_for_result = jsonable(result)
        write_json(release_path(item), write_dict_for_result)
        cleanup = _clean_xml(item)
        write_dict_for_result["xml_cleanup"] = cleanup
        write_json(release_path(item), write_dict_for_result)
        logger.info("Release {} finished as count_only_complete (eligible={} delta={}); XML removed={} bytes; elapsed={:.1f}s",
                    item, n, n - EXPECTED_QUESTION_COUNT, cleanup["bytes_deleted"], time.time() - t_start)
        return write_dict_for_result

    # Deep path: candidate (eligible == 408150) or latest exploratory fallback.
    if stage1 is None:
        stage1 = {
            "arrays": {k: scan[k] for k in STAGE1_ARRAY_KEYS},
            "vocab": scan["vocab"],
            "captured": scan["captured"],
            "meta": dict(scan["meta"]),
            "loaded_from_checkpoint": False,
        }
        del scan
        gc.collect()
        save_stage1_checkpoint(item, sha1, CONVENTION, stage1)
    stage1_loaded_from_checkpoint = bool(stage1_loaded)

    stage3, audit_texts = load_stage3_checkpoint(item, sha1, CONVENTION, seed, audit_n)
    stage3_loaded = stage3 is not None
    cal_early = None
    ph_full_meta = None
    if not stage3_loaded:
        qids = stage1["arrays"]["qids"]
        qid_str_to_idx = {str(int(q)): i for i, q in enumerate(qids.tolist())}
        t_ph = time.time()
        ph_full = scan_posthistory_full(str(ph), qid_str_to_idx, int(qids.shape[0]))
        ph_full_meta = ph_full["meta"]
        logger.info("Full PostHistory scan for {} in {:.1f}s: rows_total={} rows_for_questions={} "
                    "type2_rows_for_questions={} type24_nonempty={} type24_mean_len={}",
                    item, time.time() - t_ph, ph_full_meta["rows_total"],
                    ph_full_meta["rows_for_question_postids"], ph_full_meta["type2_rows_for_questions"],
                    ph_full_meta["type_text_nonempty_question_rows"].get("24", 0),
                    (ph_full_meta["type_text_len_sum_question_rows"].get("24", 0) /
                     ph_full_meta["type_text_nonempty_question_rows"].get("24", 1)))
        body_types, edit_diag = body_edit_types_from_diagnostics(
            ph_full["meta"]["type_text_nonempty_question_rows"],
            ph_full["meta"]["type_text_len_sum_question_rows"],
            ph_full["meta"]["type_counts_question_rows"],
        )
        infos = calibration_infos_from_full_scan(qids, ph_full, body_types)
        cal_early = evaluate_calibration(stage1["captured"], infos, convention=CONVENTION)
        logger.info("Early calibration from full scan: pass={} found={}/2 routes={}",
                    cal_early["pass"], cal_early["found_count"],
                    {k: v.get("route") for k, v in cal_early["observed"].items()})

        if (not latest) and count_ok and not cal_early["pass"]:
            result = dict(base)
            result.update({
                "status": "near_candidate_failure_calibration",
                "slice_kind": "candidate_calibration_only",
                "calibration": cal_early,
                "calibration_source": "full_posthistory_scan_plus_posts_body_capture",
                "calibration_scan": {
                    "posthistory_scan_meta": ph_full_meta,
                    "body_edit_types": sorted(int(t) for t in body_types),
                    "unexpected_type_diagnostics": edit_diag,
                },
                "near_candidate_failure_reason": _cal_failure_reason(cal_early),
                "audit_summary": None,
                "analysis": None,
                "stage1_checkpoint_relpath": f"checkpoints/{item}/stage1.npz",
                "stage1_loaded_from_checkpoint": stage1_loaded_from_checkpoint,
            })
            del ph_full
            gc.collect()
            write_json(release_path(item), result)
            cleanup = _clean_xml(item)
            result["xml_cleanup"] = cleanup
            write_json(release_path(item), result)
            logger.info("Release {} finished as near_candidate_failure_calibration (not analyzed)", item)
            return result

        t_build = time.time()
        stage3_result, audit_texts = build_stage3_from_scan(stage1, ph_full, CONVENTION, seed, audit_n, item, sha1)
        stage3 = {"arrays": stage3_result["arrays"], "meta": stage3_result["meta"],
                  "loaded_from_checkpoint": False}
        stage3["meta"]["stage3_build_elapsed_s"] = round(time.time() - t_build, 2)
        save_stage3_checkpoint(item, sha1, CONVENTION, seed, audit_n, stage3,
                              audit_texts or {})
        logger.info("Stage3 built in {:.1f}s: route_counts={} body_types={} flags={}",
                    time.time() - t_build, stage3["meta"]["route_counts"],
                    stage3["meta"]["body_edit_types"], stage3["meta"]["flags"])
        del ph_full
        gc.collect()
    else:
        logger.info("Loaded stage3 checkpoint for {} (routes={})", item,
                    (stage3.get("meta") or {}).get("route_counts"))
        # Reconstruct the posthistory scan meta saved inside stage3 meta for provenance
        ph_full_meta = (stage3.get("meta") or {}).get("posthistory_scan")
        audit_texts = audit_texts if isinstance(audit_texts, dict) else None

    assert_stage_invariants(stage1, stage3)
    cal_data = evaluate_calibration_from_data(stage1, stage3, stage1["vocab"], CONVENTION)
    early_matches_final = _verify_calibration_early_vs_final(cal_early, cal_data)
    logger.info("Final data calibration for {}: pass={} found={}/2 routes={} details={} (early_matches_final={})",
                item, cal_data["pass"], cal_data["found_count"],
                {k: v.get("route") for k, v in cal_data["observed"].items()},
                cal_data["mismatch_details"], early_matches_final)

    t_au = time.time()
    audit = compute_parser_audit(stage1, stage3, CONVENTION, audit_n=audit_n, seed=AUDIT_SEED,
                                audit_texts=audit_texts, posts_xml=str(posts), ph_xml=str(ph),
                                slice_item=item, archive_sha1=sha1)
    save_parser_audit(audit, OWNERSHIP_ARTIFACTS / item / "parser_audit.json",
                      OWNERSHIP_ARTIFACTS / item / "parser_audit.csv")
    audit_summary = _audit_summary(item, audit)
    logger.info("Parser audit for {} in {:.1f}s: agree={}/{} gate={} fingerprint={}",
                item, time.time() - t_au, audit["agree_count"], audit["audited_count"],
                audit["audit_gate_passed"], audit["audit_ids_fingerprint"])

    audit_pass = bool(audit["audit_gate_passed"])
    candidate_pass = bool(count_ok and cal_data["pass"] and audit_pass)

    stage3_meta_block = {
        "route_counts": (stage3.get("meta") or {}).get("route_counts"),
        "body_edit_types": (stage3.get("meta") or {}).get("body_edit_types"),
        "unexpected_type_diagnostics": (stage3.get("meta") or {}).get("unexpected_type_diagnostics"),
        "flags": (stage3.get("meta") or {}).get("flags"),
        "fallback_count": (stage3.get("meta") or {}).get("fallback_count"),
        "raw_zero_count": (stage3.get("meta") or {}).get("raw_zero_count"),
        "share_defined_count": (stage3.get("meta") or {}).get("share_defined_count"),
        "rendered_parallel": (stage3.get("meta") or {}).get("rendered_parallel"),
        "rendered_chunks": (stage3.get("meta") or {}).get("rendered_chunks"),
        "audit_ids_generated": (stage3.get("meta") or {}).get("audit_ids_generated"),
        "audit_texts_count": (stage3.get("meta") or {}).get("audit_texts_count"),
        "posthistory_scan": ph_full_meta,
        "elapsed_s": (stage3.get("meta") or {}).get("elapsed_s"),
    }

    needs_analysis = bool((not prior_qualified) and (candidate_pass or latest))
    if needs_analysis:
        role = "formal_candidate" if candidate_pass else "exploratory_fallback"
        if candidate_pass:
            status = "qualified_and_analyzed"
            near_reason = None
        else:
            status = "exploratory_fallback_analyzed"
            if not count_ok:
                near_reason = f"count gate failed: eligible={n} != {EXPECTED_QUESTION_COUNT} (delta={n - EXPECTED_QUESTION_COUNT})"
            elif not cal_data["pass"]:
                near_reason = _cal_failure_reason(cal_data)
            else:
                near_reason = _audit_failure_reason(cal_data, audit, audit_n)
        verdict_summary = analyze_slice(item, role, stage1, stage3, rec, cal_data, audit,
                                       draws, seed, audit_n, workers, force=force)
        result = dict(base)
        result.update({
            "status": status,
            "slice_kind": "analyzed_formal" if role == "formal_candidate" else "analyzed_exploratory",
            "slice_role": role,
            "formal": bool(role == "formal_candidate"),
            "calibration": cal_data,
            "calibration_source": "final_stage3_arrays",
            "calibration_early_pass": cal_early.get("pass") if cal_early is not None else None,
            "calibration_early_matches_final": early_matches_final,
            "stage3_meta": stage3_meta_block,
            "audit_summary": audit_summary,
            "near_candidate_failure_reason": near_reason,
            "verdict_summary": verdict_summary,
            "analysis": {
                "slice_item": item,
                "slice_role": role,
                "formal": bool(role == "formal_candidate"),
                "exploratory_nonprotocol_category": verdict_summary["exploratory_nonprotocol_category"],
                "gate_failures": verdict_summary["gate_failures"],
                "category": verdict_summary["category"],
                "support_file_paths": {
                    "pooled": "results/pooled.json", "paired": "results/paired.json",
                    "paired_strata_csv": "results/paired_strata.csv",
                    "diagnostics": "results/diagnostics.json",
                    "checked_pair": "results/checked_pair.json",
                    "data_summary": "results/data_summary.json",
                    "calibration": "results/calibration.json",
                    "parser_audit": "results/parser_audit.json",
                    "parser_audit_csv": "results/parser_audit.csv",
                    "question_measures_csv": "results/question_measures.csv",
                    "verdict": "results/verdict.json",
                    "settings": "results/settings.json",
                },
            },
            "stage1_checkpoint_relpath": f"checkpoints/{item}/stage1.npz",
            "stage3_checkpoint_relpath": f"checkpoints/{item}/stage3.npz",
            "stage1_loaded_from_checkpoint": stage1_loaded_from_checkpoint,
            "stage3_loaded_from_checkpoint": bool(stage3_loaded),
        })
        write_json(release_path(item), result)
        cleanup = _clean_xml(item)
        result["xml_cleanup"] = cleanup
        write_json(release_path(item), result)
        logger.info("Release {} finished as {} (role={} category={} gate_failures={} exploratory_if_ignored={}); "
                    "total elapsed={:.1f}s", item, status, role, verdict_summary["category"],
                    verdict_summary["gate_failures"], verdict_summary["exploratory_nonprotocol_category"],
                    time.time() - t_start)
        return result

    # Deep but no analysis: candidate passed/failed with prior qualifying, or non-latest audit failure.
    if candidate_pass and prior_qualified:
        status = "qualifying_but_prior_analyzed"
        near_reason = None
    elif (not latest) and count_ok and cal_data["pass"] and not audit_pass:
        status = "near_candidate_failure_audit"
        near_reason = _audit_failure_reason(cal_data, audit, audit_n)
    elif count_ok and not cal_data["pass"]:
        status = "near_candidate_failure_calibration"
        near_reason = _cal_failure_reason(cal_data)
    elif latest and prior_qualified and count_ok and not audit_pass:
        status = "near_candidate_failure_audit"
        near_reason = _audit_failure_reason(cal_data, audit, audit_n)
    else:
        # Defensive fallback (should not occur): record a non-analyzed failure status.
        status = "near_candidate_failure_audit" if count_ok else "count_only_complete"
        near_reason = (_audit_failure_reason(cal_data, audit, audit_n) if count_ok else None)

    result = dict(base)
    result.update({
        "status": status,
        "slice_kind": "candidate_audit_only" if status.startswith("near_candidate_failure_audit") else
                      ("candidate_prior_qualifying" if status == "qualifying_but_prior_analyzed" else "count_only"),
        "calibration": cal_data,
        "calibration_source": "final_stage3_arrays",
        "calibration_early_pass": cal_early.get("pass") if cal_early is not None else None,
        "calibration_early_matches_final": early_matches_final,
        "stage3_meta": stage3_meta_block,
        "audit_summary": audit_summary,
        "near_candidate_failure_reason": near_reason,
        "analysis": None,
        "stage1_checkpoint_relpath": f"checkpoints/{item}/stage1.npz",
        "stage3_checkpoint_relpath": f"checkpoints/{item}/stage3.npz",
        "stage1_loaded_from_checkpoint": stage1_loaded_from_checkpoint,
        "stage3_loaded_from_checkpoint": bool(stage3_loaded),
    })
    write_json(release_path(item), result)
    cleanup = _clean_xml(item)
    result["xml_cleanup"] = cleanup
    write_json(release_path(item), result)
    logger.info("Release {} finished as {} (not analyzed): reason={}", item, status, near_reason)
    return result


def cleanup_all_scratch_xml() -> dict:
    """Delete any leftover canonical XMLs (explicit names only, never wildcards) after the sweep."""
    removed = []
    total = 0
    for item in RELEASES:
        posts, ph = canonical_paths(item)
        for p in (posts, ph):
            if p.exists():
                sz = p.stat().st_size
                p.unlink()
                total += sz
                removed.append({"item": item, "name": p.name, "bytes": int(sz)})
        d = extract_dir(item)
        if d.exists():
            try:
                d.rmdir()
            except OSError:
                pass
    return {"files_removed": removed, "bytes_removed": int(total)}


def _configure_logging() -> None:
    logs = ROOT / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    logger.add(logs / "release_sweep.log", rotation="50 MB", retention=10, level="INFO")


def main() -> int:
    _configure_logging()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("item")
    ap.add_argument("--prior-qualified", type=int, default=0, choices=(0, 1))
    ap.add_argument("--draws", type=int, default=DRAWS)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--audit-n", type=int, default=AUDIT_N)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--force", action="store_true", help="ignore cached checkpoints/results and recompute")
    args = ap.parse_args()
    try:
        result = process_release(args.item, bool(args.prior_qualified), draws=args.draws, seed=args.seed,
                                 audit_n=args.audit_n, workers=args.workers, force=args.force)
    except Exception as exc:  # noqa: BLE001
        logger.exception("release_sweep {} failed: {}", args.item, exc)
        rec = None
        try:
            if record_path(args.item).exists():
                rec = read_json(record_path(args.item))
        except Exception:
            rec = None
        entry = {
            "requested_item": args.item,
            "resolved_item": rec.get("resolved_item") if rec else None,
            "processed_at_utc": utc_now(),
            "status": "unavailable",
            "failure_reason": str(exc),
            "archive_verification": archive_ver_block(rec) if rec else None,
            "counts": None,
            "calibration": None,
            "audit_summary": None,
            "analysis": None,
            "near_candidate_failure_reason": None,
            "xml_cleanup": None,
        }
        write_json(release_path(args.item), entry)
        return 1
    ok = result.get("status") != "unavailable"
    logger.info("release_sweep {} status={} ok={}", args.item, result.get("status"), ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
