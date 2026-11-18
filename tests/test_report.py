import io

import pandas as pd

from portfolio_health import analyze, report


def test_xlsx_has_all_sheets_and_conclusion(data):
    syms = list(data["universe"]["symbol"][:3])
    pf = pd.DataFrame([(s, 1000, 20000) for s in syms], columns=["symbol", "quantity", "cost_price"])
    res = analyze.run(pf, cash=5e6, data=data)
    raw = report.build_xlsx(res, {"cash": 5e6, "rf": 0.045, "conc": 0.4, "bmax": 1.2}, "test")
    xl = pd.ExcelFile(io.BytesIO(raw))
    assert set(xl.sheet_names) == {"Tóm tắt", "Danh mục", "Cảnh báo", "Kịch bản", "Lưu ý"}
    summary = xl.parse("Tóm tắt", header=None)
    assert "Đánh giá chung" in summary.iloc[:, 0].astype(str).tolist()
    assert len(xl.parse("Danh mục")) == 3