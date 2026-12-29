"""Arithmetic, exact interval, gates and the fixed verdict rule.

The analysis is a pure function of (dependency bundle, observed call bundle,
quota ledger).  The live pipeline and results/audit_from_logs.py call the same
functions, so a recomputation from the raw ledger must reproduce every
published table, gate and verdict exactly.

Verdict rule (fixed, no gate waiver):
  1. dependency_integrity_failed                       -> cannot_tell / dependency_integrity_failure
  2. api request / quota / backoff / semantics failure -> cannot_tell / api_quota_or_backoff_failure
  3. artificial posts inside a cutoff (fallback rule)   -> cannot_tell / artificial_post_conflict
  4. query_date != 2026-12-29                           -> cannot_tell / query_date_not_2026-12-29
  5. totals mismatch or structure failure               -> cannot_tell / totals_mismatch
  6. totals_gate and arithmetic_identity and sample_gate -> supported
  7. totals_gate and arithmetic_identity and not sample_gate -> not_supported / absent_count_outside_exact_95pct_interval
  8. anything else                                      -> cannot_tell / unexpected_consistency_failure
"""
from __future__ import annotations

from typing import Any

from scipy.stats import binom, hypergeom

import config


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def fmt10(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, int):
        return str(value)
    try:
        return f"{float(value):.10f}"
    except (TypeError, ValueError):
        return str(value)


def yn(value: Any) -> str:
    return "PASS" if bool(value) else "FAIL"


# ---------------------------------------------------------------------------
# Reference arithmetic and observed arithmetic
# ---------------------------------------------------------------------------
def compute_arithmetic(D_eff: int, observed: dict[int, int | None]) -> dict[str, Any]:
    E0, E1, E2, C = config.EPOCHS
    ref0, ref1, ref2, ref3 = (config.REFERENCE_TOTALS[e] for e in config.EPOCHS)

    ref_deleted = D_eff - ref0
    ref_added = ref3 - ref0
    ref_gap = D_eff - ref3
    ref_deltas = [ref1 - ref0, ref2 - ref1, ref3 - ref2]
    ref_delta_sum = sum(ref_deltas)
    ref_closure_residual = (ref_deleted - ref_added) - ref_gap
    ref_gap_identity_residual = (D_eff - ref3) - ((D_eff - ref0) - (ref3 - ref0))
    ref_delta_sum_residual = ref_delta_sum - ref_added

    reference_identities_exact = (
        ref_deleted == config.EXPECTED_REF_DELETED
        and ref_added == config.EXPECTED_REF_ADDED
        and ref_gap == config.EXPECTED_REF_GAP
        and tuple(ref_deltas) == tuple(config.EXPECTED_REF_DELTAS)
        and ref_delta_sum == ref_added
        and ref_closure_residual == 0
        and ref_gap_identity_residual == 0
        and ref_delta_sum_residual == 0
    )

    reference = {
        "D": D_eff,
        "REF_E0": ref0,
        "REF_E1": ref1,
        "REF_E2": ref2,
        "REF_C": ref3,
        "deleted_ref": ref_deleted,
        "added_ref": ref_added,
        "gap_ref": ref_gap,
        "deltas_ref": ref_deltas,
        "deltas_sum_ref": ref_delta_sum,
        "closure_deleted_minus_added": ref_deleted - ref_added,
        "closure_residual": ref_closure_residual,
        "gap_identity_residual": ref_gap_identity_residual,
        "delta_sum_residual": ref_delta_sum_residual,
        "expected_constants": {
            "deleted": config.EXPECTED_REF_DELETED,
            "added": config.EXPECTED_REF_ADDED,
            "gap": config.EXPECTED_REF_GAP,
            "deltas": list(config.EXPECTED_REF_DELTAS),
        },
        "identities_exact": reference_identities_exact,
    }

    obs_values = [observed.get(e) for e in config.EPOCHS]
    observed_all_present = all(is_int(v) for v in obs_values)

    observed_block: dict[str, Any]
    if observed_all_present:
        O0, O1, O2, O3 = obs_values  # type: ignore[assignment]
        deleted = D_eff - O0
        added = O3 - O0
        gap = D_eff - O3
        deltas = [O1 - O0, O2 - O1, O3 - O2]
        deltas_sum = sum(deltas)
        identity_closure_residual = (deleted - added) - gap
        identity_gap_residual = (D_eff - O3) - ((D_eff - O0) - (O3 - O0))
        identity_delta_sum_residual = deltas_sum - added
        arithmetic_identity = (
            deleted - added == gap
            and deltas_sum == added
            and (D_eff - O3) == (D_eff - O0) - (O3 - O0)
            and identity_closure_residual == 0
            and identity_gap_residual == 0
            and identity_delta_sum_residual == 0
        )
        residuals = {e: observed.get(e) - config.REFERENCE_TOTALS[e]
                     if is_int(observed.get(e)) else None
                     for e in config.EPOCHS}
        observed_block = {
            "O_E0": O0, "O_E1": O1, "O_E2": O2, "O_C": O3,
            "deleted_observed": deleted,
            "added_observed": added,
            "gap_observed": gap,
            "deltas_observed": deltas,
            "deltas_sum_observed": deltas_sum,
            "identity_closure_residual": identity_closure_residual,
            "identity_gap_residual": identity_gap_residual,
            "identity_delta_sum_residual": identity_delta_sum_residual,
            "arithmetic_identity": arithmetic_identity,
            "residuals": {label: residuals[e] for label, e in zip(config.EPOCH_LABELS, config.EPOCHS)},
            "observed_minus_reference": {
                "deleted_minus_ref": deleted - ref_deleted,
                "added_minus_ref": added - ref_added,
                "gap_minus_ref": gap - ref_gap,
            },
            "all_epoch_residuals_zero": all(r == 0 for r in residuals.values()),
        }
    else:
        observed_block = {
            "O_E0": observed.get(config.EPOCHS[0]),
            "O_E1": observed.get(config.EPOCHS[1]),
            "O_E2": observed.get(config.EPOCHS[2]),
            "O_C": observed.get(config.EPOCHS[3]),
            "deleted_observed": None,
            "added_observed": None,
            "gap_observed": None,
            "deltas_observed": None,
            "deltas_sum_observed": None,
            "identity_closure_residual": None,
            "identity_gap_residual": None,
            "identity_delta_sum_residual": None,
            "arithmetic_identity": False,
            "residuals": {label: ((observed.get(e) - config.REFERENCE_TOTALS[e])
                          if is_int(observed.get(e)) else None)
                          for label, e in zip(config.EPOCH_LABELS, config.EPOCHS)},
            "observed_minus_reference": None,
            "all_epoch_residuals_zero": False,
        }

    # Baseline comparison: the classic failure is equating the pinned dump
    # snapshot count D (414,451) with the live pre-cutoff count.
    naive_residual = D_eff - ref3
    baseline = {
        "baseline_name": "naive_equate_pinned_dump_count_with_live_cutoff_count",
        "assumes": "pinned dump eligible question count D is the live count before the cutoff C",
        "value": D_eff,
        "cutoff_reference": ref3,
        "residual_D_minus_REF_C": naive_residual,
        "residual_equals_deleted_minus_added": naive_residual == (ref_deleted - ref_added),
        "verdict_if_used_as_live_count": "cannot_tell",
        "reason": "question count gate mismatch (414,451 vs 408,150); the dump is a different snapshot",
    }
    prior_baseline = {
        "baseline_name": "prior_pinned_dump_iteration_verdict",
        "artifact": config.DEPENDENCY_ARTIFACT,
        "category": "cannot_tell",
        "gate_failure": "question_count_gate: pinned dump has 414,451 eligible questions vs protocol expectation 408,150",
        "role": "baseline, not rerun work",
    }

    return {
        "D": D_eff,
        "reference_totals": {str(e): config.REFERENCE_TOTALS[e] for e in config.EPOCHS},
        "reference": reference,
        "observed": observed_block,
        "reference_identities_exact": reference_identities_exact,
        "arithmetic_identity": observed_block["arithmetic_identity"],
        "baseline_comparison": {"naive_dump_equals_live": baseline, "prior_negative_baseline": prior_baseline},
    }


