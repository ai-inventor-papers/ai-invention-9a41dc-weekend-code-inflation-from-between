#!/usr/bin/env python3
"""Small synthetic smoke run in test_run/ only.

Builds a tiny single-release synthetic Posts.xml/PostHistory.xml fixture, exercises scan ->
stage1 -> full PostHistory -> route/render stage3 -> calibration gate -> parser audit -> pooled ->
account-tag strata -> account-cluster bootstrap -> diagnostics -> verdict/checks -> output
dataset examples, and writes test_run/full_method_out_test.json (NOT the production
full_method_out.json). Draws are small (40 pooled / 20 paired), audit_n is 20 so the production
audit gate cannot pass; the calibration constants deliberately do not match the synthetic bodies.
Schema validation is run externally with aii-json after this harness finishes.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from loguru import logger

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import ARTIFICIAL_IDS, AUDIT_N, AUDIT_SEED, CALIB_IDS, CUTOFF, DRAWS, EXPECTED_QUESTION_COUNT, RELEASES, SEED, tag_is_metadata, tag_class  # noqa: E402
from scan import scan_posts_release, scan_posthistory_full  # noqa: E402
from calib import evaluate_calibration_from_data  # noqa: E402
from pipeline import STAGE1_ARRAY_KEYS, assert_stage_invariants, build_stage3_from_scan, jsonable, sample_fingerprint, sha256_hex, write_json  # noqa: E402
from report import (  # noqa: E402
    combined_data, build_checked_pair, build_data_summary, build_verdict, build_checks_lines,
    build_settings_record, build_sweep_summary, write_analysis_support_files,
)
from stats_stages import compute_diagnostics, run_paired, run_pooled, run_strata  # noqa: E402
from audit import compute_parser_audit  # noqa: E402
from output import build_dataset_block  # noqa: E402

TEST_DIR = ROOT / "test_run"
SYNTH_ITEM = "synthetic_smoke_release"
SMOKE_DRAWS = 40
SMOKE_PAIRED_DRAWS = 20
SMOKE_AUDIT_N = 20


def _attr(v: str) -> str:
    return escape(str(v), {'"': "&quot;"})


def _post_row(qid: int, posttype: int, cd: str, owner: str, tags: str, body: str) -> str:
    attrs = [f'Id="{qid}"', f'PostTypeId="{posttype}"']
    if cd:
        attrs.append(f'CreationDate="{_attr(cd)}"')
    attrs.append(f'OwnerUserId="{_attr(owner)}"')
    attrs.append(f'Tags="{_attr(tags)}"')
    if posttype == 1:
        attrs.append(f'Body="{_attr(body)}"')
    lines = attrs + [f'Score="1"', f'ViewCount="10"', f'AnswerCount="0"']
    return "  <row " + " ".join(lines) + " />"

def _hist_row(hid: int, ti: int, pid: str, text: str, cd: str = "2024-04-05T00:00:00Z") -> str:
    attrs = [f'Id="{hid}"', f'PostHistoryTypeId="{ti}"', f'PostId="{pid}"']
    if text is not None:
        attrs.append(f'Text="{_attr(text)}"')
    attrs.append(f'CreationDate="{cd}"')
    attrs.append('RevisionGUID="00000000-0000-0000-0000-000000000000"')
    return "  <row " + " ".join(attrs) + " />"


def build_fixture(d: Path) -> tuple[Path, Path, list[dict]]:
    posts_rows: list[str] = []
    hist_rows: list[str] = []
    questions_meta: list[dict] = []
    hid = 1

    # 33 weekday + 33 weekend synthetic eligible questions, owner cycling 100..107,
    # tags mixed metadata/topic so tag_is_metadata and strata splits are exercised.
    weekday_dates = [
        "2024-03-25T10:00:00Z", "2024-04-01T10:00:00Z", "2024-04-02T12:00:00Z",
        "2024-04-03T09:00:00Z", "2024-04-04T11:00:00Z", "2024-04-05T08:00:00Z",
    ]
    weekend_dates = [
        "2024-03-16T10:00:00Z", "2024-03-17T10:00:00Z", "2024-03-23T12:00:00Z",
        "2024-03-24T12:00:00Z", "2024-03-30T10:00:00Z", "2024-03-31T08:00:00Z",
        "2024-04-06T10:00:00Z",
    ]
    tag_options = [
        ("software|networking",), ("software|installation",), ("22.04|kubuntu|software",),
        ("network-manager|networking",), ("boot|software",), ("kubuntu|hardware",),
    ]
    bodies = [
        "<p>Short question with a code block.</p><p>Try this command:</p><pre><code>sudo apt update</code></pre>",
        "<p>Longer body text with several prose words outside code.</p><p>Run:</p><pre><code>systemctl status NetworkManager</code></pre><p>Then check logs.</p>",
        "<p>No code here, just prose about packages and drivers.</p>",
        "<p>One line intro</p><pre><code>ls -la /etc</code></pre>",
    ]
    md_options = [
        "Short question with a code block.\n\nTry this command:\n\n```bash\nsudo apt update\n```\n",
        "Longer body text with several prose words outside code.\n\nRun:\n\n```bash\nsystemctl status NetworkManager\n```\n\nThen check logs.\n",
        "No code here, just prose about packages and drivers.\n",
        "One line intro\n\n```\nsudo ls -la /etc\n```\n",
    ]

    qid = 1
    for k in range(33):
        for day in (0, 1):
            owner = 100 + (k % 8)
            tags = tag_options[(k + day) % len(tag_options)][0]
            cd = weekday_dates[k % len(weekday_dates)] if day == 0 else weekend_dates[k % len(weekend_dates)]
            bi = (k + day) % len(bodies)
            posts_rows.append(_post_row(qid, 1, cd, str(owner), tags, bodies[bi]))
            questions_meta.append({"qid": qid, "day": day, "owner": owner, "tags": tags, "body_idx": bi})
            # type-2 initial body for every synthetic question
            hist_rows.append(_hist_row(hid, 2, str(qid), md_options[bi]))
            hid += 1
            # Every 11th question gets a type-5 Edit Body revision (edited route -> render type2 markdown)
            if qid % 11 == 0:
                hist_rows.append(_hist_row(hid, 5, str(qid), md_options[bi] + "\nEdited paragraph."))
                hid += 1
            # One question gets a body-like type-24 Suggested Edit Applied long text
            # (policy: nonempty eligible question type-24 rows mean text length >= 100 -> counted as body revision)
            if qid == 5:
                hist_rows.append(_hist_row(hid, 24, str(qid), ("Suggested edit applied text. " * 10)))
                hid += 1
            # One question gets a non-body-like type-24 short text (should NOT be counted as body revision by policy)
            if qid == 9:
                hist_rows.append(_hist_row(hid, 24, str(qid), "tag edit"))
                hid += 1
            qid += 1

    # Calibration ids as eligible questions (found but intentionally mismatching expected counts/tags)
    # weekday Friday 2024-04-05, weekend Saturday 2024-04-06; owner 217641
    posts_rows.append(_post_row(1509657, 1, "2024-04-05T23:10:59Z", "217641", "22.04|kubuntu|kde|plasma", bodies[0]))
    hist_rows.append(_hist_row(hid, 2, "1509657", md_options[0])); hid += 1
    posts_rows.append(_post_row(1509701, 1, "2024-04-06T17:08:00Z", "217641", "22.04|kubuntu|networking|network-manager|internet", bodies[2]))
    hist_rows.append(_hist_row(hid, 2, "1509701", md_options[2])); hid += 1

    # 4 post-cutoff questions inside the first-7-day after window (2024-04-08..2024-04-12)
    for n, cd in enumerate(["2024-04-08T01:00:00Z", "2024-04-09T01:00:00Z", "2024-04-10T01:00:00Z", "2024-04-12T01:00:00Z"]):
        posts_rows.append(_post_row(5000 + n, 1, cd, str(2000 + n), "software", bodies[1]))

    # 1 question row with missing CreationDate (counted in missing_date; not eligible)
    posts_rows.append(_post_row(6000, 1, "", "3000", "software", bodies[0]))
    # 1 question row exactly at cutoff epoch (postcutoff side, not eligible under strict <)
    posts_rows.append(_post_row(6001, 1, "2024-04-07T07:43:54Z", "3001", "software", bodies[0]))
    # artificial rows: one question artificial id and one non-question artificial id (excluded and counted separately)
    posts_rows.append(_post_row(1000000001, 1, "2024-03-01T00:00:00Z", "9999", "software", bodies[0]))
    posts_rows.append(_post_row(1000000010, 4, "2024-03-02T00:00:00Z", "9999", "", ""))
    # two ordinary non-question rows (answers)
    posts_rows.append(_post_row(7000, 2, "2024-04-01T00:00:00Z", "4000", "", "<p>answer</p>"))
    posts_rows.append(_post_row(7001, 2, "2024-04-02T00:00:00Z", "4001", "", "<p>answer2</p>"))

    posts_xml = '<?xml version="1.0" encoding="utf-8"?>\n<posts>\n' + "\n".join(posts_rows) + "\n</posts>\n"
    hist_xml = '<?xml version="1.0" encoding="utf-8"?>\n<posthistory>\n' + "\n".join(hist_rows) + "\n</posthistory>\n"
    posts_p = d / "Posts.xml"; ph_p = d / "PostHistory.xml"
    posts_p.write_text(posts_xml, encoding="utf-8")
    ph_p.write_text(hist_xml, encoding="utf-8")
    return posts_p, ph_p, questions_meta


def main() -> int:
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss}|{level:<7}|{message}")
    t0 = time.time()
    if TEST_DIR.exists():
        shutil.rmtree(TEST_DIR)  # own dedicated test folder only, explicit path, no wildcards
    TEST_DIR.mkdir(parents=True)
    posts_p, ph_p, meta = build_fixture(TEST_DIR)
    posts_bytes = posts_p.read_bytes(); ph_bytes = ph_p.read_bytes()

    scan = scan_posts_release(str(posts_p), "block_only", CUTOFF, set(CALIB_IDS), frozenset(ARTIFICIAL_IDS))
    m = scan["meta"]
    n = int(m["eligible_question_count"])
    assert m["q_all"] == n + m["postcutoff_question_count"] + m["missing_creationdate"]
    assert m["weekday_count"] + m["weekend_count"] == n
    assert m["artificial_rows_seen"] == 2 and m["artificial_question_rows_seen"] == 1
    assert m["artificial_ids_seen"] == [1000000001, 1000000010]
    assert n == 68, n
    assert m["postcutoff_question_count"] == 5, m["postcutoff_question_count"]  # 4 + epoch-eq-cutoff row
    assert m["missing_creationdate"] == 1
    logger.info("SMOKE scan: rows={} q_all={} eligible={} postcutoff={} missing_date={} weekday={} weekend={} "
                "last7_before={} first7_after={} epoch_eq_cutoff={} artificial_rows={} artificial_q={}",
                m["rows_total"], m["q_all"], n, m["postcutoff_question_count"], m["missing_creationdate"],
                m["weekday_count"], m["weekend_count"], m["q_last7_before_cutoff"], m["q_first7_after_cutoff"],
                m["epoch_eq_cutoff_count"], m["artificial_rows_seen"], m["artificial_question_rows_seen"])

    stage1 = {
        "arrays": {k: scan[k] for k in STAGE1_ARRAY_KEYS},
        "vocab": scan["vocab"],
        "captured": scan["captured"],
        "meta": dict(m),
        "loaded_from_checkpoint": False,
    }
    qids = stage1["arrays"]["qids"]
    qid_str_to_idx = {str(int(q)): i for i, q in enumerate(qids.tolist())}
    ph = scan_posthistory_full(str(ph_p), qid_str_to_idx, n)
    logger.info("SMOKE PostHistory: rows={} rows_for_questions={} type2_rows={} type24_nonempty={} type24_mean_len={:.1f}",
                ph["meta"]["rows_total"], ph["meta"]["rows_for_question_postids"], ph["meta"]["type2_rows_for_questions"],
                ph["meta"]["type_text_nonempty_question_rows"].get("24", 0),
                (ph["meta"]["type_text_len_sum_question_rows"].get("24", 0) /
                 max(1, ph["meta"]["type_text_nonempty_question_rows"].get("24", 1))))

    fake_sha1 = sha256_hex("smoke-synthetic-archive-sha1")[:40]
    stage3_result, audit_texts = build_stage3_from_scan(stage1, ph, "block_only", SEED, SMOKE_AUDIT_N, SYNTH_ITEM, fake_sha1)
    stage3 = {"arrays": stage3_result["arrays"], "meta": stage3_result["meta"], "loaded_from_checkpoint": False}
    assert_stage_invariants(stage1, stage3)
    rc = stage3["meta"]["route_counts"]
    logger.info("SMOKE stage3: routes={} body_types={} flags={} unexpected_diag={}",
                rc, stage3["meta"]["body_edit_types"], stage3["meta"]["flags"], stage3["meta"]["unexpected_type_diagnostics"])
    assert stage3["meta"]["body_edit_types"] == [5, 8, 24]
    assert rc["fallback_posts_body_no_type2"] == 0
    # qid%11==0 gives 6 edited-route questions; qids 5 and 9 carry type-24 rows. Because the
    # eligible-question type-24 mean nonempty text length (149.0) >= 100, the global policy marks
    # type 24 as a body edit type; hence ANY question with a type-24 row (5 and 9) routes through
    # rendered_initial_markdown, i.e. 6 + 2 = 8 rendered questions (documented conservative rule).
    assert rc["rendered_initial_markdown"] == sum(1 for x in meta if (x["qid"] % 11 == 0) or x["qid"] in (5, 9)) == 8
    assert rc["posts_body_single_body_revision"] == n - rc["rendered_initial_markdown"]
    assert sum(rc.values()) == n

    cal_data = evaluate_calibration_from_data(stage1, stage3, stage1["vocab"], "block_only")
    logger.info("SMOKE calibration (expected mismatch by construction): pass={} found={}/2 routes={} details={}",
                cal_data["pass"], cal_data["found_count"],
                {k: v.get("route") for k, v in cal_data["observed"].items()}, cal_data["mismatch_details"])
    assert cal_data["found_count"] == 2 and cal_data["pass"] is False

    audit = compute_parser_audit(stage1, stage3, "block_only", audit_n=SMOKE_AUDIT_N, seed=AUDIT_SEED,
                                audit_texts=audit_texts, posts_xml=str(posts_p), ph_xml=str(ph_p),
                                slice_item=SYNTH_ITEM, archive_sha1=fake_sha1)
    logger.info("SMOKE parser audit n={}: audited={} agree={} gate={} (production gate cannot pass at n!=200)",
                SMOKE_AUDIT_N, audit["audited_count"], audit["agree_count"], audit["audit_gate_passed"])
    assert audit["audited_count"] == SMOKE_AUDIT_N
    assert audit["audit_gate_passed"] is False

    data = combined_data(stage1, stage3)
    test_root = TEST_DIR
    pooled = run_pooled(test_root, data, "block_only", SYNTH_ITEM, fake_sha1,
                        draws=SMOKE_DRAWS, seed=SEED, force=True, workers=1)
    strata = run_strata(data, stage1["vocab"], "block_only", SYNTH_ITEM, fake_sha1)
    paired = run_paired(test_root, strata, "block_only", SYNTH_ITEM, fake_sha1,
                        draws=SMOKE_PAIRED_DRAWS, seed=SEED, force=True, workers=1)
    diagnostics = compute_diagnostics(strata, pooled, data, stage1["vocab"])
    checked_pair = build_checked_pair(data, stage1["vocab"])
    strata_counts = strata["counts"]

    rec_smoke = {
        "requested_item": SYNTH_ITEM, "resolved_item": SYNTH_ITEM,
        "metadata_found": True, "metadata_fields_ok": True, "published_after_cutoff": True,
        "size": len(posts_bytes) + len(ph_bytes), "sha1": fake_sha1,
        "mtime_epoch": CUTOFF + 100, "mtime_utc": "2024-04-07T07:45:34Z",
        "download": {
            "verified": True, "downloaded_size": len(posts_bytes) + len(ph_bytes),
            "downloaded_sha1": fake_sha1, "downloaded_sha256": sha256_hex("smoke-synthetic-download-sha256"),
            "sha1_matches_metadata": True, "size_matches_metadata": True,
            "head": {"content_length_matches": True, "last_modified_matches": True},
        },
        "extraction": {
            "archive_sha256": sha256_hex("smoke-synthetic-download-sha256"),
            "members_count": 2, "member_names": ["Posts.xml", "PostHistory.xml"],
            "posts_member_name": "Posts.xml", "posthistory_member_name": "PostHistory.xml",
            "posts_size_uncompressed": len(posts_bytes), "posts_size_extracted": len(posts_bytes),
            "posthistory_size_uncompressed": len(ph_bytes), "posthistory_size_extracted": len(ph_bytes),
            "posts_sha256": sha256_hex(posts_bytes.decode("utf-8")),
            "posthistory_sha256": sha256_hex(ph_bytes.decode("utf-8")),
            "sizes_match_listing": True, "extraction_verified": True,
        },
    }
    data_summary = build_data_summary(stage1, stage3, rec_smoke, audit, SYNTH_ITEM, "exploratory_fallback")
    assert data_summary["sample_fingerprint"] == sample_fingerprint(qids)
    verdict = build_verdict(rec_smoke, cal_data, audit, pooled, paired, strata_counts, data_summary,
                            SYNTH_ITEM, "exploratory_fallback")
    logger.info("SMOKE verdict: category={} gates={} failures={} exploratory_if_ignored={} any_decided={} decisive_against={}",
                verdict["category"], verdict["gate_pass"], verdict["gate_failures"],
                verdict["exploratory_nonprotocol_category"], verdict["any_decided_contrast"], verdict["decisive_against"])
    assert verdict["category"] == "cannot_tell"
    assert verdict["gate_failures"] == ["count_gate", "calibration_gate", "parser_audit_gate", "strata_count_gate", "paired_interval_gate"]

    # Synthetic single-release sweep row for checks/sweep builder (one checked item not in RELEASES -> incomplete sweep)
    audit_summary = {
        "artifact_json": f"results/release_artifacts/{SYNTH_ITEM}/parser_audit.json",
        "artifact_csv": f"results/release_artifacts/{SYNTH_ITEM}/parser_audit.csv",
        "audited_count": audit["audited_count"], "agree_count": audit["agree_count"],
        "audit_n_requested": audit["audit_n_requested"], "audit_gate_passed": audit["audit_gate_passed"],
        "audit_ids_fingerprint": audit["audit_ids_fingerprint"], "audit_ids_generated": audit["audit_ids_generated"],
        "tolerances": audit["tolerances"], "mismatches": audit.get("mismatches", []),
    }
    rows = [{
        "requested_item": SYNTH_ITEM, "resolved_item": SYNTH_ITEM,
        "processed_at_utc": "2024-04-07T07:46:00Z", "status": "exploratory_fallback_analyzed",
        "archive_verification": {
            "metadata_found": True, "metadata_fields_ok": True, "published_after_cutoff": True,
            "size": rec_smoke["size"], "sha1": fake_sha1, "mtime_epoch": rec_smoke["mtime_epoch"],
            "mtime_utc": rec_smoke["mtime_utc"], "download_verified": True,
            "download_sha256": rec_smoke["download"]["downloaded_sha256"],
            "download_sha1": fake_sha1, "download_sha1_matches_metadata": True,
            "head_content_length_matches": True, "head_last_modified_matches": True,
            "extraction_verified": True, "posts_size_extracted": len(posts_bytes),
            "posthistory_size_extracted": len(ph_bytes),
            "posts_sha256": rec_smoke["extraction"]["posts_sha256"],
            "posthistory_sha256": rec_smoke["extraction"]["posthistory_sha256"],
        },
        "counts": {
            "q_all": m["q_all"], "eligible_question_count": n, "delta_vs_expected": n - EXPECTED_QUESTION_COUNT,
            "postcutoff_question_count": m["postcutoff_question_count"], "missing_creationdate": m["missing_creationdate"],
            "epoch_eq_cutoff_count": m["epoch_eq_cutoff_count"], "q_last7_before_cutoff": m["q_last7_before_cutoff"],
            "q_first7_after_cutoff": m["q_first7_after_cutoff"], "artificial_rows_seen": m["artificial_rows_seen"],
            "artificial_ids_seen": m["artificial_ids_seen"], "weekday_count": m["weekday_count"],
            "weekend_count": m["weekend_count"], "missing_owner_count": m["missing_owner_count"],
            "raw_zero_count": m["raw_zero_count"], "distinct_tags": m["distinct_tags"],
            "min_epoch": m["min_epoch"], "max_epoch": m["max_epoch"],
        },
        "calibration": cal_data, "calibration_source": "final_stage3_arrays",
        "audit_summary": audit_summary,
        "near_candidate_failure_reason": f"count gate failed: eligible={n} != {EXPECTED_QUESTION_COUNT} (delta={n - EXPECTED_QUESTION_COUNT})",
        "verdict_summary": {
            "category": verdict["category"], "gate_pass": verdict["gate_pass"], "gate_failures": verdict["gate_failures"],
            "exploratory_nonprotocol_category": verdict["exploratory_nonprotocol_category"],
            "slice_role": "exploratory_fallback", "analysis_elapsed_s": 0.0,
        },
    }]
    sweep_summary = build_sweep_summary(rows)
    # synthetic item not in RELEASES: sweep_complete false, checked=1; analyzed picked from rows
    checks = build_checks_lines(verdict, cal_data, audit, pooled, paired, strata_counts, rec_smoke,
                                data_summary, rows, sweep_summary)
    logger.info("SMOKE checks lines={} last={}", len(checks), checks[-4:])

    prose_summary = (
        "HARNESS TEST NOTE (not study prose). This test_run output was produced from a synthetic 68-question XML fixture "
        "with small bootstrap draws (40 pooled, 20 paired) and audit_n=20, so production gates intentionally fail. "
        "It exercises scan-counters, PostHistory routing (edit/rollback/type24 policy), parser audit, strata, bootstraps, "
        "verdict, checks and exp_gen_sol_out dataset example shape only."
    )
    prose = {"title": "Synthetic smoke-test output (test_run only; not a study result)", "summary": prose_summary}

    write_analysis_support_files(test_root, calibration=cal_data, audit=audit, pooled=pooled, paired=paired,
                                 diagnostics=diagnostics, checked_pair=checked_pair, data_summary=data_summary,
                                 strata=strata, stage1=stage1, stage3=stage3)
    write_json(test_root / "results" / "verdict.json", verdict)
    write_json(test_root / "results" / "sweep_summary.json", sweep_summary)
    (test_root / "results" / "checks.txt").write_text("\n".join(checks) + "\n", encoding="utf-8")
    settings = build_settings_record("block_only", SMOKE_DRAWS, SEED, SMOKE_AUDIT_N)
    write_json(test_root / "results" / "settings.json", settings)

    datasets, sel_meta = build_dataset_block(
        analyzed_item=SYNTH_ITEM, stage1=stage1, stage3=stage3, verdict=verdict,
        sweep_summary=sweep_summary, data_summary=data_summary, prose_summary=prose_summary,
        audit=audit, cal=cal_data, release_rows=rows, k_each=25,
    )
    assert len(datasets) == 1 and len(datasets[0]["examples"]) == 1 + 1 + 50, len(datasets[0]["examples"])
    metadata = {
        "experiment_id": "gen_plan_experiment_1_idx1",
        "artifact": "SMOKE TEST ONLY: synthetic fixture in test_run/; not the production study output",
        "smoke_test": True,
        "fixture": {
            "posts_xml_rows": len(meta) + 5 + 1 + 1 + 2 + 2,
            "posthistory_xml_rows": ph["meta"]["rows_total"],
            "eligible": n, "weekday": m["weekday_count"], "weekend": m["weekend_count"],
            "postcutoff": m["postcutoff_question_count"], "missing_date": m["missing_creationdate"],
            "artificial_rows_seen": m["artificial_rows_seen"], "artificial_question_rows_seen": m["artificial_question_rows_seen"],
            "last7_before": m["q_last7_before_cutoff"], "first7_after": m["q_first7_after_cutoff"],
            "epoch_eq_cutoff": m["epoch_eq_cutoff_count"],
            "body_edit_types": stage3["meta"]["body_edit_types"], "route_counts": rc,
        },
        "draws": SMOKE_DRAWS, "paired_draws": SMOKE_PAIRED_DRAWS, "audit_n": SMOKE_AUDIT_N, "seed": SEED,
        "protocol": {
            "note": "production thresholds/constants reused unchanged; expected count 408150 not met by construction",
            "eligible_rule": "PostTypeId=1 CreationDate epoch < 1712475834 excluding artificial ids",
            "verdict_stop_rule": "gates first -> cannot_tell when any gate fails",
        },
        "data": data_summary,
        "calibration": cal_data,
        "parser_audit": {k: v for k, v in audit.items() if k != "rows"} | {"rows_detail_reference": "results/parser_audit.csv", "rows_count": len(audit["rows"])},
        "pooled": pooled, "paired": paired, "diagnostics": diagnostics, "checked_pair": checked_pair,
        "verdict": verdict, "checks": checks, "sweep": {"sweep_summary": sweep_summary},
        "exploratory_analysis": {
            "protocol_verdict": verdict["category"],
            "nonprotocol_category_if_gates_ignored": verdict["exploratory_nonprotocol_category"],
            "gate_failures": verdict["gate_failures"],
        },
        "deviations": [{"id": "synthetic_smoke_fixture", "check": "production run", "expected": "real release sweep", "observed": "synthetic 68-question fixture", "detail": "test_run harness only; not publication output", "effect": "none; production output built separately"}],
        "settings": settings,
        "environment": {"python": sys.version.split()[0], "numpy": np.__version__},
        "sample_fingerprint": data_summary["sample_fingerprint"],
        "sample_fingerprint_definition": data_summary["sample_fingerprint_definition"],
        "title": prose["title"], "summary": prose["summary"], "figures": [],
        "dataset_examples": sel_meta,
    }
    out = {"metadata": jsonable(metadata), "datasets": datasets}
    out_path = TEST_DIR / "full_method_out_test.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    logger.info("SMOKE wrote {} ({} bytes, examples={}); elapsed={:.1f}s",
                out_path, out_path.stat().st_size, len(datasets[0]["examples"]), time.time() - t0)
    print(json.dumps({
        "status": "SMOKE_OK", "output": "test_run/full_method_out_test.json",
        "bytes": out_path.stat().st_size, "n_examples": len(datasets[0]["examples"]),
        "eligible": n, "postcutoff": m["postcutoff_question_count"], "missing_date": m["missing_creationdate"],
        "last7_before": m["q_last7_before_cutoff"], "first7_after": m["q_first7_after_cutoff"],
        "epoch_eq_cutoff": m["epoch_eq_cutoff_count"], "body_edit_types": stage3["meta"]["body_edit_types"],
        "route_counts": rc, "verdict": verdict["category"], "gate_failures": verdict["gate_failures"],
        "exploratory_category": verdict["exploratory_nonprotocol_category"],
        "audit_agree": audit["agree_count"], "audit_audited": audit["audited_count"],
        "strata_counts_topic": strata_counts["topic"]["strata"], "strata_counts_close": strata_counts["topic"]["close"]["strata"],
        "pooled_raw": pooled["measures"]["raw"], "paired_topic_share": paired["sets"]["topic_all"]["share"],
        "elapsed_s": round(time.time() - t0, 2),
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
