"""Body-text measures for Stack Exchange question posts.

Definitions follow the experiment protocol:

* raw characters        = non-whitespace visible characters after markup is stripped
                          (outside-code characters + code-block characters)
* code-block characters = non-whitespace visible characters inside HTML <pre> elements
* outside-code chars    = raw characters - code-block characters
* prose words           = whitespace-separated tokens outside <pre>
* code share            = code-block characters / raw characters (undefined when raw == 0)

HTML is parsed with the standard-library html.parser.HTMLParser with
convert_charrefs=True.  Block-level tags outside <pre> contribute one whitespace
boundary at their start and end so that adjacent block text does not fuse into a
single prose token; inline tags contribute no separator.  Comments are ignored.
Stand-alone fence-delimiter lines (a line made only of three or more backticks or
tildes, optionally surrounded by whitespace) are removed from outside-pre text
before counting.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from html.parser import HTMLParser

# Block-level tags named by the protocol (h1..h6 included as a family).
BLOCK_TAGS = frozenset(
    {
        "p", "div", "li", "ul", "ol",
        "h1", "h2", "h3", "h4", "h5", "h6",
        "blockquote", "br", "hr",
        "table", "tr", "td", "th", "dl", "dt", "dd",
        "section", "article", "header", "footer", "aside", "main", "nav",
        "center",
    }
)

# A stand-alone fence delimiter line: optional leading/trailing horizontal
# whitespace and at least three backticks or tildes, nothing else.
_FENCE_LINE_RE = re.compile(r"^[ \t\f\r\v]*((`{3,})|(~{3,}))[ \t\f\r\v]*$")


def clean_outside_fences(text: str) -> str:
    """Drop stand-alone triple-backtick or triple-tilde fence delimiter lines."""
    if not text:
        return ""
    kept = []
    for line in text.splitlines():
        if _FENCE_LINE_RE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept)


def _nonspace_count(text: str) -> int:
    """Number of characters that are not Unicode whitespace.

    str.split() splits on runs of Unicode whitespace (including NBSP); summing
    token lengths therefore counts the non-whitespace characters directly.
    """
    if not text:
        return 0
    return sum(len(tok) for tok in text.split())


class _BodyHTMLParser(HTMLParser):
    """Accumulate visible text inside and outside <pre> elements."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pre_depth = 0
        self.plain_parts: list[str] = []
        self.code_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # attrs unused
        t = tag.lower()
        if t == "pre":
            self.pre_depth += 1
        elif self.pre_depth == 0 and t in BLOCK_TAGS:
            self.plain_parts.append(" ")

    def handle_startendtag(self, tag: str, attrs) -> None:  # <br/>, <hr/>
        t = tag.lower()
        if t == "pre":
            # Self-closed <pre/> has no content and leaves depth unchanged.
            return
        if self.pre_depth == 0 and t in BLOCK_TAGS:
            self.plain_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "pre":
            if self.pre_depth > 0:
                self.pre_depth -= 1
        elif self.pre_depth == 0 and t in BLOCK_TAGS:
            self.plain_parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self.pre_depth > 0:
            self.code_parts.append(data)
        else:
            self.plain_parts.append(data)

    def handle_comment(self, data: str) -> None:
        return

    def handle_decl(self, decl: str) -> None:
        return

    def handle_pi(self, data: str) -> None:
        return

    def unknown_decl(self, data: str) -> None:
        return

    def handle_entityref(self, name: str) -> None:
        # convert_charrefs=True routes most entities through handle_data, but
        # keep a defensive path if an entity is seen at the end of input.
        text = f"&{name};"
        if self.pre_depth > 0:
            self.code_parts.append(text)
        else:
            self.plain_parts.append(text)

    def handle_charref(self, name: str) -> None:
        text = f"&#{name};"
        if self.pre_depth > 0:
            self.code_parts.append(text)
        else:
            self.plain_parts.append(text)


@dataclass(frozen=True)
class Measure:
    raw_chars: int
    code_chars: int
    outside_chars: int
    prose_words: int
    code_share: Optional[float]


def measure_html(html_text: str) -> Measure:
    """Measure visible body structure of an HTML fragment.

    The input is treated as the already-rendered HTML body.  Character
    references are decoded once by HTMLParser (convert_charrefs=True).
    """
    parser = _BodyHTMLParser()
    parser.feed(html_text or "")
    parser.close()

    plain_raw = "".join(parser.plain_parts)
    code_raw = "".join(parser.code_parts)

    plain_clean = clean_outside_fences(plain_raw)

    code_chars = _nonspace_count(code_raw)
    outside_chars = _nonspace_count(plain_clean)
    raw_chars = code_chars + outside_chars
    prose_words = len(plain_clean.split())

    if code_chars < 0 or outside_chars < 0 or raw_chars < code_chars:
        raise ValueError(
            f"inconsistent counts: code={code_chars} outside={outside_chars} raw={raw_chars}"
        )
    if raw_chars > 0:
        share = code_chars / raw_chars
    else:
        share = None
    if share is not None and not (0.0 <= share <= 1.0):
        raise ValueError(f"code share out of [0,1]: {share}")

    return Measure(
        raw_chars=raw_chars,
        code_chars=code_chars,
        outside_chars=outside_chars,
        prose_words=prose_words,
        code_share=share,
    )


def render_markdown(text: Optional[str]) -> str:
    """Render initial-body raw Markdown to HTML with Python-Markdown fenced_code.

    This is the single documented renderer used for edited / multi-revision
    questions (and for the parser audit's rendered-Markdown route).
    """
    import markdown  # imported lazily so measure_html stays dependency-light

    return markdown.markdown(text or "", extensions=["fenced_code"])


def measure_markdown(text: Optional[str]) -> Measure:
    """Render raw Markdown with Python-Markdown (fenced_code) and measure."""
    return measure_html(render_markdown(text))


def calibration_targets() -> dict:
    """Fixed calibration targets from the protocol (for diagnostics / tests)."""
    return {
        1509657: {
            "owner": 217641,
            "day_label": "weekday",
            "raw_chars": 504,
            "code_chars": 146,
            "outside_chars": 358,
            "prose_words": 72,
            "share_rounded_3dp": 0.290,
        },
        1509701: {
            "owner": 217641,
            "day_label": "weekend",
            "raw_chars": 584,
            "code_chars": 0,
            "outside_chars": 584,
            "prose_words": 114,
            "share_rounded_3dp": 0.0,
        },
    }
