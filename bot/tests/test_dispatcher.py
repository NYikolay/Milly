from collections.abc import Callable

import pytest
from aiogram import Router
from aiogram.fsm.storage.redis import RedisStorage

from src.core.config import Settings
from src.core.dispatcher import create_dispatcher
from src.middlewares.services import ServicesMiddleware


@pytest.fixture(autouse=True)
def isolated_root_router(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.core.dispatcher.root_router", Router())


def test_dispatcher_uses_redis_storage(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings()

    dispatcher = create_dispatcher(settings)

    assert isinstance(dispatcher.storage, RedisStorage)


def test_dispatcher_installs_services_middleware_when_backend_configured(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(
        backend_api_base_url="http://backend:8000/api/v1",
        backend_hmac_secret="b" * 32,
    )

    dispatcher = create_dispatcher(settings)

    assert any(
        isinstance(middleware, ServicesMiddleware)
        for middleware in dispatcher.update.outer_middleware
    )


def test_dispatcher_skips_services_middleware_without_backend_config(
    make_settings: Callable[..., Settings],
) -> None:
    dispatcher = create_dispatcher(make_settings())

    assert not any(
        isinstance(middleware, ServicesMiddleware)
        for middleware in dispatcher.update.outer_middleware
    )
