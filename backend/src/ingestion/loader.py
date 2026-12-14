"""Baca dan periksa berkas JSON potongan panduan sebelum diunggah."""

import json
from collections import Counter
from pathlib import Path

from loguru import logger


def load_child_chunks(path: str | Path) -> list[dict]:
    """Muat child chunk dari berkas JSON dan periksa field wajibnya."""
    return _load_chunks(path, "Child", "id", {"id", "title", "content", "section"})


def load_parent_chunks(path: str | Path) -> list[dict]:
    """Muat parent chunk dari berkas JSON dan periksa field wajibnya."""
    return _load_chunks(
        path, "Parent", "parent_id", {"parent_id", "title", "content", "section", "child_ids"}
    )


def _load_chunks(
    path: str | Path, kind: str, id_field: str, required_fields: set[str]
) -> list[dict]:
    """Muat satu berkas; tolak bila ada kolom yang hilang atau ID yang berulang."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{kind} chunks file not found: {path}")
    chunks = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(chunks, list):
        raise ValueError(f"{kind} chunks must be JSON array")

    for index, chunk in enumerate(chunks):
        if missing := required_fields - chunk.keys():
            raise ValueError(
                f"{kind} chunk index {index} (id={chunk.get(id_field, '?')}) "
                f"missing fields: {missing}"
            )
    counts = Counter(chunk[id_field] for chunk in chunks)
    if duplicates := {chunk_id for chunk_id, count in counts.items() if count > 1}:
        raise ValueError(f"Duplicate {kind.lower()} chunk IDs: {duplicates}")

    logger.info("Loaded {} {} chunks from {}", len(chunks), kind.lower(), path.name)
    return chunks


def validate_parent_child_links(parents: list[dict], children: list[dict]) -> None:
    """Pastikan setiap child yang dirujuk parent memang ada; ingatkan child tanpa parent."""
    child_ids = {child["id"] for child in children}
    linked_ids: set[str] = set()
    for parent in parents:
        for child_id in parent["child_ids"]:
            if child_id not in child_ids:
                raise ValueError(
                    f"Parent '{parent['parent_id']}' refers to child '{child_id}' "
                    f"which does not exist in child chunks"
                )
            linked_ids.add(child_id)

    if orphans := child_ids - linked_ids:
        logger.warning(
            "Child chunks without parent: {}. They will not be able to fetch their parent.", orphans
        )
    logger.info(
        "Validation OK: {} parents, {} children, {} links valid",
        len(parents),
        len(children),
        len(linked_ids),
    )
