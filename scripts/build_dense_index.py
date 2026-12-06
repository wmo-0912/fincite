"""Build and persist dense embeddings for all MySQL chunks."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from fincite.config import get_settings
from fincite.retrieval.dense import SentenceTransformerEmbedder
from fincite.retrieval.lexical import LexicalIndex, build_index_manifest
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=None)
    args = parser.parse_args()

    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    chunks = repository.load_chunks()
    model_path = settings.model_dir / Path(settings.embedding_model).name
    embedder = SentenceTransformerEmbedder(
        model_path,
        cache_dir=settings.model_dir.parent / "huggingface",
        batch_size=args.batch_size or settings.embedding_batch_size,
    )
    started = time.perf_counter()
    vectors = embedder.encode([chunk["text"] for chunk in chunks])
    repository.replace_embeddings(
        model_name=settings.embedding_model,
        chunks=chunks,
        vectors=vectors,
    )
    manifest = build_index_manifest(
        LexicalIndex(chunks),
        company_code=settings.company_code,
        dataset_version="midea-annual-v1",
    )
    manifest.update(
        {
            "index_version": "hybrid-v1",
            "engine": "bm25+dense",
            "dense": True,
            "embedding_model": settings.embedding_model,
            "dimension": int(vectors.shape[1]),
            "hybrid_alpha": settings.hybrid_alpha,
            "build_seconds": round(time.perf_counter() - started, 2),
        }
    )
    repository.record_index_manifest(manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
