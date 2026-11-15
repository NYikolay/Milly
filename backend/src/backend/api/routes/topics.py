from __future__ import annotations

from fastapi import status

from backend.api.deps import CurrentAccessDep, TopicServiceDep
from backend.api.errors.openapi import StandardizedAPIRouter, document_errors
from backend.api.mappers.topics import topic_response
from backend.api.topic_schemas import TopicCreate, TopicListResponse, TopicResponse
from backend.core.errors import ErrorCode

router = StandardizedAPIRouter(prefix="/topics", tags=["topics"])

_LIST_ERRORS = {
    ErrorCode.UNAUTHORIZED: "The bearer token or bot signature is missing or invalid.",
}
_CREATE_ERRORS = {
    ErrorCode.UNAUTHORIZED: (
        "The bearer token or bot signature is missing or invalid, "
        "or the user has no Telegram profile."
    ),
    ErrorCode.CONFLICT: (
        "A topic with the requested name already exists for the user, "
        "or the Telegram thread is already registered."
    ),
}


@router.get(
    "",
    response_model=TopicListResponse,
    responses=document_errors(_LIST_ERRORS),
)
async def list_topics(
    claims: CurrentAccessDep,
    service: TopicServiceDep,
) -> TopicListResponse:
    """
    List the authenticated user's Telegram topics.

    Purpose:
        Return every topic registered for the user with its Telegram chat and
        thread identifiers.

    Args:
        claims: Verified request principal.
        service: Topic service listing owned topics.

    Returns:
        TopicListResponse: Topics in ``(name, id)`` order.

    Raises:
        UnauthorizedError (HTTP 401): If the request is not authenticated.

    Notes:
        - The list is bounded by the five fixed topic names; no pagination.
    """
    topics = await service.list(claims.user_id)
    return TopicListResponse(items=[topic_response(topic) for topic in topics])


@router.post(
    "",
    response_model=TopicResponse,
    status_code=status.HTTP_201_CREATED,
    responses=document_errors(_CREATE_ERRORS),
)
async def create_topic(
    payload: TopicCreate,
    claims: CurrentAccessDep,
    service: TopicServiceDep,
) -> TopicResponse:
    """
    Register a Telegram topic created by the external bot.

    Purpose:
        Persist the topic metadata for the authenticated user after validating
        the fixed name, chat identifier, thread identifier, and icon fields.

    Args:
        payload: Topic creation fields supplied by the bot.
        claims: Verified request principal.
        service: Topic service performing creation.

    Returns:
        TopicResponse: The created topic with its generated identifier.

    Raises:
        UnauthorizedError (HTTP 401): If the request is not authenticated or
            the user has no Telegram profile.
        ConflictError (HTTP 409): If the user already registered this topic
            name or the Telegram thread is already registered.

    Notes:
        - ``telegram_profile_id`` is derived from the authenticated user, never
          from the request body.
        - The request-scoped session commits after the response is built.
    """
    topic = await service.create(
        claims.user_id,
        name=payload.name,
        chat_id=payload.chat_id,
        message_thread_id=payload.message_thread_id,
        icon_color=payload.icon_color,
        icon_custom_emoji_id=payload.icon_custom_emoji_id,
    )
    return topic_response(topic)
