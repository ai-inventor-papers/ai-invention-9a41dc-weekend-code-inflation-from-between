"""Two additions a finished chart can carry: tested pairs in brackets, and a zoomed inset.

Both are read by ``chart_gen`` after the renderer has drawn, so one
implementation serves every type listed here and a type outside the lists
still has the key refused as one nothing reads.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from chart_common import SpecError, literal, numbers, type_name
from chart_geometry import _drawn_data
from chart_labels import INK, SOFT_INK, axes_size_in, beside, text_width_in, value_pt
from chart_style import compact
from matplotlib.container import BarContainer
from matplotlib.ticker import FuncFormatter, MaxNLocator, NullLocator, ScalarFormatter

if TYPE_CHECKING:
    from collections.abc import Callable

#: Types whose groups stand side by side, so a bracket can join two of them.
COMPARISON_TYPES = frozenset({"bar", "barh", "box", "violin", "raincloud", "beeswarm", "strip"})

#: Types whose curves or points can run together in one corner of the plot.
ZOOM_TYPES = frozenset({"line", "learning_curve", "scaling", "scatter"})

_ZOOM_SIZES = ((0.42, 0.44), (0.34, 0.36))
_ZOOM_PLACES = {
    "lower right": (1, 0),
    "upper left": (0, 1),
    "upper right": (1, 1),
    "lower left": (0, 0),
}


def _find(name: object, names: list[str], where: str, what: str) -> int:
    """The position of ``name`` in ``names``; a whole number counts from 0."""
    if isinstance(name, int) and not isinstance(name, bool) and 0 <= name < len(names):
        return name
    if isinstance(name, str) and literal(name) in names:
        return names.index(literal(name))
    raise SpecError(f"{where} is {name!r}, which is not one of {what}: {', '.join(names)}")


def _groups(ax, spec: dict, across: bool) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Name, position and highest drawn value of each group along the category axis."""
    axis = ax.yaxis if across else ax.xaxis
    names = [text.get_text() for text in axis.get_ticklabels()]
    at = np.asarray(axis.get_ticklocs(), dtype=float)
    series = spec.get("series") or []
    if spec.get("type") in ("bar", "barh"):
        tops = np.full(len(names), -np.inf)
        for i, one in enumerate(series):
            values = numbers(one.get("values"), f"series[{i}].values", expect=len(names))
            tops = np.fmax(tops, np.fmax(values + _reach(one, i, values.size), 0.0))
        return names, at, tops
    tops = np.asarray(
        [numbers(one.get("values"), f"series[{i}].values").max() for i, one in enumerate(series)]
    )
    # A smoothed outline ends above its highest sample.
    return names, at, np.fmax(tops, getattr(ax, "aii_tops", tops))


def _reach(one: dict, i: int, size: int) -> np.ndarray:
    return (
        numbers(one["errors"], f"series[{i}].errors", expect=size)
        if one.get("errors")
        else np.zeros(size)
    )


