#!/usr/bin/env python3
"""STEP 2: list askubuntu.com.7z members, extract Posts.xml + PostHistory.xml, verify, clean up.

The verified 7z is opened with py7zr; the full member listing is recorded to
results/archive_members.json.  Only Posts.xml and PostHistory.xml are extracted (matched by
basename; unique required).  Extraction goes to scratch/extract_tmp, then verified sizes are
checked against the 7z listing, SHA-256 of each XML is computed and recorded to
results/extracted_members.json, and the two verified XML files are moved to data/extracted/,
split into row-aligned standalone XML parts below 100 MiB each, and kept for later rounds.
Only after verification are the original oversized XML files, the 7z archive and chunk part
files deleted.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger

from src.config import (
    ARCHIVE_BASENAME,
    ARCHIVE_SIZE,
    ARCHIVE_SHA1,
    DOWNLOAD_DIR,
    EXTRACTED_DIR,
    PARTS_DIR,
    RESULTS_DIR,
    ROOT,
    SCRATCH_DIR,
)
from src.utils import jsonable, read_json, sha1_and_sha256_file, sha256_file, write_json
from src.xmlparts import split_xml_file, save_split_manifest

TARGET_BASENAMES = ("Posts.xml", "PostHistory.xml")


def _member_record(info: Any) -> dict:
    return {
        "filename": str(info.filename),
        "uncompressed": int(info.uncompressed) if info.uncompressed is not None else None,
        "compressed": int(info.compressed) if info.compressed is not None else None,
        "is_directory": bool(info.is_directory),
        "creationtime": str(info.creationtime) if info.creationtime is not None else None,
    }


def _extract_with_py7zr(archive: Path, targets: list[str], out_dir: str, single_fallback: bool = False) -> dict:
    """Try py7zr extraction; if the batch call fails retry each target alone."""
    try:
        import py7zr

        with py7zr.SevenZipFile(archive, mode="r") as z:
            z.extract(path=out_dir, targets=targets)
        return {"ok": True, "mode": "py7zr_batch", "error": None}
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"py7zr batch extraction failed: {exc}")
        if not single_fallback:
            return {"ok": False, "mode": "py7zr_batch", "error": str(exc)}
        errors = []
        for t in targets:
            try:
                import py7zr

                with py7zr.SevenZipFile(archive, mode="r") as z:
                    z.extract(path=out_dir, targets=[t])
            except Exception as exc2:  # noqa: BLE001
                errors.append(f"{t}: {exc2}")
        if errors:
            return {"ok": False, "mode": "py7zr_single_target", "error": "; ".join(errors)}
        return {"ok": True, "mode": "py7zr_single_target", "error": None}


def run_extraction(download_result: dict | None = None) -> dict:
    """List members, extract the two XML members, verify sizes/hash, move and clean up."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)
    archive = DOWNLOAD_DIR / ARCHIVE_BASENAME
    out: dict[str, Any] = {"extract_ok": False, "error": None, "members": [], "extracted": {}}

    if not archive.exists():
        out["error"] = f"archive missing: {archive}"
        write_json(RESULTS_DIR / "extracted_members.json", out)
        return out

    t0 = time.time()
    actual_size = archive.stat().st_size
    sha1, sha256 = sha1_and_sha256_file(archive)
    dl_record = {}
    rec_path = RESULTS_DIR / "archive_download_record.json"
    if rec_path.exists():
        dl_record = read_json(rec_path)
    record_sha256 = dl_record.get("downloaded_sha256") or dl_record.get("recorded_sha256")
    checks = {
        "archive_size_matches_pinned": actual_size == ARCHIVE_SIZE,
        "archive_sha1_matches_pinned": sha1 == ARCHIVE_SHA1,
        "archive_sha256_matches_download_record": (record_sha256 is None or sha256 == record_sha256),
    }
    out["archive_verification"] = {"size": actual_size, "sha1": sha1, "sha256": sha256,
                                   "checks": checks, "download_record_sha256": record_sha256}
    if not all(checks.values()):
        out["error"] = f"archive failed pre-extraction verification: {checks}"
        write_json(RESULTS_DIR / "extracted_members.json", out)
        return out

    try:
        import py7zr

        with py7zr.SevenZipFile(archive, mode="r") as z:
            infos = z.list()
        members = [_member_record(i) for i in infos]
        (RESULTS_DIR / "archive_members.json").write_text(
            json.dumps(jsonable(members), indent=2) + "\n", encoding="utf-8"
        )
        out["members"] = members
        by_basename: dict[str, list[str]] = {}
        for m in members:
            if m["is_directory"]:
                continue
            base = os.path.basename(m["filename"].replace("\\", "/"))
            by_basename.setdefault(base, []).append(m["filename"])
        target_members: dict[str, str] = {}
        missing = []
        ambiguous = []
        for base in TARGET_BASENAMES:
            hits = by_basename.get(base, [])
            if len(hits) == 0:
                missing.append(base)
            elif len(hits) > 1:
                ambiguous.append(f"{base}: {hits}")
            else:
                target_members[base] = hits[0]
        if missing or ambiguous:
            out["error"] = f"member lookup failed: missing={missing} ambiguous={ambiguous}"
            write_json(RESULTS_DIR / "extracted_members.json", out)
            return out
        listing_uncompressed = {m["filename"]: m["uncompressed"] for m in members}
        logger.info(f"archive member listing: {len(members)} entries; targets={target_members}")
        targets = [target_members[b] for b in TARGET_BASENAMES]

        tmp_dir = SCRATCH_DIR / "extract_tmp"
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        tmp_dir.mkdir(parents=True, exist_ok=True)
        res = _extract_with_py7zr(archive, targets, str(tmp_dir), single_fallback=True)
        if not res["ok"]:
            # System 7z fallback if present (the container has none, but handle it generically).
            exe = shutil.which("7z")
            if exe:
                try:
                    import subprocess

                    cmd = [exe, "x", "-y", f"-o{tmp_dir}", str(archive)] + targets
                    cp = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
                    if cp.returncode == 0:
                        res = {"ok": True, "mode": "system_7z", "error": None}
                    else:
                        res["error"] += f"; system 7z rc={cp.returncode}: {cp.stderr[-500:]}"
                except Exception as exc:  # noqa: BLE001
                    res["error"] += f"; system 7z fallback failed: {exc}"
        out["extraction_method"] = res["mode"]
        if not res["ok"]:
            out["error"] = f"extraction failed: {res['error']}"
            write_json(RESULTS_DIR / "extracted_members.json", out)
            return out

        # Locate extracted files (member names may carry a folder prefix) and move to data/extracted/<basename>.
        extracted: dict[str, dict] = {}
        sizes_ok = True
        for base in TARGET_BASENAMES:
            member_name = target_members[base]
            direct = tmp_dir / member_name
            if direct.exists():
                src = direct
            else:
                cand = list(tmp_dir.glob(f"**/{base}"))
                if len(cand) != 1:
                    out["error"] = f"cannot locate extracted {base}: found {[str(c) for c in cand]}"
                    write_json(RESULTS_DIR / "extracted_members.json", out)
                    return out
                src = cand[0]
            dest = EXTRACTED_DIR / base
            os.replace(src, dest)
            size = dest.stat().st_size
            expected = listing_uncompressed.get(member_name)
            size_match = expected is not None and size == int(expected)
            sizes_ok = sizes_ok and size_match
            sha = sha256_file(dest)
            extracted[base] = {
                "member": member_name,
                "size": size,
                "listing_uncompressed": int(expected) if expected is not None else None,
                "size_matches_listing": bool(size_match),
                "sha256": sha,
                "path": str(dest.relative_to(ROOT)),
            }
            logger.info(f"extracted {base}: size={size} listing={expected} match={size_match} sha256={sha}")
        out["extracted"] = extracted
        out["target_members"] = target_members
        out["sizes_match_listing"] = sizes_ok

        # Clean now-empty tmp extraction tree if it exists and contains only directories.
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)

        if not sizes_ok:
            out["error"] = "extracted member sizes do not match the 7z listing"
            write_json(RESULTS_DIR / "extracted_members.json", out)
            return out

        # Convert each verified XML member to row-aligned standalone parts below 100 MB.
        # The original oversized file is deleted only after parts reconstruct its recorded SHA-256.
        split_records: dict[str, dict] = {}
        for base in TARGET_BASENAMES:
            rec = split_xml_file(EXTRACTED_DIR / base, expected_sha256=extracted[base]["sha256"])
            split_records[base] = rec
            extracted[base]["path"] = rec["parts_dir"]
            extracted[base]["storage"] = "row_aligned_xml_parts"
            extracted[base]["parts_dir"] = rec["parts_dir"]
            extracted[base]["parts_count"] = rec["parts_count"]
            extracted[base]["max_part_size_bytes"] = rec["max_part_size_bytes"]
            logger.info(
                f"split {base}: parts={rec['parts_count']} original_size={rec['source_original_size']} "
                f"max_part={rec['max_part_size_bytes']} sha256={rec['source_original_sha256']}"
            )
        save_split_manifest(split_records, merge_existing=True)
        out["xml_split_parts"] = {
            name: {k: rec[k] for k in (
                "source_original_size", "source_original_sha256", "parts_dir", "parts_count",
                "total_part_bytes", "max_part_size_bytes",
            )}
            for name, rec in split_records.items()
        }

        # Delete archive + chunk parts only after extraction verification.
        deleted_parts = 0
        deleted_part_bytes = 0
        if PARTS_DIR.exists():
            for p in sorted(PARTS_DIR.glob("*.part")):
                deleted_part_bytes += p.stat().st_size
                p.unlink()
                deleted_parts += 1
            for leftover in PARTS_DIR.glob("*.tmp"):
                leftover.unlink()
            try:
                PARTS_DIR.rmdir()
            except OSError:
                pass
        archive_deleted = False
        if archive.exists():
            archive.unlink()
            archive_deleted = True
        out["cleanup"] = {
            "archive_path": f"scratch/download/{ARCHIVE_BASENAME}",
            "archive_deleted_after_verification": archive_deleted,
            "download_parts_deleted": deleted_parts,
            "download_parts_bytes_deleted": deleted_part_bytes,
            "archive_bytes_deleted": actual_size,
        }
        out["extract_ok"] = True

        record = {
            "archive": {
                "path": "scratch/download/askubuntu.com.7z (deleted after extraction verification)",
                "size": actual_size,
                "sha1": sha1,
                "sha256": sha256,
                "deleted_after_verification": archive_deleted,
            },
            "members": members,
            "members_total": len(members),
            "target_members": target_members,
            "listing_uncompressed": {b: listing_uncompressed[target_members[b]] for b in TARGET_BASENAMES},
            "extracted": extracted,
            "extracted_dir": "data/extracted",
            "xml_split_parts": {
                name: {
                    "manifest": "results/xml_split_parts.json",
                    "parts_dir": rec["parts_dir"],
                    "parts_count": rec["parts_count"],
                    "total_part_bytes": rec["total_part_bytes"],
                    "max_part_size_bytes": rec["max_part_size_bytes"],
                    "source_original_size": rec["source_original_size"],
                    "source_original_sha256": rec["source_original_sha256"],
                }
                for name, rec in split_records.items()
            },
            "sizes_match_listing": sizes_ok,
            "extract_ok": True,
            "cleanup": out["cleanup"],
            "extraction_method": res["mode"],
            "elapsed_s": round(time.time() - t0, 2),
        }
        write_json(RESULTS_DIR / "extracted_members.json", record)
        out["record"] = record
        logger.info(f"extraction verified; archive and {deleted_parts} part files deleted after verification")
        return out
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"extraction exception: {exc}"
        logger.error(f"extraction failed: {exc}")
        write_json(RESULTS_DIR / "extracted_members.json", out)
        return out


def main() -> int:
    from src.utils import setup_logging

    setup_logging("extract")
    res = run_extraction()
    if not res["extract_ok"]:
        logger.error(f"extraction failure: {res['error']}")
        return 2
    logger.info("archive members extracted and verified; archive deleted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
