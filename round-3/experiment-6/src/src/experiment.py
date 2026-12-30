#!/usr/bin/env python3
"""Full STEP 0-8 orchestration for the 2026-09-30 Ask Ubuntu release check (method.py backend)."""
from __future__ import annotations

import gc
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from loguru import logger

from src.audit import AUDIT_COLUMNS, build_candidate_masks, compare_audit_ids, select_top_n
from src.calibration import _history_summary, run_calibration_pair
from src.config import (
    ARCHIVE_BASENAME,
    ARCHIVE_MTIME,
    ARCHIVE_SHA1,
    ARCHIVE_SIZE,
    ARTIFICIAL_POST_IDS,
    ARTIFICIAL_SET,
    AUDIT_MIN_AGREE,
    AUDIT_N,
    AUDIT_SEED,
    AUDIT_TOL_CODE,
    AUDIT_TOL_PROSE,
    AUDIT_TOL_RAW,
    CALIBRATION,
    CALIBRATION_IDS,
    CLOSE_WINDOW,
    CUTOFF,
    DATA_DIR,
    DAY_START,
    EXPECTED_QUESTION_COUNT,
    ITEM_ID,
    NEXT_DAY_START,
    PARTS_DIR,
    PINNED,
    REPORTED_STRICT_COUNT,
    RESULTS_DIR,
    ROOT,
    SEED,
    SNAPSHOT,
    THRESH_CHARS,
    THRESH_PROSE,
    THRESH_SHARE,
    MIN_STRATA,
    MAX_SHARE_HALF_WIDTH,
    MAX_POOLED_CHARS_HALF_WIDTH,
)
from src.download import run_provenance_and_download
from src.extract import run_extraction
from src.gates import RULE_ORDER, assemble_gates, count_rule_table, rule_sensitivity
from src.measures import make_markdown_renderer
from src.outputs import (
    build_examples,
    build_full_method_out,
    build_gate_check_lines,
    build_gates_verdict_json,
    build_summary_json,
)
from src.scan import (
    scan_posthistory_lean,
    scan_posthistory_selected,
    scan_posts_count_rules,
    scan_posts_selected,
)
from src.utils import (
    environment_record,
    jsonable,
    sample_fingerprint,
    settings_hash,
    setup_logging,
    sha256_file,
    write_csv_rows,
    write_json,
)
from src.xmlparts import source_exists, source_original_size

EXPERIMENT_ID = "gen_plan_experiment_3_idx3"
RESEARCH_QUESTION = (
    "On the 2026-09-30 Ask Ubuntu dump, do the two check questions reproduce their exact expected body counts "
    "and does a 200-question parser check pass, while no boundary or artificial-post rule turns 408,157 "
    "questions into the required 408,150?"
)
USER_REQUEST = "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."
DEFAULT_TITLE = "Checking the September 2026 Ask Ubuntu dump"
DEFAULT_SUMMARY = (
    "This artifact verifies the stackexchange_20260930 Ask Ubuntu data dump as a carrier for the shared "
    "weekend-length protocol. It checks the pinned archive provenance, both fixed calibration questions, the "
    "seed-20261229 SHA-ordered 200-question parser audit and the question-count rule variants beside 408,157."
)


# -----------------------------------------------------------------------------
# Settings and provenance helpers
# -----------------------------------------------------------------------------

