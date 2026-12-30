"""Comparison and ranking figures — the family that answers "which one is better?".

The core family (``chart_renderers``) plots quantities. This one plots the
*relationship between* quantities, which is a different job: the reader's
question is not "how big is each" but which item won, by how much, and
whether the ordering moved. Grouped bars answer that badly past three or
four categories — the eye has to compare lengths that do not share a
baseline — so every renderer here draws the comparison itself: the gap
(``dumbbell``), the re-ranking (``slope``), the running total
(``waterfall``), the sign (``diverging``), the whole profile (``radar``,
``parallel``).

Same contract as every other family: ``render_x(ax, spec) -> None``, never
create or save a figure, never touch ``plt`` global state, and every number
from the spec goes through ``numbers()`` so the picture cannot disagree with
its data. ``waterfall`` takes that one step further and checks the
arithmetic: a waterfall whose final bar does not equal its start plus its
steps is a wrong figure that still looks right, so it is refused.

Wire the table at the bottom into the CLI with
``RENDERERS.update(COMPARE_RENDERERS)``.
"""

from __future__ import annotations

import math
import textwrap

import matplotlib
import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SpecError,
    error_bars,
    flag,
    ink_on,
    legend_place,
    number_format,
    number_option,
    readable_ink,
    require_positive,
    series_line_style,
    series_marker,
    type_name,
)
from chart_common import (
    draw_legend as _legend,
)
from chart_common import (
    labels_for as _labels,
)
from chart_common import (
    numbers as _numbers,
)
from chart_common import (
    series_of as _series,
)
from chart_labels import (
    INK,
    MUTED_FILL,
    MUTED_LINE,
    SOFT_INK,
    axes_size_in,
    beside,
    canvas,
    canvas_of_rows,
    category_axis,
    data_range,
    error_note,
    fitting_format,
    highlighted,
    label_line_ends,
    padded_limits,
    quiet_rows,
    row_axes_width_in,
    series_colour,
    spread,
    text_width_in,
    value_pt,
)
from chart_renderers_versus import VERSUS_RENDERERS
from chart_style import (
    PALETTE,
    literal,
    place_legend,
)

# One vocabulary of colour for DIRECTION, shared by every chart in this file.
# A rise is the same green in a slope chart, a waterfall step and a diverging
# bar, so a reader who learns it on one figure reads all three. Red/green is
# the obvious pairing and the wrong one — deuteranopia collapses it to a
# single hue — so a fall is amber, which also separates from the green under
# greyscale print (Rec. 709 luminance 0.59 against 0.48).
_RISE = PALETTE[2]  # green: went up
_FALL = PALETTE[1]  # amber: went down
_FLAT = "#9A9A9A"  # grey: did not move
_TOTAL = PALETTE[0]  # blue: an absolute total, not a step
_RULE = "#8C8C8C"  # connectors, brackets, the line joining a dumbbell


def _signed_colour(delta: float) -> str:
    """Rise / fall / flat, from the sign of a change."""
    if delta > 0:
        return _RISE
    if delta < 0:
        return _FALL
    return _FLAT


def _only_series(spec: dict, kind: str, instead: str) -> dict:
    """The single series these one-row-per-category charts take.

    Raising with a pointer to the chart that DOES take two beats silently
    drawing the first series and dropping the second, which is the same
    class of quiet omission as truncating a category list.
    """
    series = _series(spec)
    if len(series) != 1:
        raise SpecError(
            f"'series' has {len(series)} entries but a {kind} draws exactly one value "
            f"per category. For two values per category use {instead}."
        )
    return series[0]


def _two_series(spec: dict, kind: str, instead: str) -> tuple[dict, dict]:
    """The before/after pair these two-column charts take."""
    series = _series(spec)
    if len(series) != 2:
        raise SpecError(
            f"'series' has {len(series)} entries but a {kind} compares exactly two — "
            f"series[0] is the first value and series[1] the second. {instead}"
        )
    return series[0], series[1]


def _num(value: float, fmt: str) -> str:
    """A formatted number carrying a real minus sign, not a hyphen.

    ``format(-8.4, "+.1f")`` produces U+002D, while the house style sets
    ``axes.unicode_minus`` so every TICK on the same figure uses U+2212. Left
    alone, a waterfall printed "−5" on its axis and "-5.7" on the bar right
    next to it: two different glyph widths for the same sign, which a reader
    registers as a rendering fault even without naming it.
    """
    text = format(float(value), fmt)
    return "−" + text[1:] if text.startswith("-") else text


def _sort_order(spec: dict, values: np.ndarray, *, default: str) -> np.ndarray:
    """Row order for a ranked chart. Stable, so ties keep the author's order."""
    how = spec.get("sort", default)
    if how in (None, False, "none"):
        return np.arange(values.size)
    if how is True or how == "desc":
        return np.argsort(-values, kind="stable")
    if how == "asc":
        return np.argsort(values, kind="stable")
    raise SpecError(f'\'sort\' must be "desc", "asc" or "none", got {how!r}')


def _nice_ceiling(value: float) -> float:
    """Round an auto-chosen upper bound up to a number a reader can hold.

    Scaling a radar to ``max × 1.05`` is correct and unreadable: it put the
    rings at 22.05 / 44.1 / 66.15 / 88.2. Rounding UP to a 1/2/2.5/5 × 10ⁿ
    step keeps every point inside the outer ring — nothing is cropped, which
    is the part that would matter — while giving round ring labels. An
    explicit ``rlim`` is never touched.
    """
    if value <= 0:
        return 1.0
    scale = 10.0 ** math.floor(math.log10(value))
    for step in (1.0, 2.0, 2.5, 5.0):
        if value <= step * scale * (1.0 + 1e-12):
            return step * scale
    return 10.0 * scale


