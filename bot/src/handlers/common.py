from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="common")


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """
    Handle the ``/help`` command.

    Purpose:
        Sends the static help text listing available commands.

    Args:
        message: Incoming message that triggered the command.
    """
    await message.answer(
        "Это скелет бота Milly.\n\nДоступные команды:\n/start — запуск\n/help — помощь",
    )
