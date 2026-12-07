"""Generate verified domestic/overseas revenue evaluation questions."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fincite.config import get_settings
from fincite.query.parser import METRIC_LABELS
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    records: list[dict] = []
    for metric_key in ("domestic_revenue", "overseas_revenue"):
        rows = repository.load_metrics(
            metric_key=metric_key,
            years=set(settings.report_years),
        )
        for row in rows:
            records.append(
                {
                    "id": f"{metric_key}-{int(row['report_year'])}",
                    "split": "dev",
                    "type": "single_year_region",
                    "question": (
                        f"{int(row['report_year'])}年美的集团"
                        f"{METRIC_LABELS[metric_key]}是多少？"
                    ),
                    "years": [int(row["report_year"])],
                    "answerable": True,
                    "must_refuse": False,
                    "expected_display": str(row["display_value"]),
                    "required_pages": [
                        {
                            "year": int(row["report_year"]),
                            "pdf_page": int(row["pdf_page"]),
                        }
                    ],
                    "review_status": "metric_table_extracted",
                }
            )
        records.append(
            {
                "id": f"{metric_key}-cross-year",
                "split": "test",
                "type": "cross_year_region",
                "question": (
                    f"比较2022—2025年美的集团"
                    f"{METRIC_LABELS[metric_key]}，并说明同比变化。"
                ),
                "years": list(settings.report_years),
                "answerable": True,
                "must_refuse": False,
                "expected_display": [str(row["display_value"]) for row in rows],
                "required_pages": [
                    {
                        "year": int(row["report_year"]),
                        "pdf_page": int(row["pdf_page"]),
                    }
                    for row in rows
                ],
                "review_status": "metric_table_extracted",
            }
        )

    output = Path("evals/gold/regional-v1.jsonl")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
