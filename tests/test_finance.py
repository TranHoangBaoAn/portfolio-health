"""Kiểm thử công thức tài chính bằng các trường hợp có đáp án biết trước."""

import numpy as np
import pandas as pd
import pytest

from portfolio_health import config
from portfolio_health.finance import alerts, metrics as m, stress


def _series(values):
    return pd.Series(values, dtype=float)


def test_beta_of_double_market_is_two():
    mkt = _series([0.01, -0.02, 0.015, 0.0, -0.01, 0.02])
    assert m.beta(mkt * 2, mkt) == pytest.approx(2.0)


def test_annualized_vol_matches_manual():
    r = _series([0.01, -0.01, 0.02, -0.02])
    assert m.annualized_vol(r, 250) == pytest.approx(r.std(ddof=1) * np.sqrt(250))


def test_sharpe_zero_when_return_equals_risk_free():
    r = _series([0.01, -0.01, 0.01, -0.01]) + 0.045 / 250
    assert m.sharpe(r, 0.045, 250) == pytest.approx(0.0, abs=1e-9)


def test_historical_var_is_percentile_loss():
    r = _series(list(range(-10, 10)))  # -10..9 theo %, để dễ đối chiếu
    assert m.historical_var(r, 0.95) == pytest.approx(-np.percentile(r, 5))


def test_hhi_equal_weights_and_single_asset():
    assert m.hhi([0.25, 0.25, 0.25, 0.25]) == pytest.approx(0.25)
    assert m.hhi([1.0]) == pytest.approx(1.0)
    assert m.hhi([2, 2, 2, 2]) == pytest.approx(0.25)  # tự chuẩn hóa


def test_liquidity_ratio_uses_last_window():
    traded = _series([1e9] * 30 + [2e9] * 20)
    assert m.liquidity_ratio(1e8, traded, 20) == pytest.approx(1e8 / 2e9)


def test_portfolio_returns_cash_earns_zero():
    r = pd.DataFrame({"A": [0.10], "B": [-0.10]})
    w = pd.Series({"A": 0.5, "B": 0.3})  # còn 0,2 tiền mặt
    assert m.portfolio_returns(r, w).iloc[0] == pytest.approx(0.05 - 0.03)


def test_stress_is_linear_in_beta():
    out = stress.beta_stress(1000.0, 1.5, [-0.10])
    assert out[0]["portfolio_change_pct"] == pytest.approx(-0.15)
    assert out[0]["portfolio_change_vnd"] == pytest.approx(-150.0)


def test_alerts_trigger_and_overall_counts_only_triggered():
    res = alerts.evaluate("AAA", 0.55, 1.4, 0.02, [("AAA", "BBB", 0.9)], {"AAA": 0.2}, 0.30, 0.20)
    assert all(a["triggered"] for a in res)
    n, label = alerts.overall(res)
    assert n == 6 and label.startswith("Rủi ro cao")
    ok = alerts.evaluate("AAA", 0.2, 0.9, 0.10, [], {"AAA": 0.01}, 0.15, 0.20)
    assert not any(a["triggered"] for a in ok)
    assert alerts.overall(ok)[0] == 0