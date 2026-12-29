"""Gate checks (calibration, parser audit, question count) and verdict rule."""

from __future__ import annotations

import hashlib
from typing import Any, Optional

import numpy as np

from text_measures import calibration_targets, measure_markdown


def _measure_fields(measures: dict, idx: int) -> dict:
    share = measures["code_share"][idx]
    if share is None or (isinstance(share, float) and np.isnan(share)):
        share_val = None
        share_rounded = None
    else:
        share_val = float(share)
        share_rounded = float(round(share_val, 3))
    return {
        "raw_chars": int(measures["raw_chars"][idx]),
        "code_chars": int(measures["code_chars"][idx]),
        "outside_chars": int(measures["outside_chars"][idx]),
        "prose_words": int(measures["prose_words"][idx]),
        "code_share": share_val,
        "code_share_rounded_3dp": share_rounded,
    }


def evaluate_calibration(qids: np.ndarray, owners: np.ndarray, weekend: np.ndarray,
                         measures: dict) -> dict:
    """Apply the fixed calibration gate for questions 1509657 and 1509701.

    Target values come from text_measures.calibration_targets(); the target
    questions must actually occur in the parsed snapshot.  If a question is absent
    from the snapshot it is recorded as not found and the gate fails (never
    fabricated from an external source).
    """
    targets = calibration_targets()
    per_q = {}
    all_pass = True
    missing = []
    for qid in sorted(targets.keys()):
        tgt = targets[qid]
        hits = np.flatnonzero(qids == qid)
        if len(hits) == 0:
            missing.append(int(qid))
            per_q[str(qid)] = {
                "found_in_snapshot": False,
                "target": tgt,
                "computed": None,
                "checks": {"found": False},
                "pass": False,
            }
            all_pass = False
            continue
        idx = int(hits[0])
        found_multiple = len(hits) > 1
        mvals = _measure_fields(measures, idx)
        owner_val = int(owners[idx])
        day_label = "weekend" if bool(weekend[idx]) else "weekday"
        checks = {
            "found": True,
            "unique_qid_row": not found_multiple,
            "owner_equals_target": owner_val == int(tgt["owner"]),
            "day_label_equals_target": day_label == tgt["day_label"],
            "raw_chars_equals_target": mvals["raw_chars"] == int(tgt["raw_chars"]),
            "code_chars_equals_target": mvals["code_chars"] == int(tgt["code_chars"]),
            "outside_chars_equals_target": mvals["outside_chars"] == int(tgt["outside_chars"]),
            "prose_words_equals_target": mvals["prose_words"] == int(tgt["prose_words"]),
            "share_rounded_equals_target": (
                mvals["code_share_rounded_3dp"] is not None
                and abs(mvals["code_share_rounded_3dp"] - float(tgt["share_rounded_3dp"])) <= 1e-12
            ),
        }
        ok = all(checks.values())
        all_pass = all_pass and ok
        per_q[str(qid)] = {
            "found_in_snapshot": True,
            "target": tgt,
            "computed": {
                "owner_id": owner_val,
                "day_label": day_label,
                "raw_chars": mvals["raw_chars"],
                "code_chars": mvals["code_chars"],
                "outside_chars": mvals["outside_chars"],
                "prose_words": mvals["prose_words"],
                "code_share": mvals["code_share"],
                "code_share_rounded_3dp": round(mvals["code_share_rounded_3dp"], 3)
                if mvals["code_share_rounded_3dp"] is not None else None,
            },
            "checks": checks,
            "pass": bool(ok),
        }
    return {
        "calibration_pass": bool(all_pass),
        "missing_qids_in_snapshot": missing,
        "per_question": per_q,
    }


