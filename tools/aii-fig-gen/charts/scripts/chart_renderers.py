"""One renderer per chart type. Each draws a spec onto a single Axes.

Renderers never create or save figures and never call ``plt.*`` global
state — that is the caller's job. Keeping them ``(ax, spec) -> None`` is
what lets ``panel`` compose any of them into a subplot grid without a
special case per type.

Tolerant about PRESENTATION, strict about DATA. A missing title, colour or
aspect falls back to a sane default — these specs are authored by a model,
and losing a whole figure over one absent cosmetic field is a bad trade.

But anything that would make the picture disagree with its numbers raises
``SpecError``, which the CLI turns into a message naming the offending key.
That line matters because the failures on the wrong side of it are silent:
five categories against three values used to render three bars and drop two
categories, and a NaN used to render as an empty slot that reads as a
measured zero. Both produced a confident, plausible, wrong figure that
nothing downstream could detect — strictly worse than no figure at all.
"""

from __future__ import annotations

import numpy as np
from chart_common import (
    SpecError,
    colour_map,
    flag,
    ink_on,
    kde_bandwidth,
    kernel_density,
    number_format,
    number_option,
    series_line_style,
    series_marker,
)
from chart_common import (
    cell_font_pt as _cell_font_pt,
)
from chart_common import (
    draw_legend as _legend,
)
from chart_common import (
    error_bars as _error_bars,
)
from chart_common import (
    ink_for as _ink_for,
)
from chart_common import (
    labels_for as _labels,
)
from chart_common import (
    numbers as _numbers,
)
from chart_common import (
    reject_pointless_diverging as _reject_pointless_diverging,
)
from chart_common import (
    reject_unrenderable_categories as _reject_unrenderable_categories,
)
from chart_common import (
    require_annotations_fit as _require_annotations_fit,
)
from chart_common import (
    require_colour_limits_cover as _require_colour_limits_cover,
)
from chart_common import (
    require_fittable as _require_fittable,
)
from chart_common import (
    require_positive as _require_positive,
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
    category_axis,
    error_note,
    fitting_format,
    highlighted,
    label_line_ends,
    padded_limits,
    quiet_rows,
    row_axes_width_in,
    text_width_in,
    value_pt,
)
from chart_renderers_cluster import CLUSTER_RENDERERS
from chart_renderers_compare import COMPARE_RENDERERS
from chart_renderers_dist import DIST_RENDERERS, group_colours
from chart_renderers_eval import EVAL_RENDERERS
from chart_renderers_extra import EXTRA_RENDERERS
from chart_renderers_fields import FIELDS_RENDERERS
from chart_renderers_ml import ML_RENDERERS
from chart_renderers_more import MORE_RENDERERS
from chart_renderers_sets import SETS_RENDERERS
from chart_renderers_stats import STATS_RENDERERS
from chart_style import (
    DIVERGING_CMAP,
    PALETTE,
    SEQUENTIAL_CMAP,
    content_places,
    fix_log_ticks,
    literal,
    number,
    place_point_label,
)
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

#: The thickest a bar is drawn, in inches. Four bars across a page would be
#: an inch wide each: blocks of ink in which the height, the data, is an edge.
_MAX_BAR_IN = 0.46
_ERROR_STYLE = {"elinewidth": 0.9, "ecolor": "#404040", "capthick": 0.9}


def _error_key(ax, spec: dict, *, band: bool = False) -> tuple | None:
    """``error_label`` as a legend entry: a small error bar, or a grey patch for a band.

    A panel's cell has no width for a third entry, so the note goes under its axis.
    """
    note = spec.get("error_label")
    if note is None:
        return None
    if not isinstance(note, str) or not note.strip():
        raise SpecError(
            "'error_label' must say what the error bars or bands are, such as "
            f"'± 2 SD, 5 seeds', got {note!r}"
        )
    if content_places(ax.figure) != 1:
        error_note(ax, spec)
        return None
    if band:
        return Patch(facecolor=MUTED_LINE, alpha=0.45), literal(note)
    return Line2D(
        [], [], color="#404040", linewidth=0.9, marker="|", markersize=5, markeredgewidth=0.9
    ), literal(note)


def _bar_colours(spec: dict, series: list[dict], cats: list[str]) -> list[list[str]]:
    """One fill per bar, ``highlight`` applied: by category with one series, else by series."""
    if len(series) == 1:
        chosen = highlighted(spec, cats, "'categories'")
        return [
            [PALETTE[0] if chosen is None or k in chosen else MUTED_FILL for k in range(len(cats))]
        ]
    names = [literal(s.get("label") or "") for s in series]
    chosen = highlighted(spec, names, "the series labels")
    return [
        [PALETTE[i % len(PALETTE)] if chosen is None or i in chosen else MUTED_FILL] * len(cats)
        for i in range(len(series))
    ]


