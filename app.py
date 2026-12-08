"""
app.py
極簡券商級 AI 台美股＆加密貨幣看盤系統（支援手機橫向滑動 ＋ 1分K ＋ 美股全日24H即時報價）
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import streamlit as st

import core_engine as ce

# ==============================================================================
# 0. 頁面設定與「橫向滑動介面」高對比券商風格 CSS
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
    /* 1. 預留頂部安全高度，避免手機與桌面版上方畫面被 Streamlit 工具列遮擋裁切 */
    .block-container,
    [data-testid="stMainBlockContainer"] {
        padding-top: 3.3rem !important;
        padding-bottom: 2.4rem !important;
        max-width: 1400px !important;
    }
    @media (max-width: 768px) {
        .block-container,
        [data-testid="stMainBlockContainer"] {
            padding-top: 3.7rem !important;
            padding-left: 0.65rem !important;
            padding-right: 0.65rem !important;
        }
    }

    /* 2. 橫向滑動介面核心樣式：所有導覽列、KPI卡片、產業標籤、週期列皆為單排橫向滑動 */
    div[data-testid="stHorizontalBlock"]:not(:has(
        div[data-testid="stTextInput"],
        div[data-testid="stNumberInput"],
        div[data-testid="stSelectbox"],
        div[data-testid="stFileUploader"],
        div[data-testid="stPlotlyChart"],
        form
    )) {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        overflow-x: auto !important;
        overflow-y: hidden !important;
        -webkit-overflow-scrolling: touch !important;
        scroll-snap-type: x proximity !important;
        gap: 0.42rem !important;
        padding: 2px 2px 6px 2px !important;
        scrollbar-width: none !important;
    }
    div[data-testid="stHorizontalBlock"]:not(:has(
        div[data-testid="stTextInput"],
        div[data-testid="stNumberInput"],
        div[data-testid="stSelectbox"],
        div[data-testid="stFileUploader"],
        div[data-testid="stPlotlyChart"],
        form
    ))::-webkit-scrollbar {
        display: none !important;
    }
    div[data-testid="stHorizontalBlock"]:not(:has(
        div[data-testid="stTextInput"],
        div[data-testid="stNumberInput"],
        div[data-testid="stSelectbox"],
        div[data-testid="stFileUploader"],
        div[data-testid="stPlotlyChart"],
        form
    )) > div[data-testid="stColumn"],
    div[data-testid="stHorizontalBlock"]:not(:has(
        div[data-testid="stTextInput"],
        div[data-testid="stNumberInput"],
        div[data-testid="stSelectbox"],
        div[data-testid="stFileUploader"],
        div[data-testid="stPlotlyChart"],
        form
    )) > div[data-testid="column"] {
        flex: 0 0 auto !important;
        width: auto !important;
        min-width: max-content !important;
        max-width: none !important;
        scroll-snap-align: start !important;
    }

    /* 3. 頂部快搜列保持單排左右並排（輸入框自適應＋按鈕不換行） */
    div[data-testid="stHorizontalBlock"]:has(input[aria-label="快搜標的"]) {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        gap: 0.4rem !important;
    }
    div[data-testid="stHorizontalBlock"]:has(input[aria-label="快搜標的"]) > div:first-child {
        flex: 1 1 auto !important;
        min-width: 0 !important;
        width: auto !important;
    }
    div[data-testid="stHorizontalBlock"]:has(input[aria-label="快搜標的"]) > div:not(:first-child) {
        flex: 0 0 auto !important;
        width: auto !important;
        min-width: max-content !important;
    }

    /* 4. 膠囊按鈕與指標卡質感 */
    div[data-testid="stButton"] > button {
        border-radius: 999px !important;
        font-weight: 600 !important;
        padding: 0.36rem 0.88rem !important;
        transition: all 0.16s ease-in-out !important;
        white-space: nowrap !important;
    }
    div[data-testid="stButton"] > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(37, 99, 235, 0.25);
    }
    div[data-testid="stMetric"] {
        background: rgba(15, 23, 42, 0.72);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 8px 14px !important;
        min-width: 118px !important;
    }

    /* 5. 公司業務名片與 AI 診斷卡片 */
    .swipe-hint {
        font-size: 0.76rem;
        color: #94a3b8;
        margin: -2px 0 4px 2px;
    }
    .profile-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        border: 1px solid #334155;
        border-radius: 14px;
        padding: 14px 18px;
        margin-bottom: 10px;
        color: #f8fafc;
    }
    .profile-title {
        font-size: 1.15rem;
        font-weight: 800;
        color: #ffffff;
        margin-bottom: 4px;
    }
    .profile-summary {
        font-size: 0.88rem;
        color: #cbd5e1;
        line-height: 1.5;
        margin-top: 4px;
    }
    .ai-box {
        background: linear-gradient(135deg, #111827 0%, #1f2937 100%);
        border: 1px solid #374151;
        border-left: 5px solid #3b82f6;
        border-radius: 12px;
        padding: 12px 16px;
        margin-bottom: 10px;
        color: #f9fafb;
    }
    .quick-preview {
        background: #0f172a;
        border: 1px solid #2563eb;
        border-radius: 12px;
        padding: 12px 16px;
        margin: 8px 0 10px 0;
        color: #f8fafc;
    }
    .fund-chip {
        display: inline-block;
        background: rgba(59, 130, 246, 0.16);
        border: 1px solid rgba(96, 165, 250, 0.35);
        color: #bfdbfe;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 600;
        margin-right: 6px;
        margin-top: 6px;
    }
    .ext-badge {
        display: inline-block;
        background: rgba(16, 185, 129, 0.16);
        border: 1px solid rgba(52, 211, 153, 0.45);
        color: #6ee7b7;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
        margin-top: 6px;
    }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# 1. 美股全日交易 (24H 盤前/盤中/盤後/夜盤) ＋ 1分K ＋ 完整容錯引擎
# ==============================================================================

FALLBACK_US_SECTOR_STOCKS: Dict[str, List[str]] = {
    "🤖 AI晶片與半導體": ["NVDA", "AMD", "AVGO", "TSM", "MU", "QCOM", "ARM", "INTC", "ASML", "SMCI"],
    "☁️ 雲端軟體與網路巨頭": ["MSFT", "AAPL", "GOOGL", "AMZN", "META", "PLTR", "ORCL", "CRM", "NFLX", "CRWD"],
    "🚗 電動車與自駕機器人": ["TSLA", "RIVN", "NIO", "UBER", "GM", "F", "ISRG", "JOBY"],
    "🏦 金融銀行與金融科技": ["JPM", "BAC", "GS", "V", "MA", "PYPL", "SOFI", "HOOD", "BRK-B"],
    "🪙 加密貨幣概念股": ["COIN", "MSTR", "MARA", "RIOT", "CLSK", "HUT"],
    "💊 生技醫療與減肥藥": ["LLY", "NVO", "UNH", "JNJ", "PFE", "MRNA", "ABBV"],
    "🛍️ 消費零售與餐飲": ["COST", "WMT", "MCD", "SBUX", "NKE", "KO", "PEP", "DIS"],
    "⚡ 能源電力與軍工航太": ["XOM", "CVX", "OXY", "VST", "CEG", "LMT", "RTX", "BA"],
    "📊 美股熱門主題ETF": ["QQQ", "SPY", "VOO", "SOXX", "SMH", "TQQQ", "TLT", "IBIT"],
}

FALLBACK_CRYPTO_SYMBOLS = [
    "BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA",
    "AVAX", "LINK", "SUI", "TON", "DOT", "LTC", "BCH"
]

FALLBACK_KB: Dict[str, Dict[str, Any]] = {
    "2330": {"name": "台積電", "market": "TW", "sector": "半導體晶圓代工", "tags": ["晶圓代工龍頭", "AI晶片製造", "CoWoS先進封裝"], "summary": "全球最大專業晶圓代工廠，掌握先進製程與 CoWoS 封裝，為全球 AI 晶片製造核心。"},
    "2317": {"name": "鴻海", "market": "TW", "sector": "AI伺服器與電子代工", "tags": ["AI伺服器代工", "GB200供應鏈", "電動車平台"], "summary": "全球最大電子代工服務商，為 NVIDIA AI 伺服器機櫃核心供應商。"},
    "2454": {"name": "聯發科", "market": "TW", "sector": "IC設計與通訊晶片", "tags": ["IC設計龍頭", "邊緣AI晶片", "ASIC客製化"], "summary": "全球前五大 IC 設計大廠，主力涵蓋天璣手機晶片與雲端 AI ASIC。"},
    "2382": {"name": "廣達", "market": "TW", "sector": "AI伺服器與電子代工", "tags": ["AI伺服器龍頭", "雲端資料中心", "筆電代工"], "summary": "全球雲端伺服器大廠，深度綁定美系雲端巨頭 AI 伺服器訂單。"},
    "3231": {"name": "緯創", "market": "TW", "sector": "AI伺服器與電子代工", "tags": ["AI GPU基板", "伺服器代工", "企業運算"], "summary": "資訊通訊代工大廠，為 NVIDIA AI 伺服器 GPU 基板核心供應商。"},
    "2308": {"name": "台達電", "market": "TW", "sector": "電源管理與自動化", "tags": ["AI伺服器電源", "液冷散熱", "儲能微電網"], "summary": "全球交換式電源供應器龍頭，提供 AI 資料中心高瓦數電源與散熱方案。"},
    "0050": {"name": "元大台灣50", "market": "TW", "sector": "市值型指數ETF", "tags": ["台股前50大權值", "市值型ETF", "長期核心配置"], "summary": "追蹤臺灣50指數，一籃子投資台灣市值前 50 大上市公司。"},
    "0056": {"name": "元大高股息", "market": "TW", "sector": "高股息ETF", "tags": ["高股息ETF", "季配息現金流", "國民高息"], "summary": "選取預測現金股利殖利率最高之 50 檔台灣上市股票，主打穩定現金流。"},
    "00878": {"name": "國泰永續高股息", "market": "TW", "sector": "高股息ETF", "tags": ["ESG高股息", "低波動防禦", "季配息ETF"], "summary": "結合 MSCI ESG 評級與殖利率篩選成分股，金融與電子權重均衡。"},
    "00919": {"name": "群益台灣精選高息", "market": "TW", "sector": "高股息ETF", "tags": ["精準高息策略", "季配息ETF", "高現金殖利率"], "summary": "依據董事會實際宣告股利動態調整成分股，追求高股息收益。"},
    "NVDA": {"name": "NVIDIA 輝達", "market": "US", "sector": "🤖 AI晶片與半導體", "tags": ["AI GPU霸主", "CUDA生態系", "資料中心算力"], "summary": "全球 AI 加速運算領導者，憑藉 GPU 與 CUDA 軟體生態主導雲端 AI 算力。"},
    "AMD": {"name": "AMD 超微", "market": "US", "sector": "🤖 AI晶片與半導體", "tags": ["資料中心CPU", "MI300 AI加速器", "半導體設計"], "summary": "高效能運算晶片大廠，以 EPYC 伺服器處理器與 Instinct AI GPU 搶占算力市場。"},
    "AVGO": {"name": "Broadcom 博通", "market": "US", "sector": "🤖 AI晶片與半導體", "tags": ["客製化AI ASIC", "高速網通晶片", "企業軟體"], "summary": "全球網通晶片與客製化 AI ASIC 霸主，協助雲端巨頭打造專屬 AI 晶片。"},
    "TSM": {"name": "台積電 ADR", "market": "US", "sector": "🤖 AI晶片與半導體", "tags": ["晶圓代工龍頭", "AI晶片製造", "CoWoS先進封裝"], "summary": "台積電美國存託憑證（1 ADR = 5 股台股 2330），全球機構投資 AI 製造核心標的。"},
    "AAPL": {"name": "Apple 蘋果", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭", "tags": ["iPhone生態系", "端側AI裝置", "高毛利服務"], "summary": "全球消費電子與軟體服務巨頭，憑藉龐大裝置生態系打造高黏著度護城河。"},
    "MSFT": {"name": "Microsoft 微軟", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭", "tags": ["Azure雲端", "Copilot企業AI", "Office霸主"], "summary": "全球企業軟體與雲端基礎設施龍頭，透過 Azure 與 Copilot 實現企業 AI 變現。"},
    "GOOGL": {"name": "Alphabet (Google)", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭", "tags": ["搜尋與YouTube", "Gemini大模型", "GCP雲端"], "summary": "全球搜尋與影音廣告霸主，擁有自研 TPU 晶片與高速成長的雲端業務。"},
    "AMZN": {"name": "Amazon 亞馬遜", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭", "tags": ["AWS雲端龍頭", "全球電商物流", "數位廣告"], "summary": "全球最大電商與雲端服務商，AWS 與站內廣告為核心獲利引擎。"},
    "META": {"name": "Meta Platforms", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭", "tags": ["全球社群帝國", "Llama開源AI", "AI精準廣告"], "summary": "擁有逾 30 億社群用戶，透過 AI 推薦演算法大幅提升廣告變現效率。"},
    "TSLA": {"name": "Tesla 特斯拉", "market": "US", "sector": "🚗 電動車與自駕機器人", "tags": ["電動車龍頭", "FSD全自動駕駛", "人形機器人"], "summary": "全球純電動車領導品牌，結合 FSD 自動駕駛、大型儲能與 Optimus 機器人發展實體 AI。"},
    "LLY": {"name": "Eli Lilly 禮來", "market": "US", "sector": "💊 生技醫療與減肥藥", "tags": ["減肥藥GLP-1霸主", "全球市值第一藥廠", "創新製藥"], "summary": "全球市值最高製藥巨頭，憑藉 GLP-1 減重與糖尿病新藥引領醫藥高成長。"},
    "COST": {"name": "Costco 好市多", "market": "US", "sector": "🛍️ 消費零售與餐飲", "tags": ["會員制倉儲龍頭", "高續卡率護城河", "抗通膨零售"], "summary": "全球倉儲會員店霸主，超高會員續卡率與自有品牌創造極強獲利穩定性。"},
    "QQQ": {"name": "Invesco QQQ (那指100)", "market": "US", "sector": "📊 美股熱門主題ETF", "tags": ["科技權值指數ETF", "那斯達克100", "美股成長核心"], "summary": "追蹤那斯達克 100 指數，涵蓋美國前百大非金融科技龍頭。"},
    "VOO": {"name": "Vanguard S&P 500 ETF", "market": "US", "sector": "📊 美股熱門主題ETF", "tags": ["超低費用標普500", "長期存美股首選", "被動指數核心"], "summary": "追蹤標普 500 指數，以極低內扣費用率成為長期配置美股大盤首選。"},
    "BTC": {"name": "Bitcoin 比特幣", "market": "CRYPTO", "sector": "數位黃金 / Layer1 價值儲存", "tags": ["加密貨幣龍頭", "現貨ETF機構配置", "數位黃金"], "summary": "全球首個且市值最大加密貨幣，被機構視為數位黃金與抗通膨儲備資產。"},
    "ETH": {"name": "Ethereum 以太坊", "market": "CRYPTO", "sector": "智能合約 Layer1 公鏈", "tags": ["智能合約之王", "DeFi與RWA生態", "現貨ETF標的"], "summary": "全球最大智能合約區塊鏈，支撐絕大多數 DeFi 與穩定幣生態應用。"},
    "SOL": {"name": "Solana", "market": "CRYPTO", "sector": "高效能 Layer1 公鏈", "tags": ["高吞吐量公鏈", "低手續費交易", "Web3生態"], "summary": "以高速併發與極低手續費著稱的高效能 Layer1 公鏈。"},
}

FALLBACK_ALIASES: Dict[str, Tuple[str, str]] = {
    "台積電": ("2330", "TW"), "鴻海": ("2317", "TW"), "聯發科": ("2454", "TW"),
    "廣達": ("2382", "TW"), "緯創": ("3231", "TW"), "台達電": ("2308", "TW"),
    "輝達": ("NVDA", "US"), "蘋果": ("AAPL", "US"), "微軟": ("MSFT", "US"),
    "特斯拉": ("TSLA", "US"), "超微": ("AMD", "US"), "博通": ("AVGO", "US"),
    "亞馬遜": ("AMZN", "US"), "谷歌": ("GOOGL", "US"), "好市多": ("COST", "US"),
    "禮來": ("LLY", "US"), "比特幣": ("BTC", "CRYPTO"), "以太坊": ("ETH", "CRYPTO"),
    "以太幣": ("ETH", "CRYPTO"), "索拉納": ("SOL", "CRYPTO"),
}


def _get_us_session_info() -> Dict[str, Any]:
    fn = getattr(ce, "get_us_market_session_info", None)
    if callable(fn):
        return fn()
    try:
        from zoneinfo import ZoneInfo
        now_et = datetime.now(ZoneInfo("America/New_York"))
        now_tw = datetime.now(ZoneInfo("Asia/Taipei"))
    except Exception:
        now_et = datetime.now(timezone(timedelta(hours=-5)))
        now_tw = datetime.now(timezone(timedelta(hours=8)))
    wd = now_et.weekday()
    hm = now_et.hour * 60 + now_et.minute
    tw_str = now_tw.strftime("%H:%M")
    if wd == 5 or (wd == 6 and hm < 20 * 60):
        return {"session": "CLOSED", "label": "⏸️ 美股休市 (盤後價)", "short_label": "⏸️ 休市", "is_extended": True, "tw_time": tw_str}
    if 4 * 60 <= hm < 9 * 60 + 30:
        return {"session": "PRE", "label": "🌅 美股盤前 (Pre-Market)", "short_label": "🌅 盤前", "is_extended": True, "tw_time": tw_str}
    if 9 * 60 + 30 <= hm < 16 * 60:
        return {"session": "REGULAR", "label": "🔥 美股盤中 (Regular)", "short_label": "🔥 盤中", "is_extended": False, "tw_time": tw_str}
    if 16 * 60 <= hm < 20 * 60:
        return {"session": "POST", "label": "🌙 美股盤後 (After-Hours)", "short_label": "🌙 盤後", "is_extended": True, "tw_time": tw_str}
    return {"session": "OVERNIGHT", "label": "🌃 美股夜盤 (24H Overnight)", "short_label": "🌃 夜盤", "is_extended": True, "tw_time": tw_str}


def _fetch_us_extended_quote(symbol: str) -> Dict[str, Any]:
    fn = getattr(ce, "fetch_us_extended_quote", None)
    if callable(fn):
        res = fn(symbol)
        if res:
            return res
    sym = symbol.strip().upper()
    sess_info = _get_us_session_info()
    sess = sess_info["session"]
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        try:
            url = f"https://{host}/v8/finance/chart/{sym}"
            params = {"interval": "1m", "range": "1d", "includePrePost": "true"}
            r = requests.get(url, params=params, timeout=7, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code != 200:
                continue
            res = r.json().get("chart", {}).get("result")
            if not res:
                continue
            item = res[0]
            meta = item.get("meta", {})
            reg_p = float(meta.get("regularMarketPrice") or 0.0)
            prev_c = float(meta.get("chartPreviousClose") or meta.get("previousClose") or reg_p)
            pre_p = float(meta.get("preMarketPrice") or 0.0)
            post_p = float(meta.get("postMarketPrice") or 0.0)
            overnight_p = float(meta.get("overnightMarketPrice") or 0.0)
            quote = (item.get("indicators", {}).get("quote") or [{}])[0]
            closes = [float(c) for c in (quote.get("close") or []) if c is not None and float(c) > 0]
            latest_1m = closes[-1] if closes else 0.0

            if sess == "REGULAR":
                live_p = latest_1m or reg_p
            elif sess == "PRE":
                live_p = pre_p or latest_1m or reg_p
            elif sess == "POST":
                live_p = post_p or latest_1m or reg_p
            elif sess == "OVERNIGHT":
                live_p = overnight_p or post_p or latest_1m or reg_p
            else:
                live_p = post_p or overnight_p or latest_1m or reg_p

            if live_p <= 0:
                live_p = reg_p or prev_c
            if prev_c <= 0:
                prev_c = live_p
            if reg_p <= 0:
                reg_p = live_p

            day_chg = live_p - prev_c
            day_chg_pct = (day_chg / prev_c * 100.0) if prev_c > 0 else 0.0
            ext_chg = live_p - reg_p
            ext_chg_pct = (ext_chg / reg_p * 100.0) if reg_p > 0 else 0.0
            return {
                "symbol": sym,
                "price": round(live_p, 4),
                "regular_price": round(reg_p, 4),
                "prev_close": round(prev_c, 4),
                "day_chg": round(day_chg, 4),
                "day_chg_pct": round(day_chg_pct, 2),
                "ext_chg": round(ext_chg, 4),
                "ext_chg_pct": round(ext_chg_pct, 2),
                "session": sess,
                "session_label": sess_info["label"],
                "short_label": sess_info["short_label"],
                "is_extended": sess_info["is_extended"],
                "tw_time": sess_info["tw_time"],
            }
        except Exception:
            continue
    return {}


def _fetch_ohlcv_full_session(symbol: str, market: str, interval: str, period: str) -> pd.DataFrame:
    """支援 1分K (1m) 與美股全日交易 (includePrePost=true) K 線擷取"""
    s = symbol.strip().upper()
    m = market.strip().upper()
    if m == "CRYPTO" or s in FALLBACK_CRYPTO_SYMBOLS:
        tickers = [s if s.endswith("-USD") else f"{s}-USD"]
    elif m == "TW" or re.match(r"^\d{4,6}[A-Z]?$", s):
        base = s.replace(".TW", "").replace(".TWO", "")
        tickers = [f"{base}.TWO", f"{base}.TW"] if s.endswith(".TWO") else [f"{base}.TW", f"{base}.TWO"]
    else:
        tickers = [s]

    periods_to_try = [period]
    if interval == "1m":
        periods_to_try = [period, "1d", "5d"]
    seen_p = set()
    periods_to_try = [p for p in periods_to_try if not (p in seen_p or seen_p.add(p))]

    for tk in tickers:
        for per in periods_to_try:
            for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
                try:
                    url = f"https://{host}/v8/finance/chart/{tk}"
                    params = {"interval": interval, "range": per, "includePrePost": "true"}
                    r = requests.get(url, params=params, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
                    if r.status_code != 200:
                        continue
                    res = r.json().get("chart", {}).get("result")
                    if not res:
                        continue
                    item = res[0]
                    ts = item.get("timestamp") or []
                    quote = (item.get("indicators", {}).get("quote") or [{}])[0]
                    if not ts or not quote.get("close"):
                        continue
                    idx = pd.to_datetime(ts, unit="s", utc=True).tz_convert("Asia/Taipei").tz_localize(None)
                    df = pd.DataFrame({
                        "Open": quote.get("open"),
                        "High": quote.get("high"),
                        "Low": quote.get("low"),
                        "Close": quote.get("close"),
                        "Volume": quote.get("volume"),
                    }, index=idx)
                    df.dropna(subset=["Close"], inplace=True)
                    df["Open"] = df["Open"].fillna(df["Close"])
                    df["High"] = df["High"].fillna(df["Close"])
                    df["Low"] = df["Low"].fillna(df["Close"])
                    df["Volume"] = df["Volume"].fillna(0)
                    if len(df) >= 2:
                        if m == "US" and interval == "1d":
                            ext_q = _fetch_us_extended_quote(s)
                            if ext_q and ext_q.get("price", 0) > 0:
                                lp = float(ext_q["price"])
                                df.iloc[-1, df.columns.get_loc("Close")] = lp
                                if lp > float(df["High"].iloc[-1]):
                                    df.iloc[-1, df.columns.get_loc("High")] = lp
                                if lp < float(df["Low"].iloc[-1]):
                                    df.iloc[-1, df.columns.get_loc("Low")] = lp
                        return df
                except Exception:
                    continue
    return ce.fetch_ohlcv(symbol, market=market, interval=interval, period=period)


def _get_us_sector_map() -> Dict[str, List[str]]:
    sec_dict = getattr(ce, "US_SECTOR_STOCKS", None)
    return sec_dict if isinstance(sec_dict, dict) and sec_dict else FALLBACK_US_SECTOR_STOCKS


def _get_us_sector_list() -> List[str]:
    fn = getattr(ce, "get_us_sector_list", None)
    if callable(fn):
        res = fn()
        if res:
            return list(res)
    return list(_get_us_sector_map().keys())


def _resolve_symbol_query(query: str) -> Tuple[str, str]:
    fn = getattr(ce, "resolve_symbol_query", None)
    if callable(fn):
        return fn(query)
    q = query.strip()
    if not q:
        return "2330", "TW"
    if q in FALLBACK_ALIASES:
        return FALLBACK_ALIASES[q]
    for k, v in FALLBACK_ALIASES.items():
        if q in k:
            return v
    q_up = q.upper().replace("-USD", "").replace("USDT", "")
    cryptos = getattr(ce, "DEFAULT_CRYPTO_SYMBOLS", FALLBACK_CRYPTO_SYMBOLS)
    if q_up in cryptos:
        return q_up, "CRYPTO"
    if re.match(r"^\d{4,6}[A-Z]?$", q_up) or q_up.endswith(".TW") or q_up.endswith(".TWO"):
        return q_up.replace(".TW", "").replace(".TWO", ""), "TW"
    return q_up, "US"


def _get_company_profile(symbol: str, name: str = "", market: str = "AUTO", fetch_live_fundamentals: bool = True) -> Dict[str, Any]:
    fn = getattr(ce, "get_company_profile_and_tags", None)
    if callable(fn):
        return fn(symbol, name=name, market=market, fetch_live_fundamentals=fetch_live_fundamentals)
    sym = symbol.strip().upper().replace(".TW", "").replace(".TWO", "").replace("-USD", "")
    mkt = market.strip().upper()
    if mkt == "AUTO":
        _, mkt = _resolve_symbol_query(sym)
    kb = getattr(ce, "COMPANY_KNOWLEDGE_BASE", FALLBACK_KB)
    base = kb.get(sym)
    if base:
        return {
            "symbol": sym,
            "name": name or base["name"],
            "market": base["market"],
            "sector": base["sector"],
            "tags": list(base["tags"]),
            "summary": base["summary"],
            "fundamentals": {},
        }
    disp = name or sym
    sec = "加密貨幣" if mkt == "CRYPTO" else ("台股上市櫃" if mkt == "TW" else "美股上市企業")
    return {
        "symbol": sym,
        "name": disp,
        "market": mkt,
        "sector": sec,
        "tags": [sec, f"{mkt}市場標的"],
        "summary": f"{disp}（{sym}）為 {mkt} 市場掛牌標的，建議搭配量價結構與技術面指標綜合研判。",
        "fundamentals": {},
    }


def _get_peer_stocks_by_tag(tag: str) -> List[Dict[str, str]]:
    fn = getattr(ce, "get_peer_stocks_by_tag", None)
    if callable(fn):
        return fn(tag)
    clean_tag = tag.lstrip("#").strip()
    kb = getattr(ce, "COMPANY_KNOWLEDGE_BASE", FALLBACK_KB)
    peers: List[Dict[str, str]] = []
    for sym, info in kb.items():
        if clean_tag in info["sector"] or any(clean_tag in t or t in clean_tag for t in info["tags"]):
            peers.append({
                "symbol": sym,
                "name": info["name"],
                "market": info["market"],
                "sector": info["sector"],
                "tags": "｜".join(info["tags"][:3]),
            })
    return peers


def _enrich_df_with_tags(df: pd.DataFrame, default_market: str = "TW") -> pd.DataFrame:
    if df.empty or "代號" not in df.columns:
        return df
    out = df.copy()
    sectors, tag_strs = [], []
    for _, row in out.iterrows():
        prof = _get_company_profile(str(row.get("代號", "")), str(row.get("名稱", "")), str(row.get("市場", default_market)), False)
        sectors.append(prof["sector"])
        tag_strs.append("｜".join(prof["tags"][:3]))
    out["產業屬性"] = sectors
    out["業務標籤"] = tag_strs
    return out


def _compute_surge_ranking(df_market: pd.DataFrame, top_n: int = 30, market: str = "TW") -> pd.DataFrame:
    """獨立防呆盤中急拉排行演算法（完全不受舊版 core_engine 參數簽名影響）"""
    if df_market is None or df_market.empty:
        return pd.DataFrame()
    df = df_market.copy()
    if market == "US":
        for idx in df.head(35).index:
            sym = str(df.at[idx, "代號"])
            ext_q = _fetch_us_extended_quote(sym)
            if ext_q and ext_q.get("price", 0) > 0:
                lp = float(ext_q["price"])
                df.at[idx, "成交價"] = round(lp, 2)
                df.at[idx, "漲跌幅(%)"] = round(float(ext_q["day_chg_pct"]), 2)
                if "最高" in df.columns and lp > float(df.at[idx, "最高"]):
                    df.at[idx, "最高"] = round(lp, 2)
                if "最低" in df.columns and lp < float(df.at[idx, "最低"]):
                    df.at[idx, "最低"] = round(lp, 2)
                df.at[idx, "交易時段"] = ext_q.get("short_label", "")

    prev_c = df["昨收"].replace(0, np.nan).fillna(df["成交價"]) if "昨收" in df.columns else df["成交價"]
    high_p = df["最高"] if "最高" in df.columns else df["成交價"]
    low_p = df["最低"] if "最低" in df.columns else df["成交價"]
    close_p = df["成交價"]

    gain_pct = df["漲跌幅(%)"].clip(lower=-10, upper=20)
    amp_pct = ((high_p - low_p) / prev_c * 100.0).clip(lower=0, upper=25)
    hl_span = (high_p - low_p).replace(0, np.nan)
    close_pos = ((close_p - low_p) / hl_span).fillna(0.5).clip(0, 1)

    surge_score = (gain_pct * 4.5) + (amp_pct * 2.5) + (close_pos * 30.0)
    df["日內振幅(%)"] = amp_pct.round(2)
    df["近高點強度(%)"] = (close_pos * 100.0).round(1)
    df["急拉評分"] = surge_score.round(1)
    df["AI型態判讀"] = [
        "🔥 強勢鎖高噴出" if (g >= 5.0 and c >= 0.85)
        else ("⚡ 帶量急拉突破" if (g >= 2.5 and c >= 0.70)
              else ("🎯 震盪走高轉強" if g >= 1.5
                    else ("⚠️ 衝高回落留上影" if (a >= 4.0 and c < 0.45) else "📈 溫和墊高")))
        for g, a, c in zip(gain_pct, amp_pct, close_pos)
    ]
    df = df[df["漲跌幅(%)"] > 0].sort_values("急拉評分", ascending=False).head(top_n).reset_index(drop=True)
    df = _enrich_df_with_tags(df, default_market=market)
    df.index = df.index + 1
    return df


def _fetch_quote_batch_realtime(records: List[Dict[str, Any]], usd_twd: float) -> pd.DataFrame:
    """帳務即時估值：美股自動套用全日交易 (24H 盤前/盤中/盤後/夜盤) 最新報價"""
    df = ce.fetch_quote_batch(records, usd_twd)
    if df.empty:
        return df
    df = df.copy()
    if "報價時段" not in df.columns:
        df["報價時段"] = "🇹🇼 台股"
    for idx, row in df.iterrows():
        mkt = str(row.get("市場", "TW")).upper()
        sym = str(row.get("代號", ""))
        if mkt == "US":
            ext_q = _fetch_us_extended_quote(sym)
            if ext_q and ext_q.get("price", 0) > 0:
                lp = float(ext_q["price"])
                shares = float(row.get("股數", 0))
                avg_cost = float(row.get("成本均價", 0))
                mkt_val = lp * shares
                pnl = (lp - avg_cost) * shares
                roi = ((lp - avg_cost) / avg_cost * 100.0) if avg_cost > 0 else 0.0
                df.at[idx, "現價"] = round(lp, 4)
                df.at[idx, "日漲跌(%)"] = round(float(ext_q["day_chg_pct"]), 2)
                df.at[idx, "原幣市值"] = round(mkt_val, 2)
                df.at[idx, "原幣損益"] = round(pnl, 2)
                df.at[idx, "台幣市值(TWD)"] = round(mkt_val * usd_twd, 0)
                df.at[idx, "台幣損益(TWD)"] = round(pnl * usd_twd, 0)
                df.at[idx, "報酬率(%)"] = round(roi, 2)
                df.at[idx, "報價時段"] = ext_q.get("short_label", "🇺🇸 美股")
        elif mkt == "CRYPTO":
            df.at[idx, "報價時段"] = "🌐 24H加密"
    if "產業屬性" not in df.columns:
        df = _enrich_df_with_tags(df, "TW")
    return df


def _ai_analyze_portfolio(val_df: pd.DataFrame, usd_twd: float) -> Dict[str, Any]:
    fn = getattr(ce, "ai_analyze_portfolio", None)
    if callable(fn):
        return fn(val_df, usd_twd)
    if val_df.empty:
        return {}
    df = val_df.copy()
    if "產業屬性" not in df.columns:
        df = _enrich_df_with_tags(df, "TW")
    total_twd = float(df["台幣市值(TWD)"].sum()) if "台幣市值(TWD)" in df.columns else 0.0
    if total_twd <= 0:
        return {}
    df["權重(%)"] = (df["台幣市值(TWD)"] / total_twd * 100.0).round(1)
    max_h = df.sort_values("台幣市值(TWD)", ascending=False).iloc[0]
    sec_grp = df.groupby("產業屬性", as_index=False)["台幣市值(TWD)"].sum().sort_values("台幣市值(TWD)", ascending=False)
    sec_grp["佔比(%)"] = (sec_grp["台幣市值(TWD)"] / total_twd * 100.0).round(1)
    top_sec = sec_grp.iloc[0]
    health_score = 84 - (15 if float(max_h["權重(%)"]) > 45 else 0) - (12 if float(top_sec["佔比(%)"]) > 60 and len(df) >= 2 else 0)
    insights = [
        f"📌 **最大持股**：**{max_h['名稱']} ({max_h['代號']})** 佔總資產 **{max_h['權重(%)']}%**。",
        f"🏭 **主力產業**：**{top_sec['產業屬性']}** 佔比 **{top_sec['佔比(%)']}%**。",
        f"💱 **參考匯率**：USD/TWD **{usd_twd:.2f}**。",
    ]
    return {"health_score": max(30, health_score), "insights": insights, "sector_df": sec_grp}


def _fetch_us_sector_screener(sector_name: str) -> pd.DataFrame:
    sec_map = _get_us_sector_map()
    if sector_name == "🌐 全部美股賽道":
        symbols = []
        for lst in sec_map.values():
            for s in lst:
                if s not in symbols:
                    symbols.append(s)
        symbols = symbols[:35]
    else:
        symbols = sec_map.get(sector_name, sec_map["🤖 AI晶片與半導體"])

    rows: List[Dict[str, Any]] = []
    for sym in symbols:
        sub = _fetch_ohlcv_full_session(sym, market="US", interval="1d", period="2mo")
        if sub is None or len(sub) < 2:
            continue
        ext_q = _fetch_us_extended_quote(sym)
        close = sub["Close"].astype(float)
        vol = sub["Volume"].fillna(0).astype(float)
        cur_p = float(ext_q["price"]) if (ext_q and ext_q.get("price", 0) > 0) else float(close.iloc[-1])
        prev_p = float(ext_q["prev_close"]) if (ext_q and ext_q.get("prev_close", 0) > 0) else float(close.iloc[-2])
        day_chg = float(ext_q["day_chg_pct"]) if ext_q else (((cur_p - prev_p) / prev_p * 100.0) if prev_p > 0 else 0.0)
        p_5d = float(close.iloc[-6]) if len(close) >= 6 else float(close.iloc[0])
        mom_5d = ((cur_p - p_5d) / p_5d * 100.0) if p_5d > 0 else 0.0
        ma20 = float(close.tail(20).mean())
        ma20_bias = ((cur_p - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0
        vol_ma5 = float(vol.tail(6).iloc[:-1].mean()) if len(vol) >= 6 else float(vol.mean())
        vol_ratio = (float(vol.iloc[-1]) / vol_ma5) if vol_ma5 > 0 else 1.0

        score = 50.0 + float(np.clip(day_chg * 3.5, -18, 20)) + float(np.clip(mom_5d * 1.8, -16, 18)) + (12.0 if ma20_bias > 0 else -10.0)
        if day_chg > 0.5 and vol_ratio >= 1.25:
            score += 10.0
        ai_score = int(np.clip(round(score), 8, 98))
        ai_tag = "🔥 強勢領漲" if ai_score >= 76 else ("⚡ 動能偏多" if ai_score >= 62 else ("💎 跌深反彈" if mom_5d <= -4 and day_chg > 0 else "⚖️ 震盪整理"))
        prof = _get_company_profile(sym, sym, "US", False)
        rows.append({
            "代號": sym,
            "名稱": prof["name"],
            "產業類別": prof["sector"],
            "業務標籤": "｜".join(prof["tags"][:3]),
            "現價(USD)": round(cur_p, 2),
            "漲跌幅(%)": round(day_chg, 2),
            "交易時段": ext_q.get("short_label", "🇺🇸 美股") if ext_q else "🇺🇸 美股",
            "5日動能(%)": round(mom_5d, 2),
            "月線乖離(%)": round(ma20_bias, 2),
            "量比": round(vol_ratio, 2),
            "AI強弱評分": ai_score,
            "AI選股判讀": ai_tag,
        })
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows).sort_values("AI強弱評分", ascending=False).reset_index(drop=True)
    out.index = out.index + 1
    return out


def _ai_analyze_stock(df: pd.DataFrame, symbol: str, market: str, pv_info: Dict[str, Any], tr_info: Dict[str, Any], prof: Dict[str, Any]) -> Dict[str, Any]:
    fn = getattr(ce, "ai_analyze_stock", None)
    if callable(fn):
        return fn(df, symbol, market, pv_info, tr_info, prof)
    last = df.iloc[-1]
    close = float(last["Close"])
    ma20 = float(last["MA20"]) if "MA20" in last and pd.notna(last["MA20"]) else close
    rsi = float(last["RSI14"]) if "RSI14" in last and pd.notna(last["RSI14"]) else 50.0
    k_v = float(last["K"]) if "K" in last and pd.notna(last["K"]) else 50.0
    d_v = float(last["D"]) if "D" in last and pd.notna(last["D"]) else 50.0
    poc = float(pv_info.get("poc", close))
    trend_score = 72 if close >= ma20 else 38
    osc_score = 68 if k_v >= d_v else 42
    vol_score = 70 if close >= poc else 45
    total = int(round(trend_score * 0.4 + osc_score * 0.3 + vol_score * 0.3))
    sup = round(min(ma20, poc, close * 0.96), 2)
    res = round(max(float(df["High"].tail(20).max()), close * 1.04), 2)
    rr = round(max(res - close, 0.01) / max(close - sup, 0.01), 2)
    return {
        "total_score": total,
        "trend_score": trend_score,
        "osc_score": osc_score,
        "vol_score": vol_score,
        "signal_label": "📈 震盪偏多" if total >= 60 else ("⚖️ 中立觀望" if total >= 45 else "⚠️ 偏空轉弱"),
        "signal_color": "#f97316" if total >= 60 else ("#eab308" if total >= 45 else "#22c55e"),
        "action_advice": "建議沿月線（MA20）與籌碼密集區（POC）觀察支撐力道，分批操作不追高。",
        "support_price": sup,
        "resistance_price": res,
        "rr_ratio": rr,
        "vol_ratio": 1.0,
        "rsi": round(rsi, 1),
        "k": round(k_v, 1),
        "d": round(d_v, 1),
        "bullets": [
            f"均線位階：現價 {close:,.2f}，月線 MA20 為 {ma20:,.2f}。",
            f"籌碼核心：POC 成交密集區位於 {poc:,.2f}。",
            f"動能指標：RSI(14) = {rsi:.1f}，KD = ({k_v:.1f}, {d_v:.1f})。",
        ],
    }


def _scan_15m_5m_slope(symbols: List[str], market: str = "TW") -> pd.DataFrame:
    rows = []
    for sym in symbols[:12]:
        df5 = _fetch_ohlcv_full_session(sym, market=market, interval="5m", period="1d")
        if df5.empty or len(df5) < 4:
            continue
        last3 = df5.iloc[-3:]
        p0, p1 = float(last3["Open"].iloc[0]), float(last3["Close"].iloc[-1])
        slope = ((p1 - p0) / p0 * 100.0) if p0 > 0 else 0.0
        prof = _get_company_profile(sym, sym, market, False)
        rows.append({
            "代號": sym,
            "名稱": prof["name"],
            "最新現價": round(p1, 2),
            "15分鐘漲幅斜率(%)": round(slope, 2),
            "AI短線判斷": "🔥 急拉噴出" if slope >= 1.2 else ("⚡ 溫和墊高" if slope > 0.3 else "⚖️ 橫盤整理"),
        })
    return pd.DataFrame(rows).sort_values("15分鐘漲幅斜率(%)", ascending=False).reset_index(drop=True) if rows else pd.DataFrame()


# ==============================================================================
# 2. Session State 初始化與導覽回呼函數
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
    sectors = _get_us_sector_list()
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
        default_cryptos = getattr(ce, "DEFAULT_CRYPTO_SYMBOLS", FALLBACK_CRYPTO_SYMBOLS)
        st.session_state.crypto_list = list(default_cryptos)
    if "sync_notice" not in st.session_state:
        st.session_state.sync_notice = ""


_init_state()


def _nav_to_tab(tab_id: str, portfolio_filter: Optional[str] = None) -> None:
    st.session_state.active_tab = tab_id
    if portfolio_filter is not None:
        st.session_state.portfolio_filter = portfolio_filter


def _nav_to_chart(symbol: str, market: str = "AUTO") -> None:
    sym_c, mkt_c = _resolve_symbol_query(symbol) if market == "AUTO" else (symbol.strip().upper(), market.strip().upper())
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
        sym, mkt = _resolve_symbol_query(q)
        _nav_to_chart(sym, mkt)


def _persist_ledger() -> None:
    gh_token = st.secrets.get("GITHUB_TOKEN", "") if hasattr(st, "secrets") else ""
    gh_repo = st.secrets.get("GITHUB_REPO", "yuhshinhsieh-cloud/-stock") if hasattr(st, "secrets") else "yuhshinhsieh-cloud/-stock"
    _, msg = ce.save_ledger(st.session_state.ledger, github_token=gh_token or None, github_repo=gh_repo)
    st.session_state.sync_notice = msg


# ==============================================================================
# 3. 快取資料擷取函數
# ==============================================================================

@st.cache_data(ttl=300, show_spinner=False)
def cached_usd_twd() -> float:
    return ce.get_usd_twd_rate()


@st.cache_data(ttl=30, show_spinner=False)
def cached_valuation(ledger_json: str, usd_twd: float) -> pd.DataFrame:
    records = json.loads(ledger_json)
    if not records:
        return pd.DataFrame()
    return _fetch_quote_batch_realtime(records, usd_twd)


@st.cache_data(ttl=45, show_spinner=False)
def cached_us_sector(sector_name: str) -> pd.DataFrame:
    return _fetch_us_sector_screener(sector_name)


@st.cache_data(ttl=60, show_spinner=False)
def cached_tw_market() -> pd.DataFrame:
    return ce.fetch_tw_market_all()


@st.cache_data(ttl=45, show_spinner=False)
def cached_us_market() -> pd.DataFrame:
    return ce.fetch_us_market_all()


@st.cache_data(ttl=10, show_spinner=False)
def cached_crypto(symbols_tuple: tuple, usd_twd: float) -> pd.DataFrame:
    df = ce.fetch_crypto_quotes(list(symbols_tuple), usd_twd)
    if not df.empty and "產業屬性" not in df.columns:
        df = _enrich_df_with_tags(df, "CRYPTO")
    return df


@st.cache_data(ttl=20, show_spinner=False)
def cached_ohlcv(symbol: str, market: str, interval: str, period: str) -> pd.DataFrame:
    return _fetch_ohlcv_full_session(symbol, market=market, interval=interval, period=period)


@st.cache_data(ttl=15, show_spinner=False)
def cached_us_ext_quote(symbol: str) -> Dict[str, Any]:
    return _fetch_us_extended_quote(symbol)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_profile(symbol: str, name: str, market: str) -> Dict[str, Any]:
    return _get_company_profile(symbol, name=name, market=market, fetch_live_fundamentals=True)


# ==============================================================================
# 4. 通用互動元件：可點選表格 + 單擊快速檢視卡片
# ==============================================================================

def _safe_selectable_dataframe(df: pd.DataFrame, key: str, height: int = 420) -> Optional[int]:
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
    prof = _get_company_profile(symbol, name=name, market=market, fetch_live_fundamentals=False)
    st.markdown(
        f"""
        <div class="quick-preview">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                <span style="font-size:1.02rem; font-weight:800; color:#ffffff;">
                    ⚡ {prof['name']} ({prof['symbol']}) · {prof['sector']}
                </span>
                <span style="font-size:0.84rem; color:#93c5fd; font-weight:700;">{extra_badge}</span>
            </div>
            <div style="font-size:0.85rem; color:#cbd5e1; margin-top:4px;">{prof['summary']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    btn_cols = st.columns(2 + min(3, len(prof["tags"])))
    with btn_cols[0]:
        st.button(
            "📈 進入 AI 看盤",
            key=f"{key_prefix}_go_{symbol}_{market}",
            type="primary",
            on_click=_nav_to_chart,
            args=(symbol, market),
        )
    with btn_cols[1]:
        in_wl = _is_in_watchlist(symbol, market)
        st.button(
            "⭐ 已在自選" if in_wl else "☆ 加入自選",
            key=f"{key_prefix}_wl_{symbol}_{market}",
            on_click=_toggle_watchlist,
            args=(symbol, market, prof["name"]),
        )
    for i, tg in enumerate(prof["tags"][:3]):
        with btn_cols[2 + i]:
            st.button(
                f"#{tg}",
                key=f"{key_prefix}_tg_{symbol}_{i}",
                on_click=lambda s=symbol, m=market, t=tg: (_nav_to_chart(s, m), _toggle_tag_panel(t)),
            )


# ==============================================================================
# 5. 頂部標題 ＋ 單排快搜列 ＋ 橫向滑動 KPI 卡片列 ＋ 橫向滑動主導覽列
# ==============================================================================

usd_twd = cached_usd_twd()
us_sess = _get_us_session_info()
ledger_json = json.dumps(st.session_state.ledger, ensure_ascii=False, sort_keys=True)
val_df = cached_valuation(ledger_json, usd_twd) if st.session_state.ledger else pd.DataFrame()

st.markdown(
    f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
        <span style="font-size:1.15rem; font-weight:800;">📈 AI 智能看盤與美股選股</span>
        <span style="font-size:0.75rem; color:#94a3b8;">USD/TWD {usd_twd:.2f} · {us_sess['short_label']}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

# 單排快搜列（輸入框＋看盤＋更新並排不換行）
s_col1, s_col2, s_col3 = st.columns([4.2, 1.1, 0.8])
with s_col1:
    st.text_input(
        "快搜標的",
        key="global_search_input",
        placeholder="🔍 輸入台積電 / 輝達 / NVDA / BTC...",
        label_visibility="collapsed",
    )
with s_col2:
    st.button("🚀 看盤", type="primary", on_click=_handle_global_search)
with s_col3:
    if st.button("🔄"):
        st.cache_data.clear()
        st.rerun()

# 橫向滑動 4 大資產 KPI 卡片列（手指左右滑動＋點擊跳轉）
total_twd = float(val_df["台幣市值(TWD)"].sum()) if not val_df.empty else 0.0
total_pnl_twd = float(val_df["台幣損益(TWD)"].sum()) if not val_df.empty else 0.0
total_cost_twd = max(total_twd - total_pnl_twd, 0.0)
total_roi = (total_pnl_twd / total_cost_twd * 100.0) if total_cost_twd > 0 else 0.0
tw_val_twd = float(val_df[val_df["市場"] == "TW"]["台幣市值(TWD)"].sum()) if not val_df.empty else 0.0
usd_val_orig = float(val_df[val_df["幣別"] == "USD"]["原幣市值"].sum()) if not val_df.empty else 0.0

k1, k2, k3, k4 = st.columns(4)
with k1:
    st.button(
        f"💰 總資產 NT${total_twd:,.0f}",
        key="kpi_total_btn",
        on_click=_nav_to_tab,
        args=("portfolio", "ALL"),
    )
with k2:
    pnl_icon = "🔴" if total_pnl_twd >= 0 else "🟢"
    st.button(
        f"{pnl_icon} 損益 {total_pnl_twd:+,.0f} ({total_roi:+.1f}%)",
        key="kpi_pnl_btn",
        on_click=_nav_to_tab,
        args=("portfolio", "PNL"),
    )
with k3:
    st.button(
        f"🇹🇼 台股 NT${tw_val_twd:,.0f}",
        key="kpi_tw_btn",
        on_click=_nav_to_tab,
        args=("portfolio", "TW"),
    )
with k4:
    st.button(
        f"🇺🇸 海外/加密 ${usd_val_orig:,.1f}",
        key="kpi_us_btn",
        on_click=_nav_to_tab,
        args=("portfolio", "OVERSEAS"),
    )

# 橫向滑動 6 大主導覽標籤列
nav_cols = st.columns(len(NAV_TABS))
for col, (label, tab_id) in zip(nav_cols, NAV_TABS):
    with col:
        st.button(
            label,
            key=f"nav_{tab_id}",
            type="primary" if st.session_state.active_tab == tab_id else "secondary",
            on_click=_nav_to_tab,
            args=(tab_id,),
        )

st.markdown('<div class="swipe-hint">⇄ 上方卡片與功能列支援左右滑動切換</div>', unsafe_allow_html=True)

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
                on_click=_nav_to_tab,
                args=("portfolio", fid),
            )
    with f_cols[-1]:
        st.button(
            "🇺🇸 去美股選股 →",
            key="pf_go_us_screener",
            on_click=_nav_to_tab,
            args=("us_screener",),
        )

    if val_df.empty:
        st.info("目前尚無庫存紀錄！請展開下方「➕ 匯入／新增持股」建立您的投資組合，或直接滑動上方「🇺🇸 美股選股」與「📈 AI看盤」探索市場。")
    else:
        health = _ai_analyze_portfolio(val_df, usd_twd)
        if health:
            with st.expander(f"🩺 AI 投資組合健檢｜健康評分 {health['health_score']} / 100", expanded=True):
                hc1, hc2 = st.columns([1.65, 1.35])
                with hc1:
                    for item in health["insights"]:
                        st.markdown(f"- {item}")
                    st.caption("🏷️ 左右滑動點擊您持有的產業標籤：")
                    sec_list = health["sector_df"]["產業屬性"].tolist()[:6]
                    scols = st.columns(max(1, len(sec_list)))
                    us_sec_map = _get_us_sector_map()
                    for i, sec_name in enumerate(sec_list):
                        with scols[i]:
                            if sec_name in us_sec_map:
                                st.button(
                                    f"#{sec_name}",
                                    key=f"pf_sec_us_{i}",
                                    on_click=_nav_to_us_sector,
                                    args=(sec_name,),
                                )
                            else:
                                sub_rows = val_df[val_df["產業屬性"] == sec_name] if "產業屬性" in val_df.columns else val_df
                                first_sym = str(sub_rows["代號"].iloc[0])
                                first_mkt = str(sub_rows["市場"].iloc[0])
                                st.button(
                                    f"#{sec_name}",
                                    key=f"pf_sec_tw_{i}",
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
                        height=200,
                        margin=dict(l=8, r=8, t=8, b=8),
                        showlegend=False,
                        paper_bgcolor="rgba(0,0,0,0)",
                    )
                    st.plotly_chart(fig_pie, use_container_width=True, config={"displayModeBar": False})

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
        show_cols = [c for c in [
            "代號", "名稱", "現價", "報酬率(%)", "台幣損益(TWD)", "台幣市值(TWD)",
            "日漲跌(%)", "報價時段", "股數", "成本均價", "市場", "產業屬性", "業務標籤"
        ] if c in disp_df.columns]
        st.caption(f"💡 美股已自動貼合「{us_sess['label']}」即時更新；點擊任一列可跳轉「📈 AI看盤」")
        sel_idx = _safe_selectable_dataframe(disp_df[show_cols], key="pf_table_sel", height=360)
        if sel_idx is not None and sel_idx < len(disp_df):
            row = disp_df.iloc[sel_idx]
            _render_quick_inspect_bar(
                symbol=str(row["代號"]),
                name=str(row["名稱"]),
                market=str(row["市場"]),
                extra_badge=f"報酬率 {row['報酬率(%)']:+.2f}% ｜ 現價 {row['現價']} ({row.get('報價時段', '')})",
                key_prefix="pf_qi",
            )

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
                        sym_r, mkt_r = _resolve_symbol_query(in_sym) if in_mkt == "AUTO" else (in_sym.strip().upper(), in_mkt)
                        new_rec = {
                            "symbol": sym_r,
                            "name": in_name.strip(),
                            "market": mkt_r,
                            "shares": in_shares,
                            "avg_cost": in_cost,
                            "currency": "TWD" if mkt_r == "TW" else "USD",
                        }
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
# 頁面 2：📈 AI 看盤（1分K~週K ＋ 美股全日24H即時報價 ＋ 橫向滑動自選列）
# ==============================================================================

elif st.session_state.active_tab == "chart":
    cur_sym = st.session_state.chart_symbol
    cur_mkt = st.session_state.chart_market

    quick_items: List[tuple] = []
    seen_q = set()
    for s, m, n in st.session_state.watchlist:
        if (s, m) not in seen_q:
            quick_items.append((s, m, f"⭐ {n}"))
            seen_q.add((s, m))
    for r in st.session_state.ledger[:10]:
        key_pair = (r["symbol"], r["market"])
        if key_pair not in seen_q:
            quick_items.append((r["symbol"], r["market"], f"💼 {r.get('name', r['symbol'])}"))
            seen_q.add(key_pair)

    if quick_items:
        qcols = st.columns(len(quick_items))
        for col, (s, m, lbl) in zip(qcols, quick_items):
            with col:
                st.button(
                    lbl,
                    key=f"qsw_{s}_{m}",
                    type="primary" if (s == cur_sym and m == cur_mkt) else "secondary",
                    on_click=_nav_to_chart,
                    args=(s, m),
                )

    # K 線週期新增「1分」(1分K)
    tf_map = {
        "1分": ("1m", "2d"),
        "5分": ("5m", "5d"),
        "15分": ("15m", "5d"),
        "60分": ("60m", "1mo"),
        "日K": ("1d", "6mo"),
        "週K": ("1wk", "2y"),
    }
    iv, per = tf_map.get(st.session_state.chart_tf, ("1d", "6mo"))

    with st.spinner(f"載入 {cur_sym} 全日即時資料與 AI 分析..."):
        prof = cached_profile(cur_sym, "", cur_mkt)
        df_raw = cached_ohlcv(cur_sym, cur_mkt, interval=iv, period=per)
        us_ext = cached_us_ext_quote(cur_sym) if cur_mkt == "US" else {}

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

    tag_list = prof.get("tags", [])[:4]
    us_sec_map = _get_us_sector_map()
    has_us_sec_btn = cur_mkt == "US" and prof["sector"] in us_sec_map
    tcols = st.columns(1 + len(tag_list) + (1 if has_us_sec_btn else 0))
    with tcols[0]:
        in_wl = _is_in_watchlist(cur_sym, cur_mkt)
        st.button(
            "⭐ 移除自選" if in_wl else "☆ 加入自選",
            key="chart_wl_toggle",
            on_click=_toggle_watchlist,
            args=(cur_sym, cur_mkt, prof["name"]),
        )
    for i, tg in enumerate(tag_list):
        with tcols[1 + i]:
            st.button(
                f"#{tg}",
                key=f"chart_tag_{i}",
                type="primary" if st.session_state.active_tag_filter == tg else "secondary",
                on_click=_toggle_tag_panel,
                args=(tg,),
            )
    if has_us_sec_btn:
        with tcols[-1]:
            st.button(
                "🇺🇸 看同產業選股",
                key="chart_go_us_sec",
                on_click=_nav_to_us_sector,
                args=(prof["sector"],),
            )

    if st.session_state.active_tag_filter:
        active_tg = st.session_state.active_tag_filter
        peers = _get_peer_stocks_by_tag(active_tg)
        with st.container(border=True):
            pc_h1, pc_h2 = st.columns([4.5, 1.0])
            pc_h1.markdown(f"**🏷️ 與 `#{active_tg}` 同業務概念股（左右滑動點擊切換）：**")
            pc_h2.button("✖ 關閉", key="close_peer_panel", on_click=_toggle_tag_panel, args=(active_tg,))
            if peers:
                peer_show = peers[:12]
                pcols = st.columns(len(peer_show))
                for idx, p in enumerate(peer_show):
                    with pcols[idx]:
                        st.button(
                            f"{p['name']} ({p['symbol']})",
                            key=f"peer_btn_{p['symbol']}_{idx}",
                            on_click=_nav_to_chart,
                            args=(p["symbol"], p["market"]),
                        )
            else:
                st.caption("目前知識庫中暫無其他相同標籤標的。")

    if df_raw.empty or len(df_raw) < 5:
        st.error(f"無法取得 {cur_sym} ({cur_mkt}) 的 {st.session_state.chart_tf} 資料，請嘗試切換其他週期。")
    else:
        df_ind = ce.compute_indicators(df_raw)
        pv_info = ce.compute_price_volume_levels(df_ind)
        tr_info = ce.compute_trendlines_and_fib(df_ind)
        ai_res = _ai_analyze_stock(df_ind, cur_sym, cur_mkt, pv_info, tr_info, prof)

        last_p = float(us_ext["price"]) if (cur_mkt == "US" and us_ext.get("price", 0) > 0) else float(df_ind["Close"].iloc[-1])
        if cur_mkt == "US" and us_ext.get("prev_close", 0) > 0:
            prev_p = float(us_ext["prev_close"])
        else:
            prev_p = float(df_ind["Close"].iloc[-2]) if len(df_ind) >= 2 else last_p
        chg = last_p - prev_p
        chg_pct = (chg / prev_p * 100.0) if prev_p > 0 else 0.0

        ext_html = ""
        if cur_mkt == "US" and us_ext:
            reg_p = float(us_ext.get("regular_price", last_p))
            ext_pct = float(us_ext.get("ext_chg_pct", 0.0))
            ext_html = (
                f'<div><span class="ext-badge">{us_ext.get("session_label", "")} · '
                f'盤中收盤 ${reg_p:,.2f}（盤後/夜盤 {ext_pct:+.2f}%）· 台灣時間 {us_ext.get("tw_time", "")}</span></div>'
            )

        st.markdown(
            f"""
            <div class="ai-box" style="border-left-color:{ai_res['signal_color']};">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                    <div>
                        <span style="font-size:1.3rem; font-weight:800;">{last_p:,.2f}</span>
                        <span style="font-size:0.96rem; font-weight:700; margin-left:8px; color:{'#f87171' if chg >= 0 else '#4ade80'};">
                            {chg:+,.2f} ({chg_pct:+.2f}%)
                        </span>
                    </div>
                    <div>
                        <span style="background:{ai_res['signal_color']}; color:#fff; padding:4px 12px; border-radius:999px; font-weight:800; font-size:0.86rem;">
                            AI 評分 {ai_res['total_score']}/100 · {ai_res['signal_label']}
                        </span>
                    </div>
                </div>
                {ext_html}
                <div style="margin-top:8px; font-size:0.88rem; color:#e2e8f0;">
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

        with st.expander("📋 查看 AI 逐項關鍵診斷（技術面＋量價結構）", expanded=False):
            for b in ai_res["bullets"]:
                st.markdown(f"- {b}")

        tf_cols = st.columns(len(tf_map) + 1)
        for col, tf_lbl in zip(tf_cols[:-1], tf_map.keys()):
            with col:
                st.button(
                    tf_lbl,
                    key=f"tf_btn_{tf_lbl}",
                    type="primary" if st.session_state.chart_tf == tf_lbl else "secondary",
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

        # 盤中分時圖 (1分/5分/15分/60分) 使用連續交易時段類別軸，消除休市空白斷層
        is_intraday = iv in ("1m", "5m", "15m", "60m")
        if is_intraday and cur_mkt != "CRYPTO":
            x_vals = df_ind.index.strftime("%m/%d %H:%M")
        else:
            x_vals = df_ind.index

        fig = make_subplots(
            rows=3, cols=1,
            shared_xaxes=True,
            vertical_spacing=0.03,
            row_heights=[0.60, 0.18, 0.22],
        )

        fig.add_trace(
            go.Candlestick(
                x=x_vals,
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
                if f"MA{w}" in df_ind.columns:
                    fig.add_trace(
                        go.Scatter(x=x_vals, y=df_ind[f"MA{w}"], name=f"MA{w}", line=dict(width=1.4, color=clr)),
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
        if show_vwap and "VWAP" in df_ind.columns:
            fig.add_trace(
                go.Scatter(x=x_vals, y=df_ind["VWAP"], name="VWAP", line=dict(width=1.4, dash="dash", color="#fb7185")),
                row=1, col=1,
            )
        if show_bb and "BB_UPPER" in df_ind.columns:
            fig.add_trace(go.Scatter(x=x_vals, y=df_ind["BB_UPPER"], name="BB上軌", line=dict(width=1, color="#94a3b8")), row=1, col=1)
            fig.add_trace(go.Scatter(x=x_vals, y=df_ind["BB_LOWER"], name="BB下軌", line=dict(width=1, color="#94a3b8"), fill="tonexty", fillcolor="rgba(148,163,184,0.08)"), row=1, col=1)
        if show_trend:
            fig.add_trace(go.Scatter(x=x_vals, y=tr_info["res_line"], name="壓力趨勢線", line=dict(width=1.2, dash="dash", color="#f87171")), row=1, col=1)
            fig.add_trace(go.Scatter(x=x_vals, y=tr_info["sup_line"], name="支撐趨勢線", line=dict(width=1.2, dash="dash", color="#4ade80")), row=1, col=1)
        if show_fib:
            for flbl, fval in tr_info["fib"].items():
                if any(k in flbl for k in ("0.382", "0.500", "0.618")):
                    fig.add_hline(y=fval, line_dash="dashdot", line_color="#a78bfa", annotation_text=f"{flbl}: {fval:,.2f}", row=1, col=1)

        vol_colors = ["#ef4444" if c >= o else "#22c55e" for c, o in zip(df_ind["Close"], df_ind["Open"])]
        fig.add_trace(go.Bar(x=x_vals, y=df_ind["Volume"], name="成交量", marker_color=vol_colors, opacity=0.75), row=2, col=1)

        if sub_ind == "MACD":
            hist_colors = ["#ef4444" if v >= 0 else "#22c55e" for v in df_ind["MACD_HIST"]]
            fig.add_trace(go.Bar(x=x_vals, y=df_ind["MACD_HIST"], name="MACD柱", marker_color=hist_colors), row=3, col=1)
            fig.add_trace(go.Scatter(x=x_vals, y=df_ind["MACD"], name="DIF", line=dict(width=1.3, color="#38bdf8")), row=3, col=1)
            fig.add_trace(go.Scatter(x=x_vals, y=df_ind["MACD_SIGNAL"], name="MACD", line=dict(width=1.3, color="#facc15")), row=3, col=1)
        elif sub_ind == "KD":
            fig.add_trace(go.Scatter(x=x_vals, y=df_ind["K"], name="K(9)", line=dict(width=1.4, color="#38bdf8")), row=3, col=1)
            fig.add_trace(go.Scatter(x=x_vals, y=df_ind["D"], name="D(9)", line=dict(width=1.4, color="#facc15")), row=3, col=1)
            fig.add_hline(y=80, line_dash="dot", line_color="#ef4444", row=3, col=1)
            fig.add_hline(y=20, line_dash="dot", line_color="#22c55e", row=3, col=1)
        else:
            fig.add_trace(go.Scatter(x=x_vals, y=df_ind["RSI14"], name="RSI(14)", line=dict(width=1.5, color="#c084fc")), row=3, col=1)
            fig.add_hline(y=70, line_dash="dot", line_color="#ef4444", row=3, col=1)
            fig.add_hline(y=30, line_dash="dot", line_color="#22c55e", row=3, col=1)

        fig.update_layout(
            height=540,
            margin=dict(l=6, r=6, t=10, b=8),
            xaxis_rangeslider_visible=False,
            legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
            template="plotly_dark",
            dragmode="pan",
        )
        if is_intraday and cur_mkt != "CRYPTO":
            fig.update_xaxes(type="category", nticks=7)
        elif iv == "1d" and cur_mkt != "CRYPTO":
            fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "scrollZoom": False})


# ==============================================================================
# 頁面 3：🇺🇸 美股產業類別選股（單排橫向滑動 10 大美股賽道 ＋ 全日即時報價）
# ==============================================================================

elif st.session_state.active_tab == "us_screener":
    st.markdown(f"#### 🇺🇸 美股產業類別選股中心（{us_sess['short_label']}）")
    st.markdown('<div class="swipe-hint">⇄ 左右滑動產業賽道與 AI 策略膠囊，點擊表格任一檔即展開業務名片</div>', unsafe_allow_html=True)

    all_sectors = _get_us_sector_list() + ["🌐 全部美股賽道"]
    sec_cols = st.columns(len(all_sectors))
    for col, sec in zip(sec_cols, all_sectors):
        with col:
            st.button(
                sec,
                key=f"us_sec_{sec}",
                type="primary" if st.session_state.us_selected_sector == sec else "secondary",
                on_click=_nav_to_us_sector,
                args=(sec,),
            )

    st_cols = st.columns(len(US_STRATEGIES))
    for col, strat in zip(st_cols, US_STRATEGIES):
        with col:
            st.button(
                strat,
                key=f"us_strat_{strat}",
                type="primary" if st.session_state.us_selected_strategy == strat else "secondary",
                on_click=_set_us_strategy,
                args=(strat,),
            )

    cur_sec = st.session_state.us_selected_sector
    cur_strat = st.session_state.us_selected_strategy

    with st.spinner(f"正在掃描「{cur_sec}」美股全日即時報價與 AI 動能評分..."):
        us_df = cached_us_sector(cur_sec)

    if us_df.empty:
        st.warning("暫時無法取得該產業即時資料，請稍後按上方「🔄」重試。")
    else:
        avg_chg = float(us_df["漲跌幅(%)"].mean())
        avg_5d = float(us_df["5日動能(%)"].mean())
        bull_cnt = int((us_df["AI強弱評分"] >= 62).sum())
        leader = us_df.iloc[0]

        sm1, sm2, sm3, sm4 = st.columns(4)
        sm1.metric("產業平均日漲跌", f"{avg_chg:+.2f}%")
        sm2.metric("產業5日動能", f"{avg_5d:+.2f}%")
        sm3.metric("AI偏多檔數", f"{bull_cnt} / {len(us_df)}")
        with sm4:
            st.button(
                f"🏆 領漲王：{leader['代號']} ({leader['AI強弱評分']}分) → 看盤",
                key="us_sec_leader_btn",
                type="primary",
                on_click=_nav_to_chart,
                args=(str(leader["代號"]), "US"),
            )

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

        if not filt_df.empty:
            chart_sub = filt_df.head(12).sort_values("漲跌幅(%)", ascending=True)
            bar_clrs = ["#ef4444" if v >= 0 else "#22c55e" for v in chart_sub["漲跌幅(%)"]]
            fig_sec = go.Figure(
                go.Bar(
                    x=chart_sub["漲跌幅(%)"],
                    y=chart_sub["代號"] + " " + chart_sub["名稱"].str.slice(0, 8),
                    orientation="h",
                    marker_color=bar_clrs,
                    text=[f"{v:+.2f}% (AI:{s})" for v, s in zip(chart_sub["漲跌幅(%)"], chart_sub["AI強弱評分"])],
                    textposition="outside",
                )
            )
            fig_sec.update_layout(
                height=max(210, len(chart_sub) * 26 + 36),
                margin=dict(l=6, r=68, t=8, b=8),
                xaxis_title="全日即時漲跌幅 (%)",
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                dragmode=False,
            )
            st.plotly_chart(fig_sec, use_container_width=True, config={"displayModeBar": False, "scrollZoom": False})

            st.caption(f"💡 共 {len(filt_df)} 檔（已貼合 {us_sess['label']}）｜點擊任一列展開業務名片並進入 AI 看盤")
            us_cols = [c for c in [
                "代號", "名稱", "現價(USD)", "漲跌幅(%)", "交易時段", "AI強弱評分",
                "AI選股判讀", "5日動能(%)", "月線乖離(%)", "量比", "業務標籤"
            ] if c in filt_df.columns]
            if cur_sec == "🌐 全部美股賽道" and "產業類別" in filt_df.columns:
                us_cols.insert(2, "產業類別")

            sel_us = _safe_selectable_dataframe(filt_df[us_cols], key="us_screener_tbl", height=400)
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
# 頁面 4：🚀 盤中急拉監控 ＋ AI 型態判讀（已修復 TypeError）
# ==============================================================================

elif st.session_state.active_tab == "surge":
    if "surge_mkt" not in st.session_state:
        st.session_state.surge_mkt = "TW"
    s1, s2 = st.columns(2)
    with s1:
        st.button(
            "🇹🇼 台股急拉榜",
            key="sg_tw",
            type="primary" if st.session_state.surge_mkt == "TW" else "secondary",
            on_click=lambda: setattr(st.session_state, "surge_mkt", "TW"),
        )
    with s2:
        st.button(
            "🇺🇸 美股急拉榜",
            key="sg_us",
            type="primary" if st.session_state.surge_mkt == "US" else "secondary",
            on_click=lambda: setattr(st.session_state, "surge_mkt", "US"),
        )

    sg_mkt = st.session_state.surge_mkt
    with st.spinner("掃描盤中／全日強勢急拉標的..."):
        raw_mkt = cached_tw_market() if sg_mkt == "TW" else cached_us_market()
        surge_df = _compute_surge_ranking(raw_mkt, top_n=30, market=sg_mkt)

    if surge_df.empty:
        st.warning("目前無急拉資料，可能為休市時段或連線逾時。")
    else:
        show_cols = [c for c in ["代號", "名稱", "成交價", "漲跌幅(%)", "交易時段", "急拉評分", "AI型態判讀", "日內振幅(%)", "近高點強度(%)", "產業屬性", "業務標籤"] if c in surge_df.columns]
        sel_sg = _safe_selectable_dataframe(surge_df[show_cols], key=f"surge_tbl_{sg_mkt}", height=420)
        if sel_sg is not None and sel_sg < len(surge_df):
            r = surge_df.iloc[sel_sg]
            _render_quick_inspect_bar(
                symbol=str(r["代號"]),
                name=str(r["名稱"]),
                market=sg_mkt,
                extra_badge=f"{r.get('AI型態判讀', '')} ｜ 漲幅 {r['漲跌幅(%)']:+.2f}%",
                key_prefix="sg_qi",
            )

        with st.expander("⚡ 進階：掃描前 12 強「最新 15 分鐘（3 根 5分K）」短線急拉斜率", expanded=False):
            if st.button("🚀 啟動 5分K 短線斜率掃描", type="primary"):
                with st.spinner("計算最新 15 分鐘短線斜率與量能倍數..."):
                    slope_df = _scan_15m_5m_slope(surge_df["代號"].head(12).tolist(), market=sg_mkt)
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
    t1, t2 = st.columns(2)
    with t1:
        st.button(
            "🇹🇼 台股成交量 Top50",
            key="t50_tw",
            type="primary" if st.session_state.top50_mkt == "TW" else "secondary",
            on_click=lambda: setattr(st.session_state, "top50_mkt", "TW"),
        )
    with t2:
        st.button(
            "🇺🇸 美股成交量 Top50",
            key="t50_us",
            type="primary" if st.session_state.top50_mkt == "US" else "secondary",
            on_click=lambda: setattr(st.session_state, "top50_mkt", "US"),
        )

    mkt_t50 = st.session_state.top50_mkt
    with st.spinner("載入爆量 Top 50 榜單..."):
        raw_df = cached_tw_market() if mkt_t50 == "TW" else cached_us_market()

    if raw_df.empty:
        st.warning("暫無市場行情資料。")
    else:
        vol_col = "成交量(張)" if mkt_t50 == "TW" else "成交量(百萬股)"
        top_df = raw_df.sort_values(vol_col, ascending=False).head(50).reset_index(drop=True)
        if mkt_t50 == "US":
            for idx in top_df.head(25).index:
                sym = str(top_df.at[idx, "代號"])
                ext_q = _fetch_us_extended_quote(sym)
                if ext_q and ext_q.get("price", 0) > 0:
                    top_df.at[idx, "成交價"] = round(float(ext_q["price"]), 2)
                    top_df.at[idx, "漲跌幅(%)"] = round(float(ext_q["day_chg_pct"]), 2)
                    top_df.at[idx, "交易時段"] = ext_q.get("short_label", "")
        top_df = _enrich_df_with_tags(top_df, default_market=mkt_t50)
        top_df.index = top_df.index + 1

        show_cols = [c for c in ["代號", "名稱", "成交價", "漲跌幅(%)", "交易時段", vol_col, "產業屬性", "業務標籤"] if c in top_df.columns]
        sel_t50 = _safe_selectable_dataframe(top_df[show_cols], key=f"t50_tbl_{mkt_t50}", height=460)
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
    cc1, cc2 = st.columns([3.5, 1.2])
    new_coin = cc1.text_input("快搜標的", placeholder="輸入新增幣種（如 PEPE / ARB / AAVE）", label_visibility="collapsed")
    if cc2.button("➕ 新增"):
        c_up = new_coin.strip().upper().replace("USDT", "").replace("-USD", "")
        if c_up and c_up not in st.session_state.crypto_list:
            st.session_state.crypto_list.insert(0, c_up)
            st.rerun()

    with st.spinner("取得全球加密貨幣即時行情..."):
        c_df = cached_crypto(tuple(st.session_state.crypto_list), usd_twd)

    if c_df.empty:
        st.warning("無法取得加密貨幣報價，請稍後再試。")
    else:
        top_coins = c_df.head(10)
        bcols = st.columns(len(top_coins))
        for col, (_, cr) in zip(bcols, top_coins.iterrows()):
            with col:
                st.button(
                    f"{cr['代號']} {cr['24H 漲跌幅(%)']:+.1f}%",
                    key=f"coin_pill_{cr['代號']}",
                    on_click=_nav_to_chart,
                    args=(str(cr["代號"]), "CRYPTO"),
                )

        sel_cr = _safe_selectable_dataframe(c_df, key="crypto_tbl", height=420)
        if sel_cr is not None and sel_cr < len(c_df):
            r = c_df.iloc[sel_cr]
            _render_quick_inspect_bar(
                symbol=str(r["代號"]),
                name=str(r["名稱"]),
                market="CRYPTO",
                extra_badge=f"${r['USD 報價']} ｜ 24H {r['24H 漲跌幅(%)']:+.2f}%",
                key_prefix="cr_qi",
            )
