# Licences and pinned files of aii-fig-gen/drawing

The own programs, sheets and invented example sources are original to this project. Everything
else is fetched by `scripts/setup.sh` from official releases into the setup folder
`${AMG_LLM_TO_IMAGE_HOME:-$HOME/.cache/amg-llm-to-image}`. Every download is pinned by exact
version, byte size and SHA-256; the licence files of the downloaded packages stay beside the
installed files. `setup.sh --list` prints the pins and the TeX package names.

## Chromium headless shell

Chrome for Testing `chrome-headless-shell` 161.0.8219.4, official Linux x64 zip, 138014538 bytes,
sha256 `5a72bbd73f9031eaca95a604d8e0c2a88286bf35109f2036928ca28c0152a430`,
`https://storage.googleapis.com/chrome-for-testing-public/161.0.8219.4/linux64/chrome-headless-shell-linux64.zip`.
Chromium's BSD-style licence and third-party notices are `LICENSE.headless_shell` and `ABOUT` in
`chromium-161.0.8219.4/`.

## Node.js

Node.js v26.12.1 official Linux x64 tar, 34122264 bytes,
sha256 `6170b2d474e1c626f43cff3adc118df9fe3b573258a4fc3d850c8dbc6b079bbd`,
`https://nodejs.org/dist/v26.12.1/node-v26.12.1-linux-x64.tar.xz`.
Node's MIT licence and bundled third-party notices are `LICENSE` in `node-26.12.1/`.

## npm packages

Official registry tarballs, installed without running any npm script. Each directory keeps its
`LICENSE`.

- playwright-core 1.66.1, 3275857 bytes, Apache-2.0,
  sha256 `278b23535e0c0047aba3e773dc6733320afcc029d045664ee56b6e0d272ec743`.
- commander 15.1.0, 52575 bytes, MIT,
  sha256 `308f16a324f6d0c889c1a388858868d84e1b4eb4e2bf856caa001f01c1c55bdf`.
- katex 0.19.1, 1499956 bytes, MIT (including its fonts),
  sha256 `24da5a599eb2fcede2e270b99a6ff48bca816beecc95feeb84e8cccbd1bb34fd`.
- harfbuzzjs 1.6.4, 500748 bytes, MIT wording,
  sha256 `79451cab97566a87d0d9ed21127bea01e87361f8d8dbf76256cb018b05fdcfd0`.
- yaml 2.9.1, 112114 bytes, ISC wording,
  sha256 `4ef6c54cf559b8a207b7b518378230805a1c84af239b14960e8c67c7d59de5d3`.
- libavoid-js 0.5.0, 334184 bytes, LGPL-2.1,
  sha256 `427d3ae956e60714fd0b432d8bb796b811fc1e589f6e4ce1a3c4abffe6c413c9`.
- fontkit 3.1.1, 191234 bytes, MIT,
  sha256 `bb78e6af4f7aeeba6ef9aca5397dfd1176a025f424874d7692273d8b29a306ed`.

## Fonts

`fonts/` holds the TTFs/OTFs and `fonts.conf`, `fonts.css` with local paths only.

