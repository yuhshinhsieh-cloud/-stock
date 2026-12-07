import csv
import io
import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yfinance as yf
from dotenv import load_dotenv
from google import genai
from google.genai import types

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def get_secret(key: str, default: str = "") -> str:
    """同時支援環境變數 (.env) 與雲端平台 Secrets (st.secrets)"""
    val = os.getenv(key)
    if val is not None and str(val).strip() != "":
        return str(val).strip()
    try:
        import streamlit as st
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


@dataclass
class RiskConfig:
    # 台股風控參數（TWD / 張）
    tw_max_order_amount: float = 100000.0
    tw_max_order_qty: float = 2.0
    tw_allowed_symbols: tuple = ("2330", "2317", "2454", "0050", "0056", "00878", "00919")

    # 美股風控參數（USD / 股）
    us_max_order_amount: float = 3000.0
    us_max_order_qty: float = 30.0
    us_allowed_symbols: tuple = ("AAPL", "NVDA", "MSFT", "TSLA", "VOO", "QQQ", "TSM")

    # 價格偏離市價防呆上限（3%）
    max_price_deviation: float = 0.03


class RiskGuard:
    """硬性交易風控護欄"""

    def __init__(self, config: RiskConfig = None):
        self.config = config or RiskConfig()
        self._processed_requests: dict[str, float] = {}

    def validate_order(
        self,
        market: str,
        symbol: str,
        action: str,
        price: float,
        quantity: float,
        market_price: float,
        request_id: str,
    ) -> tuple[bool, str]:
        if request_id in self._processed_requests:
            return False, f"風控攔截：重複的委託試算編號 ({request_id})。"

        if action not in ("Buy", "Sell"):
            return False, f"風控攔截：無效的買賣方向 ({action})。"

        if quantity <= 0 or price <= 0:
            return False, "風控攔截：委託價格與數量必須大於 0。"

        if market == "TW":
            if symbol not in self.config.tw_allowed_symbols:
                return False, f"風控攔截：台股標的 {symbol} 不在允許交易白名單內（可於「設定」分頁調整）。"
            if quantity > self.config.tw_max_order_qty:
                return False, f"風控攔截：台股單筆委託 {quantity} 張超過上限 {self.config.tw_max_order_qty} 張。"
            total_value = price * 1000 * quantity
            if total_value > self.config.tw_max_order_amount:
                return False, f"風控攔截：台股委託金額 ${total_value:,.0f} TWD 超過上限 ${self.config.tw_max_order_amount:,.0f} TWD。"

        elif market == "US":
            if symbol not in self.config.us_allowed_symbols:
                return False, f"風控攔截：美股標的 {symbol} 不在允許交易白名單內（可於「設定」分頁調整）。"
            if quantity > self.config.us_max_order_qty:
                return False, f"風控攔截：美股單筆委託 {quantity} 股超過上限 {self.config.us_max_order_qty} 股。"
            total_value = price * quantity
            if total_value > self.config.us_max_order_amount:
                return False, f"風控攔截：美股委託金額 ${total_value:,.2f} USD 超過上限 ${self.config.us_max_order_amount:,.2f} USD。"
        else:
            return False, f"風控攔截：不支援的市場別 ({market})。"

        if market_price > 0:
            deviation = abs(price - market_price) / market_price
            if deviation > self.config.max_price_deviation:
                return False, (
                    f"風控攔截：委託價 {price} 偏離市價 {market_price} 達 {deviation:.1%}，"
                    f"超過 {self.config.max_price_deviation:.0%} 安全門檻。"
                )

        return True, "風控檢查通過"

    def mark_executed(self, request_id: str):
        self._processed_requests[request_id] = time.time()


