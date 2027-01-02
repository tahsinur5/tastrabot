from __future__ import annotations

import json

import httpx
import pytest

from trading_bot.adapters.notify.telegram_client import TelegramClient


def test_set_my_commands_posts_json_encoded_commands(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_request(method: str, url: str, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["kwargs"] = kwargs
        return httpx.Response(
            200,
            json={"ok": True, "result": True},
            request=httpx.Request(method, url),
        )

    monkeypatch.setattr(
        "trading_bot.adapters.notify.telegram_client.httpx.request",
        fake_request,
    )

    client = TelegramClient(bot_token="secret")
    commands = [
        {"command": "portfolio", "description": "List portfolio tickers"},
        {"command": "help", "description": "Show available commands"},
    ]
    client.set_my_commands(commands=commands)

    assert captured["method"] == "POST"
    assert captured["url"] == "https://api.telegram.org/botsecret/setMyCommands"
    kwargs = captured["kwargs"]
    assert isinstance(kwargs, dict)
    assert json.loads(kwargs["data"]["commands"]) == commands


def test_error_response_does_not_leak_bot_token(monkeypatch) -> None:
    def fake_request(method: str, url: str, **kwargs):
        return httpx.Response(
            409,
            json={"ok": False, "description": "Conflict"},
            request=httpx.Request(method, url),
        )

    monkeypatch.setattr(
        "trading_bot.adapters.notify.telegram_client.httpx.request",
        fake_request,
    )

    client = TelegramClient(bot_token="super-secret-token")
    with pytest.raises(RuntimeError) as exc_info:
        client.get_updates(offset=None)

    assert "HTTP 409" in str(exc_info.value)
    assert "super-secret-token" not in str(exc_info.value)
