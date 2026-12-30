// equation: KaTeX (0.19.1, MIT, from setup npm/katex-0.19.1/dist/katex.min.js) -> MathML -> drawn SVG tokens.
// TeX source is parsed by KaTeX; glyphs are STIX Two Math <text data-skip="1"> tokens, with vector
// fraction bars and radical signs. An optional caption is a regular label below the math.
// spec: { tex?: latex source (or formula/latex), caption?: label (or label), tone?: ... }
// ports: right, left, top, bottom (midpoints of bounding box).
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const H = process.env.AMG_LLM_TO_IMAGE_HOME || path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache"), "amg-llm-to-image");
const HB_FILE = path.join(H, "npm", "harfbuzzjs-1.6.4", "dist", "index.mjs");
const STIX_FILE = path.join(H, "fonts", "STIXTwoMath-Regular.otf");
const KATEX_FILE = path.join(H, "npm", "katex-0.19.1", "dist", "katex.min.js");
let katexMod = null;
try {
  katexMod = await import(pathToFileURL(KATEX_FILE).href);
} catch {
  katexMod = null;
}
let hbMod = null, stixFont = null, stixUpem = 0;
try {
  hbMod = await import(pathToFileURL(HB_FILE).href);
} catch {
  hbMod = null;
}
// the math face goes with the face of the figure
const FACES = { "STIX Two Math": "STIXTwoMath-Regular.otf", "Latin Modern Math": "latinmodern-math.otf" };
const loaded = new Map();
let FAMILY = "STIX Two Math";
function faceFor(style) {
  FAMILY = style.font === "Latin Modern Roman" ? "Latin Modern Math" : "STIX Two Math";
  if (!hbMod) return;
  if (!loaded.has(FAMILY)) {
    const face = new hbMod.Face(new hbMod.Blob(readFileSync(path.join(path.dirname(STIX_FILE), FACES[FAMILY]))));
    const font = new hbMod.Font(face);
    font.setScale(face.upem, face.upem);
    loaded.set(FAMILY, { font, upem: face.upem });
  }
  ({ font: stixFont, upem: stixUpem } = loaded.get(FAMILY));
}

const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
function wrap(text, maxChars = 28) {
  const s = String(text ?? "");
  if (!s.trim()) return [];
  const out = [];
  for (const para of s.split(/\n/)) {
    const words = para.trim().split(/\s+/).filter(Boolean);
    if (!words.length) continue;
    let cur = words[0];
    for (let i = 1; i < words.length; i++) {
      if (cur.length + 1 + words[i].length <= maxChars) cur += " " + words[i];
      else { out.push(cur); cur = words[i]; }
    }
    out.push(cur);
  }
  return out;
}
function estimateUnits(s) {
  const narrow = "ilI1.,:|'`!;[]()";
  const wide = "mwMW";
  let sum = 0;
  for (const ch of s) {
    if (ch === " ") sum += 0.28;
    else if (narrow.includes(ch)) sum += 0.30;
    else if (wide.includes(ch)) sum += 0.82;
    else if (ch >= "A" && ch <= "Z") sum += 0.68;
    else if (ch >= "0" && ch <= "9") sum += 0.52;
    else if (ch >= "\u0370" && ch <= "\u03FF") sum += 0.58; // Greek
    else if (ch >= "\u2200" && ch <= "\u22FF") sum += 0.82; // math operators
    else sum += 0.58;
  }
  return sum;
}
const advCache = new Map();
// glyph advance in em units from STIX Two Math via HarfBuzz; -1 when unavailable
function stixUnits(s) {
  const key = FAMILY + "|" + s;
  if (advCache.has(key)) return advCache.get(key);
  let u = estimateUnits(s);
  if (stixFont) {
    try {
      const buf = new hbMod.Buffer();
      buf.addText(s);
      buf.guessSegmentProperties();
      hbMod.shape(stixFont, buf);
      const infos = buf.getGlyphInfos();
      const pos = buf.getGlyphPositions();
      let units = 0, missing = false;
      for (let i = 0; i < pos.length; i++) {
        units += pos[i].xAdvance || 0;
        if (infos[i] && infos[i].codepoint === 0) missing = true;
      }
      if (!missing && pos.length) u = units / stixUpem;
    } catch { /* keep estimate */ }
  }
  advCache.set(key, u);
  return u;
}
const stixW = (s, fs) => stixUnits(s) * fs;

