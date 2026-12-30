// picture_slot: rounded photo card with a thin frame, optional photo (src/image: data URI or local file) and caption.
// Without a readable photo it draws a calm landscape stand-in (no photo content invented).
// spec: { src?: data URI or file path, image?: same, caption?: label, tone?: neutral|blue|..., id?: ... }
// ports: right, left, top, bottom (midpoints of bounding box).
import { readFileSync } from "node:fs";
import path from "node:path";

const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lineH = px => Math.round(px * 1.35);
const toneCols = (spec, style, fallback) => {
  const c = style.colours;
  const t = spec.tone ?? fallback;
  if (!t || t === "neutral" || !c[t]) return { fill: c.box, stroke: c.box_border };
  return { fill: c[t].fill, stroke: c[t].stroke };
};
const validTone = (spec, style) => {
  const c = style.colours;
  const t = spec.tone;
  return t && t !== "neutral" && c[t] ? c[t] : null;
};
const PAL = {
  png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp",
  gif: "image/gif", svg: "image/svg+xml", avif: "image/avif",
};
function imageHref(src) {
  const s = String(src ?? "").trim();
  if (!s) return "";
  if (/^data:image\/[a-z.+-]+;base64,/i.test(s)) return s;
  if (/^https?:/i.test(s)) return "";
  try {
    const ext = path.extname(s).toLowerCase().replace(".", "");
    if (!PAL[ext]) return "";
    const buf = readFileSync(s);
    if (!buf.length) return "";
    return `data:${PAL[ext]};base64,${buf.toString("base64")}`;
  } catch { return ""; }
}
const M = 12, IMG_MIN_W = 260, IMG_H = 170, CAP_GAP = 12;
function captionOf(spec) {
  const s = String(spec.caption ?? spec.label ?? spec.text ?? "");
  if (!s.trim()) return [];
  const out = [];
  for (const para of s.split(/\n/)) {
    const words = para.trim().split(/\s+/).filter(Boolean);
    if (!words.length) continue;
    let cur = words[0];
    for (let i = 1; i < words.length; i++) {
      if (cur.length + 1 + words[i].length <= 28) cur += " " + words[i];
      else { out.push(cur); cur = words[i]; }
    }
    out.push(cur);
  }
  return out;
}
const imgSrc = spec => String(spec.src ?? spec.image ?? spec.imagePath ?? spec.photo ?? "");

export function size(spec, style, measure) {
  const px = style.body_px, lh = lineH(px);
  const lines = captionOf(spec);
  const capW = lines.length ? measure(lines.join("\n"), px, 400).w : 0;
  const w = Math.ceil(M * 2 + Math.max(IMG_MIN_W, capW));
  const h = Math.ceil(M * 2 + IMG_H + (lines.length ? CAP_GAP + lines.length * lh : 0));
  const mid = h / 2;
  return { w, h, ports: { right: [w, mid, 1, 0], left: [0, mid, -1, 0], top: [w / 2, 0, 0, -1], bottom: [w / 2, h, 0, 1] } };
}

