"""Sequential Stack Exchange API client, transports, and quota ledger.

One request at a time (the protocol fixes sequential calls, honours server
backoff and never parallelises traffic that shares a per-IP quota).  Every
attempt is appended to results/api_requests.jsonl as a raw response record so
results/audit_from_logs.py can recompute the whole experiment without network
access.

LiveTransport uses requests (which decompresses gzip automatically).  The
protocol fallback notes that curl can be substituted if requests fails on TLS
or proxy; that is recorded as a deviation in the result if it is ever needed
(fallback_curl_transport), but the live run here uses requests.
"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import requests
from loguru import logger

import config


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def canonical_request_key(path: str, params: dict[str, Any]) -> str:
    """Deterministic key for a fixture lookup: path + sorted query params."""
    rendered = "&".join(f"{key}={params[key]}" for key in sorted(params, key=str))
    return f"{path}?{rendered}"


@dataclass
class RawResponse:
    status_code: int
    content_encoding: str | None
    elapsed_ms: int
    payload: Any | None
    error: str | None = None
    body_prefix: str | None = None


class LiveTransport:
    """GET https://api.stackexchange.com/2.3/<path>?<params> with requests."""

    def __init__(self, timeout: float = config.HTTP_TIMEOUT_S,
                 user_agent: str = config.USER_AGENT) -> None:
        self.timeout = float(timeout)
        self.headers = {
            "User-Agent": user_agent,
            "Accept-Encoding": "gzip",
        }

    def __call__(self, path: str, params: dict[str, Any]) -> RawResponse:
        url = config.API_BASE + path.lstrip("/")
        t0 = time.perf_counter()
        try:
            resp = requests.get(url, params=params, headers=self.headers, timeout=self.timeout)
        except requests.RequestException as exc:
            elapsed = int((time.perf_counter() - t0) * 1000)
            return RawResponse(
                status_code=0,
                content_encoding=None,
                elapsed_ms=elapsed,
                payload=None,
                error=f"{type(exc).__name__}: {str(exc)[:300]}",
                body_prefix=None,
            )
        elapsed = int((time.perf_counter() - t0) * 1000)
        payload: Any | None = None
        error: str | None = None
        try:
            payload = resp.json()
        except ValueError as exc:
            error = f"json_decode_error:{type(exc).__name__}:{str(exc)[:200]}"
        return RawResponse(
            status_code=int(resp.status_code),
            content_encoding=resp.headers.get("Content-Encoding"),
            elapsed_ms=elapsed,
            payload=payload,
            error=error,
            body_prefix=(resp.text or "")[:600],
        )


class CurlTransport:
    """Fallback transport: curl -sSL -m <timeout> --compressed -w status/body."""

    def __init__(self, timeout: float = config.HTTP_TIMEOUT_S,
                 user_agent: str = config.USER_AGENT) -> None:
        self.timeout = float(timeout)
        self.curl = shutil.which("curl") or "curl"
        self.user_agent = user_agent

    def __call__(self, path: str, params: dict[str, Any]) -> RawResponse:
        url = config.API_BASE + path.lstrip("/")
        cmd = [
            self.curl, "-sSL", "-m", str(int(self.timeout)), "--compressed",
            "-A", self.user_agent,
            "-H", "Accept-Encoding: gzip",
            "-w", "\n__HTTP__%{http_code} __TIME__%{time_total} __ENC__%{content_type}\n",
            url,
        ]
        # curl --get --data-urlencode builds the query string safely.
        for key in sorted(params, key=str):
            cmd += ["--get", "--data-urlencode", f"{key}={params[key]}"]
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout + 10)
        except (subprocess.SubprocessError, OSError) as exc:
            elapsed = int((time.perf_counter() - t0) * 1000)
            return RawResponse(status_code=0, content_encoding=None, elapsed_ms=elapsed,
                               payload=None, error=f"curl:{type(exc).__name__}:{str(exc)[:300]}")
        elapsed = int((time.perf_counter() - t0) * 1000)
        out = proc.stdout or ""
        status = 0
        marker_idx = out.rfind("\n__HTTP__")
        body_text = out
        if marker_idx >= 0:
            body_text = out[:marker_idx]
            marker = out[marker_idx + 1:].strip()
            parts = marker.split()
            for part in parts:
                if part.startswith("__HTTP__"):
                    try:
                        status = int(part.split("__HTTP__", 1)[1])
                    except ValueError:
                        status = 0
        payload: Any | None = None
        error: str | None = None
        try:
            payload = json.loads(body_text)
        except json.JSONDecodeError as exc:
            error = f"curl_json_decode_error:{type(exc).__name__}:{str(exc)[:200]};rc={proc.returncode};stderr={proc.stderr[:200]}"
        return RawResponse(status_code=status, content_encoding="gzip-via-curl",
                           elapsed_ms=elapsed, payload=payload, error=error,
                           body_prefix=body_text[:600])


