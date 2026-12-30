// Reads figure.json / figure.yaml, resolves style with parts/style.mjs, validates the
// whole spec, and names the line in the file for every wrong name.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { KitError, fail, isPlainObject, hexColor, Locator, shortList } from "./util.mjs";
import { normalizeFont } from "./measure.mjs";

const KIT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const H = process.env.AMG_LLM_TO_IMAGE_HOME || path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || "", ".cache"), "amg-llm-to-image");
const YAML_FILE = path.join(H, "npm", "yaml-2.9.1", "dist", "index.js");

const TOP_KEYS = ["size", "style", "root", "arrows", "legend", "align", "inset", "zoom"];
const GROUP_KEYS = ["row", "column", "grid", "stack"];
const GROUP_FIELDS = ["id", "panel", "gap", "align", "same", "grow", "cols", "rows"];
const TONES = ["neutral", "blue", "teal", "amber", "purple", "red"];
const CORNERS = ["top-left", "top-right", "bottom-left", "bottom-right"];
const STYLE_KEYS = ["palette", "name", "font", "panel_title_px", "box_title_px", "body_px", "label_px", "small_px",
  "border_px", "connector_px", "main_px", "radius", "padding", "gap", "panel_gap", "arrowhead_px", "shadow", "colours", "margin", "mono", "scale"];
const COLOUR_KEYS = ["text", "muted", "connector", "panel_ground", "panel_border", "box", "box_border", "blue", "teal", "amber", "purple", "red"];
const PALETTE_ALIAS = { "quiet-blue": "quietBlue", quietblue: "quietBlue", "grey-accent": "grey", greyaccent: "grey", grey: "grey", warm: "warm", green: "green" };
const MIN_PX = 8 * 2048 / 396; // 8 pt at print width on a 2,048-unit long side = 41.4141 px

async function parseSource(source, file) {
  const ext = path.extname(file).toLowerCase();
  if (ext === ".json") {
    try {
      return JSON.parse(source);
    } catch (e) {
      const m = String(e.message).match(/position (\d+)/);
      const line = m ? new Locator(source, file).source.slice(0, Number(m[1])).split("\n").length : 1;
      fail([`${file}:${line}: JSON error: ${e.message}`]);
    }
  }
  let YAML;
  try {
    const mod = await import(pathToFileURL(YAML_FILE).href);
    YAML = mod.default ?? mod;
  } catch (e) {
    fail([`figure.yaml cannot be read: the yaml package is missing (${e.message})`]);
  }
  const doc = YAML.parseDocument(source, { uniqueKeys: true, prettyErrors: true });
  if (doc.errors && doc.errors.length) {
    const e = doc.errors[0];
    const line = e.linePos?.[0]?.line ?? new Locator(source, file).find(String(e.message || ""));
    fail([`${file}:${line}: YAML error: ${e.message}`].concat(doc.errors.slice(1, 4).map(x => `${file}: YAML error: ${x.message}`)));
  }
  let value;
  try {
    value = doc.toJS();
  } catch (e) {
    fail([`${file}: YAML error: ${e.message}`]);
  }
  if (!isPlainObject(value)) fail([`${file}: the figure must be a mapping (an object) at the top`]);
  return value;
}

function parseSize(raw, loc, file) {
  const line = loc.findKey("size");
  const at = `${file}:${line}`;
  if (raw === undefined || raw === null) fail([`${at}: "size" is missing: write the figure shape, e.g. "size": "16:9" (width:height)`]);
  let a, b;
  if (Array.isArray(raw) && raw.length === 2 && raw.every(n => Number.isFinite(Number(n)) && Number(n) > 0)) {
    a = Number(raw[0]); b = Number(raw[1]);
  } else if (typeof raw === "string") {
    const m = raw.trim().match(/^(\d+(?:\.\d+)?)\s*[:xX×]\s*(\d+(?:\.\d+)?)$/);
    if (!m) fail([`${at}: "size" ${JSON.stringify(raw)} is not W:H: write "16:9", "4:3", "3:4" or "1:1"`]);
    a = Number(m[1]); b = Number(m[2]);
  } else {
    fail([`${at}: "size" must be a string "W:H" like "16:9"`]);
  }
  if (a <= 0 || b <= 0 || a / b > 8 || b / a > 8) fail([`${at}: "size" ${raw} is too slim: use between 8:1 and 1:8, e.g. 16:9`]);
  const long = 2048;
  let W, H;
  if (a >= b) { W = long; H = Math.round(long * b / a); }
  else { H = long; W = Math.round(long * a / b); }
  if (Math.min(W, H) < 256) fail([`${at}: "size" ${raw} gives ${W}x${H} units; a picture under 256 units on one side is not usable: use 4:3, 16:9 or 1:1`]);
  return { W, H };
}

