#!/usr/bin/env python3
"""Documented body-measure counting convention for Ask Ubuntu question bodies.

Convention (primary, `block_only`):
  * Parse the HTML body fragment with html.parser.HTMLParser(convert_charrefs=True).
    XML attribute decoding already decoded XML entities once; the HTML parser decodes
    HTML character references exactly once more (so `&amp;lt;` -> `&lt;` visible text).
  * A newline boundary is emitted to the outside-code text buffer for block-level tags
    (p, div, li, ul, ol, blockquote, pre, h1..h6, br, hr, table, tr, td, th, tbody,
    thead, tfoot, dl, dt, dd, address, article, aside, details, figcaption, figure,
    footer, header, main, nav, section, summary, form, fieldset) only when pre_depth==0,
    and around every start/end of <pre>. Self-closing block tags (e.g. <br/>) count as
    boundaries once. Inline tags (a, span, code, b, i, strong, em, sub, sup, img, u,
    small, ...) never create boundaries; their text belongs to outside-code.
  * Data inside <pre> (pre_depth > 0) goes to the code-block buffer; everything else goes
    to the outside-code buffer. Comments, script/style contents, declarations and
    processing instructions are ignored.
  * Fence lines are dropped from both buffers: a line whose first non-space/tab characters
    are three or more backticks or three or more tildes is removed entirely.
  * raw = non-whitespace characters in (outside + code) = outside + code with outside/code
    being non-whitespace character counts; prose = len(outside.split()); code share =
    code/raw when raw > 0 (undefined otherwise).

Alternative conventions (`all_tags`, `no_boundary`) exist solely to diagnose a
calibration prose mismatch and are recorded; one convention must reproduce BOTH checked
questions exactly and is then applied uniformly.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser

BLOCK_TAGS = frozenset(
    "p div li ul ol blockquote pre h1 h2 h3 h4 h5 h6 br hr table tr td th tbody "
    "thead tfoot dl dt dd address article aside details figcaption figure footer "
    "header main nav section summary form fieldset".split()
)
SKIP_CONTENT_TAGS = frozenset(("script", "style"))
FENCE_LINE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
_WS_RE = re.compile(r"\s+")


def remove_fence_lines(text: str) -> str:
    if "`" not in text and "~" not in text:
        return text
    lines = text.split("\n")
    kept = [ln for ln in lines if not FENCE_LINE_RE.match(ln)]
    if len(kept) == len(lines):
        return text
    return "\n".join(kept)


def nonws_count(text: str) -> int:
    """Count characters where c.isspace() is False (equivalent to regex \\s removal)."""
    # re.sub('\\s','', text) uses Unicode whitespace classes identical to str.isspace
    # for Python str patterns; verify in self-test.
    return len(_WS_RE.sub("", text))


class _BodyCounter(HTMLParser):
    """HTML fragment counter implementing the documented convention."""

    def __init__(self, convention: str = "block_only") -> None:
        super().__init__(convert_charrefs=True)
        if convention not in ("block_only", "all_tags", "no_boundary"):
            raise ValueError(f"unknown convention {convention}")
        self.convention = convention
        self.pre_depth = 0
        self.skip_depth = 0
        self.out_chunks: list[str] = []
        self.code_chunks: list[str] = []

    def _boundary(self) -> None:
        self.out_chunks.append("\n")

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        t = tag.lower()
        if t in SKIP_CONTENT_TAGS:
            self.skip_depth += 1
            return
        if t == "pre":
            self.pre_depth += 1
            self._boundary()
            return
        if self.pre_depth == 0:
            if self.convention == "all_tags":
                self._boundary()
            elif self.convention == "block_only" and t in BLOCK_TAGS:
                self._boundary()

    def handle_startendtag(self, tag: str, attrs) -> None:  # noqa: ANN001
        t = tag.lower()
        if t in SKIP_CONTENT_TAGS:
            return
        if t == "pre":
            # empty pre: a boundary on both sides
            self._boundary()
            self._boundary()
            return
        if self.pre_depth == 0:
            if self.convention == "all_tags":
                self._boundary()
            elif self.convention == "block_only" and t in BLOCK_TAGS:
                self._boundary()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in SKIP_CONTENT_TAGS:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if t == "pre":
            if self.pre_depth > 0:
                self.pre_depth -= 1
            self._boundary()
            return
        if self.pre_depth == 0:
            if self.convention == "all_tags":
                self._boundary()
            elif self.convention == "block_only" and t in BLOCK_TAGS:
                self._boundary()

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0 or not data:
            return
        if self.pre_depth > 0:
            self.code_chunks.append(data)
        else:
            self.out_chunks.append(data)

    def handle_comment(self, data: str) -> None:
        return

    def handle_decl(self, decl: str) -> None:
        return

    def handle_pi(self, data: str) -> None:
        return

    def unknown_decl(self, data: str) -> None:
        return

    def result(self) -> dict:
        text_o = remove_fence_lines("".join(self.out_chunks))
        text_c = remove_fence_lines("".join(self.code_chunks))
        outside = nonws_count(text_o)
        code = nonws_count(text_c)
        raw = outside + code
        prose = len(text_o.split())
        share = (code / raw) if raw > 0 else None
        return {
            "raw": raw,
            "code": code,
            "outside": outside,
            "prose": prose,
            "share": share,
        }


def count_html(html: str | None, convention: str = "block_only") -> dict:
    """Count raw / code-block / outside-code / prose / share for an HTML fragment."""
    if html is None:
        html = ""
    p = _BodyCounter(convention=convention)
    p.feed(html)
    p.close()
    res = p.result()
    assert res["raw"] == res["code"] + res["outside"]
    assert res["outside"] >= 0 and res["code"] >= 0
    return res


def make_markdown_renderer():
    """Return a single pinned python-markdown renderer with fenced_code only."""
    import markdown

    md = markdown.Markdown(extensions=["fenced_code"], output_format="html")

    def render(text: str | None) -> str:
        md.reset()
        return md.convert(text or "")

    return render


# -----------------------------------------------------------------------------
# Synthetic unit tests (T1)
# -----------------------------------------------------------------------------

def _self_test() -> None:
    cases = [
        # paragraphs, inline code, pre block, entities, fence lines, br boundaries
        ("<p>Hello &amp; world <code>x=1</code>.</p><pre><code>a b\nc</code></pre>"
         "<p>Next<br>line</p>", "block_only"),
        ("<p>Use &lt;pre&gt; &amp;lt; here</p>", "block_only"),
        ("<pre><code>echo hi\n```\nmore</code></pre><p>after</p>", "block_only"),
        ("<div><span>one</span><span>two</span></div>", "block_only"),
        ("<div><span>one</span><span>two</span></div>", "all_tags"),
        ("<ul><li>alpha</li><li>beta</li></ul>", "block_only"),
        ("<pre>x</pre><pre>y</pre>", "block_only"),
        ("<pre><pre>nested</pre>tail</pre>", "block_only"),
        ("<p>a</p><br/><p>b</p><hr><p>c</p>", "block_only"),
        ("<script>var a=1;</script><p>visible</p><style>.x{}</style><p>end</p>", "block_only"),
        ("<!-- comment --><p>hi</p><?pi x?><!DECL>", "block_only"),
        ("line1\r\nline2\u00a0nbsp\ttab", "block_only"),
        ("<pre><code>\n```python\nprint(&quot;ok&quot;)\n```\n</code></pre>", "block_only"),
    ]
    for html, conv in cases:
        r = count_html(html, conv)
        assert r["raw"] == r["code"] + r["outside"] and r["outside"] >= 0
        print(f"[{conv}] {html[:80]!r} -> {r}")

    # expected hand-checked values for key cases
    r1 = count_html(cases[0][0], "block_only")
    # outside text: "Hello & world x=1.\n\nNext\nline" -> nonws: Hello(5)+&(1)+world(5)+x=1.(4)
    #   + Next(4)+ line(4) = 23; code "a b\nc" -> 4
    assert r1["outside"] == 23, r1
    assert r1["code"] == 3, r1
    assert r1["raw"] == 26, r1
    assert r1["prose"] == 6, r1

    # inline code is outside-code (only <pre> is code-block)
    r2 = count_html("<p><code>inline</code></p>", "block_only")
    assert r2["code"] == 0 and r2["outside"] == 6 and r2["raw"] == 6

    # entity double-decoding: &lt;pre&gt; visible as literal text, not a tag
    r3 = count_html("<p>x &lt;pre&gt; y</p>", "block_only")
    assert r3["code"] == 0 and r3["outside"] == 7, r3

    # prose whitespace-split semantics (Unicode NBSP is whitespace for split())
    r4 = count_html("a\u00a0b c", "block_only")
    assert r4["prose"] == 3, r4

    # make check on nonws: 'a\u00a0b c' has nonws a,b,c = 3 -> assert
    assert r4["raw"] == 3, r4

    # fence line removal in code and outside
    r5 = count_html("<pre><code>\n```python\nprint(&quot;ok&quot;)\n```\n</code></pre>", "block_only")
    assert r5["code"] == len("print(\"ok\")") == 11, r5

    # pre nesting: text after inner closes is code until outer closes
    r6 = count_html("<pre><pre>nested</pre>tail</pre><p>out</p>", "block_only")
    assert r6["code"] == 10 and r6["outside"] == 3, r6

    # script/style ignored
    r7 = count_html("<script>var a=1;</script><p>visible</p><style>.x{}</style><p>end</p>", "block_only")
    assert r7["outside"] == 10 and r7["prose"] == 2, r7

    # markdown renderer smoke
    render = make_markdown_renderer()
    h1 = render("Hello `code`.\n\n```\nblock a b\n```\n\nEnd.")
    assert "<pre>" in h1
    rc = count_html(h1)
    assert rc["code"] == len("blockab") == 7, rc
    print("markdown rendered sample:", h1)


if __name__ == "__main__":
    _self_test()
