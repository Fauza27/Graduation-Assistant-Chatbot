"""Perhitungan dan pemotongan token teks sesuai tokenizer model."""

from functools import lru_cache

import tiktoken

from config.settings import get_settings


def count_tokens(text: str, model: str | None = None) -> int:
    """Hitung token `text` menurut tokenizer `model` (bawaan: model LLM aktif)."""
    return len(_encoder(model or get_settings().llm_model).encode(text))


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Potong teks pada batas token tanpa menghasilkan byte UTF-8 rusak."""
    if max_tokens <= 0 or not text:
        return ""

    encoder = _encoder(get_settings().llm_model)
    encoded = encoder.encode(text)
    if len(encoded) <= max_tokens:
        return text
    return encoder.decode(encoded[:max_tokens]).rstrip()


@lru_cache
def _encoder(model: str) -> tiktoken.Encoding:
    """Tokenizer milik `model`; model yang belum dikenal tiktoken memakai o200k_base."""
    try:
        return tiktoken.encoding_for_model(model)
    except KeyError:
        return tiktoken.get_encoding("o200k_base")
