import base64
import io
import json
import math
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf


def get_secret(key: str, default: str = "") -> str:
    """安全讀取 Streamlit Cloud Secrets 或環境變數"""
    try:
        if key in st.secrets:
            val = st.secrets[key]
            return str(val).strip() if val is not None else default
    except Exception:
        pass
    return os.environ.get(key, default).strip()


def _clean_json(obj: Any) -> Any:
    """遞迴將 numpy / pandas / NaN / tuple 轉為純 Python JSON 安全型別，避免 Gemini AFC 序列化錯誤"""
    if obj is None:
        return None
    if isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return round(obj, 4)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else round(v, 4)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, dict):
        return {str(k): _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_clean_json(v) for v in obj]
    return str(obj)


# 常見台股上市/上櫃權值股、高股息與主動式 ETF 中文名稱對照表
TW_STOCK_NAMES: dict[str, str] = {
    "2330": "台積電", "2317": "鴻海", "2454": "聯發科", "2308": "台達電",
    "2382": "廣達", "2881": "富邦金", "2882": "國泰金", "2891": "中信金",
    "2886": "兆豐金", "2884": "玉山金", "2892": "第一金", "5880": "合庫金",
    "2885": "元大金", "2880": "華南金", "2883": "凱基金", "2887": "台新金",
    "2303": "聯電", "3711": "日月光投控", "2412": "中華電", "3008": "大立光",
    "3045": "台灣大", "4904": "遠傳", "1301": "台塑", "1303": "南亞",
    "1326": "台化", "6505": "台塑化", "2002": "中鋼", "1216": "統一",
    "2912": "統一超", "2603": "長榮", "2609": "陽明", "2615": "萬海",
    "2618": "長榮航", "2610": "華航", "3231": "緯創", "6669": "緯穎",
    "2357": "華碩", "2324": "仁寶", "2356": "英業達", "2376": "技嘉",
    "2377": "微星", "3017": "奇鋐", "3324": "雙鴻", "2301": "光寶科",
    "2379": "瑞昱", "3034": "聯詠", "2345": "智邦", "2368": "金像電",
    "3037": "欣興", "3189": "景碩", "8046": "南電", "1513": "中興電",
    "1519": "華城", "1503": "士電", "1504": "東元", "2383": "台光電",
    "6488": "環球晶", "5483": "中美晶", "8069": "元太", "3293": "鈊象",
    "5347": "世界", "5274": "信驊", "3529": "力旺", "6510": "精測",
    "0050": "元大台灣50", "0056": "元大高股息", "00878": "國泰永續高股息",
    "00919": "群益台灣精選高息", "00929": "復華台灣科技優息",
    "006208": "富邦台50", "00713": "元大台灣高息低波",
    "00940": "元大台灣價值高息", "00939": "統一台灣高息動能",
    "00915": "凱基優選高股息30", "00918": "大華優利高填息30",
    "00850": "元大臺灣ESG永續", "00692": "富邦公司治理",
    "00881": "國泰台灣科技龍頭", "00891": "中信關鍵半導體",
    "00892": "富邦台灣半導體", "00757": "統一FANG+",
    "00830": "國泰費城半導體", "00662": "富邦NASDAQ",
    "00646": "元大S&P500", "00631L": "元大台灣50正2",
    "00632R": "元大台灣50反1", "00679B": "元大美債20年",
    "00687B": "國泰20年美債", "00720B": "元大投資級公司債",
    "00751B": "元大AAA至A公司債", "00937B": "群益ESG投等債20+",
    # 台灣主動式 ETF (00400A ~ 00409A / 00980A ~ 00989A)
    "00400A": "主動式台股ETF (00400A)",
    "00401A": "主動式台股ETF (00401A)",
    "00402A": "主動式台股ETF (00402A)",
    "00403A": "主動式台股ETF (00403A)",
    "00404A": "主動式台股ETF (00404A)",
    "00405A": "主動式台股ETF (00405A)",
    "00980A": "主動野村臺灣優選",
    "00981A": "主動統一台股增長",
    "00982A": "主動群益台灣強棒",
    "00983A": "主動中信ARK創新",
    "00984A": "主動安聯台灣高息",
    "00985A": "主動野村台灣50",
}

US_STOCK_NAMES: dict[str, str] = {
    "NVDA": "NVIDIA 輝達", "AAPL": "Apple 蘋果", "MSFT": "Microsoft 微軟",
    "GOOGL": "Alphabet (Google)", "GOOG": "Alphabet (Google)",
    "AMZN": "Amazon 亞馬遜", "META": "Meta 臉書", "TSLA": "Tesla 特斯拉",
    "TSM": "台積電 ADR", "AVGO": "Broadcom 博通", "AMD": "AMD 超微",
    "INTC": "Intel 英特爾", "QCOM": "Qualcomm 高通", "ARM": "Arm 安謀",
    "SMCI": "Super Micro 美超微", "MU": "Micron 美光", "ASML": "ASML 艾司摩爾",
    "VOO": "Vanguard S&P 500 ETF", "SPY": "SPDR S&P 500 ETF",
    "QQQ": "Invesco QQQ (納指100)", "VTI": "Vanguard 美股全市場",
    "SOXX": "iShares 半導體 ETF", "SMH": "VanEck 半導體 ETF",
    "TLT": "iShares 20年美債 ETF", "BRK.B": "波克夏海瑟威 B",
    "PL": "Planet Labs", "CRWV": "CoreWeave", "ONDS": "Ondas Holdings", "SPCX": "SPAC and New Issue ETF",
}

CRYPTO_NAMES: dict[str, str] = {
    "BTC": "Bitcoin 比特幣",
    "ETH": "Ethereum 以太幣",
    "SOL": "Solana",
    "XRP": "Ripple 瑞波幣",
    "DOGE": "Dogecoin 狗狗幣",
    "BNB": "BNB 幣安幣",
    "ADA": "Cardano 艾達幣",
    "AVAX": "Avalanche 雪崩幣",
    "LINK": "Chainlink",
    "DOT": "Polkadot 波卡幣",
    "LTC": "Litecoin 萊特幣",
    "SUI": "Sui",
    "TON": "Toncoin",
}


def normalize_symbol(symbol: str) -> str:
    sym = symbol.strip().upper().replace(".TW", "").replace(".TWO", "")
    if sym.endswith("-USD"):
        sym = sym[:-4]
    elif sym.endswith("USDT") and len(sym) > 4:
        sym = sym[:-4]
    return sym


