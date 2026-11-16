import hashlib
from collections.abc import AsyncIterator
from typing import Annotated

import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.auth.errors import (
    AuthNotConfiguredError,
    BotAuthenticationError,
)
from backend.application.auth.service import AuthService
from backend.application.bot_registration.service import BotRegistrationService
from backend.application.ports.auth import TokenVerifier
from backend.application.task_management.labels import LabelService
from backend.application.task_management.palette import PaletteService
from backend.application.task_management.projects import ProjectService
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_occurrences import TaskOccurrenceService
from backend.application.task_management.tasks import TaskService
from backend.application.topics.service import TopicService
from backend.composition.auth import build_auth_service
from backend.composition.bot_registration import build_bot_registration_service
from backend.composition.task_management import (
    TaskManagementServices,
    build_task_management_services,
)
from backend.composition.topics import build_topic_service
from backend.core.config import Settings
from backend.core.errors import UnauthorizedError
from backend.db.probe import DatabaseProbe
from backend.db.session import Database
from backend.domain.auth.models import BotPrincipal, RequestPrincipal
from backend.domain.entities import User

logger = structlog.get_logger(__name__)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """
    Yield a request-scoped database session.

    Purpose:
        Provide the session dependency backed by the application-wide
        ``Database`` stored on ``request.app.state``.

    Args:
        request: Incoming request carrying the application state.

    Returns:
        AsyncIterator[AsyncSession]: Context manager yielding the session for
            the current request.

    Notes:
        - Commit, rollback, and close are delegated to ``Database.session()``.
        - ``SessionDep`` binds this dependency with ``scope="function"``, so the
          commit runs after the path operation returns and before the response
          is sent.
    """
    database: Database = request.app.state.db
    async with database.session() as session:
        yield session


def get_database_probe(request: Request) -> DatabaseProbe:
    """
    Build a readiness probe for the application database.

    Purpose:
        Provide a probe bound to the engine owned by the application-wide
        ``Database``.

    Args:
        request: Incoming request carrying the application state.

    Returns:
        DatabaseProbe: Probe configured with the application's async engine.

    Notes:
        - Reads ``request.app.state.db``; no connection is attempted until
          ``DatabaseProbe.check()`` is called.
    """
    database: Database = request.app.state.db
    return DatabaseProbe(database.engine)


SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]
DatabaseProbeDep = Annotated[DatabaseProbe, Depends(get_database_probe)]


async def get_task_management_services(session: SessionDep) -> TaskManagementServices:
    """
    Build the task-management service graph for the current request.

    Purpose:
        Give every task-management route dependency one shared graph so all
        services use the same adapters, session, and unit of work.

    Args:
        session: Request-scoped database session.

    Returns:
        TaskManagementServices: Palette, project, label, series, task,
            task-mutation, occurrence catalog, occurrence materializer, and
            task-occurrence services backed by the request session.

    Notes:
        - FastAPI caches this dependency per request, so derived service
          dependencies reuse one graph.
        - The services do not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return build_task_management_services(session)


TaskManagementServicesDep = Annotated[
    TaskManagementServices,
    Depends(get_task_management_services),
]


async def get_palette_service(services: TaskManagementServicesDep) -> PaletteService:
    """
    Resolve the palette service from the request task-management graph.

    Purpose:
        Keep palette routes on the same request graph as the other
        task-management routes.

    Args:
        services: Cached task-management services for the current request.

    Returns:
        PaletteService: Palette service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return services.palette


async def get_project_service(services: TaskManagementServicesDep) -> ProjectService:
    """
    Resolve the project service from the request task-management graph.

    Purpose:
        Keep project routes on the same request graph as the other
        task-management routes.

    Args:
        services: Cached task-management services for the current request.

    Returns:
        ProjectService: Project service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return services.projects


async def get_label_service(services: TaskManagementServicesDep) -> LabelService:
    """
    Resolve the label service from the request task-management graph.

    Purpose:
        Keep label routes on the same request graph as the other
        task-management routes.

    Args:
        services: Cached task-management services for the current request.

    Returns:
        LabelService: Label service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return services.labels


PaletteServiceDep = Annotated[PaletteService, Depends(get_palette_service)]
ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]
LabelServiceDep = Annotated[LabelService, Depends(get_label_service)]


async def get_series_service(services: TaskManagementServicesDep) -> SeriesService:
    """
    Resolve the recurring-series service from the request task-management graph.

    Purpose:
        Keep series routes on the same request graph as the other
        task-management routes.

    Args:
        services: Cached task-management services for the current request.

    Returns:
        SeriesService: Series service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return services.series


async def get_task_service(services: TaskManagementServicesDep) -> TaskService:
    """
    Resolve the task service from the request task-management graph.

    Purpose:
        Keep task routes on the same request graph as the other
        task-management routes.

    Args:
        services: Cached task-management services for the current request.

    Returns:
        TaskService: Task service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return services.tasks


