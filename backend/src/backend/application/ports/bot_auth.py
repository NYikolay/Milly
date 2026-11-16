"""Ports for authenticating signed bot requests."""

from __future__ import annotations

from typing import Protocol

from backend.domain.auth.models import BotPrincipal


class BotRequestVerifier(Protocol):
    """
    Verification contract for HMAC-signed bot requests.

    Purpose:
        Let the API authenticate backend-to-backend bot requests through the
        application boundary without importing the HMAC adapter.

    Notes:
        - Implementations validate the signature header, nonce, timestamp
          window, and replay protection.
        - Raw signatures, request bodies, and the shared secret must never be
          logged or included in error details.
    """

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
            method: HTTP method exactly as sent, for example ``"POST"``.
            raw_path: Raw request path without the query string.
            raw_query: Raw query string without the leading ``?``; an empty
                string when the request has no query.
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
            - Implementations must consume the nonce only after the signature
              and timestamp checks succeed.
        """
        ...


class NonceStore(Protocol):
    """
    Replay-protection contract for single-use bot request nonces.

    Purpose:
        Keep request verification independent of the concrete nonce storage
        backend.

    Notes:
        - Implementations must treat an already present nonce as consumed and
          must expire entries automatically.
    """

    async def consume(
        self,
        *,
        telegram_id: int,
        nonce: str,
        ttl_seconds: int,
    ) -> bool:
        """
        Atomically consume a nonce for a Telegram user.

        Purpose:
            Detect replayed signed requests within the accepted timestamp
            window.

        Args:
            telegram_id: Telegram user identifier the nonce belongs to.
            nonce: Single-use nonce from the request header.
            ttl_seconds: Time to keep the nonce before it expires.

        Returns:
            bool: ``True`` when the nonce was fresh and has been consumed,
                ``False`` when it had already been used.

        Raises:
            ServiceUnavailableError: If the underlying store is unavailable.

        Notes:
            - The presence check and write must be atomic.
        """
        ...
