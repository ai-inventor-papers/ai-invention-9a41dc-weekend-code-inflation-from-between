// tensor_slab: isometric slab with three visible faces and three edge size labels.
// spec: { sizes: [width, height, depth] (short strings, default ["B","T","D"]), tone?: ... }
// Each size is a regular label (<text>) placed on its edge: width below the front face,
// height left of the front face, depth above the top face. No 3D shading or gradients.
// ports: right, left, top, bottom (midpoints of the bounding box).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
function mixHex(a, b, t) {
  const p = h => h.replace("#", "");
  const A = p(a), B = p(b);
  const ch = i => Math.round(parseInt(A.slice(i, i + 2), 16) * (1 - t) + parseInt(B.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0");
  return "#" + ch(0) + ch(2) + ch(4);
}
// generous width estimator for short labels, used identically in size and draw
function aw(s, px) {
  const narrow = "ilI1.,:|'`!;[]()";
  const wide = "mwMW";
  let sum = 0;
  for (const ch of String(s)) {
    if (ch === " ") sum += 0.32;
    else if (narrow.includes(ch)) sum += 0.30;
    else if (wide.includes(ch)) sum += 0.88;
    else if (ch >= "A" && ch <= "Z") sum += 0.66;
    else if (ch >= "0" && ch <= "9") sum += 0.58;
    else sum += 0.55;
  }
  return Math.ceil(Math.max(0, sum) * px);
}
const FRONT_W = 180, FRONT_H = 112, DX = 56, DY = 36, GAP = 10;

export function size(spec, style, measure) {
  const pad = style.padding;
  const px = style.body_px;
  const lh = lineH(px);
  const raw = Array.isArray(spec.sizes) ? spec.sizes.map(String) : [];
  const sizes = [raw[0] ?? "B", raw[1] ?? "T", raw[2] ?? "D"];
  const leftW = Math.max(74, aw(sizes[1], px) + 16);
  const slabX = pad + leftW;
  const w = Math.ceil(pad + leftW + FRONT_W + DX + pad);
  const h = Math.ceil(pad + lh + GAP + DY + FRONT_H + GAP + lh + pad);
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, b = style.border_px, px = style.body_px, lh = lineH(px);
  const raw = Array.isArray(spec.sizes) ? spec.sizes.map(String) : [];
  const sizes = [raw[0] ?? "B", raw[1] ?? "T", raw[2] ?? "D"];
  const leftW = Math.max(74, aw(sizes[1], px) + 16);
  const slabX = pad + leftW;
  const topY = pad + lh + GAP;
  const frontY = topY + DY;
  const frontBottom = frontY + FRONT_H;
  let out = "";
  const x0 = b / 2, y0 = b / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${style.radius}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${style.radius}" fill="${c.box}" stroke="${c.box_border}" stroke-width="${b}"/>`;
  const sideFill = mixHex(tone.fill, c.box, 0.40);
  const topFill = mixHex(tone.fill, c.box, 0.18);
  // right face
  const rx0 = slabX + FRONT_W, ry0 = frontY, ry1 = frontY + FRONT_H;
  const rPts = `${rx0},${ry0} ${rx0},${ry1} ${rx0 + DX},${ry1 - DY} ${rx0 + DX},${ry0 - DY}`;
  out += `<polygon points="${rPts}" fill="${sideFill}" stroke="${tone.stroke}" stroke-width="3" stroke-linejoin="round"/>`;
  // top face
  const tPts = `${slabX},${frontY} ${slabX + FRONT_W},${frontY} ${slabX + FRONT_W + DX},${frontY - DY} ${slabX + DX},${frontY - DY}`;
  out += `<polygon points="${tPts}" fill="${topFill}" stroke="${tone.stroke}" stroke-width="3" stroke-linejoin="round"/>`;
  // front face
  out += `<rect x="${slabX + 2}" y="${frontY + 2}" width="${FRONT_W - 4}" height="${FRONT_H - 4}" rx="10" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  // edge labels
  const font = style.font;
  const l0 = `${slabX + FRONT_W / 2}`, y0b = frontBottom + GAP + px;
  out += `<text x="${l0}" y="${y0b}" text-anchor="middle" font-family="${font}" font-size="${px}" font-weight="400" fill="${c.text}">${esc(sizes[0])}</text>`;
  const yLeft = frontY + FRONT_H / 2 + Math.round(px * 0.3);
  out += `<text x="${pad}" y="${yLeft}" font-family="${font}" font-size="${px}" font-weight="400" fill="${c.text}">${esc(sizes[1])}</text>`;
  const xDepth = slabX + FRONT_W / 2 + DX / 2;
  out += `<text x="${xDepth}" y="${pad + px}" text-anchor="middle" font-family="${font}" font-size="${px}" font-weight="400" fill="${c.text}">${esc(sizes[2])}</text>`;
  return `<g>${out}</g>`;
}
