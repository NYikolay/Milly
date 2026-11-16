"""Onboarding topic creation and backend registration."""

from __future__ import annotations

from dataclasses import dataclass

import aiohttp
import structlog
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from src.services.backend_client import BackendApiError, BackendClient

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class TopicSpec:
    """One onboarding topic with its backend name and Telegram title."""

    name: str
    title: str


TOPIC_SPECS: tuple[TopicSpec, ...] = (
    TopicSpec(name="tasks", title="Задачи"),
    TopicSpec(name="reminder", title="Напоминания"),
    TopicSpec(name="finance", title="Финансы"),
    TopicSpec(name="support", title="Поддержка"),
)


@dataclass(frozen=True)
class TopicsSetupResult:
    """Created and failed onboarding topics."""

    created: tuple[TopicSpec, ...]
    failed: tuple[TopicSpec, ...]


async def create_topics(
    bot: Bot,
    backend_client: BackendClient,
    *,
    telegram_id: int,
    chat_id: int,
) -> TopicsSetupResult:
    """
    Create the four Telegram topics and register them in the backend.

    Purpose:
        Keep Telegram topic creation and backend registration out of the
        ``/start`` handler while reporting partial failures.

    Args:
        bot: aiogram bot used to create forum topics.
        backend_client: Signed backend client used to register each topic.
        telegram_id: Telegram user identifier used for HMAC signing.
        chat_id: Chat where the topics are created.

    Returns:
        TopicsSetupResult: Successfully created/registered topics and failed
            topics.

    Notes:
        - Topics are processed in ``TOPIC_SPECS`` order.
        - A Telegram failure, a backend timeout, or a non-409 backend failure
          skips the topic but does not stop the remaining topics.
        - A backend ``409`` means the topic is already registered and counts as
          success.
        - No user-facing messages are sent here.
        - Logs contain topic names and error types, never secrets or bodies.
    """
    created: list[TopicSpec] = []
    failed: list[TopicSpec] = []

    for spec in TOPIC_SPECS:
        try:
            topic = await bot.create_forum_topic(
                chat_id=chat_id,
                name=spec.title,
            )
        except TelegramAPIError as error:
            logger.warning(
                "bot.onboarding.topic_create_failed",
                topic=spec.name,
                error=type(error).__name__,
            )
            failed.append(spec)
            continue

        try:
            await backend_client.create_topic(
                telegram_id,
                name=spec.name,
                chat_id=chat_id,
                message_thread_id=topic.message_thread_id,
            )
        except BackendApiError as error:
            if error.status == 409:
                logger.info(
                    "bot.onboarding.topic_already_registered",
                    topic=spec.name,
                )
                created.append(spec)
                continue
            logger.warning(
                "bot.onboarding.topic_register_failed",
                topic=spec.name,
                status=error.status,
                error=error.code,
            )
            failed.append(spec)
            continue
        except (aiohttp.ClientError, TimeoutError, ValueError) as error:
            logger.warning(
                "bot.onboarding.topic_register_failed",
                topic=spec.name,
                error=type(error).__name__,
            )
            failed.append(spec)
            continue

        created.append(spec)

    return TopicsSetupResult(created=tuple(created), failed=tuple(failed))
