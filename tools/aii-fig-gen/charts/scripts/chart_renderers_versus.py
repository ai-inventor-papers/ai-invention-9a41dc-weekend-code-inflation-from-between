"""One thing against another: systems, people, groups, parts and targets.

Six comparisons that papers draw often and that the bar chart does badly:
several systems on many tasks, the same people twice, two groups back to back,
shares inside groups of different size, a share as counted squares, and a
result against the level it had to reach.

``chart_renderers_compare.py`` registers this table with its own.
"""

from __future__ import annotations

import matplotlib
import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SpecError,
    draw_legend,
    error_bars,
    flag,
    ink_on,
    labels_for,
    legend_place,
    number_format,
    numbers,
    readable_ink,
    series_marker,
    series_of,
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
    no_axis,
    padded_limits,
    quiet_rows,
    row_axes_width_in,
    series_colour,
    spread,
    text_width_in,
    value_pt,
    wrapped,
)
from chart_style import PALETTE, literal
from matplotlib.path import Path
from matplotlib.transforms import offset_copy

_FALL_INK = "#9A5B00"
_RISE, _FALL = PALETTE[2], PALETTE[1]


def _shown(value: float, fmt: str) -> str:
    """A number with a real minus sign, as on the axes."""
    return format(value, fmt).replace("-", "\N{MINUS SIGN}")


def _head_share(ax, heads: list[str], points: float) -> float:
    """The share of the axes' height that these headings need at its top.

    They stand INSIDE the axes: above them is the line where a title goes, and
    in a panel the two were printed over each other.
    """
    lines = 1 + max(head.count("\n") for head in heads)
    return min(0.4, (lines * points * 1.25 + 5.0) / 72.0 / (0.85 * axes_size_in(ax)[1]))


def _in_a_row(ax, parts: list[tuple[str, str]], x: float, down: float) -> None:
    """Short texts in their own colours as one centred line at the top of the plot."""
    widths = [72.0 * text_width_in(text, value_pt()) for text, _ in parts]
    gap = 0.9 * value_pt()
    at = -(sum(widths) + gap * (len(parts) - 1)) / 2
    for (text, colour), width in zip(parts, widths, strict=True):
        ax.annotate(
            text,
            (x, 1.0),
            xycoords=("data", "axes fraction"),
            xytext=(at, down),
            textcoords="offset points",
            ha="left",
            va="top",
            fontsize=value_pt(),
            color=readable_ink(colour),
            annotation_clip=False,
        )
        at += width + gap


def _pair(spec: dict, kind: str) -> tuple[dict, dict]:
    """The two series of a chart that compares exactly two, both named."""
    series = series_of(spec)
    if len(series) != 2:
        raise SpecError(f"a {kind} compares exactly two series, got {len(series)}")
    for i, s in enumerate(series):
        if not s.get("label"):
            raise SpecError(
                f"series[{i}] has no 'label'. A {kind} prints both names on the figure, "
                "because nothing else says which side is which."
            )
    return series[0], series[1]


