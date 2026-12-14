"""Menyusun ulang hierarki judul pedoman dari penomorannya.

Docling mengeluarkan semua judul pada tingkat yang sama (semuanya ``##``), jadi
hubungan bab -> subbab -> sub-subbab hilang. Modul ini membangunnya kembali dari
teks penomoran ("BAB II", "2.6.2", "1. ..."), lalu mengelompokkan isi menjadi
parent dan child sesuai skema yang dipakai pipeline sekarang.

Modul ini murni Python (tanpa Docling) agar bisa diuji cepat dan terpisah dari
proses parsing yang berat.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# "BAB II", "BAB III BENTUK TUGAS AKHIR"
_BAB_RE = re.compile(r"^BAB\s+([IVXLCDM]+)\b", re.IGNORECASE)
# "2.6", "2.6.2", "2.6.2." (titik penutup boleh ada)
_DOTTED_RE = re.compile(r"^(\d+(?:\.\d+)+)\.?\s")
# satu angka saja sebagai awalan subbab tingkat dua, mis. "2 Tahap" (jarang)
_SINGLE_DOTTED_RE = re.compile(r"^(\d+)\.\s")
# daftar bernomor yang Docling anggap judul: "1. Pelaksanaan", "2) Penilaian"
_ORDINAL_RE = re.compile(r"^(\d+)\s*[.)]\s+\S")
# lampiran dan daftar sebagai bagian tersendiri setingkat bab
_APPENDIX_RE = re.compile(r"^(Lampiran|Daftar\s+\w+|Kata\s+Pengantar|Abstrak)\b", re.IGNORECASE)

_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _roman_to_int(roman: str) -> int:
    """Ubah angka Romawi (mis. "III") menjadi bilangan bulat."""
    total = 0
    previous = 0
    for char in reversed(roman.upper()):
        value = _ROMAN.get(char, 0)
        total += value if value >= previous else -value
        previous = max(previous, value)
    return total


@dataclass
class Heading:
    """Satu judul beserta penomoran dan tingkat hierarkinya setelah dibangun ulang."""

    text: str
    number: tuple[int, ...] | None  # mis. (2, 6, 2); None bila tak terbaca
    level: int | None  # kedalaman = jumlah komponen number; None bila tak terbaca
    label: str = ""  # jenis asal: 'bab' | 'dotted' | 'ordinal' | 'appendix' | 'unknown'


def parse_leading_number(text: str) -> tuple[tuple[int, ...] | None, str]:
    """Baca penomoran di awal sebuah judul.

    Mengembalikan pasangan (angka, jenis). Angka bersifat absolut untuk "BAB" dan
    penomoran bertitik; untuk daftar bernomor ("1.") angka hanya bilangan tunggal
    yang nanti disambung ke konteks bertitik terakhir oleh :func:`assign_hierarchy`.
    """
    stripped = text.strip()
    if match := _BAB_RE.match(stripped):
        return (_roman_to_int(match.group(1)),), "bab"
    if match := _DOTTED_RE.match(stripped):
        return tuple(int(part) for part in match.group(1).split(".")), "dotted"
    if match := _APPENDIX_RE.match(stripped):
        return None, "appendix"
    if match := _ORDINAL_RE.match(stripped):
        return (int(match.group(1)),), "ordinal"
    if match := _SINGLE_DOTTED_RE.match(stripped):
        return (int(match.group(1)),), "ordinal"
    return None, "unknown"


def assign_hierarchy(heading_texts: list[str]) -> list[Heading]:
    """Beri setiap judul penomoran absolut dan tingkatnya.

    Penomoran bertitik ("2.6.2") dan "BAB" menjadi dasar konteks. Daftar bernomor
    ("1. ...") disambung ke konteks bertitik terakhir, jadi "1." di bawah "2.6.2"
    menjadi (2, 6, 2, 1) pada tingkat 4. Judul yang tak terbaca penomorannya
    mewarisi tingkat judul bernomor terakhir ditambah satu.
    """
    headings: list[Heading] = []
    context: tuple[int, ...] = ()  # penomoran bertitik/bab terakhir
    last_numbered_level = 0
    for text in heading_texts:
        number, label = parse_leading_number(text)
        if label in ("bab", "dotted"):
            assert number is not None
            context = number
            resolved: tuple[int, ...] | None = number
        elif label == "ordinal":
            assert number is not None
            resolved = (context + number) if context else number
        elif label == "appendix":
            context = ()
            resolved = None
        else:  # unknown
            resolved = None

        if resolved is not None:
            level = len(resolved)
            last_numbered_level = level
        else:
            # Judul tanpa nomor (lampiran atau judul bebas) menempel satu tingkat
            # di bawah judul bernomor terakhir, minimal tingkat 1.
            level = last_numbered_level + 1 if label == "unknown" else 1
            if label == "appendix":
                last_numbered_level = 1
        headings.append(Heading(text=text, number=resolved, level=level, label=label))
    return headings


@dataclass
class Parent:
    """Satu parent: sebuah bagian bernomor yang memayungi beberapa child."""

    section_number: tuple[int, ...] | None
    section_path: str  # mis. "BAB II > 2.6 > 2.6.2"
    title: str
    child_ids: list[str] = field(default_factory=list)


def group_into_parents(
    items: list[tuple[str, object]],
    parent_level: int = 3,
) -> list[Parent]:
    """Kelompokkan child ke dalam parent berdasarkan bagian bernomor yang memayunginya.

    ``items`` adalah urutan campuran: ("heading", Heading) dan ("child", child_id),
    persis seperti urutannya di dokumen. Setiap child masuk ke parent yang berupa
    judul bernomor terdekat di atasnya pada ``parent_level`` (atau judul bernomor
    terdalam di atasnya bila tidak ada yang tepat di tingkat itu). Judul di atas
    parent dipakai untuk menyusun ``section_path`` yang mudah dibaca.
    """
    parents: list[Parent] = []
    stack: list[Heading] = []  # judul aktif menurut tingkat (menaik)
    current: Parent | None = None

    def path_for(heading: Heading) -> str:
        return " > ".join(h.text.strip() for h in stack if h.level <= heading.level)

    for kind, payload in items:
        if kind == "heading":
            heading = payload  # type: ignore[assignment]
            assert isinstance(heading, Heading)
            # Buang judul pada stack yang setingkat atau lebih dalam, lalu dorong ini.
            while stack and stack[-1].level >= heading.level:
                stack.pop()
            stack.append(heading)
            # Judul pada parent_level (atau lebih dangkal bila dokumen tak sedalam
            # itu) memulai parent baru.
            if heading.level <= parent_level:
                current = None  # parent dibuat saat child pertama tiba
            continue

        # kind == "child"
        child_id = str(payload)
        if current is None:
            anchor = _parent_anchor(stack, parent_level)
            current = Parent(
                section_number=anchor.number if anchor else None,
                section_path=path_for(anchor) if anchor else "",
                title=anchor.text.strip() if anchor else "",
            )
            parents.append(current)
        current.child_ids.append(child_id)
    return parents


def _parent_anchor(stack: list[Heading], parent_level: int) -> Heading | None:
    """Pilih judul yang menjadi parent: setepat mungkin pada ``parent_level``."""
    candidate: Heading | None = None
    for heading in stack:
        if heading.level is None:
            continue
        if heading.level <= parent_level:
            candidate = heading
    return candidate or (stack[-1] if stack else None)
