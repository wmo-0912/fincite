"""Minimal FinCite API.

Data ingestion and generation are added in later increments; health,
readiness, and deterministic calculations are available from the start.
"""

from __future__ import annotations

import json
import mimetypes
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from fincite import __version__
from fincite.calculation.service import (
    CalculationError,
    cagr,
    delta,
    share,
    yoy,
)
from fincite.citation.service import (
    EvidenceError,
    EvidenceRegistry,
    extract_numbers,
    render_citations,
    validate_claims,
)
from fincite.config import get_settings
from fincite.domain.models import (
    BoundingBox,
    ClaimDraft,
    Evidence,
    RegisteredEvidence,
)
from fincite.forecasting.revenue import (
    ForecastError,
    RevenuePoint,
    forecast_revenue,
)
from fincite.generation.client import (
    ModelCallError,
    ModelCredential,
    ModelNotConfigured,
    QwenGateway,
)
from fincite.generation.platforms import (
    EndpointValidationError,
    validate_model_base_url,
)
from fincite.generation.prompts import SYSTEM_PROMPT, build_evidence_prompt
from fincite.query.parser import METRIC_LABELS, parse_query
from fincite.retrieval.dense import DenseIndex, SentenceTransformerEmbedder
from fincite.retrieval.hybrid import HybridIndex
from fincite.retrieval.lexical import LexicalIndex, RetrievalError
from fincite.retrieval.page_context import expand_adjacent_pages
from fincite.security.secrets import SecretCipher
from fincite.storage.conversations import ConversationNotFound, ConversationStore
from fincite.storage.model_settings import ModelSettingRecord, ModelSettingsStore
from fincite.storage.mysql import DatabaseError, MySQLDatabase, ReportRepository

settings = get_settings()
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/wasm", ".wasm")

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
    expand_adjacent: bool = True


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
    document_id: str
    chunk_id: str
    pdf_page: int
    reported_page: str | None
    section: str | None
    source_label: str
    snippet: str
    label: str | None = None


class MetricCalculation(BaseModel):
    name: str
    expression: str
    result: str
    display: str
    evidence_ids: list[str]


class MetricQueryResponse(BaseModel):
    metric: str
    requested_years: list[int]
    missing_years: list[int]
    points: list[MetricPoint]
    calculations: list[MetricCalculation]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    years: list[int] | None = None
    top_k: int = Field(default=5, ge=1, le=10)
    conversation_id: str | None = None
    model: str | None = Field(default=None, max_length=128)


class AskClaim(BaseModel):
    claim_id: str
    text: str
    claim_type: str
    evidence_ids: list[str]
    verified: bool


class AskSource(BaseModel):
    evidence_id: str
    document_id: str
    chunk_id: str
    year: int
    pdf_page: int
    reported_page: str | None
    section: str | None
    source_label: str
    snippet: str
    pdf_url: str


class AskResponse(BaseModel):
    request_id: str
    status: Literal["answered", "partial", "refused", "forecast"]
    value_kind: Literal["fact", "forecast", "none"] = "fact"
    answer: str
    refused: bool
    route: str
    retrieval_mode: str
    model: str
    claims: list[AskClaim]
    sources: list[AskSource]
    metric_series: MetricQueryResponse | None = None
    forecast: RevenueForecastResponse | None = None
    conversation_id: str | None = None
    latency_ms: int


class ConversationCreate(BaseModel):
    title: str = Field(default="新对话", max_length=200)


class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class ConversationMessage(BaseModel):
    id: str
    role: str
    content: str
    status: str
    request_id: str | None
    metadata: dict
    created_at: str


class ConversationDetail(ConversationSummary):
    messages: list[ConversationMessage]


class ForecastHistoryPoint(BaseModel):
    year: int
    value: str
    display: str
    evidence_id: str
    source_label: str


class ForecastMethod(BaseModel):
    method: str
    description: str
    value: str
    display: str


class RevenueForecastResponse(BaseModel):
    target_year: int
    metric: Literal["revenue"]
    model_version: str = "revenue-trend-v1"
    historical: list[ForecastHistoryPoint]
    conservative: ForecastMethod
    base: ForecastMethod
    optimistic: ForecastMethod
    methods: list[ForecastMethod]
    assumptions: list[str]
    disclaimer: str


class ModelSettingsUpdate(BaseModel):
    provider_name: str = Field(default="OpenAI Compatible", min_length=1, max_length=64)
    base_url: str = Field(min_length=8, max_length=512)
    api_key: str = Field(min_length=8, max_length=512)
    primary_model: str = Field(min_length=1, max_length=128)
    fallback_model: str = Field(min_length=1, max_length=128)


class ModelProbeRequest(BaseModel):
    base_url: str = Field(default="", max_length=512)
    api_key: str = Field(default="", max_length=512)
    primary_model: str = Field(default="", max_length=128)
    fallback_model: str = Field(default="", max_length=128)


class ModelSettingsResponse(BaseModel):
    configured: bool
    source: Literal["user", "environment", "none"]
    provider_name: str
    base_url: str
    primary_model: str
    fallback_model: str
    masked_api_key: str | None


class ModelTestResponse(BaseModel):
    ok: bool
    models: list[str]
    primary_available: bool
    fallback_available: bool
    message: str


AskResponse.model_rebuild()


class DocumentInfo(BaseModel):
    document_id: str
    report_year: int
    title: str
    page_count: int
    quality_status: str
    pdf_url: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=__version__)


