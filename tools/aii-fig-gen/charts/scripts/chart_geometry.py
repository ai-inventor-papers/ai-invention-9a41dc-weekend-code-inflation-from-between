"""What the figure actually put where — the gates that read the drawn pixels.

Two post-render gates already existed, and each retired a whole class of
silent defect the day it was written: ``assert_layout_applied`` for collapsed
axes, ``assert_all_glyphs_rendered`` for hollow boxes. Both work by reading
matplotlib's warnings. The two here work by reading GEOMETRY, and they cover
the two remaining ways a figure loses text without anyone being told:

* **collision** — a label printed over another label. A legend on a data
  point, an annotation through a tick, two category names in the same pixels.
* **clipping** — a label running off the canvas. A 300-character x-label
  rendered with 30% of itself visible, cut off mid-word at both ends, at exit
  0 with no warning. The figure looks fine until someone reads the axis.

Nothing here estimates. Once the figure is drawn, every ``Text`` reports the
box it occupies, so both questions are arithmetic on those boxes.

Three corrections were needed before the answers could be trusted, and each
was a false positive that made an earlier version useless:

* **Undrawn ticks.** A locator places ticks across the whole data range and
  keeps a ``Text`` for every one, then paints only those inside the view. The
  rest still report an extent — usually off the side of the canvas — which
  read as labels running off the edge on 13 of the 47 catalogue figures.
  Charts that draw their own geometry (``radar``, ``treemap``, ``upset``,
  ``sankey``) call ``set_axis_off()``, which likewise leaves every tick
  artist in place and merely stops painting it.

* **Child axes.** ``upset`` builds its three panels with ``inset_axes``,
  which land in ``ax.child_axes`` and never appear in ``fig.axes``. Walking
  only ``fig.axes`` missed them, so their undrawn ticks came back as
  collisions with the title.

* **Rotation.** ``get_window_extent`` returns the axis-aligned box AROUND
  rotated glyphs, which for a 35-degree label is far larger than its ink. Two
  adjacent tick labels on a ``corr`` matrix overlap 90% by that measure and
  not at all to the eye, so the ORIENTED box is what gets compared.
"""

from __future__ import annotations

import itertools
import math

import matplotlib.text
import numpy as np
from matplotlib.axes import Axes
from matplotlib.axis import Axis
from matplotlib.collections import Collection
from matplotlib.image import AxesImage
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.quiver import Quiver
from matplotlib.spines import Spine
from matplotlib.text import Text
from chart_common import type_name
from chart_style import PAPER_TEXT_WIDTH_IN, axis_role

#: The smallest text a figure may PRINT, in points, once LaTeX has scaled it to
#: ``\linewidth``. Below about 7 pt a printed label stops being readable
#: beside 10.95 pt captions, and nothing caught it: run_jSassd-YWLVC drew two
#: figures 10.2 and 10.4 in wide, which ``width=\linewidth`` shrank until
#: their labels printed at 4 to 7 pt. The check scales by the figure's real
#: width, so a figure drawn wider than the text cannot hide small type behind
#: a large font size.
MIN_PRINTED_PT = 7.0

# Text extents include the font's leading and side bearings — reserved space
# that is never inked. Two lines of a wrapped title touch by that margin
# without a reader seeing anything, so boxes are trimmed to approximate ink
# before being compared. Height carries most of the slack (ascender and
# descender space); width carries very little.
_INK_HEIGHT = 0.74
_INK_WIDTH = 0.94

# How much of the smaller label must be covered before it counts as a
# collision. Measured, not chosen: across the 47 catalogue examples and the
# stress corpus the largest genuine-looking overlap is under 0.02 once boxes
# are trimmed to ink, while a deliberately collided pair scores 0.89.
_OVERLAP_TOL = 0.12

# Below this an intersection is the rounding of two boxes that merely touch.
# At 200 dpi one character is roughly 15x20 px.
_MIN_OVERLAP_PX = 6.0

# ...and above THIS the overlap is real overprint however large the labels
# are. The fraction test alone is blind to it: two long labels crossing by
# 758 px² — some two-and-a-half characters of solid ink — score 6% of the
# bigger box and pass. Measured the same way as the tolerance above: across
# the 55 catalogue examples in six layouts each, every pair over 150 px² is
# in a figure with text printed through text (a ``sankey`` reading
# "Answeredfied answers", a ``parallel`` whose axis names run through its
# legend, a ``corr`` panel whose title and panel label sit on each other),
# and no figure that reads correctly has a pair anywhere near it — the
# largest in a clean figure is under 100.
_OVERLAP_PX_FATAL = 150.0

# A label may lose this much of itself to the canvas edge before it counts as
# clipped. Every well-formed figure in the corpus keeps 100% of every label,
# so the slack exists only for antialiasing, not for real overhang.
#
# Both tolerances below are UNTESTED, and deliberately so — the band they
# describe cannot be reached through the CLI. Every figure is built with
# ``layout="constrained"`` (chart_gen: single + panel, chart_style: the
# re-layout), and nothing ever turns it off, so the engine shrinks the axes
# until the decorations fit: a label either fits whole or the layout collapses
# and fails big. Sweeping title lengths, the least-visible fraction steps
# straight from 1.00 to 0.84 with nothing in between; raising ``_MIN_VISIBLE``
# to 1.0 (refuse ANY clipping) passes the entire suite for the same reason.
# A test would have to bypass the layout engine to land in 0.97..1.00, and
# would then be pinning an arrangement this tool cannot produce.
#
# One avenue that looks like it escapes all of the above, tried and measured so
# nobody spends the afternoon on it twice: POINT NAMES. They are placed by
# ``fit_point_labels`` with ``ax.annotate`` at a pixel offset, and constrained
# layout reserves nothing for an annotation offset — so a name on the extreme
# data point ought to be free to hang off the canvas by a few pixels, which is
# precisely this band. It cannot. Sweeping a ``bubble``'s corner name from 2 to
# 68 characters, every figure keeps 100% of every label, and past 68 the spec
# validator refuses the name outright. The reason is geometric rather than
# fortunate: this check measures against the FIGURE canvas, while point names
# are drawn INSIDE the axes, and constrained layout insets the axes from the
# canvas to make room for the axis labels and ticks. Measured on that figure,
# the nearest text to the canvas edge is the x-axis label at 15.8 px, and no
# point name comes close to it. The margin that makes the layout legible is
# also what puts this band out of reach.
_MIN_VISIBLE = 0.97

# Same story, measured the same way: nothing the CLI draws loses between 0 and
# 12 px² of a label, so setting this to 0 also passes the suite.
_MIN_CLIPPED_PX = 12.0

#: Raw label extents include reserved bearings that may round over the canvas
#: edge by under half a pixel without cutting ink.  A real crop of even one
#: character overshoots the edge by tens of pixels; this slack only forgives
#: raster rounding at the boundary.
_EDGE_SLACK_PX = 0.5

#: A label is judged cut by an axes clip when more than half a percent of its
#: ink lies outside the clip region and at least a pixel is lost.  The same
#: rounding slack as the canvas edge, so an axes rectangle touching a glyph's
#: ink without clipping the word is not refused.
_AXES_CLIP_MIN_VISIBLE = 0.995

