"""Kiểm thử ngoại tuyến cho clean (dữ liệu giả, không gọi mạng)."""

import pandas as pd
import pytest

from portfolio_health import clean, config


def _ohlc(symbol, closes_by_date):
    return pd.DataFrame([
        {"symbol": symbol, "tradingDate": d, "open": c, "high": c, "low": c, "close": c,
         "volume": "1000", "value": "1000000", "fetched_at": "2026-11-17T12:00:00+07:00"}
        for d, c in closes_by_date
    ]).astype(str)


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(config, "CLEAN_DIR", tmp_path / "clean")
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(config, "PORTFOLIO_SYMBOLS", ["AAA"])
    monkeypatch.setattr(config, "EXCHANGE", {"AAA": "HOSE"})
    config.RAW_DIR.mkdir(parents=True)
    return tmp_path


def test_jump_duplicate_and_missing_session_detected(dirs):
    days = ["2026/11/10", "2026/11/11", "2026/11/12", "2026/11/13"]
    _ohlc("VNINDEX", [(d, 1700) for d in days]).to_csv(config.RAW_DIR / "ohlc_VNINDEX.csv", index=False)
    stock = pd.concat([
        _ohlc("AAA", [("2026/11/10", 100), ("2026/11/11", 101), ("2026/11/11", 101),
                      ("2026/11/13", 140)]),  # trùng 11/11, thiếu 11/12, nhảy +38,6%
    ])
    stock.to_csv(config.RAW_DIR / "ohlc_AAA.csv", index=False)

    summary = clean.run()
    types = summary["issues_by_type"]
    assert types["duplicate"] == 1
    assert types["missing_session"] == 1
    assert types["price_jump"] == 1

    prices = pd.read_csv(config.CLEAN_DIR / "prices.csv")
    assert len(prices) == 3 and prices["date"].is_unique
    assert prices.loc[prices["date"] == "2026-11-13", "jump_flag"].item() is True or \
        bool(prices.loc[prices["date"] == "2026-11-13", "jump_flag"].item())
    assert abs(prices.loc[prices["date"] == "2026-11-11", "ret"].item() - 0.01) < 1e-9


def test_invalid_price_row_dropped(dirs):
    _ohlc("VNINDEX", [("2026/11/10", 1700), ("2026/11/11", 1710)]).to_csv(
        config.RAW_DIR / "ohlc_VNINDEX.csv", index=False)
    bad = _ohlc("AAA", [("2026/11/10", 100), ("2026/11/11", 0)])
    bad.to_csv(config.RAW_DIR / "ohlc_AAA.csv", index=False)
    summary = clean.run()
    assert summary["issues_by_type"]["missing_or_invalid_price"] == 1
    assert summary["rows_per_symbol"]["AAA"] == 1