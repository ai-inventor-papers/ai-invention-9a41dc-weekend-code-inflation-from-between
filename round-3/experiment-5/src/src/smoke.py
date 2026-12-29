"""Offline synthetic fixtures for unit tests and the small smoke run.

No network traffic is involved: all responses are constructed RawResponse
objects keyed by api.canonical_request_key(path, params).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import api
import config


def raw200(payload: Any, elapsed_ms: int = 25, content_encoding: str | None = "gzip") -> api.RawResponse:
    return api.RawResponse(status_code=200, content_encoding=content_encoding,
                           elapsed_ms=elapsed_ms, payload=payload, error=None)


def raw_err(status_code: int = 500, payload: Any | None = None, error: str | None = "simulated_http_error") -> api.RawResponse:
    return api.RawResponse(status_code=status_code, content_encoding=None, elapsed_ms=40,
                           payload=payload, error=error)


def total_ok(total: int, quota_remaining: int | None = None, quota_max: int | None = None,
             backoff: int | float | None = None) -> api.RawResponse:
    payload: dict[str, Any] = {"total": int(total)}
    if quota_remaining is not None:
        payload["quota_remaining"] = int(quota_remaining)
    if quota_max is not None:
        payload["quota_max"] = int(quota_max)
    if backoff is not None:
        payload["backoff"] = backoff
    return raw200(payload)


def items_ok(items: list[dict[str, Any]], has_more: bool = False,
              quota_remaining: int | None = None, quota_max: int | None = None,
              backoff: int | float | None = None, extra: dict[str, Any] | None = None) -> api.RawResponse:
    payload: dict[str, Any] = {"items": list(items), "has_more": bool(has_more)}
    if quota_remaining is not None:
        payload["quota_remaining"] = int(quota_remaining)
    if quota_max is not None:
        payload["quota_max"] = int(quota_max)
    if backoff is not None:
        payload["backoff"] = backoff
    if extra:
        payload.update(extra)
    return raw200(payload)


def key(path: str, params: dict[str, Any]) -> str:
    return api.canonical_request_key(path, params)


QUOTA_PROBE_PATH = "questions/1509657"
QUOTA_PROBE_PARAMS = {"site": config.SITE, "filter": "default", "pagesize": 1}
PREFLIGHT_PAIR_PATH = "questions/1509657;1509701"
PREFLIGHT_NONEXISTENT_PATH = "questions/2000000000"
PREFLIGHT_ARTIFICIAL_PATH = "questions/1000000001;1000000010"
PREFLIGHT_ARTIFICIAL_IDS = [1000000001, 1000000010]

BOUNDARY_E1_ITEMS = [
    {"question_id": 1509643, "creation_date": 1712348497},
    {"question_id": 1509642, "creation_date": 1712348490},
    {"question_id": 1509641, "creation_date": 1712348480},
]
BOUNDARY_E1_PLUS_ITEMS = [
    {"question_id": 1509657, "creation_date": 1712358659},
    {"question_id": 1509643, "creation_date": 1712348497},
    {"question_id": 1509642, "creation_date": 1712348490},
]


def default_boundary_totals(observed: dict[int, int]) -> dict[int, int]:
    E0, E1, E2, C = config.EPOCHS
    return {
        E0 - 1: int(observed[E0]),
        E0 + 1: int(observed[E0]),
        E1 - 1: int(observed[E1]) - 1,
        E1 + 1: int(observed[E1]) + 1,
        E2 + 1: int(observed[E2]) + 1,
        C - 1: int(observed[C]),
    }


def default_boundary_items() -> dict[int, dict[str, Any]]:
    E1, E2 = config.EXPECTED_E1, config.EXPECTED_E2
    return {
        E1: {"items": BOUNDARY_E1_ITEMS, "has_more": True, "page": 1},
        E1 + 1: {"items": BOUNDARY_E1_PLUS_ITEMS, "has_more": True, "page": 1},
    }


def base_filter_total_responses(
    dep: Any,
    observed: dict[int, int] | None = None,
    t_a: int = 98,
    t_b: int = 97,
    diagnostics: bool = False,
    boundary_totals: dict[int, int] | None = None,
    boundary_items: dict[int, dict[str, Any]] | None = None,
    p1_total: int = 2,
    p2_total: int = 0,
    p3_total: int = 0,
    quota_remaining_start: int = 177,
    quota_remaining_end: int = 159,
) -> dict[str, Any]:
    """Build the complete fixture lookup for a filter=total run."""
    obs = dict(config.REFERENCE_TOTALS) if observed is None else dict(observed)
    ids = list(dep.ids)
    responses: dict[str, Any] = {}

    # quota probes share one canonical request key: consumed twice (start, end)
    probe_payload_start = {"items": [{"question_id": 1509657, "creation_date": config.EXPECTED_E1}],
                           "quota_max": 300, "quota_remaining": quota_remaining_start, "has_more": False}
    probe_payload_end = {"items": [{"question_id": 1509657, "creation_date": config.EXPECTED_E1}],
                         "quota_max": 300, "quota_remaining": quota_remaining_end, "has_more": False}
    responses[key(QUOTA_PROBE_PATH, QUOTA_PROBE_PARAMS)] = [
        raw200(probe_payload_start, elapsed_ms=18),
        raw200(probe_payload_end, elapsed_ms=16),
    ]

    responses[key(PREFLIGHT_PAIR_PATH, {"site": config.SITE, "filter": "total"})] = total_ok(p1_total)
    responses[key(PREFLIGHT_NONEXISTENT_PATH, {"site": config.SITE, "filter": "total"})] = total_ok(p2_total)
    responses[key(PREFLIGHT_ARTIFICIAL_PATH, {"site": config.SITE, "filter": "total"})] = total_ok(p3_total)

    for epoch in config.EPOCHS:
        responses[key("questions", {"site": config.SITE, "filter": "total", "todate": str(epoch)})] = total_ok(int(obs[epoch]))

    path_a = "questions/" + ";".join(str(i) for i in ids[: config.AUDIT_N // 2])
    path_b = "questions/" + ";".join(str(i) for i in ids[config.AUDIT_N // 2:])
    responses[key(path_a, {"site": config.SITE, "filter": "total"})] = total_ok(int(t_a))
    responses[key(path_b, {"site": config.SITE, "filter": "total"})] = total_ok(int(t_b))

    if diagnostics:
        bt = default_boundary_totals(obs) if boundary_totals is None else dict(boundary_totals)
        for epoch, total in bt.items():
            responses[key("questions", {"site": config.SITE, "filter": "total", "todate": str(epoch)})] = total_ok(int(total))
        bi = default_boundary_items() if boundary_items is None else dict(boundary_items)
        for epoch, spec in bi.items():
            params = {
                "site": config.SITE,
                "filter": "default",
                "todate": str(epoch),
                "sort": "creation",
                "order": "desc",
                "pagesize": config.BOUNDARY_ITEM_PROBE_PAGESIZE,
            }
            responses[key("questions", params)] = items_ok(
                list(spec.get("items") or []), has_more=bool(spec.get("has_more", False)),
                extra={"page": int(spec.get("page", 1))},
            )
    return responses


def fallback_keys(dep: Any, p1_total: int = 2, p2_total: int = 1,
                  p1b_items: list[dict[str, Any]] | None = None,
                  p2b_items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Add filter=default preflight responses that select the fallback method."""
    if p1b_items is None:
        p1b_items = [
            {"question_id": 1509657, "creation_date": config.EXPECTED_E1},
            {"question_id": 1509701, "creation_date": config.EXPECTED_E2},
        ]
    if p2b_items is None:
        p2b_items = []
    return {
        key(PREFLIGHT_PAIR_PATH, {"site": config.SITE, "filter": "default", "pagesize": 100}): items_ok(p1b_items, has_more=False),
        key(PREFLIGHT_NONEXISTENT_PATH, {"site": config.SITE, "filter": "default", "pagesize": 100}): items_ok(p2b_items, has_more=False),
    }


