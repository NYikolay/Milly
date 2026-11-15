"""Tests for bot HMAC canonicalization, verification, and the Redis nonce store."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

import pytest
import redis.asyncio
import redis.exceptions

from backend.application.auth.errors import BotAuthenticationError
from backend.core.errors import ErrorCode, ServiceUnavailableError
from backend.domain.auth.models import BotPrincipal
from backend.infrastructure.auth import bot_hmac, nonce_store
from backend.infrastructure.auth.bot_hmac import (
    HmacBotRequestVerifier,
    build_canonical_string,
    build_signature,
)
from backend.infrastructure.auth.nonce_store import RedisNonceStore
from tests.logging_helpers import LogRecorder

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

TELEGRAM_ID = 123456789
TIMESTAMP = 1794744000
NONCE = "abcdef0123456789abcdef0123456789"
BODY_SHA256 = "6330399f2342cfc9311b85fb26dcac5b706b3080b49e3aadedde2f3a864efdc9"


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


def test_bot_authentication_error_uses_hmac_challenge() -> None:
    """Bot auth failures stay unauthorized and advertise the HMAC scheme."""
    error = BotAuthenticationError()

    assert error.code is ErrorCode.UNAUTHORIZED
    assert error.headers == {"WWW-Authenticate": "HMAC"}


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


class UnavailableNonceStore(FakeNonceStore):
    """Nonce store double that simulates an unreachable Redis server."""

    async def consume(self, *, telegram_id: int, nonce: str, ttl_seconds: int) -> bool:
        """Raise the Redis failure exercised by the verifier."""
        raise redis.exceptions.RedisError("connection refused")


def signature_for(
    *,
    method: str = "POST",
    raw_path: str = "/api/v1/tasks",
    raw_query: str = "limit=50&date=2026-11-15",
    telegram_id: int = TELEGRAM_ID,
    timestamp: int = TIMESTAMP,
    nonce: str = NONCE,
    body_sha256: str = BODY_SHA256,
) -> str:
    """Return a well-formed signature header for the given request fields."""
    canonical = build_canonical_string(
        method=method,
        raw_path=raw_path,
        raw_query=raw_query,
        telegram_id=telegram_id,
        timestamp=timestamp,
        nonce=nonce,
        body_sha256=body_sha256,
    )
    return f"v1={build_signature(SECRET, canonical)}"


async def verify_request(
    verifier: HmacBotRequestVerifier,
    *,
    signature: str,
    timestamp: int = TIMESTAMP,
    nonce: str = NONCE,
) -> BotPrincipal:
    """Run the verifier against the known-vector request fields."""
    return await verifier.verify(
        method="POST",
        raw_path="/api/v1/tasks",
        raw_query="limit=50&date=2026-11-15",
        telegram_id=TELEGRAM_ID,
        timestamp=timestamp,
        nonce=nonce,
        body_sha256=BODY_SHA256,
        signature_header=signature,
    )


async def test_verifier_accepts_valid_signature() -> None:
    """Accept a valid signature and consume the nonce with the double-skew TTL."""
    store = FakeNonceStore()
    verifier = make_verifier(store)

    principal = await verify_request(verifier, signature=signature_for())

    assert principal == BotPrincipal(
        telegram_id=TELEGRAM_ID,
        nonce=NONCE,
        timestamp=TIMESTAMP,
    )
    assert store.calls == [(TELEGRAM_ID, NONCE, 121)]


async def test_verifier_rejects_bad_signature() -> None:
    """Reject a well-formed signature that does not match the request."""
    store = FakeNonceStore()
    verifier = make_verifier(store)

    with pytest.raises(BotAuthenticationError):
        await verify_request(verifier, signature="v1=" + "0" * 64)

    assert store.calls == []


@pytest.mark.parametrize("offset", [-61, 61])
async def test_verifier_rejects_stale_and_future_timestamps(offset: int) -> None:
    """Reject timestamps outside the configured clock-skew window."""
    timestamp = TIMESTAMP + offset
    store = FakeNonceStore()
    verifier = make_verifier(store)

    with pytest.raises(BotAuthenticationError):
        await verify_request(
            verifier,
            signature=signature_for(timestamp=timestamp),
            timestamp=timestamp,
        )

    assert store.calls == []


@pytest.mark.parametrize("offset", [-60, 60])
async def test_verifier_accepts_timestamps_on_the_skew_boundary(offset: int) -> None:
    """Accept timestamps exactly at the edge of the clock-skew window."""
    timestamp = TIMESTAMP + offset
    store = FakeNonceStore()
    verifier = make_verifier(store)

    principal = await verify_request(
        verifier,
        signature=signature_for(timestamp=timestamp),
        timestamp=timestamp,
    )

    assert principal.timestamp == timestamp
    assert store.calls == [(TELEGRAM_ID, NONCE, 121)]


async def test_verifier_rejects_replayed_nonce() -> None:
    """Reject a nonce already present in the replay store."""
    store = FakeNonceStore(fresh=False)
    verifier = make_verifier(store)

    with pytest.raises(BotAuthenticationError):
        await verify_request(verifier, signature=signature_for())

    assert store.calls == [(TELEGRAM_ID, NONCE, 121)]


@pytest.mark.parametrize(
    ("signature", "nonce"),
    [
        ("deadbeef", NONCE),
        ("v1=" + "A" * 64, NONCE),
        ("v1=" + "0" * 63, NONCE),
        (f"v1={SIGNATURE}trailing", NONCE),
        (signature_for(nonce="short"), "short"),
        (signature_for(nonce="bad nonce value!"), "bad nonce value!"),
    ],
)
async def test_verifier_rejects_malformed_headers(signature: str, nonce: str) -> None:
    """Reject malformed signature or nonce headers before touching the store."""
    store = FakeNonceStore()
    verifier = make_verifier(store)

    with pytest.raises(BotAuthenticationError):
        await verify_request(verifier, signature=signature, nonce=nonce)

    assert store.calls == []


async def test_verifier_maps_redis_error_to_service_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Translate a Redis failure while consuming the nonce into a 503 error."""
    recorder = LogRecorder()
    monkeypatch.setattr(bot_hmac, "logger", recorder)
    verifier = make_verifier(UnavailableNonceStore())

    with pytest.raises(
        ServiceUnavailableError,
        match="Authentication replay store is unavailable",
    ):
        await verify_request(verifier, signature=signature_for())

    assert recorder.calls == [
        (
            "error",
            "auth.bot_request.rejected",
            {"reason": "nonce_store_unavailable", "telegram_id": TELEGRAM_ID},
        )
    ]


