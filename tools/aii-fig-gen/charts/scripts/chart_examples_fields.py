"""A complete, runnable spec for each chart type of ``chart_renderers_fields.py``.

The longer records (a season of days, a genome scan, a spectrum) are written
as the rule that makes them, with a fixed seed: ``--example`` still prints
plain numbers, and the same ones every time. All data are invented.
"""

from __future__ import annotations

import datetime as dt
import itertools
import math
import random


def _days(start: str, count: int) -> list[str]:
    first = dt.date.fromisoformat(start)
    return [(first + dt.timedelta(days=i)).isoformat() for i in range(count)]


def _air_quality() -> list[dict]:
    """Two stations: a fire lifts both, closing the street lowers one."""
    rng = random.Random(4)
    dates = _days("2025-06-01", 122)[::2]
    road, park = [], []
    drift = 0.0
    for i in range(0, 122, 2):
        drift = 0.6 * drift + rng.gauss(0, 1.3)
        smoke = 24 * math.exp(-(((i - 41) / 3.6) ** 2))
        traffic = 12.0 if i < 72 else 3.5 + 8.5 * math.exp(-(i - 72) / 4)
        road.append(round(10.5 + drift + smoke + traffic + rng.gauss(0, 0.8), 1))
        park.append(round(10.5 + drift + smoke + rng.gauss(0, 0.8), 1))
    return [
        {"label": "Main street", "x": dates, "values": road},
        {"label": "City park", "x": dates, "values": park},
    ]


def _infections() -> tuple[list[str], list[float]]:
    rng = random.Random(11)
    months = [f"{2022 + i // 12}-{i % 12 + 1:02d}-01" for i in range(42)]
    rates = []
    for i in range(42):
        fall = 0.0 if i < 24 else 2.1 * (1 - math.exp(-(i - 23) / 3))
        rates.append(round(8.4 - 0.035 * i - fall + rng.gauss(0, 0.36), 2))
    return months, rates


def _analyses() -> dict:
    """Every combination of five choices; one choice carries most of the change."""
    rng = random.Random(3)
    outcomes = {"test score": 0.0, "school grade": -0.05, "teacher rating": -0.1}
    controls = {"none": 0.04, "age, income": 0.0}
    missing = {"dropped": 0.02, "filled in": 0.0}
    model = {"linear": 0.0, "mixed": -0.015}
    sleep = {"diary": 0.05, "wrist sensor": 0.0}
    values, lower, upper = [], [], []
    picked: list[list[str]] = [[], [], [], [], []]
    for combo in itertools.product(outcomes, controls, missing, model, sleep):
        effect = 0.15 + rng.gauss(0, 0.014)
        for table, name in zip((outcomes, controls, missing, model, sleep), combo, strict=True):
            effect += table[name]
        half = 0.075 + 0.02 * (combo[4] == "diary") + rng.uniform(0, 0.012)
        values.append(round(effect, 3))
        lower.append(round(effect - half, 3))
        upper.append(round(effect + half, 3))
        for column, name in zip(picked, combo, strict=True):
            column.append(name)
    titles = ("Outcome", "Controls", "Missing data", "Model", "Sleep from")
    return {
        "values": values,
        "lower": lower,
        "upper": upper,
        "choices": [{"label": t, "options": o} for t, o in zip(titles, picked, strict=True)],
    }


def _genome() -> list[dict]:
    """Five chromosomes, three real peaks among markers that show nothing."""
    rng = random.Random(8)
    peaks = {1: (24.3, 9.5), 4: (6.6, 13.5), 5: (3.2, 8.2)}
    parts = []
    for c, length in enumerate((30.4, 19.7, 23.5, 18.6, 27.0), start=1):
        x = [rng.uniform(0.2, length) for _ in range(int(length * 3.4))]
        middle, top = peaks.get(c, (-99.0, 0.0))
        x += [middle + rng.gauss(0, 0.45) for _ in range(12 if c in peaks else 0)]
        p = []
        for at in (x := sorted(round(at, 2) for at in x)):
            linked = top * math.exp(-abs(at - middle) / 0.8) * rng.uniform(0.6, 1.0)
            p.append(float(f"{10 ** -max(linked, min(-math.log10(rng.random()), 4.2)):.1e}"))
        parts.append({"label": str(c), "x": x, "p": p})
    return parts


