#!/usr/bin/env python3
"""Verify archive.org metadata and range-download one Ask Ubuntu 7z release.

Protocol:
  * GET https://archive.org/metadata/<item> with retries; locate <item>/askubuntu.com.7z
    (or bare askubuntu.com.7z for the legacy pinned layout); require size, sha1 and mtime.
  * Parse metadata mtime to epoch/UTC date and require mtime > CUTOFF (2024-04-07).
  * If metadata is 404, try the documented base name (strip _revised / _rev2) and record it.
  * Download with fresh per-range requests.get over 2 MiB ranges (ThreadPoolExecutor), rotating
    direct IA storage hosts and falling back to the archive.org/download gateway; retry with
    exponential backoff.
  * Verify local byte size == metadata size, streaming SHA-1 == metadata sha1, record SHA-256,
    and check HEAD Content-Length / Last-Modified against metadata when those headers exist.
  * On any mismatch discard the file, retry, and record verification_failed (never use the file).

Usage:
  uv run src/download_release.py --preflight          # metadata only for all ten releases
  uv run src/download_release.py <item> [--force]     # download+verify one release
"""
from __future__ import annotations

import argparse
import email.utils
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

import requests
from loguru import logger

from config import (
    ARCHIVE_FILENAME, ARTIFICIAL_IDS, CUTOFF, LATEST_EXPECTED_MTIME, LATEST_EXPECTED_Q_ALL,
    LATEST_EXPECTED_SIZE, LATEST_EXPECTED_SHA1, LATEST_RELEASE, RELEASES, RESULTS, ROOT, SCRATCH,
)

METADATA_BASE = "https://archive.org/metadata/"
GATEWAY_BASE = "https://archive.org/download/"
CHUNK_BYTES = 2 * 1024 * 1024
DOWNLOAD_WORKERS = 96          # benchmarked: ~1.1 MiB/s at 24 workers, ~2.5 MiB/s at 96
CHUNK_MAX_ATTEMPTS = 10
MAX_DOWNLOAD_CYCLES = 3
METADATA_MAX_ATTEMPTS = 5
HEAD_TIMEOUT = 40

RECORDS_DIR = RESULTS / "archive_records"


def _configure_logging() -> None:
    logs = ROOT / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    logger.add(logs / "download.log", rotation="30 MB", retention=10, level="DEBUG")


def _json_dump(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def record_path(item: str) -> Path:
    return RECORDS_DIR / f"{item}.json"


def base_item_name(item: str) -> str:
    """Documented base-name variant: strip _revised or _rev2 suffix."""
    return re.sub(r"(_revised|_rev2)$", "", item)


def fetch_metadata(item: str) -> tuple[dict | None, dict]:
    """Fetch archive.org metadata JSON for one item. Returns (meta or None, fetch_record)."""
    url = METADATA_BASE + item
    last_error: str | None = None
    for attempt in range(1, METADATA_MAX_ATTEMPTS + 1):
        try:
            r = requests.get(url, timeout=(20, 60))
            if r.status_code == 404:
                return None, {"url": url, "status": 404, "attempted": attempt, "missing": True}
            r.raise_for_status()
            meta = r.json()
            return meta, {"url": url, "status": r.status_code, "attempted": attempt, "missing": False}
        except Exception as exc:  # noqa: BLE001
            last_error = repr(exc)
            logger.warning("metadata {} attempt {} failed: {}", item, attempt, exc)
            time.sleep(min(20, 2 ** attempt))
    return None, {"url": url, "status": None, "attempted": METADATA_MAX_ATTEMPTS,
                  "missing": False, "error": last_error}


def locate_archive_file(meta: dict, resolved_item: str) -> dict | None:
    """Find the askubuntu.com.7z file record in the item's files list."""
    files = meta.get("files", []) or []
    for f in files:
        name = str(f.get("name", ""))
        if name == ARCHIVE_FILENAME or name == f"{resolved_item}/{ARCHIVE_FILENAME}":
            return f
    # tolerate a single nested member whose basename matches and parent is the item dir
    cands = [f for f in files if str(f.get("name", "")).endswith("/" + ARCHIVE_FILENAME)]
    if len(cands) == 1:
        return cands[0]
    return None


def parse_mtime(mtime_raw: str | int | float | None) -> tuple[int | None, str | None]:
    """Parse archive.org mtime (epoch seconds as string) to epoch and ISO UTC date."""
    if mtime_raw is None:
        return None, None
    try:
        epoch = int(str(mtime_raw).strip())
    except ValueError:
        return None, None
    utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))
    return epoch, utc


