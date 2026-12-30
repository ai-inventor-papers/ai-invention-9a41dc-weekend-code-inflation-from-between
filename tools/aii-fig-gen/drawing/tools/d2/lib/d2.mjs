// D2 as the placer: figure.d2 says what joins what, parts.json what the boxes look like.
// Twice through D2: once to read names, words and lines; once with the measured sizes of our parts, to get the places.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { KitError, isPlainObject, shortList } from "./util.mjs";

const H = process.env.AMG_LLM_TO_IMAGE_HOME || path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache"), "amg-llm-to-image");
const D2 = path.join(H, "d2-0.12.0", "bin", "d2");
const FILE = "figure.d2 and parts.json";
const TOP = ["size", "style", "engine", "parts", "same", "legend", "grow", "around"];
const LANE = 66;
const EDGE = { above: "top", below: "bottom", left: "left", right: "right" };
const GROWS = new Set(["card", "bars", "drawing", "document", "database"]);
const PLAIN = "#0D32B2"; // D2's own line colour: nothing said
const HAS_WORDS = new Set(["card", "diamond", "circle", "text", "database", "document"]);

function d2(source, engine, padding) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "d2-"));
  const a = path.join(dir, "figure.d2"), b = path.join(dir, "out.svg");
  fs.writeFileSync(a, source);
  const more = engine === "elk" ? ["--elk-nodeNodeBetweenLayers", "76", "--elk-edgeNodeBetweenLayers", "36", "--elk-padding", padding] : ["--dagre-nodesep", "50", "--dagre-edgesep", "30"];
  try {
    execFileSync(D2, ["--layout", engine, ...more, "--pad", "0", a, b], { timeout: 40000, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, HOME: dir } });
    return fs.readFileSync(b, "utf8").replace(/<style.*?<\/style>/gs, "");
  } catch (e) {
    const said = String(e.stderr || e.message).split("\n").filter(l => /err:/.test(l)).map(l => l.replace(/^err:\s*/, "").replace(/[^\s:]*figure\.d2/g, "figure.d2").trim()).slice(0, 8);
    throw new KitError(said.length ? said : [`figure.d2: ${String(e.stderr || e.message).slice(-400)}`]);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
}

const unesc = s => s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&#34;|&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&#x?[0-9a-f]+;/gi, m => String.fromCodePoint(/x/i.test(m) ? parseInt(m.slice(3), 16) : parseInt(m.slice(2), 10))).replace(/&nbsp;/g, " ").replace(/&amp;/g, "&");
const words = g => {
  const m = /<text\b[^>]*>(.*?)<\/text>/s.exec(g);
  if (!m) return "";
  const spans = [...m[1].matchAll(/<tspan\b[^>]*?(?:\/>|>(.*?)<\/tspan>)/gs)];
  return unesc(spans.length ? spans.map(s => s[1] ?? "").join("\n") : m[1]).replace(/[ \t]+$/gm, "");
};
const attr = (t, n) => new RegExp(`\\s${n}="([^"]*)"`).exec(t)?.[1] ?? null;
const css = (t, n) => new RegExp(`(?:^|[;"])\\s*${n}:([^;"]+)`).exec(attr(t, "style") ?? "")?.[1] ?? null;

function shapeOf(g) {
  if (/<ellipse\b/.test(g)) return "circle";
  if (/<rect\b/.test(g)) return "card";
  const ways = [...g.matchAll(/<path\b[^>]*?\sd="([^"]*)"/g)].map(m => m[1].replace(/[^A-Za-z]/g, ""));
  if (!ways.length) return "text";
  const w = ways[0];
  if (w === "MCLCLCLCLCZ") return "diamond";
  if (w === "MCCVCCVZ" || w === "MHCCHCCZ") return "database";
  if (w === "MLLLCCZ" || w.startsWith("MHCLCVCH")) return "document";
  return "card";
}

function bounds(g) {
  const e = /<ellipse\b[^>]*>/.exec(g);
  if (e) { const v = k => Number(attr(e[0], k)); return { x: v("cx") - v("rx"), y: v("cy") - v("ry"), w: 2 * v("rx"), h: 2 * v("ry") }; }
  const q = /<rect\b[^>]*>/.exec(g);
  if (q) { const v = k => Number(attr(q[0], k)); return { x: v("x"), y: v("y"), w: v("width"), h: v("height") }; }
  return null; // only asked for boxes that we made rectangles
}