def render_dot_rows(ax, spec: dict) -> None:
    """Several systems on each task, as coloured dots along one row per task.

    For the results table that has three to six methods and many benchmarks:
    each row shows who leads there and by how much, and the pale line behind
    the dots is the spread between the best and the worst.

    Choose it over grouped ``bar`` as soon as there are more than about four
    tasks: thirty bars are thirty lengths to compare, ten rows of dots are
    ten short distances. Choose ``dumbbell`` for exactly two systems, where
    the gap itself is printed, ``lollipop`` for one, and ``heatmap`` when
    there are more systems than colours a reader can keep apart.

    Spec: ``categories`` (the rows), two to six ``series`` (``label`` +
    ``values``, optional ``errors``); ``null`` leaves a dot out where a system
    was not run. Optional ``highlight`` (labels that keep their colour while
    the rest turn grey, told apart by shape), ``sort`` (``"desc"`` or
    ``"asc"``, by the highlighted or first series), ``error_label``.
    """
    series = series_of(spec)
    if not 2 <= len(series) <= 6:
        raise SpecError(
            f"'dot_rows' compares two to six systems, got {len(series)}. Use 'lollipop' "
            "for one, or 'heatmap' for more than colours can tell apart."
        )
    n = max(len(s.get("values") or []) for s in series)
    rows = labels_for(spec, n)
    values = np.full((len(series), n), np.nan)
    for i, s in enumerate(series):
        raw = s.get("values") or []
        if len(raw) != n:
            raise SpecError(
                f"series[{i}].values has {len(raw)} entries for {n} rows. Write null "
                "where a system was not run, so that the others keep their row."
            )
        run = [k for k, v in enumerate(raw) if v is not None]
        values[i, run] = numbers([raw[k] for k in run], f"series[{i}].values")
    empty = [rows[k] for k in np.where(np.isnan(values).all(axis=0))[0]]
    if empty:
        raise SpecError(f"no system has a value for {empty}, so the row would be blank")

    labels = [literal(s["label"]) if s.get("label") else "" for s in series]
    chosen = highlighted(spec, labels, "the series labels")
    lead = min(chosen) if chosen else 0
    sort = spec.get("sort", "none")
    if sort not in ("asc", "desc", "none"):
        raise SpecError(f'\'sort\' must be "asc", "desc" or "none", got {sort!r}')
    order = np.arange(n)
    if sort != "none":
        # A row the leading system was not run on goes to the bottom.
        key = values[lead] if sort == "asc" else -values[lead]
        order = np.argsort(np.where(np.isnan(key), np.inf, key), kind="stable")
    values, rows = values[:, order], [rows[k] for k in order]

    y = np.arange(n, dtype=float)
    # Coincident dots share an x and row; each series gets its own small lane
    # inside that row (fixed by index), so all shapes remain visible.
    lanes = np.linspace(-0.28, 0.28, len(series))
    row_lanes = np.zeros((len(series), n))
    for k in range(n):
        groups: dict[float, list[int]] = {}
        for i in range(len(series)):
            value = float(values[i, k])
            if np.isfinite(value):
                groups.setdefault(value, []).append(i)
        for members in groups.values():
            if len(members) > 1:
                for i in members:
                    row_lanes[i, k] = lanes[i]
    ax.hlines(
        y,
        np.nanmin(values, axis=0),
        np.nanmax(values, axis=0),
        color="#DDE1E5",
        lw=3.0,
        zorder=1,
    )
    low, high = float(np.nanmin(values)), float(np.nanmax(values))
    # Smaller dots in a column, where the same gap is half as many points wide.
    big, small = (46, 34) if axes_size_in(ax)[0] > 3.5 else (30, 20)
    for i, s in enumerate(series):
        front = chosen is None or i in chosen
        colour = series_colour(i, chosen)
        if s.get("errors") is not None:
            given = s["errors"]
            if not isinstance(given, list) or len(given) != n:
                raise SpecError(f"series[{i}].errors needs one entry for each of {n} rows")
            run = [k for k, v in enumerate(s["values"]) if v is not None]
            spans = np.zeros(n)
            spans[run] = error_bars([given[k] for k in run], f"series[{i}].errors")
            reach = spans[order]
            ax.errorbar(
                values[i],
                y + row_lanes[i],
                xerr=reach,
                fmt="none",
                ecolor=colour,
                elinewidth=1.0,
                zorder=2,
            )
            low = min(low, float(np.nanmin(values[i] - reach)))
            high = max(high, float(np.nanmax(values[i] + reach)))
        ax.scatter(
            values[i],
            y + row_lanes[i],
            s=big if front else small,
            color=colour,
            marker=series_marker(spec, s, i),
            edgecolors="white",
            linewidths=0.8,
            zorder=4 if front else 3,
            label=labels[i] or None,
        )
    ax.set_xlim(*padded_limits(low, high, row_axes_width_in(ax, rows), 0.12, 0.12))
    ax.set_yticks(y, labels=rows)
    ax.set_ylim(n - 0.5, -0.5)
    ax.grid(visible=True, axis="x")
    quiet_rows(ax)
    error_note(ax, spec)
    draw_legend(ax, spec, series, headroom=False, outside=True)


#: Past this many people a line each is a grey wall.
MAX_PAIRED = 150


