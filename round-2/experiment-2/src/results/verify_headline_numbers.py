#!/usr/bin/env python3
"""Independent re-derivation of the experiment's headline numbers.

This audit deliberately does NOT import the method modules and does NOT read
the aggregated metadata fields of full_method_out.json. It reads the raw result
tables directly (question_measures.parquet, strata_summary.csv,
parser_audit.csv, permutation_null_statistics.npz), plus the pinned local
archive/XML when present, and recomputes counts, medians, tails, gate inputs,
fingerprint and a shuffled-label placebo through a separate pandas/numpy path.
Run from the repository root: ``uv run python results/verify_headline_numbers.py``.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
EXPECTED_QUESTION_COUNT = 408150
MIN_STRATA = 300
TAIL_THRESHOLD = 0.025
CODE_SHARE_THRESHOLD = -0.02
SEED = 20261229
DRAWS = 10000


def _sha256(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _hash_pair(path: Path):
    h1, h5 = hashlib.sha1(), hashlib.md5()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            h1.update(block)
            h5.update(block)
    return h1.hexdigest(), h5.hexdigest()


def raw_archive_and_xml_checks(out: dict) -> None:
    archive = ROOT / "scratch" / "download" / "askubuntu.com.7z"
    if archive.is_file():
        size = archive.stat().st_size
        sha1, md5 = _hash_pair(archive)
        out["archive_local_check"] = {
            "exists": True, "bytes": size,
            "sha1": sha1, "md5": md5,
            "expected_bytes": 1071610861,
            "expected_sha1": "15102a3bfa4578cd67ed34df8952ed5064184c7a",
            "expected_md5": "eb73b916968b8580e10f208941991eb3",
            "bytes_match": size == 1071610861,
            "sha1_match": sha1 == "15102a3bfa4578cd67ed34df8952ed5064184c7a",
            "md5_match": md5 == "eb73b916968b8580e10f208941991eb3",
        }
    else:
        out["archive_local_check"] = {"exists": False, "note": "archive under scratch absent; checks skipped"}

    posts = ROOT / "scratch" / "extracted" / "Posts.xml"
    ph = ROOT / "scratch" / "extracted" / "PostHistory.xml"
    out["extracted_members"] = {
        name: ({"exists": True, "bytes": p.stat().st_size} if p.is_file() else {"exists": False})
        for name, p in (("Posts.xml", posts), ("PostHistory.xml", ph))
    }
    if not posts.is_file():
        return

    # One Posts.xml row per line here; scan question rows without ElementTree.
    pt_re = re.compile(rb'\bPostTypeId="1"')
    id_re = re.compile(rb'\bId="(\d+)"')
    cd_re = re.compile(rb'\bCreationDate="([^"]+)"')
    tags_re = re.compile(rb'\bTags="([^"]*)"')
    n_q = n_before = n_pipe = n_angle = n_empty = n_owner_missing = 0
    max_qid = 0
    min_cd = None
    max_cd = None
    missing_tags_attr = 0
    with posts.open("rb") as fh:
        for line in fh:
            if not pt_re.search(line):
                continue
            n_q += 1
            m_id = id_re.search(line)
            if m_id:
                max_qid = max(max_qid, int(m_id.group(1)))
            m_cd = cd_re.search(line)
            if m_cd:
                cd = m_cd.group(1)
                if cd < b"2024-04-07T07:43:54":
                    n_before += 1
                if min_cd is None or cd < min_cd:
                    min_cd = cd
                if max_cd is None or cd > max_cd:
                    max_cd = cd
            m_tags = tags_re.search(line)
            if not m_tags:
                missing_tags_attr += 1
                n_empty += 1
            else:
                tags = m_tags.group(1)
                if len(tags) == 0:
                    n_empty += 1
                elif tags.startswith(b"|") or b"|" in tags:
                    n_pipe += 1
                elif b"<" in tags and b">" in tags:
                    n_angle += 1
            if b'OwnerUserId="' not in line:
                n_owner_missing += 1
    out["raw_posts_xml_scan"] = {
        "question_rows_posttype1": n_q,
        "question_rows_before_snapshot_date": n_before,
        "filtered_out_by_snapshot": n_q - n_before,
        "max_qid": max_qid,
        "min_creation_date": min_cd.decode() + "Z" if min_cd else None,
        "max_creation_date": max_cd.decode() + "Z" if max_cd else None,
        "tags_pipe_rows": n_pipe,
        "tags_angle_rows": n_angle,
        "tags_empty_rows": n_empty,
        "tags_attr_missing_rows": missing_tags_attr,
        "owner_missing_question_rows": n_owner_missing,
    }


def question_table_checks(out: dict) -> dict:
    q = pd.read_parquet(RES / "question_measures.parquet")
    n = len(q)
    owner_missing = int(q["owner_id"].isna().sum())
    raw_zero = int((q["raw_chars"] == 0).sum())
    positive_share = int((q["code_share"] > 0).sum())  # NaN > 0 is False
    zero_code_fraction = float((q["code_chars"] == 0).mean())
    invariants = (
        bool((q["raw_chars"] == q["code_chars"] + q["outside_chars"]).all())
        and bool((q["code_chars"] >= 0).all())
        and bool((q["code_chars"] <= q["raw_chars"]).all())
        and bool(np.isfinite(q.loc[q["raw_chars"] > 0, "code_share"]).all())
        and bool(((q.loc[q["raw_chars"] > 0, "code_share"] >= 0) &
                  (q.loc[q["raw_chars"] > 0, "code_share"] <= 1)).all())
        and bool(q.loc[q["raw_chars"] == 0, "code_share"].isna().all())
    )
    routes = {str(k): int(v) for k, v in q["body_route"].value_counts().items()}
    tags_lists = [json.loads(s) for s in q["tags_json"]]
    memberships = sum(len(t) for t in tags_lists)
    distinct_tags = len({t for lst in tags_lists for t in lst})
    eligible = q["owner_id"].notna() & (q["raw_chars"] > 0)
    elig = q[eligible]
    elig_tags_lists = [json.loads(s) for s in elig["tags_json"]]
    elig_owners = elig["owner_id"].astype("int64").tolist()
    elig_memberships = sum(len(tl) for tl in elig_tags_lists)
    elig_owner_tag_keys = len({(o, t) for o, tl in zip(elig_owners, elig_tags_lists) for t in tl})
    qids_sorted = np.sort(q["qid"].to_numpy(dtype=np.int64))
    fingerprint = hashlib.sha256("\n".join(str(int(x)) for x in qids_sorted.tolist()).encode("utf-8")).hexdigest()
    creation_min = pd.to_datetime(int(q["creation_epoch_us"].min()), unit="us", utc=True).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    creation_max = pd.to_datetime(int(q["creation_epoch_us"].max()), unit="us", utc=True).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    result = {
        "rows": n, "qid_min": int(qids_sorted[0]), "qid_max": int(qids_sorted[-1]),
        "creation_min_utc": creation_min, "creation_max_utc": creation_max,
        "owner_missing_rows": owner_missing, "raw_zero_rows": raw_zero,
        "eligible_owner_present_raw_gt0_rows": int(eligible.sum()),
        "eligible_tag_memberships": int(elig_memberships),
        "eligible_distinct_owner_tag_keys": int(elig_owner_tag_keys),
        "tag_memberships_all_rows": int(memberships), "distinct_tags_all_rows": int(distinct_tags),
        "code_chars_zero_fraction": zero_code_fraction,
        "positive_code_share_rows": positive_share,
        "body_route_counts": routes,
        "fallback_flag_rows": int(q["fallback_flag"].sum()),
        "measure_error_rows": int(q["measure_error"].sum()),
        "single_body_revision_rows": int(q["single_body_revision"].sum()),
        "measure_invariants_ok": invariants,
        "sample_fingerprint": fingerprint,
        "calibration_qids_present": {
            str(qid): bool((q["qid"] == qid).any()) for qid in (1509657, 1509701)
        },
    }
    out["question_table_recomputed"] = result
    return q


def parser_audit_checks(out: dict) -> dict:
    a = pd.read_csv(RES / "parser_audit.csv")
    audited = len(a)
    agree = int(a["agree"].sum())
    errors = int(a["error"].notna().sum()) if "error" in a else 0
    # Independent tolerance recheck from the two route columns.
    tol_ok = (
        (a["route_b_code"] - a["route_a_code"]).abs() <= 2
    ) & ((a["route_b_raw"] - a["route_a_raw"]).abs() <= 2) & ((a["route_b_prose"] - a["route_a_prose"]).abs() <= 1)
    recomputed_agree = int(tol_ok.sum())
    result = {
        "audited_rows": audited, "agree_rows": agree, "disagree_rows": audited - agree,
        "errors": errors, "agree_recomputed_from_tolerances": recomputed_agree,
        "audit_pass": recomputed_agree >= 190,
    }
    out["parser_audit_recomputed"] = result
    return result


def strata_checks(out: dict) -> dict:
    s = pd.read_csv(RES / "strata_summary.csv")
    is_true = s["close_qualifies"].astype(str).str.lower().isin(["true", "1"])
    topic = s["tag_class"] == "topic"
    meta = s["tag_class"] == "metadata"
    topic_rows = s[topic]
    meta_rows = s[meta]
    close_rows = topic_rows[is_true.loc[topic_rows.index]]

    def med(values):
        return float(np.median(np.asarray(values, dtype=float)))

    obs_all = med(topic_rows["paired_diff_share"])
    obs_close = med(close_rows["close_paired_diff_share"])
    obs_meta = med(meta_rows["paired_diff_share"])
    nonzero_all = int((s["paired_diff_share"].to_numpy(dtype=float) != 0.0).sum())
    nonzero_topic = int((topic_rows["paired_diff_share"].to_numpy(dtype=float) != 0.0).sum())
    nonzero_meta = int((meta_rows["paired_diff_share"].to_numpy(dtype=float) != 0.0).sum())
    required = s.set_index(["owner", "tag"])
    req = {}
    for key in ("217641|22.04", "217641|kubuntu"):
        owner_s, tag_s = key.split("|")
        row = required.loc[(int(owner_s), tag_s)]
        req[key] = {
            "exists": True, "tag_class": row["tag_class"], "n_total": int(row["n_total"]),
            "n_weekday": int(row["n_weekday"]), "n_weekend": int(row["n_weekend"]),
            "paired_diff_share": float(row["paired_diff_share"]),
        }
    meta_sorted = meta_rows.sort_values(["owner", "tag"], kind="mergesort").reset_index(drop=True)
    meta_idx = {}
    for key in ("217641|22.04", "217641|kubuntu"):
        owner_s, tag_s = key.split("|")
        hit = meta_sorted[(meta_sorted["owner"] == int(owner_s)) & (meta_sorted["tag"] == tag_s)]
        meta_idx[key] = int(hit.index[0]) if len(hit) else None
    result = {
        "rows": len(s),
        "topic_strata": int(topic.sum()), "metadata_strata": int(meta.sum()),
        "close_topic_strata": int(is_true.loc[topic_rows.index].sum()),
        "total_qualified": len(s),
        "qualified_strata_rows": int(len(s)),
        "distinct_owners_topic": int(topic_rows["owner"].nunique()),
        "distinct_tags_topic": int(topic_rows["tag"].nunique()),
        "distinct_owners_close_topic": int(close_rows["owner"].nunique()),
        "distinct_tags_close_topic": int(close_rows["tag"].nunique()),
        "distinct_owners_metadata": int(meta_rows["owner"].nunique()),
        "distinct_tags_metadata": int(meta_rows["tag"].nunique()),
        "distinct_owners_all": int(s["owner"].nunique()),
        "distinct_tags_all": int(s["tag"].nunique()),
        "observed_all_topic": obs_all, "observed_close_topic": obs_close,
        "observed_metadata": obs_meta,
        "nonzero_paired_diff_strata": nonzero_all,
        "nonzero_paired_diff_topic": nonzero_topic,
        "nonzero_paired_diff_metadata": nonzero_meta,
        "required_checked_pair_strata": req,
        "required_metadata_sorted_indices": meta_idx,
    }
    out["strata_recomputed"] = result
    return result


def null_summary_checks(out: dict, obs_by_set: dict) -> dict:
    z = np.load(RES / "permutation_null_statistics.npz")
    result = {}
    for set_name in ("all_topic", "close_topic", "metadata"):
        arr = np.asarray(z[f"null_{set_name}"], dtype=float)
        obs = float(obs_by_set[set_name])
        result[set_name] = {
            "draws": int(arr.shape[0]),
            "finite_all": bool(np.isfinite(arr).all()),
            "null_median": float(np.median(arr)),
            "null_mean": float(arr.mean()),
            "null_min": float(arr.min()), "null_max": float(arr.max()),
            "null_p025": float(np.percentile(arr, 2.5)),
            "null_p975": float(np.percentile(arr, 97.5)),
            "null_interval_half_width": float((np.percentile(arr, 97.5) - np.percentile(arr, 2.5)) / 2.0),
            "observed_from_strata_table": obs,
            "tail_low_count_le_observed": int((arr <= obs).sum()),
            "tail_low_fraction": float((arr <= obs).mean()),
            "tail_high_count_ge_observed": int((arr >= obs).sum()),
            "tail_high_fraction": float((arr >= obs).mean()),
            "stored_n_strata": int(z[{"all_topic": "n_topic_strata", "close_topic": "n_close_topic_strata", "metadata": "n_metadata_strata"}[set_name]][0]),
        }
    out["null_summaries_recomputed"] = result
    return result


def verdict_and_gate_recomputation(out: dict, qres: dict, audit: dict, strata: dict, null: dict) -> dict:
    # Gate inputs rebuilt from raw tables only.
    calibration_pass = bool(all(qres["calibration_qids_present"].values()))  # absent => false
    parser_audit_pass = bool(audit["audit_pass"])
    count_match = qres["rows"] == EXPECTED_QUESTION_COUNT
    gates_ok = calibration_pass and parser_audit_pass and count_match
    n_topic = strata["topic_strata"]
    n_close = strata["close_topic_strata"]
    tail_low_all = null["all_topic"]["tail_low_fraction"]
    tail_low_close = null["close_topic"]["tail_low_fraction"]
    tail_high_all = null["all_topic"]["tail_high_fraction"]
    tail_high_close = null["close_topic"]["tail_high_fraction"]
    obs_all = strata["observed_all_topic"]
    obs_close = strata["observed_close_topic"]
    low_tail_rule_ok = tail_low_all < TAIL_THRESHOLD and tail_low_close < TAIL_THRESHOLD
    magnitude_rule_ok = obs_all <= CODE_SHARE_THRESHOLD and obs_close <= CODE_SHARE_THRESHOLD
    opposite_sign_rule_ok = (obs_all >= -CODE_SHARE_THRESHOLD and obs_close >= -CODE_SHARE_THRESHOLD
                             and tail_high_all < TAIL_THRESHOLD and tail_high_close < TAIL_THRESHOLD)
    if not gates_ok:
        verdict = "cannot_tell"
        reason = "gates failed in independent recomputation"
    elif n_topic < MIN_STRATA or n_close < MIN_STRATA:
        verdict = "cannot_tell"; reason = "strata count below minimum"
    elif low_tail_rule_ok and magnitude_rule_ok:
        verdict = "supports_beyond_random_labels"; reason = "tail_low and magnitude rules passed"
    elif opposite_sign_rule_ok:
        verdict = "against_opposite_sign"; reason = "opposite-sign rule passed"
    else:
        verdict = "no_difference"; reason = "tail/magnitude rules failed"
    result = {
        "calibration_pass": calibration_pass,
        "parser_audit_pass": parser_audit_pass,
        "question_count_match": count_match,
        "gates_ok": gates_ok,
        "n_topic_ge_min": n_topic >= MIN_STRATA,
        "n_close_ge_min": n_close >= MIN_STRATA,
        "low_tail_rule_ok": bool(low_tail_rule_ok),
        "magnitude_rule_ok": bool(magnitude_rule_ok),
        "opposite_sign_rule_ok": bool(opposite_sign_rule_ok),
        "observed_inside_null_interval": {
            name: bool(null[name]["null_p025"] <= strata["observed_" + name] <= null[name]["null_p975"])
            for name in ("all_topic", "close_topic", "metadata")
        },
        "verdict": verdict, "verdict_reason": reason,
    }
    out["independent_verdict_recomputation"] = result
    return result


def placebo_shuffle_check(out: dict, q: pd.DataFrame, strata: dict, null: dict) -> dict:
    """Shuffle weekday/weekend labels inside each qualified topic stratum,
    preserving n and weekday count k, with an independent seed; apply the same
    all-topic support rule. A working test would not support on shuffled labels."""
    s = pd.read_csv(RES / "strata_summary.csv")
    topic = s[s["tag_class"] == "topic"].copy()
    topic_keys = {f"{int(o)}|{t}" for o, t in zip(topic["owner"], topic["tag"])}
    elig = q[q["owner_id"].notna() & (q["raw_chars"] > 0)].copy()
    tags_lists = [json.loads(x) for x in elig["tags_json"]]
    elig["_tags"] = tags_lists
    elig["_owner_int"] = elig["owner_id"].astype("int64")
    exp = elig.explode("_tags").reset_index(drop=True)
    exp["_key"] = exp["_owner_int"].astype(str) + "|" + exp["_tags"].astype(str)
    exp = exp[exp["_key"].isin(topic_keys)].reset_index(drop=True)
    shares = exp["code_share"].to_numpy(dtype=float)
    is_week = exp["is_weekend"].to_numpy(dtype=bool)
    rng = np.random.default_rng(314159)
    diffs = []
    group_index = exp.groupby("_key", sort=True).indices
    for key in sorted(group_index):
        idx = np.asarray(group_index[key], dtype=np.int64)
        k_weekday = int((~is_week[idx]).sum())
        n = len(idx)
        weekday_mask = np.zeros(n, dtype=bool)
        weekday_mask[rng.choice(n, size=k_weekday, replace=False)] = True
        vals = shares[idx]
        wd = float(np.median(vals[weekday_mask]))
        we = float(np.median(vals[~weekday_mask]))
        diffs.append(we - wd)
    obs_placebo = float(np.median(np.asarray(diffs, dtype=float)))
    arr = np.asarray(np.load(RES / "permutation_null_statistics.npz")["null_all_topic"], dtype=float)
    tail_low = float((arr <= obs_placebo).mean())
    would_support = bool(tail_low < TAIL_THRESHOLD and obs_placebo <= CODE_SHARE_THRESHOLD)
    result = {
        "topic_strata_used": len(topic_keys),
        "expanded_eligible_topic_question_tag_rows": len(exp),
        "label_shuffle_seed": 314159,
        "placebo_all_topic_observed": obs_placebo,
        "null_all_topic_tail_low_fraction": tail_low,
        "would_support_under_low_tail_and_magnitude_rule": would_support,
        "fails_support_rule": not would_support,
    }
    out["shuffled_label_placebo_check"] = result
    return result


def log_runtime_check(out: dict) -> None:
    log = ROOT / "logs" / "full_run.stdout.log"
    found = None
    if log.is_file():
        for line in log.read_text(errors="ignore").splitlines():
            if "method complete verdict=" in line:
                found = line.strip()
                m = re.search(r"elapsed=([0-9.]+)s peak_rss=([0-9.]+)GB", line)
                if m:
                    out["runtime_from_log"] = {"elapsed_seconds": float(m.group(1)), "peak_rss_gb": float(m.group(2)),
                                               "line": found}
    if not found:
        out["runtime_from_log"] = {"available": False}


def main() -> None:
    out = {"audit_script": "results/verify_headline_numbers.py",
           "reads_raw_results_only_for_numbers": True,
           "note": "Does not read aggregated metadata fields of full_method_out.json."}
    raw_archive_and_xml_checks(out)
    q = question_table_checks(out)
    audit = parser_audit_checks(out)
    strata = strata_checks(out)
    obs_by_set = {"all_topic": strata["observed_all_topic"], "close_topic": strata["observed_close_topic"], "metadata": strata["observed_metadata"]}
    null = null_summary_checks(out, obs_by_set)
    verdict_and_gate_recomputation(out, out["question_table_recomputed"], audit, strata, null)
    placebo_shuffle_check(out, q, strata, null)
    log_runtime_check(out)
    output_path = RES / "independent_headline_check.json"
    output_path.write_text(json.dumps(out, indent=2, ensure_ascii=False, allow_nan=False))
    print(json.dumps({k: out[k] for k in (
        "question_table_recomputed", "parser_audit_recomputed", "strata_recomputed",
        "null_summaries_recomputed", "independent_verdict_recomputation",
        "shuffled_label_placebo_check", "runtime_from_log")}, indent=2, ensure_ascii=False)[:12000])
    print("saved", output_path.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
