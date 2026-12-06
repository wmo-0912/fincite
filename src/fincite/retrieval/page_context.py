"""Controlled adjacent-page expansion for continuation tables and explanations."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from fincite.retrieval.lexical import SearchHit


def expand_adjacent_pages(
    hits: Sequence[SearchHit],
    chunks: Sequence[dict[str, Any]],
    *,
    max_parent_hits: int = 3,
) -> list[SearchHit]:
    """Append one chunk from each neighboring page around the top hits."""

    existing_ids = {hit.chunk["chunk_id"] for hit in hits}
    by_page: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for chunk in chunks:
        key = (str(chunk["document_id"]), int(chunk["pdf_page"]))
        by_page.setdefault(key, []).append(chunk)

    expanded = list(hits)
    for hit in hits[:max_parent_hits]:
        document_id = str(hit.chunk["document_id"])
        page = int(hit.chunk["pdf_page"])
        for neighbor in (page - 1, page + 1):
            candidates = by_page.get((document_id, neighbor), [])
            if not candidates:
                continue
            chunk = max(candidates, key=lambda item: len(str(item["text"])))
            chunk_id = str(chunk["chunk_id"])
            if chunk_id in existing_ids:
                continue
            expanded.append(
                SearchHit(
                    chunk=chunk,
                    score=max(hit.score - 0.05, 0.0),
                )
            )
            existing_ids.add(chunk_id)
    return expanded
