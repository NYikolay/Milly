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
    ErrorCode.SERVICE_UNAVAILABLE: "The bot nonce store is unavailable.",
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
        ServiceUnavailableError (HTTP 503): If the bot nonce store is
            unavailable.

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
