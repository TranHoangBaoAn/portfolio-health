"""Giao diện Streamlit: Portfolio Health - sức khỏe danh mục đầu tư.

Chạy:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from portfolio_health import analyze, config
from portfolio_health.finance import stress as stress_mod

st.set_page_config(page_title="Portfolio Health", page_icon="📊", layout="wide")


def vnd(x: float) -> str:
    return f"{x:,.0f} đ"


def vnd_short(x: float) -> str:
    """Số tiền gọn cho ô chỉ số: 234,98 tr / 1,25 tỷ."""
    a = abs(x)
    if a >= 1e9:
        return f"{x / 1e9:,.2f} tỷ"
    if a >= 1e6:
        return f"{x / 1e6:,.2f} tr"
    return f"{x:,.0f} đ"


def pct(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}%}"


def use_sample_data_if_needed() -> bool:
    """Nếu chưa có data/clean thì dùng bản dữ liệu sạch kèm theo trong data_sample/."""
    if (config.CLEAN_DIR / "prices.csv").exists():
        return False
    if (config.SAMPLE_DATA_DIR / "prices.csv").exists():
        config.CLEAN_DIR = config.SAMPLE_DATA_DIR
        return True
    return False


def refresh_data() -> str:
    """Tải dữ liệu mới từ SSI rồi làm sạch lại. Cần khóa trong file .env."""
    from portfolio_health import clean, collect
    from portfolio_health.ssi_client import SSIClient, SSIError

    try:
        client = SSIClient()
        client.authenticate()
    except SSIError as exc:
        return f"Không cập nhật được: {exc}"
    failed = 0
    jobs = [("ohlc", s) for s in config.PORTFOLIO_SYMBOLS] + \
           [("summary", s) for s in config.PORTFOLIO_SYMBOLS] + [("ohlc", config.INDEX_CODE)]
    for kind, code in jobs:
        res = collect.collect_one(client, kind, code)
        failed += 0 if res["ok"] else 1
    clean.run()
    return "Đã cập nhật dữ liệu." if not failed else f"Cập nhật xong nhưng {failed} nhóm bị lỗi."


# ----------------------------------------------------------------------------- thanh bên
st.sidebar.title("Portfolio Health")
st.sidebar.caption("Đánh giá sức khỏe danh mục đầu tư cổ phiếu Việt Nam")
uploaded = st.sidebar.file_uploader("Danh mục của bạn (CSV: symbol, quantity, cost_price)", type="csv")
st.sidebar.caption("Dòng CASH: quantity = 1, cost_price = số tiền mặt. Bỏ trống để dùng danh mục mẫu.")
if st.sidebar.button("Cập nhật dữ liệu mới nhất"):
    with st.spinner("Đang tải dữ liệu từ SSI..."):
        st.sidebar.info(refresh_data())
        st.cache_data.clear()

using_sample = use_sample_data_if_needed()
if not (config.CLEAN_DIR / "prices.csv").exists():
    st.error("Chưa có dữ liệu. Chạy lần lượt: `python -m portfolio_health.collect` rồi "
             "`python -m portfolio_health.clean`.")
    st.stop()


@st.cache_data(show_spinner=False)
def compute(file_bytes: bytes | None, clean_dir: str):
    config.CLEAN_DIR = type(config.CLEAN_DIR)(clean_dir)
    if file_bytes:
        import io
        return analyze.run(io.BytesIO(file_bytes))
    return analyze.run()


try:
    res = compute(uploaded.getvalue() if uploaded else None, str(config.CLEAN_DIR))
except Exception as exc:  # hiển thị lỗi dễ hiểu thay vì màn hình đỏ
    st.error(f"Không tính được: {exc}. Kiểm tra file danh mục có đủ cột symbol, quantity, cost_price "
             "và các mã đã có dữ liệu.")
    st.stop()

mt, hold, corr = res["metrics"], res["holdings"], res["corr"]

# ----------------------------------------------------------------------------- đầu trang
st.title("📊 Portfolio Health")
st.warning(config.DISCLAIMER)
c1, c2 = st.columns([3, 2])
c1.caption(f"Dữ liệu SSI đến phiên **{mt['as_of']}** (giờ Việt Nam, UTC+7) · "
           f"{mt['sessions_used']} phiên dùng để tính" + (" · đang dùng bản dữ liệu mẫu kèm bài nộp" if using_sample else ""))

tab_ov, tab_pf, tab_risk, tab_stress, tab_method = st.tabs(
    ["Tổng quan", "Danh mục", "Rủi ro", "Kịch bản", "Phương pháp & dữ liệu"])

# ----------------------------------------------------------------------------- tổng quan
with tab_ov:
    triggered = res["overall"]["triggered"]
    icon = "🟢" if triggered == 0 else ("🟡" if triggered <= 2 else "🔴")
    st.subheader(f"{icon} Đánh giá chung: {res['overall']['label']}")
    k = st.columns(5)
    k[0].metric("Tổng tài sản", vnd_short(mt["total_assets"]))
    k[1].metric("Lãi/lỗ so với giá vốn", vnd_short(mt["pnl"]), pct(mt["pnl_pct"]))
    k[2].metric("Beta so với VN-Index", f"{mt['beta']:.2f}")
    k[3].metric("Biến động/năm", pct(mt["vol_annual"]), f"VN-Index {pct(mt['index_vol_annual'])}", delta_color="off")
    k[4].metric("VaR 95% (1 ngày)", vnd_short(mt["var_95_vnd"]), pct(-mt["var_95_pct"], 2), delta_color="off")

    cum = pd.DataFrame({"Danh mục (tỷ trọng hiện tại)": (1 + res["portfolio_returns"]).cumprod() * 100,
                        "VN-Index": (1 + res["index_returns"]).cumprod() * 100})
    fig = px.line(cum, labels={"value": "Chỉ số (đầu kỳ = 100)", "date": "Ngày", "variable": ""})
    fig.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=1.1))
    st.plotly_chart(fig, width="stretch")
    st.caption("Đường danh mục giả định giữ nguyên tỷ trọng hiện tại trong cả giai đoạn; "
               "chỉ để so sánh mức biến động, không phải lịch sử giao dịch thật.")

    st.markdown("**Các quy tắc cảnh báo**")
    for a in res["alerts"]:
        (st.error if a["triggered"] else st.success)(f"**{a['rule']}**: {a['message']}")

# ----------------------------------------------------------------------------- danh mục
with tab_pf:
    left, right = st.columns([3, 2])
    show = hold[["symbol", "quantity", "cost_price", "last_price", "market_value", "pnl", "pnl_pct",
                 "weight", "beta", "liquidity_ratio"]].rename(columns={
        "symbol": "Mã", "quantity": "Số lượng", "cost_price": "Giá vốn", "last_price": "Giá hiện tại",
        "market_value": "Giá trị", "pnl": "Lãi/lỗ", "pnl_pct": "Lãi/lỗ %", "weight": "Tỷ trọng",
        "beta": "Beta", "liquidity_ratio": "Vị thế/GTGD 20 phiên"})
    left.dataframe(show.style.format({
        "Số lượng": "{:,.0f}", "Giá vốn": "{:,.0f}", "Giá hiện tại": "{:,.0f}", "Giá trị": "{:,.0f}",
        "Lãi/lỗ": "{:,.0f}", "Lãi/lỗ %": "{:.1%}", "Tỷ trọng": "{:.1%}", "Beta": "{:.2f}",
        "Vị thế/GTGD 20 phiên": "{:.3%}"}), hide_index=True, width="stretch")
    left.caption(f"Tiền mặt: {vnd(mt['cash'])} ({pct(mt['cash_weight'])} tổng tài sản)")

    pie = pd.concat([hold[["symbol", "market_value"]].rename(columns={"symbol": "Mã", "market_value": "Giá trị"}),
                     pd.DataFrame({"Mã": ["Tiền mặt"], "Giá trị": [mt["cash"]]})])
    fig = px.pie(pie, names="Mã", values="Giá trị", hole=0.55)
    fig.update_layout(height=330, margin=dict(l=0, r=0, t=10, b=0))
    right.plotly_chart(fig, width="stretch")

    st.markdown("**Dòng tiền khối ngoại, tổng 20 phiên gần nhất** (mua ròng dương, bán ròng âm)")
    fn = hold[["symbol", "foreign_net_20d"]].copy()
    fn["Tỷ đồng"] = fn["foreign_net_20d"] / 1e9
    fig = px.bar(fn, x="symbol", y="Tỷ đồng", labels={"symbol": "Mã"},
                 color=fn["Tỷ đồng"] > 0, color_discrete_map={True: "#2e7d32", False: "#c62828"})
    fig.update_layout(height=280, showlegend=False, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, width="stretch")
    st.caption("Thông tin tham khảo về dòng tiền nước ngoài của từng mã trong danh mục; không dùng để chấm điểm.")

# ----------------------------------------------------------------------------- rủi ro
with tab_risk:
    a, b = st.columns(2)
    fig = px.imshow(corr.round(2), text_auto=True, zmin=-1, zmax=1, color_continuous_scale="RdBu_r",
                    title="Tương quan lợi suất ngày giữa các mã")
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=40, b=0))
    a.plotly_chart(fig, width="stretch")

    bt = hold[["symbol", "beta"]].rename(columns={"symbol": "Mã", "beta": "Beta"})
    fig = px.bar(bt, x="Mã", y="Beta", title="Beta từng mã so với VN-Index")
    fig.add_hline(y=1, line_dash="dash")
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=40, b=0))
    b.plotly_chart(fig, width="stretch")

    r_p = res["portfolio_returns"]
    fig = px.histogram(r_p, nbins=40, labels={"value": "Lợi suất ngày của danh mục"},
                       title="Phân phối lợi suất ngày và VaR 95%")
    fig.add_vline(x=-mt["var_95_pct"], line_dash="dash", line_color="red",
                  annotation_text=f"VaR 95% = {pct(mt['var_95_pct'], 2)}")
    fig.update_layout(height=320, showlegend=False, margin=dict(l=0, r=0, t=40, b=0))
    st.plotly_chart(fig, width="stretch")

    s = st.columns(4)
    s[0].metric("Sharpe", f"{mt['sharpe']:.2f}", f"lãi suất phi rủi ro {pct(config.RISK_FREE_RATE)}", delta_color="off")
    s[1].metric("HHI", f"{mt['hhi']:.3f}")
    s[2].metric("Số mã hiệu dụng (1/HHI)", f"{mt['effective_n']:.1f}")
    s[3].metric("Biến động/năm", pct(mt["vol_annual"]))

# ----------------------------------------------------------------------------- kịch bản
with tab_stress:
    st.markdown("Ước tính mức lỗ khi VN-Index giảm, theo **Beta tuyến tính**: "
                "lỗ = Beta danh mục × mức giảm thị trường × tổng tài sản.")
    st_df = pd.DataFrame(res["stress"])
    show = pd.DataFrame({"VN-Index giảm": st_df["market_shock"].map(lambda x: f"{x:+.0%}"),
                         "Danh mục thay đổi": st_df["portfolio_change_pct"].map(lambda x: f"{x:+.1%}"),
                         "Giá trị thay đổi": st_df["portfolio_change_vnd"].map(vnd)})
    st.dataframe(show, hide_index=True, width="stretch")
    shock = st.slider("Thử mức giảm khác của VN-Index", -40, -1, -15, format="%d%%")
    one = stress_mod.beta_stress(mt["total_assets"], mt["beta"], [shock / 100])[0]
    st.metric(f"VN-Index {shock}%", vnd_short(one["portfolio_change_vnd"]), pct(one["portfolio_change_pct"]))
    st.info("Giới hạn của kịch bản: giả định Beta không đổi và quan hệ tuyến tính. "
            "Khi thị trường rơi mạnh, các mã thường cùng giảm nên mức lỗ thật có thể lớn hơn.")

# ----------------------------------------------------------------------------- phương pháp
with tab_method:
    st.markdown(f"""
