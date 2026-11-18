"""Bước 3: làm sạch dữ liệu thô (data/raw) thành bảng sạch (data/clean).

Chạy:  python -m portfolio_health.clean
       python -m portfolio_health.clean --export-sample   (thêm: xuất bản nhỏ gọn vào data_sample/)

Đầu vào : data/raw/ohlc_<MÃ>.csv (mọi mã đã tải), data/raw/summary_<MÃ>.csv (nếu có),
          data/raw/ohlc_VNINDEX.csv, data/clean/universe.csv (nếu có, để biết sàn của từng mã)
Đầu ra  : data/clean/prices.csv   (một dòng cho mỗi mã mỗi phiên)
          data/clean/index.csv    (VN-Index theo phiên)
          data/logs/quality_report.csv   (từng vấn đề phát hiện được)
          data/logs/quality_summary.json (tóm tắt để đưa vào báo cáo)

Quy ước: cột `date` là NGÀY GIAO DỊCH theo giờ Việt Nam (Asia/Ho_Chi_Minh),
định dạng YYYY-MM-DD. Cột `fetched_at` là thời điểm tải, kèm múi giờ +07:00.
"""

from __future__ import annotations

import argparse
import json
import shutil

import pandas as pd

from . import config

OHLC_NUM = ["open", "high", "low", "close", "volume", "value"]
FOREIGN_MAP = {
    "totalForeignBuy": "foreign_buy_vol",
    "totalForeignSell": "foreign_sell_vol",
    "totalForeignBuyValue": "foreign_buy_value",
    "totalForeignSellValue": "foreign_sell_value",
}
PRICE_COLUMNS = ["date", "symbol", "open", "high", "low", "close", "volume", "value",
                 "foreign_buy_vol", "foreign_sell_vol", "foreign_buy_value", "foreign_sell_value",
                 "foreign_net_value", "prev_close", "ret", "jump_flag", "fetched_at"]
INDEX_COLUMNS = ["date", "index_code", "open", "high", "low", "close", "ret", "volume", "fetched_at"]
MAX_LISTED_JUMPS = 30


def _read_raw(kind: str, code: str) -> pd.DataFrame | None:
    path = config.RAW_DIR / f"{kind}_{code}.csv"
    if not path.exists():
        return None
    return pd.read_csv(path, dtype=str)


def _issue(issues: list[dict], symbol: str, date, kind: str, detail: str = "") -> None:
    issues.append({"symbol": symbol, "date": "" if date is None else str(date)[:10],
                   "issue": kind, "detail": detail})


def _prepare(df: pd.DataFrame, symbol: str, issues: list[dict]) -> pd.DataFrame:
    """Chuẩn hóa ngày, bỏ dòng trùng. Dòng hỏng bị loại và ghi vào báo cáo."""
    df = df.copy()
    df["date"] = pd.to_datetime(df["tradingDate"], format="%Y/%m/%d", errors="coerce")
    for _, row in df[df["date"].isna()].iterrows():
        _issue(issues, symbol, None, "bad_date", str(row.get("tradingDate")))
    df = df[df["date"].notna()]

    dup = df.duplicated(subset=["date"], keep="last")
    for d in df.loc[dup, "date"]:
        _issue(issues, symbol, d, "duplicate", "giữ bản tải sau cùng")
    df = df[~dup]
    return df.sort_values("date").reset_index(drop=True)


