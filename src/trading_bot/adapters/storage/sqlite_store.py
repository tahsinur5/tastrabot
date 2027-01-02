from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from trading_bot.adapters.storage.store import (
    Event,
    EventType,
    PortfolioHolding,
    PortfolioRow,
    StockSettingsRow,
    Store,
    WishlistRow,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS portfolio (
    ticker TEXT PRIMARY KEY,
    quantity REAL NOT NULL DEFAULT 0,
    avg_cost REAL NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS wishlist (
    ticker TEXT PRIMARY KEY,
    target_price REAL NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stock_settings (
    ticker TEXT PRIMARY KEY,
    state TEXT NOT NULL DEFAULT 'WATCH'
        CHECK (state IN ('BUY', 'SELL', 'WATCH')),
    alert_pct REAL NOT NULL DEFAULT 2.0,
    huge_move_pct REAL NOT NULL DEFAULT 5.0,
    cooldown_minutes INTEGER NOT NULL DEFAULT 60,
    news_level TEXT NOT NULL DEFAULT 'NORMAL',
    muted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    ticker TEXT NOT NULL,
    type TEXT NOT NULL,
    severity INTEGER NOT NULL,
    payload TEXT NOT NULL,
    event_time TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS events_ticker_time_idx
    ON events (ticker, event_time DESC);
CREATE INDEX IF NOT EXISTS events_type_time_idx
    ON events (type, event_time DESC);

CREATE TABLE IF NOT EXISTS notifications_sent (
    id TEXT PRIMARY KEY,
    event_id TEXT REFERENCES events(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    dedupe_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS notifications_sent_channel_dedupe_uidx
    ON notifications_sent (channel, dedupe_key);

CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    ticker TEXT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    content TEXT NOT NULL,
    generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class SqliteStore(Store):
    def __init__(self, *, path: str) -> None:
        self._path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            columns = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(portfolio)").fetchall()
            }
            if "avg_cost" not in columns:
                conn.execute("ALTER TABLE portfolio ADD COLUMN avg_cost REAL NULL")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        if self._path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def list_portfolio(self) -> list[PortfolioRow]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT ticker, quantity, avg_cost, enabled FROM portfolio "
                "WHERE enabled = 1 ORDER BY UPPER(ticker) ASC"
            ).fetchall()
        return [
            PortfolioRow(
                ticker=str(r["ticker"]).upper(),
                quantity=float(r["quantity"] or 0),
                enabled=bool(r["enabled"]),
                avg_cost=None if r["avg_cost"] is None else float(r["avg_cost"]),
            )
            for r in rows
        ]

    def replace_portfolio(self, holdings: list[PortfolioHolding]) -> None:
        normalized = {
            holding.ticker.strip().upper(): holding
            for holding in holdings
            if holding.ticker.strip()
        }
        with self._connect() as conn:
            existing = {
                str(r["ticker"]).upper()
                for r in conn.execute("SELECT ticker FROM portfolio").fetchall()
            }
            for ticker, holding in normalized.items():
                conn.execute(
                    "INSERT INTO portfolio (ticker, quantity, avg_cost, enabled) "
                    "VALUES (?, ?, ?, 1) "
                    "ON CONFLICT(ticker) DO UPDATE SET "
                    "quantity = excluded.quantity, "
                    "avg_cost = COALESCE(excluded.avg_cost, portfolio.avg_cost), "
                    "enabled = 1",
                    (ticker, float(holding.quantity), holding.avg_cost),
                )
            stale = existing - normalized.keys()
            for ticker in stale:
                conn.execute(
                    "UPDATE portfolio SET enabled = 0 WHERE ticker = ?",
                    (ticker,),
                )

    def list_wishlist(self) -> list[WishlistRow]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT ticker, target_price, enabled FROM wishlist "
                "WHERE enabled = 1 ORDER BY UPPER(ticker) ASC"
            ).fetchall()
        return [
            WishlistRow(
                ticker=str(r["ticker"]).upper(),
                target_price=(
                    None if r["target_price"] is None else float(r["target_price"])
                ),
                enabled=bool(r["enabled"]),
            )
            for r in rows
        ]

    def upsert_wishlist(
        self,
        ticker: str,
        *,
        target_price: float | None = None,
        enabled: bool = True,
    ) -> None:
        t = _normalize_ticker(ticker)
        if not t:
            raise ValueError("ticker must not be empty")
        with self._connect() as conn:
            if target_price is None:
                conn.execute(
                    "INSERT INTO wishlist (ticker, target_price, enabled) "
                    "VALUES (?, NULL, ?) "
                    "ON CONFLICT(ticker) DO UPDATE SET enabled = excluded.enabled",
                    (t, int(enabled)),
                )
            else:
                conn.execute(
                    "INSERT INTO wishlist (ticker, target_price, enabled) "
                    "VALUES (?, ?, ?) "
                    "ON CONFLICT(ticker) DO UPDATE SET "
                    "target_price = excluded.target_price, "
                    "enabled = excluded.enabled",
                    (t, float(target_price), int(enabled)),
                )

    def remove_wishlist(self, ticker: str) -> bool:
        t = _normalize_ticker(ticker)
        if not t:
            return False
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM wishlist WHERE ticker = ?", (t,))
            return cursor.rowcount > 0

    def get_stock_settings(self, ticker: str) -> StockSettingsRow | None:
        t = ticker.upper()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM stock_settings WHERE ticker = ?", (t,)
            ).fetchone()
        if row is None:
            return None
        return _row_to_stock_settings(row)

    def upsert_stock_settings(
        self,
        ticker: str,
        *,
        state: str | None = None,
        alert_pct: float | None = None,
        huge_move_pct: float | None = None,
        cooldown_minutes: int | None = None,
        news_level: str | None = None,
        muted: bool | None = None,
    ) -> None:
        t = ticker.upper()
        fields: dict[str, Any] = {}
        if state is not None:
            fields["state"] = state
        if alert_pct is not None:
            fields["alert_pct"] = alert_pct
        if huge_move_pct is not None:
            fields["huge_move_pct"] = huge_move_pct
        if cooldown_minutes is not None:
            fields["cooldown_minutes"] = cooldown_minutes
        if news_level is not None:
            fields["news_level"] = news_level
        if muted is not None:
            fields["muted"] = int(muted)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT ticker FROM stock_settings WHERE ticker = ?", (t,)
            ).fetchone()
            if existing is None:
                columns = ["ticker", *fields.keys()]
                placeholders = ", ".join("?" for _ in columns)
                conn.execute(
                    f"INSERT INTO stock_settings ({', '.join(columns)}) "
                    f"VALUES ({placeholders})",
                    (t, *fields.values()),
                )
            elif fields:
                assignments = ", ".join(f"{col} = ?" for col in fields)
                conn.execute(
                    f"UPDATE stock_settings SET {assignments} WHERE ticker = ?",
                    (*fields.values(), t),
                )

    def create_event(
        self,
        *,
        ticker: str,
        type: EventType,
        severity: int,
        payload: dict,
        event_time: datetime | None = None,
    ) -> Event:
        event_id = uuid4()
        ts = _to_utc(event_time or datetime.now(tz=UTC))
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (id, ticker, type, severity, payload, event_time) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    str(event_id),
                    ticker.upper(),
                    type.value,
                    severity,
                    json.dumps(payload),
                    _format_utc(ts),
                ),
            )
        return Event(
            id=event_id,
            ticker=ticker.upper(),
            type=type,
            severity=severity,
            payload=dict(payload),
            event_time=ts,
        )

    def list_events(self, *, since: datetime, limit: int = 500) -> list[Event]:
        since_iso = _format_utc(_to_utc(since))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE event_time >= ? "
                "ORDER BY event_time DESC LIMIT ?",
                (since_iso, limit),
            ).fetchall()
        return [_row_to_event(r) for r in rows]

    def try_mark_notification_sent(
        self,
        *,
        event_id: UUID,
        channel: str,
        dedupe_key: str,
    ) -> bool:
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO notifications_sent "
                    "(id, event_id, channel, dedupe_key) VALUES (?, ?, ?, ?)",
                    (str(uuid4()), str(event_id), channel, dedupe_key),
                )
            return True
        except sqlite3.IntegrityError as e:
            if "UNIQUE constraint failed" in str(e):
                return False
            raise


def _normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="microseconds")


def _parse_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return _to_utc(dt)


def _row_to_stock_settings(row: sqlite3.Row) -> StockSettingsRow:
    return StockSettingsRow(
        ticker=str(row["ticker"]).upper(),
        state=str(row["state"] or "WATCH"),
        alert_pct=float(row["alert_pct"] if row["alert_pct"] is not None else 2.0),
        huge_move_pct=float(
            row["huge_move_pct"] if row["huge_move_pct"] is not None else 5.0
        ),
        cooldown_minutes=int(
            row["cooldown_minutes"] if row["cooldown_minutes"] is not None else 60
        ),
        news_level=str(row["news_level"] or "NORMAL"),
        muted=bool(row["muted"]),
    )


def _row_to_event(row: sqlite3.Row) -> Event:
    raw_payload = row["payload"]
    payload = json.loads(raw_payload) if raw_payload else {}
    return Event(
        id=UUID(str(row["id"])),
        ticker=str(row["ticker"]).upper(),
        type=EventType(str(row["type"])),
        severity=int(row["severity"]),
        payload=dict(payload),
        event_time=_parse_utc(str(row["event_time"])),
    )
