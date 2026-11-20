"""Backtest đơn giản cho báo cáo: các con số rủi ro của công cụ có "đoán đúng" quá khứ không?

Chạy:  python -m portfolio_health.backtest
       python -m portfolio_health.backtest --window 60 --shock -0.015

Giữ tỷ trọng hiện tại cố định (giống cách công cụ tính), mỗi ngày chỉ dùng số liệu
CÁC PHIÊN TRƯỚC ĐÓ để dự đoán phiên đó (không nhìn trước tương lai). Hai phép thử:
  1. VaR 95%: lỗ thực tế vượt VaR bao nhiêu % số phiên? Kỳ vọng khoảng 5%. Có kiểm định Kupiec.
  2. Beta: ngày VN-Index giảm mạnh, danh mục dự đoán (Beta x lợi suất VN-Index) so với thực tế.
Kết quả lưu ở data/backtest/ để chèn vào báo cáo.
"""

from __future__ import annotations

import argparse
import math

import numpy as np
import pandas as pd

from . import analyze, config
from .finance import metrics as m


def kupiec_pvalue(n: int, x: int, p: float) -> float:
    """Kiểm định Kupiec (POF): số lần vượt VaR x trên n phiên có khớp xác suất p không?"""
    if n == 0:
        return float("nan")
    ph = x / n
    if x in (0, n):
        ll_h = n * np.log(1 - p) if x == 0 else n * np.log(p)
        ll_a = 0.0
    else:
        ll_h = (n - x) * np.log(1 - p) + x * np.log(p)
        ll_a = (n - x) * np.log(1 - ph) + x * np.log(ph)
    lr = max(-2 * (ll_h - ll_a), 0.0)
    return float(math.erfc(math.sqrt(lr / 2)))   # phần đuôi của phân phối khi-bình-phương, 1 bậc tự do


def run(portfolio=None, window: int = 60, shock: float = -0.015, var_level: float | None = None) -> dict:
    var_level = var_level or config.VAR_LEVEL
    res = analyze.run(portfolio)                       # lấy tỷ trọng hiện tại
    hold = res["holdings"].set_index("symbol")
    data = analyze.load_data()
    syms = list(hold.index)
    px = data["prices"]
    ret = px[px["symbol"].isin(syms)].pivot(index="date", columns="symbol", values="ret")[syms]
    mkt = data["index"].set_index("date")["ret"].rename("VNINDEX")
    d = ret.join(mkt, how="inner").dropna()
    r_p = m.portfolio_returns(d[syms], hold["weight"])
    r_m = d["VNINDEX"]
    n_all = len(d)
    if n_all <= window + 10:
        raise analyze.AnalysisError(f"Chỉ có {n_all} phiên, cần nhiều hơn {window + 10} để backtest.")

    rows = []
    for i in range(window, n_all):
        past_p, past_m = r_p.iloc[i - window:i], r_m.iloc[i - window:i]
        var = m.historical_var(past_p, var_level)
        b = m.beta(past_p, past_m)
        rows.append({"date": d.index[i], "port_ret": r_p.iloc[i], "mkt_ret": r_m.iloc[i],
                     "var_pred": var, "beta_pred": b, "ret_pred_beta": b * r_m.iloc[i],
                     "var_breach": bool(-r_p.iloc[i] > var)})
    bt = pd.DataFrame(rows)

    n, x = len(bt), int(bt["var_breach"].sum())
    p = 1 - var_level
    down = bt[bt["mkt_ret"] <= shock]
    out = {
        "window": window, "sessions_tested": n, "first_date": str(bt["date"].iloc[0]), "last_date": str(bt["date"].iloc[-1]),
        "var_level": var_level, "breaches": x, "breach_rate": x / n, "expected_rate": p,
        "kupiec_p": kupiec_pvalue(n, x, p),
        "beta_corr": float(np.corrcoef(bt["ret_pred_beta"], bt["port_ret"])[0, 1]),
        "beta_mae": float((bt["ret_pred_beta"] - bt["port_ret"]).abs().mean()),
        "shock": shock, "down_days": int(len(down)),
        "down_pred_mean": float(down["ret_pred_beta"].mean()) if len(down) else float("nan"),
        "down_actual_mean": float(down["port_ret"].mean()) if len(down) else float("nan"),
    }
    return {"summary": out, "detail": bt}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Backtest VaR và Beta cho danh mục hiện tại")
    ap.add_argument("--window", type=int, default=60, help="số phiên dùng để ước lượng (mặc định 60)")
    ap.add_argument("--shock", type=float, default=-0.015, help="ngày VN-Index giảm tối thiểu để so Beta (mặc định -1,5 phần trăm)")
    args = ap.parse_args(argv)
    try:
        r = run(window=args.window, shock=args.shock)
    except analyze.AnalysisError as e:
        print("Lỗi:", e)
        return 1
    s, bt = r["summary"], r["detail"]
    out_dir = config.PROJECT_ROOT / "data" / "backtest"
    out_dir.mkdir(parents=True, exist_ok=True)
    bt.to_csv(out_dir / "backtest_detail.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame([s]).T.rename(columns={0: "value"}).to_csv(out_dir / "backtest_summary.csv", encoding="utf-8-sig")

    print(f"Backtest {s['sessions_tested']} phiên ({s['first_date']} đến {s['last_date']}), ước lượng bằng {s['window']} phiên trước đó")
    print("--- 1. VaR 95% ---")
    print(f"Số lần lỗ vượt VaR : {s['breaches']} / {s['sessions_tested']} = {s['breach_rate']:.1%} (kỳ vọng {s['expected_rate']:.0%})")
    print(f"Kiểm định Kupiec p : {s['kupiec_p']:.3f}  ({'không bác bỏ: VaR khớp' if s['kupiec_p'] >= 0.05 else 'bị bác bỏ: VaR lệch so với kỳ vọng'}, mức 5%)")
    print("--- 2. Beta ---")
    print(f"Tương quan dự đoán và thực tế : {s['beta_corr']:.3f}")
    print(f"Sai số tuyệt đối trung bình   : {s['beta_mae']:.4%} / ngày")
    print(f"Ngày VN-Index <= {s['shock']:.1%}: {s['down_days']} ngày; danh mục dự đoán {s['down_pred_mean']:.2%}, thực tế {s['down_actual_mean']:.2%}")
    print(f"Chi tiết: {out_dir / 'backtest_detail.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())