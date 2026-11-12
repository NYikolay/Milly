"""Telegram Bot API implementation of the reminder sender port."""

from __future__ import annotations

import asyncio
import json
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from backend.application.auth.errors import AuthNotConfiguredError
from backend.core.config import Settings

_API_URL = "https://api.telegram.org/bot{token}/sendWidget"
_MESSAGE_API_URL = "https://api.telegram.org/bot{token}/sendMessage"
_REQUEST_TIMEOUT_SECONDS = 10.0
_SAFE_ERROR = "Telegram message delivery failed"

__all__ = ["TelegramBotSender"]


def _safe_runtime_error(
    *,
    http_status: int | None = None,
    telegram_error_code: int | None = None,
) -> RuntimeError:
    """
    Build the generic sender error with safe diagnostic attributes.

    Purpose:
        Expose only non-sensitive Telegram diagnostics to callers while keeping
        the raised error type and message generic.

    Args:
        http_status: HTTP status of the rejected request, if one was received.
        telegram_error_code: Integer error code reported by Telegram, if any.

    Returns:
        RuntimeError: Generic delivery error carrying the safe attributes.

    Notes:
        - The error message never includes the token, payload, description, or
          response body.
    """
    error = RuntimeError(_SAFE_ERROR)
    setattr(error, "http_status", http_status)  # noqa: B010
    setattr(error, "telegram_error_code", telegram_error_code)  # noqa: B010
    return error


def _telegram_error_code(error: HTTPError) -> int | None:
    """
    Extract only the integer error_code from a bounded error body.

    Purpose:
        Provide a safe numeric Telegram diagnostic without exposing the error
        description or any other response content.

    Args:
        error: HTTP error raised by the Telegram Bot API call.

    Returns:
        int | None: Telegram ``error_code`` when present and integer, otherwise
            ``None``.

    Notes:
        - Reads at most 4096 bytes from the error body.
        - Body decoding, JSON parsing, shape, and truncated-read failures yield
          ``None``.
    """
    try:
        document = json.loads(error.read(4096).decode("utf-8"))
    except (OSError, HTTPException, ValueError):  # fmt: skip
        return None
    if not isinstance(document, dict):
        return None
    code = document.get("error_code")
    return code if type(code) is int else None


class TelegramBotSender:
    """Telegram Bot API sender configured with an application bot token."""

    def __init__(self, settings: Settings) -> None:
        """
        Initialize the sender and validate the bot token.

        Purpose:
            Fail before delivery work when Telegram cannot be called.

        Args:
            settings: Application settings containing the bot token.

        Raises:
            AuthNotConfiguredError: If the Telegram bot token is missing or
                blank.

        Notes:
            - The token is kept in memory and is never logged or included in
              raised error messages.
        """
        token = (
            settings.telegram_bot_token.get_secret_value().strip()
            if settings.telegram_bot_token is not None
            else ""
        )
        if not token:
            raise AuthNotConfiguredError()
        self._token = token

    async def send_widget(self, chat_id: int, *, html: str, chat_data: str) -> int | None:
        """
        Send an HTML widget with encoded state through the Telegram Bot API.

        Purpose:
            Deliver reminders without blocking the taskiq event loop.

        Args:
            chat_id: Telegram chat identifier from the user's profile.
            html: Complete Bot API widget HTML document.
            chat_data: Encoded reminder state rendered by the widget.

        Returns:
            int | None: Telegram message identifier.

        Raises:
            RuntimeError: If the request fails, Telegram rejects the widget, or
                the response lacks a message identifier. The error exposes only
                the safe ``http_status`` and ``telegram_error_code``
                attributes.

        Notes:
            - The blocking HTTP request runs in a worker thread.
            - Error messages are generic so the token, widget, state,
              description, and HTML cannot leak through logs.
        """
        document = await asyncio.to_thread(
            _post_widget,
            self._token,
            chat_id,
            html,
            chat_data,
        )
        return _message_id(document)

    async def send_text(self, chat_id: int, *, text: str) -> int | None:
        """
        Send an HTML text message through the Telegram Bot API.

        Purpose:
            Deliver reminders to clients that cannot render widgets without
            blocking the taskiq event loop.

        Args:
            chat_id: Telegram chat identifier from the user's profile.
            text: HTML-formatted reminder text with escaped user values.

        Returns:
            int | None: Telegram message identifier.

        Raises:
            RuntimeError: If the request fails, Telegram rejects the message, or
                the response lacks a message identifier. The error exposes only
                the safe ``http_status`` and ``telegram_error_code``
                attributes.

        Notes:
            - The message is sent with ``parse_mode=HTML``.
            - The blocking HTTP request runs in a worker thread.
            - Error messages are generic so the token, text, description, and
              HTML cannot leak through logs.
        """
        document = await asyncio.to_thread(
            _post_text,
            self._token,
            chat_id,
            text,
        )
        return _message_id(document)


