#!/usr/bin/env python3
"""Acquisition verification, Posts scan checkpoint, PostHistory join and route/render measures."""
from __future__ import annotations

import gc
import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
from loguru import logger

from config import (
    ARCHIVE_FILENAME, ARCHIVE_SIZE, ARCHIVE_SHA1, EXPECTED_QUESTION_COUNT, SNAPSHOT,
    SEED, CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID, BODY_INITIAL_TYPE,
)

try:  # optional in minimal runs
    import numpy as _np
    _NUMPY_VERSION = _np.__version__
except Exception:  # pragma: no cover
    _NUMPY_VERSION = "unknown"


def _markdown_version() -> str:
    try:
        import markdown as _md
        return getattr(_md, "__version__", "unknown")
    except Exception:  # pragma: no cover
        return "unknown"


# -----------------------------------------------------------------------------
# JSON / formatting utilities (no NaN or Inf ever emitted)
# -----------------------------------------------------------------------------

def jsonable(obj: Any) -> Any:
    """Convert numpy scalars/arrays and non-finite floats to strict-JSON-safe values."""
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [jsonable(v) for v in obj.tolist()]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, np.str_):
        return str(obj)
    if isinstance(obj, Path):
        return str(obj)
    if obj is None or isinstance(obj, (str, int)):
        return obj
    return str(obj)


