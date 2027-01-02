from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from trading_bot.adapters.storage.sqlite_store import SqliteStore
from trading_bot.adapters.storage.store import EventType, PortfolioHolding


@pytest.fixture
def store(tmp_path) -> SqliteStore:
    return SqliteStore(path=str(tmp_path / "tastrabot.db"))


def test_init_schema_creates_tables_and_is_idempotent(tmp_path) -> None:
    db_path = tmp_path / "nested" / "tastrabot.db"
    SqliteStore(path=str(db_path))
    SqliteStore(path=str(db_path))

    conn = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    finally:
        conn.close()

    assert {
        "portfolio",
        "wishlist",
        "stock_settings",
        "events",
        "notifications_sent",
        "reports",
    } <= tables


def test_list_portfolio_and_wishlist(tmp_path) -> None:
    db_path = tmp_path / "tastrabot.db"
    store = SqliteStore(path=str(db_path))
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO portfolio (ticker, quantity, enabled) VALUES ('aapl', 3, 1)"
        )
        conn.execute(
            "INSERT INTO portfolio (ticker, quantity, enabled) " "VALUES ('MSFT', 2, 0)"
        )
        conn.execute(
            "INSERT INTO wishlist (ticker, target_price, enabled) "
            "VALUES ('nvda', NULL, 1)"
        )
        conn.execute(
            "INSERT INTO wishlist (ticker, target_price, enabled) "
            "VALUES ('TSLA', 250.5, 1)"
        )
        conn.execute(
            "INSERT INTO wishlist (ticker, target_price, enabled) "
            "VALUES ('GOOG', 100, 0)"
        )
        conn.commit()
    finally:
        conn.close()

    portfolio = store.list_portfolio()
    assert [(r.ticker, r.quantity, r.enabled) for r in portfolio] == [
        ("AAPL", 3.0, True)
    ]

    wishlist = store.list_wishlist()
    assert [(r.ticker, r.target_price, r.enabled) for r in wishlist] == [
        ("NVDA", None, True),
        ("TSLA", 250.5, True),
    ]


def test_replace_portfolio_upserts_and_disables_stale(store: SqliteStore) -> None:
    store.replace_portfolio(
        [
            PortfolioHolding(ticker="AAPL", quantity=10.0, avg_cost=150.0),
            PortfolioHolding(ticker="NVDA", quantity=2.0),
        ]
    )
    assert [(r.ticker, r.quantity, r.avg_cost) for r in store.list_portfolio()] == [
        ("AAPL", 10.0, 150.0),
        ("NVDA", 2.0, None),
    ]

    store.replace_portfolio(
        [
            PortfolioHolding(ticker="AAPL", quantity=12.0),
            PortfolioHolding(ticker="MSFT", quantity=3.0, avg_cost=300.0),
        ]
    )
    assert [(r.ticker, r.quantity, r.avg_cost) for r in store.list_portfolio()] == [
        ("AAPL", 12.0, 150.0),
        ("MSFT", 3.0, 300.0),
    ]

    store.replace_portfolio([])
    assert store.list_portfolio() == []


def test_init_schema_adds_avg_cost_to_existing_portfolio(tmp_path) -> None:
    db_path = tmp_path / "old.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE portfolio ("
            "ticker TEXT PRIMARY KEY, "
            "quantity REAL NOT NULL DEFAULT 0, "
            "enabled INTEGER NOT NULL DEFAULT 1, "
            "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.commit()
    finally:
        conn.close()

    store = SqliteStore(path=str(db_path))
    store.replace_portfolio(
        [PortfolioHolding(ticker="AAPL", quantity=2.0, avg_cost=100.0)]
    )
    rows = store.list_portfolio()
    assert rows[0].avg_cost == 100.0


def test_wishlist_upsert_and_remove(store: SqliteStore) -> None:
    store.upsert_wishlist("nvda")
    assert [(r.ticker, r.target_price) for r in store.list_wishlist()] == [
        ("NVDA", None)
    ]

    store.upsert_wishlist("NVDA", target_price=150.0)
    assert [(r.ticker, r.target_price) for r in store.list_wishlist()] == [
        ("NVDA", 150.0)
    ]

    store.upsert_wishlist("NVDA")
    assert [(r.ticker, r.target_price) for r in store.list_wishlist()] == [
        ("NVDA", 150.0)
    ]

    assert store.remove_wishlist("NVDA") is True
    assert store.remove_wishlist("NVDA") is False
    assert store.list_wishlist() == []