SeriesServiceDep = Annotated[SeriesService, Depends(get_series_service)]
TaskServiceDep = Annotated[TaskService, Depends(get_task_service)]


async def get_task_mutation_service(
    services: TaskManagementServicesDep,
) -> TaskMutationService:
    """
    Resolve the task mutation service from the request task-management graph.

    Purpose:
        Keep task update, reopen, and delete routes on the same request graph
        as the other task-management routes.

    Args:
        services: Cached task-management services for the current request.

    Returns:
        TaskMutationService: Task mutation service backed by the request
            session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return services.task_mutations


TaskMutationServiceDep = Annotated[TaskMutationService, Depends(get_task_mutation_service)]


async def get_task_occurrence_service(
    services: TaskManagementServicesDep,
) -> TaskOccurrenceService:
    """
    Resolve the occurrence service from the request task-management graph.

    Purpose:
        Keep occurrence-by-original-date routes on the same request graph as
        the other task-management routes.

    Args:
        services: Cached task-management services for the current request.

    Returns:
        TaskOccurrenceService: Occurrence service backed by the request
            session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
        - The occurrence service shares the graph's catalog, materializer, and
          mutation service with the other task routes.
    """
    return services.task_occurrence_service


TaskOccurrenceServiceDep = Annotated[
    TaskOccurrenceService,
    Depends(get_task_occurrence_service),
]


async def get_topic_service(session: SessionDep) -> TopicService:
    """
    Build the topic service for the current request.

    Purpose:
        Keep topic routes on the same request-scoped session and transaction
        boundary as the other protected routes.

    Args:
        session: Request-scoped database session.

    Returns:
        TopicService: Topic service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    return build_topic_service(session)


TopicServiceDep = Annotated[TopicService, Depends(get_topic_service)]


