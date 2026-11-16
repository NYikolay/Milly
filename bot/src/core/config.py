from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRET_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,256}")


class Environment(StrEnum):
    """Runtime mode of the bot: local long polling or production webhook."""

    LOCAL = "local"
    PRODUCTION = "production"


LogFormat = Literal["console", "json"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and the `.env` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    environment: Environment = Environment.LOCAL
    bot_token: SecretStr

    log_level: LogLevel = "INFO"
    log_format: LogFormat | None = None

    webhook_base_url: str | None = None
    webhook_path: str = "/webhook"
    webhook_secret: SecretStr | None = None
    webhook_host: str = "0.0.0.0"
    webhook_port: int = 8080
    drop_pending_updates: bool = False

    web_app_url: str

    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")

    backend_api_base_url: str | None = None
    backend_hmac_secret: SecretStr | None = None
    backend_request_timeout_seconds: float = 10.0

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """
        Normalize the log level to uppercase.

        Purpose:
            Allows log level values to be provided in any case before validation.

        Args:
            value: Raw field value to normalize.

        Returns:
            object: The uppercased string when `value` is a string, otherwise the
                value unchanged.
        """
        if isinstance(value, str):
            return value.upper()
        return value

    @field_validator("webhook_base_url", mode="before")
    @classmethod
    def normalize_base_url(cls, value: object) -> object:
        """
        Normalize the webhook base URL.

        Purpose:
            Trims surrounding whitespace, removes the trailing slash, and converts
            an empty string to `None`.

        Args:
            value: Raw field value to normalize.

        Returns:
            object: The normalized string, `None` for an empty string, or the value
                unchanged when it is not a string.
        """
        if isinstance(value, str):
            value = value.strip().rstrip("/")
            return value or None
        return value

    @field_validator("webhook_base_url")
    @classmethod
    def validate_webhook_base_url(cls, value: str | None) -> str | None:
        """
        Validate the webhook base URL scheme.

        Purpose:
            Ensures that the configured base URL uses HTTP or HTTPS.

        Args:
            value: Base URL to validate, or `None` when it is not configured.

        Returns:
            str | None: The validated URL or `None`.

        Raises:
            ValueError: If the URL does not start with `http://` or `https://`.
        """
        if value is not None and not value.startswith(("http://", "https://")):
            raise ValueError("WEBHOOK_BASE_URL must be a valid HTTP(S) URL")
        return value

    @field_validator("webhook_path", mode="before")
    @classmethod
    def validate_webhook_path(cls, value: object) -> object:
        """
        Validate the webhook path.

        Purpose:
            Trims surrounding whitespace and ensures that string paths are absolute.

        Args:
            value: Raw field value to validate.

        Returns:
            object: The trimmed string when `value` is a string, otherwise the value
                unchanged.

        Raises:
            ValueError: If a string path does not start with `/`.
        """
        if isinstance(value, str):
            value = value.strip()
            if not value.startswith("/"):
                raise ValueError("WEBHOOK_PATH must start with '/'")
        return value

    @field_validator("webhook_secret", mode="before")
    @classmethod
    def normalize_webhook_secret(cls, value: object) -> object:
        """
        Normalize the webhook secret.

        Purpose:
            Trims surrounding whitespace and converts an empty string to `None`.

        Args:
            value: Raw field value to normalize.

        Returns:
            object: The trimmed string, `None` for an empty string, or the value
                unchanged when it is not a string.
        """
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("webhook_secret")
    @classmethod
    def validate_webhook_secret(cls, value: SecretStr | None) -> SecretStr | None:
        """
        Validate the webhook secret format.

        Purpose:
            Ensures that a configured secret matches the allowed character set and
            length.

        Args:
            value: Secret to validate, or `None` when it is not configured.

        Returns:
            SecretStr | None: The validated secret or `None`.

        Raises:
            ValueError: If the secret is not 1-256 characters from `A-Z`, `a-z`,
                `0-9`, `_`, or `-`.
        """
        if value is None:
            return value
        secret = value.get_secret_value()
        if not _SECRET_PATTERN.fullmatch(secret):
            raise ValueError(
                "WEBHOOK_SECRET must contain 1-256 characters: "
                "A-Z, a-z, 0-9, '_' or '-'",
            )
        return value

    @field_validator("web_app_url", mode="before")
    @classmethod
    def normalize_web_app_url(cls, value: object) -> object:
        """
        Normalize the Mini App URL.

        Purpose:
            Trim surrounding whitespace and remove a trailing slash before
            validation and use in ``WebAppInfo``.

        Args:
            value: Raw field value to normalize.

        Returns:
            object: The normalized string when ``value`` is a string, otherwise
                the value unchanged.
        """
        if isinstance(value, str):
            return value.strip().rstrip("/")
        return value

    @field_validator("web_app_url")
    @classmethod
    def validate_web_app_url(cls, value: str) -> str:
        """
        Validate the Mini App URL scheme.

        Purpose:
            Ensure the inline Web App button receives a usable HTTP(S) URL.

        Args:
            value: Mini App URL to validate.

        Returns:
            str: The validated URL.

        Raises:
            ValueError: If the URL does not start with ``http://`` or
                ``https://``.
        """
        if not value.startswith(("http://", "https://")):
            raise ValueError("WEB_APP_URL must be a valid HTTP(S) URL")
        return value

    @field_validator("redis_url", mode="before")
    @classmethod
    def normalize_redis_url(cls, value: object) -> object:
        """
        Normalize the Redis URL.

        Purpose:
            Trims surrounding whitespace before validation.

        Args:
            value: Raw field value to normalize.

        Returns:
            object: The trimmed string when `value` is a string, otherwise the value
                unchanged.
        """
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: SecretStr) -> SecretStr:
        """
        Validate the Redis URL scheme.

        Purpose:
            Ensures that the Redis DSN uses a supported scheme.

        Args:
            value: Redis URL to validate.

        Returns:
            SecretStr: The validated Redis URL.

        Raises:
            ValueError: If the DSN does not start with `redis://` or `rediss://`.
        """
        dsn = value.get_secret_value()
        if not dsn.startswith(("redis://", "rediss://")):
            raise ValueError("REDIS_URL must start with 'redis://' or 'rediss://'")
        return value

    @model_validator(mode="after")
    def validate_backend_integration(self) -> Self:
        """
        Validate that the backend integration settings are configured together.

        Purpose:
            Prevents a partially configured backend client that would fail only
            on the first request.

        Returns:
            Self: The validated settings instance.

        Raises:
            ValueError: If only one of `BACKEND_API_BASE_URL` and
                `BACKEND_HMAC_SECRET` is configured.

        Notes:
            - Both fields being `None` disables the integration.
        """
        if (self.backend_api_base_url is None) != (self.backend_hmac_secret is None):
            raise ValueError(
                "BACKEND_API_BASE_URL and BACKEND_HMAC_SECRET must be configured together",
            )
        return self

    @field_validator("backend_api_base_url", mode="before")
    @classmethod
    def normalize_backend_api_base_url(cls, value: object) -> object:
        """
        Normalize the backend API base URL.

        Purpose:
            Trims surrounding whitespace, removes the trailing slash, and
            converts an empty string to `None`.

        Args:
            value: Raw field value to normalize.

        Returns:
            object: The normalized string, `None` for an empty string, or the
                value unchanged when it is not a string.
        """
        if isinstance(value, str):
            value = value.strip().rstrip("/")
            return value or None
        return value

    @field_validator("backend_api_base_url")
    @classmethod
    def validate_backend_api_base_url(cls, value: str | None) -> str | None:
        """
        Validate the backend API base URL scheme.

        Purpose:
            Ensures that the configured backend URL uses HTTP or HTTPS.

        Args:
            value: Backend URL to validate, or `None` when it is not configured.

        Returns:
            str | None: The validated URL or `None`.

        Raises:
            ValueError: If the URL does not start with `http://` or `https://`.
        """
        if value is not None and not value.startswith(("http://", "https://")):
            raise ValueError("BACKEND_API_BASE_URL must be a valid HTTP(S) URL")
        return value

    @field_validator("backend_hmac_secret", mode="before")
    @classmethod
    def normalize_backend_hmac_secret(cls, value: object) -> object:
        """
        Normalize the backend HMAC secret.

        Purpose:
            Trims surrounding whitespace and converts an empty string or
            `SecretStr` to `None` when no secret value remains.

        Args:
            value: Raw field value to normalize.

        Returns:
            object: The trimmed string, `None` for an empty secret, or the
                value unchanged when it is neither a string nor a `SecretStr`.
        """
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("backend_hmac_secret")
    @classmethod
    def validate_backend_hmac_secret(
        cls,
        value: SecretStr | None,
    ) -> SecretStr | None:
        """
        Validate the backend HMAC secret length.

        Purpose:
            Ensures that a configured shared secret is long enough for
            HMAC-SHA256 request signing.

        Args:
            value: Secret to validate, or `None` when it is not configured.

        Returns:
            SecretStr | None: The validated secret or `None`.

        Raises:
            ValueError: If the secret is shorter than 32 characters.
        """
        if value is None:
            return value
        if len(value.get_secret_value()) < 32:
            raise ValueError("BACKEND_HMAC_SECRET must be at least 32 characters")
        return value

    @field_validator("backend_request_timeout_seconds")
    @classmethod
    def validate_backend_request_timeout_seconds(cls, value: float) -> float:
        """
        Validate the backend request timeout.

        Purpose:
            Ensures that the configured HTTP timeout allows a request to
            complete.

        Args:
            value: Timeout in seconds to validate.

        Returns:
            float: The validated timeout.

        Raises:
            ValueError: If the timeout is not positive.
        """
        if value <= 0:
            raise ValueError("BACKEND_REQUEST_TIMEOUT_SECONDS must be greater than 0")
        return value

    @model_validator(mode="after")
    def validate_production_settings(self) -> Self:
        """
        Validate settings required in the production environment.

        Purpose:
            Ensures that webhook configuration is present when the bot runs in
            production.

        Returns:
            Self: The validated settings instance.

        Raises:
            ValueError: If `WEBHOOK_BASE_URL` or `WEBHOOK_SECRET` is missing in
                production.

        Notes:
            - Returns immediately when the environment is not production.
        """
        if self.environment is not Environment.PRODUCTION:
            return self
        if not self.webhook_base_url:
            raise ValueError("WEBHOOK_BASE_URL is required in production")
        if self.webhook_secret is None:
            raise ValueError("WEBHOOK_SECRET is required in production")
        return self

    @property
    def resolved_log_format(self) -> LogFormat:
        """
        Resolve the effective log format.

        Purpose:
            Uses the explicitly configured format or defaults to `json` in
            production and `console` otherwise.

        Returns:
            LogFormat: The resolved log format.
        """
        if self.log_format is not None:
            return self.log_format
        return "json" if self.environment is Environment.PRODUCTION else "console"

    @property
    def webhook_url(self) -> str | None:
        """
        Build the full webhook URL.

        Purpose:
            Combines the webhook base URL with the webhook path.

        Returns:
            str | None: The full webhook URL, or `None` when the base URL is not
                configured.
        """
        if not self.webhook_base_url:
            return None
        return f"{self.webhook_base_url}{self.webhook_path}"

    @property
    def webhook_secret_value(self) -> str | None:
        """
        Expose the webhook secret as plain text.

        Purpose:
            Provides the secret value for webhook registration.

        Returns:
            str | None: The secret value, or `None` when it is not configured.
        """
        if self.webhook_secret is None:
            return None
        return self.webhook_secret.get_secret_value()

    @property
    def redis_dsn(self) -> str:
        """
        Expose the Redis DSN as plain text.

        Purpose:
            Provides the Redis connection string for storage setup.

        Returns:
            str: The Redis connection string.
        """
        return self.redis_url.get_secret_value()
