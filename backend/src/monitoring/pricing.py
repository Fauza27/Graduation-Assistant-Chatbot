"""Hitung biaya OpenAI (USD) dari jumlah token, memakai harga di config/pricing.yaml."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from loguru import logger

_PRICING_PATH = Path(__file__).resolve().parents[2] / "config" / "pricing.yaml"


def calculate_llm_cost(model: str, input_tokens: int | None, output_tokens: int | None) -> float:
    """Biaya membuat jawaban; 0 bila harga model atau jumlah tokennya tidak diketahui."""
    price = _find_price("llm", model)
    if price is None or input_tokens is None or output_tokens is None:
        return 0.0
    input_cost = input_tokens / 1_000_000 * price["input_per_1m"]
    output_cost = output_tokens / 1_000_000 * price["output_per_1m"]
    return round(input_cost + output_cost, 6)


def calculate_embedding_cost(model: str, tokens: int | None) -> float:
    """Biaya embedding, yang hanya dihitung dari token masukan."""
    price = _find_price("embedding", model)
    if price is None or tokens is None:
        return 0.0
    return round(tokens / 1_000_000 * price["input_per_1m"], 6)


def _find_price(kind: str, model: str) -> dict[str, float] | None:
    """Harga satu model dari pricing.yaml, atau None bila tak terdaftar."""
    price = _load_pricing()[kind].get(model)
    if price is None:
        logger.warning("[pricing] Model '{}' tidak ada di pricing.yaml, biaya dihitung 0.", model)
    return price


@lru_cache(maxsize=1)
def _load_pricing() -> dict[str, dict[str, dict[str, float]]]:
    """Baca pricing.yaml. Tanpa berkas yang sah, chatbot tetap jalan dengan biaya 0."""
    try:
        return yaml.safe_load(_PRICING_PATH.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        logger.error("Gagal membaca {}: {}. Biaya akan selalu 0.", _PRICING_PATH, exc)
        return {"llm": {}, "embedding": {}}
