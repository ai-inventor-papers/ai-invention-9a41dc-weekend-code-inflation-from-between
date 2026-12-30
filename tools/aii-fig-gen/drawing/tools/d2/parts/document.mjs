// document: rounded card with a folded-corner document glyph on the left and title/body words on the right.
// spec: { title?: label, body?: label (wrapped 28), tone?: ... }
// The placeholder rule lines inside the glyph are shapes only, no text.
// ports: right, left, top, bottom (midpoints of bounding box).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const textH = (lines, px) => lines.length * lineH(px);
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
const DW = 62, DH = 84, GAP = 16;

export function size(spec, style, measure) {
  const pad = style.padding;
  const title = String(spec.title ?? "");
  const bodyLines = wrap(spec.body, 28);
  const mt = title ? measure(title, style.box_title_px, 600) : { w: 0 };
  const mb = bodyLines.length ? measure(bodyLines.join("\n"), style.body_px, 400) : { w: 0 };
  const inner = Math.max(mt.w, mb.w, 110);
  const w = Math.ceil(pad * 2 + DW + GAP + inner);
  const titleH = title ? lineH(style.box_title_px) * title.split("\n").length : 0;
  const gapTB = title && bodyLines.length ? Math.round(style.body_px * 0.45) : 0;
  const bodyH = bodyLines.length ? textH(bodyLines, style.body_px) : 0;
  const h = Math.max(Math.ceil(pad * 2 + DH), Math.ceil(pad * 2 + titleH + gapTB + bodyH));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, b = style.border_px, r = style.radius;
  const title = String(spec.title ?? "");
  const bodyLines = wrap(spec.body, 28);
  const dw = DW, dh = DH, fold = 14;
  const innerH = h - pad * 2;
  const gy = pad + Math.max(0, (innerH - dh) / 2);
  const gx = pad;
  let out = "";
  const x0 = b / 2, y0 = b / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${r}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${r}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  // folded-corner sheet glyph
  out += `<path d="M ${gx} ${gy} L ${gx + dw - fold} ${gy} L ${gx + dw} ${gy + fold} L ${gx + dw} ${gy + dh} L ${gx} ${gy + dh} Z" fill="${c.box}" stroke="${tone.stroke}" stroke-width="3" stroke-linejoin="round"/>`;
  out += `<path d="M ${gx + dw - fold} ${gy} L ${gx + dw - fold} ${gy + fold} L ${gx + dw} ${gy + fold}" fill="none" stroke="${tone.stroke}" stroke-width="2.2" opacity="0.75"/>`;
  // placeholder text lines inside the sheet
  const lines = [[gy + 31, 20, 38], [gy + 44, 20, 32], [gy + 57, 20, 24]];
  for (const [ly, xl, len] of lines) {
    out += `<line x1="${gx + xl}" y1="${ly}" x2="${gx + xl + len}" y2="${ly}" stroke="${c.muted}" stroke-width="2" opacity="0.55" stroke-linecap="round"/>`;
  }
  // text block, vertically centered
  const titleH = title ? lineH(style.box_title_px) * title.split("\n").length : 0;
  const gapTB = title && bodyLines.length ? Math.round(style.body_px * 0.45) : 0;
  const bodyH = bodyLines.length ? textH(bodyLines, style.body_px) : 0;
  const blockH = titleH + gapTB + bodyH;
  const top = pad + Math.max(0, (innerH - blockH) / 2);
  const tx = pad + dw + GAP;
  if (title) {
    out += `<text x="${tx}" y="${top + style.box_title_px}" font-family="${style.font}" font-size="${style.box_title_px}" font-weight="600" fill="${c.text}">${title.split("\n").map((l, i) => `<tspan x="${tx}" y="${top + style.box_title_px + i * lineH(style.box_title_px)}">${esc(l)}</tspan>`).join("")}</text>`;
  }
  if (bodyLines.length) {
    const bt = top + titleH + gapTB;
    const lh = lineH(style.body_px);
    const tsp = bodyLines.map((l, i) => `<tspan x="${tx}" y="${bt + style.body_px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${tx}" y="${bt + style.body_px}" font-family="${style.font}" font-size="${style.body_px}" font-weight="400" fill="${c.muted}">${tsp}</text>`;
  }
  return `<g>${out}</g>`;
}
