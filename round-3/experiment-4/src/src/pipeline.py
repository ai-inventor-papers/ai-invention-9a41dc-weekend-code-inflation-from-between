#!/usr/bin/env python3
"""JSON/provenance utilities, edited-body rendering, stage checkpoints, and stage3 construction.

Adapted from the pinned-slice dependency pipeline.py so every cache key includes the analysed
release item and its archive SHA-1; block_only routing/rendering rules are preserved verbatim.
"""
from __future__ import annotations

import gc
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from loguru import logger

from config import CHECKPOINTS, CUTOFF, MEASURES, RESULTS, ROOT, ROUTE_NAMES, SEED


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
    if isinstance(obj, np.integer):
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
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def sample_fingerprint(ids) -> str:
    """SHA-256 of ids sorted ascending and joined by newline (no trailing newline)."""
    vals = sorted(int(v) for v in ids)
    joined = "\n".join(str(v) for v in vals)
    return hashlib.sha256(joined.encode("ascii")).hexdigest()


def settings_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(jsonable(payload), sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()


def _markdown_version() -> str:
    try:
        import markdown as _md
        return getattr(_md, "__version__", "unknown")
    except Exception:  # pragma: no cover
        return "unknown"


def environment_record() -> dict:
    try:
        import lxml
        import py7zr
        import requests
        lxml_v = getattr(lxml, "__version__", "unknown")
        py7zr_v = getattr(py7zr, "__version__", "unknown")
        requests_v = getattr(requests, "__version__", "unknown")
    except Exception:
        lxml_v = py7zr_v = requests_v = "unavailable"
    return {
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "markdown": _markdown_version(),
        "lxml": lxml_v,
        "py7zr": py7zr_v,
        "requests": requests_v,
    }


# -----------------------------------------------------------------------------
# Audit sample selection (SHA-ordered, fold k=1)
# -----------------------------------------------------------------------------

def select_audit_ids(qids: np.ndarray, single_mask: np.ndarray, seed: int, n: int) -> list[int]:
    """Sort single-body-revision question ids by SHA-256('<seed>:<Id>') and take first n."""
    cand = qids[single_mask].tolist()
    keyed = [(hashlib.sha256(f"{seed}:{i}".encode("ascii")).hexdigest(), int(i)) for i in cand]
    keyed.sort(key=lambda kv: kv[0])
    return [i for _, i in keyed[:n]]


def sha_key_fingerprint(ids: list[int]) -> str:
    """SHA-256 over sorted audit ids joined by newlines (sample definition for the audit subset)."""
    joined = "\n".join(str(i) for i in sorted(int(x) for x in ids))
    return hashlib.sha256(joined.encode("ascii")).hexdigest()


# -----------------------------------------------------------------------------
# Spawn-safe rendering of edited initial Markdown bodies (block_only)
# -----------------------------------------------------------------------------

def _render_worker(args: tuple[np.ndarray, list[str], str]) -> dict:
    """Spawn-safe worker: render a chunk of initial Markdown texts and count them."""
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


def render_many(indices: np.ndarray, texts: list[str], convention: str, workers: int = 2) -> dict:
    """Render edited bodies using at most `workers` spawned processes."""
    n = len(indices)
    out_raw = np.empty(n, dtype=np.int32)
    out_code = np.empty(n, dtype=np.int32)
    out_outside = np.empty(n, dtype=np.int32)
    out_prose = np.empty(n, dtype=np.int32)
    if n == 0:
        return {"raw": out_raw, "code": out_code, "outside": out_outside, "prose": out_prose,
                "parallel": False, "chunks": 0}
    if n < 2000 and workers <= 1:
        from measures import count_html, make_markdown_renderer
        render = make_markdown_renderer()
        for j, (i, txt) in enumerate(zip(indices.tolist(), texts)):
            m = count_html(render(txt or ""), convention=convention)
            out_raw[j] = m["raw"]; out_code[j] = m["code"]; out_outside[j] = m["outside"]; out_prose[j] = m["prose"]
        return {"raw": out_raw, "code": out_code, "outside": out_outside, "prose": out_prose,
                "parallel": False, "chunks": 1}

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
    except Exception as exc:  # noqa: BLE001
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

    pos_lookup = {int(v): k for k, v in enumerate(indices.tolist())}
    for res in results:
        idx_arr = np.asarray(res["idx"], dtype=np.int64)
        for j in range(len(idx_arr)):
            k = pos_lookup[int(idx_arr[j])]
            out_raw[k] = res["raw"][j]; out_code[k] = res["code"][j]
            out_outside[k] = res["outside"][j]; out_prose[k] = res["prose"][j]
    return {"raw": out_raw, "code": out_code, "outside": out_outside, "prose": out_prose,
            "parallel": bool(used_parallel), "chunks": len(chunks)}


# -----------------------------------------------------------------------------
# Slice checkpoints
# -----------------------------------------------------------------------------

def slice_dir(slice_item: str) -> Path:
    return CHECKPOINTS / slice_item


def stage1_settings_hash(slice_item: str, archive_sha1: str, convention: str) -> str:
    return settings_hash({
        "stage": "stage1",
        "slice_item": slice_item,
        "archive_sha1": archive_sha1,
        "convention": convention,
        "cutoff": int(CUTOFF),
        "numpy": np.__version__,
    })


def stage3_settings_hash(slice_item: str, archive_sha1: str, convention: str, seed: int, audit_n: int) -> str:
    return settings_hash({
        "stage": "stage3",
        "slice_item": slice_item,
        "archive_sha1": archive_sha1,
        "convention": convention,
        "cutoff": int(CUTOFF),
        "seed": int(seed),
        "audit_n": int(audit_n),
        "numpy": np.__version__,
        "markdown": _markdown_version(),
    })


STAGE1_ARRAY_KEYS = ("qids", "ts", "is_weekend", "owner", "tag_offsets", "tag_ids",
                     "raw", "code", "outside", "prose")
STAGE3_ARRAY_KEYS = ("raw", "code", "outside", "prose", "share", "route",
                     "has_type2", "has_edit", "has5", "has8", "has24", "n_type2", "type2_lowest_id")


def save_stage1_checkpoint(slice_item: str, archive_sha1: str, convention: str, stage1: dict) -> None:
    d = slice_dir(slice_item)
    d.mkdir(parents=True, exist_ok=True)
    arrays = {k: stage1["arrays"][k] for k in STAGE1_ARRAY_KEYS}
    np.savez_compressed(d / "stage1.npz", **arrays)
    meta = dict(stage1["meta"])
    meta.update({
        "settings_hash": stage1_settings_hash(slice_item, archive_sha1, convention),
        "slice_item": slice_item, "archive_sha1": archive_sha1,
        "convention": convention, "cutoff": int(CUTOFF),
        "captured_ids": sorted(int(k) for k in stage1.get("captured", {}).keys()),
        "loaded_from_checkpoint": False,
    })
    write_json(d / "stage1_meta.json", meta)
    write_json(d / "vocab.json", stage1["vocab"])
    write_json(d / "captured.json", stage1.get("captured", {}))
    logger.info("Saved stage1 checkpoint for {}: arrays={} bytes on disk", slice_item,
                (d / "stage1.npz").stat().st_size)


def load_stage1_checkpoint(slice_item: str, archive_sha1: str, convention: str) -> dict | None:
    d = slice_dir(slice_item)
    npz_p, meta_p, vocab_p, cap_p = d / "stage1.npz", d / "stage1_meta.json", d / "vocab.json", d / "captured.json"
    if not (npz_p.exists() and meta_p.exists() and vocab_p.exists()):
        return None
    try:
        meta = read_json(meta_p)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Unreadable stage1 meta for {}: {}", slice_item, exc)
        return None
    if meta.get("settings_hash") != stage1_settings_hash(slice_item, archive_sha1, convention):
        return None
    with np.load(npz_p, allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files}
    vocab = read_json(vocab_p)
    captured_raw = read_json(cap_p) if cap_p.exists() else {}
    captured = {int(k): v for k, v in captured_raw.items()}
    meta["loaded_from_checkpoint"] = True
    return {"arrays": arrays, "vocab": vocab, "captured": captured, "meta": meta,
            "loaded_from_checkpoint": True}


def save_stage3_checkpoint(slice_item: str, archive_sha1: str, convention: str, seed: int,
                           audit_n: int, stage3: dict, audit_texts: dict) -> None:
    d = slice_dir(slice_item)
    d.mkdir(parents=True, exist_ok=True)
    arrays = {k: stage3["arrays"][k] for k in STAGE3_ARRAY_KEYS}
    np.savez_compressed(d / "stage3.npz", **arrays)
    meta = dict(stage3["meta"])
    meta.update({
        "settings_hash": stage3_settings_hash(slice_item, archive_sha1, convention, seed, audit_n),
        "slice_item": slice_item, "archive_sha1": archive_sha1,
        "convention": convention, "cutoff": int(CUTOFF), "seed": int(seed), "audit_n": int(audit_n),
        "loaded_from_checkpoint": False,
    })
    write_json(d / "stage3_meta.json", meta)
    write_json(d / "audit_texts.json", audit_texts)
    logger.info("Saved stage3 checkpoint for {}: arrays={} bytes on disk", slice_item,
                (d / "stage3.npz").stat().st_size)


def load_stage3_checkpoint(slice_item: str, archive_sha1: str, convention: str, seed: int,
                           audit_n: int) -> tuple[dict | None, dict | None]:
    d = slice_dir(slice_item)
    npz_p, meta_p, aud_p = d / "stage3.npz", d / "stage3_meta.json", d / "audit_texts.json"
    if not (npz_p.exists() and meta_p.exists()):
        return None, None
    try:
        meta = read_json(meta_p)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Unreadable stage3 meta for {}: {}", slice_item, exc)
        return None, None
    if meta.get("settings_hash") != stage3_settings_hash(slice_item, archive_sha1, convention, seed, audit_n):
        return None, None
    with np.load(npz_p, allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files}
    audit_texts = read_json(aud_p) if aud_p.exists() else None
    meta["loaded_from_checkpoint"] = True
    return {"arrays": arrays, "meta": meta, "loaded_from_checkpoint": True}, audit_texts


# -----------------------------------------------------------------------------
# Stage 3: body-revision policy, routing, edited-body render, final measures
# -----------------------------------------------------------------------------

def build_stage3_from_scan(stage1: dict, ph: dict, convention: str, seed: int,
                           audit_n: int, slice_item: str, archive_sha1: str) -> tuple[dict, dict]:
    """Join PostHistory scan results with Posts scan: choose body-edit types, route and render."""
    from scan import body_edit_types_from_diagnostics

    qids = stage1["arrays"]["qids"]
    n = int(qids.shape[0])
    qid_str_to_idx = {str(int(q)): i for i, q in enumerate(qids.tolist())}

    body_types, edit_diagnostics = body_edit_types_from_diagnostics(
        ph["meta"]["type_text_nonempty_question_rows"],
        ph["meta"]["type_text_len_sum_question_rows"],
        ph["meta"]["type_counts_question_rows"],
    )
    logger.info("Body-edit type policy: body_types={} unexpected_type_diagnostics={}",
                sorted(body_types), edit_diagnostics)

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
    missing_texts = [int(i) for i, t in zip(edited_idx.tolist(), edited_texts) if not isinstance(t, str)]
    if missing_texts:
        raise RuntimeError(f"edited questions without a type2 initial text: {missing_texts[:10]}")

    logger.info("Routing counts: rendered_edited={} single_body_revision={} fallback_no_type2={} "
                "has5={} has8={} has24={} repeated_type2_questions={}",
                int(edited_mask.sum()), int(single_mask.sum()), int(fallback_mask.sum()),
                int(has5.sum()), int(has8.sum()), int(has24.sum()), int((ph["n_type2"] > 1).sum()))

    # Audit sample ids (SHA-ordered single-body-revision list) and retained initial texts.
    audit_ids = select_audit_ids(qids, single_mask, seed, audit_n)
    audit_texts: dict[str, str] = {}
    for aid in audit_ids:
        idx = qid_str_to_idx.get(str(aid))
        if idx is not None and isinstance(ph["initial_text"][idx], str):
            audit_texts[str(aid)] = ph["initial_text"][idx]

    raw_final = stage1["arrays"]["raw"].astype(np.int32).copy()
    code_final = stage1["arrays"]["code"].astype(np.int32).copy()
    outside_final = stage1["arrays"]["outside"].astype(np.int32).copy()
    prose_final = stage1["arrays"]["prose"].astype(np.int32).copy()

    t_render0 = time.time()
    res = render_many(edited_idx, edited_texts, convention, workers=2)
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

    route = np.zeros(n, dtype=np.uint8)
    route[single_mask] = 1
    route[edited_mask] = 2

    del ph["initial_text"]; del ph["type_mask"]; del edited_texts; gc.collect()

    arrays = {
        "raw": raw_final, "code": code_final, "outside": outside_final, "prose": prose_final,
        "share": share_final, "route": route,
        "has_type2": has_type2.astype(np.uint8), "has_edit": has_edit.astype(np.uint8),
        "has5": has5.astype(np.uint8), "has8": has8.astype(np.uint8), "has24": has24.astype(np.uint8),
        "n_type2": ph["n_type2"].astype(np.int32), "type2_lowest_id": ph["type2_lowest_id"].astype(np.int64),
    }
    meta = {
        "settings_hash": stage3_settings_hash(slice_item, archive_sha1, convention, seed, audit_n),
        "slice_item": slice_item, "archive_sha1": archive_sha1,
        "convention": convention, "cutoff": int(CUTOFF), "seed": int(seed), "audit_n": int(audit_n),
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
        "elapsed_s": None,
        "loaded_from_checkpoint": False,
    }
    return {"arrays": arrays, "meta": meta, "audit_ids": audit_ids}, audit_texts


def assert_stage_invariants(stage1: dict, stage3: dict) -> None:
    a1 = stage1["arrays"]; a3 = stage3["arrays"]
    n = int(a1["qids"].shape[0])
    wk = int(a1["is_weekend"].astype(bool).sum())
    if n != int(a1["ts"].shape[0]) or n != int(a1["owner"].shape[0]) or n != int(a3["raw"].shape[0]):
        raise RuntimeError("array lengths differ across stage arrays")
    if (n - wk) != int(stage1["meta"]["weekday_count"]) or wk != int(stage1["meta"]["weekend_count"]):
        raise RuntimeError("weekday/weekend counts inconsistent with meta")
    if wk + (n - wk) != n:
        raise RuntimeError("weekday+weekend != eligible count")
    if not np.array_equal(a3["raw"], a3["code"] + a3["outside"]):
        raise RuntimeError("raw != code + outside in final measures")
    if np.any(a3["raw"] < 0) or np.any(a3["code"] < 0) or np.any(a3["outside"] < 0) or np.any(a3["prose"] < 0):
        raise RuntimeError("negative measure values")
    pos = a3["raw"] > 0
    sh = a3["share"][pos]
    if np.any(sh < 0.0) or np.any(sh > 1.0):
        raise RuntimeError("defined share outside [0,1]")
    if np.any(np.isnan(a3["share"][pos])):
        raise RuntimeError("NaN share for raw>0")
    rc = stage3["meta"]["route_counts"]
    if sum(rc.values()) != n:
        raise RuntimeError("route counts do not sum to eligible count")
    missing_owner = int((a1["owner"] < 0).sum())
    if missing_owner != int(stage1["meta"]["missing_owner_count"]):
        raise RuntimeError("missing owner count inconsistent")