def metadata_record_for_item(item: str, *, allow_base_fallback: bool = True) -> dict:
    """Build the metadata part of a release record (no download)."""
    tried: list[str] = []
    tried.append(item)
    meta, fetch = fetch_metadata(item)
    resolved_item = item
    metadata_found = meta is not None
    if meta is None and allow_base_fallback:
        base = base_item_name(item)
        if base != item:
            tried.append(base)
            meta2, fetch2 = fetch_metadata(base)
            if meta2 is not None:
                meta = meta2
                resolved_item = base
                fetch = fetch2
                metadata_found = True
    rec: dict = {
        "requested_item": item,
        "resolved_item": resolved_item,
        "tried_items": tried,
        "metadata_found": bool(metadata_found),
        "metadata_url": fetch.get("url"),
        "metadata_status": fetch.get("status"),
        "metadata_fetch": fetch,
        "item_created": meta.get("created") if meta else None,
        "item_server": meta.get("server") if meta else None,
        "item_dir": meta.get("dir") if meta else None,
        "item_d1": meta.get("d1") if meta else None,
        "item_d2": meta.get("d2") if meta else None,
    }
    if not metadata_found:
        rec.update({
            "file_name": None, "size": None, "sha1": None, "mtime_raw": None,
            "mtime_epoch": None, "mtime_utc": None, "published_after_cutoff": False,
            "metadata_fields_ok": False, "metadata_error": fetch.get("error") or "item metadata not found (404)",
            "verification_failed": True, "unavailable": True,
            "failure_reason": "metadata_not_found",
        })
        return rec

    f = locate_archive_file(meta, resolved_item)
    if f is None:
        rec.update({
            "file_name": None, "size": None, "sha1": None, "mtime_raw": None,
            "mtime_epoch": None, "mtime_utc": None, "published_after_cutoff": False,
            "metadata_fields_ok": False,
            "metadata_error": f"{ARCHIVE_FILENAME} not listed in metadata for {resolved_item}",
            "verification_failed": True, "unavailable": True,
            "failure_reason": "archive_member_not_listed",
        })
        return rec

    name = str(f.get("name"))
    size_raw = f.get("size")
    sha1_raw = f.get("sha1")
    mtime_raw = f.get("mtime")
    size_ok = size_raw is not None and str(size_raw).isdigit()
    size_int = int(str(size_raw)) if size_ok else None
    sha1_ok = isinstance(sha1_raw, str) and len(sha1_raw) == 40
    mtime_epoch, mtime_utc = parse_mtime(mtime_raw)
    fields_ok = bool(size_ok and sha1_ok and mtime_epoch is not None)
    published_after = bool(mtime_epoch is not None and mtime_epoch > CUTOFF)

    server = meta.get("server")
    workable = meta.get("workable_servers") or meta.get("workers") or []
    hosts: list[str] = []
    for h in [meta.get("server"), meta.get("d1"), meta.get("d2"), *workable]:
        if isinstance(h, str) and h and h not in hosts:
            hosts.append(h)
    dir_ = str(meta.get("dir") or "")
    quoted_name = quote(name, safe="/")
    direct_urls = []
    for h in hosts:
        direct_urls.append(f"https://{h}{dir_}/{quoted_name}")
    gateway_url = f"{GATEWAY_BASE}{resolved_item}/{quoted_name}"
    # Keep direct hosts first; gateway is the documented fallback.
    all_urls = direct_urls + [gateway_url]

    rec.update({
        "file_name": name,
        "file_record": {
            "name": name, "size": str(size_raw) if size_raw is not None else None,
            "sha1": sha1_raw, "mtime": str(mtime_raw) if mtime_raw is not None else None,
            "source": f.get("source"), "format": f.get("format"), "md5": f.get("md5"),
            "crc32": f.get("crc32"),
        },
        "size": size_int, "sha1": sha1_raw, "mtime_raw": str(mtime_raw) if mtime_raw is not None else None,
        "mtime_epoch": mtime_epoch, "mtime_utc": mtime_utc,
        "published_after_cutoff": published_after,
        "metadata_fields_ok": fields_ok,
        "metadata_mtime_after_cutoff_ok": published_after,
        "server": server, "dir": dir_, "hosts": hosts,
        "direct_urls": direct_urls, "gateway_url": gateway_url,
        "uncertain_fields": [k for k, ok in (("size", size_ok), ("sha1", sha1_ok), ("mtime", mtime_epoch is not None)) if not ok],
    })
    if not fields_ok:
        rec.update({"verification_failed": True, "unavailable": True,
                    "failure_reason": "metadata_fields_missing_or_invalid"})
    elif not published_after:
        rec.update({"verification_failed": True, "unavailable": True,
                    "failure_reason": "metadata_mtime_not_after_cutoff"})
    return rec


