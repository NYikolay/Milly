# Bot-Initiated Registration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an HMAC-authenticated bot registration endpoint that creates a Telegram user/profile or reports that the user already exists, without issuing tokens.

**Architecture:** A new `BotPrincipalDep` verifies bot HMAC headers but skips the user lookup. A `BotRegistrationService` reuses `AuthRepository` to lock the Telegram identity, create `User` + `TelegramProfile` when missing, or return the existing identity. `POST /api/v1/bot/registrations` exposes the service and returns `is_new` plus the existing `UserResponse`.

**Tech Stack:** Python 3.14, FastAPI 0.156.x, Pydantic 2.x, SQLAlchemy 2.x async, PostgreSQL, pytest.

**Spec:** `docs/superpowers/specs/2026-11-16-bot-start-registration-design.md`

## Global Constraints

- Do not add runtime or dev dependencies.
- `domain` and `application` must not import FastAPI, Starlette, SQLAlchemy, Pydantic, ORM models, infrastructure, composition, or task modules.
- `api` must not import ORM models or concrete infrastructure; use composition through `api/deps.py`.
- All API errors use `ErrorCode`/`AppError`; never raise string-coded HTTP errors for business failures.
- New routes use `StandardizedAPIRouter` and `document_errors`.
- Every new function, method, and class needs an English docstring with `Purpose`, plus `Args`/`Returns`/`Raises`/`Notes` where applicable.
- Services and repositories flush but never commit; `SessionDep` owns the transaction boundary.
- No migration, no new table, no auth session, no JWT, no refresh cookie.
- Identity comes only from the verified `X-Bot-Telegram-Id`; `telegram_id`, `timezone`, and `bot_api_version` are rejected in the body.
- `is_bot = true` is rejected with `422 validation_error`.
- New users get `timezone = "UTC"` and `bot_api_version = None`.
- Existing profiles are not updated by this route.
- The route returns `200 OK` for both new and existing users; `is_new` differentiates them.
- Final verification: `poetry run pytest -q`, `poetry run ruff check .`, `poetry run ruff format --check src tests`, `poetry run mypy src tests`, `graphify update .`.

## Review Focus

- A valid HMAC request for an unknown `telegram_id` creates exactly one user and one Telegram profile.
- A second request for the same `telegram_id` returns `is_new=false`, creates no duplicate, and leaves the profile unchanged.
- A body field `telegram_id`, `timezone`, `bot_api_version`, or `is_bot=true` cannot create or override identity.
- Missing, partial, invalid, stale, or replayed HMAC headers return `401`; missing `BOT_HMAC_SECRET` with all four headers returns `503`.
- Header completeness is checked before configuration: partial headers return `401` even when the secret is unset.
- The response never contains access/refresh tokens or `Set-Cookie`.
- The new operation appears in OpenAPI with `200`, `BotRegistrationResponse`, and the standard error set.
- The protected-route matrix automatically covers the new path and gets `401` without credentials.
- Existing Mini App login, bot-HMAC routes, and topic routes keep their behavior.

---

### Task 1: Add the bot-principal dependency without a user lookup

**Files:**
- Modify: `src/backend/api/deps.py`
- Modify: `tests/test_bot_auth_dependency.py`

**Interfaces:**
- Consumes: `HmacBotRequestVerifier`, `BotPrincipal`, existing bot header parsing and error classes.
- Produces:
  - `_verify_bot_principal(request: Request) -> BotPrincipal` — shared HMAC verification helper.
  - `get_bot_principal(request: Request) -> BotPrincipal` — requires all bot headers, returns the verified principal, and never queries `AuthService`.
  - `BotPrincipalDep = Annotated[BotPrincipal, Depends(get_bot_principal)]`.

- [ ] **Step 1: Write the failing dependency tests**

Add `BotPrincipalDep` to the imports from `backend.api.deps` in `tests/test_bot_auth_dependency.py`, add this route next to `principal_route`, and register it in `make_test_app`:

```python
async def bot_principal_route(principal: BotPrincipalDep) -> dict[str, object]:
    """Return the verified bot identity without resolving an application user."""
    return {"telegram_id": principal.telegram_id, "nonce": principal.nonce}
```

```python
    app.add_api_route("/_test/bot-principal", bot_principal_route, methods=["GET"])
```

Add these tests:

