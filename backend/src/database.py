"""Satu klien Supabase untuk seluruh aplikasi.

Semua modul memakai klien yang sama, sehingga koneksi tidak dibuka ulang
pada setiap permintaan dan cara membuatnya hanya ditulis di sini.
"""

from functools import lru_cache

from supabase import Client, create_client

from config.settings import get_settings


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    """Klien Supabase bersama (dibuat sekali lalu dipakai ulang)."""
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_key)
