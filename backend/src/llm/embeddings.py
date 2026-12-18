"""Buat klien embedding OpenAI dengan transport ber-instrumentasi."""

from __future__ import annotations

from langchain_openai import OpenAIEmbeddings

from src.llm.openai_client import build_instrumented_http_client


def create_embeddings(model: str, api_key: str, dimensions: int) -> OpenAIEmbeddings:
    """Model embedding OpenAI yang memakai http client ber-instrumentasi."""
    return OpenAIEmbeddings(
        model=model,
        api_key=api_key,
        dimensions=dimensions,
        http_client=build_instrumented_http_client(),
    )
