#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
bash install.sh
.venv/bin/python src/download_parallel.py
.venv/bin/python src/extract.py
.venv/bin/python method.py --convention block_only --workers 2 --force --finalize-now
