import numpy as np

from fincite.retrieval.dense import DenseIndex
from fincite.retrieval.hybrid import HybridIndex
from fincite.retrieval.lexical import LexicalIndex


class FakeEmbedder:
    def encode(self, texts):
        return np.array([[1.0, 0.0] for _ in texts], dtype=np.float32)


def _chunk(chunk_id: str, year: int, text: str) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": f"000333-{year}-annual",
        "company_code": "000333",
        "year": year,
        "pdf_page": 10,
        "reported_page": "8",
        "section": "管理层讨论与分析",
        "chunk_type": "text",
        "text": text,
        "bbox": [0, 0, 595, 842],
        "chunk_hash": chunk_id,
    }


def test_hybrid_search_respects_year_filter() -> None:
    chunks = [
        _chunk("c1", 2024, "2024年研发投入增长"),
        _chunk("c2", 2025, "2025年研发投入增长"),
    ]
    vectors = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    hybrid = HybridIndex(
        LexicalIndex(chunks),
        DenseIndex(chunks, vectors, FakeEmbedder()),
        alpha=0.5,
    )
    hits = hybrid.search("研发投入", top_k=2, years={2025})
    assert [hit.chunk["chunk_id"] for hit in hits] == ["c2"]
