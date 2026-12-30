"""A complete, runnable spec for each chart type of ``chart_renderers_ml.py``.

Invented results. Long series (a training curve, the points of a map) come from
short seeded formulas, so the file stays readable and ``--example`` prints the
same numbers every time.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

#: Small invented pictures for ``picture_rows``: two scenes, four versions of each.
_PICTURES = Path(__file__).resolve().parent.parent / "assets" / "pictures"


def _bump(centre: float, width: float, peak: float, floor: float) -> list[float]:
    """A dose response over eight doses: it rises, then the model breaks."""
    doses = [0.25, 0.5, 1, 2, 4, 8, 16, 32]
    return [
        round(floor + peak * math.exp(-((math.log2(d) - centre) ** 2) / (2 * width**2)), 1)
        for d in doses
    ]


def _cell(title: str, centre: float, width: float, peak: float) -> dict:
    values = _bump(centre, width, peak, 3)
    return {
        "title": title,
        "series": [
            {
                "label": "refusal direction",
                "values": values,
                "errors": [round(min(v, 100 - v) * 0.2 + 0.5, 1) for v in values],
            },
            {"label": "random direction", "values": _bump(3.2, 1.0, 5, 2)},
            {"label": "prompt only", "values": [round(peak * 0.3 + 4, 1)] * 8},
        ],
    }


def _training() -> dict:
    """Loss, learning rate and test score of one run, with a jump when data changes."""
    rng = random.Random(7)
    steps = list(range(0, 60_001, 250))
    loss, rate = [], []
    for s in steps:
        base = 1.05 + 2.6 * math.exp(-s / 5200)
        if s >= 34_000:
            base -= 0.32 * (1 - math.exp(-(s - 34_000) / 3500))
        if s >= 50_000:
            base -= 0.10 * (1 - math.exp(-(s - 50_000) / 1200))
        loss.append(round(base + rng.gauss(0, 0.09), 3))
        rate.append(round(3 * min(1, s / 3000) * (1 if s < 50_000 else 0.1), 3))
    tests = list(range(0, 60_001, 5000))
    ours = [2, 11, 19, 25, 29, 31, 32, 40, 47, 51, 53, 61, 63]
    held = [2, 10, 17, 22, 25, 27, 28, 28, 29, 29, 29, 30, 30]
    return {
        "type": "shared_x",
        "title": "One training run",
        "xlabel": "Training step",
        "x": steps,
        "events": [
            {"x": 34_000, "label": "code data added"},
            {"x": 50_000, "label": "rate cut to a tenth"},
        ],
        "rows": [
            {
                "ylabel": "Training loss",
                "height": 1.3,
                "series": [{"values": loss, "smooth": 15}],
            },
            {
                "ylabel": "Learning rate (10⁻⁴)",
                "height": 0.7,
                "series": [{"values": rate}],
            },
            {
                "ylabel": "Solved (%)",
                "height": 1.3,
                "series": [
                    {"label": "seen tasks", "x": tests, "values": ours},
                    {"label": "new tasks", "x": tests, "values": held},
                ],
            },
        ],
    }


def _cloud(seed: int, label: str, centre: tuple[float, float], spread: float, n: int) -> dict:
    rng = random.Random(seed)
    tilt = rng.uniform(-0.8, 0.8)
    x, y = [], []
    for _ in range(n):
        a, b = rng.gauss(0, spread), rng.gauss(0, spread * 0.6)
        x.append(round(centre[0] + a, 2))
        y.append(round(centre[1] + tilt * a + b, 2))
    return {"label": label, "x": x, "values": y}


def _rater(truth: str, seed: int, slips: float) -> list[int]:
    """Scores 1 to 5 that follow ``truth`` with some steps up or down."""
    rng = random.Random(seed)
    return [
        min(5, max(1, int(t) + (rng.choice([-1, 1, 1, 2]) if rng.random() < slips else 0)))
        for t in truth
    ]


_TRUTH = "4521334251433254512342531425334152435125341243512354231452334125412345321453"

_LENS_WORDS = [
    ["of", "the", "of", "the", "the"],
    ["of", "the", "a", "own", "a"],
    ["a", "the", "a", "way", "the"],
    ["a", "the", "own", "way", "river"],
    ["the", "a", "center", "of", "France"],
    ["the", "the", "center", "of", "France"],
    ["located", "the", "center", "of", "France"],
    ["located", "the", "center", "of", "Paris"],
    ["located", "the", "city", "of", "Paris"],
    ["located", "the", "heart", "of", "Paris"],
]
_LENS_CHANCE = [
    [0.05, 0.06, 0.03, 0.05, 0.03],
    [0.07, 0.09, 0.05, 0.08, 0.04],
    [0.11, 0.10, 0.09, 0.12, 0.05],
    [0.13, 0.16, 0.12, 0.13, 0.07],
    [0.14, 0.18, 0.13, 0.21, 0.16],
    [0.15, 0.21, 0.15, 0.32, 0.29],
    [0.18, 0.24, 0.17, 0.44, 0.38],
    [0.22, 0.29, 0.19, 0.58, 0.61],
    [0.24, 0.36, 0.21, 0.71, 0.86],
    [0.27, 0.41, 0.22, 0.80, 0.93],
]


def _regimes(rows: list[str]) -> list[list[str | None]]:
    """A sweep written as one letter per run: rule, memorizes, nothing, x for a failed run."""
    kinds = {"r": "learns the rule", "m": "only memorizes", "n": "learns nothing", "x": None}
    return [[kinds[run] for run in row] for row in rows]


_REGIMES = _regimes(
    [
        "nnmmmmmnxx",
        "nmmmmmmnnx",
        "nmmmmmmnnx",
        "nmmmrrmnnx",
        "nmmrrrmnnx",
        "nmrrrrrnnx",
        "nmrrrrrnnn",
        "nrrrrrrnnn",
    ]
)


def _steps(text: str) -> list[str]:
    """``"rrsew"`` as kinds of step: read, search, edit, run tests, write notes."""
    names = {"r": "read", "s": "search", "e": "edit", "t": "test", "p": "plan"}
    return [names[c] for c in text]


def _measured(seed: int, slope: float, shift: float, noise: float) -> dict:
    """Band gaps of 160 crystals and a model's predictions, some way off."""
    chance, rng = random.Random(3), random.Random(seed)
    x = [round(min(7.8, 0.3 + chance.gammavariate(2.2, 1.15)), 2) for _ in range(160)]
    return {"x": x, "values": [round(shift + slope * v + rng.gauss(0, noise), 2) for v in x]}


