#!/usr/bin/env python3
"""Calibration gate evaluation for one release (from captured Posts records + as-posted route info).

The two checked questions 1509657 (weekday Friday 2024-04-05) and 1509701 (weekend Saturday
2024-04-06) must be present in the eligible Posts slice with OwnerUserId 217641, exact UTC dates
and weekend labels, exact tag sets after lowercase/dedup, exact block_only counts, and share
0.290 (rounded 3 decimals for 1509657, observed ratio 146/504 = 0.2896825) / 0.0 for 1509701.

As-posted route rules are identical to the pinned-slice pipeline:
  * type-2 initial body exists and no chosen body-edit revision type -> Posts.Body HTML measures
  * type-2 exists and a chosen body-edit revision -> render lowest-Id type-2 Markdown with
    python-markdown fenced_code and count block_only
  * no type-2 -> fallback to Posts.Body HTML, flagged
"""
from __future__ import annotations

import time

import numpy as np
from loguru import logger

from config import (
    CALIB_IDS, CALIB_OWNER, CALIB_WEEKDAY_DATE, CALIB_WEEKDAY_EXPECTED, CALIB_WEEKDAY_ID,
    CALIB_WEEKDAY_TAGS, CALIB_WEEKEND_DATE, CALIB_WEEKEND_EXPECTED, CALIB_WEEKEND_ID,
    CALIB_WEEKEND_TAGS, ROUTE_NAMES,
)
from measures import count_html, make_markdown_renderer


def calibration_infos_from_full_scan(qids: np.ndarray, ph: dict, body_edit_types: set[int]) -> dict[int, dict]:
    """Build per-calibration-question route info from the full PostHistory scan arrays."""
    infos: dict[int, dict] = {}
    for cid in CALIB_IDS:
        idxs = np.flatnonzero(qids == cid)
        if idxs.shape[0] == 0:
            infos[int(cid)] = {"in_eligible_posts": False, "has_type2": False, "has_edit": False, "initial_text": None,
                               "n_type2_rows": 0, "type_mask": 0}
            continue
        i = int(idxs[0])
        mask = int(ph["type_mask"][i])
        has_edit = any((mask >> t) & 1 for t in sorted(body_edit_types))
        infos[int(cid)] = {
            "in_eligible_posts": True,
            "index_in_slice": i,
            "has_type2": bool(ph["has_type2"][i]),
            "has_edit": bool(has_edit),
            "initial_text": ph["initial_text"][i] if ph["has_type2"][i] else None,
            "n_type2_rows": int(ph["n_type2"][i]),
            "type_mask": mask,
            "type2_lowest_id": int(ph["type2_lowest_id"][i]),
        }
    return infos


def calibration_infos_from_calibration_pass(scan: dict, body_edit_types: set[int]) -> dict[int, dict]:
    """Build per-calibration-question route info from the calibration-only PostHistory pass."""
    infos: dict[int, dict] = {}
    rows_by = scan["calib_rows"]
    for cid in CALIB_IDS:
        rows = rows_by.get(str(int(cid)), [])
        mask = 0
        type2_rows = [r for r in rows if int(r["PostHistoryTypeId"]) == 2]
        for r in rows:
            mask |= 1 << int(r["PostHistoryTypeId"])
        has_type2 = bool(type2_rows)
        has_edit = any((mask >> t) & 1 for t in sorted(body_edit_types))
        text = None
        lowest_id = None
        if type2_rows:
            type2_rows.sort(key=lambda r: int(r.get("Id", -1)))
            lowest = type2_rows[0]
            lowest_id = int(lowest.get("Id", -1))
            text = lowest.get("Text") or ""
        infos[int(cid)] = {
            "has_type2": has_type2,
            "has_edit": bool(has_edit),
            "initial_text": text,
            "n_type2_rows": len(type2_rows),
            "type_mask": mask,
            "type2_lowest_id": lowest_id,
            "rows_total_for_post": len(rows),
            "type_ids_present": sorted({int(r["PostHistoryTypeId"]) for r in rows}),
        }
    return infos