def archive_download_path(item: str) -> Path:
    return SCRATCH / "download" / item / ARCHIVE_FILENAME


def marker_path(item: str) -> Path:
    return SCRATCH / "download" / item / "chunks_done.txt"


def read_done_markers(path: Path) -> set[int]:
    done: set[int] = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").split():
            try:
                done.add(int(line))
            except ValueError:
                continue
    return done


def _hash_file(path: Path) -> tuple[str, str, int, float]:
    """Streaming SHA-1 and SHA-256; returns (sha1, sha256, bytes, elapsed_s)."""
    t0 = time.time()
    h1 = hashlib.sha1()
    h256 = hashlib.sha256()
    nbytes = 0
    with path.open("rb") as fh:
        while True:
            b = fh.read(4 * 1024 * 1024)
            if not b:
                break
            h1.update(b)
            h256.update(b)
            nbytes += len(b)
    return h1.hexdigest(), h256.hexdigest(), nbytes, time.time() - t0


def fetch_range(urls: list[str], chunk_index: int, start: int, end: int,
                 max_attempts: int = CHUNK_MAX_ATTEMPTS) -> tuple[int, bytes]:
    """Fetch inclusive range [start,end] with a fresh requests.get per attempt and host rotation."""
    want = end - start + 1
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        url = urls[(chunk_index + attempt - 1) % len(urls)]
        try:
            with requests.get(url, headers={"Range": f"bytes={start}-{end}"},
                              timeout=(25, 110), stream=True, allow_redirects=True) as r:
                if r.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {r.status_code} range {start}-{end} url {url}")
                cl = r.headers.get("Content-Length")
                if cl is not None and cl.isdigit() and int(cl) != want:
                    raise RuntimeError(f"Content-Length {cl} != {want} for range {start}-{end}")
                buf = bytearray()
                for piece in r.iter_content(chunk_size=65536):
                    if piece:
                        buf.extend(piece)
                if len(buf) != want:
                    raise RuntimeError(f"short/long range {start}-{end}: got {len(buf)} want {want}")
                return start, bytes(buf)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning("chunk start={} attempt {}/{} url {} failed: {}",
                           start, attempt, max_attempts, url, exc)
            time.sleep(min(25, 2 ** min(attempt, 5)))
    raise RuntimeError(f"chunk {start}-{end} failed after {max_attempts}: {last_exc}")


def head_check(item: str, rec: dict) -> dict:
    """HEAD Content-Length and Last-Modified check against metadata when headers are present."""
    urls = rec.get("direct_urls") or []
    gw = rec.get("gateway_url")
    candidates = urls[:2] if urls else []
    if gw and gw not in candidates:
        candidates.append(gw)
    out: dict = {"attempted_urls": candidates, "status": None, "final_url": None,
                 "content_length_header": None, "last_modified_header": None,
                 "content_length_matches": None, "last_modified_epoch": None,
                 "last_modified_matches": None, "error": None}
    for u in candidates:
        try:
            r = requests.head(u, timeout=HEAD_TIMEOUT, allow_redirects=True)
            if r.status_code != 200:
                out.setdefault("errors_seen", []).append(f"HEAD {u} -> {r.status_code}")
                continue
            out["status"] = r.status_code
            out["final_url"] = r.url
            cl = r.headers.get("Content-Length")
            if cl is not None and str(cl).strip().isdigit():
                out["content_length_header"] = int(cl)
                out["content_length_matches"] = bool(int(cl) == int(rec["size"]))
            lm = r.headers.get("Last-Modified")
            if lm:
                out["last_modified_header"] = lm
                try:
                    ep = int(email.utils.parsedate_to_datetime(lm).timestamp())
                    out["last_modified_epoch"] = ep
                    out["last_modified_matches"] = bool(ep == int(rec["mtime_epoch"]))
                except Exception as exc:  # noqa: BLE001
                    out.setdefault("errors_seen", []).append(f"Last-Modified parse: {exc}")
            return out
        except Exception as exc:  # noqa: BLE001
            out.setdefault("errors_seen", []).append(f"HEAD {u}: {exc}")
    out["error"] = "; ".join(out.get("errors_seen", [])) or "HEAD unavailable on candidate hosts"
    return out


