// card: a rounded box with words, centred. spec: { title?, body?, tone?, strong?: true (filled, white words), align?: "left", wrap?: characters a line (28), icon?: name, icon_at?: top|left,
//         shape?: round|pill|plain, dashed?: true (dashed outline), min_w?, min_h? }. "\n" breaks a line by hand.
import { block, words, tone as toneOf, midPorts, inkOn } from "./_words.mjs";
import { readFileSync, existsSync, readdirSync } from "node:fs";
import path from "node:path";

const H = process.env.AMG_LLM_TO_IMAGE_HOME || path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache"), "amg-llm-to-image");
const ICONS_ROOT = path.join(H, "icons");
const iconCache = new Map();
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const textH = (lines, px) => lines.length * lineH(px);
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
function iconPlacement(iconText, name, x, y, px, color) {
  if (!iconText) return "";
  const root = iconText.match(/<svg\b([^>]*)>/i);
  if (!root) return "";
  const attrs = root[1];
  const vb = attrs.match(/viewBox\s*=\s*["']([^"']+)["']/i)?.[1];
  let vbW = 24, vbH = 24;
  if (vb) { const parts = vb.trim().split(/[\s,]+/).map(Number); if (parts.length >= 4 && parts[2] > 0 && parts[3] > 0) { vbW = parts[2]; vbH = parts[3]; } }
  let inner = iconText.slice(root[0].length, iconText.lastIndexOf("</svg>"));
  inner = inner.replace(/<title[\s\S]*?<\/title>/gi, "").replace(/<desc[\s\S]*?<\/desc>/gi, "").replace(/<!--[\s\S]*?-->/g, "");
  const pick = (a) => attrs.match(new RegExp(`${a}\\s*=\\s*["']([^"']+)["']`, "i"))?.[1] ?? "";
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


function plan(spec, style, measure) {
  const b = block(spec, style, measure);
  const icon = spec.icon ? Number(spec.icon_px ?? Math.round(style.box_title_px * (spec.icon_at === "left" ? 1.3 : 1.7))) : 0;
  const side = icon && spec.icon_at === "left";
  return { b, icon, side, iw: side ? icon + 18 : 0, ih: icon && !side ? icon + 14 : 0 };
}
const kept = new WeakMap();
export function size(spec, style, measure) {
  const p = plan(spec, style, measure);
  kept.set(spec, p);
  const pad = style.padding;
  const w = Math.max(Math.ceil(p.b.w + p.iw + 2 * pad), Number(spec.min_w ?? 120)), h = Math.max(Math.ceil(Math.max(p.b.h + p.ih, p.side ? p.icon : 0) + 1.5 * pad), Number(spec.min_h ?? 84));
  return { w, h, ports: midPorts(w, h) };
}
export function draw(spec, style, w, h) {
  const { b, icon, side, iw, ih } = kept.get(spec);
  const c = style.colours, t = toneOf(spec, style), line = style.border_px;
  const plain = spec.shape === "plain", strong = Boolean(spec.strong);
  const rx = spec.shape === "pill" ? (h - line) / 2 : style.radius;
  let out = plain ? "" : `<rect x="${line / 2}" y="${line / 2}" width="${w - line}" height="${h - line}" rx="${rx}" fill="${strong ? t.stroke : t.fill}" stroke="${t.stroke}" stroke-width="${line}"${spec.dashed ? ' stroke-dasharray="14 10"' : ""}/>`;
  const ink = strong ? inkOn(t.stroke, c.text) : c.text, muted = strong ? ink : b.title.length ? c.muted : c.text;
  const top = (h - b.h - ih) / 2 + ih, x0 = spec.align === "left" ? style.padding + iw : (w - b.w - iw) / 2 + iw;
  if (icon) {
    const text = findIcon(String(spec.icon));
    if (!text) throw new Error(`there is no icon "${spec.icon}": the kit has no set of signs; draw it as src/drawings/NAME.svg and use the part drawing`);
    const ix = side ? (spec.align === "left" ? style.padding : (w - b.w - iw) / 2) : (w - icon) / 2, iconY = side ? (h - icon) / 2 : top - ih;
    const colour = strong ? "#FFFFFF" : t.stroke === c.box_border ? c.connector : t.stroke;
    out += text ? iconPlacement(text, String(spec.icon), ix, iconY, icon, colour) : fallbackIcon(ix, iconY, icon, colour);
  }
  return out + words(b, style, spec, x0 + b.w / 2, x0, top, ink, muted);
}
