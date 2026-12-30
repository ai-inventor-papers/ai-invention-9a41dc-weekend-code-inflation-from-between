// Places parts and groups from natural sizes, never asks coordinates from the figure.
// Order: natural sizes inside out -> fit against the canvas -> share leftover into gaps
// (or into grow children) -> align -> scaled ports.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dark } from "../parts/_words.mjs";
import { KitError, fail, isPlainObject, r, shortList } from "./util.mjs";

const KIT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
// drawn things stand free; "frame": true puts them into a box
const FRAMELESS = new Set(["token_strip", "matrix", "small_network", "tensor_slab", "plot", "equation"]);
const GRAPH_PARTS = ["row", "column", "grid", "stack"];

function mod(partsDir, name) {
  const p = path.join(partsDir, `${name}.mjs`);
  if (!fs.existsSync(p)) return null;
  return import(pathToFileURL(p).href);
}

export async function loadParts(spec, partsDir, measure, style, forNode) {
  const dir = partsDir || path.join(KIT_ROOT, "parts");
  if (!fs.existsSync(dir)) fail([`${spec.file}: parts folder ${dir} is missing`]);
  const names = fs.readdirSync(dir).filter(f => f.endsWith(".mjs")).filter(f => {
    if (f === "style.mjs") return false;
    try { return /export\s+function\s+(size|draw)\b/.test(fs.readFileSync(path.join(dir, f), "utf8")); } catch { return false; }
  }).map(f => f.slice(0, -4));
  const partsWanted = [...new Set(spec.nodeList.filter(n => n.kind === "part").map(n => n.part))];
  const cache = new Map();
  const get = async (name) => {
    if (cache.has(name)) return cache.get(name);
    const module = await mod(dir, name);
    if (!module) fail([`${spec.file}:${locatePart(spec, name)}: part "${name}" is not in the kit (parts: ${shortList(names)})`]);
    if (typeof module.size !== "function" || typeof module.draw !== "function") {
      fail([`${spec.file}:${locatePart(spec, name)}: part "${name}" does not export function size(spec, style, measure) and draw(spec, style, w, h)`]);
    }
    cache.set(name, module);
    return module;
  };
  function locatePart(spec, name) {
    const n = spec.nodeList.find(x => x.kind === "part" && x.part === name);
    return n ? n.partLine : 1;
  }

  for (const n of spec.nodeList.filter(x => x.kind === "part")) {
    const module = await get(n.part);
    let out;
    try {
      const own = forNode(n);
      n.frameless = FRAMELESS.has(n.part) && n.spec.frame !== true;
      n.style = n.frameless ? { ...own.style, padding: 6 } : own.style;
      out = module.size(n.spec, n.style, own.measure);
    } catch (e) {
      fail([`${spec.file}:${n.locLine}: part "${n.part}" in node "${n.id}": size() failed: ${e.message}`]);
    }
    if (out && typeof out.then === "function") fail([`${spec.file}:${n.locLine}: part "${n.part}" in node "${n.id}": size() must be synchronous, not a Promise`]);
    if (!isPlainObject(out) || !Number.isFinite(out.w) || !Number.isFinite(out.h) || out.w <= 0 || out.h <= 0) {
      fail([`${spec.file}:${n.locLine}: part "${n.part}" in node "${n.id}": size() returned ${JSON.stringify(out)}; it must return { w, h, ports } with positive numbers`]);
    }
    const ports = normalizePorts(out.ports, out.w, out.h, spec.file, n);
    n.natW = Math.ceil(out.w - 1e-6);
    n.natH = Math.ceil(out.h - 1e-6);
    n.portsRaw = ports;
    n.partModule = module;
  }
  return cache;
}

function normalizePorts(raw, w, h, file, node) {
  const at = `${file}:${node.locLine}`;
  if (!isPlainObject(raw)) fail([`${at}: part "${node.part}" in node "${node.id}": size() must return ports { right, left, top, bottom }; got ${JSON.stringify(raw)}`]);
  const ports = {};
  for (const [name, p] of Object.entries(raw)) {
    if (!Array.isArray(p) || p.length !== 4 || !p.every(Number.isFinite)) {
      fail([`${at}: part "${node.part}" in node "${node.id}" port "${name}" must be [x, y, dx, dy] with finite numbers, got ${JSON.stringify(p)}`]);
    }
    ports[name] = [Number(p[0]), Number(p[1]), Number(p[2]), Number(p[3])];
  }
  const defaults = {
    right: [w, h / 2, 1, 0], left: [0, h / 2, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1],
  };
  for (const k of ["right", "left", "top", "bottom"]) {
    if (!ports[k]) fail([`${at}: part "${node.part}" in node "${node.id}" has no port "${k}": every part gives right, left, top, bottom, e.g. ${k}: [${defaults[k].join(", ")}]`]);
    if (Math.abs(ports[k][2]) + Math.abs(ports[k][3]) < 0.5) fail([`${at}: port "${k}" of "${node.id}" needs an outward direction in [x, y, dx, dy]`]);
  }
  return ports;
}

