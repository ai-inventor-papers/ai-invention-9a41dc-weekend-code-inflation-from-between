"""Charts for other fields and kinds of data.

The rest of the catalogue grew out of machine-learning papers. These fifteen
are the figures other fields ask for by name and the catalogue could not draw:

* ``events``: a measured quantity over time, with what happened marked on it.
* ``intervention``: before and after a change, against the course expected
  without it.
* ``likert``: answers on a scale, question by question.
* ``spec_curve``: one effect under every reasonable way of analysing it.
* ``power``: how many people a study needs.
* ``study_flow``: who took part, who left and why.
* ``posterior``: what was believed before the data and after.
* ``manhattan``: one test per position along the chromosomes.
* ``spectrum``: signal against wavelength, mass or shift, with named peaks.
* ``site_map``: measurements where they were taken, without outside map data.
* ``calendar``: one value a day, laid out as weeks and months.
* ``dose_response``: a fitted S-curve and the dose of half effect.
* ``pooled``: several studies of one question, and what they say together.
* ``trial_course``: the screens of one trial, in order, with their durations.
* ``photo_marks``: a real photo or screenshot with its parts named.

Two habits run through the file. A line is named at its end rather than in a
legend wherever the figure is wide enough. And a number that can be computed
from the plotted data (a fitted trend, a sample size, a half-effect dose) is
computed here, so the figure and its claim cannot disagree.
"""

from __future__ import annotations

import datetime as dt
import itertools
import math
import re
import textwrap
from pathlib import Path
from statistics import NormalDist
from typing import TYPE_CHECKING

import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SERIES_MARKER_PT,
    SpecError,
    colour_map,
    error_bars,
    flag,
    kde_bandwidth,
    kernel_density,
    labels_for,
    numbers,
    readable_ink,
    scalar_number,
    series_line_style,
    series_of,
    type_name,
)
from chart_labels import category_axis, numeric_axis
from chart_style import (
    PALETTE,
    content_places,
    literal,
    number,
    place_legend,
    place_point_label,
)

if TYPE_CHECKING:
    from collections.abc import Callable

#: The ink of everything that explains rather than measures.
_NOTE = "#555555"
_RULE = "#333333"
_BLUE, _AMBER = PALETTE[0], PALETTE[1]
#: The house tint of blue, and the grey of a name that steps back.
_BLUE_TINT = "#D9EAF4"
_QUIET = "#767676"

#: Under this width (a journal's single column) a name beside a line would
#: take a third of the plot, so names go into a legend instead.
_NARROW_IN = 4.5

#: Average glyph width as a share of the font size, for text that has to be
#: placed before the figure is drawn.
_GLYPH_EM = 0.53


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------


def _note_pt() -> float:
    """Size of the small text: a step under the tick labels, never under 7.5."""
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties

    ticks = FontProperties(size=plt.rcParams["xtick.labelsize"]).get_size_in_points()
    return max(7.5, ticks - 1.0)


def _wide_pt(rows: list[str], size: float, *, bold: bool = False) -> float:
    """Width of the longest of ``rows`` in the figure's own font, in points."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import text_to_path

    look = FontProperties(size=size, weight="bold" if bold else "normal")
    return max(text_to_path.get_text_width_height_descent(row, look, False)[0] for row in rows)


def _axes_size_pt(ax) -> tuple[float, float]:
    """Width and height of the axes in points, before the final layout."""
    width, height = ax.figure.get_size_inches()
    box = ax.get_position()
    return width * box.width * 72.0, height * box.height * 72.0


def _is_narrow(ax) -> bool:
    return _axes_size_pt(ax)[0] < _NARROW_IN * 72.0 * 0.775


def _records(spec: dict, key: str, shape: str, *, required: bool = False) -> list[dict]:
    """``spec[key]`` as a list of objects, refused with the shape it should have."""
    raw = spec.get(key)
    if raw is None and not required:
        return []
    if not isinstance(raw, list) or (required and not raw):
        raise SpecError(f"'{key}' must be a list such as [{shape}], got {type_name(raw)}")
    for i, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise SpecError(f"{key}[{i}] must be an object such as {shape}, got {type_name(entry)}")
    return raw


def _text(value, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"'{what}' must be a short text, got {value!r}")
    return literal(value.strip())


def _lowered(text: str) -> str:
    """``CH₂`` with its digit in the text's own font: CMU Serif has none."""
    return re.sub(
        "[₀-₉]+", lambda m: "$_{" + "".join(str(ord(c) - ord("₀")) for c in m[0]) + "}$", text
    )


def _choice(spec: dict, key: str, options: tuple[str, ...]) -> str:
    """One of ``options``; the first is the default."""
    value = spec.get(key)
    if value is None:
        return options[0]
    if value not in options:
        raise SpecError(f"'{key}' must be one of {', '.join(options)}, got {value!r}")
    return value


def _moment(value, what: str, *, dated: bool) -> float:
    """One position on the time axis: a number, or a date when the axis has dates."""
    if not dated:
        return scalar_number(value, what)
    from matplotlib.dates import date2num

    if not isinstance(value, str):
        raise SpecError(f"'{what}' must be a date such as \"2025-03-01\", got {value!r}")
    try:
        return float(date2num(dt.datetime.fromisoformat(value)))
    except ValueError:
        raise SpecError(
            f"'{what}' is {value!r}, which is not a date. Write it as year-month-day, "
            '"2025-03-01", with a time after it if needed: "2025-03-01T14:30".'
        ) from None


def _times(values, what: str) -> tuple[np.ndarray, bool]:
    """Positions in time and whether they are dates. All numbers, or all dates."""
    if isinstance(values, list) and values and all(isinstance(v, str) for v in values):
        x = np.array([_moment(v, f"{what}[{i}]", dated=True) for i, v in enumerate(values)])
        dated = True
    else:
        x, dated = numbers(values, what), False
    if np.any(np.diff(x) <= 0):
        raise SpecError(f"{what} must run forward in time, each value later than the one before")
    return x, dated


def _date_axis(ax) -> None:
    from matplotlib.dates import AutoDateLocator, ConciseDateFormatter

    locator = AutoDateLocator(minticks=3, maxticks=5 if _is_narrow(ax) else 8)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(ConciseDateFormatter(locator, show_offset=False))


def _spread(wanted: list[float], sizes: list[float]) -> list[float]:
    """Move 1-D labels apart until none overlap, each as little as possible."""
    order = sorted(range(len(wanted)), key=lambda i: wanted[i])
    placed = list(wanted)
    for _ in range(200):
        moved = False
        for a, b in itertools.pairwise(order):
            gap = (sizes[a] + sizes[b]) / 2.0 - (placed[b] - placed[a])
            if gap > 0.05:
                placed[a] -= gap / 2.0
                placed[b] += gap / 2.0
                moved = True
        if not moved:
            break
    return placed


def _within(placed: list[float], sizes: list[float], length: float) -> list[float]:
    """Push spread labels back into 0..``length``, none over another."""
    order = sorted(range(len(placed)), key=lambda i: placed[i])
    done, edge = list(placed), 0.0
    for i in order:
        done[i] = max(done[i], edge + sizes[i] / 2.0)
        edge = done[i] + sizes[i] / 2.0
    edge = length
    for i in reversed(order):
        done[i] = min(done[i], edge - sizes[i] / 2.0)
        edge = done[i] - sizes[i] / 2.0
    return done


def _end_labels(ax, items: list[tuple[float, str, object]]) -> None:
    """Name each line in the right margin, level with where it ends."""
    size = _note_pt()
    _, height = _axes_size_pt(ax)
    to_axis = ax.yaxis.get_transform().transform
    low, high = to_axis(np.asarray(ax.get_ylim(), dtype=float))
    wanted = [float((to_axis(np.array([y]))[0] - low) / (high - low) * height) for y, _, _ in items]
    sizes = [(text.count("\n") + 1) * size * 1.25 for _, text, _ in items]
    for (y, text, colour), want, put in zip(items, wanted, _spread(wanted, sizes), strict=True):
        ax.annotate(
            text,
            (1.0, y),
            xycoords=("axes fraction", "data"),
            xytext=(6, put - want),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=size,
            linespacing=1.15,
            color=readable_ink(colour),
            annotation_clip=False,
        )


def _label_strip(ax, items: list[dict], *, height: float | None = None, host=None) -> None:
    """Names above the plot, each at its x, stacked so that none is crossed.

    An item is ``{"x", "text", "align": "left"|"center", "line": bool}``, with
    ``ink`` for a colour of its own. A
    strip of its own keeps the names out of the data, which has no free
    corner to promise. A name never crosses another name's line: the row it
    gets is the lowest one where both the text and its line are clear.
    ``height`` is the plot's own, in points, where the caller knows it. ``host``
    is the axes round an inset ``ax``: a title only keeps clear of what hangs on
    its own axes.
    """
    if not items:
        return
    size = _note_pt()
    width, drawn = _axes_size_pt(ax)
    low, high = ax.get_xlim()
    rows: list[list[tuple[float, float]]] = []
    placed = []
    jobs = []
    for item in items:
        at = (item["x"] - low) / (high - low) * width
        need = len(re.sub(r"[\\${}_]", "", item["text"])) * size * _GLYPH_EM + 9.0
        if item["align"] == "center":
            start, side = min(max(at - need / 2.0, 0.0), max(width - need, 0.0)), "center"
        elif at + need <= width:
            start, side = at, "left"
        else:
            start, side = at - need, "right"
        jobs.append((side == "right", -at, start, need, at, side, item))

    def free(row: int, start: float, end: float) -> bool:
        return row >= len(rows) or all(end <= s or start >= e for s, e in rows[row])

    for _, _, start, need, at, side, item in sorted(jobs, key=lambda job: job[:2]):
        row = 0
        while row < len(items) and not (
            free(row, start, start + need)
            and (not item["line"] or all(free(r, at - 2.0, at + 2.0) for r in range(row)))
        ):
            row += 1
        while len(rows) <= row:
            rows.append([])
        rows[row].append((start, start + need))
        if item["line"]:
            for r in range(row):
                rows[r].append((at - 2.0, at + 2.0))
        placed.append((row, start, need, side, item))

    line_pt = size * 1.4
    if height is None and not _alone(ax):
        height = drawn
    elif height is None:
        # The strip itself, the ticks and the axis name come off the canvas.
        canvas = float(ax.figure.get_size_inches()[1]) * 72.0
        height = max(canvas - len(rows) * line_pt - 46.0, 0.4 * canvas)
    strip = (host or ax).inset_axes(
        (0.0, 1.0, 1.0, (len(rows) * line_pt + 2.0) / height), sharex=ax
    )
    strip.set_axis_off()
    strip.set_ylim(0, len(rows))
    for row, start, need, side, item in placed:
        if item["line"]:
            strip.plot([item["x"]] * 2, [0, row + 0.9], color=_RULE, linewidth=0.9)
        middle = low + (start + need / 2.0) / width * (high - low)
        strip.annotate(
            item["text"],
            (middle if side == "center" else item["x"], row + 0.5),
            xytext=({"left": 3.5, "right": -3.5, "center": 0.0}[side], 0),
            textcoords="offset points",
            ha=side,
            va="center",
            fontsize=size,
            color=item.get("ink", _RULE),
            annotation_clip=False,
        )


def _alone(ax) -> bool:
    return content_places(ax.figure) == 1


def _key(
    ax,
    handles,
    names: list[str],
    *,
    columns: int,
    title: str | None = None,
    xlabel: str | None = None,
) -> None:
    """The key of a narrow chart, always under it, where no curve can run.

    In a panel it hangs under its own plot, below the tick labels and the
    axis name (``xlabel``, which is written only after the renderer is done).
    """
    size = _note_pt()
    look = {"fontsize": size, "title": title, "title_fontsize": size, "alignment": "left"}
    if _alone(ax):
        place_legend(ax.figure, handles, names, loc="outside lower center", ncols=columns, **look)
        return
    from matplotlib import rcParams
    from matplotlib.font_manager import FontProperties
    from matplotlib.transforms import ScaledTranslation

    def pt(key: str) -> float:
        return FontProperties(size=rcParams[key]).get_size_in_points()

    column = max(map(len, names)) * size * _GLYPH_EM + 4.5 * size
    columns = max(1, min(columns, int(_axes_size_pt(ax)[0] / column)))
    depth = 5.0
    if ax.axison and len(ax.get_xticks()):
        depth += 1.5 * pt("xtick.labelsize")
    if xlabel:
        depth += 1.6 * pt("axes.labelsize")
    under = ax.transAxes + ScaledTranslation(0, -depth / 72.0, ax.figure.dpi_scale_trans)
    place_legend(
        ax,
        handles,
        names,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.0),
        bbox_transform=under,
        borderaxespad=0.0,
        ncols=columns,
        **look,
    )


def _inches(width: float, height: float) -> str:
    return f"{width:g}:{height:.2f}"


def _landscape(_spec: dict, width: float) -> str:
    """Wide on the full text width; tall enough to read in one column."""
    return _inches(width, max(2.45, width * 0.5))


# ---------------------------------------------------------------------------
# Time
# ---------------------------------------------------------------------------

_MAX_EVENTS = 8
_MAX_EVENT_SERIES = 4


