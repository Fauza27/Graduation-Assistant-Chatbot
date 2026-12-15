"""Tes layanan pengelolaan versi pedoman dengan klien Supabase tiruan."""

from types import SimpleNamespace

import pytest

from src.admin import pedoman_versions as pv
from src.admin.auth import ResourceNotFoundError


class FakeTable:
    """Tabel dalam memori yang meniru rantai pemanggilan klien Supabase."""

    def __init__(self, store, name):
        self._store = store
        self._name = name
        self._rows = store.setdefault(name, [])
        self._op = None
        self._payload = None
        self._filters = []

    # Operasi
    def insert(self, rows):
        self._op = "insert"
        self._payload = rows if isinstance(rows, list) else [rows]
        return self

    def select(self, *_args):
        self._op = "select"
        return self

    def update(self, values):
        self._op = "update"
        self._payload = values
        return self

    def delete(self):
        self._op = "delete"
        return self

    # Modifier
    def eq(self, column, value):
        self._filters.append((column, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def _match(self, row):
        return all(row.get(col) == val for col, val in self._filters)

    def execute(self):
        if self._op == "insert":
            inserted = []
            for row in self._payload:
                row = dict(row)
                if self._name == pv._VERSIONS and "version_id" not in row:
                    self._store["_seq"] = self._store.get("_seq", 0) + 1
                    row["version_id"] = self._store["_seq"]
                self._rows.append(row)
                inserted.append(row)
            return SimpleNamespace(data=inserted)
        if self._op == "select":
            return SimpleNamespace(data=[r for r in self._rows if self._match(r)])
        if self._op == "update":
            for row in self._rows:
                if self._match(row):
                    row.update(self._payload)
            return SimpleNamespace(data=[])
        if self._op == "delete":
            keep = [r for r in self._rows if not self._match(r)]
            self._store[self._name] = keep
            self._rows = keep
            return SimpleNamespace(data=[])
        raise AssertionError("operasi tidak dikenal")


class FakeClient:
    def __init__(self):
        self.store = {}

    def table(self, name):
        return FakeTable(self.store, name)


def _sample_chunks():
    parents = [
        {
            "parent_id": "p-001",
            "title": "2.1 Konsep",
            "content": "isi",
            "section": "BAB II > 2.1 Konsep",
            "child_ids": ["c-001", "c-002"],
        }
    ]
    children = [
        {
            "id": "c-001",
            "title": "a",
            "content": "isi a",
            "section": "s",
            "pages": ["5"],
            "source": "X",
        },
        {
            "id": "c-002",
            "title": "b",
            "content": "isi b",
            "section": "s",
            "pages": ["6"],
            "source": "X",
        },
    ]
    return parents, children


def test_create_version_menyematkan_versi_dan_status_pending():
    client = FakeClient()
    parents, children = _sample_chunks()
    result = pv.create_version(
        client,
        pedoman_key="SKRIPSI",
        label="Panduan Skripsi 2025",
        source_pdf="skripsi2025.pdf",
        parents=parents,
        children=children,
        uploaded_by=None,
    )
    vid = result["version_id"]
    assert result["status"] == "ready"
    assert result["child_count"] == 2

    child_rows = client.store["child_documents"]
    ids = {row["id"] for row in child_rows}
    assert ids == {f"skripsi-v{vid}-c-001", f"skripsi-v{vid}-c-002"}
    assert all(row["embedding_status"] == "pending" for row in child_rows)
    assert all(row["version_id"] == vid and row["domain"] == "SKRIPSI" for row in child_rows)

    parent_row = client.store["parent_documents"][0]
    assert parent_row["parent_id"] == f"skripsi-v{vid}-p-001"
    assert parent_row["child_ids"] == [f"skripsi-v{vid}-c-001", f"skripsi-v{vid}-c-002"]
    # Child menunjuk ke parent global yang benar.
    assert child_rows[0]["parent_id"] == f"skripsi-v{vid}-p-001"


def test_activate_meng_embed_dan_mengarsipkan_versi_lama():
    client = FakeClient()
    parents, children = _sample_chunks()
    # Versi lama yang aktif untuk buku yang sama.
    client.store["pedoman_versions"] = [
        {"version_id": 1, "pedoman_key": "SKRIPSI", "status": "active"}
    ]
    client.store["_seq"] = 1
    new = pv.create_version(
        client,
        pedoman_key="SKRIPSI",
        label="baru",
        source_pdf="x.pdf",
        parents=parents,
        children=children,
    )
    calls = []

    def fake_embed(texts):
        calls.append(list(texts))
        return [[0.1, 0.2] for _ in texts]

    pv.activate_version(client, new["version_id"], embed=fake_embed)

    assert calls == [["isi a", "isi b"]]  # embed dipanggil untuk isi child
    child_rows = client.store["child_documents"]
    assert all(row["embedding_status"] == "success" for row in child_rows)
    assert all(row["embedding"] == [0.1, 0.2] for row in child_rows)

    versions = {v["version_id"]: v["status"] for v in client.store["pedoman_versions"]}
    assert versions[1] == "archived"  # versi lama diarsipkan
    assert versions[new["version_id"]] == "active"


def test_delete_menolak_versi_aktif():
    client = FakeClient()
    client.store["pedoman_versions"] = [{"version_id": 3, "pedoman_key": "PI", "status": "active"}]
    with pytest.raises(ValueError, match="aktif"):
        pv.delete_version(client, 3)


def test_delete_versi_nonaktif_menghapus_chunk():
    client = FakeClient()
    client.store["pedoman_versions"] = [{"version_id": 4, "pedoman_key": "PI", "status": "ready"}]
    client.store["child_documents"] = [{"id": "x", "version_id": 4}, {"id": "y", "version_id": 5}]
    client.store["parent_documents"] = [{"parent_id": "p", "version_id": 4}]
    pv.delete_version(client, 4)
    assert client.store["child_documents"] == [{"id": "y", "version_id": 5}]
    assert client.store["parent_documents"] == []
    assert client.store["pedoman_versions"] == []


def test_get_version_tidak_ada():
    client = FakeClient()
    with pytest.raises(ResourceNotFoundError):
        pv.get_version(client, 999)
