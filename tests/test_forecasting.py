from decimal import Decimal

import pytest

from fincite.forecasting.revenue import ForecastError, RevenuePoint, forecast_revenue


def _points() -> list[RevenuePoint]:
    return [
        RevenuePoint(2022, Decimal("343917531000"), "2022 P9"),
        RevenuePoint(2023, Decimal("372037280000"), "2023 P10"),
        RevenuePoint(2024, Decimal("407149600000"), "2024 P9"),
        RevenuePoint(2025, Decimal("456451731000"), "2025 P9"),
    ]


def test_revenue_forecast_produces_methods_and_scenarios() -> None:
    forecast = forecast_revenue(_points(), target_year=2026)
    assert forecast.base.value > _points()[-1].value
    assert forecast.conservative.value < forecast.base.value
    assert forecast.optimistic.value > forecast.base.value
    assert forecast.base.display == "5016.76亿元"
    assert forecast.target_year == 2026


def test_forecast_rejects_gap_after_latest_year() -> None:
    with pytest.raises(ForecastError):
        forecast_revenue(_points(), target_year=2027)