export function draw(spec, style, w, h) {
  const c = style.colours;
  const px = style.body_px, lh = lineH(px), r = style.radius;
  const thin = Math.max(2, Math.round(style.border_px * 0.5));
  const lines = captionOf(spec);
  const capH = lines.length ? CAP_GAP + lines.length * lh : 0;
  const imgW = w - M * 2, imgH = IMG_H;
  const imgX = M, imgY = M;
  const frameStroke = validTone(spec, style) ? validTone(spec, style).stroke : c.box_border;
  const tone = toneCols(spec, style, "blue");
  let out = "";
  const x0 = thin / 2, y0 = thin / 2;
  const sh = style.shadow;
  if (sh && sh.enabled) {
    const dy = Math.min(sh.dy ?? 6, Math.max(1, (h - thin) * 0.12));
    out += `<rect x="${x0}" y="${y0}" width="${w - thin}" height="${h - thin - dy}" rx="${r}" fill="${c.connector}" opacity="0.12"/>`;
    out += `<rect x="${x0}" y="${y0 + dy * 0.45}" width="${w - thin}" height="${h - thin - dy * 0.45}" rx="${r}" fill="${c.connector}" opacity="0.08"/>`;
  }
  out += `<rect x="${x0}" y="${y0}" width="${w - thin}" height="${h - thin}" rx="${r}" fill="${c.box}" stroke="${frameStroke}" stroke-width="${thin}"/>`;
  const id = String(spec.id ?? "").replace(/[^A-Za-z0-9_]/g, "_");
  const clipId = "pic_clip_" + (id || "slot" + Math.round(w) + "_" + Math.round(h));
  const irx = Math.max(6, r - 4);
  const href = imageHref(imgSrc(spec));
  out += `<defs><clipPath id="${clipId}"><rect x="${imgX}" y="${imgY}" width="${imgW}" height="${imgH}" rx="${irx}"/></clipPath></defs>`;
  out += `<rect x="${imgX}" y="${imgY}" width="${imgW}" height="${imgH}" rx="${irx}" fill="${c.panel_ground}" stroke="none"/>`;
  if (href) {
    out += `<image href="${esc(href)}" x="${imgX}" y="${imgY}" width="${imgW}" height="${imgH}" preserveAspectRatio="xMidYMid slice" clip-path="url(#${clipId})"/>`;
  } else {
    // calm landscape stand-in: sky band, sun disc, hills and a foreground ground band
    const skyH = imgH * 0.46;
    const sunX = imgX + imgW * 0.72, sunY = imgY + imgH * 0.27, sunR = imgH * 0.10;
    out += `<g clip-path="url(#${clipId})" stroke="none">`;
    out += `<rect x="${imgX}" y="${imgY}" width="${imgW}" height="${skyH}" fill="${tone.fill}"/>`;
    out += `<circle cx="${sunX}" cy="${sunY}" r="${sunR}" fill="${tone.stroke}" opacity="0.55"/>`;
    const hill1 = `M ${imgX} ${imgY + imgH * 0.62} C ${imgX + imgW * 0.18} ${imgY + imgH * 0.44} ${imgX + imgW * 0.38} ${imgY + imgH * 0.60} ${imgX + imgW * 0.55} ${imgY + imgH * 0.50} C ${imgX + imgW * 0.72} ${imgY + imgH * 0.42} ${imgX + imgW} ${imgY + imgH * 0.58} ${imgX + imgW} ${imgY + imgH * 0.70} L ${imgX} ${imgY + imgH * 0.70} Z`;
    out += `<path d="${hill1}" fill="${tone.fill}" opacity="0.85"/>`;
    const hill2 = `M ${imgX} ${imgY + imgH * 0.68} C ${imgX + imgW * 0.25} ${imgY + imgH * 0.58} ${imgX + imgW * 0.5} ${imgY + imgH * 0.80} ${imgX + imgW * 0.72} ${imgY + imgH * 0.64} C ${imgX + imgW * 0.86} ${imgY + imgH * 0.58} ${imgX + imgW} ${imgY + imgH * 0.74} ${imgX + imgW} ${imgY + imgH} L ${imgX} ${imgY + imgH} Z`;
    out += `<path d="${hill2}" fill="${tone.stroke}" opacity="0.28"/>`;
    const tx = imgX + imgW * 0.24, ty = imgY + imgH * 0.73, tH = imgH * 0.16, tW = imgH * 0.11;
    out += `<path d="M ${tx} ${ty} L ${tx + tW / 2} ${ty - tH} L ${tx + tW} ${ty} Z" fill="${tone.stroke}" opacity="0.45"/>`;
    out += `<rect x="${imgX}" y="${imgY + imgH * 0.86}" width="${imgW}" height="${imgH * 0.14}" fill="${c.box}" opacity="0.55"/>`;
    out += `<line x1="${imgX}" y1="${imgY + imgH * 0.62}" x2="${imgX + imgW}" y2="${imgY + imgH * 0.62}" stroke="${tone.stroke}" stroke-width="2" opacity="0.35"/>`;
    out += `</g>`;
  }
  out += `<rect x="${imgX}" y="${imgY}" width="${imgW}" height="${imgH}" rx="${irx}" fill="none" stroke="${c.panel_border}" stroke-width="2"/>`;
  if (lines.length) {
    const top = imgY + imgH + CAP_GAP;
    const cx = w / 2;
    const tsp = lines.map((l, i) => `<tspan x="${cx}" y="${top + px + i * lh}">${esc(l)}</tspan>`).join("");
    out += `<text x="${cx}" y="${top + px}" text-anchor="middle" font-family="${style.font}" font-size="${px}" font-weight="400" fill="${c.muted}">${tsp}</text>`;
  }
  return `<g>${out}</g>`;
}
