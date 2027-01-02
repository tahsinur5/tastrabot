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

### Telegram watchlist commands

- `/watchlist` — list watchlist tickers
- `/watchlist add TICKER [target]` — add or update a ticker (optional target price)
- `/watchlist remove TICKER` — remove a ticker

### Portfolio sync (IBKR Flex + Trading 212)

Portfolio positions are synced daily from all configured brokers and merged by
ticker (quantities summed, average cost weighted). Watchlists remain managed
via Telegram or the seed script.

#### IBKR Flex setup

Portfolio positions are fetched from an IBKR Activity Flex Query using the Flex
Web Service. Watchlists are not available through Flex.

One-time IBKR setup in Client Portal:

1. Open **Performance & Reports → Flex Queries**.
2. Create an **Activity Flex Query** with the **Open Positions** section
   (Summary level is enough). Enable fields **Symbol**, **Position**
   (quantity), **Asset Class**, and **Cost Basis Price**, set XML format, and
   save it. Copy its **Query ID**.
3. Enable **Flex Web Service** and generate a token.

Add the values to `.env`:

```bash
IBKR_FLEX_TOKEN=...
IBKR_FLEX_QUERY_ID=...
```

#### Trading 212 setup

The Trading 212 Public API (beta) is available for Invest and Stocks ISA
accounts. In the Trading 212 app open **Settings → API (Beta)**, generate an API
key pair, and enable the portfolio read permission. Add the credentials to
`.env`:

```bash
T212_API_KEY=...
T212_API_SECRET=...
```

US tickers such as `AAPL_US_EQ` are mapped automatically to `AAPL`. For
non-US instruments, map the T212 ticker to a Yahoo Finance symbol:

```bash
T212_SYMBOL_MAP=SPYLa_EQ=SPYL.AS,4GLDd_EQ=4GLD.DE
```

Run a combined sync manually:

```bash
make sync-portfolio
# or
scripts/run_portfolio_sync.sh
```

The sync replaces the enabled portfolio with current broker positions
(quantity and average cost basis) and disables tickers no longer held. Stock
settings and the watchlist are left untouched. If any configured broker fails,
the whole sync aborts without modifying the stored portfolio. `make sync-ibkr`
still syncs IBKR only.

### Run as launchd service (macOS)

```bash
./scripts/install_launchd.sh
```

This installs the main bot agent (`com.tastrabot.bot`, auto-restart) and the
daily portfolio sync (`com.tastrabot.portfolio-sync`, runs at 23:30 local time
so it lands after the US market close). The installer also removes the old
IBKR-only sync agent (`com.tastrabot.ibkr-sync`).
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
