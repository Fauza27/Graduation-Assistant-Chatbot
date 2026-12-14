"""Tes endpoint admin versi pedoman: pemetaan error dan perkabelan ke layanan."""

import pytest
from fastapi import BackgroundTasks, HTTPException

from src.admin.auth import ResourceNotFoundError, get_current_admin
from src.api import admin_pedoman
from src.api.admin_pedoman import ImportVersionRequest


def _raise(exc):
    def _fn(*_args, **_kwargs):
        raise exc

    return _fn


def test_router_dilindungi_login_admin():
    dependencies = [dep.dependency for dep in admin_pedoman.router.dependencies]
    assert get_current_admin in dependencies
    assert admin_pedoman.router.prefix == "/admin/pedoman"


def test_list_membungkus_hasil_layanan(monkeypatch):
    monkeypatch.setattr(
        admin_pedoman.pedoman_versions, "list_versions", lambda _s: [{"version_id": 1}]
    )
    assert admin_pedoman.list_pedoman_versions(supabase=object()) == {
        "versions": [{"version_id": 1}]
    }


def test_get_version_tidak_ada_jadi_404(monkeypatch):
    monkeypatch.setattr(
        admin_pedoman.pedoman_versions, "get_version", _raise(ResourceNotFoundError("x"))
    )
    with pytest.raises(HTTPException) as exc:
        admin_pedoman.get_pedoman_version(1, supabase=object())
    assert exc.value.status_code == 404


def test_activate_versi_aktif_jadi_409(monkeypatch):
    monkeypatch.setattr(
        admin_pedoman.pedoman_versions, "ensure_activatable", _raise(ValueError("sudah aktif"))
    )
    with pytest.raises(HTTPException) as exc:
        admin_pedoman.activate_pedoman_version(1, BackgroundTasks(), supabase=object())
    assert exc.value.status_code == 409


def test_activate_menjadwalkan_tugas_latar(monkeypatch):
    monkeypatch.setattr(
        admin_pedoman.pedoman_versions, "ensure_activatable", lambda *_a: {"status": "ready"}
    )
    tasks = BackgroundTasks()
    result = admin_pedoman.activate_pedoman_version(5, tasks, supabase=object())
    assert result["status"] == "processing"
    assert result["version_id"] == 5
    assert len(tasks.tasks) == 1  # pengaktifan dijadwalkan di latar belakang


def test_delete_versi_aktif_jadi_409(monkeypatch):
    monkeypatch.setattr(
        admin_pedoman.pedoman_versions, "delete_version", _raise(ValueError("aktif"))
    )
    with pytest.raises(HTTPException) as exc:
        admin_pedoman.delete_pedoman_version(2, supabase=object())
    assert exc.value.status_code == 409


def test_import_meneruskan_payload_ke_layanan(monkeypatch):
    captured = {}

    def fake_create(_supabase, **kwargs):
        captured.update(kwargs)
        return {"version_id": 9, "status": "ready"}

    monkeypatch.setattr(admin_pedoman.pedoman_versions, "create_version", fake_create)
    req = ImportVersionRequest(
        pedoman_key="SKRIPSI",
        label="Panduan Skripsi 2025",
        source_pdf="x.pdf",
        parents=[
            {"parent_id": "p1", "title": "t", "content": "c", "section": "s", "child_ids": ["c1"]}
        ],
        children=[{"id": "c1", "title": "t", "content": "c", "section": "s"}],
    )
    result = admin_pedoman.import_pedoman_version(req, admin={"sub": "admin-1"}, supabase=object())
    assert result == {"version_id": 9, "status": "ready"}
    assert captured["pedoman_key"] == "SKRIPSI"
    assert captured["uploaded_by"] == "admin-1"
    # Model Pydantic diubah ke dict untuk layanan.
    assert captured["children"] == [
        {"id": "c1", "title": "t", "content": "c", "section": "s", "pages": [], "source": ""}
    ]
