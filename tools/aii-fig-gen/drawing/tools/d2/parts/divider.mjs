// divider: separator rule (thin accent pill) or a labelled divider pill holding one word.
// spec: { label?: words (or text/content), orientation?: horizontal|vertical (only when unlabelled), tone?: ... }
// Labelled divider is a capsule with its word centred. No text for a plain rule.
// ports: right, left, top, bottom (midpoints of bounding box).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
const labelOf = spec => String(spec.label ?? spec.dividerLabel ?? spec.text ?? spec.content ?? "");
const orientOf = spec => {
  const s = String(spec.orientation ?? spec.dir ?? spec.axis ?? "horizontal").toLowerCase();
  return s.startsWith("v") ? "vertical" : "horizontal";
};
const PL = 220, PT = 8;

export function size(spec, style, measure) {
  const px = style.body_px;
  const label = labelOf(spec);
  const b = style.border_px;
  if (label.trim()) {
    const padH = Math.round(style.padding * 0.8);
    const padV = Math.max(10, Math.round(px * 0.28));
    const tw = measure(label, px, 400).w;
    const w = Math.ceil(Math.max(120, tw + 2 * padH));
    const h = Math.ceil(Math.max(px, px * 1.35 + 2 * padV));
    const mid = h / 2;
    return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
  }
  const horizontal = orientOf(spec) === "horizontal";
  const w = horizontal ? PL : PT;
  const h = horizontal ? PT : PL;
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const b = style.border_px, px = style.body_px;
  const label = labelOf(spec);
  const x0 = b / 2, y0 = b / 2;
  let out = "";
  const sh = style.shadow;
  if (label.trim()) {
    const r = Math.min(style.radius, (h - b) / 2);
    if (sh && sh.enabled) {
      const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
      out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${r}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
    }
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${r}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
    out += `<text x="${w / 2}" y="${h / 2 + Math.round(px * 0.3)}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="400" fill="${c.text}">${esc(label)}</text>`;
  } else {
    const horizontal = orientOf(spec) === "horizontal";
    const hh = horizontal ? h : w, ww = horizontal ? w : h;
    const rr = Math.max(0, (hh - b) / 2);
    out += `<rect x="${x0}" y="${y0}" width="${ww - b}" height="${hh - b}" rx="${rr}" fill="${tone.stroke}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  }
  return `<g>${out}</g>`;
}
