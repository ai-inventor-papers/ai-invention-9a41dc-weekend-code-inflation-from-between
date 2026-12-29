"""Account-tag strata and temporally close topic-tag strata.

An account-tag stratum is (OwnerUserId, tag) and qualifies when it contains at
least one weekday and one weekend question by that owner carrying that tag.
Day values are medians of the stratum's code-share values on that day; the
paired contrast is weekend median minus weekday median code share.

Topic-tag strata use topic tags only; release-version metadata strata use
metadata tags only.  Temporally close topic-tag strata use a close subset: the
stratum's weekday and weekend questions that have at least one question of the
opposite day label in the same stratum with absolute CreationDate difference
at most 14 x 86400 seconds (compared exactly with integer microseconds).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional

import numpy as np

from tag_taxonomy import classify_tag


@dataclass
class Stratum:
    owner: int
    tag: str
    tag_class: str              # "topic" or "metadata"
    n: int
    k_weekday: int
    n_weekday: int
    n_weekend: int
    weekday_median_share: float
    weekend_median_share: float
    paired_diff: float          # weekend median - weekday median
    shares: np.ndarray          # float64, aligned to sorted questions
    weekend: np.ndarray         # bool, observed day label aligned
    qids: np.ndarray            # int64 aligned
    epochs_us: np.ndarray       # int64 aligned


def _ordered_members(idxs: list[int], qids: np.ndarray, epochs_us: np.ndarray):
    """Deterministic order inside a stratum: (epoch_us, qid) ascending."""
    ordered = sorted(idxs, key=lambda j: (int(epochs_us[j]), int(qids[j])))
    return np.asarray(ordered, dtype=np.int64)


def _make_stratum(idx_ordered: np.ndarray, owner: int, tag: str, tag_class: str,
                  shares: np.ndarray, weekend: np.ndarray, qids: np.ndarray,
                  epochs_us: np.ndarray) -> Optional[Stratum]:
    n = len(idx_ordered)
    wk = weekend[idx_ordered]
    n_weekend = int(wk.sum())
    if n_weekend == 0 or n_weekend == n:
        return None
    n_weekday = n - n_weekend
    sh = shares[idx_ordered].astype(np.float64)
    wd_med = float(np.median(sh[~wk]))
    we_med = float(np.median(sh[wk]))
    diff = we_med - wd_med
    return Stratum(
        owner=int(owner),
        tag=tag,
        tag_class=tag_class,
        n=n,
        k_weekday=n_weekday,
        n_weekday=n_weekday,
        n_weekend=n_weekend,
        weekday_median_share=wd_med,
        weekend_median_share=we_med,
        paired_diff=diff,
        shares=sh,
        weekend=wk.astype(bool),
        qids=qids[idx_ordered].astype(np.int64),
        epochs_us=epochs_us[idx_ordered].astype(np.int64),
    )


def _has_opposite_within_window(epochs_sorted: np.ndarray, opposite_sorted: np.ndarray,
                                window_us: int) -> np.ndarray:
    """For every epoch in epochs_sorted, whether nearest opposite-label epoch is
    within window_us (absolute difference <= window_us)."""
    if len(opposite_sorted) == 0:
        return np.zeros(len(epochs_sorted), dtype=bool)
    pos = np.searchsorted(opposite_sorted, epochs_sorted, side="left")
    m = len(epochs_sorted)
    dist_right = np.full(m, np.iinfo(np.int64).max, dtype=np.int64)
    valid_right = pos < len(opposite_sorted)
    dist_right[valid_right] = opposite_sorted[pos[valid_right]] - epochs_sorted[valid_right]
    dist_left = np.full(m, np.iinfo(np.int64).max, dtype=np.int64)
    valid_left = pos > 0
    dist_left[valid_left] = epochs_sorted[valid_left] - opposite_sorted[pos[valid_left] - 1]
    dist = np.minimum(dist_right, dist_left)
    return dist <= window_us


def close_subset_mask(st: Stratum, window_us: int) -> np.ndarray:
    """Boolean mask over st's aligned questions for the temporally close subset."""
    epoch = st.epochs_us
    wk = st.weekend
    wd_idx = np.flatnonzero(~wk)
    we_idx = np.flatnonzero(wk)
    wd_close = _has_opposite_within_window(epoch[wd_idx], epoch[we_idx], window_us)
    we_close = _has_opposite_within_window(epoch[we_idx], epoch[wd_idx], window_us)
    mask = np.zeros(st.n, dtype=bool)
    mask[wd_idx[wd_close]] = True
    mask[we_idx[we_close]] = True
    return mask


