## tastrabot

Personal trading bot for US stocks (Telegram alerts + periodic reports).

### Local setup (Python 3.11+)

Preferred: `uv` (fast, simple; no Poetry).

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
cp .env.example .env
```

### Run tests

```bash
uv run pytest
```

### Pre-commit (lint/format on commit)

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

### Secrets

- Keep real secrets in `.env` only (it is ignored by git).
- Prefer OSS and services with free tiers unless explicitly upgrading (see `docs/plan.md`).

### Notes

- If you don’t have `uv`: `brew install uv` (macOS) or see the `uv` docs for other platforms.
- Fallback (no `uv`): use `python -m venv .venv` + `pip install -e ".[dev]"`.

### Local storage (SQLite)

By default (`STORE_BACKEND=sqlite`) the bot stores all data locally in
`data/tastrabot.db`. The schema is created automatically on first start.

Seed portfolio and wishlist tickers:

```bash
.venv/bin/python scripts/seed_local_db.py \
  --portfolio AAPL=10 \
  --portfolio MSFT=5 \
  --wishlist NVDA \
  --wishlist TSLA=250
```

Inspect current rows without changing anything:

```bash
.venv/bin/python scripts/seed_local_db.py
```

Set `STORE_BACKEND=supabase` (with `SUPABASE_URL` and `SUPABASE_SECRET_KEY`) to
use the cloud database instead. `SQLITE_PATH` overrides the database path.

### Run as launchd service (macOS)

```bash
./scripts/install_launchd.sh
```

Logs are written to `~/Library/Logs/tastrabot/`.

### Daily Digest (Local)

Run one-off digest locally using the script:

```bash
scripts/run_daily_digest.sh 24
```

Or use Make:

```bash
make digest DIGEST_HOURS=24
```

The script loads `.env` automatically (if present) and then runs:
`python -m trading_bot --digest --digest-hours <hours>`.

Current cap: digest lookback is limited to `24` hours.
Default digest mode is compact, and it considers up to `200` recent events per run.
