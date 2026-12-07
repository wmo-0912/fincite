"""Extract audited primary-accounting metrics from annual-report pages."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any


class MetricExtractionError(ValueError):
    """Raised when a core metric cannot be found or parsed."""


@dataclass(frozen=True, slots=True)
class ExtractedMetric:
    metric_key: str
    report_year: int
    value: Decimal
    unit: str
    display_value: str
    raw_value: str
    raw_unit: str
    document_id: str
    pdf_page: int
    chunk_id: str
    row_label: str

    def as_row(self) -> dict[str, Any]:
        return {
            "metric_key": self.metric_key,
            "report_year": self.report_year,
            "value_decimal": self.value,
            "unit": self.unit,
            "display_value": self.display_value,
            "raw_value": self.raw_value,
            "raw_unit": self.raw_unit,
            "document_id": self.document_id,
            "pdf_page": self.pdf_page,
            "chunk_id": self.chunk_id,
            "row_label": self.row_label,
            "column_label": str(self.report_year),
            "extraction_method": "text_regex_verified",
            "confidence": "medium",
        }


_METRIC_PATTERNS = (
    (
        "revenue",
        "营业收入",
        re.compile(
            r"营业收入（千元）\s+([\d,]+)\s+([\d,]+)\s+(-?[\d.]+)%\s+([\d,]+)"
        ),
        "CNY",
        Decimal(1000),
    ),
    (
        "net_profit_parent",
        "归属于上市公司股东的净利润",
        re.compile(
            r"归属于上市公司股东的净利润（千元）\s+"
            r"([\d,]+)\s+([\d,]+)\s+(-?[\d.]+)%\s+([\d,]+)"
        ),
        "CNY",
        Decimal(1000),
    ),
    (
        "net_profit_deducted",
        "扣除非经常性损益后的归母净利润",
        re.compile(
            r"归属于上市公司股东的扣除非经常性损\s*益的净利润（千元）"
            r"\s+([\d,]+)\s+([\d,]+)\s+(-?[\d.]+)%\s+([\d,]+)"
        ),
        "CNY",
        Decimal(1000),
    ),
    (
        "operating_cash_flow",
        "经营活动产生的现金流量净额",
        re.compile(
            r"经营活动产生的现金流量净额（千元）\s+"
            r"([\d,]+)\s+([\d,]+)\s+(-?[\d.]+)%\s+([\d,]+)"
        ),
        "CNY",
        Decimal(1000),
    ),
)


def extract_primary_metrics(
    *,
    document_id: str,
    report_year: int,
    pdf_page: int,
    page_text: str,
    page_chunks: list[dict[str, Any]],
) -> list[ExtractedMetric]:
    compact = re.sub(r"\s+", "", page_text)
    if "主要会计数据和财务指标" not in compact or "营业收入（千元）" not in compact:
        raise MetricExtractionError("not a primary accounting metrics page")
    normalized = re.sub(r"\s+", " ", page_text)
    source_chunk = _source_chunk(page_chunks, "营业收入")
    metrics: list[ExtractedMetric] = []
    for key, label, pattern, unit, multiplier in _METRIC_PATTERNS:
        match = pattern.search(normalized)
        if not match:
            raise MetricExtractionError(f"missing metric {key} on {document_id} p.{pdf_page}")
        raw_value = match.group(1)
        value = _decimal(raw_value) * multiplier
        metrics.append(
            ExtractedMetric(
                metric_key=key,
                report_year=report_year,
                value=value,
                unit=unit,
                display_value=_display_cny(value),
                raw_value=raw_value,
                raw_unit="千元",
                document_id=document_id,
                pdf_page=pdf_page,
                chunk_id=source_chunk["chunk_id"],
                row_label=label,
            )
        )

    eps = re.search(
        r"基本每股收益（元/股）\s+([\d,.]+)\s+([\d,.]+)\s+"
        r"(-?[\d.]+)%\s+([\d,.]+)",
        normalized,
    )
    if eps:
        value = _decimal(eps.group(1))
        metrics.append(
            ExtractedMetric(
                metric_key="basic_eps",
                report_year=report_year,
                value=value,
                unit="CNY_PER_SHARE",
                display_value=f"{value.normalize()}元/股",
                raw_value=eps.group(1),
                raw_unit="元/股",
                document_id=document_id,
                pdf_page=pdf_page,
                chunk_id=source_chunk["chunk_id"],
                row_label="基本每股收益",
            )
        )

    roe = re.search(
        r"加权平均净资产收益率\s+([\d.]+)%\s+([\d.]+)%\s+"
        r"(-?[\d.]+)%\s+([\d.]+)%",
        normalized,
    )
    if roe:
        value = _decimal(roe.group(1)) / Decimal(100)
        metrics.append(
            ExtractedMetric(
                metric_key="weighted_roe",
                report_year=report_year,
                value=value,
                unit="RATIO",
                display_value=f"{value * 100}%",
                raw_value=roe.group(1),
                raw_unit="%",
                document_id=document_id,
                pdf_page=pdf_page,
                chunk_id=source_chunk["chunk_id"],
                row_label="加权平均净资产收益率",
            )
        )
    return metrics


def extract_roe_metric(
    *,
    document_id: str,
    report_year: int,
    pdf_page: int,
    page_text: str,
    page_chunks: list[dict[str, Any]],
) -> ExtractedMetric:
    normalized = re.sub(r"\s+", " ", page_text)
    roe = re.search(
        r"加权平均净资产收益率\s+([\d.]+)%\s+([\d.]+)%\s+"
        r"(-?[\d.]+)%\s+([\d.]+)%",
        normalized,
    )
    if not roe:
        raise MetricExtractionError("weighted ROE row not found")
    value = _decimal(roe.group(1)) / Decimal(100)
    chunk = _source_chunk(page_chunks, "加权平均净资产收益率")
    return ExtractedMetric(
        metric_key="weighted_roe",
        report_year=report_year,
        value=value,
        unit="RATIO",
        display_value=f"{value * 100}%",
        raw_value=roe.group(1),
        raw_unit="%",
        document_id=document_id,
        pdf_page=pdf_page,
        chunk_id=chunk["chunk_id"],
        row_label="加权平均净资产收益率",
    )


def extract_dividend_metric(
    *,
    document_id: str,
    report_year: int,
    pdf_page: int,
    page_text: str,
    page_chunks: list[dict[str, Any]],
) -> ExtractedMetric:
    normalized = re.sub(r"\s+", "", page_text)
    match = re.search(r"每10股派息数（元）（含税）([\d.]+)", normalized)
    if not match:
        match = re.search(r"每10股派发现金([\d.]+)元", normalized)
    if not match:
        raise MetricExtractionError("dividend per 10 shares not found")
    value = _decimal(match.group(1))
    chunk = _source_chunk_with_value(page_chunks, "每10股", match.group(1))
    return ExtractedMetric(
        metric_key="dividend_per_10_shares",
        report_year=report_year,
        value=value,
        unit="CNY_PER_10_SHARES",
        display_value=f"{format(value.normalize(), 'f')}元/10股",
        raw_value=match.group(1),
        raw_unit="元/10股",
        document_id=document_id,
        pdf_page=pdf_page,
        chunk_id=chunk["chunk_id"],
        row_label="每10股派息",
    )


def extract_region_metrics(
    *,
    document_id: str,
    report_year: int,
    pdf_page: int,
    page_text: str,
    page_chunks: list[dict[str, Any]],
) -> list[ExtractedMetric]:
    compact = re.sub(r"\s+", "", page_text)
    if "分地区" not in compact:
        raise MetricExtractionError("not a revenue composition page")
    normalized = re.sub(r"\s+", " ", page_text)
    definitions = (
        ("domestic_revenue", "国内收入", r"国内\s+([\d,]+)", "国内"),
        (
            "overseas_revenue",
            "海外收入",
            r"(?:国外|海外)\s+([\d,]+)",
            "海外",
        ),
    )
    metrics = []
    for key, label, pattern, chunk_needle in definitions:
        match = re.search(pattern, normalized)
        if not match:
            raise MetricExtractionError(f"missing region metric {key}")
        raw = match.group(1)
        value = _decimal(raw) * Decimal(1000)
        chunk = _source_chunk_with_value(page_chunks, chunk_needle, raw)
        metrics.append(
            ExtractedMetric(
                metric_key=key,
                report_year=report_year,
                value=value,
                unit="CNY",
                display_value=_display_cny(value),
                raw_value=raw,
                raw_unit="千元",
                document_id=document_id,
                pdf_page=pdf_page,
                chunk_id=chunk["chunk_id"],
                row_label=label,
            )
        )
    return metrics


def extract_product_metrics(
    *,
    document_id: str,
    report_year: int,
    pdf_page: int,
    page_text: str,
    page_chunks: list[dict[str, Any]],
) -> list[ExtractedMetric]:
    compact = re.sub(r"\s+", "", page_text)
    if "营业收入构成" not in compact or "分产品" not in compact:
        raise MetricExtractionError("not a product revenue composition page")
    product_text = re.sub(r"\s+", " ", page_text)
    if report_year <= 2023:
        definitions = (
            ("hvac_revenue", "暖通空调收入", "暖通空调", r"暖通空调\s+([\d,]+)\s+"),
            (
                "consumer_appliance_revenue",
                "消费电器收入",
                "消费电器",
                r"消费电器\s+([\d,]+)\s+",
            ),
            (
                "legacy_robotics_revenue",
                "机器人及自动化系统收入",
                "机器人",
                r"机器人(?:及自动化|、自动化)系\s*统"
                r"(?:及其他制造业)?\s+([\d,]+)\s+",
            ),
        )
    else:
        definitions = (
            (
                "smart_home_revenue",
                "智能家居业务收入",
                "智能家居",
                r"智能家居业务\s+([\d,]+)\s+",
            ),
            (
                "commercial_industrial_revenue",
                "商业及工业解决方案收入",
                "商业及工业",
                r"商业及工业解决方案\s+([\d,]+)\s+",
            ),
        )

    metrics = []
    for key, label, chunk_needle, pattern in definitions:
        match = re.search(pattern, product_text)
        if not match:
            raise MetricExtractionError(f"missing product metric {key}")
        raw = match.group(1)
        value = _decimal(raw) * Decimal(1000)
        chunk = _source_chunk_with_value(page_chunks, chunk_needle, raw)
        metrics.append(
            ExtractedMetric(
                metric_key=key,
                report_year=report_year,
                value=value,
                unit="CNY",
                display_value=_display_cny(value),
                raw_value=raw,
                raw_unit="千元",
                document_id=document_id,
                pdf_page=pdf_page,
                chunk_id=chunk["chunk_id"],
                row_label=label,
            )
        )
    return metrics


def _source_chunk(chunks: list[dict[str, Any]], needle: str) -> dict[str, Any]:
    for chunk in chunks:
        if needle in re.sub(r"\s+", "", str(chunk["text"])):
            return chunk
    if chunks:
        return chunks[0]
    raise MetricExtractionError("primary metrics page has no chunk evidence")


def _source_chunk_with_value(
    chunks: list[dict[str, Any]],
    needle: str,
    raw_value: str,
) -> dict[str, Any]:
    compact_needle = re.sub(r"\s+", "", needle)
    for chunk in chunks:
        compact = re.sub(r"\s+", "", str(chunk["text"]))
        if compact_needle in compact and raw_value in compact:
            return chunk
    for chunk in chunks:
        if raw_value in str(chunk["text"]):
            return chunk
    return _source_chunk(chunks, needle)


def _decimal(value: str) -> Decimal:
    return Decimal(value.replace(",", ""))


def _display_cny(value: Decimal) -> str:
    billions = value / Decimal(100_000_000)
    return f"{billions.quantize(Decimal('0.01'))}亿元"
