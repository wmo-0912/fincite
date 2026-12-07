"""Generate verified revenue-growth contribution questions."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

from fincite.calculation.service import delta, share
from fincite.config import get_settings
from fincite.query.parser import METRIC_LABELS
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    metric_years = {
        "domestic_revenue": (2022, 2023, 2024, 2025),
        "overseas_revenue": (2022, 2023, 2024, 2025),
        "smart_home_revenue": (2024, 2025),
        "commercial_industrial_revenue": (2024, 2025),
        "hvac_revenue": (2022, 2023),
        "consumer_appliance_revenue": (2022, 2023),
        "legacy_robotics_revenue": (2022, 2023),
    }
    records = []
    for metric_key, years in metric_years.items():
        component_rows = repository.load_metrics(
            metric_key=metric_key,
            years=set(years),
        )
        component_by_year = {
            int(row["report_year"]): row for row in component_rows
        }
        revenue_rows = repository.load_metrics(
            metric_key="revenue",
            years=set(years),
        )
        revenue_by_year = {
            int(row["report_year"]): row for row in revenue_rows
        }
        for previous_year, current_year in zip(years, years[1:], strict=False):
            previous_component = component_by_year.get(previous_year)
            current_component = component_by_year.get(current_year)
            previous_revenue = revenue_by_year.get(previous_year)
            if not (previous_component and current_component and previous_revenue):
                continue
            increment = delta(
                Decimal(str(current_component["value_decimal"])),
                Decimal(str(previous_component["value_decimal"])),
            )
            result = share(
                increment.result,
                Decimal(str(previous_revenue["value_decimal"])),
            )
            display = (
                f"{(result.result * Decimal(100)).quantize(Decimal('0.01'))}"
                "个百分点"
            )
            records.append(
                {
                    "id": f"{metric_key}-contribution-{current_year}",
                    "split": "test",
                    "type": "growth_contribution",
                    "question": (
                        f"{current_year}年{METRIC_LABELS[metric_key]}对"
                        "营业收入增长贡献多少？"
                    ),
                    "years": [current_year],
                    "answerable": True,
                    "must_refuse": False,
                    "expected_display": display,
                    "required_pages": [
                        {
                            "year": current_year,
                            "pdf_page": int(current_component["pdf_page"]),
                        },
                        {
                            "year": previous_year,
                            "pdf_page": int(previous_component["pdf_page"]),
                        },
                        {
                            "year": previous_year,
                            "pdf_page": int(previous_revenue["pdf_page"]),
                        },
                    ],
                    "review_status": "derived_from_verified_metrics",
                }
            )

    output = Path("evals/gold/contribution-v1.jsonl")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
