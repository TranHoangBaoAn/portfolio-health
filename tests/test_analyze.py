"""Kiểm thử phần phân tích với danh mục nhập tùy ý."""

import pandas as pd
import pytest

from portfolio_health import analyze
from portfolio_health.analyze import AnalysisError


def _pf(rows):
    return pd.DataFrame(rows, columns=["symbol", "quantity", "cost_price"])


def test_run_basic_and_weights_sum_to_one(data):
    syms = list(data["universe"]["symbol"][:4])
    pf = _pf([(s, 1000, 20000) for s in syms] + [("CASH", 1, 5_000_000)])
    res = analyze.run(pf, data=data)
    hold = res["holdings"]
    assert hold["weight"].sum() + res["metrics"]["cash_weight"] == pytest.approx(1.0)
    assert len(res["alerts"]) == 6
    assert res["metrics"]["sessions_used"] == 120 - 1 or res["metrics"]["sessions_used"] >= 100


def test_duplicate_symbols_use_weighted_average_cost(data):
    s = data["universe"]["symbol"][0]
    hold, _ = analyze.parse_portfolio(_pf([(s, 100, 10000), (s.lower(), 300, 20000)]))
    assert len(hold) == 1
    assert hold.loc[0, "quantity"] == 400
    assert hold.loc[0, "cost_price"] == pytest.approx(17500)


def test_unknown_symbol_gives_vietnamese_error(data):
    with pytest.raises(AnalysisError, match="Chưa có dữ liệu giá cho: ZZZ"):
        analyze.run(_pf([("ZZZ", 100, 10000)]), data=data)


def test_bad_quantity_and_empty_and_missing_columns(data):
    s = data["universe"]["symbol"][0]
    with pytest.raises(AnalysisError):
        analyze.parse_portfolio(_pf([(s, -5, 10000)]))
    with pytest.raises(AnalysisError):
        analyze.parse_portfolio(_pf([("CASH", 1, 1000)]))
    with pytest.raises(AnalysisError, match="thiếu cột"):
        analyze.parse_portfolio(pd.DataFrame({"symbol": ["FPT"]}))


def test_too_few_sessions_is_rejected(data):
    s = data["universe"]["symbol"][0]
    short = data["prices"].copy()
    keep_dates = sorted(short["date"].unique())[-30:]
    short = short[short["date"].isin(keep_dates) | (short["symbol"] != s)]
    d = {**data, "prices": short}
    with pytest.raises(AnalysisError, match="phiên chung"):
        analyze.run(_pf([(s, 100, 10000)]), data=d)


def test_limits_override_changes_alert(data):
    s = data["universe"]["symbol"][0]
    pf = _pf([(s, 1000, 20000)])
    strict = analyze.run(pf, data=data, concentration_max=0.99)
    assert not strict["alerts"][0]["triggered"] or strict["holdings"]["weight"].max() > 0.99
    loose = analyze.run(pf, data=data, concentration_max=0.01)
    assert loose["alerts"][0]["triggered"]


def test_missing_foreign_data_is_nan_not_zero(data):
    s = data["universe"]["symbol"][10]  # mã không có dữ liệu khối ngoại
    res = analyze.run(_pf([(s, 100, 20000)]), data=data)
    assert pd.isna(res["holdings"].loc[0, "foreign_net_20d"])