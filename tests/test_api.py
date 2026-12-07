import mimetypes
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from fincite.api.app import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_mjs_is_served_as_javascript_mimetype() -> None:
    from fincite.api import app  # noqa: F401

    assert mimetypes.guess_type("pdf.worker.mjs")[0] == "text/javascript"


def test_built_frontend_is_served() -> None:
    if not (Path(__file__).resolve().parents[1] / "web" / "dist").is_dir():
        pytest.skip("frontend production build is not present")
    response = client.get("/")
    assert response.status_code == 200
    assert "FinCite" in response.text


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
    assert data["requested_years"] == [2024, 2025]
    assert data["missing_years"] == []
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
    assert data["metric_series"]["points"][0]["year"] == 2025
    assert data["metric_series"]["points"][0]["unit"] == "CNY"


def test_ask_marks_missing_product_comparison_years_as_partial() -> None:
    base = {
        "metric_key": "smart_home_revenue",
        "unit": "CNY",
        "document_id": "000333-2024-annual",
        "chunk_id": "p49-product",
        "pdf_page": 49,
        "row_label": "智能家居业务收入",
        "column_label": "2024",
        "chunk_text": "智能家居业务 269,532,353",
        "reported_page": "48",
        "section": "管理层讨论与分析",
        "bbox": [0, 0, 595, 842],
        "raw_value": "269,532,353",
        "raw_unit": "千元",
    }
    app.state.metric_rows = [
        {
            **base,
            "report_year": 2024,
            "value_decimal": Decimal("269532353000"),
            "display_value": "2695.32亿元",
        },
        {
            **base,
            "report_year": 2025,
            "document_id": "000333-2025-annual",
            "chunk_id": "p49-product-2025",
            "value_decimal": Decimal("299927239000"),
            "display_value": "2999.27亿元",
        },
    ]
    response = client.post(
        "/api/v1/ask",
        json={"question": "比较2022—2025年智能家居业务收入"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "partial"
    assert data["metric_series"]["missing_years"] == [2022, 2023]
    assert "未找到[2022, 2023]年同口径数据" in data["answer"]


def test_ask_computes_product_share_with_two_evidence_sources() -> None:
    base = {
        "unit": "CNY",
        "document_id": "000333-2024-annual",
        "pdf_page": 49,
        "reported_page": "48",
        "section": "管理层讨论与分析",
        "bbox": [0, 0, 595, 842],
        "raw_unit": "千元",
        "column_label": "2024",
        "report_year": 2024,
    }
    app.state.metric_rows = [
        {
            **base,
            "metric_key": "smart_home_revenue",
            "value_decimal": Decimal("269532353000"),
            "display_value": "2695.32亿元",
            "raw_value": "269,532,353",
            "chunk_id": "smart-home-chunk",
            "row_label": "智能家居业务收入",
            "chunk_text": "智能家居业务 269,532,353 66.20%",
        },
        {
            **base,
            "metric_key": "revenue",
            "pdf_page": 9,
            "reported_page": "8",
            "value_decimal": Decimal("407149600000"),
            "display_value": "4071.50亿元",
            "raw_value": "407,149,600",
            "chunk_id": "revenue-chunk",
            "row_label": "营业收入",
            "chunk_text": "营业收入（千元） 407,149,600 9.44%",
        },
    ]
    response = client.post(
        "/api/v1/ask",
        json={"question": "2024年智能家居业务收入占营业收入比例是多少"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "metric_share"
    assert data["metric_series"]["points"][0]["display"] == "66.20%"
    assert len(data["sources"]) == 2
    assert len(data["claims"][-1]["evidence_ids"]) == 2


def test_ask_computes_growth_contribution_with_three_evidence_sources() -> None:
    base = {
        "unit": "CNY",
        "document_id": "000333-2024-annual",
        "pdf_page": 49,
        "reported_page": "48",
        "section": "管理层讨论与分析",
        "bbox": [0, 0, 595, 842],
        "raw_unit": "千元",
        "column_label": "2024",
        "report_year": 2024,
        "metric_key": "smart_home_revenue",
        "chunk_id": "smart-home-2024",
        "row_label": "智能家居业务收入",
        "chunk_text": "智能家居业务 269,532,353",
        "raw_value": "269,532,353",
        "value_decimal": Decimal("269532353000"),
        "display_value": "2695.32亿元",
    }
    app.state.metric_rows = [
        base,
        {
            **base,
            "report_year": 2025,
            "document_id": "000333-2025-annual",
            "chunk_id": "smart-home-2025",
            "chunk_text": "智能家居业务 299,927,239",
            "raw_value": "299,927,239",
            "value_decimal": Decimal("299927239000"),
            "display_value": "2999.27亿元",
        },
        {
            **base,
            "metric_key": "revenue",
            "pdf_page": 9,
            "chunk_id": "revenue-2024",
            "row_label": "营业收入",
            "chunk_text": "营业收入 407,149,600",
            "raw_value": "407,149,600",
            "value_decimal": Decimal("407149600000"),
            "display_value": "4071.50亿元",
        },
    ]
    response = client.post(
        "/api/v1/ask",
        json={"question": "2025年智能家居业务对营业收入增长贡献多少"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "metric_contribution"
    assert data["metric_series"]["points"][0]["unit"] == "PERCENTAGE_POINT"
    assert data["metric_series"]["points"][0]["display"].endswith("个百分点")
    assert len(data["sources"]) == 3
    assert len(data["claims"][-1]["evidence_ids"]) == 3


def test_ask_decomposes_revenue_growth_across_products() -> None:
    def row(
        metric_key: str,
        year: int,
        value: str,
        display: str,
        raw: str,
        page: int,
    ) -> dict:
        return {
            "metric_key": metric_key,
            "report_year": year,
            "value_decimal": Decimal(value),
            "unit": "CNY",
            "display_value": display,
            "raw_value": raw,
            "raw_unit": "千元",
            "document_id": f"000333-{year}-annual",
            "pdf_page": page,
            "chunk_id": f"{metric_key}-{year}",
            "row_label": metric_key,
            "column_label": str(year),
            "chunk_text": f"{metric_key} {raw}",
            "reported_page": str(page - 1),
            "section": "管理层讨论与分析",
            "bbox": [0, 0, 595, 842],
        }

    app.state.metric_rows = [
        row("smart_home_revenue", 2024, "269532353000", "2695.32亿元", "269,532,353", 49),
        row("smart_home_revenue", 2025, "299927239000", "2999.27亿元", "299,927,239", 49),
        row(
            "commercial_industrial_revenue",
            2024,
            "104496253000",
            "1044.96亿元",
            "104,496,253",
            49,
        ),
        row(
            "commercial_industrial_revenue",
            2025,
            "122752958000",
            "1227.53亿元",
            "122,752,958",
            49,
        ),
        row("revenue", 2024, "407149600000", "4071.50亿元", "407,149,600", 9),
        row("revenue", 2025, "456451731000", "4564.52亿元", "456,451,731", 9),
    ]
    response = client.post(
        "/api/v1/ask",
        json={"question": "2025年各业务对营业收入增长贡献分别是多少", "years": [2025]},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["route"] == "metric_decomposition"
    assert [point["label"] for point in data["metric_series"]["points"]] == [
        "智能家居业务收入",
        "商业及工业解决方案收入",
        "其他/未覆盖业务",
    ]
    assert len(data["sources"]) == 6
    assert data["metric_series"]["calculations"][-1]["name"] == "residual"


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
                            "numbers": ["160亿元"],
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


def test_ask_forecasts_2026_revenue_from_verified_history() -> None:
    app.state.metric_rows = [
        {
            "metric_key": "revenue",
            "report_year": year,
            "value_decimal": Decimal(value),
            "unit": "CNY",
            "display_value": display,
            "raw_value": raw,
            "raw_unit": "千元",
            "document_id": f"000333-{year}-annual",
            "pdf_page": page,
            "chunk_id": f"revenue-{year}",
            "row_label": "营业收入",
            "column_label": str(year),
            "chunk_text": f"营业收入 {raw}",
            "reported_page": str(page),
            "section": "主要会计数据和财务指标",
            "bbox": [0, 0, 595, 842],
        }
        for year, value, display, raw, page in (
            (2022, "343917531000", "3439.18亿元", "343,917,531", 9),
            (2023, "372037280000", "3720.37亿元", "372,037,280", 10),
            (2024, "407149600000", "4071.50亿元", "407,149,600", 9),
            (2025, "456451731000", "4564.52亿元", "456,451,731", 9),
        )
    ]
    response = client.post(
        "/api/v1/ask",
        json={"question": "预测2026年美的集团营业收入"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "forecast"
    assert data["value_kind"] == "forecast"
    assert data["route"] == "revenue_forecast"
    assert data["forecast"]["base"]["display"] == "5016.76亿元"
    assert len(data["forecast"]["historical"]) == 4
    assert data["claims"][-1]["claim_type"] == "forecast"


def test_ask_returns_refusal_for_missing_metric_inside_four_years() -> None:
    app.state.metric_rows = []
    response = client.post(
        "/api/v1/ask",
        json={"question": "2024年智能家居业务收入是多少"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "refused"
    assert data["value_kind"] == "none"
    assert "没有找到" in data["answer"]


def test_ask_stream_emits_done_event_for_metric_route() -> None:
    app.state.metric_rows = [
        {
            "metric_key": "revenue",
            "report_year": 2025,
            "value_decimal": Decimal("456451731000"),
            "unit": "CNY",
            "display_value": "4564.52亿元",
            "raw_value": "456,451,731",
            "raw_unit": "千元",
            "document_id": "000333-2025-annual",
            "pdf_page": 9,
            "chunk_id": "000333-2025-p009-c002",
            "row_label": "营业收入",
            "column_label": "2025",
            "chunk_text": "营业收入（千元） 456,451,731",
            "reported_page": "8",
            "section": "主要会计数据和财务指标",
            "bbox": [0, 0, 595, 842],
        }
    ]
    with client.stream(
        "POST",
        "/api/v1/ask/stream",
        json={"question": "2025年营业收入是多少", "years": [2025]},
    ) as response:
        body = b"".join(response.iter_bytes()).decode("utf-8")
    assert response.status_code == 200
    assert "event: status" in body
    assert "event: delta" in body
    assert "event: done" in body
    assert "4564.52" in body


def test_document_endpoints_serve_pdf_from_drive(tmp_path) -> None:
    from fincite.api import app as app_module

    class FakeReports:
        row = {
            "document_id": "000333-2025-annual",
            "company_code": "000333",
            "report_year": 2025,
            "title": "美的集团股份有限公司2025年年度报告",
            "file_name": "midea_2025.pdf",
            "sha256": "a" * 64,
            "page_count": 2,
            "quality_status": "passed",
        }

        def list_reports(self):
            return [self.row]

        def get_report(self, document_id):
            return self.row if document_id == self.row["document_id"] else None

    raw_dir = tmp_path / "raw_pdfs" / "midea"
    raw_dir.mkdir(parents=True)
    (raw_dir / "midea_2025.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
    app.state.settings = replace(app_module.settings, data_dir=tmp_path)
    app.state.repository = FakeReports()

    listing = client.get("/api/v1/documents")
    assert listing.status_code == 200
    assert listing.json()[0]["report_year"] == 2025

    pdf = client.get("/api/v1/documents/000333-2025-annual/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
