"""Bacaan untuk halaman admin: pohon panduan, rincian chunk, dan status penyuntingan.

Penulisannya (simpan, hapus, embed ulang) ada di chunk_mutations.py.
"""

from collections import defaultdict
from typing import Any

from supabase import Client

from src.admin.auth import ResourceNotFoundError
from src.utils.page_sorting import smart_page_sort_key


def _fetch_knowledge_rows(supabase: Client) -> tuple[list[dict], list[dict]]:
    """Ambil seluruh baris parent dan child untuk pohon panduan."""
    parents = (
        supabase.table("parent_documents")
        .select("parent_id, title, domain, section, updated_at")
        .order("domain")
        .order("section")
        .order("parent_id")
        .execute()
        .data
    )
    children = (
        supabase.table("child_documents")
        .select("id, parent_id, title, pages, source, embedding_status, updated_at")
        .order("parent_id")
        .execute()
        .data
    )
    return parents, children


def _group_children(children: list[dict]) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """Kelompokkan child per parent (terurut halaman) dan tentukan berkas sumber tiap parent."""
    children_by_parent: dict[str, list[dict]] = defaultdict(list)
    source_by_parent: dict[str, str] = {}
    for child in children:
        children_by_parent[child["parent_id"]].append(
            {
                "id": child["id"],
                "title": child["title"],
                "pages": _sorted_pages(child.get("pages")),
                "embedding_status": child["embedding_status"],
            }
        )
        # Nama berkas sumber hanya tersimpan pada child; child pertama mewakili parent-nya.
        if child.get("source"):
            source_by_parent.setdefault(child["parent_id"], child["source"])
    for siblings in children_by_parent.values():
        siblings.sort(key=_first_page_sort_key)
    return children_by_parent, source_by_parent


def _group_documents(
    parents: list[dict], children_by_parent: dict[str, list[dict]], source_by_parent: dict[str, str]
) -> dict[tuple[str, str], dict[str, list[dict]]]:
    """Susun parent menjadi struktur dokumen -> bab (section) -> daftar parent."""
    # documents[(domain, source)][section] = daftar parent
    documents: dict[tuple[str, str], dict[str, list[dict]]] = {}
    for parent in parents:
        parent_id = parent["parent_id"]
        document_key = (parent.get("domain", ""), source_by_parent.get(parent_id, ""))
        chapters = documents.setdefault(document_key, {})
        own_children = children_by_parent.get(parent_id, [])
        chapters.setdefault(parent["section"], []).append(
            {
                "parent_id": parent_id,
                "title": parent["title"],
                "child_count": len(own_children),
                "children": own_children,
            }
        )
    return documents


def list_knowledge_tree(supabase: Client) -> dict[str, Any]:
    """Susun pohon panduan: dokumen, bab (section), parent, lalu child."""
    parents, children = _fetch_knowledge_rows(supabase)
    children_by_parent, source_by_parent = _group_children(children)
    documents = _group_documents(parents, children_by_parent, source_by_parent)

    return {
        "summary": {
            "total_documents": len(documents),
            "total_parents": len(parents),
            "total_children": len(children),
            "last_updated_at": max(
                (row["updated_at"] for row in (*parents, *children) if row.get("updated_at")),
                default=None,
            ),
        },
        "documents": [
            {
                "domain": domain,
                "source": source,
                "chapters": [
                    {"section": section, "parents": section_parents}
                    for section, section_parents in chapters.items()
                ],
            }
            for (domain, source), chapters in documents.items()
        ],
    }


def _sorted_pages(pages: list[str] | None) -> list[str]:
    """Urutkan nomor halaman secara alami (2 sebelum 10)."""
    return sorted(pages or [], key=smart_page_sort_key)


def _first_page_sort_key(child: dict) -> tuple:
    """Urutkan child menurut halaman pertamanya; child tanpa halaman di akhir."""
    return smart_page_sort_key(child["pages"][0]) if child["pages"] else (2,)


def get_chunk_detail(child_id: str, supabase: Client) -> dict[str, Any]:
    """Rincian satu child beserta parent dan waktu embed ulang terakhirnya."""
    child = _first_row(supabase.table("child_documents").select("*").eq("id", child_id))
    if child is None:
        raise ResourceNotFoundError(f"Child chunk {child_id} not found")

    parent = None
    if child.get("parent_id"):
        parent = _first_row(
            supabase.table("parent_documents")
            .select("parent_id, title, section")
            .eq("parent_id", child["parent_id"])
        )
    last_reembed = _first_row(
        supabase.table("chunk_edit_logs")
        .select("reembedded_at")
        .eq("child_id", child_id)
        .eq("status", "success")
        .order("reembedded_at", desc=True)
    )

    return {
        "id": child["id"],
        "title": child["title"],
        "pages": ", ".join(_sorted_pages(child.get("pages"))),
        "content": child["content"],
        "embedding_status": child["embedding_status"],
        "reembedded_at": last_reembed["reembedded_at"] if last_reembed else None,
        "parent": {"parent_id": parent["parent_id"], "title": parent["title"]} if parent else None,
        "section": parent["section"] if parent else child.get("section"),
        "domain": child.get("domain", ""),
        "source": child.get("source", ""),
    }


def get_edit_status(child_id: str, supabase: Client) -> dict[str, Any] | None:
    """Catatan penyuntingan terakhir satu chunk; None bila belum pernah disunting."""
    return _first_row(
        supabase.table("chunk_edit_logs")
        .select("*")
        .eq("child_id", child_id)
        .order("edited_at", desc=True)
    )


def _first_row(query) -> dict[str, Any] | None:
    """Baris pertama hasil kueri, atau None bila kosong."""
    rows = query.limit(1).execute().data
    return rows[0] if rows else None
