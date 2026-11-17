"""Bước 3: làm sạch dữ liệu thô (data/raw) thành bảng sạch (data/clean).

Chạy:  python -m portfolio_health.clean

Đầu vào : data/raw/ohlc_<MÃ>.csv, data/raw/summary_<MÃ>.csv, data/raw/ohlc_VNINDEX.csv
Đầu ra  : data/clean/prices.csv   (một dòng cho mỗi mã mỗi phiên)
          data/clean/index.csv    (VN-Index theo phiên)
          data/logs/quality_report.csv   (từng vấn đề phát hiện được)
          data/logs/quality_summary.json (tóm tắt để đưa vào báo cáo)

Quy ước: cột `date` là NGÀY GIAO DỊCH theo giờ Việt Nam (Asia/Ho_Chi_Minh),
định dạng YYYY-MM-DD. Cột `fetched_at` là thời điểm tải, kèm múi giờ +07:00.
"""

from __future__ import annotations

import json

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


def _read_raw(kind: str, code: str) -> pd.DataFrame | None:
    path = config.RAW_DIR / f"{kind}_{code}.csv"
    if not path.exists():
        return None
    return pd.read_csv(path, dtype=str)


def _issue(issues: list[dict], symbol: str, date, kind: str, detail: str = "") -> None:
    issues.append({"symbol": symbol, "date": "" if date is None else str(date)[:10],
                   "issue": kind, "detail": detail})


def _prepare(df: pd.DataFrame, symbol: str, issues: list[dict]) -> pd.DataFrame:
    """Chuẩn hóa ngày, bỏ dòng trùng, ép kiểu số. Dòng hỏng bị loại và ghi vào báo cáo."""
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
                issues: list[dict]) -> pd.DataFrame:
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

    # Lợi suất ngày và cờ giá nhảy bất thường
    df["prev_close"] = df["close"].shift(1)
    df["ret"] = df["close"] / df["prev_close"] - 1
    band = config.PRICE_BAND[config.EXCHANGE.get(symbol, "HOSE")]
    df["jump_flag"] = df["ret"].abs() > band + config.JUMP_TOLERANCE
    for _, r in df[df["jump_flag"]].iterrows():
        _issue(issues, symbol, r["date"], "price_jump",
               f"thay đổi {r['ret']:+.1%} vượt biên độ ±{band:.0%}: nghi chia cổ tức/tách cổ phiếu "
               "hoặc thiếu phiên liền trước")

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
    """Mỗi mã phải có đủ các phiên mà VN-Index có."""
    sessions = set(index["date"])
    for symbol, g in prices.groupby("symbol"):
        for d in sorted(sessions - set(g["date"])):
            _issue(issues, symbol, d, "missing_session", "VN-Index có phiên này nhưng mã không có")


def run() -> dict:
    issues: list[dict] = []
    index_raw = _read_raw("ohlc", config.INDEX_CODE)
    if index_raw is None:
        raise SystemExit("Chưa có dữ liệu VNINDEX. Hãy chạy: python -m portfolio_health.collect")
    index = clean_index(config.INDEX_CODE, index_raw, issues)

    frames = []
    for symbol in config.PORTFOLIO_SYMBOLS:
        ohlc = _read_raw("ohlc", symbol)
        if ohlc is None:
            _issue(issues, symbol, None, "missing_file", "chưa tải dữ liệu mã này")
            continue
        frames.append(clean_stock(symbol, ohlc, _read_raw("summary", symbol), issues))
    prices = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=PRICE_COLUMNS)
    check_sessions(prices, index, issues)

    config.CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    prices.to_csv(config.CLEAN_DIR / "prices.csv", index=False, encoding="utf-8")
    index.to_csv(config.CLEAN_DIR / "index.csv", index=False, encoding="utf-8")
    report = pd.DataFrame(issues, columns=["symbol", "date", "issue", "detail"])
    report.to_csv(config.LOG_DIR / "quality_report.csv", index=False, encoding="utf-8")

    summary = {
        "sessions_index": int(len(index)),
        "date_range": [index["date"].min(), index["date"].max()] if len(index) else None,
        "rows_per_symbol": {s: int(n) for s, n in prices.groupby("symbol").size().items()},
        "issues_by_type": {k: int(v) for k, v in report["issue"].value_counts().items()},
        "price_jumps": report[report["issue"] == "price_jump"][["symbol", "date", "detail"]]
        .to_dict("records"),
    }
    (config.LOG_DIR / "quality_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    summary = run()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\nĐã ghi data/clean/prices.csv, data/clean/index.csv, data/logs/quality_report.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())