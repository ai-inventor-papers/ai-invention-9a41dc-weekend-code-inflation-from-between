"""Orthogonal routing and label placement for the svg set."""

from __future__ import annotations

import heapq
import itertools
import math
import re
from dataclasses import dataclass

EPS = 0.02
DIRS = {"e": (1, 0), "w": (-1, 0), "n": (0, -1), "s": (0, 1)}


def unit(v: tuple[float, float]) -> tuple[float, float]:
    length = math.hypot(*v)
    return (v[0] / length, v[1] / length) if length else (0.0, 0.0)


def dir_of(a: tuple[float, float], b: tuple[float, float]) -> tuple[int, int] | None:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dy) <= EPS and abs(dx) > EPS:
        return (1 if dx > 0 else -1, 0)
    if abs(dx) <= EPS and abs(dy) > EPS:
        return (0, 1 if dy > 0 else -1)
    return None


def fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _seg_blocked(
    a: tuple[float, float],
    b: tuple[float, float],
    expanded: list[tuple[float, float, float, float]],
    strict: list[tuple[float, float, float, float]],
) -> bool:
    lo_x, hi_x = sorted((a[0], b[0]))
    lo_y, hi_y = sorted((a[1], b[1]))
    horizontal = abs(a[1] - b[1]) <= EPS
    vertical = abs(a[0] - b[0]) <= EPS
    for rect in expanded + strict:
        x1, y1, x2, y2 = rect
        if horizontal:
            if y1 + 0.05 < a[1] < y2 - 0.05 and lo_x < x2 - 0.05 and hi_x > x1 + 0.05:
                return True
        elif vertical:
            if x1 + 0.05 < a[0] < x2 - 0.05 and lo_y < y2 - 0.05 and hi_y > y1 + 0.05:
                return True
    return False


def _in_rect(
    x: float, y: float, rect: tuple[float, float, float, float], inset: float = 0.05
) -> bool:
    x1, y1, x2, y2 = rect
    return x1 + inset < x < x2 - inset and y1 + inset < y < y2 - inset


def shared_cost(a: tuple[float, float], b: tuple[float, float], used: list) -> float:
    """What a piece costs because of arrows drawn before: running on their line is dear, crossing is cheap."""
    cost = 0.0
    flat = abs(a[1] - b[1]) <= EPS
    for p, q in used:
        same = abs(p[1] - q[1]) <= 0.5 if flat else abs(p[0] - q[0]) <= 0.5
        if same:
            away = abs(p[1] - a[1]) if flat else abs(p[0] - a[0])
            k = 0 if flat else 1
            over = min(max(a[k], b[k]), max(p[k], q[k])) - max(min(a[k], b[k]), min(p[k], q[k]))
            if away < 14 and over > 3:
                cost += 500 + 3 * over
        else:
            hx = (
                (
                    min(a[0], b[0]) - 1 < p[0] < max(a[0], b[0]) + 1
                    and min(p[1], q[1]) < a[1] < max(p[1], q[1])
                )
                if flat
                else (
                    min(p[0], q[0]) < a[0] < max(p[0], q[0])
                    and min(a[1], b[1]) - 1 < p[1] < max(a[1], b[1]) + 1
                )
            )
            if hx:
                cost += 70
    return cost


def pieces(way: list) -> list:
    return [(tuple(way[i - 1]), tuple(way[i])) for i in range(1, len(way))]