```python
async def test_bot_principal_route_skips_user_lookup() -> None:
    """Verify the signature and return the principal without a user query."""
    principal = BotPrincipal(
        telegram_id=TELEGRAM_ID,
        nonce=NONCE,
        timestamp=TIMESTAMP,
    )
    app, service = make_test_app(
        make_settings(),
        user=None,
        verifier=FakeBotVerifier(principal),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers=bot_headers(raw_path="/_test/bot-principal"),
        )

    assert response.status_code == 200
    assert response.json() == {"telegram_id": TELEGRAM_ID, "nonce": NONCE}
    assert service.telegram_ids == []
    assert service.user_ids == []


async def test_bot_principal_route_requires_headers() -> None:
    """Reject a request without any bot authentication header."""
    app, _ = make_test_app(
        make_settings(),
        user=None,
        verifier=FakeBotVerifier(
            BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
        ),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/bot-principal")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_bot_principal_route_rejects_partial_headers() -> None:
    """Reject a request carrying only part of the bot header set."""
    app, _ = make_test_app(
        make_settings(),
        user=None,
        verifier=FakeBotVerifier(
            BotPrincipal(telegram_id=TELEGRAM_ID, nonce=NONCE, timestamp=TIMESTAMP)
        ),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers={"X-Bot-Telegram-Id": str(TELEGRAM_ID)},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_bot_principal_route_requires_configured_verifier() -> None:
    """Report missing bot configuration when all headers are present."""
    app, _ = make_test_app(make_settings(), user=None, verifier=None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers=bot_headers(raw_path="/_test/bot-principal"),
        )

    assert response.status_code == 503
    assert response.json()["code"] == "auth_not_configured"


async def test_bot_principal_route_checks_header_completeness_before_config() -> None:
    """Return 401 for partial headers even when the verifier is unconfigured."""
    app, _ = make_test_app(make_settings(), user=None, verifier=None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/_test/bot-principal",
            headers={"X-Bot-Telegram-Id": str(TELEGRAM_ID)},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_bot_principal_route_rejects_invalid_signature() -> None:
    """Reject a header set whose HMAC signature does not match."""
    app, _ = make_test_app(
        make_settings(),
        user=None,
        verifier=make_hmac_verifier(FakeNonceStore()),
    )
    headers = bot_headers(raw_path="/_test/bot-principal")
    headers["X-Bot-Signature"] = "v1=" + "0" * 64

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/_test/bot-principal", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
```

- [ ] **Step 2: Run the dependency tests to verify they fail**

Run: `poetry run pytest tests/test_bot_auth_dependency.py -q`

Expected: FAIL with `ImportError` for `BotPrincipalDep` / missing route.

- [ ] **Step 3: Extract the shared verifier helper**

In `src/backend/api/deps.py`, move the body of `_principal_from_bot` from the verifier lookup through `verifier.verify(...)` into:

```python
async def _verify_bot_principal(request: Request) -> BotPrincipal:
    """
    Verify signed bot headers and return the trusted Telegram identity.

    Purpose:
        Share HMAC verification between routes that require an existing user
        and the bot registration route that intentionally allows unknown users.

    Args:
        request: Incoming request carrying the bot verifier and the signed
            method, path, query, body, and headers.

    Returns:
        BotPrincipal: Verified Telegram identity, nonce, and timestamp.

    Raises:
        AuthNotConfiguredError: If no bot request verifier is configured.
        BotAuthenticationError: If the headers are malformed or the signature
            is invalid, stale, or replayed.
        ServiceUnavailableError: If the replay store is unreachable.

    Notes:
        - Reads and caches the raw body for the signature hash.
        - Does not query ``AuthService`` and does not require an existing user.
        - Signatures, bodies, nonces, and the shared secret are never logged.
    """
```

The helper keeps the existing header parsing, body hashing, raw path/query handling, and `verifier.verify(...)` call. `_principal_from_bot` becomes:

```python
async def _principal_from_bot(request: Request, service: AuthService) -> RequestPrincipal:
    """
    Verify bot headers and resolve the linked application user.

    Purpose:
        Turn a signed bot request into the uniform ``RequestPrincipal`` used by
        protected routes that require an existing application user.

    Args:
        request: Incoming request carrying the bot verifier and the signed
            method, path, query, body, and headers.
        service: Authentication service used to resolve the Telegram identity
            to an application user.

    Returns:
        RequestPrincipal: Resolved user identity with ``auth_method`` set to
            ``"bot_hmac"``.

    Raises:
        AuthNotConfiguredError: If no bot request verifier is configured.
        BotAuthenticationError: If the headers are malformed, the signature is
            invalid, stale, or replayed, or the Telegram identity has no user.
        ServiceUnavailableError: If the replay store is unreachable.

    Notes:
        - Delegates signature, nonce, and timestamp checks to
          ``_verify_bot_principal``.
        - Rejects unknown Telegram identities instead of creating a user.
        - Binds ``auth_method``, ``telegram_id``, and ``user_id`` to the
          structlog context for downstream logs.
        - Propagates every error from the verifier and the user lookup.
    """
    principal = await _verify_bot_principal(request)
    user = await service.get_user_by_telegram_id(principal.telegram_id)
    if user is None:
        logger.warning(
            "auth.bot_request.rejected",
            reason="unknown_telegram_id",
            telegram_id=principal.telegram_id,
        )
        raise BotAuthenticationError("Authentication required")
    structlog.contextvars.bind_contextvars(
        auth_method="bot_hmac",
        telegram_id=principal.telegram_id,
        user_id=user.id,
    )
    return RequestPrincipal(
        user_id=user.id,
        telegram_id=principal.telegram_id,
        auth_method="bot_hmac",
    )
```