async def test_verifier_logs_closed_rejection_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log every rejection with a closed reason and no signature or secret."""
    recorder = LogRecorder()
    monkeypatch.setattr(bot_hmac, "logger", recorder)
    verifier = make_verifier()
    replay_verifier = make_verifier(FakeNonceStore(fresh=False))

    with pytest.raises(BotAuthenticationError):
        await verify_request(
            verifier,
            signature=signature_for(nonce="short"),
            nonce="short",
        )
    with pytest.raises(BotAuthenticationError):
        stale_timestamp = TIMESTAMP - 61
        await verify_request(
            verifier,
            signature=signature_for(timestamp=stale_timestamp),
            timestamp=stale_timestamp,
        )
    with pytest.raises(BotAuthenticationError):
        await verify_request(verifier, signature="v1=" + "0" * 64)
    with pytest.raises(BotAuthenticationError):
        await verify_request(replay_verifier, signature=signature_for())

    assert [fields["reason"] for _, _, fields in recorder.calls] == [
        "malformed_headers",
        "stale_timestamp",
        "invalid_signature",
        "replay",
    ]
    assert all(fields["telegram_id"] == TELEGRAM_ID for _, _, fields in recorder.calls)
    assert "0" * 64 not in repr(recorder.calls)
    assert SIGNATURE not in repr(recorder.calls)
    assert SECRET not in repr(recorder.calls)


class FakeRedis:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    async def set(self, key: str, value: str, **kwargs: object) -> bool | None:
        self.calls.append((key, value, kwargs))
        return True


class ReplayingRedis(FakeRedis):
    """Redis double that reports a key which already exists."""

    async def set(self, key: str, value: str, **kwargs: object) -> bool | None:
        """Record the call and report the NX condition as unmet."""
        self.calls.append((key, value, kwargs))
        return None


class FailingRedis:
    """Redis double that always raises a connection error."""

    async def set(self, key: str, value: str, **kwargs: object) -> bool | None:
        """Raise the Redis failure exercised by the nonce store."""
        raise redis.exceptions.RedisError("connection refused")


async def test_redis_nonce_store_uses_set_nx_ex() -> None:
    """Store the nonce with SET NX EX under the namespaced key."""
    client = FakeRedis()
    store = RedisNonceStore(cast(redis.asyncio.Redis, client))

    assert await store.consume(telegram_id=123, nonce="abc", ttl_seconds=121) is True
    assert client.calls == [("milly:bot:nonce:123:abc", "1", {"nx": True, "ex": 121})]


async def test_redis_nonce_store_reports_replay_when_key_exists() -> None:
    """Report a replay when SET NX does not create the key."""
    client = ReplayingRedis()
    store = RedisNonceStore(cast(redis.asyncio.Redis, client))

    assert await store.consume(telegram_id=123, nonce="abc", ttl_seconds=121) is False


async def test_redis_nonce_store_maps_redis_error_to_service_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Translate a Redis failure into a 503 error without leaking the URL."""
    recorder = LogRecorder()
    monkeypatch.setattr(nonce_store, "logger", recorder)
    store = RedisNonceStore(cast(redis.asyncio.Redis, FailingRedis()))

    with pytest.raises(
        ServiceUnavailableError,
        match="Authentication replay store is unavailable",
    ):
        await store.consume(telegram_id=123, nonce="abc", ttl_seconds=121)

    assert [event for _, event, _ in recorder.calls] == ["auth.bot_nonce_store.unavailable"]
    assert "redis://" not in repr(recorder.calls)


async def test_verifier_logs_nonce_store_outage_from_redis_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log a rejection when the wrapped Redis store reports an outage."""
    recorder = LogRecorder()
    monkeypatch.setattr(bot_hmac, "logger", recorder)
    monkeypatch.setattr(nonce_store, "logger", LogRecorder())
    store = RedisNonceStore(cast(redis.asyncio.Redis, FailingRedis()))
    verifier = HmacBotRequestVerifier(
        secret=SECRET,
        max_clock_skew_seconds=60,
        nonce_store=store,
        clock=lambda: datetime.fromtimestamp(1794744000, tz=UTC),
    )

    with pytest.raises(
        ServiceUnavailableError,
        match="Authentication replay store is unavailable",
    ):
        await verify_request(verifier, signature=signature_for())

    assert recorder.calls == [
        (
            "error",
            "auth.bot_request.rejected",
            {"reason": "nonce_store_unavailable", "telegram_id": TELEGRAM_ID},
        )
    ]
