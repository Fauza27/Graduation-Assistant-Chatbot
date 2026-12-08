"""
Lapisan layanan AI: "kepala dapur" chatbot.

Fungsi utama di file ini adalah chat(). Fungsi itu tidak mencari dokumen
atau memanggil LLM sendiri; ia mengatur urutan kerja modul lain:
    memory -> query planner -> retrieval (pipeline.py) -> generation (chain.py)
    -> simpan percakapan -> simpan metrik.

Urutan baca yang disarankan: chat() -> _prepare_query_plan_and_memory()
-> _answer_from_plan() -> _get_retrieval_documents() -> _generate_answer()
-> _persist_conversation() -> _compact_memory_if_needed().
"""

from __future__ import annotations

import functools
import time
from typing import Any, Dict, Optional

from loguru import logger

from config.settings import get_settings
from src.generation.chain import get_rag_generator
from src.generation.memory import ConversationMemory
from src.generation.summarizer import get_conversation_summarizer
from src.monitoring.context import (
    clear_current,
    end_stage,
    get_current,
    new_collector,
    set_field,
    start_stage,
)
from src.monitoring.errors import (
    OpenAIServiceError, RetrievalError, RequestDeadlineExceeded,
    SupabaseServiceError, classify_exception,
)
from src.monitoring.pipeline_snapshot import capture_pipeline_snapshot
from src.monitoring.writer import persist_metrics
from src.services.retrieval_cache import RevisionedRetrievalCache
from src.retrieval.query_planner import TA_GUIDE_FOLLOW_UP, QueryPlan, build_query_plan
from src.retrieval.source_utils import (
    detect_panduan_type,
    pdf_page_indices,
    printed_page_labels,
)
from src.services.session_strategy import SessionStore, create_session_store, SessionAccessError
from src.security.content_safety import text_for_log
from src.monitoring.tracing import trace_span

retrieval_cache = RevisionedRetrievalCache()

_RETRIEVAL_METRIC_FIELDS = (
    "domain_detected",
    "is_no_relevant_doc",
    "num_docs_after_rerank",
    "top_cross_encoder_score",
    "avg_cross_encoder_score",
    "retrieved_parent_ids",
    "retrieval_detail",
    "self_query_results",
    "search_candidates",
    "parent_candidates",
    "reranked_candidates",
)


