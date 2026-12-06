"""Deterministic page-bound chunking for annual-report evidence."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from fincite.domain.models import BoundingBox


@dataclass(frozen=True, slots=True)
class PageText:
    """Text extracted from exactly one PDF page."""

    document_id: str
    company_code: str
    year: int
    pdf_page: int
    text: str
    reported_page: str | None = None
    section: str | None = None
    bbox: BoundingBox | None = None


@dataclass(frozen=True, slots=True)
class Chunk:
    """A retrievable chunk that can always be traced to one PDF page."""

    chunk_id: str
    document_id: str
    company_code: str
    year: int
    pdf_page: int
    reported_page: str | None
    section: str | None
    text: str
    char_start: int
    char_end: int
    chunk_type: str
    bbox: BoundingBox | None
    chunk_hash: str


_PAGE_FOOTER = re.compile(r"^\s*(?:[-–—]\s*)?\d{1,4}(?:\s*[-–—])?\s*$")


def _trim_page_artifacts(text: str) -> str:
    """Remove standalone page-number lines only near page boundaries."""

    lines = text.splitlines()
    while lines and _PAGE_FOOTER.fullmatch(lines[0]):
        lines.pop(0)
    while lines and _PAGE_FOOTER.fullmatch(lines[-1]):
        lines.pop()
    return "\n".join(lines).strip()


def _split_windows(text: str, max_chars: int, overlap: int) -> list[tuple[int, int]]:
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap < 0 or overlap >= max_chars:
        raise ValueError("overlap must satisfy 0 <= overlap < max_chars")
    if len(text) <= max_chars:
        return [(0, len(text))]

    windows: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        hard_end = min(start + max_chars, len(text))
        end = hard_end
        if hard_end < len(text):
            for separator in ("\n\n", "\n", "。", "；", "，"):
                candidate = text.rfind(separator, start + max_chars // 2, hard_end)
                if candidate >= 0:
                    end = candidate + len(separator)
                    break
        if end <= start:
            end = hard_end
        fragment = text[start:end].strip()
        if fragment:
            windows.append((start, end))
        if end >= len(text):
            break
        next_start = max(end - overlap, start + 1)
        start = next_start
    return windows


def chunk_page(
    page: PageText,
    *,
    max_chars: int = 500,
    overlap: int = 100,
) -> list[Chunk]:
    """Split one page without ever crossing its PDF page boundary."""

    if page.pdf_page < 1:
        raise ValueError("pdf_page must be at least 1")
    cleaned = _trim_page_artifacts(page.text)
    if not cleaned:
        return []

    chunks: list[Chunk] = []
    for ordinal, (start, end) in enumerate(
        _split_windows(cleaned, max_chars=max_chars, overlap=overlap), start=1
    ):
        text = cleaned[start:end].strip()
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        chunks.append(
            Chunk(
                chunk_id=f"{page.document_id}-p{page.pdf_page:03d}-c{ordinal:03d}",
                document_id=page.document_id,
                company_code=page.company_code,
                year=page.year,
                pdf_page=page.pdf_page,
                reported_page=page.reported_page,
                section=page.section,
                text=text,
                char_start=start,
                char_end=end,
                chunk_type="text",
                bbox=page.bbox,
                chunk_hash=digest,
            )
        )
    return chunks
