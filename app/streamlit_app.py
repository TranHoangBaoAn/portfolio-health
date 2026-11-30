"""Giao diện Streamlit: Portfolio Health - sức khỏe danh mục đầu tư cổ phiếu Việt Nam.

Chạy:  streamlit run app/streamlit_app.py
Người dùng tự nhập danh mục (mọi mã HOSE, HNX, UPCoM đã có trong dữ liệu).
"""

from __future__ import annotations

import io
import json
from datetime import date, datetime, timedelta
from html import escape

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from portfolio_health import analyze, config, report
from portfolio_health.analyze import AnalysisError
from portfolio_health.finance import stress as stress_mod
from portfolio_health.ssi_client import now_vn

# Màu theo biến CSS (--ph-*): đổi ngay khi người dùng chọn Light/Dark/System trong menu, không cần chạy lại Python.
NAVY, TEAL, MUTED, RED, AMBER, LINE = ("var(--ph-navy)", "var(--ph-teal)", "var(--ph-muted)", "var(--ph-red)",
                                       "var(--ph-amber)", "var(--ph-line)")
BG, TXT, SOFT, PAGE, CARD = "var(--ph-bg)", "var(--ph-txt)", "var(--ph-soft)", "var(--ph-page)", "var(--ph-card)"
C_UP, C_DOWN, C_LINE2 = "#14B8A6", "#F97316", "#8B5CF6"   # màu biểu đồ: đọc được trên cả nền sáng và tối
_box_n = 0


def card_box(parent=None):
    """Khung thẻ có viền; mỗi khung có key riêng để CSS tô nền trắng."""
    global _box_n
    _box_n += 1
    return (parent or st).container(border=True, key=f"card_{_box_n}")


SEVERITY = {"Tập trung": "Cao", "Thanh khoản": "Cao"}   # các quy tắc còn lại là "Chú ý"

st.set_page_config(page_title="Portfolio Health", page_icon="📊", layout="wide", initial_sidebar_state="collapsed")
st.markdown(f"""
<style>
:root {{--ph-navy:#14213D; --ph-teal:#0F766E; --ph-muted:#55607A; --ph-red:#C2410C; --ph-amber:#B45309; --ph-line:#DDE2EC;
        --ph-bg:#FFFFFF; --ph-txt:#14213D; --ph-soft:#EEF1F6; --ph-page:#F3F5F8; --ph-card:#FFFFFF; --ph-btn:#FFFFFF}}
:root[data-ph="dark"] {{--ph-navy:#16233F; --ph-teal:#2DD4BF; --ph-muted:#9AA6BF; --ph-red:#FB923C; --ph-amber:#FBBF24; --ph-line:#2A3345;
        --ph-bg:#0E1117; --ph-txt:#E6EAF2; --ph-soft:#1A1F2B; --ph-page:#0E1117; --ph-card:#0E1117; --ph-btn:#04201C}}
[data-testid="stAppViewContainer"], [data-testid="stHeader"] {{background:{PAGE}}}
.block-container {{max-width:1250px; padding-top:3rem; padding-bottom:3rem}}
.ph-hero {{background:{NAVY}; color:#fff; border-radius:14px 14px 0 0; padding:22px 28px 14px; margin-bottom:0;
          display:flex; justify-content:space-between; gap:24px; flex-wrap:wrap}}
.ph-hero h1 {{color:#fff; margin:0 0 6px; font-size:1.9rem}}
.ph-hero p {{color:#C9D2E6; margin:0; font-size:.92rem; max-width:620px}}
.ph-hero .r {{font-size:.82rem; color:#C9D2E6; text-align:left; min-width:300px}}
.ph-pill {{display:inline-block; border-radius:999px; padding:4px 12px; font-size:.82rem; font-weight:650; margin-bottom:6px}}
.p-ok {{background:#E3F4F1; color:#0B4D47}} .p-warn {{background:#FFF1C9; color:#5A3A00}} .p-bad {{background:#FDE8DC; color:#6B2503}}
.ph-card {{background:{BG}; border:1px solid {LINE}; border-radius:12px; padding:14px 16px; min-height:112px; margin-bottom:10px}}
.ph-card .l {{color:{MUTED}; font-size:.8rem}} .ph-card .v {{color:{TXT}; font-size:1.5rem; font-weight:750; line-height:1.3}}
.ph-card .s {{color:{MUTED}; font-size:.78rem}}
.ph-rate {{font-size:1.9rem; font-weight:800; line-height:1.2}}
.chip {{display:inline-block; border-radius:6px; padding:2px 9px; font-size:.75rem; font-weight:650; margin:4px 4px 0 0}}
.c-bad {{background:#FDE8DC; color:#6B2503}} .c-mid {{background:#FFF1C9; color:#5A3A00}} .c-ok {{background:#E3F4F1; color:#0B4D47}}
.al {{border-radius:8px; padding:10px 14px; margin-bottom:8px; font-size:.92rem}}
.al.cao {{background:#FDE8DC; color:#4a1c07}} .al.chuy {{background:#FFF1C9; color:#4a3200}} .al.on {{background:#E3F4F1; color:#0B4D47}}
.ph-note {{color:{MUTED}; font-size:.82rem}}
.up {{color:{TEAL}; font-weight:650}} .down {{color:{RED}; font-weight:650}}
table.ph {{width:100%; border-collapse:collapse; font-size:.9rem}}
table.ph th {{text-align:right; color:{MUTED}; font-weight:600; padding:8px; border-bottom:1px solid {LINE}}}
table.ph td {{text-align:right; padding:8px; border-bottom:1px solid {LINE}}}
table.ph th:first-child, table.ph td:first-child {{text-align:left; font-weight:650}}
table.ph th.l, table.ph td.l {{text-align:left}}
table.ph, table.ph th, table.ph td {{border-left:none !important; border-right:none !important; border-top:none !important}}
table.pf tr {{height:46px}} table.pf tr.h {{height:40px}}
.st-key-delcol {{gap:0 !important}}
.st-key-delcol [data-testid="stElementContainer"] {{height:46px; display:flex; align-items:center; margin:0}}
.st-key-delcol [data-testid="stElementContainer"]:first-child {{height:40px}}
.st-key-delcol button {{min-height:32px; padding:2px 10px; color:{RED}; border:1px solid {LINE}; background:{BG}}}
.bd {{display:inline-block; border-radius:999px; padding:2px 12px; font-size:.78rem; font-weight:700}}
.bd.ok {{background:#E3F4F1; color:#0B4D47}} .bd.warn {{background:#FFF1C9; color:#5A3A00}} .bd.na {{background:{SOFT}; color:{MUTED}}}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {{display:none}}
[role="tablist"] {{background:{NAVY}; border-radius:0 0 14px 14px; padding:0 22px; gap:6px; margin-bottom:14px; border-bottom:none !important}}
[data-testid="stTab"] {{color:#C9D2E6 !important; font-weight:650; border-radius:10px 10px 0 0; padding:10px 18px; background:transparent; border-bottom:none !important; box-shadow:none !important}}
[data-testid="stTab"] p, [data-testid="stTab"] span {{color:inherit !important}}
[data-testid="stTab"][aria-selected="true"] {{background:{PAGE} !important; color:{TXT} !important}}
[data-testid="stTab"]::after, [data-testid="stTab"]::before, [role="tablist"]::after, [role="tablist"]::before {{display:none !important}}
[role="tablist"] > div[aria-hidden], [role="tablist"] > span {{display:none !important}}
[class*="st-key-card_"] {{background:{CARD} !important; border-radius:12px; border:1px solid {LINE}}}
[data-testid="stNumberInputStepUp"], [data-testid="stNumberInputStepDown"] {{display:none}}
button[data-testid="stBaseButton-primaryFormSubmit"], button[data-testid="stBaseButton-primary"] {{background:{TEAL}; border-color:{TEAL}; color:var(--ph-btn)}}
</style>
""", unsafe_allow_html=True)