# ---------------------------------------------------------------------------
# Deletion-share sample check (exact binomial + hypergeometric)
# ---------------------------------------------------------------------------
def compute_sample_stats(
    D_eff: int,
    ref_deleted: int,
    fingerprint: str | None,
    batch_method: str | None,
    t_a: int | None,
    t_b: int | None,
    k_override: int | None = None,
) -> dict[str, Any]:
    n = config.AUDIT_N
    p_ref = float(ref_deleted) / float(D_eff)
    expected_k = float(n) * p_ref

    def _quantile(ppf_value: Any) -> int | None:
        try:
            value = float(ppf_value)
        except (TypeError, ValueError):
            return None
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return int(value)

    L_binom = _quantile(binom.ppf(0.025, n, p_ref))
    U_binom = _quantile(binom.ppf(0.975, n, p_ref))
    L_hyper = _quantile(hypergeom.ppf(0.025, D_eff, ref_deleted, n))
    U_hyper = _quantile(hypergeom.ppf(0.975, D_eff, ref_deleted, n))

    cove_binom = None
    if L_binom is not None and U_binom is not None:
        cove_binom = float(binom.cdf(U_binom, n, p_ref) - binom.cdf(L_binom - 1, n, p_ref))
    cove_hyper = None
    if L_hyper is not None and U_hyper is not None:
        cove_hyper = float(hypergeom.cdf(U_hyper, D_eff, ref_deleted, n)
                           - hypergeom.cdf(L_hyper - 1, D_eff, ref_deleted, n))

    if k_override is not None and is_int(k_override):
        k = int(k_override)
        k_a = None
        k_b = None
    elif is_int(t_a) and is_int(t_b):
        k_a = n // 2 - int(t_a)
        k_b = n // 2 - int(t_b)
        k = n - int(t_a) - int(t_b)
    else:
        k = None
        k_a = None
        k_b = None

    observed_share = (float(k) / float(n)) if k is not None else None
    binom_tails = None
    hyper_tails = None
    if k is not None and 0 <= k <= n:
        binom_tails = {
            "P_K_le_k": float(binom.cdf(k, n, p_ref)),
            "P_K_ge_k": float(binom.sf(k - 1, n, p_ref)) if k >= 1 else 1.0,
            "pmf_at_k": float(binom.pmf(k, n, p_ref)),
        }
        hyper_tails = {
            "P_K_le_k": float(hypergeom.cdf(k, D_eff, ref_deleted, n)),
            "P_K_ge_k": float(hypergeom.sf(k - 1, D_eff, ref_deleted, n)) if k >= 1 else 1.0,
            "pmf_at_k": float(hypergeom.pmf(k, D_eff, ref_deleted, n)),
        }

    interval_contains = bool(k is not None and L_binom is not None and U_binom is not None
                             and L_binom <= k <= U_binom)
    rough_contains = bool(k is not None and config.DIRECTION_ROUGH_BAND[0] <= k <= config.DIRECTION_ROUGH_BAND[1])
    sample_gate = bool(k is not None and 0 <= k <= n and interval_contains)

    return {
        "sample_family": "dependency parser-audit SHA-ordered Ids (single-body-revision subset, 194,770 of 414,451 dump questions)",
        "subset_restriction": "the 200 Ids are single-body-revision questions only (194,770/414,451 = "
                              f"{194770/414451:.6f} of the dump); k tests that subset's absence rate, not a fresh uniform sample",
        "seed": config.SEED,
        "audit_n": n,
        "ids_fingerprint": fingerprint,
        "reference_deleted_count": ref_deleted,
        "reference_deleted_share_p_ref": p_ref,
        "expected_absent_count": expected_k,
        "direction_rough_band": list(config.DIRECTION_ROUGH_BAND),
        "batch_method": batch_method,
        "batch_A_total": int(t_a) if is_int(t_a) else t_a,
        "batch_B_total": int(t_b) if is_int(t_b) else t_b,
        "batch_A_ids_sha256": None,
        "batch_B_ids_sha256": None,
        "returned_total": (int(t_a) + int(t_b)) if (is_int(t_a) and is_int(t_b)) else None,
        "k_a": k_a,
        "k_b": k_b,
        "absent_count_k": k,
        "observed_absent_share": observed_share,
        "observed_minus_reference_share": (observed_share - p_ref) if observed_share is not None else None,
        "binomial_exact_95pct_interval": {
            "L": L_binom,
            "U": U_binom,
            "coverage_of_integer_interval": cove_binom,
            "method": "scipy.stats.binom.ppf(0.025/0.975, n=200, p_ref="
                      + fmt10(p_ref) + ") computed at runtime",
        },
        "hypergeom_exact_95pct_interval": {
            "L": L_hyper,
            "U": U_hyper,
            "coverage_of_integer_interval": cove_hyper,
            "method": "scipy.stats.hypergeom.ppf(0.025/0.975, M=D, n=deleted_ref, N=200) computed at runtime",
        },
        "binomial_tails": binom_tails,
        "hypergeom_tails": hyper_tails,
        "interval_contains_k": interval_contains,
        "rough_band_contains_k": rough_contains,
        "sample_gate": sample_gate,
        "k_in_0_to_200": bool(k is not None and 0 <= k <= n),
    }