def render_bar(ax, spec: dict) -> None:
    """Grouped or stacked bars, with optional error bars.

    Grouped is the default: stacking hides the individual series values,
    which is usually the thing a results table is trying to show.

    ``stacked`` turns stacking on when the total is the point rather than the
    parts. ``annotate`` prints each bar's value above it while keeping the
    value axis and its tick numbers, so the scale stays readable — worth it
    when the figure carries a results table, not when there are enough bars
    that the labels become the chart. ``error_label`` says what the error bars
    are ("± 2 SD, 5 seeds").
    ``highlight`` names the categories (one series) or the series (several)
    that keep their colour while the rest turn grey. ``fmt`` formats values;
    left out, counts print as whole numbers ("7", not "7.0") and anything
    fractional to one decimal. ``comparisons`` joins tested pairs by brackets.
    """
    series = _series(spec)
    n_groups = max(len(s.get("values") or []) for s in series)
    every_value = [v for s in series for v in (s.get("values") or []) if v is not None]
    whole = all(float(v).is_integer() for v in every_value)
    value_fmt = number_format(spec, "fmt", ".0f" if whole else ".1f")
    cats = _labels(spec, n_groups)
    x = np.arange(n_groups)
    stacked = flag(spec, "stacked")
    colours = _bar_colours(spec, series, cats)
    slot_in = axes_size_in(ax)[0] / max(n_groups, 1)
    card = getattr(ax.figure, "aii_card", False)

    if stacked:
        bottom = np.zeros(n_groups)
        for i, s in enumerate(series):
            vals = _numbers(s.get("values"), f"series[{i}].values", expect=n_groups)
            # A stack running through zero cannot be read: segments overlap,
            # every visible height differs from its value and the sign is
            # gone. Observed rendering [10,20,30]/[-5,-25,-10] as 5/20/20
            # with one bar missing entirely.
            if np.any(vals < 0):
                raise SpecError(
                    f"series[{i}].values has a negative in a STACKED bar. Stacked "
                    "segments are drawn end to end, so a negative overlaps the "
                    "one below and every height stops matching its value. Use "
                    'grouped bars (drop "stacked") or a "forest" chart for signed '
                    "quantities."
                )
            ax.bar(
                x,
                vals,
                0.62 if card else min(0.62, 1.4 * _MAX_BAR_IN / slot_in),
                bottom=bottom,
                label=literal(s.get("label")) if s.get("label") else None,
                color=colours[i],
                edgecolor="white",
                linewidth=0.8,
            )
            bottom += vals
        ax.margins(y=0.03)
    else:
        width = 0.76 / len(series) if card else min(0.76 / len(series), _MAX_BAR_IN / slot_in)
        for i, s in enumerate(series):
            vals = _numbers(s.get("values"), f"series[{i}].values", expect=n_groups)
            errs = s.get("errors")
            offset = (i - (len(series) - 1) / 2) * width
            spread = (
                _error_bars(errs, f"series[{i}].errors", expect=n_groups)
                if errs
                else np.zeros(n_groups)
            )
            ax.bar(
                x + offset,
                vals,
                width * 0.94,
                label=literal(s.get("label")) if s.get("label") else None,
                color=colours[i],
                yerr=spread if errs else None,
                capsize=2,
                error_kw=_ERROR_STYLE,
            )
            if flag(spec, "annotate"):
                for xi, v, e in zip(x + offset, vals, spread, strict=True):
                    below = v < 0
                    beside(
                        ax,
                        number(v, value_fmt),
                        (xi, v - e if below else v + e),
                        "below" if below else "above",
                        gap=2.0,
                        fontsize=max(7.0, value_pt() - 1),
                    )
        ax.margins(y=0.09 if flag(spec, "annotate") else 0.04)

    _reject_unrenderable_categories(cats)
    ax.set_xticks(x)
    ax.set_xticklabels(cats)
    ax.set_xlim(-0.55, n_groups - 0.45)
    ax.tick_params(axis="x", length=0)
    category_axis(ax, "x")
    if any(v < 0 for v in every_value):
        ax.axhline(0, color="#808080", linewidth=0.7, zorder=2)
        ax.spines["bottom"].set_visible(False)
    _legend(ax, spec, series, extra=_error_key(ax, spec))


def render_barh(ax, spec: dict) -> None:
    """Horizontal bars, one per category.

    Choose over ``bar`` whenever the category names are long — they sit on
    the y-axis with the full figure width to run into, instead of being
    rotated or truncated under a vertical bar. Also the natural form for a
    ranking, since the eye reads top-to-bottom. For a signed quantity use
    ``diverging``; when the gap between two values is the story use
    ``dumbbell``; past ~20 categories ``lollipop`` stays cleaner.

    ``annotate`` prints each value at its bar's end (``fmt``) while keeping the
    value axis and its tick numbers, ``highlight`` names the categories (one
    series) or the series
    (several) that keep their colour while the rest turn grey,
    ``error_label`` says what the error bars are, and ``comparisons`` joins
    tested pairs by brackets.
    """
    series = _series(spec)
    n = max(len(s.get("values") or []) for s in series)
    cats = _labels(spec, n)
    y = np.arange(n)
    height = 0.74 / len(series)
    colours = _bar_colours(spec, series, cats)
    annotate = flag(spec, "annotate")
    printed: list[tuple[float, float, str]] = []
    every_value = [v for s in series for v in (s.get("values") or []) if v is not None]
    whole = all(float(v).is_integer() for v in every_value)
    value_fmt = number_format(spec, "fmt", ".0f" if whole else ".1f")
    for i, s in enumerate(series):
        vals = _numbers(s.get("values"), f"series[{i}].values", expect=n)
        errs = s.get("errors")
        offset = (i - (len(series) - 1) / 2) * height
        ax.barh(
            y + offset,
            vals,
            height * 0.92,
            label=literal(s.get("label")) if s.get("label") else None,
            color=colours[i],
            xerr=_error_bars(errs, f"series[{i}].errors", expect=n) if errs else None,
            capsize=2,
            error_kw=_ERROR_STYLE,
        )
        reach = _error_bars(errs, f"series[{i}].errors", expect=n) if errs else np.zeros(n)
        printed += [
            (v - e if v < 0 else v + e, yi, number(v, value_fmt))
            for v, e, yi in zip(vals, reach, y + offset, strict=True)
        ]
    ax.set_yticks(y)
    ax.set_yticklabels(cats)
    ax.set_ylim(n - 0.5, -0.5)  # first category at the top, as a ranking reads
    ax.grid(axis="x", visible=True)
    quiet_rows(ax)
    category_axis(ax, "y")
    signed = any(v < 0 for v in every_value)
    if signed:
        ax.axvline(0, color="#808080", linewidth=0.7, zorder=2)
    if annotate:
        room = max(text_width_in(t, value_pt()) for *_, t in printed) + 0.12
        low, high = min(0.0, *(p[0] for p in printed)), max(0.0, *(p[0] for p in printed))
        ax.set_xlim(
            *padded_limits(
                low,
                high,
                row_axes_width_in(ax, cats),
                room if low < 0 else 0.0,
                room if high > 0 else 0.0,
            )
        )
        for at, yi, words in printed:
            beside(ax, words, (at, yi), "left" if at < 0 else "right")
    _legend(ax, spec, series, headroom=False, extra=_error_key(ax, spec))


