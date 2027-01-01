from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from trading_bot.adapters.storage.store import Event, EventType
from trading_bot.services.daily_digest import (
    DigestConfig,
    _format_digest,
    build_digest_text,
)


class _Store:
    def list_events(self, *, since, limit=500):
        return []


def test_format_digest_handles_empty_events() -> None:
    since = datetime(2026, 3, 28, 0, 0, 0, tzinfo=UTC)
    now = datetime(2026, 3, 29, 0, 0, 0, tzinfo=UTC)
    out = _format_digest(events=[], since=since, now=now)
    assert "Daily digest" in out
    assert "No events in this window." in out


def test_format_digest_groups_by_type_and_symbol() -> None:
    since = datetime(2026, 3, 28, 0, 0, 0, tzinfo=UTC)
    now = datetime(2026, 3, 29, 0, 0, 0, tzinfo=UTC)
    events = [
        Event(
            id=UUID("11111111-1111-1111-1111-111111111111"),
            ticker="AAPL",
            type=EventType.PRICE_MOVE,
            severity=1,
            payload={"direction": "UP", "pct_change": 2.1},
            event_time=datetime(2026, 3, 28, 14, 30, 0, tzinfo=UTC),
        ),
        Event(
            id=UUID("22222222-2222-2222-2222-222222222222"),
            ticker="AAPL",
            type=EventType.OUTLIER_MOVE,
            severity=2,
            payload={"direction": "DOWN", "pct_change": -6.0},
            event_time=datetime(2026, 3, 28, 19, 0, 0, tzinfo=UTC),
        ),
        Event(
            id=UUID("33333333-3333-3333-3333-333333333333"),
            ticker="MSFT",
            type=EventType.PRICE_MOVE,
            severity=1,
            payload={"direction": "UP", "pct_change": 2.4},
            event_time=datetime(2026, 3, 28, 15, 0, 0, tzinfo=UTC),
        ),
    ]
    out = _format_digest(events=events, since=since, now=now)
    assert "PRICE_MOVE: 2" in out
    assert "OUTLIER_MOVE: 1" in out
    assert "AAPL: 2 (latest DOWN -6.00%" in out
    assert "MSFT: 1 (latest UP +2.40%" in out


def test_format_digest_non_compact_keeps_detailed_layout() -> None:
    since = datetime(2026, 3, 28, 0, 0, 0, tzinfo=UTC)
    now = datetime(2026, 3, 29, 0, 0, 0, tzinfo=UTC)
    events = [
        Event(
            id=UUID("11111111-1111-1111-1111-111111111111"),
            ticker="AAPL",
            type=EventType.PRICE_MOVE,
            severity=1,
            payload={"direction": "UP", "pct_change": 2.1},
            event_time=datetime(2026, 3, 28, 14, 30, 0, tzinfo=UTC),
        )
    ]
    out = _format_digest(events=events, since=since, now=now, compact=False)
    assert "AAPL: 1 events" in out
    assert "latest_move: UP +2.10%" in out


def test_build_digest_text_rejects_hours_above_cap() -> None:
    store = _Store()
    try:
        build_digest_text(store=store, config=DigestConfig(lookback_hours=25))
    except ValueError as e:
        assert "<= 24" in str(e)
    else:
        raise AssertionError("Expected ValueError for lookback_hours > 24")
