// bubble: chat or prompt bubble, rounded body with a pointed tail at the bottom-left inside the bounds.
// spec: { text?: label (message, wrapped 28), title?: speaker label (optional, semibold), tone?: ... }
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

export function size(spec, style, measure) {
  const pad = style.padding, px = style.body_px;
  const title = String(spec.title ?? "");
  const textLines = wrap(spec.text ?? spec.body ?? spec.message, 28);
  const mt = title ? measure(title, px, 600) : { w: 0 };
  const mb = textLines.length ? measure(textLines.join("\n"), px, 400) : { w: 0 };
  const inner = Math.max(mt.w, mb.w, 180);
  const w = Math.ceil(pad * 2 + inner);
  const titleH = title ? lineH(px) : 0;
  const gap = title && textLines.length ? Math.round(px * 0.28) : 0;
  const bodyH = textLines.length ? textH(textLines, px) : 0;
  const h = Math.max(110, Math.ceil(pad * 2 + titleH + gap + bodyH));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, px = style.body_px, b = style.border_px, r = style.radius;
  const title = String(spec.title ?? "");
  const textLines = wrap(spec.text ?? spec.body ?? spec.message, 28);
  const titleH = title ? lineH(px) : 0;
  const gap = title && textLines.length ? Math.round(px * 0.28) : 0;
  const x0 = b / 2, y0 = b / 2, x1 = w - b / 2, y1 = h - b / 2;
  const rr = Math.min(r, (w - b) / 2, (h - b) / 2);
  let out = "";
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${rr}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  // rounded bubble with the bottom-left corner replaced by a tail pointing to the lower-left corner
  const d = `M ${x0 + rr} ${y0} L ${x1 - rr} ${y0} A ${rr} ${rr} 0 0 1 ${x1} ${y0 + rr} L ${x1} ${y1 - rr} A ${rr} ${rr} 0 0 1 ${x1 - rr} ${y1} L ${x0 + rr} ${y1} L ${x0} ${y1} L ${x0} ${y0 + rr} A ${rr} ${rr} 0 0 1 ${x0 + rr} ${y0} Z`;
  out += `<path d="${d}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}" stroke-linejoin="round"/>`;
  if (title) {
    out += `<text x="${pad}" y="${pad + px}" font-family="${style.font}" font-size="${px}" font-weight="600" fill="${c.muted}">${esc(title)}</text>`;
  }
  if (textLines.length) {
    const top = pad + titleH + gap;
    const lh = lineH(px);
    const tsp = textLines.map((l, i) => `<tspan x="${pad}" y="${top + px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${pad}" y="${top + px}" font-family="${style.font}" font-size="${px}" font-weight="400" fill="${c.text}">${tsp}</text>`;
  }
  return `<g>${out}</g>`;
}