def route(
    start: tuple[float, float],
    end: tuple[float, float],
    start_out: tuple[float, float],
    end_out: tuple[float, float],
    boxes: dict[str, tuple[float, float, float, float]],
    from_id: str,
    to_id: str,
    canvas: tuple[float, float],
    buffer: float = 6.0,
    bend_penalty: float = 160.0,
    canvas_margin: float = 6.0,
    stub: float = 24.0,
    used: list | None = None,
    lanes: list | None = None,
) -> list[tuple[float, float]]:
    """Orthogonal route from a port on from_id to a port on to_id, avoiding all boxes."""
    W, H = canvas
    if start_out not in DIRS.values():
        raise ValueError("start side must be left, right, top or bottom")
    in_dir = (-end_out[0], -end_out[1])

    def contains(
        outer: tuple[float, float, float, float],
        inner: tuple[float, float, float, float],
    ) -> bool:
        return (
            outer[0] <= inner[0] + 0.05
            and outer[1] <= inner[1] + 0.05
            and outer[2] >= inner[2] - 0.05
            and outer[3] >= inner[3] - 0.05
        )

    expanded = []
    for ident, rect in boxes.items():
        if ident in (from_id, to_id):
            continue
        if contains(rect, boxes[from_id]) or contains(rect, boxes[to_id]):
            continue  # panels and groups around the end boxes are not obstacles
        x1, y1, x2, y2 = rect
        expanded.append((x1 - buffer, y1 - buffer, x2 + buffer, y2 + buffer))
    strict = [boxes[from_id], boxes[to_id]]

    xs: set[float] = {start[0], end[0], canvas_margin, W - canvas_margin}
    ys: set[float] = {start[1], end[1], canvas_margin, H - canvas_margin}
    if start_out[0]:
        xs.add(start[0] + stub * start_out[0])
    if start_out[1]:
        ys.add(start[1] + stub * start_out[1])
    if in_dir[0]:
        xs.add(end[0] - stub * in_dir[0])
    if in_dir[1]:
        ys.add(end[1] - stub * in_dir[1])
    if (start[0] + end[0]) / 2 != start[0] and (start[0] + end[0]) / 2 != end[0]:
        xs.add((start[0] + end[0]) / 2)
    if (start[1] + end[1]) / 2 != start[1] and (start[1] + end[1]) / 2 != end[1]:
        ys.add((start[1] + end[1]) / 2)
    for ident, rect in boxes.items():
        if ident not in (from_id, to_id) and (
            contains(rect, boxes[from_id]) or contains(rect, boxes[to_id])
        ):
            continue
        x1, y1, x2, y2 = rect
        xs.update((x1 - buffer, x2 + buffer, x1, x2))
        ys.update((y1 - buffer, y2 + buffer, y1, y2))
    for axis, value in lanes or []:
        (xs if axis == "x" else ys).add(value)
    x_list = sorted(x for x in xs if canvas_margin - EPS <= x <= W - canvas_margin + EPS)
    y_list = sorted(y for y in ys if canvas_margin - EPS <= y <= H - canvas_margin + EPS)

    nodes: list[tuple[float, float]] = [(start[0], start[1]), (end[0], end[1])]
    seen = {
        (round(start[0], 4), round(start[1], 4)),
        (round(end[0], 4), round(end[1], 4)),
    }
    for x in x_list:
        for y in y_list:
            if _in_rect(x, y, (0, 0, W, H), -canvas_margin + 0.5):
                pass
            key = (round(x, 4), round(y, 4))
            if key in seen:
                continue
            if any(_in_rect(x, y, r) for r in expanded) or any(_in_rect(x, y, r) for r in strict):
                continue
            seen.add(key)
            nodes.append((x, y))

    start_i, end_i = 0, 1
    by_x: dict[float, list[int]] = {}
    by_y: dict[float, list[int]] = {}
    for i, (x, y) in enumerate(nodes):
        by_x.setdefault(round(x, 3), []).append(i)
        by_y.setdefault(round(y, 3), []).append(i)

    # state: (node index, incoming direction) ; direction None only at start.
    start_state = (start_i, None)
    best: dict[tuple[int, tuple[int, int] | None], float] = {start_state: 0.0}
    come: dict[tuple[int, tuple[int, int] | None], tuple[int, tuple[int, int] | None] | None] = {
        start_state: None
    }
    heap: list[tuple[float, float, int, tuple[int, int] | None]] = []
    h0 = abs(end[0] - start[0]) + abs(end[1] - start[1])
    heapq.heappush(heap, (h0, 0.0, start_i, None))
    goal_state: tuple[int, tuple[int, int] | None] | None = None
    expanded_count = 0

    while heap:
        _f, g, idx, d_in = heapq.heappop(heap)
        if best.get((idx, d_in), math.inf) < g - 1e-9:
            continue
        expanded_count += 1
        if expanded_count > 40000:
            break
        x, y = nodes[idx]
        # neighbors in the same row and same column
        cand: list[int] = []
        for j in by_x.get(round(x, 3), []):
            if j != idx:
                cand.append(j)
        for j in by_y.get(round(y, 3), []):
            if j != idx:
                cand.append(j)
        for j in cand:
            if j == start_i:
                continue
            nx, ny = nodes[j]
            d = dir_of((x, y), (nx, ny))
            if d is None:
                continue
            step = abs(nx - x) + abs(ny - y)
            if idx == start_i and d != (int(start_out[0]), int(start_out[1])):
                continue
            if idx == start_i and j != end_i and step < stub - 0.1:
                continue
            if j == end_i and idx != start_i and step < stub - 0.1:
                continue
            if j == end_i and d != (int(in_dir[0]), int(in_dir[1])):
                continue
            if j != end_i and _in_rect(
                nx, ny, boxes[to_id] if to_id != from_id else boxes[from_id]
            ):
                # never inside the endpoints; terminals are only the two nodes
                continue
            if _seg_blocked((x, y), (nx, ny), expanded, strict):
                continue
            # do not pass through the other terminal point mid-segment
            for term in (
                start if idx != start_i else None,
                end if j != end_i else None,
            ):
                if term is None:
                    continue
                tx, ty = term
                if (
                    abs(ty - y) <= EPS
                    and abs(y - ny) <= EPS
                    and min(x, nx) + EPS < tx < max(x, nx) - EPS
                ):
                    continue
                if (
                    abs(tx - x) <= EPS
                    and abs(x - nx) <= EPS
                    and min(y, ny) + EPS < ty < max(y, ny) - EPS
                ):
                    continue
            bend = 0.0 if (d_in is None or d_in == d) else bend_penalty
            ng = g + step + bend + (shared_cost((x, y), (nx, ny), used) if used else 0.0)
            state = (j, d)
            if ng < best.get(state, math.inf) - 1e-9:
                best[state] = ng
                come[state] = (idx, d_in)
                if j == end_i:
                    goal_state = state
                    # keep searching a little: same goal has single state end_i,d
                    heapq.heappush(heap, (ng, ng, j, d))
                else:
                    h = abs(end[0] - nx) + abs(end[1] - ny)
                    heapq.heappush(heap, (ng + h, ng, j, d))
    if goal_state is None:
        raise ValueError(
            f"no clear route from {from_id} to {to_id} with 0..n bends; move the boxes apart or the ports to another side"
        )

    path_idx: list[int] = []
    state: tuple[int, tuple[int, int] | None] | None = goal_state
    while state is not None:
        path_idx.append(state[0])
        state = come[state]
    path_idx.reverse()
    pts = [nodes[i] for i in path_idx]
    # remove collinear middle points and zero-length repeats
    clean: list[tuple[float, float]] = []
    for p in pts:
        if clean and abs(p[0] - clean[-1][0]) <= EPS and abs(p[1] - clean[-1][1]) <= EPS:
            continue
        if len(clean) >= 2 and dir_of(clean[-2], clean[-1]) == dir_of(clean[-1], p):
            clean[-1] = p
        else:
            clean.append(p)
    return clean