def render_line(ax, spec: dict) -> None:
    """Multi-series lines with optional shaded uncertainty bands.

    ``band`` may be a scalar (constant ±) or a per-point list; either way it
    is drawn at low alpha behind the line so overlapping bands stay readable.

    ``logx`` / ``logy`` put either axis on a log scale, for a quantity that
    spans decades. Non-positive values are refused rather than dropped: a log
    axis deletes them silently, leaving a curve missing points nobody counted.

    ``end_labels`` prints each name at its line's right end in place of the
    legend, and the lines are then plain and solid: the reader needs no key.
    ``highlight`` names the series that keep their colour while the rest turn
    grey, and ``error_label`` says what the bands are ("± 2 SD, 5 seeds").
    ``zoom`` enlarges a stretch of x in a free corner.
    """
    series = _series(spec)
    names = [literal(s.get("label") or "") for s in series]
    chosen = highlighted(spec, names, "the series labels")
    # Two lines of one name go to the legend, whose gate refuses them.
    direct = flag(spec, "end_labels") and all(names) and len(set(names)) == len(names)
    ends: list[tuple[float, float]] = []
    for i, s in enumerate(series):
        y = _numbers(s.get("values"), f"series[{i}].values")
        raw_x = s.get("x") or spec.get("x")
        x = _numbers(raw_x, f"series[{i}].x", expect=y.size) if raw_x else np.arange(y.size)
        style = series_line_style(spec, s, i, y.size, marker=not direct, dash=not direct)
        if chosen is not None and i not in chosen:
            style.update(color=MUTED_LINE, linewidth=1.2, zorder=1.9)
        colour = style["color"]
        ax.plot(x, y, label=literal(s.get("label")) if s.get("label") else None, **style)
        ends.append((float(x[-1]), float(y[-1])))
        band = s.get("band")
        if band is not None:
            b = (
                _numbers(band, f"series[{i}].band", expect=y.size)
                if isinstance(band, list)
                else _numbers([band] * y.size, f"series[{i}].band")
            )
            ax.fill_between(x, y - b, y + b, color=colour, alpha=0.16, linewidth=0)
    if flag(spec, "logx"):
        for i, s in enumerate(series):
            _require_positive(
                _numbers(s.get("x") or spec.get("x") or [], f"series[{i}].x"), f"series[{i}].x", "x"
            )
        ax.set_xscale("log")
        fix_log_ticks(ax, "x")
    if flag(spec, "logy"):
        for i, s in enumerate(series):
            _require_positive(
                _numbers(s.get("values"), f"series[{i}].values"), f"series[{i}].values", "y"
            )
        ax.set_yscale("log")
        fix_log_ticks(ax, "y")
    if direct and not getattr(ax, "aii_inset", False):
        # Names stand at the plot's right edge, so the lines have to reach it.
        reach = max(x for x, _ in ends)
        ax.set_xlim(right=reach)
        ax.set_ylim(ax.get_ylim())
        if label_line_ends(ax, names, reach, [y for _, y in ends]):
            for i, (x, y) in enumerate(ends):
                muted = chosen is not None and i not in chosen
                ax.plot(
                    [x],
                    [y],
                    "o",
                    color=MUTED_LINE if muted else PALETTE[i % len(PALETTE)],
                    markersize=4.5,
                    clip_on=False,
                    zorder=4,
                )
            error_note(ax, spec)
            return
    _legend(ax, spec, series, extra=_error_key(ax, spec, band=True))


def render_scatter(ax, spec: dict) -> None:
    """Scatter with an optional least-squares fit and its equation.

    The fit is computed here rather than accepted from the spec so the line
    always matches the plotted points — a fit passed in alongside the data
    can silently disagree with it.

    ``logx`` / ``logy`` put either axis on a log scale. Reach for them when a
    quantity spans decades — parameters, tokens, cost — rather than letting
    the top decade swallow everything below it. ``zoom`` enlarges a stretch
    of x in a free corner. A panel's cell prints R² alone, not the equation.
    """
    series = _series(spec)
    for i, s in enumerate(series):
        if not s.get("x") or not (s.get("values") or s.get("y")):
            raise SpecError(f"series[{i}] needs both 'x' and 'values'")
        y = _numbers(s.get("values") or s.get("y"), f"series[{i}].values")
        x = _numbers(s.get("x"), f"series[{i}].x", expect=y.size)
        colour = PALETTE[i % len(PALETTE)]
        ax.scatter(
            x,
            y,
            s=30,
            alpha=0.75,
            color=colour,
            marker=series_marker(spec, s, i),
            edgecolors="white",
            linewidths=0.4,
            label=literal(s.get("label")) if s.get("label") else None,
        )
        if flag(spec, "fit"):
            _require_fittable(x, y, f"series[{i}]")
            slope, intercept = np.polyfit(x, y, 1)
            xs = np.linspace(x.min(), x.max(), 100)
            alone = len(series) == 1
            ax.plot(xs, slope * xs + intercept, color="#404040" if alone else colour, linewidth=1.4)
            r = float(np.corrcoef(x, y)[0, 1])
            in_cell = content_places(ax.figure) != 1
            # The corner a rising cloud leaves empty is top left, a falling one's
            # top right; one line per series, each with the name it belongs to.
            falling = slope < 0
            name = "" if alone or not s.get("label") else f"{literal(s['label'])}: "
            ax.annotate(
                # The sign is the OPERATOR, not part of the number: a
                # negative intercept printed "y = 0.762x + -4.05", which
                # nobody writes — and the two signs in it were different
                # glyphs, because an f-string gives an ASCII hyphen while the
                # axis ticks an inch away carry U+2212. Both numbers go
                # through ``number`` for the same reason.
                f"{name}R² = {r * r:.2f}"
                if in_cell
                else f"{name}y = {number(slope, '.3g')}x "
                f"{'\N{MINUS SIGN}' if intercept < 0 else '+'} "
                f"{number(abs(intercept), '.3g')}   (R² = {r * r:.3f})",
                (0.98 if falling else 0.02, 1.0),
                xycoords="axes fraction",
                xytext=(0, -3 - 1.35 * value_pt() * i),
                textcoords="offset points",
                ha="right" if falling else "left",
                va="top",
                fontsize=value_pt(),
            )
    # Gated exactly as ``line`` and ``scaling`` gate theirs. Without it a log
    # axis MASKS every non-positive point instead of refusing: five points
    # were drawn trending up while the fit annotation above them read
    # "y = -1.75x + 53.2", because the slope was still computed over the two
    # at x = 0 that the reader cannot see. The figure disagreed with itself.
    if flag(spec, "logx"):
        for i, s in enumerate(series):
            _require_positive(
                _numbers(s.get("x") or spec.get("x") or [], f"series[{i}].x"), f"series[{i}].x", "x"
            )
        ax.set_xscale("log")
        fix_log_ticks(ax, "x")
    if flag(spec, "logy"):
        for i, s in enumerate(series):
            _require_positive(
                _numbers(s.get("values"), f"series[{i}].values"), f"series[{i}].values", "y"
            )
        ax.set_yscale("log")
        fix_log_ticks(ax, "y")
    elif flag(spec, "fit"):
        # A line of type above the highest point for each printed equation.
        low, high = ax.get_ylim()
        taken = (1.35 * value_pt() * len(series) + 3) / 72.0 / axes_size_in(ax)[1]
        ax.set_ylim(low, low + (high - low) / max(1.0 - taken, 0.5))
    _legend(ax, spec, series)


#: Past this many rows or columns a heatmap stops labelling every one of them.
#: Measured at the default 7-inch width by drawing each size and asking the
#: legibility gate: every tick is still readable at 36, and at 40 there are 39
#: colliding pairs. By 512 there are 11,123, which is why a matrix that size
#: could not be drawn at all before. The gate still has the last word — this
#: only stops the figure being built in a shape it is going to refuse.
MAX_LABELLED_CELLS = 36


