"""Danh sách toàn bộ cổ phiếu trên HOSE, HNX, UPCoM lấy từ SSI (endpoint masterdata).

Chạy:  python -m portfolio_health.universe
Kết quả: data/clean/universe.csv  (cột: symbol, board, ref_price, ceiling, floor, trading_date)
"""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pandas as pd

from . import config
from .collect import fetch_pages
from .ssi_client import SSIClient, SSIError, now_vn, to_ssi_date

UNIVERSE_COLUMNS = ["symbol", "board", "ref_price", "ceiling", "floor", "trading_date"]


def parse_universe(rows: list[dict]) -> pd.DataFrame:
    """Lọc dữ liệu masterdata thành bảng cổ phiếu: mỗi mã một dòng, lấy ngày mới nhất."""
    if not rows:
        return pd.DataFrame(columns=UNIVERSE_COLUMNS)
    df = pd.DataFrame(rows)
    board_col = next((c for c in ("board", "exchange", "market") if c in df.columns), None)
    if board_col is None or "symbol" not in df.columns:
        raise SSIError("Phản hồi masterdata không có cột sàn (board) hoặc mã (symbol). "
                       f"Các cột nhận được: {list(df.columns)}")
    out = pd.DataFrame({
        "symbol": df["symbol"].astype(str).str.strip().str.upper(),
        "board": df[board_col].astype(str).str.strip().str.upper(),
        "ref_price": pd.to_numeric(df.get("refPrice"), errors="coerce"),
        "ceiling": pd.to_numeric(df.get("ceiling"), errors="coerce"),
        "floor": pd.to_numeric(df.get("floor"), errors="coerce"),
        "trading_date": df.get("tradingDate", "").astype(str),
    })
    out = out[out["board"].isin(config.UNIVERSE_BOARDS)]
    out = out[out["symbol"].str.match(config.STOCK_SYMBOL_REGEX)]
    out = out.sort_values("trading_date").drop_duplicates("symbol", keep="last")
    return out.sort_values("symbol").reset_index(drop=True)[UNIVERSE_COLUMNS]


def fetch_universe(client: SSIClient) -> pd.DataFrame:
    """Lấy masterdata của vài ngày gần nhất (đủ để gồm một phiên giao dịch gần nhất)."""
    today = now_vn().date()
    attempts = [{"from": to_ssi_date(today - timedelta(days=7)), "to": to_ssi_date(today)}, {}]
    last_error = None
    for params in attempts:
        try:
            rows = fetch_pages(client, config.EP_MASTER_DATA, params)
        except SSIError as exc:
            last_error = exc
            continue
        uni = parse_universe(rows)
        if len(uni):
            return uni
    raise SSIError(f"Không lấy được danh sách mã từ SSI ({last_error or 'không có dữ liệu'})")


def universe_path(clean_dir: Path | None = None) -> Path:
    return (clean_dir or config.CLEAN_DIR) / "universe.csv"


def load_universe(clean_dir: Path | None = None) -> pd.DataFrame | None:
    path = universe_path(clean_dir)
    if not path.exists():
        return None
    return pd.read_csv(path, dtype={"symbol": str, "board": str})


def main() -> int:
    try:
        client = SSIClient()
        client.authenticate()
        uni = fetch_universe(client)
    except SSIError as exc:
        print(f"[LỖI] {exc}")
        return 1
    config.CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    uni.to_csv(universe_path(), index=False, encoding="utf-8")
    print(f"Đã lưu {len(uni)} cổ phiếu vào {universe_path()}")
    print(uni["board"].value_counts().to_string())
    print("\nMột vài mã đầu:", ", ".join(uni["symbol"].head(12)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())