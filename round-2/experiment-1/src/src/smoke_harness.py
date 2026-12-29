#!/usr/bin/env python3
"""Small synthetic dense-format XML fixture and end-to-end smoke run (separate test_run/ workspace).

This checks the full software path (Posts scan -> PostHistory join/render -> audit -> pooled bootstrap ->
strata -> account-cluster bootstrap -> verdict/report -> schema-shaped output) on a few hundred fixture
questions; it is NOT a protocol result and never touches the production results/full_method_out.json.
"""
from __future__ import annotations

import calendar
import json
import random
import shutil
import time
from pathlib import Path
from xml.sax.saxutils import quoteattr

from loguru import logger

from audit import run_parser_audit, write_csv_rows
from config import AUDIT_N, DRAWS, SEED, SNAPSHOT
from measures import make_markdown_renderer
from output import build_meta_core, finalize_output
from pipeline import environment_record, load_or_run_stage1, read_json, run_stage3, settings_hash, write_json
from report import (
    build_checked_pair, build_checks_lines, build_data_summary, build_settings_record, build_verdict,
    combined_data, evaluate_calibration, write_support_files,
)
from stats_stages import compute_diagnostics, run_paired, run_pooled, run_strata, write_strata_csv


def _epoch(d: int, hh: int = 12, mm: int = 0, ss: int = 0) -> int:
    # March 1 .. April 6, 2024 in UTC
    from datetime import date
    dd = date(2024, 3, d) if d <= 31 else date(2024, 4, d - 31)
    return calendar.timegm((dd.year, dd.month, dd.day, hh, mm, ss, 0, 0, 0))


def _iso(e: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(e))


def _row_xml(attrs: dict) -> str:
    return "<row " + " ".join(f"{k}={quoteattr(str(v))}" for k, v in attrs.items()) + " />"