def clean_stock(symbol: str, ohlc: pd.DataFrame, summary: pd.DataFrame | None,
                issues: list[dict], board: str = "HOSE") -> pd.DataFrame:
    df = _prepare(ohlc, symbol, issues)
    for col in OHLC_NUM:
        df[col] = pd.to_numeric(df.get(col), errors="coerce")

    bad = df[OHLC_NUM[:4]].isna().any(axis=1) | (df["close"] <= 0)
    for d in df.loc[bad, "date"]:
        _issue(issues, symbol, d, "missing_or_invalid_price", "loại khỏi bảng sạch")
    df = df[~bad].reset_index(drop=True)

    for _, r in df[(df["high"] < df["low"]) | (df["close"] > df["high"]) | (df["close"] < df["low"])].iterrows():
        _issue(issues, symbol, r["date"], "ohlc_inconsistent", "high/low/close mâu thuẫn")
    for d in df.loc[df["volume"].fillna(0) <= 0, "date"]:
        _issue(issues, symbol, d, "zero_volume", "khối lượng bằng 0 hoặc thiếu")

    # Khối ngoại từ bảng tóm tắt (nếu có)
    for col in FOREIGN_MAP.values():
        df[col] = float("nan")
    if summary is not None and not summary.empty:
        s = _prepare(summary, symbol, [])
        for raw_col, new_col in FOREIGN_MAP.items():
            if raw_col in s:
                s[new_col] = pd.to_numeric(s[raw_col], errors="coerce")
        keep = ["date"] + [c for c in FOREIGN_MAP.values() if c in s]
        df = df.drop(columns=list(FOREIGN_MAP.values())).merge(s[keep], on="date", how="left")
    df["foreign_net_value"] = df["foreign_buy_value"] - df["foreign_sell_value"]

    # Lợi suất ngày và cờ giá nhảy bất thường (theo biên độ của sàn)
    df["prev_close"] = df["close"].shift(1)
    df["ret"] = df["close"] / df["prev_close"] - 1
    band = config.PRICE_BAND.get(board, config.PRICE_BAND["HOSE"])
    df["jump_flag"] = df["ret"].abs() > band + config.JUMP_TOLERANCE
    for _, r in df[df["jump_flag"]].iterrows():
        _issue(issues, symbol, r["date"], "price_jump",
               f"thay đổi {r['ret']:+.1%} vượt biên độ ±{band:.0%} ({board}): nghi chia cổ tức/"
               "tách cổ phiếu hoặc thiếu phiên liền trước")

    df["symbol"] = symbol
    df["date"] = df["date"].dt.strftime("%Y-%m-%d")
    return df[PRICE_COLUMNS]


def clean_index(code: str, ohlc: pd.DataFrame, issues: list[dict]) -> pd.DataFrame:
    df = _prepare(ohlc, code, issues)
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df.get(col), errors="coerce")
    bad = df["close"].isna() | (df["close"] <= 0)
    for d in df.loc[bad, "date"]:
        _issue(issues, code, d, "missing_or_invalid_price", "loại khỏi bảng sạch")
    df = df[~bad].reset_index(drop=True)
    df["ret"] = df["close"].pct_change()
    df["index_code"] = code
    df["date"] = df["date"].dt.strftime("%Y-%m-%d")
    return df[INDEX_COLUMNS]


def check_sessions(prices: pd.DataFrame, index: pd.DataFrame, issues: list[dict]) -> None:
    """Trong khoảng từ phiên đầu đến phiên cuối của mỗi mã, phải có đủ các phiên VN-Index có.

    Mỗi mã chỉ ghi MỘT dòng báo cáo (kèm số phiên thiếu), vì có thể có hàng trăm mã.
    """
    sessions = sorted(set(index["date"]))
    for symbol, g in prices.groupby("symbol"):
        have = set(g["date"])
        lo, hi = g["date"].min(), g["date"].max()
        missing = [d for d in sessions if lo <= d <= hi and d not in have]
        if missing:
            shown = ", ".join(missing[:5]) + (" ..." if len(missing) > 5 else "")
            _issue(issues, symbol, missing[0], "missing_session",
                   f"thiếu {len(missing)} phiên mà VN-Index có: {shown}")


def _symbols_in_raw() -> list[str]:
    index_name = f"ohlc_{config.INDEX_CODE}.csv"
    names = [p.name for p in config.RAW_DIR.glob("ohlc_*.csv") if p.name != index_name]
    return sorted(n[len("ohlc_"):-len(".csv")] for n in names)


