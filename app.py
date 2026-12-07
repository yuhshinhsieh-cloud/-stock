"""
app.py
台美股＋加密貨幣智能看盤與庫存管理系統 (Streamlit Cloud Ready)
"""

from __future__ import annotations

import hashlib
import importlib
import json
import time
from typing import Any, Dict, List

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import streamlit.components.v1 as components

# 自動相容載入 core_engine（支援 core_engine.py 或帶編號後綴檔名）
_ce = None
for _mod_name in ("core_engine", "core_engine_7", "core_engine_6"):
    try:
        _cand = importlib.import_module(_mod_name)
        if hasattr(_cand, "DEFAULT_CRYPTO_SYMBOLS") and hasattr(_cand, "compute_surge_ranking"):
            _ce = _cand
            break
    except Exception:
        continue

if _ce is None:
    st.error(
        "❌ 找不到 `core_engine.py`！請確認 GitHub 倉庫中已上傳 `core_engine.py`。"
    )
    st.stop()

DEFAULT_CRYPTO_SYMBOLS = _ce.DEFAULT_CRYPTO_SYMBOLS
LEDGER_FILE = _ce.LEDGER_FILE
compute_indicators = _ce.compute_indicators
compute_price_volume_levels = _ce.compute_price_volume_levels
compute_surge_ranking = _ce.compute_surge_ranking
compute_trendlines_and_fib = _ce.compute_trendlines_and_fib
fetch_crypto_quotes = _ce.fetch_crypto_quotes
fetch_ohlcv = _ce.fetch_ohlcv
fetch_quote_batch = _ce.fetch_quote_batch
fetch_tw_market_all = _ce.fetch_tw_market_all
fetch_us_market_all = _ce.fetch_us_market_all
get_usd_twd_rate = _ce.get_usd_twd_rate
load_ledger = _ce.load_ledger
parse_uploaded_portfolio_file = _ce.parse_uploaded_portfolio_file
save_ledger = _ce.save_ledger
scan_15m_5m_slope = _ce.scan_15m_5m_slope

