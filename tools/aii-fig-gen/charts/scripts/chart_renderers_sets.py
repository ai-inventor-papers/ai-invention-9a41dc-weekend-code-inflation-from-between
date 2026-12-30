"""Set overlap, hierarchy, parallel scaling and composite distributions.

Same contract as every other family: ``render_x(ax, spec) -> None``, drawing
onto an Axes the caller already owns. Nothing here builds a figure, saves a
file or touches ``plt`` global state. The two types that need more than one
panel — ``upset`` and ``speedup`` — derive their extra axes from the one they
were handed (``inset_axes``, ``twinx``), which is what lets ``panel`` compose
them like any other type.

These four answer questions the earlier families cannot:

* **Which items two or more sets have in common** — ``upset``. A Venn diagram
  stops being drawable to scale at three sets and stops being readable at
  four; an UpSet plot is the replacement that scales.
* **How a total divides into parts, and those parts into sub-parts** —
  ``treemap``. Area carries the value, so a hundred small parts still fit on
  a page that a bar chart would need to scroll.
* **Whether more workers actually bought more throughput** — ``speedup``,
  against the ideal linear reference every systems reviewer looks for first.
* **What a distribution looks like AND what its observations were** —
  ``raincloud``: half violin, box and the raw points, in one column per group.

Four defects specific to *these* types are worth naming, because each one
exits zero and produces a confident, plausible, wrong figure:

* an overlap figure whose intersections are INCLUSIVE while the reader
  assumes they partition the data, so the bars sum to far more than the
  union. The columns here are exclusive — each element is counted in exactly
  one — and the docstring says so;
* a treemap that reserves a header strip for each group's name, which takes
  that area out of the group's children: every child rectangle is then
  smaller than its value and the one honest property of the chart is gone;
* a speedup plot with no ideal reference line — 8x on 32 workers reads as a
  win until the diagonal is drawn next to it;
* a raincloud that lets its box draw fliers on top of the raw points, so the
  outliers — and only the outliers — appear twice and read as double.

Dependencies are matplotlib, numpy and the standard library. scipy is present
in a dev environment but is NOT a declared dependency of the pipeline image,
so the density estimate below is written out longhand rather than imported.
"""

from __future__ import annotations

import math
import textwrap

import matplotlib
import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SpecError,
    flag,
    ink_on,
    legend_place,
    number_format,
    number_option,
    readable_ink,
    series_marker,
    type_name,
)
from chart_common import (
    kde_bandwidth as _bandwidth,
)
from chart_common import (
    kernel_density as _kde,
)
from chart_common import (
    numbers as _numbers,
)
from chart_common import (
    scalar_number as _scalar,
)
from chart_common import (
    series_of as _series,
)
from chart_labels import (
    INK,
    SOFT_INK,
    axes_size_in,
    category_axis,
    highlighted,
    numeric_axis,
    spread,
    text_width_in,
    value_pt,
    wrapped,
)
from chart_renderers_dist import group_colours
from chart_style import (
    PALETTE,
    card_pt,
    content_places,
    literal,
    place_legend,
)
from matplotlib.colors import to_rgb, to_rgba
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch, Rectangle
from matplotlib.ticker import FuncFormatter, NullFormatter, PercentFormatter

# Past this many sets the matrix rows are thinner than their own labels and
# the number of possible intersections (2^n - 1) outruns the page.
_MAX_SETS = 12
# Past this many columns the bars are narrower than the dots beneath them.
_MAX_INTERSECTIONS = 40
# Past this many rectangles a treemap is a texture, not a figure: the median
# rectangle is too small to label and the reader is left with colour alone.
_MAX_LEAVES = 48
# Points along a raincloud's density curve. Enough that a mode is a curve
# rather than a polygon, few enough that the kernel sum stays cheap.
_KDE_GRID = 200
# Below this many observations a density curve and a quartile box both claim
# more than the data supports — ``strip`` shows the same numbers honestly.
_MIN_RAIN_SAMPLES = 5
# Ink for the parts of a chart that are structure rather than data.
_GUIDE_INK = "#777777"
_DOT_INK = "#333333"
_EMPTY_DOT_INK = "#DBDBDB"


# --------------------------------------------------------------------------
# shared helpers
# --------------------------------------------------------------------------


def _positive_int(spec: dict, key: str, default: int | None, *, maximum: int) -> int | None:
    """An integer spec key that becomes a count of things drawn."""
    value = spec.get(key, default)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SpecError(f"'{key}' must be a positive integer, got {value!r}")
    if value > maximum:
        raise SpecError(f"'{key}' of {value} is past what a figure can show (max {maximum})")
    return value


def _axes_inches(ax, spec: dict) -> tuple[float, float]:
    """Roughly how big this Axes will be, in inches, before layout runs.

    Needed because two charts here decide what FITS — a rectangle's label, a
    column of set names — and a fit test has to be in the same units as the
    thing being fitted. The figure's size is known exactly; the axes' share of
    it is not, because constrained layout only settles at draw time.

    ``get_position`` reports the pre-layout box, which the default subplot
    margins shrink to about 77% of its slot in each direction; constrained
    layout hands nearly all of that back to an axes carrying no ticks or
    labels. Normalising by those margins turns the pre-layout box into an
    estimate of the final one, and it stays proportionally right inside a
    ``panel``, where the slot is genuinely half the figure.

    The TITLE has to be subtracted here rather than left to layout, because
    the caller sets it AFTER the renderer returns — so no measurement taken
    inside a renderer can see it. In a full-page figure it costs one line out
    of four inches and hardly matters; in a panel cell it wraps to three lines
    and takes a third of the height, which is exactly where an unadjusted
    estimate was 54% too generous and pushed labels out of their rectangles.

    The 0.88 factors keep what is left on the LOW side deliberately. A label
    skipped because the estimate was pessimistic costs one label; a label
    drawn because it was optimistic costs the figure.
    """
    box = ax.get_position()
    fig_w, fig_h = ax.figure.get_size_inches()
    width = box.width / 0.775 * fig_w * 0.88
    height = box.height / 0.77 * fig_h * 0.88
    title = spec.get("title")
    lone = content_places(ax.figure) == 1
    if title and not (lone and not getattr(ax.figure, "aii_title_drawn", True)):
        # Measured at the size the title will actually be drawn at, then
        # divided by the width it has to wrap into. The 0.85 is the room a
        # panel label ``(b)`` takes out of that width, and the extra line is
        # slack: the caller wraps to a CHARACTER budget and then tightens it,
        # so a title that needs two lines by width routinely comes out as
        # three, and under-reserving is the direction that costs a figure.
        title_w, line_h = _text_inches(ax, literal(title), ax.title.get_fontsize())
        lines = max(1, math.ceil(title_w / max(width * 0.85, 0.1)))
        height -= (lines + 1) * line_h + 0.08
    return width, max(height, 0.5)


def _text_inches(ax, text: str, size_pt: float) -> tuple[float, float]:
    """Measured — not estimated — size of ``text`` at ``size_pt``, in inches.

    A characters-times-average-width estimate is wrong by 30% between "IIII"
    and "MMMM", which is the difference between a label that fits its
    rectangle and one that runs over the edge of it. Asking the renderer costs
    a text layout and is exact.

    Font metrics do not depend on where the axes ends up, so this is stable
    even though it runs before constrained layout has placed anything. The
    artist is removed again: it exists only to be measured.
    """
    artist = ax.text(0.0, 0.0, text, fontsize=size_pt)
    try:
        extent = artist.get_window_extent()
    finally:
        artist.remove()
    return extent.width / ax.figure.dpi, extent.height / ax.figure.dpi


def _grouped(spec: dict) -> tuple[list[np.ndarray], list[str]]:
    """Per-group samples and their labels, every value through the gate.

    An EMPTY group is rejected rather than skipped. Skipping renumbers every
    column after it, so the label "Ours" ends up over the samples belonging to
    the next group along and the figure is wrong in a way no reader can see.
    """
    series = _series(spec)
    data = []
    for i, entry in enumerate(series):
        # `_numbers` is the shared gate, and it refuses an empty list before
        # returning ("is an empty list, so there is nothing to draw"), so the
        # local size check that used to sit here could never fire. The reason
        # an empty group must be refused rather than skipped still stands and
        # is written in the docstring above; only the duplicate check is gone.
        values = _numbers(entry.get("values"), f"series[{i}].values")
        data.append(values)
    return data, [literal(s.get("label") or str(i + 1)) for i, s in enumerate(series)]


# --------------------------------------------------------------------------
# upset — set intersections
# --------------------------------------------------------------------------


def _membership(spec: dict) -> tuple[list[str], list[set]]:
    """Set names and their member ids, from ``sets``.

    Ids are compared for equality across sets, so they have to be things that
    compare cleanly: strings or integers. A float id would make ``17`` and
    ``17.0`` two different elements in two different sets and silently split
    an intersection in half.
    """
    raw = spec.get("sets")
    if not isinstance(raw, dict) or not raw:
        raise SpecError(
            "'sets' must be a non-empty object mapping each set name to its member "
            'ids, e.g. {"MMLU": ["q1", "q2"], "GSM8K": ["q2", "q7"]}. Give '
            "'intersections' + 'set_names' instead if you already have the counts."
        )
    names: list[str] = []
    for name in raw:
        # Validated rather than coerced: a set name is drawn as a row label
        # next to the dot matrix, and str() of some other object would put a
        # repr on the figure instead of failing.
        if not isinstance(name, str):
            raise SpecError(
                f"'sets' has the non-string key {name!r}. A set name is drawn as a row "
                "label beside the matrix, so it has to be text."
            )
        names.append(name)
    members: list[set] = []
    for name in names:
        ids = raw[name]
        if not isinstance(ids, list):
            raise SpecError(f"sets[{name!r}] must be a list of member ids, got {type_name(ids)}")
        if not ids:
            raise SpecError(
                f"sets[{name!r}] is empty. A set with no members draws a bar of zero and "
                "a row of blank dots, which reads as a set that was measured and found "
                "to overlap nothing — drop it from the spec instead."
            )
        seen: set = set()
        for j, member in enumerate(ids):
            if isinstance(member, bool) or not isinstance(member, str | int):
                raise SpecError(
                    f"sets[{name!r}][{j}] is {member!r} — a member id must be a string or "
                    "an integer. Ids are matched across sets by equality, so anything "
                    "else either fails to match or matches by accident."
                )
            if member in seen:
                raise SpecError(
                    f"sets[{name!r}][{j}] repeats the id {member!r}. Membership is a set, "
                    "so the repeat cannot mean two elements — either the id is wrong or "
                    "the list is a multiset this chart cannot represent."
                )
            seen.add(member)
        members.append(seen)
    return names, members


