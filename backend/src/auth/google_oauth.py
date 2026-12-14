"""Verifikasi ID token Google Sign-In untuk login mahasiswa."""

from typing import Any

from google.auth.transport import requests
from google.oauth2 import id_token

from config.settings import get_settings

settings = get_settings()


class EmailNotVerifiedError(ValueError):
    """Token Google sah, tetapi emailnya belum diverifikasi."""


def verify_google_id_token(token_string: str) -> dict[str, Any]:
    """Periksa ID token dari Google Identity Services dan kembalikan profilnya.

    Raises:
        EmailNotVerifiedError: email akun Google belum diverifikasi.
        ValueError: token tidak sah, kedaluwarsa, atau bukan untuk client ID aplikasi ini.
    """
    profile = id_token.verify_oauth2_token(
        token_string, requests.Request(), settings.GOOGLE_CLIENT_ID
    )
    if not profile.get("email_verified"):
        raise EmailNotVerifiedError("Email not verified by Google")
    return profile
