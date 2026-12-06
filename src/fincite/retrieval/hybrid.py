"""Hybrid retrieval combining BM25 and dense embeddings."""

from __future__ import annotations

from typing import Any

from fincite.retrieval.dense import DenseIndex
from fincite.retrieval.lexical import LexicalIndex, RetrievalError, SearchHit


class HybridIndex:
    def __init__(
        self,
        lexical: LexicalIndex,
        dense: DenseIndex,
        *,
        alpha: float = 0.5,
    ) -> None:
        if not 0 <= alpha <= 1:
            raise RetrievalError("hybrid alpha must be between 0 and 1")
        if [chunk["chunk_id"] for chunk in lexical.chunks] != [
            chunk["chunk_id"] for chunk in dense.chunks
        ]:
            raise RetrievalError("lexical and dense indexes must contain identical chunks")
        self.lexical = lexical
        self.dense = dense
        self.alpha = alpha

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        years: set[int] | None = None,
    ) -> list[SearchHit]:
        depth = min(max(top_k * 10, 50), len(self.lexical.chunks))
        lexical_hits = self.lexical.search(query, top_k=depth, years=years)
        dense_hits = self.dense.search(query, top_k=depth, years=years)
        lexical_scores = _minmax({hit.chunk["chunk_id"]: hit.score for hit in lexical_hits})
        dense_scores = _minmax({hit.chunk["chunk_id"]: hit.score for hit in dense_hits})
        chunks: dict[str, dict[str, Any]] = {
            hit.chunk["chunk_id"]: hit.chunk for hit in (*lexical_hits, *dense_hits)
        }
        fused = [
            (
                chunk_id,
                self.alpha * dense_scores.get(chunk_id, 0.0)
                + (1 - self.alpha) * lexical_scores.get(chunk_id, 0.0),
            )
            for chunk_id in chunks
        ]
        fused.sort(key=lambda item: (-item[1], item[0]))
        return [
            SearchHit(chunk=chunks[chunk_id], score=score)
            for chunk_id, score in fused[:top_k]
        ]


def _minmax(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    low = min(scores.values())
    high = max(scores.values())
    if high == low:
        return {key: 1.0 for key in scores}
    return {key: (value - low) / (high - low) for key, value in scores.items()}
