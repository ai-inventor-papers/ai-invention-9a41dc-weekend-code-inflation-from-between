#!/usr/bin/env python3
"""STEP 1 provenance: verify archive.org metadata and download askubuntu.com.7z by Range chunks.

The archive is downloaded into per-chunk part files under scratch/download/parts and then
concatenated in start-offset order.  Every request must return HTTP 200/206 with exactly
the requested byte count; each chunk is retried up to 10 times with exponential backoff.
Final size, SHA-1 (against pinned metadata) and SHA-256 are recorded.  On any metadata
mismatch the download is not started and a provenance failure is reported.
"""
from __future__ import annotations

import json
import os
import posixpath
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from loguru import logger

from src.config import (
    ARCHIVE_BASENAME,
    ARCHIVE_SIZE,
    ARCHIVE_SHA1,
    ARCHIVE_MTIME,
    CHUNK_BYTES,
    DOWNLOAD_DIR,
    DOWNLOAD_FALLBACK_URL,
    ITEM_ID,
    MAX_ATTEMPTS,
    METADATA_ATTEMPTS,
    METADATA_URL,
    N_WORKERS,
    PARTS_DIR,
    RESULTS_DIR,
    ROOT,
)
from src.utils import jsonable, sha1_and_sha256_file, write_json


class ProvenanceFailure(RuntimeError):
    """Raised only by CLI wrappers; library function returns a failure record instead."""


