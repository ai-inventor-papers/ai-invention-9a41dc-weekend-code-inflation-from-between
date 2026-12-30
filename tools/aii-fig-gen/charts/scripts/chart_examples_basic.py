"""A complete, runnable spec for each chart type of ``chart_renderers.py``, and of ``panel``."""

from __future__ import annotations

import numpy as np


def _samples(spec: str, n: int, seed: int) -> list[float]:
    """A sample big enough for a shape-of-a-distribution chart to show one.

    ``hist``, ``violin`` and ``ecdf`` are chosen over a table or a box
    precisely when the SHAPE matters, so an example of a dozen values
    demonstrates the wrong tool — a histogram of twelve is sparse blocks with
    gaps, and a ten-point violin is a flat-topped blob that cannot show the
    second mode that is the reason to pick a violin.
    """
    rng = np.random.default_rng(seed)
    if spec == "response_tokens":
        # Log-normal: the long right tail real response lengths have.
        return [round(v, 1) for v in rng.lognormal(mean=5.0, sigma=0.45, size=n)]
    if spec == "latency_baseline":
        return [round(v, 2) for v in rng.normal(128.0, 6.5, size=n)]
    if spec == "latency_ours":
        # Bimodal — a cache hit or a cache miss, nothing in between. A box
        # plot of this reports one median and hides the whole finding.
        hit = rng.normal(92.0, 3.0, size=n // 2)
        miss = rng.normal(118.0, 4.0, size=n - n // 2)
        return [round(v, 2) for v in np.concatenate([hit, miss])]
    if spec == "solve_seconds_baseline":
        return [round(v, 1) for v in rng.lognormal(mean=2.6, sigma=0.55, size=n)]
    if spec == "solve_seconds_ours":
        return [round(v, 1) for v in rng.lognormal(mean=1.9, sigma=0.6, size=n)]
    raise ValueError(f"unknown sample spec {spec!r}")


def _length_against_score(n: int = 60, seed: int = 5) -> tuple[list[float], list[float]]:
    """Essay length against the judge's score: a trend with honest scatter around it."""
    rng = np.random.default_rng(seed)
    words = rng.uniform(120, 900, size=n)
    score = 4.1 + 0.0042 * words + rng.normal(0.0, 0.62, size=n)
    return [round(v) for v in words], [round(v, 2) for v in score]


def _learning(final: float, speed: float, seed: int) -> list[float]:
    """A validation curve over 21 checkpoints that rises to ``final`` and flattens."""
    rng = np.random.default_rng(seed)
    step = np.arange(21)
    curve = final * (1 - np.exp(-step / speed)) + rng.normal(0.0, 0.45, size=21) * (step > 0)
    return [round(v, 1) for v in curve]


def _shrunk_models(best: float, keeps: float, seed: int, n: int = 34) -> dict[str, list[float]]:
    """Memory and accuracy of ``n`` shrunk versions of one model: a ceiling and what falls short."""
    rng = np.random.default_rng(seed)
    memory = np.linspace(2.4, 15.2, n) + rng.uniform(-0.14, 0.14, size=n)
    ceiling = best - keeps * np.exp(-memory / 3.2)
    accuracy = ceiling - rng.exponential(2.4, size=n)
    return {"x": [round(v, 1) for v in memory], "values": [round(v, 1) for v in accuracy]}


_STEPS = [2000 * k for k in range(21)]
_WORDS, _SCORES = _length_against_score()

BASIC_EXAMPLES: dict[str, dict] = {
    "bar": {
        "type": "bar",
        "title": "Accuracy by benchmark",
        "ylabel": "Accuracy (%)",
        "aspect": "2.2:1",
        "error_label": "± 2 SD, 5 seeds",
        "categories": ["ARC", "GSM8K", "HumanEval", "MMLU"],
        "series": [
            # The method the paper is about comes first: the first series is blue
            # in every chart, so it keeps one colour through the paper.
            {"label": "Ours", "values": [48.9, 67.3, 45.6, 68.1], "errors": [1.5, 2.0, 2.6, 1.0]},
            {
                "label": "Baseline",
                "values": [41.2, 55.8, 33.1, 62.4],
                "errors": [1.8, 2.4, 2.9, 1.1],
            },
        ],
    },
    "barh": {
        "type": "barh",
        "title": "Which retriever finds the right passage",
        "xlabel": "Recall at 10 passages (%)",
        "annotate": True,
        "fmt": ".1f",
        "highlight": ["Hybrid + reranker (ours)"],
        "categories": [
            "Hybrid + reranker (ours)",
            "Late interaction",
            "Dense, fine-tuned",
            "Keywords + query expansion",
            "Dense, off the shelf",
            "Keywords only",
        ],
        "series": [{"label": "Recall", "values": [84.6, 79.2, 76.8, 68.3, 66.0, 58.7]}],
    },
    "line": {
        "type": "line",
        "title": "Validation accuracy during training",
        "xlabel": "Training step",
        "ylabel": "Validation accuracy (%)",
        "aspect": "2.1:1",
        "end_labels": True,
        "error_label": "Bands: ± 2 SD, 5 seeds",
        "series": [
            {
                "label": "Curriculum",
                "x": _STEPS,
                "values": _learning(71.5, 4.2, 1),
                "band": 2.0,
            },
            {
                "label": "Random order",
                "x": _STEPS,
                "values": _learning(63.5, 5.0, 2),
                "band": 2.4,
            },
            {
                "label": "Hard first",
                "x": _STEPS,
                "values": _learning(54.0, 6.5, 3),
                "band": 2.9,
            },
        ],
    },
    "scatter": {
        "type": "scatter",
        "title": "The judge pays for length",
        "xlabel": "Answer length (words)",
        "ylabel": "Judge score (1 to 10)",
        "aspect": "2:1",
        "fit": True,
        "series": [{"x": _WORDS, "values": _SCORES}],
    },
    "heatmap": {
        "type": "heatmap",
        "title": "Row-normalised confusion matrix",
        "xlabel": "Predicted topic",
        "ylabel": "True topic",
        "aspect": "2:1",
        "cbar_label": "Share of true topic",
        "row_labels": ["Maths", "Code", "Logic", "Reading"],
        "col_labels": ["Maths", "Code", "Logic", "Reading"],
        "matrix": [
            [0.86, 0.03, 0.09, 0.02],
            [0.05, 0.81, 0.09, 0.05],
            [0.24, 0.05, 0.65, 0.06],
            [0.02, 0.02, 0.07, 0.89],
        ],
    },
    "box": {
        "type": "box",
        "title": "Accuracy over 20 seeds",
        "highlight": ["Warm-up + clipping"],
        "ylabel": "Accuracy (%)",
        "aspect": "2:1",
        "series": [
            {
                "label": "No warm-up",
                "values": [
                    *(41.0, 38.2, 46.1, 43.9, 35.7, 47.3, 40.2, 44.6, 33.9, 48.8),
                    *(42.4, 39.5, 45.2, 36.8, 41.7, 43.1, 49.6, 37.4, 40.9, 44.0),
                ],
            },
            {
                "label": "Warm-up",
                "values": [
                    *(47.9, 46.2, 49.8, 48.5, 45.1, 50.4, 47.2, 48.9, 44.6, 51.0),
                    *(47.5, 46.8, 49.1, 45.9, 48.2, 47.7, 50.1, 46.5, 48.0, 49.3),
                ],
            },
            {
                "label": "Warm-up + clipping",
                "values": [
                    *(50.6, 49.9, 51.7, 50.9, 49.4, 52.1, 50.3, 51.2, 49.0, 52.4),
                    *(50.8, 50.1, 51.5, 49.7, 50.7, 51.0, 52.0, 50.0, 50.5, 51.3),
                ],
            },
        ],
    },
    "violin": {
        "type": "violin",
        "title": "Latency over 160 requests per system",
        "highlight": ["With cache (ours)"],
        "ylabel": "Latency (ms)",
        "aspect": "2:1",
        "series": [
            {"label": "With cache (ours)", "values": _samples("latency_ours", 160, 4)},
            {"label": "Without cache", "values": _samples("latency_baseline", 160, 3)},
        ],
    },
    "hist": {
        "type": "hist",
        "title": "Length of 400 sampled answers",
        "xlabel": "Answer length (tokens)",
        "ylabel": "Answers",
        "aspect": "2.1:1",
        "bins": 28,
        "mark": "median",
        "fmt": ".0f",
        "series": [{"label": "Answers", "values": _samples("response_tokens", 400, 11)}],
    },
    "ecdf": {
        "type": "ecdf",
        "title": "Time to first correct answer",
        "xlabel": "Time to the first correct answer (s)",
        "ylabel": "Share of problems solved",
        "aspect": "2:1",
        "series": [
            {"label": "Ours", "values": _samples("solve_seconds_ours", 80, 22)},
            {"label": "Baseline", "values": _samples("solve_seconds_baseline", 80, 21)},
        ],
    },
    "scaling": {
        "type": "scaling",
        "title": "Loss against parameter count",
        "xlabel": "Parameters",
        "ylabel": "Validation loss",
        "aspect": "2:1",
        # Carried at its default: the fitted power law IS the claim a
        # scaling plot makes, so a caller has to know it can be turned off.
        "fit": True,
        "series": [
            {
                "label": "Mixture of experts",
                "x": [1e7, 3e7, 1e8, 3e8, 1e9, 3e9],
                "values": [3.21, 2.82, 2.47, 2.18, 1.90, 1.69],
            },
            {
                "label": "Dense",
                "x": [1e7, 3e7, 1e8, 3e8, 1e9, 3e9],
                "values": [3.42, 3.11, 2.86, 2.59, 2.37, 2.18],
            },
        ],
    },
    "area": {
        "type": "area",
        "title": "Where the token budget goes",
        "xlabel": "Research round",
        "ylabel": "Tokens (millions)",
        "aspect": "2.1:1",
        "band_labels": True,
        "x": [1, 2, 3, 4, 5, 6],
        "series": [
            {"label": "Reading papers", "values": [2.1, 2.3, 2.0, 1.7, 1.5, 1.4]},
            {"label": "Experiments", "values": [0.9, 2.2, 3.8, 5.1, 6.0, 6.4]},
            {"label": "Checking claims", "values": [0.4, 0.6, 1.1, 1.9, 2.7, 3.3]},
        ],
    },
    "forest": {
        "type": "forest",
        "null_line": 0.0,
        "title": "What each component adds",
        "xlabel": "Change in accuracy when added (points)",
        "annotate": True,
        "fmt": ".1f",
        "sides": ["hurts", "helps"],
        "error_label": "95% interval",
        "categories": [
            "Retrieval",
            "Self-consistency",
            "Reranking",
            "Tool use",
            "Longer prompt",
        ],
        "series": [{"values": [8.4, 5.7, 3.1, 0.6, -2.3], "errors": [1.2, 1.4, 1.0, 1.1, 0.9]}],
    },
    "pareto": {
        "type": "pareto",
        "title": "Rounding keeps more than cutting at every size",
        "xlabel": "Memory of the shrunk model (GB)",
        "ylabel": "Accuracy (%)",
        "aspect": "2:1",
        "series": [
            # Most of these are DOMINATED — something smaller scores at least
            # as well — and the frontier steps past them. With a dozen named
            # choices take ``cost_quality``.
            {"label": "Weights rounded", **_shrunk_models(71.5, 34.0, 4)},
            {"label": "Weights cut out", **_shrunk_models(68.0, 52.0, 9)},
        ],
    },
    "panel": {
        "type": "panel",
        "panel_labels": True,
        "title": "Method comparison overview",
        "aspect": "3:2",
        "ncols": 2,
        "panels": [
            {
                "type": "bar",
                "title": "Better on every test",
                "ylabel": "Accuracy (%)",
                "error_label": "Error bars: ± 2 SD, 5 seeds",
                "categories": ["ARC", "GSM8K", "MMLU"],
                "series": [
                    {"label": "Ours", "values": [48.9, 67.3, 68.1], "errors": [2.4, 2.0, 1.6]},
                    {"label": "Baseline", "values": [41.2, 55.8, 62.4], "errors": [2.8, 2.4, 1.7]},
                ],
            },
            {
                "type": "line",
                "title": "Ahead from the start",
                "xlabel": "Epoch",
                "ylabel": "Accuracy (%)",
                "error_label": "Bands: ± 2 SD, 5 seeds",
                "series": [
                    {
                        "label": "Ours",
                        "x": [1, 2, 3, 4, 5, 6],
                        "values": [38.4, 53.6, 61.2, 65.3, 67.1, 68.1],
                        "band": [3.6, 3.1, 2.6, 2.2, 1.9, 1.6],
                    },
                    {
                        "label": "Baseline",
                        "x": [1, 2, 3, 4, 5, 6],
                        "values": [27.5, 42.8, 52.0, 57.6, 60.9, 62.4],
                        "band": [3.9, 3.4, 2.8, 2.3, 2.0, 1.7],
                    },
                ],
            },
            {
                "type": "scatter",
                "title": "The judge pays for length",
                "xlabel": "Answer length (words)",
                "ylabel": "Judge score",
                "fit": True,
                "series": [{"x": _WORDS[:32], "values": _SCORES[:32]}],
            },
            {
                "type": "heatmap",
                "title": "Logic is read as maths",
                "xlabel": "Read as",
                "ylabel": "True topic",
                "row_labels": ["Maths", "Code", "Logic"],
                "col_labels": ["Maths", "Code", "Logic"],
                "matrix": [[0.87, 0.04, 0.09], [0.05, 0.85, 0.10], [0.24, 0.07, 0.69]],
                # The colour axis is an axis: 0.86 means nothing until the bar
                # says what it counts. The standalone ``heatmap`` example has
                # carried this since it was written; the panel copy dropped it,
                # and the examples are what an agent copies.
                "cbar_label": "Share of true topic",
            },
        ],
    },
}
