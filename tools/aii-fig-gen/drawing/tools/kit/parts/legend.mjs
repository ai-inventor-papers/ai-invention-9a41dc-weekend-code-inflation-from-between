// legend: what colours and lines mean, in one line without a frame. spec: { entries: [{label, tone? (a filled box) or style?: solid|dashed|dotted (a line), colour?: "#rrggbb" of the line}], cols? (all in one line), frame?: true }
import { esc, midPorts, tone } from "./_words.mjs";
const plan = (spec, style, measure) => {
  const px = style.body_px, es = spec.entries.map(e => (typeof e === "string" ? { label: e, tone: "neutral" } : e)), cols = Math.max(1, Number(spec.cols ?? es.length));
  const pad = spec.frame ? 20 : 4, sw = 64, wide = new Array(cols).fill(0);
  es.forEach((e, i) => { wide[i % cols] = Math.max(wide[i % cols], sw + 16 + measure(e.label, px, 400).w); });
  const x = []; let at = pad; for (const w of wide) { x.push(at); at += w + 44; }
  const rows = Math.ceil(es.length / cols), lh = px * 1.5;
  return { es, cols, pad, sw, px, x, lh, w: at - 44 + pad, h: rows * lh + 2 * pad };
};
export function size(spec, style, measure) {
  const p = plan(spec, style, measure);
  spec._plan = p;
  return { w: p.w, h: p.h, ports: midPorts(p.w, p.h) };
}
export function draw(spec, style, w, h) {
  const p = spec._plan, dx = (w - p.w) / 2, dy = (h - p.h) / 2, c = style.colours;
  let out = spec.frame ? `<rect x="1" y="1" width="${w - 2}" height="${h - 2}" rx="${style.radius}" fill="${c.box}" stroke="${c.box_border}" stroke-width="2"/>` : `<rect width="${w}" height="${h}" fill="none"/>`;
  p.es.forEach((e, i) => {
    const x = dx + p.x[i % p.cols], y = dy + p.pad + (Math.floor(i / p.cols) + 0.5) * p.lh;
    const line = e.style ?? e.line;
    if (line) {
      const dash = line === "dashed" ? ' stroke-dasharray="14 10"' : line === "dotted" ? ' stroke-dasharray="3 9" stroke-linecap="round"' : "";
      out += `<path d="M${x},${y} h${p.sw}" fill="none" stroke="${e.colour ?? (e.tone ? tone(e, style).stroke : c.connector)}" stroke-width="${style.connector_px}"${dash}/>`;
    } else {
      const t = tone(e, style);
      out += `<rect x="${x + 8}" y="${y - 17}" width="${p.sw - 16}" height="34" rx="6" fill="${e.strong ? t.stroke : t.fill}" stroke="${t.stroke}" stroke-width="3"/>`;
    }
    out += `<text x="${x + p.sw + 16}" y="${y + p.px * 0.34}" font-size="${p.px}" fill="${c.text}">${esc(e.label)}</text>`;
  });
  return out;
}
