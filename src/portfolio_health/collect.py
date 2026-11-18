"""Bước 2: tải dữ liệu từ SSI về thư mục data/raw (CSV).

Chạy:  python -m portfolio_health.collect                 (5 mã mẫu + VN-Index)
       python -m portfolio_health.collect --all           (toàn bộ cổ phiếu, mất vài phút)
       python -m portfolio_health.collect --symbols FPT VCB
       python -m portfolio_health.collect --full          (tải lại toàn bộ 12 tháng)

Mỗi mã có file thô:
  data/raw/ohlc_<MÃ>.csv      nến ngày: open, high, low, close, volume, value
  data/raw/summary_<MÃ>.csv   tóm tắt giao dịch ngày, có khối ngoại mua/bán (chỉ với mã được chọn)
Chỉ số VNINDEX có data/raw/ohlc_VNINDEX.csv.

Chạy lại nhiều lần vẫn an toàn: dữ liệu mới được gộp vào file cũ, dòng trùng
(cùng mã, cùng ngày) giữ bản tải sau cùng. Mọi lần gọi được ghi vào data/logs/update_log.csv.
"""

from __future__ import annotations

import argparse
import logging
import time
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


def collect_jobs(client: SSIClient, jobs: list[tuple[str, str]], *, full: bool = False,
                 days: int = config.HISTORY_DAYS, progress_every: int = 0) -> dict:
    """Chạy nhiều việc tải; một việc lỗi không làm dừng các việc còn lại."""
    stats = {"ok": 0, "empty": 0, "failed": [], "results": []}
    started = time.monotonic()
    for i, (kind, code) in enumerate(jobs, start=1):
        res = collect_one(client, kind, code, full=full, days=days)
        stats["results"].append(res)
        if not res["ok"]:
            stats["failed"].append((kind, code, res["error"]))
        elif res.get("new_rows", 0) == 0:
            stats["empty"] += 1
        else:
            stats["ok"] += 1
        if progress_every and (i % progress_every == 0 or i == len(jobs)):
            mins = (time.monotonic() - started) / 60
            print(f"  [{i}/{len(jobs)}] đã chạy {mins:.1f} phút, lỗi {len(stats['failed'])}", flush=True)
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tải dữ liệu SSI về data/raw")
    parser.add_argument("--symbols", nargs="+", default=config.PORTFOLIO_SYMBOLS,
                        help="các mã cần cả nến ngày và khối ngoại")
    parser.add_argument("--all", action="store_true",
                        help="tải nến ngày của TOÀN BỘ cổ phiếu (cần chạy universe trước)")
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

    jobs: list[tuple[str, str]] = [("ohlc", config.INDEX_CODE)]
    jobs += [("ohlc", s) for s in args.symbols] + [("summary", s) for s in args.symbols]
    if args.all:
        from .universe import load_universe
        uni = load_universe()
        if uni is None or uni.empty:
            print("Chưa có danh sách mã. Chạy trước: python -m portfolio_health.universe")
            return 1
        extra = [s for s in uni["symbol"] if s not in set(args.symbols)]
        jobs += [("ohlc", s) for s in extra]
        minutes = len(jobs) * (config.MIN_REQUEST_INTERVAL_SEC + 0.15) / 60
        print(f"Sẽ tải {len(jobs)} nhóm dữ liệu, ước tính khoảng {minutes:.0f} phút. "
              "Có thể bấm Ctrl+C để dừng, chạy lại sẽ tiếp tục.")

    try:
        stats = collect_jobs(client, jobs, full=args.full, days=args.days,
                             progress_every=50 if args.all else 0)
    except KeyboardInterrupt:
        print("\nĐã dừng. Dữ liệu đã tải vẫn được giữ; chạy lại để tiếp tục.")
        return 130

    print(f"\nXong: {stats['ok']} nhóm có dữ liệu mới, {stats['empty']} nhóm không có gì mới, "
          f"{len(stats['failed'])} nhóm lỗi.")
    for kind, code, err in stats["failed"][:10]:
        print(f"  lỗi {kind}_{code}: {err}")
    return 0 if not stats["failed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())