"""Values and names beside their marks, for the comparison charts.

A value printed next to its mark makes the grid behind it superfluous, and a
name printed there saves the trip to a legend. Both only work when the text
clears its mark at every figure width, so everything here is placed in POINTS
from the mark. The offsets used to be a share of the data range: right at
6.5 in, and at one column (3.25 in) "92.3" was printed through its own dot.
"""

from __future__ import annotations

import math
import re
import textwrap
import warnings
from functools import lru_cache
from typing import TYPE_CHECKING

import matplotlib
import numpy as np
from chart_common import SpecError, number_format
from chart_style import PALETTE, content_places, literal, set_axis_role
from matplotlib.transforms import offset_copy

if TYPE_CHECKING:
    from collections.abc import Callable

#: Text on the page: names and values, then notes and secondary numbers.
INK = "#1A1A1A"
SOFT_INK = "#555555"
#: What ``highlight`` leaves in the background, as a fill and as a line.
MUTED_FILL = "#C6CBD1"
MUTED_LINE = "#9AA3AD"


def value_pt() -> float:
    """Size of a number printed beside its mark."""
    return max(7.5, matplotlib.rcParams["font.size"] - 1.5)


def fitting_format(spec: dict, default: str, values) -> str:
    """``fmt`` from the spec, or ``default`` with the decimals these numbers need.

    Methods that differ by 0.0006 all printed "0.9" under the default
    ``".1f"``: the figure said there was no difference. Without a ``fmt`` the
    range of ``values`` gets two significant digits, never fewer decimals than
    the default has.
    """
    fmt = number_format(spec, "fmt", default)
    reach = float(np.ptp(np.asarray(values, dtype=float)))
    if spec.get("fmt") is not None or reach <= 0:
        return fmt
    need = min(8, 1 + math.ceil(-math.log10(reach)))
    return re.sub(r"\.(\d+)f", lambda m: f".{max(int(m[1]), need)}f", fmt)


@lru_cache(maxsize=4096)
def _measured(text: str, points: float, family: tuple[str, ...]) -> float:
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    # The glyph gate judges the figure itself, not this measurement.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        path = TextPath((0, 0), text, size=points, prop=FontProperties(family=list(family)))
    return float(path.get_extents().width) / 72.0 if len(path.vertices) else 0.0


def text_width_in(text: str, points: float) -> float:
    """Width in inches of the longest line of ``text`` set at ``points``."""
    family = tuple(matplotlib.rcParams["font.family"])
    return max(_measured(line, points, family) if line else 0.0 for line in text.split("\n"))


def wrapped(text: str, points: float, width_in: float) -> str:
    """``text`` broken at its spaces so that each line fits ``width_in``, where it can."""
    whole = text_width_in(text, points)
    if whole <= width_in:
        return text
    chars = max(6, int(len(text) * width_in / whole))
    return textwrap.fill(text, chars, break_long_words=False)


def axes_size_in(ax) -> tuple[float, float]:
    """Width and height of this axes' box in inches, before layout has run.

    ``get_position`` is the subplot's share of the figure, so a panel cell
    reads its own width and not the page's. Layout then gives back about 15%
    that the margins held.
    """
    fig_w, fig_h = ax.figure.get_size_inches()
    box = ax.get_position()
    return max(0.8, box.width * fig_w * 1.15), max(0.6, box.height * fig_h * 1.15)


def row_axes_width_in(ax, names: list[str]) -> float:
    """Width left for the data once the row names have taken theirs."""
    cell = ax.figure.get_size_inches()[0] * ax.get_position().width * 1.25
    widest = max(text_width_in(n, matplotlib.rcParams["ytick.labelsize"]) for n in names)
    return max(0.6, cell - widest - 0.3)


def data_range(low: float, high: float) -> float:
    """``high - low``, or a little when every value is the same.

    Values of 0.9120 to 0.9126 are a range of 0.0006 and get the whole axis: a
    floor in percent of the value drew them all in one corner.
    """
    if high - low > 1e-9 * max(abs(low), abs(high)):
        return high - low
    return max(abs(high) * 0.02, 1e-9)


def padded_limits(
    low: float, high: float, axes_in: float, before_in: float, after_in: float
) -> tuple[float, float]:
    """``low..high`` widened so that text of these widths fits on either side.

    The room is stated in inches and the limits are data units, and how many
    units an inch is worth depends on the limits; this solves that exactly.
    Text never takes more than 60% of the axes, so the data stays visible.
    """
    room = before_in + after_in
    if room <= 0:
        return low, high
    inner = data_range(low, high)
    share = min(0.6, room / axes_in)
    total = inner / (1.0 - share)
    return (
        low - total * share * before_in / room,
        high + total * share * after_in / room,
    )


