#!/usr/bin/env python3
"""T1-T3 synthetic/unit checks for measures, count-rule fixture, calibration/audit logic and gates."""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np

from src.audit import AUDIT_N, build_candidate_masks, compare_audit_ids, select_top_n
from src.calibration import _history_summary, evaluate_calibration_question
from src.config import (
    ARTIFICIAL_SET,
    AUDIT_SEED,
    CALIBRATION_IDS,
    CUTOFF,
    DAY_START,
    EXPECTED_QUESTION_COUNT,
    NEXT_DAY_START,
    REPORTED_STRICT_COUNT,
    SEED,
)
from src.gates import assemble_gates, count_rule_table, rule_sensitivity
from src.measures import count_html, make_markdown_renderer, nonws_count, remove_fence_lines
from src.scan import lowest_type2_text, parse_epoch, parse_tags, scan_posts_count_rules
from src.xmlparts import resolve_xml_sources, source_exists, split_xml_file


def _iso(epoch: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


# -----------------------------------------------------------------------------
# T1 counting-unit tests
# -----------------------------------------------------------------------------
def test_measures():
    from src.measures import _self_test

    _self_test()
    # raw == code + outside and share in [0,1] for a range of snippets
    snippets = [
        "<p>Hello &amp; world <code>x=1</code>.</p><pre><code>a b\nc</code></pre><p>Next<br>line</p>",
        "<div><span>one</span><span>two</span></div>",
        "<pre><pre>nested</pre>tail</pre><p>out</p>",
        "<p>Use &lt;pre&gt; &amp;lt; here</p>",
        "<pre><code>\n```python\nprint(&quot;ok&quot;)\n```\n</code></pre>",
        "line1\r\nline2\u00a0nbsp\ttab",
        "",
    ]
    for html in snippets:
        for conv in ("block_only", "all_tags", "no_boundary"):
            m = count_html(html, conv)
            assert m["raw"] == m["code"] + m["outside"] >= m["code"] >= 0
            if m["raw"] > 0:
                assert 0.0 <= m["share"] <= 1.0
            else:
                assert m["share"] is None

    # pre only code-block; inline code stays outside-code
    r = count_html("<p><code>inline</code> and <pre>block</pre></p>", "block_only")
    assert r["code"] == len("block") == 5
    assert r["outside"] == len("inlineand") == 9
    assert r["raw"] == 14 and r["prose"] == 2

    # fence-line removal in BOTH buffers (outside fence info string & code fence)
    r = count_html("<p>x</p>\n```sh\ny</p><pre>```py\nzz\n```</pre>", "block_only")
    assert r["outside"] == len("xy") == 2  # ```sh fence removed; x,y outside
    assert r["code"] == len("zz") == 2

    # br/hr boundaries outside pre; explicit self-closing tags counted as boundaries
    r = count_html("<p>a b</p><br/><p>c d</p><hr><p>e f</p>", "block_only")
    assert r["prose"] == 6 and r["raw"] == 6 and r["code"] == 0

    # nonws_count uses Python whitespace (NBSP counted as whitespace like str.split)
    assert nonws_count("a\u00a0b c") == 3
    # fence removal only when line starts with 3+ backticks/tildes
    assert remove_fence_lines("```py\nx\n```") == "x"
    assert remove_fence_lines("x ``` inline") == "x ``` inline"

    # markdown renderer reset per call: no state leakage between calls
    render = make_markdown_renderer()
    h1 = render("```python\nprint(1)\n```")
    h2 = render("plain `code` and\n\n```\nblock\n```")
    h3 = render("plain `code` and\n\n```\nblock\n```")
    assert h1 == render("```python\nprint(1)\n```")
    assert h2 == h3
    assert "<pre" in h1 and "<pre" in h2
    # second call with a fence has exactly the same structure (reset worked)
    assert "<code>code</code>" in h2

    # markdown fenced rendering simple block counts
    html_md = render("Text `inline` here.\n\n```\na b\n```\n\nAfter.")
    mm = count_html(html_md, "block_only")
    assert mm["code"] == 2  # "ab" inside pre; fence line removed
    assert mm["raw"] == mm["code"] + mm["outside"]


# -----------------------------------------------------------------------------
# T2 synthetic Posts.xml count-rule fixture
# -----------------------------------------------------------------------------
def build_fixture(path: Path) -> None:
    rows = [
        # Q1: epoch CUTOFF-60 -> 2024-04-07T07:42:54Z (Apr 7 before cutoff, Sunday/weekend)
        ("1", "1", CUTOFF - 60, "100", "kubuntu|22.04", "<p>one two</p>"),
        # Q2: epoch DAY_START+3600 -> 2024-04-07T01:00:00Z (Apr 7 before cutoff)
        ("2", "1", DAY_START + 3600, "101", "kubuntu|22.04|kde", "<p>three</p>"),
        # Q3: epoch == CUTOFF exactly
        ("3", "1", CUTOFF, "102", "22.04|plasma", "<p>four</p>"),
        # Q4: epoch CUTOFF+60 -> 2024-04-07T07:44:54Z (apr7 after)
        ("4", "1", CUTOFF + 60, "103", "22.04", "<p>five</p>"),
        # Q5: epoch CUTOFF-86400 -> 2024-04-06T07:43:54Z (Apr 6, before day start, weekend)
        ("5", "1", CUTOFF - 86400, "104", "networking", "<p>six</p>"),
        # Q6: artificial question epoch CUTOFF-3600 -> 2024-04-07T06:43:54Z
        ("1000000001", "1", CUTOFF - 3600, "105", "22.04", "<p>seven</p>"),
        # artificial answer row PostTypeId=2 Id=1000000010 (recorded, not counted as question)
        ("1000000010", "2", CUTOFF - 1800, "106", "22.04", "<p>answer body</p>"),
        # Q7: epoch NEXT_DAY_START+3600 -> 2024-04-08T01:00:00Z
        ("7", "1", NEXT_DAY_START + 3600, "107", "22.04", "<p>eight</p>"),
    ]
    parts = ["<posts>"]
    for rid, pt, epoch, owner, tags, body in rows:
        attrs = {
            "Id": rid, "PostTypeId": pt, "CreationDate": _iso(epoch), "OwnerUserId": owner,
            "Tags": tags, "Body": body,
        }
        attr_s = " ".join(f"{k}={quoteattr(str(v))}" for k, v in attrs.items())
        parts.append(f"  <row {attr_s} />")
    parts.append("</posts>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def test_count_rule_fixture():
    tmp = ROOT / "scratch" / "test_tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    fx = tmp / "Posts_fixture.xml"
    build_fixture(fx)

    res = scan_posts_count_rules(str(fx), cutoff=CUTOFF, day_start=DAY_START, next_day_start=NEXT_DAY_START,
                                 artificial_set=ARTIFICIAL_SET, calibration_ids=CALIBRATION_IDS)
    raw = res["raw_counts"]
    noart = res["noart_counts"]
    expected_raw = {"q_all": 7, "q_lt": 4, "q_le": 5, "q_eq": 1, "q_date_lt": 1, "q_date_le": 6,
                    "q_apr7_before": 3, "q_apr7_after": 2}
    expected_noart = {"q_all": 6, "q_lt": 3, "q_le": 4, "q_eq": 1, "q_date_lt": 1, "q_date_le": 5,
                      "q_apr7_before": 2, "q_apr7_after": 2}
    assert raw == expected_raw, raw
    assert noart == expected_noart, noart
    assert res["meta"]["rows_total"] == 8
    assert res["meta"]["posttype_counts"] == {"1": 7, "2": 1}
    assert res["meta"]["question_rows_total"] == 7
    assert len(res["artificial_rows"]) == 2
    assert sorted(r["Id"] for r in res["artificial_rows"]) == [1000000001, 1000000010]
    art_types = sorted(str(r["PostTypeId"]) for r in res["artificial_rows"])
    assert art_types == ["1", "2"]  # answer row recorded but not counted as question
    # protocol-eligible arrays = q_lt excluding artificial: Q1, Q2, Q5 (all weekend UTC dates)
    arr = res["arrays"]
    assert arr["qids"].tolist() == [1, 2, 5]
    assert arr["ts"].tolist() == [CUTOFF - 60, DAY_START + 3600, CUTOFF - 86400]
    assert arr["is_weekend"].tolist() == [1, 1, 1]
    assert res["meta"]["weekday_count"] == 0 and res["meta"]["weekend_count"] == 3
    assert res["meta"]["tag_format_counts_protocol_eligible"] == {"pipe": 2, "whitespace": 1}

    table = count_rule_table(raw, noart)
    assert len(table) == 8
    by = {r["rule_name"]: r for r in table}
    for r in table:
        assert r["count_all_rows"] == raw[r["rule_name"]]
        assert r["count_excluding_artificial_ids"] == noart[r["rule_name"]]
        assert r["delta_vs_408157"] == r["count_all_rows"] - REPORTED_STRICT_COUNT
        assert r["delta_vs_408150"] == r["count_all_rows"] - EXPECTED_QUESTION_COUNT
        assert r["equals_408150"] == (r["count_all_rows"] == EXPECTED_QUESTION_COUNT)
        assert r["abs_delta_7"] == (abs(r["count_all_rows"] - REPORTED_STRICT_COUNT) == 7)
        assert r["delta_excl_vs_408157"] == r["count_excluding_artificial_ids"] - REPORTED_STRICT_COUNT
        assert r["delta_excl_vs_408150"] == r["count_excluding_artificial_ids"] - EXPECTED_QUESTION_COUNT
    # q_lt row: protocol (excluding-artificial) count is 3 here; raw includes artificial Q6 = 4
    assert by["q_lt"]["count_all_rows"] == 4 and by["q_lt"]["count_excluding_artificial_ids"] == 3
    assert by["q_lt"]["category_excluding_artificial_ids"] == "protocol"
    assert by["q_lt"]["category"] == "protocol_strict_epoch_including_artificial_raw"

    sens = rule_sensitivity(raw, noart, res["artificial_rows"], res["meta"])
    assert sens["protocol_eligible_count"] == 3
    assert sens["strict_raw_count"] == 4
    assert sens["strict_raw_equals_reported_408157"] is False
    assert sens["protocol_count_gate_pass"] is False
    assert sens["any_rule_variant_matches_408150"] is False  # fixture counts nowhere near 408150
    assert sens["any_variant_abs_delta_7"] is False
    assert sens["artificial_rows_in_posts"] == 2
    assert sens["artificial_question_rows_all_types"] == 1
    assert sens["artificial_question_rows_before_cutoff"] == 1
    assert sens["protocol_variant_matches_408150"] is False
    # every listed rule variant appears in exactly the two variant lists or neither
    assert len(sens["matches_408150"]) == 0 and len(sens["abs_delta_7_from_408157"]) == 0
    assert sens["protocol_count_gate_pass"] == (sens["protocol_eligible_count"] == 408150)


# -----------------------------------------------------------------------------
# T3 synthetic calibration/audit logic tests
# -----------------------------------------------------------------------------
def test_split_source_scan_parity():
    """T2b: splitting a Posts fixture into standalone XML parts preserves exact bytes and scan results."""
    import hashlib

    tmp = ROOT / "scratch" / "test_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    base = tmp / "Posts_split_fixture.xml"
    build_fixture(base)
    before_bytes = base.read_bytes()
    before = scan_posts_count_rules(str(base), cutoff=CUTOFF, day_start=DAY_START,
                                    next_day_start=NEXT_DAY_START, artificial_set=ARTIFICIAL_SET,
                                    calibration_ids=CALIBRATION_IDS)
    rec = split_xml_file(base, expected_sha256=hashlib.sha256(before_bytes).hexdigest(), max_bytes=420)
    assert not base.exists() and source_exists(base)
    assert rec["split_ok"] is True and rec["parts_count"] >= 2
    assert rec["source_original_size"] == len(before_bytes)
    assert rec["source_original_sha256"] == hashlib.sha256(before_bytes).hexdigest()
    assert rec["max_part_size_bytes"] <= 420
    assert rec["parts_count"] == len(rec["parts"])
    assert sum(p["row_count"] for p in rec["parts"]) == rec["row_count"]
    assert all(p["size_bytes"] < 100 * 1024 * 1024 for p in rec["parts"])
    sources = resolve_xml_sources(base)
    assert len(sources) == rec["parts_count"]
    assert [str(p.relative_to(ROOT)) for p in sources] == [p["path"] for p in rec["parts"]]

    # Byte-exact reconstruction from the standalone parts: one header, all row regions, one footer.
    header = sources[0].read_bytes()[:rec["header_len"]]
    footer = sources[-1].read_bytes()[-rec["footer_len"]:]
    rebuilt = bytearray(header)
    for idx, part in enumerate(sources):
        raw = part.read_bytes()
        assert raw.startswith(header) and raw.endswith(footer)
        assert hashlib.sha256(raw).hexdigest() == rec["parts"][idx]["sha256"]
        rebuilt.extend(raw[rec["header_len"]: len(raw) - rec["footer_len"]])
    rebuilt.extend(footer)
    assert bytes(rebuilt) == before_bytes

    after = scan_posts_count_rules(str(base), cutoff=CUTOFF, day_start=DAY_START,
                                   next_day_start=NEXT_DAY_START, artificial_set=ARTIFICIAL_SET,
                                   calibration_ids=CALIBRATION_IDS)
    assert after["raw_counts"] == before["raw_counts"]
    assert after["noart_counts"] == before["noart_counts"]
    assert after["artificial_rows"] == before["artificial_rows"]
    assert after["calibration_posts"] == before["calibration_posts"]
    assert after["tag_format_by_calibration"] == before["tag_format_by_calibration"]
    for key in ("qids", "ts", "owner", "is_weekend"):
        assert np.array_equal(after["arrays"][key], before["arrays"][key])
    meta_keys = set(before["meta"]) - {"elapsed_s", "elapsed_compute_s"}
    assert {k: after["meta"][k] for k in meta_keys} == {k: before["meta"][k] for k in meta_keys}


# -----------------------------------------------------------------------------
# T3 synthetic calibration/audit logic tests
# -----------------------------------------------------------------------------
def test_audit_selection_and_lowest_type2():
    # SHA-256('seed:<Id>') ascending ordering and ties by Id
    cand = np.asarray([9, 3, 100, 7, 5, 1], dtype=np.int64)
    sel = select_top_n(cand, seed=AUDIT_SEED, n=4)
    import hashlib
    keyed = sorted(((hashlib.sha256(f"{AUDIT_SEED}:{int(c)}".encode("ascii")).hexdigest(), int(c)) for c in cand.tolist()),
                   key=lambda kv: (kv[0], kv[1]))
    assert sel["audit_ids"] == [c for _, c in keyed[:4]]
    assert sel["audited_count"] == 4 and sel["pool_count"] == 6 and sel["requested_n"] == 4
    assert sel["audit_ids_fingerprint"] == hashlib.sha256("\n".join(str(i) for i in sorted(sel["audit_ids"])).encode("ascii")).hexdigest()
    # pool has 6 > 4, no shortfall; n larger than pool -> shortfall and audited count==pool
    sel_small = select_top_n(cand, seed=AUDIT_SEED, n=200)
    assert sel_small["audited_count"] == 6 and sel_small["pool_shortfall"] == 194

    # lowest-Id type-2 row selection among repeated type2 rows (numeric Id, not lexical)
    rows = [
        {"Id": "30", "PostHistoryTypeId": "2", "Text": "B"},
        {"Id": "9", "PostHistoryTypeId": "2", "Text": "A"},
        {"Id": "100", "PostHistoryTypeId": "2", "Text": "C"},
        {"Id": "5", "PostHistoryTypeId": "5", "Text": "edit"},
    ]
    text, low, n2, type_ids = lowest_type2_text(rows)
    assert low == 9 and text == "A" and n2 == 3 and type_ids == [2, 2, 2, 5]
    assert lowest_type2_text([])[0] is None


def test_tolerance_boundaries():
    def html_for(outside, prose, code):
        # concrete HTML snippets with required outside chars / words / code chars
        return f"<p>{outside}</p><pre>{code}</pre>" if code else f"<p>{outside}</p>"

    cases = [
        # (name, html_body_html, type2_text_as_html, expected_agree, expected reasons subset)
        ("equal", "<p>abcdefghij</p>", "<p>abcdefghij</p>", True, []),
        ("raw_diff_2_pass", "<p>abcdefghij</p>", "<p>abcdefghijkl</p>", True, []),
        ("raw_diff_3_fail", "<p>abcdefghij</p>", "<p>abcdefghijklm</p>", False, ["raw_diff"]),
        ("prose_diff_1_pass", "<p>abcd</p><pre>xy</pre>", "<p>a bcd</p><pre>xy</pre>", True, []),
        ("prose_diff_2_fail", "<p>abcd</p><pre>xy</pre>", "<p>ab c d</p><pre>xy</pre>", False, ["prose_diff"]),
        ("code_diff_2_pass", "<p>abcd</p><pre>xy</pre>", "<p>abcd</p><pre>xyzz</pre>", True, []),
        ("code_diff_3_fail_only_code", "<p>abcd</p><pre>xy</pre>", "<p>ab</p><pre>xyzwq</pre>", False, ["code_diff"]),
    ]
    posts_rec: dict[int, dict] = {}
    history_rows: dict[int, list[dict]] = {}
    for idx, (name, html, md_html, agree, reasons) in enumerate(cases, start=1):
        posts_rec[idx] = {"Body": html, "Id": idx}
        history_rows[idx] = [{"Id": str(idx * 10), "PostHistoryTypeId": "2", "PostId": str(idx), "Text": md_html}]
    # identity renderer: type2 Text already is the desired HTML (tests tolerance logic independent of Markdown)
    comp = compare_audit_ids(list(range(1, len(cases) + 1)), posts_rec, history_rows, renderer=lambda t: t,
                            convention="block_only", seed=AUDIT_SEED)
    for idx, (name, html, md_html, agree, reasons) in enumerate(cases, start=1):
        row = comp["rows"][idx - 1]
        assert row["agree"] is agree, (name, row)
        got_reasons = [r for r in row["mismatch_reason"].split(";") if r]
        assert got_reasons == reasons, (name, got_reasons)
    assert comp["audited_count"] == len(cases)
    assert comp["agree_count"] == sum(1 for _, _, _, a, _ in cases if a)
    assert comp["gate_passed"] is False  # audited_count != 200 (production gate uses AUDIT_N=200)

    # missing posts row / missing type2 text reasons
    posts_rec2 = {1: {"Body": "<p>abc</p>", "Id": 1}}
    hist2 = {1: [], 2: [{"Id": "20", "PostHistoryTypeId": "2", "Text": "<p>abc</p>"}]}
    comp2 = compare_audit_ids([1, 2], posts_rec2, hist2, renderer=lambda t: t, seed=AUDIT_SEED)
    r0 = comp2["rows"][0]["mismatch_reason"].split(";")
    r1 = comp2["rows"][1]["mismatch_reason"].split(";")
    assert r0[0] == "type2_text_missing" and "posts_row_missing" not in r0
    assert r1[0] == "posts_row_missing" and "type2_text_missing" not in r1
    assert comp2["audited_count"] == 2 and comp2["agree_count"] == 0


def make_posts_rec(body_html: str, qid: int) -> dict:
    return {
        "Id": qid, "PostTypeId": "1", "attrs": {"Id": str(qid), "PostTypeId": "1"},
        "CreationDate": "2024-04-06T10:00:00Z", "epoch": 1712426400, "UTC_date": "2024-04-06",
        "is_weekend": True, "OwnerUserId": 217641, "OwnerUserId_raw": "217641",
        "Tags_raw": "22.04|internet|kubuntu|network-manager|networking",
        "tags": ["22.04", "internet", "kubuntu", "network-manager", "networking"], "tag_format": "pipe",
        "Body_html": body_html, "body_length": len(body_html),
    }


def test_route_choice_and_history_summary():
    render = make_markdown_renderer()
    ident = lambda t: t  # isolation for route choice test? use real renderer for correctness check
    body_html = "<p>body text here</p>"

    # only type-2 revision -> Posts.Body HTML route
    hist_only2 = [{"Id": "300", "PostHistoryTypeId": "2", "PostId": "1509701", "Text": "rendered **md** text"}]
    rec = make_posts_rec(body_html, 1509701)
    ev = evaluate_calibration_question(1509701, rec, hist_only2, render)
    assert ev["observed"]["as_posted_route"] == "posts_body_html"
    assert ev["observed"]["as_posted_measures"] == count_html(body_html, "block_only")
    hs = _history_summary(hist_only2)
    assert hs["only_type2_body_revision"] is True and hs["has_type5"] is False and hs["has_type8"] is False

    # type 5 edit body -> rendered lowest-Id type-2 Markdown route
    hist_edit = hist_only2 + [{"Id": "400", "PostHistoryTypeId": "5", "PostId": "1509701", "Text": "edited body"}]
    ev5 = evaluate_calibration_question(1509701, rec, hist_edit, render)
    assert ev5["observed"]["as_posted_route"] == "rendered_type2_markdown"
    expected_rendered = count_html(render("rendered **md** text"), "block_only")
    assert ev5["observed"]["as_posted_measures"] == expected_rendered
    hs5 = _history_summary(hist_edit)
    assert hs5["has_type5"] is True and hs5["only_type2_body_revision"] is False

    # type 8 rollback body -> rendered route
    hist_roll = hist_only2 + [{"Id": "401", "PostHistoryTypeId": "8", "PostId": "1509701", "Text": "rollback"}]
    ev8 = evaluate_calibration_question(1509701, rec, hist_roll, render)
    assert ev8["observed"]["as_posted_route"] == "rendered_type2_markdown"
    assert ev8["route_selected_by_protocol"] is True
    assert _history_summary(hist_roll)["has_type8"] is True

    # no type2 -> fallback Posts.Body HTML flagged
    hist_no2 = [{"Id": "400", "PostHistoryTypeId": "5", "PostId": "1509701", "Text": "edited"}]
    ev0 = evaluate_calibration_question(1509701, rec, hist_no2, render)
    assert ev0["observed"]["as_posted_route"] == "fallback_posts_body_html_no_type2"
    assert ev0["route_selected_by_protocol"] is True
    assert _history_summary(hist_no2)["only_type2_body_revision"] is False

    # repeated type2 rows: lowest Id text is rendered
    hist_rep = [{"Id": "20", "PostHistoryTypeId": "2", "Text": "second text"},
                {"Id": "10", "PostHistoryTypeId": "2", "Text": "first text"},
                {"Id": "5", "PostHistoryTypeId": "5", "Text": "edit"}]
    evr = evaluate_calibration_question(1509701, rec, hist_rep, render)
    assert evr["observed"]["as_posted_route"] == "rendered_type2_markdown"
    assert evr["observed"]["as_posted_measures"] == count_html(render("first text"), "block_only")
    assert _history_summary(hist_rep)["type2_row_count"] == 2 and _history_summary(hist_rep)["type2_lowest_id"] == 10
    assert evr["observed"]["history"]["n_type24_rows"] == 0

    # missing posts row still yields checks false and route fallback flagged
    ev_missing = evaluate_calibration_question(1509701, None, hist_only2, render)
    assert ev_missing["observed"]["present_in_posts"] is False
    assert ev_missing["checks"]["present_in_posts"] is False
    assert ev_missing["question_exact"] is False


def test_candidate_masks_and_gates():
    qids = np.arange(1, 9, dtype=np.int64)
    # has2: ids 1..8; has5 on id 8; has8 on id 7; has24 on id 6; n_type2=2 on id 5
    has2 = np.ones(8, dtype=bool)
    has5 = np.array([0, 0, 0, 0, 0, 0, 0, 1], dtype=bool)
    has8 = np.array([0, 0, 0, 0, 0, 0, 1, 0], dtype=bool)
    has24 = np.array([0, 0, 0, 0, 0, 1, 0, 0], dtype=bool)
    n2 = np.array([1, 1, 1, 1, 2, 1, 1, 1], dtype=np.int64)
    info = build_candidate_masks(qids, has2, has5, has8, has24, n2, type24_policy_active=False)
    # primary = has2 & ~5 & ~8 = ids 1..6 (id6 has24 kept because policy inactive)
    assert info["pool_counts"] == {"primary": 6, "route_consistent_single": 6, "strict_type2_only": 5}
    assert info["ids"]["primary"].tolist() == [1, 2, 3, 4, 5, 6]
    assert info["ids"]["strict_type2_only"].tolist() == [1, 2, 3, 4, 6]
    info2 = build_candidate_masks(qids, has2, has5, has8, has24, n2, type24_policy_active=True)
    assert info2["pool_counts"] == {"primary": 6, "route_consistent_single": 5, "strict_type2_only": 5}
    assert info2["ids"]["route_consistent_single"].tolist() == [1, 2, 3, 4, 5]
    assert info["overlap"]["primary_vs_route_consistent_single_extra_excluded"] == 0
    assert info["overlap"]["primary_vs_strict_type2_only_extra_excluded"] == 1

    # assemble_gates outcome paths
    prov_checks = {"metadata_retrieved": True}
    sens_no = {"any_nonprotocol_rule_variant_matches_408150": False}
    sens_yes = {"any_nonprotocol_rule_variant_matches_408150": True}
    g1 = assemble_gates(False, prov_checks, True, [], True, 200, 195, 408150, 408157, sens_yes)
    assert g1["outcome"] == "provenance_failure_cannot_tell" and g1["formal_protocol_verdict"] == "cannot_tell"
    g2 = assemble_gates(True, prov_checks, False, [1509657], True, 200, 195, 408150, 408157, sens_no)
    assert g2["outcome"] == "measurement_route_failure_cannot_tell" and g2["gate_failures"] == ["calibration_exact"]
    g3 = assemble_gates(True, prov_checks, True, [], False, 200, 180, 408150, 408157, sens_no)
    assert g3["outcome"] == "measurement_route_failure_cannot_tell" and g3["gate_failures"] == ["parser_audit_gate"]
    g4 = assemble_gates(True, prov_checks, True, [], True, 200, 195, 408150, 408157, sens_no)
    assert g4["outcome"] == "measurement_route_pass_protocol_count_gate_pass" and g4["protocol_conjunction"] is True
    assert g4["formal_protocol_verdict"] == "cannot_tell" and "contrast_not_run" in g4["verdict_basis"]
    g5 = assemble_gates(True, prov_checks, True, [], True, 200, 195, 408157, 408157, sens_no)
    assert g5["outcome"] == "measurement_route_pass_protocol_count_gate_fail_count_408157_unexplained"
    assert g5["protocol_count_gate_pass"] is False and g5["protocol_conjunction"] is False
    g6 = assemble_gates(True, prov_checks, True, [], True, 200, 195, 408157, 408157, sens_yes)
    assert g6["outcome"] == "measurement_route_pass_protocol_count_gate_fail_nonprotocol_rule_variant_matches_408150"
    g7 = assemble_gates(True, prov_checks, True, [], True, 200, 195, 408155, 408157, sens_no)
    assert g7["outcome"] == "measurement_route_pass_protocol_count_gate_fail_actual_count_deviation"
    assert g7["protocol_eligible_count"] == 408155


def main():
    test_measures()
    test_count_rule_fixture()
    test_split_source_scan_parity()
    test_audit_selection_and_lowest_type2()
    test_tolerance_boundaries()
    test_route_choice_and_history_summary()
    test_candidate_masks_and_gates()
    print("ALL UNIT TESTS PASSED")


if __name__ == "__main__":
    main()
