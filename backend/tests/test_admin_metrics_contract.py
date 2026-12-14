"""Tes endpoint Monitoring dengan basis data tiruan (tidak menyentuh Supabase)."""

from datetime import date

import pytest
from fastapi import HTTPException

from src.api import admin_metrics

START, END = date(2026, 12, 1), date(2026, 12, 7)


def question(**changes) -> dict:
    """Satu baris request_metrics yang terjawab normal; `changes` menimpa kolomnya."""
    row = {
        "request_id": "r-1",
        "created_at": "2026-12-03T02:00:00+00:00",
        "channel": "website",
        "question": "Apa syarat PI?",
        "status": "success",
        "error_source": None,
        "error_type": None,
        "http_status": 200,
        "total_ms": 3000,
        "is_no_relevant_doc": False,
        "retrieved_parent_ids": [],
        "domain_detected": "PI",
    }
    return {**row, **changes}


class FakeQuery:
    """Meniru rantai kueri Supabase: mencatat panggilan, mengiris hasil di `range`."""

    def __init__(self, rows, calls):
        self.rows, self.calls, self.window = rows, calls, slice(None)

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.calls.append((name, *args))
            return self

        return record

    def range(self, first, last):
        self.calls.append(("range", first, last))
        self.window = slice(first, last + 1)
        return self

    def execute(self):
        return type("Result", (), {"data": self.rows[self.window]})()


@pytest.fixture
def database(monkeypatch):
    """Pasang tabel tiruan; tes mengisi `tables` dan memeriksa `calls`."""
    tables, calls = {"request_metrics": [], "parent_documents": [], "research_turns": []}, []

    class FakeClient:
        def table(self, name):
            calls.append(("table", name))
            return FakeQuery(tables[name], calls)

    monkeypatch.setattr(admin_metrics, "_get_supabase_client", lambda: FakeClient())
    return type("Database", (), {"tables": tables, "calls": calls})()


def test_summary_counts_each_failure_cause_and_unanswered(database):
    database.tables["request_metrics"] = [
        question(total_ms=2000),
        question(total_ms=4000),
        question(total_ms=9000, is_no_relevant_doc=True),
        question(status="quota_rejected", http_status=429, total_ms=5),
        question(status="error", error_source="openai", http_status=502, total_ms=100),
        question(status="error", error_source="retrieval", http_status=None, total_ms=100),
        question(status="error", error_source="supabase", http_status=500, total_ms=100),
        question(status="error", error_source="timeout", http_status=504, total_ms=100),
        question(
            status="error", error_source="openai", error_type="APITimeoutError", http_status=None
        ),
        question(
            status="error", error_source="unknown", error_type="RuntimeError", http_status=None
        ),
        # Ditolak sebelum diproses: bukan pertanyaan gagal, tidak ikut dihitung sama sekali.
        question(status="error", error_source="authentication", http_status=401),
        question(status="error", error_source="channel_restriction", http_status=403),
        question(status="error", error_source="validation", http_status=422),
    ]

    data = admin_metrics.get_summary(START, END)["data"]

    assert data["total"] == 10
    assert data["failed"] == {
        "quota": 1,
        "model": 1,
        "retrieval": 1,
        "database": 1,
        "timeout": 2,
        "other": 1,
    }
    assert data["unanswered"] == 1
    assert data["median_ms"] == 4000  # hanya dari tiga pertanyaan yang berhasil diproses


def test_summary_of_empty_period_has_no_median(database):
    data = admin_metrics.get_summary(START, END)["data"]

    assert data == {
        "total": 0,
        "failed": {"quota": 0, "model": 0, "retrieval": 0, "database": 0, "timeout": 0, "other": 0},
        "unanswered": 0,
        "median_ms": None,
    }


def test_period_covers_whole_days_in_wita(database):
    admin_metrics.get_summary(START, END)

    assert ("gte", "created_at", "2026-12-01T00:00:00+08:00") in database.calls
    assert ("lt", "created_at", "2026-12-08T00:00:00+08:00") in database.calls


def test_period_with_end_before_start_is_rejected(database):
    with pytest.raises(HTTPException) as error:
        admin_metrics.get_summary(END, START)

    assert error.value.status_code == 422


def test_all_rows_keeps_fetching_until_a_short_page(database, monkeypatch):
    monkeypatch.setattr(admin_metrics, "FETCH_SIZE", 2)
    database.tables["request_metrics"] = [question() for _ in range(5)]

    assert admin_metrics.get_summary(START, END)["data"]["total"] == 5


def test_questions_before_the_monitoring_start_are_never_fetched(database):
    admin_metrics.get_summary(date(2026, 9, 1), END)

    assert ("gte", "created_at", "2026-11-09T00:00:00+08:00") in database.calls


