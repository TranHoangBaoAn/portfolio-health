"""Bước 2: tải dữ liệu từ SSI về thư mục data/raw (CSV).

Chạy:  python -m portfolio_health.collect
       python -m portfolio_health.collect --full      (tải lại toàn bộ 12 tháng)

Mỗi mã có 2 file thô:
  data/raw/ohlc_<MÃ>.csv      nến ngày: open, high, low, close, volume, value
  data/raw/summary_<MÃ>.csv   tóm tắt giao dịch ngày: có khối ngoại mua/bán
Chỉ số VNINDEX có data/raw/ohlc_VNINDEX.csv.

Chạy lại nhiều lần vẫn an toàn: dữ liệu mới được gộp vào file cũ, dòng trùng
(cùng mã, cùng ngày) giữ bản tải sau cùng. Mọi lần gọi được ghi vào data/logs/update_log.csv.
"""

from __future__ import annotations

import argparse
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from . import config
from .ssi_client import (
    SSIClient,
    SSIError,
    extract_rows,
    find_key,
    now_vn,
    to_ssi_date,
    to_ssi_end,
    to_ssi_start,
)

LOG_COLUMNS = ["timestamp", "endpoint", "symbol", "status", "rows", "message"]
MAX_PAGES = 50


def _append_log(endpoint: str, symbol: str, status: str, rows: int, message: str = "") -> None:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = config.LOG_DIR / "update_log.csv"
    row = pd.DataFrame([[now_vn().isoformat(), endpoint, symbol, status, rows, message]],
                       columns=LOG_COLUMNS)
    row.to_csv(path, mode="a", header=not path.exists(), index=False, encoding="utf-8")


def fetch_pages(client: SSIClient, path: str, params: dict) -> list[dict]:
    """Gọi liên tục từng trang cho đến hết dữ liệu."""
    size = config.PAGE_SIZE
    out: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        payload = client.get(path, params={**params, "pageIndex": page, "pageSize": size})
        rows = extract_rows(payload)
        out.extend(rows)
        pages_count = find_key(payload, "pagesCount") if isinstance(payload, dict) else None
        if not rows:
            break
        if pages_count is not None:
            if page >= int(pages_count):
                break
        elif len(rows) < size:
            break
    return out


def _build_request(kind: str, code: str, start: date, end: date) -> tuple[str, dict]:
    if kind == "ohlc":
        return config.EP_OHLC, {"symbol": code, "from": to_ssi_start(start),
                                "to": to_ssi_end(end), "timeFrame": "1d"}
    if kind == "summary":
        return config.EP_SECURITIES_SUMMARY, {"symbol": code, "from": to_ssi_date(start),
                                              "to": to_ssi_date(end)}
    raise ValueError(f"kind không hợp lệ: {kind}")


def raw_path(kind: str, code: str) -> Path:
    return config.RAW_DIR / f"{kind}_{code}.csv"


def _read_existing(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    try:
        return pd.read_csv(path, dtype=str)
    except (pd.errors.EmptyDataError, OSError):
        return None


def _start_date(existing: pd.DataFrame | None, today: date, full: bool, days: int) -> date:
    if full or existing is None or existing.empty or "tradingDate" not in existing:
        return today - timedelta(days=days)
    last = datetime.strptime(existing["tradingDate"].max(), "%Y/%m/%d").date()
    return last - timedelta(days=config.OVERLAP_DAYS)


def collect_one(client: SSIClient, kind: str, code: str, *, full: bool = False,
                days: int = config.HISTORY_DAYS) -> dict:
    """Tải một nhóm dữ liệu của một mã, gộp vào file thô. Trả về thông tin tóm tắt."""
    today = now_vn().date()
    path = raw_path(kind, code)
    existing = _read_existing(path)
    start = _start_date(existing, today, full, days)
    endpoint, params = _build_request(kind, code, start, today)

    try:
        rows = fetch_pages(client, endpoint, params)
    except SSIError as exc:
        _append_log(endpoint, code, "error", 0, str(exc))
        return {"file": path.name, "ok": False, "error": str(exc)}

    if not rows:
        _append_log(endpoint, code, "empty", 0, f"{to_ssi_date(start)} -> {to_ssi_date(today)}")
        return {"file": path.name, "ok": existing is not None, "new_rows": 0,
                "total": 0 if existing is None else len(existing),
                "error": None if existing is not None else "không có dữ liệu"}

    new = pd.DataFrame(rows).astype(str)
    new["fetched_at"] = now_vn().isoformat()
    merged = new if existing is None else pd.concat([existing, new], ignore_index=True)
    merged = merged.drop_duplicates(subset=["symbol", "tradingDate"], keep="last")
    merged = merged.sort_values("tradingDate").reset_index(drop=True)

    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    merged.to_csv(path, index=False, encoding="utf-8")
    _append_log(endpoint, code, "ok", len(rows), f"{to_ssi_date(start)} -> {to_ssi_date(today)}")
    return {"file": path.name, "ok": True, "new_rows": len(rows), "total": len(merged),
            "first": merged["tradingDate"].iloc[0], "last": merged["tradingDate"].iloc[-1],
            "error": None}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tải dữ liệu SSI về data/raw")
    parser.add_argument("--symbols", nargs="+", default=config.PORTFOLIO_SYMBOLS)
    parser.add_argument("--full", action="store_true", help="tải lại toàn bộ, bỏ qua dữ liệu cũ")
    parser.add_argument("--days", type=int, default=config.HISTORY_DAYS)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")

    try:
        client = SSIClient()
        client.authenticate()
    except SSIError as exc:
        print(f"[LỖI XÁC THỰC] {exc}")
        return 1

    jobs = [("ohlc", s) for s in args.symbols] + [("summary", s) for s in args.symbols]
    jobs.append(("ohlc", config.INDEX_CODE))

    failed = 0
    print(f"{'file':26} {'mới':>5} {'tổng':>5}  khoảng ngày")
    for kind, code in jobs:
        res = collect_one(client, kind, code, full=args.full, days=args.days)
        if res["ok"] and res.get("first"):
            print(f"{res['file']:26} {res['new_rows']:>5} {res['total']:>5}  {res['first']} -> {res['last']}")
        elif res["ok"]:
            print(f"{res['file']:26} {0:>5} {res['total']:>5}  (không có dòng mới)")
        else:
            failed += 1
            print(f"{res['file']:26} LỖI: {res['error']}")
    print("\nXong." if not failed else f"\n{failed} nhóm dữ liệu bị lỗi, xem data/logs/update_log.csv")
    return 0 if not failed else 2


if __name__ == "__main__":
    raise SystemExit(main())