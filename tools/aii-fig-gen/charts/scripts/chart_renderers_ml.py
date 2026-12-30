"""Charts for machine learning and language models.

Chosen from what our own runs drew by hand because nothing covered it, and from
what language-model papers show again and again:

* ``small_multiples`` — one small chart per task or model on ONE shared scale.
  Runs built these from ``panel``, with a legend and an own axis in every cell.
* ``shared_x`` — several measures stacked over one x axis. The honest form of
  the chart with two y axes, which lets the author choose where lines cross.
* ``cost_quality`` — quality against price, the frontier named.
* ``win_matrix`` — who beats whom, sorted, with the average beside it.
* ``judge_agreement`` — model judges against people, on the scale people set.
* ``error_kinds`` — where each system goes wrong, one column per kind.
* ``ablation`` — each part taken out alone, against the spread of the full system.
* ``above_noise`` — each value beside the range that chance gives for it.
* ``logit_lens`` — what the model would say at each layer and position.
* ``agent_steps`` — agent runs as strips of steps, with their end.
* ``embedding_map`` — a two-dimensional map with the groups named on it.
* ``regime_map`` — which behaviour each pair of settings gives, failed runs hatched.
* ``token_links`` — arcs between the words of one sentence.
* ``picture_rows`` — input, truth, baseline and ours as pictures, one detail enlarged.
* ``parity`` — predicted against measured, with the typical error.
* ``input_effect`` — how an input changes the prediction, and which inputs matter.
* ``win_tie_loss`` — one method against each rival over many tasks, with the test.
* ``cost_parts`` — where the time or money goes, in real units with totals.
"""

from __future__ import annotations

import itertools
import math

import matplotlib.pyplot as plt
import numpy as np
from chart_common import (
    SpecError,
    error_bars,
    flag,
    ink_on,
    number_format,
    number_option,
    numbers,
    readable_ink,
    require_positive,
    scalar_number,
    type_name,
)
from chart_labels import category_axis, numeric_axis
from chart_style import (
    PALETTE,
    card_pt,
    content_axes,
    fix_log_ticks,
    literal,
    number,
    place_legend,
    place_point_label,
    series_marks,
)
from matplotlib import patheffects
from matplotlib.colors import LinearSegmentedColormap

INK = "#1A1A1A"
#: Text that explains rather than states: units, notes, names of the others.
QUIET = "#555555"
#: Marks that are there to compare with, not to be read one by one.
GREY = "#8A939D"
#: The same as a fill, light enough to stand behind the coloured one.
MUTED = "#C6CBD1"
#: Bands and rules behind the data.
PALE = "#E6E6E6"
BLUE, AMBER = PALETTE[0], PALETTE[1]
#: Worse to better: amber through white to blue, so a loss is never a red.
_WORSE_BETTER = ("#DE8F05", "#F3C985", "#FAFAFA", "#86BBDD", "#0173B2")


# --- shared pieces ----------------------------------------------------------


def _small() -> float:
    """Type for notes and numbers beside marks: a step under the tick labels, never under 7.5."""
    return max(7.5, float(plt.rcParams["font.size"]) - 2.0)


def _lone(ax) -> bool:
    """Whether this chart is the whole figure, not a cell of a ``panel``."""
    return len(content_axes(ax.figure)) == 1


def _alone(ax, kind: str, instead: str) -> None:
    """Refuse a panel's cell for a chart that has parts or columns of its own."""
    if not _lone(ax):
        raise SpecError(
            f"{kind!r} has parts of its own and does not fit a panel's cell. Give it a figure to "
            f"itself, or take {instead} in the panel."
        )


def _titled(ax) -> bool:
    """Whether a heading stands right above this plot: a panel cell's, or one asked for."""
    return not _lone(ax) or getattr(ax.figure, "aii_title_drawn", False)


def _title_room(ax, points: float) -> float:
    """The share of the plot's height that names over it need so as not to meet its title."""
    if not _titled(ax):
        return 0.0
    return min(0.3, points / 72 / (ax.figure.get_figheight() * ax.get_position().height))


def _set_height(ax, spec: dict, inches: float) -> None:
    """Give a lone chart the height its rows need, unless the spec pins ``aspect``."""
    if spec.get("aspect") or not _lone(ax):
        return
    ax.figure.set_figheight(inches)


def _objects(spec: dict, key: str, what: str, *, low: int = 1, high: int) -> list[dict]:
    """``spec[key]`` as a list of objects, with the count this chart can show."""
    raw = spec.get(key)
    if not isinstance(raw, list) or not raw:
        raise SpecError(f"'{key}' is missing — it holds {what}, one object each")
    for i, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise SpecError(f"{key}[{i}] must be an object, got {type_name(entry)}")
    if not low <= len(raw) <= high:
        raise SpecError(
            f"'{key}' has {len(raw)} entries and this chart reads with {low} to {high}. "
            "Show the ones the text speaks of and put the rest in a table."
        )
    return raw


def _name(entry: dict, where: str, key: str = "label") -> str:
    """The entry's drawn name; one that is missing leaves a mark nobody can identify."""
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"{where}.{key} is missing — every one here is named on the figure")
    return literal(value)


def _names(spec: dict, key: str, count: int | None = None) -> list[str]:
    """A list of drawn names, each different."""
    raw = spec.get(key)
    if not isinstance(raw, list) or not raw or not all(isinstance(v, str) for v in raw):
        raise SpecError(f"'{key}' must be a list of names")
    if count is not None and len(raw) != count:
        raise SpecError(f"'{key}' has {len(raw)} entries but {count} were expected")
    if len(set(raw)) != len(raw):
        raise SpecError(f"'{key}' names one thing twice, so its rows cannot be told apart")
    return [literal(v) for v in raw]


def _highlight(spec: dict, known: list[str]) -> set[str]:
    """The names in ``highlight``: these in colour, the others grey."""
    raw = spec.get("highlight")
    if raw is None:
        return set()
    wanted = [raw] if isinstance(raw, str) else raw
    if not isinstance(wanted, list) or not all(isinstance(v, str) for v in wanted):
        raise SpecError("'highlight' must be a name or a list of names")
    chosen = {literal(v) for v in wanted}
    if unknown := chosen - set(known):
        raise SpecError(
            f"'highlight' names {sorted(unknown)}, which this chart does not draw. "
            f"It has: {', '.join(known)}."
        )
    return chosen


def _signed(value: float, fmt: str) -> str:
    text = number(value, fmt)
    return f"+{text}" if value > 0 else text


def _bare(ax) -> None:
    """Hide the parent axes of a chart made of small ones, but keep its x label."""
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(visible=False)
    ax.patch.set_visible(False)


def _halo(width: float = 2.5) -> list:
    """A white rim, so a name on the map stays readable over its own points."""
    return [patheffects.withStroke(linewidth=width, foreground="white")]


def _rows_axis(ax, names: list[str]) -> np.ndarray:
    """One row per name, first at the top; the x grid carries the reading."""
    y = np.arange(len(names), dtype=float)
    ax.set_yticks(y, labels=names)
    ax.set_ylim(len(names) - 0.5, -0.5)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    return y


def _beside(ax, y: float, text: str, *, x: float = 1.02, **kwargs) -> None:
    """Text in a column to the right of the plot, at a row's height."""
    style = {"va": "center", "ha": "left", "fontsize": _small(), "color": INK} | kwargs
    ax.text(x, y, text, transform=ax.get_yaxis_transform(), clip_on=False, **style)


def _spread(wanted: list[float], gap: float) -> list[float]:
    """Positions as close to ``wanted`` as they can be, at least ``gap`` apart."""
    order = sorted(range(len(wanted)), key=lambda i: wanted[i])
    placed = [wanted[i] for i in order]
    for _ in range(200):
        moved = False
        for a, b in itertools.pairwise(range(len(placed))):
            short = gap - (placed[b] - placed[a])
            if short > 1e-9:
                placed[a] -= short / 2
                placed[b] += short / 2
                moved = True
        if not moved:
            break
    out = [0.0] * len(wanted)
    for slot, i in enumerate(order):
        out[i] = placed[slot]
    return out


# --- many small charts, one scale -------------------------------------------

MAX_CELLS = 16
MAX_COLOURED = 4
#: How the lines that are only there to compare with are told apart: up to three
#: by grey and dash, each with its name; past that they are one grey crowd.
_BACKGROUND = (("#7F7F7F", (0, (4, 1.8))), ("#A6A6A6", "-"), ("#8C8C8C", (0, (1, 1.6))))


def _cell_series(cells: list[dict]) -> list[tuple[str, list[dict]]]:
    """Each cell's title and its checked series."""
    out = []
    for c, cell in enumerate(cells):
        title = _name(cell, f"cells[{c}]", "title")
        entries = _objects(cell, "series", "this cell's lines", high=8)
        out.append((title, entries))
    return out


def _cell_line(entry: dict, where: str, shared_x) -> tuple[np.ndarray, np.ndarray, object]:
    values = numbers(entry.get("values"), f"{where}.values")
    raw_x = entry.get("x") if entry.get("x") is not None else shared_x
    x = (
        numbers(raw_x, f"{where}.x (or the shared 'x')", expect=values.size)
        if raw_x is not None
        else np.arange(1.0, values.size + 1)
    )
    spread = entry.get("errors")
    if spread is not None:
        spread = error_bars(spread, f"{where}.errors", expect=values.size)
    return x, values, spread


def render_small_multiples(ax, spec: dict) -> None:
    """The same small line chart once per task or model, all on one shared scale.

    For one question asked many times: the same dose on nine tasks, the same
    curve for six models. One scale for all cells is the point, so a tall curve
    is a large effect and cells compare at a glance. Choose over ``panel``,
    which gives every cell its own axis and legend, and over ``line`` past four
    or five lines, where they tangle.

    ``cells`` holds ``{"title", "series": [{"label", "values", "errors"}]}``;
    ``x`` is shared, or set per series. ``highlight`` colours those lines and
    turns the others grey. ``"backdrop": true`` (one line per cell) draws every
    other cell's line behind it in grey, so each is seen against the field.
    ``logx``, ``logy``, ``ncols``; ``hline`` and ``hline_label`` a reference
    value; ``error_label`` says what ``errors`` are (drawn for the coloured
    lines only, or the bands bury the cell).
    """
    cells = _objects(spec, "cells", "the small charts", low=2, high=MAX_CELLS)
    drawn = _cell_series(cells)
    names = list(
        dict.fromkeys(
            literal(entry["label"])
            for _, entries in drawn
            for entry in entries
            if isinstance(entry.get("label"), str) and entry["label"].strip()
        )
    )
    backdrop = flag(spec, "backdrop")
    if backdrop and any(len(entries) != 1 for _, entries in drawn):
        raise SpecError("'backdrop' compares one line per cell with the rest; a cell here has more")
    if not backdrop and any(len(entries) > 1 for _, entries in drawn):
        for c, (_, entries) in enumerate(drawn):
            for i, entry in enumerate(entries):
                _name(entry, f"cells[{c}].series[{i}]")
    chosen = _highlight(spec, names)
    coloured = [n for n in names if not chosen or n in chosen]
    if len(coloured) > MAX_COLOURED:
        raise SpecError(
            f"{len(coloured)} coloured lines in every small cell cannot be followed "
            f"(max {MAX_COLOURED}). Name the ones that matter in 'highlight'; the rest turn grey."
        )
    quiet = [n for n in names if n not in coloured]
    logx, logy = flag(spec, "logx"), flag(spec, "logy")
    usual = 3 if len(cells) in (5, 6, 9) else min(4, len(cells))
    ncols = int(number_option(spec, "ncols", usual, minimum=1, integer=True))
    if ncols > 6:
        raise SpecError(f"'ncols' is {ncols}: past 6 a cell is narrower than its own numbers")
    nrows = -(-len(cells) // ncols)
    _set_height(ax, spec, min(8.0, 1.45 * nrows + 0.85))

    lines = [
        [
            (entry, *_cell_line(entry, f"cells[{c}].series[{i}]", spec.get("x")))
            for i, entry in enumerate(entries)
        ]
        for c, (_, entries) in enumerate(drawn)
    ]
    every_x = np.concatenate([x for cell in lines for _, x, _, _ in cell])
    lows = np.concatenate(
        [v - (s if s is not None else 0) for cell in lines for _, _, v, s in cell]
    )
    highs = np.concatenate(
        [v + (s if s is not None else 0) for cell in lines for _, _, v, s in cell]
    )
    if logx:
        require_positive(every_x, "x", "x")
    if logy:
        require_positive(lows, "values (with their errors)", "y")
    hline = spec.get("hline")
    lo, hi = float(lows.min()), float(highs.max())
    if hline is not None:
        hline = scalar_number(hline, "hline")
        lo, hi = min(lo, hline), max(hi, hline)
    pad = 0.0 if logy else 0.06 * ((hi - lo) or 1.0)
    limits = spec.get("ylim") or ((lo / 1.2, hi * 1.2) if logy else (lo - pad, hi + pad))

    _bare(ax)
    gap_x, gap_y = 0.05, 0.24 / nrows + 0.06
    width = (1 - gap_x * (ncols - 1)) / ncols
    top = 1 - _title_room(ax, _small() * 1.6)
    height = (top - gap_y * (nrows - 1)) / nrows
    handles: dict[str, object] = {}
    for c, ((title, _), cell) in enumerate(zip(drawn, lines, strict=True)):
        row, col = divmod(c, ncols)
        sub = ax.inset_axes(
            [col * (width + gap_x), top - (row + 1) * height - row * gap_y, width, height]
        )
        if logx:
            sub.set_xscale("log")
        if logy:
            sub.set_yscale("log")
        sub.set_ylim(*limits)
        span = spec.get("xlim")
        if span:
            sub.set_xlim(*span)
        elif not logx:
            margin = 0.04 * float(np.ptp(every_x) or 1.0)
            sub.set_xlim(every_x.min() - margin, every_x.max() + margin)
        else:
            sub.set_xlim(every_x.min() / 1.15, every_x.max() * 1.15)
        if hline is not None:
            sub.axhline(hline, color=GREY, linewidth=0.8, linestyle=(0, (4, 2)), zorder=1)
        if backdrop:
            for other in lines:
                _, x, values, _ = other[0]
                sub.plot(x, values, color="#CFCFCF", linewidth=0.8, zorder=1.5)
        for entry, x, values, spread in cell:
            label = literal(entry["label"]) if entry.get("label") else None
            lead = backdrop or label is None or label in coloured
            crowd = False
            slot = coloured.index(label) if label in coloured and not backdrop else 0
            colour, dash = PALETTE[slot], series_marks(slot)[1]
            if not lead:
                crowd = len(quiet) > len(_BACKGROUND)
                colour, dash = ("#BDBDBD", "-") if crowd else _BACKGROUND[quiet.index(label)]
            line = sub.plot(
                x,
                values,
                color=colour,
                linewidth=1.8 if lead else 1.1,
                linestyle=dash,
                label=label,
                zorder=3 if lead else 2,
            )[0]
            if spread is not None and lead:
                sub.fill_between(
                    x, values - spread, values + spread, color=colour, alpha=0.18, linewidth=0
                )
            if label and not backdrop:
                handles.setdefault(label if lead or not crowd else "others", line)
        sub.set_title(title, fontsize=_small() + 0.5, loc="left", pad=3)
        sub.tick_params(labelsize=_small(), length=2.5)
        sub.locator_params(axis="y", nbins=4) if not logy else None
        if logx:
            _plain_log(sub)
        else:
            sub.locator_params(axis="x", nbins=4)
        if col:
            sub.tick_params(labelleft=False)
        if c + ncols < len(cells):
            sub.tick_params(labelbottom=False)
    ax.xaxis.labelpad = _small() + 9
    # The y numbers belong to the small charts, so the shared name is set clear of them here.
    ax.figure.canvas.draw()
    numbers_px = max(
        (tick.get_window_extent().width for sub in ax.child_axes for tick in sub.get_yticklabels()),
        default=0.0,
    )
    ax.yaxis.labelpad = numbers_px * 72 / ax.figure.dpi + 7
    if hline is not None and spec.get("hline_label"):
        handles[literal(spec["hline_label"])] = plt.Line2D(
            [], [], color=GREY, linewidth=0.8, linestyle=(0, (4, 2))
        )
    said = spec.get("error_label")
    if said and any(spread is not None for cell in lines for *_, spread in cell):
        handles[literal(said)] = plt.Rectangle((0, 0), 1, 1, color=GREY, alpha=0.35)
    _legend_above(ax, handles)


def _plain_log(ax) -> None:
    """Powers of ten written as 0.1, 1, 10, 100: the numbers the text uses."""
    fix_log_ticks(ax, "x")
    lo, hi = ax.get_xlim()
    if hi / lo >= 10 and lo >= 1e-3 and hi <= 1e6:
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.10g}"))


