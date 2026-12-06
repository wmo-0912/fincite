from pathlib import Path

from pypdf import PdfWriter

from fincite.ingestion.pdf import extract_pdf, sha256_file


def test_pdf_extraction_keeps_physical_page_numbers(tmp_path) -> None:
    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.add_blank_page(width=595, height=842)
    with path.open("wb") as handle:
        writer.write(handle)

    result = extract_pdf(path)
    assert result.page_count == 2
    assert [page.pdf_page for page in result.pages] == [1, 2]
    assert result.blank_pages == (1, 2)
    assert result.total_chars == 0
    assert result.sha256 == sha256_file(Path(path))
