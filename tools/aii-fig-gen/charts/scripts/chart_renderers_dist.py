"""Distribution, relationship and flow renderers — one per chart type.

Same contract as ``chart_renderers``: ``render_x(ax, spec) -> None``, drawing
onto an Axes the caller already owns. Nothing here builds a figure, saves a
file or touches ``plt`` global state, which is what lets ``panel`` compose
any of them into a subplot grid without a special case per type.

This is the family a results section reaches for once the headline bar chart
exists:

* **How a metric is distributed**, not just what its mean was — ``ridgeline``
  across many groups, ``strip`` when n is small enough to show every run.
* **How two measured quantities relate** at a density a plain scatter cannot
  carry — ``bubble`` (a third variable on marker area), ``hexbin`` (tens of
  thousands of points), ``contour`` (a sampled 2-D field), ``corr`` (every
  pairwise correlation at once).
* **Where a budget or a schedule goes** — ``sankey``, ``timeline``.

Tolerant about presentation, strict about data, exactly as the core family
is: a missing colour or title falls back, but every number still enters
through ``chart_common.numbers`` and anything that would make the picture
disagree with its numbers raises ``SpecError`` naming the key and index.

Three defects specific to *these* types are worth naming, because each one
exits zero and produces a confident, plausible, wrong figure:

* a Sankey whose flows do not balance — matplotlib logs that at INFO level
  and draws it anyway, so the arrow widths silently stop adding up;
* a bubble chart that encodes its third variable on marker RADIUS — the
  reader judges area, so a 2x value reads as 4x;
* a correlation matrix on a sequential colour map, where the eye reads
  "large" instead of "positive" and the sign of every cell is lost.

Dependencies are matplotlib, numpy and the standard library. scipy is not a
declared dependency of the deployed image, so the density estimate below is
written out longhand rather than imported.
"""

from __future__ import annotations

import itertools
import re
import textwrap
from dataclasses import dataclass, field

import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SpecError,
    colour_map,
    flag,
    legend_place,
    number_format,
    number_option,
    type_name,
)
from chart_common import (
    cell_font_pt as _cell_font_pt,
)
from chart_common import (
    draw_legend as _legend,
)
from chart_common import (
    ink_for as _ink_for,
)
from chart_common import (
    ink_on as _ink_on,
)
from chart_common import (
    kde_bandwidth as _bandwidth,
)
from chart_common import (
    kernel_density as _kde,
)
from chart_common import (
    labels_for as _labels,
)
from chart_common import (
    numbers as _numbers,
)
from chart_common import (
    require_positive as _require_positive,
)
from chart_common import (
    scalar_number as _scalar,
)
from chart_common import (
    series_of as _series,
)
from chart_labels import highlighted
from chart_style import (
    DIVERGING_CMAP,
    PALETTE,
    SEQUENTIAL_CMAP,
    content_places,
    fix_log_ticks,
    literal,
    number,
    place_legend,
    place_point_label,
)
from matplotlib import rcParams
from matplotlib.colors import LogNorm, to_rgba
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path as OutlinePath
from matplotlib.patheffects import withStroke
from matplotlib.ticker import FuncFormatter, NullFormatter

# Points across the shared x-range of a ridgeline. Enough that a mode is a
# curve rather than a polygon, few enough that the kernel sum stays cheap.
_KDE_GRID = 256
# Kernel support: past three bandwidths a Gaussian contributes under 0.5% of
# its mass, so this is where the curve can be cut without visibly clipping it.
_KDE_TAILS = 3.0
# Hexbin cells across the width. Past this the hexagons are sub-pixel at print
# size and the plot degrades into noise that looks like structure.
_MAX_GRIDSIZE = 200
# Contour levels. Past this the labels collide and the fill bands are thinner
# than the lines separating them.
_MAX_LEVELS = 60
# Sankey flow balance, as a fraction of the total input. Loose enough to
# forgive inputs rounded to three significant figures, tight enough that a
# genuinely unbalanced diagram — one whose widths do not add up — is refused.
_SANKEY_REL_TOL = 1e-3


# --------------------------------------------------------------------------
# shared helpers
# --------------------------------------------------------------------------


def _positive_int(spec: dict, key: str, default: int, *, maximum: int) -> int:
    """An integer spec key that becomes an allocation or a label count."""
    value = spec.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SpecError(f"'{key}' must be a positive integer, got {value!r}")
    if value > maximum:
        raise SpecError(
            f"'{key}' of {value} is past what a figure can show legibly (max {maximum})"
        )
    return value


def _grouped(spec: dict) -> tuple[list[np.ndarray], list[str]]:
    """Per-group samples and their labels — the shape of a group-wise chart.

    An EMPTY group is rejected rather than skipped. Skipping renumbers every
    row after it, so the label "Ours" ends up against the samples belonging
    to the next group along and the figure is wrong in a way no reader can
    see.
    """
    series = _series(spec)
    data = []
    for i, s in enumerate(series):
        values = _numbers(s.get("values"), f"series[{i}].values")
        data.append(values)
    labels = [literal(s.get("label") or str(i + 1)) for i, s in enumerate(series)]
    return data, labels


def _xy_of(series_entry: dict, index: int) -> tuple[np.ndarray, np.ndarray]:
    """The ``x``/``values`` pair of one series, both gated and length-matched."""
    raw_y = series_entry.get("values") or series_entry.get("y")
    if not raw_y or not series_entry.get("x"):
        raise SpecError(f"series[{index}] needs both 'x' and 'values'")
    y = _numbers(raw_y, f"series[{index}].values")
    x = _numbers(series_entry.get("x"), f"series[{index}].x", expect=y.size)
    return x, y


#: Everything a spec did not single out with ``highlight``.
QUIET = "#A9B0B6"
#: The ink of a mean, a median or a trend line: black, whatever the group's
#: colour, so "the black line is the middle" holds in every figure.
CENTRE_INK = "#1a1a1a"
#: Secondary words: a column heading, a threshold's value.
SOFT_INK = "#555555"


def small_pt() -> float:
    """Type size for words inside the plot: smaller than the ticks, still printable."""
    return max(7.5, 0.77 * float(rcParams["font.size"]))


def tint(colour, share: float) -> tuple:
    """``colour`` mixed with white, OPAQUE: ``share`` 1 is the colour, 0 is white.

    Alpha would let what lies behind shine through, and two overlapping
    groups then make a third colour that means nothing.
    """
    red, green, blue, _ = to_rgba(colour)
    return (1 - share + share * red, 1 - share + share * green, 1 - share + share * blue)


def group_colours(spec: dict, series: list[dict]) -> list[str]:
    """One colour per group whose name already stands on the axis.

    A second key to the same thing: eight hues for eight rows that are each
    named beside their mark say nothing and make the reader look for a
    meaning. So all groups share one colour, and ``highlight`` is what earns
    a group its own: that one stays blue and the others go grey. A paper's
    ``color_map`` still wins for a group it names.
    """
    names = [str(entry.get("label") or i + 1) for i, entry in enumerate(series)]
    picked = highlighted(spec, [literal(name) for name in names], "the series labels")
    paper = spec.get("color_map") or {}
    base = [PALETTE[0] if picked is None or i in picked else QUIET for i in range(len(names))]
    return [paper[name] if name in paper else base[i] for i, name in enumerate(names)]


def value_format_for(values) -> str:
    """A format with about three figures across the spread of ``values``.

    54.7 and 69.8 rather than 54.68 and 7e+01: a number beside a mark is read
    against its neighbours, so all of them carry the same decimals: no more
    than four figures, unless the neighbours differ only further down.
    """
    spread = float(np.ptp(np.asarray(values, dtype=float)))
    if spread <= 0:
        return ".3g"
    fine = 2 - int(np.floor(np.log10(spread)))
    four_figures = 3 - int(np.floor(np.log10(float(np.abs(values).max()))))
    decimals = int(np.clip(min(fine, max(four_figures, fine - 1)), 0, 8))
    return f",.{decimals}f"


def text_inches(ax, text: str, pt: float) -> float:
    """How wide ``text`` prints, measured in the font it will be drawn in."""
    renderer = ax.figure.canvas.get_renderer()
    probe = ax.text(0, 0, text, fontsize=pt)
    width = probe.get_window_extent(renderer).width / ax.figure.dpi
    probe.remove()
    return float(width)


def _title_above(ax) -> bool:
    """Whether the place just above the plot belongs to a title."""
    return content_places(ax.figure) > 1 or getattr(ax.figure, "aii_title_drawn", False)


def print_centres(ax, places, values: list[float], word: str, *, rule: float, marks: float) -> None:
    """Print the mean or median of each column beside its black rule.

    ``rule`` and ``marks`` are how far the rule and the points reach from the
    middle of a column, in column units. Where the gap to the next column is
    too small for a number, the numbers stand in one row above the plot, or
    along its top edge where a title takes that place, and upright in very
    narrow columns.
    """
    fmt, pt = value_format_for(values), small_pt()
    texts = [number(value, fmt) for value in values]
    widest = max(text_inches(ax, text, pt) for text in texts)
    column = axes_inches(ax)[0] / (len(values) + 0.1)
    if column * (1.0 - rule - marks) >= widest + 0.06:
        for x, value, text in zip(places, values, texts, strict=True):
            ax.annotate(
                text,
                (x + rule, value),
                textcoords="offset points",
                xytext=(3, 0),
                ha="left",
                va="center",
                fontsize=pt,
                zorder=5,
            )
        # The word is needed once, and beside the last column it is free of
        # points. A text of its own, so no column's number carries it.
        ax.annotate(
            word,
            (places[-1] + rule, values[-1]),
            textcoords="offset points",
            xytext=(3, 0.62 * pt),
            ha="left",
            va="bottom",
            fontsize=pt,
            color=SOFT_INK,
            zorder=5,
        )
        return
    upright = widest + 0.05 > column
    titled = _title_above(ax)
    if titled:
        # Two lines of room at the top: the word, and the numbers under it.
        rows = 1.35 * pt / 72 + (widest if upright else pt / 72) + 0.08
        low, high = ax.get_ylim()
        ax.set_ylim(low, low + (high - low) / (1.0 - min(0.4, rows / axes_inches(ax)[1])))
        # Read by ``chart_extras``: brackets over the groups go under this row.
        ax.aii_top_row_in = rows
    for x, text in zip(places, texts, strict=True):
        ax.annotate(
            text,
            (x, 1.0),
            xycoords=ax.get_xaxis_transform(),
            textcoords="offset points",
            xytext=(0, -1.35 * pt if titled else 3),
            ha="center",
            va="top" if titled else "bottom",
            rotation=90 if upright else 0,
            fontsize=pt,
        )
    ax.annotate(
        word,
        (0.0, 1.0),
        xycoords="axes fraction",
        textcoords="offset points",
        xytext=(4, 0) if titled else (-4, 3),
        ha="left" if titled else "right",
        va="top" if titled else "bottom",
        fontsize=pt,
        color=SOFT_INK,
    )


