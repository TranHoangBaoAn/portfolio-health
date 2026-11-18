"""Dữ liệu giả lập dùng chung cho các bài kiểm thử (không gọi mạng)."""

import numpy as np
import pandas as pd
import pytest


def make_clean_data(n_symbols: int = 30, n_days: int = 120, seed: int = 7) -> dict:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2026-05-01", periods=n_days).strftime("%Y-%m-%d")
    mkt = rng.normal(0.0004, 0.01, n_days)
    index = pd.DataFrame({"date": dates, "index_code": "VNINDEX", "ret": mkt})
    index["close"] = 1200 * (1 + index["ret"]).cumprod()
    frames, uni = [], []
    for i in range(n_symbols):
        sym = f"AA{chr(65 + i % 26)}" if i < 26 else f"BB{chr(65 + i - 26)}"
        beta = 0.6 + 0.05 * i
        r = beta * mkt + rng.normal(0, 0.01, n_days)
        close = 20000 * (1 + r).cumprod()
        f = pd.DataFrame({"symbol": sym, "date": dates, "close": close, "ret": r,
                          "value": rng.uniform(5e9, 5e10, n_days),
                          "foreign_net_value": rng.normal(0, 1e9, n_days) if i < 5 else np.nan})
        frames.append(f)
        uni.append({"symbol": sym, "board": ["HOSE", "HNX", "UPCOM"][i % 3]})
    return {"prices": pd.concat(frames, ignore_index=True), "index": index,
            "universe": pd.DataFrame(uni)}


@pytest.fixture
def data():
    return make_clean_data()