function fallbackStyleFor(name, overrides) {
  const base = {
    font: "Inter", panel_title_px: 49, box_title_px: 44, body_px: 42, label_px: 42, small_px: 36,
    border_px: 4, connector_px: 5, main_px: 8, radius: 16, padding: 31, gap: 62, panel_gap: 93, arrowhead_px: 26,
    shadow: { enabled: false, dy: 6, opacity: 0.1 },
    colours: {
      text: "#1F2933", muted: "#52606D", connector: "#5F6B7A", panel_ground: "#f2f4f6", panel_border: "#d7dbe1",
      box: "#FFFFFF", box_border: "#C7CCD3",
      blue: { fill: "#E7F0F8", stroke: "#0072B2" }, teal: { fill: "#EAF2F1", stroke: "#5E7C78" },
      amber: { fill: "#F3EFE8", stroke: "#8A7A66" }, purple: { fill: "#EFEDF4", stroke: "#6F677D" },
      red: { fill: "#F3EAE9", stroke: "#8C6A66" },
    },
  };
  const s = { ...base, colours: { ...base.colours }, shadow: { ...base.shadow }, name };
  for (const [k, v] of Object.entries(overrides || {})) {
    if (k === "colours") s.colours = { ...s.colours, ...(v || {}) };
    else if (k === "shadow") s.shadow = { ...s.shadow, ...(v || {}) };
    else s[k] = v;
  }
  return s;
}

async function loadStyleModule() {
  const p = path.join(KIT_ROOT, "parts", "style.mjs");
  if (!fs.existsSync(p)) return null;
  try {
    return await import(pathToFileURL(p).href);
  } catch (e) {
    fail([`parts/style.mjs could not be loaded: ${e.message}`]);
  }
}

