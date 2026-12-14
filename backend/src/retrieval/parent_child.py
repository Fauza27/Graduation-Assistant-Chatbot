"""Ambil parent document dari child chunk yang ditemukan."""

# Konsep parent-child: buku panduan dipotong menjadi parent (bagian besar, mis. satu subbab)
# dan child (potongan kecil di dalam parent). Child dipakai untuk pencarian karena lebih spesifik,
# sedangkan parent dikirim ke LLM karena konteksnya lebih lengkap.
from __future__ import annotations

import time
from dataclasses import dataclass, field
from functools import lru_cache

from loguru import logger
from supabase import Client

from config.settings import get_settings
from src.database import get_supabase_client
from src.monitoring.errors import RetrievalError
from src.retrieval.hybrid_search import HybridSearchResult
from src.utils.page_sorting import smart_page_sort_key


# Ringkasan child yang cocok untuk satu parent: skor terbaik, daftar id child, dan isi child-nya.
@dataclass
class ParentMatchInfo:
    """Skor terbaik satu parent beserta child yang cocok dengannya."""

    best_score: float
    matched_children: list[str] = field(default_factory=list)
    matched_child_documents: list[dict] = field(default_factory=list)
    score_source: str = "rrf"


class ParentChildFetcher:
    """Kelompokkan child menurut parent-nya, ambil isi parent, lalu tempelkan info pencarian."""

    def __init__(self, supabase_client: Client | None = None) -> None:
        self._supabase = supabase_client or get_supabase_client()
        # Nama tabel parent chunk di Supabase.
        self._parent_table = get_settings().table_parent_chunks

    def fetch_parents(self, search_results: list[HybridSearchResult]) -> list[dict]:
        """Kembalikan parent beserta info pencariannya, diurutkan dari skor tertinggi."""
        parent_matches = self._aggregate_parent_matches(search_results)
        if not parent_matches:
            logger.warning("Tidak ada parent_id valid dari hasil pencarian")
            return []
        logger.info(
            "De-duplikasi: {} children → {} unique parents",
            len(search_results),
            len(parent_matches),
        )

        parents = self._fetch_parent_rows(list(parent_matches))
        # Tempelkan informasi pencarian (skor, child, halaman) ke setiap parent.
        self._attach_metadata(parents, parent_matches)
        # Urutkan parent berdasarkan skor child terbaiknya, dari yang tertinggi.
        parents.sort(key=lambda parent: parent.get("best_child_score", 0.0), reverse=True)

        if parents:
            logger.info(
                "Fetched {} parent chunks. Top parent: '{}' (score={:.4f}, pages={})",
                len(parents),
                parents[0].get("title", ""),
                parents[0].get("best_child_score", 0.0),
                parents[0].get("matched_pages", []),
            )
        return parents

    @staticmethod
    def _aggregate_parent_matches(
        search_results: list[HybridSearchResult],
    ) -> dict[str, ParentMatchInfo]:
        """Kelompokkan child menurut parent_id (beberapa child bisa berasal dari parent yang sama)."""
        matches: dict[str, ParentMatchInfo] = {}
        for result in search_results:
            # Child tanpa parent_id dilewati.
            if not result.parent_id:
                logger.warning("Child '{}' has no parent_id", result.child_id)
                continue

            info = matches.setdefault(
                result.parent_id,
                ParentMatchInfo(best_score=result.hybrid_score, score_source=result.score_source),
            )
            info.best_score = max(info.best_score, result.hybrid_score)
            info.matched_children.append(result.child_id)
            # Isi child disimpan apa adanya karena menjadi bukti untuk reranker.
            metadata = result.document.metadata
            info.matched_child_documents.append(
                {
                    "id": result.child_id,
                    "title": metadata.get("title", ""),
                    "section": metadata.get("section", ""),
                    "pages": list(metadata.get("pages") or []),
                    "content": result.document.page_content,
                    "hybrid_score": result.hybrid_score,
                }
            )
        return matches

    def _fetch_parent_rows(self, parent_ids: list[str]) -> list[dict]:
        """Ambil isi parent dari database."""
        started_at = time.time()
        try:
            # Setara dengan SELECT * FROM tabel_parent WHERE parent_id IN (...).
            parents = (
                self._supabase.table(self._parent_table)
                .select("*")
                .in_("parent_id", parent_ids)
                .execute()
                .data
                or []
            )
        except Exception as exc:
            logger.error("Gagal mengambil parent documents: {}", exc)
            raise RetrievalError("Gagal mengambil parent documents") from exc
        logger.info("[Profile] Supabase Parent Fetch: {:.2f}s", time.time() - started_at)

        # Catat bila ada parent_id yang tidak ditemukan di database.
        missing_ids = set(parent_ids) - {parent["parent_id"] for parent in parents}
        if missing_ids:
            logger.warning("Parent IDs not found in DB: {}", missing_ids)
        return parents

    @staticmethod
    def _attach_metadata(parents: list[dict], parent_matches: dict[str, ParentMatchInfo]) -> None:
        """Tempelkan skor, child yang cocok, dan halamannya ke setiap parent."""
        for parent in parents:
            match = parent_matches[parent["parent_id"]]
            # Halaman yang cocok = gabungan halaman semua child, diurutkan sesuai penomoran buku.
            matched_pages = {
                page for child in match.matched_child_documents for page in child.get("pages", [])
            }
            parent.update(
                best_child_score=match.best_score,
                matched_children=match.matched_children,
                matched_child_documents=match.matched_child_documents,
                score_source=match.score_source,
                search_score_source=match.score_source,
                matched_pages=sorted(matched_pages, key=smart_page_sort_key),
            )


@lru_cache(maxsize=1)
def get_parent_child_fetcher() -> ParentChildFetcher:
    """Satu ParentChildFetcher untuk seluruh proses."""
    return ParentChildFetcher()
