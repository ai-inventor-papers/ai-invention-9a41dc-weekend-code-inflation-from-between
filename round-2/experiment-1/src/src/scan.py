#!/usr/bin/env python3
"""Streaming XML scans for Posts.xml and PostHistory.xml with the documented parsing rules."""
from __future__ import annotations

import calendar
import re
import time
from collections import Counter
from datetime import date

import numpy as np
from lxml import etree

from measures import count_html

TAG_TOKEN_RE = re.compile(r"<([^<>]+)>")
QUESTION_POSTTYPE = "1"


def check_xml_safety(path: str) -> None:
    """Reject XML files declaring a DOCTYPE/ENTITY (no external entities should exist)."""
    with open(path, "rb") as fh:
        head = fh.read(16384)
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        raise RuntimeError(f"XML file declares DOCTYPE/ENTITY; refusing to parse: {path}")


def iter_rows(path: str):
    """Stream <row .../> elements with lxml iterparse; clear each element and previous siblings."""
    check_xml_safety(path)
    context = etree.iterparse(str(path), events=("end",), tag="row", huge_tree=True)
    for _event, elem in context:
        yield elem
        elem.clear()
        while elem.getprevious() is not None:
            del elem.getparent()[0]


def parse_epoch(s: str) -> int:
    """Parse 'YYYY-MM-DDTHH:MM:SSZ' (or with fractional seconds) as UTC epoch seconds."""
    if s is None or len(s) < 19:
        raise ValueError(f"bad CreationDate: {s!r}")
    y = int(s[0:4])
    mo = int(s[5:7])
    d = int(s[8:10])
    hh = int(s[11:13])
    mi = int(s[14:16])
    ss = int(s[17:19])
    return calendar.timegm((y, mo, d, hh, mi, ss, 0, 0, 0))


def date_fields(s: str) -> tuple[int, str, bool]:
    """Return (epoch seconds UTC, UTC date string YYYY-MM-DD, is_weekend)."""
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