class TechnicalAnalyzer:
    """台美股日線技術分析引擎（5MA、20MA、60MA、Wilder RSI 14、動態支撐壓力位）"""

    def _fetch_daily_history(self, market: str, symbol: str, period: str = "6mo"):
        if market == "TW":
            for suffix in (".TW", ".TWO"):
                yf_symbol = f"{symbol}{suffix}"
                hist = yf.Ticker(yf_symbol).history(period=period, interval="1d")
                if not hist.empty and len(hist) >= 20:
                    return yf_symbol, hist
            return f"{symbol}.TW", None
        else:
            hist = yf.Ticker(symbol).history(period=period, interval="1d")
            return symbol, (hist if not hist.empty and len(hist) >= 20 else None)

    def get_ohlcv_with_ma(self, market: str, symbol: str, period: str = "6mo"):
        yf_symbol, hist = self._fetch_daily_history(market, symbol, period=period)
        if hist is None:
            return yf_symbol, None

        df = hist[["Open", "High", "Low", "Close", "Volume"]].copy()
        df["MA5"] = df["Close"].rolling(window=5).mean()
        df["MA20"] = df["Close"].rolling(window=20).mean()
        df["MA60"] = df["Close"].rolling(window=60).mean()
        return yf_symbol, df

    def analyze(self, market: str, symbol: str) -> dict:
        yf_symbol, hist = self._fetch_daily_history(market, symbol)
        if hist is None:
            return {"status": "error", "message": f"無法取得 {symbol} ({yf_symbol}) 足夠的歷史日線資料"}

        close = hist["Close"]
        high = hist["High"]
        low = hist["Low"]

        latest_close = float(close.iloc[-1])
        prev_close = float(close.iloc[-2]) if len(close) >= 2 else latest_close
        day_change = latest_close - prev_close
        day_change_pct = (day_change / prev_close * 100) if prev_close > 0 else 0.0

        ma5 = float(close.rolling(window=5).mean().iloc[-1])
        ma20 = float(close.rolling(window=20).mean().iloc[-1])
        ma60 = float(close.rolling(window=60).mean().iloc[-1]) if len(close) >= 60 else None

        bias_20ma = ((latest_close - ma20) / ma20) * 100
        bias_60ma = ((latest_close - ma60) / ma60) * 100 if ma60 else None

        # Wilder 14 日 RSI
        delta = close.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
        rs = avg_gain / avg_loss.replace(0, float("nan"))
        rsi_series = 100 - (100 / (1 + rs))
        rsi_series = rsi_series.where(avg_loss != 0, 100.0).where((avg_gain != 0) | (avg_loss != 0), 50.0)
        rsi_14 = float(rsi_series.iloc[-1])

        if rsi_14 >= 70:
            rsi_status = "超買過熱 (>=70)"
        elif rsi_14 >= 50:
            rsi_status = "偏多動能 (50~70)"
        elif rsi_14 > 30:
            rsi_status = "偏空整理 (30~50)"
        else:
            rsi_status = "超賣反彈區 (<=30)"

        if ma60 is not None:
            if latest_close > ma20 > ma60:
                trend = "多頭排列 (股價 > 月線 > 季線)"
            elif latest_close < ma20 < ma60:
                trend = "空頭排列 (股價 < 月線 < 季線)"
            elif latest_close > ma20 and ma20 <= ma60:
                trend = "反彈站上月線 (季線仍反壓)"
            elif latest_close < ma20 and ma20 > ma60:
                trend = "多頭回檔整理 (測試季線支撐)"
            else:
                trend = "均線糾結震盪"
        else:
            trend = "股價站上 20MA" if latest_close > ma20 else "股價跌破 20MA"

        recent_20d_low = float(low.tail(20).min())
        recent_20d_high = float(high.tail(20).max())
        recent_60d_low = float(low.tail(60).min()) if len(low) >= 60 else recent_20d_low
        recent_60d_high = float(high.tail(60).max()) if len(high) >= 60 else recent_20d_high

        candidate_levels = [
            ("20MA 月線", ma20),
            ("近20日低點", recent_20d_low),
            ("近20日高點", recent_20d_high),
            ("近60日低點", recent_60d_low),
            ("近60日高點", recent_60d_high),
        ]
        if ma60 is not None:
            candidate_levels.append(("60MA 季線", ma60))

        supports = sorted(
            [{"關卡名稱": name, "參考價位": round(val, 2)} for name, val in candidate_levels if val < latest_close],
            key=lambda x: x["參考價位"],
            reverse=True,
        )
        resistances = sorted(
            [{"關卡名稱": name, "參考價位": round(val, 2)} for name, val in candidate_levels if val > latest_close],
            key=lambda x: x["參考價位"],
        )

        return {
            "status": "success",
            "market": market,
            "symbol": symbol,
            "yfinance_ticker": yf_symbol,
            "currency": "TWD" if market == "TW" else "USD",
            "latest_close": round(latest_close, 2),
            "day_change": round(day_change, 2),
            "day_change_pct": round(day_change_pct, 2),
            "indicators": {
                "MA5": round(ma5, 2),
                "MA20": round(ma20, 2),
                "MA20_bias_pct": f"{bias_20ma:+.2f}%",
                "MA60": round(ma60, 2) if ma60 is not None else "資料不足60日",
                "MA60_bias_pct": f"{bias_60ma:+.2f}%" if bias_60ma is not None else "N/A",
                "RSI_14": round(rsi_14, 1),
                "RSI_interpretation": rsi_status,
            },
            "trend_structure": trend,
            "support_levels_nearest_first": supports,
            "resistance_levels_nearest_first": resistances,
        }


