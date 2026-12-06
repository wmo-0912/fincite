from decimal import Decimal

import pytest

from fincite.calculation.service import CalculationError, cagr, delta, share, yoy


def test_yoy_and_share_use_decimal() -> None:
    assert yoy("115.5", "100").result == Decimal("0.155")
    assert share("25", "200").display == "12.50%"


def test_delta_and_cagr() -> None:
    assert delta("90", "100").result == Decimal("-10")
    result = cagr("100", "121", 2)
    assert abs(result.result - Decimal("0.1")) < Decimal("0.0000001")


@pytest.mark.parametrize(
    ("operation", "args"),
    [
        (yoy, ("1", "0")),
        (share, ("1", "0")),
        (cagr, ("0", "1", 2)),
        (cagr, ("100", "121", 0)),
    ],
)
def test_invalid_calculations_raise(operation, args) -> None:
    with pytest.raises(CalculationError):
        operation(*args)