def _legend_above(ax, handles: dict[str, object], *, minimum: int = 2) -> None:
    """One key for the whole chart, in a line over it."""
    if len(handles) < minimum:
        return
    labels = list(handles)
    marks = [handles[label] for label in labels]
    size = plt.rcParams["legend.fontsize"]
    if _lone(ax) and _titled(ax):
        place_legend(
            ax.figure, marks, labels, loc="outside lower center", ncols=len(labels), fontsize=size
        )
        return
    if _lone(ax):
        place_legend(
            ax.figure, marks, labels, loc="outside upper left", ncols=len(labels), fontsize=size
        )
        return
    place_legend(
        ax,
        marks,
        labels,
        loc="lower left",
        bbox_to_anchor=(0, 1.02),
        ncols=min(3, len(labels)),
        borderaxespad=0.0,
        fontsize=size,
    )


# --- several measures over one x --------------------------------------------


def _rolling(values: np.ndarray, window: int) -> np.ndarray:
    """Centred running mean that shortens at the ends instead of inventing values there."""
    total = np.concatenate([[0.0], np.cumsum(values)])
    centre = np.arange(values.size)
    reach = np.minimum(np.minimum(centre, values.size - 1 - centre), window // 2)
    return (total[centre + reach + 1] - total[centre - reach]) / (2 * reach + 1)


def render_shared_x(ax, spec: dict) -> None:
    """Two to four measures stacked over one x axis, events and phases marked.

    For what moves together: loss, learning rate and test score over one
    training run; accuracy, fluency and norm over the layers. Each measure has
    its own strip and scale. Choose over a chart with two y axes, where the
    crossing of the lines is chosen by whoever set the scales, and over
    ``panel``, which repeats the x axis and cannot carry one event line through
    all measures.

    ``x`` is shared. ``rows`` holds ``{"ylabel", "series": [{"label",
    "values"}], "logy", "height"}``, at most three lines each, named at their
    end; a series may carry its own ``x`` when it was measured less often.
    ``"logx": true`` for a logarithmic x axis. ``smooth`` on a series draws its running mean over that many points with
    the raw values pale behind it. ``events`` are ``{"x", "label"}``, ``spans``
    ``{"from", "to", "label"}``.
    """
    rows = _objects(spec, "rows", "the measures", low=2, high=4)
    logx = flag(spec, "logx")
    heights = np.array(
        [
            number_option(row, "height", 1.0, minimum=0.2) if row.get("height") else 1.0
            for row in rows
        ]
    )
    _set_height(ax, spec, float(1.15 * heights.sum() + 0.8))
    _bare(ax)
    gap = 0.045
    named = any(spec.get(key) for key in ("events", "spans"))
    top = 1.0 - (_title_room(ax, _small() * 2.8) if named else 0.0)
    unit = (top - gap * (len(rows) - 1)) / heights.sum()
    subs, every_x = [], []
    order: list[str] = []
    for r, row in enumerate(rows):
        share = float(heights[r] * unit)
        sub = ax.inset_axes([0, top - share, 1, share])
        top -= share + gap
        subs.append(sub)
        if logx:
            sub.set_xscale("log")
        if flag(row, "logy"):
            sub.set_yscale("log")
        entries = _objects(row, "series", "this strip's lines", high=3)
        ends = []
        for i, entry in enumerate(entries):
            where = f"rows[{r}].series[{i}]"
            x, values, spread = _cell_line(entry, where, spec.get("x"))
            if flag(row, "logy"):
                require_positive(values, f"{where}.values", "y")
            if logx:
                require_positive(x, f"{where}.x", "x")
            every_x.append(x)
            label = _name(entry, where) if len(entries) > 1 else None
            if entry.get("label"):
                label = literal(entry["label"])
            if label and label not in order:
                order.append(label)
            colour = PALETTE[order.index(label) % len(PALETTE)] if label else INK
            window = int(number_option(entry, "smooth", 1, minimum=1, integer=True))
            if window > 1:
                if window > values.size // 3:
                    raise SpecError(
                        f"{where}.smooth is {window} of {values.size} points: a running mean "
                        "that long flattens what happened. Use at most a third of the points."
                    )
                sub.plot(x, values, color=colour, linewidth=0.6, alpha=0.35, zorder=2)
                values = _rolling(values, window)
            sub.plot(
                x,
                values,
                color=colour,
                linewidth=1.7,
                label=label,
                marker="o" if x.size <= 14 else None,
                markersize=3.2,
                clip_on=False,
                zorder=3,
            )
            if spread is not None:
                sub.fill_between(
                    x, values - spread, values + spread, color=colour, alpha=0.18, linewidth=0
                )
            ends.append((label, float(values[-1]), colour))
        sub.margins(y=0.1)
        inches = share * ax.figure.get_figheight() * 0.8
        fits = max(8, int(inches * 72 / (_small() * 0.5)))
        sub.set_ylabel(_wrapped(_name(row, f"rows[{r}]", "ylabel"), fits), fontsize=_small() + 0.5)
        sub.tick_params(labelsize=_small(), length=2.5)
        if not flag(row, "logy"):
            sub.locator_params(axis="y", nbins=4)
        if r < len(rows) - 1:
            sub.tick_params(labelbottom=False, bottom=False)
            sub.spines["bottom"].set_color("#CCCCCC")
        else:
            sub.spines["bottom"].set_visible(True)
        _name_line_ends(sub, ends, inches)
    ax.figure.align_ylabels(subs)
    joined = np.concatenate(every_x)
    lo, hi = float(joined.min()), float(joined.max())
    for sub in subs:
        sub.set_xlim(*(spec.get("xlim") or (lo, hi)))
    _mark_events(spec, subs, lo, hi)
    ax.xaxis.labelpad = _small() + 9


def _name_line_ends(sub, ends: list[tuple], inches: float) -> None:
    """Names at the right end of the lines, moved apart where the ends meet."""
    named = [(label, value, colour) for label, value, colour in ends if label]
    if not named:
        return
    lo, hi = sub.get_ylim()
    log = sub.get_yscale() == "log"

    def share(value: float) -> float:
        if log:
            return float((np.log(value) - np.log(lo)) / (np.log(hi) - np.log(lo)))
        return (value - lo) / (hi - lo)

    size = _small()
    gap = size * 1.15 / 72.0 / max(inches, 0.2)
    for (label, _, colour), y in zip(
        named, _spread([share(value) for _, value, _ in named], gap), strict=True
    ):
        sub.annotate(
            label,
            (1.0, min(max(y, 0.04), 0.98)),
            xycoords="axes fraction",
            xytext=(6, 0),
            textcoords="offset points",
            fontsize=size,
            color=readable_ink(colour),
            va="center",
        )


def _mark_events(spec: dict, subs: list, lo: float, hi: float) -> None:
    """Event lines and phase bands through every strip, named over the top one."""
    spans = spec.get("spans") or []
    events = spec.get("events") or []
    if not isinstance(spans, list) or not isinstance(events, list):
        raise SpecError("'events' and 'spans' are lists of objects")
    names = []
    for i, span in enumerate(spans):
        a, b = (scalar_number(span.get(k), f"spans[{i}].{k}") for k in ("from", "to"))
        if not lo <= a < b <= hi:
            raise SpecError(f"spans[{i}] runs {a:g} to {b:g}, outside the x range {lo:g} to {hi:g}")
        for sub in subs:
            sub.axvspan(a, b, color="#EFEFEF", linewidth=0, zorder=0)
        names.append(((a + b) / 2, _name(span, f"spans[{i}]"), QUIET))
    for i, event in enumerate(events):
        at = scalar_number(event.get("x"), f"events[{i}].x")
        if not lo <= at <= hi:
            raise SpecError(f"events[{i}] is at {at:g}, outside the x range {lo:g} to {hi:g}")
        for sub in subs:
            sub.axvline(at, color=INK, linewidth=0.8, linestyle=(0, (3, 2)), zorder=1)
        names.append((at, _name(event, f"events[{i}]"), INK))
    if len(names) > 5:
        raise SpecError(f"{len(names)} events and spans: more than 5 names do not fit over a chart")
    log = subs[0].get_xscale() == "log"
    inches = subs[0].figure.get_figwidth() * 0.8
    ends = [-np.inf, -np.inf]
    for at, name, colour in sorted(names):
        share = np.log(at / lo) / np.log(hi / lo) if log else (at - lo) / (hi - lo)
        half = len(name) * _small() * 0.25 / 72 + 0.05
        level = 0 if share * inches - half >= ends[0] else 1
        ends[level] = share * inches + half
        subs[0].annotate(
            name,
            (at, 1.0),
            xycoords=("data", "axes fraction"),
            xytext=(0, 3 + level * _small() * 1.3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=_small(),
            color=colour,
        )


# --- quality against cost ---------------------------------------------------


def render_cost_quality(ax, spec: dict) -> None:
    """Quality against cost, with the choices nothing beats joined and named.

    For which model, setting or budget to take. A point is on the frontier when
    nothing cheaper is as good; those are dark and named, the beaten ones grey.
    Several settings of one model are joined by a thin line. Choose over
    ``pareto``, which draws groups of runs in one colour each, when the reader
    must find the NAMES worth choosing.

    ``series`` holds one entry per model: ``label``, ``x`` (costs), ``values``
    (quality) and, for several settings, ``point_labels``. The cost axis is
    logarithmic unless ``"logx": false``. ``highlight`` colours your own
    entries blue. ``lower_is_better`` for an error rate. ``errors`` per point.
    """
    entries = _objects(spec, "series", "the models", low=2, high=20)
    logx = flag(spec, "logx", True)
    lower = flag(spec, "lower_is_better")
    names = [_name(entry, f"series[{i}]") for i, entry in enumerate(entries)]
    chosen = _highlight(spec, names)
    points = []
    for i, entry in enumerate(entries):
        cost = numbers(entry.get("x"), f"series[{i}].x")
        quality = numbers(entry.get("values"), f"series[{i}].values", expect=cost.size)
        if logx:
            require_positive(cost, f"series[{i}].x", "x")
        spread = entry.get("errors")
        if spread is not None:
            spread = error_bars(spread, f"series[{i}].errors", expect=cost.size)
        settings = entry.get("point_labels")
        if settings is not None and len(settings) != cost.size:
            raise SpecError(f"series[{i}].point_labels needs one name per point ({cost.size})")
        if cost.size > 1:
            order = np.argsort(cost)
            ax.plot(cost[order], quality[order], color=MUTED, linewidth=1.0, zorder=1.5)
        for k in range(cost.size):
            text = names[i] if settings is None else f"{names[i]}, {literal(settings[k])}"
            points.append(
                {
                    "x": float(cost[k]),
                    "y": float(quality[k]),
                    "e": None if spread is None else float(spread[k]),
                    "name": text,
                    "family": names[i],
                    "last": k == int(np.argmax(cost)),
                }
            )
    sign = -1.0 if lower else 1.0
    best = -np.inf
    frontier = []
    for point in sorted(points, key=lambda p: (p["x"], -sign * p["y"])):
        point["front"] = sign * point["y"] > best
        if point["front"]:
            best = sign * point["y"]
            frontier.append(point)
    seen = {p["family"] for p in points if p["front"]}
    if logx:
        ax.set_xscale("log")
    xs = np.array([p["x"] for p in points])
    left, right = (
        (xs.min() / 1.5, xs.max() * 1.9)
        if logx
        else (xs.min() - 0.06 * np.ptp(xs), xs.max() + 0.14 * np.ptp(xs))
    )
    ax.set_xlim(left, right)
    edge_x = [p["x"] for p in frontier] + [right]
    edge_y = [p["y"] for p in frontier] + [frontier[-1]["y"]]
    ax.step(edge_x, edge_y, where="post", color="#555555", linewidth=1.1, zorder=2)
    ax.margins(y=0.12)
    inches = ax.figure.get_figwidth() * ax.get_position().width
    for point in points:
        own = point["family"] in chosen
        colour = BLUE if own else "#333333" if point["front"] else "#A9B1B9"
        if point["e"] is not None:
            ax.errorbar(
                point["x"], point["y"], yerr=point["e"], fmt="none", ecolor=colour,
                elinewidth=0.9, zorder=2.5,
            )  # fmt: skip
        ax.scatter(
            [point["x"]],
            [point["y"]],
            s=44 if point["front"] or own else 26,
            marker="D" if own else "o",
            color=colour,
            edgecolors="white",
            linewidths=0.7,
            zorder=4 if point["front"] else 3,
        )
        beaten = point["last"] and point["family"] not in seen
        if point["front"] or own or beaten:
            strong = point["front"] or own
            text = point["name"] if strong else point["family"]
            needs = len(text) * _small() * 0.54 / 72 + 0.2
            place = (
                np.log(point["x"] / left) / np.log(right / left)
                if logx
                else (point["x"] - left) / (right - left)
            )
            # Free of the steps: above and left of a frontier point, below and right of any.
            # A name that would run over the edge takes the other side.
            to_left = place * inches > needs if point["front"] else (1 - place) * inches < needs
            place_point_label(
                ax,
                text,
                (point["x"], point["y"]),
                offset=(-5 if to_left else 5, 5 if to_left and point["front"] else -9),
                ha="right" if to_left else "left",
                fontsize=_small() if strong else _small() - 0.5,
                color=readable_ink(colour) if strong else QUIET,
            )
    ax.ticklabel_format(axis="y", useOffset=False)
    if logx:
        _plain_log(ax)


# --- who beats whom ---------------------------------------------------------


def render_win_matrix(ax, spec: dict) -> None:
    """Win rate of every system against every other, sorted, with the average.

    For head-to-head comparisons by judges or people. The row wins against the
    column; blue is more than half, amber less, the best system on top. Choose
    over ``heatmap``, which keeps the order of the log, prints both halves in
    one ramp without a middle and leaves the average to the reader, and over a
    rating alone, which hides a system that loses to one special rival.

    ``categories`` names the systems, ``matrix[i][j]`` is the percentage of
    comparisons that i won against j, with ``null`` on the diagonal; a pair may
    sum to less than 100, and the chart then says that the rest are ties.
    ``fmt`` is the numbers' format (``".0f"``). ``sort`` is on by default,
    ``false`` keeps the given order; ``highlight`` prints those names bold. Names too long for a
    column are written at the rows only, with the number their column carries.
    """
    names = _names(spec, "categories")
    n = len(names)
    if not 3 <= n <= 10:
        raise SpecError(
            f"{n} systems: a win matrix reads with 3 to 10. For two, state the number; for more, "
            "show the ratings with 'forest' and the few pairs that matter here."
        )
    raw = spec.get("matrix")
    if not isinstance(raw, list) or len(raw) != n:
        raise SpecError(f"'matrix' needs {n} rows, one per name in 'categories'")
    wins = np.full((n, n), np.nan)
    for i, row in enumerate(raw):
        if not isinstance(row, list) or len(row) != n:
            raise SpecError(f"matrix[{i}] needs {n} entries, with null on the diagonal")
        for j, value in enumerate(row):
            if i != j:
                wins[i, j] = scalar_number(value, f"matrix[{i}][{j}]")
            elif value is not None:
                raise SpecError(f"matrix[{i}][{i}] must be null: a system does not play itself")
    known = wins[~np.isnan(wins)]
    if known.min() < 0 or known.max() > 100:
        raise SpecError("'matrix' holds percentages from 0 to 100")
    if known.max() <= 1:
        raise SpecError("'matrix' looks like shares of 1. Pass percentages, 0 to 100.")
    for i, j in itertools.combinations(range(n), 2):
        if wins[i, j] + wins[j, i] > 100.5:
            raise SpecError(
                f"{names[i]!r} and {names[j]!r} win {wins[i, j]:g} % and {wins[j, i]:g} % against "
                "each other, more than 100 % together. The row's wins are the column's losses."
            )
    ties = any(wins[i, j] + wins[j, i] < 99.5 for i, j in itertools.combinations(range(n), 2))
    average = np.nanmean(wins, axis=1)
    order = np.argsort(-average, kind="stable") if flag(spec, "sort", True) else np.arange(n)
    wins, average, names = wins[np.ix_(order, order)], average[order], [names[i] for i in order]
    bold = _highlight(spec, names)
    old = names
    fmt = number_format(spec, "fmt", ".0f")
    _set_height(ax, spec, 0.36 * n + 0.95)
    cmap = LinearSegmentedColormap.from_list("worse_better", _WORSE_BETTER)
    image_kw = {"cmap": cmap, "vmin": -10, "vmax": 110, "aspect": "auto"}
    cmap.set_bad("#F4F4F4")
    image = ax.imshow(np.ma.masked_invalid(wins), **image_kw)
    size = min(float(plt.rcParams["font.size"]) - 1, 10)
    for i in range(n):
        for j in range(n):
            if i != j:
                ink = ink_on(cmap(image.norm(wins[i, j])))
                ax.text(
                    j,
                    i,
                    number(wins[i, j], fmt),
                    ha="center",
                    va="center",
                    fontsize=size,
                    color=ink,
                )
        weight = "bold" if names[i] in bold else "normal"
        ax.text(
            n + 0.12, i, number(average[i], fmt), ha="center", va="center",
            fontsize=size, color=INK, fontweight=weight,
        )  # fmt: skip
    ax.set_xlim(-0.5, n + 0.62)
    if ties:
        ax.annotate(
            "Where a pair adds up to less than 100, the rest are ties.", (0, 0),
            xycoords="axes fraction", xytext=(0, -5), textcoords="offset points",
            ha="left", va="top", fontsize=_small(), color=QUIET,
        )  # fmt: skip
    # A name wider than its column is written once, at its row, with a number
    # that the column then carries. Lines break at spaces, so a word is the limit.
    column = ax.figure.get_figwidth() * 0.62 / (n + 1.12)
    word = max(len(part) for name in names for part in name.split())
    lines = max(len(_wrapped(name, max(word, 9)).splitlines()) for name in names)
    tick = float(plt.rcParams["xtick.labelsize"])
    if word * tick * 0.5 / 72 > column or lines > 2:
        heads = [str(i + 1) for i in range(n)]
        names = [f"{name}  {i + 1}" for i, name in enumerate(names)]
        bold = {f"{name}  {i + 1}" for i, name in enumerate(old) if name in bold}
    else:
        heads = names
    ax.set_xticks([*range(n), n + 0.12], labels=[*heads, "average"])
    ax.set_yticks(range(n), labels=names)
    for label in [*ax.get_xticklabels(), *ax.get_yticklabels()]:
        if label.get_text() in bold:
            label.set_fontweight("bold")
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.xaxis.labelpad = 7
    ax.tick_params(length=0)
    for edge in np.arange(0.5, n - 0.5):
        ax.axhline(edge, xmax=n / (n + 1.12), color="white", linewidth=1.2)
        ax.axvline(edge, color="white", linewidth=1.2)
    ax.grid(visible=False)
    for spine in ax.spines.values():
        spine.set_visible(False)


# --- judges against people --------------------------------------------------


def _agreement(a: list, b: list, measure: str) -> float:
    """Raw agreement in percent, or Cohen's kappa (quadratic weights for scores).

    Over the items both rated: ``None`` is an item a rater left out.
    """
    both = [(x, y) for x, y in zip(a, b, strict=True) if x is not None and y is not None]
    if len(both) < 10:
        raise SpecError(f"two raters share {len(both)} rated items; agreement needs at least 10")
    a, b = [x for x, _ in both], [y for _, y in both]
    if measure == "percent":
        return 100.0 * float(np.mean([x == y for x, y in zip(a, b, strict=True)]))
    levels = sorted(set(a) | set(b))
    place = {level: k for k, level in enumerate(levels)}
    table = np.zeros((len(levels), len(levels)))
    for x, y in zip(a, b, strict=True):
        table[place[x], place[y]] += 1
    table /= table.sum()
    expected = np.outer(table.sum(axis=1), table.sum(axis=0))
    if measure == "weighted_kappa":
        scores = np.asarray(levels, dtype=float)
        cost = (scores[:, None] - scores[None, :]) ** 2
    else:
        cost = 1.0 - np.eye(len(levels))
    chance = float((cost * expected).sum())
    if chance == 0:
        raise SpecError(
            "two raters gave one and the same rating to every item: no agreement to rate"
        )
    return 1.0 - float((cost * table).sum()) / chance


_MEASURES = {
    "kappa": "Agreement with people (Cohen's kappa)",
    "weighted_kappa": "Agreement with people (weighted kappa)",
    "percent": "Same rating as a person (% of items)",
}


def render_judge_agreement(ax, spec: dict) -> None:
    """How well each automatic judge agrees with people, beside how well people agree.

    The question behind every result scored by a model: may the judge stand in
    for a person? The band is the agreement of the people with one another, so
    a judge inside it is as good as one more person. Computed here from the
    ratings. Choose over ``corr`` of all raters, where the reader has to find
    the human block, and over ``bland_altman``, which needs a measured scale.

    ``raters`` holds ``{"label", "ratings", "human": true}`` with the same items
    in the same order, ``null`` for one left out; two people at least. ``measure`` is ``kappa`` (labels,
    the default), ``weighted_kappa`` (scores such as 1 to 5) or ``percent``.
    Small marks are the agreement with each person, the large one the mean.
    """
    raters = _objects(spec, "raters", "the judges and the people", low=3, high=16)
    measure = spec.get("measure", "kappa")
    if measure not in _MEASURES:
        raise SpecError(f"'measure' must be one of {', '.join(_MEASURES)}, got {measure!r}")
    people, judges = [], []
    items = None
    for i, rater in enumerate(raters):
        ratings = rater.get("ratings")
        if not isinstance(ratings, list) or len(ratings) < 10:
            raise SpecError(f"raters[{i}].ratings needs the rating of every item, at least 10")
        items = items or len(ratings)
        if len(ratings) != items:
            raise SpecError(f"raters[{i}].ratings has {len(ratings)} items, the first has {items}")
        if measure == "weighted_kappa":
            ratings = [
                None if v is None else scalar_number(v, f"raters[{i}].ratings[{k}]")
                for k, v in enumerate(ratings)
            ]
        elif not all(v is None or isinstance(v, str | int | float) for v in ratings):
            raise SpecError(f"raters[{i}].ratings holds an entry that is no label")
        (people if flag(rater, "human") else judges).append((_name(rater, f"raters[{i}]"), ratings))
    if len(people) < 2 or not judges:
        raise SpecError(
            'this chart needs at least two raters with "human": true, whose agreement with each '
            "other is the scale, and at least one judge"
        )
    among = [_agreement(a, b, measure) for (_, a), (_, b) in itertools.combinations(people, 2)]
    scored = [(name, [_agreement(r, h, measure) for _, h in people]) for name, r in judges]
    scored.sort(key=lambda s: -float(np.mean(s[1])))
    y = _rows_axis(ax, [name for name, _ in scored])
    _set_height(ax, spec, 0.36 * len(scored) + 1.35)
    low, high = min(among), max(among)
    if high - low < 1e-9:
        low, high = low - 0.004, high + 0.004
    band = ax.axvspan(low, high, color="#D9D9D9", linewidth=0, zorder=0)
    fmt = ".0f" if measure == "percent" else ".2f"
    for row, (_, values) in zip(y, scored, strict=True):
        average = float(np.mean(values))
        colour = BLUE if average >= low else GREY
        ax.plot([min(values), max(values)], [row, row], color=colour, linewidth=1.0, alpha=0.6)
        ax.scatter(values, [row] * len(values), s=16, color=colour, alpha=0.55, linewidths=0)
        ax.scatter(
            [average], [row], s=62, color=colour, edgecolors="white", linewidths=0.8, zorder=4
        )
        _beside(ax, row, number(average, fmt), color=readable_ink(colour))
    if not spec.get("xlabel"):
        ax.set_xlabel(_MEASURES[measure])
    ax.margins(x=0.06)
    dot = plt.Line2D([], [], color=INK, marker="o", linestyle="", markersize=7)
    small = plt.Line2D([], [], color=INK, marker="o", linestyle="", markersize=3.6, alpha=0.6)
    _legend_above(ax, {"mean": dot, "with one person": small, "people with each other": band})


# --- where answers go wrong -------------------------------------------------


def render_error_kinds(ax, spec: dict) -> None:
    """Which kinds of error each system makes, one column per kind, one scale.

    For the error analysis: two systems with the same score may fail in
    different ways. Every kind starts on its own zero line, so lengths compare
    down a column, and the largest kind of each system is blue. Choose over
    ``stacked_pct``, where only the first part starts on a common line and
    every other one floats.

    ``categories`` are the systems, ``series`` the kinds with their ``values``;
    ``total`` is the number of answers judged (one number or one per system):
    counts are then drawn as percent of all answers and add up to the share
    that was wrong, printed in a column of its own. Without it the values are
    drawn as given and ``xlabel`` says what they are. ``unit`` is printed behind
    the numbers, ``fmt`` is their format.
    """
    names = _names(spec, "categories")
    kinds = _objects(spec, "series", "the kinds of error", low=2, high=7)
    if len(names) > 14:
        raise SpecError(f"{len(names)} systems: past 14 rows use 'heatmap'")
    labels = [_name(kind, f"series[{k}]") for k, kind in enumerate(kinds)]
    table = np.vstack(
        [
            error_bars(kind.get("values"), f"series[{k}].values", expect=len(names))
            for k, kind in enumerate(kinds)
        ]
    )
    if table.max() <= 0:
        raise SpecError("every value is zero: there is no error to show")
    total = spec.get("total")
    unit = literal(spec.get("unit") or "")
    share = ax.figure.get_figwidth() * 0.8 / (len(labels) + (0.6 if total is not None else 0))
    if _lone(ax) and share < 0.72:
        raise SpecError(
            f"{len(labels)} kinds of error leave {share:.1f} inches for each. Join the rare kinds "
            "to 'other', or draw the figure across the full text width."
        )
    y = _rows_axis(ax, names)
    _set_height(ax, spec, 0.33 * len(names) + 1.05)
    if _titled(ax):
        ax.set_ylim(len(names) - 0.5, -1.9)
    # A card's numbers are larger: shorter bars keep them off the next column.
    step, room = 1.0, 0.66 if card_pt(ax, _small()) == _small() else 0.5
    first = 0.0
    if total is not None:
        counts = (
            np.full(len(names), scalar_number(total, "total"))
            if not isinstance(total, list)
            else numbers(total, "total", expect=len(names))
        )
        wrong = table.sum(axis=0)
        if np.any(wrong > counts + 1e-9):
            row = int(np.argmax(wrong - counts))
            raise SpecError(
                f"{names[row]!r} has {wrong[row]:g} errors in {counts[row]:g} answers. Each wrong "
                "answer belongs to one kind; count its main one."
            )
        # One unit in the whole picture: the kinds add up to the share that was wrong.
        table = 100 * table / counts
        first = 0.62
        if not spec.get("xlabel"):
            ax.set_xlabel("% of all answers")
    whole = np.allclose(table, np.round(table), atol=0.02)
    fmt = number_format(spec, "fmt", ".0f" if whole else ".1f")
    if total is not None:
        for i, share_wrong in enumerate(table.sum(axis=0)):
            ax.text(
                0.28, i, number(share_wrong, fmt) + unit, ha="center", va="center",
                fontsize=_small() + 0.5, color=INK, fontweight="bold",
            )  # fmt: skip
        ax.text(0.28, -0.62, "all\nerrors", ha="center", va="bottom", fontsize=_small(), color=INK)
    main = np.argmax(table, axis=0)
    for k, label in enumerate(labels):
        left = first + k * step
        ax.plot([left, left], [-0.42, len(names) - 0.58], color="#BBBBBB", linewidth=0.8)
        for row in y:
            i = int(row)
            width = room * table[k, i] / table.max()
            colour = BLUE if main[i] == k else MUTED
            ax.barh(row, width, left=left, height=0.56, color=colour)
            ax.text(
                left + width + 0.035, row, number(table[k, i], fmt) + unit, va="center",
                fontsize=_small(), color=readable_ink(BLUE) if main[i] == k else QUIET,
            )  # fmt: skip
        ax.text(
            left, -0.62, _wrapped(label, 13), ha="left", va="bottom", fontsize=_small(), color=INK
        )
    ax.set_xlim(-0.02, first + len(labels) * step - 0.05)
    ax.set_xticks([])
    ax.grid(visible=False)
    ax.spines["bottom"].set_visible(False)
    _legend_above(
        ax,
        {"most frequent error of the system": plt.Rectangle((0, 0), 1, 1, color=BLUE)},
        minimum=1,
    )


def _wrapped(text: str, width: int) -> str:
    import textwrap

    return "\n".join(textwrap.wrap(text, width, break_long_words=False)) or text


# --- parts taken out --------------------------------------------------------


def render_ablation(ax, spec: dict) -> None:
    """What the score becomes when each part is taken out alone.

    One row per part, sorted by the loss. The line is the full system and the
    band its own spread, so a part whose loss stays inside the band has shown
    nothing and is grey. Blue is a part that helps, amber one the system is
    better without. Choose over ``waterfall``, which takes parts out one
    after another and so depends on their order, and over ``bar``, where the
    reader subtracts in their head.

    ``full`` is ``{"label", "value", "error"}``, ``parts`` a list of the same.
    ``error_label`` says what the errors are, ``fmt`` how the numbers are
    written (``".1f"``). ``lower_is_better`` for a loss or
    an error rate; ``"sort": false`` keeps the given order.
    """
    full = spec.get("full")
    if not isinstance(full, dict):
        raise SpecError('\'full\' is missing — the whole system: {"label", "value", "error"}')
    parts = _objects(spec, "parts", "the parts taken out", low=2, high=16)
    top = scalar_number(full.get("value"), "full.value")
    spread = float(error_bars([full.get("error", 0)], "full.error")[0])
    fmt = number_format(spec, "fmt", ".1f")
    sign = -1.0 if flag(spec, "lower_is_better") else 1.0
    rows = []
    for i, part in enumerate(parts):
        value = scalar_number(part.get("value"), f"parts[{i}].value")
        error = float(error_bars([part.get("error", 0)], f"parts[{i}].error")[0])
        rows.append((_name(part, f"parts[{i}]"), value, error))
    if flag(spec, "sort", True):
        rows.sort(key=lambda r: sign * r[1])
    _set_height(ax, spec, 0.34 * (len(rows) + 1) + 0.8)
    y = _rows_axis(ax, [_name(full, "full"), *(name for name, _, _ in rows)])
    ax.axvline(top, color=INK, linewidth=1.0, zorder=1)
    if spread:
        ax.axvspan(top - spread, top + spread, color=PALE, linewidth=0, zorder=0)
    ax.errorbar(
        [top], [0], xerr=[[spread], [spread]] if spread else None, fmt="o", color=INK,
        markersize=6, elinewidth=1.2, zorder=4,
    )  # fmt: skip
    _beside(ax, 0, number(top, fmt), fontweight="bold")
    for row, (_, value, error) in zip(y[1:], rows, strict=True):
        change = value - top
        shown = abs(change) > (spread**2 + error**2) ** 0.5
        colour = GREY if not shown else BLUE if sign * change < 0 else AMBER
        ax.plot([top, value], [row, row], color=colour, linewidth=5, alpha=0.32, zorder=2,
                solid_capstyle="butt")  # fmt: skip
        ax.errorbar(
            [value], [row], xerr=[[error], [error]] if error else None, fmt="o", color=colour,
            markersize=6, elinewidth=1.2, zorder=4,
        )  # fmt: skip
        _beside(ax, row, _signed(change, fmt), color=readable_ink(colour))
    ax.margins(x=0.06)
    ax.get_yticklabels()[0].set_fontweight("bold")
    if spec.get("error_label") and _lone(ax):
        _note(ax, literal(spec["error_label"]))
    elif spec.get("error_label"):
        # In a panel the line above the plot belongs to the cell's title: a row of its own here.
        ax.set_ylim(len(rows) + 1.5, -0.5)
        ax.text(
            0.5, len(rows) + 1, literal(spec["error_label"]), transform=ax.get_yaxis_transform(),
            ha="center", va="center", fontsize=_small(), color=QUIET,
        )  # fmt: skip


def _note(ax, text: str) -> None:
    """One quiet line under the plot's right end: what bars and bands stand for."""
    ax.annotate(
        text, (1.0, 1.0), xycoords="axes fraction", xytext=(0, 3), textcoords="offset points",
        ha="right", va="bottom", fontsize=_small(), color=QUIET,
    )  # fmt: skip


# --- values beside the range of chance --------------------------------------


def render_above_noise(ax, spec: dict) -> None:
    """Each result beside the range that chance alone gives for that very row.

    For probes against shuffled labels, steering against random directions,
    screens with a permutation test: where nothing is happening the value is
    not zero, and the noise differs from row to row. The grey bar is what
    chance gives, a filled blue dot lies outside it, a hollow one inside.
    Choose over ``forest``, which draws the doubt around the ESTIMATE and one
    null line for all rows, and over ``bar`` with a tick for the floor.

    ``categories`` name the rows, ``values`` are the results, ``chance`` one
    ``[low, high]`` per row; ``chance_label`` says how that range was made.
    ``errors`` are optional. Rows are sorted by value unless ``"sort": false``.
    """
    names = _names(spec, "categories")
    if len(names) > 24:
        raise SpecError(
            f"{len(names)} rows do not fit a page. Show at most 24 and say how many more"
        )
    values = numbers(spec.get("values"), "values", expect=len(names))
    raw = spec.get("chance")
    if not isinstance(raw, list) or len(raw) != len(names):
        raise SpecError(f"'chance' needs one [low, high] per row ({len(names)})")
    ranges = np.array([numbers(pair, f"chance[{i}]", expect=2) for i, pair in enumerate(raw)])
    if np.any(ranges[:, 0] > ranges[:, 1]):
        raise SpecError("'chance' holds a pair with low above high")
    spread = spec.get("errors")
    spread = None if spread is None else error_bars(spread, "errors", expect=len(names))
    if flag(spec, "sort", True):
        order = np.argsort(-values, kind="stable")
        names, values, ranges = [names[i] for i in order], values[order], ranges[order]
        spread = None if spread is None else spread[order]
    _set_height(ax, spec, 0.27 * len(names) + 1.15)
    y = _rows_axis(ax, names)
    ax.barh(
        y, ranges[:, 1] - ranges[:, 0], left=ranges[:, 0], height=0.6, color="#DADADA", zorder=1
    )
    outside = (values < ranges[:, 0]) | (values > ranges[:, 1])
    if spread is not None:
        ax.hlines(y, values - spread, values + spread, color=np.where(outside, BLUE, GREY),
                  linewidth=1.2, zorder=2)  # fmt: skip
    ax.scatter(
        values[outside], y[outside], s=44, color=BLUE, edgecolors="white", linewidths=0.7, zorder=3
    )
    ax.scatter(
        values[~outside], y[~outside], s=34, facecolors="white", edgecolors="#6E6E6E",
        linewidths=1.2, zorder=3,
    )  # fmt: skip
    ax.use_sticky_edges = False
    ax.margins(x=0.04)
    mark = {"marker": "o", "linestyle": ""}
    handles = {
        "above or below chance": plt.Line2D([], [], color=BLUE, markersize=6.5, **mark),
        "within chance": plt.Line2D(
            [], [], markerfacecolor="white", markeredgecolor="#6E6E6E", markersize=6, **mark
        ),
        literal(spec.get("chance_label") or "range of chance"): plt.Rectangle(
            (0, 0), 1, 1, color="#DADADA"
        ),
    }
    _legend_above(ax, handles)


# --- what the model would say at each layer ---------------------------------


_LENS_BLUES = ("#F4F8FB", "#C3DBEC", "#7FB5D8")


def render_logit_lens(ax, spec: dict) -> None:
    """The model's best guess at every layer and position, shaded by probability.

    For reading a hidden state as the next word: where along the depth the
    answer appears. Each cell holds the word the model would say next, the shade
    its probability, and a frame marks the cells that already say the answer.
    Four or five positions show the point; the last ones matter. Choose over ``heatmap``,
    which shows the probability and not the word, and over ``seqheat``, which
    has one row of values for the whole text.

    ``tokens`` are the input words along the bottom, ``layers`` the layer names
    from the first to the last (drawn upwards), ``top[l][t]`` the guess,
    ``prob[l][t]`` its probability from 0 to 1. ``answer`` is the word to frame.
    Guesses less likely than ``pale_below`` (0.25) are printed pale.
    ``cbar_label`` names the shading ("Probability of the guessed next word").
    """
    tokens = spec.get("tokens")
    if not isinstance(tokens, list) or not all(isinstance(t, str) for t in tokens):
        raise SpecError("'tokens' must be the list of input words")
    layers = [literal(v) for v in spec.get("layers") or []]
    if not layers:
        raise SpecError("'layers' is missing — the layer of every row")
    if not 2 <= len(tokens) <= 11:
        raise SpecError(f"{len(tokens)} positions: 2 to 11 leave room for a word in each cell")
    if len(layers) > 16:
        raise SpecError(f"{len(layers)} layers: show every second or third, at most 16")
    guesses, chances = spec.get("top"), spec.get("prob")
    if not isinstance(guesses, list) or len(guesses) != len(layers):
        raise SpecError(f"'top' needs one row of words per layer ({len(layers)})")
    if not isinstance(chances, list) or len(chances) != len(layers):
        raise SpecError(f"'prob' needs one row of probabilities per layer ({len(layers)})")
    grid = np.vstack(
        [numbers(row, f"prob[{i}]", expect=len(tokens)) for i, row in enumerate(chances)]
    )
    if grid.min() < 0 or grid.max() > 1:
        raise SpecError("'prob' holds probabilities, from 0 to 1")
    answer = spec.get("answer")
    pale = number_option(spec, "pale_below", 0.25, minimum=0.0)
    _set_height(ax, spec, 0.29 * len(layers) + 1.15)
    # The light part of the ramp only: every word stays dark on a light cell.
    shades = LinearSegmentedColormap.from_list("lens", _LENS_BLUES)
    image = ax.imshow(grid, cmap=shades, vmin=0, vmax=1, aspect="auto", origin="lower")
    size = _small()
    cell = ax.figure.get_figwidth() * ax.get_position().width / len(tokens)
    widest = max((str(t) for t in tokens), key=len)
    if len(widest) * (size + 0.5) * 0.5 / 72 > cell:
        raise SpecError(
            f"the input word {widest!r} is wider than its column. Show fewer positions (the last "
            "ones matter most) or draw the figure across the full text width."
        )
    hits = 0
    for i, row in enumerate(guesses):
        if not isinstance(row, list) or len(row) != len(tokens):
            raise SpecError(f"top[{i}] needs {len(tokens)} words, one per position")
        for j, word in enumerate(row):
            text = str(word)
            if len(text) * size * 0.5 / 72 > cell * 1.02:
                raise SpecError(
                    f"top[{i}][{j}] is {text!r}, too long for its cell. Show fewer positions, or "
                    "cut the word with … and give it in the caption."
                )
            # As pale as small type may be on this cell's shade, and no paler.
            faint = readable_ink("#9299A0", shades(grid[i, j]), minimum=4.55)
            right = answer is not None and text.strip() == str(answer).strip()
            ax.text(
                j, i, literal(text), ha="center", va="center", fontsize=size,
                color=faint if grid[i, j] < pale and not right else "black", fontweight="bold" if right else "normal",
            )  # fmt: skip
            if right:
                hits += 1
                ax.add_patch(
                    plt.Rectangle(
                        (j - 0.46, i - 0.44), 0.92, 0.88, fill=False, edgecolor=AMBER,
                        linewidth=1.8, zorder=4,
                    )
                )  # fmt: skip
    if answer is not None and not hits:
        raise SpecError(f"'answer' is {answer!r} and no cell of 'top' holds it")
    _token_axis(ax, tokens)
    if not spec.get("xlabel"):
        ax.set_xlabel("Input up to this word")
    ax.set_yticks(range(len(layers)), labels=layers)
    ax.tick_params(axis="x", length=0)
    category_axis(ax, "x")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    # Layer numbers are a scale; named layers are a category, with names only.
    numeric_layers = True
    for layer in layers:
        cleaned = str(layer).strip().replace(",", "").replace("−", "-").replace("%", "")
        try:
            float(cleaned)
        except ValueError:
            numeric_layers = False
            break
    if numeric_layers:
        numeric_axis(ax, "y")
        ax.spines["left"].set_visible(True)
        ax.tick_params(axis="y", length=float(plt.rcParams["ytick.major.size"]))
    else:
        category_axis(ax, "y")
        ax.tick_params(axis="y", length=0)
    ax.grid(visible=False)
    bar = ax.figure.colorbar(
        image, ax=ax, fraction=0.03, pad=0.015, aspect=30, ticks=[0, 0.5, 1],
    )  # fmt: skip
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0, labelsize=size)
    bar.set_label(
        literal(spec.get("cbar_label") or "Probability of the guessed next word"),
        fontsize=size + 0.5,
    )
    if answer is not None:
        frame = plt.Rectangle((0, 0), 1, 1, fill=False, edgecolor=AMBER, linewidth=1.8)
        _legend_above(ax, {f"the answer, “{literal(answer)}”": frame}, minimum=1)


def _token_axis(ax, tokens: list[str]) -> None:
    """Input words along the axis; a repeated word is told apart by its position."""
    ax.set_xticks(range(len(tokens)))
    ax.set_xticklabels([])
    for j, token in enumerate(tokens):
        ax.annotate(
            literal(token), (j, 0), xycoords=("data", "axes fraction"), xytext=(0, -5),
            textcoords="offset points", ha="center", va="top", fontsize=_small() + 0.5, color=INK,
        )  # fmt: skip
    ax.xaxis.labelpad = _small() + 5


# --- runs of an agent -------------------------------------------------------

#: The kinds the text is about, in the order of ``highlight``, and the ground they stand on.
_STEP_TONES = (BLUE, AMBER, "#3F474E")
_STEP_GREYS = ("#D3D7DB", "#EDEFF1", "#BCC3C9", "#F6F7F8", "#A8B0B7")
_GOOD_END, _BAD_END = readable_ink(PALETTE[2]), "#8F5A00"


def _grouped_runs(runs: list[dict]) -> tuple[list[str], np.ndarray, list[tuple[float, str]]]:
    """Each run's name and row, and a heading with its row for every group of runs."""
    if not any(run.get("group") for run in runs):
        names = [_name(run, f"runs[{r}]") for r, run in enumerate(runs)]
        return names, np.arange(len(runs), dtype=float), []
    names, rows, heads = [], [], []
    at, count, done = -1.0, 0, set()
    for r, run in enumerate(runs):
        group = _name(run, f"runs[{r}]", "group")
        if not heads or group != heads[-1][1]:
            if group in done:
                raise SpecError(f"runs[{r}].group is {group!r} again: put its runs side by side")
            done.add(group)
            at += 1.0 if not heads else 1.2
            heads.append((at, group))
            count = 0
        at += 0.85 if not count else 1.0
        count += 1
        names.append(_name(run, f"runs[{r}]") if run.get("label") else str(count))
        rows.append(at)
    return names, np.array(rows), heads


def render_agent_steps(ax, spec: dict) -> None:
    """Agent runs as strips of steps, coloured by what the agent did, with their end.

    For how agents work rather than how often they succeed: who reads first,
    who edits and tests in a loop, where a run stalls. One strip per run, one
    cell per step. Choose over ``timeline``, whose bars have start and end
    times and one row per task, and over ``catmap``, which wants a full grid
    where runs differ in length.

    ``runs`` holds ``{"label", "steps", "outcome", "solved": true}``; ``steps``
    is a list of kinds in order. To compare systems give each run a ``group``
    instead of a ``label``: the name stands once over its runs, which are
    numbered, and a gap parts the groups. ``kinds`` lists the kinds in the order
    of the key (at most 6); the first letter of each is printed in its cells, so
    it reads in grey too. ``highlight`` names up to three kinds the text is
    about: blue, amber and near black in the order given, the others light grey,
    which shows a pattern far better than five colours side by side. Say in
    ``outcome`` what stopped a run ("ran out of steps").
    """
    runs = _objects(spec, "runs", "the agent runs", high=16)
    kinds = _names(spec, "kinds")
    if len(kinds) > 6:
        raise SpecError(
            f"{len(kinds)} kinds of step: more than 6 cannot be told apart. Merge some."
        )
    letters = [kind.strip()[0].upper() for kind in kinds]
    clear = len(set(letters)) == len(letters)
    chosen = _highlight(spec, kinds)
    if len(chosen) > 3:
        raise SpecError("'highlight' holds at most 3 kinds of step; the others give the ground")
    bright, greys = iter([*PALETTE[:4], "#7A7A7A", PALETTE[7]]), iter(_STEP_GREYS)
    if chosen:
        asked = spec["highlight"] if isinstance(spec["highlight"], list) else [spec["highlight"]]
        tones = dict(zip(dict.fromkeys(literal(kind) for kind in asked), _STEP_TONES, strict=False))
        colours = [tones[kind] if kind in chosen else next(greys) for kind in kinds]
    else:
        colours = [next(bright) for _ in kinds]
    known = {literal(kind): i for i, kind in enumerate(spec["kinds"])}
    strips = []
    for r, run in enumerate(runs):
        steps = run.get("steps")
        if not isinstance(steps, list) or not steps:
            raise SpecError(f"runs[{r}].steps must list the kind of every step")
        if unknown := {str(s) for s in steps} - set(spec["kinds"]):
            raise SpecError(f"runs[{r}].steps has {sorted(unknown)}, not in 'kinds'")
        strips.append([known[literal(s)] for s in steps])
    longest = max(len(s) for s in strips)
    if longest > 120:
        raise SpecError(f"a run has {longest} steps: past 120 a cell is thinner than a hair")
    names, y, heads = _grouped_runs(runs)
    _set_height(ax, spec, 0.33 * (y[-1] + 1) + 1.2)
    _rows_axis(ax, names)
    ax.set_yticks(y, labels=names if not heads else [""] * len(names))
    ax.set_ylim(y[-1] + 0.5, -0.5)
    for row, name in zip(y, names, strict=True) if heads else ():
        # Written as text: the numbers start again in every group.
        _beside(ax, row, name, x=-0.01, ha="right", fontsize=plt.rcParams["ytick.labelsize"])
    for at, head in heads:
        ax.text(0.5, at, head, ha="left", va="center", fontsize=_small() + 1, fontweight="bold",
                color=INK)  # fmt: skip
    # What the names left of the strips and the ends right of them leave for the steps.
    beside = max(map(len, names))
    beside += max(len(str(run.get("outcome") or "")) for run in runs)
    cell = (ax.figure.get_figwidth() * 0.93 - beside * _small() * 0.5 / 72 - 0.3) / longest
    size = _small() - 0.5
    lettered = clear and cell > 0.105
    for r, (row, strip) in enumerate(zip(y, strips, strict=True)):
        for s, kind in enumerate(strip):
            ax.barh(row, 1.0, left=s + 0.5, height=0.66, color=colours[kind], edgecolor="white",
                    linewidth=0.7)  # fmt: skip
            if lettered:
                ax.text(s + 1, row, letters[kind], ha="center", va="center", fontsize=size,
                        color=ink_on(colours[kind]))  # fmt: skip
        solved = runs[r].get("solved")
        text = literal(runs[r].get("outcome") or "")
        if solved is not None:
            solved = flag(runs[r], "solved")
            at = len(strip) + 0.5
            ax.annotate(
                f"{'✓' if solved else '✗'}", (at, row), xytext=(4, 0), textcoords="offset points",
                va="center", fontsize=size + 3, color=_GOOD_END if solved else _BAD_END,
                fontfamily="DejaVu Sans",
            )  # fmt: skip
        if text:
            ax.annotate(
                text, (len(strip) + 0.5, row), xytext=(16 if solved is not None else 4, 0),
                textcoords="offset points", va="center", fontsize=_small(), color=INK,
            )  # fmt: skip
    ax.set_xlim(0.4, longest + 0.6)
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True, nbins=8))
    ax.grid(visible=False)
    ax.set_axisbelow(True)
    names = [
        f"{kind} ({letter})" if lettered else kind
        for kind, letter in zip(kinds, letters, strict=True)
    ]
    _legend_above(
        ax,
        {n: plt.Rectangle((0, 0), 1, 1, color=c) for n, c in zip(names, colours, strict=False)},
    )