async function resolveStyle(raw, loc, file, minPx, auto) {
  if (raw !== undefined && raw !== null && !isPlainObject(raw)) fail([`${file}:${loc.findKey("style")}: "style" must be an object`]);
  const obj = raw ?? {};
  const styleLine = loc.findKey("style");
  for (const key of Object.keys(obj)) {
    if (!STYLE_KEYS.includes(key)) fail([`${file}:${loc.findKey(key)}: style field "${key}" is not known (style fields: ${STYLE_KEYS.join(", ")})`]);
  }
  const palettesMod = await loadStyleModule();
  const palettes = palettesMod?.palettes ?? { quietBlue: {}, warm: {}, green: {}, grey: {} };
  const paletteNames = Object.keys(palettes);
  let wanted = obj.palette ?? obj.name;
  let paletteName = "quietBlue";
  if (wanted !== undefined) {
    if (typeof wanted !== "string") fail([`${file}:${loc.findKey("palette")}: style.palette must be a name (${paletteNames.join(", ")})`]);
    const mapped = PALETTE_ALIAS[wanted] ?? wanted;
    if (!paletteNames.includes(mapped)) fail([`${file}:${loc.findKey("palette")}: style palette "${wanted}" is not known (palettes: ${paletteNames.join(", ")}; aliases quiet-blue, grey-accent)`]);
    paletteName = mapped;
  }
  const overrides = {};
  for (const [k, v] of Object.entries(obj)) {
    if (k === "palette" || k === "name") continue;
    overrides[k] = v;
  }
  for (const k of COLOUR_KEYS) {
    if (overrides.colours && Object.prototype.hasOwnProperty.call(overrides.colours, k)) {
      const v = overrides.colours[k];
      if (["blue", "teal", "amber", "purple", "red"].includes(k)) {
        if (!isPlainObject(v) || !hexColor(v.fill) || !hexColor(v.stroke)) fail([`${file}:${loc.findKey("colours")}: style.colours.${k} needs { fill: "#RRGGBB", stroke: "#RRGGBB" }`]);
      } else if (!hexColor(v)) fail([`${file}:${loc.findKey("colours")}: style.colours.${k} must be "#RRGGBB"`]);
    }
  }
  if (overrides.colours) {
    for (const k of Object.keys(overrides.colours)) if (!COLOUR_KEYS.includes(k)) fail([`${file}:${loc.findKey(k)}: style.colours field "${k}" is not known`]);
  }
  if (overrides.shadow !== undefined) {
    if (!isPlainObject(overrides.shadow)) fail([`${file}:${loc.findKey("shadow")}: style.shadow must be { enabled: false }`]);
    if (overrides.shadow.enabled) fail([`${file}:${loc.findKey("shadow")}: style.shadow.enabled is true; shadows, gradients and 3D are not allowed in paper figures: set shadow.enabled false or remove shadow`]);
    for (const k of Object.keys(overrides.shadow)) if (!["enabled", "dy", "opacity"].includes(k)) fail([`${file}:${loc.findKey(k)}: style.shadow field "${k}" is not known (enabled, dy, opacity)`]);
  }
  let style;
  if (palettesMod?.styleFor) {
    style = palettesMod.styleFor(paletteName, overrides);
  } else {
    style = fallbackStyleFor(paletteName, overrides);
  }
  // Font name normalization.
  try {
    style.font = normalizeFont(style.font);
  } catch (e) {
    fail([`${file}:${loc.findKey("font")}: ${e.message}`]);
  }
  for (const k of ["panel_title_px", "box_title_px", "body_px", "label_px", "small_px", "border_px", "connector_px", "main_px", "radius", "padding", "gap", "panel_gap", "arrowhead_px", "margin"]) {
    if (style[k] !== undefined) {
      const n = Number(style[k]);
      if (!Number.isFinite(n) || n < 0) fail([`${file}:${loc.findKey(k)}: style.${k} must be a number >= 0, got ${JSON.stringify(style[k])}`]);
      style[k] = n;
    }
  }
  // one factor for all texts: a number, or left out = the largest that fits (compile.mjs tries them)
  const scale = obj.scale ?? auto ?? 1;
  if (typeof scale !== "number" || scale < 1 || scale > 1.6) fail([`${file}:${loc.findKey("scale")}: style.scale must be a number from 1 to 1.6 (leave it out: the largest that fits is taken)`]);
  style.scale = scale;
  for (const k of ["panel_title_px", "box_title_px", "body_px", "label_px", "small_px"]) style[k] = Math.round(style[k] * scale * 10) / 10;
  for (const k of ["panel_title_px", "box_title_px", "body_px", "label_px"]) {
    const n = Number(style[k]);
    if (n < minPx - 1e-6) {
      const pt = n * 396 / 2048;
      fail([`${file}:${loc.findKey(k)}: style.${k} is ${n} units = ${pt.toFixed(2)} pt at print width; the smallest allowed label is 8 pt = ${(minPx).toFixed(2)} units on a 2,048-unit picture. Raise ${k} to at least ${Math.ceil(minPx)}.`]);
    }
  }
  // Colours after merge (validate palette defaults too).
  for (const k of COLOUR_KEYS) {
    const v = style.colours?.[k];
    if (["blue", "teal", "amber", "purple", "red"].includes(k)) {
      if (!isPlainObject(v) || !hexColor(v.fill) || !hexColor(v.stroke)) fail([`${file}:${loc.findKey("colours")}: style.colours.${k} is not a hex fill/stroke pair`]);
    } else if (!hexColor(v)) fail([`${file}:${loc.findKey("colours")}: style.colours.${k} is not "#RRGGBB"`]);
  }
  if (style.shadow) style.shadow = { ...(style.shadow || {}), enabled: false };
  style.margin = style.margin ?? 18;
  if (style.margin < 0) style.margin = 0;
  return style;
}