#: Labels along one axis past which "shorten them" stops being the remedy.
#: Measured: a 7-inch canvas refuses a ``bar`` at 90 categories and a ``barh``
#: at 60, and by 40 the column is under 0.1 in wide whatever the text says.
_CROWDED_AXIS = 40


def all_axes(fig) -> list:
    """Every axes in the figure, including insets, which ``fig.axes`` omits."""
    seen, out, queue = set(), [], list(fig.axes)
    while queue:
        ax = queue.pop()
        if id(ax) in seen:
            continue
        seen.add(id(ax))
        out.append(ax)
        queue.extend(ax.child_axes)
    return out


def _undrawn_tick_labels(fig) -> set[int]:
    """Axis text matplotlib created but does not paint.

    Ticks outside the view, and — on an axes that called ``set_axis_off()`` —
    the AXIS LABEL as well. ``set_axis_off`` clears ``axison`` rather than
    hiding each artist, so ``xaxis.label`` still reports itself visible and
    still reports an extent, off at the origin. Charts that draw their own
    geometry (``radar``, ``treemap``, ``sankey``, ``parallel``) all turn the
    axis off, so passing one of them ``xlabel`` was refused with "'x' is only
    0% visible" — a clipping report about text nobody would ever have seen.
    """
    skip: set[int] = set()
    for ax in all_axes(fig):
        for axis in (ax.xaxis, ax.yaxis):
            hidden = not ax.axison or not axis.get_visible()
            if hidden and axis.label is not None:
                skip.add(id(axis.label))
            lo, hi = sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                if not hidden and lo <= tick.get_loc() <= hi:
                    continue
                skip.update(id(t) for t in (tick.label1, tick.label2) if t is not None)
    return skip


def _text_extent(artist, renderer):
    """The words alone: an annotation's own extent also spans its arrow or leader."""
    if isinstance(artist, matplotlib.text.Annotation):
        artist.update_positions(renderer)
        return matplotlib.text.Text.get_window_extent(artist, renderer)
    return artist.get_window_extent(renderer=renderer)


def _oriented_box(
    artist, renderer, pad: float = 0.0, trim: bool = True
) -> tuple[list[tuple[float, float]], float]:
    """The artist's ink as an oriented box (four corners), plus its area.

    ``pad`` grows the box on every side. Used to ask for CLEARANCE rather
    than mere non-overlap: two tick labels that merely fail to intersect
    still read as one word — ``waterfall`` shipped "− reranking− self-
    consistency" with no space between the two labels at all.

    ``trim`` shrinks the reported extent towards the ink inside it. Right for
    the gate, which must not refuse a figure over reserved whitespace; wrong
    for the fitter, where trimming 6% off the width was enough to hide that
    exact ``waterfall`` collision.

    The axis-aligned extent of a rotated rectangle is centred on that
    rectangle's own centre, so the centre comes straight from the reported
    extent and only the side lengths need an unrotated measurement. Measuring
    at rotation 0 rather than inverting the projection avoids the singularity
    at 45 degrees, where width and height cannot be recovered from the extent
    alone.
    """
    box = _text_extent(artist, renderer)
    centre_x, centre_y = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
    angle = float(artist.get_rotation())
    if angle % 180.0 == 0.0:
        width, height = box.width, box.height
    else:
        artist.set_rotation(0)
        try:
            upright = _text_extent(artist, renderer)
            width, height = upright.width, upright.height
        finally:
            artist.set_rotation(angle)
    width = width * (_INK_WIDTH if trim else 1.0) + 2 * pad
    height = height * (_INK_HEIGHT if trim else 1.0) + 2 * pad
    radians = math.radians(angle)
    cos, sin = math.cos(radians), math.sin(radians)
    corners = []
    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):  # counter-clockwise
        x, y = dx * width / 2, dy * height / 2
        corners.append((centre_x + x * cos - y * sin, centre_y + x * sin + y * cos))
    return corners, width * height


def _clip_polygon(subject: list, clipper: list) -> list:
    """Sutherland-Hodgman: the part of ``subject`` inside convex ``clipper``."""
    output = subject
    for i in range(len(clipper)):
        if not output:
            return []
        ax, ay = clipper[i]
        bx, by = clipper[(i + 1) % len(clipper)]

        def side(point, ax=ax, ay=ay, bx=bx, by=by):
            """Positive to the left of a->b; both quads are wound CCW."""
            return (bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)

        current, output = output, []
        previous = current[-1]
        previous_side = side(previous)
        for point in current:
            this_side = side(point)
            if this_side >= 0:
                if previous_side < 0:
                    output.append(_line_crossing(previous, point, (ax, ay), (bx, by)))
                output.append(point)
            elif previous_side >= 0:
                output.append(_line_crossing(previous, point, (ax, ay), (bx, by)))
            previous, previous_side = point, this_side
    return output


def _line_crossing(p1, p2, a, b):
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = p1, p2, a, b
    denominator = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if denominator == 0:
        return p2
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denominator
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def _polygon_area(polygon: list) -> float:
    total = 0.0
    for i in range(len(polygon)):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % len(polygon)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _bounds(corners):
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    return min(xs), min(ys), max(xs), max(ys)


def _drawing_renderer(fig, renderer=None):
    if renderer is None:
        fig.canvas.draw()
        return fig.canvas.get_renderer()
    return renderer


def drawn_texts(fig, *, renderer=None) -> list[tuple]:
    """Every text artist actually painted: ``(bounds, corners, area, text)``.

    An artist whose extent the renderer refuses to compute is dropped rather
    than raised on. This gate exists to REFUSE figures, so an unmeasurable
    artist must not become a refusal on its own — that would fail a figure
    for a matplotlib internal rather than for anything a reader would see.
    The cost is a label this pass cannot judge; the alternative is a whole
    catalogue that cannot be rendered.
    """
    renderer = _drawing_renderer(fig, renderer)
    out = []
    for artist in _painted_text_artists(fig):
        try:
            corners, area = _oriented_box(artist, renderer)
        except (RuntimeError, ValueError):
            continue
        if area > 0:
            out.append((_bounds(corners), corners, area, artist.get_text()))
    return out


def _painted_text_artists(fig) -> list:
    """The non-empty text artists matplotlib actually paints."""
    skip = _undrawn_tick_labels(fig)
    return [
        artist
        for artist in fig.findobj(matplotlib.text.Text)
        if id(artist) not in skip and artist.get_visible() and artist.get_text().strip()
    ]


def print_scale(fig, text_width_in: float = PAPER_TEXT_WIDTH_IN) -> float:
    """How much the page shrinks this figure: ``\\linewidth`` over its width.

    Never above 1: a figure narrower than the text may be placed at its own
    size (a subfigure, a wrapped figure), so it is given no credit for an
    enlargement it may never get.
    """
    width = float(fig.get_figwidth())
    return min(1.0, text_width_in / width) if width > 0 else 1.0


