"""Jenis error di alur chat, untuk kolom `error_source` dan kode HTTP-nya.

Error yang kita lempar sendiri memakai class di bawah. Error dari library pihak
ketiga yang belum dibungkus dikenali oleh classify_exception() dari nama modulnya.
"""

from __future__ import annotations


class ChatError(Exception):
    """Induk semua error di alur chat."""

    error_source = "unknown"
    http_status = 500


class OpenAIServiceError(ChatError):
    """Layanan OpenAI gagal."""

    error_source = "openai"
    http_status = 503


class SupabaseServiceError(ChatError):
    """Layanan Supabase/PostgREST gagal."""

    error_source = "supabase"
    http_status = 503


class RetrievalError(ChatError):
    """Pencarian dokumen gagal (embedding, pencarian, reranker, atau parent)."""

    error_source = "retrieval"
    http_status = 503


class RequestDeadlineExceeded(ChatError, TimeoutError):
    """Batas waktu keseluruhan request terlampaui."""

    error_source = "timeout"
    http_status = 504


class SessionAccessError(ChatError):
    """Pengguna mencoba membuka, mengubah, atau menghapus sesi milik orang lain (IDOR)."""

    error_source = "security_idor"
    http_status = 403

    def __init__(self, session_owner_id: str | None, requested_owner_id: str | None) -> None:
        self.session_owner_id = session_owner_id
        self.requested_owner_id = requested_owner_id
        super().__init__(
            f"IDOR attempt: requested_owner={requested_owner_id} "
            f"tried to access session owned by={session_owner_id}"
        )


def classify_exception(exc: Exception) -> tuple[str, str]:
    """Kembalikan (error_source, error_type) dari sebuah exception."""
    error_type = type(exc).__name__
    if isinstance(exc, ChatError):
        return exc.error_source, error_type

    module = type(exc).__module__
    if "openai" in module:
        return "openai", error_type
    if "postgrest" in module or "supabase" in module:
        return "supabase", error_type
    # httpx dipakai bersama oleh OpenAI dan Supabase, jadi asalnya tidak bisa dipastikan.
    if "httpx" in module:
        return "network", error_type
    if isinstance(exc, ValueError):
        return "validation", error_type
    return "unknown", error_type
