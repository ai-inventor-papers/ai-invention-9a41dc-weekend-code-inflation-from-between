"""Seven figures that were still being hand-written because nothing covered them.

Each earns its place the same way the rest of the catalogue does: it is the
figure a paper actually draws for a question the existing types answer badly.

* ``beeswarm`` — every observation, packed so none hides another. ``strip``
  jitters at random, so at forty points per group it still stacks and the
  visible density stops matching the real one.
* ``volcano`` — effect size against significance, the standard screen when
  many comparisons were made at once. A ``bar`` of effects hides which of
  them survived correction; a table of p-values hides which effects are big.
* ``joint`` — a scatter with its two marginal distributions. The correlation
  and each variable's own shape are usually asked in the same breath, and
  splitting them across three figures loses the link.
* ``bump`` — rank over time, one line per item. ``slope`` does this for two
  time points; a leaderboard over eight releases needs the whole path, and on
  a value axis the reordering — which is the story — is invisible.
* ``splom`` — every pair of variables as its own scatter. ``corr`` gives one
  number per pair, and the same 0.81 is a straight line, two clusters, or a
  blob with an outlier.
* ``fan`` — nested quantile bands around a median. ``line`` takes one
  symmetric ± band, which assumes a symmetry a bounded or skewed quantity does
  not have: a ±std band on an accuracy near its ceiling implies scores above
  100%, and quantiles cannot.
* ``seqheat`` — a per-token quantity drawn ON the text it belongs to. A
  ``heatmap`` of the same numbers puts token indices on an axis, so the reader
  holds the sequence in their head; a ``bar`` per token loses the reading
  order the moment it wraps.
"""

from __future__ import annotations

import itertools
import textwrap

import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SpecError,
    colour_map,
    draw_legend,
    flag,
    ink_on,
    kde_bandwidth,
    kernel_density,
    labels_for,
    legend_place,
    number_format,
    number_option,
    numbers,
    readable_ink,
    require_positive,
    series_line_style,
    series_of,
    type_name,
)
from chart_labels import highlighted
from chart_renderers_dist import (
    CENTRE_INK,
    QUIET,
    SOFT_INK,
    axes_inches,
    group_colours,
    light_to_dark,
    print_centres,
    small_pt,
    text_inches,
    tint,
    upright_columns,
)
from chart_style import (
    DIVERGING_CMAP,
    PALETTE,
    PAPER_TEXT_WIDTH_IN,
    card_pt,
    content_places,
    literal,
    number,
    place_legend,
    place_point_label,
    set_axis_role,
)
from matplotlib import rcParams
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.patheffects import withStroke
from matplotlib.ticker import MaxNLocator


def render_beeswarm(ax, spec: dict) -> None:
    """Every observation as a point, spread sideways in proportion to density.

    For when the reader must see the raw sample AND its density — feature
    attributions per instance, per-seed scores, latency per request. Choose
    over ``strip``, which offsets points at random and so still overlaps at
    any real n: the eye reads the resulting clumps as density and they are
    partly collision. Choose over ``violin`` when n is small enough that a
    smoothed density would invent shape the data does not support — twelve
    seeds and twelve thousand look identical once smoothed.

    A point's distance from the middle follows how many others share its
    height, and points of neighbouring heights land on opposite sides, so the
    outline is the sample's density and no columns appear that are not in the
    data. The figure is the same on every run. Past roughly a hundred
    observations at one height the markers touch; ``violin`` is then better.

    ``point_spread`` (default 0.34) is how wide the swarm may get in category
    units, ``show_median`` (default true) draws each group's median as a black
    rule with its value, ``highlight`` singles groups out in colour, and
    ``comparisons`` puts brackets over tested pairs
    (``{"a": ..., "b": ..., "label": "p = 0.003"}``).
    """
    series = series_of(spec)
    width = number_option(spec, "point_spread", 0.34, minimum=0.0)
    data = [numbers(entry.get("values"), f"series[{i}].values") for i, entry in enumerate(series)]
    colours = group_colours(spec, series)
    show_median = flag(spec, "show_median", True)
    for i, values in enumerate(data):
        ax.scatter(
            i + _swarm_offsets(values) * width,
            values,
            s=20,
            color=tint(colours[i], 0.68),
            edgecolors="white",
            linewidths=0.35,
            zorder=3,
        )
        if show_median:
            median = float(np.median(values))
            reach = width * 1.15
            ax.plot(
                [i - reach, i + reach],
                [median, median],
                color=CENTRE_INK,
                linewidth=1.8,
                solid_capstyle="butt",
                zorder=4,
            )
    if show_median:
        medians = [float(np.median(values)) for values in data]
        print_centres(ax, range(len(data)), medians, "median", rule=width * 1.15, marks=width)
    names = [entry.get("label") or str(i + 1) for i, entry in enumerate(series)]
    labels = labels_for({"categories": spec.get("categories") or names}, len(series))
    ax.set_xticks(np.arange(len(series)), labels=labels)
    ax.tick_params(axis="x", length=0)
    ax.set_xlim(-0.5, len(series) - 0.4)


def _swarm_offsets(values: np.ndarray) -> np.ndarray:
    """Sideways places in −1 … +1, wide where many values are alike.

    The side comes from the van der Corput sequence over the sorted values:
    each next point falls into the largest free gap, which spreads neighbours
    apart without a random number. Values that are exactly equal stand in an
    even row instead. The reach at a height is the count there against the
    busiest height of the SAME group, so 100 equal values draw about twelve
    times as wide as 8.
    """
    if values.size < 2:
        return np.zeros(values.size)
    span = float(values.max() - values.min()) or 1.0
    bins = max(1, min(60, int(np.sqrt(values.size) * 1.5)))
    slot = np.clip(((values - values.min()) / span * bins).astype(int), 0, bins - 1)
    counts = np.bincount(slot, minlength=bins).astype(float)
    centres = values.min() + (np.arange(bins) + 0.5) / bins * span
    reach = np.clip(np.interp(values, centres, counts) - 1.0, 0.0, None)
    order = np.argsort(values, kind="stable")
    side = np.zeros(values.size)
    side[order] = [2.0 * _van_der_corput(k + 1) - 1.0 for k in range(values.size)]
    for value, count in zip(*np.unique(values, return_counts=True), strict=True):
        if count >= _EVEN_ROW:
            side[values == value] = np.linspace(-1.0, 1.0, count)
    offsets = side * reach
    widest = float(np.abs(offsets).max())
    return offsets / widest if widest > 0 else offsets


#: Equal values from this many on are a row; a pair would stand at both edges.
_EVEN_ROW = 4


def _van_der_corput(index: int) -> float:
    """The ``index``-th term in base 2: 1/2, 1/4, 3/4, 1/8, 5/8, …"""
    value, share = 0.0, 0.5
    while index:
        value += share * (index & 1)
        index >>= 1
        share /= 2
    return value


