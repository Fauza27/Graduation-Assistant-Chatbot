"""
Tests for AI services (Retrieval-First Architecture).
"""

import pytest
from unittest.mock import Mock, patch

from src.services.ai_services import (
    chat,
    get_or_create_memory,
    clear_session,
    get_session_stats,
)
from src.generation.memory import ConversationMemory
from src.retrieval.pipeline import RetrievalResult


class TestAIServices:

    def test_get_or_create_memory_new_session(self):
        """Test creating new memory for new session."""
        session_id = "test_session_1"
        memory = get_or_create_memory(session_id)

        assert isinstance(memory, ConversationMemory)
        assert memory.max_history_tokens == 2500
        assert len(memory.turns) == 0

    def test_get_or_create_memory_existing_session(self):
        """Test getting existing memory."""
        session_id = "test_session_2"

        # Create first time
        memory1 = get_or_create_memory(session_id)
        memory1.add_user_turn("Test question")

        # Get second time - should retrieve the updated memory
        memory2 = get_or_create_memory(session_id)

        assert len(memory2.turns) == 1
        assert memory2.turns[0].content == "Test question"

    def test_clear_session_existing(self):
        """Test clearing existing session."""
        session_id = "test_session_3"

        memory = get_or_create_memory(session_id)
        from src.services.ai_services import _save_memory_if_needed
        _save_memory_if_needed(session_id, memory)

        result = clear_session(session_id)
        assert isinstance(result, bool)

        new_memory = get_or_create_memory(session_id)
        assert len(new_memory.turns) == 0

    def test_clear_session_nonexistent(self):
        """Test clearing non-existent session."""
        result = clear_session("nonexistent_session_xyz")
        assert result is False

    def test_get_session_stats(self):
        """Test getting session statistics."""
        stats = get_session_stats()
        assert "storage_type" in stats
        assert any(k.startswith("active_sessions") for k in stats)

    def test_chat_empty_query(self):
        """Test chat with empty query."""
        result = chat("", "test_session", username="testuser")

        assert result["answer"] == "Pertanyaan tidak boleh kosong."
        assert result["num_docs"] == 0
        assert result["error"] == "empty_query"

    def test_chat_missing_session_id(self):
        """Test chat with missing session ID."""
        result = chat("Test question", "", username="testuser")

        assert result["answer"] == "Session ID diperlukan."
        assert result["num_docs"] == 0
        assert result["error"] == "missing_session_id"

    @patch("src.services.ai_services.get_rag_generator")
    @patch("src.retrieval.pipeline.run_retrieval")
    def test_chat_rag_flow(self, mock_run_retrieval, mock_get_rag_generator):
        """Test standard RAG chat flow."""
        mock_retrieval_result = RetrievalResult(
            parent_documents=[
                {
                    "parent_id": "parent-1",
                    "title": "Panduan KKP",
                    "section": "BAB II",
                    "content": "Syarat KKP adalah lulus 100 SKS.",
                    "cross_encoder_score": 0.85,
                    "matched_pages": [10, 11],
                }
            ],
            is_empty=False,
        )
        mock_run_retrieval.return_value = mock_retrieval_result

        mock_generator = Mock()
        mock_generator.generate.return_value = {
            "answer": "Syarat KKP adalah minimal 100 SKS.",
            "prompt_tokens": 100,
            "completion_tokens": 20,
        }
        mock_get_rag_generator.return_value = mock_generator

        result = chat(
            query="apa syarat kkp?",
            session_id="test_session_rag",
            username="testuser",
        )

        assert result["answer"] == "Syarat KKP adalah minimal 100 SKS."
        assert result["num_docs"] == 1
        assert len(result["sources"]) == 1
        assert result["sources"][0]["title"] == "Panduan KKP"
        mock_run_retrieval.assert_called_once_with(
            query="apa syarat kkp?",
            rerank_query="apa syarat kkp?",
            search_queries=("apa syarat kkp?",),
        )

    def test_chat_exception_handling(self):
        """Test chat exception handling on unexpected runtime error."""
        with patch(
            "src.retrieval.query_planner.normalize_query",
            side_effect=RuntimeError("Unexpected error"),
        ):
            result = chat("Test question", "test_session_err", username="testuser")

            assert "terjadi kesalahan" in result["answer"].lower()
            assert result["num_docs"] == 0
            assert result["error"] == "Unexpected error"
            assert result["error_type"] == "RuntimeError"

    @patch("src.services.ai_services.get_rag_generator")
    @patch("src.retrieval.pipeline.run_retrieval")
    def test_ambiguous_exam_waits_for_scope_then_resumes_original_question(
        self, mock_run_retrieval, mock_get_rag_generator
    ):
        session_id = "test_session_exam_clarification"
        question = "Kalau sudah dapat persetujuan dosen, berapa hari batas untuk seminar?"
        mock_run_retrieval.return_value = RetrievalResult([], is_empty=True)
        mock_get_rag_generator.return_value.generate.return_value = {
            "answer": "Jawaban untuk seminar KKP.",
            "sources": [],
        }

        clarification = chat(question, session_id, username="testuser")

        assert clarification["answer"].endswith("?")
        assert "KKP" in clarification["answer"]
        assert clarification["num_docs"] == 0
        assert clarification["sources"] == []
        mock_run_retrieval.assert_not_called()
        mock_get_rag_generator.assert_not_called()

        result = chat("KKP", session_id, username="testuser")

        assert result["answer"] == "Jawaban untuk seminar KKP."
        assert result["rewrite_method"] == "Rule"
        resolved = mock_run_retrieval.call_args.kwargs["query"]
        assert "berapa hari batas untuk seminar" in resolved
        assert "KKP" in resolved

    @patch("src.services.ai_services.get_rag_generator")
    @patch("src.retrieval.pipeline.run_retrieval")
    def test_semhas_answers_with_ta_sources_before_asking_and_resumes_question(
        self, mock_run_retrieval, mock_get_rag_generator
    ):
        from src.retrieval.query_planner import TA_GUIDE_FOLLOW_UP

        session_id = "test_session_semhas_answer_first"
        docs = [
            {"title": "Panduan KKP", "domain": "KKP"},
            {"title": "Panduan Skripsi", "domain": "SKRIPSI"},
            {"title": "Panduan Non-Skripsi", "domain": "NON_SKRIPSI"},
        ]
        mock_run_retrieval.return_value = RetrievalResult(docs, is_empty=False)
        generate = mock_get_rag_generator.return_value.generate
        generate.return_value = {
            "answer": "Sumber: Buku Panduan Skripsi. Ketentuan video tercantum pada panduan.",
            "sources": [docs[1]],
        }

        first = chat("Apa aturan video semhas?", session_id, username="testuser")

        assert first["answer"].startswith("Sumber: Buku Panduan Skripsi.")
        assert first["answer"].endswith(TA_GUIDE_FOLLOW_UP)
        assert first["sources"][0]["domain"] == "SKRIPSI"
        assert generate.call_args.kwargs["context_documents"] == docs[1:]
        assert generate.call_args.kwargs["ta_guide_unselected"]

        mock_run_retrieval.return_value = RetrievalResult([docs[2]], is_empty=False)
        generate.return_value = {
            "answer": "Sumber: Buku Panduan Non-Skripsi. Ketentuan video tercantum pada panduan.",
            "sources": [docs[2]],
        }
        second = chat("Non-Skripsi", session_id, username="testuser")

        assert TA_GUIDE_FOLLOW_UP not in second["answer"]
        assert second["sources"][0]["domain"] == "NON_SKRIPSI"
        assert not generate.call_args.kwargs["ta_guide_unselected"]
        assert "aturan video seminar hasil" in mock_run_retrieval.call_args.kwargs["query"]
        assert mock_run_retrieval.call_args.kwargs["query"].endswith("Tugas Akhir Non Skripsi?")

    @patch("src.services.ai_services.get_rag_generator")
    @patch("src.retrieval.pipeline.run_retrieval")
    def test_pdd_without_ta_evidence_does_not_generate_using_kkp(
        self, mock_run_retrieval, mock_get_rag_generator
    ):
        mock_run_retrieval.return_value = RetrievalResult(
            [{"title": "Panduan KKP", "domain": "KKP"}], is_empty=False
        )

        result = chat("Kapan jadwal pdd?", "test_session_pdd_no_evidence", username="testuser")

        assert result["answer"].startswith("Saya belum menemukan informasi")
        assert result["answer"].endswith("TA Skripsi atau TA Non-Skripsi?")
        assert not result["sources"]
        mock_get_rag_generator.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__])
