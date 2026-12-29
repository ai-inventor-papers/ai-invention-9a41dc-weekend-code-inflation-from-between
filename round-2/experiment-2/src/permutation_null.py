"""Within-stratum weekday/weekend label permutation null for paired code share.

For each stratum the weekday and weekend question counts (k weekday labels among
n questions) are held fixed; under a null draw the k weekday labels are assigned
uniformly among the stratum's n question positions (all C(n,k) subsets equally
likely).  The stratum paired diff is median(code share of weekend positions)
minus median(code share of weekday positions), and the set statistic is the
unweighted median over strata (one vote per stratum).

Sampling strategy:

* strata with C(n,k) <= a chosen enumeration threshold are enumerated exactly:
  every weekday subset of size k gets one paired diff entry; duplicates are
  retained, so each subset is equiprobable and sampling uniformly from the
  stored diff list reproduces the exact null distribution for that stratum.
* the threshold starts at 256 and is lowered if total stored diffs would exceed
  a 5,000,000-entry budget.
* remaining large strata are grouped by (n, k); per draw a batch of random
  priorities rng.random((M,n)) is generated per group, np.argpartition(u,kth=k,
  axis=1) picks the k weekday positions uniform among subsets, and medians are
  computed vectorised along the question axis.

The numpy Generator is seeded once (default_rng(seed)) and its stream is
consumed in a documented deterministic order: per set, per draw, small-L groups
ascending L, then large (n,k) groups ascending (n,k).  The stratum lists must
already be deterministically sorted by (owner int, tag str).
"""

from __future__ import annotations

import itertools
import math
import time
from typing import Optional

import numpy as np

from strata_analysis import Stratum


def _choose_enum_threshold(combs: list[int], max_comb: int = 256, budget: int = 5_000_000) -> tuple[int, int]:
    vals = sorted({c for c in combs if c <= max_comb})
    if not vals:
        return 0, 0
    # Start from the largest available comb <= max_comb, lower as needed.
    for T in reversed(vals):
        total = sum(c for c in combs if c <= T)
        if total <= budget:
            return T, total
    return 0, 0


def _combos_matrix(n: int, k: int) -> tuple[np.ndarray, np.ndarray]:
    """All k-subsets (weekday) and their complements (weekend), shape (C(n,k),k / n-k)."""
    combos = list(itertools.combinations(range(n), k))
    C = np.asarray(combos, dtype=np.intp)
    D = np.empty((len(combos), n - k), dtype=np.intp)
    for r, c in enumerate(combos):
        cset = set(c)
        D[r, :] = [j for j in range(n) if j not in cset]
    return C, D