st.set_page_config(
    page_title="台美股＋加密貨幣智能戰情室",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ==============================================================================
# 樣式規範：還原緊湊戰情室排版 ＋ 單列橫向滑動分頁膠囊列（禁止折行與縱向堆疊）
# ==============================================================================
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 0.9rem !important;
        padding-bottom: 1.8rem !important;
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
        max-width: 1400px;
    }

    /* 頂部 4 大資產總覽卡片：手機 2x2 緊湊格線、桌面 4 欄並排 */
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 10px;
        margin-bottom: 8px;
    }
    @media (max-width: 768px) {
        .kpi-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 8px;
        }
    }
    .kpi-card {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 10px 12px;
        color: #f8fafc;
    }
    .kpi-title {
        font-size: 0.78rem;
        color: #94a3b8;
        margin-bottom: 2px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .kpi-value {
        font-size: 1.22rem;
        font-weight: 700;
        letter-spacing: 0.2px;
        line-height: 1.25;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .kpi-sub {
        font-size: 0.75rem;
        margin-top: 3px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .up-tw { color: #ef4444; font-weight: 700; }
    .down-tw { color: #22c55e; font-weight: 700; }

    /* 強制所有橫向 Radio 導覽列維持「單列不折行橫向滑動膠囊」 */
    div[data-testid="stRadio"] > div[role="radiogroup"] {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        overflow-x: auto !important;
        overflow-y: hidden !important;
        -webkit-overflow-scrolling: touch !important;
        gap: 8px !important;
        padding: 4px 2px 8px 2px !important;
        scrollbar-width: none;
    }
    div[data-testid="stRadio"] > div[role="radiogroup"]::-webkit-scrollbar {
        display: none;
    }
    div[data-testid="stRadio"] label[data-baseweb="radio"] {
        flex: 0 0 auto !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        white-space: nowrap !important;
        word-break: keep-all !important;
        background: #1e293b !important;
        border: 1px solid #334155 !important;
        border-radius: 999px !important;
        padding: 7px 14px !important;
        margin: 0 !important;
        cursor: pointer !important;
        transition: all 0.15s ease-in-out;
    }
    /* 隱藏原生 radio 圓圈（相容所有 Streamlit 版本 DOM 結構） */
    div[data-testid="stRadio"] label[data-baseweb="radio"] > div:not([data-testid="stMarkdownContainer"]),
    div[data-testid="stRadio"] label[data-baseweb="radio"] input[type="radio"] {
        display: none !important;
    }
    div[data-testid="stRadio"] label[data-baseweb="radio"] [data-testid="stMarkdownContainer"],
    div[data-testid="stRadio"] label[data-baseweb="radio"] p {
        font-size: 0.88rem !important;
        font-weight: 600 !important;
        color: #e2e8f0 !important;
        margin: 0 !important;
        padding: 0 !important;
        white-space: nowrap !important;
        word-break: keep-all !important;
        line-height: 1.2 !important;
    }
    div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) {
        background: #ef4444 !important;
        border-color: #ef4444 !important;
    }
    div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) p {
        color: #ffffff !important;
        font-weight: 700 !important;
    }

    /* 強制 st.tabs 分頁列維持單列橫向滑動 */
    div[data-baseweb="tab-list"] {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        overflow-x: auto !important;
        -webkit-overflow-scrolling: touch !important;
        scrollbar-width: none;
    }
    div[data-baseweb="tab-list"]::-webkit-scrollbar {
        display: none;
    }
    div[data-baseweb="tab-list"] > button {
        flex: 0 0 auto !important;
        white-space: nowrap !important;
    }

    div[data-testid="stButton"] > button {
        border-radius: 10px;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# Session State 初始化與瀏覽器 localStorage 本機保險箱雙向同步
# ==============================================================================
def _get_github_token() -> str:
    try:
        return st.secrets.get("GITHUB_TOKEN", "")
    except Exception:
        return ""


def _get_github_repo() -> str:
    try:
        return st.secrets.get("GITHUB_REPO", "yuhshinhsieh-cloud/-stock")
    except Exception:
        return "yuhshinhsieh-cloud/-stock"


def _persist_portfolio(records: List[Dict[str, Any]]) -> str:
    st.session_state["portfolio"] = records
    ok, msg = save_ledger(
        records,
        filepath=LEDGER_FILE,
        github_token=_get_github_token(),
        github_repo=_get_github_repo(),
    )
    st.session_state["last_save_msg"] = msg
    return msg


NAV_ITEMS = ["📊 帳務", "📈 看盤", "🚀 急拉監控", "🔥 成交量Top50", "🪙 加密貨幣"]

if "portfolio" not in st.session_state:
    st.session_state["portfolio"] = load_ledger(LEDGER_FILE)

# 在 st.radio 建立之前套用待切換分頁，避免 StreamlitWidgetAlreadyInstantiatedError
if st.session_state.get("_pending_active_tab") in NAV_ITEMS:
    st.session_state["active_tab"] = st.session_state.pop("_pending_active_tab")

if "active_tab" not in st.session_state or st.session_state["active_tab"] not in NAV_ITEMS:
    st.session_state["active_tab"] = "📊 帳務"

if "ledger_view_mode" not in st.session_state:
    st.session_state["ledger_view_mode"] = "💰 全部庫存"

if "chart_symbol" not in st.session_state:
    st.session_state["chart_symbol"] = "2330"

if "chart_market" not in st.session_state:
    st.session_state["chart_market"] = "TW"

if "custom_cryptos" not in st.session_state:
    st.session_state["custom_cryptos"] = list(DEFAULT_CRYPTO_SYMBOLS)

if "last_uploaded_hash" not in st.session_state:
    st.session_state["last_uploaded_hash"] = ""

portfolio_json_str = json.dumps(st.session_state["portfolio"], ensure_ascii=False)
components.html(
    f"""
    <script>
    (function() {{
        const KEY = "yuanta_portfolio_vault_v1";
        const serverData = {portfolio_json_str};
        try {{
            if (Array.isArray(serverData) && serverData.length > 0) {{
                localStorage.setItem(KEY, JSON.stringify(serverData));
            }} else {{
                const cached = localStorage.getItem(KEY);
                if (cached) {{
                    const parsed = JSON.parse(cached);
                    if (Array.isArray(parsed) && parsed.length > 0) {{
                        const url = new URL(window.parent.location.href);
                        if (!url.searchParams.get("vault_restored")) {{
                            url.searchParams.set("vault_data", encodeURIComponent(cached));
                            url.searchParams.set("vault_restored", "1");
                            window.parent.history.replaceState(null, "", url.toString());
                        }}
                    }}
                }}
            }}
        }} catch (e) {{ console.warn("Vault sync skipped:", e); }}
    }})();
    </script>
    """,
    height=0,
)

q_params = st.query_params
if not st.session_state["portfolio"] and "vault_data" in q_params:
    try:
        restored = json.loads(q_params["vault_data"])
        if isinstance(restored, list) and len(restored) > 0:
            _persist_portfolio(restored)
            st.toast("🔐 已自動從瀏覽器本機保險箱還原您的全部庫存！", icon="✅")
    except Exception:
        pass


# ==============================================================================
# 快取行情查詢輔助函數
# ==============================================================================
@st.cache_data(ttl=120, show_spinner=False)
def cached_usd_twd() -> float:
    return get_usd_twd_rate()


@st.cache_data(ttl=60, show_spinner=False)
def cached_portfolio_valuation(portfolio_key: str, usd_twd: float) -> pd.DataFrame:
    records = json.loads(portfolio_key)
    if not records:
        return pd.DataFrame()
    return fetch_quote_batch(records, usd_twd)


@st.cache_data(ttl=60, show_spinner=False)
def cached_tw_market() -> pd.DataFrame:
    return fetch_tw_market_all()


@st.cache_data(ttl=60, show_spinner=False)
def cached_us_market() -> pd.DataFrame:
    return fetch_us_market_all()


def jump_to_chart(symbol: str, market: str) -> None:
    """搭配 button 的 on_click callback 使用，安全切換至看盤頁並載入指定標的。"""
    st.session_state["chart_symbol"] = str(symbol).strip().upper()
    st.session_state["chart_market"] = str(market).strip().upper()
    st.session_state["_pending_active_tab"] = "📈 看盤"
    try:
        st.session_state["active_tab"] = "📈 看盤"
    except Exception:
        pass


# ==============================================================================
# 頂部標題與 4 大資產總覽板塊（緊湊 2x2 / 4 欄排版）
# ==============================================================================
usd_twd = cached_usd_twd()
val_df = cached_portfolio_valuation(portfolio_json_str, usd_twd)

if not val_df.empty:
    total_twd = float(val_df["台幣市值(TWD)"].sum())
    total_pnl_twd = float(val_df["台幣損益(TWD)"].sum())
    total_cost_twd = total_twd - total_pnl_twd
    total_pnl_pct = (total_pnl_twd / total_cost_twd * 100.0) if total_cost_twd > 0 else 0.0

    tw_df = val_df[val_df["市場"] == "TW"]
    tw_total_twd = float(tw_df["台幣市值(TWD)"].sum()) if not tw_df.empty else 0.0
    tw_pnl_twd = float(tw_df["台幣損益(TWD)"].sum()) if not tw_df.empty else 0.0

    usd_df = val_df[val_df["市場"].isin(["US", "CRYPTO"])]
    usd_total_orig = float(usd_df["原幣市值"].sum()) if not usd_df.empty else 0.0
    usd_pnl_orig = float(usd_df["原幣損益"].sum()) if not usd_df.empty else 0.0
else:
    total_twd = total_pnl_twd = total_pnl_pct = 0.0
    tw_total_twd = tw_pnl_twd = 0.0
    usd_total_orig = usd_pnl_orig = 0.0

st.markdown(
    f"""
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:8px;">
        <div style="font-size:1.18rem; font-weight:700;">📈 台美股＋加密貨幣智能戰情室</div>
        <div style="font-size:0.82rem; color:#94a3b8;">💱 USD/TWD：<b>{usd_twd:.2f}</b> ｜ 庫存：<b>{len(st.session_state['portfolio'])}</b> 檔</div>
    </div>
    """,
    unsafe_allow_html=True,
)

sign = "+" if total_pnl_twd >= 0 else ""
pnl_cls = "up-tw" if total_pnl_twd >= 0 else "down-tw"
tw_sign = "+" if tw_pnl_twd >= 0 else ""
tw_cls = "up-tw" if tw_pnl_twd >= 0 else "down-tw"
us_sign = "+" if usd_pnl_orig >= 0 else ""
us_cls = "up-tw" if usd_pnl_orig >= 0 else "down-tw"

st.markdown(
    f"""
    <div class="kpi-grid">
        <div class="kpi-card">
            <div class="kpi-title">💰 總資產市值 (TWD)</div>
            <div class="kpi-value">NT$ {total_twd:,.0f}</div>
            <div class="kpi-sub" style="color:#94a3b8;">台股＋美元/加密資產折算</div>
        </div>
        <div class="kpi-card">
            <div class="kpi-title">📊 未實現總損益 (TWD)</div>
            <div class="kpi-value {pnl_cls}">{sign}NT$ {total_pnl_twd:,.0f}</div>
            <div class="kpi-sub {pnl_cls}">報酬率：{sign}{total_pnl_pct:.2f}%</div>
        </div>
        <div class="kpi-card">
            <div class="kpi-title">🇹🇼 台股庫存 (TWD)</div>
            <div class="kpi-value">NT$ {tw_total_twd:,.0f}</div>
            <div class="kpi-sub {tw_cls}">損益：{tw_sign}NT$ {tw_pnl_twd:,.0f}</div>
        </div>
        <div class="kpi-card">
            <div class="kpi-title">🇺🇸 海外 / 美元 (USD)</div>
            <div class="kpi-value">$ {usd_total_orig:,.2f}</div>
            <div class="kpi-sub {us_cls}">損益：{us_sign}$ {usd_pnl_orig:,.2f}</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# 主功能導覽列（橫向滑動切換頁面，不縱向捲動）
# ==============================================================================
active_tab = st.radio(
    "功能頁面切換",
    options=NAV_ITEMS,
    horizontal=True,
    label_visibility="collapsed",
    key="active_tab",
)


# ==============================================================================
# 分頁 1：📊 帳務
# ==============================================================================
if active_tab == "📊 帳務":
    with st.expander("📂 開啟庫存檔案（選取 .json 備份檔或元大證券 .csv 即自動載入並存檔）", expanded=len(st.session_state["portfolio"]) == 0):
        up_col1, up_col2 = st.columns([2, 1])
        with up_col1:
            uploaded = st.file_uploader(
                "拖曳或選取檔案（支援 yuanta_portfolio_ledger.json 或元大證券庫存明細 .csv）",
                type=["json", "csv"],
                key="ledger_uploader",
            )
            if uploaded is not None:
                raw_bytes = uploaded.getvalue()
                file_hash = hashlib.md5(raw_bytes).hexdigest()
                if file_hash != st.session_state["last_uploaded_hash"]:
                    parsed = parse_uploaded_portfolio_file(raw_bytes, uploaded.name)
                    st.session_state["last_uploaded_hash"] = file_hash
                    if parsed:
                        msg = _persist_portfolio(parsed)
                        st.success(f"✅ 已從 `{uploaded.name}` 自動載入 **{len(parsed)}** 檔庫存並完成存檔！（{msg}）")
                        st.rerun()
                    else:
                        st.error("⚠️ 無法從該檔案解析出有效庫存欄位，請確認包含股票代號與股數。")
        with up_col2:
            st.download_button(
                label="⬇️ 下載最新 JSON 備份檔",
                data=portfolio_json_str.encode("utf-8"),
                file_name=LEDGER_FILE,
                mime="application/json",
                use_container_width=True,
            )
            if st.session_state.get("last_save_msg"):
                st.caption(f"💾 狀態：{st.session_state['last_save_msg']}")

    VIEW_MODES = ["💰 全部庫存", "📊 損益排行", "🇹🇼 台股/ETF", "🇺🇸 海外/加密"]
    if st.session_state["ledger_view_mode"] not in VIEW_MODES:
        st.session_state["ledger_view_mode"] = "💰 全部庫存"

    view_mode = st.radio(
        "帳務視角篩選",
        options=VIEW_MODES,
        horizontal=True,
        label_visibility="collapsed",
        key="ledger_view_mode",
    )

    if val_df.empty:
        st.info("目前尚無庫存資料。您可於上方開啟 `.json` / 元大 `.csv` 檔案，或在下方手動新增持股。")
    else:
        if view_mode == "🇹🇼 台股/ETF":
            disp_df = val_df[val_df["市場"] == "TW"].copy()
        elif view_mode == "🇺🇸 海外/加密":
            disp_df = val_df[val_df["市場"].isin(["US", "CRYPTO"])].copy()
        elif view_mode == "📊 損益排行":
            disp_df = val_df.sort_values("台幣損益(TWD)", ascending=False).copy()
        else:
            disp_df = val_df.sort_values("台幣市值(TWD)", ascending=False).copy()

        if disp_df.empty:
            st.warning("此分類目前沒有持有標的。")
        else:
            chart_c1, chart_c2 = st.columns(2)
            if view_mode == "📊 損益排行":
                with chart_c1:
                    colors_pnl = ["#ef4444" if v >= 0 else "#22c55e" for v in disp_df["台幣損益(TWD)"]]
                    fig_pnl = go.Figure(
                        go.Bar(
                            x=disp_df["名稱"],
                            y=disp_df["台幣損益(TWD)"],
                            marker_color=colors_pnl,
                            text=[f"{v:+,.0f}" for v in disp_df["台幣損益(TWD)"]],
                            textposition="outside",
                        )
                    )
                    fig_pnl.update_layout(title="未實現損益排行 (TWD)｜紅漲綠跌", height=320, margin=dict(t=40, b=15, l=10, r=10))
                    st.plotly_chart(fig_pnl, use_container_width=True)

                with chart_c2:
                    colors_ret = ["#ef4444" if v >= 0 else "#22c55e" for v in disp_df["報酬率(%)"]]
                    fig_ret = go.Figure(
                        go.Bar(
                            x=disp_df["名稱"],
                            y=disp_df["報酬率(%)"],
                            marker_color=colors_ret,
                            text=[f"{v:+.2f}%" for v in disp_df["報酬率(%)"]],
                            textposition="outside",
                        )
                    )
                    fig_ret.update_layout(title="各檔報酬率對比 (%)", height=320, margin=dict(t=40, b=15, l=10, r=10))
                    st.plotly_chart(fig_ret, use_container_width=True)
            else:
                val_col = "原幣市值" if view_mode == "🇺🇸 海外/加密" else "台幣市值(TWD)"
                unit_txt = "USD" if view_mode == "🇺🇸 海外/加密" else "TWD"
                with chart_c1:
                    fig_pie = px.pie(
                        disp_df,
                        names="名稱",
                        values=val_col,
                        title=f"資產配置比例 ({unit_txt})",
                        hole=0.42,
                    )
                    fig_pie.update_layout(height=320, margin=dict(t=40, b=15, l=10, r=10))
                    st.plotly_chart(fig_pie, use_container_width=True)

                with chart_c2:
                    fig_bar = px.bar(
                        disp_df.sort_values(val_col, ascending=True),
                        x=val_col,
                        y="名稱",
                        orientation="h",
                        title=f"各檔市值分布 ({unit_txt})",
                        text_auto=",.0f" if unit_txt == "TWD" else ",.2f",
                    )
                    fig_bar.update_layout(height=320, margin=dict(t=40, b=15, l=10, r=10))
                    st.plotly_chart(fig_bar, use_container_width=True)

            st.dataframe(
                disp_df.drop(columns=["yf_ticker"]),
                use_container_width=True,
                hide_index=True,
            )

            q_c1, q_c2 = st.columns([3, 1])
            with q_c1:
                pick_row = st.selectbox(
                    "選擇庫存標的直接開啟技術分析 K 線",
                    options=disp_df["代號"].tolist(),
                    format_func=lambda s: f"{s} - {disp_df.loc[disp_df['代號'] == s, '名稱'].iloc[0]}",
                )
            with q_c2:
                mkt_sel = disp_df.loc[disp_df["代號"] == pick_row, "市場"].iloc[0]
                st.button(
                    "📈 一鍵看 K 線",
                    key="ledger_jump_k",
                    use_container_width=True,
                    on_click=jump_to_chart,
                    args=(pick_row, mkt_sel),
                )

    st.markdown("#### ✍️ 新增 / 更新 / 刪除庫存（每次異動自動存檔）")
    with st.form("add_edit_holding_form", clear_on_submit=True):
        fc1, fc2, fc3, fc4, fc5 = st.columns([1.2, 1.5, 1, 1.2, 1.2])
        with fc1:
            f_sym = st.text_input("代號 (如 2330 / NVDA / BTC)")
        with fc2:
            f_name = st.text_input("名稱 (選填，如 台積電)")
        with fc3:
            f_mkt = st.selectbox("市場", ["TW", "US", "CRYPTO"])
        with fc4:
            f_shares = st.number_input("持有股數/顆數", min_value=0.0, step=1.0, format="%.4f")
        with fc5:
            f_cost = st.number_input("成本均價", min_value=0.0, step=0.1, format="%.4f")

        submitted = st.form_submit_button("💾 儲存持股（自動覆蓋同代號並存檔）", use_container_width=True)
        if submitted and f_sym.strip():
            sym_clean = f_sym.strip().upper()
            curr_list = [r for r in st.session_state["portfolio"] if r["symbol"] != sym_clean]
            if f_shares > 0:
                curr_list.append({
                    "symbol": sym_clean,
                    "name": f_name.strip() or sym_clean,
                    "market": f_mkt,
                    "shares": f_shares,
                    "avg_cost": f_cost,
                    "currency": "TWD" if f_mkt == "TW" else "USD",
                })
            msg = _persist_portfolio(curr_list)
            st.success(f"已更新 {sym_clean}（{msg}）")
            st.rerun()

    if st.session_state["portfolio"]:
        del_c1, del_c2 = st.columns([3, 1])
        with del_c1:
            del_sym = st.selectbox(
                "選擇要刪除的庫存標的",
                options=[r["symbol"] for r in st.session_state["portfolio"]],
                key="del_holding_select",
            )
        with del_c2:
            if st.button("🗑️ 刪除並自動存檔", key="btn_del_holding", use_container_width=True):
                updated = [r for r in st.session_state["portfolio"] if r["symbol"] != del_sym]
                _persist_portfolio(updated)
                st.rerun()


# ==============================================================================
# 分頁 2：📈 看盤
# ==============================================================================
elif active_tab == "📈 看盤":
    top_c1, top_c2, top_c3, top_c4 = st.columns([1.4, 1, 1, 1])
    with top_c1:
        sym_input = st.text_input("標的代號（2330 / NVDA / BTC）", value=st.session_state["chart_symbol"])
    with top_c2:
        mkt_options = ["TW", "US", "CRYPTO"]
        default_mkt_idx = mkt_options.index(st.session_state["chart_market"]) if st.session_state["chart_market"] in mkt_options else 0
        mkt_input = st.selectbox("市場", mkt_options, index=default_mkt_idx)
    with top_c3:
        interval_input = st.selectbox("K線週期", ["1d", "1wk", "60m", "15m", "5m"], index=0)
    with top_c4:
        period_map = {"1d": "6mo", "1wk": "2y", "60m": "1mo", "15m": "5d", "5m": "5d"}
        period_input = st.selectbox("資料區間", ["5d", "1mo", "3mo", "6mo", "1y", "2y"], index=["5d", "1mo", "3mo", "6mo", "1y", "2y"].index(period_map[interval_input]))

    st.session_state["chart_symbol"] = sym_input.strip().upper()
    st.session_state["chart_market"] = mkt_input

    with st.expander("📐 價量參考線・趨勢線・技術分析線選擇器", expanded=False):
        sel_c1, sel_c2, sel_c3 = st.columns(3)
        with sel_c1:
            pv_lines = st.multiselect(
                "價量參考線",
                options=["VWAP (成交量加權均價)", "POC 籌碼最大量價位線", "最大單根爆量K棒參考線", "昨收 / 開盤參考線"],
                default=["VWAP (成交量加權均價)", "POC 籌碼最大量價位線"],
            )
        with sel_c2:
            trend_lines = st.multiselect(
                "趨勢線與通道",
                options=["線性回歸趨勢線 (±1.5σ)", "自動高低點壓力/支撐趨勢線", "費波那契回檔線 (0.236~0.786)", "布林通道 (20, 2σ)"],
                default=["線性回歸趨勢線 (±1.5σ)"],
            )
        with sel_c3:
            ma_sub_lines = st.multiselect(
                "均線與副圖指標（可同時多選副圖）",
                options=["MA5/10/20/60", "EMA12/26", "成交量 + 5均量", "MACD", "KD (9,3,3)", "RSI (14)"],
                default=["MA5/10/20/60", "成交量 + 5均量", "MACD"],
            )

    raw_df = fetch_ohlcv(sym_input, mkt_input, interval=interval_input, period=period_input)
    if raw_df.empty or len(raw_df) < 5:
        st.error(f"無法取得 `{sym_input}` ({mkt_input}) 的歷史 K 線資料，請確認代號是否正確。")
    else:
        df = compute_indicators(raw_df)
        pv_info = compute_price_volume_levels(df)
        tr_info = compute_trendlines_and_fib(df)

        sub_panels = [p for p in ("成交量 + 5均量", "MACD", "KD (9,3,3)", "RSI (14)") if p in ma_sub_lines]
        total_rows = 1 + len(sub_panels)
        row_heights = [0.55] + [round(0.45 / max(1, len(sub_panels)), 2)] * len(sub_panels)

        fig = make_subplots(
            rows=total_rows,
            cols=1,
            shared_xaxes=True,
            vertical_spacing=0.03,
            row_heights=row_heights,
        )

        fig.add_trace(
            go.Candlestick(
                x=df.index,
                open=df["Open"],
                high=df["High"],
                low=df["Low"],
                close=df["Close"],
                name=sym_input,
                increasing_line_color="#ef4444",
                increasing_fillcolor="#ef4444",
                decreasing_line_color="#22c55e",
                decreasing_fillcolor="#22c55e",
            ),
            row=1,
            col=1,
        )

        if "MA5/10/20/60" in ma_sub_lines:
            for ma_col, clr in [("MA5", "#facc15"), ("MA10", "#38bdf8"), ("MA20", "#a855f7"), ("MA60", "#fb923c")]:
                fig.add_trace(go.Scatter(x=df.index, y=df[ma_col], mode="lines", name=ma_col, line=dict(width=1.3, color=clr)), row=1, col=1)

        if "EMA12/26" in ma_sub_lines:
            fig.add_trace(go.Scatter(x=df.index, y=df["EMA12"], mode="lines", name="EMA12", line=dict(width=1.3, dash="dot", color="#2dd4bf")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=df["EMA26"], mode="lines", name="EMA26", line=dict(width=1.3, dash="dot", color="#f472b6")), row=1, col=1)

        if "VWAP (成交量加權均價)" in pv_lines:
            fig.add_trace(go.Scatter(x=df.index, y=df["VWAP"], mode="lines", name="VWAP", line=dict(width=2, color="#eab308")), row=1, col=1)

        if "POC 籌碼最大量價位線" in pv_lines:
            fig.add_hline(y=pv_info["poc"], line_dash="dash", line_color="#f97316", annotation_text=f"POC {pv_info['poc']}", row=1, col=1)

        if "最大單根爆量K棒參考線" in pv_lines:
            fig.add_hline(y=pv_info["max_vol_close"], line_dash="dashdot", line_color="#ec4899", annotation_text=f"爆量K {pv_info['max_vol_close']}", row=1, col=1)

        if "昨收 / 開盤參考線" in pv_lines:
            fig.add_hline(y=pv_info["prev_close"], line_dash="dot", line_color="#94a3b8", annotation_text=f"昨收 {pv_info['prev_close']}", row=1, col=1)
            fig.add_hline(y=pv_info["day_open"], line_dash="dot", line_color="#60a5fa", annotation_text=f"開盤 {pv_info['day_open']}", row=1, col=1)

        if "線性回歸趨勢線 (±1.5σ)" in trend_lines:
            fig.add_trace(go.Scatter(x=df.index, y=tr_info["reg_mid"], mode="lines", name="回歸中軸", line=dict(width=1.6, color="#38bdf8")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=tr_info["reg_upper"], mode="lines", name="+1.5σ", line=dict(width=1.1, dash="dash", color="#38bdf8")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=tr_info["reg_lower"], mode="lines", name="-1.5σ", line=dict(width=1.1, dash="dash", color="#38bdf8")), row=1, col=1)

        if "自動高低點壓力/支撐趨勢線" in trend_lines:
            fig.add_trace(go.Scatter(x=df.index, y=tr_info["res_line"], mode="lines", name="壓力線", line=dict(width=1.5, dash="dash", color="#f87171")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=tr_info["sup_line"], mode="lines", name="支撐線", line=dict(width=1.5, dash="dash", color="#4ade80")), row=1, col=1)

        if "費波那契回檔線 (0.236~0.786)" in trend_lines:
            for fib_name, fib_val in tr_info["fib"].items():
                fig.add_hline(y=fib_val, line_dash="dot", line_width=1, line_color="#c084fc", annotation_text=f"{fib_name}: {fib_val}", row=1, col=1)

        if "布林通道 (20, 2σ)" in trend_lines:
            fig.add_trace(go.Scatter(x=df.index, y=df["BB_UPPER"], mode="lines", name="BB上軌", line=dict(width=1.1, color="#94a3b8")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=df["BB_LOWER"], mode="lines", name="BB下軌", line=dict(width=1.1, color="#94a3b8")), row=1, col=1)

        for idx_p, panel_name in enumerate(sub_panels, start=2):
            if panel_name == "成交量 + 5均量":
                vol_colors = ["#ef4444" if c >= o else "#22c55e" for c, o in zip(df["Close"], df["Open"])]
                fig.add_trace(go.Bar(x=df.index, y=df["Volume"], name="成交量", marker_color=vol_colors), row=idx_p, col=1)
                fig.add_trace(go.Scatter(x=df.index, y=df["VOL_MA5"], mode="lines", name="5均量", line=dict(color="#facc15", width=1.4)), row=idx_p, col=1)
            elif panel_name == "MACD":
                hist_colors = ["#ef4444" if v >= 0 else "#22c55e" for v in df["MACD_HIST"]]
                fig.add_trace(go.Bar(x=df.index, y=df["MACD_HIST"], name="MACD柱", marker_color=hist_colors), row=idx_p, col=1)
                fig.add_trace(go.Scatter(x=df.index, y=df["MACD"], mode="lines", name="DIF", line=dict(color="#38bdf8", width=1.3)), row=idx_p, col=1)
                fig.add_trace(go.Scatter(x=df.index, y=df["MACD_SIGNAL"], mode="lines", name="MACD", line=dict(color="#f97316", width=1.3)), row=idx_p, col=1)
            elif panel_name == "KD (9,3,3)":
                fig.add_trace(go.Scatter(x=df.index, y=df["K"], mode="lines", name="K(9)", line=dict(color="#facc15", width=1.4)), row=idx_p, col=1)
                fig.add_trace(go.Scatter(x=df.index, y=df["D"], mode="lines", name="D(9)", line=dict(color="#38bdf8", width=1.4)), row=idx_p, col=1)
                fig.add_hline(y=80, line_dash="dot", line_color="#ef4444", row=idx_p, col=1)
                fig.add_hline(y=20, line_dash="dot", line_color="#22c55e", row=idx_p, col=1)
            elif panel_name == "RSI (14)":
                fig.add_trace(go.Scatter(x=df.index, y=df["RSI14"], mode="lines", name="RSI(14)", line=dict(color="#c084fc", width=1.5)), row=idx_p, col=1)
                fig.add_hline(y=70, line_dash="dot", line_color="#ef4444", row=idx_p, col=1)
                fig.add_hline(y=30, line_dash="dot", line_color="#22c55e", row=idx_p, col=1)

        fig.update_layout(
            height=480 + 120 * len(sub_panels),
            xaxis_rangeslider_visible=False,
            template="plotly_dark",
            margin=dict(t=30, b=15, l=10, r=10),
            legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
        )
        st.plotly_chart(fig, use_container_width=True)


# ==============================================================================
# 分頁 3：🚀 急拉監控
# ==============================================================================
elif active_tab == "🚀 急拉監控":
    sub_tw, sub_us = st.tabs(["🇹🇼 台股急拉監控", "🇺🇸 美股急拉監控"])

    with sub_tw:
        tw_all = cached_tw_market()
        tw_surge = compute_surge_ranking(tw_all, top_n=30)
        if tw_surge.empty:
            st.warning("目前無法取得台股即時盤中急拉資料。")
        else:
            sc1, sc2 = st.columns([2, 1])
            with sc1:
                if st.button("⚡ 掃描最新 15 分鐘 5分K 短線急拉斜率（台股前15強）", key="scan_tw_5m", use_container_width=True):
                    with st.spinner("正在掃描最新 3 根 5分K 斜率與量能..."):
                        slope_df = scan_15m_5m_slope(tw_surge["代號"].tolist(), market="TW")
                    if not slope_df.empty:
                        st.dataframe(slope_df, use_container_width=True, hide_index=True)
                    else:
                        st.info("目前非盤中或暫無 5分K 分時資料。")
            with sc2:
                pick_tw = st.selectbox("一鍵跳轉看 K 線", tw_surge["代號"].tolist(), key="surge_pick_tw", label_visibility="collapsed")
                st.button(
                    "📈 看台股 K 線",
                    key="surge_btn_tw",
                    use_container_width=True,
                    on_click=jump_to_chart,
                    args=(pick_tw, "TW"),
                )

            st.dataframe(tw_surge, use_container_width=True)

    with sub_us:
        us_all = cached_us_market()
        us_surge = compute_surge_ranking(us_all, top_n=30)
        if us_surge.empty:
            st.warning("目前無法取得美股即時急拉資料。")
        else:
            sc1, sc2 = st.columns([2, 1])
            with sc1:
                if st.button("⚡ 掃描最新 15 分鐘 5分K 短線急拉斜率（美股前15強）", key="scan_us_5m", use_container_width=True):
                    with st.spinner("正在掃描美股最新 3 根 5分K 斜率與量能..."):
                        slope_us_df = scan_15m_5m_slope(us_surge["代號"].tolist(), market="US")
                    if not slope_us_df.empty:
                        st.dataframe(slope_us_df, use_container_width=True, hide_index=True)
                    else:
                        st.info("暫無美股 5分K 分時資料。")
            with sc2:
                pick_us = st.selectbox("一鍵跳轉看 K 線", us_surge["代號"].tolist(), key="surge_pick_us", label_visibility="collapsed")
                st.button(
                    "📈 看美股 K 線",
                    key="surge_btn_us",
                    use_container_width=True,
                    on_click=jump_to_chart,
                    args=(pick_us, "US"),
                )

            st.dataframe(us_surge, use_container_width=True)


# ==============================================================================
# 分頁 4：🔥 成交量Top50
# ==============================================================================
elif active_tab == "🔥 成交量Top50":
    vol_tw_tab, vol_us_tab = st.tabs(["🇹🇼 台股成交量前50大（張）", "🇺🇸 美股成交量前50大（百萬股）"])

    with vol_tw_tab:
        tw_all = cached_tw_market()
        if tw_all.empty:
            st.warning("暫無台股成交量資料。")
        else:
            top50_tw = tw_all.sort_values("成交量(張)", ascending=False).head(50).reset_index(drop=True)
            top50_tw.index = top50_tw.index + 1

            top15_tw = top50_tw.head(15)
            bar_colors = ["#ef4444" if x >= 0 else "#22c55e" for x in top15_tw["漲跌幅(%)"]]
            fig_vtw = go.Figure(
                go.Bar(
                    x=top15_tw["代號"] + " " + top15_tw["名稱"],
                    y=top15_tw["成交量(張)"],
                    marker_color=bar_colors,
                    text=[f"{v:,.0f}" for v in top15_tw["成交量(張)"]],
                    textposition="outside",
                )
            )
            fig_vtw.update_layout(title="台股前 15 大成交量長條圖 (張)｜紅漲綠跌", height=320, margin=dict(t=40, b=15, l=10, r=10))
            st.plotly_chart(fig_vtw, use_container_width=True)

            vc1, vc2 = st.columns([3, 1])
            with vc1:
                sel_vtw = st.selectbox(
                    "從前 50 大選擇標的看 K 線",
                    options=top50_tw["代號"].tolist(),
                    format_func=lambda s: f"{s} - {top50_tw.loc[top50_tw['代號'] == s, '名稱'].iloc[0]}",
                    key="vol_pick_tw",
                    label_visibility="collapsed",
                )
            with vc2:
                st.button(
                    "📈 看 K 線",
                    key="vol_btn_tw",
                    use_container_width=True,
                    on_click=jump_to_chart,
                    args=(sel_vtw, "TW"),
                )

            st.dataframe(top50_tw, use_container_width=True)

    with vol_us_tab:
        us_all = cached_us_market()
        if us_all.empty:
            st.warning("暫無美股成交量資料。")
        else:
            top50_us = us_all.sort_values("成交量(百萬股)", ascending=False).head(50).reset_index(drop=True)
            top50_us.index = top50_us.index + 1

            top15_us = top50_us.head(15)
            bar_colors_us = ["#ef4444" if x >= 0 else "#22c55e" for x in top15_us["漲跌幅(%)"]]
            fig_vus = go.Figure(
                go.Bar(
                    x=top15_us["代號"],
                    y=top15_us["成交量(百萬股)"],
                    marker_color=bar_colors_us,
                    text=[f"{v:,.2f}M" for v in top15_us["成交量(百萬股)"]],
                    textposition="outside",
                )
            )
            fig_vus.update_layout(title="美股前 15 大成交量長條圖 (百萬股)", height=320, margin=dict(t=40, b=15, l=10, r=10))
            st.plotly_chart(fig_vus, use_container_width=True)

            uc1, uc2 = st.columns([3, 1])
            with uc1:
                sel_vus = st.selectbox("從美股前 50 大選擇標的看 K 線", options=top50_us["代號"].tolist(), key="vol_pick_us", label_visibility="collapsed")
            with uc2:
                st.button(
                    "📈 看 K 線",
                    key="vol_btn_us",
                    use_container_width=True,
                    on_click=jump_to_chart,
                    args=(sel_vus, "US"),
                )

            st.dataframe(top50_us, use_container_width=True)


# ==============================================================================
# 分頁 5：🪙 加密貨幣
# ==============================================================================
elif active_tab == "🪙 加密貨幣":
    cc1, cc2, cc3 = st.columns([2, 1, 1])
    with cc1:
        new_coin = st.text_input("新增追蹤幣種（如 NEAR、APT、PEPE，按 Enter 新增）", key="add_coin_input")
        if new_coin.strip():
            c_up = new_coin.strip().upper().replace("-USD", "").replace("USDT", "")
            if c_up and c_up not in st.session_state["custom_cryptos"]:
                st.session_state["custom_cryptos"].append(c_up)
                st.rerun()
    with cc2:
        auto_refresh = st.toggle("⚡ 3 秒即時跳動更新", value=False)
    with cc3:
        pick_coin = st.selectbox("選擇幣種看技術線圖", st.session_state["custom_cryptos"], key="crypto_pick", label_visibility="collapsed")
        st.button(
            "📈 切換技術看盤",
            key="crypto_jump_btn",
            use_container_width=True,
            on_click=jump_to_chart,
            args=(pick_coin, "CRYPTO"),
        )

    crypto_df = fetch_crypto_quotes(st.session_state["custom_cryptos"], usd_twd)
    if crypto_df.empty:
        st.warning("目前無法連線取得加密貨幣報價，請稍後重試。")
    else:
        st.dataframe(crypto_df, use_container_width=True, hide_index=True)

    if auto_refresh:
        time.sleep(3)
        st.rerun()
