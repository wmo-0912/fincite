from fincite.query.parser import parse_query


def test_metric_route_and_near_three_years() -> None:
    plan = parse_query(
        "比较近三年营业收入",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key == "revenue"
    assert plan.years == (2023, 2024, 2025)


def test_out_of_scope_company_is_detected() -> None:
    plan = parse_query(
        "格力电器2025年净利润是多少",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.out_of_scope_company == "格力电器"


def test_deducted_profit_alias_wins_over_parent_profit() -> None:
    plan = parse_query(
        "2025年扣非归母净利润是多少",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key == "net_profit_deducted"