- [ ] **Step 4: Add `get_bot_principal` and its annotated alias**

Add after `_verify_bot_principal`:

```python
async def get_bot_principal(request: Request) -> BotPrincipal:
    """
    Authenticate a bot-only request without resolving an application user.

    Purpose:
        Support bot registration before a user exists while keeping the
        existing ``CurrentAccessDep`` strict about unknown Telegram identities.

    Args:
        request: Incoming request carrying the signed bot headers.

    Returns:
        BotPrincipal: Verified Telegram identity from the HMAC headers.

    Raises:
        UnauthorizedError: If no bot headers are present.
        BotAuthenticationError: If the headers are partial or invalid.
        AuthNotConfiguredError: If the verifier is not configured.

    Notes:
        - Missing headers are checked before the verifier so an unauthenticated
          request gets ``401`` even when ``BOT_HMAC_SECRET`` is unset.
        - The request body is not parsed here; the route validates it later.
    """
    present = [request.headers.get(name) is not None for name in _BOT_HEADERS]
    if not any(present):
        raise UnauthorizedError("Authentication required")
    if not all(present):
        logger.warning(
            "auth.bot_request.rejected",
            reason="missing_headers",
        )
        raise BotAuthenticationError("Authentication required")
    return await _verify_bot_principal(request)


BotPrincipalDep = Annotated[BotPrincipal, Depends(get_bot_principal)]
```

Add `BotPrincipal` to the imports from `backend.domain.auth.models`.

- [ ] **Step 5: Run the dependency tests to verify they pass**

Run: `poetry run pytest tests/test_bot_auth_dependency.py -q`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/backend/api/deps.py tests/test_bot_auth_dependency.py
git commit -m "feat: add bot principal dependency for registration"
```

---

### Task 2: Add the registration service, composition factory, and dependency

**Files:**
- Modify: `src/backend/domain/auth/models.py`
- Create: `src/backend/application/bot_registration/__init__.py`
- Create: `src/backend/application/bot_registration/service.py`
- Create: `src/backend/composition/bot_registration.py`
- Modify: `src/backend/api/deps.py`
- Create: `tests/test_bot_registration_service.py`
- Modify: `tests/test_composition.py`

**Interfaces:**
- Consumes: `AuthRepository`, `TelegramUser`, `TelegramIdentity`, `User`, `TelegramProfile`.
- Produces:
  - `BotRegistrationResult(identity: TelegramIdentity, is_new: bool)`.
  - `BotRegistrationService(repository: AuthRepository)`.
  - `BotRegistrationService.register(telegram_id: int, *, first_name: str, last_name: str | None = None, username: str | None = None, language_code: str | None = None, is_premium: bool = False, is_bot: bool | None = None, added_to_attachment_menu: bool | None = None, allows_write_to_pm: bool | None = None, photo_url: str | None = None) -> BotRegistrationResult`.
  - `build_bot_registration_service(session: AsyncSession) -> BotRegistrationService`.
  - `get_bot_registration_service(session: SessionDep) -> BotRegistrationService`.
  - `BotRegistrationServiceDep = Annotated[BotRegistrationService, Depends(get_bot_registration_service)]`.

- [ ] **Step 1: Write the failing service tests**

Create `tests/test_bot_registration_service.py`:

```python
from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from backend.application.bot_registration.service import BotRegistrationService
from backend.application.ports.auth import AuthRepository
from backend.domain.auth.models import TelegramIdentity, TelegramUser
from backend.domain.entities import TelegramProfile, User

NOW = datetime(2026, 11, 16, 10, 0, tzinfo=UTC)
TELEGRAM_ID = 123456789


def make_identity() -> TelegramIdentity:
    """Build a persisted user/profile pair for service assertions."""
    user = User(id=7, timezone="UTC", created_at=NOW, updated_at=NOW)
    profile = TelegramProfile(
        id=11,
        user_id=7,
        telegram_id=TELEGRAM_ID,
        first_name="Иван",
    )
    user.telegram_profile = profile
    return TelegramIdentity(user=user, profile=profile)


def make_repository() -> AsyncMock:
    """Build an async repository double constrained to the auth port."""
    return AsyncMock(spec=AuthRepository)


