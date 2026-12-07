"""Utilities for detecting academic guide type from document metadata."""

from __future__ import annotations

import re
from typing import Any, Literal, Mapping


PanduanType = Literal[
    "PI",
    "KKP",
    "SKRIPSI",
    "NON_SKRIPSI",
]


def detect_panduan_type(
    meta: Mapping | None,
) -> PanduanType:
    """
    Detect the academic guide type from document metadata.

    Detection priority:
        1. domain
        2. source
        3. parent_id / id
        4. PI fallback
    """

    if not meta:
        return "PI"

    # Explicit domain field
    domain = str(
        meta.get("domain") or ""
    ).upper().strip()

    if domain in {
        "PI",
        "KKP",
        "SKRIPSI",
        "NON_SKRIPSI",
    }:
        return domain 

    # Source name
    source = str(
        meta.get("source") or ""
    ).lower()

    if source:
        if (
            "non-skripsi" in source
            or "non skripsi" in source
        ):
            return "NON_SKRIPSI"

        if "skripsi" in source:
            return "SKRIPSI"

        if (
            "kkp" in source
            or "kuliah kerja" in source
        ):
            return "KKP"

        if (
            "pi" in source
            or "penulisan ilmiah" in source
            or "penulisan imliah" in source
        ):
            return "PI"

    # ID prefix
    identifier = str(
        meta.get("parent_id")
        or meta.get("id")
        or ""
    ).lower()

    normalized_id = identifier.replace("_", "-")

    if (
        normalized_id.startswith("parent-non-skripsi")
        or normalized_id.startswith("non-skripsi-")
    ):
        return "NON_SKRIPSI"

    if (
        normalized_id.startswith("parent-skripsi")
        or normalized_id.startswith("skripsi-")
    ):
        return "SKRIPSI"

    if (
        normalized_id.startswith("parent-kkp")
        or normalized_id.startswith("kkp-")
    ):
        return "KKP"

    if (
        normalized_id.startswith("parent-pi")
        or normalized_id.startswith("pi-")
        or normalized_id.startswith("parent-")
    ):
        return "PI"

    return "PI"


# Keempat buku panduan memiliki sembilan halaman awal sebelum BAB I.
# Halaman tercetak 1 berada pada halaman PDF 10 (diperiksa pada keempat PDF).
PRINTED_TO_PDF_OFFSET = 9
_PAGE_RANGE = re.compile(r"^\s*(\d+)\s*(?:[-\u2013]\s*(\d+))?\s*$")


def printed_page_labels(meta: Mapping | None) -> list[str]:
    """Return printed page labels stored with a chunk, matched pages first."""
    if not meta:
        return []
    pages: Any = meta.get("matched_pages") or meta.get("pages") or []
    if isinstance(pages, (str, int)):
        pages = [pages]
    labels: list[str] = []
    for page in pages:
        label = str(page).strip()
        if label and label not in labels:
            labels.append(label)
    return labels


def pdf_page_indices(labels: list[str]) -> list[int]:
    """Convert numeric printed labels (e.g. "7" or "17-19") to PDF page indices."""
    indices: list[int] = []
    for label in labels:
        match = _PAGE_RANGE.match(label)
        if not match:
            continue
        index = int(match.group(1)) + PRINTED_TO_PDF_OFFSET
        if index not in indices:
            indices.append(index)
    return indices


def format_printed_pages(labels: list[str]) -> str:
    """Format printed page labels for prompts and citation cards."""
    return ", ".join(label.replace("-", "\u2013") for label in labels)
