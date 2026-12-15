"""Kelola versi pedoman: impor hasil worker, pratinjau, aktifkan, dan hapus.

Alur: hasil worker (JSON parent/child) diimpor menjadi satu versi berstatus
``ready`` dengan chunk ``pending`` (belum di-embed, belum bisa dijawab). Admin
meninjau, lalu mengaktifkan: chunk versi itu di-embed dan ditandai ``success``,
versi ditandai ``active``, dan versi aktif lama untuk buku yang sama diarsipkan.
Chatbot hanya menjawab dari versi aktif (disaring di lapisan retrieval, Tahap 4).

Id chunk dari worker bersifat lokal per dokumen; di sini disematkan nomor versi
agar unik lintas versi di tabel yang sama.
"""

from __future__ import annotations

from collections.abc import Callable

from loguru import logger
from supabase import Client

from src.admin.auth import ResourceNotFoundError
from src.ingestion.embedder import get_openai_embeddings

_VERSIONS = "pedoman_versions"


def list_versions(supabase: Client) -> list[dict]:
    """Semua versi pedoman, terbaru per buku di atas."""
    return (
        supabase.table(_VERSIONS)
        .select("*")
        .order("pedoman_key")
        .order("uploaded_at", desc=True)
        .execute()
        .data
    )


def _namespace(pedoman_key: str, version_id: int, local_id: str) -> str:
    """Id global unik lintas versi, mis. 'skripsi-v7-ptas-001'."""
    return f"{pedoman_key.lower()}-v{version_id}-{local_id}"


def create_version(
    supabase: Client,
    *,
    pedoman_key: str,
    label: str,
    source_pdf: str,
    parents: list[dict],
    children: list[dict],
    uploaded_by: str | None = None,
    parser: str = "docling",
    page_count: int | None = None,
) -> dict:
    """Impor chunk hasil worker sebagai satu versi baru berstatus 'ready'.

    Chunk disisipkan dengan ``embedding_status='pending'`` sehingga belum masuk
    pencarian sampai versinya diaktifkan. Id disematkan nomor versi agar unik.
    """
    version = (
        supabase.table(_VERSIONS)
        .insert(
            {
                "pedoman_key": pedoman_key,
                "label": label,
                "source_pdf": source_pdf,
                "status": "ready",
                "parser": parser,
                "page_count": page_count,
                "uploaded_by": uploaded_by,
            }
        )
        .execute()
        .data[0]
    )
    version_id = version["version_id"]

    id_map = {child["id"]: _namespace(pedoman_key, version_id, child["id"]) for child in children}
    parent_rows = [
        {
            "parent_id": _namespace(pedoman_key, version_id, parent["parent_id"]),
            "title": parent["title"],
            "content": parent["content"],
            "section": parent["section"],
            "child_ids": [id_map[cid] for cid in parent["child_ids"]],
            "domain": pedoman_key,
            "version_id": version_id,
        }
        for parent in parents
    ]
    parent_of_child = {
        id_map[cid]: _namespace(pedoman_key, version_id, parent["parent_id"])
        for parent in parents
        for cid in parent["child_ids"]
    }
    child_rows = [
        {
            "id": id_map[child["id"]],
            "parent_id": parent_of_child.get(id_map[child["id"]], ""),
            "title": child["title"],
            "content": child["content"],
            "section": child["section"],
            "pages": child.get("pages", []),
            "source": child.get("source", ""),
            "metadata": {
                "parent_id": parent_of_child.get(id_map[child["id"]], ""),
                "title": child["title"],
                "section": child["section"],
                "pages": child.get("pages", []),
                "source": child.get("source", ""),
            },
            "domain": pedoman_key,
            "version_id": version_id,
            "embedding_status": "pending",
        }
        for child in children
    ]
    if parent_rows:
        supabase.table("parent_documents").insert(parent_rows).execute()
    if child_rows:
        supabase.table("child_documents").insert(child_rows).execute()

    logger.info(
        "Versi pedoman {} dibuat (key={}, {} parent, {} child, status ready)",
        version_id,
        pedoman_key,
        len(parent_rows),
        len(child_rows),
    )
    return {
        "version_id": version_id,
        "pedoman_key": pedoman_key,
        "status": "ready",
        "parent_count": len(parent_rows),
        "child_count": len(child_rows),
    }


