"""Pemeriksaan header `Authorization: Bearer <token>` untuk semua endpoint yang perlu login."""

from typing import Any

from fastapi import HTTPException

from src.auth.jwt_utils import verify_access_token


def require_access_token(
    authorization: str | None, role: str, *, missing_detail: str, role_detail: str
) -> dict[str, Any]:
    """Kembalikan isi token bila tokennya sah dan rolenya sesuai.

    Args:
        missing_detail: pesan 401 bila headernya tidak ada atau bukan Bearer.
        role_detail: pesan 403 bila rolenya lain; `{role}` diganti role pada token.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail=missing_detail)
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty token")

    payload = verify_access_token(token)
    if payload.get("role") != role:
        raise HTTPException(status_code=403, detail=role_detail.format(role=payload.get("role")))
    return payload