def test_questions_marked_as_testing_are_left_out_everywhere(database):
    database.tables["research_turns"] = [{"request_id": "uji"}]
    database.tables["request_metrics"] = [
        question(request_id="asli", retrieved_parent_ids=["p1"]),
        question(
            request_id="uji",
            status="quota_rejected",
            retrieved_parent_ids=["p2"],
            domain_detected="KKP",
        ),
    ]

    assert ("eq", "disposition", "test") not in database.calls
    assert admin_metrics.get_summary(START, END)["data"]["total"] == 1
    assert ("eq", "disposition", "test") in database.calls
    assert admin_metrics.list_problems(START, END, offset=0)["data"] == []
    assert [s["parent_id"] for s in admin_metrics.get_top_sections(START, END)["data"]["top"]] == [
        "p1"
    ]
    assert admin_metrics.get_domains(START, END)["data"] == [{"domain": "PI", "count": 1}]


def test_problems_are_newest_first_and_paged(database, monkeypatch):
    monkeypatch.setattr(admin_metrics, "PAGE_SIZE", 2)
    database.tables["request_metrics"] = [
        question(request_id="a", status="error", error_source="openai", http_status=502),
        question(request_id="terjawab"),
        question(request_id="ditolak", status="error", http_status=401),
        question(request_id="b", is_no_relevant_doc=True),
        question(request_id="c", status="quota_rejected", http_status=429),
    ]

    first = admin_metrics.list_problems(START, END, offset=0)
    second = admin_metrics.list_problems(START, END, offset=first["next_offset"])

    assert [row["kind"] for row in first["data"]] == ["quota", "unanswered"]
    assert first["data"][0] == {
        "request_id": "c",
        "created_at": "2026-12-03T02:00:00+00:00",
        "channel": "website",
        "question": "Apa syarat PI?",
        "kind": "quota",
    }
    assert [row["request_id"] for row in second["data"]] == ["a"]
    assert second["next_offset"] is None


def test_top_sections_rank_by_number_of_questions(database):
    database.tables["parent_documents"] = [
        {"parent_id": "p1", "title": "Panduan PI", "section": "Syarat", "domain": "PI"},
        {"parent_id": "p2", "title": "Panduan KKP", "section": "Jadwal", "domain": "KKP"},
        {"parent_id": "p3", "title": "Panduan Skripsi", "section": "Sidang", "domain": "SKRIPSI"},
    ]
    database.tables["request_metrics"] = [
        question(retrieved_parent_ids=["p2", "p2", "p1"]),  # p2 berulang, tetap dihitung sekali
        question(retrieved_parent_ids=["p2", "hilang", ""]),
        question(retrieved_parent_ids=None),
    ]

    data = admin_metrics.get_top_sections(START, END)["data"]

    assert data["top"][0] == {
        "parent_id": "p2",
        "title": "Panduan KKP",
        "section": "Jadwal",
        "domain": "KKP",
        "count": 2,
    }
    assert {"parent_id": "hilang", "count": 1} in data["top"]  # bagian yang sudah dihapus
    assert [section["parent_id"] for section in data["never_retrieved"]] == ["p3"]
    assert data["total_sections"] == 3


def test_domains_are_counted_most_frequent_first(database):
    database.tables["request_metrics"] = [
        question(domain_detected="PI"),
        question(domain_detected="PI"),
        question(domain_detected="UNKNOWN"),
        question(domain_detected=None),
        question(domain_detected="PI"),
        question(domain_detected="UNKNOWN"),
        question(domain_detected=None, status="error", http_status=401),  # ditolak, tidak dihitung
    ]

    assert admin_metrics.get_domains(START, END)["data"] == [
        {"domain": "PI", "count": 3},
        {"domain": "UNKNOWN", "count": 2},
        {"domain": "NONE", "count": 1},
    ]


def test_request_detail_returns_the_row_or_404(database):
    database.tables["request_metrics"] = [question(request_id="a")]

    assert admin_metrics.get_request_detail("a")["data"]["request_id"] == "a"

    database.tables["request_metrics"] = []
    with pytest.raises(HTTPException) as error:
        admin_metrics.get_request_detail("tidak-ada")
    assert error.value.status_code == 404


def test_only_4xx_errors_other_than_quota_count_as_rejected():
    assert admin_metrics.is_rejected(question(status="error", http_status=403))
    assert not admin_metrics.is_rejected(question(status="quota_rejected", http_status=429))
    assert not admin_metrics.is_rejected(question(status="error", http_status=None))


def test_every_monitoring_endpoint_requires_an_admin():
    dependencies = [dependency.dependency for dependency in admin_metrics.router.dependencies]

    assert dependencies == [admin_metrics.get_current_admin]
    assert sorted(route.path for route in admin_metrics.router.routes) == [
        "/admin/metrics/domains",
        "/admin/metrics/problems",
        "/admin/metrics/request/{request_id}",
        "/admin/metrics/summary",
        "/admin/metrics/top-sections",
    ]