def render_events(ax, spec: dict) -> None:
    """A measured quantity over time, with what happened marked on it.

    For any record kept while the world went on: air quality through a fire,
    a river through two storms, a server through three releases. Choose over
    ``line`` when the reader has to connect a rise or a fall with its cause;
    choose ``intervention`` when ONE event is the subject and the claim is
    how much it changed.

    Keys: ``series`` (up to four, each ``label``, ``x``, ``values`` and
    optionally ``lower`` / ``upper`` for a band), ``events``
    (``[{"x": ..., "label": ...}]``, a thin line each) and ``periods``
    (``[{"from": ..., "to": ..., "label": ...}]``, a grey band each). ``x``
    is numbers, or dates written "2025-03-01"; events and periods use the
    same kind.
    """
    series = series_of(spec)
    if len(series) > _MAX_EVENT_SERIES:
        raise SpecError(
            f"{len(series)} series behind marked events is too many to follow (max "
            f"{_MAX_EVENT_SERIES}). Keep the ones the events explain, or use a 'panel' with "
            "one chart per group."
        )
    lines = []
    for i, entry in enumerate(series):
        x, dated = _times(entry.get("x"), f"series[{i}].x")
        y = numbers(entry.get("values"), f"series[{i}].values", expect=x.size)
        if i and dated != lines[0][2]:
            raise SpecError("every series needs the same kind of 'x': all numbers or all dates")
        style = series_line_style(spec, entry, i, x.size, marker=False)
        style["linewidth"] = 1.5
        name = literal(entry["label"]) if entry.get("label") else None
        if entry.get("lower") is not None or entry.get("upper") is not None:
            lower = numbers(entry.get("lower"), f"series[{i}].lower", expect=x.size)
            upper = numbers(entry.get("upper"), f"series[{i}].upper", expect=x.size)
            if np.any(lower > upper):
                raise SpecError(f"series[{i}] has 'lower' above 'upper', so its band is inside out")
            ax.fill_between(x, lower, upper, color=style["color"], alpha=0.18, linewidth=0)
        ax.plot(x, y, label=name, **style)
        lines.append((x, y, dated, name, style["color"]))
    dated = lines[0][2]
    ax.set_xlim(min(line[0][0] for line in lines), max(line[0][-1] for line in lines))

    events = _records(spec, "events", '{"x": 12, "label": "Filter changed"}')
    periods = _records(spec, "periods", '{"from": 3, "to": 9, "label": "Dry season"}')
    if len(events) + len(periods) > _MAX_EVENTS:
        raise SpecError(
            f"{len(events)} events and {len(periods)} periods are more than a reader can "
            f"connect with the line (max {_MAX_EVENTS} together). Mark the ones the text "
            "talks about."
        )
    if not events and not periods:
        raise SpecError(
            "no 'events' and no 'periods': without a mark this is a 'line' chart, so use that"
        )
    low, high = ax.get_xlim()
    marks = []
    for i, period in enumerate(periods):
        start = _moment(period.get("from"), f"periods[{i}].from", dated=dated)
        end = _moment(period.get("to"), f"periods[{i}].to", dated=dated)
        if not low <= start < end <= high:
            raise SpecError(
                f"periods[{i}] must start before it ends and lie inside the measured time"
            )
        ax.axvspan(start, end, color="#000000", alpha=0.08, linewidth=0, zorder=0)
        text = _text(period.get("label"), f"periods[{i}].label")
        marks.append({"x": (start + end) / 2, "text": text, "align": "center", "line": False})
    for i, event in enumerate(events):
        at = _moment(event.get("x"), f"events[{i}].x", dated=dated)
        if not low <= at <= high:
            raise SpecError(f"events[{i}] lies outside the measured time, so it would not be drawn")
        ax.axvline(at, color=_RULE, linewidth=0.9, zorder=1)
        text = _text(event.get("label"), f"events[{i}].label")
        marks.append({"x": at, "text": text, "align": "left", "line": True})
    if not spec.get("xlabel"):
        ax.set_xlabel(literal("Date" if dated else "Time"))
    _label_strip(ax, marks)

    if len(lines) > 1:
        if _is_narrow(ax):
            handles, names = ax.get_legend_handles_labels()
            _key(ax, handles, names, columns=2, xlabel=spec.get("xlabel"))
        else:
            _end_labels(ax, [(float(y[-1]), name or "", colour) for _, y, _, name, colour in lines])
    if dated:
        _date_axis(ax)


def render_intervention(ax, spec: dict) -> None:
    """Before and after a change, against the course expected without it.

    For a programme, a rule or a release that started on a known day. The
    earlier trend is fitted to the points before the start and carried on
    (dashed, with a band of two standard deviations for a single new
    observation), so the effect is read against where things were heading and
    not against the earlier average, which credits the programme with a fall
    that was already under way. Choose over ``events`` when that difference
    is the claim, and over a ``bar`` of before and after, which cannot show
    the trend.

    Keys: ``x`` (numbers, or dates "2025-03-01"), ``values``, ``at`` (when it
    started) and ``at_label``. ``expected`` replaces the fitted course for
    the points from ``at`` on (a control region, a model) and
    ``expected_sd`` is its spread. ``fmt`` formats the two averages.
    """
    from chart_common import number_format

    x, dated = _times(spec.get("x"), "'x'")
    y = numbers(spec.get("values"), "'values'", expect=x.size)
    at = _moment(spec.get("at"), "at", dated=dated)
    before, after = x < at, x >= at
    if int(before.sum()) < 6 or int(after.sum()) < 2:
        raise SpecError(
            f"'at' leaves {int(before.sum())} points before and {int(after.sum())} after. A "
            "trend needs at least 6 before the change and the effect at least 2 after it."
        )
    given = spec.get("expected")
    if given is not None:
        expected = numbers(given, "'expected'", expect=int(after.sum()))
        course, trend = x[after], expected
        spread = scalar_number(spec.get("expected_sd", 0), "expected_sd")
        if spread < 0:
            raise SpecError("'expected_sd' is a spread and cannot be negative")
        deviation = np.full(expected.size, spread)
    else:
        xb, yb = x[before], y[before]
        slope, level = np.polyfit(xb - xb.mean(), yb, 1)
        residual = yb - (slope * (xb - xb.mean()) + level)
        noise = math.sqrt(float(residual @ residual) / (xb.size - 2))
        lever = (x[after] - xb.mean()) ** 2 / float(((xb - xb.mean()) ** 2).sum())
        expected = slope * (x[after] - xb.mean()) + level
        course = np.array([x[0], x[-1]])
        trend = slope * (course - xb.mean()) + level
        deviation = noise * np.sqrt(1.0 + 1.0 / xb.size + lever)
    ax.fill_between(
        x[after],
        expected - 2 * deviation,
        expected + 2 * deviation,
        color="#949494",
        alpha=0.22,
        linewidth=0,
    )
    ax.plot(course, trend, color="#949494", linewidth=1.3, dashes=(4, 2), label="Expected")
    ax.plot(
        x,
        y,
        color=_BLUE,
        linewidth=1.5,
        marker="o",
        markersize=SERIES_MARKER_PT - 0.8,
        markeredgecolor="white",
        markeredgewidth=0.5,
        label="Observed",
    )
    ax.axvline(at, color=_RULE, linewidth=0.9)
    edge = 0.012 * float(x[-1] - x[0])
    ax.set_xlim(float(x[0]) - edge, float(x[-1]) + edge)
    marks = [{"x": at, "text": _text(spec.get("at_label"), "at_label"), "align": "left"}]
    _label_strip(ax, [{**mark, "line": True} for mark in marks])

    fmt = number_format(spec, "fmt", ".3g")
    seen, thought = float(y[after].mean()), float(expected.mean())
    change = ""
    if thought:
        percent = (seen - thought) / abs(thought) * 100
        digits = 1 if 0.05 <= abs(percent) < 1 else 0
        change = f" ({number(percent, f'+.{digits}f')}%)"
    band = "\nband: 2 SD each side" if deviation.any() else ""
    if _is_narrow(ax):
        handles, _ = ax.get_legend_handles_labels()
        names = [
            f"Expected, mean {number(thought, fmt)}{' (band: 2 SD)' if band else ''}",
            f"Observed, mean {number(seen, fmt)}{change}",
        ]
        _key(ax, handles, names, columns=1, xlabel=spec.get("xlabel"))
    else:
        _end_labels(
            ax,
            [
                (
                    float(expected[-1]),
                    f"Expected without it\nmean {number(thought, fmt)}{band}",
                    "#6B6B6B",
                ),
                (float(y[-1]), f"Observed\nmean {number(seen, fmt)}{change}", _BLUE),
            ],
        )
    if dated:
        _date_axis(ax)
    if not spec.get("xlabel"):
        ax.set_xlabel(literal("Date" if dated else "Time"))


# ---------------------------------------------------------------------------
# Studies with people
# ---------------------------------------------------------------------------

_LIKERT_RAMP = ("#B85C00", "#F0B46A", "#DADADA", "#86BADC", "#0173B2")


def _likert_aspect(spec: dict, width: float) -> str:
    rows = len(spec.get("categories") or []) or 4
    return _inches(width, rows * (0.36 if width >= _NARROW_IN else 0.4) + 1.0)


def render_likert(ax, spec: dict) -> None:
    """Answers on a scale, one row per question, agreement right of centre.

    For a questionnaire: every row is one question, every colour one answer,
    and the middle answer straddles the centre line, so a row that hangs
    right is agreement at a glance. Choose over ``stacked_pct``, whose bars
    all fill the frame and leave the reader comparing pieces that start at
    different places, and over a ``bar`` of mean scores, which hides a split
    room behind a harmless average.

    ``categories`` are the questions, ``series`` the answers from most
    negative to most positive, each with one count (or percentage) per
    question. ``sides`` names the two ends (default ["Disagree", "Agree"]);
    the total of each side stands at the end of its bar. ``sort`` "agree" puts the
    most agreed question first; without it the order stays as given.
    """
    from matplotlib.colors import LinearSegmentedColormap

    series = series_of(spec)
    levels = len(series)
    if not 3 <= levels <= 7:
        raise SpecError(
            f"'series' holds {levels} answers; a scale has 3 to 7, from most negative to most "
            "positive. Use 'bar' for two, and 'stacked_pct' for answers without an order."
        )
    counts = np.vstack(
        [numbers(s.get("values"), f"series[{i}].values") for i, s in enumerate(series)]
    )
    if np.any(counts < 0) or np.any(counts.sum(axis=0) <= 0):
        raise SpecError("every question needs answers: counts at or above zero, with a sum above 0")
    share = counts / counts.sum(axis=0) * 100.0
    names = labels_for(spec, share.shape[1])
    narrow = _is_narrow(ax)
    if narrow:
        names = [textwrap.fill(name, 18, break_long_words=False) for name in names]
    half = levels // 2
    negative, positive = share[:half].sum(axis=0), share[levels - half :].sum(axis=0)
    middle = share[half] if levels % 2 else np.zeros(share.shape[1])
    order = np.arange(share.shape[1])
    if _choice(spec, "sort", ("none", "agree")) == "agree":
        order = np.argsort(-positive, kind="stable")

    ramp = LinearSegmentedColormap.from_list("likert", _LIKERT_RAMP)
    colours = [ramp(i / (levels - 1)) for i in range(levels)]
    rows = np.arange(share.shape[1])
    left = -(negative + middle / 2.0)[order]
    for i, entry in enumerate(series):
        ax.barh(
            rows,
            share[i][order],
            left=left,
            height=0.68,
            color=colours[i],
            edgecolor="white",
            linewidth=0.8,
            label=literal(entry["label"]) if entry.get("label") else None,
        )
        left = left + share[i][order]
    ax.plot([0, 0], [-1.1, len(names) - 0.5], color=_RULE, linewidth=0.8)

    sides = spec.get("sides") or ["Disagree", "Agree"]
    if not isinstance(sides, list) or len(sides) != 2:
        raise SpecError('\'sides\' must be two short names, such as ["Disagree", "Agree"]')
    reach_left = float((negative + middle / 2.0).max())
    reach_right = float((positive + middle / 2.0).max())
    size = _note_pt()
    # Each total stands at the outer end of its own bar; the axis keeps room
    # for the widest one on either side, measured in type.
    width = _axes_size_pt(ax)[0]
    if _alone(ax):
        longest = max(len(line) for name in names for line in name.split("\n"))
        width = float(ax.figure.get_size_inches()[0]) * 72.0 - longest * (size + 1) * _GLYPH_EM - 20
    column = 4.0 * size * _GLYPH_EM + 6.0
    room = column / max(width - 2 * column, column) * (reach_left + reach_right)
    ax.set_xlim(-reach_left - room, reach_right + room)
    ax.set_ylim(len(names) - 0.4, -1.15)
    for way, align, side, ink, totals in (
        (-1, "right", sides[0], readable_ink(_LIKERT_RAMP[0]), negative),
        (1, "left", sides[1], readable_ink(_LIKERT_RAMP[-1]), positive),
    ):
        look = {"textcoords": "offset points", "ha": align, "va": "center", "color": ink}
        ax.annotate(_text(side, "sides"), (0, -0.8), xytext=(way * 5, 0), fontsize=size, **look)
        for row, question in enumerate(order):
            ax.annotate(
                f"{totals[question]:.0f}%",
                (way * (totals[question] + middle[question] / 2.0), row),
                xytext=(way * 4, 0),
                fontsize=size + 0.5,
                **look,
            )
    ax.set_yticks(rows, labels=[names[i] for i in order])
    ax.tick_params(axis="y", length=0)
    category_axis(ax, "y")
    # The x scale is the share of answers, in percent; every row's totals are
    # printed beside it, but the scale they share stays on the page.
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%".replace("-", "\u2212")))
    numeric_axis(ax, "x")
    ax.set_xlabel(literal(spec.get("xlabel") or "Share (%)"))
    ax.grid(visible=False)
    for side in ("left", "right", "top"):
        ax.spines[side].set_visible(False)
    handles, answers = ax.get_legend_handles_labels()
    if answers:
        _key(ax, handles, answers, columns=2 if narrow else levels)


def _t_critical(degrees: float, upper: float) -> float:
    """Upper-tail quantile of Student's t (Cornish-Fisher), good to 0.005 from 8 degrees."""
    z = NormalDist().inv_cdf(1.0 - upper)
    return (
        z
        + (z**3 + z) / (4 * degrees)
        + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * degrees**2)
        + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * degrees**3)
    )


def _power_of(n, effect: tuple[float, float] | float, design: str, alpha: float) -> np.ndarray:
    """Power of the two-sided test with ``n`` people per group (or pairs)."""
    n = np.atleast_1d(np.asarray(n, dtype=float))
    normal = NormalDist().cdf
    if isinstance(effect, tuple):
        first, second = effect
        spread = first * (1 - first) + second * (1 - second)
        shift = abs(first - second) * np.sqrt(n / spread)
        limit = NormalDist().inv_cdf(1 - alpha / 2)
        return np.array([normal(s - limit) + normal(-s - limit) for s in shift])
    paired = design == "paired"
    degrees = n - 1 if paired else 2 * n - 2
    shift = abs(effect) * np.sqrt(n if paired else n / 2)
    out = []
    for s, v in zip(shift, degrees, strict=True):
        limit = _t_critical(v, alpha / 2)
        scale = math.sqrt(1 + limit**2 / (2 * v))
        centre = limit * (1 - 1 / (4 * v))
        out.append(normal((s - centre) / scale) + normal((-s - centre) / scale))
    return np.array(out)


