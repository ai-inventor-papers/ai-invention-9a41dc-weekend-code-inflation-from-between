#!/usr/bin/env python3
"""Store extracted Stack Exchange XML as row-aligned XML parts below 100 MiB each.

Each part is a valid standalone XML document with the original header/root and footer.
The row order and bytes are preserved exactly, and the concatenation of one header,
all row regions in part order, and one footer reconstructs the original extracted member.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import DATA_DIR, RESULTS_DIR, ROOT

MAX_PART_BYTES = 95 * 1024 * 1024  # 95 MiB, leaving a margin below the 100 MB deployment limit.
PART_MANIFEST_REL = "results/xml_split_parts.json"


def parts_dir_for(path: str | Path) -> Path:
    p = Path(path)
    return p.with_name(p.name + ".parts")


def resolve_xml_sources(path: str | Path) -> list[Path]:
    """Return [path] for a regular XML file, or sorted part files for a split XML source."""
    p = Path(path)
    if p.is_file():
        return [p]
    d = parts_dir_for(p)
    if d.is_dir():
        parts = sorted(d.glob("part_*.xml"))
        if parts:
            return parts
    raise FileNotFoundError(f"missing XML source or split parts for {p} ({d})")


def source_exists(path: str | Path) -> bool:
    p = Path(path)
    if p.is_file():
        return True
    return parts_dir_for(p).is_dir() and any(parts_dir_for(p).glob("part_*.xml"))


def source_original_size(path: str | Path) -> int | None:
    """Original un-split member size, from the file itself or the split manifest."""
    p = Path(path)
    if p.is_file():
        return p.stat().st_size
    manifest_path = ROOT / PART_MANIFEST_REL
    if manifest_path.exists():
        try:
            import json

            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            rec = (manifest.get("files") or {}).get(p.name)
            if rec and int(rec.get("source_original_size") or 0) > 0:
                return int(rec["source_original_size"])
        except Exception:
            pass
    return None


def _read_footer(src: Path, probe_bytes: int = 4096) -> bytes:
    size = src.stat().st_size
    with open(src, "rb") as fh:
        start = max(0, size - probe_bytes)
        fh.seek(start)
        tail = fh.read()
    if tail.endswith(b"\n"):
        body = tail[:-1]
    else:
        body = tail
    idx = body.rfind(b"\n")
    if idx < 0:
        raise ValueError(f"cannot locate final XML footer line in {src}")
    footer = body[idx + 1:]
    if not footer.lstrip().startswith(b"</"):
        raise ValueError(f"unexpected XML footer bytes in {src}: {footer[:80]!r}")
    return footer + (b"\n" if tail.endswith(b"\n") else b"")


def split_xml_file(src: str | Path, expected_sha256: str | None = None,
                   max_bytes: int = MAX_PART_BYTES) -> dict[str, Any]:
    """Split a row-per-line Stack Exchange XML file into valid parts under max_bytes.

    The original file is deleted only after all parts are written and verified to reconstruct it.
    """
    src = Path(src)
    if not src.is_file():
        raise FileNotFoundError(f"source XML is not a file: {src}")
    original_size = src.stat().st_size
    if max_bytes >= 100 * 1024 * 1024:
        raise ValueError("max_bytes must keep every part strictly below 100 MB")
    final_dir = parts_dir_for(src)
    tmp_dir = final_dir.with_name(final_dir.name + ".tmp")
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=False)

    footer = _read_footer(src)
    footer_len = len(footer)
    header_parts: list[bytes] = []
    header_len = 0
    orig_hash = hashlib.sha256()
    orig_bytes = 0
    row_bytes = 0
    row_count = 0
    parts: list[dict[str, Any]] = []

    # The state machine: header lines until the first row; then rows until a non-row footer.
    cur_file = None
    cur_hash = None
    cur_rows = 0
    cur_size = 0
    cur_path: Path | None = None
    seen_row = False
    seen_footer = False
    footer_lines: list[bytes] = []

    def open_part(index: int) -> None:
        nonlocal cur_file, cur_hash, cur_rows, cur_size, cur_path
        cur_path = tmp_dir / f"part_{index:04d}.xml"
        cur_file = open(cur_path, "wb")
        cur_hash = hashlib.sha256()
        cur_file.write(b"".join(header_parts))
        cur_hash.update(b"".join(header_parts))
        cur_size = header_len
        cur_rows = 0

    def close_part() -> None:
        nonlocal cur_file, cur_hash, cur_rows, cur_size, cur_path
        assert cur_file is not None and cur_path is not None
        cur_file.write(footer)
        cur_hash.update(footer)
        cur_size += footer_len
        cur_file.close()
        if cur_size >= 100 * 1024 * 1024:
            raise RuntimeError(f"part exceeds 100 MB limit: {cur_path} size={cur_size}")
        parts.append({
            "index": len(parts),
            "filename": cur_path.name,
            "size_bytes": cur_size,
            "sha256": cur_hash.hexdigest(),
            "row_count": cur_rows,
        })
        cur_file = None
        cur_hash = None
        cur_rows = 0
        cur_size = 0
        cur_path = None

    with open(src, "rb") as fh:
        for line in fh:
            orig_bytes += len(line)
            orig_hash.update(line)
            is_row = line.lstrip().startswith(b"<row ")
            if seen_footer:
                if is_row:
                    raise ValueError(f"row found after footer line in {src}")
                footer_lines.append(line)
                continue
            if not seen_row:
                if not is_row:
                    header_parts.append(line)
                    header_len += len(line)
                    continue
                seen_row = True
                header_bytes = b"".join(header_parts)
                if len(header_bytes) != header_len:
                    raise RuntimeError("header bytes mismatch")
                open_part(0)
                # add this first row below
            if is_row:
                row_bytes += len(line)
                row_count += 1
                # Start a new part when this row plus the footer would exceed max_bytes.
                if cur_rows > 0 and cur_size + len(line) + footer_len > max_bytes:
                    close_part()
                    open_part(len(parts))
                if header_len + len(line) + footer_len > max_bytes:
                    raise RuntimeError(f"single row too large for max_bytes: {len(line)} bytes")
                assert cur_file is not None
                cur_file.write(line)
                cur_hash.update(line)
                cur_size += len(line)
                cur_rows += 1
            else:
                seen_footer = True
                footer_lines.append(line)

    if not seen_row:
        raise ValueError(f"no <row> lines found in {src}")
    if cur_file is not None:
        close_part()
    if not parts:
        raise RuntimeError(f"no parts written for {src}")
    observed_footer = b"".join(footer_lines)
    if observed_footer != footer:
        raise ValueError(
            f"footer mismatch for {src}: expected {footer[:80]!r}, observed {observed_footer[:80]!r}"
        )
    if orig_bytes != original_size:
        raise RuntimeError(f"read byte count mismatch for {src}: {orig_bytes} != {original_size}")
    if expected_sha256 is not None and orig_hash.hexdigest() != expected_sha256:
        raise RuntimeError(
            f"original SHA-256 mismatch for {src}: {orig_hash.hexdigest()} != {expected_sha256}"
        )
    if any(int(p["size_bytes"]) >= 100 * 1024 * 1024 for p in parts):
        raise RuntimeError("a split part is at least 100 MB")

    # Move the verified parts directory into its final location and then delete the source.
    if final_dir.exists():
        shutil.rmtree(final_dir)
    os.replace(tmp_dir, final_dir)
    src.unlink()

    header_bytes = b"".join(header_parts)
    rel_parts = []
    for p in parts:
        rel_parts.append({
            **p,
            "path": str((final_dir / p["filename"]).resolve().relative_to(ROOT.resolve())),
        })
    return {
        "source_path": str(src.resolve().relative_to(ROOT.resolve())),
        "source_original_size": original_size,
        "source_original_sha256": orig_hash.hexdigest(),
        "header_len": header_len,
        "header_sha256": hashlib.sha256(header_bytes).hexdigest(),
        "footer_len": footer_len,
        "footer_sha256": hashlib.sha256(footer).hexdigest(),
        "row_count": row_count,
        "row_bytes": row_bytes,
        "parts_dir": str(final_dir.resolve().relative_to(ROOT.resolve())),
        "parts": rel_parts,
        "parts_count": len(parts),
        "total_part_bytes": sum(int(p["size_bytes"]) for p in parts),
        "max_part_size_bytes": max(int(p["size_bytes"]) for p in parts),
        "max_bytes_target": max_bytes,
        "split_ok": True,
    }


def save_split_manifest(records: dict[str, dict[str, Any]], merge_existing: bool = True) -> None:
    """Write results/xml_split_parts.json with relative paths only."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / "xml_split_parts.json"
    files: dict[str, Any] = {}
    if merge_existing and path.exists():
        try:
            import json

            old = json.loads(path.read_text(encoding="utf-8"))
            files.update(old.get("files") or {})
        except Exception:
            pass
    files.update(records)
    payload = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "max_part_bytes_limit": 100 * 1024 * 1024,
        "max_part_bytes_target": MAX_PART_BYTES,
        "storage": "row-aligned standalone XML parts under 100 MB each; one original header plus all row regions plus one footer reconstructs the original member",
        "files": files,
    }
    path.write_text(__import__("json").dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def split_extracted_members() -> dict[str, Any]:
    """Split the two kept extracted XML files, using SHA-256 values recorded in extracted_members.json."""
    import json

    extraction_path = RESULTS_DIR / "extracted_members.json"
    expected: dict[str, str] = {}
    if extraction_path.exists():
        ext = json.loads(extraction_path.read_text(encoding="utf-8"))
        for name, rec in (ext.get("extracted") or {}).items():
            if rec.get("sha256"):
                expected[name] = str(rec["sha256"])
    records: dict[str, dict[str, Any]] = {}
    for name in ("Posts.xml", "PostHistory.xml"):
        src = DATA_DIR / name
        if src.is_file():
            rec = split_xml_file(src, expected_sha256=expected.get(name))
            records[name] = rec
        elif source_exists(src):
            # Already split: keep existing manifest record if present.
            manifest_path = RESULTS_DIR / "xml_split_parts.json"
            if manifest_path.exists():
                old = json.loads(manifest_path.read_text(encoding="utf-8"))
                rec = (old.get("files") or {}).get(name)
                if rec:
                    records[name] = rec
                    continue
            raise RuntimeError(f"{src} is already split but no manifest record exists for {name}")
        else:
            raise FileNotFoundError(f"missing extracted XML source: {src}")
    save_split_manifest(records, merge_existing=True)
    return records


def main() -> int:
    res = split_extracted_members()
    for name, rec in res.items():
        print(name, rec["parts_count"], rec["source_original_size"], rec["max_part_size_bytes"],
              rec["source_original_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