def render_paired(ax, spec: dict) -> None:
    """The same people, runs or items measured twice: one thin line each, and the mean.

    For a before-and-after study or two conditions run on the same seeds.
    Every line is one participant, green where the value rose and amber where
    it fell; how many did either stands above in those colours. The thick dark
    line is the mean, with its value at both ends and its change in the middle.
    ``groups`` puts a control group beside the treated one, which is the
    comparison most such studies are about.

    Choose it over two bars with error bars, which hide whether everyone moved
    a little or a few moved a lot, and over ``slope`` when the lines are
    people without names. Choose ``raincloud`` when the two sets of values
    come from different people, since then no line joins them.

    Spec: exactly two ``series`` (``label`` + ``values``), the same person at
    the same position in both. Optional ``groups`` (one group name per
    person), ``fmt`` (default ``".1f"``).
    """
    first, second = _pair(spec, "paired chart")
    before = numbers(first.get("values"), "series[0].values")
    after = numbers(second.get("values"), "series[1].values", expect=before.size)
    if before.size < 4:
        raise SpecError(
            f"{before.size} pairs are too few for a mean. Use 'slope', which names every line."
        )
    if before.size > MAX_PAIRED:
        raise SpecError(
            f"{before.size} lines, and past {MAX_PAIRED} they merge into a grey wall. Draw the "
            "differences instead, as 'hist' or 'raincloud'."
        )
    fmt = fitting_format(spec, ".1f", np.concatenate([before, after]))
    change_fmt = fmt if fmt[:1] in "+- " else "+" + fmt
    raw = spec.get("groups")
    if raw is None:
        names, member = [""], np.zeros(before.size, dtype=int)
    else:
        if not isinstance(raw, list) or len(raw) != before.size:
            raise SpecError(f"'groups' needs one name for each of the {before.size} pairs")
        given = [literal(str(g)) for g in raw]
        names = list(dict.fromkeys(given))
        if len(names) > 4:
            raise SpecError(f"'groups' holds {len(names)} groups; four fit side by side")
        member = np.array([names.index(g) for g in given])

    # One unit of the x-axis in inches: the two names of a group stand one
    # apart, and the next group begins three quarters further on.
    unit = axes_size_in(ax)[0] / ((len(names) - 1) * 1.75 + 1.8)
    apart = (0.7 if len(names) > 1 else 0.9) * unit
    ends = [wrapped(literal(s["label"]), value_pt(), apart) for s in (first, second)]
    names = [wrapped(name, value_pt(), 1.6 * unit) for name in names]
    for g, name in enumerate(names):
        mine = member == g
        x0 = g * 1.75
        for b, a in zip(before[mine], after[mine], strict=True):
            ax.plot(
                [x0, x0 + 1],
                [b, a],
                color=_FALL if a < b else (_RISE if a > b else MUTED_LINE),
                linewidth=0.9,
                alpha=0.55,
                marker="o",
                markersize=2.6,
                zorder=2,
            )
        means = [float(before[mine].mean()), float(after[mine].mean())]
        ax.plot(
            [x0, x0 + 1],
            means,
            color=INK,
            linewidth=2.6,
            marker="o",
            markersize=6.0,
            markeredgecolor="white",
            zorder=4,
        )
        for at, mean, side in ((x0, means[0], "left"), (x0 + 1, means[1], "right")):
            beside(ax, _shown(mean, fmt), (at, mean), side, gap=6.0, zorder=5)
        change = _shown(means[1] - means[0], change_fmt)
        beside(
            ax,
            # The first thick line says what they all are.
            f"mean {change}" if g == 0 else change,
            (x0 + 0.5, sum(means) / 2),
            "above",
            gap=6.0,
            zorder=5,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.0, "alpha": 0.85},
        )
        if name:
            ax.annotate(
                name,
                (x0 + 0.5, 1.0),
                xycoords=("data", "axes fraction"),
                ha="center",
                va="top",
                fontsize=value_pt(),
                color=INK,
                linespacing=1.2,
                annotation_clip=False,
            )
        moved = (after - before)[mine]
        counts = [
            (f"{count} {word}", colour)
            for count, word, colour in (
                (int(np.sum(moved > 0)), "rose", _RISE),
                (int(np.sum(moved < 0)), "fell", _FALL),
                (int(np.sum(moved == 0)), "same", MUTED_LINE),
            )
            if count
        ]
        lines_down = name.count("\n") + 1 if name else 0
        _in_a_row(ax, counts, x0 + 0.5, -lines_down * 1.25 * value_pt())
        # Drawn as text: every group repeats the two names, and an axis may
        # carry each of its names only once.
        for x, end in zip((x0, x0 + 1), ends, strict=True):
            ax.annotate(
                end,
                (x, 0.0),
                xycoords=("data", "axes fraction"),
                xytext=(0.0, -4.0),
                textcoords="offset points",
                ha="center",
                va="top",
                fontsize=value_pt(),
                color=INK,
                annotation_clip=False,
            )
    first_mean = _shown(float(before[member == 0].mean()), fmt)
    left_of = max(0.4, (text_width_in(first_mean, value_pt()) + 0.16) / unit)
    ax.set_xlim(-left_of, (len(names) - 1) * 1.75 + 1.4)
    low, high = ax.get_ylim()
    heads = [f"{name}\ncounts" if name else "counts" for name in names]
    share = _head_share(ax, heads, value_pt())
    ax.set_ylim(low, high + (high - low) * share / (1.0 - share))
    category_axis(ax, "x")
    no_axis(ax, "x")
    lines = 1 + max(name.count("\n") for name in ends)
    ax.xaxis.labelpad = value_pt() * 1.2 * lines + 5.0
    ax.grid(visible=False)


