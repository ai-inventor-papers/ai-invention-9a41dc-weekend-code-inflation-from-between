// icon_slot: rounded tone box holding an icon (from setup icons, or iconPath) above an optional caption.
// spec: { icon?: name or path, iconPath?: path, size?: icon px (22..112), label?: caption, tone?: ... }
// ports: right, left, top, bottom (midpoints of bounding box).
import { readFileSync, existsSync, readdirSync } from "node:fs";
import path from "node:path";

const H = process.env.AMG_LLM_TO_IMAGE_HOME || path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache"), "amg-llm-to-image");
const ICONS_ROOT = path.join(H, "icons");
const iconCache = new Map();
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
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
function findIcon(name) {
  const n = String(name ?? "").trim();
  if (!n) return null;
  if (iconCache.has(n)) return iconCache.get(n);
  let file = null;
  if (path.isAbsolute(n) && existsSync(n)) file = n;
  else if (n.includes("/") && existsSync(n)) file = path.resolve(n);
  else {
    const direct = [
      `${ICONS_ROOT}/${n}.svg`, `${ICONS_ROOT}/lucide/${n}.svg`, `${ICONS_ROOT}/lucide-static/${n}.svg`,
      `${ICONS_ROOT}/lucide-static/icons/${n}.svg`, `${ICONS_ROOT}/tabler/${n}.svg`, `${ICONS_ROOT}/tabler/icons/${n}.svg`,
      `${ICONS_ROOT}/healthicons/${n}.svg`, `${ICONS_ROOT}/healthicons/svg/${n}.svg`,
    ];
    for (const p of direct) if (existsSync(p)) { file = p; break; }
    if (!file && existsSync(ICONS_ROOT)) {
      const queue = [[ICONS_ROOT, 0]];
      while (queue.length && !file) {
        const [dir, d] = queue.shift();
        let items = [];
        try { items = readdirSync(dir, { withFileTypes: true }); } catch { continue; }
        for (const it of items) {
          const p = path.join(dir, it.name);
          if (it.isFile() && it.name === n + ".svg") { file = p; break; }
          if (it.isDirectory() && d < 3) queue.push([p, d + 1]);
        }
      }
    }
  }
  if (!file) { iconCache.set(n, ""); return ""; }
  try {
    const text = readFileSync(file, "utf8");
    iconCache.set(n, text);
    return text;
  } catch { iconCache.set(n, ""); return ""; }
}
function iconPlacement(iconText, x, y, px, color) {
  if (!iconText) return "";
  const root = iconText.match(/<svg\b([^>]*)>/i);
  if (!root) return "";
  const attrs = root[1];
  const vb = attrs.match(/viewBox\s*=\s*["']([^"']+)["']/i)?.[1];
  let vbW = 24, vbH = 24;
  if (vb) { const parts = vb.trim().split(/[\s,]+/).map(Number); if (parts.length >= 4 && parts[2] > 0 && parts[3] > 0) { vbW = parts[2]; vbH = parts[3]; } }
  let inner = iconText.slice(root[0].length, iconText.lastIndexOf("</svg>"));
  inner = inner.replace(/<title[\s\S]*?<\/title>/gi, "").replace(/<desc[\s\S]*?<\/desc>/gi, "").replace(/<!--[\s\S]*?-->/g, "");
  const pick = a => attrs.match(new RegExp(`${a}\\s*=\\s*["']([^"']+)["']`, "i"))?.[1] ?? "";
  const stroke = pick("stroke") || "currentColor";
  const fill = pick("fill") || "none";
  const sw = pick("stroke-width") || "2";
  const cap = pick("stroke-linecap") || "round";
  const join = pick("stroke-linejoin") || "round";
  return `<svg x="${x}" y="${y}" width="${px}" height="${px}" viewBox="0 0 ${vbW} ${vbH}" overflow="hidden" color="${color}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="${cap}" stroke-linejoin="${join}">${inner}</svg>`;
}
function fallbackIcon(x, y, px, color) {
  return `<svg x="${x}" y="${y}" width="${px}" height="${px}" viewBox="0 0 24 24" overflow="hidden" fill="none" stroke="${color}" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="7"/><path d="M7 12 H17 M12 7 V17"/></svg>`;
}
const iconSpec = spec => {
  const n = String(spec.icon ?? spec.iconPath ?? spec.name ?? "");
  const rawSize = Number(spec.size);
  const iconPx = Number.isFinite(rawSize) && rawSize > 0 ? Math.max(22, Math.min(112, Math.round(rawSize))) : 64;
  const lines = wrap(spec.label ?? spec.caption ?? spec.text ?? "", 28);
  return { n, iconPx, lines };
};

export function size(spec, style, measure) {
  const pad = style.padding, px = style.body_px, lh = lineH(px);
  const { n, iconPx, lines } = iconSpec(spec);
  const lw = lines.length ? measure(lines.join("\n"), px, 400).w : 0;
  const inner = Math.max(iconPx, lw, 96);
  const w = Math.ceil(pad * 2 + inner);
  const gapIL = lines.length ? Math.round(px * 0.35) : 0;
  const labelH = lines.length * lh;
  const h = Math.max(96, Math.ceil(pad * 2 + iconPx + gapIL + labelH));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const tone = toneCols(spec, style, "blue");
  const pad = style.padding, px = style.body_px, lh = lineH(px), b = style.border_px, r = style.radius;
  const { n, iconPx, lines } = iconSpec(spec);
  const gapIL = lines.length ? Math.round(px * 0.35) : 0;
  const x0 = b / 2, y0 = b / 2;
  let out = "";
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - b) * 0.15));
    out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b - dy}" rx="${r}" fill="${c.connector}" opacity="${Math.min(0.2, (sh.opacity ?? 0.1) + 0.03)}"/>`;
    out += `<rect x="${x0}" y="${y0 + dy * 0.45}" width="${w - b}" height="${h - b - dy * 0.45}" rx="${r}" fill="${c.connector}" opacity="${Math.min(0.15, sh.opacity ?? 0.1)}"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - b}" height="${h - b}" rx="${r}" fill="${tone.fill}" stroke="${tone.stroke}" stroke-width="${b}"/>`;
  const ix = pad + Math.round((w - pad * 2 - iconPx) / 2);
  const iconText = n ? findIcon(n) : "";
  const color = tone.stroke === c.box_border ? c.connector : tone.stroke;
  out += iconText && n ? iconPlacement(iconText, ix, pad, iconPx, color) : fallbackIcon(ix, pad, iconPx, color);
  if (lines.length) {
    const top = pad + iconPx + gapIL;
    const cx = w / 2;
    const tsp = lines.map((l, i) => `<tspan x="${cx}" y="${top + px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${cx}" y="${top + px}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="400" fill="${c.muted}">${tsp}</text>`;
  }
  return `<g>${out}</g>`;
}
