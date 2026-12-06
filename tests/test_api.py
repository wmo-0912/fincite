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
