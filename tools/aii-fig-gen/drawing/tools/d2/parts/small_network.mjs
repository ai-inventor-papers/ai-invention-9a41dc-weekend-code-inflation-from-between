// small_network: layers of nodes joined by thin links between adjacent layers.
// spec: { layers: [node counts] e.g. [3,4,2] (1..8 layers, 1..8 nodes each), tone?: ... }
// Shapes only, no letters or numbers. ports: right, left, top, bottom (midpoints of bounding box).
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
const R = 16, D = 32, LGAP = 56, NGAP = 48; // D = node diameter, LGAP column gap, NGAP row pitch

export function size(spec, style) {
  const pad = style.padding;
  const raw = Array.isArray(spec.layers) ? spec.layers : [3, 4, 2];
  const layers = raw.map(x => Math.max(1, Math.min(8, Math.floor(Number(typeof x === "object" ? x.nodes ?? x.n ?? 1 : x) || 1))));
  const L = Math.max(1, Math.min(8, layers.length));
  const maxNodes = Math.max(...layers);
  const w = Math.ceil(pad * 2 + (L - 1) * (D + LGAP) + D);
  const h = Math.ceil(pad * 2 + (maxNodes - 1) * NGAP + D);
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, b = style.border_px;
  const raw = Array.isArray(spec.layers) ? spec.layers : [3, 4, 2];
  const layers = raw.map(x => Math.max(1, Math.min(8, Math.floor(Number(typeof x === "object" ? x.nodes ?? x.n ?? 1 : x) || 1))));
  const L = Math.max(1, Math.min(8, layers.length));
  const maxNodes = Math.max(...layers);
  let out = "";
  const x0 = b / 2, y0 = b / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${style.radius}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${style.radius}" fill="${c.box}" stroke="${c.box_border}" stroke-width="${b}"/>`;
  const layerX = i => pad + R + i * (D + LGAP);
  const nodeY = (j, m) => h / 2 + (j - (m - 1) / 2) * NGAP;
  // links between adjacent layers (draw behind nodes)
  for (let i = 0; i + 1 < L; i++) {
    const m1 = layers[i], m2 = layers[i + 1];
    for (let j = 0; j < m1; j++) {
      const ax = layerX(i), ay = nodeY(j, m1);
      for (let k = 0; k < m2; k++) {
        const bx = layerX(i + 1), by = nodeY(k, m2);
        out += `<line x1="${ax}" y1="${ay}" x2="${bx}" y2="${by}" stroke="${c.connector}" stroke-width="2" opacity="0.55" stroke-linecap="round"/>`;
      }
    }
  }
  // nodes
  const sw = Math.max(2.5, Math.round(b * 0.75));
  const rNode = R - sw / 2;
  for (let i = 0; i < L; i++) {
    const m = layers[i];
    for (let j = 0; j < m; j++) {
      const cx = layerX(i), cy = nodeY(j, m);
      out += `<circle cx="${cx}" cy="${cy}" r="${rNode}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${sw}"/>`;
    }
  }
  return `<g>${out}</g>`;
}
