"""Recompute the experiment result from the raw JSONL ledger with no API calls.

This module is the audit reconstruction engine.  It must mirror src/pipeline.py
exactly so that results/audit_from_logs.py can compare its output byte-for-byte
(semantically) against the published results.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import analysis
import api
import config
from dependencies import load_dependencies


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _by_tag(ledger: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for rec in ledger:
        if isinstance(rec, dict):
            tag = rec.get("tag")
            if isinstance(tag, str):
                out.setdefault(tag, []).append(rec)
    return out


def _ok_record(recs: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """Pipeline receives the record returned by ApiClient.call, which is the
    successful (raw_record_ok) attempt; failed attempts never return."""
    if not recs:
        return None
    for rec in reversed(recs):
        if api.raw_record_ok(rec):
            return rec
    return None


def _items_ids_dates(items: list[Any]) -> tuple[list[int], list[int | None]]:
    ids: list[int] = []
    dates: list[int | None] = []
    for it in items:
        if isinstance(it, dict) and _is_int(it.get("question_id")):
            ids.append(int(it["question_id"]))
            cd = it.get("creation_date")
            dates.append(int(cd) if _is_int(cd) else None)
    return ids, dates


def _ok_items_records_for_tag(recs: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    return _ok_record(recs)


def reconstruct_calls(ledger: list[dict[str, Any]], diagnostics_enabled: bool = True,
                      ids: list[int] | None = None) -> dict[str, Any]:
    tags = _by_tag(ledger)
    calls: dict[str, Any] = {
        "ledger": list(ledger),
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
        "observed": {e: None for e in config.EPOCHS},
        "epoch_records": {e: None for e in config.EPOCHS},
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

    # ---- preflight P1/P2/P3 ----------------------------------------------------
    rec_p1 = _ok_record(tags.get("preflight_pair_total"))
    rec_p2 = _ok_record(tags.get("preflight_nonexistent_total"))
    rec_p3 = _ok_record(tags.get("preflight_artificial_total"))
    pre = calls["preflight"]
    pre["p1_total"] = api.raw_total(rec_p1) if rec_p1 is not None else None
    pre["p2_total"] = api.raw_total(rec_p2) if rec_p2 is not None else None
    pre["p3_total"] = api.raw_total(rec_p3) if rec_p3 is not None else None

    method: str | None = None
    if pre["p1_total"] == 2 and pre["p2_total"] == 0:
        method = "filter_total"
    else:
        rec_p1b = _ok_record(tags.get("preflight_pair_default"))
        rec_p2b = _ok_record(tags.get("preflight_nonexistent_default"))
        items1 = api.raw_items(rec_p1b) if rec_p1b is not None else []
        items2 = api.raw_items(rec_p2b) if rec_p2b is not None else []
        ids1, _ = _items_ids_dates(items1)
        ids2, _ = _items_ids_dates(items2)
        if rec_p1b is not None:
            pre["p1b_items_count"] = len(items1)
            pre["p1b_ids"] = ids1
        if rec_p2b is not None:
            pre["p2b_items_count"] = len(items2)
            pre["p2b_ids"] = ids2
        if (len(items1) == 2 and set(ids1) == set(config.CALIBRATION_PAIR_IDS)
                and len(items2) == 0):
            method = "filter_default_items"
    pre["method"] = method

    # ---- artificial posts ------------------------------------------------------
    art = calls["artificial"]
    art["p3_total"] = pre["p3_total"]
    p3_total = pre["p3_total"]
    if p3_total is not None and p3_total > 0:
        rec_det = _ok_record(tags.get("artificial_post_details"))
        items = api.raw_items(rec_det) if rec_det is not None else []
        ids_d, dates_d = _items_ids_dates(items)
        art["details_items_count"] = len(items) if rec_det is not None else None
        art["ids"] = ids_d
        art["creation_dates"] = [d for d in dates_d if d is not None]
        art["inside_cutoff_ids"] = [qid for qid, cd in zip(ids_d, dates_d)
                                    if cd is not None and cd < config.EXPECTED_C]
        art["excluded_per_epoch"] = {
            str(e): sum(1 for cd in art["creation_dates"] if cd < e) for e in config.EPOCHS
        }
        art["conflict"] = bool(art["inside_cutoff_ids"])

    # ---- census ----------------------------------------------------------------
    for epoch in config.EPOCHS:
        rec = _ok_record(tags.get(f"total_{epoch}"))
        calls["epoch_records"][epoch] = rec
        if rec is not None:
            tot = api.raw_total(rec)
            calls["observed"][epoch] = tot if tot is not None else None

    # ---- batch survival --------------------------------------------------------
    all_census_ok = all(calls["observed"].get(e) is not None for e in config.EPOCHS)
    batch = calls["batch"]
    # Pipeline assigns batch['method'] only after the census loop completed;
    # a census failure leaves it at its default None.
    batch["method"] = method if all_census_ok else None
    ids = list(ids or [])

    def _walk_batch(label: str, batch_ids: list[int]) -> dict[str, Any]:
        """Walk pages exactly like pipeline.run_api_calls; return outcome."""
        prefix = f"batch_{label}"
        expected_set = set(batch_ids)
        returned: list[int] = []
        seen: set[int] = set()
        foreign: list[int] = []
        recs_success: list[dict[str, Any]] = []
        page = 1
        while True:
            tag = prefix if page == 1 else f"{prefix}_page_{page}"
            page_recs = tags.get(tag)
            if not page_recs:
                return {"complete": False, "t": None, "absent": None, "foreign": foreign,
                        "page_limit_exceeded": False, "records": recs_success, "pages": page - 1}
            rec = _ok_record(page_recs)
            if rec is None:
                return {"complete": False, "t": None, "absent": None, "foreign": foreign,
                        "page_limit_exceeded": False, "records": recs_success, "pages": page - 1}
            recs_success.append(rec)
            items = api.raw_items(rec)
            for it in items:
                if isinstance(it, dict) and _is_int(it.get("question_id")):
                    qid = int(it["question_id"])
                    if qid not in seen:
                        seen.add(qid)
                        returned.append(qid)
                        if qid not in expected_set:
                            foreign.append(qid)
            payload = rec.get("response") if isinstance(rec.get("response"), dict) else {}
            has_more = bool(payload.get("has_more"))
            page += 1
            if not has_more or not items:
                break
            if page > config.MAX_PAGES_FOR_FALLBACK:
                return {"complete": True, "t": len([q for q in returned if q in expected_set]),
                        "absent": [q for q in batch_ids if q not in seen], "foreign": foreign,
                        "page_limit_exceeded": True, "records": recs_success, "pages": page - 1}
        return {"complete": True, "t": len([q for q in returned if q in expected_set]),
                "absent": [q for q in batch_ids if q not in seen], "foreign": foreign,
                "page_limit_exceeded": False, "records": recs_success, "pages": page - 1}

    if method == "filter_total":
        rec_a = _ok_record(tags.get("batch_A"))
        rec_b = _ok_record(tags.get("batch_B"))
        if rec_a is not None and rec_b is not None:
            # Pipeline assigns both only after both calls returned successfully.
            batch["records_A"] = [rec_a]
            batch["records_B"] = [rec_b]
            t_a = api.raw_total(rec_a)
            t_b = api.raw_total(rec_b)
            batch["tA"] = t_a
            batch["tB"] = t_b
            # filter_total gives a count only; absent id lists stay None exactly as pipeline.

    elif method == "filter_default_items":
        ids_a = ids[: config.AUDIT_N // 2]
        ids_b = ids[config.AUDIT_N // 2:]
        res_a = _walk_batch("A", ids_a)
        if res_a["complete"]:
            batch["records_A"] = res_a["records"]
            batch["tA"] = res_a["t"]
            batch["absent_ids_A"] = res_a["absent"]
            batch["foreign_ids_A"] = res_a["foreign"]
            if res_a["page_limit_exceeded"]:
                batch["page_limit_exceeded"] = True
            res_b = _walk_batch("B", ids_b)
            if res_b["complete"]:
                batch["records_B"] = res_b["records"]
                batch["tB"] = res_b["t"]
                batch["absent_ids_B"] = res_b["absent"]
                batch["foreign_ids_B"] = res_b["foreign"]
                if res_b["page_limit_exceeded"]:
                    batch["page_limit_exceeded"] = True

    # ---- boundary diagnostics ------------------------------------------------
    all_census_ok = all(calls["observed"].get(e) is not None for e in config.EPOCHS)
    batch_t_a = batch.get("tA")
    batch_t_b = batch.get("tB")
    boundary_tags_present = any(
        (isinstance(k, str) and (k.startswith("boundary_total_") or k.startswith("boundary_items_")))
        for k in tags
    )
    boundary_reached_like_pipeline = bool(
        diagnostics_enabled
        and all_census_ok
        and _is_int(batch_t_a) and _is_int(batch_t_b)
    )
    if diagnostics_enabled and (boundary_reached_like_pipeline or boundary_tags_present):
        boundary = calls["boundary"]
        boundary["requested_totals"] = [int(e) for e in config.BOUNDARY_TOTAL_EPOCHS]
        boundary["requested_item_epochs"] = [int(e) for e in config.BOUNDARY_ITEM_PROBE_EPOCHS]
        boundary["totals"] = {}
        boundary["items"] = {}
        for epoch in boundary["requested_totals"]:
            rec = _ok_record(tags.get(f"boundary_total_{epoch}"))
            val = api.raw_total(rec) if rec is not None else None
            boundary["totals"][epoch] = val if _is_int(val) else None
        for epoch in boundary["requested_item_epochs"]:
            rec = _ok_record(tags.get(f"boundary_items_{epoch}"))
            if rec is None:
                continue
            items = api.raw_items(rec)
            ids_i, dates_i = _items_ids_dates(items)
            payload = rec.get("response") if isinstance(rec.get("response"), dict) else {}
            boundary["items"][epoch] = {
                "question_ids": ids_i,
                "creation_dates": [d for d in dates_i if d is not None],
                "has_more": bool(payload.get("has_more")),
                "request_seq": rec.get("seq"),
                "timestamp": rec.get("ts"),
                "status_code": rec.get("status_code"),
                "quota_max": rec.get("quota_max"),
                "quota_remaining": rec.get("quota_remaining"),
            }
    elif boundary_tags_present and not diagnostics_enabled:
        # Pipeline never runs boundary calls when diagnostics are disabled;
        # a ledger containing them is then inconsistent with settings.
        boundary = calls["boundary"]
        boundary["requested_totals"] = [int(e) for e in config.BOUNDARY_TOTAL_EPOCHS]
        boundary["requested_item_epochs"] = [int(e) for e in config.BOUNDARY_ITEM_PROBE_EPOCHS]
        for epoch in boundary["requested_totals"]:
            rec = _ok_record(tags.get(f"boundary_total_{epoch}"))
            boundary["totals"][epoch] = api.raw_total(rec) if rec is not None else None
        for epoch in boundary["requested_item_epochs"]:
            rec = _ok_record(tags.get(f"boundary_items_{epoch}"))
            if rec is None:
                continue
            items = api.raw_items(rec)
            ids_i, dates_i = _items_ids_dates(items)
            payload = rec.get("response") if isinstance(rec.get("response"), dict) else {}
            boundary["items"][epoch] = {
                "question_ids": ids_i,
                "creation_dates": [d for d in dates_i if d is not None],
                "has_more": bool(payload.get("has_more")),
                "request_seq": rec.get("seq"),
                "timestamp": rec.get("ts"),
                "status_code": rec.get("status_code"),
                "quota_max": rec.get("quota_max"),
                "quota_remaining": rec.get("quota_remaining"),
            }

    calls["api_status"] = api.derive_api_status(ledger)
    return calls


def load_ledger(ledger_path: Path) -> list[dict[str, Any]]:
    ledger: list[dict[str, Any]] = []
    p = Path(ledger_path)
    if not p.exists():
        return ledger
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            ledger.append(json.loads(line))
    return ledger


def reconstruct_result(dep_dir: Path, ledger: list[dict[str, Any]] | str, *,
                       diagnostics_enabled: bool = True,
                       snapshot_date: str = config.QUERY_DATE,
                       mode: str = "live") -> dict[str, Any]:
    """Recompute analysis.analyse from the raw ledger and staged dependency."""
    dep = load_dependencies(Path(dep_dir))
    if isinstance(ledger, (str, Path)):
        ledger_res = load_ledger(Path(ledger))
    else:
        ledger_res = list(ledger)
    calls = reconstruct_calls(ledger_res, diagnostics_enabled=diagnostics_enabled,
                              ids=list(dep.ids) if dep.ids else [])
    quota_summary = api.summarize_quota(ledger_res, sleeps=None)
    return analysis.analyse(dep, calls, quota_summary, snapshot_date=snapshot_date, mode=mode)