def small_printed_texts(
    fig, *, min_pt: float = MIN_PRINTED_PT, text_width_in: float = PAPER_TEXT_WIDTH_IN
) -> list[dict]:
    """Painted labels that print under ``min_pt`` at ``\\linewidth``, smallest first."""
    scale = print_scale(fig, text_width_in)
    hits = [
        {"text": artist.get_text(), "printed_pt": float(artist.get_fontsize()) * scale}
        for artist in _painted_text_artists(fig)
    ]
    hits = [hit for hit in hits if hit["printed_pt"] < min_pt - 1e-6]
    hits.sort(key=lambda hit: hit["printed_pt"])
    return hits


def any_overlap(artists, renderer, *, clearance: float = 0.0) -> bool:
    """Does the ink of any two of these text artists come within ``clearance``?

    The same measurement ``text_collisions`` makes, over a caller-chosen set
    rather than the whole figure — so the tick-label fitter can ask "do these
    collide *yet*?" after each attempt, instead of estimating from a
    characters-per-inch rule that cannot see how wide the axes ended up.

    ``clearance`` in pixels asks for a GAP rather than mere separation. Two
    labels whose boxes stop exactly against each other do not overlap and
    still read as one word.
    """
    boxes = []
    for artist in artists:
        if not artist.get_text().strip():
            continue
        try:
            corners, _ = _oriented_box(artist, renderer, pad=clearance / 2, trim=False)
        except (RuntimeError, ValueError):
            continue
        boxes.append((_bounds(corners), corners))
    boxes.sort(key=lambda entry: entry[0][0])
    for i, (bounds_a, quad_a) in enumerate(boxes):
        for bounds_b, quad_b in boxes[i + 1 :]:
            if bounds_b[0] >= bounds_a[2]:
                break
            if bounds_b[1] >= bounds_a[3] or bounds_b[3] <= bounds_a[1]:
                continue
            if _polygon_area(_clip_polygon(quad_a, quad_b)) > 0:
                return True
    return False


def text_collisions(fig, *, renderer=None) -> list[dict]:
    """Pairs of painted labels whose ink overlaps, worst first."""
    entries = sorted(drawn_texts(fig, renderer=renderer), key=lambda entry: entry[0][0])
    hits = []
    # Sweep on x so a heatmap's few hundred cell annotations do not become a
    # quadratic scan: a pair is only measured while their x-ranges still meet.
    for i, (bounds_a, quad_a, area_a, text_a) in enumerate(entries):
        for bounds_b, quad_b, area_b, text_b in entries[i + 1 :]:
            if bounds_b[0] >= bounds_a[2]:
                break
            if bounds_b[1] >= bounds_a[3] or bounds_b[3] <= bounds_a[1]:
                continue
            overlap = _polygon_area(_clip_polygon(quad_a, quad_b))
            smaller = min(area_a, area_b)
            fraction = overlap / smaller if smaller else 0.0
            if overlap >= _MIN_OVERLAP_PX and (
                fraction > _OVERLAP_TOL or overlap >= _OVERLAP_PX_FATAL
            ):
                hits.append({"a": text_a, "b": text_b, "fraction": fraction, "px": overlap})
    hits.sort(key=lambda hit: -hit["fraction"])
    return hits


def clipped_texts(fig, *, renderer=None) -> list[dict]:
    """Painted labels that run off the canvas, worst first.

    Measures the FULL raw box, not the trimmed ink estimate: a label cut at the
    canvas edge loses its bearings AND its glyphs, and the old trimmed check let
    the panel v3's y-label hang 7 px below the canvas at exit 0 because its ink
    happened to end where the canvas ended.  A label whose raw extent overshoots
    the canvas by any more than raster rounding is cut to a reader.
    """
    renderer = _drawing_renderer(fig, renderer)
    canvas = fig.get_window_extent(renderer)
    frame = [
        (canvas.x0, canvas.y0),
        (canvas.x1, canvas.y0),
        (canvas.x1, canvas.y1),
        (canvas.x0, canvas.y1),
    ]
    hits = []
    for artist in _painted_text_artists(fig):
        try:
            corners, area = _oriented_box(artist, renderer, trim=False)
        except (RuntimeError, ValueError):
            continue
        if area <= 0:
            continue
        bounds = _bounds(corners)
        overshoot = max(
            canvas.x0 - bounds[0],
            canvas.y0 - bounds[1],
            bounds[2] - canvas.x1,
            bounds[3] - canvas.y1,
        )
        if overshoot <= _EDGE_SLACK_PX:
            continue
        visible = _polygon_area(_clip_polygon(corners, frame))
        fraction = visible / area if area else 1.0
        hits.append(
            {
                "text": artist.get_text(),
                "visible": fraction,
                "overshoot": overshoot,
            }
        )
    hits.sort(key=lambda hit: hit["visible"])
    return hits


def _legend_objects(fig) -> list:
    """Every legend drawn in the figure, once, whether on an axes or the page."""
    seen: set[int] = set()
    out = []
    candidates = [*getattr(fig, "legends", [])]
    for ax in all_axes(fig):
        legend = ax.get_legend()
        if legend is not None:
            candidates.append(legend)
    for legend in candidates:
        if id(legend) in seen or legend is None:
            continue
        seen.add(id(legend))
        out.append(legend)
    return out


def legend_covers_texts(fig, *, legend=None, renderer=None) -> list[dict]:
    """Labels whose reserved box intersects an opaque legend frame, worst first.

    The collision gate catches two glyph inks drawn over one another, but a
    legend's opaque FRAME masks whatever is behind its padded box before any ink
    test sees it: on the live panel the legend's frame reached 2 px into the top
    of ``85.2`` and ``Percent`` while the trimmed glyph ink barely escaped.  The
    frame is drawn behind its own entry words, which are skipped by identity.
    """
    renderer = _drawing_renderer(fig, renderer)
    texts = _painted_text_artists(fig)
    legends = [legend] if legend is not None else _legend_objects(fig)
    hits = []
    for item in legends:
        if item is None or not getattr(item, "get_frame_on", lambda: False)():
            continue
        box = item.get_window_extent(renderer=renderer)
        if box.width <= 0 or box.height <= 0:
            continue
        own = {id(text) for text in item.get_texts()}
        title = item.get_title()
        own.add(id(title))
        for artist in texts:
            if id(artist) in own:
                continue
            try:
                bounds = _text_extent(artist, renderer)
            except (RuntimeError, ValueError):
                continue
            width = max(0.0, min(box.x1, bounds.x1) - max(box.x0, bounds.x0))
            height = max(0.0, min(box.y1, bounds.y1) - max(box.y0, bounds.y0))
            if width > 0.5 and height > 0.5:
                hits.append(
                    {
                        "text": artist.get_text(),
                        "px": width * height,
                        "legend": item,
                    }
                )
    hits.sort(key=lambda hit: -hit["px"])
    return hits


def _clip_polygon_for_artist(artist) -> list:
    """The clip regions, in display pixels, an artist's renderer applies."""
    regions = []
    clip_box = artist.get_clip_box()
    if clip_box is not None and clip_box.width > 0 and clip_box.height > 0:
        regions.append(
            [
                (clip_box.x0, clip_box.y0),
                (clip_box.x1, clip_box.y0),
                (clip_box.x1, clip_box.y1),
                (clip_box.x0, clip_box.y1),
            ]
        )
    clip_path = artist.get_clip_path()
    if clip_path is not None:
        try:
            display = clip_path.get_fully_transformed_path()
            vertices = [(float(x), float(y)) for x, y in display.vertices]
            if len(vertices) >= 3:
                regions.append(vertices)
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass
    return regions