def _norm_mtime(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        return str(int(float(s)))
    except (ValueError, OverflowError):
        return s


def get_metadata(retries: int = METADATA_ATTEMPTS) -> dict:
    """GET archive.org metadata with retries and a 60 s timeout; return parsed JSON or raise."""
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(METADATA_URL, timeout=60)
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001
            last = exc
            logger.warning(f"metadata attempt {attempt}/{retries} failed: {exc}")
            time.sleep(min(30, 2 ** attempt))
    raise RuntimeError(f"archive.org metadata unavailable after {retries} attempts: {last}")


def locate_file_entry(meta: dict, basename: str = ARCHIVE_BASENAME) -> tuple[dict | None, int, list[str]]:
    """Find the metadata entry whose basename equals askubuntu.com.7z; check uniqueness."""
    matches = []
    for f in meta.get("files", []):
        name = str(f.get("name", ""))
        if posixpath.basename(name) == basename:
            matches.append(f)
    if len(matches) != 1:
        return None, len(matches), [str(m.get("name")) for m in matches]
    return matches[0], 1, [str(matches[0].get("name"))]


def verify_metadata_entry(meta: dict) -> dict:
    """Locate and verify size / SHA-1 / mtime of askubuntu.com.7z against pinned constants."""
    entry, match_count, candidate_names = locate_file_entry(meta)
    identity = {
        "identifier": meta.get("metadata", {}).get("identifier", meta.get("identifier")),
        "server": meta.get("server"),
        "dir": meta.get("dir"),
        "workable_servers": meta.get("workable_servers") or [],
        "title": meta.get("metadata", {}).get("title"),
        "publicdate": meta.get("metadata", {}).get("publicdate"),
        "match_count": match_count,
        "candidate_names": candidate_names,
        "expected_basename": ARCHIVE_BASENAME,
        "pinned_size": ARCHIVE_SIZE,
        "pinned_sha1": ARCHIVE_SHA1,
        "pinned_mtime": ARCHIVE_MTIME,
    }
    discrepancies: list[str] = []
    if entry is None:
        discrepancies.append(f"archive metadata has {match_count} entries with basename {ARCHIVE_BASENAME} (need exactly 1): {candidate_names}")
        identity.update({"name": None, "size": None, "mtime": None, "sha1": None,
                         "url": DOWNLOAD_FALLBACK_URL, "metadata_entry": None})
        return {"metadata_ok": False, "discrepancies": discrepancies, "identity": identity, "entry": None}

    name = str(entry.get("name"))
    raw_size = entry.get("size")
    try:
        size = int(str(raw_size).strip())
    except (TypeError, ValueError):
        size = None
    raw_sha1 = entry.get("sha1")
    sha1 = str(raw_sha1).strip().lower() if raw_sha1 is not None else None
    mtime_raw = entry.get("mtime")
    mtime_norm = _norm_mtime(mtime_raw)

    server = meta.get("server") or ""
    directory = meta.get("dir") or ""
    direct_url = f"https://{server}{directory}/{name}" if (server and directory and name) else ""
    identity.update({
        "name": name,
        "size": size,
        "mtime_raw": mtime_raw,
        "mtime": mtime_norm,
        "sha1": sha1,
        "url": direct_url or DOWNLOAD_FALLBACK_URL,
        "fallback_url": DOWNLOAD_FALLBACK_URL,
        "metadata_entry": {
            "name": name,
            "size": raw_size,
            "sha1": raw_sha1,
            "mtime": mtime_raw,
            "md5": entry.get("md5"),
            "crc32": entry.get("crc32"),
            "format": entry.get("format"),
            "source": entry.get("source"),
        },
    })
    if match_count != 1:
        discrepancies.append(f"basename match count {match_count} != 1: {candidate_names}")
    if size != ARCHIVE_SIZE:
        discrepancies.append(f"metadata size {size} != pinned {ARCHIVE_SIZE}")
    if sha1 != ARCHIVE_SHA1.lower():
        discrepancies.append(f"metadata sha1 {sha1} != pinned {ARCHIVE_SHA1}")
    if mtime_norm != ARCHIVE_MTIME:
        discrepancies.append(f"metadata mtime {mtime_raw!r} (normalised {mtime_norm!r}) != pinned {ARCHIVE_MTIME}")
    metadata_ok = len(discrepancies) == 0
    return {"metadata_ok": metadata_ok, "discrepancies": discrepancies, "identity": identity, "entry": entry}


def build_download_urls(identity: dict) -> list[str]:
    """Round-robin list of direct storage-node URLs followed by the archive.org/download fallback."""
    urls: list[str] = []
    name = identity.get("name") or f"{ITEM_ID}/{ARCHIVE_BASENAME}"
    directory = identity.get("dir") or ""
    servers: list[str] = []
    for s in [identity.get("server"), *(identity.get("workable_servers") or [])]:
        if s and s not in servers:
            servers.append(str(s))
    for s in servers:
        if directory and name:
            u = f"https://{s}{directory}/{name}"
            if u not in urls:
                urls.append(u)
    fb = DOWNLOAD_FALLBACK_URL
    if fb not in urls:
        urls.append(fb)
    return urls


def chunk_plan(size: int, chunk_bytes: int = CHUNK_BYTES) -> list[tuple[int, int, int, Path]]:
    """List of (chunk index, start, end inclusive, part path) covering [0, size)."""
    parts_dir = PARTS_DIR
    parts_dir.mkdir(parents=True, exist_ok=True)
    plan: list[tuple[int, int, int, Path]] = []
    idx = 0
    for start in range(0, size, chunk_bytes):
        end = min(size - 1, start + chunk_bytes - 1)
        plan.append((idx, start, end, parts_dir / f"{idx:05d}.part"))
        idx += 1
    return plan


def fetch_chunk(idx: int, start: int, end: int, part_path: Path, urls: list[str]) -> dict:
    """Fetch inclusive byte range and store it at part_path atomically; retry up to MAX_ATTEMPTS."""
    want = end - start + 1
    last_exc: Exception | None = None
    attempts_used = 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        attempts_used = attempt
        url = urls[(idx + attempt - 1) % len(urls)]
        try:
            with requests.get(url, headers={"Range": f"bytes={start}-{end}"},
                              timeout=(20, 90), stream=True) as r:
                if r.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {r.status_code} for range {start}-{end}")
                buf = bytearray()
                for piece in r.iter_content(chunk_size=65536):
                    if piece:
                        buf.extend(piece)
                if len(buf) != want:
                    raise RuntimeError(f"short range {start}-{end}: got {len(buf)}, want {want}")
                tmp = part_path.with_suffix(part_path.suffix + ".tmp")
                with open(tmp, "wb") as fh:
                    fh.write(buf)
                os.replace(tmp, part_path)
                return {"idx": idx, "start": start, "end": end, "bytes": want, "attempts": attempts_used,
                        "url": url, "status": int(r.status_code)}
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning(f"chunk {idx:05d} range {start}-{end} attempt {attempt}/{MAX_ATTEMPTS} "
                           f"(url {url}) failed: {exc}")
            if attempt < MAX_ATTEMPTS:
                time.sleep(min(30, 2 ** attempt))
    raise RuntimeError(f"chunk {idx:05d} range {start}-{end} failed after {MAX_ATTEMPTS} attempts: {last_exc}")


def _download_parts(size: int, urls: list[str], force: bool = False) -> dict:
    """Download all chunks to part files (resuming correctly sized existing parts unless force)."""
    plan = chunk_plan(size)
    todo: list[tuple[int, int, int, Path]] = []
    resumed = 0
    for idx, start, end, part_path in plan:
        want = end - start + 1
        if not force and part_path.exists() and part_path.stat().st_size == want:
            resumed += 1
            continue
        if force and part_path.exists():
            part_path.unlink()
        todo.append((idx, start, end, part_path))
    logger.info(f"chunk plan: {len(plan)} chunks of up to {CHUNK_BYTES} bytes; "
                f"resumed {resumed}, to download {len(todo)} with {N_WORKERS} workers")
    t0 = time.time()
    done_bytes = 0
    failures: list[str] = []
    attempts_total = 0
    chunk_records: list[dict] = []
    if todo:
        with ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
            futures = {ex.submit(fetch_chunk, idx, start, end, p, urls): idx for idx, start, end, p in todo}
            for fut in as_completed(futures):
                idx = futures[fut]
                try:
                    rec = fut.result()
                    done_bytes += rec["bytes"]
                    attempts_total += rec["attempts"]
                    chunk_records.append(rec)
                    if len(chunk_records) % max(1, len(todo) // 10) == 0 or done_bytes == sum(
                            e - s + 1 for _, s, e, _ in todo):
                        el = time.time() - t0
                        logger.info(f"download progress {done_bytes}/{sum(e - s + 1 for _, s, e, _ in todo)} "
                                    f"bytes in {el:.0f}s ({done_bytes / max(el, 1) / 1024:.0f} KB/s), "
                                    f"{len(chunk_records)}/{len(todo)} chunks")
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"chunk {idx:05d}: {exc}")
    elapsed = round(time.time() - t0, 2)
    return {
        "chunks_total": len(plan),
        "chunks_resumed": resumed,
        "chunks_downloaded": len(chunk_records),
        "download_elapsed_s": elapsed,
        "download_attempts_total": attempts_total,
        "failures": failures,
        "complete": len(failures) == 0 and resumed + len(chunk_records) == len(plan),
    }


