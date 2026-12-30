#!/usr/bin/env python3
"""Set up the local runtimes and assets of aii-fig-gen/drawing.

setup.sh [DIRECTORY]    install every pinned official package into DIRECTORY
setup.sh --list         print package version, size and sha256, and TeX package names
setup.sh --check        draw one small example with each tool, under a minute
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from zipfile import ZipFile

SKILL = Path(__file__).resolve().parents[2]
TOOLS = SKILL / "tools"
CHROMIUM_VERSION = "161.0.8219.4"
NODE_VERSION = "26.12.1"
D2_VERSION = "0.12.0"
TEX_VERSION = "2025"
TEX_REPO = "https://ftp.math.utah.edu/pub/tex/historic/systems/texlive/2025/tlnet-final"
TEX_REPO_SPARE = "https://ftp.tu-chemnitz.de/pub/tug/historic/systems/texlive/2025/tlnet-final"

# Every archive or package below is an official release, pinned by version,
# exact byte size and the SHA-256 of the downloaded bytes.
PINS: list[dict[str, Any]] = [
    {
        "id": "chromium",
        "part": "chromium",
        "kind": "zip",
        "version": CHROMIUM_VERSION,
        "size": 138014538,
        "sha256": "5a72bbd73f9031eaca95a604d8e0c2a88286bf35109f2036928ca28c0152a430",
        "url": f"https://storage.googleapis.com/chrome-for-testing-public/{CHROMIUM_VERSION}/linux64/chrome-headless-shell-linux64.zip",
    },
    {
        "id": "node",
        "part": "node",
        "kind": "tar",
        "version": NODE_VERSION,
        "size": 34122264,
        "sha256": "6170b2d474e1c626f43cff3adc118df9fe3b573258a4fc3d850c8dbc6b079bbd",
        "url": f"https://nodejs.org/dist/v{NODE_VERSION}/node-v{NODE_VERSION}-linux-x64.tar.xz",
    },
    {
        "id": "d2",
        "part": "d2",
        "kind": "tar",
        "version": D2_VERSION,
        "size": 20652347,
        "sha256": "8daa31858e841345798c8b1ab54ef815f07b3f4318f39e764784d23178124001",
        "url": f"https://github.com/terrastruct/d2/releases/download/v{D2_VERSION}/d2-v{D2_VERSION}-linux-amd64.tar.gz",
    },
    {
        "id": "playwright-core",
        "part": "npm",
        "kind": "tar",
        "version": "1.66.1",
        "size": 3275857,
        "sha256": "278b23535e0c0047aba3e773dc6733320afcc029d045664ee56b6e0d272ec743",
        "url": "https://registry.npmjs.org/playwright-core/-/playwright-core-1.66.1.tgz",
    },
    {
        "id": "commander",
        "part": "npm",
        "kind": "tar",
        "version": "15.1.0",
        "size": 52575,
        "sha256": "308f16a324f6d0c889c1a388858868d84e1b4eb4e2bf856caa001f01c1c55bdf",
        "url": "https://registry.npmjs.org/commander/-/commander-15.1.0.tgz",
    },
    {
        "id": "katex",
        "part": "npm",
        "kind": "tar",
        "version": "0.19.1",
        "size": 1499956,
        "sha256": "24da5a599eb2fcede2e270b99a6ff48bca816beecc95feeb84e8cccbd1bb34fd",
        "url": "https://registry.npmjs.org/katex/-/katex-0.19.1.tgz",
    },
    {
        "id": "harfbuzzjs",
        "part": "npm",
        "kind": "tar",
        "version": "1.6.4",
        "size": 500748,
        "sha256": "79451cab97566a87d0d9ed21127bea01e87361f8d8dbf76256cb018b05fdcfd0",
        "url": "https://registry.npmjs.org/harfbuzzjs/-/harfbuzzjs-1.6.4.tgz",
    },
    {
        "id": "yaml",
        "part": "npm",
        "kind": "tar",
        "version": "2.9.1",
        "size": 112114,
        "sha256": "4ef6c54cf559b8a207b7b518378230805a1c84af239b14960e8c67c7d59de5d3",
        "url": "https://registry.npmjs.org/yaml/-/yaml-2.9.1.tgz",
    },
    {
        "id": "libavoid-js",
        "part": "npm",
        "kind": "tar",
        "version": "0.5.0",
        "size": 334184,
        "sha256": "427d3ae956e60714fd0b432d8bb796b811fc1e589f6e4ce1a3c4abffe6c413c9",
        "url": "https://registry.npmjs.org/libavoid-js/-/libavoid-js-0.5.0.tgz",
    },
    {
        "id": "fontkit",
        "part": "npm",
        "kind": "tar",
        "version": "3.1.1",
        "size": 191234,
        "sha256": "bb78e6af4f7aeeba6ef9aca5397dfd1176a025f424874d7692273d8b29a306ed",
        "url": "https://registry.npmjs.org/fontkit/-/fontkit-3.1.1.tgz",
    },
    {
        "id": "lucide-static",
        "part": "icons",
        "kind": "tar",
        "version": "1.96.0",
        "size": 8365302,
        "sha256": "55faf332b704730797ac13af8158324f35ac6e700076f9850c537d342a21ee58",
        "url": "https://registry.npmjs.org/lucide-static/-/lucide-static-1.96.0.tgz",
    },
    {
        "id": "tabler-icons",
        "part": "icons",
        "kind": "tar",
        "version": "3.62.0",
        "size": 1431592,
        "sha256": "f29993e2339f7ab57936494bcd9b9c498e00d5a81936f17e51c42cde1c542016",
        "url": "https://registry.npmjs.org/@tabler/icons/-/icons-3.62.0.tgz",
    },
    {
        "id": "healthicons",
        "part": "icons",
        "kind": "tar",
        "version": "3.1.0",
        "size": 4320887,
        "sha256": "bdd671c949d7513739b68f8b8fb7fc9b3dfb6b95843e3f0efaa9a23befe62241",
        "url": "https://registry.npmjs.org/healthicons/-/healthicons-3.1.0.tgz",
    },
    {
        "id": "inter",
        "part": "fonts",
        "kind": "zip",
        "version": "4.1",
        "size": 33707794,
        "sha256": "9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e",
        "url": "https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip",
    },
    {
        "id": "source-sans-3",
        "part": "fonts",
        "kind": "zip",
        "version": "3.052R",
        "size": 2478353,
        "sha256": "1b0dd1ec44b39f1dd98bbd153a1a3815f083639874ddee02c842bd601bad3d21",
        "url": "https://github.com/adobe-fonts/source-sans/releases/download/3.052R/TTF-source-sans-3.052R.zip",
    },
    {
        "id": "stix",
        "part": "fonts",
        "kind": "zip",
        "version": "2.13b171",
        "size": 81640571,
        "sha256": "5d5c2c2461747539c4ddd16d38590b1e422fa932d442a214c4d4c5729d5d04d6",
        "url": "https://github.com/stipub/stixfonts/archive/refs/tags/v2.13b171.zip",
    },
    {
        "id": "tex-installer",
        "part": "texlive",
        "kind": "tar",
        "version": "2025-final",
        "size": 5866884,
        "sha256": "311df9f1477fd90c520159d1feddc2d6270f010d8349d1f6bdb9461a93b48a5c",
        "url": f"{TEX_REPO}/install-tl-unx.tar.gz",
    },
    {
        "id": "tex-tlpdb",
        "part": "texlive",
        "kind": "file",
        "version": "2025-final",
        "size": 20189437,
        "sha256": "74b5744d2ff1386138d5361d3af49179f921dbbc953e449324d99448af092f41",
        "url": f"{TEX_REPO}/tlpkg/texlive.tlpdb",
    },
    {
        "id": "pypdfium2",
        "part": "python",
        "kind": "wheel",
        "version": "5.16.0",
        "size": 4119012,
        "sha256": "0e3db86fab2a61f32fee081bad893fd7935bf2ff48f1dadd4d38d53d27058e75",
        "url": "https://files.pythonhosted.org/packages/20/28/d021e6719da9ebceb75703cf14f7a497aca52e6540061cee6c3194108fd5/pypdfium2-5.16.0-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
    },
    {
        "id": "pdfplumber",
        "part": "python",
        "kind": "wheel",
        "version": "0.11.11",
        "size": 60456,
        "sha256": "81fd7c493ac69a0645a68da49320e4e2cace05d99824439accc7b5b3d955f3bc",
        "url": "https://files.pythonhosted.org/packages/25/27/0b40cb094fe566445fef76ff5c458b63031baf17c246b40b116d472ce2ac/pdfplumber-0.11.11-py3-none-any.whl",
    },
    {
        "id": "pdfminer.six",
        "part": "python",
        "kind": "wheel",
        "version": "20260107",
        "size": 6592252,
        "sha256": "366585ba97e80dffa8f00cebe303d2f381884d8637af4ce422f1df3ef38111a9",
        "url": "https://files.pythonhosted.org/packages/20/8b/28c4eaec9d6b036a52cb44720408f26b1a143ca9bce76cc19e8f5de00ab4/pdfminer_six-20260107-py3-none-any.whl",
    },
    {
        "id": "pillow",
        "part": "python",
        "kind": "wheel",
        "version": "13.0.0",
        "size": 7144542,
        "sha256": "42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca",
        "url": "https://files.pythonhosted.org/packages/e6/99/fdf65cc539e266ab93546c261bdf98411fe165c6e4e13f9dbf597097192b/pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl",
    },
    {
        "id": "pymupdf",
        "part": "python",
        "kind": "wheel",
        "version": "1.26.5",
        "size": 24064941,
        "sha256": "caad0ffeb63dcc4a29ca40f3c68d7b78d32a932e834b0056b529cc0bdbaaffc9",
        "url": "https://files.pythonhosted.org/packages/5b/5a/1292a0df4ff71fbc00dfa8c08759d17c97e1e8ea9277eb5bc5f079ca188d/pymupdf-1.26.5-cp39-abi3-manylinux_2_28_x86_64.whl",
    },
    {
        "id": "cffi",
        "part": "python",
        "kind": "wheel",
        "version": "2.1.1",
        "size": 221822,
        "sha256": "c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf",
        "url": "https://files.pythonhosted.org/packages/b1/db/dceb9dd5b231e1da801793f8acc9f3c52a7e1afe40bb1aae37e02b0faad5/cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
    },
    {
        "id": "charset-normalizer",
        "part": "python",
        "kind": "wheel",
        "version": "3.5.3",
        "size": 257134,
        "sha256": "e5e4785d8a0adeadfbdf75f4efc357911842674651cbafd7e97f69b11ec3cbc6",
        "url": "https://files.pythonhosted.org/packages/67/92/6db11254f4009dd980e17473a0ee4a4b54945df4d8346af4bef8999ab85a/charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl",
    },
    {
        "id": "cryptography",
        "part": "python",
        "kind": "wheel",
        "version": "51.0.1",
        "size": 4884956,
        "sha256": "aed7bd2c5880af4e8dca50e56433c2f796a024fd6320f6eec904e228fccecae9",
        "url": "https://files.pythonhosted.org/packages/58/f5/f32332f6ed7c4938c234a69c8a67bb6392fc9923374a7ebc05a405f96d4b/cryptography-51.0.1-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
    },
    {
        "id": "pycparser",
        "part": "python",
        "kind": "wheel",
        "version": "3.12",
        "size": 62600,
        "sha256": "a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e",
        "url": "https://files.pythonhosted.org/packages/b6/ae/315bbeee126a769cbde43cf4908acb4b40408d8bf8bbf334dd7368d8dadf/pycparser-3.12-py3-none-any.whl",
    },
    {
        "id": "fonttools",
        "part": "python",
        "kind": "wheel",
        "version": "4.69.1",
        "size": 1301769,
        "sha256": "20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835",
        "url": "https://files.pythonhosted.org/packages/43/ef/3575cacafe63d7d78b639e815bb3637cd0a66c6365efc5aed636a92cdb12/fonttools-4.69.1-py3-none-any.whl",
    },
]

LICENSE_FILES = [
    {
        "id": "source-sans-license",
        "version": "3.052R",
        "size": 4579,
        "sha256": "89ad2c4f66dd29127527493e729c31e731f111cf10faf5774c3db9275ed0c22c",
        "url": "https://raw.githubusercontent.com/adobe-fonts/source-sans/3.052R/LICENSE.md",
    },
    {
        "id": "gust-font-license",
        "version": "GUST-FONT-LICENSE",
        "size": 1417,
        "sha256": "5eb61bb836bb1845ef668717cb15b382e997748ce2629e4388cc5e4c3fa4e433",
        "url": "https://www.gust.org.pl/projects/e-foundry/licenses/GUST-FONT-LICENSE.txt",
    },
]

TEX_PACKAGE_NAMES = [
    "00texlive.config",
    "00texlive.installation",
    "adjustbox",
    "ae",
    "amscls",
    "amsfonts",
    "amsmath",
    "atbegshi",
    "atveryend",
    "auxhook",
    "babel",
    "babel-english",
    "babelbib",
    "bibtex",
    "bibtex.x86_64-linux",
    "bigintcalc",
    "bitset",
    "bookmark",
    "carlisle",
    "cm",
    "collectbox",
    "collection-basic",
    "collection-latex",
    "colorprofiles",
    "colortbl",
    "currfile",
    "dehyph",
    "dvipdfmx",
    "dvipdfmx.x86_64-linux",
    "dvips",
    "dvips.x86_64-linux",
    "ec",
    "enctex",
    "epstopdf",
    "epstopdf-pkg",
    "epstopdf.x86_64-linux",
    "etex",
    "etex-pkg",
    "etexcmds",
    "etoolbox",
    "euenc",
    "extractbb",
    "extractbb.x86_64-linux",
    "fancyhdr",
    "filehook",
    "filemod",
    "firstaid",
    "fix2col",
    "fontspec",
    "fp",
    "geometry",
    "gettitlestring",
    "gincltex",
    "glyphlist",
    "graphics",
    "graphics-cfg",
    "graphics-def",
    "grfext",
    "grffile",
    "hopatch",
    "hycolor",
    "hypcap",
    "hyperref",
    "hyph-utf8",
    "hyphen-base",
    "hyphen-english",
    "hyphenex",
    "ifplatform",
    "iftex",
    "infwarerr",
    "intcalc",
    "knuth-lib",
    "knuth-local",
    "kpathsea",
    "kpathsea.x86_64-linux",
    "kvdefinekeys",
    "kvoptions",
    "kvsetkeys",
    "l3backend",
    "l3kernel",
    "l3packages",
    "latex",
    "latex-bin",
    "latex-bin.x86_64-linux",
    "latex-fonts",
    "latex-lab",
    "latexconfig",
    "letltxmacro",
    "lm",
    "lm-math",
    "ltxcmds",
    "ltxmisc",
    "lua-alt-getopt",
    "lua-uni-algos",
    "luahbtex",
    "luahbtex.x86_64-linux",
    "lualatex-math",
    "lualibs",
    "luaotfload",
    "luaotfload.x86_64-linux",
    "luatex",
    "luatex.x86_64-linux",
    "luatex85",
    "makeindex",
    "makeindex.x86_64-linux",
    "mathtools",
    "metafont",
    "metafont.x86_64-linux",
    "mflogo",
    "mfnfss",
    "mfware",
    "mfware.x86_64-linux",
    "modes",
    "mptopdf",
    "mptopdf.x86_64-linux",
    "natbib",
    "oberdiek",
    "pagesel",
    "pdfescape",
    "pdftex",
    "pdftex.x86_64-linux",
    "pdftexcmds",
    "pgf",
    "plain",
    "pslatex",
    "psnfss",
    "pspicture",
    "refcount",
    "rerunfilecheck",
    "scheme-basic",
    "scheme-infraonly",
    "scheme-minimal",
    "siunitx",
    "standalone",
    "stringenc",
    "svn-prov",
    "symbol",
    "tex",
    "tex-ini-files",
    "tex.x86_64-linux",
    "texlive-common",
    "texlive-en",
    "texlive-msg-translations",
    "texlive-scripts",
    "texlive-scripts-extra",
    "texlive-scripts-extra.x86_64-linux",
    "texlive-scripts.x86_64-linux",
    "texlive.infra",
    "texlive.infra.x86_64-linux",
    "tipa",
    "tlshell",
    "tlshell.x86_64-linux",
    "tools",
    "unicode-data",
    "unicode-math",
    "uniquecounter",
    "url",
    "xcolor",
    "xdvi",
    "xdvi.x86_64-linux",
    "xkeyval",
    "xunicode",
    "zapfding",
]
TEX_ADDITIONAL_PACKAGES = [
    "adjustbox",
    "collectbox",
    "currfile",
    "euenc",
    "filehook",
    "filemod",
    "fontspec",
    "fp",
    "gincltex",
    "lm-math",
    "lualatex-math",
    "luatex85",
    "mathtools",
    "pgf",
    "siunitx",
    "standalone",
    "svn-prov",
    "tipa",
    "unicode-math",
    "xcolor",
    "xkeyval",
    "xunicode",
]
EXPECTED_TEX_REVISIONS = {
    "latex": "76924",
    "pgf": "78116",
    "standalone": "77677",
    "fontspec": "77677",
    "unicode-math": "77677",
    "mathtools": "77677",
    "siunitx": "77677",
    "luatex85": "77677",
    "lm": "77677",
    "lm-math": "67718",
}
EXPECTED_WHEEL_PACKAGES = [
    "PIL",
    "pdfplumber",
    "pdfminer",
    "pypdfium2",
    "pymupdf",
    "cffi",
    "charset_normalizer",
    "cryptography",
    "pycparser",
    "fontTools",
]
CU2QU_ERROR_PER_EM = 0.0005  # 0.5 font unit at unitsPerEm 1000
MATH_FONT_NAMES = ("STIXTwoMath-Regular.otf", "latinmodern-math.otf")
LM_TEXT_FONT_FILES = (
    "lmroman10-regular.otf",
    "lmroman10-italic.otf",
    "lmroman10-bold.otf",
    "lmroman10-bolditalic.otf",
    "lmmono10-regular.otf",
    "lmmono10-italic.otf",
    "lmmonolt10-bold.otf",
)

# A setup makes some thirty downloads; one that broke on the way is asked for again after these pauses.
FETCH_PAUSES_S = (1, 2, 4, 8, 15, 30)


class SetupError(Exception):
    pass


class DownloadError(SetupError):
    pass


def setup_home() -> Path:
    given = os.environ.get("AMG_LLM_TO_IMAGE_HOME")
    if given:
        return Path(given).expanduser().resolve()
    cache = os.environ.get("XDG_CACHE_HOME")
    base = Path(cache).expanduser() if cache else Path.home() / ".cache"
    return (base / "amg-llm-to-image").resolve()


def broke_on_the_way(e: OSError) -> bool:
    """A lost name lookup, a dropped line or a busy server: the same link can work a moment later."""
    if isinstance(e, urllib.error.HTTPError):
        return e.code == 429 or e.code >= 500
    return isinstance(e, urllib.error.URLError | ConnectionError | TimeoutError)


def download(link: str, path: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    n = 0
    with urllib.request.urlopen(link, timeout=180) as r, path.open("wb") as w:
        while chunk := r.read(1 << 20):
            h.update(chunk)
            n += len(chunk)
            w.write(chunk)
    return n, h.hexdigest()


def fetch(record: dict[str, Any], dest: Path, url: str | None = None) -> Path:
    link = url or record["url"]
    path = dest / (record["id"] + ("-" + record["version"] if record.get("version") else ""))
    pauses = list(FETCH_PAUSES_S)
    while True:
        try:
            n, digest = download(link, path)
            break
        except OSError as e:
            path.unlink(missing_ok=True)
            if not pauses or not broke_on_the_way(e):
                raise DownloadError(f"cannot download {record['id']}: {e}") from e
            time.sleep(pauses.pop(0))
    if n != record["size"] or digest != record["sha256"]:
        raise SetupError(
            f"{record['id']}: got {n} bytes sha256 {digest}, expected {record['size']} bytes sha256 {record['sha256']}"
        )
    return path


def safe_rel(name: str) -> Path:
    if not name or name.startswith("/") or "\\" in name:
        raise SetupError(f"unsafe archive member {name!r}")
    p = Path(name)
    if any(part in ("", ".", "..") for part in p.parts):
        raise SetupError(f"unsafe archive member {name!r}")
    return p


def write_bytes(target: Path, data: bytes, mode: int = 0o644) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    target.chmod(mode)


def extract_zip_all(path: Path, dest: Path, strip: str) -> None:
    top = strip.rstrip("/") + "/"
    with ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            if not info.filename.startswith(top):
                raise SetupError(
                    f"archive {path.name}: member {info.filename!r} is outside {strip}"
                )
            rel = safe_rel(info.filename[len(top) :])
            mode = ((info.external_attr >> 16) & 0o777) or 0o644
            write_bytes(dest / rel, z.read(info.filename), mode)


def extract_tar_all(path: Path, dest: Path) -> None:
    with tarfile.open(path, mode="r:*") as tf:
        members = tf.getmembers()
        roots = {m.name.split("/", 1)[0] for m in members if m.name}
        top = next(iter(roots)) if len(roots) == 1 else ""
        prefix = top + "/"
        strip = (
            prefix
            if top and all(m.name == top or m.name.startswith(prefix) for m in members)
            else None
        )
        for m in members:
            if strip and m.name == top:
                continue
            if strip:
                rel = safe_rel(m.name[len(strip) :]) if m.name.startswith(strip) else None
            else:
                rel = safe_rel(m.name)
            if rel is None:
                continue
            if m.issym() or m.islnk():
                continue  # archive links: the programs use only the regular files
            target = dest / rel
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                f = tf.extractfile(m)
                if f is None:
                    raise SetupError(f"archive {path.name}: cannot read {m.name}")
                mode = (m.mode & 0o777) or 0o644
                write_bytes(target, f.read(), mode)
            else:
                raise SetupError(f"archive {path.name}: member {m.name} has an unknown kind")


def replace_dir(stage: Path, final: Path) -> None:
    if final.exists():
        shutil.rmtree(final)
    stage.parent.mkdir(parents=True, exist_ok=True)
    stage.rename(final)


def mark(H: Path, part: str) -> None:
    ready = H / ".ready"
    ready.mkdir(parents=True, exist_ok=True)
    (ready / part).write_text("ready\n")


def is_ready(H: Path, part: str) -> bool:
    return (H / ".ready" / part).is_file()


def text_of_dir(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    name = ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("name "):
            name = line[5:].strip()
            result[name] = ""
        elif line.startswith("revision ") and name:
            result[name] = line[9:].strip()
    return result


def parse_tlpdb_revisions(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    name = ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("name "):
            name = line[5:].strip()
        elif line.startswith("revision ") and name:
            result[name] = line[9:].strip()
    return result


def build_chromium(H: Path, temp: Path) -> None:
    if is_ready(H, "chromium"):
        print("chromium: already present")
        return
    if os.environ.get("AMG_LLM_TO_IMAGE_CHROMIUM"):
        print("chromium: skipped (AMG_LLM_TO_IMAGE_CHROMIUM is set)")
        return
    record = next(r for r in PINS if r["id"] == "chromium")
    archive = fetch(record, temp)
    stage = temp / "chromium"
    extract_zip_all(archive, stage, "chrome-headless-shell-linux64")
    bin_path = stage / "chrome-headless-shell"
    if not bin_path.is_file():
        raise SetupError("chrome-headless-shell is not in the archive")
    bin_path.chmod(0o755)
    target = H / f"chromium-{CHROMIUM_VERSION}"
    if target.exists() and not is_ready(H, "chromium"):
        shutil.rmtree(target)
    if not is_ready(H, "chromium"):
        replace_dir(stage, target)
        mark(H, "chromium")
    print(f"chromium: {CHROMIUM_VERSION} ready")


def build_node(H: Path, temp: Path) -> None:
    if is_ready(H, "node"):
        print("node: already present")
        return
    record = next(r for r in PINS if r["id"] == "node")
    archive = fetch(record, temp)
    stage = temp / "node"
    extract_tar_all(archive, stage)
    if not (stage / "bin/node").is_file():
        raise SetupError("bin/node is not in the node archive")
    target = H / f"node-{NODE_VERSION}"
    if target.exists():
        shutil.rmtree(target)
    replace_dir(stage, target)
    mark(H, "node")
    print(f"node: {NODE_VERSION} ready")


def build_npm(H: Path, temp: Path) -> None:
    if is_ready(H, "npm"):
        print("npm packages: already present")
        return
    stage = temp / "npm"
    for record in (r for r in PINS if r["part"] == "npm"):
        archive = fetch(record, temp)
        one = stage / f"{record['id']}-{record['version']}"
        extract_tar_all(archive, one)
        if record["id"] == "playwright-core" and not (one / "index.mjs").is_file():
            raise SetupError("playwright-core index.mjs is missing after extraction")
        if record["id"] == "katex" and not (one / "dist/katex.min.js").is_file():
            raise SetupError("katex dist/katex.min.js is missing after extraction")
    target = H / "npm"
    if target.exists():
        shutil.rmtree(target)
    replace_dir(stage, target)
    mark(H, "npm")
    print("npm packages: ready")


def build_d2(H: Path, temp: Path) -> None:
    if is_ready(H, "d2"):
        print("d2: already present")
        return
    record = next(r for r in PINS if r["id"] == "d2")
    archive = fetch(record, temp)
    stage = temp / "d2"
    extract_tar_all(archive, stage)
    binary = stage / "bin/d2"
    if not binary.is_file():
        raise SetupError("bin/d2 is not in the d2 archive")
    binary.chmod(0o755)
    target = H / f"d2-{D2_VERSION}"
    if target.exists():
        shutil.rmtree(target)
    replace_dir(stage, target)
    mark(H, "d2")
    print(f"d2: {D2_VERSION} ready")


def python_outdated(H: Path) -> bool:
    """A ready Python part from before a wheel was added lacks its package."""
    site = H / "python-3.12/lib/python3.12/site-packages"
    return site.is_dir() and any(not (site / name).exists() for name in EXPECTED_WHEEL_PACKAGES)


def build_python(H: Path, temp: Path) -> None:
    if is_ready(H, "python") and not python_outdated(H):
        print("python packages: already present")
        return
    version = sys.version_info[:2]
    if version != (3, 12):
        raise SetupError(
            f"setup needs Python 3.12 for its cp312 wheels, this interpreter is {sys.version_info.major}.{sys.version_info.minor}"
        )
    stage = temp / "python-3.12"
    subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", str(stage)],
        check=True,
        capture_output=True,
        text=True,
    )
    site = stage / "lib/python3.12/site-packages"
    site.mkdir(parents=True, exist_ok=True)
    for record in (r for r in PINS if r["part"] == "python"):
        wheel = fetch(record, temp)
        with ZipFile(wheel) as z:
            dist = record["id"].replace("-", "_")
            data_prefixes = (
                f"{dist}-{record['version']}.data/purelib/",
                f"{dist}-{record['version']}.data/platlib/",
            )
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = info.filename
                prefix = next((p for p in data_prefixes if name.startswith(p)), "")
                rel = name[len(prefix) :] if prefix else name
                if prefix and rel.startswith(("scripts/", "headers/")):
                    continue
                dest = safe_rel(rel)
                mode = ((info.external_attr >> 16) & 0o777) or 0o644
                write_bytes(site / dest, z.read(info.filename), mode)
    probe = subprocess.run(
        [
            str(stage / "bin/python"),
            "-I",
            "-B",
            "-c",
            "import PIL, pdfplumber, pdfminer, pypdfium2, pymupdf, cffi, charset_normalizer, cryptography, pycparser, fontTools, fontTools.cu2qu; print('imports ok')",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if probe.returncode:
        raise SetupError(
            "python packages did not import: " + (probe.stderr or probe.stdout).strip()[-800:]
        )
    target = H / "python-3.12"
    if target.exists():
        shutil.rmtree(target)
    replace_dir(stage, target)
    mark(H, "python")
    print("python packages: ready")


def tex_root(H: Path) -> Path:
    given = os.environ.get("AMG_LLM_TO_IMAGE_TEX")
    if given:
        return Path(given).expanduser().resolve()
    for version in ("2025", "2026"):
        candidate = H / f"texlive-{version}"
        if candidate.is_dir():
            return candidate
    return H / f"texlive-{TEX_VERSION}"


def tex_candidates(H: Path) -> list[Path]:
    root = tex_root(H)
    candidates = [root, root.parent, root.parent.parent, root.parent.parent.parent]
    if root.is_file():
        candidates = [
            root.parent,
            root.parent.parent,
            root.parent.parent.parent,
            root.parent.parent.parent.parent,
        ]
    return candidates


def tex_fetch_pins(temp: Path) -> tuple[str, Path, Path]:
    inst_record = next(r for r in PINS if r["id"] == "tex-installer")
    db_record = next(r for r in PINS if r["id"] == "tex-tlpdb")
    failed: list[str] = []
    for repo in (TEX_REPO, TEX_REPO_SPARE):
        try:
            db_snapshot = fetch(db_record, temp, db_record["url"].replace(TEX_REPO, repo, 1))
            installer_archive = fetch(
                inst_record, temp, inst_record["url"].replace(TEX_REPO, repo, 1)
            )
            return repo, installer_archive, db_snapshot
        except DownloadError as e:
            failed.append(str(e))
    raise DownloadError("texlive download failed on both frozen repositories: " + "; ".join(failed))


def build_tex(H: Path, temp: Path) -> None:
    if os.environ.get("AMG_LLM_TO_IMAGE_TEX"):
        print("texlive: skipped (AMG_LLM_TO_IMAGE_TEX is set)")
        return
    if is_ready(H, "texlive"):
        print("texlive: already present")
        return
    repo, installer_archive, tlpdb_snapshot = tex_fetch_pins(temp)
    installer_dir = temp / "installer"
    extract_tar_all(installer_archive, installer_dir)
    install_tl = installer_dir / "install-tl"
    if not install_tl.is_file():
        raise SetupError("install-tl is not in the installer archive")
    final = H / f"texlive-{TEX_VERSION}"
    if final.exists():
        shutil.rmtree(final)
    profile = temp / "texlive.profile"
    profile.write_text(
        "\n".join(
            [
                "selected_scheme scheme-basic",
                f"TEXDIR {final}",
                f"TEXMFHOME {final}/texmf-local",
                f"TEXMFLOCAL {final}/texmf-local",
                f"TEXMFSYSVAR {final}/texmf-var",
                f"TEXMFSYSCONFIG {final}/texmf-config",
                f"TEXMFVAR {final}/texmf-var",
                f"TEXMFCONFIG {final}/texmf-config",
                "binary_x86_64-linux 1",
                "instopt_adjustrepo 0",
                "instopt_adjustpath 0",
                "instopt_letter 0",
                "instopt_portable 0",
                "instopt_write18_restricted 1",
                "tlpdbopt_install_docfiles 0",
                "tlpdbopt_install_srcfiles 0",
                "tlpdbopt_create_formats 1",
                "tlpdbopt_post_code 0",
                "tlpdbopt_file_assocs 0",
                f"tlpdbopt_sys_bin {final}/bin",
                f"tlpdbopt_sys_info {final}/share/info",
                f"tlpdbopt_sys_man {final}/share/man",
            ]
        )
        + "\n"
    )
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(temp),
        "TMPDIR": str(temp),
        "LANG": "C.UTF-8",
        "TEXLIVE_INSTALL_NO_WELCOME": "1",
        "TEXLIVE_INSTALL_NO_RESUME": "1",
        "TEXLIVE_INSTALL_ENV_NOCHECK": "1",
    }
    try:
        r = subprocess.run(
            [
                str(install_tl),
                "-repository",
                repo,
                "-profile",
                str(profile),
                "-no-interaction",
            ],
            cwd=temp,
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=1800,
            check=False,
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(final)
        raise SetupError("install-tl did not end in 1800 seconds") from None
    if r.returncode or not (final / "bin/x86_64-linux/lualatex").is_file():
        tail = "\n".join((r.stdout + "\n" + r.stderr).splitlines()[-18:])
        shutil.rmtree(final)
        raise SetupError(f"install-tl ended with code {r.returncode}: {tail[-900:]}")
    tlmgr = final / "bin/x86_64-linux/tlmgr"
    tlm_env = {
        "PATH": f"{final}/bin/x86_64-linux:{(os.environ.get('PATH', '/usr/bin:/bin'))}",
        "HOME": str(temp),
        "TMPDIR": str(temp),
        "LANG": "C.UTF-8",
        "TEXMFHOME": f"{final}/texmf-local",
    }
    try:
        add = subprocess.run(
            [str(tlmgr), "-repository", repo, "install", *TEX_ADDITIONAL_PACKAGES],
            cwd=temp,
            env=tlm_env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=900,
            check=False,
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(final)
        raise SetupError("tlmgr did not end in 900 seconds") from None
    if add.returncode:
        tail = "\n".join((add.stdout + "\n" + add.stderr).splitlines()[-15:])
        shutil.rmtree(final)
        raise SetupError(f"tlmgr ended with code {add.returncode}: {tail[-800:]}")
    installed_db = final / "tlpkg/texlive.tlpdb"
    if not installed_db.is_file():
        raise SetupError("installed texlive.tlpdb is missing")
    installed = text_of_dir(installed_db)
    expected = set(TEX_PACKAGE_NAMES)
    actual = set(installed)
    if actual != expected:
        raise SetupError(
            f"installed TeX packages differ from the expected set: missing {sorted(expected - actual)}, "
            f"extra {sorted(actual - expected)}"
        )
    snapshot = parse_tlpdb_revisions(tlpdb_snapshot)
    for name, rev in installed.items():
        want = snapshot.get(name)
        if want and rev and rev != want:
            raise SetupError(
                f"TeX package {name} installed at revision {rev}, pinned snapshot says {want}"
            )
    for name, rev in EXPECTED_TEX_REVISIONS.items():
        if installed.get(name) != rev:
            raise SetupError(
                f"TeX package {name} is at revision {installed.get(name)}, expected {rev}"
            )
    if not (final / "texmf-dist/fonts/opentype/public/lm-math/latinmodern-math.otf").is_file():
        raise SetupError("Latin Modern Math font is missing from texlive")
    install_tl.unlink() if install_tl.exists() else None
    mark(H, "texlive")
    print(f"texlive: {TEX_VERSION} ready ({len(installed)} packages)")


CONVERT_PROGRAM = """\
import json
import sys
from pathlib import Path