# --- a map of vectors -------------------------------------------------------


def _gap(cloud: np.ndarray, at: np.ndarray, half: np.ndarray) -> float:
    """How far the nearest point of ``cloud`` lies from a box around ``at``."""
    return float(np.linalg.norm(np.maximum(np.abs(cloud - at) - half, 0), axis=1).min())


def _free_spot(own, others, half, size, taken) -> tuple | None:
    """The best free place for a box beside the points ``own``: (cost, middle, distance)."""
    middle, best = np.median(own, axis=0), None
    everyone = np.vstack([own, others])
    for angle in np.linspace(0, 2 * np.pi, 24, endpoint=False):
        way = np.array([np.cos(angle), np.sin(angle)])
        for step in range(0, 260, 4):
            at = middle + way * step
            low, high = at - half, at + half
            if np.any(low < 2) or np.any(high > size - 2):
                break
            hit = np.any(np.all(np.abs(everyone - at) < half + 5, axis=1)) or any(
                low[0] < x1 and high[0] > x0 and low[1] < y1 and high[1] > y0
                for x0, y0, x1, y1 in taken
            )
            if hit:
                continue
            mine, foreign = _gap(own, at, half), _gap(others, at, half)
            cost = mine + max(0.0, 24 - foreign) + (40 if foreign < mine else 0)
            if best is None or cost < best[0]:
                best = (cost, at, mine)
            break
    return best