def render_volcano(ax, spec: dict) -> None:
    """Effect size against significance, with both thresholds drawn.

    The screen figure for many comparisons at once — every ablation, every
    feature, every prompt variant on one panel — where the finding is which
    ones are BOTH large and significant. Choose over a ``bar`` of effect
    sizes, which cannot show whether a difference survived multiple-testing
    correction, and over a table of p-values, which cannot show whether the
    significant ones are big enough to matter.

    Takes ``x``/``values`` like every other type, and also accepts ``effect``
    and ``p`` under their own names, which is how a spec for this figure reads
    naturally. Both spellings draw the same figure; neither was named anywhere
    until now, so the only way to find them was to read this function.

    ``p`` values are converted to −log10 here rather than accepted
    pre-transformed, so the threshold line and the points cannot disagree.

    Effects that clear both thresholds are green above zero and amber below
    it; everything else is grey. The row above the plot counts both and says
    what the thresholds are.

    Keys: ``series[0].x`` / ``values`` / ``labels`` (names of the points),
    ``alpha`` (default 0.05), ``min_effect`` (default 0), ``unit`` (of the
    effect, such as " points"), ``higher_is_better`` (calls the two sides
    better and worse in place of higher and lower; ``false`` turns them
    round), ``max_labels`` (default 8, most significant first: with every
    point named the plot is unreadable), ``legend_loc``.
    """
    series = series_of(spec)
    entry = series[0]
    effect = numbers(entry.get("x") or entry.get("effect"), "series[0].x")
    raw_p = numbers(entry.get("values") or entry.get("p"), "series[0].values", expect=effect.size)
    if np.any(raw_p <= 0) or np.any(raw_p > 1):
        bad = [float(v) for v in raw_p if v <= 0 or v > 1][:3]
        raise SpecError(
            f"'values' holds p-values and {bad} fall outside (0, 1]. Pass the "
            "p-values themselves — the figure takes −log10 of them, so a "
            "pre-transformed column would be logged twice."
        )
    # Through the shared gate, not `float(spec.get(...))`. Both of these are
    # THRESHOLDS, and every comparison against a NaN one is False: with
    # `alpha: NaN` no point is significant, nothing is highlighted, the
    # threshold line is drawn at NaN so it is not drawn at all, and the
    # annotation reads "p ≤ nan" — a volcano plot whose whole subject is which
    # points are significant, showing none, at exit 0. A string got as far as
    # `could not convert string to float` with nothing about the spec key.
    alpha = number_option(spec, "alpha", 0.05, minimum=0.0)
    if not 0.0 < alpha <= 1.0:
        raise SpecError(
            f"'alpha' is {alpha:g}. It is a p-value threshold, so it lies above 0 and at "
            "most 1 — the line is drawn at −log10 of it, which has nowhere to go at 0."
        )
    # A negative floor marks EVERYTHING significant, since `abs(effect)` clears
    # it always; that is the one value which changes the figure's claim without
    # changing anything a reader could notice.
    min_effect = number_option(spec, "min_effect", 0.0, minimum=0.0)
    significance = -np.log10(raw_p)

    strong = (np.abs(effect) >= min_effect) & (raw_p <= alpha)
    ax.scatter(
        effect[~strong],
        significance[~strong],
        s=20,
        color=tint(QUIET, 0.65),
        edgecolors="none",
        zorder=2,
    )
    unit = literal(spec.get("unit") or "")
    # The sign in the text font: CMU Serif has no ≤, and the one it borrows is bolder.
    rule = rf"$p \leq {alpha:g}$" + (
        ""
        if not min_effect
        else f", at least {min_effect:g}{unit}"
        if unit
        else f", effect at least {min_effect:g}"
    )
    good_side = flag(spec, "higher_is_better", True)
    # Given at all: only then does the default make no difference.
    judged = good_side == flag(spec, "higher_is_better", False)
    up, down = ("better", "worse") if judged else ("higher", "lower")
    if not good_side:
        up, down = down, up
    better, worse = PALETTE[2], PALETTE[1]
    for word, side, colour in (
        (up, strong & (effect >= 0), better if good_side else worse),
        (down, strong & (effect < 0), worse if good_side else better),
    ):
        if side.any():
            ax.scatter(
                effect[side],
                significance[side],
                s=36,
                color=colour,
                edgecolors="white",
                linewidths=0.5,
                label=f"{int(side.sum())} {word}",
                zorder=3,
            )
    # The thresholds are context, so they are thin and grey, and the one a
    # reader cannot take off the axis carries its value.
    lines = {"color": "#8A9096", "linewidth": 0.8, "linestyle": (0, (4, 3)), "zorder": 1}
    ax.axhline(-np.log10(alpha), **lines)
    if min_effect:
        # As a collection, which a name may cross: kept off these two lines, the
        # names of a narrow plot went out over the y axis.
        ax.vlines(
            [-min_effect, min_effect],
            0.0,
            1.0,
            transform=ax.get_xaxis_transform(),
            colors=lines["color"],
            linewidths=lines["linewidth"],
            linestyles=[lines["linestyle"]],
            zorder=1,
        )
    # Room on both sides of zero alike: a screen cut off tighter on one side
    # looks as if that side had fewer results.
    ax.margins(x=0.08, y=0.09)
    ax.grid(visible=False)

    names = entry.get("labels")
    if names:
        if not isinstance(names, list) or len(names) != effect.size:
            raise SpecError(
                f"series[0].labels has {len(names) if isinstance(names, list) else '?'} "
                f"entries but there are {effect.size} points"
            )
        # Only points that cleared both thresholds, most significant first, and
        # only where the name has somewhere to sit. Labelling all 20 survivors
        # of a 60-point screen printed them over each other, which loses more
        # names than showing six does. Candidates are spaced on the normalised
        # axes so the choice is deterministic and needs no rendered geometry.
        limit = int(number_option(spec, "max_labels", 8, minimum=0, integer=True))
        # On a narrow figure the same name covers a larger share of the axes.
        squeeze = max(1.0, 6.0 / axes_inches(ax)[0])
        span_x = float(effect.max() - effect.min()) or 1.0
        span_y = float(significance.max() - significance.min()) or 1.0
        candidates = np.where(strong)[0]
        placed: dict[int, str] = {}
        width_in, height_in = axes_inches(ax)
        for i in candidates[np.argsort(-significance[candidates])]:
            if len(placed) >= limit:
                break
            name_in = text_inches(ax, literal(names[i]), small_pt())
            if name_in > 0.45 * width_in:
                # A name half as wide as the plot pushes the points together.
                continue
            # On the side where no other coloured point lies near the name:
            # over a neighbour it is read as the neighbour's.
            across = (effect[candidates] - effect[i]) / span_x * width_in / 1.16
            up = (significance[candidates] - significance[i]) / span_y * height_in / 1.18
            level = (np.abs(up) < 0.24) & (candidates != i)
            # To the right first, unless the name would leave the plot there and
            # fits on the left; never across the y axis, where it hides ticks.
            per_in = span_x * 1.16 / width_in
            room_right = (float(effect.max()) - effect[i] + 0.08 * span_x) / per_in
            room_left = (effect[i] - float(effect.min()) + 0.08 * span_x) / per_in
            ways = [("left", 1.0), ("right", -1.0)]
            if room_left < name_in + 0.07:
                ways = ways[:1]
            elif room_right < name_in + 0.07:
                ways = ways[::-1]
            side = next(
                (
                    ha
                    for ha, way in ways
                    if not np.any(level & (across * way >= 0) & (across * way < name_in + 0.12))
                ),
                None,
            )
            if side is None:
                continue
            near = any(
                abs(effect[i] - effect[j]) / span_x < 0.12 * squeeze
                and abs(significance[i] - significance[j]) / span_y < 0.07 * squeeze
                for j in placed
            )
            if not near:
                placed[int(i)] = side
        # A name past the last point gets its room inside the frame: outside it
        # the whole plot would shrink for one word.
        left, right = ax.get_xlim()
        per_in = (right - left) / width_in
        ends = [
            effect[i] + per_in * (text_inches(ax, literal(names[i]), small_pt()) + 0.2)
            for i in placed
            if effect[i] > 0
        ]
        reach = min(max(ends, default=right), right + 0.3 * span_x)
        if reach > right:
            ax.set_xlim(left, reach)
            placed = {i: "left" if effect[i] > 0 else side for i, side in placed.items()}
        for i, side in placed.items():
            place_point_label(
                ax,
                literal(names[i]),
                (effect[i], significance[i]),
                offset=(5 if side == "left" else -5, 4),
                ha=side,
                fontsize=small_pt(),
                path_effects=[withStroke(linewidth=2.0, foreground="white")],
            )
    ax.set_xlabel(literal(spec.get("xlabel") or "Effect size"))
    ax.set_ylabel(literal(spec["ylabel"]) if spec.get("ylabel") else r"$-\log_{10}\,p$")
    if strong.any():
        loc = legend_place(spec)
        lone = content_places(ax.figure) == 1
        above = lone and not getattr(ax.figure, "aii_title_drawn", True)
        if above and loc is None:
            handles, words = ax.get_legend_handles_labels()
            pt = float(rcParams["legend.fontsize"])
            row = sum(text_inches(ax, w, pt) + 2.8 * pt / 72 for w in [*words, rule])
            # Under the rule instead of beside it where the page is too narrow.
            narrow = row > ax.figure.get_figwidth() - 0.5
            legend = place_legend(
                ax,
                handles if narrow else [*handles, Line2D([], [], linestyle="none")],
                words if narrow else [*words, rule],
                title=rule if narrow else None,
                title_fontsize=pt,
                loc="lower left",
                bbox_to_anchor=(0.0, 1.0),
                ncols=len(words) + (not narrow),
                borderaxespad=0.15,
                borderpad=0.2,
                handlelength=0.8,
                handletextpad=0.4,
                columnspacing=1.2,
            )
            legend.set_alignment("left")
        else:
            tight = loc is None
            if tight:
                # A panel's cell has no free corner of this size: the legend hid
                # three of ten findings there. It gets room above the points.
                low, high = ax.get_ylim()
                taken = min(0.42, 2.6 * 1.35 * small_pt() / 72 / axes_inches(ax)[1])
                ax.set_ylim(low, low + (high - low) / (1.0 - taken))
            legend = place_legend(
                ax,
                loc="upper right" if tight else loc,
                title=rule,
                fontsize=small_pt(),
                title_fontsize=small_pt(),
                ncols=2 if tight else 1,
                **({"handletextpad": 0.2, "columnspacing": 0.8, "borderpad": 0.1} if tight else {}),
            )
            if legend is not None:
                legend.set_alignment("left")
    else:
        # Nothing passed, so there is no legend to say what the line is.
        ax.annotate(
            f"p = {alpha:g}",
            (1.0, -np.log10(alpha)),
            xycoords=ax.get_yaxis_transform(),
            textcoords="offset points",
            xytext=(0, 3),
            ha="right",
            va="bottom",
            fontsize=small_pt(),
            color=SOFT_INK,
        )


