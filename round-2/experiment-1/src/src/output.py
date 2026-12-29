#!/usr/bin/env python3
"""Assemble metadata core, finalize full_method_out.json, and build schema-conforming datasets."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from loguru import logger

from config import (
    ARCHIVE_FILENAME, ARCHIVE_SIZE, ARCHIVE_SHA1, AUDIT_MIN_AGREE, AUDIT_N, AUDIT_SEED,
    CALIB_OWNER, CALIB_WEEKDAY_DATE, CALIB_WEEKDAY_ID, CALIB_WEEKEND_DATE, CALIB_WEEKEND_ID,
    CLOSE_WINDOW, DRAWS, EXPECTED_QUESTION_COUNT, MAX_POOLED_CHARS_HALF_WIDTH, MAX_SHARE_HALF_WIDTH,
    MIN_STRATA, SEED, SNAPSHOT, THRESH_CHARS, THRESH_PROSE, THRESH_SHARE,
)
from pipeline import environment_record, jsonable, read_json, write_json
from stats_stages import pooled_settings_hash, paired_settings_hash, strata_settings_key


def build_meta_core(corpus: dict, stage1: dict, stage3: dict, audit: dict, calibration: dict,
                    pooled: dict, paired: dict, strata_counts: dict, diagnostics: dict,
                    checked_pair: dict, verdict: dict, checks_lines: list[str], data_summary: dict,
                    settings: dict, elapsed: dict) -> dict:
    """All protocol outputs under metadata, before reader prose (summary/title) is attached."""
    meta = {
        "experiment_id": "gen_plan_experiment_1_idx1",
        "research_question": "Are weekend Ask Ubuntu questions longer and more code-heavy than weekday ones, and does that pattern reverse when the same asker posts under the same topic tag?",
        "protocol": {
            "pinned_data": {
                "item": "stackexchange",
                "file": ARCHIVE_FILENAME,
                "size_bytes": ARCHIVE_SIZE,
                "sha1": ARCHIVE_SHA1,
                "snapshot_epoch": int(SNAPSHOT),
                "snapshot_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(SNAPSHOT)),
                "download_record": "results/archive_download_record.json",
                "archive_7z_sha256_downloaded": corpus["archive_download_sha256"],
                "archive_7z_deleted_after_extraction": not corpus["archive_7z_present"],
                "corpus_files": {"Posts.xml": "scratch extracted during run (deleted with scratch)",
                                 "PostHistory.xml": "scratch extracted during run (deleted with scratch)"},
            },
            "question_filter": "Posts PostTypeId=1 and CreationDate epoch < 1712475834",
            "expected_question_count": int(EXPECTED_QUESTION_COUNT),
            "weekend_definition": "Saturday or Sunday in the UTC date of CreationDate; weekday Monday-Friday; no time-zone shift",
            "as_posted_body_rules": {
                "initial_body_type": 2,
                "repeated_type2": "lowest PostHistory Id",
                "edited_route": "if any chosen body-edit revision type, render type2 raw Markdown with python-markdown extensions=['fenced_code'], reset/convert per body",
                "single_body_revision_route": "Posts.Body HTML when type2 exists and no chosen body-edit revision type",
                "missing_type2_route": "fallback to Posts.Body HTML and flag",
                "body_edit_types_chosen": stage3["meta"]["body_edit_types"],
                "unexpected_type_diagnostics": stage3["meta"]["unexpected_type_diagnostics"],
            },
            "counting_convention": {
                "name": "block_only (primary semantic convention; calibration-variant selection impossible on pinned archive because checked ids absent)",
                "raw_characters": "non-whitespace visible characters, raw = code-block + outside-code",
                "code_block_characters": "non-whitespace visible characters inside <pre> elements only; inline code tags are outside-code",
                "outside_code_characters": "raw minus code-block",
                "prose_words": "len(outside-code text split()) using Python whitespace",
                "code_share": "code-block / raw when raw>0; undefined otherwise and excluded from share contrast",
                "fence_lines": "lines whose first non-space/tab characters are 3+ backticks or 3+ tildes are dropped from both buffers",
                "html_processing": "HTMLParser(convert_charrefs=True); script/style ignored; comments/declarations/PIs ignored; block tags emit boundary newlines outside <pre> only",
            },
            "tag_taxonomy": {
                "metadata_rule": "lowercase tag fullmatches ^[0-9]{2}\\.[0-9]{2}(\\.[0-9]+)?$ OR in canonical Ubuntu codenames OR in Ubuntu flavors/distribution-family names; every tag exactly one class",
                "topic_rule": "all tags not matching metadata rule",
                "metadata_codenames_count": 42,
                "metadata_flavors_count": 18,
            },
            "strata": {
                "account_tag_stratum": "(OwnerUserId, tag) with >=1 weekday and >=1 weekend question; day value = median over its questions on that day; weekend-minus-weekday paired diff",
                "topic_tag_strata": "account-tag strata whose tag is topic",
                "release_version_metadata_strata": "account-tag strata whose tag is metadata; descriptive only, never support",
                "share_undefined": "stratum with no defined share value on a day is marked undefined and dropped only from code-share contrast; other measures keep it",
                "missing_owner": "questions without OwnerUserId remain in pooled contrasts and are excluded from strata",
                "temporally_close": "topic stratum questions with an opposite-day question in the same stratum within |CreationDate diff| <= 14*86400 seconds inclusive; stratum entered if close subset has >=1 weekday and >=1 weekend; one entry per stratum",
                "sign": "weekend minus weekday",
            },
            "bootstrap": {
                "draws": int(DRAWS),
                "seed": int(SEED),
                "pooled": "independent per-measure fresh np.random.default_rng(SEED); weekday resampled first then weekend; percentile 2.5/97.5 linear; half-width=(hi-lo)/2",
                "paired": "account-cluster bootstrap: each draw fresh np.random.default_rng(SEED); owners resampled with replacement, count c via bincount, each stratum gets weight c[owner], weighted median with 1-based positions (W+1)//2 and W//2+1; duplicate owner draws are duplicate votes; point statistic median over strata",
                "stream_convention": "fresh default_rng(SEED) per (set, measure) stream; pooled fresh per measure; record in results/pooled.json meta and results/paired.json meta",
            },
            "audit": {
                "rule": "single-body-revision question Ids sorted ascending by sha256('<seed>:<question Id>').hexdigest(); first 200; fold k=1; agree iff |code diff|<=2, |raw diff|<=2, |prose diff|<=1",
                "n": int(AUDIT_N), "min_agree": int(AUDIT_MIN_AGREE), "seed": int(AUDIT_SEED),
                "tolerance": {"code_block_chars": 2, "raw_chars": 2, "prose_words": 1},
                "single_body_revision_mask_used": "has_type2 and no chosen body-edit revision type (route-consistent; STEP 6 phrasing names no type5)",
            },
            "thresholds": {
                "raw_code_outside_chars": THRESH_CHARS, "prose_words": THRESH_PROSE, "code_share": THRESH_SHARE,
                "min_strata_each": MIN_STRATA, "max_code_share_half_width": MAX_SHARE_HALF_WIDTH,
                "max_pooled_raw_code_half_width": MAX_POOLED_CHARS_HALF_WIDTH,
                "decision_rule": "contrast decided iff 95% interval excludes 0 and |median diff| reaches threshold",
            },
            "seed_policy": {"primary_seed": int(SEED), "audit_seed": int(AUDIT_SEED),
                            "no_train_test_split": True, "no_folds": True},
        },
        "data": data_summary,
        "corpus_verification": corpus,
        "calibration": calibration,
        "parser_audit": {
            "cache_key": audit.get("cache_key"), "convention": audit.get("convention"),
            "audit_n_requested": audit.get("audit_n_requested"), "audited_count": audit.get("audited_count"),
            "agree_count": audit.get("agree_count"), "agree_fraction": audit.get("agree_fraction"),
            "min_agree_required": audit.get("min_agree_required"), "tolerances": audit.get("tolerances"),
            "audit_gate_passed": audit.get("audit_gate_passed"),
            "audit_order_rule": audit.get("audit_order_rule"),
            "audit_ids_fingerprint": audit.get("audit_ids_fingerprint"),
            "audit_text_source": audit.get("audit_text_source"),
            "missing_posts_ids": audit.get("missing_posts_ids"),
            "mismatch_ids": audit.get("mismatch_ids"),
            "mismatches": audit.get("mismatches"),
            "audit_ids_generated": audit.get("audit_ids_generated"),
            "rows_detail_reference": "results/parser_audit.csv and results/parser_audit.json (all rows)",
            "elapsed_s": audit.get("elapsed_s"),
        },
        "pooled": {
            "meta": pooled.get("meta"),
            "measures": {m: pooled["measures"][m] for m in pooled["measures"]},
            "quartile_differences_descriptive": pooled.get("quartile_differences_descriptive"),
        },
        "paired": {
            "meta": paired.get("meta"),
            "sets": {
                "topic_all": {
                    "strata_qualifying_count": strata_counts["topic"]["strata"],
                    "strata_share_defined_count": strata_counts["topic"]["share_defined"]["strata"],
                    "distinct_owners": strata_counts["topic"]["owners"],
                    "distinct_tags": strata_counts["topic"]["tags"],
                    "point_statistic": paired["meta"]["point_statistic"],
                    "measures": paired["sets"]["topic_all"],
                },
                "topic_close": {
                    "strata_qualifying_count": strata_counts["topic"]["close"]["strata"],
                    "strata_share_defined_count": strata_counts["topic"]["close_share_defined"]["strata"],
                    "distinct_owners": strata_counts["topic"]["close"]["owners"],
                    "distinct_tags": strata_counts["topic"]["close"]["tags"],
                    "point_statistic": paired["meta"]["point_statistic"],
                    "measures": paired["sets"]["topic_close"],
                },
                "metadata": {
                    "strata_qualifying_count": strata_counts["metadata"]["strata"],
                    "strata_share_defined_count": strata_counts["metadata"]["share_defined"]["strata"],
                    "distinct_owners": strata_counts["metadata"]["owners"],
                    "distinct_tags": strata_counts["metadata"]["tags"],
                    "point_statistic": paired["meta"]["point_statistic"],
                    "measures": paired["sets"]["metadata"],
                    "verdict_role": "descriptive only; never a verdict input",
                },
            },
            "counts": strata_counts,
            "strata_summary_csv": "results/paired_strata.csv",
        },
        "diagnostics": diagnostics,
        "checked_pair": checked_pair,
        "verdict": verdict,
        "checks": checks_lines,
        "exploratory_analysis": {
            "label": "non-verdict exploratory: full contrasts computed on the pinned 414,451-question archive after gate failure; thresholds unchanged; formal protocol verdict remains cannot_tell",
            "protocol_verdict": verdict["category"],
            "gate_failures": verdict["gate_failures"],
            "all_support_conditions_hold_on_this_archive": bool(all(verdict["support_conditions"].values())),
            "failed_support_conditions": verdict["failed_support_conditions"],
            "decisive_against": bool(verdict["decisive_against"]),
            "any_decided_contrast": bool(verdict["any_decided_contrast"]),
            "nonprotocol_category_if_gates_ignored": verdict["exploratory_nonprotocol_category"],
        },
        "deviations": build_deviations(stage1, stage3, audit, calibration, verdict, data_summary),
        "settings": settings,
        "settings_hashes": {
            "pooled": pooled_settings_hash(stage1["meta"]["convention"], DRAWS, SEED),
            "paired": paired_settings_hash(stage1["meta"]["convention"], DRAWS, SEED),
            "strata": strata_settings_key(stage1["meta"]["convention"]),
        },
        "environment": environment_record(),
        "runtime": elapsed,
        "evidence_files": {
            "archive_identity": "results/archive_identity.json",
            "archive_download_record": "results/archive_download_record.json",
            "archive_members": "results/archive_members.json",
            "extracted_members": "results/extracted_members.json",
            "calibration": "results/calibration.json",
            "calibration_live_api_probe": "results/calibration_live_api_probe.json",
            "parser_audit_csv": "results/parser_audit.csv",
            "parser_audit_json": "results/parser_audit.json",
            "pooled_json": "results/pooled.json",
            "pooled_summary_csv": "results/pooled_summary.csv",
            "pooled_quartiles_csv": "results/pooled_quartiles.csv",
            "paired_json": "results/paired.json",
            "paired_summary_csv": "results/paired_summary.csv",
            "paired_strata_csv": "results/paired_strata.csv",
            "diagnostics": "results/diagnostics.json",
            "checked_pair": "results/checked_pair.json",
            "verdict": "results/verdict.json",
            "checks": "results/checks.txt",
            "data_summary": "results/data_summary.json",
            "settings": "results/settings.json",
            "weekend_raw_length_contrasts_csv": "results/weekend_raw_length_contrasts.csv",
            "weekend_raw_length_contrasts_spec": "figures/weekend_raw_length_contrasts.spec.json",
            "weekend_raw_length_contrasts_pdf": "figures/weekend_raw_length_contrasts.pdf",
            "weekend_raw_length_contrasts_png": "figures/weekend_raw_length_contrasts.png",
        },
        "upload_ignore_regexes": [
            "(^|/)scratch/",
            "(^|/)checkpoints/",
            "(^|/)\\.venv/",
            "^run_.*\\.(pid|exit)$",
            "^\.repl_agent\\.ptylog$",
            "^\.aii_claude_session\\.json$",
        ],
    }
    meta["sample_fingerprint"] = data_summary["sample_fingerprint"]
    meta["sample_fingerprint_definition"] = data_summary["sample_fingerprint_definition"]
    return meta


def build_deviations(stage1: dict, stage3: dict, audit: dict, calibration: dict, verdict: dict,
                     data_summary: dict) -> list[dict]:
    devs: list[dict] = []
    n = int(data_summary["eligible_question_count"])
    if n != EXPECTED_QUESTION_COUNT:
        devs.append({
            "id": "question_count_and_dump_cutoff_mismatch",
            "check": "question_count_gate",
            "expected": int(EXPECTED_QUESTION_COUNT),
            "observed": n,
            "detail": f"eligible PostTypeId=1 rows with CreationDate<{SNAPSHOT} count {n}; observed question dates range "
                     f"{data_summary['min_creationdate']} .. {data_summary['max_creationdate']} (cutoff 2024-03-31) "
                     f"while snapshot is 2024-04-07T07:43:54Z and archive file mtime is 1712475834",
            "effect": "question_count gate FAIL; verdict cannot_tell; thresholds unchanged",
        })
    if not calibration["pass"]:
        devs.append({
            "id": "calibration_questions_absent_from_pinned_archive",
            "check": "calibration_gate",
            "expected": "ids 1509657 (weekday 2024-04-05, owner 217641, tags {22.04,kubuntu,kde,plasma}, code146/raw504/outside358/prose72/share0.290) and 1509701 (weekend 2024-04-06, owner217641, tags {22.04,kubuntu,networking,network-manager,internet}, code0/raw584/outside584/prose114/share0)",
            "observed": f"found {calibration['found_count']}/2; missing ids {calibration['missing_ids']}",
            "detail": "the two ids were created 2024-04-05T23:10:59Z and 2024-04-06T17:08:00Z (after the dump content cutoff 2024-03-31) so they cannot exist in the pinned archive; a live Stack Exchange API body download during diagnostics reproduces both expected counts under block_only, but it is not corpus data and not a gate input",
            "effect": "calibration gate FAIL; variant convention selection on calibration questions impossible; block_only used as documented primary convention; verdict cannot_tell",
        })
    diagnostics = stage3["meta"].get("unexpected_type_diagnostics") or []
    counted_unexpected = [d for d in diagnostics if d.get("policy")]
    if counted_unexpected or sorted(stage3["meta"]["body_edit_types"]) != [5, 8]:
        devs.append({
            "id": "unexpected_posthistory_body_revision_type_policy",
            "check": "as-posted body revision routing",
            "expected": "body_edit set {5,8}",
            "observed": f"chosen body_edit_types={stage3['meta']['body_edit_types']}; counted unexpected policy diagnostics={counted_unexpected}; counts has5={data_summary['body_revision_flags']['has_type5_questions']} has8={data_summary['body_revision_flags']['has_type8_questions']} has24={data_summary['body_revision_flags']['has_type24_questions']}",
            "detail": "conservative policy counted unexpected non-type2 revision types against mean text length >= 100 only when they met it; all other type diagnostics were kept out of the body-edit set",
            "effect": "routing and audit single-body-revision mask follow chosen body-edit set; reported",
        })
    # Both candidate masks existed in this archive; the route-consistent mask
    # has_type2 & ~has_edit coincides with the literal type2 and no type5 list
    # because every type8 question also has a type5 revision.
    single_mask_n = int(data_summary["route_counts"]["posts_body_single_body_revision"])
    literal_no_type5 = int(data_summary["body_revision_flags"]["has_type2_questions"]) - int(
        data_summary["body_revision_flags"]["has_type5_questions"])
    devs.append({
        "id": "audit_single_body_revision_mask_definition",
        "check": "parser audit sampling list",
        "expected": "STEP 6 wording: question ids with >=1 type2 and no type5",
        "observed": f"mask used: has_type2 and no chosen body-edit revision type (chosen types {stage3['meta']['body_edit_types']}, no unexpected counted policy); single mask count={single_mask_n}; literal has_type2 and no type5 count={literal_no_type5}",
        "detail": "route-consistent single-body-revision list; in this archive every type8 question also has a type5 revision and type24 was not counted, so the two masks coincide exactly",
        "effect": "no sampling difference: audit ids are the same under the routing-consistent and literal masks",
    })
    devs.append({
        "id": "exploratory_contrasts_computed_after_gate_failure",
        "check": "stop/go rule",
        "expected": "gates fail -> write cannot_tell diagnostics and stop expensive bootstrap",
        "observed": "pooled 10,000-draw bootstraps, all strata, close strata, account-cluster bootstraps and diagnostics were computed on the actual pinned archive",
        "detail": "deviated to provide exploratory non-verdict contrasts answering the research question; all are clearly labelled exploratory, thresholds were not adjusted, no gate was waived, and formal verdict remains cannot_tell",
        "effect": "formal verdict unchanged: cannot_tell; exploratory numbers are descriptive only",
    })
    devs.append({
        "id": "substitute_dump_not_used",
        "check": "corpus acquisition fallback",
        "expected": "substitute accepted only if eligible count 408150 and calibration ids reproduce exact expected counts",
        "observed": "pinned archive matched archive metadata size/sha1 and was used; Internet Archive metadata probes saw other stackexchange dump items/dates but none was verified to meet the 408150 count plus exact calibration under the same definitions",
        "detail": "no newer dump was silently substituted; no exploratory later dump was analysed",
        "effect": "pinned archive kept; gates fail -> verdict cannot_tell",
    })
    devs.append({
        "id": "live_api_probe_non_corpus_diagnostic",
        "check": "calibration convention diagnostic",
        "expected": "calibration from pinned archive only",
        "observed": "live Stack Exchange API bodies for ids 1509657/1509701 fetched during diagnostics reproduce expected counts under block_only",
        "detail": "used only to support the counting convention choice and explain the provenance mismatch; never corpus data, never gate input",
        "effect": "no protocol gate is satisfied by the API probe",
    })
    return devs


def _question_examples_from_checkpoints(root: Path) -> list[dict]:
    """Fifty actual question-level measurement records read from the full-run stage arrays."""
    stage1_npz = root / "checkpoints/stage1_posts.npz"
    stage3_npz = root / "checkpoints/stage3_final.npz"
    vocab_path = root / "checkpoints/vocab.json"
    if not (stage1_npz.exists() and stage3_npz.exists() and vocab_path.exists()):
        logger.warning("Question checkpoint arrays are absent; no question-level examples can be attached")
        return []
    stage1 = np.load(stage1_npz)
    stage3 = np.load(stage3_npz)
    vocab = read_json(vocab_path)
    qids = stage1["qids"]
    timestamps = stage1["ts"]
    weekday_flag = stage1["is_weekend"].astype(bool)
    owners = stage1["owner"]
    tag_offsets = stage1["tag_offsets"]
    tag_ids = stage1["tag_ids"]
    raw = stage3["raw"]
    code = stage3["code"]
    outside = stage3["outside"]
    prose = stage3["prose"]
    share = stage3["share"]
    route = stage3["route"]
    route_names = {
        0: "fallback_posts_body_no_type2",
        1: "posts_body_single_body_revision",
        2: "rendered_initial_markdown",
    }
    # Deterministic selection: first 25 weekday and first 25 weekend qualifying questions.
    per_day = 25
    selected: list[int] = []
    for want_weekend in (False, True):
        found = 0
        for i in range(len(qids)):
            if (bool(weekday_flag[i]) == want_weekend and int(owners[i]) > 0
                    and int(raw[i]) > 0 and int(code[i]) > 0):
                selected.append(i)
                found += 1
                if found == per_day:
                    break
        if found != per_day:
            raise RuntimeError("could not select 25 qualifying weekday/weekend question examples")
    examples: list[dict] = []
    for i in selected:
        tags = [str(vocab[int(tid)]) for tid in tag_ids[int(tag_offsets[i]):int(tag_offsets[i + 1])]]
        utc_date = datetime.fromtimestamp(int(timestamps[i]), tz=timezone.utc).strftime("%Y-%m-%d")
        day_label = "weekend" if bool(weekday_flag[i]) else "weekday"
        measures = {
            "raw_characters": int(raw[i]),
            "code_block_characters": int(code[i]),
            "outside_code_characters": int(outside[i]),
            "prose_words": int(prose[i]),
            "code_share": float(share[i]),
        }
        ex = {
            "input": (
                f"Ask Ubuntu question Id {int(qids[i])} ({day_label} UTC date {utc_date}, owner {int(owners[i])}, "
                f"tags {'|'.join(tags)}): report the as-posted block_only raw, code-block, outside-code, "
                f"prose-word and code-share measures."
            ),
            "output": json.dumps(measures),
            "predict_raw_characters": str(int(raw[i])),
            "predict_code_block_characters": str(int(code[i])),
            "predict_outside_code_characters": str(int(outside[i])),
            "predict_prose_words": str(int(prose[i])),
            "predict_code_share": repr(float(share[i])),
            "metadata_question_id": str(int(qids[i])),
            "metadata_owner_user_id": str(int(owners[i])),
            "metadata_weekday_or_weekend": day_label,
            "metadata_utc_date": utc_date,
            "metadata_utc_epoch": str(int(timestamps[i])),
            "metadata_tags": "|".join(tags),
            "metadata_route": route_names[int(route[i])],
            "metadata_measure_convention": "block_only",
            "metadata_source": "stackexchange askubuntu.com.7z pinned snapshot 1712475834",
            "metadata_seed": str(SEED),
        }
        ex_keys = set(ex)
        if not all(k in {"input", "output"} or k.startswith("metadata_") or k.startswith("predict_") for k in ex_keys):
            raise ValueError("schema-disallowed question-example key")
        examples.append(ex)
    return examples


def build_datasets(summary_text: str, meta_core: dict, root: Path | None = None) -> list[dict]:
    """Schema-conforming datasets: frozen-task summary example plus actual question-level outputs."""
    v = meta_core["verdict"]
    gates = v["gate_pass"]
    ex = {
        "input": "Do people ask longer questions at the weekend? A small study on one public question-and-answer dataset.",
        "output": summary_text,
        "predict_protocol_verdict": str(v["category"]),
        "predict_nonprotocol_exploratory_category_if_gates_ignored": str(v["exploratory_nonprotocol_category"]),
        "predict_calibration_gate": str(bool(gates["calibration_gate"])).lower(),
        "predict_parser_audit_gate": str(bool(gates["parser_audit_gate"])).lower(),
        "predict_question_count_match": str(bool(gates["question_count_gate"])).lower(),
        "predict_topic_strata_count_gate": str(bool(gates["topic_strata_count_gate"])).lower(),
        "predict_close_strata_count_gate": str(bool(gates["temporally_close_strata_count_gate"])).lower(),
        "metadata_eligible_question_count": str(meta_core["data"]["eligible_question_count"]),
        "metadata_pinned_archive_sha1": str(meta_core["protocol"]["pinned_data"]["sha1"]),
        "metadata_sample_fingerprint": str(meta_core["sample_fingerprint"]),
        "metadata_seed": str(SEED),
        "metadata_draws": str(DRAWS),
    }
    # Only allowed keys: input/output, metadata_*, predict_*; all strings here.
    allowed_exact = {"input", "output"}
    for k in ex:
        if k not in allowed_exact and not (k.startswith("metadata_") or k.startswith("predict_")):
            raise ValueError(f"schema-disallowed example key: {k}")
    examples = [ex]
    if root is not None and not meta_core.get("smoke_test"):
        examples.extend(_question_examples_from_checkpoints(root))
    return [{
        "dataset": "stackexchange askubuntu.com.7z (pinned Internet Archive dump, snapshot 1712475834)",
        "examples": examples,
    }]


def finalize_output(root: Path, summary_file: str = "results/final_summary.txt",
                    title_file: str = "results/final_title.txt",
                    meta_core_file: str = "results/metadata_core.json",
                    out_file: str = "full_method_out.json") -> dict:
    """Add reader prose (written by the writer subagent) and write the single final full_method_out.json."""
    meta_core = read_json(root / meta_core_file)
    # metadata_core was persisted with a placeholder-free structure; strip any non-final keys.
    meta = dict(meta_core)
    meta.pop("datasets", None)
    sum_path = root / summary_file
    if not sum_path.exists():
        raise FileNotFoundError(f"writer summary file missing: {sum_path}")
    summary_text = sum_path.read_text(encoding="utf-8").strip()
    if not summary_text:
        raise ValueError("writer summary file is empty")
    title_path = root / title_file
    if title_path.exists():
        title_text = title_path.read_text(encoding="utf-8").strip()
        if title_text:
            meta["title"] = title_text
    meta["summary"] = summary_text
    cap_path = root / "results" / "figure1_caption.txt"
    if cap_path.exists():
        caption_text = cap_path.read_text(encoding="utf-8").strip()
        if caption_text:
            meta["figures"] = [{
                "id": "weekend_raw_length_contrasts",
                "chart_type": "forest",
                "files": [
                    "figures/weekend_raw_length_contrasts.pdf",
                    "figures/weekend_raw_length_contrasts.png",
                ],
                "spec": "figures/weekend_raw_length_contrasts.spec.json",
                "plotted_values_csv": "results/weekend_raw_length_contrasts.csv",
                "caption": caption_text,
                "caption_file": "results/figure1_caption.txt",
                "label": "non-verdict exploratory contrast computed after gate failure; formal protocol verdict remains cannot_tell",
            }]
            meta["evidence_files"]["figure1_caption"] = "results/figure1_caption.txt"
    datasets = build_datasets(summary_text, meta_core, root=root)
    final = {"metadata": jsonable(meta), "datasets": jsonable(datasets)}
    # Strict allow_nan=False inside write_json guarantees no NaN/Inf anywhere in the output.
    write_json(root / out_file, final)
    logger.info("Wrote final output {} ({} bytes)", root / out_file, (root / out_file).stat().st_size)
    return final
