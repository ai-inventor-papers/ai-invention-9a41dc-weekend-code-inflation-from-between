"""Pieces of a figure: draw a part with its own tool, put it in as vector, join its scene."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pymupdf

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(os.environ.get("FIG_TOOLS") or ROOT / "tools").resolve()
H = (
    Path(
        os.environ.get("AMG_LLM_TO_IMAGE_HOME")
        or (
            Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "amg-llm-to-image"
        )
    )
    .expanduser()
    .resolve()
)
NODE = H / "node-26.12.1/bin/node"
PYBIN = H / "python-3.12/bin/python"
SCENE_BROWSER = Path(__file__).resolve().parent / "scene_browser.mjs"
NS = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
MAIN = (
    ("figure.svg", "svg"),
    ("figure.html", "html"),
    ("figure.tex", "tikz"),
    ("figure.d2", "d2"),
    ("figure.json", "kit"),
    ("figure.yaml", "kit"),
)
PICS = ("picture.svg", "picture.pdf", "picture.png")
DATA_ATTRS = {
    "box",
    "kind",
    "parent",
    "from",
    "to",
    "heads",
    "ports",
    "style",
    "label",
    "colour",
    "width",
    "round",
    "of",
    "id",
    "role",
    "skip",
    "ground",
    "bend-penalty",
    "drawn-heads",
}
ET.register_namespace("", NS)


class PiecesError(Exception):
    pass


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def fmt(v: float) -> str:
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def source_kind(src: Path) -> tuple[str, str] | None:
    """(tool, main file name) of a figure folder."""
    for file, tool in MAIN:
        if (src / file).exists():
            return tool, file
    return None


def main_source(src: Path) -> tuple[str, str, str] | None:
    """(tool, main file name, text) of a figure folder."""
    for file, tool in MAIN:
        if (src / file).exists():
            return tool, file, (src / file).read_text(encoding="utf-8")
    return None


def piece_kind(folder: Path) -> str:
    """tool for a piece source file, or picture.<ext> for a ready picture."""
    for file, tool in MAIN:
        if (folder / file).exists():
            return tool
    for pic in PICS:
        if (folder / pic).exists():
            return pic
    raise PiecesError(
        f"no figure.svg, .html, .tex, .d2, .json or picture.svg/.pdf/.png in {folder}"
    )


ATTR_RE = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def tag_attrs(tag: str) -> dict[str, str]:
    return {k: html.unescape(a if a is not None else b) for k, a, b in ATTR_RE.findall(tag)}


def discover(tool: str, text: str) -> list[dict]:
    """The piece placeholders of the main source."""
    tag = "g" if tool == "svg" else "div" if tool == "html" else None
    if tag is None:
        return []
    pat = re.compile(rf"""<{tag}\b(?:[^>"']|"[^"]*"|'[^']*')*?>""", re.I)
    found = []
    seen = set()
    for m in pat.finditer(text):
        a = tag_attrs(m.group(0))
        if "data-piece" not in a or "data-piece-embedded" in a:
            continue
        name = a.get("data-piece", "")
        if not NAME_RE.fullmatch(name):
            raise PiecesError(
                f'piece name "{name}" must use letters, digits, _ and - and start with a letter or _'
            )
        close = re.search(rf"""</{tag}\s*>""", text[m.end() :], re.I)
        if close is None or text[m.end() : m.end() + close.start()].strip():
            raise PiecesError(
                f'piece "{name}": the placeholder must be one empty <{tag} ...></{tag}>'
            )
        if name in seen:
            raise PiecesError(f'piece "{name}" stands twice in {tag} source')
        seen.add(name)
        if tool == "svg":
            for k in ("data-x", "data-y", "data-width"):
                if k not in a:
                    raise PiecesError(f'piece "{name}" needs data-x, data-y and data-width')
            try:
                vals = [float(a[k]) for k in ("data-x", "data-y", "data-width")]
            except ValueError:
                raise PiecesError(
                    f'piece "{name}": data-x, data-y and data-width must be numbers'
                ) from None
            if vals[2] <= 0:
                raise PiecesError(f'piece "{name}": data-width must be over 0')
        else:
            style = a.get("style", "")
            wm = re.search(r"(?:^|;)\s*width\s*:\s*([0-9.]+)\s*(?:px)?\s*(?:;|$)", style)
            hm = re.search(r"(?:^|;)\s*height\s*:\s*([0-9.]+)\s*(?:px)?\s*(?:;|$)", style)
            if not wm or not hm or float(wm.group(1)) <= 0 or float(hm.group(1)) <= 0:
                raise PiecesError(
                    f'piece "{name}": style needs width:..;height:.. with positive numbers'
                )
        end = m.end() + close.end()
        found.append({"name": name, "attrs": a, "start": m.start(), "end": end})
    return found


def piece_sig(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.name in (".measure.html", ".figure.html"):
            continue
        rel = p.relative_to(folder).as_posix()
        h.update(rel.encode())
        h.update(b"\0")
        h.update(p.read_bytes())
    return h.hexdigest()


def _read_meta(out: Path) -> dict | None:
    path = out / ".built.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def _write_meta(out: Path, meta: dict) -> None:
    (out / ".built.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


def _meta_ready(out: Path, meta: dict) -> bool:
    svg_file = meta.get("svg_file")
    return (out / "scene.json").is_file() and (not svg_file or (out / svg_file).is_file())


def _run(cmd: list[str], timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, check=False
    )


def _pdf_doc(pdf: Path) -> pymupdf.Document:
    import pymupdf

    try:
        doc = pymupdf.open(str(pdf))
    except Exception as e:
        raise PiecesError(f"PyMuPDF could not open {pdf.name}: {type(e).__name__}: {e}") from e
    if doc.page_count < 1:
        doc.close()
        raise PiecesError(f"{pdf.name} has no page")
    if doc.page_count > 1:
        count = doc.page_count
        doc.close()
        raise PiecesError(f"{pdf.name} has {count} pages; a ready picture is one page")
    return doc


def _pdf_svg_local(pdf: Path, out: Path) -> None:
    doc = _pdf_doc(pdf)
    try:
        svg = doc[0].get_svg_image(text_as_path=True)
    except Exception as e:
        raise PiecesError(
            f"PyMuPDF could not turn {pdf.name} into SVG: {type(e).__name__}: {e}"
        ) from e
    finally:
        doc.close()
    if not svg.strip():
        raise PiecesError(f"PyMuPDF wrote no SVG for {pdf.name}")
    out.write_text(svg, encoding="utf-8")


def _pdf_png_local(pdf: Path, png: Path, long: int = 2048) -> None:
    import pymupdf

    doc = _pdf_doc(pdf)
    try:
        page = doc[0]
        W, H = float(page.rect.width), float(page.rect.height)
        if W <= 0 or H <= 0:
            raise PiecesError(f"{pdf.name} has no page size")
        scale = long / max(W, H)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        pix.save(str(png))
    except PiecesError:
        raise
    except Exception as e:
        raise PiecesError(f"PyMuPDF could not draw {pdf.name}: {type(e).__name__}: {e}") from e
    finally:
        doc.close()
    if not png.is_file():
        raise PiecesError(f"PyMuPDF wrote no picture for {pdf.name}")
    if max(pix.width, pix.height) != long:
        from PIL import Image

        im = Image.open(png).convert("RGB")
        k = long / max(im.size)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.Resampling.LANCZOS)
        im.save(png)


def _pdf_to_svg(pdf: Path, out: Path) -> None:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        if not PYBIN.is_file():
            raise PiecesError(
                "PyMuPDF is missing and AMG_LLM_TO_IMAGE_HOME has no python-3.12"
            ) from None
        r = _run([PYBIN, "-I", "-B", str(Path(__file__).resolve()), "pdf-svg", pdf, out], 120)
        if r.returncode or not out.is_file() or out.stat().st_size == 0:
            raise PiecesError(
                f"PyMuPDF could not turn {pdf.name} into SVG: {(r.stderr or r.stdout).strip()[-600:]}"
            ) from None
        return
    _pdf_svg_local(pdf, out)


def _pdf_png(pdf: Path, png: Path, long: int = 2048) -> None:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        if not PYBIN.is_file():
            raise PiecesError(
                "PyMuPDF is missing and AMG_LLM_TO_IMAGE_HOME has no python-3.12"
            ) from None
        r = _run(
            [PYBIN, "-I", "-B", str(Path(__file__).resolve()), "pdf-png", pdf, png, str(long)], 120
        )
        if r.returncode or not png.is_file():
            raise PiecesError(
                f"PyMuPDF could not draw {pdf.name}: {(r.stderr or r.stdout).strip()[-600:]}"
            ) from None
        return
    _pdf_png_local(pdf, png, long)


def _pdf_colour(value) -> str:
    if isinstance(value, (tuple, list)):
        vals = [float(v) for v in value]
        if len(vals) == 1:
            rgb = [vals[0]] * 3
        elif len(vals) >= 3:
            rgb = vals[:3]
        else:
            return "#000000"
        return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in rgb)
    if value is None:
        return "#000000"
    return "#000000"


def _pdf_font(name: str) -> str:
    name = (name or "").split("+", 1)[-1] if re.match(r"^[A-Z]{6}\+", name or "") else (name or "")
    return name.split(",")[0].strip() or "unknown"


def _pdf_scene_local(pdf: Path) -> dict:
    import pdfplumber

    try:
        with pdfplumber.open(str(pdf)) as doc:
            if not doc.pages:
                raise PiecesError(f"{pdf.name} has no page")
            if len(doc.pages) > 1:
                raise PiecesError(
                    f"{pdf.name} has {len(doc.pages)} pages; a ready picture is one page"
                )
            page = doc.pages[0]
            W, H = float(page.width), float(page.height)
            chars = []
            for c in page.chars:
                t = c.get("text") or ""
                x0, x1, top, bottom = (
                    float(c.get("x0", 0)),
                    float(c.get("x1", 0)),
                    float(c.get("top", 0)),
                    float(c.get("bottom", 0)),
                )
                size = float(c.get("size") or 10)
                if not t:
                    continue
                chars.append(
                    {
                        "text": t,
                        "x0": x0,
                        "x1": x1,
                        "top": top,
                        "bottom": bottom,
                        "size": max(size, 0.1),
                        "font": _pdf_font(c.get("fontname") or ""),
                        "colour": _pdf_colour(c.get("non_stroking_color")),
                        "mid": (top + bottom) / 2,
                    }
                )
    except PiecesError:
        raise
    except Exception as e:
        raise PiecesError(f"pdfplumber could not read {pdf.name}: {type(e).__name__}: {e}") from e

    # lines by their middle, then phrases by gaps inside a line
    lines: list[dict] = []
    for c in sorted(chars, key=lambda c: (c["top"], c["x0"])):
        placed = None
        for line in lines:
            if abs(line["mid"] - c["mid"]) <= 0.45 * max(line["size"], c["size"]):
                placed = line
                break
        if placed is None:
            placed = {"mid": c["mid"], "size": c["size"], "chars": []}
            lines.append(placed)
        placed["chars"].append(c)
        placed["size"] = max(placed["size"], c["size"])

    texts = []
    for line in lines:
        cs = sorted(line["chars"], key=lambda c: c["x0"])
        phrase: list[dict] = []
        prev = None

        def flush() -> None:
            nonlocal phrase, prev
            while phrase and not phrase[0]["text"].strip():
                phrase.pop(0)
            while phrase and not phrase[-1]["text"].strip():
                phrase.pop()
            if phrase:
                raw = "".join(c["text"] for c in phrase)
                text = re.sub(r"\s+", " ", raw).strip()
                if text:
                    counts, fonts, cols = {}, {}, {}
                    for c in phrase:
                        n = len(re.sub(r"\s", "", c["text"])) or 1
                        counts[c["size"]] = counts.get(c["size"], 0) + n
                        fonts[c["font"]] = fonts.get(c["font"], 0) + n
                        cols[c["colour"]] = cols.get(c["colour"], 0) + n
                    size = max(counts.items(), key=lambda kv: kv[1])[0]
                    font = max(fonts.items(), key=lambda kv: kv[1])[0]
                    colour = max(cols.items(), key=lambda kv: kv[1])[0]
                    x0 = min(c["x0"] for c in phrase)
                    x1 = max(c["x1"] for c in phrase)
                    top = min(c["top"] for c in phrase)
                    bottom = max(c["bottom"] for c in phrase)
                    box = [round(v, 1) for v in (x0, top, x1, bottom)]
                    texts.append(
                        {
                            "text": text,
                            "box": box,
                            "lines": [box],
                            "font_px": round(size, 1),
                            "font": font,
                            "in": "picture",
                            "role": "label",
                            "of": None,
                            "angle": 0,
                            "colour": colour,
                            "back": "#ffffff",
                        }
                    )
            phrase = []
            prev = None

        for c in cs:
            if prev is not None:
                gap = c["x0"] - prev["x1"]
                if gap > max(1.2 * max(c["size"], prev["size"]), 2.5):
                    flush()
            phrase.append(c)
            prev = c
        flush()

    texts.sort(key=lambda t: (t["box"][1], t["box"][0]))
    sw, sh = round(W, 1), round(H, 1)
    return {
        "skipped": [],
        "size": [sw, sh],
        "texts": texts,
        "boxes": [{"id": "picture", "box": [0, 0, sw, sh], "parent": None, "kind": "box"}],
        "arrows": [],
        "errors": [],
        "fonts_missing": [],
    }


def pdf_scene(pdf: Path) -> dict:
    try:
        import pdfplumber  # noqa: F401

        return _pdf_scene_local(pdf)
    except ImportError:
        if not PYBIN.is_file():
            raise PiecesError(
                "pdfplumber is missing and AMG_LLM_TO_IMAGE_HOME has no python-3.12"
            ) from None
        r = _run([PYBIN, "-I", "-B", str(Path(__file__).resolve()), "pdf-scene", pdf], 120)
        if r.returncode:
            raise PiecesError(
                f"could not read the text of {pdf.name}: {(r.stderr or r.stdout).strip()[-600:]}"
            ) from None
        try:
            return json.loads(r.stdout)
        except ValueError:
            raise PiecesError(
                f"could not read the text of {pdf.name}: bad answer from python"
            ) from None


def _png_size(png: Path) -> tuple[int, int]:
    head = png.read_bytes()[:32]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise PiecesError(f"{png.name} is not a PNG picture with a header size")
    w, h = struct.unpack(">II", head[16:24])
    if w <= 0 or h <= 0:
        raise PiecesError(f"{png.name} has no size")
    return int(w), int(h)


def _picture_scene(raw: dict) -> dict:
    scene = {
        k: raw.get(
            k,
            []
            if k in ("skipped", "texts", "boxes", "arrows", "pictures", "errors", "fonts_missing")
            else None,
        )
        for k in (
            "skipped",
            "size",
            "texts",
            "boxes",
            "arrows",
            "pictures",
            "errors",
            "fonts_missing",
        )
    }
    scene["size"] = list(raw.get("size") or [0, 0])
    boxes = [dict(b) for b in raw.get("boxes", []) if b.get("id") != "picture"]
    for b in boxes:
        if not b.get("parent"):
            b["parent"] = "picture"
    boxes = [
        {
            "id": "picture",
            "box": [0, 0, scene["size"][0], scene["size"][1]],
            "parent": None,
            "kind": "box",
        },
        *boxes,
    ]
    scene["boxes"] = boxes
    ids = {b["id"] for b in boxes}
    texts = []
    for t in raw.get("texts", []):
        tt = dict(t)
        if not tt.get("in") or tt["in"] not in ids:
            tt["in"] = "picture"
        texts.append(tt)
    scene["texts"] = texts
    scene["arrows"] = list(raw.get("arrows", []))
    scene["pictures"] = list(raw.get("pictures", []))
    scene["errors"] = list(raw.get("errors", []))
    scene["fonts_missing"] = list(raw.get("fonts_missing", []))
    return scene


def render_piece(name: str, pdir: Path, out: Path, tools_dir: Path | None = None) -> dict:
    tools_dir = tools_dir or TOOLS
    out.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    kind = piece_kind(pdir)
    sig = piece_sig(pdir)
    meta: dict = {"sig": sig, "tool": kind}
    if kind in ("svg", "html", "tikz", "d2", "kit"):
        renderer = tools_dir / kind / "bin/render"
        env = dict(os.environ)
        env["FIG_PIECES_DIR"] = str(out / "pieces")
        try:
            r = subprocess.run(
                [str(renderer), str(pdir), str(out)],
                capture_output=True,
                text=True,
                timeout=240,
                check=False,
                env=env,
            )
        except subprocess.TimeoutExpired:
            raise PiecesError(
                f"piece {name}: the {kind} renderer did not end in 240 seconds"
            ) from None
        if r.returncode:
            raise PiecesError(
                f"piece {name}: {((r.stderr or r.stdout).strip() or f'the renderer ended with code {r.returncode}')[-3000:]}"
            )
        if not (out / "figure.png").is_file() or not (out / "scene.json").is_file():
            raise PiecesError(
                f"piece {name}: the {kind} renderer wrote no figure.png or scene.json"
            )
        if kind in ("html", "tikz"):
            sfile = out / "vector.svg"
            _pdf_to_svg(out / "figure.pdf", sfile)
            meta["svg_file"] = "vector.svg"
        else:
            if not (out / "figure.svg").is_file():
                raise PiecesError(f"piece {name}: the {kind} renderer wrote no figure.svg")
            meta["svg_file"] = "figure.svg"
        scene = json.loads((out / "scene.json").read_text(encoding="utf-8"))
        meta["scene"] = scene.get("size")
    elif kind == "picture.svg":
        src = pdir / "picture.svg"
        _piece_scene_cmd(
            NODE, SCENE_BROWSER, src, out, pdir, 200, f"piece {name}: {src.name} did not draw"
        )
        raw = json.loads((out / "scene.json").read_text(encoding="utf-8"))
        scene = _picture_scene(raw)
        shutil.copyfile(src, out / "vector.svg")
        meta["svg_file"] = "vector.svg"
        meta["scene"] = scene.get("size")
    elif kind == "picture.pdf":
        src = pdir / "picture.pdf"
        _pdf_to_svg(src, out / "vector.svg")
        meta["svg_file"] = "vector.svg"
        _pdf_png(src, out / "figure.png", 2048)
        shutil.copyfile(src, out / "figure.pdf")
        scene = pdf_scene(src)
        meta["scene"] = scene.get("size")
    else:  # picture.png
        src = pdir / "picture.png"
        w, h = _png_size(src)
        scene = {
            "skipped": [],
            "size": [w, h],
            "texts": [],
            "boxes": [{"id": "picture", "box": [0, 0, w, h], "parent": None, "kind": "box"}],
            "arrows": [],
            "pictures": [{"name": "picture", "box": [0, 0, w, h], "pixels": [w, h]}],
            "errors": [],
            "fonts_missing": [],
        }
        shutil.copyfile(src, out / "figure.png")
        try:
            from PIL import Image

            im = Image.open(src).convert("RGB")
            im.save(out / "figure.pdf", "PDF")
        except Exception:
            pass
        meta["image_rel"] = f"pieces/{name}/picture.png"
        meta["scene"] = scene.get("size")
    (out / "scene.json").write_text(json.dumps(scene, indent=1), encoding="utf-8")
    meta["scene"] = scene.get("size")
    _write_meta(out, meta)
    return meta


def _piece_scene_cmd(
    node: Path, browser: Path, src: Path, out: Path, base: Path, timeout: int, who: str
) -> None:
    r = _run([node, browser, "--src", src, "--out", out, "--base", base], timeout)
    if r.returncode:
        raise PiecesError(f"{who}: {(r.stderr or r.stdout).strip()[-2500:]}")


def ensure_pieces(src: Path, cache_dir: Path, tools_dir: Path | None = None) -> dict:
    main = main_source(src)
    if main is None:
        raise PiecesError(
            f"{src} needs figure.svg, figure.html, figure.tex, figure.d2 or figure.json"
        )
    tool, _file, text = main
    places = discover(tool, text)
    if not places:
        return {"pieces": {}, "changed": []}
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    infos = {}
    changed = []
    for p in places:
        name = p["name"]
        pdir = src / "pieces" / name
        if not pdir.is_dir():
            raise PiecesError(
                f'piece "{name}" is named in {main[1]} but src/pieces/{name}/ is not there'
            )
        sig = piece_sig(pdir)
        out = cache_dir / name
        meta = _read_meta(out)
        if not (meta and meta.get("sig") == sig and _meta_ready(out, meta)):
            meta = render_piece(name, pdir, out, tools_dir)
            changed.append(name)
        scene = json.loads((out / "scene.json").read_text(encoding="utf-8"))
        infos[name] = {"name": name, "out": str(out), "meta": meta, "scene": scene}
    return {"pieces": infos, "changed": changed}


# ---------- SVG isolation and embedding ----------
def _rewrite_urls(text: str, pref: str) -> str:
    return re.sub(
        r"""url\(\s*(['"]?)#([^\s)'\"]+)""", lambda m: f"url({m.group(1)}#{pref}{m.group(2)}", text
    )


def _scope_selector(sel: str, pref: str, wrap: str) -> str:
    sel = sel.strip()
    if not sel:
        return sel
    marker = "\x00"
    root = re.match(r"^(svg|:root)((?:[.#][A-Za-z_-][A-Za-z0-9_-]*)*)", sel)
    if root and (root.end() == len(sel) or sel[root.end()] in " \t\r\n>+~:[("):
        mods = "".join(re.findall(r"\.[A-Za-z_-][A-Za-z0-9_-]*", root.group(2)))
        sel = marker + mods + sel[root.end() :]
    out: list[str] = []
    quote = ""
    attr = 0
    i = 0
    while i < len(sel):
        ch = sel[i]
        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < len(sel):
                out.append(sel[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "[":
            attr += 1
            out.append(ch)
            i += 1
            continue
        if attr:
            if ch == "]":
                attr -= 1
            out.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < len(sel):
            out.append(sel[i : i + 2])
            i += 2
            continue
        if (
            ch == ":"
            and sel.startswith(":root", i)
            and (i + 5 == len(sel) or not re.match(r"[A-Za-z0-9_-]", sel[i + 5]))
        ):
            out.append(marker)
            i += 5
            continue
        m = None
        if ch == "#":
            m = re.match(r"[A-Za-z0-9_-]+", sel[i + 1 :])
        elif ch == ".":
            m = re.match(r"[A-Za-z_-][A-Za-z0-9_-]*", sel[i + 1 :])
        if m:
            out.append(ch + pref + m.group(0))
            i += 1 + len(m.group(0))
            continue
        out.append(ch)
        i += 1
    body = "".join(out)
    if not body.startswith(marker):
        body = f"#{wrap} " + body
    return body.replace(marker, f"#{wrap}")


def _rewrite_block(body: str, pref: str) -> str:
    return _rewrite_urls(body, pref)


def _scope_css(css: str, pref: str) -> str:
    """Prefix ids and classes and scope every rule under the piece wrapper."""
    out = []
    i = 0
    n = len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            out.append(css[i:])
            break
        sel = css[i:j]
        depth = 1
        k = j + 1
        while k < n and depth:
            if css[k] == "{":
                depth += 1
            elif css[k] == "}":
                depth -= 1
            k += 1
        if depth:
            out.append(css[i:])
            break
        body = css[j + 1 : k - 1]
        stripped = sel.lstrip()
        low = stripped.lower()
        if stripped.startswith("@") and not low.startswith(
            ("@font-face", "@keyframes", "@charset")
        ):
            # @media / @supports holds rules; recurse into its body
            out.append(sel + "{" + _scope_css(body, pref) + "}")
        elif stripped.startswith(("@font-face", "@keyframes", "@charset")):
            out.append(sel + "{" + _rewrite_block(body, pref) + "}")
        else:
            comments = ""
            m = re.match(r"(\s*(?:/\*.*?\*/\s*)*)", sel, re.S)
            if m:
                comments = m.group(1)
                sel = sel[m.end() :]
            parts = [p.strip() for p in sel.split(",") if p.strip()]
            scoped = ", ".join(_scope_selector(p, pref, pref + "wrap") for p in parts)
            out.append(comments + scoped + "{" + _rewrite_block(body, pref) + "}")
        i = k
    return "".join(out)


ROOT_STRUCT = {
    "width",
    "height",
    "viewbox",
    "version",
    "id",
    "baseprofile",
    "contentstyletype",
    "x",
    "y",
    "preserveaspectratio",
    "overflow",
    "class",
    "xmlns",
    "xmlns:xlink",
    "xmlns:xpath",
}


def _isolate_svg(text: str, name: str, scene_size: list[float]) -> tuple[str, str, dict[str, str]]:
    """Strip the wrapper <svg>, prefix ids and classes, scope CSS; return viewBox, children, root attrs."""
    pref = f"{name}__"
    root = ET.fromstring(text.lstrip("\ufeff"))  # noqa: S314 - the run's own source file
    if local_name(root.tag) != "svg":
        raise PiecesError(f"piece {name}: its vector SVG root is not <svg>")
    vb_raw = root.get("viewBox")
    if vb_raw:
        vb = vb_raw.strip()
    else:
        w = root.get("width")
        h = root.get("height")
        if w and h:
            vb = f"0 0 {fmt(float(re.findall(r'[0-9.]+', w)[0]))} {fmt(float(re.findall(r'[0-9.]+', h)[0]))}"
        elif scene_size and scene_size[0] > 0 and scene_size[1] > 0:
            vb = f"0 0 {fmt(float(scene_size[0]))} {fmt(float(scene_size[1]))}"
        else:
            raise PiecesError(f"piece {name}: its vector SVG has no viewBox and no size")

    rootattrs: dict[str, str] = {}
    for key, val in root.attrib.items():
        lk = local_name(key)
        if key.startswith("xmlns") or lk.startswith("data-"):
            continue
        if lk == "class":
            rootattrs["class"] = " ".join(pref + t for t in val.split())
        elif lk == "style":
            rootattrs["style"] = _rewrite_urls(val, pref)
        elif lk in ("href",) or key.startswith("{") or lk.lower() in ROOT_STRUCT:
            continue
        else:
            rootattrs[lk] = val

    def rewrite_href(val: str) -> str:
        v = val.strip()
        if v.startswith("#"):
            return "#" + pref + v[1:]
        if re.match(r"^(data:|https?:|file:|/|\\.)", v):
            return v
        return f"pieces/{name}/{v.lstrip('./')}"

    def clean_attribs(el: ET.Element) -> None:
        new = dict(el.attrib)
        for key in list(new):
            lk = local_name(key)
            val = new[key]
            if key.startswith(("{" + XLINK + "}", "xmlns")):
                del new[key]
                if lk == "href":
                    new["href"] = rewrite_href(val)
                continue
            if lk.startswith("data-"):
                del new[key]
                continue
            if lk == "id":
                new[key] = pref + val
            elif lk == "href":
                new[key] = rewrite_href(val)
            elif lk == "class":
                new[key] = " ".join(pref + t for t in val.split())
            elif lk == "style" or "url(" in val:
                new[key] = _rewrite_urls(val, pref)
        el.attrib.clear()
        el.attrib.update(new)

    def walk(el: ET.Element) -> None:
        tag = local_name(el.tag)
        if tag == "style":
            css = el.text or ""
            el.text = _scope_css(css, pref)
        else:
            clean_attribs(el)
        for child in list(el):
            walk(child)

    children = []
    for child in list(root):
        walk(child)
        children.append(ET.tostring(child, encoding="unicode"))
    return vb, "".join(children), rootattrs


def _vector_markup(
    info: dict, name: str, mode: str, x: float, y: float, width: float, height: float
) -> str:
    """The inline <svg> of a piece, ready to draw inside a placeholder."""
    scene = info["scene"]
    pw, ph = float(scene["size"][0]), float(scene["size"][1])
    meta = info["meta"]
    attrs: dict[str, str] = {
        "xmlns": NS,
        "id": f"{name}__wrap",
        "preserveAspectRatio": "none",
        "data-piece-embedded": "1",
    }
    if mode == "svg":
        attrs.update({"x": fmt(x), "y": fmt(y), "width": fmt(width), "height": fmt(height)})
    else:
        attrs.update({"width": "100%", "height": "100%"})
    if meta.get("svg_file"):
        raw = (Path(info["out"]) / meta["svg_file"]).read_text(encoding="utf-8")
        vb, children, rootattrs = _isolate_svg(raw, name, [pw, ph])
        attrs["viewBox"] = vb
        style = rootattrs.pop("style", None)
        for k, v in rootattrs.items():
            if k not in attrs:
                attrs[k] = v
        if mode == "html":
            attrs["style"] = "display:block;width:100%;height:100%;" + (style or "")
        elif style:
            attrs["style"] = style
    elif meta.get("image_rel"):
        href = meta["image_rel"]
        vb = f"0 0 {fmt(pw)} {fmt(ph)}"
        children = (
            f'<image href="{esc(href)}" x="0" y="0" width="{fmt(pw)}" height="{fmt(ph)}" '
            f'preserveAspectRatio="none"/>'
        )
        attrs["viewBox"] = vb
        if mode == "html":
            attrs["style"] = "display:block;width:100%;height:100%;"
    else:
        raise PiecesError(f"piece {name}: no vector file or picture file to put in")
    attr_text = " ".join(f'{k}="{esc(v)}"' for k, v in attrs.items())
    return f"<svg {attr_text}>{children}</svg>"


def _transform_box(box: list[float], x0: float, y0: float, sx: float, sy: float) -> list[float]:
    return [
        round(x0 + sx * box[0], 1),
        round(y0 + sy * box[1], 1),
        round(x0 + sx * box[2], 1),
        round(y0 + sy * box[3], 1),
    ]


def _placed_boxes_for(info: dict, name: str, place: list[float]) -> dict[str, list[float]]:
    scene = info["scene"]
    pw, ph = float(scene["size"][0]), float(scene["size"][1])
    x1, y1, x2, y2 = place
    if pw <= 0 or ph <= 0 or x2 <= x1 or y2 <= y1:
        raise PiecesError(f'piece "{name}" has no measurable place in the figure')
    sx, sy = (x2 - x1) / pw, (y2 - y1) / ph
    return {
        f"{name}/{b['id']}": _transform_box(b["box"], x1, y1, sx, sy)
        for b in scene.get("boxes", [])
    }


def _proxy_markup(boxes: dict[str, list[float]]) -> str:
    out = []
    for ident, box in boxes.items():
        x1, y1, x2, y2 = box
        out.append(
            f'<g data-box="{esc(ident)}"><rect x="{fmt(x1)}" y="{fmt(y1)}" width="{fmt(x2 - x1)}" '
            f'height="{fmt(y2 - y1)}" fill="none" stroke="none"/></g>'
        )
    return "".join(out)


def expand_svg(text: str, infos: dict) -> str:
    places = discover_svg_placeholders(text)
    if not places:
        return text
    chunks = []
    at = 0
    for p in places:
        name = p["name"]
        if name not in infos:
            raise PiecesError(f'piece "{name}" has no drawn piece')
        info = infos[name]
        scene = info["scene"]
        pw, ph = float(scene["size"][0]), float(scene["size"][1])
        a = p["attrs"]
        x, y, width = float(a["data-x"]), float(a["data-y"]), float(a["data-width"])
        if pw <= 0 or ph <= 0:
            raise PiecesError(f'piece "{name}" has no size in its scene')
        height = width * ph / pw
        place = [x, y, x + width, y + height]
        svg = _vector_markup(info, name, "svg", x, y, width, height)
        proxies = _proxy_markup(_placed_boxes_for(info, name, place))
        wrapper = (
            f'<g data-piece="{esc(name)}" data-x="{fmt(x)}" data-y="{fmt(y)}" data-width="{fmt(width)}" '
            f'data-piece-embedded="1">{proxies}{svg}</g>'
        )
        chunks.append(text[at : p["start"]])
        chunks.append(wrapper)
        at = p["end"]
    chunks.append(text[at:])
    return "".join(chunks)


def discover_svg_placeholders(text: str) -> list[dict]:
    pat = re.compile(r"""<g\b(?:[^>"']|"[^"]*"|'[^']*')*?>""", re.I)
    found = []
    seen = set()
    for m in pat.finditer(text):
        a = tag_attrs(m.group(0))
        if "data-piece" not in a or "data-piece-embedded" in a:
            continue
        name = a.get("data-piece", "")
        if not NAME_RE.fullmatch(name):
            raise PiecesError(
                f'piece name "{name}" must use letters, digits, _ and - and start with a letter or _'
            )
        close = re.search(r"""</g\s*>""", text[m.end() :], re.I)
        if close is None or text[m.end() : m.end() + close.start()].strip():
            raise PiecesError(f'piece "{name}": the placeholder must be one empty <g ...></g>')
        if name in seen:
            raise PiecesError(f'piece "{name}" stands twice in SVG source')
        seen.add(name)
        for k in ("data-x", "data-y", "data-width"):
            if k not in a:
                raise PiecesError(f'piece "{name}" needs data-x, data-y and data-width')
        try:
            vals = [float(a[k]) for k in ("data-x", "data-y", "data-width")]
        except ValueError:
            raise PiecesError(
                f'piece "{name}": data-x, data-y and data-width must be numbers'
            ) from None
        if vals[2] <= 0:
            raise PiecesError(f'piece "{name}": data-width must be over 0')
        end = m.end() + close.end()
        found.append({"name": name, "attrs": a, "start": m.start(), "end": end})
    return found


def expand_html(text: str, infos: dict) -> str:
    pat = re.compile(r"""<div\b(?:[^>"']|"[^"]*"|'[^']*')*?>""", re.I)
    matches = pat.finditer(text)
    chunks = []
    at = 0
    seen = set()
    for m in matches:
        a = tag_attrs(m.group(0))
        if "data-piece" not in a or "data-piece-embedded" in a:
            continue
        if m.start() < at:
            continue
        name = a.get("data-piece", "")
        if not NAME_RE.fullmatch(name):
            raise PiecesError(
                f'piece name "{name}" must use letters, digits, _ and - and start with a letter or _'
            )
        close = re.search(r"""</div\s*>""", text[m.end() :], re.I)
        if close is None or text[m.end() : m.end() + close.start()].strip():
            raise PiecesError(f'piece "{name}": the placeholder must be one empty <div ...></div>')
        if name in seen:
            raise PiecesError(f'piece "{name}" stands twice in HTML source')
        seen.add(name)
        style = a.get("style", "")
        wm = re.search(r"(?:^|;)\s*width\s*:\s*([0-9.]+)\s*(?:px)?\s*(?:;|$)", style)
        hm = re.search(r"(?:^|;)\s*height\s*:\s*([0-9.]+)\s*(?:px)?\s*(?:;|$)", style)
        if not wm or not hm or float(wm.group(1)) <= 0 or float(hm.group(1)) <= 0:
            raise PiecesError(
                f'piece "{name}": style needs width:..;height:.. with positive numbers'
            )
        if name not in infos:
            raise PiecesError(f'piece "{name}" has no drawn piece')
        info = infos[name]
        svg = _vector_markup(info, name, "html", 0, 0, float(wm.group(1)), float(hm.group(1)))
        attrs = dict(a)
        attrs["data-piece-embedded"] = "1"
        open_s = "<div " + " ".join(f'{k}="{esc(v)}"' for k, v in attrs.items()) + ">"
        end = m.end() + close.end()
        chunks.append(text[at : m.start()])
        chunks.append(open_s + svg + "</div>")
        at = end
    chunks.append(text[at:])
    return "".join(chunks)


# ---------- joining the scenes ----------
def _scene_boxes(
    info: dict, name: str, place: list[float]
) -> tuple[list[dict], dict[str, list[float]], float, float]:
    scene = info["scene"]
    pw, ph = float(scene["size"][0]), float(scene["size"][1])
    x1, y1, x2, y2 = place
    if pw <= 0 or ph <= 0 or x2 <= x1 or y2 <= y1:
        raise PiecesError(f'piece "{name}" has no measurable place in the figure')
    sx, sy = (x2 - x1) / pw, (y2 - y1) / ph
    orig_ids = {b["id"] for b in scene.get("boxes", [])}
    boxes = []
    for b in scene.get("boxes", []):
        ident = f"{name}/{b['id']}"
        par = b.get("parent")
        if par not in orig_ids:
            par = None
        else:
            par = f"{name}/{par}"
        item = {
            "id": ident,
            "box": _transform_box(b["box"], x1, y1, sx, sy),
            "parent": par,
            "kind": b.get("kind"),
        }
        if b.get("drawing"):
            item["drawing"] = True
        if b.get("border"):
            item["border"] = True
        if b.get("value") is not None:
            item["value"] = b["value"]
        if b.get("scale"):
            axis = b.get("scaleAxis", "y")
            item["scale"] = [
                [v, (y1 + sy * c) if axis == "y" else (x1 + sx * c)] for v, c in b["scale"]
            ]
            item["scaleAxis"] = axis
        o = b.get("outline")
        if o:
            if o.get("type") == "circle":
                item["outline"] = {
                    "type": "circle",
                    "cx": round(x1 + sx * o["cx"], 1),
                    "cy": round(y1 + sy * o["cy"], 1),
                    "rx": round(sx * o["rx"], 1),
                    "ry": round(sy * o["ry"], 1),
                }
            elif o.get("type") == "polygon":
                item["outline"] = {
                    "type": "polygon",
                    "points": [
                        [round(x1 + sx * p[0], 1), round(y1 + sy * p[1], 1)] for p in o["points"]
                    ],
                }
        boxes.append(item)
    return boxes, {b["id"]: b["box"] for b in boxes}, sx, sy


def placed_boxes(raw: dict, infos: dict) -> dict[str, list[float]]:
    """The piece boxes as they stand in the main figure, by NAME/id."""
    placements = {p["name"]: p["box"] for p in raw.get("pieces", [])}
    result: dict[str, list[float]] = {}
    for name, info in infos.items():
        place = placements.get(name)
        if not place:
            raise PiecesError(
                f'piece "{name}" was not placed in the browser scene (use its one-line placeholder)'
            )
        _boxes, by, _sx, _sy = _scene_boxes(info, name, place)
        result.update(by)
    return result


def merge_scene(raw: dict, infos: dict) -> dict:
    """Move and scale every piece scene to its place, join it with the figure scene."""
    placements = {p["name"]: p["box"] for p in raw.get("pieces", [])}
    scene = {
        k: raw.get(
            k,
            []
            if k in ("skipped", "texts", "boxes", "arrows", "pictures", "errors", "fonts_missing")
            else None,
        )
        for k in (
            "skipped",
            "size",
            "texts",
            "boxes",
            "arrows",
            "pictures",
            "errors",
            "fonts_missing",
        )
    }
    scene["size"] = list(raw.get("size") or [0, 0])
    main_boxes = [dict(b) for b in raw.get("boxes", [])]
    all_boxes = list(main_boxes)
    all_texts = list(raw.get("texts", []))
    all_arrows = list(raw.get("arrows", []))
    all_pictures = list(raw.get("pictures", []))
    skipped = list(raw.get("skipped", []))
    errors = list(raw.get("errors", []))
    missing_fonts = list(raw.get("fonts_missing", []))
    for name, info in infos.items():
        place = placements.get(name)
        if not place:
            raise PiecesError(
                f'piece "{name}" was not placed in the browser scene (use its one-line placeholder)'
            )
        ps = info["scene"]
        pw, ph = float(ps["size"][0]), float(ps["size"][1])
        x1, y1, x2, y2 = place
        if pw <= 0 or ph <= 0 or x2 <= x1 or y2 <= y1:
            raise PiecesError(f'piece "{name}" has no measurable place in the figure')
        sx, sy = (x2 - x1) / pw, (y2 - y1) / ph
        orig_ids = {b["id"] for b in ps.get("boxes", [])}
        orig_arrow_ids = [a.get("id") for a in ps.get("arrows", []) if a.get("id")]
        boxes, _by, _bx, _ = _scene_boxes(info, name, place)
        all_boxes.extend(boxes)
        for t in ps.get("texts", []):
            tt = dict(t)
            tin = tt.get("in")
            if tin and tin in orig_ids:
                tt["in"] = f"{name}/{tin}"
            else:
                tt["in"] = None
            of = tt.get("of")
            if of and (of in orig_ids or of in orig_arrow_ids):
                tt["of"] = f"{name}/{of}"
            tt["box"] = _transform_box(tt.get("box", [0, 0, 0, 0]), x1, y1, sx, sy)
            tt["lines"] = [
                _transform_box(line, x1, y1, sx, sy) for line in (tt.get("lines") or [tt["box"]])
            ]
            tt["font_px"] = round(float(tt.get("font_px") or 0) * sy, 1)
            all_texts.append(tt)
        for a in ps.get("arrows", []):
            aa = dict(a)
            aid = a.get("id") or "a"
            aa["id"] = f"{name}/{aid}"
            frm, to = a.get("from"), a.get("to")
            if frm in orig_ids:
                aa["from"] = f"{name}/{frm}"
            if to in orig_ids:
                aa["to"] = f"{name}/{to}"
            aa["points"] = [
                [round(x1 + sx * p[0], 1), round(y1 + sy * p[1], 1)]
                for p in (a.get("points") or [])
            ]
            aa["width"] = round(float(a.get("width") or 1) * sy, 1)
            all_arrows.append(aa)
        for p in ps.get("pictures", []):
            pp = dict(p)
            pp["name"] = f"{name}/{(pp.get('name') or 'picture')!s}"
            if pp.get("box"):
                pp["box"] = _transform_box(pp["box"], x1, y1, sx, sy)
            all_pictures.append(pp)
        skipped.extend(ps.get("skipped", []))
        errors.extend([f"{name}: {e}" for e in ps.get("errors", [])])
        for f in ps.get("fonts_missing", []):
            if f not in missing_fonts:
                missing_fonts.append(f)

    # attach a piece's top-level boxes to the smallest main box that holds them
    for b in all_boxes[len(main_boxes) :]:
        if b.get("parent") is None:
            bx = b["box"]
            around = [
                m
                for m in main_boxes
                if m["box"][0] <= bx[0] + 1.5
                and m["box"][1] <= bx[1] + 1.5
                and m["box"][2] >= bx[2] - 1.5
                and m["box"][3] >= bx[3] - 1.5
                and m["box"][2] - m["box"][0] >= bx[2] - bx[0] - 1.5
                and m["box"][3] - m["box"][1] >= bx[3] - bx[1] - 1.5
            ]
            if around:
                b["parent"] = min(
                    around, key=lambda m: (m["box"][2] - m["box"][0]) * (m["box"][3] - m["box"][1])
                )["id"]

    # every piece text without a box goes in the smallest box that holds it
    all_by = {b["id"]: b["box"] for b in all_boxes}
    for t in all_texts:
        if t.get("in") is None or t.get("in") not in all_by:
            tb = t.get("box")
            mx, my = (tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2
            around = [
                b
                for b in all_boxes
                if b["box"][0] <= mx <= b["box"][2] and b["box"][1] <= my <= b["box"][3]
            ]
            if around:
                t["in"] = min(
                    around, key=lambda b: (b["box"][2] - b["box"][0]) * (b["box"][3] - b["box"][1])
                )["id"]

    scene["texts"] = all_texts
    scene["boxes"] = all_boxes
    scene["arrows"] = all_arrows
    scene["pictures"] = all_pictures
    scene["skipped"] = skipped
    scene["errors"] = errors
    scene["fonts_missing"] = missing_fonts
    return scene


def tools_of(src: Path) -> list[str]:
    """The tools that drew this source: the main tool and the tools of its pieces."""
    main = main_source(src)
    if main is None:
        return []
    tool, _file, text = main
    tools = [tool]
    for p in discover(tool, text):
        pdir = src / "pieces" / p["name"]
        if not pdir.is_dir():
            continue
        kind = piece_kind(pdir)
        if kind.startswith("picture."):
            ext = kind.split(".", 1)[1]
            if ext == "pdf":
                data = (pdir / "picture.pdf").read_bytes()[:200000].lower()
                name = "matplotlib" if b"matplotlib" in data else "pdf"
            elif ext == "svg":
                name = "svg"
            else:
                name = "png"
        else:
            name = kind
        tools.append(name)
    seen, ordered = set(), []
    for t in tools:
        if t not in seen:
            seen.add(t)
            ordered.append(t)
    return ordered


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "pdf-scene":
        try:
            print(json.dumps(_pdf_scene_local(Path(sys.argv[2]))))
            return 0
        except Exception as e:
            print(str(e), file=sys.stderr)
            return 1
    if sys.argv[1:2] in (["pdf-svg"], ["pdf-png"]) and len(sys.argv) in (4, 5):
        command = sys.argv[1]
        pdf, out = Path(sys.argv[2]), Path(sys.argv[3])
        try:
            if command == "pdf-svg":
                _pdf_svg_local(pdf, out)
            else:
                _pdf_png_local(pdf, out, int(sys.argv[4]) if len(sys.argv) == 5 else 2048)
            return 0
        except Exception as e:
            print(str(e), file=sys.stderr)
            return 1
    print("usage: pieces.py pdf-scene FILE | pdf-svg PDF SVG | pdf-png PDF PNG [LONG]")
    return 2


if __name__ == "__main__":
    sys.exit(main())
