"""
core_engine.py
台美股＋加密貨幣投資組合管理、即時行情掃描與技術分析核心引擎
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests
try:
    import yfinance as yf
except ImportError:
    yf = None

LEDGER_FILE = "yuanta_portfolio_ledger.json"

DEFAULT_CRYPTO_SYMBOLS = [
    "BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA",
    "AVAX", "LINK", "SUI", "TON", "DOT", "LTC", "BCH"
]

POPULAR_US_UNIVERSE = [
    "NVDA", "TSLA", "AAPL", "AMD", "PLTR", "AMZN", "MSFT", "META", "GOOGL", "GOOG",
    "AVGO", "NFLX", "SMCI", "ARM", "INTC", "MU", "QCOM", "TSM", "SOFI", "RIVN",
    "NIO", "LCID", "MARA", "RIOT", "COIN", "MSTR", "HOOD", "SNAP", "UBER", "SHOP",
    "BA", "F", "GM", "DIS", "PYPL", "SQ", "CRM", "ORCL", "CSCO", "IBM",
    "JPM", "BAC", "WFC", "C", "GS", "XOM", "CVX", "OXY", "PFE", "MRNA",
    "WMT", "COST", "TGT", "KO", "PEP", "MCD", "SBUX", "NKE", "BABA", "PDD"
]


# ==============================================================================
# 1. 庫存帳本讀寫、元大 CSV 解析與 GitHub 雲端同步
# ==============================================================================

def _normalize_record(rec: Dict[str, Any]) -> Dict[str, Any]:
    symbol = str(rec.get("symbol", "")).strip().upper()
    name = str(rec.get("name", symbol)).strip()
    market = str(rec.get("market", "")).strip().upper()
    currency = str(rec.get("currency", "")).strip().upper()

    if not market:
        if symbol.endswith(".TW") or symbol.endswith(".TWO") or re.match(r"^\d{4,6}[A-Z]?$", symbol):
            market = "TW"
        elif symbol in DEFAULT_CRYPTO_SYMBOLS or symbol.endswith("-USD"):
            market = "CRYPTO"
        else:
            market = "US"

    if not currency:
        currency = "TWD" if market == "TW" else "USD"

    try:
        shares = float(rec.get("shares", 0) or 0)
    except (ValueError, TypeError):
        shares = 0.0

    try:
        avg_cost = float(rec.get("avg_cost", 0) or 0)
    except (ValueError, TypeError):
        avg_cost = 0.0

    category = str(rec.get("category", "")).strip()
    if not category:
        if market == "TW":
            category = "主動式ETF" if symbol.startswith("009") and symbol.endswith("A") else "上市/上櫃"
        elif market == "CRYPTO":
            category = "加密貨幣"
        else:
            category = "美股複委託"

    return {
        "symbol": symbol,
        "name": name or symbol,
        "market": market,
        "category": category,
        "shares": shares,
        "avg_cost": avg_cost,
        "currency": currency,
        "updated_at": str(rec.get("updated_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    }


def load_ledger(filepath: str = LEDGER_FILE) -> List[Dict[str, Any]]:
    if not os.path.exists(filepath):
        return []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict) and "holdings" in raw:
            raw = raw["holdings"]
        if not isinstance(raw, list):
            return []
        return [_normalize_record(item) for item in raw if item.get("symbol")]
    except Exception:
        return []


def save_ledger(
    records: List[Dict[str, Any]],
    filepath: str = LEDGER_FILE,
    github_token: Optional[str] = None,
    github_repo: str = "yuhshinhsieh-cloud/-stock",
) -> Tuple[bool, str]:
    normalized = [_normalize_record(r) for r in records if r.get("symbol")]
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(normalized, f, ensure_ascii=False, indent=2)
    except Exception as e:
        return False, f"本機寫入失敗: {e}"

    if github_token:
        ok, msg = sync_to_github(normalized, token=github_token, repo=github_repo, path=os.path.basename(filepath))
        return True, f"已儲存本機檔案（{msg}）"

    return True, "已自動儲存至本機帳本"


def sync_to_github(
    records: List[Dict[str, Any]],
    token: str,
    repo: str = "yuhshinhsieh-cloud/-stock",
    path: str = LEDGER_FILE,
) -> Tuple[bool, str]:
    if not token or not repo:
        return False, "未設定 GitHub Token"
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        sha = None
        get_resp = requests.get(url, headers=headers, timeout=8)
        if get_resp.status_code == 200:
            sha = get_resp.json().get("sha")

        content_str = json.dumps(records, ensure_ascii=False, indent=2)
        b64_content = base64.b64encode(content_str.encode("utf-8")).decode("utf-8")
        payload: Dict[str, Any] = {
            "message": f"Auto-sync portfolio ledger ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})",
            "content": b64_content,
        }
        if sha:
            payload["sha"] = sha

        put_resp = requests.put(url, headers=headers, json=payload, timeout=10)
        if put_resp.status_code in (200, 201):
            return True, "GitHub 雲端同步成功"
        return False, f"GitHub 同步回應 {put_resp.status_code}"
    except Exception as e:
        return False, f"GitHub 連線異常: {e}"


def parse_uploaded_portfolio_file(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    fname = filename.lower()
    if fname.endswith(".json"):
        text = file_bytes.decode("utf-8-sig", errors="replace")
        raw = json.loads(text)
        if isinstance(raw, dict) and "holdings" in raw:
            raw = raw["holdings"]
        if not isinstance(raw, list):
            return []
        return [_normalize_record(x) for x in raw if x.get("symbol")]

    # CSV parsing (支援元大證券匯出檔 Big5 / CP950 / UTF-8-SIG)
    df = None
    for enc in ("utf-8-sig", "cp950", "big5", "utf-8"):
        try:
            text = file_bytes.decode(enc)
            lines = [ln for ln in text.splitlines() if ln.strip()]
            header_idx = 0
            for idx, ln in enumerate(lines[:15]):
                if any(k in ln for k in ("代號", "股號", "Symbol", "symbol", "商品")):
                    header_idx = idx
                    break
            df = pd.read_csv(io.StringIO("\n".join(lines[header_idx:])))
            if len(df.columns) >= 2:
                break
        except Exception:
            df = None

    if df is None or df.empty:
        return []

    df.columns = [str(c).strip() for c in df.columns]

    def _find_col(candidates: List[str]) -> Optional[str]:
        for cand in candidates:
            for col in df.columns:
                if cand.lower() in col.lower():
                    return col
        return None

    col_sym = _find_col(["股票代號", "商品代號", "證券代號", "代號", "股號", "Symbol", "Ticker"])
    col_name = _find_col(["股票名稱", "商品名稱", "證券名稱", "名稱", "股名", "Name"])
    col_shares = _find_col(["庫存股數", "即時庫存", "股數", "餘額", "持有數量", "數量", "Shares", "Qty"])
    col_cost = _find_col(["成本均價", "成交均價", "平均成本", "買進均價", "均價", "成本", "Avg", "Cost"])
    col_curr = _find_col(["幣別", "交易幣別", "Currency"])

    if not col_sym or not col_shares:
        return []

    def _clean_num(val: Any) -> float:
        if pd.isna(val):
            return 0.0
        s = re.sub(r"[^0-9.\-]", "", str(val))
        try:
            return float(s) if s else 0.0
        except ValueError:
            return 0.0

    parsed: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        sym_raw = str(row.get(col_sym, "")).strip()
        if not sym_raw or sym_raw.lower() in ("nan", "合計", "總計", "小計"):
            continue
        sym_clean = sym_raw.replace("=", "").replace('"', "").strip().upper()
        shares = _clean_num(row.get(col_shares, 0))
        if shares <= 0:
            continue
        cost = _clean_num(row.get(col_cost, 0)) if col_cost else 0.0
        name = str(row.get(col_name, sym_clean)).strip() if col_name else sym_clean
        if name.lower() == "nan" or not name:
            name = sym_clean
        curr = str(row.get(col_curr, "")).strip().upper() if col_curr else ""
        if curr in ("台幣", "新台幣", "NTD"):
            curr = "TWD"
        elif curr in ("美金", "美元"):
            curr = "USD"

        parsed.append(_normalize_record({
            "symbol": sym_clean,
            "name": name,
            "shares": shares,
            "avg_cost": cost,
            "currency": curr,
        }))
    return parsed


# ==============================================================================
# 2. 即時匯率與多市場行情資料擷取
# ==============================================================================

def _fetch_yahoo_chart_rest(ticker: str, interval: str = "1d", period: str = "6mo") -> pd.DataFrame:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    params = {"interval": interval, "range": period}
    r = requests.get(url, params=params, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code != 200:
        return pd.DataFrame()
    res = r.json().get("chart", {}).get("result")
    if not res:
        return pd.DataFrame()
    item = res[0]
    ts = item.get("timestamp") or []
    quote = (item.get("indicators", {}).get("quote") or [{}])[0]
    if not ts or not quote.get("close"):
        return pd.DataFrame()
    df = pd.DataFrame({
        "Open": quote.get("open"),
        "High": quote.get("high"),
        "Low": quote.get("low"),
        "Close": quote.get("close"),
        "Volume": quote.get("volume"),
    }, index=pd.to_datetime(ts, unit="s"))
    df.dropna(subset=["Close"], inplace=True)
    df["Volume"] = df["Volume"].fillna(0)
    return df


def get_usd_twd_rate() -> float:
    try:
        if yf is not None:
            hist = yf.Ticker("TWD=X").history(period="5d")
            if not hist.empty:
                val = float(hist["Close"].dropna().iloc[-1])
                if 25.0 <= val <= 40.0:
                    return round(val, 4)
        hist_rest = _fetch_yahoo_chart_rest("TWD=X", interval="1d", period="5d")
        if not hist_rest.empty:
            val = float(hist_rest["Close"].dropna().iloc[-1])
            if 25.0 <= val <= 40.0:
                return round(val, 4)
    except Exception:
        pass
    return 32.50


def resolve_yf_ticker(symbol: str, market: str = "AUTO") -> str:
    s = symbol.strip().upper()
    m = market.strip().upper()
    if m == "CRYPTO" or s in DEFAULT_CRYPTO_SYMBOLS:
        return s if s.endswith("-USD") else f"{s}-USD"
    if m == "TW" or re.match(r"^\d{4,6}[A-Z]?$", s):
        if s.endswith(".TW") or s.endswith(".TWO"):
            return s
        return f"{s}.TW"
    return s


def fetch_ohlcv(symbol: str, market: str = "AUTO", interval: str = "1d", period: str = "6mo") -> pd.DataFrame:
    s = symbol.strip().upper()
    m = market.strip().upper()

    # Intraday intervals have shorter max periods in yfinance
    if interval in ("1m", "2m", "5m", "15m", "30m"):
        if period not in ("1d", "5d", "7d", "1mo"):
            period = "5d"
    elif interval == "60m":
        if period not in ("5d", "1mo", "3mo", "6mo"):
            period = "1mo"

    candidates = []
    if m == "TW" or (m == "AUTO" and re.match(r"^\d{4,6}[A-Z]?$", s)):
        base = s.replace(".TW", "").replace(".TWO", "")
        if s.endswith(".TWO"):
            candidates = [f"{base}.TWO", f"{base}.TW"]
        else:
            candidates = [f"{base}.TW", f"{base}.TWO"]
    else:
        candidates = [resolve_yf_ticker(s, m)]

    for ticker in candidates:
        try:
            df = pd.DataFrame()
            if yf is not None:
                df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
            if df is None or df.empty:
                df = _fetch_yahoo_chart_rest(ticker, interval=interval, period=period)
            if df is not None and not df.empty and len(df) >= 2:
                df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
                df.dropna(subset=["Close"], inplace=True)
                if df.index.tz is not None:
                    df.index = df.index.tz_localize(None)
                return df
        except Exception:
            continue
    return pd.DataFrame()


def fetch_quote_batch(records: List[Dict[str, Any]], usd_twd: float) -> pd.DataFrame:
    rows = []
    for rec in records:
        sym = rec["symbol"]
        mkt = rec.get("market", "US")
        yf_sym = resolve_yf_ticker(sym, mkt)
        price = 0.0
        prev_close = 0.0

        df = fetch_ohlcv(sym, mkt, interval="1d", period="5d")
        if not df.empty:
            price = float(df["Close"].iloc[-1])
            prev_close = float(df["Close"].iloc[-2]) if len(df) >= 2 else price
        else:
            price = float(rec.get("avg_cost", 0.0))
            prev_close = price

        shares = float(rec.get("shares", 0.0))
        avg_cost = float(rec.get("avg_cost", 0.0))
        currency = rec.get("currency", "TWD" if mkt == "TW" else "USD")

        mkt_val_orig = price * shares
        cost_val_orig = avg_cost * shares
        pnl_orig = mkt_val_orig - cost_val_orig
        pnl_pct = ((price - avg_cost) / avg_cost * 100.0) if avg_cost > 0 else 0.0
        day_chg_pct = ((price - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0

        fx = 1.0 if currency == "TWD" else usd_twd
        rows.append({
            "代號": sym,
            "名稱": rec.get("name", sym),
            "市場": mkt,
            "分類": rec.get("category", mkt),
            "幣別": currency,
            "股數": shares,
            "成本均價": avg_cost,
            "現價": round(price, 4 if currency == "USD" else 2),
            "日漲跌(%)": round(day_chg_pct, 2),
            "原幣市值": round(mkt_val_orig, 2),
            "原幣損益": round(pnl_orig, 2),
            "台幣市值(TWD)": round(mkt_val_orig * fx, 0),
            "台幣損益(TWD)": round(pnl_orig * fx, 0),
            "報酬率(%)": round(pnl_pct, 2),
            "yf_ticker": yf_sym,
        })
    return pd.DataFrame(rows)


def _safe_float(val: Any) -> float:
    if val is None:
        return 0.0
    s = re.sub(r"[^0-9.\-]", "", str(val))
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def fetch_tw_market_all() -> pd.DataFrame:
    """整合證交所(上市)與櫃買中心(上櫃)當日全部股票成交與漲跌資料"""
    records: List[Dict[str, Any]] = []

    # 1. 上市 TWSE
    try:
        r = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if r.status_code == 200:
            for item in r.json():
                code = str(item.get("Code", "")).strip()
                if not re.match(r"^\d{4,6}[A-Z]?$", code):
                    continue
                close_p = _safe_float(item.get("ClosingPrice"))
                open_p = _safe_float(item.get("OpeningPrice"))
                high_p = _safe_float(item.get("HighestPrice"))
                low_p = _safe_float(item.get("LowestPrice"))
                chg = _safe_float(item.get("Change"))
                vol_shares = _safe_float(item.get("TradeVolume"))
                if close_p <= 0 or vol_shares <= 0:
                    continue
                prev_c = close_p - chg if (close_p - chg) > 0 else close_p
                chg_pct = (chg / prev_c * 100.0) if prev_c > 0 else 0.0
                records.append({
                    "代號": code,
                    "名稱": str(item.get("Name", code)).strip(),
                    "市場別": "上市",
                    "成交價": close_p,
                    "開盤": open_p if open_p > 0 else close_p,
                    "最高": high_p if high_p > 0 else close_p,
                    "最低": low_p if low_p > 0 else close_p,
                    "昨收": round(prev_c, 2),
                    "漲跌幅(%)": round(chg_pct, 2),
                    "成交量(張)": round(vol_shares / 1000.0, 0),
                })
    except Exception:
        pass

    # 2. 上櫃 TPEx
    try:
        r2 = requests.get(
            "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes",
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if r2.status_code == 200:
            for item in r2.json():
                code = str(item.get("SecuritiesCompanyCode", "")).strip()
                if not re.match(r"^\d{4,6}[A-Z]?$", code):
                    continue
                close_p = _safe_float(item.get("Close"))
                open_p = _safe_float(item.get("Open"))
                high_p = _safe_float(item.get("High"))
                low_p = _safe_float(item.get("Low"))
                chg = _safe_float(item.get("Change"))
                vol_shares = _safe_float(item.get("TradingShares"))
                if close_p <= 0 or vol_shares <= 0:
                    continue
                prev_c = close_p - chg if (close_p - chg) > 0 else close_p
                chg_pct = (chg / prev_c * 100.0) if prev_c > 0 else 0.0
                records.append({
                    "代號": code,
                    "名稱": str(item.get("CompanyName", code)).strip(),
                    "市場別": "上櫃",
                    "成交價": close_p,
                    "開盤": open_p if open_p > 0 else close_p,
                    "最高": high_p if high_p > 0 else close_p,
                    "最低": low_p if low_p > 0 else close_p,
                    "昨收": round(prev_c, 2),
                    "漲跌幅(%)": round(chg_pct, 2),
                    "成交量(張)": round(vol_shares / 1000.0, 0),
                })
    except Exception:
        pass

    # Fallback if both open APIs are unreachable from cloud region
    if not records:
        fallback_tw = [
            ("2330", "台積電", "上市"), ("2317", "鴻海", "上市"), ("2454", "聯發科", "上市"),
            ("2303", "聯電", "上市"), ("2881", "富邦金", "上市"), ("2882", "國泰金", "上市"),
            ("2603", "長榮", "上市"), ("2609", "陽明", "上市"), ("2615", "萬海", "上市"),
            ("3231", "緯創", "上市"), ("2382", "廣達", "上市"), ("2356", "英業達", "上市"),
            ("0050", "元大台灣50", "上市"), ("0056", "元大高股息", "上市"), ("00878", "國泰永續高股息", "上市"),
            ("00919", "群益台灣精選高息", "上市"), ("00929", "復華台灣科技優息", "上市"),
            ("8069", "元太", "上櫃"), ("3293", "鈊象", "上櫃"), ("6488", "環球晶", "上櫃"),
        ]
        tickers = [f"{c}.{'TW' if m == '上市' else 'TWO'}" for c, _, m in fallback_tw]
        try:
            data = yf.download(tickers, period="5d", group_by="ticker", progress=False, threads=True)
            for code, name, mkt_type in fallback_tw:
                tk = f"{code}.{'TW' if mkt_type == '上市' else 'TWO'}"
                sub = data[tk] if isinstance(data.columns, pd.MultiIndex) and tk in data else pd.DataFrame()
                sub = sub.dropna(subset=["Close"]) if not sub.empty else sub
                if len(sub) >= 1:
                    c_p = float(sub["Close"].iloc[-1])
                    p_c = float(sub["Close"].iloc[-2]) if len(sub) >= 2 else c_p
                    o_p = float(sub["Open"].iloc[-1])
                    h_p = float(sub["High"].iloc[-1])
                    l_p = float(sub["Low"].iloc[-1])
                    v_s = float(sub["Volume"].iloc[-1])
                    records.append({
                        "代號": code,
                        "名稱": name,
                        "市場別": mkt_type,
                        "成交價": round(c_p, 2),
                        "開盤": round(o_p, 2),
                        "最高": round(h_p, 2),
                        "最低": round(l_p, 2),
                        "昨收": round(p_c, 2),
                        "漲跌幅(%)": round((c_p - p_c) / p_c * 100.0 if p_c > 0 else 0.0, 2),
                        "成交量(張)": round(v_s / 1000.0, 0),
                    })
        except Exception:
            pass

    return pd.DataFrame(records)


def fetch_us_market_all() -> pd.DataFrame:
    """彙整美股 NASDAQ / NYSE 熱門與高成交量標的"""
    records: List[Dict[str, Any]] = []
    seen = set()

    # 1. Yahoo Finance most_actives + day_gainers screener
    for scr_id in ("most_actives", "day_gainers"):
        try:
            url = f"https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved?scrIds={scr_id}&count=60"
            r = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200:
                quotes = r.json().get("finance", {}).get("result", [{}])[0].get("quotes", [])
                for q in quotes:
                    sym = str(q.get("symbol", "")).strip().upper()
                    if not sym or sym in seen or "." in sym or "^" in sym:
                        continue
                    c_p = float(q.get("regularMarketPrice") or 0)
                    p_c = float(q.get("regularMarketPreviousClose") or c_p)
                    o_p = float(q.get("regularMarketOpen") or c_p)
                    h_p = float(q.get("regularMarketDayHigh") or c_p)
                    l_p = float(q.get("regularMarketDayLow") or c_p)
                    vol = float(q.get("regularMarketVolume") or 0)
                    chg_pct = float(q.get("regularMarketChangePercent") or 0)
                    if c_p <= 0 or vol <= 0:
                        continue
                    seen.add(sym)
                    records.append({
                        "代號": sym,
                        "名稱": str(q.get("shortName") or q.get("longName") or sym),
                        "交易所": str(q.get("fullExchangeName") or q.get("exchange") or "US"),
                        "成交價": round(c_p, 2),
                        "開盤": round(o_p, 2),
                        "最高": round(h_p, 2),
                        "最低": round(l_p, 2),
                        "昨收": round(p_c, 2),
                        "漲跌幅(%)": round(chg_pct, 2),
                        "成交量(百萬股)": round(vol / 1_000_000.0, 2),
                    })
        except Exception:
            pass

    # 2. Supplement with POPULAR_US_UNIVERSE if needed
    if len(records) < 50:
        missing = [s for s in POPULAR_US_UNIVERSE if s not in seen][:55]
        if missing:
            try:
                data = yf.download(missing, period="5d", group_by="ticker", progress=False, threads=True)
                for sym in missing:
                    sub = data[sym] if isinstance(data.columns, pd.MultiIndex) and sym in data else pd.DataFrame()
                    sub = sub.dropna(subset=["Close"]) if not sub.empty else sub
                    if len(sub) >= 1:
                        c_p = float(sub["Close"].iloc[-1])
                        p_c = float(sub["Close"].iloc[-2]) if len(sub) >= 2 else c_p
                        o_p = float(sub["Open"].iloc[-1])
                        h_p = float(sub["High"].iloc[-1])
                        l_p = float(sub["Low"].iloc[-1])
                        vol = float(sub["Volume"].iloc[-1])
                        seen.add(sym)
                        records.append({
                            "代號": sym,
                            "名稱": sym,
                            "交易所": "NASDAQ/NYSE",
                            "成交價": round(c_p, 2),
                            "開盤": round(o_p, 2),
                            "最高": round(h_p, 2),
                            "最低": round(l_p, 2),
                            "昨收": round(p_c, 2),
                            "漲跌幅(%)": round((c_p - p_c) / p_c * 100.0 if p_c > 0 else 0.0, 2),
                            "成交量(百萬股)": round(vol / 1_000_000.0, 2),
                        })
            except Exception:
                pass

    return pd.DataFrame(records)


def fetch_crypto_quotes(symbols: List[str], usd_twd: float) -> pd.DataFrame:
    clean_syms = []
    for s in symbols:
        c = s.strip().upper().replace("-USD", "").replace("USDT", "")
        if c and c not in clean_syms:
            clean_syms.append(c)

    binance_map: Dict[str, Dict[str, Any]] = {}
    try:
        r = requests.get("https://api.binance.com/api/v3/ticker/24hr", timeout=6)
        if r.status_code == 200:
            for item in r.json():
                pair = item.get("symbol", "")
                if pair.endswith("USDT"):
                    base = pair[:-4]
                    binance_map[base] = item
    except Exception:
        pass

    rows = []
    for sym in clean_syms:
        if sym in binance_map:
            it = binance_map[sym]
            price_usd = float(it.get("lastPrice", 0))
            chg_pct = float(it.get("priceChangePercent", 0))
            high_24 = float(it.get("highPrice", price_usd))
            low_24 = float(it.get("lowPrice", price_usd))
            vol_usdt = float(it.get("quoteVolume", 0))
        else:
            df = fetch_ohlcv(sym, "CRYPTO", interval="1d", period="5d")
            if not df.empty:
                price_usd = float(df["Close"].iloc[-1])
                prev_c = float(df["Close"].iloc[-2]) if len(df) >= 2 else price_usd
                chg_pct = (price_usd - prev_c) / prev_c * 100.0 if prev_c > 0 else 0.0
                high_24 = float(df["High"].iloc[-1])
                low_24 = float(df["Low"].iloc[-1])
                vol_usdt = float(df["Volume"].iloc[-1]) * price_usd
            else:
                continue

        dec = 6 if price_usd < 0.1 else (4 if price_usd < 10 else 2)
        rows.append({
            "幣種": sym,
            "USD 報價": round(price_usd, dec),
            "TWD 報價": round(price_usd * usd_twd, 2 if price_usd * usd_twd >= 1 else 4),
            "24H 漲跌幅(%)": round(chg_pct, 2),
            "24H 最高(USD)": round(high_24, dec),
            "24H 最低(USD)": round(low_24, dec),
            "24H 成交額(百萬U)": round(vol_usdt / 1_000_000.0, 2),
        })
    return pd.DataFrame(rows)


# ==============================================================================
# 3. 急拉監控評分與最新 15 分鐘 5分K 短線斜率掃描
# ==============================================================================

def compute_surge_ranking(df_market: pd.DataFrame, top_n: int = 30) -> pd.DataFrame:
    if df_market.empty:
        return df_market
    df = df_market.copy()
    prev_c = df["昨收"].replace(0, np.nan).fillna(df["成交價"])
    high_p = df["最高"]
    low_p = df["最低"]
    close_p = df["成交價"]

    # 1. 漲幅動能
    gain_pct = df["漲跌幅(%)"].clip(lower=-10, upper=20)
    # 2. 日內振幅爆發 (%)
    amp_pct = ((high_p - low_p) / prev_c * 100.0).clip(lower=0, upper=25)
    # 3. 收盤近當日最高點強度 (0 ~ 1)
    hl_span = (high_p - low_p).replace(0, np.nan)
    close_pos = ((close_p - low_p) / hl_span).fillna(0.5).clip(0, 1)

    surge_score = (gain_pct * 4.5) + (amp_pct * 2.5) + (close_pos * 30.0)
    df["日內振幅(%)"] = amp_pct.round(2)
    df["近高點強度(%)"] = (close_pos * 100.0).round(1)
    df["急拉評分"] = surge_score.round(1)

    df = df[df["漲跌幅(%)"] > 0].sort_values("急拉評分", ascending=False).head(top_n).reset_index(drop=True)
    df.index = df.index + 1
    return df


def scan_15m_5m_slope(symbols: List[str], market: str = "TW") -> pd.DataFrame:
    """掃描最新 3 根 5分K（15分鐘）短線急拉斜率與爆量倍數"""
    results = []
    for sym in symbols[:15]:
        df5 = fetch_ohlcv(sym, market=market, interval="5m", period="1d")
        if df5.empty or len(df5) < 4:
            continue
        last3 = df5.iloc[-3:]
        p_start = float(last3["Open"].iloc[0])
        p_end = float(last3["Close"].iloc[-1])
        slope_pct = ((p_end - p_start) / p_start * 100.0) if p_start > 0 else 0.0

        avg_vol = float(df5["Volume"].iloc[:-3].mean()) if len(df5) > 3 else float(df5["Volume"].mean())
        recent_vol = float(last3["Volume"].mean())
        vol_ratio = (recent_vol / avg_vol) if avg_vol > 0 else 1.0

        results.append({
            "代號": sym,
            "最新現價": round(p_end, 2),
            "15分鐘漲幅斜率(%)": round(slope_pct, 2),
            "5分K量能放大倍數": round(vol_ratio, 2),
            "短線狀態": "🔥 急拉噴出" if slope_pct >= 1.2 and vol_ratio >= 1.5 else ("⚡ 溫和墊高" if slope_pct > 0.3 else "盤整"),
        })
    if not results:
        return pd.DataFrame()
    return pd.DataFrame(results).sort_values("15分鐘漲幅斜率(%)", ascending=False).reset_index(drop=True)


# ==============================================================================
# 4. 技術分析指標、價量參考線、趨勢線與費波那契計算
# ==============================================================================

def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close = out["Close"]
    high = out["High"]
    low = out["Low"]
    vol = out["Volume"]

    # Moving Averages
    for w in (5, 10, 20, 60):
        out[f"MA{w}"] = close.rolling(w).mean()
    out["EMA12"] = close.ewm(span=12, adjust=False).mean()
    out["EMA26"] = close.ewm(span=26, adjust=False).mean()

    # Bollinger Bands (20, 2)
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    out["BB_MID"] = bb_mid
    out["BB_UPPER"] = bb_mid + 2.0 * bb_std
    out["BB_LOWER"] = bb_mid - 2.0 * bb_std

    # Volume MA5
    out["VOL_MA5"] = vol.rolling(5).mean()

    # MACD (12, 26, 9)
    out["MACD"] = out["EMA12"] - out["EMA26"]
    out["MACD_SIGNAL"] = out["MACD"].ewm(span=9, adjust=False).mean()
    out["MACD_HIST"] = out["MACD"] - out["MACD_SIGNAL"]

    # KD (9, 3, 3)
    low_9 = low.rolling(9).min()
    high_9 = high.rolling(9).max()
    rsv = ((close - low_9) / (high_9 - low_9).replace(0, np.nan) * 100.0).fillna(50.0)
    k_vals, d_vals = [], []
    k_prev, d_prev = 50.0, 50.0
    for r in rsv:
        k_curr = (2.0 / 3.0) * k_prev + (1.0 / 3.0) * float(r)
        d_curr = (2.0 / 3.0) * d_prev + (1.0 / 3.0) * k_curr
        k_vals.append(k_curr)
        d_vals.append(d_curr)
        k_prev, d_prev = k_curr, d_curr
    out["K"] = k_vals
    out["D"] = d_vals

    # RSI (14)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    out["RSI14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    # Cumulative VWAP
    typical_price = (high + low + close) / 3.0
    cum_vol = vol.cumsum().replace(0, np.nan)
    out["VWAP"] = (typical_price * vol).cumsum() / cum_vol

    return out


def compute_price_volume_levels(df: pd.DataFrame, bins: int = 30) -> Dict[str, Any]:
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    vol = df["Volume"]

    # POC (Volume Profile Point of Control)
    p_min, p_max = float(low.min()), float(high.max())
    if p_max > p_min:
        edges = np.linspace(p_min, p_max, bins + 1)
        typical = ((high + low + close) / 3.0).values
        bin_idx = np.clip(np.digitize(typical, edges) - 1, 0, bins - 1)
        vol_profile = np.zeros(bins)
        for idx, v in zip(bin_idx, vol.values):
            vol_profile[idx] += float(v)
        max_bin = int(np.argmax(vol_profile))
        poc_price = float((edges[max_bin] + edges[max_bin + 1]) / 2.0)
    else:
        poc_price = float(close.iloc[-1])

    # Max single-bar volume spike reference
    max_vol_idx = vol.idxmax()
    max_vol_row = df.loc[max_vol_idx]

    prev_close = float(close.iloc[-2]) if len(df) >= 2 else float(close.iloc[-1])
    day_open = float(df["Open"].iloc[-1])

    return {
        "poc": round(poc_price, 4),
        "max_vol_time": max_vol_idx,
        "max_vol_close": round(float(max_vol_row["Close"]), 4),
        "max_vol_high": round(float(max_vol_row["High"]), 4),
        "max_vol_low": round(float(max_vol_row["Low"]), 4),
        "prev_close": round(prev_close, 4),
        "day_open": round(day_open, 4),
    }


def compute_trendlines_and_fib(df: pd.DataFrame) -> Dict[str, Any]:
    n = len(df)
    x = np.arange(n, dtype=float)
    y = df["Close"].values.astype(float)

    # Linear Regression ± 1.5 sigma
    slope, intercept = np.polyfit(x, y, 1)
    reg_line = slope * x + intercept
    resid_std = float(np.std(y - reg_line))
    reg_upper = reg_line + 1.5 * resid_std
    reg_lower = reg_line - 1.5 * resid_std

    # Auto Swing High Resistance & Swing Low Support lines
    half = max(3, n // 2)
    h1_idx = int(np.argmax(df["High"].values[:half]))
    h2_idx = half + int(np.argmax(df["High"].values[half:]))
    if h2_idx > h1_idx:
        res_slope = (df["High"].iloc[h2_idx] - df["High"].iloc[h1_idx]) / (h2_idx - h1_idx)
        res_line = df["High"].iloc[h1_idx] + res_slope * (x - h1_idx)
    else:
        res_line = np.full(n, float(df["High"].max()))

    l1_idx = int(np.argmin(df["Low"].values[:half]))
    l2_idx = half + int(np.argmin(df["Low"].values[half:]))
    if l2_idx > l1_idx:
        sup_slope = (df["Low"].iloc[l2_idx] - df["Low"].iloc[l1_idx]) / (l2_idx - l1_idx)
        sup_line = df["Low"].iloc[l1_idx] + sup_slope * (x - l1_idx)
    else:
        sup_line = np.full(n, float(df["Low"].min()))

    # Fibonacci Retracement (0.236, 0.382, 0.5, 0.618, 0.786)
    swing_high = float(df["High"].max())
    swing_low = float(df["Low"].min())
    diff = swing_high - swing_low
    fib_levels = {
        "Fib 0.0 (高點)": round(swing_high, 4),
        "Fib 0.236": round(swing_high - 0.236 * diff, 4),
        "Fib 0.382": round(swing_high - 0.382 * diff, 4),
        "Fib 0.500": round(swing_high - 0.500 * diff, 4),
        "Fib 0.618": round(swing_high - 0.618 * diff, 4),
        "Fib 0.786": round(swing_high - 0.786 * diff, 4),
        "Fib 1.0 (低點)": round(swing_low, 4),
    }

    return {
        "reg_mid": reg_line,
        "reg_upper": reg_upper,
        "reg_lower": reg_lower,
        "res_line": res_line,
        "sup_line": sup_line,
        "fib": fib_levels,
    }
