#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec .venv/bin/python -m lingua_engine.server --host 0.0.0.0 --port "${PORT:-8765}"
