"""Penelaahan admin atas percakapan website yang direkam untuk penelitian."""

from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from config.settings import get_settings
from src.admin.auth import get_current_admin
from src.api.admin_metrics import WITA
from src.database import get_supabase_client as _get_supabase_client

PAGE_SIZE = 50
CODE_PATTERN = r"^P-[0-9]{1,6}$"
TURN_FIELDS = (
    "id,request_id,occurred_at,session_code,status,http_status,error_source,total_ms,disposition"
)
REVIEW_FIELDS = f"{TURN_FIELDS},question,answer,sources,reviewed_question,reviewed_answer"
EXPORT_FIELDS = f"{TURN_FIELDS},question:reviewed_question,answer:reviewed_answer,sources"


def require_review_enabled(response: Response) -> None:
    """Tolak akses (503) bila penelaahan dimatikan, dan cegah balasan disimpan cache."""
    response.headers["Cache-Control"] = "no-store"
    if not get_settings().ENABLE_RESEARCH_REVIEW:
        raise HTTPException(503, "Penelaahan belum diaktifkan pada server ini.")


router = APIRouter(
    prefix="/admin/research",
    tags=["Admin Research Review"],
    dependencies=[Depends(get_current_admin), Depends(require_review_enabled)],
)


class Withdrawal(BaseModel):
    """Permintaan penarikan peserta: email dan konfirmasi wajib."""

    email: str = Field(min_length=3, max_length=254)
    confirmed: Literal[True]


class TurnReview(BaseModel):
    """Permintaan telaah: status telaah dan salinan pertanyaan/jawaban yang sudah diperiksa.

    pending = belum ditelaah, study = dipakai sebagai data penelitian, practice = latihan,
    test = pengujian. Data pribadi pada salinan sudah disamarkan; panjangnya dibatasi 500/30000 karakter.
    """

    disposition: Literal["pending", "study", "practice", "test"]
    reviewed_question: str | None = Field(default=None, max_length=500)
    reviewed_answer: str | None = Field(default=None, max_length=30000)


@router.get("/participants")
def get_participants():
    """Peserta dibuat otomatis saat pertanyaan website pertama terekam."""
    return {
        "data": _get_supabase_client()
        .table("research_participants")
        .select("code,consented_at")
        .is_("withdrawn_at", "null")
        .order("code")
        .execute()
        .data
    }


@router.post("/withdrawals")
def withdraw_participant(body: Withdrawal):
    """Hapus rekaman mahasiswa dan hentikan perekaman berikutnya untuk akunnya."""
    db = _get_supabase_client()
    accounts = (
        db.table("mahasiswa_accounts")
        .select("mahasiswa_id")
        .eq("email", body.email.strip())
        .limit(2)
        .execute()
        .data
    )
    if not accounts:
        raise HTTPException(404, "Akun dengan email tersebut tidak ditemukan.")
    if len(accounts) != 1:
        raise HTTPException(409, "Email terkait dengan lebih dari satu akun.")
    code = (
        db.rpc("withdraw_research_participant", {"p_account": accounts[0]["mahasiswa_id"]})
        .execute()
        .data
    )
    return {"data": {"code": code}}


def period_page(start: date, end: date, code: str | None, before: int | None, export: bool):
    """Satu halaman rekaman penelitian pada rentang tanggal, untuk ditampilkan atau diekspor."""
    if end < start or end == date.max:
        raise HTTPException(422, "Periksa urutan tanggal mulai dan selesai.")
    fields = EXPORT_FIELDS if export else REVIEW_FIELDS
    query = (
        _get_supabase_client()
        .table("research_turns")
        .select(f"{fields},research_participants!inner(code)")
        .gte("occurred_at", datetime.combine(start, time.min, WITA).isoformat())
        .lt("occurred_at", datetime.combine(end + timedelta(days=1), time.min, WITA).isoformat())
    )
    if code:
        query = query.eq("research_participants.code", code)
    if export:
        query = query.eq("disposition", "study")
    if before:
        query = query.lt("id", before)
    rows = query.order("id", desc=True).limit(PAGE_SIZE + 1).execute().data
    data = []
    for row in rows[:PAGE_SIZE]:
        participant = row.pop("research_participants")
        data.append({**row, "participant_code": participant["code"]})
    return {"data": data, "next_before": data[-1]["id"] if len(rows) > PAGE_SIZE else None}


@router.get("/turns")
def list_turns(
    start: date,
    end: date,
    code: str | None = Query(None, pattern=CODE_PATTERN),
    before: int | None = Query(None, gt=0),
):
    """Daftar rekaman percakapan penelitian pada rentang tanggal untuk ditelaah."""
    return period_page(start, end, code, before, export=False)


