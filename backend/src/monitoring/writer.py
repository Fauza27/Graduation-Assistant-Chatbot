"""Simpan metrik request ke Supabase.

Kegagalan menyimpan metrik hanya dicatat di log. Fungsi di modul ini tidak pernah
melempar exception, supaya monitoring tidak mengganggu jawaban chatbot.
"""

from __future__ import annotations

from loguru import logger

from config.settings import get_settings
from src.database import get_supabase_client as _get_supabase_client
from src.monitoring.context import RequestMetricsCollector, get_current


def persist_metrics(collector: RequestMetricsCollector) -> None:
    """Simpan satu request ke request_metrics, sekali saja per collector."""
    settings = get_settings()
    if collector._persisted or not settings.ENABLE_REQUEST_METRICS:
        return

    try:
        row = collector.to_row()
        _get_supabase_client().table("request_metrics").insert(row).execute()
        collector._persisted = True
    except Exception as exc:
        logger.error(
            "[metrics] Gagal menyimpan request_metrics request_id={}: {}", collector.request_id, exc
        )
        return

    if settings.ENABLE_RESEARCH_REVIEW:
        persist_research_turn(collector, row["total_ms"])
    if settings.EVALUATION_AGENT_ENABLED:
        persist_execution_trace(collector)


def persist_research_turn(collector: RequestMetricsCollector, duration_ms: float) -> None:
    """Simpan tanya-jawab website untuk ditelaah dalam penelitian."""
    if (
        collector.channel != "website"
        or not collector.mahasiswa_id
        or not collector.session_id
        or not collector.question
        or collector.http_status in (400, 401, 403, 422)
    ):
        return

    success = collector.status == "success"
    try:
        _get_supabase_client().rpc(
            "record_research_turn",
            {
                "p_account": collector.mahasiswa_id,
                "p_request": collector.request_id,
                "p_started_at": collector._started_at.isoformat(),
                "p_session": collector.session_id,
                "p_question": collector.question,
                "p_answer": collector.answer if success else None,
                "p_sources": collector.response_sources if success else [],
                "p_status": collector.status,
                "p_http_status": collector.http_status,
                "p_error_source": collector.error_source,
                "p_total_ms": duration_ms,
            },
        ).execute()
    except Exception as exc:
        logger.error(
            "Research capture failed for request {} ({})", collector.request_id, type(exc).__name__
        )


def persist_execution_trace(collector: RequestMetricsCollector) -> None:
    """Simpan jejak lengkap pipeline ke rag_execution_traces."""
    try:
        _get_supabase_client().table("rag_execution_traces").upsert(
            collector.to_trace_row(), on_conflict="request_id"
        ).execute()
    except Exception as exc:
        logger.error(
            "[metrics] Gagal menyimpan rag_execution_traces request_id={}: {}",
            collector.request_id,
            exc,
        )


def persist_quota_rejection(session_id: str | None, channel: str, mahasiswa_id: str | None) -> None:
    """Catat pertanyaan yang ditolak karena kuota harian habis."""
    collector = get_current() or RequestMetricsCollector(
        session_id=session_id, channel=channel, mahasiswa_id=mahasiswa_id
    )
    collector.status = "quota_rejected"
    collector.http_status = 429
    persist_metrics(collector)
