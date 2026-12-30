// operator: operation mark in a circle: plus and times as vector glyphs; concat / softmax as words.
// spec: { op?: plus|times|concat|softmax|+|<op word>, tone?: ... }
// Ports: right, left, top, bottom (midpoints of bounding box).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
const opOf = spec => {
  const raw = String(spec.op ?? spec.operator ?? spec.symbol ?? "plus");
  return raw;
};
function opKind(raw) {
  const s = raw.trim().toLowerCase();
  if (["plus", "add", "+", "⊕", "sum"].includes(s)) return "plus";
  if (["times", "mul", "multiply", "×", "*", "x", "⊗"].includes(s)) return "times";
  return "word";
}
function wordOf(raw) {
  const s = raw.trim();
  const k = s.toLowerCase();
  if (k === "concat" || k === "concatenate" || k === "||") return "concat";
  if (k === "softmax" || k === "norm" || k === "normalize") return "softmax";
  return s;
}

export function size(spec, style, measure) {
  const raw = opOf(spec);
  const kind = opKind(raw);
  let d;
  if (kind === "word") {
    const word = wordOf(raw);
    const px = style.body_px;
    const tw = measure(word, px, 600).w;
    d = Math.max(72, Math.ceil(tw + 2 * 14));
  } else {
    d = Math.max(64, Math.round(style.box_title_px * 1.5));
  }
  const mid = d / 2;
  return { w: d, h: d, ports: { right: [d, mid, 1, 0], left: [0, mid, -1, 0], top: [d / 2, 0, 0, -1], bottom: [d / 2, d, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const raw = opOf(spec);
  const kind = opKind(raw);
  const b = style.border_px;
  const x0 = b / 2, y0 = b / 2;
  const rx = (Math.min(w, h) - b) / 2;
  let out = "";
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(0.5, (Math.min(w, h) - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${rx}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${rx}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  const cx = w / 2, cy = h / 2;
  if (kind === "plus" || kind === "times") {
    const glyph = tone.stroke === c.box_border ? c.connector : tone.stroke;
    const sw = Math.max(style.border_px, 4);
    const L = Math.min(w, h) * 0.42;
    if (kind === "plus") {
      out += `<line x1="${cx - L / 2}" y1="${cy}" x2="${cx + L / 2}" y2="${cy}" stroke="${glyph}" stroke-width="${sw}" stroke-linecap="round"/>`;
      out += `<line x1="${cx}" y1="${cy - L / 2}" x2="${cx}" y2="${cy + L / 2}" stroke="${glyph}" stroke-width="${sw}" stroke-linecap="round"/>`;
    } else {
      const dd = L * 0.7071 / 2;
      out += `<line x1="${cx - dd}" y1="${cy - dd}" x2="${cx + dd}" y2="${cy + dd}" stroke="${glyph}" stroke-width="${sw}" stroke-linecap="round"/>`;
      out += `<line x1="${cx - dd}" y1="${cy + dd}" x2="${cx + dd}" y2="${cy - dd}" stroke="${glyph}" stroke-width="${sw}" stroke-linecap="round"/>`;
    }
  } else {
    const word = wordOf(raw);
    const px = style.body_px;
    out += `<text x="${cx}" y="${cy + Math.round(px * 0.3)}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="600" fill="${c.text}">${esc(word)}</text>`;
  }
  return `<g>${out}</g>`;
}
