"""Pure scoring functions for reproducible answer evaluation."""

from __future__ import annotations

from typing import Any


def score_record(gold: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    sources = result.get("sources") or []
    actual_pages = {
        (int(source["year"]), int(source["pdf_page"]))
        for source in sources
    }
    required_pages = {
        (int(item["year"]), int(item["pdf_page"]))
        for item in gold.get("required_pages", [])
    }
    page_hits = actual_pages & required_pages
    expected_display = gold.get("expected_display")
    if isinstance(expected_display, str):
        expected_values = [expected_display]
    else:
        expected_values = expected_display or []
    expected_all = list(gold.get("expected_all") or [])
    expected_any = list(gold.get("expected_any") or [])
    answer = str(result.get("answer") or "")
    refused = bool(result.get("refused"))
    if expected_all:
        answer_match = all(value in answer for value in expected_all)
    elif expected_any:
        answer_match = any(value in answer for value in expected_any)
    elif expected_values:
        answer_match = all(value in answer for value in expected_values)
    else:
        answer_match = None
    citation_validity = all(
        source.get("chunk_id") and source.get("pdf_page")
        for source in sources
    )
    must_refuse = bool(gold.get("must_refuse"))
    return {
        "question_id": gold["id"],
        "type": gold["type"],
        "page_any_hit": bool(page_hits) if required_pages else None,
        "page_all_hit": required_pages.issubset(actual_pages) if required_pages else None,
        "actual_pages": sorted([list(item) for item in actual_pages]),
        "required_pages": sorted([list(item) for item in required_pages]),
        "required_page_count": len(required_pages),
        "hit_page_count": len(page_hits),
        "answer_match": answer_match,
        "answer": answer,
        "expected_display": expected_values,
        "expected_all": expected_all,
        "expected_any": expected_any,
        "citation_count": len(sources),
        "citation_validity": citation_validity,
        "must_refuse": must_refuse,
        "refused": refused,
        "refusal_correct": refused if must_refuse else None,
        "over_answer": (not refused) if must_refuse else None,
        "status": result.get("status"),
        "latency_ms": int(result.get("latency_ms") or 0),
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    answerable = [item for item in results if item["page_any_hit"] is not None]
    refused_items = [item for item in results if item["must_refuse"]]
    return {
        "questions": len(results),
        "answerable_questions": len(answerable),
        "any_hit_at_5": _ratio(
            sum(bool(item["page_any_hit"]) for item in answerable),
            len(answerable),
        ),
        "all_gold_at_5": _ratio(
            sum(bool(item["page_all_hit"]) for item in answerable),
            len(answerable),
        ),
        "answer_match": _ratio(
            sum(item["answer_match"] is True for item in answerable),
            sum(item["answer_match"] is not None for item in answerable),
        ),
        "citation_validity": _ratio(
            sum(item["citation_validity"] for item in results),
            len(results),
        ),
        "refusal_accuracy": _ratio(
            sum(bool(item["refusal_correct"]) for item in refused_items),
            len(refused_items),
        ),
        "over_answer_rate": _ratio(
            sum(bool(item["over_answer"]) for item in refused_items),
            len(refused_items),
        ),
        "mean_latency_ms": (
            round(sum(item["latency_ms"] for item in results) / len(results), 2)
            if results
            else 0
        ),
    }


def _ratio(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": round(numerator / denominator, 4) if denominator else None,
    }
