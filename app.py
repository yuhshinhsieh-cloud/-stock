import hmac
import json
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types

from core_engine import UnifiedMobileAgentService, detect_market, get_secret

st.set_page_config(
    page_title="元大 AI 投資先生",
    page_icon="🏦",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# =========================================================
# 注入手機原生 App 級 PWA 設定與「元大投資先生」單手深色介面 CSS
# =========================================================
MOBILE_APP_CSS = """
<style>
    [data-testid="collapsedControl"], section[data-testid="stSidebar"] {
        display: none !important;
    }
    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0px !important;
    }
    footer {
        display: none !important;
    }

    .stApp {
        background-color: #0A0E17;
        color: #F1F5F9;
        font-family: -apple-system, BlinkMacSystemFont, "SF Pro TC", "PingFang TC", "Microsoft JhengHei", sans-serif;
    }
    .block-container {
        padding-top: 0.65rem !important;
        padding-bottom: 3.5rem !important;
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
        max-width: 540px !important;
    }

    /* 元大 App 頂部品牌狀態列 */
    .yt-app-header {
        background: linear-gradient(135deg, #002B5B 0%, #004B9B 60%, #0A2240 100%);
        border: 1px solid #1E5AA8;
        border-bottom: 2px solid #D4AF37;
        border-radius: 14px;
        padding: 12px 14px;
        margin-bottom: 12px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        box-shadow: 0 6px 18px rgba(0, 35, 80, 0.5);
    }
    .yt-badge {
        background: #D4AF37;
        color: #0A0E17;
        font-weight: 900;
        font-size: 11px;
        padding: 2px 7px;
        border-radius: 5px;
        letter-spacing: 0.5px;
    }
    .yt-app-title {
        font-size: 16px;
        font-weight: 800;
        color: #FFFFFF;
        margin-left: 6px;
    }
    .yt-fx-pill {
        background: rgba(10, 14, 23, 0.55);
        border: 1px solid #D4AF37;
        color: #FFD54F;
        font-size: 11px;
        font-weight: 700;
        padding: 3px 9px;
        border-radius: 20px;
    }

    /* 即時看盤脈衝呼吸燈 */
    @keyframes pulseDot {
        0% { opacity: 1; transform: scale(1); }
        50% { opacity: 0.35; transform: scale(1.25); }
        100% { opacity: 1; transform: scale(1); }
    }
    .live-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        background: rgba(0, 200, 83, 0.16);
        border: 1px solid #00C853;
        color: #69F0AE;
        font-size: 11px;
        font-weight: 800;
        padding: 2px 8px;
        border-radius: 999px;
    }
    .live-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background-color: #00E676;
        display: inline-block;
        animation: pulseDot 1.2s infinite;
    }

    /* 手機 2x2 資產指標卡片 */
    .kpi-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 8px;
        margin-bottom: 12px;
    }
    .kpi-box {
        background: linear-gradient(180deg, #141B29 0%, #0F1520 100%);
        border: 1px solid #232E42;
        border-radius: 12px;
        padding: 10px 12px;
    }
    .kpi-label {
        font-size: 11px;
        color: #94A3B8;
        margin-bottom: 3px;
    }
    .kpi-val {
        font-size: 18px;
        font-weight: 800;
        color: #F8FAFC;
        font-variant-numeric: tabular-nums;
    }
    .kpi-sub {
        font-size: 11px;
        margin-top: 2px;
        font-variant-numeric: tabular-nums;
    }

    /* 手機專屬持股與行情卡片 */
    .holding-card {
        background: #131926;
        border: 1px solid #243044;
        border-left: 4px solid #1976D2;
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 9px;
    }
    .hc-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 6px;
        gap: 6px;
    }
    .hc-sym {
        font-size: 16px;
        font-weight: 800;
        color: #FFFFFF;
    }
    .hc-tag {
        font-size: 11px;
        padding: 2px 7px;
        border-radius: 6px;
        background: rgba(25, 118, 210, 0.22);
        color: #90CAF9;
        margin-left: 5px;
    }
    .hc-pnl {
        font-size: 14px;
        font-weight: 800;
        font-variant-numeric: tabular-nums;
        text-align: right;
    }
    .hc-grid {
        display: grid;
        grid-template-columns: 1fr 1fr 1fr;
        gap: 6px;
        font-size: 12px;
        color: #94A3B8;
        border-top: 1px solid #1E283A;
        padding-top: 7px;
    }
    .hc-grid-4 {
        display: grid;
        grid-template-columns: 1fr 1fr 1fr 1fr;
        gap: 6px;
        font-size: 11px;
        color: #94A3B8;
        border-top: 1px solid #1E283A;
        padding-top: 7px;
        margin-top: 6px;
    }
    .hc-num {
        color: #E2E8F0;
        font-weight: 700;
        font-size: 13px;
        display: block;
        margin-top: 1px;
        font-variant-numeric: tabular-nums;
    }

    /* 台股紅漲綠跌專屬色 */
    .tw-up { color: #FF4D4F !important; }
    .tw-down { color: #00C853 !important; }
    .tw-flat { color: #94A3B8 !important; }

    /* 手機分頁導覽列 */
    .stTabs [data-baseweb="tab-list"] {
        background-color: #121824;
        padding: 4px;
        border-radius: 12px;
        border: 1px solid #232E42;
        gap: 2px;
        justify-content: space-between;
    }
    .stTabs [data-baseweb="tab"] {
        height: 40px;
        border-radius: 9px;
        color: #94A3B8;
        font-weight: 700;
        font-size: 13px;
        padding: 0 8px;
        flex: 1;
    }
    .stTabs [aria-selected="true"] {
        background: linear-gradient(180deg, #0055AA 0%, #003B7A 100%) !important;
        color: #FFFFFF !important;
        border: 1px solid #3B82F6 !important;
    }

    /* 手機大按鈕與輸入框觸控優化 */
    .stButton > button {
        min-height: 44px;
        font-size: 14px;
        font-weight: 700;
        border-radius: 11px;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(180deg, #005BB5 0%, #004080 100%);
        border: 1px solid #42A5F5;
        color: #FFFFFF;
    }
    .stTextInput input, .stNumberInput input, .stSelectbox div[data-baseweb="select"] {
        min-height: 44px;
        font-size: 16px !important;
        background-color: #131926 !important;
        border-color: #283449 !important;
        border-radius: 10px !important;
    }
</style>
"""
st.markdown(MOBILE_APP_CSS, unsafe_allow_html=True)

# 注入 Apple iOS / Android 加入主畫面全螢幕 App 設定（PWA Meta Tags）
components.html(
    """
    <script>
    (function() {
        const doc = window.parent.document;
        const head = doc.head;
        const metas = [
            {name: "apple-mobile-web-app-capable", content: "yes"},
            {name: "apple-mobile-web-app-status-bar-style", content: "black-translucent"},
            {name: "apple-mobile-web-app-title", content: "元大AI投資"},
            {name: "mobile-web-app-capable", content: "yes"},
            {name: "theme-color", content: "#002B5B"}
        ];
        metas.forEach(m => {
            if (!head.querySelector(`meta[name="${m.name}"]`)) {
                const tag = doc.createElement("meta");
                tag.name = m.name;
                tag.content = m.content;
                head.appendChild(tag);
            }
        });
    })();
    </script>
    """,
    height=0,
)


# =========================================================
# 融合背景排程引擎
# =========================================================
@st.cache_resource
def start_integrated_scheduler():
    state = {"started_at": datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M"), "last_sent": {}}

    def loop():
        tw_tz = ZoneInfo("Asia/Taipei")
        us_tz = ZoneInfo("America/New_York")
        svc = UnifiedMobileAgentService()

        while True:
            try:
                now_tw = datetime.now(tw_tz)
                now_us = datetime.now(us_tz)

                tw_day = now_tw.strftime("%Y-%m-%d")
                if now_tw.weekday() < 5 and now_tw.hour == 8 and now_tw.minute == 15:
                    if state["last_sent"].get("TW") != tw_day:
                        ok, _ = svc.send_line_brief("TW")
                        if ok:
                            state["last_sent"]["TW"] = tw_day

                us_day = now_us.strftime("%Y-%m-%d")
                if now_us.weekday() < 5 and now_us.hour == 8 and now_us.minute == 45:
                    if state["last_sent"].get("US") != us_day:
                        ok, _ = svc.send_line_brief("US")
                        if ok:
                            state["last_sent"]["US"] = us_day
            except Exception:
                pass
            time.sleep(25)

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return state


scheduler_state = start_integrated_scheduler()


# =========================================================
# 手機 App 安全 PIN 碼解鎖畫面
# =========================================================
def check_mobile_pin() -> bool:
    expected_pin = get_secret("MOBILE_ACCESS_PIN", "888888")
    if not expected_pin:
        return True
    if st.session_state.get("authenticated", False):
        return True

    st.markdown(
        """
        <div class="yt-app-header">
            <div>
                <span class="yt-badge">YUANTA AI</span>
                <span class="yt-app-title">元大 AI 投資先生</span>
            </div>
            <span class="yt-fx-pill">🔐 安全鎖定</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    lock_until = st.session_state.get("pin_lock_until", 0.0)
    now = time.time()
    if now < lock_until:
        st.error(f"🛑 密碼連續錯誤過多，請於 {int(lock_until - now)} 秒後再試。")
        return False

    st.caption("請輸入手機 App 存取 PIN 碼（預設為 `888888`）：")
    with st.form("mobile_pin_form"):
        entered_pin = st.text_input("PIN 碼", type="password", placeholder="請輸入密碼", label_visibility="collapsed")
        submitted = st.form_submit_button("🔓 解鎖進入交易終端", type="primary", use_container_width=True)

    if submitted:
        if hmac.compare_digest(entered_pin.strip(), expected_pin):
            st.session_state.authenticated = True
            st.session_state.pin_fail_count = 0
            st.rerun()
        else:
            fails = st.session_state.get("pin_fail_count", 0) + 1
            st.session_state.pin_fail_count = fails
            if fails >= 5:
                st.session_state.pin_lock_until = time.time() + 300
                st.session_state.pin_fail_count = 0
                st.error("🛑 連續錯誤 5 次，已鎖定 5 分鐘。")
            else:
                st.error(f"❌ PIN 碼錯誤（剩餘 {5 - fails} 次機會）。")
    return False


if not check_mobile_pin():
    st.stop()


# =========================================================
# 初始化服務（自動偵測並升級舊版 session_state 物件，杜絕 AttributeError）
# =========================================================
AGENT_PROMPT = """
你是「元大 AI 投資先生」手機一體式 App 的專屬投資顧問，同時支援「元大台股（上市/上櫃/主動式ETF如 00403A，單位：張，TWD）」、「元大複委託美股（單位：股，USD）」與「比特幣/加密貨幣（BTC、ETH 等）」。
1. 詢問庫存、持股健檢或買賣價位時，先呼叫 `get_portfolio_summary`、`get_stock_quote` 與 `get_technical_analysis` 取得真實數據（含均線、KD、MACD、布林通道、本益比、殖利率與支撐壓力）。
2. 規劃下單時，呼叫 `prepare_order_ticket` 通過風控檢查並產出「元大投資先生下單指令卡」。
3. 使用者回報在投資先生 App 成交後，主動呼叫 `record_trade` 更新帳本。
4. 回覆請條理分明、簡潔分點，適合手機單手閱讀，並附上投資風險提醒。
"""

need_reinit = (
    "agent_service" not in st.session_state
    or not hasattr(st.session_state.agent_service, "get_intraday_or_daily_chart_data")
    or not hasattr(st.session_state.agent_service.portfolio, "upsert_holding_direct")
)
if need_reinit:
    st.session_state.agent_service = UnifiedMobileAgentService()

service: UnifiedMobileAgentService = st.session_state.agent_service


def run_gemini_advisor(api_key: str, svc: UnifiedMobileAgentService, history: list[dict], user_prompt: str) -> str:
    def get_portfolio_summary() -> dict:
        """查詢使用者目前所有台美股庫存（已自動遮罩真實總資產金額，保留持股名稱、比重、成本均價與報酬率）。"""
        return svc.get_masked_inventory_for_ai()

    def get_stock_quote(symbol: str) -> dict:
        """查詢單一股票或加密貨幣即時報價、中文名稱、日內開高低、成交量與基本面估值。"""
        return svc.get_quote(symbol)

    def get_technical_analysis(symbol: str) -> dict:
        """查詢標的完整技術指標（5/10/20/60MA、RSI、KD、MACD、布林通道、量比與關鍵支撐壓力位）。"""
        return svc.get_technical_indicators(symbol)

    def prepare_order_ticket(symbol: str, action: str, price: float, quantity: float) -> dict:
        """執行風控檢查並產生元大投資先生下單指令規格卡。action 填 Buy 或 Sell。"""
        return svc.prepare_yuanta_order_ticket(symbol, action, float(price), float(quantity))

    def record_trade(symbol: str, action: str, price: float, quantity: float, fee: float = 0.0) -> dict:
        """登錄成交紀錄並更新本地庫存帳本。action 填 Buy 或 Sell。"""
        return svc.record_trade_execution(symbol, action, float(price), float(quantity), float(fee))

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=AGENT_PROMPT,
        tools=[
            get_portfolio_summary,
            get_stock_quote,
            get_technical_analysis,
            prepare_order_ticket,
            record_trade,
        ],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=6),
        temperature=0.2,
    )

    contents: list[types.Content] = []
    for m in history[-8:]:
        role = "user" if m.get("role") == "user" else "model"
        txt = str(m.get("content", "")).strip()
        if txt:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)]))

    candidate_models = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    last_err = None

    for model_name in candidate_models:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            if resp and resp.text:
                return resp.text
        except Exception as e:
            last_err = e
            err_str = str(e).upper()
            if "API_KEY_INVALID" in err_str or "PERMISSION_DENIED" in err_str or "403" in err_str:
                break
            continue

    err_msg = str(last_err) if last_err else "未知連線錯誤"
    if "API_KEY_INVALID" in err_msg.upper() or ("400" in err_msg and "API KEY" in err_msg.upper()):
        return "⚠️ **Gemini API Key 無效或格式有誤**：請檢查 Streamlit Cloud 的 `Settings → Secrets` 中 `GEMINI_API_KEY` 是否正確貼上。"
    if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg.upper():
        return "⏳ **目前免費版 AI 呼叫次數已達每分鐘上限（429）**：請稍候約 30～60 秒後再試一次。"
    return f"⚠️ **AI 顧問暫時無法連線**：`{err_msg}`"


if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "您好！我是元大 AI 投資顧問。點上方「一鍵健檢全部庫存」或直接輸入代號（如 `2330`、`00403A`、`BTC`、`NVDA`）即可開始深度分析。"}
    ]


# =========================================================
# 繪圖函式：即時交易終端級 K 線圖（支援 1分K 閃電跳動、現價水平線、均線與布林通道）
# =========================================================
def render_mobile_kline(chart_data: dict, interval: str = "1m"):
    analysis = chart_data["analysis"]
    df = chart_data["ohlcv_df"]

    if interval == "1d":
        dates = df.index.strftime("%Y-%m-%d").tolist()
    else:
        if df.index[0].date() == df.index[-1].date():
            dates = df.index.strftime("%H:%M").tolist()
        else:
            dates = df.index.strftime("%m-%d %H:%M").tolist()

    vol_colors = ["#FF4D4F" if c >= o else "#00C853" for c, o in zip(df["Close"], df["Open"])]
    latest_close = float(analysis["latest_close"])
    bar_chg = float(analysis.get("bar_change", 0.0))
    live_line_color = "#FF4D4F" if bar_chg >= 0 else "#00C853"

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.75, 0.25],
    )

    fig.add_trace(
        go.Candlestick(
            x=dates,
            open=df["Open"],
            high=df["High"],
            low=df["Low"],
            close=df["Close"],
            name=f"{interval} K線",
            increasing_line_color="#FF4D4F",
            increasing_fillcolor="#FF4D4F",
            decreasing_line_color="#00C853",
            decreasing_fillcolor="#00C853",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=dates, y=df["MA5"], mode="lines", name="5MA", line=dict(color="#E2E8F0", width=1.1)),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=dates, y=df["MA20"], mode="lines", name="20MA", line=dict(color="#FBBF24", width=1.6)),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=dates, y=df["MA60"], mode="lines", name="60MA", line=dict(color="#38BDF8", width=1.6)),
        row=1,
        col=1,
    )
    if "BB_UPPER" in df.columns and "BB_LOWER" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=dates, y=df["BB_UPPER"], mode="lines", name="布林上軌",
                line=dict(color="rgba(168, 85, 247, 0.6)", width=1.0, dash="dot"),
            ),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=dates, y=df["BB_LOWER"], mode="lines", name="布林下軌",
                line=dict(color="rgba(168, 85, 247, 0.6)", width=1.0, dash="dot"),
            ),
            row=1,
            col=1,
        )

    fig.add_trace(
        go.Bar(x=dates, y=df["Volume"], name="量", marker_color=vol_colors, opacity=0.85),
        row=2,
        col=1,
    )

    fig.add_hline(
        y=latest_close,
        line_dash="dot",
        line_color=live_line_color,
        line_width=1.4,
        annotation_text=f"現價 {latest_close:,.2f}",
        annotation_position="right",
        annotation_bgcolor=live_line_color,
        annotation_font=dict(color="#FFFFFF", size=10, family="Arial Black"),
        row=1,
        col=1,
    )

    for sup in analysis.get("support_levels_nearest_first", [])[:2]:
        fig.add_hline(
            y=sup["參考價位"],
            line_dash="dash",
            line_color="#00E676",
            line_width=1.0,
            annotation_text=f"支撐 {sup['參考價位']}",
            annotation_position="bottom left",
            annotation_font=dict(color="#00E676", size=10),
            row=1,
            col=1,
        )

    for res in analysis.get("resistance_levels_nearest_first", [])[:2]:
        fig.add_hline(
            y=res["參考價位"],
            line_dash="dash",
            line_color="#FF5252",
            line_width=1.0,
            annotation_text=f"壓力 {res['參考價位']}",
            annotation_position="top left",
            annotation_font=dict(color="#FF5252", size=10),
            row=1,
            col=1,
        )

    total_bars = len(dates)
    visible_bars = 65 if interval in ("1m", "5m") else 55
    start_idx = max(0, total_bars - visible_bars)

    fig.update_layout(
        paper_bgcolor="#111622",
        plot_bgcolor="#111622",
        font=dict(color="#CBD5E1"),
        height=430,
        margin=dict(l=4, r=4, t=34, b=6),
        xaxis_rangeslider_visible=False,
        dragmode="pan",
        hovermode="x unified",
        uirevision=f"{analysis['symbol']}_{interval}",
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, font=dict(size=10)),
    )
    fig.update_xaxes(type="category", nticks=5, range=[start_idx - 0.5, total_bars + 1.5], gridcolor="#1E2636")
    fig.update_yaxes(side="right", gridcolor="#1E2636", row=1, col=1)
    fig.update_yaxes(side="right", showgrid=False, row=2, col=1)

    st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displayModeBar": False})


def render_kline_panel(target_symbol: str, interval: str, is_live_mode: bool):
    """獨立渲染即時 K 線面板（含防呆降級與異常隔離，絕不影響其他分頁）"""
    try:
        if hasattr(service, "get_intraday_or_daily_chart_data"):
            chart_res = service.get_intraday_or_daily_chart_data(target_symbol, interval=interval)
        else:
            chart_res = service.get_chart_data(target_symbol)

        if chart_res.get("status") != "success":
            st.warning(chart_res.get("message", "查無K線資料，請嘗試切換至「📅 日K」。"))
            return

        ta = chart_res["analysis"]
        ind = ta["indicators"]
        fund = ta.get("fundamentals", {})
        chg = ta["day_change"]
        chg_p = ta["day_change_pct"]
        bar_chg = ta.get("bar_change", 0.0)
        bar_chg_p = ta.get("bar_change_pct", 0.0)

        c_cls = "tw-up" if chg > 0 else ("tw-down" if chg < 0 else "tw-flat")
        b_cls = "tw-up" if bar_chg > 0 else ("tw-down" if bar_chg < 0 else "tw-flat")
        arr = "▲" if chg > 0 else ("▼" if chg < 0 else "－")
        stock_title = f"{ta['symbol']} {ta.get('name', '')}" if ta.get("name") and ta.get("name") != ta["symbol"] else ta["symbol"]
        now_clock = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%H:%M:%S")
        live_badge_html = (
            '<span class="live-pill"><span class="live-dot"></span>LIVE 跳動中</span>'
            if is_live_mode
            else '<span class="hc-tag">⏸ 已暫停自動刷新</span>'
        )

        st.markdown(
            f"""
            <div class="holding-card" style="border-left-color:#D4AF37;">
                <div class="hc-top">
                    <div>
                        <span class="hc-sym">{stock_title}</span>
                        <span class="hc-tag">{ta.get('exchange', ta['currency'])}</span>
                    </div>
                    <div>{live_badge_html}</div>
                </div>
                <div class="hc-top" style="margin-top:4px;">
                    <div class="hc-pnl {c_cls}" style="font-size:21px; text-align:left;">
                        {ta['latest_close']:,.2f} <span style="font-size:13px;">({arr}{chg:+.2f} / {chg_p:+.2f}%)</span>
                    </div>
                    <div style="text-align:right; font-size:11px; color:#94A3B8;">
                        單根K棒 <span class="{b_cls}" style="font-weight:700;">{bar_chg:+.2f} ({bar_chg_p:+.2f}%)</span><br/>
                        更新 {now_clock}
                    </div>
                </div>
                <div style="font-size:12px; color:#93C5FD;">趨勢結構：{ta['trend_structure']}（K棒時間：{ta.get('last_bar_time', '')}）</div>
                <div class="hc-grid-4">
                    <div>本根開盤<span class="hc-num">{ta.get('open', '-')}</span></div>
                    <div>最高 / 最低<span class="hc-num">{ta.get('high', '-')} / {ta.get('low', '-')}</span></div>
                    <div>成交量<span class="hc-num">{ta.get('volume_lots', '-')} {ta.get('volume_unit', '')}</span></div>
                    <div>量比 (5期)<span class="hc-num">{ta.get('vol_ratio', 1.0)}x ({ta.get('vol_interpretation', '')})</span></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        render_mobile_kline(chart_res, interval=interval)
        st.caption("👆 單指左右滑動看歷史 K 棒、雙指縮放區間（自動更新時會保留你的縮放位置）")

        m1, m2, m3 = st.columns(3)
        m1.metric("20MA 均線", f"{ind['MA20']}", ind["MA20_bias_pct"])
        m2.metric("60MA 均線", f"{ind['MA60']}", ind["MA60_bias_pct"])
        m3.metric("14期 RSI", f"{ind['RSI_14']}", ind["RSI_interpretation"])

        k1, k2, k3 = st.columns(3)
        k1.metric("KD (9,3,3)", f"K{ind.get('K9', '-')} / D{ind.get('D9', '-')}", ind.get("KD_interpretation", ""))
        k2.metric("MACD 動能", f"DIF {ind.get('DIF', '-')}", ind.get("MACD_interpretation", ""))
        k3.metric("布林上下軌", f"{ind.get('BB_upper', '-')}", f"下軌 {ind.get('BB_lower', '-')}")

        pe_str = f"{fund['pe_ratio']} 倍" if fund.get("pe_ratio") else "—"
        pb_str = f"{fund['pb_ratio']} 倍" if fund.get("pb_ratio") else "—"
        dy_str = f"{fund['dividend_yield_pct']}%" if fund.get("dividend_yield_pct") is not None else "—"
        pos_52 = fund.get("pos_52w_pct", 50.0)

        st.markdown(
            f"""
            <div class="holding-card" style="border-left-color:#38BDF8; margin-top:8px;">
                <div class="hc-top">
                    <span style="font-size:13px; font-weight:800; color:#E2E8F0;">📑 基本面估值與 52 週位階</span>
                    <span class="hc-tag">{fund.get('sector', '—')}</span>
                </div>
                <div class="hc-grid-4">
                    <div>本益比 (P/E)<span class="hc-num">{pe_str}</span></div>
                    <div>股價淨值比<span class="hc-num">{pb_str}</span></div>
                    <div>殖利率<span class="hc-num">{dy_str}</span></div>
                    <div>52週位階<span class="hc-num">{pos_52}%</span></div>
                </div>
                <div style="font-size:11px; color:#94A3B8; margin-top:6px;">
                    近一年區間：最低 <b>{fund.get('low_52w', '-')}</b> ～ 最高 <b>{fund.get('high_52w', '-')}</b>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("**🟢 關鍵支撐位（低接 / 停損參考）**")
        sup_list = ta.get("support_levels_nearest_first") or []
        sup_df = pd.DataFrame(sup_list) if len(sup_list) > 0 else pd.DataFrame([{"提示": "無低於現價支撐"}])
        st.dataframe(sup_df, use_container_width=True, hide_index=True)

        st.markdown("**🔴 關鍵壓力位（減碼 / 停利參考）**")
        res_list = ta.get("resistance_levels_nearest_first") or []
        res_df = pd.DataFrame(res_list) if len(res_list) > 0 else pd.DataFrame([{"提示": "無高於現價壓力"}])
        st.dataframe(res_df, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"⚠️ 看盤模組載入異常：{e}")


# =========================================================
# 讀取最新帳務與頂部 App Header
# =========================================================
if "cached_inventory" not in st.session_state:
    with st.spinner("同步即時報價與帳務..."):
        st.session_state.cached_inventory = service.get_inventory()

inv = st.session_state.cached_inventory
holdings = inv.get("holdings", [])
total_twd = inv.get("total_portfolio_value_twd", 0)
total_pnl_twd = inv.get("total_unrealized_pnl_twd", 0)
total_pnl_pct = inv.get("total_unrealized_pnl_pct", 0.0)
usd_twd = inv.get("live_usd_twd_rate", 32.5)

tw_val_twd = sum(h["market_value_twd"] for h in holdings if h["market"] == "TW")
us_val_usd = sum(h["market_value_local"] for h in holdings if h["market"] in ("US", "CRYPTO"))
us_val_twd = sum(h["market_value_twd"] for h in holdings if h["market"] in ("US", "CRYPTO"))

st.markdown(
    f"""
    <div class="yt-app-header">
        <div>
            <span class="yt-badge">YUANTA AI</span>
            <span class="yt-app-title">元大 AI 投資先生</span>
        </div>
        <span class="yt-fx-pill">USD/TWD {usd_twd:.2f}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

pnl_cls = "tw-up" if total_pnl_twd > 0 else ("tw-down" if total_pnl_twd < 0 else "tw-flat")
pnl_sign = "+" if total_pnl_twd > 0 else ""

st.markdown(
    f"""
    <div class="kpi-grid">
        <div class="kpi-box">
            <div class="kpi-label">總資產市值 (TWD)</div>
            <div class="kpi-val">${total_twd:,.0f}</div>
            <div class="kpi-sub tw-flat">共 {len(holdings)} 檔持股</div>
        </div>
        <div class="kpi-box">
            <div class="kpi-label">未實現總損益 (TWD)</div>
            <div class="kpi-val {pnl_cls}">{pnl_sign}${total_pnl_twd:,.0f}</div>
            <div class="kpi-sub {pnl_cls}">報酬 {pnl_sign}{total_pnl_pct:.2f}%</div>
        </div>
        <div class="kpi-box">
            <div class="kpi-label">台股庫存 (TWD)</div>
            <div class="kpi-val">${tw_val_twd:,.0f}</div>
            <div class="kpi-sub tw-flat">元大現貨/ETF</div>
        </div>
        <div class="kpi-box">
            <div class="kpi-label">海外 / 美元資產 (USD)</div>
            <div class="kpi-val">${us_val_usd:,.2f}</div>
            <div class="kpi-sub tw-flat">約 ${us_val_twd:,.0f} TWD</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# =========================================================
# 五大手機 App 導覽分頁（每個分頁獨立隔離保護）
# =========================================================
tab_inv, tab_kline, tab_trade, tab_ai, tab_sys = st.tabs(
    ["📊 帳務", "📈 看盤", "⚡ 下單", "🤖 AI顧問", "⚙️ 設定"]
)

# ---------------------------------------------------------
# 分頁 1：手機持股卡片清單
# ---------------------------------------------------------
with tab_inv:
    try:
        if st.button("🔄 刷新最新報價與損益", use_container_width=True):
            st.session_state.pop("cached_inventory", None)
            st.rerun()

        if not holdings:
            st.info("尚無持股資料。請點上方「⚡ 下單 → ✏️ 新增/修改持股」新增如 `00403A`、`2330`、`NVDA`，或匯入 CSV / 貼上備份碼。")
        else:
            for h in holdings:
                pnl_v = h["unrealized_pnl_local"]
                pnl_p = h["unrealized_pnl_pct"]
                day_p = h.get("day_change_pct", 0.0)
                p_cls = "tw-up" if pnl_v > 0 else ("tw-down" if pnl_v < 0 else "tw-flat")
                d_cls = "tw-up" if day_p > 0 else ("tw-down" if day_p < 0 else "tw-flat")
                arrow = "▲" if pnl_v > 0 else ("▼" if pnl_v < 0 else "－")
                disp_name = h.get("name", "")
                title_str = f"{h['symbol']} {disp_name}" if disp_name and disp_name != h["symbol"] else h["symbol"]

                st.markdown(
                    f"""
                    <div class="holding-card">
                        <div class="hc-top">
                            <div>
                                <span class="hc-sym">{title_str}</span>
                                <span class="hc-tag">{h['broker']} ・ 佔比 {h['portfolio_weight_pct']}</span>
                            </div>
                            <div class="hc-pnl {p_cls}">{arrow} {pnl_v:+,.2f} ({pnl_p:+.2f}%)</div>
                        </div>
                        <div class="hc-grid">
                            <div>庫存數量<span class="hc-num">{h['quantity']} {h['unit']}</span></div>
                            <div>均價 / 現價<span class="hc-num">{h['avg_cost']} / {h['current_price']} <span class="{d_cls}" style="font-size:11px;">({day_p:+.2f}%)</span></span></div>
                            <div>折合台幣<span class="hc-num">${h['market_value_twd']:,.0f}</span></div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            st.caption("資產配置比重 (TWD)")
            alloc_df = pd.DataFrame(holdings)[["symbol", "market_value_twd"]].set_index("symbol")
            st.bar_chart(alloc_df, color="#1976D2", height=200)
    except Exception as e:
        st.error(f"帳務顯示異常：{e}")

# ---------------------------------------------------------
# 分頁 2：即時 1分K / 多週期交易所級看盤終端
# ---------------------------------------------------------
with tab_kline:
    try:
        default_presets = ["BTC", "ETH", "2330", "00403A", "NVDA", "0050", "VOO"]
        holding_syms = [h["symbol"] for h in holdings]
        merged_syms = list(dict.fromkeys(holding_syms + default_presets))

        c1, c2 = st.columns([1.25, 1.75])
        with c1:
            sel_sym = st.selectbox("熱門與持股", merged_syms, label_visibility="collapsed")
        with c2:
            inp_sym = st.text_input(
                "自訂代號",
                value="",
                placeholder="輸入 BTC、00403A、2330 或 NVDA",
                label_visibility="collapsed",
            )

        tf_col, live_col = st.columns([1.85, 1.15])
        with tf_col:
            tf_label = st.radio(
                "K線週期",
                ["⚡ 1分K", "5分K", "15分K", "60分K", "📅 日K"],
                horizontal=True,
                label_visibility="collapsed",
            )
        with live_col:
            is_live = st.toggle("🔴 即時跳動(3秒)", value=True)

        tf_map = {"⚡ 1分K": "1m", "5分K": "5m", "15分K": "15m", "60分K": "60m", "📅 日K": "1d"}
        chosen_interval = tf_map[tf_label]
        active_target = inp_sym.strip().upper() if inp_sym.strip() else sel_sym

        if hasattr(st, "fragment") and is_live:
            @st.fragment(run_every=3)
            def _live_kline_fragment():
                render_kline_panel(active_target, chosen_interval, is_live_mode=True)

            _live_kline_fragment()
        else:
            render_kline_panel(active_target, chosen_interval, is_live_mode=False)
    except Exception as e:
        st.error(f"看盤分頁異常：{e}")

# ---------------------------------------------------------
# 分頁 3：直接新增/修改持股、成交記帳、委託試算與 CSV 同步
# ---------------------------------------------------------
with tab_trade:
    try:
        sub_mode = st.radio(
            "選擇功能",
            ["✏️ 新增/修改持股", "📒 成交記帳", "⚡ 委託試算", "📤 匯入CSV"],
            horizontal=True,
            label_visibility="collapsed",
        )

        if sub_mode == "✏️ 新增/修改持股":
            st.caption("直接設定目前庫存（如新增 `00403A`、`2330`、`NVDA`；數量填 `0` 可刪除該檔）：")
            with st.form("direct_upsert_form"):
                d_sym = st.text_input("股票 / ETF 代號（例如 00403A、2330、NVDA）", value="00403A")
                d_mkt = st.selectbox(
                    "市場別（自動辨識或手動指定）",
                    ["AUTO", "TW", "US", "CRYPTO"],
                    format_func=lambda x: {
                        "AUTO": "🤖 自動判斷（推薦：00403A / 2330 自動為台股）",
                        "TW": "🇹🇼 台股現貨 / ETF（單位：張，幣別：TWD）",
                        "US": "🇺🇸 美股複委託（單位：股，幣別：USD）",
                        "CRYPTO": "🪙 加密貨幣（單位：顆，幣別：USD）",
                    }[x],
                )
                d_qty = st.number_input("持有數量（台股填「張」，如 15.3 張；美股填「股」；填 0 為刪除）", min_value=0.0, value=15.3, step=0.1, format="%.4f")
                d_cost = st.number_input("成本均價（台股 TWD / 美股 USD）", min_value=0.0, value=9.22, step=0.01, format="%.2f")
                go_upsert = st.form_submit_button("💾 立即儲存至庫存帳本", type="primary", use_container_width=True)

            if go_upsert:
                chosen_mkt = None if d_mkt == "AUTO" else d_mkt
                res = service.portfolio.upsert_holding_direct(d_sym.strip().upper(), float(d_qty), float(d_cost), market=chosen_mkt)
                if res.get("status") in ("saved", "deleted"):
                    st.session_state.pop("cached_inventory", None)
                    st.success(f"✅ 已更新：{res}")
                    st.rerun()
                else:
                    st.error(f"❌ 儲存失敗：{res.get('message')}")

        elif sub_mode == "📒 成交記帳":
            st.caption("在元大投資先生 App 買賣成交後，於此登錄即可自動重算庫存與均價：")
            with st.form("mobile_record_form"):
                r_sym = st.text_input("標的代號（如 00403A、2330、NVDA 或 BTC）", value="00403A")
                r_act = st.radio("成交方向", ["Buy", "Sell"], horizontal=True, format_func=lambda x: "🔴 買進成交" if x == "Buy" else "🟢 賣出成交")
                r_price = st.number_input("成交均價（台股 TWD / 美股與幣種 USD）", min_value=0.01, value=9.22, step=0.01)
                r_qty = st.number_input("成交數量（台股：張 / 美股：股 / 幣：顆）", min_value=0.0001, value=1.0, step=0.5)
                r_fee = st.number_input("手續費（選填，TWD 或 USD）", min_value=0.0, value=0.0, step=1.0)
                go_rec = st.form_submit_button("💾 寫入成交紀錄", type="primary", use_container_width=True)

            if go_rec:
                rec_res = service.record_trade_execution(r_sym.strip().upper(), r_act, float(r_price), float(r_qty), float(r_fee))
                if rec_res.get("status") == "updated":
                    st.session_state.pop("cached_inventory", None)
                    st.success(f"✅ 記帳完成：{rec_res}")
                    st.rerun()
                else:
                    st.error(f"❌ 失敗：{rec_res.get('message')}")

        elif sub_mode == "⚡ 委託試算":
            st.caption("輸入預計買賣條件，系統通過風控檢查後會產出下單指令卡：")
            with st.form("mobile_order_form"):
                o_sym = st.text_input("標的代號（台股如 2330、00403A；美股如 NVDA）", value="00403A")
                o_act = st.radio("買賣方向", ["Buy", "Sell"], horizontal=True, format_func=lambda x: "🔴 買進 (Buy)" if x == "Buy" else "🟢 賣出 (Sell)")
                o_price = st.number_input("委託限價（台股 TWD / 美股與幣種 USD）", min_value=0.01, value=9.22, step=0.05)
                o_qty = st.number_input("委託數量（台股：張 / 美股：股 / 幣：顆）", min_value=0.0001, value=2.0, step=1.0)
                go_ticket = st.form_submit_button("產生投資先生下單指令卡", type="primary", use_container_width=True)

            if go_ticket:
                res = service.prepare_yuanta_order_ticket(o_sym.strip().upper(), o_act, float(o_price), float(o_qty))
                if res.get("status") == "blocked_by_risk_guard":
                    st.error(f"🛑 {res.get('reason')}")
                elif res.get("status") == "error":
                    st.error(f"❌ {res.get('message')}")
                else:
                    st.success("✅ 風控檢查通過！請切換至官方 App 依下列規格下單：")
                    st.json(res["ticket"])

        else:
            st.caption("直接上傳從元大證券匯出的台股或美股庫存 CSV，一鍵覆蓋同步帳本：")
            up_csv = st.file_uploader("選擇 CSV 檔案", type=["csv"])
            if up_csv is not None:
                prev = service.portfolio.import_from_csv(up_csv.getvalue(), dry_run=True)
                if prev.get("status") == "error":
                    st.error(f"❌ {prev.get('message')}")
                else:
                    st.info(f"📋 已解析出 **{prev['count']} 檔**持股：")
                    rows = [
                        {
                            "市場": info["market"],
                            "代號": sym,
                            "數量": f"{info['quantity']} {'張' if info['market'] == 'TW' else '股'}",
                            "均價": round(info["avg_cost"], 2),
                        }
                        for sym, info in prev["holdings"].items()
                    ]
                    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

                    if st.button("✅ 確認覆蓋同步帳本", type="primary", use_container_width=True):
                        sync = service.portfolio.import_from_csv(up_csv.getvalue(), dry_run=False)
                        if sync.get("status") == "synced":
                            st.session_state.pop("cached_inventory", None)
                            st.success(f"🎉 已同步 {sync['count']} 檔持股！")
                            st.rerun()
    except Exception as e:
        st.error(f"下單/帳務操作異常：{e}")

# ---------------------------------------------------------
# 分頁 4：AI 投資顧問對話室
# ---------------------------------------------------------
with tab_ai:
    try:
        api_key = get_secret("GEMINI_API_KEY")
        if not api_key:
            st.warning("⚠️ 尚未設定 `GEMINI_API_KEY`。請在 Streamlit Cloud 的 `Settings → Secrets` 填入後重新整理頁面。")
        else:
            b1, b2 = st.columns(2)
            q_prompt = None
            if b1.button("📋 一鍵健檢全部庫存", use_container_width=True):
                q_prompt = "請查詢我目前所有台美股庫存，結合均線、KD、MACD、RSI 與基本面估值，給出具體支撐壓力與操作建議。"
            if b2.button("🧹 清除對話", use_container_width=True):
                st.session_state.messages = []
                st.rerun()

            for msg in st.session_state.messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

            u_prompt = st.chat_input("問 AI（例如：分析 00403A、分析 BTC 或試算買進 2 股 NVDA）...")
            active_q = q_prompt or u_prompt

            if active_q:
                st.session_state.messages.append({"role": "user", "content": active_q})
                with st.chat_message("user"):
                    st.markdown(active_q)

                with st.chat_message("assistant"):
                    with st.spinner("元大 AI 投顧分析中..."):
                        reply = run_gemini_advisor(
                            api_key=api_key,
                            svc=service,
                            history=st.session_state.messages[:-1],
                            user_prompt=active_q,
                        )
                        st.markdown(reply)
                st.session_state.messages.append({"role": "assistant", "content": reply})
                st.session_state.pop("cached_inventory", None)
    except Exception as e:
        st.error(f"AI 顧問模組異常：{e}")

# ---------------------------------------------------------
# 分頁 5：雲端防資料丟失備份、風控護欄、LINE 推播與安全鎖定
# ---------------------------------------------------------
with tab_sys:
    try:
        st.markdown("#### ☁️ 雲端資料防丟失狀態與一鍵備份")
        has_gh = bool(get_secret("GITHUB_TOKEN"))
        has_secret_bak = bool(get_secret("PORTFOLIO_BACKUP_JSON"))

        if has_gh:
            st.success("✅ **GitHub 自動雲端同步已啟用**：每次記帳或修改持股皆會自動寫入您的 GitHub 倉庫，重啟永不遺失。")
        elif has_secret_bak:
            st.info("ℹ️ **Secrets 備份種子已啟用**：每次重啟會自動從 `PORTFOLIO_BACKUP_JSON` 還原持股。")
        else:
            st.warning(
                "⚠️ **目前僅存於暫存容器**：Streamlit Cloud 每次更新程式重啟時會清空暫存檔案。"
                "建議複製下方「帳本備份碼」貼到 Streamlit Secrets 的 `PORTFOLIO_BACKUP_JSON`（或設定 `GITHUB_TOKEN` 自動同步），資料就永遠不會遺失！"
            )

        raw_ledger_obj = service.portfolio.load_raw_ledger()
        compact_ledger_json = json.dumps(raw_ledger_obj, ensure_ascii=False)
        pretty_ledger_json = json.dumps(raw_ledger_obj, indent=2, ensure_ascii=False)

        with st.expander("📋 手機一鍵複製備份碼 / 貼上還原（免找下載檔案）", expanded=True):
            st.caption("1️⃣ 複製下方整段文字備份（可存到 LINE Keep 或 Streamlit Secrets）：")
            st.code(compact_ledger_json, language="json")

            st.caption("2️⃣ 貼上先前複製的備份文字，一鍵還原全部庫存：")
            pasted_json = st.text_area("貼上備份 JSON", height=90, placeholder='{"holdings": {...}}', label_visibility="collapsed")
            if st.button("♻️ 立即從貼上文字還原庫存", type="primary", use_container_width=True):
                try:
                    parsed_p = json.loads(pasted_json.strip())
                    if isinstance(parsed_p, dict) and "holdings" in parsed_p:
                        service.portfolio.save_raw_ledger(parsed_p)
                        st.session_state.pop("cached_inventory", None)
                        st.success(f"✅ 已成功還原 {len(parsed_p['holdings'])} 檔持股！")
                        st.rerun()
                    else:
                        st.error("❌ 格式錯誤：內容必須包含 `holdings` 欄位。")
                except Exception as e:
                    st.error(f"❌ JSON 解析失敗：{e}")

        st.download_button(
            label="⬇️ 下載庫存帳本備份檔 (.json)",
            data=pretty_ledger_json.encode("utf-8"),
            file_name=f"yuanta_backup_{datetime.now().strftime('%Y%m%d')}.json",
            mime="application/json",
            use_container_width=True,
        )
        restore_file = st.file_uploader("從 .json 備份檔還原庫存", type=["json"], key="restore_json_uploader")
        if restore_file is not None:
            if st.button("♻️ 確認從檔案還原帳本", use_container_width=True):
                try:
                    restored_data = json.loads(restore_file.getvalue().decode("utf-8"))
                    if "holdings" in restored_data:
                        service.portfolio.save_raw_ledger(restored_data)
                        st.session_state.pop("cached_inventory", None)
                        st.success("✅ 帳本已成功還原！")
                        st.rerun()
                    else:
                        st.error("❌ JSON 格式不正確（缺少 holdings 欄位）。")
                except Exception as e:
                    st.error(f"❌ 還原失敗：{e}")

        st.divider()
        st.markdown("#### 📲 LINE 盤前自動健檢與即時測試")
        st.caption(f"內建排程器運作中（啟動於 {scheduler_state['started_at']}）：平日台股 08:15、美股開盤前 45 分鐘自動推播。")
        l1, l2 = st.columns(2)
        if l1.button("推送台股快報", use_container_width=True):
            with st.spinner("發送中..."):
                ok, msg = service.send_line_brief("TW")
            (st.success if ok else st.error)(msg)
        if l2.button("推送美股快報", use_container_width=True):
            with st.spinner("發送中..."):
                ok, msg = service.send_line_brief("US")
            (st.success if ok else st.error)(msg)

        st.divider()
        st.markdown("#### 🛡️ 風控護欄設定")
        cfg = service.risk_guard.config
        with st.form("mobile_risk_form"):
            tw_amt = st.number_input("台股單筆上限 (TWD)", min_value=1000.0, value=float(cfg.tw_max_order_amount), step=10000.0)
            tw_qty = st.number_input("台股單筆最大張數", min_value=1.0, value=float(cfg.tw_max_order_qty), step=1.0)
            tw_wl = st.text_input("台股白名單", value=",".join(cfg.tw_allowed_symbols))
            us_amt = st.number_input("美股 / 幣種單筆上限 (USD)", min_value=100.0, value=float(cfg.us_max_order_amount), step=500.0)
            us_qty = st.number_input("美股 / 幣種單筆最大數量", min_value=1.0, value=float(cfg.us_max_order_qty), step=1.0)
            us_wl = st.text_input("美股 / 幣種白名單", value=",".join(cfg.us_allowed_symbols))
            dev_pct = st.slider("價格偏離市價容許上限 (%)", 1, 10, int(cfg.max_price_deviation * 100))
            if st.form_submit_button("💾 儲存風控設定", type="primary", use_container_width=True):
                cfg.tw_max_order_amount = tw_amt
                cfg.tw_max_order_qty = tw_qty
                cfg.tw_allowed_symbols = tuple(s.strip().upper() for s in tw_wl.split(",") if s.strip())
                cfg.us_max_order_amount = us_amt
                cfg.us_max_order_qty = us_qty
                cfg.us_allowed_symbols = tuple(s.strip().upper() for s in us_wl.split(",") if s.strip())
                cfg.max_price_deviation = dev_pct / 100.0
                st.success("✅ 風控設定已更新！")

        st.divider()
        if st.button("🔒 立即鎖定 App 畫面", use_container_width=True):
            st.session_state.authenticated = False
            st.rerun()
    except Exception as e:
        st.error(f"設定分頁異常：{e}")
