// style.mjs: four paper palettes for the kit parts, with README-compatible defaults.
//
// Each palette keeps >= 4.5:1 contrast for text on panel and card (WCAG sRGB luminance);
// muted, accent and all three text sizes are checked in proof/kit-parts/test.mjs.
// Soft shadows are an option only: style.shadow.enabled is false by rule; parts draw
// layered translucent rounded rectangles (no SVG filter, no gradient) when it is true.

const BASE = {
  font: "Inter",
  panel_title_px: 49,
  box_title_px: 44,
  body_px: 42,
  label_px: 42,
  small_px: 36,
  border_px: 4,
  connector_px: 5,
  main_px: 8,
  radius: 16,
  padding: 28,
  gap: 50,
  panel_gap: 60,
  arrowhead_px: 26,
  shadow: { enabled: false, dy: 6, opacity: 0.1 },
};

const make = (name, ground, border, box, boxBorder, connector, text, muted, accent, accentFill, tones) => {
  const colours = {
    text, muted, connector,
    panel_ground: ground, panel_border: border,
    box, box_border: boxBorder,
    blue: tones.blue, teal: tones.teal, amber: tones.amber,
    purple: tones.purple, red: tones.red,
  };
  return {
    ...BASE,
    name,
    palette: {
      name,
      panel: ground,
      card: box,
      line: connector,
      accent: accent,
      accentFill: accentFill,
      text,
      muted,
    },
    // Aliases used by the palette wording in the brief.
    panel: ground, card: box, line: connector, accent, accentFill, text, muted,
    colours,
    shadow: { ...BASE.shadow },
  };
};

export const quietBlue = make(
  "quiet-blue", "#EEF2F7", "#C9D2DF", "#FFFFFF", "#BAC4D1", "#5F6B7A", "#1F2933", "#52606D",
  "#2B5F8C", "#E1EAF4", {
    blue: { fill: "#E1EAF4", stroke: "#2B5F8C" },
    teal: { fill: "#E1F2EE", stroke: "#1C6F65" },
    amber: { fill: "#FDF1DC", stroke: "#A15610" },
    purple: { fill: "#F0EBF8", stroke: "#7A5AA6" },
    red: { fill: "#FBEAEA", stroke: "#C2453D" },
  },
);

// the five colours of the usual colour-blind safe set, for prompts that name them
export const colorblind = make(
  "colorblind", "#F4F6F8", "#CBD2D9", "#FFFFFF", "#949494", "#4A4A4A", "#1A1A1A", "#4A4A4A",
  "#0173B2", "#DCEBF5", {
    blue: { fill: "#DCEBF5", stroke: "#0173B2" },
    teal: { fill: "#DAF0E9", stroke: "#029E73" },
    amber: { fill: "#FBEEDB", stroke: "#DE8F05" },
    purple: { fill: "#F8ECF6", stroke: "#CC78BC" },
    red: { fill: "#F9E3DA", stroke: "#D55E00" },
  },
);

export const warm = make(
  "warm", "#FBF5EF", "#E4D7C3", "#FFFFFF", "#D8CCBB", "#8A7E70", "#23201C", "#665C53",
  "#A15610", "#FCEBDA", {
    blue: { fill: "#EBEEF5", stroke: "#3B6FB6" },
    teal: { fill: "#E2EFEB", stroke: "#2A6F62" },
    amber: { fill: "#FCEBDA", stroke: "#A15610" },
    purple: { fill: "#F1E9E9", stroke: "#7A5AA6" },
    red: { fill: "#FBE5DC", stroke: "#B83C34" },
  },
);

export const green = make(
  "green", "#EEF5EF", "#D4E1D7", "#FFFFFF", "#C7D7CE", "#6F8075", "#162A23", "#42625A",
  "#1C6F65", "#DFF0E8", {
    blue: { fill: "#E3ECF6", stroke: "#2F6FBD" },
    teal: { fill: "#DFF0E8", stroke: "#1C6F65" },
    amber: { fill: "#F3EBD6", stroke: "#A15610" },
    purple: { fill: "#E8E4F2", stroke: "#6A4B92" },
    red: { fill: "#FBEAE6", stroke: "#C2453D" },
  },
);

// Grey with ONE accent: blue #0072B2 (Okabe-Ito). Other tones are muted grey tints.
export const grey = make(
  "grey-accent", "#F2F4F6", "#D7DBE1", "#FFFFFF", "#C7CCD3", "#6B747D", "#232A32", "#5A6471",
  "#0072B2", "#E7F0F8", {
    blue: { fill: "#E7F0F8", stroke: "#0072B2" },
    teal: { fill: "#EAF2F1", stroke: "#5E7C78" },
    amber: { fill: "#F3EFE8", stroke: "#8A7A66" },
    purple: { fill: "#EFEDF4", stroke: "#6F677D" },
    red: { fill: "#F3EAE9", stroke: "#8C6A66" },
  },
);

export const palettes = { colorblind, quietBlue, warm, green, grey };
export const PALETTES = palettes;

export function styleFor(name = "quietBlue", overrides = {}) {
  const base = palettes[name] ?? palettes.quietBlue;
  const s = { ...base, colours: { ...base.colours }, palette: { ...base.palette }, shadow: { ...base.shadow } };
  for (const [k, v] of Object.entries(overrides ?? {})) {
    if (k === "colours") s.colours = { ...s.colours, ...(v ?? {}) };
    else if (k === "shadow") s.shadow = { ...s.shadow, ...(v ?? {}) };
    else s[k] = v;
  }
  s.panel = s.colours.panel_ground;
  s.card = s.colours.box;
  s.line = s.colours.connector;
  s.text = s.colours.text;
  s.muted = s.colours.muted;
  s.accent = s.colours.blue.stroke;
  s.accentFill = s.colours.blue.fill;
  return s;
}

export function withShadow(style, enabled = true) {
  const s = styleFor(style.name ?? "quietBlue", style ?? {});
  s.shadow = { ...(style.shadow ?? BASE.shadow), enabled };
  return s;
}

export const defaultStyle = styleFor("quietBlue");

export function contrast(a, b) {
  const lum = h => {
    const x = String(h).replace("#", "");
    const ch = [0, 2, 4].map(i => parseInt(x.slice(i, i + 2), 16) / 255);
    const lin = c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    const [r, g, bl] = ch.map(lin);
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [l1, l2] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (l1 + 0.05) / (l2 + 0.05);
}
