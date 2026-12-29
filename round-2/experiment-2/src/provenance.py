"""Pinned Internet Archive dump provenance, download and extraction helpers.

Pinned source: Internet Archive item `stackexchange`, file `askubuntu.com.7z`.
Archive.org metadata record (verified during preparation):
  size      = 1,071,610,861 bytes
  sha1      = 15102a3bfa4578cd67ed34df8952ed5064184c7a
  mtime     = 1712475834 (2024-04-07 07:43:54 UTC)
  md5       = eb73b916968b8580e10f208941991eb3
  crc32     = 7c083c97

No alternative dump is silently substituted on mismatch.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

ARCHIVE_URL = "https://archive.org/download/stackexchange/askubuntu.com.7z"
ARCHIVE_EXPECTED_BYTES = 1_071_610_861
ARCHIVE_EXPECTED_SHA1 = "15102a3bfa4578cd67ed34df8952ed5064184c7a"
ARCHIVE_EXPECTED_MD5 = "eb73b916968b8580e10f208941991eb3"
ARCHIVE_METADATA_MITEME = 1712475834
ARCHIVE_TARGETS = ["Posts.xml", "PostHistory.xml"]
# Uncompressed member sizes reported by the archive listing (py7zr list()).
ARCHIVE_MEMBER_UNCOMPRESSED = {
    "Posts.xml": 1_400_891_844,
    "PostHistory.xml": 2_900_187_244,
}


def file_sha1(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk_size)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def file_md5(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk_size)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def verify_archive(archive_path: Path) -> dict:
    """Verify archive existence, byte size and sha1/md5 against pinned metadata."""
    info = {
        "archive_path": str(archive_path),
        "expected_bytes": ARCHIVE_EXPECTED_BYTES,
        "expected_sha1": ARCHIVE_EXPECTED_SHA1,
        "expected_md5": ARCHIVE_EXPECTED_MD5,
        "metadata_mtime_epoch": ARCHIVE_METADATA_MITEME,
        "source_url": ARCHIVE_URL,
        "exists": archive_path.exists(),
    }
    if not archive_path.exists():
        info.update({"actual_bytes": None, "size_match": False, "sha1": None,
                     "sha1_match": False, "md5": None, "md5_match": False, "ok": False})
        return info
    size = archive_path.stat().st_size
    info["actual_bytes"] = size
    info["size_match"] = size == ARCHIVE_EXPECTED_BYTES
    t0 = time.time()
    sha1 = file_sha1(archive_path)
    md5 = file_md5(archive_path)
    info["sha1"] = sha1
    info["md5"] = md5
    info["sha1_match"] = sha1 == ARCHIVE_EXPECTED_SHA1
    info["md5_match"] = md5 == ARCHIVE_EXPECTED_MD5
    info["verify_seconds"] = round(time.time() - t0, 2)
    info["ok"] = bool(info["size_match"] and info["sha1_match"] and info["md5_match"])
    return info


def download_archive(archive_path: Path, timeout: int = 1800) -> dict:
    """Download (or resume) the pinned archive with curl; return command record."""
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["curl", "-sS", "-L", "--fail", "--retry", "5", "--continue-at", "-",
           "-o", str(archive_path), ARCHIVE_URL]
    t0 = time.time()
    rec = {"cmd": cmd, "returncode": None, "elapsed_seconds": None, "error": None}
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        rec["returncode"] = proc.returncode
        rec["stderr_tail"] = (proc.stderr or "")[-2000:]
        rec["stdout_tail"] = (proc.stdout or "")[-2000:]
        if proc.returncode != 0:
            rec["error"] = f"curl exit {proc.returncode}"
    except Exception as exc:
        rec["error"] = f"{type(exc).__name__}: {exc}"
    rec["elapsed_seconds"] = round(time.time() - t0, 2)
    return rec


def extract_members(archive_path: Path, out_dir: Path, targets: list[str]) -> dict:
    """Extract only Posts.xml and PostHistory.xml using py7zr or system 7z/bsdtar."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rec = {"out_dir": str(out_dir), "targets": list(targets), "method": None,
           "elapsed_seconds": None, "errors": [], "member_sizes": {}}

    # If already extracted with expected uncompressed sizes, reuse (no re-extract).
    all_ok = True
    for t in targets:
        p = out_dir / t
        exp = ARCHIVE_MEMBER_UNCOMPRESSED.get(t)
        if not p.exists() or (exp is not None and p.stat().st_size != exp):
            all_ok = False
            break
    if all_ok:
        rec["method"] = "already_extracted_size_verified"
        for t in targets:
            rec["member_sizes"][t] = (out_dir / t).stat().st_size
        return rec

    # Try py7zr (pure-Python + stdlib lzma C decompression).
    try:
        import py7zr

        t0 = time.time()
        with py7zr.SevenZipFile(str(archive_path), "r") as z:
            z.extract(path=str(out_dir), targets=targets)
        rec["method"] = "py7zr"
        rec["elapsed_seconds"] = round(time.time() - t0, 2)
    except Exception as exc:
        rec["errors"].append(f"py7zr: {type(exc).__name__}: {exc}")

    # Verify presence; if absent, try system tools if present.
    def missing_targets():
        return [t for t in targets if not (out_dir / t).exists()]

    if missing_targets():
        for exe, args_fmt in (("7zz", ["x", "-y", "-o{out}", "-i!{t}", "{archive}"]),
                              ("7z", ["x", "-y", "-o{out}", "-i!{t}", "{archive}"]),
                              ("bsdtar", ["-xf", "{archive}", "-C", "{out}", "{t}"])):
            path = shutil.which(exe)
            if not path:
                continue
            for t in missing_targets():
                cmd = [path] + [a.format(out=str(out_dir), t=t, archive=str(archive_path))
                                for a in args_fmt]
                t0 = time.time()
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
                    rec["errors"].append(f"{exe}[{t}] rc={proc.returncode}: {(proc.stderr or '')[-500:]}")
                    if proc.returncode == 0 and (out_dir / t).exists():
                        rec["method"] = rec["method"] or exe
                except Exception as exc:
                    rec["errors"].append(f"{exe}[{t}]: {type(exc).__name__}: {exc}")
                if rec["elapsed_seconds"] is None:
                    rec["elapsed_seconds"] = round(time.time() - t0, 2)

    for t in targets:
        p = out_dir / t
        if p.exists():
            rec["member_sizes"][t] = p.stat().st_size
            exp = ARCHIVE_MEMBER_UNCOMPRESSED.get(t)
            if exp is not None and rec["member_sizes"][t] != exp:
                rec["errors"].append(
                    f"size mismatch for {t}: actual={rec['member_sizes'][t]} expected={exp}"
                )
        else:
            rec["errors"].append(f"missing extracted member {t}")
    rec["ok"] = all((out_dir / t).exists() for t in targets)
    return rec


