// Text measuring with HarfBuzz (harfbuzzjs 1.6.4, MIT, official npm package).
// measure(text, px, weight) -> { w, h, lines }, source units, y down.
import fs from "node:fs";
import path from "node:path";
import { r } from "./util.mjs";
import { fileURLToPath, pathToFileURL } from "node:url";

const KIT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const H = process.env.AMG_LLM_TO_IMAGE_HOME || path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache"), "amg-llm-to-image");
const HB_FILE = path.join(H, "npm", "harfbuzzjs-1.6.4", "dist", "index.mjs");

const FAMILY_FILES = {
  Inter: { 400: "Inter-Regular.ttf", 500: "Inter-Medium.ttf", 600: "Inter-SemiBold.ttf", 700: "Inter-Bold.ttf" },
  "Source Sans 3": { 400: "SourceSans3-Regular.ttf", 500: "SourceSans3-Medium.ttf", 600: "SourceSans3-Semibold.ttf", 700: "SourceSans3-Bold.ttf" },
  "Latin Modern Roman": { 400: "lmroman10-regular.otf", 500: "lmroman10-regular.otf", 600: "lmroman10-bold.otf", 700: "lmroman10-bold.otf" },
  "Latin Modern Mono": { 400: "lmmono10-regular.otf", 500: "lmmono10-regular.otf", 600: "lmmonolt10-bold.otf", 700: "lmmonolt10-bold.otf" },
};

export function normalizeFont(raw, fileLine = "") {
  const f = String(raw ?? "").trim();
  const lower = f.toLowerCase().replace(/[-_]/g, " ");
  if (lower === "inter") return "Inter";
  if (lower === "source sans 3" || lower === "source sans3" || lower === "sourcesans3" || lower === "source sans") return "Source Sans 3";
  if (["latin modern roman", "latin modern", "serif", "computer modern"].includes(lower)) return "Latin Modern Roman";
  if (["latin modern mono", "mono"].includes(lower)) return "Latin Modern Mono";
  throw new Error(`${fileLine ? fileLine + ": " : ""}style.font "${f}" is not available (fonts: Inter, Source Sans 3, Latin Modern Roman, Latin Modern Mono)`);
}

function weightFile(family, weight) {
  const table = FAMILY_FILES[family];
  if (!table) throw new Error(`font family ${family} is not bundled`);
  const w = Number(weight ?? 400);
  if (w <= 450) return table[400];
  if (w <= 550) return table[500];
  if (w <= 650) return table[600];
  return table[700];
}

export async function createMeasure(style) {
  const fontsDir = process.env.KIT_FONTS_DIR || path.join(H, "fonts");
  if (!fs.existsSync(HB_FILE)) throw new Error("harfbuzzjs is missing at " + HB_FILE);
  const hb = await import(pathToFileURL(HB_FILE).href);
  const cache = new Map();
  const files = new Map();

  function fontFor(family, weight) {
    const key = family + "|" + weightFile(family, weight);
    if (files.has(key)) return files.get(key);
    const file = path.join(fontsDir, weightFile(family, weight));
    if (!fs.existsSync(file)) throw new Error(`font file is missing: ${file}`);
    const blob = new hb.Blob(fs.readFileSync(file));
    const face = new hb.Face(blob);
    const font = new hb.Font(face);
    font.setScale(face.upem, face.upem);
    const rec = { font, upem: face.upem };
    files.set(key, rec);
    return rec;
  }

  function lineWidth(text, family, weight, px) {
    const { font, upem } = fontFor(family, weight);
    const buf = new hb.Buffer();
    buf.addText(text);
    buf.guessSegmentProperties();
    hb.shape(font, buf);
    const infos = buf.getGlyphInfos();
    const pos = buf.getGlyphPositions();
    let units = 0, missing = false;
    for (let i = 0; i < pos.length; i++) {
      units += pos[i].xAdvance || 0;
      if (infos[i] && infos[i].codepoint === 0) missing = true;
    }
    if (missing) {
      const ch = [...text].find(c => c.codePointAt(0) > 127 || !/[A-Za-z0-9 .,;:!?()\[\]{}'"\/\\%+=<>|*&^$#@~`_-]/.test(c));
      throw new Error(`a character in "${text}" has no glyph in ${family} (${missing ? "missing glyph" : ch}) ; use words or a drawn icon instead`);
    }
    return units * px / upem;
  }

  const defaultPx = style.body_px;
  function measure(text, px = defaultPx, weight = 400) {
    const s = String(text ?? "");
    const npx = Number(px ?? defaultPx);
    if (!Number.isFinite(npx) || npx <= 0) throw new Error("measure: font px must be positive");
    const key = `${style.font}|${weight}|${npx}|${s}`;
    if (cache.has(key)) return cache.get(key);
    const lines = s.split("\n");
    let maxW = 0;
    for (const line of lines) if (line.length) maxW = Math.max(maxW, lineWidth(line, style.font, weight, npx));
    const lineH = npx * 1.35;
    const out = { w: r(maxW, 2), h: r(lines.length * lineH, 2), lines: lines.length };
    cache.set(key, out);
    return out;
  }
  return measure;
}
