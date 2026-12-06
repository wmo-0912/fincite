"""Best-effort detection of printed page numbers and annual-report sections."""

from __future__ import annotations

import re

_PAGE_NUMBER = re.compile(
    r"^\s*(?:[-–—]\s*)?(\d{1,4})(?:\s*[/／]\s*\d{1,4})?(?:\s*[-–—])?\s*$"
)
_SECTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"主要会计数据和财务指标"), "主要会计数据和财务指标"),
    (re.compile(r"管理层讨论与分析"), "管理层讨论与分析"),
    (re.compile(r"公司治理"), "公司治理"),
    (re.compile(r"环境和社会责任|环境、社会及治理"), "环境和社会责任"),
    (re.compile(r"重要事项"), "重要事项"),
    (re.compile(r"股份变动及股东情况"), "股份变动及股东情况"),
    (re.compile(r"财务报告"), "财务报告"),
    (re.compile(r"财务报表附注|财务报表及附注"), "财务报表附注"),
)


def detect_reported_page(text: str) -> str | None:
    """Return a printed page number only when it appears as a standalone boundary line."""

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    for line in (*reversed(lines[-3:]), *lines[:3]):
        match = _PAGE_NUMBER.fullmatch(line)
        if match:
            return match.group(1)
    return None


def detect_section(text: str) -> str | None:
    """Infer a section from explicit heading text near the top of a page."""

    head = "\n".join(line.strip() for line in text.splitlines()[:30] if line.strip())
    for pattern, label in _SECTION_PATTERNS:
        if pattern.search(head):
            return label
    return None
