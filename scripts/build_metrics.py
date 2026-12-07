"""Extract core metrics from MySQL pages and persist them with evidence."""

from __future__ import annotations

import sys

from fincite.config import get_settings
from fincite.metrics.extractor import (
    MetricExtractionError,
    extract_dividend_metric,
    extract_primary_metrics,
    extract_product_metrics,
    extract_region_metrics,
    extract_roe_metric,
)
from fincite.storage.mysql import DatabaseError, MySQLDatabase, ReportRepository


def main() -> int:
    settings = get_settings()
    repository = ReportRepository(MySQLDatabase(settings))
    pages = repository.load_pages()
    chunks = repository.load_chunks()
    by_page: dict[tuple[str, int], list[dict]] = {}
    for chunk in chunks:
        by_page.setdefault((chunk["document_id"], int(chunk["pdf_page"])), []).append(chunk)

    metrics = []
    for page in pages:
        try:
            extracted = extract_primary_metrics(
                document_id=page["document_id"],
                report_year=int(page["report_year"]),
                pdf_page=int(page["pdf_page"]),
                page_text=page["text"],
                page_chunks=by_page.get((page["document_id"], int(page["pdf_page"])), []),
            )
        except MetricExtractionError:
            continue
        metrics.extend(metric.as_row() for metric in extracted)

    for year in settings.report_years:
        if any(
            row["report_year"] == year and row["metric_key"] == "weighted_roe"
            for row in metrics
        ):
            continue
        for page in (item for item in pages if int(item["report_year"]) == year):
            try:
                metric = extract_roe_metric(
                    document_id=page["document_id"],
                    report_year=year,
                    pdf_page=int(page["pdf_page"]),
                    page_text=page["text"],
                    page_chunks=by_page.get(
                        (page["document_id"], int(page["pdf_page"])), []
                    ),
                )
            except MetricExtractionError:
                continue
            metrics.append(metric.as_row())
            break

    for year in settings.report_years:
        region_keys = {"domestic_revenue", "overseas_revenue"}
        present = {
            row["metric_key"]
            for row in metrics
            if row["report_year"] == year
        }
        if region_keys.issubset(present):
            continue
        for page in (item for item in pages if int(item["report_year"]) == year):
            try:
                extracted = extract_region_metrics(
                    document_id=page["document_id"],
                    report_year=year,
                    pdf_page=int(page["pdf_page"]),
                    page_text=page["text"],
                    page_chunks=by_page.get(
                        (page["document_id"], int(page["pdf_page"])), []
                    ),
                )
            except MetricExtractionError:
                continue
            metrics.extend(metric.as_row() for metric in extracted)
            break

    for year in settings.report_years:
        product_keys = (
            {"hvac_revenue", "consumer_appliance_revenue", "legacy_robotics_revenue"}
            if year <= 2023
            else {"smart_home_revenue", "commercial_industrial_revenue"}
        )
        present = {
            row["metric_key"]
            for row in metrics
            if row["report_year"] == year
        }
        if product_keys.issubset(present):
            continue
        for page in (item for item in pages if int(item["report_year"]) == year):
            try:
                extracted = extract_product_metrics(
                    document_id=page["document_id"],
                    report_year=year,
                    pdf_page=int(page["pdf_page"]),
                    page_text=page["text"],
                    page_chunks=by_page.get(
                        (page["document_id"], int(page["pdf_page"])), []
                    ),
                )
            except MetricExtractionError:
                continue
            metrics.extend(metric.as_row() for metric in extracted)
            break

    for year in settings.report_years:
        if any(
            row["report_year"] == year
            and row["metric_key"] == "dividend_per_10_shares"
            for row in metrics
        ):
            continue
        for page in (item for item in pages if int(item["report_year"]) == year):
            try:
                metric = extract_dividend_metric(
                    document_id=page["document_id"],
                    report_year=year,
                    pdf_page=int(page["pdf_page"]),
                    page_text=page["text"],
                    page_chunks=by_page.get(
                        (page["document_id"], int(page["pdf_page"])), []
                    ),
                )
            except MetricExtractionError:
                continue
            metrics.append(metric.as_row())
            break

    expected_years = set(settings.report_years)
    actual_years = {int(row["report_year"]) for row in metrics}
    if actual_years != expected_years:
        missing = sorted(expected_years - actual_years)
        raise DatabaseError(f"metric extraction missing years: {missing}")
    repository.replace_metrics(metrics)
    print(f"persisted {len(metrics)} metrics across {sorted(actual_years)}")
    for row in metrics:
        print(
            row["report_year"],
            row["metric_key"],
            row["display_value"],
            f"P{row['pdf_page']}",
            row["chunk_id"],
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
