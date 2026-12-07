# Revenue Forecast

## Scope

FinCite can forecast the next year's revenue only when the complete historical
annual series exists. The current model supports 2026 revenue from 2022—2025
annual reports.

## Methods

All methods use verified MySQL metric values and Python `Decimal`.

- Average growth: mean of 2022→2023, 2023→2024 and 2024→2025 growth rates.
- CAGR: compound annual growth from 2022 to 2025.
- Linear trend: least-squares line over four annual points.
- Conservative scenario: apply the minimum historical annual growth.
- Base scenario: apply the average historical growth.
- Optimistic scenario: apply the maximum historical annual growth.

## Current 2026 Revenue Forecast

| Scenario | Value |
| --- | ---: |
| Conservative | 4937.73亿元 |
| Base | 5016.76亿元 |
| Optimistic | 5117.24亿元 |

Supporting historical points:

- 2022: 3439.18亿元, PDF P9
- 2023: 3720.37亿元, PDF P10
- 2024: 4071.50亿元, PDF P9
- 2025: 4564.52亿元, PDF P9

## Fact versus Forecast

Every forecast answer includes:

```text
status: forecast
value_kind: forecast
route: revenue_forecast
```

The UI shows a clear “预测值 · 非年报事实” label. Forecast values never appear
as actual page-grounded facts.

## Missing Facts

If the user asks about 2022—2025 data that is not present with a comparable
definition, the system returns `status=refused`, `value_kind=none`, and states
that the annual reports do not contain the required disclosure. It does not
backfill that year with a forecast.

## Assumptions and Limitations

- No 2026 actual report is included.
- No acquisitions, divestitures, accounting changes or new company guidance are
  modeled.
- The forecast is a historical-trend sensitivity analysis, not investment advice.
- A one-year-ahead forecast is the supported scope; longer horizons are rejected.
