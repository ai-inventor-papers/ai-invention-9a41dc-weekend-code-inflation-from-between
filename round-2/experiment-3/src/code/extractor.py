#!/usr/bin/env python3
"""Canonical HTML body-count extractor for the Ask Ubuntu weekend-length study.

Fixed measure definitions (shared protocol):
  raw characters        = non-whitespace visible characters after stripping tags,
                          decoding entities and removing fence-only lines
  code-block characters = non-whitespace visible characters inside <pre> elements
  outside-code chars    = raw minus code-block
  prose words           = whitespace-separated tokens outside <pre> (after
                          dropping fence-only lines)
  code share            = code-block chars / raw chars (undefined when raw == 0)

The canonical route (``regex_block``) implements the implementation pseudocode
word for word.  A few principled global variants exist ONLY so that the
calibration gate can diagnose a mismatch without ever special-casing question
IDs; the frozen variant is recorded in results/method_notes.md.
"""
from __future__ import annotations

import html as htmlmod
import re
from html.parser import HTMLParser
from typing import NamedTuple

PRE_RE = re.compile(r"<pre\b[^>]*>.*?</pre>", flags=re.I | re.S)
BOUNDARY_RE = re.compile(
    r"</?(?:p|div|br|li|ul|ol|blockquote|h[1-6]|pre|table|tr|td|th|section|"
    r"article|header|footer|hr|dl|dt|dd)\b[^>]*>",
    flags=re.I,
)
BR_RE = re.compile(r"<br\b[^>]*>", flags=re.I)
TAG_RE = re.compile(r"<[^>]+>")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


class Counts(NamedTuple):
    raw: int
    code: int
    outside: int
    prose: int

    @property
    def share(self) -> float:
        return (self.code / self.raw) if self.raw > 0 else float("nan")


def non_ws_count(text: str) -> int:
    """Count characters that are not Unicode whitespace (str.isspace)."""
    return sum(1 for ch in text if not ch.isspace())


def _strip_tags_decode(text: str) -> str:
    """Remove remaining HTML tags, then decode HTML entities."""
    return htmlmod.unescape(TAG_RE.sub("", text))


def counts_from_html_regex(
    html_body: str,
    *,
    block_space: bool = True,
    br_space: bool = False,
    drop_fence_from_raw: bool = False,
) -> Counts:
    """Regex route implementing the pseudocode counts_from_html.

    block_space=True  : block-boundary tags (including <br>) become " ".
    block_space=False : all remaining tags become "" (tight route); if
                        br_space=True only <br> tags become " ".
    """
    pre_blocks = PRE_RE.findall(html_body)
    code_text = "".join(_strip_tags_decode(pb) for pb in pre_blocks)
    code_chars = non_ws_count(code_text)

    no_pre = PRE_RE.sub(" ", html_body)
    if block_space:
        no_pre = BOUNDARY_RE.sub(" ", no_pre)
    elif br_space:
        no_pre = BR_RE.sub(" ", no_pre)
    no_pre = _strip_tags_decode(no_pre)
    lines = [ln for ln in no_pre.splitlines() if not FENCE_RE.match(ln)]
    outside_text = " ".join(lines)
    prose_words = len(outside_text.split())

    all_text = html_body
    if drop_fence_from_raw:
        all_text = "\n".join(
            ln for ln in all_text.splitlines() if not FENCE_RE.match(ln)
        )
    if block_space:
        all_visible = BOUNDARY_RE.sub(" ", all_text)
    elif br_space:
        all_visible = BR_RE.sub(" ", all_text)
    else:
        all_visible = all_text
    all_visible = _strip_tags_decode(all_visible)
    raw_chars = non_ws_count(all_visible)
    return Counts(raw_chars, code_chars, raw_chars - code_chars, prose_words)


BLOCK_TAGS = {
    "p", "div", "br", "li", "ul", "ol", "blockquote",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "pre", "table", "tr", "td", "th", "section", "article",
    "header", "footer", "hr", "dl", "dt", "dd",
}


