"""Run the local question set through the real FinCite API and save scores."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from fincite.api.app import app
from fincite.config import get_settings
from fincite.evaluation.scoring import score_record, summarize
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("datasets", nargs="+", type=Path)
    parser.add_argument("--name", default="metrics-seed")
    parser.add_argument("--exclude-types", nargs="*", default=[])
    args = parser.parse_args()

    gold = []
    for path in args.datasets:
        with path.open(encoding="utf-8") as handle:
            gold.extend(json.loads(line) for line in handle if line.strip())
    if args.exclude_types:
        excluded = set(args.exclude_types)
        gold = [item for item in gold if item["type"] not in excluded]

    settings = get_settings()
    app.state.settings = settings
    app.state.repository = ReportRepository(MySQLDatabase(settings))
    app.state.lexical_index = None
    app.state.hybrid_index = None
    app.state.chunks = None
    app.state.index_manifest = None
    app.state.model_gateway = None
    client = TestClient(app)

    results = []
    for item in gold:
        response = client.post(
            "/api/v1/ask",
            json={"question": item["question"], "years": item["years"] or None},
        )
        if response.status_code != 200:
            results.append(
                {
                    "question_id": item["id"],
                    "type": item["type"],
                    "error": response.text,
                    "status": "error",
                    "must_refuse": item["must_refuse"],
                    "refused": False,
                    "latency_ms": 0,
                }
            )
            continue
        results.append(score_record(item, response.json()))

    summary = summarize([item for item in results if "error" not in item])
    git_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        text=True,
    ).strip()
    report = {
        "name": args.name,
        "created_at": datetime.now(UTC).isoformat(),
        "git_sha": git_sha,
        "primary_model": settings.qwen_primary_model,
        "fallback_model": settings.qwen_fallback_model,
        "dataset_files": [str(path) for path in args.datasets],
        "summary": summary,
        "errors": [item for item in results if "error" in item],
        "results": results,
    }
    output = Path("evals/results") / f"{args.name}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {output}")
    return 0 if not report["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
