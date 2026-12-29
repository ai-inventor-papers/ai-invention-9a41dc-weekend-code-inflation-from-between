#!/usr/bin/env python3
"""Fixed protocol constants for the Ask Ubuntu weekday/weekend experiment."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Pinned corpus identity (Internet Archive item stackexchange, snapshot 1712475834)
ITEM = "stackexchange"
ARCHIVE_FILENAME = "askubuntu.com.7z"
ARCHIVE_SIZE = 1071610861
ARCHIVE_SHA1 = "15102a3bfa4578cd67ed34df8952ed5064184c7a"
SNAPSHOT = 1712475834  # 2024-04-07 07:43:54 UTC
EXPECTED_QUESTION_COUNT = 408150

SEED = 20261229
DRAWS = 10000
CLOSE_WINDOW = 14 * 86400  # seconds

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

# PostHistoryTypeId semantics (official Stack Exchange schema docs):
# 1 Initial Title, 2 Initial Body, 3 Initial Tags, 4 Edit Title, 5 Edit Body,
# 6 Edit Tags, 7 Rollback Title, 8 Rollback Body, 9 Rollback Tags, ...
BODY_INITIAL_TYPE = 2
BODY_EDIT_TYPES_DEFAULT = frozenset((5, 8))  # Edit Body + Rollback Body
# Types to check as conservative "unexpected non-type2 body revision" candidates.
EXTRA_BODY_CANDIDATE_TYPES = frozenset((24,))  # Suggested Edit Applied


def tag_is_metadata(tag: str) -> bool:
    """Every tag belongs to exactly one class: release-version metadata or topic."""
    t = tag.lower()
    return bool(RELEASE_VERSION_RE.fullmatch(t)) or t in CODENAMES or t in FLAVORS


def tag_class(tag: str) -> str:
    return "metadata" if tag_is_metadata(tag) else "topic"