class _BodyParser(HTMLParser):
    """HTMLParser route: block-boundary tags emit a space separator outside <pre>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_pre = False
        self.pre_depth = 0
        self.code_parts: list[str] = []
        self.out_parts: list[str] = []

    def _emit(self, text: str) -> None:
        if self.in_pre:
            self.code_parts.append(text)
        else:
            self.out_parts.append(text)

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag == "pre":
            self.in_pre = True
            self.pre_depth += 1
        elif tag in BLOCK_TAGS:
            self._emit(" ")

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() == "pre":
            self.handle_endtag("pre")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "pre":
            self.pre_depth = max(0, self.pre_depth - 1)
            if self.pre_depth == 0:
                self.in_pre = False
        elif tag in BLOCK_TAGS:
            self._emit(" ")

    def handle_data(self, data: str) -> None:
        self._emit(data)

    def handle_entityref(self, name: str) -> None:  # convert_charrefs handles these
        self._emit(htmlmod.unescape("&" + name + ";"))

    def handle_charref(self, name: str) -> None:
        self._emit(htmlmod.unescape("&#" + name + ";"))


def counts_from_html_parser(html_body: str) -> Counts:
    """HTMLParser-based principled variant with block-boundary separators."""
    parser = _BodyParser()
    parser.feed(html_body)
    parser.close()
    code_text = "".join(parser.code_parts)
    code_chars = non_ws_count(code_text)
    outside_raw = "".join(parser.out_parts)
    lines = [ln for ln in outside_raw.splitlines() if not FENCE_RE.match(ln)]
    prose_words = len(" ".join(lines).split())
    raw_chars = non_ws_count(code_text) + non_ws_count(outside_raw)
    return Counts(raw_chars, code_chars, raw_chars - code_chars, prose_words)


# Ordered variant list: canonical first, then principled diagnostics.  Calibration
# freezes the first variant reproducing both checked questions exactly.
VARIANTS: dict[str, callable] = {
    "regex_block": lambda h: counts_from_html_regex(h, block_space=True),
    "regex_tight": lambda h: counts_from_html_regex(h, block_space=False),
    "regex_br_space": lambda h: counts_from_html_regex(
        h, block_space=False, br_space=True
    ),
    "regex_block_drop_fence_raw": lambda h: counts_from_html_regex(
        h, block_space=True, drop_fence_from_raw=True
    ),
    "htmlparser_block": counts_from_html_parser,
}

CANONICAL_VARIANT = "regex_block"


def extract_counts(html_body: str, variant: str = CANONICAL_VARIANT) -> Counts:
    """Extract the four counts using the named extractor variant."""
    try:
        return VARIANTS[variant](html_body)
    except KeyError as exc:
        raise ValueError(f"unknown extractor variant: {variant!r}") from exc


def matches_check(counts: Counts, expected: dict) -> bool:
    """Exact equality of code/raw/outside/prose and 3-decimal code share."""
    if counts.raw == 0:
        share_ok = expected["share"] == 0.0
    else:
        share_ok = round(counts.code / counts.raw, 3) == round(expected["share"], 3)
    return (
        counts.code == expected["code"]
        and counts.raw == expected["raw"]
        and counts.outside == expected["outside"]
        and counts.prose == expected["prose"]
        and share_ok
    )


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) != 2:
        print("usage: extractor.py <json with {'html': ..., 'variant': ...}>")
        sys.exit(2)
    spec = json.loads(sys.argv[1])
    c = extract_counts(spec["html"], spec.get("variant", CANONICAL_VARIANT))
    print(json.dumps({
        "variant": spec.get("variant", CANONICAL_VARIANT),
        "raw": c.raw, "code": c.code, "outside": c.outside,
        "prose": c.prose, "share": (round(c.share, 6) if c.raw else None),
    }))