def _index_ticks(count: int) -> tuple[list[int], list[str]]:
    """Positions and labels for an axis that is an INDEX, not a set of names.

    Every row of a 512x512 attention map got a tick before this. The labels
    were auto-generated 1..N — position markers, not names anyone chose — and
    all 512 were drawn, so the figure was refused for label collisions and a
    large matrix could not be plotted at all. Turning annotations off did not
    help, because the ticks are numbered whether or not the cells are.

    Thinned to about ten, on round-ish steps, so the axis still says where you
    are. Only ever applied to generated indices: labels the SPEC supplied are
    names someone chose, and hiding those silently is the failure this
    catalogue refuses everywhere else.
    """
    step = max(1, round(count / 10))
    for nice in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if nice >= step:
            step = nice
            break
    positions = list(range(0, count, step))
    return positions, [str(i + 1) for i in positions]


def render_heatmap(ax, spec: dict) -> None:
    """Annotated matrix — confusion matrices, correlation, ablation grids.

    Cell text switches between black and white on the luminance of its own
    cell, so annotations stay legible at both ends of the colour map. A
    fixed text colour is unreadable at one end, which is the usual defect.

    Keys: ``matrix``, ``row_labels``, ``col_labels``, ``cbar_label``,
    ``annotate`` (default true), ``fmt`` (default ".2f"), ``cmap``,
    ``vmin``/``vmax``, and ``diverging`` — amber to blue, white at zero, for
    SIGNED quantities only. On data that never crosses zero it is refused:
    half the range would go unused and every cell would land in one arm.
    """
    raw = spec.get("matrix")
    if not isinstance(raw, list) or not raw or not all(isinstance(row, list) for row in raw):
        raise SpecError("'matrix' must be a non-empty list of equal-length rows")
    widths = {len(row) for row in raw}
    if len(widths) != 1:
        raise SpecError(f"'matrix' rows have differing lengths {sorted(widths)}")
    # Same numeric gate as every series: a NaN here made vmin/vmax NaN, which
    # collapsed the colourbar to -0.1..0.1 and saturated every real cell.
    matrix = np.vstack([_numbers(row, f"matrix[{r}]") for r, row in enumerate(raw)])
    diverging = flag(spec, "diverging")
    if diverging:
        _reject_pointless_diverging(matrix)
    cmap = colour_map(spec, DIVERGING_CMAP if diverging else SEQUENTIAL_CMAP)
    vmax = number_option(
        spec, "vmax", float(np.abs(matrix).max()) if diverging else float(matrix.max())
    )
    vmin = number_option(spec, "vmin", -vmax if diverging else float(matrix.min()))
    _require_colour_limits_cover(
        matrix, vmin, vmax, stated=[k for k in ("vmin", "vmax") if k in spec]
    )

    im = ax.imshow(matrix, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")
    cbar = ax.figure.colorbar(im, ax=ax, fraction=0.035, pad=0.02, aspect=28)
    cbar.outline.set_visible(False)
    cbar.locator = MaxNLocator(nbins=4)
    cbar.ax.tick_params(length=0)
    if spec.get("cbar_label"):
        cbar.set_label(literal(spec["cbar_label"]))

    rows = _labels({"categories": spec.get("row_labels")}, matrix.shape[0])
    cols = _labels({"categories": spec.get("col_labels")}, matrix.shape[1])
    # Named axes keep every tick; generated indices get thinned once there are
    # more of them than fit. See ``_index_ticks``.
    if spec.get("col_labels") or matrix.shape[1] <= MAX_LABELLED_CELLS:
        ax.set_xticks(np.arange(matrix.shape[1]), labels=cols)
    else:
        ax.set_xticks(*_index_ticks(matrix.shape[1]))
    if spec.get("row_labels") or matrix.shape[0] <= MAX_LABELLED_CELLS:
        ax.set_yticks(np.arange(matrix.shape[0]), labels=rows)
    else:
        ax.set_yticks(*_index_ticks(matrix.shape[0]))
    if sum(len(c) for c in cols) > 40:
        ax.tick_params(axis="x", labelrotation=35)
        for label in ax.get_xticklabels():
            label.set_ha("right")
    ax.grid(visible=False)
    # A white gap between cells in place of a frame around them, while there are
    # few enough cells for a gap to be a gap.
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    if max(matrix.shape) <= 20:
        ax.set_xticks(np.arange(1, matrix.shape[1]) - 0.5, minor=True)
        ax.set_yticks(np.arange(1, matrix.shape[0]) - 0.5, minor=True)
        ax.grid(visible=True, which="minor", axis="both", color="white", linewidth=1.6)
        ax.tick_params(which="minor", length=0)

    if flag(spec, "annotate", True):
        fmt = number_format(spec, "fmt", ".2f")
        longest = max((number(v, fmt) for v in matrix.ravel()), key=len, default="")
        _require_annotations_fit(spec, matrix.shape[1], longest)
        size = _cell_font_pt(ax, matrix.shape, longest)
        for r in range(matrix.shape[0]):
            for c in range(matrix.shape[1]):
                ax.text(
                    c,
                    r,
                    number(matrix[r, c], fmt),
                    ha="center",
                    va="center",
                    fontsize=size,
                    color=_ink_for(im, matrix[r, c]),
                )
    # Matrix rows and columns are names/index positions, not quantity scales.
    category_axis(ax, "x")
    category_axis(ax, "y")


def render_box(ax, spec: dict) -> None:
    """Box plots over raw samples — median, quartiles, whiskers, outliers.

    The compact default for comparing a handful of distributions. Choose
    ``violin`` instead when a distribution may be multi-modal, which a box
    hides completely; ``ridgeline`` past about six groups. Groups of up to 40
    samples also show every observation as a dot (``points``: false hides
    them), since five numbers and fifty give the same box. All groups share
    one colour, since each is named under its box; ``highlight`` keeps the
    named ones blue and turns the rest grey. ``comparisons`` joins tested
    pairs by brackets.
    """
    _distribution(ax, spec, kind="box")


def render_violin(ax, spec: dict) -> None:
    """Violin plots — the full density of each distribution, mirrored.

    Choose over ``box`` when the shape matters: a bimodal distribution and a
    wide unimodal one produce the same box and obviously different violins.
    Costs more width per group, so past about six groups prefer
    ``ridgeline``, and below ~20 samples per group prefer ``strip``, where
    a density estimate is more confident than the data warrants. The dark bar
    inside is the middle half of the samples, its white dot the median, and a
    note says so. A group with two clear peaks carries their values in their
    place: a median between two peaks is a value hardly any sample has.
    ``highlight`` keeps the named groups blue and turns the rest grey.
    ``comparisons`` joins tested pairs by brackets.
    """
    _distribution(ax, spec, kind="violin")


#: How far past its samples a violin's outline runs, in bandwidths: to a point.
_VIOLIN_TAILS = 3.0


def _violin_shape(values: np.ndarray, what: str, percent: bool) -> tuple[np.ndarray, np.ndarray]:
    """Outline of one violin: heights and the density there.

    The tails stop at 0 for samples that are never negative, and at 100 on an
    axis in percent: no smoothing may show a value that cannot occur.
    """
    if np.ptp(values) == 0:
        return np.full(2, values[0]), np.ones(2)
    width = kde_bandwidth(values, what, None)
    low, high = float(values.min()), float(values.max())
    bottom, top = low - _VIOLIN_TAILS * width, high + _VIOLIN_TAILS * width
    if low >= 0:
        bottom = max(bottom, 0.0)
    if percent and high <= 100:
        top = min(top, 100.0)
    at = np.linspace(bottom, top, 256)
    return at, kernel_density(values, at, width)


def _peaks(density: np.ndarray) -> list[int]:
    """Positions of the clear peaks: a third of the highest, with a real dip between."""
    inner = density[1:-1]
    tops = np.flatnonzero((inner > density[:-2]) & (inner >= density[2:])) + 1
    kept: list[int] = []
    for top in (int(k) for k in tops if density[k] >= density.max() / 3):
        if kept and density[kept[-1] : top].min() > 0.6 * min(density[kept[-1]], density[top]):
            kept[-1] = top if density[top] > density[kept[-1]] else kept[-1]
        else:
            kept.append(top)
    return kept


def _distribution(ax, spec: dict, *, kind: str) -> None:
    series = _series(spec)
    data = [_numbers(s.get("values"), f"series[{i}].values") for i, s in enumerate(series)]
    labels = [literal(s.get("label") or str(i + 1)) for i, s in enumerate(series)]
    positions = np.arange(1, len(data) + 1)

    slot_in = axes_size_in(ax)[0] / len(data)
    fills = group_colours(spec, series)
    if kind == "box":
        show_points = flag(spec, "points", max(v.size for v in data) <= 40)
        width = min(0.5, 0.75 / slot_in)
        boxes = ax.boxplot(
            data,
            positions=positions,
            widths=width,
            patch_artist=True,
            showfliers=not show_points,
            capwidths=0,
            medianprops={"color": INK, "linewidth": 1.8, "solid_capstyle": "butt"},
            whiskerprops={"color": "#606060", "linewidth": 1.0},
            boxprops={"linewidth": 0},
            flierprops={
                "marker": "o",
                "markersize": 3,
                "alpha": 0.5,
                "markerfacecolor": "#606060",
                "markeredgewidth": 0,
            },
        )
        for i, patch in enumerate(boxes["boxes"]):
            colour = fills[i]
            patch.set_facecolor(to_rgba(colour, 0.38))
            if show_points:
                # Spread by the golden ratio over the sorted values: not at random, and
                # the same picture in whatever order the samples were listed.
                aside = ((np.arange(data[i].size) * 0.618) % 1.0 - 0.5) * width * 0.6
                ax.scatter(
                    positions[i] + aside,
                    np.sort(data[i]),
                    s=11,
                    color=colour,
                    edgecolors="white",
                    linewidths=0.3,
                    zorder=2.5,
                )
    else:
        width = min(0.8, 1.5 / slot_in)
        percent = "%" in str(spec.get("ylabel") or "")
        shapes = [
            _violin_shape(v, f"series[{i}].values", percent=percent) for i, v in enumerate(data)
        ]
        stats = [
            {"coords": at, "vals": d, "mean": 0.0, "median": 0.0, "min": at[0], "max": at[-1]}
            for at, d in shapes
        ]
        bodies = ax.violin(stats, positions=positions, widths=width, showextrema=False)["bodies"]
        # Brackets of tested pairs stand above the outlines, not above the samples.
        ax.aii_tops = [float(at[-1]) for at, _ in shapes]
        single = False
        for i, (body, values) in enumerate(zip(bodies, data, strict=True)):
            body.set_facecolor(fills[i])
            body.set_alpha(0.55)
            at, density = shapes[i]
            peaks = _peaks(density) if values.size >= 30 else []
            if len(peaks) > 1:
                # To about a hundredth of the spread: a peak is no sharper than that.
                decimals = 1 - int(np.floor(np.log10(np.ptp(values))))
                fmt = f",.{int(np.clip(decimals, 0, 8))}f"
                for peak in peaks:
                    text, room = number(float(at[peak]), fmt), density[peak] / density.max()
                    if text_width_in(f"peak {text}", value_pt()) < 0.85 * width * slot_in * room:
                        text = f"peak {text}"
                    ax.text(
                        positions[i],
                        at[peak],
                        text,
                        ha="center",
                        va="center",
                        fontsize=value_pt(),
                        color=INK,
                        zorder=4,
                    )
                continue
            single = True
            low, middle, high = np.percentile(values, [25, 50, 75])
            ax.vlines(positions[i], low, high, color="#404040", linewidth=4, zorder=3)
            ax.plot(
                positions[i],
                middle,
                "o",
                color="white",
                markersize=4.5,
                markeredgecolor="#404040",
                markeredgewidth=0.8,
                zorder=4,
            )
        if single:
            error_note(ax, {"error_label": "Dot: median, bar: middle half"})

    ax.set_xticks(positions)
    ax.set_xticklabels(labels)
    ax.set_xlim(0.45, len(data) + 0.55)
    ax.tick_params(axis="x", length=0)
    category_axis(ax, "x")


def render_hist(ax, spec: dict) -> None:
    """Histogram of one or more samples, binned into counts or density.

    Right when the SHAPE of a single distribution is the point — where the
    mass sits, whether it is skewed, where it cuts off. For comparing
    distributions prefer ``ecdf``, which needs no bin-width choice and so
    cannot be tuned into telling a different story. Above two or three
    overlaid series a histogram turns to mud; use ``ridgeline``.
    ``mark`` ("median" or "mean") draws that value of each series as a line
    and prints it (``fmt``).
    """
    series = _series(spec)
    bins = spec.get("bins", 30)
    data = [_numbers(s.get("values"), f"series[{i}].values") for i, s in enumerate(series)]
    # One set of edges for every series. Each ax.hist call computes its own
    # edges from the range of the sample it is given, so two overlaid series
    # got different bin WIDTHS while sharing one "Count" axis: 400 points plus
    # a single far outlier binned 3.6x wider than the same 400 points alone,
    # and its bars came out 2.9x taller. The reader compares bar heights; they
    # are only comparable when the bars measure equal intervals. ``bins`` is a
    # positive int by the time it gets here — ``validate_spec`` owns that, for
    # panels too — so the count is simply re-read over the pooled sample.
    if len(data) > 1:
        bins = np.histogram_bin_edges(np.concatenate(data), bins=bins)
    for i, s in enumerate(series):
        vals = data[i]
        ax.hist(
            vals,
            bins=bins,
            label=literal(s.get("label")) if s.get("label") else None,
            color=PALETTE[i % len(PALETTE)],
            alpha=0.5 if len(series) > 1 else 0.8,
            histtype="stepfilled" if len(series) > 1 else "bar",
            density=flag(spec, "density"),
            edgecolor="none" if len(series) > 1 else "white",
            linewidth=0.5,
        )
    if flag(spec, "density"):
        ax.set_ylabel(literal(spec.get("ylabel") or "Density"))
    else:
        # A count axis has no half-observations on it. matplotlib's default
        # locator happily labels a small sample 0.00, 0.25, 0.50 ..., which
        # says the bin holding one item holds a quarter of one.
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True, steps=[1, 2, 5, 10]))
        ax.set_ylabel(literal(spec.get("ylabel") or "Count"))
    mark = spec.get("mark")
    if mark is not None:
        if mark not in ("median", "mean"):
            raise SpecError(f'\'mark\' must be "median" or "mean", got {mark!r}')
        centres = [float(np.median(v) if mark == "median" else np.mean(v)) for v in data]
        top = ax.get_ylim()[1]
        ax.set_ylim(0, top * 1.1)
        fmt = fitting_format(spec, ".0f", np.concatenate(data))
        for centre in centres:
            ax.vlines(centre, 0, top * 1.04, color="#404040", linewidth=1.1, linestyle=(0, (4, 2)))
            leftmost = len(centres) > 1 and centre == min(centres)
            words = number(centre, fmt)
            beside(
                ax,
                f"{mark} {words}" if len(centres) == 1 else words,
                (centre, top * 1.04),
                "left" if leftmost else "right",
                color=INK,
            )
    _legend(ax, spec, series, headroom=mark is None)


