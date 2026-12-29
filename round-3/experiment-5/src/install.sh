#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
uv venv .venv --python 3.12.14
uv pip install --python .venv/bin/python -r requirements.lock