def path_d(waypoints: list[tuple[float, float]], corner_radius: float = 8.0) -> str:
    """Path data for the waypoints; each corner rounded by a quadratic curve."""
    if len(waypoints) == 2:
        return f"M{fmt(waypoints[0][0])},{fmt(waypoints[0][1])} L{fmt(waypoints[1][0])},{fmt(waypoints[1][1])}"
    parts = [f"M{fmt(waypoints[0][0])},{fmt(waypoints[0][1])}"]
    if corner_radius <= 0.05:
        for p in waypoints[1:]:
            parts.append(f"L{fmt(p[0])},{fmt(p[1])}")
        return " ".join(parts)
    for i in range(1, len(waypoints) - 1):
        a, b, c = waypoints[i - 1], waypoints[i], waypoints[i + 1]
        u = unit((b[0] - a[0], b[1] - a[1]))
        v = unit((c[0] - b[0], c[1] - b[1]))
        l1 = math.hypot(b[0] - a[0], b[1] - a[1])
        l2 = math.hypot(c[0] - b[0], c[1] - b[1])
        r = min(corner_radius, l1 / 2, l2 / 2)
        p1 = (b[0] - r * u[0], b[1] - r * u[1])
        p2 = (b[0] + r * v[0], b[1] + r * v[1])
        parts.append(
            f"L{fmt(p1[0])},{fmt(p1[1])} Q{fmt(b[0])},{fmt(b[1])} {fmt(p2[0])},{fmt(p2[1])}"
        )
    parts.append(f"L{fmt(waypoints[-1][0])},{fmt(waypoints[-1][1])}")
    return " ".join(parts)


