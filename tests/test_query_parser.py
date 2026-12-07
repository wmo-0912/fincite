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


def test_explanation_question_does_not_route_to_metric_only() -> None:
    plan = parse_query(
        "2023年经营活动现金流量净额变化的主要原因是什么",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key is None


def test_year_range_expands_to_all_intermediate_years() -> None:
    plan = parse_query(
        "比较2022—2025年营业收入和同比变化",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.years == (2022, 2023, 2024, 2025)


def test_revenue_component_share_intent_is_detected() -> None:
    plan = parse_query(
        "2024年智能家居业务收入占营业收入的比例是多少",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key == "smart_home_revenue"
    assert plan.calculation == "share"


def test_revenue_component_contribution_intent_is_detected() -> None:
    plan = parse_query(
        "2025年智能家居业务对营业收入增长贡献多少",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key == "smart_home_revenue"
    assert plan.calculation == "contribution"


def test_multi_business_contribution_is_decomposition() -> None:
    plan = parse_query(
        "2025年各业务对营业收入增长贡献分别是多少",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.calculation == "decomposition"


def test_obm_disclosure_is_not_routed_to_metric_query() -> None:
    plan = parse_query(
        "2025年美的海外OBM业务收入达到智能家居业务海外收入的多少？",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key is None
    assert plan.calculation is None


def test_next_year_revenue_forecast_is_detected() -> None:
    plan = parse_query(
        "预测2026年美的集团营业收入",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key == "revenue"
    assert plan.forecast_year == 2026
    assert plan.unsupported_years == ()


def test_plain_income_word_is_inferred_for_forecast() -> None:
    plan = parse_query(
        "帮我预测2026年的收入",
        explicit_years=None,
        allowed_years=(2022, 2023, 2024, 2025),
    )
    assert plan.metric_key == "revenue"
    assert plan.forecast_year == 2026
    assert plan.unsupported_years == ()
