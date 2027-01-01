#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"

if command -v ruff >/dev/null 2>&1; then
  ruff check src tests
fi

# Integridad del dataset publicado y del manifiesto MCP (mismo validador que la CI).
"$PYTHON" -m itv_es.data.integridad
"$PYTHON" -m itv_es.data.integridad --manifiesto

if "$PYTHON" -m pytest --version >/dev/null 2>&1; then
  "$PYTHON" -m pytest -q
else
  "$PYTHON" -m unittest discover -s tests
fi

"$PYTHON" -m itv_es.cli --version >/dev/null
