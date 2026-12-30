// drawing: your own SVG file, placed for you. spec: { file: "drawings/window.svg" (in src/, with a viewBox in units of the figure: 1 unit = 1 px), title?: words above, body?: words below, scale? (1), frame?: true (a box round it), tone? }
import fs from "node:fs";
import path from "node:path";
import { block, words, midPorts, tone } from "./_words.mjs";
const kept = new WeakMap();
export function size(spec, style, measure) {
  if (typeof spec.file !== "string") throw new Error('needs "file": "drawings/name.svg" in src/');
  const p = path.resolve(spec._dir ?? ".", spec.file);
  if (!fs.existsSync(p)) throw new Error(`src/${spec.file} is not there`);
  const text = fs.readFileSync(p, "utf8").replace(/<\?xml[^>]*\?>|<!--[\s\S]*?-->|<!DOCTYPE[^>]*>/g, "").trim();
  const m = /<svg\b[^>]*viewBox\s*=\s*"([^"]+)"[^>]*>/.exec(text);
  const v = m?.[1].trim().split(/[\s,]+/).map(Number);
  if (!v || v.length !== 4 || !v.every(Number.isFinite)) throw new Error(`src/${spec.file} needs <svg viewBox="0 0 W H">`);
  const inner = text.slice(m.index + m[0].length, text.lastIndexOf("</svg>"));
  const s = Number(spec.scale ?? 1), top = block({ title: spec.title, wrap: spec.wrap }, style, measure), low = block({ body: spec.body, wrap: spec.wrap }, style, measure);
  const th = top.h ? top.h + 14 : 0, lh = low.h ? low.h + 14 : 0;
  const pad = spec.frame ? style.padding : 0;
  const w = Math.ceil(Math.max(v[2] * s, top.w, low.w) + 2 * pad), h = Math.ceil(v[3] * s + th + lh + 1.5 * pad);
  kept.set(spec, { v, inner, s, top, low, th, lh });
  return { w, h, ports: midPorts(w, h) };
}
export function draw(spec, style, w, h) {
  const { v, inner, s, top, low, th, lh } = kept.get(spec), c = style.colours;
  const ow = v[2] * s, oh = v[3] * s, x = (w - ow) / 2, y = th + (h - th - lh - oh) / 2;
  const own = { ...spec, align: "center" }, t = tone(spec, style), l = style.border_px;
  const box = spec.frame ? `<rect x="${l / 2}" y="${l / 2}" width="${w - l}" height="${h - l}" rx="${style.radius}" fill="${c.box}" stroke="${t.stroke}" stroke-width="${l}"/>` : "";
  return box + (top.h ? words(top, style, own, w / 2, 0, y - th, c.text, c.muted) : "") + `<g font-family="${style.font}" transform="translate(${x} ${y}) scale(${s}) translate(${-v[0]} ${-v[1]})">${inner}</g>`
    + (low.h ? words(low, style, own, w / 2, 0, y + oh + 14, c.text, c.text) : "");
}
