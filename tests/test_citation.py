from decimal import Decimal

import pytest

from fincite.citation.service import (
    DuplicateEvidenceError,
    EvidenceRegistry,
    InvalidClaimError,
    UnknownEvidenceError,
    render_citations,
    validate_claims,
)
from fincite.domain.models import ClaimDraft, Evidence


def _evidence(chunk_id: str = "000333-2025-p012-c001") -> Evidence:
    return Evidence(
        chunk_id=chunk_id,
        document_id="000333-2025-annual",
        company_code="000333",
        year=2025,
        pdf_page=12,
        reported_page="10",
        section="主要会计数据和财务指标",
        text="2025年营业收入为1,234.50亿元。",
    )


def test_citation_label_is_rendered_from_evidence_metadata() -> None:
    registry = EvidenceRegistry()
    registry.register(_evidence())
    drafts = (
        ClaimDraft(
            claim_id="C1",
            text="2025年营业收入为1,234.50亿元。",
            evidence_ids=("E1",),
            numbers=(Decimal("1234.50"),),
        ),
    )
    claims = validate_claims(drafts, registry)
    [citation] = render_citations(claims, registry, base_url="http://localhost:8000")
    assert citation.label == "美的集团2025年年报 PDF第12页"
    assert citation.pdf_page == 12
    assert citation.pdf_url.endswith("#page=12")


def test_unknown_evidence_id_is_rejected() -> None:
    registry = EvidenceRegistry()
    registry.register(_evidence())
    drafts = (ClaimDraft(claim_id="C1", text="事实", evidence_ids=("E99",)),)
    with pytest.raises(UnknownEvidenceError):
        validate_claims(drafts, registry)


def test_factual_claim_without_evidence_is_rejected() -> None:
    registry = EvidenceRegistry()
    registry.register(_evidence())
    drafts = (ClaimDraft(claim_id="C1", text="事实", evidence_ids=()),)
    with pytest.raises(InvalidClaimError):
        validate_claims(drafts, registry)


def test_ungrounded_number_is_rejected() -> None:
    registry = EvidenceRegistry()
    registry.register(_evidence())
    drafts = (
        ClaimDraft(
            claim_id="C1",
            text="2025年营业收入为9,999亿元。",
            evidence_ids=("E1",),
            numbers=(Decimal("9999"),),
        ),
    )
    with pytest.raises(InvalidClaimError):
        validate_claims(drafts, registry)


def test_duplicate_chunk_is_rejected() -> None:
    registry = EvidenceRegistry()
    registry.register(_evidence())
    with pytest.raises(DuplicateEvidenceError):
        registry.register(_evidence())
