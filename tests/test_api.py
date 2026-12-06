from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient

from fincite.api.app import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready_reports_missing_index(tmp_path) -> None:
    from fincite.api import app as app_module

    settings = replace(app_module.settings, data_dir=tmp_path)
    app.state.settings = settings
    app.state.index_manifest = {}
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "not_ready"
    assert "index manifest is missing" in response.json()["reasons"]


def test_ready_marks_lexical_only_index_as_degraded(tmp_path) -> None:
    from fincite.api import app as app_module

    app.state.settings = replace(app_module.settings, data_dir=tmp_path)
    app.state.index_manifest = {
        "engine": "bm25",
        "dense": False,
        "years": [2022, 2023, 2024, 2025],
        "chunks": 10,
        "malformed_chunks": 0,
    }
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert "lexical search only" in response.json()["reasons"][0]


def test_yoy_calculation_endpoint() -> None:
    response = client.post(
        "/api/v1/metrics/calculate",
        json={"operation": "yoy", "current": "115.5", "previous": "100"},
    )
    assert response.status_code == 200
    assert response.json()["display"] == "15.50%"


def test_yoy_zero_denominator_returns_422() -> None:
    response = client.post(
        "/api/v1/metrics/calculate",
        json={"operation": "yoy", "current": "10", "previous": "0"},
    )
    assert response.status_code == 422


def test_search_returns_request_scoped_evidence_ids(tmp_path) -> None:
    import json

    from fincite.api import app as app_module

    chunks_dir = tmp_path / "chunks"
    chunks_dir.mkdir()
    chunk = {
        "chunk_id": "000333-2025-p012-c001",
        "document_id": "000333-2025-annual",
        "company_code": "000333",
        "year": 2025,
        "pdf_page": 12,
        "reported_page": "10",
        "section": "主要会计数据和财务指标",
        "chunk_type": "text",
        "text": "2025年营业收入为120亿元。",
        "bbox": [0, 0, 595, 842],
        "chunk_hash": "abc",
    }
    (chunks_dir / "chunks.jsonl").write_text(
        json.dumps(chunk, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    app.state.settings = replace(app_module.settings, data_dir=tmp_path)
    app.state.lexical_index = None
    app.state.chunks = [chunk]
    response = client.post(
        "/api/v1/search",
        json={"query": "2025年营业收入", "years": [2025], "top_k": 3},
    )
    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["evidence_id"] == "E1"
    assert result["pdf_page"] == 12


def test_metric_query_returns_year_series_and_yoy_evidence() -> None:
    base = {
        "metric_key": "revenue",
        "unit": "CNY",
        "document_id": "000333-2025-annual",
        "chunk_id": "000333-2025-p009-c001",
        "pdf_page": 9,
        "row_label": "营业收入",
        "column_label": "2025",
        "chunk_text": "营业收入（千元） 456,451,731",
        "reported_page": "9",
        "section": "主要会计数据和财务指标",
        "bbox": [0, 0, 595, 842],
    }
    app.state.metric_rows = [
        {
            **base,
            "report_year": 2024,
            "value_decimal": Decimal("407149600000"),
            "display_value": "4071.50亿元",
            "raw_value": "407,149,600",
            "raw_unit": "千元",
        },
        {
            **base,
            "report_year": 2025,
            "value_decimal": Decimal("456451731000"),
            "display_value": "4564.52亿元",
            "raw_value": "456,451,731",
            "raw_unit": "千元",
            "chunk_id": "000333-2025-p009-c002",
        },
    ]
    response = client.post(
        "/api/v1/metrics/query",
        json={"metric": "revenue", "years": [2024, 2025]},
    )
    assert response.status_code == 200
    data = response.json()
    assert [point["year"] for point in data["points"]] == [2024, 2025]
    assert data["calculations"][0]["display"] == "12.11%"
    assert set(data["calculations"][0]["evidence_ids"]) == {"E1", "E2"}


def test_ask_uses_deterministic_metric_route() -> None:
    response = client.post(
        "/api/v1/ask",
        json={"question": "2025年营业收入是多少", "years": [2025]},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "metric"
    assert data["status"] == "answered"
    assert "4564.52亿元" in data["answer"]


def test_ask_validates_general_claims_against_evidence() -> None:
    from fincite.api import app as app_module

    chunk = {
        "chunk_id": "000333-2025-p045-c001",
        "document_id": "000333-2025-annual",
        "company_code": "000333",
        "year": 2025,
        "pdf_page": 45,
        "reported_page": "43",
        "section": "管理层讨论与分析",
        "chunk_type": "text",
        "text": "2025年研发投入为160亿元。",
        "bbox": [0, 0, 595, 842],
        "chunk_hash": "abc",
    }

    class FakeGateway:
        def complete_json(self, **kwargs):
            return SimpleNamespace(
                model="Qwen3.8max",
                payload={
                    "refused": False,
                    "claims": [
                        {
                            "claim_id": "C1",
                            "text": "2025年研发投入为160亿元。",
                            "evidence_ids": ["E1"],
                            "claim_type": "extract",
                            "numbers": ["160"],
                        }
                    ],
                },
            )

    app.state.settings = app_module.settings
    app.state.chunks = [chunk]
    app.state.lexical_index = None
    app.state.hybrid_index = None
    app.state.model_gateway = FakeGateway()
    response = client.post(
        "/api/v1/ask",
        json={"question": "年报如何描述研发投入", "years": [2025]},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "general"
    assert data["claims"][0]["evidence_ids"] == ["E1"]
    assert data["sources"][0]["pdf_page"] == 45
    assert data["model"] == "Qwen3.8max"


def test_ask_refuses_out_of_scope_company() -> None:
    response = client.post(
        "/api/v1/ask",
        json={"question": "格力电器2025年净利润是多少"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "refused"
    assert response.json()["route"] == "scope_guard"
