# -*- coding: utf-8 -*-
"""
neo_dashboard.py  -  NeoTrader-style market dashboard for Ganesh (Y V Ganesh)
==========================================================================
Panels (Dashboard tab):
  1. Performance      - sectoral indices % change (Day / Week / Month) or F&O top movers
  2. Market bias      - donut of F&O stocks: Price / RSI / ADX buckets
  3. Trend            - TA Trend gauge (15-min technicals) + PCR Trend gauge (Dhan option chain)
  4. Today's Turning Time - times when the index actually turned today (5-min swing pivots)
  5. Market Overview  - F&O stock tiles: Well set bull / Well set bear /
                        Taking guard bull / Taking guard bear  (Age, stars, change %)
News tab:
  - Indexes news, all F&O stocks news (tagged with stock names), or one stock's news

Data: Yahoo Finance (free, no token).  PCR: Dhan option chain (uses your .env token).
If the Dhan token has expired, only the PCR gauge shows "n/a" - everything else works.

Run:  double-click Run_Neo_Dashboard.bat   (opens in your browser)
"""

import os
import re
import html
import time
import datetime as dt
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import numpy as np
import pandas as pd
import requests
import streamlit as st
import plotly.graph_objects as go

try:
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None

HERE = os.path.dirname(os.path.abspath(__file__))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

# ----------------------------------------------------------------------------
# SETTINGS (change here if you like)
# ----------------------------------------------------------------------------
REFRESH_SECONDS = 60          # auto-refresh interval when "Auto refresh" is ticked
DAILY_HISTORY = "1y"          # daily candles downloaded for F&O stocks
PCR_BUY_LEVEL = 1.10          # PCR at/above this  -> "Buy"
PCR_SELL_LEVEL = 0.80         # PCR at/below this  -> "Sell"

# ----------------------------------------------------------------------------
# Indices and sectors (Yahoo symbols; several tried for each, first that works wins)
# ----------------------------------------------------------------------------
TREND_INDICES = {
    "NIFTY 50": {"yahoo": "^NSEI", "dhan_id": 13},
    "BANK NIFTY": {"yahoo": "^NSEBANK", "dhan_id": 25},
    "SENSEX": {"yahoo": "^BSESN", "dhan_id": 51},
    "FIN NIFTY": {"yahoo": "NIFTY_FIN_SERVICE.NS", "dhan_id": 27},
}

INDEX_CARDS = {
    "NIFTY 50": ["^NSEI"],
    "BANK NIFTY": ["^NSEBANK"],
    "SENSEX": ["^BSESN"],
    "FIN NIFTY": ["NIFTY_FIN_SERVICE.NS"],
    "MIDCAP SELECT": ["NIFTY_MID_SELECT.NS"],
    "NIFTY NEXT 50": ["^NSMIDCP"],
    "INDIA VIX": ["^INDIAVIX"],
}

SECTORS = {
    "NIFTY BANK": ["^NSEBANK"],
    "NIFTY FIN SERVICE": ["NIFTY_FIN_SERVICE.NS", "^CNXFIN"],
    "NIFTY AUTO": ["^CNXAUTO"],
    "NIFTY CONSR DURBL": ["NIFTY_CONSR_DURBL.NS", "^CNXCONSUM"],
    "NIFTY FMCG": ["^CNXFMCG"],
    "NIFTY HEALTHCARE": ["NIFTY_HEALTHCARE.NS"],
    "NIFTY MEDIA": ["^CNXMEDIA"],
    "NIFTY METAL": ["^CNXMETAL"],
    "NIFTY OIL AND GAS": ["NIFTY_OIL_AND_GAS.NS"],
    "NIFTY ENERGY": ["^CNXENERGY"],
    "NIFTY PHARMA": ["^CNXPHARMA"],
    "NIFTY PSU BANK": ["^CNXPSUBANK"],
    "NIFTY PVT BANK": ["NIFTY_PVT_BANK.NS", "^NIFTYPVTBANK"],
    "NIFTY REALTY": ["^CNXREALTY"],
    "NIFTY IT": ["^CNXIT"],
    "NIFTY INFRA": ["^CNXINFRA"],
    "NIFTY PSE": ["^CNXPSE"],
}

