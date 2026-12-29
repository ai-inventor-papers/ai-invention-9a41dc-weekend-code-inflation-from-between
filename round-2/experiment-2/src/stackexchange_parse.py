"""Streaming parsers for the pinned Ask Ubuntu Stack Exchange dump.

Posts.xml and PostHistory.xml are parsed with xml.etree.ElementTree.iterparse,
row-by-row, clearing elements as they finish so the whole XML never sits in
memory.  Dates are converted to exact integer microseconds since the Unix epoch
in UTC (naive UTC date; time-zone shifts are deliberately not applied).

Question items: Posts rows with PostTypeId == 1 and CreationDate epoch seconds
strictly less than the snapshot epoch (1712475834).

Body revision bookkeeping (PostHistory): for rows whose PostId is one of the
kept questions, rows with PostHistoryTypeId in {2 (Initial Body), 5 (Body Edited),
8 (Rollback Body)} count as body revisions.  The type-2 row with the lowest
numeric history Id supplies the as-posted raw Markdown text.  single_body_revision
means exactly one counted body revision and that row is type 2.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import numpy as np
import xml.etree.ElementTree as ET

from tag_taxonomy import parse_tags_attr


_EPOCH0 = datetime(1970, 1, 1)


def parse_creation_date(date_str: str) -> tuple[int, bool]:
    """Parse Stack Exchange ISO CreationDate as UTC; return (epoch_us, is_weekend)."""
    s = date_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    delta = dt - _EPOCH0
    epoch_us = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    is_weekend = dt.weekday() >= 5  # Saturday=5, Sunday=6
    return int(epoch_us), bool(is_weekend)


def iter_rows(xml_path: str, root_tag: str, clear_every: int = 50_000):
    """Yield (attributes dict, row counter) for each <row> end event.

    Uses start+end events only to capture the root element for periodic clearing.
    """
    context = ET.iterparse(xml_path, events=("start", "end"))
    root = None
    n_rows = 0
    for event, elem in context:
        if event == "start":
            if elem.tag == root_tag and root is None:
                root = elem
            continue
        if elem.tag == "row":
            attrib = dict(elem.attrib)
            elem.clear()
            n_rows += 1
            if root is not None and n_rows % clear_every == 0:
                root.clear()
            yield attrib, n_rows
    # final cleanup
    if root is not None:
        root.clear()


def parse_posts(posts_xml: str, snapshot_epoch: int = 1712475834) -> dict:
    """Stream Posts.xml and collect filtered question records."""
    snapshot_us = int(snapshot_epoch) * 1_000_000

    qids_list: list[int] = []
    owners_list: list[int] = []     # -1 sentinel for missing / non-positive OwnerUserId
    epoch_us_list: list[int] = []
    weekend_list: list[bool] = []
    tags_list: list[tuple[str, ...]] = []
    body_list: list[str] = []

    stats = {
        "n_rows_total": 0,
        "post_type_counts": {},
        "n_question_rows_before_snapshot_filter": 0,
        "n_questions_filtered_out_by_snapshot": 0,
        "n_questions_kept": 0,
        "owner_missing_questions": 0,
        "owner_nonpositive_questions": 0,
        "creation_date_parse_errors": 0,
        "body_missing_questions": 0,
        "tags_empty_questions": 0,
        "tags_pipe_format_questions": 0,
        "tags_angle_format_questions": 0,
        "min_epoch_us": None,
        "max_epoch_us": None,
        "min_qid": None,
        "max_qid": None,
    }

    for attrib, n_rows in iter_rows(posts_xml, "posts"):
        stats["n_rows_total"] = n_rows
        pt = attrib.get("PostTypeId")
        stats["post_type_counts"][pt] = stats["post_type_counts"].get(pt, 0) + 1
        if pt != "1":
            continue
        stats["n_question_rows_before_snapshot_filter"] += 1
        cd = attrib.get("CreationDate")
        try:
            epoch_us, weekend = parse_creation_date(cd)
        except Exception:
            stats["creation_date_parse_errors"] += 1
            continue
        if epoch_us >= snapshot_us:
            stats["n_questions_filtered_out_by_snapshot"] += 1
            continue
        qid = int(attrib["Id"])
        owner_attr = attrib.get("OwnerUserId")
        if owner_attr is None or str(owner_attr).strip() == "":
            owner = -1
            stats["owner_missing_questions"] += 1
        else:
            try:
                owner_val = int(owner_attr)
            except ValueError:
                owner_val = -1
            if owner_val > 0:
                owner = owner_val
            else:
                owner = -1
                stats["owner_nonpositive_questions"] += 1

        raw_tags = attrib.get("Tags") or ""
        if not raw_tags:
            tags: tuple[str, ...] = ()
            stats["tags_empty_questions"] += 1
        else:
            tags_t = tuple(parse_tags_attr(raw_tags))
            tags = tags_t
            if not tags:
                stats["tags_empty_questions"] += 1
            elif "|" in raw_tags:
                stats["tags_pipe_format_questions"] += 1
            elif "<" in raw_tags:
                stats["tags_angle_format_questions"] += 1

        body = attrib.get("Body")
        if body is None:
            body = ""
            stats["body_missing_questions"] += 1

        qids_list.append(qid)
        owners_list.append(owner)
        epoch_us_list.append(epoch_us)
        weekend_list.append(weekend)
        tags_list.append(tags)
        body_list.append(body)

        stats["n_questions_kept"] = len(qids_list)
        if stats["min_epoch_us"] is None or epoch_us < stats["min_epoch_us"]:
            stats["min_epoch_us"] = epoch_us
        if stats["max_epoch_us"] is None or epoch_us > stats["max_epoch_us"]:
            stats["max_epoch_us"] = epoch_us
        if stats["min_qid"] is None or qid < stats["min_qid"]:
            stats["min_qid"] = qid
        if stats["max_qid"] is None or qid > stats["max_qid"]:
            stats["max_qid"] = qid

    qids_arr = np.asarray(qids_list, dtype=np.int64)
    owners_arr = np.asarray(owners_list, dtype=np.int64)
    epoch_us_arr = np.asarray(epoch_us_list, dtype=np.int64)
    weekend_arr = np.asarray(weekend_list, dtype=bool)
    return {
        "qids": qids_arr,
        "owners": owners_arr,
        "epoch_us": epoch_us_arr,
        "weekend": weekend_arr,
        "tags": tags_list,
        "body": body_list,
        "stats": stats,
    }


def parse_posthistory(ph_xml: Optional[str], qids: np.ndarray) -> dict:
    """Stream PostHistory.xml and gather body-revision bookkeeping for questions.

    If ph_xml is None/missing/unreadable, returns all-zero bookkeeping (which makes
    every question fall back to Posts.Body and yields no single-body-revision
    audit candidates).
    """
    n = len(qids)
    body_rev_count = np.zeros(n, dtype=np.int32)
    first_body_type = np.zeros(n, dtype=np.int8)
    type2_min_id = np.full(n, -1, dtype=np.int64)
    initial_text: list[Optional[str]] = [None] * n
    qid_to_idx = {int(q): i for i, q in enumerate(qids)}

    stats = {
        "posthistory_file_present": False,
        "n_rows_total": 0,
        "n_rows_matching_kept_questions": 0,
        "body_revision_rows_type2": 0,
        "body_revision_rows_type5": 0,
        "body_revision_rows_type8": 0,
        "questions_with_type2_row": 0,
        "questions_with_body_revisions": 0,
        "questions_single_body_revision_type2": 0,
        "questions_body_revisions_multiple": 0,
        "questions_multi_or_other_without_type2": 0,
        "questions_with_zero_body_rev_rows": 0,
        "posthistory_parse_errors": 0,
    }

    if ph_xml is None:
        stats["questions_with_zero_body_rev_rows"] = n
        return {
            "body_rev_count": body_rev_count,
            "first_body_type": first_body_type,
            "type2_min_id": type2_min_id,
            "initial_text": initial_text,
            "single_body_revision": np.zeros(n, dtype=bool),
            "has_type2": np.zeros(n, dtype=bool),
            "stats": stats,
        }

    import os
    if not os.path.exists(ph_xml):
        stats["questions_with_zero_body_rev_rows"] = n
        return {
            "body_rev_count": body_rev_count,
            "first_body_type": first_body_type,
            "type2_min_id": type2_min_id,
            "initial_text": initial_text,
            "single_body_revision": np.zeros(n, dtype=bool),
            "has_type2": np.zeros(n, dtype=bool),
            "stats": stats,
        }

    stats["posthistory_file_present"] = True
    for attrib, n_rows in iter_rows(ph_xml, "posthistory"):
        stats["n_rows_total"] = n_rows
        tid = attrib.get("PostHistoryTypeId")
        if tid not in ("2", "5", "8"):
            continue
        pid_attr = attrib.get("PostId")
        if pid_attr is None:
            continue
        try:
            pid = int(pid_attr)
        except ValueError:
            stats["posthistory_parse_errors"] += 1
            continue
        idx = qid_to_idx.get(pid)
        if idx is None:
            continue
        stats["n_rows_matching_kept_questions"] += 1
        if tid == "2":
            stats["body_revision_rows_type2"] += 1
            rid_attr = attrib.get("Id")
            try:
                rid = int(rid_attr) if rid_attr is not None else -1
            except ValueError:
                rid = -1
            if type2_min_id[idx] < 0 or (rid >= 0 and rid < type2_min_id[idx]):
                type2_min_id[idx] = rid
                text = attrib.get("Text")
                initial_text[idx] = text if text is not None else ""
        elif tid == "5":
            stats["body_revision_rows_type5"] += 1
        else:
            stats["body_revision_rows_type8"] += 1

        if body_rev_count[idx] == 0:
            first_body_type[idx] = int(tid)
        body_rev_count[idx] += 1

    single = (body_rev_count == 1) & (first_body_type == 2)
    has_type2 = type2_min_id >= 0
    stats["questions_with_type2_row"] = int(has_type2.sum())
    stats["questions_with_body_revisions"] = int((body_rev_count > 0).sum())
    stats["questions_single_body_revision_type2"] = int(single.sum())
    stats["questions_body_revisions_multiple"] = int((body_rev_count > 1).sum())
    stats["questions_multi_or_other_without_type2"] = int(((body_rev_count > 0) & (~has_type2)).sum())
    stats["questions_with_zero_body_rev_rows"] = int((body_rev_count == 0).sum())
    return {
        "body_rev_count": body_rev_count,
        "first_body_type": first_body_type,
        "type2_min_id": type2_min_id,
        "initial_text": initial_text,
        "single_body_revision": single,
        "has_type2": has_type2,
        "stats": stats,
    }
