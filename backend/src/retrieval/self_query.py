"""Self-query: kenali panduan dan bab dari pertanyaan untuk dijadikan filter pencarian."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from loguru import logger

from src.retrieval.domains import NON_SKRIPSI_TRACK_TERMS

_KEYWORDS_PATH = Path(__file__).resolve().parents[2] / "config" / "section_keywords.yaml"

SectionConfidence = Literal["low", "medium", "high"]


@dataclass
class ParsedQuery:
    """Pertanyaan beserta filter pencarian yang berhasil dikenali."""

    semantic_query: str
    filters: dict[str, str]
    original_query: str
    detected_source: str | None = None
    detected_section: str | None = None
    confidence: SectionConfidence = "medium"


# Nilai kolom `source` di basis data. Ejaan "Imliah" mengikuti nama berkas aslinya.
_SOURCE_PI = "Panduan Penyusunan Penulisan Imliah (PI) Cetak"
_SOURCE_KKP = "Panduan Penyusunan Kuliah Kerja Praktik (KKP) Cetak"
_SOURCE_SKRIPSI = "Panduan Penulisan Tugas Akhir Skripsi - STMIK Widya Cipta Dharma (2024)"
_SOURCE_NON_SKRIPSI = "Panduan Penulisan Tugas Akhir Non Skripsi - STMIK Widya Cipta Dharma (2024)"

# Frasa dicocokkan sebagai potongan teks, sedangkan satu kata harus utuh (lihat _matches_keyword).
# Karena itu "proposal skripsi" tetap ditulis: frasa ini mengenali "proposal skripsinya".
_PI_KEYWORDS = (
    "penulisan ilmiah",
    "penulisan imliah",
    "penelitian ilmiah",
    "laporan pi",
    "ujian pi",
    "seminar pi",
    "panduan pi",
    "sidang pi",
    "bimbingan pi",
    "alur pi",
    "syarat pi",
    "judul pi",
)
_KKP_KEYWORDS = (
    "kuliah kerja praktik",
    "kuliah kerja praktek",
    "kkp",
    "laporan kkp",
    "ujian kkp",
    "seminar kkp",
    "panduan kkp",
    "tempat kkp",
    "instansi kkp",
    "untuk kkp",
)
_SKRIPSI_KEYWORDS = (
    "skripsi",
    "tugas akhir skripsi",
    "proposal skripsi",
    "untuk skripsi",
    "jalur skripsi",
    "panduan skripsi",
)
_NON_SKRIPSI_KEYWORDS = ("non skripsi", "non-skripsi", "nonskripsi")
_NON_SKRIPSI_TRACK_KEYWORDS = (
    *NON_SKRIPSI_TRACK_TERMS,
    "jalur wirausaha",
    "jalur kelulusan alternatif",
)

# Filter bab dicocokkan sebagai potongan teks pada kolom `section`, sehingga "BAB II" saja juga
# cocok dengan "BAB III". Awalan di bawah adalah yang terpendek yang masih membedakan tiap bab.
_CHAPTER_PREFIXES = {f"BAB {number}": f"BAB {number} >" for number in ("I", "II", "III", "IV", "V")}
_SECTION_FILTERS = {
    _SOURCE_PI: {"Front Matter": "Front Matter", **_CHAPTER_PREFIXES},
    _SOURCE_KKP: {"Front Matter": "Front Matter", **_CHAPTER_PREFIXES},
    # Halaman awal Skripsi disimpan per judul (Kata Pengantar, Daftar Isi, ...), jadi tidak ada
    # filter "Front Matter" untuk panduan ini.
    _SOURCE_SKRIPSI: {**_CHAPTER_PREFIXES, "BAB I": "BAB I Pendahuluan"},
    _SOURCE_NON_SKRIPSI: {
        "Front Matter": "Front Matter",
        "BAB I": "BAB I PENDAHULUAN",
        "BAB II": "BAB II KETENTUAN UMUM",
        "BAB III": "BAB III BENTUK TUGAS AKHIR NON SKRIPSI",
        "BAB IV": "BAB IV PENJELASAN SISTEMATIKA PENULISAN LAPORAN",
        "BAB V": "BAB V FORMAT DAN TATA CARA PENULISAN",
    },
}
# Bagian yang namanya sama di semua panduan, jadi aman disaring tanpa tahu panduannya.
_SHARED_SECTIONS = ("Lampiran", "Surat Keputusan")

# Jumlah kata kunci minimum agar dugaan bab cukup kuat untuk dijadikan filter.
_MIN_SECTION_MATCHES = 2


def extract_query_components(query: str) -> ParsedQuery:
    """Kenali panduan dan bab pada pertanyaan, lalu susun filter pencariannya."""
    query_lower = query.lower()
    source = _detect_source(query_lower, raw_query=query)
    section, confidence = _detect_section(query_lower)

    filters: dict[str, str] = {}
    if source:
        filters["source"] = source
    if section_filter := _resolve_section_filter(section, source):
        filters["section"] = section_filter

    logger.info("Self-query: '{}' | filters={} | confidence={}", query, filters, confidence)
    return ParsedQuery(
        semantic_query=query,
        filters=filters,
        original_query=query,
        detected_source=source,
        detected_section=section,
        confidence=confidence,
    )


def _detect_source(query_lower: str, raw_query: str = "") -> str | None:
    """Tentukan filter panduan, hanya bila pertanyaan menyebut tepat satu panduan."""
    # Sebutan non-skripsi dihapus dulu agar tidak ikut terbaca sebagai Skripsi.
    without_non_skripsi = query_lower
    for keyword in _NON_SKRIPSI_KEYWORDS:
        without_non_skripsi = without_non_skripsi.replace(keyword, " ")

    matched_sources = [
        source
        for source, is_mentioned in (
            # "PI" sendirian hanya dikenali bila ditulis kapital.
            (
                _SOURCE_PI,
                _contains_any(query_lower, _PI_KEYWORDS) or _contains_any(raw_query, ("PI",)),
            ),
            (_SOURCE_KKP, _contains_any(query_lower, _KKP_KEYWORDS)),
            (_SOURCE_SKRIPSI, _contains_any(without_non_skripsi, _SKRIPSI_KEYWORDS)),
            (_SOURCE_NON_SKRIPSI, _contains_any(query_lower, _NON_SKRIPSI_KEYWORDS)),
        )
        if is_mentioned
    ]
    if len(matched_sources) == 1:
        return matched_sources[0]

    # Nama jalur hanya berarti Non-Skripsi bila tidak ada panduan yang disebut. Jadi
    # "karya ilmiah pada skripsi" tetap dianggap pertanyaan tentang Skripsi.
    if not matched_sources and _contains_any(query_lower, _NON_SKRIPSI_TRACK_KEYWORDS):
        return _SOURCE_NON_SKRIPSI
    return None


def _detect_section(query_lower: str) -> tuple[str | None, SectionConfidence]:
    """Tentukan bab yang paling mungkin dimaksud beserta tingkat keyakinannya."""
    # Bab yang disebut langsung, mis. "BAB II pada buku panduan KKP".
    explicit_chapters = set(re.findall(r"\bbab\s+(i{1,3}|iv|v)\b", query_lower))
    if explicit_chapters:
        # Tanpa kata "buku"/"panduan", yang dimaksud bisa jadi bab pada naskah mahasiswa.
        # Bila dua bab dibandingkan, keduanya harus tetap bisa ditemukan.
        about_guide = re.search(r"\b(?:buku|panduan)\b", query_lower)
        if not about_guide or len(explicit_chapters) > 1:
            return None, "low"
        return f"BAB {explicit_chapters.pop().upper()}", "high"

    # Bab yang diduga dari kata kunci; max() memilih bab pertama bila jumlahnya seri.
    match_counts = {
        section: sum(_matches_keyword(query_lower, keyword) for keyword in keywords)
        for section, keywords in _section_keywords().items()
    }
    best_section = max(match_counts, key=match_counts.__getitem__)
    if match_counts[best_section] == 0:
        return None, "low"
    if match_counts[best_section] < _MIN_SECTION_MATCHES:
        return None, "medium"
    return best_section, "high"


def _resolve_section_filter(section: str | None, source: str | None) -> str | None:
    """Ubah nama bab menjadi potongan teks yang aman untuk panduan terpilih."""
    if section in _SHARED_SECTIONS:
        return section
    return _SECTION_FILTERS.get(source, {}).get(section)


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    """True bila teks memuat salah satu kata kunci."""
    return any(_matches_keyword(text, keyword) for keyword in keywords)


def _matches_keyword(text: str, keyword: str) -> bool:
    """Frasa dicocokkan sebagai potongan teks; satu kata harus muncul sebagai kata utuh."""
    if " " in keyword or "-" in keyword:
        return keyword in text
    return re.search(rf"\b{re.escape(keyword)}\b", text) is not None


@lru_cache(maxsize=1)
def _section_keywords() -> dict[str, list[str]]:
    """Daftar kata kunci (huruf kecil) untuk tiap bab dari config/section_keywords.yaml."""
    return yaml.safe_load(_KEYWORDS_PATH.read_text(encoding="utf-8"))