def _explicit_combinations(spec: dict) -> tuple[list[str], dict[tuple[int, ...], int]]:
    """Set names and combination sizes, from ``intersections`` + ``set_names``."""
    names = spec.get("set_names")
    if not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names):
        raise SpecError(
            "'set_names' must be a non-empty list of set names when 'intersections' is "
            "given — it is the list every intersection is checked against, so that a "
            "typo in a name cannot quietly become a set of its own."
        )
    duplicates = {n for n in names if names.count(n) > 1}
    if duplicates:
        raise SpecError(f"'set_names' repeats {sorted(duplicates)} — each set appears once")
    index = {name: i for i, name in enumerate(names)}

    entries = spec.get("intersections")
    if not isinstance(entries, list) or not entries:
        raise SpecError(
            "'intersections' must be a non-empty list of "
            '{"sets": ["MMLU", "GSM8K"], "size": 240} entries'
        )
    counts: dict[tuple[int, ...], int] = {}
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise SpecError(f"intersections[{i}] must be an object, got {type_name(entry)}")
        combo = entry.get("sets")
        if not isinstance(combo, list) or not combo:
            raise SpecError(
                f"intersections[{i}].sets must be a non-empty list of set names — a "
                "column of the matrix is the elements in exactly those sets."
            )
        indices: list[int] = []
        for j, name in enumerate(combo):
            if name not in index:
                raise SpecError(
                    f"intersections[{i}].sets[{j}] names {name!r}, which is not one of "
                    f"'set_names' ({', '.join(names)}). A column can only mark sets the "
                    "matrix has a row for, so this one would be drawn against the wrong "
                    "sets or dropped."
                )
            if index[name] in indices:
                raise SpecError(
                    f"intersections[{i}].sets[{j}] repeats {name!r} — an element is "
                    "either in a set or not, so naming it twice cannot mean anything."
                )
            indices.append(index[name])
        key = tuple(sorted(indices))
        if key in counts:
            raise SpecError(
                f"intersections[{i}] repeats the combination "
                f"{{{', '.join(names[k] for k in key)}}}, which already has a size. Two "
                "sizes for one column cannot both be drawn — add them up in the spec."
            )
        size = _scalar(entry.get("size"), f"intersections[{i}].size")
        if size <= 0 or size != int(size):
            raise SpecError(
                f"intersections[{i}].size is {size:g}; it must be a whole number above "
                "zero. A size of zero has no bar to draw but still takes a column, and "
                "the combination simply does not occur — leave it out."
            )
        counts[key] = int(size)
    return names, counts


def _upset_data(spec: dict) -> tuple[list[str], dict[tuple[int, ...], int], list[int]]:
    """Set names, EXCLUSIVE combination sizes, and per-set totals.

    Exclusive is the definition the reader is entitled to assume from a chart
    whose bars sit side by side: every element is counted in exactly one
    column, the one naming precisely the sets it belongs to, so the columns
    partition the union and their heights add up to it. The inclusive reading
    — "at least these sets" — double-counts every element in three sets or
    more, and produces bars that sum to well over the data.
    """
    has_sets, has_explicit = (
        spec.get("sets") is not None,
        spec.get("intersections") is not None,
    )
    if has_sets and has_explicit:
        raise SpecError(
            "'sets' and 'intersections' are both given, and they are two different "
            "sources of truth for the same bars — the members would be counted and the "
            "stated sizes ignored, or the reverse. Keep whichever one is the data."
        )
    if not has_sets and not has_explicit:
        raise SpecError(
            "an UpSet plot needs either 'sets' (name -> member ids, intersections are "
            "computed) or 'intersections' + 'set_names' (the counts, already computed)"
        )

    if has_sets:
        names, members = _membership(spec)
        counts: dict[tuple[int, ...], int] = {}
        for element in set().union(*members):
            key = tuple(i for i, group in enumerate(members) if element in group)
            counts[key] = counts.get(key, 0) + 1
        totals = [len(group) for group in members]
    else:
        names, counts = _explicit_combinations(spec)
        totals = [sum(size for key, size in counts.items() if i in key) for i in range(len(names))]
        for i, total in enumerate(totals):
            if total == 0:
                raise SpecError(
                    f"set_names[{i}] {names[i]!r} appears in no intersection, so its row "
                    "would be a blank line and its size bar zero. Add the intersection "
                    "it belongs to, or drop the set."
                )

    if len(names) < 2:
        raise SpecError(
            f"'{'sets' if has_sets else 'set_names'}' has {len(names)} set. An "
            "intersection plot compares the overlap BETWEEN sets, so one set has "
            'nothing to show — use "type": "bar" for a single set\'s size.'
        )
    if len(names) > _MAX_SETS:
        raise SpecError(
            f"{len(names)} sets is past what the matrix can show legibly (max "
            f"{_MAX_SETS}): the rows become thinner than their own names. Group the "
            "smaller sets together, or split the figure."
        )
    return names, counts, totals


def _upset_columns(
    spec: dict, counts: dict[tuple[int, ...], int]
) -> tuple[list[tuple[tuple[int, ...], int]], str]:
    """The columns to draw, in order, plus a note saying what was left out.

    Anything hidden is stated ON the figure. A truncated UpSet is a normal,
    honest chart — the tail of one-element intersections is genuinely not
    worth forty columns — but only while the reader can see that the columns
    shown are not all of them.
    """
    order = spec.get("sort", "size")
    if order not in ("size", "degree"):
        raise SpecError(
            f"'sort' is {order!r} — use \"size\" (largest intersection first) or "
            '"degree" (fewest sets first, largest first within each degree)'
        )
    items = list(counts.items())
    if order == "size":
        items.sort(key=lambda kv: (-kv[1], len(kv[0]), kv[0]))
    else:
        items.sort(key=lambda kv: (len(kv[0]), -kv[1], kv[0]))

    notes = []
    total_columns = len(items)
    floor = _scalar(spec["min_size"], "min_size") if spec.get("min_size") is not None else None
    if floor is not None:
        kept = [kv for kv in items if kv[1] >= floor]
        if len(kept) < len(items):
            notes.append(f"{len(items) - len(kept)} below {floor:g} not shown")
        items = kept
    limit = _positive_int(spec, "max_intersections", None, maximum=_MAX_INTERSECTIONS)
    if limit is not None and len(items) > limit:
        items = items[:limit]

    if not items:
        raise SpecError(
            "no intersection survives 'min_size' — every column would be hidden and the "
            "figure would be an empty grid. Lower the threshold."
        )
    if len(items) > _MAX_INTERSECTIONS:
        raise SpecError(
            f"{len(items)} intersections is past what one row of bars can show (max "
            f"{_MAX_INTERSECTIONS}). Set 'max_intersections' to keep the largest, or "
            "'min_size' to drop the tail — either way the figure will say so."
        )
    if len(items) < total_columns:
        notes.insert(0, f"{len(items)} of {total_columns} intersections shown")
    return items, "; ".join(notes)