def chat(
    query: str,
    session_id: str,
    username: str,
    channel: str = "telegram",
    mahasiswa_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Pintu utama chatbot (dipakai website, Telegram, dan CLI).

    Alur (retrieval-first):
        1. Muat memory sesi, lalu ubah pertanyaan menjadi QueryPlan.
        2. Jika ambigu -> jawab dengan pertanyaan balik.
           Jika jelas  -> cari dokumen, lalu buat jawaban dengan LLM.
        3. Simpan percakapan ke memory dan database.
        4. Simpan metrik monitoring, lalu kembalikan hasil.
    """
    invalid_input = _reject_invalid_input(query, session_id)
    if invalid_input:
        return invalid_input

    collector = _prepare_collector(
        query=query,
        session_id=session_id,
        username=username,
        channel=channel,
        mahasiswa_id=mahasiswa_id,
    )

    t_start = time.time()
    question = query.strip()
    logger.info("[session={}] Question: {}", session_id, text_for_log(question))

    try:
        return _run_chat_steps(
            question=question,
            session_id=session_id,
            username=username,
            channel=channel,
            mahasiswa_id=mahasiswa_id,
            collector=collector,
            t_start=t_start,
        )

    except SessionAccessError:
        # Re-raise SessionAccessError to let global handler convert to HTTP 403
        raise
    except (RetrievalError, OpenAIServiceError, RequestDeadlineExceeded, SupabaseServiceError) as exc:
        _persist_error_metrics(collector, exc)
        raise
    except Exception as exc:
        logger.error(
            "[session={}] Error processing query: {}",
            session_id,
            exc,
            exc_info=True,
        )

        _persist_error_metrics(collector, exc)
        return _generic_error_result(collector, exc)

    finally:
        # Bersihkan collector dari ContextVar di akhir request supaya tidak
        # "nyangkut" di thread pool yang memakai thread reuse lintas request.
        clear_current()


def _reject_invalid_input(query: str, session_id: str) -> Optional[Dict[str, Any]]:
    """Kembalikan hasil error jika pertanyaan kosong atau session_id tidak ada."""
    if not query or not query.strip():
        return {
            "answer": "Pertanyaan tidak boleh kosong.",
            "num_docs": 0,
            "error": "empty_query",
        }

    if not session_id:
        return {
            "answer": "Session ID diperlukan.",
            "num_docs": 0,
            "error": "missing_session_id",
        }

    return None


def _prepare_collector(
    query: str,
    session_id: str,
    username: str,
    channel: str,
    mahasiswa_id: Optional[str],
) -> Any:
    """Ambil buku catatan monitoring request ini, atau buat baru jika belum ada.

    Dari website, collector sudah dibuat di chat_endpoint. Dari Telegram/CLI,
    collector dibuat di sini.
    """
    collector = get_current()
    if collector is None:
        return new_collector(
            session_id=session_id,
            channel=channel,
            mahasiswa_id=mahasiswa_id,
            question=query.strip(),
            username=username,
        )

    collector.session_id = session_id
    collector.mahasiswa_id = mahasiswa_id
    collector.channel = channel
    collector.question = collector.question or query.strip()
    collector.username = username
    return collector


def _run_chat_steps(
    question: str,
    session_id: str,
    username: str,
    channel: str,
    mahasiswa_id: Optional[str],
    collector: Any,
    t_start: float,
) -> Dict[str, Any]:
    """Jalankan langkah 1-4 dari chat() untuk satu pertanyaan yang sudah valid."""
    # Langkah 1: muat memory sesi + susun rencana pertanyaan (QueryPlan)
    query_plan, memory = _prepare_query_plan_and_memory(
        question=question,
        session_id=session_id,
        mahasiswa_id=mahasiswa_id,
    )

    # Langkah 2: tanya balik, atau cari dokumen lalu buat jawaban
    retrieval_docs, answer, sources_list = _answer_from_plan(
        question=question,
        query_plan=query_plan,
        memory=memory,
        session_id=session_id,
        collector=collector,
    )

    # Jawaban terlambat (request sudah timeout) tidak boleh disimpan
    if collector._response_abandoned.is_set():
        raise RequestDeadlineExceeded("Respons terlambat setelah permintaan berakhir")

    # Langkah 3: simpan percakapan ke memory, database, dan chat_logs
    _persist_conversation(
        session_id=session_id,
        memory=memory,
        answer=answer,
        retrieval_docs=retrieval_docs,
        sources_list=sources_list,
        channel=channel,
        mahasiswa_id=mahasiswa_id,
        username=username,
        question=question,
    )

    logger.info(
        "[session={}] Total process time [⏱️ {:.2f}s]",
        session_id,
        time.time() - t_start,
    )

    # Langkah 4: simpan metrik monitoring, lalu kembalikan hasil
    _record_success_metrics(collector, answer, sources_list, channel)
    return {
        "request_id": collector.request_id,
        "answer": answer,
        "num_docs": len(retrieval_docs),
        "rewrite_method": query_plan.rewrite_method.value,
        "sources": sources_list,
    }


def _prepare_query_plan_and_memory(
    question: str,
    session_id: str,
    mahasiswa_id: Optional[str],
) -> tuple[QueryPlan, ConversationMemory]:
    """
    Buat query plan memakai memory lama, lalu catat pertanyaan terbaru.
    """
    start_stage("session_load")
    memory = get_or_create_memory(session_id, mahasiswa_id=mahasiswa_id)
    end_stage()
    # Work on a detached state. Retrieval/generation errors must not leave a
    # pending question in the live cache or alter the next turn's context.
    memory = ConversationMemory.from_dict(
        memory.to_dict(),
        max_history_tokens=memory.max_history_tokens,
        min_recent_turns=memory.min_recent_turns,
        summary_max_tokens=memory.summary_max_tokens,
    )

    start_stage("reformulation")
    try:
        plan = build_query_plan(question, memory)
    finally:
        end_stage()
    set_field(rewrite_method=plan.rewrite_method.value)
    settings = get_settings()
    set_field(
        query_plan={
            "original_query": plan.original_query,
            "normalized_query": plan.normalized_query,
            "resolved_query": plan.resolved_query,
            "search_queries": list(plan.search_queries),
            "rerank_query": plan.rerank_query,
            "rewrite_method": plan.rewrite_method.value,
            "complexity": plan.complexity.value,
            "is_decomposed": plan.is_decomposed,
            "ta_guide_unselected": plan.ta_guide_unselected,
        },
        pipeline_snapshot=capture_pipeline_snapshot(settings),
    )

    if plan.rewrite_method.value != "None":
        logger.info(
            "[session={}] [Rewrite:{}] '{}' → '{}'",
            session_id,
            plan.rewrite_method.value,
            plan.normalized_query,
            text_for_log(plan.resolved_query),
        )

    if plan.is_decomposed:
        logger.info(
            "[session={}] Query decomposed into {} searches: {}",
            session_id,
            len(plan.search_queries),
            list(plan.search_queries),
        )

    memory.add_user_turn(plan.normalized_query)

    return plan, memory


def get_or_create_memory(
    session_id: str,
    mahasiswa_id: Optional[str] = None,
) -> ConversationMemory:
    """Get or create conversation memory for a session."""
    return get_session_store_strategy().load_memory(
        session_id,
        mahasiswa_id=mahasiswa_id,
    )


def _answer_from_plan(
    question: str,
    query_plan: QueryPlan,
    memory: ConversationMemory,
    session_id: str,
    collector: Any,
) -> tuple[list[dict], str, list[dict]]:
    """Hasilkan (dokumen, jawaban, sumber) berdasarkan QueryPlan.

    - Pertanyaan ambigu (plan.clarification terisi): langsung tanya balik,
      tanpa mencari dokumen.
    - Tahap TA tanpa jalur (plan.ta_guide_unselected): hanya pakai dokumen
      panduan Skripsi/Non-Skripsi, lalu tambahkan pertanyaan lanjutan
      "Skripsi atau Non-Skripsi?" di akhir jawaban.
    - Selain itu: cari dokumen lalu buat jawaban dengan LLM.
    """
    if query_plan.clarification:
        set_field(num_docs_retrieved=0, num_docs_after_rerank=0)
        return [], query_plan.clarification, []

    retrieval_docs = _get_retrieval_documents(plan=query_plan, collector=collector)

    if query_plan.ta_guide_unselected:
        retrieval_docs = [
            document for document in retrieval_docs
            if detect_panduan_type(document) in {"SKRIPSI", "NON_SKRIPSI"}
        ]

    if query_plan.ta_guide_unselected and not retrieval_docs:
        answer = "Saya belum menemukan informasi tentang hal itu dalam konteks panduan yang tersedia."
        sources_list: list[dict] = []
    else:
        generated = _generate_answer(
            question=question,
            resolved_question=query_plan.resolved_query,
            retrieval_docs=retrieval_docs,
            memory=memory,
            session_id=session_id,
            ta_guide_unselected=query_plan.ta_guide_unselected,
        )
        answer = generated["answer"]
        sources_list = generated["sources"]

    if query_plan.ta_guide_unselected and not answer.rstrip().endswith(TA_GUIDE_FOLLOW_UP):
        answer = f"{answer.rstrip()}\n\n{TA_GUIDE_FOLLOW_UP}"

    return retrieval_docs, answer, sources_list


def _get_retrieval_documents(
    plan: QueryPlan,
    collector: Any,
) -> list[dict]:
    """
    Fetch relevant documents with thread-safe caching and monitoring restoration.
    """
    revision, cached_entry = retrieval_cache.lookup(plan.cache_key, plan.rerank_query)

    if cached_entry is not None:
        logger.info("⚡ [Cache Hit] Retrieval skipped for: '{}'", text_for_log(plan.resolved_query))
        # Restore monitoring fields so admin dashboard has complete metrics
        set_field(**cached_entry.metrics)
        set_field(cache_hit=True)
        return cached_entry.documents

    logger.info("🔍 [Cache Miss] Running retrieval for: '{}'", text_for_log(plan.resolved_query))
    from src.retrieval.pipeline import run_retrieval

    with trace_span(
        "rag.retrieval",
        query_count=len(plan.search_queries),
        rewrite_method=plan.rewrite_method.value,
    ):
        retrieval = run_retrieval(
            query=plan.resolved_query,
            rerank_query=plan.rerank_query,
            search_queries=plan.search_queries,
        )
    retrieval_docs = (
        retrieval.parent_documents if not retrieval.is_empty else []
    )

    retrieval_cache.store_if_current(
        revision,
        plan.cache_key,
        plan.rerank_query,
        retrieval_docs,
        _snapshot_retrieval_metrics(collector, len(retrieval_docs)),
    )
    set_field(cache_hit=False)

    return retrieval_docs


def _snapshot_retrieval_metrics(
    collector: Any,
    document_count: int,
) -> dict[str, Any]:
    """Copy retrieval monitoring data needed to restore a cache hit."""
    defaults = {
        "domain_detected": "UNKNOWN",
        "is_no_relevant_doc": False,
        "num_docs_after_rerank": document_count,
        "top_cross_encoder_score": None,
        "avg_cross_encoder_score": None,
        "retrieved_parent_ids": [],
        "retrieval_detail": [],
        "self_query_results": [],
        "search_candidates": [],
        "parent_candidates": [],
        "reranked_candidates": [],
    }
    return {
        field: getattr(collector, field, defaults[field])
        for field in _RETRIEVAL_METRIC_FIELDS
    }


def _generate_answer(
    question: str,
    resolved_question: str,
    retrieval_docs: list[dict],
    memory: ConversationMemory,
    session_id: str,
    ta_guide_unselected: bool = False,
) -> dict[str, Any]:
    """Generate answer from LLM with retrieved context and conversation history."""
    start_stage("generation")
    started_at = time.perf_counter()
    try:
        with trace_span("rag.generation", document_count=len(retrieval_docs)):
            result = get_rag_generator().generate(
                question=question,
                resolved_question=resolved_question,
                context_documents=retrieval_docs,
                conversation_history=memory.get_history_for_llm(),
                conversation_summary=memory.summary,
                ta_guide_unselected=ta_guide_unselected,
            )
    except Exception as exc:
        raise OpenAIServiceError("Layanan pembuat jawaban tidak tersedia") from exc
    finally:
        end_stage()

    elapsed = time.perf_counter() - started_at
    logger.info("[session={}] Generation time [⏱️ {:.2f}s]", session_id, elapsed)
    return {
        "answer": result.get("answer", ""),
        "sources": _build_sources(result.get("sources", retrieval_docs)),
    }


def _build_sources(documents: list[dict]) -> list[dict[str, Any]]:
    """Return the compact source metadata exposed by the chat API."""
    return [
        {
            "section": document.get("section", ""),
            "title": document.get("title", ""),
            "parent_id": document.get("parent_id", ""),
            "domain": document.get("domain", ""),
            "source": document.get("source", ""),
            "score": document.get(
                "cross_encoder_score", document.get("relevance_score", document.get("best_child_score", 0.0))
            ),
            "score_source": document.get("score_source", "cross_encoder"),
            "pages": printed_page_labels(document),
            "pdf_pages": pdf_page_indices(printed_page_labels(document)),
        }
        for document in documents[:3]
    ]


def _persist_conversation(
    session_id: str,
    memory: ConversationMemory,
    answer: str,
    retrieval_docs: list[dict],
    sources_list: list[dict],
    channel: str,
    mahasiswa_id: Optional[str],
    username: str,
    question: str,
) -> None:
    """Save assistant turn to memory and log interaction."""
    if retrieval_docs:
        memory.add_assistant_turn(
            content=answer,
            retrieved_doc_contents=[
                p.get("content", "") for p in retrieval_docs
            ],
            sources=sources_list,
        )
    else:
        memory.add_assistant_turn(content=answer)

    _compact_memory_if_needed(memory)

    start_stage("db_save")
    try:
        _save_memory_if_needed(
            session_id,
            memory,
            channel=channel,
            mahasiswa_id=mahasiswa_id,
        )
        get_session_store_strategy().log_chat_interaction(
            user_id=str(mahasiswa_id or session_id),
            username=username,
            question=question,
            answer=answer,
        )
    finally:
        end_stage()


def _compact_memory_if_needed(memory: ConversationMemory) -> None:
    """Pindahkan complete exchanges lama ke summary secara fail-safe."""
    if not memory.needs_compaction:
        return

    turns_to_summarize = memory.get_turns_to_summarize()
    try:
        summary = get_conversation_summarizer().summarize(
            existing_summary=memory.summary,
            turns=turns_to_summarize,
        )
        if not summary:
            logger.warning("Memory summarization menghasilkan teks kosong")
            return

        memory.apply_summary(summary, turns_to_summarize)
        logger.info(
            "Compacted {} old message(s); {} recent turn(s) retained",
            len(turns_to_summarize),
            memory.turn_count,
        )
    except Exception as exc:
        # Jangan membuang turn lama ketika layanan summarization gagal.
        logger.warning("Memory summarization gagal; recent turns dipertahankan: {}", exc)


def _save_memory_if_needed(
    session_id: str,
    memory: ConversationMemory,
    channel: str = "telegram",
    mahasiswa_id: Optional[str] = None,
) -> None:
    """Save memory to persistent storage."""
    try:
        get_session_store_strategy().save_memory(
            session_id,
            memory,
            channel=channel,
            mahasiswa_id=mahasiswa_id,
        )
    except SessionAccessError:
        raise
    except Exception as exc:
        logger.error("Failed to save session {} ({})", session_id, type(exc).__name__)
        raise SupabaseServiceError("Penyimpanan sesi tidak tersedia") from exc


def _record_success_metrics(
    collector: Any,
    answer: str,
    sources_list: list[dict],
    channel: str,
) -> None:
    """Tandai request berhasil di collector, lalu simpan metriknya."""
    collector.status = "success"
    collector.answer = answer
    collector.response_sources = sources_list
    if channel == "website":
        collector.http_status = 200
    persist_metrics(collector)


def _persist_error_metrics(collector: Any, exc: Exception) -> None:
    """Classify and persist a failed request consistently."""
    error_source, error_type = classify_exception(exc)
    collector.status = "error"
    collector.error_source = error_source
    collector.error_type = error_type
    if collector.channel == "website":
        if isinstance(exc, RequestDeadlineExceeded):
            collector.http_status = 504
        elif isinstance(exc, (RetrievalError, OpenAIServiceError, SupabaseServiceError)):
            collector.http_status = 503
    persist_metrics(collector)


def _generic_error_result(collector: Any, exc: Exception) -> Dict[str, Any]:
    """Hasil untuk error tak terduga: pesan umum untuk pengguna + jenis error."""
    return {
        "request_id": collector.request_id,
        "answer": (
            "Maaf, terjadi kesalahan saat memproses pertanyaan Anda. "
            "Silakan coba lagi atau hubungi administrator jika masalah berlanjut."
        ),
        "num_docs": 0,
        "error": str(exc),
        "error_type": type(exc).__name__,
    }


def preload_models() -> None:
    """
    Pre-warm the models used in the RAG pipeline to avoid cold-start delays.
    Memanggil warmup() via cached factory functions supaya instance yang
    di-warm adalah instance yang sama yang dipakai saat runtime.
    """
    logger.info("Pre-warming AI models...")

    t0 = time.time()
    try:
        # Cross-encoder tidak perlu dimuat saat ablation tanpa reranking.
        if get_settings().reranker_enabled:
            from src.retrieval.reranker import CrossEncoderReranker

            logger.info("Pre-warming: CrossEncoder")
            CrossEncoderReranker().warmup()

        # 2. Preload Embedding Model — via cached singleton
        logger.info("Pre-warming: Embedding Model")
        _get_hybrid_searcher().warmup()

        # 3. Pastikan ParentChildFetcher juga diinisialisasi sekarang
        # (tidak perlu warmup, tapi cached init menghindari cold-start pertama kali)
        _get_parent_child_fetcher()

        t1 = time.time()
        logger.info("✅ AI models pre-warmed successfully in {:.2f}s", t1 - t0)
    except Exception as exc:
        logger.error("Failed to pre-warm models: {}", exc)


# Cached factory functions for retrieval components
# Menghindari overhead TCP+TLS handshake baru di setiap panggilan run_retrieval().
# Pola ini konsisten dengan @lru_cache yang sudah dipakai di get_llm(),
# get_intent_classifier(), dan _get_default_llm() di modul lain.

@functools.lru_cache(maxsize=1)
def _get_hybrid_searcher():
    """Cached singleton HybridSearcher — reuse koneksi Supabase & OpenAI Embeddings."""
    from src.retrieval.hybrid_search import HybridSearcher
    return HybridSearcher()


@functools.lru_cache(maxsize=1)
def _get_parent_child_fetcher():
    """Cached singleton ParentChildFetcher — reuse koneksi Supabase."""
    from src.retrieval.parent_child import ParentChildFetcher
    return ParentChildFetcher()


def clear_session(session_id: str) -> bool:
    """Clear conversation memory for a session."""
    return get_session_store_strategy().delete_session(session_id)


def get_session_stats() -> Dict[str, Any]:
    """Get statistics about active sessions."""
    return get_session_store_strategy().get_session_stats()


@functools.lru_cache(maxsize=1)
def get_session_store_strategy() -> SessionStore:
    """Initialize the session store only when the application starts using it.

    Uvicorn's development reloader imports the application in its supervisor
    process.  Eager initialization used to open and test the remote database in
    both the supervisor and the actual worker, doubling startup work.
    """
    return create_session_store()