def write_json(path: Path, obj: Any, *, indent: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(jsonable(obj), ensure_ascii=False, indent=indent, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def sample_fingerprint(ids: np.ndarray | list[int]) -> str:
    """SHA-256 of ids sorted ascending and joined by newline (no trailing newline)."""
    vals = sorted(int(v) for v in ids)
    joined = "\n".join(str(v) for v in vals)
    return hashlib.sha256(joined.encode("ascii")).hexdigest()


# -----------------------------------------------------------------------------
# Settings fingerprints and versions
# -----------------------------------------------------------------------------

def environment_record() -> dict:
    import sys
    try:
        import lxml, py7zr  # noqa: F401
        lxml_v = getattr(lxml, "__version__", "unknown")
        py7zr_v = getattr(py7zr, "__version__", "unknown")
    except Exception:
        lxml_v = py7zr_v = "unavailable"
    return {
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "markdown": _markdown_version(),
        "lxml": lxml_v,
        "py7zr": py7zr_v,
    }


def settings_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(jsonable(payload), sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()


# -----------------------------------------------------------------------------
# STEP 0/1 corpus verification
# -----------------------------------------------------------------------------

def verify_pinned_corpus(root: Path) -> dict:
    """Verify archive provenance and extracted corpus sizes/hashes recorded during acquisition."""
    results = root / "results"
    identity = read_json(results / "archive_identity.json")
    dl = read_json(results / "archive_download_record.json")
    members = read_json(results / "archive_members.json")
    extracted_rec = read_json(results / "extracted_members.json")
    posts_path = root / "scratch" / "extracted" / "Posts.xml"
    ph_path = root / "scratch" / "extracted" / "PostHistory.xml"

    checks: dict[str, bool] = {}
    checks["identity_name_is_askubuntu"] = identity.get("name") == ARCHIVE_FILENAME
    checks["identity_size_is_expected"] = int(identity.get("size", -1)) == ARCHIVE_SIZE
    checks["download_record_size_is_expected"] = int(dl.get("size", -1)) == ARCHIVE_SIZE
    checks["download_archive_sha1_matches_metadata"] = bool(dl.get("sha1_matches_archive_metadata")) and dl.get("downloaded_sha1", "") == ARCHIVE_SHA1
    checks["download_sha256_equals_extraction_record"] = dl.get("downloaded_sha256") == extracted_rec.get("archive", {}).get("sha256")
    member_names = [m.get("filename") for m in members]
    checks["archive_lists_posts_and_posthistory"] = ("Posts.xml" in member_names and "PostHistory.xml" in member_names)
    exp = extracted_rec.get("extracted", {})
    meta_by_name = {m["filename"]: m.get("uncompressed") for m in members}
    checks["posts_file_exists"] = posts_path.is_file()
    checks["posthistory_file_exists"] = ph_path.is_file()
    checks["posts_size_matches_listing"] = posts_path.is_file() and posts_path.stat().st_size == meta_by_name.get("Posts.xml") == exp.get("Posts.xml", {}).get("size")
    checks["posthistory_size_matches_listing"] = ph_path.is_file() and ph_path.stat().st_size == meta_by_name.get("PostHistory.xml") == exp.get("PostHistory.xml", {}).get("size")
    checks["posthistory_extracted_hash_recorded"] = bool(exp.get("PostHistory.xml", {}).get("sha256"))
    checks["posts_extracted_hash_recorded"] = bool(exp.get("Posts.xml", {}).get("sha256"))
    # The 7z was deleted after extraction; archive payload SHA layers remain recorded in results.
    archive_7z = root / "scratch" / "download" / ARCHIVE_FILENAME
    checks["archive_7z_removed_after_extracted_sha256_verification"] = not archive_7z.exists()

    corpus_verified = all(checks.values())
    out = {
        "checks": checks,
        "corpus_verified": corpus_verified,
        "archive_identity": identity,
        "archive_download_sha256": dl.get("downloaded_sha256"),
        "archive_download_sha1": dl.get("downloaded_sha1"),
        "archive_sha1_matches_metadata": checks["download_archive_sha1_matches_metadata"],
        "archive_members_listed": len(members),
        "archive_member_names": member_names,
        "extracted_files": {
            "Posts.xml": {"size": posts_path.stat().st_size if posts_path.is_file() else None,
                          "recorded_sha256": exp.get("Posts.xml", {}).get("sha256")},
            "PostHistory.xml": {"size": ph_path.stat().st_size if ph_path.is_file() else None,
                                "recorded_sha256": exp.get("PostHistory.xml", {}).get("sha256")},
        },
        "archive_7z_present": archive_7z.exists(),
        "paths": {"posts": "scratch/extracted/Posts.xml", "posthistory": "scratch/extracted/PostHistory.xml"},
    }
    logger.info("Pinned corpus verification: corpus_verified={} failed_checks={}",
                corpus_verified, [k for k, v in checks.items() if not v])
    return out


# -----------------------------------------------------------------------------
# STEP 3: Posts scan with checkpoint
# -----------------------------------------------------------------------------

def posts_scan_settings_hash(convention: str, snapshot: int) -> str:
    return settings_hash({
        "stage": "stage1_posts",
        "convention": convention,
        "snapshot": snapshot,
        "archive_sha256": read_download_sha256_optional(),
        "numpy": np.__version__,
    })


def read_download_sha256_optional() -> str | None:
    # Kept local to avoid coupling; callers may pass the known value through meta checks anyway.
    return None


def stage1_checkpoint_dir(root: Path, branch: str = "checkpoints") -> Path:
    return root / branch


def load_or_run_stage1(root: Path, convention: str, snapshot: int, *, force: bool = False,
                       checkpoint_branch: str = "checkpoints") -> dict:
    """Stream Posts.xml (or load checkpoint) and return eligible question arrays + meta."""
    from scan import scan_posts_full

    ckpt_dir = stage1_checkpoint_dir(root, checkpoint_branch)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    npz_path = ckpt_dir / "stage1_posts.npz"
    meta_path = ckpt_dir / "stage1_meta.json"
    vocab_path = ckpt_dir / "vocab.json"
    captured_path = ckpt_dir / "stage1_captured.json"
    expected_hash = settings_hash({
        "stage": "stage1",
        "convention": convention,
        "snapshot": snapshot,
        "archive_size": ARCHIVE_SIZE,
        "archive_sha1": ARCHIVE_SHA1,
        "numpy": np.__version__,
    })
    if not force and npz_path.exists() and meta_path.exists() and vocab_path.exists():
        meta = read_json(meta_path)
        if meta.get("settings_hash") == expected_hash and meta.get("convention") == convention:
            logger.info("Loading stage1 Posts checkpoint {}", npz_path)
            with np.load(npz_path, allow_pickle=False) as z:
                arrays = {k: z[k] for k in z.files}
            vocab = read_json(vocab_path)
            captured = read_json(captured_path) if captured_path.exists() else {}
            return {"arrays": arrays, "vocab": vocab, "captured": captured, "meta": meta,
                    "loaded_from_checkpoint": True}

    posts_path = root / "scratch" / "extracted" / "Posts.xml"
    logger.info("Stage 1: streaming Posts.xml convention={} snapshot={}", convention, snapshot)
    t0 = time.time()
    res = scan_posts_full(str(posts_path), convention, snapshot,
                          capture_ids={CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID})
    logger.info("Stage 1 finished in {:.1f}s: eligible_questions={} weekday={} weekend={} missing_owner={} tags={}",
                time.time() - t0, res["n"], res["meta"]["weekday_count"], res["meta"]["weekend_count"],
                res["meta"]["missing_owner_count"], res["meta"]["distinct_tags"])
    arrays = {k: res[k] for k in ("qids", "ts", "is_weekend", "owner", "tag_offsets", "tag_ids",
                                  "raw", "code", "outside", "prose")}
    meta = dict(res["meta"])
    meta.update({"settings_hash": expected_hash, "convention": convention, "snapshot": snapshot,
                 "captured_ids": sorted(res["captured"].keys()),
                 "loaded_from_checkpoint": False})
    np.savez_compressed(npz_path, **arrays)
    write_json(meta_path, meta)
    write_json(vocab_path, res["vocab"])
    write_json(captured_path, res["captured"])
    return {"arrays": arrays, "vocab": res["vocab"], "captured": res["captured"], "meta": meta,
            "loaded_from_checkpoint": False}


def select_audit_ids(qids: np.ndarray, single_mask: np.ndarray, seed: int, n: int) -> list[int]:
    """Sort single-body-revision question ids by SHA-256('<seed>:<Id>') and take first n."""
    cand = qids[single_mask].tolist()
    keyed = [(hashlib.sha256(f"{seed}:{i}".encode("ascii")).hexdigest(), int(i)) for i in cand]
    keyed.sort(key=lambda kv: kv[0])
    return [i for _, i in keyed[:n]]


# -----------------------------------------------------------------------------
# STEP 4-5: PostHistory join, body-revision flags, render edited initial bodies
# -----------------------------------------------------------------------------

def _render_worker(args: tuple[np.ndarray, list[str], str]) -> dict:
    """Spawn-safe worker: render a chunk of initial Markdown texts and count them."""
    # Worker imports its own environment (spawn does not inherit loguru state).
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    idx, texts, convention = args
    from measures import count_html, make_markdown_renderer
    render = make_markdown_renderer()
    raw = np.empty(len(texts), dtype=np.int32)
    code = np.empty(len(texts), dtype=np.int32)
    outside = np.empty(len(texts), dtype=np.int32)
    prose = np.empty(len(texts), dtype=np.int32)
    for j, txt in enumerate(texts):
        html = render(txt or "")
        m = count_html(html, convention=convention)
        raw[j] = int(m["raw"]); code[j] = int(m["code"])
        outside[j] = int(m["outside"]); prose[j] = int(m["prose"])
    return {"idx": idx, "raw": raw, "code": code, "outside": outside, "prose": prose}


def _render_many(indices: np.ndarray, texts: list[str], convention: str, workers: int = 2) -> dict:
    """Render edited bodies using at most `workers` spawned processes with typed progress."""
    n = len(indices)
    out_raw = np.empty(n, dtype=np.int32)
    out_code = np.empty(n, dtype=np.int32)
    out_outside = np.empty(n, dtype=np.int32)
    out_prose = np.empty(n, dtype=np.int32)
    if n == 0:
        return {"raw": out_raw, "code": out_code, "outside": out_outside, "prose": out_prose}
    if n < 2000 and workers <= 1:
        from measures import count_html, make_markdown_renderer
        render = make_markdown_renderer()
        for j, (i, txt) in enumerate(zip(indices.tolist(), texts)):
            m = count_html(render(txt or ""), convention=convention)
            out_raw[j] = m["raw"]; out_code[j] = m["code"]; out_outside[j] = m["outside"]; out_prose[j] = m["prose"]
        return {"raw": out_raw, "code": out_code, "outside": out_outside, "prose": out_prose}

    # Chunk small enough for bounded pickling and observable progress.
    chunk_target = max(256, min(16000, n // max(4 * workers, 1)))
    chunks = []
    for start in range(0, n, chunk_target):
        stop = min(n, start + chunk_target)
        chunks.append((indices[start:stop], [texts[k] for k in range(start, stop)]))
    results = []
    try:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor, as_completed
        used_parallel = True
        with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as pool:
            futs = [pool.submit(_render_worker, (idx, txts, convention)) for idx, txts in chunks]
            for fut in as_completed(futs):
                results.append(fut.result())
    except Exception as exc:  # fallback only; deterministic sequential result must match
        logger.warning("Parallel render failed ({}); falling back to sequential render", exc)
        used_parallel = False
        from measures import count_html, make_markdown_renderer
        render = make_markdown_renderer()
        for idx_arr, txts in chunks:
            rr = np.empty(len(txts), dtype=np.int32); cc = np.empty(len(txts), dtype=np.int32)
            oo = np.empty(len(txts), dtype=np.int32); pp = np.empty(len(txts), dtype=np.int32)
            for j, txt in enumerate(txts):
                m = count_html(render(txt or ""), convention=convention)
                rr[j] = m["raw"]; cc[j] = m["code"]; oo[j] = m["outside"]; pp[j] = m["prose"]
            results.append({"idx": idx_arr, "raw": rr, "code": cc, "outside": oo, "prose": pp})

    # Assign each result by original position (results carry indices); array positions are local chunk indices,
    # so rebuild from concatenated chunks in deterministic chunk order using an index lookup built once.
    # Simpler: each worker returns its chunk-local order; we need identify positions. Use dict position -> chunk.
    # Instead of recomputing arrays in submission order, map via returned idx values.
    pos_lookup = None
    # We store chunks in deterministic order and can match returned idx arrays directly to original indices.
    # Rebuild output arrays by scanning returned idx arrays; assembly uses original-index locate via searchsorted.
    order = np.argsort(indices) if n > 1 else np.array([0])
    sorted_indices = indices[order]
    for res in results:
        idx_arr = np.asarray(res["idx"], dtype=np.int64)
        # worker preserves idx order; find each idx in indices via position map
        # indices is the subset-ordered np array; build mapping once lazily
        if pos_lookup is None:
            pos_lookup = {int(v): k for k, v in enumerate(indices.tolist())}
        for j in range(len(idx_arr)):
            k = pos_lookup[int(idx_arr[j])]
            out_raw[k] = res["raw"][j]; out_code[k] = res["code"][j]
            out_outside[k] = res["outside"][j]; out_prose[k] = res["prose"][j]
    return {"raw": out_raw, "code": out_code, "outside": out_outside, "prose": out_prose,
            "parallel": bool(used_parallel), "chunks": len(chunks)}


def run_stage3(root: Path, stage1: dict, convention: str, seed: int, audit_n: int, *,
               force: bool = False, checkpoint_branch: str = "checkpoints") -> tuple[dict, dict | None]:
    """Join PostHistory type-2 texts, choose body-edit types, route and render edited initial bodies."""
    from scan import scan_posthistory_full, body_edit_types_from_diagnostics

    ckpt_dir = stage1_checkpoint_dir(root, checkpoint_branch)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    npz_path = ckpt_dir / "stage3_final.npz"
    meta_path = ckpt_dir / "stage3_meta.json"
    audit_texts_path = ckpt_dir / "audit_texts.json"
    expected_hash = settings_hash({
        "stage": "stage3",
        "convention": convention,
        "snapshot": SNAPSHOT,
        "seed": seed,
        "archive_size": ARCHIVE_SIZE,
        "archive_sha1": ARCHIVE_SHA1,
        "numpy": np.__version__,
        "markdown": _markdown_version(),
    })
    if not force and npz_path.exists() and meta_path.exists():
        meta = read_json(meta_path)
        if meta.get("settings_hash") == expected_hash and meta.get("convention") == convention:
            logger.info("Loading stage3 final-measures checkpoint {}", npz_path)
            with np.load(npz_path, allow_pickle=False) as z:
                arrs = {k: z[k] for k in z.files}
            audit_texts = read_json(audit_texts_path) if audit_texts_path.exists() else None
            return {"arrays": arrs, "meta": meta, "loaded_from_checkpoint": True}, audit_texts

    posts_path = root / "scratch" / "extracted" / "Posts.xml"
    ph_path = root / "scratch" / "extracted" / "PostHistory.xml"
    qids = stage1["arrays"]["qids"]
    n = int(qids.shape[0])
    qid_str_to_idx = {str(int(q)): i for i, q in enumerate(qids.tolist())}

    logger.info("Stage 2: streaming PostHistory.xml for {} question post ids", n)
    t0 = time.time()
    ph = scan_posthistory_full(str(ph_path), qid_str_to_idx, n)
    logger.info("Stage 2 finished in {:.1f}s: rows={} rows_for_question_postids={} type2_rows={}",
                time.time() - t0, ph["meta"]["rows_total"], ph["meta"]["rows_for_question_postids"],
                ph["meta"]["type2_rows_for_questions"])

    body_types, edit_diagnostics = body_edit_types_from_diagnostics(
        ph["type_mask"], ph["meta"]["type_counts_question_rows"],
        ph["meta"]["type_text_nonempty_question_rows"], ph["meta"]["type_text_len_sum_question_rows"])
    logger.info("Body-edit type policy: body_types={} unexpected_type_diagnostics={}", sorted(body_types), edit_diagnostics)

    has_type2 = ph["has_type2"].astype(bool)
    has5 = np.zeros(n, dtype=bool); has8 = np.zeros(n, dtype=bool); has24 = np.zeros(n, dtype=bool)
    has_edit = np.zeros(n, dtype=bool)
    body_bits = sorted(body_types)
    for i, m in enumerate(ph["type_mask"]):
        if m & (1 << 5): has5[i] = True
        if m & (1 << 8): has8[i] = True
        if m & (1 << 24): has24[i] = True
        for t in body_bits:
            if (m >> t) & 1:
                has_edit[i] = True
                break

    edited_mask = has_type2 & has_edit
    single_mask = has_type2 & ~has_edit
    fallback_mask = ~has_type2
    edited_idx = np.flatnonzero(edited_mask)
    edited_texts = [ph["initial_text"][i] for i in edited_idx.tolist()]
    if any(not isinstance(t, str) for t in edited_texts):
        missing = [int(i) for i, t in zip(edited_idx.tolist(), edited_texts) if not isinstance(t, str)]
        raise RuntimeError(f"edited questions without a type2 initial text: {missing[:10]}")

    logger.info("Routing counts: rendered_edited={} single_body_revision={} fallback_no_type2={} "
                "has5={} has8={} has24={} repeated_type2_questions={}",
                int(edited_mask.sum()), int(single_mask.sum()), int(fallback_mask.sum()),
                int(has5.sum()), int(has8.sum()), int(has24.sum()), int((ph["n_type2"] > 1).sum()))

    # Collect initial texts for the SHA-ordered audit sample before releasing all texts.
    audit_ids = select_audit_ids(qids, single_mask, seed, audit_n)
    audit_texts = {}
    for aid in audit_ids:
        idx = qid_str_to_idx.get(str(aid))
        if idx is not None and isinstance(ph["initial_text"][idx], str):
            audit_texts[str(aid)] = ph["initial_text"][idx]

    raw_final = stage1["arrays"]["raw"].astype(np.int32).copy()
    code_final = stage1["arrays"]["code"].astype(np.int32).copy()
    outside_final = stage1["arrays"]["outside"].astype(np.int32).copy()
    prose_final = stage1["arrays"]["prose"].astype(np.int32).copy()

    t_render0 = time.time()
    res = _render_many(edited_idx, edited_texts, convention, workers=2)
    logger.info("Rendered {} edited initial bodies in {:.1f}s (parallel={} chunks={})",
                len(edited_idx), time.time() - t_render0, res.get("parallel"), res.get("chunks"))
    raw_final[edited_idx] = res["raw"]; code_final[edited_idx] = res["code"]
    outside_final[edited_idx] = res["outside"]; prose_final[edited_idx] = res["prose"]

    raw_final = raw_final.astype(np.int32); code_final = code_final.astype(np.int32)
    outside_final = outside_final.astype(np.int32); prose_final = prose_final.astype(np.int32)
    if not np.array_equal(raw_final, code_final + outside_final):
        raise RuntimeError("final measures violate raw == code + outside")
    if np.any(raw_final < 0) or np.any(code_final < 0) or np.any(outside_final < 0) or np.any(prose_final < 0):
        raise RuntimeError("final measures have negative values")
    share_final = np.full(n, np.nan, dtype=np.float64)
    pos = raw_final > 0
    share_final[pos] = code_final[pos].astype(np.float64) / raw_final[pos].astype(np.float64)
    if np.any(share_final[pos] < 0.0) or np.any(share_final[pos] > 1.0):
        raise RuntimeError("share outside [0,1]")

    route = np.zeros(n, dtype=np.uint8)  # 0 fallback, 1 single-body revision HTML, 2 rendered edited initial
    route[single_mask] = 1
    route[edited_mask] = 2

    # Release the large initial-text list; all audit texts are retained in a small dict.
    del ph["initial_text"]; del ph["type_mask"]; del edited_texts; gc.collect()

    arrays = {
        "raw": raw_final, "code": code_final, "outside": outside_final, "prose": prose_final,
        "share": share_final, "route": route,
        "has_type2": has_type2.astype(np.uint8), "has_edit": has_edit.astype(np.uint8),
        "has5": has5.astype(np.uint8), "has8": has8.astype(np.uint8), "has24": has24.astype(np.uint8),
        "n_type2": ph["n_type2"].astype(np.int32), "type2_lowest_id": ph["type2_lowest_id"].astype(np.int64),
    }
    meta = {
        "settings_hash": expected_hash, "convention": convention, "snapshot": SNAPSHOT, "seed": seed,
        "posthistory_scan": ph["meta"],
        "body_edit_types": sorted(int(t) for t in body_types),
        "unexpected_type_diagnostics": edit_diagnostics,
        "route_counts": {
            "rendered_initial_markdown": int(edited_mask.sum()),
            "posts_body_single_body_revision": int(single_mask.sum()),
            "fallback_posts_body_no_type2": int(fallback_mask.sum()),
        },
        "flags": {"has_type2_questions": int(has_type2.sum()), "has_type5_questions": int(has5.sum()),
                  "has_type8_questions": int(has8.sum()), "has_type24_questions": int(has24.sum()),
                  "any_body_edit_questions": int(has_edit.sum()),
                  "repeated_type2_questions": int((ph["n_type2"] > 1).sum()),
                  "repeated_type2_rows_extra": int((ph["n_type2"] - 1).clip(min=0).sum())},
        "fallback_count": int(fallback_mask.sum()),
        "raw_zero_count": int((raw_final == 0).sum()),
        "share_defined_count": int(pos.sum()),
        "rendered_parallel": bool(res.get("parallel")),
        "rendered_chunks": int(res.get("chunks", 0)),
        "audit_ids_generated": audit_ids,
        "audit_texts_count": len(audit_texts),
        "elapsed_s": round(time.time() - t0, 2),
        "loaded_from_checkpoint": False,
    }
    np.savez_compressed(npz_path, **arrays)
    write_json(meta_path, meta)
    write_json(audit_texts_path, audit_texts)
    return {"arrays": arrays, "meta": meta, "audit_ids": audit_ids,
            "loaded_from_checkpoint": False}, audit_texts