def render_power(ax, spec: dict) -> None:
    """The chance to detect an effect against the number of people.

    For the paragraph that justifies a sample size: one curve per effect one
    might care about, the wanted power as a line across, and the number of
    people where each curve meets it, written at the dot. Those numbers are
    computed here, never taken from the spec. Choose over a table of sample sizes when the reader
    should see what happens if fewer people come.

    ``effects`` lists the curves: ``{"label": "small", "size": 0.3}`` with
    the difference in standard deviations, or ``{"label": ..., "from": 0.30,
    "to": 0.42}`` for two shares. ``design`` is "two groups" (default) or
    "paired". ``n_range`` is the axis, people per group (pairs for
    "paired"). ``significance`` (default 0.05, two-sided), ``target``
    (default 0.8) and ``planned`` (the number really planned, marked by a
    line) are optional.
    """
    effects = _records(spec, "effects", '{"label": "medium", "size": 0.5}', required=True)
    if len(effects) > 4:
        raise SpecError(f"{len(effects)} effect sizes is too many curves to compare (max 4)")
    design = _choice(spec, "design", ("two groups", "paired"))
    alpha = scalar_number(spec.get("significance", 0.05), "significance")
    target = scalar_number(spec.get("target", 0.8), "target")
    if not 0 < alpha < 0.5 or not alpha < target < 1:
        raise SpecError("'significance' must lie in 0..0.5 and 'target' between it and 1")
    span = numbers(spec.get("n_range"), "'n_range'", expect=2)
    if not 5 <= span[0] < span[1]:
        raise SpecError("'n_range' must be [fewest, most] people per group, starting at 5 or more")

    grid = np.linspace(span[0], span[1], 300)
    narrow = _is_narrow(ax)
    ends: list[tuple[float, str, object]] = []
    for i, entry in enumerate(effects):
        name = _text(entry.get("label"), f"effects[{i}].label")
        if entry.get("size") is not None:
            effect: tuple[float, float] | float = scalar_number(entry["size"], f"effects[{i}].size")
            valid = effect != 0
        else:
            shares = (
                scalar_number(entry.get("from"), f"effects[{i}].from"),
                scalar_number(entry.get("to"), f"effects[{i}].to"),
            )
            effect = shares
            valid = all(0 < share < 1 for share in shares) and shares[0] != shares[1]
            if design == "paired":
                raise SpecError("two shares ('from', 'to') need the design \"two groups\"")
        if not valid:
            raise SpecError(
                f"effects[{i}] must be a 'size' that is not 0, or two different shares "
                "'from' and 'to' between 0 and 1"
            )
        low, high = 5, 2_000_000
        while low < high:
            middle = (low + high) // 2
            if _power_of(middle, effect, design, alpha)[0] >= target:
                high = middle
            else:
                low = middle + 1
        style = series_line_style(spec, entry, i, grid.size, marker=False)
        curve = _power_of(grid, effect, design, alpha)
        reached = span[0] <= low <= span[1]
        if not reached:
            name += f"\nneeds {low:,}"
        ax.plot(grid, curve, label=name.replace("\n", ", "), **style)
        ends.append((float(curve[-1]), name, style["color"]))
        if reached:
            ax.plot(
                [low], [target], "o", color=style["color"], markersize=6, markeredgecolor="white"
            )
            # Under and right of its dot no rising curve can run.
            ax.annotate(
                f"{low:,}",
                (low, target),
                xytext=(5, -4),
                textcoords="offset points",
                va="top",
                fontsize=_note_pt() + (0.5 if narrow else 2.0),
                fontweight="bold",
                color=readable_ink(style["color"]),
            )
    ax.axhline(target, color="#9AA3AD", linewidth=0.7, zorder=1)
    ax.set_xlim(float(span[0]), float(span[1]))
    ax.set_ylim(0, 1.02)
    from matplotlib.ticker import PercentFormatter

    # The wanted power is a number the reader looks for, so it is on the axis.
    ax.set_yticks([0.0, *(t for t in (0.5, target, 1.0) if t == target or abs(t - target) > 0.12)])
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    if spec.get("planned") is not None:
        planned = scalar_number(spec["planned"], "planned")
        if not span[0] <= planned <= span[1]:
            raise SpecError("'planned' lies outside 'n_range', so it would not be drawn")
        ax.axvline(planned, color=_RULE, linewidth=1.2, zorder=1)
        text = f"Planned: {planned:,.0f}"
        _label_strip(ax, [{"x": planned, "text": text, "align": "left", "line": True}])
    ax.set_xlabel("Pairs" if design == "paired" else "People per group")
    ax.set_ylabel("Chance to detect\nthe effect (power)")
    if narrow:
        handles, names = ax.get_legend_handles_labels()
        _key(ax, handles, names, columns=1, xlabel=ax.get_xlabel())
    else:
        _end_labels(ax, ends)


def _wrapped(text: str, room_in: float, size: float) -> list[str]:
    """``text`` in rows no wider than the room; a single longer word stays whole."""
    rows: list[str] = []
    for word in text.split():
        if rows and _wide_pt([f"{rows[-1]} {word}"], size) <= room_in * 72.0:
            rows[-1] += f" {word}"
        else:
            rows.append(word)
    return rows or [text]


def _flow_columns(spec: dict) -> tuple[list[dict], list[dict]]:
    """The trunk and the arms, with every head count checked against the next."""
    shape = '{"label": "Assessed", "n": 620, "out": [{"label": "Not eligible", "n": 98}]}'

    def checked(steps: list[dict], where: str) -> list[dict]:
        previous = None
        done = []
        for i, step in enumerate(steps):
            spot = f"{where}[{i}]"
            people = scalar_number(step.get("n"), f"{spot}.n")
            left = [
                (
                    _text(reason.get("label"), f"{spot}.out[{k}].label"),
                    scalar_number(reason.get("n"), f"{spot}.out[{k}].n"),
                )
                for k, reason in enumerate(_records(step, "out", '{"label": "Moved", "n": 4}'))
            ]
            if previous is not None and previous != people:
                raise SpecError(
                    f"{spot}.n is {people:g}, but the step before it leaves {previous:g} people "
                    "after those in 'out'. The numbers of a study flow must add up: correct "
                    "one, or name the missing people in 'out'."
                )
            previous = people - sum(n for _, n in left)
            if previous < 0:
                raise SpecError(f"{spot}.out counts more people than the {people:g} who were there")
            done.append(
                {
                    "label": _text(step.get("label"), f"{spot}.label"),
                    "n": people,
                    "out": left,
                    "rest": previous,
                }
            )
        return done

    trunk = checked(_records(spec, "steps", shape, required=True), "steps")
    arms = []
    for i, arm in enumerate(_records(spec, "arms", f'{{"steps": [{shape}]}}')):
        arms.append(checked(_records(arm, "steps", shape, required=True), f"arms[{i}].steps"))
    if len(arms) == 1 or len(arms) > 4:
        raise SpecError(f"'arms' has {len(arms)} groups; a study splits into 2 to 4 of them")
    if arms:
        started = sum(arm[0]["n"] for arm in arms)
        if started != trunk[-1]["rest"]:
            raise SpecError(
                f"the groups start with {started:g} people together, but {trunk[-1]['rest']:g} "
                "were left to divide. Correct a number, or name the missing people in 'out'."
            )
    return trunk, arms


def _flow_layout(trunk: list[dict], arms: list[list[dict]], width: float, size: float) -> dict:
    """Boxes, arrows and leavers in inches, y growing downward from 0.

    A box is as wide as its longest line, and all boxes of the trunk (or of
    the arms) share one width. A column too narrow for leavers beside its
    middle hangs its arrow at the left edge and gives them the whole width.
    """
    line = size * 1.28 / 72.0
    # Air goes before letters do: at the smallest type the boxes stand closer.
    air = min(max((size - 7.5) / 1.5, 0.0), 1.0)
    pad, side_pad = 0.045 + 0.025 * air, 0.03 + 0.01 * air
    plan: dict = {"boxes": [], "arrows": [], "leavers": [], "splits": []}

    def long(rows: list[str], font: float) -> float:
        return (max(_wide_pt(rows[1:] or rows, font), _wide_pt(rows[:1], font, bold=True))) / 72.0

    def rows_of(step: dict, room: float) -> list[str]:
        return [*_wrapped(step["label"], room - 0.2, size), f"n = {step['n']:,.0f}"]

    def leavers_of(step: dict, room: float) -> list[str]:
        """The total first, in bold, then a row for each reason."""
        out = step["out"]
        if not out:
            return []
        if len(out) == 1:
            return _wrapped(f"{out[0][1]:,.0f} {out[0][0]}", room - 0.14, size - 0.5)
        found = _wrapped(f"{sum(n for _, n in out):,.0f} left out", room - 0.14, size - 0.5)
        for label, n in out:
            found += _wrapped(f"{n:,.0f} {label}", room - 0.14, size - 0.5)
        return found

    def gap_for(count: int) -> float:
        return count * line + 2 * side_pad + 0.12 + 0.08 * air if count else 0.18 + 0.06 * air

    def leave(at: float, y: float, rows: list[str], bold: bool) -> None:
        tall = len(rows) * line + 2 * side_pad
        plan["leavers"].append((at, y, long(rows, size - 0.5) + 0.14, tall, rows, bold))

    reach = 0.13 if arms and width / len(arms) < 1.2 else 0.2
    plan["reach"] = reach
    texts = [rows_of(step, min(width, 3.4)) for step in trunk]
    box = min(max(long(rows, size) for rows in texts) + 0.24, width)
    centre = width / 2.0
    y = 0.02
    for i, (step, rows) in enumerate(zip(trunk, texts, strict=True)):
        height = len(rows) * line + 2 * pad
        last = i == len(trunk) - 1
        plan["boxes"].append((centre, y, box, height, rows, last and not arms))
        y += height
        if last and not arms and not step["out"]:
            break
        out = leavers_of(step, width / 2.0 - 0.24)
        gap = gap_for(len(out))
        if out:
            leave(centre, y + gap / 2.0, out, len(step["out"]) > 1)
        if last and arms:
            plan["splits"].append((centre, y, y + gap))
        else:
            plan["arrows"].append((centre, y, y + gap))
        y += gap
    if not arms:
        plan["height"] = y + 0.02
        return plan

    column = width / len(arms)
    middles = [column * (i + 0.5) for i in range(len(arms))]
    tight = column < 2.4
    every = [rows_of(step, column - 0.12) for arm in arms for step in arm]
    box = min(max(long(rows, size) for rows in every) + 0.24, column - 0.12)
    # Where the arrow of a column runs, and what is left beside it for leavers.
    stems = [m - box / 2.0 + 0.08 for m in middles] if tight else middles
    beside = column / 2.0 + box / 2.0 - 0.08 - reach - 0.04 if tight else column / 2.0 - 0.26
    drop = 0.2
    plan["split_y"] = (y, y + drop, middles)
    y += drop
    for row in range(max(len(arm) for arm in arms)):
        here = [(i, arm[row], row + 1 < len(arm)) for i, arm in enumerate(arms) if row < len(arm)]
        texts = [rows_of(step, column - 0.12) for _, step, _ in here]
        height = max(len(rows) for rows in texts) * line + 2 * pad
        outs = [leavers_of(step, beside) for _, step, _ in here]
        gap = gap_for(max(len(out) for out in outs))
        for (i, step, goes_on), rows, out in zip(here, texts, outs, strict=True):
            plan["boxes"].append((middles[i], y, box, height, rows, not goes_on))
            if goes_on:
                plan["arrows"].append((stems[i], y + height, y + height + gap))
            if out:
                leave(stems[i], y + height + gap / 2.0, out, len(step["out"]) > 1)
        y += height + (gap if any(on for *_, on in here) or any(outs) else 0.0)
    plan["height"] = y + 0.02
    return plan


def _flow_aspect(spec: dict, width: float) -> str:
    try:
        trunk, arms = _flow_columns(spec)
    except SpecError:
        return "4:3"  # the renderer refuses it with the reason
    return _sheet_aspect(spec, width, _flow_layout(trunk, arms, width - 0.15, 9.0)["height"])


def _sheet(ax, spec: dict) -> tuple[float, float]:
    """Inches a drawing without axes may use: the whole canvas, or its cell."""
    if _alone(ax):
        # The axes box before layout still holds room for tick labels this
        # chart does not have.
        width, height = ax.figure.get_size_inches()
        return float(width) - 0.15, float(height) - (0.45 if spec.get("show_title") else 0.12)
    width_pt, height_pt = _axes_size_pt(ax)
    return width_pt / 72.0, height_pt / 72.0


def _sheet_aspect(spec: dict, width: float, used: float) -> str:
    """The canvas such a drawing wants, with room for its title where one is drawn."""
    return _inches(width, used + (0.48 if spec.get("show_title") else 0.15))


def _lay_sheet(ax, width: float, height: float, used: float) -> None:
    """Axes in inches, y downward, with what is not used shared above and below."""
    slack = height - used
    ax.set_xlim(0, width)
    ax.set_ylim(height - slack / 2.0, -slack / 2.0)
    ax.set_axis_off()


def _too_tall(needed: float, height: float, alone: bool, what: str) -> SpecError:
    way = (
        "Leave out 'aspect' (the figure then takes the height it needs)"
        if alone
        else "Give the whole figure a taller 'aspect', such as \"4:3\""
    )
    return SpecError(
        f"{what} needs {needed:.1f} in of height and has {height:.1f}. {way}, or shorten the labels."
    )


def render_study_flow(ax, spec: dict) -> None:
    """Who took part, who left and why, from the first contact to the analysis.

    The figure every trial report opens with. Each box is a stage with its
    head count, those who leave stand in a box beside the arrow, their total
    (computed) before the reasons, and the counts must add up from box to box
    or the spec is refused. Only the last stage is tinted. Choose
    over ``funnel``, which shows how fast people are lost and not why, and
    cannot split into groups.

    ``steps`` is the common part: ``{"label", "n", "out": [{"label",
    "n"}]}``. ``arms`` (2 to 4, optional) are the groups after the split,
    each with its own ``steps``.
    """
    trunk, arms = _flow_columns(spec)
    width, height = _sheet(ax, spec)
    size = 9.0
    plan = _flow_layout(trunk, arms, width, size)
    while plan["height"] > height and size > 7.5:
        size -= 0.25
        plan = _flow_layout(trunk, arms, width, size)
    if plan["height"] > height * 1.02:
        raise _too_tall(plan["height"], height, _alone(ax), "the flow")
    _lay_sheet(ax, width, height, plan["height"])

    from matplotlib.patches import FancyBboxPatch

    line = size * 1.28 / 72.0
    arrow = {"arrowstyle": "-|>", "color": _NOTE, "linewidth": 0.9, "shrinkA": 0, "shrinkB": 0}

    def frame(left: float, top: float, wide: float, tall: float, fill: str, edge: str) -> None:
        ax.add_patch(
            FancyBboxPatch(
                (left, top),
                wide,
                tall,
                boxstyle="round,pad=0,rounding_size=0.04",
                facecolor=fill,
                edgecolor=edge,
                linewidth=0.8,
            )
        )

    for centre, top, box, tall, text, final in plan["boxes"]:
        fill, edge = (_BLUE_TINT, _BLUE) if final else ("white", "#9AA3AD")
        frame(centre - box / 2.0, top, box, tall, fill, edge)
        start = top + tall / 2.0 - (len(text) - 1) * line / 2.0
        for i, row in enumerate(text):
            ax.text(
                centre,
                start + i * line,
                row,
                ha="center",
                va="center",
                fontsize=size,
                fontweight="bold" if i == len(text) - 1 else "normal",
                color="black",
            )
    for centre, top, bottom in plan["arrows"]:
        ax.annotate("", (centre, bottom), (centre, top), arrowprops=arrow)
    for centre, top, bottom in plan["splits"]:
        ax.plot([centre, centre], [top, bottom], color=_NOTE, linewidth=0.9)
    if "split_y" in plan:
        top, bottom, centres = plan["split_y"]
        ax.plot([centres[0], centres[-1]], [top, top], color=_NOTE, linewidth=0.9)
        for centre in centres:
            ax.annotate("", (centre, bottom), (centre, top), arrowprops=arrow)
    reach = plan["reach"]
    for stem, middle, wide, tall, text, bold in plan["leavers"]:
        ax.annotate("", (stem + reach, middle), (stem, middle), arrowprops=arrow)
        frame(stem + reach, middle - tall / 2.0, wide, tall, "#F2F3F5", "none")
        start = middle - (len(text) - 1) * line / 2.0
        for i, row in enumerate(text):
            ax.text(
                stem + reach + 0.07,
                start + i * line,
                row,
                ha="left",
                va="center",
                fontsize=size - 0.5 if size >= 8.0 else 7.5,
                fontweight="bold" if bold and i == 0 else "normal",
                color=_RULE,
            )


