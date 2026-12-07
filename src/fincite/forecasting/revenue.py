"""Revenue forecasting from verified historical annual-report metrics."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from fincite.calculation.service import cagr, yoy


class ForecastError(ValueError):
    """Raised when historical inputs cannot support a forecast."""


@dataclass(frozen=True, slots=True)
class RevenuePoint:
    year: int
    value: Decimal
    source_label: str


@dataclass(frozen=True, slots=True)
class ForecastValue:
    method: str
    description: str
    value: Decimal
    display: str


@dataclass(frozen=True, slots=True)
class RevenueForecast:
    target_year: int
    historical: tuple[RevenuePoint, ...]
    average_growth: ForecastValue
    cagr_growth: ForecastValue
    linear_trend: ForecastValue
    conservative: ForecastValue
    base: ForecastValue
    optimistic: ForecastValue


def forecast_revenue(
    points: list[RevenuePoint],
    *,
    target_year: int,
) -> RevenueForecast:
    ordered = sorted(points, key=lambda point: point.year)
    if len(ordered) < 2:
        raise ForecastError("at least two historical revenue points are required")
    if len({point.year for point in ordered}) != len(ordered):
        raise ForecastError("historical revenue years must be unique")
    if ordered[-1].year + 1 != target_year:
        raise ForecastError("target year must immediately follow the latest annual data")
    if any(point.value <= 0 for point in ordered):
        raise ForecastError("historical revenue values must be positive")

    growth_rates = [
        yoy(current.value, previous.value).result
        for previous, current in zip(ordered, ordered[1:], strict=False)
    ]
    latest = ordered[-1].value
    average_rate = sum(growth_rates, Decimal(0)) / Decimal(len(growth_rates))
    cagr_rate = cagr(
        ordered[0].value,
        ordered[-1].value,
        len(ordered) - 1,
    ).result
    low_rate = min(growth_rates)
    high_rate = max(growth_rates)

    average_forecast = latest * (Decimal(1) + average_rate)
    cagr_forecast = latest * (Decimal(1) + cagr_rate)
    conservative_forecast = latest * (Decimal(1) + low_rate)
    optimistic_forecast = latest * (Decimal(1) + high_rate)
    linear_forecast = _linear_forecast(ordered)

    return RevenueForecast(
        target_year=target_year,
        historical=tuple(ordered),
        average_growth=_method(
            "average_growth",
            "三年平均同比增速外推",
            average_forecast,
            _percent(average_rate),
        ),
        cagr_growth=_method(
            "cagr",
            "2022—2025 复合增长率外推",
            cagr_forecast,
            _percent(cagr_rate),
        ),
        linear_trend=_method(
            "linear_trend",
            "四个年度营收线性趋势外推",
            linear_forecast,
            "线性回归",
        ),
        conservative=_method(
            "conservative",
            "采用历史最低同比增速",
            conservative_forecast,
            _percent(low_rate),
        ),
        base=_method(
            "base",
            "采用三年平均同比增速",
            average_forecast,
            _percent(average_rate),
        ),
        optimistic=_method(
            "optimistic",
            "采用历史最高同比增速",
            optimistic_forecast,
            _percent(high_rate),
        ),
    )


def _linear_forecast(points: list[RevenuePoint]) -> Decimal:
    n = Decimal(len(points))
    xs = [Decimal(index) for index in range(len(points))]
    ys = [point.value for point in points]
    x_mean = sum(xs, Decimal(0)) / n
    y_mean = sum(ys, Decimal(0)) / n
    numerator = sum(
        (x - x_mean) * (y - y_mean)
        for x, y in zip(xs, ys, strict=True)
    )
    denominator = sum((x - x_mean) ** 2 for x in xs)
    if denominator == 0:
        raise ForecastError("cannot fit linear trend")
    slope = numerator / denominator
    intercept = y_mean - slope * x_mean
    return intercept + slope * Decimal(len(points))


def _method(
    method: str,
    description: str,
    value: Decimal,
    rate_display: str,
) -> ForecastValue:
    return ForecastValue(
        method=method,
        description=f"{description}（{rate_display}）",
        value=value,
        display=_display_cny(value),
    )


def _display_cny(value: Decimal) -> str:
    billions = value / Decimal(100_000_000)
    return f"{billions.quantize(Decimal('0.01'))}亿元"


def _percent(value: Decimal) -> str:
    return f"{(value * Decimal(100)).quantize(Decimal('0.01'))}%"
