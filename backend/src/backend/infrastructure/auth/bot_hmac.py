"""HMAC-SHA256 verification adapter for signed bot requests."""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import NoReturn

import structlog
from redis.exceptions import RedisError

from backend.application.auth.errors import BotAuthenticationError
from backend.application.ports.bot_auth import NonceStore
from backend.core.errors import ServiceUnavailableError
from backend.domain.auth.models import BotPrincipal

logger = structlog.get_logger(__name__)

_VERSION = "v1"
_SIGNATURE_PATTERN = re.compile(r"v1=([0-9a-f]{64})")
_NONCE_PATTERN = re.compile(r"[A-Za-z0-9_-]{16,64}")


def _utcnow() -> datetime:
    """
    Return the current timezone-aware UTC time.

    Purpose:
        Provide the default verifier clock.

    Returns:
        datetime: The current instant in UTC.
    """
    return datetime.now(UTC)


def _reject(reason: str, telegram_id: int) -> NoReturn:
    """
    Log the closed rejection reason and raise the opaque bot auth error.

    Purpose:
        Record why a signed bot request was rejected without disclosing the
        reason to the client.

    Args:
        reason: Closed-set rejection reason code safe for logs.
        telegram_id: Telegram user identifier claimed by the caller.

    Raises:
        BotAuthenticationError: Always, with the generic client message.

    Notes:
        - Only the reason code and Telegram id are logged; the signature,
          body, and shared secret are never logged.
    """
    logger.warning(
        "auth.bot_request.rejected",
        reason=reason,
        telegram_id=telegram_id,
    )
    raise BotAuthenticationError()


def build_canonical_string(
    *,
    method: str,
    raw_path: str,
    raw_query: str,
    telegram_id: int,
    timestamp: int,
    nonce: str,
    body_sha256: str,
) -> str:
    """
    Build the canonical newline-separated string covered by the HMAC.

    Purpose:
        Produce the exact byte-for-byte request representation that both the
        bot client and the backend sign.

    Args:
        method: HTTP method exactly as sent.
        raw_path: Raw request path without the query string.
        raw_query: Raw query string without the leading ``?``; empty when the
            request has no query.
        telegram_id: Telegram user identifier claimed by the caller.
        timestamp: Unix timestamp in seconds claimed by the caller.
        nonce: Single-use nonce from the request header.
        body_sha256: Lowercase hex SHA-256 of the exact request body bytes.

    Returns:
        str: Eight fields joined with newlines in the version, method, path,
            query, Telegram id, timestamp, nonce, body-hash order.

    Notes:
        - The string contains no trailing newline.
    """
    return "\n".join(
        [
            _VERSION,
            method,
            raw_path,
            raw_query,
            str(telegram_id),
            str(timestamp),
            nonce,
            body_sha256,
        ]
    )


def build_signature(secret: str, canonical: str) -> str:
    """
    Sign a canonical request string with HMAC-SHA256.

    Purpose:
        Produce the lowercase hex signature placed in ``X-Bot-Signature``.

    Args:
        secret: Shared HMAC secret.
        canonical: Canonical request string from ``build_canonical_string``.

    Returns:
        str: Lowercase hex HMAC-SHA256 digest of the canonical string.
    """
    return hmac.new(
        secret.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


class HmacBotRequestVerifier:
    """HMAC-SHA256 verifier for signed backend-to-backend bot requests."""

    def __init__(
        self,
        secret: str,
        max_clock_skew_seconds: int,
        nonce_store: NonceStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """
        Initialize the verifier.

        Purpose:
            Bind the shared secret, accepted clock-skew window, replay store,
            and clock used to authenticate signed bot requests.

        Args:
            secret: Shared HMAC secret used to sign canonical requests.
            max_clock_skew_seconds: Maximum allowed difference between the
                request timestamp and the current time, in seconds.
            nonce_store: Replay-protection store for single-use nonces.
            clock: Callable returning the current instant. Defaults to the
                current UTC time.

        Notes:
            - The secret is held in memory only and never logged.
        """
        self._secret = secret
        self._max_clock_skew_seconds = max_clock_skew_seconds
        self._nonce_store = nonce_store
        self._clock = clock if clock is not None else _utcnow

    async def verify(
        self,
        *,
        method: str,
        raw_path: str,
        raw_query: str,
        telegram_id: int,
        timestamp: int,
        nonce: str,
        body_sha256: str,
        signature_header: str,
    ) -> BotPrincipal:
        """
        Verify a signed bot request and return its principal.

        Purpose:
            Authenticate a request using the canonical request string and the
            replay store so repeated requests are rejected.

        Args:
            method: HTTP method exactly as sent.
            raw_path: Raw request path without the query string.
            raw_query: Raw query string without the leading ``?``; empty when
                the request has no query.
            telegram_id: Telegram user identifier claimed by the caller.
            timestamp: Unix timestamp in seconds claimed by the caller.
            nonce: Single-use nonce from the request header.
            body_sha256: Lowercase hex SHA-256 of the exact request body bytes.
            signature_header: Raw ``X-Bot-Signature`` header value.

        Returns:
            BotPrincipal: Verified Telegram identity and replay metadata.

        Raises:
            BotAuthenticationError: If the headers are malformed, the
                timestamp is outside the allowed window, the signature does
                not match, or the nonce was already consumed.
            ServiceUnavailableError: If the replay store cannot be reached.

        Notes:
            - The nonce is consumed only after the timestamp and signature
              checks succeed.
            - Rejections log a closed reason code without the signature, body,
              or shared secret.
            - A replay-store outage is logged as ``nonce_store_unavailable``;
              ``ServiceUnavailableError`` from a store that already wraps the
              failure is logged and re-raised unchanged.
        """
        signature_match = _SIGNATURE_PATTERN.fullmatch(signature_header)
        if signature_match is None or _NONCE_PATTERN.fullmatch(nonce) is None:
            _reject("malformed_headers", telegram_id)

        now_ts = int(self._clock().timestamp())
        if abs(now_ts - timestamp) > self._max_clock_skew_seconds:
            _reject("stale_timestamp", telegram_id)

        canonical = build_canonical_string(
            method=method,
            raw_path=raw_path,
            raw_query=raw_query,
            telegram_id=telegram_id,
            timestamp=timestamp,
            nonce=nonce,
            body_sha256=body_sha256,
        )
        expected_signature = build_signature(self._secret, canonical)
        if not hmac.compare_digest(expected_signature, signature_match.group(1)):
            _reject("invalid_signature", telegram_id)

        try:
            consumed = await self._nonce_store.consume(
                telegram_id=telegram_id,
                nonce=nonce,
                ttl_seconds=2 * self._max_clock_skew_seconds + 1,
            )
        except ServiceUnavailableError:
            logger.error(
                "auth.bot_request.rejected",
                reason="nonce_store_unavailable",
                telegram_id=telegram_id,
            )
            raise
        except RedisError:
            logger.error(
                "auth.bot_request.rejected",
                reason="nonce_store_unavailable",
                telegram_id=telegram_id,
            )
            raise ServiceUnavailableError("Authentication replay store is unavailable") from None

        if not consumed:
            _reject("replay", telegram_id)

        return BotPrincipal(
            telegram_id=telegram_id,
            nonce=nonce,
            timestamp=timestamp,
        )