def _name_clouds(ax, clouds: list[tuple], stars: list[tuple]) -> None:
    """Each group's name on free ground beside its points, on a white plate where there is none.

    From the middle of the cloud a name slides outwards in 24 directions until
    it touches no point of any group, no other name and no star. The place
    closest to its own points and clear of the others' wins.
    """
    from chart_labels import text_width_in

    ax.figure.canvas.draw()
    scale = 72 / ax.figure.dpi
    frame = ax.get_window_extent()
    corner = np.array([frame.x0, frame.y0])
    size = np.array([frame.width, frame.height]) * scale
    back = ax.transData.inverted()
    spots = [(ax.transData.transform(p) - corner) * scale for _, p, _, _ in clouds]
    taken = []
    for star, text in stars:
        x, y = (ax.transData.transform(star) - corner) * scale
        wide = text_width_in(text, _small()) * 72
        taken.append((x - 7, y - 8, x + 12 + wide, y + 4 + _small() * 1.4))
    for i in sorted(range(len(clouds)), key=lambda k: not clouds[k][3]):
        name, _, colour, front = clouds[i]
        text = _wrapped(name, 18)
        points = _small() + (1 if front else 0)
        wide = text_width_in(text, points) * 72 * (1.08 if front else 1.0)
        half = np.array([wide, (text.count("\n") + 1) * points * 1.15]) / 2
        own = spots[i]
        others = np.vstack([s for k, s in enumerate(spots) if k != i] or [np.full((1, 2), 1e6)])
        best = _free_spot(own, others, half, size, taken)
        if best is not None and best[2] > 48:
            best = None  # A line that long runs through other groups: the plate reads better.
        ink = readable_ink(colour, minimum=6.0) if front else "#5A5A5A"
        style = {
            "ha": "center", "va": "center", "fontsize": points, "linespacing": 0.95, "zorder": 6,
            "color": ink, "fontweight": "bold" if front else "normal",
        }  # fmt: skip
        at = np.median(own, axis=0) if best is None else best[1]
        taken.append((*(at - half - 3), *(at + half + 3)))
        place = back.transform(at / scale + corner)
        if best is None:
            plate = {"boxstyle": "square,pad=0.2", "facecolor": "white", "edgecolor": "none"}
            ax.text(*place, text, bbox=plate, **style)
            continue
        ax.text(*place, text, **style)
        if best[2] > 16:
            away = np.linalg.norm(np.maximum(np.abs(own - at) - half, 0), axis=1)
            nearest = own[np.argmin(away)]
            start = np.clip(nearest, at - half - 2, at + half + 2)
            ends = back.transform(np.array([start, nearest]) / scale + corner)
            ax.plot(ends[:, 0], ends[:, 1], color=ink, linewidth=0.7, zorder=5)