_THEME_JS = """<script>
(function(){
  var P = window.parent, D = P.document;
  function lum(c){var m=c.match(/\\d+/g);if(!m)return 1;return (0.299*m[0]+0.587*m[1]+0.114*m[2])/255;}
  function apply(){
    var app = D.querySelector('.stApp'); if(!app) return;
    var dark = lum(P.getComputedStyle(app).backgroundColor) < 0.5;
    D.documentElement.setAttribute('data-ph', dark ? 'dark' : 'light');
  }
  apply(); P.__phTimer && clearInterval(P.__phTimer); P.__phTimer = setInterval(apply, 400);
})();
</script>"""
try:
    st.iframe(_THEME_JS, height=1)          # Streamlit mới: st.iframe nhận chuỗi HTML
except Exception:
    import streamlit.components.v1 as components
    components.html(_THEME_JS, height=0)


if "flash" in st.session_state:
    _ok, _msg = st.session_state.pop("flash")
    st.toast(_msg, icon="✅" if _ok else "⚠️")

# ----------------------------------------------------------------------------- tiện ích
def vi(text: str) -> str:
    """1,234.5 -> 1.234,5 (cách viết số của Việt Nam)."""
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def vnd_short(x: float) -> str:
    a = abs(x)
    if a >= 1e9:
        return vi(f"{x / 1e9:,.2f}") + " tỷ"
    if a >= 1e6:
        return vi(f"{x / 1e6:,.1f}") + " triệu"
    return vi(f"{x:,.0f}") + " đ"


def pct(x: float, digits: int = 1, sign: bool = False) -> str:
    return vi(f"{x:{'+' if sign else ''}.{digits}%}")


def num(x: float, digits: int = 0) -> str:
    return vi(f"{x:,.{digits}f}")


def dmy(iso: str) -> str:
    return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y")


def card(label: str, value: str, sub: str = "", color: str | None = None) -> None:
    style = f' style="color:{color}"' if color else ""
    st.markdown(f'<div class="ph-card"><div class="l">{escape(label)}</div>'
                f'<div class="v"{style}>{escape(value)}</div><div class="s">{escape(sub)}</div></div>',
                unsafe_allow_html=True)


def csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")  # có BOM để Excel đọc đúng tiếng Việt


def data_dir():
    for d in (config.CLEAN_DIR, config.SAMPLE_DATA_DIR):
        if (d / "index.csv").exists() and ((d / "prices.csv").exists() or (d / "prices.csv.gz").exists()):
            return d
    return None


@st.cache_resource(show_spinner="Đang đọc dữ liệu thị trường...")
def get_data(directory: str, stamp: float):
    return analyze.load_data(directory)


@st.cache_data(show_spinner=False)
def last_prices(directory: str, stamp: float) -> pd.DataFrame:
    p = get_data(directory, stamp)["prices"]
    return p.sort_values("date").groupby("symbol").tail(1).set_index("symbol")[["date", "close"]]


def quality_info() -> dict:
    """Số liệu chất lượng thật từ bước làm sạch và nhật ký tải. Trả {} nếu chưa có."""
    out: dict = {}
    for d in (config.LOG_DIR, config.SAMPLE_DATA_DIR):
        f = d / "quality_summary.json"
        if f.exists():
            try:
                out["summary"] = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            break
    log = config.LOG_DIR / "update_log.csv"
    if log.exists():
        try:
            df = pd.read_csv(log)
            last = df.sort_values(df.columns[0]).groupby(["endpoint", "symbol"]).tail(1)
            bad = last[last["status"].isin(["error", "empty"])]
            out["failed_symbols"] = sorted(set(bad["symbol"].astype(str)))
        except Exception:
            pass
    return out


def refresh_data(symbols: list[str], universe: bool = False) -> tuple[bool, str]:
    """Tải dữ liệu mới từ SSI cho các mã trong danh mục, rồi làm sạch lại. Cần khóa trong .env."""
    from portfolio_health import clean, collect
    from portfolio_health.ssi_client import SSIClient, SSIError
    try:
        client = SSIClient()
        client.authenticate()
        if universe:
            from portfolio_health.universe import fetch_universe, universe_path
            config.CLEAN_DIR.mkdir(parents=True, exist_ok=True)
            fetch_universe(client).to_csv(universe_path(), index=False, encoding="utf-8")
        jobs = [("ohlc", config.INDEX_CODE)] + [("ohlc", s) for s in sorted(set(symbols))] + \
               [("summary", s) for s in sorted(set(symbols))]
        res = collect.collect_jobs(client, jobs)
        if res["failed"]:
            return False, f"{len(res['failed'])} nhóm tải lỗi. Xem data/logs/update_log.csv."
        clean.run()
        return True, "Đã tải và làm sạch dữ liệu."
    except SSIError as exc:
        return False, f"Chưa cập nhật được ({exc}). App vẫn dùng dữ liệu đã lưu."
    except Exception as exc:
        return False, f"Chưa cập nhật được: {exc}"


def expected_last_session() -> date:
    """Phiên gần nhất đã có dữ liệu cuối ngày: hôm nay nếu là ngày thường và đã qua 15h15 (giờ VN), nếu không thì ngày làm việc trước đó."""
    n = now_vn()
    d = n.date()
    if not (d.weekday() < 5 and (n.hour, n.minute) >= (15, 15)):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