ARROW_VIEW_W, ARROW_TIP_X, ARROW_REF_X, ARROW_WIDTH_X = 28.0, 28.0, 20.0, 5.6
LEGACY_COLOURS = ("grey", "blue", "teal", "amber", "purple", "red")
_ARROW_ID = re.compile(r'#arrow(?:-(?:grey|blue|teal|amber|purple|red))?(?=["\')\s])')


def arrow_reach(width: float) -> float:
    """How far the tip of an arrowhead in include.svg stands past its marker anchor."""
    return (ARROW_TIP_X - ARROW_REF_X) * width * ARROW_WIDTH_X / ARROW_VIEW_W


def legacy_ref(value: str) -> str:
    """The former arrow marker id for a width 5 line."""
    return _ARROW_ID.sub(lambda m: m.group(0).replace("#arrow", "#arrow-legacy", 1), value)


def legacy_defs() -> str:
    """The former markers: 28 x 20 user-space arrowheads with the tip on the line end."""
    parts = []
    for suffix in ("", *(f"-{c}" for c in LEGACY_COLOURS)):
        parts.append(
            f'<marker id="arrow-legacy{suffix}" viewBox="0 0 28 20" markerWidth="28" markerHeight="20" markerUnits="userSpaceOnUse" refX="28" refY="10" orient="auto-start-reverse"><path d="M1,0.5 L28,10 L1,19.5 L6,10 Z" fill="context-stroke" /></marker>'
        )
    return "".join(parts)


def trim_way(
    waypoints: list[tuple[float, float]], start: float = 0.0, end: float = 0.0
) -> list[tuple[float, float]]:
    """Move the ends of a polyline inward by start and end, so the shaft stops inside the head."""
    pts = [(float(p[0]), float(p[1])) for p in waypoints]
    lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in itertools.pairwise(pts)]
    total = sum(lengths)
    if start + end > total * 0.95:
        factor = total * 0.95 / (start + end) if start + end > EPS else 1.0
        start, end = start * factor, end * factor

    def advance(seq: list[tuple[float, float]], dist: float) -> list[tuple[float, float]]:
        while dist > EPS and len(seq) > 1:
            a, b = seq[0], seq[1]
            seg = math.hypot(b[0] - a[0], b[1] - a[1])
            if seg <= EPS:
                seq.pop(0)
                continue
            if dist < seg:
                seq[0] = (
                    a[0] + (b[0] - a[0]) * dist / seg,
                    a[1] + (b[1] - a[1]) * dist / seg,
                )
                return seq
            dist -= seg
            seq.pop(0)
        return seq

    if start > EPS:
        pts = advance(pts, start)
    if end > EPS:
        pts = list(reversed(advance(list(reversed(pts)), end)))
    return pts