def build_smoke_fixture(root: Path, n_questions: int = 300) -> tuple[Path, Path]:
    """Write dense pipe-tag Posts.xml and PostHistory.xml fixture with all three routes."""
    exp = root / "scratch" / "extracted"
    exp.mkdir(parents=True, exist_ok=True)
    posts_path = exp / "Posts.xml"
    ph_path = exp / "PostHistory.xml"
    render = make_markdown_renderer()

    rng = random.Random(20261229)
    topics = ["bash", "apt", "networking", "kernel", "desktop", "server"]
    metadata_tags = ["22.04", "kubuntu", "jammy", "focal"]
    owner_ids = list(range(7001, 7013))
    base = 900000
    posts_rows: list[str] = []
    hist_rows: list[str] = []
    hist_id = 1
    counters = {"single": 0, "edited": 0, "fallback": 0}

    markdowns = [
        "Run this command first to refresh package lists.\n\n```bash\nsudo apt update\nsudo apt install curl\n```\n\nThen check the output and retry.\n",
        "Open the configuration file and inspect the network stanza.\n\n```ini\n[main]\nmanaged=true\n```\n\nThe interface name must match the device.\n",
        "This is a plain prose question with `inline code` only and no fenced block. It asks why startup fails and what to inspect next.\n",
        "Short prose question with no code block at all, asking how to set the default cursor theme after login.",
    ]

    for i in range(n_questions):
        qid = base + i
        # Random UTC timestamp within March 1 .. April 6, with minutes/seconds variety.
        day = rng.randint(1, 37)  # 1..31 March, 32..37 => April 1..6 (37 => Apr 6)
        epoch = _epoch(day, rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59))
        # Ensure some weekend/saturday coverage: first 6 questions fixed around weekend/day edges.
        if i < 6:
            epoch = [_epoch(32), _epoch(32), _epoch(33), _epoch(34), _epoch(35), _epoch(37)][i]
        owner = owner_ids[i % len(owner_ids)]
        # A deterministic owner-tag pairing mostly guarantees weekday/weekend within each pair.
        tg_topic = topics[(i // len(owner_ids) + i) % len(topics)]
        if i % 4 == 0:
            tg_meta = metadata_tags[(i // len(owner_ids)) % len(metadata_tags)]
            tags = f"|{tg_topic}|{tg_meta}|"
        else:
            tags = f"|{tg_topic}|"
        owner_attr = {} if i % 23 == 0 else {"OwnerUserId": str(owner)}
        body_md = markdowns[i % len(markdowns)]
        route_kind = "single"
        if i % 17 == 0:
            route_kind = "fallback"
        elif i % 5 == 0:
            route_kind = "edited"
        counters[route_kind] += 1

        if route_kind == "edited":
            edited_md = body_md + "\nEdited addition: also check the service status with `systemctl status`.\n"
            posts_body_html = render(edited_md)
            hist_rows.append(_row_xml({"Id": hist_id, "PostHistoryTypeId": "2", "PostId": qid,
                                       "CreationDate": _iso(epoch), "UserId": owner,
                                       "Text": body_md})); hist_id += 1
            hist_rows.append(_row_xml({"Id": hist_id, "PostHistoryTypeId": "5", "PostId": qid,
                                       "CreationDate": _iso(epoch + 60), "UserId": owner,
                                       "Text": edited_md})); hist_id += 1
        elif route_kind == "single":
            posts_body_html = render(body_md)
            hist_rows.append(_row_xml({"Id": hist_id, "PostHistoryTypeId": "2", "PostId": qid,
                                       "CreationDate": _iso(epoch), "UserId": owner,
                                       "Text": body_md})); hist_id += 1
        else:  # fallback: no type2 row
            posts_body_html = render(body_md)
            hist_rows.append(_row_xml({"Id": hist_id, "PostHistoryTypeId": "3", "PostId": qid,
                                       "CreationDate": _iso(epoch), "UserDisplayName": "fixture",
                                       "Text": tags})); hist_id += 1

        attrs = {"Id": str(qid), "PostTypeId": "1", "CreationDate": _iso(epoch),
                 "Body": posts_body_html, "Tags": tags, "Title": f"Fixture question {i}"}
        attrs.update(owner_attr)
        posts_rows.append(_row_xml(attrs))

    posts_path.write_text("<posts>\n" + "\n".join(posts_rows) + "\n</posts>\n", encoding="utf-8")
    ph_path.write_text("<history>\n" + "\n".join(hist_rows) + "\n</history>\n", encoding="utf-8")
    logger.info("Smoke fixture: questions={} posts_bytes={} history_rows={} history_bytes={} routes={}",
                n_questions, posts_path.stat().st_size, len(hist_rows), ph_path.stat().st_size, counters)
    return posts_path, ph_path


def run_smoke(root: Path, *, draws: int = 100, audit_n: int = 20, convention: str = "block_only") -> dict:
    """Run the full pipeline on the fixture inside root (e.g. test_run/). Does not touch production outputs."""
    root.mkdir(parents=True, exist_ok=True)
    posts_path, ph_path = build_smoke_fixture(root)

    corpus = {
        "corpus_verified": False,
        "checks": {"smoke_fixture_only": True},
        "archive_identity": {"name": "SMOKE_FIXTURE", "note": "not the pinned Internet Archive archive"},
        "archive_download_sha256": "smoke-fixture-no-archive",
        "archive_download_sha1": "smoke-fixture-no-archive",
        "archive_sha1_matches_metadata": False,
        "archive_members_listed": 0,
        "archive_member_names": [],
        "extracted_files": {
            "Posts.xml": {"size": posts_path.stat().st_size, "recorded_sha256": "smoke-fixture"},
            "PostHistory.xml": {"size": ph_path.stat().st_size, "recorded_sha256": "smoke-fixture"},
        },
        "archive_7z_present": False,
        "paths": {"posts": "scratch/extracted/Posts.xml", "posthistory": "scratch/extracted/PostHistory.xml"},
    }

    stage1 = load_or_run_stage1(root, convention, SNAPSHOT, force=True, checkpoint_branch="checkpoints")
    stage3, audit_texts = run_stage3(root, stage1, convention, SEED, audit_n, force=True,
                                     checkpoint_branch="checkpoints")
    audit = run_parser_audit(root, stage1, stage3, convention, audit_n, SEED, audit_texts=audit_texts, force=True)
    vocab = stage1["vocab"]
    data = combined_data(stage1, stage3)
    calibration = evaluate_calibration(stage1, stage3, vocab)
    pooled = run_pooled(root, data, convention, draws=draws, seed=SEED, force=True, workers=2)
    strata = run_strata(data, vocab, convention)
    counts = strata["counts"]
    paired = run_paired(root, strata, convention, draws=draws, seed=SEED, force=True, workers=2)
    diagnostics = compute_diagnostics(strata, pooled, data, vocab)
    results_dir = root / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    write_strata_csv(results_dir / "paired_strata.csv", strata)
    checked_pair = build_checked_pair(data, vocab, None)
    data_summary = build_data_summary(stage1, stage3, corpus, audit)
    verdict = build_verdict(corpus, calibration, audit, pooled, paired, counts, data_summary)
    checks_lines = build_checks_lines(verdict, calibration, audit, pooled, paired, counts, corpus, data_summary)
    settings = build_settings_record(convention, draws, SEED)
    settings["settings_hashes"] = {
        "stage1": settings_hash({"stage": "stage1", "convention": convention, "snapshot": SNAPSHOT,
                                 "archive_size": 1071610861, "archive_sha1": "smoke-fixture",
                                 "numpy": __import__("numpy").__version__}),
    }
    write_support_files(root, data_summary, calibration, audit, pooled, paired, diagnostics, checked_pair,
                        verdict, checks_lines, settings)
    elapsed = {"compute_total_s": None}
    meta_core = build_meta_core(corpus, stage1, stage3, audit, calibration, pooled, paired, counts,
                                diagnostics, checked_pair, verdict, checks_lines, data_summary, settings, elapsed)
    meta_core["smoke_test"] = {
        "is_smoke_fixture": True,
        "note": "synthetic XML fixture for end-to-end software validation only; not a protocol result",
        "draws": draws, "audit_n": audit_n, "questions_in_fixture": int(stage1["meta"]["eligible_question_count"]),
        "fixture_routes": stage3["meta"]["route_counts"],
    }
    write_json(results_dir / "metadata_core.json", meta_core)

    summary_path = results_dir / "smoke_summary.txt"
    title_path = results_dir / "smoke_title.txt"
    summary_path.write_text(
        "Smoke-fixture validation run only: the pipeline executed Posts scan, PostHistory join/render, calibration gate, "
        "parser audit, pooled bootstrap, account-tag strata, account-cluster bootstrap, diagnostics, verdict checks and "
        "schema-shaped output on synthetic fixture questions. This is not the protocol result.\n", encoding="utf-8")
    title_path.write_text("Smoke fixture software validation run\n", encoding="utf-8")
    final = finalize_output(root, summary_file="results/smoke_summary.txt", title_file="results/smoke_title.txt",
                            meta_core_file="results/metadata_core.json", out_file="full_method_out_test.json")
    logger.info("Smoke test finished output: {} ({} bytes)", root / "full_method_out_test.json",
                (root / "full_method_out_test.json").stat().st_size)
    return final
