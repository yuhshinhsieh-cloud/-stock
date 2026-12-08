"""
app.py
極簡券商級 AI 台美股＆加密貨幣看盤系統
特色：
1. 全站標籤、KPI資產卡片、公司業務標籤、表格列皆可點擊並即時跳轉對應頁面與資訊
2. 全新「美股產業類別選股」9 大賽道 ＋ AI 動能策略篩選
3. AI 多因子技術籌碼診斷 ＋ AI 投組健檢
4. 公司業務屬性名片 ＋ 點擊 #標籤 展開同業概念股
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import core_engine as ce

# ==============================================================================
# 0. 頁面設定與極簡高對比券商風格 CSS
# ==============================================================================

st.set_page_config(
    page_title="AI 台美股暨加密貨幣看盤系統",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 0.7rem !important;
        padding-bottom: 2.2rem !important;
        max-width: 1400px !important;
    }
    /* 全站主導覽與標籤按鈕美化 */
    div[data-testid="stButton"] > button {
        border-radius: 10px !important;
        font-weight: 600 !important;
        transition: all 0.16s ease-in-out !important;
        white-space: nowrap !important;
    }
    div[data-testid="stButton"] > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(37, 99, 235, 0.22);
    }
    /* 公司業務名片與 AI 診斷卡片 */
    .profile-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        border: 1px solid #334155;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 10px;
        color: #f8fafc;
    }
    .profile-title {
        font-size: 1.25rem;
        font-weight: 800;
        color: #ffffff;
        margin-bottom: 4px;
    }
    .profile-summary {
        font-size: 0.9rem;
        color: #cbd5e1;
        line-height: 1.55;
        margin-top: 6px;
    }
    .ai-box {
        background: linear-gradient(135deg, #111827 0%, #1f2937 100%);
        border: 1px solid #374151;
        border-left: 5px solid #3b82f6;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 12px;
        color: #f9fafb;
    }
    .quick-preview {
        background: #0f172a;
        border: 1px solid #2563eb;
        border-radius: 12px;
        padding: 12px 16px;
        margin: 8px 0 12px 0;
        color: #f8fafc;
    }
    .fund-chip {
        display: inline-block;
        background: rgba(59, 130, 246, 0.16);
        border: 1px solid rgba(96, 165, 250, 0.35);
        color: #bfdbfe;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-right: 6px;
        margin-top: 6px;
    }
    .section-hint {
        font-size: 0.82rem;
        color: #94a3b8;
        margin-bottom: 6px;
    }
    /* 隱藏多餘預設元素，提升極簡體驗 */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# 1. Session State 初始化與導覽回呼函數（確保所有點擊零衝突）
# ==============================================================================

DEFAULT_WATCHLIST = [
    ("2330", "TW", "台積電"),
    ("2317", "TW", "鴻海"),
    ("NVDA", "US", "輝達"),
    ("AAPL", "US", "蘋果"),
    ("TSLA", "US", "特斯拉"),
    ("BTC", "CRYPTO", "比特幣"),
]

NAV_TABS = [
    ("📊 帳務", "portfolio"),
    ("📈 AI看盤", "chart"),
    ("🇺🇸 美股選股", "us_screener"),
    ("🚀 急拉監控", "surge"),
    ("🔥 爆量Top50", "top50"),
    ("🪙 加密貨幣", "crypto"),
]

US_STRATEGIES = [
    "全部",
    "🔥 AI強勢多頭",
    "⚡ 帶量上攻",
    "💎 跌深反彈",
    "📈 站上月線",
]


def _init_state() -> None:
    if "active_tab" not in st.session_state:
        st.session_state.active_tab = "portfolio"
    if "ledger" not in st.session_state:
        st.session_state.ledger = ce.load_ledger()
    if "portfolio_filter" not in st.session_state:
        st.session_state.portfolio_filter = "ALL"
    if "chart_symbol" not in st.session_state:
        st.session_state.chart_symbol = "2330"
    if "chart_market" not in st.session_state:
        st.session_state.chart_market = "TW"
    if "chart_tf" not in st.session_state:
        st.session_state.chart_tf = "日K"
    if "active_tag_filter" not in st.session_state:
        st.session_state.active_tag_filter = ""
    if "us_selected_sector" not in st.session_state:
        st.session_state.us_selected_sector = ce.get_us_sector_list()[0]
    if "us_selected_strategy" not in st.session_state:
        st.session_state.us_selected_strategy = "全部"
    if "watchlist" not in st.session_state:
        st.session_state.watchlist = list(DEFAULT_WATCHLIST)
    if "crypto_list" not in st.session_state:
        st.session_state.crypto_list = list(ce.DEFAULT_CRYPTO_SYMBOLS)
    if "sync_notice" not in st.session_state:
        st.session_state.sync_notice = ""


_init_state()


def _nav_to_tab(tab_id: str, portfolio_filter: Optional[str] = None) -> None:
    st.session_state.active_tab = tab_id
    if portfolio_filter is not None:
        st.session_state.portfolio_filter = portfolio_filter


def _nav_to_chart(symbol: str, market: str = "AUTO") -> None:
    sym_c, mkt_c = ce.resolve_symbol_query(symbol) if market == "AUTO" else (symbol.strip().upper(), market.strip().upper())
    st.session_state.chart_symbol = sym_c
    st.session_state.chart_market = mkt_c
    st.session_state.active_tag_filter = ""
    st.session_state.active_tab = "chart"


def _nav_to_us_sector(sector_name: str) -> None:
    st.session_state.us_selected_sector = sector_name
    st.session_state.active_tab = "us_screener"


def _set_us_strategy(strategy: str) -> None:
    st.session_state.us_selected_strategy = strategy


def _set_chart_tf(tf: str) -> None:
    st.session_state.chart_tf = tf


def _toggle_tag_panel(tag: str) -> None:
    if st.session_state.active_tag_filter == tag:
        st.session_state.active_tag_filter = ""
    else:
        st.session_state.active_tag_filter = tag


def _toggle_watchlist(symbol: str, market: str, name: str) -> None:
    sym = symbol.strip().upper()
    mkt = market.strip().upper()
    exists = [x for x in st.session_state.watchlist if x[0] == sym and x[1] == mkt]
    if exists:
        st.session_state.watchlist = [x for x in st.session_state.watchlist if not (x[0] == sym and x[1] == mkt)]
    else:
        st.session_state.watchlist.insert(0, (sym, mkt, name or sym))


def _is_in_watchlist(symbol: str, market: str) -> bool:
    sym = symbol.strip().upper()
    mkt = market.strip().upper()
    return any(x[0] == sym and x[1] == mkt for x in st.session_state.watchlist)


def _handle_global_search() -> None:
    q = st.session_state.get("global_search_input", "").strip()
    if q:
        sym, mkt = ce.resolve_symbol_query(q)
        _nav_to_chart(sym, mkt)


def _persist_ledger() -> None:
    gh_token = st.secrets.get("GITHUB_TOKEN", "") if hasattr(st, "secrets") else ""
    gh_repo = st.secrets.get("GITHUB_REPO", "yuhshinhsieh-cloud/-stock") if hasattr(st, "secrets") else "yuhshinhsieh-cloud/-stock"
    _, msg = ce.save_ledger(st.session_state.ledger, github_token=gh_token or None, github_repo=gh_repo)
    st.session_state.sync_notice = msg


# ==============================================================================
# 2. 快取資料擷取函數
# ==============================================================================

@st.cache_data(ttl=300, show_spinner=False)
def cached_usd_twd() -> float:
    return ce.get_usd_twd_rate()


@st.cache_data(ttl=60, show_spinner=False)
def cached_valuation(ledger_json: str, usd_twd: float) -> pd.DataFrame:
    records = json.loads(ledger_json)
    if not records:
        return pd.DataFrame()
    return ce.fetch_quote_batch(records, usd_twd)


@st.cache_data(ttl=90, show_spinner=False)
def cached_us_sector(sector_name: str) -> pd.DataFrame:
    return ce.fetch_us_sector_screener(sector_name)


@st.cache_data(ttl=90, show_spinner=False)
def cached_tw_market() -> pd.DataFrame:
    return ce.fetch_tw_market_all()


@st.cache_data(ttl=90, show_spinner=False)
def cached_us_market() -> pd.DataFrame:
    return ce.fetch_us_market_all()


@st.cache_data(ttl=10, show_spinner=False)
def cached_crypto(symbols_tuple: tuple, usd_twd: float) -> pd.DataFrame:
    return ce.fetch_crypto_quotes(list(symbols_tuple), usd_twd)


@st.cache_data(ttl=60, show_spinner=False)
def cached_ohlcv(symbol: str, market: str, interval: str, period: str) -> pd.DataFrame:
    return ce.fetch_ohlcv(symbol, market=market, interval=interval, period=period)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_profile(symbol: str, name: str, market: str) -> Dict[str, Any]:
    return ce.get_company_profile_and_tags(symbol, name=name, market=market, fetch_live_fundamentals=True)


# ==============================================================================
# 3. 通用互動元件：可點選表格 + 單擊快速檢視卡片
# ==============================================================================

def _safe_selectable_dataframe(df: pd.DataFrame, key: str, height: int = 420) -> Optional[int]:
    """支援點擊任一列回傳該列 index；若舊版 Streamlit 不支援則自動降級而不報錯"""
    try:
        ev = st.dataframe(
            df,
            key=key,
            use_container_width=True,
            height=height,
            on_select="rerun",
            selection_mode="single-row",
        )
        rows = ev.selection.rows if ev and hasattr(ev, "selection") else []
        return int(rows[0]) if rows else None
    except TypeError:
        st.dataframe(df, use_container_width=True, height=height)
        return None


def _render_quick_inspect_bar(symbol: str, name: str, market: str, extra_badge: str = "", key_prefix: str = "qi") -> None:
    """點擊表格任一列時顯示：公司業務簡介 ＋ 可點擊業務標籤 ＋ 一鍵跳轉 AI 看盤"""
    prof = ce.get_company_profile_and_tags(symbol, name=name, market=market, fetch_live_fundamentals=False)
    st.markdown(
        f"""
        <div class="quick-preview">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                <span style="font-size:1.05rem; font-weight:800; color:#ffffff;">
                    ⚡ {prof['name']} ({prof['symbol']}) · {prof['sector']}
                </span>
                <span style="font-size:0.86rem; color:#93c5fd; font-weight:700;">{extra_badge}</span>
            </div>
            <div style="font-size:0.86rem; color:#cbd5e1; margin-top:4px;">{prof['summary']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    btn_cols = st.columns([1.4, 1.3] + [1.1] * min(3, len(prof["tags"])))
    with btn_cols[0]:
        st.button(
            "📈 進入 AI 看盤",
            key=f"{key_prefix}_go_{symbol}_{market}",
            type="primary",
            use_container_width=True,
            on_click=_nav_to_chart,
            args=(symbol, market),
        )
    with btn_cols[1]:
        in_wl = _is_in_watchlist(symbol, market)
        st.button(
            "⭐ 已在自選" if in_wl else "☆ 加入自選",
            key=f"{key_prefix}_wl_{symbol}_{market}",
            use_container_width=True,
            on_click=_toggle_watchlist,
            args=(symbol, market, prof["name"]),
        )
    for i, tg in enumerate(prof["tags"][:3]):
        with btn_cols[2 + i]:
            st.button(
                f"#{tg}",
                key=f"{key_prefix}_tg_{symbol}_{i}",
                use_container_width=True,
                on_click=lambda s=symbol, m=market, t=tg: (_nav_to_chart(s, m), _toggle_tag_panel(t)),
            )


# ==============================================================================
# 4. 頂部全域標題列 ＋ 快搜列 ＋ 可點擊 4 大資產 KPI 卡片 ＋ 單排主導覽列
# ==============================================================================

usd_twd = cached_usd_twd()
ledger_json = json.dumps(st.session_state.ledger, ensure_ascii=False, sort_keys=True)
val_df = cached_valuation(ledger_json, usd_twd) if st.session_state.ledger else pd.DataFrame()

# 頂部標題與全域搜尋列
hdr_l, hdr_mid, hdr_r = st.columns([2.4, 2.8, 0.9])
with hdr_l:
    st.markdown(
        f"""
        <div style="padding-top:2px;">
            <span style="font-size:1.38rem; font-weight:800;">📈 AI 智能看盤與美股選股</span>
            <span style="font-size:0.82rem; color:#94a3b8; margin-left:8px;">USD/TWD {usd_twd:.2f}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
with hdr_mid:
    s_col1, s_col2 = st.columns([3.5, 1.2])
    with s_col1:
        st.text_input(
            "快搜標的",
            key="global_search_input",
            placeholder="🔍 輸入中文股名或代號（如 台積電 / 輝達 / NVDA / BTC）",
            label_visibility="collapsed",
        )
    with s_col2:
        st.button("🚀 看盤", use_container_width=True, type="primary", on_click=_handle_global_search)
with hdr_r:
    if st.button("🔄 更新", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

# 計算頂部 4 大 KPI 資產數字（每張 KPI 卡片皆為可點擊跳轉按鈕！）
total_twd = float(val_df["台幣市值(TWD)"].sum()) if not val_df.empty else 0.0
total_pnl_twd = float(val_df["台幣損益(TWD)"].sum()) if not val_df.empty else 0.0
total_cost_twd = max(total_twd - total_pnl_twd, 0.0)
total_roi = (total_pnl_twd / total_cost_twd * 100.0) if total_cost_twd > 0 else 0.0
tw_val_twd = float(val_df[val_df["市場"] == "TW"]["台幣市值(TWD)"].sum()) if not val_df.empty else 0.0
usd_val_orig = float(val_df[val_df["幣別"] == "USD"]["原幣市值"].sum()) if not val_df.empty else 0.0

k1, k2, k3, k4 = st.columns(4)
with k1:
    st.button(
        f"💰 總資產  NT$ {total_twd:,.0f}",
        key="kpi_total_btn",
        use_container_width=True,
        help="點擊查看完整資產庫存明細",
        on_click=_nav_to_tab,
        args=("portfolio", "ALL"),
    )
with k2:
    pnl_icon = "🔴" if total_pnl_twd >= 0 else "🟢"
    st.button(
        f"{pnl_icon} 損益 {total_pnl_twd:+,.0f} ({total_roi:+.1f}%)",
        key="kpi_pnl_btn",
        use_container_width=True,
        help="點擊依報酬率排序檢視獲利與套牢標的",
        on_click=_nav_to_tab,
        args=("portfolio", "PNL"),
    )
with k3:
    st.button(
        f"🇹🇼 台股  NT$ {tw_val_twd:,.0f}",
        key="kpi_tw_btn",
        use_container_width=True,
        help="點擊只看台股與台股 ETF 庫存",
        on_click=_nav_to_tab,
        args=("portfolio", "TW"),
    )
with k4:
    st.button(
        f"🇺🇸 海外/加密  $ {usd_val_orig:,.1f}",
        key="kpi_us_btn",
        use_container_width=True,
        help="點擊只看美股與加密貨幣庫存",
        on_click=_nav_to_tab,
        args=("portfolio", "OVERSEAS"),
    )

# 單排 6 大主導覽標籤（全皆可點擊切換）
nav_cols = st.columns(len(NAV_TABS))
for col, (label, tab_id) in zip(nav_cols, NAV_TABS):
    with col:
        st.button(
            label,
            key=f"nav_{tab_id}",
            type="primary" if st.session_state.active_tab == tab_id else "secondary",
            use_container_width=True,
            on_click=_nav_to_tab,
            args=(tab_id,),
        )

st.markdown("<div style='height:4px;'></div>", unsafe_allow_html=True)

# ==============================================================================
# 頁面 1：📊 我的帳務 ＋ AI 投組健檢
# ==============================================================================

if st.session_state.active_tab == "portfolio":
    if st.session_state.sync_notice:
        st.toast(st.session_state.sync_notice, icon="✅")
        st.session_state.sync_notice = ""

    # 帳務篩選子標籤（皆可點擊切換）
    pf_opts = [
        ("💰 全部庫存", "ALL"),
        ("📊 損益排行", "PNL"),
        ("🇹🇼 台股/ETF", "TW"),
        ("🇺🇸 海外/加密", "OVERSEAS"),
    ]
    f_cols = st.columns(len(pf_opts) + 1)
    for col, (lbl, fid) in zip(f_cols[:len(pf_opts)], pf_opts):
        with col:
            st.button(
                lbl,
                key=f"pf_flt_{fid}",
                type="primary" if st.session_state.portfolio_filter == fid else "secondary",
                use_container_width=True,
                on_click=_nav_to_tab,
                args=("portfolio", fid),
            )
    with f_cols[-1]:
        st.button(
            "🇺🇸 去美股選股 →",
            key="pf_go_us_screener",
            use_container_width=True,
            on_click=_nav_to_tab,
            args=("us_screener",),
        )

    if val_df.empty:
        st.info("目前尚無庫存紀錄！請展開下方「➕ 匯入／新增持股」建立您的投資組合，或直接點擊上方「🇺🇸 美股選股」與「📈 AI看盤」探索市場。")
    else:
        # AI 投資組合健檢摘要卡片
        health = ce.ai_analyze_portfolio(val_df, usd_twd)
        if health:
            with st.expander(f"🩺 AI 投資組合健檢｜健康評分 {health['health_score']} / 100（點此展開產業曝險與建議）", expanded=True):
                hc1, hc2 = st.columns([1.65, 1.35])
                with hc1:
                    for item in health["insights"]:
                        st.markdown(f"- {item}")
                    # 可點擊的產業屬性標籤
                    st.caption("🏷️ 點擊您持有的產業標籤，快速檢視同產業標的：")
                    sec_list = health["sector_df"]["產業屬性"].tolist()[:5]
                    scols = st.columns(max(1, len(sec_list)))
                    for i, sec_name in enumerate(sec_list):
                        with scols[i]:
                            is_us_sec = sec_name in ce.US_SECTOR_STOCKS
                            if is_us_sec:
                                st.button(
                                    f"#{sec_name}",
                                    key=f"pf_sec_us_{i}",
                                    use_container_width=True,
                                    on_click=_nav_to_us_sector,
                                    args=(sec_name,),
                                )
                            else:
                                first_sym = str(val_df[val_df["產業屬性"] == sec_name]["代號"].iloc[0])
                                first_mkt = str(val_df[val_df["產業屬性"] == sec_name]["市場"].iloc[0])
                                st.button(
                                    f"#{sec_name}",
                                    key=f"pf_sec_tw_{i}",
                                    use_container_width=True,
                                    on_click=_nav_to_chart,
                                    args=(first_sym, first_mkt),
                                )
                with hc2:
                    fig_pie = go.Figure(
                        data=[go.Pie(
                            labels=health["sector_df"]["產業屬性"],
                            values=health["sector_df"]["台幣市值(TWD)"],
                            hole=0.52,
                            textinfo="label+percent",
                        )]
                    )
                    fig_pie.update_layout(
                        height=210,
                        margin=dict(l=8, r=8, t=8, b=8),
                        showlegend=False,
                        paper_bgcolor="rgba(0,0,0,0)",
                    )
                    st.plotly_chart(fig_pie, use_container_width=True)

        # 篩選顯示的庫存清單
        disp_df = val_df.copy()
        pf_mode = st.session_state.portfolio_filter
        if pf_mode == "TW":
            disp_df = disp_df[disp_df["市場"] == "TW"]
        elif pf_mode == "OVERSEAS":
            disp_df = disp_df[disp_df["市場"].isin(["US", "CRYPTO"])]
        elif pf_mode == "PNL":
            disp_df = disp_df.sort_values("報酬率(%)", ascending=False)
        else:
            disp_df = disp_df.sort_values("台幣市值(TWD)", ascending=False)

        disp_df = disp_df.reset_index(drop=True)
        show_cols = [
            "代號", "名稱", "市場", "產業屬性", "業務標籤",
            "股數", "成本均價", "現價", "日漲跌(%)", "台幣市值(TWD)", "台幣損益(TWD)", "報酬率(%)"
        ]
        st.caption("💡 點擊表格任一列，即可立即檢視業務屬性並一鍵跳轉「📈 AI看盤」")
        sel_idx = _safe_selectable_dataframe(disp_df[show_cols], key="pf_table_sel", height=360)
        if sel_idx is not None and sel_idx < len(disp_df):
            row = disp_df.iloc[sel_idx]
            _render_quick_inspect_bar(
                symbol=str(row["代號"]),
                name=str(row["名稱"]),
                market=str(row["市場"]),
                extra_badge=f"報酬率 {row['報酬率(%)']:+.2f}% ｜ 現價 {row['現價']}",
                key_prefix="pf_qi",
            )

    # 簡潔折疊式「匯入／新增／管理庫存」面板
    with st.expander("➕ 匯入元大 CSV / 新增持股 / 管理帳本", expanded=val_df.empty):
        m1, m2 = st.columns([1.2, 1.0])
        with m1:
            st.markdown("**手動新增或更新持股**")
            with st.form("add_holding_form", clear_on_submit=True):
                c_a, c_b, c_c = st.columns([1.2, 1.3, 0.9])
                in_sym = c_a.text_input("代號（如 2330 / NVDA / BTC）")
                in_name = c_b.text_input("名稱（選填，系統自動帶入）")
                in_mkt = c_c.selectbox("市場", ["AUTO", "TW", "US", "CRYPTO"])
                c_d, c_e = st.columns(2)
                in_shares = c_d.number_input("持有股數/數量", min_value=0.0, value=1000.0, step=100.0, format="%.4f")
                in_cost = c_e.number_input("成本均價（原幣）", min_value=0.0, value=100.0, step=1.0, format="%.4f")
                if st.form_submit_button("💾 儲存持股", type="primary", use_container_width=True):
                    if in_sym.strip() and in_shares > 0:
                        sym_r, mkt_r = ce.resolve_symbol_query(in_sym) if in_mkt == "AUTO" else (in_sym.strip().upper(), in_mkt)
                        new_rec = {
                            "symbol": sym_r,
                            "name": in_name.strip(),
                            "market": mkt_r,
                            "shares": in_shares,
                            "avg_cost": in_cost,
                            "currency": "TWD" if mkt_r == "TW" else "USD",
                        }
                        # 若已存在則覆蓋更新
                        st.session_state.ledger = [r for r in st.session_state.ledger if r["symbol"] != sym_r]
                        st.session_state.ledger.append(new_rec)
                        _persist_ledger()
                        st.cache_data.clear()
                        st.rerun()
        with m2:
            st.markdown("**批次匯入元大 CSV 或 JSON 備份**")
            up_file = st.file_uploader("選擇檔案 (.csv / .json)", type=["csv", "json"], label_visibility="collapsed")
            if up_file is not None:
                parsed = ce.parse_uploaded_portfolio_file(up_file.read(), up_file.name)
                if parsed:
                    st.success(f"成功解析 {len(parsed)} 筆庫存！")
                    b_ov, b_mg = st.columns(2)
                    if b_ov.button("覆蓋匯入", type="primary", use_container_width=True):
                        st.session_state.ledger = parsed
                        _persist_ledger()
                        st.cache_data.clear()
                        st.rerun()
                    if b_mg.button("合併匯入", use_container_width=True):
                        existing = {r["symbol"]: r for r in st.session_state.ledger}
                        for p in parsed:
                            existing[p["symbol"]] = p
                        st.session_state.ledger = list(existing.values())
                        _persist_ledger()
                        st.cache_data.clear()
                        st.rerun()
                else:
                    st.warning("無法解析檔案，請確認欄位含股票代號與股數。")

            if st.session_state.ledger:
                del_opts = [f"{r['symbol']} {r.get('name', '')}" for r in st.session_state.ledger]
                dc1, dc2 = st.columns([2.2, 1.0])
                del_pick = dc1.selectbox("刪除持股", del_opts, label_visibility="collapsed")
                if dc2.button("🗑️ 刪除", use_container_width=True):
                    del_sym = del_pick.split(" ")[0]
                    st.session_state.ledger = [r for r in st.session_state.ledger if r["symbol"] != del_sym]
                    _persist_ledger()
                    st.cache_data.clear()
                    st.rerun()


# ==============================================================================
# 頁面 2：📈 AI 看盤（公司業務名片 ＋ 可點標籤展開同業 ＋ AI 評分 ＋ 極簡專業 K 線）
# ==============================================================================

elif st.session_state.active_tab == "chart":
    cur_sym = st.session_state.chart_symbol
    cur_mkt = st.session_state.chart_market

    # 頂部快速切換列：自選股 ＋ 庫存股（每個按鈕皆可點擊切換標的）
    quick_items: List[tuple] = []
    seen_q = set()
    for s, m, n in st.session_state.watchlist:
        if (s, m) not in seen_q:
            quick_items.append((s, m, f"⭐ {n}"))
            seen_q.add((s, m))
    for r in st.session_state.ledger[:6]:
        key_pair = (r["symbol"], r["market"])
        if key_pair not in seen_q:
            quick_items.append((r["symbol"], r["market"], f"💼 {r.get('name', r['symbol'])}"))
            seen_q.add(key_pair)

    if quick_items:
        q_show = quick_items[:8]
        qcols = st.columns(len(q_show))
        for col, (s, m, lbl) in zip(qcols, q_show):
            with col:
                st.button(
                    lbl,
                    key=f"qsw_{s}_{m}",
                    type="primary" if (s == cur_sym and m == cur_mkt) else "secondary",
                    use_container_width=True,
                    on_click=_nav_to_chart,
                    args=(s, m),
                )

    # 擷取公司業務名片與歷史 K 線
    tf_map = {
        "日K": ("1d", "6mo"),
        "週K": ("1wk", "2y"),
        "60分": ("60m", "1mo"),
        "15分": ("15m", "5d"),
        "5分": ("5m", "5d"),
    }
    iv, per = tf_map.get(st.session_state.chart_tf, ("1d", "6mo"))

    with st.spinner(f"載入 {cur_sym} 即時資料與 AI 多因子分析..."):
        prof = cached_profile(cur_sym, "", cur_mkt)
        df_raw = cached_ohlcv(cur_sym, cur_mkt, interval=iv, period=per)

    # 公司業務屬性名片（附可點擊 #標籤 與 自選切換）
    fund_html = "".join(
        f'<span class="fund-chip">{k}: {v}</span>'
        for k, v in prof.get("fundamentals", {}).items()
        if k != "52週位階(%)"
    )
    st.markdown(
        f"""
        <div class="profile-card">
            <div class="profile-title">🏢 {prof['name']} ({prof['symbol']}) · {prof['market']}｜{prof['sector']}</div>
            <div class="profile-summary">{prof['summary']}</div>
            <div>{fund_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 業務標籤互動列（每個 #標籤 都可點並展開同業清單！）
    tag_list = prof.get("tags", [])[:4]
    tcols = st.columns([1.2] + [1.2] * len(tag_list) + ([1.3] if cur_mkt == "US" and prof["sector"] in ce.US_SECTOR_STOCKS else []))
    with tcols[0]:
        in_wl = _is_in_watchlist(cur_sym, cur_mkt)
        st.button(
            "⭐ 移除自選" if in_wl else "☆ 加入自選",
            key="chart_wl_toggle",
            use_container_width=True,
            on_click=_toggle_watchlist,
            args=(cur_sym, cur_mkt, prof["name"]),
        )
    for i, tg in enumerate(tag_list):
        with tcols[1 + i]:
            st.button(
                f"#{tg}",
                key=f"chart_tag_{i}",
                type="primary" if st.session_state.active_tag_filter == tg else "secondary",
                use_container_width=True,
                help="點擊展開同業務屬性／概念股清單",
                on_click=_toggle_tag_panel,
                args=(tg,),
            )
    if cur_mkt == "US" and prof["sector"] in ce.US_SECTOR_STOCKS:
        with tcols[-1]:
            st.button(
                "🇺🇸 看同產業選股",
                key="chart_go_us_sec",
                use_container_width=True,
                on_click=_nav_to_us_sector,
                args=(prof["sector"],),
            )

    # 若點擊任一業務標籤，立即展開同業概念股按鈕列（點擊任一同業立即跳轉看盤！）
    if st.session_state.active_tag_filter:
        active_tg = st.session_state.active_tag_filter
        peers = ce.get_peer_stocks_by_tag(active_tg)
        with st.container(border=True):
            pc_h1, pc_h2 = st.columns([4.5, 1.0])
            pc_h1.markdown(f"**🏷️ 與 `#{active_tg}` 同業務屬性／概念代表股（點擊立即切換看盤）：**")
            pc_h2.button("✖ 關閉", key="close_peer_panel", use_container_width=True, on_click=_toggle_tag_panel, args=(active_tg,))
            if peers:
                peer_show = peers[:10]
                pcols = st.columns(min(5, len(peer_show)))
                for idx, p in enumerate(peer_show):
                    with pcols[idx % len(pcols)]:
                        st.button(
                            f"{p['name']} ({p['symbol']})",
                            key=f"peer_btn_{p['symbol']}_{idx}",
                            use_container_width=True,
                            on_click=_nav_to_chart,
                            args=(p["symbol"], p["market"]),
                        )
            else:
                st.caption("目前知識庫中暫無其他相同標籤標的。")

    if df_raw.empty or len(df_raw) < 5:
        st.error(f"無法取得 {cur_sym} ({cur_mkt}) 的行情資料，請確認代號是否正確或切換其他週期。")
    else:
        df_ind = ce.compute_indicators(df_raw)
        pv_info = ce.compute_price_volume_levels(df_ind)
        tr_info = ce.compute_trendlines_and_fib(df_ind)
        ai_res = ce.ai_analyze_stock(df_ind, cur_sym, cur_mkt, pv_info, tr_info, prof)

        last_p = float(df_ind["Close"].iloc[-1])
        prev_p = float(df_ind["Close"].iloc[-2]) if len(df_ind) >= 2 else last_p
        chg = last_p - prev_p
        chg_pct = (chg / prev_p * 100.0) if prev_p > 0 else 0.0

        # AI 多因子診斷儀表板
        st.markdown(
            f"""
            <div class="ai-box" style="border-left-color:{ai_res['signal_color']};">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                    <div>
                        <span style="font-size:1.35rem; font-weight:800;">{last_p:,.2f}</span>
                        <span style="font-size:1.0rem; font-weight:700; margin-left:8px; color:{'#f87171' if chg >= 0 else '#4ade80'};">
                            {chg:+,.2f} ({chg_pct:+.2f}%)
                        </span>
                    </div>
                    <div>
                        <span style="background:{ai_res['signal_color']}; color:#fff; padding:4px 12px; border-radius:999px; font-weight:800; font-size:0.9rem;">
                            AI 評分 {ai_res['total_score']}/100 · {ai_res['signal_label']}
                        </span>
                    </div>
                </div>
                <div style="margin-top:8px; font-size:0.92rem; color:#e2e8f0;">
                    🤖 <b>AI 操盤建議：</b>{ai_res['action_advice']}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        m1, m2, m3, m4, m5, m6 = st.columns(6)
        m1.metric("趨勢動能", f"{ai_res['trend_score']} 分")
        m2.metric("擺盪指標", f"{ai_res['osc_score']} 分", f"RSI {ai_res['rsi']}")
        m3.metric("量價籌碼", f"{ai_res['vol_score']} 分", f"量比 {ai_res['vol_ratio']}x")
        m4.metric("關鍵支撐", f"{ai_res['support_price']:,.2f}")
        m5.metric("短線壓力", f"{ai_res['resistance_price']:,.2f}")
        m6.metric("預估風報比", f"1 : {ai_res['rr_ratio']}")

        with st.expander("📋 查看 AI 逐項關鍵診斷（技術面＋量價結構）", expanded=True):
            for b in ai_res["bullets"]:
                st.markdown(f"- {b}")

        # 週期一鍵切換列 ＋ 折疊式進階畫線控制
        tf_cols = st.columns(len(tf_map) + 1)
        for col, tf_lbl in zip(tf_cols[:-1], tf_map.keys()):
            with col:
                st.button(
                    tf_lbl,
                    key=f"tf_btn_{tf_lbl}",
                    type="primary" if st.session_state.chart_tf == tf_lbl else "secondary",
                    use_container_width=True,
                    on_click=_set_chart_tf,
                    args=(tf_lbl,),
                )
        with tf_cols[-1]:
            st.caption(f"POC: {pv_info['poc']:,.2f}")

        with st.expander("⚙️ 進階畫線與副圖設定（預設精簡清爽模式）", expanded=False):
            o1, o2, o3, o4 = st.columns(4)
            show_ma = o1.checkbox("均線 MA5/20/60", value=True)
            show_poc = o2.checkbox("籌碼密集線 POC", value=True)
            show_bb = o3.checkbox("布林通道 (BB)", value=False)
            show_vwap = o4.checkbox("成交量加權 VWAP", value=False)
            o5, o6, o7 = st.columns(3)
            show_trend = o5.checkbox("趨勢壓力/支撐線", value=False)
            show_fib = o6.checkbox("費波那契回撤", value=False)
            sub_ind = o7.selectbox("副圖指標", ["MACD", "KD", "RSI"], index=0)

        # 繪製極簡專業 Plotly 互動 K 線圖
        fig = make_subplots(
            rows=3, cols=1,
            shared_xaxes=True,
            vertical_spacing=0.03,
            row_heights=[0.60, 0.18, 0.22],
        )

        # 台股慣例：紅漲綠跌
        fig.add_trace(
            go.Candlestick(
                x=df_ind.index,
                open=df_ind["Open"],
                high=df_ind["High"],
                low=df_ind["Low"],
                close=df_ind["Close"],
                name="K線",
                increasing_line_color="#ef4444",
                increasing_fillcolor="#ef4444",
                decreasing_line_color="#22c55e",
                decreasing_fillcolor="#22c55e",
            ),
            row=1, col=1,
        )

        if show_ma:
            for w, clr in ((5, "#facc15"), (20, "#38bdf8"), (60, "#c084fc")):
                fig.add_trace(
                    go.Scatter(x=df_ind.index, y=df_ind[f"MA{w}"], name=f"MA{w}", line=dict(width=1.4, color=clr)),
                    row=1, col=1,
                )
        if show_poc:
            fig.add_hline(
                y=pv_info["poc"],
                line_dash="dot",
                line_color="#f59e0b",
                annotation_text=f"POC {pv_info['poc']:,.2f}",
                annotation_position="top right",
                row=1, col=1,
            )
        if show_vwap:
            fig.add_trace(
                go.Scatter(x=df_ind.index, y=df_ind["VWAP"], name="VWAP", line=dict(width=1.4, dash="dash", color="#fb7185")),
                row=1, col=1,
            )
        if show_bb:
            fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["BB_UPPER"], name="BB上軌", line=dict(width=1, color="#94a3b8")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["BB_LOWER"], name="BB下軌", line=dict(width=1, color="#94a3b8"), fill="tonexty", fillcolor="rgba(148,163,184,0.08)"), row=1, col=1)
        if show_trend:
            fig.add_trace(go.Scatter(x=df_ind.index, y=tr_info["res_line"], name="壓力趨勢線", line=dict(width=1.2, dash="dash", color="#f87171")), row=1, col=1)
            fig.add_trace(go.Scatter(x=df_ind.index, y=tr_info["sup_line"], name="支撐趨勢線", line=dict(width=1.2, dash="dash", color="#4ade80")), row=1, col=1)
        if show_fib:
            for flbl, fval in tr_info["fib"].items():
                if any(k in flbl for k in ("0.382", "0.500", "0.618")):
                    fig.add_hline(y=fval, line_dash="dashdot", line_color="#a78bfa", annotation_text=f"{flbl}: {fval:,.2f}", row=1, col=1)

        # 成交量
        vol_colors = ["#ef4444" if c >= o else "#22c55e" for c, o in zip(df_ind["Close"], df_ind["Open"])]
        fig.add_trace(go.Bar(x=df_ind.index, y=df_ind["Volume"], name="成交量", marker_color=vol_colors, opacity=0.75), row=2, col=1)

        # 副圖指標
        if sub_ind == "MACD":
            hist_colors = ["#ef4444" if v >= 0 else "#22c55e" for v in df_ind["MACD_HIST"]]
            fig.add_trace(go.Bar(x=df_ind.index, y=df_ind["MACD_HIST"], name="MACD柱", marker_color=hist_colors), row=3, col=1)
            fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["MACD"], name="DIF", line=dict(width=1.3, color="#38bdf8")), row=3, col=1)
            fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["MACD_SIGNAL"], name="MACD", line=dict(width=1.3, color="#facc15")), row=3, col=1)
        elif sub_ind == "KD":
            fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["K"], name="K(9)", line=dict(width=1.4, color="#38bdf8")), row=3, col=1)
            fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["D"], name="D(9)", line=dict(width=1.4, color="#facc15")), row=3, col=1)
            fig.add_hline(y=80, line_dash="dot", line_color="#ef4444", row=3, col=1)
            fig.add_hline(y=20, line_dash="dot", line_color="#22c55e", row=3, col=1)
        else:
            fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["RSI14"], name="RSI(14)", line=dict(width=1.5, color="#c084fc")), row=3, col=1)
            fig.add_hline(y=70, line_dash="dot", line_color="#ef4444", row=3, col=1)
            fig.add_hline(y=30, line_dash="dot", line_color="#22c55e", row=3, col=1)

        fig.update_layout(
            height=620,
            margin=dict(l=10, r=10, t=12, b=10),
            xaxis_rangeslider_visible=False,
            legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
            template="plotly_dark",
            hovermode="x unified",
        )
        if iv == "1d":
            fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        st.plotly_chart(fig, use_container_width=True)


# ==============================================================================
# 頁面 3：🇺🇸 美股產業類別選股（9 大美股賽道 ＋ AI 選股策略篩選）
# ==============================================================================

elif st.session_state.active_tab == "us_screener":
    st.markdown("### 🇺🇸 美股產業類別選股中心")
    st.markdown('<div class="section-hint">點選下方任一美股產業賽道與 AI 策略標籤，即時篩選強勢美股；點擊表格任一檔即可展開業務介紹並一鍵進入 AI 看盤。</div>', unsafe_allow_html=True)

    # 9 大產業類別 ＋ 全部美股賽道（兩排可點擊按鈕）
    all_sectors = ce.get_us_sector_list() + ["🌐 全部美股賽道"]
    row1 = all_sectors[:5]
    row2 = all_sectors[5:]

    r1_cols = st.columns(len(row1))
    for col, sec in zip(r1_cols, row1):
        with col:
            st.button(
                sec,
                key=f"us_sec_{sec}",
                type="primary" if st.session_state.us_selected_sector == sec else "secondary",
                use_container_width=True,
                on_click=_nav_to_us_sector,
                args=(sec,),
            )

    r2_cols = st.columns(len(row2))
    for col, sec in zip(r2_cols, row2):
        with col:
            st.button(
                sec,
                key=f"us_sec_{sec}",
                type="primary" if st.session_state.us_selected_sector == sec else "secondary",
                use_container_width=True,
                on_click=_nav_to_us_sector,
                args=(sec,),
            )

    # AI 策略篩選標籤列（皆可點擊）
    st.markdown("<div style='height:4px;'></div>", unsafe_allow_html=True)
    st_cols = st.columns(len(US_STRATEGIES))
    for col, strat in zip(st_cols, US_STRATEGIES):
        with col:
            st.button(
                strat,
                key=f"us_strat_{strat}",
                type="primary" if st.session_state.us_selected_strategy == strat else "secondary",
                use_container_width=True,
                on_click=_set_us_strategy,
                args=(strat,),
            )

    cur_sec = st.session_state.us_selected_sector
    cur_strat = st.session_state.us_selected_strategy

    with st.spinner(f"正在掃描「{cur_sec}」美股即時報價與 AI 動能評分..."):
        us_df = cached_us_sector(cur_sec)

    if us_df.empty:
        st.warning("暫時無法取得該產業即時資料，請稍後按右上角「🔄 更新」重試。")
    else:
        # 產業 AI 概況統計列
        avg_chg = float(us_df["漲跌幅(%)"].mean())
        avg_5d = float(us_df["5日動能(%)"].mean())
        bull_cnt = int((us_df["AI強弱評分"] >= 62).sum())
        leader = us_df.iloc[0]

        sm1, sm2, sm3, sm4 = st.columns([1.0, 1.0, 1.0, 1.5])
        sm1.metric("產業平均日漲跌", f"{avg_chg:+.2f}%")
        sm2.metric("產業5日平均動能", f"{avg_5d:+.2f}%")
        sm3.metric("AI偏多檔數", f"{bull_cnt} / {len(us_df)} 檔")
        with sm4:
            st.button(
                f"🏆 產業領漲王：{leader['代號']} ({leader['AI強弱評分']}分) → 看盤",
                key="us_sec_leader_btn",
                type="primary",
                use_container_width=True,
                on_click=_nav_to_chart,
                args=(str(leader["代號"]), "US"),
            )

        # 套用 AI 策略篩選
        filt_df = us_df.copy()
        if cur_strat == "🔥 AI強勢多頭":
            filt_df = filt_df[filt_df["AI強弱評分"] >= 65]
        elif cur_strat == "⚡ 帶量上攻":
            filt_df = filt_df[(filt_df["量比"] >= 1.25) & (filt_df["漲跌幅(%)"] > 0)]
        elif cur_strat == "💎 跌深反彈":
            filt_df = filt_df[filt_df["5日動能(%)"] < 0]
        elif cur_strat == "📈 站上月線":
            filt_df = filt_df[filt_df["月線乖離(%)"] > 0]

        filt_df = filt_df.reset_index(drop=True)

        # 產業漲跌幅視覺長條圖（上限顯示前 15 檔）
        if not filt_df.empty:
            chart_sub = filt_df.head(15).sort_values("漲跌幅(%)", ascending=True)
            bar_clrs = ["#ef4444" if v >= 0 else "#22c55e" for v in chart_sub["漲跌幅(%)"]]
            fig_sec = go.Figure(
                go.Bar(
                    x=chart_sub["漲跌幅(%)"],
                    y=chart_sub["代號"] + " " + chart_sub["名稱"].str.slice(0, 10),
                    orientation="h",
                    marker_color=bar_clrs,
                    text=[f"{v:+.2f}% (AI:{s})" for v, s in zip(chart_sub["漲跌幅(%)"], chart_sub["AI強弱評分"])],
                    textposition="outside",
                )
            )
            fig_sec.update_layout(
                height=max(220, len(chart_sub) * 26 + 40),
                margin=dict(l=10, r=70, t=10, b=10),
                xaxis_title="當日漲跌幅 (%)",
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
            )
            st.plotly_chart(fig_sec, use_container_width=True)

            st.caption(f"💡 符合條件共 {len(filt_df)} 檔｜點擊表格任一列即可展開公司業務名片與一鍵跳轉「📈 AI看盤」")
            us_cols = [
                "代號", "名稱", "AI選股判讀", "AI強弱評分", "現價(USD)",
                "漲跌幅(%)", "5日動能(%)", "月線乖離(%)", "量比", "業務標籤"
            ]
            if cur_sec == "🌐 全部美股賽道":
                us_cols.insert(2, "產業類別")

            sel_us = _safe_selectable_dataframe(filt_df[us_cols], key="us_screener_tbl", height=420)
            if sel_us is not None and sel_us < len(filt_df):
                r = filt_df.iloc[sel_us]
                _render_quick_inspect_bar(
                    symbol=str(r["代號"]),
                    name=str(r["名稱"]),
                    market="US",
                    extra_badge=f"AI評分 {r['AI強弱評分']} ({r['AI選股判讀']}) ｜ ${r['現價(USD)']} ({r['漲跌幅(%)']:+.2f}%)",
                    key_prefix="us_scr_qi",
                )
        else:
            st.info(f"「{cur_sec}」目前沒有同時符合「{cur_strat}」條件的標的，建議點選「全部」檢視完整清單。")


# ==============================================================================
# 頁面 4：🚀 盤中急拉監控 ＋ AI 型態判讀
# ==============================================================================

elif st.session_state.active_tab == "surge":
    s_mkt_col1, s_mkt_col2, s_mkt_col3 = st.columns([1.2, 1.2, 3.0])
    if "surge_mkt" not in st.session_state:
        st.session_state.surge_mkt = "TW"
    with s_mkt_col1:
        st.button(
            "🇹🇼 台股急拉榜",
            key="sg_tw",
            type="primary" if st.session_state.surge_mkt == "TW" else "secondary",
            use_container_width=True,
            on_click=lambda: setattr(st.session_state, "surge_mkt", "TW"),
        )
    with s_mkt_col2:
        st.button(
            "🇺🇸 美股急拉榜",
            key="sg_us",
            type="primary" if st.session_state.surge_mkt == "US" else "secondary",
            use_container_width=True,
            on_click=lambda: setattr(st.session_state, "surge_mkt", "US"),
        )
    with s_mkt_col3:
        st.caption("依「當日漲幅 × 振幅 × 收近高點強度」AI 即時排行，點擊任一列即可進入 AI 看盤。")

    sg_mkt = st.session_state.surge_mkt
    with st.spinner("掃描盤中強勢急拉標的..."):
        raw_mkt = cached_tw_market() if sg_mkt == "TW" else cached_us_market()
        surge_df = ce.compute_surge_ranking(raw_mkt, top_n=30, market=sg_mkt)

    if surge_df.empty:
        st.warning("目前無急拉資料，可能為休市時段或連線逾時。")
    else:
        show_cols = [c for c in ["代號", "名稱", "AI型態判讀", "急拉評分", "成交價", "漲跌幅(%)", "日內振幅(%)", "近高點強度(%)", "產業屬性", "業務標籤"] if c in surge_df.columns]
        sel_sg = _safe_selectable_dataframe(surge_df[show_cols], key=f"surge_tbl_{sg_mkt}", height=430)
        if sel_sg is not None and sel_sg < len(surge_df):
            r = surge_df.iloc[sel_sg]
            _render_quick_inspect_bar(
                symbol=str(r["代號"]),
                name=str(r["名稱"]),
                market=sg_mkt,
                extra_badge=f"{r['AI型態判讀']} ｜ 漲幅 {r['漲跌幅(%)']:+.2f}%",
                key_prefix="sg_qi",
            )

        with st.expander("⚡ 進階：掃描前 12 強「最新 15 分鐘（3 根 5分K）」短線急拉斜率", expanded=False):
            if st.button("🚀 啟動 5分K 短線斜率掃描", type="primary"):
                with st.spinner("計算最新 15 分鐘短線斜率與量能倍數..."):
                    slope_df = ce.scan_15m_5m_slope(surge_df["代號"].head(12).tolist(), market=sg_mkt)
                if not slope_df.empty:
                    sel_sl = _safe_selectable_dataframe(slope_df, key="slope_tbl", height=320)
                    if sel_sl is not None and sel_sl < len(slope_df):
                        r = slope_df.iloc[sel_sl]
                        _render_quick_inspect_bar(str(r["代號"]), str(r["名稱"]), sg_mkt, str(r["AI短線判斷"]), key_prefix="sl_qi")
                else:
                    st.info("目前無盤中 5 分 K 資料。")


# ==============================================================================
# 頁面 5：🔥 成交量前 50 大爆量股
# ==============================================================================

elif st.session_state.active_tab == "top50":
    if "top50_mkt" not in st.session_state:
        st.session_state.top50_mkt = "TW"
    t1, t2, t3 = st.columns([1.2, 1.2, 3.0])
    with t1:
        st.button(
            "🇹🇼 台股成交量 Top50",
            key="t50_tw",
            type="primary" if st.session_state.top50_mkt == "TW" else "secondary",
            use_container_width=True,
            on_click=lambda: setattr(st.session_state, "top50_mkt", "TW"),
        )
    with t2:
        st.button(
            "🇺🇸 美股成交量 Top50",
            key="t50_us",
            type="primary" if st.session_state.top50_mkt == "US" else "secondary",
            use_container_width=True,
            on_click=lambda: setattr(st.session_state, "top50_mkt", "US"),
        )
    with t3:
        st.caption("市場資金最聚焦的人氣標的，附業務屬性標籤，點擊任一列直接切換 AI 看盤。")

    mkt_t50 = st.session_state.top50_mkt
    with st.spinner("載入爆量 Top 50 榜單..."):
        raw_df = cached_tw_market() if mkt_t50 == "TW" else cached_us_market()

    if raw_df.empty:
        st.warning("暫無市場行情資料。")
    else:
        vol_col = "成交量(張)" if mkt_t50 == "TW" else "成交量(百萬股)"
        top_df = raw_df.sort_values(vol_col, ascending=False).head(50).reset_index(drop=True)
        top_df = ce.enrich_df_with_company_tags(top_df, default_market=mkt_t50)
        top_df.index = top_df.index + 1

        show_cols = [c for c in ["代號", "名稱", "成交價", "漲跌幅(%)", vol_col, "產業屬性", "業務標籤"] if c in top_df.columns]
        sel_t50 = _safe_selectable_dataframe(top_df[show_cols], key=f"t50_tbl_{mkt_t50}", height=480)
        if sel_t50 is not None and sel_t50 < len(top_df):
            r = top_df.iloc[sel_t50]
            _render_quick_inspect_bar(
                symbol=str(r["代號"]),
                name=str(r["名稱"]),
                market=mkt_t50,
                extra_badge=f"成交價 {r['成交價']} ({r['漲跌幅(%)']:+.2f}%)",
                key_prefix="t50_qi",
            )


# ==============================================================================
# 頁面 6：🪙 加密貨幣即時監控
# ==============================================================================

elif st.session_state.active_tab == "crypto":
    cc1, cc2, cc3 = st.columns([2.2, 1.0, 1.5])
    new_coin = cc1.text_input("新增追蹤幣種", placeholder="輸入幣種代號（如 PEPE / ARB / AAVE）", label_visibility="collapsed")
    if cc2.button("➕ 新增幣種", use_container_width=True):
        c_up = new_coin.strip().upper().replace("USDT", "").replace("-USD", "")
        if c_up and c_up not in st.session_state.crypto_list:
            st.session_state.crypto_list.insert(0, c_up)
            st.rerun()
    cc3.caption(f"即時報價更新：{datetime.now().strftime('%H:%M:%S')}")

    with st.spinner("取得全球加密貨幣即時行情..."):
        c_df = cached_crypto(tuple(st.session_state.crypto_list), usd_twd)

    if c_df.empty:
        st.warning("無法取得加密貨幣報價，請稍後再試。")
    else:
        # 熱門幣種快選標籤（一鍵跳轉 AI 看盤）
        top_coins = c_df.head(6)
        bcols = st.columns(len(top_coins))
        for col, (_, cr) in zip(bcols, top_coins.iterrows()):
            with col:
                st.button(
                    f"{cr['代號']} {cr['24H 漲跌幅(%)']:+.1f}%",
                    key=f"coin_pill_{cr['代號']}",
                    use_container_width=True,
                    on_click=_nav_to_chart,
                    args=(str(cr["代號"]), "CRYPTO"),
                )

        sel_cr = _safe_selectable_dataframe(c_df, key="crypto_tbl", height=430)
        if sel_cr is not None and sel_cr < len(c_df):
            r = c_df.iloc[sel_cr]
            _render_quick_inspect_bar(
                symbol=str(r["代號"]),
                name=str(r["名稱"]),
                market="CRYPTO",
                extra_badge=f"${r['USD 報價']} ｜ 24H {r['24H 漲跌幅(%)']:+.2f}%",
                key_prefix="cr_qi",
            )
