"""Signed HTTP client for the backend API."""

from __future__ import annotations

import json
import secrets
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import aiohttp
import structlog
from yarl import URL

from src.services.signing import build_signed_headers

logger = structlog.get_logger(__name__)

_DEFAULT_ERROR_CODE = "backend_error"


class BackendApiError(Exception):
    """Error returned by the backend API in the standardized error envelope."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        description: str,
        request_id: str,
    ) -> None:
        """
        Initialize a backend API error.

        Purpose:
            Preserve the HTTP status and standardized error envelope fields so
            handlers can react to and display the backend response.

        Args:
            status: HTTP status code returned by the backend.
            code: Machine-readable error code from the envelope.
            message: Technical English message from the envelope.
            description: User-facing description from the envelope.
            request_id: Request identifier from the envelope or response header.
        """
        self.status = status
        self.code = code
        self.message = message
        self.description = description
        self.request_id = request_id
        super().__init__(f"backend request failed: {status} {code}: {message}")


class BackendClient:
    """HMAC-signed asynchronous client for the backend API."""

    def __init__(
        self,
        base_url: str,
        secret: str,
        timeout_seconds: float = 10.0,
        session: aiohttp.ClientSession | None = None,
        now: Callable[[], int] | None = None,
        nonce_factory: Callable[[], str] | None = None,
    ) -> None:
        """
        Initialize the backend client.

        Purpose:
            Store the backend location, shared secret, timeout, and injectable
            clock and nonce sources used to sign requests.

        Args:
            base_url: Backend API base URL, for example
                ``http://backend:8000/api/v1``. A trailing slash is ignored.
            secret: Shared HMAC secret configured in the backend.
            timeout_seconds: Total HTTP request timeout in seconds. Defaults to
                10.0.
            session: Optional pre-existing aiohttp session. When omitted, the
                client creates and owns a session on the first request.
            now: Optional clock returning Unix seconds. Defaults to
                ``time.time``.
            nonce_factory: Optional single-use nonce factory. Defaults to 32
                lowercase hex characters from ``secrets.token_hex``.

        Notes:
            - The session is lazy because the dispatcher is created before the
              event loop starts.
            - A session passed by the caller is never closed by this client.
        """
        self._base_url = base_url.rstrip("/")
        self._secret = secret
        self._timeout_seconds = timeout_seconds
        self._session = session
        self._owns_session = False
        self._now = now or (lambda: int(time.time()))
        self._nonce_factory = nonce_factory or (lambda: secrets.token_hex(16))

    async def request(
        self,
        method: str,
        path: str,
        *,
        telegram_id: int,
        json_body: object | None = None,
        params: Mapping[str, object] | Sequence[tuple[str, object]] | None = None,
    ) -> Any | None:
        """
        Send one signed request to the backend API.

        Purpose:
            Serialize the body once, sign the exact URL and payload bytes, send
            the request, and decode the response or raise ``BackendApiError``.

        Args:
            method: HTTP method; normalized to uppercase before signing and
                sending.
            path: Backend path starting with ``/`` and appended to the base URL.
            telegram_id: Telegram user identifier claimed by the caller.
            json_body: Optional JSON-serializable request body. ``None`` sends
                no body.
            params: Optional query parameters. Mapping values may be
                sequences, which produce one repeated key per item. A sequence
                of pairs is sent as-is, preserving repeated keys.

        Returns:
            Any: Parsed JSON payload for successful responses, or ``None`` for
                a 204 response or an empty body.

        Raises:
            ValueError: If ``path`` does not start with ``/``.
            BackendApiError: If the backend returns a non-2xx status.
            aiohttp.ClientError: If the HTTP request fails at the transport
                level.
            TimeoutError: If the request exceeds ``timeout_seconds``; covers
                ``asyncio.TimeoutError``.

        Notes:
            - The JSON body is encoded with compact separators and UTF-8, and
              those exact bytes are both sent and hashed for the signature.
            - Requests are never retried, including non-idempotent methods.
            - Responses are logged as ``backend.request.completed`` (warning
              for non-2xx) and transport failures as ``backend.request.failed``;
              secrets, signatures, headers, and bodies are never logged.
        """
        if not path.startswith("/"):
            raise ValueError("path must start with '/'")

        method = method.upper()
        full_url = URL(f"{self._base_url}{path}")
        url = full_url
        if params is not None:
            url = full_url.with_query(_normalize_params(params))

        body = b""
        if json_body is not None:
            body = json.dumps(
                json_body,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")

        headers = build_signed_headers(
            self._secret,
            method=method,
            url=url,
            telegram_id=telegram_id,
            body=body,
            timestamp=self._now(),
            nonce=self._nonce_factory(),
        )
        if body:
            headers["Content-Type"] = "application/json"

        session = self._get_session()
        started_at = time.perf_counter()
        try:
            response = await session.request(
                method,
                url,
                data=body or None,
                headers=headers,
            )
        except Exception as exc:
            logger.warning(
                "backend.request.failed",
                method=method,
                path=path,
                error=type(exc).__name__,
                duration_ms=_elapsed_ms(started_at),
            )
            raise

        request_id = response.headers.get("X-Request-ID", "")
        if not 200 <= response.status < 300:
            error = await self._build_api_error(response, request_id)
            logger.warning(
                "backend.request.completed",
                method=method,
                path=path,
                status=response.status,
                request_id=error.request_id,
                duration_ms=_elapsed_ms(started_at),
            )
            raise error

        logger.info(
            "backend.request.completed",
            method=method,
            path=path,
            status=response.status,
            request_id=request_id,
            duration_ms=_elapsed_ms(started_at),
        )

        if response.status == 204:
            return None

        text = await response.text()
        if not text:
            return None
        return json.loads(text)

    async def whoami(self, telegram_id: int) -> Any:
        """
        Fetch the authenticated user profile from the backend.

        Purpose:
            Provides a small identity check for handlers and startup probes.

        Args:
            telegram_id: Telegram user identifier claimed by the caller.

        Returns:
            Any: Parsed profile payload returned by ``GET /auth/me``.

        Raises:
            BackendApiError: If the backend rejects the request.
        """
        return await self.request("GET", "/auth/me", telegram_id=telegram_id)

    async def register_telegram_user(
        self,
        telegram_id: int,
        *,
        first_name: str,
        last_name: str | None = None,
        username: str | None = None,
        language_code: str | None = None,
        is_premium: bool = False,
        is_bot: bool = False,
        added_to_attachment_menu: bool | None = None,
        allows_write_to_pm: bool | None = None,
        photo_url: str | None = None,
    ) -> dict[str, Any]:
        """
        Register the Telegram user through the bot-only backend route.

        Purpose:
            Create the user/profile on first ``/start`` or learn that the
            identity already exists, using the signed Telegram id.

        Args:
            telegram_id: Telegram user identifier used for HMAC signing.
            first_name: Telegram first name.
            last_name: Optional Telegram last name.
            username: Optional Telegram username.
            language_code: Optional Telegram language code.
            is_premium: Telegram Premium flag.
            is_bot: Telegram bot flag.
            added_to_attachment_menu: Optional attachment-menu flag.
            allows_write_to_pm: Optional messaging permission.
            photo_url: Optional profile photo URL.

        Returns:
            dict[str, Any]: Parsed registration response with ``is_new`` and
                the user payload.

        Raises:
            ValueError: If the backend returns a non-object JSON payload.
            BackendApiError: If the backend returns a non-2xx response.
            aiohttp.ClientError: If the HTTP request fails at the transport
                level.
            TimeoutError: If the request exceeds ``timeout_seconds``; covers
                ``asyncio.TimeoutError``.
        """
        result = await self.request(
            "POST",
            "/bot/registrations",
            telegram_id=telegram_id,
            json_body={
                "first_name": first_name,
                "last_name": last_name,
                "username": username,
                "language_code": language_code,
                "is_premium": is_premium,
                "is_bot": is_bot,
                "added_to_attachment_menu": added_to_attachment_menu,
                "allows_write_to_pm": allows_write_to_pm,
                "photo_url": photo_url,
            },
        )
        if not isinstance(result, dict) or not isinstance(result.get("is_new"), bool):
            raise ValueError("Unexpected bot registration response")
        return result

    async def create_topic(
        self,
        telegram_id: int,
        *,
        name: str,
        chat_id: int,
        message_thread_id: int,
        icon_color: int | None = None,
        icon_custom_emoji_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Register a Telegram forum topic in the backend.

        Purpose:
            Persist the topic identifiers after the bot creates the topic in
            Telegram.

        Args:
            telegram_id: Telegram user identifier used for HMAC signing.
            name: Fixed backend topic name.
            chat_id: Telegram chat identifier.
            message_thread_id: Telegram forum topic identifier.
            icon_color: Optional Bot API icon color.
            icon_custom_emoji_id: Optional custom-emoji identifier.

        Returns:
            dict[str, Any]: Parsed topic response.

        Raises:
            ValueError: If the backend returns a non-object JSON payload.
            BackendApiError: If the backend returns a non-2xx response.
            aiohttp.ClientError: If the HTTP request fails at the transport
                level.
            TimeoutError: If the request exceeds ``timeout_seconds``; covers
                ``asyncio.TimeoutError``.
        """
        result = await self.request(
            "POST",
            "/topics",
            telegram_id=telegram_id,
            json_body={
                "name": name,
                "chat_id": chat_id,
                "message_thread_id": message_thread_id,
                "icon_color": icon_color,
                "icon_custom_emoji_id": icon_custom_emoji_id,
            },
        )
        if not isinstance(result, dict):
            raise ValueError("Unexpected topic response")
        return result

    async def close(self) -> None:
        """
        Close the HTTP session created by this client.

        Purpose:
            Release aiohttp resources during application shutdown.

        Notes:
            - Does nothing when no request was made or when the session was
              injected by the caller.
            - Safe to call more than once.
        """
        if self._session is None or not self._owns_session:
            return
        session = self._session
        self._session = None
        self._owns_session = False
        await session.close()

    def _get_session(self) -> aiohttp.ClientSession:
        """
        Return the HTTP session, creating it on first use.

        Purpose:
            Defers aiohttp session creation until the event loop is running.

        Returns:
            aiohttp.ClientSession: The injected or lazily created session.
        """
        if self._session is None:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self._timeout_seconds),
            )
            self._owns_session = True
        return self._session

    async def _build_api_error(
        self,
        response: aiohttp.ClientResponse,
        request_id: str,
    ) -> BackendApiError:
        """
        Build a ``BackendApiError`` from a non-2xx response.

        Purpose:
            Extract the standardized error envelope when available and fall
            back to generic values for malformed or non-JSON errors.

        Args:
            response: Non-2xx HTTP response from the backend.
            request_id: Request identifier from the ``X-Request-ID`` header.

        Returns:
            BackendApiError: Error carrying the status and envelope fields.
        """
        payload = await _read_json(response)
        if isinstance(payload, dict):
            code = str(payload.get("code") or _DEFAULT_ERROR_CODE)
            message = str(
                payload.get("message")
                or f"Backend request failed with status {response.status}",
            )
            description = str(payload.get("description") or "")
            envelope_request_id = payload.get("request_id")
            if envelope_request_id:
                request_id = str(envelope_request_id)
        else:
            code = _DEFAULT_ERROR_CODE
            message = f"Backend request failed with status {response.status}"
            description = ""
        return BackendApiError(
            response.status,
            code,
            message,
            description,
            request_id,
        )


