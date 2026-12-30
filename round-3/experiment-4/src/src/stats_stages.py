#!/usr/bin/env python3
"""Pooled bootstrap, strata construction, account-cluster bootstrap, diagnostics.

Adapted from the pinned-slice dependency stats_stages.py; every cache key now includes the
analysed slice item and archive SHA-1. Bootstrap formulas are unchanged:
  * pooled: fresh np.random.default_rng(SEED) per measure stream, weekday then weekend
    independent resampling, 10,000 draws, np.percentile(..., method='linear');
  * paired: one vote per (OwnerUserId, tag) stratum at the point statistic; each draw resamples
    OwnerUserId clusters with replacement and takes the weighted median of stratum diffs;
  * fresh default_rng(SEED) per (set, measure) stream.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from loguru import logger

from analysis import (
    MEASURES, build_strata, balance_diagnostics, paired_cluster_bootstrap, paired_set_summary,
    pooled_measure_stats, pooled_quartile_diffs, strata_diff_quartiles,
)
from config import CALIB_OWNER, CLOSE_WINDOW, DRAWS, SEED, THRESH_CHARS, THRESH_PROSE, THRESH_SHARE, tag_is_metadata
from pipeline import jsonable, read_json, settings_hash, write_json
from audit import write_csv_rows


def pooled_settings_hash(convention: str, draws: int, seed: int, slice_item: str, archive_sha1: str) -> str:
    return settings_hash({
        "stage": "pooled",
        "slice_item": slice_item,
        "archive_sha1": archive_sha1,
        "convention": convention,
        "draws": draws,
        "seed": seed,
        "cutoff": 1712475834,
        "thresholds": {"chars": THRESH_CHARS, "share": THRESH_SHARE},
        "numpy": np.__version__,
    })


def make_day_arrays(data: dict) -> dict:
    """Weekday/weekend value arrays per measure; share excludes raw-zero questions."""
    wk = data["is_weekend"].astype(bool)
    pos = data["raw"] > 0
    vals = {"raw": data["raw"], "code": data["code"], "outside": data["outside"], "prose": data["prose"]}
    out = {}
    for m in ("raw", "code", "outside", "prose"):
        a = vals[m]
        out[m] = {"weekday": a[~wk], "weekend": a[wk]}
    sh = data["share"]
    out["share"] = {"weekday": sh[pos & ~wk], "weekend": sh[pos & wk]}
    return out


def _pooled_worker(args: tuple[str, np.ndarray, np.ndarray, int, int]) -> dict:
    """Spawn-safe worker: one pooled measure bootstrap stream with a fresh seeded generator."""
    import os
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    measure, we_vals, wd_vals, draws, seed = args
    return pooled_measure_stats(we_vals, wd_vals, measure, draws=draws, seed=seed)


def run_pooled(root: Path, data: dict, convention: str, slice_item: str, archive_sha1: str,
               draws: int = DRAWS, seed: int = SEED, *, force: bool = False, workers: int = 2) -> dict:
    """Compute pooled medians/quartiles and 10,000-draw interval stats for all five measures."""
    results = root / "results"
    ckpt_dir = root / "checkpoints" / "analysis"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    final_path = results / "pooled.json"
    partial_path = ckpt_dir / "pooled_partial.json"
    key = pooled_settings_hash(convention, draws, seed, slice_item, archive_sha1)

    if not force and final_path.exists():
        cached = read_json(final_path)
        if cached.get("cache_key") == key and cached.get("convention") == convention and cached.get("slice_item") == slice_item:
            if all(m in cached.get("measures", {}) for m in MEASURES):
                logger.info("Loaded cached pooled results {}", final_path)
                return cached

    day = make_day_arrays(data)
    wk = data["is_weekend"].astype(bool)
    raw_zero = int((data["raw"] == 0).sum())
    done: dict[str, dict] = {}
    if not force and partial_path.exists():
        try:
            cached_part = read_json(partial_path)
            if cached_part.get("cache_key") == key and cached_part.get("convention") == convention:
                done = cached_part.get("measures", {})
                logger.info("Resuming pooled partial: completed {}", sorted(done.keys()))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Ignoring unreadable pooled partial checkpoint: {}", exc)
            done = {}

    pending = [m for m in MEASURES if m not in done]
    logger.info("Pooled bootstrap: draws={} seed={} pending_measures={} (weekday={} weekend={} raw_zero={})",
                draws, seed, pending, int((~wk).sum()), int(wk.sum()), raw_zero)

    def save_partial() -> None:
        write_json(partial_path, {"cache_key": key, "convention": convention, "slice_item": slice_item,
                                  "meta": {"draws": draws, "seed": seed}, "measures": done})

    t0 = time.time()
    used_parallel = False
    if pending:
        try:
            import multiprocessing as mp
            from concurrent.futures import ProcessPoolExecutor, as_completed
            tasks = [(m, day[m]["weekend"], day[m]["weekday"], draws, seed) for m in pending]
            with ProcessPoolExecutor(max_workers=min(workers, len(tasks)), mp_context=mp.get_context("spawn")) as pool:
                fut_to_m = {pool.submit(_pooled_worker, t): t[0] for t in tasks}
                for fut in as_completed(fut_to_m):
                    m = fut_to_m[fut]
                    st = fut.result()
                    done[m] = st
                    logger.info("Pooled measure finished: {} diff={:.4f} CI=[{:.4f},{:.4f}] half={:.4f} elapsed={:.1f}s",
                                m, st["diff"], st["ci_lo"], st["ci_hi"], st["half_width"], time.time() - t0)
                    save_partial()
            used_parallel = True
        except Exception as exc:  # noqa: BLE001
            logger.warning("Parallel pooled bootstrap failed ({}); computing remaining measures sequentially", exc)
            used_parallel = False
            for m in pending:
                if m in done:
                    continue
                st = pooled_measure_stats(day[m]["weekend"], day[m]["weekday"], m, draws=draws, seed=seed)
                done[m] = st
                logger.info("Pooled measure finished (sequential): {} diff={:.4f} CI=[{:.4f},{:.4f}] half={:.4f}",
                            m, st["diff"], st["ci_lo"], st["ci_hi"], st["half_width"])
                save_partial()
    else:
        used_parallel = False

    quartile = {}
    for m in MEASURES:
        quartile[m] = pooled_quartile_diffs(day[m]["weekend"], day[m]["weekday"], (25, 75, 90))

    measures_out = {m: done[m] for m in MEASURES}
    out = {
        "cache_key": key,
        "convention": convention,
        "slice_item": slice_item,
        "archive_sha1": archive_sha1,
        "meta": {
            "draws": draws,
            "seed": seed,
            "measure_order": list(MEASURES),
            "weekday_count_all": int((~wk).sum()),
            "weekend_count_all": int(wk.sum()),
            "raw_zero_count": raw_zero,
            "share_defined_weekday": int(day["share"]["weekday"].shape[0]),
            "share_defined_weekend": int(day["share"]["weekend"].shape[0]),
            "bootstrap_draw_order": "for each measure: fresh np.random.default_rng(SEED); iwd=rng.integers(0,n_wd,n_wd); iwe=rng.integers(0,n_we,n_we)",
            "bootstrap_percentile": "np.percentile(draws,[2.5,97.5],method='linear')",
            "parallel_run": bool(used_parallel),
            "elapsed_s": round(time.time() - t0, 2),
        },
        "measures": measures_out,
        "quartile_differences_descriptive": quartile,
    }
    write_json(final_path, out)
    logger.info("Saved pooled results to {}", final_path)
    return out


def strata_settings_key(convention: str, slice_item: str, archive_sha1: str) -> str:
    return settings_hash({"stage": "strata", "slice_item": slice_item, "archive_sha1": archive_sha1,
                          "convention": convention, "cutoff": 1712475834,
                          "close_window": CLOSE_WINDOW, "numpy": np.__version__})


def run_strata(data: dict, vocab: list[str], convention: str, slice_item: str, archive_sha1: str) -> dict:
    """Build all qualifying account-tag strata, split topic/metadata and close topic subsets."""
    logger.info("STEP 9-10: building account-tag strata over {} questions and {} tags (slice {})",
                int(data["owner"].shape[0]), len(vocab), slice_item)
    t0 = time.time()
    strata = build_strata(data, vocab)
    strata["slice_item"] = slice_item
    strata["archive_sha1"] = archive_sha1
    strata["settings_key"] = strata_settings_key(convention, slice_item, archive_sha1)
    counts = strata["counts"]
    logger.info("Strata built in {:.1f}s: topic_qualifying={} topic_share_defined={} close_qualifying={} "
                "close_share_defined={} metadata_qualifying={} metadata_share_defined={}",
                time.time() - t0, counts["topic"]["strata"], counts["topic"]["share_defined"]["strata"],
                counts["topic"]["close"]["strata"], counts["topic"]["close_share_defined"]["strata"],
                counts["metadata"]["strata"], counts["metadata"]["share_defined"]["strata"])
    logger.info("Strata ownership: topic owners={} tags={}; close owners={} tags={}; metadata owners={} tags={}",
                counts["topic"]["owners"], counts["topic"]["tags"], counts["topic"]["close"]["owners"],
                counts["topic"]["close"]["tags"], counts["metadata"]["owners"], counts["metadata"]["tags"])
    logger.info("Coverage: any qualifying stratum={} topic all={} close subset={}",
                counts["coverage"]["questions_in_any_qualifying_account_tag_stratum"],
                counts["coverage"]["questions_in_qualifying_topic_tag_strata"],
                counts["coverage"]["questions_in_close_topic_subsets"])
    return strata


# -----------------------------------------------------------------------------
# STEP 11: account-cluster bootstrap per set-measure stream
# -----------------------------------------------------------------------------

def paired_settings_hash(convention: str, draws: int, seed: int, slice_item: str, archive_sha1: str) -> str:
    return settings_hash({
        "stage": "paired",
        "slice_item": slice_item,
        "archive_sha1": archive_sha1,
        "convention": convention,
        "draws": draws,
        "seed": seed,
        "cutoff": 1712475834,
        "close_window": CLOSE_WINDOW,
        "numpy": np.__version__,
    })


def _paired_worker(args: tuple[np.ndarray, np.ndarray, str, int, int, int]) -> dict:
    """Spawn-safe worker: one account-cluster bootstrap stream for (set, measure)."""
    import os
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    owner, diffs_vec, measure, draws, seed, total_n = args
    p_small = {"owner": owner, "n": total_n, "diffs": diffs_vec[:, None]}
    return paired_cluster_bootstrap(p_small, 0, measure, draws=draws, seed=seed)


def run_paired(root: Path, strata: dict, convention: str, slice_item: str, archive_sha1: str,
               draws: int = DRAWS, seed: int = SEED, *, force: bool = False, workers: int = 2) -> dict:
    """Account-cluster bootstrap for topic_all, topic_close, metadata and all five measures."""
    results = root / "results"
    ckpt_dir = root / "checkpoints" / "analysis"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    final_path = results / "paired.json"
    partial_path = ckpt_dir / "paired_partial.json"
    key = paired_settings_hash(convention, draws, seed, slice_item, archive_sha1)
    set_names = ["topic_all", "topic_close", "metadata"]

    if not force and final_path.exists():
        cached = read_json(final_path)
        if cached.get("cache_key") == key and cached.get("convention") == convention and cached.get("slice_item") == slice_item:
            sets = cached.get("sets", {})
            if all(s in sets and all(m in sets[s] for m in MEASURES) for s in set_names):
                logger.info("Loaded cached paired bootstrap {}", final_path)
                return cached

    sets_done: dict[str, dict] = {}
    if not force and partial_path.exists():
        try:
            part = read_json(partial_path)
            if part.get("cache_key") == key and part.get("convention") == convention:
                sets_done = part.get("sets", {})
        except Exception as exc:  # noqa: BLE001
            logger.warning("Ignoring unreadable paired partial checkpoint: {}", exc)
            sets_done = {}

    tasks = []
    for sname in set_names:
        p = strata[sname]
        have = sets_done.get(sname, {})
        total_n = int(p["n"])
        owner = np.asarray(p["owner"], dtype=np.int64)
        diffs = np.asarray(p["diffs"], dtype=np.float64)
        for mi, m in enumerate(MEASURES):
            if m in have:
                continue
            tasks.append((sname, m, owner, diffs[:, mi].copy(), total_n))

    logger.info("STEP 11 paired account-cluster bootstrap: draws={} seed={} total_streams={} remaining={}",
                draws, seed, len(set_names) * len(MEASURES), len(tasks))
    t0 = time.time()

    def save_partial() -> None:
        write_json(partial_path, {"cache_key": key, "convention": convention,
                                  "meta": {"draws": draws, "seed": seed}, "sets": sets_done})

    def record(sname: str, m: str, stats: dict) -> None:
        sets_done.setdefault(sname, {})[m] = stats
        logger.info("Paired stream finished: {:12s} {:7s} median_diff={} CI=[{},{}] half={} strata={} owners={} elapsed={:.1f}s",
                    sname, m, stats.get("median_diff"), stats.get("ci_lo"), stats.get("ci_hi"),
                    stats.get("half_width"), stats.get("n_strata_used"), stats.get("n_owners"), time.time() - t0)
        save_partial()

    used_parallel = False
    if tasks:
        try:
            import multiprocessing as mp
            from concurrent.futures import ProcessPoolExecutor, as_completed
            with ProcessPoolExecutor(max_workers=min(workers, len(tasks)), mp_context=mp.get_context("spawn")) as pool:
                fut_map = {}
                for sname, m, owner, vec, total_n in tasks:
                    fut = pool.submit(_paired_worker, (owner, vec, m, draws, seed, total_n))
                    fut_map[fut] = (sname, m)
                for fut in as_completed(fut_map):
                    sname, m = fut_map[fut]
                    st = fut.result()
                    record(sname, m, st)
            used_parallel = True
        except Exception as exc:  # noqa: BLE001
            logger.warning("Parallel paired bootstrap failed ({}); computing remaining streams sequentially", exc)
            used_parallel = False
            for sname, m, owner, vec, total_n in tasks:
                if m in sets_done.get(sname, {}):
                    continue
                p_small = {"owner": owner, "n": total_n, "diffs": vec[:, None]}
                st = paired_cluster_bootstrap(p_small, 0, m, draws=draws, seed=seed)
                record(sname, m, st)

    out = {
        "cache_key": key,
        "convention": convention,
        "slice_item": slice_item,
        "archive_sha1": archive_sha1,
        "meta": {"draws": draws, "seed": seed, "parallel_run": bool(used_parallel),
                 "point_statistic": "median over strata of per-stratum weekend-minus-weekday diffs (one vote per stratum)",
                 "cluster_resampling": "OwnerUserId clusters resampled with replacement per draw; all strata of a sampled owner kept; duplicate owners count duplicate votes",
                 "share_undefined_strata": "dropped only from the share contrast",
                 "elapsed_s": round(time.time() - t0, 2)},
        "sets": {s: sets_done[s] for s in set_names},
    }
    write_json(final_path, out)
    logger.info("Saved paired bootstrap results to {}", final_path)
    return out


# -----------------------------------------------------------------------------
# STEP 12 diagnostics (structurally marked non-verdict inputs)
# -----------------------------------------------------------------------------

def _top_owner_share(p: dict, share_only: bool = False) -> dict:
    if p["n"] == 0:
        return {"owner": None, "stratum_count": 0, "share_of_strata": None, "strata": 0}
    mask = np.asarray(p["share_defined"], dtype=bool) if share_only else np.ones(int(p["n"]), dtype=bool)
    owners = p["owner"][mask]
    if owners.shape[0] == 0:
        return {"owner": None, "stratum_count": 0, "share_of_strata": None, "strata": 0}
    vals, cnts = np.unique(owners, return_counts=True)
    j = int(np.argmax(cnts))
    return {"owner": int(vals[j]), "stratum_count": int(cnts[j]),
            "share_of_strata": float(cnts[j]) / int(owners.shape[0]), "strata": int(owners.shape[0])}


def compute_diagnostics(strata: dict, pooled: dict, data: dict, vocab: list[str]) -> dict:
    """Tag/account balanced paired code-share medians, top-owner shares, quartiles; non-verdict."""
    counts = strata["counts"]
    diag: dict = {"note": "All diagnostics below are descriptive-only; they are never inputs to the verdict."}
    for sname in ("topic_all", "topic_close", "metadata"):
        p = strata[sname]
        bd = balance_diagnostics(p, 4)
        diag[sname] = {
            "tag_balanced_paired_code_share_median": bd["tag_balanced"],
            "account_balanced_paired_code_share_median": bd["account_balanced"],
            "balance_tags_used": bd["tags_used"],
            "balance_owners_used": bd["owners_used"],
            "top_owner_qualifying": _top_owner_share(p, share_only=False),
            "top_owner_share_defined": _top_owner_share(p, share_only=True),
            "strata_pair_diff_quartiles": strata_diff_quartiles(p),
        }
    diag["strata_counts"] = counts
    diag["pooled_quartile_differences_descriptive"] = pooled["quartile_differences_descriptive"]
    diag["coverage"] = counts["coverage"]
    from stats_stages import observed_owner_tag_strata
    diag["owner_checked_tag_strata_observed"] = observed_owner_tag_strata(data, vocab, CALIB_OWNER, ("22.04", "kubuntu"))
    return diag


def _tag_in_question(data: dict, i: int, tid: int) -> bool:
    lo = int(data["tag_offsets"][i]); hi = int(data["tag_offsets"][i + 1])
    seg = data["tag_ids"][lo:hi]
    return bool(np.any(seg == tid))


def _stratum_stats_for_ids(data: dict, ids_idx: np.ndarray) -> dict:
    """Day medians and paired diffs for a given set of question positions (share excludes raw0)."""
    ids_idx = np.asarray(ids_idx, dtype=np.int64)
    wk = data["is_weekend"].astype(bool)
    wd = ids_idx[~wk[ids_idx]]; we = ids_idx[wk[ids_idx]]
    out = {"n_wd": int(wd.shape[0]), "n_we": int(we.shape[0]),
           "n_wd_share": int(np.sum(data["raw"][wd] > 0)) if wd.size else 0,
           "n_we_share": int(np.sum(data["raw"][we] > 0)) if we.size else 0,
           "qualifying": bool(wd.size > 0 and we.size > 0)}
    if not out["qualifying"]:
        return out
    for m in ("raw", "code", "outside", "prose"):
        a = data[m]
        mwd = float(np.median(a[wd])); mwe = float(np.median(a[we]))
        out.setdefault("day_medians", {})[m] = {"weekday": mwd, "weekend": mwe}
        out.setdefault("paired_diff", {})[m] = mwe - mwd
    wd_ok = wd[data["raw"][wd] > 0]; we_ok = we[data["raw"][we] > 0]
    sh = data["share"]
    if wd_ok.size > 0 and we_ok.size > 0:
        mwd = float(np.median(sh[wd_ok])); mwe = float(np.median(sh[we_ok]))
        out.setdefault("day_medians", {})["share"] = {"weekday": mwd, "weekend": mwe}
        out.setdefault("paired_diff", {})["share"] = mwe - mwd
    else:
        out.setdefault("day_medians", {})["share"] = {
            "weekday": float(np.median(sh[wd_ok])) if wd_ok.size else None,
            "weekend": float(np.median(sh[we_ok])) if we_ok.size else None}
        out.setdefault("paired_diff", {})["share"] = None
    return out


def observed_owner_tag_strata(data: dict, vocab: list[str], owner: int, tags: tuple[str, ...]) -> dict:
    """Observed stratum stats for (owner, tag) pairs among whatever questions exist in this slice."""
    owner_mask = data["owner"] == owner
    owner_idx_all = np.flatnonzero(owner_mask)
    from config import CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID
    out = {
        "owner_id": int(owner),
        "owner_questions_count": int(owner_idx_all.shape[0]),
        "tags_probed": list(tags),
        "strata": {},
        "owner_question_ids_present_checked_pair": {
            str(CALIB_WEEKDAY_ID): bool(np.any(data["qids"][owner_idx_all] == CALIB_WEEKDAY_ID)),
            str(CALIB_WEEKEND_ID): bool(np.any(data["qids"][owner_idx_all] == CALIB_WEEKEND_ID)),
        },
    }
    if owner_idx_all.size > 0:
        ts = data["ts"][owner_idx_all]
        latest_idx = int(owner_idx_all[int(np.argmax(ts))])
        lo, hi = int(data["tag_offsets"][latest_idx]), int(data["tag_offsets"][latest_idx + 1])
        latest_tags = [vocab[int(t)] for t in data["tag_ids"][lo:hi].tolist()]
        out["latest_owner_question"] = {
            "question_id": int(data["qids"][latest_idx]),
            "epoch": int(data["ts"][latest_idx]),
            "utc_date": time.strftime("%Y-%m-%d", time.gmtime(int(data["ts"][latest_idx]))),
            "is_weekend": bool(data["is_weekend"][latest_idx]),
            "tags": latest_tags,
            "tags_class_counts": {"topic": sum(1 for t in latest_tags if not tag_is_metadata(t)),
                                  "metadata": sum(1 for t in latest_tags if tag_is_metadata(t))},
        }
    for tg in tags:
        tid = vocab.index(tg) if tg in vocab else None
        rec = {"tag": tg, "tag_present_in_vocab": tid is not None,
               "tag_class": "metadata" if tag_is_metadata(tg) else "topic",
               "qualifying": False, "contains_checked_question_ids": []}
        if tid is None:
            out["strata"][tg] = rec
            continue
        ids = [int(i) for i in owner_idx_all.tolist() if _tag_in_question(data, int(i), int(tid))]
        rec.update(_stratum_stats_for_ids(data, np.asarray(ids, dtype=np.int64)))
        rec["question_ids"] = [int(data["qids"][i]) for i in ids]
        rec["contains_checked_question_ids"] = [str(q) for q in (CALIB_WEEKDAY_ID, CALIB_WEEKEND_ID)
                                                if int(q) in set(rec["question_ids"])]
        out["strata"][tg] = rec
    return out


def write_strata_csv(path: Path, strata: dict) -> None:
    """One row per qualifying stratum with day counts and paired differences (five measures)."""
    cols = ["set", "owner_id", "tag", "tag_class", "n_weekday", "n_weekend",
            "n_weekday_share_defined", "n_weekend_share_defined",
            "diff_raw", "diff_code", "diff_outside", "diff_prose", "diff_share"]
    rows = []
    for sname in ("topic_all", "topic_close", "metadata"):
        p = strata[sname]
        for i in range(int(p["n"])):
            d = p["diffs"][i]
            rows.append({
                "set": sname, "owner_id": int(p["owner"][i]), "tag": p["tag_name"][i],
                "tag_class": "metadata" if tag_is_metadata(p["tag_name"][i]) else "topic",
                "n_weekday": int(p["n_wd"][i]), "n_weekend": int(p["n_we"][i]),
                "n_weekday_share_defined": int(p["n_wd_share"][i]),
                "n_weekend_share_defined": int(p["n_we_share"][i]),
                "diff_raw": d[0], "diff_code": d[1], "diff_outside": d[2], "diff_prose": d[3],
                "diff_share": d[4] if np.isfinite(d[4]) else None,
            })
    write_csv_rows(path, rows, columns=cols)
    logger.info("Saved strata summary CSV: {} rows -> {}", len(rows), path)
