"""Schedules, joint distributions, diagnostics, composition, attrition,
nominal grids and vector fields.

The types here fill gaps the other families leave: figures that are common
in a methods or appendix section rather than in the results table, but that
get hand-rolled every time because no generator covers them.
"""

from __future__ import annotations

from itertools import pairwise
from typing import Any, cast

import matplotlib
import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SpecError,
    cell_font_pt,
    colour_map,
    draw_legend,
    flag,
    ink_on,
    labels_for,
    legend_place,
    number_format,
    number_option,
    numbers,
    readable_ink,
    require_annotations_fit,
    require_positive,
    series_line_style,
    series_marker,
    series_of,
)
from chart_labels import (
    INK,
    SOFT_INK,
    axes_size_in,
    beside,
    canvas,
    canvas_of_rows,
    category_axis,
    highlighted,
    label_line_ends,
    quiet_rows,
    row_axes_width_in,
    series_colour,
    text_width_in,
    value_pt,
    wrapped,
)
from chart_style import (
    PALETTE,
    SEQUENTIAL_CMAP,
    compact,
    content_places,
    literal,
    place_legend,
    series_style,
)
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator


def _inked(name: str, start: float):
    """The colour map ``name`` without its palest end, which thin or lone marks need to be seen."""
    return ListedColormap(matplotlib.colormaps[name](np.linspace(start, 1.0, 256)), name=name)


def _limits_pinned(spec: dict) -> bool:
    """Whether the spec sets an axis range, which is applied after drawing.

    A name placed at a line's end before that would be left behind.
    """
    return spec.get("xlim") is not None or spec.get("ylim") is not None


def render_step(ax, spec: dict) -> None:
    """A piecewise-constant series — the value holds, then jumps.

    For anything that changes at discrete moments and is CONSTANT between
    them: a learning-rate schedule, a batch-size ramp, a policy or config
    that switched at a known step. Choose over ``line``, which draws a
    sloped segment between points and so implies the value passed through
    every intermediate level — for a schedule that is simply false, and a
    reader will take the slope literally. ``where`` may be ``post`` (the
    default, value holds forward from each x), ``pre`` (it holds backward
    into each x), or ``mid`` (it changes halfway between them).

    ``markers`` puts a dot at each actual sample, which separates the measured
    points from the held value between them; ``false`` draws none at all. Up to four series that end
    together are named at their right end; ``legend_loc`` asks for a legend.
    """
    series = series_of(spec)
    where = spec.get("where", "post")
    if where not in ("post", "pre", "mid"):
        raise SpecError(f"'where' must be post, pre or mid, got {where!r}")
    # Read BEFORE the loop: the axis was switched to log after every series had
    # been drawn, so nothing was in a position to refuse a zero. `line`,
    # `scatter`, `scaling` and `pareto` all call `require_positive` and `step`
    # did not — measured, a step series containing 0.0 with `logy: true` drew
    # at exit 0 with matplotlib masking the point, which is the exact silent
    # data loss README.md says this check exists to stop.
    log_y = flag(spec, "logy")
    ends: list[tuple[float, float]] = []
    for i, s in enumerate(series):
        y = numbers(s.get("values"), f"series[{i}].values")
        if log_y:
            require_positive(y, f"series[{i}].values", "y")
        raw_x = s.get("x") or spec.get("x")
        x = numbers(raw_x, f"series[{i}].x", expect=y.size) if raw_x else np.arange(y.size)
        style = series_line_style(spec, s, i, y.size)
        if flag(spec, "markers"):
            # Every sample, not a thinned run: the option exists to show
            # where the measurements are.
            style.pop("markevery", None)
            style.setdefault("marker", "o")
            style.setdefault("markersize", 4)
        elif not flag(spec, "markers", True):
            # Few points are marked by default; this turns that off.
            style.pop("marker", None)
        label = literal(s["label"]) if s.get("label") else None
        ax.step(x, y, where=where, label=label, **{**style, "linewidth": 2.0})
        ends.append((float(x[-1]), float(y[-1])))
    if log_y:
        ax.set_yscale("log")
    names = [literal(s["label"]) if s.get("label") else "" for s in series]
    together = len({x for x, _ in ends}) == 1
    direct = not legend_place(spec) and not _limits_pinned(spec)
    if direct and together and 1 < len(series) <= 4 and all(names):
        ax.set_xlim(right=ends[0][0] * 1.012)
        ax.set_ylim(*ax.get_ylim())
        if label_line_ends(ax, names, ends[0][0], [y for _, y in ends]):
            return
    draw_legend(ax, spec, series)


#: Whole-number scales up to this many steps get one square for each pair of values.
_MAX_STEPS = 30


def _whole_steps(values: np.ndarray) -> np.ndarray | None:
    """Edges round every whole number, or ``None`` when these are not steps of a scale."""
    low, high = float(values.min()), float(values.max())
    if not 1 <= high - low <= _MAX_STEPS or np.any(values != np.round(values)):
        return None
    return np.arange(low - 0.5, high + 1.0)