def render_upset(ax, spec: dict) -> None:
    """Set intersections as sorted bars over a dot matrix of memberships.

    Every column is one EXCLUSIVE intersection: the elements in exactly the
    sets its filled dots name and in none of the others. The bars above give
    each intersection's size, sorted largest first; the bars at the left give
    each set's own total. Because the columns partition the union, their
    heights add up to it — a bar chart of overlaps that double-counted would
    not.

    Choose it whenever more than two sets have to be compared for overlap:
    which benchmarks a model gets right, which items three annotators agreed
    on, how much two training corpora share. A Venn diagram is the reflex here
    and it fails at exactly this point — three circles cannot be drawn with
    regions in proportion, four need shapes that stop reading as sets, and
    beyond that the figure is decorative. Choose ``bar`` instead when only the
    per-set sizes matter and the overlap does not; choose ``heatmap`` when the
    question is genuinely pairwise (an overlap matrix), since that shows every
    pair at once but cannot express "in A and B but not C", which is the whole
    reason to reach for this chart.

    With ``sets`` the intersections are COMPUTED from the members, so they
    cannot disagree with the data. With ``intersections`` they are taken as
    given, and every named set is checked against ``set_names``.

    Keys: ``sets`` (name -> member ids) OR ``intersections``
    (``[{"sets": [...], "size": n}]``) + ``set_names``; ``sort`` ("size" or
    "degree"); ``min_size`` and ``max_intersections`` to trim the tail (what
    is hidden is noted on the figure); ``ylabel`` (default "Intersection
    size"; better what is counted, "Bugs found by exactly these checks");
    ``size_label`` (default "Set size"; "All bugs found"); ``annotate`` (counts above
    the bars, default true; the axis they replace is then left out);
    ``highlight``, one set or a list of sets: the column holding exactly those
    is picked out. Give ``aspect`` a taller ratio past about six sets, e.g.
    "16:11".
    """
    names, counts, totals = _upset_data(spec)
    columns, note = _upset_columns(spec, counts)
    n_sets, n_cols = len(names), len(columns)
    picked = highlighted(spec, [literal(name) for name in names], "the sets")
    chosen = tuple(sorted(picked)) if picked else None
    if chosen and chosen not in [combo for combo, _ in columns]:
        raise SpecError(
            "'highlight' picks out the column that holds exactly these sets, and no drawn "
            f"column does: {', '.join(names[i] for i in chosen)}. Name another combination, "
            "or raise 'max_intersections'."
        )
    sizes = np.asarray([size for _, size in columns], dtype=float)
    axes_w, axes_h = _axes_inches(ax, spec)

    # The name column is measured, not guessed: it sits between the set-size
    # bars and the matrix, and a name wider than the gap runs over the dots.
    name_pt = card_pt(ax, 9.5)
    count_pt, size_pt, note_pt = (card_pt(ax, pt) for pt in (8.5, 8.0, 7.5))
    name_w = max(_text_inches(ax, literal(name), name_pt)[0] for name in names) + 0.10
    if name_pt > 9.5:
        name_w += 0.15  # a card's names are as high as their row: clear of the axis' zero
    if name_w > 0.34 * axes_w:
        # Any ``key=len`` form (max or sorted) infers the element as `Sized`,
        # which the slice below cannot subscript. Comparing lengths directly
        # keeps it a `str`.
        widest = max(len(n) for n in names)
        longest = next(n for n in names if len(n) == widest)
        raise SpecError(
            f"set name {longest[:45]!r} needs {name_w:.1f} inches beside the matrix, "
            f"more than a third of the figure. Shorten the names and explain them in "
            "the caption, or widen the figure with 'width_in'."
        )

    # Three regions inside the axes we were given, in its own fraction
    # coordinates: bars top-right, matrix bottom-right, set sizes bottom-left.
    # Insets rather than subplots because a renderer owns one Axes and never
    # the figure — and because an inset stays glued to its parent's box, so
    # constrained layout can move the whole assembly as one.
    bottom = 0.25 * count_pt / 8.5 / axes_h  # room for the label under the set sizes
    matrix_h = min(0.52, max(0.20, n_sets * 0.24 / axes_h))
    size_w = 0.17
    left = size_w + name_w / axes_w
    bars = ax.inset_axes([left, bottom + matrix_h, 1.0 - left, 1.0 - bottom - matrix_h])
    matrix = ax.inset_axes([left, bottom, 1.0 - left, matrix_h])
    set_bars = ax.inset_axes([0.0, bottom, size_w, matrix_h])
    # The gap beside these bars is measured from the names: never fold them.
    set_bars.aii_names_have_room = True
    # The parent carries the title and nothing else — its own frame would draw
    # a box around three panels that already have their own.
    ax.set_axis_off()

    # One column's width on the page, which both the count labels and the dot
    # size are sized against.
    column_w = (1.0 - left) * axes_w / n_cols

    # -- intersection sizes -------------------------------------------------
    positions = np.arange(n_cols, dtype=float)
    colours = [
        PALETTE[0] if chosen is None or combo == chosen else "#C4C4C4" for combo, _ in columns
    ]
    bars.bar(positions, sizes, width=0.62, color=colours, zorder=3)
    bars.set_xlim(-0.5, n_cols - 0.5)
    bars.set_xticks([])
    category_axis(bars, "x")
    # The number axis keeps its line, ticks, numbers and name even when every
    # count is printed above the bars.
    label_pt = matplotlib.rcParams["axes.labelsize"]
    counted = wrapped(
        literal(spec.get("ylabel") or "Intersection size"), label_pt, left * axes_w - 0.15
    )
    bars.set_ylabel(counted, rotation=0, ha="right", va="center", fontsize=label_pt)
    bars.yaxis.set_label_coords(-0.14, 0.55)
    # ``visible=True`` explicitly: ``grid(axis="y")`` alone TOGGLES, and the
    # house style already has the horizontal grid on, so the bare call turned
    # it off and the bars lost the scale they are read against.
    bars.grid(visible=True, axis="y")
    bars.grid(visible=False, axis="x")
    # Headroom for the counts printed on top of the bars, which otherwise sit
    # on the axes' upper edge.
    bars.set_ylim(0.0, float(sizes.max()) * 1.14)
    if flag(spec, "annotate", True):
        printed = 0
        for x, size in zip(positions, sizes, strict=True):
            text = literal(f"{int(size):,}" if float(size).is_integer() else f"{size:.3g}")
            # Skipped rather than crammed: at twenty columns the counts touch,
            # and two numbers running together are worse than none.
            if _text_inches(bars, text, count_pt)[0] < column_w * 0.92:
                bars.annotate(
                    text,
                    (x, size),
                    xytext=(0.0, 1.5),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=count_pt,
                    color=INK,
                    zorder=4,
                )
                printed += 1
        # Every printed count still leaves the value axis on the page: the
        # numbers repeat the printed values by design, the reader needs the
        # scale from zero.
    if note:
        # Under the dots, on the line of the other label, where nothing else stands.
        ax.text(
            1.0,
            0.0,
            literal(note),
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=note_pt,
            color="#555555",
        )

    # -- membership matrix --------------------------------------------------
    rows = np.arange(n_sets, dtype=float)
    for row in rows[::2]:
        # Banding, not a grid: the reader tracks a dot back to its name along
        # the row, and a line through the dots would compete with them.
        matrix.axhspan(row - 0.5, row + 0.5, facecolor="#F4F4F4", zorder=0)
    grid_x, grid_y = np.meshgrid(positions, rows)
    # Dot size follows the tighter of the two spacings so the dots never touch.
    row_h = matrix_h * axes_h / n_sets
    dot_pt = float(np.clip(min(row_h, column_w) * 72.0 * 0.42, 4.5, 11.0))
    matrix.scatter(grid_x, grid_y, s=dot_pt**2, color=_EMPTY_DOT_INK, zorder=2)
    for x, (combo, _size) in zip(positions, columns, strict=True):
        ink = PALETTE[0] if combo == chosen else _DOT_INK
        if len(combo) > 1:
            # The connector is what makes a column read as ONE intersection
            # rather than as several unrelated dots.
            matrix.plot(
                [x, x],
                [min(combo), max(combo)],
                color=ink,
                linewidth=1.6,
                zorder=3,
            )
        matrix.scatter(np.full(len(combo), x), list(combo), s=dot_pt**2, color=ink, zorder=4)
    matrix.set_xlim(-0.5, n_cols - 0.5)
    matrix.set_ylim(n_sets - 0.5, -0.5)  # first set at the top, as the names read
    matrix.set_xticks([])
    matrix.set_yticks([])
    matrix.grid(visible=False)
    for spine in matrix.spines.values():
        spine.set_visible(False)

    # -- set sizes ----------------------------------------------------------
    set_bars.barh(rows, totals, height=0.55, color="#B4BAC1", zorder=3)
    for row, total in zip(rows, totals, strict=True):
        set_bars.annotate(
            f"{int(total):,}",
            (total, row),
            xytext=(-2.0, 0.0),
            textcoords="offset points",
            ha="right",
            va="center",
            fontsize=size_pt,
            color=INK,
            annotation_clip=False,
        )
    set_bars.set_ylim(n_sets - 0.5, -0.5)
    # The widest total stands left of its bar, inside these axes.
    number_w = max(_text_inches(ax, f"{int(v):,}", size_pt)[0] for v in totals) + 0.05
    set_bars.set_xlim(0.0, max(totals) / max(0.3, 1.0 - number_w / (size_w * axes_w)))
    set_bars.invert_xaxis()  # bars grow away from the matrix, as UpSet reads
    # Names on the RIGHT of these bars, i.e. in the gap measured out above,
    # directly against the matrix row they label.
    set_bars.yaxis.tick_right()
    set_bars.set_yticks(rows, labels=[literal(name) for name in names], fontsize=name_pt)
    set_bars.tick_params(axis="y", length=0, pad=3)
    category_axis(set_bars, "y")
    numeric_axis(set_bars, "x")
    # Under the foot of the bars, not under the numbers beside them.
    # A long label starts at the left edge instead and runs on under the names.
    size_label = literal(spec.get("size_label") or "Set size")
    fits = _text_inches(ax, size_label, count_pt)[0] <= size_w * axes_w
    set_bars.set_xlabel(size_label, fontsize=count_pt, loc="right" if fits else "left")
    set_bars.grid(visible=False, axis="y")
    # Both vertical spines go: the left one is the far end of the bars, the
    # right one would run through the names.
    for side in ("left", "right"):
        set_bars.spines[side].set_visible(False)


# --------------------------------------------------------------------------
# treemap — hierarchical composition
# --------------------------------------------------------------------------


def _worst_ratio(row: list[float], side: float) -> float:
    """Worst aspect ratio in a row of areas laid along a side of ``side``."""
    total = sum(row)
    return max(
        side * side * max(row) / (total * total),
        total * total / (side * side * min(row)),
    )


def _squarify(areas: list[float], x: float, y: float, dx: float, dy: float) -> list[tuple]:
    """Lay out ``areas`` in the rectangle at ``(x, y)`` of size ``dx`` by ``dy``.

    The squarified treemap of Bruls, Huizing and van Wijk: take the areas in
    descending order and keep adding them to a row along the shorter side of
    what is left, for as long as doing so improves the worst aspect ratio in
    that row; then cut the row off and repeat on the remainder.

    Two properties matter and both are exact rather than approximate. Each
    rectangle's area IS its value — the height is computed as ``value /
    width``, so the multiplication that a reader performs by eye is the one
    that produced the shape. And the layout is deterministic, so a spec
    re-rendered gives the same picture.

    The alternative — slice-and-dice, which just cuts strips — is simpler and
    produces slivers: a rectangle 40 times longer than it is wide reads as a
    line, and its area cannot be judged at all.
    """
    rects: list[tuple] = []
    index = 0
    while index < len(areas):
        # Rows run along the SHORTER side; along the longer one every row
        # would be a sliver, which is the failure this algorithm exists to fix.
        side = min(dx, dy)
        row = [areas[index]]
        end = index + 1
        while end < len(areas) and _worst_ratio([*row, areas[end]], side) <= _worst_ratio(
            row, side
        ):
            row.append(areas[end])
            end += 1
        total = sum(row)
        if dy <= dx:
            width = total / dy
            offset = y
            for value in row:
                height = value / width
                rects.append((x, offset, width, height))
                offset += height
            x, dx = x + width, dx - width
        else:
            height = total / dx
            offset = x
            for value in row:
                width = value / height
                rects.append((offset, y, width, height))
                offset += width
            y, dy = y + height, dy - height
        index = end
    return rects


