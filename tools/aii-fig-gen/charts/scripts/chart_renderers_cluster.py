"""Structure figures: what groups with what, and what connects to what.

The two gaps the catalogue documented and did not cover. Both are ordinary
DATA figures — the clustering is computed from the numbers and the graph is
drawn from an edge list — so both belong here rather than with an image model,
which would invent a tree that does not match the distances it claims to show.

* ``dendrogram`` — hierarchical clustering of observations. The linkage is
  computed here from the raw matrix, so the tree cannot disagree with the
  data, and the merge heights are the real cophenetic distances rather than
  a drawing.
* ``clustermap`` — the same clustering applied to a heatmap, with rows and
  columns reordered into their clusters and the trees drawn beside them.
  This is the figure a plain ``heatmap`` cannot be: block structure that is
  obvious once reordered is invisible in input order.
* ``network`` — a node-link diagram of a graph whose edges are data
  (citations, co-occurrence, message passing). Laid out by a deterministic
  force simulation seeded from a fixed circle, so the same edges always give
  the same picture — an image model gives a different graph every call, and a
  random seed gives a different one every run.

``scipy`` carries the linkage. It is not listed in ``aii_pipeline``'s
dependencies directly, but ``scikit-learn`` is, and scipy is a hard
requirement of scikit-learn — so it is present wherever this skill runs. The
import is still guarded, because a missing dependency should be a sentence
rather than a traceback.
"""

from __future__ import annotations

import itertools
import math

import matplotlib
import numpy as np
from chart_common import (
    DEFAULT_ASPECTS,
    SpecError,
    cell_font_pt,
    colour_map,
    flag,
    ink_for,
    number_format,
    number_option,
    numbers,
    readable_ink,
    reject_pointless_diverging,
    require_annotations_fit,
    require_colour_limits_cover,
    type_name,
)
from chart_labels import (
    INK,
    SOFT_INK,
    axes_size_in,
    category_axis,
    error_note,
    numeric_axis,
    padded_limits,
    spread,
    text_width_in,
    value_pt,
    wrapped,
)
from chart_renderers_eval import along, box_points, in_inches, say
from chart_style import (
    DIVERGING_CMAP,
    PALETTE,
    SEQUENTIAL_CMAP,
    literal,
    number,
    place_legend,
    place_point_label,
)
from matplotlib import patheffects
from matplotlib.legend_handler import HandlerTuple
from matplotlib.lines import Line2D

# Past this the leaves are thinner than their own labels, and a tree nobody
# can read the leaves of says nothing a summary table would not say better.
_MAX_LEAVES = 60

# Past this a force layout is a hairball: every node touches every other and
# the reader cannot follow a single edge. Measured on the drawn figure — at
# 40 nodes the labels alone cover a third of the canvas.
_MAX_NODES = 40

_LINKAGE_METHODS = (
    "average",
    "ward",
    "complete",
    "single",
    "centroid",
    "median",
    "weighted",
)


def _import_scipy_hierarchy():
    """The real collaborator: scipy's clustering module. Its own function so a
    test can inject a fake that raises ``ImportError`` without reaching for
    scipy itself or patching ``builtins.__import__``."""
    from scipy.cluster import hierarchy

    return hierarchy


def _hierarchy(*, import_hierarchy=_import_scipy_hierarchy):
    """scipy's clustering module, or a message saying it is missing."""
    try:
        hierarchy = import_hierarchy()
    except ImportError as exc:  # pragma: no cover - present wherever sklearn is
        raise SpecError(
            "hierarchical clustering needs scipy, which is not importable here "
            f"({exc}). It ships with scikit-learn, which this pipeline depends "
            "on — install it, or use 'heatmap', which needs no clustering."
        ) from exc
    return hierarchy


def _matrix_of(spec: dict, key: str = "matrix") -> np.ndarray:
    """The observations, as a rectangular float array, or a message."""
    raw = spec.get(key)
    if not isinstance(raw, list) or not raw or not all(isinstance(row, list) for row in raw):
        raise SpecError(f"'{key}' must be a non-empty list of equal-length rows of numbers")
    widths = {len(row) for row in raw}
    if len(widths) != 1:
        raise SpecError(
            f"'{key}' rows have differing lengths {sorted(widths)}. A ragged matrix "
            "cannot be clustered — every observation needs the same features."
        )
    if next(iter(widths)) == 0:
        raise SpecError(f"'{key}' rows are empty, so there is nothing to cluster on")
    return np.vstack([numbers(row, f"{key}[{r}]") for r, row in enumerate(raw)])


def _method_of(spec: dict) -> str:
    method = str(spec.get("method") or "average")
    if method not in _LINKAGE_METHODS:
        raise SpecError(
            f"'method' is {method!r}; the linkages available are "
            f"{', '.join(_LINKAGE_METHODS)}. 'average' is the safe default and "
            "'ward' the usual choice when the features are on one scale."
        )
    return method


def _names_for(spec: dict, key: str, count: int, what: str) -> list[str]:
    raw = spec.get(key)
    if not raw:
        return [str(i + 1) for i in range(count)]
    if not isinstance(raw, list):
        raise SpecError(f"'{key}' must be a list, got {type_name(raw)}")
    if len(raw) != count:
        raise SpecError(
            f"'{key}' has {len(raw)} entries but there are {count} {what}. "
            "A name attached to the wrong row is worse than no name at all, so "
            "this is refused rather than padded."
        )
    return [literal(name) for name in raw]


def _linkage(matrix: np.ndarray, method: str, what: str):
    if matrix.shape[0] < 2:
        raise SpecError(
            f"clustering needs at least two {what}, got {matrix.shape[0]}. "
            "One observation has nothing to be close to."
        )
    if matrix.shape[0] > _MAX_LEAVES:
        raise SpecError(
            f"{matrix.shape[0]} {what} is past what a readable tree carries "
            f"(max {_MAX_LEAVES}) — the leaves come out thinner than their own "
            "labels. Aggregate first, or show the matrix as a 'heatmap'."
        )
    hierarchy = _hierarchy()
    # ``ward``/``centroid``/``median`` are only defined on Euclidean distances,
    # which is exactly what ``linkage`` computes from a raw observation matrix.
    return hierarchy.linkage(matrix, method=method)


#: Branches of a tree: thin and grey, because the heights carry the message.
_BRANCH = "#7A7A7A"


def _cut_for(linkage: np.ndarray, spec: dict, what: str) -> tuple[int, float] | None:
    """``clusters`` as (how many, the height to cut at), or ``None`` without the key."""
    asked = number_option(spec, "clusters", math.nan, integer=True)
    if math.isnan(asked):
        return None
    count = int(asked)
    leaves = linkage.shape[0] + 1
    if not 2 <= count <= min(6, leaves - 1):
        raise SpecError(
            f"'clusters' is {count}; {leaves} {what} can be cut into 2 to {min(6, leaves - 1)} "
            "groups with a colour each. Leave it out to draw the tree without groups."
        )
    heights = np.sort(linkage[:, 2])
    below, above = float(heights[-count]), float(heights[-count + 1])
    if not above > below:
        raise SpecError(
            f"'clusters' is {count}, but the merges around that cut happen at the same "
            f"distance ({above:g}), so no height leaves exactly {count} groups. Try one more "
            "or one fewer."
        )
    return count, (below + above) / 2.0


