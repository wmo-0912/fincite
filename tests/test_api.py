from dataclasses import replace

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
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "not_ready"
    assert "index manifest is missing" in response.json()["reasons"]


def test_ready_marks_lexical_only_index_as_degraded(tmp_path) -> None:
    from fincite.api import app as app_module

    index_dir = tmp_path / "index"
    index_dir.mkdir()
    (index_dir / "manifest.json").write_text(
        """
        {
          "engine": "bm25",
          "dense": false,
          "years": [2022, 2023, 2024, 2025],
          "chunks": 10,
          "malformed_chunks": 0
        }
        """,
        encoding="utf-8",
    )
    app.state.settings = replace(app_module.settings, data_dir=tmp_path)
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
    assert response.json()["display"] == "15.5%"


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
    response = client.post(
        "/api/v1/search",
        json={"query": "2025年营业收入", "years": [2025], "top_k": 3},
    )
    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["evidence_id"] == "E1"
    assert result["pdf_page"] == 12
