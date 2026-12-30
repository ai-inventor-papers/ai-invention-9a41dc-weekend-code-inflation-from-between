#!/usr/bin/env python3
"""STEP 8 output builders: checks.txt lines, summary/gates JSON, datasets examples, full_method_out."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import (
    ARCHIVE_BASENAME,
    ARCHIVE_MTIME,
    ARCHIVE_SHA1,
    ARCHIVE_SIZE,
    AUDIT_MIN_AGREE,
    AUDIT_N,
    AUDIT_SEED,
    AUDIT_TOL_CODE,
    AUDIT_TOL_PROSE,
    AUDIT_TOL_RAW,
    CALIBRATION,
    CALIBRATION_IDS,
    EXPECTED_QUESTION_COUNT,
    ITEM_ID,
    REPORTED_STRICT_COUNT,
    SEED,
)
from src.utils import jsonable


def _fmt_bool(v: Any) -> str:
    return "true" if bool(v) else "false"


def build_gate_check_lines(ctx: dict) -> list[str]:
    """One line per gate/check: value, limit, pass/fail (dependency-style)."""
    prov = ctx["prov_res"]
    ext = ctx["ext_res"]
    gates = ctx["gates"]
    calib = ctx["calib"]
    posts = ctx["posts"]
    sens = ctx["sensitivity"]

    ident = prov.get("identity") or {}
    dl = prov.get("download_record") or {}
    extracted = (ext.get("record") or {}).get("extracted") or {}
    prov_value = (
        f"metadata_ok={_fmt_bool(prov.get('metadata_ok'))} "
        f"(size={ident.get('size')}, sha1={ident.get('sha1')}, mtime={ident.get('mtime')}); "
        f"download_ok={_fmt_bool(prov.get('download_ok'))} "
        f"(size={dl.get('size')}, sha1={dl.get('downloaded_sha1')}, sha1_match={_fmt_bool(dl.get('sha1_matches_expected'))}); "
        f"extract_ok={_fmt_bool(ext.get('extract_ok'))} "
        f"(sizes_match_listing={_fmt_bool((ext.get('record') or {}).get('sizes_match_listing'))}, "
        f"Posts sha256={(extracted.get('Posts.xml') or {}).get('sha256')}, "
        f"PostHistory sha256={(extracted.get('PostHistory.xml') or {}).get('sha256')})"
    )
    lines = [
        f"provenance_verified | value={prov_value} | limit=metadata size={ARCHIVE_SIZE} sha1={ARCHIVE_SHA1} "
        f"mtime={ARCHIVE_MTIME}; downloaded size and SHA-1 match; extracted sizes match 7z listing and SHA-256 recorded | "
        f"result={'PASS' if gates['provenance_verified'] else 'FAIL'}",
        f"calibration_exact | value={_calibration_value(calib)} | limit=both checked questions 1509657 and 1509701 "
        f"reproduce fixed tuples (date, weekday/weekend label, owner 217641, tags, only type-2 body revision, as-posted route, "
        f"code/raw/outside/prose integers, share rounded to 3 decimals) | result={'PASS' if gates['calibration_exact'] else 'FAIL'}",
        f"parser_audit_primary | value=agree={ctx['audit_primary']['agree_count']}/{ctx['audit_primary']['audited_count']} "
        f"requested_n={AUDIT_N} pool={ctx['audit_primary']['pool_count']} "
        f"tolerances code<={AUDIT_TOL_CODE} raw<={AUDIT_TOL_RAW} prose<={AUDIT_TOL_PROSE} "
        f"mismatch_ids={ctx['audit_primary']['mismatch_ids']} | limit=audited_count=={AUDIT_N} and agree_count>={AUDIT_MIN_AGREE} | "
        f"result={'PASS' if gates['audit_pass'] else 'FAIL'}",
        f"question_count_protocol_gate | value=protocol_eligible={gates['protocol_eligible_count']} "
        f"(strict raw before artificial exclusion={gates['strict_observed_count']}, delta vs reported {REPORTED_STRICT_COUNT}="
        f"{gates['strict_observed_count'] - REPORTED_STRICT_COUNT}) | limit=protocol eligible (PostTypeId=1, epoch<1712475834, "
        f"excluding artificial Ids 1000000001 and 1000000010) exactly {EXPECTED_QUESTION_COUNT} | "
        f"result={'PASS' if gates['protocol_count_gate_pass'] else 'FAIL'}",
        f"rule_sensitivity_variants | value=matches_408150={_fmt_matches(sens['matches_408150'])}; "
        f"abs_delta_7_from_408157={_fmt_matches(sens['abs_delta_7_from_408157'])}; "
        f"protocol_variant_matches_408150={_fmt_bool(sens['protocol_variant_matches_408150'])}; "
        f"nonprotocol_matches={len(sens['nonprotocol_variants_matching_408150'])}; "
        f"calendar_day_matches={len(sens['calendar_day_variants_matching_408150'])} | "
        f"limit=all listed rule variants reported beside 408,157 with raw and artificial-excluded counts, labelled protocol "
        f"vs nonprotocol | result=PASS",
        f"formal_verdict_stop_rule | value=category={gates['formal_protocol_verdict']} outcome={gates['outcome']} "
        f"gate_failures={gates['gate_failures']} | limit=question count exact 408,150, both calibration records exact, "
        f"parser audit >=190; any gate failure returns cannot_tell; contrast/bootstraps not run in this piece | result=APPLIED",
    ]
    return lines


def _calibration_value(calib: dict) -> str:
    parts = []
    for qid in CALIBRATION_IDS:
        per = calib["per_question"][str(qid)]
        checks = per["checks"]
        n_true = sum(1 for v in checks.values() if v)
        obs = per["observed"]["as_posted_measures"]
        parts.append(
            f"{qid}: checks_true={n_true}/{len(checks)} failed={per['failed_checks']} "
            f"route={per['route']} obs(code={obs['code']},raw={obs['raw']},outside={obs['outside']},"
            f"prose={obs['prose']},share={obs['share']})"
        )
    return "; ".join(parts)


def _fmt_matches(items: list[dict]) -> str:
    if not items:
        return "[]"
    return "[" + "; ".join(f"{m['rule']}/{m['variant']}={m['count']}({m['category']})" for m in items) + "]"


def build_summary_json(ctx: dict) -> dict:
    """Compact results/summary.json with the key numbers and verdict."""
    gates = ctx["gates"]
    calib = ctx["calib"]
    audit_primary = ctx["audit_primary"]
    posts = ctx["posts"]
    sens = ctx["sensitivity"]
    sens_small = {k: v for k, v in sens.items() if k != "artificial_rows"}
    return {
        "experiment_id": "gen_plan_experiment_3_idx3",
        "release": ITEM_ID,
        "outcome": gates["outcome"],
        "formal_protocol_verdict": gates["formal_protocol_verdict"],
        "verdict_basis": gates["verdict_basis"],
        "outcome_meaning": gates["verdict_note"],
        "gate_booleans": {
            "provenance_verified": gates["provenance_verified"],
            "calibration_exact": gates["calibration_exact"],
            "audit_pass": gates["audit_pass"],
            "measurement_route_pass": gates["measurement_route_pass"],
            "protocol_count_gate_pass": gates["protocol_count_gate_pass"],
            "protocol_conjunction": gates["protocol_conjunction"],
        },
        "gate_failures": gates["gate_failures"],
        "counts": {
            "protocol_eligible_count": gates["protocol_eligible_count"],
            "strict_raw_count": gates["strict_observed_count"],
            "reported_strict_count": REPORTED_STRICT_COUNT,
            "required_protocol_count": EXPECTED_QUESTION_COUNT,
            "strict_raw_delta_vs_reported": gates["strict_observed_count"] - REPORTED_STRICT_COUNT,
            "protocol_eligible_delta_vs_required": gates["protocol_eligible_count"] - EXPECTED_QUESTION_COUNT,
            "raw_rule_counts": posts["raw_counts"],
            "noart_rule_counts": posts["noart_counts"],
            "artificial_rows_count": len(posts["artificial_rows"]),
            "eligible_weekday_count": posts["meta"]["weekday_count"],
            "eligible_weekend_count": posts["meta"]["weekend_count"],
        },
        "calibration": {
            "calibration_exact": calib["calibration_exact"],
            "failed_question_ids": calib["failed_question_ids"],
            "failed_checks": calib["failed_checks"],
            "per_question_observed": {
                str(q): {
                    "route": calib["per_question"][str(q)]["route"],
                    "observed_measures": calib["per_question"][str(q)]["observed"]["as_posted_measures"],
                    "question_exact": calib["per_question"][str(q)]["question_exact"],
                }
                for q in CALIBRATION_IDS
            },
        },
        "parser_audit": {
            "primary": {
                "audited_count": audit_primary["audited_count"],
                "agree_count": audit_primary["agree_count"],
                "agree_fraction": audit_primary["agree_fraction"],
                "gate_passed": audit_primary["gate_passed"],
                "pool_count": audit_primary["pool_count"],
                "audit_ids_fingerprint": audit_primary["audit_ids_fingerprint"],
                "mismatch_ids": audit_primary["mismatch_ids"],
                "mismatch_count": audit_primary["mismatch_count"],
                "reason_counts": audit_primary["reason_counts"],
            },
            "sensitivity": {
                name: {
                    "pool_count": ctx["samples"][name]["sel"]["pool_count"],
                    "audited_count": ctx["samples"][name]["comp"]["audited_count"],
                    "agree_count": ctx["samples"][name]["comp"]["agree_count"],
                    "gate_passed": ctx["samples"][name]["comp"]["gate_passed"],
                    "mismatch_ids": ctx["samples"][name]["comp"]["mismatch_ids"],
                    "identical_audit_ids_to_primary": (
                        ctx["samples"][name]["sel"]["audit_ids"] == ctx["audit_primary"]["audit_ids"]
                    ),
                }
                for name in ctx["sensitivity_names"]
            },
        },
        "rule_sensitivity": sens_small,
        "deviations_count": len(ctx["deviations"]),
        "settings_sha256": ctx["settings"].get("settings_sha256"),
        "runtime": ctx["runtime"],
        "evidence_files": ctx["evidence_files"],
    }


def build_gates_verdict_json(ctx: dict) -> dict:
    gates = ctx["gates"]
    sens = ctx["sensitivity"]
    calib = ctx["calib"]
    audit_primary = ctx["audit_primary"]
    posts = ctx["posts"]
    return {
        **gates,
        "count_rule_table": ctx["rule_table"],
        "rule_sensitivity": {k: v for k, v in sens.items() if k != "artificial_rows"},
        "artificial_rows": posts["artificial_rows"],
        "calibration_failed_details": calib["mismatch_details"],
        "parser_audit_primary_summary": {
            "audited_count": audit_primary["audited_count"],
            "agree_count": audit_primary["agree_count"],
            "agree_fraction": audit_primary["agree_fraction"],
            "gate_passed": audit_primary["gate_passed"],
            "audit_ids_fingerprint": audit_primary["audit_ids_fingerprint"],
            "mismatch_ids": audit_primary["mismatch_ids"],
            "reason_counts": audit_primary["reason_counts"],
        },
        "checked_gate_inputs": {
            "provenance_verified": gates["provenance_verified"],
            "calibration_exact": gates["calibration_exact"],
            "audit_pass": gates["audit_pass"],
            "protocol_count_gate_pass": gates["protocol_count_gate_pass"],
        },
    }


# ---------------------------------------------------------------------------
# datasets examples (exp_gen_sol_out shape: input/output strings + metadata_*/predict_* strings)
# ---------------------------------------------------------------------------

def _json_str(obj: Any) -> str:
    return json.dumps(jsonable(obj), ensure_ascii=True, sort_keys=True)


def build_examples(ctx: dict, summary_text: str) -> list[dict]:
    calib = ctx["calib"]
    audit_primary = ctx["audit_primary"]
    gates = ctx["gates"]
    examples: list[dict] = []

    examples.append({
        "input": "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.",
        "output": summary_text,
        "predict_outcome": gates["outcome"],
        "predict_formal_protocol_verdict": gates["formal_protocol_verdict"],
        "predict_calibration_exact": _fmt_bool(gates["calibration_exact"]),
        "predict_parser_audit_pass": _fmt_bool(gates["audit_pass"]),
        "predict_protocol_count_gate_pass": _fmt_bool(gates["protocol_count_gate_pass"]),
        "predict_protocol_conjunction": _fmt_bool(gates["protocol_conjunction"]),
        "metadata_experiment_id": "gen_plan_experiment_3_idx3",
        "metadata_release": ITEM_ID,
        "metadata_sample_fingerprint": ctx["fingerprints"]["audit_primary_sample"],
        "metadata_protocol_eligible_count": str(gates["protocol_eligible_count"]),
        "metadata_strict_raw_count": str(gates["strict_observed_count"]),
        "metadata_reported_strict_count": str(REPORTED_STRICT_COUNT),
        "metadata_expected_question_count": str(EXPECTED_QUESTION_COUNT),
    })

    for qid in CALIBRATION_IDS:
        per = calib["per_question"][str(qid)]
        exp = per["expected"]
        obs = per["observed"]
        output_obj = {
            "question_id": int(qid),
            "as_posted_route": obs["as_posted_route"],
            "observed_measures": obs["as_posted_measures"],
            "share_rounded3": obs["as_posted_share_rounded3"],
            "expected_measures": exp["expected_measures"],
            "deltas": per["deltas"],
            "history_type_counts": obs["history"]["type_counts"],
            "only_type2_body_revision": obs["history"]["only_type2_body_revision"],
            "owner_user_id": obs["OwnerUserId"],
            "utc_date": obs["UTC_date"],
            "weekday_label": obs["weekday_label"],
            "tags": obs["tags"],
            "failed_checks": per["failed_checks"],
            "question_exact": per["question_exact"],
        }
        examples.append({
            "input": (
                f"Calibration question Id {qid} (expected {exp['expected_weekday_label']} UTC date "
                f"{exp['expected_utc_date']}, OwnerUserId {exp['expected_owner']}, tags "
                f"{','.join(exp['expected_tags'])}): report the block_only as-posted body counts, "
                f"code share rounded to 3 decimals, PostHistory body-revision types and calibration checks."
            ),
            "output": _json_str(output_obj),
            "predict_question_exact": _fmt_bool(per["question_exact"]),
            "predict_calibration_exact": _fmt_bool(calib["calibration_exact"]),
            "predict_code_block_characters": str(obs["as_posted_measures"]["code"]),
            "predict_raw_characters": str(obs["as_posted_measures"]["raw"]),
            "predict_outside_code_characters": str(obs["as_posted_measures"]["outside"]),
            "predict_prose_words": str(obs["as_posted_measures"]["prose"]),
            "predict_share_rounded3": str(obs["as_posted_share_rounded3"]),
            "metadata_question_id": str(qid),
            "metadata_as_posted_route": obs["as_posted_route"],
            "metadata_utc_date": str(obs["UTC_date"]),
            "metadata_weekday_label": str(obs["weekday_label"]),
            "metadata_owner_user_id": str(obs["OwnerUserId"]),
            "metadata_tags": ",".join(obs["tags"]),
            "metadata_history_type_counts": _json_str(obs["history"]["type_counts"]),
        })

    # One actual count-rule record for every listed rule variant (raw and artificial-excluded counts).
    for rr in ctx.get("rule_table", []):
        rule_out = {
            "rule_name": rr["rule_name"],
            "definition": rr["definition"],
            "category": rr["category"],
            "category_excluding_artificial_ids": rr["category_excluding_artificial_ids"],
            "protocol_variant": rr["protocol_variant"],
            "count_all_rows": rr["count_all_rows"],
            "count_excluding_artificial_ids": rr["count_excluding_artificial_ids"],
            "delta_vs_408157": rr["delta_vs_408157"],
            "delta_vs_408150": rr["delta_vs_408150"],
            "equals_408150": rr["equals_408150"],
            "abs_delta_7": rr["abs_delta_7"],
        }
        examples.append({
            "input": (
                f"Question-count rule {rr['rule_name']} ({rr['definition']}): report the question-row count "
                f"over all rows and after excluding artificial ids, deltas against 408157 and 408150, "
                f"equals-408150 and absolute-delta-seven flags, and the protocol or nonprotocol category."
            ),
            "output": _json_str(rule_out),
            "predict_count_all_rows": str(rr["count_all_rows"]),
            "predict_count_excluding_artificial_ids": str(rr["count_excluding_artificial_ids"]),
            "predict_delta_vs_408157": str(rr["delta_vs_408157"]),
            "predict_delta_vs_408150": str(rr["delta_vs_408150"]),
            "predict_equals_408150": _fmt_bool(rr["equals_408150"]),
            "predict_abs_delta_7": _fmt_bool(rr["abs_delta_7"]),
            "metadata_rule_name": rr["rule_name"],
            "metadata_category": rr["category"],
            "metadata_protocol_variant": _fmt_bool(rr["protocol_variant"]),
        })

    examples.append({
        "input": (
            f"Parser audit (seed={AUDIT_SEED}, N={AUDIT_N}, order by SHA-256('{AUDIT_SEED}:<question Id>') ascending, "
            f"single-body-revision primary mask, tolerances code<={AUDIT_TOL_CODE} raw<={AUDIT_TOL_RAW} "
            f"prose<={AUDIT_TOL_PROSE}): report audited count, agreements, mismatch ids and the >=190 gate."
        ),
        "output": _json_str({
            "audited_count": audit_primary["audited_count"],
            "agree_count": audit_primary["agree_count"],
            "agree_fraction": audit_primary["agree_fraction"],
            "min_agree_required": AUDIT_MIN_AGREE,
            "gate_passed": audit_primary["gate_passed"],
            "pool_count": audit_primary["pool_count"],
            "audit_ids_fingerprint": audit_primary["audit_ids_fingerprint"],
            "mismatch_ids": audit_primary["mismatch_ids"],
            "mismatch_reasons": audit_primary["reason_counts"],
            "audit_ids_first5": audit_primary["audit_ids"][:5],
        }),
        "predict_audit_gate_passed": _fmt_bool(audit_primary["gate_passed"]),
        "predict_agree_count": str(audit_primary["agree_count"]),
        "predict_audited_count": str(audit_primary["audited_count"]),
        "metadata_seed": str(AUDIT_SEED),
        "metadata_audit_n": str(AUDIT_N),
        "metadata_audit_ids_fingerprint": audit_primary["audit_ids_fingerprint"],
    })

    # Sensitivity-mask audit summaries: compare the primary mask with the two alternative masks.
    sens_json = ctx.get("audit_json", {}).get("sensitivity", {})
    if sens_json:
        mask_out = {}
        for name in ["primary"] + list(sens_json.keys()):
            entry = audit_primary if name == "primary" else sens_json[name]
            mask_out[name] = {
                "mask_name": entry.get("mask_name", name),
                "pool_count": entry["pool_count"],
                "audited_count": entry["audited_count"],
                "agree_count": entry["agree_count"],
                "agree_fraction": entry["agree_fraction"],
                "gate_passed": entry["gate_passed"],
                "audit_ids_fingerprint": entry["audit_ids_fingerprint"],
                "identical_audit_ids_to_primary": entry.get("identical_audit_ids_to_primary"),
            }
        examples.append({
            "input": (
                "Parser audit sensitivity masks (primary has type-2 and no type-5/8; route_consistent_single additionally "
                "excludes body-like type-24 only when its policy is active; strict_type2_only also requires one type-2 row): "
                "report pool count, audited count, agreements, gate result and whether each selects the primary sample."
            ),
            "output": _json_str(mask_out),
            "predict_primary_agree_count": str(audit_primary["agree_count"]),
            "predict_all_masks_same_sample_and_agree": _fmt_bool(
                all(entry["audit_ids_fingerprint"] == audit_primary["audit_ids_fingerprint"]
                    and entry["agree_count"] == audit_primary["agree_count"]
                    for entry in sens_json.values())
            ),
            "metadata_sensitivity_mask_names": ",".join(sens_json.keys()),
            "metadata_primary_pool_count": str(audit_primary["pool_count"]),
        })

    # Every actual primary audit row is a measurement-record example.
    rows = audit_primary.get("rows", [])
    for row in rows:
        out_obj = {k: row[k] for k in (
            "html_raw", "html_code", "html_outside", "html_prose", "html_share",
            "md_raw", "md_code", "md_outside", "md_prose", "md_share",
            "diff_code", "diff_raw", "diff_outside", "diff_prose", "diff_share",
            "agree", "mismatch_reason",
        )}
        examples.append({
            "input": (
                f"Audit item question Id {row['question_id']} (sha256 order key {row['sha256_order_key']}): "
                f"count Posts.Body HTML and rendered lowest-Id type-2 Markdown under block_only; report both count "
                f"vectors, differences and tolerance agreement."
            ),
            "output": _json_str(out_obj),
            "predict_agree": _fmt_bool(row["agree"]),
            "predict_diff_code": str(row["diff_code"]),
            "predict_diff_raw": str(row["diff_raw"]),
            "predict_diff_prose": str(row["diff_prose"]),
            "predict_html_raw": str(row["html_raw"]),
            "predict_html_code": str(row["html_code"]),
            "predict_md_raw": str(row["md_raw"]),
            "predict_md_code": str(row["md_code"]),
            "metadata_question_id": str(row["question_id"]),
            "metadata_sha256_order_key": str(row["sha256_order_key"]),
            "metadata_mismatch_reason": str(row["mismatch_reason"]),
        })
    return examples


def build_full_method_out(ctx: dict, title: str, summary: str) -> dict:
    """Full exp_gen_sol_out-compatible object: metadata holds all plan blocks; datasets holds examples."""
    gates = ctx["gates"]
    calib = ctx["calib"]
    posts = ctx["posts"]
    hist_diag = ctx["ph_diag"]
    audit_full = ctx["audit_json"]
    audit_primary = ctx["audit_primary"]
    sens = ctx["sensitivity"]
    prov = ctx["prov_res"]
    ext = ctx["ext_res"]

    prov_block = {
        "metadata_ok": prov["metadata_ok"],
        "download_ok": prov["download_ok"],
        "extract_ok": ext["extract_ok"],
        "provenance_verified": gates["provenance_verified"],
        "provenance_checks": gates["provenance_checks"],
        "archive_identity": prov.get("identity") or {},
        "archive_download_record": prov.get("download_record") or {},
        "extraction_record": {
            "members_total": (ext.get("record") or {}).get("members_total"),
            "target_members": (ext.get("record") or {}).get("target_members"),
            "extracted": (ext.get("record") or {}).get("extracted"),
            "sizes_match_listing": (ext.get("record") or {}).get("sizes_match_listing"),
            "cleanup": (ext.get("record") or {}).get("cleanup"),
            "extraction_method": (ext.get("record") or {}).get("extraction_method"),
            "extracted_dir": (ext.get("record") or {}).get("extracted_dir"),
            "xml_split_parts": (ext.get("record") or {}).get("xml_split_parts"),
        },
    }

    count_rules_block = {
        "rule_table": ctx["rule_table"],
        "rule_table_columns": list(ctx["rule_table"][0].keys()) if ctx["rule_table"] else [],
        "raw_counts": posts["raw_counts"],
        "noart_counts": posts["noart_counts"],
        "artificial_rows": posts["artificial_rows"],
        "posts_scan_meta": posts["meta"],
        "tag_format_by_calibration": posts.get("tag_format_by_calibration"),
    }

    # parser audit: summary + ids + fingerprints + mismatch rows; full rows live in results/parser_audit.json
    audit_block = {
        "convention": audit_full["convention"],
        "seed": AUDIT_SEED,
        "audit_n_requested": AUDIT_N,
        "min_agree_required": AUDIT_MIN_AGREE,
        "tolerances": audit_full["tolerances"],
        "audit_order_rule": audit_full["audit_order_rule"],
        "renderer": audit_full["renderer"],
        "audited_count": audit_primary["audited_count"],
        "agree_count": audit_primary["agree_count"],
        "agree_fraction": audit_primary["agree_fraction"],
        "audit_gate_passed": audit_primary["gate_passed"],
        "pool_count": audit_primary["pool_count"],
        "pool_fingerprint": audit_primary["pool_fingerprint"],
        "audit_ids_generated": audit_primary["audit_ids"],
        "audit_ids": audit_primary["audit_ids"],
        "audit_ids_fingerprint": audit_primary["audit_ids_fingerprint"],
        "mismatch_ids": audit_primary["mismatch_ids"],
        "mismatch_count": audit_primary["mismatch_count"],
        "mismatches": audit_primary["mismatches"],
        "reason_counts": audit_primary["reason_counts"],
        "mask_definition_primary": ctx["masks_info"]["mask_definitions"]["primary"],
        "mask_pool_counts": ctx["masks_info"]["pool_counts"],
        "mask_pool_fingerprints": ctx["masks_info"]["pool_fingerprints"],
        "sensitivity": {
            name: {
                k: v for k, v in ctx["samples"][name]["summary"].items()
                if k not in ("rows", "audit_ids_generated")
            }
            for name in ctx["sensitivity_names"]
        },
        "sensitivity_samples_identical_audit_ids_to_primary": {
            name: ctx["samples"][name]["sel"]["audit_ids"] == audit_primary["audit_ids"]
            for name in ctx["sensitivity_names"]
        },
        "union_audit_ids_count": ctx["union_ids_count"],
        "union_posts_rows_found": ctx["targeted_posts_found"],
        "union_posthistory_rows_returned": ctx["targeted_history_rows_total"],
        "rows_detail_reference": {
            "json": "results/parser_audit.json",
            "primary_csv": "results/parser_audit.csv",
            "sensitivity_csv": {name: ctx["sensitivity_csv"].get(name) for name in ctx["sensitivity_names"]},
        },
        "elapsed_s": ctx["runtime"].get("parser_audit_s"),
    }

    full_metadata = {
        "experiment_id": "gen_plan_experiment_3_idx3",
        "research_question": (
            "On the 2026-09-30 Ask Ubuntu dump, do the two check questions reproduce their exact expected body counts "
            "and does a 200-question parser check pass, while no boundary or artificial-post rule turns 408,157 "
            "questions into the required 408,150?"
        ),
        "user_request": "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.",
        "title": title,
        "summary": summary,
        "protocol_source": "shared_protocol verbatim constants for 2026-09-30 slice; only archive identity changed",
        "protocol": {
            "release_item": ITEM_ID,
            "archive_file": ARCHIVE_BASENAME,
            "archive_name_in_metadata": (prov.get("identity") or {}).get("name"),
            "archive_size_bytes": ARCHIVE_SIZE,
            "archive_sha1": ARCHIVE_SHA1,
            "archive_mtime": ARCHIVE_MTIME,
            "question_filter": "Posts PostTypeId=1 and epoch(CreationDate) < 1712475834 (2024-04-07 07:43:54 UTC), "
                               "excluding artificial Ids 1000000001 and 1000000010",
            "weekend_definition": "Saturday or Sunday in UTC date of CreationDate; weekday Monday-Friday",
            "as_posted_body_rules": "lowest-Id PostHistoryTypeId=2 row is the as-posted source; Posts.Body HTML when that "
                                   "type-2 row is the only body revision (no type 5 or 8); otherwise render lowest-Id type-2 "
                                   "Markdown with python-markdown fenced_code; fallback Posts.Body HTML flagged when no type2",
            "counting_convention": "block_only (block boundaries outside pre only; fence-line removal; HTML entities "
                                   "decoded once after XML decoding); raw=non-whitespace visible chars; code-block=non-whitespace "
                                   "chars inside pre; outside-code=raw-code-block; prose=whitespace-separated tokens outside pre; "
                                   "code share=code-block/raw when raw>0",
            "calibration_expectations": {str(q): CALIBRATION[q] for q in CALIBRATION_IDS},
            "parser_audit": {"seed": AUDIT_SEED, "n": AUDIT_N, "min_agree": AUDIT_MIN_AGREE,
                             "tol_code": AUDIT_TOL_CODE, "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE,
                             "order": "SHA-256('<seed>:<question Id>') ascending, ties by Id"},
            "bootstrap": {"draws": 10000, "seed": SEED, "close_window_seconds": 1209600, "run": False,
                          "note": "fixed protocol bootstrap/threshold points copied for consistency; no contrast run here"},
            "thresholds": {"raw_code_outside_chars": 20.0, "prose_words": 5.0, "code_share": 0.02,
                           "min_strata_each": 300, "max_share_half_width": 0.02, "max_pooled_chars_half_width": 20.0},
            "gate_rule": "question count must equal exactly 408,150; both calibration records exact; parser audit >=190 "
                         "agreements; any gate failure returns cannot_tell; with gates passing contrast conditions decide "
                         "support/against/no_difference, but this piece runs no contrast",
        },
        "settings": ctx["settings"],
        "environment": ctx["env"],
        "settings_hashes": ctx["settings"].get("settings_hashes", {}),
        "data": {
            **posts["meta"],
            "protocol_eligible_count": posts["noart_counts"]["q_lt"],
            "raw_strict_count": posts["raw_counts"]["q_lt"],
            "raw_rule_counts": posts["raw_counts"],
            "noart_rule_counts": posts["noart_counts"],
            "artificial_rows_count": len(posts["artificial_rows"]),
            "eligible_weekday_count": posts["meta"]["weekday_count"],
            "eligible_weekend_count": posts["meta"]["weekend_count"],
        },
        "provenance": prov_block,
        "count_rules": count_rules_block,
        "posthistory_diagnostics": hist_diag,
        "calibration": calib,
        "parser_audit": audit_block,
        "gates": gates,
        "rule_sensitivity": sens,
        "outcome": gates["outcome"],
        "formal_protocol_verdict": gates["formal_protocol_verdict"],
        "verdict_basis": gates["verdict_basis"],
        "deviations": ctx["deviations"],
        "checks": ctx["checks"],
        "samples": {
            "primary_audit_ids": audit_primary["audit_ids"],
            "primary_audit_ids_fingerprint": audit_primary["audit_ids_fingerprint"],
            "primary_pool_fingerprint": audit_primary["pool_fingerprint"],
            "census_eligible_ids_fingerprint": ctx["fingerprints"]["eligible_question_ids"],
            "calibration_ids": list(CALIBRATION_IDS),
            "sensitivity_pool_counts": ctx["masks_info"]["pool_counts"],
            "sensitivity_pool_fingerprints": ctx["masks_info"]["pool_fingerprints"],
        },
        "sample_fingerprint": ctx["fingerprints"]["audit_primary_sample"],
        "sample_fingerprint_definition": (
            "SHA-256 hex digest of the primary parser-audit sample question Ids (N=200 selected by "
            "SHA-256('20261229:<Id>') ascending), sorted ascending and joined by newline (no trailing newline)"
        ),
        "sample_fingerprint_scope": "primary parser-audit sample (frozen N=200 sample items)",
        "census_ids_fingerprint": ctx["fingerprints"]["eligible_question_ids"],
        "census_ids_fingerprint_definition": (
            "SHA-256 hex digest of all protocol-eligible question Ids (408,150 expected census population), "
            "sorted ascending, joined by newline"
        ),
        "runtime": ctx["runtime"],
        "evidence_files": ctx["evidence_files"],
        "upload_ignore_regexes": ["(^|/)scratch/", "(^|/)logs/", "(^|/)data/extracted/", "(^|/)\\.venv/"],
        "figures": ctx.get("figures", []),
    }

    return {
        "metadata": jsonable(full_metadata),
        "datasets": [
            {
                "dataset": "stackexchange_20260930 askubuntu.com.7z (official Ask Ubuntu Stack Exchange data dump on "
                           "archive.org, release 2026-09-30)",
                "examples": jsonable(build_examples(ctx, summary)),
            }
        ],
    }