def _thin_branches(ax) -> None:
    for branches in ax.collections:
        branches.set_linewidth(1.1)


def _mark_cut(ax, at: float, words: str, *, upright: bool) -> None:
    """The dashed line at the cut, with what it is written at its end, outside the tree."""
    style = {"color": "#777777", "linestyle": "--", "linewidth": 0.9, "zorder": 0}
    if upright:
        # A strip of its own over the first leaf, inside the plot: over it is the place
        # of a title.
        foot, head = ax.get_ylim()
        strip = min(0.3, 1.5 * value_pt() / 72.0 / axes_size_in(ax)[1])
        ax.set_ylim(foot, head + (head - foot) * strip / (1.0 - strip))
        ax.plot([at, at], [foot, head], **style)
    else:
        ax.axhline(at, **style)
    ax.annotate(
        words if upright else words.replace(": ", ":\n"),
        (at, 1.0) if upright else (1.0, at),
        xycoords=("data", "axes fraction") if upright else ("axes fraction", "data"),
        xytext=(0.0, 0.0) if upright else (4.0, 0.0),
        textcoords="offset points",
        ha="center" if upright else "left",
        va="top" if upright else "center",
        fontsize=value_pt(),
        color=SOFT_INK,
        annotation_clip=False,
    )


def render_dendrogram(ax, spec: dict) -> None:
    """Hierarchical clustering of the rows, drawn as a tree with merge heights.

    For "which of these group together, and how strongly" — models by their
    per-task profile, prompts by their error pattern, datasets by their
    statistics. The linkage is computed from ``matrix`` here rather than
    accepted pre-computed, so the branch heights ARE the distances at which
    the clusters merged and cannot drift from the data beside them.

    Choose over ``corr``, which shows every pairwise relationship and no
    grouping, and over ``clustermap`` when the tree is the finding and the
    values behind it are not. Choose ``clustermap`` when the reader needs both.

    Keys: ``matrix`` (rows are observations, columns their features),
    ``labels`` (one per row), ``method`` (linkage, default "average"),
    ``orientation`` ("top" or "left", default "left" so long names have room),
    ``clusters`` (cut the tree into this many groups: each gets a colour, for
    its branches and its names, and the cut is a dashed line that says so), or
    ``color_threshold`` (the same from a distance instead of a number of
    groups). Without either nothing is coloured, so the tree makes no claim
    about groups that the caption has not made.
    """
    matrix = _matrix_of(spec)
    labels = _names_for(spec, "labels", matrix.shape[0], "rows")
    linkage = _linkage(matrix, _method_of(spec), "rows")
    orientation = str(spec.get("orientation") or "left")
    if orientation not in ("top", "left"):
        raise SpecError(
            f"'orientation' is {orientation!r}; a dendrogram here is drawn 'left' "
            "(leaves down the y-axis, where a long name has the figure's width) "
            "or 'top' (leaves along the x-axis)."
        )
    # No type check on what comes back: `number_option` is the shared gate for
    # this key — GATED_KEYS pins it, and a source scan stops any renderer
    # reading it directly — so it has already refused a string, a bool, a list
    # and an object by the time it returns, each with a better message than the
    # duplicate here managed ("... Leave it out for 0.0."). Whatever reaches
    # this line is a number or None, and the local check could not fire.
    threshold = number_option(spec, "color_threshold", 0.0) or None
    cut = _cut_for(linkage, spec, "rows")
    if cut is not None:
        if threshold is not None:
            raise SpecError(
                "'clusters' and 'color_threshold' both say where to cut the tree. Keep one: "
                "the number of groups, or the distance."
            )
        threshold = cut[1]

    hierarchy = _hierarchy()
    # A fixed palette rather than scipy's default, so a dendrogram matches
    # every other figure in the paper and stays colourblind-safe.
    hierarchy.set_link_color_palette(list(PALETTE[:6]))
    drawn = hierarchy.dendrogram(
        linkage,
        ax=ax,
        labels=labels,
        orientation=orientation,
        color_threshold=float(threshold) if threshold is not None else 0.0,
        above_threshold_color=_BRANCH,
        leaf_font_size=max(7.0, matplotlib.rcParams["ytick.labelsize"]),
    )
    hierarchy.set_link_color_palette(None)
    _thin_branches(ax)
    if orientation == "left":
        numeric_axis(ax, "x")
        category_axis(ax, "y")
        # Read from the top, so the first group, the blue one, stands there.
        ax.invert_yaxis()
    else:
        category_axis(ax, "x")
        numeric_axis(ax, "y")
    if threshold is not None:
        names = ax.get_yticklabels() if orientation == "left" else ax.get_xticklabels()
        for name, colour in zip(names, drawn["leaves_color_list"], strict=False):
            if colour != _BRANCH:
                name.set_color(readable_ink(colour))
    groups = int(np.count_nonzero(linkage[:, 2] > threshold)) + 1 if threshold is not None else 1
    if threshold is not None and 1 < groups <= linkage.shape[0]:
        _mark_cut(ax, threshold, f"cut here: {groups} groups", upright=orientation == "left")
    ax.grid(visible=False)
    if orientation == "left":
        ax.set_xlabel(literal(spec.get("xlabel") or "Merge distance"))
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    else:
        ax.set_ylabel(literal(spec.get("ylabel") or "Merge distance"))
        ax.spines["bottom"].set_visible(False)
        ax.tick_params(axis="x", length=0)