async def test_register_new_user_creates_user_and_profile() -> None:
    """Create a user/profile pair when the Telegram identity is unknown."""
    repository = make_repository()
    repository.get_identity_by_telegram_id.return_value = None
    repository.create_user_with_profile.return_value = make_identity()
    service = BotRegistrationService(repository)

    result = await service.register(
        TELEGRAM_ID,
        first_name="Иван",
        last_name="Петров",
        username="ivan",
        language_code="ru",
        is_premium=True,
        is_bot=False,
        added_to_attachment_menu=True,
        allows_write_to_pm=None,
        photo_url=None,
    )

    assert result.is_new is True
    assert result.identity.profile.telegram_id == TELEGRAM_ID
    repository.acquire_telegram_lock.assert_awaited_once_with(TELEGRAM_ID)
    repository.get_identity_by_telegram_id.assert_awaited_once_with(TELEGRAM_ID)
    data = repository.create_user_with_profile.await_args.args[0]
    assert data == TelegramUser(
        id=TELEGRAM_ID,
        first_name="Иван",
        last_name="Петров",
        username="ivan",
        language_code="ru",
        is_premium=True,
        is_bot=False,
        added_to_attachment_menu=True,
        allows_write_to_pm=None,
        photo_url=None,
    )
    assert repository.create_user_with_profile.await_args.kwargs == {"bot_api_version": None}


async def test_register_existing_user_returns_is_new_false() -> None:
    """Return the existing identity without creating or updating anything."""
    repository = make_repository()
    identity = make_identity()
    repository.get_identity_by_telegram_id.return_value = identity
    service = BotRegistrationService(repository)

    result = await service.register(TELEGRAM_ID, first_name="Другое имя")

    assert result.is_new is False
    assert result.identity is identity
    repository.acquire_telegram_lock.assert_awaited_once_with(TELEGRAM_ID)
    repository.create_user_with_profile.assert_not_awaited()
    repository.update_profile.assert_not_awaited()


async def test_register_acquires_lock_before_identity_lookup() -> None:
    """Serialize concurrent registrations before reading the identity."""
    calls: list[tuple[str, int]] = []

    class RecordingRepository:
        """Repository double recording the registration call order."""

        async def acquire_telegram_lock(self, telegram_id: int) -> None:
            """Record the advisory lock acquisition."""
            calls.append(("lock", telegram_id))

        async def get_identity_by_telegram_id(
            self,
            telegram_id: int,
        ) -> TelegramIdentity | None:
            """Record the identity lookup and return no identity."""
            calls.append(("lookup", telegram_id))
            return None

        async def create_user_with_profile(
            self,
            data: TelegramUser,
            *,
            bot_api_version: str | None = None,
        ) -> TelegramIdentity:
            """Record the create and return a prepared identity."""
            calls.append(("create", data.id))
            return make_identity()

    service = BotRegistrationService(RecordingRepository())  # type: ignore[arg-type]

    await service.register(TELEGRAM_ID, first_name="Иван")

    assert calls == [
        ("lock", TELEGRAM_ID),
        ("lookup", TELEGRAM_ID),
        ("create", TELEGRAM_ID),
    ]
```

- [ ] **Step 2: Run the service tests to verify they fail**

Run: `poetry run pytest tests/test_bot_registration_service.py -q`

Expected: FAIL with missing `backend.application.bot_registration` module.

- [ ] **Step 3: Add the result DTO**

Append to `src/backend/domain/auth/models.py`:

```python
@dataclass(frozen=True)
class BotRegistrationResult:
    """Outcome of a bot-initiated Telegram registration."""

    identity: TelegramIdentity
    is_new: bool
```

- [ ] **Step 4: Implement the service**

Create `src/backend/application/bot_registration/__init__.py`:

```python
"""Application services for bot-initiated Telegram registration."""
```

Create `src/backend/application/bot_registration/service.py`:

```python
"""Bot-initiated Telegram registration use case."""

from __future__ import annotations

import structlog

from backend.application.ports.auth import AuthRepository
from backend.domain.auth.models import (
    BotRegistrationResult,
    TelegramUser,
)

logger = structlog.get_logger(__name__)


