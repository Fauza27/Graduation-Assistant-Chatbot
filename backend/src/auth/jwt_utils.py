"""Pembuatan dan pembacaan token akses JWT aplikasi."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import HTTPException

from config.settings import get_settings

settings = get_settings()


def create_access_token(data: dict) -> str:
    """Buat token akses JWT yang berisi `data` dan masa berlakunya."""
    issued_at = datetime.now(timezone.utc)
    claims = {
        **data,
        "exp": issued_at + timedelta(minutes=settings.JWT_EXPIRATION_MINUTES),
        "iat": issued_at,
        "jti": str(uuid.uuid4()),
        "type": "access",
    }
    return jwt.encode(claims, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_access_token(token: str) -> dict[str, Any]:
    """Kembalikan isi token; HTTP 401 bila tidak sah atau kedaluwarsa."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            leeway=settings.JWT_CLOCK_SKEW_SECONDS,
        )
        if payload.get("type") != "access":
            raise jwt.InvalidTokenError("Unexpected token type")
        return payload
    except jwt.PyJWTError as exc:
        is_expired = isinstance(exc, jwt.ExpiredSignatureError)
        raise HTTPException(
            status_code=401,
            detail="Token has expired" if is_expired else "Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
