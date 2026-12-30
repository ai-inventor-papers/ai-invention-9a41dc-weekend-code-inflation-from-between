#!/usr/bin/env python3
"""STEP 7: count-rule table, rule sensitivity flags, gate assembly and outcome string."""
from __future__ import annotations

from typing import Any

REPORTED_STRICT = 408157
EXPECTED_REQUIRED = 408150
TARGET_COUNT = 408150

RULE_META: dict[str, dict] = {
    "q_all": {
        "definition": "PostTypeId=1 rows with any CreationDate (no cutoff)",
        "category_raw": "nonprotocol_all_questions_no_cutoff",
        "category_excl": "nonprotocol_all_questions_no_cutoff",
    },
    "q_lt": {
        "definition": "PostTypeId=1 rows with epoch(CreationDate) < 1712475834 (protocol strict cutoff)",
        "category_raw": "protocol_strict_epoch_including_artificial_raw",
        "category_excl": "protocol",
    },
    "q_le": {
        "definition": "PostTypeId=1 rows with epoch(CreationDate) <= 1712475834 (inclusive cutoff)",
        "category_raw": "nonprotocol_inclusive_cutoff",
        "category_excl": "nonprotocol_inclusive_cutoff",
    },
    "q_eq": {
        "definition": "PostTypeId=1 rows with epoch(CreationDate) == 1712475834 (exactly the cutoff second)",
        "category_raw": "nonprotocol_exact_epoch",
        "category_excl": "nonprotocol_exact_epoch",
    },
    "q_date_lt": {
        "definition": "PostTypeId=1 rows with UTC CreationDate date < 2024-04-07 (epoch < 1712448000)",
        "category_raw": "nonprotocol_calendar_day_strict",
        "category_excl": "nonprotocol_calendar_day_strict",
    },
    "q_date_le": {
        "definition": "PostTypeId=1 rows with UTC CreationDate date <= 2024-04-07 (epoch < 1712534400)",
        "category_raw": "nonprotocol_calendar_day_inclusive",
        "category_excl": "nonprotocol_calendar_day_inclusive",
    },
    "q_apr7_before": {
        "definition": "PostTypeId=1 rows with 2024-04-07T00:00:00Z <= epoch < 1712475834 (Apr 7 before cutoff)",
        "category_raw": "nonprotocol_apr7_window_diagnostic",
        "category_excl": "nonprotocol_apr7_window_diagnostic",
    },
    "q_apr7_after": {
        "definition": "PostTypeId=1 rows with 1712475834 <= epoch < 2024-04-08T00:00:00Z (Apr 7 from cutoff to day end)",
        "category_raw": "nonprotocol_apr7_window_diagnostic",
        "category_excl": "nonprotocol_apr7_window_diagnostic",
    },
}

RULE_ORDER = ("q_all", "q_lt", "q_le", "q_eq", "q_date_lt", "q_date_le", "q_apr7_before", "q_apr7_after")


def count_rule_table(raw_counts: dict[str, int], noart_counts: dict[str, int]) -> list[dict]:
    """One table row per cutoff family with both raw and artificial-excluded counts and deltas."""
    rows: list[dict] = []
    for rule in RULE_ORDER:
        meta = RULE_META[rule]
        raw = int(raw_counts[rule])
        noart = int(noart_counts[rule])
        rows.append({
            "rule_name": rule,
            "definition": meta["definition"],
            "category": meta["category_raw"],
            "category_excluding_artificial_ids": meta["category_excl"],
            "protocol_variant": bool(rule == "q_lt"),  # the excluding-artificial variant of q_lt is protocol
            "count_all_rows": raw,
            "count_excluding_artificial_ids": noart,
            "delta_vs_408157": raw - REPORTED_STRICT,
            "delta_vs_408150": raw - EXPECTED_REQUIRED,
            "equals_408150": bool(raw == EXPECTED_REQUIRED),
            "abs_delta_7": bool(abs(raw - REPORTED_STRICT) == 7),
            "delta_excl_vs_408157": noart - REPORTED_STRICT,
            "delta_excl_vs_408150": noart - EXPECTED_REQUIRED,
            "equals_408150_excluding_artificial": bool(noart == EXPECTED_REQUIRED),
            "abs_delta_7_excluding_artificial": bool(abs(noart - REPORTED_STRICT) == 7),
        })
    return rows