// names split at dots outside quotes
const split = id => id.match(/"(?:[^"\\]|\\.)*"|'[^']*'|[^.]+/g) ?? [id];

function read(svg) {
  const boxes = new Map(), lines = [];
  const vb = /<svg\b[^>]*\bclass="[^"]*d2-svg[^"]*"[^>]*viewBox="([^"]+)"/.exec(svg)[1].split(/\s+/).map(Number);
  // the groups of D2: <g class="BASE64 ..."> with a shape or a connection inside
  const heads = [...svg.matchAll(/<g class="(?!shape")([A-Za-z0-9+/=]+)(?: [^"]*)?"([^>]*)>(?=<g class="shape"|<marker\b|<path\b|<g mask=)/g)];
  heads.forEach((m, i) => {
    let id;
    try { id = unesc(Buffer.from(m[1], "base64").toString("utf8")); } catch { return; }
    const g = svg.slice(m.index + m[0].length, i + 1 < heads.length ? heads[i + 1].index : svg.length);
    const c = /^(?:(.*)\.)?\((.*) (->|<-|<->|--) (.*)\)\[(\d+)\]$/s.exec(id);
    if (c) {
      const p = /<path\b[^>]*class="connection[^>]*>/.exec(g)?.[0] ?? "";
      const n = (attr(p, "d") ?? "").match(/-?\d+(?:\.\d+)?/g)?.map(Number) ?? [];
      const pre = c[1] ? `${c[1]}.` : "";
      lines.push({ id, from: pre + c[2], to: pre + c[4], start: n.slice(0, 2), stop: n.slice(-2), points: n.length / 2, label: words(g).trim(),
        dashed: /stroke-dasharray/.test(p), dotted: parseFloat(css(p, "stroke-dasharray") ?? "99") / Number(css(p, "stroke-width") ?? 1.5) < 2.2, width: Number(css(p, "stroke-width") ?? 1.5), colour: attr(p, "stroke"),
        heads: (/marker-start=/.test(p) ? 1 : 0) + (/marker-end=/.test(p) ? 2 : 0), hidden: /["';]opacity:0(\.0+)?[;'"]/.test(m[0]) });
      return;
    }
    const s = /<g class="shape"\s*>(.*?)<\/g>/s.exec(g)?.[1] ?? "";
    const first = /<(?:rect|path|ellipse)\b[^>]*>/.exec(s)?.[0] ?? "";
    boxes.set(id, { path: id, label: words(g.slice(g.indexOf("</g>") + 4)), shape: shapeOf(s), box: bounds(s), stroke: attr(first, "stroke"),
      dashed: /stroke-dasharray/.test(first), hidden: /["';]opacity:0(\.0+)?[;'"]/.test(m[0]) });
  });
  return { vb: { x: vb[0], y: vb[1], w: vb[2], h: vb[3] }, boxes, lines };
}