_MAX_SCREENS = 8


def _screens(spec: dict) -> list[dict]:
    shape = '{"label": "Fixation", "text": "+", "time": "500 ms"}'
    found = []
    for i, entry in enumerate(_records(spec, "screens", shape, required=True)):
        spot = f"screens[{i}]"
        versions = _records(entry, "versions", '{"text": "lamp", "label": "seen before"}')
        if versions and entry.get("text") is not None:
            raise SpecError(f"{spot} has 'text' and 'versions'; the text belongs in each version")
        if len(versions) == 1 or len(versions) > 3:
            raise SpecError(f"{spot}.versions holds {len(versions)}; it takes 2 or 3")
        shown = []
        for k, version in enumerate(versions or [entry]):
            words = version.get("text", "")
            if not isinstance(words, str):
                raise SpecError(f"the text on {spot} must be a string, got {words!r}")
            name = _text(version.get("label"), f"{spot}.versions[{k}].label") if versions else ""
            shown.append((literal(words), name))
        found.append(
            {
                "label": _text(entry.get("label"), f"{spot}.label"),
                "time": _text(entry.get("time"), f"{spot}.time"),
                "shown": shown,
            }
        )
    if not 2 <= len(found) <= _MAX_SCREENS:
        raise SpecError(
            f"'screens' holds {len(found)}; a trial is drawn with 2 to {_MAX_SCREENS}. Leave out "
            "the ones where nothing happens, or join them."
        )
    return found


def _course_layout(screens: list[dict], width: float, size: float) -> dict:
    """Rows of screens in inches: names above, a time arrow with durations below."""
    line = size * 1.25 / 72.0
    gap = 0.16
    fits = max(1, int((width + gap) / (0.92 + gap)))
    count = -(-len(screens) // -(-len(screens) // fits))
    wide = min((width - 0.16 - gap * (count - 1)) / count, 1.35)
    tall = wide * 0.66
    left = 0.02 + (width - 0.16 - count * wide - gap * (count - 1)) / 2.0
    plan: dict = {"boxes": [], "words": [], "arrows": [], "ticks": []}
    y = 0.02
    for first in range(0, len(screens), count):
        row = screens[first : first + count]
        names = [_wrapped(screen["label"], wide + gap - 0.06, size) for screen in row]
        times = [_wrapped(screen["time"], wide + gap - 0.06, size) for screen in row]
        foot = [line if screen["shown"][0][1] else 0.0 for screen in row]
        stacks = [
            len(screen["shown"]) * (tall + f) + 0.05 * (len(screen["shown"]) - 1)
            for screen, f in zip(row, foot, strict=True)
        ]
        head, stack = max(map(len, names)) * line + 0.05, max(stacks)
        base = y + head + stack + 0.1
        for i, screen in enumerate(row):
            middle = left + i * (wide + gap) + wide / 2.0
            top = y + head + (stack - stacks[i]) / 2.0
            plan["words"].append((middle, top - 0.05 - len(names[i]) * line, names[i], "name"))
            for words, version in screen["shown"]:
                plan["boxes"].append((middle - wide / 2.0, top, words, first + i))
                if version:
                    plan["words"].append((middle, top + tall, [version], "version"))
                top += tall + foot[i] + 0.05
            plan["ticks"].append((middle, base))
            plan["words"].append((middle, base + 0.06, times[i], "time"))
        end = left + len(row) * (wide + gap) - gap + 0.12
        plan["arrows"].append((left, end, base))
        y = base + 0.06 + max(map(len, times)) * line + 0.16
    plan.update(height=y - 0.12, wide=wide, tall=tall, line=line)
    return plan


def _course_aspect(spec: dict, width: float) -> str:
    try:
        plan = _course_layout(_screens(spec), width - 0.15, 9.0 if width >= _NARROW_IN else 8.0)
    except SpecError:
        return "3:1"  # the renderer refuses it with the reason
    return _sheet_aspect(spec, width, plan["height"])


def render_trial_course(ax, spec: dict) -> None:
    """The screens of one trial in the order people saw them, with durations.

    For an experiment with people: what appeared, for how long, and where the
    conditions differ. Every psychology and usability paper explains its task
    with it. Choose over ``timeline``, which draws spans to scale and cannot
    show what was on the screen, and over a paragraph the reader has to picture.

    ``screens`` lists them: ``{"label": "Fixation", "text": "+", "time":
    "500 ms"}``, with "" as text for an empty one and any words as ``time``
    ("until a key is pressed"). Where the conditions differ a screen has
    ``versions`` in place of ``text``: ``[{"text": "lamp", "label": "seen
    before"}, {"text": "stone", "label": "new"}]``. ``highlight`` names the
    screen the claim is about.
    """
    from matplotlib.patches import FancyBboxPatch

    screens = _screens(spec)
    chosen = spec.get("highlight")
    if chosen is not None and literal(str(chosen)) not in [s["label"] for s in screens]:
        raise SpecError(f"'highlight' is {chosen!r}, which is the 'label' of no screen")
    width, height = _sheet(ax, spec)
    size = 9.0 if width >= _NARROW_IN - 0.2 else 8.0
    plan = _course_layout(screens, width, size)
    if plan["height"] > height * 1.03:
        raise _too_tall(plan["height"], height, _alone(ax), "the course of the trial")
    _lay_sheet(ax, width, height, plan["height"])
    wide, tall, line = plan["wide"], plan["tall"], plan["line"]
    for x, y, words, which in plan["boxes"]:
        mine = chosen is not None and screens[which]["label"] == literal(str(chosen))
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                wide,
                tall,
                boxstyle="round,pad=0,rounding_size=0.04",
                facecolor=_BLUE_TINT if mine else "white",
                edgecolor=_BLUE if mine else "#9AA3AD",
                linewidth=1.1 if mine else 0.9,
            )
        )
        if not words.strip():
            continue
        point = size + 5.0 if len(words) <= 2 else size
        rows = _wrapped(words, wide - 0.12, point)
        if len(rows) * line > tall - 0.08 or _wide_pt(rows, point) > (wide - 0.04) * 72.0:
            raise SpecError(
                f"the text {words[:30]!r} does not fit on its screen. Show the few words people "
                "react to; the full wording belongs in the caption."
            )
        start = y + tall / 2.0 - (len(rows) - 1) * line / 2.0
        for i, row in enumerate(rows):
            ax.text(x + wide / 2.0, start + i * line, row, ha="center", va="center", fontsize=point)
    look = {
        "name": {"color": "black"},
        "version": {"color": _NOTE, "fontstyle": "italic"},
        "time": {"color": _NOTE},
    }
    for x, y, rows, kind in plan["words"]:
        for i, row in enumerate(rows):
            ax.text(
                x, y + (i + 0.5) * line, row, ha="center", va="center", fontsize=size, **look[kind]
            )
    arrow = {"arrowstyle": "-|>", "color": _NOTE, "linewidth": 0.9, "shrinkA": 0, "shrinkB": 0}
    for start, end, y in plan["arrows"]:
        ax.annotate("", (end, y), (start, y), arrowprops=arrow)
    for x, y in plan["ticks"]:
        ax.plot([x, x], [y - 0.03, y + 0.03], color=_NOTE, linewidth=0.9)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

_MAX_STUDIES = 25


def _pool(effect: np.ndarray, spread: np.ndarray, model: str) -> dict:
    """Inverse-variance pooling: DerSimonian and Laird's random effects, or one common effect."""
    weight = 1.0 / spread**2
    common = float((weight * effect).sum() / weight.sum())
    q = float((weight * (effect - common) ** 2).sum())
    freedom = effect.size - 1
    scale = float(weight.sum() - (weight**2).sum() / weight.sum())
    between = max(0.0, (q - freedom) / scale)
    if model == "random":
        weight = 1.0 / (spread**2 + between)
    return {
        "effect": float((weight * effect).sum() / weight.sum()),
        "spread": float(1.0 / math.sqrt(weight.sum())),
        "share": weight / weight.sum(),
        "differ": max(0.0, (q - freedom) / q) if q > 0 else 0.0,
    }


def _pooled_aspect(spec: dict, width: float) -> str:
    rows = len(spec.get("studies") or []) + (4 if spec.get("sides") else 3)
    return _inches(width, 0.235 * rows + 0.8)


def render_pooled(ax, spec: dict) -> None:
    """Several studies of one question, and the value they give together.

    The figure of a review that pools its studies: a square per study, as
    large as its weight, with its interval, and the pooled value as a diamond
    as wide as its own interval. Weights, the diamond and I² (how much of the
    spread between the studies is more than chance) are computed here. Choose
    over ``forest``, which shows effects side by side and never adds them up.

    ``studies`` is ``[{"label": "Lyon 2014", "value": 0.31, "lower": 0.05,
    "upper": 0.57}]``, each interval of ``level`` percent (default 95).
    ``logx`` true is for ratios (odds, risk, hazard): they are pooled as
    logarithms and drawn on a log axis. ``model`` is "random" (default, the
    studies may truly differ) or "fixed". ``null_line`` is the value of no
    effect (default 0, or 1 for ratios), ``sides`` names the two directions,
    and ``fmt`` is the format of the numbers.
    """
    from chart_common import number_format, number_option
    from matplotlib.patches import Polygon

    studies = _records(
        spec, "studies", '{"label": "Lyon 2014", "value": 0.3, "lower": 0.1, "upper": 0.5}',
        required=True,
    )  # fmt: skip
    if not 2 <= len(studies) <= _MAX_STUDIES:
        raise SpecError(
            f"'studies' holds {len(studies)}; pooling takes 2 to {_MAX_STUDIES} in one figure. Put "
            "longer lists in a table and draw one row per group of studies."
        )
    ratio = flag(spec, "logx")
    names, rows = [], []
    for i, study in enumerate(studies):
        names.append(_text(study.get("label"), f"studies[{i}].label"))
        low, value, high = (
            scalar_number(study.get(key), f"studies[{i}].{key}")
            for key in ("lower", "value", "upper")
        )
        if not low < high or not low <= value <= high:
            raise SpecError(f"studies[{i}] needs 'value' between a 'lower' and a higher 'upper'")
        if ratio and low <= 0:
            raise SpecError(f"studies[{i}] has a ratio at or below 0, which has no logarithm")
        rows.append((low, value, high))
    level = scalar_number(spec.get("level", 95), "level")
    if not 50 <= level < 100:
        raise SpecError(f"'level' is a percentage from 50 to under 100, got {level:g}")
    z = NormalDist().inv_cdf(0.5 + level / 200)
    given = np.array(rows)
    work = np.log(given) if ratio else given
    model = _choice(spec, "model", ("random", "fixed"))
    whole = _pool(work[:, 1], (work[:, 2] - work[:, 0]) / (2 * z), model)
    ends = [whole["effect"] + way * z * whole["spread"] for way in (-1, 0, 1)]
    ends = [math.exp(v) for v in ends] if ratio else ends

    if ratio:
        ax.set_xscale("log")
    grey, n = "#7A828C", len(names)
    y = np.arange(n)
    last = n + 0.35
    null = number_option(spec, "null_line", 1.0 if ratio else 0.0)
    if ratio and null <= 0:
        raise SpecError(f"'null_line' is {null:g}; a ratio of no effect is above 0, usually 1")
    top = -0.6 if spec.get("sides") is None else -2.3
    ax.plot([null, null], [top, last + 0.55], color=_RULE, linewidth=0.9, zorder=1)
    ax.plot([ends[1]] * 2, [-0.6, last], color=_BLUE, linewidth=0.9, dashes=(2, 2), zorder=1)
    ax.hlines(y, given[:, 0], given[:, 2], color=grey, linewidth=1.3, zorder=2)
    area = 14 + 90 * whole["share"] / float(whole["share"].max())
    ax.scatter(given[:, 1], y, s=area, marker="s", color=grey, edgecolors="none", zorder=3)
    ax.add_patch(
        Polygon(
            [(ends[0], last), (ends[1], last - 0.32), (ends[2], last), (ends[1], last + 0.32)],
            facecolor=_BLUE,
            edgecolor="none",
            zorder=4,
        )
    )
    # Every interval is shown to its end, on the scale it was pooled on.
    floor = math.log(null) if ratio else null
    low, high = min(float(work.min()), floor), max(float(work.max()), floor)
    air = 0.04 * (high - low)
    limits = (low - air, high + air)
    ax.set_xlim([math.exp(v) for v in limits] if ratio else limits)
    if ratio:
        from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

        low, high = ax.get_xlim()
        steps = [s * 10.0**p for p in range(-4, 5) for s in (1, 2, 5) if low <= s * 10.0**p <= high]
        if len(steps) > 7:
            steps = [s for s in steps if abs(math.log10(s) % 1) < 1e-9]
        if len(steps) > 1:
            ax.xaxis.set_major_locator(FixedLocator(steps))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: number(v, "g")))
            ax.xaxis.set_minor_locator(NullLocator())
    ax.set_yticks([*y, last], labels=[*names, "All studies"])
    ax.get_yticklabels()[-1].set(fontweight="bold", color=readable_ink(_BLUE))
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.grid(visible=False)

    size = _note_pt()
    fmt = number_format(spec, "fmt", ".2f")
    narrow = _is_narrow(ax)

    def beside(at: float, words: str, shift: float, **look) -> None:
        ax.annotate(
            words,
            (1.0, at),
            xycoords=("axes fraction", "data"),
            xytext=(shift, 0),
            textcoords="offset points",
            va="center",
            fontsize=size,
            annotation_clip=False,
            **look,
        )

    said = [f"{number(v, fmt)} [{number(a, fmt)}, {number(b, fmt)}]" for a, v, b in (*rows, ends)]
    head = f"Value [{level:g}% interval]"
    column = 8 + max(_wide_pt(said, size, bold=True), _wide_pt([head], size))
    bold = {"fontweight": "bold", "color": readable_ink(_BLUE)}
    beside(-1.05, head, column, ha="right", color=_NOTE)
    for at, words in zip([*y, last], said, strict=True):
        beside(at, words, column, ha="right", **(bold if at == last else {"color": _RULE}))
    if not narrow:
        # In one column the size of the squares says it alone.
        edge = column + 14 + _wide_pt(["Weight"], size)
        beside(-1.05, "Weight", edge, ha="right", color=_NOTE)
        for at, share in zip(y, whole["share"], strict=True):
            beside(at, f"{share * 100:.0f}%", edge, ha="right", color=_RULE)
    tick = float(ax.get_yticklabels()[0].get_fontsize())
    ax.annotate(
        f"Differences between the studies: I² = {whole['differ'] * 100:.0f}%",
        (0, last + 1.15),
        xycoords=("axes fraction", "data"),
        xytext=(-_wide_pt(names, tick) - 5, 0),
        textcoords="offset points",
        va="center",
        fontsize=size,
        color=_NOTE,
        annotation_clip=False,
    )
    sides = spec.get("sides")
    # The two directions stand in a row of their own: wherever the line of no
    # effect lies, neither runs into the heads of the columns.
    ax.set_ylim(last + 1.75, -1.5 if sides is None else -2.4)
    if sides is not None:
        if not isinstance(sides, list) or len(sides) != 2:
            raise SpecError('\'sides\' must be two short names, such as ["worse", "better"]')
        for way, words in ((-1, f"\N{LEFTWARDS ARROW} {_text(sides[0], 'sides')}"),
                           (1, f"{_text(sides[1], 'sides')} \N{RIGHTWARDS ARROW}")):  # fmt: skip
            ax.annotate(
                words,
                (null, -1.95),
                xytext=(way * 5, 0),
                textcoords="offset points",
                ha="right" if way < 0 else "left",
                va="center",
                fontsize=size,
                color=_NOTE,
            )


