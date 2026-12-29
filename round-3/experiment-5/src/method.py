#!/usr/bin/env python3
"""Method entry point for experiment gen_plan_experiment_2_idx2.

Usage:
  python method.py                       # live run -> results/* + results/metadata_core.json
  python method.py --finalize            # build full_method_out.json from results/*
  python method.py --smoke               # offline synthetic smoke run -> test_run/* only

The live run queries the Stack Exchange API sequentially (one request at a
time), writes every raw attempt to results/api_requests.jsonl, then analyses it
into results/*.json and results/checks.txt.  The writer-authored title/summary
files (results/final_title.txt, results/final_summary.txt) are merged by
--finalize into full_method_out.json (schema exp_gen_sol_out).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from loguru import logger  # noqa: E402


def _resolve_inside_workspace(value: str | None, default: Path) -> Path:
    """Resolve a relative path against the workspace root; refuse writes outside."""
    if value is None:
        return default
    p = Path(value)
    if not p.is_absolute():
        p = (ROOT / p)
    resolved = p.resolve()
    root_resolved = ROOT.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        raise ValueError(f"path must stay inside the workspace: {value}")
    return resolved


def configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger.remove()
    fmt = "{time:YYYY-MM-DDTHH:mm:ssZ} | {level: <8} | {message}"
    logger.add(sys.stderr, level="INFO", format=fmt)
    logger.add(str(log_file), level="DEBUG", format=fmt, enqueue=False)


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def cmd_live(args: argparse.Namespace) -> int:
    import config
    import pipeline

    dep_dir = _resolve_inside_workspace(args.dep_dir, ROOT / config.DEP_SUBDIR)
    outdir = _resolve_inside_workspace(args.outdir, ROOT / "results")
    log_file = _resolve_inside_workspace(args.log_file, ROOT / "logs" / "run.log")
    configure_logging(log_file)

    cfg = pipeline.RunConfig(
        dep_dir=dep_dir,
        outdir=outdir,
        mode="live",
        transport=None,
        now_fn=None,
        sleep_fn=time.sleep,
        diagnostics=not args.no_diagnostics,
    )
    logger.info("live run start mode=live snapshot_date={} diagnostics={} outdir={}",
                cfg.snapshot_date, cfg.diagnostics, _rel(outdir))
    t0 = time.time()
    out = pipeline.run_experiment(cfg)
    res = out["result"]
    verdict = res.get("verdict") or {}
    quota = res.get("quota_ledger") or {}
    totals = res.get("totals") or {}
    logger.info("live run complete elapsed_s={:.3f} verdict={} reason={} rule_step={}",
                time.time() - t0, verdict.get("category"), verdict.get("reason"), verdict.get("rule_step"))
    logger.info("totals observed={} reference={} requests_made={} retries={} quota_remaining_first={} last={}",
                totals.get("observed_totals"), totals.get("reference_totals"),
                quota.get("requests_made"), quota.get("retries"),
                quota.get("quota_remaining_first_observed"), quota.get("quota_remaining_last_observed"))
    logger.info("support files written to {} and metadata_core.json ready for writer prose + --finalize", _rel(outdir))

    print(f"verdict={verdict.get('category')} reason={verdict.get('reason')} rule_step={verdict.get('rule_step')}")
    print(f"observed_totals={totals.get('observed_totals')} reference_totals={totals.get('reference_totals')}")
    print(f"requests_made={quota.get('requests_made')} retries={quota.get('retries')} "
          f"quota_remaining_first={quota.get('quota_remaining_first_observed')} "
          f"quota_remaining_last={quota.get('quota_remaining_last_observed')}")
    print(f"outdir={_rel(outdir)}")
    return 0


def cmd_smoke(args: argparse.Namespace) -> int:
    import analysis
    import api
    import config
    import output
    import pipeline
    import smoke

    dep_dir = ROOT / config.DEP_SUBDIR
    outdir = ROOT / "test_run" / "results"
    out_file = ROOT / "test_run" / "full_method_out.json"
    log_file = ROOT / "test_run" / "run.log"
    configure_logging(log_file)

    from dependencies import load_dependencies
    dep = load_dependencies(dep_dir)

    responses = smoke.scenario_supported_smoke(dep)
    transport = api.FixtureTransport(responses)
    cfg = pipeline.RunConfig(
        dep_dir=dep_dir,
        outdir=outdir,
        mode="fixture",
        transport=transport,
        now_fn=smoke.fixture_now_2026_12_29,
        sleep_fn=lambda s: None,
        diagnostics=True,
    )
    logger.info("smoke run start mode=fixture (offline synthetic responses; NOT the live census) outdir={}", _rel(outdir))
    t0 = time.time()
    out = pipeline.run_experiment(cfg)
    res = out["result"]
    verdict = res.get("verdict") or {}
    logger.info("smoke run complete elapsed_s={:.3f} verdict={} reason={} fixture_calls={}",
                time.time() - t0, verdict.get("category"), verdict.get("reason"),
                len(transport.calls))

    # Mechanical smoke-only prose (this tree is never published as the live answer).
    title_file = outdir / "final_title.txt"
    summary_file = outdir / "final_summary.txt"
    title = "Offline fixture smoke test: Ask Ubuntu live count reconciliation"
    summary = (
        "Offline fixture smoke run written only under test_run/ (synthetic RawResponse fixtures, not a live "
        "Stack Exchange census). The synthetic totals are 407,973 / 408,122 / 408,136 / 408,150, the arithmetic "
        "closes with deleted 6,478, added 177, gap 6,301 and deltas [149, 14, 14], and the batch totals 98 and 97 "
        "give absent count k=5 inside the exact binomial 95 percent interval [0, 7]; the synthetic verdict is "
        "supported on the fixed 2026-12-29 query date. This smoke file exists to validate the exp_gen_sol_out "
        "schema and the offline pipeline; the real answer comes from the live run at the workspace root."
    )
    title_file.write_text(title + "\n", encoding="utf-8")
    summary_file.write_text(summary + "\n", encoding="utf-8")

    out_obj = output.finalize(
        metadata_core_path=outdir / "metadata_core.json",
        ledger_path=outdir / "api_requests.jsonl",
        out_file=out_file,
        title_file=title_file,
        summary_file=summary_file,
        figures_file=None,
        dep_info_path=outdir / "dep_info.json",
    )
    logger.info("smoke finalized out_file={} examples={} dataset={}",
                _rel(out_file), len(out_obj["datasets"][0]["examples"]), out_obj["datasets"][0]["dataset"])
    print(f"smoke verdict={verdict.get('category')} reason={verdict.get('reason')}")
    print(f"smoke examples={len(out_obj['datasets'][0]['examples'])} out_file={_rel(out_file)}")
    return 0


def cmd_finalize(args: argparse.Namespace) -> int:
    import config
    import output

    outdir = _resolve_inside_workspace(args.outdir, ROOT / "results")
    log_file = _resolve_inside_workspace(args.log_file, ROOT / "logs" / "finalize.log")
    configure_logging(log_file)

    title_file = _resolve_inside_workspace(args.title_file, outdir / "final_title.txt")
    summary_file = _resolve_inside_workspace(args.summary_file, outdir / "final_summary.txt")
    ledger_file = _resolve_inside_workspace(args.ledger_file, outdir / "api_requests.jsonl")
    dep_info_file = _resolve_inside_workspace(args.dep_info, outdir / "dep_info.json")
    figures_file = _resolve_inside_workspace(args.figures_file, outdir / "figures.json") if args.figures_file else (outdir / "figures.json")
    out_file = _resolve_inside_workspace(args.out_file, ROOT / "full_method_out.json")
    meta_core_path = outdir / "metadata_core.json"
    if not meta_core_path.exists():
        print(f"error: missing {_rel(meta_core_path)}; run the method first", file=sys.stderr)
        return 2
    if not title_file.exists() or not summary_file.exists():
        print(f"error: missing writer prose files {_rel(title_file)} or {_rel(summary_file)}", file=sys.stderr)
        return 2
    if not figures_file.exists():
        figures_file = None

    out_obj = output.finalize(
        metadata_core_path=meta_core_path,
        ledger_path=ledger_file,
        out_file=out_file,
        title_file=title_file,
        summary_file=summary_file,
        figures_file=figures_file,
        dep_info_path=dep_info_file,
    )
    meta = out_obj["metadata"]
    verdict = meta.get("verdict") or {}
    logger.info("finalize complete out_file={} examples={} verdict={} reason={}",
                _rel(out_file), len(out_obj["datasets"][0]["examples"]),
                verdict.get("category"), verdict.get("reason"))
    print(f"finalized={_rel(out_file)} examples={len(out_obj['datasets'][0]['examples'])} "
          f"verdict={verdict.get('category')} reason={verdict.get('reason')}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ask Ubuntu live question-count reconciliation experiment")
    parser.add_argument("--mode", choices=["live", "fixture"], default="live",
                        help="live = real Stack Exchange API; fixture is only via --smoke")
    parser.add_argument("--smoke", action="store_true",
                        help="run the offline synthetic fixture smoke test under test_run/ only")
    parser.add_argument("--finalize", action="store_true",
                        help="merge results/metadata_core.json + writer prose + ledger into full_method_out.json")
    parser.add_argument("--outdir", default=None, help="results directory (default: results/)")
    parser.add_argument("--dep-dir", default=None, help="staged dependency directory (default: dep/results)")
    parser.add_argument("--log-file", default=None, help="log file path inside the workspace")
    parser.add_argument("--no-diagnostics", action="store_true",
                        help="skip optional todate-semantics boundary diagnostics (never verdict inputs)")
    parser.add_argument("--out-file", default=None, help="finalized full_method_out.json path")
    parser.add_argument("--title-file", default=None, help="writer title file (finalize)")
    parser.add_argument("--summary-file", default=None, help="writer summary file (finalize)")
    parser.add_argument("--ledger-file", default=None, help="raw ledger JSONL (finalize)")
    parser.add_argument("--dep-info", default=None, help="dep_info.json for example hashes (finalize)")
    parser.add_argument("--figures-file", default=None, help="figure metadata JSON (finalize)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.smoke:
            return cmd_smoke(args)
        if args.finalize:
            return cmd_finalize(args)
        if args.mode != "live":
            print("error: --mode fixture is supported only via --smoke (offline synthetic test_run)", file=sys.stderr)
            return 2
        return cmd_live(args)
    except Exception as exc:  # no traceback with paths; concise log line only
        logger.error("method failed: {}: {}", type(exc).__name__, str(exc)[:500])
        print(f"error: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