def render_mirror(ax, spec: dict) -> None:
    """Two groups back to back, one row per level, their bars growing apart.

    For the shape of one distribution against another over the same ordered
    levels: ages of women and men, scores of humans and a model, failures of
    the old and the new version by cause. Equal groups look like a tree
    with equal sides, so a bulge on one side is seen at once.

    Choose it over grouped ``barh`` when the SHAPE down the rows is the
    finding, since each side is one silhouette. Choose ``dumbbell`` when the
    difference within a row is the finding, because two bars growing apart are
    hard to subtract.

    Spec: ``categories`` (top to bottom), ``row_title`` (what the rows are,
    with the unit: "Age (years)"; it stands above their names), exactly two
    ``series`` (``label`` + ``values``, none negative). Make the levels equally
    wide: rows of 10 and of 20 years draw a shape that is not in the data.
    Every value is printed at its bar's end in ``fmt`` (default ``"g"``), so
    there is no axis to read backwards.
    """
    left, right = _pair(spec, "mirror chart")
    a = numbers(left.get("values"), "series[0].values")
    b = numbers(right.get("values"), "series[1].values", expect=a.size)
    if np.any(a < 0) or np.any(b < 0):
        raise SpecError(
            "a mirror chart draws the first series to the left by itself, so give both as "
            "positive numbers. For real negative values use 'diverging'."
        )
    rows = labels_for(spec, a.size)
    row_title = spec.get("row_title")
    if not isinstance(row_title, str) or not row_title.strip():
        raise SpecError(
            "a mirror chart needs 'row_title', what its rows are, such as 'Age (years)': "
            f"without it nobody can tell what {rows[0]!r} measures"
        )
    y = np.arange(a.size, dtype=float)
    far_a, far_b = float(a.max()), float(b.max())
    if far_a + far_b <= 0:
        far_a = far_b = 1.0
    ax.barh(y, -a, 0.78, color=PALETTE[0], label=literal(left["label"]), zorder=2)
    ax.barh(y, b, 0.78, color=PALETTE[1], label=literal(right["label"]), zorder=2)
    fmt = number_format(spec, "fmt", "g")
    texts = [[_shown(float(v), fmt) for v in side] for side in (a, b)]
    for yi, va, vb, ta, tb in zip(y, a, b, *texts, strict=True):
        beside(ax, ta, (-va, yi), "left", gap=3.0)
        beside(ax, tb, (vb, yi), "right", gap=3.0)

    # Each side ends at its own longest bar, so the row names stand close to the
    # bars; both keep one scale. A side is never narrower than its heading.
    type_pt = matplotlib.rcParams["font.size"]
    axes_in = row_axes_width_in(ax, rows)
    heads = [wrapped(literal(s["label"]), type_pt, 0.42 * axes_in) for s in (left, right)]
    rooms = [max(text_width_in(t, value_pt()) for t in side) + 0.1 for side in texts]
    low, high = padded_limits(-far_a, far_b, axes_in, *rooms)
    need = [min(0.5, (text_width_in(head, type_pt) + 0.12) / axes_in) for head in heads]
    if -low < need[0] * (high - low):
        low = -high * need[0] / (1.0 - need[0])
    elif high < need[1] * (high - low):
        high = -low * need[1] / (1.0 - need[1])
    ax.set_xlim(low, high)
    ax.axvline(0.0, color="white", linewidth=1.6, zorder=3)

    tick_pt = matplotlib.rcParams["ytick.labelsize"]
    beside_rows = max(0.8, *(text_width_in(name, tick_pt) for name in rows))
    row_title = wrapped(literal(row_title), tick_pt, beside_rows)
    head_rows = _head_share(ax, [*heads, row_title], type_pt)
    head_rows = a.size * head_rows / (1.0 - head_rows)
    for text, at, coords, shift, ha, points in (
        (heads[0], 0.0, "data", -4.0, "right", type_pt),
        (heads[1], 0.0, "data", 4.0, "left", type_pt),
        (row_title, 0.0, "axes fraction", -4.0, "right", tick_pt),
    ):
        ax.annotate(
            text,
            (at, -0.5),
            xycoords=(coords, "data"),
            xytext=(shift, 3.0),
            textcoords="offset points",
            ha=ha,
            va="bottom",
            fontsize=points,
            color=SOFT_INK if text is row_title else INK,
            annotation_clip=False,
        )
    ax.set_yticks(y, labels=rows)
    ax.set_ylim(a.size - 0.5, -0.5 - head_rows)
    quiet_rows(ax)
    category_axis(ax, "y")
    if not spec.get("xlabel"):
        ax.set_xlabel("Count")


