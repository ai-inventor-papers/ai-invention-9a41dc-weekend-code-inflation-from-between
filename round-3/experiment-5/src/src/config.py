"""Protocol constants for experiment gen_plan_experiment_2_idx2.

Is 408,150 the live Stack Exchange count of Ask Ubuntu questions posted before
7 April 2024, and does it equal the April 2024 dump minus deleted questions plus
new April questions?

All protocol constants live here, so method.py, results/audit_from_logs.py and
the offline tests use one frozen definition.  No absolute server paths are
stored in any output: paths are relative to the workspace root.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXPERIMENT_ID = "gen_plan_experiment_2_idx2"
DEPENDENCY_ARTIFACT = "art_yKVwfj3GK0je"
DEPENDENCY_TITLE = "Weekend and weekday question length on Ask Ubuntu"

API_BASE = "https://api.stackexchange.com/2.3/"
SITE = "askubuntu"
QUERY_DATE = "2026-12-29"
PLAN_QUOTA = 300  # requests/day per IP without an API key

# ---------------------------------------------------------------------------
# Pinned April 2024 dump constants (staged from dependency art_yKVwfj3GK0je)
# ---------------------------------------------------------------------------
EXPECTED_D = 414451
EXPECTED_WEEKDAY_COUNT = 309157
EXPECTED_WEEKEND_COUNT = 105294
EXPECTED_E0 = 1711927986  # max CreationDate epoch in the pinned dump (E0)
EXPECTED_E1 = 1712358659  # creation epoch of calibration post 1509657 (E1)
EXPECTED_E2 = 1712423280  # creation epoch of calibration post 1509701 (E2)
EXPECTED_C = 1712475834   # snapshot epoch (C) = 2024-04-07T07:43:54Z

EXPECTED_MAX_CREATIONDATE = "2024-03-31T23:33:06Z"
EXPECTED_SNAPSHOT_UTC = "2024-04-07T07:43:54Z"

EXPECTED_ARCHIVE_NAME = "askubuntu.com.7z"
EXPECTED_ARCHIVE_SIZE = 1071610861
EXPECTED_ARCHIVE_SHA1 = "15102a3bfa4578cd67ed34df8952ed5064184c7a"
EXPECTED_ARCHIVE_MTIME = str(EXPECTED_C)

# Epoch labels in the fixed census order E0, E1, E2, C.
EPOCH_LABELS = ("E0", "E1", "E2", "C")
EPOCHS = (EXPECTED_E0, EXPECTED_E1, EXPECTED_E2, EXPECTED_C)
EPOCH_BY_LABEL = dict(zip(EPOCH_LABELS, EPOCHS))
EPOCH_UTC = {
    EXPECTED_E0: "2024-03-31T23:33:06Z",
    EXPECTED_E1: "2024-04-05T23:10:59Z",
    EXPECTED_E2: "2024-04-06T17:08:00Z",
    EXPECTED_C: "2024-04-07T07:43:54Z",
}

# Live API reference totals measured for the four epochs.
REFERENCE_TOTALS_BY_LABEL = {
    "E0": 407973,
    "E1": 408122,
    "E2": 408136,
    "C": 408150,
}
REFERENCE_TOTALS = dict(zip(EPOCHS, REFERENCE_TOTALS_BY_LABEL.values()))

EXPECTED_REF_DELETED = 6478     # D - REF(E0)
EXPECTED_REF_ADDED = 177        # REF(C) - REF(E0)
EXPECTED_REF_GAP = 6301         # D - REF(C) = 6478 - 177
EXPECTED_REF_DELTAS = (149, 14, 14)  # REF(E1)-REF(E0), REF(E2)-REF(E1), REF(C)-REF(E2)

# ---------------------------------------------------------------------------
# Parser-audit sample (200 SHA-ordered single-body-revision question Ids)
# ---------------------------------------------------------------------------
SEED = 20261229
AUDIT_N = 200
EXPECTED_FINGERPRINT = "8803a2b9eb8f74fef68e9abfa8149eeac0a90fa9f77549baf2dc77663b683c0d"
EXPECTED_AGREE_MIN = 190

# Preflight / diagnostic question Ids
CALIBRATION_PAIR_IDS = (1509657, 1509701)
CALIBRATION_EPOCH_BY_ID = {"1509657": EXPECTED_E1, "1509701": EXPECTED_E2}
CALIBRATION_UTC_BY_ID = {
    "1509657": "2024-04-05T23:10:59Z",
    "1509701": "2024-04-06T17:08:00Z",
}
NONEXISTENT_PREFLIGHT_ID = 2000000000
ARTIFICIAL_IDS = (1000000001, 1000000010)

# The direction's rough binomial band (0..9) is reported beside the exact
# quantiles computed at runtime; it NEVER replaces the exact interval.
DIRECTION_ROUGH_BAND = (0, 9)

# ---------------------------------------------------------------------------
# HTTP policy
# ---------------------------------------------------------------------------
MAX_ATTEMPTS = 3
RETRY_WAITS_S = (5.0, 20.0)  # waits between attempts 1->2 and 2->3
HTTP_TIMEOUT_S = 30.0
MAX_BACKOFF_WAIT_S = 600.0   # refuse to block longer than this; unresolved backoff -> cannot_tell
USER_AGENT = "askubuntu-api-count-audit/1.0"

# ---------------------------------------------------------------------------
# Optional diagnostic epochs (never verdict inputs; they resolve endpoint
# semantics: todate bound exclusivity and behaviour at the dump content end).
# ---------------------------------------------------------------------------
BOUNDARY_TOTAL_EPOCHS = (
    1711927985,  # E0 - 1
    1711927987,  # E0 + 1
    1712358658,  # E1 - 1
    1712358660,  # E1 + 1: should include calibration post 1509657
    1712423281,  # E2 + 1: should include calibration post 1509701
    1712475833,  # C - 1
)
BOUNDARY_ITEM_PROBE_EPOCHS = (1712358659, 1712358660)
BOUNDARY_ITEM_PROBE_PAGESIZE = 3

# ---------------------------------------------------------------------------
# Staged dependency files and their frozen SHA-256 digests
# ---------------------------------------------------------------------------
DEP_SUBDIR = "dep/results"
EXPECTED_DEP_FILES = (
    "data_summary.json",
    "archive_identity.json",
    "calibration_live_api_probe.json",
    "parser_audit.csv",
    "parser_audit.json",
)
EXPECTED_DEP_SHA256 = {
    "data_summary.json": "983c34a0f33def7c1018aa69368f512d1000782407d8c49ea0b9f66beff9fecc",
    "archive_identity.json": "c75918d3abeb3f8c6d3d71e18215464ad924c4d958cc5519416ec76ba5f99894",
    "calibration_live_api_probe.json": "49e552c11a3dbe274213e080272bf9df754c79965dd83a2b24d0317b6d9cf546",
    "parser_audit.csv": "337d75a33d92a974aa9e41d8e0765c47418480d481d9614d7015fb3f599db942",
    "parser_audit.json": "e6ba0bb01fa3acf5e60e1e6e8392cca357407b332ed827ff8ad59b0aa8fe8936",
}

# Artifact question used as the summary example's input field.
ARTIFACT_QUESTION = (
    "Is 408,150 the live Stack Exchange count of Ask Ubuntu questions posted "
    "before 7 April 2024, and does it equal the April 2024 dump minus deleted "
    "questions plus new April questions?"
)

# ---------------------------------------------------------------------------
# Small runner policy
# ---------------------------------------------------------------------------
MAX_PAGES_FOR_FALLBACK = 10
RAM_LIMIT_BYTES = 14 * 1024 ** 3
CPU_TIME_LIMIT_SECONDS = 3600
