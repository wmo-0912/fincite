"""Run one real Qwen-platform question against the local MySQL evidence base."""

from __future__ import annotations

import argparse
import json

from fastapi.testclient import TestClient

from fincite.api.app import app
from fincite.config import get_settings
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--question",
        default="2024年年报如何描述研发投入的变化？",
    )
    args = parser.parse_args()

    settings = get_settings()
    app.state.settings = settings
    app.state.repository = ReportRepository(MySQLDatabase(settings))
    app.state.lexical_index = None
    app.state.hybrid_index = None
    app.state.chunks = None
    app.state.index_manifest = None
    app.state.model_gateway = None
    client = TestClient(app)
    response = client.post(
        "/api/v1/ask",
        json={"question": args.question, "years": [2024]},
    )
    print("STATUS", response.status_code)
    print(json.dumps(response.json(), ensure_ascii=False, indent=2))
    return 0 if response.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