def render_marimekko(ax, spec: dict) -> None:
    """Shares inside each group, with every column as wide as its group is large.

    For how a whole divides twice: into groups of different size, and each of
    those into parts. The AREA of a tile is its share of everything, so a
    striking pattern in a tiny group looks as small as it is.

    Choose it over ``stacked_pct`` when the groups differ in size and that
    matters to the conclusion; with equal groups the two are the same figure
    and ``stacked_pct`` is easier to read. Choose ``treemap`` when the parts
    differ from group to group.

    Spec: ``categories`` (the columns), ``series`` (the parts, ``label`` +
    ``values``). A column's width is the sum of its values, or ``sizes`` (one
    number per column) when the values are already shares. Optional
    ``annotate`` prints each share.
    """
    series = series_of(spec)
    n = max(len(s.get("values") or []) for s in series)
    columns = labels_for(spec, n)
    parts = np.array(
        [numbers(s.get("values"), f"series[{i}].values", expect=n) for i, s in enumerate(series)]
    )
    if np.any(parts < 0):
        raise SpecError("a share cannot be negative; 'diverging' draws signed values")
    totals = parts.sum(axis=0)
    if np.any(totals <= 0):
        raise SpecError(f"columns {[columns[k] for k in np.where(totals <= 0)[0]]} sum to zero")
    sizes = totals if spec.get("sizes") is None else numbers(spec.get("sizes"), "'sizes'", expect=n)
    if np.any(sizes <= 0):
        raise SpecError("'sizes' must be above zero: a column of no width cannot be seen")
    widths = sizes / sizes.sum()
    if widths.min() < 0.03:
        thin = columns[int(widths.argmin())]
        raise SpecError(
            f"the column {thin!r} is {100 * widths.min():.1f}% of the whole, too thin to read. "
            "Join small groups into 'other', or use 'stacked_pct', whose columns are equal."
        )

    starts = np.concatenate([[0.0], np.cumsum(widths)[:-1]])
    middles = starts + widths / 2
    shares = 100.0 * parts / totals
    axes_w, axes_h = axes_size_in(ax)
    points = value_pt()
    names = [literal(s["label"]) if s.get("label") else "" for s in series]
    # The names beside the last column take their width from the columns; longer
    # ones go into a legend above, as ``label_line_ends`` decides.
    beside_in = max(text_width_in(name, points) for name in names)
    axes_w -= beside_in if beside_in <= 0.4 * axes_w else 0.0
    tall = max(6.0, 100.0 * points * 1.2 / 72.0 / axes_h)
    bottom = np.zeros(n)
    for i, s in enumerate(series):
        colour = PALETTE[i % len(PALETTE)]
        ax.bar(
            starts,
            shares[i],
            widths,
            bottom=bottom,
            align="edge",
            color=colour,
            edgecolor="white",
            linewidth=1.4,
            label=literal(s["label"]) if s.get("label") else None,
        )
        if flag(spec, "annotate"):
            for x, base, share, width in zip(middles, bottom, shares[i], widths, strict=True):
                text = f"{share:.0f}%"
                if share >= tall and text_width_in(text, points) < 0.7 * width * axes_w:
                    ax.text(
                        x,
                        base + share / 2,
                        text,
                        ha="center",
                        va="center",
                        fontsize=points,
                        color=ink_on(colour),
                    )
        bottom += shares[i]
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 100.0)
    tick_pt = matplotlib.rcParams["xtick.labelsize"]
    shown = [wrapped(c, tick_pt, 0.85 * w * axes_w) for c, w in zip(columns, widths, strict=True)]
    for name, text, width in zip(columns, shown, widths, strict=True):
        if text_width_in(text, tick_pt) > 1.6 * width * axes_w:
            raise SpecError(
                f"the name {name!r} does not fit under its column, which is "
                f"{100 * width:.0f}% of the width. Shorten it, or widen the figure "
                "with a bigger 'width_in'."
            )
    ax.set_xticks(
        middles,
        labels=[f"{c}\n{100 * w:.0f}%" for c, w in zip(shown, widths, strict=True)],
    )
    ax.tick_params(axis="x", length=0, pad=6.0)
    ax.set_ylabel(literal(spec.get("ylabel") or "Share within the group (%)"))
    ax.grid(visible=False)
    last = shares[:, -1]
    pinned = spec.get("xlim") is not None or spec.get("ylim") is not None
    direct = all(names) and not legend_place(spec) and not pinned
    if direct and label_line_ends(ax, names, 1.0, np.cumsum(last) - last / 2):
        return
    draw_legend(ax, spec, series, headroom=False, outside=True)


