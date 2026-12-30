#!/usr/bin/env bash
# setup.sh [DIRECTORY]
# setup.sh --list
# setup.sh --check
set -euo pipefail

HERE=$(dirname -- "${BASH_SOURCE[0]}")
exec python3 -I "$HERE/lib/setup_main.py" "$@"
