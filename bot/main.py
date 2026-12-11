
"""Main entrypoint for the RIEN & TOUT Telegram bot."""

import logging

from telegram import Update
from telegram.ext import Application, ApplicationBuilder

from bot import cache, db
from bot.config import Settings
from bot.handlers import (
    DB_KEY,
    REDIS_KEY,
    error_handler,
    register_handlers,
    set_bot_commands,
)

logger = logging.getLogger(__name__)

SETTINGS_KEY = "settings"


def configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)

    logging.basicConfig(
        format="%(asctime)s %(name)s [%(levelname)s] %(message)s",
        level=level,
    )


async def connect_optional(name: str, url: str, connect):
    """Connect to an optional service without stopping the bot."""

    if not url:
        logger.warning("%s URL is not configured.", name)
        return None

    try:
        connection = await connect(url)
        logger.info("%s connection established.", name)
        return connection
    except Exception:
        logger.exception(
            "%s connection failed. Continuing without it.",
            name,
        )
        return None


def build_application(settings: Settings) -> Application:

    application = (
        ApplicationBuilder()
        .token(settings.bot_token)
        .build()
    )

    # Make application settings available to all handlers.
    application.bot_data[SETTINGS_KEY] = settings

    async def on_startup(application: Application) -> None:
        application.bot_data[DB_KEY] = await connect_optional(
            "PostgreSQL",
            settings.database_url,
            db.create_pool,
        )

        application.bot_data[REDIS_KEY] = await connect_optional(
            "Redis",
            settings.redis_url,
            cache.create_client,
        )

        await set_bot_commands(application)

        logger.info("RIEN & TOUT bot startup completed.")

    async def on_shutdown(application: Application) -> None:
        pool = application.bot_data.get(DB_KEY)

        if pool is not None:
            try:
                await db.close_pool(pool)
                logger.info("PostgreSQL connection closed.")
            except Exception:
                logger.exception(
                    "Failed to close PostgreSQL connection."
                )

        client = application.bot_data.get(REDIS_KEY)

        if client is not None:
            try:
                await cache.close_client(client)
                logger.info("Redis connection closed.")
            except Exception:
                logger.exception(
                    "Failed to close Redis connection."
                )

        logger.info("RIEN & TOUT bot shutdown completed.")

    application.post_init = on_startup
    application.post_shutdown = on_shutdown

    register_handlers(application)
    application.add_error_handler(error_handler)

    return application


def main() -> None:
    settings = Settings.from_env()

    configure_logging(settings.log_level)

    application = build_application(settings)

    logger.info("RIEN & TOUT bot is starting...")

    application.run_polling(
        allowed_updates=Update.ALL_TYPES,
    )


if __name__ == "__main__":
    main()
