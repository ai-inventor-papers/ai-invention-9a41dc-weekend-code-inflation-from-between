#!/usr/bin/env python3
"""List and extract only Posts.xml and PostHistory.xml from a verified askubuntu.com.7z.

Verifies archive size/SHA-256 against the download record, lists members with py7zr,
extracts the two XML members only, checks each extracted size against the archive listing,
records SHA-256 for provenance, updates results/archive_records/<item>.json, and deletes the
7z archive and chunk markers after verified extraction.

Usage: uv run src/extract_release.py <item>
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

from config import ARCHIVE_FILENAME, RESULTS, ROOT, SCRATCH

RECORDS_DIR = RESULTS / "archive_records"
TARGETS_BASENAME = ("Posts.xml", "PostHistory.xml")


def _configure_logging() -> None:
    logs = ROOT / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    logger.add(logs / "extract.log", rotation="30 MB", retention=10, level="DEBUG")


def record_path(item: str) -> Path:
    return RECORDS_DIR / f"{item}.json"


def read_record(item: str) -> dict:
    p = record_path(item)
    if not p.exists():
        raise FileNotFoundError(f"archive record missing for {item}: run download_release.py first")
    return json.loads(p.read_text(encoding="utf-8"))


def write_record(item: str, rec: dict) -> None:
    p = record_path(item)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(8 * 1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def archive_path(item: str) -> Path:
    return SCRATCH / "download" / item / ARCHIVE_FILENAME


def extract_dir(item: str) -> Path:
    return SCRATCH / "extract" / item


def canonical_paths(item: str) -> tuple[Path, Path]:
    d = extract_dir(item)
    return d / "Posts.xml", d / "PostHistory.xml"


def extraction_already_valid(item: str, rec: dict) -> bool:
    ex = rec.get("extraction") or {}
    posts, ph = canonical_paths(item)
    if not posts.exists() or not ph.exists():
        return False
    if posts.stat().st_size != ex.get("posts_size_uncompressed") or ph.stat().st_size != ex.get("posthistory_size_uncompressed"):
        return False
    if sha256_of(posts) != ex.get("posts_sha256") or sha256_of(ph) != ex.get("posthistory_sha256"):
        return False
    return ex.get("extraction_verified") is True


def extract_item(item: str, *, force: bool = False) -> dict:
    rec = read_record(item)
    if rec.get("verification_failed") or rec.get("download", {}).get("verified") is not True:
        raise RuntimeError(f"{item}: archive not verified (verification_failed={rec.get('verification_failed')}); refusing to extract")
    if not force and extraction_already_valid(item, rec):
        logger.info("Extracted XML already present and verified for {}", item)
        return rec

    ap = archive_path(item)
    if not ap.exists():
        raise RuntimeError(f"{item}: verified archive missing at {ap}; run download_release.py {item}")
    size = int(rec["size"])
    actual = ap.stat().st_size
    if actual != size:
        raise RuntimeError(f"{item}: archive size {actual} != metadata size {size}")
    expected_sha256 = rec.get("download", {}).get("downloaded_sha256")
    if expected_sha256:
        t_hash = time.time()
        got = sha256_of(ap)
        logger.info("archive sha256 verified for {} in {:.2f}s (matches download record: {})",
                    item, time.time() - t_hash, got == expected_sha256)
        if got != expected_sha256:
            raise RuntimeError(f"{item}: archive sha256 {got} != download record {expected_sha256}")

    d = extract_dir(item)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    with py7zr.SevenZipFile(ap, mode="r") as z:
        infos = z.list()
        members = []
        for i in infos:
            members.append({
                "filename": i.filename,
                "uncompressed": int(i.uncompressed) if i.uncompressed is not None else None,
                "compressed": int(i.compressed) if i.compressed is not None else None,
                "is_directory": bool(i.is_directory),
            })
        names = [i.filename for i in infos if not i.is_directory]
        listing = {i.filename: i for i in infos}
        posts_member = [n for n in names if os.path.basename(n) == "Posts.xml"]
        ph_member = [n for n in names if os.path.basename(n) == "PostHistory.xml"]
        if len(posts_member) != 1 or len(ph_member) != 1:
            raise RuntimeError(f"{item}: expected exactly one Posts.xml and PostHistory.xml member; "
                               f"found Posts={posts_member}, PostHistory={ph_member}, members={names[:20]}")
        posts_name, ph_name = posts_member[0], ph_member[0]
        logger.info("Listing for {}: {} members; extracting {} ({} bytes uncompressed) and {} ({} bytes)",
                    item, len(names), posts_name, listing[posts_name].uncompressed,
                    ph_name, listing[ph_name].uncompressed)
        z.extract(path=str(d), targets=[posts_name, ph_name])
    listing_elapsed = time.time() - t0
    logger.info("Extraction call finished for {} in {:.1f}s", item, listing_elapsed)

    # Locate extracted files by basename and move to canonical paths.
    found_posts = list(d.rglob("Posts.xml"))
    found_ph = list(d.rglob("PostHistory.xml"))
    if len(found_posts) != 1 or len(found_ph) != 1:
        raise RuntimeError(f"{item}: extracted basename lookup ambiguous: Posts={found_posts}, PH={found_ph}")
    posts_c, ph_c = canonical_paths(item)
    if found_posts[0].resolve() != posts_c.resolve():
        os.replace(found_posts[0], posts_c)
    if found_ph[0].resolve() != ph_c.resolve():
        os.replace(found_ph[0], ph_c)
    # Remove any now-empty nested directories left by member path prefixes.
    for sub in sorted([p for p in d.iterdir() if p.is_dir()], key=lambda p: len(str(p)), reverse=True):
        try:
            sub.rmdir()
        except OSError:
            pass

    exp_posts = int(listing[posts_name].uncompressed)
    exp_ph = int(listing[ph_name].uncompressed)
    got_posts = posts_c.stat().st_size
    got_ph = ph_c.stat().st_size
    ok_sizes = (got_posts == exp_posts) and (got_ph == exp_ph)
    if not ok_sizes:
        raise RuntimeError(f"{item}: extracted sizes mismatch listing: Posts {got_posts}!={exp_posts}, "
                           f"PostHistory {got_ph}!={exp_ph}")

    t_h = time.time()
    posts_sha = sha256_of(posts_c)
    ph_sha = sha256_of(ph_c)
    hash_elapsed = time.time() - t_h
    logger.info("Extracted hashes for {}: Posts sha256={} ({} bytes), PostHistory sha256={} ({} bytes) in {:.1f}s",
                item, posts_sha, got_posts, ph_sha, got_ph, hash_elapsed)

    rec["extraction"] = {
        "archive_sha256": expected_sha256,
        "archive_size": size,
        "members_count": len(names),
        "member_names": names,
        "posts_member_name": posts_name,
        "posthistory_member_name": ph_name,
        "posts_size_uncompressed": exp_posts,
        "posthistory_size_uncompressed": exp_ph,
        "posts_size_extracted": got_posts,
        "posthistory_size_extracted": got_ph,
        "posts_sha256": posts_sha,
        "posthistory_sha256": ph_sha,
        "sizes_match_listing": ok_sizes,
        "extraction_verified": True,
        "list_and_extract_elapsed_s": round(listing_elapsed, 2),
        "hashes_elapsed_s": round(hash_elapsed, 2),
        "extracted_paths_relative": {
            "Posts.xml": f"scratch/extract/{item}/Posts.xml",
            "PostHistory.xml": f"scratch/extract/{item}/PostHistory.xml",
        },
    }
    # Delete the 7z archive and chunk markers after extraction is verified.
    try:
        ap.unlink()
    except FileNotFoundError:
        pass
    mk = SCRATCH / "download" / item / "chunks_done.txt"
    if mk.exists():
        mk.unlink()
    rec["archive_deleted_after_extraction"] = not ap.exists()
    rec["archive_sha256_recorded_before_deletion"] = expected_sha256
    write_record(item, rec)
    df = shutil.disk_usage(str(ROOT))
    logger.info("Deleted verified archive for {}; disk free {:.1f} GB", item, df.free / 1e9)
    return rec


def main() -> int:
    _configure_logging()
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    item = sys.argv[1]
    force = "--force" in sys.argv[2:]
    try:
        rec = extract_item(item, force=force)
    except Exception as exc:  # noqa: BLE001
        logger.error("Extraction failed for {}: {}", item, exc)
        try:
            r = read_record(item)
            r.setdefault("extraction", {})["extraction_verified"] = False
            r.setdefault("extraction", {})["error"] = str(exc)
            write_record(item, r)
        except Exception:
            pass
        return 1
    logger.info("extract_release {} done: Posts={} bytes PostHistory={} bytes",
                item, rec["extraction"]["posts_size_extracted"], rec["extraction"]["posthistory_size_extracted"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