def build_settings(env: dict) -> dict:
    protocol_block = {
        "release_item": ITEM_ID,
        "archive_basename": ARCHIVE_BASENAME,
        "archive_size": ARCHIVE_SIZE,
        "archive_sha1": ARCHIVE_SHA1,
        "archive_mtime": ARCHIVE_MTIME,
        "question_filter": "PostTypeId=1 and epoch(CreationDate) < 1712475834, artificial Ids 1000000001 and 1000000010 excluded",
        "weekend_definition": "UTC Saturday or Sunday vs Monday-Friday",
        "convention": "block_only",
        "cutoff_epoch": CUTOFF,
        "day_start_epoch": DAY_START,
        "next_day_start_epoch": NEXT_DAY_START,
        "required_question_count": EXPECTED_QUESTION_COUNT,
        "reported_strict_count": REPORTED_STRICT_COUNT,
        "artificial_post_ids": list(ARTIFICIAL_POST_IDS),
        "calibration": {str(q): CALIBRATION[q] for q in CALIBRATION_IDS},
        "audit": {"seed": AUDIT_SEED, "n": AUDIT_N, "min_agree": AUDIT_MIN_AGREE,
                  "tol_code": AUDIT_TOL_CODE, "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE},
        "bootstrap": {"draws": 10000, "seed": SEED, "close_window_seconds": CLOSE_WINDOW, "run": False},
        "thresholds": {"raw_code_outside_chars": THRESH_CHARS, "prose_words": THRESH_PROSE,
                       "code_share": THRESH_SHARE, "min_strata_each": MIN_STRATA,
                       "max_share_half_width": MAX_SHARE_HALF_WIDTH, "max_pooled_chars_half_width": MAX_POOLED_CHARS_HALF_WIDTH},
    }
    audit_block = {"seed": AUDIT_SEED, "n": AUDIT_N, "min_agree": AUDIT_MIN_AGREE,
                   "tol_code": AUDIT_TOL_CODE, "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE}
    settings: dict[str, Any] = {
        "experiment_id": EXPERIMENT_ID,
        "convention": "block_only",
        "seed": SEED,
        "audit_seed": AUDIT_SEED,
        "draws": 10000,
        "close_window_seconds": CLOSE_WINDOW,
        "audit": {"n": AUDIT_N, "min_agree": AUDIT_MIN_AGREE, "tol_code": AUDIT_TOL_CODE,
                  "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE},
        "thresholds": protocol_block["thresholds"],
        "pinned_archive": {
            "item": ITEM_ID, "file": ARCHIVE_BASENAME, "size": ARCHIVE_SIZE, "sha1": ARCHIVE_SHA1,
            "mtime": ARCHIVE_MTIME, "snapshot_epoch": SNAPSHOT, "snapshot_utc": "2024-04-07T07:43:54Z",
            "metadata_name": f"{ITEM_ID}/{ARCHIVE_BASENAME}",
        },
        "expected_question_count": EXPECTED_QUESTION_COUNT,
        "reported_strict_count": REPORTED_STRICT_COUNT,
        "artificial_post_ids": list(ARTIFICIAL_POST_IDS),
        "day_start_epoch": DAY_START,
        "next_day_start_epoch": NEXT_DAY_START,
        "calibration_expected": {str(q): CALIBRATION[q] for q in CALIBRATION_IDS},
        "protocol": protocol_block,
        "python": env["python"],
        "numpy": env["numpy"],
        "markdown_version": env["markdown"],
        "environment": env,
        "pinned_versions": PINNED,
        "settings_hashes": {
            "protocol": settings_hash(protocol_block),
            "audit": settings_hash(audit_block),
        },
    }
    settings["settings_sha256"] = settings_hash({k: v for k, v in settings.items() if k != "settings_sha256"})
    return settings


def _provenance_checks(prov: dict, ext: dict) -> tuple[dict, bool]:
    ident = prov.get("identity") or {}
    dl = prov.get("download_record") or {}
    extrec = (ext or {}).get("record") or {}
    extracted = extrec.get("extracted") or {}
    cleanup = extrec.get("cleanup") or {}
    posts_p = DATA_DIR / "Posts.xml"
    hist_p = DATA_DIR / "PostHistory.xml"

    checks: dict[str, bool] = {
        "metadata_retrieved": bool(prov.get("metadata_ok")),
        "metadata_size_equals_pinned": ident.get("size") == ARCHIVE_SIZE,
        "metadata_sha1_equals_pinned": str(ident.get("sha1") or "").lower() == ARCHIVE_SHA1.lower(),
        "metadata_mtime_equals_pinned": ident.get("mtime") == ARCHIVE_MTIME,
        "download_ok": bool(prov.get("download_ok")),
        "download_size_equals_pinned": dl.get("size_matches_expected") is True,
        "download_sha1_equals_pinned": dl.get("sha1_matches_expected") is True,
        "download_sha256_recorded": bool(dl.get("downloaded_sha256")),
        "extraction_ok": bool((ext or {}).get("extract_ok")),
        "posts_member_extracted": "Posts.xml" in extracted,
        "posthistory_member_extracted": "PostHistory.xml" in extracted,
        "extracted_sizes_match_listing": bool(extrec.get("sizes_match_listing")),
        "posts_sha256_recorded": bool((extracted.get("Posts.xml") or {}).get("sha256")),
        "posthistory_sha256_recorded": bool((extracted.get("PostHistory.xml") or {}).get("sha256")),
        "extracted_posts_file_exists": bool(
            source_exists(posts_p)
            and source_original_size(posts_p) == (extracted.get("Posts.xml") or {}).get("size")
        ),
        "extracted_posthistory_file_exists": bool(
            source_exists(hist_p)
            and source_original_size(hist_p) == (extracted.get("PostHistory.xml") or {}).get("size")
        ),
        "archive_deleted_after_extraction_verification": bool(cleanup.get("archive_deleted_after_verification")),
        "download_parts_deleted": bool((cleanup.get("download_parts_deleted") or 0) > 0 or not PARTS_DIR.exists()),
    }
    required = [
        "metadata_retrieved", "metadata_size_equals_pinned", "metadata_sha1_equals_pinned",
        "metadata_mtime_equals_pinned", "download_ok", "download_size_equals_pinned",
        "download_sha1_equals_pinned", "download_sha256_recorded", "extraction_ok",
        "posts_member_extracted", "posthistory_member_extracted", "extracted_sizes_match_listing",
        "posts_sha256_recorded", "posthistory_sha256_recorded",
        "extracted_posts_file_exists", "extracted_posthistory_file_exists",
    ]
    return checks, bool(all(checks[k] for k in required))


def write_early_failure(prov: dict, ext: dict | None, error: str, env: dict, settings: dict, t_start: float,
                       title: str, summary: str) -> dict:
    """Write provenance/extraction failure outputs with outcome provenance_failure_cannot_tell."""
    prov_checks, _ = _provenance_checks(prov, ext or {})
    gates = assemble_gates(False, prov_checks, False, list(CALIBRATION_IDS), False, 0, 0, 0, 0, {})
    gates["error"] = error
    checks_lines = [
        f"provenance_verified | value=metadata_ok={str(prov.get('metadata_ok'))} download_ok={str(prov.get('download_ok'))} "
        f"extract_ok={str((ext or {}).get('extract_ok'))} error={error} | limit=pinned metadata size={ARCHIVE_SIZE} "
        f"sha1={ARCHIVE_SHA1} mtime={ARCHIVE_MTIME}; downloaded size and SHA-1 match; extracted sizes match listing | result=FAIL",
        "calibration_exact | value=SKIPPED due to provenance failure | limit=both checked questions exact expected tuples | result=SKIPPED",
        f"parser_audit_primary | value=SKIPPED due to provenance failure | limit=audited_count=={AUDIT_N} and agree_count>={AUDIT_MIN_AGREE} | result=SKIPPED",
        f"question_count_protocol_gate | value=SKIPPED due to provenance failure | limit=protocol eligible == {EXPECTED_QUESTION_COUNT} | result=SKIPPED",
        "rule_sensitivity_variants | value=SKIPPED due to provenance failure | limit=all variants reported beside 408,157 | result=SKIPPED",
        f"formal_verdict_stop_rule | value=category=cannot_tell outcome={gates['outcome']} gate_failures={gates['gate_failures']} | "
        f"limit=any gate failure returns cannot_tell | result=APPLIED",
    ]
    empty_fp = sample_fingerprint([])
    deviations = [
        {"id": "provenance_failure", "kind": "gate_failure", "detail": error,
         "discrepancies": prov.get("discrepancies") or [], "stage": "STEP 1" if not prov.get("download_ok") else "STEP 2"},
        {"id": "measurements_not_run", "kind": "skipped_stages", "detail": "calibration, parser audit and count rules were skipped because provenance verification failed"},
    ]
    summary_payload = {
        "experiment_id": EXPERIMENT_ID,
        "release": ITEM_ID,
        "outcome": gates["outcome"],
        "formal_protocol_verdict": "cannot_tell",
        "verdict_basis": gates["verdict_basis"],
        "gate_booleans": {"provenance_verified": False, "calibration_exact": False, "audit_pass": False,
                          "measurement_route_pass": False, "protocol_count_gate_pass": False,
                          "protocol_conjunction": False},
        "gate_failures": gates["gate_failures"],
        "error": error,
        "deviations_count": len(deviations),
        "runtime": {"total_s": round(time.time() - t_start, 2)},
        "evidence_files": [str(p.relative_to(ROOT)) for p in (
            RESULTS_DIR / "archive_identity.json", RESULTS_DIR / "archive_download_record.json",
            RESULTS_DIR / "summary.json", RESULTS_DIR / "checks.txt", RESULTS_DIR / "gates_verdict.json",
            RESULTS_DIR / "settings.json") if p.exists()],
    }
    write_json(RESULTS_DIR / "summary.json", summary_payload)
    (RESULTS_DIR / "checks.txt").write_text("\n".join(checks_lines) + "\n", encoding="utf-8")
    write_json(RESULTS_DIR / "gates_verdict.json", {**gates, "rule_sensitivity": {}, "count_rule_table": []})

    metadata = {
        "experiment_id": EXPERIMENT_ID,
        "research_question": RESEARCH_QUESTION,
        "title": title,
        "summary": summary,
        "settings": settings,
        "environment": env,
        "settings_hashes": settings.get("settings_hashes", {}),
        "provenance": {
            "metadata_ok": prov.get("metadata_ok"),
            "download_ok": prov.get("download_ok"),
            "extract_ok": (ext or {}).get("extract_ok"),
            "provenance_verified": False,
            "provenance_checks": prov_checks,
            "archive_identity": prov.get("identity") or {},
            "archive_download_record": prov.get("download_record") or {},
            "extraction_record": (ext or {}).get("record") or {},
            "error": error,
        },
        "data": {"status": "not_collected_provenance_failure"},
        "count_rules": {"status": "not_collected_provenance_failure"},
        "posthistory_diagnostics": {"status": "not_collected_provenance_failure"},
        "calibration": {"status": "not_collected_provenance_failure"},
        "parser_audit": {"status": "not_collected_provenance_failure"},
        "gates": gates,
        "rule_sensitivity": {"status": "not_collected_provenance_failure"},
        "outcome": gates["outcome"],
        "formal_protocol_verdict": gates["formal_protocol_verdict"],
        "verdict_basis": gates["verdict_basis"],
        "deviations": deviations,
        "checks": checks_lines,
        "sample_fingerprint": empty_fp,
        "sample_fingerprint_definition": "SHA-256 hex digest of empty frozen sample (provenance failure)",
        "sample_fingerprint_scope": "no sample frozen",
        "runtime": {"total_s": round(time.time() - t_start, 2)},
        "evidence_files": summary_payload["evidence_files"],
        "upload_ignore_regexes": ["(^|/)scratch/", "(^|/)logs/", "(^|/)data/extracted/", "(^|/)\\.venv/"],
        "figures": [],
    }
    full_out = {
        "metadata": jsonable(metadata),
        "datasets": [{
            "dataset": "stackexchange_20260930 askubuntu.com.7z (official Ask Ubuntu Stack Exchange data dump on archive.org, release 2026-09-30)",
            "examples": [{
                "input": USER_REQUEST,
                "output": summary,
                "predict_outcome": gates["outcome"],
                "predict_formal_protocol_verdict": "cannot_tell",
                "predict_provenance_verified": "false",
                "predict_calibration_exact": "false",
                "predict_parser_audit_pass": "false",
                "predict_protocol_count_gate_pass": "false",
                "metadata_experiment_id": EXPERIMENT_ID,
                "metadata_release": ITEM_ID,
                "metadata_sample_fingerprint": empty_fp,
            }],
        }],
    }
    write_json(ROOT / "full_method_out.json", full_out)
    logger.error(f"early failure written: {error}")
    return full_out


# -----------------------------------------------------------------------------
# Dynamic deviations
# -----------------------------------------------------------------------------

def build_deviations(prov: dict, ext: dict, posts: dict, hist_diag: dict, calib: dict, audit_primary: dict,
                     gates: dict, sens: dict, env: dict, settings: dict) -> list[dict]:
    devs: list[dict] = []
    # Scope departures fixed by the plan for this piece.
    devs.append({
        "id": "single_release_scope", "kind": "scope_departure",
        "detail": "Only stackexchange_20260930 is verified here. The ten-release post-2024-04-07 sweep belongs to a separate piece; no claim that no other release hits 408,150 is made from this artifact alone.",
    })
    devs.append({
        "id": "contrast_and_bootstraps_not_run", "kind": "scope_departure",
        "detail": "No weekend/weekday pooled contrast, paired topic-tag or temporally-close stratum contrast, and no 10,000-draw bootstrap are run. Protocol contrast thresholds are copied for consistency but not exercised; formal verdict is cannot_tell regardless of gate conjunction.",
    })
    devs.append({
        "id": "nonprotocol_calendar_day_and_horizon_diagnostics", "kind": "protocol_variation",
        "detail": "UTC calendar-day variants (date < 2024-04-07 and date <= 2024-04-07), inclusive cutoff, exact-epoch and Apr-7 before/after-after-cutoff window counts are supplementary nonprotocol diagnostics reported beside the protocol strict-epoch count; they cannot pass the protocol count gate.",
    })
    devs.append({
        "id": "audit_mask_sensitivity", "kind": "disclosure",
        "detail": "Primary parser-audit mask follows the direction wording: type-2 row present and no PostHistoryTypeId 5 or 8 (type 24 not excluded; repeated type-2 rows allowed). route_consistent_single (no type-24 when type-24 policy active) and strict_type2_only (n_type2==1) are computed as sensitivity samples; the primary gate uses the direction mask and both agreement counts are disclosed.",
    })
    devs.append({
        "id": "extracted_xml_retained_kept", "kind": "storage_decision",
        "detail": "Verified Posts.xml and PostHistory.xml were split into row-aligned standalone XML parts under 100 MB each under data/extracted/<member>.parts/ and kept for later rounds instead of deleting them; the original oversized XML files were removed after split verification, and the 7z archive and chunk part files were deleted after extraction verification as planned.",
    })
    # Observed count deviations.
    if gates["strict_observed_count"] != REPORTED_STRICT_COUNT:
        devs.append({
            "id": "strict_pre_epoch_count_differs_from_reported_408157", "kind": "observed_deviation",
            "check": "strict_raw_count", "expected_reported": REPORTED_STRICT_COUNT,
            "observed": gates["strict_observed_count"], "delta": gates["strict_observed_count"] - REPORTED_STRICT_COUNT,
            "detail": "Actual strict pre-epoch PostTypeId=1 count differs from the reported 408,157; actual number reported rather than adjusted.",
        })
    if gates["protocol_eligible_count"] != EXPECTED_QUESTION_COUNT:
        devs.append({
            "id": "protocol_count_gate", "kind": "gate_failure",
            "check": "protocol_count_gate", "expected": EXPECTED_QUESTION_COUNT, "observed": gates["protocol_eligible_count"],
            "delta": gates["protocol_eligible_count"] - EXPECTED_QUESTION_COUNT,
            "detail": (f"Protocol eligible count (PostTypeId=1, epoch<{CUTOFF}, excluding artificial Ids) is "
                       f"{gates['protocol_eligible_count']}, not {EXPECTED_QUESTION_COUNT}; "
                       f"delta vs reported strict 408,157 = {gates['protocol_eligible_count'] - REPORTED_STRICT_COUNT}."),
        })
    if gates["protocol_eligible_count"] not in (REPORTED_STRICT_COUNT, EXPECTED_QUESTION_COUNT):
        devs.append({
            "id": "protocol_eligible_count_actual_deviation", "kind": "observed_deviation",
            "detail": f"Protocol eligible count {gates['protocol_eligible_count']} differs from both reported {REPORTED_STRICT_COUNT} and required {EXPECTED_QUESTION_COUNT}.",
        })
    # Artificial rows observation.
    art = posts.get("artificial_rows") or []
    art_summary = [
        {"Id": r.get("Id"), "PostTypeId": r.get("PostTypeId"), "CreationDate": r.get("CreationDate"),
         "epoch": r.get("epoch"), "UTC_date": r.get("UTC_date"), "Body_length": r.get("Body_length")}
        for r in art
    ]
    if not art:
        devs.append({
            "id": "artificial_ids_absent", "kind": "observed_deviation",
            "detail": "Neither artificial Id 1000000001 nor 1000000010 appears in Posts.xml; artificial exclusion changes no question count (delta 0).",
        })
    elif gates["strict_observed_count"] == gates["protocol_eligible_count"]:
        devs.append({
            "id": "artificial_rows_do_not_change_question_count", "kind": "observed_deviation",
            "detail": (f"{len(art)} artificial row(s) present but exclusion changes the strict pre-epoch question count by "
                       f"{gates['strict_observed_count'] - gates['protocol_eligible_count']} (actual rows reported beside counts)."),
            "rows": art_summary,
        })
    else:
        devs.append({
            "id": "artificial_rows_change_question_count", "kind": "protocol_rule_variant",
            "detail": (f"{len(art)} artificial row(s) present; exclusion changes strict pre-epoch question count by "
                       f"{gates['strict_observed_count'] - gates['protocol_eligible_count']}."),
            "rows": art_summary,
        })
    # Calibration / audit failures.
    if not calib.get("calibration_exact"):
        devs.append({
            "id": "calibration_gate_failure", "kind": "gate_failure", "check": "calibration_exact",
            "failed_question_ids": calib.get("failed_question_ids"), "failed_checks": calib.get("failed_checks"),
            "detail": "At least one fixed calibration question did not reproduce its expected tuple under the protocol as-posted route; conventions were not substituted, thresholds were not adjusted.",
        })
    if not audit_primary.get("gate_passed"):
        devs.append({
            "id": "parser_audit_gate_failure", "kind": "gate_failure", "check": "parser_audit_primary",
            "audited_count": audit_primary.get("audited_count"), "agree_count": audit_primary.get("agree_count"),
            "mismatch_ids": audit_primary.get("mismatch_ids"), "reason_counts": audit_primary.get("reason_counts"),
            "detail": "Primary parser audit has fewer than 190 agreements or fewer than 200 audited ids; tolerances/renderer were not lowered or changed.",
        })
    if hist_diag.get("type24_policy_active"):
        devs.append({
            "id": "type24_policy_active", "kind": "protocol_policy_note",
            "detail": f"Type 24 non-empty question-row text is body-like (mean len {hist_diag.get('type24_diagnostics', {}).get('question_mean_text_len')} >= 100); route_consistent_single excludes type24, primary (direction wording) does not.",
        })
    tag_formats = posts.get("tag_format_by_calibration") or {}
    if tag_formats and any(str(v) not in ("angle", "pipe") for v in tag_formats.values()):
        devs.append({
            "id": "tag_separator_format_deviation", "kind": "data_format_note",
            "detail": f"Calibration Posts Tags format(s) observed: {tag_formats}; documented site separator adapted by parse_tags and recorded.",
        })
    if env.get("python", "").split(".")[:2] != ["3", "12"] or env.get("numpy") != PINNED["numpy"] or env.get("markdown") != PINNED["markdown"]:
        devs.append({
            "id": "environment_version_mismatch", "kind": "observed_deviation",
            "detail": f"Environment versions differ from plan pins: python={env.get('python')}, numpy={env.get('numpy')}, markdown={env.get('markdown')}.",
        })
    if not prov.get("metadata_ok") or not prov.get("download_ok") or not (ext or {}).get("extract_ok"):
        devs.append({
            "id": "provenance_or_extraction_failure", "kind": "gate_failure",
            "detail": f"provenance_verified={gates['provenance_verified']}; see provenance checks.",
        })
    prov_checks = gates.get("provenance_checks") or {}
    if prov_checks and not prov_checks.get("archive_deleted_after_extraction_verification", True):
        devs.append({"id": "archive_not_deleted", "kind": "cleanup_deviation",
                     "detail": "7z archive remained after extraction verification; not a data-integrity gate but cleanup did not complete."})
    return devs


# -----------------------------------------------------------------------------
# Main experiment function
# -----------------------------------------------------------------------------

def run_experiment(title: str = DEFAULT_TITLE, summary: str = DEFAULT_SUMMARY) -> dict:
    setup_logging("method")
    t_start = time.time()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    env = environment_record()
    settings = build_settings(env)
    write_json(RESULTS_DIR / "settings.json", settings)
    logger.info(f"STEP 0 environment: python={env['python']} numpy={env['numpy']} markdown={env['markdown']} "
                f"lxml={env['lxml']} py7zr={env['py7zr']}")

    # STEP 1 provenance + download
    logger.info("STEP 1 provenance verification and Range download start")
    prov = run_provenance_and_download()
    if not prov.get("metadata_ok"):
        out = write_early_failure(prov, None, "provenance metadata verification failed", env, settings, t_start,
                                  title, summary)
        return out
    if not prov.get("download_ok"):
        out = write_early_failure(prov, None, str((prov.get("download_record") or {}).get("error") or "download verification failed"),
                                  env, settings, t_start, title, summary)
        return out
    dl_phases = (prov.get("download_record") or {}).get("download_phases") or []
    download_s = sum(float(p.get("download_elapsed_s") or 0.0) for p in dl_phases)
    logger.info(f"STEP 1 ok: downloaded sha1={prov['download_record'].get('downloaded_sha1')} "
                f"sha256={prov['download_record'].get('downloaded_sha256')} size={prov['download_record'].get('size')} "
                f"download elapsed={download_s:.1f}s")

    # STEP 2 extraction
    logger.info("STEP 2 archive member listing and selective extraction")
    ext = run_extraction(prov.get("download_record") or {})
    if not ext.get("extract_ok"):
        out = write_early_failure(prov, ext, str(ext.get("error") or "extraction failed"), env, settings, t_start,
                                  title, summary)
        return out
    logger.info(f"STEP 2 ok: extracted={ {k: v.get('sha256') for k, v in (ext.get('record') or {}).get('extracted', {}).items()} }")

    posts_path = DATA_DIR / "Posts.xml"
    hist_path = DATA_DIR / "PostHistory.xml"

    # STEP 3 Posts.xml lean pass: every count rule raw + artificial-excluded
    logger.info("STEP 3 Posts.xml streaming scan (count rules)")
    posts = scan_posts_count_rules(
        str(posts_path), cutoff=CUTOFF, day_start=DAY_START, next_day_start=NEXT_DAY_START,
        artificial_set=ARTIFICIAL_SET, calibration_ids=CALIBRATION_IDS,
    )
    logger.info(f"STEP 3 done in {posts['elapsed_s']}s: rows_total={posts['meta']['rows_total']} "
                f"question_rows={posts['meta']['question_rows_total']} raw q_lt={posts['raw_counts']['q_lt']} "
                f"noart q_lt={posts['noart_counts']['q_lt']} weekday={posts['meta']['weekday_count']} weekend={posts['meta']['weekend_count']} "
                f"artificial_rows={len(posts['artificial_rows'])}")

    rule_table = count_rule_table(posts["raw_counts"], posts["noart_counts"])
    posts_meta = posts["meta"]
    posts_json = {
        "release": ITEM_ID,
        "cutoff_epoch": CUTOFF,
        "day_start_epoch": DAY_START,
        "next_day_start_epoch": NEXT_DAY_START,
        "required_count": EXPECTED_QUESTION_COUNT,
        "reported_strict_count": REPORTED_STRICT_COUNT,
        "raw_counts": posts["raw_counts"],
        "noart_counts": posts["noart_counts"],
        "rule_table": rule_table,
        "rule_table_columns": list(rule_table[0].keys()),
        "artificial_rows": posts["artificial_rows"],
        "posts_scan_meta": posts_meta,
        "tag_format_by_calibration": posts.get("tag_format_by_calibration"),
        "calibration_posts_captured": {
            str(k): {
                "Id": rec["Id"], "PostTypeId": rec["PostTypeId"], "CreationDate": rec["CreationDate"],
                "epoch": rec["epoch"], "UTC_date": rec["UTC_date"], "is_weekend": rec["is_weekend"],
                "OwnerUserId": rec["OwnerUserId"], "Tags_raw": rec["Tags_raw"], "tags": rec["tags"],
                "tag_format": rec["tag_format"], "body_length": rec["body_length"],
                "attributes_without_body": {kk: vv for kk, vv in rec["attrs"].items() if kk != "Body"},
            } for k, rec in posts.get("calibration_posts", {}).items()
        },
        "scan_elapsed_s": posts["elapsed_s"],
    }
    write_json(RESULTS_DIR / "posts_count_rules.json", posts_json)
    write_csv_rows(RESULTS_DIR / "posts_count_rules.csv", rule_table, columns=list(rule_table[0].keys()))
    logger.info(f"STEP 3 written posts_count_rules.json/csv: table rows={len(rule_table)}; "
                + "; ".join(f"{r['rule_name']}: raw={r['count_all_rows']} excl={r['count_excluding_artificial_ids']}" for r in rule_table))

    # STEP 4 PostHistory lean pass
    logger.info("STEP 4 PostHistory.xml lean streaming scan")
    hist = scan_posthistory_lean(str(hist_path), posts["arrays"]["qids"], calibration_ids=CALIBRATION_IDS)
    hmeta = hist["meta"]
    logger.info(f"STEP 4 done in {hist['elapsed_s']}s: rows_total={hmeta['rows_total']} "
                f"rows_for_questions={hmeta['rows_for_question_postids']} type2_rows={hmeta['type2_rows_for_questions']} "
                f"has2={hmeta['has2_count']} has5={hmeta['has5_count']} has8={hmeta['has8_count']} has24={hmeta['has24_count']} "
                f"repeated_type2={hmeta['repeated_type2_count']} missing_type2={hmeta['missing_type2_count']} "
                f"type24_nonempty_q={hmeta['type24_diagnostics']['question_rows_nonempty']} "
                f"meanlen={hmeta['type24_diagnostics']['question_mean_text_len']} policy_active={hist['type24_policy_active']}")

    n2 = np.asarray(hist["n_type2"], dtype=np.int64)
    has2 = np.asarray(hist["has2"], dtype=bool)
    has5 = np.asarray(hist["has5"], dtype=bool)
    has8 = np.asarray(hist["has8"], dtype=bool)
    has24 = np.asarray(hist["has24"], dtype=bool)
    type24_policy_active = bool(hist["type24_policy_active"])

    primary_mask = has2 & (~has5) & (~has8)
    rendered_edited_mask = has2 & (has5 | has8)
    fallback_mask = ~has2
    route_consistent_mask = primary_mask & ((~has24) if type24_policy_active else np.ones_like(primary_mask, dtype=bool))
    strict_type2_mask = primary_mask & (n2 == 1)
    body_edit_types = [5, 8] + ([24] if type24_policy_active else [])

    route_counts = {
        "eligible_question_count": int(len(posts["arrays"]["qids"])),
        "single_body_revision_primary": int(primary_mask.sum()),
        "rendered_edited": int(rendered_edited_mask.sum()),
        "fallback_no_type2": int(fallback_mask.sum()),
        "route_consistent_single": int(route_consistent_mask.sum()),
        "strict_type2_only": int(strict_type2_mask.sum()),
        "excluded_by_type5": int(has5.sum()),
        "excluded_by_type8": int(has8.sum()),
        "primary_excluded_by_type24_when_policy_active": int((primary_mask & has24).sum()) if type24_policy_active else 0,
    }
    checked_pair_flags: dict[str, dict] = {}
    for qid in CALIBRATION_IDS:
        summ = _history_summary(hist.get("calibration_history", {}).get(int(qid), []))
        checked_pair_flags[str(qid)] = {
            "history_rows_captured": len(hist.get("calibration_history", {}).get(int(qid), [])),
            "type_counts": summ["type_counts"],
            "type_ids_present": summ["type_ids_present"],
            "type2_row_count": summ["type2_row_count"],
            "type2_lowest_id": summ["type2_lowest_id"],
            "has_type2": summ["has_type2"],
            "has_type5": summ["has_type5"],
            "has_type8": summ["has_type8"],
            "has_type24": summ["has_type24"],
            "body_revision_types_5_8": summ["body_revision_types_5_8"],
            "only_type2_body_revision": summ["only_type2_body_revision"],
        }

    ph_diag = {
        "convention": "block_only",
        "eligible_question_count": int(len(posts["arrays"]["qids"])),
        "scan_meta": hmeta,
        "rows_total": hmeta["rows_total"],
        "rows_without_type_id": hmeta["rows_without_type_id"],
        "rows_for_question_postids": hmeta["rows_for_question_postids"],
        "type2_rows_for_questions": hmeta["type2_rows_for_questions"],
        "type_counts_all_rows": hmeta["type_counts_all_rows"],
        "type_counts_question_rows": hmeta["type_counts_question_rows"],
        "question_type_presence_counts": hmeta["question_type_presence_counts"],
        "has2_count": hmeta["has2_count"],
        "has5_count": hmeta["has5_count"],
        "has8_count": hmeta["has8_count"],
        "has24_count": hmeta["has24_count"],
        "repeated_type2_count": hmeta["repeated_type2_count"],
        "missing_type2_count": hmeta["missing_type2_count"],
        "type24_diagnostics": hmeta["type24_diagnostics"],
        "type24_policy_active": type24_policy_active,
        "body_edit_types_route_consistent": body_edit_types,
        "route_counts": route_counts,
        "checked_pair_history_flags": checked_pair_flags,
        "scan_elapsed_s": hist["elapsed_s"],
    }
    write_json(RESULTS_DIR / "posthistory_diagnostics.json", ph_diag)

    # STEP 5 calibration pair
    logger.info("STEP 5 calibration pair 1509657 / 1509701")
    renderer = make_markdown_renderer()
    t_cal = time.time()
    calib = run_calibration_pair(posts, hist, renderer)
    calib_s = round(time.time() - t_cal, 3)
    write_json(RESULTS_DIR / "calibration_pair.json", calib)
    for q in CALIBRATION_IDS:
        per = calib["per_question"][str(q)]
        logger.info(f"calibration {q}: exact={per['question_exact']} route={per['route']} "
                    f"obs={per['observed']['as_posted_measures']} failed={per['failed_checks']}")
    logger.info(f"calibration_exact={calib['calibration_exact']} (elapsed {calib_s}s)")

    # STEP 6 single-body-revision masks, SHA-ordered sample selection, targeted scans and audit
    logger.info("STEP 6 audit sample selection and targeted scans")
    masks_info = build_candidate_masks(
        posts["arrays"]["qids"], hist["has2"], hist["has5"], hist["has8"], hist["has24"],
        hist["n_type2"], type24_policy_active,
    )
    sample_names = ["primary", "route_consistent_single", "strict_type2_only"]
    sel_map = {name: select_top_n(masks_info["ids"][name], seed=AUDIT_SEED, n=AUDIT_N) for name in sample_names}
    for name in sample_names:
        logger.info(f"audit sample {name}: pool={sel_map[name]['pool_count']} selected={sel_map[name]['audited_count']} "
                    f"audit_ids_fingerprint={sel_map[name]['audit_ids_fingerprint']}")
    union_ids = sorted({int(aid) for s in sel_map.values() for aid in s["audit_ids"]})
    logger.info(f"audit union ids across samples: {len(union_ids)}")

    t_aud = time.time()
    posts_rec = scan_posts_selected(str(posts_path), union_ids, cutoff=CUTOFF)
    logger.info(f"targeted Posts scan: found {len(posts_rec)}/{len(union_ids)} question rows in {time.time() - t_aud:.1f}s")
    hist_rows = scan_posthistory_selected(str(hist_path), union_ids)
    hist_rows_total = sum(len(v) for v in hist_rows.values())
    logger.info(f"targeted PostHistory scan: {len(hist_rows)} post ids, {hist_rows_total} history rows in {time.time() - t_aud:.1f}s")

    primary_audit_ids = sel_map["primary"]["audit_ids"]
    samples: dict[str, dict] = {}
    for name in sample_names:
        sel = sel_map[name]
        comp = compare_audit_ids(
            sel["audit_ids"], posts_rec, hist_rows, renderer, convention="block_only",
            seed=AUDIT_SEED, tol_code=AUDIT_TOL_CODE, tol_raw=AUDIT_TOL_RAW, tol_prose=AUDIT_TOL_PROSE,
        )
        sample_summary = {
            "mask_name": name,
            "mask_definition": masks_info["mask_definitions"][name],
            "requested_n": AUDIT_N,
            "pool_count": sel["pool_count"],
            "pool_fingerprint": sel["pool_fingerprint"],
            "audit_ids": sel["audit_ids"],
            "audit_ids_generated": sel["audit_ids"],
            "audit_ids_fingerprint": sel["audit_ids_fingerprint"],
            "audited_count": comp["audited_count"],
            "agree_count": comp["agree_count"],
            "agree_fraction": comp["agree_fraction"],
            "min_agree_required": AUDIT_MIN_AGREE,
            "gate_passed": comp["gate_passed"],
            "mismatch_ids": comp["mismatch_ids"],
            "mismatch_count": comp["mismatch_count"],
            "mismatches": comp["mismatches"],
            "reason_counts": comp["reason_counts"],
            "missing_posts_ids": comp["missing_posts_ids"],
            "missing_type2_text_ids": comp["missing_type2_text_ids"],
            "identical_audit_ids_to_primary": (sel["audit_ids"] == primary_audit_ids),
            "order_rule": sel["order_rule"],
            "seed": sel["seed"],
            "rows": comp["rows"],
        }
        samples[name] = {"sel": sel, "comp": comp, "summary": sample_summary}
        logger.info(f"audit {name}: audited={comp['audited_count']} agree={comp['agree_count']} "
                    f"gate={comp['gate_passed']} mismatch_ids={comp['mismatch_ids']} reasons={comp['reason_counts']}")

    audit_primary = samples["primary"]["summary"]
    audit_pass = bool(audit_primary["gate_passed"])
    audit_s = round(time.time() - t_aud, 2)

    sensitivity_names = ["route_consistent_single", "strict_type2_only"]
    sensitivity_csv: dict[str, str | None] = {}
    for name in sensitivity_names:
        sel_ids = sel_map[name]["audit_ids"]
        rows = samples[name]["summary"]["rows"]
        if sel_ids != primary_audit_ids:
            rel = f"results/parser_audit_{name}.csv"
            write_csv_rows(ROOT / rel, rows, AUDIT_COLUMNS)
            sensitivity_csv[name] = rel
        else:
            sensitivity_csv[name] = None
    write_csv_rows(RESULTS_DIR / "parser_audit.csv", audit_primary["rows"], AUDIT_COLUMNS)

    audit_sensitivity_json: dict[str, dict] = {}
    for name in sensitivity_names:
        entry = dict(samples[name]["summary"])
        if entry["identical_audit_ids_to_primary"]:
            entry.pop("rows", None)
            entry["rows_omitted_identical_to_primary"] = True
            entry["rows_reference"] = "results/parser_audit.json primary.rows and results/parser_audit.csv"
        else:
            entry["rows_reference"] = sensitivity_csv[name]
        audit_sensitivity_json[name] = entry

    audit_json = {
        "convention": "block_only",
        "seed": AUDIT_SEED,
        "audit_n_requested": AUDIT_N,
        "min_agree_required": AUDIT_MIN_AGREE,
        "tolerances": {"code_block_chars": AUDIT_TOL_CODE, "raw_chars": AUDIT_TOL_RAW, "prose_words": AUDIT_TOL_PROSE},
        "audit_order_rule": sel_map["primary"]["order_rule"],
        "renderer": {"library": "python-markdown", "version": env.get("markdown"), "extensions": ["fenced_code"],
                     "output_format": "html", "reset_per_item": True},
        "mask_definitions": masks_info["mask_definitions"],
        "mask_pool_counts": masks_info["pool_counts"],
        "mask_pool_fingerprints": masks_info["pool_fingerprints"],
        "mask_overlap": masks_info["overlap"],
        "type24_policy_active": type24_policy_active,
        "union_audit_ids_count": len(union_ids),
        "targeted_posts_rows_found": len(posts_rec),
        "targeted_posthistory_rows_returned": hist_rows_total,
        "targeted_posts_missing_ids": [i for i in union_ids if i not in posts_rec],
        "primary": audit_primary,
        "sensitivity": audit_sensitivity_json,
        "audit_ids_fingerprint_primary": audit_primary["audit_ids_fingerprint"],
        "elapsed_s": audit_s,
    }
    write_json(RESULTS_DIR / "parser_audit.json", audit_json)
    logger.info(f"STEP 6 done: primary audit agree={audit_primary['agree_count']}/{audit_primary['audited_count']} "
                f"gate_passed={audit_pass} elapsed={audit_s}s; csv files={['results/parser_audit.csv'] + [v for v in sensitivity_csv.values() if v]}")

    # STEP 7 gates, rule sensitivity and outcome
    logger.info("STEP 7 gate assembly and rule sensitivity")
    prov_checks, provenance_verified = _provenance_checks(prov, ext)
    sens = rule_sensitivity(posts["raw_counts"], posts["noart_counts"], posts["artificial_rows"], posts_meta)
    gates = assemble_gates(
        provenance_verified=provenance_verified,
        provenance_checks=prov_checks,
        calibration_exact=bool(calib["calibration_exact"]),
        calibration_failed_question_ids=calib.get("failed_question_ids", []),
        audit_pass=audit_pass,
        audit_audited_count=int(audit_primary["audited_count"]),
        audit_agree_count=int(audit_primary["agree_count"]),
        protocol_eligible_count=int(posts["noart_counts"]["q_lt"]),
        strict_raw_count=int(posts["raw_counts"]["q_lt"]),
        sensitivity=sens,
    )
    logger.info(f"gates: provenance={gates['provenance_verified']} calibration={gates['calibration_exact']} "
                f"audit={gates['audit_pass']} protocol_count={gates['protocol_count_gate_pass']} "
                f"conjunction={gates['protocol_conjunction']}; outcome={gates['outcome']} verdict={gates['formal_protocol_verdict']}")
    logger.info(f"rule sensitivity: matches_408150={sens['matches_408150']} abs_delta_7={sens['abs_delta_7_from_408157']} "
                f"protocol_variant_matches={sens['protocol_variant_matches_408150']} nonprotocol_matches={len(sens['nonprotocol_variants_matching_408150'])}")

    deviations = build_deviations(prov, ext, posts, ph_diag, calib, audit_primary, gates, sens, env, settings)

    # fingerprints
    fingerprints = {
        "audit_primary_sample": audit_primary["audit_ids_fingerprint"],
        "eligible_question_ids": sample_fingerprint(posts["arrays"]["qids"].tolist()),
        "calibration_ids": sample_fingerprint(list(CALIBRATION_IDS)),
        "census_size": int(len(posts["arrays"]["qids"])),
    }

    runtime = {
        "download_s": round(download_s, 2),
        "extraction_s": round(float((ext.get("record") or {}).get("elapsed_s") or 0.0), 2),
        "posts_scan_s": round(float(posts["elapsed_s"]), 2),
        "posthistory_scan_s": round(float(hist["elapsed_s"]), 2),
        "calibration_s": calib_s,
        "parser_audit_s": audit_s,
        "total_s": round(time.time() - t_start, 2),
        "compute_total_s": round(float(posts["elapsed_s"]) + float(hist["elapsed_s"]) + audit_s + calib_s, 2),
    }

    evidence_files = [
        "results/archive_identity.json", "results/archive_download_record.json", "results/archive_members.json",
        "results/extracted_members.json", "results/xml_split_parts.json", "results/posts_count_rules.json", "results/posts_count_rules.csv",
        "results/posthistory_diagnostics.json", "results/calibration_pair.json", "results/parser_audit.json",
        "results/parser_audit.csv", "results/summary.json", "results/checks.txt", "results/gates_verdict.json",
        "results/settings.json", "results/independent_check.json",
    ] + [v for v in sensitivity_csv.values() if v]

    ctx: dict[str, Any] = {
        "prov_res": prov,
        "ext_res": ext,
        "posts": posts,
        "hist": hist,
        "ph_diag": ph_diag,
        "calib": calib,
        "masks_info": masks_info,
        "samples": samples,
        "audit_primary": audit_primary,
        "audit_json": audit_json,
        "audit_pass": audit_pass,
        "rule_table": rule_table,
        "sensitivity": sens,
        "gates": gates,
        "settings": settings,
        "env": env,
        "deviations": deviations,
        "runtime": runtime,
        "fingerprints": fingerprints,
        "sensitivity_names": sensitivity_names,
        "sensitivity_csv": sensitivity_csv,
        "union_ids_count": len(union_ids),
        "targeted_posts_found": len(posts_rec),
        "targeted_history_rows_total": hist_rows_total,
        "evidence_files": evidence_files,
    }

    checks = build_gate_check_lines(ctx)
    ctx["checks"] = checks
    (RESULTS_DIR / "checks.txt").write_text("\n".join(checks) + "\n", encoding="utf-8")

    summary_json = build_summary_json(ctx)
    write_json(RESULTS_DIR / "summary.json", summary_json)
    gates_verdict = build_gates_verdict_json(ctx)
    write_json(RESULTS_DIR / "gates_verdict.json", gates_verdict)

    full_out = build_full_method_out(ctx, title=title, summary=summary)
    write_json(ROOT / "full_method_out.json", full_out)
    logger.info(f"STEP 8 full_method_out.json written ({ (ROOT / 'full_method_out.json').stat().st_size / 1024:.1f} KB after json indent); total elapsed={runtime['total_s']}s")

    # Release memory before returning.
    for obj in ("samples",):
        pass
    gc.collect()
    return full_out


def main():
    # Optional writer-supplied title/summary files (used if present before the final run).
    title = DEFAULT_TITLE
    summary = DEFAULT_SUMMARY
    tf = ROOT / "results" / "final_title.txt"
    sf = ROOT / "results" / "final_summary.txt"
    if tf.exists():
        title = tf.read_text(encoding="utf-8").strip() or title
    if sf.exists():
        summary = sf.read_text(encoding="utf-8").strip() or summary
    out = run_experiment(title=title, summary=summary)
    outcome = out.get("metadata", {}).get("outcome")
    logger.info(f"finished: outcome={outcome}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
