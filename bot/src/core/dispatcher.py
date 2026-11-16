from aiogram import Dispatcher

from src.core.config import Settings
from src.core.lifetime import register_lifetime
from src.core.storage import create_storage
from src.handlers import router as root_router
from src.middlewares.logging import LoggingMiddleware
from src.middlewares.services import ServicesMiddleware
from src.services.backend_client import BackendClient


def create_dispatcher(settings: Settings) -> Dispatcher:
    """
    Create and configure the aiogram dispatcher.

    Purpose:
        Builds a ``Dispatcher`` backed by Redis storage, attaches the logging
        middleware, installs the backend services middleware, includes the
        root router, and registers lifetime hooks.

    Args:
        settings: Application settings used for storage, backend integration,
            and lifetime handlers.

    Returns:
        Dispatcher: Dispatcher ready to process updates.

    Notes:
        - The backend client is created only when ``BACKEND_API_BASE_URL`` and
          ``BACKEND_HMAC_SECRET`` are both configured; otherwise the services
          middleware injects ``backend_client=None``.
        - ``ServicesMiddleware`` is always installed so every handler receives
          ``settings`` and the optional backend client.
        - aiogram's ``Dispatcher`` registers ``fsm.close`` on shutdown, so the
          Redis storage is closed automatically; do not close it separately.
    """
    dispatcher = Dispatcher(storage=create_storage(settings))
    dispatcher.update.outer_middleware(LoggingMiddleware())

    backend_client: BackendClient | None = None
    if settings.backend_api_base_url and settings.backend_hmac_secret is not None:
        backend_client = BackendClient(
            settings.backend_api_base_url,
            settings.backend_hmac_secret.get_secret_value(),
            timeout_seconds=settings.backend_request_timeout_seconds,
        )

    dispatcher.update.outer_middleware(ServicesMiddleware(backend_client, settings))

    dispatcher.include_router(root_router)
    register_lifetime(dispatcher, settings, backend_client=backend_client)
    return dispatcher