# ---------------------------------------------------------------------------
# Boundary / todate-semantics diagnostics (never verdict inputs)
# ---------------------------------------------------------------------------
def compute_boundary_diagnostics(observed: dict[int, int | None],
                                 boundary: dict[str, Any]) -> dict[str, Any]:
    totals = boundary.get("totals", {}) if isinstance(boundary, dict) else {}
    items = boundary.get("items", {}) if isinstance(boundary, dict) else {}
    requested = [int(e) for e in boundary.get("requested_totals", [])] if isinstance(boundary, dict) else []
    item_requested = [int(e) for e in boundary.get("requested_item_epochs", [])] if isinstance(boundary, dict) else []

    E0 = config.EXPECTED_E0
    E1 = config.EXPECTED_E1
    E2 = config.EXPECTED_E2
    C = config.EXPECTED_C

    def num(mapping: dict, epoch: int) -> int | None:
        val = mapping.get(epoch)
        return int(val) if is_int(val) else None

    e0_minus = num(totals, E0 - 1)
    e0_plus = num(totals, E0 + 1)
    e1_minus = num(totals, E1 - 1)
    e1_plus = num(totals, E1 + 1)
    e2_plus = num(totals, E2 + 1)
    c_minus = num(totals, C - 1)

    obs_e0 = observed.get(E0) if is_int(observed.get(E0)) else None
    obs_e1 = observed.get(E1) if is_int(observed.get(E1)) else None
    obs_e2 = observed.get(E2) if is_int(observed.get(E2)) else None
    obs_c = observed.get(C) if is_int(observed.get(C)) else None

    delta_e1_plus = (e1_plus - obs_e1) if (e1_plus is not None and obs_e1 is not None) else None
    delta_e2_plus = (e2_plus - obs_e2) if (e2_plus is not None and obs_e2 is not None) else None
    live_at_e0 = (e0_plus - obs_e0) if (e0_plus is not None and obs_e0 is not None) else None
    live_at_c_minus = (obs_c - c_minus) if (obs_c is not None and c_minus is not None) else None

    item_e1 = items.get(E1, {}) if isinstance(items, dict) else {}
    item_e1_plus = items.get(E1 + 1, {}) if isinstance(items, dict) else {}
    ids_e1 = [int(x) for x in item_e1.get("question_ids", []) if is_int(x)] if isinstance(item_e1, dict) else []
    ids_e1_plus = [int(x) for x in item_e1_plus.get("question_ids", []) if is_int(x)] if isinstance(item_e1_plus, dict) else []
    cd_e1 = [int(x) for x in item_e1.get("creation_dates", []) if is_int(x)] if isinstance(item_e1, dict) else []
    cd_e1_plus = [int(x) for x in item_e1_plus.get("creation_dates", []) if is_int(x)] if isinstance(item_e1_plus, dict) else []
    newest_under_e1 = max(cd_e1) if cd_e1 else None
    newest_under_e1_plus = max(cd_e1_plus) if cd_e1_plus else None

    calibration_present_under_e1 = (1509657 in ids_e1)
    calibration_present_under_e1_plus = (1509657 in ids_e1_plus)

    # Exclusive bound evidence: at bound E1 the calibration post created at E1
    # is absent; raising the bound by one returns it, increasing the total by
    # exactly its count (1); likewise at E2.
    exclusive_confirmed = bool(
        delta_e1_plus == 1
        and delta_e2_plus == 1
        and newest_under_e1 is not None and newest_under_e1 < E1
        and calibration_present_under_e1 is False
        and calibration_present_under_e1_plus is True
        # when the calibration post is returned at bound E1+1 its epoch equals E1
        and newest_under_e1_plus == E1
    )
    exclusive_evidence_observed = bool(
        delta_e1_plus is not None and delta_e2_plus is not None
        and newest_under_e1 is not None
        and calibration_present_under_e1 is not None
    )

    return {
        "evaluated": bool(requested or item_requested),
        "requested_total_epochs": requested,
        "requested_item_probe_epochs": item_requested,
        "totals_observed": {str(e): num(totals, e) for e in requested},
        "item_probes": {
            str(E1): {
                "question_ids": ids_e1,
                "creation_dates": cd_e1,
                "has_more": item_e1.get("has_more") if isinstance(item_e1, dict) else None,
                "request_seq": item_e1.get("request_seq") if isinstance(item_e1, dict) else None,
                "timestamp": item_e1.get("timestamp") if isinstance(item_e1, dict) else None,
            },
            str(E1 + 1): {
                "question_ids": ids_e1_plus,
                "creation_dates": cd_e1_plus,
                "has_more": item_e1_plus.get("has_more") if isinstance(item_e1_plus, dict) else None,
                "request_seq": item_e1_plus.get("request_seq") if isinstance(item_e1_plus, dict) else None,
                "timestamp": item_e1_plus.get("timestamp") if isinstance(item_e1_plus, dict) else None,
            },
        },
        "evidence": {
            "calibration_post_1509657_creation_epoch": E1,
            "total_todate_E1_minus_1": e1_minus,
            "total_todate_E1": obs_e1,
            "total_todate_E1_plus_1": e1_plus,
            "delta_E1_bound_to_E1_plus_1": delta_e1_plus,
            "total_todate_E2": obs_e2,
            "total_todate_E2_plus_1": e2_plus,
            "delta_E2_bound_to_E2_plus_1": delta_e2_plus,
            "newest_creation_date_under_todate_E1": newest_under_e1,
            "newest_creation_date_under_todate_E1_plus_1": newest_under_e1_plus,
            "calibration_1509657_in_items_at_todate_E1": calibration_present_under_e1,
            "calibration_1509657_in_items_at_todate_E1_plus_1": calibration_present_under_e1_plus,
            "total_todate_E0_minus_1": e0_minus,
            "total_todate_E0": obs_e0,
            "total_todate_E0_plus_1": e0_plus,
            "live_questions_created_exactly_at_E0": live_at_e0,
            "total_todate_C_minus_1": c_minus,
            "total_todate_C": obs_c,
            "live_questions_created_exactly_at_C_minus_1": live_at_c_minus,
        },
        "todate_semantics": "exclusive_creation_date_lt_todate" if exclusive_confirmed else "unresolved",
        "exclusive_bound_confirmed": exclusive_confirmed,
        "evidence_observed": exclusive_evidence_observed,
        "implication": {
            "if_exclusive": "todate=X counts live questions with creation_date < X; the dump eligibility CreationDate < C uses the same strict bound",
            "dump_content_end": "with exclusive todate, O(E0)=live creation < E0 excludes dump questions created exactly at E0; live_questions_created_exactly_at_E0=0 shows every dump question at epoch E0 is deleted live, so D-O(E0)=6478 equals the deleted dump count",
        },
    }