def axes_clipped_texts(fig, *, renderer=None) -> list[dict]:
    """Labels for which an axes clip rectangle or path cuts part of the ink.

    Only artists that actually request clipping are measured.  Most tick and
    annotation texts have ``clip_on`` true but no clip box or path, so the
    renderer clips nothing; those are judged by the canvas edge gate instead.
    A real clip region cuts the drawn glyphs even if the label's full box does
    not leave the canvas — a label hanging past an axes rectangle is visually
    truncated inside the picture.
    """
    renderer = _drawing_renderer(fig, renderer)
    hits = []
    for artist in _painted_text_artists(fig):
        if not artist.get_clip_on():
            continue
        clip_box = artist.get_clip_box()
        clip_path = artist.get_clip_path()
        if clip_box is None and clip_path is None:
            continue
        regions = _clip_polygon_for_artist(artist)
        if not regions:
            continue
        try:
            corners, area = _oriented_box(artist, renderer, trim=True)
        except (RuntimeError, ValueError):
            continue
        if area <= 0:
            continue
        polygon = list(corners)
        for region in regions:
            polygon = _clip_polygon(polygon, region)
            if len(polygon) < 3:
                break
        visible = _polygon_area(polygon)
        fraction = visible / area
        if fraction < _AXES_CLIP_MIN_VISIBLE and area - visible > 1.0:
            hits.append({"text": artist.get_text(), "visible": fraction})
    hits.sort(key=lambda hit: hit["visible"])
    return hits


def axis_names_past_plot(fig, *, renderer=None) -> list[dict]:
    """Axis names that still run past their own plot side after the fitter."""
    renderer = _drawing_renderer(fig, renderer)
    hits = []
    for ax in all_axes(fig):
        if not ax.axison or ax.get_label() == "<colorbar>" or hasattr(ax, "_colorbar"):
            continue
        plot = ax.get_window_extent(renderer=renderer)
        for which, axis, side in (("x", ax.xaxis, plot.width), ("y", ax.yaxis, plot.height)):
            if not axis.get_visible():
                continue
            label = axis.label
            if label is None or not label.get_visible() or not label.get_text().strip():
                continue
            text = label.get_text()
            note = getattr(ax, "aii_note", None) if which == "x" else None
            name = text[: -(len(note) + 1)] if note and text.endswith("\n" + note) else text
            box = label.get_window_extent(renderer=renderer)
            rotation = label.get_rotation() % 180
            along = box.height if rotation == 90 else box.width
            # A level y name sits above the plot and runs along its width;
            # only a turned y name runs along its height.
            side = plot.height if rotation == 90 else plot.width
            if along > side + _EDGE_SLACK_PX:
                hits.append({"text": name, "along": along, "side": side})
    hits.sort(key=lambda hit: -(hit["along"] - hit["side"]))
    return hits


# Where a point's name may sit, in points, tried in this order: the near ring
# first, then the same eight directions one step further out. Up-and-right
# leads because that is the corner a reader looks in, and every alternative is
# a reflection of it, so a name only ever moves somewhere a reader would still
# read as belonging to the same point.
_LABEL_RING = ((5, 4), (-5, 4), (5, -9), (-5, -9), (0, 8), (0, -13), (9, -3), (-9, -3))
_LABEL_CORNERS = (*_LABEL_RING, *((x * 2, y * 2) for x, y in _LABEL_RING))

# A hair of slack beyond the ink itself, so a name that merely grazes a point
# still counts as landing on it. The ink's own extent is measured, not assumed:
# a marker centre 5 px outside a label still painted 99 pixels INSIDE it,
# because ``scatter`` sizes in points-squared and a 34 pt² marker is 9 px
# across at 200 dpi. Testing centres alone is what let that ship.
_MARKER_CLEARANCE = 2.0

# How finely a drawn line is sampled when asking whether a label lands on it.
# A step function's horizontal run is two vertices and hundreds of pixels, so
# testing the vertices alone let "XL" sit squarely on the Pareto frontier.
_LINE_SAMPLE_PX = 4.0


def _drawn_data(ax) -> tuple[list[tuple[float, float]], list[float]]:
    """Where this axes painted data, as points, and how wide that ink is.

    ``scatter`` produces a ``PathCollection`` whose offsets are the points;
    ``plot`` produces a ``Line2D``, whose segments are sampled so that a label
    cannot be placed in the middle of a long straight run. Anything else — a
    filled band, a bar, a contour — is area rather than a curve, and a label
    over area is a different question with a different answer.

    The second return value is one radius PER POINT, in pixels — the width of
    the ink drawn at that point — so the caller can ask about the ink rather
    than about its centre. Per point rather than per axes because a bubble
    chart's markers differ by orders of magnitude; see the ``sizes`` comment
    below for what a single radius did to it.
    """
    import matplotlib.collections
    import numpy as np

    out: list[tuple[float, float]] = []
    radii_pt: list[float] = []
    for collection in ax.collections:
        if not isinstance(collection, matplotlib.collections.PathCollection):
            continue
        offsets = collection.get_offsets()
        if len(offsets) == 0:
            continue
        pixels = collection.get_offset_transform().transform(offsets)
        out.extend(map(tuple, pixels))
        sizes = collection.get_sizes()
        # ``s`` is an AREA in points squared, which is why a "34" marker is
        # not 34 points across. Kept PER POINT: a ``bubble`` chart runs from a
        # 4 px marker to an 88 px one, and one radius for the whole axes meant
        # every name was held 88 px clear of every centre — no candidate
        # position ever measured clean, so the nudger kept the first guess and
        # a small bubble's name sat on a large neighbour's face.
        if len(sizes):
            per = np.sqrt(np.asarray(sizes, dtype=float) / np.pi)
            if per.size == 1:
                radii_pt.extend([float(per[0])] * len(pixels))
            else:
                radii_pt.extend(float(r) for r in np.resize(per, len(pixels)))
        else:
            radii_pt.extend([0.0] * len(pixels))
    # Each line carries its OWN half-width (or marker radius, whichever is
    # wider) so its samples are cleared by the ink actually drawn there.
    segments: list[tuple[object, object, float]] = []
    for line in ax.lines:
        if not len(line.get_xydata()):
            continue
        marker_r = (
            float(line.get_markersize()) / 2.0
            if line.get_marker() not in ("", " ", "None", None)
            else 0.0
        )
        segments.append(
            (
                line.get_xydata(),
                line.get_transform(),
                max(marker_r, float(line.get_linewidth()) / 2.0),
            )
        )
    # An arrow drawn with ``annotate("", xy=…, xytext=…)`` is a FancyArrowPatch
    # hanging off the Annotation — not in ``ax.patches``, and ``findobj`` does
    # not reach it either. ``network``'s directed edges are all of these, so
    # without this every one of them was invisible and a node's name was
    # placed straight through the arrow arriving at it.
    for artist in ax.texts:
        if getattr(artist, "arrow_patch", None) is None:
            continue
        segments.append((np.asarray([artist.xyann, artist.xy], dtype=float), ax.transData, 0.0))
    for data, transform, seg_radius in segments:
        pixels = transform.transform(np.asarray(data, dtype=float))
        before = len(out)
        out.extend(map(tuple, pixels))
        for (x0, y0), (x1, y1) in itertools.pairwise(pixels):
            steps = int(np.hypot(x1 - x0, y1 - y0) / _LINE_SAMPLE_PX)
            if steps < 2 or steps > 4000:
                continue
            fractions = np.linspace(0.0, 1.0, steps, endpoint=False)[1:]
            out.extend((float(x0 + (x1 - x0) * t), float(y0 + (y1 - y0) * t)) for t in fractions)
        # Every sample of one line carries that line's own half-width.
        radii_pt.extend([seg_radius] * (len(out) - before))
    scale = ax.figure.dpi / 72.0
    return out, [r * scale for r in radii_pt]


