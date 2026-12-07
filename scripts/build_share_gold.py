"""Generate verified revenue-component share questions."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

from fincite.calculation.service import share
from fincite.config import get_settings
from fincite.query.parser import METRIC_LABELS
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    records: list[dict] = []
    for metric_key in ("domestic_revenue", "smart_home_revenue"):
        component_rows = repository.load_metrics(
            metric_key=metric_key,
            years=set(settings.report_years),
        )
        for component in component_rows:
            year = int(component["report_year"])
            revenue_rows = repository.load_metrics(
                metric_key="revenue",
                years={year},
            )
            if not revenue_rows:
                continue
            revenue = revenue_rows[0]
            result = share(
                Decimal(str(component["value_decimal"])),
                Decimal(str(revenue["value_decimal"])),
            )
            records.append(
                {
                    "id": f"{metric_key}-share-{year}",
                    "split": "test",
                    "type": "component_share",
                    "question": (
                        f"{year}年{METRIC_LABELS[metric_key]}"
                        "占营业收入比例是多少？"
                    ),
                    "years": [year],
                    "answerable": True,
                    "must_refuse": False,
                    "expected_display": result.display,
                    "required_pages": [
                        {
                            "year": year,
                            "pdf_page": int(component["pdf_page"]),
                        },
                        {
                            "year": year,
                            "pdf_page": int(revenue["pdf_page"]),
                        },
                    ],
                    "review_status": "derived_from_verified_metrics",
                }
            )

    output = Path("evals/gold/share-v1.jsonl")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