@st.cache_resource(ttl=1800)
def _auto_guard() -> dict:
    """Mỗi 30 phút chỉ thử tự cập nhật một lần, tránh gọi SSI liên tục khi mở nhiều tab hoặc F5."""
    return {"done": False}


def maybe_auto_refresh(directory) -> None:
    if directory != config.CLEAN_DIR:
        return                                   # đang dùng bản dữ liệu chụp: không tự tải
    guard = _auto_guard()
    if guard["done"]:
        return
    try:
        latest = date.fromisoformat(str(pd.read_csv(directory / "index.csv")["date"].max())[:10])
    except Exception:
        return
    if latest >= expected_last_session():
        guard["done"] = True
        return
    guard["done"] = True
    with st.spinner("Đang tự động cập nhật dữ liệu mới từ SSI (khoảng 20-40 giây)..."):
        ok_, msg = refresh_data(list(st.session_state.pf["symbol"]))
    if "Thiếu khóa API" in msg:
        return                                   # máy không có khóa API (ví dụ máy giảng viên): im lặng dùng dữ liệu đã lưu
    get_data.clear(); last_prices.clear()
    st.session_state["flash"] = (ok_, "Tự động cập nhật: " + msg)


# ----------------------------------------------------------------------------- trạng thái danh mục
if "pf" not in st.session_state:
    base, cash0 = analyze.parse_portfolio(None)
    st.session_state.update(pf=base, cash_m=float(cash0 or 0) / 1e6, last_upload=None)

# ----------------------------------------------------------------------------- dữ liệu
directory = data_dir()
if directory is None:
    st.error("Chưa có dữ liệu. Chạy: `python -m portfolio_health.universe`, "
             "`python -m portfolio_health.collect --all`, `python -m portfolio_health.clean`.")
    st.stop()
maybe_auto_refresh(directory)
directory = data_dir() or directory
pfile = directory / ("prices.csv" if (directory / "prices.csv").exists() else "prices.csv.gz")
stamp = max(pfile.stat().st_mtime, (directory / "index.csv").stat().st_mtime)
data = get_data(str(directory), stamp)
using_snapshot = directory != config.CLEAN_DIR
prices_now = last_prices(str(directory), stamp)

symbols_all = sorted(data["prices"]["symbol"].unique())
board_of = dict(zip(data["universe"]["symbol"], data["universe"]["board"])) if data["universe"] is not None else {}
as_of = str(data["prices"]["date"].max())
age_days = (now_vn().date() - date.fromisoformat(as_of[:10])).days
qi = quality_info()
qs = qi.get("summary", {})
failed_syms = qi.get("failed_symbols", [])

# ----------------------------------------------------------------------------- trạng thái dữ liệu (thật, không mặc định "ok")
problems = []
if using_snapshot:
    pill, pcls = "Đang dùng bản dữ liệu chụp kèm bài nộp", "p-warn"
elif age_days > 4:
    pill, pcls = f"Dữ liệu cũ {age_days} ngày (đến phiên {dmy(as_of)})", "p-bad"
else:
    pill, pcls = f"Dữ liệu đến phiên {dmy(as_of)}", "p-ok"
if qs.get("price_jumps_total"):
    problems.append(f"{qs['price_jumps_total']:,} cảnh báo giá nhảy bất thường".replace(",", "."))
if qs.get("issues_by_type", {}).get("missing_session"):
    problems.append(f"{qs['issues_by_type']['missing_session']:,} mã thiếu phiên".replace(",", "."))
if failed_syms:
    problems.append(f"{len(failed_syms)} mã tải lỗi/không có dữ liệu")
if problems and pcls == "p-ok":
    pcls = "p-warn"
upd = datetime.fromtimestamp(stamp, now_vn().tzinfo).strftime("%d/%m/%Y %H:%M")
st.markdown(f"""
<div class="ph-hero">
  <div><h1>Portfolio Health</h1>
  <p>Kiểm tra sức khỏe danh mục cổ phiếu của bạn: lời hay lỗ, tập trung vào đâu, rủi ro so với thị trường
  và nếu thị trường giảm thì thiệt hại bao nhiêu. Dành cho nhà đầu tư cá nhân muốn tự rà soát danh mục của mình.</p></div>
  <div class="r"><span class="ph-pill {pcls}">{escape(pill)}</span><br>
  Cập nhật file dữ liệu: {upd} (giờ Việt Nam, UTC+7)<br>
  Nguồn: SSI API v3 (lưu trên máy, không phải thời gian thực) · {len(symbols_all)} mã có giá<br>
  {escape(' · '.join(problems)) if problems else 'Kiểm tra chất lượng: chưa phát hiện vấn đề'}</div>
</div>""", unsafe_allow_html=True)

# ----------------------------------------------------------------------------- tham số (đồng bộ giữa các tab)
DEFAULTS = {"cash_m": st.session_state.get("cash_m", 0.0), "rf": config.RISK_FREE_RATE * 100,
            "conc": int(round(config.CONCENTRATION_MAX * 100)), "bmax": float(config.BETA_MAX)}
for _k, _v in DEFAULTS.items():
    st.session_state.setdefault(_k, _v)
CONC_OPTS = sorted({30, 35, 40, 45, 50, st.session_state["conc"]})
BETA_OPTS = sorted({1.0, 1.1, 1.2, 1.3, 1.5, st.session_state["bmax"]})


def _sync(base: str, key: str) -> None:
    st.session_state[base] = st.session_state[key]


def _widget(kind: str, label: str, base: str, tab: str, **kw):
    """Cùng một tham số xuất hiện ở mọi tab: mỗi tab có widget riêng nhưng chung một giá trị gốc."""
    key = f"{base}__{tab}"
    st.session_state[key] = st.session_state[base]
    return getattr(st, kind)(label, key=key, on_change=_sync, args=(base, key), **kw)


def add_holding(sym, qty, cost) -> str | None:
    if not sym or qty <= 0 or cost <= 0:
        return "Cần chọn mã, số lượng lớn hơn 0 và giá vốn lớn hơn 0."
    new = pd.DataFrame([{"symbol": sym, "quantity": qty, "cost_price": cost}])
    st.session_state.pf, _ = analyze.parse_portfolio(pd.concat([st.session_state.pf, new], ignore_index=True))
    return None


