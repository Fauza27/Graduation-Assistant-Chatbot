"""Rakit chunk parent/child dari hasil parse, dalam format JSON pipeline sekarang.

Child berasal dari pemotong (HybridChunker Docling) yang sudah membawa jalur judul
dan nomor halamannya. Modul ini memakai :mod:`pedoman_worker.hierarchy` untuk
menyusun ulang hierarki judul, lalu mengelompokkan child menjadi parent dan
menuliskan field persis seperti ``backend/src/ingestion/loader.py`` harapkan:

- child  : id, title, content, source, section, pages
- parent : parent_id, title, child_ids, section, content

``domain`` sengaja tidak ditulis di sini; nilai itu diisi saat penyimpanan
(mengikuti data pedoman yang sudah ada). Id child/parent bersifat lokal per
dokumen; langkah penyimpanan (Tahap 3) yang menyeragamkannya agar unik lintas versi.

Modul ini murni Python (tanpa Docling) agar bisa diuji terpisah.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pedoman_worker.hierarchy import Heading, assign_hierarchy


@dataclass
class RawChild:
    """Satu child mentah dari pemotong: isi, jalur judul, dan halaman tercetaknya."""

    text: str
    headings: list[str] = field(default_factory=list)  # luar -> dalam
    pages: list[str] = field(default_factory=list)


def _anchor(path: list[Heading], parent_level: int) -> Heading | None:
    """Judul yang menjadi parent: judul terdalam yang tingkatnya <= parent_level."""
    anchor: Heading | None = None
    for heading in path:
        if heading.level is not None and heading.level <= parent_level:
            anchor = heading
    return anchor or (path[-1] if path else None)


def _title_from_content(content: str) -> str:
    """Judul cadangan dari baris pertama yang berisi, bila child tak punya judul."""
    for line in content.splitlines():
        cleaned = line.lstrip("#").strip()
        if cleaned:
            return cleaned[:80]
    return "Tanpa judul"


def build_chunks(
    children: list[RawChild],
    *,
    source: str,
    child_prefix: str,
    parent_prefix: str = "parent",
    parent_level: int = 3,
) -> tuple[list[dict], list[dict]]:
    """Ubah daftar child mentah menjadi (daftar parent, daftar child) siap simpan."""
    ordered: list[str] = []
    seen: set[str] = set()
    for child in children:
        for heading in child.headings:
            if heading not in seen:
                seen.add(heading)
                ordered.append(heading)
    hmap = {h.text: h for h in assign_hierarchy(ordered)}

    child_rows: list[dict] = []
    parent_rows: list[dict] = []
    parent_by_key: dict[str, dict] = {}

    for index, child in enumerate(children, start=1):
        path = [hmap[text] for text in child.headings if text in hmap]
        deepest = path[-1].text.strip() if path else ""
        child_id = f"{child_prefix}-{index:03d}"
        child_rows.append(
            {
                "id": child_id,
                "title": deepest or _title_from_content(child.text),
                "content": child.text,
                "source": source,
                "section": " > ".join(h.text.strip() for h in path),
                "pages": list(child.pages),
            }
        )

        anchor = _anchor(path, parent_level)
        # Kunci pengelompokan: nomor bagian bila ada, kalau tidak teks judulnya,
        # dan sebuah penanda khusus untuk child tanpa judul sama sekali.
        if anchor is None:
            key = "__tanpa_judul__"
        elif anchor.number is not None:
            key = "n:" + ".".join(str(n) for n in anchor.number)
        else:
            key = "t:" + anchor.text.strip()

        parent = parent_by_key.get(key)
        if parent is None:
            cutoff = anchor.level if anchor and anchor.level is not None else parent_level
            section_path = " > ".join(
                h.text.strip() for h in path if h.level is not None and h.level <= cutoff
            )
            parent = {
                "parent_id": f"{parent_prefix}-{child_prefix}-{len(parent_rows) + 1:03d}",
                "title": anchor.text.strip() if anchor else "Tanpa judul",
                "child_ids": [],
                "section": section_path or (anchor.text.strip() if anchor else ""),
                "content": "",
            }
            parent_by_key[key] = parent
            parent_rows.append(parent)
        parent["child_ids"].append(child_id)

    # Konten parent = gabungan konten child-nya, supaya parent membawa konteks penuh.
    content_by_id = {row["id"]: row["content"] for row in child_rows}
    for parent in parent_rows:
        parent["content"] = "\n\n".join(content_by_id[cid] for cid in parent["child_ids"])

    return parent_rows, child_rows
