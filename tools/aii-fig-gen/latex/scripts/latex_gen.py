#!/usr/bin/env python
"""List, print, check and picture the LaTeX elements of this skill.

    python latex_gen.py --list                      # every element, by group
    python latex_gen.py --example tab-main          # its LaTeX, to copy and fill in
    python latex_gen.py --preamble tab-main box-key # what the paper's preamble needs for them
    python latex_gen.py --check tables/main.tex     # compile the filled-in element, refuse faults
    python latex_gen.py --check paper.tex           # the same checks on a whole paper
    python latex_gen.py --check main.tex --png main.png
    python latex_gen.py --example tab-main --png tab-main.png

``--check`` sets the element inside a real paper page and refuses: LaTeX errors, a package the
agents' TeX lacks, text beyond the margin, type under 7 pt, shrunk boxes, more than 7 columns, a
float without caption or label, and words of the template that were never replaced.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL / "templates"
SPRINGER = SKILL.parent / "aii-paper-to-latex" / "templates" / "springer-nature"

MIN_PT = 7.0
MAX_COLUMNS = 7
MAX_CAPTION_WORDS = 80
MAX_FAULTS = 8
BANNED = {
    "minted": "it needs a shell; use listings",
    "wrapfig": "it breaks at lists and page ends; use two minipages",
    "subfig": "it clashes with subcaption; use minipages or subcaption",
    "pgfplots": "charts come from aii-fig-gen/charts",
}
# TeX reports boxes that are wider than the line by a hair; the eye sees nothing below this.
SLACK_PT = 2.0

# The two document setups of aii-paper-to-latex, word for word.
FRAMES = {
    "article": r"""\documentclass[11pt,letterpaper]{article}
\usepackage{graphicx, geometry, amsmath, hyperref, url, natbib, booktabs, longtable, xcolor, listings}
\geometry{margin=1in}
\hypersetup{colorlinks=true, linkcolor=black, citecolor=black, urlcolor=black}
\renewcommand{\topfraction}{0.9}
\renewcommand{\bottomfraction}{0.8}
\renewcommand{\textfraction}{0.07}
\renewcommand{\floatpagefraction}{0.75}
""",
    "springer": r"""\documentclass[pdflatex,sn-basic]{sn-jnl}
\usepackage{graphicx, amsmath, hyperref, url, booktabs, longtable, xcolor, listings}
""",
}

# Grey, so that everybody sees where the element starts and ends.
AROUND = r"\textcolor[HTML]{9AA3AD}{%s}"
BEFORE = (
    "Text of the paper before the element%s. The grey lines are not part of it; they show how wide "
    "the page is and how much space stands above."
)
AFTER = (
    "Text of the paper after the element. The grey lines are not part of it; they show how the page "
    "goes on and how much space stands below."
)

LABEL_KINDS = {
    "tab": "Table", "fig": "Figure", "alg": "Algorithm", "lst": "Listing", "eq": "Equation",
    "thm": "Theorem", "def": "Definition", "lem": "Lemma", "prm": "Prompt",
}  # fmt: skip

# Measured inside TeX, because a PDF does not say which small type is an index in a formula.
# ``\textsuperscript`` and ``\text`` select the small sizes themselves, so they are let through.
PROBE = r"""
\makeatletter
\newif\ifaiiprobe
\AddToHook{selectfont}{\ifaiiprobe\ifdim\f@size pt<<limit>pt\relax
  \typeout{AII-SMALL \f@size\space \the\inputlineno}\fi\fi}
