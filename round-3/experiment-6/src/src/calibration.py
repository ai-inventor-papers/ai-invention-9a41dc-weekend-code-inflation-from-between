#!/usr/bin/env python3
"""STEP 5: calibration pair 1509657 and 1509701 against the fixed protocol expectations."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import ARTIFICIAL_SET, CALIBRATION, CALIBRATION_IDS, CUTOFF
from src.measures import count_html

CONVENTIONS = ("block_only", "all_tags", "no_boundary")


def _measures_all(h: str) -> dict:
    return {conv: count_html(h, convention=conv) for conv in CONVENTIONS}


def _counts_only(m: dict) -> dict:
    return {k: m[k] for k in ("raw", "code", "outside", "prose", "share")}


def _history_summary(rows: list[dict]) -> dict:
    type_counts: Counter = Counter()
    type2_rows: list[tuple[int, str]] = []
    for r in rows:
        try:
            ti = int(r.get("PostHistoryTypeId", "-1"))
        except (TypeError, ValueError):
            ti = -1
        type_counts[ti] += 1
        if ti == 2:
            try:
                hid = int(r.get("Id", "-1"))
            except (TypeError, ValueError):
                hid = -1
            type2_rows.append((hid, r.get("Text") or ""))
    type2_rows.sort(key=lambda kv: kv[0])
    type_ids = sorted(type_counts.keys())
    present = set(type_ids)
    n2 = len(type2_rows)
    return {
        "type_counts": {str(k): int(v) for k, v in sorted(type_counts.items())},
        "type_ids_present": type_ids,
        "type2_row_count": int(n2),
        "type2_lowest_id": int(type2_rows[0][0]) if n2 else None,
        "type2_text_lowest": type2_rows[0][1] if n2 else None,
        "has_type2": n2 > 0,
        "has_type5": 5 in present,
        "has_type8": 8 in present,
        "has_type24": 24 in present,
        "body_revision_types_5_8": sorted(t for t in (5, 8) if t in present),
        "only_type2_body_revision": bool(n2 > 0 and 5 not in present and 8 not in present),
        "n_type5_rows": int(type_counts.get(5, 0)),
        "n_type8_rows": int(type_counts.get(8, 0)),
        "n_type24_rows": int(type_counts.get(24, 0)),
        "history_rows": rows,
    }


def evaluate_calibration_question(
    qid: int,
    posts_rec: dict | None,
    history_rows: list[dict],
    renderer: Callable[[str], str],
) -> dict:
    """Evaluate one calibration question under the protocol as-posted route."""
    exp_cfg = CALIBRATION[qid]
    expected = exp_cfg["expected"]
    hist = _history_summary(history_rows or [])

    present = posts_rec is not None
    pt_raw = posts_rec.get("PostTypeId") if present else None
    post_type_1 = present and str(pt_raw) == "1"
    cd = posts_rec.get("CreationDate") if present else None
    epoch = posts_rec.get("epoch") if present else None
    utc_date = posts_rec.get("UTC_date") if present else None
    is_weekend = posts_rec.get("is_weekend") if present else None
    owner = posts_rec.get("OwnerUserId") if present else None
    tags = list(posts_rec.get("tags") or []) if present else []
    tags_raw = posts_rec.get("Tags_raw") if present else None
    tag_format = posts_rec.get("tag_format") if present else None
    body_html = posts_rec.get("Body_html") if present else None

    protocol_eligible = bool(
        present and post_type_1 and epoch is not None and epoch < CUTOFF and qid not in ARTIFICIAL_SET
    )
    utc_date_expected = bool(present and utc_date == exp_cfg["expected_utc_date"])
    weekday_label_expected = bool(present and is_weekend is not None and bool(is_weekend) == bool(exp_cfg["expected_is_weekend"]))
    owner_expected = bool(present and owner == exp_cfg["expected_owner"])
    tags_expected = bool(present and set(tags) == set(exp_cfg["expected_tags"]))

    n2 = hist["type2_row_count"]
    has5 = hist["has_type5"]
    has8 = hist["has_type8"]
    only_type2 = hist["only_type2_body_revision"]
    type2_text = hist["type2_text_lowest"] or ""

    if n2 > 0 and only_type2:
        as_posted_route = "posts_body_html"
        as_posted_html = body_html or ""
    elif n2 > 0 and (has5 or has8):
        as_posted_route = "rendered_type2_markdown"
        as_posted_html = renderer(type2_text)
    elif n2 == 0:
        as_posted_route = "fallback_posts_body_html_no_type2"
        as_posted_html = body_html or ""
    else:
        # Defensive: type2 exists, no 5/8, but not flagged only_type2 (cannot occur).
        as_posted_route = "posts_body_html"
        as_posted_html = body_html or ""

    route_selected_by_protocol = bool(
        (n2 > 0 and only_type2 and as_posted_route == "posts_body_html")
        or (n2 > 0 and (has5 or has8) and as_posted_route == "rendered_type2_markdown")
        or (n2 == 0 and as_posted_route == "fallback_posts_body_html_no_type2")
    )

    as_posted_m = count_html(as_posted_html, convention="block_only")
    obs = _counts_only(as_posted_m)

    # Diagnostic alternatives (no convention is substituted for the gate).
    posts_body_measures = _measures_all(body_html or "") if present else None
    rendered_measures = _measures_all(renderer(type2_text)) if n2 > 0 else None

    d_code = int(obs["code"]) - int(expected["code"])
    d_raw = int(obs["raw"]) - int(expected["raw"])
    d_outside = int(obs["outside"]) - int(expected["outside"])
    d_prose = int(obs["prose"]) - int(expected["prose"])
    obs_share = obs["share"]
    share_rounded3 = round(float(obs_share), 3) if obs_share is not None else None
    d_share = (float(obs_share) - float(expected["share"])) if obs_share is not None else None

    checks = {
        "present_in_posts": bool(present),
        "post_type_1": bool(post_type_1),
        "protocol_eligible": bool(protocol_eligible),
        "utc_date_expected": bool(utc_date_expected),
        "weekday_label_expected": bool(weekday_label_expected),
        "owner_expected": bool(owner_expected),
        "tags_expected": bool(tags_expected),
        "type2_row_present": bool(n2 > 0),
        "only_type2_body_revision": bool(only_type2),
        "route_selected_by_protocol": bool(route_selected_by_protocol),
        "code_block_expected": int(obs["code"]) == int(expected["code"]),
        "raw_expected": int(obs["raw"]) == int(expected["raw"]),
        "outside_code_expected": int(obs["outside"]) == int(expected["outside"]),
        "prose_words_expected": int(obs["prose"]) == int(expected["prose"]),
        "share_rounded3_expected": bool(
            share_rounded3 is not None and abs(float(share_rounded3) - float(expected["share"])) <= 1e-9
        ),
        "raw_equals_code_plus_outside": bool(int(obs["raw"]) == int(obs["code"]) + int(obs["outside"])),
    }
    all_true = all(bool(v) for v in checks.values())
    failed_checks = sorted(k for k, v in checks.items() if not v)

    observed = {
        "question_id": int(qid),
        "present_in_posts": bool(present),
        "PostTypeId": pt_raw,
        "CreationDate": cd,
        "epoch": epoch,
        "UTC_date": utc_date,
        "weekday_label": ("weekend" if (is_weekend is True) else "weekday" if (is_weekend is False) else None),
        "is_weekend": is_weekend,
        "OwnerUserId": owner,
        "tags": tags,
        "tags_sorted": sorted(tags),
        "tags_raw": tags_raw,
        "tag_format": tag_format,
        "body_html_chars": len(body_html or "") if present else 0,
        "post_attributes_without_body": (
            {k: v for k, v in (posts_rec.get("attrs") or {}).items() if k != "Body"} if present else None
        ),
        "as_posted_route": as_posted_route,
        "as_posted_measures": obs,
        "as_posted_share_rounded3": share_rounded3,
        "history": {k: v for k, v in hist.items() if k != "history_rows"},
        "history_rows": hist["history_rows"],
        "diagnostic_posts_body_html": posts_body_measures,
        "diagnostic_rendered_type2_markdown": rendered_measures,
    }
    return {
        "question_id": int(qid),
        "expected": {
            "expected_utc_date": exp_cfg["expected_utc_date"],
            "expected_weekday_label": "weekend" if exp_cfg["expected_is_weekend"] else "weekday",
            "expected_owner": exp_cfg["expected_owner"],
            "expected_tags": exp_cfg["expected_tags"],
            "expected_measures": expected,
        },
        "observed": observed,
        "deltas": {
            "code": d_code, "raw": d_raw, "outside": d_outside, "prose": d_prose,
            "share_observed_minus_expected": d_share,
            "share_rounded3_minus_expected": (float(share_rounded3) - float(expected["share"])) if share_rounded3 is not None else None,
        },
        "checks": checks,
        "failed_checks": failed_checks,
        "question_exact": bool(all_true),
        "route": as_posted_route,
        "route_selected_by_protocol": bool(route_selected_by_protocol),
    }


def run_calibration_pair(
    posts_result: dict,
    history_result: dict,
    renderer: Callable[[str], str],
) -> dict:
    """Evaluate both fixed calibration questions; calibration_exact = every check for both."""
    cal_posts = posts_result.get("calibration_posts", {})
    cal_hist = history_result.get("calibration_history", {})
    per_q = {}
    for qid in CALIBRATION_IDS:
        rec = cal_posts.get(int(qid))
        rows = cal_hist.get(int(qid), [])
        per_q[str(qid)] = evaluate_calibration_question(int(qid), rec, rows, renderer)

    calibration_exact = all(per_q[str(q)]["question_exact"] for q in CALIBRATION_IDS)
    failed = {str(q): per_q[str(q)]["failed_checks"] for q in CALIBRATION_IDS}
    any_failed = any(bool(v) for v in failed.values())

    # Alternative-convention diagnostics are only highlighted if mismatched; always recorded.
    alternatives = {
        str(q): {
            "posts_body_html": per_q[str(q)]["observed"]["diagnostic_posts_body_html"],
            "rendered_type2_markdown": per_q[str(q)]["observed"]["diagnostic_rendered_type2_markdown"],
        }
        for q in CALIBRATION_IDS
    }
    return {
        "checked_question_ids": list(CALIBRATION_IDS),
        "convention": "block_only",
        "gate_definition": "both checked questions reproduce the fixed protocol tuples (date, weekday/weekend label, owner, tag set, only type-2 body revision, as-posted route, code-block/raw/outside-code/prose integers, code share rounded to 3 decimals)",
        "calibration_exact": bool(calibration_exact),
        "all_checks_true": bool(calibration_exact),
        "failed_checks": failed,
        "failed_question_ids": [int(q) for q in CALIBRATION_IDS if not per_q[str(q)]["question_exact"]],
        "mismatch_details": [
            {"question_id": int(q), "failed_checks": failed[str(q)],
             "observed_measures": per_q[str(q)]["observed"]["as_posted_measures"],
             "expected_measures": per_q[str(q)]["expected"]["expected_measures"]}
            for q in CALIBRATION_IDS if failed[str(q)]
        ],
        "per_question": per_q,
        "diagnostic_alternative_conventions": alternatives,
        "diagnostic_alternative_conventions_available_for_both_sources": True,
        "expected_summary": {
            str(q): {
                "utc_date": CALIBRATION[q]["expected_utc_date"],
                "weekday_label": "weekend" if CALIBRATION[q]["expected_is_weekend"] else "weekday",
                "owner": CALIBRATION[q]["expected_owner"],
                "tags": CALIBRATION[q]["expected_tags"],
                "measures": CALIBRATION[q]["expected"],
            } for q in CALIBRATION_IDS
        },
    }
