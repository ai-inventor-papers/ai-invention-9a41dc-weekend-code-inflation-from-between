#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
bash install.sh
.venv/bin/python method.py
.venv/bin/python method.py --finalize
.venv/bin/python results/audit_from_logs.py
