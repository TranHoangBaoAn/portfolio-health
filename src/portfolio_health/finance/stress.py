"""Kịch bản VN-Index giảm: ước tính lỗ theo Beta tuyến tính (chỉ mang tính tham khảo)."""

from __future__ import annotations


def beta_stress(total_assets: float, portfolio_beta: float, shocks: list[float]) -> list[dict]:
    """Lỗ ước tính = Beta danh mục x mức giảm thị trường x tổng tài sản.

    Giả định Beta không đổi và quan hệ tuyến tính; thực tế khi thị trường rơi mạnh
    tương quan thường tăng lên nên mức lỗ thật có thể lớn hơn.
    """
    out = []
    for s in shocks:
        pct = portfolio_beta * s
        out.append({"market_shock": s, "portfolio_change_pct": pct, "portfolio_change_vnd": pct * total_assets})
    return out