function gapFor(node, style) {
  if (node.gap !== null && node.gap !== undefined) return node.gap;
  if (node.groupType === "stack") return 8;
  const allPanels = node.children.length > 0 && node.children.every(c => c.kind === "group" && c.panel);
  return allPanels ? style.panel_gap : style.gap;
}

function panelHeader(node, style) {
  return node.kind === "group" && node.panel && node.panel.title ? style.panel_title_px * 1.35 : 0;
}

function panelPad(node, style) {
  return node.kind === "group" && node.panel ? style.padding : 0;
}

function insetStrips(node) {
  let leftStrip = 0, rightStrip = 0;
  const sides = { left: [], right: [] };
  for (const e of node.insets) {
    const side = e.corner.endsWith("left") ? "left" : "right";
    const top = e.corner.startsWith("top");
    const strip = e.node.natW + 2 * e.margin;
    if (side === "left") leftStrip = Math.max(leftStrip, strip);
    else rightStrip = Math.max(rightStrip, strip);
    sides[side].push({ top, wi: e.node.natW, hi: e.node.natH, m: e.margin, corner: e.corner, e });
  }
  function sideNeed(list) {
    if (!list.length) return 0;
    let topH = 0, botH = 0, topM = 0, botM = 0, topCount = 0, botCount = 0;
    for (const s of list) {
      if (s.top) { topH = Math.max(topH, s.hi); topM = Math.max(topM, s.m); topCount++; }
      else { botH = Math.max(botH, s.hi); botM = Math.max(botM, s.m); botCount++; }
    }
    if (topCount && botCount) return topH + botH + topM + botM + Math.max(topM, botM);
    if (topCount) return topH + 2 * topM;
    return botH + 2 * botM;
  }
  return { leftStrip, rightStrip, sideNeedLeft: sideNeed(sides.left), sideNeedRight: sideNeed(sides.right), sides };
}

function naturalize(node, style, visiting) {
  if (node._natDone) return;
  if (visiting.has(node.id)) fail([`layout: inset cycle at "${node.id}"`]);
  visiting.add(node.id);
  if (node.kind === "part") {
    node.baseW = node.natW; node.baseH = node.natH;
    node.contentNatW = node.natW; node.contentNatH = node.natH;
    node.innerNatW = node.natW; node.innerNatH = node.natH;
    node._natDone = true; visiting.delete(node.id); return;
  }
  for (const c of node.children) naturalize(c, style, visiting);
  for (const e of node.insets) naturalize(e.node, style, visiting);

  // same, inside out (stack shares widths by default)
  if (node.same === "width" || node.groupType === "stack") {
    const mw = Math.max(...node.children.map(c => c.baseW));
    for (const c of node.children) c.baseW = mw;
  }
  if (node.same === "height" || (node.groupType === "stack" && node.same === "height")) {
    const mh = Math.max(...node.children.map(c => c.baseH));
    for (const c of node.children) c.baseH = mh;
  }

  const g = gapFor(node, style);
  const cs = node.children;
  // a gap is never smaller than the label of the arrow that crosses it
  const gaps = cs.slice(1).map((_, i) => Math.max(g, node.gapNeed?.[i] ?? 0));
  const sumGaps = gaps.reduce((s, x) => s + x, 0);
  node.gaps = gaps;
  let contentW, contentH;
  if (node.groupType === "row") {
    contentW = cs.reduce((s, c) => s + c.baseW, 0) + sumGaps;
    contentH = Math.max(...cs.map(c => c.baseH));
  } else if (node.groupType === "column" || node.groupType === "stack") {
    contentH = cs.reduce((s, c) => s + c.baseH, 0) + sumGaps;
    contentW = Math.max(...cs.map(c => c.baseW));
  } else {
    const C = node.gridCols, R = node.gridRows;
    const colW = new Array(C).fill(0), rowH = new Array(R).fill(0);
    cs.forEach((c, i) => {
      const rr = Math.floor(i / C), cc = i % C;
      colW[cc] = Math.max(colW[cc], c.baseW);
      rowH[rr] = Math.max(rowH[rr], c.baseH);
    });
    contentW = colW.reduce((s, x) => s + x, 0) + g * (C - 1);
    contentH = rowH.reduce((s, x) => s + x, 0) + g * (R - 1);
  }
  const strips = insetStrips(node);
  node.contentNatW = contentW; node.contentNatH = contentH;
  const ln = lanesOf(node);
  node.innerNatW = contentW + strips.leftStrip + strips.rightStrip + ln.left + ln.right;
  node.innerNatH = Math.max(contentH, strips.sideNeedLeft, strips.sideNeedRight) + ln.above + ln.below;
  const pad = panelPad(node, style), header = panelHeader(node, style);
  node.natW = node.innerNatW + 2 * pad;
  node.natH = node.innerNatH + 2 * pad + header;
  node.baseW = node.natW; node.baseH = node.natH;
  node.natGap = g;
  node._natDone = true;
  visiting.delete(node.id);
}

// ways back run in lanes at the edge of the smallest group that holds both boxes
export const LANE = 66;
function lanesOf(node) {
  const n = k => (node.lanes?.[k]?.length ?? 0) * LANE;
  return { above: n("above"), below: n("below"), left: n("left"), right: n("right") };
}