# ----------------------------------------------------------------------------
# F&O stock list  (symbol : words used to spot the company in news headlines)
# To use your own list, put one NSE symbol per line in fno_symbols.txt
# in the same folder - it will be used instead of this list.
# ----------------------------------------------------------------------------
FNO_STOCKS = {
    "AARTIIND": ["Aarti Industries"], "ABB": ["ABB India"], "ABCAPITAL": ["Aditya Birla Capital"],
    "ACC": ["ACC"], "ADANIENT": ["Adani Enterprises"], "ADANIPORTS": ["Adani Ports"],
    "ADANIGREEN": ["Adani Green"], "ADANIENSOL": ["Adani Energy"], "ALKEM": ["Alkem"],
    "AMBUJACEM": ["Ambuja"], "APOLLOHOSP": ["Apollo Hospitals"], "ASHOKLEY": ["Ashok Leyland"],
    "ASIANPAINT": ["Asian Paints"], "ASTRAL": ["Astral"], "AUBANK": ["AU Small Finance", "AU Bank"],
    "AUROPHARMA": ["Aurobindo"], "AXISBANK": ["Axis Bank"], "BAJAJ-AUTO": ["Bajaj Auto"],
    "BAJAJFINSV": ["Bajaj Finserv"], "BAJFINANCE": ["Bajaj Finance"], "BANDHANBNK": ["Bandhan"],
    "BANKBARODA": ["Bank of Baroda"], "BANKINDIA": ["Bank of India"], "BEL": ["Bharat Electronics", "BEL"],
    "BHARATFORG": ["Bharat Forge"], "BHARTIARTL": ["Bharti Airtel", "Airtel"], "BHEL": ["BHEL"],
    "BIOCON": ["Biocon"], "BOSCHLTD": ["Bosch"], "BPCL": ["BPCL"], "BRITANNIA": ["Britannia"],
    "BSE": ["BSE Ltd", "BSE share"], "CANBK": ["Canara Bank"], "CDSL": ["CDSL"],
    "CGPOWER": ["CG Power"], "CHOLAFIN": ["Cholamandalam"], "CIPLA": ["Cipla"],
    "COALINDIA": ["Coal India"], "COFORGE": ["Coforge"], "COLPAL": ["Colgate"],
    "CONCOR": ["Container Corp", "Concor"], "CROMPTON": ["Crompton"], "CUMMINSIND": ["Cummins"],
    "DABUR": ["Dabur"], "DALBHARAT": ["Dalmia Bharat"], "DEEPAKNTR": ["Deepak Nitrite"],
    "DIVISLAB": ["Divi's", "Divis Lab"], "DIXON": ["Dixon"], "DLF": ["DLF"],
    "DMART": ["Avenue Supermarts", "DMart"], "DRREDDY": ["Dr Reddy", "Dr. Reddy"],
    "EICHERMOT": ["Eicher", "Royal Enfield"], "ETERNAL": ["Eternal", "Zomato"],
    "EXIDEIND": ["Exide"], "FEDERALBNK": ["Federal Bank"], "GAIL": ["GAIL"],
    "GLENMARK": ["Glenmark"], "GMRAIRPORT": ["GMR"], "GODREJCP": ["Godrej Consumer"],
    "GODREJPROP": ["Godrej Properties"], "GRASIM": ["Grasim"], "HAL": ["Hindustan Aeronautics", "HAL"],
    "HAVELLS": ["Havells"], "HCLTECH": ["HCL Tech", "HCLTech"], "HDFCAMC": ["HDFC AMC"],
    "HDFCBANK": ["HDFC Bank"], "HDFCLIFE": ["HDFC Life"], "HEROMOTOCO": ["Hero MotoCorp"],
    "HINDALCO": ["Hindalco"], "HINDPETRO": ["HPCL", "Hindustan Petroleum"],
    "HINDUNILVR": ["Hindustan Unilever", "HUL"], "HINDZINC": ["Hindustan Zinc"],
    "ICICIBANK": ["ICICI Bank"], "ICICIGI": ["ICICI Lombard"], "ICICIPRULI": ["ICICI Prudential"],
    "IDEA": ["Vodafone Idea", "Vi "], "IDFCFIRSTB": ["IDFC First"], "IEX": ["Indian Energy Exchange", "IEX"],
    "INDHOTEL": ["Indian Hotels", "Taj Hotels"], "INDIANB": ["Indian Bank"], "INDIGO": ["IndiGo", "InterGlobe"],
    "INDUSINDBK": ["IndusInd"], "INDUSTOWER": ["Indus Towers"], "INFY": ["Infosys"],
    "IOC": ["Indian Oil", "IOC"], "IRCTC": ["IRCTC"], "IRFC": ["IRFC"], "ITC": ["ITC"],
    "JINDALSTEL": ["Jindal Steel"], "JIOFIN": ["Jio Financial"], "JSWENERGY": ["JSW Energy"],
    "JSWSTEEL": ["JSW Steel"], "JUBLFOOD": ["Jubilant Food"], "KALYANKJIL": ["Kalyan Jewellers"],
    "KOTAKBANK": ["Kotak Mahindra", "Kotak Bank"], "KPITTECH": ["KPIT"], "LAURUSLABS": ["Laurus"],
    "LICHSGFIN": ["LIC Housing"], "LICI": ["LIC "], "LODHA": ["Lodha", "Macrotech"],
    "LT": ["Larsen", "L&T"], "LTIM": ["LTIMindtree"], "LUPIN": ["Lupin"],
    "M&M": ["Mahindra & Mahindra", "M&M"], "MANAPPURAM": ["Manappuram"], "MARICO": ["Marico"],
    "MARUTI": ["Maruti"], "MAXHEALTH": ["Max Healthcare"], "MCX": ["MCX"],
    "MFSL": ["Max Financial"], "MOTHERSON": ["Motherson"], "MPHASIS": ["Mphasis"],
    "MUTHOOTFIN": ["Muthoot"], "NATIONALUM": ["Nalco", "National Aluminium"], "NAUKRI": ["Info Edge", "Naukri"],
    "NESTLEIND": ["Nestle"], "NHPC": ["NHPC"], "NMDC": ["NMDC"], "NTPC": ["NTPC"],
    "NYKAA": ["Nykaa"], "OBEROIRLTY": ["Oberoi Realty"], "OFSS": ["Oracle Financial", "OFSS"],
    "OIL": ["Oil India"], "ONGC": ["ONGC"], "PAGEIND": ["Page Industries"], "PAYTM": ["Paytm", "One97"],
    "PERSISTENT": ["Persistent"], "PETRONET": ["Petronet"], "PFC": ["Power Finance", "PFC"],
    "PIDILITIND": ["Pidilite"], "PIIND": ["PI Industries"], "PNB": ["Punjab National", "PNB"],
    "POLICYBZR": ["PB Fintech", "Policybazaar"], "POLYCAB": ["Polycab"], "POWERGRID": ["Power Grid"],
    "PRESTIGE": ["Prestige Estates"], "RBLBANK": ["RBL Bank"], "RECLTD": ["REC Ltd", "REC "],
    "RELIANCE": ["Reliance"], "SAIL": ["SAIL", "Steel Authority"], "SBICARD": ["SBI Card"],
    "SBILIFE": ["SBI Life"], "SBIN": ["SBI", "State Bank"], "SHREECEM": ["Shree Cement"],
    "SHRIRAMFIN": ["Shriram Finance"], "SIEMENS": ["Siemens"], "SRF": ["SRF"],
    "SUNPHARMA": ["Sun Pharma"], "SUPREMEIND": ["Supreme Industries"], "SUZLON": ["Suzlon"],
    "TATACHEM": ["Tata Chemicals"], "TATACOMM": ["Tata Communications"], "TATACONSUM": ["Tata Consumer"],
    "TATAELXSI": ["Tata Elxsi"], "TATAMOTORS": ["Tata Motors"], "TATAPOWER": ["Tata Power"],
    "TATASTEEL": ["Tata Steel"], "TCS": ["TCS", "Tata Consultancy"], "TECHM": ["Tech Mahindra"],
    "TITAN": ["Titan"], "TORNTPHARM": ["Torrent Pharma"], "TRENT": ["Trent"],
    "TVSMOTOR": ["TVS Motor"], "ULTRACEMCO": ["UltraTech"], "UNIONBANK": ["Union Bank"],
    "UNITDSPR": ["United Spirits"], "UPL": ["UPL"], "VBL": ["Varun Beverages"],
    "VEDL": ["Vedanta"], "VOLTAS": ["Voltas"], "WIPRO": ["Wipro"], "YESBANK": ["Yes Bank"],
    "ZYDUSLIFE": ["Zydus"],
}