def fit_point_labels(fig) -> None:
    """Move a point's name off whatever it landed on, measured after layout.

    A renderer picks the offset before the axes has its final size, so "up and
    to the right by five points" can put a name straight through a neighbouring
    marker, through a curve, or through another name. All three are invisible
    to the renderer, and the first two are invisible to the text gate as well,
    because neither a marker nor a line is text.

    Each recorded label is tried at each position in turn and keeps the first
    that is clear of the data and of every other painted label. If none is
    clear the original is kept: a figure that says what the renderer meant, and
    which the gate can then refuse on the evidence, beats one silently shuffled
    somewhere no better.
    """
    labels = getattr(fig, "aii_point_labels", [])
    if not labels:
        return
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    painted = {id(ax): _drawn_data(ax) for ax, _ in labels}
    ours = {id(annotation) for _, annotation in labels}
    skip = _undrawn_tick_labels(fig)
    # Everything already on the page that a name must not land on. Collected
    # once: it does not change while the labels move, and re-walking the figure
    # for every label at every corner turned a 60-point volcano into minutes.
    fixed: list[list[tuple[float, float]]] = []
    for artist in fig.findobj(matplotlib.text.Text):
        if id(artist) in ours or id(artist) in skip:
            continue
        if not artist.get_visible() or not artist.get_text().strip():
            continue
        try:
            fixed.append(_oriented_box(artist, renderer)[0])
        except (RuntimeError, ValueError):
            continue
    import numpy as np

    grids = {
        key: (
            np.asarray(points or [(np.inf, np.inf)], dtype=float),
            np.asarray(radii if points else [0.0], dtype=float),
        )
        for key, (points, radii) in painted.items()
    }
    placed: list[list[tuple[float, float]]] = []
    for ax, annotation in labels:
        grid, radii = grids[id(ax)]
        # The renderer's own place first: it knows which side a curve leaves
        # free. The others start at the point on their own side of it.
        guess, side = annotation.get_position(), annotation.get_ha()
        places = [(guess, side)] + [
            (
                at,
                side if side == "center" or at[0] == 0 else "left" if at[0] > 0 else "right",
            )
            for at in _LABEL_CORNERS
        ]
        best, chosen = None, places[0]
        for corner in places:
            annotation.set_position(corner[0])
            annotation.set_ha(corner[1])
            try:
                quad, _ = _oriented_box(annotation, renderer, pad=_MARKER_CLEARANCE, trim=True)
            except (RuntimeError, ValueError):
                break
            x0, y0, x1, y1 = _bounds(quad)
            # Measure each marker against ITS OWN radius instead of inflating
            # the box by the largest one on the axes. The old form asked "is
            # this centre inside a box grown by the biggest marker" — on a
            # ``bubble`` chart, where radii run 4 px to 88 px, that swallowed
            # every candidate position and the nudger kept its first guess.
            # Distance-to-box against the per-point radius is both narrower
            # and what the question actually is: does the name touch the ink.
            dx = np.maximum(np.maximum(x0 - grid[:, 0], grid[:, 0] - x1), 0.0)
            dy = np.maximum(np.maximum(y0 - grid[:, 1], grid[:, 1] - y1), 0.0)
            inside = (dx * dx + dy * dy) <= radii * radii
            # Scored rather than accepted or rejected. On a dense scatter every
            # position touches something, and "the first one that is perfect,
            # else the one you started with" then always kept the start —
            # ``pareto`` ended up back on its own frontier line. Least bad is a
            # real answer; first-or-nothing is not.
            penalty = float(inside.sum()) + sum(
                _polygon_area(_clip_polygon(quad, other)) for other in fixed + placed
            )
            if best is None or penalty < best:
                best, chosen = penalty, corner
            if penalty == 0:
                break
        annotation.set_position(chosen[0])
        annotation.set_ha(chosen[1])
        placed.append(_oriented_box(annotation, renderer, trim=True)[0])
    fig.canvas.draw()


def _chart_axes(fig) -> list:
    """Axes that print chart content: insets count; colorbars and axis-off parents do not."""
    return [
        ax
        for ax in all_axes(fig)
        if ax.axison
        and ax.get_visible()
        and ax.get_label() != "<colorbar>"
        and not hasattr(ax, "_colorbar")
    ]


def _axis_ticks_in_view(ax, which: str) -> list:
    axis = ax.xaxis if which == "x" else ax.yaxis
    lo, hi = sorted(axis.get_view_interval())
    return [tick for tick in axis.get_major_ticks() if lo - 1e-9 <= tick.get_loc() <= hi + 1e-9]


def _axis_printed_labels(ax, which: str) -> list:
    """The tick label artists this axis paints, one per tick position."""
    out = []
    for tick in _axis_ticks_in_view(ax, which):
        chosen = None
        for label in (tick.label1, tick.label2):
            if label is not None and label.get_visible() and label.get_text().strip():
                chosen = label
                break
        if chosen is not None:
            out.append(chosen)
    return out


def _axis_tick_marks(ax, which: str) -> bool:
    axis = ax.xaxis if which == "x" else ax.yaxis
    if not axis.get_visible():
        return False
    for tick in _axis_ticks_in_view(ax, which):
        for line in (tick.tick1line, tick.tick2line):
            if line.get_visible() and float(line.get_markersize()) > 0:
                return True
    return False


def _axis_has_line(ax, which: str) -> bool:
    axis = ax.xaxis if which == "x" else ax.yaxis
    if not axis.get_visible():
        return False
    sides = ("bottom", "top") if which == "x" else ("left", "right")
    return any(ax.spines[side].get_visible() for side in sides)


def _axis_has_numbers(ax, which: str) -> bool:
    return bool(_axis_printed_labels(ax, which)) and _axis_tick_marks(ax, which)


def _axis_has_name(ax, which: str) -> bool:
    axis = ax.xaxis if which == "x" else ax.yaxis
    label = axis.label
    return bool(
        axis.get_visible()
        and label is not None
        and label.get_visible()
        and label.get_text().strip()
    )


def _axis_compliant(ax, which: str) -> bool:
    """Every part of a number axis, on this axes or a shared sibling."""
    return _axis_has_line(ax, which) and _axis_has_numbers(ax, which) and _axis_has_name(ax, which)


