"""Login mahasiswa dengan Google, profil, dan perpanjangan sesi login."""

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request, Response
from loguru import logger
from pydantic import BaseModel

from config.settings import get_settings
from src.auth.access import require_access_token
from src.auth.google_oauth import EmailNotVerifiedError, verify_google_id_token
from src.auth.jwt_utils import create_access_token
from src.auth.refresh_tokens import (
    RefreshTokenService,
    revoke_refresh_cookie,
    rotate_refresh_cookie,
    set_refresh_cookie,
)
from src.database import get_supabase_client

settings = get_settings()
supabase = get_supabase_client()

router = APIRouter(prefix="/auth", tags=["Auth"])


class GoogleAuthRequest(BaseModel):
    """Badan permintaan login Google: ID token dari sisi klien."""

    id_token: str


@router.post("/google/verify")
def verify_google_auth(request: GoogleAuthRequest, response: Response):
    """Periksa ID token Google, simpan akun mahasiswa, lalu berikan token akses aplikasi."""
    try:
        profile = verify_google_id_token(request.id_token)
        if not profile.get("sub") or not profile.get("email"):
            raise HTTPException(status_code=400, detail="Invalid Google profile data")
        mahasiswa_id = _save_account(profile)

        payload = {
            "sub": str(mahasiswa_id),
            "name": profile.get("name"),
            "email": profile["email"],
            "role": "mahasiswa",
        }
        if settings.ENABLE_REFRESH_TOKENS:
            set_refresh_cookie(response, RefreshTokenService(supabase).issue(payload))
        return {
            **_access_token_response(payload),
            "mahasiswa_id": mahasiswa_id,
            "name": profile.get("name"),
            "avatar": profile.get("picture"),
        }
    except HTTPException:
        raise
    except EmailNotVerifiedError as exc:
        logger.warning("Google OAuth failed - email not verified")
        raise HTTPException(
            status_code=403,
            detail="Email address must be verified by Google before accessing the system. Please check your email and verify your Google account.",
        ) from exc
    except ValueError as exc:
        logger.warning("Google token verification failed: {}", exc)
        raise HTTPException(status_code=401, detail="Invalid Google token") from exc
    except Exception as exc:
        logger.error("Error during Google authentication: {}", exc)
        raise HTTPException(
            status_code=500, detail="Internal server error during authentication"
        ) from exc


def _save_account(profile: dict[str, Any]) -> Any:
    """Buat atau perbarui akun mahasiswa berdasarkan google_sub; kembalikan mahasiswa_id."""
    account = {
        "google_sub": profile["sub"],
        "email": profile["email"],
        "nama": profile.get("name"),
        "avatar_url": profile.get("picture"),
    }
    result = (
        supabase.table(settings.table_mahasiswa_accounts)
        .upsert(account, on_conflict="google_sub")
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to save user data")
    return result.data[0].get("mahasiswa_id")


def _access_token_response(payload: dict[str, Any]) -> dict[str, Any]:
    """Bungkus token akses JWT beserta jenis dan masa berlakunya."""
    return {
        "access_token": create_access_token(payload),
        "token_type": "bearer",
        "expires_in": settings.JWT_EXPIRATION_MINUTES * 60,
    }


@router.get("/me")
def get_current_user(authorization: str | None = Header(None)):
    """Profil mahasiswa yang sedang login."""
    payload = require_access_token(
        authorization,
        "mahasiswa",
        missing_detail="Missing or invalid Authorization header",
        role_detail="Forbidden: mahasiswa role required, got {role}",
    )
    mahasiswa_id = payload.get("sub")
    if not mahasiswa_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    try:
        result = (
            supabase.table(settings.table_mahasiswa_accounts)
            .select("*")
            .eq("mahasiswa_id", mahasiswa_id)
            .single()
            .execute()
        )
        return result.data
    except Exception as exc:
        # Basis data terganggu: pakai data yang ada di token.
        logger.error("Failed to fetch user profile: {}", exc)
        return {
            "mahasiswa_id": mahasiswa_id,
            "nama": payload.get("name"),
            "email": payload.get("email"),
            "role": payload.get("role"),
        }


@router.post("/refresh")
def refresh_access_token(request: Request, response: Response):
    """Perpanjang sesi login memakai refresh token pada cookie HttpOnly."""
    return _access_token_response(
        rotate_refresh_cookie(request, response, supabase, role="mahasiswa")
    )


@router.post("/logout")
def logout(request: Request, response: Response):
    """Cabut refresh token dan hapus cookienya."""
    revoke_refresh_cookie(request, response, supabase, role="mahasiswa")
    return {"message": "Logout sukses"}
