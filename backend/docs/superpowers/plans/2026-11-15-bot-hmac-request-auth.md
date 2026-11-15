# Bot HMAC Request Authentication Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the Milly bot call the existing protected backend API with a per-request HMAC signature and a signed `telegram_id`, without any JWT in the bot and without adding bot-specific HTTP endpoints.

**Architecture:** `get_current_access` becomes the single authentication boundary: it accepts either the existing Bearer JWT or HMAC bot headers, resolves the bot's `User` by `telegram_id`, and returns a `RequestPrincipal`. Existing routes keep using `.user_id`; the bot gets an aiohttp client that signs every request. A Redis-backed nonce store provides replay protection, and a narrow IP/CIDR exemption removes the bot from the global rate limiter.

**Tech Stack:** Python 3.14/FastAPI/Pydantic 2/SQLAlchemy 2/Redis on the backend; Python 3.11+/aiogram/aiohttp on the bot; pytest, ruff, mypy; structlog.

**Spec:** `backend/docs/superpowers/specs/2026-11-15-bot-hmac-request-auth-design.md`

## Global Constraints

- All paths are relative to the workspace root `/home/nyikolay/Projects/Milly`; run backend commands with `workdir: backend/` and bot commands with `workdir: bot/`.
- Do not add new HTTP routes. The bot calls the existing protected paths.
- The bot must not contain JWT, refresh tokens, or cookie sessions.
- Use exactly one authentication dependency: `backend/src/backend/api/deps.py:get_current_access`.
- HMAC contract is fixed: headers `X-Bot-Telegram-Id`, `X-Bot-Timestamp`, `X-Bot-Nonce`, `X-Bot-Signature: v1=<hex>`; canonical fields and known vector are copied verbatim from the spec.
- Backend secret env is `BOT_HMAC_SECRET`; bot secret env is `BACKEND_HMAC_SECRET`; both must receive the same value. Minimum 32 characters; never equal to `AUTH_JWT_SECRET` or `TELEGRAM_BOT_TOKEN`.
- `RATE_LIMIT_EXEMPT_NETWORKS` is a JSON list of IP/CIDR strings. Use only ASGI `scope["client"]`; never trust `X-Forwarded-For`.
- Replay protection uses Redis `SET NX EX`; tests must not require a live Redis or network.
- Bot authentication failures are 401 with `WWW-Authenticate: HMAC`; unknown `telegram_id` is 401 and must not create a user; missing secret is 503 `auth_not_configured`; Redis failure is 503 `service_unavailable`.
- Never log the HMAC secret, `X-Bot-Signature`, request bodies, or `Authorization`.
- Do not change Docker topology or add a shared network. Deployment prerequisites are documented only.
- Backend Python floor is 3.11 for route modules; backend runtime is Python 3.14. Bot package must remain importable on Python 3.11.
- The only new dependency is the backend's direct `redis` dependency (already transitive through `taskiq-redis`).
- Every new/changed function, method, and class needs an up-to-date English docstring.
- Do not commit unless the human partner explicitly asks; use the listed verification commands as checkpoints.
- TDD order is mandatory: write the failing test, run it, implement, run it again.

## Review Focus

- A bot request with a non-ASCII JSON body signs the exact UTF-8 bytes it sends; a mismatch must fail, not silently pass.
- Repeated query keys (`project_ids=1&project_ids=2`, `priorities=high&priorities=low`) are preserved in the URL and covered by the signature.
- A successful `204 No Content`/empty response returns `None` instead of raising a JSON parse error.
- An unknown `telegram_id` returns 401 and never auto-creates a user.
- Bearer JWT keeps working unchanged, and a request carrying both Bearer and bot headers is rejected as ambiguous.

---

### Task 1: Backend settings and rate-limit exemption

**Files:**
- Modify: `backend/src/backend/core/config.py`
- Modify: `backend/src/backend/core/middleware.py`
- Modify: `backend/src/backend/main.py`
- Modify: `backend/.env.example`
- Modify: `backend/compose.yml`
- Test: `backend/tests/test_config.py`
- Test: `backend/tests/test_middleware.py`

**Interfaces:**
- Produces: `Settings.bot_hmac_secret: SecretStr | None`, `Settings.bot_hmac_clock_skew_seconds: int`, `Settings.rate_limit_exempt_networks: list[str]`.
- Produces: `RateLimitMiddleware(..., exempt_networks: Sequence[str] = ())`.
- Produces: `create_app` passes `settings.rate_limit_exempt_networks` to `RateLimitMiddleware`.

- [ ] **Step 1: Write the failing settings tests**

Add to `backend/tests/test_config.py`:

```python
def test_bot_hmac_settings_default_to_disabled() -> None:
    settings = Settings(_env_file=None)

    assert settings.bot_hmac_secret is None
    assert settings.bot_hmac_clock_skew_seconds == 60
    assert settings.rate_limit_exempt_networks == []


def test_production_rejects_weak_bot_hmac_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            telegram_bot_token="123:token",
            auth_jwt_secret="a" * 32,
            bot_hmac_secret="short",
        )


def test_production_rejects_bot_secret_equal_to_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            telegram_bot_token="123:token",
            auth_jwt_secret="a" * 32,
            bot_hmac_secret="a" * 32,
        )


def test_invalid_rate_limit_exempt_network_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, rate_limit_exempt_networks=["not-a-network"])
```

- [ ] **Step 2: Write the failing rate-limit exemption tests**

Add to `backend/tests/test_middleware.py`:

