# TODO

- [ ] Detect major political or other macro events brewing from news, then predict which stocks (portfolio + wishlist) might fluctuate as a result.
- [ ] Fetch and analyze company financial statements (income statement, balance sheet, cash flow, SEC filings) to inform analysis and reports.
- [ ] Resolve company/ETF names to tickers in `/watchlist add` (e.g. Yahoo Finance search with candidate confirmation).
- [ ] Research each newly added portfolio/watchlist ticker and write an initial report to `research/<TICKER>.md` (including whether it looks like a good option).
- [x] Make the runtime fully local first (local SQLite storage, no cloud storage dependency).
- [ ] Add cloud deployment (AWS EC2 + Supabase backend).
- [ ] Add a lightweight local dashboard (on this PC) to show bot health, portfolio, recent events/alerts, and settings.
- [x] Register the Telegram command menu via `setMyCommands` on bot startup.
