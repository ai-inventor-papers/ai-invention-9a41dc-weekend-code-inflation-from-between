"""A complete, runnable spec for each chart type of ``chart_renderers_dist.py``.

Samples of more than a handful of numbers come from a seeded generator, not
from a pasted list: at one number a line they made this file three times its
size, and ``--example`` still prints the same spec every time.
"""

from __future__ import annotations

import numpy as np

_HEXBIN_N = 2400


def _latency_trace(n: int = _HEXBIN_N, seed: int = 7) -> tuple[list[float], list[float]]:
    """Prompt length against end-to-end latency, for the ``hexbin`` example.

    ``hexbin`` is only the right chart past a couple of thousand points, so an
    example small enough to paste would demonstrate the wrong tool.
    """
    rng = np.random.default_rng(seed)
    # Gamma, so prompt length has the long right tail that real traffic has.
    tokens = rng.gamma(shape=2.0, scale=520.0, size=n)
    # Latency grows with length, and so does its spread — the pattern a
    # density plot shows and a scatter of this size hides.
    latency = 180.0 + 0.42 * tokens + rng.normal(0.0, 60.0 + 0.05 * tokens)
    return [round(v, 1) for v in tokens], [round(v, 1) for v in latency.clip(min=20.0)]


def _answer_lengths(seed: int = 3) -> list[dict]:
    """Answer length by kind of request, for ``ridgeline``.

    The last group has two humps, a short snippet or a whole file: a shape
    that a mean, a bar or a box would hide, which is what the type is for.
    """
    rng = np.random.default_rng(seed)
    groups = [
        {"label": label, "values": rng.normal(centre, spread, 160)}
        for label, centre, spread in (
            ("Look up a fact", 105, 24),
            ("Compare two things", 190, 34),
            ("Explain a result", 265, 42),
            ("Summarise a paper", 330, 38),
        )
    ]
    code = np.concatenate([rng.normal(150, 26, 88), rng.normal(430, 36, 72)])
    groups.append({"label": "Write code", "values": code})
    return [{**g, "values": [round(float(v), 1) for v in g["values"]]} for g in groups]


def _loss_surface() -> tuple[list[float], list[float], list[list[float]]]:
    """Validation loss over learning rate and weight decay, for ``contour``."""
    rate, decay = np.logspace(-5, -2, 25), np.logspace(-3, -0.5, 17)
    u, v = np.meshgrid(np.log10(rate) + 3.4, np.log10(decay) + 1.6)
    # Too large a rate hurts faster than too small a one, and a large rate
    # wants less decay: a tilted, lopsided bowl.
    loss = 2.28 + 0.55 * u**2 + 0.1 * np.clip(u, 0, None) ** 3 + 0.42 * v**2 + 0.36 * u * v
    grid = [[round(float(cell), 3) for cell in row] for row in loss]
    return [round(float(r), 8) for r in rate], [round(float(d), 6) for d in decay], grid


_HEXBIN_X, _HEXBIN_Y = _latency_trace()
_CONTOUR_X, _CONTOUR_Y, _CONTOUR_Z = _loss_surface()