def render_hist2d(ax, spec: dict) -> None:
    """How often each pair of values occurs, as a grid of squares.

    For two quantities that come in WHOLE STEPS: grades from two reviewers,
    answers on a scale of ten, small counts. A scatter prints all pairs of the
    same two grades on one spot; here each square is one pair of values and
    its shade says how often it came up. Choose ``hexbin`` for thousands of
    points measured on a continuous scale, where squares would invent steps,
    and ``heatmap`` with ``annotate`` when the exact counts must be read.

    Spec: one ``series`` with ``x`` and ``values``. Whole numbers over at most
    30 steps get a square each and no ``bins``; ``bins`` (a number, default 40)
    cuts both axes into that many otherwise. ``cbar_label`` says what is counted.
    ``cmap`` overrides the sequential default; the rainbow family is refused,
    because density is the only thing this figure encodes.
    """
    series = series_of(spec)
    s = series[0]
    x = numbers(s.get("x"), "series[0].x")
    y = numbers(s.get("values") or s.get("y"), "series[0].values", expect=x.size)
    steps = (_whole_steps(x), _whole_steps(y)) if spec.get("bins") is None else (None, None)
    bins = 40 if spec.get("bins") is None else spec["bins"]
    # Only the minimum is checked here. The shared `bins` gate in chart_validate
    # already refuses non-integers, bools and anything below 1, and it runs
    # first — so a bool or a float never reaches this line, and 1 is the single
    # value this adds. A 1x1 hist2d is one box holding every point, which is a
    # colourbar and no information.
    if bins < 2:
        raise SpecError(f"'bins' must be an integer of at least 2, got {bins!r}")
    ramp = _inked(colour_map(spec, SEQUENTIAL_CMAP), 0.15)
    # ``cmin``: a cell nothing fell into stays paper. Painted as the bottom of
    # the ramp, "no data" and "one point" were the same colour.
    edges = [bins if own is None else own for own in steps]
    *_, mesh = ax.hist2d(x, y, bins=edges, cmap=ramp, cmin=1)
    own_x, own_y = steps
    if own_x is not None and own_y is not None:
        mesh.set(edgecolor="white", linewidth=0.8)
        for axis, own in ((ax.xaxis, own_x), (ax.yaxis, own_y)):
            every = max(1, round((own.size - 1) / 10))
            axis.set_ticks(np.arange(own[0] + 0.5, own[-1], every))
        # The same scale twice: equal grades then lie on the true diagonal.
        if own_x.size == own_y.size:
            ax.set_aspect("equal")
    ax.grid(visible=False)
    if ax.get_aspect() == "auto":
        bar = ax.figure.colorbar(mesh, ax=ax, fraction=0.046, pad=0.03)
    else:  # beside the grid itself, which is narrower than its place on the page
        bar = ax.figure.colorbar(mesh, cax=ax.inset_axes((1.03, 0.0, 0.05, 1.0)))
    bar.set_label(literal(spec.get("cbar_label", "Count")))
    bar.locator = MaxNLocator(nbins=5, integer=True, steps=[1, 2, 5, 10])
    bar.update_ticks()
    bar.outline.set_visible(False)


def _margin_notes(ax, notes: list[tuple[str, float, str]]) -> None:
    """Names in the right margin, each at its height, moved apart where they would touch."""
    if not notes:
        return
    low, high = ax.get_ylim()
    line = value_pt() * 1.25 / 72.0 / axes_size_in(ax)[1] * (high - low)
    ranked = sorted(notes, key=lambda note: note[1])
    halves = [line * (text.count("\n") + 1) / 2 for text, *_ in ranked]
    at = [y for _, y, _ in ranked]
    for i in range(1, len(at)):  # upwards, then back down from the top edge
        at[i] = max(at[i], at[i - 1] + halves[i - 1] + halves[i])
    ceiling = high
    for i in reversed(range(len(at))):
        at[i] = min(at[i], ceiling - halves[i])
        ceiling = at[i] - halves[i]
    for (text, _, ink), y in zip(ranked, at, strict=True):
        ax.annotate(
            text,
            xy=(1.0, y),
            xycoords=("axes fraction", "data"),
            xytext=(4.0, 0.0),
            textcoords="offset points",
            va="center",
            fontsize=value_pt(),
            color=ink,
            linespacing=1.15,
            annotation_clip=False,
        )


def _beside_free_point(
    ax,
    text: str,
    points: np.ndarray,
    marked: np.ndarray,
    *,
    curve: np.ndarray,
    margin_in: float,
) -> None:
    """Print ``text`` beside the marked point that has the most room for it."""
    axes_w, axes_h = axes_size_in(ax)
    axes_w -= margin_in
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    scale = np.array([axes_w / (x1 - x0), axes_h / (y1 - y0)])
    everything = points * scale
    if len(curve):
        steps = np.linspace(0.0, len(curve) - 1.0, 200)
        dense = [np.interp(steps, np.arange(len(curve)), axis) for axis in curve.T]
        everything = np.vstack([everything, np.column_stack(dense) * scale])
    wide, tall = text_width_in(text, value_pt()) + 0.1, value_pt() * 1.3 / 72.0
    best = None
    for point in points[marked]:
        px, py = point * scale
        for side, left in (("right", px + 0.05), ("left", px - 0.05 - wide)):
            if left < x0 * scale[0] + 0.15 or left + wide > x1 * scale[0]:
                continue
            dx = np.clip(everything[:, 0], left, left + wide) - everything[:, 0]
            dy = np.clip(everything[:, 1], py - tall / 2, py + tall / 2) - everything[:, 1]
            others = np.any(everything != (px, py), axis=1)
            room = float(np.hypot(dx, dy)[others].min(initial=9.0))
            if best is None or room > best[0] + 1e-9:
                best = (room, tuple(point), side)
    if best is not None:
        beside(
            ax,
            text,
            best[1],
            best[2],
            gap=5.0,
            color=readable_ink(PALETTE[1]),
            zorder=5,
        )


