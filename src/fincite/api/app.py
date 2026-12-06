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
from fincite.config import get_settings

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
