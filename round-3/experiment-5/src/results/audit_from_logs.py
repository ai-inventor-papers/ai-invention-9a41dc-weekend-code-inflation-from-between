#!/usr/bin/env python3
"""Independent offline audit: recompute the experiment from the raw ledger.

No network/API calls are made.  It reads:
  results/metadata_core.json (settings: diagnostics enabled, snapshot_date, mode)
  results/api_requests.jsonl (every raw attempt response)
  dep/results/* (the five frozen staged dependency files)
and recomputes totals, residuals, arithmetic, k, exact intervals, gates and
verdict via src/reconstruct.py + src/analysis.py.  It writes audit_result.json
and asserts equality with the published verdict/gates/tables/checks and the
finalized full_method_out.json metadata; it also reports SHA-256 digests of
inputs and outputs.

Usage:
  python results/audit_from_logs.py
  python results/audit_from_logs.py --results-dir test_run/results \
      --full-file test_run/full_method_out.json --out test_run/results/audit_result.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import config  # noqa: E402
import output  # noqa: E402
import reconstruct  # noqa: E402
from dependencies import sha256_file  # noqa: E402

PROJECT_FILES = (
    "settings.json",
    "provenance.json",
    "totals.json",
    "arithmetic.json",
    "deletion_sample.json",
    "boundary_diagnostics.json",
    "preflight.json",
    "artificial.json",
    "api_status.json",
    "quota_ledger.json",
    "gates.json",
    "verdict.json",
    "checks.txt",
    "api_requests.jsonl",
    "dep_info.json",
)

JSON_RESULT_FILES = (
    "totals.json",
    "arithmetic.json",
    "deletion_sample.json",
    "boundary_diagnostics.json",
    "api_status.json",
    "quota_ledger.json",
    "gates.json",
    "verdict.json",
)

RECORD_FIELDS = (
    "seq", "tag", "ts", "url", "path", "params", "attempt", "expect",
    "status_code", "content_encoding", "elapsed_ms", "wrapper_keys", "total",
    "backoff", "quota_max", "quota_remaining", "error", "ok", "response",
)

EX_RE = re.compile(r"^(metadata_[a-zA-Z_][a-zA-Z0-9_]*|predict_[a-zA-Z_][a-zA-Z0-9_]*)$")


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def diff_paths(a: Any, b: Any, path: str = "", limit: int = 12) -> list[str]:
    """Return a bounded list of differing paths (type-aware comparison)."""
    out: list[str] = []

    def rec(x: Any, y: Any, p: str) -> None:
        if len(out) >= limit:
            return
        if type(x) is not type(y):
            out.append(f"{p}: type {type(x).__name__} != {type(y).__name__}")
            return
        if isinstance(x, dict):
            keys = sorted(set(x) | set(y), key=str)
            for k in keys:
                if k not in x or k not in y:
                    out.append(f"{p}.{k}: missing on one side")
                else:
                    rec(x[k], y[k], f"{p}.{k}")
        elif isinstance(x, list):
            if len(x) != len(y):
                out.append(f"{p}: length {len(x)} != {len(y)}")
                return
            for i, (xi, yi) in enumerate(zip(x, y)):
                rec(xi, yi, f"{p}[{i}]")
        else:
            if x != y:
                out.append(f"{p}: {repr(x)[:120]} != {repr(y)[:120]}")

    rec(a, b, path)
    return out


def eq_probe(a: Any, b: Any) -> dict[str, Any]:
    diffs = diff_paths(a, b)
    return {"equal": len(diffs) == 0, "mismatches": diffs}


def example_shape_ok(examples: list[Any]) -> tuple[bool, list[str]]:
    problems: list[str] = []
    for i, ex in enumerate(examples):
        if not isinstance(ex, dict):
            problems.append(f"example[{i}] not object")
            continue
        inp = ex.get("input")
        out = ex.get("output")
        if not isinstance(inp, str) or not inp.strip():
            problems.append(f"example[{i}] input missing/empty")
        if not isinstance(out, str) or not out.strip():
            problems.append(f"example[{i}] output missing/empty")
        for key, val in ex.items():
            if key in ("input", "output"):
                continue
            if not EX_RE.match(key):
                problems.append(f"example[{i}] illegal key {key}")
            elif not isinstance(val, str):
                problems.append(f"example[{i}] non-string {key}")
        preds = [k for k in ex if k.startswith("predict_")]
        if not preds:
            problems.append(f"example[{i}] no predict_* fields")
    return len(problems) == 0, problems


def audit_examples(full_obj: dict[str, Any], ledger: list[dict[str, Any]]) -> dict[str, Any]:
    """Check the full_method_out dataset examples against the raw ledger."""
    datasets = full_obj.get("datasets")
    checks: list[dict[str, Any]] = []
    problems: list[str] = []
    if not isinstance(datasets, list) or len(datasets) != 1:
        problems.append("datasets must be a 1-element array")
        examples: list[Any] = []
    else:
        ds = datasets[0]
        if not isinstance(ds, dict) or not isinstance(ds.get("dataset"), str) or not ds.get("dataset"):
            problems.append("dataset name missing")
        examples = ds.get("examples") if isinstance(ds.get("examples"), list) else []
    shape_ok, shape_problems = example_shape_ok(examples)
    problems.extend(shape_problems)

    summary_ex = examples[0] if examples else {}
    summary_meta = full_obj.get("metadata") or {}
    verdict = summary_meta.get("verdict") or {}
    if summary_ex.get("predict_protocol_verdict") != "null" and verdict:
        if summary_ex.get("predict_protocol_verdict") != str(verdict.get("category")):
            problems.append("summary predict_protocol_verdict != metadata verdict category")

    present_tags = [t for t in output.EXAMPLE_TAG_ORDER if output._pick_ok_record(ledger, t) is not None]
    expected_examples = 1 + len(present_tags) if examples else len(present_tags)
    if examples and len(examples) != expected_examples:
        problems.append(f"example count {len(examples)} != expected {expected_examples} (1 summary + {len(present_tags)} present tags)")

    by_meta_tag: dict[str, dict[str, Any]] = {}
    for ex in examples[1:]:
        tag = ex.get("metadata_tag")
        if tag is not None:
            by_meta_tag[tag] = ex

    for tag in present_tags:
        rec = output._pick_ok_record(ledger, tag)
        if rec is None:
            problems.append(f"no ok ledger record for expected tag {tag}")
            continue
        ex = by_meta_tag.get(tag)
        if ex is None:
            problems.append(f"no example with metadata_tag={tag}")
            continue
        try:
            body = json.loads(ex.get("output", "{}"))
        except json.JSONDecodeError:
            problems.append(f"example {tag} output is not JSON")
            continue
        if body.get("total") != rec.get("total"):
            problems.append(f"example {tag} output total={body.get('total')} != ledger total={rec.get('total')}")
        if body.get("status_code") != rec.get("status_code"):
            problems.append(f"example {tag} output status_code mismatch")
        checks.append({
            "tag": tag,
            "ledger_seq": rec.get("seq"),
            "ledger_total": rec.get("total"),
            "predict_total": ex.get("predict_total"),
            "predict_status_code": ex.get("predict_status_code"),
            "predict_ok": ex.get("predict_ok"),
            "predict_quota_remaining": ex.get("predict_quota_remaining"),
        })

    return {
        "shape_ok": shape_ok,
        "problems": problems,
        "ok": len(problems) == 0,
        "example_count": len(examples),
        "expected_example_count": expected_examples,
        "present_tags": present_tags,
        "checked_tags": checks,
    }


def audit_ledger(ledger: list[dict[str, Any]]) -> dict[str, Any]:
    problems: list[str] = []
    seqs = [rec.get("seq") for rec in ledger]
    if seqs != list(range(1, len(ledger) + 1)):
        problems.append("ledger seq is not contiguous 1..N")
    for rec in ledger:
        missing = [f for f in RECORD_FIELDS if f not in rec]
        if missing:
            problems.append(f"ledger seq{rec.get('seq')} missing fields {missing}")
        if not isinstance(rec.get("tag"), str) or not rec.get("tag"):
            problems.append(f"ledger seq{rec.get('seq')} bad tag")
        ts = str(rec.get("ts") or "")
        if len(ts) != 20 or ts[10] != "T" or ts[19] != "Z":
            problems.append(f"ledger seq{rec.get('seq')} bad timestamp {ts!r}")
        if not isinstance(rec.get("attempt"), int) or rec.get("attempt") < 1:
            problems.append(f"ledger seq{rec.get('seq')} bad attempt")

    attempts_by_tag: dict[str, int] = {}
    quota_obs = []
    for rec in ledger:
        attempts_by_tag[rec.get("tag", "")] = attempts_by_tag.get(rec.get("tag", ""), 0) + 1
        if rec.get("quota_remaining") is not None or rec.get("quota_max") is not None:
            quota_obs.append({
                "seq": rec.get("seq"), "tag": rec.get("tag"), "ts": rec.get("ts"),
                "status_code": rec.get("status_code"), "quota_max": rec.get("quota_max"),
                "quota_remaining": rec.get("quota_remaining"), "backoff": rec.get("backoff"),
            })
    qmax = [rec["quota_max"] for rec in ledger if rec.get("quota_max") is not None]
    qrem = [rec["quota_remaining"] for rec in ledger if rec.get("quota_remaining") is not None]
    derived_quota = {
        "requests_made": len(ledger),
        "retries": sum(max(0, int(rec.get("attempt", 1)) - 1) for rec in ledger),
        "attempts_by_tag": attempts_by_tag,
        "quota_max_seen": max(qmax) if qmax else None,
        "quota_remaining_min": min(qrem) if qrem else None,
        "quota_remaining_first_observed": qrem[0] if qrem else None,
        "quota_remaining_last_observed": qrem[-1] if qrem else None,
        "quota_observed_records": quota_obs,
        "ok_records": sum(1 for rec in ledger if rec.get("ok") is True),
        "failed_records": sum(1 for rec in ledger if rec.get("ok") is not True),
    }
    return {"problems": problems, "derived": derived_quota,
            "ledger_records_with_quota_fields": len(quota_obs)}


def run_audit(results_dir: Path, dep_dir: Path | None = None,
              full_file: Path | None = None, ledger_path: Path | None = None,
              out_path: Path | None = None) -> dict[str, Any]:
    results_dir = Path(results_dir)
    dep_dir = Path(dep_dir) if dep_dir is not None else (ROOT / config.DEP_SUBDIR)
    ledger_path = Path(ledger_path) if ledger_path is not None else (results_dir / "api_requests.jsonl")
    full_file = Path(full_file) if full_file is not None else (ROOT / "full_method_out.json")
    out_path = Path(out_path) if out_path is not None else (results_dir / "audit_result.json")
    meta_core_path = results_dir / "metadata_core.json"

    input_files: dict[str, Path] = {}
    for name in config.EXPECTED_DEP_FILES:
        p = dep_dir / name
        if p.exists():
            input_files[rel(p)] = p
    for label, p in (("ledger", ledger_path), ("metadata_core", meta_core_path)):
        if p.exists():
            input_files[rel(p)] = p
    for name in ("final_title.txt", "final_summary.txt", "figures.json"):
        p = results_dir / name
        if p.exists():
            input_files[rel(p)] = p

    input_sha256 = {k: sha256_file(p) for k, p in sorted(input_files.items())}
    input_bytes = {k: p.stat().st_size for k, p in sorted(input_files.items())}

    meta_core = load_json(meta_core_path) if meta_core_path.exists() else {}
    ledger = []
    if ledger_path.exists():
        for line in ledger_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                ledger.append(json.loads(line))

    settings = meta_core.get("settings") or {}
    diagnostics_enabled = bool((settings.get("diagnostics") or {}).get("enabled", True))
    snapshot_date = meta_core.get("snapshot_date") or config.QUERY_DATE
    mode = meta_core.get("mode") or ("fixture" if "test_run" in rel(results_dir) else "live")

    reconstructed = reconstruct.reconstruct_result(
        dep_dir, ledger,
        diagnostics_enabled=diagnostics_enabled,
        snapshot_date=snapshot_date,
        mode=mode,
    )

    # ---- equality checks against published result tables ----------------------------------
    equalities: dict[str, dict[str, Any]] = {}
    published_objs: dict[str, Any] = {}
    for name in JSON_RESULT_FILES:
        p = results_dir / name
        if p.exists():
            obj = load_json(p)
            published_objs[name] = obj
            key = f"published.{name}"
            equalities[key] = eq_probe(obj, reconstructed[name[:-5]])
        else:
            equalities[f"published.{name}"] = {"equal": False, "mismatches": ["file missing"]}

    checks_txt_path = results_dir / "checks.txt"
    published_checks_text = checks_txt_path.read_text(encoding="utf-8") if checks_txt_path.exists() else ""
    rec_checks_text = "\n".join(reconstructed["checks_lines"]) + ("\n" if reconstructed["checks_lines"] else "")
    equalities["published.checks.txt"] = {
        "equal": published_checks_text == rec_checks_text,
        "mismatches": [] if published_checks_text == rec_checks_text
        else [f"checks.txt sha256 {sha256_text(published_checks_text)[:16]} != recomputed {sha256_text(rec_checks_text)[:16]}"],
    }

    for key in ("verdict", "gates", "totals", "arithmetic", "deletion_sample",
                "boundary_diagnostics", "api_status", "quota_ledger", "checks"):
        if key in meta_core:
            recon_val = reconstructed["checks_lines"] if key == "checks" else reconstructed[key]
            equalities[f"metadata_core.{key}"] = eq_probe(meta_core[key], recon_val)

    # ---- finalized full_method_out.json --------------------------------------------------
    full_obj: dict[str, Any] = {}
    if full_file.exists():
        full_obj = load_json(full_file)
        fm = full_obj.get("metadata") or {}
        for key in ("verdict", "gates", "totals", "arithmetic", "deletion_sample",
                    "boundary_diagnostics", "api_status", "quota_ledger", "checks"):
            if key in fm:
                recon_val = reconstructed["checks_lines"] if key == "checks" else reconstructed[key]
                equalities[f"full.metadata.{key}"] = eq_probe(fm[key], recon_val)
        equalities["full.metadata.sample_fingerprint"] = {
            "equal": fm.get("sample_fingerprint") == (reconstructed["deletion_sample"].get("ids_fingerprint") or config.EXPECTED_FINGERPRINT),
            "mismatches": [] if fm.get("sample_fingerprint") == (reconstructed["deletion_sample"].get("ids_fingerprint") or config.EXPECTED_FINGERPRINT) else ["sample_fingerprint mismatch"],
        }
        # evidence files must exist
        missing_ev = []
        for label, relp in (fm.get("evidence_files") or {}).items():
            p = (ROOT / relp) if Path(relp).is_absolute() is False else Path(relp)
            if not p.exists():
                missing_ev.append(f"{label}:{relp}")
        equalities["full.evidence_files_exist"] = {"equal": len(missing_ev) == 0, "mismatches": missing_ev}
        ex_audit = audit_examples(full_obj, ledger)
        equalities["full.examples"] = {
            "equal": ex_audit["ok"],
            "mismatches": ex_audit["problems"][:12],
        }
    else:
        equalities["full.file_exists"] = {"equal": False, "mismatches": ["full_method_out.json missing"]}
        ex_audit = {"ok": False, "problems": ["full_method_out.json missing"], "shape_ok": False,
                    "example_count": 0, "expected_example_count": None}

    # ---- ledger integrity ---------------------------------------------------------------
    ledger_report = audit_ledger(ledger)
    equalities["ledger.fields_and_seq"] = {"equal": len(ledger_report["problems"]) == 0,
                                           "mismatches": ledger_report["problems"][:12]}
    derived = ledger_report["derived"]
    quota_recon = reconstructed["quota_ledger"]
    for key in ("requests_made", "retries", "attempts_by_tag", "quota_max_seen",
                "quota_remaining_min", "quota_remaining_first_observed", "quota_remaining_last_observed"):
        equalities[f"ledger.{key}_matches_quota_ledger"] = {
            "equal": derived.get(key) == quota_recon.get(key),
            "mismatches": [] if derived.get(key) == quota_recon.get(key)
            else [f"{derived.get(key)} != {quota_recon.get(key)}"],
        }
    equalities["ledger.requests_made_equals_ledger_records"] = {
        "equal": quota_recon.get("requests_made") == len(ledger),
        "mismatches": [] if quota_recon.get("requests_made") == len(ledger) else ["requests_made mismatch"],
    }

    # ---- verdict sanity ----------------------------------------------------------------
    verdict_cat = reconstructed["verdict"].get("category")
    verdict_sane = verdict_cat in ("supported", "not_supported", "cannot_tell")
    equalities["verdict.category_is_valid"] = {"equal": verdict_sane,
                                               "mismatches": [] if verdict_sane else [f"invalid category {verdict_cat!r}"]}

    all_equal = all(v["equal"] for v in equalities.values())

    # ---- output hashes ----------------------------------------------------------------
    output_files: dict[str, Path] = {}
    for name in PROJECT_FILES:
        p = results_dir / name
        if p.exists():
            output_files[rel(p)] = p
    if full_file.exists():
        output_files[rel(full_file)] = full_file
    if meta_core:
        for label, relp in (meta_core.get("evidence_files") or {}).items():
            p = ROOT / relp if not Path(relp).is_absolute() else Path(relp)
            if p.exists():
                output_files[rel(p)] = p
    # Finalization attaches writer prose, figure artifacts and the finalized
    # metadata core to metadata.evidence_files; include those published outputs too.
    if full_obj:
        fm_ev = (full_obj.get("metadata") or {}).get("evidence_files") or {}
        for label, relp in fm_ev.items():
            p = ROOT / relp if not Path(relp).is_absolute() else Path(relp)
            if p.exists():
                output_files[rel(p)] = p
    for name in ("audit_result.json", "audit_result.sha256"):
        output_files.pop(rel(results_dir / name), None)
    output_sha256 = {k: sha256_file(p) for k, p in sorted(output_files.items())}
    output_bytes = {k: p.stat().st_size for k, p in sorted(output_files.items())}

    checks_one_line: list[str] = []
    for name, probe in equalities.items():
        checks_one_line.append(
            f"{name} | mismatches={probe['mismatches'][:3]} | result={'PASS' if probe['equal'] else 'FAIL'}"
        )

    report: dict[str, Any] = {
        "audit_version": "audit_from_logs.v1",
        "experiment_id": config.EXPERIMENT_ID,
        "offline_no_api_calls": True,
        "audited_results_dir": rel(results_dir),
        "audited_ledger": rel(ledger_path),
        "audited_full_file": rel(full_file),
        "snapshot_date": snapshot_date,
        "mode": mode,
        "diagnostics_enabled": diagnostics_enabled,
        "ledger_summary": {
            "records": len(ledger),
            "attempts_by_tag": derived["attempts_by_tag"],
            "request_tags_order": [],
            "ok_records": derived["ok_records"],
            "failed_records": derived["failed_records"],
            "records_with_quota_fields": ledger_report["ledger_records_with_quota_fields"],
            "quota_observed_records": derived["quota_observed_records"],
            "quota_max_seen": derived["quota_max_seen"],
            "quota_remaining_min": derived["quota_remaining_min"],
            "quota_remaining_first_observed": derived["quota_remaining_first_observed"],
            "quota_remaining_last_observed": derived["quota_remaining_last_observed"],
            "requests_made": derived["requests_made"],
            "retries": derived["retries"],
        },
        "ledger_record_tags_order": [rec.get("tag") for rec in ledger],
        "reconstructed_verdict": {
            "category": verdict_cat,
            "reason": reconstructed["verdict"].get("reason"),
            "rule_step": reconstructed["verdict"].get("rule_step"),
        },
        "reconstructed_gates_pass": {name: bool(g.get("pass")) for name, g in reconstructed["gates"].items()},
        "reconstructed_k": reconstructed["deletion_sample"].get("absent_count_k"),
        "reconstructed_interval": [
            reconstructed["deletion_sample"].get("binomial_exact_95pct_interval", {}).get("L"),
            reconstructed["deletion_sample"].get("binomial_exact_95pct_interval", {}).get("U"),
        ],
        "input_sha256": input_sha256,
        "input_bytes": input_bytes,
        "output_sha256": output_sha256,
        "output_bytes": output_bytes,
        "equalities": equalities,
        "checks_lines": checks_one_line,
        "examples_audit": {
            "ok": ex_audit.get("ok"),
            "shape_ok": ex_audit.get("shape_ok"),
            "example_count": ex_audit.get("example_count"),
            "expected_example_count": ex_audit.get("expected_example_count"),
            "present_tags": ex_audit.get("present_tags"),
            "checked_tags": ex_audit.get("checked_tags"),
            "problems": ex_audit.get("problems"),
        },
        "all_equalities_pass": all_equal,
        "ok": bool(all_equal and ledger_report["problems"] == [] and ex_audit.get("ok", False)),
        "failed_checks": [name for name, probe in equalities.items() if not probe["equal"]],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sha_out = sha256_file(out_path)
    sha_file = out_path.with_name(out_path.name.replace(".json", ".sha256"))
    sha_file.write_text(f"{sha_out}  {rel(out_path)}\n", encoding="utf-8")
    report["audit_result_sha256"] = sha_out
    report["audit_result_sha256_file"] = rel(sha_file)
    # Report written before self-hash fields are added; deterministic content stays the same except these two fields.
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline audit reconstruction from the raw API ledger")
    parser.add_argument("--results-dir", default=str(ROOT / "results"))
    parser.add_argument("--dep-dir", default=str(ROOT / config.DEP_SUBDIR))
    parser.add_argument("--full-file", default=str(ROOT / "full_method_out.json"))
    parser.add_argument("--ledger", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    report = run_audit(Path(args.results_dir), Path(args.dep_dir), Path(args.full_file),
                       Path(args.ledger) if args.ledger else None,
                       Path(args.out) if args.out else None)
    verdict = report["reconstructed_verdict"]
    print(f"audit ok={str(report['ok']).lower()} verdict={verdict['category']} reason={verdict['reason']} "
          f"ledger_records={report['ledger_summary']['records']} checks={len(report['checks_lines'])}")
    if report["failed_checks"]:
        print("failed checks: " + ", ".join(report["failed_checks"]))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