class BotRegistrationService:
    """Creates or returns a Telegram user identified by a verified bot request."""

    def __init__(self, repository: AuthRepository) -> None:
        """
        Initialize the service with its persistence port.

        Purpose:
            Bind registration to the caller's request-scoped repository and
            transaction boundary.

        Args:
            repository: Persistence operations for users and Telegram profiles.

        Notes:
            - The service never commits; the request unit of work owns the
              transaction boundary.
        """
        self._repository = repository

    async def register(
        self,
        telegram_id: int,
        *,
        first_name: str,
        last_name: str | None = None,
        username: str | None = None,
        language_code: str | None = None,
        is_premium: bool = False,
        is_bot: bool | None = None,
        added_to_attachment_menu: bool | None = None,
        allows_write_to_pm: bool | None = None,
        photo_url: str | None = None,
    ) -> BotRegistrationResult:
        """
        Create a user/profile pair or return the existing identity.

        Purpose:
            Let the external bot complete its first ``/start`` without
            weakening the strict user lookup used by other bot-HMAC routes.

        Args:
            telegram_id: Verified Telegram identity from the HMAC header.
            first_name: Telegram first name.
            last_name: Optional Telegram last name.
            username: Optional Telegram username.
            language_code: Optional Telegram language code.
            is_premium: Telegram Premium flag.
            is_bot: Telegram bot flag; the route rejects ``True``.
            added_to_attachment_menu: Optional Telegram attachment-menu flag.
            allows_write_to_pm: Optional Telegram messaging permission.
            photo_url: Optional Telegram profile photo URL.

        Returns:
            BotRegistrationResult: Existing or newly created identity and
                whether it was created by this call.

        Notes:
            - Acquires the Telegram advisory lock before the identity lookup.
            - Existing profiles are returned unchanged.
            - New profiles get ``timezone='UTC'`` from the user default and
              ``bot_api_version=None``.
            - Flushes through the repository but does not commit.
            - Logs only identifiers and the new/existing flag.
        """
        await self._repository.acquire_telegram_lock(telegram_id)
        identity = await self._repository.get_identity_by_telegram_id(telegram_id)
        if identity is not None:
            logger.info(
                "bot.registration.completed",
                telegram_id=telegram_id,
                user_id=identity.user.id,
                is_new=False,
            )
            return BotRegistrationResult(identity=identity, is_new=False)

        data = TelegramUser(
            id=telegram_id,
            first_name=first_name,
            last_name=last_name,
            username=username,
            language_code=language_code,
            is_premium=is_premium,
            is_bot=is_bot,
            added_to_attachment_menu=added_to_attachment_menu,
            allows_write_to_pm=allows_write_to_pm,
            photo_url=photo_url,
        )
        identity = await self._repository.create_user_with_profile(
            data,
            bot_api_version=None,
        )
        logger.info(
            "bot.registration.completed",
            telegram_id=telegram_id,
            user_id=identity.user.id,
            is_new=True,
        )
        return BotRegistrationResult(identity=identity, is_new=True)
```

- [ ] **Step 5: Add composition and dependency wiring**

Create `src/backend/composition/bot_registration.py`:

```python
"""Composition factory for bot-initiated Telegram registration."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.bot_registration.service import BotRegistrationService
from backend.infrastructure.persistence.sqlalchemy.auth_repository import (
    SqlAlchemyAuthRepository,
)


def build_bot_registration_service(session: AsyncSession) -> BotRegistrationService:
    """
    Build the bot registration service for one request session.

    Purpose:
        Select the SQLAlchemy auth repository in the composition root while
        keeping the application layer free of concrete adapters.

    Args:
        session: Request-scoped async session owning the transaction.

    Returns:
        BotRegistrationService: Service wired over the supplied session.

    Notes:
        - Constructing the repository performs no I/O and opens no transaction.
        - The service does not commit; the request dependency owns the
          transaction boundary.
    """
    return BotRegistrationService(SqlAlchemyAuthRepository(session))
```

In `src/backend/api/deps.py`, import `BotRegistrationService` and
`build_bot_registration_service`, then add next to the auth service dependency:

```python
async def get_bot_registration_service(session: SessionDep) -> BotRegistrationService:
    """
    Build the bot registration service for the current request.

    Purpose:
        Give the bot-only registration route the same request-scoped session
        and transaction boundary as other protected routes.

    Args:
        session: Request-scoped database session.

    Returns:
        BotRegistrationService: Registration service backed by the session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return build_bot_registration_service(session)


BotRegistrationServiceDep = Annotated[
    BotRegistrationService,
    Depends(get_bot_registration_service),
]
```

Add to `tests/test_composition.py`:

```python
from backend.application.bot_registration.service import BotRegistrationService
from backend.composition.bot_registration import build_bot_registration_service


def test_bot_registration_composition_builds_service() -> None:
    """Build the bot registration service over the supplied session."""
    service = build_bot_registration_service(RecordingSession())  # type: ignore[arg-type]
    assert isinstance(service, BotRegistrationService)
```

- [ ] **Step 6: Run the service and composition tests to verify they pass**

Run: `poetry run pytest tests/test_bot_registration_service.py tests/test_composition.py -q`

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/backend/domain/auth/models.py \
  src/backend/application/bot_registration \
  src/backend/composition/bot_registration.py \
  src/backend/api/deps.py \
  tests/test_bot_registration_service.py tests/test_composition.py
git commit -m "feat: add bot registration service"
```

