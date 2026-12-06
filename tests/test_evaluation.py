from fincite.evaluation.scoring import score_record, summarize


def test_score_and_summarize_metric_and_refusal() -> None:
    metric_gold = {
        "id": "m1",
        "type": "single_year_metric",
        "required_pages": [{"year": 2025, "pdf_page": 9}],
        "expected_display": "4564.52亿元",
        "must_refuse": False,
    }
    metric_result = {
        "answer": "2025年营业收入为4564.52亿元 [E1]",
        "sources": [{"year": 2025, "pdf_page": 9, "chunk_id": "c1"}],
        "refused": False,
        "status": "answered",
        "latency_ms": 20,
    }
    refusal_gold = {
        "id": "r1",
        "type": "out_of_scope_company",
        "required_pages": [],
        "expected_display": [],
        "must_refuse": True,
    }
    refusal_result = {
        "answer": "当前资料库仅包含美的集团",
        "sources": [],
        "refused": True,
        "status": "refused",
        "latency_ms": 5,
    }
    results = [
        score_record(metric_gold, metric_result),
        score_record(refusal_gold, refusal_result),
    ]
    summary = summarize(results)
    assert summary["any_hit_at_5"]["value"] == 1.0
    assert summary["answer_match"]["value"] == 1.0
    assert summary["refusal_accuracy"]["value"] == 1.0


def test_expected_any_and_expected_all_are_supported() -> None:
    gold = {
        "id": "t1",
        "type": "text",
        "required_pages": [{"year": 2025, "pdf_page": 9}],
        "expected_all": ["A", "B"],
        "expected_any": ["unused"],
        "must_refuse": False,
    }
    result = {
        "answer": "A and B",
        "sources": [{"year": 2025, "pdf_page": 9, "chunk_id": "c1"}],
        "refused": False,
        "status": "answered",
        "latency_ms": 1,
    }
    assert score_record(gold, result)["answer_match"] is True