def build_strata(
    qids: np.ndarray,
    owners: np.ndarray,
    epochs_us: np.ndarray,
    weekend: np.ndarray,
    tags_list: list[list[str]],
    shares: np.ndarray,       # NaN where raw == 0
    raw_chars: np.ndarray,
    close_window_seconds: int = 14 * 86400,
) -> dict:
    """Build topic-tag strata, temporally close topic-tag strata and metadata strata.

    Returns a dict with:
      topic_strata, close_topic_strata, metadata_strata (lists sorted by owner,tag)
      summary_rows (list of row dicts for strata_summary.csv)
      diagnostics (counts)
      strata_keys (dict key -> stratum summary dict for qualified strata)
    """
    window_us = int(close_window_seconds) * 1_000_000

    # Collect eligible question indices: OwnerUserId present (positive) and raw>0.
    eligible = np.flatnonzero((owners > 0) & (raw_chars > 0))
    strata_map: dict[tuple[int, str], list[int]] = {}
    for i in eligible:
        owner = int(owners[i])
        for tag in tags_list[i]:
            key = (owner, tag)
            lst = strata_map.get(key)
            if lst is None:
                strata_map[key] = [int(i)]
            else:
                lst.append(int(i))

    topic_strata: list[Stratum] = []
    close_topic_strata: list[Stratum] = []
    metadata_strata: list[Stratum] = []
    summary_rows: list[dict] = []
    strata_keys: dict[tuple[int, str], dict] = {}

    n_qualified_topic = 0
    n_qualified_metadata = 0
    n_close_qualified = 0

    # Deterministic iteration over keys (sorted) so summary order and any
    # diagnostics are reproducible regardless of dict insertion order.
    for key in sorted(strata_map.keys(), key=lambda kv: (kv[0], kv[1])):
        owner, tag = key
        idxs = strata_map[key]
        if len(idxs) < 2:
            continue
        ordered = _ordered_members(idxs, qids, epochs_us)
        w_first = weekend[ordered]
        if w_first.all() or not w_first.any():
            continue
        tag_class = classify_tag(tag)
        st = _make_stratum(ordered, owner, tag, tag_class, shares, weekend, qids, epochs_us)
        if st is None:
            continue

        row = {
            "owner": owner,
            "tag": tag,
            "tag_class": tag_class,
            "n_total": st.n,
            "n_weekday": st.n_weekday,
            "n_weekend": st.n_weekend,
            "weekday_median_share": st.weekday_median_share,
            "weekend_median_share": st.weekend_median_share,
            "paired_diff_share": st.paired_diff,
            "close_qualifies": False,
            "close_n_total": None,
            "close_n_weekday": None,
            "close_n_weekend": None,
            "close_weekday_median_share": None,
            "close_weekend_median_share": None,
            "close_paired_diff_share": None,
        }

        if tag_class == "topic":
            topic_strata.append(st)
            n_qualified_topic += 1
            mask = close_subset_mask(st, window_us)
            if mask.any():
                close_idx = np.flatnonzero(mask)
                cst = _make_stratum(close_idx, owner, tag, "topic",
                                    st.shares, st.weekend, st.qids, st.epochs_us)
                if cst is not None:
                    close_topic_strata.append(cst)
                    n_close_qualified += 1
                    row["close_qualifies"] = True
                    row["close_n_total"] = cst.n
                    row["close_n_weekday"] = cst.n_weekday
                    row["close_n_weekend"] = cst.n_weekend
                    row["close_weekday_median_share"] = cst.weekday_median_share
                    row["close_weekend_median_share"] = cst.weekend_median_share
                    row["close_paired_diff_share"] = cst.paired_diff
        else:
            metadata_strata.append(st)
            n_qualified_metadata += 1

        summary_rows.append(row)
        strata_keys[key] = {
            "owner": owner,
            "tag": tag,
            "tag_class": tag_class,
            "n_total": st.n,
            "n_weekday": st.n_weekday,
            "n_weekend": st.n_weekend,
            "weekday_median_share": st.weekday_median_share,
            "weekend_median_share": st.weekend_median_share,
            "paired_diff_share": st.paired_diff,
            "close_qualifies": row["close_qualifies"],
            "close_n_total": row["close_n_total"],
            "close_n_weekday": row["close_n_weekday"],
            "close_n_weekend": row["close_n_weekend"],
            "close_weekday_median_share": row["close_weekday_median_share"],
            "close_weekend_median_share": row["close_weekend_median_share"],
            "close_paired_diff_share": row["close_paired_diff_share"],
        }

    sort_key = lambda s: (s.owner, s.tag)
    topic_strata.sort(key=sort_key)
    close_topic_strata.sort(key=sort_key)
    metadata_strata.sort(key=sort_key)

    diagnostics = {
        "eligible_questions_with_owner_and_raw_gt0": int(len(eligible)),
        "owner_tag_keys_total": int(len(strata_map)),
        "qualified_topic_strata": n_qualified_topic,
        "qualified_close_topic_strata": n_close_qualified,
        "qualified_metadata_strata": n_qualified_metadata,
        "qualified_strata_total": n_qualified_topic + n_qualified_metadata,
        "close_window_seconds": int(close_window_seconds),
        "close_window_us": window_us,
    }
    return {
        "topic_strata": topic_strata,
        "close_topic_strata": close_topic_strata,
        "metadata_strata": metadata_strata,
        "summary_rows": summary_rows,
        "strata_keys": strata_keys,
        "diagnostics": diagnostics,
    }


def strata_distinct_counts(strata: Iterable[Stratum]) -> dict:
    strata_list = strata if isinstance(strata, list) else list(strata)
    owners = set()
    tags = set()
    for s in strata_list:
        owners.add(s.owner)
        tags.add(s.tag)
    return {"n_strata": len(strata_list), "distinct_owners": len(owners),
            "distinct_tags": len(tags)}


def observed_median_paired_diff(strata: list[Stratum]) -> float:
    if not strata:
        return float("nan")
    return float(np.median(np.asarray([s.paired_diff for s in strata], dtype=np.float64)))