def rule_sensitivity(raw_counts: dict[str, int], noart_counts: dict[str, int],
                     artificial_rows: list[dict], posts_meta: dict) -> dict:
    """Classify every rule variant (raw and artificial-excluded) against 408,150 and 408,157."""
    matches_408150: list[dict] = []
    abs_delta_7: list[dict] = []
    for rule in RULE_ORDER:
        meta = RULE_META[rule]
        raw = int(raw_counts[rule])
        noart = int(noart_counts[rule])
        for variant, count, category in (
            ("with_artificial_ids", raw, meta["category_raw"]),
            ("excluding_artificial_ids", noart, meta["category_excl"]),
        ):
            item = {"rule": rule, "variant": variant, "count": count, "category": category}
            if count == EXPECTED_REQUIRED:
                matches_408150.append(item)
            if abs(count - REPORTED_STRICT) == 7:
                abs_delta_7.append(item)

    protocol_eligible = int(noart_counts["q_lt"])
    strict_raw = int(raw_counts["q_lt"])
    nonprotocol_matches = [m for m in matches_408150 if m["category"] != "protocol"]
    calendar_matches = [m for m in matches_408150 if "calendar_day" in m["category"]]
    protocol_matches = [m for m in matches_408150 if m["category"] == "protocol"]

    art_question_before = 0
    for r in artificial_rows:
        if str(r.get("PostTypeId")) == "1" and r.get("epoch") is not None and int(r["epoch"]) < 1712475834:
            art_question_before += 1
    artificial_question_rows_all = sum(1 for r in artificial_rows if str(r.get("PostTypeId")) == "1")

    return {
        "target_counts": {"required_408150": EXPECTED_REQUIRED, "reported_strict_408157": REPORTED_STRICT},
        "protocol_eligible_count": protocol_eligible,
        "strict_raw_count": strict_raw,
        "strict_raw_equals_reported_408157": bool(strict_raw == REPORTED_STRICT),
        "strict_raw_delta_vs_reported_408157": strict_raw - REPORTED_STRICT,
        "protocol_eligible_delta_vs_reported_408157": protocol_eligible - REPORTED_STRICT,
        "protocol_eligible_delta_vs_required_408150": protocol_eligible - EXPECTED_REQUIRED,
        "protocol_count_gate_pass": bool(protocol_eligible == EXPECTED_REQUIRED),
        "matches_408150": matches_408150,
        "protocol_variant_matches_408150": bool(len(protocol_matches) > 0),
        "nonprotocol_variants_matching_408150": nonprotocol_matches,
        "calendar_day_variants_matching_408150": calendar_matches,
        "any_rule_variant_matches_408150": bool(len(matches_408150) > 0),
        "any_nonprotocol_rule_variant_matches_408150": bool(len(nonprotocol_matches) > 0),
        "abs_delta_7_from_408157": abs_delta_7,
        "any_variant_abs_delta_7": bool(len(abs_delta_7) > 0),
        "artificial_rows_in_posts": len(artificial_rows),
        "artificial_question_rows_all_types": artificial_question_rows_all,
        "artificial_question_rows_before_cutoff": art_question_before,
        "artificial_rows": artificial_rows,
        "notes": ("Protocol count is q_lt excluding artificial Ids (q_lt excluding_artificial_ids variant). "
                  "Calendar-day and inclusive/exact-epoch variants are supplementary nonprotocol diagnostics "
                  "and cannot pass the protocol count gate."),
    }