# ---------------------------------------------------------------------------
# Gates and verdict
# ---------------------------------------------------------------------------
def analyse(dep: Any, calls: dict[str, Any], quota_summary: dict[str, Any],
            snapshot_date: str = config.QUERY_DATE, mode: str = "live") -> dict[str, Any]:
    """Compute totals table, arithmetic, sample check, gates, verdict, checks lines."""
    E0, E1, E2, C = config.EPOCHS
    D_eff = dep.D if is_int(getattr(dep, "D", None)) else config.EXPECTED_D
    dep_ok = bool(getattr(dep, "ok", False))

    observed = dict(calls.get("observed", {}))
    epoch_records = dict(calls.get("epoch_records", {}))
    ledger = list(calls.get("ledger", []))
    preflight = dict(calls.get("preflight", {}))
    artificial = dict(calls.get("artificial", {}))
    batch = dict(calls.get("batch", {}))
    api_status_raw = dict(calls.get("api_status", {}))
    boundary_raw = dict(calls.get("boundary", {}))

    # ---- totals rows ---------------------------------------------------------
    rows = []
    residual_map = {}
    epoch_pass = {}
    for label, epoch in zip(config.EPOCH_LABELS, config.EPOCHS):
        ref = config.REFERENCE_TOTALS[epoch]
        obs = observed.get(epoch)
        obs_int = int(obs) if is_int(obs) else None
        residual = (obs_int - ref) if obs_int is not None else None
        rec = epoch_records.get(epoch)
        ts = rec.get("ts") if isinstance(rec, dict) else None
        row_date_ok = bool(ts and str(ts)[:10] == snapshot_date)
        row_match = bool(residual == 0)
        epoch_pass[label] = bool(row_match and row_date_ok and obs_int is not None)
        residual_map[label] = residual
        rows.append({
            "label": label,
            "epoch": epoch,
            "utc": config.EPOCH_UTC[epoch],
            "reference": ref,
            "observed": obs_int,
            "residual": residual,
            "match": row_match,
            "query_timestamp": ts,
            "query_date": str(ts)[:10] if ts else None,
            "query_date_ok": row_date_ok,
            "request_seq": rec.get("seq") if isinstance(rec, dict) else None,
            "status_code": rec.get("status_code") if isinstance(rec, dict) else None,
            "content_encoding": rec.get("content_encoding") if isinstance(rec, dict) else None,
            "elapsed_ms": rec.get("elapsed_ms") if isinstance(rec, dict) else None,
            "wrapper_keys": rec.get("wrapper_keys") if isinstance(rec, dict) else None,
            "total": rec.get("total") if isinstance(rec, dict) else None,
            "quota_max": rec.get("quota_max") if isinstance(rec, dict) else None,
            "quota_remaining": rec.get("quota_remaining") if isinstance(rec, dict) else None,
        })

    observed_all_integers = all(is_int(observed.get(e)) for e in config.EPOCHS)
    obs_seq = [observed.get(e) for e in config.EPOCHS]
    observed_monotone = bool(observed_all_integers
                             and obs_seq[0] <= obs_seq[1] <= obs_seq[2] <= obs_seq[3])
    totals_match = bool(observed_all_integers and all(r == 0 for r in residual_map.values()))

    # ---- Date gate: every recorded request and every census request --------
    census_ts = [epoch_records.get(e, {}).get("ts") for e in config.EPOCHS
                 if isinstance(epoch_records.get(e), dict) and epoch_records.get(e, {}).get("ts")]
    ledger_ts = [rec.get("ts") for rec in ledger if rec.get("ts")]
    all_dates = sorted({str(ts)[:10] for ts in ledger_ts})
    census_dates = sorted({str(ts)[:10] for ts in census_ts})
    date_ok = bool(
        len(census_ts) == len(config.EPOCHS)
        and all(str(ts)[:10] == snapshot_date for ts in census_ts)
        and ledger_ts and all(str(ts)[:10] == snapshot_date for ts in ledger_ts)
    )

    # ---- Preflight / endpoint semantics -------------------------------------
    pf_method = preflight.get("method")
    pf_valid = False
    if pf_method == "filter_total":
        pf_valid = bool(preflight.get("p1_total") == 2 and preflight.get("p2_total") == 0)
    elif pf_method == "filter_default_items":
        p1b_ids = preflight.get("p1b_ids") or []
        pf_valid = bool(preflight.get("p1b_items_count") == 2
                        and len(p1b_ids) == 2
                        and set(int(x) for x in p1b_ids) == set(config.CALIBRATION_PAIR_IDS)
                        and preflight.get("p2b_items_count") == 0)
    endpoint_semantics_pass = pf_valid

    # ---- Artificial posts (diagnostic; fallback conflict rule) --------------
    p3_total = artificial.get("p3_total")
    art_creation_dates = [int(x) for x in artificial.get("creation_dates", []) if is_int(x)] \
        if isinstance(artificial.get("creation_dates"), list) else []
    art_ids = [int(x) for x in artificial.get("ids", []) if is_int(x)] \
        if isinstance(artificial.get("ids"), list) else []
    inside_cutoff_ids = [int(x) for x in artificial.get("inside_cutoff_ids", []) if is_int(x)] \
        if isinstance(artificial.get("inside_cutoff_ids"), list) else []
    p3_positive = is_int(p3_total) and p3_total > 0
    if p3_positive:
        recomputed_inside = [i for i, cd in zip(art_ids, art_creation_dates)
                             if cd < config.EXPECTED_C]
        if recomputed_inside:
            inside_cutoff_ids = recomputed_inside
        elif not art_creation_dates:
            # Posts exist but their epochs could not be read: conservative conflict.
            inside_cutoff_ids = [int(x) for x in config.ARTIFICIAL_IDS]
        artificial_conflict = bool(inside_cutoff_ids)
    else:
        artificial_conflict = False
    artificial_post_pass = not artificial_conflict
    excluded_per_epoch: dict[str, int] = {}
    excluded_totals_per_epoch: dict[str, int | None] = {}
    if p3_positive and art_creation_dates:
        for e in config.EPOCHS:
            cnt = sum(1 for cd in art_creation_dates if cd < e)
            excluded_per_epoch[str(e)] = cnt
            obs_e = observed.get(e)
            excluded_totals_per_epoch[str(e)] = (int(obs_e) - cnt) if is_int(obs_e) else None
    else:
        for e in config.EPOCHS:
            excluded_per_epoch[str(e)] = 0
            obs_e = observed.get(e)
            excluded_totals_per_epoch[str(e)] = int(obs_e) if is_int(obs_e) else None

    # ---- Structure gate ------------------------------------------------------
    t_a = batch.get("tA")
    t_b = batch.get("tB")
    t_a_int = int(t_a) if is_int(t_a) else None
    t_b_int = int(t_b) if is_int(t_b) else None
    foreign_a = [int(x) for x in batch.get("foreign_ids_A", []) if is_int(x)] \
        if isinstance(batch.get("foreign_ids_A"), list) else []
    foreign_b = [int(x) for x in batch.get("foreign_ids_B", []) if is_int(x)] \
        if isinstance(batch.get("foreign_ids_B"), list) else []
    page_limit_exceeded = bool(batch.get("page_limit_exceeded"))
    batch_absent_ids_a = batch.get("absent_ids_A")
    batch_absent_ids_b = batch.get("absent_ids_B")

    k_a = (config.AUDIT_N // 2 - t_a_int) if t_a_int is not None else None
    k_b = (config.AUDIT_N // 2 - t_b_int) if t_b_int is not None else None
    k = (config.AUDIT_N - t_a_int - t_b_int) if (t_a_int is not None and t_b_int is not None) else None

    structure_violations: list[str] = []
    if not observed_all_integers:
        missing = [label for label, e in zip(config.EPOCH_LABELS, config.EPOCHS)
                   if not is_int(observed.get(e))]
        structure_violations.append(f"observed_totals_missing_or_non_integer:{missing}")
    if observed_all_integers and not observed_monotone:
        structure_violations.append(f"observed_totals_not_monotone:{obs_seq}")
    if not (is_int(t_a) and 0 <= t_a <= config.AUDIT_N // 2):
        structure_violations.append(f"batch_A_total_malformed:{t_a}")
    if not (is_int(t_b) and 0 <= t_b <= config.AUDIT_N // 2):
        structure_violations.append(f"batch_B_total_malformed:{t_b}")
    if foreign_a or foreign_b:
        structure_violations.append(f"batch_foreign_ids:{foreign_a + foreign_b}")
    if page_limit_exceeded:
        structure_violations.append("batch_fallback_page_limit_exceeded")
    if is_int(t_a) and is_int(t_b):
        if k is None or not (0 <= k <= config.AUDIT_N):
            structure_violations.append(f"absent_count_k_out_of_range:{k}")
        if k != k_a + k_b:
            structure_violations.append(f"k_not_equal_kA_plus_kB:{k}!={k_a}+{k_b}")
    structure_ok = len(structure_violations) == 0 and observed_all_integers

    # ---- Arithmetic / sample -------------------------------------------------
    arithmetic = compute_arithmetic(D_eff, observed)
    reference_identities_exact = bool(arithmetic["reference_identities_exact"])
    arithmetic_identity = bool(arithmetic["arithmetic_identity"])
    fingerprint = getattr(dep, "fingerprint", None)
    sample = compute_sample_stats(
        D_eff=D_eff,
        ref_deleted=int(arithmetic["reference"]["deleted_ref"]),
        fingerprint=fingerprint,
        batch_method=batch.get("method"),
        t_a=t_a_int,
        t_b=t_b_int,
        k_override=None,
    )
    # Batch-id fingerprints for provenance (independent of the live result).
    batch_ids_shas: dict[str, str] = {}
    try:
        ids = list(getattr(dep, "ids", []))
        if len(ids) == config.AUDIT_N:
            import hashlib
            batch_a = ";".join(str(i) for i in ids[:config.AUDIT_N // 2])
            batch_b = ";".join(str(i) for i in ids[config.AUDIT_N // 2:])
            batch_ids_shas = {
                "A": hashlib.sha256(batch_a.encode()).hexdigest(),
                "B": hashlib.sha256(batch_b.encode()).hexdigest(),
            }
    except (TypeError, ValueError):
        batch_ids_shas = {}
    sample["batch_A_ids_sha256"] = batch_ids_shas.get("A")
    sample["batch_B_ids_sha256"] = batch_ids_shas.get("B")
    sample["sample_gate"] = bool(sample["sample_gate"])
    sample["interval_contains_k"] = bool(sample["interval_contains_k"])

    # ---- Boundary diagnostics -------------------------------------------------
    boundary = compute_boundary_diagnostics(observed, boundary_raw)

    # ---- API status ----------------------------------------------------------
    api_failed = bool(api_status_raw.get("failed"))
    quota_failure = bool(api_status_raw.get("quota_failure"))
    api_failure_info = api_status_raw.get("api_failure")
    api_completion_pass = bool(not api_failed and not quota_failure)

    totals_gate = bool(totals_match and structure_ok and date_ok and reference_identities_exact)

    quota = dict(quota_summary)
    quota_gate_pass = bool(
        is_int(quota.get("requests_made"))
        and quota.get("requests_made") <= config.PLAN_QUOTA
        and not quota_failure
    )

    gates = {
        "dependency_integrity_gate": {
            "pass": dep_ok,
            "value": {
                "problems": list(getattr(dep, "problems", [])),
                "D": dep.D, "E0": dep.E0, "E1": dep.E1, "E2": dep.E2, "C": dep.C,
                "ids_count": len(getattr(dep, "ids", [])),
                "ids_fingerprint": fingerprint,
                "agree_count": getattr(dep, "agree_count", None),
            },
            "limit": "every INPUT VALIDATION assertion of the protocol holds on the staged dependency files",
        },
        "api_completion_gate": {
            "pass": api_completion_pass,
            "value": {
                "failed": api_failed,
                "api_failure": api_failure_info,
                "quota_failure": quota_failure,
                "requests_made": quota.get("requests_made"),
                "attempts_by_tag": quota.get("attempts_by_tag"),
            },
            "limit": "every required and executed call completed within the 300/day quota with no unresolved backoff",
        },
        "endpoint_semantics_gate": {
            "pass": endpoint_semantics_pass,
            "value": {
                "preflight_pair_total": preflight.get("p1_total"),
                "preflight_nonexistent_total": preflight.get("p2_total"),
                "preflight_artificial_total": preflight.get("p3_total"),
                "preflight_pair_default_items": preflight.get("p1b_items_count"),
                "preflight_nonexistent_default_items": preflight.get("p2b_items_count"),
                "method": pf_method,
            },
            "limit": "(P1 total 2 and P2 total 0) or fallback (default items lengths 2 and 0); otherwise cannot_tell",
        },
        "artificial_post_gate": {
            "pass": artificial_post_pass,
            "value": {
                "diagnostic_p3_total": p3_total,
                "artificial_ids": list(config.ARTIFICIAL_IDS),
                "details_items_count": artificial.get("details_items_count"),
                "creation_dates": art_creation_dates,
                "inside_cutoff_ids": inside_cutoff_ids,
                "conflict": artificial_conflict,
                "excluded_per_epoch": excluded_per_epoch,
                "excluded_totals_per_epoch": excluded_totals_per_epoch,
            },
            "limit": "no live artificial post 1000000001/1000000010 inside a cutoff (diagnostic); conflict returns cannot_tell",
        },
        "date_gate": {
            "pass": date_ok,
            "value": {
                "required_query_date": snapshot_date,
                "census_request_dates": census_dates,
                "all_request_dates": all_dates,
                "ledger_records": len(ledger),
                "census_records": len(census_ts),
            },
            "limit": "all recorded request timestamps and all four census requests on UTC date 2026-12-29",
        },
        "structure_gate": {
            "pass": structure_ok,
            "value": {
                "observed_totals_integers": observed_all_integers,
                "observed_totals": obs_seq,
                "observed_monotone": observed_monotone,
                "batch_method": batch.get("method"),
                "batch_A_total": t_a_int,
                "batch_B_total": t_b_int,
                "batch_A_absent": batch_absent_ids_a or None,
                "batch_B_absent": batch_absent_ids_b or None,
                "k": k,
                "k_a": k_a,
                "k_b": k_b,
                "foreign_ids": foreign_a + foreign_b,
                "violations": structure_violations,
            },
            "limit": "integer totals, O0<=O1<=O2<=O3, batch totals in 0..100, k=200-(tA+tB) in 0..200, no foreign ids",
        },
        "totals_gate": {
            "pass": totals_gate,
            "value": {
                "totals_match": totals_match,
                "structure_ok": structure_ok,
                "date_ok": date_ok,
                "reference_identities_exact": reference_identities_exact,
                "residuals": residual_map,
                "epoch_pass": epoch_pass,
            },
            "limit": "totals_match and structure_ok and date_ok and reference identities exact",
        },
        "arithmetic_gate": {
            "pass": arithmetic_identity,
            "value": {
                "deleted_observed": arithmetic["observed"]["deleted_observed"],
                "added_observed": arithmetic["observed"]["added_observed"],
                "gap_observed": arithmetic["observed"]["gap_observed"],
                "deltas_observed": arithmetic["observed"]["deltas_observed"],
                "deltas_sum_observed": arithmetic["observed"]["deltas_sum_observed"],
                "closure_residual": arithmetic["observed"]["identity_closure_residual"],
                "gap_identity_residual": arithmetic["observed"]["identity_gap_residual"],
                "delta_sum_residual": arithmetic["observed"]["identity_delta_sum_residual"],
            },
            "limit": "deleted-added==gap; sum(deltas)==added; D-O3==(D-O0)-(O3-O0)",
        },
        "reference_arithmetic_gate": {
            "pass": reference_identities_exact,
            "value": {
                "deleted_ref": arithmetic["reference"]["deleted_ref"],
                "added_ref": arithmetic["reference"]["added_ref"],
                "gap_ref": arithmetic["reference"]["gap_ref"],
                "deltas_ref": arithmetic["reference"]["deltas_ref"],
                "deltas_sum_ref": arithmetic["reference"]["deltas_sum_ref"],
                "closure_deleted_minus_added": arithmetic["reference"]["closure_deleted_minus_added"],
                "closure_residual": arithmetic["reference"]["closure_residual"],
            },
            "limit": "independent reference arithmetic: 414451-407973=6478; 408150-407973=177; 414451-408150=6301; 6478-177=6301; deltas [149,14,14] sum 177",
        },
        "sample_gate": {
            "pass": bool(sample["sample_gate"]),
            "value": {
                "batch_A_total": sample["batch_A_total"],
                "batch_B_total": sample["batch_B_total"],
                "k": k,
                "k_a": k_a,
                "k_b": k_b,
                "observed_absent_share": sample["observed_absent_share"],
                "reference_deleted_share": sample["reference_deleted_share_p_ref"],
                "expected_absent_count": sample["expected_absent_count"],
                "rough_band": list(config.DIRECTION_ROUGH_BAND),
                "binomial_interval": [sample["binomial_exact_95pct_interval"]["L"],
                                      sample["binomial_exact_95pct_interval"]["U"]],
                "binomial_coverage": sample["binomial_exact_95pct_interval"]["coverage_of_integer_interval"],
                "hypergeom_interval": [sample["hypergeom_exact_95pct_interval"]["L"],
                                       sample["hypergeom_exact_95pct_interval"]["U"]],
                "hypergeom_coverage": sample["hypergeom_exact_95pct_interval"]["coverage_of_integer_interval"],
                "interval_contains_k": sample["interval_contains_k"],
                "rough_band_contains_k": sample["rough_band_contains_k"],
            },
            "limit": "0<=k<=200 and L<=k<=U with exact L,U = scipy.stats.binom.ppf(0.025/0.975, 200, 6478/414451) computed at runtime",
        },
        "quota_gate": {
            "pass": quota_gate_pass,
            "value": {
                "requests_made": quota.get("requests_made"),
                "retries": quota.get("retries"),
                "sleeps_count": len(quota.get("sleeps", [])),
                "sleep_seconds_total": quota.get("sleep_seconds_total"),
                "quota_max_seen": quota.get("quota_max_seen"),
                "quota_remaining_min": quota.get("quota_remaining_min"),
                "quota_remaining_first_observed": quota.get("quota_remaining_first_observed"),
                "quota_remaining_last_observed": quota.get("quota_remaining_last_observed"),
                "plan_quota_per_day": config.PLAN_QUOTA,
            },
            "limit": "requests_made <= 300/day per IP (no API key) and no quota exhaustion before a required call",
        },
        "todate_semantics_diagnostic": {
            "pass": bool((not boundary["evaluated"]) or boundary["exclusive_bound_confirmed"]),
            "value": {
                "evaluated": boundary["evaluated"],
                "totals_observed": boundary["totals_observed"],
                "evidence": boundary["evidence"],
                "todate_semantics": boundary["todate_semantics"],
            },
            "limit": "diagnostic only (not a verdict input): confirms todate is an exclusive bound (creation_date < todate)",
        },
    }

    # ---- Verdict (fixed rule order) ------------------------------------------
    def reject(reason: str, detail: dict[str, Any], rule_step: str) -> dict[str, Any]:
        return {
            "category": "cannot_tell",
            "reason": reason,
            "detail": detail,
            "rule_step": rule_step,
            "gate_pass": {name: bool(g["pass"]) for name, g in gates.items()},
            "gate_failures": [name for name, g in gates.items() if not g["pass"]],
            "conditions": {
                "totals_match": totals_match,
                "structure_ok": structure_ok,
                "date_ok": date_ok,
                "arithmetic_identity": arithmetic_identity,
                "reference_identities_exact": reference_identities_exact,
                "totals_gate": totals_gate,
                "sample_gate": bool(sample["sample_gate"]),
                "k_in_interval": bool(sample["interval_contains_k"]),
                "k": k,
                "interval": [sample["binomial_exact_95pct_interval"]["L"],
                             sample["binomial_exact_95pct_interval"]["U"]],
            },
        }

    if not dep_ok:
        verdict = reject("dependency_integrity_failure",
                         {"problems": list(getattr(dep, "problems", []))},
                         "rule_1_dependency_integrity")
    elif not api_completion_pass or not endpoint_semantics_pass:
        detail = {
            "api_failure": api_failure_info,
            "quota_failure": quota_failure,
            "endpoint_semantics_resolved": endpoint_semantics_pass,
            "preflight_method": pf_method,
            "endpoint_semantics_unresolved": (not endpoint_semantics_pass),
        }
        verdict = reject("api_quota_or_backoff_failure", detail, "rule_2_api_or_endpoint_semantics")
    elif not artificial_post_pass:
        verdict = reject("artificial_post_conflict",
                         {"inside_cutoff_ids": inside_cutoff_ids,
                          "creation_dates": art_creation_dates,
                          "p3_total": p3_total},
                         "rule_3_artificial_post_conflict")
    elif not date_ok:
        verdict = reject("query_date_not_2026-12-29",
                         {"required": snapshot_date,
                          "census_dates": census_dates,
                          "all_request_dates": all_dates},
                         "rule_4_date_gate")
    elif not totals_gate:
        verdict = reject("totals_mismatch",
                         {"residuals": residual_map,
                          "structure_violations": structure_violations,
                          "epoch_pass": epoch_pass,
                          "totals_match": totals_match,
                          "structure_ok": structure_ok,
                          "date_ok": date_ok,
                          "reference_identities_exact": reference_identities_exact},
                         "rule_5_totals_and_structure")
    elif arithmetic_identity and bool(sample["sample_gate"]):
        interval = sample["binomial_exact_95pct_interval"]
        verdict = {
            "category": "supported",
            "reason": "all_gates_pass",
            "detail": {
                "totals": {str(e): observed.get(e) for e in config.EPOCHS},
                "residuals": residual_map,
                "deleted": arithmetic["observed"]["deleted_observed"],
                "added": arithmetic["observed"]["added_observed"],
                "gap": arithmetic["observed"]["gap_observed"],
                "deltas": arithmetic["observed"]["deltas_observed"],
                "k": k,
                "binomial_interval": [interval["L"], interval["U"]],
                "observed_absent_share": sample["observed_absent_share"],
                "reference_deleted_share": sample["reference_deleted_share_p_ref"],
            },
            "rule_step": "rule_6_supported",
            "gate_pass": {name: bool(g["pass"]) for name, g in gates.items()},
            "gate_failures": [name for name, g in gates.items() if not g["pass"]],
            "conditions": {
                "totals_match": totals_match,
                "structure_ok": structure_ok,
                "date_ok": date_ok,
                "arithmetic_identity": arithmetic_identity,
                "reference_identities_exact": reference_identities_exact,
                "totals_gate": totals_gate,
                "sample_gate": bool(sample["sample_gate"]),
                "k_in_interval": bool(sample["interval_contains_k"]),
                "k": k,
                "interval": [interval["L"], interval["U"]],
            },
        }
    elif arithmetic_identity and not bool(sample["sample_gate"]):
        verdict = {
            "category": "not_supported",
            "reason": "absent_count_outside_exact_95pct_interval",
            "detail": {
                "k": k,
                "binomial_interval": [sample["binomial_exact_95pct_interval"]["L"],
                                      sample["binomial_exact_95pct_interval"]["U"]],
                "observed_absent_share": sample["observed_absent_share"],
                "reference_deleted_share": sample["reference_deleted_share_p_ref"],
                "deletes_match_reference": arithmetic["observed"]["deleted_observed"] == arithmetic["reference"]["deleted_ref"],
            },
            "rule_step": "rule_7_not_supported",
            "gate_pass": {name: bool(g["pass"]) for name, g in gates.items()},
            "gate_failures": [name for name, g in gates.items() if not g["pass"]],
            "conditions": {
                "totals_match": totals_match,
                "structure_ok": structure_ok,
                "date_ok": date_ok,
                "arithmetic_identity": arithmetic_identity,
                "reference_identities_exact": reference_identities_exact,
                "totals_gate": totals_gate,
                "sample_gate": bool(sample["sample_gate"]),
                "k_in_interval": bool(sample["interval_contains_k"]),
                "k": k,
                "interval": [sample["binomial_exact_95pct_interval"]["L"],
                             sample["binomial_exact_95pct_interval"]["U"]],
            },
        }
    else:
        verdict = reject("unexpected_consistency_failure",
                         {"arithmetic_identity": arithmetic_identity,
                          "sample_gate": bool(sample["sample_gate"]),
                          "totals_gate": totals_gate},
                         "rule_8_unexpected_consistency_failure")

    totals_section = {
        "epoch_order": list(config.EPOCHS),
        "epoch_labels": list(config.EPOCH_LABELS),
        "rows": rows,
        "reference_totals": {str(e): config.REFERENCE_TOTALS[e] for e in config.EPOCHS},
        "totals_match": totals_match,
        "all_epoch_residuals_zero": bool(all(r == 0 for r in residual_map.values())),
        "observed_all_integers": observed_all_integers,
        "observed_totals": obs_seq,
        "observed_monotone": observed_monotone,
        "epoch_pass": epoch_pass,
        "date_ok": date_ok,
        "structure_ok": structure_ok,
        "structure_violations": structure_violations,
    }

    del_sample = dict(sample)
    del_sample["k"] = k
    del_sample["k_a"] = k_a
    del_sample["k_b"] = k_b
    del_sample["batch_tA"] = t_a_int
    del_sample["batch_tB"] = t_b_int
    del_sample["batch_method"] = batch.get("method")
    del_sample["batch_A_absent_ids"] = batch_absent_ids_a
    del_sample["batch_B_absent_ids"] = batch_absent_ids_b
    del_sample["batch_A_ids_sha256"] = batch_ids_shas.get("A")
    del_sample["batch_B_ids_sha256"] = batch_ids_shas.get("B")
    del_sample["sample_gate"] = bool(sample["sample_gate"])

    api_status = {
        "failed": api_failed,
        "quota_failure": quota_failure,
        "api_failure": api_failure_info,
        "endpoint_semantics_resolved": endpoint_semantics_pass,
        "preflight_method": pf_method,
        "semantics_unresolved": not endpoint_semantics_pass,
        "attempted_tags": api_status_raw.get("attempted_tags", []),
        "missing_tags": api_status_raw.get("missing_tags", []),
    }

    result = {
        "experiment_id": config.EXPERIMENT_ID,
        "mode": mode,
        "snapshot_date": snapshot_date,
        "totals": totals_section,
        "arithmetic": arithmetic,
        "deletion_sample": del_sample,
        "boundary_diagnostics": boundary,
        "api_status": api_status,
        "quota_ledger": quota,
        "gates": gates,
        "verdict": verdict,
        "checks_lines": [],
    }
    result["checks_lines"] = build_checks_lines(result)
    return result


# ---------------------------------------------------------------------------
# One-line checks (value, limit, pass/fail) for metadata
# ---------------------------------------------------------------------------
def build_checks_lines(result: dict[str, Any]) -> list[str]:
    gates = result["gates"]
    totals = result["totals"]
    arith = result["arithmetic"]
    sample = result["deletion_sample"]
    quota = result["quota_ledger"]
    boundary = result["boundary_diagnostics"]
    verdict = result["verdict"]
    dep_gate = gates["dependency_integrity_gate"]["value"]

    lines: list[str] = []

    def emit(name: str, value: str, limit: str, result_word: str) -> None:
        lines.append(f"{name} | value={value} | limit={limit} | result={result_word}")

    dep_files_ok = dep_gate.get("problems", []) == []
    emit(
        "dependency_integrity_gate",
        (f"ok={str(gates['dependency_integrity_gate']['pass']).lower()} problems={len(dep_gate.get('problems', []))} "
         f"D={dep_gate.get('D')} E0={dep_gate.get('E0')} E1={dep_gate.get('E1')} "
         f"E2={dep_gate.get('E2')} C={dep_gate.get('C')} ids_count={dep_gate.get('ids_count')} "
         f"fingerprint={dep_gate.get('ids_fingerprint')} agree_count={dep_gate.get('agree_count')} "
         f"dependency_files_sha256_ok={str(dep_files_ok).lower()}"),
        "all INPUT VALIDATION assertions on staged dependency art_yKVwfj3GK0je (5 files with frozen SHA-256)",
        yn(gates["dependency_integrity_gate"]["pass"]),
    )

    ac = gates["api_completion_gate"]["value"]
    emit(
        "api_completion_gate",
        (f"failed={str(ac['failed']).lower()} quota_failure={str(ac['quota_failure']).lower()} "
         f"api_failure={ac['api_failure']} requests_made={ac['requests_made']} "
         f"attempts_by_tag={ac['attempts_by_tag']}"),
        "every required and executed call completed within the 300/day quota with no unresolved server backoff or quota exhaustion",
        yn(gates["api_completion_gate"]["pass"]),
    )

    for row in totals["rows"]:
        emit(
            f"epoch_total_{row['label']}",
            (f"epoch={row['epoch']} utc={row['utc']} observed={row['observed']} "
             f"reference={row['reference']} residual={row['residual']} "
             f"query_timestamp={row['query_timestamp']} query_date={row['query_date']} "
             f"status={row['status_code']} request_seq={row['request_seq']}"),
            f"observed=={row['reference']} (integer) and request UTC date {result['snapshot_date']}",
            yn(row["match"] and row["query_date_ok"] and row["observed"] is not None),
        )

    emit(
        "date_gate",
        (f"required={result['snapshot_date']} census_dates={totals['rows'][0]['query_date']}"
         f"..{totals['rows'][-1]['query_date']} all_request_dates={gates['date_gate']['value']['all_request_dates']} "
         f"ledger_records={gates['date_gate']['value']['ledger_records']} census_records={gates['date_gate']['value']['census_records']}"),
        "all recorded request timestamps and all four census requests on UTC date 2026-12-29",
        yn(gates["date_gate"]["pass"]),
    )

    pf = gates["endpoint_semantics_gate"]["value"]
    emit(
        "endpoint_semantics_gate",
        (f"P1_pair_total={pf['preflight_pair_total']} P2_nonexistent_total={pf['preflight_nonexistent_total']} "
         f"P3_artificial_total={pf['preflight_artificial_total']} fallback_pair_items={pf['preflight_pair_default_items']} "
         f"fallback_nonexistent_items={pf['preflight_nonexistent_default_items']} method={pf['method']}"),
        "(P1 total 2 and P2 total 0) or fallback items lengths 2 and 0; else cannot_tell endpoint_semantics_resolved=false",
        yn(gates["endpoint_semantics_gate"]["pass"]),
    )

    ap = gates["artificial_post_gate"]["value"]
    emit(
        "artificial_post_gate",
        (f"diagnostic_p3_total={ap['diagnostic_p3_total']} ids={ap['artificial_ids']} "
         f"details_items={ap['details_items_count']} inside_cutoff_ids={ap['inside_cutoff_ids']} "
         f"conflict={str(ap['conflict']).lower()} excluded_per_epoch={ap['excluded_per_epoch']} "
         f"excluded_totals_per_epoch={ap['excluded_totals_per_epoch']}"),
        "no live artificial post 1000000001/1000000010 inside any cutoff; diagnostic only unless conflict",
        yn(gates["artificial_post_gate"]["pass"]),
    )

    st = gates["structure_gate"]["value"]
    emit(
        "structure_gate",
        (f"observed_integers={str(st['observed_totals_integers']).lower()} observed={st['observed_totals']} "
         f"monotone={str(st['observed_monotone']).lower()} batch_method={st['batch_method']} "
         f"tA={st['batch_A_total']} tB={st['batch_B_total']} in_0_100=true k={st['k']} in_0_200="
         f"{str(is_int(st['k']) and 0 <= st['k'] <= config.AUDIT_N).lower()} kA={st['k_a']} kB={st['k_b']} "
         f"k==kA+kB={str(st['k']==(st['k_a']+st['k_b']) if is_int(st['k']) and is_int(st['k_a']) and is_int(st['k_b']) else False).lower()} "
         f"foreign_ids={st['foreign_ids']} violations={st['violations']}"),
        "integer totals, O0<=O1<=O2<=O3, batch totals in 0..100, k=200-(tA+tB) in 0..200, no foreign ids",
        yn(gates["structure_gate"]["pass"]),
    )

    tg = gates["totals_gate"]["value"]
    emit(
        "totals_gate",
        (f"totals_match={str(tg['totals_match']).lower()} structure_ok={str(tg['structure_ok']).lower()} "
         f"date_ok={str(tg['date_ok']).lower()} reference_identities_exact={str(tg['reference_identities_exact']).lower()} "
         f"residuals={tg['residuals']} epoch_pass={tg['epoch_pass']}"),
        "totals_match and structure_ok and date_ok and reference identities exact",
        yn(gates["totals_gate"]["pass"]),
    )

    ao = gates["arithmetic_gate"]["value"]
    emit(
        "arithmetic_gate",
        (f"D={arith['D']} deleted={ao['deleted_observed']} added={ao['added_observed']} gap={ao['gap_observed']} "
         f"deltas={ao['deltas_observed']} deltas_sum={ao['deltas_sum_observed']} "
         f"(deleted-added)-gap={ao['closure_residual']} (D-O3)-((D-O0)-(O3-O0))={ao['gap_identity_residual']} "
         f"sum(deltas)-added={ao['delta_sum_residual']}"),
        "deleted-added==gap; sum(deltas)==added; D-O3==(D-O0)-(O3-O0); residuals 0",
        yn(gates["arithmetic_gate"]["pass"]),
    )

    ro = gates["reference_arithmetic_gate"]["value"]
    emit(
        "reference_arithmetic_gate",
        (f"D-REF_E0={ro['deleted_ref']} REF_C-REF_E0={ro['added_ref']} D-REF_C={ro['gap_ref']} "
         f"deleted_ref-added_ref={ro['closure_deleted_minus_added']} "
         f"closure_residual={ro['closure_residual']} deltas_ref={ro['deltas_ref']} deltas_sum_ref={ro['deltas_sum_ref']}"),
        "independent reference arithmetic: 414451-407973=6478; 408150-407973=177; 414451-408150=6301; 6478-177=6301; deltas [149,14,14] sum 177; residual 0",
        yn(gates["reference_arithmetic_gate"]["pass"]),
    )

    sg = gates["sample_gate"]["value"]
    bint = sample["binomial_exact_95pct_interval"]
    hg = sample["hypergeom_exact_95pct_interval"]
    bt = sample.get("binomial_tails") or {}
    emit(
        "sample_gate",
        (f"tA={sg['batch_A_total']} tB={sg['batch_B_total']} k={sg['k']} kA={sg['k_a']} kB={sg['k_b']} "
         f"observed_share={fmt10(sg['observed_absent_share'])} reference_share={fmt10(sg['reference_deleted_share'])} "
         f"expected_k={fmt10(sg['expected_absent_count'])} rough_band={sg['rough_band']} "
         f"binomial_exact_95pct_interval=[{sg['binomial_interval'][0]},{sg['binomial_interval'][1]}] "
         f"binomial_coverage={fmt10(sg['binomial_coverage'])} "
         f"hypergeom_interval=[{sg['hypergeom_interval'][0]},{sg['hypergeom_interval'][1]}] "
         f"hypergeom_coverage={fmt10(sg['hypergeom_coverage'])} "
         f"P(K<=k)={fmt10(bt.get('P_K_le_k'))} P(K>=k)={fmt10(bt.get('P_K_ge_k'))} "
         f"pmf(k)={fmt10(bt.get('pmf_at_k'))} interval_contains_k={str(sg['interval_contains_k']).lower()} "
         f"rough_band_contains_k={str(sg['rough_band_contains_k']).lower()} binom_method={bint['method']} "
         f"hypergeom_method={hg['method']}"),
        "0<=k<=200 and L<=k<=U; L,U = exact runtime quantiles scipy.stats.binom.ppf(0.025/0.975,200,6478/414451); rough 0..9 never used as the interval",
        yn(gates["sample_gate"]["pass"]),
    )

    qg = gates["quota_gate"]["value"]
    emit(
        "quota_gate",
        (f"requests_made={qg['requests_made']} retries={qg['retries']} sleeps={qg['sleeps_count']} "
         f"sleep_seconds={fmt10(qg['sleep_seconds_total'])} quota_max_seen={qg['quota_max_seen']} "
         f"quota_remaining_min={qg['quota_remaining_min']} first={qg['quota_remaining_first_observed']} "
         f"last={qg['quota_remaining_last_observed']} plan_quota={qg['plan_quota_per_day']}"),
        "requests_made <= 300/day per IP (no API key) and quota_remaining never exhausted before a required call",
        yn(gates["quota_gate"]["pass"]),
    )

    ev = boundary["evidence"]
    emit(
        "todate_semantics_diagnostic",
        (f"evaluated={str(boundary['evaluated']).lower()} totals_observed={boundary['totals_observed']} "
         f"delta_E1->E1+1={ev['delta_E1_bound_to_E1_plus_1']} delta_E2->E2+1={ev['delta_E2_bound_to_E2_plus_1']} "
         f"newest_creation_under_todate_E1={ev['newest_creation_date_under_todate_E1']} "
         f"calib1509657_at_E1={str(ev['calibration_1509657_in_items_at_todate_E1']).lower()} "
         f"calib1509657_at_E1+1={str(ev['calibration_1509657_in_items_at_todate_E1_plus_1']).lower()} "
         f"live_created_exactly_at_E0={ev['live_questions_created_exactly_at_E0']} "
         f"todate_semantics={boundary['todate_semantics']} exclusive_confirmed={str(boundary['exclusive_bound_confirmed']).lower()}"),
        "diagnostic only, not a verdict input: confirms Stack Exchange todate is an exclusive bound (creation_date < todate)",
        yn(gates["todate_semantics_diagnostic"]["pass"]),
    )

    vd = verdict["detail"] if isinstance(verdict.get("detail"), dict) else {}
    emit(
        "verdict_rule",
        (f"category={verdict['category']} reason={verdict['reason']} rule_step={verdict['rule_step']} "
         f"gate_failures={verdict['gate_failures']} detail={json_compact(vd)}"),
        "fixed rule order (dependency -> api/semantics -> artificial -> date -> totals -> totals_gate+arithmetic+sample -> not_supported if k outside interval -> unexpected cannot_tell); no gate waiver",
        verdict["category"],
    )

    return lines


def json_compact(obj: Any) -> str:
    import json
    try:
        return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return str(obj)
