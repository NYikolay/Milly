"""Authentication application services and errors."""

from __future__ import annotations

from backend.core.errors import ErrorCode, SemanticAppError, UnauthorizedError


class AuthNotConfiguredError(SemanticAppError):
    """Raised when required authentication settings are missing."""

    _code = ErrorCode.AUTH_NOT_CONFIGURED


class RefreshTokenGraceError(UnauthorizedError):
    """Raised when a just-rotated refresh token is reused within the grace window."""


class BotAuthenticationError(UnauthorizedError):
    """Raised when a signed bot request cannot be authenticated."""

    _default_headers = {"WWW-Authenticate": "HMAC"}