async def get_auth_service(request: Request, session: SessionDep) -> AuthService:
    """
    Build the authentication service for the current request.

    Purpose:
        Build the authentication service through the composition root with the
        application settings and the request-scoped session used by login,
        refresh, logout, and the ``/me`` current-user lookup.

    Args:
        request: Incoming request carrying the application settings.
        session: Request-scoped database session.

    Returns:
        AuthService: Authentication service backed by the request session.

    Notes:
        - The service does not commit; ``SessionDep`` owns the transaction
          boundary.
    """
    settings: Settings = request.app.state.settings
    return build_auth_service(session, settings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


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

security = HTTPBearer(auto_error=False)

_BOT_HEADERS = (
    "x-bot-telegram-id",
    "x-bot-timestamp",
    "x-bot-nonce",
    "x-bot-signature",
)
_MAX_TELEGRAM_ID = 2**63 - 1
_MAX_TIMESTAMP_DIGITS = 12


def _parse_bot_number(
    raw: str | None,
    *,
    minimum: int,
    maximum: int,
    max_digits: int | None = None,
) -> int:
    """
    Parse a decimal bot header value within the configured bounds.

    Purpose:
        Reject malformed Telegram identifiers and timestamps before signature
        verification so invalid headers never reach the verifier or Redis.

    Args:
        raw: Raw header value, or ``None`` when the header is missing.
        minimum: Smallest accepted numeric value.
        maximum: Largest accepted numeric value.
        max_digits: Maximum accepted number of digits, or ``None`` to accept
            any length.

    Returns:
        int: Parsed header value.

    Raises:
        BotAuthenticationError: If the value is missing, contains anything
            other than ASCII decimal digits, is longer than ``max_digits``, or
            is outside the accepted range.
    """
    if raw is None or not raw.isascii() or not raw.isdigit():
        raise BotAuthenticationError("Authentication required")
    if max_digits is not None and len(raw) > max_digits:
        raise BotAuthenticationError("Authentication required")
    value = int(raw)
    if value < minimum or value > maximum:
        raise BotAuthenticationError("Authentication required")
    return value


async def _principal_from_bearer(
    request: Request,
    credentials: HTTPAuthorizationCredentials,
) -> RequestPrincipal:
    """
    Verify a bearer token and convert its claims into a request principal.

    Purpose:
        Keep the JWT branch of the access dependency free of bot headers and
        database access.

    Args:
        request: Incoming request carrying the application token verifier.
        credentials: Parsed bearer credentials.

    Returns:
        RequestPrincipal: Verified JWT identity with ``auth_method`` ``"jwt"``.

    Raises:
        AuthNotConfiguredError: If no JWT secret is configured.
        UnauthorizedError: If the token fails verification.

    Notes:
        - Reads ``request.app.state.token_verifier`` built during application
          assembly; no database session is opened.
        - Raw tokens are never logged.
    """
    verifier: TokenVerifier = request.app.state.token_verifier
    claims = verifier.verify_access_token(credentials.credentials)
    return RequestPrincipal(
        user_id=claims.user_id,
        telegram_id=claims.telegram_id,
        auth_method="jwt",
    )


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
    verifier = request.app.state.bot_request_verifier
    if verifier is None:
        raise AuthNotConfiguredError()
    try:
        telegram_id = _parse_bot_number(
            request.headers.get("x-bot-telegram-id"),
            minimum=1,
            maximum=_MAX_TELEGRAM_ID,
            max_digits=19,
        )
    except BotAuthenticationError:
        logger.warning(
            "auth.bot_request.rejected",
            reason="malformed_headers",
        )
        raise
    try:
        timestamp = _parse_bot_number(
            request.headers.get("x-bot-timestamp"),
            minimum=0,
            maximum=10**_MAX_TIMESTAMP_DIGITS - 1,
            max_digits=_MAX_TIMESTAMP_DIGITS,
        )
    except BotAuthenticationError:
        logger.warning(
            "auth.bot_request.rejected",
            reason="malformed_headers",
            telegram_id=telegram_id,
        )
        raise
    body = await request.body()
    body_sha256 = hashlib.sha256(body).hexdigest()
    raw_path = request.scope.get("raw_path", request.url.path.encode()).decode("latin-1")
    raw_query = request.scope.get("query_string", b"").decode("latin-1")
    principal: BotPrincipal = await verifier.verify(
        method=request.method,
        raw_path=raw_path,
        raw_query=raw_query,
        telegram_id=telegram_id,
        timestamp=timestamp,
        nonce=request.headers.get("x-bot-nonce", ""),
        body_sha256=body_sha256,
        signature_header=request.headers.get("x-bot-signature", ""),
    )
    return principal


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
        ServiceUnavailableError: If the replay store is unreachable.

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


async def get_current_access(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    service: AuthServiceDep,
) -> RequestPrincipal:
    """
    Authenticate a request through a bearer token or signed bot headers.

    Purpose:
        Give every protected endpoint one dependency that accepts either a
        Mini App JWT or an HMAC-signed bot request and returns a uniform
        ``RequestPrincipal``.

    Args:
        request: Incoming request carrying the composed verifiers.
        credentials: Parsed bearer credentials, or ``None`` when the header is
            missing or malformed.
        service: Authentication service used to resolve bot Telegram identities.

    Returns:
        RequestPrincipal: Verified identity with the authentication method.

    Raises:
        AuthNotConfiguredError: If the selected verifier is not configured.
        BotAuthenticationError: If bot headers are partial, malformed, the
            signature is invalid, or the Telegram identity has no user.
        UnauthorizedError: If credentials are missing or ambiguous, or the JWT
            fails verification.
        ServiceUnavailableError: If the bot replay store is unreachable.

    Notes:
        - ``HTTPBearer(auto_error=False)`` lets the dependency raise the project
          error so the unified envelope and challenge header are preserved.
        - Bearer and bot headers together are rejected as ambiguous.
        - A request without credentials keeps the Bearer challenge and is not
          logged as a bot rejection.
        - The JWT branch performs no database access; the bot branch resolves
          the user through the request-scoped auth service.
        - Raw tokens, signatures, bodies, nonces, and secrets are never logged.
    """
    present = [request.headers.get(name) is not None for name in _BOT_HEADERS]
    if credentials is not None and any(present):
        logger.warning(
            "auth.bot_request.rejected",
            reason="ambiguous_credentials",
        )
        raise UnauthorizedError("Ambiguous authentication")
    if credentials is not None:
        return await _principal_from_bearer(request, credentials)
    if not any(present):
        raise UnauthorizedError("Authentication required")
    if not all(present):
        logger.warning(
            "auth.bot_request.rejected",
            reason="missing_headers",
        )
        raise BotAuthenticationError("Authentication required")
    return await _principal_from_bot(request, service)


CurrentAccessDep = Annotated[RequestPrincipal, Depends(get_current_access)]


async def get_current_user(
    principal: CurrentAccessDep,
    service: AuthServiceDep,
) -> User:
    """
    Load the authenticated user with the Telegram profile.

    Purpose:
        Resolve the current principal for endpoints that need persisted profile
        data rather than only the access identity.

    Args:
        principal: Verified request identity from either authentication method.
        service: Authentication service used to load the user.

    Returns:
        User: The domain user entity with ``telegram_profile`` loaded; never an
            ORM row.

    Raises:
        UnauthorizedError: If the user no longer exists or has no Telegram
            profile.
    """
    user = await service.get_user(principal.user_id)
    if user is None or user.telegram_profile is None:
        raise UnauthorizedError("Authentication required")
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