def render_embedding_map(ax, spec: dict) -> None:
    """A two-dimensional map of vectors with each group named beside its cloud.

    For PCA, t-SNE, UMAP or MDS pictures of hidden states, documents or users.
    The name stands on free ground next to its group, with a thin line where
    that is not close by, so nobody matches ten colours to a key, and
    axes without a meaning carry no numbers. Choose over ``scatter``, which is
    for two measured quantities. Distances on such a map mislead: put the
    distance you claim, measured in full dimension, in the caption.

    ``series`` holds ``{"label", "x", "values"}`` per group. ``highlight``
    colours those groups, the rest turn grey. ``marks`` are single points to
    point out, ``{"label", "x", "y"}``. Give ``xlabel``/``ylabel`` for PCA, with
    the share of variance; ``"equal": true`` keeps one scale on both axes.
    """
    groups = _objects(spec, "series", "the groups", high=14)
    names = [_name(group, f"series[{i}]") for i, group in enumerate(groups)]
    chosen = _highlight(spec, names)
    lead = [n for n in names if not chosen or n in chosen]
    if len(lead) > 8:
        raise SpecError(
            f"{len(lead)} coloured groups: the palette has 8. Name those the text speaks of in "
            "'highlight'; the others stay on the map in grey."
        )
    count = sum(len(g.get("x") or []) for g in groups)
    clouds = []
    for i, group in enumerate(groups):
        x = numbers(group.get("x"), f"series[{i}].x")
        y = numbers(group.get("values"), f"series[{i}].values", expect=x.size)
        front = names[i] in lead
        slot = lead.index(names[i]) if front else 0
        colour = PALETTE[slot] if front else MUTED
        ax.scatter(
            x, y, s=8 if count > 1500 else 13 if count > 200 else 22, color=colour, alpha=0.7 if front else 0.55,
            linewidths=0, label=names[i], marker=series_marks(slot)[0] if front else "o",
            zorder=2 + front,
        )  # fmt: skip
        clouds.append((names[i], np.column_stack([x, y]), colour, front))
    marks = spec.get("marks") or []
    stars: list[tuple] = []
    for i, mark in enumerate(_objects(spec, "marks", "points to name", high=8) if marks else []):
        at = tuple(scalar_number(mark.get(k), f"marks[{i}].{k}") for k in ("x", "y"))
        ax.scatter(*at, s=110, marker="*", color=INK, edgecolors="white", linewidths=0.8, zorder=7)
        place_point_label(ax, _name(mark, f"marks[{i}]"), at, fontsize=_small(), color=INK,
                          path_effects=_halo(), zorder=8)  # fmt: skip
        stars.append((at, literal(mark["label"])))
    ax.grid(visible=False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#AAAAAA")
    for key, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
        if spec.get(f"{key}label"):
            # A named PCA axis is a number scale, so it keeps ticks and numbers.
            from matplotlib.ticker import MaxNLocator

            axis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 5, 10]))
            numeric_axis(ax, key)
        else:
            ax.set_xticks([]) if key == "x" else ax.set_yticks([])
            category_axis(ax, key)
    ax.margins(0.09)
    if flag(spec, "equal"):
        ax.set_aspect("equal", adjustable="datalim")
    for key, name_axis in (("xlabel", ax.set_xlabel), ("ylabel", ax.set_ylabel)):
        if spec.get(key):
            name_axis(literal(spec[key]))
    _name_clouds(ax, clouds, stars)


# --- which settings give which behaviour ------------------------------------

_REGIME_TINTS = ("#8FC1DF", "#F6D49B", "#A9DCCB", "#E8C6E1", "#DADDE1")
_REGIME_GREYS = ("#ECEEF0", "#D3D7DB", "#BBC1C7", "#E0E3E6")


