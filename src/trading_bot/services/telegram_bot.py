from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from trading_bot.adapters.notify.telegram_client import TelegramClient
from trading_bot.commands.handlers import (
    TELEGRAM_COMMANDS,
    BotContext,
    handle_command,
)


@dataclass(frozen=True)
class TelegramBotConfig:
    bot_token: str
    chat_id: str


async def _register_commands(
    client: TelegramClient,
    logger: logging.Logger,
) -> None:
    try:
        await asyncio.to_thread(
            client.set_my_commands,
            commands=[
                {"command": command, "description": description}
                for command, description in TELEGRAM_COMMANDS
            ],
        )
        logger.info(
            "telegram_commands_registered",
            extra={"count": len(TELEGRAM_COMMANDS)},
        )
    except Exception:
        logger.exception("telegram_commands_registration_error")


async def run_telegram_bot(
    *,
    config: TelegramBotConfig,
    ctx: BotContext,
    poll_timeout_seconds: int = 30,
) -> None:
    logger = logging.getLogger("trading_bot.telegram")
    client = TelegramClient(bot_token=config.bot_token)
    offset: int | None = None

    await _register_commands(client, logger)

    while True:
        try:
            updates = await asyncio.to_thread(
                client.get_updates,
                offset=offset,
                timeout=poll_timeout_seconds,
            )
            for update in updates:
                offset = update.update_id + 1
                message = update.message
                chat = message.get("chat") or {}
                chat_id = str(chat.get("id", ""))
                if chat_id != config.chat_id:
                    continue
                text = message.get("text")
                if not isinstance(text, str):
                    continue
                if not text.strip().startswith("/"):
                    continue
                reply = handle_command(ctx, text)
                await asyncio.to_thread(
                    client.send_message,
                    chat_id=config.chat_id,
                    text=reply,
                )
        except Exception:
            logger.exception("telegram_loop_error")
            await asyncio.sleep(5)