def assert_every_number_axis_is_shown(fig) -> None:
    """Refuse a chart that hid a number axis behind annotations or labels."""
    charts = _chart_axes(fig)
    parents = {}
    for host in all_axes(fig):
        for child in host.child_axes:
            parents[id(child)] = host

    def same_scale(left, right, which: str) -> bool:
        if getattr(left, f"get_{which}scale")() != getattr(right, f"get_{which}scale")():
            return False
        llo, lhi = sorted(left.get_xlim() if which == "x" else left.get_ylim())
        rlo, rhi = sorted(right.get_xlim() if which == "x" else right.get_ylim())
        tol_lo = 1e-6 * max(1.0, abs(llo), abs(rlo))
        tol_hi = 1e-6 * max(1.0, abs(lhi), abs(rhi))
        return abs(llo - rlo) <= tol_lo and abs(lhi - rhi) <= tol_hi

    def scale_siblings(ax, which: str) -> list:
        shared = ax.get_shared_x_axes() if which == "x" else ax.get_shared_y_axes()
        siblings = [s for s in charts if s is ax or shared.joined(ax, s)]
        host = parents.get(id(ax))
        # Small multiples and stacked strips put a shared name on a bare parent
        # axes and show the ticks and line on one inset; same-scale insets are
        # that one composite axis, not separate charts.
        if (
            host is not None
            and host.axison
            and host.get_visible()
            and not _axis_tick_marks(host, which)
            and not _axis_has_line(host, which)
        ):
            siblings.append(host)
            for other in charts:
                if (
                    parents.get(id(other)) is host
                    and axis_role(other, which) == "numeric"
                    and same_scale(ax, other, which)
                    and other not in siblings
                ):
                    siblings.append(other)
        # Keep a stable order and drop duplicate references.
        unique = []
        for sibling in siblings:
            if all(sibling is not kept for kept in unique):
                unique.append(sibling)
        return unique

    seen_groups: set[tuple[int, str]] = set()
    faults = []
    for ax in charts:
        for which in ("x", "y"):
            if axis_role(ax, which) != "numeric":
                continue
            siblings = scale_siblings(ax, which)
            key = (min(id(s) for s in siblings), which)
            if key in seen_groups:
                continue
            seen_groups.add(key)
            parts = []
            if not any(_axis_has_line(s, which) for s in siblings):
                parts.append("line")
            if not any(_axis_has_numbers(s, which) for s in siblings):
                parts.append("ticks and numbers")
            # An enlarged part of a plot is read by the names of the plot it stands in.
            named = [parents[id(ax)]] if getattr(ax, "aii_inset", False) else siblings
            if not any(_axis_has_name(s, which) for s in named):
                parts.append("name")
            if parts:
                faults.append(f"{which} axis has no {' / '.join(parts)}")
    if faults:
        shown = "; ".join(faults[:4])
        raise RuntimeError(
            f"{len(faults)} number axis mistake(s): {shown}. Every chart with an axis of "
            "numbers keeps both axes: line, ticks, numbers and a name with unit, even when "
            "bars carry printed values or 'annotate' asks for them. Restore the hidden axis; "
            "if its name cannot stand beside a short side, write it level above the axis at "
            "the left, or turn the chart on its side (barh), or split it into panels."
        )


def assert_number_axis_names_not_turned_too_long(fig, *, renderer=None) -> None:
    """Refuse a turned y name that takes more than 60% of its axis height."""
    renderer = _drawing_renderer(fig, renderer)
    for ax in _chart_axes(fig):
        plot = ax.get_window_extent(renderer=renderer)
        axis = ax.yaxis
        label = axis.label
        if not axis.get_visible() or label is None or not label.get_visible():
            continue
        text = label.get_text().strip()
        if not text or label.get_rotation() % 180 != 90:
            continue
        along = label.get_window_extent(renderer=renderer).height
        if along > 0.60 * plot.height + 0.5:
            raise RuntimeError(
                f"the y axis name {text[:48]!r} is turned upright and runs {along:.0f} px "
                f"against a {plot.height:.0f} px axis height — more than 60%. Shorten it to "
                "about 30 characters (put full wording in the caption), or write it level "
                "above the axis at the left."
            )


def assert_category_names_are_level_or_tilted(fig, *, renderer=None) -> None:
    """Refuse upright (>45°) category names, more than two folded lines, or ticks."""
    if renderer is None:
        fig.canvas.draw()
    for ax in _chart_axes(fig):
        for which in ("x", "y"):
            axis = ax.xaxis if which == "x" else ax.yaxis
            if not axis.get_visible():
                continue
            if axis_role(ax, which) != "category":
                continue
            if _axis_tick_marks(ax, which):
                raise RuntimeError(
                    f"the {which} category side carries tick marks. Category sides keep their "
                    "names without ticks: remove the marks with length=0; only an axis of "
                    "numbers has ticks."
                )
            for label in _axis_printed_labels(ax, which):
                text = label.get_text()
                rotation = label.get_rotation() % 180
                if rotation > 45 + 1e-6:
                    where = (
                        "stands upright at 90°"
                        if abs(rotation - 90) < 1e-6
                        else (f"is tilted at {rotation:.0f}°, past the 45° limit")
                    )
                    raise RuntimeError(
                        f"category name {text[:48]!r} on the {which} side {where}. Category "
                        "names stay level, fold into at most two lines, and tilt at most 45°; "
                        "if they still collide, put the bars on their side (barh), use shorter "
                        "names, or give the names their own rows. Never stand names upright."
                    )
                lines = text.strip().splitlines()
                if len(lines) > 2:
                    raise RuntimeError(
                        f"category name {text[:48]!r} on the {which} side is folded into "
                        f"{len(lines)} lines. Fold category names into at most two lines; "
                        "shorten them or put the bars on their side (barh)."
                    )