INDEX_NEWS_WORDS = ["nifty", "sensex", "bank nifty", "banknifty", "fin nifty", "india vix",
                    "stock market", "dalal street", "market close", "market open", "f&o", "fii", "dii",
                    "rbi", "gift nifty", "sgx nifty"]

GENERAL_FEEDS = {
    "ET Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "ET Stocks": "https://economictimes.indiatimes.com/markets/stocks/news/rssfeeds/2146842.cms",
    "Moneycontrol Markets": "https://www.moneycontrol.com/rss/marketreports.xml",
    "Moneycontrol Buzzing": "https://www.moneycontrol.com/rss/buzzingstocks.xml",
    "Mint Markets": "https://www.livemint.com/rss/markets",
    "Business Standard": "https://www.business-standard.com/rss/markets-106.rss",
}

POS_WORDS = ["surge", "jump", "rally", "gain", "rise", "rises", "soar", "up ", "high", "record", "beat",
             "upgrade", "buy", "bullish", "profit up", "order win", "bags order", "wins", "approval", "outperform"]
NEG_WORDS = ["fall", "falls", "drop", "slump", "crash", "plunge", "decline", "down ", "low", "miss", "cut",
             "downgrade", "sell", "bearish", "loss", "probe", "penalty", "raid", "fraud", "weak", "underperform"]

# ----------------------------------------------------------------------------
# Indicator helpers
# ----------------------------------------------------------------------------
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def dmi_adx(high, low, close, n=14):
    """Wilder DMI: returns (+DI, -DI, ADX)."""
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    a = 1 / n
    atr = tr.ewm(alpha=a, adjust=False).mean()
    pdi = 100 * pd.Series(plus_dm, index=high.index).ewm(alpha=a, adjust=False).mean() / atr.replace(0, np.nan)
    mdi = 100 * pd.Series(minus_dm, index=high.index).ewm(alpha=a, adjust=False).mean() / atr.replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    adx = dx.ewm(alpha=a, adjust=False).mean()
    return pdi.fillna(0), mdi.fillna(0), adx.fillna(0)


# ----------------------------------------------------------------------------
# Data download (cached)
# ----------------------------------------------------------------------------
def _split_download(raw, tickers):
    """yf.download output -> {ticker: OHLCV DataFrame}"""
    out = {}
    if raw is None or len(raw) == 0:
        return out
    if isinstance(raw.columns, pd.MultiIndex):
        lvl0 = set(raw.columns.get_level_values(0))
        for t in tickers:
            if t in lvl0:
                df = raw[t].dropna(how="all")
                if len(df):
                    out[t] = df
    else:
        df = raw.dropna(how="all")
        if len(df) and len(tickers) == 1:
            out[tickers[0]] = df
    return out


@st.cache_data(ttl=300, show_spinner=False)
def download(tickers, period, interval):
    tickers = list(tickers)
    if yf is None or not tickers:
        return {}
    try:
        raw = yf.download(tickers, period=period, interval=interval, group_by="ticker",
                          auto_adjust=False, threads=True, progress=False)
    except Exception:
        return {}
    return _split_download(raw, tickers)


