"""Validated report manifests for attributable annual-report ingestion."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class ManifestError(ValueError):
    """Raised when report provenance or scope is invalid."""


@dataclass(frozen=True, slots=True)
class ReportSource:
    report_year: int
    title: str
    source_name: str
    source_url: str
    disclosure_id: str
    retrieved_at: str
    file_name: str
    is_full_report: bool
    source_note: str = ""
    expected_sha256: str | None = None
    expected_page_count: int | None = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> ReportSource:
        try:
            source = cls(
                report_year=int(value["report_year"]),
                title=str(value["title"]),
                source_name=str(value["source_name"]),
                source_url=str(value["source_url"]),
                disclosure_id=str(value["disclosure_id"]),
                retrieved_at=str(value["retrieved_at"]),
                file_name=str(value["file_name"]),
                is_full_report=bool(value["is_full_report"]),
                source_note=str(value.get("source_note", "")),
                expected_sha256=value.get("expected_sha256") or None,
                expected_page_count=(
                    int(value["expected_page_count"])
                    if value.get("expected_page_count") is not None
                    else None
                ),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ManifestError(f"invalid report entry: {value!r}") from exc
        source.validate()
        return source

    def validate(self) -> None:
        if self.report_year < 2000 or self.report_year > 2100:
            raise ManifestError(f"invalid report year: {self.report_year}")
        if not self.is_full_report:
            raise ManifestError(f"{self.report_year} report must be the full report")
        parsed = urlparse(self.source_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ManifestError(f"invalid source URL for {self.report_year}")
        if Path(self.file_name).name != self.file_name:
            raise ManifestError("file_name must not contain directory components")
        if not self.file_name.lower().endswith(".pdf"):
            raise ManifestError("report file_name must end with .pdf")


@dataclass(frozen=True, slots=True)
class ReportManifest:
    company_code: str
    company_name: str
    exchange: str
    dataset_version: str
    reports: tuple[ReportSource, ...]

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        expected_years: tuple[int, ...] = (2022, 2023, 2024, 2025),
    ) -> ReportManifest:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ManifestError(f"cannot read manifest: {path}") from exc
        company = payload.get("company") or {}
        try:
            manifest = cls(
                company_code=str(company["code"]),
                company_name=str(company["name"]),
                exchange=str(company["exchange"]),
                dataset_version=str(payload["dataset_version"]),
                reports=tuple(
                    ReportSource.from_dict(item) for item in payload.get("reports", [])
                ),
            )
        except (KeyError, TypeError) as exc:
            raise ManifestError("manifest is missing company or dataset fields") from exc
        manifest.validate(expected_years=expected_years)
        return manifest

    def validate(self, *, expected_years: tuple[int, ...]) -> None:
        if self.company_code != "000333":
            raise ManifestError("MVP only supports Midea Group (000333)")
        actual = tuple(sorted(report.report_year for report in self.reports))
        if actual != tuple(sorted(expected_years)):
            raise ManifestError(
                f"manifest years must be {tuple(sorted(expected_years))}, got {actual}"
            )
        if len({report.file_name for report in self.reports}) != len(self.reports):
            raise ManifestError("report file names must be unique")

    def get(self, year: int) -> ReportSource:
        for report in self.reports:
            if report.report_year == year:
                return report
        raise ManifestError(f"report year not found: {year}")