def evaluate_calibration(captured: dict, calib_infos: dict[int, dict], convention: str = "block_only") -> dict:
    """Evaluate the exact calibration gate for one release slice."""
    specs = [
        (CALIB_WEEKDAY_ID, False, CALIB_WEEKDAY_DATE, CALIB_WEEKDAY_TAGS, CALIB_WEEKDAY_EXPECTED, "weekday"),
        (CALIB_WEEKEND_ID, True, CALIB_WEEKEND_DATE, CALIB_WEEKEND_TAGS, CALIB_WEEKEND_EXPECTED, "weekend"),
    ]
    render = make_markdown_renderer()
    observed: dict[str, dict] = {}
    missing_ids: list[int] = []
    found_ids: list[int] = []
    mismatch_details: list[str] = []

    for cid, exp_weekend, exp_date, exp_tags, exp_counts, label in specs:
        rec = captured.get(int(cid))
        info = calib_infos.get(int(cid)) or {}
        base = {
            "question_id": int(cid),
            "expected_label": label,
            "expected_utc_date": exp_date,
            "expected_owner_user_id": int(CALIB_OWNER),
            "expected_tags_sorted": sorted(exp_tags),
            "expected_counts": dict(exp_counts),
        }
        if rec is None:
            base.update({"found": False, "found_count": 0, "observed": None, "checks": {"found": False},
                         "passed": False, "route": None})
            missing_ids.append(int(cid))
            mismatch_details.append(f"{cid}: not found in eligible question rows")
            observed[str(cid)] = base
            continue

        html_m = rec["html_measures"]
        has_type2 = bool(info.get("has_type2", False))
        has_edit = bool(info.get("has_edit", False))
        initial_text = info.get("initial_text")
        fallback_flag = False
        if has_type2 and not has_edit:
            route = 1
            measures = {k: html_m[k] for k in ("raw", "code", "outside", "prose", "share")}
            source = "posts_body_single_body_revision"
        elif has_type2 and has_edit:
            route = 2
            rendered = render(initial_text or "")
            m = count_html(rendered, convention=convention)
            measures = {k: m[k] for k in ("raw", "code", "outside", "prose", "share")}
            source = "rendered_initial_markdown"
        else:
            route = 0
            measures = {k: html_m[k] for k in ("raw", "code", "outside", "prose", "share")}
            source = "fallback_posts_body_no_type2"
            fallback_flag = True

        share = measures["share"]
        obs = {
            "owner_user_id": int(rec["OwnerUserId"]),
            "owner_user_id_raw": rec.get("OwnerUserId_raw"),
            "utc_date": rec["UTC_date"],
            "creationtime_utc": rec.get("CreationDate"),
            "epoch": int(rec["epoch"]),
            "is_weekend": bool(rec["is_weekend"]),
            "tags_sorted": sorted(rec["Tags"]),
            "tags_raw": rec.get("Tags_raw"),
            "route": source,
            "route_code": int(route),
            "fallback_flag": fallback_flag,
            "has_type2": has_type2,
            "has_body_edit": has_edit,
            "n_type2_rows": int(info.get("n_type2_rows", 0) or 0),
            "type2_lowest_id": info.get("type2_lowest_id"),
            "type_ids_present": info.get("type_ids_present"),
            "raw": int(measures["raw"]),
            "code": int(measures["code"]),
            "outside": int(measures["outside"]),
            "prose": int(measures["prose"]),
            "share": float(share) if share is not None and np.isfinite(share) else None,
            "share_rounded_3": round(float(share), 3) if share is not None and np.isfinite(share) else None,
            "post_body_html_measures": {k: (float(v) if isinstance(v, float) else v) for k, v in html_m.items()},
            "post_body_html_chars": len(rec.get("Body_html", "") or ""),
        }
        checks = {
            "found": True,
            "owner_is_217641": obs["owner_user_id"] == CALIB_OWNER,
            "utc_date_matches_expected": obs["utc_date"] == exp_date,
            "weekend_label_matches_expected": obs["is_weekend"] == exp_weekend,
            "tags_set_matches_expected": set(obs["tags_sorted"]) == set(exp_tags),
            "code_matches_expected": obs["code"] == int(exp_counts["code"]),
            "raw_matches_expected": obs["raw"] == int(exp_counts["raw"]),
            "outside_matches_expected": obs["outside"] == int(exp_counts["outside"]),
            "prose_matches_expected": obs["prose"] == int(exp_counts["prose"]),
        }
        if exp_weekend:
            checks["share_matches_expected"] = obs["share"] is not None and abs(obs["share"] - float(exp_counts["share"])) < 1e-12
        else:
            checks["share_rounded_3_matches_expected"] = (
                obs["share_rounded_3"] is not None and abs(obs["share_rounded_3"] - float(exp_counts["share"])) < 1e-9
            )
        failed = [k for k, v in checks.items() if not v]
        base.update({"found": True, "found_count": 1, "observed": obs, "checks": checks,
                     "passed": not failed, "route": source, "route_code": int(route)})
        if failed:
            mismatch_details.append(f"{cid}: failed checks {failed}; observed={obs}")
        found_ids.append(int(cid))
        observed[str(cid)] = base

    pass_gate = (
        len(missing_ids) == 0
        and len(found_ids) == 2
        and all(observed[str(c)]["checks"].get("found", False) and observed[str(c)].get("passed", False)
                for c in CALIB_IDS)
    )
    out = {
        "gate": "calibration",
        "checked_question_ids": [int(CALIB_WEEKDAY_ID), int(CALIB_WEEKEND_ID)],
        "found_ids": found_ids,
        "missing_ids": missing_ids,
        "found_count": len(found_ids),
        "required_found_count": 2,
        "observed": observed,
        "pass": bool(pass_gate),
        "mismatch_details": mismatch_details,
        "expected_summary": {
            "1509657": {"weekday": "Friday 2024-04-05", "owner": 217641, "tags": sorted(CALIB_WEEKDAY_TAGS),
                        "code": CALIB_WEEKDAY_EXPECTED["code"], "raw": CALIB_WEEKDAY_EXPECTED["raw"],
                        "outside": CALIB_WEEKDAY_EXPECTED["outside"], "prose": CALIB_WEEKDAY_EXPECTED["prose"],
                        "share": CALIB_WEEKDAY_EXPECTED["share"]},
            "1509701": {"weekend": "Saturday 2024-04-06", "owner": 217641, "tags": sorted(CALIB_WEEKEND_TAGS),
                        "code": CALIB_WEEKEND_EXPECTED["code"], "raw": CALIB_WEEKEND_EXPECTED["raw"],
                        "outside": CALIB_WEEKEND_EXPECTED["outside"], "prose": CALIB_WEEKEND_EXPECTED["prose"],
                        "share": CALIB_WEEKEND_EXPECTED["share"]},
        },
    }
    logger.info("Calibration {}: pass={} found={}/2 missing={} routes={} details={}",
                pass_gate, out["pass"], out["found_count"], missing_ids,
                {k: v.get("route") for k, v in observed.items()}, mismatch_details)
    return out