```python
async def test_rate_limit_skips_exempt_ip() -> None:
    app = create_app(
        Settings(
            _env_file=None,
            rate_limit_requests=1,
            rate_limit_window_seconds=60,
            rate_limit_exempt_networks=["192.0.2.10"],
            log_json=False,
        )
    )

    async def handler() -> dict[str, str]:
        return {"status": "ok"}

    app.add_api_route("/_test/exempt", handler, methods=["GET"])
    transport = ASGITransport(app=app, client=("192.0.2.10", 1000))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        first = await client.get("/_test/exempt")
        second = await client.get("/_test/exempt")

    assert first.status_code == 200
    assert second.status_code == 200


async def test_rate_limit_skips_exempt_cidr_but_limits_other_ips() -> None:
    app = create_app(
        Settings(
            _env_file=None,
            rate_limit_requests=1,
            rate_limit_window_seconds=60,
            rate_limit_exempt_networks=["192.0.2.0/24"],
            log_json=False,
        )
    )

    async def handler() -> dict[str, str]:
        return {"status": "ok"}

    app.add_api_route("/_test/exempt-cidr", handler, methods=["GET"])
    exempt_transport = ASGITransport(app=app, client=("192.0.2.55", 1000))
    limited_transport = ASGITransport(app=app, client=("198.51.100.7", 1000))
    async with (
        AsyncClient(transport=exempt_transport, base_url="http://test") as exempt,
        AsyncClient(transport=limited_transport, base_url="http://test") as limited,
    ):
        assert (await exempt.get("/_test/exempt-cidr")).status_code == 200
        assert (await exempt.get("/_test/exempt-cidr")).status_code == 200
        assert (await limited.get("/_test/exempt-cidr")).status_code == 200
        assert (await limited.get("/_test/exempt-cidr")).status_code == 429
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_config.py tests/test_middleware.py -q`

Expected: FAIL because the settings and `exempt_networks` argument do not exist.

- [ ] **Step 4: Implement the settings**

In `backend/src/backend/core/config.py`:

- Import `ipaddress`.
- Add fields after the auth block:

```python
    bot_hmac_secret: SecretStr | None = None
    bot_hmac_clock_skew_seconds: int = Field(default=60, ge=1, le=300)
```

- Add after `rate_limit_window_seconds`:

```python
    rate_limit_exempt_networks: list[str] = []
```

- Add a `@field_validator("rate_limit_exempt_networks")` that validates every entry with `ipaddress.ip_network(value, strict=False)` and returns a list of normalized `str(network)` values; invalid values raise `ValueError`.
- Extend `validate_production_flags`:
  - if `bot_hmac_secret` is set, require `len(secret.strip()) >= 32` and reject `"change-me"` in the lowercase value;
  - reject a bot secret equal to the JWT secret or Telegram bot token when those are configured.

- [ ] **Step 5: Implement the middleware exemption**

In `backend/src/backend/core/middleware.py`:

- Import `ipaddress` and `Sequence` from `collections.abc`.
- Extend `RateLimitMiddleware.__init__(..., exempt_networks: Sequence[str] = ())`; parse each entry into `self._exempt_networks` with `ipaddress.ip_network(value, strict=False)`.
- Add `_is_exempt(self, client_ip: str | None) -> bool`: return `False` for `None` or invalid IP; parse with `ipaddress.ip_address`; return `True` when a network has the same version and contains the address.
- In `__call__`, after resolving `client`, forward immediately without incrementing when `_is_exempt(client[0])` is true.
- Keep the existing per-IP behavior for all non-exempt addresses.

In `backend/src/backend/main.py`, add `exempt_networks=settings.rate_limit_exempt_networks` to the `RateLimitMiddleware` constructor.

- [ ] **Step 6: Update config examples**

Add to `backend/.env.example` next to the rate-limit setting block:

```text
# Bot service auth. Leave BOT_HMAC_SECRET empty to disable bot requests.
BOT_HMAC_SECRET=
BOT_HMAC_CLOCK_SKEW_SECONDS=60
# JSON list of IP/CIDR addresses exempt from the global rate limit.
RATE_LIMIT_EXEMPT_NETWORKS=[]
```

Add the same variables to the shared `x-app-environment` anchor in `backend/compose.yml`:

```yaml
  BOT_HMAC_SECRET: ${BOT_HMAC_SECRET:-}
  BOT_HMAC_CLOCK_SKEW_SECONDS: ${BOT_HMAC_CLOCK_SKEW_SECONDS:-60}
  RATE_LIMIT_EXEMPT_NETWORKS: ${RATE_LIMIT_EXEMPT_NETWORKS:-[]}
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_config.py tests/test_middleware.py -q`

Expected: PASS.

- [ ] **Step 8: Checkpoint**

Run: `poetry run ruff check src/backend/core tests/test_config.py tests/test_middleware.py`

Expected: no findings. Do not commit.

---

### Task 2: Principal DTOs and user lookup by `telegram_id`

**Files:**
- Modify: `backend/src/backend/domain/auth/models.py`
- Modify: `backend/src/backend/application/auth/service.py`
- Test: `backend/tests/test_auth_service.py`

**Interfaces:**
- Produces: `RequestPrincipal(user_id: int, telegram_id: int, auth_method: Literal["jwt", "bot_hmac"])`.
- Produces: `BotPrincipal(telegram_id: int, nonce: str, timestamp: int)`.
- Produces: `AuthService.get_user_by_telegram_id(telegram_id: int) -> User | None`.

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/test_auth_service.py`:

```python
async def test_get_user_by_telegram_id_returns_existing_user() -> None:
    user = User(id=7)
    profile = TelegramProfile(
        id=8,
        user_id=7,
        telegram_id=123,
        first_name="Ivan",
        is_premium=False,
    )
    identity = TelegramIdentity(user=user, profile=profile)
    repository = FakeAuthRepository(identity=identity)
    service = make_service(repository)

    result = await service.get_user_by_telegram_id(123)

    assert result is user
    assert repository.call_names == ["get_identity_by_telegram_id"]