_MAX_OPTIONS = 24


def _spec_curve_options(spec: dict) -> int:
    total = 0
    for group in spec.get("choices") or []:
        if isinstance(group, dict) and isinstance(group.get("options"), list):
            total += len(set(map(str, group["options"])))
    return total


def _spec_curve_aspect(spec: dict, width: float) -> str:
    heads = len(spec.get("choices") or []) if width < _NARROW_IN else 0
    return _inches(width, 2.6 + 0.155 * max(4, _spec_curve_options(spec) + heads))


def render_spec_curve(ax, spec: dict) -> None:
    """One effect under every reasonable way of analysing it, sorted.

    For the reviewer who asks whether the result hangs on one choice. Above:
    every analysis' estimate with its interval, smallest to largest, in
    colour where the interval leaves out ``reference``. Below: which choices
    made it, one row per option. Choose over ``forest`` when the rows would
    be combinations of the same few choices, and over a table of robustness
    checks, which shows the ones that were picked.

    ``values``, ``lower`` and ``upper`` hold one entry per analysis.
    ``choices`` says how each was made: ``[{"label": "Outcome", "options":
    ["score", "grade", "score", ...]}]``, with one option per analysis.
    ``main`` (counted from 0, in the order given) marks the analysis the
    paper reports. ``reference`` is the value of no effect (default 0).
    ``error_label`` names the interval in the key ("95% interval").
    """
    estimate = numbers(spec.get("values"), "'values'")
    n = estimate.size
    lower = numbers(spec.get("lower"), "'lower'", expect=n)
    upper = numbers(spec.get("upper"), "'upper'", expect=n)
    if np.any(lower > estimate) or np.any(upper < estimate):
        raise SpecError("every 'values' entry must lie between its 'lower' and its 'upper'")
    if n < 8:
        raise SpecError(f"{n} analyses are few enough to name: use 'forest', one row each")
    reference = scalar_number(spec.get("reference", 0), "reference")
    order = np.argsort(estimate, kind="stable")
    clear = ((lower > reference) | (upper < reference))[order]
    main = spec.get("main")
    if main is not None:
        main = int(scalar_number(main, "main"))
        if not 0 <= main < n:
            raise SpecError(f"'main' is {main}; the analyses are counted from 0 to {n - 1}")

    rows = []
    for g, group in enumerate(
        _records(spec, "choices", '{"label": "Outcome", "options": [...]}', required=True)
    ):
        title = _text(group.get("label"), f"choices[{g}].label")
        options = group.get("options")
        if not isinstance(options, list) or len(options) != n:
            got = len(options) if isinstance(options, list) else type_name(options)
            raise SpecError(f"choices[{g}].options needs one entry per analysis ({n}), got {got}")
        names = list(dict.fromkeys(_text(option, f"choices[{g}].options") for option in options))
        chosen = np.array([literal(str(option).strip()) for option in options])
        rows.append((title, [(name, chosen[order] == name) for name in names]))
    total = sum(len(options) for _, options in rows)
    if total > _MAX_OPTIONS:
        raise SpecError(
            f"{total} options are more rows than can be read (max {_MAX_OPTIONS}). Leave out "
            "the choices that change nothing and say so in the text."
        )

    ax.set_axis_off()
    size = _note_pt()
    _, height = _axes_size_pt(ax)
    # In one column the names of the decisions take a row of their own.
    options_pt = _wide_pt([name for _, options in rows for name, _ in options], size)
    titles_pt = _wide_pt([title for title, _ in rows], size, bold=True)
    own_row = _is_narrow(ax) or options_pt + titles_pt > 170
    reach = 6.0 + (max(options_pt, titles_pt) if own_row else options_pt + 14.0 + titles_pt)
    heads: list[tuple[float, str]] = []
    rules: list[float] = []
    lines = total + 0.6 * (len(rows) - 1) + (len(rows) if own_row else 0)
    needed = lines * size * 1.22
    share = min(max(needed / height, 0.3), 0.66)
    if share * height < 0.98 * lines * size:
        raise SpecError(
            f"{total} options in {len(rows)} choices do not fit under a plot this low. "
            + (
                "A card cannot be taller: keep the one or two choices that matter most, "
                "or show a few of the analyses with 'forest'."
                if getattr(ax.figure, "aii_card", False)
                else "Leave out 'aspect': the figure then takes the height it needs."
                if _alone(ax)
                else "Give the whole figure a taller 'aspect', such as \"4:3\"."
            )
        )
    top = ax.inset_axes((0, share + 0.05, 1, 0.95 - share))
    grid = ax.inset_axes((0, 0, 1, share), sharex=top)
    # The x positions are analysis indices after sorting by estimate, not a
    # quantity scale; the choice names below are rows on the y side.
    category_axis(top, "x")
    category_axis(grid, "x")
    category_axis(grid, "y")
    x = np.arange(n)
    grey = "#949494"
    said = spec.get("error_label")
    interval = "Interval" if said is None else _text(said, "error_label")
    for mask, colour, name in ((~clear, grey, "includes"), (clear, _BLUE, "leaves out")):
        if mask.any():
            top.vlines(
                x[mask], lower[order][mask], upper[order][mask], color=colour, alpha=0.45, lw=1.4
            )
            top.scatter(
                x[mask],
                estimate[order][mask],
                s=9,
                color=colour,
                zorder=3,
                label=f"{interval} {name} {number(reference)} ({int(mask.sum())} of {n})",
            )
    top.axhline(reference, color=_RULE, linewidth=0.9, zorder=1)
    top.spines["bottom"].set_visible(False)
    top.tick_params(labelbottom=False, length=0, axis="x")
    if spec.get("ylabel"):
        top.set_ylabel(literal(spec["ylabel"]))
        ax.set_ylabel("")
    if main is not None:
        at = int(np.flatnonzero(order == main)[0])
        for part in (top, grid):
            part.axvspan(at - 0.5, at + 0.5, color=_AMBER, alpha=0.3, linewidth=0, zorder=0)
        top.scatter([at], [estimate[main]], s=30, color=_AMBER, edgecolors="white", zorder=4)
        top.set_xlim(-0.8, n - 0.2)
        _label_strip(
            top,
            [{"x": at, "text": "Reported analysis", "align": "center", "line": False}],
            height=height * 0.9,
            host=ax,
        )
    top.set_xlim(-0.8, n - 0.2)
    handles, keys = top.get_legend_handles_labels()
    _key(ax, handles, keys, columns=1 if _is_narrow(ax) else 2)

    y = 0.0
    ticks, names = [], []
    for g, (title, options) in enumerate(rows):
        if g:
            y += 0.6
        if own_row:
            heads.append((y, title))
            y += 1.0
        elif g:
            rules.append(y - 0.8)
        if not own_row:
            heads.append((y, title))
        for name, used in options:
            grid.vlines(x[used & clear], y - 0.34, y + 0.34, color=_BLUE, lw=1.5)
            grid.vlines(x[used & ~clear], y - 0.34, y + 0.34, color=grey, lw=1.5)
            ticks.append(y)
            names.append(name)
            y += 1.0
    grid.set_ylim(y - 0.4, -0.6)
    grid.set_yticks(ticks, labels=names, fontsize=size)
    grid.tick_params(axis="both", length=0, labelbottom=False)
    # The decision stands alone in bold at the far left, its options beside it.
    for level, title in heads:
        grid.annotate(
            title,
            (0, level),
            xycoords=("axes fraction", "data"),
            xytext=(-reach, 0),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=size,
            fontweight="bold",
            color=_RULE,
            annotation_clip=False,
        )
    for level in rules:
        look = {"color": "#D0D4D9", "linewidth": 0.6}
        grid.axhline(level, zorder=0, **look)
        grid.annotate(
            "",
            (0, level),
            xycoords=("axes fraction", "data"),
            xytext=(-reach, 0),
            textcoords="offset points",
            arrowprops={"arrowstyle": "-", "shrinkA": 0, "shrinkB": 0, **look},
            annotation_clip=False,
        )
    grid.grid(visible=False)
    for spine in grid.spines.values():
        spine.set_visible(False)


def _density(entry, key: str) -> dict:
    """A distribution given as mean and sd, as samples, or as a drawn curve."""
    if not isinstance(entry, dict):
        raise SpecError(
            f'\'{key}\' must be an object: {{"mean": 0, "sd": 1}}, {{"samples": [...]}} or '
            f'{{"x": [...], "density": [...]}}, got {type_name(entry)}'
        )
    if entry.get("samples") is not None:
        samples = numbers(entry["samples"], f"{key}.samples")
        width = kde_bandwidth(samples, f"{key}.samples", None)
        return {
            "low": float(samples.min() - 3 * width),
            "high": float(samples.max() + 3 * width),
            "at": lambda grid: kernel_density(samples, grid, width),
        }
    if entry.get("density") is not None:
        x = numbers(entry.get("x"), f"{key}.x")
        curve = numbers(entry["density"], f"{key}.density", expect=x.size)
        if np.any(np.diff(x) <= 0) or np.any(curve < 0):
            raise SpecError(f"'{key}' needs rising 'x' and a 'density' that is never negative")
        return {
            "low": float(x[0]),
            "high": float(x[-1]),
            "at": lambda grid: np.interp(grid, x, curve, left=0.0, right=0.0),
        }
    mean = scalar_number(entry.get("mean"), f"{key}.mean")
    sd = scalar_number(entry.get("sd"), f"{key}.sd")
    if sd <= 0:
        raise SpecError(f"'{key}.sd' must be above 0, got {sd:g}")
    return {
        "low": mean - 3.6 * sd,
        "high": mean + 3.6 * sd,
        "at": lambda grid: np.exp(-0.5 * ((grid - mean) / sd) ** 2) / (sd * math.sqrt(2 * math.pi)),
    }