def render_joint(ax, spec: dict) -> None:
    """A scatter with the marginal distribution of each variable beside it.

    For when the relationship AND the two distributions are all part of the
    claim — a correlation that turns out to be driven by a bimodal x, a
    ceiling in y that the scatter alone hides in a band of points. Choose
    over ``scatter`` whenever "and how are they each distributed?" is the
    obvious follow-up question, which for a headline correlation it always
    is. Past a few thousand points prefer ``hexbin``: the marginals stay
    honest but the middle becomes a blob.

    The marginals are drawn in axes attached to this one, so they share its
    limits exactly — a marginal on its own scale is worse than none.

    Two or three series are two or three groups of points: each has its own
    colour and marker, and the marginals become smooth curves, since
    overlapping bars cannot be told apart.

    Keys: ``series[].x``, ``series[].values`` (or ``y``), ``series[].label``,
    ``bins`` (bars of a single group's marginals, default 30).
    """
    series = series_of(spec)
    if len(series) > MAX_JOINT_GROUPS:
        raise SpecError(
            f"a joint plot shows at most {MAX_JOINT_GROUPS} groups, got {len(series)}: more "
            "clouds than that cover each other. Use a 'panel' of scatters, or merge groups."
        )
    bins = int(number_option(spec, "bins", 30, minimum=2, integer=True))
    clouds = []
    for i, entry in enumerate(series):
        x = numbers(entry.get("x"), f"series[{i}].x")
        y = numbers(entry.get("values") or entry.get("y"), f"series[{i}].values", expect=x.size)
        clouds.append((x, y))

    # Attached rather than free-floating: ``inset_axes`` with ``sharex``/
    # ``sharey`` keeps the marginal aligned with the scatter under whatever
    # limits constrained layout settles on.
    top = ax.inset_axes([0, 1.015, 1, 0.15], sharex=ax)
    right = ax.inset_axes([1.01, 0, 0.11, 1], sharey=ax)
    for i, (x, y) in enumerate(clouds):
        colour, marker = PALETTE[i], ("o", "^", "s")[i]
        label = series[i].get("label")
        ax.scatter(
            x,
            y,
            s=20,
            color=to_rgba(colour, 0.6),
            marker=marker,
            edgecolors="white",
            linewidths=0.3,
            label=literal(label) if label else None,
            zorder=3,
        )
        if len(clouds) == 1:
            soft = {"color": tint(colour, 0.45), "edgecolor": "white", "linewidth": 0.4}
            top.hist(x, bins=bins, **soft)
            right.hist(y, bins=bins, orientation="horizontal", **soft)
            continue
        for margin, values, flat in ((top, x, True), (right, y, False)):
            grid, curve = _smooth(values, f"series[{i}]")
            if flat:
                margin.fill_between(grid, curve, color=to_rgba(colour, 0.16), linewidth=0)
                margin.plot(grid, curve, color=colour, linewidth=1.2)
            else:
                margin.fill_betweenx(grid, curve, color=to_rgba(colour, 0.16), linewidth=0)
                margin.plot(curve, grid, color=colour, linewidth=1.2)
    top.set_ylim(bottom=0)
    right.set_xlim(left=0)
    for margin in (top, right):
        margin.set_axis_off()
    if any(entry.get("label") for entry in series):
        place_legend(ax, loc=legend_place(spec) or "best")


