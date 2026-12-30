// code_block: rounded card with optional title and code lines (one label, lines as tspans).
// spec: { code?: string with \n, lines?: string[], title?: label, tone?: ... }
// Code lines keep their leading spaces (xml:space="preserve"); font is style.font (one family rule).
// ports: right, left, top, bottom (midpoints of bounding box).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
function codeLines(spec) {
  if (Array.isArray(spec.lines)) return spec.lines.map(String);
  const s = String(spec.code ?? "");
  if (s.endsWith("\n")) s = s.slice(0, -1);
  return s.split("\n");
}
const codePx = style => Math.max(36, Math.round(style.body_px * 0.92));

export function size(spec, style, measure) {
  const pad = style.padding;
  const title = String(spec.title ?? "");
  const lines = codeLines(spec);
  const hasCode = lines.length > 0 && lines.some(l => l !== "");
  const px = codePx(style);
  const mt = title ? measure(title, style.box_title_px, 600) : { w: 0 };
  const mc = hasCode ? measure(lines.join("\n"), px, 400) : { w: 0 };
  const inner = Math.max(mt.w, mc.w, 160);
  const w = Math.ceil(pad * 2 + inner);
  const titleH = title ? lineH(style.box_title_px) : 0;
  const gap = title && hasCode ? Math.round(style.body_px * 0.4) : 0;
  const codeH = hasCode ? lines.length * lineH(px) : 0;
  const h = Math.max(96, Math.ceil(pad * 2 + titleH + gap + codeH));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "neutral");
  const pad = style.padding, b = style.border_px, r = style.radius;
  const title = String(spec.title ?? "");
  const lines = codeLines(spec);
  const hasCode = lines.length > 0 && lines.some(l => l !== "");
  const px = codePx(style);
  const titleH = title ? lineH(style.box_title_px) : 0;
  const gap = title && hasCode ? Math.round(style.body_px * 0.4) : 0;
  let out = "";
  const x0 = b / 2, y0 = b / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${r}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${r}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  if (title) {
    out += `<text x="${pad}" y="${pad + style.box_title_px}" font-family="${style.font}" font-size="${style.box_title_px}" font-weight="600" fill="${c.text}">${esc(title)}</text>`;
  }
  if (hasCode) {
    const top = pad + titleH + gap;
    const lh = lineH(px);
    const tsp = lines.map((l, i) => `<tspan x="${pad}" y="${top + px + i * lh}" xml:space="preserve">${esc(l)}</tspan>`).join("");
    out += `<text x="${pad}" y="${top + px}" xml:space="preserve" font-family="${style.font}" font-size="${px}" font-weight="400" fill="${c.text}">${tsp}</text>`;
  }
  return `<g>${out}</g>`;
}
