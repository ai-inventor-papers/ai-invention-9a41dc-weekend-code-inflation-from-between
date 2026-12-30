#!/usr/bin/env python3
"""Entry point for the September 2026 Ask Ubuntu dump provenance and count check.

Runs STEP 0-8 of the artifact plan: metadata provenance verification, download/reuse,
extraction, Posts census, PostHistory diagnostics, calibration pair, SHA-ordered parser
audit, gates/outcome, and independent-evidence assembly. Writes full_method_out.json once.
"""
from __future__ import annotations

import os
import resource
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))  # never run from an untrusted cwd; keep src/ importable

# BLAS/OpenMP thread caps before importing numpy (2-vCPU cgroup pod).
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

# Hard container-aware caps: 12 GiB virtual address space (16 GiB cgroup memory.max)
# and 7200 s CPU-time guard. RLIMIT_AS stays below the cgroup limit so lxml/numpy raise
# MemoryError instead of an unrecoverable OOM kill.
RAM_CAP = 12 * 1024**3
CPU_CAP = 7200
try:
    resource.setrlimit(resource.RLIMIT_AS, (RAM_CAP, RAM_CAP))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_CAP, CPU_CAP + 120))
except (ValueError, OSError) as exc:
    print(f"resource limit note: {exc}", file=sys.stderr)

from src.experiment import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
