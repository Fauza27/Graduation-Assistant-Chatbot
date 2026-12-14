"""Pemantauan admin: gambaran pertanyaan mahasiswa pada satu periode tanggal (WITA).

Semua angka dihitung dari tabel `request_metrics` (satu baris per pertanyaan).
Pertanyaan pengujian tidak ikut dihitung: lihat `MONITORING_START` dan `period_rows`.
Halaman Monitoring memakai empat ringkasan di sini, lalu membuka rincian satu
pertanyaan lewat `request/{request_id}`.
"""

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from statistics import median

from fastapi import APIRouter, Depends, HTTPException, Query
from supabase import Client, create_client

from config.settings import get_settings
from src.admin.auth import get_current_admin

WITA = timezone(timedelta(hours=8))
# Pengumpulan data penelitian dimulai 9 November 2026. Semua pertanyaan sebelum tanggal
# itu adalah pengujian selama pengembangan, jadi tidak pernah ditampilkan di Monitoring.
MONITORING_START = date(2026, 11, 9)
PAGE_SIZE = 50
FETCH_SIZE = 1000  # Supabase mengirim paling banyak 1000 baris per permintaan.
TOP_SECTIONS = 10
FAILURE_KINDS = ("quota", "model", "retrieval", "database", "timeout", "other")
# Kolom yang selalu diambil: untuk mengenali pertanyaan pengujian dan permintaan yang ditolak.
BASE_FIELDS = "request_id,status,http_status"
KIND_FIELDS = "error_source,error_type,is_no_relevant_doc"

router = APIRouter(
    prefix="/admin/metrics", tags=["Admin Metrics"], dependencies=[Depends(get_current_admin)]
)


@router.get("/summary")
def get_summary(start: date, end: date):
    """Angka kartu: total, gagal per penyebab, tidak terjawab, median waktu jawab."""
    rows = period_rows(start, end, f"{KIND_FIELDS},total_ms")
    kinds = Counter(problem_kind(row) for row in rows)
    durations = [
        row["total_ms"]
        for row in rows
        if row["status"] == "success" and row["total_ms"] is not None
    ]
    return {
        "data": {
            "total": len(rows),
            "failed": {kind: kinds[kind] for kind in FAILURE_KINDS},
            "unanswered": kinds["unanswered"],
            "median_ms": median(durations) if durations else None,
        }
    }


@router.get("/problems")
def list_problems(start: date, end: date, offset: int = Query(0, ge=0)):
    """Pertanyaan gagal dan tidak terjawab, terbaru di atas, 50 baris per halaman."""
    rows = period_rows(start, end, f"created_at,channel,question,{KIND_FIELDS}")
    problems = [
        {
            "request_id": row["request_id"],
            "created_at": row["created_at"],
            "channel": row["channel"],
            "question": row["question"],
            "kind": problem_kind(row),
        }
        for row in reversed(rows)
        if problem_kind(row)
    ]
    more = len(problems) > offset + PAGE_SIZE
    return {
        "data": problems[offset : offset + PAGE_SIZE],
        "next_offset": offset + PAGE_SIZE if more else None,
    }


@router.get("/top-sections")
def get_top_sections(start: date, end: date):
    """Bagian panduan yang paling sering dipakai menjawab, dan yang belum pernah dipakai."""
    rows = period_rows(start, end, "retrieved_parent_ids")
    # Satu pertanyaan dihitung sekali per bagian walau bagian itu muncul berulang.
    counts = Counter(
        parent_id
        for row in rows
        for parent_id in set(row["retrieved_parent_ids"] or [])
        if parent_id
    )
    sections = {section["parent_id"]: section for section in all_sections()}
    top = [
        {**sections.get(parent_id, {"parent_id": parent_id}), "count": count}
        for parent_id, count in counts.most_common(TOP_SECTIONS)
    ]
    never = [section for parent_id, section in sections.items() if parent_id not in counts]
    return {"data": {"top": top, "never_retrieved": never, "total_sections": len(sections)}}


