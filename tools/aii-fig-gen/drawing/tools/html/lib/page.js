// Runs inside the page of the html set: maths, drawn parts, forms, arrows. The scene reader waits for window.figureReady.
window.figureReady = (async () => {
  const NS = "http://www.w3.org/2000/svg";
  const figure = document.querySelector("#figure");
  if (!figure) return;
  const make = (name, marks, up) => { const e = document.createElementNS(NS, name); for (const k in marks) e.setAttribute(k, marks[k]); if (up) up.append(e); return e; };
  const css = (el, name) => getComputedStyle(el).getPropertyValue(name).trim();
  const fonts = async () => {
    const used = new Set();
    for (const el of figure.querySelectorAll("*")) { const s = getComputedStyle(el); used.add(`${s.fontStyle} ${s.fontWeight} 20px ${s.fontFamily}`); }
    await Promise.all([...used].map((f) => document.fonts.load(f).catch(() => null)));
    await document.fonts.ready;
  };
  // \( ... \) and \[ ... \]; a dollar sign stays a dollar sign
  if (window.renderMathInElement) window.renderMathInElement(figure, { delimiters: [{ left: "\\(", right: "\\)", display: false }, { left: "\\[", right: "\\]", display: true }], throwOnError: true });

  // <x-heat rows=".9 .2 .1; .3 .8 .1" cell="44" gap="4">   one tone in steps; values 0 to 1
  for (const el of figure.querySelectorAll("x-heat")) {
    const rows = (el.getAttribute("rows") || "").split(";").map((r) => r.trim().split(/[\s,]+/).map(Number)).filter((r) => r.length && !r.some(isNaN));
    const cell = Number(el.getAttribute("cell") || 44), gap = Number(el.getAttribute("gap") || 4), wide = Math.max(...rows.map((r) => r.length));
    const svg = make("svg", { width: wide * cell - gap, height: rows.length * cell - gap }, el);
    rows.forEach((r, i) => r.forEach((v, j) => make("rect", { x: j * cell, y: i * cell, width: cell - gap, height: cell - gap, rx: 4, fill: `color-mix(in srgb, ${css(el, "--line")} ${Math.round(8 + 84 * v)}%, white)` }, svg)));
  }
  // <x-slabs n="4" w="220" h="140" shift="18">   layers of a network, one behind the other, the nearest at the lower left
  for (const el of figure.querySelectorAll("x-slabs")) {
    const n = Number(el.getAttribute("n") || 4), w = Number(el.getAttribute("w") || 220), h = Number(el.getAttribute("h") || 140), s = Number(el.getAttribute("shift") || 18);
    const svg = make("svg", { width: w + (n - 1) * s + 4, height: h + (n - 1) * s + 4 }, el);
    for (let i = n - 1; i >= 0; i--) make("rect", { x: 2 + i * s, y: 2 + (n - 1 - i) * s, width: w, height: h, rx: 10, fill: css(el, "--fill"), stroke: css(el, "--line"), "stroke-width": 3 }, svg);
  }
  // <x-bars values=".1 .6 .2 .1" w="200" h="110" on="2">   bars on one line, number "on" strong
  for (const el of figure.querySelectorAll("x-bars")) {
    const v = (el.getAttribute("values") || "").trim().split(/[\s,]+/).map(Number), w = Number(el.getAttribute("w") || 200), h = Number(el.getAttribute("h") || 110), on = Number(el.getAttribute("on") || 0);
    const svg = make("svg", { width: w, height: h + 4 }, el), step = w / v.length, top = Math.max(...v);
    v.forEach((x, i) => make("rect", { x: i * step + step * .14, y: h - h * x / top, width: step * .72, height: h * x / top, rx: 4, fill: css(el, "--line"), "fill-opacity": i + 1 === on ? 1 : .38 }, svg));
    make("line", { x1: 0, x2: w, y1: h + 1, y2: h + 1, stroke: css(el, "--line"), "stroke-width": 3 }, svg);
  }
  await fonts();
  // class "choice": a diamond; class "drum": a cylinder. Drawn in the size that the box has.
  for (const el of figure.querySelectorAll(".choice, .drum")) {
    const w = el.offsetWidth, h = el.offsetHeight, look = { fill: el.classList.contains("tint") ? css(el, "--fill") : "#fff", stroke: css(el, "--line"), "stroke-width": 4, "stroke-linejoin": "round" };
    const svg = make("svg", { class: "shape", viewBox: `0 0 ${w} ${h}` });
    el.style.background = "none"; el.style.borderColor = "transparent"; el.prepend(svg);
    if (el.classList.contains("choice")) make("path", { d: `M${w / 2},3 L${w - 3},${h / 2} L${w / 2},${h - 3} L3,${h / 2} Z`, ...look }, svg);
    else {
      const r = Math.min(26, h / 6);
      make("path", { d: `M2,${r + 2} V${h - r - 2} A${w / 2 - 2},${r} 0 0 0 ${w - 2},${h - r - 2} V${r + 2}`, ...look }, svg);
      make("ellipse", { cx: w / 2, cy: r + 2, rx: w / 2 - 2, ry: r, ...look }, svg);
    }
  }
  // the arrows, with their ways found by the render program
  const ways = document.querySelector("template#figure-arrows");
  if (ways) {
    figure.append(ways.content.cloneNode(true));
    const over = figure.lastElementChild;
    for (const r of over.querySelectorAll("rect[data-ground]")) { // the ground behind the words of an arrow is that of the box below it
      const b = r.getBoundingClientRect();
      const ground = (x, y) => {
        const e = document.elementsFromPoint(x, y).find((e) => !over.contains(e) && e !== over && !(e instanceof SVGElement) && !/^(rgba\(.*, 0\)|transparent)$/.test(getComputedStyle(e).backgroundColor));
        return e ? getComputedStyle(e).backgroundColor : "#fff";
      };
      const all = new Set([[b.x + b.width / 2, b.y + b.height / 2], [b.x, b.y], [b.right, b.y], [b.x, b.bottom], [b.right, b.bottom]].map(([x, y]) => ground(x, y)));
      if (all.size === 1) r.setAttribute("fill", [...all][0]); else r.remove(); // over two grounds the words stand without one
    }
    await fonts();
  }
})();
