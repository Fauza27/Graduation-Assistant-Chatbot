"""Pencarian hybrid: kata kunci (FTS/BM25) digabung dengan makna (vektor) di Supabase."""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from loguru import logger
from supabase import Client

from config.settings import get_settings
from src.database import get_supabase_client
from src.generation.token_utils import count_tokens
from src.monitoring.context import set_field, stage
from src.monitoring.errors import RetrievalError
from src.monitoring.openai_client import build_instrumented_http_client
from src.monitoring.pricing import calculate_embedding_cost
from src.retrieval.query_expansion import expand_query
from src.security.content_safety import text_for_log

settings = get_settings()

# Ukuran vektor embedding. text-embedding-3-large dipangkas ke 2000 dimensi agar sama dengan
# ukuran embedding yang disimpan di Supabase (indeks vektor pgvector juga dibatasi 2000 dimensi).
EMBEDDING_DIMENSIONS = 2000
# Konstanta k RRF yang dikirim ke fungsi SQL hybrid_search di Supabase.
RRF_K = 60


# Satu hasil pencarian = satu child chunk beserta skor dan id parent-nya.
@dataclass
class HybridSearchResult:
    """Satu child chunk hasil pencarian hybrid atau cadangannya."""

    document: Document
    hybrid_score: float
    child_id: str
    parent_id: str
    score_source: str = "rrf"