def _add_cb(prefix: str) -> None:
    """Bấm nút 'Thêm vào danh mục': kiểm tra đủ mã, số lượng, giá vốn rồi mới thêm. Không dùng form nên Enter không thêm sớm."""
    err = add_holding(st.session_state.get(f"{prefix}_sym"), st.session_state.get(f"{prefix}_qty", 0),
                      st.session_state.get(f"{prefix}_cost", 0))
    st.session_state[f"{prefix}_err"] = err
    if not err:
        st.session_state[f"{prefix}_sym"] = None
        st.session_state[f"{prefix}_qty"] = 0
        st.session_state[f"{prefix}_cost"] = 0


def fmt_sym(s: str) -> str:
    return f"{s} ({board_of[s]})" if s in board_of else s



# ----------------------------------------------------------------------------- tính toán
analysis_error, res = None, None
cash_m, rf = st.session_state["cash_m"], st.session_state["rf"]
conc, bmax = st.session_state["conc"], st.session_state["bmax"]
try:
    res = analyze.run(st.session_state.pf, cash=cash_m * 1e6, risk_free=rf / 100,
                      concentration_max=conc / 100, beta_max=bmax, data=data)
except AnalysisError as exc:
    analysis_error = str(exc)

def params_panel(tab: str, quick_add: bool = False) -> None:
    with card_box():
        if quick_add:
            st.markdown("**Nhập danh mục**")
            px_ = f"qa_{tab}"
            st.selectbox("Mã cổ phiếu", symbols_all, index=None, placeholder="Gõ mã, ví dụ FPT",
                         format_func=fmt_sym, key=f"{px_}_sym")
            st.number_input("Số lượng cổ phiếu", min_value=0, step=100, key=f"{px_}_qty")
            st.number_input("Giá vốn (đồng/cổ phiếu)", min_value=0, step=100, key=f"{px_}_cost")
            st.button("Thêm vào danh mục", width="stretch", key=f"{px_}_btn", on_click=_add_cb, args=(px_,))
            if st.session_state.get(f"{px_}_err"):
                st.error(st.session_state[f"{px_}_err"])
            st.divider()
        else:
            st.markdown("**Tham số**")
        _widget("number_input", "Tiền mặt (triệu đồng)", "cash_m", tab, min_value=0.0, step=1.0)
        _widget("number_input", "Lãi suất phi rủi ro (%/năm)", "rf", tab, min_value=0.0, max_value=20.0, step=0.1)
        st.caption(f"Lãi suất phi rủi ro giả định để tính Sharpe Ratio, mặc định {vi(f'{config.RISK_FREE_RATE * 100:.1f}')}%/năm.")
        _widget("selectbox", "Cảnh báo khi một mã chiếm trên (%)", "conc", tab, options=CONC_OPTS)
        _widget("selectbox", "Cảnh báo khi Beta vượt", "bmax", tab, options=BETA_OPTS)
        st.button("Tính toán lại", key=f"recalc_{tab}", type="primary", width="stretch")
        if quick_add and res is not None:
            note = "Bản dữ liệu chụp kèm bài nộp" if using_snapshot else "Dữ liệu lưu trên máy"
            xlsx = report.build_xlsx(res, {"cash": cash_m * 1e6, "rf": rf / 100, "conc": conc / 100, "bmax": bmax}, note)
            st.download_button("Tải báo cáo kết quả (Excel)", xlsx, "bao_cao_danh_muc.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               width="stretch", key=f"dl_{tab}")
        if st.button("Cập nhật ngay (thủ công)", key=f"ref_{tab}", width="stretch"):
            with st.spinner("Đang tải dữ liệu từ SSI..."):
                ok_, msg = refresh_data(list(st.session_state.pf["symbol"]))
            get_data.clear(); last_prices.clear()
            st.session_state["flash"] = (ok_, msg)
            st.rerun()
        st.caption("Bạn tự nhập danh mục. Công cụ không kết nối tài khoản chứng khoán và không đặt lệnh.")


tabs = st.tabs(["Tổng quan", "Quản lý danh mục", "Phân tích rủi ro", "Mô phỏng thị trường", "Phương pháp và dữ liệu"])
t_ov, t_pf, t_risk, t_stress, t_method = tabs


def need_result() -> bool:
    if res is None:
        st.warning(analysis_error or "Chưa tính được kết quả.")
        st.info("Mở tab “Quản lý danh mục” để thêm hoặc sửa cổ phiếu.")
        return False
    return True


# ----------------------------------------------------------------------------- tổng quan
with t_ov:
    _pl, _pr = st.columns([1, 3.6])
    with _pl:
        params_panel("ov", True)
    with _pr:
        if need_result():
            mt, hold = res["metrics"], res["holdings"]
            trig = [a for a in res["alerts"] if a["triggered"]]
            n_cao = sum(1 for a in trig if SEVERITY.get(a["rule"]) == "Cao")
            n_chuy = len(trig) - n_cao
            label = res["overall"]["label"].split(":")[0].split(" —")[0].strip()
            color = {"Tốt": TEAL}.get(label, RED if res["overall"]["triggered"] >= 3 else AMBER)
            left, right = st.columns([1.05, 3])
            with left:
                st.markdown(f'<div class="ph-card" style="min-height:236px"><div class="l">Đánh giá chung</div>'
                            f'<div class="ph-rate" style="color:{color}">{escape(label)}</div>'
                            f'<span class="chip c-bad">{n_cao} cảnh báo cao</span>'
                            f'<span class="chip c-mid">{n_chuy} chú ý</span>'
                            f'<div class="s" style="margin-top:10px">Đếm theo số quy tắc rủi ro bị chạm (tối đa 6), '
                            f'không phải điểm số tự đặt. Xem chi tiết ở tab Phân tích rủi ro.</div></div>',
                            unsafe_allow_html=True)
            with right:
                r1 = st.columns(3)
                with r1[0]:
                    card("Tổng giá trị danh mục", vnd_short(mt["total_assets"]), f"Gồm {vnd_short(mt['cash'])} tiền mặt")
                with r1[1]:
                    card("Lãi/lỗ so với giá vốn", pct(mt["pnl_pct"], 1, True), f"{vnd_short(mt['pnl'])} trên cổ phiếu",
                         TEAL if mt["pnl"] >= 0 else RED)
                with r1[2]:
                    card("Beta danh mục", num(mt["beta"], 2),
                         "Nhạy hơn thị trường chung" if mt["beta"] > 1 else "Ít nhạy hơn thị trường chung")
                r2 = st.columns(3)
                with r2[0]:
                    card("Biến động (năm)", pct(mt["vol_annual"]), f"VN-Index: {pct(mt['index_vol_annual'])}")
                with r2[1]:
                    card("Sharpe Ratio", num(mt["sharpe"], 2), f"Lãi suất phi rủi ro {pct(mt['risk_free'])}")
                with r2[2]:
                    card("Mức tập trung (HHI)", num(mt["hhi"], 3), f"Tương đương {num(mt['effective_n'], 1)} mã hiệu dụng")
            if trig:
                t0 = trig[0]
                sev = "cao" if SEVERITY.get(t0["rule"]) == "Cao" else "chuy"
                more = f" Còn {len(trig) - 1} điều cần chú ý ở tab Phân tích rủi ro." if len(trig) > 1 else ""
                st.markdown(f'<div class="al {sev}"><b>Cảnh báo nổi bật, {escape(t0["rule"].lower())}:</b> '
                            f'{escape(t0["message"])}.{more}</div>', unsafe_allow_html=True)
            elif not mt.get("data_warnings"):
                st.markdown('<div class="al on"><b>Ổn:</b> không quy tắc nào bị chạm với các ngưỡng hiện tại.</div>',
                            unsafe_allow_html=True)
            for _w in mt.get("data_warnings", []):
                st.markdown(f'<div class="al chuy"><b>Lưu ý dữ liệu:</b> {escape(_w)}.</div>', unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            with card_box(c1):
                st.markdown("**Cơ cấu danh mục**")
                st.caption("Tỷ trọng theo giá trị hiện tại.")
                pie = pd.concat([hold[["symbol", "market_value"]].rename(columns={"symbol": "Mã", "market_value": "Giá trị"}),
                                 pd.DataFrame({"Mã": ["Tiền mặt"], "Giá trị": [mt["cash"]]})])
                fig = px.pie(pie, names="Mã", values="Giá trị", hole=0.6)
                fig.update_traces(textinfo="percent")
                fig.add_annotation(text=f"Tổng<br><b>{vnd_short(mt['total_assets'])}</b>", showarrow=False,
                                   font=dict(size=14))
                fig.update_layout(height=330, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig, width="stretch")
            with card_box(c2):
                st.markdown("**Hiệu suất so với VN-Index**")
                cum = pd.DataFrame({"Danh mục": (1 + res["portfolio_returns"]).cumprod() * 100,
                                    "VN-Index": (1 + res["index_returns"]).cumprod() * 100})
                st.caption(f"Cả hai quy về 100 tại đầu kỳ. Danh mục: {pct(cum['Danh mục'].iloc[-1] / 100 - 1, 1, True)} · "
                           f"VN-Index: {pct(cum['VN-Index'].iloc[-1] / 100 - 1, 1, True)}. "
                           "Danh mục giả định giữ nguyên tỷ trọng hiện tại.")
                fig = px.line(cum, color_discrete_sequence=[C_UP, C_LINE2], labels={"value": "", "date": "", "variable": ""})
                fig.update_layout(height=330, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.15))
                st.plotly_chart(fig, width="stretch")

# ----------------------------------------------------------------------------- quản lý danh mục
with t_pf:
    _pl, _pr = st.columns([1, 3.6])
    with _pl:
        params_panel("pf", False)
    with _pr:
        with card_box():
            st.markdown("**Thêm cổ phiếu vào danh mục**")
            st.caption("Nhập mã (gõ để tìm, đủ cổ phiếu HOSE, HNX, UPCoM), số lượng và giá vốn bạn đã mua.")
            f1, f2, f3 = st.columns([2, 1.2, 1.5])
            f1.selectbox("Mã cổ phiếu", symbols_all, index=None, placeholder="Gõ mã, ví dụ FPT",
                         format_func=lambda s: f"{s} ({board_of[s]})" if s in board_of else s, key="add_sym")
            f2.number_input("Số lượng", min_value=0, step=100, key="add_qty")
            f3.number_input("Giá vốn (đồng/cổ phiếu)", min_value=0, step=100, key="add_cost")
            st.button("Thêm vào danh mục", type="primary", key="add_btn", on_click=_add_cb, args=("add",))
            if st.session_state.get("add_err"):
                st.error(st.session_state["add_err"])

        # CSV: mẫu (chỉ dùng mã có thật trong dữ liệu), danh mục hiện tại, danh sách mã đầy đủ
        cand = [("FPT", 1000, 92000), ("VCB", 500, 76000), ("HPG", 2000, 28000),
                ("SHS", 3000, 15000), ("BSR", 2000, 20000)]
        rows = [(s, q, c) for s, q, c in cand if s in set(symbols_all)] or [(symbols_all[0], 100, 10000)]
        template = pd.DataFrame(rows + [("CASH", 1, 10_000_000)], columns=["symbol", "quantity", "cost_price"])
        cur = st.session_state.pf[["symbol", "quantity", "cost_price"]].copy()
        if cash_m > 0:
            cur = pd.concat([cur, pd.DataFrame([{"symbol": "CASH", "quantity": 1, "cost_price": round(cash_m * 1e6)}])],
                            ignore_index=True)
        all_list = pd.DataFrame({"symbol": sorted(set(symbols_all) | set(board_of))})
        all_list["board"] = all_list["symbol"].map(board_of)
        all_list["has_price"] = all_list["symbol"].isin(symbols_all).map({True: "Có", False: "Chưa có giá"})
        all_list["last_date"] = all_list["symbol"].map(prices_now["date"])
        all_list["last_close"] = all_list["symbol"].map(prices_now["close"])

        st.markdown("**Tải xuống và nhập danh mục**")
        r1 = st.columns(3)
        if res is not None:
            note = "Bản dữ liệu chụp kèm bài nộp" if using_snapshot else "Dữ liệu lưu trên máy"
            xlsx = report.build_xlsx(res, {"cash": cash_m * 1e6, "rf": rf / 100, "conc": conc / 100, "bmax": bmax}, note)
            r1[0].download_button("Tải báo cáo kết quả (Excel)", xlsx, "bao_cao_danh_muc.xlsx",
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  width="stretch", key="dl_pf_report", type="primary")
        r1[1].download_button(f"Tải danh sách {len(all_list)} mã (CSV)", csv_bytes(all_list), "danh_sach_ma_co_phieu.csv",
                              "text/csv", width="stretch")
        r1[2].download_button("Tải CSV mẫu để điền", csv_bytes(template), "danh_muc_mau.csv", "text/csv", width="stretch")
        r2 = st.columns([1, 2])
        r2[0].download_button("Lưu danh mục để nhập lại (CSV)", csv_bytes(cur), "danh_muc_cua_toi.csv", "text/csv", width="stretch")
        up = r2[1].file_uploader("Nhập danh mục từ CSV", type="csv", label_visibility="collapsed")
        st.caption("Báo cáo Excel có số liệu đã tính, diễn giải, cảnh báo, kịch bản. "
                   "'Lưu danh mục để nhập lại' chỉ lưu những gì bạn đã nhập (mã, số lượng, giá vốn, tiền mặt) để lần sau tải lên lại, "
                   "nên chỉ có 3 cột. CSV gồm: symbol, quantity, cost_price; dòng CASH: quantity = 1, cost_price = số tiền mặt (đồng).")
        if up is not None and st.session_state.last_upload != up.file_id:
            st.session_state.last_upload = up.file_id
            try:
                hold_up, cash_up = analyze.parse_portfolio(pd.read_csv(io.BytesIO(up.getvalue()), encoding="utf-8-sig"))
                st.session_state.pf = hold_up
                if cash_up is not None:
                    st.session_state.cash_m = cash_up / 1e6
                st.rerun()
            except Exception as exc:
                st.error(f"CSV không hợp lệ: {exc}")

        with card_box():
            st.markdown("**Chi tiết danh mục**")
            st.caption("Giá hiện tại là giá đóng cửa phiên gần nhất trong dữ liệu. Muốn sửa số lượng hoặc giá vốn: xóa dòng rồi thêm lại.")
            if res is None:
                st.warning(analysis_error)
            else:
                hold, mt = res["holdings"], res["metrics"]
                hdr = "".join(f'<th class="{"l" if i in (0, 7) else ""}">{t}</th>' for i, t in enumerate(
                    ["Mã", "Số lượng", "Giá vốn", "Giá hiện tại", "Giá trị (tr)", "Lãi/lỗ", "Tỷ trọng", "Thanh khoản"]))
                body = ""
                for r in hold.itertuples():
                    cls = "up" if r.pnl_pct >= 0 else "down"
                    wcls = "down" if r.weight > conc / 100 else ""
                    lr = r.liquidity_ratio
                    if pd.isna(lr):
                        badge = '<span class="bd na">Chưa rõ</span>'
                    elif lr <= config.LIQUIDITY_MAX:
                        badge = '<span class="bd ok">Đủ</span>'
                    else:
                        badge = '<span class="bd warn">Thấp</span>'
                    body += (f'<tr><td><b>{escape(r.symbol)}</b></td><td>{num(r.quantity)}</td><td>{num(r.cost_price)}</td>'
                             f'<td>{num(r.last_price)}</td><td>{num(r.market_value / 1e6, 1)}</td>'
                             f'<td class="{cls}">{pct(r.pnl_pct, 1, True)}</td>'
                             f'<td class="{wcls}"><b>{pct(r.weight)}</b></td><td class="l">{badge}</td></tr>')
                ccls = "down" if mt["cash_weight"] < config.CASH_MIN else ""
                body += (f'<tr><td><b>Tiền mặt</b></td><td>–</td><td>–</td><td>–</td><td>{num(mt["cash"] / 1e6, 1)}</td>'
                         f'<td>–</td><td class="{ccls}"><b>{pct(mt["cash_weight"])}</b></td><td class="l">–</td></tr>')
                tc, dc = st.columns([11, 1], gap="small")
                tc.markdown(f'<table class="ph pf"><tr class="h">{hdr}</tr>{body}</table>', unsafe_allow_html=True)
                with dc.container(key="delcol"):
                    st.markdown('<div style="height:34px"></div>', unsafe_allow_html=True)
                    for sym in hold["symbol"]:
                        if st.button("Xóa", key=f"del_{sym}", help=f"Xóa {sym} khỏi danh mục"):
                            st.session_state.pf = st.session_state.pf[st.session_state.pf["symbol"] != sym]
                            st.rerun()
                st.caption("Tỷ trọng màu nâu: vượt ngưỡng tập trung (hoặc tiền mặt dưới 5%). Thanh khoản \"Thấp\": vị thế vượt 5% giá trị giao dịch bình quân 20 phiên.")
            if res is None:
                for sym in list(st.session_state.pf["symbol"]):
                    if st.button(f"Xóa {sym}", key=f"del_{sym}"):
                        st.session_state.pf = st.session_state.pf[st.session_state.pf["symbol"] != sym]
                        st.rerun()
            if res is not None:
                flagged = []
                if "jump_flag" in data["prices"].columns:
                    jf = data["prices"][data["prices"]["symbol"].isin(hold["symbol"]) & data["prices"]["jump_flag"].astype(bool)]
                    flagged = sorted(jf["symbol"].unique())
                if flagged:
                    st.warning("Dữ liệu của " + ", ".join(flagged) + " có ngày giá nhảy vượt biên độ sàn "
                               "(có thể do chia cổ tức, tách cổ phiếu hoặc thiếu phiên). Beta và biến động của mã này nên xem thận trọng.")

        with st.expander(f"Danh sách {len(board_of) or len(symbols_all)} mã được hệ thống nhận diện"):
            st.dataframe(all_list, hide_index=True, width="stretch")

# ----------------------------------------------------------------------------- rủi ro
with t_risk:
    _pl, _pr = st.columns([1, 3.6])
    with _pl:
        params_panel("risk", False)
    with _pr:
        if need_result():
            mt, hold, corr = res["metrics"], res["holdings"], res["corr"]
            expl = {"Tập trung": "Biến động của mã này ảnh hưởng đáng kể đến cả danh mục.",
                    "Beta": "Khi VN-Index giảm 1% danh mục có xu hướng giảm khoảng " + num(mt["beta"], 2) + "%.",
                    "Biến động": "Danh mục dao động mạnh hơn thị trường chung.",
                    "Tiền mặt": "Tiền mặt thấp nghĩa là ít dự phòng khi cần.",
                    "Tương quan": "Các mã đi cùng nhau thì đa dạng hóa yếu.",
                    "Thanh khoản": "Vị thế lớn so với giao dịch bình quân thì khó bán nhanh."}
            with card_box():
                st.markdown("**Cảnh báo rủi ro và giải thích**")
                for a in res["alerts"]:
                    if a["triggered"]:
                        sev = SEVERITY.get(a["rule"], "Chú ý")
                        cls = "cao" if sev == "Cao" else "chuy"
                        st.markdown(f'<div class="al {cls}"><b>{sev}, {escape(a["rule"].lower())}:</b> '
                                    f'{escape(a["message"])}. {escape(expl.get(a["rule"], ""))}</div>', unsafe_allow_html=True)
                    elif a.get("unknown"):
                        st.markdown(f'<div class="al chuy"><b>Chưa đủ dữ liệu, {escape(a["rule"].lower())}:</b> {escape(a["message"])}</div>',
                                    unsafe_allow_html=True)
                    else:
                        st.markdown(f'<div class="al on"><b>Ổn, {escape(a["rule"].lower())}:</b> {escape(a["message"])}</div>',
                                    unsafe_allow_html=True)
            k1, k2 = st.columns(2)
            with card_box(k1):
                st.markdown("**Ma trận tương quan**")
                st.caption("Tương quan lợi suất ngày. Càng gần 1 thì hai mã càng đi cùng nhau, đa dạng hóa càng yếu.")
                if len(hold) >= 2:
                    fig = px.imshow(corr.round(2), text_auto=True, zmin=-1, zmax=1, color_continuous_scale="RdBu_r")
                    fig.update_layout(height=min(700, 150 + 55 * len(hold)), margin=dict(l=0, r=0, t=10, b=0))
                    st.plotly_chart(fig, width="stretch")
                else:
                    st.info("Cần ít nhất 2 mã để vẽ ma trận tương quan.")
            with card_box(k2):
                st.markdown("**Mức lỗ ngày có thể gặp (VaR)**")
                st.caption("Phân phối lợi suất ngày của danh mục. Vạch đỏ là ngưỡng VaR 95%.")
                fig = px.histogram(res["portfolio_returns"], nbins=40, labels={"value": "Lợi suất ngày"},
                                   color_discrete_sequence=["#3B5BDB"])
                fig.add_vline(x=-mt["var_95_pct"], line_dash="dash", line_color=C_DOWN)
                fig.update_layout(height=300, showlegend=False, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig, width="stretch")
                st.markdown(f"**VaR 95% (1 ngày):** mức lỗ {pct(mt['var_95_pct'], 2)}, tương đương khoảng "
                            f"**{vnd_short(mt['var_95_vnd'])}**. Mức lỗ này bị vượt ở khoảng 5% số phiên tệ nhất trong dữ liệu quá khứ, không phải mức lỗ tối đa và không đảm bảo cho tương lai.")
            fn = hold[["symbol", "foreign_net_20d"]].dropna()
            if len(fn):
                with card_box():
                    fig = px.bar(fn.assign(**{"Tỷ đồng": fn["foreign_net_20d"] / 1e9}), x="symbol", y="Tỷ đồng",
                                 labels={"symbol": "Mã"}, color=fn["foreign_net_20d"] > 0,
                                 color_discrete_map={True: C_UP, False: C_DOWN}, title="Khối ngoại mua/bán ròng 20 phiên (dương = mua ròng)")
                    fig.update_layout(height=260, showlegend=False, margin=dict(l=0, r=0, t=40, b=0))
                    st.plotly_chart(fig, width="stretch")
                    st.caption("Chỉ hiện mã có dữ liệu khối ngoại.")

# ----------------------------------------------------------------------------- mô phỏng
with t_stress:
    _pl, _pr = st.columns([1, 3.6])
    with _pl:
        params_panel("stress", False)
    with _pr:
        if need_result():
            mt = res["metrics"]
            s1 = st.columns(3)
            with s1[0]:
                card("Giá trị cổ phiếu", vnd_short(mt["total_assets"] - mt["cash"]), "Phần chịu rủi ro thị trường")
            with s1[1]:
                card("Beta danh mục", num(mt["beta"], 2), "Hệ số nhạy với VN-Index")
            with s1[2]:
                card("Tiền mặt dự phòng", vnd_short(mt["cash"]), "Không bị ảnh hưởng trong mô phỏng")
            with card_box():
                st.markdown("**Nếu thị trường giảm thì sao?**")
                st.caption("Ước lượng tuyến tính: tổng tài sản × Beta danh mục × mức giảm của VN-Index. "
                           "Beta danh mục đã tính cả phần tiền mặt (không biến động) nên không trừ tiền mặt thêm lần nữa.")
                names = {-0.05: "Điều chỉnh nhẹ", -0.10: "Giảm mạnh", -0.20: "Khủng hoảng"}
                body = "".join(
                    f"<tr><td>{names.get(s['market_shock'], 'Tùy chọn')}</td><td>{pct(s['market_shock'], 0, True)}</td>"
                    f"<td class='down'>{vnd_short(s['portfolio_change_vnd'])}</td>"
                    f"<td>{vnd_short(mt['total_assets'] + s['portfolio_change_vnd'])}</td>"
                    f"<td>{pct(s['portfolio_change_pct'], 1, True)}</td></tr>" for s in res["stress"])
                st.markdown("<table class='ph'><tr><th>Kịch bản</th><th>VN-Index</th><th>Thiệt hại ước tính</th>"
                            f"<th>Tài sản còn lại</th><th>Thay đổi</th></tr>{body}</table>", unsafe_allow_html=True)
                st.markdown("**Tự thử một mức giảm khác**")
                st.caption("Ba kịch bản trên là mức cố định (5%, 10%, 20%). Kéo thanh dưới đây để xem thiệt hại nếu VN-Index "
                           "giảm một mức bạn chọn; kết quả hiện ngay bên dưới. Thanh này chỉ để tính thử, không thay đổi danh mục.")
                shock = st.slider("VN-Index giảm (%)", -40, -1, -15)
                one = stress_mod.beta_stress(mt["total_assets"], mt["beta"], [shock / 100])[0]
                m1, m2 = st.columns(2)
                m1.metric(f"Thiệt hại ước tính nếu VN-Index {shock}%", vnd_short(one["portfolio_change_vnd"]),
                          pct(one["portfolio_change_pct"], 1, True), delta_color="off")
                m2.metric("Tài sản còn lại", vnd_short(mt["total_assets"] + one["portfolio_change_vnd"]))
                st.caption("Đây không phải dự báo. Quan hệ thực tế giữa danh mục và thị trường có thể khác khi thị trường biến động mạnh.")

# ----------------------------------------------------------------------------- phương pháp
with t_method:
    _pl, _pr = st.columns([1, 3.6])
    with _pl:
        params_panel("method", False)
    with _pr:
        with card_box():
            st.markdown("**Công thức**")
            st.markdown(f"""
- **Giá trị và lãi/lỗ** = số lượng × giá hiện tại; so với giá vốn.
- **Lợi suất ngày** = giá đóng cửa hôm nay ÷ giá đóng cửa phiên trước − 1.
- **HHI** = tổng bình phương tỷ trọng cổ phiếu sau chuẩn hóa, không tính tiền mặt. Số mã hiệu dụng = 1 ÷ HHI.
- **Beta** = Cov(lợi suất danh mục, lợi suất VN-Index) ÷ Var(lợi suất VN-Index).
- **Biến động** = độ lệch chuẩn lợi suất ngày × √{config.TRADING_DAYS}.
- **Sharpe** = (lợi suất năm − lãi suất phi rủi ro) ÷ biến động năm.
- **VaR lịch sử 95%** = mức lỗ ngày tại phân vị thứ 5% của lợi suất (lấy dấu dương, tối thiểu 0).
- **Thanh khoản** = giá trị vị thế ÷ giá trị giao dịch bình quân {config.LIQUIDITY_WINDOW} phiên.
- **Mô phỏng** = tổng tài sản × Beta danh mục × mức giảm của VN-Index. Tỷ trọng giữ cố định, tiền mặt không sinh lời.
""")
    with card_box():
        st.markdown("**Trạng thái dữ liệu**")
        st.caption("Số liệu lấy thật từ bước làm sạch và nhật ký tải, không phải nhãn mặc định.")
        it = qs.get("issues_by_type", {})
        rows = [
            ("Nguồn", "SSI API v3: nến ngày (data/ohlc), tóm tắt giao dịch (data/securitiesSummary), danh sách mã (data/masterdata)"),
            ("Phạm vi", f"{len(symbols_all)} mã (HOSE, HNX, UPCoM) + VN-Index, tối đa 12 tháng"),
            ("Dữ liệu đến phiên", f"{dmy(as_of)} (cách hôm nay {age_days} ngày)"),
            ("Số phiên dùng để tính", str(res["metrics"]["sessions_used"]) if res else "Chưa tính"),
            ("Mã đã làm sạch", str(qs.get("symbols_cleaned", "chưa có"))),
            ("Mã không tải được / không có dữ liệu", f"{len(failed_syms)}" + (f" (ví dụ: {', '.join(failed_syms[:8])})" if failed_syms else "")),
            ("Số mã thiếu phiên giao dịch", str(it.get("missing_session", "chưa có"))),
            ("Ngày giá nhảy vượt biên độ sàn", str(qs.get("price_jumps_total", "chưa có"))),
            ("Tự cập nhật", "Khi mở app, nếu đã có phiên mới (sau 15h15 ngày giao dịch) và máy có khóa API trong .env, app tự tải mã trong danh mục và VN-Index. Cả thị trường: chạy collect --all rồi clean."),
            ("Chế độ", "Bản dữ liệu chụp kèm bài nộp" if using_snapshot else "Dữ liệu lưu trên máy"),
        ]
        st.markdown("<table class='ph'>" + "".join(f"<tr><td>{escape(a)}</td><td style='text-align:left;font-weight:400'>{escape(b)}</td></tr>"
                                                      for a, b in rows) + "</table>", unsafe_allow_html=True)
        st.caption("Giá nhảy bất thường nhiều ở mã UPCoM ít giao dịch (thiếu phiên liền trước) hoặc có chia cổ tức/tách cổ phiếu. "
                   "App chỉ cảnh báo, không tự sửa giá.")
        if qs:
            with st.expander("Kết quả kiểm tra chất lượng (chi tiết)"):
                st.json(qs, expanded=False)
        ul = config.LOG_DIR / "update_log.csv"
        if ul.exists():
            with st.expander("Nhật ký tải dữ liệu gần nhất"):
                _lg = pd.read_csv(ul).tail(15).copy()
                _lg["status"] = _lg["status"].map({"ok": "Thành công", "empty": "Không có dữ liệu mới",
                                                   "error": "Lỗi tải"}).fillna(_lg["status"])
                _lg = _lg.rename(columns={"timestamp": "Thời điểm", "endpoint": "Nguồn dữ liệu", "symbol": "Mã",
                                          "status": "Trạng thái", "rows": "Số dòng", "message": "Khoảng ngày / ghi chú"})
                st.dataframe(_lg, hide_index=True, width="stretch")
    with card_box():
        st.markdown("**Cơ sở của các ngưỡng và tham số mặc định**")
        st.markdown(f"""
| Quy tắc | Ngưỡng | Cơ sở |
|---|---|---|
| Tập trung | một mã > {config.CONCENTRATION_MAX:.0%} tổng tài sản | Dựa trên nguyên tắc đa dạng hóa của Markowitz (1952). Ngưỡng do tác giả quy ước, người dùng có thể điều chỉnh. |
| Beta | danh mục > {config.BETA_MAX} | Beta > 1 phản ánh độ nhạy với thị trường cao hơn. Ngưỡng 1,2 do tác giả quy ước, người dùng có thể điều chỉnh. |
| Tiền mặt | < {config.CASH_MIN:.0%} tổng tài sản | Ngưỡng quy ước nhằm duy trì khoản tiền mặt dự phòng. |
| Tương quan | cặp mã > {config.CORR_MAX} | Ngưỡng quy ước nhằm nhận diện các cặp cổ phiếu có tương quan cao. |
| Thanh khoản | vị thế > {config.LIQUIDITY_MAX:.0%} giá trị giao dịch bình quân {config.LIQUIDITY_WINDOW} phiên | Ngưỡng quy ước nhằm nhận diện vị thế lớn so với giá trị giao dịch bình quân. Không phải quy định của HOSE hay SSI. |
| VaR | mức tin cậy 95%, lịch sử | Mức tin cậy 95% được lựa chọn để đo lường rủi ro. Có backtest để đối chiếu tỷ lệ vượt VaR trong quá khứ. |
| Lãi suất phi rủi ro | {config.RISK_FREE_RATE:.1%}/năm | Mức giả định phục vụ tính toán Sharpe Ratio, người dùng có thể điều chỉnh. |

""")
    with card_box():
        st.markdown("**Giới hạn và sử dụng có trách nhiệm**")
        st.markdown(f"""
- {config.DISCLAIMER}
- Dữ liệu theo ngày, không phải thời gian thực. Trạng thái điều chỉnh giá do cổ tức và tách cổ phiếu chưa được xác minh đầy đủ.
- Các ngưỡng cảnh báo do tác giả quy ước. Người dùng có thể điều chỉnh ngưỡng tập trung và Beta.
- Chỉ gồm cổ phiếu 3 ký tự trên HOSE, HNX, UPCoM; không gồm ETF, chứng quyền, phái sinh.
- Hệ thống yêu cầu tối thiểu {config.MIN_SESSIONS} phiên chung có đầy đủ dữ liệu lợi suất của các cổ phiếu trong danh mục và VN-Index.
- Kết quả quá khứ không đảm bảo diễn biến tương lai.
""")