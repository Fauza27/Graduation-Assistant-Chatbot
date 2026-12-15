"""Pembatas percobaan login admin untuk mencegah tebak-tebakan kata sandi.

Hitungannya disimpan di memori proses, jadi batasnya berlaku per instance. Berbeda dari
kuota mahasiswa yang harian, pembatas ini menghitung kegagalan dalam jendela waktu geser.
"""

import threading
import time
from dataclasses import dataclass

from loguru import logger

from src.utils.client_ip import client_ip


@dataclass(frozen=True)
class LoginAttempt:
    """Satu percobaan login."""

    timestamp: float
    success: bool


class AdminRateLimiter:
    """Kunci sementara username dan IP yang terlalu sering gagal login."""

    def __init__(
        self,
        max_attempts_per_username: int = 5,
        max_attempts_per_ip: int = 10,
        window_seconds: int = 900,  # 15 menit
        lockout_duration: int = 1800,  # 30 menit
    ):
        self.max_attempts_per_username = max_attempts_per_username
        self.max_attempts_per_ip = max_attempts_per_ip
        self.window_seconds = window_seconds
        self.lockout_duration = lockout_duration

        # Kunci kedua kamus berbentuk "user:<nama>" atau "ip:<alamat>".
        self._attempts: dict[str, list[LoginAttempt]] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def is_allowed(self, username: str, ip_address: str) -> tuple[bool, str]:
        """Kembalikan (boleh_login, alasan_bila_ditolak)."""
        user_key, ip_key = f"user:{username}", f"ip:{ip_address}"
        now = time.time()
        with self._lock:
            self._remove_expired(now)
            if user_key in self._locked_until:
                remaining = int(self._locked_until[user_key] - now)
                return False, f"Username '{username}' locked for {remaining} more seconds"
            if ip_key in self._locked_until:
                remaining = int(self._locked_until[ip_key] - now)
                return False, f"IP address locked for {remaining} more seconds"
            if self._count_failures(user_key) >= self.max_attempts_per_username:
                return False, f"Too many failed attempts for username '{username}'"
            if self._count_failures(ip_key) >= self.max_attempts_per_ip:
                return False, f"Too many failed attempts from IP {ip_address}"
            return True, ""

    def record_attempt(self, username: str, ip_address: str, success: bool) -> None:
        """Catat percobaan login; kunci username atau IP yang mencapai batas kegagalan."""
        user_key, ip_key = f"user:{username}", f"ip:{ip_address}"
        now = time.time()
        with self._lock:
            self._remove_expired(now)
            for key in (user_key, ip_key):
                self._attempts.setdefault(key, []).append(LoginAttempt(now, success))

            if success:
                # Login berhasil menghapus kegagalan username itu dan membuka kuncinya.
                self._attempts[user_key] = [a for a in self._attempts[user_key] if a.success]
                self._locked_until.pop(user_key, None)
                self._locked_until.pop(ip_key, None)
                logger.info("Admin login successful: {} from {}", username, ip_address)
                return

            logger.warning("Admin login failed: {} from {}", username, ip_address)
            for key, limit in (
                (user_key, self.max_attempts_per_username),
                (ip_key, self.max_attempts_per_ip),
            ):
                if self._count_failures(key) >= limit:
                    self._locked_until[key] = now + self.lockout_duration
                    logger.warning("Admin login {} locked for {}s", key, self.lockout_duration)

    def get_stats(self) -> dict[str, object]:
        """Statistik pembatas untuk endpoint admin."""
        now = time.time()
        with self._lock:
            self._remove_expired(now)
            by_username = [v for key, v in self._attempts.items() if key.startswith("user:")]
            return {
                "active_lockouts": {
                    key: int(until - now) for key, until in self._locked_until.items()
                },
                "tracked_usernames": len(by_username),
                "tracked_ips": len(self._attempts) - len(by_username),
                "total_recent_attempts": sum(len(attempts) for attempts in by_username),
            }

    def _count_failures(self, key: str) -> int:
        """Jumlah percobaan gagal yang masih dalam jendela waktu untuk satu kunci."""
        return sum(not attempt.success for attempt in self._attempts.get(key, ()))

    def _remove_expired(self, now: float) -> None:
        """Buang percobaan di luar jendela waktu dan kunci yang sudah berakhir."""
        cutoff = now - self.window_seconds
        recent = {
            key: [attempt for attempt in attempts if attempt.timestamp > cutoff]
            for key, attempts in self._attempts.items()
        }
        self._attempts = {key: attempts for key, attempts in recent.items() if attempts}
        self._locked_until = {
            key: until for key, until in self._locked_until.items() if until > now
        }


_admin_rate_limiter = AdminRateLimiter()


def check_admin_login_allowed(username: str, request) -> tuple[bool, str]:
    """Kembalikan (boleh_login, alasan_bila_ditolak) untuk request login ini."""
    return _admin_rate_limiter.is_allowed(username, client_ip(request))


def record_admin_login_attempt(username: str, request, success: bool) -> None:
    """Catat hasil satu percobaan login admin."""
    _admin_rate_limiter.record_attempt(username, client_ip(request), success)


def get_admin_rate_limiter_stats() -> dict[str, object]:
    """Statistik pembatas percobaan login admin."""
    return _admin_rate_limiter.get_stats()