@router.get("/export")
def export_turns(
    start: date,
    end: date,
    code: str | None = Query(None, pattern=CODE_PATTERN),
    before: int | None = Query(None, gt=0),
):
    """Ekspor rekaman berstatus study (data penelitian) pada rentang tanggal."""
    return period_page(start, end, code, before, export=True)


@router.get("/turns/{request_id}/context")
def get_context(request_id: UUID, before: int | None = Query(None, gt=0)):
    """Pesan-pesan sebelumnya dalam sesi yang sama dengan sebuah rekaman."""
    db = _get_supabase_client()
    selected = (
        db.table("research_turns")
        .select("id,participant_id,session_code")
        .eq("request_id", str(request_id))
        .limit(1)
        .execute()
        .data
    )
    if not selected:
        raise HTTPException(404, "Rekaman tidak ditemukan.")
    target = selected[0]
    rows = (
        db.table("research_turns")
        .select("id,request_id,occurred_at,question,answer,disposition")
        .eq("participant_id", target["participant_id"])
        .eq("session_code", target["session_code"])
        .lt("id", min(target["id"], before or target["id"]))
        .order("id", desc=True)
        .limit(PAGE_SIZE + 1)
        .execute()
        .data
    )
    data = rows[:PAGE_SIZE]
    return {"data": data, "next_before": data[-1]["id"] if len(rows) > PAGE_SIZE else None}


# FUNGSI YANG DIUJI WHITE BOX (Pseudocode 3, Gambar 4.14, simpul R1-R19, kasus WB08-WB14, WB19, WB20).
@router.patch("/turns/{request_id}")
def review_turn(request_id: UUID, review: TurnReview):
    """Simpan hasil telaah admin atas satu rekaman percakapan penelitian."""
    db = _get_supabase_client()
    # R1: cari rekaman berdasarkan request_id. Hanya kolom answer yang dibaca, untuk mengetahui
    # apakah rekaman ini punya jawaban asli.
    row = (
        db.table("research_turns")
        .select("answer")
        .eq("request_id", str(request_id))
        .limit(1)
        .execute()
        .data
    )
    # R1 -> R2: rekaman tidak ditemukan -> HTTP 404 sebelum menyimpan apa pun (WB08).
    if not row:
        raise HTTPException(404, "Rekaman tidak ditemukan.")
    # R3/R4: salinan pertanyaan kosong (None) diganti teks kosong, lalu spasi di tepi dibuang.
    question = (review.reviewed_question or "").strip()
    # R5: apakah rekaman punya jawaban asli?
    #   Ya    -> R6/R7/R8: pakai salinan jawaban (None diganti teks kosong), lalu dirapikan.
    #   Tidak -> R9: jawaban tetap None (mis. permintaan yang gagal sebelum dijawab, WB10).
    answer = (review.reviewed_answer or "").strip() if row[0]["answer"] is not None else None
    # R10: status study (dipakai sebagai data penelitian)?
    if review.disposition == "study":
        # R11/R12: study wajib punya salinan pertanyaan, dan salinan jawaban tidak boleh teks kosong.
        # (None tetap boleh, karena artinya rekaman memang tidak punya jawaban asli.)
        # Jika lengkap -> R14: kedua salinan dipertahankan, lanjut ke R16 (WB09, WB10, WB14).
        if not question or answer == "":
            # R13: salinan belum lengkap -> HTTP 422, tidak ada yang disimpan (WB11, WB12).
            raise HTTPException(
                422, "Isi salinan yang sudah diperiksa sebelum memasukkan pesan ke ekspor."
            )
    else:
        # R15: status selain study (practice/test/pending) tidak masuk ekspor penelitian,
        # sehingga kedua salinan dikosongkan menjadi None (WB13, WB19, WB20).
        question = None
        answer = None
    # R16: simpan status dan salinan ke tabel research_turns.
    result = (
        db.table("research_turns")
        .update(
            {
                "disposition": review.disposition,
                "reviewed_question": question,
                "reviewed_answer": answer,
            }
        )
        .eq("request_id", str(request_id))
        .execute()
        .data
    )
    # R17: pembaruan tidak mengembalikan baris (rekaman hilang di antara baca dan simpan) -> HTTP 404 (WB14).
    if not result:
        raise HTTPException(404, "Rekaman tidak ditemukan.")
    # R18: kembalikan status dan salinan yang tersimpan -> R19 selesai (WB09, WB10, WB13, WB19, WB20).
    return {
        "data": {
            "disposition": review.disposition,
            "reviewed_question": question,
            "reviewed_answer": answer,
        }
    }