def _message_id(document: dict[str, Any]) -> int:
    """
    Extract the Telegram message identifier from a Bot API response.

    Purpose:
        Share response validation between widget and text deliveries.

    Args:
        document: Decoded Telegram response document.

    Returns:
        int: Telegram message identifier.

    Raises:
        RuntimeError: If Telegram reports failure or omits the identifier. The
            error exposes only the safe ``http_status`` and
            ``telegram_error_code`` attributes.

    Notes:
        - The raised error is generic and never includes response details,
          description, token, text, or HTML.
    """
    if document.get("ok") is not True:
        raise _safe_runtime_error()
    result = document.get("result")
    message_id = result.get("message_id") if isinstance(result, dict) else None
    if not isinstance(message_id, int):
        raise _safe_runtime_error()
    return message_id


def _post_widget(token: str, chat_id: int, html: str, chat_data: str) -> dict[str, Any]:
    """
    Post one widget message to the Telegram Bot API.

    Purpose:
        Encapsulate the blocking HTTP exchange so it can run in a worker thread.

    Args:
        token: Telegram bot token.
        chat_id: Telegram chat identifier from the user's profile.
        html: Complete Bot API widget HTML document.
        chat_data: Encoded reminder state rendered by the widget.

    Returns:
        dict[str, Any]: Decoded Telegram response document.

    Raises:
        RuntimeError: If the request fails or the response is not a JSON object.

    Notes:
        - The widget payload is sent as form data without a caption.
        - The raised error intentionally omits the token, widget, state, and
          response description; only the safe numeric diagnostics are exposed.
    """
    return _post(
        _API_URL.format(token=token),
        {
            "chat_id": str(chat_id),
            "html": html,
            "chat_data": chat_data,
        },
    )


def _post_text(token: str, chat_id: int, text: str) -> dict[str, Any]:
    """
    Post one HTML text message to the Telegram Bot API.

    Purpose:
        Encapsulate the blocking text exchange so it can run in a worker thread.

    Args:
        token: Telegram bot token.
        chat_id: Telegram chat identifier from the user's profile.
        text: HTML-formatted reminder text.

    Returns:
        dict[str, Any]: Decoded Telegram response document.

    Raises:
        RuntimeError: If the request fails or the response is not a JSON object.

    Notes:
        - The text payload uses ``parse_mode=HTML``.
        - The raised error intentionally omits the token, text, and response
          description; only the safe numeric diagnostics are exposed.
    """
    return _post(
        _MESSAGE_API_URL.format(token=token),
        {
            "chat_id": str(chat_id),
            "text": text,
            "parse_mode": "HTML",
        },
    )


def _post(url: str, fields: dict[str, str]) -> dict[str, Any]:
    """
    Post one form-encoded payload to the Telegram Bot API.

    Purpose:
        Share the blocking HTTP exchange and safe error handling between
        widget and text messages.

    Args:
        url: Complete Bot API endpoint URL including the token.
        fields: Form fields sent in the request body.

    Returns:
        dict[str, Any]: Decoded Telegram response document.

    Raises:
        RuntimeError: If the request fails or the response is not a JSON object.
            The error exposes only the safe ``http_status`` and
            ``telegram_error_code`` attributes.

    Notes:
        - The raised error intentionally omits the token, payload, response
          description, and HTML; only the safe numeric diagnostics are exposed.
    """
    payload = urlencode(fields).encode("utf-8")
    request = Request(
        url,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=_REQUEST_TIMEOUT_SECONDS) as response:
            document = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise _safe_runtime_error(
            http_status=error.code,
            telegram_error_code=_telegram_error_code(error),
        ) from None
    except (OSError, HTTPException, ValueError):  # fmt: skip
        raise _safe_runtime_error() from None
    if not isinstance(document, dict):
        raise _safe_runtime_error()
    return document
