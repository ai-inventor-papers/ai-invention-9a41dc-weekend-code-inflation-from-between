#!/usr/bin/env python3
"""Create a small synthetic Posts.xml / PostHistory.xml fixture for the pipeline test.

The fixture is deliberately constructed so that:
* questions 1509657 and 1509701 exist with owner 217641, weekday/weekend dates and
  rendered Markdown bodies matching the protocol calibration targets exactly;
* 320 synthetic owner-tag pairs supply >=300 qualifying topic strata and >=300
  temporally close topic strata, plus metadata strata tagged 22.04;
* 644 kept questions all have one type-2 body revision whose archived Posts.Body
  equals Python-Markdown(fenced_code) rendering of the Initial Body text, so the
  hash-ordered 200-question parser audit agrees on every audited pair;
* one post-snapshot question, one non-question answer row, and two owner-missing
  questions (one pipe-tag, one angle-tag) exercise parsing filters/fallbacks.

Run: ``.venv/bin/python tests/make_fixture.py`` from the repo root.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from text_measures import render_markdown  # noqa: E402

EPOCH_WD = 1712358659   # 2024-04-05 UTC weekday (Friday)
EPOCH_WE = 1712423280   # 2024-04-06 UTC weekend (Saturday)
EPOCH_AFTER_SNAPSHOT = 1712475900  # after snapshot epoch 1712475834, not kept
SNAPSHOT_EPOCH = 1712475834


def iso_utc(epoch: int) -> str:
    return datetime.fromtimestamp(int(epoch), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def prose(n_words: int, total_chars: int) -> str:
    base = total_chars // n_words
    rem = total_chars - base * n_words
    lens = [base + 1] * rem + [base] * (n_words - rem)
    assert sum(lens) == total_chars and len(lens) == n_words and base >= 1
    return " ".join(chr(97 + i % 26) * lens[i] for i in range(n_words))


def md_with_code(n_words: int, prose_chars: int, code_chars: int) -> str:
    return prose(n_words, prose_chars) + "\n\n```\n" + "b" * code_chars + "\n```\n"


def row_attrs(attrs: dict[str, str]) -> str:
    return " ".join(f"{k}={quoteattr(str(v))}" for k, v in attrs.items())


def main() -> None:
    out_dir = ROOT / "tests" / "fixture"
    out_dir.mkdir(parents=True, exist_ok=True)

    body_rows: list[dict[str, str]] = []
    history_specs: list[dict[str, str]] = []  # PostId -> markdown text

    def add_question(qid: int, epoch: int, owner: int | None, tags_raw: str,
                     markdown_text: str, post_type: str = "1") -> None:
        attrs: dict[str, str] = {
            "Id": str(qid), "PostTypeId": post_type,
            "CreationDate": iso_utc(epoch),
            "Tags": tags_raw,
            "Body": render_markdown(markdown_text),
        }
        if owner is not None:
            attrs["OwnerUserId"] = str(owner)
        body_rows.append(attrs)
        if post_type == "1":
            history_specs.append({"PostId": str(qid), "Text": markdown_text})

    # Calibration pair: exact target measures under Markdown(fenced_code).
    md_1509657 = md_with_code(72, 358, 146)
    md_1509701 = prose(114, 584) + "\n"
    add_question(1509657, EPOCH_WD, 217641,
                 "|22.04|kubuntu|kde|plasma|", md_1509657)
    add_question(1509701, EPOCH_WE, 217641,
                 "|networking|22.04|kubuntu|network-manager|internet|", md_1509701)

    # 320 owners with weekday+weekend questions sharing topic tag and metadata 22.04.
    topic_tags = ["apt", "bash", "networking", "network-manager"]
    md_pair_weekday = md_with_code(10, 50, 30)   # raw 80, code 30, share 0.375
    md_pair_weekend = prose(12, 60) + "\n"       # raw 60, code 0, share 0
    for idx in range(320):
        owner = 300000 + idx
        topic = topic_tags[idx % len(topic_tags)]
        tags_raw = f"|{topic}|22.04|"
        add_question(1000000 + 2 * idx, EPOCH_WD, owner, tags_raw, md_pair_weekday)
        add_question(1000001 + 2 * idx, EPOCH_WE, owner, tags_raw, md_pair_weekend)

    # Owner-missing questions (excluded from strata because OwnerUserId is absent).
    add_question(1999998, EPOCH_WD, None, "|apt|", prose(8, 40) + "\n")
    add_question(1999999, EPOCH_WE, None, "<apt><kubuntu>", prose(9, 45) + "\n")

    # Post-snapshot question (filtered out before measurement/strata).
    add_question(1999997, EPOCH_AFTER_SNAPSHOT, 400000, "|apt|", prose(5, 25) + "\n")

    # Non-question answer row (PostTypeId=2) ignored by the question filter.
    answer_attrs = {
        "Id": "2000000", "PostTypeId": "2",
        "CreationDate": iso_utc(EPOCH_WD),
        "OwnerUserId": "400000",
        "Tags": "",
        "Body": "<p>an answer</p>",
    }
    body_rows.append(answer_attrs)

    # Deterministic output ordering by numeric Id.
    body_rows.sort(key=lambda r: int(r["Id"]))
    history_specs.sort(key=lambda r: int(r["PostId"]))

    posts_path = out_dir / "Posts.xml"
    with posts_path.open("w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="utf-8"?>\n<posts>\n')
        for attrs in body_rows:
            fh.write(f"  <row {row_attrs(attrs)} />\n")
        fh.write("</posts>\n")

    ph_path = out_dir / "PostHistory.xml"
    with ph_path.open("w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="utf-8"?>\n<posthistory>\n')
        rid = 1
        for spec in history_specs:
            attrs = {
                "Id": str(rid),
                "PostHistoryTypeId": "2",
                "PostId": spec["PostId"],
                "Text": spec["Text"],
                "PostHistoryCreationDate": iso_utc(EPOCH_WD),
            }
            fh.write(f"  <row {row_attrs(attrs)} />\n")
            rid += 1
        fh.write("</posthistory>\n")

    expected = {
        "snapshot_epoch": SNAPSHOT_EPOCH,
        "posts_rows_total": 646,
        "post_type_counts": {"1": 645, "2": 1},
        "question_rows_before_snapshot_filter": 645,
        "questions_filtered_out_by_snapshot": 1,
        "questions_kept": 644,
        "owner_missing_questions": 2,
        "owner_nonpositive_questions": 0,
        "tags_pipe_format_questions": 643,
        "tags_angle_format_questions": 1,
        "tags_empty_questions": 0,
        "posthistory_rows_total": 645,
        "posthistory_rows_matching_kept_questions": 644,
        "questions_single_body_revision_type2": 644,
        "n_topic_strata": 320,
        "n_close_topic_strata": 320,
        "n_metadata_strata": 322,
        "n_topic": 320,
        "n_close": 320,
        "metadata_required_keys_qualified": ["217641|22.04", "217641|kubuntu"],
        "metadata_strata_containing_both_checked_qids": 2,
        "topic_strata_containing_both_checked_qids": 0,
        "calibration_pair_present": True,
    }
    (out_dir / "expected_counts.json").write_text(json.dumps(expected, indent=2) + "\n")
    print(json.dumps({
        "posts_xml": posts_path.name, "posthistory_xml": ph_path.name,
        "posts_xml_bytes": posts_path.stat().st_size,
        "posthistory_xml_bytes": ph_path.stat().st_size,
        "questions_kept": expected["questions_kept"],
        "n_topic_strata": expected["n_topic_strata"],
        "n_close_topic_strata": expected["n_close_topic_strata"],
        "n_metadata_strata": expected["n_metadata_strata"],
        "expected_questions_arg_for_test": expected["questions_kept"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
