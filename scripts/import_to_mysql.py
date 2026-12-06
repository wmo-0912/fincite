"""Import page/chunk artifacts into MySQL and record the lexical index."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fincite.config import get_settings
from fincite.ingestion.manifest import ReportManifest
from fincite.ingestion.pipeline import document_id
from fincite.retrieval.lexical import LexicalIndex, build_index_manifest
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    settings = get_settings()
    database = MySQLDatabase(settings)
    repository = ReportRepository(database)
    manifest = ReportManifest.load(args.manifest)
    repository.upsert_company(manifest)

    all_chunks: list[dict] = []
    for source in manifest.reports:
        doc_id = document_id(manifest.company_code, source.report_year)
        pages = _read_jsonl(args.data_dir / "extracted" / "pages" / f"{doc_id}.jsonl")
        chunks = _read_jsonl(args.data_dir / "chunks" / f"{doc_id}.jsonl")
        quality = json.loads(
            (args.data_dir / "extracted" / "quality_reports" / f"{doc_id}.json").read_text(
                encoding="utf-8"
            )
        )
        repository.replace_report(
            source=source,
            document_id=doc_id,
            sha256=quality["sha256"],
            page_count=quality["page_count"],
            pages=pages,
            chunks=chunks,
            quality=quality,
        )
        all_chunks.extend(chunks)
        print(f"imported {doc_id}: {len(pages)} pages, {len(chunks)} chunks")

    index_manifest = build_index_manifest(
        LexicalIndex(all_chunks),
        company_code=manifest.company_code,
        dataset_version=manifest.dataset_version,
    )
    repository.record_index_manifest(index_manifest)
    print(json.dumps(index_manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
