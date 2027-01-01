#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

DIGEST_HOURS="${1:-24}"
MAX_DIGEST_HOURS=24

if ! [[ "$DIGEST_HOURS" =~ ^[0-9]+$ ]] || [ "$DIGEST_HOURS" -le 0 ]; then
  echo "Usage: scripts/run_daily_digest.sh [positive-hours]"
  exit 2
fi
if [ "$DIGEST_HOURS" -gt "$MAX_DIGEST_HOURS" ]; then
  echo "Digest hours must be <= $MAX_DIGEST_HOURS"
  exit 2
fi

if [ -f .env ]; then
  set -a
  # shellcheck source=/dev/null
  source .env
  set +a
fi

uv run python -m trading_bot --digest --digest-hours "$DIGEST_HOURS"
