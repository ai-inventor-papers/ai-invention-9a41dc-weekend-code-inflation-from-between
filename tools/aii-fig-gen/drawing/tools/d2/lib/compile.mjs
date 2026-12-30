// compile.mjs SRC OUT.svg : SRC/figure.d2 (and parts.json) -> one annotated SVG in the form of the svg set, arrows as paths without d (its renderer finds their way).
import fs from "node:fs";
import path from "node:path";
import { parseFigure } from "./spec.mjs";
import { buildLayout } from "./layout.mjs";
import { createMeasure } from "./measure.mjs";
import { readGraph } from "./d2.mjs";
import { KitError, esc, r } from "./util.mjs";

const SIDES = { right: [1, 0], left: [-1, 0], top: [0, -1], bottom: [0, 1] };
const sideOf = (dx, dy) => (Math.abs(dx) >= Math.abs(dy) ? (dx > 0 ? "right" : "left") : dy > 0 ? "bottom" : "top");
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
// signs whose outline touches the box only in the middle of each side
const POINTED = new Set(["diamond", "circle", "operator"]);

function ends(layout) {
  // every arrow end: box, side, wish (fraction of the side, null = free)
  const list = [];
  for (const c of layout.connectors) {
    if (c.via) continue;
    const one = (id, port, other, line) => {
      const n = layout.nodesById.get(id);
      const own = n.portsFinal?.[port];
      const m = /^(right|left|top|bottom)@(\d+(?:\.\d+)?)(?:\/(\d+))?$/.exec(port);
      if (!own && !m) throw new KitError([`${layout.spec.file}:${line}: "${id}" has no port "${port}" (ports: ${Object.keys(n.portsFinal ?? {}).join(", ")}; or a place on a side: right@1/3)`]);
      const a = n.alloc;
      const side = m ? m[1] : sideOf(own[2], own[3]);
      const along = side === "left" || side === "right" ? "h" : "w";
      let wish = null;
      if (POINTED.has(n.part)) return { c, id, side, along, wish: 0.5, fixed: true, a, o: layout.nodesById.get(other).alloc, f: 0.5 };
      if (m) wish = m[3] ? Number(m[2]) / Number(m[3]) : Number(m[2]);
      else if (!SIDES[port]) wish = (along === "h" ? own[1] : own[0]) / a[along];
      return { c, id, side, along, wish, a, o: layout.nodesById.get(other).alloc, f: null };
    };
    c.A = one(c.fromBox, c.fromPort, c.toBox, c.locFrom);
    c.B = one(c.toBox, c.toPort, c.fromBox, c.locTo);
    list.push(c.A, c.B);
  }
  const groups = new Map();
  for (const e of list) {
    const k = `${e.id}|${e.side}`;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(e);
  }
  for (const g of groups.values()) {
    const free = g.filter(e => e.wish === null);
    const mid = e => (e.along === "h" ? e.o.y + e.o.h / 2 : e.o.x + e.o.w / 2);
    free.sort((p, q) => mid(p) - mid(q));
    free.forEach((e, i) => { e.f = (i + 1) / (free.length + 1); e.alone = g.length === 1; });
    for (const e of g) if (e.wish !== null) e.f = e.fixed ? 0.5 : clamp(e.wish, 0.02, 0.98);
  }
  // straight arrows between sides that face each other
  for (const c of layout.connectors) {
    if (c.via) continue;
    const { A, B } = c;
    if (A.along !== B.along || A.side === B.side) continue;
    const p0 = A.along === "h" ? "y" : "x", len = A.along;
    const at = e => e.a[p0] + e.f * e.a[len];
    if (Math.abs(at(A) - at(B)) < 0.004) continue;
    const can = (e, v) => { const f = (v - e.a[p0]) / e.a[len]; return e.alone && f >= 0.12 && f <= 0.88 ? f : null; };
    const small = A.a[len] <= B.a[len] ? A : B, large = small === A ? B : A;
    let f = can(large, at(small));
    if (f !== null) { large.f = f; continue; }
    f = can(small, at(large));
    if (f !== null) { small.f = f; continue; }
    if (A.alone && B.alone) {
      const lo = Math.max(A.a[p0] + 0.12 * A.a[len], B.a[p0] + 0.12 * B.a[len]), hi = Math.min(A.a[p0] + 0.88 * A.a[len], B.a[p0] + 0.88 * B.a[len]);
      if (lo < hi) for (const e of [A, B]) e.f = ((lo + hi) / 2 - e.a[p0]) / e.a[len];
    }
  }
}

