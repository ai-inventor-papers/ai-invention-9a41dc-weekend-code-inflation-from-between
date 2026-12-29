#!/usr/bin/env python3
"""Parallel range downloader for the pinned Internet Archive item stackexchange / askubuntu.com.7z.

Verifies the Internet Archive metadata before downloading (name, size 1071610861), then
downloads with concurrent HTTP Range requests into a preallocated file and verifies
final size + sha1 (against metadata) + sha256 (recorded for reproducibility).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from loguru import logger

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_SIZE = 1071610861
ITEM = "stackexchange"
FILENAME = "askubuntu.com.7z"
EXPECTED_SHA1 = "15102a3bfa4578cd67ed34df8952ed5064184c7a"

logger.remove()
logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
logger.add(str(ROOT / "logs" / "download.log"), rotation="10 MB", level="DEBUG")

# Measured: per-connection throughput ~50-90KB/s; 24 parallel range requests aggregate ~1MB/s.
# The archive.org/download gateway redirect path was far slower in the first attempt, so we
# use the archive.org item storage nodes directly (round-robin across three valid ia servers).
HOSTS = [
    "https://ia601508.us.archive.org/30/items/stackexchange/askubuntu.com.7z",
    "https://ia600508.us.archive.org/30/items/stackexchange/askubuntu.com.7z",
    "https://ia800508.us.archive.org/30/items/stackexchange/askubuntu.com.7z",
]
N_WORKERS = 24
CHUNK_BYTES = 2 * 1024 * 1024
MAX_ATTEMPTS = 10


def get_metadata() -> dict:
    r = requests.get("https://archive.org/metadata/stackexchange", timeout=60)
    r.raise_for_status()
    meta = r.json()
    files = {f["name"]: f for f in meta.get("files", [])}
    if FILENAME not in files:
        raise RuntimeError(f"{FILENAME} not listed in archive.org metadata for {ITEM}")
    f = files[FILENAME]
    size = int(f["size"])
    if size != EXPECTED_SIZE:
        raise RuntimeError(
            f"Pinned file size mismatch: metadata says {size}, expected {EXPECTED_SIZE}"
        )
    url = f"https://archive.org/download/{ITEM}/{FILENAME}?download=1"
    return {
        "identifier": meta.get("metadata", {}).get("identifier"),
        "server": meta.get("server"),
        "dir": meta.get("dir"),
        "name": FILENAME,
        "size": size,
        "mtime": f.get("mtime"),
        "sha1": f.get("sha1"),
        "url": url,
    }


def fetch_chunk(item: tuple[int, int, int]) -> tuple[int, bytes]:
    """Fetch inclusive byte range [start, end] with a fresh connection per request.

    Pattern proven by benchmark: plain requests.get per task inside
    ThreadPoolExecutor.map reaches ~0.9-1.0 MB/s aggregate. (Reusing a cached
    Session per thread and ex.submit produced a pathological stall.)
    """
    idx, start, end = item
    url = HOSTS[idx % len(HOSTS)]
    want = end - start + 1
    last_exc: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with requests.get(
                url, headers={"Range": f"bytes={start}-{end}"},
                timeout=(20, 90), stream=True,
            ) as r:
                if r.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {r.status_code} for range {start}-{end}")
                buf = bytearray()
                for piece in r.iter_content(chunk_size=65536):
                    if piece:
                        buf.extend(piece)
                if len(buf) != want:
                    raise RuntimeError(f"short range {start}-{end}: got {len(buf)}, want {want}")
                return start, bytes(buf)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning(f"chunk {start}-{end} (host {url}) attempt {attempt} failed: {exc}")
            time.sleep(min(20, 2 ** attempt))
    raise RuntimeError(f"chunk {start}-{end} failed after {MAX_ATTEMPTS}: {last_exc}")


def main() -> None:
    download_dir = ROOT / "scratch" / "download"
    download_dir.mkdir(parents=True, exist_ok=True)
    out_path = download_dir / FILENAME

    meta = get_metadata()
    logger.info(f"Archive metadata verified: {json.dumps(meta)}")
    (ROOT / "results" / "archive_identity.json").write_text(json.dumps(meta, indent=2))

    size = meta["size"]
    # Resume support: only trust an existing file if it is fully downloaded and verified
    # by hash later; here we always rebuild from scratch because partial preallocated files
    # cannot be distinguished cheaply.
    if out_path.exists() and out_path.stat().st_size == size and (ROOT / "results" / "archive_download_record.json").exists():
        logger.info("Existing download has expected size and a completed record exists; verifying hash")
    else:
        # Preallocate sparse file of exact size.
        with open(out_path, "wb") as fh:
            fh.truncate(size)
        fd = os.open(str(out_path), os.O_RDWR)
        chunks = [(idx, start, min(size - 1, start + CHUNK_BYTES - 1))
                  for idx, start in enumerate(range(0, size, CHUNK_BYTES))]
        logger.info(
            f"Downloading {size} bytes in {len(chunks)} chunks "
            f"with {N_WORKERS} workers round-robin over {HOSTS}"
        )
        bytes_done = 0
        t0 = time.time()
        try:
            with ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
                for start, data in ex.map(fetch_chunk, chunks):
                    os.pwrite(fd, data, start)
                    bytes_done += len(data)
                    elapsed = time.time() - t0
                    logger.info(
                        f"progress {bytes_done}/{size} ({100 * bytes_done / size:.1f}%) "
                        f"elapsed {elapsed:.0f}s avg {bytes_done / max(elapsed, 1) / 1024:.0f}KB/s"
                    )
        finally:
            os.close(fd)
        logger.info(f"download finished in {time.time() - t0:.0f}s")

    actual = out_path.stat().st_size
    if actual != size:
        raise RuntimeError(f"Downloaded size {actual} != expected {size}")

    h256 = hashlib.sha256()
    h1 = hashlib.sha1()
    with open(out_path, "rb") as fh:
        while True:
            b = fh.read(4 * 1024 * 1024)
            if not b:
                break
            h256.update(b)
            h1.update(b)
    sha256 = h256.hexdigest()
    sha1 = h1.hexdigest()
    record = {
        **meta,
        "downloaded_sha256": sha256,
        "downloaded_sha1": sha1,
        "sha1_matches_archive_metadata": sha1 == str(meta.get("sha1")),
        "sha256_matches_pre_known": None,
    }
    (ROOT / "results" / "archive_download_record.json").write_text(
        json.dumps(record, indent=2)
    )
    logger.info(f"sha256={sha256} sha1={sha1} sha1_match={record['sha1_matches_archive_metadata']}")
    if record["sha1_matches_archive_metadata"] is not True:
        logger.error("SHA1 does not match archive.org metadata! Do not use this file.")
        sys.exit(2)


if __name__ == "__main__":
    main()