def assemble_archive(size: int) -> Path:
    """Concatenate part files in start-offset order into scratch/download/askubuntu.com.7z."""
    archive_path = DOWNLOAD_DIR / ARCHIVE_BASENAME
    tmp = archive_path.with_suffix(".7z.assembling")
    plan = chunk_plan(size)
    with open(tmp, "wb") as out:
        for idx, start, end, part_path in plan:
            want = end - start + 1
            actual = part_path.stat().st_size if part_path.exists() else -1
            if actual != want:
                raise RuntimeError(f"part {part_path.name} size {actual} != expected {want}")
            with open(part_path, "rb") as fh:
                shutil.copyfileobj(fh, out, length=4 * 1024 * 1024)
    os.replace(tmp, archive_path)
    return archive_path


def run_provenance_and_download() -> dict:
    """Verify metadata and download/verify the 7z.  Returns a record; never starts download on mismatch."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "metadata_ok": False,
        "download_ok": False,
        "metadata_error": None,
        "discrepancies": [],
        "identity": {},
        "download_record": {},
    }
    try:
        meta = get_metadata()
    except Exception as exc:  # noqa: BLE001
        logger.error(f"archive.org metadata retrieval failed: {exc}")
        identity = {
            "identifier": ITEM_ID,
            "metadata_url": METADATA_URL,
            "pinned_size": ARCHIVE_SIZE,
            "pinned_sha1": ARCHIVE_SHA1,
            "pinned_mtime": ARCHIVE_MTIME,
            "error": str(exc),
        }
        write_json(RESULTS_DIR / "archive_identity.json", {
            **identity, "metadata_ok": False, "discrepancies": [f"metadata retrieval failed: {exc}"],
        })
        record = {"metadata_ok": False, "download_attempted": False, "error": str(exc),
                  "size": None, "downloaded_sha1": None, "downloaded_sha256": None}
        write_json(RESULTS_DIR / "archive_download_record.json", record)
        result.update({"metadata_error": str(exc), "discrepancies": [f"metadata retrieval failed: {exc}"],
                       "identity": identity, "download_record": record})
        return result

    v = verify_metadata_entry(meta)
    result["metadata_ok"] = bool(v["metadata_ok"])
    identity = v["identity"]
    discrepancies = v["discrepancies"]

    # Preserve a compact copy of the full metadata response fields we needed (no giant listing).
    identity_record = {
        **identity,
        "metadata_url": METADATA_URL,
        "metadata_ok": v["metadata_ok"],
        "discrepancies": discrepancies,
        "files_count": meta.get("files_count"),
        "item_size": meta.get("item_size"),
    }
    write_json(RESULTS_DIR / "archive_identity.json", identity_record)
    result["identity"] = identity_record
    result["discrepancies"] = discrepancies

    if not v["metadata_ok"]:
        logger.error(f"metadata mismatch; refusing download: {discrepancies}")
        record = {"metadata_ok": False, "download_attempted": False, "discrepancies": discrepancies,
                  "size": None, "downloaded_sha1": None, "downloaded_sha256": None}
        write_json(RESULTS_DIR / "archive_download_record.json", record)
        result["download_record"] = record
        return result

    urls = build_download_urls(identity)
    identity_record["download_urls"] = urls
    write_json(RESULTS_DIR / "archive_identity.json", identity_record)
    logger.info(f"metadata verified: name={identity['name']} size={identity['size']} "
                f"sha1={identity['sha1']} mtime={identity['mtime']}; hosts={len(urls)}")

    archive_path = DOWNLOAD_DIR / ARCHIVE_BASENAME
    # Resume/idempotent reuse: if an existing archive has the pinned size and SHA-1, verify it
    # directly instead of downloading the 1.15 GB again.
    if archive_path.exists() and archive_path.stat().st_size == ARCHIVE_SIZE:
        ex_sha1, ex_sha256 = sha1_and_sha256_file(archive_path)
        if ex_sha1 == ARCHIVE_SHA1:
            logger.info(f"existing archive verified without redownload: sha1={ex_sha1} sha256={ex_sha256}")
            prev = {}
            prev_path = RESULTS_DIR / "archive_download_record.json"
            try:
                prev = json.loads(prev_path.read_text(encoding="utf-8"))
            except Exception:
                prev = {}
            prev_phases = prev.get("download_phases") or []
            prev_elapsed = float(sum(float(p.get("download_elapsed_s") or 0.0) for p in prev_phases))
            prev_chunks = int(sum(int(p.get("chunks_downloaded") or 0) for p in prev_phases)) if prev_phases else 0
            reuse_phase = {
                "chunks_total": (ARCHIVE_SIZE + CHUNK_BYTES - 1) // CHUNK_BYTES,
                "chunks_resumed": 0,
                "chunks_downloaded": prev_chunks,
                "download_elapsed_s": prev_elapsed,
                "download_attempts_total": int(sum(int(p.get("download_attempts_total") or 0) for p in prev_phases)),
                "failures": [],
                "complete": True,
                "reused_existing_archive": True,
                "existing_sha1": ex_sha1,
                "existing_sha256": ex_sha256,
                "reused_archive_verified_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            record = {
                "metadata_ok": True,
                "download_attempted": False,
                "reused_existing_archive": True,
                "identifier": identity["identifier"],
                "name": identity["name"],
                "expected_size": ARCHIVE_SIZE,
                "expected_sha1": ARCHIVE_SHA1,
                "expected_mtime": ARCHIVE_MTIME,
                "size": archive_path.stat().st_size,
                "size_matches_expected": True,
                "downloaded_sha1": ex_sha1,
                "downloaded_sha256": ex_sha256,
                "sha1_matches_expected": True,
                "download_ok": True,
                "download_phases": [reuse_phase],
                "download_attempts": [reuse_phase],
                "error": None,
                "archive_path": str(archive_path.relative_to(ROOT)),
                "download_urls": urls,
            }
            record["recorded_sha1"] = ex_sha1
            record["recorded_sha256"] = ex_sha256
            record["recorded_size"] = archive_path.stat().st_size
            write_json(RESULTS_DIR / "archive_download_record.json", record)
            result["download_record"] = record
            result["download_ok"] = True
            return result

    records_retry: list[dict] = []
    download_ok = False
    error_msg: str | None = None

    for phase in (1, 2):  # phase 2 = single forced redownload on SHA-1 mismatch
        if phase == 2:
            logger.warning("SHA-1 mismatch after first download; forcing one full redownload of all chunks")
            archive_path.unlink(missing_ok=True)
        dl = _download_parts(ARCHIVE_SIZE, urls, force=(phase == 2))
        records_retry.append({k: dl[k] for k in ("chunks_total", "chunks_resumed", "chunks_downloaded",
                                                  "download_elapsed_s", "download_attempts_total", "failures", "complete")})
        if not dl["complete"]:
            error_msg = f"download incomplete: {len(dl['failures'])} chunks failed: {dl['failures'][:5]}"
            logger.error(error_msg)
            break
        try:
            archive = assemble_archive(ARCHIVE_SIZE)
        except Exception as exc:  # noqa: BLE001
            error_msg = f"assembly failed: {exc}"
            logger.error(error_msg)
            break
        actual_size = archive.stat().st_size
        sha1, sha256 = sha1_and_sha256_file(archive)
        size_ok = actual_size == ARCHIVE_SIZE
        sha1_ok = sha1 == ARCHIVE_SHA1
        logger.info(f"phase {phase}: archive size={actual_size} size_ok={size_ok} sha1={sha1} sha1_ok={sha1_ok} sha256={sha256}")
        if size_ok and sha1_ok:
            download_ok = True
            break
        if phase == 1:
            logger.warning(f"archive verification mismatch on phase 1 (size_ok={size_ok}, sha1_ok={sha1_ok}); retrying once")
        else:
            error_msg = f"archive verification failed after redownload: size_ok={size_ok}, sha1_ok={sha1_ok}, sha1={sha1}"
            logger.error(error_msg)

    record = {
        "metadata_ok": True,
        "download_attempted": True,
        "identifier": identity["identifier"],
        "name": identity["name"],
        "expected_size": ARCHIVE_SIZE,
        "expected_sha1": ARCHIVE_SHA1,
        "expected_mtime": ARCHIVE_MTIME,
        "size": archive_path.stat().st_size if archive_path.exists() else None,
        "size_matches_expected": (archive_path.exists() and archive_path.stat().st_size == ARCHIVE_SIZE),
        "downloaded_sha1": sha1 if archive_path.exists() else None,
        "downloaded_sha256": sha256 if archive_path.exists() else None,
        "sha1_matches_expected": sha1 == ARCHIVE_SHA1 if archive_path.exists() else False,
        "download_ok": download_ok,
        "download_phases": records_retry,
        "download_attempts": records_retry,
        "error": error_msg,
        "archive_path": str(archive_path.relative_to(ROOT)) if archive_path.exists() else None,
        "download_urls": urls,
    }
    # Keep the plan-required top-level convenience keys (downloaded sha1/sha256 and size).
    record["recorded_sha1"] = record["downloaded_sha1"]
    record["recorded_sha256"] = record["downloaded_sha256"]
    record["recorded_size"] = record["size"]
    write_json(RESULTS_DIR / "archive_download_record.json", record)
    result["download_record"] = record
    result["download_ok"] = download_ok
    return result


def main() -> int:  # CLI wrapper: exits 2 on provenance failure
    from src.utils import setup_logging

    setup_logging("download")
    res = run_provenance_and_download()
    if not res["metadata_ok"] or not res["download_ok"]:
        logger.error(f"provenance/download failure: {res['discrepancies']} / {res['download_record'].get('error')}")
        return 2
    logger.info("provenance verified and archive downloaded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
