"""Validate chunks and write the BM25 index manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fincite.retrieval.lexical import LexicalIndex, build_index_manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--company-code", default="000333")
    parser.add_argument("--dataset-version", default="midea-annual-v1")
    args = parser.parse_args()

    index = LexicalIndex.from_dir(args.data_dir / "chunks")
    manifest = build_index_manifest(
        index,
        company_code=args.company_code,
        dataset_version=args.dataset_version,
    )
    output = args.data_dir / "index" / "manifest.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