class FixtureTransport:
    """Offline transport used by tests/smoke runs; no network calls.

    responses maps canonical_request_key(path, params) -> RawResponse or a list
    of RawResponse (consumed in order, last entry repeated).
    """

    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = dict(responses)
        self._indices: dict[str, int] = {}
        self.calls: list[str] = []

    def __call__(self, path: str, params: dict[str, Any]) -> RawResponse:
        key = canonical_request_key(path, params)
        self.calls.append(key)
        if key not in self.responses:
            raise KeyError(f"fixture_no_response:{key}")
        entry = self.responses[key]
        if isinstance(entry, list):
            idx = self._indices.get(key, 0)
            self._indices[key] = idx + 1
            entry = entry[min(idx, len(entry) - 1)]
        if not isinstance(entry, RawResponse):
            raise TypeError(f"fixture entry must be RawResponse or list: {type(entry)}")
        return copy.deepcopy(entry)


class ApiFailure(Exception):
    def __init__(self, tag: str, reason: str, detail: str = "") -> None:
        self.tag = tag
        self.reason = reason
        self.detail = detail
        super().__init__(f"ApiFailure[{tag}] reason={reason} detail={detail}")


class QuotaFailure(Exception):
    def __init__(self, tag: str, detail: str = "") -> None:
        self.tag = tag
        self.reason = "quota_limit"
        self.detail = detail
        super().__init__(f"QuotaFailure[{tag}] detail={detail}")