\AtBeginDocument{%
  \let\aii@sup\@textsuperscript \def\@textsuperscript#1{{\aiiprobefalse\aii@sup{#1}}}%
  \let\aii@sub\@textsubscript \def\@textsubscript#1{{\aiiprobefalse\aii@sub{#1}}}%
  \@ifundefined{textdef@}{}{\let\aii@text\textdef@
    \def\textdef@#1#2#3{{\aiiprobefalse\aii@text{#1}{#2}{#3}}}}%
  \typeout{AII-PAGE \the\dimexpr1in+\hoffset+\oddsidemargin\relax\space
    \the\dimexpr1in+\hoffset+\if@twoside\evensidemargin\else\oddsidemargin\fi\relax\space
    \the\textwidth}%
  <start>}
\makeatother
""".replace("<limit>", f"{MIN_PT - 0.05:.2f}")


class ElementError(ValueError):
    """What is wrong with an element, in words that say what to do."""


@dataclass(frozen=True)
class Element:
    """One template: its file and the fields of its comment head."""

    id: str
    path: Path
    head: dict[str, str] = field(default_factory=dict)

    @property
    def body(self) -> str:
        """The LaTeX without the comment head."""
        lines = self.path.read_text(encoding="utf-8").splitlines()
        start = next((i for i, ln in enumerate(lines) if not ln.startswith("%")), len(lines))
        return "\n".join(lines[start:]).strip() + "\n"


def read_head(text: str) -> dict[str, str]:
    """``% Key: value`` lines at the top; a line without a key goes on the value above it."""
    head: dict[str, str] = {}
    key = ""
    for line in text.splitlines():
        if not line.startswith("%"):
            break
        words = line.lstrip("% ").rstrip()
        match = re.match(r"(Name|Group|Tier|Use|Fill in|Preamble|Packages):\s*(.*)", words)
        if match:
            key = match[1]
            head[key] = match[2]
        elif key and words:
            head[key] = f"{head[key]} {words}".strip()
    return head


def elements() -> dict[str, Element]:
    """Every template of the skill by its id (the file name)."""
    found: dict[str, Element] = {}
    for path in sorted(TEMPLATES.glob("*/*.tex")):
        found[path.stem] = Element(path.stem, path, read_head(path.read_text(encoding="utf-8")))
    return found


def get_element(name: str) -> Element:
    """The template called ``name``, or an error that lists the near ones."""
    known = elements()
    if name in known:
        return known[name]
    near = [k for k in known if any(part in k for part in name.split("-") if len(part) > 2)]
    raise ElementError(
        f"no element {name!r}. Try --list" + (f", or: {', '.join(near)}" if near else "")
    )


def preamble_parts() -> dict[str, Path]:
    """``base`` is preamble.tex; ``preamble-<part>.tex`` holds what one family needs on top."""
    parts = {"base": TEMPLATES / "preamble.tex"}
    for path in sorted(TEMPLATES.glob("preamble-*.tex")):
        parts[path.stem.removeprefix("preamble-")] = path
    return parts


def preamble_for(heads: list[dict[str, str]]) -> str:
    """The preamble lines these elements need; a head that names no part gets all of them."""
    parts = preamble_parts()
    wanted = {"base"}
    for head in heads:
        named = [p.strip() for p in head.get("Preamble", "").split(",") if p.strip()]
        unknown = [p for p in named if p not in parts]
        if unknown:
            raise ElementError(f"no preamble part {unknown[0]!r}. There are: {', '.join(parts)}")
        wanted.update(named or parts)
    return (
        "\n".join(parts[p].read_text(encoding="utf-8").strip() for p in parts if p in wanted) + "\n"
    )


def without_comments(tex: str) -> str:
    """The source as TeX sees it: no comments, same line numbers."""
    return re.sub(r"(?<!\\)%.*", "", tex)


def group_at(text: str, start: int) -> tuple[str, int]:
    """The ``{...}`` group that opens at or after ``start`` and the index behind it."""
    begin = text.find("{", start)
    if begin < 0:
        return "", len(text)
    depth = 0
    for i in range(begin, len(text)):
        if text[i] in "{}" and text[i - 1] != "\\":
            depth += 1 if text[i] == "{" else -1
            if depth == 0:
                return text[begin + 1 : i], i + 1
    return text[begin + 1 :], len(text)


def count_columns(spec: str) -> int:
    """Columns of a tabular's column specification, ``*{3}{c}`` and ``>{...}`` included."""
    count = i = 0
    while i < len(spec):
        char = spec[i]
        if char == "*":
            times, i = group_at(spec, i)
            inner, i = group_at(spec, i)
            count += int(times) * count_columns(inner)
        elif char in "@!><":
            _, i = group_at(spec, i)
        elif char.isalpha():
            count += 1
            i += 1
            while i < len(spec) and spec[i] in "[{":
                i = spec.find("]", i) + 1 if spec[i] == "[" else group_at(spec, i)[1]
        else:
            i += 1
    return count


def source_faults(tex: str, *, own_template: bool) -> list[str]:
    """What the source alone shows: shrunk boxes, columns, captions, labels, leftovers."""
    text = without_comments(tex)
    faults: list[str] = []
    for bad in (
        r"\resizebox",
        r"\scalebox",
        r"\adjustbox",
        r"\begin{adjustbox}",
        "transform shape",
    ):
        if bad in text:
            faults.append(
                f"{bad} shrinks the type. Shorten the words, or split or turn the element."
            )
    for match in re.finditer(r"\\usepackage(?:\[[^]]*\])?\{([^}]*)\}", text):
        for name in (n.strip() for n in match[1].split(",")):
            if name in BANNED:
                faults.append(f"package {name}: {BANNED[name]}.")
    if re.search(r"\\hline\s*\\hline", text):
        faults.append("double rules. Use \\toprule, \\midrule and \\bottomrule once each.")
    opens = r"\\begin\{(tabular\*?|tabularx|longtable)\}"
    for match in re.finditer(opens, text):
        at = match.end()
        if match[1] in ("tabular*", "tabularx"):
            at = group_at(text, at)[1]
        spec = group_at(text, at)[0]
        columns = count_columns(spec)
        if "|" in re.sub(r"[@!><]\{[^}]*\}", "", spec):
            line = text.count("\n", 0, match.start()) + 1
            faults.append(f"line {line}: vertical rules. Leave the | out of the columns.")
        if columns > MAX_COLUMNS:
            line = text.count("\n", 0, match.start()) + 1
            faults.append(
                f"line {line}: a table of {columns} columns, at most {MAX_COLUMNS}. "
                "Split it, or make the many items the rows."
            )
    floats = r"\\begin\{(table|figure|algorithm|sidewaystable|sidewaysfigure|longtable)(\*?)\}(.*?)\\end\{\1\2\}"
    for match in re.finditer(floats, text, re.DOTALL):
        line = text.count("\n", 0, match.start()) + 1
        faults += [f"line {line}: {f}" for f in caption_faults(match[1], match[3])]
    if not own_template:
        if r"\picturehere" in text.split(r"\begin{document}")[-1]:
            faults.append(r"\picturehere is a stand-in. Put the \includegraphics there.")
        faults += [f"still the template's own words: “{w}”. Write yours." for w in leftovers(text)]
    return faults


def caption_faults(kind: str, body: str) -> list[str]:
    """Each caption of one float is short enough and has its label right behind it."""
    captions = list(re.finditer(r"\\caption(of\{\w+\})?(?=[\[{])", body))
    if not captions:
        return [f"the {kind} has no caption. Add \\caption{{...}} and \\label{{...}} after it."]
    faults = []
    for match in captions:
        at = match.end()
        if body[at] == "[":
            at = body.find("]", at) + 1
        words, behind = group_at(body, at)
        if not re.match(r"\s*\\label\{", body[behind:]):
            faults.append(f"the {kind} has no \\label right after its caption.")
        count = len(re.sub(r"\\\w+|[{}$~]", " ", words).split())
        if count > MAX_CAPTION_WORDS:
            faults.append(f"a caption of {count} words, at most {MAX_CAPTION_WORDS} (better 60).")
    return faults


def phrases(tex: str) -> set[str]:
    """Runs of at least five words, as they stand between commands, cells and lines."""
    text = re.sub(
        r"\s+", " ", re.sub(r"\\(begin|end|label|ref)\{[^}]*\}", "|", without_comments(tex))
    )
    runs = re.split(r"\\\\|\\[a-zA-Z]+\*?|[&{}|\[\]$]|[.:;] ", text)
    return {r.strip(" .,:;~") for r in runs if len(r.split()) >= 5}


def leftovers(text: str) -> list[str]:
    """Phrases of the templates that a filled-in element still carries."""
    mine = phrases(text)
    known: set[str] = set()
    for element in elements().values():
        known |= phrases(element.body)
    return sorted(mine & known)[:5]


def find_pdflatex() -> str:
    """The TeX to use: ``AII_TEX_BIN`` if set, else the one on PATH."""
    where = os.environ.get("AII_TEX_BIN")
    found = shutil.which("pdflatex", path=where) if where else shutil.which("pdflatex")
    if not found:
        raise ElementError(
            "pdflatex is not here. Put it on PATH or name its folder in AII_TEX_BIN."
        )
    return found


def page_source(tex: str, head: dict[str, str], frame: str) -> str:
    """One paper page with the element between two paragraphs."""
    label = re.search(r"\\label\{([^}]+)\}", without_comments(tex))
    kind = LABEL_KINDS.get(label[1].split(":")[0]) if label else None
    before = BEFORE % (rf" ({kind}~\ref*{{{label[1]}}})" if label and kind else "")
    return (
        FRAMES[frame]
        + preamble_for([head])
        + PROBE.replace("<start>", "")
        + f"\\begin{{document}}\\pagestyle{{empty}}\n{AROUND % before}\n\n\\aiiprobetrue\n{tex}\n\\aiiprobefalse\n\n{AROUND % AFTER}\n\\end{{document}}\n"
    )


def compile_tex(source: str, folder: Path, out: Path) -> tuple[Path, str]:
    """Run pdflatex twice (labels, long tables) from ``folder``; returns the PDF and the log."""
    (out / "page.tex").write_text(source, encoding="utf-8")
    env = os.environ | {
        "TEXINPUTS": f".:{out}:{SPRINGER}:",
        "max_print_line": "2000",
        "MISSFONT_LOG": str(out / "missfont.log"),
    }
    command = [
        find_pdflatex(),
        "-interaction=nonstopmode",
        "-no-shell-escape",
        f"-output-directory={out}",
        str(out / "page.tex"),
    ]
    log = ""
    for _ in range(3):
        try:
            subprocess.run(
                command, cwd=folder, env=env, capture_output=True, timeout=120, check=False
            )
        except subprocess.TimeoutExpired as e:
            raise ElementError("pdflatex ran past 120 s. Look for a loop in the element.") from e
        log = (out / "page.log").read_text(encoding="utf-8", errors="replace")
        if "Rerun" not in log and "Table widths have changed" not in log and "No file" not in log:
            break
    return out / "page.pdf", log


def log_faults(log: str, *, first_line: int) -> list[str]:
    """Errors, missing packages, lines too wide and type too small, read from the log."""
    faults: list[str] = []

    def at(number: str) -> str:
        line = int(number) - first_line
        return f"line {line}: " if line > 0 else ""

    for match in re.finditer(r"^! (.+?)$(.*?)(?=^! |\Z)", log, re.MULTILINE | re.DOTALL):
        place = re.search(r"^l\.(\d+) ?(.*)$", match[2], re.MULTILINE)
        where = at(place[1]) if place else ""
        message = match[1].strip()
        missing = re.search(r"File `([^']+)' not found", message)
        if missing:
            faults.append(f"{missing[1]} is not in the agents' TeX. Use a package that is.")
        elif message.startswith(("Undefined control sequence", "LaTeX Error: Environment")):
            culprit = place[2].split()[-1] if place and place[2].split() else ""
            faults.append(
                f"{where}{message} {culprit} Its package is missing: see --preamble.".replace(
                    "  ", " "
                )
            )
        elif not message.startswith(("Emergency stop", " ==>")):
            faults.append(f"{where}{message}")
    for match in re.finditer(
        r"Overfull \\hbox \(([\d.]+)pt too wide\)[^\n]*?(?:lines? (\d+))?", log
    ):
        # A page turned for a wide table is always reported as too wide when it is put out.
        if (
            float(match[1]) > SLACK_PT
            and "output is active" not in log[match.start() : match.end() + 60]
        ):
            line = re.search(
                r"at lines? (\d+)", log[match.start() : match.start() + 160].split("\n", 1)[0]
            )
            faults.append(
                f"{at(line[1]) if line else ''}{float(match[1]):.0f} pt beyond the margin. "
                "Let long cells wrap (an X or p column), or shorten them."
            )
    for match in re.finditer(r"Float too large for page by ([\d.]+)pt", log):
        faults.append(
            f"taller than the page by {float(match[1]):.0f} pt. Split it, or use a long table."
        )
    small = {(m[1], m[2]) for m in re.finditer(r"AII-SMALL ([\d.]+) (\d+)", log)}
    for size, line in sorted(small, key=lambda s: int(s[1]))[:3]:
        faults.append(f"{at(line)}type of {float(size):g} pt, at least {MIN_PT:g} pt.")
    return list(dict.fromkeys(faults))


def turned_pages(pdf: Path) -> set[int]:
    """Pages turned for a wide table; their text block has other edges."""
    tool = shutil.which("pdfinfo")
    if not tool:
        return set()
    command = [tool, "-l", "-1", str(pdf)]
    run = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    return {int(n) for n in re.findall(r"^Page +(\d+) rot: +(?:90|270)$", run.stdout, re.MULTILINE)}


def margin_faults(pdf: Path, log: str) -> list[str]:
    """Words of the finished pages that stand left or right of the text block."""
    page = re.search(r"AII-PAGE ([\d.]+)pt\s+([\d.]+)pt\s+([\d.]+)pt", log)
    tool = shutil.which("pdftotext")
    if not page or not tool:
        return []
    run = subprocess.run(
        [tool, "-bbox", str(pdf), "-"], capture_output=True, text=True, timeout=60, check=False
    )
    scale = 72 / 72.27
    # A two-sided class starts the text of even pages somewhere else.
    odd, even, width = (float(page[i]) * scale for i in (1, 2, 3))
    turned = turned_pages(pdf)
    number = 0
    faults = []
    for line in run.stdout.splitlines():
        number += "<page " in line
        word = re.search(r'xMin="(-?[\d.]+)".*xMax="(-?[\d.]+)".*>(.*)</word>', line)
        if not word or number in turned:
            continue
        left = odd if number % 2 else even
        if float(word[1]) < left - SLACK_PT or float(word[2]) > left + width + SLACK_PT:
            faults.append(f"“{word[3]}” stands beyond the margin.")
    return faults[:3]


def check(
    tex: str, *, folder: Path, out: Path, frame: str, own_template: bool
) -> tuple[Path, list[str]]:
    """Compile ``tex`` (an element, or a whole paper) and return the PDF and every fault found."""
    whole = r"\documentclass" in without_comments(tex)
    if whole:
        probe = PROBE.replace("<start>", r"\aiiprobetrue")
        source = tex.replace(r"\begin{document}", probe + r"\begin{document}", 1)
        first_line = 0
    else:
        source = page_source(tex, read_head(tex), frame)
        first_line = source[: source.index("\\aiiprobetrue\n")].count("\n") + 1
    faults = source_faults(tex, own_template=own_template)
    pdf, log = compile_tex(source, folder, out)
    faults += log_faults(log, first_line=first_line)
    if pdf.exists():
        faults += margin_faults(pdf, log)
    elif not faults:
        faults.append("pdflatex made no page. " + log[-300:])
    return pdf, faults


def write_png(pdf: Path, target: Path, *, dpi: int = 220) -> None:
    """The pages as one picture, one under the other, without the empty rest of a page."""
    from PIL import Image, ImageChops

    tool = shutil.which("pdftoppm")
    if not tool:
        raise ElementError("pdftoppm (poppler-utils) is not here, so there is no picture.")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [tool, "-r", str(dpi), "-png", str(pdf), f"{tmp}/p"], check=True, timeout=120
        )
        pages = []
        for path in sorted(Path(tmp).glob("p*.png")):
            page = Image.open(path).convert("RGB")
            box = ImageChops.difference(page, Image.new("RGB", page.size, "white")).getbbox()
            if box:
                edge = int(dpi * 0.35)
                pages.append(
                    page.crop(
                        (0, max(0, box[1] - edge), page.width, min(page.height, box[3] + edge))
                    )
                )
    width = max(p.width for p in pages)
    gap = 24
    sheet = Image.new(
        "RGB", (width, sum(p.height for p in pages) + gap * (len(pages) - 1)), "#d9d9d9"
    )
    y = 0
    for page in pages:
        sheet.paste(page, ((width - page.width) // 2, y))
        y += page.height + gap
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target)


def print_list() -> None:
    """The catalogue: id, name and when to take it, under the group headings."""
    group = None

    def order(element: Element) -> tuple[str, bool, str]:
        return element.path.parent.name, element.head.get("Tier") != "core", element.id

    print("* = most papers need it; the others are for the special case they name.")
    for element in sorted(elements().values(), key=order):
        head = element.head
        if head.get("Group") != group:
            group = head.get("Group")
            print(f"\n{group}")
        star = "*" if head.get("Tier") == "core" else " "
        print(f"{star} {element.id:<22} {head.get('Name', '')}. {head.get('Use', '')}")


def run(args: argparse.Namespace) -> int:
    """Do what the command line asks."""
    if args.list:
        print_list()
        return 0
    if args.preamble is not None:
        print(preamble_for([get_element(name).head for name in args.preamble]), end="")
        return 0
    if args.example:
        path = get_element(args.example).path
        if not args.png:
            print(path.read_text(encoding="utf-8"), end="")
            return 0
    else:
        path = Path(args.check)
        if not path.is_file():
            raise ElementError(f"{path} is not a file")
    tex = path.read_text(encoding="utf-8")
    own = path.resolve().is_relative_to(TEMPLATES)
    frames = list(FRAMES) if args.frame == "all" else [args.frame]
    failed = False
    for frame in frames:
        with tempfile.TemporaryDirectory(prefix="latex-gen-") as tmp:
            pdf, faults = check(
                tex, folder=path.resolve().parent, out=Path(tmp), frame=frame, own_template=own
            )
            # One wrong brace makes twenty errors; the first ones are the ones to read.
            for fault in faults[:MAX_FAULTS]:
                print(f"{path.name} [{frame}]: {fault}", file=sys.stderr)
            if len(faults) > MAX_FAULTS:
                print(
                    f"{path.name} [{frame}]: and {len(faults) - MAX_FAULTS} more", file=sys.stderr
                )
            failed = failed or bool(faults)
            if args.png and frame == frames[0] and pdf.exists():
                write_png(pdf, Path(args.png))
    if not failed:
        print(f"{path.name}: fine ({', '.join(frames)})")
    return 2 if failed else 0


def main() -> int:
    """Parse the command line; a fault is a message and exit code 2."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--list", action="store_true", help="every element with the case it is for")
    what.add_argument("--example", metavar="ID", help="print one element")
    what.add_argument(
        "--preamble", metavar="ID", nargs="*", help="preamble lines for these elements"
    )
    what.add_argument("--check", metavar="FILE", help="a filled-in element, or a whole paper")
    parser.add_argument("--png", metavar="OUT", help="also write the page as a picture")
    parser.add_argument(
        "--frame",
        choices=[*FRAMES, "all"],
        default="article",
        help="the paper around an element: the generic one or the Springer Nature class",
    )
    try:
        return run(parser.parse_args())
    except ElementError as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
