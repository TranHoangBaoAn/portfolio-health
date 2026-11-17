"""Bước 1: kiểm tra SSI API v3 có trả đúng dữ liệu cần dùng hay không.

Chạy:  python -m portfolio_health.check_ssi --symbol FPT

Script gọi thử 4 nhóm dữ liệu rồi in bản tóm tắt để bạn gửi lại cho trợ lý.
Bản tóm tắt KHÔNG chứa khóa, bí mật hay token.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import timedelta

from . import config
from .ssi_client import (
    SSIClient,
    SSIError,
    extract_rows,
    now_vn,
    to_ssi_date,
    to_ssi_end,
    to_ssi_start,
)


def _fetch(client: SSIClient, path: str, params: dict) -> dict:
    """Gọi một endpoint, trả về kết quả gọn (không bao giờ ném lỗi, trừ lỗi xác thực)."""
    try:
        payload = client.get(path, params=params)
    except SSIError as exc:
        if "bị từ chối" in str(exc):
            raise  # lỗi xác thực: dừng hẳn
        return {"success": False, "error": str(exc), "rows": [], "params_keys": sorted(params)}
    rows = extract_rows(payload)
    extra = {}
    if isinstance(payload, dict):
        extra = {k: v for k, v in payload.items() if k != "data" and not isinstance(v, (dict, list))}
    return {"success": bool(rows), "rows": rows, "params_keys": sorted(params),
            "envelope": extra, "error": None if rows else "không có dòng dữ liệu"}


def _field_report(rows: list[dict], expected: list[str], optional: list[str] | None = None) -> dict:
    present = {str(k).lower() for k in rows[0]} if rows else set()
    rep = {
        "all_fields_returned": list(rows[0].keys()) if rows else [],
        "expected_present": [f for f in expected if f.lower() in present],
        "expected_missing": [f for f in expected if f.lower() not in present],
    }
    if optional is not None:
        rep["optional_present"] = [f for f in optional if f.lower() in present]
        rep["optional_missing"] = [f for f in optional if f.lower() not in present]
    return rep


def _dates(rows: list[dict]) -> list[str]:
    out = []
    for r in rows:
        for k, v in r.items():
            if str(k).lower() == "tradingdate":
                out.append(str(v))
    return out


def _brief(result: dict, expected: list[str], optional: list[str] | None = None) -> dict:
    rows = result["rows"]
    dates = _dates(rows)
    return {
        "success": result["success"],
        "error": result.get("error"),
        "param_names_used": result.get("params_keys"),
        "row_count": len(rows),
        "date_min_max": [min(dates), max(dates)] if dates else None,
        "envelope": result.get("envelope"),
        "fields": _field_report(rows, expected, optional),
        "first_row": rows[0] if rows else None,
        "last_row": rows[-1] if rows else None,
    }


def _price_unit_hint(rows: list[dict]) -> str:
    for row in rows:
        for k, v in row.items():
            if str(k).lower() == "close":
                try:
                    price = float(v)
                except (TypeError, ValueError):
                    return "không đọc được giá đóng cửa"
                if price < 1000:
                    return f"close={price}: có vẻ đơn vị NGHÌN ĐỒNG (104.0 = 104.000 đồng)"
                return f"close={price}: có vẻ đơn vị ĐỒNG"
    return "không có trường close"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra SSI API v3 cho đồ án Portfolio Health")
    parser.add_argument("--symbol", default="FPT", help="mã cổ phiếu để thử (mặc định FPT)")
    parser.add_argument("--index", default="VNINDEX", help="mã chỉ số để thử (mặc định VNINDEX)")
    parser.add_argument("--days", type=int, default=45, help="số ngày lịch gần nhất (mặc định 45)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")

    try:
        client = SSIClient()
        client.authenticate()
    except SSIError as exc:
        print(f"\n[LỖI XÁC THỰC] {exc}")
        return 1
    print("[OK] Xác thực SSI thành công (token không được in ra).")

    today = now_vn().date()
    start = today - timedelta(days=args.days)
    print(f"Khoảng ngày thử: {to_ssi_date(start)} đến {to_ssi_date(today)} (giờ Việt Nam)")

    try:
        # 1) Tóm tắt giao dịch theo ngày của cổ phiếu (giá, trần/sàn/tham chiếu, khối lượng, khối ngoại)
        stock_sum = _fetch(client, config.EP_SECURITIES_SUMMARY, {
            "symbol": args.symbol, "from": to_ssi_date(start), "to": to_ssi_date(today),
            "pageIndex": 1, "pageSize": config.PAGE_SIZE})

        # 2) Nến ngày của cổ phiếu
        stock_ohlc = _fetch(client, config.EP_OHLC, {
            "symbol": args.symbol, "from": to_ssi_start(start), "to": to_ssi_end(today),
            "timeFrame": "1d", "pageIndex": 1, "pageSize": config.PAGE_SIZE})

        # 3) Nến ngày của chỉ số
        index_ohlc = _fetch(client, config.EP_OHLC, {
            "symbol": args.index, "from": to_ssi_start(start), "to": to_ssi_end(today),
            "timeFrame": "1d", "pageIndex": 1, "pageSize": config.PAGE_SIZE})

        # 4) Tóm tắt chỉ số theo ngày (mỗi lần một ngày): thử lùi tối đa 6 ngày để gặp ngày có giao dịch
        index_sum = {"success": False, "rows": [], "error": "chưa thử", "params_keys": []}
        for back in range(0, 7):
            d = today - timedelta(days=back)
            if d.weekday() >= 5:
                continue
            index_sum = _fetch(client, config.EP_INDEX_SUMMARY,
                               {"index": args.index, "tradingDate": to_ssi_date(d)})
            if index_sum["rows"]:
                index_sum["tried_date"] = to_ssi_date(d)
                break

        # 5) Thử xin 12 tháng trong một lần để biết có giới hạn độ dài khoảng ngày không
        long_start = today - timedelta(days=365)
        long_probe = _fetch(client, config.EP_SECURITIES_SUMMARY, {
            "symbol": args.symbol, "from": to_ssi_date(long_start), "to": to_ssi_date(today),
            "pageIndex": 1, "pageSize": config.PAGE_SIZE})
    except SSIError as exc:
        print(f"\n[LỖI XÁC THỰC] {exc}")
        return 1

    summary = {
        "checked_at": now_vn().isoformat(),
        "symbol": args.symbol,
        "index": args.index,
        "date_range": [to_ssi_date(start), to_ssi_date(today)],
        "stock_securities_summary": {
            **_brief(stock_sum, config.EXPECTED_STOCK_FIELDS, config.OPTIONAL_STOCK_FIELDS),
            "price_unit_hint": _price_unit_hint(stock_sum["rows"]),
        },
        "stock_ohlc_1d": _brief(stock_ohlc, config.EXPECTED_OHLC_FIELDS),
        "index_ohlc_1d": _brief(index_ohlc, config.EXPECTED_OHLC_FIELDS),
        "index_summary_one_day": {
            **_brief(index_sum, config.EXPECTED_INDEX_FIELDS),
            "date_that_worked": index_sum.get("tried_date"),
        },
        "twelve_month_probe": {
            "success": long_probe["success"],
            "error": long_probe.get("error"),
            "row_count": len(long_probe["rows"]),
            "date_min_max": ([min(_dates(long_probe["rows"])), max(_dates(long_probe["rows"]))]
                             if _dates(long_probe["rows"]) else None),
        },
    }

    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.LOG_DIR / "check_ssi_result.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n===== TÓM TẮT (gửi nguyên đoạn này cho trợ lý, không chứa khóa) =====")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nĐã lưu bản tóm tắt tại: {out_path}")

    stock_ok = stock_sum["success"] or stock_ohlc["success"]
    index_ok = index_ohlc["success"] or index_sum["success"]
    ok = stock_ok and index_ok
    print("\nKẾT QUẢ:", "ĐẠT, có thể sang bước tiếp theo" if ok
          else "CHƯA ĐẠT, hãy gửi tóm tắt ở trên cho trợ lý")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())