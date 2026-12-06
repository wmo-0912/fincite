"""Evaluate raw and adjacent-expanded retrieval without calling a generation model."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fincite.config import get_settings
from fincite.retrieval.dense import DenseIndex, SentenceTransformerEmbedder
from fincite.retrieval.hybrid import HybridIndex
from fincite.retrieval.lexical import LexicalIndex, SearchHit
from fincite.retrieval.page_context import expand_adjacent_pages
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--name", default="retrieval-text-v1")
    args = parser.parse_args()

    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    chunks = repository.load_chunks()
    lexical = LexicalIndex(chunks)
    loaded = repository.load_embeddings(model_name=settings.embedding_model)
    if loaded is None:
        raise RuntimeError("dense embeddings are missing")
    embedding_ids, matrix = loaded
    positions = {chunk_id: index for index, chunk_id in enumerate(embedding_ids)}
    ordered = matrix[
        [positions[str(chunk["chunk_id"])] for chunk in chunks]
    ]
    model_path = settings.model_dir / settings.embedding_model.rsplit("/", 1)[-1]
    embedder = SentenceTransformerEmbedder(
        model_path,
        cache_dir=settings.model_dir.parent / "huggingface",
        batch_size=settings.embedding_batch_size,
    )
    index = HybridIndex(
        lexical,
        DenseIndex(chunks, ordered, embedder),
        alpha=settings.hybrid_alpha,
    )

    gold = [
        json.loads(line)
        for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip() and json.loads(line).get("answerable")
    ]
    result = {"raw": [], "expanded": []}
    for item in gold:
        years = set(item["years"])
        hits = index.search(item["question"], top_k=5, years=years)
        expanded = expand_adjacent_pages(hits, chunks)
        required = {
            (int(page["year"]), int(page["pdf_page"]))
            for page in item["required_pages"]
        }
        result["raw"].append(_score(item["id"], required, hits))
        result["expanded"].append(_score(item["id"], required, expanded))

    summary = {
        name: _summary(rows)
        for name, rows in result.items()
    }
    report = {
        "name": args.name,
        "dataset": str(args.dataset),
        "summary": summary,
        "results": result,
    }
    output = Path("evals/results") / f"{args.name}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {output}")
    return 0


def _score(
    question_id: str,
    required: set[tuple[int, int]],
    hits: list[SearchHit],
) -> dict:
    actual = {(hit.year, hit.page) for hit in hits}
    return {
        "question_id": question_id,
        "required_pages": sorted([list(page) for page in required]),
        "actual_pages": sorted([list(page) for page in actual]),
        "any_hit": bool(actual & required),
        "all_hit": required.issubset(actual),
    }


def _summary(rows: list[dict]) -> dict:
    total = len(rows)
    return {
        "questions": total,
        "any_hit_at_5": f"{sum(row['any_hit'] for row in rows)}/{total}",
        "all_gold_at_5": f"{sum(row['all_hit'] for row in rows)}/{total}",
    }


if __name__ == "__main__":
    sys.exit(main())
