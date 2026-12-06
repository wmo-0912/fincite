from fincite.ingestion.chunker import PageText, chunk_page


def test_chunks_never_cross_page_and_have_deterministic_ids() -> None:
    page = PageText(
        document_id="000333-2025-annual",
        company_code="000333",
        year=2025,
        pdf_page=12,
        text="第一段。" * 220,
    )
    chunks = chunk_page(page, max_chars=180, overlap=30)
    assert len(chunks) > 1
    assert {chunk.pdf_page for chunk in chunks} == {12}
    assert all(len(chunk.text) <= 180 for chunk in chunks)
    assert chunks == chunk_page(page, max_chars=180, overlap=30)


def test_page_footer_is_trimmed_but_financial_row_is_preserved() -> None:
    page = PageText(
        document_id="000333-2024-annual",
        company_code="000333",
        year=2024,
        pdf_page=8,
        text="- 6 -\n基本每股收益（元/股） 1.23\n合计 100\n- 8 -",
    )
    [chunk] = chunk_page(page)
    assert chunk.text == "基本每股收益（元/股） 1.23\n合计 100"


def test_empty_page_has_no_chunks() -> None:
    page = PageText(
        document_id="000333-2023-annual",
        company_code="000333",
        year=2023,
        pdf_page=1,
        text="- 1 -",
    )
    assert chunk_page(page) == []