function unknownField(raw, allowed, loc, file, label) {
  for (const k of Object.keys(raw)) {
    if (!allowed.includes(k)) {
      fail([`${file}:${loc.findKey(k)}: ${label} field "${k}" is not known (allowed: ${allowed.join(", ")})`]);
    }
  }
}

function buildNode(raw, loc, file, ctx, pathStr = "root") {
  if (!isPlainObject(raw)) fail([`${file}:${loc.findKey("root")}: ${pathStr} must be a node object`]);
  const id = raw.id;
  if (typeof id !== "string" || !id) fail([`${file}:${loc.findKey("id")}: ${pathStr} has no "id"; every node needs a string "id" like "encoder"`]);
  if (!/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(id)) fail([`${file}:${loc.find("id") ? loc.find(id) : loc.findKey("id")}: id "${id}" is not allowed: use letters, digits, "-" and "_" only (no dot or space)`]);
  const idLine = loc.find(id);
  if (ctx.nodesById.has(id)) {
    fail([`${file}:${idLine}: id "${id}" is used twice; ids name boxes and ports, so each id must be unique (first at line ${ctx.nodesById.get(id).idLine})`]);
  }
  const layoutKeys = GROUP_KEYS.filter(k => raw[k] !== undefined);
  const hasPart = raw.part !== undefined;
  let node;

  if (hasPart) {
    if (layoutKeys.length) fail([`${file}:${loc.findKey(layoutKeys[0])}: node "${id}" has both "part" and "${layoutKeys[0]}"; a node is either a part or a group ("row"|"column"|"grid"|"stack")`]);
    if (typeof raw.part !== "string" || !raw.part) fail([`${file}:${idLine}: part "${id}" needs "part": the name of a part module, e.g. "card"`]);
    const partLine = loc.find(raw.part);
    node = {
      id, raw, kind: "part", part: raw.part, spec: raw, locLine: idLine, partLine,
      path: pathStr, children: [], panel: null, groupType: null, gap: null,
      align: null, same: null, grow: false, insets: [], insetsOf: null,
      gridCols: null, gridRows: null, synthetic: false, baseW: 0, baseH: 0, natW: 0, natH: 0,
    };
  } else {
    if (layoutKeys.length === 0) {
      fail([`${file}:${idLine}: node "${id}" is neither a part nor a group: give it "part": "card" (or another part), or one of "row", "column", "grid", "stack" with a list of nodes`]);
    }
    if (layoutKeys.length > 1) fail([`${file}:${loc.findKey(layoutKeys[1])}: node "${id}" has ${layoutKeys.join(" and ")}; a group has exactly one of row, column, grid, stack`]);
    const gk = layoutKeys[0];
    const allowed = ["id", gk, ...GROUP_FIELDS.filter(k => k !== gk)];
    unknownField(raw, allowed, loc, file, `group "${id}"`);
    if (!Array.isArray(raw[gk]) || raw[gk].length === 0) fail([`${file}:${loc.findKey(gk)}: group "${id}" "${gk}" must be a non-empty list of nodes`]);
    node = {
      id, raw, kind: "group", groupType: gk, spec: null, locLine: idLine, partLine: null,
      path: pathStr, children: [], panel: null, gap: null, align: null, same: null, grow: false,
      insets: [], insetsOf: null, gridCols: null, gridRows: null, synthetic: false,
      baseW: 0, baseH: 0, natW: 0, natH: 0,
    };
    ctx.nodesById.set(id, node);
    ctx.nodeList.push(node);

    // panel
    if (raw.panel !== undefined && raw.panel !== null && raw.panel !== false) {
      if (raw.panel === true) node.panel = { title: null, tone: "neutral" };
      else if (typeof raw.panel === "string") fail([`${file}:${loc.findKey("panel")}: panel of "${id}" must be {"title": "text", "tone": "blue"} — write the title as the "title" field`]);
      else if (!isPlainObject(raw.panel)) fail([`${file}:${loc.findKey("panel")}: panel of "${id}" must be {"title": "text", "tone": "blue"}`]);
      else {
        unknownField(raw.panel, ["title", "tone", "ground"], loc, file, `panel "${id}"`);
        const title = raw.panel.title ?? null;
        if (title !== null && typeof title !== "string") fail([`${file}:${loc.findKey("title")}: panel "${id}" title must be a string or null`]);
        const tone = raw.panel.tone ?? "neutral";
        if (!TONES.includes(tone) && !hexColor(tone)) fail([`${file}:${loc.findKey("tone")}: panel "${id}" tone "${tone}" is not known (tones: ${TONES.join(", ")})`]);
        node.panel = { title: title === "" ? null : title, tone, ground: raw.panel.ground ?? null };
      }
    }
    if (raw.gap !== undefined) {
      const g = Number(raw.gap);
      if (!Number.isFinite(g) || g < 0) fail([`${file}:${loc.findKey("gap")}: group "${id}" gap must be a number >= 0`]);
      node.gap = g;
    }
    if (raw.align !== undefined) {
      const a = raw.align;
      if (!["start", "center", "end", "stretch"].includes(a)) fail([`${file}:${loc.findKey("align")}: group "${id}" align "${a}" is not known (start, center, end, stretch)`]);
      node.align = a;
    }
    if (raw.same !== undefined) {
      if (!["width", "height"].includes(raw.same)) fail([`${file}:${loc.findKey("same")}: group "${id}" same "${raw.same}" is not known (width, height)`]);
      node.same = raw.same;
    }
    if ((raw.cols !== undefined || raw.rows !== undefined) && gk !== "grid") fail([`${file}:${loc.findKey(raw.cols !== undefined ? "cols" : "rows")}: cols/rows belong to a "grid", not to "${gk}"`]);
    // children
    raw[gk].forEach((childRaw, i) => {
      const child = buildNode(childRaw, loc, file, ctx, `${pathStr}.${gk}[${i}]`);
      node.children.push(child);
    });
    if (gk === "grid") {
      const n = node.children.length;
      let cols, rows;
      if (raw.cols !== undefined) { cols = Number(raw.cols); if (!Number.isInteger(cols) || cols < 1) fail([`${file}:${loc.findKey("cols")}: grid "${id}" cols must be an integer >= 1`]); }
      if (raw.rows !== undefined) { rows = Number(raw.rows); if (!Number.isInteger(rows) || rows < 1) fail([`${file}:${loc.findKey("rows")}: grid "${id}" rows must be an integer >= 1`]); }
      if (cols && rows && cols * rows < n) fail([`${file}:${loc.findKey("cols")}: grid "${id}" has ${n} children but ${cols}x${rows}=${cols * rows} cells: increase cols or rows, or remove the extra child`]);
      if (!cols && rows) cols = Math.ceil(n / rows);
      if (!cols && !rows) cols = Math.ceil(Math.sqrt(n));
      if (!rows) rows = Math.ceil(n / cols);
      node.gridCols = cols; node.gridRows = rows;
    }
    // grow
    if (raw.grow !== undefined && raw.grow !== false && raw.grow !== null) {
      const childIds = node.children.map(c => c.id);
      const g = raw.grow;
      if (g === true || g === "even" || g === "all") node.grow = "even";
      else if (g === "none") node.grow = "none";
      else if (typeof g === "string") {
        if (!childIds.includes(g)) fail([`${file}:${loc.findKey("grow")}: group "${id}" grow "${g}" is not one of its children (${childIds.join(", ")})`]);
        node.grow = { ids: [g] };
      } else if (Array.isArray(g)) {
        if (!g.length) fail([`${file}:${loc.findKey("grow")}: group "${id}" grow list is empty (use an id, true, "even", or leave it out)`]);
        for (const x of g) if (typeof x !== "string" || !childIds.includes(x)) fail([`${file}:${loc.findKey("grow")}: group "${id}" grow id "${x}" is not one of its children (${childIds.join(", ")})`]);
        node.grow = { ids: [...g] };
      } else fail([`${file}:${loc.findKey("grow")}: group "${id}" grow must be true, "even", "all", a child id, or a list of child ids`]);
      if (gk === "grid" && typeof node.grow === "object") fail([`${file}:${loc.findKey("grow")}: grid "${id}" grow accepts only true/"even"/"all"; make a row or column if one box should grow`]);
    }
    return node;
  }
  node.idLine = idLine;
  ctx.nodesById.set(id, node);
  ctx.nodeList.push(node);
  return node;
}

