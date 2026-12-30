// note: smaller rounded annotation box with a semibold title and a muted (toned amber by default) body.
// spec: { title?: label, body?: label (or text/content), tone?: ... }
// ports: right, left, top, bottom (midpoints of bounding box).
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
const NPAD = 22;

export function size(spec, style, measure) {
  const px = style.body_px, lh = lineH(px);
  const title = String(spec.title ?? "");
  const body = String(spec.body ?? spec.text ?? spec.content ?? "");
  const tLines = wrap(title, 24), bLines = wrap(body, 28);
  const tw = tLines.length ? measure(tLines.join("\n"), px, 600).w : 0;
  const bw = bLines.length ? measure(bLines.join("\n"), px, 400).w : 0;
  const inner = Math.max(tw, bw, 140);
  const w = Math.ceil(NPAD * 2 + inner);
  const th = tLines.length * lh, bh = bLines.length * lh;
  const gap = tLines.length && bLines.length ? Math.round(px * 0.35) : 0;
  const h = Math.max(64, Math.ceil(NPAD * 2 + th + gap + bh));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "amber");
  const px = style.body_px, lh = lineH(px), r = style.radius;
  const thin = Math.max(2, Math.round(style.border_px * 0.75));
  const title = String(spec.title ?? "");
  const body = String(spec.body ?? spec.text ?? spec.content ?? "");
  const tLines = wrap(title, 24), bLines = wrap(body, 28);
  const th = tLines.length * lh, bh = bLines.length * lh;
  const gap = tLines.length && bLines.length ? Math.round(px * 0.35) : 0;
  const x0 = thin / 2, y0 = thin / 2;
  let out = "";
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - thin) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - thin}" height="${h - thin - dy}" rx="${r}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - thin}" height="${h - thin}" rx="${r}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${thin}"/>`;
  let yTop = NPAD;
  if (tLines.length) {
    const tsp = tLines.map((l, i) => `<tspan x="${NPAD}" y="${yTop + px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${NPAD}" y="${yTop + px}" font-family="${style.font}" font-size="${px}" font-weight="600" fill="${c.text}">${tsp}</text>`;
    yTop += th + gap;
  }
  if (bLines.length) {
    const tsp = bLines.map((l, i) => `<tspan x="${NPAD}" y="${yTop + px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${NPAD}" y="${yTop + px}" font-family="${style.font}" font-size="${px}" font-weight="400" fill="${c.muted}">${tsp}</text>`;
  }
  return `<g>${out}</g>`;
}