def evaluate_parser_audit(
    qids: np.ndarray,
    single_body_revision: np.ndarray,
    initial_text: list,
    route_a_raw: np.ndarray,
    route_a_code: np.ndarray,
    route_a_prose: np.ndarray,
    seed: int = 20261229,
    audit_n: int = 200,
    audit_min_agree: int = 190,
    code_raw_tol: int = 2,
    prose_tol: int = 1,
    logger=None,
) -> dict:
    """Hash-ordered 200-question parser audit between HTML and rendered Markdown routes.

    Candidate Ids are all questions with single_body_revision=True, sorted by
    SHA-256('20261229:<question Id>') ascending; the first audit_n are audited.
    Route A is the already-computed measure of archived Posts.Body HTML; route B
    is measure_markdown(initial_text) with Python-Markdown fenced_code.  Agreement
    requires |code_B-code_A| <= code_raw_tol, |raw_B-raw_A| <= code_raw_tol and
    |prose_B-prose_A| <= prose_tol.
    """
    cand_idx = np.flatnonzero(single_body_revision)
    hashed = []
    for pos, idx in enumerate(cand_idx.tolist()):
        q = int(qids[idx])
        h = hashlib.sha256((f"{seed}:{q}").encode("utf-8")).hexdigest()
        hashed.append((h, q, int(idx)))
    hashed.sort(key=lambda t: (t[0], t[1]))
    selected = hashed[:audit_n]

    rows = []
    agreements = 0
    disagreements = 0
    errors = 0

    for h, q, idx in selected:
        a_raw = int(route_a_raw[idx]); a_code = int(route_a_code[idx]); a_prose = int(route_a_prose[idx])
        try:
            mb = measure_markdown(initial_text[idx])
            b_raw = int(mb.raw_chars); b_code = int(mb.code_chars); b_prose = int(mb.prose_words)
        except Exception as exc:
            errors += 1
            rows.append({
                "qid": q, "sha256": h, "route_a_raw": a_raw, "route_a_code": a_code,
                "route_a_prose": a_prose, "route_b_raw": None, "route_b_code": None,
                "route_b_prose": None, "agree": False, "error": f"{type(exc).__name__}: {exc}",
            })
            disagreements += 1
            continue
        agree = (
            abs(b_code - a_code) <= code_raw_tol
            and abs(b_raw - a_raw) <= code_raw_tol
            and abs(b_prose - a_prose) <= prose_tol
        )
        agreements += int(agree)
        disagreements += int(not agree)
        rows.append({
            "qid": q, "sha256": h,
            "route_a_raw": a_raw, "route_a_code": a_code, "route_a_prose": a_prose,
            "route_b_raw": b_raw, "route_b_code": b_code, "route_b_prose": b_prose,
            "agree": bool(agree),
            "raw_delta": b_raw - a_raw,
            "code_delta": b_code - a_code,
            "prose_delta": b_prose - a_prose,
            "error": None,
        })

    audited_n = len(rows)
    enough = audited_n >= audit_n and len(cand_idx) >= audit_n
    pass_ = bool(enough and agreements >= audit_min_agree)
    if logger is not None:
        logger.info(
            f"parser audit: candidates={len(cand_idx)} audited={audited_n} "
            f"agreements={agreements} disagreements={disagreements} errors={errors} "
            f"min_agree={audit_min_agree} pass={pass_}"
        )
    return {
        "parser_audit_pass": pass_,
        "audited_n": audited_n,
        "single_body_revision_candidates": int(len(cand_idx)),
        "agreements": int(agreements),
        "disagreements": int(disagreements),
        "errors": int(errors),
        "audit_min_agree": int(audit_min_agree),
        "audit_n_requested": int(audit_n),
        "sufficient_candidates": bool(enough),
        "tolerances": {"code_chars": int(code_raw_tol), "raw_chars": int(code_raw_tol),
                       "prose_words": int(prose_tol)},
        "hash_rule": f"sha256('{seed}:'+str(qid)) ascending; first {audit_n}",
        "rows": rows,
    }


