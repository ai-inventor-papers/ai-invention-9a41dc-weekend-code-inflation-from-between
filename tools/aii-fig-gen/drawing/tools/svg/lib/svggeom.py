"""Geometry of a hand-written SVG for the svg set: canvas size, boxes (data-box), transforms, named ports."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_NUM_RE = re.compile(NUM)
_TRANSFORM_RE = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")
_ID_RE = re.compile(r"([0-9A-Za-z_])+")
_PRIMITIVES = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text"}


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def numbers(text: str | None) -> list[float]:
    return [float(x) for x in _NUM_RE.findall(text or "")]


def _one(text: str | None, default: float = 0.0) -> float:
    vals = numbers(text)
    return vals[0] if vals else default


# Affine matrix (a, b, c, d, e, f): x' = a*x + c*y + e, y' = b*x + d*y + f.
Matrix = tuple[float, float, float, float, float, float]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def compose(m1: Matrix, m2: Matrix) -> Matrix:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def apply(m: Matrix, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def transform_matrix(text: str | None) -> Matrix:
    m = IDENTITY
    for name, args in _TRANSFORM_RE.findall(text or ""):
        v = numbers(args)
        if name == "translate":
            t = (1, 0, 0, 1, v[0] if v else 0.0, v[1] if len(v) > 1 else 0.0)
        elif name == "scale":
            sx = v[0] if v else 1.0
            sy = v[1] if len(v) > 1 else sx
            t = (sx, 0, 0, sy, 0, 0)
        elif name == "rotate":
            ang = math.radians(v[0] if v else 0.0)
            cs, sn = math.cos(ang), math.sin(ang)
            r = (cs, sn, -sn, cs, 0, 0)
            if len(v) >= 3:
                cx, cy = v[1], v[2]
                t = compose(compose((1, 0, 0, 1, cx, cy), r), (1, 0, 0, 1, -cx, -cy))
            else:
                t = r
        elif name == "skewX":
            t = (1, 0, math.tan(math.radians(v[0] if v else 0.0)), 1, 0, 0)
        elif name == "skewY":
            t = (1, math.tan(math.radians(v[0] if v else 0.0)), 0, 1, 0, 0)
        elif name == "matrix":
            if len(v) >= 6:
                t = (v[0], v[1], v[2], v[3], v[4], v[5])
            else:
                t = IDENTITY
        else:
            t = IDENTITY
        m = compose(m, t)
    return m


def transform_bbox(
    m: Matrix, x1: float, y1: float, x2: float, y2: float
) -> tuple[float, float, float, float]:
    pts = [apply(m, x, y) for x in (x1, x2) for y in (y1, y2)]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def union(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def _bezier(p0, c1, c2, p1, n: int = 24):
    """Points along a cubic (p1 is the end; quadratic if c2 is None and p1 is the control)."""
    out = []
    for j in range(1, n + 1):
        t, u = j / n, 1 - j / n
        if c2 is None:
            x = u * u * p0[0] + 2 * u * t * c1[0] + t * t * p1[0]
            y = u * u * p0[1] + 2 * u * t * c1[1] + t * t * p1[1]
        else:
            x = u**3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * p1[0]
            y = u**3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * p1[1]
        out.append((x, y))
    return out


def _arc(cur, rx, ry, phi, large, sweep, end):
    """Points along an SVG elliptical arc (endpoint parameterisation)."""
    x0, y0 = cur
    x1, y1 = end
    rx, ry = abs(rx), abs(ry)
    if rx <= 0 or ry <= 0 or (abs(x0 - x1) < 1e-9 and abs(y0 - y1) < 1e-9):
        return [end]
    phi = math.radians(phi % 360.0)
    c, s = math.cos(phi), math.sin(phi)
    dx, dy = (x0 - x1) / 2.0, (y0 - y1) / 2.0
    xp = c * dx + s * dy
    yp = -s * dx + c * dy
    lam = xp * xp / (rx * rx) + yp * yp / (ry * ry)
    if lam > 1.0:
        k = math.sqrt(lam)
        rx, ry = rx * k, ry * k
    rx2, ry2, xp2, yp2 = rx * rx, ry * ry, xp * xp, yp * yp
    den = rx2 * yp2 + ry2 * xp2
    if den == 0:
        return [end]
    coef = (-1.0 if bool(large) == bool(sweep) else 1.0) * math.sqrt(
        max(0.0, (rx2 * ry2 - rx2 * yp2 - ry2 * xp2) / den)
    )
    cxp = coef * rx * yp / ry
    cyp = coef * (-ry * xp / rx)
    cx = c * cxp - s * cyp + (x0 + x1) / 2.0
    cy = s * cxp + c * cyp + (y0 + y1) / 2.0
    th1 = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
    th2 = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx)
    delta = th2 - th1
    if sweep and delta < 0:
        delta += 2 * math.pi
    elif not sweep and delta > 0:
        delta -= 2 * math.pi
    out = []
    for j in range(1, 25):
        th = th1 + delta * j / 24.0
        out.append(
            (
                cx + rx * math.cos(th) * c - ry * math.sin(th) * s,
                cy + rx * math.cos(th) * s + ry * math.sin(th) * c,
            )
        )
    return out


def _path_bbox(d: str) -> tuple[float, float, float, float] | None:
    """Bounds of an SVG path, reading every command: M L H V C S Q T A Z, relative too."""
    tokens = re.findall(NUM + r"|[A-Za-z]", d or "")
    xs, ys = [], []

    def add(p):
        xs.append(p[0])
        ys.append(p[1])

    i = 0
    cur = start = (0.0, 0.0)
    last = None
    cmd = None
    prev = None

    def take(k):
        nonlocal i
        if i + k > len(tokens) or any(t.isalpha() for t in tokens[i : i + k]):
            return None
        v = [float(t) for t in tokens[i : i + k]]
        i += k
        return v

    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            prev = t
            i += 1
            if t in "Zz":
                if cur != start:
                    add(start)
                cur = start
                last = cur
                cmd = None
            continue
        if cmd is None:
            i += 1
            continue
        up, rel = cmd.upper(), cmd.islower()
        if up == "M":
            v = take(2)
            if v is None:
                cmd = None
                continue
            cur = (cur[0] + v[0], cur[1] + v[1]) if rel else (v[0], v[1])
            start = cur
            add(cur)
            last = cur
            cmd = "l" if rel else "L"
        elif up == "L":
            v = take(2)
            if v is None:
                cmd = None
                continue
            cur = (cur[0] + v[0], cur[1] + v[1]) if rel else (v[0], v[1])
            add(cur)
            last = cur
        elif up == "H":
            v = take(1)
            if v is None:
                cmd = None
                continue
            cur = (cur[0] + v[0] if rel else v[0], cur[1])
            add(cur)
            last = cur
        elif up == "V":
            v = take(1)
            if v is None:
                cmd = None
                continue
            cur = (cur[0], cur[1] + v[0] if rel else v[0])
            add(cur)
            last = cur
        elif up == "C":
            v = take(6)
            if v is None:
                cmd = None
                continue
            c1 = (cur[0] + v[0], cur[1] + v[1]) if rel else (v[0], v[1])
            c2 = (cur[0] + v[2], cur[1] + v[3]) if rel else (v[2], v[3])
            end = (cur[0] + v[4], cur[1] + v[5]) if rel else (v[4], v[5])
            for q in _bezier(cur, c1, c2, end):
                add(q)
            cur, last = end, c2
        elif up == "S":
            v = take(4)
            if v is None:
                cmd = None
                continue
            if prev and prev.upper() in ("C", "S") and last is not None:
                c1 = (2 * cur[0] - last[0], 2 * cur[1] - last[1])
            else:
                c1 = cur
            c2 = (cur[0] + v[0], cur[1] + v[1]) if rel else (v[0], v[1])
            end = (cur[0] + v[2], cur[1] + v[3]) if rel else (v[2], v[3])
            for q in _bezier(cur, c1, c2, end):
                add(q)
            cur, last = end, c2
        elif up == "Q":
            v = take(4)
            if v is None:
                cmd = None
                continue
            c1 = (cur[0] + v[0], cur[1] + v[1]) if rel else (v[0], v[1])
            end = (cur[0] + v[2], cur[1] + v[3]) if rel else (v[2], v[3])
            for q in _bezier(cur, c1, None, end):
                add(q)
            cur, last = end, c1
        elif up == "T":
            v = take(2)
            if v is None:
                cmd = None
                continue
            if prev and prev.upper() in ("Q", "T") and last is not None:
                c1 = (2 * cur[0] - last[0], 2 * cur[1] - last[1])
            else:
                c1 = cur
            end = (cur[0] + v[0], cur[1] + v[1]) if rel else (v[0], v[1])
            for q in _bezier(cur, c1, None, end):
                add(q)
            cur, last = end, c1
        elif up == "A":
            v = take(7)
            if v is None:
                cmd = None
                continue
            end = (cur[0] + v[5], cur[1] + v[6]) if rel else (v[5], v[6])
            for q in _arc(cur, v[0], v[1], v[2], bool(v[3]), bool(v[4]), end):
                add(q)
            cur, last = end, cur
        else:
            cmd = None
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def primitive_local(el: ET.Element, tag: str) -> tuple[float, float, float, float] | None:
    a = el.attrib
    if tag == "rect":
        x, y = _one(a.get("x")), _one(a.get("y"))
        w, h = _one(a.get("width")), _one(a.get("height"))
        if w == 0 or h == 0:
            return None
        return x, y, x + w, y + h
    if tag == "circle":
        cx, cy, r = _one(a.get("cx")), _one(a.get("cy")), _one(a.get("r"))
        return cx - r, cy - r, cx + r, cy + r
    if tag == "ellipse":
        cx, cy = _one(a.get("cx")), _one(a.get("cy"))
        rx, ry = _one(a.get("rx")), _one(a.get("ry"))
        return cx - rx, cy - ry, cx + rx, cy + ry
    if tag == "line":
        return (
            min(_one(a.get("x1")), _one(a.get("x2"))),
            min(_one(a.get("y1")), _one(a.get("y2"))),
            max(_one(a.get("x1")), _one(a.get("x2"))),
            max(_one(a.get("y1")), _one(a.get("y2"))),
        )
    if tag in ("polyline", "polygon"):
        v = numbers(a.get("points"))
        if len(v) < 2:
            return None
        xs, ys = v[0::2], v[1::2]
        return min(xs), min(ys), max(xs), max(ys)
    if tag == "path":
        return _path_bbox(a.get("d"))
    if tag == "text":
        # Glyph boxes come from the browser extractor; here a rough estimate in user units.
        x, y = _one(a.get("x")), _one(a.get("y"))
        size = _one(a.get("font-size"), 36.0)
        txt = "".join(el.itertext())
        w = size * 0.58 * len(txt) + 4
        return x - 2, y - size * 0.85, x + w, y + size * 0.25
    return None


@dataclass
class Box:
    id: str
    box: tuple[float, float, float, float]
    kind: str
    parent: str | None


class SvgGeom:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.root = ET.parse(path).getroot()  # noqa: S314 - the run's own source file
        if local_name(self.root.tag) != "svg":
            raise ValueError("the root element must be <svg>")
        vb = numbers(self.root.attrib.get("viewBox"))
        w_attr = numbers(self.root.attrib.get("width"))
        h_attr = numbers(self.root.attrib.get("height"))
        if len(vb) >= 4 and vb[2] > 0 and vb[3] > 0:
            self.vx, self.vy, self.W, self.H = vb[0], vb[1], vb[2], vb[3]
        elif w_attr and h_attr and w_attr[0] > 0 and h_attr[0] > 0:
            self.vx, self.vy, self.W, self.H = 0.0, 0.0, w_attr[0], h_attr[0]
        else:
            raise ValueError('the <svg> root needs viewBox="0 0 W H" (or width and height)')
        self._by_id: dict[str, ET.Element] = {}
        for el in self.root.iter():
            ident = el.attrib.get("id")
            if ident and ident not in self._by_id:
                self._by_id[ident] = el
        self.boxes: list[Box] = []
        self._walk(self.root, IDENTITY)

    def _use_bbox(self, use: ET.Element, m: Matrix) -> tuple[float, float, float, float] | None:
        """A symbol placed by <use x=.. y=.. width=.. height=..>."""
        href = use.attrib.get("href") or use.attrib.get("{http://www.w3.org/1999/xlink}href") or ""
        target = self._by_id.get(href.lstrip("#"))
        if target is None:
            return None
        vb = numbers(target.attrib.get("viewBox"))
        a = use.attrib
        x, y = _one(a.get("x")), _one(a.get("y"))
        w = _one(a.get("width"), vb[2] if len(vb) >= 4 else _one(target.attrib.get("width")))
        h = _one(a.get("height"), vb[3] if len(vb) >= 4 else _one(target.attrib.get("height")))
        if len(vb) >= 4 and vb[2] > 0 and vb[3] > 0 and w > 0 and h > 0:
            sm = compose(
                compose(m, (1, 0, 0, 1, x, y)),
                (w / vb[2], 0, 0, h / vb[3], -vb[0] * w / vb[2], -vb[1] * h / vb[3]),
            )
        else:
            sm = compose(m, (1, 0, 0, 1, x, y))
        return self._children_bbox(target, sm)

    def _children_bbox(self, el: ET.Element, m: Matrix) -> tuple[float, float, float, float] | None:
        found = None
        for child in el:
            tag = local_name(child.tag)
            if tag in ("defs", "title", "desc", "style", "metadata", "text"):
                continue
            cm = compose(m, transform_matrix(child.attrib.get("transform")))
            b = self._elem_bbox(child, cm)
            if b is not None:
                found = b if found is None else union(found, b)
        return found

    def _elem_bbox(self, el: ET.Element, m: Matrix) -> tuple[float, float, float, float] | None:
        tag = local_name(el.tag)
        if tag in ("rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text"):
            loc = primitive_local(el, tag)
            return transform_bbox(m, *loc) if loc else None
        if tag == "use":
            return self._use_bbox(el, compose(m, transform_matrix(el.attrib.get("transform"))))
        if tag in ("g", "svg", "symbol"):
            return self._children_bbox(el, m)
        return None

    def _walk(self, el: ET.Element, m_parent: Matrix) -> None:
        m = compose(m_parent, transform_matrix(el.attrib.get("transform")))
        ident = el.attrib.get("data-box")
        if ident:
            b = self._elem_bbox(el, m)
            if b is None:
                raise ValueError(f'data-box="{ident}" has no measurable shape inside it')
            x1, y1, x2, y2 = b
            if x1 < -0.5 or y1 < -0.5 or x2 > self.W + 0.5 or y2 > self.H + 0.5:
                raise ValueError(
                    f'box "{ident}" leaves the canvas: [{x1:.1f},{y1:.1f},{x2:.1f},{y2:.1f}]'
                )
            kind = el.attrib.get("data-kind") or ("panel" if ident else "box")
            self.boxes.append(Box(ident, (x1, y1, x2, y2), kind, el.attrib.get("data-parent")))
        for child in el:
            if local_name(child.tag) in ("defs", "symbol", "title", "desc"):
                continue
            self._walk(child, m)

    def by_id(self) -> dict[str, Box]:
        out: dict[str, Box] = {}
        for b in self.boxes:
            if b.id in out:
                raise ValueError(f'data-box id "{b.id}" appears twice')
            out[b.id] = b
        return out


def port_of(box: Box, spec: str) -> tuple[float, float, str, tuple[float, float]]:
    """(x, y, base side, outward normal) for left/right/top/bottom or side:k/n."""
    side, frac = spec, None
    if ":" in spec:
        side, frac = spec.split(":", 1)
    side = side.strip()
    x1, y1, x2, y2 = box.box
    if frac is not None:
        m = re.fullmatch(r"(\d+)/(\d+)", frac.strip())
        if not m:
            raise ValueError(f"port \"{spec}\": the part after ':' must be k/n, like right:2/3")
        k, n = int(m.group(1)), int(m.group(2))
        if n < 2 or k <= 0 or k >= n:
            raise ValueError(f'port "{spec}": k/n needs 0 < k < n, like 1/3 or 2/3')
        f = k / n
    else:
        f = 0.5
    if side == "left":
        return x1, y1 + f * (y2 - y1), "left", (-1.0, 0.0)
    if side == "right":
        return x2, y1 + f * (y2 - y1), "right", (1.0, 0.0)
    if side == "top":
        return x1 + f * (x2 - x1), y1, "top", (0.0, -1.0)
    if side == "bottom":
        return x1 + f * (x2 - x1), y2, "bottom", (0.0, 1.0)
    raise ValueError(f'port "{spec}": side must be left, right, top or bottom')


def parse_endpoint(
    text: str, boxes: dict[str, Box]
) -> tuple[float, float, str, tuple[float, float], str, str]:
    """\"encoder:right\" or \"encoder:right:2/3\" -> coords, side, outward, box id, port text."""
    parts = text.split(":")
    if len(parts) < 2 or len(parts) > 3:
        raise ValueError(
            f'port "{text}": write box:side or box:side:k/n, like encoder:right or decoder:left:2/3'
        )
    ident = parts[0].strip()
    if ident not in boxes:
        raise ValueError(
            f'port "{text}": no box with data-box="{ident}"; boxes: {", ".join(boxes)}'
        )
    spec = ":".join(parts[1:])
    x, y, side, out = port_of(boxes[ident], spec)
    return x, y, side, out, ident, spec.strip()


def port_names(box: Box, n: int = 3) -> list[tuple[str, float, float]]:
    """Base ports and k/n places 1..n-1 on every side."""
    rows: list[tuple[str, float, float]] = []
    for side in ("left", "right", "top", "bottom"):
        x, y, _s, _o = port_of(box, side)
        rows.append((side, x, y))
        for k in range(1, n):
            x, y, _s, _o = port_of(box, f"{side}:{k}/{n}")
            rows.append((f"{side}:{k}/{n}", x, y))
    return rows
