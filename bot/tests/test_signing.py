from yarl import URL

from src.services.signing import (
    build_canonical_string,
    build_signature,
    build_signed_headers,
)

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