# HybridSearcher menggabungkan pencarian kata kunci (Full-Text Search/BM25) dan pencarian makna (vektor).
# Penggabungan peringkat keduanya dilakukan di Supabase dengan RRF berbobot (fts_weight dan vector_weight).
class HybridSearcher:
    """Cari child chunk di Supabase.

    Jalur normal memakai fungsi SQL `hybrid_search`. Ada dua cadangan: pencarian kata
    kunci saja bila embedding gagal, dan pencarian vektor saja bila hybrid kosong/gagal.
    Perluasan kueri hanya berlaku untuk kata kunci; vektor selalu memakai kueri asli.
    """

    def __init__(self, supabase_client: Client | None = None) -> None:
        self._supabase = supabase_client or get_supabase_client()
        # Model embedding OpenAI untuk mengubah teks pertanyaan menjadi vektor.
        self._embedder = OpenAIEmbeddings(
            model=settings.embedding_model,
            api_key=settings.open_api_key,
            dimensions=EMBEDDING_DIMENSIONS,
            http_client=build_instrumented_http_client(),
        )

    def warmup(self) -> None:
        """Buka koneksi ke layanan embedding sebelum pertanyaan pertama datang."""
        self._embedder.embed_query("warmup")

    def search(self, query: str, filters: dict[str, str] | None = None) -> list[HybridSearchResult]:
        """Cari child chunk untuk satu kueri, diurutkan dari skor tertinggi."""
        filters = filters or {}
        match_count = settings.retrieval_top_k
        # Perluasan kueri (sinonim/istilah) hanya untuk pencarian kata kunci.
        expanded_query = expand_query(query)
        logger.info(
            "Hybrid search: '{}' | kata kunci='{}' | filters={} | top_k={}",
            text_for_log(query),
            text_for_log(expanded_query, preview_length=150),
            filters,
            match_count,
        )

        query_embedding = self._create_embedding(query)
        if query_embedding is None:
            # Embedding gagal (mis. layanan OpenAI bermasalah): tetap cari dengan kata kunci saja.
            rows = self._fts_fallback(expanded_query, filters, match_count)
            score_source = "fts_only_fallback"
        else:
            rows, score_source = self._execute_search(
                expanded_query, query_embedding, filters, match_count
            )

        results = [self._to_result(row, score_source) for row in rows]
        logger.info(
            "Hybrid search selesai: {} hasil (source={}, teratas={})",
            len(results),
            score_source,
            results[0].child_id if results else "-",
        )
        set_field(num_docs_retrieved=len(results))
        return results

    def _create_embedding(self, query: str) -> list[float] | None:
        """Ubah kueri menjadi vektor dan catat biayanya; None bila layanan embedding gagal."""
        started_at = time.time()
        try:
            with stage("embedding"):
                embedding = self._embedder.embed_query(query)
        except Exception as exc:
            logger.error("Gagal menghitung embedding: {}", exc)
            return None
        logger.info("[Profile] Query Embedding: {:.2f}s", time.time() - started_at)

        # Hitung jumlah token kueri untuk mencatat biaya embedding.
        token_count = count_tokens(query, settings.embedding_model)
        set_field(
            embedding_tokens=token_count,
            embedding_cost_usd=calculate_embedding_cost(settings.embedding_model, token_count),
        )
        return embedding

    def _execute_search(
        self,
        expanded_query: str,
        query_embedding: list[float],
        filters: dict[str, str],
        match_count: int,
    ) -> tuple[list[dict[str, Any]], str]:
        """Jalankan hybrid search; bila kosong atau gagal, coba pencarian vektor saja."""
        hybrid_error: Exception | None = None
        rows: list[dict[str, Any]] = []
        started_at = time.time()
        try:
            with stage("retrieval"):
                # Parameter fungsi SQL hybrid_search: vektor kueri, teks kueri (sudah diperluas),
                # jumlah hasil, bobot kata kunci dan vektor, serta k RRF.
                rows = self._call_search(
                    "hybrid_search",
                    {
                        "query_embedding": query_embedding,
                        "query_text": expanded_query,
                        "match_count": match_count,
                        "fts_weight": settings.bm25_weight,
                        "vector_weight": settings.dense_weight,
                        "rrf_k": RRF_K,
                    },
                    filters,
                )
        except Exception as exc:
            logger.error("Hybrid search RPC gagal: {}", exc)
            hybrid_error = exc
        logger.info("[Profile] Supabase Hybrid RPC: {:.2f}s", time.time() - started_at)

        if rows:
            return rows, "rrf"

        logger.warning("Tidak ada hasil hybrid_search; mencoba pencarian vektor saja.")
        try:
            rows = self._call_search(
                "match_child_documents",
                {
                    "query_embedding": query_embedding,
                    "match_threshold": settings.dense_fallback_threshold,
                    "match_count": match_count,
                },
                filters,
                score_column="similarity",
            )
        except Exception as exc:
            logger.error("Fallback dense search RPC gagal: {}", exc)
            # Jika hybrid search sebelumnya juga error, laporkan bahwa keduanya gagal.
            failed = "Hybrid dan dense search" if hybrid_error else "Dense fallback"
            raise RetrievalError(f"{failed} database RPC gagal") from exc
        return rows, "dense_fallback"

    def _fts_fallback(
        self, expanded_query: str, filters: dict[str, str], match_count: int
    ) -> list[dict[str, Any]]:
        """Cadangan tanpa vektor: pencarian kata kunci (Full-Text Search) saja."""
        logger.warning("Embedding tidak tersedia; memakai pencarian kata kunci saja.")
        try:
            with stage("retrieval"):
                return self._call_search(
                    "search_fts_child_documents",
                    {"query_text": expanded_query, "match_count": match_count},
                    filters,
                    score_column="fts_rank",
                )
        except Exception as exc:
            logger.error("Fallback FTS search RPC gagal: {}", exc)
            raise RetrievalError("FTS fallback database RPC gagal") from exc

    def _call_search(
        self,
        function_name: str,
        params: dict[str, Any],
        filters: dict[str, str],
        score_column: str = "rrf_score",
    ) -> list[dict[str, Any]]:
        """Panggil satu fungsi pencarian SQL dengan filter bab/sumber dari self-query.

        Nama kolom skor tiap fungsi berbeda, jadi disamakan menjadi `rrf_score`.
        """
        response = self._supabase.rpc(
            function_name,
            {
                **params,
                "filter_section": filters.get("section"),
                "filter_source": filters.get("source"),
            },
        ).execute()
        return [{**row, "rrf_score": row.get(score_column, 0.0)} for row in response.data or []]

    @staticmethod
    def _to_result(row: dict[str, Any], score_source: str) -> HybridSearchResult:
        """Simpan isi child dan metadata (judul, bab, halaman, sumber) sebagai Document LangChain."""
        child_id, parent_id = row.get("id", ""), row.get("parent_id", "")
        return HybridSearchResult(
            document=Document(
                page_content=row.get("content", ""),
                metadata={
                    "child_id": child_id,
                    "parent_id": parent_id,
                    "title": row.get("title", ""),
                    "section": row.get("section", ""),
                    "pages": row.get("pages", []),
                    "source": row.get("source", ""),
                },
            ),
            hybrid_score=float(row["rrf_score"]),
            child_id=child_id,
            parent_id=parent_id,
            score_source=score_source,
        )


@lru_cache(maxsize=1)
def get_hybrid_searcher() -> HybridSearcher:
    """Satu HybridSearcher untuk seluruh proses, agar koneksi embedding dipakai ulang."""
    return HybridSearcher()
