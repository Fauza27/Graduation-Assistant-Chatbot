"""Tests for the Telegram text handler and its reply formatting."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from src.bot import messages
from src.bot.handlers import chat_handler


def _make_update(text: str = "Apa syarat PI?"):
    loading_message = SimpleNamespace(edit_text=AsyncMock())
    message = SimpleNamespace(text=text, reply_text=AsyncMock(return_value=loading_message))
    update = SimpleNamespace(
        message=message,
        effective_chat=SimpleNamespace(id=1),
        effective_user=SimpleNamespace(id=42, username="budi", full_name="Budi"),
    )
    context = SimpleNamespace(bot=SimpleNamespace(send_chat_action=AsyncMock()))
    return update, context, loading_message


def test_format_reply_escapes_html_and_lists_sources():
    reply = chat_handler._format_reply(
        {
            "answer": " nilai < 70 & lulus ",
            "sources": [{"section": "BAB I", "title": "Syarat", "source": "PI"}],
        }
    )

    assert reply.startswith("nilai &lt; 70 &amp; lulus")
    assert "📚 Sumber:" in reply
    assert "BAB I — Syarat" in reply


def test_format_reply_uses_fallback_for_empty_answer():
    assert chat_handler._format_reply({"answer": "  "}) == messages.EMPTY_ANSWER_FALLBACK


@pytest.mark.asyncio
async def test_handler_sends_answer_when_quota_available(monkeypatch):
    update, context, loading_message = _make_update()
    chat = Mock(return_value={"answer": "Jawaban", "num_docs": 1, "sources": []})
    monkeypatch.setattr(chat_handler, "check_and_update_quota", Mock(return_value=True))
    monkeypatch.setattr(chat_handler, "chat", chat)

    await chat_handler.handle_text_chat(update, context)

    chat.assert_called_once_with(
        query="Apa syarat PI?",
        session_id="42",
        username="budi",
        channel="telegram",
        mahasiswa_id=None,
    )
    assert loading_message.edit_text.await_args.args[0] == "🤖 Jawaban"


@pytest.mark.asyncio
async def test_handler_rejects_when_quota_exhausted(monkeypatch):
    update, context, _ = _make_update()
    chat = Mock()
    rejection = Mock()
    monkeypatch.setattr(chat_handler, "check_and_update_quota", Mock(return_value=False))
    monkeypatch.setattr(chat_handler, "persist_quota_rejection", rejection)
    monkeypatch.setattr(chat_handler, "chat", chat)

    await chat_handler.handle_text_chat(update, context)

    chat.assert_not_called()
    rejection.assert_called_once_with(session_id="42", channel="telegram", mahasiswa_id=None)
    assert "🤖" not in update.message.reply_text.await_args.args[0]


@pytest.mark.asyncio
async def test_handler_shows_generic_error_when_chat_fails(monkeypatch):
    update, context, loading_message = _make_update()
    monkeypatch.setattr(chat_handler, "check_and_update_quota", Mock(return_value=True))
    monkeypatch.setattr(chat_handler, "chat", Mock(side_effect=RuntimeError("boom")))

    await chat_handler.handle_text_chat(update, context)

    assert loading_message.edit_text.await_args.args[0] == messages.GENERIC_ERROR