def fno_symbols():
    path = os.path.join(HERE, "fno_symbols.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            syms = [ln.strip().upper() for ln in f if ln.strip() and not ln.startswith("#")]
        if syms:
            return syms
    return list(FNO_STOCKS.keys())


def to_yahoo(sym):
    return sym + ".NS"


@st.cache_data(ttl=300, show_spinner=False)
def sector_data():
    """Daily closes for each sector, trying alternative Yahoo symbols."""
    all_cands = sorted({c for lst in SECTORS.values() for c in lst})
    got = download(tuple(all_cands), "6mo", "1d")
    res = {}
    for name, cands in SECTORS.items():
        for c in cands:
            if c in got and len(got[c]) > 25:
                res[name] = got[c]
                break
    return res


def cut_to_date(df, as_of):
    """Keep candles up to and including as_of date (for the date picker)."""
    if as_of is None or df is None or len(df) == 0:
        return df
    idx = df.index
    if getattr(idx, "tz", None) is not None:
        dates = idx.tz_convert(IST).date
    else:
        dates = idx.date
    return df[np.array(dates) <= as_of]


def pct_change_over(df, bars):
    c = df["Close"].dropna()
    if len(c) <= bars:
        return np.nan
    return (c.iloc[-1] / c.iloc[-1 - bars] - 1) * 100


# ----------------------------------------------------------------------------
# Stock classification: Well set bull / bear, Taking guard bull / bear
# ----------------------------------------------------------------------------
CATS = ["Well set bull", "Well set bear", "Taking guard bull", "Taking guard bear"]


def classify_series(df):
    """Return DataFrame with per-day category + indicators for one stock."""
    c, h, l, v = df["Close"], df["High"], df["Low"], df["Volume"]
    e20, e50 = ema(c, 20), ema(c, 50)
    r = rsi(c)
    pdi, mdi, adx = dmi_adx(h, l, c)
    vavg = v.rolling(20).mean()

    wsb = (c > e20) & (e20 > e50) & (pdi > mdi) & (r >= 55) & (adx >= 20)
    wsr = (c < e20) & (e20 < e50) & (mdi > pdi) & (r <= 45) & (adx >= 20)
    # Uptrend still intact (EMA20 above EMA50, close above EMA50) but pausing / pulling back
    tgb = (~wsb) & (e20 > e50) & (c > e50) & ((c < e20) | (r < 55) | (adx < 20))
    tgr = (~wsr) & (e20 < e50) & (c < e50) & ((c > e20) | (r > 45) | (adx < 20))

    cat = pd.Series("", index=df.index)
    cat[tgr] = "Taking guard bear"
    cat[tgb] = "Taking guard bull"
    cat[wsr] = "Well set bear"
    cat[wsb] = "Well set bull"

    out = pd.DataFrame({"cat": cat, "close": c, "rsi": r, "adx": adx, "pdi": pdi, "mdi": mdi,
                        "vol_ratio": v / vavg})
    out["chg"] = c.pct_change() * 100
    return out


def stars_for(row, cat):
    s = 1
    if row["vol_ratio"] >= 1.2:
        s += 1
    if "Well set" in cat and row["adx"] >= 25:
        s += 1
    elif "guard" in cat and 40 <= row["rsi"] <= 60:
        s += 1
    return min(s, 3)


@st.cache_data(ttl=300, show_spinner=False)
def stock_daily():
    syms = fno_symbols()
    data = download(tuple(to_yahoo(s) for s in syms), DAILY_HISTORY, "1d")
    return {s: data[to_yahoo(s)] for s in syms if to_yahoo(s) in data}


def build_overview(daily, as_of):
    rows = []
    for sym, df in daily.items():
        d = cut_to_date(df, as_of)
        if d is None or len(d) < 60:
            continue
        k = classify_series(d.dropna(subset=["Close"]))
        last = k.iloc[-1]
        cat = last["cat"]
        age = 0
        for val in reversed(k["cat"].tolist()):
            if val == cat:
                age += 1
            else:
                break
        rows.append({"symbol": sym, "cat": cat, "age": age if cat else 0,
                     "stars": stars_for(last, cat) if cat else 0,
                     "chg": float(last["chg"]), "close": float(last["close"]),
                     "rsi": float(last["rsi"]), "adx": float(last["adx"]),
                     "pdi": float(last["pdi"]), "mdi": float(last["mdi"])})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# Index trend (15-min), turning time (5-min), PCR (Dhan)
# ----------------------------------------------------------------------------
def ta_trend(df15):
    """6 checks on 15-min candles -> score 0..6"""
    if df15 is None or len(df15) < 60:
        return None
    c, h, l = df15["Close"], df15["High"], df15["Low"]
    e20, e50 = ema(c, 20), ema(c, 50)
    r = rsi(c)
    pdi, mdi, _ = dmi_adx(h, l, c)
    macd = ema(c, 12) - ema(c, 26)
    sig = ema(macd, 9)
    # VWAP of the last session (index volume is 0 on Yahoo -> use typical-price average)
    idx = df15.index.tz_convert(IST) if df15.index.tz is not None else df15.index
    last_day = idx[-1].date()
    today = df15[np.array(idx.date) == last_day]
    tp = (today["High"] + today["Low"] + today["Close"]) / 3
    vol = today["Volume"].replace(0, np.nan)
    vwap = (tp * vol).sum() / vol.sum() if vol.notna().any() else tp.mean()
    checks = {
        "Close > EMA20": c.iloc[-1] > e20.iloc[-1],
        "EMA20 > EMA50": e20.iloc[-1] > e50.iloc[-1],
        "RSI > 50": r.iloc[-1] > 50,
        "+DI > -DI": pdi.iloc[-1] > mdi.iloc[-1],
        "MACD > Signal": macd.iloc[-1] > sig.iloc[-1],
        "Close > VWAP": c.iloc[-1] > vwap,
    }
    score = sum(bool(v) for v in checks.values())
    label = "Bullish" if score >= 4 else ("Bearish" if score <= 2 else "Neutral")
    return {"score": score, "label": label, "checks": checks}


def turning_times(df5, k=3, top=3):
    """Swing pivots on the latest session's 5-min candles; return the `top` biggest turns."""
    if df5 is None or len(df5) < 10:
        return [], None
    idx = df5.index.tz_convert(IST) if df5.index.tz is not None else df5.index
    last_day = idx[-1].date()
    mask = np.array(idx.date) == last_day
    d = df5[mask]
    t = idx[mask]
    if len(d) < 2 * k + 2:
        return [], last_day
    H, L = d["High"].values, d["Low"].values
    piv = []
    for i in range(k, len(d) - k):
        if H[i] == H[i - k:i + k + 1].max():
            piv.append((i, "High", H[i]))
        elif L[i] == L[i - k:i + k + 1].min():
            piv.append((i, "Low", L[i]))
    scored = []
    for j, (i, kind, price) in enumerate(piv):
        nxt = piv[j + 1][2] if j + 1 < len(piv) else d["Close"].values[-1]
        scored.append((abs(nxt - price), t[i].strftime("%H:%M"), kind, price))
    scored.sort(reverse=True)
    best = sorted(scored[:top], key=lambda x: x[1])
    return [{"time": s[1], "kind": s[2], "price": s[3], "move": s[0]} for s in best], last_day


def load_env():
    env = dict(os.environ)
    path = os.path.join(HERE, ".env")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for ln in f:
                ln = ln.strip()
                if ln and not ln.startswith("#") and "=" in ln:
                    k, v = ln.split("=", 1)
                    env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return env


def _dhan_creds():
    env = load_env()
    cid = env.get("DHAN_CLIENT_ID") or env.get("CLIENT_ID")
    tok = env.get("DHAN_ACCESS_TOKEN") or env.get("ACCESS_TOKEN") or env.get("DHAN_TOKEN")
    return cid, tok


def _unwrap(j):
    while isinstance(j, dict) and "data" in j and isinstance(j["data"], (dict, list)):
        j = j["data"]
    return j


@st.cache_data(ttl=120, show_spinner=False)
def dhan_pcr(dhan_id):
    """Total PE OI / total CE OI for the nearest expiry. Returns (pcr, expiry, error)."""
    cid, tok = _dhan_creds()
    if not cid or not tok:
        return None, None, "Dhan client id / token not found in .env"
    seg = "IDX_I"
    hdr = {"access-token": tok, "client-id": str(cid), "Content-Type": "application/json"}
    try:
        r = requests.post("https://api.dhan.co/v2/optionchain/expirylist",
                          json={"UnderlyingScrip": dhan_id, "UnderlyingSeg": seg}, headers=hdr, timeout=10)
        exps = _unwrap(r.json())
        if not isinstance(exps, list) or not exps:
            return None, None, f"expiry list error: {str(r.text)[:120]}"
        today = dt.datetime.now(IST).date().isoformat()
        exps = sorted(e for e in exps if e >= today) or sorted(exps)
        exp = exps[0]
        time.sleep(3.1)  # Dhan allows 1 option-chain request per 3 s
        r = requests.post("https://api.dhan.co/v2/optionchain",
                          json={"UnderlyingScrip": dhan_id, "UnderlyingSeg": seg, "Expiry": exp},
                          headers=hdr, timeout=10)
        j = _unwrap(r.json())
        oc = j.get("oc", {}) if isinstance(j, dict) else {}
        ce = pe = 0.0
        for strike in oc.values():
            ce += float((strike.get("ce") or {}).get("oi", 0) or 0)
            pe += float((strike.get("pe") or {}).get("oi", 0) or 0)
        if ce <= 0:
            return None, exp, "option chain empty (token expired?)"
        return pe / ce, exp, None
    except Exception as e:  # network / token problems
        return None, None, str(e)[:120]


def pcr_history_update(name, pcr):
    """Keep today's PCR readings in pcr_log.csv to show its direction."""
    path = os.path.join(HERE, "pcr_log.csv")
    now = dt.datetime.now(IST)
    row = pd.DataFrame([{"time": now.strftime("%Y-%m-%d %H:%M"), "index": name, "pcr": round(pcr, 3)}])
    try:
        old = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=row.columns)
        old = old[old["time"].astype(str).str[:10] == now.strftime("%Y-%m-%d")]
        allr = pd.concat([old, row], ignore_index=True)
        allr.to_csv(path, index=False)
        mine = allr[allr["index"] == name]
        return float(mine["pcr"].iloc[0]) if len(mine) else pcr
    except Exception:
        return pcr