def batch_fallback_responses(dep: Any, t_a: int = 100, t_b: int = 97) -> dict[str, Any]:
    ids = list(dep.ids)
    ids_a = ids[: config.AUDIT_N // 2]
    ids_b = ids[config.AUDIT_N // 2:]
    path_a = "questions/" + ";".join(str(i) for i in ids_a)
    path_b = "questions/" + ";".join(str(i) for i in ids_b)
    params = {"site": config.SITE, "filter": "default", "pagesize": 100}
    out: dict[str, Any] = {}
    out[key(path_a, params)] = items_ok([{"question_id": q} for q in ids_a[:t_a]], has_more=False,
                                        quota_remaining=None)
    out[key(path_b, params)] = items_ok([{"question_id": q} for q in ids_b[:t_b]], has_more=False)
    return out


def artificial_details_key() -> str:
    return key(PREFLIGHT_ARTIFICIAL_PATH, {"site": config.SITE, "filter": "default", "pagesize": 100})


def artificial_items_ok(items: list[dict[str, Any]]) -> api.RawResponse:
    return items_ok(items, has_more=False)


# ---------------------------------------------------------------------------
# Named scenarios used by tests and the smoke run
# ---------------------------------------------------------------------------
def scenario_supported_smoke(dep: Any) -> dict[str, Any]:
    """Supported verdict, k=5 (batch totals 98,97), with boundary diagnostics on."""
    responses = base_filter_total_responses(dep, t_a=98, t_b=97, diagnostics=True)
    return responses


def scenario_supported_k3(dep: Any) -> dict[str, Any]:
    return base_filter_total_responses(dep, t_a=100, t_b=97, diagnostics=False)


def scenario_supported_k5(dep: Any) -> dict[str, Any]:
    return base_filter_total_responses(dep, t_a=98, t_b=97, diagnostics=False)


def scenario_not_supported_k15(dep: Any) -> dict[str, Any]:
    return base_filter_total_responses(dep, t_a=95, t_b=90, diagnostics=False)


def scenario_totals_mismatch(dep: Any) -> dict[str, Any]:
    obs = dict(config.REFERENCE_TOTALS)
    obs[config.EXPECTED_C] = 408151
    return base_filter_total_responses(dep, observed=obs, t_a=98, t_b=97, diagnostics=False)


def scenario_missing_total(dep: Any) -> dict[str, Any]:
    responses = base_filter_total_responses(dep, t_a=98, t_b=97, diagnostics=False)
    epoch = config.EXPECTED_C
    k = key("questions", {"site": config.SITE, "filter": "total", "todate": str(epoch)})
    responses[k] = [raw_err(status_code=500), raw_err(status_code=500), raw_err(status_code=500)]
    return responses


def scenario_quota_exhaustion(dep: Any) -> dict[str, Any]:
    responses = base_filter_total_responses(dep, t_a=98, t_b=97, diagnostics=False)
    # quota_probe_start returns quota_remaining=0 on a successful items probe
    probe_payload = {"items": [{"question_id": 1509657, "creation_date": config.EXPECTED_E1}],
                     "quota_max": 300, "quota_remaining": 0, "has_more": False}
    responses[key(QUOTA_PROBE_PATH, QUOTA_PROBE_PARAMS)] = [raw200(probe_payload, elapsed_ms=18)]
    return responses


def scenario_batch_malformed(dep: Any) -> dict[str, Any]:
    return base_filter_total_responses(dep, t_a=101, t_b=97, diagnostics=False)


def scenario_wrong_date(dep: Any) -> dict[str, Any]:
    return base_filter_total_responses(dep, t_a=98, t_b=97, diagnostics=False)


def scenario_endpoint_unresolved(dep: Any) -> dict[str, Any]:
    responses = base_filter_total_responses(dep, p1_total=2, p2_total=1, t_a=100, t_b=97, diagnostics=False)
    # fallback exists in ledger but fails its length/ids expectations
    responses.update(fallback_keys(dep, p1_total=2, p2_total=1,
                                   p1b_items=[{"question_id": 1509657, "creation_date": config.EXPECTED_E1}],
                                   p2b_items=[]))
    return responses


def scenario_fallback_supported(dep: Any) -> dict[str, Any]:
    responses = base_filter_total_responses(dep, p1_total=2, p2_total=1, diagnostics=False)
    responses.update(fallback_keys(dep, p1_total=2, p2_total=1))
    responses.update(batch_fallback_responses(dep, t_a=100, t_b=97))
    return responses


def scenario_retry_then_success(dep: Any) -> dict[str, Any]:
    responses = base_filter_total_responses(dep, t_a=98, t_b=97, diagnostics=False)
    epoch = config.EXPECTED_E0
    k = key("questions", {"site": config.SITE, "filter": "total", "todate": str(epoch)})
    responses[k] = [raw_err(status_code=500), total_ok(config.REFERENCE_TOTALS[epoch])]
    return responses


def scenario_artificial_conflict(dep: Any) -> dict[str, Any]:
    responses = base_filter_total_responses(dep, p3_total=1, t_a=98, t_b=97, diagnostics=False)
    responses[artificial_details_key()] = artificial_items_ok([
        {"question_id": 1000000001, "creation_date": 1712400000, "title": "synthetic inside cutoff"},
    ])
    return responses


def scenario_artificial_outside_cutoff(dep: Any) -> dict[str, Any]:
    responses = base_filter_total_responses(dep, p3_total=1, t_a=98, t_b=97, diagnostics=False)
    responses[artificial_details_key()] = artificial_items_ok([
        {"question_id": 1000000001, "creation_date": 1712475900, "title": "synthetic after cutoff"},
    ])
    return responses


def fixture_now_2026_12_29() -> datetime:
    return datetime(2026, 12, 29, 21, 15, 0, tzinfo=timezone.utc)


def fixture_now_2026_12_30() -> datetime:
    return datetime(2026, 12, 30, 0, 5, 0, tzinfo=timezone.utc)