async def test_get_user_by_telegram_id_returns_none_for_unknown() -> None:
    repository = FakeAuthRepository()
    service = make_service(repository)

    result = await service.get_user_by_telegram_id(999)

    assert result is None
    assert repository.call_names == ["get_identity_by_telegram_id"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_auth_service.py -q -k telegram_id`

Expected: FAIL because `get_user_by_telegram_id` does not exist.

- [ ] **Step 3: Add the DTOs**

In `backend/src/backend/domain/auth/models.py`, add `Literal` to the imports and append:

```python
@dataclass(frozen=True)
class RequestPrincipal:
    """Authenticated request identity resolved from a JWT or signed bot request."""

    user_id: int
    telegram_id: int
    auth_method: Literal["jwt", "bot_hmac"]


@dataclass(frozen=True)
class BotPrincipal:
    """Verified bot signature data before the user lookup."""

    telegram_id: int
    nonce: str
    timestamp: int
```

- [ ] **Step 4: Add the AuthService lookup**

In `backend/src/backend/application/auth/service.py`, add after `get_user`:

```python
    async def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        """
        Load the user linked to a Telegram identity.

        Purpose:
            Resolve the principal for an HMAC-authenticated bot request without
            creating a new user or changing the profile.

        Args:
            telegram_id: Telegram user identifier from the signed bot header.

        Returns:
            User | None: The user with its Telegram profile loaded, or ``None``
                when the identity has never logged in.

        Notes:
            - Performs no writes and does not commit.
            - Raw init data and tokens are not involved.
        """
        identity = await self._repository.get_identity_by_telegram_id(telegram_id)
        return identity.user if identity is not None else None
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_auth_service.py -q -k telegram_id`

Expected: PASS.

- [ ] **Step 6: Checkpoint**

Run: `poetry run mypy src/backend/domain/auth/models.py src/backend/application/auth/service.py`

Expected: no errors. Do not commit.

---

### Task 3: Backend HMAC verifier and Redis nonce store

**Files:**
- Create: `backend/src/backend/application/ports/bot_auth.py`
- Modify: `backend/src/backend/application/auth/errors.py`
- Create: `backend/src/backend/infrastructure/auth/bot_hmac.py`
- Create: `backend/src/backend/infrastructure/auth/nonce_store.py`
- Test: `backend/tests/test_bot_hmac.py`
- Test: `backend/tests/test_port_contracts.py`

**Interfaces:**
- Produces: `BotRequestVerifier.verify(*, method: str, raw_path: str, raw_query: str, telegram_id: int, timestamp: int, nonce: str, body_sha256: str, signature_header: str) -> BotPrincipal`.
- Produces: `NonceStore.consume(*, telegram_id: int, nonce: str, ttl_seconds: int) -> bool`.
- Produces: `build_canonical_string(*, method, raw_path, raw_query, telegram_id, timestamp, nonce, body_sha256) -> str`.
- Produces: `build_signature(secret: str, canonical: str) -> str`.
- Produces: `HmacBotRequestVerifier(secret: str, max_clock_skew_seconds: int, nonce_store: NonceStore, clock: Callable[[], datetime] | None = None)`.
- Produces: `RedisNonceStore(client: redis.asyncio.Redis)`.
- Produces: `BotAuthenticationError(UnauthorizedError)` with `WWW-Authenticate: HMAC`.

- [ ] **Step 1: Write the failing known-vector test**

Create `backend/tests/test_bot_hmac.py` with the exact spec vector:

```python
SECRET = "test-bot-secret-0123456789abcdef0123456789abcdef"
CANONICAL = "\n".join(
    [
        "v1",
        "POST",
        "/api/v1/tasks",
        "limit=50&date=2026-11-15",
        "123456789",
        "1794744000",
        "abcdef0123456789abcdef0123456789",
        "6330399f2342cfc9311b85fb26dcac5b706b3080b49e3aadedde2f3a864efdc9",
    ]
)
SIGNATURE = "af5f95ab6be38aae60d5c0b2821c96130c65bfa38f1b2e13cd9924950aa7cfe8"


def test_known_vector_canonical_string_and_signature() -> None:
    canonical = build_canonical_string(
        method="POST",
        raw_path="/api/v1/tasks",
        raw_query="limit=50&date=2026-11-15",
        telegram_id=123456789,
        timestamp=1794744000,
        nonce="abcdef0123456789abcdef0123456789",
        body_sha256="6330399f2342cfc9311b85fb26dcac5b706b3080b49e3aadedde2f3a864efdc9",
    )

    assert canonical == CANONICAL
    assert build_signature(SECRET, canonical) == SIGNATURE
```

- [ ] **Step 2: Write the failing verifier and nonce-store tests**

Add tests that use a fake nonce store and a fixed clock:

```python
class FakeNonceStore:
    def __init__(self, fresh: bool = True) -> None:
        self.fresh = fresh
        self.calls: list[tuple[int, str, int]] = []

    async def consume(self, *, telegram_id: int, nonce: str, ttl_seconds: int) -> bool:
        self.calls.append((telegram_id, nonce, ttl_seconds))
        return self.fresh


def make_verifier(store: FakeNonceStore | None = None) -> HmacBotRequestVerifier:
    return HmacBotRequestVerifier(
        secret=SECRET,
        max_clock_skew_seconds=60,
        nonce_store=store or FakeNonceStore(),
        clock=lambda: datetime.fromtimestamp(1794744000, tz=UTC),
    )
```

Required cases:

```python
async def test_verifier_accepts_valid_signature() -> None: ...
async def test_verifier_rejects_bad_signature() -> None: ...
async def test_verifier_rejects_stale_and_future_timestamps() -> None: ...
async def test_verifier_rejects_replayed_nonce() -> None: ...
async def test_verifier_rejects_malformed_headers() -> None: ...
async def test_verifier_maps_redis_error_to_service_unavailable() -> None: ...
async def test_verifier_logs_closed_rejection_reason() -> None: ...
```

Assertions:
- valid returns `BotPrincipal(telegram_id=123456789, nonce="...", timestamp=1794744000)`;
- invalid signature and replay raise `BotAuthenticationError`;
- an invalid signature leaves `FakeNonceStore.calls` empty (nonce is consumed only after signature success);
- stale/future raise `BotAuthenticationError`;
- a replay consumes the nonce after signature verification only;
- a `RedisError` from the store raises `ServiceUnavailableError`;
- rejection logs use the `auth.bot_request.rejected` event with a closed `reason` and never include the signature.

For `RedisNonceStore`:

```python
class FakeRedis:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    async def set(self, key: str, value: str, **kwargs: object) -> bool | None:
        self.calls.append((key, value, kwargs))
        return True


async def test_redis_nonce_store_uses_set_nx_ex() -> None:
    client = FakeRedis()
    store = RedisNonceStore(cast(redis.asyncio.Redis, client))

    assert await store.consume(telegram_id=123, nonce="abc", ttl_seconds=121) is True
    assert client.calls == [
        ("milly:bot:nonce:123:abc", "1", {"nx": True, "ex": 121})
    ]
```

Add a case where `set` raises `redis.exceptions.RedisError` and the store raises `ServiceUnavailableError`.

- [ ] **Step 3: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_bot_hmac.py -q`

Expected: FAIL because the modules and classes do not exist.

- [ ] **Step 4: Implement the port and error**

Create `backend/src/backend/application/ports/bot_auth.py` with the two `Protocol`s from the spec. Every method has an English docstring describing its contract.

Add to `backend/src/backend/application/auth/errors.py`:

```python
class BotAuthenticationError(UnauthorizedError):
    """Raised when a signed bot request cannot be authenticated."""

    _default_headers = {"WWW-Authenticate": "HMAC"}
```

- [ ] **Step 5: Implement canonicalization and verification**

Create `backend/src/backend/infrastructure/auth/bot_hmac.py`:

- `_VERSION = "v1"`, `_SIGNATURE_PATTERN = re.compile(r"v1=([0-9a-f]{64})")`, `_NONCE_PATTERN = re.compile(r"[A-Za-z0-9_-]{16,64}")`.
- `build_canonical_string(...)` joins the eight fields with `"\n"`.
- `build_signature(secret, canonical)` returns lowercase hex HMAC-SHA256.
- `HmacBotRequestVerifier`:
  - parse the signature header with `_SIGNATURE_PATTERN`; malformed -> `BotAuthenticationError`;
  - validate nonce with `_NONCE_PATTERN`; malformed -> `BotAuthenticationError`;
  - compare `abs(now_ts - timestamp) > max_clock_skew_seconds`; outside window -> `BotAuthenticationError`;
  - compare expected/actual with `hmac.compare_digest`;
  - after signature success, call `nonce_store.consume(telegram_id=..., nonce=..., ttl_seconds=2 * max_clock_skew_seconds + 1)`; `False` -> replay `BotAuthenticationError`;
  - catch `redis.exceptions.RedisError` and raise `ServiceUnavailableError("Authentication replay store is unavailable")`;
  - return `BotPrincipal(...)`.
- Use the injected clock; default `lambda: datetime.now(UTC)`.
- Use a module-level `structlog` logger and emit `auth.bot_request.rejected` with a closed `reason` (`malformed_headers`, `stale_timestamp`, `invalid_signature`, `replay`, `nonce_store_unavailable`) plus `telegram_id` when available. Never include the signature, body, or secret.

Create `backend/src/backend/infrastructure/auth/nonce_store.py`:

- `RedisNonceStore(client)` stores the client.
- `consume(...)` builds `f"milly:bot:nonce:{telegram_id}:{nonce}"`, calls `await client.set(key, "1", nx=True, ex=ttl_seconds)`, returns `result is not None`.
- Wrap `RedisError` in `ServiceUnavailableError`; log the failure without the Redis URL or secret.

- [ ] **Step 6: Update port contract tests**

In `backend/tests/test_port_contracts.py`, import `bot_auth` and assert:

```python
assert _methods(bot_auth_ports.BotRequestVerifier) == {"verify"}
assert _methods(bot_auth_ports.NonceStore) == {"consume"}
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_bot_hmac.py tests/test_port_contracts.py -q`

Expected: PASS.

- [ ] **Step 8: Checkpoint**

Run: `poetry run ruff check src/backend/application/ports/bot_auth.py src/backend/application/auth/errors.py src/backend/infrastructure/auth/bot_hmac.py src/backend/infrastructure/auth/nonce_store.py tests/test_bot_hmac.py`

Expected: no findings. Do not commit.

---

### Task 4: Wire `get_current_access`, composition, and app lifecycle

**Files:**
- Modify: `backend/src/backend/api/deps.py`
- Modify: `backend/src/backend/composition/auth.py`
- Modify: `backend/src/backend/main.py`
- Modify: `backend/pyproject.toml`
- Test: `backend/tests/test_bot_auth_dependency.py`
- Modify: `backend/tests/test_composition.py`
- Modify: `backend/tests/test_lifespan_logging.py`

**Interfaces:**
- Produces: `get_current_access(request, credentials, service: AuthServiceDep) -> RequestPrincipal`.
- Produces: `CurrentAccessDep` bound to `RequestPrincipal`.
- Produces: `build_bot_request_verifier(settings: Settings) -> tuple[redis.asyncio.Redis | None, BotRequestVerifier | None]`.
- Produces: `app.state.bot_request_verifier`, `app.state.bot_redis`.

- [ ] **Step 1: Write the failing dependency tests**

Create `backend/tests/test_bot_auth_dependency.py`. Use a fake verifier and a fake auth service:

```python
class FakeBotVerifier:
    def __init__(self, principal: BotPrincipal) -> None:
        self.principal = principal
        self.calls: list[dict[str, object]] = []

    async def verify(self, **kwargs: object) -> BotPrincipal:
        self.calls.append(kwargs)
        return self.principal


class FakeAuthService:
    def __init__(self, user: User | None) -> None:
        self.user = user
        self.telegram_ids: list[int] = []
        self.user_ids: list[int] = []

    async def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        self.telegram_ids.append(telegram_id)
        return self.user

    async def get_user(self, user_id: int) -> User | None:
        self.user_ids.append(user_id)
        return self.user
```

Build an app with `Settings(_env_file=None, log_json=False, rate_limit_enabled=False, auth_jwt_secret="a" * 32)`, set `app.state.bot_request_verifier` to the fake, override `get_auth_service`, and add:

```python
async def principal_route(principal: CurrentAccessDep) -> dict[str, object]:
    return {"user_id": principal.user_id, "auth_method": principal.auth_method}


async def echo_route(
    principal: CurrentAccessDep,
    payload: dict[str, str],
) -> dict[str, object]:
    return {"user_id": principal.user_id, "title": payload["title"]}
```

Required cases:

```python
async def test_bot_headers_resolve_principal() -> None: ...
async def test_bot_headers_reach_existing_auth_me_route() -> None: ...
async def test_bot_headers_unknown_telegram_id_is_401() -> None: ...
async def test_bearer_jwt_still_resolves_principal() -> None: ...
async def test_bearer_and_bot_headers_together_are_401() -> None: ...
async def test_incomplete_bot_headers_are_401() -> None: ...
async def test_missing_credentials_are_401() -> None: ...
async def test_missing_bot_verifier_is_503() -> None: ...
async def test_bot_post_body_is_hashed_before_verification() -> None: ...
```

Assertions:
- bot headers -> 200 with `{"user_id": 7, "auth_method": "bot_hmac"}`; fake verifier received `method="GET"`, raw path/query, `telegram_id=123456789`, and a 64-char `body_sha256`;
- bot headers on `GET /api/v1/auth/me` -> 200 and the user payload comes from `FakeAuthService.get_user(7)`; the user fixture has a non-`None` `telegram_profile`;
- unknown user -> 401 with `code == "unauthorized"` and no user creation (the fake repository has no create method);
- JWT token from `create_access_token(7, 11, 7007, settings=settings, now=...)` -> 200 with `auth_method == "jwt"`;
- both schemes -> 401;
- only one or two of the four bot headers -> 401 with `code == "unauthorized"`;
- no headers -> 401 with `WWW-Authenticate: Bearer`;
- `app.state.bot_request_verifier = None` + bot headers -> 503 `auth_not_configured`;
- POST echo with a known body and a real `HmacBotRequestVerifier` + `FakeNonceStore` -> 200 and the body reached the route unchanged.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `poetry run pytest tests/test_bot_auth_dependency.py -q`

Expected: FAIL because `get_current_access` has no bot branch and `RequestPrincipal` is not used.

- [ ] **Step 3: Implement `get_current_access`**

In `backend/src/backend/api/deps.py`:

- Import `hashlib`, `RequestPrincipal`, `BotAuthenticationError`, `AuthNotConfiguredError`.
- Change `CurrentAccessDep` to `Annotated[RequestPrincipal, Depends(get_current_access)]`.
- Implement header presence:

```python
_BOT_HEADERS = (
    "x-bot-telegram-id",
    "x-bot-timestamp",
    "x-bot-nonce",
    "x-bot-signature",
)
```

- In `get_current_access(request, credentials, service)`:
  1. `present = [request.headers.get(name) is not None for name in _BOT_HEADERS]`.
  2. If `credentials is not None and any(present)`: raise `UnauthorizedError("Ambiguous authentication")`.
  3. If `credentials is not None`: verify JWT through `request.app.state.token_verifier`; return `RequestPrincipal(user_id=claims.user_id, telegram_id=claims.telegram_id, auth_method="jwt")`.
  4. If not `any(present)`: raise `UnauthorizedError("Authentication required")` (Bearer challenge, unchanged).
  5. If `any(present) and not all(present)`: raise `BotAuthenticationError("Authentication required")`.
  6. Parse `telegram_id` and `timestamp`: require digit-only strings, `telegram_id > 0` and `<= 2**63 - 1`, timestamp length 1–12; invalid -> `BotAuthenticationError("Authentication required")`.
  7. `verifier = request.app.state.bot_request_verifier`; if `None` -> `AuthNotConfiguredError()`.
  8. `body = await request.body()`; `body_sha256 = hashlib.sha256(body).hexdigest()`.
  9. `raw_path = request.scope.get("raw_path", request.url.path.encode()).decode("latin-1")`; `raw_query = request.scope.get("query_string", b"").decode("latin-1")`.
  10. `principal = await verifier.verify(method=request.method, raw_path=..., raw_query=..., telegram_id=..., timestamp=..., nonce=..., body_sha256=..., signature_header=...)`.
  11. `user = await service.get_user_by_telegram_id(principal.telegram_id)`; `None` -> log `auth.bot_request.rejected` with `reason="unknown_telegram_id"` and `telegram_id`, then raise `BotAuthenticationError("Authentication required")`.
  12. Bind `auth_method="bot_hmac"`, `telegram_id`, and `user_id` to structlog contextvars, then return `RequestPrincipal(user_id=user.id, telegram_id=principal.telegram_id, auth_method="bot_hmac")`.
- Move each branch into `_principal_from_bearer` and `_principal_from_bot` helpers; they remain plain async functions, not FastAPI dependencies.
- Log incomplete bot headers as `auth.bot_request.rejected` with `reason="malformed_headers"`; log ambiguous auth with `reason="ambiguous_credentials"`.
- Update `get_current_user` to use `principal.user_id`.
- Keep the `WWW-Authenticate: Bearer` default for JWT failures; `BotAuthenticationError` overrides it to `HMAC`.

- [ ] **Step 4: Implement composition and lifecycle**

In `backend/src/backend/composition/auth.py`:

```python
def build_bot_request_verifier(
    settings: Settings,
) -> tuple[redis.asyncio.Redis | None, BotRequestVerifier | None]:
    ...
```

- Return `(None, None)` when `settings.bot_hmac_secret is None`.
- Otherwise unwrap the secret, create `redis.asyncio.Redis.from_url(settings.redis_url, decode_responses=True)`, build `RedisNonceStore`, then `HmacBotRequestVerifier` with `max_clock_skew_seconds=settings.bot_hmac_clock_skew_seconds`.
- Add `redis` to `[project].dependencies` in `backend/pyproject.toml` with the locked major range; run `poetry lock` so `poetry.lock` includes the direct dependency.

In `backend/src/backend/main.py`:

- After `app.state.token_verifier = build_token_verifier(settings)`, set:

```python
app.state.bot_redis, app.state.bot_request_verifier = build_bot_request_verifier(settings)
```

- In `lifespan`'s `finally` block, after broker shutdown, close the Redis client if present:

```python
bot_redis = getattr(app.state, "bot_redis", None)
if bot_redis is not None:
    await bot_redis.aclose()
```

- Keep database disposal and Redis close ordered so both run even if broker shutdown raises.

- [ ] **Step 5: Update composition and lifespan tests**

In `backend/tests/test_composition.py`:

- Add `self.bot_request_verifier = None` to `FakeState`.
- Add `self.headers: dict[str, str] = {}` to `FakeApp`, because `get_current_access` checks bot headers even on the JWT path.
- Update `test_current_access_uses_the_app_state_token_verifier` to pass a real auth service: `service = build_auth_service(make_session(), settings)` and call `get_current_access(request, credentials, service)`; assert `principal.user_id == 7`, `principal.auth_method == "jwt"`.
- Add `test_build_bot_request_verifier_returns_none_without_secret` and `test_build_bot_request_verifier_builds_hmac_adapter` (assert types; `await redis_client.aclose()` in the test).

In `backend/tests/test_lifespan_logging.py`, add a test with `state=SimpleNamespace(settings=..., db=..., bot_redis=SimpleNamespace(aclose=AsyncMock()))` and assert `aclose` was awaited. Keep the existing test passing by using `getattr(app.state, "bot_redis", None)`.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `poetry run pytest tests/test_bot_auth_dependency.py tests/test_composition.py tests/test_lifespan_logging.py tests/test_route_auth_matrix.py -q`

Expected: PASS. The route matrix must still see 401 without credentials and no new routes.

- [ ] **Step 7: Checkpoint**

Run: `poetry run mypy src/backend/api/deps.py src/backend/composition/auth.py src/backend/main.py`

Expected: no errors. Do not commit.

---

### Task 5: Backend documentation and regression verification

**Files:**
- Modify: `backend/README.md`
- Existing tests: `backend/tests/test_route_auth_matrix.py`, `backend/tests/test_openapi_contract.py`, `backend/tests/test_auth_*`

**Interfaces:**
- Consumes: everything produced by Tasks 1–4.
- Produces: user-facing documentation for the HMAC contract and deployment prerequisites.

- [ ] **Step 1: Add the README section**

Add a section after the existing Telegram auth flow:

```markdown
## Аутентификация запросов бота

Бот использует те же защищённые пути, что и frontend, но вместо Bearer JWT
отправляет HMAC-подпись:

| Заголовок | Значение |
| --- | --- |
| `X-Bot-Telegram-Id` | Telegram ID пользователя |
| `X-Bot-Timestamp` | Unix seconds |
| `X-Bot-Nonce` | Одноразовый `[A-Za-z0-9_-]{16,64}` |
| `X-Bot-Signature` | `v1=<HMAC-SHA256 hex>` |

Каноническая строка: `v1\nMETHOD\nRAW_PATH\nRAW_QUERY\nTELEGRAM_ID\nTIMESTAMP\nNONCE\nSHA256(body)`.
Подпись — HMAC-SHA256 от этой строки. Timestamp проверяется с окном
`BOT_HMAC_CLOCK_SKEW_SECONDS`, nonce хранится в Redis.

`BOT_HMAC_SECRET` должен совпадать с `BACKEND_HMAC_SECRET` в боте. Пустой
секрет выключает bot-auth. Секрет не должен совпадать с `AUTH_JWT_SECRET`
или `TELEGRAM_BOT_TOKEN`.

IP бота исключается из общего rate limit через
`RATE_LIMIT_EXEMPT_NETWORKS` (JSON-список IP/CIDR). Код не доверяет
`X-Forwarded-For`: API должен видеть реальный source IP. Если перед API
стоит reverse proxy, нужен отдельный trusted-proxy механизм либо в
исключения попадает IP прокси. HMAC не заменяет TLS.
```

- [ ] **Step 2: Run the backend regression suite**

Run: `poetry run pytest -q`

Expected: PASS, including the route auth matrix and OpenAPI contract tests.

- [ ] **Step 3: Run lint, format, and type checks**

Run:

```bash
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
```

Expected: all pass.

- [ ] **Step 4: Update the knowledge graph**

Run: `graphify update .`

Expected: graph update completes without API cost.

- [ ] **Step 5: Checkpoint**

Confirm no new routes appear in OpenAPI and no JWT behavior changed. Do not commit.

---

### Task 6: Bot settings and signing helpers

**Files:**
- Modify: `bot/src/core/config.py`
- Create: `bot/src/services/signing.py`
- Modify: `bot/tests/conftest.py`
- Modify: `bot/tests/test_config.py`
- Create: `bot/tests/test_signing.py`
- Modify: `bot/.env.example`
- Modify: `bot/AGENTS.md`

**Interfaces:**
- Produces: `Settings.backend_api_base_url: str | None`, `Settings.backend_hmac_secret: SecretStr | None`, `Settings.backend_request_timeout_seconds: float`.
- Produces: `SIGNATURE_VERSION = "v1"`, `build_canonical_string(...) -> str`, `build_signature(secret: str, canonical: str) -> str`, `build_signed_headers(secret, *, method, url, telegram_id, body, timestamp, nonce) -> dict[str, str]`.

- [ ] **Step 1: Write the failing settings tests**

Add to `bot/tests/test_config.py`:

```python
def test_backend_settings_are_optional_by_default() -> None:
    settings = make_settings()

    assert settings.backend_api_base_url is None
    assert settings.backend_hmac_secret is None
    assert settings.backend_request_timeout_seconds == 10.0


def test_backend_url_and_secret_must_be_configured_together() -> None:
    with pytest.raises(ValidationError, match="BACKEND_"):
        make_settings(backend_api_base_url="http://backend:8000/api/v1")


def test_backend_url_must_have_http_scheme() -> None:
    with pytest.raises(ValidationError, match="BACKEND_API_BASE_URL"):
        make_settings(
            backend_api_base_url="backend:8000/api/v1",
            backend_hmac_secret="b" * 32,
        )


def test_backend_secret_must_be_at_least_32_characters() -> None:
    with pytest.raises(ValidationError, match="BACKEND_HMAC_SECRET"):
        make_settings(
            backend_api_base_url="http://backend:8000/api/v1",
            backend_hmac_secret="short",
        )


def test_empty_backend_values_are_treated_as_unset() -> None:
    settings = make_settings(backend_api_base_url="", backend_hmac_secret="")

    assert settings.backend_api_base_url is None
    assert settings.backend_hmac_secret is None


def test_backend_timeout_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        make_settings(backend_request_timeout_seconds=0)
```

Also add the new environment names to `_ENV_VARS` in `bot/tests/conftest.py`.

- [ ] **Step 2: Write the failing signing tests**

Create `bot/tests/test_signing.py` with the same vector as backend:

```python
SECRET = "test-bot-secret-0123456789abcdef0123456789abcdef"
CANONICAL = "\n".join(
    [
        "v1",
        "POST",
        "/api/v1/tasks",
        "limit=50&date=2026-11-15",
        "123456789",
        "1794744000",
        "abcdef0123456789abcdef0123456789",
        "6330399f2342cfc9311b85fb26dcac5b706b3080b49e3aadedde2f3a864efdc9",
    ]
)
SIGNATURE = "af5f95ab6be38aae60d5c0b2821c96130c65bfa38f1b2e13cd9924950aa7cfe8"


def test_signing_known_vector() -> None:
    canonical = build_canonical_string(
        method="POST",
        raw_path="/api/v1/tasks",
        raw_query="limit=50&date=2026-11-15",
        telegram_id=123456789,
        timestamp=1794744000,
        nonce="abcdef0123456789abcdef0123456789",
        body_sha256="6330399f2342cfc9311b85fb26dcac5b706b3080b49e3aadedde2f3a864efdc9",
    )

    assert canonical == CANONICAL
    assert build_signature(SECRET, canonical) == SIGNATURE


def test_signed_headers_cover_empty_body() -> None:
    headers = build_signed_headers(
        SECRET,
        method="GET",
        url=URL("http://backend:8000/api/v1/tasks"),
        telegram_id=123456789,
        body=b"",
        timestamp=1794744000,
        nonce="abcdef0123456789abcdef0123456789",
    )

    assert headers["X-Bot-Signature"].startswith("v1=")
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_config.py tests/test_signing.py -q`

Expected: FAIL because settings and signing helpers do not exist.

- [ ] **Step 4: Implement the bot settings**

In `bot/src/core/config.py`:

- Add `env_ignore_empty=True` to `SettingsConfigDict`, matching the backend, so empty `BACKEND_*=` values are treated as unset.
- Add fields:

```python
    backend_api_base_url: str | None = None
    backend_hmac_secret: SecretStr | None = None
    backend_request_timeout_seconds: float = 10.0
```

- Normalize `backend_api_base_url` (strip, remove trailing `/`, empty -> `None`).
- Normalize `backend_hmac_secret` in a `mode="before"` validator: trim strings/`SecretStr`, and convert an empty value to `None`.
- Validate URL starts with `http://` or `https://`.
- Validate secret length when set.
- Validate `backend_request_timeout_seconds > 0`.
- Add a `@model_validator(mode="after")` rule: both `backend_api_base_url` and `backend_hmac_secret` are set or both are `None`; otherwise raise `ValueError("BACKEND_API_BASE_URL and BACKEND_HMAC_SECRET must be configured together")`.
- Validate `backend_request_timeout_seconds > 0`.
- Add `.env.example` entries and update the `bot/AGENTS.md` config table:

```text
# Backend API integration. Configure both or neither.
# BACKEND_API_BASE_URL=http://127.0.0.1:8000/api/v1
# BACKEND_HMAC_SECRET=replace-with-the-same-BOT_HMAC_SECRET
BACKEND_REQUEST_TIMEOUT_SECONDS=10
```

In `bot/AGENTS.md`, note that `BACKEND_API_BASE_URL` must be reachable from the bot container and that the current bot/backend compose files do not share a network; deployment must provide a reachable URL and a matching `RATE_LIMIT_EXEMPT_NETWORKS` entry.

- [ ] **Step 5: Implement signing**

Create `bot/src/services/signing.py` with the same canonicalization as backend:

```python
SIGNATURE_VERSION = "v1"


def build_canonical_string(
    *,
    method: str,
    raw_path: str,
    raw_query: str,
    telegram_id: int,
    timestamp: int,
    nonce: str,
    body_sha256: str,
) -> str:
    ...
```

- `build_signature(secret, canonical)` returns lowercase hex HMAC-SHA256.
- `build_signed_headers(secret, *, method, url, telegram_id, body, timestamp, nonce)` uses `url.raw_path`, `url.raw_query_string`, and `hashlib.sha256(body).hexdigest()` and returns the four headers with `X-Bot-Signature: v1=<hex>`.
- Add docstrings.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_config.py tests/test_signing.py -q`

Expected: PASS.

- [ ] **Step 7: Checkpoint**

Run: `.venv/bin/python -m pytest -q`

Expected: existing bot tests plus the new ones pass. Do not commit.

---

### Task 7: Bot backend client, middleware, and lifecycle

**Files:**
- Create: `bot/src/services/backend_client.py`
- Create: `bot/src/middlewares/services.py`
- Modify: `bot/src/core/dispatcher.py`
- Modify: `bot/src/core/lifetime.py`
- Create: `bot/tests/test_backend_client.py`
- Create: `bot/tests/test_services_middleware.py`
- Modify: `bot/tests/test_lifetime.py`

**Interfaces:**
- Produces: `BackendApiError(status: int, code: str, message: str, description: str, request_id: str)`.
- Produces: `BackendClient(base_url: str, secret: str, timeout_seconds: float = 10.0, session: aiohttp.ClientSession | None = None, now: Callable[[], int] | None = None, nonce_factory: Callable[[], str] | None = None)` with `request(method, path, *, telegram_id, json_body=None, params=None) -> Any | None`, `whoami(telegram_id) -> Any`, `close() -> None`.
- Produces: `ServicesMiddleware(backend_client)` that sets `data["backend_client"]`.
- Produces: `register_lifetime(dispatcher, settings, backend_client=None)` and shutdown close.

- [ ] **Step 1: Write the failing client tests**

Create `bot/tests/test_backend_client.py` with a fake session:

```python
class FakeResponse:
    def __init__(self, status: int, payload: object | None = None) -> None:
        self.status = status
        self.payload = payload
        self.headers: dict[str, str] = {"X-Request-ID": "req-1"}

    async def json(self) -> object:
        return self.payload

    async def text(self) -> str:
        return "" if self.payload is None else json.dumps(self.payload)


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, object, dict[str, object]]] = []

    async def request(self, method: str, url: object, **kwargs: object) -> FakeResponse:
        self.calls.append((method, url, kwargs))
        return self.response

    async def close(self) -> None:
        pass