def upright_columns(spec: dict, width: float) -> str:
    """8:5, and taller by the height of the names where they must be turned."""
    names = [str(entry.get("label") or "") for entry in spec.get("series") or []]
    longest = max((len(name) for name in names), default=0)
    turned = longest * 0.075 > 1.7 * width / max(len(names), 1)
    return f"{width:g}:{width * 0.625 + (min(1.5, longest * 0.055) if turned else 0.0):.2f}"


def light_to_dark(spec: dict):
    """The colour map of a density: nearly white for little, dark blue for much.

    On a white page the DARK cell is the one the eye takes for "a lot". A map
    that starts dark prints the emptiest cells the loudest. The first sixth
    of the map is cut off, so that a cell holding one observation still shows.
    """
    from matplotlib import colormaps
    from matplotlib.colors import ListedColormap

    name = colour_map(spec, SEQUENTIAL_CMAP)
    if name != SEQUENTIAL_CMAP:
        return colormaps[name]
    return ListedColormap(colormaps[name](np.linspace(0.16, 1.0, 256)), name="density")


def scale_note(ax, text: str) -> None:
    """Say what the numbers IN a plot are, above its left end.

    Under a drawn title or in a panel that line is taken, so the words go
    below the name of the x axis (``chart_gen`` prints ``aii_note`` there).
    """
    if _title_above(ax):
        ax.aii_note = literal(text)
    else:
        ax.set_title(literal(text), loc="left", fontsize=small_pt(), color=SOFT_INK)


def axes_inches(ax) -> tuple[float, float]:
    """About how large ``ax`` will be drawn, before the layout has run."""
    width, height = ax.figure.get_size_inches()
    if content_places(ax.figure) == 1:
        return max(0.6, width - 0.75), max(0.6, height - 0.6)
    box = ax.get_position()
    return max(0.4, width * box.width * 0.9), max(0.4, height * box.height * 0.9)


# --------------------------------------------------------------------------
# distributions
# --------------------------------------------------------------------------


def render_ridgeline(ax, spec: dict) -> None:
    """Stacked density curves, one row per group, overlapping slightly.

    Each group's distribution is drawn as a filled Gaussian-KDE curve on its
    own baseline, with the rows spaced closer than the curves are tall so a
    tall neighbour rises into the row above. Every row shares one x-axis, so
    a shifted mode or a second bump is read off directly.

    Choose it over ``violin`` or ``box`` once there are more than about six
    groups. A violin grid spends the figure's WIDTH on one strip per group
    and runs out of it; a ridgeline spends the page's height, which is free,
    and stays readable at twenty rows. Choose ``violin``/``box`` instead when
    the groups are few and the quartiles are the finding, ``ecdf`` when the
    comparison is about tails or a threshold, and ``strip`` when n per group
    is small — a density curve drawn through eight points implies a
    smoothness the data does not support.

    Rows are normalised to their own peak, so they compare SHAPE rather than
    frequency. Put n in the group's label when it varies between groups. All
    rows share one colour, because each row is already named beside it;
    ``highlight`` keeps the rows it names blue and turns the others grey.

    Keys: ``series[].values``, ``series[].label``, ``overlap`` (0 = rows just
    touch, default 0.7), ``bandwidth`` (override Silverman's rule),
    ``medians`` (mark each row's median and print it at the right),
    ``highlight`` (a row's name, or a list of them).
    """
    data, labels = _grouped(spec)
    overlap = _scalar(spec.get("overlap", 0.7), "overlap")
    if not 0.0 <= overlap <= 3.0:
        raise SpecError(
            f"'overlap' is {overlap:g}; it must be between 0 and 3. Past that a "
            "curve reaches over three rows and hides the groups it is drawn on top of."
        )
    # Silverman's rule is asked even when 'bandwidth' overrides it: it refuses a
    # row of one repeated value, which any given width would draw as a hill.
    widths = [_bandwidth(values, f"series[{i}].values", None) for i, values in enumerate(data)]
    if spec.get("bandwidth") is not None:
        widths = [_bandwidth(data[0], "series[0].values", spec["bandwidth"])] * len(data)

    # One grid for every row: the whole point of a ridgeline is that the rows
    # share an x-axis, so each curve has to be evaluated on the same points.
    pad = _KDE_TAILS * max(widths)
    lowest = min(float(v.min()) for v in data)
    grid = np.linspace(
        # A length, a time or a count has no values below zero, and a smooth
        # tail reaching there claims some.
        max(lowest - pad, 0.0) if lowest >= 0 else lowest - pad,
        max(float(v.max()) for v in data) + pad,
        _KDE_GRID,
    )
    height = 1.0 + overlap  # peak height in row units
    colours = group_colours(spec, spec["series"])
    medians = [float(np.median(np.sort(values))) for values in data]
    show_medians = flag(spec, "medians")
    fmt = value_format_for(np.concatenate(data))

    for i, (values, width) in enumerate(zip(data, widths, strict=True)):
        # Row 0 sits at the TOP and every later row is drawn in front of it,
        # so a peak occludes the tail of the row above — the overlap reads as
        # depth rather than as two curves crossing.
        base = float(len(data) - 1 - i)
        curve = _kde(values, grid, width)
        curve = curve / curve.max() * height
        z = 2 + 2 * i
        ax.plot(
            [0, 1],
            [base, base],
            transform=ax.get_yaxis_transform(),
            color="#C4C8CC",
            linewidth=0.6,
            zorder=z,
        )
        # Only where there is something: a coloured line running along the
        # baseline to both edges says there is data where there is none.
        seen = np.flatnonzero(curve > 0.004 * height)
        part = slice(max(seen[0] - 1, 0), seen[-1] + 2)
        ax.fill_between(
            grid[part],
            base,
            base + curve[part],
            facecolor=tint(colours[i], 0.42),
            linewidth=0,
            zorder=z,
        )
        # A white rim first, so a peak standing in front of another row is
        # cut out of it instead of touching it.
        ax.plot(grid[part], base + curve[part], color="white", linewidth=3.0, zorder=z)
        ax.plot(grid[part], base + curve[part], color=colours[i], linewidth=1.2, zorder=z + 1)
        if show_medians:
            ax.vlines(
                medians[i],
                base,
                base + float(np.interp(medians[i], grid, curve)),
                color=CENTRE_INK,
                linewidth=1.1,
                zorder=z + 1,
            )
            ax.text(
                1.015,
                base,
                number(medians[i], fmt),
                transform=ax.get_yaxis_transform(),
                ha="left",
                va="center",
                fontsize=small_pt(),
            )
    if show_medians:
        ax.text(
            1.015,
            len(data) - 1 + 0.55,
            "median",
            transform=ax.get_yaxis_transform(),
            ha="left",
            va="center",
            fontsize=small_pt(),
            color=SOFT_INK,
        )

    ax.set_yticks(np.arange(len(data))[::-1], labels=labels)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_ylim(-0.2, len(data) - 1 + height + 0.1)
    ax.margins(x=0)
    # The rows ARE the y-axis, so a horizontal grid would draw a line through
    # every baseline. The comparison here runs along x instead.
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)


def render_strip(ax, spec: dict) -> None:
    """Every raw observation as a jittered point, one column per group.

    Points are spread evenly across the column in a random order, so equal
    values do not land on top of each other, and the group mean is a black
    rule through them with its value beside it. The order is seeded, so
    re-rendering a spec gives the same picture. All groups share one colour,
    since each is named under its column; ``highlight`` singles groups out.

    Choose it over ``box`` or ``violin`` whenever n per group is small — say
    under about thirty. A box plot of eight seeds draws quartiles estimated
    from two points each and a "distribution" the reader cannot audit; a
    strip shows the eight numbers, so a bimodal split or one dominant
    outlier is visible instead of being smoothed into a summary. Above about
    a hundred points per group the columns saturate into a solid bar and
    ``violin`` or ``ridgeline`` become the honest choice.

    n per group is not annotated: the column IS n, one mark per observation,
    which is the whole reason to reach for this over a box.

    Keys: ``series[].values``, ``series[].label``, ``jitter`` (half-width in
    column units, default 0.16), ``seed`` (jitter RNG, default 0), ``mean``
    (default true), ``highlight``, ``comparisons`` (brackets over tested pairs:
    ``{"a": ..., "b": ..., "label": "p = 0.003"}``), ``legend_loc`` (names the
    rule in a legend there instead of printing each mean).
    """
    data, labels = _grouped(spec)
    jitter = number_option(spec, "jitter", 0.16, minimum=0.0)
    if not 0.0 <= jitter < 0.5:
        raise SpecError(
            f"'jitter' is {jitter:g}; it must be at least 0 and under 0.5. At 0.5 the "
            "columns are half a slot wide and neighbouring groups overlap, so a point "
            "can no longer be attributed to the group it belongs to."
        )
    seed = int(number_option(spec, "seed", 0, integer=True))
    # Only ``seed < 0`` can still fire: ``number_option(..., integer=True)``
    # already refuses floats, bools and strings, but it ACCEPTS negatives and
    # returns a float, so the ``int()`` above is the real cast and the two
    # isinstance arms are unreachable. Do not delete the whole line as dead
    # code — that is the tempting reading and it is wrong: a negative seed
    # would then reach ``np.random.default_rng(-1)``, which raises a bare
    # ValueError("expected non-negative integer") instead of this SpecError
    # naming the key the caller actually wrote.
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise SpecError(f"'seed' must be a non-negative integer, got {seed!r}")
    # Seeded, not global: two renders of one spec must give the same figure,
    # and a jitter drawn from unseeded global state makes them differ.
    rng = np.random.default_rng(seed)
    show_mean = flag(spec, "mean", True)
    positions = np.arange(1, len(data) + 1, dtype=float)

    colours = group_colours(spec, spec["series"])
    keyed = legend_place(spec)

    for i, values in enumerate(data):
        # Evenly spaced places in a random order: uniform draws clump, and
        # eight points in two clumps look like a result.
        offsets = rng.permutation(np.linspace(-jitter, jitter, values.size + 2)[1:-1])
        ax.scatter(
            positions[i] + offsets,
            values,
            s=30,
            facecolor=to_rgba(colours[i], 0.62),
            # An opaque white rim survives the face alpha, so two coincident
            # observations still read as two points rather than one dark one.
            edgecolor="white",
            linewidths=0.5,
            zorder=3,
        )
        if show_mean:
            mean = float(np.sort(values).mean())
            ax.hlines(
                mean,
                positions[i] - 0.24,
                positions[i] + 0.24,
                color=CENTRE_INK,
                linewidth=1.8,
                zorder=4,
                label="Mean" if i == 0 else None,
            )
    if show_mean and keyed is None:
        means = [float(np.sort(values).mean()) for values in data]
        print_centres(ax, positions, means, "mean", rule=0.24, marks=max(jitter, 0.02))

    ax.set_xticks(positions, labels=labels)
    ax.tick_params(axis="x", length=0)
    ax.set_xlim(0.5, len(data) + 0.6)
    if show_mean and keyed is not None:
        # Headroom before the legend, for the same reason ``draw_legend`` buys
        # it: ``loc="best"`` only avoids the data when somewhere is free.
        low, high = ax.get_ylim()
        ax.set_ylim(low, low + (high - low) * 1.14)
        place_legend(ax, loc=keyed)


