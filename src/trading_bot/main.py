from __future__ import annotations

import argparse
import asyncio
import logging
from asyncio import Task

from trading_bot.adapters.notify.telegram_client import TelegramClient
from trading_bot.adapters.prices.finnhub_provider import FinnhubQuoteProvider
from trading_bot.adapters.prices.yahoo_provider import YahooQuoteProvider
from trading_bot.adapters.storage.factory import (
    VALID_STORE_BACKENDS,
    build_store,
)
from trading_bot.adapters.storage.store import Store
from trading_bot.broker.flex import FlexClient, FlexConfig, FlexError
from trading_bot.commands.handlers import BotContext
from trading_bot.config import Settings
from trading_bot.observability.health import HealthState
from trading_bot.observability.logging import configure_logging
from trading_bot.services.daily_digest import (
    MAX_DIGEST_LOOKBACK_HOURS,
    DigestConfig,
    build_digest_text,
)
from trading_bot.services.ibkr_portfolio_sync import sync_portfolio_from_ibkr
from trading_bot.services.price_poller import PollerProviders, run_price_poller
from trading_bot.services.telegram_bot import TelegramBotConfig, run_telegram_bot


async def _run_bot_runtime(
    *,
    settings: Settings,
    store: Store | None,
    health: HealthState,
) -> int:
    ctx = BotContext(
        store=store,
        health=health,
        telegram_chat_id=settings.telegram_chat_id,
    )
    tasks: list[Task[None]] = []

    if store is not None:
        primary = YahooQuoteProvider()
        backup = (
            FinnhubQuoteProvider(api_key=settings.finnhub_api_key)
            if settings.finnhub_api_key
            else None
        )
        tasks.append(
            asyncio.create_task(
                run_price_poller(
                    settings=settings,
                    store=store,
                    health=health,
                    providers=PollerProviders(primary=primary, backup=backup),
                ),
                name="price_poller",
            )
        )

    tasks.append(
        asyncio.create_task(
            run_telegram_bot(
                config=TelegramBotConfig(
                    bot_token=settings.telegram_bot_token,
                    chat_id=settings.telegram_chat_id,
                ),
                ctx=ctx,
            ),
            name="telegram_bot",
        )
    )

    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trading_bot")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate settings and exit (no external calls).",
    )
    parser.add_argument(
        "--digest",
        action="store_true",
        help="Generate a one-off digest and send it to Telegram if configured.",
    )
    parser.add_argument(
        "--digest-hours",
        type=int,
        default=24,
        help="Lookback window in hours for --digest (default: 24).",
    )
    parser.add_argument(
        "--sync-ibkr",
        action="store_true",
        help="Sync portfolio positions from IBKR Flex Web Service.",
    )
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    configure_logging(settings.log_level)

    logger = logging.getLogger("trading_bot")
    health = HealthState()
    logger.info(
        "startup",
        extra={
            "tz": settings.tz,
            "poll_interval_seconds": settings.poll_interval_seconds,
        },
    )

    if settings.store_backend.strip().lower() not in VALID_STORE_BACKENDS:
        logger.error(
            "invalid_store_backend",
            extra={"store_backend": settings.store_backend},
        )
        return 2

    if args.check:
        logger.info(
            "check_ok",
            extra={
                "degraded_mode": health.degraded_mode,
                "store_backend": settings.store_backend,
            },
        )
        return 0

    store: Store | None = build_store(settings)

    if args.digest:
        if args.digest_hours <= 0 or args.digest_hours > MAX_DIGEST_LOOKBACK_HOURS:
            logger.error(
                "invalid_digest_hours",
                extra={
                    "digest_hours": args.digest_hours,
                    "max_digest_hours": MAX_DIGEST_LOOKBACK_HOURS,
                },
            )
            return 2
        if store is None:
            logger.error(
                "digest_requires_storage",
                extra={
                    "hint": (
                        "Use STORE_BACKEND=sqlite or set "
                        "SUPABASE_URL and SUPABASE_SECRET_KEY."
                    )
                },
            )
            return 2
        digest = build_digest_text(
            store=store,
            config=DigestConfig(lookback_hours=args.digest_hours),
        )
        if settings.telegram_bot_token and settings.telegram_chat_id:
            client = TelegramClient(bot_token=settings.telegram_bot_token)
            client.send_message(chat_id=settings.telegram_chat_id, text=digest)
            logger.info(
                "digest_sent",
                extra={"lookback_hours": args.digest_hours, "target": "telegram"},
            )
            return 0
        logger.info(
            "digest_generated",
            extra={"lookback_hours": args.digest_hours, "target": "logs"},
        )
        logger.info(digest)
        return 0

    if args.sync_ibkr:
        if store is None:
            logger.error(
                "ibkr_sync_requires_storage",
                extra={
                    "hint": (
                        "Use STORE_BACKEND=sqlite or set "
                        "SUPABASE_URL and SUPABASE_SECRET_KEY."
                    )
                },
            )
            return 2
        if not settings.ibkr_flex_token or not settings.ibkr_flex_query_id:
            logger.error(
                "ibkr_flex_not_configured",
                extra={"hint": "Set IBKR_FLEX_TOKEN and IBKR_FLEX_QUERY_ID."},
            )
            return 2
        client = FlexClient(
            FlexConfig(
                token=settings.ibkr_flex_token,
                query_id=settings.ibkr_flex_query_id,
            )
        )
        try:
            sync_portfolio_from_ibkr(
                store=store,
                client=client,
                logger=logger,
            )
        except FlexError as exc:
            logger.error("ibkr_portfolio_sync_failed", extra={"error": str(exc)})
            return 1
        return 0

    if settings.telegram_bot_token and settings.telegram_chat_id:
        return asyncio.run(
            _run_bot_runtime(settings=settings, store=store, health=health)
        )

    logger.info(
        "no_runtime_configured",
        extra={"hint": "Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to start the bot."},
    )
    return 0
