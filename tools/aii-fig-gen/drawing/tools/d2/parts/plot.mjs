// plot: chart stand-in, shape only (line, bar, distribution, heatmap); no ticks, numbers or axis text.
// spec: { kind?: line|bar|distribution|heatmap, values?: numbers or 2D, rows?, cols?, title?: label, tone?: ... }
// ports: right, left, top, bottom (midpoints of bounding box).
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
let PW = 180, PH = 112; // "width", "height" of the drawn field
const field = spec => { PW = Number(spec.width ?? 260); PH = Number(spec.height ?? 150); };
const kindOf = spec => {
  const k = String(spec.kind ?? spec.type ?? "line").toLowerCase().replace(/[_-]/g, "");
  if (k.startsWith("heat")) return "heatmap";
  if (k.startsWith("dist")) return "distribution";
  if (k.startsWith("bar")) return "bar";
  return "line";
};
const autoValues = kind => {
  if (kind === "line") return [0.25, 0.5, 0.42, 0.72, 0.58, 0.9];
  if (kind === "bar") return [0.45, 0.72, 0.9, 0.55, 0.3];
  if (kind === "distribution") return [0.08, 0.2, 0.42, 0.72, 1, 0.8, 0.48, 0.24, 0.08];
  return null;
};
function nums(spec, kind) {
  if (Array.isArray(spec.values) && spec.values.length) {
    const raw = spec.values;
    if (Array.isArray(raw[0])) {
      return { rows: raw.length, cols: raw[0].length, flat: raw.flat().map(Number) };
    }
    return { flat: raw.map(Number) };
  }
  if (kind === "heatmap") {
    const rows = Math.max(2, Math.min(8, Math.floor(spec.rows ?? 5)));
    const cols = Math.max(2, Math.min(8, Math.floor(spec.cols ?? 5)));
    const flat = [];
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) flat.push(((r * 3 + c * 2 + 1) % 7) / 6);
    return { rows, cols, flat };
  }
  return { flat: autoValues(kind) };
}
function normalize(flat) {
  const nums2 = flat.map(v => Number.isFinite(v) ? v : 0.5);
  const mn = Math.min(...nums2), mx = Math.max(...nums2);
  const in01 = mn >= 0 && mx <= 1;
  return nums2.map(v => in01 ? Math.max(0, Math.min(1, v)) : (mx > mn ? (v - mn) / (mx - mn) : 0.5));
}

export function size(spec, style, measure) {
  field(spec);
  const pad = style.padding;
  const title = String(spec.title ?? "");
  const tw = title ? measure(title, style.box_title_px, 600).w : 0;
  const titleBlock = title ? lineH(style.box_title_px) + Math.round(style.body_px * 0.4) : 0;
  const w = Math.ceil(pad * 2 + Math.max(PW, tw));
  const h = Math.ceil(pad * 2 + titleBlock + PH);
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  field(spec);
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, b = style.border_px, px = style.body_px;
  const title = String(spec.title ?? "");
  const titleBlock = title ? lineH(style.box_title_px) + Math.round(px * 0.4) : 0;
  const chartX = pad, chartY = pad + titleBlock, chartW = w - pad * 2, chartH = PH;
  const kind = kindOf(spec);
  const data = nums(spec, kind);
  const vals = normalize(data.flat);
  let out = "";
  const x0 = b / 2, y0 = b / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${style.radius}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${style.radius}" fill="${c.box}" stroke="${c.box_border}" stroke-width="${b}"/>`;
  if (title) {
    out += `<text x="${pad}" y="${pad + style.box_title_px}" font-family="${style.font}" font-size="${style.box_title_px}" font-weight="600" fill="${c.text}">${esc(title)}</text>`;
  }
  // chart area (quiet panel ground) + axes only
  out += `<rect x="${chartX + 1}" y="${chartY + 1}" width="${chartW - 2}" height="${chartH - 2}" rx="10" fill="${c.panel_ground}" stroke="${c.panel_border}" stroke-width="2"/>`;
  const axL = chartX + 12, axR = chartX + chartW - 12, axT = chartY + 14, axB = chartY + chartH - 14;
  out += `<line x1="${axL}" y1="${axT}" x2="${axL}" y2="${axB}" stroke="${c.connector}" stroke-width="2" opacity="0.55"/>`;
  out += `<line x1="${axL}" y1="${axB}" x2="${axR}" y2="${axB}" stroke="${c.connector}" stroke-width="2" opacity="0.55"/>`;
  const usableW = axR - axL, usableH = axB - axT;
  if (kind === "line") {
    const n = vals.length;
    const pts = vals.map((v, i) => {
      const x = n === 1 ? (axL + axR) / 2 : axL + (usableW * i) / (n - 1);
      const y = axB - usableH * v;
      return [x, y];
    });
    const area = `M ${pts[0][0]} ${axB} ` + pts.map(p => `L ${p[0]} ${p[1]}`).join(" ") + ` L ${pts[n - 1][0]} ${axB} Z`;
    out += `<path d="${area}" fill="${tone.fill}" opacity="0.45" stroke="none"/>`;
    out += `<polyline points="${pts.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ")}" fill="none" stroke="${tone.stroke}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>`;
    for (const [x, y] of pts) out += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.4" fill="${tone.stroke}" stroke="none"/>`;
  } else if (kind === "bar" || kind === "distribution") {
    const n = vals.length;
    const gap = Math.max(4, Math.min(10, Math.round(usableW / (n * 3))));
    const barW = Math.max(6, (usableW - gap * (n - 1)) / n);
    const isDist = kind === "distribution";
    for (let i = 0; i < n; i++) {
      const bh = Math.max(2, usableH * vals[i]);
      const bx = axL + i * (barW + gap);
      const by = axB - bh;
      const rx = isDist ? 6 : 4;
      out += `<rect x="${bx.toFixed(1)}" y="${by.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" rx="${rx}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="2.5" stroke-linejoin="round"/>`;
    }
  } else {
    // heatmap grid without numbers
    const rows = data.rows ?? 5, cols = data.cols ?? 5;
    const gap = 2;
    const cellW = (usableW - gap * (cols - 1)) / cols;
    const cellH = (usableH - gap * (rows - 1)) / rows;
    const cell = Math.min(cellW, cellH);
    const gridW = cell * cols + gap * (cols - 1);
    const gridH = cell * rows + gap * (rows - 1);
    const gx = axL + (usableW - gridW) / 2;
    const gy = axB - gridH;
    for (let r = 0; r < rows; r++) {
      for (let cc = 0; cc < cols; cc++) {
        const idx = r * cols + cc;
        const v = Math.max(0, Math.min(1, vals[idx] ?? 0.5));
        const k = Math.round(v * 4) / 4;
        const fill = mixHex(tone.fill, tone.stroke, k);
        out += `<rect x="${(gx + cc * (cell + gap)).toFixed(1)}" y="${(gy + r * (cell + gap)).toFixed(1)}" width="${cell.toFixed(1)}" height="${cell.toFixed(1)}" rx="2" fill="${fill}" stroke="${c.box_border}" stroke-width="1.5"/>`;
      }
    }
  }
  return `<g>${out}</g>`;
}