def _pairs(ax, spec: dict, across: bool) -> list[tuple[float, float, float, str]]:
    """Every comparison as (from, to, highest value between, label), in data units."""
    raw = spec["comparisons"]
    if not isinstance(raw, list) or not all(isinstance(c, dict) for c in raw):
        raise SpecError(
            "'comparisons' must be a list like "
            f'[{{"a": "Baseline", "b": "Ours", "label": "p = 0.003"}}], got {type_name(raw)}'
        )
    names, at, tops = _groups(ax, spec, across)
    series = spec.get("series") or []
    inside = spec.get("type") in ("bar", "barh") and len(series) > 1
    if inside and spec.get("stacked"):
        raise SpecError("'comparisons' cannot join parts of a stack; use 'bar' without 'stacked'")
    out = []
    one: dict
    for k, one in enumerate(raw):
        where = f"comparisons[{k}]"
        label = one.get("label")
        if not isinstance(label, str) or not label.strip():
            raise SpecError(f'{where}.label must say the result, such as "p = 0.003" or "n.s."')
        if one.get("category") is not None:
            if not inside:
                raise SpecError(f"{where}.category is for bars with several series")
            group = _find(one["category"], names, f"{where}.category", "the categories")
            labels = [literal(s.get("label") or "") for s in series]
            pair = [
                _find(one.get(end), labels, f"{where}.{end}", "the series labels")
                for end in ("a", "b")
            ]
            bars = [c for c in ax.containers if isinstance(c, BarContainer)]
            ends = []
            for i in pair:
                patch = bars[i].patches[group]
                ends.append(
                    patch.get_y() + patch.get_height() / 2
                    if across
                    else patch.get_x() + patch.get_width() / 2
                )
            between = series[min(pair) : max(pair) + 1]
            top = max(
                float(np.asarray(s["values"], dtype=float)[group] + _reach(s, 0, len(names))[group])
                for s in between
            )
        else:
            pair = [
                _find(one.get(end), names, f"{where}.{end}", "the groups") for end in ("a", "b")
            ]
            ends = [float(at[i]) for i in pair]
            top = float(tops[min(pair) : max(pair) + 1].max())
        if pair[0] == pair[1]:
            raise SpecError(f"{where} compares {one.get('a')!r} with itself")
        out.append((min(ends), max(ends), top, literal(label)))
    return out


def draw_comparisons(ax, spec: dict) -> None:
    """Join each tested pair of groups by a bracket carrying its result.

    Spec key ``comparisons``: ``[{"a": "Baseline", "b": "Ours", "label":
    "p = 0.003"}]``, where ``a`` and ``b`` name two groups. For bars with
    several series, ``"category": "ARC"`` puts the bracket inside that group
    and ``a``/``b`` then name two series.
    """
    from chart_renderers_compare import _stack_brackets

    if not spec.get("comparisons"):
        return
    # A cloud may lie or stand; the axis with the names says which.
    across = spec.get("type") == "barh" or (
        spec.get("type") == "raincloud"
        and {t.get_text() for t in ax.get_yticklabels()}
        >= {literal(s.get("label") or "") for s in spec.get("series") or []}
    )
    pairs = _pairs(ax, spec, across)
    points = value_pt()
    # Values printed at the bar ends stand between the bars and the brackets.
    printed_in = 0.0
    if spec.get("annotate") and ax.texts:
        printed_in = 0.06 + max(
            text_width_in(t.get_text(), t.get_fontsize()) if across else t.get_fontsize() / 72
            for t in ax.texts
        )
    size_in = axes_size_in(ax)[0 if across else 1]
    low, high = ax.get_xlim() if across else ax.get_ylim()
    span = high - low
    line_in = (
        max(text_width_in(p[3], points) for p in pairs) + 0.16 if across else 1.5 * points / 72
    )
    full, heights = span, [high] * len(pairs)
    for _ in range(8):
        step = min(line_in / size_in * full, 0.45 * span)
        gap = (0.12 + printed_in) / size_in * full
        heights = _stack_brackets([p[:2] for p in pairs], [p[2] + gap for p in pairs], step, 0.04)
        full = max(high, max(heights) + step) - low
    tick = 0.05 / size_in * full
    for (start, stop, _, text), height in zip(pairs, heights, strict=True):
        nothing = text.strip().lower().rstrip(".") in {"n.s", "ns"}
        run, rise = [start, start, stop, stop], [height - tick, height, height, height - tick]
        ax.plot(
            *((rise, run) if across else (run, rise)),
            color="#A6A6A6" if nothing else "#4D4D4D",
            linewidth=0.9,
            solid_joinstyle="miter",
            zorder=4,
        )
        middle = (start + stop) / 2
        beside(
            ax,
            text,
            (height, middle) if across else (middle, height),
            "right" if across else "above",
            gap=3.0 if across else -2.5 if not text.strip("*") else 1.0,
            color=SOFT_INK if nothing else INK,
        )
    if spec.get("type") == "raincloud":
        # Its "n = 60" row hangs from the top edge of the plot.
        full += 1.6 * points / 72 / size_in * full
    # Dots in tight columns print their means along the top edge, in this many inches.
    full += getattr(ax, "aii_top_row_in", 0.0) / size_in * full
    (ax.set_xlim if across else ax.set_ylim)(low, low + full)


