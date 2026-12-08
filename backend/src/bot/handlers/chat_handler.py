import asyncio
import html
from loguru import logger

from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import ContextTypes, MessageHandler, filters

from config.settings import get_settings
from src.bot import messages
from src.retrieval.source_utils import detect_panduan_type
from src.services.ai_services import chat
from src.services.quota_service import check_and_update_quota
from src.monitoring.context import new_collector, start_stage, end_stage
from src.monitoring.writer import persist_quota_rejection


def build_text_chat_handler() -> MessageHandler:
    return MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_chat)


async def handle_text_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return

    text = (update.message.text or "").strip()
    if not text:
        return

    chat_id = update.effective_chat.id
    user_id = str(update.effective_user.id)

    # G1/G4/G6: `question` (variabel `text`, sudah divalidasi non-kosong di
    # baris sebelum blok ini) diisi di sini — titik paling awal yang mungkin.
    new_collector(session_id=user_id, channel="telegram", question=text)
    start_stage("validation")
    end_stage()

    if not await _has_daily_quota(update, user_id):
        return

    loading_message = None
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

        # Kirim pesan loading sementara
        loading_message = await update.message.reply_text(
            messages.LOADING,
            parse_mode=ParseMode.HTML,
        )

        response = await _ask_chatbot(update, text, user_id)

        # Update pesan loading dengan jawaban akhir
        await loading_message.edit_text(
            f"🤖 {_format_reply(response)}",
            parse_mode=ParseMode.HTML,
        )

        num_docs = response.get("num_docs", 0)
        if num_docs > 0:
            logger.info(f"Chat response sent to user {user_id}, used {num_docs} documents")

    except Exception:
        logger.exception(f"Unexpected error in text chat handler for user {user_id}")
        await _send_error_message(update, loading_message)


async def _has_daily_quota(update: Update, user_id: str) -> bool:
    """Cek limit harian; jika habis, catat penolakan dan beri tahu pengguna."""
    # Supabase client adalah sync, jalankan di thread pool agar event loop tidak terblokir.
    has_quota = await asyncio.to_thread(check_and_update_quota, user_id)
    if has_quota:
        return True

    await asyncio.to_thread(
        persist_quota_rejection,
        session_id=user_id,
        channel="telegram",
        mahasiswa_id=None,
    )
    await update.message.reply_text(
        messages.DAILY_LIMIT_REACHED.format(limit=get_settings().RATE_LIMIT_REQUESTS),
        parse_mode=ParseMode.HTML,
    )
    return False


async def _ask_chatbot(update: Update, text: str, user_id: str) -> dict:
    """Jalankan chat() di thread pool dan kembalikan hasilnya."""
    username = update.effective_user.username or update.effective_user.full_name or "Unknown"
    return await asyncio.to_thread(
        chat,
        query=text,
        session_id=user_id,
        username=username,
        channel="telegram",
        mahasiswa_id=None
    )


def _format_reply(response: dict) -> str:
    """Susun teks balasan (jawaban + daftar sumber) yang aman untuk HTML Telegram."""
    reply_text = (response.get("answer", "")).strip()
    if not reply_text:
        reply_text = messages.EMPTY_ANSWER_FALLBACK

    # Escape jawaban agar karakter <, >, & tidak memecah parsing HTML Telegram
    safe_reply = html.escape(reply_text)

    sources = response.get("sources", [])
    if sources:
        source_text = "\n\n📚 Sumber:\n"
        for s in sources:
            source_text += _format_source_line(s)
        safe_reply += source_text

    return safe_reply


def _format_source_line(source: dict) -> str:
    """Build one source line with HTML-escaped values to avoid Telegram parse errors."""
    section = source.get("section", "") or ""
    title = source.get("title", "") or ""

    if section and title and section != title:
        source_name = f"{section} — {title}"
    else:
        source_name = title or section or "Buku Panduan"

    panduan_type = detect_panduan_type(source)

    safe_name = html.escape(source_name)
    safe_panduan = html.escape(panduan_type)
    return f"  • {safe_name} (Buku Panduan {safe_panduan})\n"


async def _send_error_message(update: Update, loading_message) -> None:
    """Tampilkan pesan error umum; kegagalan mengirimnya diabaikan."""
    error_text = messages.GENERIC_ERROR

    try:
        if loading_message is not None:
            await loading_message.edit_text(error_text, parse_mode=ParseMode.HTML)
        else:
            await update.message.reply_text(error_text, parse_mode=ParseMode.HTML)
    except Exception:
        pass


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user

    await update.message.reply_text(
        messages.WELCOME.format(first_name=user.first_name),
        parse_mode=ParseMode.HTML,
    )
