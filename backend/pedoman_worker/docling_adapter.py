"""Jembatan dari Docling ke daftar :class:`RawChild`.

Ini satu-satunya modul yang mengimpor Docling, dan impornya dilakukan di dalam
fungsi supaya mengimpor modul ini (atau ``run.py``) tidak menuntut Docling
terpasang. Panggilan konversi meniru skrip uji kelayakan yang sudah terbukti
jalan; pemotongan memakai HybridChunker, API standar Docling untuk RAG.

Bagian ini BELUM divalidasi end-to-end di lingkungan ini karena Docling berat dan
sengaja tidak dipasang di sini. Validasi end-to-end dilakukan saat penyiapan
Cloud Run Job (lihat README.md). Logika pascaproses dan perakitan chunk yang
bergantung padanya sudah diuji terpisah di suite tes.
"""

from __future__ import annotations

from pathlib import Path

from pedoman_worker.chunking import RawChild

# Tokenizer kecil yang dipakai saat uji kelayakan; dipanggang ke image, bukan
# diunduh saat jalan, agar Cloud Run Job cepat dan tanpa akses jaringan.
DEFAULT_TOKENIZER = "sentence-transformers/all-MiniLM-L6-v2"


def parse_pdf_to_children(
    pdf_path: str | Path,
    *,
    page_range: tuple[int, int] | None = None,
    max_tokens: int = 512,
    tokenizer: str = DEFAULT_TOKENIZER,
    enable_ocr: bool = False,
) -> list[RawChild]:
    """Parse PDF pedoman menjadi daftar child mentah (isi + jalur judul + halaman).

    ``enable_ocr`` dibiarkan mati untuk pedoman lahir-digital; nyalakan hanya untuk
    PDF hasil pindai. ``page_range`` (1-berbasis, inklusif) berguna untuk menguji
    sebagian halaman.
    """
    from docling.chunking import HybridChunker
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions()
    options.do_ocr = enable_ocr
    options.do_table_structure = True
    options.table_structure_options.mode = TableFormerMode.ACCURATE
    options.table_structure_options.do_cell_matching = True
    options.generate_picture_images = True
    options.images_scale = 2.0

    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )
    result = (
        converter.convert(pdf_path, page_range=page_range)
        if page_range
        else converter.convert(pdf_path)
    )
    document = result.document

    chunker = HybridChunker(tokenizer=tokenizer, max_tokens=max_tokens)
    children: list[RawChild] = []
    for chunk in chunker.chunk(document):
        headings = list(getattr(chunk.meta, "headings", None) or [])
        pages = sorted(
            {
                prov.page_no
                for item in (getattr(chunk.meta, "doc_items", None) or [])
                for prov in (getattr(item, "prov", None) or [])
            }
        )
        # Catatan: ini nomor halaman PDF. Pemetaan ke nomor halaman tercetak
        # (lewat page_footer) adalah penyempurnaan berikutnya.
        children.append(RawChild(text=chunk.text, headings=headings, pages=[str(p) for p in pages]))
    return children
