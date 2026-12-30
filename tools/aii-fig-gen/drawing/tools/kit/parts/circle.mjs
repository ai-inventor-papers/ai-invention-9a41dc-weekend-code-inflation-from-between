// circle: a round node or a joining sign. spec: { title? or body?: a word, a letter or a sign such as + or \u00d7; tone?, strong?, d? (diameter) }; without words a dot of 22 where arrows meet
import { block, words, midPorts, tone } from "./_words.mjs";
const kept = new WeakMap();
export function size(spec, style, measure) {
  const b = block(spec, style, measure);
  kept.set(spec, b);
  const d = Number(spec.d ?? (b.w ? Math.ceil(Math.max(Math.hypot(b.w, b.h * 0.8) + 26, 70)) : 22));
  return { w: d, h: d, ports: midPorts(d, d) };
}
export function draw(spec, style, w, h) {
  const b = kept.get(spec), t = tone(spec, style), l = style.border_px, d = Math.min(w, h), strong = spec.strong || !b.w;
  const line = t.stroke === style.colours.box_border ? style.colours.connector : t.stroke;
  return `<circle cx="${w / 2}" cy="${h / 2}" r="${(d - l) / 2}" fill="${strong ? line : t.fill}" stroke="${line}" stroke-width="${l}"/>`
    + (b.w ? words(b, style, { ...spec, align: "center" }, w / 2, 0, (h - b.h) / 2, strong ? "#FFFFFF" : style.colours.text, strong ? "#FFFFFF" : style.colours.text) : "");
}
