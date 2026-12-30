// matrix: rows x cols heat cells (values 0..1 as calm tone tints), marked rows, columns or cells.
// spec: { rows?, cols?, values?: 2D numbers or flat row-major array, markedRows?: [i], markedCols?: [j],
//         markedCells?: [[r,c] | {r,c} | row*cols+col], title?: label, tone?: ... }
// Marked rows/cols get a tinted fill + accent outline band; marked cells get a tinted fill + accent outline.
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
function dims(spec) {
  const vals = Array.isArray(spec.values) ? spec.values : null;
  let rows = Number(spec.rows ?? (vals && Array.isArray(vals[0]) ? vals.length : vals?.length ?? 0));
  let cols = Number(spec.cols ?? (vals && Array.isArray(vals[0]) ? vals[0].length : 0));
  if (!rows || !cols) {
    rows = Math.max(1, Math.min(12, Math.floor(rows || 4)));
    cols = Math.max(1, Math.min(12, Math.floor(cols || 4)));
  }
  rows = Math.max(1, Math.min(12, Math.floor(rows)));
  cols = Math.max(1, Math.min(12, Math.floor(cols)));
  return { rows, cols };
}
function valueAt(values, rows, cols, r, c) {
  if (!values) return ((r * 2 + c * 3) % 5) / 4;
  if (Array.isArray(values[0])) return Number(values[r]?.[c] ?? 0.5);
  return Number(values[r * cols + c] ?? 0.5);
}
function indexSet(v) {
  const s = new Set();
  if (Array.isArray(v)) {
    if (v.length && typeof v[0] === "boolean") v.forEach((b, i) => b && s.add(i));
    else v.forEach(x => { const n = Number(x); if (Number.isFinite(n)) s.add(n); });
  } else if (typeof v === "number") s.add(v);
  return s;
}
function cellPairs(v, cols) {
  const s = new Set();
  if (!Array.isArray(v)) return s;
  for (const it of v) {
    if (Array.isArray(it)) s.add(`${Number(it[0])},${Number(it[1])}`);
    else if (it && typeof it === "object") s.add(`${Number(it.r ?? it.row)},${Number(it.c ?? it.col)}`);
    else if (typeof it === "number") s.add(`${Math.floor(it / cols)},${it % cols}`);
  }
  return s;
}
const CELL = style => Math.round(style.body_px * 1.15);
const GAP = 4;

export function size(spec, style, measure) {
  const pad = style.padding;
  const { rows, cols } = dims(spec);
  const cell = CELL(style);
  const gridW = cols * cell + (cols - 1) * GAP;
  const gridH = rows * cell + (rows - 1) * GAP;
  const title = String(spec.title ?? "");
  const tw = title ? measure(title, style.box_title_px, 600).w : 0;
  const titleBlock = title ? lineH(style.box_title_px) + Math.round(style.body_px * 0.4) : 0;
  const w = Math.ceil(pad * 2 + Math.max(gridW, tw));
  const h = Math.ceil(pad * 2 + gridH + titleBlock);
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, b = style.border_px, r = style.radius;
  const { rows, cols } = dims(spec);
  const cell = CELL(style);
  const gridW = cols * cell + (cols - 1) * GAP;
  const gridH = rows * cell + (rows - 1) * GAP;
  const title = String(spec.title ?? "");
  const titleBlock = title ? lineH(style.box_title_px) + Math.round(style.body_px * 0.4) : 0;
  const gridTop = pad + titleBlock;
  const gridX = pad + Math.max(0, (w - pad * 2 - gridW) / 2);
  const values = Array.isArray(spec.values) ? spec.values : null;
  const markedRows = indexSet(spec.markedRows ?? spec.rowsMarked);
  const markedCols = indexSet(spec.markedCols ?? spec.colsMarked);
  const markedCells = cellPairs(spec.markedCells ?? spec.cellsMarked, cols);
  let out = "";
  const x0 = b / 2, y0 = b / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${r}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${r}" fill="${c.box}" stroke="${c.box_border}" stroke-width="${b}"/>`;
  if (title) {
    out += `<text x="${pad}" y="${pad + style.box_title_px}" font-family="${style.font}" font-size="${style.box_title_px}" font-weight="600" fill="${c.text}">${esc(title)}</text>`;
  }
  // cells: fills first
  for (let ri = 0; ri < rows; ri++) {
    for (let ci = 0; ci < cols; ci++) {
      const cx = gridX + ci * (cell + GAP);
      const cy = gridTop + ri * (cell + GAP);
      const key = `${ri},${ci}`;
      const rowMark = markedRows.has(ri), colMark = markedCols.has(ci), cellMark = markedCells.has(key);
      const isMark = rowMark || colMark || cellMark;
      let fill;
      if (isMark) fill = tone.fill;
      else {
        const v = Math.max(0, Math.min(1, valueAt(values, rows, cols, ri, ci)));
        const k = Math.round(v * 4) / 4;
        fill = mixHex(tone.fill, tone.stroke, k);
      }
      const sw = cellMark ? b : 2;
      const inset = sw / 2;
      out += `<rect x="${cx + inset}" y="${cy + inset}" width="${cell - sw}" height="${cell - sw}" rx="6" fill="${fill}" stroke="${cellMark ? tone.stroke : c.box_border}" stroke-width="${sw}"/>`;
    }
  }
  // row / column accent bands (outline, no fill) around the whole row or column
  for (const ri of markedRows) {
    if (ri < 0 || ri >= rows) continue;
    const cy = gridTop + ri * (cell + GAP);
    const x = gridX - 2, yy = cy - 2, width = gridW + 4, height = cell + 4;
    if (x < 0 || yy < 0 || x + width > w || yy + height > h) continue;
    out += `<rect x="${x}" y="${yy}" width="${width}" height="${height}" rx="8" fill="none" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  }
  for (const ci of markedCols) {
    if (ci < 0 || ci >= cols) continue;
    const cx = gridX + ci * (cell + GAP);
    const x = cx - 2, y = gridTop - 2, width = cell + 4, height = gridH + 4;
    if (x < 0 || y < 0 || x + width > w || y + height > h) continue;
    out += `<rect x="${x}" y="${y}" width="${width}" height="${height}" rx="8" fill="none" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  }
  return `<g>${out}</g>`;
}