def _treemap_items(spec: dict) -> tuple[list[str], list[float], list[str | None]]:
    """Labels, values and optional groups, with everything unplottable refused."""
    items = spec.get("items")
    if not isinstance(items, list) or not items:
        raise SpecError(
            "'items' must be a non-empty list. Each item is "
            '{"label": "Retrieval", "value": 128}, with an optional "group" for a '
            "second level."
        )
    if len(items) > _MAX_LEAVES:
        raise SpecError(
            f"{len(items)} rectangles is past what a treemap can show (max "
            f"{_MAX_LEAVES}): most would be too small to label, leaving colour alone to "
            "carry them. Roll the tail into an 'Other' item."
        )
    labels, values, groups = [], [], []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise SpecError(f"items[{i}] must be an object, got {type_name(item)}")
        label = item.get("label")
        if not isinstance(label, str) or not label.strip():
            raise SpecError(
                f"items[{i}].label is {label!r} — every rectangle needs a name. An area "
                "with nothing to identify it cannot be read off the figure at all."
            )
        value = _scalar(item.get("value"), f"items[{i}].value")
        if value < 0:
            raise SpecError(
                f"items[{i}].value is {value:g}. A rectangle's AREA is its value, and "
                "there is no negative area to draw — the item would either vanish or "
                'fold over its neighbour. Use "type": "diverging" or "waterfall" for a '
                "signed quantity."
            )
        if value == 0:
            raise SpecError(
                f"items[{i}].value is 0, so its rectangle has no area and the item "
                "disappears from a figure whose caption still counts it. Drop the item, "
                "or say zero in the text. (If every value is zero there is no "
                "composition to show at all.)"
            )
        group = item.get("group")
        if group is not None and (not isinstance(group, str) or not group.strip()):
            raise SpecError(f"items[{i}].group must be a non-empty string, got {group!r}")
        labels.append(label)
        values.append(value)
        groups.append(group)
    if any(g is not None for g in groups) and not all(g is not None for g in groups):
        missing = next(i for i, g in enumerate(groups) if g is None)
        raise SpecError(
            f"items[{missing}] has no 'group' while other items do. A treemap is one "
            "level or two, not both — an ungrouped item has no parent rectangle to sit "
            "in. Give every item a group, or none."
        )
    return labels, values, groups