def _regime_grid(spec: dict, rows: int, columns: int) -> tuple[list[str], np.ndarray]:
    """The regimes' names and each cell's index into them, -1 for a failed run."""
    regimes = _names(spec, "regimes")
    if not 2 <= len(regimes) <= len(_REGIME_TINTS):
        raise SpecError(f"{len(regimes)} regimes: a map reads with 2 to {len(_REGIME_TINTS)}")
    raw = spec.get("matrix")
    if not isinstance(raw, list) or len(raw) != rows:
        raise SpecError(f"'matrix' needs one row per entry of 'y' ({rows}), the first row first")
    grid = np.full((rows, columns), -1)
    for i, row in enumerate(raw):
        if not isinstance(row, list) or len(row) != columns:
            raise SpecError(f"matrix[{i}] needs {columns} entries, one per entry of 'x'")
        for j, value in enumerate(row):
            if value is None:
                continue
            if not isinstance(value, str) or literal(value) not in regimes:
                raise SpecError(
                    f"matrix[{i}][{j}] is {value!r}; use a name from 'regimes' or null for a "
                    "run that failed"
                )
            grid[i, j] = regimes.index(literal(value))
    for k, regime in enumerate(regimes):
        if not (grid == k).any():
            raise SpecError(f"no cell of 'matrix' is {regime!r}: take it out of 'regimes'")
    return regimes, grid


def _name_spot(mask: np.ndarray, chars: int, cell: float, size: float) -> tuple | None:
    """Where a name fits inside its own region: the widest free run of cells, or None.

    A run is a stretch of the region in one row. Of the runs wide enough the one
    with most of the region above and below it is taken, which puts the name in
    the middle of the area rather than at its rim.
    """
    best, spot = -1.0, None
    need = chars * size * 0.5 / 72 + 0.08
    for i in range(mask.shape[0]):
        for on, run in itertools.groupby(range(mask.shape[1]), key=lambda j: bool(mask[i, j])):
            cells = list(run)
            if not on or len(cells) * cell < need:
                continue
            middle = (cells[0] + cells[-1]) / 2
            column = mask[:, round(middle)]
            up = next((k for k in range(1, i + 1) if not column[i - k]), i + 1)
            down = next(
                (k for k in range(1, len(column) - i) if not column[i + k]), len(column) - i
            )
            room = min(up, down) * 2 + min(len(cells) * cell / need, 3)
            if room > best:
                best, spot = room, (middle, i)
    return spot


