"""Generate reproducible metric and refusal seed questions from MySQL."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fincite.config import get_settings
from fincite.query.parser import METRIC_LABELS
from fincite.storage.mysql import MySQLDatabase, ReportRepository

METRIC_KEYS = (
    "revenue",
    "net_profit_parent",
    "net_profit_deducted",
    "operating_cash_flow",
    "basic_eps",
    "weighted_roe",
)


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    output = Path("evals/gold/metrics-v1.jsonl")
    output.parent.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []

    for metric_key in METRIC_KEYS:
        rows = repository.load_metrics(
            metric_key=metric_key,
            years=set(settings.report_years),
        )
        label = METRIC_LABELS[metric_key]
        for row in rows:
            records.append(
                {
                    "id": (
                        f"{metric_key}-{int(row['report_year'])}"
                    ),
                    "split": "dev",
                    "type": "single_year_metric",
                    "question": (
                        f"{int(row['report_year'])}年美的集团{label}是多少？"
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
                "split": "dev",
                "type": "cross_year_metric",
                "question": (
                    f"比较2022—2025年美的集团{label}，并说明同比变化。"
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

    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} metric questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
