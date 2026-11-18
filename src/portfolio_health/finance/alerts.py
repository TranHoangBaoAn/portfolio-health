"""Quy tắc cảnh báo: mỗi quy tắc độc lập, so một số liệu với một ngưỡng trong config."""

from __future__ import annotations

from .. import config


def _rule(name: str, value: float, threshold: float, triggered: bool, message: str) -> dict:
    return {"rule": name, "value": value, "threshold": threshold,
            "triggered": bool(triggered), "message": message}


def evaluate(top_symbol: str, top_weight: float, portfolio_beta: float, cash_weight: float,
             high_corr_pairs: list[tuple[str, str, float]],
             liquidity: dict[str, float], vol_portfolio: float, vol_index: float,
             limits: dict | None = None) -> list[dict]:
    """`limits` cho phép thay ngưỡng tập trung và Beta (từ thanh tham số của giao diện)."""
    conc_max = (limits or {}).get("concentration_max", config.CONCENTRATION_MAX)
    beta_max = (limits or {}).get("beta_max", config.BETA_MAX)
    worst_liq_sym = max(liquidity, key=liquidity.get) if liquidity else ""
    worst_liq = liquidity.get(worst_liq_sym, 0.0)
    max_corr = max((c for _, _, c in high_corr_pairs), default=0.0)
    return [
        _rule("Tập trung", top_weight, conc_max, top_weight > conc_max,
              f"{top_symbol} chiếm {top_weight:.1%} tổng tài sản (ngưỡng {conc_max:.0%})"),
        _rule("Beta", portfolio_beta, beta_max, portfolio_beta > beta_max,
              f"Beta danh mục {portfolio_beta:.2f} (ngưỡng {beta_max})"),
        _rule("Biến động", vol_portfolio, vol_index, vol_portfolio > vol_index,
              f"Độ biến động danh mục {vol_portfolio:.1%}/năm so với VN-Index {vol_index:.1%}/năm"),
        _rule("Tiền mặt", cash_weight, config.CASH_MIN, cash_weight < config.CASH_MIN,
              f"Tiền mặt {cash_weight:.1%} tổng tài sản (tối thiểu {config.CASH_MIN:.0%})"),
        _rule("Tương quan", max_corr, config.CORR_MAX, len(high_corr_pairs) > 0,
              ("Cặp tương quan cao: " + ", ".join(f"{a}-{b} ({c:.2f})" for a, b, c in high_corr_pairs))
              if high_corr_pairs else f"Không cặp nào vượt {config.CORR_MAX}"),
        _rule("Thanh khoản", worst_liq, config.LIQUIDITY_MAX, worst_liq > config.LIQUIDITY_MAX,
              f"{worst_liq_sym}: vị thế bằng {worst_liq:.2%} giá trị giao dịch bình quân "
              f"{config.LIQUIDITY_WINDOW} phiên (ngưỡng {config.LIQUIDITY_MAX:.0%})"),
    ]


def overall(alerts: list[dict]) -> tuple[int, str]:
    """Đánh giá chung chỉ dựa trên SỐ quy tắc bị kích hoạt, không dùng điểm có trọng số tùy ý."""
    n = sum(a["triggered"] for a in alerts)
    if n == 0:
        return n, "Tốt: không quy tắc nào bị kích hoạt"
    if n <= 2:
        return n, f"Cần chú ý: {n} quy tắc bị kích hoạt"
    return n, f"Rủi ro cao: {n} quy tắc bị kích hoạt"