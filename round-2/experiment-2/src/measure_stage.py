"""Phase 3: compute as-posted body measures in resumable chunks.

Route selection per question:
* single_body_revision == True (the only counted body revision {2,5,8} is type 2):
  measure archived Posts.Body HTML directly.
* otherwise, if a type-2 Initial Body revision exists: render its raw Markdown
  with Python-Markdown extensions=['fenced_code'] and measure the rendered HTML.
* otherwise (no type-2 revision): fall back to Posts.Body HTML and set
  fallback_flag=True.

Each chunk of chunk_size questions is written to checkpoints/measure_chunks as a
parquet file plus a meta JSON carrying the pipeline/config signature.  A resumed
run with the same signature and question boundaries loads finished chunks and
computes only the missing ones.  The concatenated full measure table is written
to results/question_measures.parquet.
"""

from __future__ import annotations

import gc
import json
import os
import time
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import psutil

from text_measures import measure_html, render_markdown


def rss_gb() -> float:
    return float(psutil.Process().memory_info().rss) / 1e9


MEASURE_COLUMNS = [
    "qid", "owner_id", "creation_epoch", "creation_epoch_us", "is_weekend",
    "tags_json", "raw_chars", "code_chars", "outside_chars", "prose_words",
    "code_share", "body_route", "fallback_flag", "single_body_revision",
    "body_revision_count", "measure_error",
]


def _chunk_paths(chunk_dir: Path, start: int, end: int) -> tuple[Path, Path]:
    stem = f"chunk_{start:06d}_{end:06d}"
    return chunk_dir / f"{stem}.parquet", chunk_dir / f"{stem}.meta.json"


def _chunk_meta_valid(meta_path: Path, parquet_path: Path, signature: str,
                      start: int, end: int) -> bool:
    if not meta_path.exists() or not parquet_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text())
    except Exception:
        return False
    return (
        meta.get("signature") == signature
        and int(meta.get("start", -1)) == start
        and int(meta.get("end", -1)) == end
        and int(meta.get("n_rows", -1)) == (end - start)
    )


