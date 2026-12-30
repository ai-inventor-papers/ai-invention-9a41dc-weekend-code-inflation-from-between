#!/usr/bin/env python3
"""Streaming XML scans for Posts.xml and PostHistory.xml sources (lean passes for this artifact).

Each source may be a single XML file or a sorted directory of standalone row-aligned parts.
Only compact per-question arrays and counters are kept; Bodies / type-2 texts are retained
only for the fixed calibration pair and for audit sample ids fetched by targeted scans.
"""
from __future__ import annotations

import calendar
import re
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Iterable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from lxml import etree
from loguru import logger

from src.config import (
    ARTIFICIAL_SET,
    CALIBRATION_IDS,
    CUTOFF,
    DAY_START,
    NEXT_DAY_START,
    QUESTION_POSTTYPE,
)
from src.measures import count_html
from src.xmlparts import resolve_xml_sources

TAG_TOKEN_RE = re.compile(r"<([^<>]+)>")


def check_xml_safety(path: str | Path) -> None:
    """Reject XML files declaring DOCTYPE/ENTITY before parsing (no external entities allowed)."""
    with open(path, "rb") as fh:
        head = fh.read(16384)
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        raise RuntimeError(f"XML file declares DOCTYPE/ENTITY; refusing to parse: {path}")


def iter_rows(path: str | Path) -> Iterable[etree.Element]:
    """Stream <row .../> elements from a single XML file or its sorted split parts.

    Each part is a valid standalone XML document; parts are visited in ascending part order,
    preserving the original row order. Elements are cleared as in a single-file streaming pass.
    """
    for source in resolve_xml_sources(path):
        check_xml_safety(source)
        context = etree.iterparse(str(source), events=("end",), tag="row", huge_tree=True)
        for _event, elem in context:
            yield elem
            elem.clear()
            while elem.getprevious() is not None:
                del elem.getparent()[0]


def parse_epoch(s: str | None) -> int:
    """Parse 'YYYY-MM-DDTHH:MM:SSZ' (accept fractional seconds by slicing first 19 chars)."""
    if s is None or len(s) < 19:
        raise ValueError(f"bad CreationDate: {s!r}")
    y = int(s[0:4])
    mo = int(s[5:7])
    d = int(s[8:10])
    hh = int(s[11:13])
    mi = int(s[14:16])
    ss = int(s[17:19])
    return calendar.timegm((y, mo, d, hh, mi, ss, 0, 0, 0))


def date_fields(s: str | None) -> tuple[int, str, bool]:
    """Return (epoch seconds UTC, UTC date string YYYY-MM-DD, is_weekend Saturday/Sunday)."""
    epoch = parse_epoch(s)
    dt = date(int(s[0:4]), int(s[5:7]), int(s[8:10]))
    # Monday=0 ... Sunday=6; weekend = Saturday(5) or Sunday(6)
    return epoch, s[:10], dt.weekday() >= 5


def parse_tags(s: str | None) -> tuple[tuple[str, ...], str]:
    """Parse Posts.Tags (angle-bracket, pipe or whitespace format); lowercase, dedupe."""
    if not s:
        return (), "empty"
    raw = s.strip()
    if raw.startswith("<"):
        fmt = "angle"
        tokens = TAG_TOKEN_RE.findall(raw)
    elif "|" in raw:
        fmt = "pipe"
        tokens = raw.split("|")
    else:
        fmt = "whitespace"
        tokens = raw.split()
    out: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        t = tok.strip().lower()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return tuple(out), fmt


def _owner_value(raw: str | None) -> int:
    if raw is None:
        return -1
    try:
        v = int(raw)
    except (TypeError, ValueError):
        return -1
    return v if v > 0 else -1


# -----------------------------------------------------------------------------
# STEP 3: lean Posts.xml pass with every count-rule variant
# -----------------------------------------------------------------------------

RULE_KEYS = (
    "q_all",
    "q_lt",
    "q_le",
    "q_eq",
    "q_date_lt",
    "q_date_le",
    "q_apr7_before",
    "q_apr7_after",
)