// A way back: out of A, along the lane at the edge of the group, into B. The lane is free by construction, the ways to it are looked at.
function wayBack(L, c, where) {
  const flat = c.via === "above" || c.via === "below"; // the lane runs across the picture
  const home = { above: "top", below: "bottom", left: "left", right: "right" }[c.via];
  const against = { above: "bottom", below: "top", left: "right", right: "left" }[c.via];
  const end = (id, port) => {
    const n = L.nodesById.get(id), a = n.alloc, m = /^(right|left|top|bottom)(?:@(\d+(?:\.\d+)?)(?:\/(\d+))?)?$/.exec(port);
    if (!m) throw new KitError([`${where}: a way with "via" leaves and arrives at a side: ${id}.${home}`]);
    if (m[1] === against) throw new KitError([`${where}: via "${c.via}" cannot start or end at ${id}.${m[1]}: write ${id}.${home}`]);
    const f = POINTED.has(n.part) || !m[2] ? 0.5 : clamp(m[3] ? Number(m[2]) / Number(m[3]) : Number(m[2]), 0.02, 0.98);
    const on = { right: [a.x + a.w, a.y + f * a.h], left: [a.x, a.y + f * a.h], top: [a.x + f * a.w, a.y], bottom: [a.x + f * a.w, a.y + a.h] }[m[1]];
    const pts = [on];
    if (m[1] !== home) { const d = SIDES[m[1]]; pts.push([on[0] + 42 * d[0], on[1] + 42 * d[1]]); }
    const last = pts[pts.length - 1];
    pts.push(flat ? [last[0], c.lane] : [c.lane, last[1]]);
    return { n, side: m[1], f, pts };
  };
  const A = end(c.fromBox, c.fromPort), B = end(c.toBox, c.toPort);
  const pts = [...A.pts, ...B.pts.reverse()];
  const kin = new Set();
  for (const e of [A.n, B.n]) for (let p = e; p; p = p.parent) kin.add(p.id);
  const under = (n, id) => { for (let p = n.parent; p; p = p.parent) if (p.id === id) return true; return false; };
  for (let i = 1; i < pts.length; i++) {
    const [x1, y1] = pts[i - 1], [x2, y2] = pts[i];
    if (Math.min(x1, x2) < 4 || Math.min(y1, y2) < 4 || Math.max(x1, x2) > L.W - 4 || Math.max(y1, y2) > L.H - 4) throw new KitError([`${where}: the way back ${c.fromBox} -> ${c.toBox} would leave the picture: leave and arrive at the ${home} side (${c.fromBox}.${home}, ${c.toBox}.${home})`]);
    for (const n of L.nodes) {
      if (!(n.kind === "part" || n.panel) || kin.has(n.id) || under(n, c.fromBox) || under(n, c.toBox)) continue;
      const a = n.alloc;
      if (Math.max(x1, x2) > a.x - 3 && Math.min(x1, x2) < a.x + a.w + 3 && Math.max(y1, y2) > a.y - 3 && Math.min(y1, y2) < a.y + a.h + 3) {
        throw new KitError([`${where}: the way back ${c.fromBox} -> ${c.toBox} via "${c.via}" would run through "${n.id}": take the other edge (via "above", "below", "left", "right"), or leave at another side`]);
      }
    }
  }
  const q = 8; // corners as in the other arrows
  let d = `M${r(pts[0][0])},${r(pts[0][1])}`;
  for (let i = 1; i < pts.length; i++) {
    const p = pts[i], prev = pts[i - 1], next = pts[i + 1];
    if (!next) { d += ` L${r(p[0])},${r(p[1])}`; break; }
    const u = (a, b) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, k = Math.min(q, l / 2); return [a[0] + (b[0] - a[0]) * k / l, a[1] + (b[1] - a[1]) * k / l]; };
    const s = u(p, prev), t = u(p, next);
    d += ` L${r(s[0])},${r(s[1])} Q${r(p[0])},${r(p[1])} ${r(t[0])},${r(t[1])}`;
  }
  const la = A.pts[A.pts.length - 1], lb = B.pts[0]; // B.pts was turned round: its first point lies on the lane
  return { d, ports: `${A.side}:${Math.round(A.f * 1000)}/1000,${B.side}:${Math.round(B.f * 1000)}/1000`, mid: [(la[0] + lb[0]) / 2, (la[1] + lb[1]) / 2], length: Math.hypot(la[0] - lb[0], la[1] - lb[1]), from: A.n };
}