// Which parts may grow when there is room: boxes and pictures; signs, words and formulas stay as they are.
const GROWS = new Set(["card", "bars", "drawing", "document", "database"]);
const GROW_MAX = 0.35;
const capOf = (c, dim) => (c.kind !== "part" ? Infinity : GROWS.has(c.part) ? GROW_MAX * (dim === "w" ? c.baseW : c.baseH) : 0);

// Shares what is left on the main axis: a little into the gaps, then into boxes (at most 35 % each) and groups, the rest evenly into gaps and both ends.
function share(node, cs, rem, dim) {
  const n = cs.length, gaps = [...node.gaps], extra = new Array(n).fill(0);
  if (rem <= 0) return { gaps, extra, off: 0 };
  if (node.grow === "even") return { gaps, extra: extra.map(() => rem / n), off: 0 };
  if (node.grow && typeof node.grow === "object") return { gaps, extra: cs.map(c => (node.grow.ids.includes(c.id) ? rem / node.grow.ids.length : 0)), off: 0 };
  if (node.grow !== "none") {
    const sum = gaps.reduce((s, x) => s + x, 0);
    const first = Math.min(rem * 0.3, sum * 0.6);
    if (sum > 0) { gaps.forEach((x, i) => { gaps[i] = x + first * x / sum; }); rem -= first; }
    let open = cs.map((_, i) => i);
    while (rem > 0.5 && open.length) {
      const base = open.reduce((s, i) => s + (dim === "w" ? cs[i].baseW : cs[i].baseH), 0);
      let given = 0;
      const still = [];
      for (const i of open) {
        const want = rem * (dim === "w" ? cs[i].baseW : cs[i].baseH) / base, cap = capOf(cs[i], dim) - extra[i], d = Math.min(want, cap);
        extra[i] += d; given += d;
        if (d < cap - 0.01) still.push(i);
      }
      rem -= given;
      if (still.length === open.length) break;
      open = still;
    }
  }
  if (rem <= 0.5) return { gaps, extra, off: 0 };
  const each = rem / (n + 1);
  return { gaps: gaps.map(x => x + each), extra, off: each };
}

// size of a child across the main axis when "align" is not given: groups fill, boxes grow a little
const across = (c, room, dim) => { const b = dim === "w" ? c.baseW : c.baseH; return Math.min(room, b + capOf(c, dim)); };

function round2(n) { return Math.round(n * 100) / 100; }

function widestLeaf(node, dim) {
  let best = null;
  function walk(n) {
    if (n.kind === "part") {
      const v = dim === "w" ? n.baseW : n.baseH;
      if (!best || v > best.v) best = { v, node: n };
    } else for (const c of n.children) walk(c);
  }
  if (node.kind === "part") walk(node); else for (const c of node.children) walk(c);
  return best;
}

function textHint(leaf) {
  const spec = leaf.spec || {};
  let s = spec.title ?? spec.body ?? spec.label ?? spec.text ?? "";
  if (typeof s !== "string") s = "";
  s = s.replace(/\s+/g, " ").trim();
  if (!s) return leaf.id;
  return `"${leaf.id}" (${s.length > 30 ? s.slice(0, 28) + "..." : s})`;
}

function proposal(node, dim, spec, style, widest) {
  const leaf = widest ? textHint(widest.node) : `the widest box`;
  if (node.kind === "part") {
    return `shorten ${leaf} (split its text into lines or make it two parts), or use a ${dim === "w" ? "wider" : "taller"} size`;
  }
  const ids = node.children.map(c => c.id);
  if (node.groupType === "row") {
    return `split its children (${shortList(ids)}) into two rows inside a column, make it a grid with cols=2, shorten ${leaf}, or use a wider size`;
  }
  if (node.groupType === "column" || node.groupType === "stack") {
    return `make it a grid with cols=2 (or a row), shorten ${leaf}, or use a taller size`;
  }
  if (node.groupType === "grid") {
    return `it has grid cols=${node.gridCols}, rows=${node.gridRows} for ${node.children.length} children: use fewer cols or rows, shorten ${leaf}, or choose a wider size`;
  }
  return `shorten ${leaf} or use a larger size`;
}

