"""API admin: login, pohon panduan, dan penyuntingan potongan dokumen (chunk)."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, ValidationInfo, field_validator
from supabase import Client

from config.settings import get_settings
from src.admin import chunk_editor, chunk_mutations
from src.admin.auth import (
    ResourceNotFoundError,
    authenticate_admin,
    get_current_admin,
    issue_admin_token,
)
from src.admin.chunk_mutations import ChunkConflictError
from src.auth.refresh_tokens import (
    RefreshTokenService,
    revoke_refresh_cookie,
    rotate_refresh_cookie,
    set_refresh_cookie,
)
from src.database import get_supabase_client
from src.services.admin_quota_service import (
    check_admin_login_allowed,
    get_admin_rate_limiter_stats,
    record_admin_login_attempt,
)

router = APIRouter(prefix="/admin", tags=["Admin"])


class AdminLoginRequest(BaseModel):
    """Badan permintaan login admin."""

    username: str
    password: str
    remember_me: bool = False


class AdminLoginResponse(BaseModel):
    """Balasan login admin berisi token akses dan data admin."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    admin: dict


class ChunkSaveRequest(BaseModel):
    """Badan permintaan untuk menyimpan perubahan satu chunk."""

    title: str | None = Field(
        None, max_length=500, description="Judul chunk (maksimal 500 karakter)"
    )
    pages: str | None = Field(
        None,
        max_length=200,
        description="Halaman dalam format string, contoh: '1,2,3' atau '12-13'",
    )
    content: str | None = Field(
        None,
        max_length=50000,
        description="Konten chunk (maksimal 50000 karakter untuk kompatibilitas embedding model)",
    )

    @field_validator("title", "pages", "content")
    @classmethod
    def reject_blank(cls, value: str | None, info: ValidationInfo) -> str | None:
        """Tolak field yang hanya berisi spasi; sisanya dipangkas spasinya."""
        if value is None:
            return None
        if not value.strip():
            raise ValueError(f"{info.field_name.capitalize()} tidak boleh kosong jika diisi")
        return value.strip()

    @field_validator("content")
    @classmethod
    def limit_content_tokens(cls, value: str | None) -> str | None:
        """Batasi panjang konten agar tetap muat di model embedding."""
        # Perkiraan kasar: 1 token sekitar 4 karakter; model embedding menerima sekitar 8000 token.
        estimated_tokens = len(value or "") / 4
        if estimated_tokens > 8000:
            raise ValueError(
                f"Content terlalu panjang (~{int(estimated_tokens)} tokens estimasi). "
                "Maksimal ~8000 tokens untuk kompatibilitas dengan embedding model. "
                "Pertimbangkan untuk memecah content menjadi beberapa chunk."
            )
        return value


class ChunkSaveResponse(BaseModel):
    """Balasan setelah chunk disimpan, menandai apakah isinya berubah."""

    child_id: str
    embedding_status: str
    content_changed: bool
    message: str


class ReembedTriggerResponse(BaseModel):
    """Balasan setelah proses re-embed satu chunk dimulai."""

    log_id: str
    child_id: str
    status: str
    message: str


class ParentInfo(BaseModel):
    """Ringkasan parent chunk pada detail chunk."""

    parent_id: str
    title: str


class ChunkDetailResponse(BaseModel):
    """Detail satu child chunk beserta info parent-nya."""

    id: str
    title: str
    pages: str | None = None  # Serialized from TEXT[] to "page1, page2"
    content: str
    embedding_status: str
    reembedded_at: datetime | None = None
    parent: ParentInfo | None = None
    section: str | None = None
    domain: str | None = None
    source: str | None = None


class DeleteResponse(BaseModel):
    """Balasan setelah chunk dihapus, menandai apakah parent ikut terhapus."""

    deleted: bool = True
    parent_deleted: bool
    message: str


class ChunkEditStatusResponse(BaseModel):
    """Status penyuntingan dan re-embed terakhir sebuah chunk."""

    status: str
    error_message: str | None = None
    edited_at: datetime
    reembedded_at: datetime | None = None


def get_supabase() -> Client:
    """Dependency FastAPI: klien Supabase."""
    return get_supabase_client()


@contextmanager
def chunk_errors_as_http() -> Iterator[None]:
    """Ubah error dari chunk_editor menjadi kode HTTP."""
    try:
        yield
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ChunkConflictError as exc:
        # Chunk sedang diproses atau baru saja diubah oleh admin lain.
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/login", response_model=AdminLoginResponse)
def login_admin(
    req: AdminLoginRequest,
    request: Request,
    response: Response,
    supabase: Client = Depends(get_supabase),
):
    """Masuk sebagai admin; batasi percobaan berulang, lalu terbitkan token akses."""
    allowed, reason = check_admin_login_allowed(req.username, request)
    if not allowed:
        # Percobaan yang ditolak tetap dihitung sebagai kegagalan.
        record_admin_login_attempt(req.username, request, success=False)
        raise HTTPException(status_code=429, detail=f"Rate limit exceeded: {reason}")

    admin = authenticate_admin(req.username, req.password, supabase)
    record_admin_login_attempt(req.username, request, success=admin is not None)
    if admin is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    settings = get_settings()
    if settings.ENABLE_REFRESH_TOKENS:
        refresh_token = RefreshTokenService(supabase).issue(
            {
                "sub": str(admin["admin_id"]),
                "username": admin["username"],
                "role": "admin",
                "persistent": req.remember_me,
            }
        )
        set_refresh_cookie(response, refresh_token, role="admin", persistent=req.remember_me)
    return AdminLoginResponse(
        access_token=issue_admin_token(admin),
        expires_in=settings.JWT_EXPIRATION_MINUTES * 60,
        admin=admin,
    )


