"""Unit tests for the core measurement, taxonomy, strata, null, and verdict components.

Run: ``.venv/bin/python -m unittest discover -s tests -v`` from the repo root.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from text_measures import (  # noqa: E402
    measure_html, measure_markdown, render_markdown, calibration_targets,
)
from tag_taxonomy import (  # noqa: E402
    CODENAMES, FLAVORS, classify_tag, parse_tags_attr, taxonomy_audit,
)
from strata_analysis import (  # noqa: E402
    build_strata, observed_median_paired_diff,
)
from permutation_null import (  # noqa: E402
    build_null_structures, run_permutation_null, summarize_null,
)
from gates_verdict import (  # noqa: E402
    evaluate_calibration, evaluate_parser_audit, compute_verdict,
)
from analysis_stage import (  # noqa: E402
    validate_measures, validate_null_summaries, determinism_subset_check,
)


def _prose(n_words: int, total_chars: int) -> str:
    base = total_chars // n_words
    rem = total_chars - base * n_words
    lens = [base + 1] * rem + [base] * (n_words - rem)
    assert sum(lens) == total_chars and len(lens) == n_words and base >= 1
    return " ".join(chr(97 + i % 26) * lens[i] for i in range(n_words))


class TestTextMeasures(unittest.TestCase):
    def test_html_blocks_inline_pre_and_entities(self):
        html = "<p>Hello <b>world</b></p><pre>a b\n c</pre><p>After &amp; more</p>"
        m = measure_html(html)
        # outside tokens: Hello, world, After, &, more = 5+5+5+1+4 = 20 nonspace
        self.assertEqual(m.outside_chars, 20)
        self.assertEqual(m.prose_words, 5)
        self.assertEqual(m.code_chars, 3)       # a, b, c -> 3 nonspace chars
        self.assertEqual(m.raw_chars, 23)
        self.assertAlmostEqual(m.code_share, 3 / 23, places=15)

    def test_fence_lines_outside_pre_removed_and_comments_ignored(self):
        html = "<p>Alpha</p>\n```\nBeta gamma\n```\n<!-- hidden words --><pre>code block</pre>"
        m = measure_html(html)
        self.assertEqual(m.code_chars, 9)       # "codeblock" -> 4 + 5
        self.assertEqual(m.outside_chars, 14)   # Alpha(5)+Beta(4)+gamma(5)
        self.assertEqual(m.prose_words, 3)
        self.assertEqual(m.raw_chars, 23)

    def test_empty_and_whitespace_only_undefined_share(self):
        m = measure_html("<p>   </p><pre> \n \t </pre>")
        self.assertEqual((m.raw_chars, m.code_chars, m.outside_chars, m.prose_words), (0, 0, 0, 0))
        self.assertIsNone(m.code_share)

    def test_markdown_fenced_code_synthetic_calibration_targets(self):
        md_weekday = _prose(72, 358) + "\n\n```\n" + "b" * 146 + "\n```\n"
        md_weekend = _prose(114, 584) + "\n"
        m1 = measure_markdown(md_weekday)
        m2 = measure_markdown(md_weekend)
        t1 = calibration_targets()[1509657]
        t2 = calibration_targets()[1509701]
        self.assertEqual((m1.raw_chars, m1.code_chars, m1.outside_chars, m1.prose_words),
                         (t1["raw_chars"], t1["code_chars"], t1["outside_chars"], t1["prose_words"]))
        self.assertEqual(round(m1.code_share, 3), t1["share_rounded_3dp"])
        self.assertEqual((m2.raw_chars, m2.code_chars, m2.outside_chars, m2.prose_words),
                         (t2["raw_chars"], t2["code_chars"], t2["outside_chars"], t2["prose_words"]))
        self.assertEqual(round(m2.code_share, 3), t2["share_rounded_3dp"])
        # route A HTML (rendered markdown) equals route B rendered-markdown measure
        self.assertEqual(measure_html(render_markdown(md_weekday)), m1)


class TestTagTaxonomy(unittest.TestCase):
    def test_parse_pipe_angle_single_lower_dedupe(self):
        self.assertEqual(parse_tags_attr("|22.04|KDE|kde|apt|"), ["22.04", "kde", "apt"])
        self.assertEqual(parse_tags_attr("<bash><22.04><bash>"), ["bash", "22.04"])
        self.assertEqual(parse_tags_attr("Networking"), ["networking"])
        self.assertEqual(parse_tags_attr(""), [])

    def test_classification_exact_metadata_vs_topic(self):
        for t in ("22.04", "22.04.1", "20.04", "18.04", "24.10"):
            self.assertEqual(classify_tag(t), "metadata", t)
        for t in ("22.4", "2204", "4.04", "022.04", "22.04-beta", "22.04.1.2"):
            self.assertEqual(classify_tag(t), "topic", t)
        for t in CODENAMES | FLAVORS:
            self.assertEqual(classify_tag(t), "metadata", t)
        for t in ("kde", "plasma", "networking", "network-manager", "internet", "apt", "bash"):
            self.assertEqual(classify_tag(t), "topic", t)

    def test_audit_all_ok(self):
        audit = taxonomy_audit()
        self.assertTrue(audit["all_ok"])
        self.assertEqual(audit["n_codenames"], len(CODENAMES))
        self.assertEqual(audit["n_flavors"], len(FLAVORS))


class TestStrata(unittest.TestCase):
    def setUp(self):
        w = 14 * 86400 * 1_000_000
        self.window_us = w
        # owner 1: apt (topic) both labels close; 22.04 (metadata) both labels;
        # owner 2: apt weekday+weekend but dates separated > window (not close);
        # owner 3: apt weekday+weekend at exactly window boundary (close qualifies);
        # owner -1 missing owner excluded; owner 4 raw=0 excluded.
        self.owners = np.array([1, 1, 1, 1, 2, 2, 3, 3, -1, 4, 4], dtype=np.int64)
        self.epochs = np.array([
            0, 100, 200, 300,
            0, w + 1,
            0, w,
            10, 100, 200,
        ], dtype=np.int64)
        self.weekend = np.array([False, True, False, True, False, True, False, True, False, False, True])
        self.tags = [
            ("apt", "22.04"), ("apt", "22.04"), ("apt", "22.04"), ("apt", "22.04"),
            ("apt",), ("apt",),
            ("apt",), ("apt",),
            ("apt",), ("bash",), ("bash",),
        ]
        self.shares = np.array([0.4, 0.1, 0.5, 0.6, 0.2, 0.3, 0.2, 0.4, 0.9, 0.0, 0.0])
        self.raw = np.array([1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0])

    def test_build_strata_eligibility_close_window_counts(self):
        res = build_strata(qids=np.arange(len(self.owners)), owners=self.owners,
                           epochs_us=self.epochs, weekend=self.weekend,
                           tags_list=self.tags, shares=self.shares, raw_chars=self.raw,
                           close_window_seconds=14 * 86400)
        self.assertEqual(res["diagnostics"]["eligible_questions_with_owner_and_raw_gt0"], 8)
        # topic strata: owner1 apt, owner2 apt, owner3 apt = 3
        topic_keys = [(s.owner, s.tag) for s in res["topic_strata"]]
        self.assertEqual(topic_keys, [(1, "apt"), (2, "apt"), (3, "apt")])
        # metadata strata: owner1 22.04 = 1
        meta_keys = [(s.owner, s.tag) for s in res["metadata_strata"]]
        self.assertEqual(meta_keys, [(1, "22.04")])
        # close topic: owner1 and owner3 qualify; owner2 (diff = window+1 us) does not
        close_keys = [(s.owner, s.tag) for s in res["close_topic_strata"]]
        self.assertEqual(close_keys, [(1, "apt"), (3, "apt")])

        # inspect owner 2: full qualifies but close window +1 microsecond excludes both members
        row2 = [r for r in res["summary_rows"] if r["owner"] == 2][0]
        self.assertEqual(row2["tag_class"], "topic")
        self.assertFalse(row2["close_qualifies"])
        row3 = [r for r in res["summary_rows"] if r["owner"] == 3][0]
        self.assertTrue(row3["close_qualifies"])
        self.assertEqual(row3["n_total"], 2)
        self.assertEqual(row3["close_n_total"], 2)

        # owner1 apt: weekday shares [0.4,0.5] median 0.45; weekend [0.1,0.6] median 0.35
        topic1 = res["topic_strata"][0]
        self.assertAlmostEqual(topic1.weekday_median_share, 0.45)
        self.assertAlmostEqual(topic1.weekend_median_share, 0.35)
        self.assertAlmostEqual(topic1.paired_diff, -0.10)

    def test_close_subset_selects_only_near_members(self):
        w = self.window_us
        owners = np.array([20, 20, 20, 20], dtype=np.int64)
        epochs = np.array([0, 100, 10 * w, 10 * w + w + 1], dtype=np.int64)
        # epoch 0 weekday .4; epoch 100 weekend .1 (near, diff100 <=w)
        # epoch 10w weekday .2; epoch 10w+w+1 weekend .8 (diff w+1 > w, far)
        weekend = np.array([False, True, False, True])
        tags = [("apt",), ("apt",), ("apt",), ("apt",)]
        shares = np.array([0.4, 0.1, 0.2, 0.8])
        raw = np.ones(4, dtype=np.int64)
        res = build_strata(qids=np.arange(4), owners=owners, epochs_us=epochs, weekend=weekend,
                           tags_list=tags, shares=shares, raw_chars=raw, close_window_seconds=14 * 86400)
        self.assertEqual(len(res["topic_strata"]), 1)
        full = res["topic_strata"][0]
        self.assertAlmostEqual(full.weekday_median_share, 0.3)
        self.assertAlmostEqual(full.weekend_median_share, 0.45)
        self.assertAlmostEqual(full.paired_diff, 0.15)
        self.assertEqual(len(res["close_topic_strata"]), 1)
        close = res["close_topic_strata"][0]
        self.assertEqual(close.n, 2)
        self.assertEqual(close.n_weekday, 1)
        self.assertEqual(close.n_weekend, 1)
        self.assertAlmostEqual(close.weekday_median_share, 0.4)
        self.assertAlmostEqual(close.weekend_median_share, 0.1)
        self.assertAlmostEqual(close.paired_diff, -0.30)

    def test_observed_median_paired_diff_unweighted(self):
        # reuse simple constructed strata values via build_strata
        res = build_strata(qids=np.arange(4), owners=np.array([1, 1, 2, 2]),
                           epochs_us=np.array([0, 1, 0, 1]), weekend=np.array([False, True, False, True]),
                           tags_list=[("apt",), ("apt",), ("bash",), ("bash",)],
                           shares=np.array([0.5, 0.0, 0.4, 0.3]), raw_chars=np.ones(4, dtype=np.int64))
        # diffs: stratum1 -0.5; stratum2 -0.1; median of [-0.5,-0.1] = -0.3
        self.assertAlmostEqual(observed_median_paired_diff(res["topic_strata"]), -0.3)


class TestPermutationNull(unittest.TestCase):
    def test_exact_enumeration_diff_multiset_for_n2k1_and_n3k1(self):
        # n=2, k=1 shares [0.2, 0.8] -> diffs -0.6, +0.6
        res2 = build_strata(qids=np.arange(2), owners=np.array([1, 1]), epochs_us=np.array([0, 1]),
                            weekend=np.array([False, True]), tags_list=[("apt",), ("apt",)],
                            shares=np.array([0.2, 0.8]), raw_chars=np.ones(2, dtype=np.int64))
        st2 = res2["topic_strata"]
        structs2 = build_null_structures(st2, max_comb=256, max_stored_diffs=100)
        self.assertEqual(structs2["enum_comb_threshold"] >= 2, True)
        g = structs2["small_groups"][2]
        np.testing.assert_allclose(sorted(g["flat"].tolist()), [-0.6, 0.6], atol=1e-12, rtol=1e-12)

        # n=3, k=1 shares [0.1, 0.2, 0.3], weekend at index2 -> weekday count k=1
        res3 = build_strata(qids=np.arange(3), owners=np.array([1, 1, 1]), epochs_us=np.array([0, 1, 2]),
                            weekend=np.array([False, True, True]), tags_list=[("apt",)] * 3,
                            shares=np.array([0.1, 0.2, 0.3]), raw_chars=np.ones(3, dtype=np.int64))
        st3 = res3["topic_strata"]
        self.assertEqual((st3[0].n, st3[0].k_weekday), (3, 1))
        structs3 = build_null_structures(st3, max_comb=256, max_stored_diffs=100)
        g3 = structs3["small_groups"][3]
        np.testing.assert_allclose(sorted(g3["flat"].tolist()), [-0.15, 0.0, 0.15], atol=1e-12, rtol=1e-12)

    def test_large_strata_sampling_path_and_determinism(self):
        res = build_strata(qids=np.arange(3), owners=np.array([1, 1, 1]), epochs_us=np.array([0, 1, 2]),
                           weekend=np.array([False, True, True]), tags_list=[("apt",)] * 3,
                           shares=np.array([0.1, 0.2, 0.3]), raw_chars=np.ones(3, dtype=np.int64))
        st = res["topic_strata"]
        structs = build_null_structures(st, max_comb=1, max_stored_diffs=100)
        self.assertEqual(structs["n_small_strata"], 0)
        self.assertEqual(structs["n_large_strata"], 1)
        r1 = run_permutation_null(st, seed=123, draws=50, max_comb=1, max_stored_diffs=100)
        r2 = run_permutation_null(st, seed=123, draws=50, max_comb=1, max_stored_diffs=100)
        self.assertTrue(np.array_equal(r1["null_statistics"], r2["null_statistics"]))
        vals = r1["null_statistics"]
        self.assertTrue(np.all(np.isfinite(vals)))
        self.assertTrue(np.all(np.isin(np.round(vals, 10), np.round([-0.15, 0.0, 0.15], 10))))

    def test_run_small_and_summarize_tail_inclusive(self):
        res = build_strata(qids=np.arange(2), owners=np.array([1, 1]), epochs_us=np.array([0, 1]),
                           weekend=np.array([False, True]), tags_list=[("apt",), ("apt",)],
                           shares=np.array([0.2, 0.8]), raw_chars=np.ones(2, dtype=np.int64))
        out = run_permutation_null(res["topic_strata"], seed=7, draws=100, max_comb=256, max_stored_diffs=100)
        vals = out["null_statistics"]
        self.assertEqual(len(out["null_statistics"]), 100)
        self.assertTrue(np.all(np.isin(np.round(vals, 12), np.round([-0.6, 0.6], 12))))
        arr = np.array([-0.1, 0.0, 0.1, 0.2], dtype=np.float64)
        s = summarize_null(arr, 0.05, draws=4)
        self.assertEqual(s["tail_low_count"], 2)   # values <= 0.05: -0.1, 0.0
        self.assertEqual(s["tail_high_count"], 2)  # values >= 0.05: 0.1, 0.2
        self.assertAlmostEqual(s["tail_low_fraction"], 0.5)
        self.assertAlmostEqual(s["tail_high_fraction"], 0.5)
        self.assertTrue(s["null_p025"] <= s["null_median"] <= s["null_p975"])
        self.assertAlmostEqual(s["null_interval_half_width"], (s["null_p975"] - s["null_p025"]) / 2.0)
        self.assertTrue(s["observed_inside_null_2_5_97_5_interval"])  # 0.05 lies between p025 and p975
        s_above = summarize_null(arr, 0.3, draws=4)
        self.assertFalse(s_above["observed_inside_null_2_5_97_5_interval"])
        self.assertTrue(s_above["observed_above_null_p975"])

    def test_enum_threshold_budget_scaling(self):
        # comb values 2 and 300; budget 5 entries -> threshold must drop below 300
        # import private helper deliberately for unit coverage
        from permutation_null import _choose_enum_threshold
        T, stored = _choose_enum_threshold([2] * 2 + [300], max_comb=256, budget=5)
        self.assertEqual((T, stored), (2, 4))
        T0, stored0 = _choose_enum_threshold([300], max_comb=256, budget=5_000_000)
        self.assertEqual((T0, stored0), (0, 0))

    def test_validate_null_summaries_and_validate_measures(self):
        res = build_strata(qids=np.arange(2), owners=np.array([1, 1]), epochs_us=np.array([0, 1]),
                           weekend=np.array([False, True]), tags_list=[("apt",), ("apt",)],
                           shares=np.array([0.2, 0.8]), raw_chars=np.ones(2, dtype=np.int64))
        out = run_permutation_null(res["topic_strata"], seed=7, draws=50, max_comb=256, max_stored_diffs=100)
        obs = float(res["topic_strata"][0].paired_diff)
        summ = summarize_null(out["null_statistics"], obs, 50)
        ps = {"all_topic": summ, "close_topic": {"available": False}, "metadata": {"available": False}}
        vn = validate_null_summaries({"all_topic": out["null_statistics"],
                                     "close_topic": np.zeros(0), "metadata": np.zeros(0)}, ps, 50)
        self.assertTrue(vn["all_ok"])
        bad = dict(summ); bad["tail_low_fraction"] += 0.01
        vn_bad = validate_null_summaries({"all_topic": out["null_statistics"],
                                         "close_topic": np.zeros(0), "metadata": np.zeros(0)},
                                         {"all_topic": bad, "close_topic": {"available": False},
                                          "metadata": {"available": False}}, 50)
        self.assertFalse(vn_bad["all_ok"])

        vm = validate_measures(np.arange(3), np.array([10, 0, 5]), np.array([3, 0, 5]),
                               np.array([7, 0, 0]), np.array([2, 0, 0]),
                               np.array([0.3, np.nan, 1.0]), np.array([False, False, True]),
                               np.array([False, False, False]))
        self.assertTrue(vm["all_count_invariants_ok"])
        vm_bad = validate_measures(np.arange(2), np.array([10, 5]), np.array([3, 5]),
                                   np.array([8, 0]), np.array([2, 0]),
                                   np.array([0.3, 1.0]), np.array([False, False]), np.array([False, False]))
        self.assertFalse(vm_bad["all_count_invariants_ok"])
        self.assertEqual(vm_bad["raw_equals_code_plus_outside_violations"], 1)

    def test_determinism_subset_check(self):
        res = build_strata(qids=np.arange(2), owners=np.array([1, 1]), epochs_us=np.array([0, 1]),
                           weekend=np.array([False, True]), tags_list=[("apt",), ("apt",)],
                           shares=np.array([0.2, 0.8]), raw_chars=np.ones(2, dtype=np.int64))
        det = determinism_subset_check(res["topic_strata"], seed=7, draws=10,
                                       max_enum_comb=256, max_stored_diffs=100,
                                       subset_size=10, subset_draws=5)
        self.assertTrue(det["available"])
        self.assertTrue(det["ok"])


class TestGatesVerdict(unittest.TestCase):
    def _summary(self, obs, tl, th, p025=-0.2, p975=0.2, available=True):
        return {"available": available, "observed": obs, "tail_low_fraction": tl,
                "tail_high_fraction": th, "null_p025": p025, "null_p975": p975}

    def test_calibration_pass_fabricated_only_from_present_rows(self):
        t = calibration_targets()
        qids = np.array(sorted(t.keys()), dtype=np.int64)
        owners = np.array([217641, 217641], dtype=np.int64)
        # qids sorted: 1509657 weekday, 1509701 weekend
        weekend = np.array([False, True], dtype=bool)
        measures = {
            "raw_chars": np.array([504, 584], dtype=np.int64),
            "code_chars": np.array([146, 0], dtype=np.int64),
            "outside_chars": np.array([358, 584], dtype=np.int64),
            "prose_words": np.array([72, 114], dtype=np.int64),
            "code_share": np.array([146 / 504, 0.0], dtype=np.float64),
        }
        cal = evaluate_calibration(qids, owners, weekend, measures)
        self.assertTrue(cal["calibration_pass"])
        self.assertEqual(cal["missing_qids_in_snapshot"], [])
        # absent snapshot => fail, no fabrication
        cal_absent = evaluate_calibration(np.array([1, 2], dtype=np.int64),
                                          np.array([217641, 217641], dtype=np.int64),
                                          np.array([False, True], dtype=bool), measures)
        self.assertFalse(cal_absent["calibration_pass"])
        self.assertEqual(cal_absent["missing_qids_in_snapshot"], [1509657, 1509701])

    def test_parser_audit_agreement_tolerances(self):
        mds = [_prose(5, 25), _prose(6, 30) + "\n\n```\n" + "c" * 10 + "\n```\n"]
        from text_measures import measure_markdown
        ms = [measure_markdown(x) for x in mds]
        qids = np.array([100, 101], dtype=np.int64)
        single = np.array([True, True], dtype=bool)
        route_a_raw = np.array([m.raw_chars for m in ms], dtype=np.int64)
        route_a_code = np.array([m.code_chars for m in ms], dtype=np.int64)
        route_a_prose = np.array([m.prose_words for m in ms], dtype=np.int64)
        audit = evaluate_parser_audit(qids, single, mds, route_a_raw, route_a_code, route_a_prose,
                                      seed=20261229, audit_n=2, audit_min_agree=2)
        self.assertTrue(audit["parser_audit_pass"])
        self.assertEqual(audit["agreements"], 2)
        self.assertEqual(audit["errors"], 0)
        # perturb route A code for one row beyond tolerance => disagreement
        bad_code = route_a_code.copy(); bad_code[0] += 3
        audit2 = evaluate_parser_audit(qids, single, mds, route_a_raw, bad_code, route_a_prose,
                                       seed=20261229, audit_n=2, audit_min_agree=2)
        self.assertFalse(audit2["parser_audit_pass"])
        self.assertEqual(audit2["disagreements"], 1)

    def test_verdict_rules_and_metadata_never_supports(self):
        gates_pass = {"calibration_pass": True, "parser_audit_pass": True, "question_count_match": True,
                      "parser_audit_agreements": 200, "parser_audit_audited": 200,
                      "parser_audit_min_agree": 190, "question_count_actual": 408150,
                      "question_count_expected": 408150}
        gates_fail = dict(gates_pass); gates_fail["calibration_pass"] = False

        stats_support = {"all_topic": self._summary(-0.03, 0.01, 0.99),
                         "close_topic": self._summary(-0.03, 0.01, 0.99),
                         "metadata": self._summary(-0.5, 0.001, 0.999)}
        v1 = compute_verdict(gates_pass, stats_support, 400, 400)
        self.assertEqual(v1["verdict"], "supports_beyond_random_labels")
        self.assertFalse(v1["support_claim_stopped"])
        self.assertTrue(v1["component_checks"]["metadata_never_supports_hypothesis"])

        # metadata alone never rescues neutral topic sets
        neutral = self._summary(0.0, 0.5, 0.5)
        stats_meta_only = {"all_topic": neutral, "close_topic": neutral,
                           "metadata": self._summary(-0.5, 0.001, 0.999)}
        v2 = compute_verdict(gates_pass, stats_meta_only, 400, 400)
        self.assertEqual(v2["verdict"], "no_difference")
        self.assertEqual(v2["component_checks"]["metadata_verdict_role"], "descriptive_only")

        stats_opp = {"all_topic": self._summary(0.03, 0.99, 0.01),
                     "close_topic": self._summary(0.03, 0.99, 0.01),
                     "metadata": self._summary(-0.5, 0.001, 0.999)}
        v3 = compute_verdict(gates_pass, stats_opp, 400, 400)
        self.assertEqual(v3["verdict"], "against_opposite_sign")

        # gate failure dominates even strong supporting statistics
        v4 = compute_verdict(gates_fail, stats_support, 400, 400)
        self.assertEqual(v4["verdict"], "cannot_tell")
        self.assertTrue(v4["support_claim_stopped"])

        # strata count below minimum => cannot_tell
        v5 = compute_verdict(gates_pass, stats_support, 299, 400)
        self.assertEqual(v5["verdict"], "cannot_tell")
        self.assertTrue(v5["support_claim_stopped"])
        self.assertFalse(v5["component_checks"]["n_topic_strata_ge_min"])

    def test_nonfinite_threshold_rule_no_difference(self):
        gates_pass = {"calibration_pass": True, "parser_audit_pass": True, "question_count_match": True}
        stats = {"all_topic": self._summary(-0.02, 0.01, 0.99),  # not <= -0.02? float equality; -0.02 <= -0.02 true
                 "close_topic": self._summary(-0.019, 0.01, 0.99),
                 "metadata": self._summary(0.0, 0.5, 0.5)}
        v = compute_verdict(gates_pass, stats, 300, 300)
        self.assertEqual(v["verdict"], "no_difference")


if __name__ == "__main__":
    unittest.main()
