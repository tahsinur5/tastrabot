from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from trading_bot.adapters.storage.store import Event, EventType
from trading_bot.commands.handlers import BotContext, handle_command
from trading_bot.observability.health import HealthState


class _Store:
    def __init__(self) -> None:
        self.last = None
        self.wishlist: dict[str, float | None] = {}

    def list_portfolio(self):
        return []

    def replace_portfolio(self, quantities):
        pass

    def list_wishlist(self):
        return []

    def upsert_wishlist(self, ticker: str, *, target_price=None, enabled=True):
        self.wishlist[ticker] = target_price

    def remove_wishlist(self, ticker: str) -> bool:
        if ticker in self.wishlist:
            del self.wishlist[ticker]
            return True
        return False

    def get_stock_settings(self, ticker: str):
        return None

    def upsert_stock_settings(self, ticker: str, **kwargs):
        self.last = (ticker, kwargs)

    def list_events(self, *, since, limit=500):
        return [
            Event(
                id=uuid4(),
                ticker="AAPL",
                type=EventType.PRICE_MOVE,
                severity=1,
                payload={"direction": "UP", "pct_change": 2.5},
                event_time=datetime(2026, 3, 29, 14, 30, 0, tzinfo=UTC),
            )
        ]


def test_help_when_empty() -> None:
    ctx = BotContext(store=None, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "")
    assert "/portfolio" in out


def test_setstate_requires_store() -> None:
    ctx = BotContext(store=None, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/setstate AAPL BUY")
    assert "Storage" in out


def test_setstate_updates_store() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/setstate AAPL BUY")
    assert "Updated AAPL state to BUY" in out
    assert store.last[0] == "AAPL"
    assert store.last[1]["state"] == "BUY"


def test_mute_all_sets_global() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/mute all on")
    assert "Global mute" in out
    assert store.last[0] == "__GLOBAL__"
    assert store.last[1]["muted"] is True


def test_digest_command_returns_summary() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/digest")
    assert "Daily digest" in out
    assert "AAPL" in out


def test_digest_command_rejects_invalid_hours() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/digest abc")
    assert "integer" in out


def test_digest_command_rejects_hours_above_cap() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/digest 25")
    assert "<= 24" in out


def test_watchlist_add_with_target() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/watchlist add nvda 150.5")
    assert "Added NVDA" in out
    assert store.wishlist == {"NVDA": 150.5}


def test_watchlist_add_without_target_preserves_none() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/watchlist add nvda")
    assert "Added NVDA" in out
    assert store.wishlist == {"NVDA": None}


def test_watchlist_add_rejects_invalid_target() -> None:
    store = _Store()
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    out = handle_command(ctx, "/watchlist add nvda abc")
    assert "Target must be a number" in out
    assert store.wishlist == {}


def test_watchlist_remove_existing_and_missing() -> None:
    store = _Store()
    store.wishlist["NVDA"] = None
    ctx = BotContext(store=store, health=HealthState(), telegram_chat_id="1")
    assert "Removed NVDA" in handle_command(ctx, "/watchlist remove nvda")
    assert "not in watchlist" in handle_command(ctx, "/watchlist remove NVDA")
