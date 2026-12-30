#!/usr/bin/env python3
"""Independent re-derivation check for the September 2026 Ask Ubuntu dump release artifact.

This script deliberately imports NO modules from `src/`. It re-parses the raw
extracted XML with the Python standard-library `xml.etree.ElementTree.iterparse`
stream parser, re-implements the pinned block_only counting convention and the
SHA-ordered audit selection, re-renders type-2 Markdown with python-markdown,
recomputes all count rules, artificial-post diagnostics, calibration routes and
audit agreement, and compares the recomputed values with `full_method_out.json`
(and the referenced parser-audit rows JSON).

It is a verification artifact only: it does not feed any gate input. Output:
results/independent_check.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import resource
import sys
import time
from array import array
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterator
from xml.etree import ElementTree as ET

# ---------------------------------------------------------------------------
# Hard-coded shared-protocol / artifact constants (independent of src.*)
# ---------------------------------------------------------------------------
CUTOFF = 1712475834                 # 2024-04-07T07:43:54Z
DAY_START = 1712448000              # 2024-04-07T00:00:00Z
NEXT_DAY_START = 1712534400         # 2024-04-08T00:00:00Z
ARTIFICIAL_IDS = {1000000001, 1000000010}
REPORTED_STRICT = 408157
REQUIRED_COUNT = 408150
AUDIT_SEED = 20261229
AUDIT_N = 200
AUDIT_MIN_AGREE = 190
TOL_CODE = 2
TOL_RAW = 2
TOL_PROSE = 1
CONVENTION = "block_only"
PINNED_ARCHIVE_SIZE = 1150048747
PINNED_ARCHIVE_SHA1 = "9180981127c1df58b1380ed3b110550ee320f522"
PINNED_ARCHIVE_MTIME = 1791750892
CALIBRATION_IDS = (1509657, 1509701)
CAL_EXPECTED = {
    1509657: {
        "utc_date": "2024-04-05", "weekday_label": "weekday", "is_weekend": False,
        "owner": 217641, "tags": ["22.04", "kde", "kubuntu", "plasma"],
        "measures": {"code": 146, "raw": 504, "outside": 358, "prose": 72, "share": 0.29},
    },
    1509701: {
        "utc_date": "2024-04-06", "weekday_label": "weekend", "is_weekend": True,
        "owner": 217641, "tags": ["22.04", "internet", "kubuntu", "network-manager", "networking"],
        "measures": {"code": 0, "raw": 584, "outside": 584, "prose": 114, "share": 0.0},
    },
}
RULE_ORDER = ("q_all", "q_lt", "q_le", "q_eq", "q_date_lt", "q_date_le", "q_apr7_before", "q_apr7_after")
RULE_META = {
    "q_all": ("PostTypeId=1 rows with any CreationDate (no cutoff)", "nonprotocol_all_questions_no_cutoff", "nonprotocol_all_questions_no_cutoff"),
    "q_lt": ("PostTypeId=1 rows with epoch(CreationDate) < 1712475834 (protocol strict cutoff)", "protocol_strict_epoch_including_artificial_raw", "protocol"),
    "q_le": ("PostTypeId=1 rows with epoch(CreationDate) <= 1712475834 (inclusive cutoff)", "nonprotocol_inclusive_cutoff", "nonprotocol_inclusive_cutoff"),
    "q_eq": ("PostTypeId=1 rows with epoch(CreationDate) == 1712475834 (exactly the cutoff second)", "nonprotocol_exact_epoch", "nonprotocol_exact_epoch"),
    "q_date_lt": ("PostTypeId=1 rows with UTC CreationDate date < 2024-04-07 (epoch < 1712448000)", "nonprotocol_calendar_day_strict", "nonprotocol_calendar_day_strict"),
    "q_date_le": ("PostTypeId=1 rows with UTC CreationDate date <= 2024-04-07 (epoch < 1712534400)", "nonprotocol_calendar_day_inclusive", "nonprotocol_calendar_day_inclusive"),
    "q_apr7_before": ("PostTypeId=1 rows with 2024-04-07T00:00:00Z <= epoch < 1712475834 (Apr 7 before cutoff)", "nonprotocol_apr7_window_diagnostic", "nonprotocol_apr7_window_diagnostic"),
    "q_apr7_after": ("PostTypeId=1 rows with 1712475834 <= epoch < 2024-04-08T00:00:00Z (Apr 7 from cutoff to day end)", "nonprotocol_apr7_window_diagnostic", "nonprotocol_apr7_window_diagnostic"),
}

_EST_SECONDS = time.time()
print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%SZ')}] independent re-derivation start", flush=True)

# Resource caps consistent with the 2-vCPU / 16 GiB cgroup pod.
RAM_CAP = 12 * 1024**3
try:
    resource.setrlimit(resource.RLIMIT_AS, (RAM_CAP, RAM_CAP))
    resource.setrlimit(resource.RLIMIT_CPU, (7200, 7320))
except (ValueError, OSError) as exc:
    print(f"resource-limit note: {exc}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Independent block_only HTML counter (separate implementation, same documented convention)
# ---------------------------------------------------------------------------
_BLOCK = frozenset(
    "p div li ul ol blockquote pre h1 h2 h3 h4 h5 h6 br hr table tr td th tbody "
    "thead tfoot dl dt dd address article aside details figcaption figure footer "
    "header main nav section summary form fieldset".split()
)
_SKIP = frozenset(("script", "style"))
_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
_WS_RE = re.compile(r"\s+")


def independent_nonws(text: str) -> int:
    return len(_WS_RE.sub("", text))


def independent_remove_fence_lines(text: str) -> str:
    if "`" not in text and "~" not in text:
        return text
    lines = text.split("\n")
    kept = [ln for ln in lines if not _FENCE_RE.match(ln)]
    return text if len(kept) == len(lines) else "\n".join(kept)


class IndependentBodyCounter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pre_depth = 0
        self.skip_depth = 0
        self.outside_parts: list[str] = []
        self.code_parts: list[str] = []

    def _emit_boundary(self) -> None:
        self.outside_parts.append("\n")

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in _SKIP:
            self.skip_depth += 1
            return
        if t == "pre":
            self.pre_depth += 1
            self._emit_boundary()
            return
        if self.pre_depth == 0 and t in _BLOCK:
            self._emit_boundary()

    def handle_startendtag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in _SKIP:
            return
        if t == "pre":
            self._emit_boundary()
            self._emit_boundary()
            return
        if self.pre_depth == 0 and t in _BLOCK:
            self._emit_boundary()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if t == "pre":
            if self.pre_depth > 0:
                self.pre_depth -= 1
            self._emit_boundary()
            return
        if self.pre_depth == 0 and t in _BLOCK:
            self._emit_boundary()

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0 or not data:
            return
        if self.pre_depth > 0:
            self.code_parts.append(data)
        else:
            self.outside_parts.append(data)

    def handle_comment(self, data: str) -> None:
        return

    def handle_decl(self, decl: str) -> None:
        return

    def handle_pi(self, data: str) -> None:
        return

    def unknown_decl(self, data: str) -> None:
        return

    def result(self) -> dict[str, Any]:
        outside_text = independent_remove_fence_lines("".join(self.outside_parts))
        code_text = independent_remove_fence_lines("".join(self.code_parts))
        outside = independent_nonws(outside_text)
        code = independent_nonws(code_text)
        raw = outside + code
        prose = len(outside_text.split())
        share = (code / raw) if raw > 0 else None
        return {"raw": raw, "code": code, "outside": outside, "prose": prose, "share": share}


def independent_count_html(html: str | None) -> dict[str, Any]:
    parser = IndependentBodyCounter()
    parser.feed(html or "")
    parser.close()
    res = parser.result()
    assert res["raw"] == res["code"] + res["outside"], res
    assert res["code"] >= 0 and res["outside"] >= 0
    if res["raw"] > 0:
        assert 0.0 <= res["share"] <= 1.0, res
    else:
        assert res["share"] is None, res
    return res


def independent_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1 << 22)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def independent_split_input_info(base_path: Path, label: str, root: Path) -> dict[str, Any]:
    """Verify split XML parts and reconstruct the original member bytes for size/SHA checks."""
    manifest_path = root / "results" / "xml_split_parts.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"missing split manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rec = (manifest.get("files") or {}).get(label)
    if not rec:
        raise ValueError(f"split manifest has no entry for {label}")
    part_dir = base_path.with_name(base_path.name + ".parts")
    parts = sorted(part_dir.glob("part_*.xml")) if part_dir.is_dir() else []
    rec_parts = rec.get("parts") or []
    if not parts or len(parts) != len(rec_parts):
        raise ValueError(f"split part count mismatch for {label}: files={len(parts)} manifest={len(rec_parts)}")
    for i, part in enumerate(parts):
        if rec_parts[i].get("filename") != part.name:
            raise ValueError(f"split part order/name mismatch for {label} at {i}: {part.name} != {rec_parts[i].get('filename')}")
    header_len = int(rec["header_len"])
    footer_len = int(rec["footer_len"])
    orig_hash = hashlib.sha256()
    orig_bytes = 0
    total_part_bytes = 0
    max_part_bytes = 0
    prefix_bytes: bytes | None = None
    suffix_bytes: bytes | None = None
    for i, part in enumerate(parts):
        recp = rec_parts[i]
        size = part.stat().st_size
        if size >= 100 * 1024 * 1024:
            raise ValueError(f"split part is not below 100 MB: {part} size={size}")
        if int(recp.get("size_bytes") or -1) != size:
            raise ValueError(f"split part size differs from manifest for {label} part {i}: {size} != {recp.get('size_bytes')}")
        part_hash = hashlib.sha256()
        with part.open("rb") as fh:
            head = fh.read(header_len)
            if len(head) != header_len:
                raise ValueError(f"split part header too short: {part}")
            part_hash.update(head)
            if prefix_bytes is None:
                prefix_bytes = head
                orig_hash.update(head)
                orig_bytes += len(head)
            elif head != prefix_bytes:
                raise ValueError(f"split part header differs from first part: {part}")
            middle_len = size - header_len - footer_len
            if middle_len < 0:
                raise ValueError(f"split part smaller than header+footer: {part}")
            remaining = middle_len
            while remaining > 0:
                chunk = fh.read(min(1 << 22, remaining))
                if not chunk:
                    raise ValueError(f"split part ended inside row region: {part}")
                part_hash.update(chunk)
                orig_hash.update(chunk)
                orig_bytes += len(chunk)
                remaining -= len(chunk)
            foot = fh.read(footer_len)
            if len(foot) != footer_len:
                raise ValueError(f"split part footer too short: {part}")
            part_hash.update(foot)
            if suffix_bytes is None:
                suffix_bytes = foot
            elif foot != suffix_bytes:
                raise ValueError(f"split part footer differs from first part: {part}")
            if fh.read(1):
                raise ValueError(f"extra bytes after footer in split part: {part}")
        if part_hash.hexdigest() != recp.get("sha256"):
            raise ValueError(f"split part SHA-256 differs from manifest for {label} part {i}")
        total_part_bytes += size
        if size > max_part_bytes:
            max_part_bytes = size
    if prefix_bytes is None or suffix_bytes is None:
        raise ValueError(f"empty split parts for {label}")
    orig_hash.update(suffix_bytes)
    orig_bytes += footer_len
    if int(rec.get("source_original_size") or -1) != orig_bytes:
        raise ValueError(f"reconstructed size mismatch for {label}: {orig_bytes} != {rec.get('source_original_size')}")
    if orig_hash.hexdigest() != rec.get("source_original_sha256"):
        raise ValueError(f"reconstructed SHA-256 mismatch for {label}: {orig_hash.hexdigest()} != {rec.get('source_original_sha256')}")
    if hashlib.sha256(prefix_bytes).hexdigest() != rec.get("header_sha256"):
        raise ValueError(f"header SHA-256 mismatch for {label}")
    if hashlib.sha256(suffix_bytes).hexdigest() != rec.get("footer_sha256"):
        raise ValueError(f"footer SHA-256 mismatch for {label}")
    return {
        "path": str(part_dir.relative_to(root)) if part_dir.is_relative_to(root) else str(part_dir),
        "size_bytes": orig_bytes,
        "sha256": orig_hash.hexdigest(),
        "sha256_computation_method": "hashlib.sha256 over reconstructed original bytes from verified row-aligned split parts",
        "storage_mode": "row_aligned_xml_parts",
        "parts_dir": "data/extracted/" + part_dir.name,
        "parts_count": len(parts),
        "total_part_bytes": total_part_bytes,
        "max_part_size_bytes": max_part_bytes,
        "split_manifest": "results/xml_split_parts.json",
    }


def independent_sample_fingerprint(ids: list[int]) -> str:
    body = "\n".join(str(int(i)) for i in sorted(int(x) for x in ids))
    return hashlib.sha256(body.encode("ascii")).hexdigest()


def independent_epoch_fields(cd: str | None) -> tuple[int | None, str | None, bool | None]:
    if not cd:
        return None, None, None
    try:
        # CreationDate is written as YYYY-MM-DDTHH:MM:SS with optional fractional seconds; the
        # epoch is the whole second (same as the documented convention).
        dt = datetime.strptime(cd[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        return int(dt.timestamp()), dt.strftime("%Y-%m-%d"), dt.weekday() >= 5
    except ValueError:
        return None, None, None


def independent_owner(raw: str | None) -> int:
    if raw is None:
        return -1
    try:
        v = int(raw)
    except (TypeError, ValueError):
        return -1
    return v if v > 0 else -1


def independent_parse_tags(raw: str | None) -> tuple[list[str], str]:
    if not raw:
        return [], "empty"
    s = raw.strip()
    if s.startswith("<"):
        fmt = "angle"
        tokens = re.findall(r"<([^<>]+)>", s)
    elif "|" in s:
        fmt = "pipe"
        tokens = s.split("|")
    else:
        fmt = "whitespace"
        tokens = s.split()
    out: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        t = tok.strip().lower()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out, fmt


def independent_xml_sources(path: Path) -> list[Path]:
    """Resolve a single XML file or its row-aligned split parts under `<name>.parts/`."""
    if path.is_file():
        return [path]
    part_dir = path.with_name(path.name + ".parts")
    parts = sorted(part_dir.glob("part_*.xml")) if part_dir.is_dir() else []
    if parts:
        return parts
    raise FileNotFoundError(f"missing XML file or split parts for {path}")


def independent_xml_present(path: Path) -> bool:
    if path.is_file():
        return True
    part_dir = path.with_name(path.name + ".parts")
    return part_dir.is_dir() and any(part_dir.glob("part_*.xml"))


def iter_xml_rows(path: Path) -> Iterator[ET.Element]:
    """Yield each <row> end event from all sorted parts, clearing every other element."""
    for part in independent_xml_sources(path):
        it = ET.iterparse(str(part), events=("end",))
        for _event, elem in it:
            if elem.tag != "row":
                elem.clear()
                continue
            yield elem
            elem.clear()


# ---------------------------------------------------------------------------
# STEP 1 (independent): Posts.xml streaming census
# ---------------------------------------------------------------------------
def independent_scan_posts(path: Path, calibration_ids: tuple[int, int]) -> dict[str, Any]:
    raw_counts = {k: 0 for k in RULE_ORDER}
    noart_counts = {k: 0 for k in RULE_ORDER}
    posttype_counts: Counter = Counter()
    rows_total = 0
    question_rows_total = 0
    missing_id_questions = 0
    missing_creationdate_questions = 0
    invalid_creationdate_questions = 0
    owner_missing_protocol_eligible = 0
    tag_format_counts_all: Counter = Counter()
    tag_format_counts_protocol: Counter = Counter()
    empty_tags_protocol = 0
    tag_incidence_protocol = 0
    distinct_tags: set[str] = set()
    tag_format_by_calibration: dict[int, str] = {}
    artificial_rows: list[dict[str, Any]] = []
    calibration_posts: dict[int, dict[str, Any]] = {}
    qids: list[int] = []
    ts: list[int] = []
    owners: list[int] = []
    weekend: list[int] = []
    weekday_count = weekend_count = 0
    min_ts = max_ts = None
    min_qid = max_qid = None
    cal_ids = set(calibration_ids)
    qids_sorted = True
    last_qid = None

    for elem in iter_xml_rows(path):
        rows_total += 1
        pt = elem.get("PostTypeId")
        posttype_counts[str(pt) if pt is not None else "missing"] += 1
        id_raw = elem.get("Id")
        qid: int | None = None
        if id_raw is not None:
            try:
                qid = int(id_raw)
            except (TypeError, ValueError):
                qid = None
        is_art = qid is not None and qid in ARTIFICIAL_IDS
        cd = elem.get("CreationDate")
        epoch, utc_date, wend = independent_epoch_fields(cd)

        if is_art:
            body = elem.get("Body") or ""
            artificial_rows.append({
                "Id": qid, "PostTypeId": pt, "CreationDate": cd, "epoch": epoch,
                "UTC_date": utc_date, "is_weekend": wend,
                "OwnerUserId": independent_owner(elem.get("OwnerUserId")),
                "Tags": elem.get("Tags"), "Body_length": len(body),
                "Body_present": len(body) > 0,
            })
        if qid is not None and qid in cal_ids:
            tags_q, fmt_q = independent_parse_tags(elem.get("Tags"))
            calibration_posts[qid] = {
                "Id": qid, "PostTypeId": pt, "attrs": dict(elem.attrib),
                "CreationDate": cd, "epoch": epoch, "UTC_date": utc_date, "is_weekend": wend,
                "OwnerUserId": independent_owner(elem.get("OwnerUserId")),
                "OwnerUserId_raw": elem.get("OwnerUserId"), "Tags_raw": elem.get("Tags"),
                "tags": tags_q, "tag_format": fmt_q,
                "Body_html": elem.get("Body") or "", "body_length": len(elem.get("Body") or ""),
            }
            tag_format_by_calibration[qid] = fmt_q

        if pt != "1":
            elem.clear()
            continue
        question_rows_total += 1
        if qid is None:
            missing_id_questions += 1
            elem.clear()
            continue

        raw_counts["q_all"] += 1
        if not is_art:
            noart_counts["q_all"] += 1
        if not cd:
            missing_creationdate_questions += 1
            elem.clear()
            continue
        if epoch is None:
            invalid_creationdate_questions += 1
            elem.clear()
            continue

        flags = {
            "q_lt": epoch < CUTOFF, "q_le": epoch <= CUTOFF, "q_eq": epoch == CUTOFF,
            "q_date_lt": epoch < DAY_START, "q_date_le": epoch < NEXT_DAY_START,
            "q_apr7_before": DAY_START <= epoch < CUTOFF,
            "q_apr7_after": CUTOFF <= epoch < NEXT_DAY_START,
        }
        for key, ok in flags.items():
            if ok:
                raw_counts[key] += 1
                if not is_art:
                    noart_counts[key] += 1

        owner = independent_owner(elem.get("OwnerUserId"))
        tags_q, fmt_q = independent_parse_tags(elem.get("Tags"))
        tag_format_counts_all[fmt_q] += 1
        if epoch < CUTOFF and not is_art:
            if owner < 0:
                owner_missing_protocol_eligible += 1
            tag_format_counts_protocol[fmt_q] += 1
            if not tags_q:
                empty_tags_protocol += 1
            for tg in tags_q:
                distinct_tags.add(tg)
                tag_incidence_protocol += 1
            if last_qid is not None and qid < last_qid:
                qids_sorted = False
            last_qid = qid
            qids.append(qid)
            ts.append(epoch)
            owners.append(owner)
            weekend.append(1 if wend else 0)
            if wend:
                weekend_count += 1
            else:
                weekday_count += 1
            min_ts = epoch if min_ts is None or epoch < min_ts else min_ts
            max_ts = epoch if max_ts is None or epoch > max_ts else max_ts
            min_qid = qid if min_qid is None or qid < min_qid else min_qid
            max_qid = qid if max_qid is None or qid > max_qid else max_qid
        elem.clear()

    n = len(qids)
    assert noart_counts["q_lt"] == n
    assert weekday_count + weekend_count == n
    meta = {
        "rows_total": rows_total,
        "posttype_counts": {str(k): int(v) for k, v in sorted(posttype_counts.items(), key=lambda kv: str(kv[0]))},
        "question_rows_total": question_rows_total,
        "missing_id_questions": missing_id_questions,
        "missing_creationdate_questions": missing_creationdate_questions,
        "invalid_creationdate_questions": invalid_creationdate_questions,
        "protocol_eligible_question_count": n,
        "weekday_count": weekday_count,
        "weekend_count": weekend_count,
        "owner_missing_protocol_eligible": owner_missing_protocol_eligible,
        "owner_present_protocol_eligible": n - owner_missing_protocol_eligible,
        "distinct_tags_protocol_eligible": len(distinct_tags),
        "tag_incidence_protocol_eligible": tag_incidence_protocol,
        "empty_tags_protocol_eligible": empty_tags_protocol,
        "tag_format_counts_all_questions": dict(sorted(tag_format_counts_all.items())),
        "tag_format_counts_protocol_eligible": dict(sorted(tag_format_counts_protocol.items())),
        "min_epoch": int(min_ts) if min_ts is not None else None,
        "max_epoch": int(max_ts) if max_ts is not None else None,
        "min_epoch_utc": datetime.fromtimestamp(min_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if min_ts is not None else None,
        "max_epoch_utc": datetime.fromtimestamp(max_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if max_ts is not None else None,
        "min_qid": int(min_qid) if min_qid is not None else None,
        "max_qid": int(max_qid) if max_qid is not None else None,
        "qids_sorted_ascending": bool(qids_sorted),
    }
    print(f"[independent] Posts scan done: rows={rows_total} q={question_rows_total} eligible={n} raw={raw_counts} noart={noart_counts} ({time.time() - _EST_SECONDS:.1f}s elapsed)", flush=True)
    return {
        "raw_counts": raw_counts, "noart_counts": noart_counts, "meta": meta,
        "artificial_rows": artificial_rows, "calibration_posts": calibration_posts,
        "tag_format_by_calibration": tag_format_by_calibration,
        "qids": qids, "ts": ts, "owners": owners, "weekend": weekend,
        "elapsed_s": round(time.time() - _EST_SECONDS, 2),
    }


def independent_scan_posts_bodies(path: Path, ids: set[int]) -> dict[int, str]:
    got: dict[int, str] = {}
    for elem in iter_xml_rows(path):
        if elem.get("PostTypeId") != "1":
            elem.clear()
            continue
        raw_id = elem.get("Id")
        try:
            q = int(raw_id) if raw_id is not None else None
        except (TypeError, ValueError):
            q = None
        if q is not None and q in ids:
            got[q] = elem.get("Body") or ""
        elem.clear()
    return got


# ---------------------------------------------------------------------------
# STEP 2 (independent): PostHistory.xml streaming diagnostics + masks
# ---------------------------------------------------------------------------
def independent_scan_history(path: Path, qids: list[int], calibration_ids: tuple[int, int]) -> dict[str, Any]:
    n = len(qids)
    qid_to_idx = {str(int(q)): i for i, q in enumerate(qids)}
    n_type2 = array("I", [0]) * n
    lowest_type2_id = array("q", [-1]) * n
    lowest_type2_text: list[str | None] = [None] * n
    type_mask = [0] * n            # Python-int bitset of type ids present per eligible question
    q_row_count = array("I", [0]) * n
    presence_count: Counter = Counter()

    all_type_counts: Counter = Counter()
    q_type_counts: Counter = Counter()
    rows_total = rows_without_type_id = rows_for_question_postids = type2_rows_for_questions = 0
    t24_all_rows = t24_nonempty_all = t24_len_sum_all = 0
    t24_nonempty_q = t24_q_len_sum = 0
    cal_ids = set(int(x) for x in calibration_ids)
    cal_history: dict[int, list[dict[str, Any]]] = {int(x): [] for x in cal_ids}

    for elem in iter_xml_rows(path):
        rows_total += 1
        t_raw = elem.get("PostHistoryTypeId")
        if t_raw is None:
            rows_without_type_id += 1
            ti = -1
        else:
            try:
                ti = int(t_raw)
            except (TypeError, ValueError):
                ti = -1
        all_type_counts[ti] += 1
        pid_s = elem.get("PostId")
        pid_int: int | None = None
        if pid_s is not None:
            try:
                pid_int = int(pid_s)
            except (TypeError, ValueError):
                pid_int = None
        if pid_int is not None and pid_int in cal_history:
            cal_history[pid_int].append(dict(elem.attrib))

        idx = qid_to_idx.get(pid_s) if pid_s is not None else None
        if idx is None:
            if ti == 24:
                t24_all_rows += 1
                txt = elem.get("Text") or ""
                if txt:
                    t24_nonempty_all += 1
                    t24_len_sum_all += len(txt)
            elem.clear()
            continue

        rows_for_question_postids += 1
        q_row_count[idx] += 1
        q_type_counts[ti] += 1
        if ti >= 0:
            bit = 1 << ti
            old = type_mask[idx]
            if not (old & bit):
                presence_count[ti] += 1
                type_mask[idx] = old | bit
        if ti == 2:
            type2_rows_for_questions += 1
            n_type2[idx] += 1
            hid_raw = elem.get("Id")
            try:
                hid = int(hid_raw) if hid_raw is not None else -1
            except (TypeError, ValueError):
                hid = -1
            text = elem.get("Text") or ""
            if lowest_type2_id[idx] < 0 or (hid >= 0 and hid < lowest_type2_id[idx]):
                lowest_type2_id[idx] = hid
                lowest_type2_text[idx] = text
        elif ti == 24:
            t24_all_rows += 1
            txt = elem.get("Text") or ""
            if txt:
                t24_nonempty_all += 1
                t24_len_sum_all += len(txt)
                t24_nonempty_q += 1
                t24_q_len_sum += len(txt)
        elem.clear()

    mean_q = (t24_q_len_sum / t24_nonempty_q) if t24_nonempty_q > 0 else 0.0
    mean_all = (t24_len_sum_all / t24_nonempty_all) if t24_nonempty_all > 0 else 0.0
    policy_active = bool(t24_nonempty_q > 0 and (t24_q_len_sum / t24_nonempty_q) >= 100)
    type_ids_present = sorted(int(k) for k in presence_count.keys() if k >= 0)
    presence_dict = {str(ti): int(presence_count[ti]) for ti in type_ids_present}

    has2_count = sum(1 for v in n_type2 if v > 0)
    has5_flag = None
    has8_flag = None
    has24_flag = None
    count5 = presence_dict.get("5", 0)
    count8 = presence_dict.get("8", 0)
    count24 = presence_dict.get("24", 0)
    repeated = sum(1 for v in n_type2 if v > 1)
    missing = sum(1 for v in n_type2 if v == 0)

    # Pool masks and route counts (same documented definitions, independent code).
    primary_ids: list[int] = []
    route_ids: list[int] = []
    strict_ids: list[int] = []
    rendered_count = fallback_count = 0
    excl5 = excl8 = primary_excl24 = 0
    for i in range(n):
        mask = type_mask[i]
        has_t2 = n_type2[i] > 0
        m5 = bool((mask >> 5) & 1)
        m8 = bool((mask >> 8) & 1)
        m24 = bool((mask >> 24) & 1)
        q = qids[i]
        if has_t2 and m5:
            excl5 += 1
        if has_t2 and m8:
            excl8 += 1
        if has_t2 and (m5 or m8):
            rendered_count += 1
        elif not has_t2:
            fallback_count += 1
        if has_t2 and not m5 and not m8:
            primary_ids.append(q)
            if not (policy_active and m24):
                route_ids.append(q)
            if n_type2[i] == 1:
                strict_ids.append(q)
            if policy_active and m24:
                primary_excl24 += 1

    body_edit_types = [5, 8] + ([24] if policy_active else [])
    route_counts = {
        "eligible_question_count": n,
        "single_body_revision_primary": len(primary_ids),
        "rendered_edited": rendered_count,
        "fallback_no_type2": fallback_count,
        "route_consistent_single": len(route_ids),
        "strict_type2_only": len(strict_ids),
        "excluded_by_type5": count5,
        "excluded_by_type8": count8,
        "primary_excluded_by_type24_when_policy_active": primary_excl24 if policy_active else 0,
    }
    t24_diag = {
        "all_rows": t24_all_rows,
        "nonempty_rows_all": t24_nonempty_all,
        "text_len_sum_all": t24_len_sum_all,
        "mean_text_len_all": round(mean_all, 3),
        "question_rows_nonempty": t24_nonempty_q,
        "question_text_len_sum": t24_q_len_sum,
        "question_mean_text_len": round(mean_q, 3),
        "policy_active": policy_active,
        "policy_rule": "type24 counted as conservative body-like revision only if question-row nonempty count > 0 and mean text len >= 100",
    }
    meta = {
        "rows_total": rows_total,
        "rows_without_type_id": rows_without_type_id,
        "rows_for_question_postids": rows_for_question_postids,
        "type2_rows_for_questions": type2_rows_for_questions,
        "type_counts_all_rows": {str(k): int(v) for k, v in sorted(all_type_counts.items(), key=lambda kv: kv[0])},
        "type_counts_question_rows": {str(k): int(v) for k, v in sorted(q_type_counts.items(), key=lambda kv: kv[0])},
        "question_type_presence_counts": presence_dict,
        "type24_diagnostics": t24_diag,
        "repeated_type2_count": repeated,
        "missing_type2_count": missing,
        "has2_count": has2_count,
        "has5_count": count5,
        "has8_count": count8,
        "has24_count": count24,
    }
    print(f"[independent] PostHistory scan done: rows={rows_total} rows_for_eligible_q={rows_for_question_postids} type2={type2_rows_for_questions} pools primary={len(primary_ids)} route_consistent={len(route_ids)} strict={len(strict_ids)} ({time.time() - _EST_SECONDS:.1f}s elapsed)", flush=True)
    return {
        "meta": meta, "type24_policy_active": policy_active, "body_edit_types_route_consistent": body_edit_types,
        "route_counts": route_counts, "calibration_history": cal_history,
        "primary_ids": primary_ids, "route_ids": route_ids, "strict_ids": strict_ids,
        "n_type2": n_type2, "lowest_type2_id": lowest_type2_id, "lowest_type2_text": lowest_type2_text,
        "q_row_count": q_row_count, "elapsed_s": round(time.time() - _EST_SECONDS, 2),
    }


# ---------------------------------------------------------------------------
# STEP 3 (independent): calibration pair + audit selection/rendering/comparison
# ---------------------------------------------------------------------------
def independent_markdown_renderer():
    import markdown  # third-party pinned package; NOT a src import

    md = markdown.Markdown(extensions=["fenced_code"], output_format="html")

    def render(text: str | None) -> str:
        md.reset()
        return md.convert(text or "")

    return render, getattr(markdown, "__version__", None)


def independent_history_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    tc: Counter = Counter()
    t2: list[tuple[int, str]] = []
    for r in rows:
        try:
            ti = int(r.get("PostHistoryTypeId", "-1"))
        except (TypeError, ValueError):
            ti = -1
        tc[ti] += 1
        if ti == 2:
            try:
                hid = int(r.get("Id", "-1"))
            except (TypeError, ValueError):
                hid = -1
            t2.append((hid, r.get("Text") or ""))
    t2.sort(key=lambda kv: kv[0])
    present = set(tc.keys())
    return {
        "type_counts": {str(k): int(v) for k, v in sorted(tc.items())},
        "type_ids_present": sorted(tc.keys()),
        "type2_row_count": len(t2), "type2_lowest_id": t2[0][0] if t2 else None,
        "type2_text_lowest": t2[0][1] if t2 else None,
        "has_type2": len(t2) > 0, "has_type5": 5 in present, "has_type8": 8 in present,
        "has_type24": 24 in present,
        "body_revision_types_5_8": sorted(t for t in (5, 8) if t in present),
        "only_type2_body_revision": bool(len(t2) > 0 and 5 not in present and 8 not in present),
        "n_type5_rows": int(tc.get(5, 0)), "n_type8_rows": int(tc.get(8, 0)), "n_type24_rows": int(tc.get(24, 0)),
    }


def independent_evaluate_calibration(qid: int, rec: dict | None, history_rows: list[dict], renderer) -> dict[str, Any]:
    exp = CAL_EXPECTED[qid]
    hist = independent_history_summary(history_rows or [])
    present = rec is not None
    pt1 = bool(present and str(rec.get("PostTypeId")) == "1")
    epoch = rec.get("epoch") if present else None
    utc_date = rec.get("UTC_date") if present else None
    is_wend = rec.get("is_weekend") if present else None
    owner = rec.get("OwnerUserId") if present else None
    tags = list(rec.get("tags") or []) if present else []
    body_html = rec.get("Body_html") or "" if present else ""

    n2 = hist["type2_row_count"]
    has5, has8 = hist["has_type5"], hist["has_type8"]
    only_t2 = hist["only_type2_body_revision"]
    t2_text = hist["type2_text_lowest"] or ""
    if n2 > 0 and only_t2:
        route = "posts_body_html"
        html_used = body_html
    elif n2 > 0 and (has5 or has8):
        route = "rendered_type2_markdown"
        html_used = renderer(t2_text)
    elif n2 == 0:
        route = "fallback_posts_body_html_no_type2"
        html_used = body_html
    else:
        route = "posts_body_html"
        html_used = body_html
    route_selected = bool(
        (n2 > 0 and only_t2 and route == "posts_body_html")
        or (n2 > 0 and (has5 or has8) and route == "rendered_type2_markdown")
        or (n2 == 0 and route == "fallback_posts_body_html_no_type2")
    )
    m = independent_count_html(html_used)
    share_rounded3 = round(float(m["share"]), 3) if m["share"] is not None else None
    protocol_eligible = bool(present and pt1 and epoch is not None and epoch < CUTOFF and qid not in ARTIFICIAL_IDS)
    checks = {
        "present_in_posts": present,
        "post_type_1": pt1,
        "protocol_eligible": protocol_eligible,
        "utc_date_expected": bool(present and utc_date == exp["utc_date"]),
        "weekday_label_expected": bool(present and is_wend is not None and bool(is_wend) == bool(exp["is_weekend"])),
        "owner_expected": bool(present and owner == exp["owner"]),
        "tags_expected": bool(present and set(tags) == set(exp["tags"])),
        "type2_row_present": n2 > 0,
        "only_type2_body_revision": only_t2,
        "route_selected_by_protocol": route_selected,
        "code_block_expected": int(m["code"]) == int(exp["measures"]["code"]),
        "raw_expected": int(m["raw"]) == int(exp["measures"]["raw"]),
        "outside_code_expected": int(m["outside"]) == int(exp["measures"]["outside"]),
        "prose_words_expected": int(m["prose"]) == int(exp["measures"]["prose"]),
        "share_rounded3_expected": share_rounded3 == exp["measures"]["share"],
        "raw_equals_code_plus_outside": int(m["raw"]) == int(m["code"]) + int(m["outside"]),
    }
    failed = [k for k, v in checks.items() if not v]
    question_exact = len(failed) == 0
    deltas = {
        "code": int(m["code"]) - int(exp["measures"]["code"]),
        "raw": int(m["raw"]) - int(exp["measures"]["raw"]),
        "outside": int(m["outside"]) - int(exp["measures"]["outside"]),
        "prose": int(m["prose"]) - int(exp["measures"]["prose"]),
        "share_observed_minus_expected": float(m["share"]) - float(exp["measures"]["share"]) if m["share"] is not None else None,
        "share_rounded3_minus_expected": float(share_rounded3) - float(exp["measures"]["share"]) if share_rounded3 is not None else None,
    }
    observed = {
        "question_id": qid, "present_in_posts": present, "PostTypeId": rec.get("PostTypeId") if present else None,
        "CreationDate": rec.get("CreationDate") if present else None, "epoch": epoch,
        "UTC_date": utc_date,
        "weekday_label": ("weekend" if is_wend else "weekday") if is_wend is not None else None,
        "is_weekend": is_wend,
        "OwnerUserId": owner,
        "tags": tags, "tags_sorted": sorted(tags),
        "tags_raw": rec.get("Tags_raw") if present else None, "tag_format": rec.get("tag_format") if present else None,
        "body_html_chars": len(body_html), "as_posted_route": route,
        "as_posted_measures": {k: m[k] for k in ("raw", "code", "outside", "prose", "share")},
        "as_posted_share_rounded3": share_rounded3, "history": hist,
    }
    return {
        "question_exact": question_exact, "checks": checks, "failed_checks": failed, "route": route,
        "route_selected_by_protocol": route_selected, "observed": observed, "deltas": deltas,
    }


def independent_audit_rows(audit_ids: list[int], posts_bodies: dict[int, str], lowest_text: dict[int, str | None],
                           lowest_id: dict[int, int], n2: dict[int, int], renderer) -> dict[str, Any]:
    import math
    rows: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    reason_counts = {"posts_row_missing": 0, "type2_text_missing": 0, "code_diff": 0, "raw_diff": 0, "prose_diff": 0}
    agg = 0
    for qid in audit_ids:
        key = hashlib.sha256(f"{AUDIT_SEED}:{int(qid)}".encode("ascii")).hexdigest()
        posts_found = qid in posts_bodies
        body_html = posts_bodies.get(qid) if posts_found else None
        text = lowest_text.get(qid)
        text_found = text is not None
        html_m = independent_count_html(body_html or "") if posts_found else {
            "raw": 0, "code": 0, "outside": 0, "prose": 0, "share": None
        }
        md_html = renderer(text or "")
        md_m = independent_count_html(md_html)
        d_code = int(md_m["code"]) - int(html_m["code"])
        d_raw = int(md_m["raw"]) - int(html_m["raw"])
        d_out = int(md_m["outside"]) - int(html_m["outside"])
        d_prose = int(md_m["prose"]) - int(html_m["prose"])
        pdiff = (float(md_m["share"]) - float(html_m["share"])) if (html_m["share"] is not None and md_m["share"] is not None) else None
        reasons: list[str] = []
        if not posts_found:
            reasons.append("posts_row_missing")
            reason_counts["posts_row_missing"] += 1
        if not text_found:
            reasons.append("type2_text_missing")
            reason_counts["type2_text_missing"] += 1
        if abs(d_code) > TOL_CODE:
            reasons.append("code_diff")
            reason_counts["code_diff"] += 1
        if abs(d_raw) > TOL_RAW:
            reasons.append("raw_diff")
            reason_counts["raw_diff"] += 1
        if abs(d_prose) > TOL_PROSE:
            reasons.append("prose_diff")
            reason_counts["prose_diff"] += 1
        agree = bool(posts_found and text_found and abs(d_code) <= TOL_CODE and abs(d_raw) <= TOL_RAW and abs(d_prose) <= TOL_PROSE)
        row = {
            "question_id": int(qid), "sha256_order_key": key,
            "html_raw": int(html_m["raw"]), "html_code": int(html_m["code"]), "html_outside": int(html_m["outside"]),
            "html_prose": int(html_m["prose"]), "html_share": html_m["share"],
            "md_raw": int(md_m["raw"]), "md_code": int(md_m["code"]), "md_outside": int(md_m["outside"]),
            "md_prose": int(md_m["prose"]), "md_share": md_m["share"],
            "diff_code": d_code, "diff_raw": d_raw, "diff_outside": d_out, "diff_prose": d_prose, "diff_share": pdiff,
            "agree": agree, "mismatch_reason": ";".join(reasons) if reasons else "",
            "html_body_chars": len(body_html) if posts_found else 0,
            "type2_text_chars": len(text) if text_found else 0,
            "type2_lowest_id": lowest_id.get(qid), "type2_row_count": n2.get(qid, 0),
        }
        rows.append(row)
        if agree:
            agg += 1
        else:
            mismatches.append(row)
    n_aud = len(rows)
    gate = (n_aud == AUDIT_N and agg >= AUDIT_MIN_AGREE)
    reason_counts["agree"] = agg
    return {
        "audited_count": n_aud, "agree_count": agg, "agree_fraction": (agg / n_aud) if n_aud else None,
        "gate_passed": bool(gate), "audit_ids": list(audit_ids),
        "audit_ids_fingerprint": independent_sample_fingerprint(audit_ids) if audit_ids else independent_sample_fingerprint([]),
        "mismatch_ids": [int(r["question_id"]) for r in mismatches], "mismatch_count": len(mismatches),
        "reason_counts": reason_counts, "rows": rows, "mismatches": mismatches,
    }


def independent_top_n(candidate_ids: list[int], seed: int = AUDIT_SEED, n: int = AUDIT_N) -> dict[str, Any]:
    keyed = [(hashlib.sha256(f"{seed}:{int(cid)}".encode("ascii")).hexdigest(), int(cid)) for cid in candidate_ids]
    keyed.sort(key=lambda kv: (kv[0], kv[1]))
    chosen = keyed[:n]
    ids = [cid for _, cid in chosen]
    return {
        "audit_ids": ids, "audited_count": len(ids), "requested_n": n, "seed": seed,
        "pool_count": len(candidate_ids),
        "pool_fingerprint": independent_sample_fingerprint(candidate_ids) if candidate_ids else independent_sample_fingerprint([]),
        "audit_ids_fingerprint": independent_sample_fingerprint(ids) if ids else independent_sample_fingerprint([]),
        "pool_shortfall": max(0, n - len(ids)),
        "keys": {cid: key for key, cid in chosen},
    }


# ---------------------------------------------------------------------------
# Rule table / sensitivity / gates independent assembly
# ---------------------------------------------------------------------------
def independent_rule_table(raw: dict[str, int], noart: dict[str, int]) -> list[dict[str, Any]]:
    rows = []
    for rule in RULE_ORDER:
        definition, cat_raw, cat_excl = RULE_META[rule]
        r, a = int(raw[rule]), int(noart[rule])
        rows.append({
            "rule_name": rule, "definition": definition, "category": cat_raw,
            "category_excluding_artificial_ids": cat_excl, "protocol_variant": bool(rule == "q_lt"),
            "count_all_rows": r, "count_excluding_artificial_ids": a,
            "delta_vs_408157": r - REPORTED_STRICT, "delta_vs_408150": r - REQUIRED_COUNT,
            "equals_408150": bool(r == REQUIRED_COUNT), "abs_delta_7": bool(abs(r - REPORTED_STRICT) == 7),
            "delta_excl_vs_408157": a - REPORTED_STRICT, "delta_excl_vs_408150": a - REQUIRED_COUNT,
            "equals_408150_excluding_artificial": bool(a == REQUIRED_COUNT),
            "abs_delta_7_excluding_artificial": bool(abs(a - REPORTED_STRICT) == 7),
        })
    return rows


def independent_rule_sensitivity(raw: dict[str, int], noart: dict[str, int], artificial_rows: list[dict]) -> dict[str, Any]:
    matches_408150: list[dict[str, Any]] = []
    abs_delta_7: list[dict[str, Any]] = []
    for rule in RULE_ORDER:
        definition, cat_raw, cat_excl = RULE_META[rule]
        for variant, count, category in (
            ("with_artificial_ids", int(raw[rule]), cat_raw),
            ("excluding_artificial_ids", int(noart[rule]), cat_excl),
        ):
            item = {"rule": rule, "variant": variant, "count": count, "category": category}
            if count == REQUIRED_COUNT:
                matches_408150.append(item)
            if abs(count - REPORTED_STRICT) == 7:
                abs_delta_7.append(item)
    protocol_eligible = int(noart["q_lt"])
    strict_raw = int(raw["q_lt"])
    nonprotocol_matches = [m for m in matches_408150 if m["category"] != "protocol"]
    calendar_matches = [m for m in matches_408150 if "calendar_day" in m["category"]]
    protocol_matches = [m for m in matches_408150 if m["category"] == "protocol"]
    art_q_before = sum(1 for r in artificial_rows if str(r.get("PostTypeId")) == "1" and r.get("epoch") is not None and int(r["epoch"]) < CUTOFF)
    art_q_all = sum(1 for r in artificial_rows if str(r.get("PostTypeId")) == "1")
    return {
        "target_counts": {"required_408150": REQUIRED_COUNT, "reported_strict_408157": REPORTED_STRICT},
        "protocol_eligible_count": protocol_eligible, "strict_raw_count": strict_raw,
        "strict_raw_equals_reported_408157": bool(strict_raw == REPORTED_STRICT),
        "strict_raw_delta_vs_reported_408157": strict_raw - REPORTED_STRICT,
        "protocol_eligible_delta_vs_reported_408157": protocol_eligible - REPORTED_STRICT,
        "protocol_eligible_delta_vs_required_408150": protocol_eligible - REQUIRED_COUNT,
        "protocol_count_gate_pass": bool(protocol_eligible == REQUIRED_COUNT),
        "matches_408150": matches_408150, "protocol_variant_matches_408150": bool(protocol_matches),
        "nonprotocol_variants_matching_408150": nonprotocol_matches,
        "calendar_day_variants_matching_408150": calendar_matches,
        "any_rule_variant_matches_408150": bool(matches_408150),
        "any_nonprotocol_rule_variant_matches_408150": bool(nonprotocol_matches),
        "abs_delta_7_from_408157": abs_delta_7, "any_variant_abs_delta_7": bool(abs_delta_7),
        "artificial_rows_in_posts": len(artificial_rows),
        "artificial_question_rows_all_types": art_q_all,
        "artificial_question_rows_before_cutoff": art_q_before,
        "artificial_rows": artificial_rows,
        "notes": ("Protocol count is q_lt excluding artificial Ids (q_lt excluding_artificial_ids variant). "
                  "Calendar-day and inclusive/exact-epoch variants are supplementary nonprotocol diagnostics "
                  "and cannot pass the protocol count gate."),
    }


def independent_gates(provenance_verified: bool, calibration_exact: bool, audit_pass: bool, protocol_eligible: int,
                      strict_raw: int, sens: dict[str, Any]) -> dict[str, Any]:
    measurement_route_pass = bool(provenance_verified and calibration_exact and audit_pass)
    protocol_count_gate_pass = bool(protocol_eligible == REQUIRED_COUNT)
    conjunction = bool(provenance_verified and calibration_exact and audit_pass and protocol_count_gate_pass)
    failures: list[str] = []
    if not provenance_verified:
        failures.append("provenance_verified")
    if not calibration_exact:
        failures.append("calibration_exact")
    if not audit_pass:
        failures.append("parser_audit_gate")
    if not protocol_count_gate_pass:
        failures.append("protocol_count_gate")
    if not provenance_verified:
        outcome, basis = "provenance_failure_cannot_tell", "provenance_verified_failed"
    elif not calibration_exact or not audit_pass:
        outcome, basis = "measurement_route_failure_cannot_tell", "measurement_route_gate_failed"
    elif protocol_count_gate_pass:
        outcome = "measurement_route_pass_protocol_count_gate_pass"
        basis = "protocol_conjunction_true_gate_inputs_pass_contrast_not_run"
    elif protocol_eligible not in (REPORTED_STRICT, REQUIRED_COUNT):
        outcome, basis = "measurement_route_pass_protocol_count_gate_fail_actual_count_deviation", "protocol_count_gate_failed_protocol_eligible_deviation"
    elif sens["any_nonprotocol_rule_variant_matches_408150"]:
        outcome = "measurement_route_pass_protocol_count_gate_fail_nonprotocol_rule_variant_matches_408150"
        basis = "protocol_count_gate_failed_nonprotocol_variant_matches_408150"
    elif protocol_eligible == REPORTED_STRICT:
        outcome, basis = "measurement_route_pass_protocol_count_gate_fail_count_408157_unexplained", "protocol_count_gate_failed_count_408157_unexplained"
    else:
        outcome, basis = "measurement_route_pass_protocol_count_gate_fail_actual_count_deviation", "protocol_count_gate_failed_protocol_eligible_deviation"
    return {
        "provenance_verified": bool(provenance_verified), "calibration_exact": bool(calibration_exact),
        "audit_pass": bool(audit_pass), "measurement_route_pass": bool(measurement_route_pass),
        "protocol_count_gate_pass": bool(protocol_count_gate_pass), "protocol_conjunction": bool(conjunction),
        "gate_failures": failures, "formal_protocol_verdict": "cannot_tell", "formal_verdict": "cannot_tell",
        "verdict_basis": basis, "outcome": outcome,
        "protocol_eligible_count": int(protocol_eligible), "strict_observed_count": int(strict_raw),
        "reported_strict_count": REPORTED_STRICT, "required_protocol_count": REQUIRED_COUNT,
        "audit_audited_count": None, "audit_agree_count": None,  # filled by caller
    }


# ---------------------------------------------------------------------------
# Comparison harness
# ---------------------------------------------------------------------------
def _first_difference(a: Any, b: Any) -> str:
    if type(a) is not type(b):
        return f"type {type(a).__name__} != {type(b).__name__}"
    if isinstance(a, dict):
        ka, kb = set(a), set(b)
        if ka != kb:
            return f"keys differ: only_independent={sorted(map(str, ka - kb))[:5]} only_reported={sorted(map(str, kb - ka))[:5]}"
        for k in sorted(a, key=lambda x: str(x)):
            if a[k] != b[k]:
                return f"key {k}: {a[k]!r} != {b[k]!r}"
        return "dict values equal"
    if isinstance(a, list):
        if len(a) != len(b):
            return f"len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return f"index {i}: {str(x)[:220]!r} != {str(y)[:220]!r}"
        return "list values equal"
    return f"{str(a)[:220]!r} != {str(b)[:220]!r}"


def _json_finite(obj: Any) -> bool:
    if isinstance(obj, float):
        return math.isfinite(obj)
    if isinstance(obj, dict):
        return all(_json_finite(v) for v in obj.values())
    if isinstance(obj, list):
        return all(_json_finite(v) for v in obj)
    return True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Independent re-derivation check of the Ask Ubuntu release artifact")
    ap.add_argument("--posts", default=str(root / "data" / "extracted" / "Posts.xml"))
    ap.add_argument("--history", default=str(root / "data" / "extracted" / "PostHistory.xml"))
    ap.add_argument("--full-output", default=str(root / "full_method_out.json"))
    ap.add_argument("--audit-json", default=str(root / "results" / "parser_audit.json"))
    ap.add_argument("--out", default=str(root / "results" / "independent_check.json"))
    args = ap.parse_args()
    t_start = time.time()

    posts_path = Path(args.posts)
    hist_path = Path(args.history)
    full_path = Path(args.full_output)
    audit_json_path = Path(args.audit_json)
    out_path = Path(args.out)

    inputs_info: dict[str, Any] = {}
    for label, p in (("Posts.xml", posts_path), ("PostHistory.xml", hist_path)):
        if p.is_file():
            st = p.stat()
            sha = independent_sha256_file(p)
            inputs_info[label] = {
                "path": str(p.relative_to(root)) if p.is_relative_to(root) else str(p),
                "size_bytes": st.st_size, "sha256": sha,
                "sha256_computation_method": "hashlib.sha256 over 4 MiB chunks",
                "storage_mode": "single_xml_file",
            }
        elif independent_xml_present(p):
            inputs_info[label] = independent_split_input_info(p, label, root)
        else:
            raise FileNotFoundError(f"missing extracted member {label}: {p}")
        ii = inputs_info[label]
        print(f"[independent] {label}: size={ii['size_bytes']} sha256={ii['sha256']} "
              f"storage={ii.get('storage_mode')} parts={ii.get('parts_count','1')} "
              f"({time.time() - t_start:.1f}s hash+io)", flush=True)

    full_obj = json.loads(full_path.read_text(encoding="utf-8"))
    m = full_obj["metadata"]
    audit_json_obj = json.loads(audit_json_path.read_text(encoding="utf-8"))
    script_bytes = Path(__file__).read_bytes()
    method_output_sha = independent_sha256_file(full_path)

    # Independent raw scans.
    posts_res = independent_scan_posts(posts_path, CALIBRATION_IDS)
    hist_res = independent_scan_history(hist_path, posts_res["qids"], CALIBRATION_IDS)
    renderer, markdown_version = independent_markdown_renderer()

    # Calibration re-derivation (renderer resets per call; actual route is posts_body_html for both).
    calib_indep: dict[str, Any] = {}
    for qid in CALIBRATION_IDS:
        rec = posts_res["calibration_posts"].get(qid)
        rows = hist_res["calibration_history"].get(qid, [])
        calib_indep[str(qid)] = independent_evaluate_calibration(qid, rec, rows, renderer)
    calibration_exact = all(calib_indep[str(q)]["question_exact"] for q in CALIBRATION_IDS)
    cal_failed_questions = [q for q in CALIBRATION_IDS if not calib_indep[str(q)]["question_exact"]]
    print(f"[independent] calibration: exact={calibration_exact} failed={cal_failed_questions} "
          f"1509657={calib_indep['1509657']['observed']['as_posted_measures']} "
          f"1509701={calib_indep['1509701']['observed']['as_posted_measures']}", flush=True)

    # Candidate pools, SHA selection, union targeted Posts bodies, audit rows for primary+sensitivity.
    pools_indep: dict[str, dict[str, Any]] = {}
    for name, ids_list in (("primary", hist_res["primary_ids"]),
                           ("route_consistent_single", hist_res["route_ids"]),
                           ("strict_type2_only", hist_res["strict_ids"])):
        top = independent_top_n(ids_list, AUDIT_SEED, AUDIT_N)
        pools_indep[name] = {
            "pool_count": len(ids_list),
            "pool_fingerprint": top["pool_fingerprint"],
            "audit_ids": top["audit_ids"],
            "audit_ids_fingerprint": top["audit_ids_fingerprint"],
            "audited_count": top["audited_count"],
            "requested_n": AUDIT_N, "seed": AUDIT_SEED, "pool_shortfall": top["pool_shortfall"],
        }
    union_ids = sorted({i for v in pools_indep.values() for i in v["audit_ids"]})
    qidx = {int(q): i for i, q in enumerate(posts_res["qids"])}
    bodies = independent_scan_posts_bodies(posts_path, set(union_ids))
    targeted_posts_missing = [i for i in union_ids if i not in bodies]
    targeted_hist_rows = sum(int(hist_res["q_row_count"][qidx[i]]) for i in union_ids if i in qidx)
    print(f"[independent] targeted Posts bodies: found={len(bodies)}/{len(union_ids)} missing={targeted_posts_missing} "
          f"targeted PostHistory rows (from lean state q_row_count)={targeted_hist_rows} ({time.time() - t_start:.1f}s)", flush=True)

    low_text_by_id = {int(q): (hist_res["lowest_type2_text"][qidx[int(q)]] if int(q) in qidx else None) for q in union_ids}
    low_id_by_id = {int(q): int(hist_res["lowest_type2_id"][qidx[int(q)]]) if int(q) in qidx else None for q in union_ids}
    n2_by_id = {int(q): int(hist_res["n_type2"][qidx[int(q)]]) if int(q) in qidx else 0 for q in union_ids}

    audit_indep: dict[str, Any] = {}
    for name, pool in pools_indep.items():
        comp = independent_audit_rows(pool["audit_ids"], bodies, low_text_by_id, low_id_by_id, n2_by_id, renderer)
        audit_indep[name] = comp
        print(f"[independent] audit {name}: audited={comp['audited_count']} agree={comp['agree_count']} gate={comp['gate_passed']} "
              f"mismatches={comp['mismatch_ids']} reasons={comp['reason_counts']} ({time.time() - t_start:.1f}s)", flush=True)

    audit_primary_indep = audit_indep["primary"]
    audit_pass = bool(audit_primary_indep["gate_passed"])

    # Rule table, sensitivity, gates and outcome.
    table_indep = independent_rule_table(posts_res["raw_counts"], posts_res["noart_counts"])
    sens_indep = independent_rule_sensitivity(posts_res["raw_counts"], posts_res["noart_counts"], posts_res["artificial_rows"])
    gates_indep = independent_gates(
        provenance_verified=False, calibration_exact=calibration_exact, audit_pass=audit_pass,
        protocol_eligible=int(posts_res["noart_counts"]["q_lt"]), strict_raw=int(posts_res["raw_counts"]["q_lt"]),
        sens=sens_indep,
    )
    gates_indep["audit_audited_count"] = int(audit_primary_indep["audited_count"])
    gates_indep["audit_agree_count"] = int(audit_primary_indep["agree_count"])
    gates_indep["audit_min_agree"] = AUDIT_MIN_AGREE
    gates_indep["audit_n_required"] = AUDIT_N
    gates_indep["calibration_failed_question_ids"] = cal_failed_questions

    # Independent provenance verification from the side result records, rehashed extracted files,
    # and cleanup evidence on disk. The recomputed check map uses exactly the production key names
    # and meanings so it can be compared field for field without translation.
    prov = m.get("provenance") or {}
    ident_full = prov.get("archive_identity") or {}
    dl_full = prov.get("archive_download_record") or {}
    ext_full = prov.get("extraction_record") or {}
    ident = json.loads((root / "results" / "archive_identity.json").read_text(encoding="utf-8"))
    dl = json.loads((root / "results" / "archive_download_record.json").read_text(encoding="utf-8"))
    ext_side = json.loads((root / "results" / "extracted_members.json").read_text(encoding="utf-8"))
    extracted = ext_side.get("extracted") or {}
    cleanup = ext_side.get("cleanup") or {}
    parts_dir = root / "scratch" / "download" / "parts"
    posts_ind = extracted.get("Posts.xml") or {}
    hist_ind = extracted.get("PostHistory.xml") or {}
    indep_prov_checks = {
        "metadata_retrieved": bool(ident.get("metadata_ok")),
        "metadata_size_equals_pinned": ident.get("size") == PINNED_ARCHIVE_SIZE,
        "metadata_sha1_equals_pinned": str(ident.get("sha1") or "").lower() == PINNED_ARCHIVE_SHA1.lower(),
        "metadata_mtime_equals_pinned": str(ident.get("mtime")) == str(PINNED_ARCHIVE_MTIME),
        "download_ok": bool(dl.get("download_ok")),
        "download_size_equals_pinned": dl.get("size_matches_expected") is True,
        "download_sha1_equals_pinned": dl.get("sha1_matches_expected") is True,
        "download_sha256_recorded": bool(dl.get("downloaded_sha256")),
        "extraction_ok": bool(ext_side.get("extract_ok")),
        "posts_member_extracted": "Posts.xml" in extracted,
        "posthistory_member_extracted": "PostHistory.xml" in extracted,
        "extracted_sizes_match_listing": bool(ext_side.get("sizes_match_listing")),
        "posts_sha256_recorded": bool(posts_ind.get("sha256")),
        "posthistory_sha256_recorded": bool(hist_ind.get("sha256")),
        "extracted_posts_file_exists": bool(independent_xml_present(posts_path) and posts_ind.get("size") == inputs_info["Posts.xml"]["size_bytes"]),
        "extracted_posthistory_file_exists": bool(independent_xml_present(hist_path) and hist_ind.get("size") == inputs_info["PostHistory.xml"]["size_bytes"]),
        "archive_deleted_after_extraction_verification": bool(cleanup.get("archive_deleted_after_verification")),
        "download_parts_deleted": bool(int(cleanup.get("download_parts_deleted") or 0) > 0 or not parts_dir.exists()),
    }
    # Independent rehash evidence is kept beside the policy checks (not translated into production keys).
    indep_rehash_evidence = {
        "input_sha256_Posts": inputs_info["Posts.xml"]["sha256"],
        "recorded_sha256_Posts": posts_ind.get("sha256"),
        "input_sha256_PostHistory": inputs_info["PostHistory.xml"]["sha256"],
        "recorded_sha256_PostHistory": hist_ind.get("sha256"),
        "inputs_sha256_match_recorded": (
            inputs_info["Posts.xml"]["sha256"] == posts_ind.get("sha256")
            and inputs_info["PostHistory.xml"]["sha256"] == hist_ind.get("sha256")
        ),
        "input_size_Posts": inputs_info["Posts.xml"]["size_bytes"],
        "recorded_size_Posts": posts_ind.get("size"),
        "input_size_PostHistory": inputs_info["PostHistory.xml"]["size_bytes"],
        "recorded_size_PostHistory": hist_ind.get("size"),
        "inputs_size_match_recorded": (
            inputs_info["Posts.xml"]["size_bytes"] == posts_ind.get("size")
            and inputs_info["PostHistory.xml"]["size_bytes"] == hist_ind.get("size")
        ),
        "archive_bytes_recorded": dl.get("size"),
        "archive_sha1_recorded": dl.get("downloaded_sha1"),
        "archive_sha256_recorded": dl.get("downloaded_sha256"),
        "archive_identity_size": ident.get("size"),
        "archive_identity_sha1": ident.get("sha1"),
        "archive_identity_mtime": ident.get("mtime"),
        "full_provenance_archive_identity_equals_side_file": ident_full == ident,
        "full_provenance_archive_download_record_equals_side_file": dl_full == dl,
        "full_provenance_extraction_record_subset_equals_side_file": {
            k: ext_full.get(k) for k in sorted(ext_full)
        } == {k: ext_side.get(k) for k in sorted(ext_full)},
    }
    provenance_independent = bool(all(indep_prov_checks.values()))
    # Re-assemble gates using the independently re-derived provenance result.
    gates_indep = independent_gates(
        provenance_verified=provenance_independent, calibration_exact=calibration_exact, audit_pass=audit_pass,
        protocol_eligible=int(posts_res["noart_counts"]["q_lt"]), strict_raw=int(posts_res["raw_counts"]["q_lt"]),
        sens=sens_indep,
    )
    gates_indep["audit_audited_count"] = int(audit_primary_indep["audited_count"])
    gates_indep["audit_agree_count"] = int(audit_primary_indep["agree_count"])
    gates_indep["audit_min_agree"] = AUDIT_MIN_AGREE
    gates_indep["audit_n_required"] = AUDIT_N
    gates_indep["calibration_failed_question_ids"] = cal_failed_questions

    # ------------------------------------------------------------------
    # Comparisons against reported output
    # ------------------------------------------------------------------
    comparisons: list[dict[str, Any]] = []
    discrepancies: list[dict[str, Any]] = []

    def compare(name: str, indep_val: Any, reported_val: Any) -> bool:
        match = indep_val == reported_val
        item: dict[str, Any] = {"name": name, "match": bool(match)}
        if not match:
            detail = _first_difference(indep_val, reported_val)
            item["detail"] = detail
            discrepancies.append({"name": name, "detail": detail, "independent": indep_val, "reported": reported_val})
        comparisons.append(item)
        return match

    # Input/extraction hash integrity.
    compare("input_sha256_Posts_matches_recorded", inputs_info["Posts.xml"]["sha256"], (extracted.get("Posts.xml") or {}).get("sha256"))
    compare("input_sha256_PostHistory_matches_recorded", inputs_info["PostHistory.xml"]["sha256"], (extracted.get("PostHistory.xml") or {}).get("sha256"))
    compare("input_size_Posts_matches_recorded", inputs_info["Posts.xml"]["size_bytes"], (extracted.get("Posts.xml") or {}).get("size"))
    compare("input_size_PostHistory_matches_recorded", inputs_info["PostHistory.xml"]["size_bytes"], (extracted.get("PostHistory.xml") or {}).get("size"))

    # Count rules.
    compare("raw_rule_counts", posts_res["raw_counts"], m["count_rules"]["raw_counts"])
    compare("artificial_excluded_rule_counts", posts_res["noart_counts"], m["count_rules"]["noart_counts"])
    compare("rule_table_all_8_rows_and_derived_flags", table_indep, m["count_rules"]["rule_table"])
    data_keys_to_compare = [
        "rows_total", "posttype_counts", "question_rows_total", "missing_id_questions",
        "missing_creationdate_questions", "invalid_creationdate_questions", "protocol_eligible_question_count",
        "weekday_count", "weekend_count", "owner_missing_protocol_eligible", "owner_present_protocol_eligible",
        "distinct_tags_protocol_eligible", "tag_incidence_protocol_eligible", "empty_tags_protocol_eligible",
        "tag_format_counts_all_questions", "tag_format_counts_protocol_eligible", "min_epoch", "max_epoch",
        "min_epoch_utc", "max_epoch_utc", "min_qid", "max_qid", "qids_sorted_ascending",
    ]
    data_indep = {k: posts_res["meta"][k] for k in data_keys_to_compare}
    data_reported = {k: m["data"].get(k) for k in data_keys_to_compare}
    compare("posts_scan_meta_selected_fields", data_indep, data_reported)
    compare("data_protocol_eligible_count", posts_res["noart_counts"]["q_lt"], m["data"]["protocol_eligible_count"])
    compare("data_raw_strict_count", posts_res["raw_counts"]["q_lt"], m["data"]["raw_strict_count"])
    compare("artificial_rows_exact", posts_res["artificial_rows"], m["count_rules"]["artificial_rows"])
    compare("artificial_rows_count", len(posts_res["artificial_rows"]), m["data"]["artificial_rows_count"])
    compare("eligible_weekday_count", posts_res["meta"]["weekday_count"], m["data"]["eligible_weekday_count"])
    compare("eligible_weekend_count", posts_res["meta"]["weekend_count"], m["data"]["eligible_weekend_count"])
    # JSON object keys are strings after serialization; compare both sides with stringified keys.
    compare("tag_format_by_calibration",
            {str(k): v for k, v in posts_res["tag_format_by_calibration"].items()},
            {str(k): v for k, v in m["count_rules"]["tag_format_by_calibration"].items()})

    # PostHistory diagnostics.
    ph_indep_fields = {
        "rows_total": hist_res["meta"]["rows_total"], "rows_without_type_id": hist_res["meta"]["rows_without_type_id"],
        "rows_for_question_postids": hist_res["meta"]["rows_for_question_postids"],
        "type2_rows_for_questions": hist_res["meta"]["type2_rows_for_questions"],
        "type_counts_all_rows": hist_res["meta"]["type_counts_all_rows"],
        "type_counts_question_rows": hist_res["meta"]["type_counts_question_rows"],
        "question_type_presence_counts": hist_res["meta"]["question_type_presence_counts"],
        "has2_count": hist_res["meta"]["has2_count"], "has5_count": hist_res["meta"]["has5_count"],
        "has8_count": hist_res["meta"]["has8_count"], "has24_count": hist_res["meta"]["has24_count"],
        "repeated_type2_count": hist_res["meta"]["repeated_type2_count"],
        "missing_type2_count": hist_res["meta"]["missing_type2_count"],
        "type24_diagnostics": hist_res["meta"]["type24_diagnostics"],
        "type24_policy_active": hist_res["type24_policy_active"],
        "body_edit_types_route_consistent": hist_res["body_edit_types_route_consistent"],
        "route_counts": hist_res["route_counts"],
        "eligible_question_count": len(posts_res["qids"]),
    }
    ph_reported = m["posthistory_diagnostics"]
    compare("posthistory_rows_total", ph_indep_fields["rows_total"], ph_reported["rows_total"])
    compare("posthistory_rows_without_type_id", ph_indep_fields["rows_without_type_id"], ph_reported["rows_without_type_id"])
    compare("posthistory_rows_for_question_postids", ph_indep_fields["rows_for_question_postids"], ph_reported["rows_for_question_postids"])
    compare("posthistory_type2_rows_for_questions", ph_indep_fields["type2_rows_for_questions"], ph_reported["type2_rows_for_questions"])
    compare("posthistory_type_counts_all_rows", ph_indep_fields["type_counts_all_rows"], ph_reported["type_counts_all_rows"])
    compare("posthistory_type_counts_question_rows", ph_indep_fields["type_counts_question_rows"], ph_reported["type_counts_question_rows"])
    compare("posthistory_question_type_presence_counts", ph_indep_fields["question_type_presence_counts"], ph_reported["question_type_presence_counts"])
    compare("posthistory_has2_has5_has8_has24_counts", [hist_res["meta"][k] for k in ("has2_count", "has5_count", "has8_count", "has24_count")],
            [ph_reported.get(k) for k in ("has2_count", "has5_count", "has8_count", "has24_count")])
    compare("posthistory_repeated_type2_count", hist_res["meta"]["repeated_type2_count"], ph_reported["repeated_type2_count"])
    compare("posthistory_missing_type2_count", hist_res["meta"]["missing_type2_count"], ph_reported["missing_type2_count"])
    compare("posthistory_type24_diagnostics", hist_res["meta"]["type24_diagnostics"], ph_reported["type24_diagnostics"])
    compare("posthistory_type24_policy_active", hist_res["type24_policy_active"], ph_reported["type24_policy_active"])
    compare("posthistory_body_edit_types", hist_res["body_edit_types_route_consistent"], ph_reported["body_edit_types_route_consistent"])
    compare("posthistory_route_counts", hist_res["route_counts"], ph_reported["route_counts"])
    compare("posthistory_eligible_question_count", len(posts_res["qids"]), ph_reported["eligible_question_count"])

    # PostHistory scan_meta selected numeric fields.
    scan_meta_indep = {k: hist_res["meta"][k] for k in (
        "rows_total", "rows_without_type_id", "rows_for_question_postids", "type2_rows_for_questions",
        "type_counts_all_rows", "type_counts_question_rows", "question_type_presence_counts",
        "has2_count", "has5_count", "has8_count", "has24_count", "repeated_type2_count", "missing_type2_count",
    )}
    scan_meta_rep = {k: ph_reported["scan_meta"].get(k) for k in scan_meta_indep}
    compare("posthistory_scan_meta_selected_fields", scan_meta_indep, scan_meta_rep)

    # Calibration pair.
    cal_rep = m["calibration"]
    cal_reported_obs: dict[str, Any] = {}
    cal_indep_obs: dict[str, Any] = {}
    for qid in CALIBRATION_IDS:
        key = str(qid)
        ind = calib_indep[key]
        rep = cal_rep["per_question"][key]
        ind_obs = {
            "question_id": ind["observed"]["question_id"],
            "OwnerUserId": ind["observed"]["OwnerUserId"],
            "UTC_date": ind["observed"]["UTC_date"],
            "weekday_label": ind["observed"]["weekday_label"],
            "is_weekend": ind["observed"]["is_weekend"],
            "tags": ind["observed"]["tags"],
            "tags_sorted": ind["observed"]["tags_sorted"],
            "tags_raw": ind["observed"]["tags_raw"],
            "tag_format": ind["observed"]["tag_format"],
            "as_posted_route": ind["observed"]["as_posted_route"],
            "as_posted_measures": ind["observed"]["as_posted_measures"],
            "as_posted_share_rounded3": ind["observed"]["as_posted_share_rounded3"],
            "history": {
                k: ind["observed"]["history"][k] for k in (
                    "type_counts", "type_ids_present", "type2_row_count", "type2_lowest_id",
                    "type2_text_lowest", "has_type2", "has_type5", "has_type8", "has_type24",
                    "body_revision_types_5_8", "only_type2_body_revision", "n_type5_rows", "n_type8_rows", "n_type24_rows",
                )
            },
        }
        rep_obs = rep.get("observed") or {}
        rep_obs_selected = {
            "question_id": rep_obs.get("question_id"), "OwnerUserId": rep_obs.get("OwnerUserId"),
            "UTC_date": rep_obs.get("UTC_date"), "weekday_label": rep_obs.get("weekday_label"),
            "is_weekend": rep_obs.get("is_weekend"), "tags": rep_obs.get("tags"),
            "tags_sorted": rep_obs.get("tags_sorted"), "tags_raw": rep_obs.get("tags_raw"),
            "tag_format": rep_obs.get("tag_format"), "as_posted_route": rep_obs.get("as_posted_route"),
            "as_posted_measures": rep_obs.get("as_posted_measures"),
            "as_posted_share_rounded3": rep_obs.get("as_posted_share_rounded3"),
            "history": {k: (rep_obs.get("history") or {}).get(k) for k in ind_obs["history"]},
        }
        compare(f"calibration_{key}_observed_selected_fields", ind_obs, rep_obs_selected)
        compare(f"calibration_{key}_checks_16", ind["checks"], rep.get("checks"))
        compare(f"calibration_{key}_failed_checks", ind["failed_checks"], rep.get("failed_checks"))
        compare(f"calibration_{key}_question_exact", ind["question_exact"], rep.get("question_exact"))
        compare(f"calibration_{key}_route", ind["route"], rep.get("route"))
        compare(f"calibration_{key}_route_selected_by_protocol", ind["route_selected_by_protocol"], rep.get("route_selected_by_protocol"))
        compare(f"calibration_{key}_deltas", ind["deltas"], rep.get("deltas"))
        # Reported per-question top-level route/observed route alias.
        compare(f"calibration_{key}_reported_route_field", ind["route"], rep.get("route"))
    compare("calibration_exact", calibration_exact, cal_rep["calibration_exact"])
    compare("calibration_failed_question_ids", cal_failed_questions, cal_rep["failed_question_ids"])
    compare("calibration_failed_checks_map", {str(q): calib_indep[str(q)]["failed_checks"] for q in CALIBRATION_IDS}, cal_rep["failed_checks"])

    # Parser audit pools + samples.
    ind_pool_counts = {name: pools_indep[name]["pool_count"] for name in pools_indep}
    ind_pool_fps = {name: pools_indep[name]["pool_fingerprint"] for name in pools_indep}
    compare("audit_mask_pool_counts", ind_pool_counts, m["parser_audit"]["mask_pool_counts"])
    compare("audit_mask_pool_fingerprints", ind_pool_fps, m["parser_audit"]["mask_pool_fingerprints"])
    compare("audit_primary_pool_count", pools_indep["primary"]["pool_count"], m["parser_audit"]["pool_count"])
    compare("audit_primary_pool_fingerprint", pools_indep["primary"]["pool_fingerprint"], m["parser_audit"]["pool_fingerprint"])
    compare("audit_primary_audit_ids_generated", audit_primary_indep["audit_ids"], m["parser_audit"]["audit_ids_generated"])
    compare("audit_primary_audit_ids", audit_primary_indep["audit_ids"], m["parser_audit"]["audit_ids"])
    compare("audit_primary_audit_ids_fingerprint", pools_indep["primary"]["audit_ids_fingerprint"], m["parser_audit"]["audit_ids_fingerprint"])
    compare("audit_primary_audited_count", audit_primary_indep["audited_count"], m["parser_audit"]["audited_count"])
    compare("audit_primary_agree_count", audit_primary_indep["agree_count"], m["parser_audit"]["agree_count"])
    compare("audit_primary_agree_fraction", audit_primary_indep["agree_fraction"], m["parser_audit"]["agree_fraction"])
    compare("audit_primary_gate_passed", audit_primary_indep["gate_passed"], m["parser_audit"]["audit_gate_passed"])
    compare("audit_primary_mismatch_ids", audit_primary_indep["mismatch_ids"], m["parser_audit"]["mismatch_ids"])
    compare("audit_primary_mismatch_count", audit_primary_indep["mismatch_count"], m["parser_audit"]["mismatch_count"])
    compare("audit_primary_reason_counts", audit_primary_indep["reason_counts"], m["parser_audit"]["reason_counts"])
    compare("audit_min_agree_required", AUDIT_MIN_AGREE, m["parser_audit"]["min_agree_required"])
    compare("audit_n_requested", AUDIT_N, m["parser_audit"]["audit_n_requested"])
    compare("audit_order_rule", "ascending (sha256('<seed>:<question Id>').hexdigest(), question Id); first requested_n ids; fold k=1",
            m["parser_audit"]["audit_order_rule"])
    compare("audit_convention", CONVENTION, m["parser_audit"]["convention"])
    compare("audit_seed", AUDIT_SEED, m["parser_audit"]["seed"])
    compare("audit_tolerances", {"code_block_chars": TOL_CODE, "raw_chars": TOL_RAW, "prose_words": TOL_PROSE},
            m["parser_audit"]["tolerances"])
    compare("audit_union_audit_ids_count", len(union_ids), m["parser_audit"]["union_audit_ids_count"])
    compare("audit_targeted_posts_rows_found", len(bodies), m["parser_audit"]["union_posts_rows_found"])
    compare("audit_targeted_posts_rows_found_evidence", len(bodies), audit_json_obj.get("targeted_posts_rows_found"))
    compare("audit_targeted_posthistory_rows_returned", targeted_hist_rows, m["parser_audit"]["union_posthistory_rows_returned"])
    compare("audit_targeted_posthistory_rows_returned_evidence", targeted_hist_rows, audit_json_obj.get("targeted_posthistory_rows_returned"))

    # Full audit row-level comparison against referenced evidence JSON.
    rep_rows = audit_json_obj.get("primary", {}).get("rows", [])
    compare("audit_evidence_primary_row_count", len(audit_indep["primary"]["rows"]), len(rep_rows))
    rep_by_q = {int(r["question_id"]): r for r in rep_rows}
    row_field_keys = [
        "question_id", "sha256_order_key", "html_raw", "html_code", "html_outside", "html_prose", "html_share",
        "md_raw", "md_code", "md_outside", "md_prose", "md_share", "diff_code", "diff_raw", "diff_outside",
        "diff_prose", "diff_share", "agree", "mismatch_reason", "html_body_chars", "type2_text_chars",
        "type2_lowest_id", "type2_row_count",
    ]
    row_level_matches = 0
    row_level_diffs: list[dict[str, Any]] = []
    for row in audit_indep["primary"]["rows"]:
        rr = rep_by_q.get(int(row["question_id"]))
        if rr is None:
            row_level_diffs.append({"question_id": row["question_id"], "detail": "reported row missing"})
            continue
        bad = {k: (row[k], rr.get(k)) for k in row_field_keys if row[k] != rr.get(k)}
        if bad:
            row_level_diffs.append({"question_id": row["question_id"], "fields": bad})
        else:
            row_level_matches += 1
    compare("audit_evidence_row_level_fields_match_count", row_level_matches, len(audit_indep["primary"]["rows"]))
    compare("audit_evidence_row_level_all_match", not row_level_diffs, True)
    if row_level_diffs:
        discrepancies.append({"name": "audit_row_level_fields", "detail": row_level_diffs[:10], "independent": "see rows", "reported": "see parser_audit.json"})

    # Sensitivity samples.
    sens_rep = m["parser_audit"].get("sensitivity", {})
    for name in ("route_consistent_single", "strict_type2_only"):
        ind = audit_indep[name]
        rep_s = sens_rep.get(name, {})
        compare(f"sensitivity_{name}_audit_ids", ind["audit_ids"], rep_s.get("audit_ids"))
        compare(f"sensitivity_{name}_audit_ids_fingerprint", ind["audit_ids_fingerprint"], rep_s.get("audit_ids_fingerprint"))
        compare(f"sensitivity_{name}_audited_count", ind["audited_count"], rep_s.get("audited_count"))
        compare(f"sensitivity_{name}_agree_count", ind["agree_count"], rep_s.get("agree_count"))
        compare(f"sensitivity_{name}_gate_passed", ind["gate_passed"], rep_s.get("gate_passed"))
        compare(f"sensitivity_{name}_pool_count", pools_indep[name]["pool_count"], rep_s.get("pool_count"))
        compare(f"sensitivity_{name}_identical_to_primary_ids_flag", ind["audit_ids"] == audit_primary_indep["audit_ids"], rep_s.get("identical_audit_ids_to_primary"))
        evid_s = audit_json_obj.get("sensitivity", {}).get(name, {})
        compare(f"sensitivity_{name}_evidence_agree_count", ind["agree_count"], evid_s.get("agree_count"))
        compare(f"sensitivity_{name}_evidence_pool_count", pools_indep[name]["pool_count"], evid_s.get("pool_count"))

    # Rule sensitivity and gates/outcome.
    compare("rule_sensitivity_full", sens_indep, m["rule_sensitivity"])
    gates_rep = m["gates"]
    gates_keys = [
        "provenance_verified", "calibration_exact", "audit_pass", "measurement_route_pass",
        "protocol_count_gate_pass", "protocol_conjunction", "gate_failures", "formal_protocol_verdict",
        "formal_verdict", "verdict_basis", "outcome", "protocol_eligible_count", "strict_observed_count",
        "reported_strict_count", "required_protocol_count", "audit_audited_count", "audit_agree_count",
        "audit_min_agree", "audit_n_required", "calibration_failed_question_ids",
    ]
    compare("gates_recomputed_selected_fields", {k: gates_indep.get(k) for k in gates_keys}, {k: gates_rep.get(k) for k in gates_keys})
    compare("metadata_outcome", gates_indep["outcome"], m["outcome"])
    compare("metadata_formal_protocol_verdict", gates_indep["formal_protocol_verdict"], m["formal_protocol_verdict"])
    compare("metadata_verdict_basis", gates_indep["verdict_basis"], m["verdict_basis"])
    compare("gates_provenance_checks_recomputed", indep_prov_checks, prov.get("provenance_checks"))
    compare("provenance_verified", provenance_independent, gates_rep.get("provenance_verified"))
    compare("full_provenance_archive_identity_equals_side_file", ident_full, ident)
    compare("full_provenance_archive_download_record_equals_side_file", dl_full, dl)
    compare("full_provenance_extraction_record_subset_equals_side_file",
            {k: ext_full.get(k) for k in sorted(ext_full)}, {k: ext_side.get(k) for k in sorted(ext_full)})
    compare("independent_rehash_evidence_all_consistent", indep_rehash_evidence["inputs_sha256_match_recorded"] and indep_rehash_evidence["inputs_size_match_recorded"], True)

    # Fingerprints and sample identity.
    audit_fp = audit_primary_indep["audit_ids_fingerprint"]
    census_fp = independent_sample_fingerprint(posts_res["qids"])
    compare("metadata_sample_fingerprint", audit_fp, m.get("sample_fingerprint"))
    compare("metadata_sample_fingerprint_dataset_example0", audit_fp, (full_obj["datasets"][0]["examples"][0].get("metadata_sample_fingerprint")))
    compare("metadata_census_ids_fingerprint", census_fp, m.get("census_ids_fingerprint"))
    compare("sample_fingerprint_definition_present_and_names_sha256_join_newline", isinstance(m.get("sample_fingerprint_definition"), str) and "SHA-256" in m["sample_fingerprint_definition"] and "newline" in m["sample_fingerprint_definition"], True)
    compare("dataset_summary_example_outcome", gates_indep["outcome"], full_obj["datasets"][0]["examples"][0].get("predict_outcome"))

    # Dataset audit rows first five reproduction.
    audit_examples = [e for e in full_obj["datasets"][0]["examples"] if str(e.get("metadata_question_id", "")) in {str(i) for i in pools_indep["primary"]["audit_ids"][:5]}
                      and "predict_agree" in e]
    by_ind_rows = {int(r["question_id"]): r for r in audit_indep["primary"]["rows"]}
    first5_match = 0
    for e in audit_examples:
        q = int(e["metadata_question_id"])
        ind = by_ind_rows.get(q)
        if ind is None:
            continue
        try:
            outj = json.loads(e["output"])
        except Exception:
            outj = {}
        keys_out = ["html_raw", "html_code", "html_outside", "html_prose", "html_share", "md_raw", "md_code",
                    "md_outside", "md_prose", "md_share", "diff_code", "diff_raw", "diff_outside",
                    "diff_prose", "diff_share", "agree", "mismatch_reason"]
        if all(outj.get(k) == ind.get(k) for k in keys_out):
            first5_match += 1
    compare("dataset_audit_examples_first5_match_count", first5_match, min(5, len(pools_indep["primary"]["audit_ids"])))

    # Checks.txt gate-result tokens (read only; not a gate input).
    checks_path = root / "results" / "checks.txt"
    checks_lines_present = checks_path.exists()
    check_results_ok = False
    if checks_lines_present:
        txt = checks_path.read_text(encoding="utf-8")
        expected_tokens = [
            "provenance_verified |", ("result=PASS" if provenance_independent else "result=FAIL"),
            "calibration_exact |", ("result=PASS" if calibration_exact else "result=FAIL"),
            "parser_audit_primary |", ("result=PASS" if audit_pass else "result=FAIL"),
            "question_count_protocol_gate |", ("result=PASS" if gates_indep["protocol_count_gate_pass"] else "result=FAIL"),
            "formal_verdict_stop_rule |", "result=APPLIED",
        ]
        # Per-line check: extract token after last '| result='
        line_results = {}
        for ln in txt.splitlines():
            nm = ln.split(" | ", 1)[0]
            if "result=" in ln:
                line_results[nm] = ln.rsplit("result=", 1)[1].strip()
        check_results_ok = (
            line_results.get("provenance_verified") == ("PASS" if provenance_independent else "FAIL")
            and line_results.get("calibration_exact") == ("PASS" if calibration_exact else "FAIL")
            and line_results.get("parser_audit_primary") == ("PASS" if audit_pass else "FAIL")
            and line_results.get("question_count_protocol_gate") == ("PASS" if gates_indep["protocol_count_gate_pass"] else "FAIL")
            and line_results.get("formal_verdict_stop_rule") == "APPLIED"
            and gates_indep["outcome"] in txt
        )
    compare("checks_txt_gate_result_tokens_match_recomputed", check_results_ok, True)

    # JSON finite / invariant checks.
    full_finite = _json_finite(full_obj)
    compare("full_method_out_json_all_numbers_finite", full_finite, True)
    row_invariants_ok = all(
        (r["html_raw"] == r["html_code"] + r["html_outside"]) and (r["md_raw"] == r["md_code"] + r["md_outside"])
        and (r["html_share"] is None or 0.0 <= float(r["html_share"]) <= 1.0)
        and (r["md_share"] is None or 0.0 <= float(r["md_share"]) <= 1.0)
        for r in audit_indep["primary"]["rows"]
    )
    compare("audit_rows_raw_equals_code_plus_outside_and_share_in_unit_interval", row_invariants_ok, True)
    cal_invariants_ok = all(
        c["observed"]["as_posted_measures"]["raw"] == c["observed"]["as_posted_measures"]["code"] + c["observed"]["as_posted_measures"]["outside"]
        for c in calib_indep.values()
    )
    compare("calibration_rows_raw_equals_code_plus_outside", cal_invariants_ok, True)

    # Monotone rule-family consistency (independent arithmetic sanity).
    natural_ok = (
        posts_res["raw_counts"]["q_le"] >= posts_res["raw_counts"]["q_lt"]
        and posts_res["raw_counts"]["q_all"] >= posts_res["raw_counts"]["q_le"]
        and posts_res["raw_counts"]["q_date_le"] >= posts_res["raw_counts"]["q_date_lt"]
        and posts_res["raw_counts"]["q_date_lt"] + posts_res["raw_counts"]["q_apr7_before"]
        == posts_res["raw_counts"]["q_lt"]
        and posts_res["raw_counts"]["q_lt"] + posts_res["raw_counts"]["q_apr7_after"]
        == posts_res["raw_counts"]["q_date_le"]
        and posts_res["raw_counts"]["q_le"] >= posts_res["raw_counts"]["q_eq"]
    )
    compare("rule_family_monotone_arithmetic_identities", natural_ok, True)
    compare("noart_counts_never_exceed_raw_counts", all(int(posts_res["noart_counts"][k]) <= int(posts_res["raw_counts"][k]) for k in RULE_ORDER), True)

    all_match = all(c["match"] for c in comparisons)
    all_match = all_match and not discrepancies

    payload = {
        "independent_check_version": 1,
        "check_kind": "independent_re_derivation_not_a_gate_input",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "script": {
            "path": str(Path(__file__).resolve().relative_to(root)),
            "sha256": hashlib.sha256(script_bytes).hexdigest(),
            "imports": "Python stdlib (xml.etree.ElementTree, html.parser, hashlib, datetime, array, collections, json, math, re) + third-party python-markdown; no src.* imports",
            "production_src_modules_imported": [],
            "xml_parser": "xml.etree.ElementTree.iterparse(events=('end',)) with each (event, element) pair filtered to element.tag == 'row'",
            "markdown_library_version": markdown_version,
            "counters": "separate IndependentBodyCounter implementation of documented block_only convention",
            "sha_order": "hashlib.sha256('20261229:<question Id>').hexdigest(), Id ascending tie-break, first 200",
        },
        "method_output": {"path": str(full_path.relative_to(root)), "sha256_checked_at_start": method_output_sha, "size_bytes": full_path.stat().st_size},
        "constants": {
            "cutoff_epoch": CUTOFF, "day_start_epoch": DAY_START, "next_day_start_epoch": NEXT_DAY_START,
            "artificial_ids": sorted(ARTIFICIAL_IDS), "reported_strict_count": REPORTED_STRICT,
            "required_question_count": REQUIRED_COUNT, "audit_seed": AUDIT_SEED, "audit_n": AUDIT_N,
            "audit_min_agree": AUDIT_MIN_AGREE, "tolerances": {"code": TOL_CODE, "raw": TOL_RAW, "prose": TOL_PROSE},
            "convention": CONVENTION, "archive_size": PINNED_ARCHIVE_SIZE, "archive_sha1": PINNED_ARCHIVE_SHA1,
            "archive_mtime": PINNED_ARCHIVE_MTIME, "calibration_ids": list(CALIBRATION_IDS),
        },
        "inputs": inputs_info,
        "recomputed": {
            "posts": {
                "raw_counts": posts_res["raw_counts"], "noart_counts": posts_res["noart_counts"],
                "meta_selected": data_indep, "artificial_rows": posts_res["artificial_rows"],
                "qids_count": len(posts_res["qids"]), "qids_sorted_ascending": posts_res["meta"]["qids_sorted_ascending"],
                "census_ids_fingerprint": census_fp, "tag_format_by_calibration": posts_res["tag_format_by_calibration"],
            },
            "posthistory": {
                "meta": hist_res["meta"], "type24_policy_active": hist_res["type24_policy_active"],
                "body_edit_types_route_consistent": hist_res["body_edit_types_route_consistent"],
                "route_counts": hist_res["route_counts"],
                "pool_counts": {name: pools_indep[name]["pool_count"] for name in pools_indep},
                "pool_fingerprints": {name: pools_indep[name]["pool_fingerprint"] for name in pools_indep},
            },
            "calibration": {
                "calibration_exact": calibration_exact,
                "failed_question_ids": cal_failed_questions,
                "per_question": {
                    str(q): {
                        "question_exact": calib_indep[str(q)]["question_exact"],
                        "route": calib_indep[str(q)]["route"],
                        "checks": calib_indep[str(q)]["checks"],
                        "failed_checks": calib_indep[str(q)]["failed_checks"],
                        "observed": calib_indep[str(q)]["observed"],
                        "deltas": calib_indep[str(q)]["deltas"],
                    } for q in CALIBRATION_IDS
                },
            },
            "parser_audit": {
                "primary": {
                    "audited_count": audit_primary_indep["audited_count"],
                    "agree_count": audit_primary_indep["agree_count"],
                    "agree_fraction": audit_primary_indep["agree_fraction"],
                    "gate_passed": audit_primary_indep["gate_passed"],
                    "mismatch_ids": audit_primary_indep["mismatch_ids"],
                    "reason_counts": audit_primary_indep["reason_counts"],
                    "audit_ids": audit_primary_indep["audit_ids"],
                    "audit_ids_fingerprint": pools_indep["primary"]["audit_ids_fingerprint"],
                    "pool_count": pools_indep["primary"]["pool_count"],
                    "pool_fingerprint": pools_indep["primary"]["pool_fingerprint"],
                    "rows": audit_indep["primary"]["rows"],
                },
                "sensitivity": {
                    name: {
                        "audit_ids": audit_indep[name]["audit_ids"],
                        "audit_ids_fingerprint": audit_indep[name]["audit_ids_fingerprint"],
                        "audited_count": audit_indep[name]["audited_count"],
                        "agree_count": audit_indep[name]["agree_count"],
                        "gate_passed": audit_indep[name]["gate_passed"],
                        "pool_count": pools_indep[name]["pool_count"],
                        "pool_fingerprint": pools_indep[name]["pool_fingerprint"],
                        "mismatch_ids": audit_indep[name]["mismatch_ids"],
                    } for name in ("route_consistent_single", "strict_type2_only")
                },
                "union_audit_ids_count": len(union_ids),
                "targeted_posts_rows_found": len(bodies),
                "targeted_posts_missing_ids": targeted_posts_missing,
                "targeted_posthistory_rows_returned": targeted_hist_rows,
            },
            "rule_sensitivity": sens_indep,
            "provenance": {"recomputed_checks": indep_prov_checks, "rehash_evidence": indep_rehash_evidence, "provenance_verified": provenance_independent,
                           "residual_limit": "original 7z archive deleted after extraction verification, so archive SHA-1 is not re-read from disk by this script; pinned identity/download record consistency and extracted XML SHA-256 rehashing are independently checked"},
            "gates": gates_indep,
            "outcome": gates_indep["outcome"],
        },
        "comparison_counts": {"total": len(comparisons), "matched": sum(1 for c in comparisons if c["match"]), "failed": sum(1 for c in comparisons if not c["match"])},
        "comparisons": comparisons,
        "all_match": bool(all_match),
        "discrepancies_count": len(discrepancies),
        "discrepancies": discrepancies[:30],
        "runtime": {
            "total_wall_s": round(time.time() - t_start, 2),
            "posts_scan_s": posts_res["elapsed_s"],
            "history_scan_s": hist_res["elapsed_s"],
            "posthistory_scan_plus_posts_total_note": "posts_scan_s and history_scan_s are cumulative from script start; total_wall_s is the independent check wall time",
        },
    }

    try:
        payload_text = json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False)
    except ValueError as exc:
        print(f"ERROR: non-finite value in independent payload: {exc}", file=sys.stderr)
        return 3
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(payload_text + "\n", encoding="utf-8")
    print(f"[independent] wrote {out_path} ({out_path.stat().st_size} bytes): comparisons={len(comparisons)} matched={sum(1 for c in comparisons if c['match'])} all_match={all_match} discrepancies={len(discrepancies)} total_wall={time.time() - t_start:.1f}s", flush=True)
    return 0 if all_match else 1


if __name__ == "__main__":
    raise SystemExit(main())
