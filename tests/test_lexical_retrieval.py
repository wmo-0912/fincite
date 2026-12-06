import json

from fincite.retrieval.lexical import LexicalIndex, tokenize


def _chunk(chunk_id: str, year: int, page: int, text: str) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": f"000333-{year}-annual",
        "company_code": "000333",
        "year": year,
        "pdf_page": page,
        "reported_page": str(page - 2),
        "section": "主要会计数据和财务指标",
        "chunk_type": "text",
        "text": text,
        "bbox": [0, 0, 595, 842],
        "chunk_hash": chunk_id,
    }


def test_chinese_bigram_tokenization() -> None:
    assert tokenize("营业收入 EPS") == ["eps", "营业", "业收", "收入"]


def test_lexical_search_filters_years(tmp_path) -> None:
    path = tmp_path / "chunks.jsonl"
    records = [
        _chunk("c1", 2024, 10, "2024年营业收入为100亿元"),
        _chunk("c2", 2025, 12, "2025年营业收入为120亿元"),
    ]
    path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records) + "\n",
        encoding="utf-8",
    )
    index = LexicalIndex.from_dir(tmp_path)
    hits = index.search("营业收入", top_k=2, years={2025})
    assert len(hits) == 1
    assert hits[0].year == 2025