---

### Task 3: Expose the registration route and freeze its contract

**Files:**
- Create: `src/backend/api/bot_schemas.py`
- Create: `src/backend/api/routes/bot.py`
- Modify: `src/backend/api/router.py`
- Create: `tests/test_bot_registration_api.py`
- Modify: `tests/test_openapi_contract.py`
- Modify: `docs/api.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: `BotPrincipalDep`, `BotRegistrationServiceDep`, `user_response`, `StandardizedAPIRouter`, `document_errors`.
- Produces:
  - `BotRegistrationRequest` with `extra="forbid"` and the profile fields from the spec.
  - `BotRegistrationResponse(is_new: bool, user: UserResponse)`.
  - `POST /api/v1/bot/registrations`, operation ID `bot-register_telegram_user`, status `200`.

- [ ] **Step 1: Write the failing API tests**

Create `tests/test_bot_registration_api.py`:

```python
from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.api.deps import get_bot_principal, get_bot_registration_service
from backend.domain.auth.models import (
    BotPrincipal,
    BotRegistrationResult,
    TelegramIdentity,
)
from backend.domain.entities import TelegramProfile, User

NOW = datetime(2026, 11, 16, 10, 0, tzinfo=UTC)
TELEGRAM_ID = 123456789


def _identity(*, is_new: bool = True) -> TelegramIdentity:
    """Build a persisted identity for the registration service double."""
    user = User(id=7, timezone="UTC", created_at=NOW, updated_at=NOW)
    profile = TelegramProfile(
        id=11,
        user_id=7,
        telegram_id=TELEGRAM_ID,
        first_name="Иван",
        last_name="Петров",
        username="ivan",
        language_code="ru",
        is_premium=False,
    )
    user.telegram_profile = profile
    return TelegramIdentity(user=user, profile=profile)


class FakeBotRegistrationService:
    """Registration service double recording calls and returning a result."""

    def __init__(self, result: BotRegistrationResult) -> None:
        """Store the prepared result and initialize call recording."""
        self.result = result
        self.calls: list[dict[str, Any]] = []

    async def register(self, telegram_id: int, **kwargs: Any) -> BotRegistrationResult:
        """Record the registration arguments and return the prepared result."""
        self.calls.append({"telegram_id": telegram_id, **kwargs})
        return self.result


@pytest.fixture
def fake_registration_service() -> FakeBotRegistrationService:
    """Build a fake service that reports a newly created user."""
    return FakeBotRegistrationService(
        BotRegistrationResult(identity=_identity(is_new=True), is_new=True)
    )