# --------------------------------------------------------------------------
# relationships
# --------------------------------------------------------------------------


def render_bubble(ax, spec: dict) -> None:
    """Scatter with a third variable encoded as marker AREA, plus a size key.

    Area is proportional to the value and anchored at zero — twice the value
    is twice the ink. The alternative, scaling the radius, is the standard
    way this chart lies: area grows as the square, so a 2x value draws 4x the
    marker and the reader, who judges area, reads a difference that is not
    there. The scale is shared across every series, so bubbles are comparable
    between them, and the size legend prints real values from the data.

    Choose it when a scatter is already the right figure and there is a third
    per-point quantity worth showing — cost against accuracy with model size
    on the marker, say. Prefer a colour scale (``hexbin``, ``contour``) when
    the third variable is the FINDING rather than context: area is read to
    perhaps 20% accuracy, so a bubble chart is a qualifier, not a
    measurement. Prefer a panel of two scatters when the size variable spans
    more than about two orders of magnitude — at 1% of the maximum a bubble
    is a dot, and honest as that is, nobody can read it.

    Keys: ``series[].x``, ``series[].values``, ``series[].sizes``,
    ``series[].categories`` (per-point annotations), ``size_label`` (the size
    legend's heading), ``max_area`` (points² for the largest bubble, default
    620), ``size_key`` (the grey circles that explain the areas; left out by
    itself where every point's label prints its size, and the row above the
    plot then says what area and number are; ``true`` or ``false`` decides it).
    ``size_legend_loc`` is refused: the size key never sits inside the axes,
    and neither does the colour key, which takes the strip under them
    (``legend_loc`` is refused too).
    """
    if "size_legend_loc" in spec:
        raise SpecError(
            "'size_legend_loc' is not a key any more: the size key sits in the strip under the "
            "axes (beside them in a panel), never inside the data region, where it covered "
            "points. Remove the key; if the point labels already print the sized value, set "
            '"size_key": false instead.'
        )
    if "legend_loc" in spec:
        raise SpecError(
            "'legend_loc' is refused on a bubble chart: bubbles span the plot, so an inside "
            "colour key covers data (run_jSassd-YWLVC's Figure 5 stretched its y-axis to make "
            "room for one). The colour key always takes the strip under the axes; remove the key."
        )
    series = _series(spec)
    max_area = _scalar(spec.get("max_area", 620), "max_area")
    if not 20.0 <= max_area <= 4000.0:
        raise SpecError(f"'max_area' is {max_area:g} points²; use something in 20..4000")

    parsed = []
    for i, entry in enumerate(series):
        x, y = _xy_of(entry, i)
        sizes = _numbers(entry.get("sizes"), f"series[{i}].sizes", expect=y.size)
        # Zero area is an invisible marker and a negative one is meaningless;
        # both would drop a point from a figure that still claims to show it.
        bad = [j for j, v in enumerate(sizes) if v <= 0]
        if bad:
            raise SpecError(
                f"series[{i}].sizes[{bad[0]}] is {sizes[bad[0]]:g}. Marker area encodes "
                "magnitude, so a value of zero or less has no bubble to draw and the "
                "point silently disappears. Shift the variable so it is positive, or "
                'plot it on an axis instead with "type": "scatter".'
            )
        parsed.append((x, y, sizes, entry))

    # One scale across every series. Normalising per series would draw two
    # different values at the same size, which is the whole failure this
    # chart type has to avoid.
    largest = max(float(sizes.max()) for _, _, sizes, _ in parsed)

    for i, (x, y, sizes, entry) in enumerate(parsed):
        colour = PALETTE[i % len(PALETTE)]
        areas = max_area * sizes / largest
        ax.scatter(
            x,
            y,
            s=areas,
            # A translucent face with an OPAQUE rim: passing ``alpha`` would
            # fade the rim too, and overlapping bubbles then merge into one
            # shape with no visible boundary.
            facecolor=to_rgba(colour, 0.38),
            edgecolor=colour,
            linewidths=1.0,
            zorder=3,
            label=literal(entry.get("label")) if entry.get("label") else None,
        )
        if entry.get("categories"):
            for xi, yi, area, name in zip(x, y, areas, _labels(entry, x.size), strict=True):
                # Inside the bubble when it is wide enough to hold the name,
                # otherwise just above it. Centred unconditionally, a name on a
                # small bubble covers the mark it identifies.
                diameter = float(np.sqrt(area))
                fits = diameter > 4.7 * len(name) + 4.0
                if fits:
                    # Centred INSIDE its own disc, which is where it belongs and
                    # where no nudge could improve it — so it is not registered.
                    ax.annotate(
                        name,
                        (xi, yi),
                        textcoords="offset points",
                        xytext=(0, 0),
                        ha="center",
                        va="center",
                        fontsize=small_pt(),
                        zorder=4,
                    )
                else:
                    # Too small to hold the name, so the name goes above the
                    # disc — and THAT is the one that lands on a neighbour.
                    # Registered so ``fit_point_labels`` can move it; that only
                    # became useful once the clearance test measured each marker
                    # against its own radius (a bubble field runs 4 px to 88 px,
                    # and one radius for the axes left no position measuring
                    # clean, so the nudger kept every first guess).
                    place_point_label(
                        ax,
                        name,
                        (xi, yi),
                        offset=(0, diameter / 2 + 2.5),
                        ha="center",
                        va="bottom",
                        fontsize=small_pt(),
                        zorder=4,
                    )

    # A disc is as wide as its value, and the axes fits itself to the CENTRES:
    # the largest bubble of the figure lost its top half to the frame.
    width_in, height_in = axes_inches(ax)
    radius_in = float(np.sqrt(max_area / np.pi)) / 72.0
    ax.margins(
        x=min(0.3, 0.03 + radius_in / width_in * 1.15),
        y=min(0.3, 0.04 + radius_in / height_in * 1.25),
    )

    # The colour key goes OUT of the axes whatever its length: inside, "best"
    # finds no free corner among bubbles that span the plot, and in
    # run_jSassd-YWLVC's Figure 5 a five-series key sat in the data region
    # with the y-axis stretched to make room for it. Out here it takes the
    # strip under the axes (the size key then stands beside them).
    wanted = spec.get("size_key")
    told = wanted is None and all(_sizes_are_printed(sizes, e) for _, _, sizes, e in parsed)
    what = literal(spec.get("size_label") or "size")
    if what[1:2].islower():
        what = what[0].lower() + what[1:]
    blank = Line2D([], [], linestyle="none")
    lone = content_places(ax.figure) == 1
    if lone or len(series) < 2:
        extra = (blank, f"area and number: {what}") if told else None
        _legend(ax, spec, series, outside=True, extra=extra)
    else:
        # Under a panel's cell the row stands below the x axis' name, and what
        # the sizes are goes on a line of its own: in the row it would be wider
        # than the cell.
        if told:
            ax.aii_note = f"area and number: {what}"
        lines = 2.6 + 1.3 * told
        drop = lines * 1.25 * float(rcParams["font.size"]) / 72 / axes_inches(ax)[1]
        place_legend(
            ax,
            loc="upper center",
            bbox_to_anchor=(0.5, -drop),
            ncols=min(len(series), 3),
            borderaxespad=0.0,
        )
    existing = ax.get_legend()
    if existing is None and ax.figure.legends:
        existing = ax.figure.legends[-1]
    if existing is not None:
        # One fixed swatch size for the colour key. Left alone it inherits a
        # size from the data, so the colour legend looks like part of the size
        # scale and reads as a value it does not have.
        for handle in existing.legend_handles:
            if hasattr(handle, "set_sizes"):
                handle.set_sizes([70])

    smallest = min(float(sizes.min()) for _, _, sizes, _ in parsed)
    # Round the midpoint to two significant figures — it is a scale marker,
    # not a measurement, and "154" reads as a data point while "150" reads as
    # a ruler. The endpoints stay exact: they ARE in the data.
    midpoint = float(f"{(largest + smallest) / 2.0:.2g}")
    keys = {largest, smallest}
    if smallest < midpoint < largest:
        keys.add(midpoint)
    keys = sorted(keys, reverse=True)
    handles = [
        Line2D(
            [],
            [],
            linestyle="none",
            marker="o",
            # ``scatter`` sizes markers by AREA in points² and ``Line2D`` by
            # diameter in points, so the square root is what makes the key
            # the same size as the bubbles it explains.
            markersize=np.sqrt(max_area * value / largest),
            # Grey: these circles stand for a size, and in blue they would
            # belong to the first series.
            markerfacecolor=tint(QUIET, 0.3),
            markeredgecolor=QUIET,
            markeredgewidth=1.0,
            label=f"{value:,.0f}" if value >= 1000 else f"{value:.3g}",
        )
        for value in keys
    ]
    if wanted is not False and not told:
        _size_key(ax, spec, handles, max_area=max_area)


def _sizes_are_printed(sizes: np.ndarray, entry: dict) -> bool:
    """Whether every point's name holds its own size, as "70B" does for 70."""
    names = entry.get("categories")
    if not isinstance(names, list) or len(names) != sizes.size:
        return False
    return all(
        any(
            np.isclose(float(n), size)
            for n in re.findall(r"\d+(?:\.\d+)?", str(name).replace(",", ""))
        )
        for name, size in zip(names, sizes, strict=True)
    )


#: Characters per line of a size-key title stacked BESIDE the axes. The key's
#: own column (a 25-point circle and a three-digit value) is about this wide,
#: so a longer title is what sets the width of the whole key.
_SIDE_KEY_TITLE_CHARS = 22