def _wrapped(name: str, lines: int) -> str:
    """``name`` folded onto at most ``lines`` lines, never breaking a word.

    A tall narrow rectangle is the common shape in a squarified layout and it
    fits "Restart after / loss spike" comfortably while refusing the same
    words on one line. Long words are left whole: half of "Contamination" is
    not a shorter label, it is a different one.
    """
    if lines == 1:
        return name
    return "\n".join(
        textwrap.wrap(name, -(-len(name) // lines), break_long_words=False, break_on_hyphens=False)
    )


def _fitting_words(ax, rect: tuple, name: str, value_text: str) -> tuple | None:
    """How a rectangle's name fits inside it: (text, its size, the value's size), or ``None``.

    Fits are measured. Clipping would cut a name to its first characters, which
    misidentifies the rectangle, and letting it overflow prints it across the
    neighbour. What is given up, in order: the size of the type, then the line
    breaks, then the value (its size is then 0).
    """
    _x, _y, width, height = rect
    pad, gap = 0.05, 0.02
    for name_pt, number_pt in ((10.0, 8.0), (8.5, 7.0)):
        for lines in (1, 2, 3):
            text = _wrapped(name, lines)
            name_w, name_h = _text_inches(ax, text, name_pt)
            value_w, value_h = _text_inches(ax, value_text, number_pt)
            if (
                max(name_w, value_w) + 2 * pad <= width
                and name_h + value_h + gap + 2 * pad <= height
            ):
                return text, name_pt, number_pt
    for name_pt in (10.0, 8.5, 7.0):
        for lines in (1, 2, 3):
            text = _wrapped(name, lines)
            name_w, name_h = _text_inches(ax, text, name_pt)
            if name_w + 2 * pad <= width and name_h + 2 * pad <= height:
                return text, name_pt, 0.0
    return None


def _label_rect(ax, rect: tuple, name: str, value_text: str, face) -> bool:
    """Write a rectangle's name and value inside it, or nothing; says whether it did."""
    words = _fitting_words(ax, rect, name, value_text)
    if words is None:
        return False
    text, name_pt, number_pt = words
    x, y, width, height = rect
    ink = ink_on(face)

    def draw(text: str, size_pt: float, offset_in: float, *, dim: bool = False):
        # The offset is in POINTS, i.e. in the units the text itself is set
        # in, so the two lines keep their spacing whatever scale the data
        # axis ends up at. Offsetting in DATA units instead tied the gap
        # between the name and its value to the axes' aspect ratio: in a
        # panel cell, where the axes came out a third shorter than estimated,
        # the two lines closed up and printed over each other. Points are
        # also measured UP the page, which the inverted y-axis would have
        # flipped.
        ax.annotate(
            text,
            (x + width / 2.0, y + height / 2.0),
            textcoords="offset points",
            xytext=(0.0, offset_in * 72.0),
            ha="center",
            va="center",
            fontsize=size_pt,
            color=ink,
            alpha=0.85 if dim else 1.0,
            zorder=5,
            linespacing=1.15,
            annotation_clip=False,
        )

    if not number_pt or not value_text:
        draw(text, name_pt, 0.0)
        return True
    name_h = _text_inches(ax, text, name_pt)[1]
    value_h = _text_inches(ax, value_text, number_pt)[1]
    block = name_h + value_h + 0.02
    draw(text, name_pt, (block - name_h) / 2.0)
    draw(value_text, number_pt, -(block - value_h) / 2.0, dim=True)
    return True


def _named_parts(ax, rect: tuple, parts: list[tuple[str, float]], value_text) -> list[tuple]:
    """``parts`` laid out in ``rect`` as (rectangle, name, value), each with room for its name.

    The smallest ones are added up as "other (3)" until every name fits: a box
    without a name tells the reader nothing. When not even that helps they stay
    apart, and the note over the map says how many have no name.
    """
    ordered = sorted(parts, key=lambda part: -part[1])
    scale = rect[2] * rect[3] / sum(value for _name, value in ordered)
    first: list[tuple] = []
    for merged in (0, *range(2, len(ordered) + 1)):
        shown = ordered[: len(ordered) - merged]
        if merged:
            rest = sum(value for _name, value in ordered[-merged:])
            shown = sorted([*shown, (f"other ({merged})", rest)], key=lambda part: -part[1])
        rects = _squarify([value * scale for _name, value in shown], *rect)
        placed = [(r, name, value) for r, (name, value) in zip(rects, shown, strict=True)]
        first = first or placed
        if all(_fitting_words(ax, r, literal(n), value_text(v)) for r, n, v in placed):
            return placed
    return first


def _tint(colour: str, depth: float) -> tuple[float, float, float]:
    """``colour`` mixed into white: 1 is the colour itself, 0 is the page."""
    red, green, blue = (1.0 - depth * (1.0 - channel) for channel in to_rgb(colour))
    return red, green, blue


_HEADING_PT = 8.5


def _group_headings(ax, outlines, leaves, shares: dict[str, str], colour_of) -> list[tuple]:
    """Each group's name and share for its top left corner, or nothing at all.

    All groups or none: three names on the map and two in a key would be two
    systems. A heading needs the rectangles under it to be tall enough that it
    stays clear of their own centred names.
    """
    out = []
    for (name, text), (gx, gy, gw, _gh) in zip(shares.items(), outlines, strict=True):
        wide = _text_inches(ax, text, _HEADING_PT)[0] * 1.12 + 0.12
        under = [r for r, *_ in leaves if r[1] < gy + 1e-9 and gx - 1e-9 <= r[0] < gx + wide]
        if wide > gw or any(r[3] < 0.78 for r in under if r[0] < gx + gw - 1e-9):
            return []
        out.append((text, gx, gy, readable_ink(colour_of[name])))
    return out


def _unnamed_note(ax, total: int, unnamed: list[str], room: float) -> str:
    """Which rectangles carry no name: as many of them as one line of ``room`` inches holds.

    A note wider than the map would push the map itself together.
    """
    said = f"{total - len(unnamed)} of {total} named; "
    for listed in range(min(3, len(unnamed)), 0, -1):
        note = said + "too small to label: " + ", ".join(literal(n) for n in unnamed[:listed])
        if len(unnamed) > listed:
            note += f" (+{len(unnamed) - listed} more)"
        if _text_inches(ax, note, 8)[0] <= room:
            return note
    return said + "the others are too small to label"


def _key_width(wide: list[float], columns: int) -> float:
    """Width of a key set in ``columns``, which matplotlib fills one after the other."""
    rows = math.ceil(len(wide) / columns)
    return sum(max(wide[at : at + rows]) for at in range(0, len(wide), rows))


def render_treemap(ax, spec: dict) -> None:
    """Nested rectangles whose AREA is proportional to their value.

    The whole figure is the total; each rectangle's share of it is that item's
    share of the total, laid out by the squarified algorithm so the shapes
    stay close to square and remain comparable. With ``group`` set on the
    items the layout is two levels: groups are placed first, each group's
    children are laid out inside its rectangle, and the group's name and share
    are written over its top left corner when every group has room for that, in
    a legend otherwise. There is no header strip: it would take its area out of
    the children and quietly shrink every one of them.

    Choose it when the finding is COMPOSITION with many parts: where a token
    budget went, what a corpus is made of, how a taxonomy splits. Thirty
    labelled parts fit here and would need a bar chart three times the height.
    Choose ``bar``/``barh`` instead whenever the reader has to COMPARE values
    precisely — length is judged far more accurately than area, so ranking two
    similar items off a treemap is guesswork. Choose ``stacked_pct`` when the
    same composition is compared ACROSS groups (a treemap shows one whole
    only), ``area`` when it changes over time, and ``sankey`` when parts flow
    into other parts rather than nesting inside them.

    Values must be positive: area cannot be negative, and a zero-value item
    would vanish while the caption still counts it. Items too small for their
    name are added up as "other (3)" inside their group.

    Keys: ``items[].label``, ``items[].value``, ``items[].group`` (optional
    second level), ``unit`` (what the areas measure, "GPU hours": printed once
    over the map with the total), ``fmt`` (value format, default ",.0f" for whole numbers and
    ".3g" otherwise), ``pct`` (append each item's share of the total),
    ``values`` (set false to label with names only).
    """
    labels, values, groups = _treemap_items(spec)
    total = float(sum(values))
    width_in, height_in = _axes_inches(ax, spec)
    columns = 5
    if any(g is not None for g in groups):
        # The key under the map: as many columns as fit, and its further rows off the map.
        # A row wider than the figure would leave the layout nothing to place the map in.
        keys = [f"{literal(str(g))} 88%" for g in dict.fromkeys(groups)]
        wide = [text_width_in(key, 9.0) + 3.1 * 9.0 / 72.0 for key in keys]
        columns = min(len(keys), 5)
        while columns > 1 and _key_width(wide, columns) > width_in / 0.88:
            columns -= 1
        if content_places(ax.figure) > 1:
            height_in = max(0.5, height_in - 0.19 * math.ceil(len(keys) / columns))
    # Laying out in INCHES rather than in a unit square is what makes the
    # algorithm's near-square target mean near-square ON THE PAGE, and it lets
    # the label fit test compare a rectangle against measured text directly.
    canvas = width_in * height_in

    integral = all(float(v).is_integer() for v in values)
    fmt = number_format(spec, "fmt", ",.0f" if integral else ".3g")
    show_values = spec.get("values", True)

    def value_text(value: float) -> str:
        text = format(value, fmt) if show_values else ""
        if flag(spec, "pct"):
            share = f"{value / total * 100:.1f}%"
            text = f"{text} ({share})" if text else share
        return literal(text)

    whole = (0.0, 0.0, width_in, height_in)
    leaves: list[tuple] = []  # (rect, label, value, facecolor)
    outlines: list[tuple] = []
    shares: dict[str, str] = {}
    colour_of: dict[str, str] = {}
    parts = list(zip(labels, values, strict=True))
    # One tint for everything of one kind: a second strength of the same colour
    # looked like a second meaning. The area shows the size.
    if all(g is None for g in groups):
        face = _tint(PALETTE[0], 0.4)
        leaves = [(*leaf, face) for leaf in _named_parts(ax, whole, parts, value_text)]
    else:
        names = [str(g) for g in groups]
        colour_of = {g: PALETTE[i % len(PALETTE)] for i, g in enumerate(dict.fromkeys(names))}
        totals = {
            g: sum(v for v, n in zip(values, names, strict=True) if n == g) for g in colour_of
        }
        # From the largest down, on the map and in the key.
        placed = sorted(totals, key=lambda g: -totals[g])
        outlines = _squarify([totals[g] / total * canvas for g in placed], *whole)
        for name, rect in zip(placed, outlines, strict=True):
            share = totals[name] / total
            shares[name] = f"{literal(name)} {share:{'.0%' if share >= 0.0095 else '.1%'}}"
            inside = [part for part, g in zip(parts, names, strict=True) if g == name]
            face = _tint(colour_of[name], 0.4)
            leaves += [(*leaf, face) for leaf in _named_parts(ax, rect, inside, value_text)]

    headings = _group_headings(ax, outlines, leaves, shares, colour_of)
    unnamed: list[str] = []
    for rect, name, value, face in leaves:
        x, y, width, height = rect
        ax.add_patch(
            Rectangle(
                (x, y),
                width,
                height,
                facecolor=face,
                # White gaps rather than dark rules: the border is the space
                # between two areas, and a dark line reads as part of one.
                edgecolor="white",
                linewidth=1.0,
                zorder=2,
            )
        )
        if not _label_rect(ax, rect, literal(name), value_text(value), face):
            unnamed.append(name)
    for gx, gy, gw, gh in outlines:
        # Drawn on top and unfilled: the group boundary has to survive the
        # children's own borders without covering any of their area.
        ax.add_patch(
            Rectangle((gx, gy), gw, gh, fill=False, edgecolor="white", linewidth=2.6, zorder=4)
        )

    ax.set_xlim(0.0, width_in)
    # Inverted, so the largest rectangle lands top-left where the eye starts.
    ax.set_ylim(height_in, 0.0)
    ax.set_axis_off()
    unit = spec.get("unit")
    if unit is not None and (not isinstance(unit, str) or not unit.strip()):
        raise SpecError(
            f"'unit' must say what the areas measure, such as 'GPU hours', got {unit!r}"
        )
    notes = [f"area: {literal(unit)}, {format(total, fmt)} in all"] if unit else []
    if unnamed:
        # An unnamed rectangle is not a defect — a 0.4% slice has no room for
        # its own name at any type size a reader could use — but a SILENT one
        # is: the figure showed fourteen areas and thirteen names, and nothing
        # said which one was missing or that anything was. Same contract as
        # ``upset``'s "10 of 12 intersections shown".
        notes.append(_unnamed_note(ax, len(leaves), unnamed, width_in / 0.88))
    if notes:
        ax.set_title("\n".join(notes), loc="right", fontsize=8, color=SOFT_INK)
    for text, x, y, colour in headings:
        ax.annotate(
            text,
            (x, y),
            xytext=(4.0, -3.5),
            textcoords="offset points",
            ha="left",
            va="top",
            fontsize=_HEADING_PT,
            fontweight="bold",
            color=colour,
            zorder=6,
        )
    if shares and not headings:
        place_legend(
            ax,
            handles=[
                Patch(facecolor=_tint(colour_of[name], 0.4), label=text)
                for name, text in shares.items()
            ],
            loc="upper center",
            # Below the axes, where constrained layout reserves real space for
            # it. Inside, it would cover the rectangles it is explaining.
            bbox_to_anchor=(0.5, 0.0),
            ncols=columns,
            fontsize=9.0,
            columnspacing=1.2,
            handletextpad=0.5,
            handlelength=1.4,
        )


# --------------------------------------------------------------------------
# speedup — parallel scaling
# --------------------------------------------------------------------------


def _speedup_series(spec: dict) -> list[tuple[np.ndarray, np.ndarray, dict]]:
    """Worker counts and measured speedups, one entry per series.

    ``times`` is converted here rather than in the spec: a speedup computed by
    hand and pasted in alongside the timings is free to disagree with them,
    and the figure then reports a scaling result the measurements do not
    support.
    """
    series = _series(spec)
    parsed = []
    for i, entry in enumerate(series):
        raw_x = entry.get("x") or spec.get("x")
        if not raw_x:
            raise SpecError(f"series[{i}] needs 'x' — the worker count each point was run at")
        workers = _numbers(raw_x, f"series[{i}].x")
        if workers.size < 2:
            raise SpecError(
                f"series[{i}].x has {workers.size} point. A scaling curve needs at least "
                "two worker counts — one point cannot show a trend against the ideal."
            )
        bad = [j for j, v in enumerate(workers) if v <= 0]
        if bad:
            raise SpecError(
                f"series[{i}].x[{bad[0]}] is {workers[bad[0]]:g}. A run happens on at "
                "least one worker, and speedup is measured per worker, so zero or fewer "
                "has no meaning on this axis."
            )
        drops = [j for j in range(1, workers.size) if workers[j] <= workers[j - 1]]
        if drops:
            j = drops[0]
            raise SpecError(
                f"series[{i}].x goes {workers[j - 1]:g} -> {workers[j]:g} at index {j}. "
                "The worker count has to increase along the curve: out of order, the "
                "line doubles back on itself and the ideal reference no longer lines up "
                "with the points it is drawn against."
            )

        has_times, has_values = (
            entry.get("times") is not None,
            entry.get("values") is not None,
        )
        if has_times and has_values:
            raise SpecError(
                f"series[{i}] gives both 'times' and 'values', which are two sources of "
                "truth for one curve — if they disagree the figure shows one and the "
                "table shows the other. Keep the measurements ('times') and let the "
                "speedup be computed."
            )
        if has_times:
            times = _numbers(entry.get("times"), f"series[{i}].times", expect=workers.size)
            slow = [j for j, v in enumerate(times) if v <= 0]
            if slow:
                raise SpecError(
                    f"series[{i}].times[{slow[0]}] is {times[slow[0]]:g}. Speedup is a "
                    "ratio of run times, so a time of zero or less has no ratio to take."
                )
            speedup = float(times[0]) / times
        elif has_values:
            speedup = _numbers(entry.get("values"), f"series[{i}].values", expect=workers.size)
            slow = [j for j, v in enumerate(speedup) if v <= 0]
            if slow:
                raise SpecError(
                    f"series[{i}].values[{slow[0]}] is {speedup[slow[0]]:g}. A speedup is "
                    "how many times FASTER the run got, so it is above zero — a slowdown "
                    "is a value below 1, not below 0."
                )
        else:
            raise SpecError(
                f"series[{i}] needs 'values' (measured speedup) or 'times' (wall-clock "
                "time per worker count, from which the speedup is computed)"
            )
        parsed.append((workers, speedup, entry))

    baselines = {float(workers[0]) for workers, _, _ in parsed}
    if len(baselines) > 1:
        raise SpecError(
            f"the series start at different worker counts ({sorted(baselines)}). Speedup "
            "is measured against the smallest one, so curves with different baselines "
            "are different quantities plotted on one axis — and a single ideal line "
            "cannot serve both. Re-baseline them, or split the figure."
        )
    return parsed


def _log_base(ticks: list[float]) -> int:
    """Base 2 for power-of-two worker counts, base 10 otherwise.

    1/2/4/8/16 is the near-universal shape of a scaling sweep, and on a base-10
    axis those points bunch towards the left with the ticks between them
    unlabelled. The choice is presentational — the data plots identically —
    so it is made from the data rather than asked for.
    """
    powers = all(v >= 1 and float(v).is_integer() and int(v) & (int(v) - 1) == 0 for v in ticks)
    return 2 if powers else 10


def _speedup_ends(ax, parsed: list[tuple], baseline: float, high: float) -> bool:
    """Name each line at its end with what it reached; ``False`` when that cannot fit."""
    if len(parsed) > 4 or any(not entry.get("label") for _, _, entry in parsed):
        return False
    if any(float(workers[-1]) != high for workers, _, _ in parsed):
        return False
    ideal = high / baseline
    ends = [("Ideal", ideal, SOFT_INK, f"{ideal:g}×")]
    for i, (_, speedup, entry) in enumerate(parsed):
        reached = float(speedup[-1])
        said = f"{reached:.3g}× ({reached / ideal:.0%} of ideal)"
        ends.append((literal(entry["label"]), reached, PALETTE[i % len(PALETTE)], said))
    size = value_pt()
    fig_w, fig_h = ax.figure.get_size_inches()
    box = ax.get_position()
    if max(text_width_in(f"{n}\n{s}", size) for n, _, _, s in ends) > 0.42 * box.width * fig_w:
        return False
    forward = ax.yaxis.get_transform().transform
    low, top = (float(v) for v in forward(list(ax.get_ylim())))
    at = (np.asarray(forward([y for _, y, _, _ in ends])) - low) / (top - low)
    line = size * 1.25 / 72.0 / (box.height * fig_h * 1.1)
    for (name, _, colour, said), y in zip(ends, spread(at, 2.3 * line, line, 1.0), strict=True):
        ax.annotate(
            f"{name}\n{said}",
            (1.0, y),
            xycoords="axes fraction",
            xytext=(6.0, 0.0),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=size,
            color=colour if colour == SOFT_INK else readable_ink(colour),
            linespacing=1.15,
            annotation_clip=False,
        )
    return True


def render_speedup(ax, spec: dict) -> None:
    """Measured speedup against worker count, with the ideal linear reference.

    Each series is speedup relative to the smallest worker count plotted,
    either given directly or computed here from wall-clock ``times``. The grey
    diagonal is perfect linear scaling; the gap between a curve and that
    diagonal is the finding, and each line's end says it: the speedup reached
    and its share of the ideal one. With ``efficiency`` set, speedup / (workers
    / baseline) is also drawn on a right-hand axis as a percentage at EVERY
    worker count. That is a second scale to read, so take it only when the
    course of the efficiency is the point; the names then go to a legend.

    Choose it for any parallel or distributed result — data-loader workers,
    GPUs on a training job, shards in a retrieval index. The ideal line is
    what makes it a scaling figure rather than a line chart: 8x on 32 workers
    looks like a win in isolation and is 25% efficiency next to the diagonal.
    Choose ``line`` when the y-axis is a raw measurement (throughput,
    latency) and there is no reference to compare against; ``scaling`` when
    the relationship is a power law over orders of magnitude and the fitted
    exponent is the result, which is a different question from how close to
    linear a fixed set of workers gets; ``pareto`` when the trade-off is
    against cost rather than against the ideal.

    Keys: ``series[].x`` (worker counts — increasing, above zero),
    ``series[].values`` (measured speedup) OR ``series[].times`` (wall-clock
    time per point; the speedup is derived), ``series[].label``,
    ``efficiency`` (right-hand axis), ``logx``/``logy`` (base 2 when every
    worker count is a power of two), ``legend_loc``.
    """
    parsed = _speedup_series(spec)
    baseline = float(parsed[0][0][0])
    show_efficiency = flag(spec, "efficiency")
    twin = None
    if show_efficiency:
        # A twin, not an inset: efficiency shares the x-axis exactly and only
        # needs a second scale. It is derived from the Axes we were given, so
        # ``panel`` still owns the figure.
        twin = ax.twinx()

    handles = []
    for i, (workers, speedup, entry) in enumerate(parsed):
        colour = PALETTE[i % len(PALETTE)]
        marker = series_marker(spec, entry, i)
        name = literal(entry.get("label") or f"Series {i + 1}")
        ax.plot(workers, speedup, label=name, marker=marker, color=colour, linewidth=1.8, zorder=3)
        handles.append(
            Line2D(
                [],
                [],
                color=colour,
                marker=marker,
                label=name,
            )
        )
        if twin is not None:
            twin.plot(
                workers,
                speedup / (workers / baseline),
                linestyle=":",
                marker=marker,
                markerfacecolor="none",
                markersize=4.5,
                color=colour,
                linewidth=1.3,
                zorder=2,
            )

    low = min(float(workers.min()) for workers, _, _ in parsed)
    high = max(float(workers.max()) for workers, _, _ in parsed)
    # Sampled rather than drawn as one segment: on a semi-log x-axis the ideal
    # is a curve in display space, and two endpoints would cut the corner.
    ideal_x = np.linspace(low, high, 200)
    ax.plot(
        ideal_x,
        ideal_x / baseline,
        linestyle="--",
        color=_GUIDE_INK,
        linewidth=1.2,
        zorder=1,
    )
    handles.append(Line2D([], [], color=_GUIDE_INK, linestyle="--", label="Ideal (linear)"))
    if twin is not None:
        handles.append(
            Line2D(
                [],
                [],
                color=_DOT_INK,
                linestyle=":",
                marker="o",
                markerfacecolor="none",
                label="Efficiency (right axis)",
            )
        )

    ax.set_xlabel("Workers")
    ax.set_ylabel("Speedup" + ("" if baseline == 1 else f" (vs {baseline:g} workers)"))
    # Scales FIRST: changing one installs a fresh locator and formatter, so
    # fixed ticks set before this came back as 2⁰, 2¹, 2² — the worker counts
    # replaced by the exponents of the axis that happens to carry them.
    ticks = sorted({float(v) for workers, _, _ in parsed for v in workers})
    if flag(spec, "logx"):
        ax.set_xscale("log", base=_log_base(ticks))
    if flag(spec, "logy"):
        ax.set_yscale("log", base=2)
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _pos: f"{v:g}"))
    if len(ticks) <= 12:
        # The worker counts ARE the x values, and a locator's own 0/5/10/15
        # would put ticks where nothing was measured.
        ax.set_xticks(ticks, labels=[f"{v:g}" for v in ticks])
        ax.xaxis.set_minor_formatter(NullFormatter())
    # Room for the whole ideal line, as long as the measurements are within
    # reach of it: the comparison a reader makes is against the diagonal, and
    # half a diagonal is half the figure's point. Scaling far enough below
    # ideal that the line would flatten the data is left to run off the top
    # instead — 'efficiency' or 'logy' is the right figure for that case.
    top = max(float(speedup.max()) for _, speedup, _ in parsed)
    if not flag(spec, "logy") and high / baseline <= 3.0 * top:
        ax.set_ylim(0.0, max(top, high / baseline) * 1.05)
    ax.grid(visible=True, axis="y")
    ax.grid(visible=False, axis="x")

    if twin is not None:
        efficiencies = [
            float((speedup / (workers / baseline)).max()) for workers, speedup, _ in parsed
        ]
        twin.set_ylim(0.0, max(1.05, max(efficiencies) * 1.12))
        twin.yaxis.set_major_formatter(PercentFormatter(xmax=1.0))
        twin.set_ylabel("Parallel efficiency")
        # The house style hides the right spine on every axes; here it is the
        # one the efficiency ticks belong to, so it comes back and the others go.
        twin.spines["right"].set_visible(True)
        for side in ("left", "top", "bottom"):
            twin.spines[side].set_visible(False)
        # One grid, not two: a second set of horizontal lines at different
        # values reads as a misprint.
        twin.grid(visible=False)

    requested = legend_place(spec)
    if twin is None and not requested and _speedup_ends(ax, parsed, baseline, high):
        return
    if requested:
        place_legend(ax, handles=handles, loc=requested, ncols=1 if len(handles) <= 5 else 2)
    elif twin is not None:
        # With efficiency on, the upper left is NOT free: efficiency starts at
        # 100% and runs along the top of the axes, and an inside legend landed
        # on it. Outside, constrained layout reserves real space and the
        # overlap becomes impossible rather than merely unlikely.
        #
        # A FIGURE legend at "outside lower center", not an axes legend at a
        # fraction of the axes height. That fraction is fewer pixels the
        # shorter the axes gets, while the tick labels and x-label keep their
        # size — at 21:9 the old anchor put the legend 17 px over "GPUs", and
        # the text gate missed it because the boxes overlapped and the ink did
        # not quite. Constrained layout reserves the strip instead, so the
        # distance is not a guess.
        place_legend(
            ax.figure,
            handles,
            [h.get_label() for h in handles],
            loc="outside lower center",
            ncols=min(len(handles), 4),
        )
    else:
        # A speedup chart's data climbs to the right, so the corner above the
        # ideal line is empty, up to about half the width. A longer entry
        # would cover the lines; the legend then stands above the plot.
        widest = max(text_width_in(h.get_label(), matplotlib.rcParams["legend.fontsize"])
                     for h in handles)  # fmt: skip
        inside = widest + 0.5 < 0.5 * axes_size_in(ax)[0] and len(handles) <= 5
        place_legend(
            ax,
            handles=handles,
            loc="upper left" if inside else "lower center",
            bbox_to_anchor=None if inside else (0.5, 1.0),
            ncols=1 if len(handles) <= 5 else 2,
        )