```

Required cases:

```python
async def test_client_signs_repeated_query_keys_and_verifies() -> None:
    ...
    client = BackendClient(
        "http://backend:8000/api/v1",
        SECRET,
        session=fake_session,
        now=lambda: 1794744000,
        nonce_factory=lambda: "abcdef0123456789abcdef0123456789",
    )
    await client.request(
        "GET",
        "/tasks",
        telegram_id=123456789,
        params={"project_ids": [1, 2], "priorities": ["high", "low"]},
    )
    method, url, kwargs = fake_session.calls[0]
    headers = kwargs["headers"]
    canonical = build_canonical_string(
        method=method,
        raw_path=url.raw_path,
        raw_query=url.raw_query_string,
        telegram_id=123456789,
        timestamp=1794744000,
        nonce="abcdef0123456789abcdef0123456789",
        body_sha256=hashlib.sha256(b"").hexdigest(),
    )
    assert headers["X-Bot-Signature"] == f"v1={build_signature(SECRET, canonical)}"
    assert "project_ids=1&project_ids=2" in url.raw_query_string
    assert "priorities=high&priorities=low" in url.raw_query_string


async def test_client_signs_exact_utf8_json_bytes() -> None:
    ...
    await client.request("POST", "/tasks", telegram_id=123, json_body={"title": "Позвонить маме"})
    _, _, kwargs = fake_session.calls[0]
    body = kwargs["data"]
    assert body == '{"title":"Позвонить маме"}'.encode("utf-8")
    assert kwargs["headers"]["X-Bot-Signature"] == ...


