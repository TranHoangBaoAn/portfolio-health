"""Bước 4: ghép dữ liệu sạch + danh mục -> chỉ số, cảnh báo, kịch bản.

Chạy thử:  python -m portfolio_health.analyze
Giao diện Streamlit gọi lại các hàm `load_data()` và `run()` ở đây.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .finance import alerts as alerts_mod
from .finance import metrics as m
from .finance import stress as stress_mod


class AnalysisError(ValueError):
    """Lỗi người dùng có thể sửa được (danh mục sai, thiếu dữ liệu...). Thông báo tiếng Việt."""


def _prices_file(clean_dir: Path) -> Path:
    for name in ("prices.csv", "prices.csv.gz"):
        if (clean_dir / name).exists():
            return clean_dir / name
    raise AnalysisError("Chưa có dữ liệu giá. Chạy: python -m portfolio_health.collect "
                        "rồi python -m portfolio_health.clean")


def load_data(clean_dir: Path | str | None = None) -> dict:
    """Đọc bảng giá, VN-Index và danh sách mã. Dùng cache ở giao diện vì file có thể lớn."""
    clean_dir = Path(clean_dir or config.CLEAN_DIR)
    prices = pd.read_csv(_prices_file(clean_dir))
    index = pd.read_csv(clean_dir / "index.csv")
    uni_path = clean_dir / "universe.csv"
    universe = pd.read_csv(uni_path, dtype=str) if uni_path.exists() else None
    return {"prices": prices, "index": index, "universe": universe}


def parse_portfolio(source=None) -> tuple[pd.DataFrame, float | None]:
    """Chuẩn hóa danh mục. `source` là đường dẫn, file tải lên, DataFrame hoặc None (danh mục mẫu).

    Trả về (bảng cổ phiếu: symbol, quantity, cost_price; tiền mặt hoặc None nếu không có dòng CASH).
    """
    if source is None:
        source = config.PORTFOLIO_FILE
    df = source.copy() if isinstance(source, pd.DataFrame) else pd.read_csv(source)
    missing = {"symbol", "quantity", "cost_price"} - set(df.columns)
    if missing:
        raise AnalysisError("Danh mục thiếu cột: " + ", ".join(sorted(missing))
                            + ". Cần đủ 3 cột: symbol, quantity, cost_price.")
    df = df[["symbol", "quantity", "cost_price"]].copy()
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    df = df[~df["symbol"].isin(["", "NAN", "NONE"])]
    for col in ("quantity", "cost_price"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    cash = None
    is_cash = df["symbol"] == "CASH"
    if is_cash.any():
        cash = float((df.loc[is_cash, "quantity"] * df.loc[is_cash, "cost_price"]).sum(skipna=False))
        if not math.isfinite(cash) or cash < 0:
            raise AnalysisError("Dòng CASH không hợp lệ: tiền mặt phải là số hữu hạn và không âm.")
    df = df[~is_cash]

    bad = df[~np.isfinite(df["quantity"]) | (df["quantity"] <= 0) | ~np.isfinite(df["cost_price"]) | (df["cost_price"] <= 0)]
    if len(bad):
        raise AnalysisError("Số lượng và giá vốn phải là số dương. Kiểm tra mã: "
                            + ", ".join(bad["symbol"]))
    if df.empty:
        raise AnalysisError("Danh mục chưa có cổ phiếu nào. Hãy thêm ít nhất một mã.")

    # Mã nhập nhiều dòng: cộng số lượng, giá vốn là bình quân gia quyền
    df["cost_value"] = df["quantity"] * df["cost_price"]
    g = df.groupby("symbol", sort=False).agg(quantity=("quantity", "sum"), cost_value=("cost_value", "sum"))
    g["cost_price"] = g["cost_value"] / g["quantity"]
    return g.reset_index()[["symbol", "quantity", "cost_price"]], cash


def run(portfolio=None, *, cash: float | None = None, risk_free: float | None = None,
        concentration_max: float | None = None, beta_max: float | None = None,
        data: dict | None = None) -> dict:
    data = data or load_data()
    prices, index, universe = data["prices"], data["index"], data["universe"]
    hold, cash_in_file = parse_portfolio(portfolio)
    if cash is None:
        cash = cash_in_file if cash_in_file is not None else 0.0
    risk_free = config.RISK_FREE_RATE if risk_free is None else risk_free
    if not math.isfinite(cash) or cash < 0:
        raise AnalysisError("Tiền mặt phải là số hữu hạn và không âm. Hãy nhập số lớn hơn hoặc bằng 0.")

    known = set(prices["symbol"].unique())
    unknown = [s for s in hold["symbol"] if s not in known]
    if unknown:
        raise AnalysisError("Chưa có dữ liệu giá cho: " + ", ".join(unknown)
                            + ". Kiểm tra lại mã, hoặc bấm 'Làm mới dữ liệu SSI' (cần khóa SSI) để tải mã mới.")

    last = prices.sort_values("date").groupby("symbol").tail(1).set_index("symbol")
    as_of = str(prices["date"].max())
    hold = hold.copy()
    hold["last_price"] = hold["symbol"].map(last["close"])
    hold["market_value"] = hold["quantity"] * hold["last_price"]
    hold["cost_value"] = hold["quantity"] * hold["cost_price"]
    hold["pnl"] = hold["market_value"] - hold["cost_value"]
    hold["pnl_pct"] = hold["pnl"] / hold["cost_value"]
    total_assets = float(hold["market_value"].sum() + cash)
    hold["weight"] = hold["market_value"] / total_assets
    cash_weight = cash / total_assets
    if universe is not None:
        hold["board"] = hold["symbol"].map(dict(zip(universe["symbol"], universe["board"])))

    # Lợi suất ngày: chỉ giữ phiên mà mọi mã và VN-Index đều có số liệu
    symbols = list(hold["symbol"])
    sub = prices[prices["symbol"].isin(symbols)]
    ret = sub.pivot(index="date", columns="symbol", values="ret")[symbols]
    mkt = index.set_index("date")["ret"].rename("VNINDEX")
    data_r = ret.join(mkt, how="inner").dropna()
    if len(data_r) < config.MIN_SESSIONS:
        raise AnalysisError(f"Chỉ có {len(data_r)} phiên chung giữa các mã và VN-Index "
                            f"(cần tối thiểu {config.MIN_SESSIONS}). Có thể trong danh mục có mã mới niêm yết.")
    weights = hold.set_index("symbol")["weight"]
    r_p = m.portfolio_returns(data_r[symbols], weights)
    r_m = data_r["VNINDEX"]

    td = config.TRADING_DAYS
    stock_w = hold["market_value"] / hold["market_value"].sum()
    corr = data_r[symbols].corr()
    pairs = [(a, b, float(corr.loc[a, b])) for i, a in enumerate(corr.columns)
             for b in corr.columns[i + 1:] if corr.loc[a, b] > config.CORR_MAX]

    traded = sub.pivot(index="date", columns="symbol", values="value")
    hold["beta"] = [m.beta(data_r[s], r_m) for s in symbols]
    hold["vol_annual"] = [m.annualized_vol(data_r[s], td) for s in symbols]
    hold["liquidity_ratio"] = [m.liquidity_ratio(v, traded[s], config.LIQUIDITY_WINDOW)
                               for s, v in zip(symbols, hold["market_value"])]
    net = sub.pivot(index="date", columns="symbol", values="foreign_net_value")
    hold["foreign_net_20d"] = [float(net[s].tail(config.LIQUIDITY_WINDOW).sum(min_count=1))
                               if s in net else float("nan") for s in symbols]

    pbeta = m.beta(r_p, r_m)
    var = m.historical_var(r_p, config.VAR_LEVEL)
    metrics = {
        "as_of": as_of,
        "sessions_used": int(len(data_r)),
        "total_assets": total_assets,
        "cash": float(cash),
        "cash_weight": cash_weight,
        "pnl": float(hold["pnl"].sum()),
        "pnl_pct": float(hold["pnl"].sum() / hold["cost_value"].sum()),
        "beta": pbeta,
        "vol_annual": m.annualized_vol(r_p, td),
        "index_vol_annual": m.annualized_vol(r_m, td),
        "sharpe": m.sharpe(r_p, risk_free, td),
        "risk_free": risk_free,
        "var_95_pct": var,
        "var_95_vnd": var * total_assets,
        "hhi": m.hhi(stock_w),
        "effective_n": 1 / m.hhi(stock_w),
    }
    top = hold.loc[hold["weight"].idxmax()]
    liq = dict(zip(symbols, hold["liquidity_ratio"]))

    # Cảnh báo chất lượng dữ liệu: không để giao diện hiện ngày mới trong khi dùng giá cũ, hoặc thiếu dữ liệu mà vẫn báo "ổn"
    warnings = []
    stale = [(s, str(last.loc[s, "date"])) for s in symbols if str(last.loc[s, "date"]) < as_of]
    if stale:
        warnings.append(f"Giá chưa cập nhật tới phiên {as_of}: " + ", ".join(f"{s} (giá ngày {d})" for s, d in stale))
    unknown_liq = [s for s, v in liq.items() if v != v]
    if unknown_liq:
        warnings.append("Chưa đủ dữ liệu giao dịch để đánh giá thanh khoản: " + ", ".join(unknown_liq))
    metrics["data_warnings"] = warnings
    limits = {}
    if concentration_max is not None:
        limits["concentration_max"] = concentration_max
    if beta_max is not None:
        limits["beta_max"] = beta_max
    alerts = alerts_mod.evaluate(top["symbol"], float(top["weight"]), pbeta, cash_weight, pairs, liq,
                                 metrics["vol_annual"], metrics["index_vol_annual"], limits)
    n, label = alerts_mod.overall(alerts)
    stress = stress_mod.beta_stress(total_assets, pbeta, config.STRESS_SHOCKS)
    return {"metrics": metrics, "holdings": hold, "corr": corr, "alerts": alerts,
            "overall": {"triggered": n, "label": label}, "stress": stress,
            "portfolio_returns": r_p, "index_returns": r_m}


def main() -> int:
    res = run()
    pd.set_option("display.width", 200, "display.max_columns", 30)
    print("=== CHỈ SỐ ==="); print(json.dumps(res["metrics"], ensure_ascii=False, indent=2))
    print("\n=== DANH MỤC ==="); print(res["holdings"].round(4).to_string(index=False))
    print("\n=== TƯƠNG QUAN ==="); print(res["corr"].round(2))
    print("\n=== CẢNH BÁO ===")
    for a in res["alerts"]:
        print(("[!] " if a["triggered"] else "[ok] ") + a["rule"] + ": " + a["message"])
    print("Đánh giá chung:", res["overall"]["label"])
    print("\n=== KỊCH BẢN ===")
    for s in res["stress"]:
        print(f"VN-Index {s['market_shock']:+.0%}: danh mục {s['portfolio_change_pct']:+.1%} "
              f"({s['portfolio_change_vnd']:,.0f} đ)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())