# Version: v4 (1m K-line + US 24H Extended Session + Surge Ranking Fix)
"""
core_engine.py
台美股＋加密貨幣投資組合管理、美股產業類別選股、公司業務屬性標籤、AI 智能診斷核心引擎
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

# ==============================================================================
# 0. 美股產業類別選股清單（9 大核心美股賽道）
# ==============================================================================

US_SECTOR_STOCKS: Dict[str, List[str]] = {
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

POPULAR_US_UNIVERSE: List[str] = []
for _sec_syms in US_SECTOR_STOCKS.values():
    for _s in _sec_syms:
        if _s not in POPULAR_US_UNIVERSE:
            POPULAR_US_UNIVERSE.append(_s)

# ==============================================================================
# 1. 公司業務屬性知識庫與中文別名快搜對照表
# ==============================================================================

COMPANY_KNOWLEDGE_BASE: Dict[str, Dict[str, Any]] = {
    # --- 台股權值與半導體 ---
    "2330": {
        "name": "台積電", "market": "TW", "sector": "半導體晶圓代工",
        "tags": ["晶圓代工龍頭", "AI晶片製造", "CoWoS先進封裝", "權值核心"],
        "summary": "全球最大專業積體電路製造服務商，掌握 3nm/2nm 先進製程與 CoWoS 封裝，為 NVIDIA、Apple 等 AI 晶片核心代工廠。"
    },
    "2454": {
        "name": "聯發科", "market": "TW", "sector": "IC設計與通訊晶片",
        "tags": ["IC設計龍頭", "手機SoC", "邊緣AI晶片", "ASIC客製化"],
        "summary": "全球前五大無晶圓廠 IC 設計公司，主力涵蓋天璣手機晶片、Wi-Fi 7 通訊與雲端 AI ASIC 客製化晶片。"
    },
    "2303": {
        "name": "聯電", "market": "TW", "sector": "半導體晶圓代工",
        "tags": ["成熟製程代工", "車用工控IC", "高殖利率半導體"],
        "summary": "專注 28nm/22nm 特殊與成熟邏輯製程晶圓代工，廣泛應用於車用電子、面板驅動 IC 與物聯網晶片。"
    },
    "3711": {
        "name": "日月光投控", "market": "TW", "sector": "半導體封測",
        "tags": ["全球封測龍頭", "先進封裝", "SiP系統級封裝"],
        "summary": "全球第一大半導體封測大廠，受惠 AI 晶片先進封裝外溢需求與車用電子 SiP 模組成長。"
    },
    "3034": {
        "name": "聯詠", "market": "TW", "sector": "IC設計與通訊晶片",
        "tags": ["驅動IC龍頭", "OLED顯示晶片", "SoC系統晶片"],
        "summary": "全球面板顯示驅動 IC 與系統單晶片領導廠，產品應用於高階智慧手機 OLED、車載面板與電視。"
    },
    # --- AI 伺服器、ODM 與散熱 ---
    "2317": {
        "name": "鴻海", "market": "TW", "sector": "AI伺服器與電子代工",
        "tags": ["AI伺服器代工", "GB200供應鏈", "消費電子組裝", "電動車平台"],
        "summary": "全球最大電子代工服務商（EMS），為 NVIDIA AI 伺服器機櫃核心供應商，同步布局電動車與機器人。"
    },
    "2382": {
        "name": "廣達", "market": "TW", "sector": "AI伺服器與電子代工",
        "tags": ["AI伺服器龍頭", "雲端資料中心", "筆電代工", "車用電腦"],
        "summary": "全球雲端伺服器與筆電製造大廠，深度綁定美系四大 CSP 雲端巨頭 AI 伺服器訂單。"
    },
    "3231": {
        "name": "緯創", "market": "TW", "sector": "AI伺服器與電子代工",
        "tags": ["AI GPU基板", "伺服器代工", "企業級運算"],
        "summary": "資訊通訊產品代工大廠，為 NVIDIA AI 伺服器 GPU 基板與運算模組核心供應商。"
    },
    "6669": {
        "name": "緯穎", "market": "TW", "sector": "AI伺服器與電子代工",
        "tags": ["純雲端伺服器", "ASIC伺服器", "水冷散熱機櫃"],
        "summary": "專注超大型資料中心雲端伺服器與儲存設備，直接供應 Meta、Microsoft 等雲端服務商。"
    },
    "2308": {
        "name": "台達電", "market": "TW", "sector": "電源管理與自動化",
        "tags": ["AI伺服器電源", "液冷散熱", "電動車動力", "儲能微電網"],
        "summary": "全球交換式電源供應器龍頭，提供 AI 資料中心高瓦數電源、散熱與工業自動化整合方案。"
    },
    "3017": {
        "name": "奇鋐", "market": "TW", "sector": "AI散熱模組",
        "tags": ["3D VC散熱", "水冷板與CDU", "AI伺服器散熱"],
        "summary": "全球伺服器散熱模組領導廠，主力供應 AI 伺服器 3D VC 均熱板與液冷散熱零組件。"
    },
    "3324": {
        "name": "雙鴻", "market": "TW", "sector": "AI散熱模組",
        "tags": ["水冷散熱", "均熱板", "顯卡與伺服器散熱"],
        "summary": "全方位熱管理解決方案廠，積極切入 AI 伺服器水冷板（Cold Plate）與分歧管供應鏈。"
    },
    "2356": {
        "name": "英業達", "market": "TW", "sector": "AI伺服器與電子代工",
        "tags": ["AI伺服器主板", "商用筆電", "車用電子"],
        "summary": "老牌筆電與伺服器代工廠，受惠雲端客戶 AI 伺服器主板出貨放量。"
    },
    # --- 重電、光電、遊戲、金融、航運 ---
    "1513": {
        "name": "中興電", "market": "TW", "sector": "重電與綠能電網",
        "tags": ["GIS開關龍頭", "台電強韌電網", "氫能與充電樁"],
        "summary": "國內高壓氣體絕緣開關（GIS）市占第一大廠，受惠台電強韌電網與變壓器外銷需求。"
    },
    "1519": {
        "name": "華城", "market": "TW", "sector": "重電與綠能電網",
        "tags": ["超高壓變壓器", "北美電網外銷", "AI電力基建"],
        "summary": "台灣變壓器外銷龍頭，受惠美國電網汰舊換新與 AI 資料中心建置電力需求。"
    },
    "8069": {
        "name": "元太", "market": "TW", "sector": "電子紙與光電",
        "tags": ["全球電子紙龍頭", "電子貨架標籤", "彩色電子書"],
        "summary": "全球電子紙顯示技術（E Ink）獨家領導廠，受惠歐美零售業電子貨架標籤與彩色閱讀器換機潮。"
    },
    "3293": {
        "name": "鈊象", "market": "TW", "sector": "數位遊戲與軟體",
        "tags": ["線上遊戲授權", "高毛利軟體股", "海外博弈授權"],
        "summary": "台灣遊戲軟體獲利王，以高毛利商用電子遊戲機與海外線上遊戲授權為核心成長引擎。"
    },
    "6488": {
        "name": "環球晶", "market": "TW", "sector": "半導體矽晶圓",
        "tags": ["全球前三大矽晶圓", "12吋晶圓材料", "化合物半導體"],
        "summary": "全球前三大半導體矽晶圓供應商，產品涵蓋 8 吋與 12 吋拋光及磊晶晶圓。"
    },
    "2881": {
        "name": "富邦金", "market": "TW", "sector": "金融金控",
        "tags": ["壽險金控龍頭", "高獲利金控", "金融存股"],
        "summary": "台灣資產與獲利領先的綜合性金融控股公司，旗下涵蓋富邦人壽、台北富邦銀行與富邦證券。"
    },
    "2882": {
        "name": "國泰金", "market": "TW", "sector": "金融金控",
        "tags": ["壽險銀行雙引擎", "資產管理", "金融存股"],
        "summary": "台灣大型金融控股集團，以國泰人壽與國泰世華銀行為核心，具龐大海外債券配置規模。"
    },
    "2891": {
        "name": "中信金", "market": "TW", "sector": "金融金控",
        "tags": ["消金財管龍頭", "高股息金控", "海外銀行"],
        "summary": "以中國信託商業銀行為核心之金控集團，財富管理、信用卡與海外據點表現穩健。"
    },
    "2603": {
        "name": "長榮", "market": "TW", "sector": "航運物流",
        "tags": ["貨櫃航運龍頭", "高殖利率航運", "全球海運"],
        "summary": "全球前七大貨櫃航運公司，船隊節能化程度高，營運受遠洋航線運價與全球貿易景氣牽動。"
    },
    "2609": {
        "name": "陽明", "market": "TW", "sector": "航運物流",
        "tags": ["遠洋貨櫃航運", "歐美航線", "景氣循環股"],
        "summary": "台灣主要貨櫃航運業者，主力經營亞洲至歐洲、美洲及地中海定期貨櫃運輸。"
    },
    "2615": {
        "name": "萬海", "market": "TW", "sector": "航運物流",
        "tags": ["亞洲近洋航線", "貨櫃運輸", "運價高彈性"],
        "summary": "亞洲區域航線最密集的貨櫃航運公司，並積極拓展美西與南美航線。"
    },
    # --- 台股 ETF ---
    "0050": {
        "name": "元大台灣50", "market": "TW", "sector": "市值型指數ETF",
        "tags": ["台股前50大權值", "市值型ETF", "長期核心配置"],
        "summary": "追蹤臺灣50指數，一籃子投資台灣市值前 50 大上市公司，台積電權重佔比最高。"
    },
    "0056": {
        "name": "元大高股息", "market": "TW", "sector": "高股息ETF",
        "tags": ["高股息ETF", "季配息現金流", "國民高息"],
        "summary": "選取未來一年預測現金股利殖利率最高之 50 檔台灣上市股票，主打穩定現金流配息。"
    },
    "00878": {
        "name": "國泰永續高股息", "market": "TW", "sector": "高股息ETF",
        "tags": ["ESG高股息", "低波動防禦", "季配息ETF"],
        "summary": "結合 MSCI ESG 評級與過去三年平均殖利率篩選成分股，金融與電子權重均衡。"
    },
    "00919": {
        "name": "群益台灣精選高息", "market": "TW", "sector": "高股息ETF",
        "tags": ["精準高息策略", "季配息ETF", "高現金殖利率"],
        "summary": "依據董事會實際宣告股利與預估配息率動態調整成分股，追求高股息收益。"
    },
    "00929": {
        "name": "復華台灣科技優息", "market": "TW", "sector": "科技高股息ETF",
        "tags": ["100%科技股", "月配息ETF", "科技高息"],
        "summary": "聚焦台灣電子科技產業中具備高股息率與低波動特性的上市櫃公司。"
    },
    # --- 美股：🤖 AI晶片與半導體 ---
    "NVDA": {
        "name": "NVIDIA 輝達", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["AI GPU霸主", "CUDA生態系", "資料中心算力", "機器人自駕"],
        "summary": "全球 AI 加速運算絕對領導者，憑藉 GPU 與 CUDA 軟體護城河主導雲端 AI 訓練與推論市場。"
    },
    "AMD": {
        "name": "AMD 超微", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["資料中心CPU", "MI300 AI加速器", "半導體設計"],
        "summary": "高效能運算晶片大廠，憑藉 EPYC 伺服器處理器搶占市占，並以 Instinct AI GPU 切入雲端算力。"
    },
    "AVGO": {
        "name": "Broadcom 博通", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["客製化AI ASIC", "高速網通晶片", "企業基礎軟體"],
        "summary": "全球網通晶片與客製化 AI ASIC 霸主，協助 Google、Meta 等科技巨頭打造專屬 AI 運算晶片。"
    },
    "TSM": {
        "name": "台積電 ADR", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["晶圓代工龍頭", "AI晶片製造", "CoWoS先進封裝"],
        "summary": "台積電紐約證交所美國存託憑證（1 ADR = 5 股台股 2330），全球機構投資 AI 製造核心標的。"
    },
    "MU": {
        "name": "Micron 美光", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["HBM高頻寬記憶體", "DRAM大廠", "AI記憶體受惠"],
        "summary": "美國最大記憶體晶片製造商，受惠 AI 伺服器對 HBM3E 高頻寬記憶體的爆發性需求。"
    },
    "QCOM": {
        "name": "Qualcomm 高通", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["手機晶片龍頭", "AI PC處理器", "車用數位座艙"],
        "summary": "全球行動通訊與 Snapdragon 晶片領導者，積極拓展 AI PC 與智慧車用座艙晶片市場。"
    },
    "ARM": {
        "name": "Arm Holdings", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["晶片架構IP霸主", "低功耗AI運算", "權利金高毛利"],
        "summary": "全球智慧型手機與邊緣 AI 晶片架構授權霸主，透過架構授權費與晶片出貨權利金獲利。"
    },
    "INTC": {
        "name": "Intel 英特爾", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["x86處理器", "美國本土晶圓製造", "轉型觀察股"],
        "summary": "傳統 PC 與伺服器 x86 處理器巨頭，正全力投入美國先進晶圓代工業務轉型。"
    },
    "ASML": {
        "name": "ASML 艾司摩爾", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["EUV微影機獨家", "半導體設備霸主", "先進製程門票"],
        "summary": "全球唯一供應極紫外光（EUV）微影設備的荷蘭科技巨頭，掌握先進半導體製程咽喉。"
    },
    "SMCI": {
        "name": "Super Micro 美超微", "market": "US", "sector": "🤖 AI晶片與半導體",
        "tags": ["AI液冷伺服器", "資料中心機櫃", "高波動算力股"],
        "summary": "專精客製化高速 AI 伺服器與直接液冷（DLC）機櫃解決方案，股價波動度極高。"
    },
    # --- 美股：☁️ 雲端軟體與網路巨頭 ---
    "MSFT": {
        "name": "Microsoft 微軟", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["Azure雲端", "Copilot企業AI", "Office軟體霸主"],
        "summary": "全球企業軟體與雲端基礎設施龍頭，透過 Azure 雲端與 Copilot 實現企業級 AI 變現。"
    },
    "AAPL": {
        "name": "Apple 蘋果", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["iPhone生態系", "端側AI裝置", "高毛利服務訂閱"],
        "summary": "全球消費電子與軟體服務巨頭，憑藉龐大活躍裝置生態系與自研晶片打造高黏著度護城河。"
    },
    "GOOGL": {
        "name": "Alphabet (Google)", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["搜尋與YouTube", "Gemini大模型", "GCP雲端與TPU"],
        "summary": "全球數位搜尋與影音廣告霸主，擁有 TPU 自研晶片、Gemini 模型與高速成長的雲端業務。"
    },
    "AMZN": {
        "name": "Amazon 亞馬遜", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["AWS雲端龍頭", "全球電商物流", "數位廣告成長"],
        "summary": "全球最大電商與雲端服務商，AWS 雲端基礎設施與高毛利站內廣告為核心獲利引擎。"
    },
    "META": {
        "name": "Meta Platforms", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["全球社群帝國", "Llama開源AI", "AI精準廣告"],
        "summary": "擁有 Facebook、Instagram、WhatsApp 逾 30 億用戶，透過 AI 推薦演算法大幅提升廣告變現效率。"
    },
    "PLTR": {
        "name": "Palantir", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["AIP企業AI平台", "國防情報軟體", "AI應用領漲股"],
        "summary": "專精大數據整合與 AI 決策平台（AIP），深度應用於美國國防軍事情報與企業自動化。"
    },
    "ORCL": {
        "name": "Oracle 甲骨文", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["OCI AI雲端基建", "企業資料庫龍頭", "雲端算力租賃"],
        "summary": "全球企業資料庫領導廠，近年憑藉高性價比 OCI 雲端資料中心搶下大量 AI 算力合約。"
    },
    "CRM": {
        "name": "Salesforce", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["CRM雲端霸主", "Agentforce AI代理", "企業SaaS"],
        "summary": "全球第一大客戶關係管理（CRM）雲端軟體商，主推企業自主 AI 代理服務。"
    },
    "NFLX": {
        "name": "Netflix 網飛", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["全球串流影音王", "廣告訂閱雙引擎", "高現金流內容"],
        "summary": "全球最大付費串流影音平台，透過原創內容、體育直播與含廣告方案持續擴大會員數。"
    },
    "CRWD": {
        "name": "CrowdStrike", "market": "US", "sector": "☁️ 雲端軟體與網路巨頭",
        "tags": ["雲端資安龍頭", "AI端點防護", "高續約SaaS"],
        "summary": "全球雲端原生資安平台領導者，以 Falcon 平台守護大型企業端點與雲端工作負載安全。"
    },
    # --- 美股：🚗 電動車與自駕機器人 ---
    "TSLA": {
        "name": "Tesla 特斯拉", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["電動車龍頭", "FSD全自動駕駛", "儲能Megapack", "人形機器人"],
        "summary": "全球純電動車領導品牌，結合 FSD 自動駕駛、大型儲能系統與 Optimus 人形機器人發展實體 AI。"
    },
    "RIVN": {
        "name": "Rivian", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["美系電動皮卡SUV", "亞馬遜商用電動車", "新創車廠"],
        "summary": "美國高端電動皮卡與 SUV 製造商，並與 Amazon、Volkswagen 建立商用車與軟體合作。"
    },
    "NIO": {
        "name": "NIO 蔚來", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["中國高階電動車", "換電站生態", "中概電車"],
        "summary": "中國智慧電動車品牌，以車電分離與換電站基礎設施為差異化特色。"
    },
    "UBER": {
        "name": "Uber 優步", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["全球叫車外送霸主", "Robotaxi合作平台", "雙邊網路效應"],
        "summary": "全球最大共乘叫車與餐飲外送平台，正攜手 Waymo 等自駕車廠打造無人計程車調度網路。"
    },
    "GM": {
        "name": "General Motors 通用", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["美國傳統車廠巨頭", "電動車轉型", "低本益比價值股"],
        "summary": "美國最大汽車製造商之一，憑藉北美高毛利皮卡車款提供穩定現金流並推進電動車布局。"
    },
    "F": {
        "name": "Ford 福特汽車", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["商用車Pro龍頭", "高殖利率車廠", "油電混合車"],
        "summary": "百年美國車廠，以 Ford Pro 企業商用車隊與油電混合車款為主要獲利支柱。"
    },
    "ISRG": {
        "name": "Intuitive Surgical", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["達文西手術機器人", "醫療機器人壟斷", "高毛利耗材訂閱"],
        "summary": "全球微創手術機器人絕對龍頭，透過裝機後的持續性手術耗材與維護服務創造穩定高毛利。"
    },
    "JOBY": {
        "name": "Joby Aviation", "market": "US", "sector": "🚗 電動車與自駕機器人",
        "tags": ["飛行汽車eVTOL", "低空經濟題材", "高波動成長股"],
        "summary": "美國電動垂直起降飛行器（eVTOL）領先開發商，獲豐田投資並推進空中計程車商業取證。"
    },
    # --- 美股：🏦 金融銀行與金融科技 ---
    "JPM": {
        "name": "JPMorgan 摩根大通", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["美國最大銀行", "投行與消金霸主", "金融防禦核心"],
        "summary": "美國資產規模最大銀行，涵蓋商業銀行、投資銀行與資產管理，具備極強資本與獲利韌性。"
    },
    "BAC": {
        "name": "Bank of America 美國銀行", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["美國消費金融巨頭", "美林財富管理", "利率循環受惠"],
        "summary": "美國第二大銀行，擁有龐大低成本存款基礎與美林財富管理業務。"
    },
    "GS": {
        "name": "Goldman Sachs 高盛", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["華爾街投行龍頭", "併購IPO承銷", "機構交易"],
        "summary": "全球頂級投資銀行與證券交易商，資本市場活絡與 IPO 併購回溫時獲利彈性最大。"
    },
    "V": {
        "name": "Visa", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["全球刷卡支付網路", "超高營益率", "跨境消費受惠"],
        "summary": "全球最大數位支付清算網路，不承擔信用放貸風險，靠全球消費手續費賺取極高利潤率。"
    },
    "MA": {
        "name": "Mastercard 萬事達卡", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["全球支付雙寡頭", "跨境旅遊支付", "高護城河複利股"],
        "summary": "全球第二大支付清算網路，與 Visa 形成雙寡頭壟斷，受惠全球無現金化長期趨勢。"
    },
    "PYPL": {
        "name": "PayPal", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["線上第三方支付", "Venmo轉帳生態", "估值修復觀察"],
        "summary": "全球老牌數位錢包與線上支付服務商，旗下擁有 PayPal 與美國熱門轉帳 App Venmo。"
    },
    "SOFI": {
        "name": "SoFi Technologies", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["美國純網銀龍頭", "金融科技成長股", "年輕族群理財"],
        "summary": "美國高速成長的數位金融平台，整合網銀、貸款、券商投資與金融基礎設施技術。"
    },
    "HOOD": {
        "name": "Robinhood", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["美股散戶券商", "零手續費交易", "加密與選擇權受惠"],
        "summary": "美國年輕世代主力投資平台，美股與加密貨幣成交量放大時手續費與利息收入爆發。"
    },
    "BRK-B": {
        "name": "波克夏海瑟威 B", "market": "US", "sector": "🏦 金融銀行與金融科技",
        "tags": ["巴菲特旗艦集團", "保險浮存金與價值股", "巨額現金防禦"],
        "summary": "巴菲特打造的綜合控股集團，涵蓋保險、鐵路、能源與蘋果等藍籌股權投資，抗跌能力出眾。"
    },
    # --- 美股：🪙 加密貨幣概念股 ---
    "COIN": {
        "name": "Coinbase", "market": "US", "sector": "🪙 加密貨幣概念股",
        "tags": ["美國合規加密交易所", "比特幣ETF託管商", "Base鏈生態"],
        "summary": "美國最大合規上市加密交易所，同時擔任多檔美股比特幣現貨 ETF 的資產託管機構。"
    },
    "MSTR": {
        "name": "Strategy (微策略)", "market": "US", "sector": "🪙 加密貨幣概念股",
        "tags": ["企業比特幣巨鯨", "高槓桿BTC影子股", "高波動加密股"],
        "summary": "全球持有最多比特幣的上市公司，股價與比特幣高度連動且具備放大波動之槓桿特性。"
    },
    "MARA": {
        "name": "MARA Holdings", "market": "US", "sector": "🪙 加密貨幣概念股",
        "tags": ["北美比特幣礦企龍頭", "算力與BTC儲備", "加密週期股"],
        "summary": "北美規模最大的上市比特幣挖礦企業之一，資產負債表持有大量自挖比特幣。"
    },
    "RIOT": {
        "name": "Riot Platforms", "market": "US", "sector": "🪙 加密貨幣概念股",
        "tags": ["德州比特幣礦場", "低成本電力挖礦", "AI算力轉型題材"],
        "summary": "美國大型比特幣挖礦與電力基礎設施公司，在德州擁有大型資料中心電力容量。"
    },
    "CLSK": {
        "name": "CleanSpark", "market": "US", "sector": "🪙 加密貨幣概念股",
        "tags": ["低碳能源比特幣礦企", "高效率算力擴張", "加密概念股"],
        "summary": "主打低碳與高能源效率的美國比特幣挖礦營運商，算力成長速度快。"
    },
    "HUT": {
        "name": "Hut 8", "market": "US", "sector": "🪙 加密貨幣概念股",
        "tags": ["比特幣挖礦", "AI高效能運算中心", "能源基建"],
        "summary": "北美數位基礎設施營運商，橫跨比特幣自營挖礦與 AI 高效能運算（HPC）機房租賃。"
    },
    # --- 美股：💊 生技醫療與減肥藥 ---
    "LLY": {
        "name": "Eli Lilly 禮來", "market": "US", "sector": "💊 生技醫療與減肥藥",
        "tags": ["減肥藥GLP-1霸主", "全球市值第一藥廠", "阿茲海默新藥"],
        "summary": "全球市值最高製藥巨頭，憑藉 Zepbound/Mounjaro 減重與糖尿病神藥引領醫藥高成長。"
    },
    "NVO": {
        "name": "Novo Nordisk 諾和諾德", "market": "US", "sector": "💊 生技醫療與減肥藥",
        "tags": ["Wegovy減肥藥巨頭", "胰島素龍頭", "歐洲醫藥股王"],
        "summary": "丹麥製藥巨頭，與禮來並列全球 GLP-1 減重與糖尿病藥物雙寡頭。"
    },
    "UNH": {
        "name": "UnitedHealth 聯合健康", "market": "US", "sector": "💊 生技醫療與減肥藥",
        "tags": ["美國最大健保巨頭", "道瓊權值防禦股", "醫療數據Optum"],
        "summary": "美國最大健康保險與醫療服務集團，具備長期穩定現金流與人口老化剛性需求支撐。"
    },
    "JNJ": {
        "name": "Johnson & Johnson 嬌生", "market": "US", "sector": "💊 生技醫療與減肥藥",
        "tags": ["醫藥醫材雙龍頭", "股息貴族防禦股", "AAA信用評級"],
        "summary": "百年醫療保健巨頭，專注創新製藥與高階醫療器材，以連續逾 60 年配息成長著稱。"
    },
    "PFE": {
        "name": "Pfizer 輝瑞", "market": "US", "sector": "💊 生技醫療與減肥藥",
        "tags": ["高股息大型藥廠", "腫瘤新藥併購", "低位階防禦"],
        "summary": "全球大型跨國製藥廠，後疫情時代轉向腫瘤免疫療法布局並提供高現金殖利率。"
    },
    "MRNA": {
        "name": "Moderna 莫德納", "market": "US", "sector": "💊 生技醫療與減肥藥",
        "tags": ["mRNA技術平台", "個人化癌症疫苗", "高波動生技股"],
        "summary": "mRNA 藥物技術先驅，正將疫苗技術延伸至黑色素瘤等個人化癌症治療管線。"
    },
    "ABBV": {
        "name": "AbbVie 艾伯維", "market": "US", "sector": "💊 生技醫療與減肥藥",
        "tags": ["免疫學新藥龍頭", "醫美肉毒桿菌", "高殖利率醫藥"],
        "summary": "大型生物製藥廠，以自體免疫重磅新藥與醫美品牌為核心營收來源，配息大方。"
    },
    # --- 美股：🛍️ 消費零售與餐飲 ---
    "COST": {
        "name": "Costco 好市多", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["會員制倉儲龍頭", "高續卡率護城河", "抗通膨零售股"],
        "summary": "全球倉儲會員店霸主，超過 90% 會員續卡率與自有品牌 Kirkland 創造極強獲利穩定性。"
    },
    "WMT": {
        "name": "Walmart 沃爾瑪", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["全球最大零售商", "必需消費防禦股", "電商與廣告轉型"],
        "summary": "全球營收最大零售巨頭，憑藉規模經濟與平價優勢，在通膨與景氣放緩環境中表現亮眼。"
    },
    "MCD": {
        "name": "McDonald's 麥當勞", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["全球速食加盟帝國", "穩定特許權現金流", "防禦消費股"],
        "summary": "全球最大連鎖速食品牌，透過高毛利加盟權利金與店面租金模式打造抗衰退商業模式。"
    },
    "SBUX": {
        "name": "Starbucks 星巴克", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["全球連鎖咖啡霸主", "品牌轉型觀察", "消費復甦股"],
        "summary": "全球最大咖啡連鎖品牌，正推動營運重整與提升門市出杯效率以重振同店銷售。"
    },
    "NKE": {
        "name": "Nike 耐吉", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["全球運動品牌龍頭", "庫存調整修復", "消費品牌巨頭"],
        "summary": "全球最大運動鞋服品牌，擁有 Jordan 與 Nike 強大 IP，關注直營電商與新品週期復甦。"
    },
    "KO": {
        "name": "Coca-Cola 可口可樂", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["全球飲料霸主", "巴菲特核心持股", "高股息防禦股"],
        "summary": "全球無酒精飲料領導品牌，具備強大定價權與穩定現金流，為標準防禦存股標的。"
    },
    "PEP": {
        "name": "PepsiCo 百事公司", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["飲料與零食雙引擎", "樂事與桂格品牌", "防禦配息股"],
        "summary": "橫跨飲料與休閒零食（Frito-Lay）的消費巨頭，業績抗景氣循環能力強。"
    },
    "DIS": {
        "name": "Disney 迪士尼", "market": "US", "sector": "🛍️ 消費零售與餐飲",
        "tags": ["全球娛樂IP帝國", "主題樂園現金牛", "Disney+串流獲利"],
        "summary": "全球娛樂與媒體巨頭，擁有迪士尼樂園、皮克斯、漫威與 ESPN 體育頻道等頂級 IP。"
    },
    # --- 美股：⚡ 能源電力與軍工航太 ---
    "XOM": {
        "name": "Exxon Mobil 艾克森美孚", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["美國最大石油巨頭", "油價與通膨避險", "高股息能源股"],
        "summary": "全球最大整合型石油與天然氣上市公司，具備龐大自由現金流與穩定庫藏股回購。"
    },
    "CVX": {
        "name": "Chevron 雪佛龍", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["大型綜合能源巨頭", "高殖利率能源", "巴菲特能源持股"],
        "summary": "美國第二大能源巨頭，油氣開採與煉化並重，配息紀錄穩健。"
    },
    "OXY": {
        "name": "Occidental 西方石油", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["巴菲特重倉石油股", "頁岩油與碳捕捉", "能源彈性標的"],
        "summary": "北美大型頁岩油生產商並布局直接空氣碳捕捉技術，獲波克夏長期大舉持有。"
    },
    "VST": {
        "name": "Vistra Energy", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["AI資料中心電力股", "核電與天然氣發電", "美股公用事業黑馬"],
        "summary": "美國領先獨立發電商，擁有核電與燃氣電廠，直接受惠 AI 資料中心龐大用電需求。"
    },
    "CEG": {
        "name": "Constellation Energy", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["美國最大核電營運商", "AI零碳電力長約", "科技巨頭供電"],
        "summary": "美國最大無碳核能發電商，與微軟等雲端巨頭簽訂長期核電採購合約，為 AI 電力代表股。"
    },
    "LMT": {
        "name": "Lockheed Martin 洛克希德馬丁", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["全球第一軍工巨頭", "F-35戰機與飛彈", "地緣政治避險"],
        "summary": "全球最大國防承包商，主力生產 F-35 隱形戰機與防空飛彈系統，訂單能見度長達數年。"
    },
    "RTX": {
        "name": "RTX (雷神技術)", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["航太發動機與防空飛彈", "軍民雙引擎", "國防航太龍頭"],
        "summary": "橫跨商用航空引擎（普惠）與愛國者防空飛彈系統的航太國防巨頭。"
    },
    "BA": {
        "name": "Boeing 波音", "market": "US", "sector": "⚡ 能源電力與軍工航太",
        "tags": ["民航客機雙寡頭", "航太國防製造", "交機復甦題材"],
        "summary": "全球兩大商用客機製造商之一，同時承接美國航太與軍機訂單，關注產能與現金流修復。"
    },
    # --- 美股：📊 美股熱門主題ETF ---
    "QQQ": {
        "name": "Invesco QQQ (那斯達克100)", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["科技權值指數ETF", "那斯達克100", "美股成長核心"],
        "summary": "追蹤那斯達克 100 指數，涵蓋蘋果、微軟、輝達等美國前百大非金融科技龍頭。"
    },
    "SPY": {
        "name": "SPDR S&P 500 ETF", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["美股大盤指標ETF", "標普500指數", "全球最大流動性"],
        "summary": "追蹤標普 500 指數，一籃子投資美國最具代表性的 500 家大型上市企業。"
    },
    "VOO": {
        "name": "Vanguard S&P 500 ETF", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["超低費用標普500", "長期存美股首選", "被動指數核心"],
        "summary": "先鋒領航發行之標普 500 ETF，以極低內扣費用率（0.03%）成為長期投資首選。"
    },
    "SOXX": {
        "name": "iShares 費城半導體ETF", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["費城半導體指數", "AI晶片一籃子", "高動能科技ETF"],
        "summary": "追蹤美國掛牌半導體龍頭（NVDA、AVGO、AMD、TSM 等），直接參與全球晶片成長週期。"
    },
    "SMH": {
        "name": "VanEck 半導體ETF", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["高度集中AI半導體", "輝達台積電重倉", "強勢科技ETF"],
        "summary": "集中持有全球前 25 大半導體企業，NVIDIA 與台積電 ADR 權重極高。"
    },
    "TQQQ": {
        "name": "ProShares 三倍做多那指", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["3倍槓桿科技ETF", "短線波段工具", "高風險高波動"],
        "summary": "追蹤那斯達克 100 指數單日 3 倍報酬之槓桿型 ETF，適合短線波段操作，留意耗損風險。"
    },
    "TLT": {
        "name": "iShares 20年期美債ETF", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["長天期美國公債", "降息循環受惠", "股債避險配置"],
        "summary": "投資 20 年期以上美國政府公債，對聯準會利率變動高度敏感，具固定債息與避險功能。"
    },
    "IBIT": {
        "name": "貝萊德比特幣現貨ETF", "market": "US", "sector": "📊 美股熱門主題ETF",
        "tags": ["比特幣現貨ETF", "華爾街機構合規管道", "數位黃金"],
        "summary": "全球資管巨頭貝萊德發行之比特幣現貨 ETF，讓美股帳戶直接合規參與比特幣漲跌。"
    },
    # --- 加密貨幣 ---
    "BTC": {
        "name": "Bitcoin 比特幣", "market": "CRYPTO", "sector": "數位黃金 / Layer1 價值儲存",
        "tags": ["加密貨幣龍頭", "現貨ETF機構配置", "數位黃金", "總量2100萬枚"],
        "summary": "全球首個且市值最大加密貨幣，被機構與主權基金視為數位黃金與抗通膨儲備資產。"
    },
    "ETH": {
        "name": "Ethereum 以太坊", "market": "CRYPTO", "sector": "智能合約 Layer1 公鏈",
        "tags": ["智能合約之王", "DeFi與RWA生態", "現貨ETF標的"],
        "summary": "全球最大智能合約區塊鏈，支撐絕大多數 DeFi、穩定幣與實體資產代幣化（RWA）應用。"
    },
    "SOL": {
        "name": "Solana", "market": "CRYPTO", "sector": "高效能 Layer1 公鏈",
        "tags": ["高吞吐量公鏈", "低手續費交易", "AI Agent與Meme生態"],
        "summary": "以高速併發與極低手續費著稱的 Layer1 公鏈，為鏈上高頻交易與 Web3 消費應用主力。"
    },
    "XRP": {
        "name": "Ripple (XRP)", "market": "CRYPTO", "sector": "跨境支付與清算",
        "tags": ["銀行跨境清算", "低成本國際匯兌", "合規支付代幣"],
        "summary": "專為金融機構設計的跨境即時清算網路代幣，主打秒級結算與極低跨國匯款手續費。"
    },
    "BNB": {
        "name": "BNB", "market": "CRYPTO", "sector": "交易所平台幣與公鏈",
        "tags": ["幣安生態核心", "BNB Chain公鏈", "定期銷毀通縮"],
        "summary": "全球最大加密交易所幣安與 BNB Chain 核心代幣，具備手續費折抵與定期回購銷毀機制。"
    },
    "DOGE": {
        "name": "Dogecoin 狗狗幣", "market": "CRYPTO", "sector": "迷因幣龍頭",
        "tags": ["迷因幣始祖", "高社群共識", "高彈性波動"],
        "summary": "市值最大的社群迷因加密貨幣，具備極高市場流動性與零售情緒指標意義。"
    },
    "SUI": {
        "name": "Sui", "market": "CRYPTO", "sector": "新一代 Move 公鏈",
        "tags": ["Move語言公鏈", "並行高速處理", "Web3遊戲與DeFi"],
        "summary": "由前 Meta 工程團隊打造的物件導向 Layer1 區塊鏈，具備亞秒級確認速度與高擴展性。"
    },
    "LINK": {
        "name": "Chainlink", "market": "CRYPTO", "sector": "區塊鏈預言機協議",
        "tags": ["預言機龍頭", "CCIP跨鏈協議", "RWA真實數據"],
        "summary": "區塊鏈預言機基礎設施領導者，負責將真實世界價格與金融數據安全傳輸至智能合約。"
    },
}

SECTOR_ZH_TRANSLATION: Dict[str, str] = {
    "Technology": "科技與軟硬體",
    "Semiconductors": "半導體產業",
    "Consumer Cyclical": "非必需消費",
    "Consumer Defensive": "民生必需消費",
    "Financial Services": "金融與銀行服務",
    "Healthcare": "生技醫療保健",
    "Industrials": "工業製造與航運",
    "Energy": "能源與石油天然氣",
    "Communication Services": "通訊與數位媒體",
    "Utilities": "公用事業與電力",
    "Real Estate": "不動產與REITs",
    "Basic Materials": "原物料與化工",
}

ALIAS_TO_SYMBOL: Dict[str, Tuple[str, str]] = {
    "台積電": ("2330", "TW"), "鴻海": ("2317", "TW"), "聯發科": ("2454", "TW"),
    "聯電": ("2303", "TW"), "廣達": ("2382", "TW"), "緯創": ("3231", "TW"),
    "緯穎": ("6669", "TW"), "台達電": ("2308", "TW"), "奇鋐": ("3017", "TW"),
    "雙鴻": ("3324", "TW"), "英業達": ("2356", "TW"), "日月光": ("3711", "TW"),
    "中興電": ("1513", "TW"), "華城": ("1519", "TW"), "元太": ("8069", "TW"),
    "鈊象": ("3293", "TW"), "環球晶": ("6488", "TW"), "富邦金": ("2881", "TW"),
    "國泰金": ("2882", "TW"), "中信金": ("2891", "TW"), "長榮": ("2603", "TW"),
    "陽明": ("2609", "TW"), "萬海": ("2615", "TW"),
    "輝達": ("NVDA", "US"), "蘋果": ("AAPL", "US"), "微軟": ("MSFT", "US"),
    "特斯拉": ("TSLA", "US"), "超微": ("AMD", "US"), "博通": ("AVGO", "US"),
    "亞馬遜": ("AMZN", "US"), "谷歌": ("GOOGL", "US"), "美光": ("MU", "US"),
    "好市多": ("COST", "US"), "禮來": ("LLY", "US"), "波克夏": ("BRK-B", "US"),
    "比特幣": ("BTC", "CRYPTO"), "以太坊": ("ETH", "CRYPTO"), "以太幣": ("ETH", "CRYPTO"),
    "索拉納": ("SOL", "CRYPTO"), "瑞波幣": ("XRP", "CRYPTO"), "狗狗幣": ("DOGE", "CRYPTO"),
}


def resolve_symbol_query(query: str) -> Tuple[str, str]:
    """支援輸入中文股名（如 台積電、輝達、比特幣）或代號（2330、NVDA、BTC），回傳 (symbol, market)"""
    q = query.strip()
    if not q:
        return "2330", "TW"
    if q in ALIAS_TO_SYMBOL:
        return ALIAS_TO_SYMBOL[q]
    for k, val in ALIAS_TO_SYMBOL.items():
        if q in k:
            return val
    q_up = q.upper().replace("-USD", "").replace("USDT", "")
    if q_up in DEFAULT_CRYPTO_SYMBOLS:
        return q_up, "CRYPTO"
    if re.match(r"^\d{4,6}[A-Z]?$", q_up) or q_up.endswith(".TW") or q_up.endswith(".TWO"):
        return q_up.replace(".TW", "").replace(".TWO", ""), "TW"
    return q_up, "US"


def get_us_sector_list() -> List[str]:
    return list(US_SECTOR_STOCKS.keys())


def get_company_profile_and_tags(
    symbol: str,
    name: str = "",
    market: str = "AUTO",
    fetch_live_fundamentals: bool = True,
) -> Dict[str, Any]:
    """取得公司業務屬性標籤、白話商業模式介紹與基本面位階資訊。"""
    sym = symbol.strip().upper().replace(".TW", "").replace(".TWO", "").replace("-USD", "")
    mkt = market.strip().upper()
    if mkt == "AUTO":
        _, mkt = resolve_symbol_query(sym)

    base = COMPANY_KNOWLEDGE_BASE.get(sym)
    if base:
        profile = {
            "symbol": sym,
            "name": name or base["name"],
            "market": base["market"],
            "sector": base["sector"],
            "tags": list(base["tags"]),
            "summary": base["summary"],
        }
    else:
        disp_name = name or sym
        if mkt == "CRYPTO":
            profile = {
                "symbol": sym, "name": disp_name, "market": "CRYPTO",
                "sector": "數位資產與區塊鏈代幣",
                "tags": ["加密貨幣", "24H全球交易", "高波動數位資產"],
                "summary": f"{disp_name}（{sym}）為全球加密市場交易之區塊鏈數位資產，價格受鏈上生態與流動性牽動。"
            }
        elif mkt == "TW" and sym.startswith("00"):
            if sym.endswith("A"):
                profile = {
                    "symbol": sym, "name": disp_name, "market": "TW",
                    "sector": "主動式股票型ETF",
                    "tags": ["主動式ETF", "經理人主動選股", "靈活波段"],
                    "summary": f"{disp_name}（{sym}）為台灣主動式管理 ETF，由經理人依據市場趨勢主動調整持股權重。"
                }
            elif any(k in disp_name for k in ("高息", "高股息", "優息", "息")):
                profile = {
                    "symbol": sym, "name": disp_name, "market": "TW",
                    "sector": "高股息ETF",
                    "tags": ["高股息ETF", "現金流配息", "防禦型配置"],
                    "summary": f"{disp_name}（{sym}）聚焦台灣高現金殖利率上市公司，適合定期現金流配置。"
                }
            elif any(k in disp_name for k in ("債", "美債", "公司債", "金融債")):
                profile = {
                    "symbol": sym, "name": disp_name, "market": "TW",
                    "sector": "債券型ETF",
                    "tags": ["債券ETF", "固定收益債息", "利率敏感型"],
                    "summary": f"{disp_name}（{sym}）追蹤投資級或公債指數，具穩定債息收入並受美國利率政策影響。"
                }
            else:
                profile = {
                    "symbol": sym, "name": disp_name, "market": "TW",
                    "sector": "指數型主題ETF",
                    "tags": ["台股主題ETF", "一籃子分散投資", "被動追蹤指數"],
                    "summary": f"{disp_name}（{sym}）為台灣掛牌之指數股票型基金，透過一籃子成分股分散單一個股風險。"
                }
        elif mkt == "TW":
            if sym.startswith(("28", "58")):
                sec, tgs = "金融與證券業", ["金融股", "利差與財管", "高殖利率防禦"]
            elif sym.startswith("26"):
                sec, tgs = "航運與觀光運輸", ["航運物流", "景氣循環", "運價連動"]
            elif sym.startswith(("23", "24", "30", "32", "34", "35", "37", "49", "61", "62", "64", "80")):
                sec, tgs = "電子科技與半導體", ["電子科技股", "AI/消費電子供應鏈", "外資法人關注"]
            elif sym.startswith(("15", "16")):
                sec, tgs = "電機機械與重電", ["電機設備", "電網與自動化", "基礎建設"]
            elif sym.startswith(("17", "41", "47", "65")):
                sec, tgs = "生技醫療與化學", ["生技醫療", "新藥研發/醫材", "政策題材"]
            else:
                sec, tgs = "台灣上市櫃企業", ["台股上市櫃", "產業營運個股"]
            profile = {
                "symbol": sym, "name": disp_name, "market": "TW",
                "sector": sec, "tags": tgs,
                "summary": f"{disp_name}（{sym}）屬於「{sec}」族群，建議搭配營收動能、法人籌碼與技術面量價綜合判斷。"
            }
        else:
            profile = {
                "symbol": sym, "name": disp_name, "market": "US",
                "sector": "美股上市企業",
                "tags": ["美股核心標的", "全球機構交易", "美元資產"],
                "summary": f"{disp_name}（{sym}）為美國主要交易所掛牌標的，受財報表現、產業景氣與總體利率影響。"
            }

    fundamentals: Dict[str, Any] = {}
    if fetch_live_fundamentals and yf is not None and mkt in ("TW", "US"):
        try:
            yf_tk = resolve_yf_ticker(sym, mkt)
            info = yf.Ticker(yf_tk).info or {}
            raw_sec = info.get("sector")
            raw_ind = info.get("industry")
            if raw_sec and not base:
                zh_sec = SECTOR_ZH_TRANSLATION.get(raw_sec, raw_sec)
                profile["sector"] = zh_sec
                if zh_sec not in profile["tags"]:
                    profile["tags"].insert(0, zh_sec)
            if raw_ind and len(profile["tags"]) < 4 and raw_ind not in profile["tags"]:
                profile["tags"].append(str(raw_ind))

            pe = info.get("trailingPE") or info.get("forwardPE")
            div_y = info.get("dividendYield")
            mkt_cap = info.get("marketCap")
            w52_h = info.get("fiftyTwoWeekHigh")
            w52_l = info.get("fiftyTwoWeekLow")
            cur_p = info.get("currentPrice") or info.get("regularMarketPrice")

            if pe and 0 < float(pe) < 500:
                fundamentals["本益比(PE)"] = f"{float(pe):.1f}x"
            if div_y and 0 < float(div_y) < 0.30:
                fundamentals["殖利率"] = f"{float(div_y) * 100:.2f}%"
            if mkt_cap and float(mkt_cap) > 0:
                mc = float(mkt_cap)
                fundamentals["總市值"] = f"{mc / 1e8:,.0f} 億台幣" if mkt == "TW" else f"${mc / 1e9:,.1f}B"
            if w52_h and w52_l and cur_p and float(w52_h) > float(w52_l):
                pos = (float(cur_p) - float(w52_l)) / (float(w52_h) - float(w52_l)) * 100.0
                fundamentals["52週區間"] = f"{float(w52_l):,.2f} ~ {float(w52_h):,.2f}"
                fundamentals["52週位階(%)"] = round(max(0.0, min(100.0, pos)), 1)
        except Exception:
            pass

    profile["fundamentals"] = fundamentals
    return profile


def get_peer_stocks_by_tag(tag: str) -> List[Dict[str, str]]:
    """根據點擊的業務屬性標籤，找出同產業/同概念代表性標的"""
    clean_tag = tag.lstrip("#").strip()
    peers: List[Dict[str, str]] = []
    for sym, info in COMPANY_KNOWLEDGE_BASE.items():
        if clean_tag in info["sector"] or any(clean_tag in t or t in clean_tag for t in info["tags"]):
            peers.append({
                "symbol": sym,
                "name": info["name"],
                "market": info["market"],
                "sector": info["sector"],
                "tags": "｜".join(info["tags"][:3]),
            })
    return peers


def enrich_df_with_company_tags(df: pd.DataFrame, default_market: str = "TW") -> pd.DataFrame:
    """為行情或庫存表格快速加上「產業屬性」與「業務標籤」欄位"""
    if df.empty or "代號" not in df.columns:
        return df
    out = df.copy()
    tag_strs, sectors = [], []
    for _, row in out.iterrows():
        sym = str(row.get("代號", ""))
        nm = str(row.get("名稱", sym))
        mkt = str(row.get("市場", default_market))
        prof = get_company_profile_and_tags(sym, nm, mkt, fetch_live_fundamentals=False)
        sectors.append(prof["sector"])
        tag_strs.append("｜".join(prof["tags"][:3]))
    out["產業屬性"] = sectors
    out["業務標籤"] = tag_strs
    return out


# ==============================================================================
# 2. 庫存帳本讀寫、元大 CSV 解析與 GitHub 雲端同步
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

    prof = get_company_profile_and_tags(symbol, name, market, fetch_live_fundamentals=False)
    category = str(rec.get("category", "")).strip() or prof["sector"]

    return {
        "symbol": symbol,
        "name": prof["name"] if (not name or name == symbol) else name,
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
            h = raw["holdings"]
            raw = [{"symbol": k, **v} for k, v in h.items()] if isinstance(h, dict) else h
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
            h = raw["holdings"]
            raw = [{"symbol": k, **v} for k, v in h.items()] if isinstance(h, dict) else h
        if not isinstance(raw, list):
            return []
        return [_normalize_record(x) for x in raw if x.get("symbol")]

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
# 3. 即時匯率與多市場行情資料擷取
# ==============================================================================

def _fetch_yahoo_chart_rest(
    ticker: str,
    interval: str = "1d",
    period: str = "6mo",
    include_prepost: bool = True,
) -> pd.DataFrame:
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        try:
            url = f"https://{host}/v8/finance/chart/{ticker}"
            params = {
                "interval": interval,
                "range": period,
                "includePrePost": "true" if include_prepost else "false",
            }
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
            idx = pd.to_datetime(ts, unit="s", utc=True)
            if ticker.endswith(".TW") or ticker.endswith(".TWO"):
                idx = idx.tz_convert("Asia/Taipei").tz_localize(None)
            elif ticker.endswith("-USD"):
                idx = idx.tz_convert("Asia/Taipei").tz_localize(None)
            else:
                idx = idx.tz_convert("Asia/Taipei").tz_localize(None)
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
                return df
        except Exception:
            continue
    return pd.DataFrame()

# ==============================================================================
# 美股全日交易 (24H / 盤前 / 盤中 / 盤後 / 夜盤) 時段與即時報價引擎
# ==============================================================================

def get_us_market_session_info() -> Dict[str, Any]:
    """判斷目前美股所處之全日交易時段（美東時間 ET & 台灣時間 TST）"""
    try:
        from zoneinfo import ZoneInfo
        now_et = datetime.now(ZoneInfo("America/New_York"))
        now_tw = datetime.now(ZoneInfo("Asia/Taipei"))
    except Exception:
        from datetime import timezone, timedelta
        now_et = datetime.now(timezone(timedelta(hours=-5)))
        now_tw = datetime.now(timezone(timedelta(hours=8)))

    wd = now_et.weekday()  # 0=Mon ... 6=Sun
    hm = now_et.hour * 60 + now_et.minute
    tw_str = now_tw.strftime("%H:%M")

    # 週六全天 或 週日美東 20:00 前為休市
    if wd == 5 or (wd == 6 and hm < 20 * 60):
        return {
            "session": "CLOSED",
            "label": "⏸️ 美股休市 (盤後價)",
            "short_label": "⏸️ 休市",
            "is_extended": True,
            "tw_time": tw_str,
        }
    if 4 * 60 <= hm < 9 * 60 + 30:
        return {
            "session": "PRE",
            "label": "🌅 美股盤前 (Pre-Market)",
            "short_label": "🌅 盤前",
            "is_extended": True,
            "tw_time": tw_str,
        }
    if 9 * 60 + 30 <= hm < 16 * 60:
        return {
            "session": "REGULAR",
            "label": "🔥 美股盤中 (Regular)",
            "short_label": "🔥 盤中",
            "is_extended": False,
            "tw_time": tw_str,
        }
    if 16 * 60 <= hm < 20 * 60:
        return {
            "session": "POST",
            "label": "🌙 美股盤後 (After-Hours)",
            "short_label": "🌙 盤後",
            "is_extended": True,
            "tw_time": tw_str,
        }
    return {
        "session": "OVERNIGHT",
        "label": "🌃 美股夜盤 (24H Overnight)",
        "short_label": "🌃 夜盤",
        "is_extended": True,
        "tw_time": tw_str,
    }


def fetch_us_extended_quote(symbol: str) -> Dict[str, Any]:
    """
    取得美股全日交易（盤前＋盤中＋盤後＋夜盤 24H）最即時報價與漲跌幅。
    """
    sym = symbol.strip().upper()
    sess_info = get_us_market_session_info()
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


def fetch_ohlcv(
    symbol: str,
    market: str = "AUTO",
    interval: str = "1d",
    period: str = "6mo",
    include_prepost: bool = True,
) -> pd.DataFrame:
    s = symbol.strip().upper()
    m = market.strip().upper()

    if interval == "1m":
        periods_to_try = [period if period in ("1d", "2d", "5d") else "2d", "1d", "5d"]
    elif interval in ("2m", "5m", "15m", "30m"):
        periods_to_try = [period if period in ("1d", "5d", "7d", "1mo") else "5d", "5d"]
    elif interval == "60m":
        periods_to_try = [period if period in ("5d", "1mo", "3mo", "6mo") else "1mo", "1mo"]
    else:
        periods_to_try = [period]

    # 去重保持順序
    seen_p = set()
    periods_to_try = [p for p in periods_to_try if not (p in seen_p or seen_p.add(p))]

    candidates = []
    if m == "TW" or (m == "AUTO" and re.match(r"^\d{4,6}[A-Z]?$", s)):
        base = s.replace(".TW", "").replace(".TWO", "")
        candidates = [f"{base}.TWO", f"{base}.TW"] if s.endswith(".TWO") else [f"{base}.TW", f"{base}.TWO"]
    else:
        candidates = [resolve_yf_ticker(s, m)]

    is_us = m == "US" or (m == "AUTO" and not re.match(r"^\d{4,6}[A-Z]?$", s) and s not in DEFAULT_CRYPTO_SYMBOLS and not s.endswith("-USD"))

    for ticker in candidates:
        for per in periods_to_try:
            try:
                df = _fetch_yahoo_chart_rest(ticker, interval=interval, period=per, include_prepost=include_prepost)
                if (df is None or df.empty) and yf is not None:
                    df = yf.Ticker(ticker).history(period=per, interval=interval, prepost=include_prepost, auto_adjust=False)
                    if df is not None and not df.empty and df.index.tz is not None:
                        df.index = df.index.tz_convert("Asia/Taipei").tz_localize(None)
                if df is not None and not df.empty and len(df) >= 2:
                    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
                    df.dropna(subset=["Close"], inplace=True)
                    # 若為美股日K，貼合全日交易最新即時報價更新最新一根K棒
                    if is_us and interval == "1d":
                        ext_q = fetch_us_extended_quote(s)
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
    return pd.DataFrame()
def fetch_quote_batch(records: List[Dict[str, Any]], usd_twd: float) -> pd.DataFrame:
    rows = []
    for rec in records:
        sym = rec["symbol"]
        mkt = rec.get("market", "US")
        yf_sym = resolve_yf_ticker(sym, mkt)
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

        prof = get_company_profile_and_tags(sym, rec.get("name", sym), mkt, fetch_live_fundamentals=False)
        fx = 1.0 if currency == "TWD" else usd_twd
        rows.append({
            "代號": sym,
            "名稱": rec.get("name") or prof["name"],
            "市場": mkt,
            "產業屬性": prof["sector"],
            "業務標籤": "｜".join(prof["tags"][:3]),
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


def fetch_us_sector_screener(sector_name: str) -> pd.DataFrame:
    """
    美股產業類別選股核心引擎：
    批次擷取指定產業（或全部核心美股）的近 2 個月日線，計算漲跌幅、5日動能、月線乖離、量比與 AI 強弱評分。
    """
    if sector_name == "🌐 全部美股賽道":
        symbols = POPULAR_US_UNIVERSE[:45]
    else:
        symbols = US_SECTOR_STOCKS.get(sector_name, US_SECTOR_STOCKS["🤖 AI晶片與半導體"])

    ohlcv_map: Dict[str, pd.DataFrame] = {}

    if yf is not None and len(symbols) > 1:
        try:
            batch = yf.download(
                tickers=symbols,
                period="2mo",
                interval="1d",
                group_by="ticker",
                auto_adjust=False,
                progress=False,
                threads=True,
            )
            if isinstance(batch.columns, pd.MultiIndex):
                top_levels = set(batch.columns.get_level_values(0))
                for sym in symbols:
                    if sym in top_levels:
                        sub = batch[sym].dropna(subset=["Close"])
                        if len(sub) >= 2:
                            ohlcv_map[sym] = sub
        except Exception:
            pass

    rows: List[Dict[str, Any]] = []
    for sym in symbols:
        sub = ohlcv_map.get(sym)
        if sub is None or len(sub) < 2:
            sub = _fetch_yahoo_chart_rest(sym, interval="1d", period="2mo")
        if sub is None or len(sub) < 2:
            continue

        close = sub["Close"].astype(float)
        vol = sub["Volume"].fillna(0).astype(float)
        cur_p = float(close.iloc[-1])
        prev_p = float(close.iloc[-2])
        day_chg = ((cur_p - prev_p) / prev_p * 100.0) if prev_p > 0 else 0.0

        p_5d = float(close.iloc[-6]) if len(close) >= 6 else float(close.iloc[0])
        mom_5d = ((cur_p - p_5d) / p_5d * 100.0) if p_5d > 0 else 0.0

        ma20 = float(close.tail(20).mean())
        ma20_bias = ((cur_p - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0

        cur_vol = float(vol.iloc[-1])
        vol_ma5 = float(vol.tail(6).iloc[:-1].mean()) if len(vol) >= 6 else float(vol.mean())
        vol_ratio = (cur_vol / vol_ma5) if vol_ma5 > 0 else 1.0

        high_20 = float(sub["High"].tail(20).max())
        low_20 = float(sub["Low"].tail(20).min())
        pos_20 = ((cur_p - low_20) / max(high_20 - low_20, 1e-6) * 100.0)

        # AI 快速動能評分 (0~100)
        score = 50.0
        score += np.clip(day_chg * 3.5, -18, 20)
        score += np.clip(mom_5d * 1.8, -16, 18)
        score += 12.0 if ma20_bias > 0 else -10.0
        if day_chg > 0.5 and vol_ratio >= 1.25:
            score += 10.0
        elif day_chg < -1.0 and vol_ratio >= 1.3:
            score -= 10.0
        ai_score = int(np.clip(round(score), 8, 98))

        if ai_score >= 76:
            ai_tag = "🔥 強勢領漲"
        elif ai_score >= 62:
            ai_tag = "⚡ 動能偏多"
        elif mom_5d <= -4.0 and day_chg > 0:
            ai_tag = "💎 跌深反彈"
        elif ai_score >= 45:
            ai_tag = "⚖️ 震盪整理"
        else:
            ai_tag = "❄️ 弱勢回檔"

        prof = get_company_profile_and_tags(sym, sym, "US", fetch_live_fundamentals=False)
        rows.append({
            "代號": sym,
            "名稱": prof["name"],
            "產業類別": prof["sector"],
            "業務標籤": "｜".join(prof["tags"][:3]),
            "現價(USD)": round(cur_p, 2),
            "漲跌幅(%)": round(day_chg, 2),
            "5日動能(%)": round(mom_5d, 2),
            "月線乖離(%)": round(ma20_bias, 2),
            "量比": round(vol_ratio, 2),
            "成交量(百萬股)": round(cur_vol / 1_000_000.0, 2),
            "20日位階(%)": round(pos_20, 1),
            "AI強弱評分": ai_score,
            "AI選股判讀": ai_tag,
        })

    if not rows:
        return pd.DataFrame()
    df_out = pd.DataFrame(rows).sort_values("AI強弱評分", ascending=False).reset_index(drop=True)
    df_out.index = df_out.index + 1
    return df_out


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
        for code, name, mkt_type in fallback_tw:
            tk = f"{code}.{'TW' if mkt_type == '上市' else 'TWO'}"
            sub = _fetch_yahoo_chart_rest(tk, interval="1d", period="5d")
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

    return pd.DataFrame(records)


def fetch_us_market_all() -> pd.DataFrame:
    """彙整美股 NASDAQ / NYSE 熱門與高成交量標的"""
    records: List[Dict[str, Any]] = []
    seen = set()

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

    if len(records) < 50:
        missing = [s for s in POPULAR_US_UNIVERSE if s not in seen][:55]
        for sym in missing:
            sub = _fetch_yahoo_chart_rest(sym, interval="1d", period="5d")
            if len(sub) >= 1:
                c_p = float(sub["Close"].iloc[-1])
                p_c = float(sub["Close"].iloc[-2]) if len(sub) >= 2 else c_p
                o_p = float(sub["Open"].iloc[-1])
                h_p = float(sub["High"].iloc[-1])
                l_p = float(sub["Low"].iloc[-1])
                vol = float(sub["Volume"].iloc[-1])
                seen.add(sym)
                prof = get_company_profile_and_tags(sym, sym, "US", fetch_live_fundamentals=False)
                records.append({
                    "代號": sym,
                    "名稱": prof["name"],
                    "交易所": "NASDAQ/NYSE",
                    "成交價": round(c_p, 2),
                    "開盤": round(o_p, 2),
                    "最高": round(h_p, 2),
                    "最低": round(l_p, 2),
                    "昨收": round(p_c, 2),
                    "漲跌幅(%)": round((c_p - p_c) / p_c * 100.0 if p_c > 0 else 0.0, 2),
                    "成交量(百萬股)": round(vol / 1_000_000.0, 2),
                })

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
                    binance_map[pair[:-4]] = item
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

        prof = get_company_profile_and_tags(sym, sym, "CRYPTO", fetch_live_fundamentals=False)
        dec = 6 if price_usd < 0.1 else (4 if price_usd < 10 else 2)
        rows.append({
            "代號": sym,
            "名稱": prof["name"],
            "產業屬性": prof["sector"],
            "業務標籤": "｜".join(prof["tags"][:3]),
            "USD 報價": round(price_usd, dec),
            "TWD 報價": round(price_usd * usd_twd, 2 if price_usd * usd_twd >= 1 else 4),
            "24H 漲跌幅(%)": round(chg_pct, 2),
            "24H 最高(USD)": round(high_24, dec),
            "24H 最低(USD)": round(low_24, dec),
            "24H 成交額(百萬U)": round(vol_usdt / 1_000_000.0, 2),
        })
    return pd.DataFrame(rows)


# ==============================================================================
# 4. 急拉監控評分與最新 15 分鐘 5分K 短線斜率掃描
# ==============================================================================

def _classify_intraday_ai_tag(gain_pct: float, amp_pct: float, close_pos: float) -> str:
    if gain_pct >= 7.0 and close_pos >= 0.85:
        return "🔥 強勢鎖高突破"
    if gain_pct >= 3.0 and close_pos >= 0.75:
        return "⚡ 帶量急拉轉強"
    if amp_pct >= 5.0 and close_pos < 0.45:
        return "⚠️ 衝高回落留上影"
    if gain_pct > 0 and close_pos >= 0.65:
        return "📈 穩健推升墊高"
    return "⚖️ 盤中震盪換手"


def compute_surge_ranking(df_market: pd.DataFrame, top_n: int = 30, market: str = "TW") -> pd.DataFrame:
    if df_market.empty:
        return df_market
    df = df_market.copy()
    prev_c = df["昨收"].replace(0, np.nan).fillna(df["成交價"])
    high_p = df["最高"]
    low_p = df["最低"]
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
        _classify_intraday_ai_tag(g, a, c)
        for g, a, c in zip(gain_pct, amp_pct, close_pos)
    ]

    df = df[df["漲跌幅(%)"] > 0].sort_values("急拉評分", ascending=False).head(top_n).reset_index(drop=True)
    df = enrich_df_with_company_tags(df, default_market=market)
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
        prof = get_company_profile_and_tags(sym, sym, market, fetch_live_fundamentals=False)

        results.append({
            "代號": sym,
            "名稱": prof["name"],
            "業務標籤": "｜".join(prof["tags"][:2]),
            "最新現價": round(p_end, 2),
            "15分鐘漲幅斜率(%)": round(slope_pct, 2),
            "5分K量能放大倍數": round(vol_ratio, 2),
            "AI短線判斷": "🔥 急拉噴出(留意追高)" if slope_pct >= 1.2 and vol_ratio >= 1.5 else ("⚡ 溫和墊高(順勢偏多)" if slope_pct > 0.3 else "⚖️ 橫盤整理"),
        })
    if not results:
        return pd.DataFrame()
    return pd.DataFrame(results).sort_values("15分鐘漲幅斜率(%)", ascending=False).reset_index(drop=True)


# ==============================================================================
# 5. 技術分析指標、價量參考線、趨勢線與費波那契計算
# ==============================================================================

def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close = out["Close"]
    high = out["High"]
    low = out["Low"]
    vol = out["Volume"]

    for w in (5, 10, 20, 60):
        out[f"MA{w}"] = close.rolling(w).mean()
    out["EMA12"] = close.ewm(span=12, adjust=False).mean()
    out["EMA26"] = close.ewm(span=26, adjust=False).mean()

    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    out["BB_MID"] = bb_mid
    out["BB_UPPER"] = bb_mid + 2.0 * bb_std
    out["BB_LOWER"] = bb_mid - 2.0 * bb_std

    out["VOL_MA5"] = vol.rolling(5).mean()

    out["MACD"] = out["EMA12"] - out["EMA26"]
    out["MACD_SIGNAL"] = out["MACD"].ewm(span=9, adjust=False).mean()
    out["MACD_HIST"] = out["MACD"] - out["MACD_SIGNAL"]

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

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    out["RSI14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    typical_price = (high + low + close) / 3.0
    cum_vol = vol.cumsum().replace(0, np.nan)
    out["VWAP"] = (typical_price * vol).cumsum() / cum_vol

    return out


def compute_price_volume_levels(df: pd.DataFrame, bins: int = 30) -> Dict[str, Any]:
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    vol = df["Volume"]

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

    slope, intercept = np.polyfit(x, y, 1)
    reg_line = slope * x + intercept
    resid_std = float(np.std(y - reg_line))
    reg_upper = reg_line + 1.5 * resid_std
    reg_lower = reg_line - 1.5 * resid_std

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
        "reg_slope": float(slope),
    }


# ==============================================================================
# 6. AI 多維度智能判斷引擎（個股技術籌碼診斷 ＋ 投組健檢）
# ==============================================================================

def ai_analyze_stock(
    df: pd.DataFrame,
    symbol: str,
    market: str,
    pv_info: Dict[str, Any],
    tr_info: Dict[str, Any],
    profile: Dict[str, Any],
) -> Dict[str, Any]:
    """多因子 AI 評分、關鍵支撐壓力計算與白話操盤診斷生成"""
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else last

    close = float(last["Close"])
    prev_close = float(prev["Close"])
    chg_pct = ((close - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0

    ma5 = float(last["MA5"]) if pd.notna(last["MA5"]) else close
    ma10 = float(last["MA10"]) if pd.notna(last["MA10"]) else close
    ma20 = float(last["MA20"]) if pd.notna(last["MA20"]) else close
    ma60 = float(last["MA60"]) if pd.notna(last["MA60"]) else ma20

    k_val = float(last["K"])
    d_val = float(last["D"])
    k_prev = float(prev["K"])
    d_prev = float(prev["D"])
    rsi = float(last["RSI14"])
    macd_hist = float(last["MACD_HIST"])
    macd_hist_prev = float(prev["MACD_HIST"])

    vol = float(last["Volume"])
    vol_ma5 = float(last["VOL_MA5"]) if pd.notna(last["VOL_MA5"]) and float(last["VOL_MA5"]) > 0 else max(vol, 1.0)
    vol_ratio = vol / vol_ma5

    poc = float(pv_info["poc"])
    vwap = float(last["VWAP"]) if pd.notna(last["VWAP"]) else close
    bb_up = float(last["BB_UPPER"]) if pd.notna(last["BB_UPPER"]) else close * 1.05
    bb_low = float(last["BB_LOWER"]) if pd.notna(last["BB_LOWER"]) else close * 0.95

    bullets: List[str] = []

    # 1. 趨勢動能分 (0~100)
    trend_pts = 50.0
    if close > ma5 > ma10 > ma20:
        trend_pts += 32.0
        bullets.append("✅ **均線多頭排列**：現價站穩 MA5/MA10/MA20 之上，短中期上攻架構完整。")
    elif close > ma20 and close > ma60:
        trend_pts += 18.0
        bullets.append("✅ **中長線偏多格局**：股價維持月線（MA20）與季線（MA60）上方，多方掌控節奏。")
    elif close < ma5 < ma10 < ma20:
        trend_pts -= 30.0
        bullets.append("⚠️ **均線空頭反壓**：股價跌破短中期均線，反彈易遇解套賣壓，宜控管部位。")
    elif close < ma20:
        trend_pts -= 15.0
        bullets.append("⚠️ **失守月線支撐**：現價位於 MA20 下方，短線進入整理修正。")
    else:
        bullets.append("⚖️ **均線糾結整理**：短中期均線靠攏，等待帶量表態方向。")

    trend_pts += 8.0 if tr_info.get("reg_slope", 0.0) > 0 else -6.0
    trend_score = int(np.clip(round(trend_pts), 5, 98))

    # 2. 擺盪指標分 (0~100)
    osc_pts = 50.0
    if k_prev <= d_prev and k_val > d_val and k_val < 55:
        osc_pts += 25.0
        bullets.append(f"⚡ **KD 低檔黃金交叉**：K({k_val:.1f}) 向上突破 D({d_val:.1f})，短線轉強訊號浮現。")
    elif k_val > d_val:
        osc_pts += 10.0
    elif k_prev >= d_prev and k_val < d_val and k_val > 70:
        osc_pts -= 22.0
        bullets.append(f"⚠️ **KD 高檔死亡交叉**：K({k_val:.1f}) 跌破 D({d_val:.1f})，留意獲利了結賣壓。")
    else:
        osc_pts -= 8.0

    if rsi >= 75:
        osc_pts -= 6.0
        bullets.append(f"⚠️ **RSI 過熱區 ({rsi:.1f})**：短線乖離已大，切忌追高，可等回測均線承接。")
    elif rsi <= 28:
        osc_pts += 14.0
        bullets.append(f"⚡ **RSI 超賣區 ({rsi:.1f})**：短線超跌乖離過大，醞釀技術性反彈契機。")
    elif 50 <= rsi < 75:
        osc_pts += 10.0

    if macd_hist > 0 and macd_hist > macd_hist_prev:
        osc_pts += 14.0
    elif macd_hist > macd_hist_prev and macd_hist <= 0:
        osc_pts += 10.0
        bullets.append("⚡ **MACD 綠柱收斂**：空方動能減弱，買盤逐步回溫。")
    elif macd_hist < 0 and macd_hist < macd_hist_prev:
        osc_pts -= 14.0
    osc_score = int(np.clip(round(osc_pts), 5, 98))

    # 3. 量價籌碼分 (0~100)
    vol_pts = 50.0
    if close >= poc and close >= vwap:
        vol_pts += 22.0
        bullets.append(f"✅ **站穩籌碼核心區**：現價高於 POC ({poc:,.2f}) 與 VWAP ({vwap:,.2f})，下檔具實質買盤支撐。")
    elif close < poc and close < vwap:
        vol_pts -= 18.0
        bullets.append(f"⚠️ **位於套牢籌碼下方**：上方 POC 密集區 ({poc:,.2f}) 形成短線反壓。")

    if chg_pct > 1.0 and vol_ratio >= 1.3:
        vol_pts += 20.0
        bullets.append(f"🔥 **量增價漲攻擊盤**：成交量達 5 日均量 {vol_ratio:.1f} 倍，主力資金進場。")
    elif chg_pct < -1.5 and vol_ratio >= 1.4:
        vol_pts -= 22.0
        bullets.append(f"⚠️ **帶量下殺警訊**：成交量放大至 5 日均量 {vol_ratio:.1f} 倍且收黑，短線籌碼鬆動。")
    elif chg_pct < 0 and vol_ratio < 0.8:
        vol_pts += 6.0
    vol_score = int(np.clip(round(vol_pts), 5, 98))

    # 4. 波動位階分 (0~100)
    bb_span = max(bb_up - bb_low, 1e-6)
    bb_pos = (close - bb_low) / bb_span
    risk_pts = 55.0
    if 0.45 <= bb_pos <= 0.82:
        risk_pts += 20.0
    elif bb_pos > 0.95:
        risk_pts -= 10.0
    elif bb_pos < 0.15:
        risk_pts += 8.0
    risk_score = int(np.clip(round(risk_pts), 10, 95))

    total_score = int(round(trend_score * 0.35 + osc_score * 0.25 + vol_score * 0.25 + risk_score * 0.15))

    if total_score >= 78:
        signal_label, signal_color = "🔥 強力偏多", "#ef4444"
        action_advice = "趨勢與量能同步轉強，可順勢偏多操作，沿 MA5 或 MA10 設移動停利。"
    elif total_score >= 60:
        signal_label, signal_color = "📈 震盪偏多", "#f97316"
        action_advice = "多方結構佔優，建議拉回測試月線（MA20）或 POC 支撐區分批布局，不追高。"
    elif total_score >= 42:
        signal_label, signal_color = "⚖️ 中立觀望", "#eab308"
        action_advice = "多空訊號交錯，建議區間操作或等待帶量突破壓力線後再加碼。"
    elif total_score >= 25:
        signal_label, signal_color = "⚠️ 偏空轉弱", "#22c55e"
        action_advice = "短線技術面轉弱，持有者宜守好支撐停損位，空手者暫勿急於接刀。"
    else:
        signal_label, signal_color = "❄️ 弱勢空頭", "#16a34a"
        action_advice = "均線空頭排列且籌碼承壓，建議保守觀望，待底部帶量止跌再評估。"

    candidates_sup = [v for v in (ma20, poc, vwap, bb_low) if v < close]
    support_price = max(candidates_sup) if candidates_sup else close * 0.94

    candidates_res = [v for v in (bb_up, float(tr_info["res_line"][-1]), float(df["High"].tail(20).max())) if v > close]
    resistance_price = min(candidates_res) if candidates_res else close * 1.06

    downside = max(close - support_price, close * 0.01)
    upside = max(resistance_price - close, close * 0.01)
    rr_ratio = round(upside / downside, 2)

    dec = 4 if (market == "CRYPTO" and close < 10) else 2
    return {
        "total_score": total_score,
        "trend_score": trend_score,
        "osc_score": osc_score,
        "vol_score": vol_score,
        "risk_score": risk_score,
        "signal_label": signal_label,
        "signal_color": signal_color,
        "action_advice": action_advice,
        "support_price": round(support_price, dec),
        "resistance_price": round(resistance_price, dec),
        "rr_ratio": rr_ratio,
        "vol_ratio": round(vol_ratio, 2),
        "rsi": round(rsi, 1),
        "k": round(k_val, 1),
        "d": round(d_val, 1),
        "bullets": bullets[:4],
    }


def ai_analyze_portfolio(val_df: pd.DataFrame, usd_twd: float) -> Dict[str, Any]:
    """AI 投資組合健檢：集中度風險、產業屬性分布、強弱勢持股診斷、幣別配置"""
    if val_df.empty:
        return {}

    total_twd = float(val_df["台幣市值(TWD)"].sum())
    if total_twd <= 0:
        return {}

    df = val_df.copy()
    df["權重(%)"] = (df["台幣市值(TWD)"] / total_twd * 100.0).round(1)

    max_holding = df.sort_values("台幣市值(TWD)", ascending=False).iloc[0]
    sector_grp = df.groupby("產業屬性", as_index=False)["台幣市值(TWD)"].sum().sort_values("台幣市值(TWD)", ascending=False)
    sector_grp["佔比(%)"] = (sector_grp["台幣市值(TWD)"] / total_twd * 100.0).round(1)
    top_sector = sector_grp.iloc[0]

    tw_val = float(df[df["市場"] == "TW"]["台幣市值(TWD)"].sum())
    usd_val = float(df[df["市場"].isin(["US", "CRYPTO"])]["台幣市值(TWD)"].sum())
    tw_pct = round(tw_val / total_twd * 100.0, 1)
    usd_pct = round(usd_val / total_twd * 100.0, 1)

    best_row = df.sort_values("報酬率(%)", ascending=False).iloc[0]
    worst_row = df.sort_values("報酬率(%)", ascending=True).iloc[0]

    health_score = 84
    insights: List[str] = []

    if float(max_holding["權重(%)"]) > 45.0:
        health_score -= 15
        insights.append(
            f"⚠️ **單一標的集中度偏高**：**{max_holding['名稱']} ({max_holding['代號']})** 佔總資產 **{max_holding['權重(%)']}%**，建議適度分散降低波動風險。"
        )
    else:
        insights.append(
            f"✅ **個股權重分散良好**：最大持股 **{max_holding['名稱']}** 佔比 **{max_holding['權重(%)']}%**。"
        )

    if float(top_sector["佔比(%)"]) > 60.0 and len(df) >= 2:
        health_score -= 12
        insights.append(
            f"⚠️ **產業屬性高度集中**：「**{top_sector['產業屬性']}**」佔比 **{top_sector['佔比(%)']}%**，可搭配防禦型 ETF 或跨產業標的平衡。"
        )
    else:
        insights.append(
            f"✅ **產業配置均衡**：主力配置於「**{top_sector['產業屬性']} ({top_sector['佔比(%)']}%)**」。"
        )

    if float(best_row["報酬率(%)"]) >= 15.0:
        insights.append(
            f"🚀 **強勢領漲標的**：**{best_row['名稱']}** 報酬率 **{best_row['報酬率(%)']:+.2f}%**，可採移動停利鎖定獲利。"
        )
    if float(worst_row["報酬率(%)"]) <= -10.0:
        health_score -= 8
        insights.append(
            f"🩺 **弱勢觀察標的**：**{worst_row['名稱']}** 報酬率 **{worst_row['報酬率(%)']:+.2f}%**，點選該股進入 AI 看盤檢視關鍵支撐。"
        )

    insights.append(f"💱 **幣別配置**：台幣資產 **{tw_pct}%** ｜ 美元/加密資產 **{usd_pct}%**（匯率 {usd_twd:.2f}）。")

    return {
        "health_score": max(30, min(98, health_score)),
        "insights": insights,
        "sector_df": sector_grp,
        "tw_pct": tw_pct,
        "usd_pct": usd_pct,
    }
