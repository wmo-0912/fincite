"""Page-preserving PDF extraction."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    pdf_page: int
    text: str
    text_chars: int
    is_blank: bool
    likely_scanned: bool
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class PdfExtraction:
    path: Path
    sha256: str
    page_count: int
    pages: tuple[ExtractedPage, ...]
    blank_pages: tuple[int, ...]
    likely_scanned_pages: tuple[int, ...]
    total_chars: int


def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(chunk_size):
            digest.update(block)
    return digest.hexdigest()


def extract_pdf(path: Path) -> PdfExtraction:
    """Extract text from every page while retaining physical page numbers."""

    if not path.is_file():
        raise FileNotFoundError(path)
    reader = PdfReader(str(path))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError(f"encrypted PDF requires a password: {path.name}")

    pages: list[ExtractedPage] = []
    blank_pages: list[int] = []
    likely_scanned_pages: list[int] = []
    for index, page in enumerate(reader.pages, start=1):
        text = _normalize_text(page.extract_text() or "")
        text_chars = len(text)
        is_blank = text_chars == 0
        likely_scanned = 0 < text_chars < 20
        if is_blank:
            blank_pages.append(index)
        if likely_scanned:
            likely_scanned_pages.append(index)
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        pages.append(
            ExtractedPage(
                pdf_page=index,
                text=text,
                text_chars=text_chars,
                is_blank=is_blank,
                likely_scanned=likely_scanned,
                width=width,
                height=height,
            )
        )

    return PdfExtraction(
        path=path,
        sha256=sha256_file(path),
        page_count=len(pages),
        pages=tuple(pages),
        blank_pages=tuple(blank_pages),
        likely_scanned_pages=tuple(likely_scanned_pages),
        total_chars=sum(page.text_chars for page in pages),
    )


def _normalize_text(text: str) -> str:
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(lines).strip()