# --------------------------------------------------------------------------
# raincloud — distribution, summary and observations at once
# --------------------------------------------------------------------------


def _cloud(values: np.ndarray, bandwidth: float) -> tuple[np.ndarray, np.ndarray]:
    """The density curve with its peak at 1, run out to a point past both last values.

    Cut off at the last value it looked like a clipped picture. The way out is
    1.5 bandwidths long and ends at nothing; it never passes 0, 1 or 100 when all
    values lie on one side of it, since a share over 100% or a time under zero
    would be a claim.
    """
    low, high = float(values.min()), float(values.max())
    reach = 1.5 * bandwidth
    start = low - (min(reach, low) if low >= 0 else reach)
    limit = next((b for b in (0.0, 1.0, 100.0) if high <= b), math.inf)
    end = min(high + reach, limit)
    grid = np.linspace(start, end, _KDE_GRID)
    density = _kde(values, grid, bandwidth)
    past = np.maximum(low - grid, grid - high) / reach
    density *= np.cos(np.clip(past, 0.0, 1.0) * math.pi / 2.0) ** 2
    return grid, density / density.max()


def render_raincloud(ax, spec: dict) -> None:
    """Half violin, box and jittered raw points, one column per group.

    Three views of the same samples, side by side and to the same y-scale: the
    cloud is a kernel density (normalised to its own peak, so the columns
    compare SHAPE; it runs out to a point just past the last value, which the
    dots show exactly), the box gives median, quartiles and 1.5-IQR whiskers, and
    the rain is every observation, jittered horizontally so equal values do
    not stack. n is printed above each group. The jitter is seeded, so
    re-rendering a spec gives the same picture.

    Choose it over ``violin`` whenever the reader has to see the observations
    as well as the shape — which is most of the time in a results section,
    because a density curve drawn through twelve seeds looks exactly as smooth
    and confident as one drawn through twelve thousand samples, and only the
    points can tell them apart. Choose ``box`` when space is tight and the
    quartiles are genuinely all that is claimed; ``strip`` when n is small
    enough that the density and the box would both be over-claiming (below
    about five observations this refuses to draw for that reason);
    ``ridgeline`` past about six groups, where columns run out of width and
    rows do not; ``ecdf`` when the comparison is specifically about tails or a
    threshold.

    The box deliberately draws no fliers: the rain already shows every
    outlier, and a second marker on top of the same observation reads as two.

    Keys: ``series[].values``, ``series[].label``, ``jitter`` (half-width in
    column units, default 0.09), ``seed`` (jitter RNG, default 0),
    ``bandwidth`` (override Silverman's rule), ``counts`` (the "n = " labels,
    default true), ``highlight`` (the group or groups that stay blue while the
    others turn grey; without it all are blue, because their names stand on the
    axis), ``comparisons`` (tested pairs as brackets with p-values).
    """
    data, labels = _grouped(spec)
    for i, values in enumerate(data):
        if values.size < _MIN_RAIN_SAMPLES:
            raise SpecError(
                f"series[{i}].values has {values.size} observations, fewer than the "
                f"{_MIN_RAIN_SAMPLES} a density curve and a quartile box need. The curve "
                "would imply a shape the data cannot support and the box would draw "
                'quartiles from single values. Use "type": "strip", which shows the same '
                "observations without the smoothing."
            )
    jitter = number_option(spec, "jitter", 0.09, minimum=0.0)
    if not 0.0 <= jitter < 0.2:
        raise SpecError(
            f"'jitter' is {jitter:g}; it must be at least 0 and under 0.2. Wider than "
            "that the rain spreads under the neighbouring column and a point can no "
            "longer be attributed to the group it belongs to."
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

    # Offsets within a column, in column units. The cloud sits to the right of
    # the tick, the box just left of it, the rain further left again — the
    # three never overlap, so nothing hides anything else.
    cloud_gap, cloud_width, box_offset, box_width, rain_offset = (
        0.05,
        0.38,
        0.03,
        0.12,
        0.24,
    )
    colours = group_colours(spec, _series(spec))
    lows: list[float] = []
    highs: list[float] = []
    for i, values in enumerate(data):
        position = float(i + 1)
        colour = colours[i]
        bandwidth = _bandwidth(values, f"series[{i}].values", spec.get("bandwidth"))
        grid, density = _cloud(values, bandwidth)
        density = density * cloud_width
        lows.append(float(grid[0]))
        highs.append(float(grid[-1]))
        edge = position + cloud_gap + density
        ax.fill_betweenx(
            grid,
            position + cloud_gap,
            edge,
            facecolor=colour,
            alpha=0.5,
            linewidth=0,
            zorder=2,
        )
        ax.plot(edge, grid, color=colour, linewidth=1.1, zorder=3)

        box = ax.boxplot(
            [values],
            positions=[position - box_offset],
            widths=box_width,
            patch_artist=True,
            # The rain IS the outliers, drawn once. Left on, every extreme
            # observation would carry a flier on top of its own point.
            showfliers=False,
            # Without this, boxplot takes over the x ticks and limits — set
            # once per group, the last group would win and the labels would
            # come out one column wide.
            manage_ticks=False,
            medianprops={"color": "#1a1a1a", "linewidth": 1.5},
            boxprops={"facecolor": "white", "edgecolor": colour, "linewidth": 1.0},
            whiskerprops={"color": _DOT_INK, "linewidth": 1.0},
            capprops={"color": _DOT_INK, "linewidth": 1.0},
        )
        for group in box.values():
            for artist in group:
                artist.set_zorder(5)

        ax.scatter(
            position - rain_offset + rng.uniform(-jitter, jitter, values.size),
            values,
            s=17,
            facecolor=to_rgba(colour, 0.6),
            # An opaque white rim survives the face alpha, so two coincident
            # observations still read as two points rather than one dark one.
            edgecolor="white",
            linewidths=0.4,
            zorder=4,
        )

    ax.set_xticks(np.arange(1, len(data) + 1, dtype=float), labels=labels)
    ax.tick_params(axis="x", length=0)
    category_axis(ax, "x")
    ax.set_xlim(0.5, len(data) + 0.5)
    # Six groups of long names ran together into one unreadable line inside a
    # panel cell; this wraps them, or rotates them once wrapping stops helping.
    ax.grid(visible=True, axis="y")
    ax.grid(visible=False, axis="x")
    if flag(spec, "counts", True):
        # Above the data, in a strip of its own: n belongs to the group and has
        # to sit where no cloud can grow into it. The strip is one line of type,
        # so its share of the axes is larger in a small figure.
        lowest, highest = min(lows), max(highs)
        strip = min(0.3, 0.21 / _axes_inches(ax, spec)[1])
        inner = (highest - lowest) or 1.0
        ax.set_ylim(lowest - 0.04 * inner, highest + inner * 1.04 * strip / (1.0 - strip))
        for i, values in enumerate(data):
            ax.text(
                i + 1.0,
                0.99,
                literal(f"n = {values.size}"),
                transform=ax.get_xaxis_transform(),
                ha="center",
                va="top",
                fontsize=8,
                color=SOFT_INK,
                # A grid line may pass at this height; the number stands on white.
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.0},
            )


