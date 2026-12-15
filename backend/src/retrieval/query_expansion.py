"""Perluas kueri pencarian kata kunci dengan istilah yang dipakai buku panduan.

Kueri vektor tidak diubah. Pada full-text search PostgreSQL, setiap variasi memuat
pertanyaan secara utuh dan digabung dengan ``OR``. Ini penting karena
``websearch_to_tsquery`` membaca spasi biasa sebagai ``AND``: menambahkan sinonim
begitu saja justru mempersempit pencarian.
"""

from __future__ import annotations

import re
from typing import NamedTuple

MAX_QUERY_VARIANTS = 8

# Singkatan dan kepanjangannya, sesuai istilah yang muncul di keempat buku panduan.
ACRONYM_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "PI": ("Penulisan Ilmiah",),
    "KKP": ("Kuliah Kerja Praktik", "Kuliah Kerja Praktek"),
    "TA": ("Tugas Akhir",),
    "SKS": ("Satuan Kredit Semester",),
    "IPK": ("Indeks Prestasi Kumulatif",),
    "KRS": ("Kartu Rencana Studi",),
    "BAAK": ("Biro Administrasi Akademik dan Kemahasiswaan",),
    "BAUK": ("Biro Administrasi Umum dan Keuangan",),
    "BKK": ("Bursa Kerja Khusus",),
    "EYD": ("Ejaan Yang Disempurnakan",),
    "LOA": ("Letter of Acceptance", "Lembar Persetujuan"),
    "BMC": ("Business Model Canvas",),
    "NIB": ("Nomor Induk Berusaha",),
    "NPWP": ("Nomor Pokok Wajib Pajak",),
    "ISSN": ("International Standard Serial Number",),
    "SWOT": ("Strength Weakness Opportunity Threat",),
}

# "pi" dan "ta" huruf kecil bisa muncul wajar di kalimat, jadi hanya dikenali bila kapital.
_UPPERCASE_ONLY = ("PI", "TA")

# Sebutan mahasiswa -> istilah di dokumen. Isinya hanya padanan kata, bukan jawaban
# atau ketentuan angka.
PHRASE_EQUIVALENTS: dict[str, tuple[str, ...]] = {
    "sidang skripsi": ("ujian pendadaran skripsi",),
    "sidang tugas akhir": ("ujian pendadaran",),
    "sidang": ("pendadaran", "ujian"),
    "anti plagiarisme": ("anti-plagiarisme", "kemiripan Turnitin"),
    "anti-plagiarism": ("anti-plagiarisme", "kemiripan Turnitin"),
    "similarity": ("kemiripan", "anti-plagiarisme"),
    "surat diterima jurnal": ("Letter of Acceptance", "Lembar Persetujuan"),
    "model bisnis": ("Business Model Canvas",),
    "pembimbing": ("dosen pembimbing",),
    "penguji": ("dosen penguji",),
}


class _Rule(NamedTuple):
    """Ganti teks yang cocok dengan `pattern`, kecuali pertanyaan sudah memuat `unless`."""

    pattern: re.Pattern[str]
    replacement: str
    unless: str | None = None


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    """Pola regex untuk mencocokkan frasa sebagai kata utuh."""
    return re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.IGNORECASE)


def _build_rules() -> list[_Rule]:
    """Susun aturan penggantian; urutannya menentukan variasi mana yang didahulukan."""
    rules = [
        _Rule(
            re.compile(rf"\b{acronym}\b", 0 if acronym in _UPPERCASE_ONLY else re.IGNORECASE),
            long_form,
        )
        for acronym, long_forms in ACRONYM_EXPANSIONS.items()
        for long_form in long_forms
    ]
    rules += [
        _Rule(
            _phrase_pattern(long_form),
            acronym,
            # Nama panduan "Tugas Akhir Non Skripsi" tidak disingkat menjadi "TA Non Skripsi".
            unless="tugas akhir non skripsi" if acronym == "TA" else None,
        )
        for acronym, long_forms in ACRONYM_EXPANSIONS.items()
        for long_form in long_forms
        if long_form != "Lembar Persetujuan"  # Bisa juga berarti lembar persetujuan ujian.
    ]
    # Frasa panjang didahulukan, sehingga "sidang skripsi" diproses sebelum "sidang".
    rules += [
        _Rule(_phrase_pattern(phrase), equivalent, unless=equivalent.casefold())
        for phrase in sorted(PHRASE_EQUIVALENTS, key=len, reverse=True)
        for equivalent in PHRASE_EQUIVALENTS[phrase]
    ]
    return rules


_RULES = _build_rules()


def expand_query(question: str) -> str:
    """Gabungkan pertanyaan asli dengan variasi istilahnya memakai OR."""
    lowered = question.casefold()
    variants = [question.strip()]
    seen = {variants[0].casefold()}
    for rule in _RULES:
        if rule.unless and rule.unless in lowered:
            continue
        variant = " ".join(rule.pattern.sub(rule.replacement, question, count=1).split())
        if rule.pattern.search(question) and variant.casefold() not in seen:
            variants.append(variant)
            seen.add(variant.casefold())
    if len(variants) == 1:
        return question
    return " OR ".join(variants[:MAX_QUERY_VARIANTS])
