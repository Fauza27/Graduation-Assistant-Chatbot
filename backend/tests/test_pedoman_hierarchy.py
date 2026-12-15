"""Tes penyusunan ulang hierarki judul pedoman dari penomorannya."""

from pedoman_worker.hierarchy import assign_hierarchy, group_into_parents, parse_leading_number


def test_parse_bab_romawi():
    assert parse_leading_number("BAB II") == ((2,), "bab")
    assert parse_leading_number("BAB III BENTUK TUGAS AKHIR") == ((3,), "bab")


def test_parse_bertitik():
    assert parse_leading_number("2.6 Tahap Seminar") == ((2, 6), "dotted")
    assert parse_leading_number("2.6.2 Pelaksanaan Seminar Hasil") == ((2, 6, 2), "dotted")
    assert parse_leading_number("3.1. Jenis Penelitian") == ((3, 1), "dotted")


def test_parse_daftar_bernomor_dan_lampiran():
    assert parse_leading_number("1. Pelaksanaan Penelitian") == ((1,), "ordinal")
    assert parse_leading_number("2) Sistem Penilaian") == ((2,), "ordinal")
    assert parse_leading_number("Lampiran 1") == (None, "appendix")
    assert parse_leading_number("Daftar Pustaka") == (None, "appendix")
    assert parse_leading_number("Paragraf biasa tanpa nomor") == (None, "unknown")


def test_hierarki_contoh_laporan():
    # Kasus persis yang disorot laporan uji kelayakan.
    headings = assign_hierarchy(
        [
            "BAB II TINJAUAN PUSTAKA",
            "2.6 Tahap Tugas Akhir",
            "2.6.2 Tahap Pelaksanaan Seminar Hasil",
            "1. Pelaksanaan Penelitian",
            "2. Penyusunan Laporan",
        ]
    )
    levels = [h.level for h in headings]
    numbers = [h.number for h in headings]
    assert levels == [1, 2, 3, 4, 4]
    assert numbers == [(2,), (2, 6), (2, 6, 2), (2, 6, 2, 1), (2, 6, 2, 2)]


def test_hierarki_judul_tanpa_nomor_mewarisi():
    headings = assign_hierarchy(["2.1 Konsep", "Penjelasan Tambahan"])
    assert headings[1].level == 3  # satu tingkat di bawah 2.1 (tingkat 2)


def test_group_into_parents_dasar():
    headings = assign_hierarchy(["BAB II", "2.1 Konsep", "2.2 Metode"])
    items: list[tuple[str, object]] = [
        ("heading", headings[0]),  # BAB II
        ("heading", headings[1]),  # 2.1
        ("child", "c1"),
        ("child", "c2"),
        ("heading", headings[2]),  # 2.2
        ("child", "c3"),
    ]
    parents = group_into_parents(items, parent_level=2)
    assert len(parents) == 2
    assert parents[0].child_ids == ["c1", "c2"]
    assert parents[0].section_number == (2, 1)
    assert parents[1].child_ids == ["c3"]
    assert "BAB II" in parents[0].section_path and "2.1" in parents[0].section_path


def test_group_into_parents_anchor_lebih_dangkal():
    # Dokumen tidak sedalam parent_level: parent memakai judul terdalam yang ada.
    headings = assign_hierarchy(["BAB I PENDAHULUAN"])
    items: list[tuple[str, object]] = [("heading", headings[0]), ("child", "c1")]
    parents = group_into_parents(items, parent_level=3)
    assert len(parents) == 1
    assert parents[0].child_ids == ["c1"]
    assert parents[0].title == "BAB I PENDAHULUAN"


def test_group_child_tanpa_judul():
    # Child yang muncul sebelum judul apa pun tetap tertampung (parent kosong).
    parents = group_into_parents([("child", "c1")], parent_level=3)
    assert len(parents) == 1
    assert parents[0].child_ids == ["c1"]
    assert parents[0].section_number is None
