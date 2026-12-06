"""Minimal FinCite API.

Data ingestion and generation are added in later increments; health,
readiness, and deterministic calculations are available from the start.
"""

from __future__ import annotations

from decimal import Decimal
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
from fincite.retrieval.dense import DenseIndex, SentenceTransformerEmbedder
from fincite.retrieval.hybrid import HybridIndex
from fincite.retrieval.lexical import LexicalIndex, RetrievalError
from fincite.storage.mysql import DatabaseError, MySQLDatabase, ReportRepository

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
    retrieval_mode: str
    results: list[SearchEvidence]


class MetricQueryRequest(BaseModel):
    metric: str = Field(min_length=1, max_length=64)
    years: list[int] | None = None


class MetricPoint(BaseModel):
    year: int
    value: str
    unit: str
    display: str
    evidence_id: str
    chunk_id: str
    pdf_page: int
    source_label: str


class MetricCalculation(BaseModel):
    name: str
    expression: str
    result: str
    display: str
    evidence_ids: list[str]


class MetricQueryResponse(BaseModel):
    metric: str
    points: list[MetricPoint]
    calculations: list[MetricCalculation]


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=__version__)


def _get_repository(request: Request) -> ReportRepository:
    cached = getattr(request.app.state, "repository", None)
    if cached is None:
        current = getattr(request.app.state, "settings", settings)
        cached = ReportRepository(MySQLDatabase(current))
        request.app.state.repository = cached
    return cached


def _get_index_manifest(request: Request) -> dict:
    cached = getattr(request.app.state, "index_manifest", None)
    if cached is not None:
        return cached
    try:
        manifest = _get_repository(request).latest_index_manifest()
    except DatabaseError:
        return {}
    request.app.state.index_manifest = manifest
    return manifest


@app.get("/api/v1/ready", response_model=ReadyResponse)
def ready(request: Request) -> ReadyResponse:
    current = getattr(request.app.state, "settings", settings)
    manifest = _get_index_manifest(request)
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
    try:
        chunks = getattr(request.app.state, "chunks", None)
        if chunks is None:
            chunks = _get_repository(request).load_chunks()
        index = LexicalIndex(chunks)
    except (DatabaseError, RetrievalError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    request.app.state.lexical_index = index
    return index


def _get_search_index(
    request: Request,
) -> LexicalIndex | HybridIndex:
    cached = getattr(request.app.state, "hybrid_index", None)
    if cached is not None:
        return cached
    lexical = _get_lexical_index(request)
    current = getattr(request.app.state, "settings", settings)
    model_path = current.model_dir / current.embedding_model.rsplit("/", 1)[-1]
    if not model_path.is_dir():
        return lexical
    try:
        loaded = _get_repository(request).load_embeddings(
            model_name=current.embedding_model
        )
        if loaded is None:
            return lexical
        chunk_ids, matrix = loaded
        positions = {chunk_id: index for index, chunk_id in enumerate(chunk_ids)}
        if len(positions) != len(lexical.chunks):
            return lexical
        ordered = matrix[
            [positions[str(chunk["chunk_id"])] for chunk in lexical.chunks]
        ]
        embedder = SentenceTransformerEmbedder(
            model_path,
            cache_dir=current.model_dir.parent / "huggingface",
            batch_size=current.embedding_batch_size,
        )
        hybrid = HybridIndex(
            lexical,
            DenseIndex(lexical.chunks, ordered, embedder),
            alpha=current.hybrid_alpha,
        )
    except (DatabaseError, KeyError, OSError, RetrievalError, ValueError):
        return lexical
    request.app.state.hybrid_index = hybrid
    return hybrid


@app.post("/api/v1/search", response_model=SearchResponse)
def search(req: SearchRequest, request: Request) -> SearchResponse:
    current = getattr(request.app.state, "settings", settings)
    allowed_years = set(current.report_years)
    if req.years and not set(req.years).issubset(allowed_years):
        raise HTTPException(
            status_code=422,
            detail=f"years must be within {sorted(allowed_years)}",
        )
    index = _get_search_index(request)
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
    mode = "hybrid" if isinstance(index, HybridIndex) else "bm25"
    return SearchResponse(query=req.query, retrieval_mode=mode, results=results)


@app.post("/api/v1/metrics/query", response_model=MetricQueryResponse)
def query_metrics(req: MetricQueryRequest, request: Request) -> MetricQueryResponse:
    current = getattr(request.app.state, "settings", settings)
    allowed_years = set(current.report_years)
    selected_years = set(req.years or allowed_years)
    if not selected_years.issubset(allowed_years):
        raise HTTPException(
            status_code=422,
            detail=f"years must be within {sorted(allowed_years)}",
        )
    injected = getattr(request.app.state, "metric_rows", None)
    try:
        rows = (
            [
                row
                for row in injected
                if row["metric_key"] == req.metric
                and int(row["report_year"]) in selected_years
            ]
            if injected is not None
            else _get_repository(request).load_metrics(
                metric_key=req.metric,
                years=selected_years,
            )
        )
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not rows:
        raise HTTPException(status_code=404, detail="metric series not found")

    registry = EvidenceRegistry()
    points: list[MetricPoint] = []
    by_year: dict[int, tuple[MetricPoint, Decimal]] = {}
    for row in rows:
        evidence = Evidence(
            chunk_id=str(row["chunk_id"]),
            document_id=str(row["document_id"]),
            company_code=current.company_code,
            year=int(row["report_year"]),
            pdf_page=int(row["pdf_page"]),
            reported_page=row.get("reported_page"),
            section=row.get("section"),
            text=str(row["chunk_text"]),
            bbox=BoundingBox(*row["bbox"]) if row.get("bbox") else None,
        )
        registered = registry.register(evidence)
        point = MetricPoint(
            year=evidence.year,
            value=str(row["value_decimal"]),
            unit=str(row["unit"]),
            display=str(row["display_value"]),
            evidence_id=registered.evidence_id,
            chunk_id=evidence.chunk_id,
            pdf_page=evidence.pdf_page,
            source_label=evidence.source_label,
        )
        points.append(point)
        by_year[evidence.year] = (point, Decimal(str(row["value_decimal"])))

    calculations: list[MetricCalculation] = []
    ordered = sorted(by_year)
    for previous_year, current_year in zip(ordered, ordered[1:], strict=False):
        previous_point, previous_value = by_year[previous_year]
        current_point, current_value = by_year[current_year]
        if previous_point.unit != "CNY" or current_point.unit != "CNY":
            continue
        try:
            result = yoy(current_value, previous_value)
        except CalculationError:
            continue
        calculations.append(
            MetricCalculation(
                name=result.name,
                expression=result.expression,
                result=str(result.result),
                display=result.display,
                evidence_ids=[previous_point.evidence_id, current_point.evidence_id],
            )
        )
    return MetricQueryResponse(
        metric=req.metric,
        points=points,
        calculations=calculations,
    )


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