def get_version(supabase: Client, version_id: int) -> dict:
    """Detail satu versi beserta pratinjau chunk child-nya."""
    versions = supabase.table(_VERSIONS).select("*").eq("version_id", version_id).execute().data
    if not versions:
        raise ResourceNotFoundError(f"Pedoman version {version_id} not found")
    children = (
        supabase.table("child_documents")
        .select("id, parent_id, title, section, pages, embedding_status")
        .eq("version_id", version_id)
        .order("id")
        .execute()
        .data
    )
    return {"version": versions[0], "children": children, "child_count": len(children)}


def ensure_activatable(supabase: Client, version_id: int) -> dict:
    """Pastikan versi ada dan belum aktif sebelum pengaktifan dijadwalkan."""
    versions = supabase.table(_VERSIONS).select("*").eq("version_id", version_id).execute().data
    if not versions:
        raise ResourceNotFoundError(f"Pedoman version {version_id} not found")
    if versions[0]["status"] == "active":
        raise ValueError("Versi ini sudah aktif.")
    return versions[0]


def activate_version(
    supabase: Client,
    version_id: int,
    *,
    embed: Callable[[list[str]], list[list[float]]] = get_openai_embeddings,
) -> dict:
    """Embed chunk versi ini, tandai aktif, dan arsipkan versi aktif lama buku yang sama."""
    versions = supabase.table(_VERSIONS).select("*").eq("version_id", version_id).execute().data
    if not versions:
        raise ResourceNotFoundError(f"Pedoman version {version_id} not found")
    version = versions[0]
    pedoman_key = version["pedoman_key"]

    children = (
        supabase.table("child_documents")
        .select("id, content")
        .eq("version_id", version_id)
        .order("id")
        .execute()
        .data
    )
    if children:
        embeddings = embed([child["content"] for child in children])
        for child, embedding in zip(children, embeddings):
            supabase.table("child_documents").update(
                {"embedding": embedding, "embedding_status": "success"}
            ).eq("id", child["id"]).execute()

    # Arsipkan versi aktif lama untuk buku yang sama sebelum mengaktifkan yang baru,
    # supaya indeks unik "satu aktif per buku" tidak bentrok.
    supabase.table(_VERSIONS).update({"status": "archived"}).eq("pedoman_key", pedoman_key).eq(
        "status", "active"
    ).execute()
    supabase.table(_VERSIONS).update({"status": "active", "activated_at": "now()"}).eq(
        "version_id", version_id
    ).execute()

    logger.info("Versi pedoman {} (key={}) diaktifkan", version_id, pedoman_key)
    return {"version_id": version_id, "pedoman_key": pedoman_key, "status": "active"}


def delete_version(supabase: Client, version_id: int) -> dict:
    """Hapus versi yang belum aktif beserta chunk-nya; versi aktif tidak boleh dihapus."""
    versions = supabase.table(_VERSIONS).select("*").eq("version_id", version_id).execute().data
    if not versions:
        raise ResourceNotFoundError(f"Pedoman version {version_id} not found")
    if versions[0]["status"] == "active":
        raise ValueError("Versi aktif tidak boleh dihapus; aktifkan versi lain dulu.")

    supabase.table("child_documents").delete().eq("version_id", version_id).execute()
    supabase.table("parent_documents").delete().eq("version_id", version_id).execute()
    supabase.table(_VERSIONS).delete().eq("version_id", version_id).execute()
    logger.info("Versi pedoman {} dihapus", version_id)
    return {"version_id": version_id, "deleted": True}
