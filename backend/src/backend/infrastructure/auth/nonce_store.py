"""Redis-backed replay protection for bot request nonces."""

from __future__ import annotations

import redis.asyncio
import structlog
from redis.exceptions import RedisError

from backend.core.errors import ServiceUnavailableError

logger = structlog.get_logger(__name__)


class RedisNonceStore:
    """Redis implementation of the single-use bot request nonce store."""

    def __init__(self, client: redis.asyncio.Redis) -> None:
        """
        Initialize the store with an async Redis client.

        Purpose:
            Bind the Redis client used to atomically consume nonces.

        Args:
            client: Async Redis client shared with the application.

        Notes:
            - The client is owned by the caller and is not closed here.
        """
        self._client = client

    async def consume(self, *, telegram_id: int, nonce: str, ttl_seconds: int) -> bool:
        """
        Atomically consume a nonce with ``SET NX EX``.

        Purpose:
            Reject replayed bot requests within the accepted timestamp window
            without a separate read-then-write race.

        Args:
            telegram_id: Telegram user identifier the nonce belongs to.
            nonce: Single-use nonce from the request header.
            ttl_seconds: Time to keep the nonce before it expires.

        Returns:
            bool: ``True`` when the nonce was fresh and has been consumed,
                ``False`` when it had already been used.

        Raises:
            ServiceUnavailableError: If Redis is unreachable or returns an
                error.

        Notes:
            - The key format is ``milly:bot:nonce:{telegram_id}:{nonce}``.
            - Failures are logged without the URL, secret, or nonce value.
        """
        key = f"milly:bot:nonce:{telegram_id}:{nonce}"
        try:
            result = await self._client.set(key, "1", nx=True, ex=ttl_seconds)
        except RedisError:
            logger.error("auth.bot_nonce_store.unavailable")
            raise ServiceUnavailableError("Authentication replay store is unavailable") from None
        return result is not None