def _size_key(ax, spec: dict, handles: list, *, max_area: float) -> None:
    """Place ``bubble``'s size key where it costs the plot the least.

    One horizontal row in the strip under the axes, the way every other
    outside legend in the catalogue sits. The key used to stand to the right
    with its heading on one line, and the heading set its width: "Programs
    labelled that algorithm under the ban (of 50)" took 45% of a 6.5-inch
    figure and squeezed the plot into the left half, with the right half
    mostly empty. Below, the row spans the page and the axes keep it all.

    Beside the axes is the fallback when the strip is not free: a panel cell
    has no figure-level strip of its own, and a colour key past six series
    already sits there (two ``outside lower`` legends are laid over each other,
    not stacked). The heading is wrapped to the key's own column then, so the
    key stays narrow. Never inside the axes: run_jSassd-YWLVC's Figure 5 had
    its size key floating over the top-left of the data (Drejc: "size legend
    weirdly placed").
    """
    fig = ax.figure
    title = str(spec.get("size_label") or "Size")
    colour_key = ax.get_legend()
    if content_places(fig) == 1 and not fig.legends:
        # Wrap only what will not fit across the page — a one-line heading
        # costs the least height — at a conservative 0.55 em per character.
        title_pt = FontProperties(
            size=rcParams["legend.title_fontsize"] or rcParams["font.size"]
        ).get_size_in_points()
        budget = max(_SIDE_KEY_TITLE_CHARS, int(fig.get_figwidth() * 72 * 0.9 / (0.55 * title_pt)))
        entry_pt = FontProperties(size=rcParams["legend.fontsize"]).get_size_in_points()
        diameter_em = float(np.sqrt(max_area)) / entry_pt
        place_legend(
            fig,
            handles=handles,
            title=literal(textwrap.fill(title, budget, break_long_words=False)),
            loc="outside lower center",
            ncols=len(handles),
            # The handle box is sized in font units and the marker is not: a
            # 25-point circle in the default 1.4 x 0.7 em box spills over its
            # own value and up into the heading. Size the box to the circle.
            handlelength=diameter_em,
            handleheight=diameter_em,
            handletextpad=0.5,
            columnspacing=1.6,
        )
        return
    if colour_key is not None:
        # A second ``ax.legend`` call REPLACES the first, so re-parent the
        # colour key or the series names vanish the moment the size key is
        # drawn on the same axes.
        ax.add_artist(colour_key)
    place_legend(
        ax,
        handles=handles,
        title=literal(textwrap.fill(title, _SIDE_KEY_TITLE_CHARS, break_long_words=False)),
        # Beside the axes rather than in them: inside, a key whose largest
        # entry is a 25-point circle covers a corner of the data, and
        # constrained layout reserves real space for it out here.
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        labelspacing=max(1.0, float(np.sqrt(max_area)) / 16.0),
        handletextpad=1.1,
        borderpad=0.8,
        alignment="left",
    )


def render_hexbin(ax, spec: dict) -> None:
    """Hexagonal density bins with a labelled colourbar.

    Counts points into a hexagonal grid and colours each cell by how many
    landed in it. Hexagons rather than squares because each has six equidistant
    neighbours instead of four plus four diagonals, so a diagonal ridge in the
    data does not come out as a staircase.

    Choose it once a scatter has become a solid blob — past roughly two
    thousand points, overplotting hides the mode and the reader cannot tell a
    dense core from a saturated one. It also fixes the quieter failure of a
    big scatter: with alpha low enough to see structure, genuine outliers
    fade to invisible, while here a lone point is a cell of count 1 and
    stays on the map. Below that prefer ``scatter``, which keeps individual
    points identifiable, or ``contour`` when the field is sampled on a grid
    rather than observed.

    Light cells hold few points and dark cells many. ``trend`` draws the
    median of y along x as a black line, which is usually the sentence the
    figure is there to support.

    Keys: ``series[0].x``, ``series[0].values``, ``gridsize`` (cells across,
    default 40), ``cbar_label``, ``log_counts`` (log colour scale for a
    heavy-tailed density), ``mincnt`` (cells below this stay blank, default 1),
    ``trend`` (default false), ``cmap``.
    """
    series = _series(spec)
    if len(series) > 1:
        raise SpecError(
            f"'series' has {len(series)} entries but a hexbin can only show one. Two "
            "density maps drawn over each other are opaque — the top one hides the "
            'bottom one and neither count can be read. Use "type": "panel" with one '
            "hexbin per panel, sharing 'xlim' and 'ylim' so they compare."
        )
    x, y = _xy_of(series[0], 0)
    gridsize = _positive_int(spec, "gridsize", 40, maximum=_MAX_GRIDSIZE)
    mincnt = _positive_int(spec, "mincnt", 1, maximum=1_000_000)

    # Rows to match the columns, so the cells come out as regular hexagons;
    # left to itself hexbin assumes a square plot and flattens them.
    width_in, height_in = axes_inches(ax)
    rows = max(3, round(gridsize * height_in / (0.87 * width_in) / np.sqrt(3)))
    image = ax.hexbin(
        x,
        y,
        gridsize=(gridsize, rows),
        cmap=light_to_dark(spec),
        # Cells with nothing in them are left BLANK rather than painted at the
        # bottom of the colour map. Painted, an empty region is the same
        # colour as a genuine count of one and the plot claims coverage it
        # does not have.
        mincnt=mincnt,
        # A white hairline between cells; without it adjacent hexagons of
        # similar count merge into one blob and the binning is invisible.
        linewidths=0.3,
        edgecolors="white",
        # LogNorm rather than hexbin's ``bins="log"``: the colourbar then
        # carries real counts instead of log10 units nobody can convert back.
        norm=LogNorm() if spec.get("log_counts") else None,
    )
    if flag(spec, "trend"):
        _median_trend(ax, x, y)
    # Always labelled. An unlabelled colourbar is a legend with no key: the
    # reader can see that one region is darker without knowing by how much.
    bar = _slim_colourbar(ax, image, literal(spec.get("cbar_label") or "Count"))
    if spec.get("log_counts"):
        # 1, 10, 100 rather than powers of ten: these are counts of things.
        bar.ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        bar.ax.yaxis.set_minor_formatter(NullFormatter())
        bar.ax.tick_params(which="minor", length=0)
        low, high = image.norm.vmin, image.norm.vmax
        if high / low < 10:
            bar.set_ticks([low, high])
    ax.grid(visible=False)


def _slim_colourbar(ax, image, label: str):
    """A thin colour key without a frame: it explains the plot, it is not one."""
    bar = ax.figure.colorbar(image, ax=ax, fraction=0.04, pad=0.02, aspect=28)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=2.5)
    bar.set_label(label)
    return bar


#: Slices of x the trend line is computed in, and the fewest points a slice
#: may hold: a median of five points is noise drawn as a finding.
_TREND_SLICES = 12
_TREND_MIN_POINTS = 15


