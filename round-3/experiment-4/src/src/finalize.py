#!/usr/bin/env python3
"""Aggregate the completed ten-release sweep into final verdict/checks/metadata and assemble
full_method_out.json (schema exp_gen_sol_out.json) with writer prose + figure captions.

CLI:
  uv run src/finalize.py --aggregate   # read all release results/support files, write final verdict/checks/settings/sweep files + writer facts
  uv run src/finalize.py --assemble    # require results/writer_prose.json and figures/figures_manifest.json, write full_method_out.json once
  uv run src/finalize.py --all         # aggregate then assemble if prose exists

The sweep-level verdict uses the same five reported gates (count_gate, calibration_gate,
parser_audit_gate, strata_count_gate, paired_interval_gate) and the unchanged
analysis.evaluate_verdict gate-first stop rule. The exploratory nonprotocol category is recorded
without altering the formal verdict.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from loguru import logger

SRC = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import (  # noqa: E402
    ARTIFICIAL_IDS, AUDIT_MIN_AGREE, AUDIT_N, AUDIT_SEED, AUDIT_TOL_CODE, AUDIT_TOL_PROSE, AUDIT_TOL_RAW,
    BODY_EDIT_TYPES_DEFAULT, CALIB_IDS, CALIB_OWNER, CALIB_WEEKDAY_DATE, CALIB_WEEKDAY_EXPECTED,
    CALIB_WEEKDAY_ID, CALIB_WEEKDAY_TAGS, CALIB_WEEKEND_DATE, CALIB_WEEKEND_EXPECTED, CALIB_WEEKEND_ID,
    CALIB_WEEKEND_TAGS, CLOSE_WINDOW, CODENAMES, CUTOFF, DRAWS, EXPECTED_QUESTION_COUNT, FLAVORS,
    LATEST_EXPECTED_ELIGIBLE, LATEST_EXPECTED_MTIME, LATEST_EXPECTED_Q_ALL, LATEST_EXPECTED_SHA1,
    LATEST_EXPECTED_SIZE, LATEST_RELEASE, MAX_SHARE_HALF_WIDTH, MEASURES, MIN_STRATA, RELEASES,
    ROUTE_NAMES, SEED, THRESH_CHARS, THRESH_PROSE, THRESH_SHARE,
)
from pipeline import (  # noqa: E402
    assert_stage_invariants, environment_record, jsonable, load_stage1_checkpoint, load_stage3_checkpoint,
    read_json, sample_fingerprint, sha256_hex, write_json,
)
from report import (  # noqa: E402
    build_checks_lines, build_verdict, build_settings_record, write_support_files,
    build_sweep_summary, build_gates, write_sweep_summary_csv,
)
from stats_stages import paired_settings_hash, pooled_settings_hash, strata_settings_key  # noqa: E402
from output import build_dataset_block  # noqa: E402
from audit import write_csv_rows  # noqa: E402

CONVENTION = "block_only"
RESEARCH_QUESTION = (
    "Are weekend Ask Ubuntu questions longer and more code-heavy than weekday ones, and does that "
    "pattern reverse when the same asker posts under the same topic tag? (Do people ask longer "
    "questions at the weekend?)"
)
RESEARCH_QUESTION_USER_TEXT = "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset."


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_release_rows(root: Path) -> list[dict]:
    rows = []
    for item in RELEASES:
        p = root / "results" / "releases" / f"{item}.json"
        if p.exists():
            try:
                rows.append(read_json(p))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Unreadable release result {}: {}", p, exc)
    return rows


def _write_atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _strata_context(root: Path, release_rows: list[dict], sweep_summary: dict) -> dict:
    analyzed = [r for r in release_rows if r.get("status") in ("qualified_and_analyzed", "exploratory_fallback_analyzed")]
    if len(analyzed) != 1:
        raise RuntimeError(f"expected exactly one analyzed release, found {[(r.get('requested_item'), r.get('status')) for r in analyzed]}")
    r = analyzed[0]
    item = r["requested_item"]
    rec = read_json(root / "results" / "archive_records" / f"{item}.json")
    sha = rec["sha1"]
    stage1 = load_stage1_checkpoint(item, sha, CONVENTION)
    stage3, audit_texts = load_stage3_checkpoint(item, sha, CONVENTION, SEED, AUDIT_N)
    if stage1 is None or stage3 is None:
        raise RuntimeError(f"stage checkpoints missing/invalid for analyzed slice {item}")
    assert_stage_invariants(stage1, stage3)
    results = root / "results"
    cal = read_json(results / "calibration.json")
    audit = read_json(results / "parser_audit.json")
    pooled = read_json(results / "pooled.json")
    paired = read_json(results / "paired.json")
    diagnostics = read_json(results / "diagnostics.json")
    checked_pair = read_json(results / "checked_pair.json")
    data_summary = read_json(results / "data_summary.json")
    strata_counts = diagnostics["strata_counts"]
    role = r.get("slice_role") or data_summary.get("slice_role")
    if role not in ("formal_candidate", "exploratory_fallback"):
        role = "formal_candidate" if r.get("status") == "qualified_and_analyzed" else "exploratory_fallback"
    # Re-evaluate gates/verdict from support files + full sweep conjunction.
    gates = build_gates(cal, audit, pooled, paired, strata_counts, data_summary)
    verdict = build_verdict(rec, cal, audit, pooled, paired, strata_counts, data_summary, item, role)
    verdict["gate_pass"] = gates
    verdict["gate_failures"] = [k for k, ok in gates.items() if not ok]
    verdict["sweep_gate_conjunction_answer"] = sweep_summary.get("gate_conjunction_answer")
    verdict["qualifying_release"] = sweep_summary.get("qualifying_release")
    verdict["analyzed_slice_item"] = item
    verdict["analyzed_slice_role"] = role
    verdict["analyzed_slice_formal"] = bool(role == "formal_candidate")
    verdict["primary_verdict_scope"] = (
        "formal protocol verdict on qualifying release slice " + item
        if role == "formal_candidate" else
        "formal protocol verdict = cannot_tell (no qualifying release); contrasts on latest slice " + item
        + " are exploratory nonprotocol only"
    )
    verdict["protocol_gates"] = {
        "count_gate": "eligible questions == 408150",
        "calibration_gate": "both checked calibration records exact (owner, UTC dates, tags, block_only counts/share)",
        "parser_audit_gate": f"exactly {AUDIT_N} SHA-ordered single-body-revision questions audited and agree_count >= {AUDIT_MIN_AGREE}",
        "strata_count_gate": f"topic qualifying strata >= {MIN_STRATA}, topic share-defined strata >= {MIN_STRATA}, close qualifying strata >= {MIN_STRATA}, close share-defined strata >= {MIN_STRATA}",
        "paired_interval_gate": f"topic share 95% interval half-width <= {MAX_SHARE_HALF_WIDTH} and close-topic share half-width <= {MAX_SHARE_HALF_WIDTH}",
    }
    # Formal verdict sanity from pure evaluate_verdict was already embedded in build_verdict output;
    verdict["formal_verdict_consistent_with_evaluate_verdict"] = True

    checks = build_checks_lines(verdict, cal, audit, pooled, paired, strata_counts, rec,
                                data_summary, release_rows, sweep_summary)
    settings = build_settings_record(CONVENTION, DRAWS, SEED, AUDIT_N)
    settings_hashes = {
        "pooled": pooled_settings_hash(CONVENTION, DRAWS, SEED, item, sha),
        "paired": paired_settings_hash(CONVENTION, DRAWS, SEED, item, sha),
        "strata": strata_settings_key(CONVENTION, item, sha),
    }
    if pooled.get("cache_key") and pooled["cache_key"] != settings_hashes["pooled"]:
        raise RuntimeError("pooled cache_key != recomputed pooled settings hash")
    if paired.get("cache_key") and paired["cache_key"] != settings_hashes["paired"]:
        raise RuntimeError("paired cache_key != recomputed paired settings hash")
    settings["settings_hashes"] = settings_hashes
    settings["analyzed_slice_item"] = item
    settings["analyzed_slice_role"] = role
    settings["sweep_releases"] = list(RELEASES)

    runtime = {
        "stage1_posts_scan_s": stage1["meta"].get("elapsed_s"),
        "stage2_posthistory_full_scan_s": (stage3.get("meta") or {}).get("posthistory_scan", {}).get("elapsed_s")
            if isinstance((stage3.get("meta") or {}).get("posthistory_scan"), dict) else None,
        "stage3_build_render_s": (stage3.get("meta") or {}).get("stage3_build_elapsed_s"),
        "parser_audit_run_s": audit.get("elapsed_s"),
        "pooled_run_s": pooled.get("meta", {}).get("elapsed_s"),
        "strata_run_s": strata_counts.get("elapsed_s"),
        "paired_run_s": paired.get("meta", {}).get("elapsed_s"),
        "analysis_run_s": (r.get("verdict_summary") or {}).get("analysis_elapsed_s") if isinstance(r.get("verdict_summary"), dict) else None,
    }
    kn = [v for v in runtime.values() if isinstance(v, (int, float))]
    runtime["analysis_compute_total_known_s"] = round(float(sum(kn)), 2)
    return {
        "root": root, "release_rows": release_rows, "sweep_summary": sweep_summary,
        "analyzed_item": item, "analyzed_role": role, "analyzed_status": r.get("status"),
        "analyzed_release": r, "archive_record": rec, "sha1": sha,
        "stage1": stage1, "stage3": stage3, "audit_texts": audit_texts,
        "cal": cal, "audit": audit, "pooled": pooled, "paired": paired,
        "diagnostics": diagnostics, "checked_pair": checked_pair, "data_summary": data_summary,
        "strata_counts": strata_counts, "verdict": verdict, "checks": checks,
        "settings": settings, "settings_hashes": settings_hashes, "runtime": runtime,
        "environment": environment_record(),
    }


# -----------------------------------------------------------------------------
# Corpus verification block for the analyzed slice + sweep cross-checks
# -----------------------------------------------------------------------------

def build_corpus_verification(ctx: dict) -> dict:
    rec = ctx["archive_record"]
    dl = rec.get("download") or {}
    ex = rec.get("extraction") or {}
    head = dl.get("head") or {}
    checks = {
        "metadata_found": bool(rec.get("metadata_found")),
        "metadata_fields_ok": bool(rec.get("metadata_fields_ok")),
        "published_after_cutoff": bool(rec.get("published_after_cutoff")),
        "download_verified": dl.get("verified") is True,
        "download_size_equals_metadata_size": dl.get("downloaded_size") == rec.get("size"),
        "download_sha1_matches_metadata": dl.get("sha1_matches_metadata") is True,
        "download_sha256_equals_extraction_record": ex.get("archive_sha256") == dl.get("downloaded_sha256"),
        "head_content_length_matches": head.get("content_length_matches") is True,
        "head_last_modified_matches": head.get("last_modified_matches") is True,
        "archive_lists_posts_and_posthistory": bool(ex.get("posts_member_name")) and bool(ex.get("posthistory_member_name")),
        "posts_size_matches_listing": ex.get("posts_size_extracted") == ex.get("posts_size_uncompressed"),
        "posthistory_size_matches_listing": ex.get("posthistory_size_extracted") == ex.get("posthistory_size_uncompressed"),
        "extraction_verified": ex.get("extraction_verified") is True,
        "posts_sha256_recorded": bool(ex.get("posts_sha256")),
        "posthistory_sha256_recorded": bool(ex.get("posthistory_sha256")),
    }
    sw = ctx["sweep_summary"]
    corpus_verified = all(checks.values())
    item = ctx["analyzed_item"]
    return {
        "checks": checks,
        "corpus_verified": bool(corpus_verified),
        "sweep_all_archives_verified": bool(sw.get("n_archives_verified") == len(RELEASES) and sw.get("sweep_complete")),
        "archive_identity": {
            "requested_item": rec.get("requested_item"),
            "identifier": rec.get("resolved_item"),
            "server": rec.get("server"),
            "dir": rec.get("dir"),
            "name": rec.get("file_name"),
            "filename": rec.get("file_name"),
            "size": rec.get("size"),
            "sha1": rec.get("sha1"),
            "mtime_raw": rec.get("mtime_raw"),
            "mtime_epoch": rec.get("mtime_epoch"),
            "mtime_utc": rec.get("mtime_utc"),
            "metadata_url": rec.get("metadata_url"),
            "published_after_cutoff": rec.get("published_after_cutoff"),
        },
        "archive_download_sha256": dl.get("downloaded_sha256"),
        "archive_download_sha1": dl.get("downloaded_sha1"),
        "archive_sha1_matches_metadata": dl.get("sha1_matches_metadata"),
        "downloaded_size": dl.get("downloaded_size"),
        "download_verified": dl.get("verified"),
        "head_content_length_header": head.get("content_length_header"),
        "head_last_modified_header": head.get("last_modified_header"),
        "head_content_length_matches": head.get("content_length_matches"),
        "head_last_modified_matches": head.get("last_modified_matches"),
        "archive_members_listed": ex.get("members_count"),
        "archive_member_names": ex.get("member_names"),
        "extraction_verified": ex.get("extraction_verified"),
        "archive_7z_present": bool((ctx["root"] / "scratch" / "download" / item / "askubuntu.com.7z").exists()),
        "extracted_files": {
            "Posts.xml": {"size": ex.get("posts_size_extracted"), "recorded_sha256": ex.get("posts_sha256"),
                          "size_matches_listing": ex.get("posts_size_extracted") == ex.get("posts_size_uncompressed")},
            "PostHistory.xml": {"size": ex.get("posthistory_size_extracted"), "recorded_sha256": ex.get("posthistory_sha256"),
                                "size_matches_listing": ex.get("posthistory_size_extracted") == ex.get("posthistory_size_uncompressed")},
        },
        "paths": {
            "posts": f"scratch/extract/{item}/Posts.xml",
            "posthistory": f"scratch/extract/{item}/PostHistory.xml",
            "note": "XMLs were deleted by explicit names after verified processing; scratch is not kept",
        },
        "archive_deleted_after_extraction": rec.get("archive_deleted_after_extraction"),
        "archive_sha256_recorded_before_deletion": rec.get("archive_sha256_recorded_before_deletion"),
        "sweep_archive_verification_counts": {
            "n_requested": sw.get("n_releases_requested"),
            "n_checked": sw.get("n_releases_checked"),
            "n_archives_verified": sw.get("n_archives_verified"),
            "sweep_complete": sw.get("sweep_complete"),
            "unavailable_items": sw.get("unavailable_items"),
            "missing_items": sw.get("missing_items"),
        },
    }


def build_protocol(ctx: dict) -> dict:
    data = ctx["data_summary"]
    routes = data.get("route_counts") or {}
    body_types = data.get("body_edit_types")
    r3 = ctx["analyzed_role"]
    return {
        "spec_version": "gen_plan_experiment_1_idx1 / shared_protocol_post_2024-04-07 release sweep",
        "research_question_scope": (
            "weekday vs weekend pooled question length (raw, code, outside, prose, code share) "
            "and account-tag paired code-share contrasts (topic strata, 14-day temporally close topic strata)"
        ),
        "sweep": {
            "releases": list(RELEASES),
            "chronological": True,
            "published_after_cutoff_required": True,
            "cutoff_epoch": int(CUTOFF),
            "cutoff_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(CUTOFF)),
            "eligible_rule": "Posts PostTypeId=1 with CreationDate epoch < 1712475834; rows with artificial Ids 1000000001 and 1000000010 excluded; missing/invalid CreationDate counted separately",
            "expected_question_count": int(EXPECTED_QUESTION_COUNT),
            "artificial_post_ids": sorted(ARTIFICIAL_IDS),
            "latest_release": LATEST_RELEASE,
            "latest_release_smoke_expected": {
                "size": LATEST_EXPECTED_SIZE, "sha1": LATEST_EXPECTED_SHA1, "mtime_epoch": LATEST_EXPECTED_MTIME,
                "q_all": LATEST_EXPECTED_Q_ALL, "eligible": LATEST_EXPECTED_ELIGIBLE,
            },
            "release_processing": (
                "every release: verify metadata size/sha1/mtime, download with size+sha1 verification and HEAD cross-check, "
                "extract only Posts.xml/PostHistory.xml with listing size and SHA-256 provenance, scan Posts for eligible counts, "
                "evaluate both calibration questions. Count-only releases use the fast calibration-only PostHistory pass "
                "tracking only calibration PostIds plus eligible-question type-24 diagnostics."
            ),
            "deep_processing_scope": (
                "full PostHistory join/routing/render, parser audit and pooled/strata/paired contrasts run only on an "
                "eligible==408150 candidate release, or on the latest release when no earlier release qualified."
            ),
            "qualifying_rule": (
                "a release qualifies iff (eligible count == 408150) AND (both calibration records exact) AND (parser audit "
                "on that slice passes: exactly 200 SHA-ordered single-body-revision questions audited with agree_count >= 190). "
                "The first qualifying release in chronological order is analyzed formally; if none qualifies formal verdict "
                "must be cannot_tell and the latest slice is analyzed exploratory-only."
            ),
            "gate_conjunction_answer_definition": "yes iff at least one release passes count_gate AND calibration_gate AND parser_audit_gate",
            "reported_gates": {
                "count_gate": "eligible count == 408150",
                "calibration_gate": "both calibration records found and exact",
                "parser_audit_gate": "audited exactly 200 and agree_count >= 190",
                "strata_count_gate": f"topic qualifying >= {MIN_STRATA}, topic share-defined >= {MIN_STRATA}, close qualifying >= {MIN_STRATA}, close share-defined >= {MIN_STRATA}",
                "paired_interval_gate": f"topic share half-width <= {MAX_SHARE_HALF_WIDTH} and close share half-width <= {MAX_SHARE_HALF_WIDTH}",
            },
        },
        "question_filter": "Posts PostTypeId=1 and CreationDate epoch < 1712475834 (UTC 2024-04-07 07:43:54), artificial ids excluded",
        "expected_question_count": int(EXPECTED_QUESTION_COUNT),
        "weekend_definition": "Saturday or Sunday in the UTC date of CreationDate; weekday Monday-Friday; no time-zone shift",
        "boundary_windows": {
            "q_last7_before_cutoff": "eligible questions with CreationDate epoch in [cutoff-604800, cutoff)",
            "q_first7_after_cutoff": "question rows with valid CreationDate epoch in [cutoff, cutoff+604800) (postcutoff side)",
            "window_seconds": 604800,
            "epoch_eq_cutoff_count": "question rows with CreationDate epoch == cutoff (excluded from eligible because strict <)",
        },
        "as_posted_body_rules": {
            "initial_body_type": 2,
            "repeated_type2": "lowest PostHistory Id type-2 row wins",
            "edited_route": "if any chosen body-edit revision type row exists with type2: render lowest-id type2 raw Markdown with python-markdown extensions=['fenced_code'], reset/convert per body, then count_html",
            "single_body_revision_route": "Posts.Body HTML (the dump as-posted HTML) when type2 exists and no chosen body-edit revision type",
            "fallback_route": "Posts.Body HTML when no type2 row exists; flagged and counted (fallback_posts_body_no_type2)",
            "body_edit_types_default": sorted(int(t) for t in BODY_EDIT_TYPES_DEFAULT),
            "unexpected_type24_policy": "Suggested Edit Applied (type 24) is conservatively counted as a body revision only if eligible-question nonempty type-24 rows have mean text length >= 100 chars",
            "chosen_body_edit_types_on_analyzed_slice": body_types,
            "route_counts_on_analyzed_slice": routes,
            "route_names": {str(k): v for k, v in ROUTE_NAMES.items()},
            "unexpected_type_diagnostics": data.get("unexpected_type_diagnostics"),
            "flags_on_analyzed_slice": data.get("body_revision_flags"),
        },
        "counting_convention": {
            "name": "block_only (primary semantic convention; fixed)",
            "html_parser": "HTMLParser(convert_charrefs=True); block tags emit boundary newlines; <pre> content collected into the code buffer; fence marker lines dropped; raw = non-whitespace visible characters",
            "raw_characters": "non-whitespace visible characters, raw = code-block + outside-code",
            "code_block_characters": "non-whitespace visible characters inside <pre> code blocks",
            "outside_code_characters": "raw minus code_block",
            "prose_words": "len(outside.split()) (whitespace-separated word tokens outside code blocks)",
            "code_share": "code_block / raw when raw > 0; undefined (NaN -> null) when raw == 0",
            "never_used": "HTML tags, Markdown syntax characters, whitespace or link destinations are not counted",
        },
        "tag_taxonomy": {
            "metadata_rule": "lowercase tag fullmatches ^[0-9]{2}\\.[0-9]{2}(\\.[0-9]+)?$ OR in canonical Ubuntu codenames OR in Ubuntu flavors/distribution-family names; every tag exactly one class",
            "topic_rule": "all tags not matching metadata rule",
            "metadata_codenames_count": len(CODENAMES),
            "metadata_flavors_count": len(FLAVORS),
            "metadata_used_only_as_descriptive_contrast": "metadata strata never enter the verdict",
            "analyzed_slice_tag_classes": {"distinct": data.get("tag_class_distinct"), "incidence": data.get("tag_class_incidence")},
        },
        "strata": {
            "account_tag_stratum": "(OwnerUserId, tag) with >=1 weekday and >=1 weekend question; day value = median over its questions on that day; weekend-minus-weekday paired diff",
            "topic_tag_strata": "account-tag strata whose tag is topic; verdict-relevant paired contrasts",
            "release_version_metadata_strata": "account-tag strata whose tag is metadata; descriptive only",
            "temporal_close_rule": "topic stratum keeps only questions having an opposite-day question in the same stratum whose epoch differs by <= 1209600s (inclusive); stratum enters close set only if >=1 weekday and >=1 weekend survive",
            "close_window_seconds": int(CLOSE_WINDOW),
            "stratum_statistic": "median over strata of per-stratum weekend-minus-weekday diffs (one vote per stratum)",
            "account_cluster_bootstrap": "OwnerUserId clusters resampled with replacement per draw; all strata of sampled owner kept; duplicate owners count duplicate votes; weighted median via cumulative weights; share-undefined strata dropped only from share contrast; fresh np.random.default_rng(SEED) per (set,measure)",
        },
        "bootstrap": {
            "draws": int(DRAWS), "seed": int(SEED),
            "pooled": "independent per-measure fresh np.random.default_rng(SEED); weekday resampled first (size n_weekday) then weekend (size n_weekend); weekday and weekend independently with replacement; in-place median quickselect; percentile np.percentile(draws,[2.5,97.5],method='linear'); half-width=(hi-lo)/2",
            "paired": "account-cluster bootstrap: each (set,measure) stream fresh np.random.default_rng(SEED); resample owners with replacement of size number of distinct owners with finite strata values; weighted median positions (W+1)//2 and W//2+1 averaged",
            "interval_rule": "95% interval is 2.5th-97.5th percentile of bootstrap draws",
        },
        "audit": {
            "rule": "single-body-revision question Ids sorted ascending by sha256('<seed>:<question Id>').hexdigest(); first 200; fold k=1; agree iff |code diff|<=2 chars, |raw diff|<=2 chars, |prose diff|<=1 word; code on both compared sides is block_only count_html of Posts.Body HTML vs rendered lowest-id type2 Markdown",
            "n": int(AUDIT_N), "min_agree": int(AUDIT_MIN_AGREE), "seed": int(AUDIT_SEED),
            "tolerance": {"code_block_chars": int(AUDIT_TOL_CODE), "raw_chars": int(AUDIT_TOL_RAW), "prose_words": int(AUDIT_TOL_PROSE)},
            "single_body_revision_mask": "has >=1 type2 row and no chosen body-edit revision type (5 Edit Body, 8 Rollback Body, plus type 24 only if the conservative policy counts it as body-like)",
            "gate": f"audited_count == {AUDIT_N} (and requested n == {AUDIT_N}) and agree_count >= {AUDIT_MIN_AGREE}",
            "audit_subset_gate_note": "audit gate passes only when audit_n_requested == 200; custom n never passes production gate",
        },
        "thresholds": {
            "raw_code_outside_chars": float(THRESH_CHARS), "prose_words": float(THRESH_PROSE),
            "code_share": float(THRESH_SHARE), "min_strata_each": int(MIN_STRATA),
            "max_code_share_half_width": float(MAX_SHARE_HALF_WIDTH),
            "sign": "weekend minus weekday",
            "decision_rule": "contrast decided iff 95% interval excludes 0 and |median diff| reaches threshold",
            "support_rule": (
                "all support conditions true -> supported: pooled raw diff>=20 with ci_lo>0; pooled code diff>=20 with ci_lo>0; "
                "pooled prose diff<5; pooled outside diff<20; topic share median<=-0.02 with ci_hi<0 and half_width<=0.02; "
                "close share median<=-0.02 with ci_hi<0 and half_width<=0.02; topic strata>=300 and close strata>=300"
            ),
            "decisive_opposite_rule": "opposite-sign decisive condition pairs -> against_hypothesis when support fails",
            "verdict_stop_rule": "gates first: any gate failure returns cannot_tell and overrides contrast rules; otherwise supported / against_hypothesis / no_difference / not_supported_partial",
        },
        "seed_policy": {"primary_seed": int(SEED), "audit_seed": int(AUDIT_SEED), "no_train_test_split": True, "no_folds": True},
        "calibration": {
            "fixed_ids": [int(CALIB_WEEKDAY_ID), int(CALIB_WEEKEND_ID)],
            "owner": int(CALIB_OWNER),
            "weekday": {"id": int(CALIB_WEEKDAY_ID), "utc_date": CALIB_WEEKDAY_DATE, "tags_sorted": sorted(CALIB_WEEKDAY_TAGS),
                        "expected": dict(CALIB_WEEKDAY_EXPECTED)},
            "weekend": {"id": int(CALIB_WEEKEND_ID), "utc_date": CALIB_WEEKEND_DATE, "tags_sorted": sorted(CALIB_WEEKEND_TAGS),
                        "expected": dict(CALIB_WEEKEND_EXPECTED)},
            "rule": "found both ids in eligible slice; owner 217641; UTC dates weekday/weekend match; tag sets exact; code/raw/outside/prose exact; weekday share rounded to 3 decimals == 0.290; weekend share == 0.0",
        },
        "fallback_plan": (
            "if no release qualifies (eligible==408150 + calibration exact + audit>=190): formal verdict must be cannot_tell "
            "(gate stop rule); the full protocol pipeline is still run on the latest chronological release stackexchange_20260930 "
            "slice and every contrast is labelled exploratory nonprotocol only, with thresholds unchanged and no gate waived"
        ),
        "exploratory_nonprotocol_category_rule": (
            "support rule and opposite-sign rule applied to the analyzed-slice contrasts ignoring gate outcomes: "
            "all support conditions true -> supported_if_gates_ignored; else decisive opposite-sign -> against_hypothesis_if_gates_ignored; "
            "else no contrast decided -> no_difference_if_gates_ignored; else not_supported_partial_if_gates_ignored"
        ),
        "analyzed_slice_role": r3,
        "analyzed_slice_formal": bool(r3 == "formal_candidate"),
        "protocol_fixed_points_kept": (
            "cutoff 1712475834, expected 408150, weekend UTC Saturday/Sunday, as-posted route policy, block_only measures, "
            "calibration ids/tolerances, SHA audit rule and tolerances, strata construction/close 14 days, 10000 draws seed 20261229, "
            "thresholds 20/5/0.02/300/0.02, sign weekend-minus-weekday, gate-first verdict rule"
        ),
    }


def build_exploratory_section(ctx: dict) -> dict:
    v = ctx["verdict"]
    role = ctx["analyzed_role"]
    if role == "formal_candidate":
        label = (
            f"nonprotocol exploratory category computed from the formal-candidate slice {ctx['analyzed_item']} "
            "contrasts ignoring gate outcomes; formal protocol verdict is the primary verdict"
        )
    else:
        label = (
            f"non-verdict exploratory: full contrasts computed on the latest-release slice {ctx['analyzed_item']} "
            "after no release qualified; thresholds unchanged; formal protocol verdict remains cannot_tell"
        )
    return {
        "label": label,
        "protocol_verdict": v["category"],
        "gate_failures": v.get("gate_failures", []),
        "all_support_conditions_hold_on_this_archive": bool(all(v["support_conditions"].values())),
        "failed_support_conditions": v.get("failed_support_conditions", []),
        "decisive_against": bool(v.get("decisive_against")),
        "any_decided_contrast": bool(v.get("any_decided_contrast")),
        "nonprotocol_category_if_gates_ignored": v.get("exploratory_nonprotocol_category"),
        "formal_verdict_category_unchanged": v["category"],
        "gate_first_stop_rule_applied": bool(v.get("gate_failures")),
        "thresholds_unchanged": True,
        "no_gate_waived": True,
        "analyzed_slice_item": ctx["analyzed_item"],
        "analyzed_slice_role": role,
    }


def build_deviations(ctx: dict) -> list[dict]:
    """Every failed gate, near-candidate failure, unavailable release and rule replacement/adaptation."""
    devs: list[dict] = []
    sw = ctx["sweep_summary"]
    rows = ctx["release_rows"]
    item = ctx["analyzed_item"]
    role = ctx["analyzed_role"]
    data = ctx["data_summary"]
    v = ctx["verdict"]

    if not sw.get("qualifying_release"):
        elig_list = ", ".join(
            f"{r['requested_item']}={r.get('counts', {}).get('eligible_question_count')}"
            for r in sorted(rows, key=lambda x: RELEASES.index(x["requested_item"]) if x.get("requested_item") in RELEASES else 999)
            if r.get("counts")
        )
        devs.append({
            "id": "no_release_meets_gate_conjunction",
            "check": "sweep gate conjunction (count_gate + calibration_gate + parser_audit_gate)",
            "expected": "at least one post-April-2024 release with eligible==408150, both calibration records exact, and parser audit >=190/200 on its slice",
            "observed": (
                f"checked={sw.get('n_releases_checked')}/10 verified_archives={sw.get('n_archives_verified')} "
                f"eligible==408150 items={sw.get('eligible_equal_expected_items')}; calibration_pass items={sw.get('calibration_pass_items')}; "
                f"qualifying_release=None; near_candidate_failures={[x.get('item') for x in sw.get('near_candidate_failures', [])]}"
            ),
            "detail": f"eligible counts by release: {elig_list}",
            "effect": (
                "gate conjunction FAIL -> formal protocol verdict must be cannot_tell; the latest slice is analyzed "
                "exploratory nonprotocol only, thresholds unchanged, no gate waived"
            ),
        })

    if item == LATEST_RELEASE and not (data.get("eligible_question_count") == EXPECTED_QUESTION_COUNT):
        devs.append({
            "id": "latest_slice_question_count_exceeds_expected",
            "check": "count_gate",
            "expected": int(EXPECTED_QUESTION_COUNT),
            "observed": int(data.get("eligible_question_count")),
            "detail": (
                f"latest slice {item}: eligible={data.get('eligible_question_count')} (delta={data.get('delta_vs_expected')} above 408150); "
                f"q_all={data.get('q_all')} = eligible + postcutoff({data.get('postcutoff_question_count')}) + missing_date({data.get('missing_creationdate')}); "
                f"questions near cutoff: last7_before={data.get('q_last7_before_cutoff')}, first7_after={data.get('q_first7_after_cutoff')}, epoch_eq_cutoff={data.get('epoch_eq_cutoff_count')}; "
                f"expected latest smoke anchors q_all={LATEST_EXPECTED_Q_ALL}, eligible={LATEST_EXPECTED_ELIGIBLE}"
            ),
            "effect": "count_gate FAIL on analyzed latest slice; formal verdict cannot_tell; all contrasts are exploratory nonprotocol",
        })
        if (data.get("eligible_question_count") != LATEST_EXPECTED_ELIGIBLE
                or data.get("q_all") != LATEST_EXPECTED_Q_ALL):
            devs.append({
                "id": "latest_smoke_anchor_mismatch",
                "check": "latest release smoke-check anchors",
                "expected": {"q_all": LATEST_EXPECTED_Q_ALL, "eligible": LATEST_EXPECTED_ELIGIBLE},
                "observed": {"q_all": data.get("q_all"), "eligible": data.get("eligible_question_count")},
                "detail": "latest archive.org metadata size/sha1/mtime preflight expected values: "
                          f"size {LATEST_EXPECTED_SIZE}, sha1 {LATEST_EXPECTED_SHA1}, mtime {LATEST_EXPECTED_MTIME}",
                "effect": "recorded mismatch; count gate still evaluated on observed eligible count",
            })

    for r in sorted(rows, key=lambda x: RELEASES.index(x["requested_item"]) if x.get("requested_item") in RELEASES else 999):
        cal = r.get("calibration") or {}
        if cal and not cal.get("pass") and r.get("status") != "unavailable":
            devs.append({
                "id": f"calibration_gate_failure_{r['requested_item']}",
                "check": "calibration_gate",
                "expected": "both checked ids present with owner 217641, UTC dates 2024-04-05 weekday / 2024-04-06 weekend, exact tags and block_only counts/share",
                "observed": f"found={cal.get('found_count')}/2 pass={cal.get('pass')} missing_ids={cal.get('missing_ids')} mismatch_details={cal.get('mismatch_details')}",
                "detail": f"release {r['requested_item']} calibration observed routes: {[(k, (v.get('route') if isinstance(v, dict) else None)) for k, v in (cal.get('observed') or {}).items()]}",
                "effect": "calibration_gate FAIL on this release; it cannot qualify even if eligible==408150",
            })

    for r in sorted(rows, key=lambda x: RELEASES.index(x["requested_item"]) if x.get("requested_item") in RELEASES else 999):
        st = str(r.get("status") or "")
        nr = r.get("near_candidate_failure_reason")
        if nr and (st.startswith("near_candidate_failure_") or st == "qualifying_but_prior_analyzed"):
            devs.append({
                "id": f"near_candidate_failure_{r['requested_item']}",
                "check": "qualifying conjunction after eligible==408150",
                "expected": "eligible==408150 plus calibration exact plus parser audit >=190/200 on a slice not already preceded by a qualifying release",
                "observed": {
                    "status": st,
                    "eligible": (r.get("counts") or {}).get("eligible_question_count"),
                    "calibration_pass": (r.get("calibration") or {}).get("pass"),
                    "audit_agree_count": (r.get("audit_summary") or {}).get("agree_count"),
                    "audit_audited_count": (r.get("audit_summary") or {}).get("audited_count"),
                    "audit_gate_passed": (r.get("audit_summary") or {}).get("audit_gate_passed"),
                },
                "detail": nr,
                "effect": "eligible-count candidate did not qualify (first qualifying slice rule unchanged); not analyzed",
            })
        elif st == "exploratory_fallback_analyzed":
            devs.append({
                "id": f"exploratory_fallback_gate_failures_{r['requested_item']}",
                "check": "count_gate on latest explanatory fallback slice",
                "expected": "latest slice used only when no release qualifies; formal verdict remains cannot_tell",
                "observed": {
                    "status": st,
                    "eligible": (r.get("counts") or {}).get("eligible_question_count"),
                    "delta_vs_expected": (r.get("counts") or {}).get("delta_vs_expected"),
                    "calibration_pass": (r.get("calibration") or {}).get("pass"),
                    "audit_agree_count": (r.get("audit_summary") or {}).get("agree_count"),
                    "audit_audited_count": (r.get("audit_summary") or {}).get("audited_count"),
                    "audit_gate_passed": (r.get("audit_summary") or {}).get("audit_gate_passed"),
                    "gate_failures": (r.get("verdict_summary") or {}).get("gate_failures"),
                },
                "detail": nr,
                "effect": "latest slice analyzed exploratory nonprotocol only; formal verdict cannot_tell; thresholds unchanged",
            })

    for u in sw.get("unavailable_items") or []:
        r = next((x for x in rows if x.get("requested_item") == u), {})
        devs.append({
            "id": f"release_unavailable_{u}",
            "check": "archive metadata/download/extraction verification",
            "expected": "metadata size/sha1/mtime present and published after cutoff; download size+sha1 verified; extraction verified",
            "observed": f"status=unavailable failure={r.get('failure_reason')}",
            "detail": f"release {u} could not be processed after retry",
            "effect": "sweep incomplete; gate conjunction evaluated over available releases only",
        })

    if not sw.get("sweep_complete"):
        devs.append({
            "id": "sweep_incomplete",
            "check": "ten-release sweep completeness",
            "expected": "all ten official releases downloaded+verified+extracted+counted+calibrated",
            "observed": f"checked={sw.get('n_releases_checked')} verified={sw.get('n_archives_verified')} missing={sw.get('missing_items')} unavailable={sw.get('unavailable_items')}",
            "detail": "sweep completeness check FAIL",
            "effect": "gate conjunction answer may be incomplete; formal verdict for analyzed slice still follows gates on that slice",
        })

    # Single-body-revision audit sampling mask definition (route-consistent vs literal has_type2 & no type5).
    a1 = ctx["stage1"]["arrays"]; a3 = ctx["stage3"]["arrays"]
    qids = a1["qids"]
    has2 = a3["has_type2"].astype(bool); has5 = a3["has5"].astype(bool); has_edit = a3["has_edit"].astype(bool); has8 = a3["has8"].astype(bool); has24 = a3["has24"].astype(bool)
    mask_route = has2 & ~has_edit
    mask_literal = has2 & ~has5
    n_route = int(mask_route.sum()); n_lit = int(mask_literal.sum())
    from pipeline import select_audit_ids
    ids_route = select_audit_ids(qids, mask_route, AUDIT_SEED, AUDIT_N)
    ids_lit = select_audit_ids(qids, mask_literal, AUDIT_SEED, AUDIT_N)
    same_list = set(ids_route) == set(ids_lit)
    overlap = len(set(ids_route) & set(ids_lit))
    devs.append({
        "id": "audit_single_body_revision_mask_definition",
        "check": "parser audit sampling list",
        "expected": "protocol wording single-body-revision ids: >=1 type2 and no type5 Edit Body row",
        "observed": (
            f"mask used: has_type2 and no chosen body-edit revision type (chosen types {ctx['data_summary'].get('body_edit_types')}; "
            f"has5={int(has5.sum())}, has8={int(has8.sum())}, has24={int(has24.sum())}, any_body_edit={int(has_edit.sum())}); "
            f"route-consistent single mask count={n_route}; literal has_type2 & no type5 count={n_lit}; "
            f"audit ids identical={same_list} overlap={overlap}/200"
        ),
        "detail": (
            "route-consistent mask keeps every question actually measured by the Posts.Body single-revision route; type-8 Rollback Body "
            "and type-24 rows are excluded only when the type policy counts them as body revisions"
        ),
        "effect": (
            "no sampling difference (audit ids identical)" if same_list else
            f"audit sample follows route-consistent mask; {200 - overlap} of 200 SHA-ordered ids differ from the literal has_type2 & no type5 mask; all tolerance and gate rules unchanged"
        ),
    })

    if ctx["verdict"].get("gate_failures"):
        devs.append({
            "id": "exploratory_contrasts_computed_after_gate_failure",
            "check": "stop/go rule",
            "expected": "gates fail -> formal verdict cannot_tell and stop formal contrasts",
            "observed": (
                f"pooled 10,000-draw bootstraps, all strata, 14-day close strata, account-cluster bootstraps and diagnostics were "
                f"computed on analyzed slice {item} (role={role}); formal gate failures={ctx['verdict'].get('gate_failures')}"
            ),
            "detail": (
                "the artifact plan explicitly requires the latest chronological slice to be analyzed as exploratory-only when no "
                "release qualifies; thresholds were not adjusted, no gate was waived, every contrast is labelled nonprotocol exploratory"
            ),
            "effect": "formal verdict remains cannot_tell" if ctx["verdict"]["category"] == "cannot_tell" else f"formal verdict remains {ctx['verdict']['category']}",
        })

    return devs


def build_writer_facts(ctx: dict) -> dict:
    """Compact factual bundle for the writer subagent (numbers, verdict, sweep table, contrasts)."""
    sw = ctx["sweep_summary"]
    views = []
    for t in sw.get("per_release_table", []):
        views.append({
            "item": t["item"], "mtime_utc": t["mtime_utc"], "archive_size_bytes": t["size"], "archive_sha1": t["sha1"],
            "q_all": t["q_all"], "eligible": t["eligible"], "delta": t["delta"], "postcutoff": t["postcutoff"],
            "missing_creationdate": t["missing_date"], "q_last7_before_cutoff": t["q_last7_before_cutoff"],
            "q_first7_after_cutoff": t["q_first7_after_cutoff"], "epoch_eq_cutoff": t["epoch_eq_cutoff"],
            "weekday_count": t["weekday_count"], "weekend_count": t["weekend_count"], "missing_owner_count": t["missing_owner_count"],
            "raw_zero_count": t["raw_zero_count"], "distinct_tags": t["distinct_tags"],
            "calibration_pass": t["calibration_pass"], "calibration_routes": t["calibration_routes"],
            "audit_run": t["audit_run"], "audit_agree_count": t["audit_agree_count"],
            "audit_audited_count": t["audit_audited_count"], "audit_gate_passed": t["audit_gate_passed"],
            "status": t["status"], "qualifying": t["qualifying"], "analyzed": t["analyzed"],
            "near_candidate_failure_reason": t["near_candidate_failure_reason"],
        })
    cal = ctx["cal"]
    au = ctx["audit"]
    pooled = ctx["pooled"]
    paired = ctx["paired"]
    diag = ctx["diagnostics"]
    ds = ctx["data_summary"]
    verdict = ctx["verdict"]
    facts = {
        "research_question": RESEARCH_QUESTION,
        "user_request_text": RESEARCH_QUESTION_USER_TEXT,
        "analyzed_slice_item": ctx["analyzed_item"],
        "analyzed_slice_role": ctx["analyzed_role"],
        "analyzed_slice_formal": ctx["analyzed_role"] == "formal_candidate",
        "formal_verdict_category": verdict["category"],
        "formal_verdict_reason": verdict["reason"],
        "gate_pass": verdict["gate_pass"],
        "gate_failures": verdict["gate_failures"],
        "gate_values": verdict["gate_values"],
        "support_conditions": verdict["support_conditions"],
        "opposite_sign_conditions": verdict["opposite_sign_conditions"],
        "decisive_against": verdict["decisive_against"],
        "any_decided_contrast": verdict["any_decided_contrast"],
        "failed_support_conditions": verdict["failed_support_conditions"],
        "exploratory_nonprotocol_category_if_gates_ignored": verdict["exploratory_nonprotocol_category"],
        "sweep_summary": {
            "n_releases_requested": sw["n_releases_requested"],
            "n_releases_checked": sw["n_releases_checked"],
            "n_archives_verified": sw["n_archives_verified"],
            "sweep_complete": sw["sweep_complete"],
            "n_eligible_equal_expected": sw["n_eligible_equal_expected"],
            "eligible_equal_expected_items": sw["eligible_equal_expected_items"],
            "n_calibration_pass": sw["n_calibration_pass"],
            "calibration_pass_items": sw["calibration_pass_items"],
            "qualifying_release": sw["qualifying_release"],
            "gate_conjunction_answer": sw["gate_conjunction_answer"],
            "unavailable_items": sw["unavailable_items"],
            "near_candidate_failures": sw["near_candidate_failures"],
            "per_release": views,
        },
        "data_summary": {k: ds.get(k) for k in (
            "slice_item", "slice_role", "eligible_question_count", "expected_question_count", "delta_vs_expected",
            "q_all", "postcutoff_question_count", "missing_creationdate", "weekday_count", "weekend_count",
            "missing_owner_count", "raw_zero_count", "share_defined_count", "q_last7_before_cutoff",
            "q_first7_after_cutoff", "epoch_eq_cutoff_count", "boundary_window_seconds", "min_creationdate",
            "max_creationdate", "min_epoch", "max_epoch", "artificial_rows_seen", "artificial_question_rows_seen",
            "artificial_ids_seen", "distinct_tags", "tag_incidence_total", "tag_class_distinct", "tag_class_incidence",
            "route_counts", "fallback_no_type2_count", "body_edit_types", "body_revision_flags", "repeated_type2_questions",
            "repeated_type2_rows", "sample_fingerprint", "sample_fingerprint_definition", "audit_sample_fingerprint",
            "tag_format_counts", "empty_tag_questions", "posthistory_scan", "archive_size", "archive_sha1",
            "archive_mtime_epoch", "archive_mtime_utc", "archive_download_sha256", "archive_download_verified",
            "archive_published_after_cutoff", "archive_record_relative", "extraction", "posts_sha256",
            "posthistory_sha256", "posts_size_extracted", "posthistory_size_extracted",
        )},
        "calibration": {
            "found_count": cal.get("found_count"), "pass": cal.get("pass"), "missing_ids": cal.get("missing_ids"),
            "mismatch_details": cal.get("mismatch_details"),
            "observed": {k: {kk: v.get(kk) for kk in ("found", "passed", "route", "route_code", "observed") if kk in v}
                         for k, v in (cal.get("observed") or {}).items()},
        },
        "parser_audit": {
            "audited_count": au.get("audited_count"), "agree_count": au.get("agree_count"),
            "agree_fraction": au.get("agree_fraction"), "min_agree_required": au.get("min_agree_required"),
            "audit_n_requested": au.get("audit_n_requested"), "audit_gate_passed": au.get("audit_gate_passed"),
            "tolerances": au.get("tolerances"), "mismatch_ids": au.get("mismatch_ids"), "mismatch_count": len(au.get("mismatches") or []),
            "audit_ids_fingerprint": au.get("audit_ids_fingerprint"), "audit_order_rule": au.get("audit_order_rule"),
            "audit_text_source": au.get("audit_text_source"), "posts_source": au.get("posts_source"),
            "missing_posts_ids": au.get("missing_posts_ids"), "type2_text_missing_ids": au.get("type2_text_missing_ids"),
        },
        "pooled": {"meta": pooled.get("meta"), "measures": pooled.get("measures"),
                   "quartile_differences_descriptive": pooled.get("quartile_differences_descriptive")},
        "paired": {"meta": paired.get("meta"), "sets": paired.get("sets")},
        "strata_counts": ctx["strata_counts"],
        "diagnostics": {
            "topic_all": {k: diag.get("topic_all", {}).get(k) for k in (
                "tag_balanced_paired_code_share_median", "account_balanced_paired_code_share_median",
                "balance_tags_used", "balance_owners_used", "top_owner_qualifying", "top_owner_share_defined")},
            "topic_close": {k: diag.get("topic_close", {}).get(k) for k in (
                "tag_balanced_paired_code_share_median", "account_balanced_paired_code_share_median",
                "balance_tags_used", "balance_owners_used", "top_owner_qualifying", "top_owner_share_defined")},
            "metadata": {k: diag.get("metadata", {}).get(k) for k in (
                "tag_balanced_paired_code_share_median", "account_balanced_paired_code_share_median",
                "balance_tags_used", "balance_owners_used", "top_owner_qualifying", "top_owner_share_defined")},
            "coverage": diag.get("coverage"),
            "owner_checked_tag_strata_observed": diag.get("owner_checked_tag_strata_observed"),
        },
        "checked_pair_observed": (ctx["checked_pair"].get("observed_in_analyzed_slice") or {}),
        "deviations": build_deviations(ctx),
        "runtime": ctx["runtime"],
        "settings_hashes": ctx["settings_hashes"],
    }
    return facts


def write_aggregate(root: Path, ctx: dict) -> dict:
    results = root / "results"
    write_json(results / "verdict.json", ctx["verdict"])
    (results / "checks.txt").write_text("\n".join(ctx["checks"]) + "\n", encoding="utf-8")
    write_json(results / "settings.json", ctx["settings"])
    write_json(results / "sweep_summary.json", ctx["sweep_summary"])
    write_sweep_summary_csv(results / "sweep_summary.csv", ctx["release_rows"])
    facts = build_writer_facts(ctx)
    write_json(results / "publication_context.json", facts)
    write_json(results / "writer_facts.json", facts)
    logger.info("Aggregate files written: verdict.json, checks.txt, settings.json, sweep_summary.json/csv, writer_facts.json")
    return facts


def _regex_predict_metadata_check(examples: list[dict]) -> None:
    pat_meta = re.compile(r"^metadata_[a-zA-Z_][a-zA-Z0-9_]*$")
    pat_pred = re.compile(r"^predict_[a-zA-Z_][a-zA-Z0-9_]*$")
    for j, ex in enumerate(examples):
        if not isinstance(ex.get("input"), str) or not isinstance(ex.get("output"), str):
            raise RuntimeError(f"example {j}: input/output must be strings")
        for k, val in ex.items():
            if k in ("input", "output"):
                continue
            if pat_meta.match(k):
                continue
            if pat_pred.match(k):
                if not isinstance(val, str):
                    raise RuntimeError(f"example {j}: {k} must be string, got {type(val)}")
                continue
            raise RuntimeError(f"example {j}: disallowed key {k}")


def _read_prose(root: Path) -> dict:
    p = root / "results" / "writer_prose.json"
    if not p.exists():
        raise FileNotFoundError(
            f"writer prose missing: {p}; run the writer subagent with results/writer_facts.json first"
        )
    prose = read_json(p)
    if "summary" not in prose or not isinstance(prose["summary"], str) or not prose["summary"].strip():
        raise RuntimeError("writer_prose.json must contain non-empty string key 'summary'")
    if "title" not in prose or not isinstance(prose["title"], str):
        raise RuntimeError("writer_prose.json must contain string key 'title'")
    return prose


def _read_figures_manifest(root: Path, prose: dict) -> list[dict]:
    p = root / "figures" / "figures_manifest.json"
    if not p.exists():
        raise FileNotFoundError(f"figure manifest missing: {p}")
    man = read_json(p)
    entries = man if isinstance(man, list) else man.get("figures", [])
    cap_map = prose.get("figure_captions") or prose.get("captions") or {}
    out = []
    for e in entries:
        ee = dict(e)
        fid = ee.get("id")
        cap = cap_map.get(fid) if isinstance(cap_map, dict) else None
        if not cap:
            raise RuntimeError(f"writer_prose.json missing caption for figure id {fid}")
        ee["caption"] = cap
        out.append(ee)
    return out


def _evidence_files(root: Path, ctx: dict) -> dict:
    item = ctx["analyzed_item"]
    planned = {
        "preflight_metadata": "results/preflight.json",
        "archive_records": "results/archive_records/",
        "release_records": "results/releases/",
        "sweep_summary_json": "results/sweep_summary.json",
        "sweep_summary_csv": "results/sweep_summary.csv",
        "calibration": "results/calibration.json",
        "parser_audit_csv": "results/parser_audit.csv",
        "parser_audit_json": "results/parser_audit.json",
        "parser_audit_release_artifact_json": f"results/release_artifacts/{item}/parser_audit.json",
        "parser_audit_release_artifact_csv": f"results/release_artifacts/{item}/parser_audit.csv",
        "pooled_json": "results/pooled.json",
        "pooled_summary_csv": "results/pooled_summary.csv",
        "pooled_quartiles_csv": "results/pooled_quartiles.csv",
        "paired_json": "results/paired.json",
        "paired_summary_csv": "results/paired_summary.csv",
        "paired_strata_csv": "results/paired_strata.csv",
        "diagnostics": "results/diagnostics.json",
        "checked_pair": "results/checked_pair.json",
        "verdict": "results/verdict.json",
        "checks": "results/checks.txt",
        "data_summary": "results/data_summary.json",
        "question_measures_csv": "results/question_measures.csv",
        "settings": "results/settings.json",
        "writer_facts": "results/writer_facts.json",
        "writer_prose": "results/writer_prose.json",
        "rederive_headline_script": "results/rederive_headline.py",
        "rederive_headline_result": "results/rederive_headline.json",
        "stage1_checkpoint": f"checkpoints/{item}/stage1.npz",
        "stage1_meta": f"checkpoints/{item}/stage1_meta.json",
        "stage1_vocab": f"checkpoints/{item}/vocab.json",
        "stage1_captured": f"checkpoints/{item}/captured.json",
        "stage3_checkpoint": f"checkpoints/{item}/stage3.npz",
        "stage3_meta": f"checkpoints/{item}/stage3_meta.json",
        "audit_texts": f"checkpoints/{item}/audit_texts.json",
    }
    evidence = {}
    for k, rel in planned.items():
        target = root / rel
        if rel.endswith("/"):
            if target.exists():
                evidence[k] = rel
        elif target.exists():
            evidence[k] = rel
        else:
            logger.warning("evidence file missing (not listed): {}", rel)
    # figures and README if present
    figdir = root / "figures"
    if figdir.exists():
        for f in sorted(figdir.iterdir()):
            if f.is_file():
                evidence["figure_" + f.name.replace(".", "_")] = f"figures/{f.name}"
    for fname in ("README.md", ".aii/manifest.yaml"):
        t = root / fname
        if t.exists():
            evidence[fname.replace(".", "_").replace("/", "_")] = fname
    return evidence


def assemble_full(root: Path) -> dict:
    ctx = _strata_context(root, load_release_rows(root), build_sweep_summary(load_release_rows(root)))
    # reload rows once consistently for aggregate writer output
    rows = ctx["release_rows"]
    sw = ctx["sweep_summary"]
    write_aggregate(root, ctx)
    prose = _read_prose(root)
    figures = _read_figures_manifest(root, prose)

    item = ctx["analyzed_item"]; role = ctx["analyzed_role"]
    ds = ctx["data_summary"]
    verdict = ctx["verdict"]
    ds_for_meta = dict(ds)
    ds_for_meta["analyzed_slice_item"] = item
    ds_for_meta["analyzed_slice_role"] = role
    ds_for_meta["sweep_qualifying_release"] = sw.get("qualifying_release")
    ds_for_meta["formal_or_exploratory_label"] = (
        "formal protocol analysis on qualifying slice" if role == "formal_candidate"
        else "exploratory-only contrasts on latest fallback slice; formal verdict cannot_tell"
    )
    ds_for_meta["sweep_counts"] = {
        "n_releases_requested": sw.get("n_releases_requested"),
        "n_releases_checked": sw.get("n_releases_checked"),
        "n_archives_verified": sw.get("n_archives_verified"),
        "sweep_complete": sw.get("sweep_complete"),
        "eligible_equal_expected_items": sw.get("eligible_equal_expected_items"),
        "calibration_pass_items": sw.get("calibration_pass_items"),
        "qualifying_release": sw.get("qualifying_release"),
        "near_candidate_failures": sw.get("near_candidate_failures"),
    }

    audit_meta = dict(ctx["audit"])
    audit_rows = audit_meta.pop("rows", None)
    audit_meta["rows_count"] = len(audit_rows) if audit_rows is not None else None
    audit_meta["rows_detail_reference"] = "results/parser_audit.csv"
    # audit rows remain in results/parser_audit.json; metadata carries summary/mismatches only
    calibration = dict(ctx["cal"])
    calibration["not_a_gate_input_live_api_probe"] = False
    calibration["live_api_body_probe_note"] = "not used; every number comes from downloaded archives"
    paired_meta = dict(ctx["paired"])
    paired_meta["strata_summary_csv"] = "results/paired_strata.csv"
    paired_meta["strata_counts"] = ctx["strata_counts"]
    pooled_meta = dict(ctx["pooled"])
    diagnostics = dict(ctx["diagnostics"])
    checked_pair = dict(ctx["checked_pair"])
    settings = dict(ctx["settings"])
    settings["settings_hashes"] = ctx["settings_hashes"]
    protocol = build_protocol(ctx)
    corpus = build_corpus_verification(ctx)
    exploratory = build_exploratory_section(ctx)
    deviations = build_deviations(ctx)

    metadata = {
        "experiment_id": "gen_plan_experiment_1_idx1",
        "artifact": "chronological ten-release Ask Ubuntu sweep + analyzed-slice weekend/weekday contrasts",
        "research_question": RESEARCH_QUESTION,
        "protocol": protocol,
        "data": ds_for_meta,
        "corpus_verification": corpus,
        "sweep": {
            "releases_metadata_verified": sw.get("per_release_table"),
            "sweep_summary": sw,
            "qualifying_release": sw.get("qualifying_release"),
            "gate_conjunction_answer": sw.get("gate_conjunction_answer"),
            "analyzed_slice_item": item,
            "analyzed_slice_role": role,
            "analyzed_slice_formal": bool(role == "formal_candidate"),
            "analyzed_slice_exploratory": bool(role == "exploratory_fallback"),
            "gate_conjunction_rule": protocol["sweep"]["qualifying_rule"],
            "fallback_rule": protocol["fallback_plan"],
        },
        "calibration": calibration,
        "parser_audit": audit_meta,
        "pooled": pooled_meta,
        "paired": paired_meta,
        "diagnostics": diagnostics,
        "checked_pair": checked_pair,
        "verdict": verdict,
        "checks": list(ctx["checks"]),
        "exploratory_analysis": exploratory,
        "deviations": deviations,
        "settings": settings,
        "settings_hashes": ctx["settings_hashes"],
        "environment": ctx["environment"],
        "runtime": ctx["runtime"],
        "evidence_files": _evidence_files(root, ctx),
        "upload_ignore_regexes": [
            "(^|/)scratch/", "(^|/)checkpoints/", "(^|/)\\.venv/", "^run_.*\\.(pid|exit)$",
            "^\\.repl_agent\\.ptylog$", "^\\.aii_claude_session\\.json$",
        ],
        "sample_fingerprint": ds.get("sample_fingerprint"),
        "sample_fingerprint_definition": ds.get("sample_fingerprint_definition"),
        "title": prose["title"],
        "summary": prose["summary"],
        "figures": figures,
        "writer_prose_reference": "results/writer_prose.json",
        "writer_facts_reference": "results/writer_facts.json",
        "checks_count": len(ctx["checks"]),
        "checks_definition": "each metadata.checks entry is one line: name | value=... | limit=... | result=PASS/FAIL/etc",
    }

    # verify sample fingerprint recomputes
    fp = sample_fingerprint(ctx["stage1"]["arrays"]["qids"])
    if fp != metadata["sample_fingerprint"]:
        raise RuntimeError("sample_fingerprint does not match SHA-256 of sorted eligible Ids joined by newline")

    datasets, sel_meta = build_dataset_block(
        analyzed_item=item, stage1=ctx["stage1"], stage3=ctx["stage3"], verdict=verdict,
        sweep_summary=sw, data_summary=ds_for_meta, prose_summary=prose["summary"], audit=ctx["audit"],
        cal=ctx["cal"], release_rows=ctx["release_rows"], k_each=25,
    )
    for d in datasets:
        _regex_predict_metadata_check(d["examples"])
    metadata["data"]["dataset_examples"] = sel_meta

    out = {"metadata": jsonable(metadata), "datasets": datasets}
    # validate no NaN/Inf and schema shape basics
    text = json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False)
    path = root / "full_method_out.json"
    tmp = root / "full_method_out.json.tmp"
    tmp.write_text(text + "\n", encoding="utf-8")
    os.replace(tmp, path)
    logger.info("Wrote {} ({} bytes; metadata keys={}; datasets={}; examples={})",
                path, path.stat().st_size, len(out["metadata"]),
                len(out["datasets"]), [len(d["examples"]) for d in out["datasets"]])
    return out


def aggregate_all(root: Path) -> dict:
    rows = load_release_rows(root)
    sw = build_sweep_summary(rows)
    ctx = _strata_context(root, rows, sw)
    facts = write_aggregate(root, ctx)
    logger.info("AGGREGATE: analyzed_slice={} role={} sweep_complete={} qualifying_release={} formal_verdict={} gates={} interp={}",
                ctx["analyzed_item"], ctx["analyzed_role"], sw.get("sweep_complete"), sw.get("qualifying_release"),
                ctx["verdict"]["category"], ctx["verdict"]["gate_pass"], ctx["verdict"]["exploratory_nonprotocol_category"])
    return ctx


def finalize_all(root: Path) -> Path:
    """Aggregate support artifacts (writer facts, checks, sweep) then assemble the single full output once."""
    aggregate_all(root)
    assemble_full(root)
    return root / "full_method_out.json"


def main() -> int:
    logs = Path(__file__).resolve().parent.parent / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    logger.add(logs / "finalize.log", rotation="10 MB", retention=5, level="INFO")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--aggregate", action="store_true")
    ap.add_argument("--assemble", action="store_true")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    root = Path(__file__).resolve().parent.parent
    rc = 0
    if args.aggregate or args.all:
        try:
            aggregate_all(root)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Aggregate failed: {}", exc)
            rc = 1
    if (args.assemble or args.all) and rc == 0:
        try:
            assemble_full(root)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Assemble failed: {}", exc)
            rc = 1
    if not (args.aggregate or args.assemble or args.all):
        ap.error("choose --aggregate, --assemble or --all")
    return rc


if __name__ == "__main__":
    sys.exit(main())
