#!/usr/bin/env python3
"""Build a small synthetic Ask Ubuntu dump for end-to-end method.py tests.

The fixture reproduces the calibration targets exactly (using the saved live
Stack Exchange API bodies), gives weekday/weekend populations of 550 each,
has exactly 200 single-body-revision questions for a deterministic parser
audit, and yields a distribution-wide inflation signal in both measures.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import quoteattr

BASE_DIR = Path(__file__).resolve().parent.parent
FIXTURE_LIVE = BASE_DIR / "code" / "fixtures" / "checked_live_api_bodies.json"


def iso_from_epoch(epoch: float) -> str:
    dt = datetime.fromtimestamp(float(epoch), tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]


def make_fixture(out_dir: Path, *,
                 weekday_plain: int = 549,
                 weekend_plain: int = 549,
                 weekday_body: tuple[int, int] = (120, 20),
                 weekend_body: tuple[int, int] = (180, 50)) -> dict:
    """Create Posts.xml / PostHistory.xml under out_dir; return summary counts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    posts_path = out_dir / "Posts.xml"
    hist_path = out_dir / "PostHistory.xml"
    live = {int(it["question_id"]): it for it in json.loads(FIXTURE_LIVE.read_text())["items"]}

    weekday_ids = list(range(1, 1 + weekday_plain))
    weekend_ids = list(range(1000, 1000 + weekend_plain))
    checked_ids = [1509657, 1509701]

    def html_body(outside_chars: int, code_chars: int) -> str:
        return f"<p>{'a' * outside_chars}</p>\n<pre><code>{'b' * code_chars}</code></pre>"

    people = []
    for qid in weekday_ids:
        people.append((qid, "weekday", html_body(*weekday_body), "2024-03-15T12:00:00.000", 1))
    for qid in weekend_ids:
        people.append((qid, "weekend", html_body(*weekend_body), "2024-03-16T12:00:00.000", 1))
    for qid in checked_ids:
        it = live[qid]
        ep = float(it["creation_date"])
        dt = datetime.fromtimestamp(ep, tz=timezone.utc)
        day = "weekday" if dt.weekday() < 5 else "weekend"
        people.append((qid, day, it["body"], iso_from_epoch(ep), int(it["owner"]["user_id"])))

    # Parser-audit pool: 200 questions with exactly one body revision (type 2).
    # 198 plain questions (99 weekday, 99 weekend) + the two checked questions.
    audit_plain = set(weekday_ids[:99]) | set(weekend_ids[:99])
    audit_ids = audit_plain | set(checked_ids)
    edited_plain = (set(weekday_ids) | set(weekend_ids)) - audit_plain

    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<posts>"]
    for qid, day, body, cd, owner in people:
        lines.append(
            f'  <row Id={quoteattr(str(qid))} PostTypeId="1" CreationDate={quoteattr(cd)} '
            f'OwnerUserId={quoteattr(str(owner))} Body={quoteattr(body)} />'
        )
    lines.append("</posts>")
    posts_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    hist_lines = ['<?xml version="1.0" encoding="utf-8"?>', "<posthistory>"]
    rid = 1
    for qid, day, body, cd, owner in people:
        hist_lines.append(
            f'  <row Id={quoteattr(str(rid))} PostId={quoteattr(str(qid))} '
            f'PostHistoryTypeId="2" CreationDate={quoteattr(cd)} Text={quoteattr(body)} />'
        )
        rid += 1
        if qid in edited_plain:
            hist_lines.append(
                f'  <row Id={quoteattr(str(rid))} PostId={quoteattr(str(qid))} '
                f'PostHistoryTypeId="5" CreationDate={quoteattr(cd)} '
                f'Text={quoteattr("edited text")} Comment="edited body" />'
            )
            rid += 1
    hist_lines.append("</posthistory>")
    hist_path.write_text("\n".join(hist_lines) + "\n", encoding="utf-8")

    summary = {
        "posts": str(posts_path),
        "posthistory": str(hist_path),
        "question_count": len(people),
        "weekday_count": weekday_plain + 1,
        "weekend_count": weekend_plain + 1,
        "audit_pool_size": len(audit_ids),
        "edited_plain_count": len(edited_plain),
        "weekday_body_raw": sum(weekday_body),
        "weekend_body_raw": sum(weekend_body),
        "weekday_body_code": weekday_body[1],
        "weekend_body_code": weekend_body[1],
    }
    (out_dir / "fixture_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir", required=True)
    args = p.parse_args(argv)
    summary = make_fixture(Path(args.out_dir).resolve())
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
