"""Tạo file báo cáo Excel từ kết quả phân tích: số liệu, diễn giải, cảnh báo, kịch bản, lưu ý.

Hàm `build_xlsx(res, params, data_note)` trả về nội dung file (bytes) để giao diện cho tải xuống.
"""

from __future__ import annotations

import io
import math

import pandas as pd

from . import config


def _fmt_pct(x: float, d: int = 1) -> str:
    return f"{x:.{d}%}"


def interpretations(res: dict) -> list[tuple[str, float, str, str]]:
    """Danh sách (tên chỉ số, giá trị số, định dạng Excel, diễn giải bằng lời)."""
    m = res["metrics"]
    def _nan(x) -> bool:
        return x is None or (isinstance(x, float) and math.isnan(x))

    if _nan(m["beta"]):
        beta_txt = "Beta chưa xác định (thị trường không biến động trong mẫu)."
    elif m["beta"] > 1:
        beta_txt = "Beta lớn hơn 1: danh mục nhạy hơn VN-Index; khi thị trường giảm 1% danh mục có xu hướng giảm hơn 1%."
    else:
        beta_txt = "Beta nhỏ hơn 1: danh mục ít nhạy hơn VN-Index; khi thị trường giảm 1% danh mục có xu hướng giảm ít hơn 1%."
    if _nan(m["vol_annual"]) or _nan(m["index_vol_annual"]):
        vol_txt = "Chưa so sánh được biến động với VN-Index."
    elif m["vol_annual"] > m["index_vol_annual"]:
        vol_txt = "Biến động danh mục cao hơn VN-Index."
    else:
        vol_txt = "Biến động danh mục thấp hơn hoặc bằng VN-Index."
    if _nan(m["sharpe"]):
        sharpe_txt = "Sharpe chưa xác định (danh mục không biến động trong mẫu)."
    elif m["sharpe"] < 0:
        sharpe_txt = "Sharpe dưới 0: lợi suất bình quân năm thấp hơn lãi suất phi rủi ro đã chọn."
    elif m["sharpe"] > 0:
        sharpe_txt = "Sharpe trên 0: lợi suất bình quân năm cao hơn lãi suất phi rủi ro đã chọn."
    else:
        sharpe_txt = "Sharpe bằng 0: lợi suất bình quân năm bằng lãi suất phi rủi ro đã chọn."
    return [
        ("Tổng giá trị danh mục (đồng)", m["total_assets"], "#,##0", "Giá trị cổ phiếu theo giá đóng cửa gần nhất cộng tiền mặt."),
        ("Tiền mặt (đồng)", m["cash"], "#,##0", f"Chiếm {_fmt_pct(m['cash_weight'])} tổng tài sản (mức tối thiểu khuyến nghị {_fmt_pct(config.CASH_MIN, 0)})."),
        ("Lãi/lỗ so với giá vốn (đồng)", m["pnl"], "#,##0", "Chỉ tính trên phần cổ phiếu, so với giá vốn bạn nhập."),
        ("Lãi/lỗ so với giá vốn (%)", m["pnl_pct"], "0.0%", "Lãi/lỗ chia cho tổng giá vốn cổ phiếu."),
        ("Beta danh mục", m["beta"], "0.00", beta_txt),
        ("Biến động năm", m["vol_annual"], "0.0%", vol_txt + f" VN-Index: {_fmt_pct(m['index_vol_annual'])}."),
        ("Sharpe Ratio", m["sharpe"], "0.00", sharpe_txt + f" Lãi suất phi rủi ro dùng: {_fmt_pct(m['risk_free'])}."),
        ("VaR lịch sử 95% (1 ngày, %)", m["var_95_pct"], "0.00%", "Phân vị 5% tổn thất ngày trong mẫu lịch sử: mức lỗ này bị vượt ở khoảng 5% số phiên tệ nhất đã quan sát. Không phải đảm bảo cho tương lai."),
        ("VaR lịch sử 95% (1 ngày, đồng)", m["var_95_vnd"], "#,##0", "VaR phần trăm nhân tổng tài sản."),
        ("HHI (mức tập trung)", m["hhi"], "0.000", f"Tương đương {m['effective_n']:.1f} mã hiệu dụng; càng gần 1 càng tập trung."),
        ("Số phiên dùng để tính", m["sessions_used"], "0", "Số phiên chung giữa các mã trong danh mục và VN-Index."),
    ]


def alert_status(a: dict) -> str:
    if a["triggered"] and a.get("unknown"):
        return "BỊ CHẠM / THIẾU DỮ LIỆU"
    if a["triggered"]:
        return "BỊ CHẠM"
    if a.get("unknown"):
        return "CHƯA ĐỦ DỮ LIỆU"
    return "Ổn"


def conclusion(res: dict) -> str:
    trig = [a for a in res["alerts"] if a["triggered"]]
    unknown = [a["rule"].lower() for a in res["alerts"] if a.get("unknown")]
    warns = res["metrics"].get("data_warnings", [])
    tail = ""
    if unknown or warns:
        tail = " Lưu ý dữ liệu: " + "; ".join(warns + ([f"chưa đủ dữ liệu cho {', '.join(unknown)}"] if unknown else [])) + "."
    if not trig:
        base = "Không quy tắc rủi ro nào bị chạm với các ngưỡng đã chọn."
        if tail:
            base = "Chưa quy tắc nào bị chạm, nhưng chưa thể kết luận là ổn."
        return base + tail
    return (f"{len(trig)}/6 quy tắc bị chạm: " + "; ".join(a["rule"].lower() for a in trig)
            + ". Xem sheet 'Cảnh báo' để biết chi tiết." + tail)