function fitOverflow(spec, root, rootAvailW, rootAvailH, style) {
  const { file } = spec;
  const errs = [];
  const origAttr = { w: 0, h: 0 };
  function ancestors(node) {
    let p = node.parent, xw = 0, xh = 0;
    while (p) {
      if (p.kind === "group" && p.panel) { xw += 2 * style.padding; xh += 2 * style.padding + panelHeader(p, style); }
      p = p.parent;
    }
    return { xw, xh };
  }
  for (const dim of ["w", "h"]) {
    const need = dim === "w" ? root.natW : root.natH;
    const avail = dim === "w" ? rootAvailW : rootAvailH;
    if (need <= avail + 0.5) continue;
    // Find the deepest layout node whose need exceeds its available share; ties go deeper.
    let best = null;
    function walk(n, depth, parentNode) {
      if (n.kind === "part") {
        const nv = dim === "w" ? n.baseW : n.baseH;
        const av = dim === "w" ? avail - parentNode.xw : avail - parentNode.xh;
        if (nv > av + 0.5) {
          const ov = nv - av;
          if (!best || ov > best.ov + 0.5 || (Math.abs(ov - best.ov) <= 0.5 && depth > best.depth)) best = { ov, depth, node: n, nv, av };
        }
        return;
      }
      const nv = dim === "w" ? n.natW : n.natH;
      const av = dim === "w" ? avail - parentNode.xw : avail - parentNode.xh;
      let ov = nv - av;
      if (ov > 0.5) {
        if (!best || ov > best.ov + 0.5 || (Math.abs(ov - best.ov) <= 0.5 && depth > best.depth)) best = { ov, depth, node: n, nv, av };
      }
      const nextBounds = {
        xw: parentNode.xw + (n.panel ? 2 * style.padding : 0),
        xh: parentNode.xh + (n.panel ? 2 * style.padding + panelHeader(n, style) : 0),
      };
      for (const c of n.children) walk(c, depth + 1, nextBounds);
    }
    walk(root, 0, { xw: 0, xh: 0 });
    if (!best) best = { node: root, nv: need, av: avail, ov: need - avail };
    const n = best.node;
    const unit = dim === "w" ? "wide" : "tall";
    const wid = widestLeaf(n, dim);
    const type = n.kind === "part" ? `part "${n.part}"` : `${n.groupType} group`;
    const prop = proposal(n, dim, spec, style, wid);
    errs.push(`${file}:${n.locLine}: ${type} ${n.id ? `"${n.id}"` : ""} needs ${Math.round(best.nv)} of ${Math.round(best.av)} units ${unit} (picture ${dim === "w" ? spec.W : spec.H}, margins ${Math.round(spec.margin)} and older panels): ${prop}`);
  }
  if (errs.length) fail(errs);
}

function layoutChildError(spec, node, dim, need, got, style) {
  const unit = dim === "w" ? "wide" : "tall";
  const wid = widestLeaf(node, dim);
  const prop = proposal(node, dim, spec, style, wid);
  fail([`${spec.file}:${node.locLine}: ${node.groupType} "${node.id}" children need ${Math.round(need)} of ${Math.round(got)} units ${unit}: ${prop}`]);
}

