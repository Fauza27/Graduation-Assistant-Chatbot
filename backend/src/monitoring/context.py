"""
Context-based request metrics collector.

Dipakai untuk mengumpulkan data monitoring (timing per tahap, token, error,
skor retrieval, dsb) sepanjang siklus hidup SATU request, tanpa mengubah
signature fungsi-fungsi yang sudah ada di pipeline.

Cara pakai di titik masuk request (mis. ai_services.chat()):
    from src.monitoring.context import new_collector, clear_current

    collector = new_collector(
        session_id=session_id,
        channel=channel,
        mahasiswa_id=mahasiswa_id,
        question=question,
        username=username,
    )

    try:
        ...
    finally:
        clear_current()

Di dalam fungsi manapun yang dipanggil selama request:
    from src.monitoring.context import stage

    with stage("embedding"):
        ... kode yang mau diukur ...

Kenapa ContextVar?
    Collector disimpan di variabel `_current` bertipe ContextVar. Variabel ini
    terlihat global (bisa diambil dengan get_current() dari file mana saja),
    tetapi isinya TERPISAH untuk setiap request. Jadi dua mahasiswa yang
    bertanya bersamaan punya buku catatan masing-masing dan tidak tercampur.
    asyncio.to_thread (run_with_deadline) menyalin konteks ini ke thread pekerja
    secara otomatis, sehingga collector tetap ditemukan di sana.

WAJIB: modul ini tidak boleh PERNAH melempar exception ke pemanggilnya.
Kegagalan mencatat metrics TIDAK BOLEH mengganggu alur chat utama.

Semua fungsi publik di modul ini aman dipanggil meskipun belum ada collector
aktif (mis. dipanggil dari script evaluasi/testing) — dalam kasus itu menjadi
no-op.
"""

from __future__ import annotations

import contextvars
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from typing import Any

from loguru import logger

from src.monitoring.errors import classify_exception

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Nama stage harus sinkron dengan kolom:
# stage_<name>_ms di tabel request_metrics.
VALID_STAGES = (
    "validation",
    "session_load",
    "reformulation",
    "self_query",
    "embedding",
    "retrieval",
    "reranking",
    "parent_assembly",
    "generation",
    "db_save",
)

# Field collector yang disimpan apa adanya ke kolom bernama sama di request_metrics.
_METRIC_COLUMNS = (
    # Identitas dan status
    "request_id",
    "session_id",
    "mahasiswa_id",
    "channel",
    "status",
    "error_type",
    "error_source",
    "http_status",
    # Retrieval
    "num_docs_retrieved",
    "num_docs_after_rerank",
    "top_cross_encoder_score",
    "avg_cross_encoder_score",
    "domain_detected",
    "is_no_relevant_doc",
    "retrieved_parent_ids",
    "rewrite_method",
    "prompt_injection_detected",
    "trace_id",
    "provider_request_id",
    "cache_hit",
    # Token dan biaya
    "input_tokens",
    "output_tokens",
    "embedding_tokens",
    "llm_cost_usd",
    "embedding_cost_usd",
    "openai_retry_count",
    # Penelusuran
    "question",
    "username",
    "retrieval_detail",
)


# ---------------------------------------------------------------------------
# Context state
# ---------------------------------------------------------------------------

_current: contextvars.ContextVar[RequestMetricsCollector | None] = contextvars.ContextVar(
    "request_metrics_collector", default=None
)


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------


