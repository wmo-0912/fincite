"""Dense embedding retrieval and optional Sentence Transformers backend."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from fincite.retrieval.lexical import RetrievalError, SearchHit


class Embedder(Protocol):
    def encode(self, texts: Sequence[str]) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    """Lazy local Sentence Transformers adapter.

    The caller supplies a model directory and cache directory, keeping model
    files outside the operating-system user profile.
    """

    def __init__(self, model_path: Path, *, cache_dir: Path, batch_size: int = 32) -> None:
        from sentence_transformers import SentenceTransformer

        if not model_path.exists():
            raise RetrievalError(
                f"embedding model does not exist: {model_path}; "
                "run scripts/download_embedding_model.py first"
            )
        self.batch_size = batch_size
        self.model = SentenceTransformer(
            str(model_path),
            cache_folder=str(cache_dir),
            device="cpu",
        )

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        vectors = self.model.encode(
            list(texts),
            batch_size=self.batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        return np.asarray(vectors, dtype=np.float32)


class DenseIndex:
    def __init__(
        self,
        chunks: Sequence[dict[str, Any]],
        vectors: np.ndarray,
        embedder: Embedder,
    ) -> None:
        self.chunks = list(chunks)
        self.vectors = np.asarray(vectors, dtype=np.float32)
        self.embedder = embedder
        if len(self.chunks) != len(self.vectors):
            raise RetrievalError("chunk and embedding counts do not match")
        if not self.chunks:
            raise RetrievalError("cannot build dense index without chunks")
        norms = np.linalg.norm(self.vectors, axis=1, keepdims=True)
        if np.any(norms == 0):
            raise RetrievalError("dense vectors must have non-zero norm")
        self.vectors = self.vectors / norms

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        years: set[int] | None = None,
    ) -> list[SearchHit]:
        query_vector = self.embedder.encode([query])[0]
        norm = float(np.linalg.norm(query_vector))
        if norm == 0:
            raise RetrievalError("query embedding has zero norm")
        scores = self.vectors @ (query_vector / norm)
        candidates = [
            (index, float(scores[index]))
            for index, chunk in enumerate(self.chunks)
            if years is None or int(chunk["year"]) in years
        ]
        candidates.sort(key=lambda item: (-item[1], self.chunks[item[0]]["chunk_id"]))
        return [
            SearchHit(chunk=self.chunks[index], score=max(score, 0.0))
            for index, score in candidates[:top_k]
        ]