#: Clouds of points one pair of axes can hold and still be told apart.
MAX_JOINT_GROUPS = 3


def _smooth(values: np.ndarray, what: str) -> tuple[np.ndarray, np.ndarray]:
    """A density curve of ``values``, cut where the data end: no tail past the last point."""
    ordered = np.sort(values)
    grid = np.linspace(float(ordered[0]), float(ordered[-1]), 200)
    return grid, kernel_density(ordered, grid, kde_bandwidth(ordered, what, None))


def render_bump(ax, spec: dict) -> None:
    """Rank over time, one line per item — who overtook whom, and when.

    For a leaderboard's evolution across releases, or any ordering that
    changes: the crossing points ARE the finding. Choose over ``line`` on the
    underlying score, where a reordering among close values is invisible, and
    over ``slope``, which shows the same reordering for exactly two time
    points and cannot show the path between more.

    Ranks are computed here from the values, so the lines cannot disagree
    with the numbers. Rank 1 is the best and sits at the top. Each item is
    named at the end of its own line.

    Keys: ``series[].values``, ``series[].label``, ``periods`` (names along
    x), ``higher_is_better`` (default true), ``highlight`` (an item or a list:
    in colour, the rest thin grey lines told apart by their names, which then
    stand at both ends where grey lines cross), ``legend_loc`` (a legend there
    instead of the names at the line ends).
    """
    series = series_of(spec)
    periods = spec.get("periods") or spec.get("categories")
    length = max(len(entry.get("values") or []) for entry in series)
    if length < 2:
        raise SpecError("a bump chart needs at least two time points per item")
    values = np.vstack(
        [
            numbers(entry.get("values"), f"series[{i}].values", expect=length)
            for i, entry in enumerate(series)
        ]
    )
    higher_is_better = flag(spec, "higher_is_better", True)
    ordered = -values if higher_is_better else values
    # A bump chart has one row per rank, so two items on the same score have
    # nowhere to both go. ``argsort`` is stable and would put whichever appears
    # first in the spec on the better row: two models level at 80.0 were drawn
    # as a permanent one-rank gap, and moving them past each other in the spec
    # — same numbers — produced a crossing that never happened. The crossings
    # are the whole finding of this chart type, so a fabricated one is fatal.
    names = [str(entry.get("label") or i + 1) for i, entry in enumerate(series)]
    for column in range(length):
        seen: dict[float, int] = {}
        for row, value in enumerate(values[:, column]):
            first = seen.setdefault(float(value), row)
            if first != row:
                where = periods[column] if periods and column < len(periods) else column + 1
                raise SpecError(
                    f"{names[first]!r} and {names[row]!r} both score {value:g} at {where!r}. "
                    "A bump chart "
                    "draws one item per rank row, so a tie can only be broken by the order "
                    "the series happen to appear in — and reordering them would show a "
                    "crossing that is not in the data. Separate the tied values, or use "
                    "'line' (or 'slope' for two periods), which draw the scores themselves "
                    "and can show a tie as a tie."
                )
    # ``argsort`` twice turns a column of values into its ranks, 1 = best.
    ranks = np.argsort(np.argsort(ordered, axis=0), axis=0) + 1

    x = np.arange(length)
    picked = highlighted(spec, [literal(name) for name in names], "the series labels")
    keyed = legend_place(spec)
    for i, entry in enumerate(series):
        style = series_line_style(spec, entry, i, length, mark_single=True)
        loud = picked is None or i in picked
        if not loud:
            # One look for all of them: dashes and shapes that nobody has to
            # tell apart flicker behind the line that matters.
            style["color"] = "#B4BAC0"
            if entry.get("linestyle") is None:
                style["linestyle"] = "-"
            if entry.get("marker") is None:
                style["marker"] = "o"
        style.update(
            linewidth=2.4 if loud else 1.3,
            markersize=8.0 if loud else 4.5,
            markeredgecolor="white",
            markeredgewidth=0.9,
        )
        ax.plot(
            x,
            ranks[i],
            label=literal(entry["label"]) if entry.get("label") else None,
            zorder=4 if loud else 3,
            # The last marker stands on the frame's edge and is drawn whole.
            clip_on=False,
            **style,
        )
        if keyed is None and entry.get("label"):
            # At the end of its line a name needs no key, and the names come
            # out in the final order, which is the result.
            name = literal(entry["label"])
            if text_inches(ax, name, rcParams["ytick.labelsize"]) > 0.3 * axes_inches(ax)[0]:
                name = textwrap.fill(name, max(8, int(len(name) * 0.6)), break_long_words=False)
            ax.annotate(
                name,
                (length - 1, ranks[i, -1]),
                textcoords="offset points",
                xytext=(9, 0),
                ha="left",
                va="center",
                color=CENTRE_INK if loud else SOFT_INK,
                fontsize=rcParams["ytick.labelsize"],
            )
    rows = [str(rank) for rank in range(1, len(series) + 1)]
    if picked is not None and keyed is None and all(entry.get("label") for entry in series):
        grey = [i for i in range(len(series)) if i not in picked]
        crossing = any(
            np.ptp(np.sign(ranks[i] - ranks[j])) > 0 for i, j in itertools.combinations(grey, 2)
        )
        starts = [literal(series[i]["label"]) for i in np.argsort(ranks[:, 0])]
        widest = max(text_inches(ax, name, rcParams["ytick.labelsize"]) for name in starts)
        if crossing and widest < 0.17 * axes_inches(ax)[0]:
            rows = [f"{name}  {row}" for name, row in zip(starts, rows, strict=True)]
    ax.set_yticks(np.arange(1, len(series) + 1), labels=rows)
    set_axis_role(ax, "y", "category")  # places in an order, not a scale
    ax.set_ylim(len(series) + 0.5, 0.5)  # rank 1 at the top
    ax.set_xlim(-0.2, length - 1 + 0.1)
    ax.set_ylabel(literal(spec.get("ylabel") or "Rank"))
    labels = labels_for({"categories": periods}, length)
    ax.set_xticks(x, labels=labels)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.grid(visible=False)
    if keyed is not None:
        draw_legend(ax, spec, series, headroom=False, outside=True)


#: The most variables a pair plot can carry at the default 7-inch width.
#: Measured, not chosen: at seven the cells are 0.85 in across, which is
#: narrower than the two tick labels each one needs, and the axis names on the
#: outer edge start overlapping their neighbours. Six renders cleanly.
MAX_SPLOM_VARIABLES = 6