def spread(values: np.ndarray, gap: float, lo: float, hi: float) -> np.ndarray:
    """Nudge label positions apart, keeping their order, inside ``[lo, hi]``.

    Only the text moves; lines and markers stay on the real values. Labels
    that would touch move apart around their common middle, so none drifts
    further than it must. With no room for ``gap`` they are spaced evenly.
    """
    values = np.asarray(values, dtype=float)
    n = values.size
    if n < 2:
        return values
    order = np.argsort(values, kind="stable")
    out = np.empty(n, dtype=float)
    if gap * (n - 1) > (hi - lo):
        out[order] = np.linspace(lo, hi, n)
        return out

    def start(block: list[float]) -> float:
        reach = gap * (len(block) - 1)
        return min(max(sum(block) / len(block) - reach / 2, lo), hi - reach)

    blocks: list[list[float]] = []
    for value in values[order]:
        blocks.append([float(value)])
        while len(blocks) > 1 and start(blocks[-2]) + gap * len(blocks[-2]) > start(blocks[-1]):
            blocks[-2:] = [blocks[-2] + blocks[-1]]
    out[order] = [start(block) + gap * k for block in blocks for k in range(len(block))]
    return out


#: Where a label sits from its mark: direction, then how it is anchored.
_SIDES = {
    "right": ((1, 0), "left", "center"),
    "left": ((-1, 0), "right", "center"),
    "above": ((0, 1), "center", "bottom"),
    "below": ((0, -1), "center", "top"),
}


def beside(ax, text: str, xy, side: str, *, gap: float = 4.0, **style):
    """Print ``text`` ``gap`` points to one side of the point ``xy``."""
    (dx, dy), ha, va = _SIDES[side]
    kwargs = {"fontsize": value_pt(), "color": INK, "ha": ha, "va": va, **style}
    return ax.annotate(
        text,
        xy,
        xytext=(dx * gap, dy * gap),
        textcoords="offset points",
        annotation_clip=False,
        **kwargs,
    )


def label_line_ends(
    ax, names: list[str], x_end: float, ys, *, inks: list[str] | None = None
) -> bool:
    """Name every line at its right end; ``False`` when the names do not fit.

    They do not when there are too many for the height, or when one is so long
    that it would take more than 40% of the width from the lines.

    Call it once both axis limits are final. The names hang outside the axes,
    where layout reserves their width. Names that would touch are moved apart,
    each with a thin leader back to its line's end at ``x_end``.
    """
    points = value_pt()
    axes_w, axes_h = axes_size_in(ax)
    gap = points * 1.25 / 72.0 / axes_h
    widest = max(text_width_in(name, points) for name in names)
    if gap * len(names) > 1.0 or widest > 0.4 * axes_w:
        return False
    low, high = (float(v) for v in ax.yaxis.get_transform().transform(list(ax.get_ylim())))
    here = np.asarray(ax.yaxis.get_transform().transform(np.asarray(ys, dtype=float)))
    wanted = (here - low) / (high - low)
    left, right = (float(v) for v in ax.xaxis.get_transform().transform(list(ax.get_xlim())))
    end = (float(ax.xaxis.get_transform().transform([x_end])[0]) - left) / (right - left)
    # In points from the plot's edge: long names shrink the plot, not the gap.
    near, far = (offset_copy(ax.transAxes, fig=ax.figure, x=x, units="points") for x in (6.0, 16.0))
    placed = spread(wanted, gap, gap / 2, 1.0 - gap / 2)
    # One name moved aside takes all of them to the same edge, each with its leader.
    aside = bool(np.any(np.abs(placed - wanted) * axes_h * 72.0 > 3.0))
    for name, at, true, ink in zip(names, placed, wanted, inks or [INK] * len(names), strict=True):
        leader = {
            "arrowstyle": "-",
            "color": MUTED_LINE,
            "lw": 0.6,
            # To the name's near edge, not its middle, or it crosses the next name.
            "relpos": (0.0, 0.5),
            "shrinkA": 1,
            "shrinkB": 3,
        }
        ax.annotate(
            name,
            xy=(end, true),
            xycoords="axes fraction",
            xytext=(1.0, at),
            textcoords=far if aside else near,
            ha="left",
            va="center",
            fontsize=points,
            color=ink,
            annotation_clip=False,
            arrowprops=leader if aside else None,
        )
    return True