def render_posterior(ax, spec: dict) -> None:
    """What was believed before the data and what is believed after.

    For one quantity estimated with a prior. The dashed outline is the
    belief before, the filled curve the belief after, the bar under it the
    interval with the middle value, and the darker part the share of belief
    beyond ``reference``. Choose over ``forest`` when the prior is part of
    the argument or the shape is not symmetric, and over ``hist`` of the
    draws, whose bins say nothing. For many quantities use ``ridgeline`` or
    a ``panel``.

    ``prior`` (optional) and ``posterior`` are each ``{"mean", "sd"}``,
    ``{"samples": [...]}`` or ``{"x": [...], "density": [...]}``.
    ``reference`` with ``reference_label`` is the value that matters (often
    no effect), and ``share_label`` says what the share beyond it means, "chance
    of a gain", after the computed percentage. ``level`` is the interval in percent (default 95), ``fmt``
    the format of its numbers.
    """
    from chart_common import number_format

    after = _density(spec.get("posterior"), "posterior")
    before = _density(spec["prior"], "prior") if spec.get("prior") is not None else None
    level = scalar_number(spec.get("level", 95), "level")
    if not 1 < level < 100:
        raise SpecError(f"'level' is a percentage between 1 and 100, got {level:g}")
    low, high = after["low"], after["high"]
    if before:
        # A wide prior would squeeze the posterior into a spike; three of the
        # posterior's own widths either side show where the belief came from.
        room = high - low
        low, high = (
            min(low, max(before["low"], low - room)),
            max(high, min(before["high"], high + room)),
        )
    reference = spec.get("reference")
    if reference is not None:
        reference = scalar_number(reference, "reference")
        margin = 0.06 * (high - low)
        low, high = min(low, reference - margin), max(high, reference + margin)
    size = _note_pt()
    width, height = _axes_size_pt(ax)

    def drawn() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        grid = np.linspace(low, high, 801)
        curve = after["at"](grid)
        mass = np.concatenate([[0.0], np.cumsum((curve[1:] + curve[:-1]) / 2 * np.diff(grid))])
        return grid, curve, mass / mass[-1]

    grid, curve, mass = drawn()
    tail = (100 - level) / 200
    left, middle, right = (float(np.interp(q, mass, grid)) for q in (tail, 0.5, 1 - tail))
    peak = float(curve.max())
    way, words, spot = 1, "", 0.0
    if reference is not None:
        # The share beyond the reference is said on the curve's free flank, in
        # its colour, and the axis reaches as far as those words do.
        way = 1 if middle >= reference else -1
        share = float(np.interp(reference, grid, mass))
        share = 1 - share if way > 0 else share
        said = spec.get("share_label")
        words = f"lies {'above' if way > 0 else 'below'}"
        words = words if said is None else _text(said, "share_label")
        words = f"{'>99' if share > 0.995 else f'{share * 100:.0f}'}% {words}"
        if len(words) > 16:
            words = textwrap.fill(words, len(words) // 2 + 2, break_long_words=False)
        flank = grid[grid * way >= grid[int(np.argmax(curve))] * way]
        level_at = np.interp(flank, grid, curve)
        spot = float(flank[np.argmin(np.abs(level_at - 0.62 * peak))])
        need = min((_wide_pt(words.split("\n"), size + 0.5) + 14) / width, 0.6)
        if way > 0:
            high = max(high, (spot - need * low) / (1 - need))
        else:
            low = min(low, (spot - need * high) / (1 - need))
        grid, curve, mass = drawn()
    ax.fill_between(grid, 0, curve, color=_BLUE, alpha=0.28, linewidth=0)
    ax.plot(grid, curve, color=_BLUE, linewidth=1.8, label="After the data")
    if before:
        old = before["at"](grid)
        ax.plot(grid, old, color="#6B6B6B", linewidth=1.4, dashes=(4, 2), label="Before the data")
        peak = max(peak, float(old.max()))
    ax.plot([left, right], [-0.07 * peak] * 2, color=_BLUE, linewidth=3, solid_capstyle="butt")
    ax.plot([middle], [-0.07 * peak], "o", color="white", markeredgecolor=_BLUE, markersize=6)
    fmt = number_format(spec, "fmt", ".2g")
    ax.annotate(
        f"{number(middle, fmt)}, {level:g}% interval {number(left, fmt)} to {number(right, fmt)}",
        (middle, -0.07 * peak),
        xytext=(0, -7),
        textcoords="offset points",
        ha="center",
        va="top",
        fontsize=size,
        color=_RULE,
    )
    ax.set_ylim(-0.07 * peak - (size * 1.9 + 6) / height * 1.3 * peak, peak * 1.04)
    ax.set_xlim(low, high)
    if reference is not None:
        beyond = grid * way >= reference * way
        ax.fill_between(grid, 0, curve, where=beyond, color=_BLUE, alpha=0.32, linewidth=0)
        ax.plot([reference] * 2, [0, peak * 1.04], color=_RULE, linewidth=0.9)
        name = _text(spec.get("reference_label", number(reference)), "reference_label")
        _label_strip(ax, [{"x": reference, "text": name, "align": "left", "line": True}])
        ax.annotate(
            words,
            (spot, 0.62 * float(curve.max())),
            xytext=(way * 6, 0),
            textcoords="offset points",
            ha="left" if way > 0 else "right",
            va="center",
            fontsize=size + 0.5,
            color=readable_ink(_BLUE),
        )
    ax.axhline(0, color=_RULE, linewidth=0.8)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.grid(visible=False)
    if before:
        handles, names = ax.get_legend_handles_labels()
        side = "upper right" if middle < (low + high) / 2 else "upper left"
        if _is_narrow(ax):
            _key(ax, handles[::-1], names[::-1], columns=2, xlabel=spec.get("xlabel"))
        else:
            place_legend(ax, handles[::-1], names[::-1], loc=side)


# ---------------------------------------------------------------------------
# Laboratory and nature
# ---------------------------------------------------------------------------


def _name_threshold(ax, threshold: float, points: np.ndarray, named: list) -> None:
    """Write the p-value on its line, at the first place no point or name needs."""
    power = math.floor(math.log10(threshold) + 1e-9)
    lead = threshold / 10.0**power
    text = f"10^{{{power}}}" if abs(lead - 1) < 0.005 else f"{lead:.3g} \\times 10^{{{power}}}"
    size = _note_pt()
    width, tall = _axes_size_pt(ax)
    low, high = ax.get_xlim()
    across, up = (high - low) / width, ax.get_ylim()[1] / tall
    line = -math.log10(threshold)
    need = (6 if abs(lead - 1) < 0.005 else 10) * size * _GLYPH_EM * across
    # A name stands up and to either side of its point, about six letters long.
    beside = 6 * size * _GLYPH_EM * across
    for share in (1.0, 0.0, *np.linspace(0.9, 0.1, 17)):
        start = low + share * (high - low - need)
        near = (points[:, 0] > start - 4 * across) & (points[:, 0] < start + need + 4 * across)
        inside = near & (points[:, 1] > line - 2 * up) & (points[:, 1] < line + 1.7 * size * up)
        if not inside.any() and not any(
            start - beside < x < start + need + beside and y < line + 3 * size * up
            for x, y in named
        ):
            ax.annotate(
                f"$p = {text}$",
                (start, line),
                xytext=(0, 2.5),
                textcoords="offset points",
                fontsize=size,
                color=_RULE,
            )
            return


def render_manhattan(ax, spec: dict) -> None:
    """One test per position along the chromosomes, tall where it is strong.

    For a genome-wide scan. Positions run left to right through the
    chromosomes in two alternating greys, height is −log₁₀ p, and what
    passes the threshold is blue and can be named. Choose over
    ``volcano``, which shows how big an effect is and not where it lies:
    neighbours that rise together are what makes a peak believable.

    ``chromosomes`` is ``[{"label": "1", "x": [...], "p": [...]}]`` with
    positions in one unit throughout. ``threshold`` is the p-value of the
    line (default 5e-8), written on it where it is free. ``loci`` names
    peaks: ``[{"chromosome": "3", "x": 41.2, "label": "qFT3"}]``, each set
    at the strongest point near that position.
    """
    parts = _records(spec, "chromosomes", '{"label": "1", "x": [...], "p": [...]}', required=True)
    threshold = scalar_number(spec.get("threshold", 5e-8), "threshold")
    if not 0 < threshold < 1:
        raise SpecError(f"'threshold' is a p-value between 0 and 1, got {threshold:g}")
    line = -math.log10(threshold)
    read = []
    for i, part in enumerate(parts):
        x = numbers(part.get("x"), f"chromosomes[{i}].x")
        p = numbers(part.get("p"), f"chromosomes[{i}].p", expect=x.size)
        if np.any(p <= 0) or np.any(p > 1):
            raise SpecError(
                f"chromosomes[{i}].p must hold p-values above 0 and at most 1; the figure "
                "takes the logarithm itself"
            )
        if np.any(x < 0):
            raise SpecError(f"chromosomes[{i}].x holds a negative position")
        read.append((_text(part.get("label"), f"chromosomes[{i}].label"), x, -np.log10(p)))
    # Positions that are all 0 still need a width to stand in.
    gap = sum(float(x.max()) for _, x, _ in read) * 0.012 or 1.0
    start = 0.0
    centres, names, starts = [], [], {}
    for i, (name, x, height) in enumerate(read):
        hit = height >= line
        tone = "#9AA3AD" if i % 2 == 0 else "#C6CBD1"
        ax.scatter(start + x[~hit], height[~hit], s=7, color=tone, edgecolors="none")
        ax.scatter(start + x[hit], height[hit], s=16, color=_BLUE, edgecolors="none", zorder=3)
        starts[name] = (start, x, height)
        centres.append(start + float(x.max()) / 2)
        names.append(name)
        start += float(x.max()) + gap
    ax.set_xlim(-gap, start)
    ax.axhline(line, color=_RULE, linewidth=0.9, dashes=(4, 2), zorder=1)
    tallest = max(float(height.max()) for _, _, height in read)
    ax.set_ylim(0, max(tallest, line) * 1.14)

    named = []
    for i, locus in enumerate(_records(spec, "loci", '{"chromosome": "3", "x": 41, "label": "A"}')):
        home = literal(str(locus.get("chromosome")))
        if home not in starts:
            raise SpecError(f"loci[{i}].chromosome is {home!r}, which is not in 'chromosomes'")
        offset, x, height = starts[home]
        at = scalar_number(locus.get("x"), f"loci[{i}].x")
        near = np.abs(x - at) <= max(0.03 * float(x.max()), float(np.abs(x - at).min()))
        best = int(np.flatnonzero(near)[np.argmax(height[near])])
        label = _text(locus.get("label"), f"loci[{i}].label")
        place_point_label(
            ax, label, (offset + x[best], height[best]), fontsize=_note_pt(), color=_RULE
        )
        named.append((offset + x[best], height[best]))
    points = np.vstack(
        [np.column_stack([begin + x, height]) for begin, x, height in starts.values()]
    )
    _name_threshold(ax, threshold, points, named)
    # Small chromosomes at the end leave no room for every name; every other
    # one is still a reading, and overprinted digits are not.
    width, _ = _axes_size_pt(ax)
    size = _note_pt()
    shown, edge = [], -1e9
    for centre, name in zip(centres, names, strict=True):
        at = (centre + gap) / (start + gap) * width
        half = len(name) * size * _GLYPH_EM / 2 + 1.5
        shown.append(name if at - half >= edge else "")
        edge = at + half if shown[-1] else edge
    ax.set_xticks(
        [c for c, name in zip(centres, shown, strict=True) if name],
        labels=[name for name in shown if name],
        fontsize=size,
    )
    ax.tick_params(axis="x", length=0)
    category_axis(ax, "x")
    ax.set_xlabel("Chromosome")
    ax.set_ylabel(r"$-\log_{10}\,p$")
    ax.grid(visible=False)


_MAX_SPECTRA = 6


def _spectrum_aspect(spec: dict, width: float) -> str:
    rows = len(spec.get("series") or [])
    return _inches(width, max(2.4, min(1.5 + 0.55 * rows, 4.8)))


def render_spectrum(ax, spec: dict) -> None:
    """Signal against wavelength, mass or shift, with the peaks named.

    For any spectrum: infrared, Raman, nuclear magnetic resonance, X-ray
    diffraction, mass. Several samples stand above one another on one shared
    scale, so a peak that grows or moves is read straight down the page.
    Choose over ``line``, where the curves cross and the axis invites reading
    heights that have no unit.

    ``series`` holds up to six samples (``label``, ``values``), drawn bottom
    to top in the order given; ``x`` stands once for all of them, or in each.
    ``peaks`` names positions: ``[{"x": 1715, "label": "C=O"}]``. ``highlight``
    lists the names of those the claim is about, ``["C=O"]``: they get a tint
    and a dark name, and the others step back into grey. ``draw`` is "lines" (default) or "sticks" for a
    mass spectrum. ``x_order`` "descending" runs the axis from
    high to low, as infrared and resonance spectra are read.
    """
    series = series_of(spec)
    if len(series) > _MAX_SPECTRA:
        raise SpecError(
            f"{len(series)} spectra above one another leave each a sliver (max {_MAX_SPECTRA}). "
            "Show the ones the text compares, or use 'heatmap' for a long run of them."
        )
    sticks = _choice(spec, "draw", ("lines", "sticks")) == "sticks"
    curves = []
    for i, entry in enumerate(series):
        given = entry.get("x")
        x = numbers(spec.get("x") if given is None else given, f"series[{i}].x")
        y = numbers(entry.get("values"), f"series[{i}].values", expect=x.size)
        curves.append((x, y, literal(entry["label"]) if entry.get("label") else ""))
    step = max(float(np.ptp(y)) or 1.0 for _, y, _ in curves) * (0.72 if not sticks else 1.12)
    several = len(curves) > 1
    ends = []
    for i, (x, y, name) in enumerate(curves):
        base = i * step
        # One tone from light to dark: the samples are steps of one thing.
        colour = PALETTE[0] if not several else _tone(i / (len(curves) - 1))
        lift = 0.0 if sticks else float(y.min())
        if sticks:
            ax.vlines(x, base, base + y, color=colour, linewidth=1.3)
            ax.axhline(base, color="#BBBBBB", linewidth=0.7, zorder=0)
        else:
            order = np.argsort(x)
            ax.plot(x[order], base + y[order] - lift, color=colour, linewidth=1.3)
        ends.append((base + (0.18 * step if not sticks else 0.3 * step), name, colour))
    low = min(float(x.min()) for x, _, _ in curves)
    high = max(float(x.max()) for x, _, _ in curves)
    pad = 0.02 * (high - low) if sticks else 0.0
    if _choice(spec, "x_order", ("ascending", "descending")) == "descending":
        ax.set_xlim(high + pad, low - pad)
    else:
        ax.set_xlim(low - pad, high + pad)
    ax.set_ylim(-0.02 * step, ax.get_ylim()[1])

    marks = []
    peaks = _records(spec, "peaks", '{"x": 1715, "label": "C=O"}')
    wanted = spec.get("highlight") or []
    wanted = [wanted] if isinstance(wanted, str) else wanted
    present = [peak.get("label") for peak in peaks]
    if not isinstance(wanted, list) or any(name not in present for name in wanted):
        raise SpecError(
            f"'highlight' is {spec.get('highlight')!r}; it takes names of 'peaks': {present}"
        )
    chosen = [name in wanted for name in present]
    for i, peak in enumerate(peaks):
        at = scalar_number(peak.get("x"), f"peaks[{i}].x")
        if not low <= at <= high:
            raise SpecError(f"peaks[{i}] is at {at:g}, outside the measured {low:g} to {high:g}")
        if chosen[i]:
            half = 0.016 * (high - low)
            ax.axvspan(at - half, at + half, color=_BLUE_TINT, linewidth=0, zorder=-1)
        else:
            ax.axvline(at, color="#C6CBD1", linewidth=0.7, dashes=(1.5, 2), zorder=0)
        text = _lowered(_text(peak.get("label"), f"peaks[{i}].label"))
        ink = _QUIET if any(chosen) and not chosen[i] else _RULE
        marks.append({"x": at, "text": text, "align": "center", "line": False, "ink": ink})
    if len(marks) > 10:
        raise SpecError(f"{len(marks)} named peaks run into each other (max 10); name the key ones")
    _label_strip(ax, marks)
    if several:
        _end_labels(ax, ends)
    ax.grid(visible=False)
    if not sticks or several:
        ax.set_yticks([])


def _tone(share: float) -> tuple:
    """A step on one blue ramp, light (0) to dark (1), every step readable on white."""
    from matplotlib.colors import LinearSegmentedColormap

    ramp = LinearSegmentedColormap.from_list("blues", ["#6FB1DC", "#0173B2", "#062F4F"])
    return ramp(share)


#: The name the scale below has in matplotlib.
_AMOUNTS_CMAP = "aii_amounts"


def _amounts(spec: dict):
    """The colour scale of the map and the calendar: more is darker, on a white page.

    Both stand on white with gaps in them, so a scale whose top end is bright
    would make the largest value the one nearest to "nothing here". These are
    the steps of the house scale without its near-white first one.
    """
    from matplotlib import colormaps
    from matplotlib.colors import LinearSegmentedColormap

    if _AMOUNTS_CMAP not in colormaps:
        steps = ["#C3DBEC", "#7FB5D8", "#0173B2", "#06355A"]
        colormaps.register(LinearSegmentedColormap.from_list(_AMOUNTS_CMAP, steps))
    return colormaps[colour_map(spec, _AMOUNTS_CMAP)]


def _logistic(dose: np.ndarray, middle: float, slope: float) -> np.ndarray:
    return 1.0 / (1.0 + 10.0 ** (slope * (middle - dose)))


def _fit_dose(dose: np.ndarray, effect: np.ndarray, what: str) -> tuple[float, float, float, float]:
    """Least-squares S-curve over log dose: bottom, top, half-effect point, slope.

    For a given half-effect point and slope the two plateaus are a linear fit,
    so the search is over two numbers only: a grid that closes in on the best
    cell. No starting guess, and the same data always give the same curve.
    """
    low, high = float(dose.min()), float(dose.max())
    middles, slopes = np.linspace(low - 0.5, high + 0.5, 41), np.geomspace(0.25, 6.0, 25)
    best = (math.inf, 0.0, 0.0, 0.0, 1.0)
    for _ in range(7):
        for middle in middles:
            for slope in slopes:
                shape = _logistic(dose, middle, slope)
                table = np.column_stack([np.ones_like(shape), shape])
                solution, _, rank, _ = np.linalg.lstsq(table, effect, rcond=None)
                if rank < 2:
                    continue
                error = float(((table @ solution - effect) ** 2).sum())
                if error < best[0]:
                    best = (error, solution[0], solution[0] + solution[1], middle, slope)
        reach = (middles[1] - middles[0]) * 1.5
        ratio = (slopes[1] / slopes[0]) ** 1.5
        middles = np.linspace(best[3] - reach, best[3] + reach, 9)
        slopes = np.geomspace(max(best[4] / ratio, 0.1), min(best[4] * ratio, 12.0), 9)
    _, bottom, top, middle, slope = best
    if not low < middle < high:
        raise SpecError(
            f"{what}: the fitted half-effect dose lies outside the doses that were tested, so the "
            "curve would be a guess. Add doses on both sides of the rise, or use 'line' with "
            '"logx": true to show the points alone.'
        )
    return float(bottom), float(top), float(middle), float(slope)


def render_dose_response(ax, spec: dict) -> None:
    """A fitted S-curve over dose, with the dose of half effect marked.

    For anything that rises from nothing to a ceiling with the logarithm of
    a dose: a drug, a toxin, the brightness of a flash, the loudness of a
    tone. The curve (four parameters) is fitted here to the plotted points,
    so the dose of half effect in the label belongs to them. Choose over
    ``line``, which joins the points and leaves the one number everyone wants
    to be guessed, and over ``scaling``, which fits a straight power law.

    ``series`` (up to four) each hold ``label``, ``x`` (doses above 0),
    ``values`` (the effect) and optionally ``errors``. ``unit`` is the unit
    of the dose, written after the half-effect dose. ``error_label`` says
    what the error bars are.
    """
    series = series_of(spec)
    if len(series) > 4:
        raise SpecError(f"{len(series)} curves cross too often to follow (max 4); use a 'panel'")
    unit = f" {_text(spec['unit'], 'unit')}" if spec.get("unit") is not None else ""
    ax.set_xscale("log")
    names = []
    drops = []
    for i, entry in enumerate(series):
        x = numbers(entry.get("x"), f"series[{i}].x")
        y = numbers(entry.get("values"), f"series[{i}].values", expect=x.size)
        if np.any(x <= 0):
            raise SpecError(f"series[{i}].x must be doses above 0; leave the untreated group out")
        if np.unique(x).size < 5:
            raise SpecError(f"series[{i}] has fewer than 5 different doses, too few for an S-curve")
        style = series_line_style(spec, entry, i, x.size, mark_single=True)
        colour, shape = style["color"], style.get("marker", "o")
        error = None
        if entry.get("errors") is not None:
            error = error_bars(entry["errors"], f"series[{i}].errors", expect=x.size)
        ax.errorbar(
            x,
            y,
            yerr=error,
            fmt=shape,
            color=colour,
            markersize=5,
            markeredgecolor="white",
            markeredgewidth=0.6,
            elinewidth=0.9,
        )
        name = literal(entry["label"]) if entry.get("label") else "Fitted curve"
        bottom, top, middle, slope = _fit_dose(np.log10(x), y, f"series[{i}]")
        grid = np.linspace(math.log10(x.min()), math.log10(x.max()), 200)
        curve = bottom + (top - bottom) * _logistic(grid, middle, slope)
        half = f"half effect at {number(10**middle, '.2g')}{unit}"
        ax.plot(10**grid, curve, color=colour, linestyle=style.get("linestyle", "-"), lw=1.6)
        names.append((float(curve[-1]), name, half, colour, shape, style.get("linestyle", "-")))
        drops.append((10**middle, (bottom + top) / 2, colour))
    low, high = ax.get_ylim()
    for x, y, colour in drops:
        ax.plot([x, x], [low, y], color=colour, linewidth=0.9, dashes=(1.5, 1.5), zorder=1)
    ax.set_ylim(low, high)
    left, right = ax.get_xlim()
    if left >= 1e-4 and right <= 1e5:
        from matplotlib.ticker import FuncFormatter

        ax.xaxis.set_major_formatter(FuncFormatter(lambda dose, _: f"{dose:,g}"))
    said = _text(spec["error_label"], "error_label") if spec.get("error_label") else None
    if _is_narrow(ax):
        from matplotlib.lines import Line2D

        handles = [
            Line2D([], [], color=c, marker=m, linestyle=s, markeredgecolor="white", markersize=5)
            for _, _, _, c, m, s in names
        ]
        texts = [
            f"{name}{': ' if len(name) + len(half) < 40 else ':' + chr(10)}{half}"
            for _, name, half, *_ in names
        ]
        if said:
            handles.append(Line2D([], [], color=_NOTE, marker="|", linestyle="", markersize=7))
            texts.append(said)
        _key(ax, handles, texts, columns=1, xlabel=spec.get("xlabel"))
        return
    ends = [(y, f"{name}\n{half}", c) for y, name, half, c, _, _ in names]
    if said:
        # At the end of the axis the curves do not run to.
        high_ends = sum(y for y, *_ in ends) / len(ends) > (low + high) / 2
        words = said if "bar" in said.lower() else f"Error bars: {said}"
        words = words.replace(": ", ":\n", 1)
        ends.append((low if high_ends else high, words, _NOTE))
    _end_labels(ax, ends)


_MAX_MARKS = 8


def _picture(value) -> np.ndarray:
    """The picture file named in a spec; the sample one is found from anywhere."""
    from matplotlib.image import imread

    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"'image' must be the path of a PNG or JPEG file, got {value!r}")
    path = Path(value)
    if not path.is_file():
        path = Path(__file__).resolve().parent.parent / value
    if not path.is_file():
        raise SpecError(f"'image' is {value!r}, and there is no such file. Paths start from here.")
    try:
        picture = imread(path)
    except (OSError, ValueError, SyntaxError) as error:
        raise SpecError(f"'image' {value!r} cannot be read as a picture: {error}") from None
    return np.asarray(picture)