# ----------------------------------------------------------------------------
# News
# ----------------------------------------------------------------------------
def _parse_rss(xml_text, source):
    items = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items
    for it in root.iter("item"):
        title = html.unescape((it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate") or ""
        src = it.findtext("source") or source
        try:
            when = parsedate_to_datetime(pub).astimezone(IST)
        except Exception:
            when = None
        if title:
            items.append({"title": title, "link": link, "when": when, "source": src})
    return items


@st.cache_data(ttl=180, show_spinner=False)
def fetch_feed(url, source):
    try:
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        return _parse_rss(r.text, source)
    except Exception:
        return []


def google_news(query):
    q = requests.utils.quote(query)
    return fetch_feed(f"https://news.google.com/rss/search?q={q}+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
                      "Google News")


def sentiment(title):
    t = " " + title.lower() + " "
    p = sum(w in t for w in POS_WORDS)
    n = sum(w in t for w in NEG_WORDS)
    return "pos" if p > n else ("neg" if n > p else "neu")


def tag_stocks(title):
    tags = []
    for sym, words in FNO_STOCKS.items():
        for w in words:
            if len(w.strip()) <= 4:
                if re.search(r"\b" + re.escape(w.strip()) + r"\b", title):
                    tags.append(sym)
                    break
            elif w.lower() in title.lower():
                tags.append(sym)
                break
    return tags


def dedupe_sort(items):
    seen, out = set(), []
    for it in items:
        key = re.sub(r"[^a-z0-9]", "", it["title"].lower())[:80]
        if key not in seen:
            seen.add(key)
            out.append(it)
    out.sort(key=lambda x: x["when"] or dt.datetime(2000, 1, 1, tzinfo=IST), reverse=True)
    return out


@st.cache_data(ttl=300, show_spinner=False)
def index_data():
    """Daily (1y) and 15-min (30d) candles for each index card."""
    cands = tuple(sorted({c for lst in INDEX_CARDS.values() for c in lst}))
    daily = download(cands, "1y", "1d")
    m15 = download(cands, "30d", "15m")
    res = {}
    for name, lst in INDEX_CARDS.items():
        for c in lst:
            if c in daily and len(daily[c]) > 60:
                res[name] = (daily[c].dropna(subset=["Close"]), m15.get(c))
                break
    return res


def index_cards_panel():
    st.markdown("<div class='ptitle'>Indexes</div>", unsafe_allow_html=True)
    data = index_data()
    if not data:
        st.info("No index data from Yahoo right now.")
        return
    names = list(data)
    per_row = 4
    for i in range(0, len(names), per_row):
        cols = st.columns(per_row)
        for j, name in enumerate(names[i:i + per_row]):
            d, d15 = data[name]
            c = d["Close"]
            last, prev = float(c.iloc[-1]), float(c.iloc[-2])
            chg = (last / prev - 1) * 100
            col = GREEN if chg >= 0 else RED
            if name == "INDIA VIX":
                mood = "Fear rising" if chg > 3 else ("Calm" if chg < -3 else "Steady")
                cols[j].markdown(
                    f"<div class='panel'><b style='color:#e2e8f0'>{name}</b><br>"
                    f"<span style='font-size:22px;color:{col}'>{last:.2f}</span> "
                    f"<span style='color:{col}'>{chg:+.2f}%</span><br>"
                    f"<span class='meta'>{mood} · day range {float(d['Low'].iloc[-1]):.2f}-"
                    f"{float(d['High'].iloc[-1]):.2f}</span></div>", unsafe_allow_html=True)
                continue
            k = classify_series(d)
            cat = k["cat"].iloc[-1] or "No clear trend"
            age = 0
            for v in reversed(k["cat"].tolist()):
                if v == k["cat"].iloc[-1]:
                    age += 1
                else:
                    break
            tt = ta_trend(d15)
            tlab = f"{tt['label']} {tt['score']}/6" if tt else "n/a"
            tcol = GREEN if tt and tt["label"] == "Bullish" else RED if tt and tt["label"] == "Bearish" else "#eab308"
            ccol = GREEN if "bull" in cat else RED if "bear" in cat else "#94a3b8"
            h, l = float(d["High"].iloc[-1]), float(d["Low"].iloc[-1])
            ph, pl, pc = float(d["High"].iloc[-1]), float(d["Low"].iloc[-1]), last
            pivot = (ph + pl + pc) / 3
            bc = (ph + pl) / 2
            tc = 2 * pivot - bc
            cols[j].markdown(
                f"<div class='panel'><b style='color:#e2e8f0'>{name}</b><br>"
                f"<span style='font-size:22px;color:{col}'>{last:,.1f}</span> "
                f"<span style='color:{col}'>{chg:+.2f}% ({last - prev:+,.0f})</span><br>"
                f"<span style='color:{ccol}'>{cat}</span> <span class='meta'>age {age if cat != 'No clear trend' else 0}</span><br>"
                f"<span class='meta'>15-min:</span> <span style='color:{tcol}'>{tlab}</span><br>"
                f"<span class='meta'>RSI {k['rsi'].iloc[-1]:.0f} · ADX {k['adx'].iloc[-1]:.0f} · "
                f"H {h:,.0f} L {l:,.0f}</span><br>"
                f"<span class='meta'>Next-day CPR {min(bc, tc):,.0f} / {pivot:,.0f} / {max(bc, tc):,.0f}</span>"
                f"</div>", unsafe_allow_html=True)


# ----------------------------------------------------------------------------
# UI helpers
# ----------------------------------------------------------------------------
GREEN, RED, GREY = "#22c55e", "#ef4444", "#64748b"
CSS = """
<style>
.stApp {background:#0b1220;}
.block-container {padding-top:1.2rem; padding-bottom:1rem; max-width:100%;}
h1,h2,h3,h4,p,span,label,div {font-family: 'Consolas','Segoe UI',monospace;}
.panel {background:#111a2e; border:1px solid #1f2a44; border-radius:10px; padding:10px 14px; margin-bottom:10px;}
.ptitle {color:#e2e8f0; font-size:18px; font-weight:700; margin-bottom:4px;}
.tile {border-radius:6px; padding:6px 8px; margin:3px 0; color:#fff; font-size:12px; line-height:1.35;}
.tile b {font-size:13px;}
.tbull {background:#15803d;} .tbear {background:#b91c1c;}
.tgb {background:#166534; opacity:.85;} .tgr {background:#7f1d1d; opacity:.9;}
.tflat {background:#334155;}
.star {color:#facc15;} .stardim {color:#475569;}
.turn {text-align:center; color:#e2e8f0;} .turn .t {font-size:22px; font-weight:700;}
.news {border-left:4px solid #334155; background:#0f172a; padding:6px 10px; margin:5px 0; border-radius:4px;}
.news.pos {border-left-color:#22c55e;} .news.neg {border-left-color:#ef4444;}
.news a {color:#e2e8f0; text-decoration:none; font-size:14px;} .news a:hover {color:#38bdf8;}
.meta {color:#94a3b8; font-size:11px;}
.chip {background:#1e3a8a; color:#bfdbfe; border-radius:4px; padding:1px 5px; margin-right:4px; font-size:11px;}
.clock {color:#38bdf8; font-size:14px; text-align:right;}
</style>
"""


def gauge(value_pct, label, color, sub=""):
    fig = go.Figure(go.Pie(values=[value_pct, 100 - value_pct], hole=0.78, sort=False,
                           marker=dict(colors=[color, "#1f2937"]), textinfo="none", hoverinfo="skip",
                           direction="clockwise", rotation=0))
    fig.update_layout(showlegend=False, height=190, margin=dict(l=5, r=5, t=5, b=5),
                      paper_bgcolor="rgba(0,0,0,0)",
                      annotations=[dict(text=f"<b>{label}</b><br><span style='font-size:11px'>{sub}</span>",
                                        showarrow=False, font=dict(color=color, size=16))])
    return fig


def stars_html(n):
    return "".join("<span class='star'>★</span>" if i < n else "<span class='stardim'>★</span>"
                   for i in range(3))


def show_chart(fig):
    """Works on both new (width=) and old (use_container_width=) Streamlit."""
    try:
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    except TypeError:
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def plot_dark(fig, h):
    fig.update_layout(height=h, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color="#cbd5e1", size=11), margin=dict(l=5, r=5, t=10, b=5))
    return fig


# ----------------------------------------------------------------------------
# PAGE
# ----------------------------------------------------------------------------
def password_ok():
    """If NEO_PASSWORD is set in .env (on the server), ask for it once per browser session."""
    pw = load_env().get("NEO_PASSWORD", "")
    if not pw or st.session_state.get("neo_ok"):
        return True
    st.markdown("<div class='ptitle'>🔒 YVG Neo Dashboard</div>", unsafe_allow_html=True)
    typed = st.text_input("Password", type="password")
    if st.button("Open"):
        if typed == pw:
            st.session_state["neo_ok"] = True
            st.rerun()
        else:
            st.error("Wrong password")
    return False


def main():
    st.set_page_config(page_title="Neo Dashboard - YVG", layout="wide", page_icon="📊")
    st.markdown(CSS, unsafe_allow_html=True)
    if not password_ok():
        return

    top = st.columns([6, 2, 2])
    top[0].markdown("<div class='ptitle' style='font-size:22px'>📊 YVG Neo Dashboard</div>",
                    unsafe_allow_html=True)
    auto = top[1].checkbox(f"Auto refresh ({REFRESH_SECONDS}s)", value=False)
    if top[1].button("🔄 Refresh now"):
        st.cache_data.clear()
        st.rerun()
    top[2].markdown(f"<div class='clock'>{dt.datetime.now(IST).strftime('%d-%b-%Y  %H:%M:%S')} IST</div>",
                    unsafe_allow_html=True)

    tab_dash, tab_news = st.tabs(["📈 Dashboard", "📰 News"])

    with tab_dash:
        dashboard_tab()
    with tab_news:
        news_tab()

    if auto:
        time.sleep(REFRESH_SECONDS)
        st.rerun()


def dashboard_tab():
    with st.spinner("Downloading F&O stock data (first time takes ~30-60 seconds)..."):
        daily = stock_daily()

    index_cards_panel()

    # ---------------- Row 1: Performance | Market bias | Trend ----------------
    c1, c2, c3 = st.columns([1.25, 1, 1])

    # 1. PERFORMANCE
    with c1:
        st.markdown("<div class='ptitle'>Performance</div>", unsafe_allow_html=True)
        a, b = st.columns(2)
        span = a.selectbox("Period", ["Day", "Week", "Month"], key="perf_span", label_visibility="collapsed")
        view = b.selectbox("View", ["Sectoral", "F&O top gainers/losers"], key="perf_view",
                           label_visibility="collapsed")
        bars = {"Day": 1, "Week": 5, "Month": 21}[span]
        if view == "Sectoral":
            sec = sector_data()
            vals = {k: pct_change_over(v, bars) for k, v in sec.items()}
        else:
            ch = {s: pct_change_over(df, bars) for s, df in daily.items()}
            ser = pd.Series(ch).dropna().sort_values()
            ser = pd.concat([ser.head(8), ser.tail(8)])
            vals = ser.to_dict()
        ser = pd.Series(vals).dropna()
        if view == "Sectoral":
            ser = ser.iloc[::-1]
        if len(ser):
            fig = go.Figure(go.Bar(x=ser.values, y=ser.index, orientation="h",
                                   marker_color=[GREEN if v >= 0 else RED for v in ser.values],
                                   text=[f"{v:+.2f}%" for v in ser.values], textposition="outside"))
            fig.update_xaxes(zeroline=True, zerolinecolor="#475569", gridcolor="#1f2937")
            show_chart(plot_dark(fig, 430))
        else:
            st.info("No sector data from Yahoo right now.")

    # 2. MARKET BIAS
    with c2:
        st.markdown("<div class='ptitle'>Market bias · F&O stocks</div>", unsafe_allow_html=True)
        mode = st.radio("Indicator", ["Price", "RSI", "ADX"], horizontal=True, key="bias_mode",
                        label_visibility="collapsed")
        buckets = {}
        for s, df in daily.items():
            d = df.dropna(subset=["Close"])
            if len(d) < 30:
                continue
            if mode == "Price":
                v = (d["Close"].iloc[-1] / d["Close"].iloc[-2] - 1) * 100
                b_ = "Up > 1%" if v > 1 else "Up 0-1%" if v >= 0 else "Down 0-1%" if v > -1 else "Down > 1%"
            elif mode == "RSI":
                v = rsi(d["Close"]).iloc[-1]
                b_ = "RSI > 60" if v > 60 else "RSI 50-60" if v >= 50 else "RSI 40-50" if v >= 40 else "RSI < 40"
            else:
                p, m, ax = dmi_adx(d["High"], d["Low"], d["Close"])
                up = p.iloc[-1] > m.iloc[-1]
                strong = ax.iloc[-1] >= 25
                b_ = ("Strong up" if strong else "Weak up") if up else ("Strong down" if strong else "Weak down")
            buckets[b_] = buckets.get(b_, 0) + 1
        order = {"Price": ["Up > 1%", "Up 0-1%", "Down 0-1%", "Down > 1%"],
                 "RSI": ["RSI > 60", "RSI 50-60", "RSI 40-50", "RSI < 40"],
                 "ADX": ["Strong up", "Weak up", "Weak down", "Strong down"]}[mode]
        cols = ["#16a34a", "#84cc16", "#f87171", "#991b1b"]
        vals = [buckets.get(o, 0) for o in order]
        tot = sum(vals) or 1
        bull = (vals[0] + vals[1]) / tot * 100
        fig = go.Figure(go.Pie(labels=order, values=vals, hole=0.5, sort=False,
                               marker=dict(colors=cols, line=dict(color="#0b1220", width=2)),
                               textinfo="value", textfont=dict(color="white")))
        fig.update_layout(legend=dict(orientation="h", y=-0.08, font=dict(size=10)),
                          annotations=[dict(text=f"<b>{bull:.0f}%</b><br>bullish", showarrow=False,
                                            font=dict(color=GREEN if bull >= 50 else RED, size=15))])
        show_chart(plot_dark(fig, 400))

    # 3. TREND + 4. TURNING TIME
    with c3:
        st.markdown("<div class='ptitle'>Trend</div>", unsafe_allow_html=True)
        idx_name = st.selectbox("Index", list(TREND_INDICES), key="trend_idx", label_visibility="collapsed")
        info = TREND_INDICES[idx_name]
        d15 = download((info["yahoo"],), "30d", "15m").get(info["yahoo"])
        tt = ta_trend(d15)
        g1, g2 = st.columns(2)
        with g1:
            if tt:
                col = GREEN if tt["label"] == "Bullish" else RED if tt["label"] == "Bearish" else "#eab308"
                show_chart(gauge(tt["score"] / 6 * 100, tt["label"], col, f"{tt['score']}/6"))
            else:
                show_chart(gauge(0, "n/a", GREY))
            st.markdown("<div style='text-align:center;color:#cbd5e1'>TA Trend (15-min)</div>",
                        unsafe_allow_html=True)
        with g2:
            pcr, exp, err = dhan_pcr(info["dhan_id"])
            if pcr:
                first = pcr_history_update(idx_name, pcr)
                lab = "Buy" if pcr >= PCR_BUY_LEVEL else "Sell" if pcr <= PCR_SELL_LEVEL else "Neutral"
                col = GREEN if lab == "Buy" else RED if lab == "Sell" else "#eab308"
                arrow = "▲" if pcr > first + 0.02 else "▼" if pcr < first - 0.02 else "▬"
                pct = max(0, min(100, (pcr - 0.5) / 1.0 * 100))
                show_chart(gauge(pct, lab, col, f"PCR {pcr:.2f} {arrow}"))
            else:
                show_chart(gauge(0, "n/a", GREY, "PCR"))
            st.markdown("<div style='text-align:center;color:#cbd5e1'>PCR Trend</div>", unsafe_allow_html=True)
            if err:
                st.caption(f"PCR: {err}")
            elif exp:
                st.caption(f"Expiry {exp} · ▲▼ = vs first reading today")
        if tt:
            with st.expander("TA checks"):
                for k, v in tt["checks"].items():
                    st.markdown(f"{'🟢' if v else '🔴'} {k}")

        d5 = download((info["yahoo"],), "5d", "5m").get(info["yahoo"])
        turns, day = turning_times(d5)
        st.markdown(f"<div class='ptitle' style='font-size:15px'>🕒 Turning Time "
                    f"<span class='meta'>{day.strftime('%d-%b') if day else ''}</span></div>",
                    unsafe_allow_html=True)
        tc = st.columns(3)
        for i in range(3):
            if i < len(turns):
                t = turns[i]
                col = RED if t["kind"] == "High" else GREEN
                tc[i].markdown(f"<div class='turn'>Time {i+1}<div class='t' style='color:{col}'>{t['time']}</div>"
                               f"<span class='meta'>{t['kind']} {t['price']:.0f}</span></div>",
                               unsafe_allow_html=True)
            else:
                tc[i].markdown(f"<div class='turn'>Time {i+1}<div class='t'>--</div></div>", unsafe_allow_html=True)

    # ---------------- Row 2: Market Overview ----------------
    st.markdown("<div class='ptitle'>Market Overview · F&O stocks</div>", unsafe_allow_html=True)
    f = st.columns([1.2, 1.2, 1.2, 1, 1, 1.4])
    as_of = f[0].date_input("As of date", value=dt.datetime.now(IST).date(), key="ov_date")
    sort_by = f[1].selectbox("Sort by", ["Symbol", "Change %", "Age", "Stars"], key="ov_sort")
    search = f[2].text_input("Search symbol", key="ov_search").strip().upper()
    lo = f[3].number_input("Change % from", value=0.0, step=0.5, key="ov_lo")
    hi = f[4].number_input("to", value=20.0, step=0.5, key="ov_hi")
    max_age = f[5].slider("Max age (days)", 1, 60, 60, key="ov_age")

    ov = build_overview(daily, as_of)
    if ov.empty:
        st.warning("No stock data yet - check internet / Yahoo, then press Refresh now.")
        return
    counts = ov["cat"].value_counts()
    cat = st.radio("Category", CATS, horizontal=True, key="ov_cat",
                   format_func=lambda c: f"{c} ({counts.get(c, 0)})", label_visibility="collapsed")
    sub = ov[ov["cat"] == cat].copy()
    sub = sub[(sub["chg"].abs() >= lo) & (sub["chg"].abs() <= hi) & (sub["age"] <= max_age)]
    if search:
        sub = sub[sub["symbol"].str.contains(search, regex=False)]
    key = {"Symbol": "symbol", "Change %": "chg", "Age": "age", "Stars": "stars"}[sort_by]
    sub = sub.sort_values(key, ascending=(key == "symbol"))

    css = {"Well set bull": "tbull", "Well set bear": "tbear",
           "Taking guard bull": "tgb", "Taking guard bear": "tgr"}[cat]
    if sub.empty:
        st.info("No stocks in this category with these filters.")
    else:
        per_row = 7
        recs = sub.to_dict("records")
        for i in range(0, len(recs), per_row):
            cols = st.columns(per_row)
            for j, r in enumerate(recs[i:i + per_row]):
                good = (r["chg"] >= 0) == ("bull" in cat)
                klass = css if good else "tflat"
                cols[j].markdown(
                    f"<div class='tile {klass}'><b>{r['symbol']}</b><br>"
                    f"Age: {r['age']} &nbsp;{stars_html(r['stars'])} &nbsp;<b>{r['chg']:+.2f}%</b><br>"
                    f"<span style='font-size:10px;opacity:.8'>₹{r['close']:.1f} · RSI {r['rsi']:.0f} · "
                    f"ADX {r['adx']:.0f}</span></div>", unsafe_allow_html=True)

    # Chart of one stock
    with st.expander("📉 Chart a stock from this list"):
        pick = st.selectbox("Stock", sub["symbol"].tolist() or ov["symbol"].tolist(), key="ov_chart")
        df = cut_to_date(daily.get(pick), as_of)
        if df is not None and len(df):
            df = df.tail(120)
            fig = go.Figure(go.Candlestick(x=df.index, open=df["Open"], high=df["High"], low=df["Low"],
                                           close=df["Close"], increasing_line_color=GREEN,
                                           decreasing_line_color=RED, name=pick))
            fig.add_trace(go.Scatter(x=df.index, y=ema(df["Close"], 20), name="EMA20", line=dict(color="#38bdf8")))
            fig.add_trace(go.Scatter(x=df.index, y=ema(df["Close"], 50), name="EMA50", line=dict(color="#f59e0b")))
            fig.update_layout(xaxis_rangeslider_visible=False)
            fig.update_xaxes(gridcolor="#1f2937")
            fig.update_yaxes(gridcolor="#1f2937")
            show_chart(plot_dark(fig, 420))

    with st.expander("ℹ️ What the categories mean"):
        st.markdown("""
- **Well set bull** – Close > EMA20 > EMA50, +DI > -DI, RSI ≥ 55, ADX ≥ 20 (trend running up)
- **Well set bear** – Close < EMA20 < EMA50, -DI > +DI, RSI ≤ 45, ADX ≥ 20 (trend running down)
- **Taking guard bull** – uptrend intact (EMA20 > EMA50, close > EMA50) but pausing / pulling back
- **Taking guard bear** – downtrend intact (EMA20 < EMA50, close < EMA50) but pausing / bouncing
- **Age** – how many trading days the stock has been in this category without a break
- **Stars** – 1 base + 1 if volume ≥ 1.2× 20-day average + 1 if ADX ≥ 25 (well set) or RSI 40-60 (taking guard)
- Grey tile = today's move is against the category (e.g. bull stock down today)
- These are my own rules, not NeoTrader's secret formula. Daily candles; today's candle is live during market hours.
""")


def news_tab():
    st.markdown("<div class='ptitle'>📰 Market News</div>", unsafe_allow_html=True)
    a, b, c = st.columns([1.3, 1.3, 1])
    mode = a.radio("Show", ["Indexes", "All F&O stocks", "One stock"], horizontal=True, key="news_mode")
    stock = None
    if mode == "One stock":
        stock = b.selectbox("Stock", sorted(FNO_STOCKS), key="news_stock")
    tone = c.selectbox("Tone", ["All", "Positive only", "Negative only"], key="news_tone")
    limit = st.slider("Max headlines", 20, 200, 60, step=10, key="news_limit")

    items = []
    with st.spinner("Fetching news..."):
        general = []
        for name, url in GENERAL_FEEDS.items():
            general += fetch_feed(url, name)
        if mode == "Indexes":
            items += google_news("Nifty OR Sensex OR \"Bank Nifty\" stock market")
            items += [it for it in general if any(w in it["title"].lower() for w in INDEX_NEWS_WORDS)]
        elif mode == "All F&O stocks":
            for it in general:
                tags = tag_stocks(it["title"])
                if tags:
                    it = dict(it, tags=tags)
                    items.append(it)
            items += [dict(it, tags=tag_stocks(it["title"])) for it in google_news("NSE F&O stocks in news")]
        else:
            name = FNO_STOCKS[stock][0]
            items += google_news(f"\"{name}\" share")
            items += [it for it in general if stock in tag_stocks(it["title"])]

    items = dedupe_sort(items)
    if tone != "All":
        want = "pos" if tone.startswith("Positive") else "neg"
        items = [it for it in items if sentiment(it["title"]) == want]

    if not items:
        st.info("No headlines found right now (check internet). Try Refresh now.")
        return
    pos = sum(sentiment(i["title"]) == "pos" for i in items)
    neg = sum(sentiment(i["title"]) == "neg" for i in items)
    st.markdown(f"<span class='meta'>{len(items)} headlines · 🟢 {pos} positive · 🔴 {neg} negative · "
                f"tone is a simple keyword guess</span>", unsafe_allow_html=True)
    for it in items[:limit]:
        s = sentiment(it["title"])
        when = it["when"].strftime("%d-%b %H:%M") if it["when"] else ""
        tags = "".join(f"<span class='chip'>{t}</span>" for t in it.get("tags", [])[:4])
        st.markdown(f"<div class='news {s}'>{tags}<a href='{html.escape(it['link'])}' target='_blank'>"
                    f"{html.escape(it['title'])}</a><div class='meta'>{when} · {html.escape(str(it['source']))}</div>"
                    f"</div>", unsafe_allow_html=True)


if __name__ == "__main__":
    main()
