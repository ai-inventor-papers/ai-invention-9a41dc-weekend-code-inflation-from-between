"""House style for generated paper figures.

One place decides what every chart looks like, so a paper's figures are a set
rather than a collection. The choices here are the ones that a bake-off
across matplotlib, seaborn, plotly, altair, bokeh, Lets-Plot, pygal,
PGFPlots and ultraplot showed actually separate publication-ready output
from almost-ready output:

* **Constrained layout, always.** The single most common defect in the
  bake-off was a clipped axis label — the y-label sheared off at the left
  edge because the figure was sized before the label was measured. It
  happened to seaborn and plotly renders that were otherwise flawless.
  ``layout="constrained"`` measures first, so it cannot happen.

* **Colourblind-safe by default.** Deuteranopia affects ~8% of men; a
  red/green series pair is unreadable to a chunk of any audience. The
  palette below is seaborn's ``colorblind`` set. Measured under the standard
  dichromacy simulation, the closest pair is ΔE*ab 14.0 under protanopia and
  10.3 under deuteranopia — comfortably apart, against a just-noticeable
  difference of ~1. Two limits, both measured rather than assumed, and both
  left alone deliberately:

  - Violet and tan (4th and 5th) sit ΔE 3.3 apart under TRITANOPIA, which
    is ~1 in 10,000 and blue-yellow. Re-picking them would cost separation
    under the two common forms.
  - GREYSCALE separates the first THREE series (ΔL* ≥ 8.1) and no more:
    past that the lightnesses cluster in a 57-70 band, and violet against
    grey is ΔL* 0.3 — the same shade in print. No reordering fixes that,
    and spreading the lightnesses out would cost the CVD separations above.
    So line and point series get a second and third channel by default:
    every series has its own marker shape and dash pattern
    (:func:`series_marks`), and past eight, where the colour itself
    repeats, those are what tell the series apart.

  ``test_data_fig_palette`` measures all of this rather than trusting the
  palette's name.

* **The paper's own typeface, at the caption's size.** The paper is
  ``\\documentclass[11pt,letterpaper]{article}`` with 1 in margins and no font
  package (the aii-paper-to-latex skill's setup), so its captions are
  Computer Modern Roman at 10.95 pt and a figure is placed at
  ``\\linewidth`` = 6.5 in. Figures are drawn 6.5 in wide in CMU Serif, the
  TrueType Computer Modern, with mathtext in ``cm``: printed at 100%, an
  11 pt axis label is the caption's type at the caption's size.
  ``test_figure_text_is_set_in_the_caption_font_at_the_caption_size`` pins
  these constants to the template, so the two cannot drift apart.

* **No chartjunk.** No 3D bars or surfaces, no gradients, no shadows, no
  coloured plot background, no heavy gridlines. (A 3-D scatter of
  representation geometry is the one allowed 3-D view; README.md says when.) A faint horizontal grid only, behind the
  data.

Vector output is the deliverable: LaTeX embeds PDF at the resolution of the
page, so text in the figure stays sharp and selectable. A PNG is written
alongside for quick review only.
"""

from __future__ import annotations

import logging
import re
import textwrap

#: What an axis carries. A number axis is a quantity with a scale; a category
#: side names its rows or positions and carries no tick marks. Renderers can
#: set this on an axes when the locator alone cannot tell them apart (a
#: chromosome named "1", a PCA map with no meaningful numbers).
_AXIS_ROLES = ("numeric", "category")


def set_axis_role(ax, which: str, role: str) -> None:
    """Record which kind of axis this side is, for the fitters and the gate."""
    if which not in ("x", "y") or role not in _AXIS_ROLES:
        raise ValueError(f"axis role must be 'numeric' or 'category' for x/y, got {which}/{role}")
    roles = dict(getattr(ax, "aii_axis_roles", None) or {})
    roles[which] = role
    ax.aii_axis_roles = roles


def _numeric_tick_text(text: str) -> bool:
    """Whether one printed tick is a number (matplotlib's own or a chosen scale)."""
    cleaned = (
        str(text)
        .strip()
        .replace(",", "")
        .replace("−", "-")
        .replace("\N{MINUS SIGN}", "-")
        .replace("%", "")
    )
    try:
        float(cleaned)
    except ValueError:
        return False
    return bool(cleaned)


def _category_tick_marks(ax, which: str) -> bool:
    axis = ax.xaxis if which == "x" else ax.yaxis
    for tick in axis.get_major_ticks():
        for line in (tick.tick1line, tick.tick2line):
            if line.get_visible() and float(line.get_markersize()) > 0:
                return True
    return False


def axis_role(ax, which: str) -> str:
    """'numeric' or 'category' for one side of an axes.

    Explicit renderer knowledge wins. Otherwise a font-fixed locator whose
    labels are all numbers is a numeric axis; its other labels are names.
    Free locators (AutoLocator, MaxNLocator, log locators) are scales until a
    renderer marks them as categorical.
    """
    roles = getattr(ax, "aii_axis_roles", None) or {}
    if which in roles:
        return roles[which]
    from matplotlib.ticker import FixedLocator

    axis = ax.xaxis if which == "x" else ax.yaxis
    if not isinstance(axis.get_major_locator(), FixedLocator):
        return "numeric"
    texts = [str(t.get_text()).strip() for t in axis.get_majorticklabels()]
    texts = [text for text in texts if text]
    if texts and all(_numeric_tick_text(text) for text in texts):
        return "numeric"
    return "category"


import matplotlib
from matplotlib import cbook

# Must precede pyplot: figure generation runs headless in the pipeline, and
# the default interactive backend fails without a display.
matplotlib.use("Agg")

import matplotlib.pyplot as plt

# CMU Serif carries a private ``TeX `` table that fontTools cannot subset, and
# says so on stderr for every PDF: "TeX  NOT subset; don't know how to subset;
# dropped". Dropping it is right (only TeX engines read it); the line is noise
# in every agent's render output.
logging.getLogger("fontTools.subset").setLevel(logging.ERROR)

# seaborn's ``colorblind`` palette, minus vermilion and light pink. Ordered so
# the first three — the most common series count — are maximally separated:
# ΔE*ab 52-69 apart across normal, protanopia and deuteranopia.
PALETTE: tuple[str, ...] = (
    "#0173B2",  # blue
    "#DE8F05",  # amber
    "#029E73",  # green
    "#CC78BC",  # violet
    "#CA9161",  # tan
    "#949494",  # grey
    "#ECE133",  # yellow
    "#56B4E9",  # sky
)

# Dash patterns for when the palette wraps. Past eight series the colour
# repeats exactly — series 1 and 9 were pixel-identical, which makes a legend
# unusable — so the line style becomes the second channel that tells them
# apart. It is also the only channel that survives greyscale print past the
# third series, where the palette's lightnesses start to cluster.
LINE_STYLES: tuple[str, ...] = ("-", "--", "-.", ":")


def _register_colour_maps() -> None:
    """Make the house maps known to matplotlib by name, once per process."""
    from matplotlib.colors import LinearSegmentedColormap

    for name, colours in (
        (SEQUENTIAL_CMAP, _SEQUENTIAL_STOPS),
        (DIVERGING_CMAP, _DIVERGING_STOPS),
    ):
        if name not in matplotlib.colormaps:
            stops = LinearSegmentedColormap.from_list(name, colours)
            matplotlib.colormaps.register(stops)
            matplotlib.colormaps.register(stops.reversed())


def apply_color_map(fig, color_map: dict | None) -> None:
    """Paint every series named in ``color_map`` its colour, in the plot and the legend.

    ONE COLOUR MAP PER PAPER. Each renderer colours its series by position,
    so the first series of every figure is blue whatever it is: in
    run_jSassd-YWLVC blue meant a different thing in four of the six
    figures. A paper hands every figure the same ``{"series name": colour}``
    map and each figure applies it here, after drawing, so a series keeps
    its colour across the paper whichever position it holds in a figure.
    Names the figure does not draw are skipped: the map is the paper's, not
    this figure's. Colours are checked against :data:`PALETTE` by
    ``validate_spec`` before anything is drawn.
    """
    if not color_map:
        return
    import matplotlib.legend
    import matplotlib.lines
    from chart_geometry import all_axes

    wanted = {str(name).strip(): colour for name, colour in color_map.items()}
    # A legend entry may say more than the name, or break it over two lines.
    shown = getattr(fig, "aii_shown_names", {})

    def colour_of(text: str) -> str | None:
        return wanted.get(str(shown.get(text.strip(), text)).strip())

    def paint(artist, colour: str) -> None:
        if isinstance(artist, matplotlib.lines.Line2D):
            artist.set_color(colour)
            if str(artist.get_markerfacecolor()).lower() not in {"none", "white", "#ffffff"}:
                artist.set_markerfacecolor(colour)
        elif hasattr(artist, "set_facecolor"):
            artist.set_facecolor(colour)

    def children(container) -> list:
        out = []
        for child in container:
            if isinstance(child, list | tuple):
                out.extend(children(child))
            elif child is not None:
                out.append(child)
        return out

    for ax in all_axes(fig):
        for artist in [*ax.lines, *ax.collections, *ax.patches]:
            colour = colour_of(getattr(artist, "aii_name", None) or str(artist.get_label()))
            if colour:
                paint(artist, colour)
        for container in ax.containers:
            colour = colour_of(str(container.get_label()))
            if colour:
                for artist in children(container):
                    paint(artist, colour)
    for legend in fig.findobj(matplotlib.legend.Legend):
        for handle, text in zip(legend.legend_handles, legend.get_texts(), strict=False):
            colour = colour_of(text.get_text())
            if colour and handle is not None:
                paint(handle, colour)