function splitEndp(value, loc, file, what, arrowPath, ctx) {
  const line = loc.find(value);
  const at = `${file}:${line}`;
  if (typeof value !== "string" || !value) fail([`${at}: ${arrowPath} ${what} needs "box.port", e.g. "encoder.right"`]);
  const dot = value.indexOf(".");
  if (dot <= 0 || dot === value.length - 1 || value.indexOf(".", dot + 1) >= 0) fail([`${at}: ${arrowPath} ${what} "${value}" is not box.port: write exactly one dot, e.g. "encoder.right" or "encoder.top"`]);
  const id = value.slice(0, dot), port = value.slice(dot + 1);
  if (!/^[A-Za-z0-9_-]+(@\d+(\/\d+)?)?$/.test(port)) fail([`${at}: ${arrowPath} ${what} "${value}": port "${port}" is not allowed (letters, digits, "-" and "_" only; example encoder.right)`]);
  const node = ctx.nodesById.get(id);
  if (!node) {
    const names = ctx.nodeList.filter(n => n.kind === "part" || (n.kind === "group" && n.panel)).map(n => n.id);
    fail([`${at}: ${arrowPath} ${what} "${value}" names box "${id}" which does not exist (boxes: ${shortList(names)})`]);
  }
  if (node.kind === "group" && !node.panel) fail([`${at}: ${arrowPath} ${what} "${value}": "${id}" is a layout group without a panel, so it has no box or ports; attach to a part id, or give the group a "panel"`]);
  return { id, port, line };
}

