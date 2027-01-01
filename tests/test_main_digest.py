from __future__ import annotations

from unittest.mock import MagicMock, patch

from trading_bot.config import Settings
from trading_bot.main import main


def test_digest_requires_positive_hours() -> None:
    settings = Settings()
    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        rc = main(["--digest", "--digest-hours", "0"])
    assert rc == 2


def test_digest_rejects_hours_above_cap() -> None:
    settings = Settings()
    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        rc = main(["--digest", "--digest-hours", "25"])
    assert rc == 2


def test_digest_requires_storage() -> None:
    settings = Settings(
        telegram_bot_token="t",
        telegram_chat_id="c",
        store_backend="supabase",
    )
    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        rc = main(["--digest"])
    assert rc == 2


def test_main_rejects_unknown_store_backend() -> None:
    settings = Settings(store_backend="bogus")
    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        rc = main(["--check"])
    assert rc == 2


def test_digest_sends_telegram_when_configured() -> None:
    settings = Settings(
        telegram_bot_token="token",
        telegram_chat_id="chat",
    )
    fake_store = MagicMock()
    fake_store.list_events.return_value = []

    with patch("trading_bot.main.Settings.from_env", return_value=settings):
        with patch("trading_bot.main.build_store", return_value=fake_store):
            with patch("trading_bot.main.TelegramClient") as mock_client_cls:
                mock_client = MagicMock()
                mock_client_cls.return_value = mock_client
                rc = main(["--digest", "--digest-hours", "12"])

    assert rc == 0
    mock_client.send_message.assert_called_once()
