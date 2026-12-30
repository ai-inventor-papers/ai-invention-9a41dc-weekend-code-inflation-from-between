#!/usr/bin/env python3
"""Shared JSON, hashing, fingerprint and logging helpers (no NaN / Null emitted)."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from loguru import logger

from src.config import ROOT


def setup_logging(log_name: str = "run") -> None:
    """Configure loguru to stdout plus logs/<log_name>.log (truncated long lines are our own choice)."""
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    log_dir = ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger.add(str(log_dir / f"{log_name}.log"), rotation="30 MB", level="DEBUG")


def jsonable(obj: Any) -> Any:
    """Convert numpy scalars/arrays and non-finite floats to strict-JSON-safe values."""
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [jsonable(v) for v in obj.tolist()]
    if isinstance(obj, (np.integer,)):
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
    path.write_text(text + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def sha256_file(path: Path, chunk_bytes: int = 4 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk_bytes)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha1_and_sha256_file(path: Path, chunk_bytes: int = 4 * 1024 * 1024) -> tuple[str, str]:
    h1 = hashlib.sha1()
    h256 = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk_bytes)
            if not b:
                break
            h1.update(b)
            h256.update(b)
    return h1.hexdigest(), h256.hexdigest()


def sample_fingerprint(ids: list[int] | np.ndarray) -> str:
    """SHA-256 hex digest of ids sorted ascending and joined by newline (no trailing newline)."""
    vals = sorted(int(v) for v in ids)
    joined = "\n".join(str(v) for v in vals)
    return hashlib.sha256(joined.encode("ascii")).hexdigest()


def sha_key_fingerprint(ids: list[int]) -> str:
    """Same fingerprint convention as the dependency audit helper: sorted ids joined by newline."""
    return sample_fingerprint(ids)


def settings_hash(payload: dict) -> str:
    return hashlib.sha256(
        json.dumps(jsonable(payload), sort_keys=True, ensure_ascii=True).encode("ascii")
    ).hexdigest()


def environment_record() -> dict:
    try:
        import lxml
        lxml_v = getattr(lxml, "__version__", "unknown")
    except Exception:  # pragma: no cover
        lxml_v = "unavailable"
    try:
        import py7zr
        py7zr_v = getattr(py7zr, "__version__", "unknown")
    except Exception:  # pragma: no cover
        py7zr_v = "unavailable"
    try:
        import requests
        requests_v = getattr(requests, "__version__", "unknown")
    except Exception:  # pragma: no cover
        requests_v = "unavailable"
    try:
        import markdown as _md
        md_v = getattr(_md, "__version__", "unknown")
    except Exception:  # pragma: no cover
        md_v = "unavailable"
    try:
        import loguru as _lg
        loguru_v = getattr(_lg, "__version__", "unknown")
    except Exception:  # pragma: no cover
        loguru_v = "unavailable"
    return {
        "python": sys.version.split()[0],
        "python_full": sys.version.split()[0],
        "numpy": np.__version__,
        "markdown": md_v,
        "lxml": lxml_v,
        "py7zr": py7zr_v,
        "requests": requests_v,
        "loguru": loguru_v,
    }


def write_csv_rows(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow(jsonable(r))