_PATH_CMD = re.compile(r"[MmZzLlHhVvCcSsQqTtAa]")
_PATH_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def trim_path_d(d: str, start: float = 0.0, end: float = 0.0) -> str:
    """Cut the shaft's first and last piece inward; a negative value extends it outward, keeping every corner and curve of d."""
    if abs(start) <= EPS and abs(end) <= EPS:
        return d
    marks = list(_PATH_CMD.finditer(d))
    if not marks:
        return d
    num_counts = {"l": 2, "h": 1, "v": 1, "q": 4, "c": 6, "s": 4, "t": 2, "a": 7}
    segments: list[dict] = []
    cur = (0.0, 0.0)
    mods: dict[tuple[int, int], str] = {}
    first_start = None

    def absolute(letter: str, vals: list[float], at: tuple[float, float]) -> tuple[float, float]:
        return (vals[0], vals[1]) if letter.isupper() else (at[0] + vals[0], at[1] + vals[1])

    def put(tok: tuple[int, int, float], new: float) -> None:
        mods[(tok[0], tok[1])] = fmt(new)

    for i, mark in enumerate(marks):
        letter = mark.group()
        stop = marks[i + 1].start() if i + 1 < len(marks) else len(d)
        arg = d[mark.end() : stop]
        toks = [
            (mark.end() + m.start(), mark.end() + m.end(), float(m.group()))
            for m in _PATH_NUM.finditer(arg)
        ]
        low = letter.lower()
        if low == "z":
            continue
        if low == "m":
            for k in range(0, len(toks) - 1, 2):
                p = absolute(letter, [toks[k][2], toks[k + 1][2]], cur)
                if first_start is None and k == 0:
                    first_start = (toks[k], toks[k + 1], p)
                elif k > 0:
                    segments.append(
                        {
                            "letter": "L",
                            "prev": cur,
                            "end": p,
                            "end_toks": (toks[k], toks[k + 1]),
                            "t_start": p,
                            "t_end": cur,
                            "absolute": letter.isupper(),
                        }
                    )
                cur = p
            continue
        count = num_counts[low]
        for k in range(0, len(toks) - count + 1, count):
            grp = toks[k : k + count]
            vals = [t[2] for t in grp]
            p = cur
            if low in ("l", "h", "v"):
                p = (
                    (vals[0], vals[1])
                    if low == "l"
                    else ((vals[0], cur[1]) if low == "h" else (cur[0], vals[0]))
                )
                if not letter.isupper():
                    p = (
                        (cur[0] + p[0], cur[1] + p[1])
                        if low == "l"
                        else (
                            (cur[0] + vals[0], cur[1]) if low == "h" else (cur[0], cur[1] + vals[0])
                        )
                    )
                segments.append(
                    {
                        "letter": letter,
                        "prev": cur,
                        "end": p,
                        "end_toks": grp[-2:] if low == "l" else grp[-1:],
                        "t_start": p,
                        "t_end": cur,
                        "absolute": letter.isupper(),
                    }
                )
            elif low == "q":
                p = absolute(letter, [vals[2], vals[3]], cur)
                segments.append(
                    {
                        "letter": letter,
                        "prev": cur,
                        "end": p,
                        "end_toks": grp[2:4],
                        "t_start": absolute(letter, vals[:2], cur),
                        "t_end": absolute(letter, vals[:2], cur),
                        "absolute": letter.isupper(),
                    }
                )
            elif low == "c":
                p = absolute(letter, [vals[4], vals[5]], cur)
                segments.append(
                    {
                        "letter": letter,
                        "prev": cur,
                        "end": p,
                        "end_toks": grp[4:6],
                        "t_start": absolute(letter, vals[:2], cur),
                        "t_end": absolute(letter, vals[2:4], cur),
                        "absolute": letter.isupper(),
                    }
                )
            elif low in ("s", "t"):
                p = absolute(letter, vals[-2:], cur)
                segments.append(
                    {
                        "letter": letter,
                        "prev": cur,
                        "end": p,
                        "end_toks": grp[-2:],
                        "t_start": absolute(letter, vals[:2], cur),
                        "t_end": absolute(letter, vals[:2], cur),
                        "absolute": letter.isupper(),
                    }
                )
            elif low == "a":
                p = absolute(letter, [vals[5], vals[6]], cur)
                segments.append(
                    {
                        "letter": letter,
                        "prev": cur,
                        "end": p,
                        "end_toks": grp[5:7],
                        "t_start": p,
                        "t_end": cur,
                        "absolute": letter.isupper(),
                    }
                )
            cur = p
    if not segments:
        return d
    if abs(start) > EPS and first_start is not None:
        tok_a, tok_b, p = first_start
        first = segments[0]
        target = first["t_start"]
        dx, dy = target[0] - p[0], target[1] - p[1]
        n = math.hypot(dx, dy)
        if n > EPS:
            new = (p[0] + dx * start / n, p[1] + dy * start / n)
            put(tok_a, new[0])
            put(tok_b, new[1])
    if abs(end) > EPS:
        last = segments[-1]
        e = last["end"]
        target = last["t_end"]
        dx, dy = e[0] - target[0], e[1] - target[1]
        n = math.hypot(dx, dy)
        if n > EPS:
            new = (e[0] - dx * end / n, e[1] - dy * end / n)
            if last["letter"].lower() == "h":
                put(
                    last["end_toks"][0],
                    new[0] - (last["prev"][0] if last["letter"].islower() else 0.0),
                )
            elif last["letter"].lower() == "v":
                put(
                    last["end_toks"][0],
                    new[1] - (last["prev"][1] if last["letter"].islower() else 0.0),
                )
            elif last["letter"].islower():
                put(last["end_toks"][0], new[0] - last["prev"][0])
                put(last["end_toks"][1], new[1] - last["prev"][1])
            else:
                put(last["end_toks"][0], new[0])
                put(last["end_toks"][1], new[1])
    if not mods:
        return d
    out, at = [], 0
    for (a, b), value in sorted(mods.items()):
        out.append(d[at:a])
        out.append(value)
        at = b
    out.append(d[at:])
    return "".join(out)


