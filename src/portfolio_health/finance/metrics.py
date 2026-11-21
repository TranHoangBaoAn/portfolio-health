"""Các chỉ số rủi ro và hiệu quả. Mỗi hàm nhận số liệu vào, trả số ra.

Mọi công thức được ghi rõ ở đây để đối chiếu với Excel và đưa vào báo cáo.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def portfolio_returns(returns: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """Lợi suất ngày của danh mục = tổng (tỷ trọng x lợi suất từng mã).

    `weights` là tỷ trọng so với TỔNG TÀI SẢN (gồm cả tiền mặt); phần tiền mặt coi như lợi suất 0.
    Cách tính giữ tỷ trọng hiện tại cố định cho cả giai đoạn quan sát.
    """
    return (returns[weights.index] * weights).sum(axis=1)


def annualized_vol(r: pd.Series, trading_days: int) -> float:
    """Độ biến động theo năm = độ lệch chuẩn mẫu của lợi suất ngày x căn(số phiên/năm)."""
    return float(r.std(ddof=1) * np.sqrt(trading_days))


def beta(r_asset: pd.Series, r_market: pd.Series) -> float:
    """Beta = Cov(lợi suất tài sản, lợi suất thị trường) / Var(lợi suất thị trường)."""
    c = np.cov(r_asset.to_numpy(), r_market.to_numpy(), ddof=1)
    if not np.isfinite(c[1, 1]) or c[1, 1] == 0:   # thị trường không biến động: Beta không xác định
        return float("nan")
    return float(c[0, 1] / c[1, 1])


def sharpe(r: pd.Series, risk_free: float, trading_days: int) -> float:
    """Sharpe = (lợi suất bình quân năm - lãi suất phi rủi ro) / độ biến động năm."""
    vol = annualized_vol(r, trading_days)
    if not np.isfinite(vol) or vol == 0:           # không biến động: Sharpe không xác định
        return float("nan")
    return float((r.mean() * trading_days - risk_free) / vol)


def historical_var(r: pd.Series, level: float) -> float:
    """VaR lịch sử 1 ngày: mức lỗ (số dương) bị vượt chỉ ở (1-level) số phiên tệ nhất."""
    # Quy ước: VaR là mức lỗ không âm. Nếu mọi phiên trong mẫu đều có lãi thì VaR = 0.
    return float(max(-np.percentile(r.to_numpy(), (1 - level) * 100), 0.0))


def hhi(weights) -> float:
    """Chỉ số Herfindahl-Hirschman = tổng bình phương tỷ trọng (đã chuẩn hóa tổng bằng 1)."""
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    return float((w ** 2).sum())


def liquidity_ratio(position_value: float, traded_value: pd.Series, window: int) -> float:
    """Vị thế / giá trị giao dịch bình quân `window` phiên gần nhất (cùng đơn vị tiền)."""
    adv = float(traded_value.dropna().tail(window).mean())
    return position_value / adv if adv > 0 else float("nan")