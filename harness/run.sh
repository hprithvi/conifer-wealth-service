#!/bin/sh
# Start the harness with this repository's own Python environment (.venv), whatever
# `streamlit` happens to be first on PATH (e.g. Anaconda's, which lacks the engine).
#   sh harness/run.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ ! -x "$ROOT/.venv/bin/streamlit" ]; then
  echo "No .venv found. Create it once with:"
  echo "  python3.12 -m venv .venv && .venv/bin/pip install -e \"backend[dev,harness]\""
  exit 1
fi
cd "$ROOT"
exec "$ROOT/.venv/bin/streamlit" run harness/app.py "$@"