def assemble_gates(
    provenance_verified: bool,
    provenance_checks: dict,
    calibration_exact: bool,
    calibration_failed_question_ids: list[int],
    audit_pass: bool,
    audit_audited_count: int,
    audit_agree_count: int,
    protocol_eligible_count: int,
    strict_raw_count: int,
    sensitivity: dict,
) -> dict:
    """Assemble gate booleans, outcome string and formal verdict."""
    measurement_route_pass = bool(provenance_verified and calibration_exact and audit_pass)
    protocol_count_gate_pass = bool(protocol_eligible_count == EXPECTED_REQUIRED)
    protocol_conjunction = bool(provenance_verified and calibration_exact and audit_pass and protocol_count_gate_pass)

    gate_failures: list[str] = []
    if not provenance_verified:
        gate_failures.append("provenance_verified")
    if not calibration_exact:
        gate_failures.append("calibration_exact")
    if not audit_pass:
        gate_failures.append("parser_audit_gate")
    if not protocol_count_gate_pass:
        gate_failures.append("protocol_count_gate")

    if not provenance_verified:
        outcome = "provenance_failure_cannot_tell"
        verdict_basis = "provenance_verified_failed"
    elif not calibration_exact or not audit_pass:
        outcome = "measurement_route_failure_cannot_tell"
        verdict_basis = "measurement_route_gate_failed"
    elif protocol_count_gate_pass:
        outcome = "measurement_route_pass_protocol_count_gate_pass"
        verdict_basis = "protocol_conjunction_true_gate_inputs_pass_contrast_not_run"
    else:
        if protocol_eligible_count not in (REPORTED_STRICT, EXPECTED_REQUIRED):
            outcome = "measurement_route_pass_protocol_count_gate_fail_actual_count_deviation"
            verdict_basis = "protocol_count_gate_failed_protocol_eligible_deviation"
        elif sensitivity["any_nonprotocol_rule_variant_matches_408150"]:
            outcome = "measurement_route_pass_protocol_count_gate_fail_nonprotocol_rule_variant_matches_408150"
            verdict_basis = "protocol_count_gate_failed_nonprotocol_variant_matches_408150"
        elif protocol_eligible_count == REPORTED_STRICT:
            outcome = "measurement_route_pass_protocol_count_gate_fail_count_408157_unexplained"
            verdict_basis = "protocol_count_gate_failed_count_408157_unexplained"
        else:
            outcome = "measurement_route_pass_protocol_count_gate_fail_actual_count_deviation"
            verdict_basis = "protocol_count_gate_failed_protocol_eligible_deviation"

    gates = {
        "provenance_verified": bool(provenance_verified),
        "provenance_checks": provenance_checks,
        "calibration_exact": bool(calibration_exact),
        "calibration_failed_question_ids": calibration_failed_question_ids,
        "audit_pass": bool(audit_pass),
        "audit_audited_count": int(audit_audited_count),
        "audit_agree_count": int(audit_agree_count),
        "audit_min_agree": 190,
        "audit_n_required": 200,
        "measurement_route_pass": bool(measurement_route_pass),
        "protocol_eligible_count": int(protocol_eligible_count),
        "strict_observed_count": int(strict_raw_count),
        "reported_strict_count": REPORTED_STRICT,
        "required_protocol_count": EXPECTED_REQUIRED,
        "protocol_count_gate_pass": bool(protocol_count_gate_pass),
        "protocol_conjunction": bool(protocol_conjunction),
        "gate_failures": gate_failures,
        "formal_protocol_verdict": "cannot_tell",
        "formal_verdict": "cannot_tell",
        "verdict_basis": verdict_basis,
        "verdict_note": ("Gate rule: question count must equal exactly 408,150, both calibration records exact, "
                         "parser audit >=190 agreements; any gate failure returns cannot_tell. No weekend/weekday "
                         "contrast or bootstrap is run in this piece, so a passing conjunction still yields no "
                         "support/against/no_difference claim (formal verdict cannot_tell)."),
        "outcome": outcome,
    }
    return gates