def evaluate_calibration_from_data(stage1: dict, stage3: dict, vocab: list[str],
                                   convention: str = "block_only") -> dict:
    """Calibration gate evaluation from the final analyzed-slice arrays (route-aware measures).

    Mirrors the pinned-slice evaluate_calibration: observed measures come from stage3 final arrays
    selected by the as-posted route, while owner/date/tags/weekend labels come from stage1 arrays.
    """
    data = dict(stage1["arrays"])
    for m in ("raw", "code", "outside", "prose", "share"):
        data[m] = stage3["arrays"][m]
    data["route"] = stage3["arrays"]["route"]
    qids = data["qids"]
    specs = [
        (CALIB_WEEKDAY_ID, False, CALIB_WEEKDAY_DATE, CALIB_WEEKDAY_TAGS, CALIB_WEEKDAY_EXPECTED, "weekday"),
        (CALIB_WEEKEND_ID, True, CALIB_WEEKEND_DATE, CALIB_WEEKEND_TAGS, CALIB_WEEKEND_EXPECTED, "weekend"),
    ]
    observed: dict[str, dict] = {}
    missing_ids: list[int] = []
    found_ids: list[int] = []
    mismatch_details: list[str] = []
    route_names = {0: "fallback_posts_body_no_type2", 1: "posts_body_single_body_revision",
                   2: "rendered_initial_markdown"}

    for cid, exp_weekend, exp_date, exp_tags, exp_counts, label in specs:
        idx_arr = np.flatnonzero(qids == cid)
        rec = {
            "question_id": int(cid),
            "expected_label": label,
            "expected_utc_date": exp_date,
            "expected_owner_user_id": int(CALIB_OWNER),
            "expected_tags_sorted": sorted(exp_tags),
            "expected_counts": dict(exp_counts),
            "found": bool(idx_arr.shape[0] > 0),
            "found_count": int(idx_arr.shape[0]),
        }
        if idx_arr.shape[0] == 0:
            rec.update({"observed": None, "checks": {"found": False}, "passed": False, "route": None})
            missing_ids.append(int(cid))
            mismatch_details.append(f"{cid}: not found in eligible question rows")
            observed[str(cid)] = rec
            continue
        if idx_arr.shape[0] > 1:
            mismatch_details.append(f"{cid}: appears more than once ({idx_arr.shape[0]})")
        idx = int(idx_arr[0])
        found_ids.append(int(cid))
        ts = int(data["ts"][idx])
        lo = int(data["tag_offsets"][idx]); hi = int(data["tag_offsets"][idx + 1])
        tags_sorted = sorted(str(vocab[int(t)]) for t in data["tag_ids"][lo:hi].tolist())
        share = float(data["share"][idx]) if np.isfinite(data["share"][idx]) else None
        obs = {
            "owner_user_id": int(data["owner"][idx]),
            "utc_date": time.strftime("%Y-%m-%d", time.gmtime(ts)),
            "creationtime_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)),
            "epoch": ts,
            "is_weekend": bool(data["is_weekend"][idx]),
            "tags_sorted": tags_sorted,
            "route": route_names.get(int(data["route"][idx]), str(int(data["route"][idx]))),
            "route_code": int(data["route"][idx]),
            "fallback_flag": int(data["route"][idx]) == 0,
            "has_type2": bool(stage3["arrays"]["has_type2"][idx]),
            "has_body_edit": bool(stage3["arrays"]["has_edit"][idx]),
            "n_type2_rows": int(stage3["arrays"]["n_type2"][idx]),
            "type2_lowest_id": int(stage3["arrays"]["type2_lowest_id"][idx]),
            "raw": int(data["raw"][idx]),
            "code": int(data["code"][idx]),
            "outside": int(data["outside"][idx]),
            "prose": int(data["prose"][idx]),
            "share": share,
            "share_rounded_3": round(share, 3) if share is not None else None,
        }
        checks = {
            "found": True,
            "owner_is_217641": obs["owner_user_id"] == CALIB_OWNER,
            "utc_date_matches_expected": obs["utc_date"] == exp_date,
            "weekend_label_matches_expected": obs["is_weekend"] == exp_weekend,
            "tags_set_matches_expected": set(obs["tags_sorted"]) == set(exp_tags),
            "code_matches_expected": obs["code"] == int(exp_counts["code"]),
            "raw_matches_expected": obs["raw"] == int(exp_counts["raw"]),
            "outside_matches_expected": obs["outside"] == int(exp_counts["outside"]),
            "prose_matches_expected": obs["prose"] == int(exp_counts["prose"]),
        }
        if exp_weekend:
            checks["share_matches_expected"] = obs["share"] is not None and abs(obs["share"] - float(exp_counts["share"])) < 1e-12
        else:
            checks["share_rounded_3_matches_expected"] = (
                obs["share_rounded_3"] is not None and abs(obs["share_rounded_3"] - float(exp_counts["share"])) < 1e-9
            )
        failed = [k for k, v in checks.items() if not v]
        rec.update({"observed": obs, "checks": checks, "passed": not failed, "route": obs["route"]})
        if failed:
            mismatch_details.append(f"{cid}: failed checks {failed}; observed={obs}")
        observed[str(cid)] = rec

    pass_gate = (
        len(missing_ids) == 0
        and len(found_ids) == 2
        and all(observed[str(c)]["checks"].get("found", False) and observed[str(c)].get("passed", False)
                for c in CALIB_IDS)
    )
    return {
        "gate": "calibration",
        "checked_question_ids": [int(CALIB_WEEKDAY_ID), int(CALIB_WEEKEND_ID)],
        "found_ids": found_ids,
        "missing_ids": missing_ids,
        "found_count": len(found_ids),
        "required_found_count": 2,
        "observed": observed,
        "pass": bool(pass_gate),
        "mismatch_details": mismatch_details,
        "expected_summary": {
            "1509657": {"weekday": "Friday 2024-04-05", "owner": 217641, "tags": sorted(CALIB_WEEKDAY_TAGS),
                        "code": CALIB_WEEKDAY_EXPECTED["code"], "raw": CALIB_WEEKDAY_EXPECTED["raw"],
                        "outside": CALIB_WEEKDAY_EXPECTED["outside"], "prose": CALIB_WEEKDAY_EXPECTED["prose"],
                        "share": CALIB_WEEKDAY_EXPECTED["share"]},
            "1509701": {"weekend": "Saturday 2024-04-06", "owner": 217641, "tags": sorted(CALIB_WEEKEND_TAGS),
                        "code": CALIB_WEEKEND_EXPECTED["code"], "raw": CALIB_WEEKEND_EXPECTED["raw"],
                        "outside": CALIB_WEEKEND_EXPECTED["outside"], "prose": CALIB_WEEKEND_EXPECTED["prose"],
                        "share": CALIB_WEEKEND_EXPECTED["share"]},
        },
    }
