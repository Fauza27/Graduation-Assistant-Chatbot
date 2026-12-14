"""Penerbitan, pemutaran, dan pencabutan refresh token buram beserta cookienya."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Request, Response
from loguru import logger
from supabase import Client

from config.settings import get_settings
from src.security.browser_origin import require_trusted_origin


class InvalidRefreshTokenError(ValueError):
    """Refresh token tidak ada, kedaluwarsa, atau sudah dipakai."""


@dataclass(frozen=True)
class RotatedRefreshToken:
    """Hasil pemutaran: token baru dan payload pemiliknya."""

    token: str
    payload: dict[str, Any]


class RefreshTokenService:
    """Simpan hanya hash token; pemutaran dilakukan atomik lewat RPC basis data."""

    def __init__(self, supabase: Client):
        self._supabase = supabase
        self._settings = get_settings()

    def issue(self, payload: dict[str, Any]) -> str:
        """Terbitkan refresh token baru, simpan hash-nya, kembalikan token mentahnya."""
        token = _new_token()
        self._supabase.table("auth_refresh_tokens").insert(
            {
                "token_hash": _hash_token(token),
                "subject_id": str(payload["sub"]),
                "role": str(payload["role"]),
                "family_id": str(uuid.uuid4()),
                "token_payload": payload,
                "expires_at": self._new_expiry(),
            }
        ).execute()
        return token

    def _new_expiry(self) -> str:
        """Waktu kedaluwarsa refresh token berikutnya dalam format ISO 8601."""
        lifetime = timedelta(days=self._settings.REFRESH_TOKEN_EXPIRATION_DAYS)
        return (datetime.now(timezone.utc) + lifetime).isoformat()

    def rotate(self, token: str) -> RotatedRefreshToken:
        """Tukar token lama dengan yang baru; token yang dipakai ulang mencabut seluruh keluarganya."""
        current_hash = _hash_token(token)
        result = (
            self._supabase.table("auth_refresh_tokens")
            .select("subject_id,role,family_id,token_payload,expires_at,revoked_at")
            .eq("token_hash", current_hash)
            .limit(1)
            .execute()
        )
        if not result.data:
            raise InvalidRefreshTokenError("Refresh token tidak valid")

        row = result.data[0]
        expires_at = datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00"))
        if row.get("revoked_at"):
            self._supabase.rpc(
                "revoke_refresh_token_family", {"p_family_id": row["family_id"]}
            ).execute()
            raise InvalidRefreshTokenError("Refresh token sudah digunakan")
        if expires_at <= datetime.now(timezone.utc):
            raise InvalidRefreshTokenError("Refresh token kedaluwarsa atau sudah digunakan")

        payload = {
            **(row.get("token_payload") or {}),
            "sub": str(row["subject_id"]),
            "role": str(row["role"]),
        }

        replacement = _new_token()
        rotated = self._supabase.rpc(
            "rotate_refresh_token",
            {
                "p_current_hash": current_hash,
                "p_new_hash": _hash_token(replacement),
                "p_subject_id": payload["sub"],
                "p_role": payload["role"],
                "p_family_id": row["family_id"],
                "p_token_payload": payload,
                "p_expires_at": self._new_expiry(),
            },
        ).execute()
        if not rotated.data:
            raise InvalidRefreshTokenError("Refresh token sudah digunakan")

        return RotatedRefreshToken(token=replacement, payload=payload)

    def revoke(self, token: str) -> None:
        """Cabut satu refresh token; kegagalan dicatat, bukan dilempar, agar logout tetap jalan."""
        try:
            self._supabase.rpc(
                "revoke_refresh_token", {"p_token_hash": _hash_token(token)}
            ).execute()
        except Exception as exc:
            # Logout tetap menghapus cookie di client. Kegagalan server dicatat
            # agar operator dapat menindaklanjuti tanpa membocorkan token.
            logger.warning("Gagal mencabut refresh token: {}", type(exc).__name__)


def rotate_refresh_cookie(
    request: Request, response: Response, supabase: Client, role: str
) -> dict[str, Any]:
    """Tukar refresh token pada cookie dengan yang baru; kembalikan data pemiliknya."""
    if not get_settings().ENABLE_REFRESH_TOKENS:
        raise HTTPException(status_code=503, detail="Refresh token belum diaktifkan")
    require_trusted_origin(request)
    token = request.cookies.get(refresh_cookie_name(role))
    if not token:
        raise HTTPException(status_code=401, detail="Refresh token tidak ditemukan")

    try:
        rotated = RefreshTokenService(supabase).rotate(token)
        if rotated.payload["role"] != role:
            raise InvalidRefreshTokenError("Refresh token tidak sesuai channel")
    except InvalidRefreshTokenError as exc:
        clear_refresh_cookie(response, role)
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Refresh token gagal: {}", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Layanan autentikasi tidak tersedia") from exc

    # Hanya login admin tanpa "ingat saya" yang memakai cookie sementara.
    persistent = bool(rotated.payload.get("persistent", True))
    set_refresh_cookie(response, rotated.token, role, persistent=persistent)
    return rotated.payload


def revoke_refresh_cookie(
    request: Request, response: Response, supabase: Client, role: str
) -> None:
    """Cabut refresh token saat logout dan hapus cookienya."""
    require_trusted_origin(request)
    token = request.cookies.get(refresh_cookie_name(role))
    if token and get_settings().ENABLE_REFRESH_TOKENS:
        RefreshTokenService(supabase).revoke(token)
    clear_refresh_cookie(response, role)


def set_refresh_cookie(
    response: Response, token: str, role: str = "mahasiswa", *, persistent: bool = True
) -> None:
    """Pasang refresh token sebagai cookie HttpOnly; tanpa persistent menjadi cookie sesi."""
    settings = get_settings()
    max_age = settings.REFRESH_TOKEN_EXPIRATION_DAYS * 24 * 60 * 60 if persistent else None
    response.set_cookie(
        key=refresh_cookie_name(role),
        value=token,
        max_age=max_age,
        httponly=True,
        secure=settings.is_production(),
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        domain=settings.REFRESH_COOKIE_DOMAIN,
        path="/api",
    )


def clear_refresh_cookie(response: Response, role: str = "mahasiswa") -> None:
    """Hapus cookie refresh token."""
    settings = get_settings()
    response.delete_cookie(
        key=refresh_cookie_name(role),
        httponly=True,
        secure=settings.is_production(),
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        domain=settings.REFRESH_COOKIE_DOMAIN,
        path="/api",
    )


def refresh_cookie_name(role: str = "mahasiswa") -> str:
    """Nama cookie refresh token sesuai peran (admin atau mahasiswa)."""
    settings = get_settings()
    return settings.ADMIN_REFRESH_COOKIE_NAME if role == "admin" else settings.REFRESH_COOKIE_NAME


def _hash_token(token: str) -> str:
    """Hash SHA-256 token; hanya hash yang disimpan, bukan tokennya."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_token() -> str:
    """Buat token acak buram yang aman secara kriptografis."""
    return secrets.token_urlsafe(48)
