// Small helpers shared by the compiler.
export class KitError extends Error {
  constructor(lines) {
    const arr = Array.isArray(lines) ? lines.map(String) : [String(lines)];
    super(arr.join("\n"));
    this.lines = arr;
  }
}

export function fail(lines) {
  throw new KitError(lines);
}

export function isPlainObject(x) {
  return x !== null && typeof x === "object" && !Array.isArray(x);
}

export function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function r(n, d = 2) {
  const f = 10 ** d;
  return Math.round(n * f) / f;
}

export function hexColor(s) {
  return typeof s === "string" && /^#[0-9a-fA-F]{6}$/.test(s);
}

export function lineOfOffset(source, offset) {
  let line = 1;
  const end = Math.max(0, Math.min(offset, source.length));
  for (let i = 0; i < end; i++) if (source.charCodeAt(i) === 10) line++;
  return line;
}

export class Locator {
  constructor(source, file) {
    this.source = source;
    this.file = file;
    this.lines = source.split(/\r?\n/);
  }
  // nth occurrence of a token, word-boundary-ish (letters/digits/_ do not touch it).
  find(tok, nth = 0) {
    const t = String(tok);
    const escT = t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const re = new RegExp(`(?<![A-Za-z0-9_])${escT}(?![A-Za-z0-9_])`, "g");
    let m, i = 0;
    while ((m = re.exec(this.source)) !== null) {
      if (i === nth) return lineOfOffset(this.source, m.index);
      i++;
    }
    const plain = this.source.indexOf(t);
    if (plain >= 0) return lineOfOffset(this.source, plain);
    return 1;
  }
  // nth occurrence of a mapping key: key followed by ':' (JSON quotes optional).
  findKey(key, nth = 0) {
    const k = String(key);
    const escK = k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const re = new RegExp(`(?<![A-Za-z0-9_-])(?:"|')?${escK}(?:"|')?\\s*:`, "g");
    let m, i = 0;
    while ((m = re.exec(this.source)) !== null) {
      if (i === nth) return lineOfOffset(this.source, m.index);
      i++;
    }
    return this.find(k, nth);
  }
  where(tok, nth = 0, useKey = false) {
    const line = useKey ? this.findKey(tok, nth) : this.find(tok, nth);
    return `${this.file}:${line}`;
  }
  lineText(line) {
    return (this.lines[line - 1] ?? "").trim().slice(0, 140);
  }
}

export function oneLine(s) {
  return String(s).replace(/\s+/g, " ").trim();
}

export function shortList(arr, n = 6) {
  const a = arr.map(String);
  return a.length <= n ? a.join(", ") : a.slice(0, n).join(", ") + ", ... (" + a.length + " total)";
}
