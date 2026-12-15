"""Penyusunan dan siklus hidup aplikasi bot Telegram."""

from contextlib import suppress

from loguru import logger
from telegram import BotCommand, Update
from telegram.constants import ParseMode
from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes

from config.settings import get_settings
from src.bot import messages
from src.bot.handlers import chat_handler


def create_bot() -> Application:
    """Susun aplikasi bot Telegram beserta handler perintah dan pesan."""
    settings = get_settings()

    app = ApplicationBuilder().token(settings.TELEGRAM_BOT_TOKEN).concurrent_updates(False).build()

    app.add_error_handler(error_handler)

    app.add_handler(CommandHandler("start", chat_handler.cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))

    app.add_handler(chat_handler.build_text_chat_handler())

    return app


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Catat galat tak tertangani dan balas pesan ramah ke pengguna."""
    logger.error("Unhandled exception", exc_info=context.error)

    if isinstance(update, Update) and update.effective_message:
        with suppress(Exception):
            await update.effective_message.reply_text(
                messages.GENERIC_ERROR, parse_mode=ParseMode.HTML
            )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Balas perintah /help dengan teks bantuan."""
    await update.message.reply_text(messages.HELP, parse_mode=ParseMode.HTML)


async def post_init(application: Application) -> None:
    """Daftarkan daftar perintah bot setelah aplikasi siap."""
    await application.bot.set_my_commands(
        [BotCommand("start", "Mulai bot"), BotCommand("help", "Lihat bantuan")]
    )