def _build_chunk_frame(qids, owners, epoch_us, weekend, tags, body, initial_text,
                       single, has_type2, revcount, start: int, end: int) -> tuple[pd.DataFrame, int, list]:
    qid_c: list[int] = []
    owner_c: list[int] = []
    epoch_us_c: list[int] = []
    weekend_c: list[bool] = []
    tags_c: list[str] = []
    raw_c: list[int] = []
    code_c: list[int] = []
    outside_c: list[int] = []
    prose_c: list[int] = []
    share_c: list[float] = []
    route_c: list[str] = []
    fallback_c: list[bool] = []
    single_c: list[bool] = []
    rev_c: list[int] = []
    error_c: list[bool] = []
    measure_errors = 0
    error_rows: list[dict] = []

    for i in range(start, end):
        is_single = bool(single[i])
        has_t2 = bool(has_type2[i])
        if is_single:
            html = body[i]
            route = "posts_body_single_body_revision"
            fallback = False
        elif has_t2:
            txt = initial_text[i] if initial_text[i] is not None else ""
            html = render_markdown(txt)
            route = "rendered_initial_markdown"
            fallback = False
        else:
            html = body[i]
            route = "posts_body_fallback"
            fallback = True

        err = False
        try:
            m = measure_html(html)
            raw = int(m.raw_chars)
            code = int(m.code_chars)
            outside = int(m.outside_chars)
            prose = int(m.prose_words)
            share = float(m.code_share) if m.code_share is not None else float("nan")
        except Exception as exc:
            err = True
            route = "measure_error"
            fallback = False
            measure_errors += 1
            raw = 0
            code = 0
            outside = 0
            prose = 0
            share = float("nan")
            msg = {"qid": int(qids[i]), "route": route, "error": f"{type(exc).__name__}: {exc}"}
            error_rows.append(msg)
            if len(error_rows) <= 50:
                # caller logs via returned error_rows; avoid flooding logs here
                pass

        qid_c.append(int(qids[i]))
        owner_val = int(owners[i])
        owner_c.append(owner_val if owner_val > 0 else -1)
        epoch_us_c.append(int(epoch_us[i]))
        weekend_c.append(bool(weekend[i]))
        tags_c.append(json.dumps(list(tags[i]), ensure_ascii=False, separators=(",", ":")))
        raw_c.append(raw)
        code_c.append(code)
        outside_c.append(outside)
        prose_c.append(prose)
        share_c.append(share)
        route_c.append(route)
        fallback_c.append(bool(fallback))
        single_c.append(is_single)
        rev_c.append(int(revcount[i]))
        error_c.append(bool(err))

    owner_nullable = pd.array([int(o) if o > 0 else None for o in owner_c], dtype="Int64")
    epoch_sec_c = [e / 1_000_000.0 for e in epoch_us_c]
    df = pd.DataFrame({
        "qid": np.asarray(qid_c, dtype=np.int64),
        "owner_id": owner_nullable,
        "creation_epoch": np.asarray(epoch_sec_c, dtype=np.float64),
        "creation_epoch_us": np.asarray(epoch_us_c, dtype=np.int64),
        "is_weekend": np.asarray(weekend_c, dtype=bool),
        "tags_json": tags_c,
        "raw_chars": np.asarray(raw_c, dtype=np.int64),
        "code_chars": np.asarray(code_c, dtype=np.int64),
        "outside_chars": np.asarray(outside_c, dtype=np.int64),
        "prose_words": np.asarray(prose_c, dtype=np.int64),
        "code_share": np.asarray(share_c, dtype=np.float64),
        "body_route": route_c,
        "fallback_flag": np.asarray(fallback_c, dtype=bool),
        "single_body_revision": np.asarray(single_c, dtype=bool),
        "body_revision_count": np.asarray(rev_c, dtype=np.int32),
        "measure_error": np.asarray(error_c, dtype=bool),
    }, columns=MEASURE_COLUMNS)
    return df, measure_errors, error_rows