#: The largest square of a waffle, in inches: a hundred of them are seen at once.
_SQUARE_IN = 0.165


def _waffle_shape(width_in: float) -> tuple[int, int]:
    """Squares along and up a strip: long and low where the page is wide."""
    return (25, 4) if width_in > 3.2 else (20, 5)


def render_waffle(ax, spec: dict) -> None:
    """A share as squares out of a hundred, one strip for each group.

    For a talk, an introduction or readers outside the field: "38 of 100
    patients" can be counted, where a slice of a pie or 0.38 on an axis has
    to be converted. Several strips under each other compare the same split
    between groups.

    Choose it over ``pie``, whose angles nobody can compare, when there are
    two to five parts. Choose ``stacked_pct`` when tenths of a percent matter
    or there are more than about five groups.

    Spec: ``categories`` (the parts, two to five), one ``series`` per strip
    (``label`` + one value per part; counts or shares). Every part of a strip
    is printed over its own middle in percent. The last part is what is left
    over (failed, unknown, no answer) and is drawn in grey.
    """
    series = series_of(spec)
    n = max(len(s.get("values") or []) for s in series)
    parts = labels_for(spec, n)
    if not 2 <= n <= 5:
        raise SpecError(f"a waffle shows two to five parts, got {n}. Join the small ones.")
    if len(series) > 6:
        raise SpecError(f"{len(series)} strips are too many to count squares in: 'stacked_pct'")
    # A strip is several squares high, so a long name may take several lines.
    tick_pt = matplotlib.rcParams["ytick.labelsize"]
    names = [
        wrapped(
            literal(s["label"]) if s.get("label") else "",
            tick_pt,
            0.25 * axes_size_in(ax)[0],
        )
        for s in series
    ]
    room = row_axes_width_in(ax, names)
    long, high = _waffle_shape(room)
    square = min(_SQUARE_IN, room / long)
    # Room above a strip for one line of numbers, in squares.
    line = value_pt() * 1.3 / 72.0 / square
    pitch = high + line + 0.9
    fills = [*PALETTE[: n - 1], MUTED_FILL]
    inks = [readable_ink(fill) for fill in fills[:-1]] + [SOFT_INK]
    for r, s in enumerate(series):
        values = numbers(s.get("values"), f"series[{r}].values", expect=n)
        if np.any(values < 0) or values.sum() <= 0:
            raise SpecError(f"series[{r}].values must be positive amounts that make up a whole")
        shares = 100.0 * values / values.sum()
        # Whole squares that add up to exactly 100: the largest remainders
        # get the squares that rounding down left over.
        squares = np.floor(shares).astype(int)
        for k in np.argsort(squares - shares, kind="stable")[: 100 - squares.sum()]:
            squares[k] += 1
        lost = [parts[k] for k in range(n) if values[k] > 0 and squares[k] == 0]
        if lost:
            raise SpecError(
                f"{lost} is under half a percent and would get no square at all. Join it "
                "with another part, or name it in the caption."
            )
        column, up = np.divmod(np.arange(100), high)
        owner = np.repeat(np.arange(n), squares)
        base = r * pitch
        present = [k for k in range(n) if squares[k]]
        for k in present:
            mine = owner == k
            ax.bar(
                column[mine],
                0.86,
                0.86,
                bottom=base + up[mine],
                color=fills[k],
                label=parts[k] if r == 0 else None,
            )
        texts = [f"{shares[k]:.0f}%" for k in present]
        middles = np.array([column[owner == k].mean() for k in present])
        gap = max(text_width_in(t, value_pt()) for t in texts)
        gap = (gap + 0.1) / square
        for k, text, x in zip(present, texts, spread(middles, gap, 0.0, long - 1.0), strict=True):
            beside(ax, text, (x, base - 0.1), "above", gap=1.5, color=inks[k])
    ax.set_xlim(-0.6, long - 0.4)
    ax.set_ylim((len(series) - 1) * pitch + high + 0.1, -line - 0.5)
    ax.set_yticks([r * pitch + (high - 0.14) / 2 for r in range(len(series))], labels=names)
    ax.set_xticks([])
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(visible=False)
    ax.set_aspect("equal")
    draw_legend(ax, spec, [{"label": p} for p in parts], headroom=False, outside=True)


