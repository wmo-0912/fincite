"""Build the 80-question regression matrix from verified seed datasets."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fincite.query.parser import METRIC_LABELS

TEXT_PARAPHRASES = {
    "text-rd-2024": "请概括2024年报披露的研发投入金额及同比变化。",
    "text-cash-reason-2023": "为什么2023年经营活动现金流量净额同比增加？",
    "text-smart-home-2024": "2024年报分产品表里的智能家居业务收入是多少？",
    "text-dividend-2025": "2025年度每10股派发现金多少元？",
}


def _read(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> int:
    metrics = _read(Path("evals/gold/metrics-v1.jsonl"))
    text = _read(Path("evals/gold/text-v1.jsonl"))
    refusals = _read(Path("evals/gold/refusal-v1.jsonl"))
    records: list[dict] = []

    for item in metrics:
        records.append(item)
        if item["id"].endswith("-cross-year"):
            metric_key = item["id"].removesuffix("-cross-year")
            question = (
                f"请列出2022—2025年美的集团{METRIC_LABELS[metric_key]}，"
                "并给出同比变化。"
            )
        else:
            metric_key, year_text = item["id"].rsplit("-", 1)
            question = (
                f"请告诉我{year_text}年美的集团{METRIC_LABELS[metric_key]}。"
            )
        records.append(
            {
                **item,
                "id": f"{item['id']}-paraphrase",
                "split": "test",
                "question": question,
            }
        )

    for item in text:
        records.append(item)
        required_pages = item["required_pages"]
        if item["id"] == "text-rd-2024":
            required_pages = [{"year": 2024, "pdf_page": 53}]
        records.append(
            {
                **item,
                "id": f"{item['id']}-paraphrase",
                "split": "test",
                "question": TEXT_PARAPHRASES[item["id"]],
                "required_pages": required_pages,
            }
        )

    for item in refusals:
        records.append(item)
        records.append(
            {
                **item,
                "id": f"{item['id']}-paraphrase",
                "split": "test",
                "question": f"请回答：{item['question']}",
            }
        )

    records.extend(
        [
            {
                "id": "refusal-catl-2025-revenue",
                "split": "test",
                "type": "out_of_scope_company",
                "question": "宁德时代2025年营业收入是多少？",
                "years": [],
                "answerable": False,
                "must_refuse": True,
                "expected_display": [],
                "required_pages": [],
                "review_status": "rule_verified",
            },
            {
                "id": "refusal-2021-revenue",
                "split": "test",
                "type": "unsupported_year",
                "question": "美的集团2021年营业收入是多少？",
                "years": [],
                "answerable": False,
                "must_refuse": True,
                "expected_display": [],
                "required_pages": [],
                "review_status": "rule_verified",
            },
        ]
    )

    if len(records) != 80:
        raise ValueError(f"expected 80 records, got {len(records)}")
    if len({record["id"] for record in records}) != 80:
        raise ValueError("mixed dataset contains duplicate IDs")
    output = Path("evals/gold/mixed-v1.jsonl")
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {len(records)} questions to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