def test_stock_settings_upsert_and_partial_update(store: SqliteStore) -> None:
    assert store.get_stock_settings("aapl") is None

    store.upsert_stock_settings("aapl", state="BUY", muted=True)
    first = store.get_stock_settings("AAPL")
    assert first is not None
    assert first.ticker == "AAPL"
    assert first.state == "BUY"
    assert first.alert_pct == 2.0
    assert first.huge_move_pct == 5.0
    assert first.cooldown_minutes == 60
    assert first.news_level == "NORMAL"
    assert first.muted is True

    store.upsert_stock_settings("AAPL", alert_pct=1.5, cooldown_minutes=5)
    second = store.get_stock_settings("AAPL")
    assert second is not None
    assert second.state == "BUY"
    assert second.muted is True
    assert second.alert_pct == 1.5
    assert second.cooldown_minutes == 5

    store.upsert_stock_settings("__GLOBAL__", muted=True)
    global_row = store.get_stock_settings("__GLOBAL__")
    assert global_row is not None
    assert global_row.muted is True
    assert global_row.state == "WATCH"


def test_create_and_list_events(store: SqliteStore) -> None:
    base = datetime(2026, 3, 29, 14, 30, tzinfo=UTC)
    first = store.create_event(
        ticker="aapl",
        type=EventType.PRICE_MOVE,
        severity=1,
        payload={"direction": "UP", "pct_change": 2.5},
        event_time=base,
    )
    second = store.create_event(
        ticker="MSFT",
        type=EventType.OUTLIER_MOVE,
        severity=2,
        payload={"direction": "DOWN", "pct_change": -6.0},
        event_time=base + timedelta(minutes=5),
    )
    store.create_event(
        ticker="NVDA",
        type=EventType.PRICE_MOVE,
        severity=1,
        payload={"direction": "UP", "pct_change": 3.0},
        event_time=base + timedelta(minutes=10),
    )

    assert isinstance(first.id, UUID)
    assert first.ticker == "AAPL"
    assert first.type is EventType.PRICE_MOVE
    assert first.payload["pct_change"] == 2.5
    assert first.event_time == base
    assert second.event_time.tzinfo is not None

    all_events = store.list_events(since=base - timedelta(minutes=1), limit=10)
    assert [e.ticker for e in all_events] == ["NVDA", "MSFT", "AAPL"]

    limited = store.list_events(since=base, limit=2)
    assert [e.ticker for e in limited] == ["NVDA", "MSFT"]

    since = base + timedelta(minutes=1)
    filtered = store.list_events(since=since, limit=10)
    assert [e.ticker for e in filtered] == ["NVDA", "MSFT"]


def test_try_mark_notification_sent_dedupes(store: SqliteStore) -> None:
    event = store.create_event(
        ticker="AAPL",
        type=EventType.PRICE_MOVE,
        severity=1,
        payload={},
    )

    first = store.try_mark_notification_sent(
        event_id=event.id,
        channel="telegram",
        dedupe_key="PRICE_MOVE:AAPL:UP:1",
    )
    duplicate = store.try_mark_notification_sent(
        event_id=event.id,
        channel="telegram",
        dedupe_key="PRICE_MOVE:AAPL:UP:1",
    )
    other_channel = store.try_mark_notification_sent(
        event_id=event.id,
        channel="email",
        dedupe_key="PRICE_MOVE:AAPL:UP:1",
    )
    other_key = store.try_mark_notification_sent(
        event_id=event.id,
        channel="telegram",
        dedupe_key="PRICE_MOVE:AAPL:DOWN:2",
    )

    assert first is True
    assert duplicate is False
    assert other_channel is True
    assert other_key is True


def test_try_mark_notification_sent_requires_event(store: SqliteStore) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        store.try_mark_notification_sent(
            event_id=uuid4(),
            channel="telegram",
            dedupe_key="missing-event",
        )