def render_regime_map(ax, spec: dict) -> None:
    """Which behaviour each pair of settings gives, as areas with their names on them.

    For a sweep over two settings whose outcome is a KIND and not a number:
    learns, only memorises, breaks down. A line runs where the behaviour
    changes, and runs that failed are hatched, so a hole in the sweep is never
    read as a result. Choose over ``heatmap``, which shows a number per cell,
    and over ``contour``, which needs a smooth surface with no gaps.

    ``x`` and ``y`` are the settings tried (numbers or names), in order;
    ``regimes`` the kinds; ``matrix[row][column]`` the kind at ``y[row]``,
    ``x[column]`` (the first row is drawn at the bottom), ``null`` for a failed
    run; ``failed_label`` says how it failed. ``highlight`` colours one kind
    and greys the others. ``marks`` ({"x", "y", "label"}) the settings used.
    """
    axes = {}
    numeric_settings = {}
    for key in ("x", "y"):
        raw = spec.get(key)
        if not isinstance(raw, list) or not 3 <= len(raw) <= 24:
            raise SpecError(f"'{key}' must list the 3 to 24 settings tried, in order")
        numeric_settings[key] = all(not isinstance(v, str) for v in raw)
        axes[key] = [v if isinstance(v, str) else number(scalar_number(v, key)) for v in raw]
        if len(set(axes[key])) != len(raw):
            raise SpecError(f"'{key}' holds one setting twice")
    columns, rows = axes["x"], axes["y"]
    regimes, grid = _regime_grid(spec, len(rows), len(columns))
    chosen = _highlight(spec, regimes)
    tints = iter(_REGIME_GREYS)
    fills = [
        (_REGIME_TINTS[k] if not chosen else _REGIME_TINTS[0] if name in chosen else next(tints))
        for k, name in enumerate(regimes)
    ]
    _set_height(ax, spec, min(4.6, 0.3 * len(rows) + 1.0))
    ax.set_xlim(-0.5, len(columns) - 0.5)
    ax.set_ylim(-0.5, len(rows) - 0.5)
    handles: dict[str, object] = {}
    for i, j in np.ndindex(grid.shape):
        failed = grid[i, j] < 0
        ax.add_patch(
            plt.Rectangle(
                (j - 0.5, i - 0.5), 1, 1, linewidth=0, zorder=1,
                facecolor="white" if failed else fills[grid[i, j]],
            )
        )  # fmt: skip
        if failed:
            ax.add_patch(
                plt.Rectangle(
                    (j - 0.5, i - 0.5), 1, 1, linewidth=0, zorder=1.1, hatch="//////",
                    facecolor="none", edgecolor="#A9B1B9",
                )
            )  # fmt: skip
    edge = {"color": "#333333", "linewidth": 1.1, "solid_capstyle": "round", "zorder": 2}
    for i, j in np.ndindex(grid.shape):
        if j + 1 < grid.shape[1] and grid[i, j] != grid[i, j + 1]:
            ax.plot([j + 0.5, j + 0.5], [i - 0.5, i + 0.5], **edge)
        if i + 1 < grid.shape[0] and grid[i, j] != grid[i + 1, j]:
            ax.plot([j - 0.5, j + 0.5], [i + 0.5, i + 0.5], **edge)
    size = _small() + 0.5
    cell = ax.figure.get_figwidth() * ax.get_position().width / len(columns)
    spots = [_name_spot(grid == k, len(name), cell, size) for k, name in enumerate(regimes)]
    for k, (name, spot) in enumerate(zip(regimes, spots, strict=True)):
        if spot is None:
            handles[name] = plt.Rectangle((0, 0), 1, 1, facecolor=fills[k], linewidth=0)
            continue
        ax.text(
            *spot, name, ha="center", va="center", fontsize=size, color=INK, zorder=3,
            fontweight="bold" if name in chosen else "normal",
        )  # fmt: skip
    if (grid < 0).any():
        handles[literal(spec.get("failed_label") or "run failed")] = plt.Rectangle(
            (0, 0), 1, 1, facecolor="white", edgecolor="#A9B1B9", hatch="//////", linewidth=0
        )
    marks = _objects(spec, "marks", "the settings used", high=4) if spec.get("marks") else []
    for m, mark in enumerate(marks):
        at = []
        for key, known in (("x", columns), ("y", rows)):
            value = mark.get(key)
            text = value if isinstance(value, str) else number(scalar_number(value, f"marks.{key}"))
            if text not in known:
                raise SpecError(f"marks[{m}].{key} is {text}, which is not one of the settings")
            at.append(known.index(text))
        ax.scatter(*at, marker="*", s=95, color=INK, edgecolors="white", linewidths=0.8, zorder=5)
        right = at[0] < len(columns) * 0.7
        ax.annotate(
            _name(mark, f"marks[{m}]"), at, xytext=(7 if right else -7, 0),
            textcoords="offset points", ha="left" if right else "right", va="center",
            fontsize=size, color=INK, path_effects=_halo(2.0), zorder=5,
        )  # fmt: skip
    for key, axis, known in (("x", ax.xaxis, columns), ("y", ax.yaxis, rows)):
        room = cell * 72 / (max(map(len, known)) * 5.5 + 5) if key == "x" else 1.0
        step = max(1, int(np.ceil(1 / room)))
        shown = range(0, len(known), step)
        axis.set_ticks(list(shown), labels=[literal(known[k]) for k in shown])
        if numeric_settings[key]:
            numeric_axis(ax, key)
            ax.tick_params(axis=key, length=float(plt.rcParams[f"{key}tick.major.size"]))
        else:
            category_axis(ax, key)
            ax.tick_params(axis=key, length=0)
    ax.grid(visible=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for key in ("x", "y"):
        if numeric_settings[key]:
            ax.spines["bottom" if key == "x" else "left"].set_visible(True)
    if handles:
        _legend_above(ax, handles, minimum=1)


# --- links between words ----------------------------------------------------


def render_token_links(ax, spec: dict) -> None:
    """Arcs between the words of one sentence, thick where the link is strong.

    For attention of one head, coreference, dependencies, or the words a
    decision rests on: the reader sees the sentence and what points where.
    Choose over ``heatmap`` of the same weights, which breaks the sentence onto
    two axes, and over ``seqheat``, which has one value per word and no pairs.

    ``tokens`` is the sentence, ``links`` are ``{"from", "to", "weight"}`` by
    position from 0, optionally with a ``label``. ``focus`` is the position
    whose links are blue, each with its weight printed; all others are thin and
    pale. ``weight_label`` says what the numbers are ("share of attention from
    “it”"). An arrow head stands at the word looked at; ``"arrows": false`` for
    links without a direction. Show the strong links only and say in the caption
    from which weight on.
    """
    tokens = spec.get("tokens")
    if not isinstance(tokens, list) or not tokens or not all(isinstance(t, str) for t in tokens):
        raise SpecError("'tokens' must be the list of words in reading order")
    links = _objects(spec, "links", "the arcs", high=30)
    focus = number_option(spec, "focus", None, minimum=0, integer=True)
    if focus is not None and focus >= len(tokens):
        raise SpecError(f"'focus' is {focus:g}, past the last word ({len(tokens) - 1})")
    size = float(plt.rcParams["font.size"])
    room = ax.figure.get_figwidth() * 0.97 * 72 / (1 if _lone(ax) else 2)
    letters = sum(max(len(t), 2) + 1.4 for t in tokens)
    size = min(size, room / (letters * 0.5))
    if size < 7.5:
        raise SpecError(
            f"{len(tokens)} words need type under 7.5 pt to stand in one line. Shorten the sentence "
            "to the part the links are about."
        )
    edges = np.concatenate([[0.0], np.cumsum([max(len(t), 2) + 1.4 for t in tokens])])
    centre = (edges[:-1] + edges[1:]) / 2
    weights = np.array(
        [number_option(link, "weight", 1.0, minimum=0.0) for link in links], dtype=float
    )
    if weights.max() <= 0:
        raise SpecError("every link has weight 0: there is nothing to draw")
    pairs = []
    for i, link in enumerate(links):
        ends = [scalar_number(link.get(k), f"links[{i}].{k}") for k in ("from", "to")]
        if any(e != int(e) or not 0 <= e < len(tokens) for e in ends) or ends[0] == ends[1]:
            raise SpecError(f"links[{i}] must join two different positions, 0 to {len(tokens) - 1}")
        pairs.append((int(ends[0]), int(ends[1])))
    reach = max(abs(centre[a] - centre[b]) for a, b in pairs)
    arrows = flag(spec, "arrows", True)
    blues = LinearSegmentedColormap.from_list("links", ("#9CC7E1", BLUE))
    for i in np.argsort(weights):
        (a, b), share = pairs[i], weights[i] / weights.max()
        mine = focus is None or focus in (a, b)
        x0, x1 = centre[a], centre[b]
        t = np.linspace(0, np.pi, 80)
        height = (abs(x1 - x0) / reach) ** 0.75
        width = 0.7 + 3.5 * share if mine else 0.8
        colour = blues(share) if mine else MUTED
        foot = 0.10 if arrows else 0.04
        # The end stands a little higher than the start: the arrow head goes there.
        rise = 0.04 + (foot - 0.04) * t / np.pi + height * np.sin(t) ** 0.8
        layer = 3 + share if mine else 2
        ax.plot(
            (x0 + x1) / 2 - (x1 - x0) / 2 * np.cos(t), rise, color=colour, linewidth=width,
            solid_capstyle="butt" if arrows else "round", zorder=layer,
        )  # fmt: skip
        if arrows:
            ax.scatter([x1], [foot - 0.02], marker="v", s=(4.5 + 1.9 * width) ** 2, color=[colour],
                       linewidths=0, zorder=layer)  # fmt: skip
        text = links[i].get("label")
        if text is None and focus is not None and mine and links[i].get("weight") is not None:
            text = number(weights[i], ".2f" if weights[i] >= 0.01 else ".1g")
        if text:
            ax.annotate(
                _name({"label": text}, f"links[{i}]"), ((x0 + x1) / 2, 0.07 + height),
                xytext=(0, 4), textcoords="offset points", ha="center", va="bottom",
                fontsize=_small(), color=readable_ink(BLUE) if mine else QUIET,
                path_effects=_halo(), zorder=6,
            )  # fmt: skip
    for j, token in enumerate(tokens):
        own = focus == j
        ax.text(
            centre[j], -0.03, literal(token), ha="center", va="top", fontsize=size,
            color=readable_ink(BLUE) if own else INK, fontweight="bold" if own else "normal",
        )  # fmt: skip
    ax.set_xlim(edges[0], edges[-1])
    ax.set_ylim(-0.16, 1.16)
    _set_height(ax, spec, 2.2)
    _bare(ax)
    if spec.get("weight_label"):
        ax.annotate(
            literal(spec["weight_label"]), (0, 0), xycoords="axes fraction", xytext=(0, -6), textcoords="offset points", ha="left", va="top",
            fontsize=_small(), color=QUIET,
        )  # fmt: skip


# --- pictures side by side --------------------------------------------------

_FRAME = "#F2A71B"


def _picture(path, where: str):
    """One picture file as an RGB array."""
    from PIL import Image, UnidentifiedImageError

    if not isinstance(path, str) or not path.strip():
        raise SpecError(f"{where} must be the path of a picture file, got {path!r}")
    try:
        with Image.open(path) as opened:
            return np.asarray(opened.convert("RGB"))
    except FileNotFoundError:
        raise SpecError(f"{where} is {path!r}, and there is no such file") from None
    except (UnidentifiedImageError, OSError) as e:
        raise SpecError(f"{where}, {path!r}, cannot be read as a picture: {e}") from None


def _detail_box(raw, where: str) -> list[float]:
    """``[left, top, right, bottom]`` as shares of the picture, checked."""
    box = [float(v) for v in numbers(raw, where, expect=4)]
    left, top, right, bottom = box
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise SpecError(
            f"{where} is {box}; it is [left, top, right, bottom] as shares of the picture, from "
            "0 at the top left to 1 at the bottom right"
        )
    if right - left > 0.6:
        raise SpecError(
            f"{where} is {right - left:.0%} of the width: that enlarges next to nothing"
        )
    return box


def _cut(picture: np.ndarray, box: list[float]) -> np.ndarray:
    high, wide = picture.shape[:2]
    left, top, right, bottom = box
    rows = slice(int(top * high), max(int(top * high) + 2, round(bottom * high)))
    return picture[rows, slice(int(left * wide), max(int(left * wide) + 2, round(right * wide)))]


def render_picture_rows(ax, spec: dict) -> None:
    """Real pictures side by side, the same detail enlarged under each, with its score.

    For work on images: input, truth, baseline and ours in columns, one real
    case per row. The detail is cut from the same place in every picture and
    drawn without smoothing, so nobody can choose a flattering corner per method.
    Choose over ``panel``, which combines charts, and over a picture made by an
    image model, which is not a result.

    ``columns`` names the columns, ``pictures[row][column]`` is the path of a
    file. ``rows`` names the cases. ``detail`` is ``[left, top, right, bottom]``
    as shares of the picture (0 to 1), one for all rows or one per row.
    ``scores[row][column]`` is printed below, ``null`` where there is none, the
    best of a row bold; ``score_label`` names it, ``lower_is_better`` turns the
    order, ``fmt`` is the format (``".1f"``). ``highlight`` is your own column.
    """
    _alone(ax, "picture_rows", "'heatmap' for a single field of values")
    columns = _names(spec, "columns")
    paths = spec.get("pictures")
    if not isinstance(paths, list) or not 1 <= len(paths) <= 6:
        raise SpecError("'pictures' must hold 1 to 6 rows, each a list of picture files")
    if not 2 <= len(columns) <= 7:
        raise SpecError(f"{len(columns)} columns: 2 to 7 leave each picture large enough to judge")
    if any(not isinstance(row, list) or len(row) != len(columns) for row in paths):
        raise SpecError(f"every row of 'pictures' needs {len(columns)} files, one per column")
    names = _names(spec, "rows", len(paths)) if spec.get("rows") else []
    chosen = _highlight(spec, columns)
    fmt = number_format(spec, "fmt", ".1f")
    lower = flag(spec, "lower_is_better")
    scores = spec.get("scores")
    if scores is not None and (
        not isinstance(scores, list)
        or len(scores) != len(paths)
        or any(not isinstance(row, list) or len(row) != len(columns) for row in scores)
    ):
        raise SpecError(
            f"'scores' needs {len(paths)} rows of {len(columns)}, null where there is no score"
        )
    raw = spec.get("detail")
    boxes = None
    if raw is not None:
        each = isinstance(raw, list) and bool(raw) and isinstance(raw[0], list)
        if each and len(raw) != len(paths):
            raise SpecError(f"'detail' holds {len(raw)} boxes for {len(paths)} rows")
        boxes = [
            _detail_box(raw[r] if each else raw, f"detail[{r}]" if each else "detail")
            for r in range(len(paths))
        ]
    grid = [
        [_picture(path, f"pictures[{r}][{c}]") for c, path in enumerate(row)]
        for r, row in enumerate(paths)
    ]
    for r, row in enumerate(grid):
        shapes = [picture.shape[0] / picture.shape[1] for picture in row]
        if max(shapes) > 1.02 * min(shapes):
            raise SpecError(
                f"the pictures of row {r} differ in shape, so the same place is not the same "
                "detail. Cut them to one shape first."
            )

    # Laid out in inches: the page's width decides the size of a picture, that the height.
    size = _small()
    wide = ax.figure.get_figwidth() - 0.12
    side = 0.0
    said = literal(spec.get("score_label") or "") if scores else ""
    if names or said:
        side = min(0.95, 0.2 * wide)
    gap = 0.07
    each_wide = (wide - side - gap * (len(columns) - 1)) / len(columns)
    if each_wide < 0.55:
        raise SpecError(
            f"{len(columns)} pictures are {each_wide:.1f} inches wide each, too small to judge. "
            "Show fewer columns or draw the figure across the full text width."
        )
    line = 1.6 * size / 72
    y = line * 1.15
    places = []
    for r, row in enumerate(grid):
        tall = each_wide * row[0].shape[0] / row[0].shape[1]
        under = 0.0
        if boxes:
            cut = _cut(row[0], boxes[r])
            under = each_wide * cut.shape[0] / cut.shape[1]
        places.append((y, tall, under))
        y += tall + (gap / 2 + under if under else 0) + (line if scores else 0) + 0.1
    total = y - 0.1
    _bare(ax)
    _set_height(ax, spec, total + 0.1)
    ax.set_xlim(0, wide)
    ax.set_ylim(total, 0)

    def show(picture, x, top, high, colour, *, smooth):
        sub = ax.inset_axes((x / wide, 1 - (top + high) / total, each_wide / wide, high / total))
        # ``auto``: the box already has the picture's own shape.
        sub.imshow(picture, aspect="auto", interpolation="antialiased" if smooth else "nearest")
        sub.set_xticks([])
        sub.set_yticks([])
        sub.grid(visible=False)
        for spine in sub.spines.values():
            spine.set(visible=colour is not None, edgecolor=colour, linewidth=1.4)
        return sub

    for c, column in enumerate(columns):
        own = column in chosen
        ax.text(
            side + c * (each_wide + gap) + each_wide / 2, line * 0.95, column, ha="center",
            va="bottom", fontsize=size + 1, color=readable_ink(BLUE) if own else INK,
            fontweight="bold" if own else "normal",
        )  # fmt: skip
    for r, (row, (top, tall, under)) in enumerate(zip(grid, places, strict=True)):
        if names:
            fits = max(6, int((side - 0.08) * 72 / (size * 0.5)))
            ax.text(0, top + tall / 2, _wrapped(names[r], fits), ha="left", va="center",
                    fontsize=size + 0.5, color=INK)  # fmt: skip
        below = top + tall + (gap / 2 + under if under else 0)
        given = [None if scores is None else scores[r][c] for c in range(len(columns))]
        known = [
            None if v is None else scalar_number(v, f"scores[{r}][{c}]")
            for c, v in enumerate(given)
        ]
        there = [v for v in known if v is not None]
        best = (min(there) if lower else max(there)) if there else None
        if said and there:
            ax.text(0, below + line * 0.55, said, ha="left", va="center", fontsize=size,
                    color=QUIET)  # fmt: skip
        for c, picture in enumerate(row):
            x = side + c * (each_wide + gap)
            sub = show(picture, x, top, tall, None, smooth=True)
            if boxes:
                left, up, right, down = boxes[r]
                high, broad = picture.shape[:2]
                sub.add_patch(
                    plt.Rectangle(
                        (left * broad - 0.5, up * high - 0.5), (right - left) * broad,
                        (down - up) * high, fill=False, edgecolor=_FRAME, linewidth=1.4,
                    )
                )  # fmt: skip
                show(_cut(picture, boxes[r]), x, top + tall + gap / 2, under, _FRAME, smooth=False)
            if known[c] is not None:
                ax.text(
                    x + each_wide / 2, below + line * 0.55, number(known[c], fmt), ha="center",
                    va="center", fontsize=size + 0.5, color=INK,
                    fontweight="bold" if known[c] == best and len(there) > 1 else "normal",
                )  # fmt: skip


# --- predicted against measured ---------------------------------------------


def render_parity(ax, spec: dict) -> None:
    """Predicted against measured values, one square per model, with its typical error.

    For every regression: a perfect model lies on the line. All squares share
    one scale, and the mean absolute error and R² are computed from the points
    drawn. Choose over ``scatter``, whose fitted trend hides that a model is
    wrong by a constant, and use ``residual`` when the errors change with size.

    ``series`` holds one to three models as ``{"label", "x", "values"}``: ``x``
    the measured, ``values`` the predicted ones, your own first. ``unit`` is
    printed behind the error. ``tolerance`` shades the errors that do not matter
    in practice and prints the share of points inside. ``fmt`` is the format of
    the error (``".2f"``).
    """
    _alone(ax, "parity", "'scatter' or 'residual'")
    models = _objects(spec, "series", "the models", high=3)
    drawn = []
    for i, model in enumerate(models):
        measured = numbers(model.get("x"), f"series[{i}].x")
        predicted = numbers(model.get("values"), f"series[{i}].values", expect=measured.size)
        if measured.size < 3:
            raise SpecError(f"series[{i}] has {measured.size} points: write them in the text")
        name = _name(model, f"series[{i}]") if len(models) > 1 or model.get("label") else ""
        drawn.append((name, measured, predicted))
    fmt = number_format(spec, "fmt", ".2f")
    unit = literal(spec.get("unit") or "")
    unit = f" {unit}" if unit else ""
    tolerance = number_option(spec, "tolerance", None, minimum=0.0)
    every = np.concatenate([np.concatenate(pair[1:]) for pair in drawn])
    room = 0.05 * float(np.ptp(every) or 1.0)
    low, high = float(every.min()) - room, float(every.max()) + room
    count, gap = len(drawn), 0.05
    width = (1 - gap * (count - 1)) / count
    inches = (ax.figure.get_figwidth() * ax.get_position().width * 1.2 - 0.6) * width
    if _lone(ax) and inches < 1.1:
        raise SpecError(
            f"{count} squares of {inches:.1f} inches are too small to read. Show two models or "
            "draw the figure across the full text width."
        )
    across = min(inches, 3.4)
    small = across < 1.9
    notes = 3 if tolerance else 2
    _set_height(ax, spec, across + 1.1 + (0.15 * notes if small else 0))
    _bare(ax)
    top = 1 - _title_room(ax, _small() * (1.6 + (1.3 * notes if small else 0)))
    subs = []
    for i, (name, measured, predicted) in enumerate(drawn):
        sub = ax.inset_axes((i * (width + gap), 0, width, top))
        sub.set_aspect("equal", adjustable="box")
        sub.set_xlim(low, high)
        sub.set_ylim(low, high)
        if tolerance:
            sub.fill_between(
                [low, high], [low - tolerance, high - tolerance],
                [low + tolerance, high + tolerance], color="#E3E6E9", linewidth=0, zorder=0,
            )  # fmt: skip
        sub.plot([low, high], [low, high], color=INK, linewidth=0.9, zorder=1)
        sub.scatter(
            measured, predicted, s=9 if measured.size > 150 else 16, color=PALETTE[i],
            alpha=0.45 if measured.size > 150 else 0.7, linewidths=0, zorder=2,
        )  # fmt: skip
        off = predicted - measured
        scale = float(((measured - measured.mean()) ** 2).sum())
        said = [
            f"{'MAE' if small else 'mean absolute error'} {number(float(np.abs(off).mean()), fmt)}{unit}"
        ]
        if tolerance:
            inside = 100 * float(np.mean(np.abs(off) <= tolerance))
            said.append(f"{inside:.0f} % within ± {number(tolerance)}{unit}")
        if scale > 0:
            said.append(f"R² = {number(1 - float((off**2).sum()) / scale, '.2f')}")
        sub.annotate(
            "\n".join(said), (0, 1) if small else (0.04, 0.965), xycoords="axes fraction",
            xytext=(0, 4 if small else 0), textcoords="offset points", ha="left",
            va="bottom" if small else "top", fontsize=_small(), color=INK, linespacing=1.25,
            zorder=5, path_effects=_halo(),
        )  # fmt: skip
        if name:
            lift = 3 + (1.42 * _small() * len(said) + 3 if small else 0)
            sub.set_title(name, fontsize=_small() + 1, loc="left", pad=lift,
                          color=readable_ink(PALETTE[i]), fontweight="bold")  # fmt: skip
        sub.tick_params(labelsize=_small(), length=2.5)
        ticks = plt.MaxNLocator(nbins=4 if across < 1.7 else 5, steps=[1, 2, 5, 10])
        places = [t for t in ticks.tick_values(low, high) if low <= t <= high]
        sub.set_xticks(places)
        sub.set_yticks(places)
        if i:
            sub.tick_params(labelleft=False)
        subs.append(sub)
    ax.figure.canvas.draw()
    ax.xaxis.labelpad = _small() + 9
    widest = max((t.get_window_extent().width for t in subs[0].get_yticklabels()), default=0.0)
    # A lone square stands in the middle of the page, and its name goes with it.
    inset = subs[0].get_window_extent().x0 - ax.get_window_extent().x0
    ax.yaxis.labelpad = (widest - inset) * 72 / ax.figure.dpi + 7
    handles = {"perfect prediction": plt.Line2D([], [], color=INK, linewidth=0.9)}
    if tolerance:
        handles[f"off by {number(tolerance)}{unit} at most"] = plt.Rectangle(
            (0, 0), 1, 1, color="#E3E6E9"
        )
    _legend_above(ax, handles, minimum=1)


# --- how one input changes the prediction -----------------------------------


def render_input_effect(ax, spec: dict) -> None:
    """How one input changes a model's prediction, and which inputs matter most.

    For models on tables of data in medicine, social science and business: the
    inputs ranked by influence, then the effect curve of the one to three the
    text speaks of, all on one scale. Grey bars along the bottom show where the
    data lie, and the curve is dashed where fewer than 1 in 40 cases lie beyond,
    so nobody reads a finding into a corner without data. Choose over ``line``,
    which cannot show that, and over ``barh`` of influences alone, which says
    that an input matters but not in which direction.

    ``curves`` holds ``{"label", "x", "values", "errors", "data"}``: ``label``
    the input with its unit, ``values`` the change of the prediction, ``data``
    the input's values in the data set. ``effect_label`` names the change and
    its unit, ``error_label`` the band. ``inputs`` are ``{"label", "value"}``,
    up to twelve, with ``influence_label`` for their axis; an input that has a
    curve is blue when its name begins the curve's ``label``.
    """
    _alone(ax, "input_effect", "'barh' for the influences and 'line' for one effect")
    curves = _objects(spec, "curves", "the inputs with an effect curve", high=3)
    ranked = _objects(spec, "inputs", "the inputs with their influence", low=2, high=12) \
        if spec.get("inputs") else []  # fmt: skip
    lines = []
    for i, curve in enumerate(curves):
        x, values, spread = _cell_line(curve, f"curves[{i}]", None)
        if np.any(np.diff(x) <= 0):
            raise SpecError(f"curves[{i}].x must rise from left to right")
        data = numbers(curve.get("data"), f"curves[{i}].data")
        if data.size < 20:
            raise SpecError(
                f"curves[{i}].data has {data.size} values: give the input's value for every case, "
                "or a sample, so that the figure shows where the curve rests on data"
            )
        lines.append((_name(curve, f"curves[{i}]"), x, values, spread, data))
    narrow = ax.figure.get_figwidth() * ax.get_position().width < 3.6
    if narrow and len(curves) > 2:
        raise SpecError("three curves do not fit this width: show two, or use the full text width")
    _bare(ax)
    rows_in = 0.23 * len(ranked) + 0.15 if ranked else 0.0
    if narrow:
        height = rows_in + (0.75 if ranked else 0) + 1.6
        _set_height(ax, spec, height + 0.75)
        share = 0.0
    else:
        height = max(2.2, rows_in)
        _set_height(ax, spec, height + 0.8)
        share = 0.30 if ranked else 0.0
    if ranked:
        place = (0, 1 - rows_in / height, 1, rows_in / height) if narrow else (0, 0, share, 1)
        _influence_bars(ax.inset_axes(place), spec, ranked, [label for label, *_ in lines])
    page = ax.figure.get_figwidth()
    left = 0.0 if narrow or not ranked else share + 0.80 / (page * 0.8)
    gap = 0.045
    width = (1 - left - gap * (len(lines) - 1)) / len(lines)
    tall = 1.6 / height if narrow and ranked else 1.0

    lows = min(float((v - (0 if s is None else s)).min()) for _, _, v, s, _ in lines)
    highs = max(float((v + (0 if s is None else s)).max()) for _, _, v, s, _ in lines)
    lows, highs = min(lows, 0.0), max(highs, 0.0)
    reach = (highs - lows) or 1.0
    floor = lows - 0.26 * reach
    for i, (label, x, values, spread, data) in enumerate(lines):
        sub = ax.inset_axes((left + i * (width + gap), 0, width, tall))
        sub.axhline(0, color=GREY, linewidth=0.8, linestyle=(0, (4, 2)), zorder=1)
        shown = data[(data >= x[0]) & (data <= x[-1])]
        if shown.size < 0.5 * data.size:
            raise SpecError(
                f"curves[{i}].data lies mostly outside its 'x': are the units the same?"
            )
        counts, edges = np.histogram(shown, bins=min(24, max(8, x.size)), range=(x[0], x[-1]))
        sub.bar(
            edges[:-1], 0.17 * reach * counts / counts.max(), width=np.diff(edges), align="edge",
            bottom=floor, color=MUTED, linewidth=0.4, edgecolor="white", zorder=1,
        )  # fmt: skip
        sure = np.percentile(data, [2.5, 97.5])
        inner = np.linspace(max(sure[0], x[0]), min(sure[1], x[-1]), 200)
        sub.plot(x, values, color=BLUE, linewidth=1.3, linestyle=(0, (2.2, 1.6)), zorder=3)
        sub.plot(inner, np.interp(inner, x, values), color=BLUE, linewidth=1.9, zorder=4)
        if spread is not None:
            sub.fill_between(x, values - spread, values + spread, color=BLUE, alpha=0.16,
                             linewidth=0, zorder=2)  # fmt: skip
        sub.set_xlim(x[0], x[-1])
        sub.set_ylim(floor, highs + 0.06 * reach)
        # No tick beside the strip of data: it has no value on this axis.
        ticks = plt.MaxNLocator(nbins=5, steps=[1, 2, 5, 10]).tick_values(lows, highs)
        sub.set_yticks([t for t in ticks if lows - 0.02 * reach <= t <= highs + 0.05 * reach])
        fits = max(12, int(width * page * 0.85 * 72 / (_small() * 0.5)))
        sub.set_xlabel(_wrapped(label, fits), fontsize=_small() + 1)
        sub.tick_params(labelsize=_small(), length=2.5)
        sub.xaxis.set_major_locator(plt.MaxNLocator(nbins=4, steps=[1, 2, 5, 10]))
        if i:
            sub.tick_params(labelleft=False)
        elif spec.get("effect_label"):
            fits = max(16, int((1.6 if narrow else height) * 72 / (_small() * 0.52)))
            sub.set_ylabel(_wrapped(literal(spec["effect_label"]), fits), fontsize=_small() + 1)
    handles = {}
    if spec.get("error_label") and any(line[3] is not None for line in lines):
        handles[literal(spec["error_label"])] = plt.Rectangle((0, 0), 1, 1, color=BLUE, alpha=0.2)
    handles["few cases"] = plt.Line2D([], [], color=BLUE, linewidth=1.3, linestyle=(0, (2.2, 1.6)))
    handles["where the data lie"] = plt.Rectangle((0, 0), 1, 1, color=MUTED)
    _legend_above(ax, handles)


def _influence_bars(sub, spec: dict, ranked: list[dict], shown: list[str]) -> None:
    """The inputs by influence, the largest on top, those with a curve in blue."""
    rows = [
        (_name(entry, f"inputs[{i}]"), scalar_number(entry.get("value"), f"inputs[{i}].value"))
        for i, entry in enumerate(ranked)
    ]
    if any(value < 0 for _, value in rows):
        raise SpecError(
            "'inputs' holds a negative influence: rank by size and show the sign in a curve"
        )
    rows.sort(key=lambda row: -row[1])
    y = _rows_axis(sub, [name for name, _ in rows])
    colours = [BLUE if any(s.startswith(name) for s in shown) else MUTED for name, _ in rows]
    sub.barh(y, [value for _, value in rows], height=0.62, color=colours)
    sub.set_xlim(0, max(value for _, value in rows) * 1.05 or 1.0)
    sub.tick_params(labelsize=_small())
    sub.xaxis.set_major_locator(plt.MaxNLocator(nbins=3, steps=[1, 2, 5, 10]))
    if spec.get("influence_label"):
        fits = max(16, int(sub.figure.get_figwidth() * 0.36 * 72 / (_small() * 0.5)))
        sub.set_xlabel(_wrapped(literal(spec["influence_label"]), fits), fontsize=_small() + 1)


# --- one method against its rivals over many tasks --------------------------


def _sign_test(wins: int, losses: int) -> float:
    """Two-sided sign test: how likely a split at least this uneven is by chance. Ties are out."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n
    return min(1.0, 2 * tail)


def _holm(chances: list[float]) -> list[float]:
    """The p-values corrected for testing every rival (Holm)."""
    order = sorted(range(len(chances)), key=lambda i: chances[i])
    out, worst = [0.0] * len(chances), 0.0
    for place, i in enumerate(order):
        worst = max(worst, min(1.0, (len(chances) - place) * chances[i]))
        out[i] = worst
    return out


def render_win_tie_loss(ax, spec: dict) -> None:
    """On how many tasks one method wins, ties and loses against each rival, with the test.

    For results on ten or many more data sets, where an average is carried by a
    few of them: one bar per rival, wins from the left, losses from the right,
    a line at half. The p-value is the two-sided sign test on wins against
    losses, corrected for the number of rivals (Holm). Choose over
    ``win_matrix``, which shows every pair, and over ``cd_diagram``, which gives
    ranks and not how often.

    ``ours`` is ``{"label", "values"}`` with one score per task, ``rivals`` a
    list of the same; ``margin`` is the largest difference that still counts as
    a tie (0), ``lower_is_better`` for errors. Or leave the scores out and give
    each rival its ``wins``, ``ties`` and ``losses``.
    """
    _alone(ax, "win_tie_loss", "'bar' with \"stacked\" of the counts")
    ours = spec.get("ours")
    if not isinstance(ours, dict):
        raise SpecError('\'ours\' is missing: {"label", "values"}, one score per task')
    own = _name(ours, "ours")
    rivals = _objects(spec, "rivals", "the methods compared with", high=16)
    margin = number_option(spec, "margin", 0.0, minimum=0.0)
    sign = -1.0 if flag(spec, "lower_is_better") else 1.0
    scores = None if ours.get("values") is None else numbers(ours["values"], "ours.values")
    rows = []
    for i, rival in enumerate(rivals):
        name = _name(rival, f"rivals[{i}]")
        if scores is None:
            split = [
                number_option(rival, key, None, minimum=0, integer=True)
                for key in ("wins", "ties", "losses")
            ]
            if any(part is None for part in split):
                raise SpecError(
                    f"rivals[{i}] needs 'wins', 'ties' and 'losses', or 'values' for every task "
                    "here and in 'ours'"
                )
            split = [int(part) for part in split]
        else:
            theirs = numbers(rival.get("values"), f"rivals[{i}].values", expect=scores.size)
            ahead = sign * (scores - theirs)
            split = [
                int((ahead > margin).sum()),
                int((np.abs(ahead) <= margin).sum()),
                int((ahead < -margin).sum()),
            ]
        if not sum(split):
            raise SpecError(f"rivals[{i}] was compared on no task")
        rows.append((name, *split))
    corrected = _holm([_sign_test(wins, losses) for _, wins, _, losses in rows])
    order = sorted(range(len(rows)), key=lambda i: (rows[i][3] - rows[i][1], i))
    rows, corrected = [rows[i] for i in order], [corrected[i] for i in order]
    _set_height(ax, spec, 0.36 * len(rows) + 1.15)
    y = _rows_axis(ax, [f"against {row[0]}" if len(rows) == 1 else row[0] for row in rows])
    totals = {sum(row[1:]) for row in rows}
    longest = max(totals)
    colours = (BLUE, "#E3E6E9", AMBER)
    size = _small()
    inches = ax.figure.get_figwidth() * ax.get_position().width * 0.62
    for row, (_, *split), chance in zip(y, rows, corrected, strict=True):
        at = 0
        for part, colour in zip(split, colours, strict=True):
            ax.barh(row, part, left=at, height=0.64, color=colour, edgecolor="white", linewidth=0.8)
            if part and part / longest * inches > len(str(part)) * size * 0.55 / 72:
                ax.text(at + part / 2, row, str(part), ha="center", va="center", fontsize=size,
                        color=ink_on(colour))  # fmt: skip
            at += part
        text = "< 0.001" if chance < 0.001 else number(chance, ".3f" if chance < 0.1 else ".2f")
        _beside(ax, row, text, color=INK if chance < 0.05 else QUIET)
    ax.annotate(
        "$p$", (1.02, 1.0), xycoords="axes fraction", xytext=(0, 3), textcoords="offset points",
        ha="left", va="bottom", fontsize=size, color=INK,
    )  # fmt: skip
    if len(totals) == 1:
        ax.plot([longest / 2] * 2, [-0.5, len(rows) - 0.5], color=INK, linewidth=0.9,
                linestyle=(0, (3, 2)), zorder=4)  # fmt: skip
    ax.set_xlim(0, longest)
    ax.grid(visible=False)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    if not spec.get("xlabel"):
        ax.set_xlabel(f"Tasks (of {longest})" if len(totals) == 1 else "Tasks")
    names = (f"{own} better", "tie", f"{own} worse")
    _legend_above(
        ax,
        {
            name: plt.Rectangle((0, 0), 1, 1, color=colour)
            for name, colour in zip(names, colours, strict=True)
        },
    )


# --- where the time or the money goes ---------------------------------------

_PART_GREYS = ("#8E979E", "#B9C0C6", "#DDE1E4", "#737B82", "#CBD0D4", "#A3ABB1")


def render_cost_parts(ax, spec: dict) -> None:
    """Where the time or the money goes: parts stacked in real units, with the totals.

    One bar per system, as long as what it costs, so the reader sees at once
    which system is cheaper and which part makes the difference. Choose over
    ``stacked_pct``, whose bars are all equally long and hide that one system
    costs a tenth, and over ``cost_quality`` when the parts are the message.

    ``categories`` are the systems, ``series`` the two to six parts with their
    ``values``, in the order they happen; ``xlabel`` has the unit. ``highlight``
    colours the part that makes the difference and turns the others grey.
    ``reference`` is the system to compare with: every total is then also
    printed as a multiple of its. ``fmt`` is the format of the numbers.
    """
    from chart_labels import fitting_format

    _alone(ax, "cost_parts", "'bar' with \"stacked\"")
    names = _names(spec, "categories")
    parts = _objects(spec, "series", "the parts of the cost", low=2, high=6)
    if len(names) > 14:
        raise SpecError(f"{len(names)} systems: past 14 rows show the totals with 'barh'")
    labels = [_name(part, f"series[{k}]") for k, part in enumerate(parts)]
    chosen = _highlight(spec, labels)
    table = np.vstack(
        [
            error_bars(part.get("values"), f"series[{k}].values", expect=len(names))
            for k, part in enumerate(parts)
        ]
    )
    totals = table.sum(axis=0)
    if totals.max() <= 0:
        raise SpecError("every cost is zero: there is nothing to draw")
    base = None
    if spec.get("reference") is not None:
        known = literal(str(spec["reference"]))
        if known not in names:
            raise SpecError(f"'reference' is {known!r}, not in 'categories': {', '.join(names)}")
        base = float(totals[names.index(known)])
        if base <= 0:
            raise SpecError(f"'reference' {known!r} costs nothing, so there is no multiple of it")
    fmt = fitting_format(spec, ".1f" if totals.max() < 100 else ".0f", totals)
    bright, greys = iter(PALETTE), iter(_PART_GREYS)
    colours = [next(bright) if not chosen or label in chosen else next(greys) for label in labels]
    _set_height(ax, spec, 0.38 * len(names) + 1.35)
    y = _rows_axis(ax, names)
    size = _small()
    inches = ax.figure.get_figwidth() * ax.get_position().width * 0.6
    left = np.zeros(len(names))
    for k, colour in enumerate(colours):
        ax.barh(y, table[k], left=left, height=0.62, color=colour, edgecolor="white", linewidth=0.8)
        for row, value, start in zip(y, table[k], left, strict=True):
            text = number(value, fmt)
            if value / totals.max() * inches > (len(text) + 1) * size * 0.5 / 72:
                ax.text(start + value / 2, row, text, ha="center", va="center", fontsize=size,
                        color=ink_on(colour))  # fmt: skip
        left = left + table[k]
    for row, whole in zip(y, totals, strict=True):
        ax.annotate(
            number(whole, fmt), (whole, row), xytext=(5, 0), textcoords="offset points",
            va="center", ha="left", fontsize=size + 0.5, fontweight="bold", color=INK,
        )  # fmt: skip
        if base is not None:
            ratio = whole / base
            text = number(ratio, ".2f" if ratio < 0.995 else ".1f")
            _beside(ax, row, text, color=QUIET)
    if base is not None:
        ax.annotate(
            _wrapped(f"times as much as {literal(str(spec['reference']))}", 13), (1.02, 1.0),
            xycoords="axes fraction", xytext=(0, 3), textcoords="offset points", ha="left",
            va="bottom", fontsize=size, color=QUIET,
        )  # fmt: skip
    label = max(len(number(whole, fmt)) for whole in totals) * size * 0.62 / 72 + 0.12
    ax.set_xlim(0, totals.max() * (1 + label / max(inches, 0.5)))
    _legend_above(
        ax,
        {
            label: plt.Rectangle((0, 0), 1, 1, color=colour)
            for label, colour in zip(labels, colours, strict=True)
        },
    )


ML_RENDERERS: dict = {
    "small_multiples": render_small_multiples,
    "shared_x": render_shared_x,
    "cost_quality": render_cost_quality,
    "win_matrix": render_win_matrix,
    "judge_agreement": render_judge_agreement,
    "error_kinds": render_error_kinds,
    "ablation": render_ablation,
    "above_noise": render_above_noise,
    "logit_lens": render_logit_lens,
    "agent_steps": render_agent_steps,
    "embedding_map": render_embedding_map,
    "regime_map": render_regime_map,
    "token_links": render_token_links,
    "picture_rows": render_picture_rows,
    "parity": render_parity,
    "input_effect": render_input_effect,
    "win_tie_loss": render_win_tie_loss,
    "cost_parts": render_cost_parts,
}
