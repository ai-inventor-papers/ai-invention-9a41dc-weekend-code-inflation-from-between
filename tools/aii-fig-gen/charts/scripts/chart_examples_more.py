"""A complete, runnable spec for each chart type of ``chart_renderers_more.py``.

Samples of more than a handful of numbers come from a seeded generator, not
from a pasted list, so ``--example`` prints the same spec every time and the
file stays short enough to read.
"""

from __future__ import annotations

import numpy as np

_SWARM_N = 60
_WORDINGS = 96
_JOINT_N = 180
_SPLOM_N = 60


def _rounded(values, digits: int = 2) -> list[float]:
    return [round(float(v), digits) for v in values]


def _first_token_waits(seed: int = 11) -> list[dict]:
    """Waiting time by server load, for ``beeswarm``: the tail grows before the middle does."""
    rng = np.random.default_rng(seed)
    groups = []
    for label, typical, spread in (
        ("Quiet", 0.42, 0.14),
        ("Normal", 0.5, 0.2),
        ("Busy", 0.66, 0.34),
        ("Peak", 1.05, 0.44),
    ):
        waits = typical * np.exp(rng.normal(0.0, spread, _SWARM_N))
        groups.append({"label": label, "values": _rounded(waits, 3)})
    return groups


#: Changes to a prompt that matter in the example below: ten harm, three help.
_HARM = (
    "No examples",
    "One-word answer",
    "Answer first",
    "Play a pirate",
    "Shuffled steps",
    "All in capitals",
    "Reply in JSON",
    "Tight word limit",
    "No task title",
    "Urgent tone",
)
_HELP = ("Two examples", "Check your answer", "Plan first")


def _wording_screen(seed: int = 5) -> dict:
    """Every small change to a prompt tried in turn, for ``volcano``: a few matter."""
    rng = np.random.default_rng(seed)
    names = [f"Wording {k + 1}" for k in range(_WORDINGS)]
    effect = rng.normal(0.0, 0.7, _WORDINGS)
    strong = rng.choice(_WORDINGS, len(_HARM) + len(_HELP), replace=False)
    effect[strong[:10]] = -rng.uniform(2.3, 6.4, 10)
    effect[strong[10:]] = rng.uniform(2.2, 3.6, 3)
    for place, name in zip(strong, (*_HARM, *_HELP), strict=True):
        names[place] = name
    z = np.abs(effect) * 0.78 + np.abs(rng.normal(0.0, 0.55, _WORDINGS))
    p = np.clip(10 ** -(0.05 + 0.62 * z + 0.055 * z**2), 1e-9, 1.0)
    return {"x": _rounded(effect), "values": [float(f"{v:.3g}") for v in p], "labels": names}


def _confidence_and_length(seed: int = 21) -> list[dict]:
    """Right and wrong answers, for ``joint``: equally confident, unequally long."""
    rng = np.random.default_rng(seed)
    groups = []
    for label, middle, spread in (("Right answers", 210, 0.3), ("Wrong answers", 430, 0.32)):
        confidence = 100 - rng.gamma(3.0, 5.2, _JOINT_N)
        length = middle * np.exp(rng.normal(0.0, spread, _JOINT_N))
        groups.append(
            {
                "label": label,
                "x": _rounded(confidence.clip(40, 100), 1),
                "values": _rounded(length, 0),
            }
        )
    return groups


def _model_table(seed: int = 4) -> tuple[list[dict], list[str]]:
    """Small and large models, for ``splom``: two clusters that look like one trend."""
    rng = np.random.default_rng(seed)
    large = np.arange(_SPLOM_N) >= _SPLOM_N * 0.6
    size = np.where(large, rng.normal(72, 9, _SPLOM_N), rng.normal(13, 4, _SPLOM_N)).clip(3)
    accuracy = np.where(large, 71, 57) + rng.normal(0, 2.4, _SPLOM_N)
    latency = np.where(large, 2.3, 0.7) + rng.normal(0, 0.2, _SPLOM_N)
    price = np.where(large, 6.0, 1.6) + 0.05 * size + rng.normal(0, 0.7, _SPLOM_N)
    columns = [
        {"label": "Size (B)", "values": _rounded(size, 1)},
        {"label": "Accuracy (%)", "values": _rounded(accuracy, 1)},
        {"label": "Latency (s)", "values": _rounded(latency.clip(0.2))},
        {"label": "Cost (USD)", "values": _rounded(price.clip(0.3))},
    ]
    return columns, ["Large models" if big else "Small models" for big in large]


