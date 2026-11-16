import asyncio
from types import SimpleNamespace

from src.middlewares.services import ServicesMiddleware


def test_services_middleware_injects_client_and_settings() -> None:
    client = object()
    settings = SimpleNamespace(web_app_url="https://example.com")
    middleware = ServicesMiddleware(client, settings)  # type: ignore[arg-type]

    async def handler(event: object, data: dict[str, object]) -> object:
        return data["backend_client"], data["settings"]

    assert asyncio.run(middleware(handler, object(), {})) == (client, settings)
