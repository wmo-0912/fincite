from fincite.retrieval.lexical import SearchHit
from fincite.retrieval.page_context import expand_adjacent_pages


def _chunk(chunk_id: str, page: int, text: str) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": "000333-2024-annual",
        "year": 2024,
        "pdf_page": page,
        "text": text,
    }


def test_adjacent_expansion_adds_previous_and_next_pages_once() -> None:
    chunks = [
        _chunk("p54", 54, "previous"),
        _chunk("p55", 55, "parent evidence"),
        _chunk("p56", 56, "continuation with more detail"),
    ]
    hits = [SearchHit(chunk=chunks[1], score=0.9)]
    expanded = expand_adjacent_pages(hits, chunks)
    assert [hit.chunk["chunk_id"] for hit in expanded] == ["p55", "p54", "p56"]


def test_adjacent_expansion_keeps_original_limit_safe() -> None:
    chunks = [
        _chunk("p1", 1, "first"),
        _chunk("p2", 2, "second"),
        _chunk("p3", 3, "third"),
    ]
    hits = [SearchHit(chunk=chunks[0], score=0.8)]
    expanded = expand_adjacent_pages(hits, chunks, max_parent_hits=0)
    assert expanded == hits
