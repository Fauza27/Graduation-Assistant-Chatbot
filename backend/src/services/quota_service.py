"""Kuota pertanyaan harian per pengguna."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from loguru import logger

from config.settings import get_settings
from src.database import get_supabase_client as _get_supabase_client
from src.monitoring.errors import SupabaseServiceError


def check_and_update_quota(
    user_id: str, daily_limit: int | None = None, *, allow_on_failure: bool = True
) -> bool:
    """Tambah hitungan kuota hari ini dan periksa batasnya dalam satu fungsi basis data.

    Args:
        user_id: mahasiswa_id atau user_id Telegram.
        daily_limit: batas harian; bawaan RATE_LIMIT_REQUESTS.
        allow_on_failure: True berarti pertanyaan tetap diizinkan saat kuota tidak bisa
            diperiksa (Telegram); False berarti melempar SupabaseServiceError (website).

    Returns:
        True bila pengguna masih di bawah batas, False bila kuotanya habis.
    """
    limit = daily_limit if daily_limit is not None else get_settings().RATE_LIMIT_REQUESTS
    parameters = {"p_user_id": str(user_id), "p_date": _get_current_date(), "p_daily_limit": limit}
    try:
        response = (
            _get_supabase_client().rpc("increment_quota_if_under_limit", parameters).execute()
        )
        # Fungsi basis data mengembalikan BOOLEAN; nilai lain dianggap kegagalan.
        if not isinstance(response.data, bool):
            raise ValueError("Invalid quota RPC response")
        return response.data
    except Exception as exc:
        logger.error("[quota] Daily quota check failed ({})", type(exc).__name__)
        if not allow_on_failure:
            raise SupabaseServiceError("Kuota harian tidak dapat diperiksa") from exc
        return True


def _get_current_date() -> str:
    """Tanggal hari ini (YYYY-MM-DD) menurut zona waktu aplikasi."""
    return datetime.now(ZoneInfo(get_settings().TIMEZONE)).strftime("%Y-%m-%d")