def scan_posts_full(path: str, convention: str, snapshot: int, capture_ids: set[int] | None = None) -> dict:
    """Full streaming scan of Posts.xml collecting the 408,150 eligible questions.

    Eligible question = PostTypeId == '1' and CreationDate epoch < snapshot.
    Captures calibration Posts.Body HTML strings for capture_ids (for debugging only).
    """
    t0 = time.time()
    qids: list[int] = []
    ts_list: list[int] = []
    weekend_list: list[int] = []
    owner_list: list[int] = []
    tag_offsets: list[int] = [0]
    tag_ids: list[int] = []
    vocab: dict[str, int] = {}
    vocab_list: list[str] = []
    raw_l: list[int] = []
    code_l: list[int] = []
    outside_l: list[int] = []
    prose_l: list[int] = []
    captured: dict[int, dict] = {}

    rows_total = 0
    posttype_counts = Counter()
    q_rows_total = 0
    excluded_snapshot = 0
    missing_date = 0
    missing_owner = 0
    weekend_count = 0
    tag_format_counts = Counter()
    tag_incidence_total = 0
    empty_tags = 0
    min_ts = None
    max_ts = None
    created_qid_min = None
    created_qid_max = None

    capture_ids = capture_ids or set()
    for elem in iter_rows(path):
        rows_total += 1
        pt = elem.get("PostTypeId")
        posttype_counts[pt] += 1
        if pt != QUESTION_POSTTYPE:
            continue
        q_rows_total += 1
        cd = elem.get("CreationDate")
        if not cd:
            missing_date += 1
            continue
        try:
            epoch, dstr, is_weekend = date_fields(cd)
        except ValueError:
            missing_date += 1
            continue
        if epoch >= snapshot:
            excluded_snapshot += 1
            continue
        qid_s = elem.get("Id")
        qid = int(qid_s)
        owner_s = elem.get("OwnerUserId")
        owner = int(owner_s) if owner_s is not None and int(owner_s) > 0 else -1
        if owner < 0:
            missing_owner += 1
        tags, fmt = parse_tags(elem.get("Tags"))
        tag_format_counts[fmt] += 1
        if not tags:
            empty_tags += 1
        for tg in tags:
            tid = vocab.get(tg)
            if tid is None:
                tid = len(vocab_list)
                vocab[tg] = tid
                vocab_list.append(tg)
            tag_ids.append(tid)
            tag_incidence_total += 1
        tag_offsets.append(len(tag_ids))

        body = elem.get("Body") or ""
        m = count_html(body, convention=convention)
        raw_l.append(int(m["raw"]))
        code_l.append(int(m["code"]))
        outside_l.append(int(m["outside"]))
        prose_l.append(int(m["prose"]))

        qids.append(qid)
        ts_list.append(epoch)
        weekend_list.append(1 if is_weekend else 0)
        owner_list.append(owner)
        if is_weekend:
            weekend_count += 1
        min_ts = epoch if min_ts is None or epoch < min_ts else min_ts
        max_ts = epoch if max_ts is None or epoch > max_ts else max_ts
        created_qid_min = qid if created_qid_min is None or qid < created_qid_min else created_qid_min
        created_qid_max = qid if created_qid_max is None or qid > created_qid_max else created_qid_max
        if qid in capture_ids:
            captured[qid] = {
                "Id": qid,
                "CreationDate": cd,
                "UTC_date": dstr,
                "epoch": epoch,
                "is_weekend": bool(is_weekend),
                "OwnerUserId": owner,
                "Tags": list(tags),
                "Tags_raw": elem.get("Tags"),
                "Body_html": body,
                "html_measures": {k: m[k] for k in ("raw", "code", "outside", "prose", "share")},
            }

    n = len(qids)
    out = {
        "n": n,
        "qids": np.asarray(qids, dtype=np.int64),
        "ts": np.asarray(ts_list, dtype=np.int64),
        "is_weekend": np.asarray(weekend_list, dtype=np.uint8),
        "owner": np.asarray(owner_list, dtype=np.int64),
        "tag_offsets": np.asarray(tag_offsets, dtype=np.int32),
        "tag_ids": np.asarray(tag_ids, dtype=np.int32),
        "raw": np.asarray(raw_l, dtype=np.int32),
        "code": np.asarray(code_l, dtype=np.int32),
        "outside": np.asarray(outside_l, dtype=np.int32),
        "prose": np.asarray(prose_l, dtype=np.int32),
        "vocab": vocab_list,
        "captured": captured,
        "meta": {
            "rows_total": rows_total,
            "posttype_counts": {str(k): int(v) for k, v in sorted(posttype_counts.items(), key=lambda kv: str(kv[0]))},
            "question_rows_total": q_rows_total,
            "excluded_creationdate_ge_snapshot": excluded_snapshot,
            "missing_creationdate": missing_date,
            "eligible_question_count": n,
            "weekday_count": n - weekend_count,
            "weekend_count": weekend_count,
            "missing_owner_count": missing_owner,
            "distinct_tags": len(vocab_list),
            "tag_incidence_total": tag_incidence_total,
            "empty_tag_questions": empty_tags,
            "tag_format_counts": dict(tag_format_counts),
            "min_epoch": int(min_ts) if min_ts is not None else None,
            "max_epoch": int(max_ts) if max_ts is not None else None,
            "min_creationdate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(min_ts)) if min_ts is not None else None,
            "max_creationdate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(max_ts)) if max_ts is not None else None,
            "qid_min": int(created_qid_min) if created_qid_min is not None else None,
            "qid_max": int(created_qid_max) if created_qid_max is not None else None,
            "elapsed_s": round(time.time() - t0, 2),
        },
    }
    assert out["raw"].shape[0] == n
    assert np.array_equal(out["raw"], out["code"] + out["outside"])
    return out


def scan_posts_selected(path: str, ids: set[int], snapshot: int | None = None) -> dict[int, dict]:
    """Stream Posts.xml and capture full attributes for rows whose question Id is in ids."""
    ids_str = {str(i) for i in ids}
    found: dict[int, dict] = {}
    for elem in iter_rows(path):
        if elem.get("PostTypeId") != QUESTION_POSTTYPE:
            continue
        id_s = elem.get("Id")
        if id_s not in ids_str:
            continue
        qid = int(id_s)
        cd = elem.get("CreationDate")
        rec = dict(elem.attrib)
        rec["Id"] = qid
        if cd:
            try:
                rec["epoch"] = parse_epoch(cd)
                rec["UTC_date"] = cd[:10]
                rec["is_weekend"] = date_fields(cd)[2]
            except ValueError:
                pass
        if snapshot is not None and rec.get("epoch") is not None and rec["epoch"] >= snapshot:
            continue
        found[qid] = rec
    return found