def _short(value: float) -> str:
    """A margin with its sign: one digit after the point below ten, none above."""
    text = f"{value:+.1f}" if abs(value) < 10 else f"{value:+.0f}"
    return text.removesuffix(".0").replace("-", "\N{MINUS SIGN}")


def render_bullet(ax, spec: dict) -> None:
    """Requirements checked one by one: how far each result is on the good side of its limit.

    For requirements, service levels, power analyses or claims: a bar to the
    right of the line is a requirement met (blue), a bar to the left is one
    missed (amber), whether the requirement was a floor or a ceiling. The
    result and its requirement are printed beside it, with a tick or a cross.

    Choose it over grouped ``bar`` of result and target, which gives the
    target the same ink as the result and lets "more" be good in one row and
    bad in the next. Choose ``dumbbell`` when the two values are equals, and
    ``diverging`` when there is no requirement, only a difference.

    Spec: ``categories``, exactly two ``series``: what was reached and what was
    required (``label`` + ``values``). ``at_most`` lists the rows where staying
    UNDER the requirement counts, such as a latency. Rows in different units
    need ``relative``, which measures each margin in percent of its own
    requirement. ``fmt`` (default ``"g"``) formats the printed pair, ``xlabel``
    replaces "Better than required". A margin too small to see is drawn 2.5 pt
    long, so its side still shows; its number is exact.
    """
    result, target = _pair(spec, "bullet chart")
    got = numbers(result.get("values"), "series[0].values")
    goal = numbers(target.get("values"), "series[1].values", expect=got.size)
    rows = labels_for(spec, got.size)
    raw = spec.get("at_most")
    wanted = [raw] if isinstance(raw, str) else (raw or [])
    if not isinstance(wanted, list) or not all(isinstance(w, str) for w in wanted):
        raise SpecError(f"'at_most' must list rows from 'categories', got {raw!r}")
    under = {literal(w) for w in wanted}
    if under - set(rows):
        raise SpecError(f"'at_most' names {sorted(under - set(rows))}, not in 'categories'")
    fmt = number_format(spec, "fmt", "g")
    relative = flag(spec, "relative")
    if relative and np.any(goal <= 0):
        raise SpecError(
            "'relative' measures in percent of the requirement, so every one must be above zero"
        )
    size = np.abs(goal[goal != 0])
    if not relative and size.size and size.max() > 50 * size.min():
        raise SpecError(
            "the requirements differ by more than a factor of 50, so the small rows would be "
            "invisible on one axis. Set 'relative': true to measure each in percent of its own."
        )
    margin = np.where([r in under for r in rows], goal - got, got - goal)
    if relative:
        margin = 100.0 * margin / goal
    met = margin >= 0
    margins = [
        _short(float(m)) if relative else _shown(float(m), fmt if fmt[:1] == "+" else "+" + fmt)
        for m in margin
    ]

    # The printed pairs stand in one column at the right; what is left is for the bars.
    axes_in = row_axes_width_in(ax, rows)
    points = value_pt()
    words = ("at least ", "at most ")
    pairs = _printed_pairs(got, goal, [r in under for r in rows], fmt, words)
    if max(text_width_in(p, points) for p in pairs) > 0.38 * axes_in:
        words = ("\N{GREATER-THAN OR EQUAL TO} ", "\N{LESS-THAN OR EQUAL TO} ")
        pairs = _printed_pairs(got, goal, [r in under for r in rows], fmt, words)
    mark_in = 1.4 * points / 72.0
    pair_in = max(text_width_in(p, points) for p in pairs)
    head = wrapped(
        f"{literal(result['label'])} ({literal(target['label'])})",
        points,
        pair_in + 0.1,
    )
    column_in = mark_in + max(pair_in, text_width_in(head, points))
    number_in = max(text_width_in(t, points) for t in margins) + 0.1
    sides = [
        max(
            number_in if np.any(margin * sign > 0) else 0.0,
            text_width_in(word, points) + 0.12,
        )
        for sign, word in ((-1, "missed"), (1, "met"))
    ]
    # The words and numbers may take more of a narrow column than of a page.
    room = [sides[0], sides[1] + column_in + 0.12]
    worst, best = min(0.0, float(margin.min())), max(0.0, float(margin.max()))
    per_in = data_range(worst, best) / max(0.2 * axes_in, axes_in - sum(room))
    low, high = worst - room[0] * per_in, best + room[1] * per_in
    least = 2.5 / 72.0 * (high - low) / axes_in
    drawn = np.where(margin == 0, 0.0, np.sign(margin) * np.maximum(np.abs(margin), least))
    y = np.arange(got.size, dtype=float)
    colours = [PALETTE[0] if ok else PALETTE[1] for ok in met]
    inks = [INK if ok else _FALL_INK for ok in met]
    ax.barh(y, drawn, 0.5, color=colours, zorder=2)
    ax.axvline(0.0, color=INK, linewidth=1.2, zorder=3)
    for yi, end, number, pair, ok, ink in zip(y, drawn, margins, pairs, met, inks, strict=True):
        beside(ax, number, (end, yi), "right" if ok else "left", color=ink)
        _mark(ax, yi, column_in - 0.4 * mark_in, ok=bool(ok))
        _in_column(ax, pair, yi, column_in - mark_in, ink, "center")
    top = -0.5
    _in_column(ax, head, top, column_in - mark_in, SOFT_INK, "bottom")
    for word, shift, ha, colour in (
        ("missed", -4.0, "right", _FALL_INK),
        ("met", 4.0, "left", PALETTE[0]),
    ):
        ax.annotate(
            word,
            (0.0, top),
            xytext=(shift, 1.0),
            textcoords="offset points",
            ha=ha,
            va="bottom",
            fontsize=points,
            color=colour,
            annotation_clip=False,
        )
    ax.set_xlim(low, high)
    ax.set_yticks(y, labels=rows)
    share = _head_share(ax, [head], points)
    ax.set_ylim(got.size - 0.5, top - got.size * share / (1.0 - share))
    ax.set_xlabel(
        literal(spec.get("xlabel") or "Better than required" + (" (%)" if relative else ""))
    )
    ax.grid(visible=False)
    quiet_rows(ax)
    category_axis(ax, "y")