# --------------------------------------------------------------------------
# venn — two or three sets, drawn to scale or not at all
# --------------------------------------------------------------------------

#: How far a drawn region may be from its count, as a share of everything.
_VENN_SLACK = 0.04


def _lens(first: float, second: float, apart: float) -> float:
    """Area shared by two circles with these radii, their centres ``apart``."""
    if apart >= first + second:
        return 0.0
    if apart <= abs(first - second):
        return math.pi * min(first, second) ** 2
    a = math.acos((apart**2 + first**2 - second**2) / (2.0 * apart * first))
    b = math.acos((apart**2 + second**2 - first**2) / (2.0 * apart * second))
    return first**2 * (a - math.sin(2.0 * a) / 2.0) + second**2 * (b - math.sin(2.0 * b) / 2.0)


def _distance_for(first: float, second: float, shared: float) -> float:
    """How far apart two circles stand so that they share exactly this area."""
    near, far = abs(first - second), first + second
    for _ in range(60):
        middle = (near + far) / 2.0
        near, far = (middle, far) if _lens(first, second, middle) > shared else (near, middle)
    return (near + far) / 2.0


def _venn_centres(radii: list[float], apart: dict[tuple[int, int], float]) -> np.ndarray:
    """Centres with the wanted distances: a row of two, or a triangle."""
    if len(radii) == 2:
        return np.array([[0.0, 0.0], [apart[0, 1], 0.0]])
    a, b, c = apart[0, 1], apart[0, 2], apart[1, 2]
    x = (a**2 + b**2 - c**2) / (2.0 * a) if a > 0 else 0.0
    # Three distances that make no triangle leave a remainder; the check of the
    # drawn areas afterwards judges whether it matters.
    return np.array([[0.0, 0.0], [a, 0.0], [x, -math.sqrt(max(b**2 - x**2, 0.0))]])


def _clear_of_circles(box: tuple[float, ...], centres: np.ndarray, radii: np.ndarray) -> bool:
    """Whether a rectangle (left, bottom, right, top) touches none of the circles."""
    left, bottom, right, top = box
    dx = np.maximum(np.maximum(left - centres[:, 0], centres[:, 0] - right), 0.0)
    dy = np.maximum(np.maximum(bottom - centres[:, 1], centres[:, 1] - top), 0.0)
    return bool(np.all(np.hypot(dx, dy) >= radii))