def build_xlsx(res: dict, params: dict, data_note: str) -> bytes:
    m = res["metrics"]
    summary_rows = [["Báo cáo sức khỏe danh mục (Portfolio Health)", "", ""],
                    ["Dữ liệu đến phiên", m["as_of"], data_note],
                    ["Đánh giá chung", res["overall"]["label"], conclusion(res)], ["", "", ""],
                    ["THAM SỐ ĐÃ DÙNG", "", ""],
                    ["Tiền mặt (đồng)", params["cash"], ""],
                    ["Lãi suất phi rủi ro (năm)", params["rf"], "Tham số giả định, cần ghi nguồn trong báo cáo"],
                    ["Ngưỡng một mã chiếm", params["conc"], ""], ["Ngưỡng Beta", params["bmax"], ""]]
    kpi = pd.DataFrame(interpretations(res), columns=["Chỉ số", "Giá trị", "_fmt", "Diễn giải"])

    hold = res["holdings"].copy()
    cols = {"symbol": "Mã", "quantity": "Số lượng", "cost_price": "Giá vốn", "last_price": "Giá hiện tại",
            "market_value": "Giá trị (đồng)", "pnl": "Lãi/lỗ (đồng)", "pnl_pct": "Lãi/lỗ (%)", "weight": "Tỷ trọng",
            "beta": "Beta", "vol_annual": "Biến động năm", "liquidity_ratio": "Vị thế / GTGD bình quân 20 phiên",
            "foreign_net_20d": "Khối ngoại ròng 20 phiên (đồng)"}
    if "board" in hold.columns:
        cols["board"] = "Sàn"
    hold = hold[[c for c in cols if c in hold.columns]].rename(columns=cols)

    alerts = pd.DataFrame([{"Quy tắc": a["rule"], "Trạng thái": alert_status(a),
                            "Giá trị": a["value"], "Ngưỡng": a["threshold"], "Nội dung": a["message"]}
                           for a in res["alerts"]])
    stress = pd.DataFrame([{"VN-Index giảm": s["market_shock"], "Danh mục thay đổi (%)": s["portfolio_change_pct"],
                            "Thiệt hại ước tính (đồng)": s["portfolio_change_vnd"],
                            "Tài sản còn lại (đồng)": m["total_assets"] + s["portfolio_change_vnd"]} for s in res["stress"]])
    notes = pd.DataFrame({"Lưu ý": [
        config.DISCLAIMER,
        "Dữ liệu là giá đóng cửa theo ngày đã lưu, không phải thời gian thực; giá chưa điều chỉnh cổ tức, tách cổ phiếu.",
        "Lợi suất danh mục tính với tỷ trọng hiện tại giữ cố định; tiền mặt không sinh lời.",
        "Kịch bản giảm giá là ước lượng tuyến tính: tổng tài sản x Beta danh mục x mức giảm VN-Index. Không phải dự báo.",
        "Beta, biến động và VaR tính từ dữ liệu quá khứ nên không đảm bảo tương lai.",
        "Ngưỡng cảnh báo và lãi suất phi rủi ro là tham số minh họa, có thể điều chỉnh.",
    ]})

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(summary_rows).to_excel(xw, sheet_name="Tóm tắt", index=False, header=False)
        kpi[["Chỉ số", "Giá trị", "Diễn giải"]].to_excel(xw, sheet_name="Tóm tắt", index=False, startrow=len(summary_rows) + 1)
        hold.to_excel(xw, sheet_name="Danh mục", index=False)
        alerts.to_excel(xw, sheet_name="Cảnh báo", index=False)
        stress.to_excel(xw, sheet_name="Kịch bản", index=False)
        notes.to_excel(xw, sheet_name="Lưu ý", index=False)
        # định dạng số, độ rộng cột
        ws = xw.sheets["Tóm tắt"]
        start = len(summary_rows) + 3
        for i, fmt in enumerate(kpi["_fmt"], start=start):
            ws.cell(row=i, column=2).number_format = fmt
        ws.cell(row=6, column=2).number_format = "#,##0"
        ws.cell(row=7, column=2).number_format = "0.0%"
        for sheet, widths in {"Tóm tắt": (34, 22, 95), "Danh mục": (10, 12, 14, 14, 18, 18, 12, 12, 10, 14, 22, 26, 8),
                              "Cảnh báo": (16, 12, 12, 12, 90), "Kịch bản": (16, 22, 26, 26), "Lưu ý": (130,)}.items():
            for col, w in zip("ABCDEFGHIJKLM", widths):
                xw.sheets[sheet].column_dimensions[col].width = w
        fmts = {"Danh mục": {"E": "#,##0", "F": "#,##0", "G": "0.0%", "H": "0.0%", "I": "0.00", "J": "0.0%", "K": "0.000%", "L": "#,##0",
                             "B": "#,##0", "C": "#,##0", "D": "#,##0"},
                "Kịch bản": {"A": "0%", "B": "0.0%", "C": "#,##0", "D": "#,##0"}}
        for sheet, cmap in fmts.items():
            for col, f in cmap.items():
                for cell in xw.sheets[sheet][col][1:]:
                    cell.number_format = f
    return buf.getvalue()