"""Penyimpanan sesi percakapan di Supabase, dengan cache LRU kecil di memori proses."""

from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock
from typing import Any

from cachetools import LRUCache
from loguru import logger
from supabase import Client

from src.database import get_supabase_client
from src.generation.memory import ConversationMemory, create_conversation_memory
from src.services.session_strategy import (
    SessionAccessError,
    SessionStore,
    verify_new_session_id,
    verify_session_owner,
)
from src.services.session_views import build_session_title, serialize_messages

SESSION_TABLE = "conversation_sessions"
DEFAULT_CACHE_SIZE = 50


@dataclass
class CachedSession:
    """Sesi yang disimpan sementara di memori proses."""

    memory: ConversationMemory
    owner_id: str | None


@dataclass(frozen=True)
class _OwnerLookup:
    """Membedakan "sesi belum ada" dari "sesi ada tanpa pemilik" (Telegram)."""

    found: bool
    owner_id: str | None


class SessionCache:
    """Cache LRU yang aman dipakai beberapa thread."""

    def __init__(self, capacity: int):
        self._items: LRUCache[str, CachedSession] = LRUCache(maxsize=capacity)
        self._lock = Lock()

    def get(self, session_id: str, owner_id: str | None = None) -> ConversationMemory | None:
        """Memori sesi setelah pemiliknya diperiksa; None bila tidak ada di cache."""
        entry = self.peek_entry(session_id)
        if entry is None:
            return None
        verify_session_owner(entry.owner_id, owner_id)
        return entry.memory

    def peek_entry(self, session_id: str) -> CachedSession | None:
        """Isi cache apa adanya, tanpa memeriksa pemilik."""
        with self._lock:
            return self._items.get(session_id)

    def put(self, session_id: str, memory: ConversationMemory, owner_id: str | None = None) -> None:
        """Simpan memori sesi ke cache beserta id pemiliknya."""
        with self._lock:
            self._items[session_id] = CachedSession(memory=memory, owner_id=owner_id)

    def remove(self, session_id: str) -> None:
        """Keluarkan sesi dari cache."""
        with self._lock:
            self._items.pop(session_id, None)

    def stats(self) -> dict[str, Any]:
        """Ringkasan isi cache untuk pemantauan."""
        with self._lock:
            return {
                "cache_size": len(self._items),
                "cache_capacity": self._items.maxsize,
                "cached_sessions": list(self._items),
            }


