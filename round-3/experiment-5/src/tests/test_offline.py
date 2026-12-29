#!/usr/bin/env python3
"""Offline unit tests for gen_plan_experiment_2_idx2 (no live API traffic).

Run with:
  .venv/bin/python -m unittest tests.test_offline -v
or:
  .venv/bin/python tests/test_offline.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
RES = ROOT / "results"
for p in (str(SRC), str(RES), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import analysis  # noqa: E402
import api  # noqa: E402
import config  # noqa: E402
import pipeline  # noqa: E402
import reconstruct  # noqa: E402
import smoke  # noqa: E402
from dependencies import load_dependencies, sha256_file  # noqa: E402
from scipy.stats import binom, hypergeom  # noqa: E402

import audit_from_logs  # noqa: E402
import method  # noqa: E402
import output  # noqa: E402
from loguru import logger  # noqa: E402

logger.remove()  # silence dependency/pipeline INFO lines during unit tests

DEP_DIR = ROOT / config.DEP_SUBDIR
BASE = ROOT / "scratch" / "unit_tests"


def _now_2026_12_29() -> datetime:
    return smoke.fixture_now_2026_12_29()


def _now_2026_12_30() -> datetime:
    return smoke.fixture_now_2026_12_30()


def run_fixture(name: str, builder, *, diagnostics: bool = False,
                now_fn=None, dep_dir: Path | None = None) -> tuple[dict, dict, list, list]:
    """Run pipeline.run_experiment on synthetic responses; also rebuild from ledger."""
    dep_dir = Path(dep_dir) if dep_dir is not None else DEP_DIR
    dep = load_dependencies(dep_dir)
    responses = builder(dep) if callable(builder) else dict(builder)
    outdir = BASE / name
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    transport = api.FixtureTransport(responses)
    cfg = pipeline.RunConfig(
        dep_dir=dep_dir,
        outdir=outdir,
        mode="fixture",
        transport=transport,
        now_fn=now_fn or _now_2026_12_29,
        sleep_fn=lambda seconds: None,
        diagnostics=diagnostics,
    )
    out = pipeline.run_experiment(cfg)
    res = out["result"]
    ledger = reconstruct.load_ledger(outdir / "api_requests.jsonl")
    rec = reconstruct.reconstruct_result(
        dep_dir, ledger, diagnostics_enabled=diagnostics,
        snapshot_date=res["snapshot_date"], mode=res["mode"],
    )
    return res, rec, ledger, transport


def ledger_tags(ledger: list[dict]) -> list[str]:
    return [rec["tag"] for rec in ledger]


def all_gates(res: dict) -> dict[str, bool]:
    return {name: bool(g.get("pass")) for name, g in res["gates"].items()}


class TestDependencyValidation(unittest.TestCase):
    """Stage 2: INPUT VALIDATION on the staged art_yKVwfj3GK0je dependency files."""

    def test_dependency_constants_and_hashes(self):
        dep = load_dependencies(DEP_DIR)
        self.assertTrue(dep.ok, f"dependency problems: {dep.problems}")
        self.assertEqual(dep.problems, [])
        self.assertEqual(dep.D, 414451)
        self.assertEqual(dep.weekday_count, 309157)
        self.assertEqual(dep.weekend_count, 105294)
        self.assertEqual(dep.weekday_count + dep.weekend_count, dep.D)
        self.assertEqual(dep.E0, 1711927986)
        self.assertEqual(dep.E1, 1712358659)
        self.assertEqual(dep.E2, 1712423280)
        self.assertEqual(dep.C, 1712475834)
        self.assertEqual(dep.max_creationdate, "2024-03-31T23:33:06Z")
        self.assertEqual(dep.snapshot_utc, "2024-04-07T07:43:54Z")
        for rel, expected in config.EXPECTED_DEP_SHA256.items():
            got = sha256_file(DEP_DIR / rel)
            self.assertEqual(got, expected, f"{rel} sha256")
            self.assertEqual(dep.file_hashes.get(rel), expected)
        self.assertEqual(dep.archive.get("size"), 1071610861)
        self.assertEqual(dep.archive.get("sha1"), "15102a3bfa4578cd67ed34df8952ed5064184c7a")
        self.assertEqual(str(dep.archive.get("mtime")), str(config.EXPECTED_C))
        cal = dep.calibration
        self.assertTrue(cal.get("both_reproduce_expected"))
        for key, epoch in config.CALIBRATION_EPOCH_BY_ID.items():
            self.assertEqual(cal["fetched_items"][key]["creation_date_epoch"], int(epoch))

    def test_parser_audit_csv_and_fingerprint_independently(self):
        dep = load_dependencies(DEP_DIR)
        rows = list(csv.DictReader((DEP_DIR / "parser_audit.csv").open(encoding="utf-8", newline="")))
        self.assertEqual(len(rows), config.AUDIT_N)
        ids = [int(r["question_id"]) for r in rows]
        keys = [r["sha256_order_key"].strip() for r in rows]
        self.assertEqual(len(set(ids)), config.AUDIT_N)
        self.assertTrue(all(i > 0 for i in ids))
        self.assertEqual(keys, sorted(keys))
        for qid, key in zip(ids, keys):
            self.assertEqual(key, hashlib.sha256(f"{config.SEED}:{qid}".encode()).hexdigest())
        self.assertEqual(ids, dep.ids)
        self.assertEqual(dep.id_keys, keys)
        fp_recomputed = hashlib.sha256("\n".join(str(i) for i in sorted(ids)).encode("utf-8")).hexdigest()
        self.assertEqual(fp_recomputed, config.EXPECTED_FINGERPRINT)
        self.assertEqual(dep.fingerprint, config.EXPECTED_FINGERPRINT)
        audit_obj = json.loads((DEP_DIR / "parser_audit.json").read_text(encoding="utf-8"))
        self.assertEqual(audit_obj.get("audit_ids_generated"), ids)
        self.assertGreaterEqual(dep.agree_count, config.EXPECTED_AGREE_MIN)
        self.assertTrue(dep.audit_summary.get("audit_gate_passed"))
        self.assertEqual(dep.audit_summary.get("audited_count"), config.AUDIT_N)


class TestVerdictBranchesAndParity(unittest.TestCase):
    """Stage 1 synthetic fixtures; every verdict branch incl. supported/not_supported/cannot_tell."""

    def test_supported_k3(self):
        res, rec, ledger, transport = run_fixture("supported_k3", smoke.scenario_supported_k3)
        self.assertEqual(res["verdict"]["category"], "supported")
        self.assertEqual(res["verdict"]["reason"], "all_gates_pass")
        self.assertEqual(res["verdict"]["rule_step"], "rule_6_supported")
        self.assertTrue(all(all_gates(res).values()))
        self.assertEqual(res["totals"]["observed_totals"], [407973, 408122, 408136, 408150])
        self.assertEqual(res["totals"]["reference_totals"], {str(e): config.REFERENCE_TOTALS[e] for e in config.EPOCHS})
        self.assertTrue(res["totals"]["totals_match"])
        self.assertEqual(res["totals"]["epoch_pass"], {"E0": True, "E1": True, "E2": True, "C": True})
        ar = res["arithmetic"]
        self.assertEqual(ar["observed"]["deleted_observed"], 6478)
        self.assertEqual(ar["observed"]["added_observed"], 177)
        self.assertEqual(ar["observed"]["gap_observed"], 6301)
        self.assertEqual(ar["observed"]["deltas_observed"], [149, 14, 14])
        self.assertEqual(ar["observed"]["deltas_sum_observed"], 177)
        self.assertEqual(ar["observed"]["identity_closure_residual"], 0)
        self.assertEqual(ar["observed"]["identity_gap_residual"], 0)
        self.assertEqual(ar["observed"]["identity_delta_sum_residual"], 0)
        self.assertEqual(ar["observed"]["residuals"],
                         {"E0": 0, "E1": 0, "E2": 0, "C": 0})
        self.assertTrue(ar["arithmetic_identity"])
        self.assertTrue(ar["reference_identities_exact"])
        self.assertTrue(res["gates"]["arithmetic_gate"]["pass"])
        self.assertTrue(res["gates"]["reference_arithmetic_gate"]["pass"])
        sample = res["deletion_sample"]
        self.assertEqual(sample["batch_A_total"], 100)
        self.assertEqual(sample["batch_B_total"], 97)
        self.assertEqual(sample["absent_count_k"], 3)
        self.assertEqual(sample["k_a"], 0)
        self.assertEqual(sample["k_b"], 3)
        self.assertEqual(sample["observed_absent_share"], 3 / 200)
        self.assertEqual(sample["batch_method"], "filter_total")
        self.assertTrue(sample["sample_gate"])
        self.assertTrue(sample["interval_contains_k"])
        pf = res["gates"]["endpoint_semantics_gate"]["value"]
        self.assertEqual(pf["method"], "filter_total")
        self.assertEqual(pf["preflight_pair_total"], 2)
        self.assertEqual(pf["preflight_nonexistent_total"], 0)
        self.assertEqual(pf["preflight_artificial_total"], 0)
        self.assertEqual(res["quota_ledger"]["requests_made"], 11)
        self.assertEqual(res["quota_ledger"]["retries"], 0)
        self.assertEqual(res["quota_ledger"]["sleep_seconds_total"], 0.0)
        self.assertEqual(res["quota_ledger"]["quota_max_seen"], 300)
        self.assertEqual(res["quota_ledger"]["quota_remaining_first_observed"], 177)
        self.assertEqual(res["quota_ledger"]["quota_remaining_last_observed"], 159)
        self.assertEqual(ledger_tags(ledger), [
            "quota_probe_start", "preflight_pair_total", "preflight_nonexistent_total",
            "preflight_artificial_total", "total_1711927986", "total_1712358659",
            "total_1712423280", "total_1712475834", "batch_A", "batch_B", "quota_probe_end",
        ])
        self.assertEqual(rec, res)  # audit parity
        self.assertEqual(transport.calls[0],
                         api.canonical_request_key(smoke.QUOTA_PROBE_PATH, smoke.QUOTA_PROBE_PARAMS))

    def test_supported_k5(self):
        res, rec, ledger, _ = run_fixture("supported_k5", smoke.scenario_supported_k5)
        self.assertEqual(res["verdict"]["category"], "supported")
        self.assertEqual(res["deletion_sample"]["batch_A_total"], 98)
        self.assertEqual(res["deletion_sample"]["batch_B_total"], 97)
        self.assertEqual(res["deletion_sample"]["absent_count_k"], 5)
        self.assertTrue(res["deletion_sample"]["interval_contains_k"])
        self.assertTrue(res["gates"]["sample_gate"]["pass"])
        self.assertEqual(rec, res)
        self.assertEqual(list(res["verdict"]["gate_pass"].values()).count(True), len(res["gates"]))

    def test_not_supported_k15(self):
        res, rec, ledger, _ = run_fixture("not_supported_k15", smoke.scenario_not_supported_k15)
        self.assertEqual(res["verdict"]["category"], "not_supported")
        self.assertEqual(res["verdict"]["reason"], "absent_count_outside_exact_95pct_interval")
        self.assertEqual(res["verdict"]["rule_step"], "rule_7_not_supported")
        self.assertEqual(res["deletion_sample"]["absent_count_k"], 15)
        self.assertEqual(res["deletion_sample"]["batch_A_total"], 95)
        self.assertEqual(res["deletion_sample"]["batch_B_total"], 90)
        self.assertFalse(res["deletion_sample"]["sample_gate"])
        self.assertFalse(res["deletion_sample"]["interval_contains_k"])
        self.assertTrue(res["gates"]["totals_gate"]["pass"])
        self.assertTrue(res["gates"]["arithmetic_gate"]["pass"])
        self.assertFalse(res["gates"]["sample_gate"]["pass"])
        self.assertEqual(res["verdict"]["gate_failures"], ["sample_gate"])
        self.assertEqual(res["gates"]["structure_gate"]["value"]["k"], 15)
        self.assertFalse(res["gates"]["sample_gate"]["value"]["interval_contains_k"])
        self.assertEqual(rec, res)

    def test_totals_mismatch(self):
        res, rec, ledger, _ = run_fixture("totals_mismatch", smoke.scenario_totals_mismatch)
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "totals_mismatch")
        self.assertEqual(res["verdict"]["rule_step"], "rule_5_totals_and_structure")
        self.assertEqual(res["totals"]["observed_totals"], [407973, 408122, 408136, 408151])
        self.assertEqual(res["totals"]["epoch_pass"]["C"], False)
        self.assertEqual(res["totals"]["epoch_pass"]["E0"], True)
        self.assertEqual(res["gates"]["totals_gate"]["value"]["residuals"]["C"], 1)
        self.assertFalse(res["gates"]["totals_gate"]["pass"])
        self.assertEqual(res["verdict"]["gate_failures"], ["totals_gate"])
        self.assertEqual(rec, res)

    def test_missing_total_api_failure(self):
        res, rec, ledger, _ = run_fixture("missing_total", smoke.scenario_missing_total)
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "api_quota_or_backoff_failure")
        self.assertEqual(res["verdict"]["rule_step"], "rule_2_api_or_endpoint_semantics")
        self.assertEqual(res["totals"]["observed_totals"], [407973, 408122, 408136, None])
        self.assertTrue(res["api_status"]["failed"])
        self.assertFalse(res["api_status"]["quota_failure"])
        self.assertFalse(res["gates"]["api_completion_gate"]["pass"])

    def test_missing_total_failure_details(self):
        res, rec, ledger, _ = run_fixture("missing_total", smoke.scenario_missing_total)
        # the Census C call made three failed attempts then aborted the sequence
        c_tag = "total_1712475834"
        attempts = [r for r in ledger if r["tag"] == c_tag]
        self.assertEqual(len(attempts), 3)
        self.assertEqual([r["attempt"] for r in attempts], [1, 2, 3])
        self.assertEqual(attempts[0]["status_code"], 500)
        self.assertEqual(res["quota_ledger"]["retries"], 3)
        self.assertEqual(res["quota_ledger"]["sleeps"],
                         [{"tag": c_tag, "seconds": 5.0, "reason": "retry_wait"},
                          {"tag": c_tag, "seconds": 20.0, "reason": "retry_wait"}])
        self.assertEqual(res["quota_ledger"]["sleep_seconds_total"], 25.0)
        self.assertEqual(res["quota_ledger"]["requests_made"], 10)
        self.assertFalse(any(r["tag"] == "quota_probe_end" for r in ledger))
        self.assertEqual(rec, res)

    def test_missing_total_with_diagnostics_parity(self):
        res, rec, ledger, _ = run_fixture("missing_total_diag", smoke.scenario_missing_total,
                                         diagnostics=True)
        self.assertEqual(res["verdict"]["reason"], "api_quota_or_backoff_failure")
        self.assertFalse(res["boundary_diagnostics"]["evaluated"])
        self.assertEqual(res["boundary_diagnostics"]["requested_total_epochs"], [])
        self.assertEqual(res["quota_ledger"]["requests_made"], 10)
        self.assertEqual(rec, res)

    def test_quota_exhaustion(self):
        res, rec, ledger, _ = run_fixture("quota_exhaustion", smoke.scenario_quota_exhaustion)
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "api_quota_or_backoff_failure")
        self.assertEqual(res["verdict"]["rule_step"], "rule_2_api_or_endpoint_semantics")
        self.assertTrue(res["api_status"]["quota_failure"])
        self.assertTrue(res["verdict"]["detail"].get("quota_failure"))
        self.assertFalse(res["gates"]["quota_gate"]["pass"])
        self.assertFalse(res["gates"]["api_completion_gate"]["pass"])
        self.assertEqual(res["quota_ledger"]["requests_made"], 1)
        self.assertEqual(res["quota_ledger"]["quota_remaining_min"], 0)
        self.assertEqual(res["quota_ledger"]["quota_remaining_first_observed"], 0)
        self.assertTrue(res["quota_ledger"]["quota_exhausted_flag"])
        self.assertEqual(ledger_tags(ledger), ["quota_probe_start"])
        self.assertEqual(rec, res)

    def test_batch_total_above_100_malformed(self):
        res, rec, ledger, _ = run_fixture("batch_malformed", smoke.scenario_batch_malformed)
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "totals_mismatch")
        self.assertEqual(res["verdict"]["rule_step"], "rule_5_totals_and_structure")
        st = res["gates"]["structure_gate"]["value"]
        self.assertEqual(st["batch_A_total"], 101)
        self.assertEqual(st["batch_B_total"], 97)
        self.assertFalse(st["observed_totals_integers"] is False)  # totals integers still true
        self.assertTrue(any("batch_A_total_malformed" in v for v in st["violations"]))
        self.assertFalse(res["gates"]["structure_gate"]["pass"])
        self.assertFalse(res["gates"]["totals_gate"]["pass"])
        self.assertEqual(rec, res)

    def test_wrong_query_date(self):
        res, rec, ledger, _ = run_fixture("wrong_date", smoke.scenario_wrong_date,
                                         now_fn=_now_2026_12_30)
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "query_date_not_2026-12-29")
        self.assertEqual(res["verdict"]["rule_step"], "rule_4_date_gate")
        self.assertEqual(res["totals"]["observed_totals"], [407973, 408122, 408136, 408150])
        self.assertEqual(res["totals"]["totals_match"], True)
        self.assertFalse(res["gates"]["date_gate"]["pass"])
        self.assertEqual(res["totals"]["rows"][0]["query_date"], "2026-12-30")
        self.assertEqual(res["totals"]["rows"][0]["query_date_ok"], False)
        self.assertFalse(res["gates"]["totals_gate"]["pass"])
        self.assertFalse(res["verdict"]["conditions"]["date_ok"])
        self.assertEqual(rec, res)

    def test_endpoint_semantics_unresolved(self):
        res, rec, ledger, _ = run_fixture("endpoint_unresolved", smoke.scenario_endpoint_unresolved)
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "api_quota_or_backoff_failure")
        self.assertEqual(res["verdict"]["rule_step"], "rule_2_api_or_endpoint_semantics")
        pf = res["gates"]["endpoint_semantics_gate"]["value"]
        self.assertEqual(pf["method"], None)
        self.assertFalse(res["api_status"]["endpoint_semantics_resolved"])
        self.assertFalse(res["gates"]["endpoint_semantics_gate"]["pass"])
        self.assertEqual(pf["preflight_pair_total"], 2)
        self.assertEqual(pf["preflight_nonexistent_total"], 1)
        self.assertEqual(pf["preflight_pair_default_items"], 1)
        self.assertEqual(pf["preflight_nonexistent_default_items"], 0)
        self.assertEqual(res["totals"]["observed_totals"], [None, None, None, None])
        self.assertEqual(res["quota_ledger"]["requests_made"], 7)
        self.assertEqual(ledger_tags(ledger), [
            "quota_probe_start", "preflight_pair_total", "preflight_nonexistent_total",
            "preflight_artificial_total", "preflight_pair_default",
            "preflight_nonexistent_default", "quota_probe_end",
        ])
        self.assertEqual(rec, res)

    def test_fallback_filter_default_items_supported(self):
        res, rec, ledger, _ = run_fixture("fallback_supported", smoke.scenario_fallback_supported)
        self.assertEqual(res["verdict"]["category"], "supported")
        pf = res["gates"]["endpoint_semantics_gate"]["value"]
        self.assertEqual(pf["method"], "filter_default_items")
        self.assertEqual(pf["preflight_pair_default_items"], 2)
        self.assertEqual(pf["preflight_nonexistent_default_items"], 0)
        self.assertEqual(res["deletion_sample"]["batch_method"], "filter_default_items")
        self.assertEqual(res["deletion_sample"]["batch_A_total"], 100)
        self.assertEqual(res["deletion_sample"]["batch_B_total"], 97)
        self.assertEqual(res["deletion_sample"]["absent_count_k"], 3)
        self.assertTrue(res["deletion_sample"]["sample_gate"])
        self.assertEqual(res["gates"]["endpoint_semantics_gate"]["pass"], True)
        self.assertTrue(res["deletion_sample"]["batch_A_absent_ids"] == [])
        self.assertEqual(len(res["deletion_sample"]["batch_A_absent_ids"]), 0)
        self.assertEqual(len(res["deletion_sample"]["batch_B_absent_ids"]), 3)
        self.assertEqual(res["quota_ledger"]["requests_made"], 13)
        self.assertEqual(rec, res)

    def test_retry_then_success(self):
        res, rec, ledger, _ = run_fixture("retry_success", smoke.scenario_retry_then_success)
        self.assertEqual(res["verdict"]["category"], "supported")
        self.assertEqual(res["deletion_sample"]["absent_count_k"], 5)
        recs = [r for r in ledger if r["tag"] == "total_1711927986"]
        self.assertEqual([r["attempt"] for r in recs], [1, 2])
        self.assertEqual([r["status_code"] for r in recs], [500, 200])
        self.assertTrue(recs[0]["ok"] is False)
        self.assertTrue(recs[1]["ok"] is True)
        self.assertEqual(res["quota_ledger"]["retries"], 1)
        self.assertEqual(res["quota_ledger"]["requests_made"], 12)
        self.assertEqual(res["quota_ledger"]["sleeps"],
                         [{"tag": "total_1711927986", "seconds": 5.0, "reason": "retry_wait"}])
        self.assertEqual(res["quota_ledger"]["sleep_seconds_total"], 5.0)
        self.assertEqual(res["api_status"]["failed"], False)
        self.assertEqual(rec, res)

    def test_artificial_post_conflict(self):
        res, rec, ledger, _ = run_fixture("artificial_conflict", smoke.scenario_artificial_conflict)
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "artificial_post_conflict")
        self.assertEqual(res["verdict"]["rule_step"], "rule_3_artificial_post_conflict")
        ap = res["gates"]["artificial_post_gate"]["value"]
        self.assertTrue(ap["conflict"])
        self.assertEqual(ap["diagnostic_p3_total"], 1)
        self.assertEqual(ap["inside_cutoff_ids"], [1000000001])
        self.assertEqual(ap["excluded_per_epoch"], {"1711927986": 0, "1712358659": 0,
                                                    "1712423280": 1, "1712475834": 1})
        self.assertEqual(ap["excluded_totals_per_epoch"], {"1711927986": 407973,
                                                           "1712358659": 408122,
                                                           "1712423280": 408135,
                                                           "1712475834": 408149})
        self.assertFalse(res["gates"]["artificial_post_gate"]["pass"])
        self.assertEqual(res["verdict"]["gate_failures"], ["artificial_post_gate"])
        self.assertEqual(res["totals"]["observed_totals"], [407973, 408122, 408136, 408150])
        self.assertTrue(res["totals"]["totals_match"])
        self.assertEqual(res["quota_ledger"]["requests_made"], 12)
        self.assertEqual(rec, res)

    def test_artificial_post_outside_cutoff_no_conflict(self):
        res, rec, ledger, _ = run_fixture("artificial_outside", smoke.scenario_artificial_outside_cutoff)
        self.assertEqual(res["verdict"]["category"], "supported")
        ap = res["gates"]["artificial_post_gate"]["value"]
        self.assertEqual(ap["diagnostic_p3_total"], 1)
        self.assertEqual(ap["details_items_count"], 1)
        self.assertFalse(ap["conflict"])
        self.assertEqual(ap["inside_cutoff_ids"], [])
        self.assertEqual(ap["excluded_per_epoch"], {"1711927986": 0, "1712358659": 0,
                                                    "1712423280": 0, "1712475834": 0})
        self.assertTrue(res["gates"]["artificial_post_gate"]["pass"])
        self.assertTrue(res["deletion_sample"]["sample_gate"])
        self.assertEqual(rec, res)

    def test_boundary_diagnostics_exclusive_bound(self):
        res, rec, ledger, transport = run_fixture("supported_diag", smoke.scenario_supported_smoke,
                                                 diagnostics=True)
        self.assertEqual(res["verdict"]["category"], "supported")
        self.assertEqual(res["deletion_sample"]["absent_count_k"], 5)
        bd = res["boundary_diagnostics"]
        self.assertTrue(bd["evaluated"])
        self.assertEqual(bd["todate_semantics"], "exclusive_creation_date_lt_todate")
        self.assertTrue(bd["exclusive_bound_confirmed"])
        ev = bd["evidence"]
        self.assertEqual(ev["delta_E1_bound_to_E1_plus_1"], 1)
        self.assertEqual(ev["delta_E2_bound_to_E2_plus_1"], 1)
        self.assertEqual(ev["newest_creation_date_under_todate_E1"], 1712348497)
        self.assertFalse(ev["calibration_1509657_in_items_at_todate_E1"])
        self.assertTrue(ev["calibration_1509657_in_items_at_todate_E1_plus_1"])
        self.assertEqual(ev["newest_creation_date_under_todate_E1_plus_1"], config.EXPECTED_E1)
        self.assertEqual(ev["live_questions_created_exactly_at_E0"], 0)
        self.assertEqual(ev["live_questions_created_exactly_at_C_minus_1"], 0)
        self.assertEqual(bd["totals_observed"], {"1711927985": 407973, "1711927987": 407973,
                                                 "1712358658": 408121, "1712358660": 408123,
                                                 "1712423281": 408137, "1712475833": 408150})
        self.assertEqual(bd["item_probes"][str(config.EXPECTED_E1)]["question_ids"],
                         [1509643, 1509642, 1509641])
        self.assertNotIn(1509657, bd["item_probes"][str(config.EXPECTED_E1)]["question_ids"])
        self.assertIn(1509657, bd["item_probes"][str(config.EXPECTED_E1 + 1)]["question_ids"])
        self.assertTrue(res["gates"]["todate_semantics_diagnostic"]["pass"])
        self.assertEqual(res["quota_ledger"]["requests_made"], 19)
        self.assertEqual(ledger_tags(ledger), [
            "quota_probe_start", "preflight_pair_total", "preflight_nonexistent_total",
            "preflight_artificial_total", "total_1711927986", "total_1712358659",
            "total_1712423280", "total_1712475834", "batch_A", "batch_B",
            "boundary_total_1711927985", "boundary_total_1711927987",
            "boundary_total_1712358658", "boundary_total_1712358660",
            "boundary_total_1712423281", "boundary_total_1712475833",
            "boundary_items_1712358659", "boundary_items_1712358660", "quota_probe_end",
        ])
        self.assertEqual(rec, res)
        self.assertEqual(len(transport.calls), 19)

    def test_dependency_integrity_failure(self):
        corrupt_root = BASE / "corrupt_dep_root"
        if corrupt_root.exists():
            shutil.rmtree(corrupt_root)
        corrupt_dep = corrupt_root / "results"
        corrupt_dep.mkdir(parents=True, exist_ok=True)
        for rel in config.EXPECTED_DEP_FILES:
            shutil.copyfile(DEP_DIR / rel, corrupt_dep / rel)
        # append whitespace -> JSON still valid but SHA-256 no longer matches frozen digest
        p = corrupt_dep / "data_summary.json"
        p.write_bytes(p.read_bytes() + b"\n")
        dep_bad = load_dependencies(corrupt_dep)
        self.assertFalse(dep_bad.ok)
        self.assertTrue(any("dependency_sha256_mismatch:data_summary.json" in pr for pr in dep_bad.problems))

        res, rec, ledger, transport = run_fixture(
            "dep_failure", lambda d: {}, dep_dir=corrupt_dep, diagnostics=False,
        )
        self.assertEqual(res["verdict"]["category"], "cannot_tell")
        self.assertEqual(res["verdict"]["reason"], "dependency_integrity_failure")
        self.assertEqual(res["verdict"]["rule_step"], "rule_1_dependency_integrity")
        self.assertFalse(res["gates"]["dependency_integrity_gate"]["pass"])
        self.assertTrue(any("dependency_sha256_mismatch" in pr
                            for pr in res["gates"]["dependency_integrity_gate"]["value"]["problems"]))
        self.assertEqual(res["totals"]["observed_totals"], [None, None, None, None])
        self.assertEqual(ledger, [])
        self.assertEqual(res["quota_ledger"]["requests_made"], 0)
        self.assertEqual(res["api_status"]["failed"], True)
        self.assertEqual(rec, res)
        self.assertEqual(len(transport.calls), 0)

    def test_exact_intervals_computed_at_runtime_not_hardcoded(self):
        res, rec, ledger, _ = run_fixture("supported_k3", smoke.scenario_supported_k3)
        sample = res["deletion_sample"]
        p_ref = (config.EXPECTED_D - config.REFERENCE_TOTALS[config.EXPECTED_E0]) / config.EXPECTED_D
        self.assertAlmostEqual(sample["reference_deleted_share_p_ref"], p_ref, places=15)
        self.assertAlmostEqual(sample["expected_absent_count"], 200 * p_ref, places=12)
        self.assertAlmostEqual(sample["expected_absent_count"], 3.126063153424651, places=12)
        Lb = int(binom.ppf(0.025, 200, p_ref))
        Ub = int(binom.ppf(0.975, 200, p_ref))
        self.assertEqual((Lb, Ub), (0, 7))
        bint = sample["binomial_exact_95pct_interval"]
        self.assertEqual((bint["L"], bint["U"]), (Lb, Ub))
        self.assertIn("scipy.stats.binom.ppf", bint["method"])
        self.assertIn("scipy.stats.hypergeom.ppf",
                      sample["hypergeom_exact_95pct_interval"]["method"])
        Lh = int(hypergeom.ppf(0.025, config.EXPECTED_D, config.EXPECTED_D - config.REFERENCE_TOTALS[config.EXPECTED_E0], 200))
        Uh = int(hypergeom.ppf(0.975, config.EXPECTED_D, config.EXPECTED_D - config.REFERENCE_TOTALS[config.EXPECTED_E0], 200))
        self.assertEqual((sample["hypergeom_exact_95pct_interval"]["L"],
                          sample["hypergeom_exact_95pct_interval"]["U"]), (Lh, Uh))
        self.assertEqual((Lh, Uh), (0, 7))
        self.assertEqual(sample["direction_rough_band"], [0, 9])
        self.assertNotEqual((Lb, Ub), tuple(sample["direction_rough_band"]))
        cov_b = float(binom.cdf(Ub, 200, p_ref) - binom.cdf(Lb - 1, 200, p_ref))
        self.assertAlmostEqual(bint["coverage_of_integer_interval"], cov_b, places=15)
        self.assertGreater(bint["coverage_of_integer_interval"], 0.975)
        cov_h = float(hypergeom.cdf(Uh, config.EXPECTED_D, 6478, 200)
                      - hypergeom.cdf(Lh - 1, config.EXPECTED_D, 6478, 200))
        self.assertAlmostEqual(sample["hypergeom_exact_95pct_interval"]["coverage_of_integer_interval"], cov_h, places=15)
        self.assertGreater(sample["hypergeom_exact_95pct_interval"]["coverage_of_integer_interval"], 0.975)
        # tails for k=3
        self.assertAlmostEqual(sample["binomial_tails"]["P_K_le_k"], float(binom.cdf(3, 200, p_ref)), places=15)
        self.assertAlmostEqual(sample["binomial_tails"]["P_K_ge_k"], float(binom.sf(2, 200, p_ref)), places=15)
        self.assertAlmostEqual(sample["binomial_tails"]["pmf_at_k"], float(binom.pmf(3, 200, p_ref)), places=15)
        self.assertAlmostEqual(sample["hypergeom_tails"]["P_K_le_k"],
                              float(hypergeom.cdf(3, config.EXPECTED_D, 6478, 200)), places=15)

    def test_checks_one_line_per_gate_value_limit_result(self):
        res, rec, ledger, _ = run_fixture("supported_k3", smoke.scenario_supported_k3)
        lines = res["checks_lines"]
        self.assertGreaterEqual(len(lines), len(res["gates"]) + 2)
        for line in lines:
            self.assertIn(" | value=", line)
            self.assertIn(" | limit=", line)
            self.assertRegex(line, r"\| result=(PASS|FAIL|supported|not_supported|cannot_tell)$")
        # one line per gate + epoch totals + verdict rule line
        gate_lines = [l for l in lines if l.split(" | ")[0] in res["gates"]]
        self.assertEqual({l.split(" | ")[0] for l in gate_lines}, set(res["gates"]))
        self.assertEqual(len(gate_lines), len(res["gates"]))
        epoch_lines = [l for l in lines if l.startswith("epoch_total_")]
        self.assertEqual(len(epoch_lines), 4)
        self.assertTrue(any(l.startswith("verdict_rule |") for l in lines))


class TestSmokeAndAudit(unittest.TestCase):
    """Small fixture smoke run under test_run/ plus offline audit and output shape."""

    def test_smoke_run_writes_own_files_validates_and_audits(self):
        rc = method.main(["--smoke"])
        self.assertEqual(rc, 0)
        full_path = ROOT / "test_run" / "full_method_out.json"
        self.assertTrue(full_path.exists())
        out_obj = json.loads(full_path.read_text(encoding="utf-8"))
        # exp_gen_sol_out shape (top-level metadata+datasets only)
        self.assertEqual(set(out_obj.keys()), {"metadata", "datasets"})
        self.assertEqual(len(out_obj["datasets"]), 1)
        ds = out_obj["datasets"][0]
        self.assertEqual(set(ds.keys()), {"dataset", "examples"})
        examples = ds["examples"]
        self.assertEqual(len(examples), 10)  # summary + 4 census + 2 batch + 3 preflight
        self.assertEqual(examples[0]["input"], config.ARTIFACT_QUESTION)
        self.assertEqual(examples[0]["predict_protocol_verdict"], "supported")
        shape_ok, problems = audit_from_logs.example_shape_ok(examples)
        self.assertTrue(shape_ok, problems)
        for ex in examples[:5]:
            self.assertTrue(any(k.startswith("predict_") for k in ex))
            self.assertTrue(all(isinstance(v, str) for k, v in ex.items()
                                if k.startswith("predict_") or k.startswith("metadata_")))
        # metadata checks are one line per gate/check (value, limit, result)
        checks = out_obj["metadata"]["checks"]
        self.assertTrue(all(" | value=" in l and " | limit=" in l and " | result=" in l for l in checks))
        self.assertEqual(out_obj["metadata"]["sample_fingerprint"], config.EXPECTED_FINGERPRINT)
        self.assertTrue(out_obj["metadata"]["verdict"]["category"] == "supported")

        audit_out = ROOT / "test_run" / "results" / "audit_result.json"
        rep = audit_from_logs.run_audit(
            ROOT / "test_run" / "results", DEP_DIR, full_path, out_path=audit_out,
        )
        self.assertTrue(rep["ok"], rep["failed_checks"])
        self.assertEqual(rep["reconstructed_verdict"]["category"], "supported")
        self.assertEqual(rep["reconstructed_k"], 5)
        self.assertEqual(rep["reconstructed_interval"], [0, 7])
        self.assertTrue(rep["examples_audit"]["ok"])
        self.assertEqual(rep["examples_audit"]["example_count"], 10)
        self.assertTrue(all(v["equal"] for v in rep["equalities"].values()))
        # self hashes reported: 5 staged dependency files + ledger + metadata_core
        # + smoke prose files final_title.txt and final_summary.txt (no figures.json)
        self.assertEqual(len(rep["input_sha256"]), 5 + 1 + 1 + 2)
        self.assertIn("test_run/results/api_requests.jsonl", rep["input_sha256"])
        self.assertIn("test_run/results/verdict.json", rep["output_sha256"])
        self.assertIn("test_run/full_method_out.json", rep["output_sha256"])
        self.assertTrue(audit_out.with_name("audit_result.sha256").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
