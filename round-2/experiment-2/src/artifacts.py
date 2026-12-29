"""Artifact writers: schema-valid full_method_out.json plus CSV/parquet/npz outputs."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd


STRATA_CSV_COLUMNS = [
    "owner", "tag", "tag_class", "n_total", "n_weekday", "n_weekend",
    "weekday_median_share", "weekend_median_share", "paired_diff_share",
    "close_qualifies", "close_n_total", "close_n_weekday", "close_n_weekend",
    "close_weekday_median_share", "close_weekend_median_share", "close_paired_diff_share",
]

AUDIT_CSV_COLUMNS = [
    "qid", "sha256", "route_a_raw", "route_a_code", "route_a_prose",
    "route_b_raw", "route_b_code", "route_b_prose", "agree",
    "raw_delta", "code_delta", "prose_delta", "error",
]


def write_strata_summary_csv(path: Path, summary_rows: list[dict]) -> None:
    df = pd.DataFrame(summary_rows, columns=STRATA_CSV_COLUMNS)
    df["owner"] = df["owner"].astype("int64")
    df["n_total"] = df["n_total"].astype("int64")
    df["n_weekday"] = df["n_weekday"].astype("int64")
    df["n_weekend"] = df["n_weekend"].astype("int64")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def write_parser_audit_csv(path: Path, rows: list[dict]) -> None:
    norm = []
    for r in rows:
        d = {c: r.get(c) for c in AUDIT_CSV_COLUMNS}
        norm.append(d)
    df = pd.DataFrame(norm, columns=AUDIT_CSV_COLUMNS)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def write_permutation_null_npz(path: Path, null_stats: dict, observed: dict,
                               counts: dict) -> None:
    """Save the raw 10,000 null statistics and observed values for re-checking."""
    path.parent.mkdir(parents=True, exist_ok=True)
    def _obs_one(v: Any) -> np.ndarray:
        if v is None:
            return np.asarray([np.nan], dtype=np.float64)
        return np.asarray([float(v)], dtype=np.float64)

    arrays = {
        "null_all_topic": np.asarray(null_stats["all_topic"], dtype=np.float64),
        "null_close_topic": np.asarray(null_stats["close_topic"], dtype=np.float64),
        "null_metadata": np.asarray(null_stats["metadata"], dtype=np.float64),
        "observed_all_topic": _obs_one(observed["all_topic"]),
        "observed_close_topic": _obs_one(observed["close_topic"]),
        "observed_metadata": _obs_one(observed["metadata"]),
        "n_topic_strata": np.asarray([counts["n_topic"]], dtype=np.int64),
        "n_close_topic_strata": np.asarray([counts["n_close"]], dtype=np.int64),
        "n_metadata_strata": np.asarray([counts["n_metadata"]], dtype=np.int64),
    }
    np.savez_compressed(path, **arrays)


def _json_str(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sanitize(obj: Any) -> Any:
    """Convert numpy scalars and non-finite floats to JSON-safe Python values."""
    import math

    try:
        import numpy as _np
    except Exception:  # pragma: no cover
        _np = None
    if isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    if _np is not None:
        if isinstance(obj, _np.bool_):
            return bool(obj)
        if isinstance(obj, _np.integer):
            return int(obj)
        if isinstance(obj, _np.floating):
            f = float(obj)
            return None if (math.isnan(f) or math.isinf(f)) else f
        if isinstance(obj, _np.ndarray):
            return [_sanitize(v) for v in obj.tolist()]
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            return _sanitize(obj.item())
        except Exception:
            pass
    return obj


def build_examples(results: dict) -> list[dict]:
    """Build schema-required example records (input/output strings) from results."""
    verdict = results["verdict"]
    ps = results["permutation_summaries"]
    obs = results["observed_statistics"]
    counts = results["counts"]
    cal = results["calibration"]
    audit = results["parser_audit"]
    examples = []

    examples.append({
        "input": (
            "Is the weekend code-share fall among the same asker's same-topic-tag questions "
            "beyond what random weekday/weekend label reassignment produces, both across all "
            "topic-tag strata and inside temporally close topic-tag strata?"
        ),
        "output": _json_str({
            "verdict": verdict["verdict"],
            "reason": verdict["reason"],
            "n_topic_strata": counts["n_topic_strata"],
            "n_close_topic_strata": counts["n_close_topic_strata"],
        }),
        "metadata_statistic": "verdict",
        "predict_permutation_verdict": verdict["verdict"],
    })

    count_key = {"all_topic": "n_topic_strata", "close_topic": "n_close_topic_strata",
                 "metadata": "n_metadata_strata"}
    for set_name in ("all_topic", "close_topic", "metadata"):
        s = ps.get(set_name) or {}
        examples.append({
            "input": (
                f"Within-stratum weekday/weekend label-permutation null for the {set_name} "
                "topic-tag statistic (or descriptive release-version metadata statistic)."
            ),
            "output": _json_str({
                "observed": obs.get(set_name),
                "null_median": s.get("null_median"),
                "null_p025": s.get("null_p025"),
                "null_p975": s.get("null_p975"),
                "tail_low_fraction": s.get("tail_low_fraction"),
                "tail_low_count": s.get("tail_low_count"),
                "tail_high_fraction": s.get("tail_high_fraction"),
                "n_strata": counts.get(count_key[set_name]),
            }),
            "metadata_statistic": set_name,
            "predict_observed_median_paired_code_share_diff": (
                "null" if obs.get(set_name) is None else f"{obs.get(set_name):.6f}"
            ),
            "predict_null_median": (
                "null" if s.get("null_median") is None else f"{s.get('null_median'):.6f}"
            ),
            "predict_tail_low_fraction": (
                "null" if s.get("tail_low_fraction") is None else f"{s.get('tail_low_fraction'):.6f}"
            ),
        })

    examples.append({
        "input": "Calibration gate: questions 1509657 (weekday, owner 217641) and 1509701 "
                 "(weekend, same owner) must reproduce exact central measures.",
        "output": _json_str({
            "calibration_pass": cal["calibration_pass"],
            "missing_qids_in_snapshot": cal["missing_qids_in_snapshot"],
            "per_question": {k: {"found_in_snapshot": v["found_in_snapshot"],
                                "pass": v["pass"]} for k, v in cal["per_question"].items()},
        }),
        "metadata_statistic": "calibration_gate",
        "predict_calibration_pass": str(cal["calibration_pass"]).lower(),
    })

    examples.append({
        "input": "Parser audit: 200 single-body-revision questions ordered by "
                 "SHA-256('20261229:<qid>'), HTML route vs rendered Markdown route; at least 190 agree.",
        "output": _json_str({
            "parser_audit_pass": audit["parser_audit_pass"],
            "audited_n": audit["audited_n"],
            "agreements": audit["agreements"],
            "disagreements": audit["disagreements"],
            "errors": audit["errors"],
            "audit_min_agree": audit["audit_min_agree"],
            "tolerances": audit["tolerances"],
        }),
        "metadata_statistic": "parser_audit_gate",
        "predict_parser_audit_pass": str(audit["parser_audit_pass"]).lower(),
    })

    examples.append({
        "input": "Question-count gate: filtered Posts rows with PostTypeId=1 and "
                 "CreationDate<1712475834 must equal 408,150.",
        "output": _json_str({
            "question_count_actual": counts["question_count_actual"],
            "question_count_expected": counts["question_count_expected"],
            "question_count_match": counts["question_count_match"],
        }),
        "metadata_statistic": "question_count_gate",
        "predict_question_count_match": str(counts["question_count_match"]).lower(),
    })

    examples.append({
        "input": "Strata counts and checked-pair stratum placement.",
        "output": _json_str({
            "n_topic_strata": counts["n_topic_strata"],
            "n_close_topic_strata": counts["n_close_topic_strata"],
            "n_metadata_strata": counts["n_metadata_strata"],
            "distinct_owners_topic": counts.get("distinct_owners_topic"),
            "distinct_topic_tags": counts.get("distinct_topic_tags"),
            "checked_pair_both_metadata_strata_exist": results["checked_pair_strata"].get(
                "both_metadata_strata_exist_in_dump"
            ),
            "checked_pair_strata_placement_sorted_metadata_index": results["checked_pair_strata"].get(
                "metadata_strata_placement_sorted_index"
            ),
        }),
        "metadata_statistic": "strata_counts_and_checked_pair",
    })

    mc = results.get("metadata_core") or {}
    fc = mc.get("counts") or counts
    examples.append({
        "input": "Full Posts parsing, snapshot filtering, and required-field completeness.",
        "output": _json_str({
            "n_post_rows_total": fc.get("n_post_rows_total"),
            "post_type_counts": fc.get("post_type_counts"),
            "n_question_rows_before_snapshot_filter": fc.get("n_question_rows_before_snapshot_filter"),
            "n_questions_filtered_out_by_snapshot": fc.get("n_questions_filtered_out_by_snapshot"),
            "n_questions_kept": fc.get("n_questions_kept"),
            "owner_missing_questions": fc.get("owner_missing_questions"),
            "owner_nonpositive_questions": fc.get("owner_nonpositive_questions"),
            "tags_empty_questions": fc.get("tags_empty_questions"),
            "tags_pipe_format_questions": fc.get("tags_pipe_format_questions"),
            "tags_angle_format_questions": fc.get("tags_angle_format_questions"),
            "body_missing_questions": fc.get("body_missing_questions"),
            "creation_date_parse_errors": fc.get("creation_date_parse_errors"),
        }),
        "metadata_statistic": "parsed_posts_and_completeness",
    })

    examples.append({
        "input": "PostHistory body-revision coverage and question text-measure routes.",
        "output": _json_str({
            "posthistory_rows_total": fc.get("posthistory_rows_total"),
            "posthistory_rows_matching_kept_questions": fc.get("posthistory_rows_matching_kept_questions"),
            "body_revision_rows_type2": fc.get("body_revision_rows_type2"),
            "body_revision_rows_type5": fc.get("body_revision_rows_type5"),
            "body_revision_rows_type8": fc.get("body_revision_rows_type8"),
            "questions_with_type2_row": fc.get("questions_with_type2_row"),
            "questions_single_body_revision_type2": fc.get("questions_single_body_revision_type2"),
            "questions_body_revisions_multiple": fc.get("questions_body_revisions_multiple"),
            "questions_multi_or_other_without_type2": fc.get("questions_multi_or_other_without_type2"),
            "questions_with_zero_body_rev_rows": fc.get("questions_with_zero_body_rev_rows"),
            "measure_rows": fc.get("measure_rows"),
            "measure_route_counts": fc.get("measure_route_counts"),
            "fallback_flag_count": fc.get("fallback_flag_count"),
            "measure_error_count": fc.get("measure_error_count"),
        }),
        "metadata_statistic": "posthistory_and_measure_routes",
    })

    gates = results.get("gates_structured") or {}
    status_counts = Counter(str(g.get("status")) for g in gates.values())
    failed_names = sorted(name for name, g in gates.items() if str(g.get("status")) == "fail")
    applied_names = sorted(name for name, g in gates.items() if str(g.get("status")) == "applied")
    examples.append({
        "input": "Complete gate-check status tally across provenance, counts, calibration, parser audit, strata, rules, and validations.",
        "output": _json_str({
            "n_gates": len(gates),
            "status_counts": dict(sorted(status_counts.items())),
            "failed_gate_names": failed_names,
            "applied_gate_names": applied_names,
            "gates_ok": results["verdict"].get("component_checks", {}).get("gates_ok"),
        }),
        "metadata_statistic": "gate_status_tally",
    })

    prov = mc.get("provenance") or {}
    av = prov.get("archive_verification") or {}
    ext = prov.get("extraction") or {}
    examples.append({
        "input": "Archive provenance and extraction-size verification for the pinned dump inputs.",
        "output": _json_str({
            "source_ok": prov.get("source_ok"),
            "mode": prov.get("mode"),
            "archive_verification": av,
            "extraction_member_sizes": ext.get("member_sizes"),
            "extraction_errors": ext.get("errors"),
        }),
        "metadata_statistic": "data_provenance",
    })

    sd = fc.get("strata_diagnostics") or {}
    examples.append({
        "input": "Qualified strata eligibility diagnostics over the full kept question table.",
        "output": _json_str({
            "eligible_questions_with_owner_and_raw_gt0": sd.get("eligible_questions_with_owner_and_raw_gt0"),
            "owner_tag_keys_total": sd.get("owner_tag_keys_total"),
            "qualified_topic_strata": sd.get("qualified_topic_strata"),
            "qualified_close_topic_strata": sd.get("qualified_close_topic_strata"),
            "qualified_metadata_strata": sd.get("qualified_metadata_strata"),
            "qualified_strata_total": sd.get("qualified_strata_total"),
            "close_window_seconds": sd.get("close_window_seconds"),
            "distinct_owners_all_qualified_strata": fc.get("distinct_owners_all_qualified_strata"),
            "distinct_tags_all_qualified_strata": fc.get("distinct_tags_all_qualified_strata"),
            "tag_memberships_total_questions": fc.get("tag_memberships_total_questions"),
            "distinct_tags_all_questions": fc.get("distinct_tags_all_questions"),
        }),
        "metadata_statistic": "strata_eligibility_diagnostics",
    })

    cp = results.get("checked_pair_strata") or {}
    req = cp.get("required_strata_owner_217641_tags_22_04_and_kubuntu") or {}
    examples.append({
        "input": "Checked-pair stratum placement: required (owner 217641, tags 22.04 and kubuntu) metadata strata.",
        "output": _json_str({
            "both_checked_questions_present_in_dump": cp.get("both_checked_questions_present_in_dump"),
            "both_metadata_strata_exist_in_dump": cp.get("both_metadata_strata_exist_in_dump"),
            "required_strata_metadata_class_by_taxonomy": cp.get("required_strata_metadata_class_by_taxonomy"),
            "metadata_strata_placement_sorted_index": cp.get("metadata_strata_placement_sorted_index"),
            "required_strata": req,
            "topic_strata_containing_both_checked_qids": cp.get("topic_strata_containing_both_checked_qids"),
            "metadata_strata_containing_both_checked_qids": cp.get("metadata_strata_containing_both_checked_qids"),
        }),
        "metadata_statistic": "checked_pair_strata_detail",
    })

    # Add 50 real per-stratum records chosen deterministically and evenly across
    # the sorted full strata-summary table written by the pipeline. These are
    # actual measured rows from that run, not synthetic or estimated examples.
    csv_path = results.get("strata_summary_csv_path")
    candidate_paths = []
    if csv_path:
        candidate_paths.append(Path(csv_path))
    rel_csv = (results.get("outputs") or {}).get("strata_summary_csv")
    if rel_csv:
        candidate_paths.append(Path(rel_csv))
        candidate_paths.append(Path(__file__).resolve().parent / rel_csv)
    summary_df = None
    for cp in candidate_paths:
        if cp.exists():
            summary_df = pd.read_csv(cp)
            break
    if summary_df is not None and len(summary_df) > 0:
        n_rows = int(len(summary_df))
        target_n = min(50, n_rows)
        if target_n == 1:
            selected_idx = [0]
        else:
            selected_idx = sorted({
                int(round(i * (n_rows - 1) / (target_n - 1)))
                for i in range(target_n)
            })
        for row_idx in selected_idx:
            raw_row = summary_df.iloc[row_idx].to_dict()
            int_cols = {"owner", "n_total", "n_weekday", "n_weekend",
                        "close_n_total", "close_n_weekday", "close_n_weekend"}
            base_cols = STRATA_CSV_COLUMNS[:10]
            row_out = {col: _sanitize(raw_row.get(col)) for col in base_cols}
            if bool(row_out.get("close_qualifies")):
                for col in STRATA_CSV_COLUMNS[10:]:
                    row_out[col] = _sanitize(raw_row.get(col))
            for col in int_cols:
                if row_out.get(col) is not None:
                    row_out[col] = int(row_out[col])
            owner = row_out.get("owner")
            tag = row_out.get("tag")
            tag_class = row_out.get("tag_class")
            examples.append({
                "input": (
                    f"Measured owner-tag stratum owner {owner} and tag {tag} "
                    f"(tag class {tag_class}); evenly spaced sorted strata-summary "
                    f"row index {row_idx} in the {n_rows}-row full table."
                ),
                "output": _json_str(row_out),
                "metadata_statistic": f"strata_summary_row_{row_idx}",
            })
    return examples


def build_metadata(results: dict,
                   summary_text: Optional[str] = None,
                   method_notes_text: Optional[str] = None) -> dict:
    """Assemble the metadata object with all phase-11 fields."""
    md = dict(results["metadata_core"])
    md["sample_fingerprint"] = results["sample_fingerprint"]
    md["outputs"] = results["outputs"]
    md["gates"] = results["gates_structured"]
    md["gate_lines"] = results["gate_lines"]
    md["verdict"] = results["verdict"]
    md["component_checks"] = results["verdict"]["component_checks"]
    md["method_notes"] = method_notes_text if method_notes_text is not None else results.get("method_notes_default")
    if summary_text is not None:
        md["summary"] = summary_text
    return md


def write_full_method_out(path: Path, results: dict,
                          summary_text: Optional[str] = None,
                          method_notes_text: Optional[str] = None) -> dict:
    """Write full_method_out.json conforming to exp_gen_sol_out schema."""
    examples = build_examples(results)
    metadata = build_metadata(results, summary_text=summary_text,
                              method_notes_text=method_notes_text)
    obj = {"metadata": metadata,
           "datasets": [{"dataset": "Internet Archive stackexchange/askubuntu.com.7z "
                                    "(snapshot 1712475834); parsed Ask Ubuntu question table",
                         "examples": examples}]}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_sanitize(obj), indent=2, ensure_ascii=False, allow_nan=False))
    return obj


def update_prose_in_full_method_out(path: Path, summary_text: Optional[str] = None,
                                    method_notes_text: Optional[str] = None) -> dict:
    """Update only metadata.summary / metadata.method_notes in an existing output file."""
    obj = json.loads(path.read_text())
    md = obj["metadata"]
    if summary_text is not None:
        md["summary"] = summary_text
    if method_notes_text is not None:
        md["method_notes"] = method_notes_text
    obj["metadata"] = md
    path.write_text(json.dumps(_sanitize(obj), indent=2, ensure_ascii=False, allow_nan=False))
    return obj