def scan_posthistory_full(path: str, qid_str_to_idx: dict[str, int], n: int) -> dict:
    """Stream PostHistory.xml; collect per-question type mask, type-2 initial text, type counts."""
    t0 = time.time()
    has_type2 = np.zeros(n, dtype=np.uint8)
    n_type2 = np.zeros(n, dtype=np.int32)
    type2_lowest_id = np.full(n, -1, dtype=np.int64)
    initial_text: list[str | None] = [None] * n
    type_mask: list[int] = [0] * n
    type_counts_all: Counter = Counter()
    type_counts_question: Counter = Counter()
    type_text_nonempty_question: Counter = Counter()
    type_text_len_sum_question: Counter = Counter()
    rows_total = 0
    rows_for_questions = 0
    type2_rows_question = 0
    rows_before_question_type2 = 0

    for elem in iter_rows(path):
        rows_total += 1
        ts = elem.get("PostHistoryTypeId")
        if ts is None:
            continue
        ti = int(ts)
        type_counts_all[ti] += 1
        pid = elem.get("PostId")
        idx = qid_str_to_idx.get(pid)
        if idx is None:
            continue
        rows_for_questions += 1
        type_counts_question[ti] += 1
        type_mask[idx] |= (1 << ti)
        text = elem.get("Text")
        if ti != 2:
            if text:
                type_text_nonempty_question[ti] += 1
                type_text_len_sum_question[ti] += len(text)
        else:
            type2_rows_question += 1
            has_type2[idx] = 1
            hid = int(elem.get("Id"))
            n_type2[idx] += 1
            # lowest Id if repeated type-2 rows for the same post
            if type2_lowest_id[idx] < 0 or hid < type2_lowest_id[idx]:
                type2_lowest_id[idx] = hid
                initial_text[idx] = text or ""
            rows_before_question_type2 += 0

    return {
        "has_type2": has_type2,
        "n_type2": n_type2,
        "type2_lowest_id": type2_lowest_id,
        "initial_text": initial_text,
        "type_mask": type_mask,
        "meta": {
            "rows_total": rows_total,
            "rows_for_question_postids": rows_for_questions,
            "type2_rows_for_questions": type2_rows_question,
            "type_counts_all_rows": {str(k): int(v) for k, v in sorted(type_counts_all.items(), key=lambda kv: kv[0])},
            "type_counts_question_rows": {str(k): int(v) for k, v in sorted(type_counts_question.items(), key=lambda kv: kv[0])},
            "type_text_nonempty_question_rows": {str(k): int(v) for k, v in sorted(type_text_nonempty_question.items(), key=lambda kv: kv[0])},
            "type_text_len_sum_question_rows": {str(k): int(v) for k, v in sorted(type_text_len_sum_question.items(), key=lambda kv: kv[0])},
            "elapsed_s": round(time.time() - t0, 2),
        },
    }


def scan_posthistory_selected(path: str, ids: set[str]) -> dict[str, list[dict]]:
    """Stream PostHistory.xml and return all history rows for PostIds in ids (str ids)."""
    out: dict[str, list[dict]] = {i: [] for i in ids}
    for elem in iter_rows(path):
        pid = elem.get("PostId")
        if pid in out:
            out[pid].append(dict(elem.attrib))
    return out


def body_edit_types_from_diagnostics(type_mask: list[int], type_counts_question: dict, text_nonempty_q: dict, len_sum_q: dict) -> tuple[set[int], list[dict]]:
    """Decide which PostHistoryTypeId rows count as body revisions beyond initial type 2.

    Official schema semantics: 5 = Edit Body, 8 = Rollback Body.  Conservative policy for
    unexpected non-type-2 body-like revision types: a candidate type (24 Suggested Edit Applied)
    is counted as a body revision only if its question-row text is non-empty and body-like
    (mean length >= 100 chars and total length substantial).  Title/tag/author/lock rows
    (types 1,3,4,6,7,9,10-22,25,31,33-38,50,52,53,66) are NOT body revisions.
    """
    from config import EXTRA_BODY_CANDIDATE_TYPES

    body_types: set[int] = {5, 8}
    diagnostics: list[dict] = []
    for t, cnt in sorted(text_nonempty_q.items()):
        ti = int(t)
        if ti in (2, 5, 8):
            continue
        mean_len = len_sum_q.get(str(ti), 0) / cnt if cnt else 0.0
        pol = ""
        if ti in EXTRA_BODY_CANDIDATE_TYPES and cnt > 0 and mean_len >= 100:
            body_types.add(ti)
            pol = "conservatively counted as body revision (non-type2 body-like edit text)"
        elif ti in EXTRA_BODY_CANDIDATE_TYPES:
            pol = "present but text not body-like; not counted as body revision"
        diagnostics.append({"type": ti, "rows": cnt, "mean_text_len": round(mean_len, 1), "policy": pol})
    return body_types, diagnostics