def ensure_inputs(
    posts_xml_arg: Optional[str],
    posthistory_xml_arg: Optional[str],
    archive_path: Path,
    scratch_dir: Path,
    load_archive: bool = True,
) -> dict:
    """Resolve input XML paths; for the pinned dump verify provenance and extract.

    If explicit --posts-xml and --posthistory-xml paths are supplied, they are
    used directly as externally staged inputs (e.g. synthetic test fixtures);
    archive provenance is then recorded as explicit_paths mode.
    """
    result: dict = {
        "mode": None,
        "source_ok": None,
        "provenance": None,
        "posts_xml": None,
        "posthistory_xml": None,
        "posthistory_available": False,
        "extraction": None,
        "errors": [],
    }

    explicit_posts = Path(posts_xml_arg) if posts_xml_arg else None
    explicit_ph = Path(posthistory_xml_arg) if posthistory_xml_arg else None
    if explicit_posts is not None and explicit_ph is not None:
        result["mode"] = "explicit_paths"
        result["posts_xml"] = str(explicit_posts)
        result["posthistory_xml"] = str(explicit_ph)
        ok = explicit_posts.exists() and explicit_ph.exists()
        result["source_ok"] = ok
        result["posthistory_available"] = explicit_ph.exists()
        result["provenance"] = {
            "mode": "explicit_paths",
            "posts_xml": str(explicit_posts),
            "posts_xml_bytes": explicit_posts.stat().st_size if explicit_posts.exists() else None,
            "posthistory_xml": str(explicit_ph),
            "posthistory_xml_bytes": explicit_ph.stat().st_size if explicit_ph.exists() else None,
            "archive_verified": False,
        }
        if not ok:
            result["errors"].append("explicit input XML path missing")
        return result

    result["mode"] = "pinned_archive"
    prov = verify_archive(archive_path)
    if not prov["ok"]:
        if not archive_path.exists():
            dl = download_archive(archive_path)
            result["download"] = dl
            if dl.get("error"):
                result["errors"].append(f"download failed: {dl['error']}")
            prov = verify_archive(archive_path)
    result["provenance"] = prov
    if not prov["ok"]:
        result["source_ok"] = False
        result["errors"].append(
            "archive provenance mismatch (size/sha1/md5) against pinned metadata; not using alternative dump"
        )
        # Do not use unverified extracted files for the pinned source.
        return result

    extracted_dir = scratch_dir / "extracted"
    ex = extract_members(archive_path, extracted_dir, ARCHIVE_TARGETS)
    result["extraction"] = ex
    posts = extracted_dir / "Posts.xml"
    ph = extracted_dir / "PostHistory.xml"
    result["posts_xml"] = str(posts) if posts.exists() else None
    result["posthistory_xml"] = str(ph) if ph.exists() else None
    result["posthistory_available"] = ph.exists()
    if posts.exists():
        result["source_ok"] = True
    else:
        result["source_ok"] = False
        result["errors"].append("Posts.xml unavailable after extraction")
    if not ph.exists():
        result["errors"].append(
            "PostHistory.xml unavailable; parser audit/calibration will fail per fallback plan"
        )
    return result