// grids without a gap of their own: D2 gives them 60 on all sides, too much for a printed column
function grids(source) {
  const at = [], found = new Map();
  let word = "", quote = null;
  const say = () => {
    const m = /^\s*(?:(.*)\.)?(grid-columns|grid-rows|grid-gap|vertical-gap|horizontal-gap)\s*:/.exec(word.trimStart());
    if (m) {
      const id = [...at, ...(m[1] ? [m[1]] : [])].join("."), g = found.get(id) ?? { grid: false, gap: false };
      if (m[2].endsWith("gap")) g.gap = true; else g.grid = true;
      found.set(id, g);
    }
    word = "";
  };
  const text = source.replace(/\|(`*)(\w*)\s[\s\S]*?\1\|/g, "").replace(/^\s*#.*$/gm, "");
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quote) { word += c; if (c === "\\") word += text[++i] ?? ""; else if (c === quote) quote = null; continue; }
    if (c === '"') { quote = c; word += c; } else if (c === "{") { at.push(word.split(":")[0].trim()); word = ""; } else if (c === "}") { say(); at.pop(); } else if (c === "\n" || c === ";") say(); else word += c;
  }
  say();
  return [...found].filter(([, g]) => g.grid && !g.gap).map(([id]) => id);
}

// Lines between grid cells come from D2 as one slanted stroke: here the two sides are chosen, by length, bends and what stands in the way.
function sidesFor(A, B, others, taken) {
  const out = { right: [1, 0], left: [-1, 0], top: [0, -1], bottom: [0, 1] };
  const at = (q, s) => [q.x + q.w / 2 + out[s][0] * q.w / 2, q.y + q.h / 2 + out[s][1] * q.h / 2];
  const meets = (p, q, o) => Math.max(p[0], q[0]) > o.x - 4 && Math.min(p[0], q[0]) < o.x + o.w + 4 && Math.max(p[1], q[1]) > o.y - 4 && Math.min(p[1], q[1]) < o.y + o.h + 4;
  let best = null;
  for (const s of Object.keys(out)) for (const e of Object.keys(out)) {
    const a = at(A, s), b = at(B, e), us = out[s], endVec = out[e];
    const a2 = [a[0] + 40 * us[0], a[1] + 40 * us[1]], b2 = [b[0] + 40 * endVec[0], b[1] + 40 * endVec[1]];
    const dx = b[0] - a[0], dy = b[1] - a[1];
    let cost = Math.abs(dx) + Math.abs(dy);
    const facing = us[0] === -endVec[0] && us[1] === -endVec[1], ahead = us[0] * dx + us[1] * dy;
    if (ahead < 40) cost += 900; // sets out the wrong way
    if (-(endVec[0] * dx + endVec[1] * dy) < 40) cost += 900;
    if (facing) cost += Math.abs(us[0] ? dy : dx) < 0.35 * Math.min(us[0] ? A.h : A.w, us[0] ? B.h : B.w) ? 0 : 320; else cost += us[0] === endVec[0] && us[1] === endVec[1] ? 500 : 160;
    cost += taken("from", s) + taken("to", e);
    for (const o of others) {
      if (meets(a, a2, o) || meets(b, b2, o)) cost += 2000;
      // the middle part: one corner, or two corners half way
      const way = facing ? (us[0] ? [[(a[0] + b[0]) / 2, a[1]], [(a[0] + b[0]) / 2, b[1]]] : [[a[0], (a[1] + b[1]) / 2], [b[0], (a[1] + b[1]) / 2]]) : us[0] ? [[b[0], a[1]]] : [[a[0], b[1]]];
      const pts = [a, ...way, b];
      for (let i = 1; i < pts.length; i++) if (meets(pts[i - 1], pts[i], o)) { cost += 250; break; }
    }
    if (!best || cost < best.cost - 0.5) best = { cost, s, e };
  }
  return best;
}

export async function readGraph(src) {
  const f = path.join(src, "figure.d2");
  if (!fs.existsSync(f)) throw new KitError(["src/figure.d2 is not there"]);
  let source = fs.readFileSync(f, "utf8");
  for (const g of grids(source)) source += `\n${g ? `${g}.` : ""}grid-gap: ${g ? 40 : 80}`;
  const pf = path.join(src, "parts.json");
  let more = {};
  if (fs.existsSync(pf)) {
    try { more = JSON.parse(fs.readFileSync(pf, "utf8")); } catch (e) { throw new KitError([`parts.json: not valid JSON: ${e.message}`]); }
    if (!isPlainObject(more)) throw new KitError(["parts.json must be an object"]);
  }
  for (const k of Object.keys(more)) if (!TOP.includes(k)) throw new KitError([`parts.json: field "${k}" is not known (allowed: ${TOP.join(", ")})`]);
  const engine = more.engine ?? "elk";
  if (!["elk", "dagre"].includes(engine)) throw new KitError([`parts.json: engine "${engine}" is not known (elk, dagre)`]);
  const first = read(d2(source, engine, "[top=50,left=36,bottom=36,right=36]"));
  const looks = more.parts ?? {};

  // the last name of a box is its id, as in plan.json
  const byName = new Map(), short = new Map(), kids = new Map();
  for (const p of first.boxes.keys()) {
    const parts = split(p), name = parts[parts.length - 1].replace(/^["']|["']$/g, "");
    if (!/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(name)) throw new KitError([`figure.d2: the box "${name}" needs a short name of letters, digits, "-" and "_", its words after a colon: ${name.replace(/[^A-Za-z0-9]+/g, "_").toLowerCase().slice(0, 16)}: ${name}`]);
    if (byName.has(name)) throw new KitError([`figure.d2: the name "${name}" stands for two boxes (${byName.get(name)} and ${p}): give every box a name of its own, also inside different panels`]);
    byName.set(name, p); short.set(p, name);
    const up = parts.slice(0, -1).join(".");
    kids.set(up, [...(kids.get(up) ?? []), p]);
  }
  for (const k of Object.keys(looks)) if (!byName.has(k)) throw new KitError([`parts.json: "${k}" is no box of figure.d2 (boxes: ${shortList([...byName.keys()], 14)}); only the last name counts, without the names of its panels`]);
  if (!byName.size) throw new KitError(["figure.d2 has no boxes"]);

  const colour = c => (c && c.toUpperCase() !== PLAIN && /^#[0-9a-fA-F]{6}$/.test(c) ? c : undefined);
  const build = p => {
    const b = first.boxes.get(p), id = short.get(p), look = looks[id] ?? {}, tone = colour(b.stroke);
    if (kids.has(p)) {
      for (const k of Object.keys(look)) if (!["title", "tone", "ground"].includes(k)) throw new KitError([`parts.json: "${id}" is a panel (it holds boxes): it takes title, tone and ground, not "${k}"`]);
      const node = { id, row: kids.get(p).map(build) };
      if (!b.hidden) node.panel = { title: look.title ?? (b.label || null), ...(look.tone ?? tone ? { tone: look.tone ?? tone } : {}), ...(look.ground ? { ground: look.ground } : {}) };
      return node;
    }
    const node = { id, part: b.shape, ...look };
    if (HAS_WORDS.has(node.part) && node.title === undefined && node.body === undefined) {
      const i = b.label.indexOf("\n\n"); // an empty line parts title and body
      if (i > 0) { node.title = b.label.slice(0, i); node.body = b.label.slice(i + 2); } else if (b.label) node.title = b.label;
    } else if (!HAS_WORDS.has(node.part) && node.title === undefined && b.label && b.label !== id && ["drawing", "matrix", "bars", "plot", "layer_stack", "code_block", "bubble", "note"].includes(node.part)) node.title = b.label;
    if (tone && node.tone === undefined) node.tone = tone;
    if (b.dashed && node.dashed === undefined && node.part === "card") node.dashed = true;
    return node;
  };
  const figure = { size: more.size ?? "16:9", ...(more.style ? { style: more.style } : {}), root: { id: "whole-picture", row: kids.get("").map(build) }, arrows: [] };
  if (more.legend) figure.legend = more.legend;
  // ways round the outside: taken out of D2's hands, each in a lane at the edge of the picture
  const around = more.around ?? [];
  if (!Array.isArray(around) || around.some(a => !isPlainObject(a) || !EDGE[a.edge] || !a.from || !a.to)) throw new KitError(['parts.json: "around" is a list like [{"from": "horn", "to": "model", "edge": "below"}] (edge: above, below, left, right) for arrows that figure.d2 has']);
  const roundOf = l => around.find(a => a.from === short.get(l.from) && a.to === short.get(l.to));
  for (const a of around) if (!first.lines.some(l => roundOf(l) === a)) throw new KitError([`parts.json: around: figure.d2 has no arrow ${a.from} -> ${a.to}`]);
  const drawn = [];
  for (const l of first.lines) {
    if (l.hidden) continue;
    for (const e of [l.from, l.to]) if (!short.has(e)) throw new KitError([`figure.d2: the arrow ${l.id} ends at a box that isn't drawn`]);
    if (first.boxes.get(l.from).hidden || first.boxes.get(l.to).hidden) throw new KitError([`figure.d2: the arrow ${l.id} ends at an invisible group: end it at a box`]);
    const lane = roundOf(l);
    figure.arrows.push({ from: `${short.get(l.from)}.${lane ? EDGE[lane.edge] : "right"}`, to: `${short.get(l.to)}.${lane ? EDGE[lane.edge] : "left"}`, ...(lane ? { via: lane.edge } : {}), style: l.dotted ? "dotted" : l.dashed ? "dashed" : "solid", heads: ["none", "start", "end", "both"][l.heads], weight: l.width >= 3 ? "main" : "side",
      ...(l.label ? { label: l.label.replace(/\n+/g, " ") } : {}), ...(colour(l.colour) ? { colour: l.colour } : {}) });
    drawn.push(l.id);
  }
  const same = more.same ?? [];
  if (!Array.isArray(same) || same.some(g => !Array.isArray(g) || g.some(x => !byName.has(x) || kids.has(byName.get(x))))) throw new KitError(['parts.json: "same" is a list of lists of boxes that get one size: [["yes", "no"], ["a", "b", "c"]]']);
  const out = { file: FILE, source: JSON.stringify(figure, null, 1), scale: more.style?.scale ?? null, engine, report: "" };

  out.place = async ({ spec, style, measure, x, y, w, h }) => {
    const node = p => spec.nodesById.get(short.get(p));
    for (const g of same) {
      const ns = g.map(id => spec.nodesById.get(id));
      const W = Math.max(...ns.map(n => n.natW)), H = Math.max(...ns.map(n => n.natH));
      for (const n of ns) { n.natW = W; n.natH = H; n.sameSize = true; }
    }
    const add = [];
    for (const [p, b] of first.boxes) {
      const n = node(p);
      if (kids.has(p)) {
        const t = n.panel?.title;
        add.push(t ? `${p}.style.font-size: ${Math.min(100, Math.round(style.panel_title_px))}` : `${p}.label: ""`);
        if (t) add.push(`${p}.label: ${JSON.stringify(t)}`, ...(engine === "elk" ? [`${p}.width: ${Math.ceil(measure(t, style.panel_title_px, 700).w + 2 * style.padding)}`] : []));
      } else add.push(`${p}: "" {shape: rectangle; width: ${Math.ceil(n.natW)}; height: ${Math.ceil(n.natH)}}`);
    }
    const px = style.font === "Inter" ? 42 : 43;
    for (const l of first.lines) if (roundOf(l)) add.push(`${l.id}: null`); else if (l.label) add.push(`${l.id}.style.font-size: ${px}`);
    const lanes = { above: [], below: [], left: [], right: [] };
    for (const c of spec.arrows) if (c.via) lanes[c.via].push(c);
    x += LANE * lanes.left.length; w -= LANE * (lanes.left.length + lanes.right.length);
    y += LANE * lanes.above.length; h -= LANE * (lanes.above.length + lanes.below.length);
    lanes.above.forEach((c, k) => { c.lane = y - (k + 0.5) * LANE; });
    lanes.below.forEach((c, k) => { c.lane = y + h + (k + 0.5) * LANE; });
    lanes.left.forEach((c, k) => { c.lane = x - (k + 0.5) * LANE; });
    lanes.right.forEach((c, k) => { c.lane = x + w + (k + 0.5) * LANE; });
    const pad = Math.round(style.padding), titled = [...kids.keys()].some(p => p && node(p).panel?.title), top = titled ? Math.round(pad + 1.2 * style.panel_title_px + 16) : pad + 14;
    const now = read(d2(`${source}\n${add.join("\n")}\n`, engine, `[top=${top},left=${pad},bottom=${pad},right=${pad}]`));
    const v = now.vb;
    out.report = `natural size ${Math.round(v.w)} x ${Math.round(v.h)} of ${Math.round(w)} x ${Math.round(h)}`;
    if (v.w > w + 0.5 || v.h > h + 0.5) {
      const wide = v.w / w > v.h / h;
      const big = [...now.boxes.values()].filter(b => split(b.path).length === 1 && b.box).sort((a, b) => (wide ? b.box.w - a.box.w : b.box.h - a.box.h)).slice(0, 3).map(b => `${short.get(b.path)} ${Math.round(wide ? b.box.w : b.box.h)}`);
      const spare = wide ? 1 - v.h / h : 1 - v.w / w;
      throw new KitError([`figure.d2: ${engine} needs ${Math.round(v.w)} x ${Math.round(v.h)} units, the picture has ${Math.round(w)} x ${Math.round(h)}: too ${wide ? "wide" : "high"} (largest: ${big.join(", ")}).`,
        spare > 0.15 ? `${wide ? "Height" : "Width"} is free (${Math.round(100 * spare)} %): turn the direction (direction: ${wide ? "down" : "right"}), or put the boxes of the largest panel into a grid (grid-columns: ${wide ? "1 or 2" : "2 or 3"}).` : "Both directions are full: break words by hand (\\n), fewer words a box, grid-gap: 32 in grids, smaller drawings."]);
    }
    const sx = w / v.w, sy = h / v.h;
    const grow = more.grow === "none" ? [1, 1] : [Math.min(1.35, 1 + (sx - 1) * 0.6), Math.min(1.25, 1 + (sy - 1) * 0.5)];
    spec.root.alloc = { x, y, w, h };
    for (const [p, b] of now.boxes) {
      const n = node(p), q = b.box;
      if (!q) throw new KitError([`figure.d2: "${short.get(p)}" was not placed as a box`]);
      const cx = x + (q.x + q.w / 2 - v.x) * sx, cy = y + (q.y + q.h / 2 - v.y) * sy;
      let bw = q.w * sx, bh = q.h * sy;
      if (!kids.has(p)) {
        const g = GROWS.has(n.part);
        bw = g ? q.w * grow[0] : n.natW;
        bh = g ? q.h * grow[1] : n.natH;
      } else if (n.panel?.title) {
        const tw = measure(n.panel.title, style.panel_title_px, 700).w + 2 * style.padding;
        if (tw > bw + 1) throw new KitError([`figure.d2: the title "${n.panel.title}" needs ${Math.round(tw)} units, its panel is ${Math.round(bw)} wide: shorten it, or make the panel wider (direction, grid-columns)`]);
      }
      n.alloc = { x: cx - bw / 2, y: cy - bh / 2, w: bw, h: bh };
    }
    // the sides that D2 chose for each line
    const side = (q, pt) => { const d = [["left", Math.abs(pt[0] - q.x)], ["right", Math.abs(pt[0] - q.x - q.w)], ["top", Math.abs(pt[1] - q.y)], ["bottom", Math.abs(pt[1] - q.y - q.h)]]; return d.sort((a, b) => a[1] - b[1])[0][0]; };
    const lines = new Map(now.lines.map(l => [l.id, l]));
    const isSlanted = l => l && l.points === 2 && Math.abs(l.start[0] - l.stop[0]) > 1 && Math.abs(l.start[1] - l.stop[1]) > 1;
    // what leaves and arrives at each side: a side with a line the other way is avoided, at a pointed box most of all
    const busy = new Map(), use = (id, s, role) => { const k = `${id}|${s}`; busy.set(k, [...(busy.get(k) ?? []), role]); };
    const cost = (id, s, role) => (busy.get(`${id}|${s}`) ?? []).reduce((sum, r) => sum + (r === role ? 40 : ["diamond", "circle", "operator"].includes(spec.nodesById.get(id).part) ? 900 : 200), 0);
    for (const c of spec.arrows) if (c.via) { use(c.fromBox, c.fromPort, "out"); use(c.toBox, c.toPort, "in"); }
    const turn = [...drawn.keys()].sort((p, q) => Number(isSlanted(lines.get(drawn[p])) || 0) - Number(isSlanted(lines.get(drawn[q])) || 0));
    turn.forEach(i => {
      const id = drawn[i];
      const l = lines.get(id), c = spec.arrows[i];
      if (!l || c.via || l.start.length < 2) return;
      if (isSlanted(l)) {
        const A = node(l.from), B = node(l.to), kin = new Set();
        for (const p of first.boxes.keys()) if ([l.from, l.to].some(e => p === e || e.startsWith(`${p}.`) || p.startsWith(`${e}.`)) || first.boxes.get(p).hidden) kin.add(p);
        const s = sidesFor(A.alloc, B.alloc, [...first.boxes.keys()].filter(p => !kin.has(p) && !(kids.has(p) && [...first.boxes.keys()].some(k => kin.has(k) && k.startsWith(`${p}.`)))).map(p => node(p).alloc), (end, s) => (end === "from" ? cost(c.fromBox, s, "out") : cost(c.toBox, s, "in")));
        c.fromPort = s.s; c.toPort = s.e;
        use(c.fromBox, s.s, "out"); use(c.toBox, s.e, "in");
        return;
      }
      c.fromPort = side(now.boxes.get(l.from).box, l.start);
      c.toPort = side(now.boxes.get(l.to).box, l.stop);
      use(c.fromBox, c.fromPort, "out"); use(c.toBox, c.toPort, "in");
    });
  };
  return out;
}