function normalizeConnector(raw, loc, file, ctx, kind, label) {
  if (!isPlainObject(raw)) fail([`${file}:${loc.findKey(label)}: each ${kind} entry must be an object with "from" and "to"`]);
  unknownField(raw, ["from", "to", "style", "heads", "label", "weight", "colour", "via"], loc, file, `${kind} ${label}`);
  const from = splitEndp(raw.from, loc, file, "from", label, ctx);
  const to = splitEndp(raw.to, loc, file, "to", label, ctx);
  let style = raw.style ?? "solid";
  if (!["solid", "dashed", "dotted"].includes(style)) fail([`${file}:${loc.find(raw.style ?? "solid")}: ${label} style "${style}" is not known (solid, dashed, dotted)`]);
  let heads = raw.heads ?? (kind === "zoom" ? "none" : "end");
  if (!["end", "start", "both", "none"].includes(heads)) fail([`${file}:${loc.find(raw.heads ?? heads)}: ${label} heads "${heads}" is not known (end, start, both, none)`]);
  let weight = raw.weight ?? "side";
  if (!["main", "side"].includes(weight)) fail([`${file}:${loc.find(raw.weight ?? weight)}: ${label} weight "${weight}" is not known (main, side)`]);
  let text = raw.label ?? null;
  if (text !== null && typeof text !== "string") fail([`${file}:${loc.find(raw.label ?? "label")}: ${label} label must be a string or null`]);
  if (text === "" ) text = null;
  const via = raw.via ?? null;
  if (via !== null && !["above", "below", "left", "right"].includes(via)) fail([`${file}:${loc.find(raw.via)}: ${label} via "${via}" is not known (above, below, left, right: the edge along which the way runs back)`]);
  return { kind, fromBox: from.id, fromPort: from.port, toBox: to.id, toPort: to.port,
    style, heads, weight, via, label: text, colour: raw.colour ?? null, locFrom: from.line, locTo: to.line, locEntry: loc.findKey("from", 0) };
}

