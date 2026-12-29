#!/usr/bin/env python3
"""Production pipeline: weekend code-share fall versus random weekday/weekend labels.

Run from the repository root (or pass absolute paths) with ``uv run method.py``.
Phases: provenance/inputs, streaming XML parse, resumable chunked text measures,
calibration gate, hash-ordered parser audit, strata placement, within-stratum
label-permutation nulls, validation checks, verdict, and schema-valid report.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import resource
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import psutil
from loguru import logger

ROOT = Path(__file__).resolve().parent
QUESTION_TEXT = (
    "Do people ask longer questions at the weekend? A small study on one public "
    "question-and-answer dataset (Ask Ubuntu Stack Exchange dump): within each "
    "(OwnerUserId, tag) stratum, does weekend code share fall versus weekday code "
    "share beyond within-stratum weekday/weekend label permutations?"
)

SNAPSHOT_EPOCH = 1712475834
EXPECTED_QUESTION_COUNT = 408150
SEED = 20261229
DRAWS = 10000
MIN_STRATA = 300
TAIL_THRESHOLD = 0.025
CODE_SHARE_THRESHOLD = -0.02
CLOSE_WINDOW_SECONDS = 14 * 86400
AUDIT_N = 200
AUDIT_MIN_AGREE = 190
AUDIT_CODE_TOL = 2
AUDIT_PROSE_TOL = 1
CHUNK_SIZE = 20000
MAX_ENUM_COMB = 256
MAX_STORED_DIFFS = 5_000_000
PROGRESS_CHECKPOINT_EVERY = 1000

from provenance import (  # noqa: E402
    ARCHIVE_URL, ARCHIVE_EXPECTED_BYTES, ARCHIVE_METADATA_MITEME, ensure_inputs,
)
from stackexchange_parse import parse_posts, parse_posthistory  # noqa: E402
from measure_stage import compute_and_write_measures  # noqa: E402
from gates_verdict import (  # noqa: E402
    evaluate_calibration, evaluate_parser_audit, compute_verdict,
)
from analysis_stage import (  # noqa: E402
    run_strata_and_nulls, validate_measures, validate_null_summaries,
    determinism_subset_check, build_checked_pair_info,
)
from tag_taxonomy import taxonomy_audit  # noqa: E402
from report_stage import (  # noqa: E402
    assemble_results, compute_sample_fingerprint, write_deliverables,
)
from artifacts import update_prose_in_full_method_out  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch_us_to_utc(epoch_us: Optional[int]) -> Optional[str]:
    if epoch_us is None:
        return None
    dt = datetime(1970, 1, 1) + timedelta(microseconds=int(epoch_us))
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def rss_gb() -> float:
    return float(psutil.Process().memory_info().rss) / 1e9


def _rel(p: Any) -> str:
    try:
        pp = Path(p).resolve()
        try:
            return pp.relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            return pp.name
    except Exception:
        return str(p)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--posts-xml", default=None, help="explicit Posts.xml (test fixtures); bypasses archive")
    ap.add_argument("--posthistory-xml", default=None, help="explicit PostHistory.xml (test fixtures)")
    ap.add_argument("--archive-path", default=str(ROOT / "scratch" / "download" / "askubuntu.com.7z"))
    ap.add_argument("--scratch-dir", default=str(ROOT / "scratch"))
    ap.add_argument("--out-dir", default=str(ROOT / "results"))
    ap.add_argument("--checkpoint-dir", default=str(ROOT / "checkpoints"))
    ap.add_argument("--log-file", default=str(ROOT / "logs" / "method.log"))
    ap.add_argument("--summary-file", default=None, help="optional text file injected as metadata.summary")
    ap.add_argument("--method-notes-file", default=None, help="optional text file injected as metadata.method_notes")
    ap.add_argument("--expected-questions", type=int, default=EXPECTED_QUESTION_COUNT)
    ap.add_argument("--snapshot-epoch", type=int, default=SNAPSHOT_EPOCH)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--draws", type=int, default=DRAWS)
    ap.add_argument("--min-strata", type=int, default=MIN_STRATA)
    ap.add_argument("--tail-threshold", type=float, default=TAIL_THRESHOLD)
    ap.add_argument("--code-share-threshold", type=float, default=CODE_SHARE_THRESHOLD)
    ap.add_argument("--close-window-seconds", type=int, default=CLOSE_WINDOW_SECONDS)
    ap.add_argument("--audit-n", type=int, default=AUDIT_N)
    ap.add_argument("--audit-min-agree", type=int, default=AUDIT_MIN_AGREE)
    ap.add_argument("--audit-code-tol", type=int, default=AUDIT_CODE_TOL)
    ap.add_argument("--audit-prose-tol", type=int, default=AUDIT_PROSE_TOL)
    ap.add_argument("--chunk-size", type=int, default=CHUNK_SIZE)
    ap.add_argument("--max-enum-comb", type=int, default=MAX_ENUM_COMB)
    ap.add_argument("--max-stored-diffs", type=int, default=MAX_STORED_DIFFS)
    ap.add_argument("--progress-checkpoint-every", type=int, default=PROGRESS_CHECKPOINT_EVERY)
    ap.add_argument("--no-resume-measure", action="store_true", help="ignore finished measure chunks")
    ap.add_argument("--no-resume-progress", action="store_true", help="ignore saved null progress prefixes")
    ap.add_argument("--run-label", default=None, help="optional label recorded nowhere but logged")
    return ap.parse_args()


def configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    logger.add(str(log_file), rotation="30 MB", level="DEBUG",
               format="{time:YYYY-MM-DD HH:mm:ss}|{level:<7}|{message}", enqueue=False)


def detect_cpu_quota() -> tuple[int, dict]:
    info: dict[str, Any] = {}
    try:
        parts = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        info["cpu.max"] = parts
        if parts[0] != "max":
            quota = math.ceil(int(parts[0]) / int(parts[1]))
            info["quota_cpus"] = quota
        else:
            quota = len(os.sched_getaffinity(0))
            info["affinity_cpus"] = quota
    except Exception as exc:
        info["cpu_error"] = f"{type(exc).__name__}: {exc}"
        quota = len(os.sched_getaffinity(0))
    return quota, info


def detect_container_ram_bytes() -> Optional[int]:
    for p in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            v = Path(p).read_text().strip()
            if v != "max" and int(v) < 1_000_000_000_000:
                return int(v)
        except Exception:
            pass
    return None


def apply_resource_limits(container_ram_bytes: Optional[int]) -> dict:
    rec: dict[str, Any] = {}
    ram_cap = 12 * 1024**3
    if container_ram_bytes is not None:
        ram_cap = min(ram_cap, int(0.75 * container_ram_bytes))
    rec["ram_cap_bytes"] = int(ram_cap)
    rec["ram_cap_gb"] = round(ram_cap / 1e9, 2)
    rec["cpu_limit_seconds"] = 14400
    if sys.platform.startswith("linux"):
        try:
            resource.setrlimit(resource.RLIMIT_AS, (ram_cap, ram_cap))
            rec["rlmit_as_set"] = True
        except Exception as exc:
            rec["rlmit_as_set"] = False
            rec["rlmit_as_error"] = f"{type(exc).__name__}: {exc}"
        try:
            resource.setrlimit(resource.RLIMIT_CPU, (14400, 14400))
            rec["rlmit_cpu_set"] = True
        except Exception as exc:
            rec["rlmit_cpu_set"] = False
            rec["rlmit_cpu_error"] = f"{type(exc).__name__}: {exc}"
    return rec


def package_versions() -> dict:
    out = {}
    for name in ("numpy", "pandas", "pyarrow", "Markdown", "py7zr", "loguru", "psutil"):
        try:
            out[name] = importlib.metadata.version(name)
        except Exception as exc:
            out[name] = None
            out[f"{name}_error"] = f"{type(exc).__name__}"
    return out


def environment_info(limits: dict) -> dict:
    quota, cpu_info = detect_cpu_quota()
    ram = detect_container_ram_bytes()
    return {
        "compute_profile": "cpu_basic container (CPU-only, no GPU)",
        "python_version": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
        "cpu_quota_cpus": int(quota),
        "cpu_cgroup_info": cpu_info,
        "cpu_affinity_count": len(os.sched_getaffinity(0)),
        "container_ram_limit_bytes": ram,
        "container_ram_limit_gb": round(ram / 1e9, 2) if ram else None,
        "process_ram_cap_bytes": limits["ram_cap_bytes"],
        "resource_limits_record": limits,
        "package_versions": package_versions(),
        "markdown_extension": "fenced_code",
        "python_markdown_rendering_rule": "markdown.markdown(text, extensions=['fenced_code'])",
    }


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_signature(args: argparse.Namespace, posts_xml: Optional[Path], ph_xml: Optional[Path]) -> str:
    """Config/code/input signature so chunk caches and null progress are invalidated on changes."""
    code_files = [
        "method.py", "text_measures.py", "tag_taxonomy.py", "stackexchange_parse.py",
        "measure_stage.py", "strata_analysis.py", "permutation_null.py",
        "analysis_stage.py", "gates_verdict.py", "artifacts.py", "provenance.py",
        "report_stage.py",
    ]
    h = hashlib.sha256()
    for name in code_files:
        p = ROOT / name
        if p.exists():
            h.update(name.encode("utf-8") + b"\0" + bytes.fromhex(_file_sha256(p)))
    cfg = {"snapshot_epoch": int(args.snapshot_epoch), "chunk_size": int(args.chunk_size)}
    for key, p in (("posts_xml", posts_xml), ("posthistory_xml", ph_xml)):
        if p is not None and Path(p).exists():
            st = Path(p).stat()
            cfg[f"{key}_bytes"] = int(st.st_size)
            cfg[f"{key}_mtime_ns"] = int(st.st_mtime_ns)
    try:
        cfg["markdown_version"] = importlib.metadata.version("Markdown")
    except Exception:
        cfg["markdown_version"] = None
    h.update(json.dumps(cfg, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()


def build_deviations(args: argparse.Namespace, parse_stats: dict, ph_stats: dict,
                     cal: dict, audit: dict, actual: int) -> list[dict]:
    expected = int(args.expected_questions)
    tag_facts = {k: parse_stats.get(k) for k in (
        "tags_pipe_format_questions", "tags_angle_format_questions", "tags_empty_questions",
    )}
    return [
        {
            "id": "tags_attribute_format_adaptation",
            "plan_pseudocode": "regex <([^<>]+)> over the Posts Tags attribute",
            "observed_dump": "Tags attribute is pipe-delimited, e.g. |power-management|notification|",
            "action": "parse_tags_attr splits on '|' first, falls back to <tag> regex if no pipe, otherwise a single token; lowercases/deduplicates; taxonomy unchanged",
            "facts": tag_facts,
            "why_required": "the plan's angle-bracket regex would parse zero tags from this dump",
        },
        {
            "id": "question_count_mismatch",
            "expected_question_count": expected,
            "actual_question_count": int(actual),
            "difference_actual_minus_expected": int(actual) - expected,
            "snapshot_filter": {
                "snapshot_epoch": int(args.snapshot_epoch),
                "snapshot_utc": (datetime.fromtimestamp(int(args.snapshot_epoch), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
                "n_questions_filtered_out_by_snapshot": int(parse_stats.get("n_questions_filtered_out_by_snapshot", 0)),
                "min_creation_utc": epoch_us_to_utc(parse_stats.get("min_epoch_us")),
                "max_creation_utc": epoch_us_to_utc(parse_stats.get("max_epoch_us")),
                "min_qid": parse_stats.get("min_qid"), "max_qid": parse_stats.get("max_qid"),
            },
            "action": "no rows altered or fabricated; actual count 414,451 is used in the question-count gate, which fails against the planned 408,150",
        },
        {
            "id": "calibration_questions_absent_from_pinned_snapshot",
            "missing_qids_in_snapshot": cal.get("missing_qids_in_snapshot"),
            "dump_max_question_id": parse_stats.get("max_qid"),
            "action": "calibration gate fails because both qids are not in the snapshot; no external body is used to fabricate calibration rows or measures",
            "external_live_api_diagnostic_only": {
                "source": "Stack Exchange API withbody query during preparation (not the pinned dump; not used in gate, measures, or verdict)",
                "q1509657": {"creation_unix": 1712358659, "day_label": "weekday", "owner": 217641,
                             "tags": ["22.04", "kubuntu", "kde", "plasma"],
                             "live_body_measure": {"raw": 504, "code": 146, "outside": 358, "prose": 72, "share": 146 / 504}},
                "q1509701": {"creation_unix": 1712423280, "day_label": "weekend", "owner": 217641,
                             "tags": ["networking", "22.04", "kubuntu", "network-manager", "internet"],
                             "live_body_measure": {"raw": 584, "code": 0, "outside": 584, "prose": 114, "share": 0.0}},
            },
        },
        {
            "id": "post_gate_descriptive_diagnostics_continued",
            "protocol_gates_ok": False,
            "action": "calibration and question-count gates failed before strata/null computation; descriptive strata placement and permutation diagnostics were nevertheless computed after the failure for Phase 11 deliverable completeness, but the verdict rule is pinned to cannot_tell and support claims are stopped",
            "why": "deviation from a strict stop-on-mismatch testing plan; no support claim is made and metadata strata remain descriptive only",
        },
        {
            "id": "sample_fingerprint_uses_actual_sample",
            "actual_sample_question_count": int(actual),
            "planned_count": expected,
            "action": "metadata.sample_fingerprint is SHA-256 over the actual frozen question Ids (sorted ascending, joined by newline), not over a hypothetical 408,150-row sample",
        },
    ]


def scope_limitations_list() -> list[str]:
    return [
        "single public Q&A site (Ask Ubuntu) and one pinned archive snapshot; no cross-site generalization",
        "UTC calendar day boundaries; weekend = Saturday/Sunday and weekday = Monday-Friday with no timezone adjustment",
        "comparison lives inside (OwnerUserId, tag) strata; unweighted median over strata gives each stratum one vote",
        "prolific accounts contribute many strata and OwnerUserId dependence is not resampled; no pooled contrast, account-cluster bootstrap interval, or half-width check is computed here (those belong to the sibling paired artifact)",
        "permutation null is conditional weekday/weekend label reassignment keeping stratum n and weekday count k fixed; it is not a causal model or an independent-question bootstrap",
        "null percentiles are randomization-tail diagnostics, not confidence intervals for the observed contrast",
        "raw chars count non-whitespace visible characters after stripping HTML/fence lines; code chars are non-whitespace inside <pre>; prose words are whitespace tokens outside <pre>; code share undefined when raw=0",
        "release-version metadata strata (numeric versions, codenames, flavors) are descriptive only and never support the hypothesis",
        "pinned dump gate failures: calibration questions 1509657/1509701 are absent and the question count is 414,451 not 408,150; verdict cannot_tell",
    ]


def _source_failure_context(args: argparse.Namespace, provenance_info: dict, root: Path,
                            t_elapsed: float, env_info: dict, pid: int,
                            wall_start: str, wall_end: str, message: str) -> dict:
    z_i = np.zeros(0, dtype=np.int64)
    z_f = np.zeros(0, dtype=np.float64)
    z_b = np.zeros(0, dtype=bool)
    parse_stats = {
        "n_rows_total": 0, "post_type_counts": {}, "n_question_rows_before_snapshot_filter": 0,
        "n_questions_filtered_out_by_snapshot": 0, "n_questions_kept": 0,
        "owner_missing_questions": 0, "owner_nonpositive_questions": 0,
        "creation_date_parse_errors": 0, "body_missing_questions": 0,
        "tags_empty_questions": 0, "tags_pipe_format_questions": 0,
        "tags_angle_format_questions": 0, "min_epoch_us": None, "max_epoch_us": None,
        "min_qid": None, "max_qid": None,
    }
    ph_stats = {
        "posthistory_file_present": False, "n_rows_total": 0,
        "n_rows_matching_kept_questions": 0, "body_revision_rows_type2": 0,
        "body_revision_rows_type5": 0, "body_revision_rows_type8": 0,
        "questions_with_type2_row": 0, "questions_with_body_revisions": 0,
        "questions_single_body_revision_type2": 0, "questions_body_revisions_multiple": 0,
        "questions_multi_or_other_without_type2": 0, "questions_with_zero_body_rev_rows": 0,
        "posthistory_parse_errors": 0,
    }
    cal = evaluate_calibration(z_i, z_i, z_b, {
        "raw_chars": z_i, "code_chars": z_i, "outside_chars": z_i,
        "prose_words": z_i, "code_share": z_f,
    })
    audit = evaluate_parser_audit(z_i, z_b, [], z_i, z_i, z_i, seed=int(args.seed),
                                  audit_n=int(args.audit_n), audit_min_agree=int(args.audit_min_agree),
                                  code_raw_tol=int(args.audit_code_tol), prose_tol=int(args.audit_prose_tol), logger=None)
    strata_keys = {}
    checked = build_checked_pair_info(z_i, z_i, z_i, z_b, [], z_i, z_f,
                                      {"strata_keys": strata_keys}, [], [])
    perm_summaries = {}
    for name in ("all_topic", "close_topic", "metadata"):
        perm_summaries[name] = {
            "available": False, "n_strata": 0, "observed": None,
            "draws": int(args.draws), "seed": int(args.seed), "reason": message,
        }
    strata_out = {
        "strata_res": {"strata_keys": strata_keys, "summary_rows": [], "diagnostics": {}},
        "topic_strata": [], "close_topic_strata": [], "metadata_strata": [],
        "strata_summary_csv_path": None, "strata_summary_rows_count": 0,
        "counts_strata": {
            "n_topic_strata": 0, "n_close_topic_strata": 0, "n_metadata_strata": 0,
            "n_topic": 0, "n_close": 0, "n_metadata": 0,
            "distinct_owners_topic": 0, "distinct_topic_tags": 0,
            "distinct_owners_close_topic": 0, "distinct_topic_tags_close_topic": 0,
            "distinct_owners_metadata": 0, "distinct_metadata_tags": 0,
            "distinct_owners_all_qualified_strata": 0,
            "distinct_tags_all_qualified_strata": 0, "strata_diagnostics": {},
        },
        "observed_statistics": {"all_topic": None, "close_topic": None, "metadata": None,
                                "sign": "weekend minus weekday",
                                "definition": "unweighted median over strata of paired weekend-minus-weekday code-share differences"},
        "checked_pair_strata": checked,
        "null_stats": {"all_topic": z_f, "close_topic": z_f, "metadata": z_f},
        "perm_summaries": perm_summaries,
        "elapsed_seconds": 0.0,
    }
    vm = validate_measures(z_i, z_i, z_i, z_i, z_i, z_f, z_b, z_b)
    vn = validate_null_summaries(strata_out["null_stats"], perm_summaries, int(args.draws))
    det = {"available": False, "ok": False, "reason": message}
    gates_v = {
        "calibration_pass": False, "parser_audit_pass": bool(audit["parser_audit_pass"]),
        "question_count_match": bool(0 == int(args.expected_questions)),
        "parser_audit_agreements": int(audit["agreements"]), "parser_audit_audited": int(audit["audited_n"]),
        "parser_audit_min_agree": int(args.audit_min_agree),
        "question_count_actual": 0, "question_count_expected": int(args.expected_questions),
    }
    verdict = compute_verdict(gates_v, perm_summaries, 0, 0, int(args.min_strata),
                              float(args.tail_threshold), float(args.code_share_threshold))
    return {
        "args": args, "out_dir": Path(args.out_dir).resolve(), "checkpoint_dir": Path(args.checkpoint_dir).resolve(),
        "posts_xml": provenance_info.get("posts_xml"), "posthistory_xml": provenance_info.get("posthistory_xml"),
        "posthistory_available": False, "provenance_info": provenance_info,
        "parse_stats": parse_stats, "posthistory_stats": ph_stats,
        "measure_info": {"rows": 0, "route_counts": {}, "fallback_flag_count": 0,
                         "measure_error_count": 0, "measure_error_rows_first50": [],
                         "chunks_info": [], "computed_chunks": 0, "cached_chunks": 0,
                         "chunk_size": int(args.chunk_size), "elapsed_seconds": 0.0, "peak_rss_gb": 0.0},
        "calibration": cal, "parser_audit": audit, "strata_out": strata_out,
        "validation_measures": vm, "validation_null": vn, "determinism_check": det,
        "verdict": verdict, "taxonomy_audit": taxonomy_audit(),
        "question_count_actual": 0, "question_count_expected": int(args.expected_questions),
        "question_count_match": bool(0 == int(args.expected_questions)),
        "sample_fingerprint": compute_sample_fingerprint(z_i),
        "snapshot_epoch": int(args.snapshot_epoch),
        "archive_url": ARCHIVE_URL, "archive_expected_bytes": ARCHIVE_EXPECTED_BYTES,
        "archive_metadata_mtime": ARCHIVE_METADATA_MITEME,
        "question_text": QUESTION_TEXT, "draws": int(args.draws),
        "phase_timings": {"source_resolution_and_failure_report": round(t_elapsed, 2)},
        "total_elapsed": float(t_elapsed), "peak_rss_gb": rss_gb(), "pid": pid,
        "wall_start": wall_start, "wall_end": wall_end, "rss_after_phases": {}, "environment": env_info,
        "scope_limitations": scope_limitations_list(),
        "deviations": build_deviations(args, parse_stats, ph_stats, cal, audit, 0)
                     + [{"id": "source_unavailable", "message": message}],
    }


def run_pipeline(args: argparse.Namespace) -> int:
    t_start = time.time()
    wall_start = utc_now()
    out_dir = Path(args.out_dir).resolve()
    checkpoint_dir = Path(args.checkpoint_dir).resolve()
    scratch_dir = Path(args.scratch_dir).resolve()
    archive_path = Path(args.archive_path).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir.mkdir(parents=True, exist_ok=True)

    container_ram = detect_container_ram_bytes()
    limits = apply_resource_limits(container_ram)
    env_info = environment_info(limits)
    pid = os.getpid()
    logger.info(f"method start pid={pid} label={args.run_label!r} out_dir={_rel(out_dir)} checkpoint_dir={_rel(checkpoint_dir)}")
    logger.info(
        f"environment python={env_info['python_version']} cpu_quota={env_info['cpu_quota_cpus']} "
        f"container_ram_gb={env_info['container_ram_limit_gb']} process_ram_cap_gb={limits['ram_cap_gb']} "
        f"cpu_time_limit_s={limits['cpu_limit_seconds']}"
    )

    provenance_info = ensure_inputs(
        args.posts_xml, args.posthistory_xml, archive_path=archive_path,
        scratch_dir=scratch_dir, load_archive=True,
    )
    posts_xml = provenance_info.get("posts_xml")
    ph_xml = provenance_info.get("posthistory_xml")
    if not provenance_info.get("source_ok") or not posts_xml:
        msg = "pinned input unavailable or failed provenance verification: " + "; ".join(provenance_info.get("errors", []))
        logger.error(msg)
        ctx_fail = _source_failure_context(args, provenance_info, ROOT, time.time() - t_start,
                                          env_info, pid, wall_start, utc_now(), msg)
        results_fail = assemble_results(ctx_fail, ROOT)
        written = write_deliverables(results_fail, out_dir, ctx_fail)
        logger.info(f"source-failure cannot_tell deliverable written: {_rel(written['full_method_out_json'])}")
        return 0

    posts_p = Path(posts_xml)
    ph_p = Path(ph_xml) if ph_xml else None
    if not provenance_info.get("posthistory_available"):
        logger.warning("PostHistory.xml unavailable: posthistory-dependent routes will fall back; audit/calibration expected to fail")
    signature = build_signature(args, posts_p, ph_p)
    logger.info(f"input mode={provenance_info.get('mode')} posts_selected={posts_p.name} posthistory_available={provenance_info.get('posthistory_available')} signature={signature[:12]}")

    phase_timings: dict[str, float] = {}
    rss_after: dict[str, float] = {}
    peak_rss = rss_gb()

    # ---- Phase 2: streaming parse ----
    t0 = time.time()
    try:
        parse_res = parse_posts(posts_xml, snapshot_epoch=int(args.snapshot_epoch))
    except Exception:
        logger.error("Posts.xml parse failed")
        raise
    phase_timings["parse_posts"] = round(time.time() - t0, 2)
    ps = parse_res["stats"]
    qids = parse_res["qids"]; owners = parse_res["owners"]; epoch_us = parse_res["epoch_us"]
    weekend = parse_res["weekend"]; tags = parse_res["tags"]
    actual = int(len(qids))
    qmatch = bool(actual == int(args.expected_questions))
    ps["tag_memberships_total"] = int(sum(len(tup) for tup in tags))
    ps["distinct_tags_all_questions"] = int(len({tag for tup in tags for tag in tup}))
    logger.info(
        f"Posts parsed rows={ps['n_rows_total']} post_types={ps['post_type_counts']} "
        f"questions_before_snapshot_filter={ps['n_question_rows_before_snapshot_filter']} "
        f"filtered_by_snapshot={ps['n_questions_filtered_out_by_snapshot']} kept={actual} "
        f"owner_missing={ps['owner_missing_questions']} owner_nonpositive={ps['owner_nonpositive_questions']} "
        f"tags_pipe={ps['tags_pipe_format_questions']} tags_angle={ps['tags_angle_format_questions']} "
        f"body_missing={ps['body_missing_questions']} parse_errors={ps['creation_date_parse_errors']} "
        f"max_qid={ps['max_qid']} question_count_match={qmatch}"
    )
    peak_rss = max(peak_rss, rss_gb()); rss_after["after_parse_posts"] = round(rss_gb(), 3)

    t0 = time.time()
    try:
        ph_res = parse_posthistory(ph_xml, qids)
    except Exception:
        logger.error("PostHistory.xml parse failed")
        raise
    phase_timings["parse_posthistory"] = round(time.time() - t0, 2)
    ph = ph_res["stats"]
    logger.info(
        f"PostHistory parsed rows={ph['n_rows_total']} matching_kept={ph['n_rows_matching_kept_questions']} "
        f"type2={ph['body_revision_rows_type2']} type5={ph['body_revision_rows_type5']} type8={ph['body_revision_rows_type8']} "
        f"single_body_revision={ph['questions_single_body_revision_type2']} multiple={ph['questions_body_revisions_multiple']} "
        f"no_type2={ph['questions_multi_or_other_without_type2']} zero_rev={ph['questions_with_zero_body_rev_rows']}"
    )
    peak_rss = max(peak_rss, rss_gb()); rss_after["after_parse_posthistory"] = round(rss_gb(), 3)

    # ---- Phase 3: resumable chunked measures ----
    t0 = time.time()
    meas = compute_and_write_measures(
        qids=qids, owners=owners, epoch_us=epoch_us, weekend=weekend,
        tags=tags, body=parse_res["body"], initial_text=ph_res["initial_text"],
        single=ph_res["single_body_revision"], has_type2=ph_res["has_type2"],
        revcount=ph_res["body_rev_count"], chunk_size=int(args.chunk_size),
        checkpoint_dir=checkpoint_dir, out_dir=out_dir, signature=signature,
        logger=logger, resume=(not args.no_resume_measure),
    )
    phase_timings["measure"] = round(float(meas["elapsed_seconds"]), 2)
    peak_rss = max(peak_rss, float(meas.get("peak_rss_gb", 0.0)), rss_gb())
    rss_after["after_measure"] = round(rss_gb(), 3)
    logger.info(
        f"measure done rows={meas['rows']} routes={meas['route_counts']} "
        f"fallback={meas['fallback_flag_count']} errors={meas['measure_error_count']} "
        f"chunks computed={meas['computed_chunks']} cached={meas['cached_chunks']} elapsed={meas['elapsed_seconds']}s"
    )
    arrays = meas["arrays"]
    raw_chars = arrays["raw_chars"]; code_chars = arrays["code_chars"]; outside_chars = arrays["outside_chars"]
    prose_words = arrays["prose_words"]; code_share = arrays["code_share"]

    # ---- Phase 4: calibration gate and parser audit ----
    t0 = time.time()
    cal = evaluate_calibration(qids, owners, weekend, arrays)
    phase_timings["calibration"] = round(time.time() - t0, 2)
    logger.info(
        f"calibration_pass={cal['calibration_pass']} missing_qids={cal['missing_qids_in_snapshot']} "
        f"per_q={ {k: v['pass'] for k, v in cal['per_question'].items()} }"
    )

    t0 = time.time()
    audit = evaluate_parser_audit(
        qids, ph_res["single_body_revision"], ph_res["initial_text"],
        raw_chars, code_chars, prose_words, seed=int(args.seed), audit_n=int(args.audit_n),
        audit_min_agree=int(args.audit_min_agree), code_raw_tol=int(args.audit_code_tol),
        prose_tol=int(args.audit_prose_tol), logger=logger,
    )
    phase_timings["parser_audit"] = round(time.time() - t0, 2)
    logger.info(f"parser_audit_pass={audit['parser_audit_pass']} agreements={audit['agreements']}/{audit['audited_n']} errors={audit['errors']}")

    # Release large raw body/Markdown text lists; keep compact arrays/tags.
    del parse_res["body"]
    del ph_res["initial_text"]
    del ph_res["type2_min_id"]
    del ph_res["first_body_type"]
    del ph_res["body_rev_count"]
    ph_bool = ph_res["single_body_revision"]  # used only for the audit; release after it
    del ph_res, ph_bool
    gc.collect()
    peak_rss = max(peak_rss, rss_gb()); rss_after["after_text_release"] = round(rss_gb(), 3)
    logger.info(f"large text lists released; rss={rss_gb():.2f}GB")

    # ---- Phases 5-9: strata, permutation nulls, validations ----
    t0 = time.time()
    strata_out = run_strata_and_nulls(
        qids=qids, owners=owners, epoch_us=epoch_us, weekend=weekend, tags=tags,
        raw_chars=raw_chars, code_share=code_share,
        close_window_seconds=int(args.close_window_seconds),
        checkpoint_dir=checkpoint_dir, out_dir=out_dir, signature=signature,
        seed=int(args.seed), draws=int(args.draws), max_enum_comb=int(args.max_enum_comb),
        max_stored_diffs=int(args.max_stored_diffs),
        progress_checkpoint_every=int(args.progress_checkpoint_every),
        resume_progress=(not args.no_resume_progress), logger=logger, save_csv=True,
        perm_npz_relative=f"{_rel(out_dir)}/permutation_null_statistics.npz",
        progress_checkpoint_dir_relative=f"{_rel(checkpoint_dir)}/perm_progress",
    )
    phase_timings["strata_and_permutation_null"] = round(float(strata_out["elapsed_seconds"]), 2)
    peak_rss = max(peak_rss, rss_gb()); rss_after["after_strata_and_null"] = round(rss_gb(), 3)

    t0 = time.time()
    vm = validate_measures(qids, raw_chars, code_chars, outside_chars, prose_words,
                           code_share, arrays["measure_error"], arrays["fallback_flag"])
    vn = validate_null_summaries(strata_out["null_stats"], strata_out["perm_summaries"], int(args.draws))
    det = determinism_subset_check(
        strata_out["topic_strata"], seed=int(args.seed), draws=int(args.draws),
        max_enum_comb=int(args.max_enum_comb), max_stored_diffs=int(args.max_stored_diffs),
    )
    phase_timings["validations_and_determinism"] = round(time.time() - t0, 2)
    logger.info(
        f"validation measure_ok={vm['all_count_invariants_ok']} null_ok={vn['all_ok']} "
        f"determinism_ok={det.get('ok')} (subset={det.get('subset_size')} draws={det.get('subset_draws')})"
    )
    peak_rss = max(peak_rss, rss_gb()); rss_after["after_validation"] = round(rss_gb(), 3)

    counts_strata = strata_out["counts_strata"]
    gate_inputs = {
        "calibration_pass": bool(cal["calibration_pass"]),
        "parser_audit_pass": bool(audit["parser_audit_pass"]),
        "question_count_match": qmatch,
        "parser_audit_agreements": int(audit["agreements"]),
        "parser_audit_audited": int(audit["audited_n"]),
        "parser_audit_min_agree": int(args.audit_min_agree),
        "question_count_actual": actual,
        "question_count_expected": int(args.expected_questions),
    }
    verdict = compute_verdict(
        gate_inputs, strata_out["perm_summaries"], int(counts_strata["n_topic_strata"]),
        int(counts_strata["n_close_topic_strata"]), int(args.min_strata),
        float(args.tail_threshold), float(args.code_share_threshold),
    )
    logger.info(
        f"verdict={verdict['verdict']} support_claim_stopped={verdict['support_claim_stopped']} "
        f"reason={verdict['reason']}"
    )

    tax_audit = taxonomy_audit()
    fingerprint = compute_sample_fingerprint(qids)

    ctx = {
        "args": args, "out_dir": out_dir, "checkpoint_dir": checkpoint_dir,
        "posts_xml": posts_xml, "posthistory_xml": ph_xml,
        "posthistory_available": bool(provenance_info.get("posthistory_available")),
        "provenance_info": provenance_info,
        "parse_stats": ps, "posthistory_stats": ph, "measure_info": meas,
        "calibration": cal, "parser_audit": audit, "strata_out": strata_out,
        "validation_measures": vm, "validation_null": vn, "determinism_check": det,
        "verdict": verdict, "taxonomy_audit": tax_audit,
        "question_count_actual": actual, "question_count_expected": int(args.expected_questions),
        "question_count_match": qmatch, "sample_fingerprint": fingerprint,
        "snapshot_epoch": int(args.snapshot_epoch),
        "archive_url": ARCHIVE_URL, "archive_expected_bytes": ARCHIVE_EXPECTED_BYTES,
        "archive_metadata_mtime": ARCHIVE_METADATA_MITEME,
        "question_text": QUESTION_TEXT, "draws": int(args.draws),
        "phase_timings": phase_timings, "total_elapsed": time.time() - t_start,
        "peak_rss_gb": max(peak_rss, rss_gb()), "pid": pid,
        "wall_start": wall_start, "wall_end": utc_now(),
        "rss_after_phases": rss_after, "environment": env_info,
        "scope_limitations": scope_limitations_list(),
        "deviations": build_deviations(args, ps, ph, cal, audit, actual),
    }

    t0 = time.time()
    results = assemble_results(ctx, ROOT)
    written = write_deliverables(results, out_dir, ctx)
    phase_timings["report_and_write"] = round(time.time() - t0, 2)
    total_elapsed = time.time() - t_start
    logger.info(
        f"deliverables written full_json_bytes={written['sizes']['full_method_out_json_bytes']} "
        f"audit_csv_bytes={written['sizes']['parser_audit_csv_bytes']} "
        f"null_npz_bytes={written['sizes']['permutation_null_npz_bytes']} total_elapsed={total_elapsed:.1f}s"
    )

    # Inject writer-authored prose after the structured output exists. In pinned
    # archive mode the repository's prose files are the defaults; fixture runs
    # use explicit paths only.
    summary_path: Optional[Path] = Path(args.summary_file) if args.summary_file else None
    notes_path: Optional[Path] = Path(args.method_notes_file) if args.method_notes_file else None
    if args.posts_xml is None and args.posthistory_xml is None:
        if summary_path is None and (ROOT / "metadata_summary.txt").is_file():
            summary_path = ROOT / "metadata_summary.txt"
        if notes_path is None and (ROOT / "metadata_method_notes.txt").is_file():
            notes_path = ROOT / "metadata_method_notes.txt"
    summary_text = summary_path.read_text().strip() if summary_path and summary_path.exists() else None
    notes_text = notes_path.read_text().strip() if notes_path and notes_path.exists() else None
    if summary_text is not None or notes_text is not None:
        update_prose_in_full_method_out(Path(written["full_method_out_json"]),
                                        summary_text=summary_text, method_notes_text=notes_text)
        logger.info("writer prose injected into metadata.summary/method_notes")

    logger.info(f"method complete verdict={verdict['verdict']} elapsed={total_elapsed:.1f}s peak_rss={peak_rss:.2f}GB")
    return 0


@logger.catch(reraise=True)
def main() -> int:
    args = parse_args()
    configure_logging(Path(args.log_file))
    return run_pipeline(args)


if __name__ == "__main__":
    sys.exit(main())