def _window(ax, zoom: dict) -> tuple[list[float], list[float]]:
    """The part of the plot to enlarge; the y range follows from the data if not given."""
    ranges: dict[str, list[float]] = {}
    for which in ("x", "y"):
        given = zoom.get(which)
        if given is None and which == "y":
            continue
        if (
            not isinstance(given, list)
            or len(given) != 2
            or not all(isinstance(v, int | float) and not isinstance(v, bool) for v in given)
            or not given[0] < given[1]
        ):
            raise SpecError(f"'zoom.{which}' must be [from, to] with from < to, got {given!r}")
        ranges[which] = [float(v) for v in given]
    low, high = ranges["x"]
    seen = [np.asarray(line.get_xydata(), dtype=float) for line in ax.lines]
    seen += [np.asarray(c.get_offsets(), dtype=float) for c in ax.collections]
    inside = [d[(d[:, 0] >= low) & (d[:, 0] <= high), 1] for d in seen if d.ndim == 2 and len(d)]
    values = np.concatenate(inside) if inside else np.empty(0)
    if not values.size:
        raise SpecError(f"'zoom.x' is [{low:g}, {high:g}], where the chart has no point")
    if "y" not in ranges:
        spare = 0.12 * max(float(values.max() - values.min()), 1e-9)
        ranges["y"] = [float(values.min()) - spare, float(values.max()) + spare]
    return ranges["x"], ranges["y"]


def _free_corner(ax, wanted: object, window: tuple) -> tuple[float, float, float, float]:
    """Where the inset covers no data and not the part it enlarges, in axes fractions."""
    if wanted is not None and wanted not in _ZOOM_PLACES:
        raise SpecError(f"'zoom.place' must be one of {', '.join(_ZOOM_PLACES)}, got {wanted!r}")
    points, _ = _drawn_data(ax)
    drawn = ax.transAxes.inverted().transform(np.asarray(points, dtype=float))
    corners = ax.transAxes.inverted().transform(ax.transData.transform(np.transpose(window)))
    (wx0, wy0), (wx1, wy1) = corners
    renderer = ax.figure.canvas.get_renderer()
    words = [
        t.get_window_extent(renderer).transformed(ax.transAxes.inverted())
        for t in ax.texts
        if t.get_visible() and t.get_text().strip()
    ]
    best = None
    for width, height in _ZOOM_SIZES:
        for place, (right, top) in _ZOOM_PLACES.items():
            if wanted is not None and place != wanted:
                continue
            x0 = 1 - width - 0.02 if right else 0.09
            y0 = 1 - height - 0.02 if top else 0.13
            x1, y1 = x0 + width, y0 + height
            hits = np.sum(
                (drawn[:, 0] > x0 - 0.07)
                & (drawn[:, 0] < x1)
                & (drawn[:, 1] > y0 - 0.1)
                & (drawn[:, 1] < y1)
            )
            if wx0 < x1 and wx1 > x0 and wy0 < y1 and wy1 > y0:
                hits += len(drawn)
            if any(t.x0 < x1 and t.x1 > x0 - 0.07 and t.y0 < y1 and t.y1 > y0 - 0.1 for t in words):
                hits += len(drawn)
            if best is None or hits < best[0]:
                best = (hits, (x0, y0, width, height))
        if best is not None and best[0] == 0:
            break
    if best is None or best[0] > 0.02 * len(drawn):
        raise SpecError(
            "'zoom' finds no corner free of data for the enlarged part. Give the plot room "
            "with 'ylim' or 'xlim', or show the part as its own chart in a 'panel'"
        )
    return best[1]