@app.get("/api/v1/conversations", response_model=list[ConversationSummary])
def list_conversations(request: Request) -> list[ConversationSummary]:
    session_id = _session_id(request)
    try:
        rows = _get_conversation_store(request).list(session_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return [
        ConversationSummary(
            id=str(row["id"]),
            title=str(row["title"]),
            created_at=_iso_time(row["created_at"]),
            updated_at=_iso_time(row["updated_at"]),
        )
        for row in rows
    ]


@app.post("/api/v1/conversations", response_model=ConversationDetail, status_code=201)
def create_conversation(
    payload: ConversationCreate,
    request: Request,
    response: Response,
) -> ConversationDetail:
    session_id = _session_id(request, response)
    try:
        row = _get_conversation_store(request).create(session_id, payload.title)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _conversation_detail(row)


@app.get(
    "/api/v1/conversations/{conversation_id}",
    response_model=ConversationDetail,
)
def get_conversation(conversation_id: str, request: Request) -> ConversationDetail:
    session_id = _session_id(request)
    try:
        row = _get_conversation_store(request).get(
            conversation_id,
            session_id=session_id,
        )
    except ConversationNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _conversation_detail(row)


@app.delete("/api/v1/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, request: Request) -> dict[str, bool]:
    session_id = _session_id(request)
    try:
        _get_conversation_store(request).delete(
            conversation_id,
            session_id=session_id,
        )
    except ConversationNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"deleted": True}


def _iso_time(value) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _conversation_detail(row: dict) -> ConversationDetail:
    return ConversationDetail(
        id=str(row["id"]),
        title=str(row["title"]),
        created_at=_iso_time(row["created_at"]),
        updated_at=_iso_time(row["updated_at"]),
        messages=[
            ConversationMessage(
                id=str(message["id"]),
                role=str(message["role"]),
                content=str(message["content"]),
                status=str(message["status"]),
                request_id=message.get("request_id"),
                metadata=message.get("metadata") or {},
                created_at=_iso_time(message["created_at"]),
            )
            for message in row.get("messages", [])
        ],
    )


@app.get("/api/v1/model-settings", response_model=ModelSettingsResponse)
def get_model_settings(request: Request, response: Response) -> ModelSettingsResponse:
    session_id = _session_id(request, response)
    current = getattr(request.app.state, "settings", settings)
    try:
        record = _get_model_settings_store(request).get(session_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if record:
        return ModelSettingsResponse(
            configured=True,
            source="user",
            provider_name=record.provider,
            base_url=record.base_url,
            primary_model=record.primary_model,
            fallback_model=record.fallback_model,
            masked_api_key=f"已加密（指纹 {record.key_fingerprint[:6]}）",
        )
    if current.qwen_api_key:
        return ModelSettingsResponse(
            configured=True,
            source="environment",
            provider_name="Qwen Compatible",
            base_url=current.qwen_base_url,
            primary_model=current.qwen_primary_model,
            fallback_model=current.qwen_fallback_model,
            masked_api_key="服务端环境变量已配置",
        )
    return ModelSettingsResponse(
        configured=False,
        source="none",
        provider_name="Qwen Compatible",
        base_url=current.qwen_base_url,
        primary_model=current.qwen_primary_model,
        fallback_model=current.qwen_fallback_model,
        masked_api_key=None,
    )


@app.put("/api/v1/model-settings", response_model=ModelSettingsResponse)
def update_model_settings(
    payload: ModelSettingsUpdate,
    request: Request,
    response: Response,
) -> ModelSettingsResponse:
    session_id = _session_id(request, response)
    current = getattr(request.app.state, "settings", settings)
    try:
        base_url = validate_model_base_url(
            payload.base_url,
            allow_private=current.allow_private_model_endpoints,
        )
    except EndpointValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    encrypted = _get_secret_cipher(request).encrypt(
        payload.api_key,
        associated_data=session_id.encode("utf-8"),
    )
    record = ModelSettingRecord(
        owner_key=session_id,
        provider=payload.provider_name,
        base_url=base_url,
        primary_model=payload.primary_model,
        fallback_model=payload.fallback_model,
        encrypted_api_key=encrypted.ciphertext,
        key_nonce=encrypted.nonce,
        key_fingerprint=encrypted.fingerprint,
    )
    try:
        _get_model_settings_store(request).upsert(record)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    request.app.state.model_gateway = None
    return ModelSettingsResponse(
        configured=True,
        source="user",
        provider_name=record.provider,
        base_url=record.base_url,
        primary_model=record.primary_model,
        fallback_model=record.fallback_model,
        masked_api_key=f"已加密（指纹 {record.key_fingerprint[:6]}）",
    )


@app.delete("/api/v1/model-settings")
def delete_model_settings(request: Request) -> dict[str, bool]:
    session_id = _session_id(request)
    try:
        _get_model_settings_store(request).delete(session_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    request.app.state.model_gateway = None
    return {"deleted": True}


@app.get(
    "/api/v1/model-settings/models",
    response_model=list[str],
    deprecated=True,
)
def get_available_models(request: Request) -> list[str]:
    return _list_provider_models(_stored_model_credential_or_422(request))


@app.post("/api/v1/model-settings/models", response_model=list[str])
def list_available_models(
    payload: ModelProbeRequest,
    request: Request,
) -> list[str]:
    credential = _probe_model_credential(request, payload)
    return _list_provider_models(credential)


def _list_provider_models(credential: ModelCredential) -> list[str]:
    try:
        return QwenGateway(credential).list_models()
    except Exception as exc:  # provider SDK errors vary by version
        raise HTTPException(
            status_code=502,
            detail=f"无法读取模型列表：{type(exc).__name__}",
        ) from exc


@app.post("/api/v1/model-settings/test", response_model=ModelTestResponse)
def test_model_settings(
    payload: ModelProbeRequest,
    request: Request,
) -> ModelTestResponse:
    credential = _probe_model_credential(request, payload)
    try:
        models = QwenGateway(credential).list_models()
    except Exception as exc:  # provider SDK errors vary by version
        return ModelTestResponse(
            ok=False,
            models=[],
            primary_available=False,
            fallback_available=False,
            message=f"连接失败：{type(exc).__name__}",
        )
    return ModelTestResponse(
        ok=True,
        models=models,
        primary_available=credential.primary_model in models,
        fallback_available=credential.fallback_model in models,
        message="连接成功",
    )


def _get_repository(request: Request) -> ReportRepository:
    cached = getattr(request.app.state, "repository", None)
    if cached is None:
        current = getattr(request.app.state, "settings", settings)
        cached = ReportRepository(MySQLDatabase(current))
        request.app.state.repository = cached
    return cached


def _get_conversation_store(request: Request) -> ConversationStore:
    cached = getattr(request.app.state, "conversation_store", None)
    if cached is None:
        current = getattr(request.app.state, "settings", settings)
        cached = ConversationStore(MySQLDatabase(current))
        request.app.state.conversation_store = cached
    return cached


def _get_model_settings_store(request: Request) -> ModelSettingsStore:
    cached = getattr(request.app.state, "model_settings_store", None)
    if cached is None:
        current = getattr(request.app.state, "settings", settings)
        cached = ModelSettingsStore(MySQLDatabase(current))
        request.app.state.model_settings_store = cached
    return cached


def _get_secret_cipher(request: Request) -> SecretCipher:
    cached = getattr(request.app.state, "secret_cipher", None)
    if cached is None:
        current = getattr(request.app.state, "settings", settings)
        cached = SecretCipher(current.model_settings_encryption_key)
        request.app.state.secret_cipher = cached
    return cached


def _session_id(request: Request, response: Response | None = None) -> str:
    session_id = request.cookies.get("fincite_session")
    if session_id:
        return session_id
    session_id = uuid.uuid4().hex
    if response is not None:
        response.set_cookie(
            "fincite_session",
            session_id,
            max_age=30 * 24 * 60 * 60,
            httponly=True,
            samesite="lax",
        )
    return session_id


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
    if not current.qwen_api_key:
        reasons.append(
            "QWEN_API_KEY is not configured; open-ended answer generation unavailable"
        )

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


def _get_model_gateway(
    request: Request,
    *,
    preferred_model: str | None = None,
) -> QwenGateway:
    override = getattr(request.app.state, "model_gateway", None)
    if override is not None and not isinstance(override, QwenGateway):
        return override
    return QwenGateway(
        _resolve_model_credential(request, preferred_model=preferred_model)
    )


def _resolve_model_credential(
    request: Request,
    *,
    preferred_model: str | None = None,
) -> ModelCredential:
    session_id = _session_id(request)
    current = getattr(request.app.state, "settings", settings)
    try:
        record = _get_model_settings_store(request).get(session_id)
    except DatabaseError as exc:
        raise ModelNotConfigured(f"cannot read model settings: {exc}") from exc
    if record:
        api_key = _get_secret_cipher(request).decrypt(
            record.encrypted_api_key,
            record.key_nonce,
            associated_data=session_id.encode("utf-8"),
        )
        credential = ModelCredential(
            base_url=record.base_url,
            api_key=api_key,
            primary_model=record.primary_model,
            fallback_model=record.fallback_model,
            timeout_seconds=current.qwen_timeout_seconds,
            max_output_tokens=current.qwen_max_output_tokens,
        )
        return _with_preferred_model(credential, preferred_model)
    if current.qwen_api_key:
        return _with_preferred_model(
            ModelCredential.from_settings(current),
            preferred_model,
        )
    raise ModelNotConfigured("请先在模型设置中配置 API Key")


def _with_preferred_model(
    credential: ModelCredential,
    preferred_model: str | None,
) -> ModelCredential:
    preferred = (preferred_model or "").strip()
    if not preferred:
        return credential
    fallback = (
        credential.primary_model
        if credential.fallback_model == preferred
        else credential.fallback_model
    )
    return replace(
        credential,
        primary_model=preferred,
        fallback_model=fallback,
    )


def _stored_model_credential_or_422(request: Request) -> ModelCredential:
    try:
        return _resolve_model_credential(request)
    except ModelNotConfigured as exc:
        raise HTTPException(
            status_code=422,
            detail="请先输入 API Key，或先加密保存模型配置",
        ) from exc


def _probe_model_credential(
    request: Request,
    payload: ModelProbeRequest,
) -> ModelCredential:
    current = getattr(request.app.state, "settings", settings)
    api_key = payload.api_key.strip()
    base_url = payload.base_url.strip()
    primary_model = payload.primary_model.strip() or current.qwen_primary_model
    fallback_model = payload.fallback_model.strip() or current.qwen_fallback_model

    if api_key:
        if not base_url:
            raise HTTPException(
                status_code=422,
                detail="请输入模型平台 Base URL",
            )
        try:
            validated_base_url = validate_model_base_url(
                base_url,
                allow_private=current.allow_private_model_endpoints,
            )
        except EndpointValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return ModelCredential(
            base_url=validated_base_url,
            api_key=api_key,
            primary_model=primary_model,
            fallback_model=fallback_model,
            timeout_seconds=current.qwen_timeout_seconds,
            max_output_tokens=current.qwen_max_output_tokens,
        )

    stored = _stored_model_credential_or_422(request)
    if base_url and base_url.rstrip("/") != stored.base_url.rstrip("/"):
        raise HTTPException(
            status_code=422,
            detail="修改 Base URL 后请重新输入 API Key，避免把已保存的 Key 发送到其他地址",
        )
    return ModelCredential(
        base_url=stored.base_url,
        api_key=stored.api_key,
        primary_model=primary_model,
        fallback_model=fallback_model,
        timeout_seconds=stored.timeout_seconds,
        max_output_tokens=stored.max_output_tokens,
    )


def _load_metric_rows(
    request: Request,
    *,
    metric_key: str,
    years: set[int],
) -> list[dict]:
    injected = getattr(request.app.state, "metric_rows", None)
    try:
        return (
            [
                row
                for row in injected
                if row["metric_key"] == metric_key
                and int(row["report_year"]) in years
            ]
            if injected is not None
            else _get_repository(request).load_metrics(
                metric_key=metric_key,
                years=years,
            )
        )
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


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

    chunks = index.lexical.chunks if isinstance(index, HybridIndex) else index.chunks
    if req.expand_adjacent:
        hits = expand_adjacent_pages(hits, chunks)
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


@app.get("/api/v1/documents", response_model=list[DocumentInfo])
def documents(request: Request) -> list[DocumentInfo]:
    try:
        rows = _get_repository(request).list_reports()
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return [
        DocumentInfo(
            document_id=str(row["document_id"]),
            report_year=int(row["report_year"]),
            title=str(row["title"]),
            page_count=int(row["page_count"]),
            quality_status=str(row["quality_status"]),
            pdf_url=f"/api/v1/documents/{row['document_id']}/pdf",
        )
        for row in rows
    ]


@app.get("/api/v1/documents/{document_id}/pdf")
def document_pdf(document_id: str, request: Request) -> FileResponse:
    current = getattr(request.app.state, "settings", settings)
    try:
        row = _get_repository(request).get_report(document_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="document not found")
    raw_dir = (current.data_dir / "raw_pdfs" / "midea").resolve()
    path = (raw_dir / str(row["file_name"])).resolve()
    if path.parent != raw_dir or not path.is_file():
        raise HTTPException(status_code=404, detail="PDF file not found")
    return FileResponse(
        path=path,
        media_type="application/pdf",
    )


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
    rows = _load_metric_rows(
        request,
        metric_key=req.metric,
        years=selected_years,
    )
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
            document_id=evidence.document_id,
            chunk_id=evidence.chunk_id,
            pdf_page=evidence.pdf_page,
            reported_page=evidence.reported_page,
            section=evidence.section,
            source_label=evidence.source_label,
            snippet=_metric_snippet(
                evidence.text,
                raw_value=str(row.get("raw_value") or ""),
                row_label=str(row.get("row_label") or ""),
            ),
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
        requested_years=sorted(selected_years),
        missing_years=sorted(
            selected_years - {int(point.year) for point in points}
        ),
        points=points,
        calculations=calculations,
    )


def _route_ask(req: AskRequest, request: Request) -> AskResponse:
    started = time.perf_counter()
    request_id = uuid.uuid4().hex[:12]
    current = getattr(request.app.state, "settings", settings)
    allowed_years = set(current.report_years)
    if req.years and not set(req.years).issubset(allowed_years):
        raise HTTPException(
            status_code=422,
            detail=f"years must be within {sorted(allowed_years)}",
        )
    plan = parse_query(
        req.question,
        explicit_years=req.years,
        allowed_years=current.report_years,
    )
    if plan.out_of_scope_company:
        return _refusal_response(
            request_id=request_id,
            started=started,
            message=(
                f"当前资料库仅包含美的集团2022—2025年年报，"
                f"无法回答{plan.out_of_scope_company}的问题。"
            ),
            route="scope_guard",
            model="deterministic",
            retrieval_mode="none",
        )
    if plan.forecast_year:
        return _revenue_forecast_response(
            request_id=request_id,
            started=started,
            target_year=plan.forecast_year,
            request=request,
        )
    if plan.unsupported_years:
        return _refusal_response(
            request_id=request_id,
            started=started,
            message=(
                f"当前资料库仅覆盖2022—2025年年报，"
                f"未收录{list(plan.unsupported_years)}年数据。"
            ),
            route="scope_guard",
            model="deterministic",
            retrieval_mode="none",
        )

    if plan.calculation == "decomposition":
        return _decomposition_ask_response(
            request_id=request_id,
            started=started,
            years=plan.years,
            request=request,
        )

    if plan.metric_key:
        try:
            if plan.calculation == "contribution":
                return _contribution_ask_response(
                    request_id=request_id,
                    started=started,
                    component_metric=plan.metric_key,
                    years=plan.years,
                    request=request,
                )
            if plan.calculation == "share":
                return _share_ask_response(
                    request_id=request_id,
                    started=started,
                    component_metric=plan.metric_key,
                    years=plan.years,
                    request=request,
                )
            metric_response = query_metrics(
                MetricQueryRequest(metric=plan.metric_key, years=list(plan.years)),
                request,
            )
            return _metric_ask_response(
                request_id=request_id,
                started=started,
                metric=plan.metric_key,
                result=metric_response,
            )
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return _refusal_response(
                request_id=request_id,
                started=started,
                message=(
                    "当前收录的2022—2025年年报中，"
                    "没有找到该指标所需年份的同口径披露。"
                ),
                route="fact_scope",
                model="deterministic",
                retrieval_mode="mysql",
                value_kind="none",
            )

    return _general_ask_response(
        req=req,
        request=request,
        request_id=request_id,
        started=started,
        years=plan.years,
    )


@app.post("/api/v1/ask", response_model=AskResponse)
def ask(req: AskRequest, request: Request) -> AskResponse:
    route_req = req
    history: list[dict] = []
    if req.conversation_id:
        session_id = _session_id(request)
        try:
            history = _get_conversation_store(request).recent_messages(
                req.conversation_id,
                session_id=session_id,
            )
        except ConversationNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except DatabaseError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        contextual_question = _contextual_question(req.question, history)
        if contextual_question != req.question:
            route_req = req.model_copy(update={"question": contextual_question})

    result = _route_ask(route_req, request)
    if req.conversation_id:
        result = result.model_copy(update={"conversation_id": req.conversation_id})
        try:
            _get_conversation_store(request).append_exchange(
                req.conversation_id,
                session_id=_session_id(request),
                question=req.question,
                result=result.model_dump(mode="json"),
            )
        except DatabaseError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    return result


def _contextual_question(question: str, history: list[dict]) -> str:
    user_messages = [
        str(message["content"])
        for message in reversed(history)
        if message.get("role") == "user"
    ]
    if not user_messages:
        return question
    previous_user = user_messages[0]
    looks_like_followup = (
        len(question) <= 40
        or bool(re.search(r"那|呢|其|这个|该|上述|刚才", question))
    )
    has_year = bool(re.search(r"20\d{2}", question))
    if looks_like_followup and not has_year:
        anchor = next(
            (
                message
                for message in user_messages
                if re.search(r"20\d{2}", message)
            ),
            previous_user,
        )
        if anchor != previous_user:
            return (
                f"上下文：{anchor}\n"
                f"上一问：{previous_user}\n"
                f"当前追问：{question}"
            )
        return f"上一问：{previous_user}\n当前追问：{question}"
    return question


def _share_ask_response(
    *,
    request_id: str,
    started: float,
    component_metric: str,
    years: tuple[int, ...],
    request: Request,
) -> AskResponse:
    current = getattr(request.app.state, "settings", settings)
    selected = set(years)
    component_rows = _load_metric_rows(
        request,
        metric_key=component_metric,
        years=selected,
    )
    revenue_rows = _load_metric_rows(
        request,
        metric_key="revenue",
        years=selected,
    )
    if not component_rows:
        raise HTTPException(status_code=404, detail="component metric not found")
    component_by_year = {
        int(row["report_year"]): row for row in component_rows
    }
    revenue_by_year = {int(row["report_year"]): row for row in revenue_rows}
    available_years = sorted(set(component_by_year) & set(revenue_by_year))
    if not available_years:
        raise HTTPException(status_code=404, detail="share inputs not found")

    registry = EvidenceRegistry()
    points: list[MetricPoint] = []
    calculations: list[MetricCalculation] = []
    claims: list[AskClaim] = []
    sources_by_id: dict[str, AskSource] = {}
    statements: list[str] = []
    component_label = METRIC_LABELS.get(component_metric, component_metric)

    for year in available_years:
        component = component_by_year[year]
        revenue = revenue_by_year[year]
        component_evidence = _metric_evidence(current, component)
        revenue_evidence = _metric_evidence(current, revenue)
        component_registered = registry.register(component_evidence)
        revenue_registered = registry.register(revenue_evidence)
        try:
            result = share(
                Decimal(str(component["value_decimal"])),
                Decimal(str(revenue["value_decimal"])),
            )
        except CalculationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        snippet = _metric_snippet(
            component_evidence.text,
            raw_value=str(component.get("raw_value") or ""),
            row_label=str(component.get("row_label") or ""),
        )
        point = MetricPoint(
            year=year,
            value=str(result.result),
            unit="RATIO",
            display=result.display,
            evidence_id=component_registered.evidence_id,
            document_id=component_evidence.document_id,
            chunk_id=component_evidence.chunk_id,
            pdf_page=component_evidence.pdf_page,
            reported_page=component_evidence.reported_page,
            section=component_evidence.section,
            source_label=component_evidence.source_label,
            snippet=snippet,
        )
        points.append(point)
        calculations.append(
            MetricCalculation(
                name="share",
                expression=result.expression,
                result=str(result.result),
                display=result.display,
                evidence_ids=[
                    component_registered.evidence_id,
                    revenue_registered.evidence_id,
                ],
            )
        )
        statements.append(f"{year}年{component_label}占比为{result.display}")
        claims.extend(
            [
                AskClaim(
                    claim_id=f"C{len(claims) + 1}",
                    text=(
                        f"{year}年{component_label}为"
                        f"{component['display_value']}"
                    ),
                    claim_type="extract",
                    evidence_ids=[component_registered.evidence_id],
                    verified=True,
                ),
                AskClaim(
                    claim_id=f"C{len(claims) + 2}",
                    text=(
                        f"{year}年营业收入为{revenue['display_value']}"
                    ),
                    claim_type="extract",
                    evidence_ids=[revenue_registered.evidence_id],
                    verified=True,
                ),
                AskClaim(
                    claim_id=f"C{len(claims) + 3}",
                    text=f"{year}年{component_label}占营业收入比例为{result.display}",
                    claim_type="calculation",
                    evidence_ids=[
                        component_registered.evidence_id,
                        revenue_registered.evidence_id,
                    ],
                    verified=True,
                ),
            ]
        )
        for registered in (component_registered, revenue_registered):
            evidence = registered.evidence
            sources_by_id[registered.evidence_id] = AskSource(
                evidence_id=registered.evidence_id,
                document_id=evidence.document_id,
                chunk_id=evidence.chunk_id,
                year=evidence.year,
                pdf_page=evidence.pdf_page,
                reported_page=evidence.reported_page,
                section=evidence.section,
                source_label=evidence.source_label,
                snippet=evidence.text,
                pdf_url=(
                    f"/api/v1/documents/{evidence.document_id}/pdf"
                    f"#page={evidence.pdf_page}"
                ),
            )

    missing = sorted(selected - set(available_years))
    answer = "；".join(statements) + "。"
    if missing:
        answer += f" 当前年报中未找到{sorted(missing)}年完整同口径分子和分母。"
    series = MetricQueryResponse(
        metric=f"{component_metric}_share_of_revenue",
        requested_years=sorted(selected),
        missing_years=missing,
        points=points,
        calculations=calculations,
    )
    return AskResponse(
        request_id=request_id,
        status="partial" if missing else "answered",
        answer=answer,
        refused=False,
        route="metric_share",
        retrieval_mode="mysql",
        model="deterministic",
        claims=claims,
        sources=list(sources_by_id.values()),
        metric_series=series,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def _contribution_ask_response(
    *,
    request_id: str,
    started: float,
    component_metric: str,
    years: tuple[int, ...],
    request: Request,
) -> AskResponse:
    current = getattr(request.app.state, "settings", settings)
    allowed = set(current.report_years)
    selected = set(years)
    component_rows = _load_metric_rows(
        request,
        metric_key=component_metric,
        years=allowed,
    )
    revenue_rows = _load_metric_rows(
        request,
        metric_key="revenue",
        years=allowed,
    )
    component_by_year = {
        int(row["report_year"]): row for row in component_rows
    }
    revenue_by_year = {int(row["report_year"]): row for row in revenue_rows}
    if len(selected) == 1:
        current_year = next(iter(selected))
        candidate_pairs = [(current_year - 1, current_year)]
    else:
        ordered_selected = sorted(selected)
        candidate_pairs = [
            (previous, current_year)
            for previous, current_year in zip(
                ordered_selected,
                ordered_selected[1:],
                strict=False,
            )
            if current_year - previous == 1
        ]
    pairs = [
        (previous, current_year)
        for previous, current_year in candidate_pairs
        if previous in component_by_year
        and current_year in component_by_year
        and previous in revenue_by_year
    ]
    if not pairs:
        raise HTTPException(status_code=404, detail="contribution inputs not found")

    registry = EvidenceRegistry()
    points: list[MetricPoint] = []
    calculations: list[MetricCalculation] = []
    claims: list[AskClaim] = []
    sources_by_id: dict[str, AskSource] = {}
    statements: list[str] = []
    component_label = METRIC_LABELS.get(component_metric, component_metric)

    for previous_year, current_year in pairs:
        current_component = component_by_year[current_year]
        previous_component = component_by_year[previous_year]
        previous_revenue = revenue_by_year[previous_year]
        current_evidence = _metric_evidence(current, current_component)
        previous_evidence = _metric_evidence(current, previous_component)
        revenue_evidence = _metric_evidence(current, previous_revenue)
        current_registered = registry.register(current_evidence)
        previous_registered = registry.register(previous_evidence)
        revenue_registered = registry.register(revenue_evidence)
        current_value = Decimal(str(current_component["value_decimal"]))
        previous_value = Decimal(str(previous_component["value_decimal"]))
        previous_revenue_value = Decimal(str(previous_revenue["value_decimal"]))
        increment = delta(current_value, previous_value)
        try:
            result = share(increment.result, previous_revenue_value)
        except CalculationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        percentage_points = result.result * Decimal(100)
        point_display = (
            f"{percentage_points.quantize(Decimal('0.01'))}个百分点"
        )
        point = MetricPoint(
            year=current_year,
            value=str(percentage_points),
            unit="PERCENTAGE_POINT",
            display=point_display,
            evidence_id=current_registered.evidence_id,
            document_id=current_evidence.document_id,
            chunk_id=current_evidence.chunk_id,
            pdf_page=current_evidence.pdf_page,
            reported_page=current_evidence.reported_page,
            section=current_evidence.section,
            source_label=current_evidence.source_label,
            snippet=_metric_snippet(
                current_evidence.text,
                raw_value=str(current_component.get("raw_value") or ""),
                row_label=str(current_component.get("row_label") or ""),
            ),
        )
        points.append(point)
        evidence_ids = [
            current_registered.evidence_id,
            previous_registered.evidence_id,
            revenue_registered.evidence_id,
        ]
        calculations.append(
            MetricCalculation(
                name="contribution",
                expression=(
                    f"({current_component['display_value']} - "
                    f"{previous_component['display_value']}) / "
                    f"{previous_year}年营业收入"
                ),
                result=str(result.result),
                display=point_display,
                evidence_ids=evidence_ids,
            )
        )
        statements.append(
            f"{current_year}年{component_label}对营业收入增长的贡献为"
            f"{point_display}"
        )
        claims.extend(
            [
                AskClaim(
                    claim_id=f"C{len(claims) + 1}",
                    text=(
                        f"{current_year}年{component_label}为"
                        f"{current_component['display_value']}"
                    ),
                    claim_type="extract",
                    evidence_ids=[current_registered.evidence_id],
                    verified=True,
                ),
                AskClaim(
                    claim_id=f"C{len(claims) + 2}",
                    text=(
                        f"{previous_year}年{component_label}为"
                        f"{previous_component['display_value']}"
                    ),
                    claim_type="extract",
                    evidence_ids=[previous_registered.evidence_id],
                    verified=True,
                ),
                AskClaim(
                    claim_id=f"C{len(claims) + 3}",
                    text=(
                        f"{previous_year}年营业收入为"
                        f"{previous_revenue['display_value']}"
                    ),
                    claim_type="extract",
                    evidence_ids=[revenue_registered.evidence_id],
                    verified=True,
                ),
                AskClaim(
                    claim_id=f"C{len(claims) + 4}",
                    text=(
                        f"{current_year}年{component_label}对营业收入增长贡献"
                        f"{point_display}"
                    ),
                    claim_type="calculation",
                    evidence_ids=evidence_ids,
                    verified=True,
                ),
            ]
        )
        for registered in (
            current_registered,
            previous_registered,
            revenue_registered,
        ):
            evidence = registered.evidence
            sources_by_id[registered.evidence_id] = AskSource(
                evidence_id=registered.evidence_id,
                document_id=evidence.document_id,
                chunk_id=evidence.chunk_id,
                year=evidence.year,
                pdf_page=evidence.pdf_page,
                reported_page=evidence.reported_page,
                section=evidence.section,
                source_label=evidence.source_label,
                snippet=evidence.text,
                pdf_url=(
                    f"/api/v1/documents/{evidence.document_id}/pdf"
                    f"#page={evidence.pdf_page}"
                ),
            )

    available_current_years = {current_year for _, current_year in pairs}
    missing = sorted(selected - available_current_years)
    answer = "；".join(statements) + "。"
    if missing:
        answer += (
            f" 当前资料无法计算{sorted(missing)}年的完整增长贡献，"
            "请分别提供本期、上期和上期总营收。"
        )
    series = MetricQueryResponse(
        metric=f"{component_metric}_contribution_to_revenue_growth",
        requested_years=sorted(selected),
        missing_years=missing,
        points=points,
        calculations=calculations,
    )
    return AskResponse(
        request_id=request_id,
        status="partial" if missing else "answered",
        answer=answer,
        refused=False,
        route="metric_contribution",
        retrieval_mode="mysql",
        model="deterministic",
        claims=claims,
        sources=list(sources_by_id.values()),
        metric_series=series,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def _decomposition_ask_response(
    *,
    request_id: str,
    started: float,
    years: tuple[int, ...],
    request: Request,
) -> AskResponse:
    current = getattr(request.app.state, "settings", settings)
    target_year = max(years)
    previous_year = target_year - 1
    if previous_year not in current.report_years:
        raise HTTPException(
            status_code=422,
            detail=f"cannot decompose {target_year} without {previous_year} data",
        )
    component_keys = (
        ("smart_home_revenue", "commercial_industrial_revenue")
        if target_year >= 2024
        else (
            "hvac_revenue",
            "consumer_appliance_revenue",
            "legacy_robotics_revenue",
        )
    )
    component_rows: dict[str, dict[int, dict]] = {}
    for key in component_keys:
        rows = _load_metric_rows(
            request,
            metric_key=key,
            years={previous_year, target_year},
        )
        by_year = {int(row["report_year"]): row for row in rows}
        if previous_year not in by_year or target_year not in by_year:
            raise HTTPException(status_code=404, detail=f"missing {key} comparison data")
        component_rows[key] = by_year
    revenue_rows = _load_metric_rows(
        request,
        metric_key="revenue",
        years={previous_year, target_year},
    )
    revenue_by_year = {int(row["report_year"]): row for row in revenue_rows}
    if previous_year not in revenue_by_year or target_year not in revenue_by_year:
        raise HTTPException(status_code=404, detail="missing total revenue data")

    registry = EvidenceRegistry()
    chunk_to_id: dict[str, str] = {}

    def register_metric(row: dict):
        evidence = _metric_evidence(current, row)
        existing_id = chunk_to_id.get(evidence.chunk_id)
        if existing_id:
            return RegisteredEvidence(evidence_id=existing_id, evidence=evidence)
        registered = registry.register(evidence)
        chunk_to_id[evidence.chunk_id] = registered.evidence_id
        return registered

    previous_revenue = revenue_by_year[previous_year]
    current_revenue = revenue_by_year[target_year]
    previous_revenue_registered = register_metric(previous_revenue)
    current_revenue_registered = register_metric(current_revenue)
    previous_revenue_value = Decimal(str(previous_revenue["value_decimal"]))
    growth = yoy(
        Decimal(str(current_revenue["value_decimal"])),
        previous_revenue_value,
    )
    growth_points = growth.result * Decimal(100)

    points: list[MetricPoint] = []
    calculations: list[MetricCalculation] = []
    claims: list[AskClaim] = [
        AskClaim(
            claim_id="C1",
            text=f"{target_year}年营业收入为{current_revenue['display_value']}",
            claim_type="extract",
            evidence_ids=[current_revenue_registered.evidence_id],
            verified=True,
        ),
        AskClaim(
            claim_id="C2",
            text=f"{previous_year}年营业收入为{previous_revenue['display_value']}",
            claim_type="extract",
            evidence_ids=[previous_revenue_registered.evidence_id],
            verified=True,
        ),
    ]
    component_contribution = Decimal(0)
    statements: list[str] = []

    for key in component_keys:
        current_component = component_rows[key][target_year]
        previous_component = component_rows[key][previous_year]
        current_registered = register_metric(current_component)
        previous_registered = register_metric(previous_component)
        increment = delta(
            Decimal(str(current_component["value_decimal"])),
            Decimal(str(previous_component["value_decimal"])),
        )
        contribution = share(increment.result, previous_revenue_value)
        contribution_pp = contribution.result * Decimal(100)
        component_contribution += contribution_pp
        display = f"{contribution_pp.quantize(Decimal('0.01'))}个百分点"
        label = METRIC_LABELS[key]
        points.append(
            MetricPoint(
                year=target_year,
                label=label,
                value=str(contribution_pp),
                unit="PERCENTAGE_POINT",
                display=display,
                evidence_id=current_registered.evidence_id,
                document_id=current_registered.evidence.document_id,
                chunk_id=current_registered.evidence.chunk_id,
                pdf_page=current_registered.evidence.pdf_page,
                reported_page=current_registered.evidence.reported_page,
                section=current_registered.evidence.section,
                source_label=current_registered.evidence.source_label,
                snippet=_metric_snippet(
                    current_registered.evidence.text,
                    raw_value=str(current_component.get("raw_value") or ""),
                    row_label=str(current_component.get("row_label") or ""),
                ),
            )
        )
        evidence_ids = [
            current_registered.evidence_id,
            previous_registered.evidence_id,
            previous_revenue_registered.evidence_id,
        ]
        calculations.append(
            MetricCalculation(
                name="contribution",
                expression=(
                    f"({current_component['display_value']} - "
                    f"{previous_component['display_value']}) / "
                    f"{previous_year}年营业收入"
                ),
                result=str(contribution.result),
                display=display,
                evidence_ids=evidence_ids,
            )
        )
        statements.append(f"{label}贡献{display}")
        claims.extend(
            [
                AskClaim(
                    claim_id=f"C{len(claims) + 1}",
                    text=(
                        f"{target_year}年{label}为"
                        f"{current_component['display_value']}"
                    ),
                    claim_type="extract",
                    evidence_ids=[current_registered.evidence_id],
                    verified=True,
                ),
                AskClaim(
                    claim_id=f"C{len(claims) + 2}",
                    text=(
                        f"{previous_year}年{label}为"
                        f"{previous_component['display_value']}"
                    ),
                    claim_type="extract",
                    evidence_ids=[previous_registered.evidence_id],
                    verified=True,
                ),
                AskClaim(
                    claim_id=f"C{len(claims) + 3}",
                    text=f"{label}对营业收入增长贡献{display}",
                    claim_type="calculation",
                    evidence_ids=evidence_ids,
                    verified=True,
                ),
            ]
        )

    residual_pp = growth_points - component_contribution
    residual_display = f"{residual_pp.quantize(Decimal('0.01'))}个百分点"
    points.append(
        MetricPoint(
            year=target_year,
            label="其他/未覆盖业务",
            value=str(residual_pp),
            unit="PERCENTAGE_POINT",
            display=residual_display,
            evidence_id=current_revenue_registered.evidence_id,
            document_id=current_revenue_registered.evidence.document_id,
            chunk_id=current_revenue_registered.evidence.chunk_id,
            pdf_page=current_revenue_registered.evidence.pdf_page,
            reported_page=current_revenue_registered.evidence.reported_page,
            section=current_revenue_registered.evidence.section,
            source_label=current_revenue_registered.evidence.source_label,
            snippet=_metric_snippet(
                current_revenue_registered.evidence.text,
                raw_value=str(current_revenue.get("raw_value") or ""),
                row_label=str(current_revenue.get("row_label") or ""),
            ),
        )
    )
    calculations.extend(
        [
            MetricCalculation(
                name="growth",
                expression=growth.expression,
                result=str(growth.result),
                display=growth.display,
                evidence_ids=[
                    current_revenue_registered.evidence_id,
                    previous_revenue_registered.evidence_id,
                ],
            ),
            MetricCalculation(
                name="residual",
                expression="总营收增速 - 已分解业务贡献合计",
                result=str(residual_pp),
                display=residual_display,
                evidence_ids=[
                    current_revenue_registered.evidence_id,
                    previous_revenue_registered.evidence_id,
                ],
            ),
        ]
    )
    statements.append(f"总营收增速为{growth.display}")
    statements.append(f"其他或未覆盖业务贡献{residual_display}")
    sources = [
        AskSource(
            evidence_id=item.evidence_id,
            document_id=item.evidence.document_id,
            chunk_id=item.evidence.chunk_id,
            year=item.evidence.year,
            pdf_page=item.evidence.pdf_page,
            reported_page=item.evidence.reported_page,
            section=item.evidence.section,
            source_label=item.evidence.source_label,
            snippet=item.evidence.text,
            pdf_url=(
                f"/api/v1/documents/{item.evidence.document_id}/pdf"
                f"#page={item.evidence.pdf_page}"
            ),
        )
        for item in registry.items()
    ]
    series = MetricQueryResponse(
        metric="revenue_growth_decomposition",
        requested_years=sorted(years),
        missing_years=[],
        points=points,
        calculations=calculations,
    )
    return AskResponse(
        request_id=request_id,
        status="answered",
        answer=(
            f"{target_year}年营业收入增速为{growth.display}。"
            + "；".join(statements)
            + "。"
        ),
        refused=False,
        route="metric_decomposition",
        retrieval_mode="mysql",
        model="deterministic",
        claims=claims,
        sources=sources,
        metric_series=series,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def _metric_evidence(current, row: dict) -> Evidence:
    return Evidence(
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


@app.post("/api/v1/ask/stream")
def ask_stream(req: AskRequest, request: Request) -> StreamingResponse:
    def event(name: str, payload: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    def generate():
        current_settings = getattr(request.app.state, "settings", settings)
        yield event("status", {"stage": "accepted", "label": "正在识别问题与资料范围"})
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(ask, req, request)
                while True:
                    try:
                        result = future.result(timeout=5)
                        break
                    except FutureTimeout:
                        yield event(
                            "status",
                            {
                                "stage": "generating",
                                "label": "正在生成、计算并核对证据",
                            },
                        )
            yield event("status", {"stage": "validated", "label": "证据与引用校验完成"})
            for chunk in _text_chunks(
                result.answer,
                size=current_settings.stream_chunk_chars,
            ):
                yield event("delta", {"text": chunk})
                time.sleep(current_settings.stream_delay_ms / 1000)
            yield event("done", {"result": result.model_dump()})
        except HTTPException as exc:
            message = str(exc.detail)
            code = (
                "MODEL_NOT_CONFIGURED"
                if "API Key" in message
                else "REQUEST_FAILED"
            )
            yield event(
                "error",
                {
                    "status": exc.status_code,
                    "code": code,
                    "message": message,
                    "retryable": exc.status_code >= 500,
                },
            )
        except Exception as exc:  # noqa: BLE001
            yield event(
                "error",
                {
                    "status": 500,
                    "message": f"请求处理失败：{exc}",
                    "retryable": True,
                },
            )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def _text_chunks(text: str, size: int = 3) -> list[str]:
    return [text[index : index + size] for index in range(0, len(text), size)]


def _revenue_forecast_response(
    *,
    request_id: str,
    started: float,
    target_year: int,
    request: Request,
) -> AskResponse:
    current = getattr(request.app.state, "settings", settings)
    rows = _load_metric_rows(
        request,
        metric_key="revenue",
        years=set(current.report_years),
    )
    if len(rows) < 2:
        raise HTTPException(status_code=404, detail="insufficient revenue history")
    registry = EvidenceRegistry()
    historical_inputs = []
    history_models = []
    history_claims = []
    source_by_evidence = {}
    for row in rows:
        evidence = _metric_evidence(current, row)
        registered = registry.register(evidence)
        value = Decimal(str(row["value_decimal"]))
        historical_inputs.append(
            RevenuePoint(
                year=evidence.year,
                value=value,
                source_label=evidence.source_label,
            )
        )
        history_models.append(
            ForecastHistoryPoint(
                year=evidence.year,
                value=str(value),
                display=str(row["display_value"]),
                evidence_id=registered.evidence_id,
                source_label=evidence.source_label,
            )
        )
        history_claims.append(
            AskClaim(
                claim_id=f"C{len(history_claims) + 1}",
                text=f"{evidence.year}年营业收入为{row['display_value']}",
                claim_type="extract",
                evidence_ids=[registered.evidence_id],
                verified=True,
            )
        )
        source_by_evidence[registered.evidence_id] = AskSource(
            evidence_id=registered.evidence_id,
            document_id=evidence.document_id,
            chunk_id=evidence.chunk_id,
            year=evidence.year,
            pdf_page=evidence.pdf_page,
            reported_page=evidence.reported_page,
            section=evidence.section,
            source_label=evidence.source_label,
            snippet=_metric_snippet(
                evidence.text,
                raw_value=str(row.get("raw_value") or ""),
                row_label=str(row.get("row_label") or ""),
            ),
            pdf_url=(
                f"/api/v1/documents/{evidence.document_id}/pdf"
                f"#page={evidence.pdf_page}"
            ),
        )

    try:
        forecast = forecast_revenue(historical_inputs, target_year=target_year)
    except ForecastError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    all_evidence_ids = [
        item.evidence_id for item in history_models
    ]
    methods = [
        _forecast_method_model(value)
        for value in (
            forecast.average_growth,
            forecast.cagr_growth,
            forecast.linear_trend,
            forecast.conservative,
            forecast.base,
            forecast.optimistic,
        )
    ]
    disclaimer = (
        "这是基于已收录年报历史数据的确定性情景外推，"
        "不是公司正式指引、业绩承诺或2026年实际披露值。"
    )
    answer = (
        f"当前资料没有{target_year}年实际营业收入。{disclaimer}"
        f"基准预测约{forecast.base.display}，"
        f"保守情景约{forecast.conservative.display}，"
        f"乐观情景约{forecast.optimistic.display}。"
    )
    claims = [
        *history_claims,
        AskClaim(
            claim_id=f"C{len(history_claims) + 1}",
            text=(
                f"{target_year}年营业收入基准预测约{forecast.base.display}，"
                f"区间为{forecast.conservative.display}至"
                f"{forecast.optimistic.display}"
            ),
            claim_type="forecast",
            evidence_ids=all_evidence_ids,
            verified=True,
        ),
    ]
    return AskResponse(
        request_id=request_id,
        status="forecast",
        value_kind="forecast",
        answer=answer,
        refused=False,
        route="revenue_forecast",
        retrieval_mode="mysql",
        model="revenue-trend-v1",
        claims=claims,
        sources=list(source_by_evidence.values()),
        forecast=RevenueForecastResponse(
            target_year=target_year,
            metric="revenue",
            historical=history_models,
            conservative=_forecast_method_model(forecast.conservative),
            base=_forecast_method_model(forecast.base),
            optimistic=_forecast_method_model(forecast.optimistic),
            methods=methods,
            assumptions=[
                "仅使用2022—2025年年报披露的营业收入。",
                "不包含2026年新披露、并购、剥离或会计口径变化。",
                "历史趋势不代表未来实际结果。",
            ],
            disclaimer=disclaimer,
        ),
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def _forecast_method_model(value) -> ForecastMethod:
    return ForecastMethod(
        method=value.method,
        description=value.description,
        value=str(value.value),
        display=value.display,
    )


def _metric_ask_response(
    *,
    request_id: str,
    started: float,
    metric: str,
    result: MetricQueryResponse,
) -> AskResponse:
    metric_label = METRIC_LABELS.get(metric, metric)
    claims: list[AskClaim] = []
    statements: list[str] = []
    sources_by_id: dict[str, AskSource] = {}
    for point in result.points:
        claim_id = f"C{len(claims) + 1}"
        statements.append(
            f"{point.year}年{metric_label}为{point.display} [{point.evidence_id}]"
        )
        claims.append(
            AskClaim(
                claim_id=claim_id,
                text=f"{point.year}年{metric_label}为{point.display}",
                claim_type="extract",
                evidence_ids=[point.evidence_id],
                verified=True,
            )
        )
        sources_by_id[point.evidence_id] = AskSource(
            evidence_id=point.evidence_id,
            document_id=point.document_id,
            chunk_id=point.chunk_id,
            year=point.year,
            pdf_page=point.pdf_page,
            reported_page=point.reported_page,
            section=point.section,
            source_label=point.source_label,
            snippet=point.snippet,
            pdf_url=(
                f"/api/v1/documents/{point.document_id}/pdf#page={point.pdf_page}"
            ),
        )
    for calculation in result.calculations:
        statements.append(
            f"计算变化为{calculation.display} "
            f"[{'、'.join(calculation.evidence_ids)}]"
        )
        claims.append(
            AskClaim(
                claim_id=f"C{len(claims) + 1}",
                text=f"对应同比变化为{calculation.display}",
                claim_type="calculation",
                evidence_ids=calculation.evidence_ids,
                verified=True,
            )
        )
    missing = result.missing_years
    answer = "；".join(statements) + "。"
    if missing:
        answer += (
            f" 当前收录年报中未找到{sorted(missing)}年同口径数据，"
            "因此未计算跨过缺失年份的同比。"
        )
    return AskResponse(
        request_id=request_id,
        status="partial" if missing else "answered",
        answer=answer,
        refused=False,
        route="metric",
        retrieval_mode="mysql",
        model="deterministic",
        claims=claims,
        sources=list(sources_by_id.values()),
        metric_series=result,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def _general_ask_response(
    *,
    req: AskRequest,
    request: Request,
    request_id: str,
    started: float,
    years: tuple[int, ...],
) -> AskResponse:
    index = _get_search_index(request)
    try:
        hits = index.search(req.question, top_k=req.top_k, years=set(years))
    except RetrievalError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    retrieval_mode = "hybrid" if isinstance(index, HybridIndex) else "bm25"
    chunks = index.lexical.chunks if isinstance(index, HybridIndex) else index.chunks
    hits = expand_adjacent_pages(hits, chunks)
    if not hits:
        return _refusal_response(
            request_id=request_id,
            started=started,
            message="当前年报中没有检索到可支持回答的证据。",
            route="general",
            model="none",
            retrieval_mode=retrieval_mode,
        )

    registry = EvidenceRegistry()
    evidence_items = []
    for hit in hits:
        chunk = hit.chunk
        bbox = chunk.get("bbox")
        registered = registry.register(
            Evidence(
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
        )
        evidence_items.append(
            {
                "year": registered.evidence.year,
                "section": registered.evidence.section,
                "text": registered.evidence.text,
            }
        )

    try:
        gateway = _get_model_gateway(
            request,
            preferred_model=req.model,
        )
    except ModelNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    user_prompt = build_evidence_prompt(req.question, evidence_items)
    try:
        generated = gateway.complete_json(system=SYSTEM_PROMPT, user=user_prompt)
        payload = generated.payload
        if payload.get("refused") is True:
            return _refusal_response(
                request_id=request_id,
                started=started,
                message="当前证据不足以支持该问题的明确回答。",
                route="general",
                model=generated.model,
                retrieval_mode=retrieval_mode,
            )
        drafts = _claim_drafts(payload)
        validated = validate_claims(tuple(drafts), registry)
    except (EvidenceError, InvalidOperation, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"模型输出未通过证据校验：{exc}",
        ) from exc
    except ModelCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    citations = render_citations(
        validated,
        registry,
        base_url=current_base_url(request),
    )
    sources = []
    for citation in citations:
        evidence = registry.get(citation.evidence_id)
        sources.append(
            AskSource(
                evidence_id=citation.evidence_id,
                document_id=evidence.document_id,
                chunk_id=citation.chunk_id,
                year=citation.year,
                pdf_page=citation.pdf_page,
                reported_page=citation.reported_page,
                section=citation.section,
                source_label=citation.label,
                snippet=evidence.text,
                pdf_url=(
                    f"/api/v1/documents/{evidence.document_id}/pdf"
                    f"#page={citation.pdf_page}"
                ),
            )
        )
    answer = " ".join(
        f"{claim.text} [{'、'.join(claim.evidence_ids)}]" for claim in validated
    )
    return AskResponse(
        request_id=request_id,
        status="answered",
        answer=answer,
        refused=False,
        route="general",
        retrieval_mode=retrieval_mode,
        model=generated.model,
        claims=[
            AskClaim(
                claim_id=claim.claim_id,
                text=claim.text,
                claim_type=claim.claim_type,
                evidence_ids=list(claim.evidence_ids),
                verified=claim.verified,
            )
            for claim in validated
        ],
        sources=sources,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def _claim_drafts(payload: dict) -> list[ClaimDraft]:
    raw_claims = payload.get("claims")
    if not isinstance(raw_claims, list) or not raw_claims:
        raise ValueError("claims must be a non-empty list")
    drafts = []
    for item in raw_claims:
        numbers = tuple(
            value
            for raw in item.get("numbers", [])
            for value in extract_numbers(str(raw))
            if not Decimal(1900) <= value <= Decimal(2100)
        )
        drafts.append(
            ClaimDraft(
                claim_id=str(item["claim_id"]),
                text=str(item["text"]),
                evidence_ids=tuple(str(value) for value in item["evidence_ids"]),
                claim_type=str(item.get("claim_type", "extract")),
                numbers=numbers,
            )
        )
    return drafts


def _refusal_response(
    *,
    request_id: str,
    started: float,
    message: str,
    route: str,
    model: str,
    retrieval_mode: str,
    value_kind: Literal["fact", "forecast", "none"] = "none",
) -> AskResponse:
    return AskResponse(
        request_id=request_id,
        status="refused",
        value_kind=value_kind,
        answer=message,
        refused=True,
        route=route,
        retrieval_mode=retrieval_mode,
        model=model,
        claims=[],
        sources=[],
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


def current_base_url(request: Request) -> str:
    current = getattr(request.app.state, "settings", settings)
    return current.app_base_url


def _metric_snippet(text: str, *, raw_value: str, row_label: str) -> str:
    position = text.find(raw_value) if raw_value else -1
    if position < 0 and row_label:
        position = text.find(row_label)
    if position < 0:
        return " ".join(text.split())[:240]
    start = max(0, position - 120)
    end = min(len(text), position + 180)
    return " ".join(text[start:end].split())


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


_web_dist = Path(__file__).resolve().parents[3] / "web" / "dist"
if _web_dist.is_dir():
    app.mount("/", StaticFiles(directory=_web_dist, html=True), name="web")
