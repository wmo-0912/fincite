"""Generate product-category evaluation questions with explicit old/new cohorts."""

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
    groups = {
        "hvac_revenue": (2022, 2023),
        "consumer_appliance_revenue": (2022, 2023),
        "legacy_robotics_revenue": (2022, 2023),
        "smart_home_revenue": (2024, 2025),
        "commercial_industrial_revenue": (2024, 2025),
    }
    records: list[dict] = []
    for metric_key, years in groups.items():
        rows = []
        for year in years:
            rows.extend(
                repository.load_metrics(metric_key=metric_key, years={year})
            )
        label = METRIC_LABELS[metric_key]
        for row in rows:
            records.append(
                {
                    "id": f"{metric_key}-{int(row['report_year'])}",
                    "split": "dev",
                    "type": "single_year_product",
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
                "id": f"{metric_key}-cohort-comparison",
                "split": "test",
                "type": "product_cohort_comparison",
                "question": (
                    f"比较{years[0]}—{years[1]}年美的集团{label}，"
                    "并说明同比变化。"
                ),
                "years": list(years),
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

    output = Path("evals/gold/product-v1.jsonl")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