def download_and_verify(item: str, rec: dict, *, force: bool = False) -> dict:
    """Download (resumable) and verify the archive for one release; fills rec['download']."""
    out_path = archive_download_path(item)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    markers = marker_path(item)
    size = int(rec["size"])
    urls = rec["direct_urls"] + [rec["gateway_url"]]
    starts = list(range(0, size, CHUNK_BYTES))

    # Fast path: verified archive already on disk with expected size and a completed download record.
    if not force and out_path.exists() and out_path.stat().st_size == size:
        dl = rec.get("download") or {}
        if dl.get("verified") is True and rec.get("verification_failed") is not True:
            logger.info("Archive already verified for {}; skipping download", item)
            return rec

    done = read_done_markers(markers) if not force else set()
    if force:
        for p in (out_path, markers):
            if p.exists():
                p.unlink()
        done = set()
    if out_path.exists() and out_path.stat().st_size == size:
        logger.info("Resuming {}/{} chunks already present for {}", len(done), len(starts), item)
    else:
        # Fresh (sparse) preallocation; marks from a stale different-size file are cleared.
        done = set()
        if markers.exists():
            markers.unlink()
        with open(out_path, "wb") as fh:
            fh.truncate(size)
        logger.info("Preallocated {} bytes at {} ({} chunks of {} bytes)",
                    size, out_path, len(starts), CHUNK_BYTES)

    markers.parent.mkdir(parents=True, exist_ok=True)
    total_bytes = size
    bytes_done = len(done) * CHUNK_BYTES if out_path.stat().st_size == size else 0
    bytes_done = min(bytes_done, total_bytes)
    last_report_pct = -10
    cycle_records: list[dict] = []

    for cycle in range(1, MAX_DOWNLOAD_CYCLES + 1):
        missing = [s for s in starts if s not in done]
        if not missing:
            break
        logger.info("Download cycle {} for {}: {} missing chunks of {} total ({} workers)",
                    cycle, item, len(missing), len(starts), DOWNLOAD_WORKERS)
        t_cycle = time.time()
        m_file = markers.open("a", encoding="utf-8")
        fd = os.open(str(out_path), os.O_RDWR)
        failed: list[int] = []
        transferred_this_cycle = 0
        try:
            fut_map = {}
            with ThreadPoolExecutor(max_workers=min(DOWNLOAD_WORKERS, len(missing))) as ex:
                for start in missing:
                    end = min(size - 1, start + CHUNK_BYTES - 1)
                    cidx = start // CHUNK_BYTES
                    fut = ex.submit(fetch_range, urls, cidx, start, end)
                    fut_map[fut] = start
                for fut in as_completed(fut_map):
                    start = fut_map[fut]
                    try:
                        s, data = fut.result()
                    except Exception as exc:  # noqa: BLE001
                        failed.append(start)
                        logger.warning("chunk start={} gave up: {}", start, exc)
                        continue
                    os.pwrite(fd, data, start)
                    m_file.write(f"{start}\n")
                    m_file.flush()
                    done.add(start)
                    transferred_this_cycle += len(data)
                    bytes_done += len(data)
                    pct = 100.0 * bytes_done / total_bytes
                    if pct >= last_report_pct + 5.0 or pct >= 99.9:
                        last_report_pct = pct
                        elapsed = max(1.0, time.time() - t_cycle)
                        logger.info(
                            "progress {}/{} ({:.1f}%) cycle_elapsed {:.0f}s avg_cycle {:.0f}KB/s",
                            bytes_done, total_bytes, pct, elapsed, transferred_this_cycle / elapsed / 1024,
                        )
        finally:
            os.close(fd)
            m_file.close()
        cycle_records.append({
            "cycle": cycle, "missing_at_start": len(missing), "failed_chunks": len(failed),
            "transferred_bytes": transferred_this_cycle, "elapsed_s": round(time.time() - t_cycle, 2),
        })
        if failed:
            logger.warning("cycle {} left {} failed chunks; retrying in next cycle", cycle, len(failed))
            time.sleep(5)
        elif len(done) < len(starts):
            logger.warning("cycle {} left {} chunks unchosen; retrying in next cycle", cycle, len(starts) - len(done))
            time.sleep(5)

    download_elapsed = round(sum(c["elapsed_s"] for c in cycle_records), 2)
    complete = len(done) >= len(starts) and all(s in done for s in starts)

    dl_rec: dict = {
        "verified": False, "downloaded_size": out_path.stat().st_size if out_path.exists() else None,
        "downloaded_sha1": None, "downloaded_sha256": None,
        "sha1_matches_metadata": False, "size_matches_metadata": False,
        "chunks_total": len(starts), "chunks_done": len(done), "complete": complete,
        "bytes_transferred": int(bytes_done), "download_elapsed_s": download_elapsed,
        "workers": DOWNLOAD_WORKERS, "chunk_bytes": CHUNK_BYTES,
        "cycles": cycle_records, "head": None,
    }

    if not complete:
        dl_rec["failure_reason"] = f"download_incomplete_after_{MAX_DOWNLOAD_CYCLES}_cycles"
        rec["download"] = dl_rec
        rec["verification_failed"] = True
        rec["failure_reason"] = dl_rec["failure_reason"]
        return rec

    actual_size = out_path.stat().st_size
    dl_rec["downloaded_size"] = actual_size
    dl_rec["size_matches_metadata"] = bool(actual_size == size)
    if actual_size != size:
        dl_rec["failure_reason"] = f"size_mismatch local {actual_size} != metadata {size}"
        rec["download"] = dl_rec; rec["verification_failed"] = True; rec["failure_reason"] = dl_rec["failure_reason"]
        return rec

    t_hash = time.time()
    sha1, sha256, nbytes, hash_s = _hash_file(out_path)
    dl_rec["downloaded_sha1"] = sha1
    dl_rec["downloaded_sha256"] = sha256
    dl_rec["sha1_matches_metadata"] = bool(sha1 == rec["sha1"])
    dl_rec["hash_elapsed_s"] = round(time.time() - t_hash, 2)
    dl_rec["hash_stream_bytes"] = nbytes

    head = head_check(item, rec)
    dl_rec["head"] = head
    head_mismatch = (head.get("content_length_matches") is False) or (head.get("last_modified_matches") is False)

    if not dl_rec["sha1_matches_metadata"] or head_mismatch:
        dl_rec["failure_reason"] = (
            "sha1_mismatch" if not dl_rec["sha1_matches_metadata"] else "head_header_mismatch"
        )
        rec["download"] = dl_rec
        rec["verification_failed"] = True
        rec["failure_reason"] = dl_rec["failure_reason"]
        # discard the file and markers so it is never used
        logger.error("Verification failed for {} ({}); discarding file", item, dl_rec["failure_reason"])
        try:
            out_path.unlink()
        except FileNotFoundError:
            pass
        try:
            markers.unlink()
        except FileNotFoundError:
            pass
        return rec

    dl_rec["verified"] = True
    rec["download"] = dl_rec
    rec["verification_failed"] = False
    rec["failure_reason"] = None
    rec["archive_path_relative"] = f"scratch/download/{item}/{ARCHIVE_FILENAME}"
    # file stays until extraction verifies it, then extractor deletes it
    logger.info("Archive verified for {}: size={} sha1={} sha256={} head_cl={} head_lm={}",
                item, actual_size, sha1, sha256, head.get("content_length_matches"), head.get("last_modified_matches"))
    return rec