def scan_posts_count_rules(
    path: str | Path,
    cutoff: int = CUTOFF,
    day_start: int = DAY_START,
    next_day_start: int = NEXT_DAY_START,
    artificial_set: frozenset[int] = ARTIFICIAL_SET,
    calibration_ids: Iterable[int] = CALIBRATION_IDS,
) -> dict:
    """One lxml streaming pass over Posts.xml collecting all question count rules.

    Every epoch-window rule is counted twice: over all PostTypeId=1 rows (count_all_rows)
    and after removing the inspected artificial Ids (count_excluding_artificial_ids).
    Compact arrays (qids, ts, owner, is_weekend) hold the protocol-eligible questions:
    PostTypeId=1, epoch < cutoff, Id not artificial.
    """
    t0 = time.time()
    raw_counts = {k: 0 for k in RULE_KEYS}
    noart_counts = {k: 0 for k in RULE_KEYS}
    cal_ids = {int(x) for x in calibration_ids}

    rows_total = 0
    posttype_counts: Counter = Counter()
    question_rows_total = 0
    missing_id_questions = 0
    missing_creationdate_questions = 0
    invalid_creationdate_questions = 0
    owner_missing_protocol_eligible = 0
    tag_format_counts_all_questions: Counter = Counter()
    tag_format_counts_protocol_eligible: Counter = Counter()
    tag_incidence_protocol_eligible = 0
    empty_tags_protocol_eligible = 0
    distinct_tags: set[str] = set()
    tag_format_by_calibration: dict[int, str] = {}

    artificial_rows: list[dict] = []
    calibration_posts: dict[int, dict] = {}

    qids_l: list[int] = []
    ts_l: list[int] = []
    owner_l: list[int] = []
    weekend_l: list[int] = []
    weekday_count = 0
    weekend_count = 0
    min_ts = None
    max_ts = None
    min_qid = None
    max_qid = None
    missing_creationdate_all_rows_questions = 0
    bad_date_examples: list[str] = []

    for elem in iter_rows(path):
        rows_total += 1
        pt = elem.get("PostTypeId")
        posttype_counts[str(pt) if pt is not None else "missing"] += 1

        id_s = elem.get("Id")
        qid: int | None = None
        if id_s is not None:
            try:
                qid = int(id_s)
            except (TypeError, ValueError):
                qid = None
        is_art = qid is not None and qid in artificial_set

        # Artificial rows: every matching row regardless of PostTypeId, all attributes recorded,
        # Body replaced by its length so no large text is stored.
        if is_art:
            attrs = {k: v for k, v in elem.attrib.items() if k != "Body"}
            body = elem.get("Body") or ""
            cd = elem.get("CreationDate")
            epoch = None
            utc_date = None
            wknd = None
            if cd:
                try:
                    epoch, utc_date, wknd = date_fields(cd)
                except ValueError:
                    epoch = None
            rec = {
                "Id": qid,
                "PostTypeId": pt,
                "CreationDate": cd,
                "epoch": epoch,
                "UTC_date": utc_date,
                "is_weekend": wknd,
                "OwnerUserId": _owner_value(elem.get("OwnerUserId")),
                "Tags": elem.get("Tags"),
                "Body_length": len(body),
                "Body_present": len(body) > 0,
                "attributes": attrs,
            }
            artificial_rows.append(rec)

        # Calibration Posts rows: captured for any row with a calibration Id (so an absent or
        # non-question row is still visible in diagnostics).
        if qid is not None and qid in cal_ids:
            attrs = dict(elem.attrib)
            cd = elem.get("CreationDate")
            epoch = utc_date = wknd = None
            if cd:
                try:
                    epoch, utc_date, wknd = date_fields(cd)
                except ValueError:
                    pass
            tags_t, fmt = parse_tags(elem.get("Tags"))
            owner = _owner_value(elem.get("OwnerUserId"))
            calibration_posts[qid] = {
                "Id": qid,
                "PostTypeId": pt,
                "attrs": attrs,
                "CreationDate": cd,
                "epoch": epoch,
                "UTC_date": utc_date,
                "is_weekend": wknd,
                "OwnerUserId": owner,
                "OwnerUserId_raw": elem.get("OwnerUserId"),
                "Tags_raw": elem.get("Tags"),
                "tags": list(tags_t),
                "tag_format": fmt,
                "Body_html": elem.get("Body") or "",
                "body_length": len(elem.get("Body") or ""),
            }
            tag_format_by_calibration[qid] = fmt

        if pt != QUESTION_POSTTYPE:
            continue
        question_rows_total += 1

        if qid is None:
            missing_id_questions += 1
            continue

        # q_all family (all PostTypeId=1 rows, no cutoff).
        raw_counts["q_all"] += 1
        if not is_art:
            noart_counts["q_all"] += 1

        cd = elem.get("CreationDate")
        if not cd:
            missing_creationdate_questions += 1
            missing_creationdate_all_rows_questions += 1
            continue
        try:
            epoch, utc_date, is_weekend = date_fields(cd)
        except (ValueError, TypeError):
            invalid_creationdate_questions += 1
            if len(bad_date_examples) < 10:
                bad_date_examples.append(str(cd)[:64])
            continue

        # Epoch-window rules (raw and artificial-excluded variants).
        flags = {
            "q_lt": epoch < cutoff,
            "q_le": epoch <= cutoff,
            "q_eq": epoch == cutoff,
            "q_date_lt": epoch < day_start,
            "q_date_le": epoch < next_day_start,
            "q_apr7_before": (day_start <= epoch < cutoff),
            "q_apr7_after": (cutoff <= epoch < next_day_start),
        }
        for k, ok in flags.items():
            if ok:
                raw_counts[k] += 1
                if not is_art:
                    noart_counts[k] += 1

        owner = _owner_value(elem.get("OwnerUserId"))
        tags, fmt = parse_tags(elem.get("Tags"))
        tag_format_counts_all_questions[fmt] += 1

        protocol_eligible = (epoch < cutoff) and (not is_art)
        if protocol_eligible:
            owner_missing_protocol_eligible += 1 if owner < 0 else 0
            tag_format_counts_protocol_eligible[fmt] += 1
            if not tags:
                empty_tags_protocol_eligible += 1
            for tg in tags:
                distinct_tags.add(tg)
                tag_incidence_protocol_eligible += 1
            qids_l.append(qid)
            ts_l.append(epoch)
            owner_l.append(owner)
            weekend_l.append(1 if is_weekend else 0)
            if is_weekend:
                weekend_count += 1
            else:
                weekday_count += 1
            min_ts = epoch if min_ts is None or epoch < min_ts else min_ts
            max_ts = epoch if max_ts is None or epoch > max_ts else max_ts
            min_qid = qid if min_qid is None or qid < min_qid else min_qid
            max_qid = qid if max_qid is None or qid > max_qid else max_qid

    n = len(qids_l)
    assert noart_counts["q_lt"] == n, (noart_counts["q_lt"], n)
    assert weekday_count + weekend_count == n
    qids = np.asarray(qids_l, dtype=np.int64)
    ts = np.asarray(ts_l, dtype=np.int64)
    owner = np.asarray(owner_l, dtype=np.int64)
    is_weekend = np.asarray(weekend_l, dtype=np.uint8)
    # qids should already be sorted by Id in the dump; record whether sorted.
    qids_sorted = bool(np.all(qids[1:] >= qids[:-1])) if n > 1 else True

    meta = {
        "rows_total": rows_total,
        "posttype_counts": {str(k): int(v) for k, v in sorted(posttype_counts.items(), key=lambda kv: str(kv[0]))},
        "question_rows_total": question_rows_total,
        "missing_id_questions": missing_id_questions,
        "missing_creationdate_questions": missing_creationdate_questions,
        "invalid_creationdate_questions": invalid_creationdate_questions,
        "bad_date_examples": bad_date_examples,
        "protocol_eligible_question_count": n,
        "weekday_count": weekday_count,
        "weekend_count": weekend_count,
        "owner_missing_protocol_eligible": owner_missing_protocol_eligible,
        "owner_present_protocol_eligible": n - owner_missing_protocol_eligible,
        "distinct_tags_protocol_eligible": len(distinct_tags),
        "tag_incidence_protocol_eligible": tag_incidence_protocol_eligible,
        "empty_tags_protocol_eligible": empty_tags_protocol_eligible,
        "tag_format_counts_all_questions": dict(sorted(tag_format_counts_all_questions.items())),
        "tag_format_counts_protocol_eligible": dict(sorted(tag_format_counts_protocol_eligible.items())),
        "min_epoch": int(min_ts) if min_ts is not None else None,
        "max_epoch": int(max_ts) if max_ts is not None else None,
        "min_epoch_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(min_ts)) if min_ts is not None else None,
        "max_epoch_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(max_ts)) if max_ts is not None else None,
        "min_qid": int(min_qid) if min_qid is not None else None,
        "max_qid": int(max_qid) if max_qid is not None else None,
        "qids_sorted_ascending": qids_sorted,
        "elapsed_s": round(time.time() - t0, 2),
        "elapsed_compute_s": round(time.time() - t0, 2),
    }
    return {
        "raw_counts": raw_counts,
        "noart_counts": noart_counts,
        "artificial_rows": artificial_rows,
        "calibration_posts": calibration_posts,
        "tag_format_by_calibration": tag_format_by_calibration,
        "arrays": {"qids": qids, "ts": ts, "owner": owner, "is_weekend": is_weekend},
        "meta": meta,
        "elapsed_s": round(time.time() - t0, 2),
    }


