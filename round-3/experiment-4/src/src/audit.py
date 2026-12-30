#!/usr/bin/env python3
"""Parser audit: SHA-ordered 200 single-body-revision questions, Posts.Body HTML vs rendered Markdown.

Rule (shared protocol): order single-body-revision eligible Ids by SHA-256('20261229:<question Id>')
ascending and take the first 200 (fold k=1). A match iff |code-block diff| <= 2 characters,
|raw diff| <= 2 characters and |prose diff| <= 1 word between Posts.Body HTML measures and
render_markdown(lowest-Id type-2 Markdown) measures; the gate needs >=190 matches of exactly 200.
"""
from __future__ import annotations

import csv
import time
from pathlib import Path

from loguru import logger

from config import (
    AUDIT_MIN_AGREE, AUDIT_N, AUDIT_SEED, AUDIT_TOL_CODE, AUDIT_TOL_PROSE, AUDIT_TOL_RAW, CUTOFF,
)
from measures import count_html, make_markdown_renderer
from pipeline import jsonable, select_audit_ids, sha256_hex, sha_key_fingerprint, settings_hash
from scan import scan_posts_selected, scan_posthistory_selected


def write_csv_rows(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow(jsonable(r))


AUDIT_CSV_COLUMNS = [
    "question_id", "sha256_order_key", "html_raw", "html_code", "html_outside", "html_prose",
    "html_share", "md_raw", "md_code", "md_outside", "md_prose", "md_share",
    "diff_code", "diff_raw", "diff_outside", "diff_prose", "diff_share",
    "agree", "mismatch_reason", "html_body_chars", "type2_text_chars",
]


def audit_settings_key(convention: str, audit_n: int, seed: int, slice_item: str, archive_sha1: str) -> str:
    return settings_hash({
        "stage": "parser_audit",
        "slice_item": slice_item, "archive_sha1": archive_sha1,
        "convention": convention, "audit_n": int(audit_n), "seed": int(seed),
        "cutoff": int(CUTOFF),
        "tol_code": AUDIT_TOL_CODE, "tol_raw": AUDIT_TOL_RAW, "tol_prose": AUDIT_TOL_PROSE,
    })


def compute_parser_audit(stage1: dict, stage3: dict, convention: str, audit_n: int = AUDIT_N,
                         seed: int = AUDIT_SEED, audit_texts: dict | None = None,
                         posts_xml: str | Path | None = None, ph_xml: str | Path | None = None,
                         slice_item: str | None = None, archive_sha1: str | None = None) -> dict:
    """Compare Posts.Body HTML counts with count_html(render_markdown(type2 initial text))."""
    t0 = time.time()
    qids = stage1["arrays"]["qids"]
    single_mask = (stage3["arrays"]["has_type2"].astype(bool) &
                   ~stage3["arrays"]["has_edit"].astype(bool))
    audit_ids = select_audit_ids(qids, single_mask, seed, audit_n)
    logger.info("Parser audit: {} candidates selected by SHA-256('{}:<Id>') order (single_mask_count={})",
                len(audit_ids), seed, int(single_mask.sum()))
    if len(audit_ids) < audit_n:
        logger.warning("Only {} single-body-revision questions available; audit_n={}", len(audit_ids), audit_n)

    # Posts.Body for audit ids (one targeted streaming pass over Posts.xml).
    posts_rec: dict[int, dict] = {}
    posts_source = "not_available"
    if posts_xml is not None and Path(posts_xml).is_file():
        t1 = time.time()
        posts_rec = scan_posts_selected(str(posts_xml), set(audit_ids), snapshot=CUTOFF)
        posts_source = str(posts_xml)
        logger.info("Audit Posts.Body fetch: found {}/{} in {:.1f}s", len(posts_rec), len(audit_ids), time.time() - t1)
    missing_posts = [i for i in audit_ids if i not in posts_rec]

    # Type-2 initial texts: prefer retained audit_texts from the full PostHistory scan; fallback targeted scan.
    texts: dict[str, str] = {}
    text_source = "retained_audit_texts_from_stage2"
    if audit_texts is not None and all(str(i) in audit_texts for i in audit_ids):
        texts = {str(i): audit_texts[str(i)] for i in audit_ids}
    else:
        texts = {}
        text_source = "targeted_posthistory_scan"
        if ph_xml is not None and Path(ph_xml).is_file():
            t2 = time.time()
            hist = scan_posthistory_selected(str(ph_xml), {str(i) for i in audit_ids})
            for i in audit_ids:
                rows = [r for r in hist.get(str(i), []) if r.get("PostHistoryTypeId") == "2"]
                if rows:
                    rows.sort(key=lambda r: int(r.get("Id", "0")))
                    texts[str(i)] = rows[0].get("Text") or ""
            logger.info("Audit targeted PostHistory type2 fetch: {} texts in {:.1f}s",
                        len(texts), time.time() - t2)
        elif audit_texts:
            # use whatever retained texts exist
            texts = {str(i): audit_texts[str(i)] for i in audit_ids if str(i) in audit_texts}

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
        "cache_key": audit_settings_key(convention, audit_n, seed, slice_item or "unknown", archive_sha1 or "unknown"),
        "slice_item": slice_item,
        "archive_sha1": archive_sha1,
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
        "posts_source": posts_source,
        "missing_posts_ids": missing_posts,
        "type2_text_missing_ids": [int(i) for i in audit_ids if str(i) not in texts],
        "mismatch_ids": [int(r["question_id"]) for r in mismatches],
        "mismatches": mismatches,
        "rows": rows,
        "elapsed_s": round(time.time() - t0, 2),
    }
    return out


def save_parser_audit(out: dict, json_path: Path, csv_path: Path | None = None) -> None:
    from pipeline import write_json
    write_json(json_path, out)
    if csv_path is not None:
        write_csv_rows(csv_path, out.get("rows", []), AUDIT_CSV_COLUMNS)
    logger.info("Saved parser audit to {} (agree={}/{} passed={})", json_path,
                out.get("agree_count"), out.get("audited_count"), out.get("audit_gate_passed"))