DIST_EXAMPLES: dict[str, dict] = {
    "ridgeline": {
        "type": "ridgeline",
        "title": "Answer length by kind of request",
        "xlabel": "Answer length (tokens)",
        "medians": True,
        "highlight": "Write code",
        # Silverman's rule takes the two humps for one wide one and flattens both.
        "bandwidth": 13,
        "series": _answer_lengths(),
    },
    "strip": {
        "type": "strip",
        "title": "Tasks solved as parts are taken out, 8 seeds each",
        "ylabel": "Tasks solved (%)",
        "highlight": "Full agent",
        "series": [
            {"label": "Full agent", "values": [58.4, 62.8, 60.9, 63.4, 57.3, 60.4, 59.0, 58.9]},
            {"label": "No test runs", "values": [52.4, 46.9, 48.2, 51.7, 45.7, 53.0, 50.5, 47.6]},
            {"label": "No code search", "values": [41.1, 42.0, 43.1, 38.8, 44.4, 40.1, 39.6, 41.8]},
            {"label": "Model alone", "values": [29.0, 30.1, 27.4, 31.1, 26.8, 32.3, 28.7, 29.5]},
        ],
    },
    "bubble": {
        "type": "bubble",
        "title": "Success against cost, area = parameters",
        "xlabel": "Cost per 1,000 tasks (USD)",
        "ylabel": "Tasks solved (%)",
        "size_label": "Parameters (billion)",
        "series": [
            {
                "label": "Dense",
                "x": [1.2, 2.6, 8.1, 19.4],
                "values": [38.4, 46.1, 54.2, 61.0],
                "sizes": [7, 13, 34, 70],
                "categories": ["7B", "13B", "34B", "70B"],
            },
            {
                "label": "Mixture of experts",
                "x": [3.4, 9.6, 21.8],
                "values": [55.8, 66.3, 72.4],
                "sizes": [47, 141, 300],
                "categories": ["47B", "141B", "300B"],
            },
        ],
    },
    "hexbin": {
        "type": "hexbin",
        "title": f"Latency against prompt length ({_HEXBIN_N} requests)",
        "xlabel": "Prompt length (tokens)",
        "ylabel": "Latency (ms)",
        "cbar_label": "Requests per cell",
        "log_counts": True,
        "trend": True,
        "gridsize": 34,
        "series": [{"x": _HEXBIN_X, "values": _HEXBIN_Y}],
    },
    "contour": {
        "type": "contour",
        "title": "Validation loss over learning rate and weight decay",
        "xlabel": "Learning rate",
        "ylabel": "Weight decay",
        "cbar_label": "Validation loss",
        "logx": True,
        "logy": True,
        "mark": "min",
        "x": _CONTOUR_X,
        "y": _CONTOUR_Y,
        "z": _CONTOUR_Z,
    },
    "corr": {
        "type": "corr",
        "title": "Correlations between measures of a run (n = 480 runs)",
        "aspect": "5:4",
        "lower_only": True,
        "labels": ["Accuracy", "Pass@1", "Length", "Tool calls", "Latency", "Cost", "Refusals"],
        "cbar_label": "Pearson r",
        "matrix": [
            [1.0, 0.81, 0.34, 0.29, 0.11, 0.18, -0.62],
            [0.81, 1.0, 0.27, 0.36, 0.14, 0.24, -0.55],
            [0.34, 0.27, 1.0, 0.58, 0.77, 0.83, -0.09],
            [0.29, 0.36, 0.58, 1.0, 0.64, 0.71, -0.13],
            [0.11, 0.14, 0.77, 0.64, 1.0, 0.89, 0.05],
            [0.18, 0.24, 0.83, 0.71, 0.89, 1.0, 0.02],
            [-0.62, -0.55, -0.09, -0.13, 0.05, 0.02, 1.0],
        ],
    },
    "sankey": {
        "type": "sankey",
        "title": "Where the 120 M-token pipeline budget goes",
        "unit": " million",
        "value_format": "%g",
        "stages": [
            {
                "label": "Retrieval",
                "flows": [120, -78, -42],
                "labels": ["Tokens read", "Passed filter", "Filtered out"],
                "orientations": [0, 0, 1],
            },
            {
                "label": "Reasoning",
                "flows": [78, -55, -23],
                "labels": ["", "Answered", "No answer"],
                "orientations": [0, 0, -1],
                "prior": 0,
                "connect": [1, 0],
            },
            {
                "label": "Checking",
                "flows": [55, -47, -8],
                "labels": ["", "Confirmed", "Rejected"],
                "orientations": [0, 0, 1],
                "prior": 1,
                "connect": [1, 0],
            },
        ],
    },
    "timeline": {
        "type": "timeline",
        "title": "Experiment schedule, submission cycle",
        "xlabel": "Days from project start",
        "marker": 84,
        "marker_label": "Submission",
        "tasks": [
            {"label": "Collect corpus", "start": 0, "end": 18, "group": "Data"},
            {"label": "Annotate", "start": 12, "end": 34, "group": "Data"},
            {"label": "Pretrain", "start": 20, "end": 52, "group": "Training"},
            {"label": "Tune on tasks", "start": 48, "end": 61, "group": "Training"},
            {"label": "Tune on feedback", "start": 58, "end": 72, "group": "Training"},
            {"label": "Benchmarks", "start": 62, "end": 78, "group": "Evaluation"},
            {"label": "Ablations", "start": 66, "end": 81, "group": "Evaluation"},
            {"label": "Human study", "start": 70, "end": 80, "group": "Evaluation"},
            {"label": "Write paper", "start": 64, "end": 84, "group": "Writing"},
        ],
    },
}