@pytest.fixture
async def registration_client(
    app: FastAPI,
    fake_registration_service: FakeBotRegistrationService,
) -> AsyncIterator[AsyncClient]:
    """Yield a client with a verified bot principal and fake service."""
    app.dependency_overrides[get_bot_principal] = lambda: BotPrincipal(
        telegram_id=TELEGRAM_ID,
        nonce="nonce",
        timestamp=1,
    )
    app.dependency_overrides[get_bot_registration_service] = lambda: (
        fake_registration_service
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_register_new_user_returns_is_new_true(
    registration_client: AsyncClient,
    fake_registration_service: FakeBotRegistrationService,
) -> None:
    """Create a new profile and return the existing user response shape."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={
            "first_name": "Иван",
            "last_name": "Петров",
            "username": "ivan",
            "language_code": "ru",
            "is_premium": False,
            "is_bot": False,
            "added_to_attachment_menu": None,
            "allows_write_to_pm": None,
            "photo_url": None,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["is_new"] is True
    assert payload["user"]["timezone"] == "UTC"
    assert payload["user"]["telegram_profile"]["telegram_id"] == TELEGRAM_ID
    assert payload["user"]["telegram_profile"]["bot_api_version"] is None
    call = fake_registration_service.calls[0]
    assert call["telegram_id"] == TELEGRAM_ID
    assert call["first_name"] == "Иван"
    assert call["last_name"] == "Петров"
    assert call["username"] == "ivan"
    assert call["language_code"] == "ru"
    assert call["is_premium"] is False
    assert call["is_bot"] is False
    assert call["added_to_attachment_menu"] is None
    assert call["allows_write_to_pm"] is None
    assert call["photo_url"] is None


async def test_register_existing_user_returns_is_new_false(
    app: FastAPI,
    registration_client: AsyncClient,
) -> None:
    """Report an existing user without changing the response shape."""
    service = FakeBotRegistrationService(
        BotRegistrationResult(identity=_identity(), is_new=False)
    )
    app.dependency_overrides[get_bot_registration_service] = lambda: service

    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={"first_name": "Иван"},
    )

    assert response.status_code == 200
    assert response.json()["is_new"] is False


async def test_is_bot_true_is_rejected(
    registration_client: AsyncClient,
    fake_registration_service: FakeBotRegistrationService,
) -> None:
    """Reject an attempt to register a bot account."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={"first_name": "Бот", "is_bot": True},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert fake_registration_service.calls == []


async def test_telegram_id_in_body_is_rejected(
    registration_client: AsyncClient,
    fake_registration_service: FakeBotRegistrationService,
) -> None:
    """Reject identity fields that are not part of the signed request body."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={"first_name": "Иван", "telegram_id": 999},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert fake_registration_service.calls == []


async def test_first_name_is_required(registration_client: AsyncClient) -> None:
    """Reject a profile without a first name."""
    response = await registration_client.post(
        "/api/v1/bot/registrations",
        json={},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


async def test_missing_bot_headers_returns_401(app: FastAPI) -> None:
    """Reject an unauthenticated registration request before the service runs."""
    app.dependency_overrides.clear()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/bot/registrations",
            json={"first_name": "Иван"},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_unconfigured_verifier_returns_503(app: FastAPI) -> None:
    """Report missing bot configuration when signed headers are present."""
    app.dependency_overrides.clear()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/bot/registrations",
            json={"first_name": "Иван"},
            headers={
                "X-Bot-Telegram-Id": str(TELEGRAM_ID),
                "X-Bot-Timestamp": "1",
                "X-Bot-Nonce": "nonce",
                "X-Bot-Signature": "v1=" + "0" * 64,
            },
        )

    assert response.status_code == 503
    assert response.json()["code"] == "auth_not_configured"
```

- [ ] **Step 2: Run the API tests to verify they fail**

Run: `poetry run pytest tests/test_bot_registration_api.py -q`

Expected: FAIL with `404` for the missing route.

- [ ] **Step 3: Implement the schemas**

Create `src/backend/api/bot_schemas.py`:

```python
"""Pydantic request and response schemas for bot-only routes."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.api.auth.schemas import UserResponse


class BotRegistrationRequest(BaseModel):
    """Telegram profile payload supplied by the external bot."""

    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=64)
    last_name: str | None = Field(default=None, max_length=64)
    username: str | None = Field(default=None, max_length=32)
    language_code: str | None = Field(default=None, max_length=16)
    is_premium: bool = False
    is_bot: bool | None = None
    added_to_attachment_menu: bool | None = None
    allows_write_to_pm: bool | None = None
    photo_url: str | None = None

    @field_validator("is_bot")
    @classmethod
    def _reject_bot_accounts(cls, value: bool | None) -> bool | None:
        """
        Reject bot accounts in the registration payload.

        Purpose:
            Keep bot registration limited to human Telegram users even if a
            caller constructs the payload manually.

        Args:
            value: Telegram bot flag.

        Returns:
            bool | None: The unchanged flag when it is not ``True``.

        Raises:
            ValueError: If the payload claims to be a bot.
        """
        if value is True:
            raise ValueError("Bot accounts cannot be registered")
        return value


class BotRegistrationResponse(BaseModel):
    """Result of a bot-initiated registration."""

    is_new: bool
    user: UserResponse
```

- [ ] **Step 4: Implement the route and register it**

Create `src/backend/api/routes/bot.py`:

```python
from __future__ import annotations

from backend.api.bot_schemas import BotRegistrationRequest, BotRegistrationResponse
from backend.api.deps import BotPrincipalDep, BotRegistrationServiceDep
from backend.api.errors.openapi import StandardizedAPIRouter, document_errors
from backend.api.mappers.auth import user_response
from backend.core.errors import ErrorCode

router = StandardizedAPIRouter(prefix="/bot", tags=["bot"])

_REGISTRATION_ERRORS = {
    ErrorCode.UNAUTHORIZED: (
        "The signed bot headers are missing, partial, invalid, stale, or replayed."
    ),
    ErrorCode.AUTH_NOT_CONFIGURED: "The bot HMAC secret is not configured.",
}