def compute_and_write_measures(
    qids: np.ndarray,
    owners: np.ndarray,
    epoch_us: np.ndarray,
    weekend: np.ndarray,
    tags: list,
    body: list,
    initial_text: list,
    single: np.ndarray,
    has_type2: np.ndarray,
    revcount: np.ndarray,
    chunk_size: int,
    checkpoint_dir: Path,
    out_dir: Path,
    signature: str,
    logger=None,
    resume: bool = True,
) -> dict:
    """Compute (or load) measure chunks and write results/question_measures.parquet."""
    n = len(qids)
    chunk_dir = checkpoint_dir / "measure_chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    frames: list[pd.DataFrame] = []
    chunks_info = []
    computed_chunks = 0
    cached_chunks = 0
    total_measure_errors = 0
    all_error_rows: list[dict] = []
    peak_rss = rss_gb()
    t_all = time.time()

    start = 0
    chunk_idx = 0
    while start < n:
        end = min(start + chunk_size, n)
        pq, metap = _chunk_paths(chunk_dir, start, end)
        loaded = False
        if resume and _chunk_meta_valid(metap, pq, signature, start, end):
            try:
                df = pd.read_parquet(pq)
                if len(df) == (end - start) and np.array_equal(df["qid"].to_numpy(), qids[start:end]):
                    loaded = True
                    cached_chunks += 1
                    t_chunk = 0.0
                    chunk_errors = int(df["measure_error"].fillna(False).sum()) if "measure_error" in df else 0
                    total_measure_errors += chunk_errors
                    logger.info(f"measure chunk {start}-{end}: cached rows={len(df)} rss={rss_gb():.2f}GB")
                else:
                    logger.warning(f"measure chunk {start}-{end}: cached qid mismatch; recomputing")
            except Exception as exc:
                logger.warning(f"measure chunk {start}-{end}: unreadable cache ({exc}); recomputing")

        if not loaded:
            t0 = time.time()
            df, errs, err_rows = _build_chunk_frame(
                qids, owners, epoch_us, weekend, tags, body, initial_text,
                single, has_type2, revcount, start, end,
            )
            t_chunk = time.time() - t0
            total_measure_errors += errs
            all_error_rows.extend(err_rows)
            for er in err_rows[:20]:
                logger.error(f"measure error qid={er['qid']} route={er['route']}: {er['error']}")
            tmp = pq.with_suffix(".tmp.parquet")
            df.to_parquet(tmp, index=False)
            os.replace(tmp, pq)
            meta = {
                "signature": signature, "start": int(start), "end": int(end),
                "n_rows": int(len(df)), "measure_errors": int(errs),
                "computed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            metatmp = metap.with_suffix(".tmp.json")
            metatmp.write_text(json.dumps(meta, indent=2))
            os.replace(metatmp, metap)
            computed_chunks += 1
            logger.info(
                f"measure chunk {start}-{end}: computed rows={len(df)} errors={errs} "
                f"elapsed={t_chunk:.1f}s rss={rss_gb():.2f}GB"
            )
        peak_rss = max(peak_rss, rss_gb())
        frames.append(df)
        chunks_info.append({
            "start": int(start), "end": int(end), "rows": int(end - start),
            "cached": bool(loaded), "measure_errors": int(errs if not loaded else chunk_errors),
            "elapsed_seconds": round(float(t_chunk), 2),
        })
        chunk_idx += 1
        start = end

    df_all = pd.concat(frames, ignore_index=True)
    del frames
    gc.collect()
    if len(df_all) != n:
        raise ValueError(f"concatenated measures have {len(df_all)} rows, expected {n}")
    if not np.array_equal(df_all["qid"].to_numpy(), qids):
        raise ValueError("concatenated measure qid order does not match parsed question order")

    out_path = out_dir / "question_measures.parquet"
    tmp_out = out_path.with_suffix(".tmp.parquet")
    df_all.to_parquet(tmp_out, index=False)
    os.replace(tmp_out, out_path)

    arrays = {
        "raw_chars": df_all["raw_chars"].to_numpy(dtype=np.int64),
        "code_chars": df_all["code_chars"].to_numpy(dtype=np.int64),
        "outside_chars": df_all["outside_chars"].to_numpy(dtype=np.int64),
        "prose_words": df_all["prose_words"].to_numpy(dtype=np.int64),
        "code_share": df_all["code_share"].to_numpy(dtype=np.float64),
        "fallback_flag": df_all["fallback_flag"].to_numpy(dtype=bool),
        "measure_error": df_all["measure_error"].to_numpy(dtype=bool),
        "single_body_revision": df_all["single_body_revision"].to_numpy(dtype=bool),
        "body_revision_count": df_all["body_revision_count"].to_numpy(dtype=np.int32),
        "body_route_counts": pd.Series(df_all["body_route"]).value_counts().to_dict(),
    }
    route_counts = {str(k): int(v) for k, v in arrays.pop("body_route_counts").items()}
    del df_all
    gc.collect()

    return {
        "out_path": str(out_path),
        "rows": int(n),
        "arrays": arrays,
        "route_counts": route_counts,
        "fallback_flag_count": int(arrays["fallback_flag"].sum()),
        "measure_error_count": int(total_measure_errors),
        "measure_error_rows_first50": all_error_rows[:50],
        "chunks_info": chunks_info,
        "computed_chunks": computed_chunks,
        "cached_chunks": cached_chunks,
        "chunk_size": int(chunk_size),
        "elapsed_seconds": round(time.time() - t_all, 2),
        "peak_rss_gb": round(float(peak_rss), 3),
    }