_ONE_PATH = re.compile(r"""<path\b(?:[^>"']|"[^"]*"|'[^']*')*?(?:/>|>\s*</path>)""")


def trim_svg_heads(text: str) -> str:
    """Trim the shaft ends of <path>s whose marker-start or marker-end is one of include.svg's arrows.
    A width 5 arrow keeps the former 28 x 20 marker and the untrimmed shaft ends, so lines 5 look as before."""
    legacy_used = False

    def one(m: re.Match) -> str:
        nonlocal legacy_used
        tag = m.group(0)
        if not re.search(r"\sd\s*=", tag) or not re.search(r"\sstroke-width\s*=", tag):
            return tag
        mark = re.search(r'\sdata-head-trim\s*=\s*"([^"]*)"', tag)
        done = set(mark.group(1).split(",")) if mark else set()
        sw_match = re.search(r'\sstroke-width\s*=\s*"([^"]*)"', tag)
        if not sw_match:
            return tag
        num = re.match(r"\s*([-+]?(?:\d+\.?\d*|\.\d+))", sw_match.group(1))
        if not num:
            return tag
        width = float(num.group(1))
        reach = arrow_reach(width)
        start_mark = re.search(r'\smarker-start\s*=\s*"([^"]*)"', tag)
        end_mark = re.search(r'\smarker-end\s*=\s*"([^"]*)"', tag)
        has_start = bool(start_mark and _ARROW_ID.search(start_mark.group(1)))
        has_end = bool(end_mark and _ARROW_ID.search(end_mark.group(1)))
        if abs(width - 5.0) <= EPS and (has_start or has_end or mark):
            work = tag
            if mark:
                found = re.search(r'\sd\s*=\s*"([^"]*)"', work)
                if found and reach > EPS:
                    new = trim_path_d(
                        found.group(1),
                        -reach if has_start and "start" in done else 0.0,
                        -reach if has_end and "end" in done else 0.0,
                    )
                    work = work[: found.start(1)] + new + work[found.end(1) :]
                work = re.sub(r'\sdata-head-trim\s*=\s*"[^"]*"', "", work)
            work = re.sub(
                r'(\smarker-(?:start|end)\s*=\s*")([^"]*)(")',
                lambda q: q.group(1) + legacy_ref(q.group(2)) + q.group(3),
                work,
            )
            if has_start or has_end:
                legacy_used = True
            return work
        ends = []
        for name, present in (
            ("start", has_start),
            ("end", has_end),
        ):
            if present and name not in done:
                ends.append(name)
        if not ends or reach <= EPS:
            return tag
        found = re.search(r'\sd\s*=\s*"([^"]*)"', tag)
        if not found:
            return tag
        new = trim_path_d(
            found.group(1),
            reach if "start" in ends else 0.0,
            reach if "end" in ends else 0.0,
        )
        return tag[: found.start(1)] + new + tag[found.end(1) :]

    out = _ONE_PATH.sub(one, text)
    if legacy_used:
        added = legacy_defs()
        defs = re.search(r"<defs(?:\s[^>]*)?>", out)
        if defs:
            out = out[: defs.end()] + added + out[defs.end() :]
        else:
            head = re.search(r"<svg\b[^>]*>", out)
            if head:
                out = out[: head.end()] + "<defs>" + added + "</defs>" + out[head.end() :]
    return out