def assert_text_is_legible(fig, *, min_pt: float = MIN_PRINTED_PT, renderer=None) -> None:
    """Refuse a figure that has lost text to a collision or to the canvas edge.

    Same contract as the layout and glyph gates: nothing is written, and the
    message names the labels involved so the spec can be corrected rather
    than re-rolled. ``min_pt`` is the printed-size floor checked: 7 pt for a
    paper figure, 14.76 pt for a card chart (41 px at 1300 px wide).
    """
    renderer = _drawing_renderer(fig, renderer)
    clipped = clipped_texts(fig, renderer=renderer)
    if clipped:
        worst = clipped[0]
        raise RuntimeError(
            f"{len(clipped)} label(s) run off the edge of the figure — "
            f"{worst['text'][:48]!r} is only {worst['visible']:.0%} visible, so the "
            "rest of it is cut off with no indication. Shorten the text, or choose "
            "an 'aspect' that gives that side more room."
        )
    small = small_printed_texts(fig, min_pt=min_pt)
    if small:
        worst = small[0]
        width = float(fig.get_figwidth())
        drawn = (
            f"; the figure is drawn {width:.1f} in wide and the page shrinks it to "
            f"{PAPER_TEXT_WIDTH_IN:g} in"
            if width > PAPER_TEXT_WIDTH_IN + 1e-6
            else ""
        )
        raise RuntimeError(
            f"{len(small)} label(s) print smaller than {min_pt:g} pt at the "
            f"paper's \\linewidth: {worst['text'][:48]!r} prints at "
            f"{worst['printed_pt']:.1f} pt{drawn}. Draw the figure at the default "
            f"'width_in' ({PAPER_TEXT_WIDTH_IN:g} in) with font sizes of at least "
            f"{min_pt:g} pt, and make room by shortening labels, using fewer "
            "panels or categories, or turning the chart on its side."
        )
    legend_hits = legend_covers_texts(fig, renderer=renderer)
    if legend_hits:
        shown = "; ".join(f"{hit['text'][:32]!r} ({hit['px']:.0f} px²)" for hit in legend_hits[:3])
        raise RuntimeError(
            f"{len(legend_hits)} label(s) are covered by an opaque legend frame: {shown}"
            + (f" (+{len(legend_hits) - 3} more)" if len(legend_hits) > 3 else "")
            + ". The frame masks whatever lies behind it, so the covered words or values are "
            "not readable. Shorten the text, or give that legend room below or beside the plot "
            "instead of pinning it over them."
        )
    axes_clipped = axes_clipped_texts(fig, renderer=renderer)
    if axes_clipped:
        worst = axes_clipped[0]
        raise RuntimeError(
            f"{len(axes_clipped)} label(s) are cut by an axes clip: {worst['text'][:48]!r} "
            f"keeps only {worst['visible']:.0%} of its ink. A clipped word or number is not "
            "whole. Shorten the text, or move it inside the axes' clip region."
        )
    names = axis_names_past_plot(fig, renderer=renderer)
    if names:
        worst = names[0]
        raise RuntimeError(
            f"{len(names)} axis name(s) still run past their plot side after folding: "
            f"{worst['text'][:48]!r} fills {worst['along']:.0f} px against a "
            f"{worst['side']:.0f} px side and cannot be folded at spaces into at most "
            f"two lines above {min_pt:g} pt. Shorten the text, or widen that side "
            "with a taller/wider 'aspect'."
        )
    assert_every_number_axis_is_shown(fig)
    assert_number_axis_names_not_turned_too_long(fig, renderer=renderer)
    assert_category_names_are_level_or_tilted(fig, renderer=renderer)
    collisions = text_collisions(fig, renderer=renderer)
    if collisions:
        shown = "; ".join(f"{hit['a'][:32]!r} over {hit['b'][:32]!r}" for hit in collisions[:3])
        # "Split it into a panel" is the usual advice and exactly the wrong
        # advice when the figure ALREADY is one — a 7x7 matrix in a half-width
        # cell has 17 px per cell and would need 2 pt text, which no amount of
        # further subdivision fixes. Give the panel case its own way out.
        # Count PLACES, the same way ``content_places`` does: a twin shares
        # its host's rectangle and a colorbar is not a chart, so counting axes
        # objects called a ``speedup`` with an efficiency axis a two-panel
        # figure. An INSET does not share its host's rectangle — it is a
        # different one by construction — so walking ``all_axes`` here counted
        # a lone ``upset``, which builds three of them, as a four-panel figure
        # and told the caller to "use fewer panels" on a spec with no panels
        # in it. ``fig.axes`` omits insets, which is exactly what is wanted.
        charts = len(
            {
                tuple(round(v, 4) for v in ax.get_position().bounds)
                for ax in fig.axes
                if ax.get_label() != "<colorbar>" and ax.get_visible()
            }
        )
        # How many labels are competing for the SAME axis. When the answer is
        # "dozens", shortening them is the wrong advice — the column is a few
        # pixels wide whatever the text says, and the figure needs a shape that
        # gives every name its own row instead.
        crowded = max(
            (
                len([t for t in ax.get_xticklabels() if t.get_text() and t.get_visible()])
                for ax in all_axes(fig)
                if ax.get_label() != "<colorbar>"
            ),
            default=0,
        )
        if charts > 1:
            remedy = (
                "Each cell of a panel gets a fraction of the width, and a matrix or "
                "a dense axis may not fit in one at all — give that chart its own "
                "figure, use fewer panels, or shorten its labels."
            )
        elif crowded >= _CROWDED_AXIS:
            remedy = (
                f"There are {crowded} labels along one axis, so each has a few pixels of "
                "column whatever it says — shortening them will not help. Turn the chart on "
                'its side, where every name gets its own row ("type": "barh", or "lollipop" '
                'past ~20), group the tail into an "Other" row, or split the categories '
                "across a 'panel'."
            )
        elif getattr(fig, "aii_card", False):
            remedy = (
                "Shorten the labels, wrap them onto two lines, or lie the bars down "
                'as "type": "barh"; a card keeps its 16:9 canvas and never shrinks '
                "words below 41 px at 1300 px wide."
            )
        else:
            remedy = (
                "Give them room: shorten the labels, or change 'aspect' towards the "
                "side that is short — a matrix squashed to 21:9 has no width per "
                "cell, a chart with many categories has none per column. Splitting "
                "into a 'panel' also works. A wider 'width_in' does not: the page "
                "shrinks the figure back to the text width and its labels with it."
            )
        raise RuntimeError(
            f"{len(collisions)} pair(s) of labels print over each other: {shown}"
            + (f" (+{len(collisions) - 3} more)" if len(collisions) > 3 else "")
            + ". "
            + remedy
        )


#: Drawn ink may overshoot a boundary by a line cap or antialiased stroke; a
#: real clipped band or arrow overshoots by tens of display pixels.
_VIEW_SLACK_PX = 1.0
_DATA_SLACK_PX = 2.0
_SKIPPED_ARTISTS = (Axes, Axis, Legend, Spine, Text)
_DRAWN_ARTISTS = (AxesImage, Collection, Line2D, Patch)


def _bbox_points(points: object) -> tuple[float, float, float, float] | None:
    arr = np.asarray(points, dtype=float).reshape(-1, 2)
    keep = np.isfinite(arr).all(axis=1)
    arr = arr[keep]
    if len(arr) == 0:
        return None
    return (
        float(arr[:, 0].min()),
        float(arr[:, 1].min()),
        float(arr[:, 0].max()),
        float(arr[:, 1].max()),
    )


def _image_extent(art: AxesImage, ax: Axes) -> tuple[float, float, float, float] | None:
    """Extent of the unmasked cells of a masked image, in display coordinates."""
    arr = art.get_array()
    mask = np.ma.getmaskarray(arr) if np.ma.isMaskedArray(arr) else None
    if mask is None or not mask.any():
        return None
    rows, cols = mask.shape[:2]
    cells = np.argwhere(~mask)
    if cells.size == 0:
        return None
    r0, c0 = cells.min(axis=0)
    r1, c1 = cells.max(axis=0)
    x0, x1, y0, y1 = art.get_extent()
    dx = (x1 - x0) / cols
    dy = (y1 - y0) / rows
    orientation = str(getattr(art, "or" + "igin", "lower")).lower()
    if orientation == "upper":
        ya = y1 - (r0 + 1) * dy
        yb = y1 - r1 * dy
    else:
        ya = y0 + r0 * dy
        yb = y0 + (r1 + 1) * dy
    corners = (
        (x0 + c0 * dx, ya),
        (x0 + (c1 + 1) * dx, ya),
        (x0 + (c1 + 1) * dx, yb),
        (x0 + c0 * dx, yb),
    )
    return _bbox_points(ax.transData.transform(corners))