#: Below this width a figure is one column of a two-column page.
_ONE_COLUMN_IN = 4.5


def canvas(wide: str, narrow: str) -> Callable[[dict, float], str]:
    """A default ``aspect``: one shape across the page, a taller one in a column."""
    return lambda _spec, width: wide if width > _ONE_COLUMN_IN else narrow


def canvas_of_rows(key: str, row_in: float, rest_in: float) -> Callable[[dict, float], str]:
    """A default ``aspect`` whose height follows the number of rows in ``key``."""

    def pick(spec: dict, width: float) -> str:
        rows = spec.get(key)
        count = len(rows) if isinstance(rows, list) else 6
        # The type is smaller in a column, so the rows may be closer.
        scale = 1.0 if width > _ONE_COLUMN_IN else 0.82
        return f"{width:g}:{max(1.5, scale * (count * row_in + rest_in)):.2f}"

    return pick


def highlighted(spec: dict, names: list[str], what: str) -> set[int] | None:
    """Positions named by ``highlight``, or ``None`` when the spec has none.

    ``highlight`` is one name or a list of names. Those keep their colour and
    everything else turns grey: a figure with one point to make makes it.
    """
    raw = spec.get("highlight")
    if raw is None:
        return None
    wanted = [raw] if isinstance(raw, str) else raw
    if not isinstance(wanted, list) or not wanted or not all(isinstance(w, str) for w in wanted):
        raise SpecError(f"'highlight' must be a name or a list of names from {what}, got {raw!r}")
    shown = [literal(w) for w in wanted]
    unknown = [w for w in shown if w not in names]
    if unknown:
        raise SpecError(
            f"'highlight' names {unknown}, which {what} does not have. It holds: "
            f"{', '.join(names[:12])}."
        )
    return {i for i, name in enumerate(names) if name in shown}


#: Series left in the background that a legend still has to tell apart.
_GREYS = ("#59626C", "#8D969F", "#B9C0C7", "#717A84", "#A5ADB5", "#464D55", "#CDD3D8")


def series_colour(index: int, chosen: set[int] | None) -> str:
    """The colour of series ``index``: its own, or by ``highlight``.

    Without ``highlight`` every series has its palette colour. With it, the
    first one picked out is blue in every figure of the paper, whatever its
    place in the list, and those behind take greys of their own.
    """
    if chosen is None:
        return PALETTE[index % len(PALETTE)]
    if index in chosen:
        return PALETTE[sum(k < index for k in chosen) % len(PALETTE)]
    return _GREYS[(index - sum(k < index for k in chosen)) % len(_GREYS)]


def error_note(ax, spec: dict) -> None:
    """Print ``error_label`` — what the error bars are — above the plot's right end.

    "± 2 SD, 5 seeds" and "95% CI" look the same drawn, and a reader who
    guesses wrong misjudges every comparison in the figure.
    """
    note = spec.get("error_label")
    if note is None:
        return
    if not isinstance(note, str) or not note.strip():
        raise SpecError(
            "'error_label' must say what the error bars are, such as "
            f"'Error bars: ± 2 SD, 5 seeds', got {note!r}"
        )
    figure = ax.figure
    if getattr(figure, "aii_title_drawn", True) or content_places(figure) != 1:
        # A drawn title or a panel's heading has that line. ``chart_gen`` prints the
        # note under the x axis' name, where nothing a renderer places can be moved by it.
        ax.aii_note = literal(note)
        return
    ax.set_title(literal(note), loc="right", fontsize=value_pt(), color=SOFT_INK)


def quiet_rows(ax) -> None:
    """Take the frame off a chart whose rows are named: names need no axis line."""
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.grid(visible=False, axis="y")


def no_axis(ax, which: str) -> None:
    """Take the frame off a CATEGORY side: its names already say what it is."""
    side = "bottom" if which == "x" else "left"
    ax.tick_params(axis=which, length=0, **{f"label{side}": False})
    ax.spines[side].set_visible(False)
    ax.grid(visible=False, axis=which)


def numeric_axis(ax, which: str) -> None:
    """Tell the fitters/gate that this side is a number scale even when hidden."""
    set_axis_role(ax, which, "numeric")


def category_axis(ax, which: str) -> None:
    """Tell the fitters/gate that this side names rows or positions, not a scale."""
    set_axis_role(ax, which, "category")
