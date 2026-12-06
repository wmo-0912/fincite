"""Deterministic report ingestion from validated PDFs to page/chunk artifacts."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from fincite.domain.models import BoundingBox
from fincite.ingestion.chunker import PageText, chunk_page
from fincite.ingestion.manifest import ReportManifest, ReportSource
from fincite.ingestion.page_metadata import detect_reported_page, detect_section
from fincite.ingestion.pdf import PdfExtraction, extract_pdf


class IngestionError(ValueError):
    """Raised when source verification or artifact generation fails."""


@dataclass(frozen=True, slots=True)
class IngestedReport:
    document_id: str
    report_year: int
    sha256: str
    page_count: int
    chunk_count: int
    blank_pages: tuple[int, ...]
    likely_scanned_pages: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class IngestionSummary:
    company_code: str
    dataset_version: str
    reports: tuple[IngestedReport, ...]
    total_pages: int
    total_chunks: int


def document_id(company_code: str, report_year: int) -> str:
    return f"{company_code}-{report_year}-annual"


def ingest_manifest(manifest_path: Path, data_dir: Path) -> IngestionSummary:
    manifest = ReportManifest.load(manifest_path)
    raw_dir = data_dir / "raw_pdfs" / "midea"
    pages_dir = data_dir / "extracted" / "pages"
    chunks_dir = data_dir / "chunks"
    quality_dir = data_dir / "extracted" / "quality_reports"
    for directory in (pages_dir, chunks_dir, quality_dir):
        directory.mkdir(parents=True, exist_ok=True)

    ingested: list[IngestedReport] = []
    for source in manifest.reports:
        pdf_path = raw_dir / source.file_name
        if not pdf_path.is_file():
            raise IngestionError(f"missing report PDF: {pdf_path}")
        extraction = extract_pdf(pdf_path)
        _verify_expected(source, extraction)
        doc_id = document_id(manifest.company_code, source.report_year)
        page_records, chunks = _build_records(doc_id, source, extraction, manifest.company_code)
        _write_jsonl(pages_dir / f"{doc_id}.jsonl", page_records)
        _write_jsonl(chunks_dir / f"{doc_id}.jsonl", chunks)
        quality = {
            "document_id": doc_id,
            "report_year": source.report_year,
            "source_url": source.source_url,
            "source_name": source.source_name,
            "sha256": extraction.sha256,
            "page_count": extraction.page_count,
            "total_chars": extraction.total_chars,
            "blank_pages": list(extraction.blank_pages),
            "likely_scanned_pages": list(extraction.likely_scanned_pages),
            "chunk_count": len(chunks),
            "status": (
                "warning"
                if extraction.blank_pages or extraction.likely_scanned_pages
                else "passed"
            ),
        }
        _write_json(quality_dir / f"{doc_id}.json", quality)
        ingested.append(
            IngestedReport(
                document_id=doc_id,
                report_year=source.report_year,
                sha256=extraction.sha256,
                page_count=extraction.page_count,
                chunk_count=len(chunks),
                blank_pages=extraction.blank_pages,
                likely_scanned_pages=extraction.likely_scanned_pages,
            )
        )

    summary = IngestionSummary(
        company_code=manifest.company_code,
        dataset_version=manifest.dataset_version,
        reports=tuple(ingested),
        total_pages=sum(report.page_count for report in ingested),
        total_chunks=sum(report.chunk_count for report in ingested),
    )
    _write_json(data_dir / "extracted" / "manifest.json", asdict(summary))
    return summary


def _verify_expected(source: ReportSource, extraction: PdfExtraction) -> None:
    if source.expected_sha256 and source.expected_sha256 != extraction.sha256:
        raise IngestionError(
            f"{source.report_year} SHA256 mismatch: expected {source.expected_sha256}, "
            f"got {extraction.sha256}"
        )
    if source.expected_page_count and source.expected_page_count != extraction.page_count:
        raise IngestionError(
            f"{source.report_year} page count mismatch: expected "
            f"{source.expected_page_count}, got {extraction.page_count}"
        )


def _build_records(
    doc_id: str,
    source: ReportSource,
    extraction: PdfExtraction,
    company_code: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    page_records: list[dict[str, Any]] = []
    chunk_records: list[dict[str, Any]] = []
    current_section: str | None = None
    for page in extraction.pages:
        current_section = detect_section(page.text) or current_section
        reported_page = detect_reported_page(page.text)
        page_record = {
            "document_id": doc_id,
            "company_code": company_code,
            "year": source.report_year,
            "pdf_page": page.pdf_page,
            "reported_page": reported_page,
            "page_mapping_confidence": "medium" if reported_page else "unknown",
            "section": current_section,
            "text": page.text,
            "text_chars": page.text_chars,
            "is_blank": page.is_blank,
            "likely_scanned": page.likely_scanned,
            "width": page.width,
            "height": page.height,
            "source_hash": extraction.sha256,
        }
        page_records.append(page_record)
        if page.is_blank:
            continue
        page_text = PageText(
            document_id=doc_id,
            company_code=company_code,
            year=source.report_year,
            pdf_page=page.pdf_page,
            text=page.text,
            reported_page=reported_page,
            section=current_section,
            bbox=BoundingBox(0.0, 0.0, page.width, page.height),
        )
        for chunk in chunk_page(page_text):
            chunk_records.append(asdict(chunk))
    return page_records, chunk_records


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    temp.replace(path)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)
