// token_strip: equal-width rounded token boxes in one strip; marked tokens (accent fill + thick border),
// masked tokens (dashed outline + grey fill + hatch), words as regular labels.
// spec: { tokens: string[], marked?: indices or booleans, masked?: indices or booleans, tone?: ... }
// ports: right, left, top, bottom (midpoints of the bounding box).
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
const smallPx = style => style.small_px ?? Math.max(36, Math.round(style.label_px * 0.92));
function indexSet(v) {
  const s = new Set();
  if (Array.isArray(v)) {
    if (v.length && typeof v[0] === "boolean") v.forEach((b, i) => b && s.add(i));
    else v.forEach(x => { const n = Number(x); if (Number.isFinite(n)) s.add(n); });
  } else if (typeof v === "number") s.add(v);
  return s;
}
function stripConsts(style) {
  const px = style.label_px;
  const lh = lineH(px);
  const tokenPadV = Math.max(8, Math.round(px * 0.26));
  const tokenPadH = Math.max(10, Math.round(px * 0.30));
  const tokenGap = Math.max(10, Math.round(px * 0.36));
  const outerPad = Math.round(style.padding * 0.6);
  const tokenH = lh + tokenPadV * 2;
  return { px, lh, tokenPadH, tokenGap, outerPad, tokenH };
}

export function size(spec, style, measure) {
  const tokens = Array.isArray(spec.tokens) ? spec.tokens.map(String) : [];
  const n = Math.max(1, tokens.length);
  const { px, tokenPadH, tokenGap, outerPad, tokenH } = stripConsts(style);
  const maxW = tokens.length ? Math.max(...tokens.map(t => measure(t || " ", px, 400).w)) : 0;
  const tokenW = Math.max(76, Math.ceil(maxW + tokenPadH * 2));
  const minH = Math.max(tokenH, Math.ceil(lineH(smallPx(style)) + 2 * 8));
  const w = Math.ceil(outerPad * 2 + n * tokenW + (n - 1) * tokenGap);
  const h = Math.ceil(outerPad * 2 + Math.max(tokenH, minH));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const tokens = Array.isArray(spec.tokens) ? spec.tokens.map(String) : [];
  const n = Math.max(1, tokens.length);
  const { px, tokenGap, outerPad } = stripConsts(style);
  const tokenH = h - outerPad * 2;
  const tokenW = (w - outerPad * 2 - (n - 1) * tokenGap) / n;
  const marked = indexSet(spec.marked ?? spec.markedTokens ?? spec.tokensMarked);
  const masked = indexSet(spec.masked ?? spec.mask ?? spec.maskedTokens);
  const b = style.border_px;
  const x0 = b / 2, y0 = b / 2;
  let out = "";
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${style.radius}" fill="${c.connector}" opacity="${sh.opacity ?? 0.1}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${style.radius}" fill="${c.box}" stroke="${c.box_border}" stroke-width="${b}"/>`;
  for (let i = 0; i < n; i++) {
    const tx = outerPad + i * (tokenW + tokenGap);
    const ty = outerPad;
    const isMarked = marked.has(i), isMasked = masked.has(i);
    const rx = Math.min(10, (tokenH - 4) / 2);
    let sw, fill, stroke, dash;
    if (isMasked) {
      fill = isMarked ? tone.fill : c.panel_ground;
      stroke = isMarked ? tone.stroke : c.connector;
      sw = Math.max(2, Math.round(b * 0.6));
      dash = `stroke-dasharray="7 5"`;
    } else if (isMarked) {
      fill = tone.fill; stroke = tone.stroke; sw = b; dash = "";
    } else {
      fill = c.box; stroke = c.box_border; sw = 2; dash = "";
    }
    const inset = sw / 2;
    out += `<rect x="${tx + inset}" y="${ty + inset}" width="${tokenW - sw}" height="${tokenH - sw}" rx="${rx}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}" ${dash}/>`;
    if (isMasked) {
      // subtle hatch marks behind the word
      const hatch = isMarked ? tone.stroke : c.muted;
      for (let k = 1; k <= 4; k++) {
        const hx = tx + (tokenW * k) / 5;
        out += `<line x1="${tx + 8 + (k - 1) * 8}" y1="${ty + tokenH - 9}" x2="${tx + tokenW - 8 - (4 - k) * 6}" y2="${ty + 9}" stroke="${hatch}" stroke-width="1.5" opacity="0.28"/>`;
        void hx;
      }
    }
    const word = tokens[i] ?? "";
    if (word) {
      const fillText = isMasked && !isMarked ? c.muted : c.text;
      const weight = isMarked ? 600 : 400;
      out += `<text x="${tx + tokenW / 2}" y="${ty + tokenH / 2 + Math.round(px * 0.3)}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="${weight}" fill="${fillText}">${esc(word)}</text>`;
    }
  }
  return `<g>${out}</g>`;
}
