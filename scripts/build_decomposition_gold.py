"""Generate verified multi-business revenue-growth decomposition questions."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

from fincite.calculation.service import delta, share, yoy
from fincite.config import get_settings
from fincite.storage.mysql import MySQLDatabase, ReportRepository


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    cohorts = {
        2023: (
            "hvac_revenue",
            "consumer_appliance_revenue",
            "legacy_robotics_revenue",
        ),
        2025: (
            "smart_home_revenue",
            "commercial_industrial_revenue",
        ),
    }
    records = []
    for current_year, component_keys in cohorts.items():
        previous_year = current_year - 1
        revenue_rows = {
            int(row["report_year"]): row
            for row in repository.load_metrics(
                metric_key="revenue",
                years={previous_year, current_year},
            )
        }
        previous_revenue = revenue_rows[previous_year]
        current_revenue = revenue_rows[current_year]
        growth = yoy(
            Decimal(str(current_revenue["value_decimal"])),
            Decimal(str(previous_revenue["value_decimal"])),
        )
        growth_pp = growth.result * Decimal(100)
        expected = []
        required_pages = {
            (previous_year, int(previous_revenue["pdf_page"])),
            (current_year, int(current_revenue["pdf_page"])),
        }
        contribution_sum = Decimal(0)
        for key in component_keys:
            rows = {
                int(row["report_year"]): row
                for row in repository.load_metrics(
                    metric_key=key,
                    years={previous_year, current_year},
                )
            }
            previous = rows[previous_year]
            current = rows[current_year]
            increment = delta(
                Decimal(str(current["value_decimal"])),
                Decimal(str(previous["value_decimal"])),
            )
            contribution = share(
                increment.result,
                Decimal(str(previous_revenue["value_decimal"])),
            )
            contribution_pp = contribution.result * Decimal(100)
            contribution_sum += contribution_pp
            expected.append(
                f"{contribution_pp.quantize(Decimal('0.01'))}个百分点"
            )
            required_pages.add((current_year, int(current["pdf_page"])))
            required_pages.add((previous_year, int(previous["pdf_page"])))
        residual = growth_pp - contribution_sum
        expected.append(f"{residual.quantize(Decimal('0.01'))}个百分点")
        records.append(
            {
                "id": f"decomposition-{current_year}",
                "split": "test",
                "type": "growth_decomposition",
                "question": (
                    f"{current_year}年各业务对营业收入增长贡献分别是多少？"
                ),
                "years": [current_year],
                "answerable": True,
                "must_refuse": False,
                "expected_all": expected,
                "required_pages": [
                    {"year": year, "pdf_page": page}
                    for year, page in sorted(required_pages)
                ],
                "review_status": "derived_from_verified_metrics",
            }
        )

    output = Path("evals/gold/decomposition-v1.jsonl")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
