// brace: curly grouping brace on one side (over, under, left, right) with its word(s) beside the tip.
// spec: { side?: over|under|left|right (default over), label?: words (or words?:), tone?: ... }
// No rotated text: vertical braces put their label horizontally beside the tip.
// ports: right, left, top, bottom (midpoints of bounding box). No outer card fill.
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const strokeCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return c.connector;
  return c[t].stroke;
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
function aw(lines, px) {
  const narrow = "ilI1.,:|'`!;[]()";
  const wide = "mwMW";
  let best = 0;
  for (const s of lines) {
    let sum = 0;
    for (const ch of s) {
      if (ch === " ") sum += 0.32;
      else if (narrow.includes(ch)) sum += 0.30;
      else if (wide.includes(ch)) sum += 0.88;
      else if (ch >= "A" && ch <= "Z") sum += 0.66;
      else if (ch >= "0" && ch <= "9") sum += 0.58;
      else sum += 0.55;
    }
    best = Math.max(best, sum);
  }
  return Math.ceil(best * px);
}
const sideOf = spec => {
  const s = String(spec.side ?? "over").toLowerCase();
  return ["over", "under", "left", "right"].includes(s) ? s : "over";
};
const labelOf = spec => String(spec.label ?? spec.words ?? spec.text ?? "");
const BRACE_H = 32, DEPTH = 22, LIM = 18, GAP = 10;
const marginV = 20;

export function size(spec, style, measure) {
  const pad = style.padding, px = style.body_px, lh = lineH(px);
  const side = sideOf(spec);
  const lines = wrap(labelOf(spec), 28);
  if (side === "over" || side === "under") {
    const labelW = lines.length ? measure(lines.join("\n"), px, 400).w : 0;
    const w = Math.ceil(Math.max(260, labelW + 2 * pad));
    const labelBlock = lines.length * lh;
    const h = side === "over" ? LIM + labelBlock + (lines.length ? GAP : 0) + BRACE_H + LIM
      : LIM + BRACE_H + (lines.length ? GAP : 0) + labelBlock + LIM;
    const mid = h / 2;
    return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
  }
  const labelW = lines.length ? aw(lines, px) : 0;
  const h = Math.max(240, Math.ceil(pad * 2 + lines.length * lh));
  const w = Math.ceil(2 * pad + labelW + GAP + DEPTH);
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const pad = style.padding, px = style.body_px, lh = lineH(px);
  const side = sideOf(spec);
  const lines = wrap(labelOf(spec), 28);
  const stroke = strokeCols(spec, style, "blue");
  const sw = Math.max(style.border_px, 4);
  const font = style.font;
  let out = "";
  if (side === "over" || side === "under") {
    const labelBlock = lines.length * lh;
    let labelTop, yTip, yBase;
    if (side === "over") {
      labelTop = LIM;
      yTip = LIM + labelBlock + (lines.length ? GAP : 0);
      yBase = yTip + BRACE_H;
    } else {
      yBase = LIM;
      yTip = yBase + BRACE_H;
      labelTop = yTip + (lines.length ? GAP : 0);
    }
    const xL = LIM, xR = w - LIM, xC = w / 2;
    const span = xR - xL;
    const d = `M ${xL} ${yBase} C ${xL + span * 0.22} ${yBase} ${xC - span * 0.14} ${yTip} ${xC} ${yTip} C ${xC + span * 0.14} ${yTip} ${xR - span * 0.22} ${yBase} ${xR} ${yBase}`;
    out += `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"/>`;
    if (lines.length) {
      const tsp = lines.map((l, i) => `<tspan x="${xC}" y="${labelTop + px + i * lh}">${esc(l)}</tspan>`).join("");
      out += `<text x="${xC}" y="${labelTop + px}" text-anchor="middle" font-family="${font}" font-size="${px}" font-weight="400" fill="${c.text}">${tsp}</text>`;
    }
  } else {
    const yTop = marginV, yBottom = h - marginV, yMid = h / 2;
    const labelW = lines.length ? aw(lines, px) : 0;
    let baseX, tipX, labelX;
    if (side === "left") {
      labelX = pad;
      tipX = pad + labelW + (lines.length ? GAP : 0);
      baseX = tipX + DEPTH;
    } else {
      baseX = pad;
      tipX = baseX + DEPTH;
      labelX = tipX + (lines.length ? GAP : 0);
    }
    const spanY = yBottom - yTop;
    const d = `M ${baseX} ${yTop} C ${baseX} ${yTop + spanY * 0.18} ${tipX} ${yMid - spanY * 0.08} ${tipX} ${yMid} C ${tipX} ${yMid + spanY * 0.08} ${baseX} ${yBottom - spanY * 0.18} ${baseX} ${yBottom}`;
    out += `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"/>`;
    if (lines.length) {
      const labelTop = (h - lines.length * lh) / 2;
      const tsp = lines.map((l, i) => `<tspan x="${labelX}" y="${labelTop + px + i * lh}">${esc(l)}</tspan>`).join("");
      out += `<text x="${labelX}" y="${labelTop + px}" font-family="${font}" font-size="${px}" font-weight="400" fill="${c.text}">${tsp}</text>`;
    }
  }
  return `<g>${out}</g>`;
}
