#!/usr/bin/env python3
"""Fixed protocol constants for the post-April-2024 Ask Ubuntu release sweep experiment."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRATCH = ROOT / "scratch"
RESULTS = ROOT / "results"
CHECKPOINTS = ROOT / "checkpoints"

# --- Sweep protocol constants (shared protocol, verbatim) -----------------------------------
CUTOFF = 1712475834              # 2024-04-07 07:43:54 UTC
EXPECTED_QUESTION_COUNT = 408150  # 2026 live-API survivor target
SEED = 20261229
DRAWS = 10000
CLOSE_WINDOW = 14 * 86400        # seconds (1,209,600)
BOUNDARY_WINDOW = 7 * 86400      # seconds for q_last7_before / q_first7_after

# Ten official Ask Ubuntu data-dump releases published after 2024-04-07 on archive.org
RELEASES = [
    "stackexchange_20240630_revised",
    "stackexchange_20240930",
    "stackexchange_20241231",
    "stackexchange_20250331",
    "stackexchange_20250630_rev2",
    "stackexchange_20250930",
    "stackexchange_20251231",
    "stackexchange_20260331",
    "stackexchange_20260630",
    "stackexchange_20260930",
]
LATEST_RELEASE = RELEASES[-1]
ARCHIVE_FILENAME = "askubuntu.com.7z"
ARTIFICIAL_IDS = frozenset((1000000001, 1000000010))

# Sizes / runtime assumptions for the latest release (smoke-check expectations, not gate inputs)
LATEST_EXPECTED_SIZE = 1150048747
LATEST_EXPECTED_SHA1 = "9180981127c1df58b1380ed3b110550ee320f522"
LATEST_EXPECTED_MTIME = 1791750892
LATEST_EXPECTED_Q_ALL = 425349
LATEST_EXPECTED_ELIGIBLE = 408157

# Thresholds (weekend minus weekday sign convention)
THRESH_CHARS = 20.0
THRESH_PROSE = 5.0
THRESH_SHARE = 0.02
MIN_STRATA = 300
MAX_SHARE_HALF_WIDTH = 0.02
MAX_POOLED_CHARS_HALF_WIDTH = 20.0

# Calibration gate
CALIB_WEEKDAY_ID = 1509657
CALIB_WEEKEND_ID = 1509701
CALIB_OWNER = 217641
CALIB_WEEKDAY_DATE = "2024-04-05"   # Friday
CALIB_WEEKEND_DATE = "2024-04-06"   # Saturday
CALIB_WEEKDAY_TAGS = {"22.04", "kubuntu", "kde", "plasma"}
CALIB_WEEKEND_TAGS = {"22.04", "kubuntu", "networking", "network-manager", "internet"}
CALIB_WEEKDAY_EXPECTED = {"code": 146, "raw": 504, "outside": 358, "prose": 72, "share": 0.290}
CALIB_WEEKEND_EXPECTED = {"code": 0, "raw": 584, "outside": 584, "prose": 114, "share": 0.0}
CALIB_IDS = (CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID)

# Parser audit
AUDIT_N = 200
AUDIT_SEED = SEED
AUDIT_MIN_AGREE = 190
AUDIT_TOL_CODE = 2
AUDIT_TOL_RAW = 2
AUDIT_TOL_PROSE = 1

# Tag-type taxonomy (protocol, verbatim lists)
CODENAMES = frozenset(
    "warty hoary breezy dapper edgy feisty gutsy hardy intrepid jaunty karmic lucid "
    "maverick natty oneiric precise quantal raring saucy trusty utopic vivid wily "
    "xenial yakkety zesty artful bionic cosmic disco eoan focal groovy hirsute impish "
    "jammy kinetic lunar mantic noble oracular plucky questing".split()
)
FLAVORS = frozenset(
    "ubuntu ubuntu-server ubuntu-desktop ubuntu-mate ubuntu-studio ubuntu-gnome "
    "ubuntu-budgie ubuntu-kylin edubuntu kubuntu lubuntu xubuntu budgie kylin "
    "elementary-os ubuntu-core ubuntu-touch lts".split()
)
RELEASE_VERSION_RE = re.compile(r"^[0-9]{2}\.[0-9]{2}(\.[0-9]+)?$")

# PostHistoryTypeId semantics (official Stack Exchange schema docs)
BODY_INITIAL_TYPE = 2
BODY_EDIT_TYPES_DEFAULT = frozenset((5, 8))   # Edit Body + Rollback Body
EXTRA_BODY_CANDIDATE_TYPES = frozenset((24,))  # Suggested Edit Applied


def tag_is_metadata(tag: str) -> bool:
    """Every tag belongs to exactly one class: release-version metadata or topic."""
    t = tag.lower()
    return bool(RELEASE_VERSION_RE.fullmatch(t)) or t in CODENAMES or t in FLAVORS


def tag_class(tag: str) -> str:
    return "metadata" if tag_is_metadata(tag) else "topic"


# Analysis measure names in canonical order (raw, code, outside, prose, share)
MEASURES = ("raw", "code", "outside", "prose", "share")
ROUTE_NAMES = {
    0: "fallback_posts_body_no_type2",
    1: "posts_body_single_body_revision",
    2: "rendered_initial_markdown",
}