function colourOf(raw, style, fallback, where) {
  if (!raw) return fallback;
  if (/^#[0-9a-fA-F]{6}$/.test(raw)) return raw;
  if (style.colours[raw]?.stroke) return style.colours[raw].stroke;
  if (raw === "text") return style.colours.text;
  throw new KitError([`${where}: colour "${raw}" is not known (blue, teal, amber, purple, red, text or "#rrggbb")`]);
}

async function main() {
  const [src, out] = process.argv.slice(2);
  const graph = await readGraph(src);
  let spec, L, wrong;
  const sizes = graph.scale ? [graph.scale] : [1.35, 1.3, 1.25, 1.2, 1.15, 1.1, 1.05, 1]; // the largest text that fits
  for (const scale of sizes) {
    try {
      spec = await parseFigure(graph.source, graph.file, scale);
      for (const n of spec.nodeList) if (n.spec) n.spec._dir = src;
      L = await buildLayout(spec, path.join(path.dirname(new URL(import.meta.url).pathname), "../parts"), graph.place);
      break;
    } catch (e) { wrong = e; if (!(e instanceof KitError)) throw e; }
  }
  if (!L) throw wrong;
  const st = L.style, c = st.colours;
  const parts = [], measure = await createMeasure(st);
  const draw = n => {
    const a = n.alloc;
    if (n.kind === "part") {
      let text;
      try { text = n.partModule.draw(n.spec, n.style, r(a.w), r(a.h)); } catch (e) { throw new KitError([`${spec.file}:${n.locLine}: part "${n.part}" in node "${n.id}": ${e.message}`]); }
      if (n.frameless) text = text.replace(/<rect\b[^>]*>/, m => m.replace(/\sfill="[^"]*"/, ' fill="none"').replace(/\sstroke="[^"]*"/, ' stroke="none"'));
      parts.push(`<g data-box="${esc(n.id)}" transform="translate(${r(a.x)} ${r(a.y)})"><rect width="${r(a.w)}" height="${r(a.h)}" fill="none"/>${text}</g>`);
      return;
    }
    if (n.panel) {
      const plain = n.panel.ground === "none";
      parts.push(`<g data-box="${esc(n.id)}"><rect x="${r(a.x)}" y="${r(a.y)}" width="${r(a.w)}" height="${r(a.h)}" rx="${st.radius}" fill="${plain ? "#ffffff" : L.panelFill(n)}" stroke="${L.panelStroke(n)}" stroke-width="${plain ? 0 : 2}"/>`
        + (n.panel.title ? `<text x="${r(a.x + st.padding)}" y="${r(a.y + st.padding + st.panel_title_px * 0.85)}" font-size="${st.panel_title_px}" font-weight="700" fill="${L.panelTitleColour(n)}">${esc(n.panel.title)}</text>` : "") + "</g>");
    }
    for (const k of n.children) draw(k);
    for (const e of n.insets) draw(e.node);
  };
  draw(L.root);
  if (L.legendNode) draw(L.legendNode);
  ends(L);
  for (const a of L.connectors) {
    const where = `${spec.file}:${a.locEntry}`;
    if (a.via) {
      const colour = colourOf(a.colour, st, c.connector, where), way = wayBack(L, a, where);
      const heads = (["end", "both"].includes(a.heads) ? ' marker-end="url(#arrow)"' : "") + (["start", "both"].includes(a.heads) ? ' marker-start="url(#arrow)"' : "");
      const dash = a.style === "dashed" ? ' stroke-dasharray="14 10" stroke-linecap="butt"' : a.style === "dotted" ? ' stroke-dasharray="3 9" stroke-linecap="round"' : ' stroke-linecap="round"';
      parts.push(`<path d="${way.d}" data-from="${esc(a.fromBox)}" data-to="${esc(a.toBox)}" data-ports="${way.ports}" data-style="${a.style}" data-heads="${a.heads}" fill="none" stroke="${colour}"`
        + ` stroke-width="${a.weight === "main" ? st.main_px : st.connector_px}" stroke-linejoin="round"${dash}${heads}${a.label ? ` data-label="${esc(a.label)}"` : ""}/>`);
      if (a.label) {
        const inter = st.font === "Inter", px = inter ? 42 : 43, m = measure(a.label, px, inter ? 500 : 400), flat = ["above", "below"].includes(a.via);
        if (flat && m.w + 60 > way.length) throw new KitError([`${where}: the label "${a.label}" is longer (${Math.round(m.w)}) than the lane it stands on (${Math.round(way.length)}): shorten it or give the arrow a longer way`]);
        let home = way.from.parent;
        while (home && !(home.panel && home.lanes?.[a.via]?.includes(a))) home = home.parent;
        for (let p = home ?? null; p && !p.panel; p = p.parent) home = p.parent;
        const [x, y] = way.mid;
        parts.push(`<rect x="${r(x - m.w / 2 - 10)}" y="${r(y - px * 0.62)}" width="${r(m.w + 20)}" height="${r(px * 1.24)}" fill="${home?.panel && home.panel.ground !== "none" ? L.panelFill(home) : "#ffffff"}" stroke="none"/>`
          + `<text x="${r(x)}" y="${r(y + px * 0.34)}" text-anchor="middle" font-size="${px}"${inter ? ' font-weight="500"' : ""} fill="${c.text}" data-role="arrow" data-of="${esc(a.fromBox)}">${esc(a.label)}</text>`);
      }
      continue;
    }
    const port = e => `${e.side}:${Math.round(e.f * 100000)}/100000`;
    const colour = colourOf(a.colour, st, c.connector, where);
    parts.push(`<path data-from="${esc(a.fromBox)}" data-to="${esc(a.toBox)}" data-ports="${port(a.A)},${port(a.B)}" data-style="${a.style}" data-heads="${a.heads}" data-colour="${colour}"`
      + ` data-width="${a.weight === "main" ? st.main_px : st.connector_px}"${a.label ? ` data-label="${esc(a.label)}"` : ""}/>`);
  }
  const walls = L.nodes.filter(n => n.panel?.title).map(n => [n.alloc.x + st.padding - 8, n.alloc.y + st.padding - 4, n.alloc.x + st.padding + measure(n.panel.title, st.panel_title_px, 700).w + 8, n.alloc.y + st.padding + st.panel_title_px * 1.15].map(v => r(v)));
  fs.writeFileSync(out, `<svg data-walls="${JSON.stringify(walls)}" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 ${L.W} ${L.H}" font-family="${esc(st.font)}">\n<rect width="${L.W}" height="${L.H}" fill="#ffffff"/>\n${parts.join("\n")}\n</svg>\n`);
  // how much of the picture is used: the model needs it to decide about sizes
  const used = L.nodes.filter(n => n.kind === "part").reduce((s, n) => s + n.alloc.w * n.alloc.h, 0) / (L.W * L.H);
  console.log(`texts at ${st.scale} of the smallest size (body ${st.body_px} px = ${(st.body_px * 396 / 2048).toFixed(1)} pt in print); placed by ${graph.engine}: ${graph.report}; parts cover ${Math.round(used * 100)}% of the picture`);
}

main().catch(e => {
  console.error(e instanceof KitError ? e.message.replace(/figure\.d2 and parts\.json(:\d+)?/g, "figure.d2 and parts.json") : String(e.stack || e).split("\n").slice(0, 8).join("\n"));
  process.exit(1);
});
