"""Evidence-first answer validation.

Generation models receive request-scoped evidence IDs and must never author
page numbers. The final citation label is rendered from chunk metadata.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from fincite.domain.models import Claim, ClaimDraft, Evidence, RegisteredEvidence


class EvidenceError(ValueError):
    """Base evidence validation error."""


class DuplicateEvidenceError(EvidenceError):
    """Raised when a chunk receives two IDs in one request."""


class UnknownEvidenceError(EvidenceError):
    """Raised when a claim cites an evidence ID not present in the request."""


class InvalidClaimError(EvidenceError):
    """Raised when a factual claim has no evidence."""


@dataclass(frozen=True, slots=True)
class Citation:
    evidence_id: str
    chunk_id: str
    label: str
    year: int
    pdf_page: int
    reported_page: str | None
    section: str | None
    pdf_url: str


class EvidenceRegistry:
    """Assign stable request-scoped IDs to retrieved chunks."""

    def __init__(self) -> None:
        self._items: list[RegisteredEvidence] = []
        self._by_chunk_id: dict[str, RegisteredEvidence] = {}

    def register(self, evidence: Evidence) -> RegisteredEvidence:
        if evidence.chunk_id in self._by_chunk_id:
            raise DuplicateEvidenceError(f"duplicate chunk_id: {evidence.chunk_id}")
        item = RegisteredEvidence(
            evidence_id=f"E{len(self._items) + 1}",
            evidence=evidence,
        )
        self._items.append(item)
        self._by_chunk_id[evidence.chunk_id] = item
        return item

    def get(self, evidence_id: str) -> Evidence:
        for item in self._items:
            if item.evidence_id == evidence_id:
                return item.evidence
        raise UnknownEvidenceError(f"unknown evidence ID: {evidence_id}")

    def items(self) -> tuple[RegisteredEvidence, ...]:
        return tuple(self._items)

    def by_id(self) -> dict[str, Evidence]:
        return {item.evidence_id: item.evidence for item in self._items}


_NUMBER_RE = re.compile(r"(?<![\d.])-?\d[\d,]*(?:\.\d+)?%?")


def extract_numbers(text: str) -> tuple[Decimal, ...]:
    """Extract business numbers while keeping percentages distinct by value."""

    numbers: list[Decimal] = []
    for raw in _NUMBER_RE.findall(text):
        is_percent = raw.endswith("%")
        token = raw.rstrip("%").replace(",", "")
        try:
            value = Decimal(token)
        except InvalidOperation:
            continue
        if is_percent:
            value /= Decimal(100)
        numbers.append(value)
    return tuple(numbers)


def _close_enough(left: Decimal, right: Decimal, rel_tol: Decimal) -> bool:
    if left == right:
        return True
    scale = max(abs(left), abs(right), Decimal(1))
    return abs(left - right) <= scale * rel_tol


def validate_claims(
    drafts: tuple[ClaimDraft, ...],
    registry: EvidenceRegistry,
    *,
    refused: bool = False,
    rel_tol: Decimal = Decimal("0.005"),
) -> tuple[Claim, ...]:
    """Validate evidence IDs and numeric grounding for every claim."""

    if refused:
        if drafts:
            raise InvalidClaimError("refused responses cannot contain factual claims")
        return ()
    if not drafts:
        raise InvalidClaimError("a non-refused response must contain at least one claim")

    verified: list[Claim] = []
    for draft in drafts:
        if not draft.evidence_ids:
            raise InvalidClaimError(f"claim {draft.claim_id} has no evidence")
        evidence_texts: list[str] = []
        for evidence_id in draft.evidence_ids:
            evidence_texts.append(registry.get(evidence_id).text)
        grounded_numbers = extract_numbers("\n".join(evidence_texts))
        notes: list[str] = []
        for number in draft.numbers:
            if not any(_close_enough(number, candidate, rel_tol) for candidate in grounded_numbers):
                raise InvalidClaimError(
                    f"claim {draft.claim_id} contains an ungrounded number: {number}"
                )
            notes.append(f"number {number} grounded in cited evidence")
        verified.append(
            Claim(
                claim_id=draft.claim_id,
                text=draft.text,
                evidence_ids=draft.evidence_ids,
                claim_type=draft.claim_type,
                numbers=draft.numbers,
                verified=True,
                verification_notes=tuple(notes),
            )
        )
    return tuple(verified)


def render_citations(
    claims: tuple[Claim, ...],
    registry: EvidenceRegistry,
    *,
    base_url: str,
) -> tuple[Citation, ...]:
    """Render unique citations exclusively from verified evidence."""

    seen: set[str] = set()
    citations: list[Citation] = []
    for claim in claims:
        if not claim.verified:
            continue
        for evidence_id in claim.evidence_ids:
            if evidence_id in seen:
                continue
            evidence = registry.get(evidence_id)
            seen.add(evidence_id)
            path = f"/api/v1/documents/{evidence.document_id}/pdf#page={evidence.pdf_page}"
            citations.append(
                Citation(
                    evidence_id=evidence_id,
                    chunk_id=evidence.chunk_id,
                    label=evidence.source_label,
                    year=evidence.year,
                    pdf_page=evidence.pdf_page,
                    reported_page=evidence.reported_page,
                    section=evidence.section,
                    pdf_url=f"{base_url.rstrip('/')}{path}",
                )
            )
    return tuple(citations)
