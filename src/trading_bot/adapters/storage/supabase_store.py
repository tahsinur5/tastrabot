from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx

from trading_bot.adapters.storage.store import (
    Event,
    EventType,
    PortfolioHolding,
    PortfolioRow,
    StockSettingsRow,
    Store,
    WishlistRow,
)


@dataclass(frozen=True)
class SupabaseHttpError(RuntimeError):
    status: int
    body: str


class SupabaseStore(Store):
    def __init__(self, *, supabase_url: str, service_role_key: str) -> None:
        self._base_url = supabase_url.rstrip("/") + "/"
        self._service_role_key = service_role_key

    def list_portfolio(self) -> list[PortfolioRow]:
        rows = self._get_json(
            "rest/v1/portfolio",
            {
                "select": "ticker,quantity,avg_cost,enabled",
                "enabled": "eq.true",
                "order": "ticker.asc",
            },
        )
        return [
            PortfolioRow(
                ticker=str(r["ticker"]).upper(),
                quantity=float(r.get("quantity") or 0),
                enabled=bool(r.get("enabled", True)),
                avg_cost=(
                    None if r.get("avg_cost") is None else float(r.get("avg_cost"))
                ),
            )
            for r in rows
        ]

    def replace_portfolio(self, holdings: list[PortfolioHolding]) -> None:
        normalized = {
            _normalize_ticker(holding.ticker): holding
            for holding in holdings
            if _normalize_ticker(holding.ticker)
        }
        existing_rows = self._get_json("rest/v1/portfolio", {"select": "ticker"})
        existing = {str(r["ticker"]).upper() for r in existing_rows}
        for ticker, holding in normalized.items():
            payload: dict[str, Any] = {
                "ticker": ticker,
                "quantity": float(holding.quantity),
                "enabled": True,
            }
            if holding.avg_cost is not None:
                payload["avg_cost"] = float(holding.avg_cost)
            self._send_json(
                method="POST",
                path="rest/v1/portfolio",
                payload=payload,
                query={"on_conflict": "ticker"},
                prefer="resolution=merge-duplicates,return=minimal",
            )
        for ticker in existing - normalized.keys():
            self._send_json(
                method="PATCH",
                path="rest/v1/portfolio",
                payload={"enabled": False},
                query={"ticker": f"eq.{ticker}"},
                prefer="return=minimal",
            )

    def list_wishlist(self) -> list[WishlistRow]:
        rows = self._get_json(
            "rest/v1/wishlist",
            {
                "select": "ticker,target_price,enabled",
                "enabled": "eq.true",
                "order": "ticker.asc",
            },
        )
        out: list[WishlistRow] = []
        for r in rows:
            target = r.get("target_price", None)
            out.append(
                WishlistRow(
                    ticker=str(r["ticker"]).upper(),
                    target_price=None if target in (None, "") else float(target),
                    enabled=bool(r.get("enabled", True)),
                )
            )
        return out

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
        payload: dict[str, Any] = {"ticker": t, "enabled": enabled}
        if target_price is not None:
            payload["target_price"] = float(target_price)
        self._send_json(
            method="POST",
            path="rest/v1/wishlist",
            payload=payload,
            query={"on_conflict": "ticker"},
            prefer="resolution=merge-duplicates,return=minimal",
        )

    def remove_wishlist(self, ticker: str) -> bool:
        t = _normalize_ticker(ticker)
        if not t:
            return False
        raw = self._request(
            method="DELETE",
            path="rest/v1/wishlist",
            query={"ticker": f"eq.{t}"},
            headers={
                **self._headers(),
                "Prefer": "return=representation",
            },
        )
        decoded = json.loads(raw.decode("utf-8")) if raw else []
        return bool(decoded)

    def get_stock_settings(self, ticker: str) -> StockSettingsRow | None:
        t = ticker.upper()
        rows = self._get_json(
            "rest/v1/stock_settings",
            {"select": "*", "ticker": f"eq.{t}", "limit": "1"},
        )
        if not rows:
            return None
        return _row_to_stock_settings(rows[0])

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
        payload: dict[str, Any] = {"ticker": t}
        if state is not None:
            payload["state"] = state
        if alert_pct is not None:
            payload["alert_pct"] = alert_pct
        if huge_move_pct is not None:
            payload["huge_move_pct"] = huge_move_pct
        if cooldown_minutes is not None:
            payload["cooldown_minutes"] = cooldown_minutes
        if news_level is not None:
            payload["news_level"] = news_level
        if muted is not None:
            payload["muted"] = muted

        self._post_json(
            "rest/v1/stock_settings",
            payload,
            query={"on_conflict": "ticker"},
            headers={
                "Prefer": "resolution=merge-duplicates,return=minimal",
            },
            expect_json_list=False,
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
        ts = event_time or datetime.now(tz=UTC)
        body: dict[str, Any] = {
            "id": str(event_id),
            "ticker": ticker.upper(),
            "type": type.value,
            "severity": severity,
            "payload": payload,
            "event_time": ts.isoformat(),
        }
        rows = self._post_json(
            "rest/v1/events",
            body,
            headers={"Prefer": "return=representation"},
            expect_json_list=True,
        )
        stored = rows[0] if rows else body
        return Event(
            id=UUID(str(stored["id"])),
            ticker=str(stored["ticker"]),
            type=EventType(str(stored["type"])),
            severity=int(stored["severity"]),
            payload=dict(stored.get("payload") or {}),
            event_time=datetime.fromisoformat(str(stored["event_time"])),
        )

    def list_events(self, *, since: datetime, limit: int = 500) -> list[Event]:
        rows = self._get_json(
            "rest/v1/events",
            {
                "select": "*",
                "event_time": f"gte.{since.isoformat()}",
                "order": "event_time.desc",
                "limit": str(limit),
            },
        )
        return [_row_to_event(r) for r in rows]

    def try_mark_notification_sent(
        self,
        *,
        event_id: UUID,
        channel: str,
        dedupe_key: str,
    ) -> bool:
        body: dict[str, Any] = {
            "id": str(uuid4()),
            "event_id": str(event_id),
            "channel": channel,
            "dedupe_key": dedupe_key,
        }
        try:
            self._post_json(
                "rest/v1/notifications_sent",
                body,
                headers={"Prefer": "return=minimal"},
                expect_json_list=False,
            )
            return True
        except SupabaseHttpError as e:
            if e.status == 409:
                return False
            raise

    def _send_json(
        self,
        *,
        method: str,
        path: str,
        payload: dict[str, Any],
        query: dict[str, str],
        prefer: str,
    ) -> None:
        request_headers = self._headers()
        request_headers["Content-Type"] = "application/json"
        request_headers["Prefer"] = prefer
        self._request(
            method=method,
            path=path,
            query=query,
            headers=request_headers,
            content=json.dumps(payload).encode("utf-8"),
        )

    def _get_json(self, path: str, query: dict[str, str]) -> list[dict[str, Any]]:
        data = self._request(
            method="GET",
            path=path,
            query=query,
            headers=self._headers(),
        )
        decoded = json.loads(data.decode("utf-8")) if data else []
        if not isinstance(decoded, list):
            raise TypeError("Unexpected response type from Supabase (expected list)")
        return decoded

    def _post_json(
        self,
        path: str,
        body: dict[str, Any],
        *,
        query: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        expect_json_list: bool,
    ) -> list[dict[str, Any]]:
        request_headers = self._headers()
        request_headers["Content-Type"] = "application/json"
        if headers:
            request_headers.update(headers)
        raw = self._request(
            method="POST",
            path=path,
            query=query or {},
            headers=request_headers,
            content=json.dumps(body).encode("utf-8"),
        )
        if not expect_json_list:
            return []
        decoded = json.loads(raw.decode("utf-8")) if raw else []
        if not isinstance(decoded, list):
            raise TypeError("Unexpected response type from Supabase (expected list)")
        return decoded

    def _build_url(self, path: str) -> str:
        return self._base_url + path.lstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "apikey": self._service_role_key,
            "Authorization": f"Bearer {self._service_role_key}",
        }

    def _request(
        self,
        *,
        method: str,
        path: str,
        query: dict[str, str],
        headers: dict[str, str],
        content: bytes | None = None,
    ) -> bytes:
        url = self._build_url(path)
        try:
            response = httpx.request(
                method=method,
                url=url,
                params=query,
                headers=headers,
                content=content,
                timeout=20,
            )
            response.raise_for_status()
            return response.content
        except httpx.HTTPStatusError as e:
            body = e.response.text
            raise SupabaseHttpError(
                status=int(e.response.status_code), body=body
            ) from e


def _normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def _row_to_stock_settings(r: dict[str, Any]) -> StockSettingsRow:
    return StockSettingsRow(
        ticker=str(r["ticker"]).upper(),
        state=str(r.get("state") or "WATCH"),
        alert_pct=float(r.get("alert_pct") or 2.0),
        huge_move_pct=float(r.get("huge_move_pct") or 5.0),
        cooldown_minutes=int(r.get("cooldown_minutes") or 60),
        news_level=str(r.get("news_level") or "NORMAL"),
        muted=bool(r.get("muted") or False),
    )


def _row_to_event(r: dict[str, Any]) -> Event:
    return Event(
        id=UUID(str(r["id"])),
        ticker=str(r["ticker"]).upper(),
        type=EventType(str(r["type"])),
        severity=int(r["severity"]),
        payload=dict(r.get("payload") or {}),
        event_time=datetime.fromisoformat(str(r["event_time"])),
    )
