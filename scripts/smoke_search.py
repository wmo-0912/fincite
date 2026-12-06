"""Smoke-test lexical retrieval against the local annual-report corpus."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fincite.retrieval.lexical import LexicalIndex

QUERIES = (
    ("2025年营业收入", {2025}),
    ("2024年研发投入", {2024}),
    ("2023年经营活动产生的现金流量净额", {2023}),
    ("2022年智能家居业务收入", {2022}),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    index = LexicalIndex.from_dir(args.data_dir / "chunks")
    for query, years in QUERIES:
        hits = index.search(query, top_k=3, years=years)
        print(f"\nQUERY {query} years={sorted(years)}")
        for rank, hit in enumerate(hits, start=1):
            snippet = " ".join(hit.chunk["text"].split())[:180]
            print(
                f"  {rank}. {hit.year} PDF p.{hit.page} "
                f"score={hit.score:.4f} {snippet}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