def render_clustermap(ax, spec: dict) -> None:
    """A heatmap whose rows and columns are reordered into their clusters.

    Block structure that is obvious once reordered is invisible in input
    order, and input order is almost always alphabetical or whatever the log
    happened to emit. The row tree is drawn beside the matrix and the column
    tree above it, so the reader can see WHY the order is what it is rather
    than being asked to trust it.

    The reordering is applied to the labels at the same time as to the values
    — they are permuted together, from one permutation — so a row can never
    end up under someone else's name, which is the defect this figure would
    otherwise be uniquely good at hiding.

    Choose over ``heatmap`` whenever the grouping matters and the row order is
    arbitrary. Choose ``heatmap`` when the order is meaningful (a confusion
    matrix's classes, a time axis), because reordering destroys it.

    Keys: ``matrix``, ``row_labels``, ``col_labels``, ``method`` (linkage),
    ``cluster_cols`` (default true), ``clusters`` (a gap between this many
    groups of rows), ``cmap``, ``cbar_label``, ``annotate``
    (default false — a clustermap is usually too large for cell text), and
    ``diverging`` — an amber-blue map centred on zero, for SIGNED quantities
    only. On data that never crosses zero it is refused: half the range would
    go unused and every cell would land in one arm.

    ``fmt`` (default ".2f") formats the cell text when ``annotate`` is on, and
    ``vmin`` / ``vmax`` pin the colour range — which is what to use when two
    clustermaps have to be read against each other. Limits that would crop
    the data are refused: a clamped cell is not a zoom, it is a wrong reading.
    """
    matrix = _matrix_of(spec)
    rows = _names_for(spec, "row_labels", matrix.shape[0], "rows")
    cols = _names_for(spec, "col_labels", matrix.shape[1], "columns")
    method = _method_of(spec)

    hierarchy = _hierarchy()
    # Keep the REORDERED linkage, not the plain one. optimal_leaf_ordering
    # rotates branches to put similar leaves side by side; it returns a new
    # linkage, and only that one's leaves_list matches the rows the heatmap
    # ends up drawing. Handing the plain linkage to dendrogram below drew a
    # tree whose leaves were in a different order from the matrix beside it —
    # on the shipped example, 8 of 10 rows and all 6 columns pointed at a row
    # they did not belong to, so every branch height was read against the
    # wrong names.
    row_link = hierarchy.optimal_leaf_ordering(_linkage(matrix, method, "rows"), matrix)
    row_order = hierarchy.leaves_list(row_link)
    if flag(spec, "cluster_cols", True) and matrix.shape[1] >= 2:
        col_link = hierarchy.optimal_leaf_ordering(_linkage(matrix.T, method, "columns"), matrix.T)
        col_order = hierarchy.leaves_list(col_link)
    else:
        col_link, col_order = None, np.arange(matrix.shape[1])

    ordered = matrix[np.ix_(row_order, col_order)]
    rows = [rows[i] for i in row_order]
    cols = [cols[i] for i in col_order]

    diverging = flag(spec, "diverging")
    if diverging:
        reject_pointless_diverging(ordered)
    cmap = colour_map(spec, DIVERGING_CMAP if diverging else SEQUENTIAL_CMAP)
    vmax = number_option(
        spec,
        "vmax",
        float(np.abs(ordered).max()) if diverging else float(ordered.max()),
    )
    vmin = number_option(spec, "vmin", -vmax if diverging else float(ordered.min()))
    require_colour_limits_cover(
        ordered, vmin, vmax, stated=[k for k in ("vmin", "vmax") if k in spec]
    )
    image = ax.imshow(ordered, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")

    # The trees live in insets attached to the heatmap, so they share its
    # extent exactly however constrained layout resizes the axes. A separate
    # subplot would drift out of register with the rows it describes.
    #
    # Row names go on the RIGHT. Left of the matrix is where both the tick
    # labels and the row tree want to be, and they have no way to negotiate:
    # the tree's width is a fixed fraction of the axes and the labels' is
    # whatever the names happen to measure, so the tree was drawn straight
    # through "Coder B" and "Reasoner A". Names right, tree left, nothing to
    # negotiate. It is also what every other clustermap does.
    ax.yaxis.tick_right()
    ax.yaxis.set_label_position("right")
    side = ax.inset_axes([-0.22, 0, 0.20, 1])
    hierarchy.dendrogram(
        row_link,
        ax=side,
        orientation="left",
        no_labels=True,
        color_threshold=0.0,
        above_threshold_color=_BRANCH,
    )
    _thin_branches(side)
    side.set_axis_off()
    side.invert_yaxis()
    if col_link is not None:
        top = ax.inset_axes([0, 1.02, 1, 0.18])
        hierarchy.dendrogram(
            col_link,
            ax=top,
            orientation="top",
            no_labels=True,
            color_threshold=0.0,
            above_threshold_color=_BRANCH,
        )
        _thin_branches(top)
        top.set_axis_off()
    cut = _cut_for(row_link, spec, "rows")
    if cut is not None:
        member = hierarchy.fcluster(row_link, cut[1], criterion="distance")[row_order]
        for r in np.flatnonzero(np.diff(member)):
            ax.axhline(r + 0.5, color="white", linewidth=4.0, zorder=3)

    colourbar = ax.figure.colorbar(image, ax=ax, fraction=0.046, pad=0.03)
    colourbar.outline.set_visible(False)
    if spec.get("cbar_label"):
        colourbar.set_label(literal(spec["cbar_label"]))
    ax.set_xticks(np.arange(ordered.shape[1]), labels=cols)
    ax.set_yticks(np.arange(ordered.shape[0]), labels=rows)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.grid(visible=False)
    category_axis(ax, "x")
    category_axis(ax, "y")
    if flag(spec, "annotate", False):
        fmt = number_format(spec, "fmt", ".2f")
        longest = max((number(v, fmt) for v in ordered.ravel()), key=len, default="")
        require_annotations_fit(spec, ordered.shape[1], longest)
        size = cell_font_pt(ax, ordered.shape, longest)
        for r in range(ordered.shape[0]):
            for c in range(ordered.shape[1]):
                ax.text(
                    c,
                    r,
                    # ``number``, not ``format``: the standalone heatmap has
                    # used it since it was written, and this copy did not — so
                    # a clustermap of negative values drew "-38.80" in its
                    # cells beside a colourbar tick reading "−38.80".
                    number(ordered[r, c], fmt),
                    ha="center",
                    va="center",
                    fontsize=size,
                    color=ink_for(image, ordered[r, c]),
                )


def _graph_layout(count: int, edges: list[tuple[int, int]]) -> np.ndarray:
    """Positions in the unit square, each connected part of the graph in a place of its own.

    Parts push each other away for ever and hold together inside, so one force
    layout of them all drew every part as a single dot.
    """
    part = list(range(count))
    for a, b in edges:
        old, new = part[a], part[b]
        part = [new if p == old else p for p in part]
    parts = [[i for i in range(count) if part[i] == p] for p in dict.fromkeys(part)]
    if len(parts) == 1:
        return _spring_layout(count, edges)
    parts.sort(key=len, reverse=True)
    sides = [math.sqrt(len(members)) for members in parts]
    row_width = max(*sides, 1.25 * math.sqrt(sum(side**2 for side in sides)))
    position = np.zeros((count, 2))
    x = y = tallest = 0.0
    for members, side in zip(parts, sides, strict=True):
        if x > 0.0 and x + side > row_width + 1e-9:
            x, y, tallest = 0.0, y - tallest, 0.0
        own = {node: k for k, node in enumerate(members)}
        inner = [(own[a], own[b]) for a, b in edges if a in own]
        shape = _spring_layout(len(members), inner) if inner else np.full((1, 2), 0.5)
        # 60% of its square: the rest keeps the parts apart.
        position[members] = np.array([x, y - side]) + side * (0.2 + 0.6 * shape)
        x, tallest = x + side, max(tallest, side)
    span = position.max(axis=0) - position.min(axis=0)
    return (position - position.min(axis=0)) / np.maximum(span, 1e-9)


def _spring_layout(count: int, edges: list[tuple[int, int]], iterations: int = 220) -> np.ndarray:
    """Fruchterman-Reingold, seeded from a circle so it is reproducible.

    Deterministic on purpose. The usual implementation seeds from a random
    number generator, which gives a different picture every run — so a figure
    regenerated after a caption is written no longer matches the caption, and
    a diff of two runs is meaningless. A circle seed costs nothing and makes
    the layout a function of the edges.
    """
    angles = np.linspace(0.0, 2.0 * np.pi, count, endpoint=False)
    # The tiny radial ripple breaks the exact symmetry of a regular polygon,
    # which otherwise has zero net force and never separates.
    radius = 1.0 + 0.06 * np.cos(3.0 * angles)
    position = np.column_stack([radius * np.cos(angles), radius * np.sin(angles)])
    optimal = 1.0 / np.sqrt(count)
    temperature = 0.12
    for step in range(iterations):
        delta = position[:, None, :] - position[None, :, :]
        distance = np.linalg.norm(delta, axis=-1)
        np.fill_diagonal(distance, np.inf)
        repulsion = (delta / distance[..., None] ** 2 * optimal**2).sum(axis=1)
        attraction = np.zeros_like(position)
        for a, b in edges:
            offset = position[a] - position[b]
            length = max(float(np.linalg.norm(offset)), 1e-9)
            pull = offset / length * (length**2 / optimal)
            attraction[a] -= pull
            attraction[b] += pull
        force = repulsion + attraction
        magnitude = np.maximum(np.linalg.norm(force, axis=1, keepdims=True), 1e-9)
        position += force / magnitude * np.minimum(magnitude, temperature)
        temperature *= 1.0 - step / iterations * 0.02
    span = position.max(axis=0) - position.min(axis=0)
    return (position - position.min(axis=0)) / np.maximum(span, 1e-9)


def _steps(count: int, edges: list[tuple[int, int]]) -> tuple[list[int], set[int]]:
    """Each node's step from the left, and which edges lead back to an earlier one."""
    out: list[list[tuple[int, int]]] = [[] for _ in range(count)]
    arrivals = [0] * count
    for k, (a, b) in enumerate(edges):
        out[a].append((b, k))
        arrivals[b] += 1
    back: set[int] = set()
    state = [0] * count  # 0 unseen, 1 on the way here, 2 done
    finished: list[int] = []
    # From the nodes nothing leads to, then in the order given.
    for start in sorted(range(count), key=lambda n: arrivals[n] > 0):
        if state[start]:
            continue
        state[start] = 1
        walk = [(start, iter(out[start]))]
        while walk:
            node, ahead = walk[-1]
            for target, k in ahead:
                if state[target] == 1:
                    back.add(k)
                elif state[target] == 0:
                    state[target] = 1
                    walk.append((target, iter(out[target])))
                    break
            else:
                state[node] = 2
                finished.append(node)
                walk.pop()
    step = [0] * count
    for node in reversed(finished):
        for target, k in out[node]:
            if k not in back:
                step[target] = max(step[target], step[node] + 1)
    return step, back


def _step_layout(
    count: int, edges: list[tuple[int, int]]
) -> tuple[np.ndarray, list[np.ndarray]] | None:
    """A directed graph from left to right by step, and the way each edge takes.

    An edge over several steps, and one that leads back, passes through a free
    place in every step between, so it never runs through a dot. ``None`` when
    the graph has no such order (two steps, or more than ten) or a step holds more
    than eight things: then the free layout is the better picture.
    """
    step, back = _steps(count, edges)
    last = max(step)
    if not 2 <= last <= 9 or len(back) * 2 > len(edges):
        return None
    layers: list[list[int]] = [[] for _ in range(last + 1)]
    for node in range(count):
        layers[step[node]].append(node)
    beside: list[set[int]] = [set() for _ in range(count)]
    level = list(step)
    chains = []
    for k, (a, b) in enumerate(edges):
        first, final = (b, a) if k in back else (a, b)
        chain = [first]
        for between in range(step[first] + 1, step[final]):
            level.append(between)
            beside.append(set())
            layers[between].append(len(level) - 1)
            chain.append(len(level) - 1)
        chain.append(final)
        for one, other in itertools.pairwise(chain):
            beside[one].add(other)
            beside[other].add(one)
        chains.append(chain[::-1] if k in back else chain)
    if max(len(layer) for layer in layers) > 8:
        return None

    def crossings() -> int:
        total = 0
        for at in range(last):
            pairs = [(place[n], place[m]) for n in layers[at] for m in beside[n] if level[m] > at]
            total += sum(
                (a - c) * (b - d) < 0 for (a, b), (c, d) in itertools.combinations(pairs, 2)
            )
        return total

    place = {n: float(i) for layer in layers for i, n in enumerate(layer)}
    best, fewest = [list(layer) for layer in layers], crossings()
    for sweep in range(12):
        order = range(last + 1) if sweep % 2 == 0 else range(last, -1, -1)
        for at in order:
            side = -1 if sweep % 2 == 0 else 1
            means = {}
            for n in layers[at]:
                near = [place[m] for m in beside[n] if level[m] == at + side]
                means[n] = sum(near) / len(near) if near else place[n]
            layers[at].sort(key=lambda n: means[n])
            place.update({n: float(i) for i, n in enumerate(layers[at])})
        now = crossings()
        if now < fewest:
            best, fewest = [list(layer) for layer in layers], now
    # Heights: everything close to what it is joined to, one row apart in its step.
    y = {n: i - (len(layer) - 1) / 2.0 for layer in best for i, n in enumerate(layer)}

    def pulled(n: int) -> float:
        # A long way stays straight, then dots in a row do; what joins both gives in.
        pull = {
            m: (8.0 if n >= count else 1.0) if m >= count else (1.0 if n >= count else 3.0)
            for m in beside[n]
        }
        return sum(y[m] * w for m, w in pull.items()) / sum(pull.values()) if pull else y[n]

    for _ in range(60):
        for layer in best:
            wish = [pulled(n) for n in layer]
            settled = spread(np.maximum.accumulate(wish), 1.0, -1e3, 1e3)
            y.update({n: 0.5 * y[n] + 0.5 * float(v) for n, v in zip(layer, settled, strict=True)})
    heights = np.array([-y[n] for n in range(len(level))])
    tall = float(np.ptp(heights))
    where = np.column_stack(
        [
            np.array(level) / last,
            (heights - heights.min()) / tall if tall > 1e-6 else np.full(len(level), 0.5),
        ]
    )
    return where[:count], [where[chain] for chain in chains]


def _smooth(route: np.ndarray) -> np.ndarray:
    """A curve through the places of a route; between two places, a straight line."""
    ahead = np.diff(route, axis=0)
    slope = np.vstack([ahead[:1], (ahead[1:] + ahead[:-1]) / 2.0, ahead[-1:]])
    t = np.linspace(0.0, 1.0, 40, endpoint=False)[:, None]
    parts = [
        route[i]
        + t * slope[i]
        + t**2 * (3 * ahead[i] - 2 * slope[i] - slope[i + 1])
        + t**3 * (slope[i] + slope[i + 1] - 2 * ahead[i])
        for i in range(len(ahead))
    ]
    return np.vstack([*parts, route[-1:]])


def render_network(ax, spec: dict) -> None:
    """A graph as nodes and links; with ``directed``, from left to right by step.

    For a graph whose edges are DATA — who cites whom, which agents exchanged
    messages, which concepts co-occur. Node area encodes ``nodes[].value``
    when given and edge width encodes ``edges[].weight``, so both channels
    come from numbers rather than from emphasis.

    Deliberately capped at a size a reader can follow. Past forty nodes a
    force layout is a hairball in which no individual edge can be traced, and
    the honest figure is an adjacency ``heatmap`` or an aggregated graph.

    Choose over a concept figure for anything with real edges: an image model
    draws a plausible graph, not yours. Choose ``sankey`` when the edges are
    flows between ordered stages, and ``heatmap`` when the graph is dense.

    Keys: ``nodes`` (list of names, or of objects with ``label``/``value``/
    ``group``), ``edges`` (list of ``[source, target]`` or objects with
    ``source``/``target``/``weight``; endpoints name a node or index it),
    ``directed`` (draw arrowheads, default false; the first node, or one that
    nothing leads to, then stands at the left and each next step to its right,
    with ways back drawn around), ``weight_label`` and ``value_label`` (what the
    line width and the dot size measure, such as "messages": the smallest and the
    largest then stand in the key beside the groups).
    """
    raw_nodes = spec.get("nodes")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise SpecError("'nodes' must be a non-empty list of names or objects")
    names, values, groups = [], [], []
    for i, node in enumerate(raw_nodes):
        if isinstance(node, str):
            names.append(node)
            values.append(1.0)
            groups.append(None)
            continue
        if not isinstance(node, dict) or not node.get("label"):
            raise SpecError(f"nodes[{i}] must be a name or an object with a 'label'")
        names.append(str(node["label"]))
        value = node.get("value")
        if value is None:
            value = 1.0
        if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
            raise SpecError(
                f"nodes[{i}].value is {value!r}; node area encodes it, and an area "
                "cannot be zero or negative — leave it out for an unweighted node."
            )
        values.append(float(value))
        groups.append(node.get("group"))
    if len(names) > _MAX_NODES:
        raise SpecError(
            f"{len(names)} nodes is past what a node-link diagram can show "
            f"(max {_MAX_NODES}) — the layout becomes a hairball in which no "
            "single edge can be followed. Aggregate the graph, or show the "
            "adjacency matrix as a 'heatmap'."
        )
    if len(set(names)) != len(names):
        duplicate = next(n for n in names if names.count(n) > 1)
        raise SpecError(
            f"two nodes are both called {duplicate!r}. Edges name their endpoints, "
            "so a repeated name silently attaches an edge to the wrong one."
        )
    index = {name: i for i, name in enumerate(names)}

    def endpoint(value, where: str) -> int:
        if isinstance(value, str):
            if value not in index:
                raise SpecError(
                    f"{where} names {value!r}, which is not in 'nodes'. Every edge "
                    "has to join two nodes the figure actually draws."
                )
            return index[value]
        if isinstance(value, bool) or not isinstance(value, int):
            raise SpecError(f"{where} must be a node name or an index, got {value!r}")
        if not 0 <= value < len(names):
            raise SpecError(f"{where} is index {value}, outside 0..{len(names) - 1}")
        return value

    raw_edges = spec.get("edges")
    if not isinstance(raw_edges, list) or not raw_edges:
        raise SpecError("'edges' must be a non-empty list — a graph with no edges is a scatter")
    edges, weights = [], []
    for i, edge in enumerate(raw_edges):
        if isinstance(edge, list | tuple):
            if len(edge) != 2:
                raise SpecError(f"edges[{i}] must be [source, target], got {len(edge)} entries")
            a, b, weight = edge[0], edge[1], 1.0
        elif isinstance(edge, dict):
            a, b = edge.get("source"), edge.get("target")
            weight = edge.get("weight")
            if weight is None:
                weight = 1.0
            if isinstance(weight, bool) or not isinstance(weight, int | float) or weight <= 0:
                raise SpecError(
                    f"edges[{i}].weight is {weight!r}; line width encodes it, so it "
                    "has to be above zero — leave it out for an unweighted edge."
                )
        else:
            raise SpecError(f"edges[{i}] must be [source, target] or an object")
        source, target = (
            endpoint(a, f"edges[{i}].source"),
            endpoint(b, f"edges[{i}].target"),
        )
        if source == target:
            raise SpecError(
                f"edges[{i}] joins {names[source]!r} to itself. A self-loop has no "
                "readable rendering here — state it in the caption instead."
            )
        edges.append((source, target))
        weights.append(float(weight))

    directed = flag(spec, "directed")
    laid = _step_layout(len(names), edges) if directed else None
    if laid is not None:
        position, routes = laid
    else:
        position = _graph_layout(len(names), edges)
        routes = [position[[a, b]] for a, b in edges]

    # No axis here, so the plot gets nearly all of its cell but a row for the key.
    cell, sheet = ax.get_position(), ax.figure.get_size_inches()
    keyed = (
        any(g is not None for g in groups) or spec.get("weight_label") or spec.get("value_label")
    )
    width = float(cell.width * sheet[0]) * 1.26
    height = max(0.6, float(cell.height * sheet[1]) * 1.27 - (0.35 if keyed else 0.0))
    room = (width, height)
    largest = max(values)
    smaller = min(1.0, width / 5.0)
    areas = [(130.0 * value / largest + 70.0) * smaller for value in values]
    palette_of = {name: PALETTE[i % len(PALETTE)] for i, name in enumerate(dict.fromkeys(groups))}
    # A white ring under every dot: each line stops the same short way before it,
    # and one that only passes by goes round behind.
    rings = [(math.sqrt(area) + 2.0 * _DOT_GAP_PT) ** 2 for area in areas]
    ax.scatter(*position.T, s=rings, color="white", linewidths=0, zorder=2)
    ax.scatter(*position.T, s=areas, color=[palette_of[g] for g in groups], linewidths=0, zorder=4)

    # Room for the names before anything is drawn, because the arrows end a fixed
    # distance from a dot. A name beside an outermost dot needs more than one over it,
    # so the sides are chosen again when the room has changed.
    ways = [_smooth(route) for route in routes]
    # In a row of steps two names must fit side by side.
    apart = 0.95 * width / max(len({*position[:, 0].round(6)}) - 1, 1) if laid else 0.3 * width
    shown = [wrapped(literal(name), value_pt(), max(0.75, apart)) for name in names]
    lines = max(name.count("\n") for name in shown) + 1
    over = 0.32 + (lines - 1) * value_pt() * 1.2 / 72.0
    ax.set_ylim(*padded_limits(0.0, 1.0, height, over, over))
    before = after = 0.15
    sides: list[tuple] = []
    for _ in range(4):
        ax.set_xlim(*padded_limits(0.0, 1.0, width, before, after))
        drawn = [along(in_inches(ax, *way.T, size=room)) for way in ways]
        sides = _name_sides(shown, in_inches(ax, *position.T, size=room), areas, drawn)
        short = max(0.0, *(-x0 for *_, x0, _x1 in sides))
        beyond = max(0.0, *(x1 - width for *_, _x0, x1 in sides))
        if short <= 0.02 and beyond <= 0.02:
            break
        before, after = before + short, after + beyond
    for name, at, (offset, ha, va, _x0, _x1) in zip(shown, position, sides, strict=True):
        label = place_point_label(
            ax,
            name,
            (float(at[0]), float(at[1])),
            offset=offset,
            ha=ha,
            va=va,
            fontsize=value_pt(),
            linespacing=1.1,
            color=INK,
            zorder=5,
            # A white rim, so that a line passing behind the name does not cut it.
            path_effects=[patheffects.withStroke(linewidth=2.5, foreground="white")],
        )
        # The room for names is reserved already. Left to layout, long ones pushed
        # the whole graph together into one line.
        label.set_in_layout(False)

    # Without different weights the width says nothing, and stays thin.
    widest = max(weights) if len(set(weights)) > 1 else 4.0 * max(weights)
    for (_a, b), path, weight in zip(edges, ways, weights, strict=True):
        thick = (0.7 + 3.0 * weight / widest) * max(smaller, 0.7)
        if directed:
            stop = math.sqrt(areas[b]) / 2.0 + _DOT_GAP_PT
            path = _with_head(ax, path, in_inches(ax, *path.T, size=room), thick, stop)
        ax.plot(*path.T, color=_EDGE, linewidth=thick, zorder=1, solid_capstyle="butt")

    ax.set_axis_off()

    handles = [
        Line2D([], [], linestyle="none", marker="o", markersize=8, color=colour, label=str(name))
        for name, colour in palette_of.items()
        if name is not None
    ]
    said = [str(name) for name in palette_of if name is not None]
    for key, what, amounts in (
        ("weight_label", "line width", weights),
        ("value_label", "dot size", values),
    ):
        meaning = spec.get(key)
        if meaning is None:
            continue
        if not isinstance(meaning, str) or not meaning.strip():
            raise SpecError(f"{key!r} must say what the {what} measures, got {meaning!r}")
        # The thinnest and the thickest, or the smallest and the largest, side by side
        # as drawn, under one name.
        ends = sorted({min(amounts), max(amounts)})
        samples = []
        for amount in ends:
            if key == "weight_label":
                thick = (0.7 + 3.0 * amount / widest) * max(smaller, 0.7)
                samples.append(Line2D([], [], color=_EDGE, linewidth=thick))
            else:
                size = math.sqrt((130.0 * amount / largest + 70.0) * smaller)
                samples.append(
                    Line2D([], [], linestyle="none", marker="o", markersize=size, color=_EDGE)
                )
        handles.append(tuple(samples))
        said.append(f"{' to '.join(f'{end:g}' for end in ends)} {literal(meaning)}")
    if handles:
        place_legend(
            ax,
            handles=handles,
            labels=said,
            handler_map={tuple: HandlerTuple(ndivide=None, pad=0.4)},
            loc="upper center",
            bbox_to_anchor=(0.5, 0.0),
            ncols=min(len(handles), 7),
            columnspacing=1.2,
            handletextpad=0.5,
            handlelength=2.8
            if spec.get("value_label")
            else matplotlib.rcParams["legend.handlelength"],
        )


#: Lines of a network, and the space between a dot and the lines that reach it.
_EDGE = "#A9B0B8"
_DOT_GAP_PT = 2.5


def _with_head(ax, path: np.ndarray, inches: np.ndarray, thick: float, stop: float) -> np.ndarray:
    """Draw the arrow head ``stop`` points before the path's end; the path cut to reach it."""
    left = np.hypot(*(inches - inches[-1]).T) * 72.0
    # Between two close dots the head is smaller, so that a shaft is left to see.
    head = min(2.1 * (2.0 + 0.95 * thick), max(4.0, 0.55 * (float(left[0]) - 2.0 * stop)))
    half = max(head / 2.1, 0.5 * thick + 0.8)
    body = path[left > stop + 0.7 * head]
    if len(body) < 2:
        body = path[:2]
    ax.annotate(
        "",
        xy=path[-1],
        xytext=body[-1],
        zorder=3,
        arrowprops={
            "arrowstyle": f"-|>,head_length={head:.2f},head_width={half:.2f}",
            "mutation_scale": 1.0,
            "shrinkA": 0.0,
            "shrinkB": stop,
            "linewidth": 0.0,
            "color": _EDGE,
        },
    )
    return body


def _name_sides(names, centres, areas, drawn: list[np.ndarray]) -> list[tuple]:
    """For each name the side of its dot where no line passes and no other name stands.

    As (offset in points, ha, va, left edge, right edge), the edges in inches.
    """
    points = value_pt()
    lines = [*drawn, centres]
    chosen = []
    for centre, name, area in zip(centres, names, areas, strict=True):
        size = (
            text_width_in(name, points) + 0.03,
            points * (1.2 * name.count("\n") + 1.05) / 72.0,
        )
        # Clear of the ring, whose measured edge is a little outside its drawn one.
        away = (math.sqrt(area) + 2.0 * _DOT_GAP_PT) * 0.565 + 1.5
        tries = []
        for rank, ((dx, dy), ha, va) in enumerate(_NAME_SIDES):
            x = centre[0] + (dx * size[0] / 2.0 if dy else dx * (away / 72.0 + size[0] / 2.0))
            y = centre[1] + dy * (away / 72.0 + size[1] / 2.0)
            hits = sum(
                int(
                    np.count_nonzero(
                        (np.abs(p[:, 0] - x) < size[0] / 2.0 + 0.05)
                        & (np.abs(p[:, 1] - y) < size[1] / 2.0 + 0.03)
                    )
                )
                for p in lines
            )
            aside = dx * size[0] * 36.0 if dy else dx * away
            place = ((aside, dy * away), ha, va, x - size[0] / 2.0, x + size[0] / 2.0)
            tries.append((hits, rank, place, box_points(x, y, size)))
        _hits, _rank, place, box = min(tries, key=lambda t: t[:2])
        lines.append(box)
        chosen.append(place)
    return chosen


#: Where a node's name may stand, the best place first.
_NAME_SIDES = (
    ((0, 1), "center", "bottom"),
    ((0, -1), "center", "top"),
    ((1, 0), "left", "center"),
    ((-1, 0), "right", "center"),
    # Over or under it still, but moved aside by most of half its width.
    ((0.7, 1), "center", "bottom"),
    ((-0.7, 1), "center", "bottom"),
    ((0.7, -1), "center", "top"),
    ((-0.7, -1), "center", "top"),
)


#: The most nodes a tree can carry and still be read at the default width.
#: Measured the same way the rest of this file measures: past this the leaf
#: labels collide and the legibility gate refuses the figure anyway.
MAX_TREE_NODES = 60


def render_tree(ax, spec: dict) -> None:
    """A rooted tree from a structure you already have.

    For a search or derivation whose SHAPE is the finding — a Tree-of-Thoughts
    or MCTS rollout with nodes sized by visit count and the accepted path
    picked out, a proof tree, an error taxonomy with counts at the leaves.

    Choose over ``dendrogram``, which cannot take a tree at all: it computes
    its own linkage from an observation matrix, and its branch heights are
    merge distances rather than depth. Choose over ``network``, which is
    force-directed — a tree under a force layout comes out a blob, the root
    ends up wherever the solver put it, and depth stops reading, which is the
    one thing the figure is for. ``treemap`` keeps the hierarchy and discards
    the branching.

    Depth is the y axis, so the root is at the top and every child sits one
    row below its parent. Leaves are spread evenly across x and each parent is
    centred over its children, which is what keeps the subtrees from
    overlapping without a full tidy-layout pass.

    Keys: ``nodes`` — a list of ``{"id": "a", "parent": "root", "label": …,
    "value": …}``, the root being the one with no ``parent`` — plus
    ``highlight`` (ids to draw as the emphasised path; the rest turns grey),
    ``highlight_label`` (what that path is, such as "accepted path": a note then
    says that blue means it), ``ylabel`` (names a depth axis, which is left out
    without it, because the rows already show the depth) and ``value_label`` (what ``value`` measures, such as "visits": the values are
    then printed in brackets behind the names, and a note says what they are).
    """
    raw = spec.get("nodes")
    if not isinstance(raw, list) or not raw:
        raise SpecError(
            '\'nodes\' must be a non-empty list of {"id": …, "parent": …} objects. '
            "The root is the one with no 'parent'."
        )
    if len(raw) > MAX_TREE_NODES:
        raise SpecError(
            f"{len(raw)} nodes is past what a tree can show (max {MAX_TREE_NODES}); "
            "the leaf labels collide before that. Show the subtree that carries "
            "the finding, or aggregate the tail."
        )
    nodes: dict[str, dict] = {}
    order: list[str] = []
    for i, node in enumerate(raw):
        if not isinstance(node, dict):
            raise SpecError(f"nodes[{i}] must be an object, got {type_name(node)}")
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id.strip():
            raise SpecError(f"nodes[{i}].id must be a non-empty string, got {node_id!r}")
        if node_id in nodes:
            raise SpecError(
                f"nodes[{i}].id repeats {node_id!r}. Every node needs its own id — "
                "two nodes sharing one silently merges their subtrees."
            )
        nodes[node_id] = node
        order.append(node_id)

    roots = [n for n in order if not str(nodes[n].get("parent") or "").strip()]
    if len(roots) != 1:
        raise SpecError(
            f"a tree has exactly one root, found {len(roots)} ({sorted(roots)[:4]}). "
            "The root is the node with no 'parent'."
        )
    root = roots[0]
    children: dict[str, list[str]] = {n: [] for n in order}
    for node_id in order:
        parent = str(nodes[node_id].get("parent") or "").strip()
        if not parent:
            continue
        if parent not in nodes:
            raise SpecError(
                f"node {node_id!r} names parent {parent!r}, which is not in 'nodes'. "
                "A dangling parent leaves the node unreachable from the root."
            )
        children[parent].append(node_id)

    # Reachability doubles as the cycle check: anything a walk from the root
    # never touches is either detached or part of a cycle, and both are the
    # same problem for the reader — a node that is drawn nowhere.
    depth: dict[str, int] = {}
    stack = [(root, 0)]
    while stack:
        node_id, d = stack.pop()
        depth[node_id] = d
        stack.extend((child, d + 1) for child in reversed(children[node_id]))
    missed = [n for n in order if n not in depth]
    if missed:
        raise SpecError(
            f"{len(missed)} node(s) are not reachable from the root ({missed[:4]}) — "
            "a detached branch or a cycle. Every node must hang off the root."
        )

    # x by leaf order, parents centred over their children.
    x: dict[str, float] = {}
    counter = [0.0]

    def place(node_id: str) -> float:
        kids = children[node_id]
        if not kids:
            x[node_id] = counter[0]
            counter[0] += 1.0
            return x[node_id]
        spans = [place(child) for child in kids]
        x[node_id] = (min(spans) + max(spans)) / 2.0
        return x[node_id]

    place(root)

    highlight = {str(h) for h in (spec.get("highlight") or [])}
    unknown = sorted(highlight - set(nodes))
    if unknown:
        raise SpecError(f"'highlight' names {unknown}, which are not in 'nodes'")

    # Marker areas resolved up front, so the drawing loop reads one list and
    # nothing is conditionally bound. ``value`` is optional per node; a tree
    # with none is drawn at a uniform size.
    given = [node.get("value") for node in raw]
    if any(v is not None for v in given):
        sized = numbers([v if v is not None else 0 for v in given], "'nodes[].value'")
        top = float(sized.max()) or 1.0
        areas = [40.0 + 260.0 * (float(v) / top) for v in sized]
    else:
        areas = [90.0] * len(raw)
    meaning = spec.get("value_label")
    if meaning is not None and (not isinstance(meaning, str) or not meaning.strip()):
        raise SpecError(f"'value_label' must say what 'value' measures, got {meaning!r}")
    accent = PALETTE[0]
    ink = "#A9B0B8" if highlight else PALETTE[0]

    for node_id in order:
        parent = str(nodes[node_id].get("parent") or "").strip()
        if not parent:
            continue
        on_path = node_id in highlight and parent in highlight
        ax.plot(
            [x[parent], x[node_id]],
            [-depth[parent], -depth[node_id]],
            color=accent if on_path else "#C6CBD1",
            linewidth=2.2 if on_path else 1.0,
            zorder=2 if on_path else 1,
            solid_capstyle="round",
        )

    size = value_pt() - 0.5
    width, height = axes_size_in(ax)
    # Dots of the same relative size on a page and in a column.
    areas = [area * min(1.0, width / 5.0) for area in areas]
    texts: dict[str, str] = {}
    for i, node_id in enumerate(order):
        words = literal(nodes[node_id].get("label") or "")
        if words and meaning is not None and given[i] is not None:
            # Under a leaf, and anywhere in a column, on a line of its own.
            under = not children[node_id] or width < 4.0
            between = "\n" if under else " "
            words += f"{between}({given[i]:g})"
        texts[node_id] = words

    def leans_left(node_id: str) -> bool:
        parent = str(nodes[node_id].get("parent") or "").strip()
        return bool(parent) and x[node_id] < x[parent] - 1e-9

    # A leaf has nothing below it, so its name stands there, centred. A node that
    # branches has it beside, away from the line to its parent. The room both
    # need outside the outermost nodes is kept free.
    last = max(x.values()) or 1.0
    before, after = 0.12, 0.12
    for node_id, words in texts.items():
        need = text_width_in(words, size) + 0.18 if words else 0.0
        left, right = (
            (need / 2.0, need / 2.0)
            if not children[node_id]
            else (need, 0.0)
            if leans_left(node_id)
            else (0.0, need)
        )
        at = x[node_id] / last * width * 0.7
        before, after = max(before, left - at), max(after, right - (width * 0.7 - at))
    x_low, x_high = padded_limits(0.0, last, width, before, after)
    ax.set_xlim(x_low, x_high)

    # Leaves side by side whose names would touch take turns, one a step lower, as
    # long as that stays above the next row of nodes.
    line_pt = size * 1.2
    step_pt = line_pt * max((w.count("\n") + 1 for w in texts.values()), default=1)
    deepest = max(depth.values())
    row_pt = height * 72.0 / (deepest + 1.5)
    lowered: dict[str, int] = {}
    reached: dict[tuple[int, int], float] = {}
    for node_id in sorted((n for n in order if not children[n]), key=lambda n: x[n]):
        half = text_width_in(texts[node_id], size) / 2.0 + 0.04 if texts[node_id] else 0.0
        at = (x[node_id] - x_low) / (x_high - x_low) * width
        steps = 5 if depth[node_id] == deepest else max(1, min(3, int(row_pt * 0.8 / step_pt)))
        free = [k for k in range(steps) if reached.get((depth[node_id], k), -math.inf) <= at - half]
        lowered[node_id] = free[0] if free else 0
        reached[depth[node_id], lowered[node_id]] = at + half
    hanging = [
        (1 + lowered[n]) * step_pt / 72.0 + 0.16
        for n in lowered
        if depth[n] == deepest and texts[n]
    ]
    ax.set_ylim(*padded_limits(-float(deepest), 0.0, height, max(hanging, default=0.12), 0.2))

    for i, node_id in enumerate(order):
        ax.scatter(
            [x[node_id]],
            [-depth[node_id]],
            s=areas[i],
            color=accent if node_id in highlight else ink,
            zorder=3,
            edgecolors="white",
            linewidths=0.8,
        )
        text = texts[node_id]
        if text:
            on_path = node_id in highlight
            if children[node_id]:
                side = "right" if leans_left(node_id) else "left"
                offset, upright = (-8.0 if side == "right" else 8.0, 4.0), "baseline"
            else:
                drop = math.sqrt(areas[i] / math.pi) + 2.5 + lowered[node_id] * step_pt
                side, offset, upright = "center", (0.0, -drop), "top"
            place_point_label(
                ax,
                text,
                (x[node_id], -depth[node_id]),
                offset=offset,
                ha=side,
                va=upright,
                fontsize=size,
                linespacing=1.05,
                color=readable_ink(accent) if on_path else "#444444",
                path_effects=[patheffects.withStroke(linewidth=2.5, foreground="white")],
            )
    path = spec.get("highlight_label")
    if path is not None and (not isinstance(path, str) or not path.strip()):
        raise SpecError(
            f"'highlight_label' is {path!r}. It must say what the blue path of 'highlight' is, "
            "such as 'accepted path'."
        )
    notes = [f"blue: {literal(path)}"] if path is not None and highlight else []
    if meaning is not None and any(v is not None for v in given):
        notes.append(f"dot size and brackets: {meaning}")
    if notes:
        say(ax, notes)

    ax.set_xticks([])
    if not spec.get("ylabel"):
        ax.set_axis_off()
        return
    # Positions and labels have to correspond. Sorting them independently put
    # "4" on the root and "0" on the leaves — the axis said the opposite of
    # the tree, which the picture makes obvious and the code does not.
    rows = sorted({-d for d in depth.values()})
    ax.set_yticks(rows, labels=[str(-y) for y in rows])
    ax.set_ylabel(literal(spec["ylabel"]))
    ax.grid(visible=False)
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)


