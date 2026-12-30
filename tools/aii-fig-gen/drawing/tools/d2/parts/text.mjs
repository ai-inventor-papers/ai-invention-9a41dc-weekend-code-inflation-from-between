// text: words without a box. spec: { title? (semibold), body?, align?: "left", wrap?, tone? (colour of the title), title_px?, body_px? }
import { block, words, midPorts, tone } from "./_words.mjs";
const kept = new WeakMap();
export function size(spec, style, measure) {
  const b = block(spec, style, measure);
  kept.set(spec, b);
  const w = Math.ceil(b.w + 8), h = Math.ceil(b.h + 4);
  return { w, h, ports: midPorts(w, h) };
}
export function draw(spec, style, w, h) {
  const b = kept.get(spec), c = style.colours;
  const x0 = spec.align === "left" ? 4 : (w - b.w) / 2;
  const ink = spec.tone && spec.tone !== "neutral" ? tone(spec, style).stroke : c.text;
  return words(b, style, spec, x0 + b.w / 2, x0, (h - b.h) / 2, ink, b.title.length ? c.muted : ink);
}
