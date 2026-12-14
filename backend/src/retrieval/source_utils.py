"""Kenali panduan dan halaman dari metadata dokumen."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Literal

PanduanType = Literal["PI", "KKP", "SKRIPSI", "NON_SKRIPSI"]

# Penanda pada nama sumber. Non-Skripsi diperiksa lebih dulu karena namanya memuat "skripsi".
_SOURCE_MARKERS: tuple[tuple[PanduanType, tuple[str, ...]], ...] = (
    ("NON_SKRIPSI", ("non-skripsi", "non skripsi")),
    ("SKRIPSI", ("skripsi",)),
    ("KKP", ("kkp", "kuliah kerja")),
    ("PI", ("pi", "penulisan ilmiah", "penulisan imliah")),
)
# Awalan id dokumen; id lain (mis. "parent-2-1") berasal dari panduan PI.
_ID_PREFIXES: tuple[tuple[PanduanType, tuple[str, ...]], ...] = (
    ("NON_SKRIPSI", ("parent-non-skripsi", "non-skripsi-")),
    ("SKRIPSI", ("parent-skripsi", "skripsi-")),
    ("KKP", ("parent-kkp", "kkp-")),
)


def detect_panduan_type(meta: Mapping[str, Any] | None) -> PanduanType:
    """Tentukan panduan dari kolom domain, lalu nama sumber, lalu awalan id; bawaannya PI."""
    meta = meta or {}
    domain = str(meta.get("domain") or "").upper().strip()
    if domain in ("PI", "KKP", "SKRIPSI", "NON_SKRIPSI"):
        return domain

    source = str(meta.get("source") or "").lower()
    for guide, markers in _SOURCE_MARKERS:
        if any(marker in source for marker in markers):
            return guide

    identifier = str(meta.get("parent_id") or meta.get("id") or "").lower().replace("_", "-")
    for guide, prefixes in _ID_PREFIXES:
        if identifier.startswith(prefixes):
            return guide
    return "PI"


# Keempat buku panduan memiliki sembilan halaman awal sebelum BAB I.
# Halaman tercetak 1 berada pada halaman PDF 10 (diperiksa pada keempat PDF).
PRINTED_TO_PDF_OFFSET = 9
_PAGE_RANGE = re.compile(r"^\s*(\d+)\s*(?:[-\u2013]\s*(\d+))?\s*$")


def printed_page_labels(meta: Mapping[str, Any] | None) -> list[str]:
    """Label halaman tercetak sebuah dokumen; halaman child yang cocok didahulukan."""
    meta = meta or {}
    pages = meta.get("matched_pages") or meta.get("pages") or []
    if isinstance(pages, (str, int)):
        pages = [pages]
    labels = (str(page).strip() for page in pages)
    return list(dict.fromkeys(label for label in labels if label))


def pdf_page_indices(labels: list[str]) -> list[int]:
    """Nomor halaman PDF dari label tercetak ("7" atau "17-19"); label non-angka dilewati."""
    matches = (_PAGE_RANGE.match(label) for label in labels)
    return list(
        dict.fromkeys(int(match.group(1)) + PRINTED_TO_PDF_OFFSET for match in matches if match)
    )


def format_printed_pages(labels: list[str]) -> str:
    """Gabungkan label halaman untuk prompt dan kartu sumber."""
    return ", ".join(label.replace("-", "\u2013") for label in labels)
