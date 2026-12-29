#!/usr/bin/env python3
"""Unit tests for the canonical extractor and principled variants.

Run:  .venv/bin/python code/test_extractor.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extractor import (  # noqa: E402
    CANONICAL_VARIANT,
    VARIANTS,
    Counts,
    counts_from_html_parser,
    counts_from_html_regex,
    extract_counts,
    matches_check,
)

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"


def assert_counts(got: Counts, raw: int, code: int, outside: int, prose: int) -> None:
    assert got.raw == raw, f"raw {got.raw} != {raw}"
    assert got.code == code, f"code {got.code} != {code}"
    assert got.outside == outside, f"outside {got.outside} != {outside}"
    assert got.prose == prose, f"prose {got.prose} != {prose}"
    assert got.outside == got.raw - got.code


def test_synthetic_fixtures() -> None:
    """Hand-computed counts under the canonical regex_block extractor."""
    # Boundary tags (<p>, </p>, <pre>, </pre>) become spaces; <strong> is removed.
    # Outside text: "Hello world! Next line." -> 20 non-ws chars, 4 words.
    # Code text: "sudo apt update\n# done" -> 18 non-ws chars.
    s1 = (
        "<p>Hello <strong>world</strong>!</p>\n"
        "<pre><code>sudo apt update\n# done</code></pre>\n"
        "<p>Next line.</p>"
    )
    assert_counts(extract_counts(s1), 38, 18, 20, 4)

    # Entities decoded after tag stripping; &nbsp; and <br> both split words.
    s2 = (
        "<p>A &amp; B&nbsp;C</p>"
        "<pre><code>x &lt; y &amp;&amp; z</code></pre>"
        "<p>D<br>E</p>"
    )
    assert_counts(extract_counts(s2), 12, 6, 6, 6)

    # Plain paragraph without a code block.
    assert_counts(extract_counts("<p>Hello <strong>world</strong>!</p>"), 11, 0, 11, 2)

    # Fence-only lines are dropped from prose but still counted as raw characters
    # (they are outside <pre> here).
    s4 = "<p>Intro</p>\n```bash\necho hi\n```\n<p>Outro</p>"
    assert_counts(extract_counts(s4), 26, 0, 26, 4)
    assert_counts(
        counts_from_html_regex(s4, block_space=True, drop_fence_from_raw=True),
        16, 0, 16, 4,
    )

    # Nested inline tags inside <pre> are stripped; code chars count non-whitespace.
    s5 = (
        "<p>Run:</p><pre><code><span>sudo</span> <b>apt</b> update\n"
        "# done</code></pre><p>Done.</p>"
    )
    assert_counts(extract_counts(s5), 27, 18, 9, 2)

    # <br> as boundary vs tight stripping changes prose words only.
    s6 = "<p>Alpha<br>Beta</p>"
    assert_counts(extract_counts(s6), 9, 0, 9, 2)
    assert_counts(counts_from_html_regex(s6, block_space=False), 9, 0, 9, 1)
    assert_counts(counts_from_html_regex(s6, block_space=False, br_space=True), 9, 0, 9, 2)

    # HTMLParser route agrees with regex_block on all standard fixtures above.
    for s in (s1, s2, s4, s5, s6):
        assert counts_from_html_parser(s) == extract_counts(s), (s, counts_from_html_parser(s))

    # Empty body: all zeros, share undefined.
    empty = extract_counts("")
    assert empty == Counts(0, 0, 0, 0)
    assert math.isnan(empty.share)

    # Raw-zero body with only whitespace: share undefined.
    assert math.isnan(extract_counts("   \n ").share)


def test_calibration_targets_on_stored_live_api_bodies() -> None:
    """Canonical extractor reproduces the fixed calibration targets exactly.

    The two bodies were fetched from the Stack Exchange API (they exist on the
    live Ask Ubuntu site but, as documented in results/calibration.json, are
    absent from the archived snapshot).  The comparison confirms the frozen
    extractor definitions against the planner's expected numbers.
    """
    payload = json.loads((FIXTURES / "checked_live_api_bodies.json").read_text())
    expected = {
        1509657: {"code": 146, "raw": 504, "outside": 358, "prose": 72, "share": 0.290},
        1509701: {"code": 0, "raw": 584, "outside": 584, "prose": 114, "share": 0.0},
    }
    got_ids = {it["question_id"] for it in payload["items"]}
    assert got_ids == set(expected)
    for it in payload["items"]:
        qid = it["question_id"]
        counts = extract_counts(it["body"], CANONICAL_VARIANT)
        assert matches_check(counts, expected[qid]), (qid, counts)


def test_variant_calibration() -> None:
    """Every principled variant reproduces the two checked targets on the live bodies."""
    payload = json.loads((FIXTURES / "checked_live_api_bodies.json").read_text())
    expected = {
        1509657: {"code": 146, "raw": 504, "outside": 358, "prose": 72, "share": 0.290},
        1509701: {"code": 0, "raw": 584, "outside": 584, "prose": 114, "share": 0.0},
    }
    for name, fn in VARIANTS.items():
        for it in payload["items"]:
            qid = it["question_id"]
            assert matches_check(fn(it["body"]), expected[qid]), (name, qid)


if __name__ == "__main__":
    test_synthetic_fixtures()
    test_calibration_targets_on_stored_live_api_bodies()
    test_variant_calibration()
    print("extractor unit tests PASSED")
