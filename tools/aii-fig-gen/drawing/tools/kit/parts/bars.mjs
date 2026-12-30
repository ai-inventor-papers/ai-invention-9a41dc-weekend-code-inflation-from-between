// bars: bars drawn to scale, each with its value above and its name below (both are labels and stand in the plan).
// spec: { bars: [{ name?, value: number, text?: what stands above (nothing without it), tone?, group?: "8k" }], base?: value of the ground line (0), title?, height? (260), bar_w? (84), lines?: false }
import { esc, midPorts, tone } from "./_words.mjs";
const kept = new WeakMap();
export function size(spec, style, measure) {
  if (!Array.isArray(spec.bars) || !spec.bars.length || spec.bars.some(b => !Number.isFinite(Number(b.value)))) throw new Error('needs "bars": [{"name": "A", "value": 0.4, "text": "0.4"}, ...]');
  const px = style.body_px, bw = Number(spec.bar_w ?? 84), H = Number(spec.height ?? 260);
  const names = spec.bars.map(b => String(b.name ?? "").split("\n"));
  const slot = spec.bars.map((b, i) => Math.max(bw, measure(names[i].join("\n"), px, 400).w, b.text ? measure(String(b.text), px, 400).w : 0) + 26);
  const groups = [];
  spec.bars.forEach((b, i) => { const g = groups.at(-1); if (g && g.name === (b.group ?? null)) g.to = i; else groups.push({ name: b.group ?? null, from: i, to: i }); });
  for (const g of groups) if (g.name) {
    const need = measure(g.name, px, 600).w + 20, has = slot.slice(g.from, g.to + 1).reduce((s, v) => s + v, 0);
    if (need > has) for (let i = g.from; i <= g.to; i++) slot[i] += (need - has) / (g.to - g.from + 1);
  }
  const nameH = Math.max(...names.map(n => (n[0] ? n.length : 0))) * px * 1.22, groupH = groups.some(g => g.name) ? px * 1.35 : 0, titleH = spec.title ? style.box_title_px * 1.4 : 0;
  const between = groups.length > 1 ? 34 : 0;
  const w = Math.ceil(Math.max(slot.reduce((s, v) => s + v, 0) + between * (groups.length - 1) + 20, spec.title ? measure(spec.title, style.box_title_px, 600).w : 0));
  const h = Math.ceil(titleH + px * 1.3 + H + 12 + nameH + groupH);
  kept.set(spec, { names, slot, groups, nameH, groupH, titleH, between, bw, px });
  return { w, h, ports: midPorts(w, h) };
}
export function draw(spec, style, w, h) {
  const k = kept.get(spec), c = style.colours, px = k.px;
  const base = Number(spec.base ?? 0), top = Math.max(...spec.bars.map(b => Number(b.value)));
  const ground = h - k.nameH - k.groupH - 12, H = ground - k.titleH - px * 1.3;
  const wide = k.slot.reduce((s, v) => s + v, 0) + k.between * (k.groups.length - 1), grow = (w - 20) / wide;
  let x = 10, out = spec.title ? `<text x="${w / 2}" y="${style.box_title_px * 1.02}" text-anchor="middle" font-family="${style.font}" font-size="${style.box_title_px}" font-weight="600" fill="${c.text}">${esc(spec.title)}</text>` : "";
  const mids = [];
  k.groups.forEach((g, gi) => {
    const from = x;
    for (let i = g.from; i <= g.to; i++) {
      const b = spec.bars[i], s = k.slot[i] * grow, m = x + s / 2, bh = Math.max(3, (Number(b.value) - base) / (top - base || 1) * H), t = tone(b, style, spec.tone ?? "blue");
      const bw = Math.min(k.bw * Math.min(grow, 1.5), s - 14);
      mids.push([m, b.name]);
      out += `<rect x="${(m - bw / 2).toFixed(1)}" y="${(ground - bh).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" fill="${t.stroke}"/>`;
      if (b.text) out += `<text x="${m.toFixed(1)}" y="${(ground - bh - 12).toFixed(1)}" text-anchor="middle" font-family="${style.font}" font-size="${px}" fill="${c.text}">${esc(b.text)}</text>`;
      if (k.names[i][0]) out += `<text x="${m.toFixed(1)}" y="${(ground + 10 + px * 0.95).toFixed(1)}" text-anchor="middle" font-family="${style.font}" font-size="${px}" fill="${c.text}">${k.names[i].map((l, j) => `<tspan x="${m.toFixed(1)}" y="${(ground + 10 + px * 0.95 + j * px * 1.22).toFixed(1)}">${esc(l)}</tspan>`).join("")}</text>`;
      x += s;
    }
    if (g.name) out += `<text x="${((from + x) / 2).toFixed(1)}" y="${(h - px * 0.3).toFixed(1)}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="600" fill="${c.text}">${esc(g.name)}</text>`;
    if (gi < k.groups.length - 1) x += k.between * grow;
  });
  return out + `<path d="M4,${ground} H${w - 4}" fill="none" stroke="${c.connector}" stroke-width="3"/>`;
}