- Inter 4.1, official zip 33707794 bytes,
  sha256 `9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e`,
  `https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip`; SIL Open Font License 1.1,
  `LICENSE-Inter.txt` (from the archive's `LICENSE.txt`).
- Source Sans 3 3.052R, official zip 2478353 bytes,
  sha256 `1b0dd1ec44b39f1dd98bbd153a1a3815f083639874ddee02c842bd601bad3d21`,
  `https://github.com/adobe-fonts/source-sans/releases/download/3.052R/TTF-source-sans-3.052R.zip`;
  SIL Open Font License 1.1, `LICENSE-SourceSans3.txt` from the official tag file
  `https://raw.githubusercontent.com/adobe-fonts/source-sans/3.052R/LICENSE.md` (4579 bytes,
  sha256 `89ad2c4f66dd29127527493e729c31e731f111cf10faf5774c3db9275ed0c22c`).
- STIX Two Math 2.13b171, official tag zip 81640571 bytes,
  sha256 `5d5c2c2461747539c4ddd16d38590b1e422fa932d442a214c4d4c5729d5d04d6`,
  `https://github.com/stipub/stixfonts/archive/refs/tags/v2.13b171.zip`; SIL Open Font License 1.1,
  `LICENSE-STIX.txt` from the archive's `OFL.txt`. The nested official `static_otf.zip` is 2151632
  bytes, sha256 `b5ec34636e117ec97e71e6b89ad2718618184329bbb3d3be5d1e3b0f8ed52789`; the used
  `STIXTwoMath-Regular.otf` is 838652 bytes, sha256
  `3a5f3f26f40d5698b3c62dd085d48d6663696a3f80825aab8b553d5097518e8c`.
- Latin Modern Roman/Mono/Math: official OpenType files installed by TeX Live packages `lm` and
  `lm-math`; GUST Font License 1.1, `LICENSE-LatinModern.txt` from the official
  `https://www.gust.org.pl/projects/e-foundry/licenses/GUST-FONT-LICENSE.txt` (1417 bytes,
  sha256 `5eb61bb836bb1845ef668717cb15b382e997748ce2629e4388cc5e4c3fa4e433`).

## Icons

`icons/` stores Lucide, Tabler outline, Healthicons outline and filled SVGs with `names.tsv`.

- Lucide static 1.96.0 official npm tar, 8365302 bytes,
  sha256 `55faf332b704730797ac13af8158324f35ac6e700076f9850c537d342a21ee58`; 2537 SVGs;
  ISC license with Feather-derived icons under MIT listed in `LICENSE-Lucide.txt`
  (sha256 `b495047bd93a9b06913511076f504daba17d5bbeb3e0650f3bb53a4220329c57`).
- Tabler icons 3.62.0 official npm tar, 1431592 bytes,
  sha256 `f29993e2339f7ab57936494bcd9b9c498e00d5a81936f17e51c42cde1c542016`; 5750 outline SVGs;
  MIT, `LICENSE-Tabler.txt` (sha256
  `b740a1d46122672da62833e97f7e7c8a13fa85cbc7445b584b297cc00dde93db`).
- Healthicons 3.1.0 official npm tar, 4320887 bytes,
  sha256 `bdd671c949d7513739b68f8b8fb7fc9b3dfb6b95843e3f0efaa9a23befe62241`; 776 outline and
  776 filled SVGs; icons CC0-1.0 Universal and website code MIT, `LICENSE-Healthicons.txt`
  (sha256 `d36196c6c2b0a983415778adddf81bfe63c51f408e707a36fa2b029d65e92d06`).

## D2

Terrastruct D2 0.12.0 official Linux amd64 tar, 20652347 bytes,
sha256 `8daa31858e841345798c8b1ab54ef815f07b3f4318f39e764784d23178124001`,
`https://github.com/terrastruct/d2/releases/download/v0.12.0/d2-v0.12.0-linux-amd64.tar.gz`.
`d2-0.12.0/` keeps the release's `LICENSE.txt`: Mozilla Public License 2.0.

## TeX Live 2025

Official frozen historic archive of TeX Live 2025 final:
primary `https://ftp.math.utah.edu/pub/tex/historic/systems/texlive/2025/tlnet-final`,
spare `https://ftp.tu-chemnitz.de/pub/tug/historic/systems/texlive/2025/tlnet-final`, the spare
used only when the primary does not answer. The installer `install-tl-unx.tar.gz` comes from the
2025 folder of the same archive: identifier `tex-installer` version `2025-final`, 5866884 bytes,
sha256 `311df9f1477fd90c520159d1feddc2d6270f010d8349d1f6bdb9461a93b48a5c` (both copies identical);
the archive contains `install-tl-20260301` and its `release-texlive.txt` names version 2025. The
installation profile is scheme-basic, binary x86_64-linux, no docs or source files, into
`texlive-2025/`; `install-tl` and `tlmgr` download packages from the selected pinned frozen
tlnet-final repository (primary, else spare).
The package snapshot for revisions and checksums is `tlpkg/texlive.tlpdb` from that frozen
archive: identifier `tex-tlpdb` version `2025-final`, 20189437 bytes, sha256
`74b5744d2ff1386138d5361d3af49179f921dbbc953e449324d99448af092f41` (both copies identical).
Installed package revision checks include `latex` 76924, `pgf` 78116, `standalone` 77677,
`fontspec` 77677, `unicode-math` 77677, `mathtools` 77677, `siunitx` 77677, `luatex85` 77677,
`lm` 77677, `lm-math` 67718; the installed set of 163 scheme-basic and additional package names
is checked exactly against the installed tlpdb and revisions against the pinned snapshot. Homes
that already hold `texlive-2026/` with its ready mark remain usable: setup loads no second TeX
into them, and the tools select `texlive-2025` if it is present, else `texlive-2026`.
TeX Live is a collection of independently licensed packages: overall copying conditions are
`LICENSE.TL` and `LICENSE.CTAN` in the selected texlive folder (`texlive-2025/` or
`texlive-2026/`), each package keeps its own terms (the LaTeX kernel and PGF are LPPL; LuaTeX
and others retain their free licences).

## Python packages

The Python 3.12 venv `python-3.12/` receives the official wheels below by direct safe zip
extraction (no pip install); each package keeps its licence files in its dist-info.

- pypdfium2 5.16.0, 4119012 bytes,
  sha256 `0e3db86fab2a61f32fee081bad893fd7935bf2ff48f1dadd4d38d53d27058e75`; BSD-3-Clause /
  Apache-2.0, bundled PDFium and dependency licences.
- pdfplumber 0.11.11, 60456 bytes,
  sha256 `81fd7c493ac69a0645a68da49320e4e2cace05d99824439accc7b5b3d955f3bc`; MIT.
- pdfminer.six 20260107, 6592252 bytes,
  sha256 `366585ba97e80dffa8f00cebe303d2f381884d8637af4ce422f1df3ef38111a9`; MIT.
- Pillow 13.0.0, 7144542 bytes,
  sha256 `42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca`; MIT-CMU.
- PyMuPDF 1.26.5, 24064941 bytes,
  sha256 `caad0ffeb63dcc4a29ca40f3c68d7b78d32a932e834b0056b529cc0bdbaaffc9`;
  GNU AGPL-3.0 (Artifex offers commercial licences); its dist-info keeps `COPYING` and
  `METADATA`. It turns PDF pieces into vector SVG and raster pictures into PNG.
- cffi 2.1.1, 221822 bytes,
  sha256 `c1453022f490d2459a11819d83ad1d586e9ff65a12ac3e705ffebd46d3685dcf`; MIT-0.
- charset-normalizer 3.5.3, 257134 bytes,
  sha256 `e5e4785d8a0adeadfbdf75f4efc357911842674651cbafd7e97f69b11ec3cbc6`; MIT.
- cryptography 51.0.1, 4884956 bytes,
  sha256 `aed7bd2c5880af4e8dca50e56433c2f796a024fd6320f6eec904e228fccecae9`;
  Apache-2.0 OR BSD-3-Clause.
- pycparser 3.12, 62600 bytes,
  sha256 `a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e`; BSD-3-Clause.

The complete URLs, sizes and SHA-256 of every wheel and archive are in `setup.sh --list` and
the pin table of `scripts/lib/setup_main.py`.