def _silhouettes(spec: dict) -> dict[str, np.ndarray]:
    """Per group, how much closer each point is to its own group than to the next."""
    matrix = _matrix_of(spec)
    groups = _names_for(spec, "groups", matrix.shape[0], "rows")
    if not spec.get("groups"):
        raise SpecError("'groups' is missing: the name of the group each row was put in")
    if matrix.shape[0] > 3000:
        raise SpecError(
            f"{matrix.shape[0]} rows, and every pair is compared (max 3000). Take a random "
            "sample of the points and say so in the caption."
        )
    names = list(dict.fromkeys(groups))
    if not 2 <= len(names) <= 10:
        raise SpecError(
            f"'groups' holds {len(names)} different names; this chart compares 2 to 10 groups"
        )
    member = np.array([names.index(g) for g in groups])
    sizes = np.bincount(member)
    if sizes.min() < 2:
        raise SpecError(
            f"group {names[int(sizes.argmin())]!r} has one point. How well a point fits its "
            "group is measured against the OTHERS in it, so a group needs two or more."
        )
    squares = (matrix**2).sum(axis=1)
    apart = np.sqrt(np.maximum(squares[:, None] + squares[None, :] - 2.0 * matrix @ matrix.T, 0.0))
    np.fill_diagonal(apart, 0.0)
    totals = np.stack([apart[:, member == g].sum(axis=1) for g in range(len(names))], axis=1)
    rows = np.arange(matrix.shape[0])
    own = totals[rows, member] / (sizes[member] - 1)
    means = totals / sizes
    means[rows, member] = np.inf
    other = means.min(axis=1)
    longest = np.maximum(own, other)
    fit = np.divide(other - own, longest, out=np.zeros_like(own), where=longest > 0)
    return {name: fit[member == g] for g, name in enumerate(names)}


