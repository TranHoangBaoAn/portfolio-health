"""Quy tắc cảnh báo: mỗi quy tắc độc lập, so một số liệu với một ngưỡng trong config."""

from __future__ import annotations

from .. import config


def _isnan(x) -> bool:
    return x is None or x != x


def _rule(name: str, value: float, threshold: float, triggered: bool, message: str, unknown: bool = False) -> dict:
    """`triggered` và `unknown` độc lập: một quy tắc có thể vừa vượt ngưỡng ở các mã đã đủ dữ liệu,
    vừa thiếu dữ liệu ở mã khác. `unknown` = chưa đủ dữ liệu để kết luận "ổn"."""
    return {"rule": name, "value": value, "threshold": threshold,
            "triggered": bool(triggered), "unknown": bool(unknown), "message": message}


def evaluate(top_symbol: str, top_weight: float, portfolio_beta: float, cash_weight: float,
             high_corr_pairs: list[tuple[str, str, float]],
             liquidity: dict[str, float], vol_portfolio: float, vol_index: float,
             limits: dict | None = None) -> list[dict]:
    """`limits` cho phép thay ngưỡng tập trung và Beta (từ thanh tham số của giao diện)."""
    conc_max = (limits or {}).get("concentration_max", config.CONCENTRATION_MAX)
    beta_max = (limits or {}).get("beta_max", config.BETA_MAX)
    known_liq = {s: v for s, v in liquidity.items() if not _isnan(v)}
    unknown_liq = [s for s, v in liquidity.items() if _isnan(v)]
    worst_liq_sym = max(known_liq, key=known_liq.get) if known_liq else ""
    worst_liq = known_liq.get(worst_liq_sym, 0.0)
    max_corr = max((c for _, _, c in high_corr_pairs), default=0.0)
    return [
        _rule("Tập trung", top_weight, conc_max, top_weight > conc_max,
              f"{top_symbol} chiếm {top_weight:.1%} tổng tài sản (ngưỡng {conc_max:.0%})"),
        _rule("Beta", portfolio_beta, beta_max, (not _isnan(portfolio_beta)) and portfolio_beta > beta_max,
              f"Beta danh mục {portfolio_beta:.2f} (ngưỡng {beta_max})" if not _isnan(portfolio_beta)
              else "Chưa tính được Beta (thị trường không biến động trong mẫu)", unknown=_isnan(portfolio_beta)),
        _rule("Biến động", vol_portfolio, vol_index,
              (not _isnan(vol_portfolio)) and (not _isnan(vol_index)) and vol_portfolio > vol_index,
              f"Độ biến động danh mục {vol_portfolio:.1%}/năm so với VN-Index {vol_index:.1%}/năm"
              if not (_isnan(vol_portfolio) or _isnan(vol_index)) else "Chưa tính được độ biến động",
              unknown=_isnan(vol_portfolio) or _isnan(vol_index)),
        _rule("Tiền mặt", cash_weight, config.CASH_MIN, cash_weight < config.CASH_MIN,
              f"Tiền mặt {cash_weight:.1%} tổng tài sản (tối thiểu {config.CASH_MIN:.0%})"),
        _rule("Tương quan", max_corr, config.CORR_MAX, len(high_corr_pairs) > 0,
              ("Cặp tương quan cao: " + ", ".join(f"{a}-{b} ({c:.2f})" for a, b, c in high_corr_pairs))
              if high_corr_pairs else f"Không cặp nào vượt {config.CORR_MAX}"),
        _rule("Thanh khoản", worst_liq, config.LIQUIDITY_MAX, worst_liq > config.LIQUIDITY_MAX,
              (f"{worst_liq_sym}: vị thế bằng {worst_liq:.2%} giá trị giao dịch bình quân "
               f"{config.LIQUIDITY_WINDOW} phiên (ngưỡng {config.LIQUIDITY_MAX:.0%})" if worst_liq_sym
               else "Chưa đánh giá được thanh khoản")
              + (f". Thiếu dữ liệu giao dịch: {', '.join(unknown_liq)}" if unknown_liq else ""),
              unknown=bool(unknown_liq)),
    ]


def overall(alerts: list[dict]) -> tuple[int, str]:
    """Đánh giá chung chỉ dựa trên SỐ quy tắc bị kích hoạt, không dùng điểm có trọng số tùy ý."""
    n = sum(a["triggered"] for a in alerts)
    has_unknown = any(a.get("unknown", False) for a in alerts)
    if n == 0:
        if has_unknown:
            return n, "Chưa đủ dữ liệu: không quy tắc nào bị kích hoạt, nhưng có quy tắc thiếu dữ liệu"
        return n, "Tốt: không quy tắc nào bị kích hoạt"
    note = " (còn quy tắc thiếu dữ liệu)" if has_unknown else ""
    if n <= 2:
        return n, f"Cần chú ý: {n} quy tắc bị kích hoạt{note}"
    return n, f"Rủi ro cao: {n} quy tắc bị kích hoạt{note}"