def _printed_pairs(got, goal, under: list[bool], fmt: str, words: tuple[str, str]) -> list[str]:
    """``180 (at most 250)`` for every row."""
    return [
        f"{_shown(float(g), fmt)} ({words[u]}{_shown(float(t), fmt)})"
        for g, t, u in zip(got, goal, under, strict=True)
    ]


#: A tick and a cross as strokes: the text font has neither.
_TICK = Path([(-1.0, -0.1), (-0.3, -0.8), (1.0, 0.8)])
_CROSS = Path([(-0.8, -0.8), (0.8, 0.8), (-0.8, 0.8), (0.8, -0.8)], [1, 2, 1, 2])


def _mark(ax, y: float, from_right_in: float, *, ok: bool) -> None:
    """A tick or a cross this many inches from the right edge of the plot."""
    place = offset_copy(ax.get_yaxis_transform(), ax.figure, x=-from_right_in)
    ax.plot(
        [1.0],
        [y],
        transform=place,
        marker=_TICK if ok else _CROSS,
        markersize=0.72 * value_pt(),
        markerfacecolor="none",
        markeredgecolor=PALETTE[0] if ok else _FALL_INK,
        markeredgewidth=1.5,
        clip_on=False,
        zorder=5,
    )


def _in_column(ax, text: str, y: float, from_right_in: float, colour, va: str) -> None:
    """Text that starts this many inches from the right edge of the plot."""
    ax.annotate(
        text,
        (1.0, y),
        xycoords=("axes fraction", "data"),
        xytext=(-72.0 * from_right_in, 1.0 if va == "bottom" else 0.0),
        textcoords="offset points",
        ha="left",
        va=va,
        fontsize=value_pt(),
        color=colour,
        annotation_clip=False,
    )


def _waffle_canvas(spec: dict, width: float) -> str:
    """Squares stay square, so the height follows the strips."""
    strips = len(spec.get("series") or [1])
    named = any(isinstance(s, dict) and s.get("label") for s in spec.get("series") or [])
    room = width - (1.0 if named else 0.2)
    long, high = _waffle_shape(room)
    square = min(_SQUARE_IN, room / long)
    return f"{width:g}:{max(1.2, (square * (high + 0.9) + 0.18) * strips + 0.4):.2f}"


DEFAULT_ASPECTS.update(
    {
        "dot_rows": canvas_of_rows("categories", 0.29, 1.15),
        "paired": canvas("2:1", "5:4"),
        "mirror": canvas_of_rows("categories", 0.27, 0.95),
        "marimekko": canvas("2:1", "5:4"),
        "waffle": _waffle_canvas,
        "bullet": canvas_of_rows("categories", 0.34, 0.95),
    }
)

VERSUS_RENDERERS = {
    "dot_rows": render_dot_rows,
    "paired": render_paired,
    "mirror": render_mirror,
    "marimekko": render_marimekko,
    "waffle": render_waffle,
    "bullet": render_bullet,
}
