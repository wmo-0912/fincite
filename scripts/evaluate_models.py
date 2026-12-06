"""Compare configured Qwen-platform models on the same evidence questions."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from fincite.api.app import app
from fincite.config import get_settings
from fincite.evaluation.scoring import score_record, summarize
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument(
        "--models",
        nargs="+",
        default=["qwen3.8-max", "deepseek-v4.1-flash"],
    )
    parser.add_argument("--name", default="text-model-comparison-v1")
    args = parser.parse_args()

    gold = [
        json.loads(line)
        for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    base = get_settings()
    app.state.repository = ReportRepository(MySQLDatabase(base))
    app.state.lexical_index = None
    app.state.hybrid_index = None
    app.state.chunks = None
    app.state.index_manifest = None
    client = TestClient(app)

    model_reports = []
    for model in args.models:
        app.state.settings = replace(
            base,
            qwen_primary_model=model,
            qwen_fallback_model=model,
        )
        app.state.model_gateway = None
        scored = []
        outputs = []
        for item in gold:
            response = client.post(
                "/api/v1/ask",
                json={"question": item["question"], "years": item["years"]},
            )
            if response.status_code != 200:
                outputs.append(
                    {
                        "question_id": item["id"],
                        "status": "error",
                        "error": response.text,
                    }
                )
                continue
            data = response.json()
            outputs.append({"question_id": item["id"], **data})
            scored.append(score_record(item, data))
        model_reports.append(
            {
                "model": model,
                "summary": summarize(scored),
                "results": scored,
                "outputs": outputs,
            }
        )

    report = {
        "name": args.name,
        "created_at": datetime.now(UTC).isoformat(),
        "git_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            text=True,
        ).strip(),
        "dataset": str(args.dataset),
        "models": model_reports,
    }
    output = Path("evals/results") / f"{args.name}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    for model_report in model_reports:
        print(json.dumps(model_report["summary"], ensure_ascii=False, indent=2))
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