def _normalize_params(
    params: Mapping[str, object] | Sequence[tuple[str, object]],
) -> list[tuple[str, str]]:
    """
    Convert query parameters to a list of string pairs.

    Purpose:
        Preserves repeated keys while allowing sequence values in mappings and
        scalar values in pair sequences.

    Args:
        params: Mapping of parameter names to values or sequences of values, or
            a sequence of ``(name, value)`` pairs.

    Returns:
        list[tuple[str, str]]: Query pairs safe to pass to ``URL.with_query``.
    """
    if isinstance(params, Mapping):
        pairs: list[tuple[str, str]] = []
        for key, value in params.items():
            if _is_sequence(value):
                pairs.extend((str(key), str(item)) for item in value)
            else:
                pairs.append((str(key), str(value)))
        return pairs
    return [(str(key), str(value)) for key, value in params]


def _is_sequence(value: object) -> bool:
    """
    Check whether a query value represents multiple repeated values.

    Purpose:
        Treats strings and bytes as scalar values even though they are
        sequences.

    Args:
        value: Query parameter value to inspect.

    Returns:
        bool: ``True`` when ``value`` is a non-string sequence.
    """
    return isinstance(value, Sequence) and not isinstance(
        value,
        (str, bytes, bytearray),
    )


async def _read_json(response: aiohttp.ClientResponse) -> object | None:
    """
    Read a JSON body without raising for empty or malformed payloads.

    Purpose:
        Allows error handling to fall back to generic values when the backend
        returns a non-JSON error page.

    Args:
        response: HTTP response whose body should be decoded.

    Returns:
        object | None: Parsed JSON value, or ``None`` when the body is empty or
            not valid JSON.
    """
    try:
        text = await response.text()
    except (aiohttp.ClientError, UnicodeDecodeError):
        return None
    if not text:
        return None
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def _elapsed_ms(started_at: float) -> float:
    """
    Calculate elapsed time in milliseconds.

    Purpose:
        Produces the ``duration_ms`` value for backend request logging.

    Args:
        started_at: Start timestamp from ``time.perf_counter()``.

    Returns:
        float: Elapsed milliseconds rounded to 2 decimal places.
    """
    return round((time.perf_counter() - started_at) * 1000, 2)
