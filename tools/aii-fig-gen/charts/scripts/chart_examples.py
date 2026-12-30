"""A complete, runnable spec per chart type — ``chart_gen.py --example bar``.

These are the documentation. A model writing a spec copies the nearest
example and swaps the numbers, which is far more reliable than reading a
schema, and every one of these is exercised by the test suite so a
copied example cannot be stale.

Each renderer file has its own example file; this module only joins them.
"""

from __future__ import annotations

from chart_examples_basic import BASIC_EXAMPLES
from chart_examples_cluster import CLUSTER_EXAMPLES
from chart_examples_compare import COMPARE_EXAMPLES
from chart_examples_dist import DIST_EXAMPLES
from chart_examples_eval import EVAL_EXAMPLES
from chart_examples_extra import EXTRA_EXAMPLES
from chart_examples_fields import FIELDS_EXAMPLES
from chart_examples_ml import ML_EXAMPLES
from chart_examples_more import MORE_EXAMPLES
from chart_examples_sets import SETS_EXAMPLES
from chart_examples_stats import STATS_EXAMPLES

EXAMPLES: dict[str, dict] = {}
for _family in (
    BASIC_EXAMPLES,
    CLUSTER_EXAMPLES,
    COMPARE_EXAMPLES,
    DIST_EXAMPLES,
    EVAL_EXAMPLES,
    EXTRA_EXAMPLES,
    FIELDS_EXAMPLES,
    ML_EXAMPLES,
    MORE_EXAMPLES,
    SETS_EXAMPLES,
    STATS_EXAMPLES,
):
    if _twice := EXAMPLES.keys() & _family.keys():
        raise RuntimeError(f"two example files hold a spec for {sorted(_twice)}")
    EXAMPLES.update(_family)
