"""Tes perakitan chunk parent/child dari hasil parse."""

import json

from pedoman_worker.chunking import RawChild, build_chunks
from src.ingestion.loader import load_child_chunks, load_parent_chunks, validate_parent_child_links


def _children():
    return [
        RawChild("Isi 2.1 bagian satu", ["BAB II", "2.1 Konsep"], ["5"]),
        RawChild("Isi 2.1 bagian dua", ["BAB II", "2.1 Konsep"], ["6"]),
        RawChild("Isi 2.2", ["BAB II", "2.2 Metode"], ["7"]),
    ]


def test_skema_field_sesuai_loader():
    parents, children = build_chunks(_children(), source="Pedoman X", child_prefix="px")
    assert set(children[0]) == {"id", "title", "content", "source", "section", "pages"}
    assert set(parents[0]) == {"parent_id", "title", "child_ids", "section", "content"}


def test_pengelompokan_parent_per_subbab():
    parents, children = build_chunks(
        _children(), source="Pedoman X", child_prefix="px", parent_level=2
    )
    assert [c["id"] for c in children] == ["px-001", "px-002", "px-003"]
    assert len(parents) == 2
    assert parents[0]["child_ids"] == ["px-001", "px-002"]
    assert parents[1]["child_ids"] == ["px-003"]
    assert parents[0]["title"] == "2.1 Konsep"


def test_child_ids_valid_dan_tautan_lengkap():
    parents, children = build_chunks(_children(), source="Pedoman X", child_prefix="px")
    child_ids = {c["id"] for c in children}
    linked = {cid for p in parents for cid in p["child_ids"]}
    assert linked <= child_ids
    assert linked == child_ids  # tidak ada child yang yatim
    parent_ids = [p["parent_id"] for p in parents]
    assert len(parent_ids) == len(set(parent_ids))  # parent_id unik


def test_konten_parent_gabungan_child():
    parents, _ = build_chunks(_children(), source="Pedoman X", child_prefix="px", parent_level=2)
    assert parents[0]["content"] == "Isi 2.1 bagian satu\n\nIsi 2.1 bagian dua"


def test_child_tanpa_judul_tetap_masuk():
    parents, children = build_chunks(
        [RawChild("Teks lepas tanpa judul", [], ["1"])], source="Pedoman X", child_prefix="px"
    )
    assert children[0]["title"] == "Teks lepas tanpa judul"
    assert children[0]["section"] == ""
    assert len(parents) == 1
    assert parents[0]["child_ids"] == ["px-001"]


def test_keluaran_diterima_loader_pipeline(tmp_path):
    # Keluaran worker harus langsung lolos validasi loader ingestion yang ada.
    parents, children = build_chunks(_children(), source="Pedoman X", child_prefix="px")
    parent_path = tmp_path / "parent.json"
    child_path = tmp_path / "child.json"
    parent_path.write_text(json.dumps(parents, ensure_ascii=False), encoding="utf-8")
    child_path.write_text(json.dumps(children, ensure_ascii=False), encoding="utf-8")

    loaded_parents = load_parent_chunks(parent_path)
    loaded_children = load_child_chunks(child_path)
    validate_parent_child_links(loaded_parents, loaded_children)  # tidak melempar

    assert len(loaded_children) == 3
    assert len(loaded_parents) == 2
