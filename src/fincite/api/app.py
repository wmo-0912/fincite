"""Minimal FinCite API.

Data ingestion and generation are added in later increments; health,
readiness, and deterministic calculations are available from the start.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from fincite import __version__
from fincite.calculation.service import (
    CalculationError,
    cagr,
    delta,
    share,
    yoy,
)
from fincite.citation.service import EvidenceRegistry
from fincite.config import get_settings
from fincite.domain.models import BoundingBox, Evidence
from fincite.retrieval.lexical import LexicalIndex, RetrievalError

settings = get_settings()

app = FastAPI(
    title="FinCite API",
    version=__version__,
    description="Midea annual-report evidence and multi-year metric analysis.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


class ReadyResponse(BaseModel):
    status: Literal["ready", "degraded", "not_ready"]
    company_code: str
    expected_years: list[int]
    indexed_years: list[int]
    missing_years: list[int]
    reasons: list[str]


class CalculationRequest(BaseModel):
    operation: Literal["delta", "yoy", "share", "cagr"]
    current: Decimal | None = None
    previous: Decimal | None = None
    component: Decimal | None = None
    total: Decimal | None = None
    start: Decimal | None = None
    end: Decimal | None = None
    periods: int | None = Field(default=None, ge=1)


class CalculationResponse(BaseModel):
    name: str
    expression: str
    result: str
    display: str


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    years: list[int] | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class SearchEvidence(BaseModel):
    evidence_id: str
    chunk_id: str
    document_id: str
    year: int
    pdf_page: int
    reported_page: str | None
    section: str | None
    snippet: str
    score: float
    source_label: str
    bbox: list[float] | None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchEvidence]


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=__version__)


def _read_index_manifest(data_dir: Path) -> dict:
    manifest_path = data_dir / "index" / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


@app.get("/api/v1/ready", response_model=ReadyResponse)
def ready(request: Request) -> ReadyResponse:
    current = getattr(request.app.state, "settings", settings)
    manifest = _read_index_manifest(current.data_dir)
    indexed_years = sorted(int(year) for year in manifest.get("years", []))
    missing_years = [year for year in current.report_years if year not in indexed_years]
    reasons: list[str] = []
    if not manifest:
        reasons.append("index manifest is missing")
    if missing_years:
        reasons.append(f"missing report years: {missing_years}")
    if manifest.get("malformed_chunks", 0):
        reasons.append("index contains malformed chunks")
    if manifest and int(manifest.get("chunks", 0)) == 0:
        reasons.append("index contains no chunks")
    if manifest and not manifest.get("dense", False):
        reasons.append("dense retrieval is not built; lexical search only")

    status: Literal["ready", "degraded", "not_ready"]
    if not manifest:
        status = "not_ready"
    elif reasons:
        status = "degraded"
    else:
        status = "ready"

    return ReadyResponse(
        status=status,
        company_code=current.company_code,
        expected_years=list(current.report_years),
        indexed_years=indexed_years,
        missing_years=missing_years,
        reasons=reasons,
    )


def _get_lexical_index(request: Request) -> LexicalIndex:
    cached = getattr(request.app.state, "lexical_index", None)
    if cached is not None:
        return cached
    current = getattr(request.app.state, "settings", settings)
    try:
        index = LexicalIndex.from_dir(current.data_dir / "chunks")
    except RetrievalError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    request.app.state.lexical_index = index
    return index


@app.post("/api/v1/search", response_model=SearchResponse)
def search(req: SearchRequest, request: Request) -> SearchResponse:
    current = getattr(request.app.state, "settings", settings)
    allowed_years = set(current.report_years)
    if req.years and not set(req.years).issubset(allowed_years):
        raise HTTPException(
            status_code=422,
            detail=f"years must be within {sorted(allowed_years)}",
        )
    index = _get_lexical_index(request)
    try:
        hits = index.search(
            req.query,
            top_k=req.top_k,
            years=set(req.years) if req.years else None,
        )
    except RetrievalError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    registry = EvidenceRegistry()
    results: list[SearchEvidence] = []
    for hit in hits:
        chunk = hit.chunk
        bbox = chunk.get("bbox")
        evidence = Evidence(
            chunk_id=str(chunk["chunk_id"]),
            document_id=str(chunk["document_id"]),
            company_code=str(chunk["company_code"]),
            year=int(chunk["year"]),
            pdf_page=int(chunk["pdf_page"]),
            reported_page=chunk.get("reported_page"),
            section=chunk.get("section"),
            chunk_type=str(chunk.get("chunk_type", "text")),
            text=str(chunk["text"]),
            bbox=BoundingBox(*bbox) if bbox else None,
            score=min(max(hit.score, 0.0), 1.0),
            chunk_hash=chunk.get("chunk_hash"),
        )
        registered = registry.register(evidence)
        results.append(
            SearchEvidence(
                evidence_id=registered.evidence_id,
                chunk_id=evidence.chunk_id,
                document_id=evidence.document_id,
                year=evidence.year,
                pdf_page=evidence.pdf_page,
                reported_page=evidence.reported_page,
                section=evidence.section,
                snippet=evidence.text,
                score=hit.score,
                source_label=evidence.source_label,
                bbox=list(evidence.bbox.as_tuple()) if evidence.bbox else None,
            )
        )
    return SearchResponse(query=req.query, results=results)


@app.post("/api/v1/metrics/calculate", response_model=CalculationResponse)
def calculate(req: CalculationRequest) -> CalculationResponse:
    try:
        if req.operation == "delta":
            result = delta(_required(req.current, "current"), _required(req.previous, "previous"))
        elif req.operation == "yoy":
            result = yoy(_required(req.current, "current"), _required(req.previous, "previous"))
        elif req.operation == "share":
            result = share(_required(req.component, "component"), _required(req.total, "total"))
        else:
            result = cagr(
                _required(req.start, "start"),
                _required(req.end, "end"),
                req.periods if req.periods is not None else _missing("periods"),
            )
    except CalculationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return CalculationResponse(
        name=result.name,
        expression=result.expression,
        result=str(result.result),
        display=result.display,
    )


def _required(value: Decimal | None, name: str) -> Decimal:
    if value is None:
        return _missing(name)
    return value


def _missing(name: str) -> Decimal:
    raise CalculationError(f"{name} is required for this operation")