function layoutChildren(spec, node, rx, ry, RW, RH, style) {
  const cs = node.children, n = cs.length, g = node.natGap, type = node.groupType;
  const tol = 0.5;
  const align = node.align ?? "center";
  const grow = node.grow || false;
  const free = node.align === null || node.align === undefined;
  const sumGaps = (node.gaps ?? []).reduce((s, x) => s + x, 0);

  if (type === "row") {
    const sumW = cs.reduce((s, c) => s + c.baseW, 0);
    const need = sumW + sumGaps;
    const rem = RW - need;
    if (rem < -tol) layoutChildError(spec, node, "w", need, RW, style);
    const { gaps, extra, off } = share(node, cs, rem, "w");
    const crossAlloc = RH;
    let xCur = rx + off;
    for (let i = 0; i < n; i++) {
      const c = cs[i];
      const cw = c.baseW + extra[i];
      let ch, cy;
      if (align === "stretch") ch = crossAlloc;
      else ch = free ? across(c, crossAlloc, "h") : c.baseH;
      if (align === "start") cy = ry;
      else if (align === "end") cy = ry + crossAlloc - ch;
      else cy = ry + (crossAlloc - ch) / 2;
      allocate(spec, c, xCur, cy, cw, ch, style);
      xCur += cw + (i < n - 1 ? gaps[i] : 0);
    }
  } else if (type === "column" || type === "stack") {
    const sumH = cs.reduce((s, c) => s + c.baseH, 0);
    const need = sumH + sumGaps;
    const rem = RH - need;
    if (rem < -tol) layoutChildError(spec, node, "h", need, RH, style);
    // the sheets of a stack stay close together
    const { gaps, extra, off } = type === "stack" && !grow ? { gaps: node.gaps, extra: new Array(n).fill(0), off: Math.max(0, rem) / 2 } : share(node, cs, rem, "h");
    const crossAlloc = RW;
    let yCur = ry + off;
    for (let i = 0; i < n; i++) {
      const c = cs[i];
      const ch = c.baseH + extra[i];
      let cw, cx;
      if (align === "stretch") cw = crossAlloc;
      else cw = free ? across(c, crossAlloc, "w") : c.baseW;
      if (align === "start") cx = rx;
      else if (align === "end") cx = rx + crossAlloc - cw;
      else cx = rx + (crossAlloc - cw) / 2;
      allocate(spec, c, cx, yCur, cw, ch, style);
      yCur += ch + (i < n - 1 ? gaps[i] : 0);
    }
  } else { // grid
    const C = node.gridCols, R = node.gridRows;
    const colW = new Array(C).fill(0), rowH = new Array(R).fill(0);
    cs.forEach((c, i) => {
      const rr = Math.floor(i / C), cc = i % C;
      colW[cc] = Math.max(colW[cc], c.baseW);
      rowH[rr] = Math.max(rowH[rr], c.baseH);
    });
    const natW = colW.reduce((s, x) => s + x, 0) + g * (C - 1);
    const natH = rowH.reduce((s, x) => s + x, 0) + g * (R - 1);
    let remX = RW - natW, remY = RH - natH;
    if (remX < -tol) layoutChildError(spec, node, "w", natW, RW, style);
    if (remY < -tol) layoutChildError(spec, node, "h", natH, RH, style);
    remX = Math.max(0, remX); remY = Math.max(0, remY);
    let gapX = g, gapY = g, offX = 0, offY = 0, fillCells = false;
    if (grow === "even") {
      fillCells = true;
      for (let c = 0; c < C; c++) colW[c] += remX / C;
      for (let rr = 0; rr < R; rr++) rowH[rr] += remY / R;
    } else {
      const grown = (size, dim, count) => { // cells grow like their boxes, the rest goes evenly between them and to both ends
        let rem = dim === "w" ? remX : remY;
        const caps = size.map((s, k) => Math.max(...cs.filter((_, i) => (dim === "w" ? i % C : Math.floor(i / C)) === k).map(c => capOf(c, dim)), 0));
        const open = caps.some(x => x === Infinity);
        const total = open ? rem * 0.85 : Math.min(rem * 0.7, caps.reduce((s, x) => s + x, 0));
        const weight = size.map((s, k) => (open ? (caps[k] === Infinity ? s : 0) : caps[k]));
        const sum = weight.reduce((s, x) => s + x, 0);
        if (grow !== "none" && sum > 0) { size.forEach((s, k) => { size[k] = s + total * weight[k] / sum; }); rem -= total; }
        return rem / (count + 1);
      };
      offX = grown(colW, "w", C); gapX = g + offX;
      offY = grown(rowH, "h", R); gapY = g + offY;
    }
    const colX = [], rowY = [];
    let x = rx + offX; for (let c = 0; c < C; c++) { colX[c] = x; x += colW[c] + (c < C - 1 ? gapX : 0); }
    let y = ry + offY; for (let rr = 0; rr < R; rr++) { rowY[rr] = y; y += rowH[rr] + (rr < R - 1 ? gapY : 0); }
    cs.forEach((c, i) => {
      const rr = Math.floor(i / C), cc = i % C;
      const cwCell = colW[cc], chCell = rowH[rr];
      let cw, ch, cx, cy;
      if (fillCells || align === "stretch") { cw = cwCell; ch = chCell; cx = colX[cc]; cy = rowY[rr]; }
      else {
        cw = free ? across(c, cwCell, "w") : c.baseW; ch = free ? across(c, chCell, "h") : c.baseH;
        if (align === "start") { cx = colX[cc]; cy = rowY[rr]; }
        else if (align === "end") { cx = colX[cc] + cwCell - cw; cy = rowY[rr] + chCell - ch; }
        else { cx = colX[cc] + (cwCell - cw) / 2; cy = rowY[rr] + (chCell - ch) / 2; }
      }
      allocate(spec, c, cx, cy, cw, ch, style);
    });
  }
}

function allocate(spec, node, x, y, W, H, style) {
  node.alloc = { x, y, w: W, h: H };
  if (node.kind === "part") return;
  const pad = panelPad(node, style), header = panelHeader(node, style);
  const innerX = x + pad, innerY = y + pad + header;
  const innerW = W - 2 * pad, innerH = H - 2 * pad - header;
  if (innerW < -0.5 || innerH < -0.5) {
    fail([`${spec.file}:${node.locLine}: group "${node.id}" was given ${round2(W)}x${round2(H)} units, smaller than its padding ${2 * pad} and header ${round2(header)}: give it a larger size or remove the panel title`]);
  }
  const strips = insetStrips(node);
  const ln = lanesOf(node);
  const normalX = innerX + strips.leftStrip + ln.left;
  const normalY = innerY + ln.above;
  const normalW = innerW - strips.leftStrip - strips.rightStrip - ln.left - ln.right;
  const normalH = innerH - ln.above - ln.below;
  // the lane next to the boxes is number 0
  (node.lanes?.below ?? []).forEach((c, k) => { c.lane = normalY + normalH + (k + 0.5) * LANE; });
  (node.lanes?.above ?? []).forEach((c, k) => { c.lane = normalY - (k + 0.5) * LANE; });
  (node.lanes?.left ?? []).forEach((c, k) => { c.lane = normalX - (k + 0.5) * LANE; });
  (node.lanes?.right ?? []).forEach((c, k) => { c.lane = normalX + normalW + (k + 0.5) * LANE; });
  if (normalW < node.contentNatW - 0.75) {
    const need = node.contentNatW + strips.leftStrip + strips.rightStrip + ln.left + ln.right;
    const wid = widestLeaf(node, "w");
    fail([`${spec.file}:${node.locLine}: group "${node.id}" needs ${Math.round(need)} of ${Math.round(innerW)} units wide inside its padding/inset corners: ${proposal(node, "w", spec, style, wid)}`]);
  }
  // place insets at corners with margin, normal children in the remaining strip
  const insetBoxes = [];
  for (const e of node.insets) {
    const wi = e.node.natW, hi = e.node.natH, m = e.margin;
    const left = e.corner.endsWith("left"), top = e.corner.startsWith("top");
    const ix = left ? innerX + m : innerX + innerW - m - wi;
    const insetY = top ? innerY + m : innerY + innerH - m - hi;
    if (ix < innerX - 0.5 || ix + wi > innerX + innerW + 0.5 || insetY < innerY - 0.5 || insetY + hi > innerY + innerH + 0.5) {
      fail([`${spec.file}:${e.line}: inset "${e.node.id}" in "${node.id}" does not fit at ${e.corner}: its box ${wi}x${hi} plus margin ${m} needs more room in the ${Math.round(innerW)}x${Math.round(innerH)} inner region`]);
    }
    insetBoxes.push({ id: e.node.id, x1: ix, y1: insetY, x2: ix + wi, y2: insetY + hi });
  }
  for (let i = 0; i < insetBoxes.length; i++) for (let j = i + 1; j < insetBoxes.length; j++) {
    const a = insetBoxes[i], b = insetBoxes[j];
    if (a.x1 < b.x2 - 0.5 && b.x1 < a.x2 - 0.5 && a.y1 < b.y2 - 0.5 && b.y1 < a.y2 - 0.5) {
      fail([`${spec.file}:${node.locLine}: insets "${a.id}" and "${b.id}" in "${node.id}" overlap on the same corner: put them at different corners (top-left, top-right, bottom-left, bottom-right) or nest one inside the other`]);
    }
  }
  for (const e of node.insets) {
    const wi = e.node.natW, hi = e.node.natH, m = e.margin;
    const left = e.corner.endsWith("left"), top = e.corner.startsWith("top");
    const ix = left ? innerX + m : innerX + innerW - m - wi;
    const insetY = top ? innerY + m : innerY + innerH - m - hi;
    allocate(spec, e.node, ix, insetY, wi, hi, style);
  }
  layoutChildren(spec, node, normalX, normalY, normalW, normalH, style);
}

