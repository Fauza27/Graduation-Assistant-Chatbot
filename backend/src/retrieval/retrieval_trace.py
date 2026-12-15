"""Catatan monitoring tahap retrieval.

Isi berkas ini hanya mengubah kandidat dokumen menjadi data ringkas untuk
`request_metrics` dan jejak eksekusi. Alur pencariannya ada di pipeline.py.
"""

from __future__ import annotations

from collections.abc import Collection

from src.monitoring.context import set_field
from src.retrieval.hybrid_search import HybridSearchResult
from src.retrieval.self_query import ParsedQuery
from src.retrieval.source_utils import detect_panduan_type


def record_parsed_queries(parsed_queries: list[ParsedQuery]) -> None:
    """Catat hasil self-query dan panduan yang terdeteksi (satu nama, MULTI_DOMAIN, atau UNKNOWN)."""
    domains = {
        detect_panduan_type({"source": parsed.detected_source})
        for parsed in parsed_queries
        if parsed.detected_source
    }
    domain = "MULTI_DOMAIN" if len(domains) > 1 else next(iter(domains), "UNKNOWN")

    set_field(
        domain_detected=domain,
        self_query_results=[
            {
                "original_query": parsed.original_query,
                "semantic_query": parsed.semantic_query,
                "filters": dict(parsed.filters),
                "detected_source": parsed.detected_source,
                "detected_section": parsed.detected_section,
                "confidence": parsed.confidence,
            }
            for parsed in parsed_queries
        ],
    )


def record_search_candidates(
    candidates: list[HybridSearchResult], matched_queries: dict[str, set[str]]
) -> None:
    """Catat child chunk yang ditemukan: peringkat, skor, dan kueri yang menemukannya."""
    set_field(
        num_docs_retrieved=len(candidates),
        search_candidates=[
            {
                "rank": rank,
                "child_id": candidate.child_id,
                "parent_id": candidate.parent_id,
                "score": round(float(candidate.hybrid_score), 8),
                "score_source": candidate.score_source,
                "title": candidate.document.metadata.get("title", ""),
                "section": candidate.document.metadata.get("section", ""),
                "pages": candidate.document.metadata.get("pages", []),
                "source": candidate.document.metadata.get("source", ""),
                "matched_queries": sorted(matched_queries.get(candidate.child_id, ())),
            }
            for rank, candidate in enumerate(candidates, start=1)
        ],
    )


def record_parent_candidates(parents: list[dict]) -> None:
    """Catat semua parent sebelum disaring menurut domain."""
    accepted_ids = {str(parent.get("parent_id", "")) for parent in parents}
    set_field(parent_candidates=_describe_parents(parents, accepted_ids))


def record_final_documents(final_results: list[dict], scored_candidates: list[dict]) -> None:
    """Catat dokumen yang dipakai menjawab beserta seluruh kandidat yang dinilai."""
    # Skor cross-encoder hanya ada bila reranker aktif; jika tidak, nilainya None.
    scores = [
        float(document["cross_encoder_score"])
        for document in final_results
        if document.get("score_source") == "cross_encoder"
    ]
    accepted_ids = {document.get("parent_id", "") for document in final_results}
    set_field(
        is_no_relevant_doc=not final_results,
        num_docs_after_rerank=len(final_results),
        top_cross_encoder_score=max(scores, default=None),
        avg_cross_encoder_score=sum(scores) / len(scores) if scores else None,
        retrieved_parent_ids=[document.get("parent_id", "") for document in final_results],
        retrieval_detail=_describe_scores(scored_candidates, accepted_ids),
    )


def record_reranked_candidates(candidates: list[dict], final_results: list[dict]) -> None:
    """Catat kandidat setelah tahap rerank dan tandai mana yang diterima."""
    accepted_ids = {str(document.get("parent_id", "")) for document in final_results}
    set_field(reranked_candidates=_describe_parents(candidates, accepted_ids))


def _describe_scores(candidates: list[dict], accepted_ids: Collection[str]) -> list[dict]:
    """Ringkasan skor per kandidat untuk kolom JSONB `retrieval_detail`."""
    return [
        {
            "parent_id": candidate.get("parent_id", ""),
            "title": candidate.get("title") or candidate.get("section") or "",
            "score": round(
                float(candidate.get("cross_encoder_score", candidate.get("best_child_score", 0.0))),
                4,
            ),
            "score_source": candidate.get("score_source", "cross_encoder"),
            "rerank_method": candidate.get("rerank_method", "cross_encoder"),
            "search_score_source": candidate.get("search_score_source", "rrf"),
            "accepted": candidate.get("parent_id", "") in accepted_ids,
        }
        for candidate in candidates
    ]


def _describe_parents(parents: list[dict], accepted_ids: Collection[str]) -> list[dict]:
    """Rincian kandidat parent untuk jejak eksekusi, tanpa menyalin isi dokumennya."""
    return [
        {
            "rank": rank,
            "parent_id": str(parent.get("parent_id", "")),
            "title": parent.get("title", ""),
            "section": parent.get("section", ""),
            "domain": parent.get("domain", ""),
            "matched_children": parent.get("matched_children", []),
            "matched_pages": parent.get("matched_pages", []),
            "search_score": parent.get("best_child_score"),
            "rerank_score": parent.get("cross_encoder_score"),
            "score_source": parent.get("score_source", ""),
            "rerank_method": parent.get("rerank_method", ""),
            "selection_reason": parent.get("selection_reason", ""),
            "rerank_original_chars": parent.get("rerank_original_chars"),
            "rerank_input_chars": parent.get("rerank_input_chars"),
            "rerank_truncated": parent.get("rerank_truncated"),
            "rerank_evidence_source": parent.get("rerank_evidence_source"),
            "rerank_window_start": parent.get("rerank_window_start"),
            "accepted": str(parent.get("parent_id", "")) in accepted_ids,
        }
        for rank, parent in enumerate(parents, start=1)
    ]