def detect_market(symbol: str) -> str:
    """自動判斷台股 (TW，含 00403A 等主動式 ETF)、加密貨幣 (CRYPTO) 或美股 (US)"""
    raw = symbol.strip().upper()
    sym = normalize_symbol(raw)
    if raw.endswith("-USD") or raw.endswith("USDT") or sym in CRYPTO_NAMES:
        return "CRYPTO"
    if re.match(r"^\d{4,6}[A-Z]?$", sym):
        return "TW"
    return "US"


@dataclass
class RiskConfig:
    tw_max_order_amount: float = 500000.0
    tw_max_order_qty: float = 20.0
    tw_allowed_symbols: tuple = (
        "2330", "2317", "2454", "2881", "2882",
        "0050", "0056", "00878", "00919", "006208", "00679B", "00687B",
        "00400A", "00401A", "00402A", "00403A", "00404A", "00980A", "00981A", "00982A",
    )
    us_max_order_amount: float = 15000.0
    us_max_order_qty: float = 100.0
    us_allowed_symbols: tuple = (
        "NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "TSLA", "TSM", "VOO", "QQQ", "SPY", "BTC", "ETH",
        "PL", "CRWV", "ONDS", "SPCX",
    )
    max_price_deviation: float = 0.05


class RiskGuard:
    def __init__(self, config: RiskConfig | None = None):
        self.config = config or RiskConfig()

    def check_order(
        self,
        symbol: str,
        market: str,
        action: str,
        price: float,
        quantity: float,
        market_price: float | None,
    ) -> tuple[bool, str]:
        sym = normalize_symbol(symbol)
        if price <= 0 or quantity <= 0:
            return False, "委託價格與數量必須大於 0。"

        if market == "TW":
            order_amount = price * quantity * 1000.0
            if self.config.tw_allowed_symbols and sym not in self.config.tw_allowed_symbols:
                return False, f"台股代號 {sym} 不在目前風控白名單內（可至「⚙️ 設定」分頁新增白名單）。"
            if quantity > self.config.tw_max_order_qty:
                return False, f"台股單筆委託 {quantity} 張超過上限（{self.config.tw_max_order_qty} 張）。"
            if order_amount > self.config.tw_max_order_amount:
                return False, f"台股單筆金額 ${order_amount:,.0f} TWD 超過上限（${self.config.tw_max_order_amount:,.0f} TWD）。"
        else:
            order_amount = price * quantity
            if self.config.us_allowed_symbols and sym not in self.config.us_allowed_symbols:
                return False, f"代號 {sym} 不在目前風控白名單內（可至「⚙️ 設定」分頁新增白名單）。"
            if quantity > self.config.us_max_order_qty:
                return False, f"單筆委託 {quantity} 單位超過上限（{self.config.us_max_order_qty}）。"
            if order_amount > self.config.us_max_order_amount:
                return False, f"單筆金額 ${order_amount:,.2f} USD 超過上限（${self.config.us_max_order_amount:,.2f} USD）。"

        if market_price and market_price > 0:
            dev = abs(price - market_price) / market_price
            if dev > self.config.max_price_deviation:
                return (
                    False,
                    f"委託價 {price} 偏離目前市價 {market_price} 達 {dev*100:.1f}%，超過安全上限 {self.config.max_price_deviation*100:.0f}%。",
                )
        return True, "OK"