def build_null_structures(strata: list[Stratum], max_comb: int = 256,
                          max_stored_diffs: int = 5_000_000) -> dict:
    """Precompute enumerated diff tables for small strata and grouped large strata."""
    n_strata = len(strata)
    combs = [math.comb(s.n, s.k_weekday) for s in strata]
    T, stored = _choose_enum_threshold(combs, max_comb, max_stored_diffs)

    # Small strata grouped by (n,k) to vectorise exact enumeration of subsets.
    small_by_pattern: dict[tuple[int, int], list[int]] = {}
    large_by_pattern: dict[tuple[int, int], list[int]] = {}
    for idx, s in enumerate(strata):
        if combs[idx] <= T:
            small_by_pattern.setdefault((s.n, s.k_weekday), []).append(idx)
        else:
            large_by_pattern.setdefault((s.n, s.k_weekday), []).append(idx)

    # ---- enumerate small strata exactly, storing per-L blocks of diff rows ----
    # For sampling we group rows by L = C(n,k); rows in each L group aligned to
    # positions_L (original stratum index within the sorted list).
    L_positions: dict[int, list[int]] = {}
    L_blocks: dict[int, list[np.ndarray]] = {}

    for pattern in sorted(small_by_pattern.keys()):
        n, k = pattern
        idxs = small_by_pattern[pattern]
        comb = math.comb(n, k)
        C, D = _combos_matrix(n, k)
        # Process strata of this pattern in batches to bound temporary memory.
        # Each stratum shares are length n; batch size chosen so temp arrays stay modest.
        max_batch = max(1, int(2_000_000 // max(1, comb * n)))
        for start in range(0, len(idxs), max_batch):
            batch_idxs = idxs[start:start + max_batch]
            X = np.stack([strata[j].shares for j in batch_idxs], axis=0).astype(np.float64, copy=False)
            # X[:, C] -> (b, comb, k); X[:, D] -> (b, comb, n-k)
            wk_vals = X[:, C]
            wd_med = np.median(wk_vals, axis=2)
            we_vals = X[:, D]
            we_med = np.median(we_vals, axis=2)
            diffs = we_med - wd_med  # weekend - weekday, shape (b, comb)
            L = comb
            L_positions.setdefault(L, []).extend(int(j) for j in batch_idxs)
            L_blocks.setdefault(L, []).append(diffs.astype(np.float64, copy=False))

    small_groups: dict[int, dict] = {}
    for L in sorted(L_positions.keys()):
        Dmat = np.vstack(L_blocks[L]) if len(L_blocks[L]) > 1 else L_blocks[L][0]
        positions = np.asarray(L_positions[L], dtype=np.int64)
        assert Dmat.shape == (len(positions), L)
        flat = np.ascontiguousarray(Dmat).ravel()
        offsets = np.arange(len(positions), dtype=np.int64) * L
        small_groups[L] = {
            "L": int(L), "positions": positions, "flat": flat, "offsets": offsets,
            "M": int(len(positions)),
        }

    # ---- large strata grouped by (n,k): shares matrix (M,n) ----
    large_groups: list[dict] = []
    for pattern in sorted(large_by_pattern.keys()):
        n, k = pattern
        idxs = large_by_pattern[pattern]
        X = np.stack([strata[j].shares for j in idxs], axis=0).astype(np.float64, copy=False)
        positions = np.asarray(idxs, dtype=np.int64)
        large_groups.append({
            "n": int(n), "k": int(k), "positions": positions, "shares": X, "M": int(len(idxs)),
        })

    return {
        "combs": combs,
        "enum_comb_threshold": int(T),
        "stored_diffs_count": int(stored),
        "small_groups": small_groups,        # dict L -> group; iterate sorted L
        "large_groups": large_groups,        # list sorted by (n,k) pattern
        "n_strata": n_strata,
        "n_small_strata": int(sum(len(g["positions"]) for g in small_groups.values())),
        "n_large_strata": int(sum(g["M"] for g in large_groups)),
    }


def _sample_one_draw(structs: dict, rng: np.random.Generator) -> float:
    """Draw one null statistic for the set described by structs."""
    S = structs["n_strata"]
    diffs = np.empty(S, dtype=np.float64)

    # Small strata: uniform column index in each row's exact subset diffs.
    for L in sorted(structs["small_groups"].keys()):
        g = structs["small_groups"][L]
        M = g["M"]
        u = rng.random(M)
        col = (u * float(L)).astype(np.int64)
        # guard against any floating edge reaching L
        col[col >= L] = L - 1
        vals = g["flat"][g["offsets"] + col]
        diffs[g["positions"]] = vals

    # Large strata: grouped vectorised random priority subset selection.
    for g in structs["large_groups"]:
        n = g["n"]
        k = g["k"]
        M = g["M"]
        X = g["shares"]              # (M, n)
        u = rng.random((M, n))
        # np.argpartition(u, kth=k, axis=1): first k columns hold the k smallest
        part = np.argpartition(u, kth=k, axis=1)
        wk_idx = part[:, :k]
        we_idx = part[:, k:]
        wk_vals = np.take_along_axis(X, wk_idx, axis=1)
        we_vals = np.take_along_axis(X, we_idx, axis=1)
        wk_med = np.median(wk_vals, axis=1)
        we_med = np.median(we_vals, axis=1)
        diffs[g["positions"]] = we_med - wk_med

    return float(np.median(diffs))


def run_permutation_null(strata: list[Stratum], seed: int, draws: int,
                         max_comb: int = 256, max_stored_diffs: int = 5_000_000,
                         logger=None,
                         progress_prefix: Optional[str] = None,
                         progress_signature: Optional[str] = None,
                         checkpoint_every: int = 1000,
                         resume: bool = True) -> dict:
    """Run `draws` within-stratum label permutations and return structures + null array.

    If progress_prefix is given, the completed null prefix and exact RNG
    bit-generator state are saved every checkpoint_every draws; a resumed run
    with the same progress_signature continues from the saved draw index and RNG
    state, producing the identical stream.
    """
    import json
    import os

    if not strata:
        raise ValueError("run_permutation_null requires at least one stratum")
    t0 = time.time()
    structs = build_null_structures(strata, max_comb=max_comb, max_stored_diffs=max_stored_diffs)
    assert structs["n_small_strata"] + structs["n_large_strata"] == structs["n_strata"]
    if logger is not None:
        logger.info(
            "permutation structures: strata=%d small=%d large=%d enum_threshold=%d stored_diffs=%d"
            % (structs["n_strata"], structs["n_small_strata"], structs["n_large_strata"],
               structs["enum_comb_threshold"], structs["stored_diffs_count"])
        )

    draws_i = int(draws)
    null = np.empty(draws_i, dtype=np.float64)
    start = 0
    resumed = False
    if progress_prefix and resume:
        pz_path = progress_prefix + ".npz"
        state_path = progress_prefix + ".state.json"
        if os.path.exists(pz_path) and os.path.exists(state_path):
            try:
                stjson = json.loads(open(state_path, "r").read())
                sig_ok = (progress_signature is None or stjson.get("signature") == progress_signature)
                if sig_ok and int(stjson.get("draws", -1)) == draws_i and int(stjson.get("seed", -1)) == int(seed):
                    with np.load(pz_path, allow_pickle=False) as data:
                        prefix = np.asarray(data["null_prefix"], dtype=np.float64)
                    k = min(len(prefix), draws_i)
                    if k > 0:
                        null[:k] = prefix[:k]
                        start = k
                        rng = np.random.default_rng(int(seed))
                        rng.bit_generator.state = stjson["rng_state"]
                        resumed = True
                        if logger is not None:
                            logger.info(f"  resuming permutation from draw {start}/{draws_i}")
            except Exception as exc:  # corrupt progress -> ignore and restart fresh
                if logger is not None:
                    logger.warning(f"  ignoring unreadable permutation progress ({exc})")

    if not resumed:
        rng = np.random.default_rng(int(seed))

    def _save_progress(k_done: int) -> None:
        if not progress_prefix:
            return
        pz_tmp = progress_prefix + ".tmp.npz"
        state_tmp = progress_prefix + ".tmp.state.json"
        np.savez(pz_tmp, null_prefix=null[:k_done].copy())
        st_out = {
            "signature": progress_signature,
            "seed": int(seed),
            "draws": draws_i,
            "draw_index": int(k_done),
            "rng_state": rng.bit_generator.state,
            "n_strata": structs["n_strata"],
            "enum_comb_threshold": structs["enum_comb_threshold"],
            "stored_diffs_count": structs["stored_diffs_count"],
        }
        with open(state_tmp, "w") as fh:
            json.dump(st_out, fh)
        os.replace(pz_tmp, progress_prefix + ".npz")
        os.replace(state_tmp, state_path := progress_prefix + ".state.json")

    for d in range(start, draws_i):
        null[d] = _sample_one_draw(structs, rng)
        if (d + 1) % checkpoint_every == 0 and progress_prefix:
            _save_progress(d + 1)
        if logger is not None and (d + 1) % 1000 == 0:
            logger.info(f"  draw {d + 1}/{draws_i} elapsed={time.time() - t0:.1f}s")
    if progress_prefix:
        _save_progress(draws_i)

    elapsed = time.time() - t0
    if logger is not None:
        logger.info(f"permutation done draws={draws_i} resumed={resumed} elapsed={elapsed:.1f}s")
    if not np.all(np.isfinite(null)):
        raise ValueError("non-finite values in null statistics")
    return {
        "null_statistics": null,
        "enum_comb_threshold": structs["enum_comb_threshold"],
        "stored_diffs_count": structs["stored_diffs_count"],
        "n_small_strata": structs["n_small_strata"],
        "n_large_strata": structs["n_large_strata"],
        "elapsed_seconds": elapsed,
        "draws": draws_i,
        "seed": int(seed),
        "resumed_from_draw": int(start),
        "resumed": bool(resumed),
    }


def summarize_null(null_stats: np.ndarray, observed: float, draws: Optional[int] = None) -> dict:
    arr = np.asarray(null_stats, dtype=np.float64)
    n = int(len(arr)) if draws is None else int(draws)
    assert len(arr) == n
    assert np.all(np.isfinite(arr))
    null_median = float(np.median(arr))
    p025 = float(np.percentile(arr, 2.5))
    p975 = float(np.percentile(arr, 97.5))
    tail_low_count = int(np.sum(arr <= observed))
    tail_high_count = int(np.sum(arr >= observed))
    tail_low_fraction = tail_low_count / float(n)
    tail_high_fraction = tail_high_count / float(n)
    return {
        "draws": n,
        "observed": float(observed),
        "null_median": null_median,
        "null_p025": p025,
        "null_p975": p975,
        "null_min": float(np.min(arr)),
        "null_max": float(np.max(arr)),
        "null_mean": float(np.mean(arr)),
        "null_interval_half_width": float((p975 - p025) / 2.0),
        "tail_low_count": tail_low_count,
        "tail_low_fraction": float(tail_low_fraction),
        "tail_high_count": tail_high_count,
        "tail_high_fraction": float(tail_high_fraction),
        "observed_inside_null_2_5_97_5_interval": bool(p025 <= observed <= p975),
        "observed_below_null_p025": bool(observed < p025),
        "observed_above_null_p975": bool(observed > p975),
    }
