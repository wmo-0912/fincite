"""Core evidence and citation domain models."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

ChunkType = Literal["text", "table", "heading", "synthetic"]
ClaimType = Literal["extract", "calculation", "comparison", "disclosure", "limitation"]


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Coordinates in PDF points."""

    x0: float
    y0: float
    x1: float
    y1: float

    def __post_init__(self) -> None:
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("bounding box must have positive width and height")
        if min(self.x0, self.y0) < 0:
            raise ValueError("bounding box coordinates cannot be negative")

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.x0, self.y0, self.x1, self.y1)


@dataclass(frozen=True, slots=True)
class Evidence:
    """One page-bound evidence chunk available to a single answer request."""

    chunk_id: str
    document_id: str
    company_code: str
    year: int
    pdf_page: int
    text: str
    section: str | None = None
    reported_page: str | None = None
    chunk_type: ChunkType = "text"
    bbox: BoundingBox | None = None
    score: float | None = None
    chunk_hash: str | None = None

    def __post_init__(self) -> None:
        if not self.chunk_id:
            raise ValueError("chunk_id is required")
        if self.pdf_page < 1:
            raise ValueError("pdf_page must be at least 1")
        if not self.text.strip():
            raise ValueError("evidence text cannot be empty")
        if self.score is not None and not 0 <= self.score <= 1:
            raise ValueError("evidence score must be between 0 and 1")

    @property
    def source_label(self) -> str:
        return f"美的集团{self.year}年年报 PDF第{self.pdf_page}页"


@dataclass(frozen=True, slots=True)
class RegisteredEvidence:
    """Evidence with a request-scoped identifier such as ``E1``."""

    evidence_id: str
    evidence: Evidence


@dataclass(frozen=True, slots=True)
class ClaimDraft:
    """A factual statement proposed by a generation model."""

    claim_id: str
    text: str
    evidence_ids: tuple[str, ...]
    claim_type: ClaimType = "extract"
    numbers: tuple[Decimal, ...] = ()


@dataclass(frozen=True, slots=True)
class Claim:
    """A verified claim rendered with program-selected citations."""

    claim_id: str
    text: str
    evidence_ids: tuple[str, ...]
    claim_type: ClaimType
    numbers: tuple[Decimal, ...]
    verified: bool
    verification_notes: tuple[str, ...] = ()
