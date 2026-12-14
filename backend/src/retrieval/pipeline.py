"""Pipeline retrieval: satu-satunya tempat alur pencarian dokumen RAG.

Alur:
    self-query -> hybrid search -> ambil parent -> saring domain -> rerank (opsional)

Fungsi utama: run_retrieval(). Setiap tahap punya fungsi pembantu sendiri,
ditulis berurutan di bawahnya. Pencatatan monitoring ada di retrieval_trace.py.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import zip_longest

from loguru import logger

from config.settings import Settings, get_settings
from src.monitoring.context import stage
from src.monitoring.errors import RetrievalError
from src.retrieval import retrieval_trace
from src.retrieval.domains import GUIDE_CODES, explicit_domains
from src.retrieval.hybrid_search import HybridSearchResult, get_hybrid_searcher
from src.retrieval.parent_child import get_parent_child_fetcher
from src.retrieval.reranker import CrossEncoderReranker
from src.retrieval.self_query import ParsedQuery, extract_query_components
from src.security.content_safety import text_for_log

# Konstanta k pada Reciprocal Rank Fusion (RRF): setiap hasil pada peringkat r mendapat skor 1/(k + r).
# k = 60 adalah nilai umum pada literatur RRF; dipakai saat hasil beberapa kueri (search_queries) digabung.
MULTI_QUERY_RRF_K = 60


# Hasil akhir retrieval: daftar dokumen parent untuk LLM dan penanda apakah hasilnya kosong.
@dataclass
class RetrievalResult:
    """Hasil pencarian: dokumen parent dan tanda apakah kosong."""

    parent_documents: list[dict]
    is_empty: bool

    @property
    def num_docs(self) -> int:
        """Jumlah dokumen parent yang ditemukan."""
        return len(self.parent_documents)


def run_retrieval(
    query: str, rerank_query: str | None = None, search_queries: Sequence[str] | None = None
) -> RetrievalResult:
    """Jalankan seluruh pipeline retrieval untuk satu pertanyaan.

    Args:
        query: Pertanyaan yang sudah diselesaikan rujukannya.
        rerank_query: Query untuk reranker. Default sama dengan `query`.
        search_queries: Variasi query dari QueryPlan (bisa lebih dari satu
            jika pertanyaan dipecah). Query pertama menjadi cadangan utama.
    """
    settings = get_settings()
    rerank_query = rerank_query or query
    started_at = time.time()

    # Tahap 1 (self-query): tarik filter panduan/bab dari tiap kueri.
    parsed_queries = _parse_planned_queries(_normalize_search_queries(query, search_queries))

    # Tahap 2 (hybrid search): kata kunci + vektor, hasilnya child chunk.
    search_results = _run_hybrid_searches(parsed_queries)

    # Tahap 3: ganti child dengan parent-nya. Child = potongan kecil yang dicari; parent = bagian
    # utuh panduan yang memuatnya. Yang dikirim ke LLM adalah parent agar konteksnya lengkap.
    parents = _fetch_parents(search_results) if search_results else []
    if not parents:
        logger.info("Tidak ada dokumen yang ditemukan; retrieval berhenti.")
        retrieval_trace.record_final_documents([], scored_candidates=[])
        return RetrievalResult(parent_documents=[], is_empty=True)
    retrieval_trace.record_parent_candidates(parents)

    # Tahap 4: saring domain lalu batasi jumlah kandidat.
    candidates = _filter_candidate_domains(parents, rerank_query)[: settings.max_parent_for_rerank]

    # Tahap 5: pilih dokumen akhir. Jika reranker dimatikan di pengaturan (reranker_enabled=False)
    # atau kandidat terlalu sedikit, urutan hasil hybrid search dipakai langsung.
    if not settings.reranker_enabled:
        reranked, reason = [], "Reranker Disabled"
        final_results = _take_hybrid_order(candidates, settings.rerank_top_n, "disabled")
    elif len(candidates) <= settings.min_parent_for_rerank:
        reranked, reason = [], "Reranking Skipped"
        final_results = _take_hybrid_order(candidates, settings.rerank_top_n, "skipped")
    else:
        reranked, final_results, reason = _rerank(candidates, rerank_query, settings)

    retrieval_trace.record_final_documents(final_results, scored_candidates=reranked or candidates)
    retrieval_trace.record_reranked_candidates(reranked or final_results, final_results)
    logger.info(
        "Retrieval selesai [{:.2f}s]: {} child -> {} parent -> {} kandidat -> {} dokumen ({})",
        time.time() - started_at,
        len(search_results),
        len(parents),
        len(candidates),
        len(final_results),
        reason,
    )
    return RetrievalResult(parent_documents=final_results, is_empty=not final_results)


# ============================================================================
# Tahap 1: self-query
# ============================================================================


def _normalize_search_queries(
    primary_query: str, search_queries: Sequence[str] | None
) -> list[str]:
    """Buang kueri kosong dan kembar tanpa mengubah urutannya."""
    # Jika rencana tidak membawa search_queries, pakai kueri utama saja.
    candidates = (query.strip() for query in search_queries or (primary_query,))
    return list(dict.fromkeys(query for query in candidates if query)) or [primary_query]


def _parse_planned_queries(planned_queries: list[str]) -> list[ParsedQuery]:
    """Ubah setiap kueri menjadi ParsedQuery berisi filter panduan/bab."""
    with stage("self_query"):
        parsed_queries = [extract_query_components(query) for query in planned_queries]
    retrieval_trace.record_parsed_queries(parsed_queries)
    return parsed_queries


# ============================================================================
# Tahap 2: hybrid search
# ============================================================================


def _run_hybrid_searches(parsed_queries: list[ParsedQuery]) -> list[HybridSearchResult]:
    """Cari child chunk untuk setiap kueri, lalu gabungkan hasilnya.

    - Satu kueri gagal masih boleh; semua kueri gagal -> RetrievalError.
    - Hasil beberapa kueri digabung dengan RRF (_merge_search_results),
      lalu child yang isinya kembar dibuang.
    """
    searcher = get_hybrid_searcher()
    search_batches: list[list[HybridSearchResult]] = []
    # Kueri mana saja yang menemukan tiap child (untuk diagnosis).
    matched_queries: dict[str, set[str]] = defaultdict(set)
    last_error: Exception | None = None

    for parsed in parsed_queries:
        try:
            batch = searcher.search(query=parsed.semantic_query, filters=parsed.filters)
        except Exception as exc:
            logger.error("Pencarian untuk '{}' gagal: {}", text_for_log(parsed.semantic_query), exc)
            last_error = exc
            continue
        search_batches.append(batch)
        for candidate in batch:
            matched_queries[candidate.child_id].add(parsed.semantic_query)

    # Gagal total hanya bila SEMUA kueri gagal; satu kueri gagal masih bisa ditutup kueri lain.
    if not search_batches:
        raise RetrievalError(
            "Seluruh pencarian retrieval gagal karena dependency tidak tersedia"
        ) from last_error

    results = _deduplicate_equivalent_child_content(_merge_search_results(search_batches))
    retrieval_trace.record_search_candidates(results, matched_queries)
    return results


def _merge_search_results(
    search_batches: list[list[HybridSearchResult]],
) -> list[HybridSearchResult]:
    """Gabungkan hasil beberapa kueri dengan Reciprocal Rank Fusion (RRF).

    Bila kuerinya hanya satu, skor asli dari pencarian dipertahankan.
    """
    best_by_child: dict[str, HybridSearchResult] = {}
    fused_scores: dict[str, float] = defaultdict(float)

    # Hasil berperingkat sama dari semua kueri dibaca bergantian, sehingga tiap kueri
    # mendapat prioritas yang setara saat skornya seri.
    for rank, same_rank in enumerate(zip_longest(*search_batches), start=1):
        for result in same_rank:
            if result is None or not result.child_id:
                continue
            # Rumus RRF: tiap kemunculan child pada suatu peringkat menambah skor 1/(60 + peringkat).
            # Child yang ditemukan beberapa kueri sekaligus mendapat skor lebih tinggi.
            fused_scores[result.child_id] += 1.0 / (MULTI_QUERY_RRF_K + rank)
            existing = best_by_child.get(result.child_id)
            if existing is None or result.hybrid_score > existing.hybrid_score:
                best_by_child[result.child_id] = result

    if len(search_batches) > 1:
        # Ganti skor hybrid dengan skor gabungan RRF.
        for child_id, result in best_by_child.items():
            result.hybrid_score = fused_scores[child_id]
            result.score_source = "multi_query_rrf"

    # Urutkan dari skor tertinggi; bila sama, yang lebih dulu muncul tetap di depan.
    return sorted(best_by_child.values(), key=lambda result: result.hybrid_score, reverse=True)


def _deduplicate_equivalent_child_content(
    search_results: list[HybridSearchResult],
) -> list[HybridSearchResult]:
    """Buang child yang isinya kembar, hanya di dalam parent dan sumber yang sama.

    Aturan yang sama persis di PI dan KKP tetap dianggap dua bukti berbeda, karena
    jawaban perbandingan harus bisa mengutip kedua panduan.
    """
    unique: list[HybridSearchResult] = []
    seen: set[tuple[str, str, str]] = set()
    for result in search_results:
        # Samakan huruf kecil/besar dan spasi agar teks yang sama persis terdeteksi kembar.
        normalized = " ".join(result.document.page_content.casefold().split())
        identity = (result.document.metadata.get("source") or "", result.parent_id, normalized)
        if normalized and identity in seen:
            continue
        seen.add(identity)
        unique.append(result)
    return unique


# ============================================================================
# Tahap 3 dan 4: ambil parent, saring domain
# ============================================================================


def _fetch_parents(search_results: list[HybridSearchResult]) -> list[dict]:
    """Ambil parent chunk dari child yang ditemukan."""
    with stage("parent_assembly"):
        return get_parent_child_fetcher().fetch_parents(search_results)


def _filter_candidate_domains(parents: list[dict], query: str) -> list[dict]:
    """Saring kandidat menurut panduan yang disebut eksplisit pada pertanyaan (mis. KKP).

    Urutan hasil pencarian tidak diubah, dan parent tanpa metadata domain dipertahankan.
    Jika semuanya terbuang, daftar awal dikembalikan agar jawaban tetap punya bahan.
    """
    wanted = {GUIDE_CODES[name] for name in explicit_domains(query)}
    if not wanted:
        return parents
    matching = [
        parent for parent in parents if not parent.get("domain") or parent["domain"] in wanted
    ]
    return matching or parents


# ============================================================================
# Tahap 5: pemilihan dokumen akhir
# ============================================================================


def _take_hybrid_order(candidates: list[dict], top_n: int, method: str) -> list[dict]:
    """Ambil `top_n` teratas menurut urutan hybrid search, tanpa cross-encoder."""
    # dict disalin agar data kandidat tidak berubah.
    return [
        {**document, "score_source": "hybrid", "rerank_method": method}
        for document in candidates[:top_n]
    ]


def _rerank(
    candidates: list[dict], query: str, settings: Settings
) -> tuple[list[dict], list[dict], str]:
    """Nilai ulang kandidat dengan cross-encoder, lalu pilih yang terbaik.

    Jika reranker error, kembali ke urutan hybrid supaya chatbot tetap bisa menjawab.

    Returns:
        (semua kandidat berskor cross-encoder, dokumen terpilih, alasan pemilihan)
    """
    with stage("reranking"):
        try:
            # Semua kandidat diberi skor untuk keperluan diagnosis; pembatasan jumlah
            # dokumen akhir dilakukan di _select_reranked_documents().
            reranked = CrossEncoderReranker().rerank(query, candidates)
        except Exception as exc:
            logger.warning("Reranking gagal, memakai urutan hybrid: {}", exc)
            fallback = [
                {
                    **document,
                    "cross_encoder_score": document.get("best_child_score", 0.0),
                    "score_source": "hybrid_fallback",
                    "rerank_method": "fallback",
                }
                for document in candidates[: settings.rerank_top_n]
            ]
            return [], fallback, "Reranking Failed (Fallback)"

        for document in reranked:
            document["score_source"] = document["rerank_method"] = "cross_encoder"
        final_results, reason, _ = _select_reranked_documents(reranked, settings)
        return reranked, final_results, reason


def _select_reranked_documents(
    reranked: list[dict], settings: Settings
) -> tuple[list[dict], str, float]:
    """Terapkan gerbang bukti dan beri alasan pada setiap kandidat (diterima/ditolak)."""
    if not reranked:
        return [], "No documents reranked", 0.0

    top_score = float(reranked[0].get("cross_encoder_score", 0.0))
    # Gerbang bukti: jika skor teratas di bawah batas minimum, tidak ada dokumen yang dipakai.
    below_minimum = (
        settings.rerank_min_top_score is not None and top_score < settings.rerank_min_top_score
    )
    # Dokumen lain hanya diterima jika skornya tidak terpaut lebih dari rerank_relative_gap dari skor teratas.
    minimum_score = top_score - settings.rerank_relative_gap

    final_results: list[dict] = []
    for document in reranked:
        if below_minimum:
            document["selection_reason"] = "minimum_top_score"
        elif document.get("cross_encoder_score", 0.0) < minimum_score:
            document["selection_reason"] = "relative_gap"
        elif len(final_results) >= settings.rerank_top_n:
            document["selection_reason"] = "outside_top_n"
        else:
            document["selection_reason"] = "accepted"
            final_results.append(document)

    reason = "Minimum Evidence Triggered" if below_minimum else "Adaptive Relative Gap"
    return final_results, reason, top_score