@router.post("/logout")
def logout_admin(request: Request, response: Response, supabase: Client = Depends(get_supabase)):
    """Cabut refresh token admin dan hapus cookienya."""
    revoke_refresh_cookie(request, response, supabase, role="admin")
    return {"message": "Logged out successfully"}


@router.post("/refresh")
def refresh_admin_token(
    request: Request, response: Response, supabase: Client = Depends(get_supabase)
):
    """Perpanjang sesi login admin memakai refresh token pada cookie."""
    payload = rotate_refresh_cookie(request, response, supabase, role="admin")
    return {
        "access_token": issue_admin_token(
            {"admin_id": payload["sub"], "username": payload["username"]}
        ),
        "token_type": "bearer",
        "expires_in": get_settings().JWT_EXPIRATION_MINUTES * 60,
    }


@router.get("/documents", dependencies=[Depends(get_current_admin)])
def get_knowledge_tree(supabase: Client = Depends(get_supabase)):
    """Pohon panduan: dokumen, bab, parent, hingga child chunk."""
    return chunk_editor.list_knowledge_tree(supabase)


@router.get(
    "/chunks/{child_id}",
    response_model=ChunkDetailResponse,
    dependencies=[Depends(get_current_admin)],
)
def get_chunk(child_id: str, supabase: Client = Depends(get_supabase)):
    """Detail satu child chunk berdasarkan id-nya."""
    with chunk_errors_as_http():
        return chunk_editor.get_chunk_detail(child_id, supabase)


@router.put("/chunks/{child_id}", response_model=ChunkSaveResponse)
def save_chunk(
    child_id: str,
    req: ChunkSaveRequest,
    admin: dict = Depends(get_current_admin),
    supabase: Client = Depends(get_supabase),
):
    """Simpan perubahan judul, halaman, atau isi sebuah chunk."""
    with chunk_errors_as_http():
        return chunk_mutations.save_chunk(
            child_id, admin["sub"], supabase, req.title, req.pages, req.content
        )


@router.post("/chunks/{child_id}/reembed", response_model=ReembedTriggerResponse)
def trigger_reembed_chunk(
    child_id: str,
    background_tasks: BackgroundTasks,
    admin: dict = Depends(get_current_admin),
    supabase: Client = Depends(get_supabase),
):
    """Mulai proses re-embed sebuah chunk di latar belakang."""
    with chunk_errors_as_http():
        draft = chunk_mutations.trigger_reembed(child_id, admin["sub"], supabase)
    background_tasks.add_task(
        chunk_mutations.process_chunk_reembed,
        draft["log_id"],
        child_id,
        draft["new_content"],
        supabase,
    )
    return ReembedTriggerResponse(
        log_id=draft["log_id"],
        child_id=child_id,
        status="processing",
        message="Proses re-embed berjalan. Cek progres via GET /chunks/{child_id}/edit-status.",
    )


@router.delete(
    "/chunks/{child_id}", response_model=DeleteResponse, dependencies=[Depends(get_current_admin)]
)
def delete_chunk_endpoint(child_id: str, supabase: Client = Depends(get_supabase)):
    """Hapus sebuah child chunk; parent ikut terhapus bila sudah tidak punya child."""
    with chunk_errors_as_http():
        parent_deleted = chunk_mutations.delete_chunk(child_id, supabase)["parent_deleted"]
    message = "Chunk berhasil dihapus."
    if parent_deleted:
        message += " Parent chunk ini ikut terhapus otomatis karena sudah tidak punya child lagi."
    return DeleteResponse(parent_deleted=parent_deleted, message=message)


@router.get(
    "/chunks/{child_id}/edit-status",
    response_model=ChunkEditStatusResponse,
    dependencies=[Depends(get_current_admin)],
)
def get_chunk_edit_status(child_id: str, supabase: Client = Depends(get_supabase)):
    """Status penyuntingan dan re-embed terakhir sebuah chunk."""
    status = chunk_editor.get_edit_status(child_id, supabase)
    if status is None:
        raise HTTPException(status_code=404, detail="No edit history found for this chunk")
    return status


@router.get("/rate-limiter-stats", dependencies=[Depends(get_current_admin)])
def get_rate_limiter_stats():
    """Statistik pembatas percobaan login admin."""
    return {
        "rate_limiter": get_admin_rate_limiter_stats(),
        "message": "Current admin authentication rate limiter status",
    }
