"""Memori percakapan: ringkasan percakapan lama ditambah pesan-pesan terbaru."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from config.settings import get_settings
from src.generation.token_utils import count_tokens, truncate_to_tokens


@dataclass
class Turn:
    """Satu pesan user atau assistant dalam percakapan."""

    role: Literal["user", "assistant"]
    content: str
    # Hanya terisi pada data lama, dari versi sebelum pencarian dijalankan untuk semua pertanyaan.
    intent: str | None = None
    retrieved_doc_contents: list[str] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class ConversationMemory:
    """Percakapan satu sesi dengan jumlah token terbatas.

    ``max_history_tokens`` membatasi gabungan ringkasan dan pesan terbaru yang
    dikirim ke LLM. Class ini hanya menentukan pesan mana yang perlu diringkas;
    pemanggilan LLM-nya dilakukan oleh ``ConversationSummarizer``.
    """

    SERIALIZATION_VERSION = 2
    _STATE_MARKER = "conversation_memory"

    def __init__(
        self,
        max_history_tokens: int = 2500,
        min_recent_turns: int = 2,
        summary_max_tokens: int = 500,
        summary: str = "",
    ) -> None:
        self.max_history_tokens = max_history_tokens
        self.min_recent_turns = min_recent_turns
        self.summary_max_tokens = summary_max_tokens
        self.summary = summary.strip()
        self._turns: list[Turn] = []

    # ------------------------------------------------------------------ membaca isi

    @property
    def turns(self) -> tuple[Turn, ...]:
        """Semua pesan yang belum diringkas."""
        return tuple(self._turns)

    @property
    def is_empty(self) -> bool:
        """True bila belum ada ringkasan maupun pesan."""
        return not self.summary and not self._turns

    @property
    def has_prior_context(self) -> bool:
        """Ada ringkasan atau minimal satu tanya-jawab lengkap sebelum pertanyaan ini."""
        return bool(self.summary) or self.turn_count > 0

    @property
    def turn_count(self) -> int:
        """Jumlah pasangan tanya-jawab lengkap yang belum diringkas."""
        return len(self._get_complete_exchanges())

    def get_last_question(self) -> str | None:
        """Pertanyaan user terakhir, atau None bila belum ada."""
        return next((turn.content for turn in reversed(self._turns) if turn.role == "user"), None)

    def get_last_answer(self) -> str | None:
        """Jawaban assistant terakhir, atau None bila belum ada."""
        return next(
            (turn.content for turn in reversed(self._turns) if turn.role == "assistant"), None
        )

    def get_history_for_llm(self) -> list[dict[str, str]]:
        """Pesan terbaru untuk prompt, tanpa pertanyaan yang sedang dijawab."""
        turns = self._turns
        if turns and turns[-1].role == "user":
            turns = turns[:-1]
        return [{"role": turn.role, "content": turn.content} for turn in turns]

    def get_conversation_summary(self, max_content_length: int) -> str:
        """Ringkasan lama dan pesan terbaru sebagai teks, untuk menulis ulang pertanyaan."""
        lines = [f"Ringkasan lama: {self.summary}"] if self.summary else []
        for turn in self._turns:
            content = turn.content
            if len(content) > max_content_length:
                content = f"{content[:max_content_length]}..."
            lines.append(f"{'User' if turn.role == 'user' else 'Assistant'}: {content}")
        return "\n".join(lines)

    def _get_complete_exchanges(self) -> list[tuple[Turn, Turn]]:
        """Pasangkan tiap pertanyaan user dengan jawaban assistant berikutnya."""
        exchanges: list[tuple[Turn, Turn]] = []
        pending_user: Turn | None = None
        for turn in self._turns:
            if turn.role == "user":
                pending_user = turn
            elif pending_user is not None:
                exchanges.append((pending_user, turn))
                pending_user = None
        return exchanges

    # ------------------------------------------------------------------ menambah pesan

    def add_user_turn(self, content: str) -> None:
        """Tambahkan satu pesan dari user."""
        self._turns.append(Turn(role="user", content=content))

    def add_assistant_turn(
        self,
        content: str,
        retrieved_doc_contents: list[str] | None = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> None:
        """Tambahkan satu jawaban assistant beserta dokumen dan sumbernya."""
        self._turns.append(
            Turn(
                role="assistant",
                content=content,
                retrieved_doc_contents=list(retrieved_doc_contents or []),
                sources=list(sources or []),
            )
        )

    # ------------------------------------------------------------------ meringkas

    @property
    def history_token_count(self) -> int:
        """Perkiraan token untuk ringkasan dan seluruh pesan terbaru."""
        return count_tokens(self.summary) + sum(count_tokens(turn.content) for turn in self._turns)

    @property
    def needs_compaction(self) -> bool:
        """True bila token melebihi batas dan masih ada pesan lama untuk diringkas."""
        return self.history_token_count > self.max_history_tokens and bool(
            self.get_turns_to_summarize()
        )

    def get_turns_to_summarize(self) -> tuple[Turn, ...]:
        """Tanya-jawab lama, di luar `min_recent_turns` pasangan terakhir."""
        exchanges = self._get_complete_exchanges()
        old_exchanges = exchanges[: max(0, len(exchanges) - self.min_recent_turns)]
        return tuple(turn for exchange in old_exchanges for turn in exchange)

    def apply_summary(self, summary: str, summarized_turns: tuple[Turn, ...]) -> None:
        """Ganti ringkasan dan hapus pesan yang sudah diringkas."""
        count = len(summarized_turns)
        if count == 0:
            return
        if self.turns[:count] != summarized_turns:
            raise ValueError("Recent turns berubah selama proses summarization")

        remaining = self._turns[count:]
        recent_tokens = sum(count_tokens(turn.content) for turn in remaining)
        available_tokens = min(self.summary_max_tokens, self.max_history_tokens - recent_tokens)
        compacted_summary = truncate_to_tokens(summary.strip(), available_tokens)
        if not compacted_summary:
            # Tanya-jawab terakhir saja bisa melebihi batas. Pesan lama dipertahankan
            # sampai ada ringkasan yang benar-benar bisa menggantikannya.
            return
        self.summary = compacted_summary
        self._turns = remaining

    # ------------------------------------------------------------------ simpan dan muat

    def to_dict(self) -> list[dict[str, Any]]:
        """Ubah menjadi JSON array sesuai kolom `turns` di basis data."""
        turns = [asdict(turn) for turn in self._turns]
        state = {
            "_type": self._STATE_MARKER,
            "version": self.SERIALIZATION_VERSION,
            "summary": self.summary,
        }
        # Ringkasan dititipkan pada pesan pertama agar jsonb_array_length tetap
        # sama dengan jumlah pesan, seperti pada data lama.
        if turns:
            turns[0]["_memory"] = state
            return turns
        return [state] if self.summary else []

    @classmethod
    def from_dict(
        cls, data: list[dict[str, Any]] | dict[str, Any], **limits: int
    ) -> ConversationMemory:
        """Muat dari basis data, termasuk format lama yang belum punya ringkasan."""
        summary = ""
        if isinstance(data, dict):
            summary = str(data.get("summary", ""))
        elif data:
            state = data[0].get("_memory", data[0])
            if state.get("_type") == cls._STATE_MARKER:
                summary = str(state.get("summary", ""))

        memory = cls(summary=summary, **limits)
        memory._turns = [
            Turn(
                role=record["role"],
                content=str(record.get("content", "")),
                intent=record.get("intent"),
                retrieved_doc_contents=list(record.get("retrieved_doc_contents") or []),
                sources=list(record.get("sources") or []),
                timestamp=float(record.get("timestamp", time.time())),
            )
            for record in cls.serialized_turns(data)
        ]
        return memory

    @staticmethod
    def serialized_turns(
        data: list[dict[str, Any]] | dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        """Ambil catatan pesan dari data tersimpan, baik format lama maupun baru."""
        records = data.get("turns", []) if isinstance(data, dict) else data or []
        return [record for record in records if record.get("role") in ("user", "assistant")]


def create_conversation_memory(
    data: list[dict[str, Any]] | dict[str, Any] | None = None,
) -> ConversationMemory:
    """Buat memori dengan batas token dari pengaturan, kosong atau dari data tersimpan."""
    settings = get_settings()
    return ConversationMemory.from_dict(
        data or [],
        max_history_tokens=settings.MEMORY_MAX_HISTORY_TOKENS,
        min_recent_turns=settings.MEMORY_MIN_RECENT_TURNS,
        summary_max_tokens=settings.MEMORY_SUMMARY_MAX_TOKENS,
    )
