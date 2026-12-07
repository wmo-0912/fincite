"""Build a de-duplicated single-fact evaluation set from verified metrics."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fincite.config import get_settings
from fincite.query.parser import METRIC_LABELS
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def _read(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    records: list[dict] = []
    for row in repository.load_all_metrics():
        metric_key = str(row["metric_key"])
        year = int(row["report_year"])
        label = METRIC_LABELS.get(metric_key, metric_key)
        records.append(
            {
                "id": f"fact-{metric_key}-{year}",
                "split": "dev",
                "type": "single_fact_metric",
                "question": f"{year}年美的集团{label}是多少？",
                "years": [year],
                "answerable": True,
                "must_refuse": False,
                "expected_display": str(row["display_value"]),
                "required_pages": [
                    {"year": year, "pdf_page": int(row["pdf_page"])}
                ],
                "review_status": "metric_table_extracted",
            }
        )
    records.extend(_read(Path("evals/gold/text-v1.jsonl")))
    records.extend(_read(Path("evals/gold/refusal-v1.jsonl")))
    if len({record["id"] for record in records}) != len(records):
        raise ValueError("independent dataset contains duplicate IDs")
    output = Path("evals/gold/independent-v1.jsonl")
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
