from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from src.core.config import Settings
from src.services.backend_client import BackendClient


class ServicesMiddleware(BaseMiddleware):
    """Middleware that injects shared application services into handler data."""

    def __init__(
        self,
        backend_client: BackendClient | None,
        settings: Settings,
    ) -> None:
        """
        Initialize the services middleware.

        Purpose:
            Store the optional backend client and application settings that
            handlers receive through update data.

        Args:
            backend_client: Signed backend client, or ``None`` when the backend
                is not configured.
            settings: Application settings used by handlers.
        """
        self._backend_client = backend_client
        self._settings = settings

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """
        Inject the backend client and settings and invoke the next handler.

        Purpose:
            Make ``data["backend_client"]`` and ``data["settings"]`` available
            to every handler without importing application wiring.

        Args:
            handler: Next middleware or handler in the chain.
            event: Incoming Telegram object.
            data: Middleware data passed to the handler.

        Returns:
            Any: The result returned by the wrapped handler.
        """
        data["backend_client"] = self._backend_client
        data["settings"] = self._settings
        return await handler(event, data)
