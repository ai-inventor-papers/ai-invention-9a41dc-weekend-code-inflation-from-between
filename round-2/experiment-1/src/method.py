#!/usr/bin/env python3
"""Ask Ubuntu weekend question-length experiment (GEN_ART artifact executor, gen_plan_experiment_1_idx1).

Runs: pinned corpus verification -> Posts scan -> PostHistory type-2 join/render -> calibration gate ->
parser audit -> pooled bootstrap -> account-tag strata + temporally close strata -> account-cluster
bootstrap -> diagnostics -> verdict/checks/supporting files -> metadata core. Reader-facing prose is
written by the writer subagent; --finalize attaches it and writes full_method_out.json once.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import resource
import sys
import time
import traceback
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import numpy as np  # noqa: E402
from loguru import logger  # noqa: E402

from config import (  # noqa: E402
    ARCHIVE_FILENAME, ARCHIVE_SIZE, ARCHIVE_SHA1, AUDIT_N, AUDIT_SEED, CALIB_OWNER, CLOSE_WINDOW,
    DRAWS, EXPECTED_QUESTION_COUNT, SEED, SNAPSHOT, THRESH_CHARS, THRESH_PROSE, THRESH_SHARE,
    MAX_SHARE_HALF_WIDTH, MAX_POOLED_CHARS_HALF_WIDTH, MIN_STRATA,
)
from audit import run_parser_audit  # noqa: E402
from output import build_meta_core, finalize_output  # noqa: E402
from pipeline import (  # noqa: E402
    environment_record, load_or_run_stage1, read_json, run_stage3, settings_hash, verify_pinned_corpus, write_json,
)
from report import (  # noqa: E402
    build_checked_pair, build_checks_lines, build_data_summary, build_settings_record, build_verdict,
    combined_data, evaluate_calibration, write_support_files,
)
from stats_stages import (  # noqa: E402
    compute_diagnostics, run_paired, run_pooled, run_strata, write_strata_csv,
)


def _configure_logging() -> None:
    logs = ROOT / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    logger.add(logs / "method.log", rotation="50 MB", retention=10, level="DEBUG",
               format="{time:YYYY-MM-DD HH:mm:ss}|{level:<7}|{message}")


def _apply_resource_caps() -> dict:
    """Apply cgroup-aware RAM/CPU caps with headroom for the 16 GB container."""
    mem_bytes = None
    for p in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            v = Path(p).read_text().strip()
            if v != "max" and int(v) < 10**15:
                mem_bytes = int(v)
                break
        except (FileNotFoundError, ValueError):
            pass
    cap = int(mem_bytes * 0.88) if mem_bytes else 14 * 1024**3
    # Keep at least 1 GB breathing room below the hard cgroup limit.
    if mem_bytes:
        cap = min(cap, mem_bytes - 1024**3)
    info = {"cgroup_memory_limit_bytes": mem_bytes, "rl_as_cap_bytes": cap}
    try:
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
        info["RLIMIT_AS_set"] = True
    except (ValueError, OSError) as exc:
        info["RLIMIT_AS_set"] = False
        info["RLIMIT_AS_error"] = str(exc)
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (6 * 3600, 6 * 3600))
        info["RLIMIT_CPU_set"] = True
    except (ValueError, OSError) as exc:
        info["RLIMIT_CPU_set"] = False
        info["RLIMIT_CPU_error"] = str(exc)
    return info


def _assert_data_invariants(stage1: dict, stage3: dict) -> None:
    a1 = stage1["arrays"]; a3 = stage3["arrays"]
    n = int(a1["qids"].shape[0])
    wk = int(a1["is_weekend"].astype(bool).sum())
    if n != int(a1["ts"].shape[0]) or n != int(a1["owner"].shape[0]) or n != int(a3["raw"].shape[0]):
        raise RuntimeError("array lengths differ across stage arrays")
    if (n - wk) != int(stage1["meta"]["weekday_count"]) or wk != int(stage1["meta"]["weekend_count"]):
        raise RuntimeError("weekday/weekend counts inconsistent with meta")
    if wk + (n - wk) != n:
        raise RuntimeError("weekday+weekend != eligible count")
    if not np.array_equal(a3["raw"], a3["code"] + a3["outside"]):
        raise RuntimeError("raw != code + outside in final measures")
    if np.any(a3["raw"] < 0) or np.any(a3["code"] < 0) or np.any(a3["outside"] < 0) or np.any(a3["prose"] < 0):
        raise RuntimeError("negative measure values")
    pos = a3["raw"] > 0
    sh = a3["share"][pos]
    if np.any(sh < 0.0) or np.any(sh > 1.0):
        raise RuntimeError("defined share outside [0,1]")
    if np.any(np.isnan(a3["share"][pos])):
        raise RuntimeError("NaN share for raw>0")
    rc = stage3["meta"]["route_counts"]
    if sum(rc.values()) != n:
        raise RuntimeError("route counts do not sum to eligible count")
    missing_owner = int((a1["owner"] < 0).sum())
    if missing_owner != int(stage1["meta"]["missing_owner_count"]):
        raise RuntimeError("missing owner count inconsistent")


def compute(args: argparse.Namespace) -> dict:
    """Full production computation; writes supporting results, checkpointed bootstraps and metadata core."""
    _configure_logging()
    caps = _apply_resource_caps()
    logger.info("Environment: {} caps={}", environment_record(), caps)
    logger.info("Protocol: convention={} seed={} draws={} audit_n={} expected_questions={} snapshot={}",
                args.convention, args.seed, args.draws, args.audit_n, EXPECTED_QUESTION_COUNT, SNAPSHOT)
    run_t0 = time.time()
    elapsed: dict = {}

    corpus = verify_pinned_corpus(ROOT)
    if not corpus["corpus_verified"]:
        # Acquisition/extraction failure is itself a gate failure; continue only if the two XML files exist.
        posts = ROOT / "scratch" / "extracted" / "Posts.xml"
        ph = ROOT / "scratch" / "extracted" / "PostHistory.xml"
        if not (posts.is_file() and ph.is_file()):
            logger.error("Pinned corpus files unavailable; cannot run experiment")
            raise RuntimeError("pinned corpus unavailable; restore via download + extraction scripts")

    t1 = time.time()
    stage1 = load_or_run_stage1(ROOT, args.convention, SNAPSHOT, force=args.force,
                               checkpoint_branch=args.checkpoint_branch)
    elapsed["stage1_run_s"] = round(time.time() - t1, 2)
    logger.info("Stage 1: eligible questions={} weekday={} weekend={} missing_owner={} distinct_tags={} loaded_from_checkpoint={}",
                int(stage1["arrays"]["qids"].shape[0]), stage1["meta"]["weekday_count"], stage1["meta"]["weekend_count"],
                stage1["meta"]["missing_owner_count"], len(stage1["vocab"]), stage1.get("loaded_from_checkpoint"))

    t2 = time.time()
    stage3, audit_texts = run_stage3(ROOT, stage1, args.convention, args.seed, args.audit_n,
                                     force=args.force, checkpoint_branch=args.checkpoint_branch)
    elapsed["stage3_run_s"] = round(time.time() - t2, 2)
    logger.info("Stage 3 routes={} flags={} raw_zero={} share_defined={} loaded_from_checkpoint={}",
                stage3["meta"]["route_counts"], stage3["meta"]["flags"], stage3["meta"]["raw_zero_count"],
                stage3["meta"]["share_defined_count"], stage3.get("loaded_from_checkpoint"))
    _assert_data_invariants(stage1, stage3)

    t3 = time.time()
    audit = run_parser_audit(ROOT, stage1, stage3, args.convention, args.audit_n, args.seed,
                             audit_texts=audit_texts, force=args.force)
    elapsed["parser_audit_run_s"] = round(time.time() - t3, 2)

    vocab = stage1["vocab"]
    data = combined_data(stage1, stage3)

    calibration = evaluate_calibration(stage1, stage3, vocab)
    logger.info("CALIBRATION gate: pass={} found={}/2 missing={} details={}",
                calibration["pass"], calibration["found_count"], calibration["missing_ids"],
                calibration["mismatch_details"])
    logger.info("Parser audit: agree={}/{} passed={}", audit["agree_count"], audit["audited_count"],
                audit["audit_gate_passed"])

    t4 = time.time()
    pooled = run_pooled(ROOT, data, args.convention, draws=args.draws, seed=args.seed,
                        force=args.force, workers=args.workers)
    elapsed["pooled_run_s"] = round(time.time() - t4, 2)

    t5 = time.time()
    strata = run_strata(data, vocab, args.convention)
    elapsed["strata_run_s"] = round(time.time() - t5, 2)
    counts = strata["counts"]

    t6 = time.time()
    paired = run_paired(ROOT, strata, args.convention, draws=args.draws, seed=args.seed,
                        force=args.force, workers=args.workers)
    elapsed["paired_run_s"] = round(time.time() - t6, 2)

    diagnostics = compute_diagnostics(strata, pooled, data, vocab)
    results_dir = ROOT / "results"
    write_strata_csv(results_dir / "paired_strata.csv", strata)

    probe = None
    probe_path = results_dir / "calibration_live_api_probe.json"
    if probe_path.exists():
        probe = read_json(probe_path)
    checked_pair = build_checked_pair(data, vocab, probe)

    data_summary = build_data_summary(stage1, stage3, corpus, audit)
    verdict = build_verdict(corpus, calibration, audit, pooled, paired, counts, data_summary)
    checks_lines = build_checks_lines(verdict, calibration, audit, pooled, paired, counts, corpus, data_summary)
    logger.info("VERDICT: {} | {}", verdict["category"], verdict["reason"])
    logger.info("Gate failures: {}", verdict["gate_failures"])
    logger.info("Non-protocol exploratory category if gates ignored: {}", verdict["exploratory_nonprotocol_category"])
    for ln in checks_lines:
        logger.info("CHECK: {}", ln)
    logger.info("KEY EXPLORATORY CONTRASTS (non-verdict): pooled raw diff={:.3f} CI=[{:.3f},{:.3f}], code diff={:.3f} CI=[{:.3f},{:.3f}], "
                "topic_all share median={} CI=[{},{}], topic_close share median={} CI=[{},{}]",
                pooled["measures"]["raw"]["diff"], pooled["measures"]["raw"]["ci_lo"], pooled["measures"]["raw"]["ci_hi"],
                pooled["measures"]["code"]["diff"], pooled["measures"]["code"]["ci_lo"], pooled["measures"]["code"]["ci_hi"],
                paired["sets"]["topic_all"]["share"].get("median_diff"), paired["sets"]["topic_all"]["share"].get("ci_lo"),
                paired["sets"]["topic_all"]["share"].get("ci_hi"), paired["sets"]["topic_close"]["share"].get("median_diff"),
                paired["sets"]["topic_close"]["share"].get("ci_lo"), paired["sets"]["topic_close"]["share"].get("ci_hi"))

    settings = build_settings_record(args.convention, args.draws, args.seed)
    settings["settings_hashes"] = {
        "stage1": settings_hash({"stage": "stage1", "convention": args.convention, "snapshot": SNAPSHOT,
                                 "archive_size": ARCHIVE_SIZE, "archive_sha1": ARCHIVE_SHA1, "numpy": np.__version__}),
        "stage3": settings_hash({"stage": "stage3", "convention": args.convention, "snapshot": SNAPSHOT,
                                 "seed": args.seed, "archive_size": ARCHIVE_SIZE,
                                 "archive_sha1": ARCHIVE_SHA1, "numpy": np.__version__,
                                 "markdown": __import__("pipeline")._markdown_version()}),
        "audit": settings_hash({"stage": "parser_audit", "convention": args.convention,
                                "audit_n": args.audit_n, "seed": args.seed,
                                "snapshot": SNAPSHOT, "tol_code": 2, "tol_raw": 2, "tol_prose": 1}),
    }
    write_support_files(ROOT, data_summary, calibration, audit, pooled, paired, diagnostics, checked_pair,
                        verdict, checks_lines, settings)

    elapsed["compute_total_s"] = round(time.time() - run_t0, 2)
    meta_core = build_meta_core(corpus, stage1, stage3, audit, calibration, pooled, paired, counts,
                                diagnostics, checked_pair, verdict, checks_lines, data_summary, settings, elapsed)
    write_json(results_dir / "metadata_core.json", meta_core)
    logger.info("Saved metadata core {} ({} bytes)", results_dir / "metadata_core.json",
                (results_dir / "metadata_core.json").stat().st_size)

    summary_file = ROOT / args.summary_file
    title_file = ROOT / args.title_file
    if args.finalize_now or (summary_file.exists() and title_file.exists()):
        try:
            finalize_output(ROOT, summary_file=args.summary_file, title_file=args.title_file,
                            meta_core_file=args.meta_core_file, out_file=args.out_file)
        except Exception as exc:
            logger.error("Finalization skipped: {}", exc)
    else:
        logger.info("Reader prose not present yet; metadata_core saved. After writer prose, run: "
                    "python method.py --finalize")

    gc.collect()
    return meta_core


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--convention", default="block_only", choices=("block_only", "all_tags", "no_boundary"))
    p.add_argument("--draws", type=int, default=DRAWS)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--audit-n", type=int, default=AUDIT_N, dest="audit_n")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--force", action="store_true", help="ignore/overwrite checkpoints and caches")
    p.add_argument("--smoke", action="store_true", help="run small synthetic fixture smoke test in test_run/ and exit")
    p.add_argument("--checkpoint-branch", default="checkpoints", dest="checkpoint_branch")
    p.add_argument("--finalize", action="store_true", help="only attach writer prose and write full_method_out.json")
    p.add_argument("--finalize-now", action="store_true", dest="finalize_now", help="finalize at end of compute if prose files exist")
    p.add_argument("--summary-file", default="results/final_summary.txt")
    p.add_argument("--title-file", default="results/final_title.txt")
    p.add_argument("--meta-core-file", default="results/metadata_core.json", dest="meta_core_file")
    p.add_argument("--out-file", default="full_method_out.json", dest="out_file")
    return p.parse_args()


@logger.catch(reraise=True)
def main() -> None:
    args = parse_args()
    _configure_logging()
    if args.finalize:
        finalize_output(ROOT, summary_file=args.summary_file, title_file=args.title_file,
                        meta_core_file=args.meta_core_file, out_file=args.out_file)
        logger.info("Finalized {}", ROOT / args.out_file)
        return
    if args.smoke:
        from smoke_harness import run_smoke
        run_smoke(ROOT / "test_run", draws=100, audit_n=20, convention=args.convention)
        logger.info("Smoke test complete: {}", ROOT / "test_run" / "full_method_out_test.json")
        return
    compute(args)


if __name__ == "__main__":
    main()
