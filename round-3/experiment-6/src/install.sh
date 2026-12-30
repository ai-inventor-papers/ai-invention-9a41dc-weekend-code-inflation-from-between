#!/usr/bin/env bash
set -euo pipefail
uv venv .venv --python=3.12
uv pip install --python .venv/bin/python -r requirements.lock
