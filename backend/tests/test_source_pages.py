"""Konversi label halaman tercetak buku panduan ke halaman PDF."""

from src.retrieval.source_utils import (
    format_printed_pages,
    pdf_page_indices,
    printed_page_labels,
)


def test_matched_pages_take_precedence_over_parent_pages():
    meta = {"matched_pages": ["5", "6"], "pages": ["4", "5", "6", "7"]}
    assert printed_page_labels(meta) == ["5", "6"]


def test_printed_page_maps_to_pdf_index_after_front_matter():
    # Panduan Skripsi: hlm. 4 tercetak berada pada halaman PDF 13.
    assert pdf_page_indices(["4"]) == [13]


def test_page_range_uses_first_page_and_skips_roman_labels():
    assert pdf_page_indices(["17-19", "vi"]) == [26]


def test_format_printed_pages_uses_en_dash_for_ranges():
    assert format_printed_pages(["7", "17-19"]) == "7, 17–19"


def test_missing_pages_return_empty_lists():
    assert printed_page_labels({}) == []
    assert pdf_page_indices([]) == []