def series_style(index: int) -> dict:
    """Colour, and past the palette's length a dash pattern too."""
    style = {"color": PALETTE[index % len(PALETTE)]}
    if index >= len(PALETTE):
        style["linestyle"] = LINE_STYLES[(index // len(PALETTE)) % len(LINE_STYLES)]
    return style


# Every line or point series also gets a MARKER SHAPE and a DASH PATTERN of its
# own, in a fixed order tied to the series index exactly as the colour is, so
# series 2 is the green triangle on a dotted line in every figure of a paper.
# Colour alone failed three ways: greyscale print separates only the first
# three colours (above), a colour-blind reader loses some pairs, and two lines
# that run together hide one another completely — in one paper an amber line
# sat exactly under a green one and the figure showed three series of four.
# A shape and a dash survive all three, and a legend then works without
# matching colours. Eight shapes, one per palette colour; filled, because a
# hollow marker on a 1.8 pt line reads as a gap in it.
SERIES_MARKERS: tuple[str, ...] = ("o", "s", "^", "D", "v", "P", "X", "<")
# Solid, dashed, dotted, dash-dot, in units of the line width (matplotlib
# scales dashes by it). Shorter than matplotlib's own "-." so a full
# dash-dot-dash cycle fits in the 1.4 em legend handle; the stock pattern is
# 16 pt long at 1.8 pt and its handle showed one dash, which reads as solid.
SERIES_DASHES: tuple = ("-", (0, (3.7, 1.6)), (0, (1.0, 1.65)), (0, (3.2, 1.4, 1.0, 1.4)))


def series_marks(index: int) -> tuple[str, object]:
    """The (marker, dash pattern) pair series ``index`` is drawn with.

    Within the palette's eight the marker follows the colour, so the first
    eight series differ in both, and the dash cycles every four. Each time the
    palette wraps the marker shifts by one: series 8 is blue like series 0 but
    square, so a POINT series, which has no dash, stays unique for 64 series
    and a line series, which adds the dash, for longer still.
    """
    marker = SERIES_MARKERS[(index + index // len(PALETTE)) % len(SERIES_MARKERS)]
    dash = SERIES_DASHES[index % len(SERIES_DASHES)]
    return marker, dash


# Sequential map for heatmaps: ONE hue, near-white to dark, so "darker is more"
# needs no legend and holds in grey print and for every colour vision. cividis,
# used before, fills the low end of a matrix with navy: a page of dark cells in
# which the reader looks for the bright ones. The middle stop is the palette's
# blue. Lightness falls steadily: L* 97, 85, 70, 46, 21.
SEQUENTIAL_CMAP = "aii_blues"
_SEQUENTIAL_STOPS = ("#F4F8FB", "#C3DBEC", "#7FB5D8", "#0173B2", "#06355A")
# Diverging map for signed quantities (deltas, correlations).
DIVERGING_CMAP = "aii_amber_blue"
#: Amber below zero, nearly white at zero, blue above it: the palette's own two
#: colours, so blue is the high end in every figure and nothing is red and green.
_DIVERGING_STOPS = ("#DE8F05", "#F3C985", "#FAFAFA", "#86BBDD", "#0173B2")

# The paper template these figures are printed in: ``[11pt,letterpaper]``
# article, ``\geometry{margin=1in}``. Its ``\linewidth`` is 8.5 - 2 x 1 in, and
# its ``\caption`` text is ``\normalsize``, which the 11pt option sets at
# 10.95 pt. A figure drawn exactly as wide as the text is printed at 100%, so a
# point in the figure is a point on the page.
PAPER_TEXT_WIDTH_IN = 6.5
PAPER_CAPTION_PT = 10.95

# Base font size in points. Figures are drawn at their final print size, so
# this is what the reader actually sees — not a value scaled later. It is the
# caption size, rounded to the whole point matplotlib specs are written in.
BASE_FONT_PT = 11

# Card figures are shown at 330 px wide on a phone; their canvas stays 1300 px
# wide (6.5 in at 200 dpi) and 16:9. Every word's font em must stay at least 41 px
# high on the canvas, so its painted glyph box is at least 9 px at phone width 330
# and 18 px at desktop width 640. 41 px at 1300 px is 14.76 pt.
CARD_WIDTH_IN = PAPER_TEXT_WIDTH_IN
CARD_ASPECT = "16:9"
CARD_PIXEL_WIDTH = 1300.0
CARD_MIN_TEXT_PX = 41.0
CARD_MIN_TEXT_PT = CARD_MIN_TEXT_PX * 72.0 / CARD_PIXEL_WIDTH * CARD_WIDTH_IN
CARD_BASE_FONT_PT = 12

# The caption's typeface. No font package in the template means Computer
# Modern Roman; CMU Serif is its TrueType release (Debian ``fonts-cmu``,
# installed in Dockerfile.pipeline), and TrueType is what ``pdf.fonttype`` 42
# embeds correctly; the OpenType Latin Modern ships CFF outlines, which
# matplotlib would write into the PDF as if they were TrueType. It also covers
# Latin, Greek and Cyrillic. DejaVu Serif behind it supplies the few glyphs
# CMU lacks (``≤``), and stands in on a machine without the package.
PAPER_FONT_FAMILY = "CMU Serif"
# Mathtext's Computer Modern, so ``$\alpha$`` in a hand-written figure matches.
PAPER_MATH_FONTSET = "cm"
# The sans-serif face a paper's figure style may choose instead, when the top
# papers of its field draw sans figures (aii-concept-fig-gen's
# ``figure_style.py``): matplotlib ships it, so it resolves everywhere, and
# its mathtext set keeps ``$\alpha$`` in the same face.
SANS_FONT_FAMILY = "DejaVu Sans"
SANS_MATH_FONTSET = "dejavusans"


def _font_stack(family: str | None) -> list[str]:
    """Preference list, with an explicit ``family`` taking priority.

    matplotlib draws each glyph from the first family in the list that has
    it, so an override goes to the FRONT to draw the Latin text as well.
    """
    base = [PAPER_FONT_FAMILY, "DejaVu Serif"]
    return [family, *base] if family else base


def apply_house_style(base_font_pt: int = BASE_FONT_PT, family: str | None = None) -> None:
    """Install the house style into matplotlib's global rcParams.

    ``family`` puts one font ahead of the default stack — the escape hatch
    for a script the default fonts do not cover (CJK, Devanagari, Thai).
    Without it those figures cannot be produced at all, because the glyph
    gate refuses to write a figure full of hollow boxes.

    Call once before building a figure. Idempotent.
    """
    _register_colour_maps()
    plt.rcParams.update(
        {
            # -- typography ---------------------------------------------------
            # The caption's typeface; see ``PAPER_FONT_FAMILY``. A script it
            # lacks needs ``font_family`` on the spec to put a covering font
            # first.
            "font.family": _font_stack(family),
            # CMU's bold is Bold Extended (cmbx), as LaTeX's \bfseries is.
            # At ``normal`` matplotlib scored the Roman face 0.24 for a bold
            # request and Bold Extended 0.25 (weight 0.05 + stretch 0.20), so
            # a bold title printed regular. Half way between the two
            # stretches, each weight finds its own face.
            "font.stretch": "semi-expanded",
            "mathtext.fontset": (
                SANS_MATH_FONTSET if family == SANS_FONT_FAMILY else PAPER_MATH_FONTSET
            ),
            "font.size": base_font_pt,
            "axes.titlesize": base_font_pt,
            "axes.labelsize": base_font_pt,
            "xtick.labelsize": base_font_pt - 1.5,
            "ytick.labelsize": base_font_pt - 1.5,
            "legend.fontsize": base_font_pt - 1,
            "figure.titlesize": base_font_pt + 1,
            # Real minus signs, not hyphens, on negative ticks.
            "axes.unicode_minus": True,
            # Numbers are formatted the same way wherever the figure is drawn.
            # matplotlib only consults the locale when this is True, and it
            # defaults to False — so the skill was relying on a default it does
            # not own. Measured: under a comma-decimal locale (en_DK) with this
            # flipped on, `line`, `heatmap` and `corr` all render differently,
            # and a tick reading "0,5" in an English paper is wrong in a way the
            # figure looks entirely fine about.
            "axes.formatter.use_locale": False,
            # -- the frame ----------------------------------------------------
            # Top and right spines carry no information and box the data in.
            "axes.spines.top": False,
            "axes.spines.right": False,
            # Grey and thin: the frame is where the reader measures from, not
            # what the figure is about, so the darkest ink is the data and words.
            "axes.linewidth": 0.7,
            "axes.edgecolor": "#808080",
            "text.color": "#1A1A1A",
            "axes.labelcolor": "#1A1A1A",
            "xtick.color": "#808080",
            "ytick.color": "#808080",
            "xtick.labelcolor": "#333333",
            "ytick.labelcolor": "#333333",
            "xtick.major.size": 2.5,
            "ytick.major.size": 2.5,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "xtick.minor.size": 1.5,
            "ytick.minor.size": 1.5,
            "xtick.minor.width": 0.4,
            "ytick.minor.width": 0.4,
            # -- grid ---------------------------------------------------------
            # Faint, horizontal, and BEHIND the data. A grid drawn over the bars
            # reads as a defect.
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": "#E6E6E6",
            "grid.linewidth": 0.6,
            "grid.alpha": 1.0,
            "axes.axisbelow": True,
            # -- data ---------------------------------------------------------
            "axes.prop_cycle": plt.cycler(color=list(PALETTE)),
            "lines.linewidth": 1.8,
            "lines.markersize": 5,
            "patch.linewidth": 0,
            "image.cmap": SEQUENTIAL_CMAP,
            # -- legend -------------------------------------------------------
            # No visible box — a frame competes with the axes for attention —
            # but an OPAQUE one. Frameless meant the grid rule ran straight
            # through the legend text: on ``bubble`` the y=80 gridline crossed
            # "Open weights" and "API models" at mid-x-height. ``loc="best"``
            # steers a legend clear of the DATA and knows nothing about the
            # grid, so the only fix that generalises is to let the legend mask
            # whatever it lands on.
            "legend.frameon": True,
            "legend.framealpha": 1.0,
            "legend.facecolor": "white",
            "legend.edgecolor": "none",
            "legend.borderaxespad": 0.4,
            "legend.handlelength": 1.4,
            "legend.columnspacing": 1.2,
            # -- figure -------------------------------------------------------
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            # Measure text, THEN size the figure. Prevents the clipped-label
            # defect that constrained layout exists to solve.
            "figure.constrained_layout.use": True,
            "figure.constrained_layout.h_pad": 0.06,
            "figure.constrained_layout.w_pad": 0.06,
            "figure.dpi": 200,
            "savefig.dpi": 200,
            # TrueType (42), never matplotlib's default Type 3 (3). Not a
            # preference: IEEE and ACM submission systems REJECT PDFs containing
            # Type 3 fonts outright, and matplotlib emits them by default, so
            # every figure it produces is non-compliant until this is set. It
            # also cuts PDF size by roughly a third. ``ps.fonttype`` needs the
            # same treatment — an EPS export would otherwise reintroduce Type 3.
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )


def raise_card_text_floor(fig) -> None:
    """Raise every painted word to the card's minimum before layout fits it.

    Renderers set some text explicitly below the card minimum (compact point
    labels, bar annotations, secondary notes). Card charts refuse smaller words
    instead of shrinking them, so the floor goes on the text artists themselves
    before the layout passes measure and wrap them.
    """
    fig.aii_text_floor_pt = CARD_MIN_TEXT_PT
    for artist in fig.findobj(matplotlib.text.Text):
        if artist.get_visible() and artist.get_text().strip():
            size = float(artist.get_fontsize())
            if size < CARD_MIN_TEXT_PT - 1e-6:
                artist.set_fontsize(CARD_MIN_TEXT_PT)
    # A legend the layout passes rebuild comes from its recorded call, so the
    # floor goes there too or the rebuilt words fall back to the small size.
    for _parent, _args, kwargs, _legend in getattr(fig, "aii_legends", []):
        if "fontsize" in kwargs:
            points = matplotlib.font_manager.FontProperties(
                size=kwargs["fontsize"]
            ).get_size_in_points()
            kwargs["fontsize"] = max(points, CARD_MIN_TEXT_PT)


def card_pt(ax, size: float) -> float:
    """``size``, or the card's word floor where ``ax`` is drawn for a card.

    For a renderer that measures its words to place other things beside them:
    the floor is put on the words later, when the room is already shared out.
    """
    return max(size, CARD_MIN_TEXT_PT) if getattr(ax.figure, "aii_card", False) else size


def figsize_for(aspect: str, width_in: float = PAPER_TEXT_WIDTH_IN) -> tuple[float, float]:
    """Figure size in inches for an ``W:H`` aspect string.

    Width defaults to the paper's ``\\linewidth`` — a full text-width figure
    printed at 100%, which is the size the reader sees.

    The generated size is deliberately NOT capped by height here. Capping it
    to the paper's float limit was tried and is worse: a 1:1 figure comes out
    3.6 x 3.6 in, a 2x2 panel gets 2.4 in per cell, and the legibility gates
    then refuse figures that used to draw — 18 checks and two catalogue
    examples went red. The shrink that motivated it belongs to the LaTeX
    include, and is fixed there.
    """
    # No fallback here. `validate_spec` refuses a malformed or non-positive
    # aspect before this runs — measured against ten spellings ("16x9", "1:0",
    # "-16:9", ":", "" and the rest) down every route in: top-level, on a
    # panel, on a panel's child, absent, and explicitly null. Not one reached
    # this function; the only value that arrives is a parsed, positive pair.
    #
    # What used to sit here caught the parse failure and returned 16:9, which
    # is the defect `test_an_aspect_that_cannot_be_parsed_is_refused_not_
    # quietly_replaced` was written for: "16x9" drew the shape that was wanted
    # by luck and "4x3" drew a 16:9 figure at exit 0, under a caption written
    # for the other shape. A second copy of that fallback below the gate would
    # restore exactly that behaviour on any path that ever skipped the gate,
    # which is the last place it should come back.
    w, h = (float(part) for part in aspect.split(":"))
    return (width_in, width_in * h / w)


def literal(text) -> str:
    """User text, with ``$`` neutralised so matplotlib prints it verbatim.

    A MATCHED PAIR of dollar signs is mathtext to matplotlib, so a title like
    "Cost $5 to $9 per run" silently renders as "Cost 5to9 per run" with the
    currency gone and the middle word italicised. A cost figure losing its
    currency symbols is precisely the kind of quiet corruption this renderer
    is built to refuse, and unlike a bad number it survives review because
    the sentence still reads.

    Escaping rather than rejecting: a literal dollar is what a spec author
    means essentially every time. The cost is that mathtext is unavailable —
    use Unicode for superscripts (``R²``, ``10⁻³``), which the rest of this
    module already does.

    RIGHT-TO-LEFT text is refused here instead. matplotlib applies no bidi
    reordering and no Arabic joining: it draws the code points left to right
    in their isolated forms, so a Hebrew or Arabic label comes out reversed
    and unjoined. The glyphs are all in DejaVu, so the missing-glyph gate —
    the one that catches CJK — sees nothing wrong and the figure ships. This
    is the single funnel every piece of user text in the catalogue passes
    through, which is why the check lives here.
    """
    text = str(text)
    _reject_bidi(text)
    return text.replace("$", r"\$")


_RAISED = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+", strict=True))
_LOWERED = dict(zip("₀₁₂₃₄₅₆₇₈₉₋₊", "0123456789-+", strict=True))
_SHIFTED_RUN = re.compile(f"[{''.join(_RAISED)}]+|[{''.join(_LOWERED)}]+")
#: Signs outside Latin and Greek that maths text draws as plain text does.
_SAFE_BESIDE_MATHS = frozenset("\N{MINUS SIGN}\N{EN DASH}\N{EM DASH}")


def set_raised_digits(fig) -> None:
    """Set ``R²``, ``10⁻³`` and ``CO₂`` with Computer Modern digits, just before saving.

    CMU Serif draws its own ² and ³ bolder than the text beside them and has no
    ⁻ or ₂ at all, so "cm⁻¹" came out in two fonts and two weights. Specs and gates
    keep the plain Unicode; only the drawing changes, by less than a point.
    """
    import matplotlib.text

    if "cm" not in str(matplotlib.rcParams["mathtext.fontset"]):
        return

    def as_maths(run: re.Match) -> str:
        side, digits = ("^", _RAISED) if run[0][0] in _RAISED else ("_", _LOWERED)
        return f"${side}{{{''.join(digits[c] for c in run[0])}}}$"

    for artist in fig.findobj(matplotlib.text.Text):
        text = artist.get_text()
        if not _SHIFTED_RUN.search(text) or cbook.is_math_text(text):
            continue
        rest = _SHIFTED_RUN.sub("", text)
        if all(ord(ch) < 0x400 or ch in _SAFE_BESIDE_MATHS for ch in rest):
            artist.set_text(_SHIFTED_RUN.sub(as_maths, text))


def _reject_bidi(text: str) -> None:
    """Refuse text matplotlib would draw in the wrong ORDER.

    Unicode gives each character a bidirectional class; ``R`` (Hebrew and
    friends) and ``AL`` (Arabic) are the two that mean "runs right to left".
    Detected by that property rather than by code-point ranges, so it holds
    for every RTL script without a list to keep up to date.
    """
    import unicodedata

    # Imported here, not at module scope: ``chart_common`` imports FROM this
    # module, so a top-level import would close the cycle.
    from chart_common import SpecError

    offenders = sorted({ch for ch in text if unicodedata.bidirectional(ch) in ("R", "AL")})
    if not offenders:
        return
    names = ", ".join(f"{ch!r} ({unicodedata.name(ch, 'unnamed')})" for ch in offenders[:3])
    raise SpecError(
        f"{text[:40]!r} is written right to left ({names}). matplotlib does no "
        "bidi reordering and no Arabic joining — it draws the characters left to "
        "right in isolated forms, so the label comes out reversed and unjoined, "
        "and every glyph exists so nothing else notices. Transliterate the label, "
        "or write it in the paper's own script."
    )


def number(value: float, spec: str = "g") -> str:
    """A number as DRAWN text, with the same minus sign the axes use.

    ``axes.unicode_minus`` gives every tick label a real minus (U+2212); an
    f-string gives an ASCII hyphen, and the two are visibly different glyphs
    at print size. ``bland_altman`` labelled its limits "−1.96 SD  -8.11" —
    both operators in one label, written two ways — and ``corr`` annotated
    "-0.62" in a cell beside a colourbar tick reading "−0.5".

    Applies to the exponent marker too (``1e-05``), which is the same
    operator and was already being drawn the same wrong way.
    """
    return format(value, spec).replace("-", "\N{MINUS SIGN}")


def content_axes(fig) -> list:
    """The axes that hold a chart, excluding colorbars.

    ``fig.axes`` counts a colorbar as an axes, so a single heatmap reports
    two and every "is this a lone chart?" test silently took the multi-panel
    branch. matplotlib labels the strip it creates ``<colorbar>``, which is
    the one public marker that survives both classic and constrained layout.
    """
    return [ax for ax in fig.axes if ax.get_label() != "<colorbar>"]


def content_places(fig) -> int:
    """How many CHARTS the figure holds — places, not axes objects.

    A twin axes shares its host's rectangle exactly; so does an inset. Counting
    objects called ``speedup``'s efficiency axis a second chart, which sent its
    legend down the multi-panel path — a hand-rolled anchor at a fixed fraction
    of the AXES height. At 21:9 that fraction is fewer pixels than the tick
    labels and x-label already occupy, and the legend printed over "GPUs".
    """
    return len(
        {
            tuple(round(v, 4) for v in ax.get_position().bounds)
            for ax in content_axes(fig)
            if ax.get_visible()
        }
    )


#: Points in ONE artist above which its cloud is drawn as a bitmap inside the
#: vector file. Measured on this house style at 6x4in, three-decimal marker
#: coordinates, PDF out:
#:
#:     points    vector    raster
#:      2,000    0.04 MB   0.07 MB
#:     20,000    0.33 MB   0.38 MB
#:     50,000    0.80 MB   0.50 MB
#:    120,000    1.91 MB   0.33 MB
#:
#: Below ~25k the bitmap is the LARGER of the two, so rasterizing there would
#: cost both size and crispness. The threshold sits at the crossover.
_RASTER_POINTS = 25_000


def rasterize_dense_clouds(fig) -> None:
    """Draw very dense point clouds as a bitmap, keeping everything else vector.

    A scatter of 360,000 points writes every marker as its own path: 5.7 MB
    for one figure, and a six-figure paper then does not fit inside a venue's
    upload limit. Rasterizing the cloud alone is the standard answer — the
    axes, ticks, labels and legend stay vector, so the text is still selectable
    and sharp at any zoom, which is the whole reason the deliverable is a PDF.

    Only ``Collection``s are touched. A dense LINE is already handled by
    matplotlib's path simplification (120,000 points is 0.09 MB), so
    rasterizing one would trade crispness for nothing.
    """
    for ax in fig.axes:
        for collection in ax.collections:
            offsets = collection.get_offsets()
            if offsets is not None and len(offsets) > _RASTER_POINTS:
                collection.set_rasterized(True)


def panel_label_text(ax):
    """The ``Text`` holding a panel label, i.e. the axes' LEFT title slot.

    ``get_title(loc="left")`` returns the string but matplotlib exposes no
    public accessor for the artist, and both measuring the label and re-laying
    it need the artist itself. Kept in one place so that stays a single
    documented dependency rather than a habit.
    """
    return ax._left_title


def _fold_words(text: str, renderer, prop, target_px: float, max_lines: int = 3) -> str | None:
    """Break ``text`` at spaces into at most ``max_lines`` lines of ``target_px``.

    Each candidate is measured by the renderer, not by character count, because
    the font's glyph widths differ and axis names are set in bold or serif faces.
    ``None`` means a word cannot be broken at a space or the widest resulting
    line still runs past the target; the caller then shrinks the font and retries.
    """

    def width(line: str) -> float:
        return float(renderer.get_text_width_height_descent(line, prop, False)[0])

    words = text.split()
    if not words:
        return None
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if width(trial) <= target_px:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines or any(width(line) > target_px for line in lines):
        return None
    return "\n".join(lines)


def fit_axis_names(fig, *, draw: bool = True) -> bool:
    """Fold long axis names and place level y names between plot and title.

    A vertical y name longer than about 60% of the plot height is written level
    above the plot at its left edge. It sits directly above the plot, clear of
    it and of any other painted text there, while the title row above it is
    lifted just far enough to clear the name: the name belongs BETWEEN title and
    plot, never above the title. Titles in a heading row share the lift so their
    tops stay aligned.

    Constrained layout reserves the label's full one-line extent beside a plot
    but never breaks it, so a long name that still cannot be folded is shrunk
    while it stays at or above the printed 7 pt floor; anything below that is
    left for the legibility gate to refuse and name.

    Returns whether the figure changed. With ``draw=False`` it measures the
    layout the caller has already drawn instead of drawing the canvas itself.
    """
    from chart_geometry import MIN_PRINTED_PT, all_axes, print_scale
    from matplotlib.transforms import ScaledTranslation

    if draw:
        fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    canvas_height = fig.canvas.get_width_height()[1]
    changed = False
    above_required: list[tuple[object, float]] = []
    for ax in all_axes(fig):
        if not ax.axison:
            continue
        # A colorbar's axis label is not a chart axis name (the upright gate
        # excludes colorbars too); keeping it turned beside the strip saves a
        # wide level name from taking the crowded card's margin.
        if getattr(fig, "aii_card", False) and ax.get_label() == "<colorbar>":
            continue
        plot = ax.get_window_extent(renderer=renderer)
        for which, axis, side in (
            ("x", ax.xaxis, plot.width),
            ("y", ax.yaxis, plot.height),
        ):
            if not axis.get_visible():
                continue
            if axis_role(ax, which) == "category" and _category_tick_marks(ax, which):
                ax.tick_params(axis=which, length=0)
                changed = True
            label = axis.label
            if label is None or not label.get_visible() or not label.get_text().strip():
                continue
            text = label.get_text()
            name, suffix = text, ""
            note = getattr(ax, "aii_note", None) if which == "x" else None
            if note and text.endswith("\n" + note):
                name, suffix = text[: -(len(note) + 1)], "\n" + note
            if not name.strip():
                continue
            box = label.get_window_extent(renderer=renderer)
            turned = label.get_rotation() % 180 == 90
            along = box.height if turned else box.width
            above_before = which == "y" and not turned and getattr(ax, "aii_above_axis", False)
            above = above_before
            fold_beside = False
            if which == "y" and turned and along > 0.60 * side:
                # On a tightly packed card, lifting the title above a level
                # y name needs more image room than the canvas has; leave the
                # name turned beside the plot and fold it there instead. A
                # single word that cannot fold still has to be lifted level above
                # so the upright gate can pass.
                room = canvas_height - plot.y1 if getattr(fig, "aii_card", False) else 0.0
                heading_height = 0.0
                if room:
                    heading_height = max(
                        (
                            artist.get_window_extent(renderer=renderer).height
                            for artist in (ax.title, ax._left_title, ax._right_title)
                            if artist.get_visible() and artist.get_text().strip()
                        ),
                        default=0.0,
                    )
                if getattr(fig, "aii_card", False) and (
                    room < float(box.width) + 1.5 + heading_height or along > plot.width + 0.5
                ):
                    folded = _fold_words(
                        name,
                        renderer,
                        label.get_fontproperties().copy(),
                        max(1.0, 0.60 * side - 1.0),
                        max_lines=3,
                    )
                    fold_beside = folded is not None
                if not fold_beside:
                    label.set_rotation(0)
                    label.set_ha("left")
                    label.set_va("bottom")
                    ax.aii_above_axis = True
                    above = True
                    changed = True
            if above:
                original = float(label.get_fontsize())
                floor = max(
                    MIN_PRINTED_PT, float(getattr(fig, "aii_text_floor_pt", MIN_PRINTED_PT))
                ) / max(1e-9, print_scale(fig))

                def text_px(size: float, *, label=label) -> tuple[float, float]:
                    label.set_fontsize(size)
                    measured = label.get_window_extent(renderer=renderer)
                    return float(measured.width), float(measured.height)

                margin_px = canvas_height - plot.y1
                target = max(1.0, plot.width - 0.5)
                size = original
                width_px, height_px = text_px(size)
                while (width_px > target or height_px > margin_px - 1.0) and size > floor + 1e-6:
                    size = max(floor, size - 0.5)
                    width_px, height_px = text_px(size)

                # Any painted text or legend above the axis whose box meets the
                # left-edge span blocks a horizontal y name; the axis's OWN title
                # slots do not, because the name belongs below them.
                from chart_geometry import (
                    _bounds,
                    _legend_objects,
                    _oriented_box,
                    _painted_text_artists,
                )

                gap = 1.5
                blockers = []

                def blocker_box(
                    bounds, *, gap=gap, plot=plot, width_px=width_px, blockers=blockers
                ) -> None:
                    x0, y0, x1, y1 = map(float, bounds)
                    if x1 + gap <= plot.x0 or x0 - gap >= plot.x0 + width_px:
                        return
                    if y1 + gap <= plot.y1:
                        return
                    blockers.append((x0, y0, x1, y1))

                title_ids = {id(ax.title), id(ax._left_title), id(ax._right_title)}
                for artist in _painted_text_artists(fig):
                    if artist is label or id(artist) in title_ids:
                        continue
                    if not artist.get_visible() or not artist.get_text().strip():
                        continue
                    try:
                        corners, area = _oriented_box(artist, renderer, trim=False)
                    except (RuntimeError, ValueError):
                        continue
                    if area > 0:
                        blocker_box(_bounds(corners))
                for legend in _legend_objects(fig):
                    try:
                        blocker_box(legend.get_window_extent(renderer=renderer).bounds)
                    except (RuntimeError, ValueError):
                        continue

                b = plot.y1 + max(0.5, min(2.4, margin_px - height_px - 0.5))
                for _ in range(16):
                    hits = [
                        box
                        for box in blockers
                        if box[0] < plot.x0 + width_px + gap
                        and box[2] > plot.x0 - gap
                        and box[1] < b + height_px + gap
                        and box[3] > b - gap
                    ]
                    if not hits:
                        break
                    raised = max(box[3] for box in hits) + gap
                    b = raised
                if abs(size - original) > 1e-6:
                    label.set_fontsize(size)
                    changed = True
                dy_px = max(0.5, b - plot.y1)
                was_in_layout = bool(label.get_in_layout())
                label.set_in_layout(True)
                transform = ax.transAxes + ScaledTranslation(
                    0.0, dy_px / fig.dpi, fig.dpi_scale_trans
                )
                ax.yaxis.set_label_coords(0.0, 1.0, transform=transform)
                # Matplotlib folds the y-label's HEIGHT into a one-pixel box for
                # layout-only measurement, so the level name above the plot does
                # not reserve top room and ends clipped at the canvas edge. A
                # whitespace Text is not painted, but its full bbox is included
                # by constrained layout, reserving the gap above the plot.
                from matplotlib.text import Text

                spacer = getattr(ax, "aii_above_spacer", None)
                if spacer is None:
                    spacer = Text(
                        0.0,
                        1.0,
                        " ",
                        transform=transform,
                        fontproperties=label.get_fontproperties().copy(),
                    )
                    spacer.set_ha("left")
                    spacer.set_va("bottom")
                    spacer.set_clip_on(False)
                    spacer.set_in_layout(True)
                    ax.add_artist(spacer)
                    ax.aii_above_spacer = spacer
                spacer.set_transform(transform)
                spacer.set_text(" ")
                spacer.set_visible(True)
                spacer.set_in_layout(True)
                spacer.set_fontproperties(label.get_fontproperties().copy())
                desired_height = float(height_px) + gap
                measured_height = float(spacer.get_window_extent(renderer).height)
                if measured_height > 0:
                    spacer.set_fontsize(
                        float(label.get_fontsize()) * desired_height / measured_height
                    )
                if above_before:
                    old_dy = box.y0 - plot.y1
                    if abs(old_dy - dy_px) > 0.25:
                        changed = True
                    if not was_in_layout:
                        changed = True
                above_required.append((ax, plot.y1 + dy_px + height_px + gap))
                continue
            if not fold_beside and along <= side + 0.5:
                continue
            prop = label.get_fontproperties().copy()
            original = float(label.get_fontsize())
            floor = max(
                MIN_PRINTED_PT, float(getattr(fig, "aii_text_floor_pt", MIN_PRINTED_PT))
            ) / max(1e-9, print_scale(fig))
            target = max(1.0, side - 0.5)
            if fold_beside:
                target = max(1.0, min(target, 0.60 * side - 1.0))
            chosen: tuple[str, float] | None = None
            size = original
            while size >= floor - 1e-6:
                trial = prop.copy()
                trial.set_size(size)
                folded = _fold_words(name, renderer, trial, target, max_lines=3)
                if folded is not None:
                    chosen = (folded, size)
                    break
                if size <= floor + 1e-6:
                    break
                size = max(floor, size - 0.5)
            if chosen is None:
                # The last gate names the text and says to shorten it; raising
                # here would escape chart_gen's refusals as a traceback.
                continue
            folded, size = chosen
            new_text = folded + suffix
            if new_text != label.get_text() or abs(size - original) > 1e-6:
                label.set_text(new_text)
                if abs(size - original) > 1e-6:
                    label.set_fontsize(size)
                changed = True

    # Lift each axis title (and its heading row) just enough to clear the level
    # y name below it. Adding a translation keeps any earlier title alignment
    # and title-pad transforms; rows share one lift so their top edges stay level.
    if above_required:
        heading_rows = {}
        groups: list[tuple[list, float]] = []
        for ax in all_axes(fig):
            spec = ax.get_subplotspec()
            if getattr(ax, "aii_heading", False) and spec is not None and ax.get_visible():
                heading_rows.setdefault(spec.rowspan.start, []).append(ax)
        row_required: dict[int, float] = {}
        for ax, required_bottom in above_required:
            spec = ax.get_subplotspec()
            if getattr(ax, "aii_heading", False) and spec is not None and ax.get_visible():
                key = spec.rowspan.start
                row_required[key] = max(row_required.get(key, required_bottom), required_bottom)
            else:
                groups.append(([ax], required_bottom))
        for key, required_bottom in row_required.items():
            groups.append((heading_rows[key], required_bottom))
        for group_axes, required_bottom in groups:
            title_artists = [
                artist
                for ax in group_axes
                for artist in (ax.title, ax._left_title, ax._right_title)
                if artist.get_visible() and artist.get_text().strip()
            ]
            if not title_artists:
                continue
            title_bottom = min(
                artist.get_window_extent(renderer=renderer).y0 for artist in title_artists
            )
            delta = required_bottom - title_bottom
            if delta <= 0.25:
                continue
            shift = ScaledTranslation(0.0, delta / fig.dpi, fig.dpi_scale_trans)
            for artist in title_artists:
                artist.set_transform(artist.get_transform() + shift)
            changed = True

    if changed:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
    clipped = False
    if changed or above_required:
        floor = max(MIN_PRINTED_PT, float(getattr(fig, "aii_text_floor_pt", MIN_PRINTED_PT))) / max(
            1e-9, print_scale(fig)
        )
        for ax in all_axes(fig):
            label = ax.yaxis.label
            if (
                label is None
                or not label.get_visible()
                or not label.get_text().strip()
                or not getattr(ax, "aii_above_axis", False)
            ):
                continue
            box = label.get_window_extent(renderer=renderer)
            if box.y1 > canvas_height - 0.5 and float(label.get_fontsize()) > floor + 1e-6:
                label.set_fontsize(max(floor, float(label.get_fontsize()) - 0.5))
                clipped = True
        if clipped:
            fig.canvas.draw()
            changed = True
    return changed


def fit_titles(fig) -> None:
    """Wrap any title wider than the axes it sits on, after layout.

    Constrained layout reflows axes to fit their labels but cannot wrap a
    single line, so a long title runs off the edge and loses its last words.

    This has to run POST-LAYOUT and measure against the AXES, not the
    figure. Two earlier attempts got that wrong and silently under-wrapped:
    a characters-per-inch estimate (titles render a point larger than the
    base size, and the average glyph is wider than half an em), then a
    measurement against the figure width — but ``ax.set_title`` centres on
    the axes, which is narrower than the figure by the y-label and tick
    margins. A 6.0in title fits a 7in figure and still overflows a 5.6in
    axes.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fig_width = fig.get_window_extent(renderer=renderer).width
    panels = content_axes(fig)
    label_bases = {id(ax): panel_label_text(ax).get_text().rstrip("\n") for ax in panels}

    # A single axes squeezed into a strip — a horizontal bar chart whose
    # category names eat most of the width — cannot host a centred title:
    # ``set_title`` centres on the AXES, so the heading starts near the right
    # edge and runs off it. Promote it to a figure title, which is centred on
    # the page and is what a reader expects of a heading anyway.
    if len(panels) == 1 and fig._suptitle is None:
        only = panels[0]
        if only.get_title() and only.get_window_extent(renderer=renderer).width < fig_width * 0.7:
            fig.suptitle(only.get_title())
            only.set_title("")
            fig.canvas.draw()

    rewrapped = False
    for ax in panels:
        axes_width = max(1.0, ax.get_window_extent(renderer=renderer).width)
        label = panel_label_text(ax)
        label_width = label.get_window_extent(renderer=renderer).width if label.get_text() else 0.0
        # The right slot is the other half of the same line, and nothing used
        # to account for it: ``treemap``'s "13 of 14 named" note landed there
        # and its heading printed straight over it, 54% covered.
        note = ax._right_title
        note_width = note.get_window_extent(renderer=renderer).width if note.get_text() else 0.0
        if getattr(ax, "aii_heading", False):
            # A panel's cell: letter and heading as one line, from the left edge,
            # set as the drawn figures and the LaTeX layouts of a paper set theirs.
            gap_em = 0.05 if getattr(fig, "aii_card", False) else 0.30
            label_width += gap_em * ax.title.get_fontsize() / 72 * fig.dpi if label_width else 0.0
            ax.title.set(x=label_width / axes_width, ha="left")
        elif label_width or note_width:
            # Centre the heading in the space BETWEEN whatever occupies the two
            # side slots, rather than on the axes. Left at the axes midpoint,
            # staying clear of a side label costs twice its width — once on the
            # side it is on and once again on the far side to hold the centring
            # — which wrapped a two-line heading to four. Re-centring costs each
            # width exactly once, and the arithmetic then guarantees the
            # heading lands between the two.
            ax.title.set_x((label_width + axes_width - note_width) / 2 / axes_width)
        text = ax.get_title()
        if not text:
            continue
        # A panel title wrapped earlier against a narrower cell can fit on fewer
        # lines once layout has settled; re-flow it instead of keeping three
        # lines that crowd out a level axis name.
        if "\n" in text and getattr(ax.title, "_aii_wrapped", False):
            text = " ".join(text.split())
            ax.title.set_text(text)
        if "\n" in text:
            continue
        # The floor exists for ONE narrow axes — a barh whose category names
        # eat the width, where wrapping into the leftover strip gives a
        # five-line column in the corner. In a PANEL every axes is legitimately
        # narrow, and a floor of 70% of the figure exceeds a half-width cell,
        # so no panel title ever wrapped and titles ran into their neighbours.
        usable = max(axes_width, fig_width * 0.7) if len(panels) == 1 else axes_width
        if getattr(fig, "aii_card", False) and len(panels) > 1:
            spec = ax.get_subplotspec()
            if spec is not None:
                grid = spec.get_gridspec()
                cell_right = fig_width * spec.colspan.stop / max(1, grid.ncols)
                plot_left = ax.get_window_extent(renderer=renderer).x0
                usable = max(usable, cell_right - plot_left)
        usable -= label_width + note_width
        drawn = ax.title.get_window_extent(renderer=renderer).width
        if drawn <= usable:
            continue
        # ``textwrap`` splits on a CHARACTER budget, so the widest resulting
        # line can still render over the limit — a title wrapped to two lines
        # came back flush against its panel label. Scale the budget by how far
        # over the title is, then measure what was actually produced and
        # tighten until it fits. The Text reports its own extent from the
        # renderer, so the check costs no extra layout pass.
        # ``break_long_words`` defaults to TRUE, which splits a word rather
        # than let a line run over: an ordinary panel title came out as
        # "Generalisati / on to unseen / distribution / s", and shipped at
        # exit 0 because nothing downstream compares the drawn text to the
        # spec. A word that will not fit is left to overflow instead, where
        # the clipping gate can see it. The tick-label fitter has passed
        # ``break_long_words=False`` for exactly this reason all along.
        budget = max(12, int(len(text) * usable / drawn))
        for _ in range(4):
            # On the artist: ``set_title`` would apply weight and side afresh.
            folded = textwrap.fill(text, budget, break_long_words=False)
            ax.title.set_text(folded)
            ax.title._aii_wrapped = "\n" in folded
            if ax.title.get_window_extent(renderer=renderer).width <= usable or budget <= 12:
                break
            budget = max(12, budget - 2)
        # All three title slots share one baseline, and a wrapped heading grows
        # upward from it — so a panel label stayed level with the LAST line and
        # hung off the bottom of a three-line title. Padding the label to the
        # same line count lifts it to sit beside the first line. Set the text
        # on the artist rather than through ``set_title``, which re-applies
        # rcParams and so silently un-bolded the label.
        if label_width:
            base = label_bases.get(id(ax), label.get_text().rstrip("\n"))
            label.set_text(base + "\n" * ax.get_title().count("\n"))
        rewrapped = True

    # Two headings in one panel row share a top edge in the paper's layout, but
    # matplotlib anchors a multi-line title at the bottom of the axes. A taller
    # title therefore started higher: on the live panel the two headings began
    # 31 px apart. A trailing blank line lifts the shorter title's glyphs to the
    # top without widening its measure; it is not a leading blank, which only
    # enlarges the reserved top space and leaves the glyphs where they were.
    heading_rows: dict[int, list] = {}
    for ax in panels:
        title = ax.get_title()
        spec = ax.get_subplotspec()
        if getattr(ax, "aii_heading", False) and title.strip() and spec is not None:
            heading_rows.setdefault(spec.rowspan.start, []).append(ax)
    for row_axes in heading_rows.values():
        if len(row_axes) < 2:
            continue
        deepest = max(ax.get_title().count("\n") + 1 for ax in row_axes)
        for ax in row_axes:
            lines = ax.get_title().count("\n") + 1
            if lines < deepest:
                ax.title.set_text(ax.get_title() + "\n" * (deepest - lines))
                rewrapped = True
    # Re-pad each panel label to the FINAL heading line count (after alignment),
    # so its glyph sits beside the first line rather than the last.
    for ax in panels:
        if not getattr(ax, "aii_heading", False):
            continue
        title = ax.get_title()
        if not title.strip():
            continue
        label = panel_label_text(ax)
        base = label_bases.get(id(ax), label.get_text().rstrip("\n"))
        if not base:
            continue
        wanted = base + "\n" * title.count("\n")
        if wanted != label.get_text():
            label.set_text(wanted)
            rewrapped = True

    # The figure title needs the same treatment and never got it. Every path
    # that produces one — a ``panel``'s own heading, and the promotion above —
    # left it as a single line, so on a narrow figure it ran off BOTH edges:
    # "Correlations between run-level metrics" came out as "ons between
    # run-level metrics (n = 4". Measured against the figure, since a
    # suptitle is centred on the page rather than on any axes.
    if fig._suptitle is not None and "\n" not in fig._suptitle.get_text():
        text = fig._suptitle.get_text()
        usable = fig_width * 0.96
        drawn = fig._suptitle.get_window_extent(renderer=renderer).width
        if text and drawn > usable:
            budget = max(12, int(len(text) * usable / drawn))
            for _ in range(4):
                fig.suptitle(textwrap.fill(text, budget, break_long_words=False))
                if (
                    fig._suptitle.get_window_extent(renderer=renderer).width <= usable
                    or budget <= 12
                ):
                    break
                budget = max(12, budget - 2)
            rewrapped = True

    if rewrapped:
        # The extra line changes every axes' height; let layout settle again.
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()

    from matplotlib.transforms import ScaledTranslation

    aligned = False
    for row_axes in heading_rows.values():
        if len(row_axes) < 2:
            continue
        tops = [ax.title.get_window_extent(renderer=renderer).y1 for ax in row_axes]
        if max(tops) - min(tops) <= 0.5:
            continue
        lowest = min(tops)
        for ax, top in zip(row_axes, tops, strict=True):
            delta = top - lowest
            if delta > 0.25:
                # The glyph metric of a line can be a fraction of a pixel taller
                # than the font's 'lp' height (a bracket or hyphen in
                # "Citation-bracket" added 1.57 px), so equal line counts do not
                # guarantee equal raw title tops.  Shift only the taller title
                # down by the difference; constrained layout then lifts the row's
                # axes to keep its reserved top, and every title lands on the
                # same top edge.
                ax.title.set_transform(
                    ax.title.get_transform()
                    + ScaledTranslation(0, -delta / fig.dpi, fig.dpi_scale_trans)
                )
                aligned = True
    if aligned:
        fig.canvas.draw()


def add_panel_label(ax, label: str) -> None:
    """Put a bold ``(a)``-style label above a subplot's top-left corner.

    This uses matplotlib's own LEFT title slot rather than a free-floating
    text artist. Two placements were tried first and both overprinted the
    heading: prefixing it onto the title gave ``(d)Row-normalised confusion
    matrix``, and a separate artist at the axes' top-left corner gave
    ``Accurac(a)y by benchmark`` as soon as ``fit_titles`` grew the centred
    title out to the full width of the cell.

    An axes owns three independent title slots — left, centre and right —
    laid out on one line by the same code that positions the heading. Giving
    the label the left slot means the two are placed against each other by
    matplotlib instead of by arithmetic here, so the ordering of these calls
    stops mattering: the label may be attached before or after the title.
    ``fit_titles`` reads this slot's width back and wraps the heading clear
    of it.
    """
    ax.set_title(label, loc="left", fontweight="bold")


def fix_log_ticks(ax, which: str) -> None:
    """Restore tick labels on a log axis that spans less than a decade.

    matplotlib's default ``LogLocator`` only places major ticks at powers of
    ten. An axis running 1.7–2.9 contains none, so it renders **completely
    unlabelled** — no error, no warning, just a figure with a bare axis. It
    is easy to miss in review and it hits the most common scaling-law range.
    Below roughly one decade, switch to labelling the minor subdivisions
    with plain numbers.
    """
    from matplotlib.ticker import LogLocator, NullFormatter, ScalarFormatter

    axis = ax.xaxis if which == "x" else ax.yaxis
    lo, hi = ax.get_xlim() if which == "x" else ax.get_ylim()
    lo, hi = min(lo, hi), max(lo, hi)
    if lo <= 0 or hi <= 0 or (hi / lo) >= 10:
        return  # a full decade or more: the default powers-of-ten are right
    axis.set_major_locator(LogLocator(subs="all", numticks=12))
    formatter = ScalarFormatter()
    formatter.set_scientific(False)
    axis.set_major_formatter(formatter)
    axis.set_minor_formatter(NullFormatter())


# Clearance demanded between neighbouring tick labels, in ems of their own
# size. A word space is about 0.25 em, so this is "at least a space apart" —
# the point below which two labels read as one word.
_WORD_GAP_EM = 0.30


def _drawn_x_labels(ax) -> list:
    """The x tick labels this axes actually paints, left to right.

    ``label1`` is the bottom label and ``label2`` the top one. An axes whose
    ticks were moved to the top paints label2 and leaves label1 hidden AT THE
    ORIGIN — every one of them reporting the same 1-pixel box, which reads as
    a pile of collisions that is not there. ``cd_diagram`` puts its rank axis
    on top, so its six labels "1".."6" were stood up at 90 degrees to resolve
    a crowd of six invisible artists stacked at (0, 0), across an axis with
    inches of room.
    """
    return [label for _, label in _drawn_x_label_slots(ax)]


def _drawn_x_label_slots(ax) -> list[tuple[int, object]]:
    """``(tick index, Text)`` for every x tick label actually painted.

    The index is what lets a caller put a rewritten label back. Blank
    categories are legitimate — a spacer between two groups of bars — and
    they are skipped here because an empty box measures nothing, so the
    painted list is SHORTER than the locator's. Feeding it straight back to
    ``set_xticklabels`` raised "The number of FixedLocator locations (9) ...
    does not match the number of labels (8)", surfaced to the caller as a bad
    spec naming a ``set_ticks`` call they never made.
    """
    lo, hi = sorted(ax.xaxis.get_view_interval())
    return [
        (index, label)
        for index, tick in enumerate(ax.xaxis.get_major_ticks())
        if lo <= tick.get_loc() <= hi
        for label in (tick.label1, tick.label2)
        if label is not None and label.get_visible() and label.get_text().strip()
    ]


def _relabelled(ax, slots, replacements: list[str]) -> list[str]:
    """One label per tick, with the painted ones replaced by ``replacements``.

    ``set_xticklabels`` demands exactly one entry per FixedLocator position,
    so anything it is not told about has to be carried through unchanged.
    Both ``label1`` and ``label2`` take their text from the same formatter,
    so reading label1 gives the right current value either way.
    """
    full = [tick.label1.get_text() for tick in ax.xaxis.get_major_ticks()]
    for (index, _), text in zip(slots, replacements, strict=True):
        full[index] = text
    return full


def _drawn_y_label_slots(ax) -> list[tuple[int, object]]:
    """``(tick index, Text)`` for every y tick label actually painted."""
    lo, hi = sorted(ax.yaxis.get_view_interval())
    return [
        (index, label)
        for index, tick in enumerate(ax.yaxis.get_major_ticks())
        if lo <= tick.get_loc() <= hi
        for label in (tick.label1, tick.label2)
        if label is not None and label.get_visible() and label.get_text().strip()
    ]


def _relabelled_y(ax, slots, replacements: list[str]) -> list[str]:
    """One label per y tick, with the painted ones replaced by ``replacements``."""
    full = [tick.label1.get_text() for tick in ax.yaxis.get_major_ticks()]
    for (index, _), text in zip(slots, replacements, strict=True):
        full[index] = text
    return full


def share_panel_legends(fig) -> None:
    """One legend for the panels of a grid that show the same series.

    Nine cells each carrying the same two-entry legend is nine copies of one
    piece of information, and in a cell that small ``loc="best"`` has nowhere
    free to put it — "Baseline" and "Ours" printed across the bars in every
    single panel. A shared figure legend is both the standard small-multiples
    design and the only one that fits.

    Only when they genuinely agree, in names and in colours: a grid whose cells
    show different series keeps its own legends, because merging them would
    attach a label to a colour that means something else two cells over. Panels
    without a legend do not count. The key stands above the grid, or below it
    when the first row has no use for it or a drawn title has that place.
    """
    import matplotlib.patches

    panels = [ax for ax in content_axes(fig) if ax.get_visible() and ax.get_legend()]
    if len(panels) < 2:
        return
    legends = [ax.get_legend() for ax in panels]
    labelling = {
        (
            legend.get_title().get_text(),
            *(
                (t.get_text(), _swatch(h)[0])
                for h, t in zip(legend.legend_handles, legend.get_texts(), strict=False)
            ),
        )
        for legend in legends
    }
    if len(labelling) != 1 or len(next(iter(labelling))) < 2:
        return
    # A plain patch of the colour stands for bars and lines alike.
    source = next(
        (
            k
            for k, legend in enumerate(legends)
            if isinstance(legend.legend_handles[0], matplotlib.patches.Patch)
        ),
        0,
    )
    panels[0], legends[0], panels[source], legends[source] = (
        panels[source],
        legends[source],
        panels[0],
        legends[0],
    )
    handles, labels = panels[0].get_legend_handles_labels()
    if not handles:
        # A legend built from explicit ``handles=`` is invisible here: a
        # catmap's level swatches are Patches that were never added to the
        # axes as labelled artists, so this returns empty and every panel
        # kept its own copy — which then printed through the panel's xlabel,
        # the one failure this function exists to prevent. Read the handles
        # off the drawn legend instead.
        handles = list(legends[0].legend_handles)
        labels = [text.get_text() for text in legends[0].get_texts()]
    if not handles:
        return
    title = legends[0].get_title().get_text() or None
    first_row = max(ax.get_position().y1 for ax in content_axes(fig))
    on_top = fig._suptitle is None and any(ax.get_position().y1 > first_row - 0.01 for ax in panels)
    for ax, legend in zip(panels, legends, strict=True):
        legend.remove()
        widened, own = getattr(ax, "aii_headroom", (None, None))
        if widened is not None and ax.get_ylim() == widened:
            ax.set_ylim(own)
    place_legend(
        fig,
        handles,
        labels,
        loc=f"outside {'upper' if on_top else 'lower'} center",
        ncols=min(len(labels), 5),
        title=title,
    )


#: Point names on ONE figure, past which they are refused rather than placed.
#: Measured: the catalogue's own busiest example names 9 points, and the
#: legibility gate starts refusing a ``pareto`` for overprinted names at 54 —
#: so anything reaching this is far past readable. The cap exists because
#: ``fit_point_labels`` tries every name against every name already placed:
#: 144 names take 2.5 s, 180 take 9, and a 500-series spec never returned at
#: all, so the gate that would have refused it never got to run.
_MAX_POINT_LABELS = 120


def place_point_label(ax, text: str, xy, *, offset: tuple[float, float] = (5, 4), **kwargs):
    """Name a single plotted point, beside it, and record it for nudging.

    Every renderer that writes a name next to a marker goes through here. The
    offset it is given is a FIRST GUESS: whether the name lands on a
    neighbouring point is a question about the drawn figure, and
    ``fit_point_labels`` answers it after layout by trying the other corners.

    ``volcano`` is why. It chooses which points to label by spacing the
    LABELLED ones apart, which says nothing about the sixty it did not label —
    so "few-shot 3" was printed with a data marker through the middle of the
    word, at exit 0, and the text gate never saw it because a marker is not
    text.
    """
    figure = ax.figure
    recorded = getattr(figure, "aii_point_labels", [])
    if len(recorded) >= _MAX_POINT_LABELS:
        from chart_common import SpecError

        raise SpecError(
            f"more than {_MAX_POINT_LABELS} points are asking for a name on one figure. "
            "Names that many cannot be told apart — the legibility gate already refuses "
            "a scatter at 54 of them — and placing each one clear of the others is work "
            "that grows with the square of the count, so a spec with thousands never "
            "finishes rather than being refused. Label only the points the caption "
            "talks about, or drop the names and let the axes carry the reading."
        )
    # ``offset`` is the caller's FIRST GUESS, not a decision: ``fit_point_labels``
    # re-places the annotation after layout. ``bubble`` needs its own — a name
    # sits above the marker it belongs to, by that marker's radius — where the
    # default 5,4 would start it inside the disc.
    annotation = ax.annotate(text, xy, textcoords="offset points", xytext=offset, **kwargs)
    figure.aii_point_labels = [*recorded, (ax, annotation)]
    return annotation


def place_legend(parent, *args, **kwargs):
    """Draw a legend and record the call, so ``fit_legends`` can reflow it.

    Every legend in the catalogue goes through here, whether its parent is an
    axes or the figure. The recording is what makes a reflow possible at all:
    ``Legend.set_ncols`` stores the new column count and does NOT re-pack the
    legend box, so calling it changes nothing a reader would ever see — a
    four-entry legend measured 700 px before and 700 px after. Narrowing means
    building the legend again, and that needs the arguments it was built with.
    """
    figure = parent if isinstance(parent, plt.Figure) else parent.figure
    if parent is figure and getattr(figure, "aii_card", False):
        # Constrained layout keeps room for the box but not for this pad, and a
        # card's own pads are too thin to hide that: the key slid over the titles.
        kwargs.setdefault("borderaxespad", 0.0)
    legend = parent.legend(*args, **kwargs)
    figure.aii_legends = [*getattr(figure, "aii_legends", []), (parent, args, kwargs, legend)]
    return legend


#: Ticks an axis asks for, by its length: one every 0.55 in up the page, one
#: every 0.8 in along it, between three and six. Nine on a 3 in axis is a grid.
_TICK_EVERY_IN = {"x": 0.8, "y": 0.55}


def compact(value: float, _position: object = None) -> str:
    """``12500`` as ``12.5k`` and ``3000000`` as ``3M``, for an axis past 10,000."""
    for size, letter in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(value) >= size:
            return number(round(value / size, 6)) + letter
    return number(round(value, 6))


def calm_ticks(fig) -> None:
    """Fewer, rounder ticks on every axis still laid out by matplotlib's default.

    The default asks for up to nine and steps by 2.5 where it fits, so a 3 in
    axis read 37.5, 40.0, 42.5 ... 55.0: eight numbers to give a range. An axis
    a renderer placed itself (categories, dates, a log scale) is left alone, and
    so is a formatter it chose. Steps that need more than two digits after the
    point are matplotlib's own business.
    """
    from chart_geometry import all_axes
    from matplotlib.ticker import AutoLocator, FuncFormatter, MaxNLocator, ScalarFormatter

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for ax in all_axes(fig):
        if not ax.axison:
            continue
        box = ax.get_window_extent(renderer=renderer)
        for which, axis, pixels in (("x", ax.xaxis, box.width), ("y", ax.yaxis, box.height)):
            # ``type`` and not ``isinstance``: MaxNLocator subclasses are choices.
            if type(axis.get_major_locator()) is AutoLocator:
                wanted = round(pixels / fig.dpi / _TICK_EVERY_IN[which])
                # Three ticks at least, or a 0 to 75 axis reads "0, 50".
                axis.set_major_locator(
                    MaxNLocator(nbins=min(6, max(3, wanted)), steps=[1, 2, 5, 10], min_n_ticks=3)
                )
            lo, hi = axis.get_view_interval()
            if (
                type(axis.get_major_formatter()) is ScalarFormatter
                and max(abs(lo), abs(hi)) >= 10_000
                and abs(hi - lo) >= 1_000
                and axis.get_scale() == "linear"
            ):
                axis.set_major_formatter(FuncFormatter(compact))


def _room_for(legend, parent, fig, renderer) -> float:
    """How wide this legend is allowed to be, in pixels.

    A legend sitting INSIDE its axes has the axes' width and no more. One
    anchored below or beside the axes is centred on it but spills freely into
    the figure margins, so the page is its limit — measuring that one against
    the axes made ``speedup`` shed a column it did not need to at 21:9, which
    turned a one-row legend into two and dropped the second row onto the
    x-axis label. Which case applies is read off the drawn figure rather than
    from the arguments, because ``loc`` and ``bbox_to_anchor`` together have
    too many spellings of "outside" to enumerate.
    """
    page = fig.get_window_extent(renderer=renderer).width
    if parent is fig:
        return page
    axes_box = parent.get_window_extent(renderer=renderer)
    legend_box = legend.get_window_extent(renderer=renderer)
    inside = legend_box.y0 >= axes_box.y0 - 1.0 and legend_box.y1 <= axes_box.y1 + 1.0
    if legend_box.y0 >= axes_box.y1 - 1.0 and abs(legend_box.x0 - axes_box.x0) < 10.0:
        # The row above the plot starts at the axes' left edge.
        return page - axes_box.x0
    return axes_box.width if inside else page


def fit_legends(fig) -> None:
    """Reflow any legend that is wider than the space it has to sit in.

    The column count is chosen before layout runs and whether it fits is only
    knowable after. Three entries in one row measured 695 px on a 700 px
    canvas, and constrained layout answers a legend wider than its axes by
    shrinking the axes — on EVERY draw, without converging, so the figure
    collapsed to nothing and was refused outright. Dropping a column at a time
    until it fits leaves the axes stable instead.

    A legend that has been re-parented with ``add_artist`` is left alone:
    replaying ``ax.legend`` would overwrite whichever legend is currently the
    axes' own, and ``bubble`` deliberately carries two — a colour key and a
    size key. It keeps its columns; if it genuinely does not fit, the layout
    gate refuses the figure with a message rather than shipping it.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    recorded = getattr(fig, "aii_legends", [])
    changed = False
    for index, (parent, args, kwargs, legend) in enumerate(list(recorded)):
        still_attached = legend in fig.legends if parent is fig else legend is parent.get_legend()
        if not still_attached:
            continue
        ncols = kwargs.get("ncols", 1)
        while ncols > 1:
            # Re-read each pass: shedding a column lets the axes grow back, so
            # the space available is a moving target while this converges.
            available = _room_for(legend, parent, fig, renderer)
            if legend.get_window_extent(renderer=renderer).width <= available:
                break
            ncols -= 1
            legend.remove()
            kwargs = {**kwargs, "ncols": ncols}
            legend = parent.legend(*args, **kwargs)
            recorded[index] = (parent, args, kwargs, legend)
            changed = True
            fig.canvas.draw()
    if changed:
        fig.canvas.draw()


#: How much of a single shape the legend may cover before that shape counts as
#: hidden. A FRACTION of the shape, not an absolute area: the question is
#: whether a reader can still see where the bar ends, and a legend corner
#: clipping 6% of one bar's top-left corner is invisible while 40% is the
#: value itself. Measured across the catalogue put through a two-column panel:
#: the harmless overlaps run 1.3-12.6%, the ones that lose the value 37-100%.
_LEGEND_HIDES = 0.05
#: The same in a panel's cell, where the legend only moves below its own plot. A
#: short cell's bars lose their tops, and with them their values, at 3%.
_LEGEND_TOUCHES = 0.01
#: Where REFUSING is warranted, which costs the whole figure rather than a
#: legend's position. Sits above every harmless overlap measured and below
#: every damaging one.
_LEGEND_HIDES_FATAL = 0.25


def _data_hidden(ax, legend, renderer) -> tuple[float, int]:
    """``(worst fraction of any one shape covered, how many are covered)``.

    Patches always count: a bar or a band is area by construction, and a
    legend over one hides where it ends. Lines count only when they carry a
    real label — a threshold guide (``volcano``'s significance cutoff, a
    chance line) spans the whole axes on purpose, so counting it would move or
    refuse every legend on every such chart for nothing.

    A fraction rather than an area, because the same 200 square pixels is a
    corner of one bar or the whole of another.
    """
    box = legend.get_window_extent(renderer=renderer)
    fractions = []
    for patch in ax.patches:
        patch_box = patch.get_window_extent(renderer=renderer)
        if patch_box.width <= 0 or patch_box.height <= 0:
            continue
        width = max(0.0, min(box.x1, patch_box.x1) - max(box.x0, patch_box.x0))
        height = max(0.0, min(box.y1, patch_box.y1) - max(box.y0, patch_box.y0))
        if width * height > 0:
            fractions.append(width * height / (patch_box.width * patch_box.height))
    for line in ax.lines:
        if str(line.get_label()).startswith("_"):
            continue
        xdata, ydata = line.get_data()
        if len(xdata) == 0:
            continue
        import numpy as np

        points = ax.transData.transform(np.column_stack([xdata, ydata]))
        under = sum(1 for x, y in points if box.x0 <= x <= box.x1 and box.y0 <= y <= box.y1)
        if under:
            fractions.append(under / len(points))
    if not fractions:
        return 0.0, 0
    return max(fractions), sum(1 for f in fractions if f >= _LEGEND_HIDES_FATAL)


def _hides_an_error_bar(ax, legend, renderer) -> bool:
    """Whether the end of any error bar lies behind the legend."""
    box = legend.get_window_extent(renderer=renderer)
    for container in ax.containers:
        bars = getattr(container, "errorbar", None) or container
        for collection in getattr(bars, "lines", (None, (), ()))[2]:
            for segment in collection.get_segments():
                if any(box.contains(x, y) for x, y in ax.transData.transform(segment)):
                    return True
    return False


def _legend_touches_mark(ax, legend, renderer) -> bool:
    """Whether the legend's opaque frame sits on a scatter point or a labelled line.

    Bar patches are left to ``_data_hidden``'s measured fraction, but a scatter
    point and a fitted curve can be covered by a frame even when they carry no
    area to divide by.  A point whose centre is inside the frame is lost in the
    pixels, and a labelled segment crossing the frame has part of its line gone.
    """
    import numpy as np
    from matplotlib.path import Path as Outline

    box = legend.get_window_extent(renderer=renderer)
    for collection in ax.collections:
        if not collection.get_visible():
            continue
        try:
            offsets = np.asarray(collection.get_offsets(), dtype=float)
            if offsets.size == 0:
                continue
            points = collection.get_offset_transform().transform(offsets)
        except (AttributeError, TypeError, ValueError):
            continue
        if any(box.x0 <= x <= box.x1 and box.y0 <= y <= box.y1 for x, y in points):
            return True
    for line in ax.lines:
        if not line.get_visible() or str(line.get_label()).startswith("_"):
            continue
        xy = np.asarray(line.get_xydata(), dtype=float)
        if not len(xy):
            continue
        outline = Outline(line.get_transform().transform(xy))
        if outline.intersects_bbox(box, filled=False):
            return True
    return False


def _legend_under_cell(ax, legend, args, kwargs, renderer):
    """Draw a panel cell's legend again below that cell's own axis name.

    The distance is in inches and not a share of the axes: the layout then makes
    the plot shorter to fit the legend in, and a share would shrink with it.
    """
    from matplotlib.transforms import ScaledTranslation

    legend.remove()
    widened, own = getattr(ax, "aii_headroom", (None, None))
    if widened is not None and ax.get_ylim() == widened:
        ax.set_ylim(own)
    lowest = ax.get_tightbbox(renderer).y0
    drop = (ax.get_window_extent(renderer=renderer).y0 - lowest) / ax.figure.dpi + 0.04
    below = ax.transAxes + ScaledTranslation(0, -drop, ax.figure.dpi_scale_trans)
    kwargs = {
        **kwargs,
        "loc": "upper center",
        "bbox_to_anchor": (0.5, 0.0),
        "bbox_transform": below,
        "borderaxespad": 0.0,
    }
    moved = ax.legend(*args, **kwargs)
    moved.aii_under_cell = True
    return kwargs, moved


def clear_legends_of_data(fig) -> None:
    """Move an inside legend that landed on the data out of the axes.

    ``loc="best"`` avoids the data only where free space exists. A horizontal
    chart has none to buy: the y-headroom trick that clears a bar chart's
    legend does nothing for a Gantt, whose rows are fixed and whose bars start
    wherever the schedule says. ``timeline``'s legend covered 1,674 px of the
    "Paper writing" bar — its LEFT END, so a reader could not see when the
    task began — in the shipped catalogue example.

    ``draw_legend`` already moves a legend out past six entries, or when the
    plot area is full by construction. That is a guess made before layout; this
    is the measurement after it, and it catches the cases the guess does not.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    recorded = getattr(fig, "aii_legends", [])
    changed = False
    for index, (parent, args, kwargs, legend) in enumerate(list(recorded)):
        if parent is fig or legend is not parent.get_legend():
            continue  # already outside, or replaced by a later pass
        under_cell = getattr(legend, "aii_under_cell", False)
        in_cell = content_places(fig) != 1
        most = _LEGEND_TOUCHES if in_cell else _LEGEND_HIDES
        from chart_geometry import legend_covers_texts

        text_hits = legend_covers_texts(fig, legend=legend, renderer=renderer)
        touches_mark = _legend_touches_mark(parent, legend, renderer)
        if (
            not under_cell
            and _data_hidden(parent, legend, renderer)[0] < most
            and not (in_cell and _hides_an_error_bar(parent, legend, renderer))
            and not text_hits
            and not touches_mark
        ):
            continue
        handles, labels = legend.legend_handles, [t.get_text() for t in legend.get_texts()]
        if in_cell:
            # A cell has no strip of the figure to itself, but it has the room
            # under its own axis name. A place the spec asked for is not changed:
            # the gate below refuses it where it hides the data. One already
            # moved is placed again, since the names above it may have wrapped.
            if handles and (under_cell or kwargs.get("loc") == "best"):
                recorded[index] = (
                    parent,
                    args,
                    *_legend_under_cell(parent, legend, args, kwargs, renderer),
                )
                changed = True
                fig.canvas.draw()
            continue
        if not handles:
            continue
        legend.remove()
        moved = place_legend(
            fig, handles, labels, loc="outside lower center", ncols=kwargs.get("ncols", len(labels))
        )
        recorded[index] = (fig, (handles, labels), {"loc": "outside lower center"}, moved)
        changed = True
        fig.canvas.draw()
    # Moving a legend below the axes shrinks them and reduces the top margin,
    # so a y name already written level above the axis can start to clip; settle
    # its position and font against the axes the legend actually left behind.
    from chart_geometry import all_axes

    if changed and any(getattr(ax, "aii_above_axis", False) for ax in all_axes(fig)):
        fit_axis_names(fig, draw=False)


def _anything_behind(ax, box) -> bool:
    """Whether a mark, a guide line or a word of ``ax`` lies inside ``box`` (pixels)."""
    import numpy as np
    from matplotlib.cbook import STEP_LOOKUP_MAP
    from matplotlib.collections import LineCollection
    from matplotlib.path import Path as Outline

    for line in ax.lines:
        xy = np.asarray(line.get_xydata(), dtype=float)
        if not line.get_visible() or not len(xy):
            continue
        style = line.get_drawstyle()
        if style != "default":
            xy = np.column_stack(STEP_LOOKUP_MAP[style](xy[:, 0], xy[:, 1]))
        if Outline(line.get_transform().transform(xy)).intersects_bbox(box, filled=False):
            return True
    for patch in ax.patches:
        outline = patch.get_transform().transform_path(patch.get_path())
        if patch.get_visible() and outline.intersects_bbox(box):
            return True
    for collection in ax.collections:
        offsets = np.asarray(collection.get_offsets(), dtype=float)
        if offsets.size and offsets.any():
            if box.count_contains(collection.get_offset_transform().transform(offsets)):
                return True
            continue
        filled = not isinstance(collection, LineCollection)
        for path in collection.get_paths():
            if len(path) and collection.get_transform().transform_path(path).intersects_bbox(
                box, filled=filled
            ):
                return True
    renderer = ax.figure.canvas.get_renderer()
    words = [t for t in ax.texts if t.get_visible() and t.get_text().strip()]
    return (
        bool(ax.images)
        or any(t.get_window_extent(renderer).overlaps(box) for t in words)
        or any(c.get_window_extent(renderer).overlaps(box) for c in ax.child_axes)
    )


def open_legends(fig) -> None:
    """Let the grid run on behind a legend that has nothing else behind it.

    The white box keeps grid lines out of a legend's words, and cuts them off:
    a line that starts in the middle of the plot looks like a drawing fault. So
    the legend moves up or down by a few points until every grid line passes
    between its rows, and gives up the box. Where that cannot be done, or data
    or a guide line lies behind, the box stays.
    """
    from chart_geometry import all_axes

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    point = fig.dpi / 72.0
    changed = False
    for ax in all_axes(fig):
        legend = ax.get_legend()
        if legend is None or not legend.get_texts() or not legend.get_frame_on():
            continue
        box, plot = legend.get_window_extent(renderer), ax.get_window_extent(renderer)
        if not (box.x0 >= plot.x0 - 1 and box.x1 <= plot.x1 + 1):
            continue
        if not (box.y0 >= plot.y0 - 1 and box.y1 <= plot.y1 + 1):
            continue

        def rules(axis, side: int, low: float, high: float) -> list[float]:
            """Where the grid lines of one axis stand between two pixels."""
            spots = [
                tick.gridline.get_transform().transform(tick.gridline.get_xydata())[0][side]
                for tick in (*axis.get_major_ticks(), *axis.get_minor_ticks())
                if tick.gridline.get_visible()
            ]
            return [float(at) for at in spots if low <= at <= high]

        if rules(ax.xaxis, 0, box.x0, box.x1) or _anything_behind(ax, box):
            continue
        lines = rules(ax.yaxis, 1, plot.y0, plot.y1)
        words = [t.get_window_extent(renderer) for t in legend.get_texts()]
        title = legend.get_title()
        if title.get_text():
            words.append(title.get_window_extent(renderer))
        furthest = int(max(w.height for w in words) / point) + 5
        for half in sorted(range(-2 * furthest, 2 * furthest + 1), key=abs):
            shift = half / 2 * point
            moved = box.translated(0, shift)
            if moved.y0 < plot.y0 or moved.y1 > plot.y1 + point:
                continue
            if any(w.y0 + shift - point < at < w.y1 + shift + point for w in words for at in lines):
                continue
            if shift and _anything_behind(ax, moved):
                continue
            legend.set_frame_on(False)
            if shift:
                legend.borderaxespad = 0.0
                legend.set_loc("lower left")
                corner = ax.transAxes.inverted().transform((moved.x0, moved.y0))
                legend.set_bbox_to_anchor(tuple(corner), ax.transAxes)
            changed = True
            break

    if changed:
        fig.canvas.draw()


def assert_legends_clear_of_data(fig, *, renderer=None) -> None:
    """Refuse a figure whose legend is hiding the data it explains.

    ``clear_legends_of_data`` moves a legend it may move below its axes, so
    what is left when this runs is one the spec pinned onto the data.

    A covered bar was silent once and it is not small. A ``timeline`` in a two-column
    grid drew its five-entry legend over EIGHT OF ITS NINE BARS and exited 0,
    and the ``bar`` cell beside it had its bar TOPS masked — GSM8K reading as
    ~40 where the spec said 55.8.

    The bar for refusing is deliberately higher than the bar for moving: a
    legend clipping the corner of one bar costs a reader nothing, and refusing
    the figure over it would cost them the whole thing.
    """
    if renderer is None:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
    from chart_geometry import all_axes

    covered = []
    for ax in all_axes(fig):
        legend = ax.get_legend()
        if legend is None:
            continue
        worst, count = _data_hidden(ax, legend, renderer)
        if worst < _LEGEND_HIDES_FATAL and not _legend_touches_mark(ax, legend, renderer):
            continue
        if _legend_touches_mark(ax, legend, renderer):
            worst = 1.0
        name = (panel_label_text(ax).get_text() or ax.get_title() or "the chart").strip()
        covered.append((" ".join(name.split()), count, worst))
    if not covered:
        return
    covered.sort()
    where = "; ".join(
        f"{name} has {count} of its shapes {worst:.0%} behind its legend"
        if count
        else f"{name}'s legend covers {worst:.0%} of a mark"
        for name, count, worst in covered
    )
    raise RuntimeError(
        f"a legend is drawn over the data it explains: {where}. The legend is opaque by "
        "design — it has to mask the gridline it lands on — so whatever is under it is "
        "gone, not merely faint. Without 'legend_loc' it is moved below the axes "
        "automatically: leave that key out, give that chart its own figure, or drop the "
        "series that need naming."
    )


def _thin_numeric_ticks(ax, renderer, clearance: float) -> bool:
    """Drop x ticks until the numbers on a CONTINUOUS axis have a gap.

    The wrapping fitter beside this one only handles a ``FixedLocator`` — a
    categorical axis, whose labels are the caller's own strings. A numeric
    axis is laid out by ``AutoLocator``, and the docstring's claim that it
    "already spaces them to fit" is not true: it picks a count from the axis
    length in INCHES, without knowing how wide the numbers will render. At
    4.6 in the ``line`` example printed "10000" and "15000" 1.5 px apart —
    closer than the space between two words, so they read as one number.

    Rotating is the wrong remedy here (the axis carries no names to read at
    an angle) and so is wrapping, so the tick COUNT comes down instead. The
    target is computed from the widest label rather than searched for, which
    costs one relayout instead of one per candidate count.
    """
    from chart_geometry import any_overlap
    from matplotlib.ticker import MaxNLocator

    if ax.get_xscale() != "linear":
        return False  # a log axis has fix_log_ticks, which knows about decades
    labels = _drawn_x_labels(ax)
    if len(labels) < 3 or not any_overlap(labels, renderer, clearance=clearance):
        return False
    widest = max(label.get_window_extent(renderer=renderer).width for label in labels)
    span = ax.get_window_extent(renderer=renderer).width
    ax.xaxis.set_major_locator(MaxNLocator(nbins=max(2, int(span // (widest + clearance)))))
    return True


def _thin_numeric_y_ticks(ax, renderer, clearance: float) -> bool:
    """Drop stacked y ticks until the numbers on a continuous axis have a gap.

    A survival table or a level y name can leave a panel cell short, while the
    y locator still chooses its tick count from the cell's height in inches.
    Its numbers sit one above another, so what runs out is height, not width.
    A renderer's fixed numeric ticks (survival's quarter steps) are thinned by
    keeping the drawn positions the height can separate, as on a colourbar.
    """
    from chart_geometry import any_overlap
    from matplotlib.ticker import FixedLocator, MaxNLocator

    if ax.get_yscale() != "linear":
        return False
    slots = _drawn_y_label_slots(ax)
    labels = [label for _, label in slots]
    if len(labels) < 3 or not any_overlap(labels, renderer, clearance=clearance):
        return False
    locator = ax.yaxis.get_major_locator()
    if isinstance(locator, FixedLocator):
        pairs = sorted(
            (float(ax.yaxis.get_major_ticks()[index].get_loc()), label) for index, label in slots
        )
        lo, hi = sorted(ax.yaxis.get_view_interval())
        plot_height = ax.get_window_extent(renderer=renderer).height
        if hi <= lo or plot_height <= 0:
            return False
        tallest = max(label.get_window_extent(renderer=renderer).height for label in labels)
        minimum_gap = tallest * (hi - lo) / plot_height
        selected = [pairs[0][0]]
        for loc, _ in pairs[1:]:
            if loc - selected[-1] >= minimum_gap:
                selected.append(loc)
        if len(selected) == len(pairs):
            return False
        if len(selected) < 2:
            selected = [pairs[0][0], pairs[-1][0]]
        ax.yaxis.set_major_locator(FixedLocator(selected))
        return True
    tallest = max(label.get_window_extent(renderer=renderer).height for label in labels)
    plot_height = ax.get_window_extent(renderer=renderer).height
    nbins = max(2, int(plot_height // (tallest + clearance)))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=nbins, steps=[1, 2, 5, 10], min_n_ticks=2))
    return True


def fit_numeric_y_ticks(fig) -> bool:
    """Thin stacked numeric y ticks once the layout, names and titles settled."""
    from chart_geometry import all_axes

    renderer = fig.canvas.get_renderer()
    changed = False
    gap = _WORD_GAP_EM * plt.rcParams["ytick.labelsize"] * fig.dpi / 72.0
    for ax in all_axes(fig):
        if (
            not ax.axison
            or not ax.yaxis.get_visible()
            or ax.get_label() == "<colorbar>"
            or axis_role(ax, "y") != "numeric"
        ):
            continue
        changed |= _thin_numeric_y_ticks(ax, renderer, gap)
    if changed:
        fig.canvas.draw()
    return changed


def _thin_colorbar_ticks(ax, renderer) -> bool:
    """Drop vertical colourbar ticks until their stacked numbers do not overlap.

    ``_thin_numeric_ticks`` handles a continuous x axis, where numbers sit side
    by side and width is what runs out. A colourbar puts its numbers along the
    strip's height, so spacing shrinks when a crowded card leaves a short plot.
    Four ticks on the confusion matrix overlapped at 41 px words while three
    ticks on a line plot already fit. Keep as many of the already drawn tick
    positions as the strip height can separate by one painted word box.
    """
    from chart_geometry import any_overlap
    from matplotlib.ticker import FixedLocator

    slots = _drawn_y_label_slots(ax)
    labels = [label for _, label in slots]
    if len(labels) < 3 or not any_overlap(labels, renderer, clearance=0.0):
        return False
    ticks = ax.yaxis.get_major_ticks()
    pairs = sorted((float(ticks[index].get_loc()), label) for index, label in slots)
    lo, hi = sorted(ax.yaxis.get_view_interval())
    span = hi - lo
    height = ax.get_window_extent(renderer=renderer).height
    if span <= 0 or height <= 0:
        return False
    label_height = max(label.get_window_extent(renderer=renderer).height for label in labels)
    minimum_gap = label_height * span / height
    selected = [pairs[0][0]]
    for loc, _ in pairs[1:]:
        if loc - selected[-1] >= minimum_gap:
            selected.append(loc)
    if len(selected) == len(pairs):
        return False
    if len(selected) < 2:
        selected = [pairs[0][0], pairs[-1][0]]
    ax.yaxis.set_major_locator(FixedLocator(selected))
    return True


def fit_canvas_to_fixed_aspect(fig) -> None:
    """Size the canvas height to a fixed-aspect cell grid, not the grid to it.

    ``imshow`` draws its cells square by default, and the default canvas for
    a correlation matrix is square too, but the grid is not the height of the
    canvas: the row labels and the colourbar take a share of the WIDTH, so the
    grid is sized by what is left, and constrained layout — which reserves the
    axes' whole layout box and lets ``apply_aspect`` draw the grid smaller
    inside it — left the rest as blank paper. A 7x7 correlation matrix on the
    6.5 in square canvas had 1.7 in of it, a white band between the title and
    the grid.

    Trimming the figure by that slack does not work. Rotated column labels
    hang down into the slack, so cutting all of it left the grid height-limited
    and the blank moved to its sides; and constrained layout does not settle
    on a fixed-aspect axes whose box is looser than the layout box — each draw
    re-measures the labels that now sit inside the box, grows the box, and the
    row labels crept off the left edge of the page over repeated draws.

    So the grid goes to ``aspect="auto"``, which constrained layout lays out
    stably, and the canvas height is solved for square cells instead: the
    axes' height follows the figure's one for one, so the loop converges in a
    step or two. The width is the paper's text width and stays.
    """
    for ax in fig.axes:
        if not ax.images or ax.get_aspect() == "auto" or hasattr(ax, "_colorbar"):
            continue
        ratio = float(ax.get_aspect())
        (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
        ax.set_aspect("auto")
        for _ in range(5):
            fig.draw_without_rendering()
            box = ax.get_position()
            width_in = box.width * fig.get_figwidth()
            height_in = box.height * fig.get_figheight()
            wanted = width_in * ratio * abs(y1 - y0) / abs(x1 - x0)
            if abs(wanted - height_in) * fig.dpi < 0.5:
                break
            fig.set_figheight(fig.get_figheight() + wanted - height_in)


def fit_tick_labels(fig) -> None:
    """Fold x category names into two lines, then tilt at most 45°, never upright.

    This has to run POST-LAYOUT and measure the AXES. The rule it replaces
    estimated a characters-per-slot budget from the FIGURE width, which is
    right for a lone chart and wrong by the column count for every panel: in
    a three-column grid each axes gets a third of the width, the estimate
    said the labels fit, and "GSM8K HumanEval MMLU" printed on top of itself
    as ``GSM8kmanEvalMLU``. Unreadable, and at exit 0.

    A numeric axis is handled separately, by ``_thin_numeric_ticks``: its
    labels are the locator's own numbers rather than the caller's names, so
    wrapping them is meaningless and rotating them costs the reader for
    nothing. Fewer ticks is the fix there.

    Three regimes for a CATEGORICAL axis, escalating only as far as needed,
    each verified by measuring the result rather than assuming it worked:

    * they already fit — leave them horizontal, since rotation costs the
      reader;
    * WRAP to the measured slot width, into at most two lines;
    * TILT by 30 degrees, then at most 45. Never upright: names that still
      collide at 45 degrees need bars on their side (`barh`), fewer names,
      or a separate chart, and the legibility gate refuses the upright look.
    """
    from chart_geometry import all_axes, any_overlap
    from matplotlib.ticker import FixedLocator

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    changed = False
    for ax in all_axes(fig):
        if not ax.axison:
            continue
        if getattr(fig, "aii_card", False) and ax.get_label() == "<colorbar>":
            changed |= _thin_colorbar_ticks(ax, renderer)
        if axis_role(ax, "x") == "numeric":
            if not isinstance(ax.xaxis.get_major_locator(), FixedLocator):
                gap = _WORD_GAP_EM * plt.rcParams["xtick.labelsize"] * fig.dpi / 72.0
                changed |= _thin_numeric_ticks(ax, renderer, gap)
            continue
        # A category side keeps its names without tick marks.
        if _category_tick_marks(ax, "x"):
            ax.tick_params(axis="x", length=0)
        gap = _WORD_GAP_EM * plt.rcParams["xtick.labelsize"] * fig.dpi / 72.0
        slots = _drawn_x_label_slots(ax)
        labels = [label for _, label in slots]
        if len(labels) < 2:
            continue
        # A gap, not merely no overlap: ``waterfall`` shipped "− reranking−
        # self-consistency" because two labels stopped exactly against each
        # other, which passes an intersection test and reads as one word.
        if not any_overlap(labels, renderer, clearance=gap):
            if getattr(fig, "aii_card", False) and any(
                label.get_rotation() % 180 for label in labels
            ):
                saved = [
                    (label.get_rotation(), label.get_ha(), label.get_rotation_mode())
                    for label in labels
                ]
                for label in labels:
                    label.set_rotation(0)
                    label.set_ha("center")
                    label.set_rotation_mode("default")
                if not any_overlap(labels, renderer, clearance=gap):
                    changed = True
                else:
                    for label, (rotation, ha, rotation_mode) in zip(labels, saved, strict=True):
                        label.set_rotation(rotation)
                        label.set_ha(ha)
                        label.set_rotation_mode(rotation_mode)
            continue

        texts = [label.get_text() for label in labels]
        width = ax.get_window_extent(renderer=renderer).width
        # Character budget per slot, measured from a label that is already
        # drawn rather than from the point size — the average glyph is not
        # half an em, and the error compounds across a row of categories.
        widest = max(labels, key=lambda label: label.get_window_extent(renderer=renderer).width)
        per_char = widest.get_window_extent(renderer=renderer).width / max(
            1, len(widest.get_text())
        )
        budget = max(4, int(width / len(labels) / max(1.0, per_char)))

        wrapped = [textwrap.fill(text, budget, break_long_words=False) for text in texts]
        if max(text.count("\n") for text in wrapped) < 2:
            ax.set_xticklabels(_relabelled(ax, slots, wrapped))
            plt.setp(_drawn_x_labels(ax), rotation=0, ha="center")
            if not any_overlap(_drawn_x_labels(ax), renderer, clearance=gap):
                changed = True
                continue
        # Wrapping was not enough, or produced a column of fragments. Undo it
        # before tilting: a rotated multi-line label is unreadable twice over.
        ax.set_xticklabels(_relabelled(ax, slots, texts))
        plt.setp(_drawn_x_labels(ax), rotation=30, ha="right", rotation_mode="anchor")
        if any_overlap(_drawn_x_labels(ax), renderer, clearance=gap):
            plt.setp(_drawn_x_labels(ax), rotation=45, ha="right", rotation_mode="anchor")
        changed = True
    if changed:
        # Taller or tilted labels change every axes' height; let layout settle.
        fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    if _wrap_wide_row_names(fig, renderer):
        fig.canvas.draw()


def _wrap_wide_row_names(fig, renderer) -> bool:
    """Fold a row name wider than its plot's own width at spaces.

    Panel row labels are not slots between columns — they hang in the margin to
    the left, so the per-slot x fitter never touched them. ``Citation bracket``
    ran 481 px against a 360 px plot; it made one panel's left margin take half
    the page.  A name that fits its plot is untouched; a wide one is folded, and
    its axes is flagged so the width allocator can give that column what its
    names need.
    """
    from chart_geometry import MIN_PRINTED_PT, all_axes, print_scale
    from matplotlib.ticker import FixedLocator

    changed = False
    floor = max(MIN_PRINTED_PT, float(getattr(fig, "aii_text_floor_pt", MIN_PRINTED_PT))) / max(
        1e-9, print_scale(fig)
    )
    for ax in all_axes(fig):
        if not ax.axison:
            continue
        axis = ax.yaxis
        if not axis.get_visible() or not isinstance(axis.get_major_locator(), FixedLocator):
            continue
        if getattr(ax, "aii_names_have_room", False):
            continue
        slots = _drawn_y_label_slots(ax)
        if not slots:
            continue
        plot_width = ax.get_window_extent(renderer=renderer).width
        replacements: list[str] = []
        sizes: dict[int, float] = {}
        folded_any = False
        for index, label in slots:
            text = label.get_text()
            if label.get_rotation() % 180 != 0:
                replacements.append(text)
                continue
            box = label.get_window_extent(renderer=renderer)
            if box.width > plot_width + 0.5:
                prop = label.get_fontproperties().copy()
                original = float(label.get_fontsize())
                size = original
                chosen: tuple[str, float] | None = None
                while size >= floor - 1e-6:
                    trial = prop.copy()
                    trial.set_size(size)
                    folded = _fold_words(
                        text, renderer, trial, max(1.0, plot_width - 0.5), max_lines=2
                    )
                    if folded is not None and folded != text:
                        chosen = (folded, size)
                        break
                    if size <= floor + 1e-6:
                        break
                    size = max(floor, size - 0.5)
                if chosen is not None:
                    folded, size = chosen
                    replacements.append(folded)
                    sizes[index] = size
                    folded_any = True
                    continue
            replacements.append(text)
        if folded_any:
            ax.set_yticklabels(_relabelled_y(ax, slots, replacements))
            for tick_index, label in _drawn_y_label_slots(ax):
                if tick_index in sizes:
                    label.set_fontsize(sizes[tick_index])
            ax.aii_rows_wrapped = True
            changed = True
    return changed


def fit_row_names(fig) -> None:
    """Wrap wide row names before panel widths or x tick fitting measure them."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    if _wrap_wide_row_names(fig, renderer):
        fig.canvas.draw()


def fit_panel_widths(fig) -> None:
    """Share panel columns' plot widths by the tick names each column draws.

    The live panel's second cell carried two long x row names in its y margin
    while its sibling drew only the plain numbers of a bar chart, and equal
    ``width_ratios`` gave the name-laden cell a 360 px plot after constraints
    ate 514 px for those names — less than a quarter of the 1300 px picture.
    When a column's row names have been folded, its weight is the largest number
    of drawn categorical tick labels in that column (x and y), so the plot gets
    a share proportional to what it must show rather than an equal share that
    coercion silently shrank.  A plot never falls under a quarter of the page
    when the ratios can afford it; the untouched panel example keeps equal
    ratios and renders byte-identically.
    """
    from matplotlib.ticker import FixedLocator

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    panels = content_axes(fig)
    if len(panels) < 2:
        return
    fig_width = fig.get_window_extent(renderer=renderer).width
    widths = [ax.get_window_extent(renderer=renderer).width for ax in panels]
    flagged = any(getattr(ax, "aii_rows_wrapped", False) for ax in panels)
    under_quarter = any(w < fig_width * 0.25 for w in widths)
    if not flagged and not under_quarter:
        return
    spec = panels[0].get_subplotspec()
    if spec is None:
        return
    grid = spec.get_gridspec()
    ncols = grid.ncols
    column_widths = [0.0] * ncols
    weights = [0] * ncols
    for ax in panels:
        cell = ax.get_subplotspec()
        if cell is None or cell.colspan.start >= ncols:
            continue
        col = cell.colspan.start
        column_widths[col] = max(column_widths[col], ax.get_window_extent(renderer=renderer).width)
        names = 0
        for axis in (ax.xaxis, ax.yaxis):
            if not axis.get_visible() or not isinstance(axis.get_major_locator(), FixedLocator):
                continue
            if axis is ax.xaxis:
                names += len(_drawn_x_label_slots(ax))
            else:
                names += len(_drawn_y_label_slots(ax))
        weights[col] = max(weights[col], 1, names)
    if len(set(weights)) <= 1:
        return
    total = sum(column_widths)
    if total <= 0:
        return
    floor = fig_width * 0.25 + max(1.0, fig_width * 0.01)
    active = list(range(ncols))
    remaining = total
    desired = [0.0] * ncols
    while active:
        weight_sum = sum(weights[i] for i in active)
        if weight_sum <= 0:
            break
        share = remaining / weight_sum
        below = [i for i in active if share * weights[i] < floor]
        if not below:
            for i in active:
                desired[i] = share * weights[i]
            break
        for i in below:
            desired[i] = floor
            remaining -= floor
        active = [i for i in active if i not in below]
        if remaining <= 0 and active:
            desired = [0.0] * ncols
            break
    if remaining < -1e-9 or any(value <= 0 for value in desired):
        desired = [float(weight) for weight in weights]
    grid.set_width_ratios(desired)
    fig.canvas.draw()


def _swatch(handle) -> tuple:
    """Everything a reader can use to tell one legend entry from another.

    Colour, dash pattern and marker — read off the drawn handle rather than
    from whatever the renderer intended, so a patch and a line are compared on
    the same terms and a renderer that sets the colour twice cannot disagree
    with itself.
    """
    import matplotlib.colors

    def rgba(getter):
        try:
            value = getter()
        except (AttributeError, TypeError):
            return None
        if isinstance(value, list | tuple) and value and not isinstance(value[0], int | float):
            value = value[0]
        try:
            return tuple(round(c, 4) for c in matplotlib.colors.to_rgba(value))
        except (ValueError, TypeError):
            return None

    face = rgba(getattr(handle, "get_facecolor", None)) or rgba(getattr(handle, "get_color", None))
    edge = rgba(getattr(handle, "get_edgecolor", None))
    style = getattr(handle, "get_linestyle", lambda: None)()
    marker = getattr(handle, "get_marker", lambda: None)()
    # SIZE is a channel too, and the one ``bubble``'s size key runs on: its
    # three entries share a colour and a marker on purpose and differ only in
    # how big they are drawn. Rounded, because a size key computed from the
    # data lands on values that are equal to the eye but not to a float.
    size = getattr(handle, "get_markersize", lambda: None)()
    if size is None:
        sizes = getattr(handle, "get_sizes", lambda: None)()
        size = float(sizes[0]) if sizes is not None and len(sizes) else None
    return (face, edge, str(style), str(marker), None if size is None else round(float(size), 1))


def assert_axis_names_are_unique(fig) -> None:
    """Refuse an axis that gives two different positions the same name.

    A categorical axis IS the key to the figure: the bar over "ARC" is the
    ARC bar. Two positions called "ARC" and the key stops working — the
    reader cannot say which is which, and nothing about the picture looks
    wrong. It arrives by three different routes, which is why this reads the
    DRAWN ticks rather than the spec: from ``categories`` on a bar, from the
    series labels on a ``box``/``violin``/``strip``, and from the two column
    headings on a ``slope``.

    Blanks are exempt — an empty category is a spacer between two groups of
    bars, and a figure may have several. Numeric axes never repeat a value,
    so this only ever fires on names.
    """
    from chart_geometry import all_axes

    for ax in all_axes(fig):
        if not ax.axison or ax.get_label() == "<colorbar>":
            continue
        for which, ticks in (("x", ax.get_xticklabels()), ("y", ax.get_yticklabels())):
            seen: set[str] = set()
            for tick in ticks:
                name = tick.get_text().strip()
                if not name or not tick.get_visible():
                    continue
                if name in seen:
                    raise RuntimeError(
                        f"the {which} axis names {name!r} twice, at two different "
                        "positions, so the label stops identifying which one it means. "
                        "Give them names that tell them apart, or combine them if they "
                        "really are one thing. An EMPTY name is fine and is how a spacer "
                        "between two groups is written."
                    )
                seen.add(name)


def assert_series_can_be_told_apart(fig, spec: dict) -> None:
    """A multi-series figure that draws no legend at all names nothing.

    ``assert_series_are_distinguishable`` reads the LEGEND, so it is blind to
    the spec that gives no series a label: no labels, no legend, nothing for it
    to inspect. Measured on a twelve-series bar — exits 2 with labels ("the
    legend gives 's0' and 's8' the same colour"), exits 0 without them, having
    drawn series 8..11 in exactly the fills of 0..3. README.md lists that figure
    among the failures the skill catches; it caught the labelled half.

    Placed HERE, after the draw, rather than in ``chart_validate``. Several
    renderers already refuse an unnamed series with a message that says what
    the name is FOR — a survival arm in the at-risk table, a method on the
    critical-difference axis, a splom variable that labels a row and a column.
    A rule in the validator runs before all of them and replaces three good
    messages with one generic one; the suite caught exactly that, three times.
    By the time this runs, every renderer has had its say.

    ``categories`` naming the series one-for-one is the other way a spec can
    identify them — ``beeswarm`` puts one group per category on the axis and
    wants no legend — so that counts and is not refused.
    """
    from matplotlib.legend import Legend

    series = spec.get("series")
    if not isinstance(series, list):
        return
    entries = [entry for entry in series if isinstance(entry, dict)]
    if len(entries) < 2:
        return
    if any(str(entry.get("label") or "").strip() for entry in entries):
        return
    groups = spec.get("categories")
    if isinstance(groups, list) and len(groups) == len(entries):
        return
    if any(
        text.get_text().strip() for legend in fig.findobj(Legend) for text in legend.get_texts()
    ):
        return
    raise RuntimeError(
        f"{len(entries)} series and not one carries a 'label', so the figure draws no "
        f"legend and nothing on it says which series is which — past {len(PALETTE)} "
        "the colours repeat outright as well. Name every series, or use 'categories' "
        "with one entry per series when the axis names them."
    )


def assert_series_are_distinguishable(fig) -> None:
    """Refuse a legend in which two entries look exactly alike.

    The palette holds eight colours and wraps, which is why the dash pattern
    became a second channel — "series 1 and 9 were pixel-identical, which
    makes a legend unusable". The same failure returns further out and in the
    renderers that have no second channel: a twelve-series ``bar`` shipped
    four PAIRS of identical swatches, and a fifty-series ``line`` wrapped both
    channels at series 32. Both at exit 0, and a reader cannot tell which line
    is which.

    Measured on the drawn handles rather than counted, so it holds for bars,
    lines, patches and markers alike, and a renderer that adds a third channel
    later needs no change here.
    """
    from matplotlib.legend import Legend

    for legend in fig.findobj(Legend):
        labels = [text.get_text() for text in legend.get_texts()]
        # The mirror of the check below, and the same conclusion by the other
        # route: two entries carrying ONE name, in different colours. The
        # swatch test cannot see it — the swatches differ, which is the whole
        # point — and the reader is left with "Baseline" twice and no way to
        # say which curve either of them is.
        named: dict[str, int] = {}
        for position, label in enumerate(labels):
            if not label.strip() or label.startswith("_"):
                continue
            if label in named:
                raise RuntimeError(
                    f"the legend names {label!r} twice, in two different styles, so a "
                    "reader cannot tell which mark it refers to. Two series may not "
                    "share a name — give them the names that tell them apart, or "
                    "combine them if they really are one series."
                )
            named[label] = position
        seen: dict[tuple, str] = {}
        for handle, label in zip(legend.legend_handles, labels, strict=False):
            key = _swatch(handle)
            if key in seen and seen[key] != label:
                raise RuntimeError(
                    f"the legend gives {seen[key]!r} and {label!r} the same colour, dash "
                    "pattern and marker, so a reader cannot tell them apart. The palette "
                    f"holds {len(PALETTE)} colours and the dash patterns multiply that to "
                    f"{len(PALETTE) * len(LINE_STYLES)} for line charts; past that, and past "
                    f"{len(PALETTE)} for anything drawn as a solid shape, the styles repeat. "
                    "Show fewer series — aggregate them, split them across panels, or draw "
                    "the spread with 'box'/'violin'/'ridgeline' instead of one line each."
                )
            seen[key] = label


def _grid_shape(fig) -> tuple[int, int] | None:
    """``(nrows, ncols)`` of the subplot grid, if this figure has one."""
    for ax in content_axes(fig):
        spec = ax.get_subplotspec()
        if spec is not None:
            rows, cols = spec.get_gridspec().get_geometry()
            return int(rows), int(cols)
    return None


def assert_layout_applied(warned: list, fig=None) -> None:
    """Fail if constrained layout gave up on this figure.

    When the axes are squeezed to nothing — too many panels, a legend wider
    than the figure, reserved margins that leave no room — matplotlib skips
    the layout pass and only *warns*. What lands on disk is a figure with
    overlapping or zero-size axes, drawn without complaint.

    Same reasoning as the glyph gate below: the CLI reported ``{"ok": true}``
    and exit 0 for a figure that was visibly badly laid out, which is the one
    outcome this renderer exists to make impossible.

    ``fig`` supplies the MEASUREMENTS. This is the most common refusal the
    generator issues, and it used to splice matplotlib's own sentence — "Try
    making figure larger or Axes decorations smaller" — which says nothing
    about how much larger, or how much smaller, or what the figure is now.
    A caller cannot act on that without guessing. It may be a closed figure:
    only geometry is read, which survives ``plt.close``.
    """
    if not any("constrained_layout not applied" in str(w.message) for w in warned):
        return

    measured = ""
    remedy = (
        "Give it a wider 'aspect' ('width_in' only up to the 6.5 in text width: past "
        "it the page shrinks the labels below 7 pt), or shorten the title and labels."
    )
    if fig is not None:
        width, height = (float(v) for v in fig.get_size_inches())
        shape = _grid_shape(fig)
        panels = len(content_axes(fig))
        if shape and shape != (1, 1):
            rows, cols = shape
            measured = (
                f" {panels} panel(s) in a {rows}x{cols} grid across {width:.3g} in "
                f"leaves {width / cols:.2g} in per cell, and the labels need more than that."
            )
            remedy = (
                "Give it a wider 'aspect' ('width_in' only up to 6.5 in), cut 'ncols' so "
                "each cell gets more of the width, show fewer panels, or shorten the labels."
            )
        else:
            measured = (
                f" The canvas is {width:.3g} x {height:.3g} in, and its labels, legend and "
                "tick marks need more than that leaves for the data."
            )

    raise RuntimeError(
        "constrained layout could not place this figure, so the axes would be drawn "
        "overlapping or at zero size." + measured + " " + remedy
    )


def assert_all_glyphs_rendered(warned: list) -> None:
    """Fail if any character had no glyph in the resolved font.

    matplotlib draws a missing glyph as a hollow box and only *warns*. A
    figure whose axis labels are boxes is wrong in exactly the way this
    renderer exists to prevent — and it is the worst kind of wrong, because
    it depends on which fonts the machine happens to have. CJK renders fine
    on a developer laptop and as boxes inside the pipeline image, so the
    defect never shows up where it is introduced.
    """
    missing = sorted(
        {
            str(w.message).split("missing from font")[0].strip()
            for w in warned
            if "missing from font" in str(w.message)
        }
    )
    if missing:
        raise RuntimeError(
            "the figure's font has no glyph for: "
            + "; ".join(missing[:5])
            + (f" (+{len(missing) - 5} more)" if len(missing) > 5 else "")
            + ". These render as hollow boxes, not text. Install a font "
            "covering this script, or label the figure in Latin script."
        )