def _few_ticks(ax, inset, x_range: list[float], y_range: list[float]) -> None:
    """Two to four plain numbers a side: an inset has a third of the plot's length."""
    share = inset.get_window_extent().transformed(ax.transAxes.inverted())
    for axis, limits, inches in (
        (inset.xaxis, x_range, share.width * axes_size_in(ax)[0] / 0.6),
        (inset.yaxis, y_range, share.height * axes_size_in(ax)[1] / 0.35),
    ):
        if axis.get_scale() == "log" and limits[1] / limits[0] >= 10:
            continue  # it holds a power of ten, which is all the numbers it needs
        axis.set_major_locator(
            MaxNLocator(
                nbins=min(3, max(1, int(inches))),
                steps=[1, 2, 5, 10],
                min_n_ticks=2 if inches > 1.6 else 1,
            )
        )
        axis.set_minor_locator(NullLocator())
        axis.set_major_formatter(
            FuncFormatter(compact) if limits[1] >= 10_000 else ScalarFormatter(useOffset=False)
        )


def draw_zoom(ax, spec: dict, renderer: Callable) -> None:
    """Enlarge one part of the plot in a free corner of it.

    Spec key ``zoom``: ``{"x": [30000, 40000]}``, with ``"y": [from, to]`` and
    ``"place": "lower right"`` where the automatic ones do not suit.
    """
    zoom = spec.get("zoom")
    if zoom is None:
        return
    if not isinstance(zoom, dict) or not isinstance(zoom.get("x"), list):
        raise SpecError(f"'zoom' must look like {{\"x\": [30000, 40000]}}, got {zoom!r}")
    unknown = sorted(set(zoom) - {"x", "y", "place"})
    if unknown:
        raise SpecError(f"'zoom' takes x, y and place, not {', '.join(unknown)}")
    if getattr(ax.figure, "aii_card", False):
        raise SpecError(
            "a card has no room for 'zoom': its numbers would be too small to read. Leave "
            "'zoom' out, or draw only that stretch, with 'xlim' in place of it"
        )
    x_range, y_range = _window(ax, zoom)
    # Limits have to stand before a corner is chosen: they decide where the data is.
    ax.set_xlim(ax.get_xlim())
    ax.set_ylim(ax.get_ylim())
    ax.figure.draw_without_rendering()
    if ax.get_window_extent().height / ax.figure.dpi < 0.9:
        raise SpecError(
            "'zoom' needs a plot at least 0.9 in high, or the enlarged part is smaller than "
            "its own numbers. Give the figure a taller 'aspect', or show the part as its own chart"
        )
    inset = ax.inset_axes(_free_corner(ax, zoom.get("place"), (x_range, y_range)))
    inset.aii_inset = True
    figure = ax.figure
    kept = {name: getattr(figure, name, []) for name in ("aii_legends", "aii_point_labels")}
    dropped = {"zoom", "legend_loc", "xlim", "ylim", "xlabel", "ylabel", "title", "error_label"}
    renderer(inset, {k: v for k, v in dict(spec).items() if k not in dropped})
    for name, value in kept.items():
        setattr(figure, name, value)
    if inset.get_legend() is not None:
        inset.get_legend().remove()
    for text in list(inset.texts):
        text.remove()
    inset.set_xlabel("")
    inset.set_ylabel("")
    for side in ("left", "center", "right"):
        inset.set_title("", loc=side)
    inset.set_xlim(x_range)
    inset.set_ylim(y_range)
    _few_ticks(ax, inset, x_range, y_range)
    inset.tick_params(labelsize=max(7.0, value_pt() - 1.5), pad=2)
    for spine in inset.spines.values():
        spine.set(visible=True, color="#808080", linewidth=0.7)
    ax.indicate_inset_zoom(inset, edgecolor="#808080", linewidth=0.7, alpha=1.0)