def render_ecdf(ax, spec: dict) -> None:
    """Empirical CDFs — compares whole distributions without binning choices.

    Preferred over a histogram when the comparison is between distributions
    rather than about the shape of one: no bin width to argue about.
    """
    series = _series(spec)
    for i, s in enumerate(series):
        # No empty check: `numbers` refuses an empty list on the line above,
        # with a message that names the series. A `continue` here could only
        # ever be reached by a value that got past it, and there is none.
        vals = np.sort(_numbers(s.get("values"), f"series[{i}].values"))
        y = np.arange(1, vals.size + 1) / vals.size
        style = series_line_style(spec, s, i, vals.size)
        if "markevery" in style:
            # A dashed ECDF ends on a rise one step tall, which can fall in a
            # dash gap and make the curve look as if it stops short of 1.
            # Marking by index keeps the stagger and always marks the end.
            stride = max(2, round(vals.size * style["markevery"][1]))
            start = round(stride * ((i * 0.618) % 1.0))
            style["markevery"] = sorted({*range(start, vals.size, stride), vals.size - 1})
        ax.step(
            vals,
            y,
            where="post",
            label=literal(s.get("label")) if s.get("label") else None,
            **style,
        )
    ax.set_ylim(0, 1.02)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], labels=["0", "0.25", "0.5", "0.75", "1"])
    _legend(ax, spec, series)


