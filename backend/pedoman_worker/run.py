"""Entrypoint worker: PDF pedoman menjadi JSON parent/child.

Dipakai sebagai Cloud Run Job on-demand. Contoh:

    python -m pedoman_worker.run masukan.pdf keluaran/ \\
        --source "Panduan Skripsi 2024" --prefix ptas

Keluaran ``parent_chunks.json`` dan ``child_chunks.json`` siap ditinjau admin
(Tahap 3), lalu di-embed dan disimpan sebagai satu versi pedoman (Tahap 1).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pedoman_worker.chunking import build_chunks
from pedoman_worker.docling_adapter import parse_pdf_to_children


def main(argv: list[str] | None = None) -> None:
    """Jalankan parsing lalu tulis chunk parent/child ke folder keluaran."""
    parser = argparse.ArgumentParser(
        description="Ekstraksi PDF pedoman menjadi chunk parent/child."
    )
    parser.add_argument("pdf", help="Berkas PDF pedoman yang diunggah.")
    parser.add_argument("out_dir", help="Folder keluaran untuk JSON chunk.")
    parser.add_argument("--source", required=True, help="Label sumber untuk tiap chunk.")
    parser.add_argument("--prefix", required=True, help="Awalan id chunk, mis. 'ptas'.")
    parser.add_argument("--parent-level", type=int, default=3, help="Kedalaman judul untuk parent.")
    parser.add_argument("--page-range", help="Rentang halaman '1-10' untuk uji sebagian.")
    args = parser.parse_args(argv)

    page_range = None
    if args.page_range:
        first, last = (int(part) for part in args.page_range.split("-"))
        page_range = (first, last)

    children = parse_pdf_to_children(args.pdf, page_range=page_range)
    parents, child_rows = build_chunks(
        children, source=args.source, child_prefix=args.prefix, parent_level=args.parent_level
    )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "parent_chunks.json").write_text(
        json.dumps(parents, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "child_chunks.json").write_text(
        json.dumps(child_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"{len(parents)} parent, {len(child_rows)} child -> {out_dir}")


if __name__ == "__main__":
    main()