@router.get("/domains")
def get_domains(start: date, end: date):
    """Jumlah pertanyaan per panduan yang terdeteksi (termasuk yang di luar cakupan)."""
    rows = period_rows(start, end, "domain_detected")
    counts = Counter(row["domain_detected"] or "NONE" for row in rows)
    return {"data": [{"domain": domain, "count": count} for domain, count in counts.most_common()]}


@router.get("/request/{request_id}")
def get_request_detail(request_id: str):
    """Seluruh kolom satu pertanyaan, untuk jendela rincian."""
    rows = (
        _get_supabase_client()
        .table("request_metrics")
        .select("*")
        .eq("request_id", request_id)
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="request_id tidak ditemukan")
    return {"data": rows[0]}


def period_rows(start: date, end: date, fields: str) -> list[dict]:
    """Pertanyaan mahasiswa pada periode, urut waktu, dengan kolom `fields`.

    Tidak termasuk permintaan yang ditolak sebelum diproses dan pertanyaan yang
    ditandai admin sebagai pengujian.
    """
    if end < start or end == date.max:
        raise HTTPException(422, "Periksa urutan tanggal mulai dan selesai.")
    first_day = max(start, MONITORING_START)
    rows = all_rows(
        lambda: _get_supabase_client()
        .table("request_metrics")
        .select(f"{BASE_FIELDS},{fields}")
        .gte("created_at", datetime.combine(first_day, time.min, WITA).isoformat())
        .lt("created_at", datetime.combine(end + timedelta(days=1), time.min, WITA).isoformat())
        .order("created_at")
        .order("request_id")
    )
    tests = testing_request_ids()
    return [row for row in rows if not is_rejected(row) and row["request_id"] not in tests]


def all_rows(make_query) -> list[dict]:
    """Ambil hasil per 1000 baris sampai habis. `make_query` membuat kueri baru tiap putaran."""
    rows: list[dict] = []
    while True:
        page = make_query().range(len(rows), len(rows) + FETCH_SIZE - 1).execute().data
        rows += page
        if len(page) < FETCH_SIZE:
            return rows


def testing_request_ids() -> set[str]:
    """ID pertanyaan yang pada halaman Penelaahan ditandai "Pengujian / dikeluarkan"."""
    turns = all_rows(
        lambda: _get_supabase_client()
        .table("research_turns")
        .select("request_id")
        .eq("disposition", "test")
        .order("id")
    )
    return {turn["request_id"] for turn in turns}


def is_rejected(row: dict) -> bool:
    """Benar bila permintaan ditolak sebelum diproses (galat HTTP 4xx selain kuota)."""
    return row["status"] == "error" and 400 <= (row["http_status"] or 0) < 500


def problem_kind(row: dict) -> str | None:
    """Golongkan satu pertanyaan: penyebab gagal, 'unanswered', atau None bila terjawab."""
    if row["status"] == "quota_rejected":
        return "quota"
    if row["status"] != "success":
        source = row["error_source"]
        if (
            source == "timeout"
            or row["http_status"] == 504
            or "timeout" in (row["error_type"] or "").lower()
        ):
            return "timeout"
        if source == "openai":
            return "model"
        if source == "retrieval":
            return "retrieval"
        # Galat Supabase di luar pencarian (sesi, kuota). Galat basis data saat
        # pencarian sudah dibungkus RetrievalError sehingga tercatat "retrieval".
        if source == "supabase":
            return "database"
        return "other"
    return "unanswered" if row["is_no_relevant_doc"] else None


def all_sections() -> list[dict]:
    """Daftar bagian panduan (induk potongan dokumen) tanpa isi teksnya."""
    return all_rows(
        lambda: _get_supabase_client()
        .table("parent_documents")
        .select("parent_id,title,section,domain")
        .order("parent_id")
    )


@lru_cache(maxsize=1)
def _get_supabase_client() -> Client:
    """Satu klien Supabase untuk seluruh proses. Dipakai juga oleh admin_research."""
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_key)
