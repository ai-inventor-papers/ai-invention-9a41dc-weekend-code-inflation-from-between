// One extractor for everything Chromium draws: a page or an SVG -> figure.png (long side 3840, drawn at that size), view.png (long side 2048), print.png (long side 528), figure.pdf, scene.json (HARNESS.md, section 3).
//
//   node scene_browser.mjs --src figure.svg|page.html --out FOLDER [--base FOLDER]
//   import { shoot } from "scene_browser.mjs"; await shoot({ src, out, base })
//
// (Main session, 06:20 CET, in use for runs: correct faults with small edits, do not write it anew.)
// An SVG is shown at the size of its viewBox, a page through its element #figure, so one source unit is one CSS pixel.
// A page that places things by itself sets window.figureReady to a promise. --base: the folder that relative names (pictures) are read from.
// Marks: data-box (data-kind, data-parent), data-from + data-to (data-heads, data-label, data-id), data-skip, data-role, data-of.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const H = process.env.AMG_LLM_TO_IMAGE_HOME || path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache"), "amg-llm-to-image");
const { chromium } = await import(pathToFileURL(path.join(H, "npm/playwright-core-1.66.1/index.mjs")).href);

export class SourceError extends Error {}

// ---------- runs in the page ----------
// The ready arrowhead (and only it; a marker of the figure's own stays as it is) grows with its shaft: at least 3.2 times as wide.
// Stroke-width markers already scale with their shaft and keep their trimmed shaft; user-space ready markers are grown here.
// A line without room for it gets a shorter head, so that a shaft stays visible.
function sizeHeads() {
  const READY = "M1,0.5 L28,10 L1,19.5 L6,10 Z", ready = [];
  const made = new Map();
  for (const line of document.querySelectorAll("path,line,polyline")) {
    if (line.closest("defs,symbol,marker,clipPath,mask,pattern")) continue;
    const s = getComputedStyle(line), width = parseFloat(s.strokeWidth) || 0, ends = {};
    for (const side of ["start", "end"]) {
      const m = String(s.getPropertyValue(`marker-${side}`)).match(/#([^)'")]+)/), mk = m && document.getElementById(m[1]);
      if (mk && mk.querySelector("path")?.getAttribute("d") === READY && mk.getAttribute("markerUnits") !== "strokeWidth") ends[side] = mk;
    }
    let length = 0;
    try { length = line.getTotalLength(); } catch { /* no geometry */ }
    if (!length || !(ends.start || ends.end)) continue;
    const k = (3.2 * width) / 19, two = ends.start && ends.end;
    let long = 28;
    if (k > 1) {
      long = Math.min(28 * k, (two ? 0.35 : 0.55) * length);
      const name = `ready-head-${Math.round(long * 10)}-${Math.round(k * 100)}`;
      if (!made.has(name)) {
        const c = Object.values(ends)[0].cloneNode(true);
        c.id = name; c.setAttribute("markerWidth", long); c.setAttribute("markerHeight", 20 * k); c.setAttribute("preserveAspectRatio", "none");
        Object.values(ends)[0].parentNode.appendChild(c); made.set(name, c);
      }
      for (const side of Object.keys(ends)) { line.removeAttribute(`marker-${side}`); line.style.setProperty(`marker-${side}`, `url("#${name}")`); }
    }
    ready.push({ line, length, start: ends.start ? 0.7 * long : 0, end: ends.end ? 0.7 * long : 0 });
  }
  window.readyHeads = ready;
}
// After the measuring: the shaft ends under its head, so that no blunt end shows past the tip.
function trimShafts() {
  for (const { line, length, start, end } of window.readyHeads || []) {
    const s = getComputedStyle(line), stop = length - end;
    if (line.hasAttribute("pathLength") || parseFloat(s.strokeDashoffset) || stop <= start) continue;
    let dash = s.strokeDasharray === "none" ? [] : s.strokeDasharray.split(/[ ,]+/).map(parseFloat);
    if (!dash.length || !dash.every((v) => v >= 0) || !(dash.reduce((a, b) => a + b, 0) > 1)) dash = [stop, 0];
    if (dash.length % 2) dash = [...dash, ...dash];
    const out = start ? [0, start] : [];
    for (let at = start, i = 0; at < stop - 0.01; i += 2) {
      const on = Math.min(dash[i % dash.length], stop - at), off = at + on >= stop - 0.01 ? 0 : dash[(i + 1) % dash.length];
      out.push(on, off); at += on + off;
    }
    out[out.length - 1] += end + length;
    line.style.strokeDasharray = out.map((v) => Math.round(v * 100) / 100).join(" ");
  }
}

async function readScene(isSvg) {
  const root = isSvg ? document.querySelector("svg") : document.querySelector("#figure");
  const r0 = root.getBoundingClientRect();
  const W = r0.width, H = r0.height, ox = r0.left, oy = r0.top;
  const NS = "http://www.w3.org/2000/svg";
  const round = (v) => Math.round(v * 10) / 10;
  const box4 = (b) => b.map(round);
  const join = (a, b) => (!a ? b : !b ? a : [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])]);
  const isShape = (el) => el instanceof SVGGeometryElement || el instanceof SVGUseElement || el instanceof SVGImageElement;
  const hiddenPlace = (el) => el.closest("defs,symbol,marker,clipPath,mask,pattern,linearGradient,radialGradient,title,desc,metadata,style,script,template,x-arrow,[data-piece-embedded]");
  const seen = (el) => {
    const s = getComputedStyle(el);
    return s.visibility !== "hidden" && s.display !== "none" && !el.closest("[hidden]") && Number(s.opacity) > 0.02;
  };
  const corners = (m, x, y, w, h) => {
    const p = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]].map(([a, b]) => [m.a * a + m.c * b + m.e - ox, m.b * a + m.d * b + m.f - oy]);
    return [Math.min(...p.map((q) => q[0])), Math.min(...p.map((q) => q[1])), Math.max(...p.map((q) => q[0])), Math.max(...p.map((q) => q[1]))];
  };
  const shapeBox = (el) => {
    let b;
    try { b = el.getBBox(); } catch { return null; }
    if (!b.width && !b.height) return null;
    return corners(el.getScreenCTM(), b.x, b.y, b.width, b.height);
  };
  const rectBox = (r) => [r.left - ox, r.top - oy, r.right - ox, r.bottom - oy];
  const isArrow = (el) => el.hasAttribute("data-from") || el.hasAttribute("data-to");

  // ----- boxes: the shapes of the element itself, without its texts, its arrows and the boxes inside it; those only if it has no shape of its own
  const distTo = (p, q) => { // distance of point p to segment q[0]-q[1]
    const [ax, ay] = q[0], [bx, by] = q[1], dx = bx - ax, dy = by - ay, n = dx * dx + dy * dy;
    const t = n ? Math.max(0, Math.min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / n)) : 0;
    return Math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy);
  };
  // a path that runs over the four middle points of its box's edges with straight edges is a diamond
  const diamondOf = (el) => {
    let len = 0, pts = [];
    try { len = el.getTotalLength(); } catch { return null; }
    if (!len) return null;
    const m = el.getScreenCTM();
    for (let i = 0; i <= 80; i++) {
      const p = el.getPointAtLength(len * i / 80);
      pts.push([m.a * p.x + m.c * p.y + m.e - ox, m.b * p.x + m.d * p.y + m.f - oy]);
    }
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const poly = [[(x0 + x1) / 2, y0], [x1, (y0 + y1) / 2], [(x0 + x1) / 2, y1], [x0, (y0 + y1) / 2]];
    const tol = Math.max(3, 0.006 * (len + (x1 - x0) + (y1 - y0)));
    const edges = poly.map((p, i) => [p, poly[(i + 1) % 4]]);
    if (!pts.every((p) => Math.min(...edges.map((e) => distTo(p, e))) < tol)) return null;
    return poly.map((p) => p.map(round));
  };
  const outlineOf = (el, own) => {
    if (own.length !== 1) return null;
    const s = own[0];
    if (s.localName === "circle" || s.localName === "ellipse") {
      const c = shapeBox(s);
      if (!c) return null;
      return { type: "circle", cx: round((c[0] + c[2]) / 2), cy: round((c[1] + c[3]) / 2), rx: round((c[2] - c[0]) / 2), ry: round((c[3] - c[1]) / 2) };
    }
    if (s.localName === "path" || s.localName === "polygon") { // rect frames stay rectangles
      const d = diamondOf(s);
      if (d) return { type: "polygon", points: d };
    }
    return null;
  };
  const htmlShapes = (el) => {
    const found = [...el.querySelectorAll("svg rect, svg path, svg circle, svg ellipse, svg polygon, svg polyline, svg line")];
    return found.filter((s) => s.closest("[data-box]") === el && !s.closest("[data-from],[data-to],[data-piece-embedded]") && !hiddenPlace(s));
  };
  // an outline a person sees: a rect with a visible stroke, or an HTML box with a border on all four sides
  const strokeVisible = (s) => {
    const st = s.getAttribute("stroke") || getComputedStyle(s).stroke || "none";
    if (!st || st === "none") return false;
    const w = parseFloat(s.getAttribute("stroke-width") || getComputedStyle(s).strokeWidth || "1") || 1;
    const op = parseFloat(s.getAttribute("stroke-opacity") || getComputedStyle(s).strokeOpacity || "1");
    return w > 0 && op > 0;
  };
  const fullBorder = (el) => {
    const cs = getComputedStyle(el);
    for (const side of ["Top", "Right", "Bottom", "Left"]) {
      const style = cs["border" + side + "Style"];
      if (!style || style === "none" || style === "hidden") return false;
      if (!(parseFloat(cs["border" + side + "Width"]) > 0)) return false;
    }
    return true;
  };
  const frameRect = (s, b) => {
    if (s.localName !== "rect" || !b) return false;
    const sb = shapeBox(s);
    if (!sb) return false;
    const tol = Math.max(2, 0.004 * ((b[2] - b[0]) + (b[3] - b[1])));
    return sb.every((v, i) => Math.abs(v - b[i]) < tol);
  };
  const ownDrawing = (own, b) => own.some((s) => !frameRect(s, b));
  const cssDrawing = (el) => [...el.querySelectorAll("*")].some((c) => {
    if (c instanceof SVGElement || c.closest("[data-box]") !== el || hiddenPlace(c)) return false;
    const cs = getComputedStyle(c);
    const bg = cs.backgroundColor;
    const m = bg && bg.match(/rgba?\(([^)]+)\)/);
    if (m && (m[1].split(",").length < 4 || parseFloat(m[1].split(",")[3]) > 0.02)) return true;
    for (const side of ["Top", "Right", "Bottom", "Left"]) {
      const style = cs["border" + side + "Style"];
      if (style && style !== "none" && style !== "hidden" && parseFloat(cs["border" + side + "Width"]) > 0) return true;
    }
    return false;
  });
  const parseScale = (raw, axis) => {
    const out = [];
    const body = raw.replace(/^\s*[xy]\s*:/, "");
    for (const item of body.split(/[;,]/)) {
      const pair = item.trim().split(/[:\s=]+/).filter(Boolean).map(parseFloat);
      if (pair.length >= 2 && Number.isFinite(pair[0]) && Number.isFinite(pair[1])) out.push([pair[0], pair[1]]);
    }
    return out.length >= 2 ? { axis, pairs: out } : null;
  };
  const scaleOf = (el) => {
    for (let a = el; a && (a === root || root.contains(a)); a = a.parentElement) {
      if (a.hasAttribute("data-scale-x")) {
        const s = parseScale(a.getAttribute("data-scale-x"), "x");
        if (s) return s;
      }
      if (a.hasAttribute("data-scale")) {
        const raw = a.getAttribute("data-scale");
        const prefix = raw.match(/^\s*([xy])\s*:/);
        const s = parseScale(raw, prefix ? prefix[1] : "y");
        if (s) return s;
      }
      if (a === root) break;
    }
    return null;
  };
  const holders = [...root.querySelectorAll("[data-box]")].filter((el) => !hiddenPlace(el) && !["text", "tspan", "textPath"].includes(el.localName));
  const boxes = [];
  for (const el of holders) {
    let b = null, own = [];
    if (el instanceof SVGElement && !(el instanceof SVGSVGElement && !isSvg)) {
      const shapes = isShape(el) ? [el] : [...el.querySelectorAll("*")].filter((s) => isShape(s) && !hiddenPlace(s) && !s.closest("[data-from],[data-to]"));
      own = shapes.filter((s) => s.closest("[data-box]") === el);
      for (const s of own.length ? own : shapes) b = join(b, shapeBox(s));
      if (!b) for (const f of el.querySelectorAll("foreignObject")) b = join(b, rectBox(f.getBoundingClientRect()));
    } else {
      const r = el.getBoundingClientRect();
      if (r.width || r.height) b = rectBox(r);
      else for (const c of el.children) b = join(b, rectBox(c.getBoundingClientRect()));
      own = htmlShapes(el);
    }
    const isSvgEl = el instanceof SVGElement && !(el instanceof SVGSVGElement && !isSvg);
    const shape = !isSvgEl ? el.querySelector("svg.shape") : null;
    const outline = isSvgEl ? outlineOf(el, own) : (shape ? outlineOf(el, own.filter((s) => s.closest("svg.shape") === shape)) : null);
    const drawing = isSvgEl ? ownDrawing(own, b) : ownDrawing(own, b) || cssDrawing(el);
    const border = outline ? true : isSvgEl ? own.some((s) => s.localName === "rect" && strokeVisible(s)) : fullBorder(el);
    const value = parseFloat(el.getAttribute("data-value"));
    const scale = scaleOf(el);
    boxes.push({ el, id: el.getAttribute("data-box"), box: b, kind: el.getAttribute("data-kind"), parent: el.getAttribute("data-parent"), drawing, outline, border,
      ...(Number.isFinite(value) ? { value } : {}), ...(scale ? { scale: scale.pairs, scaleAxis: scale.axis } : {}) });
  }
  const errors = [];
  for (const b of boxes) if (!b.box) errors.push(`box "${b.id}" has nothing drawn in it, so it has no size`);
  const real = boxes.filter((b) => b.box);
  const area = (b) => (b[2] - b[0]) * (b[3] - b[1]);
  const holds = (o, i, t = 1.5) => o[0] <= i[0] + t && o[1] <= i[1] + t && o[2] >= i[2] - t && o[3] >= i[3] - t;
  for (const b of real) {
    if (b.parent === "null" || b.parent === "") b.parent = null;
    if (!b.parent) {
      const up = b.el.parentElement && b.el.parentElement.closest("[data-box]");
      if (up && root.contains(up)) b.parent = up.getAttribute("data-box");
      else {
        const around = real.filter((o) => o !== b && holds(o.box, b.box) && area(o.box) > area(b.box)).sort((x, y) => area(x.box) - area(y.box));
        b.parent = around.length ? around[0].id : null;
      }
    }
  }
  const parents = new Set(real.map((b) => b.parent));
  for (const b of real) b.kind = b.kind || (parents.has(b.id) ? "panel" : "box");

  // ----- texts
  const pen = document.createElement("canvas").getContext("2d");
  const fontOf = (s) => `${s.fontStyle} ${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
  const ink = (s, text) => { pen.font = fontOf(s); return pen.measureText(text || "x"); };
  const have = new Set([...document.fonts].map((f) => f.family.replace(/["']/g, "").toLowerCase()));
  const missing = new Set();
  const wanted = (s) => {
    const first = s.fontFamily.split(",")[0].replace(/["']/g, "").trim();
    if (!have.has(first.toLowerCase())) missing.add(first);
    return first;
  };
  const clean = (t) => t.replace(/[\u200b\u200c\u200d\u2060\ufeff]/g, "").replace(/\s+/g, " ").trim();
  const mainSize = (sizes) => { // the smallest size that carries at least three letters, else the one with most
    const all = [...sizes.entries()].sort((a, b) => a[0] - b[0]);
    const enough = all.filter(([, n]) => n >= 3);
    return enough.length ? enough[0][0] : all.length ? all.sort((a, b) => b[1] - a[1])[0][0] : 0;
  };
  const anchorOf = (el, holder) => {
    if (el instanceof SVGElement) {
      const a = el.getAttribute("text-anchor") || el.parentElement?.getAttribute("text-anchor") || getComputedStyle(el).textAnchor;
      return ["middle", "center"].includes(a) ? "center" : ["end", "right"].includes(a) ? "right" : "left";
    }
    for (let a = holder; a && a !== root; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.textAlign === "center") return "center";
      if (s.textAlign === "right" || s.textAlign === "end") return "right";
      if ((s.display === "flex" || s.display === "inline-flex") && (s.flexDirection.startsWith("column") ? s.alignItems === "center" : s.justifyContent === "center")) return "center";
      if (s.display === "grid" && s.justifyItems === "center") return "center";
    }
    return "left";
  };
  const inBox = (el, b) => {
    const up = el.closest("[data-box]");
    if (up && root.contains(up)) return up.getAttribute("data-box");
    const mid = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
    const around = real.filter((o) => o.box[0] <= mid[0] && o.box[2] >= mid[0] && o.box[1] <= mid[1] && o.box[3] >= mid[1]).sort((x, y) => area(x.box) - area(y.box));
    return around.length ? around[0].id : null;
  };
  const roleOf = (el) => {
    const w = el.closest("[data-role]");
    if (w && root.contains(w)) return w.getAttribute("data-role");
    return el.closest("[data-of]") ? "arrow" : "label";
  };
  const texts = [];
  for (const el of root.querySelectorAll("text")) {
    if (el.closest("[data-skip]") || hiddenPlace(el) || !seen(el)) continue;
    let out = "";
    const sizes = new Map();
    const m = el.getScreenCTM();
    const scale = Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
    let main = null;
    const walk = (node, small = false) => {
      for (const c of node.childNodes) {
        if (c.nodeType === 3) {
          const s = getComputedStyle(node);
          const n = c.data.replace(/\s/g, "").length;
          if (n) { const px = parseFloat(s.fontSize) * scale; if (!small) sizes.set(px, (sizes.get(px) || 0) + n); main = main || s; wanted(s); }
          out += c.data;
        } else if (c.nodeType === 1 && ["tspan", "textPath", "a"].includes(c.localName)) {
          const dy = c.dy && c.dy.baseVal.numberOfItems ? Math.abs(c.dy.baseVal.getItem(0).value) : 0;
          const size = parseFloat(getComputedStyle(c).fontSize);
          if (c.hasAttribute("x") || c.hasAttribute("y") || dy >= 0.8 * size) out += " ";
          const lower = size < 0.85 * parseFloat(getComputedStyle(node).fontSize) && ((dy > 0 && dy < 0.8 * size) || !["", "0px", "baseline"].includes(getComputedStyle(c).baselineShift || ""));
          walk(c, small || lower); // an index or an exponent may be smaller
        }
      }
    };
    walk(el);
    const text = clean(out);
    if (!text) continue;
    // lines by their baseline, each trimmed to its letters
    const n = el.getNumberOfChars();
    const lines = [];
    for (let i = 0; i < n; i++) {
      const p = el.getStartPositionOfChar(i), q = el.getEndPositionOfChar(i);
      if (p.x === q.x && p.y === q.y) continue;
      const last = lines[lines.length - 1];
      if (last && Math.abs(last.y - p.y) < 0.5 * parseFloat(main.fontSize)) { last.x1 = Math.min(last.x1, p.x, q.x); last.x2 = Math.max(last.x2, p.x, q.x); last.up = Math.min(last.up, p.y); last.down = Math.max(last.down, p.y); }
      else lines.push({ y: p.y, up: p.y, down: p.y, x1: Math.min(p.x, q.x), x2: Math.max(p.x, q.x) });
    }
    const t = ink(main, text);
    let b = null;
    const line_boxes = [];
    for (const l of lines) {
      const c = corners(m, l.x1, l.up - t.actualBoundingBoxAscent, l.x2 - l.x1, l.down - l.up + t.actualBoundingBoxAscent + t.actualBoundingBoxDescent);
      b = join(b, c);
      line_boxes.push(box4(c));
    }
    if (!b) continue;
    const fill = main.fill && main.fill !== "none" ? main.fill : main.color;
    texts.push({ text, box: b, lines: line_boxes, font_px: mainSize(sizes), font: wanted(main), in: inBox(el, b), role: roleOf(el), of: el.getAttribute("data-of"),
      angle: Math.round((Math.atan2(m.b, m.a) * 180) / Math.PI), colour: fill, anchor: anchorOf(el, el) });
  }
  // text of a page (also inside foreignObject): one label for each block, flex item or inline-block
  const groups = new Map();
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const maths = new Set();
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const up = node.parentElement;
    if (!up || up.namespaceURI === NS || !node.data.trim()) continue;
    if (up.closest("[data-skip]") || hiddenPlace(up)) continue;
    const math = up.closest(".katex");
    if (!math && !seen(up)) continue;
    let holder = math ? math.parentElement : up;
    if (math && math.parentElement.classList.contains("katex-display")) holder = math.parentElement;
    while (holder !== root && ["inline", "contents"].includes(getComputedStyle(holder).display) && holder.parentElement.namespaceURI !== NS) holder = holder.parentElement;
    if (!groups.has(holder)) groups.set(holder, []);
    if (math) { if (!maths.has(math)) { maths.add(math); groups.get(holder).push({ math }); } } else groups.get(holder).push({ node, up });
  }
  const htmlScale = (el) => {
    let k = 1;
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      if (a.localName === "foreignObject") { const m = a.getScreenCTM(); return k * Math.sqrt(Math.abs(m.a * m.d - m.b * m.c)); }
      const t = getComputedStyle(a).transform;
      if (t && t !== "none") { const m = new DOMMatrix(t); k *= Math.sqrt(Math.abs(m.a * m.d - m.b * m.c)); }
    }
    return k;
  };
  for (const [holder, parts] of groups) {
    let out = "", b = null, main = null, before = null;
    const sizes = new Map(), line_boxes = [];
    const k = htmlScale(holder);
    for (const p of parts) {
      const here = p.math || p.node;
      if (before) { // a <br> or a block between two pieces is a new line
        const range = document.createRange();
        range.setStartAfter(before); range.setEndBefore(here);
        const between = range.cloneContents();
        if (between.querySelector("br") || /\s/.test(between.textContent)) out += " ";
      }
      before = here;
      if (p.math) {
        const note = p.math.querySelector("annotation");
        const noteText = note && note.textContent.trim();
        out += noteText ? noteText : clean(p.math.textContent);
        const html = p.math.querySelector(".katex-html") || p.math;
        let mb = null;
        for (const g of html.querySelectorAll(".mord,.mrel,.mbin,.mop,.mopen,.mclose,.mpunct")) {
          if (g.children.length || !g.textContent.trim()) continue;
          const r = g.getBoundingClientRect(), s = getComputedStyle(g), i = ink(s, g.textContent);
          const base = r.top + (r.height - (i.fontBoundingBoxAscent + i.fontBoundingBoxDescent) * k) / 2 + i.fontBoundingBoxAscent * k;
          mb = join(mb, [r.left - ox, base - i.actualBoundingBoxAscent * k - oy, r.right - ox, base + i.actualBoundingBoxDescent * k - oy]);
        }
        mb = mb || rectBox(html.getBoundingClientRect());
        b = join(b, mb); line_boxes.push(box4(mb));
        const s = getComputedStyle(p.math);
        if (!main) {
          if (parts.every((q) => q.math)) { main = s; wanted(s); }
          else main = getComputedStyle(holder);
        }
        sizes.set(parseFloat(s.fontSize) * k, (sizes.get(parseFloat(s.fontSize) * k) || 0) + 3);
        continue;
      }
      const s = getComputedStyle(p.up);
      let t = p.node.data;
      if (s.textTransform === "uppercase") t = t.toUpperCase();
      else if (s.textTransform === "lowercase") t = t.toLowerCase();
      else if (s.textTransform === "capitalize") t = t.replace(/(^|\s)(\S)/g, (_, a, c) => a + c.toUpperCase());
      out += t;
      main = main || s; wanted(s);
      const px = parseFloat(s.fontSize) * k;
      if (!p.up.closest("sub,sup")) sizes.set(px, (sizes.get(px) || 0) + t.replace(/\s/g, "").length);
      const range = document.createRange();
      range.selectNodeContents(p.node);
      const i = ink(s, clean(t));
      for (const r of range.getClientRects()) {
        if (r.width < 0.5) continue;
        const upright = Math.abs(r.height - (i.fontBoundingBoxAscent + i.fontBoundingBoxDescent) * k) < 0.35 * px;
        const base = r.top + i.fontBoundingBoxAscent * k;
        const c = upright ? [r.left - ox, base - i.actualBoundingBoxAscent * k - oy, r.right - ox, base + i.actualBoundingBoxDescent * k - oy] : rectBox(r);
        b = join(b, c); line_boxes.push(box4(c));
      }
    }
    const text = clean(out);
    if (!text || !b) continue;
    let angle = 0;
    for (let a = holder; a && a !== root; a = a.parentElement) { const t = getComputedStyle(a).transform; if (t && t !== "none") { const m = new DOMMatrix(t); angle += Math.round((Math.atan2(m.b, m.a) * 180) / Math.PI); } }
    texts.push({ text, box: b, lines: line_boxes, font_px: mainSize(sizes), font: main.fontFamily.split(",")[0].replace(/["']/g, "").trim(), in: inBox(holder, b), role: roleOf(holder),
      of: holder.getAttribute("data-of"), angle, colour: main.color, anchor: anchorOf(holder, holder) });
  }

  // ----- arrows: everything that names its ends, and every line with a head
  const markerSpec = (v, strokeWidth, lineScale) => {
    if (!v || v === "none") return null;
    const m = String(v).match(/#([^)'")]+)/);
    const mk = m ? document.getElementById(m[1]) : null;
    if (!mk) return null;
    const vb = (mk.getAttribute("viewBox") || "").trim().split(/[ ,]+/).map(parseFloat);
    const vw = vb.length === 4 && vb[2] > 0 ? vb[2] : 0;
    const mw = parseFloat(mk.getAttribute("markerWidth") || "3");
    const mh = parseFloat(mk.getAttribute("markerHeight") || "3");
    const refX = parseFloat(mk.getAttribute("refX") || "0") - (vb.length === 4 ? vb[0] : 0);
    const units = mk.getAttribute("markerUnits") || "strokeWidth";
    const wp = units === "userSpaceOnUse" ? mw * lineScale : mw * strokeWidth * lineScale;
    const hp = units === "userSpaceOnUse" ? mh * lineScale : mh * strokeWidth * lineScale;
    return { length: vw ? Math.max(0, refX / vw * wp) : wp, width: hp };
  };
  const arrows = [];
  const ids = new Set(real.map((b) => b.id));
  const end = (v) => { if (!v) return null; if (ids.has(v)) return v; const s = v.split(/[:.]/)[0]; return ids.has(s) ? s : v; };
  for (const el of root.querySelectorAll("[data-from],[data-to],path,line,polyline")) {
    if (hiddenPlace(el) || el.closest("[data-skip]")) continue;
    const s = getComputedStyle(el);
    const marker = (el, style, start) => style.getPropertyValue(start ? "marker-start" : "marker-end") || style[start ? "markerStart" : "markerEnd"] || el.getAttribute(start ? "marker-start" : "marker-end");
    const heads = [marker(el, s, true), marker(el, s, false)].map((v) => v && v !== "none");
    const named = isArrow(el);
    if (!named && (!(heads[0] || heads[1]) || el.parentElement.closest("[data-from],[data-to]"))) continue;
    let line = el;
    if (!(el instanceof SVGGeometryElement)) {
      const ways = [...el.querySelectorAll("path,line,polyline")].filter((p) => !hiddenPlace(p)).sort((a, b) => b.getTotalLength() - a.getTotalLength());
      if (!ways.length) { errors.push(`arrow ${el.getAttribute("data-from")} -> ${el.getAttribute("data-to")} has no line`); continue; }
      line = ways[0];
    }
    const ls = getComputedStyle(line);
    const lvals = [marker(line, ls, true), marker(line, ls, false)];
    const lh = lvals.map((v) => v && v !== "none");
    let length = 0;
    try { length = line.getTotalLength(); } catch { /* no geometry */ }
    if (!length) { errors.push(`arrow ${el.getAttribute("data-from")} -> ${el.getAttribute("data-to")} has no line`); continue; }
    const m = line.getScreenCTM();
    const scale = Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
    const steps = Math.max(2, Math.ceil((length * scale) / 6));
    const points = [];
    for (let i = 0; i <= steps; i++) {
      const p = line.getPointAtLength((length * i) / steps);
      points.push([round(m.a * p.x + m.c * p.y + m.e - ox), round(m.b * p.x + m.d * p.y + m.f - oy)]);
    }
    const rawWidth = parseFloat(ls.strokeWidth) || 1;
    const tipPast = (urlValue) => {
      const hit = urlValue && /#([^"')\s]+)/.exec(urlValue);
      if (!hit) return 0;
      const marker = [...root.querySelectorAll("marker")].find((x) => x.getAttribute("id") === hit[1]);
      if (!marker) return 0;
      const vb = (marker.getAttribute("viewBox") || "").trim().split(/[ ,]+/).map(Number);
      if (vb.length !== 4 || !(vb[2] > 0)) return 0;
      const refX = parseFloat(marker.getAttribute("refX") ?? "0");
      let b = null;
      for (const s of marker.querySelectorAll("path,line,polyline,polygon,circle,ellipse,rect")) {
        if (!(s instanceof SVGGeometryElement)) continue;
        try { const q = s.getBBox(); if (q.width || q.height) b = join(b, [q.x, q.y, q.x + q.width, q.y + q.height]); } catch { /* no geometry */ }
      }
      if (!b) return 0;
      const units = marker.getAttribute("markerUnits") ?? "strokeWidth";
      const mw = parseFloat(marker.getAttribute("markerWidth") ?? "3");
      return Math.max(0, (b[2] - refX) * mw / vb[2] * (units === "strokeWidth" ? rawWidth : 1) * scale);
    };
    const reachStart = tipPast(lvals[0]), reachEnd = tipPast(lvals[1]);
    if (reachStart > 0 && points.length > 1) {
      const a = points[0], b = points[1], n = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (n > 0) points[0] = [round(a[0] - (b[0] - a[0]) * reachStart / n), round(a[1] - (b[1] - a[1]) * reachStart / n)];
    }
    if (reachEnd > 0 && points.length > 1) {
      const a = points[points.length - 1], b = points[points.length - 2], n = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (n > 0) points[points.length - 1] = [round(a[0] + (a[0] - b[0]) * reachEnd / n), round(a[1] + (a[1] - b[1]) * reachEnd / n)];
    }
    const width = rawWidth;
    const dash = ls.strokeDasharray === "none" ? [] : ls.strokeDasharray.split(/[ ,]+/).map(parseFloat).filter((v) => v >= 0);
    const style = !dash.length || !dash.some((v) => v > 0) ? "solid" : dash[0] <= 1.3 * width ? "dotted" : "dashed";
    const headEnd = markerSpec(lvals[1], width, scale);
    const headStart = markerSpec(lvals[0], width, scale);
    const headSpec = headEnd || headStart;
    arrows.push({ id: el.getAttribute("data-id") || el.id || `a${arrows.length + 1}`, from: end(el.getAttribute("data-from")), to: end(el.getAttribute("data-to")),
      heads: lh[0] && lh[1] ? "both" : lh[1] ? "end" : lh[0] ? "start" : el.getAttribute("data-heads") || (el !== line || el.hasAttribute("data-drawn-heads") ? "end" : "none"),
      style, points, label: el.getAttribute("data-label"), width: round(width * scale), colour: ls.stroke,
      ...(headSpec ? { head: round(headSpec.length), head_w: round(headSpec.width) } : {}),
      ...(headEnd ? { head_end: round(headEnd.length), head_w_end: round(headEnd.width) } : {}),
      ...(headStart ? { head_start: round(headStart.length), head_w_start: round(headStart.width) } : {}) });
  }
  // ----- pixel pictures: where each fills in the scene and how many pixels it has
  const pictures = [];
  for (const i of root.querySelectorAll("image,img")) {
    if (hiddenPlace(i) || !seen(i)) continue;
    const isImg = i.localName === "img";
    const href = isImg ? i.getAttribute("src") : (i.getAttribute("href") || i.getAttributeNS("http://www.w3.org/1999/xlink", "href") || i.getAttribute("xlink:href"));
    let iw = 0, ih = 0;
    if (isImg) {
      iw = i.naturalWidth || 0; ih = i.naturalHeight || 0;
    } else if (href) {
      try {
        const im = new Image();
        im.src = href;
        await im.decode();
        iw = im.naturalWidth || 0; ih = im.naturalHeight || 0;
      } catch { iw = ih = 0; }
    }
    if (!iw || !ih) {
      errors.push(`picture ${href || i.getAttribute("src") || "(no href)"} could not be read`);
      continue;
    }
    const box = isImg ? rectBox(i.getBoundingClientRect()) : shapeBox(i);
    if (!box) { errors.push(`picture ${href} has no place in the picture`); continue; }
    const around = i.closest("[data-box]");
    const raw = String(href || "").replace(/[?#][\s\S]*$/, "");
    const stem = raw && !raw.startsWith("data:") ? decodeURIComponent(raw.split(/[\\/]/).pop() || "") : "";
    const name = i.getAttribute("data-name") || i.getAttribute("data-box") || (around && around !== root ? around.getAttribute("data-box") : "") ||
                 i.id || stem || `picture${pictures.length + 1}`;
    pictures.push({ name, box: box4(box), pixels: [iw, ih] });
  }
  // what is marked data-skip is told too, so that no words hide there
  const skipped = [...root.querySelectorAll("[data-skip]")].filter((el) => !hiddenPlace(el) && !el.parentElement.closest("[data-skip]")).flatMap((el) =>
    [...(el.localName === "text" ? [el] : el.querySelectorAll("text")), ...(el.namespaceURI === NS ? [] : [el])].map((x) => clean(x.textContent))).filter(Boolean);
  // the places of the pieces, before their own visual content is hidden from the scene
  const pieces = [];
  for (const el of root.querySelectorAll("[data-piece]")) {
    if (el.closest("[data-piece]") !== el) continue;
    let box = null;
    if (isSvg) {
      const inner = el.querySelector("svg[data-piece-embedded]");
      box = rectBox((inner || el).getBoundingClientRect());
    } else {
      box = rectBox(el.getBoundingClientRect());
    }
    pieces.push({ name: el.getAttribute("data-piece"), box: box.map(round) });
  }
  const scene = { skipped, size: [round(W), round(H)], texts: texts.map((t) => ({ ...t, box: box4(t.box), font_px: round(t.font_px) })),
    boxes: real.map((b) => ({ id: b.id, box: box4(b.box), parent: b.parent, kind: b.kind, drawing: b.drawing, border: b.border, ...(b.outline ? { outline: b.outline } : {}),
      ...(b.value !== undefined ? { value: b.value } : {}), ...(b.scale ? { scale: b.scale, scaleAxis: b.scaleAxis } : {}) })),
    arrows, pictures, errors, fonts_missing: [...missing] };
  if (pieces.length) scene.pieces = pieces;
  return scene;
}

// the colour round each text, read from the picture itself; colours as #rrggbb
async function readGrounds({ png, texts, W }) {
  const img = new Image();
  img.src = `data:image/png;base64,${png}`;
  await img.decode();
  const c = document.createElement("canvas");
  c.width = img.naturalWidth; c.height = img.naturalHeight;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const k = img.naturalWidth / W;
  const hex = (r, gr, b) => "#" + [r, gr, b].map((v) => v.toString(16).padStart(2, "0")).join("");
  const one = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  return texts.map((t) => {
    one.clearRect(0, 0, 1, 1); one.fillStyle = "#fff"; one.fillRect(0, 0, 1, 1); one.fillStyle = t.colour; one.fillRect(0, 0, 1, 1);
    const own = one.getImageData(0, 0, 1, 1).data;
    const count = new Map();
    const add = (x, y) => {
      if (x < 0 || y < 0 || x >= c.width || y >= c.height) return;
      const d = g.getImageData(x, y, 1, 1).data, h = hex(d[0], d[1], d[2]);
      count.set(h, (count.get(h) || 0) + 1);
    };
    for (const b of t.lines && t.lines.length ? t.lines : [t.box]) {
      const x1 = Math.round(b[0] * k) - 4, y1 = Math.round(b[1] * k) - 4, x2 = Math.round(b[2] * k) + 4, y2 = Math.round(b[3] * k) + 4;
      const step = Math.max(1, Math.floor((x2 - x1) / 40));
      for (let x = x1; x <= x2; x += step) { add(x, y1); add(x, y2); }
      for (let y = y1; y <= y2; y += Math.max(1, Math.floor((y2 - y1) / 12))) { add(x1, y); add(x2, y); }
    }
    const best = [...count.entries()].sort((a, b) => b[1] - a[1])[0];
    return { colour: hex(own[0], own[1], own[2]), back: best ? best[0] : "#ffffff" };
  });
}

// ---------- the program ----------
const attr = (s) => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;");

export async function shoot({ src, out, base = path.dirname(src) }) {
  fs.mkdirSync(out, { recursive: true });
  const isSvg = src.endsWith(".svg");
  const given = process.env.AMG_LLM_TO_IMAGE_CHROMIUM;
  let chromePath = given ? path.resolve(given.replace(/^~(?=$|\/)/, process.env.HOME || "")) : path.join(H, "chromium-161.0.8219.4/chrome-headless-shell");
  if (given && fs.statSync(chromePath).isDirectory()) chromePath = path.join(chromePath, "chrome-headless-shell");
  const browser = await chromium.launch({ executablePath: chromePath, headless: true, chromiumSandbox: false,
    env: { ...process.env, FONTCONFIG_FILE: path.join(H, "fonts/fonts.conf") },
    args: ["--no-sandbox", "--allow-file-access-from-files", "--font-render-hinting=none", "--disable-gpu"] });
  const holder = path.join(out, ".page.html");
  try {
    const errors = [];
    const open = async (width, height, factor) => {
      const context = await browser.newContext({ viewport: { width: Math.ceil(width), height: Math.ceil(height) }, deviceScaleFactor: factor });
      const page = await context.newPage();
      page.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300)));
      page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text().slice(0, 300)); });
      page.on("requestfailed", (r) => errors.push(`could not read ${r.url().replace(pathToFileURL(base).href + "/", "").slice(0, 200)}`));
      return page;
    };
    let page, W, picH;
    if (isSvg) {
      const source = fs.readFileSync(src, "utf8");
      const css = pathToFileURL(path.join(H, "fonts/fonts.css")).href;
      fs.writeFileSync(holder, `<!doctype html><html><head><meta charset="utf-8"><base href="${attr(pathToFileURL(base).href)}/"><link rel="stylesheet" href="${attr(css)}">` +
        `<style>html,body{margin:0;background:#fff}svg{display:block}</style></head><body></body></html>`);
      const put = (text) => {
        const doc = new DOMParser().parseFromString(text, "image/svg+xml");
        const bad = doc.querySelector("parsererror");
        if (bad) return { wrong: bad.textContent.replace(/\s+/g, " ").slice(0, 400) };
        const svg = document.body.appendChild(document.importNode(doc.documentElement, true));
        const vb = svg.viewBox && svg.viewBox.baseVal;
        const w = vb && vb.width ? vb.width : parseFloat(svg.getAttribute("width")), h = vb && vb.height ? vb.height : parseFloat(svg.getAttribute("height"));
        if (!(w > 0 && h > 0)) return { wrong: 'the <svg> element needs viewBox="0 0 W H"' };
        svg.setAttribute("width", w); svg.setAttribute("height", h);
        svg.style.width = `${w}px`; svg.style.height = `${h}px`;
        return { w, h };
      };
      const first = await open(800, 600, 1);
      await first.goto(pathToFileURL(holder).href);
      const size = await first.evaluate(put, source);
      if (size.wrong) throw new SourceError(`${path.basename(src)}: ${size.wrong}`);
      await first.context().close();
      errors.length = 0;
      [W, picH] = [size.w, size.h];
      page = await open(W, picH, 3840 / Math.max(W, picH));
      await page.goto(pathToFileURL(holder).href);
      await page.evaluate(put, source);
    } else {
      const settle = async (p) => {
        await p.goto(pathToFileURL(src).href, { waitUntil: "load" });
        await p.evaluate(async () => { await document.fonts.ready; if (window.figureReady) await window.figureReady; });
        return p.evaluate(() => { const f = document.querySelector("#figure"); if (!f) return null; const r = f.getBoundingClientRect(); return [r.width, r.height, f.scrollWidth, f.scrollHeight]; });
      };
      const first = await open(2048, 2048, 1);
      const size = await settle(first);
      if (!size || !(size[0] > 0 && size[1] > 0)) throw new SourceError('the page needs one element with id="figure" that has a width and a height');
      await first.context().close();
      errors.length = 0;
      [W, picH] = size;
      page = await open(W, picH, 3840 / Math.max(W, picH));
      await settle(page);
    }
    // every font that the page names is loaded before anything is measured
    await page.evaluate(async () => {
      const used = new Set();
      for (const el of document.querySelectorAll("body *")) { const s = getComputedStyle(el); used.add(`${s.fontStyle} ${s.fontWeight} 20px ${s.fontFamily}`); }
      await Promise.all([...used].map((f) => document.fonts.load(f).catch(() => null)));
      await document.fonts.ready;
      await Promise.all([...document.images].map((i) => i.decode().catch(() => null)));
    });
    await page.evaluate(sizeHeads);
    const scene = await page.evaluate(readScene, isSvg);
    await page.evaluate(trimShafts);
    const png = await page.screenshot({ path: path.join(out, "figure.png"), clip: { x: 0, y: 0, width: W, height: picH }, animations: "disabled" });
    const shrunk = await page.evaluate(async ({ data, sizes }) => {
      const img = new Image();
      img.src = `data:image/png;base64,${data}`;
      await img.decode();
      const made = {};
      for (const [file, side] of sizes) {
        const k = side / Math.max(img.naturalWidth, img.naturalHeight);
        const w = Math.max(1, Math.round(img.naturalWidth * k)), h = Math.max(1, Math.round(img.naturalHeight * k));
        const c = document.createElement("canvas");
        c.width = w; c.height = h;
        const g = c.getContext("2d");
        g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
        g.drawImage(img, 0, 0, w, h);
        made[file] = c.toDataURL("image/png").split(",")[1];
      }
      return made;
    }, { data: png.toString("base64"), sizes: [["view.png", 2048], ["print.png", 528]] });
    fs.writeFileSync(path.join(out, "view.png"), Buffer.from(shrunk["view.png"], "base64"));
    fs.writeFileSync(path.join(out, "print.png"), Buffer.from(shrunk["print.png"], "base64"));
    const grounds = await page.evaluate(readGrounds, { png: png.toString("base64"), texts: scene.texts, W });
    scene.texts.forEach((t, i) => Object.assign(t, grounds[i]));
    scene.errors = [...new Set([...scene.errors, ...errors])];
    await page.emulateMedia({ media: "screen" });
    await page.addStyleTag({ content: `@page{margin:0;size:${W}px ${picH}px}html,body{margin:0!important}` });
    await page.pdf({ path: path.join(out, "figure.pdf"), width: `${W}px`, height: `${picH}px`, printBackground: true, pageRanges: "1" });
    fs.writeFileSync(path.join(out, "scene.json"), JSON.stringify(scene, null, 1));
    return scene;
  } finally {
    await browser.close().catch(() => null);
    fs.rmSync(holder, { force: true });
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const o = {};
  for (let i = 2; i < process.argv.length; i += 2) {
    const key = process.argv[i].replace(/^--/, ""), value = process.argv[i + 1];
    if (!["src", "out", "base"].includes(key) || value === undefined) { console.error("usage: node scene_browser.mjs --src FILE --out FOLDER [--base FOLDER]"); process.exit(2); }
    o[key] = value;
  }
  if (!o.src || !o.out) { console.error("usage: node scene_browser.mjs --src FILE --out FOLDER [--base FOLDER]"); process.exit(2); }
  try {
    await shoot({ src: path.resolve(o.src), out: path.resolve(o.out), base: o.base ? path.resolve(o.base) : undefined });
  } catch (e) {
    console.error(e instanceof SourceError ? e.message : `the browser failed: ${String(e.message).split("\n").slice(0, 6).join("\n")}`);
    process.exit(1);
  }
}