def _infrared() -> dict:
    """A plastic in the sun: the carbonyl band grows, the others stay."""
    rng = random.Random(5)
    x = list(range(660, 2004, 4))
    bands = ((720, 14, 0.55), (1370, 15, 0.32), (1460, 18, 0.8))
    out = []
    for label, carbonyl in (("New", 0.02), ("30 days", 0.25), ("60 days", 0.55), ("90 days", 0.95)):
        y = []
        for wave in x:
            level = 0.05 + carbonyl * math.exp(-(((wave - 1710) / 24) ** 2))
            level += 0.45 * carbonyl * math.exp(-(((wave - 1180) / 60) ** 2))
            level += sum(h * math.exp(-(((wave - c) / w) ** 2)) for c, w, h in bands)
            y.append(round(level + rng.gauss(0, 0.003), 3))
        out.append({"label": label, "values": y})
    return {"x": x, "series": out}


def _soil() -> dict:
    """Lead in garden soil: high beside the old smelter, falling with distance."""
    rng = random.Random(21)
    x, y, values = [8.2], [2.4], [418]
    while len(x) < 44:
        px, py = rng.uniform(0.4, 11.6), rng.uniform(0.4, 6.6)
        yard = 8.2 < px < 11.2 and 2.0 < py < 3.1
        if (
            yard
            or py > 5.95 - 0.12 * px
            or any(math.hypot(px - a, py - b) < 0.75 for a, b in zip(x, y, strict=True))
        ):
            continue
        distance = math.hypot(px - 8.2, py - 2.4)
        x.append(round(px, 2))
        y.append(round(py, 2))
        values.append(round(30 + 390 * math.exp(-distance / 1.9) + rng.gauss(0, 12)))
    return {"x": x, "y": y, "values": values, "labels": ["Old smelter"] + [""] * (len(x) - 1)}


def _bike_trips() -> list[float | None]:
    """Workdays busy, weekends quiet, summer high, a repair week without a record."""
    rng = random.Random(17)
    first = dt.date(2025, 1, 1)
    out: list[float | None] = []
    for i in range(365):
        day = first + dt.timedelta(days=i)
        season = 1 + 0.42 * math.sin((i - 100) / 365 * 2 * math.pi)
        level = (4.1 if day.weekday() < 5 else 2.0) * season * rng.uniform(0.8, 1.12)
        if day == dt.date(2025, 9, 20):
            level = 8.4
        if dt.date(2025, 3, 10) <= day <= dt.date(2025, 3, 16):
            out.append(None)
        else:
            out.append(round(level, 1))
    return out


_MONTHS, _RATES = _infections()
_CURVE_DOSES = [0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30, 100]