@dataclass
class RequestMetricsCollector:
    """Mengumpulkan seluruh metrics untuk satu request."""

    # Request identity
    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str | None = None
    mahasiswa_id: str | None = None
    channel: str = "unknown"

    # Request status / error
    status: str = "success"
    error_type: str | None = None
    error_source: str | None = None
    http_status: int | None = None

    # Retrieval
    cache_hit: bool | None = None
    num_docs_retrieved: int | None = None
    num_docs_after_rerank: int | None = None
    top_cross_encoder_score: float | None = None
    avg_cross_encoder_score: float | None = None
    domain_detected: str | None = None
    is_no_relevant_doc: bool = False
    retrieved_parent_ids: list[str] | None = None
    rewrite_method: str | None = None
    prompt_injection_detected: bool = False
    trace_id: str | None = None
    provider_request_id: str | None = None

    # Token / cost / retry
    input_tokens: int | None = None
    output_tokens: int | None = None
    embedding_tokens: int | None = None
    llm_cost_usd: float | None = None
    embedding_cost_usd: float | None = None
    openai_retry_count: int = 0

    # Investigation / drill-down
    # Idealnya diisi sedini mungkin agar tetap tersedia ketika request
    # berakhir error di tengah proses.
    question: str | None = None
    username: str | None = None
    retrieval_detail: list[dict[str, Any]] | None = None

    # Reproducible pipeline trace. These fields are persisted separately from
    # request_metrics so the existing monitoring table remains compact.
    query_plan: dict[str, Any] | None = None
    self_query_results: list[dict[str, Any]] | None = None
    search_candidates: list[dict[str, Any]] | None = None
    parent_candidates: list[dict[str, Any]] | None = None
    reranked_candidates: list[dict[str, Any]] | None = None
    final_context: dict[str, Any] | None = None
    answer: str | None = None
    response_sources: list[dict[str, Any]] = field(default_factory=list)
    pipeline_snapshot: dict[str, Any] | None = None

    # Internal timing state
    _stage_ms: dict[str, float] = field(default_factory=dict, repr=False)
    _stage_name: str | None = field(default=None, repr=False)
    _stage_start: float | None = field(default=None, repr=False)
    _request_start: float = field(default_factory=time.perf_counter, repr=False)
    _started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc), repr=False)

    # ContextVar token untuk restore context sebelumnya.
    _context_token: Any = field(default=None, repr=False)
    _persisted: bool = field(default=False, repr=False)
    _response_abandoned: threading.Event = field(default_factory=threading.Event, repr=False)

    def start_stage(self, name: str) -> None:
        """
        Mulai timing untuk satu stage.

        Jika stage sebelumnya masih terbuka, stage tersebut ditutup lebih dulu
        secara defensif.
        """
        if name not in VALID_STAGES:
            logger.warning(f"[metrics] Nama stage tidak dikenal, akan tetap dicatat: {name}")

        self.end_stage()
        self._stage_name = name
        self._stage_start = time.perf_counter()

    def end_stage(self) -> None:
        """Tutup stage aktif dan akumulasikan elapsed time."""
        if self._stage_name is None or self._stage_start is None:
            return

        elapsed_ms = (time.perf_counter() - self._stage_start) * 1000

        self._stage_ms[self._stage_name] = round(
            self._stage_ms.get(self._stage_name, 0.0) + elapsed_ms, 2
        )

        self._stage_name = None
        self._stage_start = None

    def mark_error(self, exc: Exception, http_status: int | None = None) -> None:
        """Tandai request gagal beserta asal dan jenis errornya."""
        self.status = "error"
        self.error_source, self.error_type = classify_exception(exc)
        self.http_status = http_status

    def total_ms(self) -> float:
        """Return total elapsed time sejak collector dibuat."""
        return round((time.perf_counter() - self._request_start) * 1000, 2)

    def to_row(self) -> dict[str, Any]:
        """
        Konversi collector menjadi row siap insert ke request_metrics.
        """
        # Pastikan stage yang masih terbuka tetap dihitung.
        self.end_stage()

        row = {name: getattr(self, name) for name in _METRIC_COLUMNS}
        row["total_ms"] = self.total_ms()
        row.update({f"stage_{name}_ms": self._stage_ms.get(name) for name in VALID_STAGES})
        return row

    def to_trace_row(self) -> dict[str, Any]:
        """Return the detailed execution trace stored outside request_metrics."""
        return {
            "request_id": self.request_id,
            "query_plan": self.query_plan or {},
            "self_query_results": self.self_query_results or [],
            "search_candidates": self.search_candidates or [],
            "parent_candidates": self.parent_candidates or [],
            "reranked_candidates": self.reranked_candidates or [],
            "final_context": self.final_context or {},
            "answer": self.answer,
            "pipeline_snapshot": self.pipeline_snapshot or {},
        }


# ---------------------------------------------------------------------------
# Public field protection
# ---------------------------------------------------------------------------

# Hanya field publik yang boleh dimodifikasi lewat set_field().
# Field internal diawali "_" dan sengaja dikecualikan.
_PUBLIC_FIELD_NAMES = frozenset(
    field_info.name
    for field_info in fields(RequestMetricsCollector)
    if not field_info.name.startswith("_")
)


# ---------------------------------------------------------------------------
# Context lifecycle
# ---------------------------------------------------------------------------


def new_collector(
    session_id: str | None,
    channel: str,
    mahasiswa_id: str | None = None,
    question: str | None = None,
    username: str | None = None,
) -> RequestMetricsCollector:
    """
    Buat collector baru dan pasang sebagai collector aktif.

    Token ContextVar disimpan agar clear_current() dapat melakukan reset
    dengan benar dan mengembalikan context sebelumnya.
    """
    collector = RequestMetricsCollector(
        session_id=session_id,
        channel=channel,
        mahasiswa_id=mahasiswa_id,
        question=question,
        username=username,
    )

    collector._context_token = _current.set(collector)
    return collector


def get_current() -> RequestMetricsCollector | None:
    """Return collector aktif pada context saat ini."""
    return _current.get()


def clear_current() -> None:
    """Lepas collector aktif dan kembalikan context sebelumnya."""
    collector = _current.get()
    if collector is None:
        return
    try:
        _current.reset(collector._context_token)
    except (TypeError, ValueError, RuntimeError):
        # Token dibuat di context lain (mis. thread pekerja) atau sudah pernah dipakai.
        _current.set(None)


# ---------------------------------------------------------------------------
# Pencatatan dari dalam pipeline
# ---------------------------------------------------------------------------


@contextmanager
def stage(name: str) -> Iterator[None]:
    """Ukur lama satu tahap pada collector aktif; tanpa collector, tidak melakukan apa-apa."""
    collector = get_current()
    if collector is None:
        yield
        return
    collector.start_stage(name)
    try:
        yield
    finally:
        collector.end_stage()


def add_retry() -> None:
    """Tambah hitungan percobaan ulang OpenAI pada collector aktif."""
    collector = get_current()
    if collector is not None:
        collector.openai_retry_count += 1


def set_field(**values: Any) -> None:
    """Isi satu atau lebih field publik pada collector aktif.

    Contoh: set_field(domain_detected="KKP", is_no_relevant_doc=True)
    """
    collector = get_current()
    if collector is None:
        return
    for name, value in values.items():
        if name in _PUBLIC_FIELD_NAMES:
            setattr(collector, name, value)
        else:
            logger.warning(f"[metrics] set_field: field tidak dikenal: {name}")
