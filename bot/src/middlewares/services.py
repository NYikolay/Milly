from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from src.services.backend_client import BackendClient


class ServicesMiddleware(BaseMiddleware):
    """Middleware that injects shared application services into handler data."""

    def __init__(self, backend_client: BackendClient) -> None:
        """
        Initialize the services middleware.

        Purpose:
            Stores the backend client that handlers receive through update
            data.

        Args:
            backend_client: Signed client used to call the backend API.
        """
        self._backend_client = backend_client

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """
        Inject the backend client and invoke the next handler.

        Purpose:
            Makes ``data["backend_client"]`` available to all handlers without
            importing application wiring.

        Args:
            handler: Next middleware or handler in the chain.
            event: Incoming Telegram object.
            data: Middleware data passed to the handler.

        Returns:
            Any: The result returned by the wrapped handler.
        """
        data["backend_client"] = self._backend_client
        return await handler(event, data)
