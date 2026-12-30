// shared by the parts of the main session: colours of a tone, line breaking, a block of title and body
export const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
export const midPorts = (w, h) => ({ right: [w, h / 2, 1, 0], left: [0, h / 2, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] });
export function tone(spec, style, fallback = "neutral") {
  const c = style.colours, t = spec.tone ?? fallback;
  if (/^#[0-9a-fA-F]{6}$/.test(t)) return { fill: mix(t, "#ffffff", 0.86), stroke: t };
  return c[t]?.stroke ? c[t] : { fill: c.box, stroke: c.box_border };
}
export function mix(a, b, t) {
  const n = (h, i) => parseInt(h.slice(1 + 2 * i, 3 + 2 * i), 16);
  return "#" + [0, 1, 2].map(i => Math.round(n(a, i) * (1 - t) + n(b, i) * t).toString(16).padStart(2, "0")).join("");
}
export function broken(text, most) {
  const out = [];
  for (const line of String(text ?? "").split("\n")) {
    let cur = "";
    for (const w of line.split(/ +/)) {
      if (cur && (cur + " " + w).length > most) { out.push(cur); cur = w; } else cur = cur ? cur + " " + w : w;
    }
    out.push(cur);
  }
  return out.length === 1 && !out[0] ? [] : out;
}
const LH = 1.22;
export function block(spec, style, measure) {
  const most = Number(spec.wrap ?? 28);
  const title = broken(spec.title, most), body = broken(spec.body, most);
  const tp = Number(spec.title_px ?? style.box_title_px), bp = Number(spec.body_px ?? style.body_px);
  const w = Math.max(title.length ? measure(title.join("\n"), tp, 600).w : 0, body.length ? measure(body.join("\n"), bp, 400).w : 0);
  const gap = title.length && body.length ? bp * 0.3 : 0;
  return { title, body, tp, bp, gap, w, h: title.length * tp * LH + gap + body.length * bp * LH };
}
export function words(b, style, spec, cx, x0, top, ink, muted) {
  const left = spec.align === "left";
  const at = left ? x0 : cx, anchor = left ? "start" : "middle";
  let y = top, out = "";
  const put = (lines, px, weight, fill) => {
    const t = lines.map((l, i) => `<tspan x="${at}" y="${(y + (i + 0.5) * px * LH + px * 0.35).toFixed(1)}">${esc(l)}</tspan>`).join("");
    out += `<text x="${at}" y="${(y + 0.5 * px * LH + px * 0.35).toFixed(1)}" text-anchor="${anchor}" font-family="${style.font}" font-size="${px}" font-weight="${weight}" fill="${fill}">${t}</text>`;
    y += lines.length * px * LH;
  };
  if (b.title.length) { put(b.title, b.tp, 600, ink); y += b.gap; }
  if (b.body.length) put(b.body, b.bp, 400, muted);
  return out;
}
const light = h => { const v = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(x => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4)); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
export function contrast(a, b) { const x = light(a), y = light(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
// the colour itself, darker until it can be read on this ground
export function dark(colour, ground) { let c = colour; for (let i = 1; contrast(c, ground) < 4.5 && i < 12; i++) c = mix(colour, "#000000", i * 0.07); return c; }
// words on a filled box
export const inkOn = (fill, text) => (contrast("#ffffff", fill) >= 3 ? "#FFFFFF" : text);
