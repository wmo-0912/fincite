from fincite.ingestion.page_metadata import detect_reported_page, detect_section


def test_detects_printed_page_from_boundary_line() -> None:
    assert detect_reported_page("- 12 -\n正文\n- 13 -") == "13"
    assert detect_reported_page("正文\n- 12 -") == "12"
    assert detect_reported_page("12 / 500\n正文") == "12"


def test_section_detection_uses_heading() -> None:
    assert detect_section("第三节 管理层讨论与分析\n正文") == "管理层讨论与分析"
    assert detect_section("普通正文") is None