function decodeXml(s) {
  return String(s)
    .replace(/&#x([0-9a-fA-F]+);/g, (m, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&#(\d+);/g, (m, d) => String.fromCodePoint(parseInt(d, 10)))
    .replace(/&quot;/g, '"').replace(/&apos;/g, "'")
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
}
function parseMathML(raw) {
  const a = raw.search(/<math\b/i);
  const bEnd = raw.lastIndexOf("</math>");
  if (a < 0 || bEnd < a) return null;
  const src = raw.slice(a, bEnd + 7)
    .replace(/<annotation[\s\S]*?<\/annotation>/gi, "")
    .replace(/<!--[\s\S]*?-->/g, "");
  const root = { tag: "#root", attrs: "", children: [], text: "" };
  const stack = [root];
  const re = /<(\/?)([A-Za-z][A-Za-z0-9_:-]*)([^>]*?)(\/?)>|([^<]+)/g;
  let m;
  while ((m = re.exec(src))) {
    const current = stack[stack.length - 1];
    if (m[5] !== undefined) {
      current.text += decodeXml(m[5]);
      continue;
    }
    const closing = m[1] === "/";
    const tag = m[2];
    const attrs = m[3] ?? "";
    if (closing) {
      if (stack.length > 1) stack.pop();
    } else {
      const node = { tag, attrs: String(attrs || ""), children: [], text: "" };
      current.children.push(node);
      if (!m[4]) stack.push(node);
    }
  }
  return root;
}
function attrOf(attrs, name) {
  const m = String(attrs).match(new RegExp(`\\b${name}\\s*=\\s*"([^"]*)"`));
  return m ? decodeXml(m[1]) : null;
}
function parseLength(v, fs) {
  if (v == null) return null;
  const m = String(v).trim().match(/^(-?\d*\.?\d+)\s*(em|ex|px|pt)?$/i);
  if (!m) return null;
  const n = Number(m[1]), unit = (m[2] || "em").toLowerCase();
  if (unit === "ex") return n * fs * 0.5;
  if (unit === "px") return n;
  if (unit === "pt") return n * fs / 12;
  return n * fs;
}

const ZERO = { w: 0, up: 0, down: 0, elems: [] };
function rowBox(boxes) {
  let w = 0, up = 0, down = 0;
  for (const b of boxes) { w += b.w; if (b.up > up) up = b.up; if (b.down > down) down = b.down; }
  const elems = [];
  let x = 0;
  for (const b of boxes) {
    for (const e of b.elems) elems.push(e.type === "text" ? { ...e, x: e.x + x } : { type: "line", x1: e.x1 + x, y1: e.y1, x2: e.x2 + x, y2: e.y2, width: e.width });
    x += b.w;
  }
  return { w, up, down, elems };
}
function gapBox(w) { return { w, up: 0, down: 0, elems: [] }; }
function appendBox(box, x, y, elems) {
  for (const e of box.elems) {
    if (e.type === "text") elems.push({ ...e, x: e.x + x, y: e.y + y });
    else elems.push({ type: "line", x1: e.x1 + x, y1: e.y1 + y, x2: e.x2 + x, y2: e.y2 + y, width: e.width });
  }
}

const RELATIONS = "=<>≤≥≠≈≡≃≅∼∝→←↔⇒⇐⇔∈∉∋⊂⊃⊆⊇⊄⊅";
const BINARY = "+−-×÷*·±∓∤∧∨∩∪⊕⊗∘";
const COMMA = ",;:";
const BIGOP = "∑∏∮∫∬∭√∂∇";
const FENCES = "([]{|}⟨⟩‖";
function moMetrics(ch, fs) {
  const up = fs * 0.72, down = fs * 0.24;
  let upR = 0.72, downR = 0.24;
  if (ch && BIGOP.includes(ch[0])) { upR = 0.88; downR = 0.30; }
  else if (ch && FENCES.includes(ch[0])) { upR = 0.84; downR = 0.27; }
  return { up: fs * upR, down: fs * downR };
}
function moPads(ch, attrs, fs) {
  const hasL = parseLength(attrOf(attrs, "lspace"), fs);
  const hasR = parseLength(attrOf(attrs, "rspace"), fs);
  if (hasL !== null || hasR !== null) {
    return { left: Math.max(0, hasL ?? 0), right: Math.max(0, hasR ?? 0) };
  }
  const c0 = ch[0] || "";
  if (RELATIONS.includes(c0)) return { left: fs * 0.14, right: fs * 0.14 };
  if (BINARY.includes(c0)) return { left: fs * 0.10, right: fs * 0.10 };
  if (COMMA.includes(c0)) return { left: 0, right: fs * 0.09 };
  if (c0 === "/") return { left: fs * 0.03, right: fs * 0.03 };
  if (BIGOP.includes(c0)) return { left: fs * 0.04, right: fs * 0.04 };
  return { left: 0, right: 0 };
}
function textBox(str, fs, tag, attrs) {
  const raw = String(str ?? "");
  const s = tag === "mtext" ? raw : raw.trim();
  if (!s) return ZERO;
  const gw = stixW(s, fs);
  if (tag === "mo") {
    const pads = moPads(s, attrs, fs);
    const met = moMetrics(s, fs);
    return {
      w: pads.left + gw + pads.right, up: met.up, down: met.down,
      elems: [{ type: "text", x: pads.left, y: 0, str: s, fs }],
    };
  }
  let upR = 0.72, downR = 0.24;
  if (tag === "mi" || tag === "mn") { upR = 0.72; downR = 0.24; }
  if (tag === "mtext") { upR = 0.74; downR = 0.24; }
  return { w: gw, up: fs * upR, down: fs * downR, elems: [{ type: "text", x: 0, y: 0, str: s, fs }] };
}
function childrenRow(node, fs) {
  const boxes = [];
  for (const ch of node.children) {
    if (["annotation", "mprescripts", "none"].includes(ch.tag)) continue;
    const b = renderNode(ch, fs);
    if (b !== ZERO) boxes.push(b);
  }
  return boxes.length ? rowBox(boxes) : ZERO;
}
function renderSup(base, sup, fs) {
  if (!sup || sup === ZERO) return base;
  const shift = fs * 0.34;
  const w = base.w + sup.w + fs * 0.03;
  const elems = [];
  appendBox(base, 0, 0, elems);
  appendBox(sup, base.w + fs * 0.03, -shift, elems);
  return {
    w, up: Math.max(base.up, shift + sup.up),
    down: Math.max(base.down, sup.down - shift),
    elems,
  };
}
function renderSub(base, sub, fs) {
  if (!sub || sub === ZERO) return base;
  const shift = fs * 0.22;
  const w = base.w + sub.w + fs * 0.03;
  const elems = [];
  appendBox(base, 0, 0, elems);
  appendBox(sub, base.w + fs * 0.03, shift, elems);
  return {
    w, up: Math.max(base.up, sub.up - shift),
    down: Math.max(base.down, shift + sub.down),
    elems,
  };
}
function renderFrac(num, den, fs) {
  if (!num || !den) return ZERO;
  const sc = 0.86;
  const n = renderNode(num, fs * sc);
  const d = renderNode(den, fs * sc);
  const barT = Math.max(2.5, fs * 0.055);
  const gap = fs * 0.13;
  const padX = fs * 0.13;
  const w = Math.max(n.w, d.w) + 2 * padX;
  const nBase = -(barT / 2 + gap + n.down);
  const dBase = barT / 2 + gap + d.up;
  const up = barT / 2 + gap + n.down + n.up;
  const down = barT / 2 + gap + d.up + d.down;
  const elems = [];
  appendBox(n, (w - n.w) / 2, nBase, elems);
  appendBox(d, (w - d.w) / 2, dBase, elems);
  elems.push({ type: "line", x1: 0, y1: 0, x2: w, y2: 0, width: barT });
  return { w, up, down, elems };
}
function radicalLines(xStart, radW, childW, barY, fs, hookDown, elems) {
  const yHook = fs * hookDown;
  const apexY = -fs * 0.02;
  elems.push({ type: "line", x1: xStart, y1: yHook, x2: xStart + radW * 0.45, y2: apexY, width: Math.max(2.5, fs * 0.055) });
  elems.push({ type: "line", x1: xStart + radW * 0.45, y1: apexY, x2: xStart + radW, y2: barY, width: Math.max(2.5, fs * 0.055) });
  elems.push({ type: "line", x1: xStart + radW, y1: barY, x2: xStart + radW + fs * 0.06 + childW, y2: barY, width: Math.max(2.5, fs * 0.055) });
}
function renderSqrt(child, fs) {
  if (!child || child === ZERO) return ZERO;
  const c = renderNode(child, fs);
  const radW = fs * 0.62;
  const gap = fs * 0.10;
  const barT = Math.max(2.5, fs * 0.055);
  const barY = -(c.up + gap + barT / 2);
  const px = fs * 0.06;
  const elems = [];
  appendBox(c, radW + px, 0, elems);
  radicalLines(0, radW, c.w, barY, fs, 0.32, elems);
  const up = c.up + gap + barT;
  const down = Math.max(c.down, fs * 0.32);
  return { w: radW + px + c.w, up, down, elems };
}
function renderRoot(child, index, fs) {
  if (!child || child === ZERO) return ZERO;
  const c = renderNode(child, fs);
  const radW = fs * 0.62;
  const gap = fs * 0.10;
  const barT = Math.max(2.5, fs * 0.055);
  const barY = -(c.up + gap + barT / 2);
  const px = fs * 0.06;
  const elems = [];
  let shift = 0, idxBase = 0, idxTop = 0;
  if (index && index !== ZERO) {
    const i = renderNode(index, fs * 0.68);
    shift = Math.min(i.w * 0.55, fs * 0.45);
    idxBase = barY - barT / 2 - fs * 0.04 - i.down;
    idxTop = idxBase - i.up;
    appendBox(i, 0, idxBase, elems);
  }
  appendBox(c, shift + radW + px, 0, elems);
  radicalLines(shift, radW, c.w, barY, fs, 0.32, elems);
  const up = Math.max(c.up + gap + barT, -idxTop);
  const down = Math.max(c.down, fs * 0.32);
  return { w: shift + radW + px + c.w, up, down, elems };
}
function renderLimits(base, under, over, fs) {
  const elems = [];
  const bw = base.w;
  let w = bw, up = base.up, down = base.down;
  let uBase = 0, uBox = null, oBase = 0, oBox = null;
  const limitFs = fs * 0.68;
  const gap = fs * 0.07;
  if (under && under !== ZERO) {
    const u = renderNode(under, limitFs);
    if (u !== ZERO) {
      uBox = u;
      uBase = base.down + gap + u.up;
      down = Math.max(down, uBase + u.down);
      w = Math.max(w, u.w);
    }
  }
  if (over && over !== ZERO) {
    const o = renderNode(over, limitFs);
    if (o !== ZERO) {
      oBox = o;
      oBase = -(base.up + gap + o.down);
      up = Math.max(up, -oBase + o.up);
      w = Math.max(w, o.w);
    }
  }
  appendBox(base, (w - bw) / 2, 0, elems);
  if (uBox) appendBox(uBox, (w - uBox.w) / 2, uBase, elems);
  if (oBox) appendBox(oBox, (w - oBox.w) / 2, oBase, elems);
  return { w, up, down, elems };
}
function renderTable(node, fs) {
  const rows = [];
  for (const tr of node.children) {
    if (tr.tag !== "mtr" && tr.tag !== "mlabeledtr") continue;
    const cells = [];
    for (const td of tr.children) {
      if (td.tag !== "mtd") continue;
      const box = childrenRow(td, fs);
      cells.push(box);
    }
    if (!cells.length) continue;
    const seq = [];
    for (let i = 0; i < cells.length; i++) {
      seq.push(cells[i]);
      if (i < cells.length - 1) seq.push(gapBox(fs * 0.55));
    }
    rows.push(rowBox(seq));
  }
  if (!rows.length) return ZERO;
  const gapV = fs * 0.35;
  let w = 0;
  for (const r of rows) w = Math.max(w, r.w);
  let baseline = 0;
  const elems = [];
  let up = 0, down = 0;
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i];
    if (i > 0) baseline += rows[i - 1].down + gapV + r.up;
    appendBox(r, (w - r.w) / 2, baseline, elems);
    up = Math.max(up, r.up - baseline);
    down = Math.max(down, baseline + r.down);
  }
  return { w, up, down, elems };
}
function renderNode(node, fs) {
  if (!node) return ZERO;
  const tag = node.tag;
  const kids = node.children.filter(c => !["annotation", "mprescripts", "none"].includes(c.tag));
  if (tag === "mrow" || tag === "semantics" || tag === "mstyle" || tag === "mpadded" || tag === "menclose" || tag === "mphantom") {
    const b = childrenRow({ children: kids }, fs);
    if (tag === "mphantom") return { w: b.w, up: b.up, down: b.down, elems: [] };
    return b;
  }
  if (tag === "mi" || tag === "mn" || tag === "mo" || tag === "mtext") {
    return textBox(node.text, fs, tag, node.attrs);
  }
  if (tag === "mspace") {
    const parseL = parseLength(attrOf(node.attrs, "width"), fs);
    return gapBox(parseL ?? fs * 0.2);
  }
  if (tag === "msup") {
    if (!kids.length) return ZERO;
    return renderSup(renderNode(kids[0], fs), kids[1] ? renderNode(kids[1], fs * 0.72) : null, fs);
  }
  if (tag === "msub") {
    if (!kids.length) return ZERO;
    return renderSub(renderNode(kids[0], fs), kids[1] ? renderNode(kids[1], fs * 0.72) : null, fs);
  }
  if (tag === "msubsup") {
    if (!kids.length) return ZERO;
    const base = renderNode(kids[0], fs);
    const withSub = kids[1] ? renderSub(base, renderNode(kids[1], fs * 0.72), fs) : base;
    return kids[2] ? renderSup(withSub, renderNode(kids[2], fs * 0.72), fs) : withSub;
  }
  if (tag === "mfrac") {
    if (kids.length < 2) return ZERO;
    return renderFrac(kids[0], kids[1], fs);
  }
  if (tag === "msqrt") {
    const child = kids.length ? (kids.length === 1 ? kids[0] : { tag: "mrow", children: kids, attrs: "", text: "" }) : null;
    return renderSqrt(child, fs);
  }
  if (tag === "mroot") {
    if (kids.length < 2) return ZERO;
    return renderRoot(kids[0], kids[1], fs);
  }
  if (tag === "munder") {
    if (!kids.length) return ZERO;
    return renderLimits(renderNode(kids[0], fs), (kids[1] ?? null), null, fs);
  }
  if (tag === "mover") {
    if (!kids.length) return ZERO;
    return renderLimits(renderNode(kids[0], fs), null, (kids[1] ?? null), fs);
  }
  if (tag === "munderover") {
    if (!kids.length) return ZERO;
    return renderLimits(renderNode(kids[0], fs), (kids[1] ?? null), (kids[2] ?? null), fs);
  }
  if (tag === "mtable" || tag === "mtablegroup") {
    return renderTable(node, fs);
  }
  if (tag === "mfenced") {
    const open = attrOf(node.attrs, "open");
    const close = attrOf(node.attrs, "close");
    const sep = attrOf(node.attrs, "separators");
    const seq = [];
    if (open) seq.push(textBox(open, fs, "mo", 'lspace="0em" rspace="0em"'));
    const kids2 = node.children.filter(c => !["annotation", "mprescripts", "none"].includes(c.tag));
    for (let i = 0; i < kids2.length; i++) {
      seq.push(renderNode(kids2[i], fs));
      if (i < kids2.length - 1 && sep) seq.push(textBox(sep, fs, "mo", ""));
    }
    if (close) seq.push(textBox(close, fs, "mo", 'lspace="0em" rspace="0em"'));
    return seq.length ? rowBox(seq) : ZERO;
  }
  if (tag === "mglyph") {
    return textBox(attrOf(node.attrs, "alt") ?? node.text, fs, "mtext", node.attrs);
  }
  if (tag === "merror") {
    return textBox(node.text, fs, "mtext", node.attrs);
  }
  if (tag === "math") {
    const b = childrenRow(node, fs);
    return b;
  }
  return childrenRow(node, fs);
}