from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable

src = Path(sys.argv[1])
dst = Path(sys.argv[2])
max_err_em = float(sys.argv[3])
font = TTFont(src)
source_has_math = "MATH" in font
upem = font["head"].unitsPerEm
glyph_order = font.getGlyphOrder()
glyph_set = font.getGlyphSet()
glyf = newTable("glyf")
glyf.glyphs = {}
glyf.glyphOrder = glyph_order
for name in glyph_order:
    pen = TTGlyphPen(glyph_set)
    glyph_set[name].draw(Cu2QuPen(pen, upem * max_err_em, reverse_direction=True))
    glyf.glyphs[name] = pen.glyph()
font["glyf"] = glyf
font["loca"] = newTable("loca")
del font["CFF "]
font.sfntVersion = "\\x00\\x01\\x00\\x00"
font.save(dst)
check = TTFont(dst)
if (
    check.sfntVersion != "\\x00\\x01\\x00\\x00"
    or "glyf" not in check
    or "CFF " in check
    or check["maxp"].numGlyphs != len(glyph_order)
):
    raise SystemExit("the converted font is not a TrueType glyph font")
print(json.dumps({"math": source_has_math, "kept_math": "MATH" in check}))
"""


def convert_otf(src: Path, dst: Path, temp: Path, python: Path) -> dict[str, bool]:
    """Write a TrueType copy of src at dst with cu2qu curves, max error 0.5 in 1000."""
    script = temp / "convert_otf.py"
    if not script.is_file():
        script.write_text(CONVERT_PROGRAM, encoding="utf-8")
    r = subprocess.run(
        [
            str(python),
            "-I",
            "-B",
            str(script),
            str(src),
            str(dst),
            str(CU2QU_ERROR_PER_EM),
        ],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if r.returncode:
        lines = (r.stderr or r.stdout).strip().splitlines()
        detail = lines[-1] if lines else f"code {r.returncode}"
        raise SetupError(f"cannot convert {src.name} to TrueType: {detail[:400]}")
    lines = r.stdout.strip().splitlines()
    try:
        return json.loads(lines[-1])
    except (ValueError, IndexError) as e:
        raise SetupError(f"conversion of {src.name} gave no result: {e}") from e


def fonts_outdated(H: Path) -> bool:
    """A ready fonts folder from before the TrueType copies has Latin Modern text but no copies."""
    fonts = H / "fonts"
    if not fonts.is_dir() or not any((fonts / name).is_file() for name in LM_TEXT_FONT_FILES):
        return False
    return any(
        not (fonts / Path(name).with_suffix(".ttf")).is_file() for name in LM_TEXT_FONT_FILES
    )


def build_fonts(H: Path, temp: Path) -> None:
    if is_ready(H, "fonts") and not fonts_outdated(H):
        print("fonts: already present")
        return
    stage = temp / "fonts"
    stage.mkdir()
    inter = fetch(next(r for r in PINS if r["id"] == "inter"), temp)
    source = fetch(next(r for r in PINS if r["id"] == "source-sans-3"), temp)
    stix_zip = fetch(next(r for r in PINS if r["id"] == "stix"), temp)
    inter_license = fetch(next(r for r in LICENSE_FILES if r["id"] == "source-sans-license"), temp)
    gust = fetch(next(r for r in LICENSE_FILES if r["id"] == "gust-font-license"), temp)
    with ZipFile(inter) as z:
        for src, dest in {
            "extras/ttf/Inter-Regular.ttf": "Inter-Regular.ttf",
            "extras/ttf/Inter-Italic.ttf": "Inter-Italic.ttf",
            "extras/ttf/Inter-Medium.ttf": "Inter-Medium.ttf",
            "extras/ttf/Inter-SemiBold.ttf": "Inter-SemiBold.ttf",
            "extras/ttf/Inter-Bold.ttf": "Inter-Bold.ttf",
            "LICENSE.txt": "LICENSE-Inter.txt",
        }.items():
            write_bytes(stage / dest, z.read(src))
    with ZipFile(source) as z:
        for src, dest in {
            "TTF/SourceSans3-Regular.ttf": "SourceSans3-Regular.ttf",
            "TTF/SourceSans3-It.ttf": "SourceSans3-It.ttf",
            "TTF/SourceSans3-Medium.ttf": "SourceSans3-Medium.ttf",
            "TTF/SourceSans3-Semibold.ttf": "SourceSans3-Semibold.ttf",
            "TTF/SourceSans3-Bold.ttf": "SourceSans3-Bold.ttf",
        }.items():
            write_bytes(stage / dest, z.read(src))
    write_bytes(stage / "LICENSE-SourceSans3.txt", inter_license.read_bytes())
    write_bytes(stage / "LICENSE-LatinModern.txt", gust.read_bytes())
    with ZipFile(stix_zip) as outer:
        ofl = outer.read("stixfonts-2.13b171/OFL.txt")
        nested_bytes = outer.read("stixfonts-2.13b171/zipfiles/static_otf.zip")
    nested_hash = hashlib.sha256(nested_bytes).hexdigest()
    if (
        len(nested_bytes) != 2151632
        or nested_hash != "b5ec34636e117ec97e71e6b89ad2718618184329bbb3d3be5d1e3b0f8ed52789"
    ):
        raise SetupError("STIX nested static_otf.zip does not match its pinned size and sha256")
    with ZipFile(io.BytesIO(nested_bytes)) as nested:
        font = nested.read("static_otf/STIXTwoMath-Regular.otf")
    font_hash = hashlib.sha256(font).hexdigest()
    if (
        len(font) != 838652
        or font_hash != "3a5f3f26f40d5698b3c62dd085d48d6663696a3f80825aab8b553d5097518e8c"
    ):
        raise SetupError("STIXTwoMath-Regular.otf does not match its pinned size and sha256")
    write_bytes(stage / "STIXTwoMath-Regular.otf", font)
    write_bytes(stage / "LICENSE-STIX.txt", ofl)
    lm_files = list(LM_TEXT_FONT_FILES)
    lm_base = None
    for root in tex_candidates(H):
        candidate = root / "texmf-dist/fonts/opentype/public"
        if (candidate / "lm-math/latinmodern-math.otf").is_file():
            lm_base = candidate
            break
    if lm_base is None:
        raise SetupError(
            "Latin Modern OpenType fonts are not in texlive; install texlive or point AMG_LLM_TO_IMAGE_TEX at it"
        )
    for name in lm_files:
        src = lm_base / "lm" / name
        if not src.is_file():
            raise SetupError(f"Latin Modern font {name} is missing from texlive")
        write_bytes(stage / name, src.read_bytes())
    write_bytes(
        stage / "latinmodern-math.otf",
        (lm_base / "lm-math/latinmodern-math.otf").read_bytes(),
    )
    python = H / "python-3.12/bin/python"
    if not python.is_file():
        raise SetupError("the TrueType font conversion needs python-3.12, which is not built")
    for src in sorted(stage.glob("*.otf")):
        dst = src.with_suffix(".ttf")
        result = convert_otf(src, dst, temp, python)
        if src.name in MATH_FONT_NAMES and result["math"] and not result["kept_math"]:
            dst.unlink()
            print(f"fonts: {src.name} lost its MATH table; keeping the OpenType font")
    target = H / "fonts"
    if target.exists():
        shutil.rmtree(target)
    replace_dir(stage, target)
    write_font_configs(target)
    mark(H, "fonts")
    print("fonts: ready")


def write_font_configs(fonts: Path) -> None:
    font_dir = str(fonts)
    conf = (
        '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n<fontconfig>\n'
        f"  <!-- Only the fonts of this folder; set FONTCONFIG_FILE to this file. -->\n  <dir>{font_dir}</dir>\n"
        '  <match target="font">\n    <edit name="antialiased" mode="assign"><bool>true</bool></edit>\n  </match>\n'
        '  <match target="font">\n    <edit name="hinting" mode="assign"><bool>true</bool></edit>\n  </match>\n</fontconfig>\n'
    )
    families = {
        "Inter": [
            (400, "normal", "Inter-Regular.ttf"),
            (400, "italic", "Inter-Italic.ttf"),
            (500, "normal", "Inter-Medium.ttf"),
            (600, "normal", "Inter-SemiBold.ttf"),
            (700, "normal", "Inter-Bold.ttf"),
        ],
        "Source Sans 3": [
            (400, "normal", "SourceSans3-Regular.ttf"),
            (400, "italic", "SourceSans3-It.ttf"),
            (500, "normal", "SourceSans3-Medium.ttf"),
            (600, "normal", "SourceSans3-Semibold.ttf"),
            (700, "normal", "SourceSans3-Bold.ttf"),
        ],
        "STIX Two Math": [(400, "normal", "STIXTwoMath-Regular.otf")],
        "Latin Modern Roman": [
            (400, "normal", "lmroman10-regular.otf"),
            (400, "italic", "lmroman10-italic.otf"),
            (700, "normal", "lmroman10-bold.otf"),
            (700, "italic", "lmroman10-bolditalic.otf"),
        ],
        "Latin Modern Mono": [
            (400, "normal", "lmmono10-regular.otf"),
            (400, "italic", "lmmono10-italic.otf"),
            (700, "normal", "lmmonolt10-bold.otf"),
        ],
        "Latin Modern Math": [(400, "normal", "latinmodern-math.otf")],
    }
    css = ["/* Local @font-face declarations on file paths (fonts of the setup folder). */"]
    for family, faces in families.items():
        for weight, style, name in faces:
            chosen = Path(name).with_suffix(".ttf").name
            if name.endswith(".otf") and not (fonts / chosen).is_file():
                chosen = name
            fmt = "opentype" if chosen.endswith(".otf") else "truetype"
            css.append(
                f'@font-face {{ font-family: "{family}"; font-weight: {weight}; font-style: {style};\n  src: url("{font_dir}/{chosen}") format("{fmt}"); }}'
            )
    (fonts / "fonts.conf").write_text(conf, encoding="utf-8")
    (fonts / "fonts.css").write_text("\n".join(css) + "\n", encoding="utf-8")


def tar_member_bytes(tf: tarfile.TarFile, name: str) -> bytes:
    f = tf.extractfile(name)
    if f is None:
        raise SetupError(f"archive member {name} cannot be read")
    return f.read()


def build_icons(H: Path, temp: Path) -> None:
    if is_ready(H, "icons"):
        print("icons: already present")
        return
    lucide_rec = next(r for r in PINS if r["id"] == "lucide-static")
    tabler_rec = next(r for r in PINS if r["id"] == "tabler-icons")
    health_rec = next(r for r in PINS if r["id"] == "healthicons")
    lucide = fetch(lucide_rec, temp)
    tabler = fetch(tabler_rec, temp)
    health = fetch(health_rec, temp)
    stage = temp / "icons"
    stage.mkdir()
    rows: list[tuple[str, str, str, str]] = []

    def clean_words(values: list[str]) -> list[str]:
        out: list[str] = []
        for value in values:
            w = str(value).strip().lower()
            if w and w not in out:
                out.append(w)
        return out

    # Lucide: the 2,537 SVG icons, their tag list, the ISC/MIT licence.
    with tarfile.open(lucide, mode="r:*") as tf:
        tags_obj = __import__("json").loads(tar_member_bytes(tf, "package/tags.json"))
        svgs: dict[str, bytes] = {}
        licence = tar_member_bytes(tf, "package/LICENSE")
        for m in tf.getmembers():
            if not m.isfile():
                continue
            if (
                m.name.startswith("package/icons/")
                and m.name.count("/") == 2
                and m.name.endswith(".svg")
            ):
                stem = m.name.rsplit("/", 1)[1][:-4]
                svgs[stem] = tar_member_bytes(tf, m.name)
    if len(svgs) != 2537:
        raise SetupError(f"Lucide has {len(svgs)} curated icons, expected 2537")
    if (
        hashlib.sha256(licence).hexdigest()
        != "b495047bd93a9b06913511076f504daba17d5bbeb3e0650f3bb53a4220329c57"
    ):
        raise SetupError("Lucide LICENSE differs from its pinned sha256")
    write_bytes(stage / "LICENSE-Lucide.txt", licence)
    (stage / "lucide").mkdir()
    for stem in sorted(svgs):
        write_bytes(stage / "lucide" / f"{stem}.svg", svgs[stem])
    for stem in sorted(svgs):
        tags = clean_words(tags_obj.get(stem, []) if isinstance(tags_obj, dict) else [])
        words = [stem.replace("-", " "), *tags]
        desc = ",".join(words)
        rows.append((f"lucide/{stem}", "lucide", f"lucide/{stem}.svg", desc))

    # Tabler: the 5,750 outline SVG icons, categories and tags, the MIT licence.
    with tarfile.open(tabler, mode="r:*") as tf:
        meta_obj = __import__("json").loads(tar_member_bytes(tf, "package/icons.json"))
        svgs = {}
        licence = tar_member_bytes(tf, "package/LICENSE")
        for m in tf.getmembers():
            if not m.isfile():
                continue
            if (
                m.name.startswith("package/icons/outline/")
                and m.name.count("/") == 3
                and m.name.endswith(".svg")
            ):
                stem = m.name.rsplit("/", 1)[1][:-4]
                svgs[stem] = tar_member_bytes(tf, m.name)
    if len(svgs) != 5750:
        raise SetupError(f"Tabler has {len(svgs)} curated icons, expected 5750")
    if (
        hashlib.sha256(licence).hexdigest()
        != "b740a1d46122672da62833e97f7e7c8a13fa85cbc7445b584b297cc00dde93db"
    ):
        raise SetupError("Tabler LICENSE differs from its pinned sha256")
    write_bytes(stage / "LICENSE-Tabler.txt", licence)
    (stage / "tabler").mkdir()
    for stem in sorted(svgs):
        write_bytes(stage / "tabler" / f"{stem}.svg", svgs[stem])
    for stem in sorted(svgs):
        entry = meta_obj.get(stem) if isinstance(meta_obj, dict) else None
        words = [stem.replace("-", " ")]
        if isinstance(entry, dict):
            category = str(entry.get("category", "")).strip().lower()
            if category and category not in words:
                words.append(category)
            for tag in clean_words(entry.get("tags", [])):
                if tag not in words:
                    words.append(tag)
        desc = ",".join(words)
        rows.append((f"tabler/{stem}", "tabler", f"tabler/{stem}.svg", desc))

    # Healthicons: the 776 outline and 776 filled SVG icons, metadata words, the CC0/MIT licence.
    with tarfile.open(health, mode="r:*") as tf:
        health_meta_obj = __import__("json").loads(
            tar_member_bytes(tf, "package/public/icons/meta-data.json")
        )
        licence = tar_member_bytes(tf, "package/LICENSE")
        sets: dict[str, dict[str, bytes]] = {
            "healthicons": {},
            "healthicons-filled": {},
        }
        for m in tf.getmembers():
            if (
                not m.isfile()
                or not m.name.startswith("package/public/icons/svg/")
                or not m.name.endswith(".svg")
            ):
                continue
            rest = m.name[len("package/public/icons/svg/") :]
            parts = rest.split("/")
            if len(parts) < 2:
                continue
            variant = parts[0]
            stem = parts[-1][:-4]
            if variant == "outline":
                sets["healthicons"][stem] = tar_member_bytes(tf, m.name)
            elif variant == "filled":
                sets["healthicons-filled"][stem] = tar_member_bytes(tf, m.name)
    for setname, svgs in sets.items():
        if len(svgs) != 776:
            raise SetupError(f"Healthicons {setname} has {len(svgs)} curated icons, expected 776")
    if (
        hashlib.sha256(licence).hexdigest()
        != "d36196c6c2b0a983415778adddf81bfe63c51f408e707a36fa2b029d65e92d06"
    ):
        raise SetupError("Healthicons LICENSE differs from its pinned sha256")
    write_bytes(stage / "LICENSE-Healthicons.txt", licence)
    health_meta: dict[str, dict[str, Any]] = {}
    if isinstance(health_meta_obj, list):
        for item in health_meta_obj:
            if isinstance(item, dict) and item.get("path"):
                health_meta[str(item["path"]).rsplit("/", 1)[-1]] = item
    descriptions: dict[str, str] = {}
    for stem in sorted(sets["healthicons"]):
        words = [stem]
        entry = health_meta.get(stem)
        if isinstance(entry, dict):
            title = str(entry.get("title", "")).strip().lower()
            if title and title not in words:
                words.append(title)
            category = str(entry.get("category", "")).strip().lower()
            if category and category not in words:
                words.append(category)
            for tag in clean_words(entry.get("tags", [])):
                if tag not in words:
                    words.append(tag)
        descriptions[stem] = ",".join(words)
    for setname in ("healthicons", "healthicons-filled"):
        (stage / setname).mkdir()
        for stem in sorted(sets[setname]):
            write_bytes(stage / setname / f"{stem}.svg", sets[setname][stem])
        for stem in sorted(sets[setname]):
            rows.append(
                (
                    f"{setname}/{stem}",
                    setname,
                    f"{setname}/{stem}.svg",
                    descriptions[stem],
                )
            )
    order = {"healthicons": 0, "healthicons-filled": 1, "lucide": 2, "tabler": 3}
    rows.sort(key=lambda row: (order[row[1]], row[0]))
    stage.joinpath("names.tsv").write_text(
        "\n".join("\t".join(row) for row in rows) + "\n", encoding="utf-8"
    )
    target = H / "icons"
    if target.exists():
        shutil.rmtree(target)
    replace_dir(stage, target)
    mark(H, "icons")
    print(f"icons: ready ({len(rows)} icons)")


def print_list(H: Path) -> None:
    for r in PINS:
        print(f"package {r['id']} {r['version']} {r['size']} {r['sha256']} {r['url']}")
    for r in LICENSE_FILES:
        print(f"license {r['id']} {r['size']} {r['sha256']} {r['url']}")
    names = TEX_PACKAGE_NAMES
    db = tex_root(H) / "tlpkg/texlive.tlpdb"
    if db.is_file():
        live = text_of_dir(db)
        if live:
            names = list(live)
    print(f"TeX packages ({len(names)}): " + " ".join(names))


SMALL_SOURCES = {
    "svg": {
        "figure.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2048 900" font-family="Inter" font-size="38" fill="#1F2933">\n'
        '<rect width="2048" height="900" fill="#FFFFFF"/>\n'
        '<g data-box="a"><rect x="100" y="300" width="360" height="140" rx="14" fill="#F5F7FA"/><text x="280" y="386" text-anchor="middle">Hello</text></g>\n'
        '<g data-box="b"><rect x="800" y="300" width="360" height="140" rx="14" fill="#F5F7FA"/><text x="980" y="386" text-anchor="middle">World</text></g>\n'
        '<path data-from="a" data-to="b" data-ports="right,left"/>\n</svg>\n'
    },
    "html": {
        "figure.html": "<style>#figure { height: 900px; padding: 16px; display: flex; gap: 78px; align-items: center; }\n"
        ".card { padding: 20px 32px; }</style>\n"
        '<div id="figure"><div class="card" data-box="a">Hello</div><div class="card" data-box="b">World</div>\n'
        '<x-arrow from="a" to="b" ports="right,left"></x-arrow></div>\n'
    },
    "tikz": {
        "figure.tex": "\\documentclass[tikz,border=0pt]{standalone}\n\\usepackage{paperfig}\n\\begin{document}\n"
        "\\begin{paperpicture}{396}{222.75}\n"
        "\\node[card] (a) at (100,111) {Hello};\n\\node[card] (b) at (296,111) {World};\n"
        "\\Arrow{a.east}{b.west}\n\\end{paperpicture}\n\\end{document}\n"
    },
    "d2": {
        "figure.d2": "direction: right\na: Hello\nb: World\na -> b\n",
        "parts.json": '{"size":"16:9","style":{"font":"Inter","palette":"quietBlue"},"parts":{}}\n',
    },
    "kit": {
        "figure.json": '{"size":"16:9","style":{"font":"Inter","palette":"quietBlue"},"root":{"id":"all","row":[\n'
        '{"id":"a","part":"card","title":"Hello"},{"id":"b","part":"card","title":"World"}]},\n'
        '"arrows":[{"from":"a.right","to":"b.left"}]}\n'
    },
}


def check(H: Path) -> int:
    failed = 0
    with tempfile.TemporaryDirectory(prefix="amg-image-check-") as tmp:
        base = Path(tmp)
        env = os.environ.copy()
        env["AMG_LLM_TO_IMAGE_HOME"] = str(H)
        env["HOME"] = tmp
        env["TMPDIR"] = tmp
        for tool, sources in SMALL_SOURCES.items():
            src = base / tool / "src"
            out = base / tool / "out"
            src.mkdir(parents=True)
            for name, text in sources.items():
                src.joinpath(name).write_text(text, encoding="utf-8")
            call = [TOOLS / tool / "bin/render", src, out]
            try:
                r = subprocess.run(
                    [str(c) for c in call],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                print(f"{tool} failed: render did not end in 90 seconds")
                failed += 1
                continue
            ok = (
                r.returncode == 0
                and (out / "figure.png").is_file()
                and (out / "scene.json").is_file()
            )
            if ok:
                print(f"{tool} ok")
            else:
                msg = (r.stderr or r.stdout).strip().splitlines()
                print(f"{tool} failed: {(msg[-1] if msg else f'code {r.returncode}')[:240]}")
                failed += 1
    return 1 if failed else 0


def run_setup(H: Path) -> int:
    parts = [
        ("chromium", build_chromium),
        ("node", build_node),
        ("npm", build_npm),
        ("d2", build_d2),
        ("python", build_python),
        ("texlive", build_tex),
        ("fonts", build_fonts),
        ("icons", build_icons),
    ]
    missing = [
        name
        for name, _ in parts
        if (
            not is_ready(H, name)
            or (name == "fonts" and fonts_outdated(H))
            or (name == "python" and python_outdated(H))
        )
        and not (name == "chromium" and os.environ.get("AMG_LLM_TO_IMAGE_CHROMIUM"))
        and not (name == "texlive" and os.environ.get("AMG_LLM_TO_IMAGE_TEX"))
    ]
    if H.is_dir() and not missing:
        print(f"SETUP READY {H}", flush=True)
        return 0
    try:
        H.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix=".setup-", dir=H))
    except OSError as e:
        print(
            f"SETUP FAILED home: cannot write temporary files in AMG_LLM_TO_IMAGE_HOME {H} "
            f"(read-only or not writable): {e}; missing parts: {', '.join(missing)}",
            flush=True,
        )
        return 1
    try:
        for name, builder in parts:
            try:
                builder(H, temp)
            except Exception as e:
                print(f"SETUP FAILED {name}: {str(e)[:600]}", flush=True)
                return 1
        print(f"SETUP READY {H}", flush=True)
        return 0
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def main() -> int:
    args = sys.argv[1:]
    H = setup_home()
    if args == ["--list"]:
        print_list(H)
        return 0
    if args == ["--check"]:
        return check(H)
    if args:
        if len(args) == 1 and not args[0].startswith("-"):
            H = Path(args[0]).expanduser().resolve()
            os.environ["AMG_LLM_TO_IMAGE_HOME"] = str(H)
        else:
            print((__doc__ or "").strip(), file=sys.stderr)
            return 2
    return run_setup(H)


if __name__ == "__main__":
    sys.exit(main())