def render_residual(ax, spec: dict) -> None:
    """Residuals against fitted values, with the zero line.

    The standard regression diagnostic, and the figure that shows whether a
    model's errors are structured. A healthy plot is a formless band around
    zero; a funnel means the variance grows with the prediction, and a curve
    means the model is missing a term. Choose over ``scatter`` of predicted
    against actual, where both of those failures hide along the diagonal —
    the eye is far better at spotting a pattern against a horizontal line
    than a departure from a 45-degree one.

    Takes ``x``/``values`` like every other type, and also accepts ``fitted``
    and ``residuals`` under their own names, which read better in a spec
    written for this chart. ``band`` (a number ``k``) shades ±k standard
    deviations and names it on the figure; with one series the points outside
    it turn amber and are counted. ``trend`` draws the average residual of ten
    equal groups along the x-axis, which is where a missed curve shows first;
    ``trend_note`` says beside that line's end what it shows, in a few words
    ("fit too low at both ends").
    """
    series = series_of(spec)
    points = []
    for i, s in enumerate(series):
        fitted = numbers(s.get("x") or s.get("fitted"), f"series[{i}].x")
        resid = numbers(
            s.get("values") or s.get("residuals"),
            f"series[{i}].values",
            expect=fitted.size,
        )
        # In one fixed order, so the picture does not depend on the rows' order.
        order = np.lexsort((resid, fitted))
        points.append((fitted[order], resid[order]))
    along, every = (np.concatenate(axis) for axis in zip(*points, strict=True))
    # A band is symmetric, so -2 has always drawn the same one as 2.
    k = abs(number_option(spec, "band", 0.0))
    reach = k * float(np.std(every))
    for i, (s, (fitted, resid)) in enumerate(zip(series, points, strict=True)):
        colour = series_style(i)["color"]
        label = literal(s["label"]) if s.get("label") else None
        ax.scatter(
            fitted,
            resid,
            s=20,
            alpha=0.7,
            color=[PALETTE[1] if abs(r) > reach else colour for r in resid]
            if reach and len(series) == 1
            else colour,
            marker=series_marker(spec, s, i),
            edgecolors="none",
            label=label,
        )
    ax.axhline(0.0, color="#333333", linewidth=1.0, zorder=1.5)
    ax.grid(visible=False)
    notes: list[tuple[str, float, str]] = []
    if reach:
        # A ±k·sigma envelope, so "inside the band" is a judgement the figure
        # makes rather than one the reader has to eyeball.
        ax.axhspan(-reach, reach, color="#999999", alpha=0.16, linewidth=0, zorder=0)
        notes += [
            (f"{sign}{k:g} SD", edge, SOFT_INK)
            for edge, sign in ((reach, "+"), (-reach, "\N{MINUS SIGN}"))
        ]
    curve = np.empty((0, 2))
    said = spec.get("trend_note")
    if flag(spec, "trend"):
        groups = np.array_split(np.argsort(along, kind="stable"), min(10, max(1, along.size // 5)))
        curve = np.array([[along[g].mean(), every[g].mean()] for g in groups])
        ax.plot(*curve.T, color=INK, linewidth=2.0, zorder=4)
        if said is not None and (not isinstance(said, str) or not said.strip()):
            raise SpecError(f"'trend_note' must be a few words, got {said!r}")
        name = "average" + (f":\n{wrapped(literal(said), value_pt(), 0.8)}" if said else "")
        notes.append((name, float(curve[-1, 1]), INK))
    ax.set_xlim(*ax.get_xlim())
    ax.set_ylim(*ax.get_ylim())
    _margin_notes(ax, notes)
    outside = int(np.sum(np.abs(every) > reach)) if reach and len(series) == 1 else 0
    if outside:
        _beside_free_point(
            ax,
            f"{outside} of {every.size} outside",
            np.column_stack([along, every]),
            np.abs(every) > reach,
            curve=curve,
            margin_in=max(text_width_in(text, value_pt()) for text, *_ in notes),
        )
    draw_legend(ax, spec, series)


#: Parts behind a highlighted one: calm greys that differ where they touch.
_PART_GREYS = (
    "#C6CBD1",
    "#E3E7EB",
    "#A5ADB5",
    "#D5D9DE",
    "#B4BAC1",
    "#EDEFF2",
    "#959EA7",
)


def _part_fills(count: int, chosen: set[int] | None) -> list[str]:
    """A colour for each part of a whole: its own, or by ``highlight`` blue and greys."""
    if chosen is None:
        return [PALETTE[i % len(PALETTE)] for i in range(count)]
    greys = iter(_PART_GREYS * (count // len(_PART_GREYS) + 1))
    return [series_colour(i, chosen) if i in chosen else next(greys) for i in range(count)]


def render_stacked_pct(ax, spec: dict) -> None:
    """Composition as percentages — every bar fills the full height.

    For how a whole DIVIDES when the total is not the point: what share of
    tokens each stage consumed, what fraction of errors each class
    contributed. Choose over stacked ``bar`` when the categories have very
    different totals and you want to compare their makeup rather than their
    size — a raw stack makes a small category's composition unreadable next
    to a large one. Never use it when the totals matter; normalising throws
    them away.

    Say in ``ylabel`` what is shared out ("Share of tokens (%)").
    ``show_totals`` prints each bar's own total above it, so a reader can tell a
    share of 40 from a share of 4,000; ``total_unit`` then says at the first of
    them what is counted ("tokens"), and ``fmt`` how they look (``12500`` is
    ``12.5k`` by default). ``highlight`` (one part, or a list) keeps that part in
    colour and turns the others grey: take it when the finding is about one part.
    The parts are named beside the last bar, or in a legend when they do not fit
    there or ``legend_loc`` asks for one.
    """
    series = series_of(spec)
    n = max(len(s.get("values") or []) for s in series)
    cats = labels_for(spec, n)
    stacks = [
        numbers(s.get("values"), f"series[{i}].values", expect=n) for i, s in enumerate(series)
    ]
    for i, col in enumerate(stacks):
        if np.any(col < 0):
            raise SpecError(
                f"series[{i}].values has a negative. A percentage stack has no "
                "honest rendering of one — the share would exceed the whole."
            )
    total = np.sum(stacks, axis=0)
    if np.any(total <= 0):
        bad = [cats[j] for j in np.where(total <= 0)[0]]
        raise SpecError(f"categories {bad} total zero, so they have no composition to show")

    names = [literal(s["label"]) if s.get("label") else "" for s in series]
    chosen = highlighted(spec, names, "the series labels")
    fills = _part_fills(len(series), chosen)
    x = np.arange(n)
    bottom = np.zeros(n)
    number_size = max(7.5, value_pt() - 0.5)
    # A number goes into its band only where the band is taller than the type.
    fits = max(6.0, 100.0 * number_size * 1.2 / 72.0 / axes_size_in(ax)[1])
    for i, col in enumerate(stacks):
        share = 100.0 * col / total
        ax.bar(
            x,
            share,
            0.68,
            bottom=bottom,
            label=names[i] or None,
            color=fills[i],
            edgecolor="white",
            linewidth=1.0,
        )
        if flag(spec, "annotate"):
            for xi, base, height in zip(x, bottom, share, strict=True):
                if height >= fits:
                    ax.text(
                        xi,
                        base + height / 2,
                        f"{height:.0f}%",
                        ha="center",
                        va="center",
                        fontsize=number_size,
                        # NOT a fixed white: the palette runs from a dark
                        # blue to a pale yellow, and white on the amber band
                        # measured 2.6:1 against a 4.5:1 minimum.
                        color=ink_on(fills[i]),
                    )
        bottom += share
    ax.set_xticks(x, labels=cats)
    ax.set_ylim(0, 100)
    ax.set_ylabel(literal(spec.get("ylabel") or "Share (%)"))
    ax.grid(visible=False)
    ax.tick_params(axis="x", length=0)
    unit = spec.get("total_unit")
    if flag(spec, "show_totals"):
        if not isinstance(unit, str) or not unit.strip():
            raise SpecError(
                "'show_totals' needs 'total_unit', what is counted, such as 'tokens': "
                f"nobody can tell what {compact(float(total[0]))} above a bar means"
            )
        fmt = number_format(spec, "fmt", "")
        sums = [
            compact(float(f"{v:.3g}"))
            if not fmt and total.max() >= 10_000
            else f"{v:{fmt or ',.0f'}}"
            for v in total
        ]
        # The first says what is counted, below its number where the bar is narrow.
        aside = max(text_width_in(name, value_pt()) for name in names)
        axes_in = axes_size_in(ax)[0]
        slot = (axes_in - (aside if aside <= 0.4 * axes_in else 0.0)) / (n + 0.4)
        sums[0] = f"{sums[0]} {literal(unit)}"
        if text_width_in(sums[0], value_pt()) > 0.95 * slot:
            number, _, what = sums[0].partition(" ")
            sums = [f"{number}\n{wrapped(what, value_pt(), 0.95 * slot)}", *sums[1:]]
        lines = sums[0].count("\n") + 1
        # The totals get a line of their own above 100%, inside the axes, so a
        # legend that goes above the plot goes above them too.
        height_in = axes_size_in(ax)[1]
        if content_places(ax.figure) != 1:
            height_in *= 0.55  # headings and tilted names take the rest of a cell
        height = (40.0 + 120.0 * lines) * value_pt() / 72.0 / height_in
        ax.set_ylim(0, 100.0 + height)
        ax.spines["left"].set_bounds(0, 100)
        for xi, text in zip(x, sums, strict=True):
            # Numbers in one line, whatever stands under the first.
            text += "\n" * (lines - 1 - text.count("\n"))
            beside(ax, text, (xi, 100.0), "above", gap=3.0, color=SOFT_INK)
    if all(names) and not legend_place(spec) and not _limits_pinned(spec):
        ax.set_xlim(-0.5, n - 1 + 0.42)
        last = np.array([col[-1] for col in stacks]) * 100.0 / total[-1]
        if label_line_ends(ax, names, n - 1 + 0.34, np.cumsum(last) - last / 2):
            return
    # The stack fills the axes to 100% by construction, so there is never
    # room inside for a legend.
    draw_legend(ax, spec, series, headroom=False, outside=True)


def render_funnel(ax, spec: dict) -> None:
    """Stage-by-stage attrition, each stage a bar with what survived it.

    For a pipeline that loses volume at every step — candidates generated,
    passing a filter, reaching evaluation, published — where the DROP is the
    finding. Three columns give each stage's count, its share of the first
    stage and its share of the stage before; the grey end of a bar is what was
    lost there. Choose over a plain ``barh`` when the stages are sequential
    and the losses compound. Choose ``sankey`` with ``stages`` when it matters
    WHY things were lost, and ``study_flow`` for people in a study.

    Spec: ``categories`` (the stages) and one ``series`` with ``values`` that
    never rise.
    """
    series = series_of(spec)
    values = numbers(series[0].get("values"), "series[0].values")
    if values.size < 2:
        raise SpecError("a funnel needs at least two stages")
    if np.any(np.diff(values) > 0):
        rising = [i for i in range(1, values.size) if values[i] > values[i - 1]]
        raise SpecError(
            f"stage(s) {rising} are LARGER than the stage above. A funnel shows "
            "attrition, so a rising stage means the stages are out of order or "
            "this is not a funnel — use 'bar'."
        )
    stages = labels_for(spec, values.size)
    y = np.arange(values.size)
    top = float(values[0])
    if top <= 0:
        raise SpecError("the first stage is zero, so there is nothing to follow down the funnel")
    ax.barh(y, values, 0.62, color=PALETTE[0], zorder=2)
    # What each stage lost, as the pale rest of the stage above it.
    ax.barh(
        y[1:],
        values[:-1] - values[1:],
        0.62,
        left=values[1:],
        color="#E3E7EB",
        zorder=1,
    )

    # Three columns at the right, each with its heading once. The first stage is all
    # there is, so it has no share.
    columns = [
        ("number", [f"{v:,.0f}" for v in values]),
        ("of all", ["", *(f"{100.0 * v / top:.0f}%" for v in values[1:])]),
        (
            "kept from\nstep before",
            ["", *(f"{100.0 * v / p:.0f}%" if p else "" for p, v in pairwise(values))],
        ),
    ]
    points = value_pt()
    axis_in = row_axes_width_in(ax, stages)
    if axis_in < 2.2:
        columns[2] = ("of step\nbefore", columns[2][1])
    widths = [
        max(text_width_in(t, points) for t in (head, *cells)) + 0.14 for head, cells in columns
    ]
    if sum(widths) > 0.62 * axis_in:
        columns, widths = columns[:2], widths[:2]
    lines = 1 + max(head.count("\n") for head, _ in columns)
    ax.set_xlim(0, top / (1.0 - min(0.66, sum(widths) / axis_in)))
    right = 0.0
    for (head, cells), width in reversed(list(zip(columns, widths, strict=True))):
        for text, y_at, va, ink in [(head, -0.42, "bottom", SOFT_INK)] + [
            (cell, yi, "center", INK) for yi, cell in zip(y, cells, strict=True) if cell
        ]:
            ax.annotate(
                text,
                (1.0, y_at),
                xycoords=("axes fraction", "data"),
                xytext=(-72.0 * right, 0.0),
                textcoords="offset points",
                ha="right",
                va=va,
                multialignment="right",
                linespacing=1.1,
                fontsize=points,
                color=ink,
                annotation_clip=False,
            )
        right += width
    # The grey is named once, where most was lost.
    lost = values[:-1] - values[1:]
    most = int(np.argmax(lost))
    bar_in = axis_in - sum(widths)
    if lost[most] / top * bar_in > text_width_in("lost here", points) + 0.1:
        ax.text(
            values[most + 1] + lost[most] / 2,
            most + 1,
            "lost here",
            ha="center",
            va="center",
            fontsize=points,
            color=SOFT_INK,
        )
    ax.set_yticks(y, labels=stages)
    share = min(0.4, (lines * points * 1.2 + 3.0) / 72.0 / axes_size_in(ax)[1])
    ax.set_ylim(values.size - 0.5, -0.5 - values.size * share / (1.0 - share))
    quiet_rows(ax)
    category_axis(ax, "y")
    if not spec.get("xlabel"):
        ax.set_xlabel("Count")


# A discrete legend is a lookup table, and past this many entries the reader
# is matching swatches rather than reading the grid. It is also where the
# palette runs out: beyond eight the colours repeat exactly, so two different
# levels would be drawn identically and the figure would be wrong, not merely
# crowded.
MAX_CATMAP_LEVELS = len(PALETTE)


#: The palette's amber, green, violet and on, halfway to the white of the page.
_KIND_TINTS = (
    "#F3CF90",
    "#8FD0BC",
    "#E3B8DA",
    "#A9CDE4",
    "#D9C3A5",
    "#C9C9C9",
    "#EFE3A0",
)
_EMPTY_FILL = "#ECEEF0"


def _kind_colours(spec: dict, levels: list[str]) -> list[str]:
    """One colour per kind: the palette in order, unless the spec says which one matters."""
    shown = [literal(level) for level in levels]
    chosen = highlighted(spec, shown, "'levels'")
    raw = spec.get("empty")
    wanted = [raw] if isinstance(raw, str) else (raw or [])
    if not isinstance(wanted, list) or {literal(str(w)) for w in wanted} - set(shown):
        raise SpecError(f"'empty' must name kinds from 'levels' ({', '.join(shown)}), got {raw!r}")
    empty = {shown.index(literal(str(w))) for w in wanted}
    if chosen is not None and chosen & empty:
        raise SpecError("'highlight' and 'empty' name the same kind: it is either strong or grey")
    full, tints, colours = iter(PALETTE), iter(_KIND_TINTS), []
    for i in range(len(levels)):
        if i in empty:
            colours.append(_EMPTY_FILL)
        else:
            colours.append(next(full if chosen is None or i in chosen else tints))
    return colours


def render_catmap(ax, spec: dict) -> None:
    """A grid whose cells hold a CATEGORY, not a magnitude.

    For which-one-was-it across two axes: the outcome of every task under
    every system (solved / wrong / out of time), which variant won each seed,
    the expert each token was routed to per layer. Sort the rows and columns so
    that equal cells lie together: the pattern is the finding. Choose over ``heatmap``, which is
    not a plainer version of this but the wrong figure for a nominal value: a
    sequential ramp asserts that expert 4 is more than expert 1 and that 2
    lies between them, so a reader takes an ordering out of what is only an
    identifier. Here each level gets a palette colour and a legend entry, and
    nothing about the colours implies a rank.

    Keys: ``matrix`` (rows of category names), ``levels`` to pin the legend
    order and which colour each level gets — worth setting whenever two
    figures share a vocabulary, since otherwise colours follow first
    appearance and the same level differs between them — plus ``row_labels``,
    ``col_labels`` and ``annotate``, which writes the name into each cell: take
    it for a paper printed in grey, where several of the colours look the same.
    ``highlight`` names the kind the figure is about: it gets the strong colour
    and all others a calm tint. ``empty`` names the kinds that stand for nothing
    there ("Not run", "Dropped"), drawn in light grey. Without either, every
    kind has a full palette colour.
    """
    raw = spec.get("matrix")
    if not isinstance(raw, list) or not raw or not all(isinstance(row, list) for row in raw):
        raise SpecError("'matrix' must be a non-empty list of equal-length rows")
    matrix = cast("list[list[Any]]", raw)
    widths = {len(row) for row in matrix}
    if len(widths) != 1 or widths == {0}:
        raise SpecError(f"'matrix' rows have differing or empty lengths {sorted(widths)}")
    for r, row in enumerate(matrix):
        for c, cell in enumerate(row):
            if isinstance(cell, float) or not isinstance(cell, str | int):
                raise SpecError(
                    f"matrix[{r}][{c}] is {cell!r}. A catmap cell names a category, "
                    "so it must be a string or an integer code. A measured "
                    "quantity belongs in 'heatmap', which draws it on a scale."
                )
    cells = [[str(cell) for cell in row] for row in matrix]
    blank = [
        (r, c) for r, row in enumerate(cells) for c, cell in enumerate(row) if not cell.strip()
    ]
    if blank:
        r, c = blank[0]
        raise SpecError(
            f"matrix[{r}][{c}] is blank, and {len(blank)} cell(s) are. A level's "
            "colour only means anything through its legend entry, so a level "
            "with no name draws a swatch nothing on the figure identifies — "
            "half the grid was amber with nothing saying what amber was. Spell "
            "the level ('none', 'dropped'), which is also what the caption has "
            "to say anyway."
        )

    seen = list(dict.fromkeys(cell for row in cells for cell in row))
    raw_levels = spec.get("levels")
    if raw_levels is None:
        levels = seen
    else:
        if not isinstance(raw_levels, list) or not raw_levels:
            raise SpecError("'levels' must be a non-empty list of category names")
        levels = [str(level) for level in raw_levels]
        repeated = sorted({level for level in levels if levels.count(level) > 1})
        if repeated:
            raise SpecError(
                f"'levels' repeats {repeated}. Each level takes the next palette "
                "colour, so a repeat silently shifts every level after it."
            )
        unknown = sorted(set(seen) - set(levels))
        if unknown:
            raise SpecError(
                f"the matrix uses {unknown}, which 'levels' does not list. "
                "'levels' pins the legend order and the colours, so a level "
                "missing from it has no colour to draw."
            )
    if len(levels) > MAX_CATMAP_LEVELS:
        raise SpecError(
            f"{len(levels)} distinct levels, and the palette holds "
            f"{MAX_CATMAP_LEVELS} — past that two levels would be drawn in the "
            "same colour. Group the rare levels into an 'other', or if the "
            "values are really measurements use 'heatmap'."
        )

    index = {level: i for i, level in enumerate(levels)}
    codes = np.array([[index[cell] for cell in row] for row in cells])
    colours = _kind_colours(spec, levels)
    # ``vmin``/``vmax`` on the half-integers, so every code lands in the middle
    # of its own band rather than on a boundary between two.
    ax.imshow(
        codes,
        cmap=ListedColormap(colours),
        vmin=-0.5,
        vmax=len(levels) - 0.5,
        aspect="auto",
        interpolation="nearest",
    )
    ax.set_xticks(
        np.arange(codes.shape[1]),
        labels=labels_for({"categories": spec.get("col_labels")}, codes.shape[1]),
    )
    ax.set_yticks(
        np.arange(codes.shape[0]),
        labels=labels_for({"categories": spec.get("row_labels")}, codes.shape[0]),
    )
    ax.grid(visible=False)
    # White between the cells: a run of one level then still counts as cells.
    rows, cols = codes.shape
    ax.set_xticks(np.arange(1, cols) - 0.5, minor=True)
    ax.set_yticks(np.arange(1, rows) - 0.5, minor=True)
    rule = 1.4 if cols <= 30 else 0.6
    ax.grid(visible=True, which="minor", color="white", linewidth=rule)
    ax.tick_params(which="both", length=0)
    ax.spines[:].set_visible(False)
    if flag(spec, "annotate"):
        # The same gate ``heatmap`` and ``clustermap`` carry, and this type
        # needs it MORE than they do: their cell text is a formatted number,
        # this one draws a category NAME. Without it, "copy suppression" was
        # drawn 15 px wider than its own 166 px cell, overhanging into both
        # neighbours, and two adjacent labels closed to 2.6 px — narrower than
        # a word space — so they printed as "retrieval headcopy suppression".
        # The collision gate downstream did not catch it: it fires on boxes
        # that INTERSECT, and these merely touch.
        longest = levels[int(np.argmax([len(level) for level in levels]))]
        require_annotations_fit(spec, cols, longest)
        size = cell_font_pt(ax, (rows, cols), longest)
        for r in range(codes.shape[0]):
            for c in range(codes.shape[1]):
                ax.text(
                    c,
                    r,
                    literal(cells[r][c]),
                    ha="center",
                    va="center",
                    fontsize=size,
                    # Same rule as every other annotated cell in the skill: the
                    # ink follows the luminance of the patch it sits on, since
                    # the palette spans a dark blue and a pale yellow and no
                    # single fixed colour is legible on both.
                    color=ink_on(colours[codes[r, c]]),
                )
    # The grid fills its plot area by construction, so an inside legend has
    # nowhere free to sit and would cover cells. Out it goes — and on a single
    # chart it goes out through constrained layout, which RESERVES the strip
    # rather than anchoring at a fixed fraction of the axes height. The fixed
    # anchor is what printed the legend straight through "Token position";
    # ``draw_legend`` records the same failure for the same reason.
    handles = [
        Patch(facecolor=colour, label=literal(level))
        for colour, level in zip(colours, levels, strict=True)
    ]
    ncols = min(len(levels), 4)
    legend_pt = float(matplotlib.rcParams["legend.fontsize"])
    entry_in = (
        max(text_width_in(literal(level), legend_pt) for level in levels) + 4.5 * legend_pt / 72.0
    )
    if content_places(ax.figure) == 1:
        place_legend(ax.figure, handles=handles, loc="outside lower center", ncols=ncols)
    else:
        # The same anchor and padding ``draw_legend`` uses for a panel, which
        # measurably clears the panel's xlabel where -0.12 without
        # ``borderaxespad`` did not.
        place_legend(
            ax,
            handles=handles,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.14),
            # A row wider than its cell takes the width from the grid.
            ncols=max(1, min(ncols, int(1.2 * axes_size_in(ax)[0] / entry_in))),
            borderaxespad=0.0,
        )


# Past this the arrowheads touch on a print-width figure and the field reads
# as a texture rather than as a set of directions. Measured on a 7-inch
# canvas: a 20x20 grid is still legible, 30x30 is a smear.
MAX_QUIVER_ARROWS = 400

# An arrow shorter than this fraction of the data's diagonal is a dot with a
# head on it — the direction it encodes cannot be read off the page.
_MIN_ARROW_SPAN = 0.01


def render_quiver(ax, spec: dict) -> None:
    """A field of arrows — where each sample is, and where it went.

    For DISPLACEMENT sampled over a plane: how embeddings moved between two
    checkpoints, a gradient or force field, drift between two runs. Choose
    over a ``scatter`` of the before and after positions, which carries the
    same numbers but leaves the reader pairing points up by eye — the arrow
    states which went where, and a direction is readable at a glance where
    two overlaid clouds of dots are not.

    Each of up to four ``series`` carries ``x`` and ``y`` (the tails) and ``u``
    and ``v`` (the components); one per group gives every group its colour, and
    ``label`` names it. Arrows are drawn in DATA units, so a length is literally
    the displacement and the field can be measured against the axes; ``scale``
    overrides that with matplotlib's convention, where a LARGER number draws
    SHORTER arrows. ``arrow_key`` (a distance) draws one arrow of that length in
    a free corner with its number. ``color_by_magnitude`` shades each arrow by its length and
    adds a colourbar, for when the speed matters as much as the heading;
    ``cmap`` asks for that shading in a colour map of your own, and the rainbow
    family is refused because magnitude is the only thing the colour encodes.

    The two axes are always drawn to the same scale, so a 45-degree
    displacement reads as 45 degrees on the page. A canvas of another shape
    than the field keeps the angles true and leaves margins around the plot.
    """
    series = series_of(spec)
    if len(series) > 4:
        raise SpecError(f"{len(series)} groups of arrows; four colours can be told apart here")
    parts = []
    for i, s in enumerate(series):
        first = numbers(s.get("x"), f"series[{i}].x")
        others = [numbers(s.get(k), f"series[{i}].{k}", expect=first.size) for k in "yuv"]
        parts.append(np.column_stack([first, *others]))
    x, y, u, v = np.vstack(parts).T
    if x.size > MAX_QUIVER_ARROWS:
        raise SpecError(
            f"{x.size} arrows, and past {MAX_QUIVER_ARROWS} they overlap into a "
            "texture. Sample the field onto a coarser grid, or if the density "
            "itself is the finding use 'hist2d'."
        )
    magnitude = np.hypot(u, v)
    if not np.any(magnitude > 0):
        raise SpecError(
            "every vector is zero, so the figure would be an empty axes with "
            "tick marks. A field that did not move is a sentence, not a figure."
        )

    span = float(np.hypot(np.ptp(x), np.ptp(y)))
    scale = number_option(spec, "scale", 1.0, minimum=0.0)
    if scale == 0:
        raise SpecError(
            "'scale' is 0. Arrow length is displacement DIVIDED by scale, so "
            "zero is not 'no scaling' — it drew every arrow the same apparent "
            "length, about 262 times the width of the axes, which says nothing "
            "about the data. Use 1 for true displacement, or a smaller number "
            "to exaggerate."
        )
    # Keyed on the length that is actually DRAWN, not on whether the spec
    # mentioned 'scale'. The presence test let 'scale': 1.0 — a provable no-op —
    # switch the gate off, and let any scale above about 8 ship a blank field
    # at exit 0. Dividing here is what the renderer itself does below.
    drawn = float(magnitude.max()) / scale
    if span > 0 and drawn < _MIN_ARROW_SPAN * span:
        raise SpecError(
            f"the longest arrow draws {drawn:.4g} against a data span of "
            f"{span:.4g}, so every arrow is shorter than its own head. Lower "
            "'scale' to lengthen them (matplotlib's convention: SMALLER draws "
            "LONGER), and say in the caption that the arrows are exaggerated."
        )

    common = {
        "angles": "xy",
        "scale_units": "xy",
        "scale": scale,
        "width": 0.005,
        "zorder": 3,
    }
    ax.grid(visible=False)
    # A dot at every tail says which end the arrow starts from: pale for one group,
    # in the group's colour for several.
    dot = 2.6 if axes_size_in(ax)[0] > 3.5 else 1.6
    several = len(series) > 1
    for i, (s, part) in enumerate(zip(series, parts, strict=True)):
        ax.plot(
            part[:, 0],
            part[:, 1],
            linestyle="none",
            marker="o",
            markersize=dot + 0.8 * several,
            color=PALETTE[i] if several else "#B4BAC1",
            label=literal(s["label"]) if s.get("label") else None,
            zorder=2,
        )
    own_map = colour_map(spec, "")
    if flag(spec, "color_by_magnitude", bool(own_map)):
        ramp = _inked(own_map or SEQUENTIAL_CMAP, 0.35)
        arrows = ax.quiver(x, y, u, v, magnitude, cmap=ramp, **common)
        bar = ax.figure.colorbar(arrows, ax=ax, fraction=0.046, pad=0.03)
        bar.set_label(literal(spec.get("cbar_label", "Magnitude")))
        bar.outline.set_visible(False)
    else:
        for i, part in enumerate(parts):
            ax.quiver(*part.T, color=PALETTE[i], **common)
    # The tails sit at the data limits, so autoscaling clips every arrowhead
    # on the outside of the field. Pad by the longest arrow.
    # Register the TIPS, not just the tails. ``quiver`` reports only its
    # offsets to the data limits, so ``ax.dataLim`` held the tail grid alone —
    # and the shared crop gate, which asks whether the limits a spec pinned
    # still cover the data, could not see an arrow it had cut in half. With
    # the tips in, an 'xlim' that drops an arrow is caught like any other.
    tips = np.column_stack([x + u / scale, y + v / scale])
    ax.update_datalim(np.vstack([np.column_stack([x, y]), tips]))
    reach = float(magnitude.max()) / scale
    ax.set_xlim(float(x.min()) - reach, float(x.max()) + reach)
    ax.set_ylim(float(y.min()) - reach, float(y.max()) + reach)
    # One data unit must be the same length on both axes, or the drawn angle
    # is not the angle in the data — and the angle is the whole content of
    # this figure. Measured on the house 16:9 canvas with IDENTICAL x and y
    # ranges, a 45-degree vector drew at 26.9 degrees. ``angles="xy"`` keeps
    # the arrow consistent with the axes, so the figure could still be
    # measured; it is the direction a reader takes at a glance that was wrong.
    ax.set_aspect("equal")
    length = number_option(spec, "arrow_key", 0.0, minimum=0.0)
    if length:
        _length_key(ax, length, scale, common, tails=np.column_stack([x, y]), tips=tips)
    if several:
        draw_legend(ax, spec, series, headroom=False, outside=True)


def _length_key(ax, length: float, scale: float, common: dict, *, tails, tips) -> None:
    """One arrow of a stated length in the emptiest corner, on a strip of its own if none is empty."""
    text = f"distance {length:g}"
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    axes_w, axes_h = axes_size_in(ax)
    per_inch = max((x1 - x0) / axes_w, (y1 - y0) / axes_h)
    long = length / scale
    wide = max(long, text_width_in(text, value_pt()) * per_inch)
    tall = value_pt() * 2.0 / 72.0 * per_inch
    edge = 0.06 * per_inch
    if wide > 0.6 * (x1 - x0):
        raise SpecError(
            f"an 'arrow_key' of {length:g} is wider than half the plot: give a shorter distance"
        )
    drawn = np.vstack([tails + (tips - tails) * t for t in np.linspace(0.0, 1.0, 9)])
    corners = [(x1 - edge - wide, y0 + edge), (x0 + edge, y0 + edge)]
    corners += [(x1 - edge - wide, y1 - edge - tall), (x0 + edge, y1 - edge - tall)]

    def inside(corner) -> int:
        near = (drawn > np.subtract(corner, 2 * edge)) & (
            drawn < np.add(corner, (wide + 2 * edge, tall + 2 * edge))
        )
        return int(near.all(axis=1).sum())

    left, bottom = min(corners, key=inside)
    if inside((left, bottom)):
        left, bottom = x1 - edge - wide, y0 - tall
        ax.set_ylim(y0 - tall - edge, y1)
    middle = left + wide / 2
    ax.quiver([middle - long / 2], [bottom], [length], [0.0], color=SOFT_INK, **common)
    beside(ax, text, (middle, bottom), "above", gap=4.0, color=SOFT_INK)


DEFAULT_ASPECTS.update(
    {
        "step": canvas("2:1", "4:3"),
        "hist2d": canvas("8:5", "5:4"),
        "residual": canvas("2:1", "4:3"),
        "stacked_pct": canvas("2:1", "5:4"),
        # Its notes take two lines a stage at one column.
        "funnel": canvas_of_rows("categories", 0.4, 0.3),
        "catmap": canvas_of_rows("matrix", 0.26, 1.0),
        "quiver": canvas("3:2", "5:4"),
    }
)

EXTRA_RENDERERS = {
    "step": render_step,
    "hist2d": render_hist2d,
    "residual": render_residual,
    "stacked_pct": render_stacked_pct,
    "funnel": render_funnel,
    "catmap": render_catmap,
    "quiver": render_quiver,
}
