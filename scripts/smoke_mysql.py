"""Smoke-test MySQL-backed readiness and evidence search."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from fincite.api.app import app
from fincite.config import get_settings
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    app.state.settings = settings
    app.state.repository = repository
    app.state.lexical_index = None
    app.state.chunks = None
    app.state.index_manifest = None

    client = TestClient(app)
    ready = client.get("/api/v1/ready")
    print("READY", json.dumps(ready.json(), ensure_ascii=False))
    response = client.post(
        "/api/v1/search",
        json={"query": "2024年研发投入", "years": [2024], "top_k": 3},
    )
    print("SEARCH_STATUS", response.status_code)
    for item in response.json().get("results", []):
        print(
            item["evidence_id"],
            item["year"],
            f"PDF p.{item['pdf_page']}",
            item["section"],
            item["snippet"][:120].replace("\n", " "),
        )
    metrics = client.post(
        "/api/v1/metrics/query",
        json={"metric": "revenue", "years": [2022, 2023, 2024, 2025]},
    )
    print("METRICS_STATUS", metrics.status_code)
    for point in metrics.json().get("points", []):
        print(point["year"], point["display"], point["source_label"], point["evidence_id"])
    for calculation in metrics.json().get("calculations", []):
        print("YOY", calculation["display"], calculation["evidence_ids"])
    ask = client.post(
        "/api/v1/ask",
        json={"question": "2025年营业收入是多少", "years": [2025]},
    )
    print("ASK_STATUS", ask.status_code)
    print("ASK", json.dumps(ask.json(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