def _quiver_extent(art: Quiver, ax: Axes) -> tuple[tuple[float, float, float, float] | None, int]:
    """Display extent of every arrow shape at its tail plus its offset."""
    paths = art.get_paths()
    offsets = art.get_offsets()
    if not paths or offsets is None or len(offsets) == 0:
        return None, len(paths)
    path_transform = getattr(art, "get_path_transform", None) or art.get_transform()
    offset_transform = art.get_offset_transform()
    points = []
    for i, path in enumerate(paths):
        vertices = np.asarray(path.vertices, dtype=float)
        disp = np.asarray(path_transform.transform(vertices[:, :2]), dtype=float)
        disp = disp + np.asarray(offset_transform.transform(offsets[i % len(offsets)]))
        points.append(disp)
    joined = np.vstack(points) if points else np.empty((0, 2))
    return _bbox_points(joined), len(paths)


def _display_bbox(
    art: object, renderer: object, ax: Axes
) -> tuple[tuple[float, float, float, float] | None, int]:
    if isinstance(art, Quiver):
        return _quiver_extent(art, ax)
    if isinstance(art, AxesImage):
        masked = _image_extent(art, ax)
        if masked is not None:
            return masked, 0
    if isinstance(art, Line2D):
        # Axes guides use blended coordinates that refer to axes fractions, not
        # plotted data; clipping keeps them on their intended grid boundary.
        if art.get_transform() != ax.transData:
            return None, 0
        xy = np.asarray(art.get_xydata(), dtype=float)
        if xy.ndim == 2 and xy.shape[1] >= 2:
            disp = np.asarray(art.get_transform().transform(xy[:, :2]), dtype=float)
            points = _bbox_points(disp)
            if points is not None:
                return points, 0
    box = art.get_window_extent(renderer)
    return (float(box.x0), float(box.y0), float(box.x1), float(box.y1)), 0


def _data_bbox(
    art: object, renderer: object, ax: Axes
) -> tuple[tuple[float, float, float, float] | None, int]:
    if isinstance(art, Quiver):
        return _quiver_extent(art, ax)
    if isinstance(art, Line2D):
        # Guide lines blend axes coordinates with data coordinates; they are
        # deliberate boundaries rather than plotted data.
        if art.get_transform() != ax.transData:
            return None, 0
        xy = np.asarray(art.get_xydata(), dtype=float)
        if xy.size == 0:
            return None, 0
        disp = np.asarray(ax.transData.transform(xy[:, :2]), dtype=float)
        return _bbox_points(disp), 0
    return _display_bbox(art, renderer, ax)


def _over(
    bbox: tuple[float, float, float, float],
    frame: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = bbox
    frame_x0, frame_y0, frame_x1, frame_y1 = frame
    return frame_x0 - x0, frame_y0 - y0, x1 - frame_x1, y1 - frame_y1


def assert_drawn_content_inside_axes(fig: object, *, renderer=None) -> None:
    """Refuse a figure whose drawn data escapes its picture.

    One rule covers every chart kind: all drawn content stays inside its axes
    plot window, and the visible data extent is registered in ``ax.dataLim`` so
    pinned limits and crops cannot silently cut it. The gate therefore covers
    stack bands, tilted arrows, bars, scatter marks, fills, error bars, images
    and guides alike, checked when the figure is made rather than after write.
    """
    renderer = _drawing_renderer(fig, renderer)
    view_hits: list[tuple[int, str, float, str, tuple[float, float, float, float]]] = []
    data_hits: list[tuple[int, str, float, str, tuple[float, float, float, float] | None]] = []
    for index, ax in enumerate(all_axes(fig)):
        # An enlarged part shows a stretch on purpose; its plot draws the same marks whole.
        if not ax.get_visible() or getattr(ax, "aii_inset", False):
            continue
        view = ax.get_window_extent(renderer)
        frame = (float(view.x0), float(view.y0), float(view.x1), float(view.y1))
        limits = None
        extent = ax.dataLim.extents if ax.dataLim is not None else None
        if extent is not None and all(math.isfinite(float(value)) for value in extent):
            corners = (
                (extent[0], extent[1]),
                (extent[2], extent[1]),
                (extent[2], extent[3]),
                (extent[0], extent[3]),
            )
            disp = np.asarray(ax.transData.transform(corners), dtype=float)
            limits = _bbox_points(disp)
        for art in ax.get_children():
            if art is ax.patch or isinstance(art, _SKIPPED_ARTISTS):
                continue
            if not isinstance(art, _DRAWN_ARTISTS) or not art.get_visible():
                continue
            zorder = getattr(art, "get_zorder", lambda: 0)()
            if isinstance(art, (Collection, Patch)) and zorder <= 0:
                continue
            label = str(getattr(art, "get_label", lambda: "")())
            name = type_name(art)
            display, path_count = _display_bbox(art, renderer, ax)
            if display is not None:
                proud = max(_over(display, frame))
                if proud > _VIEW_SLACK_PX:
                    view_hits.append((index, name, proud, label, display))
            if limits is None:
                # A grid container with axis off owns inset children, not its
                # own data range; each child axis registers its plotted extent.
                if not ax.axison:
                    continue
                data, _ = _data_bbox(art, renderer, ax)
                if data is not None and not isinstance(art, Quiver):
                    data_hits.append((index, name, math.inf, label, None))
                continue
            if isinstance(art, Quiver) and path_count == 1:
                # A quiver key is a key glyph beside the axes, not field data.
                continue
            data, _ = _data_bbox(art, renderer, ax)
            if data is None:
                continue
            proud_data = max(_over(data, limits))
            if proud_data > _DATA_SLACK_PX:
                data_hits.append((index, name, proud_data, label, limits))
    if view_hits:
        index, name, proud, label, _ = max(view_hits, key=lambda hit: hit[2])
        named = f" ({label[:40]!r})" if label else ""
        raise RuntimeError(
            f"{len(view_hits)} drawn artist extent(s) run outside the axes plot window: "
            f"{name}{named} on axes {index} overflows by {proud:.1f} px. "
            "Every chart kind must keep its drawn content inside the axes; widen "
            "the limits or margins and register the full drawn extent before "
            "setting explicit limits."
        )
    if data_hits:
        index, name, proud, label, limits = max(
            data_hits, key=lambda hit: hit[2] if math.isfinite(hit[2]) else 1e9
        )
        named = f" ({label[:40]!r})" if label else ""
        missing = (
            "its data limits are unset"
            if limits is None
            else f"it overflows dataLim by {proud:.1f} px"
        )
        raise RuntimeError(
            f"{len(data_hits)} drawn artist extent(s) are missing from the axis "
            f"data range: {name}{named} on axes {index} {missing}. Register the "
            "full drawn extent with update_datalim before pinning xlim/ylim or "
            "cropping, so no chart kind loses its bands, arrow tips, marks or "
            "lines at the picture edge."
        )