async def test_client_returns_none_for_204() -> None: ...


async def test_client_raises_backend_api_error_from_envelope() -> None: ...


async def test_client_does_not_retry_non_idempotent_requests() -> None: ...
```

- [ ] **Step 2: Write the failing middleware/lifecycle tests**

Create `bot/tests/test_services_middleware.py`:

```python
async def test_services_middleware_injects_backend_client() -> None:
    client = object()
    middleware = ServicesMiddleware(client)  # type: ignore[arg-type]

    async def handler(event: object, data: dict[str, object]) -> object:
        return data["backend_client"]

    assert await middleware(handler, object(), {}) is client
```

Extend `bot/tests/test_lifetime.py` with:

```python
from types import SimpleNamespace
from unittest.mock import AsyncMock


def test_shutdown_closes_backend_client(
    make_settings: Callable[..., Settings],
) -> None:
    bot = FakeBot()
    client = SimpleNamespace(close=AsyncMock())

    asyncio.run(on_shutdown(bot, make_settings(), backend_client=client))

    client.close.assert_awaited_once()
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_backend_client.py tests/test_services_middleware.py tests/test_lifetime.py -q`

Expected: FAIL because the modules do not exist.

- [ ] **Step 4: Implement `BackendClient`**

Create `bot/src/services/backend_client.py`:

- Constructor stores base URL without trailing `/`, secret, timeout, injected session, clock, and nonce factory.
- `request`:
  - require `path` to start with `/`; raise `ValueError` otherwise;
  - construct `full_url = URL(f"{self._base_url}{path}")`;
  - normalize params:
    - mapping values: if value is a non-str sequence, emit one pair per item; otherwise one pair;
    - sequence of pairs: convert values to `str`;
  - `url = full_url.with_query(pairs)` when params are present;
  - serialize JSON body once with `json.dumps(..., separators=(",", ":"), ensure_ascii=False).encode("utf-8")`; `None` -> `b""`;
  - build headers via `build_signed_headers`; when the body is non-empty, add `Content-Type: application/json`;
  - create the session lazily with `aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self._timeout_seconds))` when none was injected;
  - call `session.request(method, url, data=body or None, headers=headers)`;
  - for non-2xx, parse the error envelope when possible and raise `BackendApiError`; for 2xx, return `None` when status is 204 or the body is empty, otherwise parse JSON;
  - log method, path, status, request_id, and duration; never headers/body/secret.
- `whoami(telegram_id)` calls `GET /auth/me`.
- `close()` closes the session if it was created.

- [ ] **Step 5: Implement middleware and dispatcher/lifecycle wiring**

Create `bot/src/middlewares/services.py` with `ServicesMiddleware(BaseMiddleware)`.

In `bot/src/core/dispatcher.py`:

- If `settings.backend_api_base_url` and `settings.backend_hmac_secret` are set, create `BackendClient` and add `ServicesMiddleware(client)` to `dispatcher.update.outer_middleware`; otherwise do not install it.
- Pass the client to `register_lifetime(dispatcher, settings, backend_client=client)`.

In `bot/src/core/lifetime.py`:

- Extend `on_shutdown(bot, settings, backend_client=None)` to `await backend_client.close()` in a `finally` block.
- Extend `register_lifetime(..., backend_client=None)` to pass the client via `functools.partial`.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_backend_client.py tests/test_services_middleware.py tests/test_lifetime.py tests/test_dispatcher.py -q`

