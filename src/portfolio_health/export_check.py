"""Xuất dữ liệu 1 mã + VN-Index ra CSV để đối chiếu bằng Excel (kiểm chứng công thức).

Chạy:  python -m portfolio_health.export_check --symbol FPT --sessions 60
Kết quả: data/check/check_FPT.csv (chỉ có ngày và giá đóng cửa) và in ra con số
do chương trình tính (biến động năm, Beta) để bạn so với con số tính bằng Excel.
"""

from __future__ import annotations

import argparse

import numpy as np

from . import analyze, config


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Xuất dữ liệu để đối chiếu Excel")
    ap.add_argument("--symbol", default="FPT")
    ap.add_argument("--sessions", type=int, default=60, help="số phiên gần nhất (mặc định 60)")
    args = ap.parse_args(argv)

    data = analyze.load_data()
    sym = args.symbol.upper()
    px = data["prices"]
    px = px[px["symbol"] == sym][["date", "close", "ret"]].rename(columns={"close": f"{sym}_close", "ret": "ret_app"})
    ix = data["index"][["date", "close", "ret"]].rename(columns={"close": "VNINDEX_close", "ret": "ret_idx_app"})
    df = px.merge(ix, on="date", how="inner").sort_values("date").tail(args.sessions + 1).reset_index(drop=True)
    if len(df) < 3:
        print(f"Không đủ dữ liệu cho {sym}.")
        return 1

    out_dir = config.PROJECT_ROOT / "data" / "check"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"check_{sym}.csv"
    df[["date", f"{sym}_close", "VNINDEX_close"]].to_csv(path, index=False, encoding="utf-8-sig")

    r_s = df["ret_app"].iloc[1:].astype(float)
    r_m = df["ret_idx_app"].iloc[1:].astype(float)
    vol = r_s.std(ddof=1) * np.sqrt(config.TRADING_DAYS)
    beta = np.cov(r_s, r_m, ddof=1)[0, 1] / np.var(r_m, ddof=1)
    print(f"Đã lưu {path} ({len(df)} dòng giá, {len(df) - 1} lợi suất ngày)")
    print(f"Khoảng ngày: {df['date'].iloc[0]} đến {df['date'].iloc[-1]}")
    print("--- Số của chương trình (để so với Excel) ---")
    print(f"Lợi suất ngày trung bình : {r_s.mean():.6f}")
    print(f"Biến động năm của {sym}   : {vol:.6f}")
    print(f"Beta {sym} so với VN-Index: {beta:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())