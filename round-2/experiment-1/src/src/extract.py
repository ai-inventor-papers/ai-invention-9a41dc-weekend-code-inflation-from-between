#!/usr/bin/env python3
"""List and extract Posts.xml + PostHistory.xml from the verified askubuntu.com.7z.

Extraction is performed with py7zr (pure Python + stdlib lzma).  Only the two XML
members required by the protocol are extracted; the archive listing (member names,
compressed/uncompressed sizes) is recorded.  After extraction, member sizes are
verified against the listing and the 7z archive is deleted to save disk.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

import py7zr
from loguru import logger

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "scratch" / "download" / "askubuntu.com.7z"
EXTRACT_DIR = ROOT / "scratch" / "extracted"
RECORD = ROOT / "results" / "archive_download_record.json"
TARGETS = ("Posts.xml", "PostHistory.xml")

logger.remove()
logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
logger.add(str(ROOT / "logs" / "extract.log"), rotation="10 MB", level="DEBUG")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(8 * 1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def main() -> None:
    if not ARCHIVE.exists():
        raise SystemExit(f"archive missing: {ARCHIVE}")
    rec = json.loads(RECORD.read_text())
    size = ARCHIVE.stat().st_size
    if size != rec["size"]:
        raise SystemExit(f"archive size {size} != recorded {rec['size']}")
    sha = sha256_of(ARCHIVE)
    if sha != rec["downloaded_sha256"]:
        raise SystemExit(
            f"archive sha256 mismatch: {sha} != {rec['downloaded_sha256']}"
        )
    logger.info(f"archive verified sha256={sha} (matches download record; sha1 metadata match={rec['sha1_matches_archive_metadata']})")

    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with py7zr.SevenZipFile(ARCHIVE, mode="r") as z:
        infos = z.list()
        members = [
            {
                "filename": i.filename,
                "uncompressed": int(i.uncompressed) if i.uncompressed is not None else None,
                "compressed": int(i.compressed) if i.compressed is not None else None,
                "is_directory": bool(i.is_directory),
                "creationtime": str(i.creationtime) if i.creationtime is not None else None,
            }
            for i in infos
        ]
        (ROOT / "results" / "archive_members.json").write_text(json.dumps(members, indent=2))
        names = [i.filename for i in infos if not i.is_directory]
        logger.info(f"archive members ({len(names)}): {names}")
        missing = [t for t in TARGETS if t not in names]
        if missing:
            raise SystemExit(f"required members missing from archive: {missing}")
        listing = {i.filename: i for i in infos}
        logger.info(f"listing done in {time.time() - t0:.1f}s; extracting {TARGETS}")
        z.extract(path=str(EXTRACT_DIR), targets=list(TARGETS))
    logger.info(f"extraction call finished in {time.time() - t0:.1f}s")

    ok = True
    for t in TARGETS:
        p = EXTRACT_DIR / t
        expected = int(listing[t].uncompressed)
        actual = p.stat().st_size if p.exists() else -1
        logger.info(f"extracted {t}: size={actual} expected={expected}")
        if actual != expected:
            ok = False
    if not ok:
        raise SystemExit("extracted member sizes do not match archive listing")

    # Record extracted files hash/size for provenance.
    rec_ext = {
        "archive": {
            "path": "scratch/download/askubuntu.com.7z (deleted after extraction)",
            "sha256": sha,
            "size": size,
        },
        "members": members,
        "extracted": {
            t: {
                "size": (EXTRACT_DIR / t).stat().st_size,
                "sha256": sha256_of(EXTRACT_DIR / t),
            }
            for t in TARGETS
        },
    }
    (ROOT / "results" / "extracted_members.json").write_text(json.dumps(rec_ext, indent=2))
    logger.info(f"extracted sha256: {json.dumps({t: rec_ext['extracted'][t]['sha256'] for t in TARGETS})}")

    # Delete the 7z after extraction is verified (plan STEP 2), to save disk.
    ARCHIVE.unlink()
    logger.info(f"deleted archive {ARCHIVE} to save disk")
    df = shutil.disk_usage(str(ROOT))
    logger.info(f"disk free after extraction: {df.free / 1e9:.1f} GB")


if __name__ == "__main__":
    main()