def render_scaling(ax, spec: dict) -> None:
    """Log-log scaling curve with a fitted power law.

    The fitted exponent is the finding in a scaling figure, so it is
    computed from the plotted points and annotated rather than left for the
    reader to eyeball off a log axis.

    ``fit`` turns that off, and defaults to true. It went unnamed here for
    long enough that the only way to learn the fit was optional was to read
    the renderer — while the exponent it draws is the claim the figure makes,
    which is exactly the sort of key a caller has to be able to find.
    ``zoom`` enlarges a stretch of x in a free corner.
    """
    series = _series(spec)
    for i, s in enumerate(series):
        y = _numbers(s.get("values"), f"series[{i}].values")
        x = _numbers(s.get("x") or spec.get("x"), f"series[{i}].x", expect=y.size)
        _require_positive(x, f"series[{i}].x", "x")
        _require_positive(y, f"series[{i}].values", "y")
        colour = PALETTE[i % len(PALETTE)]
        fitted = flag(spec, "fit", True)
        style = series_line_style(spec, s, i, y.size, dash=False, mark_single=True)
        if fitted:
            # Measured points and a fitted line: joining the points as well
            # draws two lines on top of each other.
            style.update(linestyle="none", markersize=6.5)
        (points,) = ax.plot(
            x, y, label=literal(s.get("label")) if s.get("label") else None, **style
        )
        if fitted:
            _require_fittable(np.log(x), np.log(y), f"series[{i}]")
            exponent, log_c = np.polyfit(np.log(x), np.log(y), 1)
            xs = np.logspace(np.log10(x.min()), np.log10(x.max()), 100)
            (line,) = ax.plot(
                xs, np.exp(log_c) * xs**exponent, color=colour, linewidth=1.3, zorder=1.9
            )
            line.aii_name = literal(s.get("label") or "")
            words = f"exponent = {number(exponent, '.3f')}"
            if s.get("label") and len(series) > 1:
                # Beside the name, where it cannot lie on a neighbour's line.
                entry = f"{literal(s['label'])}, {words}"
                points.set_label(entry)
                names = getattr(ax.figure, "aii_shown_names", {})
                ax.figure.aii_shown_names = {**names, entry: literal(s["label"])}
                continue
            middle = float(np.sqrt(x.min() * x.max()))
            falling = exponent < 0
            ax.annotate(
                words,
                (middle, float(np.exp(log_c) * middle**exponent)),
                xytext=(5 if falling else -5, 4),
                textcoords="offset points",
                ha="left" if falling else "right",
                va="bottom",
                fontsize=value_pt(),
            )
    ax.set_xscale("log")
    ax.set_yscale("log")
    # A loss axis typically spans well under a decade — without this the
    # y-axis renders with no labels at all.
    fix_log_ticks(ax, "x")
    fix_log_ticks(ax, "y")
    _legend(ax, spec, series)


