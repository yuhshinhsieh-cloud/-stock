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
# 0. 頁面設定與極簡高對比券商風格 CSS（修正頂部工具列遮擋裁切問題）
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
    /* 預留安全頂部間距，避免桌面與手機版最上方內容被 Streamlit 工具列遮擋裁切 */
    .block-container,
    [data-testid="stMainBlockContainer"] {
        padding-top: 3.4rem !important;
        padding-bottom: 2.4rem !important;
        max-width: 1400px !important;
    }
    @media (max-width: 768px) {
        .block-container,
        [data-testid="stMainBlockContainer"] {
            padding-top: 3.8rem !important;
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
        }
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
# 1. Session State 初始化與導覽回呼函數（含模組容錯保護）
# ==============================================================================

FALLBACK_US_SECTORS = [
    "🤖 AI晶片與半導體",
    "☁️ 雲端軟體與網路巨頭",
    "🚗 電動車與自駕機器人",
    "🏦 金融銀行與金融科技",
    "🪙 加密貨幣概念股",
    "💊 生技醫療與減肥藥",
    "🛍️ 消費零售與餐飲",
    "⚡ 能源電力與軍工航太",
    "📊 美股熱門主題ETF",
]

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


def _safe_us_sector_list() -> List[str]:
    fn = getattr(ce, "get_us_sector_list", None)
    if callable(fn):
        res = fn()
        if res:
            return list(res)
    sec_dict = getattr(ce, "US_SECTOR_STOCKS", None)
    if isinstance(sec_dict, dict) and sec_dict:
        return list(sec_dict.keys())
    return list(FALLBACK_US_SECTORS)


def _safe_us_sector_map() -> Dict[str, List[str]]:
    sec_dict = getattr(ce, "US_SECTOR_STOCKS", None)
    return sec_dict if isinstance(sec_dict, dict) else {}


def _init_state() -> None:
    sectors = _safe_us_sector_list()
    if "active_tab" not in st.session_state:
        st.session_state.active_tab = "portfolio"
    if "ledger" not in st.session_state:
        st.session_state.ledger = ce.load_ledger() if hasattr(ce, "load_ledger") else []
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
    if "us_selected_sector" not in st.session_state or not st.session_state.us_selected_sector:
        st.session_state.us_selected_sector = sectors[0]
    if "us_selected_strategy" not in st.session_state:
        st.session_state.us_selected_strategy = "全部"
    if "watchlist" not in st.session_state:
        st.session_state.watchlist = list(DEFAULT_WATCHLIST)
    if "crypto_list" not in st.session_state:
        default_cryptos = getattr(ce, "DEFAULT_CRYPTO_SYMBOLS", ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE"])
        st.session_state.crypto_list = list(default_cryptos)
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
    if hasattr(ce, "fetch_us_sector_screener"):
        return ce.fetch_us_sector_screener(sector_name)
    return pd.DataFrame()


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

# 計算頂部 4 大 KPI 資產數字（每張 KPI 卡片皆為可點擊跳轉按鈕）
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

# 單排 6 大主導覽標籤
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
        health = ce.ai_analyze_portfolio(val_df, usd_twd)
        if health:
            with st.expander(f"🩺 AI 投資組合健檢｜健康評分 {health['health_score']} / 100（點此展開產業曝險與建議）", expanded=True):
                hc1, hc2 = st.columns([1.65, 1.35])
                with hc1:
                    for item in health["insights"]:
                        st.markdown(f"- {item}")
                    st.caption("🏷️ 點擊您持有的產業標籤，快速檢視同產業標的：")
                    sec_list = health["sector_df"]["產業屬性"].tolist()[:5]
                    scols = st.columns(max(1, len(sec_list)))
                    us_sec_map = _safe_us_sector_map()
                    for i, sec_name in enumerate(sec_list):
                        with scols[i]:
                            is_us_sec = sec_name in us_sec_map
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

        disp_df = val_df.c