def _median_trend(ax, x: np.ndarray, y: np.ndarray) -> None:
    """The median of ``y`` in equally filled slices of ``x``, as a black line."""
    slices = min(_TREND_SLICES, x.size // _TREND_MIN_POINTS)
    if slices < 3:
        raise SpecError(
            f"'trend' needs at least {3 * _TREND_MIN_POINTS} points, got {x.size}: with fewer the "
            "line follows single points. Drop 'trend', or use 'scatter' with 'fit'."
        )
    edges = np.quantile(x, np.linspace(0, 1, slices + 1))
    slot = np.clip(np.searchsorted(edges, x, side="right") - 1, 0, slices - 1)
    filled = [k for k in range(slices) if np.any(slot == k)]
    line_x = [float(np.median(x[slot == k])) for k in filled]
    line_y = [float(np.median(y[slot == k])) for k in filled]
    halo = [withStroke(linewidth=3.6, foreground="white")]
    ax.plot(line_x, line_y, color=CENTRE_INK, linewidth=1.8, zorder=5, path_effects=halo)
    ax.annotate(
        "median",
        (line_x[-1], line_y[-1]),
        textcoords="offset points",
        xytext=(5, 0),
        va="center",
        fontsize=small_pt(),
        path_effects=[withStroke(linewidth=2.2, foreground="white")],
        zorder=6,
    )


def render_contour(ax, spec: dict) -> None:
    """Filled contours of a 2-D field, with a few levels labelled on the lines.

    Takes a ``z`` matrix sampled over the ``x`` and ``y`` axes and draws it as
    bands of constant value, with thin lines between the bands. Three or four
    of the lines carry their level, upright, where the line runs level; a
    colour bar beside them would say the same again, so there is one only
    where the lines are not labelled.

    Choose it for a loss surface or a hyperparameter landscape — anything
    evaluated on a grid, where the question is where the optimum sits and how
    sharp it is. A ``heatmap`` of the same matrix shows the values as cells and
    is better when the grid is coarse and each cell is a distinct experiment;
    contours are better when the grid is fine enough to interpolate and the
    shape of the surface — a long flat valley versus a narrow basin — is the
    finding. Use ``hexbin`` instead when the field is not sampled but
    observed, i.e. you have points rather than a matrix.

    Keys: ``x``, ``y``, ``z`` (rows indexed by ``y``, columns by ``x``),
    ``levels`` (a count, default 8, or an explicit increasing list),
    ``cbar_label`` (what z is), ``cmap``, ``labels`` (levels on the lines,
    the default; ``false`` draws a colour bar instead), ``mark`` ("min" or
    "max": a star on the best measured point, with its value and its two
    settings), ``logx``/``logy`` for a swept axis spanning decades.
    """
    x = _numbers(spec.get("x"), "x")
    y = _numbers(spec.get("y"), "y")
    raw = spec.get("z")
    if not isinstance(raw, list) or not raw or not all(isinstance(row, list) for row in raw):
        raise SpecError("'z' must be a non-empty list of equal-length rows")
    if len(raw) != y.size:
        raise SpecError(
            f"'z' has {len(raw)} rows but 'y' has {y.size} entries. Each row of z is "
            "one value of y, so they have to match — otherwise the field is drawn "
            "against coordinates it was not measured at."
        )
    field = np.vstack([_numbers(row, f"z[{r}]", expect=x.size) for r, row in enumerate(raw)])
    # contourf reads x and y as coordinates and does not check them. Handed a
    # descending or repeated axis it still draws something, with the cells
    # folded back over each other.
    for name, axis in (("x", x), ("y", y)):
        if axis.size < 2 or np.any(np.diff(axis) <= 0):
            raise SpecError(
                f"'{name}' must be at least two values in strictly increasing order — "
                "a contour grid has no meaning if its coordinates repeat or go backwards."
            )

    raw_levels = spec.get("levels", 8)
    if isinstance(raw_levels, list):
        levels = _numbers(raw_levels, "levels")
        if levels.size < 2 or np.any(np.diff(levels) <= 0):
            raise SpecError("'levels' must be at least two values in strictly increasing order")
        # contourf fills only BETWEEN the levels it is given (extend="neither"
        # by default), so everything outside them is left as bare page —
        # indistinguishable from no data. Levels of 2.6..3.2 over a field
        # running 2.3..4.6 blanked 70% of the plot area, the basin holding the
        # optimum included, under a colourbar that read 2.6..3.2.
        outside = int(((field < levels[0]) | (field > levels[-1])).sum())
        if outside:
            raise SpecError(
                f"'levels' runs {levels[0]:g}..{levels[-1]:g} but 'z' runs "
                f"{field.min():g}..{field.max():g}, so {outside} of {field.size} grid points "
                "fall outside them and would be left unfilled — bare page a reader cannot "
                "tell from missing data, under a colourbar stating a range the field does "
                "not have. Widen the levels to span z, or give a count instead of a list."
            )
    else:
        levels = _positive_int(spec, "levels", 8, maximum=_MAX_LEVELS)

    mark = spec.get("mark")
    if mark not in (None, "min", "max"):
        raise SpecError(f'\'mark\' must be "min" or "max" (which end is best), got {mark!r}')

    # The scales BEFORE anything is drawn: a label is turned to follow its
    # line as the line lies at that moment, and on an axis made logarithmic
    # afterwards the labels stood upside down beside their lines.
    logx, logy = flag(spec, "logx"), flag(spec, "logy")
    if logx:
        _require_positive(x, "x", "x")
        ax.set_xscale("log")
    if logy:
        _require_positive(y, "y", "y")
        ax.set_yscale("log")
    ax.set_xlim(float(x[0]), float(x[-1]))
    ax.set_ylim(float(y[0]), float(y[-1]))

    filled = ax.contourf(x, y, field, levels=levels, cmap=light_to_dark(spec))
    lines = ax.contour(x, y, field, levels=filled.levels, colors="white", linewidths=0.8)
    decimals = _decimals_of(filled.levels)

    best = None
    if mark:
        row, col = np.unravel_index(
            int(np.argmin(field) if mark == "min" else np.argmax(field)), field.shape
        )
        best = (float(x[col]), float(y[row]))
    what = literal(spec.get("cbar_label") or "Value")
    # A list of names in other types, so it has no shared yes/no gate.
    labelled = spec.get("labels")
    if labelled not in (None, True, False):
        raise SpecError(f"'labels' must be true or false on a contour, got {labelled!r}")
    if labelled is not False and _label_levels(
        ax, lines, filled, keep_clear_of=best, decimals=decimals, high_first=mark == "max"
    ):
        scale_note(
            ax,
            f"Numbers on the lines: {what[0].lower() if what[1:2].islower() else what[0]}{what[1:]}",
        )
    else:
        _slim_colourbar(ax, filled, what)
    if best is not None:
        _mark_best(ax, best, field, filled, word="lowest" if mark == "min" else "highest")
    if logx:
        fix_log_ticks(ax, "x")
    if logy:
        fix_log_ticks(ax, "y")
    ax.grid(visible=False)


def _decimals_of(levels) -> int:
    """The fewest decimals that still print every level as itself.

    Three significant figures wrote 0.80 on five different lines of a field
    that runs from 0.799 to 0.801.
    """
    values = np.asarray(levels, dtype=float)
    step = float(np.diff(values).min()) if values.size > 1 else 1.0
    for decimals in range(9):
        if np.all(np.abs(np.round(values, decimals) - values) < 0.02 * step):
            return decimals
    return 9


def _setting(value: float) -> str:
    """A setting in two figures: 0.00042, 30, or 3 × 10⁻⁵ where zeros would pile up."""
    if value and not 1e-4 <= abs(value) < 1e5:
        mantissa, exponent = f"{value:.1e}".split("e")
        return rf"${float(mantissa):g} \times 10^{{{int(exponent)}}}$"
    return number(float(f"{value:.2g}"), ".10g")


def _mark_best(ax, best: tuple[float, float], field: np.ndarray, filled, *, word: str) -> None:
    """A dark star on the best measured point, with its value and its settings."""
    value = float(field.min() if word == "lowest" else field.max())
    ground = filled.cmap(filled.norm(value))
    ax.scatter(
        *best,
        s=110,
        marker="*",
        color=CENTRE_INK,
        edgecolors="white",
        linewidths=0.8,
        zorder=6,
        clip_on=False,
    )
    across, up = _on_axes(ax, np.asarray([best]))[0]
    below = up > 0.3
    ax.annotate(
        f"{word}: {number(value, f'.{_decimals_of(filled.levels) + 1}f')}\n"
        f"at {_setting(best[0])} and {_setting(best[1])}",
        best,
        textcoords="offset points",
        xytext=(0, -7 if below else 7),
        ha="left" if across < 0.25 else "right" if across > 0.75 else "center",
        va="top" if below else "bottom",
        fontsize=small_pt(),
        color=_ink_on(ground),
        # The fill's own colour: it parts a white line behind the words.
        path_effects=[withStroke(linewidth=2.0, foreground=ground)],
        zorder=6,
    )


def _on_axes(ax, points: np.ndarray) -> np.ndarray:
    """Data points as shares of the plot's width and height, on any scale."""
    return ax.transAxes.inverted().transform(ax.transData.transform(points))


#: The most levels that are written on their lines.
_LABELLED_LEVELS = 4


def _label_levels(ax, lines, filled, *, keep_clear_of, decimals: int, high_first: bool) -> bool:
    """Write three or four levels upright on their lines; whether two found a place.

    Each stands where its line runs level, so the numbers need no turning and
    stack up the plot in order, away from the frame and from the star.
    """
    wide, tall = axes_inches(ax)
    star = None if keep_clear_of is None else _on_axes(ax, np.asarray([keep_clear_of]))[0]
    spots: list[tuple[float, np.ndarray, np.ndarray]] = []
    for level, segments in zip(lines.levels, lines.allsegs, strict=True):
        options = []
        for points in (np.asarray(s) for s in segments if len(s) >= 5):
            at = _on_axes(ax, points)
            run = (at[2:] - at[:-2]) * (wide, tall)
            steep = np.abs(np.arctan2(run[:, 1], np.abs(run[:, 0])))
            middle = at[1:-1]
            free = (np.abs(middle[:, 0] - 0.5) < 0.42) & (np.abs(middle[:, 1] - 0.5) < 0.43)
            if star is not None:
                off = (middle - star) * (wide, tall)
                free &= ~((np.abs(off[:, 0]) < 0.85) & (off[:, 1] < 0.22) & (off[:, 1] > -0.55))
                # Above the star when both sides of a ring are as good.
                steep = steep + 0.25 * (off[:, 1] < 0)
            if free.any():
                k = int(np.argmin(np.where(free, steep, np.inf)))
                options.append((float(steep[k]), middle[k], points[k + 1]))
        if options:
            _, place, point = min(options, key=lambda o: o[0])
            spots.append((float(level), place, point))
    if high_first:
        spots.reverse()
    spots = spots[:: max(1, -(-len(spots) // _LABELLED_LEVELS))]
    kept: list[tuple[float, np.ndarray, np.ndarray]] = []
    for spot in spots:
        gaps = [np.abs((spot[1] - other[1]) * (wide, tall)) for other in kept]
        if all(gap[0] > 0.45 or gap[1] > 0.2 for gap in gaps):
            kept.append(spot)
    if len(kept) < 2:
        return False
    texts = ax.clabel(
        lines,
        inline=True,
        inline_spacing=3,
        fontsize=rcParams["ytick.labelsize"],
        fmt=lambda value: number(value, f".{decimals}f"),
        manual=[tuple(point) for _, _, point in kept],
    )
    for text, (level, _, _) in zip(texts, kept, strict=True):
        turn = (text.get_rotation() + 180.0) % 360.0 - 180.0
        if abs(turn) < 20:
            text.set_rotation(0)
        text.set_color(_ink_on(filled.cmap(filled.norm(level))))
    return True


def render_corr(ax, spec: dict) -> None:
    """Correlation matrix on a diverging colour map centred at zero.

    Variable names run along both axes and the colour map is symmetric about
    zero on a fixed −1..1 range, so the midpoint of the scale is r = 0, one
    hue means positive and the other negative, and the same colour means the
    same correlation in every figure of the paper. A sequential map here —
    the matplotlib default — reads as "large" rather than "positive", which
    loses the sign of every cell, and a map auto-scaled to the data makes
    r = 0.15 look strong in one figure and weak in the next.

    Choose it as the survey step before a modelling claim: which of these
    measurements move together, across all pairs at once. Choose ``scatter``
    with ``fit`` when the claim is about ONE pair — a correlation coefficient
    hides the shape it came from, and Anscombe's quartet is four different
    scatters with the same r. Choose ``heatmap`` for any matrix that is not a
    correlation: an ablation grid, a confusion matrix, a cost table.

    The diagonal is left blank: every variable correlates perfectly with
    itself, and a staircase of 1.00 in the darkest colour was the loudest thing
    in the figure. With ``lower_only`` the row and the column that hold
    nothing but the diagonal go too.

    Blue is a positive correlation and amber a negative one. The numbers stand
    in the cells, so there is a colour bar only with ``annotate`` false.

    Keys: ``matrix`` (square), ``labels`` (variable names, used on both
    axes), ``lower_only`` (hide the redundant upper triangle), ``annotate``
    (default true), ``fmt`` (default ".2f"), ``cbar_label`` (what the numbers
    are, such as "Pearson r"), ``cmap`` (another map, centred on zero too).
    """
    raw = spec.get("matrix")
    if not isinstance(raw, list) or not raw or not all(isinstance(row, list) for row in raw):
        raise SpecError("'matrix' must be a non-empty list of equal-length rows")
    size = len(raw)
    matrix = np.vstack([_numbers(row, f"matrix[{r}]", expect=size) for r, row in enumerate(raw)])
    out_of_range = np.argwhere(np.abs(matrix) > 1.0)
    if out_of_range.size:
        r, c = (int(v) for v in out_of_range[0])
        # ``.12g``, not ``g``: six significant digits rounded 1.0000001 — a
        # value this check has just REFUSED — to "1", so the message read
        # "matrix[0][1] is 1, outside −1..1" and named a number that is inside
        # the range it quotes. The cell that is wrong then looks fine.
        raise SpecError(
            f"matrix[{r}][{c}] is {matrix[r, c]:.12g}, outside −1..1, so it is not a "
            'correlation. If this is a covariance or a delta matrix, use "type": '
            '"heatmap" with "diverging": true, which scales the colour map to the data.'
        )

    lower_only = flag(spec, "lower_only")
    if lower_only and not np.allclose(matrix, matrix.T, atol=1e-6):
        r, c = (int(v) for v in np.argwhere(~np.isclose(matrix, matrix.T, atol=1e-6))[0])
        raise SpecError(
            f"'lower_only' hides the upper triangle, but matrix[{r}][{c}] is "
            f"{matrix[r, c]:g} while matrix[{c}][{r}] is {matrix[c, r]:g} — the halves "
            "differ, so hiding one would drop numbers the reader has no way to know "
            "existed. Drop 'lower_only', or make the matrix symmetric."
        )
    # Only a diagonal of ones is empty of news. Any other value there is a
    # measurement (a test repeated on the same people, say) and is drawn.
    hide_diagonal = size > 1 and np.allclose(np.diag(matrix), 1.0, atol=1e-6)
    hidden = np.eye(size, dtype=bool) if hide_diagonal else np.zeros((size, size), dtype=bool)
    if lower_only:
        hidden |= np.triu(np.ones_like(hidden), k=1)
    shown = np.ma.masked_where(hidden, matrix)

    image = ax.imshow(shown, cmap=colour_map(spec, DIVERGING_CMAP), vmin=-1.0, vmax=1.0)
    what = literal(spec.get("cbar_label") or "Correlation (r)")
    printed = flag(spec, "annotate", True)
    if not printed:
        bar = _slim_colourbar(ax, image, what)
        bar.set_ticks([-1.0, -0.5, 0.0, 0.5, 1.0])

    names = _labels({"categories": spec.get("labels")}, size)
    first, last = (1, size - 1) if lower_only and hide_diagonal else (0, size)
    if printed and lower_only and size > 3:
        # The empty half has room for it, clear of every cell.
        ax.text(
            1.0,
            1.0,
            what,
            transform=ax.transAxes,
            ha="right",
            va="top",
            fontsize=rcParams["ytick.labelsize"],
            color=SOFT_INK,
        )
    elif printed:
        scale_note(ax, f"Numbers: {what}")
    across = _names_under(ax, names, last)
    ax.set_xticks(np.arange(last), labels=across or names[:last])
    ax.set_yticks(np.arange(first, size), labels=names[first:])
    ax.set_xlim(-0.5, last - 0.5)
    ax.set_ylim(size - 0.5, first - 0.5)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    if across is None:
        ax.tick_params(axis="x", labelrotation=35)
        for label in ax.get_xticklabels():
            label.set_ha("right")
            label.set_rotation_mode("anchor")
    ax.grid(visible=False)
    # White gaps between the cells, so two neighbours of nearly one colour
    # stay two cells.
    for edge in np.arange(-0.5, size, 1.0):
        ax.axhline(edge, color="white", linewidth=1.2, zorder=2)
        ax.axvline(edge, color="white", linewidth=1.2, zorder=2)

    if printed:
        fmt = number_format(spec, "fmt", ".2f")
        cells = [(r, c) for r in range(size) for c in range(size) if not hidden[r, c]]
        longest = max((number(matrix[r, c], fmt) for r, c in cells), key=len, default="")
        font_pt = _cell_font_pt(ax, (size - first, last), longest)
        for r, c in cells:
            ax.text(
                c,
                r,
                number(matrix[r, c], fmt),
                ha="center",
                va="center",
                fontsize=font_pt,
                # Asked of the colour map rather than of the value: on a
                # diverging map both ENDS are dark and the middle is pale,
                # so a rule based on the value alone is wrong at one end.
                color=_ink_for(image, matrix[r, c]),
                zorder=3,
            )


def _names_under(ax, names: list[str], columns: int) -> list[str] | None:
    """The column names in at most two lines each, or None where they must slant."""
    pt = float(rcParams["xtick.labelsize"])
    width, height = axes_inches(ax)
    beside = max(text_inches(ax, name, pt) for name in names)
    room = min((width + 0.6 - beside) / columns, height / columns) - 0.06
    if ax.get_aspect() == "auto":
        room = (width + 0.6 - beside) / columns - 0.06
    out = []
    for name in names[:columns]:
        wide = text_inches(ax, name, pt)
        if wide > room:
            name = textwrap.fill(name, max(1, int(len(name) * room / wide)), break_long_words=False)
            if name.count("\n") > 1 or text_inches(ax, name, pt) > room:
                return None
        out.append(name)
    return out


# --------------------------------------------------------------------------
# flows
# --------------------------------------------------------------------------


@dataclass
class _Node:
    """One bar of a flow diagram: a named quantity at one step."""

    name: str
    value: float
    column: int
    #: 0 on the main line, 1 leaving upwards, −1 leaving downwards.
    lane: int = 0
    #: Whether a name is written beside it; a hub is named by its heading.
    show: bool = True
    links_in: list = field(default_factory=list)
    links_out: list = field(default_factory=list)
    y: float = 0.0


@dataclass
class _Link:
    """One ribbon: the part of ``source`` that goes to ``target``."""

    source: _Node
    target: _Node
    value: float


def render_sankey(ax, spec: dict) -> None:
    """Flows between steps, drawn at widths proportional to their size.

    Choose it when the finding is where a total GOES — a token or dollar
    budget split across pipeline phases, a corpus shrinking through
    filtering stages, a cohort of tasks ending in success, timeout or refusal.
    A stacked ``bar`` shows the same split but not the routing, so it cannot
    say which part of stage one became which part of stage two. Prefer
    ``bar``/``area`` when there is only one split to show: a one-stage Sankey
    is a costly way to draw three numbers.

    Two ways to write it. ``stages`` is for a total that shrinks: each stage
    is a set of flows, positive into it and negative out of it, and stages
    chain by naming an earlier one and the pair of flow indices that join.
    What goes straight on is blue; what leaves upwards or downwards is grey.
    ``links`` is for groups that mix (which kind of task ended how): a list of
    from, to and value, where a name is written once and its steps follow. With
    ``highlight`` each blue band carries its share of the group it starts from.
    Bars of shares per group (``stacked_pct``) say that better unless both
    sides have several groups and the crossing itself is the finding.

    Every quantity is named beside its bar, so there is no legend. In must
    equal out wherever something passes through; an unbalanced diagram would
    draw widths that do not add up and still look convincing.

    Keys: ``stages[].flows`` (+ in, − out), ``stages[].labels`` (one per
    flow), ``stages[].orientations`` (0 straight, 1 up, −1 down),
    ``stages[].label`` (the stage's name, written above it),
    ``stages[].prior`` and ``stages[].connect`` ([flow of that prior stage,
    flow of this one]); or ``links[].from``, ``links[].to``,
    ``links[].value``; ``highlight`` (a quantity's name or a list: the
    ribbons touching it are blue, the rest grey), ``unit`` (written after the
    first quantities only when it is a word with a space before it, such as
    " million", and after every one when it is a sign, such as "%"), ``value_format`` (like "%.1f"; three figures by default), ``scale`` (drawn width per
    unit of flow; set it only to match two sankeys to each other), and
    ``trunklength`` (accepted for older specs; steps now share the width).
    """
    links = spec.get("links")
    stages = spec.get("stages")
    if links is not None and stages is not None:
        raise SpecError(
            "a sankey takes 'stages' (a total that shrinks) or 'links' (groups that mix), not both"
        )
    if links is None and (not isinstance(stages, list) or not stages):
        raise SpecError(
            "'stages' must be a non-empty list. Each stage is "
            '{"flows": [+in, -out, ...], "labels": [...], "orientations": [...]}. '
            'For flows between groups give \'links\' instead: [{"from": "A", "to": "B", '
            '"value": 3}, ...]'
        )

    # ``literal(None)`` is the string "None", so a null unit would print every
    # quantity as "120None" — a falsy unit is no unit, not the word.
    unit = literal(spec.get("unit") or "")
    plain = spec.get("value_format") is None
    value_format = "%g" if plain else spec["value_format"]
    if not isinstance(value_format, str):
        raise SpecError(f"'value_format' must be a format string, got {value_format!r}")
    try:
        value_format % 1.0
    except (TypeError, ValueError) as exc:
        raise SpecError(
            f"'value_format' {value_format!r} is not a number format — {exc}. Use "
            'something like "%g" or "%.1f".'
        ) from exc

    # Read here for the ignored-key report: names stand on the figure, so
    # there is no legend for ``legend_loc`` to move.
    legend_place(spec)
    _scalar(spec.get("trunklength", 1.2), "trunklength")
    if links is not None:
        nodes, headings = _nodes_from_links(links), {}
        total = sum(n.value for n in nodes if n.column == 0)
    else:
        nodes, headings, total = _nodes_from_stages(stages)
    natural = 1.0 / total
    scale = number_option(spec, "scale", natural, minimum=1e-12)
    picked = highlighted(spec, [n.name for n in nodes], "this flow chart")
    _draw_flows(
        ax,
        nodes,
        headings,
        share=scale * total,
        total=total,
        fixed_scale=scale != natural,
        picked=None if picked is None else {id(nodes[i]) for i in picked},
        amount=lambda value: _three_figures(value) if plain else literal(value_format % value),
        unit=unit,
        shares=links is not None,
    )


def _three_figures(value: float) -> str:
    """``1200`` as 1,200 and ``17.5659`` as 17.6: a flow is read off a width."""
    return f"{value:,.0f}" if value >= 100 else f"{value:.3g}"


def _nodes_from_stages(stages: list) -> tuple[list[_Node], dict[int, str], float]:
    """The bars and ribbons of a chain of stages, refusing one that cannot add up."""
    parsed = []
    for i, stage in enumerate(stages):
        if not isinstance(stage, dict):
            raise SpecError(f"stages[{i}] must be an object, got {type_name(stage)}")
        flows = _numbers(stage.get("flows"), f"stages[{i}].flows")
        if flows.size < 2:
            raise SpecError(f"stages[{i}].flows needs at least one input and one output")
        # In must equal out. Unbalanced, the widths on one side of the body do
        # not sum to the widths on the other and the diagram misstates the very
        # thing it exists to show.
        inflow = float(flows[flows > 0].sum())
        if inflow <= 0:
            raise SpecError(
                f"stages[{i}].flows has no positive value. Flows into a stage are "
                "positive and flows out are negative, so a stage with no input has "
                "nothing to route."
            )
        imbalance = float(flows.sum())
        if abs(imbalance) > _SANKEY_REL_TOL * inflow:
            raise SpecError(
                f"stages[{i}].flows sums to {imbalance:g}: {inflow:g} in against "
                f"{-float(flows[flows < 0].sum()):g} out. A Sankey's widths only add up "
                "when a stage conserves what enters it — add the missing flow (losses, "
                "rounding, an 'other' bucket) explicitly rather than leaving the "
                "difference implied."
            )
        # ``labels_for`` escapes as it goes; escaping again would print the
        # backslash it added.
        names = _labels({"categories": stage.get("labels")}, flows.size)

        # Read without a default: the two-arg ``dict.get`` does not type-check
        # here (no overload matches a list default against this mapping), and
        # the explicit None branch says the same thing more plainly.
        orientations = stage.get("orientations")
        if orientations is None:
            orientations = [0] * flows.size
        if not isinstance(orientations, list) or len(orientations) != flows.size:
            raise SpecError(
                f"stages[{i}].orientations must be a list of {flows.size} values, one "
                f"per flow, got {orientations!r}"
            )
        for j, orient in enumerate(orientations):
            if isinstance(orient, bool) or orient not in (-1, 0, 1):
                raise SpecError(
                    f"stages[{i}].orientations[{j}] is {orient!r}; it must be 0 "
                    "(straight through), 1 (up) or −1 (down)."
                )
        parsed.append((flows, names, list(orientations), stage))

    total = float(parsed[0][0][parsed[0][0] > 0].sum())
    tolerance = total * 1e-6

    joins: list[tuple[int, tuple[int, int]] | None] = [None] * len(parsed)
    for i, (flows, _names, _orientations, stage) in enumerate(parsed):
        # A flow far smaller than the total has a band thinner than a hairline,
        # so the figure would name a stream that nobody can see.
        tiny = [j for j, v in enumerate(flows) if abs(v) <= tolerance]
        if tiny:
            raise SpecError(
                f"stages[{i}].flows[{tiny[0]}] is {flows[tiny[0]]:g}, negligible against "
                f"the {total:g} flowing through the diagram. A band that small cannot be "
                "seen, so its label would point at nothing. "
                "Merge it into a neighbouring flow."
            )
        if i == 0:
            continue  # the first stage has nothing to join to
        connect = stage.get("connect")
        prior = stage.get("prior", i - 1)
        # Whatever survives the checks below is what gets drawn — re-reading
        # the spec at draw time is how a validated value and a used value come
        # to differ.
        if connect is None:
            raise SpecError(
                f"stages[{i}] needs 'connect': [flow of the prior stage, flow of this "
                "stage] — the pair of flows that are the same stream, so the band can "
                "carry its width across the join."
            )
        if (
            not isinstance(connect, list)
            or len(connect) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) for v in connect)
        ):
            raise SpecError(
                f"stages[{i}].connect must be two integer flow indices, got {connect!r}"
            )
        if not isinstance(prior, int) or isinstance(prior, bool) or not 0 <= prior < i:
            raise SpecError(
                f"stages[{i}].prior is {prior!r}; it must index a stage already drawn (0..{i - 1})"
            )
        out_index, in_index = connect
        if not 0 <= out_index < parsed[prior][0].size:
            raise SpecError(
                f"stages[{i}].connect[0] is {out_index}, but stages[{prior}] has "
                f"{parsed[prior][0].size} flows"
            )
        if not 0 <= in_index < flows.size:
            raise SpecError(
                f"stages[{i}].connect[1] is {in_index}, but this stage has {flows.size} flows"
            )
        joined = float(parsed[prior][0][out_index] + flows[in_index])
        if abs(joined) > tolerance:
            raise SpecError(
                f"stages[{i}] joins stages[{prior}] flow {out_index} "
                f"({parsed[prior][0][out_index]:g}) to its own flow {in_index} "
                f"({flows[in_index]:g}). The two are the same stream seen from either "
                "side, so they must be equal and opposite — as given, the band would "
                f"change width by {abs(joined):g} across the join."
            )
        joins[i] = (prior, (out_index, in_index))

    nodes: list[_Node] = []
    headings: dict[int, str] = {}
    drawn: list[list[_Node]] = []
    for i, (flows, names, orientations, stage) in enumerate(parsed):
        join = joins[i]
        carried = drawn[join[0]][join[1][0]] if join else None
        column = carried.column if carried else 0
        inputs = [k for k, v in enumerate(flows) if v > 0]
        # Several inputs merge before they split, so they meet in one bar;
        # with a single input that bar would only repeat it.
        hub = None
        if len(inputs) > 1:
            hub = _Node("", float(flows[inputs].sum()), column + 1, show=False)
            nodes.append(hub)
        here: list[_Node] = []
        for k, value in enumerate(flows):
            if join is not None and carried is not None and k == join[1][1]:
                # The joined pair is ONE quantity, named by the stage before.
                here.append(carried)
                continue
            after = 0 if value > 0 else (2 if hub else 1)
            node = _Node(
                names[k],
                abs(float(value)),
                column + after,
                lane=orientations[k],
                show=bool(names[k]),
            )
            nodes.append(node)
            here.append(node)
        drawn.append(here)
        for k in inputs:
            if hub is not None:
                _connect(here[k], hub, here[k].value)
        source = hub or here[inputs[0]]
        for k, value in enumerate(flows):
            if value < 0:
                _connect(source, here[k], abs(float(value)))
        if stage.get("label"):
            word = literal(stage["label"])
            headings[column] = f"{headings[column]} / {word}" if column in headings else word
    return nodes, headings, total


def _connect(source: _Node, target: _Node, value: float) -> None:
    """Add one ribbon to the two bars it joins."""
    link = _Link(source, target, value)
    source.links_out.append(link)
    target.links_in.append(link)


def _nodes_from_links(links) -> list[_Node]:
    """The bars and ribbons of a list of from/to/value flows, in columns by step."""
    if not isinstance(links, list) or not links:
        raise SpecError(
            '\'links\' must be a non-empty list like [{"from": "A", "to": "B", "value": 3}]'
        )
    by_name: dict[str, _Node] = {}
    pairs: set[tuple[str, str]] = set()
    for i, link in enumerate(links):
        if not isinstance(link, dict):
            raise SpecError(f"links[{i}] must be an object, got {type_name(link)}")
        ends = []
        for key in ("from", "to"):
            name = link.get(key)
            if not isinstance(name, str) or not name.strip():
                raise SpecError(f"links[{i}].{key} must be a name, got {name!r}")
            ends.append(literal(name))
        value = _scalar(link.get("value"), f"links[{i}].value")
        if value <= 0:
            raise SpecError(
                f"links[{i}].value is {value:g}; a flow has a width, so it must be above 0. "
                "Leave out a pair with nothing between them."
            )
        if (ends[0], ends[1]) in pairs:
            raise SpecError(
                f"links[{i}] repeats {ends[0]!r} to {ends[1]!r}; add the two values into one link"
            )
        pairs.add((ends[0], ends[1]))
        for name in ends:
            by_name.setdefault(name, _Node(name, 0.0, 0))
        _connect(by_name[ends[0]], by_name[ends[1]], value)

    nodes = list(by_name.values())
    # A bar stands one step right of the last thing that flows into it.
    for _ in nodes:
        moved = False
        for node in nodes:
            step = max((link.source.column + 1 for link in node.links_in), default=0)
            if step != node.column:
                node.column, moved = step, True
        if not moved:
            break
    else:
        raise SpecError(
            "'links' run in a circle, so there is no first step to draw at the left. Name the "
            'two visits apart, for example "Draft" and "Draft, second pass".'
        )
    for node in nodes:
        came = sum(link.value for link in node.links_in)
        went = sum(link.value for link in node.links_out)
        if came and went and abs(came - went) > _SANKEY_REL_TOL * came:
            raise SpecError(
                f"{node.name!r} takes in {came:g} and passes on {went:g}. What goes in must come "
                "out; add a link for the difference (lost, dropped, other)."
            )
        node.value = max(came, went)
    return nodes


#: A bar of the flow diagram, and the least space between two bars, in inches.
_BAR_IN = 0.09
_BAR_GAP_IN = 0.1


def _settle(wanted: list[float], apart: list[float]) -> list[float]:
    """Positions as near ``wanted`` as the distances ``apart`` allow, order kept.

    Neighbours that would collide form a block that moves as one (pooled
    adjacent violators), so a crowd spreads evenly instead of being pushed
    all in one direction.
    """
    ahead = np.concatenate([[0.0], np.cumsum(apart)]) if apart else np.zeros(1)
    blocks: list[list[float]] = []
    for want, before in zip(wanted, ahead, strict=True):
        blocks.append([want - float(before), 1.0])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            mean, weight = blocks.pop()
            blocks[-1][0] = (blocks[-1][0] * blocks[-1][1] + mean * weight) / (
                blocks[-1][1] + weight
            )
            blocks[-1][1] += weight
    flat = [mean for mean, weight in blocks for _ in range(int(weight))]
    return [value + float(before) for value, before in zip(flat, ahead, strict=True)]


def _draw_flows(
    ax,
    nodes: list[_Node],
    headings: dict[int, str],
    *,
    share,
    total,
    fixed_scale,
    picked,
    amount,
    unit: str,
    shares: bool,
) -> None:
    """Lay the bars out in columns and draw ribbons between them, in inches."""
    width, height = axes_inches(ax)
    if content_places(ax.figure) == 1:
        # No tick labels and no axis titles here, so the whole canvas is free.
        width, height = width + 0.6, height + 0.45
    pt = small_pt()
    line = pt * 1.25 / 72.0
    columns: dict[int, list[_Node]] = {}
    for node in nodes:
        columns.setdefault(node.column, []).append(node)
    last = max(columns)

    def words(node: _Node) -> str:
        """The quantity; a unit that is a word is said once, where the total enters."""
        if not unit[:1].isspace():
            return amount(node.value) + unit
        text = amount(node.value) + (unit if node.column == 0 else "")
        # On a line of its own where it would take the width the bands need.
        return text if text_inches(ax, text, pt) < 0.2 * width else "\n".join(text.split(" ", 1))

    # Names first, since they decide how much width is left for the ribbons.
    def folded(name: str, room_in: float) -> str:
        """``name`` over two lines when it is wider than the room it has."""
        if text_inches(ax, name, pt) <= room_in:
            return name
        return textwrap.fill(name, max(6, int(len(name) * 0.6)), break_long_words=False)

    named = {id(n): folded(n.name, 0.2 * width) for n in nodes}

    def side(column: list[_Node]) -> float:
        texts = [f"{named[id(n)]}\n{words(n)}" for n in column if n.show]
        return max((text_inches(ax, t, pt) for t in texts), default=0.0) + 0.1

    left, right = side(columns[0]), side(columns[last])
    step = max(0.45, (width - left - right - _BAR_IN) / max(last, 1))
    captions: dict[int, tuple[str, float]] = {}
    for node in nodes:
        name = named[id(node)]
        if node.column not in (0, last):
            name = folded(node.name, step - 0.2)
        text = f"{name}\n{words(node)}" if node.show else ""
        captions[id(node)] = (text, (text.count("\n") + 1) * line if text else 0.0)

    top = line * 1.5 if headings else 0.0
    room = height - top
    inch = 0.5 * room * share / total

    def spread(column: list[_Node]) -> list[float]:
        """The least distances between the centres of a column's bars."""
        return [
            max(
                (a.value + b.value) / 2 * inch + _BAR_GAP_IN,
                (captions[id(a)][1] + captions[id(b)][1]) / 2 + 0.04,
            )
            for a, b in itertools.pairwise(column)
        ]

    def extent(column: list[_Node]) -> float:
        ends = sum(max(n.value * inch, captions[id(n)][1]) / 2 for n in (column[0], column[-1]))
        return sum(spread(column)) + ends

    if not fixed_scale:
        inch = 0.72 * room / total
        while max(extent(c) for c in columns.values()) > 0.97 * room and inch * total > 0.15 * room:
            inch *= 0.94

    for index in range(last + 1):
        column = columns[index]
        for node in column:
            # Where its ribbons leave the bars before it. Upwards is positive.
            node.y = 0.0
            if node.links_in:
                node.y = sum(_source_y(k, inch) * k.value for k in node.links_in) / node.value
            if index:
                node.y += node.lane * (0.32 * room - 0.1 * room * (last > 3))
        if index:
            column.sort(key=lambda n: (-n.lane, -n.y))
        wanted = [-n.y for n in column]
        if index == 0:
            wanted = [0.0] * len(column)
        for node, y in zip(column, _settle(wanted, spread(column)), strict=True):
            node.y = -y
        # Ribbons leave in the order they arrive, so they cross only when
        # the groups themselves do.
    lows = [n.y - max(n.value * inch, captions[id(n)][1]) / 2 for n in nodes]
    highs = [n.y + max(n.value * inch, captions[id(n)][1]) / 2 for n in nodes]
    low, high = min(lows), max(highs)
    spare = max(0.0, room - (high - low)) / 2
    ax.set_xlim(0.0, max(width, left + right + _BAR_IN + step * last))
    ax.set_ylim(low - spare, high + spare + top)

    def at(node: _Node) -> float:
        return left + node.column * step

    def colour(link: _Link) -> str:
        if picked is not None:
            on = id(link.source) in picked or id(link.target) in picked
            return PALETTE[0] if on else QUIET
        return QUIET if link.target.lane or link.source.lane else PALETTE[0]

    # Quiet ribbons first, so the one that matters lies on top.
    ribbons = sorted(
        (link for n in nodes for link in n.links_out), key=lambda k: colour(k) != QUIET
    )
    for link in ribbons:
        x0, x1 = at(link.source) + _BAR_IN, at(link.target)
        y0, y1 = _source_y(link, inch), _target_y(link, inch)
        half, bend = link.value * inch / 2, (x1 - x0) * 0.5
        curve = [OutlinePath.CURVE4] * 3
        ax.add_patch(
            PathPatch(
                OutlinePath(
                    [
                        (x0, y0 + half),
                        (x0 + bend, y0 + half),
                        (x1 - bend, y1 + half),
                        (x1, y1 + half),
                        (x1, y1 - half),
                        (x1 - bend, y1 - half),
                        (x0 + bend, y0 - half),
                        (x0, y0 - half),
                        (x0, y0 + half),
                    ],
                    [OutlinePath.MOVETO, *curve, OutlinePath.LINETO, *curve, OutlinePath.CLOSEPOLY],
                ),
                facecolor=tint(colour(link), 0.34),
                edgecolor="white",
                linewidth=0.5,
                zorder=3 if colour(link) != QUIET else 2,
            )
        )
        if shares and picked is not None and colour(link) != QUIET:
            _print_share(ax, link, (x0, y0), (x1, y1), inch, amount, unit, last)
    for node in nodes:
        if picked is not None:
            strong = id(node) in picked
        else:
            strong = not node.lane
        tall = max(node.value * inch, 0.012)
        ax.add_patch(
            Rectangle(
                (at(node), node.y - tall / 2),
                _BAR_IN,
                tall,
                facecolor=PALETTE[0] if strong else "#7D858C",
                linewidth=0,
                zorder=4,
            )
        )
        if node.show:
            before = node.column == 0
            ax.text(
                at(node) - 0.06 if before else at(node) + _BAR_IN + 0.06,
                node.y,
                captions[id(node)][0],
                ha="right" if before else "left",
                va="center",
                fontsize=pt,
                linespacing=1.1,
                zorder=6,
            )
    for index, word in headings.items():
        ax.text(
            left + (index + 0.5) * step + _BAR_IN / 2,
            high + spare + top - 0.02,
            word,
            ha="center",
            va="top",
            fontsize=pt,
            color=SOFT_INK,
            style="italic",
            zorder=6,
        )
    # No axes: the positions are layout, not data, so ticks on them would
    # invite a reading that means nothing.
    ax.set_axis_off()


def _print_share(ax, link: _Link, start, end, inch: float, amount, unit: str, last: int) -> None:
    """On a picked band: the share of its source group that goes this way.

    The widths show it too, but nobody can read 63% against 36% off two
    bands of different groups. A band thinner than the type stays bare.
    """
    if len(link.source.links_out) < 2 or link.value * inch < 1.15 * small_pt() / 72:
        return
    part = f"{100 * link.value / link.source.value:.0f}%"
    # A unit of "%" would give a percentage of a percentage.
    whole = "" if unit.strip() == "%" else f" of {amount(link.source.value)}"
    # Names stand to the right of every bar but the first ones.
    if link.source.column == 0:
        (x, y), ha = (start[0] + 0.07, start[1]), "left"
    elif link.target.column == last:
        (x, y), ha = (end[0] - 0.07, end[1]), "right"
    else:
        return
    text = part + whole
    if text_inches(ax, text, small_pt()) > 0.3 * (end[0] - start[0]):
        text = part
    ax.text(x, y, text, ha=ha, va="center", fontsize=small_pt(), zorder=6)


def _stack_offset(link: _Link, stack: list[_Link], end, inch: float) -> float:
    """How far below its bar's top the middle of ``link`` sits."""
    above = 0.0
    for other in sorted(stack, key=lambda k: (-end(k).lane, -end(k).y)):
        if other is link:
            break
        above += other.value
    return (above + link.value / 2) * inch


def _source_y(link: _Link, inch: float) -> float:
    """The height at which ``link`` leaves its source bar."""
    node = link.source
    return (
        node.y
        + node.value * inch / 2
        - _stack_offset(link, node.links_out, lambda k: k.target, inch)
    )


def _target_y(link: _Link, inch: float) -> float:
    """The height at which ``link`` enters its target bar."""
    node = link.target
    return (
        node.y
        + node.value * inch / 2
        - _stack_offset(link, node.links_in, lambda k: k.source, inch)
    )


def render_timeline(ax, spec: dict) -> None:
    """Gantt-style horizontal spans, one row per task.

    Each task is a bar from its start to its end on a shared numeric axis,
    rows in the order given, top to bottom. Tasks sharing a ``group`` share a
    colour and the groups are named in a legend.

    Choose it for a schedule — the phases of an experiment, the stages of a
    run, what overlapped with what and what was blocking. The reading it
    supports and a bar chart of durations does not is CONCURRENCY: two bars
    at the same x-range ran together, a gap is idle time, and the critical
    path is the chain with no slack. Use ``barh`` instead when only the
    durations matter and nothing overlaps, and ``area`` when the question is
    how much of a resource was in use over time rather than which task held it.

    The axis is numeric — hours, days, steps from the start — so put the unit
    in ``xlabel``. Calendar dates are not parsed; convert them to an offset
    first, which is what makes the spans comparable anyway.

    Keys: ``tasks[].label``, ``tasks[].start``, ``tasks[].end``,
    ``tasks[].group``, ``marker`` (a reference line — a deadline, a release),
    ``marker_label``.
    """
    tasks = spec.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise SpecError(
            "'tasks' must be a non-empty list. Each task is "
            '{"label": "Pretraining", "start": 0, "end": 14}'
        )

    groups: list[str] = []
    for i, task in enumerate(tasks):
        if not isinstance(task, dict):
            raise SpecError(f"tasks[{i}] must be an object, got {type_name(task)}")
        group = task.get("group")
        if group is not None and not isinstance(group, str):
            raise SpecError(f"tasks[{i}].group must be a string, got {group!r}")
        if isinstance(group, str) and group not in groups:
            groups.append(group)

    seen_groups: set[str] = set()
    for i, task in enumerate(tasks):
        start, end = _numbers([task.get("start"), task.get("end")], f"tasks[{i}] span", expect=2)
        # A zero-width bar draws nothing at all, so the row keeps its label and
        # loses its data — the schedule then shows a task that never ran.
        if end <= start:
            raise SpecError(
                f"tasks[{i}] runs from {start:g} to {end:g}, so it has no duration to "
                "draw and the row would come out blank. 'end' must be after 'start'; "
                "give a milestone a short nominal duration instead."
            )
        group = task.get("group")
        colour = PALETTE[groups.index(group) % len(PALETTE)] if group else PALETTE[0]
        # Label the FIRST bar of each group only: one legend entry per group,
        # not one per row, which would just restate the y-axis.
        label = None
        if group and group not in seen_groups:
            seen_groups.add(group)
            label = literal(group)
        ax.barh(
            i,
            end - start,
            left=start,
            height=0.5,
            facecolor=tint(colour, 0.85),
            linewidth=0,
            label=label,
            zorder=3,
        )

    names = [literal(task.get("label") or str(i + 1)) for i, task in enumerate(tasks)]
    ax.set_yticks(np.arange(len(tasks)), labels=names)
    ax.set_ylim(len(tasks) - 0.5, -0.7)  # first task at the top, as a schedule reads
    ax.margins(x=0.02)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    # Time runs along x, so that is the axis a reader measures against.
    ax.grid(axis="x", visible=True)
    ax.grid(axis="y", visible=False)

    word = spec.get("marker_label")
    if spec.get("marker") is not None:
        at = _scalar(spec["marker"], "marker")
        ax.axvline(at, color=CENTRE_INK, linewidth=1.2, zorder=4)
        if word:
            # Named at the line itself, on the side that has room for it. The
            # row names take their share of the width before the bars do.
            low, high = ax.get_xlim()
            tick_pt = FontProperties(size=rcParams["ytick.labelsize"]).get_size_in_points()
            across = axes_inches(ax)[0] + 0.3 - max(text_inches(ax, n, tick_pt) for n in names)
            here = (at - low) / (high - low) * across
            text = literal(word)
            wide = text_inches(ax, text, small_pt()) + 0.05
            if wide > max(here, across - here):
                text = textwrap.fill(text, max(8, int(len(text) * 0.6)), break_long_words=False)
                wide = text_inches(ax, text, small_pt()) + 0.05
            to_right = wide < across - here
            titled = _title_above(ax)
            if titled:
                # A row of its own above the first task, beside the line.
                bottom, top = ax.get_ylim()
                share = (text.count("\n") + 1.2) * 1.2 * small_pt() / 72 / axes_inches(ax)[1]
                ax.set_ylim(bottom, bottom + (top - bottom) / (1.0 - min(0.3, share)))
            ax.annotate(
                text,
                (at, 1.0),
                xycoords=ax.get_xaxis_transform(),
                textcoords="offset points",
                xytext=((4 if to_right else -4) if titled else 0, 0 if titled else 3),
                ha="left" if to_right else "right",
                va="top" if titled else "bottom",
                fontsize=small_pt(),
            )

    if len(groups) > 2 and float(ax.figure.get_figwidth()) < 4.5 and legend_place(spec) is None:
        # One column holds no row of four names, and the bars fill the axes.
        handles, words = ax.get_legend_handles_labels()
        place_legend(ax.figure, handles, words, loc="outside lower center", ncols=2)
    else:
        _legend(ax, spec, [{"label": g} for g in groups], headroom=False)


DEFAULT_ASPECTS.update(
    {
        # A row a group, as a table would have.
        "ridgeline": lambda spec, width: (
            f"{width:g}:{max(2.2, 0.5 * len(spec.get('series') or []) + 1.1):.2f}"
        ),
        "bubble": lambda _spec, width: "8:5" if width > 4.5 else "1:1",
        "strip": upright_columns,
        "contour": lambda _spec, width: "8:5" if width > 4.5 else "5:4",
        "sankey": lambda _spec, width: "2:1" if width > 4.5 else "5:4",
    }
)

DIST_RENDERERS = {
    "ridgeline": render_ridgeline,
    "strip": render_strip,
    "bubble": render_bubble,
    "hexbin": render_hexbin,
    "contour": render_contour,
    "corr": render_corr,
    "sankey": render_sankey,
    "timeline": render_timeline,
}