function normalizeAlign(raw, loc, file, ctx) {
  if (raw === undefined || raw === null) return [];
  const groups = [];
  if (isPlainObject(raw)) {
    unknownField(raw, ["ids", "list"], loc, file, "align");
    const arr = raw.ids ?? raw.list;
    if (!Array.isArray(arr)) fail([`${file}:${loc.findKey("align")}: align needs a list of ids, e.g. ["encoder", "decoder"] or [["a","b"],["c","d"]]`]);
    if (arr.length && arr.every(x => typeof x === "string")) groups.push(arr);
    else if (arr.length && arr.every(Array.isArray)) groups.push(...arr);
    else fail([`${file}:${loc.findKey("align")}: align must be ids or lists of ids`]);
  } else if (Array.isArray(raw)) {
    if (!raw.length) return [];
    if (raw.every(x => typeof x === "string")) groups.push(raw);
    else if (raw.every(Array.isArray)) groups.push(...raw);
    else fail([`${file}:${loc.findKey("align")}: align must be ["a","b"] (one line) or [["a","b"],["c","d"]] (several lines of ids)`]);
  } else fail([`${file}:${loc.findKey("align")}: align must be a list or { ids: [...] }`]);
  const out = [];
  for (const g of groups) {
    if (!Array.isArray(g) || g.length < 2 || !g.every(x => typeof x === "string")) fail([`${file}:${loc.findKey("align")}: each align line needs at least two ids, e.g. ["encoder","decoder"]`]);
    if (new Set(g).size !== g.length) fail([`${file}:${loc.findKey("align")}: align line lists the same id twice (${g.join(", ")})`]);
    for (const id of g) {
      const n = ctx.nodesById.get(id);
      if (!n) fail([`${file}:${loc.find(id)}: align names "${id}" which does not exist`]);
      if (n.kind !== "part") fail([`${file}:${loc.find(id)}: align names "${id}", which is a ${n.kind === "group" ? "group" : n.kind}; align works on single boxes (part ids) — list the cards inside a group instead`]);
    }
    out.push({ ids: g, line: loc.find(g[0]) });
  }
  return out;
}

function buildInset(raw, loc, file, ctx) {
  if (!isPlainObject(raw)) fail([`${file}:${loc.findKey("inset")}: each inset entry must be {"node": {...}, "into": "panel-id", "corner": "bottom-right"}`]);
  unknownField(raw, ["node", "group", "into", "corner", "margin"], loc, file, "inset");
  const nodeRaw = raw.node ?? raw.group;
  if (!isPlainObject(nodeRaw)) fail([`${file}:${loc.findKey("node")}: inset needs "node": a node object (a group with panel) to float at a corner`]);
  if (typeof raw.into !== "string" || !ctx.nodesById.has(raw.into)) fail([`${file}:${loc.find(raw.into ?? "into")}: inset "into" "${raw.into}" is not a node id in the figure`]);
  const host = ctx.nodesById.get(raw.into);
  if (host.kind !== "group") fail([`${file}:${loc.find(raw.into)}: inset "into" "${host.id}" is a part; an inset floats at a corner of a group (a panel or a row/column container), not a single box — put the inset into the panel that holds "${host.id}"`]);
  const corner = raw.corner ?? "bottom-right";
  if (!CORNERS.includes(corner)) fail([`${file}:${loc.find(raw.corner ?? "corner")}: inset corner "${corner}" is not known (${CORNERS.join(", ")})`]);
  let margin = 15.5;
  if (raw.margin !== undefined) {
    margin = Number(raw.margin);
    if (!Number.isFinite(margin) || margin < 0) fail([`${file}:${loc.findKey("margin")}: inset margin must be a number >= 0`]);
  }
  const node = buildNode(nodeRaw, loc, file, ctx, `inset(${raw.into})`);
  node.insetOf = host.id;
  node.insetCorner = corner;
  node.insetMargin = margin;
  host.insets.push({ node, corner, margin, line: loc.find(node.id) });
  return { node, hostId: host.id, corner, margin };
}