def render_silhouette(ax, spec: dict) -> None:
    """How well every point fits the group it was put in.

    One thin bar per point, sorted inside its group. The value compares the
    mean distance to the point's own group with that to the nearest other one:
    1 is deep inside its group, 0 between two, below 0 closer to another group.
    Those last ones are coloured, and the dashed line is the mean of all.

    Choose it to defend a clustering or a number of clusters. ``dendrogram``
    shows how groups join and ``clustermap`` what they have in common; neither
    says how many points sit in the wrong one.

    Keys: ``matrix`` (one row per point) with ``groups`` (one name per row),
    from which the values are computed with Euclidean distances, or ``series``
    with ``label`` and finished ``values`` per group.
    """
    if spec.get("matrix") is not None and spec.get("series") is not None:
        raise SpecError("give 'matrix' + 'groups' or finished 'series', not both")
    if spec.get("series") is not None:
        fits = {}
        for i, entry in enumerate(spec["series"]):
            values = numbers(entry.get("values"), f"series[{i}].values")
            if float(np.abs(values).max()) > 1.0:
                raise SpecError(f"series[{i}].values leaves the range from -1 to 1")
            name = literal(entry.get("label") or f"Group {i + 1}")
            if name in fits:
                raise SpecError(f"two series are both called {name!r}")
            fits[name] = values
    else:
        fits = _silhouettes(spec)

    total = sum(v.size for v in fits.values())
    gap = 0.035 * total
    # The mean goes under the name while the smallest group has room for two lines.
    share = min(v.size for v in fits.values()) + gap
    share /= total + gap * (len(fits) - 1)
    tick_pt = matplotlib.rcParams["ytick.labelsize"]
    between = "\n" if share * axes_size_in(ax)[1] * 72.0 > 2.5 * tick_pt else ", "
    at, centres, labels = 0.0, [], []
    misplaced = 0
    for name, values in fits.items():
        values = np.sort(values)[::-1]
        rows = at + np.arange(values.size) + 0.5
        off = values < 0.0
        misplaced += int(off.sum())
        ax.barh(
            rows[~off],
            values[~off],
            height=1.0,
            color=PALETTE[0],
            alpha=0.75,
            linewidth=0,
        )
        ax.barh(rows[off], values[off], height=1.0, color=PALETTE[1], linewidth=0)
        centres.append(at + values.size / 2.0)
        labels.append(f"{name}{between}mean {number(float(values.mean()), '.2f')}")
        at += values.size + gap
    everything = np.concatenate(list(fits.values()))
    mean = float(everything.mean())
    ax.axvline(0.0, color="#808080", linewidth=0.7, zorder=3)
    ax.axvline(mean, color=INK, linestyle="--", linewidth=1.0, zorder=3)
    note = f"dashed: mean of all, {number(mean, '.2f')}"
    if misplaced:
        note += f"\n{misplaced} of {total} closer to another group"
    # Over the plot: below it every corner can hold bars.
    error_note(ax, {"error_label": note})
    low = float(everything.min())
    ax.set_xlim(min(low * 1.15, -0.02), min(1.0, float(everything.max()) * 1.12))
    ax.set_ylim(at - gap * 0.5, -gap * 0.5)
    ax.set_yticks(centres, labels=labels)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.grid(visible=True, axis="x")
    ax.grid(visible=False, axis="y")
    ax.set_xlabel("Fit to its own group (1 is best)")


def _silhouette_aspect(spec: dict, width: float) -> str:
    """Two lines of type for every group, and never flatter than the other charts."""
    groups = spec.get("groups") or [None] * len(spec.get("series") or [])
    count = len({str(g) for g in groups}) if spec.get("groups") else len(groups)
    narrow = width < 4.5
    least = width * (0.75 if narrow else 9.0 / 16.0)
    return f"{width:g}:{max(least, count * (0.36 if narrow else 0.42) + 0.95):.2f}"


DEFAULT_ASPECTS["silhouette"] = _silhouette_aspect
CLUSTER_RENDERERS = {
    "tree": render_tree,
    "dendrogram": render_dendrogram,
    "clustermap": render_clustermap,
    "network": render_network,
    "silhouette": render_silhouette,
}
