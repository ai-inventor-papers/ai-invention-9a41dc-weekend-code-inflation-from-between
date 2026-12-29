"""Run the experiment: dependency validation -> sequential API calls -> analysis -> files."""
from __future__ import annotations

import hashlib
import platform
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import time
from typing import Any, Callable

from loguru import logger

import analysis
import api
import config
from dependencies import DependencyBundle, load_dependencies


@dataclass
class RunConfig:
    dep_dir: Path = field(default_factory=lambda: config.ROOT / config.DEP_SUBDIR)
    outdir: Path = field(default_factory=lambda: config.ROOT / "results")
    mode: str = "live"
    transport: Any = None
    now_fn: Callable[[], datetime] | None = None
    sleep_fn: Callable[[float], None] = None  # set to time.sleep for live runs
    diagnostics: bool = True
    boundary_total_epochs: tuple[int, ...] = config.BOUNDARY_TOTAL_EPOCHS
    boundary_item_epochs: tuple[int, ...] = config.BOUNDARY_ITEM_PROBE_EPOCHS
    quota_limit: int = config.PLAN_QUOTA
    max_attempts: int = config.MAX_ATTEMPTS
    retry_waits: tuple[float, ...] = config.RETRY_WAITS_S
    timeout: float = config.HTTP_TIMEOUT_S
    snapshot_date: str = config.QUERY_DATE


def default_calls_skeleton() -> dict[str, Any]:
    epochs = list(config.EPOCHS)
    return {
        "ledger": [],
        "preflight": {
            "p1_total": None,
            "p2_total": None,
            "p3_total": None,
            "p1b_items_count": None,
            "p2b_items_count": None,
            "p1b_ids": [],
            "p2b_ids": [],
            "method": None,
        },
        "artificial": {
            "p3_total": None,
            "details_items_count": None,
            "ids": [],
            "creation_dates": [],
            "inside_cutoff_ids": [],
            "excluded_per_epoch": {},
            "conflict": False,
        },
        "observed": {e: None for e in epochs},
        "epoch_records": {e: None for e in epochs},
        "batch": {
            "method": None,
            "tA": None,
            "tB": None,
            "absent_ids_A": None,
            "absent_ids_B": None,
            "foreign_ids_A": [],
            "foreign_ids_B": [],
            "page_limit_exceeded": False,
            "records_A": [],
            "records_B": [],
        },
        "boundary": {
            "requested_totals": [],
            "requested_item_epochs": [],
            "totals": {},
            "items": {},
        },
    }


def _item_ids_and_dates(items: list[Any]) -> tuple[list[int], list[int]]:
    ids: list[int] = []
    dates: list[int] = []
    for it in items:
        if isinstance(it, dict) and analysis.is_int(it.get("question_id")):
            ids.append(int(it["question_id"]))
            raw_cd = it.get("creation_date")
            dates.append(int(raw_cd) if analysis.is_int(raw_cd) else None)  # type: ignore[arg-type]
    return ids, dates