def _board_map() -> dict[str, str]:
    path = config.CLEAN_DIR / "universe.csv"
    if not path.exists():
        return {}
    uni = pd.read_csv(path, dtype=str)
    return dict(zip(uni["symbol"], uni["board"]))


def run() -> dict:
    issues: list[dict] = []
    index_raw = _read_raw("ohlc", config.INDEX_CODE)
    if index_raw is None:
        raise SystemExit("Chưa có dữ liệu VNINDEX. Hãy chạy: python -m portfolio_health.collect")
    index = clean_index(config.INDEX_CODE, index_raw, issues)

    boards = _board_map()
    frames = []
    for symbol in _symbols_in_raw():
        board = boards.get(symbol) or config.EXCHANGE.get(symbol, "HOSE")
        frames.append(clean_stock(symbol, _read_raw("ohlc", symbol), _read_raw("summary", symbol),
                                  issues, board))
    prices = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=PRICE_COLUMNS)
    check_sessions(prices, index, issues)

    config.CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    prices.to_csv(config.CLEAN_DIR / "prices.csv", index=False, encoding="utf-8")
    index.to_csv(config.CLEAN_DIR / "index.csv", index=False, encoding="utf-8")
    report = pd.DataFrame(issues, columns=["symbol", "date", "issue", "detail"])
    report.to_csv(config.LOG_DIR / "quality_report.csv", index=False, encoding="utf-8")

    jumps = report[report["issue"] == "price_jump"]
    summary = {
        "sessions_index": int(len(index)),
        "date_range": [index["date"].min(), index["date"].max()] if len(index) else None,
        "symbols_cleaned": int(prices["symbol"].nunique()) if len(prices) else 0,
        "rows_total": int(len(prices)),
        "symbols_with_foreign_flow": int(prices.loc[prices["foreign_net_value"].notna(), "symbol"].nunique())
        if len(prices) else 0,
        # chỉ liệt kê số dòng từng mã khi danh sách ngắn (tránh in hàng nghìn mã)
        "rows_per_symbol": ({k: int(v) for k, v in prices.groupby("symbol").size().items()}
                            if 0 < prices["symbol"].nunique() <= 30 else {}),
        "issues_by_type": {k: int(v) for k, v in report["issue"].value_counts().items()},
        "price_jumps_total": int(len(jumps)),
        "price_jumps_listed": jumps[["symbol", "date", "detail"]].head(MAX_LISTED_JUMPS).to_dict("records"),
    }
    (config.LOG_DIR / "quality_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def export_sample() -> None:
    """Xuất bản dữ liệu sạch gọn nhẹ vào data_sample/ để nộp kèm bài (thầy chạy được không cần khóa)."""
    config.SAMPLE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    prices = pd.read_csv(config.CLEAN_DIR / "prices.csv")
    prices.to_csv(config.SAMPLE_DATA_DIR / "prices.csv.gz", index=False, compression="gzip")
    for name in ("index.csv", "universe.csv"):
        src = config.CLEAN_DIR / name
        if src.exists():
            shutil.copy(src, config.SAMPLE_DATA_DIR / name)
    qs = config.LOG_DIR / "quality_summary.json"
    if qs.exists():
        shutil.copy(qs, config.SAMPLE_DATA_DIR / "quality_summary.json")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Làm sạch dữ liệu thô")
    parser.add_argument("--export-sample", action="store_true",
                        help="xuất bản nhỏ gọn vào data_sample/ để nộp kèm bài")
    args = parser.parse_args(argv)
    summary = run()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\nĐã ghi data/clean/prices.csv, data/clean/index.csv, data/logs/quality_report.csv")
    if args.export_sample:
        export_sample()
        print(f"Đã xuất bản nộp bài vào {config.SAMPLE_DATA_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())