function buildLegend(raw, loc, file, ctx, style) {
  if (raw === undefined || raw === null) return { node: null, place: null };
  if (!isPlainObject(raw)) fail([`${file}:${loc.findKey("legend")}: legend must be one object, e.g. {"items": [...]}`]);
  const place = raw.place ?? "bottom";
  if (!["bottom", "top"].includes(place)) fail([`${file}:${loc.findKey("place")}: legend place "${place}" is not known (bottom, top)`]);
  const copy = { ...raw };
  delete copy.place;
  let nodeRaw;
  if (copy.part !== undefined) {
    if (copy.part !== "legend") fail([`${file}:${loc.find(copy.part)}: legend uses part "legend", not "${copy.part}"`]);
    if (copy.id === undefined) copy.id = "legend";
    nodeRaw = copy;
  } else {
    nodeRaw = { id: copy.id ?? "legend", part: "legend", ...copy };
  }
  const node = buildNode(nodeRaw, loc, file, ctx, "legend");
  if (node.kind !== "part") fail([`${file}:${loc.find(node.id)}: legend must be a part node {"id":"legend","part":"legend",...}; not a group`]);
  return { node, place };
}

export async function parseFigure(source, file, auto = 1) {
  const loc = new Locator(source, file);
  const raw = await parseSource(source, file);
  if (!isPlainObject(raw)) fail([`${file}: the figure must be an object at the top`]);
  for (const k of Object.keys(raw)) {
    if (!TOP_KEYS.includes(k)) fail([`${file}:${loc.findKey(k)}: top-level field "${k}" is not known (allowed: ${TOP_KEYS.join(", ")})`]);
  }
  const { W, H } = parseSize(raw.size, loc, file);
  const minPx = 8 * Math.max(W, H) / 396;
  const style = await resolveStyle(raw.style, loc, file, minPx, auto);
  // a colour written as "#rrggbb" is a tone in every part: its line in this colour, its ground in a light tint of it
  const { mix } = await import(pathToFileURL(path.join(KIT_ROOT, "parts", "_words.mjs")).href);
  for (const h of new Set(source.match(/#[0-9a-fA-F]{6}\b/g) ?? [])) style.colours[h] ??= { fill: mix(h, "#ffffff", 0.86), stroke: h };
  if (!isPlainObject(raw.root)) fail([`${file}:${loc.findKey("root")}: "root" is missing: write the top node object`]);

  const ctx = { nodesById: new Map(), nodeList: [], file, loc, style };
  const root = buildNode(raw.root, loc, file, ctx, "root");

  const insetEntries = [];
  if (raw.inset !== undefined && raw.inset !== null) {
    const list = Array.isArray(raw.inset) ? raw.inset : [raw.inset];
    for (const entryRaw of list) insetEntries.push(buildInset(entryRaw, loc, file, ctx));
  }

  const legend = buildLegend(raw.legend, loc, file, ctx, style);

  const alignGroups = normalizeAlign(raw.align, loc, file, ctx);

  const connectors = [];
  const arrowsRaw = raw.arrows ?? [];
  if (!Array.isArray(arrowsRaw)) fail([`${file}:${loc.findKey("arrows")}: "arrows" must be a list of {from, to, style, heads, label, weight}`]);
  arrowsRaw.forEach((a, i) => connectors.push(normalizeConnector(a, loc, file, ctx, "arrow", `arrows[${i}]`)));
  const zoomsRaw = raw.zoom ?? [];
  const zoomList = Array.isArray(zoomsRaw) ? zoomsRaw : [zoomsRaw];
  zoomList.forEach((z, i) => connectors.push(normalizeConnector(z, loc, file, ctx, "zoom", `zoom[${i}]`)));

  return {
    file, loc, W, H, minPx, style, margin: style.margin,
    root, nodesById: ctx.nodesById, nodeList: ctx.nodeList,
    arrows: connectors, insetEntries, alignGroups,
    legendNode: legend.node, legendPlace: legend.place,
  };
}
