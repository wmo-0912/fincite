import json

import pytest

from fincite.ingestion.manifest import ManifestError, ReportManifest


def _payload() -> dict:
    return {
        "company": {"code": "000333", "name": "美的集团", "exchange": "SZSE"},
        "dataset_version": "test-v1",
        "reports": [
            {
                "report_year": year,
                "title": f"美的集团:{year}年年度报告",
                "source_name": "test",
                "source_url": f"https://example.com/{year}.pdf",
                "disclosure_id": f"AN{year}",
                "retrieved_at": "2026-12-06T00:00:00+08:00",
                "file_name": f"midea_{year}.pdf",
                "is_full_report": True,
            }
            for year in (2022, 2023, 2024, 2025)
        ],
    }


def test_manifest_requires_four_expected_years(tmp_path) -> None:
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(_payload(), ensure_ascii=False), encoding="utf-8")
    manifest = ReportManifest.load(path)
    assert [report.report_year for report in manifest.reports] == [2022, 2023, 2024, 2025]


def test_manifest_rejects_abstract_and_path_traversal(tmp_path) -> None:
    payload = _payload()
    payload["reports"][0]["is_full_report"] = False
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ManifestError):
        ReportManifest.load(path)

    payload = _payload()
    payload["reports"][0]["file_name"] = "../report.pdf"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ManifestError):
        ReportManifest.load(path)