def summarize_quota(ledger: list[dict[str, Any]],
                    sleeps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Aggregate the quota ledger; replay sleeps when they were not supplied."""
    attempts_by_tag: dict[str, int] = {}
    for rec in ledger:
        attempts_by_tag[rec["tag"]] = attempts_by_tag.get(rec["tag"], 0) + 1
    retries = sum(max(0, int(rec.get("attempt", 1)) - 1) for rec in ledger)
    quota_observed = []
    for rec in ledger:
        if rec.get("quota_remaining") is not None or rec.get("quota_max") is not None:
            quota_observed.append({
                "seq": rec["seq"],
                "tag": rec["tag"],
                "timestamp": rec["ts"],
                "status_code": rec["status_code"],
                "quota_max": rec.get("quota_max"),
                "quota_remaining": rec.get("quota_remaining"),
                "backoff": rec.get("backoff"),
            })
    qmax_values = [rec["quota_max"] for rec in ledger if rec.get("quota_max") is not None]
    qrem_values = [rec["quota_remaining"] for rec in ledger if rec.get("quota_remaining") is not None]
    quota_max_seen = max(qmax_values) if qmax_values else None
    quota_remaining_min = min(qrem_values) if qrem_values else None
    quota_remaining_first = qrem_values[0] if qrem_values else None
    quota_remaining_last = qrem_values[-1] if qrem_values else None

    if sleeps is None:
        sleeps = replay_sleeps(ledger)
    sleep_total = sum(float(item["seconds"]) for item in sleeps)

    return {
        "plan_quota_per_day": config.PLAN_QUOTA,
        "requests_made": len(ledger),
        "retries": retries,
        "attempts_by_tag": attempts_by_tag,
        "quota_max_seen": quota_max_seen,
        "quota_remaining_min": quota_remaining_min,
        "quota_remaining_first_observed": quota_remaining_first,
        "quota_remaining_last_observed": quota_remaining_last,
        "quota_remaining_observed": quota_observed,
        "sleeps": list(sleeps),
        "sleep_seconds_total": float(sleep_total),
        "quota_fields_note": (
            "filter=total responses contain only {\"total\": N} and omit wrapper quota fields; "
            "quota_max/quota_remaining are read from filter=default quota probes "
            "(quota_probe_start and quota_probe_end)"
        ),
        "quota_exhausted_flag": any(
            (rec.get("quota_remaining") == 0) for rec in ledger
        ),
    }


def replay_sleeps(ledger: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Recompute the client's sleeps from the ledger alone (audit parity)."""
    sleeps: list[dict[str, Any]] = []
    for rec in ledger:
        backoff = rec.get("backoff")
        ok = rec.get("ok") is True
        if ok:
            if backoff is not None:
                wait = max(0.0, float(backoff)) + 1.0
                if wait <= config.MAX_BACKOFF_WAIT_S:
                    sleeps.append({"tag": rec["tag"], "seconds": float(wait), "reason": "server_backoff"})
            continue
        # Quota failure aborts without retry sleep.
        payload = rec.get("response") if isinstance(rec.get("response"), dict) else {}
        err_text = (str(rec.get("error") or "") + " " + str(payload.get("error_name") or "")).lower()
        quota_like = rec.get("quota_remaining") == 0 or "quota" in err_text or "throttle" in err_text
        if quota_like:
            continue
        attempt = int(rec.get("attempt", 1))
        if attempt < config.MAX_ATTEMPTS:
            if backoff is not None:
                wait = max(0.0, float(backoff)) + 1.0
                reason = "server_backoff"
            else:
                waits = config.RETRY_WAITS_S
                wait = float(waits[min(attempt - 1, len(waits) - 1)])
                reason = "retry_wait"
            if wait <= config.MAX_BACKOFF_WAIT_S:
                sleeps.append({"tag": rec["tag"], "seconds": float(wait), "reason": reason})
    return sleeps


class ApiClient:
    """One request at a time; retries up to three attempts; writes raw ledger."""

    def __init__(self,
                 transport: Callable[[str, dict[str, Any]], RawResponse],
                 ledger_path: Path | None = None,
                 now_fn: Callable[[], datetime] | None = None,
                 sleep_fn: Callable[[float], None] = time.sleep,
                 quota_limit: int = config.PLAN_QUOTA,
                 max_attempts: int = config.MAX_ATTEMPTS,
                 retry_waits: tuple[float, ...] = config.RETRY_WAITS_S,
                 max_backoff_wait_s: float = config.MAX_BACKOFF_WAIT_S) -> None:
        self.transport = transport
        self.ledger_path = Path(ledger_path) if ledger_path is not None else None
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self.sleep_fn = sleep_fn
        self.quota_limit = int(quota_limit)
        self.max_attempts = int(max_attempts)
        self.retry_waits = tuple(float(w) for w in retry_waits)
        self.max_backoff_wait_s = float(max_backoff_wait_s)

        self.ledger: list[dict[str, Any]] = []
        self.requests_made = 0
        self.retries = 0
        self.sleeps: list[dict[str, Any]] = []
        self.sleep_seconds_total = 0.0
        self.quota_exhausted = False
        self.fatal_reason: str | None = None
        self._file = None
        if self.ledger_path is not None:
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            self._file = self.ledger_path.open("w", encoding="utf-8")

    # ---- timestamps ---------------------------------------------------------
    def _timestamp(self) -> str:
        now = self.now_fn()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # ---- sleep --------------------------------------------------------------
    def _sleep(self, tag: str, seconds: float, reason: str) -> None:
        seconds = float(seconds)
        self.sleeps.append({"tag": tag, "seconds": seconds, "reason": reason})
        self.sleep_seconds_total += seconds
        self.sleep_fn(seconds)

    # ---- ledger -------------------------------------------------------------
    def _append(self, rec: dict[str, Any]) -> None:
        self.ledger.append(rec)
        if self._file is not None:
            self._file.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            self._file.flush()

    def close(self) -> None:
        if self._file is not None:
            try:
                self._file.flush()
                self._file.close()
            finally:
                self._file = None

    # ---- one request --------------------------------------------------------
    def call(self, path: str, params: dict[str, Any], *, tag: str,
             expect: str, is_last_call: bool = False) -> dict[str, Any]:
        """Make one request (with retries).  Returns the successful ledger record."""
        if self.quota_exhausted:
            raise QuotaFailure(tag, "quota_remaining reached 0 before a required call")
        if self.requests_made >= self.quota_limit:
            raise QuotaFailure(tag, f"requests_made reached the plan quota {self.quota_limit} before a required call")

        url = config.API_BASE + path.lstrip("/")
        params_norm = {str(k): params[k] for k in sorted(params, key=str)}
        last_error = ""

        for attempt in range(1, self.max_attempts + 1):
            ts = self._timestamp()
            try:
                resp = self.transport(path, params_norm)
            except Exception as exc:  # transport-level failure (DNS/TLS/timeout/fixture miss)
                resp = RawResponse(status_code=0, content_encoding=None, elapsed_ms=0,
                                   payload=None, error=f"{type(exc).__name__}: {str(exc)[:300]}")

            self.requests_made += 1

            payload = resp.payload if isinstance(resp.payload, dict) else None
            wrapper_keys = sorted(payload.keys()) if isinstance(payload, dict) else []
            raw_total = payload.get("total") if isinstance(payload, dict) else None
            total_field = raw_total if _is_int(raw_total) else None
            qmax = payload.get("quota_max") if isinstance(payload, dict) and _is_int(payload.get("quota_max")) else None
            qrem = payload.get("quota_remaining") if isinstance(payload, dict) and _is_int(payload.get("quota_remaining")) else None
            raw_backoff = payload.get("backoff") if isinstance(payload, dict) else None
            backoff = raw_backoff if _is_number(raw_backoff) else None

            payload_error: str | None = None
            if isinstance(payload, dict) and (
                "error_id" in payload or "error_name" in payload or "error_message" in payload
            ):
                parts = []
                if "error_id" in payload:
                    parts.append(f"error_id={payload.get('error_id')}")
                if "error_name" in payload:
                    parts.append(f"error_name={payload.get('error_name')}")
                if "error_message" in payload:
                    parts.append(f"error_message={str(payload.get('error_message'))[:200]}")
                payload_error = "; ".join(parts)

            error_text = resp.error or payload_error
            if resp.error and payload_error:
                error_text = f"{resp.error} | {payload_error}"

            ok = (resp.status_code == 200
                  and isinstance(payload, dict)
                  and payload.get("error_id") is None
                  and (total_field is not None and total_field >= 0 if expect == "total"
                       else isinstance(payload.get("items"), list) if expect == "items"
                       else False))

            rec: dict[str, Any] = {
                "seq": len(self.ledger) + 1,
                "tag": tag,
                "ts": ts,
                "url": url,
                "path": path,
                "params": params_norm,
                "attempt": attempt,
                "expect": expect,
                "status_code": int(resp.status_code),
                "content_encoding": resp.content_encoding,
                "elapsed_ms": int(resp.elapsed_ms),
                "wrapper_keys": wrapper_keys,
                "total": total_field,
                "backoff": backoff,
                "quota_max": qmax,
                "quota_remaining": qrem,
                "error": error_text,
                "ok": bool(ok),
                "response": payload,
            }
            if resp.body_prefix and not ok:
                rec["body_prefix"] = resp.body_prefix[:600]
            self._append(rec)

            if ok:
                if qrem == 0:
                    self.quota_exhausted = True
                if backoff is not None:
                    wait = max(0.0, float(backoff)) + 1.0
                    if wait > self.max_backoff_wait_s:
                        self.fatal_reason = "backoff_unresolved"
                        raise ApiFailure(tag, "backoff_unresolved",
                                         f"successful response carried backoff={backoff} (wait {wait}s > cap {self.max_backoff_wait_s}s)")
                    self._sleep(tag, wait, "server_backoff")
                return rec

            last_error = error_text or f"status={resp.status_code};expect={expect};expected_fields_missing"
            payload_err_lower = (payload_error or "").lower()
            quota_like = (qrem == 0
                          or "quota" in payload_err_lower
                          or "throttle" in payload_err_lower
                          or "backoff" in payload_err_lower and qrem == 0)
            if quota_like:
                self.quota_exhausted = True
                self.fatal_reason = "quota_exhaustion"
                raise ApiFailure(tag, "quota_exhaustion", last_error)

            if attempt < self.max_attempts:
                self.retries += 1
                if backoff is not None:
                    wait = max(0.0, float(backoff)) + 1.0
                    reason = "server_backoff"
                else:
                    wait = float(self.retry_waits[min(attempt - 1, len(self.retry_waits) - 1)])
                    reason = "retry_wait"
                if wait > self.max_backoff_wait_s:
                    self.fatal_reason = "backoff_unresolved"
                    raise ApiFailure(tag, "backoff_unresolved",
                                     f"failed response carried backoff={backoff} (wait {wait}s > cap)")
                self._sleep(tag, wait, reason)
                continue

            self.fatal_reason = "api_request_failure"
            raise ApiFailure(tag, "api_request_failure", last_error)

        # Defensive: loop always returns or raises.
        self.fatal_reason = "api_request_failure"
        raise ApiFailure(tag, "api_request_failure", last_error or "attempts exhausted")


# ---------------------------------------------------------------------------
# Post-hoc API status derived from the raw ledger (shared by live run + audit)
# ---------------------------------------------------------------------------
def raw_record_ok(rec: dict[str, Any]) -> bool:
    """Recompute success from the raw response record, not from rec['ok']."""
    if rec.get("status_code") != 200:
        return False
    payload = rec.get("response")
    if not isinstance(payload, dict):
        return False
    if payload.get("error_id") is not None:
        return False
    expect = rec.get("expect")
    if expect == "total":
        total = payload.get("total")
        return _is_int(total) and total >= 0
    if expect == "items":
        return isinstance(payload.get("items"), list)
    return False


def raw_total(rec: dict[str, Any]) -> int | None:
    payload = rec.get("response")
    if isinstance(payload, dict) and _is_int(payload.get("total")):
        return int(payload["total"])
    return None


def raw_items(rec: dict[str, Any]) -> list[Any]:
    payload = rec.get("response")
    if isinstance(payload, dict) and isinstance(payload.get("items"), list):
        return list(payload["items"])
    return []


CORE_REQUIRED_TAGS = (
    "quota_probe_start",
    "preflight_pair_total",
    "preflight_nonexistent_total",
    "preflight_artificial_total",
    "total_1711927986",
    "total_1712358659",
    "total_1712423280",
    "total_1712475834",
    "batch_A",
    "batch_B",
    "quota_probe_end",
)


def derive_api_status(ledger: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministic API status from the raw ledger alone.

    failed = any attempted tag with no successful response, any core required
    tag missing, or any unresolved server backoff (> cap); quota_failure marks
    quota exhaustion/limit-derived failures.
    """
    by_tag: dict[str, list[dict[str, Any]]] = {}
    first_seq: dict[str, int] = {}
    for rec in ledger:
        tag = rec.get("tag", "")
        by_tag.setdefault(tag, []).append(rec)
        seq = int(rec.get("seq", 0))
        first_seq[tag] = min(first_seq.get(tag, seq), seq)

    attempted = sorted(by_tag, key=lambda t: (first_seq[t], t))
    ok_tags = {tag for tag, recs in by_tag.items() if any(raw_record_ok(r) for r in recs)}

    # Conditional expected tags derived from what the ledger shows.
    p1_ok = next((r for r in by_tag.get("preflight_pair_total", []) if raw_record_ok(r)), None)
    p2_ok = next((r for r in by_tag.get("preflight_nonexistent_total", []) if raw_record_ok(r)), None)
    p1_total = raw_total(p1_ok) if p1_ok is not None else None
    p2_total = raw_total(p2_ok) if p2_ok is not None else None
    method: str | None = None
    if p1_total == 2 and p2_total == 0:
        method = "filter_total"
    else:
        p1b_ok = next((r for r in by_tag.get("preflight_pair_default", []) if raw_record_ok(r)), None)
        p2b_ok = next((r for r in by_tag.get("preflight_nonexistent_default", []) if raw_record_ok(r)), None)
        if p1b_ok is not None and p2b_ok is not None:
            ids1 = [int(it["question_id"]) for it in raw_items(p1b_ok)
                    if isinstance(it, dict) and _is_int(it.get("question_id"))]
            ids2 = [int(it["question_id"]) for it in raw_items(p2b_ok)
                    if isinstance(it, dict) and _is_int(it.get("question_id"))]
            if len(raw_items(p1b_ok)) == 2 and set(ids1) == set(config.CALIBRATION_PAIR_IDS) \
                    and len(raw_items(p2b_ok)) == 0:
                method = "filter_default_items"

    p3_ok = next((r for r in by_tag.get("preflight_artificial_total", []) if raw_record_ok(r)), None)
    p3_total = raw_total(p3_ok) if p3_ok is not None else None

    required_tags = list(CORE_REQUIRED_TAGS)
    if method == "filter_default_items":
        required_tags += ["preflight_pair_default", "preflight_nonexistent_default"]
    if _is_int(p3_total) and p3_total > 0:
        required_tags.append("artificial_post_details")

    missing_required = [tag for tag in required_tags if tag not in ok_tags]
    failed_tags = [tag for tag in attempted if tag not in ok_tags]

    unresolved_backoff_tags = []
    unresolved_backoff_detail = None
    for tag, recs in by_tag.items():
        for rec in recs:
            backoff = rec.get("backoff")
            if _is_number(backoff) and max(0.0, float(backoff)) + 1.0 > config.MAX_BACKOFF_WAIT_S:
                unresolved_backoff_tags.append(tag)
                unresolved_backoff_detail = f"tag={tag} backoff={backoff} wait={float(backoff) + 1.0}s"
                break
    unresolved_backoff_tags = sorted(set(unresolved_backoff_tags), key=lambda t: first_seq.get(t, 0))

    failed = bool(failed_tags or missing_required or unresolved_backoff_tags)

    api_failure = None
    quota_failure = False
    if failed:
        kind = None
        tag_for_failure = None
        detail = None
        if unresolved_backoff_tags:
            tag_for_failure = unresolved_backoff_tags[0]
            kind = "backoff_unresolved"
            detail = unresolved_backoff_detail
        elif failed_tags:
            tag_for_failure = failed_tags[0]  # earliest attempted failing tag by seq
            recs = by_tag[tag_for_failure]
            last = recs[-1]
            payload = last.get("response") if isinstance(last.get("response"), dict) else {}
            err_text = (str(last.get("error") or "") + " " + str(payload.get("error_name") or "")).lower()
            qrem = last.get("quota_remaining")
            if qrem == 0 or "quota" in err_text or "throttle" in err_text:
                kind = "quota_exhaustion"
                quota_failure = True
            else:
                kind = "api_request_failure"
            detail = (f"tag={tag_for_failure} attempt={last.get('attempt')} "
                      f"status={last.get('status_code')} error={str(last.get('error') or '')[:120]}")
        else:
            tag_for_failure = missing_required[0]
            qrem_zero = any(rec.get("quota_remaining") == 0 for rec in ledger)
            over_limit = len(ledger) >= config.PLAN_QUOTA
            if qrem_zero or over_limit:
                kind = "quota_limit" if over_limit and not qrem_zero else "quota_exhaustion"
                quota_failure = True
            else:
                kind = "api_request_failure"
            detail = f"tag={tag_for_failure} no observed successful response in ledger"
        api_failure = {"tag": tag_for_failure, "kind": kind, "detail": detail}

    return {
        "failed": failed,
        "quota_failure": quota_failure,
        "api_failure": api_failure,
        "attempted_tags": attempted,
        "ok_tags": [tag for tag in attempted if tag in ok_tags],
        "failed_tags": failed_tags,
        "missing_required_tags": missing_required,
        "unresolved_backoff_tags": unresolved_backoff_tags,
        "requests_made": len(ledger),
        "preflight_id_batch_method_from_ledger": method,
    }
