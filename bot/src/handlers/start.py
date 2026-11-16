"""The `/start` onboarding handler."""

from __future__ import annotations

from html import escape as html_escape

import aiohttp
import structlog
from aiogram import Bot, Router
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from src.core.config import Settings
from src.services.backend_client import BackendApiError, BackendClient
from src.services.onboarding import create_topics

logger = structlog.get_logger(__name__)

router = Router(name="start")

_REGISTRATION_FAILED = "Не удалось завершить регистрацию. Попробуй ещё раз позже."
_REGISTRATION_UNAVAILABLE = "Сервис регистрации временно недоступен. Попробуй позже."
_TOPICS_WARNING = (
    "Сейчас создам 4 темы — «Задачи», «Напоминания», «Финансы» и «Поддержка», "
    "чтобы нам было удобно общаться."
)
_TOPICS_FAILED = (
    "Некоторые темы не удалось создать. Я всё равно покажу, что умею — "
    "попробуй открыть Mini App."
)
_READY = "Готово 🥳. Теперь давай я покажу, что умею — открывай Mini App кнопкой ниже ⬇️"


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    bot: Bot,
    settings: Settings,
    backend_client: BackendClient | None,
) -> None:
    """
    Register or greet the user and run first-time onboarding.

    Purpose:
        Call the bot-only backend registration route, greet existing users,
        and for new users create four topics, register them, and offer the
        Mini App.

    Args:
        message: Incoming ``/start`` message.
        bot: Bot used to create forum topics.
        settings: Application settings containing ``web_app_url``.
        backend_client: Signed backend client, or ``None`` when the backend is
            not configured.

    Notes:
        - Existing users receive only the greeting.
        - The warning is sent before the first ``createForumTopic`` call.
        - The final message always carries the Mini App button for new users.
        - Registration backend errors and timeouts send a safe retry message
          and create no topics.
        - User text is HTML-escaped for the default parse mode.
        - No tokens, signatures, or request bodies are logged.
    """
    user = message.from_user
    if user is None:
        logger.warning("bot.start.missing_user")
        return

    if backend_client is None:
        await message.answer(_REGISTRATION_UNAVAILABLE)
        return

    try:
        registration = await backend_client.register_telegram_user(
            user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            username=user.username,
            language_code=user.language_code,
            is_premium=bool(user.is_premium),
            is_bot=user.is_bot,
            added_to_attachment_menu=user.added_to_attachment_menu,
        )
    except (BackendApiError, aiohttp.ClientError, TimeoutError, ValueError) as error:
        logger.warning(
            "bot.start.registration_failed",
            telegram_id=user.id,
            error=type(error).__name__,
        )
        await message.answer(_REGISTRATION_FAILED)
        return

    if not bool(registration.get("is_new")):
        await message.answer(f"Привет {html_escape(user.first_name)}, я тут!")
        return

    await message.answer(_TOPICS_WARNING)
    result = await create_topics(
        bot,
        backend_client,
        telegram_id=user.id,
        chat_id=message.chat.id,
    )
    if result.failed:
        await message.answer(_TOPICS_FAILED)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Открыть Mini App",
                    web_app=WebAppInfo(url=settings.web_app_url),
                )
            ]
        ]
    )
    await message.answer(_READY, reply_markup=keyboard)
