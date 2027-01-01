from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from trading_bot.adapters.storage.store import Event, EventType, Store

MAX_DIGEST_LOOKBACK_HOURS = 24


@dataclass(frozen=True)
class DigestConfig:
    lookback_hours: int = 24
    limit: int = 200
    compact: bool = True


def build_digest_text(*, store: Store, config: DigestConfig | None = None) -> str:
    cfg = config or DigestConfig()
    _validate_lookback_hours(cfg.lookback_hours)
    now = datetime.now(tz=UTC)
    since = now - timedelta(hours=cfg.lookback_hours)
    events = store.list_events(since=since, limit=cfg.limit)
    return _format_digest(events=events, since=since, now=now, compact=cfg.compact)


def _validate_lookback_hours(lookback_hours: int) -> None:
    if lookback_hours <= 0:
        raise ValueError("Digest lookback hours must be > 0")
    if lookback_hours > MAX_DIGEST_LOOKBACK_HOURS:
        raise ValueError(
            f"Digest lookback hours must be <= {MAX_DIGEST_LOOKBACK_HOURS}"
        )


def _format_digest(
    *, events: list[Event], since: datetime, now: datetime, compact: bool = True
) -> str:
    if not events:
        return "\n".join(
            [
                "Daily digest",
                f"window: {since.isoformat()} -> {now.isoformat()}",
                "No events in this window.",
            ]
        )

    by_symbol: dict[str, list[Event]] = defaultdict(list)
    type_counts: dict[EventType, int] = defaultdict(int)
    for event in events:
        by_symbol[event.ticker].append(event)
        type_counts[event.type] += 1

    lines: list[str] = [
        "Daily digest",
        f"window: {since.isoformat()} -> {now.isoformat()}",
        f"events_considered: {len(events)}",
        "by_type:",
    ]
    for event_type in sorted(type_counts.keys(), key=lambda x: x.value):
        lines.append(f"- {event_type.value}: {type_counts[event_type]}")

    lines.append("by_symbol:")
    for symbol in sorted(by_symbol.keys()):
        symbol_events = by_symbol[symbol]
        latest = max(symbol_events, key=lambda e: e.event_time)
        direction = latest.payload.get("direction")
        pct_change = latest.payload.get("pct_change")
        if compact:
            if direction is not None and pct_change is not None:
                lines.append(
                    f"- {symbol}: {len(symbol_events)} "
                    f"(latest {direction} {float(pct_change):+.2f}% @ {latest.event_time.isoformat()})"
                )
            else:
                lines.append(
                    f"- {symbol}: {len(symbol_events)} "
                    f"(latest {latest.type.value} @ {latest.event_time.isoformat()})"
                )
            continue

        lines.append(f"- {symbol}: {len(symbol_events)} events")
        if direction is not None and pct_change is not None:
            lines.append(
                f"  latest_move: {direction} "
                f"{float(pct_change):+.2f}% at {latest.event_time.isoformat()}"
            )
        else:
            lines.append(
                f"  latest_event: {latest.type.value} at {latest.event_time.isoformat()}"
            )

    return "\n".join(lines)
