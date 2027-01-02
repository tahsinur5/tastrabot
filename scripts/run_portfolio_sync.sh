#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ -f .env ]; then
  set -a
  # shellcheck source=/dev/null
  source .env
  set +a
fi

if [[ ! -x .venv/bin/python ]]; then
  echo "Missing .venv. Run: uv venv && uv pip install -e \".[dev]\"" >&2
  exit 1
fi

exec .venv/bin/python -m trading_bot --sync-portfolio
