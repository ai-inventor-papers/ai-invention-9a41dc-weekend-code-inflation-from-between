// chip: small pill with one label. spec: { text: label, tone?: blue|teal|amber|purple|red|neutral }
// ports: right, left, top, bottom (midpoints).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
const smallPx = style => style.small_px ?? Math.max(36, Math.round(style.label_px * 0.92));

export function size(spec, style, measure) {
  const px = smallPx(style);
  const text = String(spec.text ?? spec.label ?? "");
  const tw = text ? measure(text, px, 600).w : 0;
  const padV = Math.max(8, Math.round(px * 0.28));
  const padH = Math.round(px * 0.45);
  const w = Math.max(80, Math.ceil(tw + padH * 2));
  const h = Math.ceil(lineH(px) + padV * 2);
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const px = smallPx(style);
  const text = String(spec.text ?? spec.label ?? "");
  const b = style.border_px;
  const x0 = b / 2, y0 = b / 2;
  const rx = (h - b) / 2;
  let out = "";
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(0.5, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${rx}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${rx}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  if (text) {
    const cy = h / 2;
    out += `<text x="${w / 2}" y="${cy + Math.round(px * 0.3)}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="600" fill="${c.text}">${esc(text)}</text>`;
  }
  return `<g>${out}</g>`;
}