def render_area(ax, spec: dict) -> None:
    """Stacked areas — how a total divides into parts across a continuous axis.

    Use when the TOTAL and its composition both matter, e.g. token spend by
    pipeline stage over time. The top edge is the total; each band is a
    part. Only the bottom band has a flat baseline, so comparing the middle
    bands against each other is unreliable — if that comparison is the
    point, use ``line`` with one line per part. Requires non-negative
    values, since a negative band would overlap the one beneath it.
    ``band_labels`` writes each name inside its band in place of the legend,
    where every band is thick enough somewhere to hold its name.
    """
    series = _series(spec)
    n = max(len(s.get("values") or []) for s in series)
    x = _numbers(spec.get("x"), "x", expect=n) if spec.get("x") else np.arange(n)
    stack = [
        _numbers(s.get("values"), f"series[{i}].values", expect=n) for i, s in enumerate(series)
    ]
    # The docstring above has always said non-negative; nothing enforced it.
    # ``stackplot`` runs a cumulative sum, so a negative band folds back over
    # the one beneath and the later series is painted on top: bands of 10/−8/5
    # drew as 10/8/5 with the reader seeing 2/5/3 and a top edge of 10 where
    # the total is 7. Every number on the figure is wrong. Refused the way
    # stacked ``bar`` and ``stacked_pct`` already refuse it.
    for i, vals in enumerate(stack):
        if np.any(vals < 0):
            raise SpecError(
                f"series[{i}].values has a negative in a STACKED area. Bands are drawn "
                "end to end, so a negative one overlaps the band beneath it and every "
                "height — including the top edge the reader takes for the total — stops "
                "matching its value. Use 'line' with one line per part for signed "
                "quantities."
            )
    names = [literal(s.get("label") or "") for s in series]
    ax.stackplot(
        x,
        *stack,
        labels=names,
        colors=[PALETTE[i % len(PALETTE)] for i in range(len(series))],
        alpha=0.8,
        edgecolor="white",
        linewidth=0.8,
    )
    ax.margins(x=0)
    if np.allclose(x, np.round(x)):
        ax.xaxis.set_major_locator(MaxNLocator(nbins=8, integer=True))
    if flag(spec, "band_labels") and _name_bands(ax, x, stack, names):
        return
    _legend(ax, spec, series)


def _name_bands(ax, x, stack: list, names: list[str]) -> bool:
    """Write each name inside its own band; ``False``, writing none, if one does not fit."""
    top = float(np.sum(stack, axis=0).max()) * 1.05
    if not all(names) or len(set(names)) < len(names) or top <= 0:
        return False
    width_in, height_in = axes_size_in(ax)
    ax.set_ylim(0, top)
    points = value_pt()
    fine = np.linspace(x[0], x[-1], 200)
    base = np.zeros(fine.size)
    places = []
    for values, name in zip(stack, names, strict=True):
        upper = base + np.interp(fine, x, values)
        half = text_width_in(name, points) / 2 + 0.05
        reach = half / width_in * (fine[-1] - fine[0])
        best = None
        for centre in fine[(fine - reach >= fine[0]) & (fine + reach <= fine[-1])]:
            inside = (fine >= centre - reach) & (fine <= centre + reach)
            low, high = float(base[inside].max()), float(upper[inside].min())
            if best is None or high - low > best[0]:
                best = (high - low, centre, (high + low) / 2)
        if best is None or best[0] / top * height_in < 1.15 * points / 72.0:
            return False
        places.append((best[1], best[2], name))
        base = upper
    for i, (at, height, name) in enumerate(places):
        ax.text(
            at,
            height,
            name,
            ha="center",
            va="center",
            fontsize=points,
            color=ink_on(to_rgba(PALETTE[i % len(PALETTE)], 0.8)),
        )
    return True


def render_forest(ax, spec: dict) -> None:
    """Effect sizes with confidence intervals, one row per item.

    The right figure for an ablation or a per-benchmark delta: it shows
    whether an interval crosses zero, which a bar chart obscures. A row whose
    interval holds ``null_line`` (default 0) is drawn hollow and grey, so what
    is established stands out from what is not. ``annotate`` prints value and
    interval at the right (``fmt``), ``error_label`` says what the interval is,
    and ``sides`` names the two directions, e.g. ``["worse", "better"]``.
    """
    series = _series(spec)
    s = series[0]
    values = _numbers(s.get("values"), "series[0].values")
    errs = (
        _error_bars(s.get("errors"), "series[0].errors", expect=values.size)
        if s.get("errors")
        else np.zeros(values.size)
    )
    labels = _labels(spec, values.size)
    y = np.arange(values.size)
    null = number_option(spec, "null_line", 0.0)
    open_question = (np.abs(values - null) <= errs) & (errs > 0)

    ax.axvline(null, color="#808080", linewidth=0.9, zorder=1)
    for unsure, colour, fill in ((False, PALETTE[0], PALETTE[0]), (True, "#8C8C8C", "white")):
        rows = open_question == unsure
        if rows.any():
            ax.errorbar(
                values[rows],
                y[rows],
                xerr=errs[rows],
                fmt="o",
                color=colour,
                markerfacecolor=fill,
                markeredgecolor=colour,
                markeredgewidth=1.2,
                ecolor=colour,
                elinewidth=1.6,
                capsize=0,
                markersize=6.5,
            )
    ax.set_yticks(y, labels=labels)
    ax.set_ylim(values.size - 0.4, -0.6)
    ax.grid(axis="x", visible=True)
    quiet_rows(ax)
    if flag(spec, "annotate"):
        fmt = number_format(spec, "fmt", ".1f")
        for yi, v, e in zip(y, values, errs, strict=True):
            interval = f"  [{number(v - e, fmt)}, {number(v + e, fmt)}]" if s.get("errors") else ""
            ax.annotate(
                number(v, fmt) + interval,
                (1.0, yi),
                xycoords=("axes fraction", "data"),
                xytext=(8, 0),
                textcoords="offset points",
                va="center",
                fontsize=value_pt(),
                annotation_clip=False,
            )
    sides = spec.get("sides")
    explained = flag(spec, "annotate") and isinstance(spec.get("error_label"), str)
    if sides is not None or explained:
        # The words get a row of their own above the first one, clear of a heading.
        ax.set_ylim(top=-1.15)
    if sides is not None:
        if not (
            isinstance(sides, list) and len(sides) == 2 and all(isinstance(t, str) for t in sides)
        ):
            raise SpecError(
                f'\'sides\' must be two words, left then right, like ["worse", "better"], got {sides!r}'
            )
        for words, align, shift in (
            (f"\N{LEFTWARDS ARROW} {literal(sides[0])}", "right", -5),
            (f"{literal(sides[1])} \N{RIGHTWARDS ARROW}", "left", 5),
        ):
            ax.annotate(
                words,
                (null, -0.8),
                xytext=(shift, 0),
                textcoords="offset points",
                ha=align,
                va="center",
                fontsize=value_pt(),
                color=SOFT_INK,
                annotation_clip=False,
            )
    if explained:
        # Over the printed intervals it describes.
        ax.annotate(
            literal(spec["error_label"]),
            (1.0, -0.8),
            xycoords=("axes fraction", "data"),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            fontsize=value_pt(),
            color=SOFT_INK,
            annotation_clip=False,
        )
    else:
        error_note(ax, spec)