def download_item(item: str, *, force: bool = False) -> dict:
    """Full metadata + download + verification flow for one requested release item."""
    rec_path = record_path(item)
    existing = json.loads(rec_path.read_text()) if rec_path.exists() else None
    if existing and not force and existing.get("metadata_found"):
        rec = existing
        # If already verified and archive exists, nothing to do (fast path in download_and_verify).
        if rec.get("download", {}).get("verified") is True:
            p = archive_download_path(item)
            if p.exists() and p.stat().st_size == rec["size"]:
                logger.info("Release {} already downloaded and verified: {}", item, rec_path)
                return rec
    rec = metadata_record_for_item(item, allow_base_fallback=True)
    if rec.get("metadata_found") and rec.get("metadata_fields_ok") and rec.get("published_after_cutoff"):
        rec = download_and_verify(item, rec, force=force)
    _json_dump(rec_path, rec)
    logger.info("Saved archive record {}", rec_path)
    return rec


def preflight_all() -> list[dict]:
    """Metadata-only verification for all ten releases; no download."""
    out: list[dict] = []
    for item in RELEASES:
        rec = metadata_record_for_item(item, allow_base_fallback=True)
        _json_dump(record_path(item), rec)
        out.append(rec)
        logger.info("PREFLIGHT {}: found={} resolved={} size={} sha1={} mtime={} utc={} after_cutoff={} file={}",
                    item, rec.get("metadata_found"), rec.get("resolved_item"), rec.get("size"),
                    rec.get("sha1"), rec.get("mtime_epoch"), rec.get("mtime_utc"),
                    rec.get("published_after_cutoff"), rec.get("file_name"))
    latest = next((r for r in out if r["requested_item"] == LATEST_RELEASE), None)
    if latest and latest.get("metadata_found"):
        matches = {
            "size": latest.get("size") == LATEST_EXPECTED_SIZE,
            "sha1": latest.get("sha1") == LATEST_EXPECTED_SHA1,
            "mtime": latest.get("mtime_epoch") == LATEST_EXPECTED_MTIME,
        }
        logger.info("PREFLIGHT latest expectation check: {} (size={} sha1={} mtime={})",
                    matches, latest.get("size"), latest.get("sha1"), latest.get("mtime_epoch"))
        summary = {
            "latest_release": LATEST_RELEASE,
            "expected": {"size": LATEST_EXPECTED_SIZE, "sha1": LATEST_EXPECTED_SHA1, "mtime": LATEST_EXPECTED_MTIME},
            "observed": {"size": latest.get("size"), "sha1": latest.get("sha1"), "mtime": latest.get("mtime_epoch")},
            "matches": matches, "all_match": all(matches.values()),
            "records": [{"requested_item": r["requested_item"], "resolved_item": r.get("resolved_item"),
                         "metadata_found": r.get("metadata_found"), "metadata_fields_ok": r.get("metadata_fields_ok"),
                         "published_after_cutoff": r.get("published_after_cutoff"),
                         "size": r.get("size"), "sha1": r.get("sha1"), "mtime_epoch": r.get("mtime_epoch"),
                         "mtime_utc": r.get("mtime_utc"), "file_name": r.get("file_name"),
                         "server": r.get("server"), "dir": r.get("dir")} for r in out],
            "n_metadata_found": sum(1 for r in out if r.get("metadata_found")),
            "n_fields_ok": sum(1 for r in out if r.get("metadata_fields_ok")),
            "n_published_after_cutoff": sum(1 for r in out if r.get("published_after_cutoff")),
        }
        _json_dump(RESULTS / "preflight.json", summary)
    return out


def main() -> int:
    _configure_logging()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("item", nargs="?", help="archive.org item id")
    ap.add_argument("--preflight", action="store_true", help="metadata-only verification for all ten releases")
    ap.add_argument("--force", action="store_true", help="ignore existing verified download and refetch")
    args = ap.parse_args()
    if args.preflight:
        preflight_all()
        return 0
    if not args.item:
        ap.error("item required unless --preflight")
    rec = download_item(args.item, force=args.force)
    ok = bool(rec.get("download", {}).get("verified")) and not rec.get("verification_failed")
    logger.info("download_release {} verified={} failure={}", args.item, ok, rec.get("failure_reason"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
