"""Kiểm thử các trường hợp biên: dữ liệu thiếu, chia cho 0, tiền mặt âm, giá cũ."""

import numpy as np
import pandas as pd
import pytest

from portfolio_health import analyze
from portfolio_health.analyze import AnalysisError
from portfolio_health.finance import alerts, metrics


def _pf(rows):
    return pd.DataFrame(rows, columns=["symbol", "quantity", "cost_price"])


def test_var_is_never_negative():
    assert metrics.historical_var(pd.Series([0.01, 0.02, 0.015, 0.03]), 0.95) == 0.0


def test_beta_and_sharpe_undefined_when_no_variation():
    flat = pd.Series([0.0, 0.0, 0.0, 0.0])
    assert np.isnan(metrics.beta(pd.Series([0.01, 0.02, -0.01, 0.0]), flat))
    assert np.isnan(metrics.sharpe(flat, 0.045, 250))


def test_negative_cash_is_rejected(data):
    s = data["universe"]["symbol"][0]
    with pytest.raises(AnalysisError, match="Tiền mặt phải là số hữu hạn"):
        analyze.run(_pf([(s, 100, 10000)]), cash=-1e9, data=data)


def test_unknown_liquidity_is_not_reported_as_ok():
    res = alerts.evaluate("AAA", 0.2, 0.9, 0.10, [], {"AAA": float("nan"), "BBB": 0.01}, 0.15, 0.20)
    liq = [a for a in res if a["rule"] == "Thanh khoản"][0]
    assert liq["unknown"] is True and liq["triggered"] is False
    assert "AAA" in liq["message"]


def test_unknown_beta_is_flagged():
    res = alerts.evaluate("AAA", 0.2, float("nan"), 0.10, [], {"AAA": 0.01}, 0.15, 0.20)
    assert [a for a in res if a["rule"] == "Beta"][0]["unknown"] is True


def test_stale_price_is_reported(data):
    s1, s2 = list(data["universe"]["symbol"][:2])
    p = data["prices"].copy()
    last = p.loc[p["symbol"] == s1, "date"].max()
    p = p[~((p["symbol"] == s1) & (p["date"] == last))]          # s1 thiếu phiên cuối, các mã khác vẫn có
    assert p.loc[p["symbol"] == s1, "date"].max() < p["date"].max()
    res = analyze.run(_pf([(s1, 100, 10000), (s2, 100, 10000)]), data={**data, "prices": p})
    assert any("chưa cập nhật" in w and s1 in w for w in res["metrics"]["data_warnings"])


def test_overall_is_not_good_when_a_rule_is_unknown():
    res = alerts.evaluate("AAA", 0.2, 0.9, 0.10, [], {"AAA": float("nan")}, 0.15, 0.20)
    n, label = alerts.overall(res)
    assert n == 0 and label.startswith("Chưa đủ dữ liệu")


def test_real_liquidity_breach_is_kept_when_another_symbol_is_unknown():
    res = alerts.evaluate("AAA", 0.2, 0.9, 0.10, [], {"AAA": 0.08, "BBB": float("nan")}, 0.15, 0.20)
    liq = [a for a in res if a["rule"] == "Thanh khoản"][0]
    assert liq["triggered"] is True and liq["unknown"] is True
    n, label = alerts.overall(res)
    assert n == 1 and label.startswith("Cần chú ý")


def test_non_finite_inputs_are_rejected(data):
    s = data["universe"]["symbol"][0]
    for bad in (float("nan"), float("inf")):
        with pytest.raises(AnalysisError):
            analyze.run(_pf([(s, 100, 10000)]), cash=bad, data=data)
    with pytest.raises(AnalysisError):
        analyze.parse_portfolio(_pf([(s, float("inf"), 10000)]))
    with pytest.raises(AnalysisError):
        analyze.parse_portfolio(_pf([(s, 100, 10000), ("CASH", 1, float("nan"))]))


def test_excel_status_and_conclusion_handle_unknown():
    from portfolio_health import report
    assert report.alert_status({"triggered": False, "unknown": True}) == "CHƯA ĐỦ DỮ LIỆU"
    assert report.alert_status({"triggered": True, "unknown": True}) == "BỊ CHẠM / THIẾU DỮ LIỆU"
    assert report.alert_status({"triggered": False}) == "Ổn"
    res = {"alerts": [{"rule": "Thanh khoản", "triggered": False, "unknown": True}],
           "metrics": {"data_warnings": []}}
    assert "chưa thể kết luận là ổn" in report.conclusion(res)