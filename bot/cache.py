
"""Redis access layer for RIEN & TOUT."""

import logging

import redis.asyncio as redis
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)

SOCKET_TIMEOUT = 5.0

MESSAGE_COUNT_KEY = "bot:messages:{telegram_id}"
PING_CACHE_KEY = "bot:ping"
PING_CACHE_TTL = 10


async def create_client(url: str) -> redis.Redis:
    """Create Redis client and verify connection."""

    client = redis.from_url(
        url,
        decode_responses=True,
        socket_timeout=SOCKET_TIMEOUT,
        socket_connect_timeout=SOCKET_TIMEOUT,
        health_check_interval=30,
    )

    try:
        await client.ping()
    except RedisError:
        await client.aclose()
        logger.exception("Redis connection failed.")
        raise

    logger.info("Redis client connected.")

    return client


async def increment_message_count(
    client: redis.Redis,
    telegram_id: int,
) -> int:
    """Increment and return a user's message counter."""

    key = MESSAGE_COUNT_KEY.format(telegram_id=telegram_id)

    return int(await client.incr(key))


async def get_message_count(
    client: redis.Redis,
    telegram_id: int,
) -> int:
    """Get a user's message counter."""

    key = MESSAGE_COUNT_KEY.format(telegram_id=telegram_id)

    value = await client.get(key)

    return int(value) if value is not None else 0


async def get_or_set_ping(client: redis.Redis) -> bool:
    """Check whether the ping cache is active."""

    cached = await client.get(PING_CACHE_KEY)

    if cached is not None:
        return True

    await client.set(
        PING_CACHE_KEY,
        "1",
        ex=PING_CACHE_TTL,
    )

    return False


async def close_client(client: redis.Redis) -> None:
    """Close Redis connection."""

    await client.aclose()

    logger.info("Redis connection closed.")