# -----------------------------------------------------------------------------
# STEP 6 targeted Posts scan for audit ids
# -----------------------------------------------------------------------------

def scan_posts_selected(path: str | Path, ids: Iterable[int], cutoff: int | None = CUTOFF) -> dict[int, dict]:
    """Stream Posts.xml and capture full attributes (Body HTML included) for question rows in ids."""
    ids_str = {str(int(i)) for i in ids}
    found: dict[int, dict] = {}
    for elem in iter_rows(path):
        if elem.get("PostTypeId") != QUESTION_POSTTYPE:
            continue
        id_s = elem.get("Id")
        if id_s not in ids_str:
            continue
        qid = int(id_s)
        rec = dict(elem.attrib)
        rec["Id"] = qid
        cd = elem.get("CreationDate")
        epoch = None
        if cd:
            try:
                epoch, utc_date, wknd = date_fields(cd)
                rec["epoch"] = epoch
                rec["UTC_date"] = utc_date
                rec["is_weekend"] = wknd
            except ValueError:
                pass
        if cutoff is not None and epoch is not None and epoch >= cutoff:
            continue
        found[qid] = rec
    return found


# -----------------------------------------------------------------------------
# STEP 4 lean PostHistory.xml pass
# -----------------------------------------------------------------------------

def scan_posthistory_lean(
    path: str | Path,
    qids: np.ndarray,
    calibration_ids: Iterable[int] = CALIBRATION_IDS,
) -> dict:
    """Stream PostHistory.xml keeping only per-question type bitsets, type-2 counts and lowest Id.

    qids are the protocol-eligible question Ids (from the Posts pass).  For each eligible
    question we keep a Python-int type_mask, n_type2, type2_lowest_id.  Type-24 non-empty
    question-row text count and length sum are tracked for the conservative body-like policy.
    Full history rows (attributes + Text) are captured only for the two calibration Ids.
    """
    t0 = time.time()
    qids_arr = np.asarray(qids, dtype=np.int64)
    n = int(qids_arr.shape[0])
    qid_str_to_idx: dict[str, int] = {str(int(q)): i for i, q in enumerate(qids_arr.tolist())}

    masks: list[int] = [0] * n
    n_type2 = np.zeros(n, dtype=np.int32)
    lowest_type2_id = np.full(n, -1, dtype=np.int64)

    type_counts_all: Counter = Counter()
    type_counts_question: Counter = Counter()
    rows_total = 0
    rows_for_question_postids = 0
    type2_rows_for_questions = 0
    type24_rows_all = 0
    type24_nonempty_rows_all = 0
    type24_len_sum_all = 0
    type24_nonempty_question_rows = 0
    type24_question_text_len_sum = 0
    rows_without_type_id = 0

    cal_ids = {int(x) for x in calibration_ids}
    cal_history: dict[int, list[dict]] = {int(x): [] for x in cal_ids}

    for elem in iter_rows(path):
        rows_total += 1
        ts_raw = elem.get("PostHistoryTypeId")
        if ts_raw is None:
            rows_without_type_id += 1
            ti = -1
        else:
            ti = int(ts_raw)
        type_counts_all[ti] += 1
        pid = elem.get("PostId")

        # Capture complete calibration history rows (attributes + Text), regardless of eligibility.
        if pid is not None:
            try:
                pid_int = int(pid)
            except (TypeError, ValueError):
                pid_int = None
            if pid_int in cal_history:
                cal_history[pid_int].append(dict(elem.attrib))

        idx = qid_str_to_idx.get(pid) if pid is not None else None
        if idx is None:
            if ti == 24:
                type24_rows_all += 1
                txt = elem.get("Text") or ""
                if txt:
                    type24_nonempty_rows_all += 1
                    type24_len_sum_all += len(txt)
            continue
        rows_for_question_postids += 1
        type_counts_question[ti] += 1
        if ti >= 0:
            masks[idx] |= (1 << ti)
        if ti == 2:
            type2_rows_for_questions += 1
            n_type2[idx] += 1
            hid_raw = elem.get("Id")
            try:
                hid = int(hid_raw) if hid_raw is not None else -1
            except (TypeError, ValueError):
                hid = -1
            if lowest_type2_id[idx] < 0 or (hid >= 0 and hid < lowest_type2_id[idx]):
                lowest_type2_id[idx] = hid
        elif ti == 24:
            type24_rows_all += 1
            txt = elem.get("Text") or ""
            if txt:
                type24_nonempty_rows_all += 1
                type24_len_sum_all += len(txt)
                type24_nonempty_question_rows += 1
                type24_question_text_len_sum += len(txt)

    def _bit_count(bit: int) -> np.ndarray:
        return np.asarray([1 if (m >> bit) & 1 else 0 for m in masks], dtype=np.uint8)

    has2 = (n_type2 > 0).astype(np.uint8)
    has5 = _bit_count(5)
    has8 = _bit_count(8)
    has24 = _bit_count(24)

    type24_mean_len_q = (type24_question_text_len_sum / type24_nonempty_question_rows) if type24_nonempty_question_rows > 0 else 0.0
    type24_mean_len_all = (type24_len_sum_all / type24_nonempty_rows_all) if type24_nonempty_rows_all > 0 else 0.0
    # Policy per plan: active only if global question-row nonempty count > 0 and mean len >= 100.
    type24_policy_active = bool(
        type24_nonempty_question_rows > 0 and (type24_question_text_len_sum / type24_nonempty_question_rows) >= 100
    )

    type_list = sorted(int(k) for k in type_counts_question.keys() if k >= 0)
    question_type_presence = {}
    for ti in type_list:
        question_type_presence[str(ti)] = int(sum(1 for m in masks if (m >> ti) & 1))

    meta = {
        "rows_total": rows_total,
        "rows_without_type_id": rows_without_type_id,
        "rows_for_question_postids": rows_for_question_postids,
        "type2_rows_for_questions": type2_rows_for_questions,
        "type_counts_all_rows": {str(k): int(v) for k, v in sorted(type_counts_all.items(), key=lambda kv: kv[0])},
        "type_counts_question_rows": {str(k): int(v) for k, v in sorted(type_counts_question.items(), key=lambda kv: kv[0])},
        "question_type_presence_counts": question_type_presence,
        "type24_diagnostics": {
            "all_rows": int(type24_rows_all),
            "nonempty_rows_all": int(type24_nonempty_rows_all),
            "text_len_sum_all": int(type24_len_sum_all),
            "mean_text_len_all": round(type24_mean_len_all, 3),
            "question_rows_nonempty": int(type24_nonempty_question_rows),
            "question_text_len_sum": int(type24_question_text_len_sum),
            "question_mean_text_len": round(type24_mean_len_q, 3),
            "policy_active": type24_policy_active,
            "policy_rule": "type24 counted as conservative body-like revision only if question-row nonempty count > 0 and mean text len >= 100",
        },
        "repeated_type2_count": int(sum(1 for v in n_type2.tolist() if int(v) > 1)),
        "missing_type2_count": int(sum(1 for v in n_type2.tolist() if int(v) == 0)),
        "has2_count": int(has2.sum()),
        "has5_count": int(has5.sum()),
        "has8_count": int(has8.sum()),
        "has24_count": int(has24.sum()),
        "elapsed_s": round(time.time() - t0, 2),
    }
    return {
        "has2": has2,
        "has5": has5,
        "has8": has8,
        "has24": has24,
        "n_type2": n_type2,
        "lowest_type2_id": lowest_type2_id,
        "type24_policy_active": type24_policy_active,
        "calibration_history": cal_history,
        "meta": meta,
        "elapsed_s": round(time.time() - t0, 2),
    }


