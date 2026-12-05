"""
Shared quota management service for daily rate limiting.
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo
from loguru import logger
from supabase import Client, create_client

from config.settings import get_settings
from src.monitoring.errors import SupabaseServiceError


@lru_cache(maxsize=1)
def _get_supabase_client() -> Client:
    """Reuse single Supabase client instance across requests."""
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_key)


def _get_current_date() -> str:
    """Mengembalikan tanggal hari ini sesuai zona waktu aplikasi (WITA / Asia/Makassar)."""
    settings = get_settings()
    tz_name = getattr(settings, "TIMEZONE", "Asia/Makassar")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Makassar")
    return datetime.now(tz).strftime("%Y-%m-%d")


def check_and_update_quota(
    user_id: str,
    daily_limit: int | None = None,
    *,
    allow_on_failure: bool = True,
) -> bool:
    """
    Atomically increment quota and check daily limit via RPC.

    Args:
        user_id: Unique user identifier (mahasiswa_id or telegram user_id)
        daily_limit: Optional daily limit override (uses settings default if None)
        allow_on_failure: Preserve fallback behavior for callers that permit it.

    Returns:
        True if user is still under the daily limit and quota was incremented.
        False if user has reached the limit.
        
    Raises SupabaseServiceError when the quota is unavailable and
    allow_on_failure is False.
    """
    today = _get_current_date()
    settings = get_settings()
    
    # Use provided limit or fall back to settings
    limit = daily_limit if daily_limit is not None else settings.RATE_LIMIT_REQUESTS

    try:
        supabase = _get_supabase_client()
        response = supabase.rpc(
            "increment_quota_if_under_limit",
            {
                "p_user_id": str(user_id),
                "p_date": today,
                "p_daily_limit": limit,
            },
        ).execute()

        # RPC mengembalikan BOOLEAN (lihat scripts/supabase_migration_quota_rpc.sql).
        if isinstance(response.data, bool):
            return response.data
        raise ValueError("Invalid quota RPC response")
    except Exception as exc:
        logger.error("[quota] Daily quota check failed ({})", type(exc).__name__)
        if not allow_on_failure:
            raise SupabaseServiceError("Kuota harian tidak dapat diperiksa") from exc
        return True