def compute_verdict(
    gates: dict,
    stats: dict,
    n_topic: int,
    n_close_topic: int,
    min_strata: int = 300,
    tail_threshold: float = 0.025,
    code_share_threshold: float = -0.02,
) -> dict:
    """Apply the fixed verdict rule from the protocol/plan.

    stats must contain summaries for 'all_topic', 'close_topic' and
    'metadata' (the metadata one is descriptive and never counts toward support).
    """
    stats = stats or {}
    all_s = stats.get("all_topic")
    close_s = stats.get("close_topic")
    meta_s = stats.get("metadata")

    gates_ok = bool(gates.get("calibration_pass")) and bool(gates.get("parser_audit_pass")) and bool(gates.get("question_count_match"))
    n_topic_ok = int(n_topic) >= int(min_strata)
    n_close_ok = int(n_close_topic) >= int(min_strata)

    def _val(s, key):
        return None if s is None else s.get(key)

    obs_all = _val(all_s, "observed")
    obs_close = _val(close_s, "observed")
    tail_low_all = _val(all_s, "tail_low_fraction")
    tail_low_close = _val(close_s, "tail_low_fraction")
    tail_high_all = _val(all_s, "tail_high_fraction")
    tail_high_close = _val(close_s, "tail_high_fraction")

    mag_limit = abs(float(code_share_threshold))  # 0.02
    neg_limit = float(code_share_threshold)       # -0.02

    low_tail_ok = None
    magnitude_ok = None
    opposite_ok = None
    inside_interval = {"all_topic": None, "close_topic": None, "metadata": None}

    if obs_all is not None and obs_close is not None:
        low_tail_ok = bool(tail_low_all < tail_threshold and tail_low_close < tail_threshold)
        magnitude_ok = bool(obs_all <= neg_limit and obs_close <= neg_limit)
        opposite_ok = bool(
            obs_all >= mag_limit and obs_close >= mag_limit
            and tail_high_all is not None and tail_high_close is not None
            and tail_high_all < tail_threshold and tail_high_close < tail_threshold
        )
    for name, s in (("all_topic", all_s), ("close_topic", close_s), ("metadata", meta_s)):
        if s is not None and s.get("observed") is not None:
            p025 = s.get("null_p025"); p975 = s.get("null_p975")
            if p025 is not None and p975 is not None:
                inside_interval[name] = bool(p025 <= s["observed"] <= p975)

    reasons: list[str] = []
    if not gates_ok:
        if not gates.get("calibration_pass"):
            reasons.append("calibration gate failed (questions absent or values mismatch)")
        if not gates.get("parser_audit_pass"):
            reasons.append(f"parser audit failed (agreements {gates.get('parser_audit_agreements')}/{gates.get('parser_audit_audited')} < required {gates.get('parser_audit_min_agree')})")
        if not gates.get("question_count_match"):
            reasons.append(f"question count {gates.get('question_count_actual')} != expected {gates.get('question_count_expected')}")
        verdict = "cannot_tell"
        reason = "; ".join(reasons)
        support_claim_stopped = True
    elif not (n_topic_ok and n_close_ok):
        verdict = "cannot_tell"
        parts = []
        if not n_topic_ok:
            parts.append(f"n_topic={n_topic} < {min_strata}")
        if not n_close_ok:
            parts.append(f"n_close_topic={n_close_topic} < {min_strata}")
        reason = "; ".join(parts)
        support_claim_stopped = True
    elif low_tail_ok and magnitude_ok:
        verdict = "supports_beyond_random_labels"
        reason = ("both topic-tag statistics have one-sided lower-tail fraction < "
                  f"{tail_threshold} and observed median <= {neg_limit}, with >= {min_strata} strata in each required set")
        support_claim_stopped = False
    elif opposite_ok:
        verdict = "against_opposite_sign"
        reason = (f"both observed medians >= +{mag_limit} and upper-tail fractions < {tail_threshold} "
                  "with >= required strata")
        support_claim_stopped = False
    else:
        verdict = "no_difference"
        parts = []
        if low_tail_ok is False:
            parts.append("lower-tail fraction rule failed")
        if magnitude_ok is False:
            parts.append("code-share magnitude threshold failed")
        if opposite_ok is False:
            parts.append("opposite-sign rule failed")
        if any(v is True for v in inside_interval.values()):
            parts.append("observed value inside null 2.5%-97.5% interval for at least one reported set")
        reason = "; ".join(parts) if parts else "verdict rule decision"
        support_claim_stopped = False

    gates_summary = {
        "gates_ok": bool(gates_ok),
        "calibration_pass": bool(gates.get("calibration_pass")),
        "parser_audit_pass": bool(gates.get("parser_audit_pass")),
        "question_count_match": bool(gates.get("question_count_match")),
        "n_topic_strata_ge_min": bool(n_topic_ok),
        "n_close_topic_strata_ge_min": bool(n_close_ok),
        "low_tail_rule_ok": low_tail_ok,
        "magnitude_rule_ok": magnitude_ok,
        "opposite_sign_rule_ok": opposite_ok,
        "metadata_never_supports_hypothesis": True,
        "metadata_verdict_role": "descriptive_only",
        "stop_rule_applied": ("verdict cannot_tell because gates failed; support claims stopped"
                              if not gates_ok else
                              ("verdict cannot_tell because strata counts below minimum; support claims stopped"
                               if not (n_topic_ok and n_close_ok) else "verdict rule applied")),
        "observed_inside_null_2_5_97_5_interval": inside_interval,
    }
    return {
        "verdict": verdict,
        "reason": reason,
        "support_claim_stopped": bool(support_claim_stopped),
        "component_checks": gates_summary,
        "thresholds": {
            "min_strata": int(min_strata),
            "tail_threshold": float(tail_threshold),
            "code_share_magnitude_threshold": float(code_share_threshold),
            "one_sided_lower_tail_rule": "tail_low_fraction < 0.025 for both all-topic and close-topic statistics",
            "magnitude_rule": f"observed <= {neg_limit} for both all-topic and close-topic statistics",
            "opposite_sign_rule": f"observed >= +{mag_limit} with tail_high_fraction < 0.025 for both",
            "metadata_rule": "release-version metadata strata are descriptive only and never support the hypothesis",
        },
    }