def _seeds_near_a_ceiling(seed: int = 9) -> dict:
    """200 training runs, for ``fan``: some start late, and none can pass 100%."""
    rng = np.random.default_rng(seed)
    steps = np.arange(0, 41, 2)
    start = 8 + rng.gamma(2.2, 3.2, 200)
    pace = rng.normal(3.4, 0.5, 200).clip(1.8)
    top = 96 - rng.gamma(1.6, 1.5, 200)
    runs = 24 + (top - 24)[:, None] / (
        1 + np.exp(-(steps[None, :] - start[:, None]) / pace[:, None])
    )
    runs += rng.normal(0, 0.4, runs.shape)
    return {
        "label": "Median of 200 runs",
        "x": [int(s) for s in steps],
        "values": _rounded(np.percentile(runs, 50, axis=0), 1),
        "bands": [
            {
                "level": level,
                "lower": _rounded(np.percentile(runs, 50 - level / 2, axis=0), 1),
                "upper": _rounded(np.percentile(runs, 50 + level / 2, axis=0), 1),
            }
            for level in (50, 80, 95)
        ],
    }


_SPLOM_SERIES, _SPLOM_GROUPS = _model_table()

MORE_EXAMPLES: dict[str, dict] = {
    "beeswarm": {
        "type": "beeswarm",
        "title": f"Wait for the first token by server load (n = {_SWARM_N} each)",
        "xlabel": "Server load",
        "ylabel": "Wait for first token (s)",
        "series": _first_token_waits(),
    },
    "volcano": {
        "type": "volcano",
        "title": f"Effect of one change to the prompt ({_WORDINGS} changes tried)",
        "xlabel": "Change in accuracy (points)",
        "alpha": 0.01,
        "min_effect": 2.0,
        "unit": " points",
        "higher_is_better": True,
        "series": [_wording_screen()],
    },
    "seqheat": {
        "type": "seqheat",
        "title": "Which words make the model say “Rome”",
        "tokens": [
            "The",
            " Eiffel",
            " Tower",
            " stands",
            " in",
            " Paris",
            ",",
            " the",
            " capital",
            " of",
            " France",
            ".",
            " The",
            " Colosseum",
            " stands",
            " in",
            " the",
            " capital",
            " of",
            " Italy",
            ",",
        ],
        "values": [
            0.02,
            -0.16,
            -0.05,
            0.08,
            0.05,
            -0.34,
            0.01,
            0.03,
            0.27,
            0.05,
            -0.29,
            0.0,
            0.02,
            0.92,
            0.12,
            0.1,
            0.04,
            0.45,
            0.11,
            0.81,
            0.03,
        ],
        "diverging": True,
        "next_token": "Rome",
        "top_values": 3,
        "low_label": "speaks against “Rome”",
        "high_label": "speaks for “Rome”",
        "cbar_label": "Attribution",
    },
    "fan": {
        "type": "fan",
        "title": "Accuracy during training, 200 runs",
        "xlabel": "Training step (thousands)",
        "ylabel": "Accuracy (%)",
        "series": [_seeds_near_a_ceiling()],
    },
    "splom": {
        "type": "splom",
        "title": f"Four measures of a model, pair by pair (n = {_SPLOM_N} models)",
        "groups": _SPLOM_GROUPS,
        "series": _SPLOM_SERIES,
    },
    "joint": {
        "type": "joint",
        "title": f"Answer length against stated confidence (n = {_JOINT_N} each)",
        "xlabel": "Stated confidence (%)",
        "ylabel": "Answer length (tokens)",
        "series": _confidence_and_length(),
    },
    "bump": {
        "type": "bump",
        "title": "Leaderboard position across six releases",
        "xlabel": "Release",
        "periods": ["v1", "v2", "v3", "v4", "v5", "v6"],
        "higher_is_better": True,
        "highlight": "Ours",
        "series": [
            {"label": "Ours", "values": [61, 66, 74, 78, 84, 88]},
            {"label": "Model A", "values": [72, 73, 73.5, 74, 75, 76]},
            {"label": "Model B", "values": [64, 74, 72, 73, 79, 81]},
            {"label": "Model C", "values": [55, 60, 66, 79, 77, 77.5]},
            {"label": "Model D", "values": [50, 52, 54, 55, 56, 57]},
        ],
    },
}