def _photo_layout(spec: dict, width: float, size: float) -> dict:
    """Where the picture and the names go, in inches; names beside it, or listed under it."""
    picture = _picture(spec.get("image"))
    marks = []
    for i, mark in enumerate(
        _records(spec, "marks", '{"x": 0.3, "y": 0.6, "label": "Lens"}', required=True)
    ):
        at = [scalar_number(mark.get(key), f"marks[{i}].{key}") for key in ("x", "y")]
        if not all(0 <= share <= 1 for share in at):
            raise SpecError(
                f"marks[{i}] is at {at}; 'x' and 'y' are shares of the picture from 0 to 1, "
                "counted from its left and its top edge"
            )
        marks.append((*at, _text(mark.get("label"), f"marks[{i}].label")))
    if len(marks) > _MAX_MARKS:
        raise SpecError(f"{len(marks)} pointers hide the picture they explain (max {_MAX_MARKS})")
    shape = picture.shape[0] / picture.shape[1]
    line = size * 1.25 / 72.0
    plan: dict = {"picture": picture, "marks": marks, "line": line}
    beside = width >= _NARROW_IN - 0.2
    if beside:
        sides = [mark[0] >= 0.5 for mark in marks]
        rooms = []
        for side in (False, True):
            words = [m[2] for m, s in zip(marks, sides, strict=True) if s is side]
            rows = [row for w in words for row in _wrapped(w, 1.25, size)]
            rooms.append(_wide_pt(rows, size) / 72.0 + 0.28 if rows else 0.0)
        wide = min(width - sum(rooms), 4.6)
        left = (width - sum(rooms) - wide) / 2.0 + rooms[0]
        plan.update(sides=sides, left=left, wide=wide, tall=wide * shape)
        plan["height"] = plan["tall"] + 0.04
        return plan
    tall = width * shape
    columns = 1 if any(_wide_pt([m[2]], size) / 72 > width / 2 - 0.3 for m in marks) else 2
    deep = -(-len(marks) // columns)
    plan.update(sides=None, left=0.0, wide=width, tall=tall, columns=columns)
    plan["height"] = tall + 0.12 + deep * line * 1.15
    return plan


def _photo_aspect(spec: dict, width: float) -> str:
    try:
        plan = _photo_layout(spec, width - 0.15, 9.0 if width >= _NARROW_IN else 8.0)
    except SpecError:
        return "4:3"  # the renderer refuses it with the reason
    return _sheet_aspect(spec, width, plan["height"])


def render_photo_marks(ax, spec: dict) -> None:
    """A real photo or screenshot, with its parts pointed at and named.

    For a device, a sample under the microscope or the screen of a program:
    the picture stays as it was taken, and the names stand beside it in the
    paper's own type, where they can be read at any size. Choose over names
    typed into the picture, which shrink and blur with it. A drawing of a
    thing that was not photographed belongs to the drawn figures.

    ``image`` is the path of a PNG or JPEG file. ``marks`` are up to eight
    pointers, ``{"x": 0.31, "y": 0.62, "label": "Lens"}``, with x and y as
    shares of the picture from its left and its top edge. In one column the
    pointers are numbered and the names listed under the picture.
    ``scale_bar`` is ``{"length": 0.2, "label": "50 µm"}``, its length as a
    share of the picture's width.
    """
    from matplotlib.patheffects import withStroke

    width, height = _sheet(ax, spec)
    size = 9.0 if width >= _NARROW_IN - 0.2 else 8.0
    plan = _photo_layout(spec, width, size)
    if plan["height"] > height * 1.03:
        raise _too_tall(plan["height"], height, _alone(ax), "the picture with its names")
    _lay_sheet(ax, width, height, plan["height"])
    left, wide, tall, line = plan["left"], plan["wide"], plan["tall"], plan["line"]
    limits = ax.get_xlim(), ax.get_ylim()
    ax.imshow(plan["picture"], extent=(left, left + wide, tall, 0), cmap="gray", zorder=1)
    ax.set_aspect("auto")
    ax.set_xlim(limits[0])
    ax.set_ylim(limits[1])
    spots = [(left + x * wide, y * tall) for x, y, _ in plan["marks"]]
    halo = [withStroke(linewidth=2.6, foreground="white")]
    if plan["sides"] is None:
        deep = -(-len(spots) // plan["columns"])
        for i, ((x, y), (_, _, name)) in enumerate(zip(spots, plan["marks"], strict=True)):
            ax.plot([x], [y], "o", color=_BLUE, markeredgecolor="white", markersize=12, zorder=3)
            ax.text(x, y, str(i + 1), color="white", ha="center", va="center", fontsize=size,
                    fontweight="bold", zorder=4)  # fmt: skip
            column, row = divmod(i, deep)
            at = column * width / plan["columns"], tall + 0.12 + (row + 0.5) * line * 1.15
            ax.text(*at, str(i + 1), va="center", fontsize=size, fontweight="bold", color=_BLUE)
            ax.text(at[0] + 0.16, at[1], name, va="center", fontsize=size, color="black")
    else:
        for side in (False, True):
            mine = [i for i, right in enumerate(plan["sides"]) if right is side]
            rows = {i: _wrapped(plan["marks"][i][2], 1.25, size) for i in mine}
            sizes = [len(rows[i]) * line + 0.05 for i in mine]
            if sum(sizes) > tall:
                raise SpecError(
                    f"the {len(mine)} names on the {'right' if side else 'left'} need more height "
                    "than the picture has. Shorten them, or point at fewer parts."
                )
            at = _within(_spread([spots[i][1] for i in mine], sizes), sizes, tall)
            edge = left + wide + 0.24 if side else left - 0.24
            for i, y in zip(mine, at, strict=True):
                ends = [edge + (-0.05 if side else 0.05), spots[i][0]], [y, spots[i][1]]
                ax.plot(*ends, color=_RULE, linewidth=0.9, path_effects=halo, zorder=2)
                ax.plot(
                    *([value] for value in spots[i]), "o", color=_BLUE, markeredgecolor="white",
                    markersize=6, zorder=3,
                )  # fmt: skip
                for k, row in enumerate(rows[i]):
                    ax.text(
                        edge,
                        y + (k - (len(rows[i]) - 1) / 2) * line,
                        row,
                        ha="left" if side else "right",
                        va="center",
                        fontsize=size,
                        color="black",
                    )
    bar = spec.get("scale_bar")
    if bar is not None:
        if not isinstance(bar, dict):
            raise SpecError('\'scale_bar\' must be {"length": 0.2, "label": "50 µm"}')
        length = scalar_number(bar.get("length"), "scale_bar.length")
        if not 0 < length < 0.9:
            raise SpecError("'scale_bar.length' is a share of the picture's width, 0 to 0.9")
        x, y = left + wide - 0.1, tall - 0.1
        ax.plot([x - length * wide, x], [y, y], color=_RULE, lw=2.4, path_effects=halo, zorder=3)
        words = _text(bar.get("label"), "scale_bar.label")
        ax.text(x - length * wide / 2, y - 0.05, words, ha="center", va="bottom", fontsize=size,
                color="black", path_effects=halo, zorder=3)  # fmt: skip


# ---------------------------------------------------------------------------
# Space and days
# ---------------------------------------------------------------------------


def _outline(region: dict, i: int) -> np.ndarray:
    points = region.get("points")
    if not isinstance(points, list) or len(points) < 3:
        raise SpecError(f"regions[{i}].points must be at least three [x, y] corners")
    return np.vstack(
        [numbers(p, f"regions[{i}].points[{k}]", expect=2) for k, p in enumerate(points)]
    )


def _free_spot(
    outline: np.ndarray, places: np.ndarray, half: tuple[float, float]
) -> tuple[np.ndarray, float]:
    """Where a region's name fits inside it, as far from the measured places as it gets.

    With the spot comes the distance to the nearest place: below 0 where the
    name covers one, minus infinity where it does not fit into the region.
    """
    from matplotlib.path import Path as Shape

    shape = Shape(outline)
    low, high = outline.min(axis=0), outline.max(axis=0)
    columns, rows = np.meshgrid(np.linspace(low[0], high[0], 81), np.linspace(low[1], high[1], 61))
    spots = np.column_stack([columns.ravel(), rows.ravel()])
    corners = [(a * half[0] * 1.1, b * half[1] * 1.3) for a in (-1, 0, 1) for b in (-1, 1)]
    inside = np.all([shape.contains_points(spots + corner) for corner in corners], axis=0)
    fits = bool(inside.any())
    if not fits:
        inside = shape.contains_points(spots)
    if not inside.any():
        return outline.mean(axis=0), -math.inf
    spots = spots[inside]
    if not len(places) or not fits:
        middle = spots[np.argmin(((spots - spots.mean(axis=0)) ** 2).sum(axis=1))]
        return middle, math.inf if fits else -math.inf
    gap = np.abs(spots[:, None, :] - places[None, :, :]) - np.asarray(half)
    clear = np.hypot(*np.moveaxis(np.maximum(gap, 0), -1, 0)) + np.minimum(gap.max(axis=-1), 0)
    nearest = clear.min(axis=1)
    return spots[np.argmax(nearest)], float(nearest.max())


def _map_extent(spec: dict) -> tuple[float, float, float, float]:
    corners = [_outline(r, i) for i, r in enumerate(_records(spec, "regions", "{...}"))]
    if spec.get("x") is not None:
        x = numbers(spec.get("x"), "'x'")
        corners.append(np.column_stack([x, numbers(spec.get("y"), "'y'", expect=x.size)]))
    if not corners:
        raise SpecError("a map needs places: 'x' and 'y', or 'regions' with their corners")
    every = np.vstack(corners)
    (west, south), (east, north) = every.min(axis=0), every.max(axis=0)
    margin = 0.02 * max(east - west, north - south, 1e-9)
    return west - margin, east + margin, south - margin, north + margin


def _map_aspect(spec: dict, width: float) -> str:
    try:
        west, east, south, north = _map_extent(spec)
    except SpecError:
        return "4:3"
    plot = width - 1.0
    tall = 1.12 if spec.get("scale_bar") else 1.0
    height = plot * tall * (north - south) / (east - west) + 0.15
    return _inches(width, min(max(height, 1.8), width * 0.7))


def render_site_map(ax, spec: dict) -> None:
    """Measurements where they were taken, with a scale bar and no outside map.

    For values that belong to places: soil samples on a field, stations along
    a river, electrodes on a plate, districts of a city. Neighbouring high
    values are the finding, and only a map shows them. Choose over
    ``scatter``, whose two axes are stretched to fit, and over ``heatmap``,
    which needs a full grid.

    ``x``, ``y`` and ``values`` are the places and what was measured there
    (one unit of length for both axes); ``labels`` names some of them, with
    "" for the others. ``regions`` draws outlines: ``[{"label": "North",
    "points": [[x, y], ...], "value": 3.1}]``, coloured when they carry a
    ``value`` and plain grey ground when they do not; ``annotate`` then
    prints each value under the name. ``scale_bar`` is
    ``{"length": 5, "label": "5 km"}``. ``cbar_label`` and ``cmap`` belong
    to the colour scale, ``fmt`` to the printed values.
    """
    from chart_common import number_format
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize
    from matplotlib.patches import Polygon

    west, east, south, north = _map_extent(spec)
    regions = _records(spec, "regions", '{"label": "North", "points": [[0, 0], ...]}')
    outlines = [_outline(region, i) for i, region in enumerate(regions)]
    filled = [
        scalar_number(r["value"], f"regions[{i}].value") if r.get("value") is not None else None
        for i, r in enumerate(regions)
    ]
    sites = spec.get("x") is not None
    x = y = value = np.empty(0)
    if sites:
        x = numbers(spec.get("x"), "'x'")
        y = numbers(spec.get("y"), "'y'", expect=x.size)
        value = numbers(spec.get("values"), "'values'", expect=x.size)
        if any(v is not None for v in filled):
            raise SpecError(
                "both the sites and the regions carry a value, and one colour scale cannot mean "
                "two things. Drop the regions' 'value', or draw two maps in a 'panel'."
            )
        scaled = value
    else:
        known = [v for v in filled if v is not None]
        if not known:
            raise SpecError(
                "nothing is measured on this map: give 'values' or the regions' 'value'"
            )
        scaled = np.asarray(known)
    norm = Normalize(float(scaled.min()), float(scaled.max()))
    shades = ScalarMappable(norm=norm, cmap=_amounts(spec))

    size = _note_pt()
    dot = 52 if _is_narrow(ax) else 84
    page = [float(side) for side in ax.figure.get_size_inches()]
    if not _alone(ax):
        # A cell of a panel: the map gains the room the axis numbers do not need.
        cell = _axes_size_pt(ax)
        page = [cell[0] / 72.0 + 1.1, cell[1] / 72.0 + 0.15]
    inch = max((east - west) / max(page[0] - 1.0, 1.0), (north - south) / max(page[1] - 0.15, 1.0))
    named = spec.get("labels")
    names = [str(name).strip() for name in named] if isinstance(named, list) else []
    taken = [np.column_stack([x, y])]
    for name, px, py in zip(names, x, y, strict=False):
        if name:
            # Where that name will start out: right of its place, a little above.
            along = px + np.linspace(6, 6 + _wide_pt([name], size + 0.5), 8) / 72 * inch
            taken.append(np.column_stack([along, np.full(8, py + 8 / 72 * inch)]))
    occupied = np.vstack(taken)
    printed, fmt = flag(spec, "annotate"), number_format(spec, "fmt", ".3g")
    for region, outline, amount in zip(regions, outlines, filled, strict=True):
        fill = shades.to_rgba(amount) if amount is not None else "#EFEFEF"
        ax.add_patch(Polygon(outline, facecolor=fill, edgecolor="white", linewidth=1.4, zorder=0.5))
        if region.get("label"):
            from chart_common import ink_on

            whole = literal(region["label"])
            tries = []
            for lines in (1, 2, 3):
                name = textwrap.fill(
                    whole, math.ceil(len(whole) / lines) + 2 * (lines > 1), break_long_words=False
                )
                if printed and amount is not None:
                    name += f"\n{number(amount, fmt)}"
                long = max(map(len, name.split("\n")))
                deep = name.count("\n") * 1.2 + 1
                half = (long * size * _GLYPH_EM / 144 * inch, deep * size / 144 * inch)
                spot, clear = _free_spot(outline, occupied, half)
                tries.append((clear, spot, name))
                # Half a dot and a point of air: on one line where that works.
                if clear > (math.sqrt(dot) / 2 + 1) / 72 * inch:
                    break
            _, spot, name = max(reversed(tries), key=lambda t: t[0])
            ax.text(
                *spot,
                name,
                ha="center",
                va="center",
                fontsize=size,
                color=_NOTE if amount is None else ink_on(fill),
                zorder=1,
            )
    if sites:
        ax.scatter(
            x, y, c=value, cmap=shades.cmap, norm=norm, s=dot, edgecolors="white", linewidths=0.5,
            zorder=3, clip_on=False,
        )  # fmt: skip
        names = spec.get("labels")
        if names is not None:
            if not isinstance(names, list) or len(names) != x.size:
                raise SpecError(f"'labels' needs one entry per place ({x.size}), \"\" for no name")
            for name, px, py in zip(names, x, y, strict=True):
                if str(name).strip():
                    place_point_label(
                        ax,
                        literal(name),
                        (px, py),
                        offset=(7, 5),
                        fontsize=size + 0.5,
                        color="black",
                    )
    if spec.get("scale_bar") is not None:
        bar = spec["scale_bar"]
        if not isinstance(bar, dict):
            raise SpecError('\'scale_bar\' must be {"length": 5, "label": "5 km"}')
        length = scalar_number(bar.get("length"), "scale_bar.length")
        if not 0 < length <= east - west:
            raise SpecError(f"'scale_bar.length' is {length:g}; the map is {east - west:g} wide")
        tall = north - south
        south -= 0.12 * tall
        foot = south + 0.075 * tall
        edge = min((float(o[:, 0].min()) for o in outlines), default=west)
        ax.plot([edge, edge + length], [foot] * 2, color=_RULE, lw=2.2, solid_capstyle="butt")
        ax.annotate(
            _text(bar.get("label"), "scale_bar.label"),
            (edge + length, foot),
            xytext=(5, 0),
            textcoords="offset points",
            va="center",
            fontsize=size,
            color=_RULE,
        )
    ax.set_xlim(west, east)
    ax.set_ylim(south, north)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(visible=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    bar = ax.figure.colorbar(shades, ax=ax, shrink=0.8, aspect=22, pad=0.02)
    bar.outline.set_visible(False)
    if spec.get("cbar_label"):
        bar.set_label(literal(spec["cbar_label"]))
    # The bar stays beside a map that is taller than wide, and the two stand in
    # the middle of the figure: the room left over is shared by both sides.
    engine = ax.figure.get_layout_engine()
    spare = page[0] - 1.0 - (east - west) / (north - south) * (page[1] - 0.15)
    if spare > 0.3 and _alone(ax) and hasattr(engine, "set"):
        engine.set(rect=(0, 0, 1 - spare / 2 / page[0], 1))


_BLOCK_ROWS = 9.6
WEEKDAYS = ((0, "Mon"), (2, "Wed"), (4, "Fri"))


def _calendar_blocks(spec: dict) -> tuple[list[tuple[dt.date, dt.date]], dt.date, list]:
    raw = spec.get("values")
    if not isinstance(raw, list) or not raw:
        raise SpecError("'values' must hold one entry per day from 'start' on, null for no record")
    try:
        start = dt.date.fromisoformat(str(spec.get("start")))
    except ValueError:
        raise SpecError(
            f"'start' must be the first day, such as \"2025-01-01\", got {spec.get('start')!r}"
        ) from None
    end = start + dt.timedelta(days=len(raw) - 1)
    if len(raw) <= 371:
        blocks = [(start, end)]
    else:
        blocks = [
            (max(start, dt.date(year, 1, 1)), min(end, dt.date(year, 12, 31)))
            for year in range(start.year, end.year + 1)
        ]
    if len(blocks) > 5:
        raise SpecError(f"{len(blocks)} years of days are too many to read (max 5); show a part")
    return blocks, start, raw


def _calendar_aspect(spec: dict, width: float) -> str:
    try:
        blocks, _, _ = _calendar_blocks(spec)
    except SpecError:
        return "16:9"
    weeks = max(((b - a).days + a.weekday()) // 7 + 1 for a, b in blocks)
    cell = (width - 0.75) / max(weeks, 20)
    return _inches(width, max(1.35, cell * _BLOCK_ROWS * len(blocks) + 0.75))


def render_calendar(ax, spec: dict) -> None:
    """One value a day, laid out as weeks and months.

    For daily records where the day itself matters: weekday against weekend,
    a holiday, a season, a gap in the record. Columns are weeks, rows
    weekdays, colour the value; more than a year is drawn as one block per
    year. Choose over ``line`` when the rhythm of the week is the finding: a
    line of 365 points shows it as noise. Choose ``events`` when the level
    over time is.

    ``start`` is the first day ("2025-01-01") and ``values`` one number per
    day from then on, with null for a day without a record (left white).
    ``days`` names single days, or a gap by one of its days:
    ``[{"date": "2025-05-01", "label": "Strike"}]``.
    ``cbar_label`` and ``cmap`` belong to the colour scale.
    """
    from matplotlib.collections import PatchCollection
    from matplotlib.colors import Normalize
    from matplotlib.patches import Rectangle

    blocks, start, raw = _calendar_blocks(spec)
    known = numbers([v for v in raw if v is not None], "'values'")
    if known.size < 14:
        raise SpecError(f"{known.size} days is no calendar yet: use 'bar', one bar a day")
    norm = Normalize(float(known.min()), float(known.max()))
    cmap = _amounts(spec)
    size = _note_pt()

    marked: dict[dt.date, str] = {}
    for i, day in enumerate(_records(spec, "days", '{"date": "2025-05-01", "label": "Strike"}')):
        try:
            date = dt.date.fromisoformat(str(day.get("date")))
        except ValueError:
            raise SpecError(f'days[{i}].date must be a day such as "2025-05-01"') from None
        if not start <= date < start + dt.timedelta(days=len(raw)):
            raise SpecError(f"days[{i}] lies outside the days that 'values' covers")
        marked[date] = _text(day.get("label"), f"days[{i}].label")
    if len(marked) > 6:
        raise SpecError(f"{len(marked)} named days are too many to find in a calendar (max 6)")

    weeks = 1
    cells, shades = [], []
    ticks, names = [], []
    width, _ = _axes_size_pt(ax)
    for b, (first, last) in enumerate(blocks):
        top = b * _BLOCK_ROWS
        monday = first - dt.timedelta(days=first.weekday())
        weeks = max(weeks, (last - monday).days // 7 + 1)
    unit = width / weeks
    for b, (first, last) in enumerate(blocks):
        top = b * _BLOCK_ROWS
        monday = first - dt.timedelta(days=first.weekday())
        notes = []
        edge = -1e9
        for offset in range((last - first).days + 1):
            day = first + dt.timedelta(days=offset)
            column, row = divmod((day - monday).days, 7)
            amount = raw[(day - start).days]
            if amount is not None:
                cells.append(Rectangle((column + 0.05, top + row + 0.05), 0.9, 0.9))
                shades.append(float(amount))
            if day.day == 1 or offset == 0:
                if day.day == 1 and offset:
                    _month_line(ax, column, row, top)
                month_days = (dt.date(day.year + day.month // 12, day.month % 12 + 1, 1) - day).days
                name = f"{day:%b}"
                at = column + (1 if row and offset else 0)
                if month_days >= 14 and at * unit > edge:
                    ax.text(at, top - 0.35, name, fontsize=size, color=_RULE, va="bottom")
                    edge = at * unit + len(name) * size * _GLYPH_EM + 3
            if day in marked and amount is None:
                notes.append((column + 0.5, top + 7, marked[day]))
            elif day in marked:
                ax.add_patch(
                    Rectangle((column, top + row), 1, 1, fill=False, edgecolor="black", linewidth=1.3,
                              zorder=4)
                )  # fmt: skip
                notes.append((column + 0.5, top + row + 1, marked[day]))
        taken: list[tuple[float, float]] = []
        for column, foot, text in notes:
            need = len(text) * size * _GLYPH_EM / unit
            left = min(max(column - need / 2, 0.0), weeks - need)
            if any(left < e + 0.5 and left + need > s - 0.5 for s, e in taken):
                raise SpecError(
                    f"the name {text!r} runs into the one beside it. Shorten both, or name one."
                )
            taken.append((left, left + need))
            ax.plot([column, column], [foot, top + 7.35], color="black", linewidth=0.8, zorder=4)
            ax.text(left, top + 7.5, text, fontsize=size, va="top", color="black")
        for row, name in WEEKDAYS if 2 * unit > size * 1.2 else WEEKDAYS[::2]:
            ticks.append(top + row + 0.5)
            names.append(name)
        if len(blocks) > 1:
            ax.text(
                -4.6 * 8.0 / unit, top + 3.5, str(first.year), rotation=90, ha="right",
                va="center", fontsize=size + 1,
            )  # fmt: skip
    days = PatchCollection(cells, cmap=cmap, norm=norm, linewidth=0)
    days.set_array(np.asarray(shades))
    ax.add_collection(days, autolim=False)
    ax.set_xlim(-0.2, weeks + 0.2)
    bottom = len(blocks) * _BLOCK_ROWS - (0.8 if marked else 2.4)
    ax.set_ylim(bottom, -1.9)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks(ticks, labels=names, fontsize=size)
    ax.tick_params(length=0)
    ax.grid(visible=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    bar = ax.figure.colorbar(
        days, ax=ax, orientation="horizontal", fraction=0.09, pad=0.02, aspect=34, shrink=0.6
    )
    bar.outline.set_visible(False)
    bar.ax.tick_params(labelsize=size)
    if spec.get("cbar_label"):
        bar.set_label(literal(spec["cbar_label"]), fontsize=size + 0.5)


def _month_line(ax, column: int, row: int, top: float) -> None:
    """The step between two months, drawn along the days that part them."""
    path = [(column, top + 7), (column, top + row), (column + 1, top + row), (column + 1, top)]
    if row == 0:
        path = [(column, top + 7), (column, top)]
    xs, ys = zip(*path, strict=True)
    ax.plot(xs, ys, color=_NOTE, linewidth=0.8, zorder=3)


FIELDS_RENDERERS: dict = {
    "events": render_events,
    "intervention": render_intervention,
    "likert": render_likert,
    "spec_curve": render_spec_curve,
    "power": render_power,
    "study_flow": render_study_flow,
    "posterior": render_posterior,
    "manhattan": render_manhattan,
    "spectrum": render_spectrum,
    "site_map": render_site_map,
    "calendar": render_calendar,
    "dose_response": render_dose_response,
    "pooled": render_pooled,
    "trial_course": render_trial_course,
    "photo_marks": render_photo_marks,
}

#: The canvas a type wants when the spec names no ``aspect``: ``(spec, width)``
#: to ``"W:H"``. Most of these take their height from the data.
FIELDS_ASPECTS: dict[str, Callable[[dict, float], str]] = {
    "events": _landscape,
    "intervention": _landscape,
    "likert": _likert_aspect,
    "spec_curve": _spec_curve_aspect,
    "power": _landscape,
    "study_flow": _flow_aspect,
    "posterior": _landscape,
    "manhattan": lambda _spec, width: _inches(width, max(2.3, width * 0.4)),
    "spectrum": _spectrum_aspect,
    "site_map": _map_aspect,
    "calendar": _calendar_aspect,
    "dose_response": _landscape,
    "pooled": _pooled_aspect,
    "trial_course": _course_aspect,
    "photo_marks": _photo_aspect,
}

DEFAULT_ASPECTS.update(FIELDS_ASPECTS)
