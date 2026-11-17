"""Bước 4: ghép dữ liệu sạch + danh mục -> chỉ số, cảnh báo, kịch bản.

Chạy thử:  python -m portfolio_health.analyze
Giao diện Streamlit (bước sau) gọi lại hàm `run()` ở đây.
"""

from __future__ import annotations

import json

import pandas as pd

from . import config
from .finance import alerts as alerts_mod
from .finance import metrics as m
from .finance import stress as stress_mod


def load_inputs(portfolio_path=None):
    prices = pd.read_csv(config.CLEAN_DIR / "prices.csv")
    index = pd.read_csv(config.CLEAN_DIR / "index.csv")
    pf = pd.read_csv(portfolio_path or config.PORTFOLIO_FILE)
    return prices, index, pf


def run(portfolio_path=None) -> dict:
    prices, index, pf = load_inputs(portfolio_path)
    cash = float(pf.loc[pf["symbol"] == "CASH", "quantity"].mul(
        pf.loc[pf["symbol"] == "CASH", "cost_price"]).sum())
    hold = pf[pf["symbol"] != "CASH"].copy()

    last = prices.sort_values("date").groupby("symbol").tail(1).set_index("symbol")
    as_of = str(prices["date"].max())
    hold["last_price"] = hold["symbol"].map(last["close"])
    hold["market_value"] = hold["quantity"] * hold["last_price"]
    hold["cost_value"] = hold["quantity"] * hold["cost_price"]
    hold["pnl"] = hold["market_value"] - hold["cost_value"]
    hold["pnl_pct"] = hold["pnl"] / hold["cost_value"]
    total_assets = float(hold["market_value"].sum() + cash)
    hold["weight"] = hold["market_value"] / total_assets
    cash_weight = cash / total_assets

    # Lợi suất ngày: chỉ giữ phiên mà mọi mã và VN-Index đều có số liệu
    ret = prices.pivot(index="date", columns="symbol", values="ret")[list(hold["symbol"])]
    mkt = index.set_index("date")["ret"].rename("VNINDEX")
    data = ret.join(mkt, how="inner").dropna()
    weights = hold.set_index("symbol")["weight"]
    r_p = m.portfolio_returns(data[list(hold["symbol"])], weights)
    r_m = data["VNINDEX"]

    td = config.TRADING_DAYS
    stock_w = hold["market_value"] / hold["market_value"].sum()
    corr = data[list(hold["symbol"])].corr()
    pairs = [(a, b, float(corr.loc[a, b])) for i, a in enumerate(corr.columns)
             for b in corr.columns[i + 1:] if corr.loc[a, b] > config.CORR_MAX]

    traded = prices.pivot(index="date", columns="symbol", values="value")
    hold["beta"] = [m.beta(data[s], r_m) for s in hold["symbol"]]
    hold["vol_annual"] = [m.annualized_vol(data[s], td) for s in hold["symbol"]]
    hold["liquidity_ratio"] = [m.liquidity_ratio(v, traded[s], config.LIQUIDITY_WINDOW)
                               for s, v in zip(hold["symbol"], hold["market_value"])]
    net = prices.pivot(index="date", columns="symbol", values="foreign_net_value")
    hold["foreign_net_20d"] = [float(net[s].tail(config.LIQUIDITY_WINDOW).sum()) for s in hold["symbol"]]

    pbeta = m.beta(r_p, r_m)
    var = m.historical_var(r_p, config.VAR_LEVEL)
    metrics = {
        "as_of": as_of,
        "sessions_used": int(len(data)),
        "total_assets": total_assets,
        "cash": cash,
        "cash_weight": cash_weight,
        "pnl": float(hold["pnl"].sum()),
        "pnl_pct": float(hold["pnl"].sum() / hold["cost_value"].sum()),
        "beta": pbeta,
        "vol_annual": m.annualized_vol(r_p, td),
        "index_vol_annual": m.annualized_vol(r_m, td),
        "sharpe": m.sharpe(r_p, config.RISK_FREE_RATE, td),
        "var_95_pct": var,
        "var_95_vnd": var * total_assets,
        "hhi": m.hhi(stock_w),
        "effective_n": 1 / m.hhi(stock_w),
    }
    top = hold.loc[hold["weight"].idxmax()]
    liq = dict(zip(hold["symbol"], hold["liquidity_ratio"]))
    alerts = alerts_mod.evaluate(top["symbol"], float(top["weight"]), pbeta, cash_weight, pairs, liq,
                                 metrics["vol_annual"], metrics["index_vol_annual"])    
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