@router.post(
    "/registrations",
    response_model=BotRegistrationResponse,
    responses=document_errors(_REGISTRATION_ERRORS),
)
async def register_telegram_user(
    payload: BotRegistrationRequest,
    principal: BotPrincipalDep,
    service: BotRegistrationServiceDep,
) -> BotRegistrationResponse:
    """
    Register a Telegram user initiated by the external bot.

    Purpose:
        Create the user and Telegram profile on the first ``/start`` or report
        that the identity already exists, without issuing tokens.

    Args:
        payload: Telegram profile fields supplied by the bot.
        principal: Verified bot identity; ``telegram_id`` comes from the HMAC
            header and is never read from the body.
        service: Registration service operating in the request transaction.

    Returns:
        BotRegistrationResponse: ``is_new`` and the persisted user/profile.

    Raises:
        UnauthorizedError (HTTP 401): If the bot headers are missing or
            invalid.
        AuthNotConfiguredError (HTTP 503): If the bot HMAC secret is not
            configured.

    Notes:
        - The response is ``200`` for both new and existing users.
        - New users get ``timezone='UTC'`` and ``bot_api_version=None``.
        - No access token, refresh token, or cookie is created.
        - The request-scoped session commits after the response is built.
    """
    result = await service.register(
        principal.telegram_id,
        first_name=payload.first_name,
        last_name=payload.last_name,
        username=payload.username,
        language_code=payload.language_code,
        is_premium=payload.is_premium,
        is_bot=payload.is_bot,
        added_to_attachment_menu=payload.added_to_attachment_menu,
        allows_write_to_pm=payload.allows_write_to_pm,
        photo_url=payload.photo_url,
    )
    return BotRegistrationResponse(
        is_new=result.is_new,
        user=user_response(result.identity.user),
    )
```

In `src/backend/api/router.py`, import `bot` and include it before `auth` (order is
not semantically important):

```python
from backend.api.routes import (
    auth,
    bot,
    color_palette,
    ...
)

api_router.include_router(bot.router)
```

- [ ] **Step 5: Run the API tests to verify they pass**

Run: `poetry run pytest tests/test_bot_registration_api.py -q`

Expected: PASS.

- [ ] **Step 6: Update the frozen OpenAPI contract**

In `tests/test_openapi_contract.py`:

Add to `EXPECTED_PATHS`:

```python
        "/api/v1/bot/registrations",
```

Add to `EXPECTED_OPERATION_IDS`:

```python
    "post /api/v1/bot/registrations": "bot-register_telegram_user",
```

Add to `EXPECTED_ERROR_STATUSES`:

```python
    "post /api/v1/bot/registrations": _AUTH_ERROR_STATUSES,
```

Add to `EXPECTED_SUCCESS_SCHEMAS`:

```python
    "post /api/v1/bot/registrations": {"200": "BotRegistrationResponse"},
```

- [ ] **Step 7: Run the OpenAPI and auth-matrix tests to verify they pass**

Run: `poetry run pytest tests/test_openapi_contract.py tests/test_route_auth_matrix.py -q`

Expected: PASS; the new path is documented with `200` and the standard
error set, and the protected matrix gets `401` without credentials.

- [ ] **Step 8: Update API documentation**

In `docs/api.md`, add a `POST /api/v1/bot/registrations` section next to
`POST /api/v1/auth/telegram` with:

- the four `X-Bot-*` headers and a pointer to the bot-HMAC section;
- the request body from the spec;
- the `200` response with `is_new` and `UserResponse`;
- a note that `telegram_id` comes from the header, `timezone` is `UTC`,
  `bot_api_version` is `null`, and no tokens/cookies are returned;
- the error table `401`, `422`, `503`, `500`.

In `README.md`, in the bot-HMAC section, add one sentence: normal protected
bot routes still require an existing user, while first registration uses
`POST /api/v1/bot/registrations`, which verifies the same HMAC signature
without requiring a user row.

- [ ] **Step 9: Run the focused backend tests**

Run: `poetry run pytest tests/test_bot_auth_dependency.py tests/test_bot_registration_service.py tests/test_bot_registration_api.py tests/test_openapi_contract.py tests/test_route_auth_matrix.py -q`

Expected: PASS.

- [ ] **Step 10: Commit**

```bash
git add src/backend/api/bot_schemas.py \
  src/backend/api/routes/bot.py \
  src/backend/api/router.py \
  tests/test_bot_registration_api.py tests/test_openapi_contract.py \
  docs/api.md README.md
git commit -m "feat: add bot registration endpoint"
```

---

### Task 4: Final backend verification

**Files:**
- No new files.

- [ ] **Step 1: Run the full backend suite and static checks**

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
```

Expected: all commands exit `0`.

- [ ] **Step 2: Refresh the knowledge graph**

```bash
graphify update .
```

Expected: the graph updates without errors.

- [ ] **Step 3: Inspect the diff and confirm scope**

```bash
git status --short
git diff --stat
```

Expected: only the files listed in Tasks 1–3 plus the spec/plan are changed;
unrelated existing work is not staged or committed.

- [ ] **Step 4: Commit any remaining documentation changes**

```bash
git add docs/superpowers/specs/2026-11-16-bot-start-registration-design.md \
  docs/superpowers/plans/2026-11-16-bot-start-registration.md
git commit -m "docs: add bot registration spec and plan"
```