Expected: PASS.

- [ ] **Step 7: Checkpoint**

Run: `.venv/bin/python -m pytest -q`

Expected: all bot tests pass. Do not commit.

---

### Task 8: Cross-repo contract check and final verification

**Files:**
- No source changes expected.
- Verify: `backend/tests/test_bot_hmac.py` and `bot/tests/test_signing.py` contain the same `SIGNATURE` constant.

**Interfaces:**
- Consumes: all tasks.

- [ ] **Step 1: Verify the shared vector**

Run from the workspace root:

```bash
grep -n "af5f95ab6be38aae60d5c0b2821c96130c65bfa38f1b2e13cd9924950aa7cfe8" \
  backend/tests/test_bot_hmac.py bot/tests/test_signing.py
```

Expected: both files contain the exact hex.

- [ ] **Step 2: Run the backend full verification**

Run with `workdir: backend/`:

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
graphify update .
```

Expected: all pass.

- [ ] **Step 3: Run the bot full verification**

Run with `workdir: bot/`:

```bash
.venv/bin/python -m pytest
pre-commit run --files $(git ls-files --others --exclude-standard)
graphify update .
```

Expected: all pass. If pre-commit is unavailable, report it and run the equivalent ruff/isort checks manually.

- [ ] **Step 4: Manual smoke check (optional, environment-dependent)**

With backend and bot configured with the same secret and the bot's observed
`client_ip` added to `RATE_LIMIT_EXEMPT_NETWORKS`, call `GET /api/v1/auth/me`
through `BackendClient.whoami(telegram_id)` for a user who has already
logged in through the Mini App. Expected: 200 with the user profile. Then
tamper with one byte of the signature and expect 401. Do not run this
against production without an approved test user.

- [ ] **Step 5: Final checkpoint**

Report:
- changed files;
- test/lint/typecheck results;
- the exact rollout variables from the spec;
- confirmation that no JWT, new endpoint, or Docker topology change was added.
Do not commit unless the human partner explicitly asks.
