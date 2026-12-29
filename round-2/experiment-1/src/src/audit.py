#!/usr/bin/env python3
"""STEP 6 parser audit: SHA-ordered 200 single-body-revision questions, Posts.Body HTML vs rendered Markdown."""
from __future__ import annotations

import csv
import hashlib
import time
from pathlib import Path

import numpy as np
from loguru import logger

from config import AUDIT_MIN_AGREE, AUDIT_N, AUDIT_SEED, AUDIT_TOL_CODE, AUDIT_TOL_RAW, AUDIT_TOL_PROSE, SNAPSHOT
from measures import count_html, make_markdown_renderer
from pipeline import jsonable, read_json, select_audit_ids, sha256_hex, settings_hash, write_json
from scan import scan_posthistory_selected, scan_posts_selected


def _audit_cache_key(convention: str, audit_n: int, seed: int) -> str:
    return settings_hash({
        "stage": "parser_audit",
        "convention": convention,
        "audit_n": audit_n,
        "seed": seed,
        "snapshot": SNAPSHOT,
        "tol_code": AUDIT_TOL_CODE, "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE,
    })


def run_parser_audit(root: Path, stage1: dict, stage3: dict, convention: str,
                     audit_n: int = AUDIT_N, seed: int = AUDIT_SEED,
                     audit_texts: dict | None = None, force: bool = False) -> dict:
    """Compare Posts.Body HTML counts with count_html(render_markdown(type2 initial text))."""
    results = root / "results"
    json_path = results / "parser_audit.json"
    csv_path = results / "parser_audit.csv"
    cache_key = _audit_cache_key(convention, audit_n, seed)

    if not force and json_path.exists():
        cached = read_json(json_path)
        if cached.get("cache_key") == cache_key and cached.get("convention") == convention:
            logger.info("Loaded cached parser audit {}", json_path)
            return cached

    qids = stage1["arrays"]["qids"]
    single_mask = (stage3["arrays"]["has_type2"].astype(bool) &
                   ~stage3["arrays"]["has_edit"].astype(bool))
    audit_ids = select_audit_ids(qids, single_mask, seed, audit_n)
    logger.info("Parser audit: {} candidates selected by SHA-256('{}:<Id>') order (single_mask_count={})",
                len(audit_ids), seed, int(single_mask.sum()))
    if len(audit_ids) < audit_n:
        logger.warning("Only {} single-body-revision questions available; audit_n={}", len(audit_ids), audit_n)

    # Posts.Body for audit ids (one targeted streaming pass).
    t0 = time.time()
    posts_rec = scan_posts_selected(str(root / "scratch" / "extracted" / "Posts.xml"),
                                    set(audit_ids), snapshot=SNAPSHOT)
    logger.info("Audit Posts.Body fetch: found {}/{} in {:.1f}s", len(posts_rec), len(audit_ids), time.time() - t0)
    missing_posts = [i for i in audit_ids if i not in posts_rec]

    # Initial type-2 texts: prefer retained audit texts, otherwise a targeted PostHistory pass.
    texts: dict[str, str] = {}
    if audit_texts is not None and all(str(i) in audit_texts for i in audit_ids):
        texts = {str(i): audit_texts[str(i)] for i in audit_ids}
        text_source = "retained_audit_texts_from_stage2"
    else:
        ckpt_texts_path = root / "checkpoints" / "audit_texts.json"
        if ckpt_texts_path.exists():
            stored = read_json(ckpt_texts_path)
            if all(str(i) in stored for i in audit_ids):
                texts = {str(i): stored[str(i)] for i in audit_ids}
                text_source = "checkpoints/audit_texts.json"
            else:
                texts = {}
                text_source = "targeted_posthistory_scan"
        else:
            texts = {}
            text_source = "targeted_posthistory_scan"
        if not texts:
            t1 = time.time()
            hist = scan_posthistory_selected(str(root / "scratch" / "extracted" / "PostHistory.xml"),
                                             {str(i) for i in audit_ids})
            for i in audit_ids:
                rows = [r for r in hist.get(str(i), []) if r.get("PostHistoryTypeId") == "2"]
                if rows:
                    rows.sort(key=lambda r: int(r.get("Id", "0")))
                    texts[str(i)] = rows[0].get("Text") or ""
            logger.info("Audit targeted PostHistory type2 fetch: {} texts in {:.1f}s",
                        len(texts), time.time() - t1)

    renderer = make_markdown_renderer()
    rows: list[dict] = []
    mismatches: list[dict] = []
    sha_keys: list[str] = []
    t2 = time.time()
    for aid in audit_ids:
        key = sha256_hex(f"{seed}:{aid}")
        sha_keys.append(key)
        rec = posts_rec.get(aid)
        body_html = (rec.get("Body") if rec is not None else "") or ""
        body_txt = texts.get(str(aid))
        html_m = count_html(body_html, convention=convention)
        md_html = renderer(body_txt or "")
        md_m = count_html(md_html, convention=convention)
        d_code = int(md_m["code"]) - int(html_m["code"])
        d_raw = int(md_m["raw"]) - int(html_m["raw"])
        d_out = int(md_m["outside"]) - int(html_m["outside"])
        d_prose = int(md_m["prose"]) - int(html_m["prose"])
        share_diff = None
        if html_m["share"] is not None and md_m["share"] is not None:
            share_diff = float(md_m["share"]) - float(html_m["share"])
        agree = (
            aid in posts_rec
            and str(aid) in texts
            and abs(d_code) <= AUDIT_TOL_CODE
            and abs(d_raw) <= AUDIT_TOL_RAW
            and abs(d_prose) <= AUDIT_TOL_PROSE
        )
        reasons = []
        if aid not in posts_rec:
            reasons.append("posts_row_missing")
        if str(aid) not in texts:
            reasons.append("type2_text_missing")
        if abs(d_code) > AUDIT_TOL_CODE:
            reasons.append("code_diff")
        if abs(d_raw) > AUDIT_TOL_RAW:
            reasons.append("raw_diff")
        if abs(d_prose) > AUDIT_TOL_PROSE:
            reasons.append("prose_diff")
        row = {
            "question_id": int(aid),
            "sha256_order_key": key,
            "html_raw": int(html_m["raw"]), "html_code": int(html_m["code"]),
            "html_outside": int(html_m["outside"]), "html_prose": int(html_m["prose"]),
            "html_share": html_m["share"],
            "md_raw": int(md_m["raw"]), "md_code": int(md_m["code"]),
            "md_outside": int(md_m["outside"]), "md_prose": int(md_m["prose"]),
            "md_share": md_m["share"],
            "diff_code": d_code, "diff_raw": d_raw, "diff_outside": d_out, "diff_prose": d_prose,
            "diff_share": share_diff,
            "agree": bool(agree),
            "mismatch_reason": ";".join(reasons) if reasons else "",
            "html_body_chars": len(body_html),
            "type2_text_chars": len(body_txt or ""),
        }
        rows.append(row)
        if not agree:
            mismatches.append(row)
    logger.info("Parser audit rendered/compared {} questions in {:.2f}s; agree={}/{}",
                len(rows), time.time() - t2, sum(1 for r in rows if r["agree"]), len(rows))

    agree_count = sum(1 for r in rows if r["agree"])
    audit_passed = (audit_n == AUDIT_N) and (len(rows) == AUDIT_N) and (agree_count >= AUDIT_MIN_AGREE)
    out = {
        "cache_key": cache_key,
        "convention": convention,
        "seed": seed,
        "audit_n_requested": audit_n,
        "audited_count": len(rows),
        "agree_count": agree_count,
        "agree_fraction": agree_count / len(rows) if rows else None,
        "min_agree_required": AUDIT_MIN_AGREE,
        "tolerances": {"code_block_chars": AUDIT_TOL_CODE, "raw_chars": AUDIT_TOL_RAW, "prose_words": AUDIT_TOL_PROSE},
        "audit_gate_passed": audit_passed,
        "audit_order_rule": "ascending sha256('<seed>:<question Id>').hexdigest(); first audit_n ids; fold k=1",
        "audit_ids_generated": audit_ids,
        "audit_ids_fingerprint": sha_key_fingerprint([int(i) for i in audit_ids]),
        "audit_text_source": text_source,
        "missing_posts_ids": missing_posts,
        "mismatch_ids": [int(r["question_id"]) for r in mismatches],
        "mismatches": mismatches,
        "rows": rows,
        "elapsed_s": round(time.time() - t0, 2),
    }
    write_json(json_path, out)
    write_csv_rows(csv_path, rows, columns=[
        "question_id", "sha256_order_key", "html_raw", "html_code", "html_outside", "html_prose",
        "html_share", "md_raw", "md_code", "md_outside", "md_prose", "md_share",
        "diff_code", "diff_raw", "diff_outside", "diff_prose", "diff_share",
        "agree", "mismatch_reason", "html_body_chars", "type2_text_chars"])
    logger.info("Saved parser audit rows to {} and {}", json_path, csv_path)
    return out


def sha_key_fingerprint(ids: list[int]) -> str:
    """SHA-256 over sorted audit ids joined by newlines (sample definition for the audit subset)."""
    joined = "\n".join(str(i) for i in sorted(int(x) for x in ids))
    return hashlib.sha256(joined.encode("ascii")).hexdigest()


def write_csv_rows(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow(jsonable(r))
