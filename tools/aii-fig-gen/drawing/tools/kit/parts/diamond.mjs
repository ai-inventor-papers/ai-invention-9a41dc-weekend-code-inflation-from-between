// diamond: a decision. spec: { title? or body?: its words (short; "\\n" breaks), tone?, wrap? (14) }
import { block, words, midPorts, tone } from "./_words.mjs";
const kept = new WeakMap();
export function size(spec, style, measure) {
  const b = block({ wrap: 14, ...spec }, style, measure);
  kept.set(spec, b);
  const w = Math.ceil(b.w * 1.72 + 24), h = Math.ceil(b.h * 2.4 + 16);
  return { w, h, ports: midPorts(w, h) };
}
export function draw(spec, style, w, h) {
  const b = kept.get(spec), t = tone(spec, style, "amber"), l = style.border_px;
  return `<path d="M${l},${h / 2} L${w / 2},${l} L${w - l},${h / 2} L${w / 2},${h - l} Z" fill="${t.fill}" stroke="${t.stroke}" stroke-width="${l}" stroke-linejoin="round"/>`
    + words(b, style, { ...spec, align: "center" }, w / 2, 0, (h - b.h) / 2, style.colours.text, style.colours.text);
}
