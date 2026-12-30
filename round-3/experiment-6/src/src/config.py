#!/usr/bin/env python3
"""Fixed constants for the 2026-09-30 Ask Ubuntu release check (gen_plan_experiment_3_idx3).

The shared protocol constants are copied verbatim from the plan; only the pinned
archive identity changes from the April 2024 item to stackexchange_20260930.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"
DATA_DIR = ROOT / "data" / "extracted"
SCRATCH_DIR = ROOT / "scratch"
DOWNLOAD_DIR = SCRATCH_DIR / "download"
PARTS_DIR = DOWNLOAD_DIR / "parts"
EXTRACTED_DIR = DATA_DIR  # split Posts.xml.parts / PostHistory.xml.parts kept as deliverables

EXPERIMENT_ID = "gen_plan_experiment_3_idx3"

# ---------------------------------------------------------------------------
# Pinned archive identity (verified against archive.org metadata before use)
# ---------------------------------------------------------------------------
ITEM_ID = "stackexchange_20260930"
ARCHIVE_BASENAME = "askubuntu.com.7z"          # look up by unique basename in metadata listing
ARCHIVE_SIZE = 1150048747
ARCHIVE_SHA1 = "9180981127c1df58b1380ed3b110550ee320f522"
ARCHIVE_MTIME = "1791750892"                   # normalised decimal string
METADATA_URL = "https://archive.org/metadata/stackexchange_20260930"
DOWNLOAD_FALLBACK_URL = (
    "https://archive.org/download/stackexchange_20260930/"
    "stackexchange_20260930/askubuntu.com.7z?download=1"
)
N_WORKERS = 24
CHUNK_BYTES = 2 * 1024 * 1024
MAX_ATTEMPTS = 10
METADATA_ATTEMPTS = 5

# ---------------------------------------------------------------------------
# Shared protocol constants
# ---------------------------------------------------------------------------
SNAPSHOT = 1712475834            # 2024-04-07 07:43:54 UTC  (protocol strict cutoff)
CUTOFF = SNAPSHOT
DAY_START = 1712448000          # 2024-04-07T00:00:00Z
NEXT_DAY_START = 1712534400     # 2024-04-08T00:00:00Z
EXPECTED_QUESTION_COUNT = 408150
REPORTED_STRICT_COUNT = 408157   # reported strict pre-epoch count, 7 above 408,150

ARTIFICIAL_POST_IDS = (1000000001, 1000000010)
ARTIFICIAL_SET = frozenset(ARTIFICIAL_POST_IDS)

QUESTION_POSTTYPE = "1"

SEED = 20261229
CLOSE_WINDOW = 14 * 86400  # 1,209,600 seconds (protocol value; contrast not run here)

# Protocol thresholds (fixed; copied for consistency; contrast not run in this piece)
THRESH_CHARS = 20.0
THRESH_PROSE = 5.0
THRESH_SHARE = 0.02
MIN_STRATA = 300
MAX_SHARE_HALF_WIDTH = 0.02
MAX_POOLED_CHARS_HALF_WIDTH = 20.0

# ---------------------------------------------------------------------------
# Calibration pair (fixed expectations from the shared protocol)
# ---------------------------------------------------------------------------
CALIBRATION = {
    1509657: {
        "expected_utc_date": "2024-04-05",   # Friday => weekday
        "expected_is_weekend": False,
        "expected_owner": 217641,
        "expected_tags": ["22.04", "kde", "kubuntu", "plasma"],
        "expected": {"code": 146, "raw": 504, "outside": 358, "prose": 72, "share": 0.290},
    },
    1509701: {
        "expected_utc_date": "2024-04-06",   # Saturday => weekend
        "expected_is_weekend": True,
        "expected_owner": 217641,
        "expected_tags": ["22.04", "internet", "kubuntu", "network-manager", "networking"],
        "expected": {"code": 0, "raw": 584, "outside": 584, "prose": 114, "share": 0.0},
    },
}
CALIBRATION_IDS = tuple(sorted(CALIBRATION))

# ---------------------------------------------------------------------------
# Parser audit (fixed: seed 20261229, N=200, tolerances 2/2/1, gate >=190)
# ---------------------------------------------------------------------------
AUDIT_N = 200
AUDIT_SEED = SEED
AUDIT_MIN_AGREE = 190
AUDIT_TOL_CODE = 2
AUDIT_TOL_RAW = 2
AUDIT_TOL_PROSE = 1

# ---------------------------------------------------------------------------
# Conservative unexpected-body type policy (type 24 Suggested Edit Applied)
# ---------------------------------------------------------------------------
EXTRA_BODY_CANDIDATE_TYPES = frozenset((24,))
TYPE24_POLICY_MIN_MEAN_TEXT_LEN = 100

# Pinned software versions recorded in results/settings.json
PYTHON_VERSION_EXPECTED = "3.12"
PINNED = {"numpy": "2.6.0", "markdown": "3.11.5"}
