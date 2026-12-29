#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required: https://docs.astral.sh/uv/" >&2
  exit 1
fi

mkdir -p scratch/dump scratch/meta logs results

if [ ! -d .venv ]; then
  uv venv .venv --python=3.12
fi
uv pip install --python .venv/bin/python -r pyproject.toml

if [ ! -f scratch/askubuntu.com.7z ]; then
  curl -L --fail --retry 3 --continue-at - \
    -o scratch/askubuntu.com.7z "https://archive.org/download/stackexchange/askubuntu.com.7z"
fi
if [ ! -f scratch/meta/ia_meta.json ]; then
  curl -L --fail --retry 3 -o scratch/meta/ia_meta.json "https://archive.org/metadata/stackexchange"
fi

if [ ! -f scratch/dump/Posts.xml ] || [ ! -f scratch/dump/PostHistory.xml ]; then
  .venv/bin/python -I - <<'PY'
from pathlib import Path
from py7zr import SevenZipFile

out = Path("scratch/dump")
out.mkdir(parents=True, exist_ok=True)
with SevenZipFile("scratch/askubuntu.com.7z") as z:
    names = set(z.getnames())
    targets = ["Posts.xml", "PostHistory.xml"]
    missing = [t for t in targets if t not in names]
    if missing:
        raise SystemExit(f"archive is missing expected members: {missing}")
    z.extract(path=str(out), targets=targets, recursive=False)
PY
fi

exec .venv/bin/python -I method.py "$@"
