"""
Unit tests for backend/src/services/quota_service.py.
"""

from unittest.mock import Mock, patch

import pytest

from src.monitoring.errors import SupabaseServiceError
from src.services.quota_service import (
    check_and_update_quota,
    _get_current_date,
)


class TestQuotaService:

    @pytest.mark.parametrize("outcome", [None, [{"allowed": "false"}], RuntimeError("DB down")])
    @patch("src.services.quota_service._get_supabase_client")
    def test_website_quota_cannot_allow_requests_when_check_fails(self, mock_get_client, outcome):
        execute = mock_get_client.return_value.rpc.return_value.execute
        if isinstance(outcome, Exception):
            execute.side_effect = outcome
        else:
            execute.return_value.data = outcome

        with pytest.raises(SupabaseServiceError):
            check_and_update_quota("mhs-web", daily_limit=25, allow_on_failure=False)

    def test_get_current_date_format(self):
        """Pastikan tanggal diformat YYYY-MM-DD dan sesuai timezone."""
        date_str = _get_current_date()
        assert len(date_str) == 10
        assert date_str[4] == "-" and date_str[7] == "-"
        # Bagian tahun, bulan, hari adalah digit
        parts = date_str.split("-")
        assert len(parts) == 3
        assert all(p.isdigit() for p in parts)

    @patch("src.services.quota_service._get_supabase_client")
    def test_check_quota_allowed(self, mock_get_client):
        """RPC mengembalikan True -> user diizinkan dan kuota terpotong."""
        mock_client = Mock()
        mock_rpc = Mock()
        mock_rpc.execute.return_value = Mock(data=True)
        mock_client.rpc.return_value = mock_rpc
        mock_get_client.return_value = mock_client

        result = check_and_update_quota("mhs-01", daily_limit=50)
        assert result is True
        mock_client.rpc.assert_called_once()
        args = mock_client.rpc.call_args[0]
        params = mock_client.rpc.call_args[0][1]
        assert args[0] == "increment_quota_if_under_limit"
        assert params["p_user_id"] == "mhs-01"
        assert params["p_daily_limit"] == 50

    @patch("src.services.quota_service._get_supabase_client")
    def test_check_quota_reached_limit(self, mock_get_client):
        """RPC mengembalikan False -> kuota harian user telah habis."""
        mock_client = Mock()
        mock_rpc = Mock()
        mock_rpc.execute.return_value = Mock(data=False)
        mock_client.rpc.return_value = mock_rpc
        mock_get_client.return_value = mock_client

        result = check_and_update_quota("mhs-02", daily_limit=100)
        assert result is False

    @patch("src.services.quota_service._get_supabase_client")
    def test_check_quota_unexpected_data_fails_open(self, mock_get_client):
        """RPC mengembalikan None atau bukan boolean -> fail-open (True)."""
        mock_client = Mock()
        mock_rpc = Mock()
        mock_rpc.execute.return_value = Mock(data=None)
        mock_client.rpc.return_value = mock_rpc
        mock_get_client.return_value = mock_client

        # RPC mengembalikan None (misal schema return berubah / RPC bug)
        result = check_and_update_quota("mhs-03")
        assert result is True

    @patch("src.services.quota_service._get_supabase_client")
    def test_check_quota_db_exception_fails_open(self, mock_get_client):
        """Database error / koneksi putus -> fail-open (True)."""
        mock_client = Mock()
        mock_client.rpc.side_effect = RuntimeError("Supabase connection timeout")
        mock_get_client.return_value = mock_client

        result = check_and_update_quota("mhs-04")
        assert result is True

    @patch("src.services.quota_service._get_supabase_client")
    def test_check_quota_uses_settings_default_when_limit_none(self, mock_get_client):
        """Telegram bot memanggil tanpa daily_limit -> memakai settings.RATE_LIMIT_REQUESTS."""
        mock_client = Mock()
        mock_rpc = Mock()
        mock_rpc.execute.return_value = Mock(data=True)
        mock_client.rpc.return_value = mock_rpc
        mock_get_client.return_value = mock_client

        result = check_and_update_quota("user_telegram_123")
        assert result is True
        params = mock_client.rpc.call_args[0][1]
        assert params["p_daily_limit"] == 100  # Default di settings