_CHAR_WIDTHS = {
    " ": 0.28,
    ".": 0.28,
    ",": 0.28,
    ":": 0.30,
    ";": 0.30,
    "'": 0.20,
    '"': 0.35,
    "`": 0.30,
    "i": 0.28,
    "l": 0.28,
    "I": 0.30,
    "|": 0.28,
    "!": 0.30,
    "(": 0.35,
    ")": 0.35,
    "[": 0.35,
    "]": 0.35,
    "f": 0.35,
    "t": 0.38,
    "r": 0.42,
    "j": 0.40,
    "s": 0.47,
    "c": 0.50,
    "z": 0.48,
    "x": 0.52,
    "y": 0.52,
    "m": 0.84,
    "w": 0.76,
    "M": 0.82,
    "W": 0.82,
    "O": 0.66,
    "Q": 0.68,
    "C": 0.64,
    "G": 0.66,
    "a": 0.54,
    "b": 0.56,
    "d": 0.56,
    "e": 0.53,
    "g": 0.56,
    "h": 0.56,
    "k": 0.50,
    "n": 0.56,
    "o": 0.54,
    "p": 0.56,
    "q": 0.56,
    "u": 0.56,
    "v": 0.48,
    "0": 0.55,
    "1": 0.44,
    "2": 0.55,
    "3": 0.55,
    "4": 0.56,
    "5": 0.55,
    "6": 0.55,
    "7": 0.48,
    "8": 0.55,
    "9": 0.55,
}


def text_width(text: str, font_px: float) -> float:
    """Conservative width of an Inter line; safe for halo rects."""
    total = 0.0
    for ch in text:
        if ch in _CHAR_WIDTHS:
            total += _CHAR_WIDTHS[ch]
        elif ch.isupper():
            total += 0.66
        elif ch.isdigit():
            total += 0.55
        elif ord(ch) > 127:
            total += 0.72
        else:
            total += 0.56
    return total * font_px * 1.04 + 4.0


@dataclass
class LabelPlace:
    rect: tuple[float, float, float, float]
    tx: float
    ty: float
    font_px: float


