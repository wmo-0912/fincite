"""Deterministic routing for metric, comparison, and general questions."""

from __future__ import annotations

import re
from dataclasses import dataclass

METRIC_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "operating_cash_flow",
        (
            "经营活动产生的现金流量净额",
            "经营活动现金流量净额",
            "经营现金流",
            "经营现金流量",
        ),
    ),
    (
        "dividend_per_10_shares",
        ("每10股派息", "每 10 股派息", "利润分配方案", "分红方案"),
    ),
    (
        "domestic_revenue",
        ("国内收入", "境内收入", "国内市场收入"),
    ),
    (
        "overseas_revenue",
        ("海外收入", "国外收入", "境外收入", "海外业务收入"),
    ),
    (
        "smart_home_revenue",
        ("智能家居业务收入", "智能家居收入", "智能家居业务"),
    ),
    (
        "commercial_industrial_revenue",
        (
            "商业及工业解决方案收入",
            "商业及工业收入",
            "商业及工业解决方案",
        ),
    ),
    ("hvac_revenue", ("暖通空调收入", "暖通空调业务收入", "暖通空调")),
    (
        "consumer_appliance_revenue",
        ("消费电器收入", "消费电器业务收入", "消费电器"),
    ),
    (
        "legacy_robotics_revenue",
        ("机器人及自动化系统收入", "机器人及自动化系统"),
    ),
    (
        "net_profit_deducted",
        ("扣非归母净利润", "扣非净利润", "扣除非经常性损益"),
    ),
    (
        "net_profit_parent",
        ("归母净利润", "归属于上市公司股东的净利润", "净利润"),
    ),
    ("weighted_roe", ("加权平均净资产收益率", "净资产收益率", "ROE")),
    ("basic_eps", ("基本每股收益", "每股收益", "EPS")),
    ("revenue", ("营业总收入", "营业收入", "营收")),
)

EXPLANATION_TERMS = ("原因", "为什么", "如何解释", "主要系", "变动说明", "驱动因素")

METRIC_LABELS = {
    "revenue": "营业收入",
    "net_profit_parent": "归母净利润",
    "net_profit_deducted": "扣非归母净利润",
    "operating_cash_flow": "经营活动现金流量净额",
    "basic_eps": "基本每股收益",
    "weighted_roe": "加权平均净资产收益率",
    "dividend_per_10_shares": "每10股派息",
    "domestic_revenue": "国内收入",
    "overseas_revenue": "海外收入",
    "smart_home_revenue": "智能家居业务收入",
    "commercial_industrial_revenue": "商业及工业解决方案收入",
    "hvac_revenue": "暖通空调收入",
    "consumer_appliance_revenue": "消费电器收入",
    "legacy_robotics_revenue": "机器人及自动化系统收入",
}

OUT_OF_SCOPE_COMPANIES = (
    "贵州茅台",
    "茅台",
    "五粮液",
    "格力电器",
    "格力",
    "海尔智家",
    "海尔",
    "宁德时代",
)


@dataclass(frozen=True, slots=True)
class QueryPlan:
    question: str
    metric_key: str | None
    years: tuple[int, ...]
    requested_years: tuple[int, ...]
    unsupported_years: tuple[int, ...]
    calculation: str | None
    forecast_year: int | None
    out_of_scope_company: str | None


def parse_query(
    question: str,
    *,
    explicit_years: list[int] | None,
    allowed_years: tuple[int, ...],
) -> QueryPlan:
    mentioned_years = tuple(
        dict.fromkeys(int(value) for value in re.findall(r"(?<!\d)(20\d{2})(?!\d)", question))
    )
    requested = (
        tuple(sorted(set(explicit_years)))
        if explicit_years
        else tuple(sorted(set(_detect_years(question, allowed_years))))
    )
    upper = question.upper()
    metric_key = None
    for key, aliases in METRIC_ALIASES:
        if any(alias.upper() in upper for alias in aliases):
            metric_key = key
            break
    latest_year = max(allowed_years)
    next_year_requested = latest_year + 1 in mentioned_years
    forecast_intent = any(
        term in question for term in ("预测", "预计", "估计", "展望")
    )
    if (
        metric_key is None
        and next_year_requested
        and forecast_intent
        and "收入" in question
    ):
        metric_key = "revenue"
    qualitative_disclosure = (
        "OBM" in upper
        or ("规模" in question and "占比" in question and "如何" in question)
    )
    if qualitative_disclosure:
        metric_key = None
    if any(term in question for term in EXPLANATION_TERMS):
        metric_key = None
    if qualitative_disclosure:
        calculation = None
    elif any(term in question for term in ("各业务", "业务分别", "分业务贡献")):
        calculation = "decomposition"
    elif any(term in question for term in ("贡献", "拉动")):
        calculation = "contribution"
    elif any(term in question for term in ("占比", "比例", "占营业收入")):
        calculation = "share"
    else:
        calculation = None
    forecast_year = (
        latest_year + 1
        if metric_key == "revenue"
        and latest_year + 1 in mentioned_years
        else None
    )
    effective_years = allowed_years if forecast_year is not None else requested or allowed_years
    company = next(
        (name for name in OUT_OF_SCOPE_COMPANIES if name in question),
        None,
    )
    return QueryPlan(
        question=question,
        metric_key=metric_key,
        years=effective_years,
        requested_years=requested,
        unsupported_years=tuple(
            year
            for year in mentioned_years
            if year not in allowed_years and year != forecast_year
        ),
        calculation=calculation,
        forecast_year=forecast_year,
        out_of_scope_company=company,
    )


def _detect_years(question: str, allowed_years: tuple[int, ...]) -> list[int]:
    if "近三年" in question or "最近三年" in question:
        return list(sorted(allowed_years)[-3:])
    if "近四年" in question or "最近四年" in question:
        return list(sorted(allowed_years)[-4:])
    range_years: list[int] = []
    for start_text, end_text in re.findall(
        r"(?<!\d)(20\d{2})\s*(?:—|–|~|～|至|到|-)\s*(20\d{2})(?!\d)",
        question,
    ):
        start = min(int(start_text), int(end_text))
        end = max(int(start_text), int(end_text))
        range_years.extend(
            year for year in range(start, end + 1) if year in allowed_years
        )
    years = [
        int(value)
        for value in re.findall(r"(?<!\d)(20\d{2})(?!\d)", question)
    ]
    return [
        year
        for year in dict.fromkeys([*range_years, *years])
        if year in allowed_years
    ]
