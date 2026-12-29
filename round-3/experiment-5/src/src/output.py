"""Write support files, metadata core, and finalize full_method_out.json."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import api
import config


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def json_dumps(obj: Any, indent: int | None = None) -> str:
    if indent is None:
        return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=indent) + "\n"


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json_dumps(obj, indent=2), encoding="utf-8")


def rel_to_root(path: Path, root: Path = config.ROOT) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


SUPPORT_FILES = (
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

UPLOAD_IGNORE_REGEXES = [
    "(^|/)scratch/",
    "(^|/)checkpoints/",
    "(^|/)test_run/",
    "(^|/)\\.venv/",
    "(^|/)__pycache__/",
    "\\.pyc$",
    "^run_.*\\.(pid|exit)$",
    "^\\.repl_agent\\.ptylog$",
    "^\\.aii_claude_session\\.json$",
]

EXAMPLE_TAG_ORDER = [
    "total_1711927986",
    "total_1712358659",
    "total_1712423280",
    "total_1712475834",
    "batch_A",
    "batch_B",
    "preflight_pair_total",
    "preflight_nonexistent_total",
    "preflight_artificial_total",
]
EPOCH_TAG_TO_LABEL = {
    f"total_{epoch}": label for epoch, label in zip(config.EPOCHS, config.EPOCH_LABELS)
}


# ---------------------------------------------------------------------------
# Metadata core
# ---------------------------------------------------------------------------
def _protocol_block(dep: Any) -> dict[str, Any]:
    return {
        "question": config.ARTIFACT_QUESTION,
        "snapshot_date": config.QUERY_DATE,
        "site": config.SITE,
        "api_base": config.API_BASE,
        "pinned_dump_artifact": config.DEPENDENCY_ARTIFACT,
        "pinned_dump_constants": {
            "eligible_question_count_D": config.EXPECTED_D,
            "weekday_count": config.EXPECTED_WEEKDAY_COUNT,
            "weekend_count": config.EXPECTED_WEEKEND_COUNT,
            "content_end_epoch_E0": config.EXPECTED_E0,
            "content_end_utc": config.EXPECTED_MAX_CREATIONDATE,
            "planned_cutoff_epoch_C": config.EXPECTED_C,
            "planned_cutoff_utc": config.EXPECTED_SNAPSHOT_UTC,
            "dump_eligibility": "Posts PostTypeId=1 and CreationDate epoch < 1712475834",
            "weekend_definition": "Saturday or Sunday UTC date of CreationDate; weekday Monday-Friday",
            "archive_name": config.EXPECTED_ARCHIVE_NAME,
            "archive_size_bytes": config.EXPECTED_ARCHIVE_SIZE,
            "archive_sha1": config.EXPECTED_ARCHIVE_SHA1,
            "archive_mtime": config.EXPECTED_ARCHIVE_MTIME,
        },
        "live_census_epochs": {
            label: {"epoch": config.EPOCH_BY_LABEL[label], "utc": config.EPOCH_UTC[config.EPOCH_BY_LABEL[label]]}
            for label in config.EPOCH_LABELS
        },
        "reference_totals": {label: config.REFERENCE_TOTALS_BY_LABEL[label] for label in config.EPOCH_LABELS},
        "reference_arithmetic": {
            "deleted": config.EXPECTED_REF_DELETED,
            "added": config.EXPECTED_REF_ADDED,
            "gap": config.EXPECTED_REF_GAP,
            "deltas": list(config.EXPECTED_REF_DELTAS),
        },
        "deletion_sample": {
            "audit_n": config.AUDIT_N,
            "seed": config.SEED,
            "sample_fingerprint": config.EXPECTED_FINGERPRINT,
            "fingerprint_definition": "SHA-256 hex digest of the 200 frozen single-body-revision question Ids sorted ascending and joined by newline (no trailing newline)",
            "subset_restriction": "the 200 Ids are single-body-revision questions only (194,770 of 414,451 dump questions), not a fresh uniform sample",
            "interval": "exact two-sided 95 percent binomial quantiles computed at runtime for Binomial(200, 6478/414451): scipy.stats.binom.ppf(0.025/0.975, 200, p_ref); direction rough band 0..9 reported beside, never used as the interval",
            "hypergeom": "supplementary exact hypergeometric quantiles scipy.stats.hypergeom.ppf(0.025/0.975, M=414451, n=6478, N=200)",
        },
        "preflight": {
            "pair_ids": list(config.CALIBRATION_PAIR_IDS), "pair_epochs": dict(config.CALIBRATION_EPOCH_BY_ID),
            "nonexistent_id": config.NONEXISTENT_PREFLIGHT_ID,
            "artificial_ids": list(config.ARTIFICIAL_IDS),
            "expect_pair_total": 2, "expect_nonexistent_total": 0, "expect_artificial_total": 0,
            "fallback": "filter=default&pagesize=100 counting items with question_id in batch; follow has_more pages",
        },
        "verdict_rule": "fixed rule order: dependency -> api/semantics -> artificial -> date -> totals -> totals_gate+arithmetic+sample -> not_supported if k outside exact interval -> unexpected cannot_tell; no gate waiver",
    }


def build_deviations(result: dict[str, Any]) -> list[dict[str, Any]]:
    bd = result.get("boundary_diagnostics") or {}
    ev = bd.get("evidence") or {}
    quota = result.get("quota_ledger") or {}
    sample = result.get("deletion_sample") or {}
    gates = result.get("gates") or {}
    ap = gates.get("artificial_post_gate", {}).get("value", {})
    deviations: list[dict[str, Any]] = []

    deviations.append({
        "id": "stackexchange_todate_bound_is_exclusive",
        "check": "todate_semantics_diagnostic",
        "expected": "todate compared inclusively: a question created exactly at epoch E would be counted by todate=E",
        "observed": (
            f"todate=E1={config.EXPECTED_E1} -> total {ev.get('total_todate_E1')}, newest creation "
            f"{ev.get('newest_creation_date_under_todate_E1')}, calibration post 1509657 absent; "
            f"todate=E1+1 -> total {ev.get('total_todate_E1_plus_1')}, calibration post 1509657 present with "
            f"creation epoch {ev.get('newest_creation_date_under_todate_E1_plus_1')}; "
            f"delta E1->E1+1={ev.get('delta_E1_bound_to_E1_plus_1')}, delta E2->E2+1={ev.get('delta_E2_bound_to_E2_plus_1')}, "
            f"live questions created exactly at E0={ev.get('live_questions_created_exactly_at_E0')}"
        ),
        "detail": (
            "Stack Exchange API todate is an exclusive bound (creation_date < todate), not <=. "
            "The pinned dump eligibility CreationDate < 1712475834 uses the same strict bound, so D and O(C) "
            "cover the same interval. With exclusive semantics, O(E0) excludes dump questions created exactly at E0; "
            "live_questions_created_exactly_at_E0=0 shows every dump question at epoch E0 is deleted live, so "
            "D-O(E0)=6478 stays the exact deleted dump count."
        ),
        "effect": "diagnostic only (todate_semantics_diagnostic); no verdict input changed; totals, arithmetic and sample gates unaffected",
    })

    deviations.append({
        "id": "quota_wrapper_fields_absent_with_filter_total",
        "check": "quota_gate",
        "expected": "quota_max, quota_remaining, backoff wrapper fields present on every API response",
        "observed": (
            f"filter=total responses contain only {{'total': N}} (wrapper_keys=['total']); quota fields absent; "
            f"quota_max={quota.get('quota_max_seen')} quota_remaining first={quota.get('quota_remaining_first_observed')} "
            f"last={quota.get('quota_remaining_last_observed')} (via filter=default probes quota_probe_start/quota_probe_end); "
            f"requests_made={quota.get('requests_made')} retries={quota.get('retries')} sleep_seconds={quota.get('sleep_seconds_total')}"
        ),
        "detail": "Quota accounting uses the raw ledger request count for requests_made and filter=default probe responses for quota_max/quota_remaining; no quota conclusion is inferred from filter=total records.",
        "effect": "quota ledger documents quota fields from the two probes; quota gate still requests_made <= 300/day and no exhaustion",
    })

    deviations.append({
        "id": "deletion_sample_is_single_body_revision_subset",
        "check": "sample_gate",
        "expected": "uniform fresh sample over all 414,451 eligible dump questions",
        "observed": (
            "parser_audit sample is restricted to single-body-revision questions (194,770 of 414,451 dump questions); "
            f"fingerprint {sample.get('ids_fingerprint')}; batch totals tA={sample.get('batch_A_total')} tB={sample.get('batch_B_total')} "
            f"k={sample.get('absent_count_k')} observed share={sample.get('observed_absent_share')} reference share={sample.get('reference_deleted_share_p_ref')}"
        ),
        "detail": "The 200 SHA-ordered Ids were generated by the dependency parser audit for the single-body-revision subset. The absence count k tests that subset's deletion rate, not a fresh uniform sample of all dump questions.",
        "effect": "both exact binomial and hypergeometric intervals are reported; the binomial interval governs the sample gate and verdict; the sample cannot resolve small shifts",
    })

    if ap.get("conflict"):
        deviations.append({
            "id": "artificial_post_live_conflict",
            "check": "artificial_post_gate",
            "expected": "artificial Ids 1000000001/1000000010 absent (P3 total 0)",
            "observed": (
                f"P3 total={ap.get('diagnostic_p3_total')}; inside_cutoff_ids={ap.get('inside_cutoff_ids')}; "
                f"excluded_per_epoch={ap.get('excluded_per_epoch')}; excluded_totals_per_epoch={ap.get('excluded_totals_per_epoch')}"
            ),
            "detail": "Fallback rule 6: raw and artificial-excluded totals are both reported (strict creation epoch < cutoff for exclusive todate).",
            "effect": "artificial_post_gate FAIL; verdict cannot_tell artificial_post_conflict; raw totals are not silently adjusted",
        })
    return deviations


def build_meta_core(
    dep: Any,
    settings: dict[str, Any],
    provenance: dict[str, Any],
    result: dict[str, Any],
    outdir: Path,
    runtime: dict[str, Any] | None = None,
) -> dict[str, Any]:
    gates = result.get("gates") or {}
    preflight_gate = gates.get("endpoint_semantics_gate", {}).get("value", {})
    art_gate = gates.get("artificial_post_gate", {}).get("value", {})
    sample = result.get("deletion_sample") or {}

    preflight = {
        "pair_ids": list(config.CALIBRATION_PAIR_IDS),
        "pair_epochs": dict(config.CALIBRATION_EPOCH_BY_ID),
        "nonexistent_id": config.NONEXISTENT_PREFLIGHT_ID,
        "artificial_ids": list(config.ARTIFICIAL_IDS),
        "pair_total": preflight_gate.get("preflight_pair_total"),
        "nonexistent_total": preflight_gate.get("preflight_nonexistent_total"),
        "artificial_total": preflight_gate.get("preflight_artificial_total"),
        "fallback_pair_items": preflight_gate.get("preflight_pair_default_items"),
        "fallback_nonexistent_items": preflight_gate.get("preflight_nonexistent_default_items"),
        "method": preflight_gate.get("method"),
        "expected": {"pair": 2, "nonexistent": 0, "artificial": 0},
    }
    artificial = {
        "ids": list(config.ARTIFICIAL_IDS),
        "diagnostic_p3_total": art_gate.get("diagnostic_p3_total"),
        "details_items_count": art_gate.get("details_items_count"),
        "creation_dates": art_gate.get("creation_dates"),
        "inside_cutoff_ids": art_gate.get("inside_cutoff_ids"),
        "excluded_per_epoch": art_gate.get("excluded_per_epoch"),
        "excluded_totals_per_epoch": art_gate.get("excluded_totals_per_epoch"),
        "conflict": art_gate.get("conflict"),
    }

    evidence_files = {
        "settings": rel_to_root(outdir / "settings.json"),
        "provenance": rel_to_root(outdir / "provenance.json"),
        "totals": rel_to_root(outdir / "totals.json"),
        "arithmetic": rel_to_root(outdir / "arithmetic.json"),
        "deletion_sample": rel_to_root(outdir / "deletion_sample.json"),
        "boundary_diagnostics": rel_to_root(outdir / "boundary_diagnostics.json"),
        "preflight": rel_to_root(outdir / "preflight.json"),
        "artificial": rel_to_root(outdir / "artificial.json"),
        "api_status": rel_to_root(outdir / "api_status.json"),
        "quota_ledger": rel_to_root(outdir / "quota_ledger.json"),
        "api_requests_jsonl": rel_to_root(outdir / "api_requests.jsonl"),
        "gates": rel_to_root(outdir / "gates.json"),
        "verdict": rel_to_root(outdir / "verdict.json"),
        "checks": rel_to_root(outdir / "checks.txt"),
        "metadata_core": rel_to_root(outdir / "metadata_core.json"),
        "dep_info": rel_to_root(outdir / "dep_info.json"),
    }

    meta: dict[str, Any] = {
        "experiment_id": config.EXPERIMENT_ID,
        "research_question": config.ARTIFACT_QUESTION,
        "protocol": _protocol_block(dep),
        "data": {
            "dependency_artifact": config.DEPENDENCY_ARTIFACT,
            "dependency_title": config.DEPENDENCY_TITLE,
            "staged_files": provenance.get("staged_files"),
            "expected_staged_sha256": provenance.get("expected_staged_sha256"),
            "dump_counts": provenance.get("dump_counts"),
            "archive_identity": provenance.get("archive_identity"),
            "calibration": provenance.get("calibration_probe"),
            "parser_audit": provenance.get("parser_audit"),
            "download_none": "no dump archive was downloaded; only the five staged dependency files (<1 MB) were read",
            "input_size_limit": "all inputs < 1 MB; RAM < 200 MB",
        },
        "settings": settings,
        "settings_hash": settings.get("settings_hash"),
        "settings_hashes": {"protocol_settings": settings.get("settings_hash")},
        "environment": settings.get("environment"),
        "runtime": runtime if runtime is not None else {},
        "mode": result.get("mode"),
        "snapshot_date": result.get("snapshot_date"),
        "verdict": result.get("verdict"),
        "checks": result.get("checks_lines"),
        "evidence_files": evidence_files,
        "upload_ignore_regexes": list(UPLOAD_IGNORE_REGEXES),
        "sample_fingerprint": dep.fingerprint or config.EXPECTED_FINGERPRINT,
        "sample_fingerprint_definition": "SHA-256 hex digest of the 200 frozen single-body-revision question Ids sorted ascending and joined by newline (no trailing newline); equals 8803a2b9eb8f74fef68e9abfa8149eeac0a90fa9f77549baf2dc77663b683c0d",
        "totals": result.get("totals"),
        "totals_table": (result.get("totals") or {}).get("rows"),
        "totals_reference": (result.get("totals") or {}).get("reference_totals"),
        "arithmetic": result.get("arithmetic"),
        "arithmetic_table": {
            "D": (result.get("arithmetic") or {}).get("D"),
            "observed": (result.get("arithmetic") or {}).get("observed"),
            "reference": (result.get("arithmetic") or {}).get("reference"),
        },
        "baselines": (result.get("arithmetic") or {}).get("baseline_comparison"),
        "deletion_sample": sample,
        "sample_check": {
            "k": sample.get("absent_count_k"),
            "k_a": sample.get("k_a"),
            "k_b": sample.get("k_b"),
            "batch_A_total": sample.get("batch_A_total"),
            "batch_B_total": sample.get("batch_B_total"),
            "reference_deleted_share_p_ref": sample.get("reference_deleted_share_p_ref"),
            "expected_absent_count": sample.get("expected_absent_count"),
            "direction_rough_band": sample.get("direction_rough_band"),
            "binomial_exact_95pct_interval": sample.get("binomial_exact_95pct_interval"),
            "hypergeom_exact_95pct_interval": sample.get("hypergeom_exact_95pct_interval"),
            "binomial_tails": sample.get("binomial_tails"),
            "hypergeom_tails": sample.get("hypergeom_tails"),
            "observed_absent_share": sample.get("observed_absent_share"),
            "sample_gate": sample.get("sample_gate"),
            "interval_contains_k": sample.get("interval_contains_k"),
            "sample_family": sample.get("sample_family"),
            "subset_restriction": sample.get("subset_restriction"),
        },
        "boundary_diagnostics": result.get("boundary_diagnostics"),
        "preflight": preflight,
        "artificial": artificial,
        "api_status": result.get("api_status"),
        "quota_ledger": result.get("quota_ledger"),
        "quota_ledger_summary": {
            "requests_made": (result.get("quota_ledger") or {}).get("requests_made"),
            "retries": (result.get("quota_ledger") or {}).get("retries"),
            "quota_max_seen": (result.get("quota_ledger") or {}).get("quota_max_seen"),
            "quota_remaining_min": (result.get("quota_ledger") or {}).get("quota_remaining_min"),
            "quota_remaining_first_observed": (result.get("quota_ledger") or {}).get("quota_remaining_first_observed"),
            "quota_remaining_last_observed": (result.get("quota_ledger") or {}).get("quota_remaining_last_observed"),
            "attempts_by_tag": (result.get("quota_ledger") or {}).get("attempts_by_tag"),
            "sleeps": (result.get("quota_ledger") or {}).get("sleeps"),
            "sleep_seconds_total": (result.get("quota_ledger") or {}).get("sleep_seconds_total"),
            "plan_quota_per_day": (result.get("quota_ledger") or {}).get("plan_quota_per_day"),
            "quota_fields_note": (result.get("quota_ledger") or {}).get("quota_fields_note"),
        },
        "gates": gates,
        "deviations": build_deviations(result),
        "limitations": [
            "single query date (2026-12-29 UTC); totals are one live snapshot and may drift with later deletions or additions",
            "aggregate counts only; no question bodies, titles, tags or owners are fetched",
            "the 200-id sample is the dependency parser-audit SHA-ordered single-body-revision subset (194,770/414,451), not a fresh uniform sample; it cannot resolve small deletion-share shifts",
            "todate bound exclusivity was established by optional diagnostic probes (not verdict inputs)",
            "quota is per IP/day without an API key and shared with other pods; quota_remaining observed only at the start and end probes",
            "if the run date is not 2026-12-29 UTC, verdict is cannot_tell even if totals coincidentally match",
        ],
        "figures": [],
        "title": "",
        "summary": "",
        "artifact_question": config.ARTIFACT_QUESTION,
    }
    return meta


# ---------------------------------------------------------------------------
# Support files on disk
# ---------------------------------------------------------------------------
def write_support_files(outdir: Path, result: dict[str, Any], meta_core: dict[str, Any],
                        settings: dict[str, Any], provenance: dict[str, Any]) -> None:
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    write_json(outdir / "settings.json", settings)
    write_json(outdir / "provenance.json", provenance)
    write_json(outdir / "totals.json", result.get("totals"))
    write_json(outdir / "arithmetic.json", result.get("arithmetic"))
    write_json(outdir / "deletion_sample.json", result.get("deletion_sample"))
    write_json(outdir / "boundary_diagnostics.json", result.get("boundary_diagnostics"))
    write_json(outdir / "preflight.json", meta_core.get("preflight"))
    write_json(outdir / "artificial.json", meta_core.get("artificial"))
    write_json(outdir / "api_status.json", result.get("api_status"))
    write_json(outdir / "quota_ledger.json", result.get("quota_ledger"))
    write_json(outdir / "gates.json", result.get("gates"))
    write_json(outdir / "verdict.json", result.get("verdict"))
    write_json(outdir / "metadata_core.json", meta_core)
    checks = result.get("checks_lines") or []
    (outdir / "checks.txt").write_text("\n".join(checks) + ("\n" if checks else ""), encoding="utf-8")


# ---------------------------------------------------------------------------
# Examples from the raw ledger (actual observed responses only)
# ---------------------------------------------------------------------------
def _pick_ok_record(ledger: list[dict[str, Any]], tag: str) -> dict[str, Any] | None:
    candidates = [r for r in ledger if r.get("tag") == tag
                  and (api.raw_record_ok(r) or r.get("ok") is True)]
    for rec in reversed(candidates):
        if rec.get("status_code") == 200 and api.raw_record_ok(rec):
            return rec
    return candidates[-1] if candidates else None


def _record_example_payload(rec: dict[str, Any]) -> dict[str, Any]:
    payload = rec.get("response") if isinstance(rec.get("response"), dict) else None
    items = payload.get("items") if isinstance(payload, dict) and isinstance(payload.get("items"), list) else None
    payload_fields = {}
    if isinstance(payload, dict):
        for key in ("total", "has_more", "page", "backoff"):
            if key in payload:
                payload_fields[key] = payload.get(key)
        # Keep small scalar/error fields, never the full item bodies in examples.
        if "items" in payload and items is not None:
            payload_fields["items_count"] = len(items)
            payload_fields["items_question_ids"] = [
                it.get("question_id") if isinstance(it, dict) else None for it in items
            ]
        for key in ("error_id", "error_name", "error_message"):
            if key in payload:
                payload_fields[key] = payload.get(key)
    return {
        "seq": rec.get("seq"),
        "tag": rec.get("tag"),
        "request_path": rec.get("path"),
        "request_params": rec.get("params"),
        "request_url": rec.get("url"),
        "timestamp": rec.get("ts"),
        "request_date": str(rec.get("ts") or "")[:10],
        "attempt": rec.get("attempt"),
        "expect": rec.get("expect"),
        "response_fields": payload_fields,
        "status_code": rec.get("status_code"),
        "content_encoding": rec.get("content_encoding"),
        "elapsed_ms": rec.get("elapsed_ms"),
        "wrapper_keys": rec.get("wrapper_keys"),
        "total": rec.get("total"),
        "backoff": rec.get("backoff"),
        "quota_max": rec.get("quota_max"),
        "quota_remaining": rec.get("quota_remaining"),
        "error": rec.get("error"),
        "ok": rec.get("ok"),
    }


def _example_input(tag: str, rec: dict[str, Any]) -> str:
    params = rec.get("params") or {}
    param_text = "&".join(f"{k}={params[k]}" for k in sorted(params))
    path = rec.get("path") or ""
    label = EPOCH_TAG_TO_LABEL.get(tag)
    if label is not None:
        epoch = config.EPOCH_BY_LABEL[label]
        return (
            f"Stack Exchange live census request tag {tag} (epoch {label}={epoch}, UTC {config.EPOCH_UTC[epoch]}): "
            f"GET {config.API_BASE}{path} with site=askubuntu filter=total todate={epoch}. "
            "Report the observed total, status, timestamp and quota ledger fields for this raw response."
        )
    if tag in ("batch_A", "batch_B"):
        half = "first 100" if tag == "batch_A" else "last 100"
        return (
            f"Stack Exchange id-survival request tag {tag}: GET {config.API_BASE}{path} ({param_text}) "
            f"for the {half} parser_audit.csv Ids in SHA-ordered file order. "
            "Report the observed extant count (or items returned in the fallback method), status and timestamp."
        )
    if tag == "preflight_pair_total":
        return (
            f"Stack Exchange preflight endpoint-semantics request tag {tag}: GET {config.API_BASE}{path} "
            f"({param_text}) for the two calibration posts 1509657;1509701; expected total 2. "
            "Report the observed total, status and quota ledger fields."
        )
    if tag == "preflight_nonexistent_total":
        return (
            f"Stack Exchange preflight endpoint-semantics request tag {tag}: GET {config.API_BASE}{path} "
            f"({param_text}) for nonexistent Id 2000000000; expected total 0. Report the observed total, status and quota ledger fields."
        )
    if tag == "preflight_artificial_total":
        return (
            f"Stack Exchange diagnostic preflight request tag {tag}: GET {config.API_BASE}{path} "
            f"({param_text}) for artificial Ids 1000000001;1000000010; expected total 0. "
            "Report the observed total, status and quota ledger fields."
        )
    return f"Stack Exchange API request tag {tag}: GET {config.API_BASE}{path} ({param_text}); report the observed response."


def _prediction_fields(tag: str, rec: dict[str, Any]) -> dict[str, str]:
    total = rec.get("total")
    payload = rec.get("response") if isinstance(rec.get("response"), dict) else {}
    items = payload.get("items") if isinstance(payload, dict) and isinstance(payload.get("items"), list) else None
    pred: dict[str, str] = {
        "predict_total": _fmt(total),
        "predict_status_code": _fmt(rec.get("status_code")),
        "predict_quota_remaining": _fmt(rec.get("quota_remaining")),
        "predict_quota_max": _fmt(rec.get("quota_max")),
        "predict_backoff": _fmt(rec.get("backoff")),
        "predict_ok": _fmt(rec.get("ok")),
        "predict_items_returned": _fmt(len(items) if items is not None else None),
    }
    if tag in EPOCH_TAG_TO_LABEL and isinstance(total, int):
        ref = config.REFERENCE_TOTALS_BY_LABEL[EPOCH_TAG_TO_LABEL[tag]]
        pred["predict_reference_total"] = str(ref)
        pred["predict_residual"] = str(total - ref)
        pred["predict_matches_reference"] = "true" if total == ref else "false"
    elif tag == "preflight_pair_total":
        pred["predict_expected_total"] = "2"
    elif tag == "preflight_nonexistent_total":
        pred["predict_expected_total"] = "0"
    elif tag == "preflight_artificial_total":
        pred["predict_expected_total"] = "0"
    elif tag in ("batch_A", "batch_B"):
        pred["predict_batch_size"] = "100"
        if isinstance(total, int):
            pred["predict_absent_in_batch"] = str(max(0, 100 - total))
    return pred


def _metadata_fields(tag: str, rec: dict[str, Any], dep: Any) -> dict[str, str]:
    ts = str(rec.get("ts") or "")
    params = rec.get("params") or {}
    wrapper = rec.get("wrapper_keys") or []
    meta: dict[str, str] = {
        "metadata_tag": str(tag),
        "metadata_request_seq": str(rec.get("seq")),
        "metadata_request_path": str(rec.get("path")),
        "metadata_request_params": _fmt_params(params),
        "metadata_request_timestamp": ts,
        "metadata_request_date": ts[:10],
        "metadata_attempt": str(rec.get("attempt")),
        "metadata_expect": str(rec.get("expect")),
        "metadata_content_encoding": _fmt(rec.get("content_encoding")),
        "metadata_elapsed_ms": str(rec.get("elapsed_ms")),
        "metadata_wrapper_keys": "|".join(str(k) for k in wrapper) if wrapper else "none",
        "metadata_api_base": config.API_BASE,
        "metadata_site": config.SITE,
    }
    label = EPOCH_TAG_TO_LABEL.get(tag)
    if label is not None:
        epoch = config.EPOCH_BY_LABEL[label]
        meta["metadata_epoch_label"] = label
        meta["metadata_epoch"] = str(epoch)
        meta["metadata_epoch_utc"] = config.EPOCH_UTC[epoch]
        meta["metadata_reference_total"] = str(config.REFERENCE_TOTALS_BY_LABEL[label])
        meta["metadata_kind"] = "census_total"
    elif tag in ("batch_A", "batch_B"):
        meta["metadata_kind"] = "id_survival_batch_total"
        meta["metadata_batch_label"] = tag[-1]
        meta["metadata_batch_size"] = "100"
        ids = list(getattr(dep, "ids", []) or [])
        if len(ids) == config.AUDIT_N:
            import hashlib
            chunk = ";".join(str(i) for i in (ids[:100] if tag == "batch_A" else ids[100:200]))
            meta["metadata_batch_ids_sha256"] = hashlib.sha256(chunk.encode("utf-8")).hexdigest()
        meta["metadata_batch_method"] = "filter_total_id_count" if rec.get("expect") == "total" else "filter_default_items_count"
    elif tag == "preflight_pair_total":
        meta["metadata_kind"] = "preflight_endpoint_semantics_pair"
        meta["metadata_expected_total"] = "2"
        meta["metadata_calibration_pair_ids"] = "1509657|1509701"
    elif tag == "preflight_nonexistent_total":
        meta["metadata_kind"] = "preflight_endpoint_semantics_nonexistent"
        meta["metadata_expected_total"] = "0"
        meta["metadata_nonexistent_id"] = str(config.NONEXISTENT_PREFLIGHT_ID)
    elif tag == "preflight_artificial_total":
        meta["metadata_kind"] = "preflight_artificial_diagnostic"
        meta["metadata_expected_total"] = "0"
        meta["metadata_artificial_ids"] = "|".join(str(i) for i in config.ARTIFICIAL_IDS)
    meta["metadata_sample_fingerprint"] = dep.fingerprint or config.EXPECTED_FINGERPRINT
    meta["metadata_seed"] = str(config.SEED)
    meta["metadata_source"] = "stackexchange live api.stackexchange.com/2.3 site=askubuntu snapshot 2026-12-29"
    return meta


def _fmt_params(params: dict[str, Any]) -> str:
    return "&".join(f"{k}={params[k]}" for k in sorted(params, key=str))


def build_summary_example(meta: dict[str, Any], summary_text: str) -> dict[str, Any]:
    verdict = meta.get("verdict") or {}
    sample = meta.get("sample_check") or {}
    quota = meta.get("quota_ledger_summary") or {}
    bd = meta.get("boundary_diagnostics") or {}
    bint = sample.get("binomial_exact_95pct_interval") or {}
    interval = None
    if bint.get("L") is not None and bint.get("U") is not None:
        interval = f"[{bint['L']},{bint['U']}]"
    ex: dict[str, Any] = {
        "input": config.ARTIFACT_QUESTION,
        "output": summary_text,
        "predict_protocol_verdict": _fmt(verdict.get("category")),
        "predict_verdict_reason": _fmt(verdict.get("reason")),
        "predict_verdict_rule_step": _fmt(verdict.get("rule_step")),
        "predict_requests_made": _fmt(quota.get("requests_made")),
        "predict_retries": _fmt(quota.get("retries")),
        "predict_k": _fmt(sample.get("k")),
        "predict_binomial_interval": _fmt(interval),
        "predict_expected_k": _fmt(sample.get("expected_absent_count")),
        "predict_reference_deleted_share": _fmt(sample.get("reference_deleted_share_p_ref")),
        "predict_todate_semantics": _fmt(bd.get("todate_semantics")),
        "predict_artificial_conflict": _fmt((meta.get("artificial") or {}).get("conflict")),
        "metadata_experiment_id": config.EXPERIMENT_ID,
        "metadata_snapshot_date": config.QUERY_DATE,
        "metadata_sample_fingerprint": meta.get("sample_fingerprint") or config.EXPECTED_FINGERPRINT,
        "metadata_seed": str(config.SEED),
        "metadata_mode": _fmt(meta.get("mode")),
        "metadata_pinned_dump_artifact": config.DEPENDENCY_ARTIFACT,
        "metadata_eligible_question_count_D": str(config.EXPECTED_D),
        "metadata_dimensions": "single query date 2026-12-29; aggregate counts only; 200-id single-body-revision subset",
    }
    return ex


def build_datasets(meta: dict[str, Any], ledger: list[dict[str, Any]], summary_text: str,
                   dep: Any | None = None) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = [build_summary_example(meta, summary_text)]
    for tag in EXAMPLE_TAG_ORDER:
        rec = _pick_ok_record(ledger, tag)
        if rec is None:
            continue
        out_obj = _record_example_payload(rec)
        ex: dict[str, Any] = {
            "input": _example_input(tag, rec),
            "output": json_dumps(out_obj),
        }
        ex.update(_prediction_fields(tag, rec))
        ex.update(_metadata_fields(tag, rec, dep))
        examples.append(ex)
    dataset_name = (
        "Stack Exchange API live census, site=askubuntu, api.stackexchange.com/2.3 (query date 2026-12-29): "
        "Ask Ubuntu questions todate epochs 1711927986, 1712358659, 1712423280, 1712475834, "
        "two 100-Id survival batches and three id-endpoint preflight diagnostics"
    )
    return [{"dataset": dataset_name, "examples": examples}]


def finalize(metadata_core_path: Path, ledger_path: Path, out_file: Path,
             title_file: Path, summary_file: Path,
             figures_file: Path | None = None, dep_info_path: Path | None = None) -> dict[str, Any]:
    """Read metadata core + writer prose + ledger, write the exp_gen_sol_out file."""
    meta = json.loads(Path(metadata_core_path).read_text(encoding="utf-8"))
    title = Path(title_file).read_text(encoding="utf-8").strip() if title_file.exists() else ""
    summary = Path(summary_file).read_text(encoding="utf-8").strip() if summary_file.exists() else ""
    ledger = []
    if Path(ledger_path).exists():
        for line in Path(ledger_path).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                ledger.append(json.loads(line))

    figures_list = list(meta.get("figures") or [])
    if figures_file is not None and Path(figures_file).exists():
        try:
            fig_obj = json.loads(Path(figures_file).read_text(encoding="utf-8"))
            figures_list = fig_obj if isinstance(fig_obj, list) else ([fig_obj] if isinstance(fig_obj, dict) else [])
        except (OSError, json.JSONDecodeError):
            pass

    dep = None
    dep_dict: dict[str, Any] = {}
    if dep_info_path is not None and Path(dep_info_path).exists():
        try:
            dep_dict = json.loads(Path(dep_info_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            dep_dict = {}

    # dep is only needed for ids (batch hash) in example metadata; reconstruct shim.
    class _DepShim:
        ids = dep_dict.get("ids") or []
        fingerprint = dep_dict.get("fingerprint") or meta.get("sample_fingerprint")
    dep_shim = _DepShim() if dep_dict else None
    if dep_shim is None:
        # Fallback: no ids means batch ids sha256 metadata omitted; still valid.
        dep_shim = _DepShim()
        dep_shim.ids = []
        dep_shim.fingerprint = meta.get("sample_fingerprint")

    datasets = build_datasets(meta, ledger, summary, dep_shim)

    meta["title"] = title
    meta["summary"] = summary
    meta["figures"] = figures_list
    meta["artifact_question"] = config.ARTIFACT_QUESTION
    meta["upload_ignore_regexes"] = list(UPLOAD_IGNORE_REGEXES)
    meta["finalized_utc"] = _now_utc()
    meta["row_counts"] = {"examples": len(datasets[0]["examples"]), "dataset_entries": len(datasets)}
    meta["output_file"] = rel_to_root(out_file)

    # Add figure files to evidence_files when present.
    ev = dict(meta.get("evidence_files") or {})
    for fig in figures_list:
        if not isinstance(fig, dict):
            continue
        fid = fig.get("id") or "figure"
        for f in fig.get("files") or []:
            ev[f"{fid}_{Path(f).suffix.lstrip('.')}"] = f
        if fig.get("spec"):
            ev[f"{fid}_spec"] = fig["spec"]
        if fig.get("plotted_values_csv"):
            ev[f"{fid}_csv"] = fig["plotted_values_csv"]
        if fig.get("caption_file"):
            ev[f"{fid}_caption"] = fig["caption_file"]
    meta["evidence_files"] = ev

    out_obj = {"metadata": meta, "datasets": datasets}
    out_file = Path(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json_dumps(out_obj, indent=2), encoding="utf-8")
    return out_obj
