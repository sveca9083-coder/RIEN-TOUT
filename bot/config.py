
"""Application configuration for RIEN & TOUT."""

from dataclasses import dataclass
import os

from dotenv import load_dotenv

load_dotenv()


DEFAULT_WELCOME = (
    "Привіт! Я Iris — рада бачити тебе в 𝗥𝗜𝗘𝗡 & 𝗧𝗢𝗨𝗧 🖤\n"
    "Освоюйся, знайомся й почувайся своєю."
)


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_url: str
    redis_url: str
    admin_ids: frozenset[int]
    target_chat_id: int | None = None
    log_level: str = "INFO"
    welcome_text: str = DEFAULT_WELCOME

    @classmethod
    def from_env(cls) -> "Settings":
        bot_token = os.getenv("BOT_TOKEN", "").strip()

        if not bot_token or bot_token == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
            raise RuntimeError(
                "BOT_TOKEN is not set. Add it to your Railway variables."
            )

        raw_admin_ids = os.getenv("ADMIN_IDS", "").strip()

        if not raw_admin_ids:
            raise RuntimeError(
                "ADMIN_IDS is not set. Add at least one administrator ID."
            )

        try:
            admin_ids = frozenset(
                int(value.strip())
                for value in raw_admin_ids.split(",")
                if value.strip()
            )
        except ValueError as exc:
            raise RuntimeError(
                "ADMIN_IDS must contain numeric Telegram user IDs."
            ) from exc

        if not admin_ids:
            raise RuntimeError(
                "ADMIN_IDS must contain at least one administrator ID."
            )

        database_url = os.getenv("DATABASE_URL", "").strip()
        redis_url = os.getenv("REDIS_URL", "").strip()

        raw_chat_id = os.getenv("TARGET_CHAT_ID", "").strip()

        try:
            target_chat_id = int(raw_chat_id) if raw_chat_id else None
        except ValueError as exc:
            raise RuntimeError(
                "TARGET_CHAT_ID must be a numeric Telegram chat ID."
            ) from exc

        log_level = (
            os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"
        )

        welcome_text = (
            os.getenv("WELCOME_TEXT", "").strip().replace("\\n", "\n")
            or DEFAULT_WELCOME
        )

        return cls(
            bot_token=bot_token,
            database_url=database_url,
            redis_url=redis_url,
            admin_ids=admin_ids,
            target_chat_id=target_chat_id,
            log_level=log_level,
            welcome_text=welcome_text,
        )