function parentChain(node) {
  const out = [];
  let p = node.parent;
  while (p) { out.push(p); p = p.parent; }
  return out;
}

function visualParent(node, nodes) {
  let p = node.parent;
  while (p) {
    if (p.kind === "group" && p.panel) return p.id;
    p = p.parent;
  }
  return null;
}

function overlap(a, b, tol = 0.5) {
  return a.x1 < b.x2 - tol && b.x1 < a.x2 - tol && a.y1 < b.y2 - tol && b.y1 < a.y2 - tol;
}

function finalizePorts(spec, nodes) {
  nodes.forEach(n => {
    if (n.kind === "part") {
      const W = n.alloc.w, H = n.alloc.h, sx = W / n.natW, sy = H / n.natH;
      const p = {};
      for (const [k, [x, y, dx, dy]] of Object.entries(n.portsRaw)) {
        p[k] = [x * sx, y * sy, dx, dy];
      }
      // keep cardinal ports exactly on the border after scaling
      p.right[0] = W; p.left[0] = 0; p.top[1] = 0; p.bottom[1] = H;
      p.right[1] = H / 2; p.left[1] = H / 2; p.top[0] = W / 2; p.bottom[0] = W / 2;
      n.portsFinal = p;
    } else if (n.kind === "group" && n.panel) {
      const W = n.alloc.w, H = n.alloc.h;
      n.portsFinal = { right: [W, H / 2, 1, 0], left: [0, H / 2, -1, 0], top: [W / 2, 0, 0, -1], bottom: [W / 2, H, 0, 1] };
    } else n.portsFinal = null;
  });
}

function needsOfArrows(spec, measure, style) {
  const chain = n => { const out = []; for (let p = n; p; p = p.parent) out.push(p); return out; };
  for (const a of spec.arrows) {
    const A = chain(spec.nodesById.get(a.fromBox)), B = chain(spec.nodesById.get(a.toBox));
    const top = A.find(x => B.includes(x) && x.kind === "group" && x.id !== a.fromBox && x.id !== a.toBox);
    if (!top) continue;
    if (a.via) {
      top.lanes ??= { above: [], below: [], left: [], right: [] };
      top.lanes[a.via].push(a);
      continue;
    }
    if (!a.label) continue;
    const i = top.children.indexOf(A[A.indexOf(top) - 1]), j = top.children.indexOf(B[B.indexOf(top) - 1]);
    if (i < 0 || j < 0 || Math.abs(i - j) !== 1) continue;
    const s = [a.fromPort.split("@")[0], a.toPort.split("@")[0]];
    const need = top.groupType === "row" && s.includes("right") && s.includes("left") ? measure(a.label, 42, 500).w + 84
      : top.groupType === "column" && s.includes("bottom") && s.includes("top") ? 104 : 0;
    top.gapNeed ??= [];
    top.gapNeed[Math.min(i, j)] = Math.max(top.gapNeed[Math.min(i, j)] ?? 0, need);
  }
}