def render_splom(ax, spec: dict) -> None:
    """Every pair of variables: a scatter below the diagonal, its r above.

    The figure that answers what ``corr`` cannot. A correlation matrix gives
    one number per pair, and the same 0.81 is drawn by a straight line, by two
    clusters far apart, and by a round blob with one far outlier — Anscombe's
    point, and the reason a reviewer asks to see the scatter. Choose this when
    the RELATIONSHIPS are the claim; choose ``corr`` when there are more
    variables than fit here and the ranking of correlations is the claim.

    Choose ``joint`` over this for a single pair: it spends the whole canvas
    on one relationship and gives both marginals room, where here each cell is
    a sixth of the width.

    The two halves of the grid would hold the same scatters twice, so the
    upper one prints Pearson's r of the pair instead, computed here. ``groups``
    colours the points by kind and prints r inside each kind in its colour,
    with the r of all points small and grey under them: 0.95 over all and
    about 0 within is two clusters, not a trend.

    Each series is one VARIABLE — a column of the same table — so every one
    must be the same length and every one must be named, since the names label
    the rows and the columns. The diagonal is that variable's histogram, and
    every cell in a row shares its y-scale with the rest of the row (and its
    column's x-scale), because a grid of independently scaled cells invites
    exactly the cross-cell comparison it cannot support.

    Keys: ``series`` (one per variable, each ``label`` + ``values``),
    ``groups`` (one name per observation, up to four kinds), ``bins``
    (diagonal histogram bins, default 12), ``point_size`` (default 12).
    """
    # The naming check runs BEFORE ``series_of``, which is the only reason it
    # is not simply left to the shared one: that message explains itself in
    # terms of a legend, and this type draws none. A right complaint with the
    # wrong reason sends the agent to look at the wrong thing.
    raw = spec.get("series") or []
    unnamed = [
        i
        for i, entry in enumerate(raw)
        if isinstance(entry, dict) and not str(entry.get("label", "")).strip()
    ]
    if unnamed and len(raw) >= 2:
        raise SpecError(
            f"series {unnamed} have no 'label'. Every variable's name labels a "
            "row AND a column here, so an unnamed one leaves a strip of the "
            "grid that cannot be read at all."
        )
    series = series_of(spec)
    if len(series) < 2:
        raise SpecError(
            "a pair plot needs at least two variables — with one there are no "
            "pairs, and the figure is a 'hist'"
        )
    if len(series) > MAX_SPLOM_VARIABLES:
        raise SpecError(
            f"{len(series)} variables is past what a pair plot can show "
            f"(max {MAX_SPLOM_VARIABLES}): each cell would be narrower than "
            "its own tick labels. Use 'corr' for the correlations across all "
            "of them, and a pair plot for the handful worth looking at."
        )

    names = [literal(entry["label"]) for entry in series]
    first = numbers(series[0].get("values"), "series[0].values")
    columns = [first] + [
        numbers(entry.get("values"), f"series[{i}].values", expect=first.size)
        for i, entry in enumerate(series[1:], start=1)
    ]
    bins = int(number_option(spec, "bins", 12, minimum=2, integer=True))
    size = number_option(spec, "point_size", 12.0, minimum=0.1)

    n = len(columns)
    groups = spec.get("groups")
    kinds: list[str] = []
    if groups is not None:
        if not isinstance(groups, list) or len(groups) != first.size:
            raise SpecError(
                f"'groups' needs one name per observation: {first.size} observations, got "
                f"{len(groups) if isinstance(groups, list) else type_name(groups)}"
            )
        kinds = list(dict.fromkeys(str(g) for g in groups))
        if len(kinds) > MAX_SPLOM_GROUPS:
            raise SpecError(
                f"'groups' holds {len(kinds)} kinds (max {MAX_SPLOM_GROUPS}): in cells this "
                "small more colours cannot be told apart. Merge the rare ones into 'Other'."
            )
    masks = [np.asarray([str(g) == kind for g in groups or []]) for kind in kinds] or [
        np.ones(first.size, dtype=bool)
    ]

    ax.set_axis_off()
    step = 1.0 / n
    side = step * 0.9
    # Row 0 at the TOP, which is how a matrix is read.
    cells = [
        [ax.inset_axes([c * step, 1.0 - (r + 1) * step, side, side]) for c in range(n)]
        for r in range(n)
    ]
    # X is shared down each column, including the diagonal: a histogram of
    # variable c has variable c on its x-axis like every scatter below it.
    #
    # Y is shared along each row EXCEPT the diagonal: a diagonal cell's y is a
    # COUNT and its row's y is the variable, so sharing them stretched every
    # scatter in the row to the histogram's tallest bar.
    for row in range(n):
        for col in range(row + 1):
            cell = cells[row][col]
            if row > col:
                cell.sharex(cells[col][col])
            if 0 < col < row:
                cell.sharey(cells[row][0])
    tick_pt = max(7.0, small_pt() - 1.0)
    if axes_inches(ax)[0] / n < 1.1:
        # The unit goes under the name when a cell is narrower than both.
        names = [name.replace(" (", "\n(") for name in names]
    for row in range(n):
        for col in range(n):
            cell = cells[row][col]
            cell.grid(visible=False)
            if row < col:
                _print_r(cell, columns[col], columns[row], masks if len(kinds) > 1 else [])
                continue
            if row == col:
                edges = np.histogram_bin_edges(columns[col], bins=bins)
                cell.hist(
                    [columns[col][mask] for mask in masks],
                    bins=edges,
                    stacked=True,
                    color=[tint(PALETTE[k], 0.5) for k in range(len(masks))],
                    edgecolor="white",
                    linewidth=0.3,
                )
                # No count axis: those tick values belong to a different
                # quantity from everything else in the row.
                cell.set_yticks([])
                cell.spines["left"].set_visible(False)
            else:
                for k, mask in enumerate(masks):
                    cell.scatter(
                        columns[col][mask],
                        columns[row][mask],
                        s=size,
                        color=to_rgba(PALETTE[k], 0.6),
                        marker=("o", "^", "s", "D")[k],
                        edgecolors="none",
                    )
                cell.yaxis.set_major_locator(MaxNLocator(3, prune="both"))
            cell.xaxis.set_major_locator(MaxNLocator(3, prune="both"))
            # ``tick_params`` rather than ``set_xticklabels([])``: blanking
            # the labels of an axes that SHARES an axis blanks them for the
            # whole group.
            cell.tick_params(
                labelsize=tick_pt,
                length=2,
                labelbottom=(row == n - 1),
                labelleft=(col == 0 and row > 0),
            )
    for k in range(n):
        cells[n - 1][k].set_xlabel(names[k], fontsize=small_pt())
        # A row's name stands left of its first cell; ``align`` keeps the
        # names in one line though only some cells carry numbers beside them.
        cells[k][0].set_ylabel(names[k], fontsize=small_pt())
        cells[k][0].yaxis.set_label_coords(-0.42 if axes_inches(ax)[0] / n > 1.1 else -0.55, 0.5)
    if kinds:
        for k, kind in enumerate(kinds):
            ax.scatter(
                [], [], s=26, color=PALETTE[k], marker=("o", "^", "s", "D")[k], label=literal(kind)
            )
        if content_places(ax.figure) == 1:
            # In a strip of its own: a drawn title stands where the row would.
            handles, words = ax.get_legend_handles_labels()
            place_legend(
                ax.figure, handles, words, loc="outside upper center", ncols=min(len(kinds), 4)
            )
        else:
            # Below the names of the columns: above the cells is the heading.
            drop = 4.2 * small_pt() * 1.25 / 72 / axes_inches(ax)[1]
            place_legend(
                ax,
                loc="upper center",
                bbox_to_anchor=(0.5, -drop),
                ncols=len(kinds),
                borderaxespad=0.0,
            )


