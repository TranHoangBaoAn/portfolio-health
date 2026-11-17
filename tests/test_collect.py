"""Kiểm thử ngoại tuyến cho collect (không gọi mạng thật)."""

from datetime import date

import pandas as pd
import pytest

from portfolio_health import collect, config


class FakeClient:
    """Trả về dữ liệu giả theo khoảng ngày; mô phỏng phân trang."""

    def __init__(self, dates, page_size=2):
        self.dates = dates
        self.calls = []

    def get(self, path, params=None):
        self.calls.append(params)
        lo, hi = params["from"][:10], params["to"][:10]
        rows = [{"symbol": params["symbol"], "tradingDate": d, "close": "100"}
                for d in self.dates if lo <= d <= hi]
        size, page = params["pageSize"], params["pageIndex"]
        part = rows[(page - 1) * size: page * size]
        return {"data": part, "pagesCount": max(1, -(-len(rows) // size))}


@pytest.fixture(autouse=True)
def _tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(config, "PAGE_SIZE", 2)
    monkeypatch.setattr(collect, "now_vn", lambda: __import__("datetime").datetime(2026, 11, 17, 12, 0))


def test_paging_collects_all_rows():
    dates = ["2026/11/10", "2026/11/11", "2026/11/12", "2026/11/13", "2026/11/16"]
    res = collect.collect_one(FakeClient(dates), "ohlc", "FPT", days=30)
    assert res["ok"] and res["total"] == 5
    df = pd.read_csv(collect.raw_path("ohlc", "FPT"), dtype=str)
    assert list(df["tradingDate"]) == sorted(dates)
    assert "fetched_at" in df.columns


def test_incremental_update_has_no_duplicates():
    c1 = FakeClient(["2026/11/10", "2026/11/11", "2026/11/12"])
    collect.collect_one(c1, "ohlc", "FPT", days=30)
    c2 = FakeClient(["2026/11/10", "2026/11/11", "2026/11/12", "2026/11/16"])
    res = collect.collect_one(c2, "ohlc", "FPT", days=30)
    df = pd.read_csv(collect.raw_path("ohlc", "FPT"), dtype=str)
    assert res["total"] == 4 and df["tradingDate"].is_unique
    assert df["tradingDate"].iloc[-1] == "2026/11/16"


def test_log_written():
    collect.collect_one(FakeClient(["2026/11/16"]), "summary", "VCB", days=30)
    log = pd.read_csv(config.LOG_DIR / "update_log.csv")
    assert list(log.columns) == collect.LOG_COLUMNS
    assert log.iloc[0]["status"] == "ok"