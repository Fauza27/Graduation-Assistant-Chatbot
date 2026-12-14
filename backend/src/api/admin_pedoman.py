"""Endpoint admin untuk mengelola versi pedoman: impor, pratinjau, aktifkan, hapus.

Parsing PDF dilakukan worker terpisah (``backend/pedoman_worker``, dijalankan
sebagai Cloud Run Job). Endpoint impor di sini menerima keluaran JSON worker,
menyimpannya sebagai satu versi 'ready' untuk ditinjau admin, lalu diaktifkan.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from supabase import Client

from src.admin import pedoman_versions
from src.admin.auth import ResourceNotFoundError, get_current_admin
from src.api.admin import get_supabase

router = APIRouter(
    prefix="/admin/pedoman", tags=["Admin Pedoman"], dependencies=[Depends(get_current_admin)]
)


class ParentIn(BaseModel):
    """Satu parent chunk dari keluaran worker."""

    parent_id: str
    title: str
    content: str
    section: str
    child_ids: list[str]


class ChildIn(BaseModel):
    """Satu child chunk dari keluaran worker."""

    id: str
    title: str
    content: str
    section: str
    pages: list[str] = Field(default_factory=list)
    source: str = ""


class ImportVersionRequest(BaseModel):
    """Permintaan impor satu versi pedoman hasil parsing worker."""

    pedoman_key: str
    label: str
    source_pdf: str
    page_count: int | None = None
    parents: list[ParentIn]
    children: list[ChildIn]


@contextmanager
def _version_errors_as_http() -> Iterator[None]:
    """Petakan error layanan versi ke kode HTTP."""
    try:
        yield
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/versions")
def list_pedoman_versions(supabase: Client = Depends(get_supabase)):
    """Daftar semua versi pedoman, terbaru per buku di atas."""
    return {"versions": pedoman_versions.list_versions(supabase)}


@router.get("/versions/{version_id}")
def get_pedoman_version(version_id: int, supabase: Client = Depends(get_supabase)):
    """Detail satu versi beserta pratinjau child chunk-nya."""
    with _version_errors_as_http():
        return pedoman_versions.get_version(supabase, version_id)


@router.post("/versions/import", status_code=201)
def import_pedoman_version(
    req: ImportVersionRequest,
    admin: dict = Depends(get_current_admin),
    supabase: Client = Depends(get_supabase),
):
    """Impor keluaran worker sebagai satu versi baru berstatus 'ready'."""
    return pedoman_versions.create_version(
        supabase,
        pedoman_key=req.pedoman_key,
        label=req.label,
        source_pdf=req.source_pdf,
        page_count=req.page_count,
        parents=[parent.model_dump() for parent in req.parents],
        children=[child.model_dump() for child in req.children],
        uploaded_by=admin.get("sub"),
    )


@router.post("/versions/{version_id}/activate")
def activate_pedoman_version(
    version_id: int, background_tasks: BackgroundTasks, supabase: Client = Depends(get_supabase)
):
    """Mulai aktifkan satu versi: embedding berjalan di latar belakang."""
    with _version_errors_as_http():
        pedoman_versions.ensure_activatable(supabase, version_id)
    background_tasks.add_task(pedoman_versions.activate_version, supabase, version_id)
    return {
        "version_id": version_id,
        "status": "processing",
        "message": "Embedding dan pengaktifan berjalan di latar belakang.",
    }


@router.delete("/versions/{version_id}")
def delete_pedoman_version(version_id: int, supabase: Client = Depends(get_supabase)):
    """Hapus versi yang belum aktif beserta chunk-nya."""
    with _version_errors_as_http():
        return pedoman_versions.delete_version(supabase, version_id)
