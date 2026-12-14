"""Endpoint untuk mendaftar, membaca, dan menghapus sesi percakapan milik mahasiswa."""

from fastapi import APIRouter, Depends, Header, HTTPException
from loguru import logger

from src.auth.access import require_access_token
from src.services.ai_services import get_session_store_strategy

router = APIRouter(prefix="/sessions", tags=["Sessions"])


def get_current_mahasiswa_id(authorization: str | None = Header(None)) -> str:
    """Dependency FastAPI: ID mahasiswa yang sedang login."""
    payload = require_access_token(
        authorization,
        "mahasiswa",
        missing_detail="Missing or invalid token",
        role_detail="Forbidden: Mahasiswa role required, got {role}",
    )
    if not payload.get("sub"):
        raise HTTPException(status_code=400, detail="Invalid token payload")
    return str(payload["sub"])


@router.get("/")
def get_sessions(mahasiswa_id: str = Depends(get_current_mahasiswa_id)):
    """Get all conversation sessions for the current user."""
    try:
        sessions = get_session_store_strategy().list_sessions_for_user(mahasiswa_id)
        return {"ok": True, "sessions": sessions}

    except Exception as exc:
        logger.exception("Error fetching sessions for user {}", mahasiswa_id)
        raise HTTPException(status_code=500, detail="Failed to fetch sessions") from exc


@router.get("/{session_id}")
def get_session_details(session_id: str, mahasiswa_id: str = Depends(get_current_mahasiswa_id)):
    """Get details of a specific conversation session."""
    try:
        session_details = get_session_store_strategy().get_session_details_for_user(
            session_id=session_id, mahasiswa_id=mahasiswa_id
        )

        if session_details is None:
            raise HTTPException(status_code=404, detail="Session not found or forbidden")

        return {"ok": True, **session_details}

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error fetching session {}", session_id)
        raise HTTPException(status_code=500, detail="Failed to fetch session details") from exc


@router.delete("/{session_id}")
def delete_session(session_id: str, mahasiswa_id: str = Depends(get_current_mahasiswa_id)):
    """Delete a specific conversation session."""
    deleted = get_session_store_strategy().delete_session(
        session_id=session_id, mahasiswa_id=mahasiswa_id
    )

    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found or forbidden")

    return {"ok": True, "message": "Session deleted successfully"}
