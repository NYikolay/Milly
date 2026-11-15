import asyncio

from src.middlewares.services import ServicesMiddleware


def test_services_middleware_injects_backend_client() -> None:
    client = object()
    middleware = ServicesMiddleware(client)  # type: ignore[arg-type]

    async def handler(event: object, data: dict[str, object]) -> object:
        return data["backend_client"]

    assert asyncio.run(middleware(handler, object(), {})) is client
