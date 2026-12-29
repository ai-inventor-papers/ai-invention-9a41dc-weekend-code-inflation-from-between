"""Phase 10-11: assemble gate records, metadata, and write result artifacts."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from tag_taxonomy import taxonomy_audit
from provenance import ARCHIVE_METADATA_MITEME, ARCHIVE_TARGETS

_EPOCH0 = datetime(1970, 1, 1)


def _rel(path_like: Any, root: Path) -> Any:
    """Return a repo-relative POSIX path when inside root; else basename."""
    if path_like is None:
        return None
    try:
        p = Path(path_like).resolve()
        try:
            return p.relative_to(root.resolve()).as_posix()
        except ValueError:
            return p.name
    except Exception:
        return str(path_like)


def _utc_from_epoch_us(epoch_us: int) -> str:
    dt = _EPOCH0 + timedelta(microseconds=int(epoch_us))
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _compact_val(v: Any) -> str:
    try:
        return json.dumps(v, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except Exception:
        return str(v)


def build_gate_records(ctx: dict) -> tuple[dict, list[str]]:
    """Build structured gate recs {name: {value, limit, status}} and one-line strings."""
    strata_counts = ctx["strata_out"]["counts_strata"]
    obs = ctx["strata_out"]["observed_statistics"]
    ps = ctx["strata_out"]["perm_summaries"]
    cal = ctx["calibration"]
    audit = ctx["parser_audit"]
    ver = ctx["verdict"]
    vm = ctx["validation_measures"]
    vn = ctx["validation_null"]
    det = ctx["determinism_check"]
    parse_stats = ctx["parse_stats"]
    prov = ctx["provenance_info"]

    g: dict[str, dict] = {}

    def add(name: str, value: Any, limit: str, status: str) -> None:
        g[name] = {"value": value, "limit": limit, "status": status}

    # Provenance / taxonomy
    mode_prov = ctx["provenance_info"].get("mode")
    if mode_prov == "explicit_paths":
        prov_status = "n/a"
    else:
        prov_status = "pass" if bool((ctx["provenance_info"].get("provenance") or {}).get("ok")) else "fail"
    add("data_provenance", {
        "mode": ctx["provenance_info"].get("mode"),
        "archive_verified": bool(ctx["provenance_info"].get("provenance", {}).get("ok")) if ctx["provenance_info"].get("mode") == "pinned_archive" else None,
        "archive_actual_bytes": ctx["provenance_info"].get("provenance", {}).get("actual_bytes"),
        "archive_sha1_match": ctx["provenance_info"].get("provenance", {}).get("sha1_match"),
        "archive_md5_match": ctx["provenance_info"].get("provenance", {}).get("md5_match"),
    }, "pinned archive 1071610861 bytes, sha1 15102a3bfa4578cd67ed34df8952ed5064184c7a, metadata mtime 1712475834" if ctx["provenance_info"].get("mode") == "pinned_archive" else "explicit fixture inputs (archive provenance not applicable)", prov_status)

    tax = ctx["taxonomy_audit"]
    add("tag_taxonomy_exactly_one_class", tax["all_ok"],
        "every lowercased tag matches exactly one of release-version metadata (numeric/codename/flavor) or topic",
        "pass" if tax["all_ok"] else "fail")

    # Question count gate
    q_act = int(ctx["question_count_actual"]); q_exp = int(ctx["question_count_expected"])
    add("question_count_gate", {"actual": q_act, "expected": q_exp},
        f"actual == {q_exp}", "pass" if q_act == q_exp else "fail")

    # Calibration gate per question + overall
    for qid_s in ("1509657", "1509701"):
        rec = cal["per_question"].get(qid_s, {})
        tgt = rec.get("target", {})
        comp = rec.get("computed")
        val = {"found_in_snapshot": bool(rec.get("found_in_snapshot")),
               "pass": bool(rec.get("pass")),
               "computed": comp,
               "target": tgt}
        limit = (
            f"found in snapshot; owner={tgt.get('owner')} day={tgt.get('day_label')} "
            f"raw={tgt.get('raw_chars')} code={tgt.get('code_chars')} outside={tgt.get('outside_chars')} "
            f"prose={tgt.get('prose_words')} share_rounded={tgt.get('share_rounded_3dp')}"
        )
        add(f"calibration_q{qid_s}", val, limit, "pass" if rec.get("pass") else "fail")
    add("calibration_gate_overall", bool(cal.get("calibration_pass")),
        "both calibration questions found in snapshot and all exact targets match",
        "pass" if cal.get("calibration_pass") else "fail")

    # Parser audit gate
    add("parser_audit_gate", {
        "audited_n": audit.get("audited_n"),
        "agreements": audit.get("agreements"),
        "disagreements": audit.get("disagreements"),
        "errors": audit.get("errors"),
        "single_body_revision_candidates": audit.get("single_body_revision_candidates"),
        "tolerances": audit.get("tolerances"),
    }, f"at least {audit.get('audit_min_agree')} of {audit.get('audit_n_requested')} hash-ordered candidates agree (code/raw tol 2 chars, prose tol 1 word)",
        "pass" if audit.get("parser_audit_pass") else "fail")

    # Strata-count gates
    add("n_topic_strata_gate", int(strata_counts["n_topic_strata"]),
        ">= 300 topic-tag strata", "pass" if strata_counts["n_topic_strata"] >= 300 else "fail")
    add("n_close_topic_strata_gate", int(strata_counts["n_close_topic_strata"]),
        ">= 300 temporally close topic-tag strata", "pass" if strata_counts["n_close_topic_strata"] >= 300 else "fail")

    # Null tail / magnitude / opposite-sign component checks (evaluated descriptively)
    all_s = ps.get("all_topic") or {}
    close_s = ps.get("close_topic") or {}
    meta_s = ps.get("metadata") or {}
    obs_all = obs.get("all_topic"); obs_close = obs.get("close_topic"); obs_meta = obs.get("metadata")

    def tail_ok(s, key):
        v = s.get(key)
        return None if v is None else bool(v < 0.025)

    add("tail_low_all_topic_rule", {"tail_low_fraction": all_s.get("tail_low_fraction"),
                                    "tail_low_count": all_s.get("tail_low_count")},
        "tail_low_fraction < 0.025", "pass" if tail_ok(all_s, "tail_low_fraction") else ("fail" if tail_ok(all_s, "tail_low_fraction") is False else "fail"))
    add("tail_low_close_topic_rule", {"tail_low_fraction": close_s.get("tail_low_fraction"),
                                      "tail_low_count": close_s.get("tail_low_count")},
        "tail_low_fraction < 0.025", "pass" if tail_ok(close_s, "tail_low_fraction") else "fail")
    add("magnitude_all_topic_rule", obs_all, "observed <= -0.02", "pass" if (obs_all is not None and obs_all <= -0.02) else "fail")
    add("magnitude_close_topic_rule", obs_close, "observed <= -0.02", "pass" if (obs_close is not None and obs_close <= -0.02) else "fail")
    add("opposite_sign_all_topic_rule", {"observed": obs_all, "tail_high_fraction": all_s.get("tail_high_fraction")},
        "observed >= +0.02 and tail_high_fraction < 0.025",
        "pass" if (obs_all is not None and obs_all >= 0.02 and all_s.get("tail_high_fraction") is not None and all_s.get("tail_high_fraction") < 0.025) else "fail")
    add("opposite_sign_close_topic_rule", {"observed": obs_close, "tail_high_fraction": close_s.get("tail_high_fraction")},
        "observed >= +0.02 and tail_high_fraction < 0.025",
        "pass" if (obs_close is not None and obs_close >= 0.02 and close_s.get("tail_high_fraction") is not None and close_s.get("tail_high_fraction") < 0.025) else "fail")

    for nm, s in (("all_topic", all_s), ("close_topic", close_s), ("metadata", meta_s)):
        add(f"observed_inside_null_interval_{nm}", s.get("observed_inside_null_2_5_97_5_interval"),
            "null 2.5%-97.5% interval containment (informational; a contained observed value means no difference only when gates pass)",
            "informational")

    add("release_version_metadata_strata_role", "descriptive_only",
        "metadata strata paired differences never count toward hypothesis support",
        "informational")

    # Overall gates and verdict application
    add("gates_ok", bool(ver["component_checks"]["gates_ok"]),
        "calibration_pass AND parser_audit_pass AND question_count_match",
        "pass" if ver["component_checks"]["gates_ok"] else "fail")
    add("strata_count_gates_ok", bool(ver["component_checks"]["n_topic_strata_ge_min"] and ver["component_checks"]["n_close_topic_strata_ge_min"]),
        "n_topic >= 300 AND n_close_topic >= 300",
        "pass" if (ver["component_checks"]["n_topic_strata_ge_min"] and ver["component_checks"]["n_close_topic_strata_ge_min"]) else "fail")
    add("verdict_rule_outcome", ver["verdict"],
        "cannot_tell if gates fail or strata<300; supports_beyond_random_labels if both lower tails<0.025 and both observed<=-0.02; against_opposite_sign if both observed>=+0.02 and both upper tails<0.025; else no_difference",
        "applied")
    add("support_claim_stopped", bool(ver["support_claim_stopped"]),
        "true when verdict cannot_tell from gate/strata-count failure; support claims stop",
        "applied")

    # Final validation checks from testing_plan
    add("measure_invariant_validation", bool(vm.get("all_count_invariants_ok")),
        "raw==code+outside; 0<=code<=raw; share finite in [0,1] when raw>0 and NaN when raw==0",
        "pass" if vm.get("all_count_invariants_ok") else "fail")
    add("null_array_validation", bool(vn.get("all_ok")),
        f"all three sets: null length == draws ({ctx['draws']}), finite, tail counts match count<=observed/count>=observed, percentiles ordered",
        "pass" if vn.get("all_ok") else "fail")
    add("permutation_determinism_subset_check", bool(det.get("ok")),
        "two identical seeded reruns on a fixed first topic-strata subset give identical null arrays",
        "pass" if det.get("ok") else "fail")
    add("sample_fingerprint_valid", bool(ctx["sample_fingerprint"] and len(ctx["sample_fingerprint"]) == 64),
        "64-hex SHA-256 of sorted frozen question Ids joined by newline",
        "pass" if (ctx["sample_fingerprint"] and len(ctx["sample_fingerprint"]) == 64) else "fail")

    lines = []
    for name, rec in g.items():
        lines.append(f"{name}: value={_compact_val(rec['value'])}; limit={rec['limit']}; status={rec['status']}")
    return g, lines


def assemble_results(ctx: dict, root: Path) -> dict:
    """Assemble the results dict consumed by artifacts.write_full_method_out and output writers."""
    parse = ctx["parse_stats"]
    ph = ctx["posthistory_stats"]
    meas = ctx["measure_info"]
    strata_counts = ctx["strata_out"]["counts_strata"]
    prov = ctx["provenance_info"]

    # Provenance normalized to repo-relative paths (no absolute server paths).
    prov_norm = dict(prov.get("provenance") or {})
    for k in ("archive_path", "posts_xml", "posthistory_xml"):
        if k in prov_norm:
            prov_norm[k] = _rel(prov_norm.get(k), root)
    extraction_norm = dict(prov.get("extraction") or {})
    if "out_dir" in extraction_norm:
        extraction_norm["out_dir"] = _rel(extraction_norm["out_dir"], root)
    input_paths = {
        "posts_xml_relative": _rel(ctx["posts_xml"], root),
        "posthistory_xml_relative": _rel(ctx.get("posthistory_xml"), root),
        "posthistory_available": bool(ctx["posthistory_available"]),
    }
    dl_raw = ctx["provenance_info"].get("download")
    dl_norm = None
    if dl_raw:
        dl_norm = dict(dl_raw)
        cmd_safe = []
        for a in dl_raw.get("cmd", []) or []:
            sa = str(a)
            if sa.endswith(".7z") and ("/" in sa or "\\" in sa):
                sa = Path(sa).name
            cmd_safe.append(sa)
        dl_norm["cmd"] = cmd_safe
        dl_norm.pop("archive_path", None)

    snapshot_utc = _utc_from_epoch_us(int(ctx["snapshot_epoch"]) * 1_000_000)
    date_range = {
        "min_creation_utc": _utc_from_epoch_us(int(parse["min_epoch_us"])) if parse.get("min_epoch_us") is not None else None,
        "max_creation_utc": _utc_from_epoch_us(int(parse["max_epoch_us"])) if parse.get("max_epoch_us") is not None else None,
        "min_epoch_us": parse.get("min_epoch_us"),
        "max_epoch_us": parse.get("max_epoch_us"),
    }

    data_source = {
        "archive_item": "stackexchange",
        "archive_file": "askubuntu.com.7z",
        "archive_url": ctx["archive_url"],
        "archive_expected_bytes": int(ctx["archive_expected_bytes"]),
        "archive_metadata_mtime_epoch": int(ctx["archive_metadata_mtime"]),
        "snapshot_epoch": int(ctx["snapshot_epoch"]),
        "snapshot_utc": snapshot_utc,
        "filter": "Posts rows with PostTypeId == 1 and CreationDate epoch seconds < 1712475834 (strictly); weekend = Saturday/Sunday on UTC date, weekday = Monday-Friday; no time-zone shift",
        "question_count_actual": int(ctx["question_count_actual"]),
        "question_count_expected": int(ctx["question_count_expected"]),
        "created_date_range": date_range,
        "tags_attribute_format_in_dump": "pipe-delimited |tag|tag| (all kept questions); angle-bracket '<tag>' fallback supported defensively",
        "calendar_note": "Archive metadata mtime is 1712475834 (2024-04-07T07:43:54Z); the dump content itself ends at 2024-03-31T23:33:06.157Z, so the snapshot threshold filtered out 0 question rows and questions created 2024-04-01..2024-04-07 are absent from this file",
    }

    counts = {
        "question_count_actual": int(ctx["question_count_actual"]),
        "question_count_expected": int(ctx["question_count_expected"]),
        "question_count_match": bool(ctx["question_count_match"]),
        "n_post_rows_total": int(parse["n_rows_total"]),
        "post_type_counts": parse["post_type_counts"],
        "n_question_rows_before_snapshot_filter": int(parse["n_question_rows_before_snapshot_filter"]),
        "n_questions_filtered_out_by_snapshot": int(parse["n_questions_filtered_out_by_snapshot"]),
        "n_questions_kept": int(parse["n_questions_kept"]),
        "owner_missing_questions": int(parse["owner_missing_questions"]),
        "owner_nonpositive_questions": int(parse["owner_nonpositive_questions"]),
        "tags_empty_questions": int(parse["tags_empty_questions"]),
        "tags_pipe_format_questions": int(parse["tags_pipe_format_questions"]),
        "tags_angle_format_questions": int(parse["tags_angle_format_questions"]),
        "body_missing_questions": int(parse["body_missing_questions"]),
        "creation_date_parse_errors": int(parse["creation_date_parse_errors"]),
        "posthistory_rows_total": int(ph["n_rows_total"]),
        "posthistory_rows_matching_kept_questions": int(ph["n_rows_matching_kept_questions"]),
        "body_revision_rows_type2": int(ph["body_revision_rows_type2"]),
        "body_revision_rows_type5": int(ph["body_revision_rows_type5"]),
        "body_revision_rows_type8": int(ph["body_revision_rows_type8"]),
        "questions_with_type2_row": int(ph["questions_with_type2_row"]),
        "questions_single_body_revision_type2": int(ph["questions_single_body_revision_type2"]),
        "questions_body_revisions_multiple": int(ph["questions_body_revisions_multiple"]),
        "questions_multi_or_other_without_type2": int(ph["questions_multi_or_other_without_type2"]),
        "questions_with_zero_body_rev_rows": int(ph["questions_with_zero_body_rev_rows"]),
        "measure_rows": int(meas["rows"]),
        "measure_route_counts": meas["route_counts"],
        "fallback_flag_count": int(meas["fallback_flag_count"]),
        "measure_error_count": int(meas["measure_error_count"]),
        "n_topic_strata": int(strata_counts["n_topic_strata"]),
        "n_close_topic_strata": int(strata_counts["n_close_topic_strata"]),
        "n_metadata_strata": int(strata_counts["n_metadata_strata"]),
        "n_topic": int(strata_counts["n_topic"]),
        "n_close": int(strata_counts["n_close"]),
        "n_metadata": int(strata_counts["n_metadata"]),
        "distinct_owners_topic": int(strata_counts["distinct_owners_topic"]),
        "distinct_topic_tags": int(strata_counts["distinct_topic_tags"]),
        "distinct_owners_close_topic": int(strata_counts["distinct_owners_close_topic"]),
        "distinct_topic_tags_close_topic": int(strata_counts["distinct_topic_tags_close_topic"]),
        "distinct_owners_metadata": int(strata_counts["distinct_owners_metadata"]),
        "distinct_metadata_tags": int(strata_counts["distinct_metadata_tags"]),
        "distinct_owners_all_qualified_strata": int(strata_counts["distinct_owners_all_qualified_strata"]),
        "distinct_tags_all_qualified_strata": int(strata_counts["distinct_tags_all_qualified_strata"]),
        "strata_diagnostics": strata_counts["strata_diagnostics"],
        "tag_memberships_total_questions": int(parse.get("tag_memberships_total", 0)),
        "distinct_tags_all_questions": int(parse.get("distinct_tags_all_questions", 0)),
    }

    observed = dict(ctx["strata_out"]["observed_statistics"])
    perm = ctx["strata_out"]["perm_summaries"]
    # Add metadata descriptive-only note.
    if "metadata" in perm:
        perm["metadata"]["descriptive_only"] = True
        perm["metadata"]["counts_toward_hypothesis_support"] = False

    gates_structured, gate_lines = build_gate_records(ctx)

    runtime = {
        "phase_timings_seconds": ctx["phase_timings"],
        "total_elapsed_seconds": round(float(ctx["total_elapsed"]), 2),
        "peak_rss_gb": round(float(ctx["peak_rss_gb"]), 3),
        "rss_after_phases_gb": ctx.get("rss_after_phases"),
        "process_pid": int(ctx.get("pid", 0)) if ctx.get("pid") else None,
        "wall_clock_utc_start": ctx.get("wall_start"),
        "wall_clock_utc_end": ctx.get("wall_end"),
    }

    environment = dict(ctx["environment"])

    out_dir_rel = _rel(ctx.get("out_dir", root / "results"), root) or "results"
    cp_dir_rel = _rel(ctx.get("checkpoint_dir", root / "checkpoints"), root) or "checkpoints"
    outputs = {
        "full_method_out_json": f"{out_dir_rel}/full_method_out.json",
        "question_measures_parquet": f"{out_dir_rel}/question_measures.parquet",
        "strata_summary_csv": f"{out_dir_rel}/strata_summary.csv",
        "parser_audit_csv": f"{out_dir_rel}/parser_audit.csv",
        "permutation_null_statistics_npz": f"{out_dir_rel}/permutation_null_statistics.npz",
        "checkpoints_dir": f"{cp_dir_rel}/ (regenerable intermediates; not read by downstream verdict)",
        "test_outputs_dir": "tests/test_outputs/ (synthetic fixture test run only, not full-run artifacts)",
    }

    metadata_core = {
        "artifact_id": "gen_plan_experiment_2_idx2",
        "method_name": "weekend code-share fall versus within-stratum weekday/weekend label permutations",
        "question": ctx["question_text"],
        "data_source": data_source,
        "provenance": {
            "source_ok": bool(ctx["provenance_info"].get("source_ok")),
            "mode": ctx["provenance_info"].get("mode"),
            "archive_verification": prov_norm,
            "extraction": extraction_norm,
            "download": dl_norm,
            "input_paths": input_paths,
            "errors": ctx["provenance_info"].get("errors", []),
        },
        "counts": counts,
        "calibration": ctx["calibration"],
        "parser_audit": ctx["parser_audit"],
        "observed_statistics": observed,
        "permutation_summaries": perm,
        "checked_pair_strata": ctx["strata_out"]["checked_pair_strata"],
        "gates_structured": gates_structured,
        "gate_lines": gate_lines,
        "verdict": ctx["verdict"],
        "component_checks": ctx["verdict"]["component_checks"],
        "scope_limitations": ctx["scope_limitations"],
        "deviations": ctx["deviations"],
        "diagnostics": {
            "measure_chunks": meas["chunks_info"],
            "measure_chunks_computed": meas["computed_chunks"],
            "measure_chunks_cached": meas["cached_chunks"],
            "measure_error_rows_first50": meas["measure_error_rows_first50"],
            "measure_invariant_validation": ctx["validation_measures"],
            "null_summary_validation": ctx["validation_null"],
            "determinism_subset_check": ctx["determinism_check"],
            "taxonomy_audit": ctx["taxonomy_audit"],
            "external_live_api_diagnostic": ctx["strata_out"]["checked_pair_strata"].get("external_live_api_diagnostic"),
            "strata_summary_rows_count": int(ctx["strata_out"]["strata_summary_rows_count"]),
        },
        "environment": environment,
        "runtime": runtime,
        "outputs": outputs,
    }

    # Attach sample fingerprint at metadata top level (artifacts.build_metadata also sets it).
    results = {
        "metadata_core": metadata_core,
        "sample_fingerprint": ctx["sample_fingerprint"],
        "outputs": outputs,
        "gates_structured": gates_structured,
        "gate_lines": gate_lines,
        "verdict": ctx["verdict"],
        "counts": {
            "question_count_actual": int(ctx["question_count_actual"]),
            "question_count_expected": int(ctx["question_count_expected"]),
            "question_count_match": bool(ctx["question_count_match"]),
            "n_topic_strata": int(strata_counts["n_topic_strata"]),
            "n_close_topic_strata": int(strata_counts["n_close_topic_strata"]),
            "n_metadata_strata": int(strata_counts["n_metadata_strata"]),
            "distinct_owners_topic": int(strata_counts["distinct_owners_topic"]),
            "distinct_topic_tags": int(strata_counts["distinct_topic_tags"]),
            "distinct_owners_close_topic": int(strata_counts["distinct_owners_close_topic"]),
            "distinct_topic_tags_close_topic": int(strata_counts["distinct_topic_tags_close_topic"]),
            "distinct_owners_metadata": int(strata_counts["distinct_owners_metadata"]),
            "distinct_metadata_tags": int(strata_counts["distinct_metadata_tags"]),
        },
        "observed_statistics": observed,
        "permutation_summaries": perm,
        "calibration": ctx["calibration"],
        "parser_audit": ctx["parser_audit"],
        "checked_pair_strata": ctx["strata_out"]["checked_pair_strata"],
        "null_stats": ctx["strata_out"]["null_stats"],
        "strata_summary_csv_path": ctx["strata_out"]["strata_summary_csv_path"],
    }
    return results


def compute_sample_fingerprint(qids: np.ndarray) -> str:
    ids_sorted = np.sort(np.asarray(qids, dtype=np.int64))
    joined = "\n".join(str(int(x)) for x in ids_sorted.tolist())
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def write_deliverables(results: dict, out_dir: Path, ctx: dict) -> dict:
    """Write full_method_out.json, parser audit CSV, null npz; returns sizes/paths."""
    from artifacts import (
        write_full_method_out, write_parser_audit_csv, write_permutation_null_npz,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    audit_csv = out_dir / "parser_audit.csv"
    write_parser_audit_csv(audit_csv, ctx["parser_audit"].get("rows", []))

    npz_path = out_dir / "permutation_null_statistics.npz"
    write_permutation_null_npz(
        npz_path, ctx["strata_out"]["null_stats"],
        ctx["strata_out"]["observed_statistics"],
        {
            "n_topic": ctx["strata_out"]["counts_strata"]["n_topic_strata"],
            "n_close": ctx["strata_out"]["counts_strata"]["n_close_topic_strata"],
            "n_metadata": ctx["strata_out"]["counts_strata"]["n_metadata_strata"],
        },
    )

    full_path = out_dir / "full_method_out.json"
    obj = write_full_method_out(full_path, results, summary_text=None, method_notes_text=None)
    sizes = {
        "full_method_out_json_bytes": full_path.stat().st_size,
        "parser_audit_csv_bytes": audit_csv.stat().st_size,
        "permutation_null_npz_bytes": npz_path.stat().st_size,
    }
    return {"full_method_out_json": str(full_path), "parser_audit_csv": str(audit_csv),
            "permutation_null_npz": str(npz_path), "sizes": sizes}
