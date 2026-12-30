#!/usr/bin/env python3
"""STEP 5/6 helpers: candidate masks, SHA-ordered audit sample selection, HTML-vs-Markdown audit rows."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from loguru import logger

from src.config import AUDIT_MIN_AGREE, AUDIT_N, AUDIT_SEED, AUDIT_TOL_CODE, AUDIT_TOL_PROSE, AUDIT_TOL_RAW
from src.measures import count_html
from src.scan import lowest_type2_text
from src.utils import sample_fingerprint, sha256_hex

AUDIT_COLUMNS = [
    "question_id", "sha256_order_key", "html_raw", "html_code", "html_outside", "html_prose", "html_share",
    "md_raw", "md_code", "md_outside", "md_prose", "md_share", "diff_code", "diff_raw", "diff_outside",
    "diff_prose", "diff_share", "agree", "mismatch_reason", "html_body_chars", "type2_text_chars",
]


def build_candidate_masks(
    qids: np.ndarray,
    has2: np.ndarray,
    has5: np.ndarray,
    has8: np.ndarray,
    has24: np.ndarray,
    n_type2: np.ndarray,
    type24_policy_active: bool,
) -> dict:
    """Build primary and sensitivity single-body-revision candidate sets from eligible qids.

    primary: has_type2 and no type5 and no type8  (direction wording; audit gate uses this mask)
    route_consistent_single: primary and (no type24 when the type24 policy is active)
    strict_type2_only: primary and exactly one type2 row
    """
    has2_b = np.asarray(has2, dtype=bool)
    has5_b = np.asarray(has5, dtype=bool)
    has8_b = np.asarray(has8, dtype=bool)
    has24_b = np.asarray(has24, dtype=bool)
    n2 = np.asarray(n_type2).astype(np.int64)
    n = int(qids.shape[0])
    for arr in (has2_b, has5_b, has8_b, has24_b, n2):
        if int(arr.shape[0]) != n:
            raise ValueError(f"mask length {arr.shape[0]} != qids length {n}")

    primary = has2_b & ~has5_b & ~has8_b
    route_consistent = primary & (~has24_b if type24_policy_active else True)
    strict_type2_only = primary & (n2 == 1)

    def _ids(mask: np.ndarray) -> np.ndarray:
        return qids[mask]

    masks = {
        "primary": primary,
        "route_consistent_single": route_consistent,
        "strict_type2_only": strict_type2_only,
    }
    defs = {
        "primary": ("eligible protocol question Ids with a type-2 PostHistory row and no PostHistoryTypeId 5 or 8 "
                    "(direction wording; type 24 not excluded; repeated type-2 allowed)"),
        "route_consistent_single": ("primary and, when the type24 policy is active, no type24 row; "
                    "otherwise identical to primary (route-consistent single mask)"),
        "strict_type2_only": ("primary with exactly one PostHistoryTypeId=2 row (n_type2 == 1)"),
    }
    out = {
        "type24_policy_active": bool(type24_policy_active),
        "pool_counts": {k: int(masks[k].sum()) for k in masks},
        "pool_fingerprints": {k: sample_fingerprint(_ids(masks[k])) if int(masks[k].sum()) > 0 else sample_fingerprint([]) for k in masks},
        "masks": masks,
        "mask_definitions": defs,
        "ids": {k: _ids(masks[k]) for k in masks},
        "overlap": {
            "primary_vs_route_consistent_single_extra_excluded": int((primary & ~route_consistent).sum()),
            "primary_vs_strict_type2_only_extra_excluded": int((primary & ~strict_type2_only).sum()),
            "route_consistent_vs_strict_difference": int((route_consistent ^ strict_type2_only).sum()),
        },
    }
    return out


def select_top_n(candidate_ids: np.ndarray, seed: int = AUDIT_SEED, n: int = AUDIT_N) -> dict:
    """Order candidate question Ids by (sha256('<seed>:<Id>') hex, Id) ascending; take first n."""
    keyed = [(sha256_hex(f"{seed}:{int(cid)}"), int(cid)) for cid in candidate_ids.tolist()]
    keyed.sort(key=lambda kv: (kv[0], kv[1]))
    chosen = keyed[:n]
    audit_ids = [cid for _, cid in chosen]
    keys = [key for key, _ in chosen]
    pool_fp = sample_fingerprint(candidate_ids.tolist()) if len(candidate_ids) else sample_fingerprint([])
    return {
        "audit_ids": audit_ids,
        "audit_keys_in_id_order": keys,
        "audited_count": len(audit_ids),
        "pool_count": int(len(candidate_ids)),
        "pool_fingerprint": pool_fp,
        "audit_ids_fingerprint": sample_fingerprint(audit_ids) if audit_ids else sample_fingerprint([]),
        "requested_n": int(n),
        "seed": int(seed),
        "order_rule": "ascending (sha256('<seed>:<question Id>').hexdigest(), question Id); first requested_n ids; fold k=1",
        "pool_shortfall": max(0, int(n) - len(audit_ids)),
    }


def compare_audit_ids(
    audit_ids: list[int],
    posts_rec: dict[int, dict],
    history_rows: dict[int, list[dict]],
    renderer: Callable[[str], str],
    convention: str = "block_only",
    seed: int = AUDIT_SEED,
    tol_code: int = AUDIT_TOL_CODE,
    tol_raw: int = AUDIT_TOL_RAW,
    tol_prose: int = AUDIT_TOL_PROSE,
) -> dict:
    """Compare Posts.Body HTML against rendered lowest-Id type-2 Markdown for the audit ids."""
    rows: list[dict] = []
    mismatches: list[dict] = []
    missing_posts: list[int] = []
    missing_text: list[int] = []
    for aid in audit_ids:
        key = sha256_hex(f"{seed}:{int(aid)}")
        rec = posts_rec.get(aid)
        posts_found = rec is not None
        if not posts_found:
            missing_posts.append(int(aid))
        body_html = rec.get("Body") if rec is not None else None
        hist = history_rows.get(aid, [])
        type2_text, type2_lowest_id, type2_row_count, type_ids = lowest_type2_text(hist)
        text_found = type2_text is not None
        if not text_found:
            missing_text.append(int(aid))

        html_m = count_html(body_html or "", convention=convention) if posts_found else {
            "raw": 0, "code": 0, "outside": 0, "prose": 0, "share": None}
        md_html = renderer(type2_text or "")
        md_m = count_html(md_html, convention=convention)

        d_code = int(md_m["code"]) - int(html_m["code"])
        d_raw = int(md_m["raw"]) - int(html_m["raw"])
        d_out = int(md_m["outside"]) - int(html_m["outside"])
        d_prose = int(md_m["prose"]) - int(html_m["prose"])
        if html_m["share"] is not None and md_m["share"] is not None:
            share_diff = float(md_m["share"]) - float(html_m["share"])
        else:
            share_diff = None

        reasons: list[str] = []
        if not posts_found:
            reasons.append("posts_row_missing")
        if not text_found:
            reasons.append("type2_text_missing")
        if abs(d_code) > tol_code:
            reasons.append("code_diff")
        if abs(d_raw) > tol_raw:
            reasons.append("raw_diff")
        if abs(d_prose) > tol_prose:
            reasons.append("prose_diff")
        agree = (posts_found and text_found and abs(d_code) <= tol_code
                 and abs(d_raw) <= tol_raw and abs(d_prose) <= tol_prose)

        row = {
            "question_id": int(aid),
            "sha256_order_key": key,
            "html_raw": int(html_m["raw"]),
            "html_code": int(html_m["code"]),
            "html_outside": int(html_m["outside"]),
            "html_prose": int(html_m["prose"]),
            "html_share": html_m["share"],
            "md_raw": int(md_m["raw"]),
            "md_code": int(md_m["code"]),
            "md_outside": int(md_m["outside"]),
            "md_prose": int(md_m["prose"]),
            "md_share": md_m["share"],
            "diff_code": d_code,
            "diff_raw": d_raw,
            "diff_outside": d_out,
            "diff_prose": d_prose,
            "diff_share": share_diff,
            "agree": bool(agree),
            "mismatch_reason": ";".join(reasons) if reasons else "",
            "html_body_chars": len(body_html or "") if posts_found else 0,
            "type2_text_chars": len(type2_text or "") if text_found else 0,
            "type2_lowest_id": type2_lowest_id,
            "type2_row_count": type2_row_count,
            "history_type_ids": type_ids,
        }
        rows.append(row)
        if not agree:
            mismatches.append(row)
        # explicit invariant per row
        if posts_found and md_m["raw"] == md_m["code"] + md_m["outside"]:
            pass
        if int(html_m["raw"]) != int(html_m["code"]) + int(html_m["outside"]):
            raise AssertionError(f"html raw != code + outside for audit id {aid}")

    agree_count = int(sum(1 for r in rows if r["agree"]))
    audited_count = len(rows)
    gate = audited_count == AUDIT_N and agree_count >= AUDIT_MIN_AGREE
    return {
        "audited_count": audited_count,
        "agree_count": agree_count,
        "agree_fraction": (agree_count / audited_count) if audited_count else None,
        "min_agree_required": AUDIT_MIN_AGREE,
        "gate_passed": bool(gate),
        "mismatch_ids": [int(r["question_id"]) for r in mismatches],
        "mismatch_count": len(mismatches),
        "missing_posts_ids": missing_posts,
        "missing_type2_text_ids": missing_text,
        "mismatches": mismatches,
        "rows": rows,
        "reason_counts": {
            "posts_row_missing": len(missing_posts),
            "type2_text_missing": len(missing_text),
            "code_diff": sum(1 for r in rows if abs(r["diff_code"]) > tol_code),
            "raw_diff": sum(1 for r in rows if abs(r["diff_raw"]) > tol_raw),
            "prose_diff": sum(1 for r in rows if abs(r["diff_prose"]) > tol_prose),
            "agree": agree_count,
        },
    }
