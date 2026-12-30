"""A complete, runnable spec for each chart type of ``chart_renderers_sets.py``."""

from __future__ import annotations

# Invented numbers, written out rather than drawn at run time, so an example always
# renders the same picture. Long samples stand in filled rows, hence ``fmt: off``.
# fmt: off
SETS_EXAMPLES: dict[str, dict] = {
    # Members, not counts: the overlaps are computed from them.
    "upset": {
        "type": "upset",
        "title": "What finds the bugs: 130 bugs, 4 checks",
        "ylabel": "Bugs found (count)",
        "size_label": "All bugs found",
        "highlight": ["Code review"],
        "max_intersections": 10,
        "sets": {
            "Unit tests": [
                0, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15, 19, 20, 22, 23, 24, 28, 30, 31, 34, 35,
                39, 44, 46, 47, 48, 51, 52, 53, 55, 56, 57, 59, 62, 65, 66, 67, 70, 73, 74, 77,
                78, 82, 83, 84, 86, 89, 91, 92, 94, 97, 98, 99, 100, 104, 106, 108, 110, 111, 115,
                116, 118, 122, 124, 125, 126, 127, 132, 133, 134, 135, 137, 138, 139,
            ],
            "Code review": [
                0, 1, 2, 3, 5, 7, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 26, 27, 30, 31, 32, 33,
                34, 35, 37, 38, 39, 40, 41, 43, 44, 45, 46, 48, 49, 51, 55, 57, 58, 60, 66, 70,
                71, 73, 74, 76, 77, 78, 84, 86, 88, 90, 93, 95, 96, 97, 98, 99, 100, 101, 102,
                103, 104, 107, 108, 109, 110, 113, 117, 118, 119, 121, 122, 123, 124, 125, 126,
                127, 128, 129, 130, 131, 132, 133, 134, 136, 137, 139,
            ],
            "Type check": [
                1, 5, 10, 18, 20, 21, 22, 27, 29, 31, 36, 37, 39, 50, 51, 57, 60, 64, 65, 69, 70,
                80, 81, 82, 88, 92, 95, 101, 106, 109, 111, 112, 114, 116, 117, 119, 120, 122,
                123, 127, 128, 131, 133, 134, 137, 138, 139,
            ],
            "Linter": [
                3, 5, 10, 12, 15, 16, 18, 21, 27, 29, 35, 40, 50, 56, 57, 61, 67, 71, 74, 76, 77,
                82, 85, 90, 92, 93, 95, 102, 114, 115, 123, 128, 132, 135, 137,
            ],
        },
    },
    "treemap": {
        "type": "treemap",
        "title": "Where 42,000 GPU hours went: 5 phases, 14 jobs",
        "unit": "GPU hours",
        "items": [
            {"label": "Main run", "value": 17900, "group": "Pretraining"},
            {"label": "Restart after a crash", "value": 5100, "group": "Pretraining"},
            {"label": "Trial runs", "value": 1450, "group": "Pretraining"},
            {"label": "Worked examples", "value": 3200, "group": "Fine-tuning"},
            {"label": "Rated answers", "value": 2450, "group": "Fine-tuning"},
            {"label": "Size trials", "value": 1180, "group": "Fine-tuning"},
            {"label": "Test questions", "value": 1620, "group": "Evaluation"},
            {"label": "Judging", "value": 940, "group": "Evaluation"},
            {"label": "Leak checks", "value": 810, "group": "Evaluation"},
            {"label": "Random order", "value": 1750, "group": "Parts left out"},
            {"label": "Half the text", "value": 1290, "group": "Parts left out"},
            {"label": "No reader", "value": 860, "group": "Parts left out"},
            {"label": "Removing copies", "value": 2100, "group": "Data"},
            {"label": "Rewriting", "value": 1350, "group": "Data"},
        ],
        "pct": True,
    },
    # Wall-clock times, so the speedup cannot disagree with the measurement.
    "speedup": {
        "type": "speedup",
        "title": "At 64 GPUs data parallel keeps 71% of the ideal speedup",
        "xlabel": "GPUs",
        "ylabel": "Speedup (times 1 GPU)",
        "logx": True,
        "logy": True,
        "series": [
            {
                "label": "Data parallel",
                "x": [1, 2, 4, 8, 16, 32, 64],
                "times": [3600.0, 1809.1, 913.8, 466.4, 243.2, 132.6, 79.4],
            },
            {
                "label": "Pipeline",
                "x": [1, 2, 4, 8, 16, 32, 64],
                "times": [3600.0, 1836.2, 954.6, 514.5, 295.7, 188.9, 140.7],
            },
        ],
    },
    "raincloud": {
        "type": "raincloud",
        "title": "Answer times of 3 set-ups, 40 runs each",
        "series": [
            {
                "label": "No cache",
                "values": [
                    4.882, 6.574, 4.484, 5.591, 5.844, 7.141, 5.748, 4.391, 5.958, 4.654, 3.866,
                    5.351, 2.944, 4.292, 3.289, 6.066, 3.996, 5.801, 5.556, 4.59, 5.287, 6.375,
                    4.082, 3.089, 5.532, 6.836, 5.672, 6.154, 5.653, 3.063, 4.539, 4.324, 5.281,
                    5.631, 5.484, 6.355, 4.624, 6.63, 3.22, 5.446,
                ],
            },
            {
                "label": "Warm cache",
                "values": [
                    1.189, 1.551, 1.148, 1.441, 1.558, 1.094, 1.302, 1.141, 1.389, 1.592, 1.674,
                    1.066, 1.258, 1.463, 1.603, 1.417, 1.231, 1.398, 1.347, 1.317, 1.232, 1.412,
                    1.399, 1.335, 3.307, 2.86, 3.196, 3.907, 3.32, 2.795, 3.96, 3.623, 4.285,
                    3.426, 3.206, 2.792, 3.956, 4.479, 3.055, 3.128,
                ],
            },
            {
                "label": "Draft model",
                "values": [
                    3.062, 2.414, 2.741, 2.616, 2.317, 1.485, 3.234, 3.049, 3.73, 3.435, 2.148,
                    2.275, 2.238, 2.786, 1.563, 2.766, 3.047, 2.134, 3.2, 4.619, 2.89, 3.032,
                    2.748, 1.737, 3.547, 2.692, 3.081, 2.83, 2.667, 2.485, 2.892, 3.05, 3.316,
                    2.128, 2.229, 2.222, 2.065, 2.632, 2.606, 4.225,
                ],
            },
        ],
        "ylabel": "Latency (s)",
        "highlight": "Warm cache",
        "aspect": "16:9",
    },
    "venn": {
        "type": "venn",
        "title": "Each check finds bugs the others miss",
        "unit": "bugs",
        "set_names": ["Unit tests", "Code review", "Type check"],
        "intersections": [
            {"sets": ["Unit tests"], "size": 84},
            {"sets": ["Code review"], "size": 52},
            {"sets": ["Type check"], "size": 38},
            {"sets": ["Unit tests", "Code review"], "size": 41},
            {"sets": ["Unit tests", "Type check"], "size": 22},
            {"sets": ["Code review", "Type check"], "size": 13},
            {"sets": ["Unit tests", "Code review", "Type check"], "size": 19},
        ],
    },
}
# fmt: on