#: Kinds of point a pair plot's small cells can keep apart.
MAX_SPLOM_GROUPS = 4


def _pearson(x: np.ndarray, y: np.ndarray) -> float | None:
    """r of a pair, or None where a variable never changes or two points fix the line."""
    if x.size < 3 or float(np.ptp(x)) == 0.0 or float(np.ptp(y)) == 0.0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def _print_r(cell, x: np.ndarray, y: np.ndarray, masks: list[np.ndarray]) -> None:
    """Pearson's r of a pair: inside each group in its colour, over all in grey.

    Without groups one number, larger and darker the stronger it is.
    """
    cell.set_xticks([])
    cell.set_yticks([])
    for spine in cell.spines.values():
        spine.set_visible(False)
    base = float(rcParams["font.size"])
    overall = _pearson(x, y)
    if not masks:
        strength = abs(overall or 0.0)
        cell.text(
            0.5,
            0.5,
            "no r" if overall is None else f"r = {number(overall, '.2f')}",
            transform=cell.transAxes,
            ha="center",
            va="center",
            fontsize=max(7.0, base * (0.72 + 0.35 * strength)),
            color=CENTRE_INK if strength >= 0.5 else "#666666",
        )
        return
    lines = []
    for k, mask in enumerate(masks):
        r = _pearson(x[mask], y[mask])
        words = "no r" if r is None else f"r = {number(r, '.2f')}"
        lines.append((words, readable_ink(PALETTE[k]), max(7.0, 0.95 * base)))
    words = "no r" if overall is None else number(overall, ".2f")
    lines.append((f"all: {words}", "#666666", max(7.0, 0.7 * base)))
    tall = cell.figure.get_figheight() * cell.get_position().height or 1.0
    # One line of type, as a share of the cell, but never past its edges.
    step = min(0.95 / len(lines), 1.4 * lines[0][2] / 72 / max(tall, 0.3))
    for row, (words, ink, pt) in enumerate(lines):
        cell.text(
            0.5,
            0.5 + step * ((len(lines) - 1) / 2 - row),
            words,
            transform=cell.transAxes,
            ha="center",
            va="center",
            fontsize=pt,
            color=ink,
        )


def render_fan(ax, spec: dict) -> None:
    """A median with nested quantile bands around it.

    For an uncertainty that is not symmetric. ``line`` takes one ± band, which
    is the right figure when the spread is a standard deviation of something
    unbounded — and the wrong one for a bounded or skewed quantity, where it
    implies values the measure cannot take: a ±2 std band on an accuracy of
    97% reaches past 100, and a reader has no way to know the figure invented
    that. Quantiles are read off the sample, so every edge of every band is a
    value that was actually observed.

    Choose ``line`` when one symmetric band says everything; choose this when
    the SHAPE of the spread is part of the claim, or when the intervals are
    nested (50/80/95) and their relative width is the point.

    The bands are checked for nesting. A wider level whose interval does not
    contain the narrower one cannot come from one sample, so it is refused
    rather than drawn — overlapping fills would still look like a fan, and
    nothing downstream reads the numbers back.

    Keys: ``series`` with ``x``, ``values`` (the median) and ``bands`` — a
    list of ``{"level": 80, "lower": [...], "upper": [...]}`` — plus the usual
    ``label``. ``logy`` puts the value axis on a log scale.
    """
    series = series_of(spec)
    if len(series) != 1:
        raise SpecError(
            f"a fan chart draws ONE quantity's spread, got {len(series)} series. "
            "Nested bands from two of them overlap into a single wash that "
            "belongs to neither — use a 'panel' of two fans, or 'line' with a "
            "band each."
        )
    entry = series[0]
    x = numbers(entry.get("x"), "series[0].x")
    median = numbers(entry.get("values"), "series[0].values", expect=x.size)

    raw = entry.get("bands")
    if not isinstance(raw, list) or not raw:
        raise SpecError(
            'series[0].bands must be a non-empty list of {"level": 80, '
            '"lower": [...], "upper": [...]} — without one this is a \'line\'.'
        )
    bands = []
    for i, band in enumerate(raw):
        if not isinstance(band, dict):
            raise SpecError(f"series[0].bands[{i}] must be an object, got {type_name(band)}")
        level = number_option(band, "level", 0.0, minimum=0.0)
        if not 0 < level < 100:
            raise SpecError(
                f"series[0].bands[{i}].level is {level:g}; a quantile band covers "
                "between 0 and 100 per cent of the sample."
            )
        lower = numbers(band.get("lower"), f"series[0].bands[{i}].lower", expect=x.size)
        upper = numbers(band.get("upper"), f"series[0].bands[{i}].upper", expect=x.size)
        crossed = int(np.sum(lower > upper))
        if crossed:
            raise SpecError(
                f"series[0].bands[{i}] has lower above upper at {crossed} of "
                f"{x.size} points, so the band is inside out."
            )
        outside = int(np.sum((median < lower) | (median > upper)))
        if outside:
            raise SpecError(
                f"series[0].bands[{i}] does not contain the median at {outside} of "
                f"{x.size} points. Every quantile interval straddles the median by "
                "construction, so one that does not is not from this sample."
            )
        bands.append((level, lower, upper))

    levels = [level for level, _, _ in bands]
    if len(set(levels)) != len(levels):
        raise SpecError(f"series[0].bands repeats a level: {sorted(levels)}")
    bands.sort(key=lambda b: b[0])
    for (inner_level, inner_lo, inner_hi), (outer_level, outer_lo, outer_hi) in itertools.pairwise(
        bands
    ):
        breaks = int(np.sum((outer_lo > inner_lo) | (outer_hi < inner_hi)))
        if breaks:
            raise SpecError(
                f"the {outer_level:g}% band is narrower than the {inner_level:g}% band at "
                f"{breaks} of {x.size} points. A wider quantile interval contains the "
                "narrower one at every point, so these did not come from one sample."
            )

    # Widest first, so the narrower bands land on top and are darker. Opaque
    # mixes with white, not alpha: laid over each other, see-through bands come
    # out darker than their own legend swatches.
    swatches = []
    for place, (level, lower, upper) in enumerate(reversed(bands)):
        share = 0.18 + 0.42 * place / max(len(bands) - 1, 1)
        swatches.append(
            ax.fill_between(
                x,
                lower,
                upper,
                facecolor=tint(PALETTE[0], share),
                linewidth=0,
                label=f"{level:g}%",
                zorder=2,
            )
        )
    (line,) = ax.plot(
        x,
        median,
        color=CENTRE_INK,
        linewidth=1.8,
        label=literal(entry.get("label") or "Median"),
        zorder=4,
    )
    if flag(spec, "logy"):
        require_positive(median, "series[0].values", "y")
        ax.set_yscale("log")
    ax.margins(x=0.0)
    ax.grid(axis="y", visible=True)
    # From the middle outwards, the order the figure is read in.
    handles = [line, *reversed(swatches)]
    words = [h.get_label() for h in handles]
    place = legend_place(spec)
    if place is None and content_places(ax.figure) == 1 and ax.figure.get_figwidth() < 4.5:
        # One column wide, the bands leave no free corner the size of a legend.
        place_legend(ax.figure, handles, words, loc="outside lower center", ncols=2)
    elif content_places(ax.figure) > 1:
        # Small enough for the free corner beside the bands of a panel's cell.
        place_legend(ax, handles, words, loc=place or "best", fontsize=small_pt(), handlelength=1.2)
    else:
        place_legend(ax, handles, words, loc=place or "best")