function applyAlign(spec, nodes, W, H, style) {
  const visibleNodes = nodes.filter(n => n.kind === "part" || (n.kind === "group" && n.panel));
  const boxes = new Map(visibleNodes.map(n => [n.id, { id: n.id, x1: n.alloc.x, y1: n.alloc.y, x2: n.alloc.x + n.alloc.w, y2: n.alloc.y + n.alloc.h }]));
  const isAncestorPanel = (candidate, node) => parentChain(node).some(p => p.id === candidate.id && p.kind === "group" && p.panel);
  for (const group of spec.alignGroups) {
    const parts = group.ids.map(id => spec.nodesById.get(id));
    const cy = parts.reduce((s, p) => s + p.alloc.y + p.alloc.h / 2, 0) / parts.length;
    const deltas = parts.map(p => cy - (p.alloc.y + p.alloc.h / 2));
    if (deltas.every(d => Math.abs(d) < 0.05)) continue;
    // try all moved at once
    const moved = parts.map((p, i) => ({ id: p.id, x1: p.alloc.x, y1: p.alloc.y + deltas[i], x2: p.alloc.x + p.alloc.w, y2: p.alloc.y + p.alloc.h + deltas[i], dy: deltas[i] }));
    const errors = [];
    for (const m of moved) {
      const p = spec.nodesById.get(m.id);
      if (m.y1 < 0 || m.y2 > H) errors.push(`"${m.id}" would leave off the picture (top ${round2(m.y1)}, bottom ${round2(m.y2)}, picture ${H})`);
      let parentNode = p.parent;
      while (parentNode && !(parentNode.kind === "group" && parentNode.panel)) parentNode = parentNode.parent;
      if (parentNode) {
        const bx = { x1: parentNode.alloc.x, y1: parentNode.alloc.y, x2: parentNode.alloc.x + parentNode.alloc.w, y2: parentNode.alloc.y + parentNode.alloc.h };
        if (m.y1 < bx.y1 - 0.5 || m.y2 > bx.y2 + 0.5) errors.push(`"${m.id}" would leave its panel "${parentNode.id}" (${round2(m.y1)}..${round2(m.y2)} vs panel ${round2(bx.y1)}..${round2(bx.y2)})`);
      }
      for (const b of boxes.values()) {
        if (b.id === m.id) continue;
        if (b.id === p.id) continue;
        const bn = spec.nodesById.get(b.id);
        if (bn && isAncestorPanel(bn, p)) continue;
        if (bn && bn.kind === "part" && isAncestorPanel(p, bn)) continue;
        if (overlap(m, b)) errors.push(`"${m.id}" would overlap "${b.id}" (${round2(m.y1)}..${round2(m.y2)} vs ${round2(b.y1)}..${round2(b.y2)})`);
      }
    }
    if (errors.length) {
      fail([
        `${spec.file}:${group.line}: align ${group.ids.join(", ")} on one horizontal line moves centre ${round2(cy)}:`,
        ...errors.slice(0, 6),
        `repair: align boxes whose centres already lie on one line (a row with align center does it by default), shorten moved boxes, or put them in the same row/column; do not shrink text`
      ]);
    }
    parts.forEach((p, i) => { p.alloc.y += deltas[i]; });
    parts.forEach(p => { boxes.set(p.id, { id: p.id, x1: p.alloc.x, y1: p.alloc.y, x2: p.alloc.x + p.alloc.w, y2: p.alloc.y + p.alloc.h }); });
  }
}

