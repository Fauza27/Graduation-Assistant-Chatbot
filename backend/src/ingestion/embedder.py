"""Ingestion: buat embedding potongan panduan dan unggah ke Supabase."""

import time

from loguru import logger
from openai import OpenAI
from tqdm import tqdm

from config.settings import get_settings
from src.database import get_supabase_client
from src.ingestion.loader import load_child_chunks, load_parent_chunks, validate_parent_child_links

EMBEDDING_DIMENSIONS = 2000
BATCH_SIZE = 20

# Urutan penting: "parent-non-skripsi" diperiksa sebelum "parent-skripsi".
_DOMAIN_BY_PARENT_PREFIX = (
    ("parent-non-skripsi", "NON_SKRIPSI"),
    ("parent-skripsi", "SKRIPSI"),
    ("parent-kkp", "KKP"),
)


def run_ingestion(child_chunks_path: str, parent_chunks_path: str) -> dict:
    """Muat satu pasang berkas chunk, buat embedding, lalu unggah yang belum ada di basis data."""
    children = load_child_chunks(child_chunks_path)
    parents = load_parent_chunks(parent_chunks_path)
    validate_parent_child_links(parents, children)

    logger.info("Generating embeddings untuk child chunks...")
    embeddings = get_openai_embeddings([child["content"] for child in children])

    logger.info("Uploading parent dan child chunks to Supabase...")
    stats = {
        "total_parents": len(parents),
        "total_children": len(children),
        "new_parents_inserted": upsert_parent_chunks(parents),
        "new_children_inserted": upsert_child_chunks_with_embeddings(
            children, embeddings, build_child_to_parent_map(parents)
        ),
        "embedding_dimension": len(embeddings[0]) if embeddings else 0,
    }
    logger.info("Ingestion completed: {}", stats)
    return stats


def build_child_to_parent_map(parents: list[dict]) -> dict[str, str]:
    """Peta dari setiap child_id ke parent_id-nya."""
    return {child_id: parent["parent_id"] for parent in parents for child_id in parent["child_ids"]}


def get_openai_embeddings(texts: list[str]) -> list[list[float]]:
    """Buat embedding per BATCH_SIZE teks, dengan jeda singkat di antaranya."""
    settings = get_settings()
    client = OpenAI(api_key=settings.open_api_key)
    embeddings: list[list[float]] = []
    for start in tqdm(range(0, len(texts), BATCH_SIZE), desc="Embedding batches"):
        if start:
            time.sleep(0.5)
        response = client.embeddings.create(
            model=settings.embedding_model,
            input=texts[start : start + BATCH_SIZE],
            dimensions=EMBEDDING_DIMENSIONS,
        )
        embeddings.extend(item.embedding for item in response.data)
    logger.info("Generated {} embeddings", len(embeddings))
    return embeddings


def upsert_parent_chunks(parents: list[dict]) -> int:
    """Unggah parent yang belum ada; kembalikan jumlah yang ditambahkan."""
    table = get_settings().table_parent_chunks
    existing_ids = _existing_ids(table, "parent_id")
    rows = [
        {
            "parent_id": parent["parent_id"],
            "title": parent["title"],
            "content": parent["content"],
            "section": parent["section"],
            "child_ids": parent["child_ids"],
            "domain": _domain_of(parent["parent_id"]),
        }
        for parent in parents
        if parent["parent_id"] not in existing_ids
    ]
    if rows:
        get_supabase_client().table(table).insert(rows).execute()
    logger.info("Inserted {} new parent chunks to '{}'", len(rows), table)
    return len(rows)


def upsert_child_chunks_with_embeddings(
    children: list[dict], embeddings: list[list[float]], child_to_parent_map: dict[str, str]
) -> int:
    """Unggah child yang belum ada beserta embeddingnya; kembalikan jumlah yang ditambahkan."""
    if len(children) != len(embeddings):
        raise ValueError(
            f"Number of children ({len(children)}) != number of embeddings ({len(embeddings)})"
        )

    table = get_settings().table_child_chunks
    existing_ids = _existing_ids(table, "id")
    rows = [
        _build_child_row(child, embedding, child_to_parent_map.get(child["id"], ""))
        for child, embedding in zip(children, embeddings)
        if child["id"] not in existing_ids
    ]
    for start in tqdm(range(0, len(rows), BATCH_SIZE), desc="Inserting child chunks"):
        get_supabase_client().table(table).insert(rows[start : start + BATCH_SIZE]).execute()
    logger.info("Inserted {} new child chunks to '{}'", len(rows), table)
    return len(rows)


def _existing_ids(table: str, id_column: str) -> set[str]:
    """Kumpulan id yang sudah ada di sebuah tabel, untuk menghindari duplikat."""
    rows = get_supabase_client().table(table).select(id_column).execute().data
    return {row[id_column] for row in rows}


def _build_child_row(child: dict, embedding: list[float], parent_id: str) -> dict:
    """Susun satu baris child chunk siap unggah beserta embedding dan metadatanya."""
    metadata = {
        "parent_id": parent_id,
        "title": child["title"],
        "section": child["section"],
        "pages": child.get("pages", []),
        "source": child.get("source", ""),
    }
    return {
        **metadata,
        "id": child["id"],
        "content": child["content"],
        "metadata": metadata,
        "embedding": embedding,
        "domain": _domain_of(parent_id),
    }


def _domain_of(parent_id: str) -> str:
    """Kode panduan dari awalan ID parent; selain yang terdaftar dianggap PI."""
    for prefix, domain in _DOMAIN_BY_PARENT_PREFIX:
        if parent_id.lower().startswith(prefix):
            return domain
    return "PI"
