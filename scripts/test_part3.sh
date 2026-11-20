#!/usr/bin/env bash
# Run from any directory; uses the databases already loaded by loaders/load_all.py.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1
exec "${PYTHON:-python3}" benchmarks/run_part3.py "$@"