export async function buildLayout(spec, partsDir, place = null) {
  const { createMeasure, normalizeFont } = await import(new URL("./measure.mjs", import.meta.url).href);
  const style = spec.style;
  const measure = await createMeasure(style);
  const monoStyle = { ...style, font: "Latin Modern Mono" };
  const monoMeasure = await createMeasure(monoStyle);
  // "font" on a node: mono, or a family; tokens and code are in the typewriter face when the figure is in Latin Modern
  const others = new Map();
  for (const n of spec.nodeList) if (n.kind === "part" && n.spec.font && normalizeFont(n.spec.font) !== style.font && normalizeFont(n.spec.font) !== "Latin Modern Mono") {
    const st = { ...style, font: normalizeFont(n.spec.font) };
    others.set(st.font, { style: st, measure: await createMeasure(st) });
  }
  const forNode = n => {
    const f = n.spec.font ? normalizeFont(n.spec.font) : (["token_strip", "code_block"].includes(n.part) && style.font === "Latin Modern Roman" ? "Latin Modern Mono" : style.font);
    return f === style.font ? { style, measure } : f === "Latin Modern Mono" ? { style: monoStyle, measure: monoMeasure } : others.get(f);
  };
  await loadParts(spec, partsDir, measure, style, forNode);

  // parents: tree children -> parent; inset nodes -> host; legend -> null
  for (const n of spec.nodeList) {
    for (const c of n.children) c.parent = n;
  }
  for (const n of spec.nodeList) {
    if (n.insetOf) n.parent = spec.nodesById.get(n.insetOf);
  }
  if (spec.legendNode) spec.legendNode.parent = null;

  needsOfArrows(spec, measure, style);
  const visiting = new Set();
  naturalize(spec.root, style, visiting);
  if (spec.legendNode) naturalize(spec.legendNode, style, visiting);

  const { W, H } = spec;
  const m = spec.margin;
  const availW = W - 2 * m, availH = H - 2 * m;
  if (availW <= 0 || availH <= 0) fail([`${spec.file}: margins ${round2(m)} each side leave no room in ${W}x${H}; lower style.margin or use a larger size`]);

  let legendW = 0, legendH = 0, legendGap = style.gap;
  if (spec.legendNode) {
    legendW = spec.legendNode.natW; legendH = spec.legendNode.natH;
    if (legendW > availW + 0.5) {
      fail([`${spec.file}:${spec.legendNode.locLine}: legend needs ${Math.round(legendW)} of ${Math.round(availW)} units wide (picture ${W}, margin ${m} each side): shorten legend items, put them in two columns in the legend spec, or choose a wider size`]);
    }
    if (legendH + legendGap > availH) {
      fail([`${spec.file}:${spec.legendNode.locLine}: legend needs ${Math.round(legendH)} units tall plus gap ${Math.round(legendGap)}, of ${Math.round(availH)} after margins: shorten or drop legend items or choose a taller size`]);
    }
  }
  const rootAvailH = availH - (spec.legendNode ? legendH + legendGap : 0);
  const root = spec.root;

  // Fit root.
  if (place) {
    // the graph program places everything below
  } else if (root.kind === "part") {
    if (root.baseW > availW + 0.5) fitOverflow(spec, root, availW, rootAvailH, style);
    if (root.baseH > rootAvailH + 0.5) {
      const extra = spec.legendNode ? ` after leaving ${Math.round(legendH)} for legend and gap ${Math.round(legendGap)} (root may use ${Math.round(rootAvailH)} tall)` : "";
      fail([`${spec.file}:${root.locLine}: part "${root.part}" "${root.id}" needs ${Math.round(root.baseH)} of ${Math.round(rootAvailH)} units tall${extra} (picture ${H}, margins ${m}): shorten it, or put a legend beside/inside if it fits, or use a taller size`]);
    }
  } else {
    if (root.natW > availW + 0.5 || root.natH > rootAvailH + 0.5) {
      if (spec.legendNode && root.natH > rootAvailH + 0.5 && root.natH <= availH + 0.5) {
        fail([`${spec.file}:${root.locLine}: root ${root.groupType} "${root.id}" needs ${Math.round(root.natH)} units tall, but legend (${Math.round(legendH)} tall) and gap ${Math.round(legendGap)} leave ${Math.round(rootAvailH)} of ${Math.round(availH)} after margins: shorten the root layout (split it, shorten a box) or shorten the legend, or choose a taller size`]);
      }
      fitOverflow(spec, root, availW, rootAvailH, style);
    }
  }

  const rootY = spec.legendNode && spec.legendPlace === "top" ? m + legendH + legendGap : m;
  if (place) {
    await place({ spec, style, measure, x: m, y: rootY, w: availW, h: rootAvailH });
  } else if (root.kind === "part") {
    const x = m + (availW - root.baseW) / 2;
    const y = rootY + (rootAvailH - root.baseH) / 2;
    allocate(spec, root, x, y, root.baseW, root.baseH, style);
  } else {
    allocate(spec, root, m, rootY, availW, rootAvailH, style);
  }
  if (spec.legendNode) {
    const lx = m + (availW - legendW) / 2;
    const ly = spec.legendPlace === "top" ? m : m + availH - legendH;
    allocate(spec, spec.legendNode, lx, ly, legendW, legendH, style);
  }

  // every inset node must be allocated by its host
  for (const n of spec.nodeList) if (n.insetOf && !n.alloc) fail([`layout: inset "${n.id}" was never placed inside "${n.insetOf}"`]);

  applyAlign(spec, spec.nodeList, W, H, style);
  finalizePorts(spec, spec.nodeList);

  const nodes = spec.nodeList;
  return {
    spec, style, measure, partsDir: partsDir || path.join(KIT_ROOT, "parts"),
    W, H, margin: m, root, legendNode: spec.legendNode, legendPlace: spec.legendPlace,
    nodes, nodesById: spec.nodesById, connectors: spec.arrows,
    panelFill(node) {
      if (node.panel && node.panel.tone !== "neutral") return style.colours[node.panel.tone].fill;
      return style.colours.panel_ground;
    },
    panelStroke(node) { return style.colours.panel_border; },
    panelTitleColour(node) {
      if (node.panel && node.panel.tone !== "neutral") return dark(style.colours[node.panel.tone].stroke, style.colours[node.panel.tone].fill);
      return style.colours.text;
    },
    visualParent(node) { return visualParent(node, nodes); },
    boxes: () => {
      const out = [];
      for (const n of nodes) {
        if (n.kind === "part" || (n.kind === "group" && n.panel)) {
          out.push({
            id: n.id, node: n, kind: n.kind === "part" ? "part" : "panel",
            x1: n.alloc.x, y1: n.alloc.y, x2: n.alloc.x + n.alloc.w, y2: n.alloc.y + n.alloc.h,
            parent: visualParent(n, nodes),
          });
        }
      }
      return out;
    },
  };
}