FIELDS_EXAMPLES: dict[str, dict] = {
    "events": {
        "type": "events",
        "title": "Closing the street brought its air down to park level",
        "ylabel": "Fine dust (µg/m³)",
        "series": _air_quality(),
        "events": [{"x": "2025-08-12", "label": "Street closed to cars"}],
        "periods": [{"from": "2025-07-05", "to": "2025-07-19", "label": "Forest-fire smoke"}],
    },
    "intervention": {
        "type": "intervention",
        "title": "Infections fell below the earlier trend",
        "ylabel": "Infections / 1,000 patient-days",
        "x": _MONTHS,
        "values": _RATES,
        "at": "2024-01-01",
        "at_label": "Hand-washing campaign starts",
        "fmt": ".1f",
    },
    "likert": {
        "type": "likert",
        "title": "Patients trust the nurse more than the app",
        "categories": [
            "The nurse answered my questions",
            "I would use the clinic again",
            "The waiting time was fair",
            "The app was easy to use",
            "I trust the app with my data",
        ],
        "series": [
            {"label": "Strongly disagree", "values": [4, 9, 31, 28, 67]},
            {"label": "Disagree", "values": [11, 17, 52, 47, 71]},
            {"label": "Neutral", "values": [23, 38, 49, 41, 44]},
            {"label": "Agree", "values": [89, 97, 61, 72, 25]},
            {"label": "Strongly agree", "values": [87, 53, 21, 26, 7]},
        ],
    },
    "spec_curve": {
        "type": "spec_curve",
        "title": "Sleep helps under almost every analysis",
        "ylabel": "Effect (SD)",
        "main": 1,
        "error_label": "95% interval",
        **_analyses(),
    },
    "power": {
        "type": "power",
        "title": "Only a medium effect is in reach",
        "effects": [
            {"label": "Medium, 0.5 SD", "size": 0.5},
            {"label": "Small, 0.3 SD", "size": 0.3},
            {"label": "Very small, 0.2 SD", "size": 0.2},
        ],
        "n_range": [10, 500],
        "planned": 120,
    },
    "study_flow": {
        "type": "study_flow",
        "title": "Who took part in the walking study",
        "steps": [
            {
                "label": "Asked to take part",
                "n": 412,
                "out": [
                    {"label": "did not meet the criteria", "n": 96},
                    {"label": "declined", "n": 52},
                ],
            },
            {"label": "Drawn by lot into two groups", "n": 264},
        ],
        "arms": [
            {
                "steps": [
                    {
                        "label": "Walking group",
                        "n": 132,
                        "out": [{"label": "moved away", "n": 5}, {"label": "stopped", "n": 9}],
                    },
                    {"label": "In the analysis", "n": 118},
                ]
            },
            {
                "steps": [
                    {
                        "label": "Usual care",
                        "n": 132,
                        "out": [{"label": "moved away", "n": 7}, {"label": "stopped", "n": 4}],
                    },
                    {"label": "In the analysis", "n": 121},
                ]
            },
        ],
    },
    "posterior": {
        "type": "posterior",
        "title": "The trial moved a sceptical belief",
        "xlabel": "Extra yield (tonnes per hectare)",
        "prior": {"mean": 0.0, "sd": 0.35},
        "posterior": {"mean": 0.41, "sd": 0.15},
        "reference": 0,
        "reference_label": "no gain",
        "share_label": "chance of a gain",
        "fmt": ".2f",
    },
    "manhattan": {
        "type": "manhattan",
        "title": "Three regions govern flowering time",
        "chromosomes": _genome(),
        "threshold": 1e-6,
        "loci": [
            {"chromosome": "1", "x": 24.3, "label": "FT1"},
            {"chromosome": "4", "x": 6.6, "label": "FT4"},
            {"chromosome": "5", "x": 3.2, "label": "FT5"},
        ],
    },
    "spectrum": {
        "type": "spectrum",
        "title": "Sunlight oxidises the plastic",
        "xlabel": "Wavenumber (cm⁻¹)",
        "ylabel": "Absorbance (shifted)",
        "x_order": "descending",
        **_infrared(),
        "peaks": [
            {"x": 1710, "label": "C=O"},
            {"x": 1460, "label": "CH₂"},
            {"x": 1180, "label": "C–O"},
            {"x": 720, "label": "CH₂"},
        ],
        "highlight": ["C=O", "C–O"],
    },
    "site_map": {
        "type": "site_map",
        "title": "Lead in garden soil peaks beside the old smelter",
        **_soil(),
        "regions": [
            {"label": "Hill side", "points": [[0, 0], [4.6, 0], [4.2, 5.7], [0, 6.2]]},
            {"label": "Old town", "points": [[4.6, 0], [12, 0], [12, 2.9], [4.4, 2.9]]},
            {"label": "Riverside", "points": [[4.4, 2.9], [12, 2.9], [12, 4.8], [4.2, 5.7]]},
        ],
        "scale_bar": {"length": 2, "label": "2 km"},
        "cbar_label": "Lead (mg/kg)",
    },
    "calendar": {
        "type": "calendar",
        "title": "Shared bikes are a workday habit",
        "start": "2025-01-01",
        "values": _bike_trips(),
        "days": [
            {"date": "2025-03-12", "label": "Repairs"},
            {"date": "2025-09-20", "label": "Car-free day"},
        ],
        "cbar_label": "Trips per day (thousands)",
    },
    "dose_response": {
        "type": "dose_response",
        "title": "Compound B acts at a tenth of the dose",
        "xlabel": "Dose (µM)",
        "ylabel": "Growth stopped (%)",
        "unit": "µM",
        "error_label": "± 2 SD, 6 wells",
        "series": [
            {
                "label": "Compound B",
                "x": _CURVE_DOSES,
                "values": [2.1, 6.0, 18.4, 43.0, 71.2, 85.9, 91.7, 92.4, 93.8],
                "errors": [3.0, 3.4, 5.2, 6.1, 5.8, 4.0, 3.1, 2.8, 2.6],
            },
            {
                "label": "Compound A",
                "x": _CURVE_DOSES,
                "values": [0.8, 1.2, 1.9, 6.4, 17.5, 41.8, 68.9, 82.0, 87.1],
                "errors": [2.2, 2.6, 3.0, 3.9, 5.0, 6.6, 5.9, 4.4, 3.7],
            },
        ],
    },
    "pooled": {
        "type": "pooled",
        "title": "Spaced practice helps memory in eight studies together",
        "xlabel": "Gain in recall (SD)",
        "sides": ["massed better", "spaced better"],
        "studies": [
            {"label": "Lyon 2009", "value": 0.62, "lower": 0.11, "upper": 1.13},
            {"label": "Osaka 2012", "value": 0.18, "lower": -0.16, "upper": 0.52},
            {"label": "Bergen 2014", "value": 0.45, "lower": 0.21, "upper": 0.69},
            {"label": "Quito 2016", "value": -0.09, "lower": -0.51, "upper": 0.33},
            {"label": "Graz 2018", "value": 0.38, "lower": 0.06, "upper": 0.70},
            {"label": "Halifax 2019", "value": 0.27, "lower": 0.12, "upper": 0.42},
            {"label": "Pune 2021", "value": 0.71, "lower": 0.34, "upper": 1.08},
            {"label": "Turku 2023", "value": 0.33, "lower": 0.09, "upper": 0.57},
        ],
    },
    "trial_course": {
        "type": "trial_course",
        "title": "One trial of the memory task",
        "screens": [
            {"label": "Ready", "text": "+", "time": "0.5 s"},
            {"label": "Learn", "text": "boat lamp tree", "time": "3 s"},
            {"label": "Wait", "text": "", "time": "2 or 10 s"},
            {
                "label": "Test",
                "time": "until a key is pressed",
                "versions": [
                    {"text": "lamp", "label": "seen before"},
                    {"text": "stone", "label": "new"},
                ],
            },
            {"label": "Answer", "text": "Right!", "time": "1 s"},
        ],
        "highlight": "Test",
    },
    "photo_marks": {
        "type": "photo_marks",
        "title": "What the raters saw",
        "image": "assets/sample-screen.png",
        "marks": [
            {"x": 0.047, "y": 0.514, "label": "Doubtful words, marked by the model"},
            {"x": 0.12, "y": 0.84, "label": "Text to judge"},
            {"x": 0.96, "y": 0.063, "label": "Time left"},
            {"x": 0.955, "y": 0.36, "label": "Three answers"},
            {"x": 0.945, "y": 0.761, "label": "How sure, 0 to 100"},
        ],
    },
}
