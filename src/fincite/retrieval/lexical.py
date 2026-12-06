"""Page-aware BM25 retrieval over annual-report chunks."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi


class RetrievalError(ValueError):
    """Raised when the local lexical index cannot be built or queried."""


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk: dict[str, Any]
    score: float

    @property
    def year(self) -> int:
        return int(self.chunk["year"])

    @property
    def page(self) -> int:
        return int(self.chunk["pdf_page"])


_ASCII_TERM = re.compile(r"[a-zA-Z]+(?:[-_][a-zA-Z0-9]+)*|\d+(?:\.\d+)?")
_CHINESE_RUN = re.compile(r"[\u3400-\u9fff]+")


def tokenize(text: str) -> list[str]:
    """Create deterministic Chinese bigrams plus ASCII/numeric terms."""

    tokens: list[str] = [match.group(0).lower() for match in _ASCII_TERM.finditer(text)]
    for match in _CHINESE_RUN.finditer(text):
        run = match.group(0)
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens


def load_chunks(chunks_dir: Path) -> list[dict[str, Any]]:
    files = sorted(chunks_dir.glob("*.jsonl"))
    if not files:
        raise RetrievalError(f"no chunk files found in {chunks_dir}")
    chunks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in files:
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise RetrievalError(f"bad JSON in {path.name}:{line_number}") from exc
                chunk_id = str(chunk.get("chunk_id", ""))
                if not chunk_id or chunk_id in seen:
                    raise RetrievalError(f"missing or duplicate chunk_id in {path.name}")
                seen.add(chunk_id)
                chunks.append(chunk)
    return chunks


class LexicalIndex:
    """In-memory BM25 index appropriate for the MVP report scale."""

    def __init__(self, chunks: Iterable[dict[str, Any]]) -> None:
        self.chunks = list(chunks)
        if not self.chunks:
            raise RetrievalError("cannot build BM25 index without chunks")
        tokenized = [tokenize(str(chunk["text"])) for chunk in self.chunks]
        if not all(tokenized):
            raise RetrievalError("every indexed chunk must contain searchable text")
        self.bm25 = BM25Okapi(tokenized)

    @classmethod
    def from_dir(cls, chunks_dir: Path) -> LexicalIndex:
        return cls(load_chunks(chunks_dir))

    @property
    def years(self) -> tuple[int, ...]:
        return tuple(sorted({int(chunk["year"]) for chunk in self.chunks}))

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        years: set[int] | None = None,
    ) -> list[SearchHit]:
        query_tokens = tokenize(query)
        if not query_tokens:
            raise RetrievalError("query has no searchable terms")
        if not 1 <= top_k <= 50:
            raise RetrievalError("top_k must be between 1 and 50")
        scores = self.bm25.get_scores(query_tokens)
        candidates = [
            (index, float(scores[index]))
            for index, chunk in enumerate(self.chunks)
            if years is None or int(chunk["year"]) in years
        ]
        candidates.sort(key=lambda item: (-item[1], self.chunks[item[0]]["chunk_id"]))
        return [
            SearchHit(chunk=self.chunks[index], score=score)
            for index, score in candidates[:top_k]
        ]


def build_index_manifest(
    index: LexicalIndex,
    *,
    company_code: str,
    dataset_version: str,
) -> dict[str, Any]:
    return {
        "index_version": "lexical-v1",
        "engine": "bm25",
        "dense": False,
        "company_code": company_code,
        "dataset_version": dataset_version,
        "years": list(index.years),
        "chunks": len(index.chunks),
        "pages": len(
            {
                (str(chunk["document_id"]), int(chunk["pdf_page"]))
                for chunk in index.chunks
            }
        ),
        "malformed_chunks": 0,
    }