#: The most rows of text a sequence heat figure can carry. Measured at the
#: default 7-inch width: past twelve the cells are under 9 pt of height and
#: the token text inside them stops clearing the legibility gate.
MAX_SEQHEAT_ROWS = 12

#: Characters per row when the spec does not say. At the default width this
#: puts each character near 7 pt, which is the floor for text a reader is
#: expected to actually read rather than glance at.
DEFAULT_SEQHEAT_WRAP = 64


def _seqheat_wrap(spec: dict) -> int:
    """The default characters per row: fewer on a figure one column wide."""
    try:
        share = float(spec.get("width_in") or PAPER_TEXT_WIDTH_IN) / PAPER_TEXT_WIDTH_IN
    except (TypeError, ValueError):
        share = 1.0
    return max(8, round(DEFAULT_SEQHEAT_WRAP * min(share, 1.0)))


#: The characters the cell of the model's next word has at least: its second
#: line reads "next word".
_NEXT_WORD_CHARS = 8


def _next_word_width(spec: dict) -> int:
    """Characters the cell of ``next_token`` takes with its gap, 0 without one."""
    word = spec.get("next_token")
    return max(len(f"→ {word.strip()}") + 2, _NEXT_WORD_CHARS) + 1 if isinstance(word, str) else 0


def seqheat_rows(spec: dict) -> int:
    """How many rows of text ``seqheat`` will wrap to.

    Shared with ``_default_aspect`` rather than re-derived there: the canvas
    height is decided BEFORE the renderer runs, and a canvas sized from an
    estimate of the row count is a canvas that is wrong by a whole row of
    text whenever the estimate rounds the other way.
    """
    tokens = spec.get("tokens")
    if not isinstance(tokens, list) or not tokens:
        return 1
    try:
        wrap = int(spec.get("wrap") or _seqheat_wrap(spec))
    except (TypeError, ValueError):
        wrap = _seqheat_wrap(spec)
    wrap = max(wrap, 8)
    rows, used = 1, 0
    for token in tokens:
        width = max(len(token) if isinstance(token, str) else 1, 1)
        if used and used + width > wrap:
            rows += 1
            used = 0
        used += width
    return rows + (used + _next_word_width(spec) > wrap)