def _legend_below(ax, spec: dict, series: list[dict], *, clear_in: float) -> None:
    """Legend under the axes, for the charts whose data leaves no free corner.

    ``draw_legend`` leans on ``loc="best"``, which needs somewhere free to
    put the box — and these two have nowhere. A parallel-coordinates polyline
    crosses the full width AND the full height by construction, and a radar
    fills the middle and rings its rim with spoke names. "Best" duly dropped
    a six-entry legend straight on top of six lines, and covered the first
    spoke's name on the radar.

    BELOW, not above: a legend anchored above the axes lands in the same band
    as ``ax.set_title``, which the CLI applies after the renderer returns, and
    the two overprint — the title struck through the legend's bottom row.
    Below, constrained layout reserves real space and nothing can reach it.
    ``clear_in`` is how many inches of tick label it has to clear first.
    """
    if len(series) < 2 or not any(s.get("label") for s in series):
        return
    # Wide and short. Below the axes the constraint is vertical space, so a
    # three-entry legend belongs on one row — stacking it into one column cost
    # more figure height than the legend was worth.
    ncol = len(series) if len(series) <= 4 else min(4, (len(series) + 1) // 2)
    requested = legend_place(spec)
    if requested:
        place_legend(ax, loc=requested, ncols=ncol)
        return
    axes_h_in = axes_size_in(ax)[1]
    place_legend(
        ax,
        loc="upper center",
        bbox_to_anchor=(0.5, -(0.04 + clear_in / axes_h_in)),
        ncols=ncol,
    )


def render_slope(ax, spec: dict) -> None:
    """Before/after slope chart — one line per item, showing which items changed rank.

    Two columns, an item's value on each, joined by a line that is green if
    it rose and amber-dashed if it fell. Both ends carry the number and the
    right end the item's name, so the figure reads without a legend or a
    y-axis, and fits one column of a two-column page.

    Choose it over paired bars whenever the ORDERING is the finding: crossing
    lines make a re-ranking visible at a glance, while eight pairs of bars
    force the reader to track two lengths per item and compute the change
    themselves. Choose paired bars instead when the absolute magnitudes
    matter more than the movement, ``dumbbell`` when the gap matters more
    than the direction, ``paired`` when the items are people or runs that
    need no names, and ``parallel`` when there are three or more stages
    rather than two.

    Spec: ``categories`` (item names), exactly two ``series`` whose ``label``
    becomes each column's heading and whose ``values`` are the before and
    after numbers. Optional ``highlight`` (item names that keep their colour
    while the rest turn grey) and ``fmt`` (default ``".1f"``) for the printed
    values.
    """
    left, right = _two_series(
        spec,
        "slope chart",
        'For three or more columns use "type": "parallel", which gives every axis its own scale.',
    )
    before = _numbers(left.get("values"), "series[0].values")
    after = _numbers(right.get("values"), "series[1].values", expect=before.size)
    cats = _labels(spec, before.size)
    fmt = fitting_format(spec, ".1f", np.concatenate([before, after]))
    chosen = highlighted(spec, cats, "'categories'")

    points = value_pt()
    left_text = [_num(v, fmt) for v in before]
    right_text = [f"{_num(v, fmt)}  {c}" for c, v in zip(cats, after, strict=True)]

    lo = float(min(before.min(), after.min()))
    hi = float(max(before.max(), after.max()))
    # A flat chart (every item identical) has no range to pad; give it one so
    # the single row of markers does not land on the edge of the plot.
    inner = data_range(lo, hi)
    lo, hi = lo - 0.05 * inner, hi + 0.05 * inner
    ax.set_ylim(lo, hi)

    for i, (b, a) in enumerate(zip(before, after, strict=True)):
        faded = chosen is not None and i not in chosen
        ax.plot(
            [0.0, 1.0],
            [b, a],
            color=MUTED_LINE if faded else _signed_colour(a - b),
            linewidth=1.2 if faded else 1.9,
            linestyle="-" if a >= b else (0, (5, 2)),
            marker="o",
            markersize=4.5,
            markeredgecolor="white",
            markeredgewidth=0.6,
            zorder=3 if faded else 4,
        )

    # Labels get their own y positions so near-equal items stay readable; the
    # markers stay on the true values.
    axes_w_in, axes_h_in = axes_size_in(ax)
    gap = (points * 1.25 / 72.0) / axes_h_in * (hi - lo)
    # Half a line of inset on the clamp: the labels are vertically CENTRED on
    # these positions, so spreading them right up to the limit hangs the top
    # and bottom ones half outside the axes.
    top, bottom = hi - gap / 2, lo + gap / 2
    for i, (yl, yr) in enumerate(
        zip(
            spread(before, gap, bottom, top),
            spread(after, gap, bottom, top),
            strict=True,
        )
    ):
        ink = SOFT_INK if chosen is not None and i not in chosen else INK
        beside(ax, left_text[i], (0.0, yl), "left", gap=6.0, fontsize=points, color=ink)
        beside(ax, right_text[i], (1.0, yr), "right", gap=6.0, fontsize=points, color=ink)

    room_left = max(text_width_in(t, points) for t in left_text) + 0.12
    room_right = max(text_width_in(t, points) for t in right_text) + 0.12
    if room_left + room_right > 0.6 * axes_w_in:
        longest = max((len(c) for c in cats), default=0)
        raise SpecError(
            f"the longest item name is {longest} characters, and beside it the lines would "
            "get less of the figure than the text. Shorten the names (explain them in the "
            "caption), or widen the figure with a bigger 'width_in'."
        )
    ax.set_xlim(*padded_limits(0.0, 1.0, axes_w_in, room_left, room_right))
    ax.axvline(0.0, color="#DDDDDD", linewidth=0.9, zorder=1)
    ax.axvline(1.0, color="#DDDDDD", linewidth=0.9, zorder=1)
    ax.set_xticks(
        [0.0, 1.0],
        labels=[
            literal(left.get("label") or "Before"),
            literal(right.get("label") or "After"),
        ],
    )
    ax.xaxis.tick_top()
    ax.tick_params(axis="x", length=0)
    category_axis(ax, "x")
    ax.spines["bottom"].set_visible(False)


def render_dumbbell(ax, spec: dict) -> None:
    """Two markers per row joined by a line — for when the GAP is the story.

    One row per category, a dot for each of the two conditions, and a rule
    between them whose length IS the difference. Optionally the delta is
    printed at the end of each row.

    Choose it over paired bars when the reader's question is "how far apart
    are they?": bars encode the two values as lengths from a shared baseline
    and leave the difference to be estimated, whereas here the difference is
    drawn directly and the rows can be scanned for the longest one. Choose
    ``slope`` instead when the ordering changed and you want that visible,
    ``bar_sig`` when the point is whether the gap is significant, and
    ``lollipop`` when there is only one value per category.

    Spec: ``categories``, exactly two ``series`` (each ``label`` +
    ``values``), whose names are printed over the first row's dots instead of
    a legend. Optional ``annotate`` prints the second-minus-first delta,
    ``fmt`` (default ``"+.1f"``) formats it, and ``sort`` (``"desc"`` or
    ``"asc"``) puts the rows in order of that delta. ``highlight`` names the
    series that stays blue while the other turns grey, for your method against
    a baseline.
    """
    first, second = _two_series(
        spec,
        "dumbbell chart",
        'For one value per category use "type": "lollipop"; for three or more use '
        '"type": "parallel".',
    )
    a = _numbers(first.get("values"), "series[0].values")
    b = _numbers(second.get("values"), "series[1].values", expect=a.size)
    cats = _labels(spec, a.size)
    order = _sort_order(spec, b - a, default="none")
    a, b = a[order], b[order]
    cats = [cats[k] for k in order]
    y = np.arange(a.size, dtype=float)

    for yi, va, vb in zip(y, a, b, strict=True):
        ax.plot(
            [va, vb],
            [yi, yi],
            color="#C9C9C9",
            linewidth=3.2,
            solid_capstyle="butt",
            zorder=2,
        )
    names = [literal(s["label"]) if s.get("label") else "" for s in (first, second)]
    chosen = highlighted(spec, names, "the series labels")
    for i, (values, entry) in enumerate(((a, first), (b, second))):
        ax.scatter(
            values,
            y,
            s=52,
            color=series_colour(i, chosen),
            marker=series_marker(spec, entry, i),
            edgecolors="white",
            linewidths=0.8,
            zorder=3,
            label=literal(entry.get("label")) if entry.get("label") else None,
        )

    lo = float(min(a.min(), b.min()))
    hi = float(max(a.max(), b.max()))
    room = 0.12
    if flag(spec, "annotate"):
        fmt = fitting_format(spec, "+.1f", np.append(b - a, 0.0))
        deltas = [_num(delta, fmt) for delta in b - a]
        for yi, edge, text in zip(y, np.maximum(a, b), deltas, strict=True):
            beside(ax, text, (edge, yi), "right", gap=7.0)
        room = max(text_width_in(t, value_pt()) for t in deltas) + 0.2
    ax.set_xlim(*padded_limits(lo, hi, row_axes_width_in(ax, cats), 0.12, room))
    ax.set_yticks(y, labels=cats)

    if all(names) and not legend_place(spec):
        # Over the first row's own dots. The names lean away from each other,
        # so they cannot meet however short that row's gap is.
        gap_in = (
            abs(a[0] - b[0]) / (ax.get_xlim()[1] - ax.get_xlim()[0]) * row_axes_width_in(ax, cats)
        )
        apart = gap_in > sum(text_width_in(n, value_pt()) for n in names) / 2 + 0.15
        for name, at, other in ((names[0], a[0], b[0]), (names[1], b[0], a[0])):
            lean = "center" if apart else ("right" if at < other else "left")
            shift = 0.0 if apart else (4.0 if lean == "right" else -4.0)
            ax.annotate(
                name,
                (at, 0.0),
                xytext=(shift, 8.0),
                textcoords="offset points",
                ha=lean,
                va="bottom",
                fontsize=value_pt(),
                color=INK,
                annotation_clip=False,
            )
        ax.set_ylim(a.size - 0.5, -0.5 - 0.26 * a.size / axes_size_in(ax)[1])
    else:
        ax.set_ylim(a.size - 0.5, -0.5)
        _legend(ax, spec, [first, second], headroom=False)
    ax.grid(visible=True, axis="x")
    quiet_rows(ax)


def render_lollipop(ax, spec: dict) -> None:
    """A stem and a dot per category — a bar chart that survives many categories.

    Same encoding as a bar (position along an axis) with almost none of the
    ink. Horizontal by default, which puts the category names on the y-axis
    where the full figure width is available.

    Choose it over ``bar``/``barh`` past roughly a dozen categories, where
    bars become a picket fence: the filled rectangles start to read as a
    texture rather than as values, and adjacent bars visually merge. The dot
    keeps the endpoint sharp however many rows there are. Choose ``bar``
    instead for three or four categories, where the extra ink helps, and
    ``dumbbell`` or ``bar`` when a category carries more than one value —
    this renderer deliberately takes exactly one.

    Spec: ``categories``, one ``series`` with ``values``. Optional
    ``orient`` (``"h"`` default, or ``"v"``), ``sort``
    (``"desc"``/``"asc"``/``"none"``, default ``"none"``), ``baseline``
    (stem origin, default 0), ``highlight`` (category names that keep the
    colour while the rest turn grey), ``annotate``, ``fmt``.
    """
    entry = _only_series(spec, "lollipop", '"type": "dumbbell" (two markers joined by a rule)')
    values = _numbers(entry.get("values"), "series[0].values")
    cats = _labels(spec, values.size)
    orient = spec.get("orient", "h")
    if orient not in ("h", "v"):
        raise SpecError(f'\'orient\' must be "h" or "v", got {orient!r}')
    baseline = number_option(spec, "baseline", 0.0)
    order = _sort_order(spec, values, default="none")
    values = values[order]
    cats = [cats[k] for k in order]
    slots = np.arange(values.size, dtype=float)
    chosen = highlighted(spec, cats, "'categories'")
    dots = [PALETTE[0] if chosen is None or i in chosen else MUTED_LINE for i in range(values.size)]

    lo = float(min(values.min(), baseline))
    hi = float(max(values.max(), baseline))
    annotate = flag(spec, "annotate")
    texts = [_num(v, fitting_format(spec, ".1f", values)) for v in values] if annotate else []
    # A value label goes on the far side of its own dot, so a stem pointing
    # DOWN needs its label below. Placing every label on the same side put a
    # negative one back across the baseline, printed on top of the zero rule.
    below = values < baseline
    beside_in = max((text_width_in(t, value_pt()) for t in texts), default=0.0) + 0.16
    above_in = value_pt() / 72.0 + 0.16
    label_in = beside_in if orient == "h" else above_in
    room_lo = label_in if (annotate and below.any()) else (0.0 if lo == baseline else 0.12)
    room_hi = label_in if (annotate and (~below).any()) else (0.0 if hi == baseline else 0.12)
    offset_baseline = baseline != 0.0 or lo < 0.0

    if orient == "h":
        ax.hlines(slots, baseline, values, color=dots, linewidth=1.8, alpha=0.55, zorder=2)
        ax.scatter(values, slots, s=52, color=dots, zorder=3)
        ax.set_yticks(slots, labels=cats)
        ax.set_ylim(values.size - 0.5, -0.5)
        ax.set_xlim(*padded_limits(lo, hi, row_axes_width_in(ax, cats), room_lo, room_hi))
        ax.grid(visible=not annotate, axis="x")
        quiet_rows(ax)
        ax.axvline(
            baseline,
            color="#333333" if offset_baseline else MUTED_LINE,
            linewidth=0.9,
            zorder=1,
        )
        for s, v, text, under in zip(slots, values, texts, below, strict=False):
            beside(ax, text, (v, s), "left" if under else "right", gap=6.0)
    else:
        ax.vlines(slots, baseline, values, color=dots, linewidth=1.8, alpha=0.55, zorder=2)
        ax.scatter(slots, values, s=52, color=dots, zorder=3)
        ax.set_xticks(slots, labels=cats)
        ax.set_xlim(-0.6, values.size - 0.4)
        ax.set_ylim(*padded_limits(lo, hi, axes_size_in(ax)[1], room_lo, room_hi))
        ax.grid(visible=not annotate, axis="y")
        if offset_baseline:
            ax.axhline(baseline, color="#333333", linewidth=0.9, zorder=1)
        for s, v, text, under in zip(slots, values, texts, below, strict=False):
            beside(ax, text, (s, v), "below" if under else "above", gap=5.0)


def render_waterfall(ax, spec: dict) -> None:
    """Steps from a starting total to a final total — the standard ablation figure.

    Bars named in ``totals`` are absolute and drawn from zero; every other
    bar is a signed contribution floating on the running sum, green up and
    amber down, joined by a thin connector so the path is continuous.

    Choose it over a bar chart of deltas whenever the deltas ADD UP to
    something: it shows both each component's contribution and where the
    total ended, which two separate charts otherwise have to say. Choose
    ``ablation`` instead for parts of a system taken out one at a time: their
    effects do not add up, and a chain of steps would say that they do. Choose
    ``diverging`` when the components are independent and do not compose into a
    total, and ``forest`` when the uncertainty on each
    contribution is part of the claim.

    The arithmetic is checked. A total that does not equal the running sum
    of the steps before it is refused, because a waterfall that does not
    balance is wrong in the way that survives review — every bar looks
    plausible and only the addition is broken.

    Spec: ``categories``, one ``series`` with ``values`` (absolute for total
    rows, signed deltas for step rows). Optional ``totals`` (indices of the
    absolute rows, default first and last), ``tolerance`` (default 0.1,
    absorbing rounding in the quoted steps), ``orient`` (``"v"`` default, or
    ``"h"``, which gives long step names a line each and fits one column; the
    unit then goes into ``xlabel``),
    ``annotate`` (default true), ``fmt``.
    """
    entry = _only_series(spec, "waterfall", '"type": "bar" with several series')
    values = _numbers(entry.get("values"), "series[0].values")
    n = values.size
    if n < 2:
        raise SpecError(
            "series[0].values needs at least two entries — a waterfall is a starting "
            "level and at least one step"
        )
    cats = _labels(spec, n)
    steps = values[1:-1] if n > 2 else values
    fmt = fitting_format(spec, ".1f", np.append(steps, 0.0))
    delta_fmt = fmt if fmt[:1] in "+- " else "+" + fmt
    tolerance = number_option(spec, "tolerance", 0.1)
    if tolerance < 0:
        raise SpecError(f"'tolerance' must not be negative, got {tolerance!r}")

    raw_totals = spec.get("totals", [0, n - 1])
    if not isinstance(raw_totals, list):
        raise SpecError(f"'totals' must be a list of row indices, got {type_name(raw_totals)}")
    totals = set()
    for i, index in enumerate(raw_totals):
        if isinstance(index, bool) or not isinstance(index, int):
            raise SpecError(f"totals[{i}] must be an integer row index, got {index!r}")
        if not 0 <= index < n:
            raise SpecError(f"totals[{i}] is {index} but there are only {n} rows (0..{n - 1})")
        totals.add(index)

    running = 0.0
    bottoms, heights, colours, levels = [], [], [], []
    for i, value in enumerate(values):
        if i in totals:
            if i > 0 and abs(value - running) > tolerance:
                raise SpecError(
                    f"series[0].values[{i}] is the total {value:g}, but the rows before "
                    f"it sum to {running:g} — off by {value - running:+.4g}. A waterfall "
                    "whose total does not equal its steps is exactly the figure that "
                    "passes review while being wrong. Fix the number, drop row "
                    f"{i} from 'totals' to draw it as a step, or raise 'tolerance' "
                    f"(currently {tolerance:g}) if the difference is only rounding."
                )
            bottom, top = min(0.0, float(value)), max(0.0, float(value))
            colours.append(_TOTAL)
            running = float(value)
        else:
            bottom = min(running, running + float(value))
            top = max(running, running + float(value))
            colours.append(_signed_colour(float(value)))
            running += float(value)
        bottoms.append(bottom)
        heights.append(top - bottom)
        levels.append(running)

    orient = spec.get("orient", "v")
    if orient not in ("h", "v"):
        raise SpecError(f'\'orient\' must be "h" or "v", got {orient!r}')
    flat = orient == "h"
    x = np.arange(n, dtype=float)
    width = 0.62
    if flat:
        ax.barh(x, heights, width, left=bottoms, color=colours, zorder=2)
    else:
        ax.bar(x, heights, width, bottom=bottoms, color=colours, zorder=2)
    for i in range(n - 1):
        along, level = [x[i] + width / 2, x[i + 1] - width / 2], [levels[i], levels[i]]
        ax.plot(
            *((level, along) if flat else (along, level)),
            color=_RULE,
            linewidth=0.9,
            zorder=3,
        )

    # A bar's length only means anything measured from zero, so the axis has
    # to contain zero even when the interesting range is 50..70. Cropping it
    # would turn an 8-point drop into a bar half the height of the total.
    low = min(0.0, float(min(bottoms)))
    high = max(0.0, float(max(np.asarray(bottoms) + np.asarray(heights))))
    if low < 0:
        (ax.axvline if flat else ax.axhline)(0.0, color="#333333", linewidth=0.8, zorder=1)

    annotate = flag(spec, "annotate", True)
    under, over = (0.08 if low < 0 else 0.0), 0.08
    if annotate:
        texts = [_num(v, fmt if i in totals else delta_fmt) for i, v in enumerate(values)]
        # A step label sits OUTSIDE its floating bar, on the side the step
        # went, so a descent that lands near zero needs room under the axis.
        size_in = (
            max(text_width_in(t, value_pt()) for t in texts) if flat else value_pt() / 72.0
        ) + 0.12
        span = max(high - low, 1e-9)
        axis_in = row_axes_width_in(ax, cats) if flat else axes_size_in(ax)[1]
        for i, (value, text) in enumerate(zip(values, texts, strict=True)):
            up = i in totals or value >= 0
            edge = bottoms[i] + heights[i] if up else bottoms[i]
            if not up and (edge - low) / span * axis_in < size_in:
                under = size_in
            side = ("right" if up else "left") if flat else ("above" if up else "below")
            beside(ax, text, (edge, x[i]) if flat else (x[i], edge), side)
        over = size_in
    axis_in = row_axes_width_in(ax, cats) if flat else axes_size_in(ax)[1]
    limits = padded_limits(low, high, axis_in, under, over)
    if flat:
        ax.set_xlim(*limits)
        ax.set_yticks(x, labels=cats)
        ax.set_ylim(n - 0.5, -0.5)
        ax.grid(visible=not annotate, axis="x")
        quiet_rows(ax)
    else:
        ax.set_ylim(*limits)
        ax.set_xticks(x, labels=cats)
        ax.set_xlim(-0.6, n - 0.4)
        ax.tick_params(axis="x", length=0)
        ax.grid(visible=not annotate, axis="y")


def render_diverging(ax, spec: dict) -> None:
    """Signed bars either side of zero, sorted — who gained and who lost.

    One horizontal bar per category running left or right from a zero rule,
    green for positive and amber for negative, ordered by value so the
    ranking is the shape of the chart.

    Choose it over ``barh`` whenever the values are SIGNED: a plain bar chart
    of deltas puts the zero line somewhere in the middle without marking it,
    and the reader has to check each label for a minus sign. Choose
    ``waterfall`` instead when the contributions sum to a meaningful total,
    ``forest`` when each value carries a confidence interval and the question
    is whether it crosses zero, and ``lollipop`` when everything has the same
    sign.

    Spec: ``categories``, one ``series`` with ``values``. Optional ``sort``
    (default ``"desc"``), ``annotate``, ``fmt``.
    """
    entry = _only_series(spec, "diverging bar chart", '"type": "dumbbell" or "type": "bar"')
    values = _numbers(entry.get("values"), "series[0].values")
    cats = _labels(spec, values.size)
    order = _sort_order(spec, values, default="desc")
    values = values[order]
    cats = [cats[k] for k in order]
    y = np.arange(values.size, dtype=float)

    ax.barh(y, values, 0.62, color=[_signed_colour(float(v)) for v in values], zorder=2)
    ax.axvline(0.0, color="#333333", linewidth=1.0, zorder=3)

    low = min(0.0, float(values.min()))
    high = max(0.0, float(values.max()))
    annotate = flag(spec, "annotate")
    room = 0.1
    if annotate:
        fmt = fitting_format(spec, "+.1f", np.append(values, 0.0))
        texts = [_num(value, fmt) for value in values]
        for yi, value, text in zip(y, values, texts, strict=True):
            beside(ax, text, (value, yi), "right" if value >= 0 else "left")
        room = max(text_width_in(t, value_pt()) for t in texts) + 0.12
    ax.set_xlim(*padded_limits(low, high, row_axes_width_in(ax, cats), room, room))

    ax.set_yticks(y, labels=cats)
    ax.set_ylim(values.size - 0.5, -0.5)
    ax.grid(visible=not annotate, axis="x")
    quiet_rows(ax)


def _stack_brackets(
    spans: list[tuple[float, float]], floors: list[float], step: float, margin: float
) -> list[float]:
    """Give every significance bracket a height that clears the bars and its neighbours.

    Placing each bracket just above the tallest bar it spans is the obvious
    rule and it overprints as soon as two comparisons overlap — three
    brackets over the same group came out as one thick smear with the stars
    on top of each other. Narrow brackets are placed first so they sit low
    and the wide ones arch over them, which is the arrangement a reader
    expects; each bracket then rises from ITS OWN floor to clear every
    already-placed bracket whose x-range it touches, so overlap is
    impossible rather than unlikely.

    The per-bracket floor is why this cannot be done as "level times step":
    levelling first and adding the bar heights afterwards put a
    second-level bracket over short bars BELOW a first-level bracket over
    tall ones, reintroducing exactly the collision the stacking exists to
    remove.
    """
    heights = [0.0] * len(spans)
    placed: list[tuple[float, float, float]] = []
    for k in sorted(range(len(spans)), key=lambda j: (spans[j][1] - spans[j][0], spans[j][0])):
        x0, x1 = spans[k]
        y = floors[k]
        for px0, px1, py in placed:
            if x0 <= px1 + margin and px0 <= x1 + margin:
                y = max(y, py + step)
        heights[k] = y
        placed.append((x0, x1, y))
    return heights


def render_bar_sig(ax, spec: dict) -> None:
    """Bars with stars on brackets: many pairs tested among one row of methods.

    Ordinary bars, plus a ``⊓`` bracket carrying a label between any two
    categories the spec names. Brackets are stacked so they never overlap each
    other or the bars, and the key to the stars is printed under the plot.

    Choose it over ``bar`` with ``comparisons`` when many pairs among the same
    methods were tested, so that p-values would not fit on the brackets. For
    one or two tested pairs take ``bar``, whose brackets carry the p-value
    itself. Choose ``forest`` when the size of the effect and its interval
    matter more than the threshold.

    Spec: ``categories``, one or more ``series`` (``values``, optional
    ``errors``), and ``comparisons``: a list of
    ``{"a": 0, "b": 1, "label": "**"}`` where ``a`` and ``b`` are CATEGORY
    names or indices. An optional ``"series": k`` on a comparison anchors the bracket
    on one series' bars instead of the group centres. ``test`` names the test
    in the key under the plot ("Welch's t-test"); ``star_levels`` are the
    p-values that one, two and three stars stay below (default ``[0.05, 0.01,
    0.001]``). Optional
    ``error_label`` says on the figure what the error bars are (``"Error
    bars: ± 2 SD, 5 seeds"``), ``annotate`` prints each value at the foot of
    its bar (``fmt``, default ``".1f"``), and ``highlight`` names the
    categories that keep their colour while the rest turn grey.
    """
    series = _series(spec)
    n_groups = max(len(s.get("values") or []) for s in series)
    cats = _labels(spec, n_groups)
    x = np.arange(n_groups, dtype=float)
    width = (0.8 if len(series) > 1 else 0.62) / len(series)
    chosen = highlighted(spec, cats, "'categories'")
    annotate = flag(spec, "annotate")
    drawn = [_numbers(s.get("values"), f"series[{i}].values") for i, s in enumerate(series)]
    fmt = fitting_format(spec, ".1f", np.concatenate(drawn)) if annotate else ".1f"

    tops = np.full(n_groups, -np.inf)
    bottoms = np.zeros(n_groups)
    offsets = []
    for i, s in enumerate(series):
        values = _numbers(s.get("values"), f"series[{i}].values", expect=n_groups)
        errors = (
            error_bars(s.get("errors"), f"series[{i}].errors", expect=n_groups)
            if s.get("errors")
            else np.zeros(n_groups)
        )
        offset = (i - (len(series) - 1) / 2) * width
        offsets.append(offset)
        own = PALETTE[i % len(PALETTE)]
        fills = [own if chosen is None or k in chosen else MUTED_FILL for k in range(n_groups)]
        ax.bar(
            x + offset,
            values,
            width * 0.92,
            label=literal(s.get("label")) if s.get("label") else None,
            color=own if chosen is None else fills,
            yerr=errors if s.get("errors") else None,
            capsize=2.5,
            error_kw={"elinewidth": 1.0, "ecolor": "#333333"},
            zorder=2,
        )
        if annotate:
            for xi, value, fill in zip(x + offset, values, fills, strict=True):
                side = "above" if value >= 0 else "below"
                beside(ax, _num(value, fmt), (xi, 0.0), side, gap=3.0, color=ink_on(fill))
        tops = np.maximum(tops, values + errors)
        bottoms = np.minimum(bottoms, values - errors)

    raw = spec.get("comparisons") or []
    if not isinstance(raw, list):
        raise SpecError(f"'comparisons' must be a list, got {type_name(raw)}")
    spans, labels, ends = [], [], []
    for i, comparison in enumerate(raw):
        if not isinstance(comparison, dict):
            raise SpecError(
                f"comparisons[{i}] must be an object, got {type_name(comparison)}. "
                'Each looks like {"a": 0, "b": 1, "label": "**"}'
            )
        pair = []
        for key in ("a", "b"):
            index = comparison.get(key)
            if isinstance(index, str) and literal(index) in cats:
                index = cats.index(literal(index))
            if isinstance(index, bool) or not isinstance(index, int):
                raise SpecError(
                    f"comparisons[{i}].{key} must be an integer category index or one of "
                    f"the categories ({', '.join(cats)}), got {index!r}"
                )
            if not 0 <= index < n_groups:
                raise SpecError(
                    f"comparisons[{i}].{key} is {index} but there are only {n_groups} "
                    f"categories (0..{n_groups - 1})"
                )
            pair.append(index)
        if pair[0] == pair[1]:
            raise SpecError(f"comparisons[{i}] compares category {pair[0]} with itself")
        label = comparison.get("label")
        if not isinstance(label, str) or not label.strip():
            raise SpecError(
                f"comparisons[{i}].label must be a non-empty string — the star or "
                'p-value IS the message a bracket carries (e.g. "**", "n.s.", "p<0.01")'
            )
        which = comparison.get("series")
        if which is not None:
            if isinstance(which, bool) or not isinstance(which, int):
                raise SpecError(
                    f"comparisons[{i}].series must be an integer series index, got {which!r}"
                )
            if not 0 <= which < len(series):
                raise SpecError(
                    f"comparisons[{i}].series is {which} but there are only "
                    f"{len(series)} series (0..{len(series) - 1})"
                )
        shift = offsets[which] if which is not None else 0.0
        low, high = min(pair), max(pair)
        spans.append((low + shift, high + shift))
        ends.append((low, high))
        labels.append(literal(label))

    low_y = float(min(0.0, bottoms.min()))
    high_y = float(tops.max())
    span = max(high_y - low_y, 1e-9)
    if spans:
        # Every bracket must clear the tallest bar it arches over, not merely
        # the tallest bar in the figure — otherwise a short comparison at the
        # left floats far above its own bars for no reason. The spacing is a
        # line of type, and stacking brackets stretches the axis that line is
        # measured on, so the two are settled together.
        points = value_pt()
        axis_in = axes_size_in(ax)[1]
        full, line = span, 0.0
        heights: list[float] = []
        for _ in range(6):
            line = min((points * 1.45 / 72.0) / axis_in * full, 0.3 * span)
            floors = [float(tops[a : b + 1].max()) + 0.5 * line for a, b in ends]
            heights = _stack_brackets(spans, floors, line, 0.06)
            full = max(heights) + line - low_y
        tick = 0.2 * line
        for (x0, x1), y, text in zip(spans, heights, labels, strict=True):
            nothing = text.strip().lower().rstrip(".") in {"n.s", "ns"}
            ax.plot(
                [x0, x0, x1, x1],
                [y - tick, y, y, y - tick],
                color="#BBBBBB" if nothing else "#4D4D4D",
                linewidth=0.9,
                solid_joinstyle="miter",
                zorder=4,
            )
            # Stars hang from the top of their line of type, words stand on it.
            stars = not text.strip("*")
            beside(
                ax,
                text,
                ((x0 + x1) / 2, y),
                "above",
                gap=-2.5 if stars else 1.0,
                color=SOFT_INK if nothing else INK,
                zorder=4,
            )
        high_y = max(high_y, max(heights) + line)
    ax.set_ylim(low_y - (0.04 * span if low_y < 0 else 0.0), high_y + 0.04 * span)

    ax.set_xticks(x, labels=cats)
    ax.set_xlim(-0.6, n_groups - 0.4)
    ax.tick_params(axis="x", length=0)
    if annotate:
        ax.grid(visible=False, axis="y")
    error_note(ax, spec)
    _star_key(ax, spec, labels)
    _legend(ax, spec, series)


def _star_key(ax, spec: dict, labels: list[str]) -> None:
    """Say under the plot what the stars on the brackets mean, and which test gave them."""
    levels = _numbers(spec.get("star_levels") or [0.05, 0.01, 0.001], "'star_levels'", expect=3)
    test = spec.get("test")
    if test is not None and (not isinstance(test, str) or not test.strip()):
        raise SpecError(f"'test' must name the test, such as \"Welch's t-test\", got {test!r}")
    parts = [
        f"{'*' * k} p < {level:g}"
        for k, level in enumerate(levels, start=1)
        if any(text.strip() == "*" * k for text in labels)
    ]
    if any(text.strip().lower().rstrip(".") in {"n.s", "ns"} for text in labels):
        parts.append("n.s. = not significant")
    if test:
        parts = [f"{literal(test)}: {parts[0]}", *parts[1:]] if parts else [literal(test)]
    if not labels or not parts:
        return
    # A part never breaks inside itself.
    room, lines = 0.85 * axes_size_in(ax)[0], [parts[0]]
    for part in parts[1:]:
        longer = f"{lines[-1]},  {part}"
        if text_width_in(longer, value_pt()) > room:
            lines.append(part)
        else:
            lines[-1] = longer
    ax.aii_note = "\n".join(filter(None, (getattr(ax, "aii_note", None), *lines)))
    if not spec.get("xlabel"):
        ax.xaxis.label.set(fontsize=value_pt(), color=SOFT_INK)


def render_radar(ax, spec: dict) -> None:
    """A closed polygon per method over three or more metrics on one circular axis.

    Each metric gets a spoke, each method a polygon through its values, drawn
    with explicit trigonometry on the ordinary Cartesian axes the caller
    supplied — a polar axes would mean creating one, which no renderer may
    do. Rings are labelled with the values they stand for, so the radial
    scale is readable rather than decorative.

    Choose it when the finding is a PROFILE — "ours trades a little accuracy
    for much better latency and cost" — across four to eight comparable
    metrics. It is the only chart here that shows the shape of a trade-off in
    one glance. Choose grouped ``bar`` instead when the reader needs to
    compare exact values (area on a radar exaggerates differences and depends
    on the arbitrary order of the spokes), and ``parallel`` when the metrics
    have wildly different units or there are more than about eight.

    Spec: ``categories`` (metric names, 3 or more), one ``series`` per method
    (``label`` + ``values``). Optional ``normalize``: ``"none"`` (default,
    one shared radial scale) or ``"axis"`` (each metric scaled to its own
    min/max across the methods, printed under the spoke name). Optional
    ``rlim`` ``[low, high]`` pins the shared scale; ``fmt`` formats the ring
    labels; ``highlight`` (a method's label) fills that polygon and turns the
    others into thin lines.
    """
    series = _series(spec)
    n = max(len(s.get("values") or []) for s in series)
    if n < 3:
        raise SpecError(
            f"a radar needs at least 3 metrics, got {n} — with two the polygon "
            'collapses to a line. Use "type": "bar" or "type": "dumbbell".'
        )
    cats = _labels(spec, n)
    data = np.vstack(
        [_numbers(s.get("values"), f"series[{i}].values", expect=n) for i, s in enumerate(series)]
    )
    fmt = number_format(spec, "fmt", "g")
    normalize = spec.get("normalize", "none")
    if normalize not in ("none", "axis"):
        raise SpecError(f'\'normalize\' must be "none" or "axis", got {normalize!r}')

    tips: list[str] = list(cats)
    if normalize == "axis":
        # Per-axis normalisation over two methods pins one to the rim and the
        # other to the centre on EVERY metric, whatever the real gap: a
        # 0.2-point difference and a 40-point difference draw identically.
        # That is a figure that misreports its data, which is the one thing
        # this family refuses to do.
        if len(series) < 3:
            raise SpecError(
                f"'normalize' is \"axis\" with only {len(series)} methods. Scaling each "
                "metric to its own min/max across two series puts one at the rim and "
                "the other at the centre on every spoke regardless of how close they "
                'are. Use "normalize": "none" with a shared radial scale, or "type": '
                '"dumbbell" if the per-metric gap is the finding.'
            )
        lows, highs = data.min(axis=0), data.max(axis=0)
        # A metric every method scores identically has no range to normalise
        # against; dividing by it would be a NaN drawn as a missing vertex.
        flat = highs - lows == 0
        scaled = np.where(flat, 0.5, (data - lows) / np.where(flat, 1.0, highs - lows))
        tips = [
            f"{c}\n{_num(lo, fmt)}–{_num(hi, fmt)}"
            for c, lo, hi in zip(cats, lows, highs, strict=True)
        ]
        rings, ring_text = np.array([0.25, 0.5, 0.75, 1.0]), None
    else:
        if spec.get("rlim") is not None:
            bounds = _numbers(spec.get("rlim"), "rlim", expect=2)
            r_lo, r_hi = float(bounds[0]), float(bounds[1])
            if r_hi <= r_lo:
                raise SpecError(f"'rlim' is [{r_lo:g}, {r_hi:g}] — low must be below high")
            if data.min() < r_lo or data.max() > r_hi:
                raise SpecError(
                    f"'rlim' is [{r_lo:g}, {r_hi:g}] but the values run "
                    f"{data.min():g}..{data.max():g}, so points would fall outside the "
                    "outer ring and be drawn as if they were on it. Widen it or drop it."
                )
        else:
            r_lo = min(0.0, float(data.min()))
            r_hi = r_lo + _nice_ceiling(float(data.max()) - r_lo)
        scaled = (data - r_lo) / (r_hi - r_lo)
        rings = np.array([0.25, 0.5, 0.75, 1.0])
        ring_text = [_num(r_lo + f * (r_hi - r_lo), fmt) for f in rings]

    # Clockwise from the top, which is how a reader scans a dial.
    angles = np.pi / 2 - 2 * np.pi * np.arange(n) / n
    cos, sin = np.cos(angles), np.sin(angles)
    closed = np.append(np.arange(n), 0)

    for radius in rings:  # the web, behind everything
        ax.plot(
            radius * cos[closed],
            radius * sin[closed],
            color="#D6D6D6",
            linewidth=0.7,
            zorder=1,
        )
    for c, s in zip(cos, sin, strict=True):
        ax.plot([0.0, c], [0.0, s], color="#D6D6D6", linewidth=0.7, zorder=1)

    names = [literal(s.get("label") or "") for s in series]
    chosen = highlighted(spec, names, "the series labels")
    for i, entry in enumerate(series):
        radii = scaled[i][closed]
        style = series_line_style(spec, entry, i, n, mark_single=True)
        front = chosen is not None and i in chosen
        if chosen is not None:
            style |= {"color": series_colour(i, chosen)}
            if front and len(chosen) == 1:
                style["linestyle"] = "-"
        ax.plot(
            radii * cos[closed],
            radii * sin[closed],
            linewidth=1.8 if chosen is None else (2.4 if front else 1.2),
            zorder=4 if front else 3,
            label=literal(entry.get("label")) if entry.get("label") else None,
            **style,
        )
        # One filled shape reads as a shape; three on top of each other mix
        # into colours that belong to nobody.
        if front or len(series) == 1:
            ax.fill(
                radii * cos[closed],
                radii * sin[closed],
                color=style["color"],
                alpha=0.14,
                zorder=2,
            )

    tip_r = 1.08
    label_pt = matplotlib.rcParams["font.size"] - 1
    axes_in = axes_size_in(ax)[0]
    if normalize == "none" and max(text_width_in(t, label_pt) for t in tips) > 0.2 * axes_in:
        tips = [textwrap.fill(t, 9, break_long_words=False) for t in tips]
    for c, s, name in zip(cos, sin, tips, strict=True):
        ax.text(
            tip_r * c,
            tip_r * s,
            name,
            ha="center" if abs(c) < 0.2 else ("left" if c > 0 else "right"),
            va="center" if abs(s) < 0.2 else ("bottom" if s > 0 else "top"),
            fontsize=label_pt,
            color=INK,
        )
    if ring_text is not None:
        # On the bisector between the first and last spoke, which is the one
        # direction guaranteed to have no spoke, no polygon vertex and no
        # metric name on it.
        bisector = np.pi / 2 + np.pi / n
        for radius, text in zip(rings, ring_text, strict=True):
            ax.text(
                radius * np.cos(bisector),
                radius * np.sin(bisector),
                text,
                ha="center",
                va="center",
                fontsize=max(7.0, label_pt - 1),
                color="#666666",
                bbox={
                    "facecolor": "white",
                    "edgecolor": "none",
                    "pad": 1.0,
                    "alpha": 0.85,
                },
                zorder=4,
            )

    # Reserve for the spoke names in X, and one line of type in Y: with an
    # equal aspect the axes BOX takes the shape of the limits, so equal room
    # on both sides would shrink the web into a band of whitespace.
    side_in = max(
        (text_width_in(t, label_pt) for t, c in zip(tips, cos, strict=True) if abs(c) >= 0.2),
        default=0.0,
    )
    if 2 * side_in > 0.62 * axes_in:
        longest = max(len(line) for tip in tips for line in tip.split("\n"))
        raise SpecError(
            f"the longest metric name is {longest} characters, and beside it the web would "
            "get less of the figure than the text. Shorten the names (explain them in the "
            "caption), or widen the figure with a bigger 'width_in'."
        )
    lines = max(tip.count("\n") + 1 for tip, c in zip(tips, cos, strict=True) if abs(c) < 0.7)
    # The web is as big as the tighter side allows: width less the names, or
    # height less a line of type above and below.
    names_h_in = lines * label_pt * 1.25 / 72.0
    radius_in = max(
        0.4,
        min(
            (axes_in - 2 * side_in) / (2 * tip_r),
            (axes_size_in(ax)[1] - 2 * names_h_in - 0.3) / (2 * tip_r),
        ),
    )
    x_limit = tip_r + side_in / radius_in
    y_limit = tip_r + names_h_in / radius_in
    ax.set_xlim(-x_limit, x_limit)
    ax.set_ylim(-y_limit, y_limit)
    ax.set_aspect("equal", adjustable="box")
    ax.grid(visible=False)
    ax.axis("off")
    _legend_below(ax, spec, series, clear_in=0.0)


#: Lines named at their own right end; past this many a legend reads better.
_NAMED_LINES = 8
#: Up to this many lines can be followed one by one, so none may hide another.
_FOLLOWED_LINES = 12


def _side_by_side(scaled: np.ndarray, gap: float) -> np.ndarray:
    """Heights moved apart by ``gap`` on every axis where lines share a point.

    Neighbours in the bundle keep the order they arrive and leave in, so no
    crossing is added.
    """
    out = scaled.copy()
    for j in range(scaled.shape[1]):
        around = scaled[:, [max(0, j - 1), min(scaled.shape[1] - 1, j + 1)]].mean(axis=1)
        order = np.lexsort((around, scaled[:, j]))
        out[order, j] = spread(scaled[order, j], gap, 0.0, 1.0)
    return out


def render_parallel(ax, spec: dict) -> None:
    """Parallel coordinates — one polyline per configuration across independently scaled axes.

    Every axis is a vertical line scaled to its OWN min and max, both printed
    at the ends, so quantities in different units (learning rate, batch size,
    accuracy) sit side by side without one flattening the others. A
    configuration is one polyline crossing all of them.

    Choose it for a hyperparameter sweep or any multi-column results table
    where the question is which settings travel together: a line that runs
    high on the objective axis can be traced back across every setting that
    produced it, which no arrangement of bars will show. Choose ``radar``
    instead for a small number of comparable metrics where the profile shape
    is the point, ``scatter`` for exactly two variables, and ``heatmap`` when
    the sweep is a full grid over two settings.

    Note the two things this chart cannot do: adjacent axes only reveal
    relationships between NEIGHBOURS, so the column order is part of the
    argument, and past roughly thirty lines it saturates into a solid band.
    With more than a handful of lines, ``highlight`` the one the text is about.

    Spec: ``categories`` (axis names, 2 or more), one ``series`` per
    configuration (``label`` + one ``values`` entry per axis); up to eight
    are named at their right end, more get a legend. Optional ``highlight``
    (labels that keep their colour and name while the rest turn thin, grey and
    nameless; a single one also gets its value printed at every axis). Lines
    that share a point run a hair apart there, so each can be followed.
    ``log_axes`` (names of the axes to scale by ratio, such as a learning
    rate), ``fmt`` (default ``"g"``) for the printed min/max.
    """
    series = _series(spec)
    k = max(len(s.get("values") or []) for s in series)
    if k < 2:
        raise SpecError(
            f"parallel coordinates need at least 2 axes, got {k} — with one there is "
            'nothing to connect. Use "type": "bar" or "type": "lollipop".'
        )
    names = _labels(spec, k)
    data = np.vstack(
        [_numbers(s.get("values"), f"series[{i}].values", expect=k) for i, s in enumerate(series)]
    )
    fmt = number_format(spec, "fmt", "g")

    lows, highs = data.min(axis=0), data.max(axis=0)
    scaling = data.copy()
    log_axes = spec.get("log_axes")
    if log_axes is not None:
        wanted = [log_axes] if isinstance(log_axes, str) else log_axes
        shown = [literal(w) for w in wanted] if isinstance(wanted, list) else []
        unknown = [w for w in shown if w not in names]
        if not shown or unknown:
            raise SpecError(
                f"'log_axes' must name axes from 'categories' ({', '.join(names)}), "
                f"got {log_axes!r}"
            )
        for j in (names.index(w) for w in shown):
            require_positive(data[:, j], f"the axis {names[j]!r}", "y")
            scaling[:, j] = np.log(data[:, j])
    # An axis on which every configuration scored the same has no range: put
    # the lines through its midpoint and print the one value, rather than
    # dividing by zero and drawing a polyline with a hole in it.
    floor, reach = scaling.min(axis=0), np.ptp(scaling, axis=0)
    flat = reach == 0
    scaled = np.where(flat, 0.5, (scaling - floor) / np.where(flat, 1.0, reach))
    if len(series) <= _FOLLOWED_LINES:
        scaled = _side_by_side(scaled, 3.0 / 72.0 / axes_size_in(ax)[1])

    x = np.arange(k, dtype=float)
    for j in x:
        ax.plot([j, j], [0.0, 1.0], color="#BBBBBB", linewidth=1.0, zorder=1)
    labels = [literal(s["label"]) if s.get("label") else "" for s in series]
    chosen = highlighted(spec, labels, "the series labels")
    for i, entry in enumerate(series):
        style = series_line_style(spec, entry, i, k, mark_single=True)
        front = chosen is None or i in chosen
        if not front:
            style = {"color": MUTED_LINE}
        elif chosen is not None:
            style |= {"linestyle": "-", "color": series_colour(i, chosen)}
        ax.plot(
            x,
            scaled[i],
            linewidth=1.0 if not front else (1.6 if chosen is None else 2.6),
            zorder=2 if not front else 3,
            label=labels[i] or None,
            **style,
        )

    tick_pt = matplotlib.rcParams["xtick.labelsize"]
    end_pt = max(7.0, tick_pt - 1)
    only = next(iter(chosen)) if chosen is not None and len(chosen) == 1 else None
    for j, lo, hi, is_flat in zip(range(k), lows, highs, flat, strict=True):
        # The picked-out line's value: in its colour where it is an end of the axis,
        # beside the line everywhere else.
        own = None if only is None else data[only, j]
        ink = readable_ink(PALETTE[0])
        ax.text(
            j,
            1.035,
            _num(hi, fmt),
            ha="center",
            va="bottom",
            fontsize=end_pt,
            color=ink if own == hi else SOFT_INK,
        )
        if not is_flat:
            ax.text(
                j,
                -0.035,
                _num(lo, fmt),
                ha="center",
                va="top",
                fontsize=end_pt,
                color=ink if own == lo else SOFT_INK,
            )
        if own is not None and own not in (lo, hi):
            y_own = scaled[only]
            # On the side the line leaves free: under a peak's shoulder it would cross.
            after = y_own[j + 1] if j + 1 < k else y_own[j]
            side = "below" if after > y_own[j] else "above"
            if not 0.1 < y_own[j] < 0.9:  # clear of the number at the axis' end
                side = "below" if y_own[j] > 0.5 else "above"
            text = _num(own, fmt)
            ax.annotate(
                text,
                (j, y_own[j]),
                xytext=(4.0, -4.0 if side == "below" else 4.0),
                textcoords="offset points",
                ha="left" if j + 1 < k else "right",
                va="top" if side == "below" else "bottom",
                fontsize=end_pt,
                color=ink,
                bbox={
                    "facecolor": "white",
                    "edgecolor": "none",
                    "pad": 0.8,
                    "alpha": 0.85,
                },
                zorder=4,
            )

    # Wrap the axis names to their own column width. Rotating them instead
    # would tilt them into the min-value text sitting directly above.
    slot_chars = max(6, int(axes_size_in(ax)[0] * 72 / (k * tick_pt * 0.52)))
    wrapped = [textwrap.fill(name, slot_chars, break_long_words=False) for name in names]
    ax.set_xticks(x, labels=wrapped)
    # Push the names clear of the min-value text drawn just under each axis.
    ax.tick_params(axis="x", length=0, pad=14)
    ax.set_xlim(-0.35, k - 0.65)
    ax.set_ylim(-0.09, 1.11)
    ax.yaxis.set_visible(False)
    category_axis(ax, "y")  # rows are the compared axes, not a number scale
    # No frame at all: the vertical rules ARE the axes here, and a y-axis or a
    # baseline spine would be a scale the chart does not have.
    for side in ("left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.grid(visible=False)
    pinned = spec.get("xlim") is not None or spec.get("ylim") is not None
    # Grey lines are the field the chosen one is seen against: they need no names.
    named = [i for i in range(len(series)) if chosen is None or i in chosen]
    if len(series) > 1 and all(labels) and not legend_place(spec) and not pinned:
        ax.set_xlim(-0.35, k - 0.94)
        if len(named) <= _NAMED_LINES and label_line_ends(
            ax, [labels[i] for i in named], x[-1], [scaled[i, -1] for i in named]
        ):
            return
    if chosen is not None and len(series) > 1:
        raise SpecError(
            f"the names of the {len(named)} highlighted lines do not fit at their ends, and a "
            "legend cannot tell the grey ones apart. Give them short labels, drop "
            "'legend_loc', 'xlim' and 'ylim', or highlight fewer."
        )
    name_lines = max(name.count("\n") + 1 for name in wrapped)
    _legend_below(ax, spec, series, clear_in=(14 + name_lines * 1.35 * tick_pt) / 72.0)


_LYING_ROWS = canvas_of_rows("categories", 0.3, 0.85)


def _standing_or_rows(wide: str, narrow: str):
    """``orient: "h"`` lies the bars down, and then their number sets the height."""
    standing = canvas(wide, narrow)

    def pick(spec: dict, width: float) -> str:
        return (_LYING_ROWS if spec.get("orient") == "h" else standing)(spec, width)

    return pick


def _lollipop_canvas(spec: dict, width: float) -> str:
    """Its rows are the default, unlike the waterfall's."""
    return (canvas("2:1", "4:3") if spec.get("orient") == "v" else _LYING_ROWS)(spec, width)


DEFAULT_ASPECTS.update(
    {
        "slope": canvas("3:2", "5:4"),
        "dumbbell": canvas_of_rows("categories", 0.3, 1.1),
        "lollipop": _lollipop_canvas,
        "waterfall": _standing_or_rows("2:1", "4:3"),
        "diverging": _LYING_ROWS,
        "bar_sig": canvas("2:1", "5:4"),
        "radar": canvas("3:2", "8:7"),
        "parallel": canvas("2:1", "5:4"),
    }
)

COMPARE_RENDERERS = {
    **VERSUS_RENDERERS,
    "slope": render_slope,
    "dumbbell": render_dumbbell,
    "lollipop": render_lollipop,
    "waterfall": render_waterfall,
    "diverging": render_diverging,
    "bar_sig": render_bar_sig,
    "radar": render_radar,
    "parallel": render_parallel,
}
