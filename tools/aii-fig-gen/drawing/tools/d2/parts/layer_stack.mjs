// layer_stack: n offset rounded layers with a repeat pill "× N" on the front card.
// spec: { n?: 1..8 (default 4), title?: label, body?: label (wrapped 28), offset?: px (6..24, default 12),
//         tone?: blue|teal|amber|purple|red|neutral }
// The "× N" pill is an inner annotation: <text data-skip="1">.
// ports: right, left, top, bottom (midpoints of the stack bounding box).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const textH = (lines, px) => lines.length * lineH(px);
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
function mixHex(a, b, t) {
  const p = h => h.replace("#", "");
  const A = p(a), B = p(b);
  const ch = i => Math.round(parseInt(A.slice(i, i + 2), 16) * (1 - t) + parseInt(B.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0");
  return "#" + ch(0) + ch(2) + ch(4);
}
const pillDims = (style, n) => {
  const px = smallPx(style);
  const lh = lineH(px);
  const pillH = lh + 2 * 8;
  const pillW = Math.round(px * (2.5 + Math.max(0, String(n).length - 1) * 0.55));
  return { px, pillW, pillH };
};

export function size(spec, style, measure) {
  const pad = style.padding;
  const n = Math.max(1, Math.min(8, Math.floor(Number(spec.n ?? spec.stack ?? 4))));
  const off = Math.max(6, Math.min(24, Number(spec.offset ?? 12)));
  const title = String(spec.title ?? "");
  const bodyLines = wrap(spec.body, 28);
  const mt = title ? measure(title, style.box_title_px, 600) : { w: 0 };
  const mb = bodyLines.length ? measure(bodyLines.join("\n"), style.body_px, 400) : { w: 0 };
  const { pillW, pillH } = pillDims(style, n);
  const pillGap = 10;
  const innerText = Math.max(mt.w, mb.w, 140);
  const baseW = Math.ceil(pad * 2 + innerText + pillW + pillGap);
  const titleH = title ? lineH(style.box_title_px) : 0;
  const gapTB = title && bodyLines.length ? Math.round(style.body_px * 0.45) : 0;
  const bodyH = bodyLines.length ? textH(bodyLines, style.body_px) : 0;
  const baseH = Math.max(Math.ceil(pad * 2 + titleH + gapTB + bodyH), pillH + 2 * Math.round(pad * 0.3));
  const w = baseW + (n - 1) * off;
  const h = baseH + (n - 1) * off;
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, b = style.border_px, r = style.radius;
  const n = Math.max(1, Math.min(8, Math.floor(Number(spec.n ?? spec.stack ?? 4))));
  const off = Math.max(6, Math.min(24, Number(spec.offset ?? 12)));
  const title = String(spec.title ?? "");
  const bodyLines = wrap(spec.body, 28);
  const { px, pillW, pillH } = pillDims(style, n);
  const baseW = w - (n - 1) * off;
  const baseH = h - (n - 1) * off;
  const backFill = mixHex(tone.fill, c.box, 0.42);
  let out = "";
  // back layers first, front layer last
  for (let i = n - 1; i >= 1; i--) {
    const x = off * i, y = (n - 1 - i) * off;
    out += `<rect x="${x + 1}" y="${y + 1}" width="${baseW - 2}" height="${baseH - 2}" rx="${Math.max(4, r - 3)}" fill="${backFill}" stroke="${tone.stroke}" stroke-opacity="0.45" stroke-width="2"/>`;
  }
  const fy = (n - 1 - 0) * off;
  const x0 = b / 2, y0 = fy + b / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (baseH - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${baseW - b}" height="${baseH - b - dy}" rx="${r}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${baseW - b}" height="${baseH - b}" rx="${r}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  const titleH = title ? lineH(style.box_title_px) : 0;
  const gapTB = title && bodyLines.length ? Math.round(style.body_px * 0.45) : 0;
  const top = fy + pad;
  if (title) {
    out += `<text x="${pad}" y="${top + style.box_title_px}" font-family="${style.font}" font-size="${style.box_title_px}" font-weight="600" fill="${c.text}">${esc(title)}</text>`;
  }
  if (bodyLines.length) {
    const bt = top + titleH + gapTB;
    const lh = lineH(style.body_px);
    const tsp = bodyLines.map((l, i) => `<tspan x="${pad}" y="${bt + style.body_px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${pad}" y="${bt + style.body_px}" font-family="${style.font}" font-size="${style.body_px}" font-weight="400" fill="${c.muted}">${tsp}</text>`;
  }
  if (!spec.repeat) return `<g>${out}</g>`;
  // repeat pill on the front card, top-right: only when asked ("repeat": true)
  const marginR = Math.round(pad * 0.3);
  const pillX = baseW - pillW - marginR;
  const pillY = fy + marginR;
  out += `<rect x="${pillX + b / 2}" y="${pillY + b / 2}" width="${pillW - b}" height="${pillH - b}" rx="${Math.min(style.radius, (pillH - b) / 2)}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  const pxText = pillX + pillW / 2;
  const pyText = pillY + pillH / 2 + Math.round(px * 0.3);
  out += `<text data-skip="1" x="${pxText}" y="${pyText}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="600" fill="${tone.stroke}">× ${esc(String(n))}</text>`;
  return `<g>${out}</g>`;
}