# -----------------------------------------------------------------------------
# STEP 6 targeted PostHistory scan for audit ids
# -----------------------------------------------------------------------------

def scan_posthistory_selected(path: str | Path, ids: Iterable[int]) -> dict[int, list[dict]]:
    """Stream PostHistory.xml and return every history row (attributes incl. Text) for PostIds in ids."""
    ids_str = {str(int(i)) for i in ids}
    out: dict[int, list[dict]] = {int(i): [] for i in ids}
    for elem in iter_rows(path):
        pid_s = elem.get("PostId")
        if pid_s in ids_str:
            pid = int(pid_s)
            out[pid].append(dict(elem.attrib))
    return out


# -----------------------------------------------------------------------------
# STEP 5 calibration route helper: lowest-Id type-2 Markdown rendering
# -----------------------------------------------------------------------------

def lowest_type2_text(history_rows: list[dict]) -> tuple[str | None, int | None, int, list[int]]:
    """Return (lowest-Id type-2 Text or None, lowest Id or None, type-2 row count, sorted type ids)."""
    type2 = []
    type_ids: list[int] = []
    for r in history_rows:
        try:
            ti = int(r.get("PostHistoryTypeId", "-1"))
        except (TypeError, ValueError):
            ti = -1
        type_ids.append(ti)
        if ti == 2:
            try:
                hid = int(r.get("Id", "-1"))
            except (TypeError, ValueError):
                hid = -1
            type2.append((hid, r.get("Text") or ""))
    type2.sort(key=lambda kv: kv[0])
    if type2:
        return type2[0][1], type2[0][0], len(type2), sorted(type_ids)
    return None, None, 0, sorted(type_ids)
