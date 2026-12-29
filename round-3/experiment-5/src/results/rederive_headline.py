#!/usr/bin/env python3
"""Independent raw-ledger re-derivation of the headline, ranges and gate claims.

This is a deliberately separate, stdlib-only code path.  It reads the raw API
ledger and the staged dependency files directly and does not import the
pipeline, analysis, reconstruction, configuration or scipy quantiles.  The
binomial and hypergeometric 95% central intervals are computed with exact
rational probabilities (fractions.Fraction), not scipy.stats.ppf.

Run from the workspace root:  .venv/bin/python results/rederive_headline.py
Writes: results/rederive_headline.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
DEP = ROOT / "dep" / "results"
LOG = ROOT / "logs" / "run.log"

# Protocol constants (typed independently here, not imported from src/config.py).
D_EXPECTED = 414451
WEEKDAY_EXPECTED = 309157
WEEKEND_EXPECTED = 105294
E0, E1, E2, C = 1711927986, 1712358659, 1712423280, 1712475834
LABELS = ("E0", "E1", "E2", "C")
EPOCHS = (E0, E1, E2, C)
REFERENCE_TOTALS = {"E0": 407973, "E1": 408122, "E2": 408136, "C": 408150}
QUERY_DATE = "2026-12-29"
PLAN_QUOTA = 300
SEED = 20261229
AUDIT_N = 200
AGREE_MIN = 190
EXPECTED_FINGERPRINT = "8803a2b9eb8f74fef68e9abfa8149eeac0a90fa9f77549baf2dc77663b683c0d"
EXPECTED_DEP_SHA256 = {
    "data_summary.json": "983c34a0f33def7c1018aa69368f512d1000782407d8c49ea0b9f66beff9fecc",
    "archive_identity.json": "c75918d3abeb3f8c6d3d71e18215464ad924c4d958cc5519416ec76ba5f99894",
    "calibration_live_api_probe.json": "49e552c11a3dbe274213e080272bf9df754c79965dd83a2b24d0317b6d9cf546",
    "parser_audit.csv": "337d75a33d92a974aa9e41d8e0765c47418480d481d9614d7015fb3f599db942",
    "parser_audit.json": "e6ba0bb01fa3acf5e60e1e6e8392cca357407b332ed827ff8ad59b0aa8fe8936",
}
EXPECTED_ARCHIVE = {
    "name": "askubuntu.com.7z",
    "size": 1071610861,
    "sha1": "15102a3bfa4578cd67ed34df8952ed5064184c7a",
    "mtime": str(C),
}
EXPECTED_TAG_SET = {
    "quota_probe_start", "quota_probe_end",
    "preflight_pair_total", "preflight_nonexistent_total", "preflight_artificial_total",
    *(f"total_{e}" for e in EPOCHS),
    "batch_A", "batch_B",
    "boundary_total_1711927985", "boundary_total_1711927987",
    "boundary_total_1712358658", "boundary_total_1712358660",
    "boundary_total_1712423281", "boundary_total_1712475833",
    "boundary_items_1712358659", "boundary_items_1712358660",
}
BOUNDARY_TOTAL_TAGS = {
    "boundary_total_1711927985": 1711927985,
    "boundary_total_1711927987": 1711927987,
    "boundary_total_1712358658": 1712358658,
    "boundary_total_1712358660": 1712358660,
    "boundary_total_1712423281": 1712423281,
    "boundary_total_1712475833": 1712475833,
}
EXPECTED_GATE_NAMES = (
    "dependency_integrity_gate", "api_completion_gate", "endpoint_semantics_gate",
    "artificial_post_gate", "date_gate", "structure_gate", "totals_gate",
    "arithmetic_gate", "reference_arithmetic_gate", "sample_gate", "quota_gate",
    "todate_semantics_diagnostic",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_plain_int(value) -> bool:
    return type(value) is int


def utc_date(ts: str) -> str:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).date().isoformat()


def close(a, b, tol: float = 1e-9) -> bool:
    return abs(float(a) - float(b)) <= tol


def rational_stats(pmf: list[Fraction], alpha_low: Fraction, alpha_high: Fraction, k_obs: int):
    """Exact CDF quantiles and tails from a rational pmf over consecutive integers."""
    cdf = []
    running = Fraction(0)
    for prob in pmf:
        running += prob
        cdf.append(running)
    L = next(i for i, value in enumerate(cdf) if value >= alpha_low)
    U = next(i for i, value in enumerate(cdf) if value >= alpha_high)
    coverage = cdf[U] - (cdf[L - 1] if L > 0 else Fraction(0))
    pmf_at_k = pmf[k_obs]
    le_k = cdf[k_obs]
    ge_k = 1 - (cdf[k_obs - 1] if k_obs > 0 else Fraction(0))
    return {
        "L": L, "U": U,
        "coverage_of_integer_interval": float(coverage),
        "pmf_sum_is_one": running == 1,
        "pmf_at_k": float(pmf_at_k),
        "P_K_le_k": float(le_k),
        "P_K_ge_k": float(ge_k),
    }


def main() -> dict:
    ledger_text = (RESULTS / "api_requests.jsonl").read_text(encoding="utf-8")
    ledger = [json.loads(line) for line in ledger_text.splitlines() if line.strip()]
    records_by_tag = {r["tag"]: r for r in ledger if "tag" in r}

    def response_total(record):
        resp = record.get("response") if isinstance(record, dict) else None
        if isinstance(resp, dict):
            return resp.get("total")
        return None

    raw_total_consistent = all(
        r.get("total") == response_total(r) for r in ledger
    )

    census_observed = [response_total(records_by_tag[f"total_{e}"]) for e in EPOCHS]
    totals_are_integers = all(is_plain_int(v) for v in census_observed)
    totals_monotone = all(census_observed[i] <= census_observed[i + 1]
                          for i in range(len(census_observed) - 1))
    residuals = {label: (obs - REFERENCE_TOTALS[label]
                        if is_plain_int(obs) and is_plain_int(REFERENCE_TOTALS[label])
                        else None)
                 for label, obs in zip(LABELS, census_observed)}
    totals_match = all(residuals[label] == 0 for label in LABELS)

    # ---- staged dependency files: read bytes/hashes and raw content ----
    dep_bytes = {}
    dep_hashes = {}
    for name, expected_hash in EXPECTED_DEP_SHA256.items():
        path = DEP / name
        raw = path.read_bytes() if path.is_file() else None
        dep_bytes[name] = raw
        dep_hashes[name] = sha256_bytes(raw) if raw is not None else None
    hashes_all_match = all(dep_hashes[n] == EXPECTED_DEP_SHA256[n]
                           for n in EXPECTED_DEP_SHA256)

    data_summary = json.loads(dep_bytes["data_summary.json"]) if dep_bytes["data_summary.json"] else {}
    archive_identity = json.loads(dep_bytes["archive_identity.json"]) if dep_bytes["archive_identity.json"] else {}
    calibration = json.loads(dep_bytes["calibration_live_api_probe.json"]) if dep_bytes["calibration_live_api_probe.json"] else {}
    parser_json = json.loads(dep_bytes["parser_audit.json"]) if dep_bytes["parser_audit.json"] else {}

    csv_rows = []
    if dep_bytes["parser_audit.csv"] is not None:
        text = dep_bytes["parser_audit.csv"].decode("utf-8")
        csv_rows = list(csv.DictReader(text.splitlines()))
    csv_ids = [int(row["question_id"]) for row in csv_rows]
    csv_order_keys = [row["sha256_order_key"] for row in csv_rows]
    csv_agree_true = sum(str(row.get("agree", "")).strip().lower() == "true" for row in csv_rows)

    D = data_summary.get("eligible_question_count")
    weekday = data_summary.get("weekday_count")
    weekend = data_summary.get("weekend_count")
    route_counts = data_summary.get("route_counts", {})
    subset_n = route_counts.get("posts_body_single_body_revision") if isinstance(route_counts, dict) else None

    summary_checks = {
        "D_expected": D == D_EXPECTED,
        "D_is_integer": is_plain_int(D),
        "weekday_expected": weekday == WEEKDAY_EXPECTED,
        "weekend_expected": weekend == WEEKEND_EXPECTED,
        "weekday_plus_weekend_equals_D": (weekday + weekend == D) if is_plain_int(weekday) and is_plain_int(weekend) else False,
        "question_rows_total_equals_D": data_summary.get("question_rows_total") == D_EXPECTED,
        "posttype_1_equals_D": data_summary.get("posttype_counts", {}).get("1") == D_EXPECTED,
        "max_epoch_expected_E0": data_summary.get("max_epoch") == E0,
        "max_creationdate_utc_expected": data_summary.get("max_creationdate") == "2024-03-31T23:33:06Z",
        "snapshot_epoch_expected_C": data_summary.get("snapshot_epoch") == C,
        "snapshot_utc_expected": data_summary.get("snapshot_utc") == "2024-04-07T07:43:54Z",
        "no_missing_creationdate": data_summary.get("missing_creationdate") == 0,
        "no_creationdate_at_or_after_snapshot": data_summary.get("excluded_creationdate_ge_snapshot") == 0,
    }
    subset_ratio = (subset_n / D_EXPECTED) if is_plain_int(subset_n) else None
    subset_ratio_about_47pct = subset_ratio is not None and round(subset_ratio * 100) == 47
    subset_restricted_below_D = is_plain_int(subset_n) and subset_n < D_EXPECTED

    archive_checks = {
        "name": archive_identity.get("name") == EXPECTED_ARCHIVE["name"],
        "size": archive_identity.get("size") == EXPECTED_ARCHIVE["size"],
        "sha1": archive_identity.get("sha1") == EXPECTED_ARCHIVE["sha1"],
        "mtime": str(archive_identity.get("mtime")) == EXPECTED_ARCHIVE["mtime"],
    }

    fetched_items = calibration.get("fetched_items", {}) if isinstance(calibration, dict) else {}
    calibration_checks = {
        "both_reproduce_expected": calibration.get("both_reproduce_expected") is True,
        "fetched_1509657_epoch_E1": fetched_items.get("1509657", {}).get("creation_date_epoch") == E1,
        "fetched_1509657_utc": fetched_items.get("1509657", {}).get("creation_date_utc") == "2024-04-05T23:10:59Z",
        "fetched_1509701_epoch_E2": fetched_items.get("1509701", {}).get("creation_date_epoch") == E2,
        "fetched_1509701_utc": fetched_items.get("1509701", {}).get("creation_date_utc") == "2024-04-06T17:08:00Z",
        "fetched_items_reproduce": all(item.get("reproduces_expected") is True
                                       for item in fetched_items.values()),
    }

    ids_numeric_sorted = sorted(csv_ids)
    fingerprint = sha256_bytes("\n".join(str(qid) for qid in ids_numeric_sorted).encode("utf-8"))
    order_keys_from_seed = [
        sha256_bytes(f"{SEED}:{qid}".encode("utf-8")) for qid in csv_ids
    ]
    parser_checks = {
        "csv_row_count_200": len(csv_rows) == AUDIT_N,
        "csv_distinct_ids_200": len(set(csv_ids)) == AUDIT_N,
        "csv_ids_equal_parser_json_ids": csv_ids == parser_json.get("audit_ids_generated"),
        "fingerprint_match": fingerprint == EXPECTED_FINGERPRINT,
        "parser_json_fingerprint_match": parser_json.get("audit_ids_fingerprint") == EXPECTED_FINGERPRINT,
        "csv_order_keys_strict_ascending": all(csv_order_keys[i] < csv_order_keys[i + 1]
                                               for i in range(len(csv_order_keys) - 1)),
        "csv_order_keys_equal_sha256_seed_colon_id": csv_order_keys == order_keys_from_seed,
        "csv_agree_count_194": csv_agree_true == 194,
        "parser_json_agree_count_194": parser_json.get("agree_count") == 194,
        "agree_count_meets_minimum_190": csv_agree_true >= AGREE_MIN,
        "parser_audit_gate_passed": parser_json.get("audit_gate_passed") is True,
        "parser_json_counts_200": parser_json.get("audited_count") == AUDIT_N
        and parser_json.get("audit_n_requested") == AUDIT_N,
        "parser_json_seed": parser_json.get("seed") == SEED,
    }

    dependency_ok = (
        hashes_all_match
        and all(summary_checks.values())
        and all(archive_checks.values())
        and all(calibration_checks.values())
        and all(parser_checks.values())
    )

    # ---- ledger / quota / date / API completion ----
    seqs = [r.get("seq") for r in ledger if is_plain_int(r.get("seq"))]
    sequential_1_to_n = sorted(seqs) == list(range(1, len(ledger) + 1))
    timestamps = [r.get("ts") for r in ledger]
    timestamp_non_decreasing = timestamps == sorted(timestamps)
    request_dates = sorted({utc_date(ts) for ts in timestamps if isinstance(ts, str) and ts})
    census_dates = sorted({utc_date(records_by_tag[f"total_{e}"].get("ts", "")) for e in EPOCHS})
    all_status_200 = all(r.get("status_code") == 200 for r in ledger)
    all_ok_true = all(r.get("ok") is True for r in ledger)
    all_error_null = all(r.get("error") is None for r in ledger)
    attempts = [r.get("attempt") for r in ledger]
    all_attempts_one = len(attempts) == len(ledger) and all(is_plain_int(a) and a == 1 for a in attempts)
    retries = sum(a - 1 for a in attempts) if all(is_plain_int(a) and a >= 1 for a in attempts) else None
    sleeps_count = retries if retries is not None else None  # one backoff wait per retry; retries are 0 here
    sleep_seconds_total = 0.0 if retries == 0 else None
    all_backoff_null = all(r.get("backoff") is None for r in ledger)
    tag_set_exact = set(records_by_tag) == EXPECTED_TAG_SET and len(records_by_tag) == len(ledger)

    quota_records = [r for r in ledger if r.get("quota_remaining") is not None]
    quota_records.sort(key=lambda r: r.get("seq") or 0)
    quota_remaining_values = [r.get("quota_remaining") for r in quota_records]
    quota_max_values = [r.get("quota_max") for r in quota_records]
    quota_first = quota_remaining_values[0] if quota_remaining_values else None
    quota_last = quota_remaining_values[-1] if quota_remaining_values else None
    quota_min = min(quota_remaining_values) if quota_remaining_values else None
    quota_max_seen = max(quota_max_values) if quota_max_values else None
    quota_exhausted = any(is_plain_int(v) and v <= 0 for v in quota_remaining_values)
    quota_records_all_200 = all(r.get("status_code") == 200 for r in quota_records)

    filter_total_records = [r for r in ledger if isinstance(r.get("params"), dict)
                            and r["params"].get("filter") == "total"]
    total_wrappers_only_total = all(r.get("wrapper_keys") == ["total"] for r in filter_total_records)
    total_records_lack_quota_fields = all(
        r.get("quota_max") is None and r.get("quota_remaining") is None and r.get("backoff") is None
        for r in filter_total_records
    )
    quota_fields_only_on_default = all(
        r.get("params", {}).get("filter") == "default"
        for r in quota_records
    )
    quota_wrapper_absent_with_filter_total = total_wrappers_only_total and total_records_lack_quota_fields
    total_calls_filter_site = all(
        r.get("params", {}).get("filter") == "total" and r.get("params", {}).get("site") == "askubuntu"
        for r in filter_total_records
    )

    quota_ok = (
        len(ledger) <= PLAN_QUOTA
        and len(ledger) > 0
        and not quota_exhausted
        and quota_records_all_200
        and quota_max_seen == PLAN_QUOTA
        and quota_first == 176 and quota_last == 159 and quota_min == 159
        and retries == 0 and sleeps_count == 0 and sleep_seconds_total == 0.0
        and all_attempts_one
        and sequential_1_to_n and timestamp_non_decreasing
    )

    api_completion_ok = (
        len(ledger) > 0
        and all_status_200 and all_ok_true and all_error_null
        and all_backoff_null and all_attempts_one
        and tag_set_exact
        and all_attempts_one and sequential_1_to_n
        and not quota_exhausted
        and total_calls_filter_site
    )

    elapsed_ms_sum = sum(r.get("elapsed_ms", 0) for r in ledger if is_plain_int(r.get("elapsed_ms")))
    runtime_from_raw_log = None
    if LOG.is_file():
        matches = re.findall(r"elapsed_s=([0-9]+(?:\.[0-9]+)?)", LOG.read_text(encoding="utf-8"))
        if matches:
            runtime_from_raw_log = float(matches[-1])

    # ---- preflight and artificial-post diagnosis ----
    P1 = response_total(records_by_tag["preflight_pair_total"])
    P2 = response_total(records_by_tag["preflight_nonexistent_total"])
    P3 = response_total(records_by_tag["preflight_artificial_total"])
    P1_is_2 = P1 == 2 and is_plain_int(P1)
    P2_is_0 = P2 == 0 and isinstance(P2, int) and not isinstance(P2, bool)
    P3_is_0 = P3 == 0 and isinstance(P3, int) and not isinstance(P3, bool)
    endpoint_semantics_ok = P1_is_2 and P2_is_0 and total_calls_filter_site
    artificial_conflict = not P3_is_0
    artificial_post_ok = (not artificial_conflict) and P3_is_0

    date_ok = (
        len(request_dates) == 1 and request_dates[0] == QUERY_DATE
        and len(census_dates) == 1 and census_dates[0] == QUERY_DATE
        and all(r.get("ts") for r in ledger)
    )

    # ---- arithmetic closure and both controls ----
    O0, O1, O2, OC = census_observed if totals_are_integers else [None, None, None, None]
    arithmetic_defined = totals_are_integers
    if arithmetic_defined:
        deleted_observed = D_EXPECTED - O0
        added_observed = OC - O0
        gap_observed = D_EXPECTED - OC
        deltas_observed = [O1 - O0, O2 - O1, OC - O2]
        deltas_sum_observed = sum(deltas_observed)
        identity_closure_residual = (D_EXPECTED - deleted_observed + added_observed) - OC
        identity_delta_sum_residual = deltas_sum_observed - added_observed
        identity_gap_residual = (deleted_observed - added_observed) - gap_observed
        arithmetic_ok = all(is_plain_int(v) for v in
                            [deleted_observed, added_observed, gap_observed, deltas_sum_observed]
                            + deltas_observed)
        arithmetic_ok = arithmetic_ok and identity_closure_residual == 0 \
            and identity_delta_sum_residual == 0 and identity_gap_residual == 0
    else:
        deleted_observed = added_observed = gap_observed = deltas_observed = deltas_sum_observed = None
        identity_closure_residual = identity_delta_sum_residual = identity_gap_residual = None
        arithmetic_ok = False

    ref_deleted = D_EXPECTED - REFERENCE_TOTALS["E0"]
    ref_added = REFERENCE_TOTALS["C"] - REFERENCE_TOTALS["E0"]
    ref_gap = D_EXPECTED - REFERENCE_TOTALS["C"]
    ref_deltas = [REFERENCE_TOTALS["E1"] - REFERENCE_TOTALS["E0"],
                  REFERENCE_TOTALS["E2"] - REFERENCE_TOTALS["E1"],
                  REFERENCE_TOTALS["C"] - REFERENCE_TOTALS["E2"]]
    reference_identities_exact = (
        ref_deleted == 6478 and ref_added == 177 and ref_gap == 6301
        and ref_deltas == [149, 14, 14] and sum(ref_deltas) == ref_added
        and ref_deleted - ref_added == ref_gap
        and D_EXPECTED - ref_deleted + ref_added == REFERENCE_TOTALS["C"]
        and (REFERENCE_TOTALS["C"] - REFERENCE_TOTALS["E0"]) == ref_added
    )
    reference_arithmetic_ok = reference_identities_exact

    # ---- batch ids and sample statistics (exact Fractions; no scipy) ----
    def batch_ids(record):
        path = record.get("path", "") if isinstance(record, dict) else ""
        if not path.startswith("questions/"):
            return []
        tail = path.split("/", 1)[1]
        out = []
        for piece in tail.split(";"):
            try:
                out.append(int(piece))
            except ValueError:
                pass
        return out

    batch_A_record = records_by_tag.get("batch_A", {})
    batch_B_record = records_by_tag.get("batch_B", {})
    batch_A_ids = batch_ids(batch_A_record)
    batch_B_ids = batch_ids(batch_B_record)
    batch_A_total = response_total(batch_A_record)
    batch_B_total = response_total(batch_B_record)

    k_a = (len(batch_A_ids) - batch_A_total) if is_plain_int(batch_A_total) else None
    k_b = (len(batch_B_ids) - batch_B_total) if is_plain_int(batch_B_total) else None
    k = (AUDIT_N - batch_A_total - batch_B_total
         if is_plain_int(batch_A_total) and is_plain_int(batch_B_total) else None)
    k_also_k_a_plus_k_b = (k_a is not None and k_b is not None and k == k_a + k_b)
    batch_sizes_100_each = len(batch_A_ids) == 100 and len(batch_B_ids) == 100
    batch_ids_union_exact = (set(batch_A_ids) | set(batch_B_ids)) == set(csv_ids)
    batch_ids_disjoint = set(batch_A_ids).isdisjoint(batch_B_ids)
    batch_ids_in_csv_order = batch_A_ids == csv_ids[:100] and batch_B_ids == csv_ids[100:]
    batch_params_total_site = all(
        r.get("params", {}).get("filter") == "total" and r.get("params", {}).get("site") == "askubuntu"
        for r in (batch_A_record, batch_B_record)
    )
    batch_method = "filter_total" if batch_params_total_site else None
    returned_total = (batch_A_total + batch_B_total) if is_plain_int(batch_A_total) and is_plain_int(batch_B_total) else None

    sample_structure_ok = (
        batch_sizes_100_each and batch_ids_union_exact and batch_ids_disjoint
        and batch_ids_in_csv_order and batch_params_total_site
        and is_plain_int(batch_A_total) and is_plain_int(batch_B_total)
        and 0 <= batch_A_total <= len(batch_A_ids)
        and 0 <= batch_B_total <= len(batch_B_ids)
        and is_plain_int(k) and 0 <= k <= AUDIT_N
        and k_also_k_a_plus_k_b
        and totals_are_integers and totals_monotone
    )

    structure_ok = (
        totals_are_integers and totals_monotone
        and sample_structure_ok
        and len(batch_A_ids) + len(batch_B_ids) == AUDIT_N
        and not (set(batch_A_ids) | set(batch_B_ids)) - set(csv_ids)
        and not set(csv_ids) - (set(batch_A_ids) | set(batch_B_ids))
    )

    p_ref = Fraction(ref_deleted, D_EXPECTED)
    expected_absent_count_raw = AUDIT_N * p_ref
    expected_absent_count = float(expected_absent_count_raw)
    observed_absent_share = float(Fraction(k, AUDIT_N)) if is_plain_int(k) else None
    observed_minus_reference_share = (
        float(Fraction(k, AUDIT_N) - p_ref) if is_plain_int(k) else None
    )

    alpha_low, alpha_high = Fraction(1, 40), Fraction(39, 40)  # exact 0.025 / 0.975
    binom_pmf = [
        Fraction(math.comb(AUDIT_N, j)) * (p_ref ** j) * ((1 - p_ref) ** (AUDIT_N - j))
        for j in range(AUDIT_N + 1)
    ]
    binom_stats = rational_stats(binom_pmf, alpha_low, alpha_high, k if is_plain_int(k) else 0)

    hyper_den = math.comb(D_EXPECTED, AUDIT_N)
    hyper_pmf = [
        Fraction(math.comb(ref_deleted, j) * math.comb(D_EXPECTED - ref_deleted, AUDIT_N - j), hyper_den)
        for j in range(AUDIT_N + 1)
    ]
    hyper_stats = rational_stats(hyper_pmf, alpha_low, alpha_high, k if is_plain_int(k) else 0)

    binom_interval = [binom_stats["L"], binom_stats["U"]]
    hyper_interval = [hyper_stats["L"], hyper_stats["U"]]
    k_in_0_to_200 = is_plain_int(k) and 0 <= k <= AUDIT_N
    binomial_interval_contains_k = is_plain_int(k) and binom_interval[0] <= k <= binom_interval[1]
    hyper_interval_contains_k = is_plain_int(k) and hyper_interval[0] <= k <= hyper_interval[1]
    rough_band = [0, 9]
    rough_band_contains_k = is_plain_int(k) and rough_band[0] <= k <= rough_band[1]
    sample_gate = sample_structure_ok and k_in_0_to_200 and binomial_interval_contains_k

    totals_gate = totals_match and structure_ok and date_ok and reference_identities_exact

    # ---- boundary diagnostics from raw boundary totals and item probes ----
    boundary_total_observed_int = {}
    for tag, epoch in BOUNDARY_TOTAL_TAGS.items():
        boundary_total_observed_int[str(epoch)] = response_total(records_by_tag.get(tag, {}))

    total_E1_minus_1 = boundary_total_observed_int.get("1712358658")
    total_E1 = census_observed[1]
    total_E1_plus_1 = boundary_total_observed_int.get("1712358660")
    total_E2 = census_observed[2]
    total_E2_plus_1 = boundary_total_observed_int.get("1712423281")
    total_E0_minus_1 = boundary_total_observed_int.get("1711927985")
    total_E0 = census_observed[0]
    total_E0_plus_1 = boundary_total_observed_int.get("1711927987")
    total_C_minus_1 = boundary_total_observed_int.get("1712475833")
    total_C = census_observed[3]

    def items_for_tag(tag):
        record = records_by_tag.get(tag, {})
        resp = record.get("response", {}) if isinstance(record, dict) else {}
        items = resp.get("items", []) if isinstance(resp, dict) else []
        return items if isinstance(items, list) else []

    items_at_E1 = items_for_tag("boundary_items_1712358659")
    items_at_E1_plus_1 = items_for_tag("boundary_items_1712358660")
    ids_at_E1 = [item.get("question_id") for item in items_at_E1 if isinstance(item, dict)]
    ids_at_E1_plus_1 = [item.get("question_id") for item in items_at_E1_plus_1 if isinstance(item, dict)]
    creations_at_E1 = [item.get("creation_date") for item in items_at_E1 if isinstance(item, dict)]
    creations_at_E1_plus_1 = [item.get("creation_date") for item in items_at_E1_plus_1 if isinstance(item, dict)]
    newest_at_E1 = max(creations_at_E1) if creations_at_E1 else None
    newest_at_E1_plus_1 = max(creations_at_E1_plus_1) if creations_at_E1_plus_1 else None
    calibration_1509657_present_at_E1 = 1509657 in ids_at_E1
    calibration_1509657_absent_at_E1 = not calibration_1509657_present_at_E1
    calibration_1509657_present_at_E1_plus_1 = 1509657 in ids_at_E1_plus_1
    calibration_1509657_creation_from_items = None
    for item in items_at_E1_plus_1:
        if isinstance(item, dict) and item.get("question_id") == 1509657:
            calibration_1509657_creation_from_items = item.get("creation_date")
            break

    delta_E1_bound_to_E1_plus_1 = (total_E1_plus_1 - total_E1
                                   if is_plain_int(total_E1_plus_1) and is_plain_int(total_E1) else None)
    delta_E2_bound_to_E2_plus_1 = (total_E2_plus_1 - total_E2
                                   if is_plain_int(total_E2_plus_1) and is_plain_int(total_E2) else None)
    live_exact_E0 = (total_E0_plus_1 - total_E0
                     if is_plain_int(total_E0_plus_1) and is_plain_int(total_E0) else None)
    live_exact_C_minus_1 = (total_C - total_C_minus_1
                            if is_plain_int(total_C) and is_plain_int(total_C_minus_1) else None)

    boundary_evidence = {
        "calibration_1509657_in_items_at_todate_E1": calibration_1509657_present_at_E1,
        "calibration_1509657_in_items_at_todate_E1_plus_1": calibration_1509657_present_at_E1_plus_1,
        "calibration_post_1509657_creation_epoch": calibration_1509657_creation_from_items,
        "delta_E1_bound_to_E1_plus_1": delta_E1_bound_to_E1_plus_1,
        "delta_E2_bound_to_E2_plus_1": delta_E2_bound_to_E2_plus_1,
        "live_questions_created_exactly_at_C_minus_1": live_exact_C_minus_1,
        "live_questions_created_exactly_at_E0": live_exact_E0,
        "newest_creation_date_under_todate_E1": newest_at_E1,
        "newest_creation_date_under_todate_E1_plus_1": newest_at_E1_plus_1,
        "total_todate_C": total_C,
        "total_todate_C_minus_1": total_C_minus_1,
        "total_todate_E0": total_E0,
        "total_todate_E0_minus_1": total_E0_minus_1,
        "total_todate_E0_plus_1": total_E0_plus_1,
        "total_todate_E1": total_E1,
        "total_todate_E1_minus_1": total_E1_minus_1,
        "total_todate_E1_plus_1": total_E1_plus_1,
        "total_todate_E2": total_E2,
        "total_todate_E2_plus_1": total_E2_plus_1,
    }

    # Trigger labels above are the observed labels; absent_at_E1 means not present.
    boundary_evidence["calibration_1509657_in_items_at_todate_E1"] = calibration_1509657_present_at_E1
    boundary_exclusive_conditions = {
        "post_at_bound_absent_under_E1": calibration_1509657_absent_at_E1,
        "post_at_bound_present_under_E1_plus_1": calibration_1509657_present_at_E1_plus_1,
        "post_creation_epoch_is_E1": calibration_1509657_creation_from_items == E1,
        "delta_E1_to_E1_plus_1_is_one": delta_E1_bound_to_E1_plus_1 == 1,
        "delta_E2_to_E2_plus_1_is_one": delta_E2_bound_to_E2_plus_1 == 1,
        "newest_under_E1_before_E1": newest_at_E1 is not None and newest_at_E1 < E1,
        "newest_under_E1_plus_1_is_post_at_E1": newest_at_E1_plus_1 == E1,
        "total_E1_minus_1_equals_E1_total": total_E1_minus_1 == total_E1,
        "live_exact_at_E0_is_zero": live_exact_E0 == 0,
        "live_exact_at_C_minus_1_is_zero": live_exact_C_minus_1 == 0,
        "E0_minus1_E0_Plplus1_all_equal": total_E0_minus_1 == total_E0 == total_E0_plus_1,
    }
    exclusive_bound_confirmed = all(boundary_exclusive_conditions.values())
    boundary_evidence_observed = exclusive_bound_confirmed
    todate_semantics = (
        "exclusive_creation_date_lt_todate" if exclusive_bound_confirmed else "unconfirmed"
    )
    diagnostic_evaluated = len(boundary_total_observed_int) == len(BOUNDARY_TOTAL_TAGS) \
        and len(items_at_E1) > 0 and len(items_at_E1_plus_1) > 0
    diagnostic_ok = diagnostic_evaluated and exclusive_bound_confirmed and boundary_evidence_observed

    # ---- gates summary (12 booleans) ----
    gates = {
        "dependency_integrity_gate": dependency_ok,
        "api_completion_gate": api_completion_ok,
        "endpoint_semantics_gate": endpoint_semantics_ok,
        "artificial_post_gate": artificial_post_ok,
        "date_gate": date_ok,
        "structure_gate": structure_ok,
        "totals_gate": totals_gate,
        "arithmetic_gate": arithmetic_ok,
        "reference_arithmetic_gate": reference_arithmetic_ok,
        "sample_gate": sample_gate,
        "quota_gate": quota_ok,
        "todate_semantics_diagnostic": diagnostic_ok,
    }
    gate_names_exact = tuple(gates) == EXPECTED_GATE_NAMES
    gate_failures = [name for name, passed in gates.items() if not passed]
    gate_pass_count = sum(1 for passed in gates.values() if passed)
    all_12_gates_pass = gate_names_exact and len(gates) == 12 and gate_pass_count == 12 and not gate_failures

    # ---- independent verdict from the fixed rule chain ----
    def verdict_for(gate_overrides: dict | None = None) -> dict:
        g = dict(gates)
        if gate_overrides:
            g.update(gate_overrides)
        fails = [name for name, passed in g.items() if not passed]
        if not g["dependency_integrity_gate"]:
            return {"category": "cannot_tell", "reason": "dependency_integrity_failure",
                    "rule_step": None, "gate_failures": fails}
        if not g["api_completion_gate"] or not g["endpoint_semantics_gate"] or not g["quota_gate"]:
            return {"category": "cannot_tell", "reason": "api_quota_or_backoff_failure",
                    "rule_step": None, "gate_failures": fails}
        if not g["artificial_post_gate"]:
            return {"category": "cannot_tell", "reason": "artificial_post_conflict",
                    "rule_step": None, "gate_failures": fails}
        if not g["date_gate"]:
            return {"category": "cannot_tell", "reason": "query_date_not_2026-12-29",
                    "rule_step": None, "gate_failures": fails}
        if not g["totals_gate"]:
            return {"category": "cannot_tell", "reason": "totals_mismatch",
                    "rule_step": None, "gate_failures": fails}
        if g["totals_gate"] and g["arithmetic_gate"] and g["sample_gate"]:
            return {"category": "supported", "reason": "all_gates_pass",
                    "rule_step": "rule_6_supported", "gate_failures": fails}
        if g["arithmetic_gate"] and not g["sample_gate"]:
            return {"category": "not_supported",
                    "reason": "absent_count_outside_exact_95pct_interval",
                    "rule_step": None, "gate_failures": fails}
        return {"category": "unexpected", "reason": "unexpected",
                "rule_step": None, "gate_failures": fails}

    verdict = verdict_for()
    verdict["gate_pass"] = gates
    verdict["conditions"] = {
        "totals_match": totals_match,
        "structure_ok": structure_ok,
        "date_ok": date_ok,
        "reference_identities_exact": reference_identities_exact,
        "arithmetic_identity": arithmetic_ok,
        "sample_gate": sample_gate,
        "interval": binom_interval,
        "k_in_interval": binomial_interval_contains_k,
    }

    # ---- negative controls / placebo inputs that must fail the same tests ----
    # (1) Statistical sample gate with a placebo absent count k=15 outside [0,7].
    placebo_k = 15
    placebo_interval = binom_interval
    placebo_sample_gate = is_plain_int(placebo_k) and 0 <= placebo_k <= AUDIT_N \
        and placebo_interval[0] <= placebo_k <= placebo_interval[1]
    placebo_verdict = verdict_for({"sample_gate": placebo_sample_gate})

    # (2) Constant-total placebo: replace all four census totals by 408150.
    const_totals = [408150, 408150, 408150, 408150]
    const_deleted = D_EXPECTED - const_totals[0]
    const_added = const_totals[3] - const_totals[0]
    const_gap = D_EXPECTED - const_totals[3]
    const_deltas = [const_totals[1] - const_totals[0],
                    const_totals[2] - const_totals[1],
                    const_totals[3] - const_totals[2]]
    const_closure_residual = (D_EXPECTED - const_deleted + const_added) - const_totals[3]
    const_delta_sum_residual = sum(const_deltas) - const_added
    const_gap_residual = (const_deleted - const_added) - const_gap
    const_totals_match = all(const_value == REFERENCE_TOTALS[label]
                             for label, const_value in zip(LABELS, const_totals))
    const_arithmetic_ok = const_closure_residual == 0 and const_delta_sum_residual == 0 \
        and const_gap_residual == 0
    const_totals_gate = const_totals_match and structure_ok and date_ok and reference_identities_exact
    const_gate_overrides = {
        "totals_gate": const_totals_gate,
        "arithmetic_gate": const_arithmetic_ok,
    }
    const_verdict = verdict_for(const_gate_overrides)

    negative_controls = {
        "sample_gate_placebo_k_15": {
            "input_k": placebo_k,
            "exact_interval": placebo_interval,
            "gate_pass": placebo_sample_gate,
            "fails_test_as_required": placebo_sample_gate is False,
            "hypothetical_verdict": placebo_verdict,
        },
        "constant_totals_placebo_408150_x4": {
            "input_totals": const_totals,
            "deleted_from_placeholder": const_deleted,
            "added_from_placeholder": const_added,
            "gap_from_placeholder": const_gap,
            "closure_residual": const_closure_residual,
            "totals_gate_pass": const_totals_gate,
            "arithmetic_gate_pass": const_arithmetic_ok,
            "fails_totals_test_as_required": not const_totals_gate,
            "note": "constant totals are algebraically consistent for 408150 but conflict with the three intermediate reference totals; totals_gate rejects them and the verdict is cannot_tell totals_mismatch",
            "hypothetical_verdict": const_verdict,
        },
    }
    negative_controls_all_failed = (
        negative_controls["sample_gate_placebo_k_15"]["fails_test_as_required"]
        and negative_controls["constant_totals_placebo_408150_x4"]["fails_totals_test_as_required"]
    )

    # ---- observed deviations recorded in this run (3, not 4) ----
    total_record_count = len(filter_total_records)
    default_record_count = len(ledger) - total_record_count
    items_have_titles = any(isinstance(item, dict) and "title" in item for item in items_at_E1 + items_at_E1_plus_1)
    items_have_tags = any(isinstance(item, dict) and "tags" in item for item in items_at_E1 + items_at_E1_plus_1)
    item_keys = set()
    for item in items_at_E1 + items_at_E1_plus_1:
        if isinstance(item, dict):
            item_keys.update(item.keys())
    no_body_fields_on_boundary_items = "body" not in item_keys and "body_markdown" not in item_keys
    observed_deviations = []
    if exclusive_bound_confirmed:
        observed_deviations.append("exclusive_todate_bound")
    if quota_wrapper_absent_with_filter_total:
        observed_deviations.append("quota_wrapper_fields_absent_with_filter_total")
    if subset_restricted_below_D:
        observed_deviations.append("single_body_revision_sample_subset")
    artificial_not_a_deviation = P3_is_0 and not artificial_conflict

    # ---- statement checks for headline, ranges, all/some/none wording ----
    headline_supported_and_closure_exact = (
        verdict["category"] == "supported"
        and OC == 408150 and D_EXPECTED - deleted_observed + added_observed == OC
        and identity_closure_residual == 0
    )
    lived_count_is_408150_at_C = OC == 408150
    reconstruction_equals_408150_exactly = (
        D_EXPECTED - deleted_observed + added_observed == 408150
    )
    statement_checks = {
        "headline_408150_live_count_at_C": lived_count_is_408150_at_C,
        "headline_closure_and_supported_verdict": headline_supported_and_closure_exact,
        "reconstruction_414451_minus_6478_plus_177_equals_408150": reconstruction_equals_408150_exactly,
        "all_12_gates_pass": all_12_gates_pass,
        "gate_failures_none": len(gate_failures) == 0,
        "all_four_totals_match_reference_zero_residual": totals_match and all(v == 0 for v in residuals.values()),
        "all_three_closure_identity_residuals_zero": (
            arithmetic_defined and identity_closure_residual == 0
            and identity_delta_sum_residual == 0 and identity_gap_residual == 0
        ),
        "deleted_is_6478_added_is_177_gap_is_6301": (
            deleted_observed == 6478 and added_observed == 177 and gap_observed == 6301
        ),
        "deltas_are_149_14_14_sum_177": deltas_observed == [149, 14, 14] and deltas_sum_observed == 177,
        "both_exact_95pct_intervals_are_0_to_7": binom_interval == [0, 7] and hyper_interval == [0, 7],
        "k_5_inside_both_exact_intervals": binomial_interval_contains_k and hyper_interval_contains_k,
        "expected_absent_count_about_3_13": round(expected_absent_count, 2) == 3.13,
        "reference_deleted_share_about_0_01563": round(float(p_ref), 5) == 0.01563,
        "observed_absent_share_is_0_025": observed_absent_share == 0.025,
        "rough_band_0_to_9_contains_k": rough_band_contains_k,
        "parser_audit_194_of_200_agreed_minimum_190": csv_agree_true == 194 and csv_agree_true >= AGREE_MIN,
        "sample_subset_194770_of_414451_about_47pct": subset_n == 194770 and subset_ratio_about_47pct,
        "sample_ids_200_fingerprint_matches": len(csv_ids) == 200 and fingerprint == EXPECTED_FINGERPRINT,
        "all_19_requests_http_200": len(ledger) == 19 and all_status_200,
        "all_19_requests_ok_true": all_ok_true,
        "19_sequential_requests": sequential_1_to_n,
        "all_attempts_1_zero_retries": all_attempts_one and retries == 0,
        "zero_backoff_sleeps": sleeps_count == 0 and sleep_seconds_total == 0.0,
        "quota_first_176_last_159_min_159_max_300": (
            quota_first == 176 and quota_last == 159 and quota_min == 159 and quota_max_seen == 300
        ),
        "all_request_timestamps_on_2026_12_29": date_ok,
        "runtime_about_6_14_seconds_from_raw_log": (
            runtime_from_raw_log is not None and round(runtime_from_raw_log, 2) == 6.14
        ),
        "todate_exclusive_bound_confirmed": exclusive_bound_confirmed,
        "no_live_question_created_exactly_at_E0": live_exact_E0 == 0,
        "no_live_question_created_exactly_at_C_minus_1": live_exact_C_minus_1 == 0,
        "totals_at_E0_minus1_E0_E0plus1_all_407973": (
            total_E0_minus_1 == total_E0 == total_E0_plus_1 == REFERENCE_TOTALS["E0"]
        ),
        "1509657_absent_at_E1_and_present_at_E1plus1": (
            calibration_1509657_absent_at_E1 and calibration_1509657_present_at_E1_plus_1
        ),
        "E1_E1plus_and_E2_E2plus_deltas_are_1": (
            delta_E1_bound_to_E1_plus_1 == 1 and delta_E2_bound_to_E2_plus_1 == 1
        ),
        "P3_artificial_total_0_no_conflict": P3_is_0 and not artificial_conflict,
        "three_recorded_deviations": len(observed_deviations) == 3,
        "artificial_diagnostic_not_a_fourth_deviation": artificial_not_a_deviation,
        "filter_total_records_15_and_default_records_4": (
            total_record_count == 15 and default_record_count == 4
        ),
        "filter_total_responses_only_total_no_quota_fields": total_wrappers_only_total and total_records_lack_quota_fields,
        "boundary_items_have_titles_and_tags_but_no_body_fields": (
            items_have_titles and items_have_tags and no_body_fields_on_boundary_items
        ),
    }

    # ---- cross-check against published aggregates (after independent computation) ----
    def load_published(name):
        path = RESULTS / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    totals_pub = load_published("totals.json")
    arithmetic_pub = load_published("arithmetic.json")
    sample_pub = load_published("deletion_sample.json")
    boundary_pub = load_published("boundary_diagnostics.json")
    gates_pub = load_published("gates.json")
    verdict_pub = load_published("verdict.json")
    quota_pub = load_published("quota_ledger.json")

    pub_obs = arithmetic_pub.get("observed", {})
    pub_binom = sample_pub.get("binomial_exact_95pct_interval", {})
    pub_hyper = sample_pub.get("hypergeom_exact_95pct_interval", {})
    pub_binom_tails = sample_pub.get("binomial_tails", {})
    pub_hyper_tails = sample_pub.get("hypergeom_tails", {})
    pub_gate_pass = {name: entry.get("pass") for name, entry in gates_pub.items()
                     if isinstance(entry, dict)}

    float_diffs = {
        "binomial_coverage": abs(binom_stats["coverage_of_integer_interval"]
                                 - pub_binom.get("coverage_of_integer_interval", float("nan"))),
        "binomial_pmf_at_k": abs(binom_stats["pmf_at_k"] - pub_binom_tails.get("pmf_at_k", float("nan"))),
        "binomial_P_K_le_k": abs(binom_stats["P_K_le_k"] - pub_binom_tails.get("P_K_le_k", float("nan"))),
        "binomial_P_K_ge_k": abs(binom_stats["P_K_ge_k"] - pub_binom_tails.get("P_K_ge_k", float("nan"))),
        "hypergeom_coverage": abs(hyper_stats["coverage_of_integer_interval"]
                                  - pub_hyper.get("coverage_of_integer_interval", float("nan"))),
        "hypergeom_pmf_at_k": abs(hyper_stats["pmf_at_k"] - pub_hyper_tails.get("pmf_at_k", float("nan"))),
        "hypergeom_P_K_le_k": abs(hyper_stats["P_K_le_k"] - pub_hyper_tails.get("P_K_le_k", float("nan"))),
        "hypergeom_P_K_ge_k": abs(hyper_stats["P_K_ge_k"] - pub_hyper_tails.get("P_K_ge_k", float("nan"))),
        "expected_absent_count": abs(expected_absent_count
                                     - sample_pub.get("expected_absent_count", float("nan"))),
        "reference_deleted_share_p_ref": abs(float(p_ref)
                                             - sample_pub.get("reference_deleted_share_p_ref", float("nan"))),
    }
    float_max_diff = max(float_diffs.values()) if float_diffs else None
    float_close_all = float_max_diff is not None and float_max_diff <= 1e-9

    published_crosscheck = {
        "totals_observed_equal": totals_pub.get("observed_totals") == census_observed,
        "totals_residuals_equal": len(totals_pub.get("rows", [])) == 4
            and all(row.get("label") == label and row.get("residual") == residuals[label]
                    for label, row in zip(LABELS, totals_pub.get("rows", []))),
        "totals_match_equal": totals_pub.get("totals_match") == totals_match,
        "arithmetic_observed_equal": all(
            pub_obs.get(key) == value for key, value in {
                "O_C": OC, "O_E0": O0, "O_E1": O1, "O_E2": O2,
                "deleted_observed": deleted_observed, "added_observed": added_observed,
                "gap_observed": gap_observed, "deltas_observed": deltas_observed,
                "deltas_sum_observed": deltas_sum_observed,
                "identity_closure_residual": identity_closure_residual,
                "identity_delta_sum_residual": identity_delta_sum_residual,
                "identity_gap_residual": identity_gap_residual,
            }.items()
        ) if pub_obs else False,
        "arithmetic_identity_equal": arithmetic_pub.get("arithmetic_identity") == arithmetic_ok,
        "sample_k_equal": sample_pub.get("k") == k and sample_pub.get("k_a") == k_a
            and sample_pub.get("k_b") == k_b and sample_pub.get("absent_count_k") == k,
        "sample_batch_totals_equal": sample_pub.get("batch_A_total") == batch_A_total
            and sample_pub.get("batch_B_total") == batch_B_total,
        "sample_intervals_equal_as_integers": pub_binom.get("L") == binom_interval[0]
            and pub_binom.get("U") == binom_interval[1]
            and pub_hyper.get("L") == hyper_interval[0]
            and pub_hyper.get("U") == hyper_interval[1],
        "sample_float_values_within_1e-9": float_close_all,
        "sample_fingerprint_equal": sample_pub.get("ids_fingerprint") == fingerprint,
        "sample_gate_equal": sample_pub.get("sample_gate") == sample_gate,
        "sample_expected_count_equal": close(expected_absent_count, sample_pub.get("expected_absent_count", float("nan")), 1e-12),
        "sample_observed_share_equal": close(observed_absent_share, sample_pub.get("observed_absent_share", float("nan")), 1e-15),
        "sample_observed_minus_ref_equal": close(observed_minus_reference_share,
                                                sample_pub.get("observed_minus_reference_share", float("nan")), 1e-15),
        "boundary_evidence_equal": boundary_pub.get("evidence") == boundary_evidence,
        "boundary_totals_observed_equal": boundary_pub.get("totals_observed") == boundary_total_observed_int,
        "boundary_exclusive_equal": boundary_pub.get("exclusive_bound_confirmed") == exclusive_bound_confirmed,
        "boundary_semantics_equal": boundary_pub.get("todate_semantics") == todate_semantics,
        "gate_booleans_equal": all(pub_gate_pass.get(name) == gates[name] for name in gates),
        "gate_names_equal": set(pub_gate_pass) == set(gates),
        "verdict_category_equal": verdict_pub.get("category") == verdict["category"],
        "verdict_reason_equal": verdict_pub.get("reason") == verdict["reason"],
        "verdict_rule_step_equal": verdict_pub.get("rule_step") == verdict["rule_step"],
        "verdict_gate_failures_equal": verdict_pub.get("gate_failures") == verdict["gate_failures"],
        "quota_requests_made_equal": quota_pub.get("requests_made") == len(ledger)
            if "requests_made" in quota_pub else gates_pub.get("quota_gate", {}).get("value", {}).get("requests_made") == len(ledger),
        "quota_first_last_min_equal": quota_pub.get("quota_remaining_first_observed") == quota_first
            and quota_pub.get("quota_remaining_last_observed") == quota_last
            and quota_pub.get("quota_remaining_min") == quota_min,
    }
    published_crosscheck["float_diffs"] = float_diffs
    published_crosscheck["float_max_diff"] = float_max_diff
    published_crosscheck["all_checked_true"] = all(
        value is True for key, value in published_crosscheck.items()
        if isinstance(value, bool)
    )

    all_statement_checks_true = all(statement_checks.values())

    return {
        "script": "results/rederive_headline.py",
        "method": "stdlib-only independent code path; raw ledger plus staged dependency bytes; exact Fraction CDFs; no pipeline/scipy imports",
        "raw_inputs": [
            "results/api_requests.jsonl",
            "dep/results/data_summary.json",
            "dep/results/archive_identity.json",
            "dep/results/calibration_live_api_probe.json",
            "dep/results/parser_audit.json",
            "dep/results/parser_audit.csv",
            "logs/run.log"
        ],
        "ledger_summary": {
            "records": len(ledger),
            "sequential_1_to_19": sequential_1_to_n,
            "raw_response_total_consistent": raw_total_consistent,
            "all_status_200": all_status_200,
            "all_ok_true": all_ok_true,
            "all_error_null": all_error_null,
            "all_attempts_1": all_attempts_one,
            "retries": retries,
            "sleeps_count": sleeps_count,
            "sleep_seconds_total": sleep_seconds_total,
            "backoff_all_null": all_backoff_null,
            "tag_set_exact_19": tag_set_exact,
            "timestamps_non_decreasing": timestamp_non_decreasing,
            "request_dates": request_dates,
            "census_request_dates": census_dates,
            "filter_total_records": total_record_count,
            "default_records": default_record_count,
            "elapsed_ms_sum_s": round(elapsed_ms_sum / 1000.0, 3),
            "runtime_s_from_raw_log": runtime_from_raw_log,
        },
        "dependency_validation": {
            "expected_sha256": EXPECTED_DEP_SHA256,
            "actual_sha256": dep_hashes,
            "hashes_all_match": hashes_all_match,
            "summary_checks": summary_checks,
            "archive_checks": archive_checks,
            "calibration_checks": calibration_checks,
            "parser_checks": parser_checks,
            "subset_194770_of_414451": subset_n,
            "subset_ratio": subset_ratio,
            "subset_ratio_about_47pct": subset_ratio_about_47pct,
            "dependency_integrity_ok": dependency_ok,
        },
        "census": {
            "labels": list(LABELS),
            "epochs": list(EPOCHS),
            "observed_totals": census_observed,
            "reference_totals": REFERENCE_TOTALS,
            "residuals": residuals,
            "totals_are_integers": totals_are_integers,
            "totals_monotone": totals_monotone,
            "totals_match": totals_match,
        },
        "arithmetic": {
            "D": D_EXPECTED,
            "weekday_count": weekday,
            "weekend_count": weekend,
            "weekday_plus_weekend": (weekday + weekend) if is_plain_int(weekday) and is_plain_int(weekend) else None,
            "deleted_observed_D_minus_OE0": deleted_observed,
            "added_observed_OC_minus_OE0": added_observed,
            "gap_observed_D_minus_OC": gap_observed,
            "deltas_observed": deltas_observed,
            "deltas_sum_observed": deltas_sum_observed,
            "identity_closure_residual": identity_closure_residual,
            "identity_delta_sum_residual": identity_delta_sum_residual,
            "identity_gap_residual": identity_gap_residual,
            "reconstruction_D_minus_deleted_plus_added": (
                D_EXPECTED - deleted_observed + added_observed if arithmetic_defined else None
            ),
            "arithmetic_ok": arithmetic_ok,
            "reference_arithmetic": {
                "deleted_ref": ref_deleted, "added_ref": ref_added,
                "gap_ref": ref_gap, "deltas_ref": ref_deltas,
                "reference_identities_exact": reference_identities_exact,
            },
        },
        "sample": {
            "seed": SEED,
            "audit_n": AUDIT_N,
            "csv_rows": len(csv_rows),
            "csv_agree_true": csv_agree_true,
            "fingerprint_formula": "sha256('\\n'.join(str(id) for id in sorted ids))",
            "fingerprint": fingerprint,
            "fingerprint_match": fingerprint == EXPECTED_FINGERPRINT,
            "batch_A_ids_count": len(batch_A_ids),
            "batch_B_ids_count": len(batch_B_ids),
            "batch_ids_union_all_200": batch_ids_union_exact,
            "batch_ids_in_csv_order_split_100_100": batch_ids_in_csv_order,
            "batch_A_total": batch_A_total,
            "batch_B_total": batch_B_total,
            "returned_total_survivors": returned_total,
            "k_a": k_a,
            "k_b": k_b,
            "k": k,
            "k_equals_audit_n_minus_survivors": k == AUDIT_N - returned_total if returned_total is not None else False,
            "k_equals_k_a_plus_k_b": k_also_k_a_plus_k_b,
            "reference_deleted_count": ref_deleted,
            "p_ref": float(p_ref),
            "expected_absent_count": expected_absent_count,
            "observed_absent_share": observed_absent_share,
            "observed_minus_reference_share": observed_minus_reference_share,
            "binomial_exact_95pct": {
                "method": "exact rational Fraction pmf and CDF; quantiles at exact 1/40 and 39/40; stdlib only",
                **binom_stats,
            },
            "hypergeom_exact_95pct": {
                "method": "exact rational Fraction pmf from math.comb ratios and CDF; quantiles at exact 1/40 and 39/40; stdlib only",
                **hyper_stats,
            },
            "binomial_interval": binom_interval,
            "hypergeom_interval": hyper_interval,
            "both_intervals_equal_0_to_7": binom_interval == hyper_interval == [0, 7],
            "interval_contains_k": binomial_interval_contains_k and hyper_interval_contains_k,
            "rough_band": rough_band,
            "rough_band_contains_k": rough_band_contains_k,
            "sample_structure_ok": sample_structure_ok,
            "sample_gate": sample_gate,
        },
        "preflight": {
            "P1_pair_total": P1, "P1_is_2": P1_is_2,
            "P2_nonexistent_total": P2, "P2_is_0": P2_is_0,
            "P3_artificial_total": P3, "P3_is_0": P3_is_0,
            "method_filter_total_on_all_total_records": total_calls_filter_site,
            "endpoint_semantics_ok": endpoint_semantics_ok,
            "artificial_conflict": artificial_conflict,
            "artificial_post_ok": artificial_post_ok,
        },
        "quota": {
            "requests_made": len(ledger),
            "plan_quota": PLAN_QUOTA,
            "quota_records": len(quota_records),
            "quota_first_observed": quota_first,
            "quota_last_observed": quota_last,
            "quota_min": quota_min,
            "quota_max_seen": quota_max_seen,
            "quota_exhausted": quota_exhausted,
            "quota_records_all_200": quota_records_all_200,
            "quota_wrapper_absent_with_filter_total": quota_wrapper_absent_with_filter_total,
            "filter_total_wrappers_only_total": total_wrappers_only_total,
            "filter_total_records_lack_quota_fields": total_records_lack_quota_fields,
            "quota_fields_only_on_default_filter_records": quota_fields_only_on_default,
            "retries": retries,
            "sleeps_count": sleeps_count,
            "sleep_seconds_total": sleep_seconds_total,
            "quota_ok": quota_ok,
        },
        "boundary_diagnostics": {
            "evaluated": diagnostic_evaluated,
            "evidence": boundary_evidence,
            "evidence_observed": boundary_evidence_observed,
            "exclusive_bound_confirmed": exclusive_bound_confirmed,
            "exclusive_bound_conditions": boundary_exclusive_conditions,
            "todate_semantics": todate_semantics,
            "totals_observed": boundary_total_observed_int,
            "newest_at_E1": newest_at_E1,
            "newest_at_E1_plus_1": newest_at_E1_plus_1,
            "calibration_1509657_creation_from_items": calibration_1509657_creation_from_items,
            "diagnostic_gate_pass": diagnostic_ok,
            "boundary_item_probe_fields": {
                "items_returned_E1": len(items_at_E1),
                "items_returned_E1_plus_1": len(items_at_E1_plus_1),
                "item_keys": sorted(item_keys),
                "has_titles": items_have_titles,
                "has_tags": items_have_tags,
                "no_body_fields": no_body_fields_on_boundary_items,
            },
        },
        "observed_deviations": {
            "names": observed_deviations,
            "count": len(observed_deviations),
            "artificial_diagnostic_not_a_deviation": artificial_not_a_deviation,
            "quota_wrapper_fields_absent_with_filter_total": quota_wrapper_absent_with_filter_total,
            "single_body_revision_subset": subset_restricted_below_D,
            "todate_exclusive": exclusive_bound_confirmed,
        },
        "gates": gates,
        "gate_count": len(gates),
        "gate_pass_count": gate_pass_count,
        "gate_failures": gate_failures,
        "all_12_gates_pass": all_12_gates_pass,
        "verdict": verdict,
        "negative_controls": negative_controls,
        "negative_controls_all_failed_as_expected": negative_controls_all_failed,
        "statement_checks": statement_checks,
        "all_statement_checks_true": all_statement_checks_true,
        "published_crosscheck": published_crosscheck,
        "all_published_crosschecks_true": published_crosscheck["all_checked_true"],
    }


if __name__ == "__main__":
    result = main()
    out_path = RESULTS / "rederive_headline.json"
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        "rederive headline: verdict={category}/{reason} rule={rule_step} "
        "gates={gate_pass_count}/{gate_count} k={k} intervals=binom {binom_interval} hyper {hyper_interval} "
        "all_statement_checks={all_statement_checks_true} "
        "published_crosschecks={all_published_crosschecks_true} "
        "placebos_failed_as_expected={placebos_failed_as_expected}".format(
            category=result["verdict"]["category"],
            reason=result["verdict"]["reason"],
            rule_step=result["verdict"]["rule_step"],
            gate_pass_count=result["gate_pass_count"],
            gate_count=result["gate_count"],
            k=result["sample"]["k"],
            binom_interval=result["sample"]["binomial_interval"],
            hyper_interval=result["sample"]["hypergeom_interval"],
            all_statement_checks_true=result["all_statement_checks_true"],
            all_published_crosschecks_true=result["all_published_crosschecks_true"],
            placebos_failed_as_expected=result["negative_controls_all_failed_as_expected"],
        )
    )
