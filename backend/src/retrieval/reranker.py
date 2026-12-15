"""Penilaian ulang (rerank) dokumen dengan cross-encoder."""

from __future__ import annotations

import os
import threading
from functools import lru_cache
from typing import Any

from loguru import logger

from config.settings import get_settings

DEFAULT_MAX_CONTENT_CHARS = 2000
# Judul dokumen tetap disertakan ketika potongan terbaik berada di tengah teks panjang.
_MAX_PREFIX_CHARS = 240
_PUNCTUATION = ".,?!:;()[]{}\"'"

_model_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load_model(model_name: str) -> Any:
    """Muat model cross-encoder sekali saja; pustakanya berat, jadi baru diimpor di sini."""
    settings = get_settings()
    if settings.hf_token:
        os.environ.setdefault("HF_TOKEN", settings.hf_token)
        os.environ.setdefault("HUGGINGFACE_HUB_TOKEN", settings.hf_token)

    from sentence_transformers import CrossEncoder

    logger.info("Memuat model cross-encoder: {}", model_name)
    return CrossEncoder(model_name)


class CrossEncoderReranker:
    """Urutkan dokumen menurut skor relevansi cross-encoder, tanpa tambahan skor manual."""

    def __init__(self) -> None:
        self.model_name = get_settings().cross_encoder_model
        self.max_content_chars = DEFAULT_MAX_CONTENT_CHARS

    def warmup(self) -> None:
        """Muat model ke memori sebelum pertanyaan pertama datang."""
        self._get_model()

    def rerank(self, query: str, documents: list[dict]) -> list[dict]:
        """Kembalikan salinan semua dokumen beserta `cross_encoder_score`, dari skor tertinggi."""
        if not documents:
            return []

        scored_documents = [dict(document) for document in documents]
        pairs, truncated_count = self._build_pairs(query, scored_documents)
        logger.info("Cross-encoder menilai {} dokumen ({} dipotong)", len(pairs), truncated_count)

        for document, score in zip(scored_documents, self._get_model().predict(pairs)):
            document["cross_encoder_score"] = float(score)
        return sorted(
            scored_documents, key=lambda document: document["cross_encoder_score"], reverse=True
        )

    def _get_model(self) -> Any:
        """Muat model cross-encoder sekali saja, aman dari pemuatan ganda."""
        # Kunci mencegah dua permintaan pertama memuat model bersamaan.
        with _model_lock:
            return _load_model(self.model_name)

    def _build_pairs(self, query: str, documents: list[dict]) -> tuple[list[list[str]], int]:
        """Susun pasangan [kueri, isi dokumen] dan catat cara isinya dipotong pada dokumen.

        Returns:
            (pasangan untuk model, jumlah dokumen yang dipotong)
        """
        pairs: list[list[str]] = []
        truncated_count = 0
        for document in documents:
            text = self._document_text(document)
            content, window_start = self._select_relevant_window(
                query, text, self.max_content_chars
            )
            truncated = len(text) > self.max_content_chars
            truncated_count += truncated
            document.update(
                rerank_original_chars=len(text),
                rerank_input_chars=len(content),
                rerank_truncated=truncated,
                rerank_window_start=window_start,
                rerank_evidence_source=(
                    "matched_children" if document.get("matched_child_documents") else "parent"
                ),
            )
            pairs.append([query, content])
        return pairs, truncated_count

    @staticmethod
    def _document_text(document: dict) -> str:
        """Susun teks yang dinilai: judul dokumen dan child yang cocok saat pencarian.

        Child dipakai karena bagian itulah yang membuat parent terpilih, termasuk bila
        letaknya di akhir parent yang panjang. Tanpa child, isi parent dipakai utuh.
        """
        evidence = [
            "\n".join([*_headings(child), content])
            for child in document.get("matched_child_documents") or []
            if (content := str(child.get("content") or "").strip())
        ]
        content = "\n\n".join(evidence) or str(document.get("content") or "")
        return "\n\n".join([*_headings(document), content])

    @staticmethod
    def _select_relevant_window(query: str, content: str, max_chars: int) -> tuple[str, int]:
        """Ambil potongan teks yang paling banyak memuat kata pada kueri.

        Returns:
            (potongan teks, posisi awalnya di dalam `content`)
        """
        words = (word.strip(_PUNCTUATION) for word in query.casefold().split())
        terms = {word for word in words if len(word) >= 3}
        if len(content) <= max_chars or not terms:
            return content[:max_chars], 0

        # Sisakan ruang untuk awalan berisi judul, sisanya untuk potongan yang relevan.
        prefix_budget = min(_MAX_PREFIX_CHARS, max_chars // 5)
        body_budget = max_chars - prefix_budget - 5
        last_start = max(len(content) - body_budget, 0)
        starts = [*range(0, last_start + 1, max(body_budget // 2, 1)), last_start]

        def relevance(start: int) -> tuple[int, int, int]:
            """Hitung kecocokan kata kunci pada satu jendela teks."""
            window = content[start : start + body_budget].casefold()
            counts = [window.count(term) for term in terms]
            # Utamakan ragam kata yang cocok, lalu jumlah kemunculan, lalu posisi paling awal.
            return sum(count > 0 for count in counts), sum(counts), -start

        best_start = max(starts, key=relevance)
        if best_start == 0:
            return content[:max_chars], 0

        prefix = content[:prefix_budget].rstrip()
        window = content[best_start : best_start + body_budget].strip()
        return f"{prefix}\n…\n{window}"[:max_chars], best_start


def _headings(item: dict) -> list[str]:
    """Judul dan bab tanpa pengulangan bila keduanya sama."""
    headings = (str(item.get(key) or "").strip() for key in ("title", "section"))
    return list(dict.fromkeys(heading for heading in headings if heading))