**Nguồn dữ liệu.** SSI API v3 (`api.ssi.com.vn`): nến ngày (`data/ohlc`) và tóm tắt giao dịch ngày
(`data/securitiesSummary`) cho 5 mã cùng VN-Index. Dữ liệu theo phiên, lưu CSV, múi giờ Asia/Ho_Chi_Minh (UTC+7).
Không phải dữ liệu thời gian thực.

**Công thức.**
- Lợi suất ngày = Giá đóng cửa hôm nay / Giá đóng cửa phiên trước − 1.
- Biến động năm = độ lệch chuẩn mẫu của lợi suất ngày × √{config.TRADING_DAYS}.
- Beta = Cov(lợi suất danh mục, lợi suất VN-Index) / Var(lợi suất VN-Index).
- Sharpe = (lợi suất bình quân năm − lãi suất phi rủi ro) / biến động năm; lãi suất phi rủi ro giả định {pct(config.RISK_FREE_RATE)}.
- VaR 95% lịch sử 1 ngày = mức lỗ tại phân vị 5% thấp nhất của lợi suất ngày danh mục.
- HHI = Σ (tỷ trọng mã)²; số mã hiệu dụng = 1/HHI.
- Thanh khoản = giá trị vị thế / giá trị giao dịch bình quân {config.LIQUIDITY_WINDOW} phiên.

**Ngưỡng cảnh báo.** Tập trung > {config.CONCENTRATION_MAX:.0%} · Beta > {config.BETA_MAX} · biến động danh mục > VN-Index ·
tiền mặt < {config.CASH_MIN:.0%} · tương quan cặp > {config.CORR_MAX} · vị thế > {config.LIQUIDITY_MAX:.0%} GTGD bình quân.
Đánh giá chung chỉ đếm số quy tắc bị kích hoạt (0 = Tốt, 1–2 = Cần chú ý, ≥3 = Rủi ro cao).

**Hạn chế.** Dữ liệu 12 tháng; lợi suất quá khứ không đảm bảo tương lai; tỷ trọng giữ cố định; Beta tuyến tính; danh mục mẫu là số minh họa.
""")
    qs = config.LOG_DIR / "quality_summary.json"
    if qs.exists():
        st.markdown("**Chất lượng dữ liệu** (từ bước làm sạch)")
        st.json(json.loads(qs.read_text(encoding="utf-8")))
    ul = config.LOG_DIR / "update_log.csv"
    if ul.exists():
        st.markdown("**Nhật ký cập nhật gần nhất**")
        st.dataframe(pd.read_csv(ul).tail(12), hide_index=True, width="stretch")