function renderTex(tex, fs) {
  const source = String(tex ?? "");
  let raw = "";
  try {
    const katex = katexMod?.default ?? katexMod;
    raw = katex.renderToString(source, { output: "mathml", displayMode: true, throwOnError: false, strict: "ignore" });
  } catch { raw = ""; }
  let box = ZERO;
  if (raw) {
    const root = parseMathML(raw);
    if (root && root.children.length) box = renderNode(root.children[0], fs);
  }
  if (!box || (box.w === 0 && box.elems.length === 0 && !source.trim())) {
    // fallback: draw the TeX source as one STIX text token (valid source still shows something)
    const s = source.trim();
    if (s) {
      const gw = stixW(s, fs);
      box = { w: gw, up: fs * 0.72, down: fs * 0.24, elems: [{ type: "text", x: 0, y: 0, str: s, fs }] };
    } else box = ZERO;
  }
  return box;
}

const texOf = spec => String(spec.tex ?? spec.formula ?? spec.latex ?? spec.math ?? spec.source ?? "");
const captionOf = spec => wrap(spec.caption ?? spec.label ?? spec.labelText ?? "", 28);
const mathPxOf = style => Math.max(34, Math.round(style.body_px * 1.28));

export function size(spec, style, measure) {
  faceFor(style);
  const pad = style.padding;
  const px = style.body_px, lh = lineH(px);
  const fs = mathPxOf(style);
  const box = renderTex(texOf(spec), fs);
  const cap = captionOf(spec);
  const capH = cap.length * lh;
  const capW = cap.length ? measure(cap.join("\n"), px, 400).w : 0;
  const gap = cap.length ? Math.round(px * 0.35) : 0;
  const inner = Math.max(box.w, capW, 140);
  const w = Math.ceil(pad * 2 + inner);
  const h = Math.max(80, Math.ceil(pad * 2 + box.up + box.down + (cap.length ? gap + capH : 0)));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  faceFor(style);
  const c = style.colours;
  const tone = toneCols(spec, style, "neutral");
  const pad = style.padding, px = style.body_px, lh = lineH(px), b = style.border_px, r = style.radius;
  const fs = mathPxOf(style);
  const box = renderTex(texOf(spec), fs);
  const cap = captionOf(spec);
  const capH = cap.length * lh;
  const gap = cap.length ? Math.round(px * 0.35) : 0;
  const mathStroke = tone.stroke === c.box_border ? c.text : tone.stroke;
  const x0 = b / 2, y0 = b / 2;
  let out = "";
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${r}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${r}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  const innerW = w - pad * 2;
  const bx = pad + Math.max(0, (innerW - box.w) / 2);
  const by = pad + box.up;
  for (const e of box.elems) {
    if (e.type === "text") {
      out += `<text x="${(bx + e.x).toFixed(2)}" y="${(by + e.y).toFixed(2)}" font-family="${FAMILY}" font-size="${e.fs}" font-weight="400" fill="${c.text}" data-skip="1">${esc(e.str)}</text>`;
    } else {
      out += `<line x1="${(bx + e.x1).toFixed(2)}" y1="${(by + e.y1).toFixed(2)}" x2="${(bx + e.x2).toFixed(2)}" y2="${(by + e.y2).toFixed(2)}" stroke="${mathStroke}" stroke-width="${e.width.toFixed(2)}" stroke-linecap="round"/>`;
    }
  }
  if (cap.length) {
    const top = pad + box.up + box.down + gap;
    const cx = w / 2;
    const tsp = cap.map((l, i) => `<tspan x="${cx}" y="${top + px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${cx}" y="${top + px}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="400" fill="${c.muted}">${tsp}</text>`;
  }
  return `<g>${out}</g>`;
}