def render_pareto(ax, spec: dict) -> None:
    """Many runs without names in one to four groups, each with its line of best runs.

    For dozens of runs per group, where the question is which GROUP does
    better at each cost. Choose ``cost_quality`` when the reader must find the
    names worth choosing. The frontier is computed, so it cannot disagree with
    the points. ``categories`` on a series names its points; without it they
    stay unnamed.

    ``logx`` puts cost on a log scale, which is usually what a cost axis
    wants: the cheap end is where the trade-offs are, and a linear axis
    crushes them against zero. ``frontier`` (default true) draws the line and
    greys every point another one beats on both counts.
    """
    series = _series(spec)
    room_left = 0.0
    for i, s in enumerate(series):
        y = _numbers(s.get("values"), f"series[{i}].values")
        x = _numbers(s.get("x"), f"series[{i}].x", expect=y.size)
        # The paper's own colour is asked for here, or the tint and the line would miss it.
        colour = (spec.get("color_map") or {}).get(s.get("label"), PALETTE[i % len(PALETTE)])
        # With several series a beaten point keeps a tint of its series' colour.
        beaten = MUTED_LINE if len(series) == 1 else to_rgba(colour, 0.4)
        on_frontier = [
            not flag(spec, "frontier", True)
            or not np.any((x <= xi) & (y >= yi) & ((x < xi) | (y > yi)))
            for xi, yi in zip(x, y, strict=True)
        ]
        ax.scatter(
            x,
            y,
            s=[(44 if best else 30) * (1.0 if x.size <= 20 else 0.6) for best in on_frontier],
            color=[colour if best else beaten for best in on_frontier],
            marker=series_marker(spec, s, i),
            edgecolors="white",
            linewidths=0.5,
            zorder=3,
        )
        if s.get("label"):
            # The key shows a point of the frontier, whichever point comes first.
            ax.scatter(
                [],
                [],
                s=44,
                color=colour,
                marker=series_marker(spec, s, i),
                label=literal(s["label"]),
                edgecolors="white",
                linewidths=0.5,
            )
        scale = np.log10 if flag(spec, "logx") and np.all(x > 0) else np.asarray
        plot_in = 0.85 * axes_size_in(ax)[0]
        left_in = (scale(x) - scale(x).min()) / max(np.ptp(scale(x)), 1e-9) * plot_in
        names = _labels(s, x.size) if s.get("categories") else []
        lacking = [
            text_width_in(name, value_pt()) - room
            for name, best, room in zip(names, on_frontier, left_in, strict=False)
            if best
        ]
        # Up to a third of the plot goes to the names left of the cheapest points.
        spare = min(0.33 * plot_in, max(lacking, default=0.0))
        room_left = max(room_left, spare)
        for xi, yi, name, best, room in zip(x, y, names, on_frontier, left_in, strict=False):
            # Nothing can lie above and left of a frontier point, or it would be beaten;
            # near the axis a long name has no room there and goes below on the right.
            left = best and text_width_in(name, value_pt()) <= room + spare + 0.01
            place_point_label(
                ax,
                name,
                (xi, yi),
                offset=(-4, 4) if left else (5, -9),
                ha="right" if left else "left",
                fontsize=value_pt() - 0.5,
                color=INK if best else SOFT_INK,
            )
        if flag(spec, "frontier", True) and x.size:
            # Sort by x ascending, and within one x by y DESCENDING. Sorting on
            # x alone left equal-x points in spec order, so the walk below took
            # whichever came first: with (1, 2) listed before (1, 5) the
            # staircase ran through (1, 2), a point another point beats on the
            # same cost. The same four points in the other order gave a
            # different frontier, which a computed frontier must never do.
            order = np.lexsort((-y, x))
            fx, fy, best = [], [], -np.inf
            for xi, yi in zip(x[order], y[order], strict=False):
                if yi > best:
                    best = yi
                    fx.append(xi)
                    fy.append(yi)
            ax.step(fx, fy, where="post", color=colour, alpha=0.5, linewidth=1.4, zorder=2)
    # As in ``scatter``: a masked point is one the FRONTIER was computed from
    # and the reader cannot see, so the staircase would claim a corner that
    # nothing on the canvas supports.
    if flag(spec, "logx"):
        for i, s in enumerate(series):
            _require_positive(_numbers(s.get("x"), f"series[{i}].x"), f"series[{i}].x", "x")
        ax.set_xscale("log")
        fix_log_ticks(ax, "x")
    if room_left > 0.2:
        low, high = ax.xaxis.get_transform().transform(np.asarray(ax.get_xlim(), dtype=float))
        low -= (high - low) * room_left / (0.85 * axes_size_in(ax)[0] - room_left)
        ax.set_xlim(left=float(ax.xaxis.get_transform().inverted().transform(low)))
    _legend(ax, spec, series)


_CORE_RENDERERS = {
    "bar": render_bar,
    "barh": render_barh,
    "line": render_line,
    "scatter": render_scatter,
    "heatmap": render_heatmap,
    "box": render_box,
    "violin": render_violin,
    "hist": render_hist,
    "ecdf": render_ecdf,
    "scaling": render_scaling,
    "area": render_area,
    "forest": render_forest,
    "pareto": render_pareto,
}


# The catalogue, assembled from every family. Each family module owns one
# kind of figure and registers itself here, so adding a chart type is a new
# function plus one dict entry — never an edit to the CLI or the dispatcher.
#
# A duplicate name would silently shadow whichever family imported first, so
# it is caught here rather than discovered when the wrong chart appears.
_FAMILIES = (
    ("core", _CORE_RENDERERS),
    ("compare", COMPARE_RENDERERS),
    ("eval", EVAL_RENDERERS),
    ("dist", DIST_RENDERERS),
    ("extra", EXTRA_RENDERERS),
    ("more", MORE_RENDERERS),
    ("sets", SETS_RENDERERS),
    ("stats", STATS_RENDERERS),
    ("cluster", CLUSTER_RENDERERS),
    ("ml", ML_RENDERERS),
    ("fields", FIELDS_RENDERERS),
)

RENDERERS: dict = {}
_OWNER: dict[str, str] = {}
for _family, _members in _FAMILIES:
    for _name, _fn in _members.items():
        if _name in RENDERERS:
            raise RuntimeError(
                f"chart type {_name!r} is registered by both {_OWNER[_name]!r} "
                f"and {_family!r} — one would silently shadow the other"
            )
        RENDERERS[_name] = _fn
        _OWNER[_name] = _family