def render_seqheat(ax, spec: dict) -> None:
    """A per-token quantity drawn on the tokens themselves.

    The figure for anything measured PER TOKEN — attention mass, per-token
    loss, a saliency score, the log-prob the model gave each piece. Choose
    over ``heatmap``, which would put token indices on an axis and leave the
    reader reconstructing the sentence from a legend; choose over a ``bar``
    per token, which keeps the numbers precise and loses the reading order
    the moment the sequence is longer than one screen. The point of this
    figure is that the value and the word it belongs to are in the same
    place.

    Tokens are laid out in monospace and each cell is as wide as its token is
    long, so a cell's width is exactly its token's width and the text cannot
    overflow the colour it belongs to. That is also why the wrap is measured
    in CHARACTERS rather than tokens: rows of equal token count are rows of
    wildly unequal length.

    ``diverging`` is for a signed quantity — a logit difference, an
    attribution that can help or hurt — where zero is the meaningful middle.
    On data that never crosses zero it is refused, the same as everywhere
    else in the catalogue.

    Say what the colours do: ``low_label`` and ``high_label`` name the two ends
    of the scale ("speaks against Rome", "speaks for Rome"), and ``next_token``
    is the word the model says next, as an outlined cell after the text.

    Keys: ``tokens`` (the strings, in order), ``values`` (one number per
    token), ``next_token``, ``top_values`` (how many of the strongest tokens
    carry their number, default 0), ``low_label``, ``high_label``, ``wrap``
    (characters per row, default 64 across a page), ``cbar_label``, ``cmap``,
    ``diverging``, ``vmin`` / ``vmax``, ``fmt`` (of the numbers).
    """
    import matplotlib.patches as mpatches
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize

    tokens = spec.get("tokens")
    if not isinstance(tokens, list) or not tokens:
        raise SpecError(
            "'tokens' must be a non-empty list of strings — the sequence this "
            'figure draws its values ON. Example: ["The", " capital", " of"].'
        )
    for i, token in enumerate(tokens):
        if not isinstance(token, str):
            raise SpecError(f"tokens[{i}] is {token!r}; every token must be a string")
    values = numbers(spec.get("values"), "'values'", expect=len(tokens))

    lone = content_places(ax.figure) == 1
    # A panel's cell is narrower than the page its spec knows nothing about.
    usual = _seqheat_wrap(
        spec if lone else {"width_in": axes_inches(ax)[0] * PAPER_TEXT_WIDTH_IN / 6.0}
    )
    # A card's words are larger, so fewer of them stand on a row.
    on_card = card_pt(ax, 7.5) > 7.5
    usual = max(8, int(usual * 7.5 / card_pt(ax, 7.5)))
    wrap = int(number_option(spec, "wrap", usual, minimum=8, integer=True))
    widest = max(max(len(token), 1) for token in tokens)
    if widest > wrap:
        raise SpecError(
            f"a token is {widest} characters and 'wrap' is {wrap}, so it cannot fit "
            "on a row at all. Raise 'wrap', or split the token."
        )

    # Greedy wrap on CHARACTER width. A token is never broken across rows:
    # half a token carrying half a colour is not a reading of anything.
    rows: list[list[int]] = [[]]
    used = 0
    for i, token in enumerate(tokens):
        width = max(len(token), 1)
        if used and used + width > wrap:
            rows.append([])
            used = 0
        rows[-1].append(i)
        used += width
    said = spec.get("next_token")
    if said is not None and (not isinstance(said, str) or not said.strip()):
        raise SpecError(f"'next_token' must be the word the model says next, got {said!r}")
    said_width = _next_word_width(spec)
    if said_width > wrap:
        raise SpecError(
            f"'next_token' needs {said_width} characters and 'wrap' is {wrap}, so it cannot fit "
            "on a row. Raise 'wrap', or give only its first word."
        )
    if used + said_width > wrap:
        rows.append([])
        used = 0
    assert on_card or not lone or len(rows) == seqheat_rows(spec), (
        "the canvas was sized for a different wrap"
    )
    if len(rows) > MAX_SEQHEAT_ROWS:
        raise SpecError(
            f"{len(tokens)} tokens wrap to {len(rows)} rows (max {MAX_SEQHEAT_ROWS}); "
            "the text would be drawn below the size a reader can follow. Show the "
            "passage that carries the finding rather than the whole sequence."
        )

    diverging = flag(spec, "diverging")
    if diverging and (values.min() >= 0 or values.max() <= 0):
        raise SpecError(
            f"'diverging' centres the colour map on zero, but the values run "
            f"{values.min():g}..{values.max():g} and never cross it — half the "
            "range would go unused and every token would land in one arm."
        )
    span = max(abs(values.min()), abs(values.max())) or 1.0
    low = number_option(spec, "vmin", -span if diverging else float(values.min()))
    high = number_option(spec, "vmax", span if diverging else float(values.max()))
    if low >= high:
        if "vmin" in spec or "vmax" in spec:
            raise SpecError(
                f"'vmin' is {low:g} and 'vmax' is {high:g}; the low must be below the high"
            )
        # Derived from data that is entirely one value — a single token, or a
        # sequence where every score came out the same. That is a real figure
        # (every cell one colour, and the colourbar says which), so widen the
        # range rather than refusing something the spec did nothing wrong to
        # produce.
        pad = abs(low) * 0.5 or 0.5
        low, high = low - pad, high + pad
    norm = Normalize(vmin=low, vmax=high)
    cmap = colour_map(spec, DIVERGING_CMAP) if diverging else light_to_dark(spec)
    mappable = ScalarMappable(norm=norm, cmap=cmap)

    fmt = number_format(spec, "fmt", ".2f")
    top = int(number_option(spec, "top_values", 0, minimum=0, integer=True))
    per_char = (ax.figure.get_figwidth() - 0.1 if lone else axes_inches(ax)[0]) / wrap
    fits = [
        i
        for i in np.argsort(-np.abs(values), kind="stable")[:top]
        if text_inches(ax, number(values[i], fmt), 7.0) < max(len(tokens[i]), 1) * per_char - 0.04
    ]
    # With a second line in some cells every word moves up, so that a row of
    # text still stands on one line.
    word_at = 0.29 if top or said else 0.41
    for row_index, row in enumerate(rows):
        x = 0.0
        top = -row_index
        for i in row:
            width = max(len(tokens[i]), 1)
            colour = mappable.to_rgba(values[i])
            ax.add_patch(
                mpatches.Rectangle(
                    (x, top - 0.82), width, 0.82, facecolor=colour, edgecolor="white", linewidth=1.4
                )
            )
            ink = ink_on(colour)
            ax.text(
                x + width / 2.0,
                top - word_at,
                # The space a token starts with is part of its width, not of its
                # word: drawn, it pushed every word off the middle of its cell.
                literal(tokens[i].strip() or tokens[i]),
                ha="center",
                va="center",
                fontsize=7.5,
                family="monospace",
                color=ink,
            )
            if i in fits:
                ax.text(
                    x + width / 2.0,
                    top - 0.6,
                    number(values[i], fmt),
                    ha="center",
                    va="center",
                    fontsize=7.0,
                    color=ink,
                )
            x += width
    if said:
        _next_word_cell(ax, said.strip(), used + 1, 1 - len(rows), said_width - 1, word_at)

    ax.set_xlim(0, wrap)
    ax.set_ylim(-len(rows), 0.18)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(visible=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    # Horizontal, under the text. This figure is wide and short by
    # construction — its height is a few lines of type — and a vertical bar
    # puts its label along that short edge: at two rows the canvas is 1.54 in
    # tall and "Attribution to ' Rome'" needs about 2.2, so the legibility
    # gate refused the figure outright. Along the bottom the label has the
    # full width, which is the one dimension this type always has.
    # Named ends need the width of their words.
    named = any(spec.get(key) for key in ("low_label", "high_label"))
    shrink = 0.55
    if named:
        shrink = 0.7 if lone and ax.figure.get_figwidth() > 4.5 else 0.98
    cbar = ax.figure.colorbar(
        mappable, ax=ax, orientation="horizontal", fraction=0.1, pad=0.05, aspect=38, shrink=shrink
    )
    cbar.outline.set_visible(False)
    cbar.ax.tick_params(length=2.5, labelsize=small_pt())
    ends = [literal(spec.get(key) or "") for key in ("low_label", "high_label")]
    name = literal(spec.get("cbar_label") or "")
    if any(ends):
        width = ax.figure.get_figwidth() - 0.2 if lone else 0.85 * axes_inches(ax)[0]
        _name_the_ends(cbar, ends, name, (low, high), bar_in=shrink * width)
    elif name:
        cbar.set_label(name)


def _name_the_ends(
    cbar, ends: list[str], name: str, limits: tuple[float, float], *, bar_in: float
) -> None:
    """Say under a colour bar what its two ends do, with the scale's name between.

    A signed number means nothing until its two directions have a name.
    """
    low, high = limits
    pt = small_pt()
    middle = [(0.0, "0")] if low < 0 < high else []
    ticks = [(low, number(low, ".2g")), *middle, (high, number(high, ".2g"))]
    cbar.set_ticks([at for at, _ in ticks], labels=[word for _, word in ticks])
    numbers_under = cbar.ax.get_xticklabels()
    numbers_under[0].set_ha("left")
    numbers_under[-1].set_ha("right")
    for x, word, ha in ((0.0, ends[0], "left"), (1.0, ends[1], "right")):
        cbar.ax.annotate(
            word,
            (x, 0.0),
            xycoords="axes fraction",
            textcoords="offset points",
            # Under the tick, its number and the space between them.
            xytext=(0, -(8.0 + 1.1 * pt)),
            ha=ha,
            va="top",
            fontsize=pt,
        )
    if name:
        used = sum(text_inches(cbar.ax, word, pt) for word in (*ends, name))
        # In the row of the two ends, or under it where that row is full.
        pad = 3.2 if used + 0.3 < bar_in else 3.2 + 1.25 * pt
        cbar.set_label(name, fontsize=pt, labelpad=pad, color=SOFT_INK)


def _next_word_cell(ax, word: str, x: float, top: float, width: float, word_at: float) -> None:
    """The word the model says next: an outlined cell after the text it read."""
    import matplotlib.patches as mpatches

    ax.add_patch(
        mpatches.Rectangle(
            (x, top - 0.82), width, 0.82, facecolor="white", edgecolor=CENTRE_INK, linewidth=1.0
        )
    )
    for text, at, style in (
        (f"→ {literal(word)}", word_at, {"fontsize": 7.5, "family": "monospace"}),
        ("next word", 0.6, {"fontsize": 7.0, "color": SOFT_INK}),
    ):
        ax.text(x + width / 2.0, top - at, text, ha="center", va="center", **style)


DEFAULT_ASPECTS.update(
    {
        "volcano": "4:3",
        "joint": "6:5",
        "beeswarm": upright_columns,
        # A row a rank: eight items need twice the height of four.
        "bump": lambda spec, width: (
            f"{width:g}:{max(2.0, 0.42 * len(spec.get('series') or []) + 0.8):.2f}"
        ),
    }
)

MORE_RENDERERS = {
    "beeswarm": render_beeswarm,
    "volcano": render_volcano,
    "joint": render_joint,
    "bump": render_bump,
    "splom": render_splom,
    "fan": render_fan,
    "seqheat": render_seqheat,
}