class YuantaUnifiedPortfolio:
    """
    元大雙市場一體化帳務與報價引擎（純雲端 / 手機獨立運作，無需電腦常駐）：
    - 支援元大台股（現貨/ETF，單位：張）與元大複委託美股（單位：股）統一管理
    - 支援投資先生 CSV 匯入、單筆成交記帳、JSON 帳本備份與還原
    """

    def __init__(self, ledger_path: str = None):
        self.ledger_file = Path(ledger_path) if ledger_path else (BASE_DIR / "yuanta_portfolio.json")
        self._ensure_ledger_exists()

    def _ensure_ledger_exists(self):
        if not self.ledger_file.exists():
            default_data = {
                "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "holdings": {},
            }
            self.ledger_file.write_text(json.dumps(default_data, indent=2, ensure_ascii=False), encoding="utf-8")

    def load_raw_ledger(self) -> dict:
        self._ensure_ledger_exists()
        return json.loads(self.ledger_file.read_text(encoding="utf-8"))

    def save_raw_ledger(self, data: dict):
        data["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.ledger_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def detect_market(self, symbol: str) -> tuple[str, str]:
        clean = symbol.strip().upper()
        clean = re.sub(r"\.(TW|TWO|US)$", "", clean)
        if clean.isdigit():
            return "TW", clean
        return "US", clean

    def get_live_usd_twd(self, fallback: float = 32.5) -> float:
        try:
            fx = yf.Ticker("USDTWD=X").fast_info
            rate = float(fx.last_price)
            return round(rate, 3) if rate > 0 else fallback
        except Exception:
            return fallback

    def get_quote(self, symbol: str) -> dict:
        market, clean_sym = self.detect_market(symbol)
        if market == "TW":
            for suffix in (".TW", ".TWO"):
                ticker = yf.Ticker(f"{clean_sym}{suffix}")
                info = ticker.fast_info
                if info and getattr(info, "last_price", None):
                    last_p = float(info.last_price)
                    prev_c = float(info.previous_close) if getattr(info, "previous_close", None) else last_p
                    chg_pct = ((last_p - prev_c) / prev_c * 100) if prev_c > 0 else 0.0
                    return {
                        "market": "TW",
                        "broker": "元大台股",
                        "symbol": clean_sym,
                        "current_price": round(last_p, 2),
                        "previous_close": round(prev_c, 2),
                        "change_rate_pct": f"{chg_pct:+.2f}%",
                        "currency": "TWD",
                    }
            return {"status": "error", "message": f"找不到台股 {clean_sym} 的即時報價"}
        else:
            try:
                ticker = yf.Ticker(clean_sym)
                info = ticker.fast_info
                last_p = float(info.last_price)
                prev_c = float(info.previous_close) if getattr(info, "previous_close", None) else last_p
                chg_pct = ((last_p - prev_c) / prev_c * 100) if prev_c > 0 else 0.0
                return {
                    "market": "US",
                    "broker": "元大複委託",
                    "symbol": clean_sym,
                    "current_price": round(last_p, 2),
                    "previous_close": round(prev_c, 2),
                    "change_rate_pct": f"{chg_pct:+.2f}%",
                    "currency": "USD",
                }
            except Exception as e:
                return {"status": "error", "message": f"查詢美股 {clean_sym} 報價失敗: {e}"}

    def get_positions(self) -> list[dict]:
        ledger = self.load_raw_ledger()
        holdings = ledger.get("holdings", {})
        results = []

        for raw_sym, item in holdings.items():
            market, sym = self.detect_market(raw_sym)
            qty = float(item.get("quantity", 0))
            avg_cost = float(item.get("avg_cost", 0))
            if qty <= 0:
                continue

            quote = self.get_quote(sym)
            curr_price = quote["current_price"] if quote.get("status") != "error" else avg_cost

            if market == "TW":
                # 台股單位為「張」（1 張 = 1,000 股）
                market_val = curr_price * 1000 * qty
                cost_val = avg_cost * 1000 * qty
                unrealized_pnl = (curr_price - avg_cost) * 1000 * qty
                unit = "張"
                currency = "TWD"
                broker_label = "元大台股"
            else:
                # 美股單位為「股」
                market_val = curr_price * qty
                cost_val = avg_cost * qty
                unrealized_pnl = (curr_price - avg_cost) * qty
                unit = "股"
                currency = "USD"
                broker_label = "元大複委託"

            pnl_pct = ((curr_price - avg_cost) / avg_cost * 100) if avg_cost > 0 else 0.0

            results.append({
                "market": market,
                "broker": broker_label,
                "symbol": sym,
                "quantity": qty,
                "unit": unit,
                "avg_cost": round(avg_cost, 2),
                "current_price": round(curr_price, 2),
                "currency": currency,
                "cost_value_local": round(cost_val, 2),
                "market_value_local": round(market_val, 2),
                "unrealized_pnl_local": round(unrealized_pnl, 2),
                "unrealized_pnl_pct": round(pnl_pct, 2),
            })
        return results

    def record_trade(self, symbol: str, action: str, price: float, quantity: float, fee_local: float = 0.0) -> dict:
        """登錄元大「投資先生」台股或美股成交明細，自動計算加權平均成本"""
        ledger = self.load_raw_ledger()
        holdings = ledger.setdefault("holdings", {})
        market, sym = self.detect_market(symbol)
        unit_label = "張" if market == "TW" else "股"
        multiplier = 1000.0 if market == "TW" else 1.0

        current = holdings.get(sym, {"market": market, "quantity": 0.0, "avg_cost": 0.0})
        old_qty = float(current["quantity"])
        old_cost = float(current["avg_cost"])

        if action == "Buy":
            new_qty = round(old_qty + quantity, 6)
            total_cost_basis = (old_qty * multiplier * old_cost) + (quantity * multiplier * price) + fee_local
            new_avg_cost = round(total_cost_basis / (new_qty * multiplier), 4) if new_qty > 0 else 0.0
            holdings[sym] = {"market": market, "quantity": new_qty, "avg_cost": new_avg_cost}
            self.save_raw_ledger(ledger)
            return {
                "status": "updated",
                "action": "買進記帳",
                "market": market,
                "symbol": sym,
                "new_quantity": f"{new_qty} {unit_label}",
                "new_avg_cost": round(new_avg_cost, 2),
            }

        elif action == "Sell":
            if quantity > old_qty:
                return {"status": "error", "message": f"賣出數量 ({quantity} {unit_label}) 大於目前庫存 ({old_qty} {unit_label})。"}
            realized_pnl = round((price - old_cost) * multiplier * quantity - fee_local, 2)
            new_qty = round(old_qty - quantity, 6)
            if new_qty == 0:
                holdings.pop(sym, None)
            else:
                holdings[sym] = {"market": market, "quantity": new_qty, "avg_cost": old_cost}
            self.save_raw_ledger(ledger)
            return {
                "status": "updated",
                "action": "賣出記帳",
                "market": market,
                "symbol": sym,
                "remaining_quantity": f"{new_qty} {unit_label}",
                "realized_pnl_local": realized_pnl,
            }

        return {"status": "error", "message": f"無效的交易方向：{action}"}

    def _decode_csv_bytes(self, file_bytes: bytes) -> str:
        for encoding in ("utf-8-sig", "cp950", "big5", "utf-8"):
            try:
                return file_bytes.decode(encoding)
            except UnicodeDecodeError:
                continue
        return file_bytes.decode("utf-8", errors="replace")

    def import_from_csv(self, file_bytes: bytes, dry_run: bool = False) -> dict:
        """同時支援匯入元大『投資先生』台股與美股複委託庫存 CSV"""
        text = self._decode_csv_bytes(file_bytes)
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            return {"status": "error", "message": "CSV 檔案內容為空。"}

        header_idx = 0
        header_keywords = ("代號", "代碼", "symbol", "ticker", "股數", "張數", "數量", "均價", "成本")
        for idx, line in enumerate(lines[:10]):
            if any(kw in line.lower() for kw in header_keywords):
                header_idx = idx
                break

        csv_body = "\n".join(lines[header_idx:])
        reader = csv.DictReader(io.StringIO(csv_body))
        if not reader.fieldnames:
            return {"status": "error", "message": "無法識別 CSV 欄位標題。"}

        def find_col(candidates: tuple[str, ...]) -> str | None:
            for col in reader.fieldnames:
                clean_col = col.strip().lower()
                if any(cand in clean_col for cand in candidates):
                    return col
            return None

        sym_col = find_col(("商品代號", "股票代號", "證券代號", "代號", "代碼", "symbol", "ticker"))
        qty_col = find_col(("庫存股數", "庫存張數", "持有股數", "庫存數量", "股數", "張數", "數量", "qty", "quantity", "shares"))
        cost_col = find_col(("成本均價", "平均成本", "買進均價", "成交均價", "單位成本", "均價", "avg_cost", "cost"))

        if not (sym_col and qty_col and cost_col):
            return {
                "status": "error",
                "message": f"找不到必要欄位（需包含代號、數量、成本均價）。偵測欄位：{reader.fieldnames}",
            }

        parsed_holdings: dict[str, dict] = {}
        valid_sym_pattern = re.compile(r"^([0-9]{4,6}|[A-Z]{1,6}([.-][A-Z]{1,2})?)$")

        for row in reader:
            raw_sym = (row.get(sym_col) or "").strip().upper()
            raw_sym = re.sub(r"\.(TW|TWO|US)$", "", raw_sym)
            if not raw_sym or not valid_sym_pattern.match(raw_sym):
                continue

            market, sym = self.detect_market(raw_sym)
            raw_qty = (row.get(qty_col) or "").replace(",", "").replace("$", "").strip()
            raw_cost = (row.get(cost_col) or "").replace(",", "").replace("$", "").strip()

            try:
                qty = float(raw_qty)
                avg_cost = float(raw_cost)
            except ValueError:
                continue

            if qty <= 0:
                continue

            # 若 CSV 標題明確寫「股數」且為台股大於等於 1000 股，自動換算為「張」
            if market == "TW" and qty_col and "股" in qty_col and qty >= 1000 and qty % 1000 == 0:
                qty = qty / 1000.0

            if sym in parsed_holdings:
                prev = parsed_holdings[sym]
                total_qty = round(prev["quantity"] + qty, 6)
                weighted_cost = ((prev["quantity"] * prev["avg_cost"]) + (qty * avg_cost)) / total_qty
                parsed_holdings[sym] = {
                    "market": market,
                    "quantity": total_qty,
                    "avg_cost": round(weighted_cost, 4),
                }
            else:
                parsed_holdings[sym] = {
                    "market": market,
                    "quantity": round(qty, 6),
                    "avg_cost": round(avg_cost, 4),
                }

        if not parsed_holdings:
            return {"status": "error", "message": "未解析出任何有效的台股或美股持股資料（數量需大於 0）。"}

        if not dry_run:
            new_ledger = {
                "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "holdings": parsed_holdings,
            }
            self.save_raw_ledger(new_ledger)

        return {
            "status": "preview" if dry_run else "synced",
            "count": len(parsed_holdings),
            "holdings": parsed_holdings,
        }


class UnifiedMobileAgentService:
    """一體式手機 App 核心服務層（整合雙市場帳務、技術指標、風控試算、AI 投顧與 LINE 推播）"""

    def __init__(self):
        self.portfolio = YuantaUnifiedPortfolio()
        self.tech_analyzer = TechnicalAnalyzer()
        self.risk_guard = RiskGuard()

    def get_inventory(self) -> dict:
        """查詢台美股合併庫存、台幣總市值、未實現損益與各標的資產佔比。"""
        all_holdings = self.portfolio.get_positions()
        usd_twd = self.portfolio.get_live_usd_twd()
        total_value_twd = 0.0
        total_cost_twd = 0.0
        total_pnl_twd = 0.0

        for h in all_holdings:
            rate = usd_twd if h["currency"] == "USD" else 1.0
            val_twd = h["market_value_local"] * rate
            cost_twd = h["cost_value_local"] * rate
            pnl_twd = h["unrealized_pnl_local"] * rate

            h["market_value_twd"] = round(val_twd, 0)
            h["unrealized_pnl_twd"] = round(pnl_twd, 0)
            total_value_twd += val_twd
            total_cost_twd += cost_twd
            total_pnl_twd += pnl_twd

        for h in all_holdings:
            h["portfolio_weight_pct"] = (
                f"{(h['market_value_twd'] / total_value_twd * 100):.1f}%" if total_value_twd > 0 else "0%"
            )

        total_pnl_pct = (total_pnl_twd / total_cost_twd * 100) if total_cost_twd > 0 else 0.0

        return {
            "status": "success",
            "live_usd_twd_rate": usd_twd,
            "total_portfolio_value_twd": round(total_value_twd, 0),
            "total_unrealized_pnl_twd": round(total_pnl_twd, 0),
            "total_unrealized_pnl_pct": round(total_pnl_pct, 2),
            "holdings": all_holdings,
        }

    def get_quote(self, symbol: str) -> dict:
        """查詢指定台股或美股的即時報價與漲跌幅。"""
        return self.portfolio.get_quote(symbol)

    def get_technical_indicators(self, symbol: str) -> dict:
        """計算指定台股或美股的 5MA、20MA、60MA、14日 RSI 與關鍵支撐壓力價位。"""
        market, clean_sym = self.portfolio.detect_market(symbol)
        try:
            return self.tech_analyzer.analyze(market, clean_sym)
        except Exception as e:
            return {"status": "error", "message": f"計算 {clean_sym} 技術指標失敗: {e}"}

    def get_chart_data(self, symbol: str) -> dict:
        market, clean_sym = self.portfolio.detect_market(symbol)
        try:
            analysis = self.tech_analyzer.analyze(market, clean_sym)
            if analysis.get("status") != "success":
                return analysis
            _, df = self.tech_analyzer.get_ohlcv_with_ma(market, clean_sym, period="6mo")
            if df is None:
                return {"status": "error", "message": f"無法取得 {clean_sym} 的歷史 K 線資料"}
            return {"status": "success", "analysis": analysis, "ohlcv_df": df}
        except Exception as e:
            return {"status": "error", "message": f"載入 {clean_sym} 圖表失敗: {e}"}

    def prepare_yuanta_order_ticket(
        self,
        symbol: str,
        action: str,
        price: float,
        quantity: float,
    ) -> dict:
        """
        執行硬性風控檢查，通過後產出『元大投資先生 App 專屬下單指令卡』，供使用者在手機一鍵複製並切換下單。
        """
        market, clean_sym = self.portfolio.detect_market(symbol)
        quote = self.get_quote(clean_sym)
        if quote.get("status") == "error":
            return quote

        market_price = quote["current_price"]
        req_id = f"YT-{uuid.uuid4().hex[:8].upper()}"

        passed, msg = self.risk_guard.validate_order(
            market=market,
            symbol=clean_sym,
            action=action,
            price=price,
            quantity=quantity,
            market_price=market_price,
            request_id=req_id,
        )
        if not passed:
            return {"status": "blocked_by_risk_guard", "reason": msg}

        self.risk_guard.mark_executed(req_id)
        usd_twd = self.portfolio.get_live_usd_twd()

        if market == "TW":
            est_twd = round(price * 1000 * quantity, 0)
            return {
                "status": "ticket_ready",
                "request_id": req_id,
                "market": "TW",
                "ticket": {
                    "下單路徑": "元大「投資先生」App -> 台股下單",
                    "股票代號": clean_sym,
                    "買賣方向": "買進 (Buy)" if action == "Buy" else "賣出 (Sell)",
                    "委託條件": "限價單 (ROD)",
                    "委託價格": f"{price} TWD",
                    "委託數量": f"{quantity} 張",
                    "預估總金額": f"${est_twd:,.0f} TWD",
                    "目前市價": f"{market_price} TWD",
                },
            }
        else:
            est_usd = round(price * quantity, 2)
            est_twd = round(est_usd * usd_twd, 0)
            return {
                "status": "ticket_ready",
                "request_id": req_id,
                "market": "US",
                "ticket": {
                    "下單路徑": "元大「投資先生」App -> 複委託美股下單",
                    "股票代號": clean_sym,
                    "買賣方向": "買進 (Buy)" if action == "Buy" else "賣出 (Sell)",
                    "委託條件": "限價單 (Limit)",
                    "委託價格": f"${price} USD",
                    "委託股數": f"{quantity} 股",
                    "預估美金金額": f"${est_usd:,.2f} USD",
                    "折合台幣約計": f"約 ${est_twd:,.0f} TWD（匯率 {usd_twd}）",
                    "目前市價": f"${market_price} USD",
                },
            }

    def record_trade_execution(
        self,
        symbol: str,
        action: str,
        price: float,
        quantity: float,
        fee: float = 0.0,
    ) -> dict:
        """在元大投資先生 App 完成下單成交後，登錄成交價格與數量以更新庫存帳本。"""
        return self.portfolio.record_trade(
            symbol=symbol,
            action=action,
            price=price,
            quantity=quantity,
            fee_local=fee,
        )

    def send_line_brief(self, target_market: str) -> tuple[bool, str]:
        """產生盤前健檢報告並推送至手機 LINE"""
        api_key = get_secret("GEMINI_API_KEY")
        token = get_secret("LINE_CHANNEL_ACCESS_TOKEN")
        user_id = get_secret("LINE_USER_ID")

        if not api_key:
            return False, "尚未設定 GEMINI_API_KEY"
        if not token or not user_id:
            return False, "尚未設定 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_USER_ID"

        market_label = "台股開盤前（09:00 開盤）" if target_market == "TW" else "美股開盤前（美東 09:30 開盤）"
        inventory = self.get_inventory()
        holdings = inventory.get("holdings", [])
        tech_reports = {h["symbol"]: self.get_technical_indicators(h["symbol"]) for h in holdings}

        payload = {
            "brief_type": market_label,
            "generated_at_taipei": datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M"),
            "portfolio_summary": inventory,
            "technical_indicators": tech_reports,
        }

        sys_prompt = (
            "你是元大 AI 投資顧問，正在撰寫發送到手機 LINE 的盤前庫存健檢快報。"
            "嚴禁使用 Markdown 語法（不要出現 ** 或 ### 或表格線），一律使用【括號標題】與 ▪ 項目符號。"
            "依序包含：【資產總覽】、【重點持股技術面與支撐壓力價位】、【今日建議掛單區間】，控制在 1000 字以內。"
        )

        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=f"請根據以下數據產出【{market_label}】快報：\n{json.dumps(payload, ensure_ascii=False)}",
            config=types.GenerateContentConfig(system_instruction=sys_prompt, temperature=0.2),
        )
        report_text = resp.text.strip()

        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
        for chunk in [report_text[i : i + 4500] for i in range(0, len(report_text), 4500)]:
            r = requests.post(
                "https://api.line.me/v2/bot/message/push",
                headers=headers,
                json={"to": user_id, "messages": [{"type": "text", "text": chunk}]},
                timeout=15,
            )
            if r.status_code != 200:
                return False, f"LINE API 錯誤 ({r.status_code}): {r.text}"

        return True, "LINE 快報推播成功！"
