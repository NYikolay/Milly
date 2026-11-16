"""Composition factory for the authentication application service."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

import redis.asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.auth.service import AuthService
from backend.application.ports.auth import TokenVerifier
from backend.application.ports.bot_auth import BotRequestVerifier
from backend.core.config import Settings
from backend.domain.auth.models import AuthSettings
from backend.infrastructure.auth.bot_hmac import HmacBotRequestVerifier
from backend.infrastructure.auth.init_data import PydanticInitDataValidator
from backend.infrastructure.auth.nonce_store import RedisNonceStore
from backend.infrastructure.auth.tokens import JwtTokenIssuer, JwtTokenVerifier
from backend.infrastructure.persistence.sqlalchemy.auth_repository import (
    SqlAlchemyAuthRepository,
)
from backend.infrastructure.persistence.sqlalchemy.unit_of_work import (
    SqlAlchemyUnitOfWork,
)

__all__ = [
    "build_auth_service",
    "build_bot_request_verifier",
    "build_token_verifier",
]


def _auth_settings(settings: Settings) -> AuthSettings:
    """
    Convert application settings into the plain auth configuration DTO.

    Purpose:
        Keep the application layer independent of Pydantic settings while
        preserving every authentication value.

    Args:
        settings: Application settings with Telegram and JWT configuration.

    Returns:
        AuthSettings: Plain settings consumed by the auth service.

    Notes:
        - Secret values are unwrapped here so the application layer never
          depends on ``SecretStr``.
        - Does not mutate or retain the supplied settings object.
    """
    return AuthSettings(
        telegram_bot_token=(
            settings.telegram_bot_token.get_secret_value()
            if settings.telegram_bot_token is not None
            else None
        ),
        auth_jwt_secret=(
            settings.auth_jwt_secret.get_secret_value()
            if settings.auth_jwt_secret is not None
            else None
        ),
        auth_jwt_issuer=settings.auth_jwt_issuer,
        auth_jwt_leeway_seconds=settings.auth_jwt_leeway_seconds,
        telegram_init_data_max_age_seconds=settings.telegram_init_data_max_age_seconds,
        telegram_init_data_max_future_skew_seconds=(
            settings.telegram_init_data_max_future_skew_seconds
        ),
        auth_access_ttl_seconds=settings.auth_access_ttl_seconds,
        auth_refresh_ttl_seconds=settings.auth_refresh_ttl_seconds,
        auth_refresh_reuse_grace_seconds=settings.auth_refresh_reuse_grace_seconds,
    )


def build_auth_service(
    session: AsyncSession,
    settings: Settings,
    *,
    clock: Callable[[], datetime] | None = None,
) -> AuthService:
    """
    Build the authentication service over one session and application settings.

    Purpose:
        Give API entrypoints one place that maps settings and selects the
        init-data, token, persistence, and transaction adapters.

    Args:
        session: Request-scoped async session owning the transaction.
        settings: Application settings with Telegram and JWT configuration.
        clock: Current-time provider. Defaults to the service UTC clock.

    Returns:
        AuthService: Authentication service wired over the supplied session.

    Notes:
        - The auth repository and unit of work share the supplied session.
        - The validator and token issuer read the original settings object.
        - Does not commit, flush, or open a transaction.
    """
    return AuthService(
        SqlAlchemyAuthRepository(session),
        SqlAlchemyUnitOfWork(session),
        PydanticInitDataValidator(settings),
        JwtTokenIssuer(settings),
        _auth_settings(settings),
        clock,
    )


def build_token_verifier(settings: Settings) -> TokenVerifier:
    """
    Build the access-token verifier from application settings.

    Purpose:
        Select the JWT verification adapter in the composition root so the API
        layer never imports concrete infrastructure.

    Args:
        settings: Application settings with JWT configuration.

    Returns:
        TokenVerifier: Verifier bound to the supplied settings.

    Notes:
        - The verifier retains the settings object and reads the JWT secret,
          issuer, and leeway on each verification; it performs no I/O.
    """
    return JwtTokenVerifier(settings)


def build_bot_request_verifier(
    settings: Settings,
) -> tuple[redis.asyncio.Redis | None, BotRequestVerifier | None]:
    """
    Build the Redis-backed verifier for signed bot requests.

    Purpose:
        Select the HMAC verifier and its replay store in the composition root
        while keeping bot authentication disabled when no secret is configured.

    Args:
        settings: Application settings with the optional bot HMAC secret, the
            accepted clock skew, and the Redis URL.

    Returns:
        tuple[redis.asyncio.Redis | None, BotRequestVerifier | None]: The Redis
            client owning the nonce store and the HMAC verifier, or
            ``(None, None)`` when ``bot_hmac_secret`` is not configured.

    Notes:
        - The Redis client connects lazily; no network I/O happens during
          application assembly.
        - The returned client must be closed by the application lifespan.
        - The HMAC secret is unwrapped only when building the verifier and is
          never logged.
    """
    if settings.bot_hmac_secret is None:
        return None, None
    redis_client = redis.asyncio.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
    )
    nonce_store = RedisNonceStore(redis_client)
    verifier = HmacBotRequestVerifier(
        secret=settings.bot_hmac_secret.get_secret_value(),
        max_clock_skew_seconds=settings.bot_hmac_clock_skew_seconds,
        nonce_store=nonce_store,
    )
    return redis_client, verifier
