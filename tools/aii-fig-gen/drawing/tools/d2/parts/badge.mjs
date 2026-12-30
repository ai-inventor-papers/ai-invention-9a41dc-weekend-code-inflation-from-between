// badge: numbered step mark. spec: { n: number or string, label?: step words (optional), tone?: ... }
// Without label: a circle with the numeral (inner glyph, data-skip). With label: a pill with the
// numeral circle on the left and the step words on the right.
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
  const pxNum = smallPx(style);
  const labelLines = wrap(spec.label ?? spec.text ?? "", 28);
  const n = String(spec.n ?? spec.number ?? spec.step ?? "1");
  if (!labelLines.length) {
    const padV = Math.max(8, Math.round(pxNum * 0.28));
    const d = Math.ceil(lineH(pxNum) + padV * 2);
    const mid = d / 2;
    return { w: d, h: d, ports: { right: [d, mid, 1, 0], left: [0, mid, -1, 0], top: [d / 2, 0, 0, -1], bottom: [d / 2, d, 0, 1] } };
  }
  const pxL = style.body_px;
  const padH = Math.round(style.small_px ?? pxNum) * 0.45;
  const padV = 10;
  const circleD = 52;
  const gap = 10;
  const lh = lineH(pxL);
  const labelW = measure(labelLines.join("\n"), pxL, 400).w;
  const h = Math.max(circleD + 2 * padV, labelLines.length * lh + 2 * padV);
  const w = Math.ceil(padH * 2 + circleD + gap + labelW);
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pxNum = smallPx(style);
  const labelLines = wrap(spec.label ?? spec.text ?? "", 28);
  const n = String(spec.n ?? spec.number ?? spec.step ?? "1");
  const b = style.border_px;
  const x0 = b / 2, y0 = b / 2;
  const sh = style.shadow;
  let out = "";
  if (!labelLines.length) {
    const rx = (h - b) / 2;
    if (sh && sh.enabled) {
      const dy = Math.min(sh.dy ?? 6, Math.max(0.5, (h - b) * 0.12));
      out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${rx}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
    }
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${rx}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
    out += `<text data-skip="1" x="${w / 2}" y="${h / 2 + Math.round(pxNum * 0.3)}" text-anchor="middle" font-family="${style.font}" font-size="${pxNum}" font-weight="600" fill="${tone.stroke}">${esc(n)}</text>`;
    return `<g>${out}</g>`;
  }
  const pxL = style.body_px;
  const padH = Math.round(style.small_px ?? pxNum) * 0.45;
  const padV = 10;
  const circleD = 52;
  const gap = 10;
  const rxPill = Math.min(style.radius, (h - b) / 2);
  const rxCircle = (circleD - b) / 2;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(0.5, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${rxPill}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${rxPill}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  const circleY = (h - circleD) / 2;
  out += `<rect x="${padH}" y="${circleY}" width="${circleD}" height="${circleD}" rx="${rxCircle}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  const cx = padH + circleD / 2, cy2 = circleY + circleD / 2;
  out += `<text data-skip="1" x="${cx}" y="${cy2 + Math.round(pxNum * 0.3)}" text-anchor="middle" font-family="${style.font}" font-size="${pxNum}" font-weight="600" fill="${tone.stroke}">${esc(n)}</text>`;
  const lx = padH + circleD + gap;
  const lh = lineH(pxL);
  const top = (h - labelLines.length * lh) / 2;
  const tsp = labelLines.map((l, i) => `<tspan x="${lx}" y="${top + pxL + i * lh}">${esc(l)}</tspan>`).join("");
  out += `<text x="${lx}" y="${top + pxL}" font-family="${style.font}" font-size="${pxL}" font-weight="400" fill="${c.text}">${tsp}</text>`;
  return `<g>${out}</g>`;
}