class PortfolioManager:
    def __init__(self, ledger_path: str = "yuanta_portfolio_ledger.json"):
        self.ledger_path = Path(ledger_path)
        self._bootstrap_ledger()

    def _bootstrap_ledger(self) -> None:
        """啟動時若本地無帳本或為空，依序嘗試從 Streamlit Secrets / GitHub Repo 自動還原，避免重啟資料丟失"""
        cur = self._read_local_file()
        if cur and cur.get("holdings"):
            return

        # 1. 嘗試從 Secrets 的 PORTFOLIO_BACKUP_JSON 還原
        secret_backup = get_secret("PORTFOLIO_BACKUP_JSON")
        if secret_backup:
            try:
                parsed = json.loads(secret_backup)
                if isinstance(parsed, dict) and parsed.get("holdings"):
                    self._write_local_file(parsed)
                    return
            except Exception:
                pass

        # 2. 嘗試從 GitHub Repo 讀取最新備份檔
        gh_data = self._pull_from_github()
        if gh_data and gh_data.get("holdings"):
            self._write_local_file(gh_data)
            return

        if not self.ledger_path.exists():
            self._write_local_file({"updated_at": "", "holdings": {}, "trade_history": []})

    def _read_local_file(self) -> dict | None:
        try:
            if self.ledger_path.exists():
                data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "holdings" in data:
                    data.setdefault("trade_history", [])
                    return data
        except Exception:
            pass
        return None

    def _write_local_file(self, data: dict) -> None:
        data["updated_at"] = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M:%S")
        self.ledger_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _pull_from_github(self) -> dict | None:
        token = get_secret("GITHUB_TOKEN")
        repo = get_secret("GITHUB_REPO", "yuhshinhsieh-cloud/-stock")
        if not token or not repo:
            return None
        url = f"https://api.github.com/repos/{repo}/contents/yuanta_portfolio_ledger.json"
        try:
            resp = requests.get(
                url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                timeout=6,
            )
            if resp.status_code == 200:
                content_b64 = resp.json().get("content", "")
                raw_json = base64.b64decode(content_b64).decode("utf-8")
                parsed = json.loads(raw_json)
                if isinstance(parsed, dict) and "holdings" in parsed:
                    parsed.setdefault("trade_history", [])
                    return parsed
        except Exception:
            pass
        return None

    def _push_to_github(self, data: dict) -> tuple[bool, str]:
        """若已設定 GITHUB_TOKEN，每次帳務異動自動同步回 GitHub 倉庫，重啟永不丟失"""
        token = get_secret("GITHUB_TOKEN")
        repo = get_secret("GITHUB_REPO", "yuhshinhsieh-cloud/-stock")
        if not token or not repo:
            return False, "未設定 GITHUB_TOKEN"
        url = f"https://api.github.com/repos/{repo}/contents/yuanta_portfolio_ledger.json"
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
        try:
            sha = None
            get_resp = requests.get(url, headers=headers, timeout=6)
            if get_resp.status_code == 200:
                sha = get_resp.json().get("sha")
            payload = {
                "message": f"Auto backup portfolio ledger ({data.get('updated_at', '')})",
                "content": base64.b64encode(
                    json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
                ).decode("ascii"),
            }
            if sha:
                payload["sha"] = sha
            put_resp = requests.put(url, headers=headers, json=payload, timeout=8)
            if put_resp.status_code in (200, 201):
                return True, "已同步備份至 GitHub"
            return False, f"GitHub 同步失敗 ({put_resp.status_code})"
        except Exception as e:
            return False, f"GitHub 連線異常: {e}"

    def load_raw_ledger(self) -> dict:
        data = self._read_local_file()
        if data is not None:
            # 自動修正歷史誤判的台股代號市場別（例如 00403A）
            changed = False
            for sym, info in data.get("holdings", {}).items():
                true_mkt = detect_market(sym)
                if true_mkt == "TW" and info.get("market") != "TW":
                    info["market"] = "TW"
                    changed = True
            if changed:
                self._write_local_file(data)
            return data
        return {"updated_at": "", "holdings": {}, "trade_history": []}

    def save_raw_ledger(self, data: dict) -> tuple[bool, str]:
        self._write_local_file(data)
        return self._push_to_github(data)

    def upsert_holding_direct(
        self, symbol: str, quantity: float, avg_cost: float, market: str | None = None
    ) -> dict:
        """直接新增或修改單筆持股（或數量填 0 刪除），並自動同步雲端備份"""
        sym = normalize_symbol(symbol)
        if not sym:
            return {"status": "error", "message": "請輸入有效的股票或 ETF 代號"}
        mkt = market if market in ("TW", "US", "CRYPTO") else detect_market(sym)
        ledger = self.load_raw_ledger()
        holdings = ledger["holdings"]

        if quantity <= 0:
            removed = holdings.pop(sym, None)
            gh_ok, gh_msg = self.save_raw_ledger(ledger)
            return {
                "status": "deleted" if removed else "not_found",
                "symbol": sym,
                "cloud_sync": gh_msg if gh_ok else "本地已更新（建議於設定頁複製備份碼）",
            }

        if avg_cost <= 0:
            return {"status": "error", "message": "成本均價必須大於 0"}

        holdings[sym] = {
            "market": mkt,
            "quantity": round(float(quantity), 6),
            "avg_cost": round(float(avg_cost), 4),
        }
        ledger["trade_history"].append(
            {
                "time": datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M:%S"),
                "symbol": sym,
                "market": mkt,
                "action": "Set",
                "price": round(float(avg_cost), 4),
                "quantity": round(float(quantity), 6),
                "fee": 0.0,
            }
        )
        gh_ok, gh_msg = self.save_raw_ledger(ledger)
        return {
            "status": "saved",
            "symbol": sym,
            "market": mkt,
            "quantity": holdings[sym]["quantity"],
            "avg_cost": holdings[sym]["avg_cost"],
            "cloud_sync": gh_msg if gh_ok else "本地已儲存（建議於設定頁複製備份碼以防重啟遺失）",
        }

    def record_trade(
        self, symbol: str, action: str, price: float, quantity: float, fee: float = 0.0
    ) -> dict:
        sym = normalize_symbol(symbol)
        market = detect_market(sym)
        act = action.strip().capitalize()
        if act not in ("Buy", "Sell"):
            return {"status": "error", "message": "交易方向必須為 Buy 或 Sell"}
        if price <= 0 or quantity <= 0:
            return {"status": "error", "message": "價格與數量必須大於 0"}

        ledger = self.load_raw_ledger()
        holdings = ledger["holdings"]
        cur = holdings.get(sym, {"market": market, "quantity": 0.0, "avg_cost": 0.0})
        old_qty = float(cur.get("quantity", 0.0))
        old_cost = float(cur.get("avg_cost", 0.0))

        unit_multiplier = 1000.0 if market == "TW" else 1.0
        fee_per_unit = (fee / (quantity * unit_multiplier)) if quantity > 0 else 0.0

        if act == "Buy":
            new_qty = old_qty + quantity
            effective_buy_price = price + fee_per_unit
            new_avg = ((old_qty * old_cost) + (quantity * effective_buy_price)) / new_qty if new_qty > 0 else 0.0
            holdings[sym] = {
                "market": market,
                "quantity": round(new_qty, 6),
                "avg_cost": round(new_avg, 4),
            }
        else:
            if quantity > old_qty + 1e-6:
                return {"status": "error", "message": f"賣出數量 ({quantity}) 超過目前庫存 ({old_qty})"}
            new_qty = round(old_qty - quantity, 6)
            if new_qty <= 1e-6:
                holdings.pop(sym, None)
            else:
                holdings[sym] = {
                    "market": market,
                    "quantity": new_qty,
                    "avg_cost": round(old_cost, 4),
                }

        ledger["trade_history"].append(
            {
                "time": datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M:%S"),
                "symbol": sym,
                "market": market,
                "action": act,
                "price": price,
                "quantity": quantity,
                "fee": fee,
            }
        )
        gh_ok, gh_msg = self.save_raw_ledger(ledger)
        return {
            "status": "updated",
            "symbol": sym,
            "market": market,
            "action": act,
            "remaining_quantity": holdings.get(sym, {}).get("quantity", 0.0),
            "avg_cost": holdings.get(sym, {}).get("avg_cost", 0.0),
            "cloud_sync": gh_msg if gh_ok else "本地已更新",
        }

    def import_from_csv(self, file_bytes: bytes, dry_run: bool = False) -> dict:
        text = None
        for enc in ("utf-8-sig", "cp950", "big5", "utf-8"):
            try:
                text = file_bytes.decode(enc)
                break
            except Exception:
                continue
        if text is None:
            return {"status": "error", "message": "無法辨識 CSV 編碼，請儲存為 UTF-8 或 Big5 格式。"}

        lines = [line for line in text.splitlines() if line.strip()]
        header_idx = 0
        for idx, line in enumerate(lines[:10]):
            if any(k in line for k in ("代號", "代碼", "Symbol", "Ticker", "股號")):
                header_idx = idx
                break

        try:
            df = pd.read_csv(io.StringIO("\n".join(lines[header_idx:])))
        except Exception as e:
            return {"status": "error", "message": f"CSV 解析失敗：{e}"}

        cols = {str(c).strip(): c for c in df.columns}
        sym_col = next((c for k, c in cols.items() if any(w in k for w in ("代號", "代碼", "股號", "Symbol", "Ticker"))), None)
        qty_col = next((c for k, c in cols.items() if any(w in k for w in ("股數", "張數", "庫存", "數量", "Qty", "Shares", "Quantity"))), None)
        cost_col = next((c for k, c in cols.items() if any(w in k for w in ("均價", "成本", "買進價", "Avg", "Cost", "Price"))), None)

        if not sym_col or not qty_col or not cost_col:
            return {
                "status": "error",
                "message": f"找不到必要欄位（需包含代號、數量、成本均價），目前偵測欄位：{list(df.columns)}",
            }

        parsed_holdings: dict[str, dict] = {}
        qty_header_name = str(qty_col)
        is_share_unit = "股" in qty_header_name and "張" not in qty_header_name

        for _, row in df.iterrows():
            raw_sym = str(row.get(sym_col, "")).strip().replace('="', "").replace('"', "").upper()
            if not raw_sym or raw_sym in ("NAN", "NONE", "合計", "總計"):
                continue
            sym = normalize_symbol(raw_sym)
            market = detect_market(sym)
            try:
                raw_q = float(str(row.get(qty_col, "0")).replace(",", "").strip())
                raw_c = float(str(row.get(cost_col, "0")).replace(",", "").strip())
            except Exception:
                continue
            if raw_q <= 0 or raw_c <= 0:
                continue

            if market == "TW" and (is_share_unit or raw_q >= 100):
                qty = round(raw_q / 1000.0, 4)
            else:
                qty = round(raw_q, 4)

            parsed_holdings[sym] = {
                "market": market,
                "quantity": qty,
                "avg_cost": round(raw_c, 4),
            }

        if not parsed_holdings:
            return {"status": "error", "message": "CSV 中未解析出任何有效持股紀錄。"}

        if not dry_run:
            ledger = self.load_raw_ledger()
            ledger["holdings"] = parsed_holdings
            gh_ok, gh_msg = self.save_raw_ledger(ledger)
            return {
                "status": "synced",
                "count": len(parsed_holdings),
                "holdings": parsed_holdings,
                "cloud_sync": gh_msg if gh_ok else "本地已更新",
            }

        return {"status": "preview", "count": len(parsed_holdings), "holdings": parsed_holdings}


