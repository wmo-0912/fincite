from decimal import Decimal

from fincite.metrics.extractor import (
    extract_dividend_metric,
    extract_primary_metrics,
    extract_product_metrics,
    extract_region_metrics,
    extract_roe_metric,
)


def test_extracts_primary_metrics_in_yuan() -> None:
    text = """
    六、主要会计数据和财务指标
    2025 年 2024 年 本年比上年增减 2023 年
    营业收入（千元） 456,451,731 407,149,600 12.11% 372,037,280
    归属于上市公司股东的净利润（千元） 43,945,411 38,537,237 14.03% 33,719,935
    归属于上市公司股东的扣除非经常性损 益的净利润（千元）
      41,267,233 35,741,418 15.46% 32,974,908
    经营活动产生的现金流量净额（千元） 53,345,930 60,511,572 -11.84% 57,902,611
    基本每股收益（元/股） 6.01 5.44 10.48% 4.93
    加权平均净资产收益率 21.50% 22.00% -0.50% 22.23%
    """
    chunks = [{"chunk_id": "p9c1", "text": text}]
    metrics = extract_primary_metrics(
        document_id="000333-2025-annual",
        report_year=2025,
        pdf_page=9,
        page_text=text,
        page_chunks=chunks,
    )
    by_key = {metric.metric_key: metric for metric in metrics}
    assert by_key["revenue"].value == Decimal("456451731000")
    assert by_key["revenue"].display_value == "4564.52亿元"
    assert by_key["operating_cash_flow"].value == Decimal("53345930000")
    assert by_key["weighted_roe"].value == Decimal("0.215")


def test_extracts_roe_from_continuation_page() -> None:
    text = "加权平均净资产收益率 19.70% 21.29% -1.59% 22.23%"
    metric = extract_roe_metric(
        document_id="000333-2025-annual",
        report_year=2025,
        pdf_page=10,
        page_text=text,
        page_chunks=[{"chunk_id": "p10c1", "text": text}],
    )
    assert metric.value == Decimal("0.197")
    assert metric.pdf_page == 10


def test_extracts_dividend_per_ten_shares() -> None:
    text = "每 10 股派息数（元） （含税） 43 每 10 股转增数（股） 0"
    metric = extract_dividend_metric(
        document_id="000333-2025-annual",
        report_year=2025,
        pdf_page=79,
        page_text=text,
        page_chunks=[{"chunk_id": "p79c1", "text": text}],
    )
    assert metric.value == Decimal("43")
    assert metric.display_value == "43元/10股"


def test_extracts_domestic_and_overseas_revenue() -> None:
    text = """
    营业收入构成
    分地区
    国内 238,115,217 58.48%
    海外 169,034,383 41.52%
    """
    metrics = extract_region_metrics(
        document_id="000333-2024-annual",
        report_year=2024,
        pdf_page=49,
        page_text=text,
        page_chunks=[
            {"chunk_id": "p49c1", "text": "海外业务介绍，不含收入表"},
            {"chunk_id": "p49c2", "text": text},
        ],
    )
    by_key = {metric.metric_key: metric for metric in metrics}
    assert by_key["domestic_revenue"].value == Decimal("238115217000")
    assert by_key["overseas_revenue"].display_value == "1690.34亿元"
    assert by_key["overseas_revenue"].chunk_id == "p49c2"


def test_extracts_new_product_revenue_categories() -> None:
    text = """
    营业收入构成
    分产品
    智能家居业务 269,532,353 66.20%
    商业及工业解决方案 104,496,253 25.67%
    """
    metrics = extract_product_metrics(
        document_id="000333-2024-annual",
        report_year=2024,
        pdf_page=49,
        page_text=text,
        page_chunks=[{"chunk_id": "p49c3", "text": text}],
    )
    by_key = {metric.metric_key: metric for metric in metrics}
    assert by_key["smart_home_revenue"].display_value == "2695.32亿元"
    assert by_key["commercial_industrial_revenue"].value == Decimal(
        "104496253000"
    )
