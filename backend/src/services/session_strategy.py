"""Penyimpanan sesi percakapan.

- SessionStore: daftar operasi yang wajib dimiliki setiap penyimpanan.
- InMemorySessionStrategy: menyimpan sesi di memori proses (development dan pengujian).
- DatabaseSessionStore (session_store.py): menyimpan sesi di Supabase.
- create_session_store(): memilih penyimpanan sesuai USE_DATABASE_SESSIONS.
- verify_session_owner(): mencegah satu akun membuka sesi milik akun lain.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from time import time
from typing import Any

from cachetools import TTLCache
from loguru import logger

from config.settings import get_settings
from src.generation.memory import ConversationMemory, create_conversation_memory
from src.monitoring.errors import SessionAccessError
from src.services.session_views import build_session_title, serialize_messages


class SessionStore(ABC):
    """Operasi yang wajib dimiliki setiap penyimpanan sesi."""

    @abstractmethod
    def load_memory(self, session_id: str, mahasiswa_id: str | None = None) -> ConversationMemory:
        """Ambil memori sesi, atau memori kosong untuk sesi baru."""

    @abstractmethod
    def save_memory(
        self,
        session_id: str,
        memory: ConversationMemory,
        channel: str = "telegram",
        mahasiswa_id: str | None = None,
    ) -> None:
        """Simpan memori sesi."""

    @abstractmethod
    def delete_session(self, session_id: str, mahasiswa_id: str | None = None) -> bool:
        """Hapus sesi; False bila sesinya tidak ada."""

    @abstractmethod
    def get_session_stats(self) -> dict[str, Any]:
        """Statistik sesi untuk halaman kesehatan aplikasi."""

    @abstractmethod
    def list_sessions_for_user(self, mahasiswa_id: str) -> list[dict[str, Any]]:
        """Daftar sesi milik satu mahasiswa, dari yang terbaru."""

    @abstractmethod
    def get_session_details_for_user(
        self, session_id: str, mahasiswa_id: str
    ) -> dict[str, Any] | None:
        """Isi percakapan satu sesi; None bila tidak ada atau bukan miliknya."""

    def log_chat_interaction(self, user_id: str, username: str, question: str, answer: str) -> None:
        """Catat tanya-jawab ke chat_logs; tanpa basis data, tidak melakukan apa-apa."""
        return None


@dataclass
class SessionEntry:
    """Satu sesi yang disimpan di memori proses."""

    memory: ConversationMemory
    owner_id: str | None = None
    last_access: float = field(default_factory=time)


class InMemorySessionStrategy(SessionStore):
    """Sesi di memori proses, untuk development dan pengujian.

    TTLCache menghapus sesi yang tidak dipakai selama `ttl_seconds`, dan sesi yang
    paling lama tidak dipakai bila jumlahnya melewati `max_sessions`.
    """

    def __init__(self, max_sessions: int, ttl_seconds: int):
        self._sessions: TTLCache[str, SessionEntry] = TTLCache(
            maxsize=max_sessions, ttl=ttl_seconds, timer=time
        )
        self._lock = Lock()
        logger.info("Using in-memory session storage strategy")

    def load_memory(self, session_id: str, mahasiswa_id: str | None = None) -> ConversationMemory:
        with self._lock:
            entry = self._get_verified_entry(session_id, mahasiswa_id)
            memory = entry.memory if entry else create_conversation_memory()
            # Disimpan ulang supaya waktu kedaluwarsanya dihitung dari akses terakhir.
            self._sessions[session_id] = SessionEntry(memory, mahasiswa_id)
            return memory

    def save_memory(
        self,
        session_id: str,
        memory: ConversationMemory,
        channel: str = "telegram",
        mahasiswa_id: str | None = None,
    ) -> None:
        with self._lock:
            self._get_verified_entry(session_id, mahasiswa_id)
            self._sessions[session_id] = SessionEntry(memory, mahasiswa_id)

    def _get_verified_entry(self, session_id: str, mahasiswa_id: str | None) -> SessionEntry | None:
        """Sesi yang tersimpan setelah pemiliknya diperiksa; None untuk sesi baru."""
        entry = self._sessions.get(session_id)
        if entry is None:
            verify_new_session_id(session_id, mahasiswa_id)
        else:
            verify_session_owner(session_owner_id=entry.owner_id, requested_owner_id=mahasiswa_id)
        return entry

    def delete_session(self, session_id: str, mahasiswa_id: str | None = None) -> bool:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None:
                return False
            verify_session_owner(session_owner_id=entry.owner_id, requested_owner_id=mahasiswa_id)
            del self._sessions[session_id]
        logger.info("Session {} deleted", session_id)
        return True

    def get_session_stats(self) -> dict[str, Any]:
        with self._lock:
            sessions = dict(self._sessions)
        return {
            "active_sessions": len(sessions),
            "total_turns": sum(entry.memory.turn_count for entry in sessions.values()),
            "sessions": list(sessions),
            "storage_type": "in_memory",
        }

    def list_sessions_for_user(self, mahasiswa_id: str) -> list[dict[str, Any]]:
        with self._lock:
            owned = [
                (session_id, entry)
                for session_id, entry in self._sessions.items()
                if entry.owner_id == mahasiswa_id
            ]
        owned.sort(key=lambda item: item[1].last_access, reverse=True)
        return [
            {
                "session_id": session_id,
                "title": build_session_title(entry.memory.to_dict()),
                "last_access": datetime.fromtimestamp(
                    entry.last_access, tz=timezone.utc
                ).isoformat(),
            }
            for session_id, entry in owned
        ]

    def get_session_details_for_user(
        self, session_id: str, mahasiswa_id: str
    ) -> dict[str, Any] | None:
        with self._lock:
            entry = self._sessions.get(session_id)
        if entry is None or entry.owner_id != mahasiswa_id:
            return None
        return {"messages": serialize_messages([vars(turn) for turn in entry.memory.turns])}


def create_session_store() -> SessionStore:
    """Pilih penyimpanan sesi sesuai pengaturan."""
    settings = get_settings()
    if not settings.USE_DATABASE_SESSIONS:
        return InMemorySessionStrategy(
            max_sessions=settings.MAX_ACTIVE_SESSIONS, ttl_seconds=settings.SESSION_CLEANUP_INTERVAL
        )

    from src.services.session_store import DatabaseSessionStore

    try:
        return DatabaseSessionStore()
    except Exception as exc:
        # Aplikasi sengaja berhenti: bila tiap instance memakai memorinya sendiri,
        # riwayat percakapan mahasiswa akan terpecah-pecah.
        logger.critical("Failed to initialize database session store: {}", exc)
        raise RuntimeError("Database session store initialization failed") from exc


# FUNGSI YANG DIUJI WHITE BOX (Pseudocode 2, Gambar 4.13, simpul S1-S4, kasus WB05-WB07 dan WB21).
# Tujuannya mencegah satu akun membuka atau menghapus riwayat sesi milik akun lain.
# session_owner_id = pemilik sesi yang tersimpan; requested_owner_id = akun yang sedang meminta.
def verify_session_owner(session_owner_id: str | None, requested_owner_id: str | None) -> None:
    """Verifikasi identitas pemohon untuk sesi yang sudah ada.

    Sesi Telegram dan pemanggilan internalnya sama-sama memakai owner None.
    Sesi web hanya bisa diakses dengan identitas pemiliknya.
    """
    # S1: pemilik sesi sama dengan pemohon? Ya -> S2: return tanpa galat (akses diizinkan) -> S4 selesai.
    # Pemanggilan internal/Telegram memakai None untuk keduanya, sehingga juga diizinkan (WB05).
    # Akun A meminta sesi milik A juga diizinkan (WB06).
    if session_owner_id == requested_owner_id:
        return

    # S3: berbeda -> akses ditolak dengan SessionAccessError -> S4 selesai.
    # Contoh: akun B meminta sesi milik A (WB07), atau akun web meminta sesi Telegram yang pemiliknya None (WB21).
    raise SessionAccessError(
        session_owner_id=session_owner_id, requested_owner_id=requested_owner_id
    )


def verify_new_session_id(session_id: str, mahasiswa_id: str | None) -> None:
    """Cadangkan ID pengguna Telegram yang berupa angka untuk kanal Telegram."""
    if mahasiswa_id is not None and session_id.isdecimal():
        raise SessionAccessError(session_owner_id=None, requested_owner_id=mahasiswa_id)