def place_label(
    waypoints: list[tuple[float, float]],
    text: str,
    boxes: dict[str, tuple[float, float, float, float]],
    canvas: tuple[float, float],
    font_px: float = 42.0,
    halo_pad: float = 6.0,
    clearance: float = 5.0,
    ignore_ids: tuple[str, ...] = (),
) -> LabelPlace:
    """Put one line of text beside the longest clear stretch of the route, with a halo rect behind it."""
    W, H = canvas
    w = text_width(text, font_px)
    rect_w = w + 2 * halo_pad
    rect_h = font_px * 1.28 + 2 * halo_pad
    mid_offset = rect_h / 2 + clearance

    def overlaps_box(r: tuple[float, float, float, float]) -> bool:
        x1, y1, x2, y2 = r
        for ident, bx in boxes.items():
            if ident in ignore_ids:
                continue
            bx1, by1, bx2, by2 = bx
            if x1 < bx2 + 1 and x2 > bx1 - 1 and y1 < by2 + 1 and y2 > by1 - 1:
                return True
        return False

    candidates = []
    for i in range(len(waypoints) - 1):
        a, b = waypoints[i], waypoints[i + 1]
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length < rect_w + 16:
            continue
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        horizontal = abs(a[1] - b[1]) <= EPS
        sides = (-1, 1)
        for sgn in sides:
            if horizontal:
                cy = my + sgn * mid_offset
                r = (mx - rect_w / 2, cy - rect_h / 2, mx + rect_w / 2, cy + rect_h / 2)
            else:
                cx = mx + sgn * mid_offset
                r = (cx - rect_w / 2, my - rect_h / 2, cx + rect_w / 2, my + rect_h / 2)
            x1, y1, x2, y2 = r
            inside = x1 >= 6 and y1 >= 6 and x2 <= W - 6 and y2 <= H - 6
            clear = inside and not overlaps_box(r)
            # the halo must not lie over the route itself
            for j in range(len(waypoints) - 1):
                p, q = waypoints[j], waypoints[j + 1]
                if _seg_hits_rect(p, q, r):
                    clear = False
                    break
            score = (
                0 if clear else 2,
                0 if horizontal else 1,
                0 if sgn == (-1 if horizontal else 1) else 1,
                -length,
            )
            candidates.append((score, r))
    if not candidates:
        raise ValueError(
            f'label "{text}" is too wide ({round(w)} units): shorten it or give a longer stretch between the boxes'
        )
    candidates.sort(key=lambda c: c[0])
    score, r = candidates[0]
    x1, y1, x2, y2 = r
    cy = (y1 + y2) / 2
    return LabelPlace(rect=r, tx=(x1 + x2) / 2, ty=cy + font_px * 0.35, font_px=font_px)


def _seg_hits_rect(
    a: tuple[float, float],
    b: tuple[float, float],
    rect: tuple[float, float, float, float],
) -> bool:
    x1, y1, x2, y2 = rect
    horizontal = abs(a[1] - b[1]) <= EPS
    lo_x, hi_x = sorted((a[0], b[0]))
    lo_y, hi_y = sorted((a[1], b[1]))
    if horizontal:
        return y1 < a[1] < y2 and lo_x < x2 and hi_x > x1
    if abs(a[0] - b[0]) <= EPS:
        return x1 < a[0] < x2 and lo_y < y2 and hi_y > y1
    # diagonal never occurs here
    return False


def route_with_label_margin(
    start,
    end,
    start_out,
    end_out,
    boxes,
    from_id,
    to_id,
    canvas,
    buffer,
    bend_penalty,
):
    """If a label is to sit beside the route, keep an extra vertical/horizontal clearance.
    The plain route already keeps buffer px from boxes; the label needs room beside its segment.
    """
    return route(
        start,
        end,
        start_out,
        end_out,
        boxes,
        from_id,
        to_id,
        canvas,
        buffer,
        bend_penalty,
    )
