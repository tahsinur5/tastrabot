from __future__ import annotations

import asyncio
import logging

from trading_bot.commands.handlers import TELEGRAM_COMMANDS
from trading_bot.services.telegram_bot import _register_commands


class _FakeClient:
    def __init__(self) -> None:
        self.registered: list[dict[str, str]] | None = None

    def set_my_commands(self, *, commands: list[dict[str, str]]) -> None:
        self.registered = commands


class _FailingClient:
    def set_my_commands(self, *, commands: list[dict[str, str]]) -> None:
        raise RuntimeError("telegram unavailable")


def test_register_commands_sends_configured_menu(caplog) -> None:
    client = _FakeClient()
    logger = logging.getLogger("test.telegram")

    with caplog.at_level(logging.INFO, logger="test.telegram"):
        asyncio.run(_register_commands(client, logger))  # type: ignore[arg-type]

    assert client.registered == [
        {"command": command, "description": description}
        for command, description in TELEGRAM_COMMANDS
    ]
    assert "telegram_commands_registered" in caplog.text


def test_register_commands_logs_failure_without_raising(caplog) -> None:
    logger = logging.getLogger("test.telegram.failure")

    with caplog.at_level(logging.ERROR, logger="test.telegram.failure"):
        asyncio.run(_register_commands(_FailingClient(), logger))  # type: ignore[arg-type]

    assert "telegram_commands_registration_error" in caplog.text