def run_api_calls(client: api.ApiClient, dep: DependencyBundle, cfg: RunConfig) -> dict[str, Any]:
    """Perform the protocol's sequential calls and fill the calls bundle."""
    calls = default_calls_skeleton()
    ids = list(dep.ids)
    batch_a_ids = ids[: config.AUDIT_N // 2]
    batch_b_ids = ids[config.AUDIT_N // 2: config.AUDIT_N]
    E0, E1, E2, C = config.EPOCHS

    try:
        # ---- quota probe (filter=default gives wrapper quota fields; diagnostic) -----
        client.call("questions/1509657",
                    {"site": config.SITE, "filter": "default", "pagesize": 1},
                    tag="quota_probe_start", expect="items")

        # ---- preflight P1/P2/P3 --------------------------------------------------------
        rec_p1 = client.call("questions/1509657;1509701",
                             {"site": config.SITE, "filter": "total"},
                             tag="preflight_pair_total", expect="total")
        rec_p2 = client.call("questions/2000000000",
                             {"site": config.SITE, "filter": "total"},
                             tag="preflight_nonexistent_total", expect="total")
        rec_p3 = client.call("questions/1000000001;1000000010",
                             {"site": config.SITE, "filter": "total"},
                             tag="preflight_artificial_total", expect="total")
        pre = calls["preflight"]
        pre["p1_total"] = rec_p1["total"]
        pre["p2_total"] = rec_p2["total"]
        pre["p3_total"] = rec_p3["total"]

        method: str | None = None
        if pre["p1_total"] == 2 and pre["p2_total"] == 0:
            method = "filter_total"
        else:
            rec_p1b = client.call("questions/1509657;1509701",
                                  {"site": config.SITE, "filter": "default", "pagesize": 100},
                                  tag="preflight_pair_default", expect="items")
            rec_p2b = client.call("questions/2000000000",
                                  {"site": config.SITE, "filter": "default", "pagesize": 100},
                                  tag="preflight_nonexistent_default", expect="items")
            items1 = api.raw_items(rec_p1b)
            items2 = api.raw_items(rec_p2b)
            ids1, _ = _item_ids_and_dates(items1)
            ids2, _ = _item_ids_and_dates(items2)
            pre["p1b_items_count"] = len(items1)
            pre["p2b_items_count"] = len(items2)
            pre["p1b_ids"] = ids1
            pre["p2b_ids"] = ids2
            if (len(items1) == 2 and set(ids1) == set(config.CALIBRATION_PAIR_IDS)
                    and len(items2) == 0):
                method = "filter_default_items"
        pre["method"] = method

        # ---- artificial posts: fallback rule (diagnostic) ---------------------------
        art = calls["artificial"]
        art["p3_total"] = pre["p3_total"]
        p3_total = pre["p3_total"]
        if analysis.is_int(p3_total) and p3_total > 0:
            rec_det = client.call("questions/1000000001;1000000010",
                                  {"site": config.SITE, "filter": "default", "pagesize": 100},
                                  tag="artificial_post_details", expect="items")
            items = api.raw_items(rec_det)
            art_ids, art_dates = _item_ids_and_dates(items)
            art["details_items_count"] = len(items)
            art["ids"] = art_ids
            art["creation_dates"] = [d for d in art_dates if d is not None]
            art["inside_cutoff_ids"] = [qid for qid, cd in zip(art_ids, art_dates)
                                        if cd is not None and cd < config.EXPECTED_C]
            art["excluded_per_epoch"] = {
                str(e): sum(1 for cd in art["creation_dates"] if cd < e) for e in config.EPOCHS
            }
            art["conflict"] = bool(art["inside_cutoff_ids"])

        # ---- census fixed order E0, E1, E2, C ---------------------------------------
        if method is not None:
            for epoch in config.EPOCHS:
                rec = client.call("questions",
                                  {"site": config.SITE, "filter": "total", "todate": str(epoch)},
                                  tag=f"total_{epoch}", expect="total")
                calls["observed"][epoch] = rec["total"] if analysis.is_int(rec["total"]) else None
                calls["epoch_records"][epoch] = rec

            # ---- ID survival check, parser_audit.csv order unchanged -------------------
            batch = calls["batch"]
            batch["method"] = method
            if method == "filter_total":
                path_a = "questions/" + ";".join(str(i) for i in batch_a_ids)
                path_b = "questions/" + ";".join(str(i) for i in batch_b_ids)
                rec_a = client.call(path_a, {"site": config.SITE, "filter": "total"},
                                    tag="batch_A", expect="total")
                rec_b = client.call(path_b, {"site": config.SITE, "filter": "total"},
                                    tag="batch_B", expect="total")
                batch["records_A"] = [rec_a]
                batch["records_B"] = [rec_b]
                batch["tA"] = rec_a["total"] if analysis.is_int(rec_a["total"]) else None
                batch["tB"] = rec_b["total"] if analysis.is_int(rec_b["total"]) else None
            else:
                for label, batch_ids in (("A", batch_a_ids), ("B", batch_b_ids)):
                    path_ids = "questions/" + ";".join(str(i) for i in batch_ids)
                    batch_set = set(batch_ids)
                    returned: list[int] = []
                    seen: set[int] = set()
                    foreign: list[int] = []
                    recs: list[dict[str, Any]] = []
                    page = 1
                    page_limit_exceeded = False
                    while True:
                        params = {"site": config.SITE, "filter": "default", "pagesize": 100}
                        if page > 1:
                            params["page"] = page
                        tag = f"batch_{label}" if page == 1 else f"batch_{label}_page_{page}"
                        rec = client.call(path_ids, params, tag=tag, expect="items")
                        recs.append(rec)
                        items_page = api.raw_items(rec)
                        for it in items_page:
                            if isinstance(it, dict) and analysis.is_int(it.get("question_id")):
                                qid = int(it["question_id"])
                                if qid not in seen:
                                    seen.add(qid)
                                    returned.append(qid)
                                    if qid not in batch_set:
                                        foreign.append(qid)
                        has_more = bool(rec["response"].get("has_more")) if isinstance(rec["response"], dict) else False
                        page += 1
                        if not has_more or not items_page:
                            break
                        if page > config.MAX_PAGES_FOR_FALLBACK:
                            page_limit_exceeded = True
                            break
                    in_batch = [qid for qid in returned if qid in batch_set]
                    absent = [qid for qid in batch_ids if qid not in seen]
                    if label == "A":
                        batch["records_A"] = recs
                        batch["tA"] = len(in_batch)
                        batch["absent_ids_A"] = absent
                        batch["foreign_ids_A"] = foreign
                        if page_limit_exceeded:
                            batch["page_limit_exceeded"] = True
                    else:
                        batch["records_B"] = recs
                        batch["tB"] = len(in_batch)
                        batch["absent_ids_B"] = absent
                        batch["foreign_ids_B"] = foreign
                        if page_limit_exceeded:
                            batch["page_limit_exceeded"] = True

            # ---- optional boundary diagnostics -----------------------------------------
            if cfg.diagnostics:
                boundary = calls["boundary"]
                request_totals = [int(e) for e in cfg.boundary_total_epochs]
                request_items = [int(e) for e in cfg.boundary_item_epochs]
                boundary["requested_totals"] = request_totals
                boundary["requested_item_epochs"] = request_items
                boundary["totals"] = {}
                boundary["items"] = {}
                for epoch in request_totals:
                    rec = client.call("questions",
                                      {"site": config.SITE, "filter": "total", "todate": str(epoch)},
                                      tag=f"boundary_total_{epoch}", expect="total")
                    boundary["totals"][epoch] = rec["total"] if analysis.is_int(rec["total"]) else None
                for epoch in request_items:
                    params = {
                        "site": config.SITE,
                        "filter": "default",
                        "todate": str(epoch),
                        "sort": "creation",
                        "order": "desc",
                        "pagesize": config.BOUNDARY_ITEM_PROBE_PAGESIZE,
                    }
                    rec = client.call("questions", params, tag=f"boundary_items_{epoch}",
                                      expect="items")
                    items = api.raw_items(rec)
                    ids_i, dates_i = _item_ids_and_dates(items)
                    boundary["items"][epoch] = {
                        "question_ids": ids_i,
                        "creation_dates": [d for d in dates_i if d is not None],
                        "has_more": bool(rec["response"].get("has_more")) if isinstance(rec["response"], dict) else False,
                        "request_seq": rec["seq"],
                        "timestamp": rec["ts"],
                        "status_code": rec["status_code"],
                        "quota_max": rec["quota_max"],
                        "quota_remaining": rec["quota_remaining"],
                    }

        # ---- final quota probe (filter=default wrapper gives quota_remaining_end) -----
        client.call("questions/1509657",
                    {"site": config.SITE, "filter": "default", "pagesize": 1},
                    tag="quota_probe_end", expect="items")

    except (api.ApiFailure, api.QuotaFailure) as exc:
        logger.warning("API call sequence aborted: type={} tag={} reason={} detail={}",
                       type(exc).__name__, getattr(exc, "tag", None),
                       getattr(exc, "reason", None), str(getattr(exc, "detail", ""))[:300])

    calls["ledger"] = list(client.ledger)
    calls["api_status"] = api.derive_api_status(client.ledger)
    return calls


def environment_record() -> dict[str, Any]:
    versions: dict[str, str | None] = {}
    for pkg in ("requests", "scipy", "numpy", "loguru", "matplotlib"):
        try:
            versions[pkg] = version(pkg)
        except PackageNotFoundError:
            versions[pkg] = None
    return {
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.system(),
        "packages": versions,
        "http_client": "requests (auto gzip decompression; Accept-Encoding gzip)",
    }


def build_settings(dep: DependencyBundle, cfg: RunConfig) -> dict[str, Any]:
    p_ref = float(config.EXPECTED_D - config.REFERENCE_TOTALS[config.EXPECTED_E0]) / float(config.EXPECTED_D)
    expected_k = float(config.AUDIT_N) * p_ref
    epochs_named = {
        label: {"epoch": config.EPOCH_BY_LABEL[label], "utc": config.EPOCH_UTC[config.EPOCH_BY_LABEL[label]]}
        for label in config.EPOCH_LABELS
    }
    reference_named = {label: config.REFERENCE_TOTALS_BY_LABEL[label] for label in config.EPOCH_LABELS}
    frozen = {
        "experiment_id": config.EXPERIMENT_ID,
        "snapshot_date": config.QUERY_DATE,
        "api_base": config.API_BASE,
        "site": config.SITE,
        "epochs": epochs_named,
        "epoch_order": list(config.EPOCHS),
        "reference_totals": reference_named,
        "reference_arithmetic": {
            "D": config.EXPECTED_D,
            "deleted": config.EXPECTED_REF_DELETED,
            "added": config.EXPECTED_REF_ADDED,
            "gap": config.EXPECTED_REF_GAP,
            "deltas": list(config.EXPECTED_REF_DELTAS),
        },
        "pinned_dump": {
            "artifact": config.DEPENDENCY_ARTIFACT,
            "eligible_question_count": config.EXPECTED_D,
            "weekday_count": config.EXPECTED_WEEKDAY_COUNT,
            "weekend_count": config.EXPECTED_WEEKEND_COUNT,
            "max_epoch": config.EXPECTED_E0,
            "max_creationdate": config.EXPECTED_MAX_CREATIONDATE,
            "snapshot_epoch": config.EXPECTED_C,
            "snapshot_utc": config.EXPECTED_SNAPSHOT_UTC,
            "archive_size": config.EXPECTED_ARCHIVE_SIZE,
            "archive_sha1": config.EXPECTED_ARCHIVE_SHA1,
            "archive_mtime": config.EXPECTED_ARCHIVE_MTIME,
        },
        "sample": {
            "seed": config.SEED,
            "audit_n": config.AUDIT_N,
            "sample_fingerprint": dep.fingerprint or config.EXPECTED_FINGERPRINT,
            "sample_fingerprint_definition": "SHA-256 hex digest of the 200 frozen single-body-revision question Ids sorted ascending and joined by newline (no trailing newline)",
            "reference_deleted_share_p_ref": p_ref,
            "expected_absent_count": expected_k,
            "direction_rough_band": list(config.DIRECTION_ROUGH_BAND),
            "interval_method": "exact quantiles computed at runtime with scipy.stats.binom.ppf(0.025/0.975, 200, p_ref) and scipy.stats.hypergeom.ppf(0.025/0.975, D, deleted_ref, 200); rough 0..9 is reported beside, never used as the interval",
            "subset_restriction": "200 Ids are single-body-revision questions only (194,770 of 414,451 dump questions), not a fresh uniform sample",
        },
        "preflight": {
            "calibration_pair_ids": list(config.CALIBRATION_PAIR_IDS),
            "calibration_epochs": dict(config.CALIBRATION_EPOCH_BY_ID),
            "nonexistent_id": config.NONEXISTENT_PREFLIGHT_ID,
            "artificial_ids": list(config.ARTIFICIAL_IDS),
            "expect_pair_total": 2,
            "expect_nonexistent_total": 0,
            "expect_artificial_total": 0,
        },
        "retry_policy": {
            "sequential": True,
            "one_request_at_a_time": True,
            "max_attempts": cfg.max_attempts,
            "retry_waits_s": list(cfg.retry_waits),
            "http_timeout_s": cfg.timeout,
            "max_backoff_wait_s": config.MAX_BACKOFF_WAIT_S,
            "backoff_rule": "honor server backoff as sleep(backoff+1); unresolved/quota exhaustion -> cannot_tell",
        },
        "quota_policy": {
            "plan_quota_per_day": config.PLAN_QUOTA,
            "no_api_key": True,
            "per_ip": True,
            "shared_with_other_pods": True,
            "quota_fields_note": "filter=total responses omit wrapper quota fields; quota observed via filter=default probes",
        },
        "diagnostics": {
            "enabled": bool(cfg.diagnostics),
            "boundary_total_epochs": [int(e) for e in cfg.boundary_total_epochs],
            "boundary_item_probe_epochs": [int(e) for e in cfg.boundary_item_epochs],
            "boundary_item_probe_pagesize": config.BOUNDARY_ITEM_PROBE_PAGESIZE,
        },
        "dependency_files": {
            rel: {"sha256": dep.file_hashes.get(rel), "bytes": dep.file_sizes.get(rel)}
            for rel in config.EXPECTED_DEP_FILES
        },
        "expected_dependency_sha256": dict(config.EXPECTED_DEP_SHA256),
        "verdict_rule": "dependency -> api/semantics -> artificial -> date -> totals -> totals_gate+arithmetic+sample -> not_supported if k outside exact 95% interval -> unexpected cannot_tell",
    }
    frozen_text = json_canonical(frozen)
    settings_hash = hashlib.sha256(frozen_text.encode("utf-8")).hexdigest()
    settings = dict(frozen)
    settings["version"] = "gen_plan_experiment_2_idx2.v1"
    settings["mode"] = cfg.mode
    settings["settings_hash"] = settings_hash
    settings["environment"] = environment_record()
    settings["dep_mode"] = "live" if cfg.mode == "live" else "fixture (offline synthetic responses, not the live census)"
    return settings


def json_canonical(obj: Any) -> str:
    import json
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def run_experiment(cfg: RunConfig) -> dict[str, Any]:
    """Execute one experiment run and write all support files into cfg.outdir."""
    import output

    cfg.outdir = Path(cfg.outdir)
    cfg.outdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    start_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dep = load_dependencies(Path(cfg.dep_dir))

    settings = build_settings(dep, cfg)
    provenance = dep.provenance()

    ledger_path = cfg.outdir / "api_requests.jsonl"
    transport = cfg.transport if cfg.transport is not None else api.LiveTransport(timeout=cfg.timeout)
    client = api.ApiClient(
        transport=transport,
        ledger_path=ledger_path,
        now_fn=cfg.now_fn,
        sleep_fn=(cfg.sleep_fn if cfg.sleep_fn is not None else (lambda s: None) if cfg.mode == "fixture" else __import__("time").sleep),
        quota_limit=cfg.quota_limit,
        max_attempts=cfg.max_attempts,
        retry_waits=cfg.retry_waits,
    )
    try:
        if dep.ok:
            calls = run_api_calls(client, dep, cfg)
        else:
            calls = default_calls_skeleton()
            calls["api_status"] = api.derive_api_status([])
            # ledger file stays empty
        calls["ledger"] = list(client.ledger)
    finally:
        client.close()

    quota_summary = api.summarize_quota(calls["ledger"], sleeps=None)  # replay form is audit-identical
    result = analysis.analyse(dep, calls, quota_summary, snapshot_date=cfg.snapshot_date, mode=cfg.mode)

    runtime = {
        "full_run_s": round(time.time() - t0, 3),
        "started_utc": start_utc,
        "finished_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": cfg.mode,
        "snapshot_date": cfg.snapshot_date,
        "api_requests_made": len(calls["ledger"]),
        "dependency_ok": bool(dep.ok),
        "diagnostics_enabled": bool(cfg.diagnostics),
    }
    meta_core = output.build_meta_core(
        dep=dep,
        settings=settings,
        provenance=provenance,
        result=result,
        outdir=cfg.outdir,
        runtime=runtime,
    )
    dep_info = {
        "ok": bool(dep.ok),
        "problems": list(dep.problems),
        "fingerprint": dep.fingerprint,
        "ids": list(dep.ids),
        "agree_count": dep.agree_count,
    }
    output.write_support_files(cfg.outdir, result, meta_core, settings, provenance)
    output.write_json(cfg.outdir / "dep_info.json", dep_info)
    return {"result": result, "meta_core": meta_core, "dep": dep.to_dict(), "settings": settings}