class DatabaseSessionStore(SessionStore):
    """Sesi percakapan di tabel conversation_sessions."""

    def __init__(self, cache_size: int = DEFAULT_CACHE_SIZE):
        self._supabase = self._create_supabase_client()
        self._cache = SessionCache(cache_size)
        self._test_connection()
        logger.info("Using database-backed session storage")

    @staticmethod
    def _create_supabase_client() -> Client:
        """Klien Supabase untuk store sesi."""
        return get_supabase_client()

    def _test_connection(self) -> None:
        """Pastikan tabel sesi bisa dibaca saat aplikasi mulai."""
        self._supabase.table(SESSION_TABLE).select("session_id").limit(1).execute()

    # ------------------------------------------------------------------ memuat sesi

    def load_memory(self, session_id: str, mahasiswa_id: str | None = None) -> ConversationMemory:
        """Ambil memori sesi dari cache atau basis data."""
        memory = self._cache.get(session_id, owner_id=mahasiswa_id)
        if memory is not None:
            return memory

        row = self._fetch_session(session_id, "turns, mahasiswa_id")
        if row is None:
            verify_new_session_id(session_id, mahasiswa_id)
            return create_conversation_memory()

        owner_id = row.get("mahasiswa_id")
        verify_session_owner(session_owner_id=owner_id, requested_owner_id=mahasiswa_id)
        memory = create_conversation_memory(row.get("turns"))
        self._cache.put(session_id, memory, owner_id)
        self._update_last_access(session_id, owner_id)
        return memory

    def _fetch_session(self, session_id: str, columns: str) -> dict[str, Any] | None:
        """Baca satu baris sesi; None bila sesinya belum ada."""
        result = (
            self._supabase.table(SESSION_TABLE)
            .select(columns)
            .eq("session_id", session_id)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def _get_existing_owner(self, session_id: str) -> _OwnerLookup:
        """Cari pemilik sesi di cache, lalu di basis data."""
        cached_entry = self._cache.peek_entry(session_id)
        if cached_entry is not None:
            return _OwnerLookup(found=True, owner_id=cached_entry.owner_id)

        row = self._fetch_session(session_id, "mahasiswa_id")
        if row is None:
            return _OwnerLookup(found=False, owner_id=None)
        return _OwnerLookup(found=True, owner_id=row.get("mahasiswa_id"))

    def _update_last_access(self, session_id: str, owner_id: str | None) -> None:
        """Perbarui waktu akses; kegagalannya tidak mengganggu percakapan."""
        try:
            update = self._supabase.table(SESSION_TABLE).update({"last_access": _now()})
            _for_session_owner(update, session_id, owner_id).execute()
        except Exception as exc:
            logger.debug("Failed to update last_access for {}: {}", session_id, exc)

    # ------------------------------------------------------------------ menyimpan dan menghapus

    def save_memory(
        self,
        session_id: str,
        memory: ConversationMemory,
        channel: str = "telegram",
        mahasiswa_id: str | None = None,
    ) -> None:
        """Simpan memori ke basis data, lalu perbarui cache."""
        owner = self._get_existing_owner(session_id)
        if owner.found:
            verify_session_owner(owner.owner_id, mahasiswa_id)
        else:
            verify_new_session_id(session_id, mahasiswa_id)

        changes = {"turns": memory.to_dict(), "last_access": _now()}
        inserted = not owner.found and self._insert_session(
            session_id, changes, channel, mahasiswa_id
        )
        if not inserted:
            # Pemilik diperiksa lagi pada perintah tulisnya, karena data di cache bisa usang
            # bila instance lain menghapus lalu membuat ulang ID yang sama.
            update = self._supabase.table(SESSION_TABLE).update(changes)
            if not _for_session_owner(update, session_id, mahasiswa_id).execute().data:
                self._cache.remove(session_id)
                raise SessionAccessError(None, mahasiswa_id)

        self._cache.put(session_id=session_id, memory=memory, owner_id=mahasiswa_id)

    def _insert_session(
        self, session_id: str, changes: dict[str, Any], channel: str, mahasiswa_id: str | None
    ) -> bool:
        """Buat baris sesi baru; False bila ID itu keburu dibuat oleh request lain."""
        row = {"session_id": session_id, "channel": channel, **changes}
        if mahasiswa_id:
            row["mahasiswa_id"] = mahasiswa_id
        # ignore_duplicates: sesi milik akun lain tidak boleh tertimpa.
        result = (
            self._supabase.table(SESSION_TABLE)
            .upsert(row, on_conflict="session_id", ignore_duplicates=True)
            .execute()
        )
        return bool(result.data)

    def delete_session(self, session_id: str, mahasiswa_id: str | None = None) -> bool:
        """Hapus sesi milik pemohon.

        Sesi milik akun lain melempar SessionAccessError, supaya percobaannya
        tercatat sebagai pelanggaran akses dan bukan sekadar "tidak ditemukan".
        """
        owner = self._get_existing_owner(session_id)
        if not owner.found:
            return False
        verify_session_owner(session_owner_id=owner.owner_id, requested_owner_id=mahasiswa_id)

        try:
            deletion = self._supabase.table(SESSION_TABLE).delete()
            result = _for_session_owner(deletion, session_id, mahasiswa_id).execute()
        except Exception as exc:
            logger.error("Failed to delete session {}: {}", session_id, exc)
            return False
        self._cache.remove(session_id)
        return bool(result.data)

    # ------------------------------------------------------------------ riwayat dan statistik

    def list_sessions_for_user(self, mahasiswa_id: str) -> list[dict[str, Any]]:
        try:
            result = (
                self._supabase.table(SESSION_TABLE)
                .select("session_id, last_access, turns")
                .eq("mahasiswa_id", mahasiswa_id)
                .order("last_access", desc=True)
                .execute()
            )
        except Exception as exc:
            logger.error("Failed to list sessions for user {}: {}", mahasiswa_id, exc)
            return []
        return [
            {
                "session_id": row.get("session_id"),
                "title": build_session_title(ConversationMemory.serialized_turns(row.get("turns"))),
                "last_access": row.get("last_access"),
            }
            for row in result.data or []
        ]

    def get_session_details_for_user(
        self, session_id: str, mahasiswa_id: str
    ) -> dict[str, Any] | None:
        try:
            result = (
                self._supabase.table(SESSION_TABLE)
                .select("turns")
                .eq("session_id", session_id)
                .eq("mahasiswa_id", mahasiswa_id)
                .execute()
            )
        except Exception as exc:
            logger.error("Failed to get session {}: {}", session_id, exc)
            return None
        if not result.data:
            return None
        turns = ConversationMemory.serialized_turns(result.data[0].get("turns"))
        return {"messages": serialize_messages(turns)}

    def get_session_stats(self) -> dict[str, Any]:
        try:
            result = self._supabase.rpc("get_session_statistics").execute()
        except Exception as exc:
            logger.error("Failed to get session stats: {}", exc)
            return {"error": str(exc)}
        database_stats = result.data[0] if result.data else {}
        return {"storage_type": "database", **database_stats, **self._cache.stats()}

    def log_chat_interaction(self, user_id: str, username: str, question: str, answer: str) -> None:
        """Simpan ke chat_logs; kegagalannya tidak mengganggu percakapan."""
        try:
            self._supabase.table("chat_logs").insert(
                {"user_id": user_id, "username": username, "question": question, "answer": answer}
            ).execute()
        except Exception as exc:
            logger.error("Gagal menyimpan log chat untuk user {}: {}", user_id, exc)


def _now() -> str:
    """Waktu sekarang (UTC) dalam format ISO 8601."""
    return datetime.now(timezone.utc).isoformat()


def _for_session_owner(query, session_id: str, owner_id: str | None):
    """Batasi query pada satu sesi dan pemiliknya."""
    query = query.eq("session_id", session_id)
    if owner_id is None:
        return query.is_("mahasiswa_id", "null")
    return query.eq("mahasiswa_id", owner_id)
