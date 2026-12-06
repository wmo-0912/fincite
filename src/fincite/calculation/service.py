"""Decimal-only calculations used by metric answers."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext


class CalculationError(ValueError):
    """Raised when a requested financial calculation is not applicable."""


@dataclass(frozen=True, slots=True)
class CalculationResult:
    name: str
    result: Decimal
    display: str
    expression: str


def to_decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise CalculationError("boolean is not a valid financial operand")
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError) as exc:
        raise CalculationError(f"invalid decimal value: {value!r}") from exc


def delta(current: Decimal | int | str, baseline: Decimal | int | str) -> CalculationResult:
    current_dec = to_decimal(current)
    baseline_dec = to_decimal(baseline)
    value = current_dec - baseline_dec
    return CalculationResult(
        name="delta",
        result=value,
        display=_plain(value),
        expression=f"{_plain(current_dec)} - {_plain(baseline_dec)}",
    )


def yoy(current: Decimal | int | str, previous: Decimal | int | str) -> CalculationResult:
    current_dec = to_decimal(current)
    previous_dec = to_decimal(previous)
    if previous_dec == 0:
        raise CalculationError("year-over-year change is undefined when previous value is zero")
    with localcontext() as ctx:
        ctx.prec = 28
        value = (current_dec - previous_dec) / previous_dec
    return CalculationResult(
        name="yoy",
        result=value,
        display=_percent(value),
        expression=f"({_plain(current_dec)} - {_plain(previous_dec)}) / {_plain(previous_dec)}",
    )


def share(component: Decimal | int | str, total: Decimal | int | str) -> CalculationResult:
    component_dec = to_decimal(component)
    total_dec = to_decimal(total)
    if total_dec == 0:
        raise CalculationError("share is undefined when total is zero")
    with localcontext() as ctx:
        ctx.prec = 28
        value = component_dec / total_dec
    return CalculationResult(
        name="share",
        result=value,
        display=_percent(value),
        expression=f"{_plain(component_dec)} / {_plain(total_dec)}",
    )


def cagr(start: Decimal | int | str, end: Decimal | int | str, periods: int) -> CalculationResult:
    start_dec = to_decimal(start)
    end_dec = to_decimal(end)
    if periods < 1:
        raise CalculationError("periods must be at least 1")
    if start_dec <= 0 or end_dec < 0:
        raise CalculationError("CAGR requires start > 0 and end >= 0")
    with localcontext() as ctx:
        ctx.prec = 28
        ratio = end_dec / start_dec
        value = Decimal(str(float(ratio) ** (1 / periods))) - Decimal(1)
    return CalculationResult(
        name="cagr",
        result=value,
        display=_percent(value),
        expression=f"({_plain(end_dec)} / {_plain(start_dec)}) ** (1 / {periods}) - 1",
    )


def _plain(value: Decimal) -> str:
    normalized = value.normalize()
    if normalized == normalized.to_integral():
        return format(normalized, "f").split(".")[0]
    return format(normalized, "f")


def _percent(value: Decimal) -> str:
    percent = (value * Decimal(100)).quantize(Decimal("0.01"))
    return f"{percent}%"