def _venn_name_box(
    i: int,
    size: tuple[float, float],
    gap: float,
    centres: np.ndarray,
    radii: np.ndarray,
) -> tuple[tuple[float, ...], str, tuple[float, float] | None]:
    """Where set ``i``'s name stands: its box, its side, and the end of its line if it needs one.

    On its own circle where that is free: the first set to the upper left, the
    second to the upper right, the third below. A circle that lies inside
    another has no free edge; its name stands right of everything, on a line.
    """
    wide, high = size
    if i == 2:
        x, y = centres[2][0], centres[2][1] - radii[2] - gap
        return (x - wide / 2.0, y - high, x + wide / 2.0, y), "center", None
    wanted = 112 if i == 0 else 68
    for degrees in sorted(range(8, 173, 4), key=lambda a: abs(a - wanted)):
        angle = math.radians(degrees)
        x = centres[i][0] + (radii[i] + gap) * math.cos(angle)
        y = centres[i][1] + (radii[i] + gap) * math.sin(angle)
        to_left = degrees > 90
        box = (x - wide, y, x, y + high) if to_left else (x, y, x + wide, y + high)
        if _clear_of_circles(box, centres, radii):
            return box, "right" if to_left else "left", None
    angle = math.radians(35.0)
    end = (
        centres[i][0] + radii[i] * math.cos(angle),
        centres[i][1] + radii[i] * math.sin(angle),
    )
    x = float((centres[:, 0] + radii).max()) + 4.0 * gap
    y = max(end[1], float((centres[:, 1] + radii).max()) * 0.55)
    return (x, y - high / 2.0, x + wide, y + high / 2.0), "left", end


def _venn_at_scale(
    per_inch: float, centres, radii, marks: list[tuple], titles: list[str]
) -> tuple[list[tuple], list[tuple], tuple[float, float, float, float]]:
    """Counts and names placed for circles drawn at ``per_inch`` items to the inch.

    Returns both lists and the rectangle that holds them and the circles.
    """
    size, name_pt = value_pt() + 1.0, value_pt() + 0.5
    middle = centres.mean(axis=0)
    counts_at: list[tuple] = []
    boxes = [(*(centres.T - radii).min(axis=1), *(centres.T + radii).max(axis=1))]
    for text, spot, room in marks:
        half = text_width_in(text, size) / 2.0
        if room / per_inch >= max(size * 0.55 / 72.0, half * 0.8):
            counts_at.append((text, spot, None))
            continue
        # Too thin for its number: the number stands outside, on a line.
        away = np.array(spot) - middle
        away = away / max(float(np.hypot(*away)), 1e-9)
        if not away.any():
            away = np.array([1.0, 0.0])
        step = 0.12 * per_inch
        out = np.array(spot) + away * step
        reach = np.array([half + 0.03, size * 0.6 / 72.0]) * per_inch
        while not _clear_of_circles((*(out - reach), *(out + reach)), centres, radii):
            out = out + away * step
        counts_at.append((text, spot, tuple(out)))
        boxes.append((*(out - reach), *(out + reach)))
    names_at = []
    for i, title in enumerate(titles):
        block = (
            text_width_in(title, name_pt) * per_inch,
            2.35 * name_pt / 72.0 * per_inch,
        )
        names_at.append(_venn_name_box(i, block, 0.06 * per_inch, centres, radii))
        boxes.append(names_at[-1][0])
    edges = np.array(boxes, dtype=float)
    left, bottom = edges[:, :2].min(axis=0)
    right, top = edges[:, 2:].max(axis=0)
    return counts_at, names_at, (float(left), float(bottom), float(right), float(top))


def _venn_words(ax, centres, radii, marks: list[tuple], titles: list[str]) -> None:
    """Write the counts into their regions and the names beside their circles.

    Text has its size in points and circles have theirs in items, so where a
    name fits depends on the scale and the scale on the room the names take.
    The two are settled together, before anything is drawn.
    """
    width, height = axes_size_in(ax)
    size, name_pt = value_pt() + 1.0, value_pt() + 0.5
    low, high = (centres.T - radii).min(axis=1), (centres.T + radii).max(axis=1)
    per_inch = float(max((high[0] - low[0]) / width, (high[1] - low[1]) / height))
    counts_at, names_at, box = _venn_at_scale(per_inch, centres, radii, marks, titles)
    for _ in range(25):
        needed = 1.01 * max((box[2] - box[0]) / width, (box[3] - box[1]) / height)
        if abs(needed - per_inch) < 0.005 * per_inch:
            break
        per_inch = 0.5 * (per_inch + needed)
        counts_at, names_at, box = _venn_at_scale(per_inch, centres, radii, marks, titles)
    if (high[1] - low[1]) / per_inch < 0.8:
        longest = max(titles, key=len).split("\n")[0]
        raise SpecError(
            f"beside names as long as {longest[:45]!r} the circles would be under an inch high. "
            "Shorten the names in 'sets' or 'set_names', or widen the figure with 'width_in'."
        )
    line = {
        "arrowstyle": "-",
        "color": SOFT_INK,
        "linewidth": 0.7,
        "shrinkA": 1,
        "shrinkB": 0,
    }
    for text, spot, out in counts_at:
        ax.annotate(
            text,
            spot,
            xytext=out or spot,
            ha="center",
            va="center",
            fontsize=size,
            color=INK,
            arrowprops=line if out else None,
            zorder=5,
        )
    for i, (title, (own, side, end)) in enumerate(zip(titles, names_at, strict=True)):
        x = {"left": own[0], "right": own[2], "center": (own[0] + own[2]) / 2.0}[side]
        ax.annotate(
            title,
            end or (x, own[1]),
            xytext=(x, (own[1] + own[3]) / 2.0),
            ha=side,
            va="center",
            multialignment=side,
            fontsize=name_pt,
            color=readable_ink(PALETTE[i]),
            linespacing=1.15,
            arrowprops={**line, "relpos": (0.0, 0.5)} if end else None,
            zorder=5,
        )
    across, up = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
    ax.set_xlim(across - per_inch * width / 2.0, across + per_inch * width / 2.0)
    ax.set_ylim(up - per_inch * height / 2.0, up + per_inch * height / 2.0)


def render_venn(ax, spec: dict) -> None:
    """Two or three sets as overlapping circles whose areas are to scale.

    Each circle has the size of its set and each overlap the size of what the
    two share, computed from the members. With three sets the circles cannot
    always match all seven regions; when one is off by more than 4% of the
    whole, the chart is refused and sends the caller to ``upset``, because a
    Venn diagram out of scale is a wrong picture with right numbers in it.

    Choose it for two or three sets when the reader should see the overlap at
    once: what two checks both find, which questions two models both solve.
    Choose ``upset`` for four sets or more, or when the sizes must be compared
    exactly.

    Keys: ``sets`` (name -> member ids), or ``intersections`` with
    ``set_names`` as for ``upset``; ``pct`` prints shares of everything instead
    of counts; ``unit`` names what is counted, such as "bugs".
    """
    names, counts, totals = _upset_data(spec)
    if len(names) > 3:
        raise SpecError(
            f'{len(names)} sets: circles can show two or three. Use "type": "upset", which '
            "takes the same 'sets' and stays readable."
        )
    union = float(sum(counts.values()))
    radii = [math.sqrt(total / math.pi) for total in totals]
    apart = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            shared = sum(n for combo, n in counts.items() if i in combo and j in combo)
            apart[i, j] = _distance_for(radii[i], radii[j], shared)
    centres = _venn_centres(radii, apart)

    # The drawn regions, measured on a fine raster: their areas are checked
    # against the counts, and their widest spots take the numbers.
    reach = np.array(radii)
    low, high = (centres.T - reach).min(axis=1), (centres.T + reach).max(axis=1)
    across, up = np.meshgrid(np.linspace(low[0], high[0], 420), np.linspace(low[1], high[1], 420))
    edge = np.stack(
        [r - np.hypot(across - x, up - y) for r, (x, y) in zip(radii, centres, strict=True)]
    )
    cell = (high[0] - low[0]) * (high[1] - low[1]) / 419.0**2
    spots: list[tuple[int, float, float, float]] = []
    subsets = [
        tuple(i for i in range(len(names)) if code >> i & 1) for code in range(1, 2 ** len(names))
    ]
    for combo in subsets:
        inside = np.all([(edge[i] > 0) == (i in combo) for i in range(len(names))], axis=0)
        count = counts.get(combo, 0)
        off = abs(float(inside.sum()) * cell - count) / union
        if off > _VENN_SLACK or (count and not inside.any()):
            which = " and ".join(names[i] for i in combo)
            raise SpecError(
                f"circles cannot show these overlaps to scale: the part in {which} alone holds "
                f"{count} of {union:g}, and drawn it would be {off:.0%} of the whole off. Use "
                '"type": "upset" with the same keys.'
            )
        if count:
            room = np.where(inside, np.abs(edge).min(axis=0), 0.0)
            row, column = np.unravel_index(int(room.argmax()), room.shape)
            spots.append((count, across[row, column], up[row, column], float(room.max())))

    for i, (radius, (x, y)) in enumerate(zip(radii, centres, strict=True)):
        colour = PALETTE[i]
        ax.add_patch(Circle((x, y), radius, facecolor=to_rgba(colour, 0.22), edgecolor="none"))
        ax.add_patch(Circle((x, y), radius, fill=False, edgecolor=colour, linewidth=1.5, zorder=3))

    as_share = flag(spec, "pct")
    unit = f" {literal(spec['unit'])}" if spec.get("unit") else ""
    marks = [
        (f"{count / union:.0%}" if as_share else f"{count:,}", (x, y), room)
        for count, x, y, room in spots
    ]
    titles = [f"{literal(n)}\n{total:,}{unit}" for n, total in zip(names, totals, strict=True)]
    _venn_words(ax, centres, np.array(radii), marks, titles)
    ax.set_aspect("equal")
    ax.set_axis_off()


DEFAULT_ASPECTS["treemap"] = lambda _spec, width: "16:9" if width > 5 else "1:1"
DEFAULT_ASPECTS["venn"] = lambda _spec, width: "16:9" if width > 5 else "4:3"
SETS_RENDERERS = {
    "upset": render_upset,
    "treemap": render_treemap,
    "speedup": render_speedup,
    "raincloud": render_raincloud,
    "venn": render_venn,
}