def _people(seed: int, centre: float, spread: float, low: float, high: float) -> list[float]:
    """One input's value for 300 people."""
    rng = random.Random(seed)
    return [round(min(high, max(low, rng.gauss(centre, spread))), 1) for _ in range(300)]


def _task_scores() -> tuple[list[float], dict[str, list[float]]]:
    """Scores on 48 data sets: ours, and five rivals from far behind to level."""
    rng = random.Random(12)
    level = [rng.uniform(62, 93) for _ in range(48)]
    ours = [round(v + rng.gauss(0, 0.8), 1) for v in level]
    behind = {
        "Boosted trees": (0.3, 1.5),
        "Tuned network": (0.9, 1.5),
        "Random forest": (1.4, 1.5),
        "Plain network": (3.0, 2.6),
        "Linear model": (5.5, 4.0),
    }
    rivals = {
        name: [round(v - gap + rng.gauss(0, spread), 1) for v in level]
        for name, (gap, spread) in behind.items()
    }
    return ours, rivals


_OURS, _RIVALS = _task_scores()


ML_EXAMPLES: dict[str, dict] = {
    "small_multiples": {
        "type": "small_multiples",
        "title": "Steering strength on six models",
        "xlabel": "Steering strength (share of the state's norm, %)",
        "ylabel": "Requests refused (%)",
        "x": [0.25, 0.5, 1, 2, 4, 8, 16, 32],
        "logx": True,
        "highlight": "refusal direction",
        "error_label": "± 2 standard deviations",
        "cells": [
            _cell("Model A, 2B", 1.6, 1.1, 88),
            _cell("Model A, 9B", 2.0, 1.2, 93),
            _cell("Model A, 27B", 2.6, 1.1, 90),
            _cell("Model B, 8B", 2.3, 0.9, 61),
            _cell("Model B, 32B", 3.0, 0.8, 42),
            _cell("Model C, 12B", 3.1, 0.8, 14),
        ],
    },
    "shared_x": _training(),
    "cost_quality": {
        "type": "cost_quality",
        "title": "What an answer costs and how often it is right",
        "xlabel": "Cost per 1,000 questions (US$)",
        "ylabel": "Questions answered correctly (%)",
        "highlight": "Ours",
        "series": [
            {"label": "Small 4B", "x": [0.4], "values": [41.0]},
            {"label": "Small 9B", "x": [1.1], "values": [49.5]},
            {"label": "Open 32B", "x": [3.6], "values": [55.0]},
            {
                "label": "Ours",
                "x": [1.9, 4.8, 12],
                "values": [58.2, 67.9, 72.6],
                "point_labels": ["1 try", "4 tries", "16 tries"],
            },
            {
                "label": "Closed M",
                "x": [7, 16, 40],
                "values": [57.5, 64.8, 70.1],
                "point_labels": ["low", "mid", "high"],
            },
            {
                "label": "Closed L",
                "x": [30, 75, 190],
                "values": [66.0, 74.9, 78.3],
                "point_labels": ["low", "mid", "high"],
            },
        ],
    },
    "win_matrix": {
        "type": "win_matrix",
        "title": "Head-to-head comparisons of six assistants",
        "xlabel": "wins against (% of 400 comparisons)",
        "categories": ["Base 8B", "Tuned 8B", "Ours 8B", "Open 32B", "Open 70B", "Closed M"],
        "highlight": "Ours 8B",
        "matrix": [
            [None, 24, 15, 19, 12, 9],
            [73, None, 36, 45, 33, 28],
            [82, 61, None, 58, 49, 44],
            [78, 52, 39, None, 38, 31],
            [86, 64, 47, 59, None, 63],
            [89, 69, 53, 66, 35, None],
        ],
    },
    "judge_agreement": {
        "type": "judge_agreement",
        "title": "May a model score the essays?",
        "measure": "weighted_kappa",
        "raters": [
            {"label": "Teacher 1", "human": True, "ratings": _rater(_TRUTH, 1, 0.24)},
            {"label": "Teacher 2", "human": True, "ratings": _rater(_TRUTH, 2, 0.30)},
            {"label": "Teacher 3", "human": True, "ratings": _rater(_TRUTH, 5, 0.36)},
            {"label": "Closed L, with rubric", "ratings": _rater(_TRUTH, 11, 0.26)},
            {"label": "Closed L, no rubric", "ratings": _rater(_TRUTH, 12, 0.62)},
            {"label": "Open 70B, with rubric", "ratings": _rater(_TRUTH, 23, 0.55)},
            {"label": "Open 8B, with rubric", "ratings": _rater(_TRUTH, 14, 0.86)},
            {"label": "Word count alone", "ratings": _rater(_TRUTH[::-1], 15, 0.55)},
        ],
    },
    "error_kinds": {
        "type": "error_kinds",
        "title": "Where the answers go wrong",
        "xlabel": "% of the 200 questions",
        "categories": ["Base 8B", "Tuned 8B", "Ours 8B", "Open 70B", "Closed M"],
        "total": 200,
        "series": [
            {"label": "Misread the question", "values": [38, 14, 11, 12, 6]},
            {"label": "Wrong plan", "values": [31, 27, 12, 21, 13]},
            {"label": "Slip in the arithmetic", "values": [22, 33, 9, 16, 7]},
            {"label": "Stopped too early", "values": [17, 9, 21, 4, 3]},
            {"label": "Right, but badly written", "values": [6, 8, 7, 5, 18]},
        ],
    },
    "ablation": {
        "type": "ablation",
        "title": "What each part adds",
        "xlabel": "Tasks solved (%)",
        "error_label": "± 2 standard deviations over 5 seeds",
        "full": {"label": "Full system", "value": 71.4, "error": 1.3},
        "parts": [
            {"label": "without the plan step", "value": 58.9, "error": 1.9},
            {"label": "without running tests", "value": 62.7, "error": 1.6},
            {"label": "without file search", "value": 66.8, "error": 1.5},
            {"label": "without earlier notes", "value": 69.0, "error": 1.4},
            {"label": "without the style guide", "value": 71.1, "error": 1.5},
            {"label": "without the retry limit", "value": 72.0, "error": 1.8},
        ],
    },
    "above_noise": {
        "type": "above_noise",
        "title": "Can the property be read from the state?",
        "xlabel": "Balanced accuracy of the probe (%)",
        "chance_label": "95 % of runs with shuffled labels",
        "categories": [
            "Tense",
            "Number",
            "Speaker's mood",
            "Topic",
            "Language",
            "Author's age",
            "Word order",
            "Is it a question?",
            "True or false",
            "Next speaker",
        ],
        "values": [84, 79, 58, 91, 97, 53, 66, 88, 71, 55],
        "chance": [
            [46, 54],
            [45, 55],
            [38, 62],
            [44, 56],
            [47, 53],
            [36, 64],
            [43, 57],
            [46, 54],
            [41, 59],
            [40, 60],
        ],
    },
    "logit_lens": {
        "type": "logit_lens",
        "title": "Where the answer appears",
        "xlabel": "Input up to this word",
        "ylabel": "Layer",
        "tokens": ["… Tower", "is", "in the", "city", "of"],
        "layers": ["1", "4", "8", "12", "16", "20", "24", "28", "31", "32"],
        "answer": "Paris",
        "top": _LENS_WORDS,
        "prob": _LENS_CHANCE,
    },
    "agent_steps": {
        "type": "agent_steps",
        "title": "Eight runs on one repair task",
        "xlabel": "Step",
        "kinds": ["plan", "read", "search", "edit", "test"],
        "highlight": ["edit", "test", "plan"],
        "runs": [
            {
                "group": "Ours, with a plan",
                "steps": _steps("psrretet"),
                "outcome": "fixed",
                "solved": True,
            },
            {
                "group": "Ours, with a plan",
                "steps": _steps("psrrettretpet"),
                "outcome": "fixed",
                "solved": True,
            },
            {
                "group": "Ours, with a plan",
                "steps": _steps("prsretetret"),
                "outcome": "fixed",
                "solved": True,
            },
            {
                "group": "Ours, with a plan",
                "steps": _steps("psrretetetetetptet"),
                "outcome": "test still fails",
                "solved": False,
            },
            {
                "group": "Without a plan",
                "steps": _steps("rrsrrsrreet"),
                "outcome": "fixed",
                "solved": True,
            },
            {
                "group": "Without a plan",
                "steps": _steps("rrrsrrsrrsrrsrrsrrrsrr"),
                "outcome": "ran out of steps",
                "solved": False,
            },
            {
                "group": "Without a plan",
                "steps": _steps("rseeereeereeseeeree"),
                "outcome": "wrong file",
                "solved": False,
            },
            {
                "group": "Without a plan",
                "steps": _steps("rrssrrssrreeseerrs"),
                "outcome": "gave up",
                "solved": False,
            },
        ],
    },
    "embedding_map": {
        "type": "embedding_map",
        "title": "Reports by topic",
        "xlabel": "First direction (31 % of the variance)",
        "ylabel": "Second direction (17 %)",
        "highlight": ["Battery", "Charger", "Screen"],
        "series": [
            _cloud(1, "Battery", (-6.0, 3.6), 1.1, 90),
            _cloud(2, "Charger", (-2.4, 4.9), 0.9, 70),
            _cloud(3, "Screen", (5.4, 2.6), 1.2, 90),
            _cloud(4, "Delivery", (3.6, -4.2), 1.3, 80),
            _cloud(5, "Returns", (-1.2, -4.4), 1.2, 70),
            _cloud(6, "Sound", (0.8, 0.2), 1.0, 60),
        ],
        "marks": [{"label": "“gets hot at night”", "x": -4.0, "y": 3.7}],
    },
    "regime_map": {
        "type": "regime_map",
        "x": [0.0001, 0.0002, 0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1],
        "y": [10, 20, 30, 40, 50, 60, 70, 80],
        "regimes": ["learns the rule", "only memorizes", "learns nothing"],
        "matrix": _REGIMES,
        "failed_label": "loss became infinite",
        "highlight": "learns the rule",
        "marks": [{"x": 0.001, "y": 50, "label": "used in the paper"}],
        "xlabel": "Learning rate",
        "ylabel": "Pairs seen in training (%)",
    },
    "token_links": {
        "type": "token_links",
        "title": "What the word “it” looks at",
        "tokens": [
            "The",
            "trophy",
            "did",
            "not",
            "fit",
            "in",
            "the",
            "case",
            "because",
            "it",
            "was",
            "too",
            "big",
        ],
        "focus": 9,
        "weight_label": "Numbers: share of attention from “it”",
        "links": [
            {"from": 9, "to": 1, "weight": 0.61},
            {"from": 9, "to": 7, "weight": 0.14},
            {"from": 9, "to": 12, "weight": 0.11},
            {"from": 4, "to": 1, "weight": 0.32},
            {"from": 4, "to": 7, "weight": 0.27},
        ],
    },
    "picture_rows": {
        "type": "picture_rows",
        "title": "Noise taken out of microscope pictures",
        "columns": ["Input", "Truth", "Baseline", "Ours"],
        "highlight": "Ours",
        "rows": ["Cells", "Fibres"],
        "pictures": [
            [
                str(_PICTURES / f"{scene}-{kind}.jpg")
                for kind in ("input", "truth", "baseline", "ours")
            ]
            for scene in ("cells", "fibres")
        ],
        "detail": [[0.36, 0.30, 0.66, 0.52], [0.36, 0.42, 0.66, 0.64]],
        "scores": [[14.8, None, 20.9, 32.1], [14.8, None, 16.1, 25.1]],
        "score_label": "PSNR (dB)",
    },
    "parity": {
        "type": "parity",
        "title": "Band gaps of crystals never seen in training",
        "xlabel": "Measured band gap (eV)",
        "ylabel": "Predicted band gap (eV)",
        "unit": "eV",
        "tolerance": 0.3,
        "series": [
            {"label": "Ours", **_measured(21, 0.98, 0.04, 0.24)},
            {"label": "Baseline", **_measured(22, 0.74, 0.42, 0.42)},
        ],
    },
    "input_effect": {
        "type": "input_effect",
        "title": "What drives the predicted risk",
        "effect_label": "Risk change (points)",
        "influence_label": "Mean change (points)",
        "error_label": "± 2 standard deviations over 20 refits",
        "inputs": [
            {"label": "Blood pressure", "value": 4.6},
            {"label": "Age", "value": 3.8},
            {"label": "Smoking", "value": 2.4},
            {"label": "Blood sugar", "value": 1.9},
            {"label": "Weight", "value": 0.9},
            {"label": "Exercise", "value": 0.7},
            {"label": "Sex", "value": 0.3},
        ],
        "curves": [
            {
                "label": "Blood pressure (mmHg)",
                "x": [90, 100, 110, 120, 130, 140, 150, 160, 170, 180, 190],
                "values": [-3.4, -3.6, -3.5, -3.0, -1.6, 1.4, 4.9, 7.6, 9.0, 9.6, 9.3],
                "errors": [2.1, 1.1, 0.7, 0.5, 0.5, 0.6, 0.7, 1.0, 1.6, 2.6, 3.9],
                "data": _people(31, 131, 16, 92, 188),
            },
            {
                "label": "Age (years)",
                "x": [30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80],
                "values": [-4.6, -4.4, -4.0, -3.2, -1.9, -0.4, 1.3, 3.1, 4.8, 6.1, 6.9],
                "errors": [1.7, 1.1, 0.8, 0.6, 0.5, 0.5, 0.5, 0.6, 0.8, 1.3, 2.2],
                "data": _people(32, 56, 10, 31, 79),
            },
        ],
    },
    "win_tie_loss": {
        "type": "win_tie_loss",
        "title": "Ours against five methods on 48 data sets",
        "xlabel": "Data sets (of 48)",
        "margin": 0.5,
        "ours": {"label": "Ours", "values": _OURS},
        "rivals": [{"label": name, "values": values} for name, values in _RIVALS.items()],
    },
    "cost_parts": {
        "type": "cost_parts",
        "title": "Where the seconds of one answer go",
        "xlabel": "Time per answer (seconds)",
        "categories": ["Ours", "Search first", "Vote of five", "Long thinking"],
        "reference": "Ours",
        "highlight": "Thinking",
        "series": [
            {"label": "Reading the sources", "values": [1.8, 6.4, 2.1, 1.9]},
            {"label": "Thinking", "values": [3.9, 5.2, 19.5, 31.0]},
            {"label": "Writing", "values": [2.2, 2.4, 9.8, 2.6]},
            {"label": "Checking", "values": [1.6, 0.0, 1.2, 0.0]},
        ],
    },
}