class UnifiedMobileAgentService:
    def __init__(self):
        self.portfolio = PortfolioManager()
        self.risk_guard = RiskGuard()
        self._yf_ticker_cache: dict[str, str] = {}
        self._meta_cache: dict[str, tuple[float, dict]] = {}
        self._ohlcv_cache: dict[str, tuple[float, pd.DataFrame, str]] = {}

    def _fetch_coinbase_candles(self, base_sym: str, interval: str) -> pd.DataFrame:
        """從 Coinbase 公開行情抓取加密貨幣即時 1分/5分/15分/60分/日 K線（無美東伺服器地區封鎖限制）"""
        gran_map = {"1m": 60, "5m": 300, "15m": 900, "60m": 3600, "1d": 86400}
        gran = gran_map.get(interval)
        if not gran:
            return pd.DataFrame()
        url = f"https://api.exchange.coinbase.com/products/{base_sym}-USD/candles"
        try:
            resp = requests.get(
                url,
                params={"granularity": gran},
                headers={"User-Agent": "YuantaAIMobile/1.0"},
                timeout=6,
            )
            if resp.status_code != 200:
                return pd.DataFrame()
            raw = resp.json()
            if not isinstance(raw, list) or len(raw) < 10:
                return pd.DataFrame()
            rows = []
            for item in reversed(raw):
                if len(item) >= 6:
                    ts = pd.to_datetime(int(item[0]), unit="s", utc=True).tz_convert("Asia/Taipei")
                    rows.append(
                        {
                            "Datetime": ts,
                            "Open": float(item[3]),
                            "High": float(item[2]),
                            "Low": float(item[1]),
                            "Close": float(item[4]),
                            "Volume": float(item[5]),
                        }
                    )
            df = pd.DataFrame(rows).set_index("Datetime")
            return df
        except Exception:
            return pd.DataFrame()

    def _resolve_yf_ticker_and_history(
        self, symbol: str, period: str = "1y", interval: str = "1d"
    ) -> tuple[str, pd.DataFrame]:
        """自動解析台股 (.TW/.TWO)、加密貨幣 (-USD) 與美股，支援 1m / 5m / 15m / 60m / 1d"""
        sym = normalize_symbol(symbol)
        market = detect_market(sym)
        now = time.time()

        ttl_map = {"1m": 2.0, "5m": 8.0, "15m": 15.0, "60m": 30.0, "1d": 90.0}
        ttl = ttl_map.get(interval, 60.0)
        cache_key = f"{sym}:{period}:{interval}"

        cached = self._ohlcv_cache.get(cache_key)
        if cached and (now - cached[0]) < ttl:
            return cached[2], cached[1].copy()

        if market == "CRYPTO":
            cb_df = self._fetch_coinbase_candles(sym, interval)
            if not cb_df.empty and len(cb_df) >= 15:
                yf_sym = f"{sym}-USD"
                self._yf_ticker_cache[sym] = yf_sym
                self._ohlcv_cache[cache_key] = (now, cb_df.copy(), yf_sym)
                return yf_sym, cb_df

        if market == "CRYPTO":
            candidates = [f"{sym}-USD"]
        elif market == "TW":
            candidates = [f"{sym}.TW", f"{sym}.TWO"]
        else:
            candidates = [sym]

        if sym in self._yf_ticker_cache:
            pref = self._yf_ticker_cache[sym]
            candidates = [pref] + [c for c in candidates if c != pref]

        for yf_sym in candidates:
            try:
                tk = yf.Ticker(yf_sym)
                df = tk.history(period=period, interval=interval, auto_adjust=False)
                if df is not None and not df.empty and len(df) >= 1:
                    df = df.dropna(subset=["Close"]).copy()
                    if df.index.tz is not None:
                        target_tz = "America/New_York" if market == "US" else "Asia/Taipei"
                        df.index = df.index.tz_convert(target_tz)
                    self._yf_ticker_cache[sym] = yf_sym
                    self._ohlcv_cache[cache_key] = (now, df.copy(), yf_sym)
                    return yf_sym, df
            except Exception:
                continue

        return candidates[0], pd.DataFrame()

    def _get_stock_metadata(self, symbol: str, yf_sym: str) -> dict:
        sym = normalize_symbol(symbol)
        market = detect_market(sym)
        now = time.time()

        cached = self._meta_cache.get(sym)
        if cached and (now - cached[0]) < 600:
            return cached[1]

        if market == "CRYPTO":
            known_name = CRYPTO_NAMES.get(sym, f"{sym} 加密貨幣")
            ex_label = "24H 加密現貨 (USD)"
        elif market == "TW":
            known_name = TW_STOCK_NAMES.get(sym)
            ex_label = "上市 (TWSE)" if yf_sym.endswith(".TW") else "上櫃 (TPEx)"
        else:
            known_name = US_STOCK_NAMES.get(sym)
            ex_label = "美股 (US)"

        meta = {
            "name": known_name or sym,
            "exchange": ex_label,
            "sector": "加密數位資產" if market == "CRYPTO" else "—",
            "pe_ratio": None,
            "pb_ratio": None,
            "dividend_yield_pct": None,
            "market_cap": None,
            "high_52w": None,
            "low_52w": None,
        }

        try:
            info = yf.Ticker(yf_sym).info or {}
            if not known_name:
                raw_name = info.get("shortName") or info.get("longName")
                if raw_name:
                    meta["name"] = str(raw_name)
            if info.get("sector"):
                meta["sector"] = str(info["sector"])
            if info.get("trailingPE"):
                meta["pe_ratio"] = round(float(info["trailingPE"]), 2)
            elif info.get("forwardPE"):
                meta["pe_ratio"] = round(float(info["forwardPE"]), 2)
            if info.get("priceToBook"):
                meta["pb_ratio"] = round(float(info["priceToBook"]), 2)
            if info.get("dividendYield") is not None:
                dy = float(info["dividendYield"])
                meta["dividend_yield_pct"] = round(dy * 100 if dy < 0.35 else dy, 2)
            if info.get("marketCap"):
                meta["market_cap"] = int(info["marketCap"])
            if info.get("fiftyTwoWeekHigh"):
                meta["high_52w"] = round(float(info["fiftyTwoWeekHigh"]), 2)
            if info.get("fiftyTwoWeekLow"):
                meta["low_52w"] = round(float(info["fiftyTwoWeekLow"]), 2)
        except Exception:
            pass

        self._meta_cache[sym] = (now, meta)
        return meta

    def get_usd_twd_rate(self) -> float:
        try:
            _, df = self._resolve_yf_ticker_and_history("TWD=X", period="5d", interval="1d")
            if not df.empty:
                return round(float(df["Close"].iloc[-1]), 3)
        except Exception:
            pass
        return 32.5

    def get_quote(self, symbol: str) -> dict:
        sym = normalize_symbol(symbol)
        market = detect_market(sym)
        yf_sym, df = self._resolve_yf_ticker_and_history(sym, period="1y", interval="1d")
        if df.empty:
            return {"status": "error", "message": f"查無代號 {sym} 的報價資料。"}

        meta = self._get_stock_metadata(sym, yf_sym)
        latest = df.iloc[-1]
        prev_close = float(df["Close"].iloc[-2]) if len(df) >= 2 else float(latest["Open"])
        close_p = float(latest["Close"])
        open_p = float(latest["Open"])
        high_p = float(latest["High"])
        low_p = float(latest["Low"])
        vol = float(latest["Volume"])
        day_chg = close_p - prev_close
        day_chg_pct = (day_chg / prev_close * 100.0) if prev_close > 0 else 0.0
        amp_pct = ((high_p - low_p) / prev_close * 100.0) if prev_close > 0 else 0.0

        high_52w = meta["high_52w"] or round(float(df["High"].max()), 2)
        low_52w = meta["low_52w"] or round(float(df["Low"].min()), 2)
        pos_52w = round(((close_p - low_52w) / (high_52w - low_52w) * 100.0), 1) if high_52w > low_52w else 50.0

        res = {
            "status": "success",
            "symbol": sym,
            "name": meta["name"],
            "yf_ticker": yf_sym,
            "market": market,
            "exchange": meta["exchange"],
            "currency": "TWD" if market == "TW" else "USD",
            "price": round(close_p, 2),
            "open": round(open_p, 2),
            "high": round(high_p, 2),
            "low": round(low_p, 2),
            "prev_close": round(prev_close, 2),
            "day_change": round(day_chg, 2),
            "day_change_pct": round(day_chg_pct, 2),
            "amplitude_pct": round(amp_pct, 2),
            "volume": round(vol, 2) if market == "CRYPTO" else int(vol),
            "volume_lots": round(vol / 1000.0, 1) if market == "TW" else (round(vol, 2) if market == "CRYPTO" else int(vol)),
            "volume_unit": "張" if market == "TW" else ("顆" if market == "CRYPTO" else "股"),
            "sector": meta["sector"],
            "pe_ratio": meta["pe_ratio"],
            "pb_ratio": meta["pb_ratio"],
            "dividend_yield_pct": meta["dividend_yield_pct"],
            "high_52w": high_52w,
            "low_52w": low_52w,
            "pos_52w_pct": pos_52w,
        }
        return _clean_json(res)

    def get_intraday_or_daily_chart_data(self, symbol: str, interval: str = "1m") -> dict:
        """支援 1分K (1m) / 5分K (5m) / 15分K (15m) / 60分K (60m) / 日K (1d) 的即時看盤與全套技術指標"""
        sym = normalize_symbol(symbol)
        market = detect_market(sym)
        valid_intervals = {"1m": "5d", "5m": "1mo", "15m": "1mo", "60m": "3mo", "1d": "1y"}
        if interval not in valid_intervals:
            interval = "1d"
        period = "1d" if (market == "CRYPTO" and interval == "1m") else valid_intervals[interval]

        yf_sym, df = self._resolve_yf_ticker_and_history(sym, period=period, interval=interval)
        if df.empty or len(df) < 5:
            return {
                "status": "error",
                "message": f"查無 {sym} 的 {interval} K線資料（新掛牌 ETF 或休市時可先切換至「📅 日K」查看）。",
            }

        meta = self._get_stock_metadata(sym, yf_sym)
        df = df.copy()

        df["MA5"] = df["Close"].rolling(5).mean()
        df["MA10"] = df["Close"].rolling(10).mean()
        df["MA20"] = df["Close"].rolling(20).mean()
        df["MA60"] = df["Close"].rolling(60).mean()

        bb_std = df["Close"].rolling(20).std()
        df["BB_UPPER"] = df["MA20"] + 2.0 * bb_std
        df["BB_LOWER"] = df["MA20"] - 2.0 * bb_std

        delta = df["Close"].diff()
        gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        rs = gain / loss.replace(0, np.nan)
        df["RSI14"] = 100.0 - (100.0 / (1.0 + rs))

        low_9 = df["Low"].rolling(9).min()
        high_9 = df["High"].rolling(9).max()
        rsv = ((df["Close"] - low_9) / (high_9 - low_9).replace(0, np.nan) * 100.0).fillna(50.0)
        k_vals, d_vals = [50.0], [50.0]
        for r in rsv.iloc[1:]:
            k_now = (2.0 / 3.0) * k_vals[-1] + (1.0 / 3.0) * float(r)
            d_now = (2.0 / 3.0) * d_vals[-1] + (1.0 / 3.0) * k_now
            k_vals.append(k_now)
            d_vals.append(d_now)
        df["K9"] = k_vals
        df["D9"] = d_vals

        ema12 = df["Close"].ewm(span=12, adjust=False).mean()
        ema26 = df["Close"].ewm(span=26, adjust=False).mean()
        df["DIF"] = ema12 - ema26
        df["MACD_SIG"] = df["DIF"].ewm(span=9, adjust=False).mean()
        df["MACD_OSC"] = df["DIF"] - df["MACD_SIG"]
        df["VOL_MA5"] = df["Volume"].rolling(5).mean()

        latest = df.iloc[-1]
        prev = df.iloc[-2] if len(df) >= 2 else latest
        close_p = float(latest["Close"])
        prev_close = float(prev["Close"])
        bar_chg = close_p - prev_close
        bar_chg_pct = (bar_chg / prev_close * 100.0) if prev_close > 0 else 0.0

        if interval == "1d":
            ref_close = prev_close
        else:
            last_date = df.index[-1].date()
            prev_day_bars = df[df.index.date < last_date]
            if not prev_day_bars.empty:
                ref_close = float(prev_day_bars["Close"].iloc[-1])
            else:
                ref_close = float(df["Open"].iloc[0])

        day_chg = close_p - ref_close
        day_chg_pct = (day_chg / ref_close * 100.0) if ref_close > 0 else 0.0

        ma5 = float(latest["MA5"]) if pd.notna(latest["MA5"]) else close_p
        ma10 = float(latest["MA10"]) if pd.notna(latest["MA10"]) else close_p
        ma20 = float(latest["MA20"]) if pd.notna(latest["MA20"]) else close_p
        ma60 = float(latest["MA60"]) if pd.notna(latest["MA60"]) else ma20
        rsi14 = float(latest["RSI14"]) if pd.notna(latest["RSI14"]) else 50.0
        k9 = float(latest["K9"])
        d9 = float(latest["D9"])
        prev_k9 = float(prev["K9"])
        prev_d9 = float(prev["D9"])
        dif = float(latest["DIF"])
        macd_sig = float(latest["MACD_SIG"])
        macd_osc = float(latest["MACD_OSC"])
        bb_up = float(latest["BB_UPPER"]) if pd.notna(latest["BB_UPPER"]) else close_p * 1.02
        bb_low = float(latest["BB_LOWER"]) if pd.notna(latest["BB_LOWER"]) else close_p * 0.98

        vol_now = float(latest["Volume"])
        vol_ma5 = float(latest["VOL_MA5"]) if pd.notna(latest["VOL_MA5"]) and latest["VOL_MA5"] > 0 else vol_now
        vol_ratio = round(vol_now / vol_ma5, 2) if vol_ma5 > 0 else 1.0

        if close_p > ma5 > ma20 > ma60:
            trend = "短線多頭排列（站穩均線之上）"
        elif close_p > ma20 and ma20 >= ma60:
            trend = "偏多格局（站穩 20MA 支撐）"
        elif close_p < ma5 < ma20 < ma60:
            trend = "短線空頭排列（均線反壓）"
        elif close_p < ma20 and close_p > ma60:
            trend = "回測整理（20MA 壓回、60MA 有守）"
        else:
            trend = "區間震盪（觀察 20MA 突破方向）"

        if k9 > 80:
            kd_desc = "高檔超買區"
        elif k9 < 20:
            kd_desc = "低檔超賣區"
        elif prev_k9 <= prev_d9 and k9 > d9:
            kd_desc = "黃金交叉轉強"
        elif prev_k9 >= prev_d9 and k9 < d9:
            kd_desc = "死亡交叉轉弱"
        else:
            kd_desc = "K > D 偏多" if k9 >= d9 else "K < D 偏空"

        if dif > 0 and macd_osc > 0:
            macd_desc = "零軸上紅柱擴大"
        elif dif > 0 and macd_osc <= 0:
            macd_desc = "零軸上紅柱收斂"
        elif dif <= 0 and macd_osc > 0:
            macd_desc = "零軸下翻紅反彈"
        else:
            macd_desc = "零軸下綠柱主導"

        rsi_desc = "短線過熱" if rsi14 >= 75 else ("超跌區間" if rsi14 <= 25 else ("偏多強勢" if rsi14 >= 55 else ("偏弱整理" if rsi14 <= 45 else "中性平衡")))
        vol_desc = "明顯爆量" if vol_ratio >= 1.8 else ("溫和放量" if vol_ratio >= 1.2 else ("量縮觀望" if vol_ratio <= 0.7 else "量能平穩"))

        ma20_bias = (close_p - ma20) / ma20 * 100.0 if ma20 > 0 else 0.0
        ma60_bias = (close_p - ma60) / ma60 * 100.0 if ma60 > 0 else 0.0

        recent_60 = df.tail(60)
        swing_low_20 = float(df.tail(20)["Low"].min())
        swing_low_60 = float(recent_60["Low"].min())
        swing_high_20 = float(df.tail(20)["High"].max())
        swing_high_60 = float(recent_60["High"].max())

        cand_supports = [
            ("20MA 均線支撐", ma20),
            ("60MA 均線支撐", ma60),
            ("近20根波段低點", swing_low_20),
            ("布林通道下軌", bb_low),
            ("近60根波段低點", swing_low_60),
        ]
        cand_resistances = [
            ("20MA 均線反壓", ma20),
            ("近20根波段高點", swing_high_20),
            ("布林通道上軌", bb_up),
            ("60MA 均線反壓", ma60),
            ("近60根波段高點", swing_high_60),
        ]

        min_gap = 0.0015 if interval != "1d" else 0.008
        supports = []
        seen_s = []
        for label, lvl in sorted(cand_supports, key=lambda x: x[1], reverse=True):
            if 0 < lvl < close_p * 0.9995:
                if not any(abs(lvl - s) / close_p < min_gap for s in seen_s):
                    seen_s.append(lvl)
                    dist = (lvl - close_p) / close_p * 100.0
                    supports.append({"類型": label, "參考價位": round(lvl, 2), "距離現價": f"{dist:.2f}%"})

        resistances = []
        seen_r = []
        for label, lvl in sorted(cand_resistances, key=lambda x: x[1]):
            if lvl > close_p * 1.0005:
                if not any(abs(lvl - r) / close_p < min_gap for r in seen_r):
                    seen_r.append(lvl)
                    dist = (lvl - close_p) / close_p * 100.0
                    resistances.append({"類型": label, "參考價位": round(lvl, 2), "距離現價": f"+{dist:.2f}%"})

        high_52w = meta["high_52w"] or round(float(df["High"].max()), 2)
        low_52w = meta["low_52w"] or round(float(df["Low"].min()), 2)
        pos_52w = round(((close_p - low_52w) / (high_52w - low_52w) * 100.0), 1) if high_52w > low_52w else 50.0

        last_bar_time = df.index[-1].strftime("%Y-%m-%d %H:%M" if interval != "1d" else "%Y-%m-%d")

        analysis = _clean_json(
            {
                "symbol": sym,
                "name": meta["name"],
                "yf_ticker": yf_sym,
                "market": market,
                "interval": interval,
                "last_bar_time": last_bar_time,
                "exchange": meta["exchange"],
                "currency": "TWD" if market == "TW" else "USD",
                "latest_close": round(close_p, 2),
                "open": round(float(latest["Open"]), 2),
                "high": round(float(latest["High"]), 2),
                "low": round(float(latest["Low"]), 2),
                "prev_close": round(ref_close, 2),
                "day_change": round(day_chg, 2),
                "day_change_pct": round(day_chg_pct, 2),
                "bar_change": round(bar_chg, 2),
                "bar_change_pct": round(bar_chg_pct, 2),
                "volume_lots": round(vol_now / 1000.0, 1) if market == "TW" else (round(vol_now, 3) if market == "CRYPTO" else int(vol_now)),
                "volume_unit": "張" if market == "TW" else ("顆" if market == "CRYPTO" else "股"),
                "vol_ratio": vol_ratio,
                "vol_interpretation": vol_desc,
                "trend_structure": trend,
                "indicators": {
                    "MA5": round(ma5, 2),
                    "MA10": round(ma10, 2),
                    "MA20": round(ma20, 2),
                    "MA60": round(ma60, 2),
                    "MA20_bias_pct": f"{ma20_bias:+.2f}%",
                    "MA60_bias_pct": f"{ma60_bias:+.2f}%",
                    "RSI_14": round(rsi14, 1),
                    "RSI_interpretation": rsi_desc,
                    "K9": round(k9, 1),
                    "D9": round(d9, 1),
                    "KD_interpretation": kd_desc,
                    "DIF": round(dif, 2),
                    "MACD_signal": round(macd_sig, 2),
                    "MACD_osc": round(macd_osc, 2),
                    "MACD_interpretation": macd_desc,
                    "BB_upper": round(bb_up, 2),
                    "BB_lower": round(bb_low, 2),
                },
                "fundamentals": {
                    "sector": meta["sector"],
                    "pe_ratio": meta["pe_ratio"],
                    "pb_ratio": meta["pb_ratio"],
                    "dividend_yield_pct": meta["dividend_yield_pct"],
                    "high_52w": high_52w,
                    "low_52w": low_52w,
                    "pos_52w_pct": pos_52w,
                },
                "support_levels_nearest_first": supports[:3],
                "resistance_levels_nearest_first": resistances[:3],
            }
        )

        return {
            "status": "success",
            "analysis": analysis,
            "ohlcv_df": df.tail(150),
        }

    def get_chart_data(self, symbol: str) -> dict:
        return self.get_intraday_or_daily_chart_data(symbol, interval="1d")

    def get_technical_indicators(self, symbol: str) -> dict:
        res = self.get_chart_data(symbol)
        if res.get("status") != "success":
            return _clean_json(res)
        return _clean_json({"status": "success", "data": res["analysis"]})

    def get_inventory(self) -> dict:
        ledger = self.portfolio.load_raw_ledger()
        raw_holdings = ledger.get("holdings", {})
        usd_twd = self.get_usd_twd_rate()

        items = []
        total_val_twd = 0.0
        total_cost_twd = 0.0

        for sym, info in raw_holdings.items():
            # 強制以 detect_market 校正台股代號（如 00403A）
            detected = detect_market(sym)
            market = "TW" if detected == "TW" else (info.get("market") or detected)
            qty = float(info.get("quantity", 0.0))
            avg_cost = float(info.get("avg_cost", 0.0))
            if qty <= 0:
                continue

            q = self.get_quote(sym)
            cur_price = float(q["price"]) if q.get("status") == "success" else avg_cost
            default_name = CRYPTO_NAMES.get(sym, sym) if market == "CRYPTO" else (
                TW_STOCK_NAMES.get(sym, sym) if market == "TW" else US_STOCK_NAMES.get(sym, sym)
            )
            stock_name = q.get("name", default_name) if q.get("status") == "success" else default_name
            day_chg_pct = float(q.get("day_change_pct", 0.0)) if q.get("status") == "success" else 0.0

            if market == "TW":
                mv_local = cur_price * qty * 1000.0
                cost_local = avg_cost * qty * 1000.0
                pnl_local = mv_local - cost_local
                mv_twd = mv_local
                cost_twd = cost_local
            else:
                mv_local = cur_price * qty
                cost_local = avg_cost * qty
                pnl_local = mv_local - cost_local
                mv_twd = mv_local * usd_twd
                cost_twd = cost_local * usd_twd

            pnl_pct = (pnl_local / cost_local * 100.0) if cost_local > 0 else 0.0
            total_val_twd += mv_twd
            total_cost_twd += cost_twd

            broker_label = "元大台股" if market == "TW" else ("加密現貨" if market == "CRYPTO" else "元大複委託")
            unit_label = "張" if market == "TW" else ("顆" if market == "CRYPTO" else "股")

            items.append(
                {
                    "symbol": sym,
                    "name": stock_name,
                    "market": market,
                    "broker": broker_label,
                    "unit": unit_label,
                    "quantity": round(qty, 4),
                    "avg_cost": round(avg_cost, 2),
                    "current_price": round(cur_price, 2),
                    "day_change_pct": round(day_chg_pct, 2),
                    "market_value_local": round(mv_local, 2),
                    "market_value_twd": round(mv_twd, 0),
                    "unrealized_pnl_local": round(pnl_local, 2),
                    "unrealized_pnl_pct": round(pnl_pct, 2),
                }
            )

        for it in items:
            w = (it["market_value_twd"] / total_val_twd * 100.0) if total_val_twd > 0 else 0.0
            it["portfolio_weight_pct"] = f"{w:.1f}%"

        total_pnl_twd = total_val_twd - total_cost_twd
        total_pnl_pct = (total_pnl_twd / total_cost_twd * 100.0) if total_cost_twd > 0 else 0.0

        return _clean_json(
            {
                "status": "success",
                "live_usd_twd_rate": usd_twd,
                "total_portfolio_value_twd": round(total_val_twd, 0),
                "total_cost_twd": round(total_cost_twd, 0),
                "total_unrealized_pnl_twd": round(total_pnl_twd, 0),
                "total_unrealized_pnl_pct": round(total_pnl_pct, 2),
                "holdings": items,
            }
        )

    def get_masked_inventory_for_ai(self) -> dict:
        inv = self.get_inventory()
        masked_list = [
            {
                "symbol": h["symbol"],
                "name": h["name"],
                "market": h["market"],
                "broker": h["broker"],
                "avg_cost": h["avg_cost"],
                "current_price": h["current_price"],
                "day_change_pct": h["day_change_pct"],
                "unrealized_pnl_pct": h["unrealized_pnl_pct"],
                "portfolio_weight_pct": h["portfolio_weight_pct"],
            }
            for h in inv.get("holdings", [])
        ]
        return _clean_json(
            {
                "status": "success",
                "privacy_note": "已自動遮罩實際持股數量與總資產金額，僅提供佔比與報酬率供投顧分析。",
                "holdings_count": len(masked_list),
                "total_unrealized_pnl_pct": inv.get("total_unrealized_pnl_pct", 0.0),
                "holdings": masked_list,
            }
        )

    def prepare_yuanta_order_ticket(
        self, symbol: str, action: str, price: float, quantity: float
    ) -> dict:
        sym = normalize_symbol(symbol)
        market = detect_market(sym)
        act = action.strip().capitalize()
        if act not in ("Buy", "Sell"):
            return {"status": "error", "message": "買賣方向請填 Buy 或 Sell"}

        q = self.get_quote(sym)
        if q.get("status") != "success":
            return {"status": "error", "message": q.get("message", f"無法取得 {sym} 市價")}

        mkt_price = float(q["price"])
        ok, reason = self.risk_guard.check_order(sym, market, act, price, quantity, mkt_price)
        if not ok:
            return {"status": "blocked_by_risk_guard", "reason": reason}

        est_amount = price * quantity * (1000.0 if market == "TW" else 1.0)
        unit_label = "張" if market == "TW" else ("顆" if market == "CRYPTO" else "股")
        ticket = {
            "交易平台": "元大證券 - 投資先生 App" if market != "CRYPTO" else "加密貨幣交易所",
            "帳戶別": "台股現貨帳戶" if market == "TW" else ("現貨交易帳戶" if market == "CRYPTO" else "海外複委託（美股）"),
            "交易標的": f"{sym} ({q.get('name', sym)})",
            "買賣方向": "買進 (Buy)" if act == "Buy" else "賣出 (Sell)",
            "委託條件": "限價 (ROD)",
            "委託價格": f"{price} {'TWD' if market == 'TW' else 'USD'}",
            "委託數量": f"{quantity} {unit_label}",
            "目前參考市價": f"{mkt_price} {'TWD' if market == 'TW' else 'USD'}",
            "預估交易金額": f"${est_amount:,.2f} {'TWD' if market == 'TW' else 'USD'}",
        }
        return _clean_json({"status": "ready", "ticket": ticket})

    def record_trade_execution(
        self, symbol: str, action: str, price: float, quantity: float, fee: float = 0.0
    ) -> dict:
        return _clean_json(self.portfolio.record_trade(symbol, action, price, quantity, fee))

    def send_line_brief(self, market: str = "TW") -> tuple[bool, str]:
        token = get_secret("LINE_CHANNEL_ACCESS_TOKEN")
        user_id = get_secret("LINE_USER_ID")
        if not token or not user_id:
            return False, "尚未設定 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_USER_ID（可至 Streamlit Secrets 填入）。"

        inv = self.get_inventory()
        mkt_holdings = [h for h in inv.get("holdings", []) if h["market"] == market]
        title = "🇹🇼 元大台股盤前庫存快報" if market == "TW" else "🇺🇸 元大美股盤前庫存快報"
        now_str = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M")

        lines = [f"{title} ({now_str})", "━━━━━━━━━━━━━━"]
        if not mkt_holdings:
            lines.append(f"目前尚無{'台股' if market == 'TW' else '美股'}持股紀錄。")
        else:
            for h in mkt_holdings:
                ta_res = self.get_chart_data(h["symbol"])
                trend_hint = ""
                if ta_res.get("status") == "success":
                    ind = ta_res["analysis"]["indicators"]
                    trend_hint = f" | 月線:{ind['MA20']} KD({ind['K9']}/{ind['D9']})"
                lines.append(
                    f"• {h['symbol']} {h['name']}: 現價 {h['current_price']} ({h['unrealized_pnl_pct']:+.2f}%){trend_hint}"
                )

        msg_text = "\n".join(lines)
        try:
            resp = requests.post(
                "https://api.line.me/v2/bot/message/push",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "to": user_id,
                    "messages": [{"type": "text", "text": msg_text[:4900]}],
                },
                timeout=12,
            )
            if resp.status_code == 200:
                return True, f"✅ 已成功發送 {title} 至您的 LINE！"
            return False, f"❌ LINE API 回傳錯誤 ({resp.status_code})：{resp.text}"
        except Exception as e:
            return False, f"❌ 發送失敗：{e}"
