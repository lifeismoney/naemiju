"""매일 장 마감 후 시세·금리를 받아 data/market.json을 갱신한다.

- 주가·지수·환율·원자재: yfinance (Yahoo Finance)
- 미국채 금리: 미국 재무부 공식 일일 금리 CSV → 실패하면 Yahoo → FRED 순서로 시도
한 종목이 실패해도 나머지는 갱신하고, 실패한 종목은 이전 값을 유지한다.
"""
import csv
import io
import json
import math
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import pandas as pd
import yfinance as yf

OUT = Path(__file__).resolve().parent.parent / "data" / "market.json"
KST = timezone(timedelta(hours=9))

# key: (야후 티커, 표시 이름, 기간, 간격, 소수 자리)
YAHOO = {
    "ixic": ("^IXIC", "나스닥", "1y", "1d", 2),
    "sox": ("^SOX", "반도체 SOX", "1y", "1d", 2),
    "spx": ("^GSPC", "S&P500", "1y", "1d", 2),
    "dji": ("^DJI", "다우", "1y", "1d", 2),
    "nvda": ("NVDA", "엔비디아", "1y", "1d", 2),
    "avgo": ("AVGO", "브로드컴", "1y", "1d", 2),
    "soxl": ("SOXL", "SOXL", "6mo", "1d", 2),
    "vix": ("^VIX", "VIX", "6mo", "1d", 2),
    "usdkrw": ("KRW=X", "원달러", "5y", "1wk", 1),
    "wti": ("CL=F", "WTI 유가", "6mo", "1d", 2),
    "gold": ("GC=F", "금", "6mo", "1d", 2),
    "btc": ("BTC-USD", "비트코인", "6mo", "1d", 0),
}
# key: (재무부 CSV 열 이름, 야후 티커, FRED 시리즈, 표시 이름)
RATES = {
    "us10y": ("10 Yr", "^TNX", "DGS10", "미국채 10년"),
    "us2y": ("2 Yr", "2YY=F", "DGS2", "미국채 2년"),
    "us30y": ("30 Yr", "^TYX", "DGS30", "미국채 30년"),
}
UA = {"User-Agent": "Mozilla/5.0 (naemiju data bot; +https://github.com/lifeismoney/naemiju)"}


def summarize(name, dates, closes, digits):
    closes = [round(c, digits) for c in closes]
    last, prev = closes[-1], closes[-2]
    high = max(closes)
    return {
        "name": name,
        "dates": dates,
        "close": closes,
        "last": last,
        "chg1d": round((last / prev - 1) * 100, 2),
        "high": high,
        "highDate": dates[closes.index(high)],
        "dd": round((last / high - 1) * 100, 1),
        "asOf": dates[-1],
    }


HEAT_STOCKS = [("AAPL","애플"),("MSFT","마이크로소프트"),("NVDA","엔비디아"),("GOOGL","알파벳"),("AMZN","아마존"),("META","메타"),
    ("TSLA","테슬라"),("AVGO","브로드컴"),("TSM","TSMC"),("AMD","AMD"),("MU","마이크론"),("ASML","ASML"),("PLTR","팔란티어"),
    ("NFLX","넷플릭스"),("LLY","일라이릴리"),("JPM","JP모건"),("COST","코스트코"),("XOM","엑슨모빌")]
HEAT_SECTORS = [("XLK","기술"),("XLC","통신"),("XLY","경기소비재"),("XLF","금융"),("XLV","헬스케어"),("XLI","산업재"),
    ("XLE","에너지"),("XLP","필수소비재"),("XLU","유틸리티"),("XLB","소재"),("XLRE","부동산")]


def fetch_heat(ref_dates=None, old=None):
    """대형주·섹터 ETF의 하루·5일 등락률. 한 번에 받아 요청 수를 줄인다.
    야후가 최근 거래일 하나를 빠뜨리면(ref_dates=나스닥 날짜에는 있는데 여기엔 없음) 지난번에 저장한 종가로 메운다."""
    prevc = {}
    for r in ((old or {}).get("stocks", []) + (old or {}).get("sectors", [])):
        if r.get("c") is not None:
            prevc[r["t"]] = (r["asOf"], r["c"])
    allt = [t for t, _ in HEAT_STOCKS + HEAT_SECTORS]
    df = yf.download(allt, period="1mo", interval="1d", auto_adjust=False, progress=False, group_by="column")["Close"]
    rows = {}
    for t in allt:
        c = df[t].dropna() if t in df else None
        if c is None or len(c) < 6:
            continue
        c = pd.Series(c.values, index=[d.strftime("%Y-%m-%d") for d in c.index])
        c = c[~c.index.duplicated(keep="last")]
        if t in prevc and prevc[t][0] not in c.index and ref_dates and prevc[t][0] in ref_dates and prevc[t][0] > c.index[0]:
            c = pd.concat([c, pd.Series([prevc[t][1]], index=[prevc[t][0]])]).sort_index()
        gap = bool(ref_dates) and any(c.index[-2] < d < c.index[-1] for d in ref_dates)
        rows[t] = {"d1": round((c.iloc[-1] / c.iloc[-2] - 1) * 100, 2), "d5": round((c.iloc[-1] / c.iloc[-6] - 1) * 100, 2),
                   "asOf": c.index[-1], "c": round(float(c.iloc[-1]), 4)}
        if gap:
            rows[t]["gap"] = True
    pack = lambda lst: [dict(t=t, n=n, **rows[t]) for t, n in lst if t in rows]
    return {"stocks": pack(HEAT_STOCKS), "sectors": pack(HEAT_SECTORS)}



def fetch_cnn_fg():
    """CNN 공포·탐욕 지수. 공개 페이지가 쓰는 JSON을 읽는다. 실패하면 None."""
    import urllib.request
    req = urllib.request.Request("https://production.dataviz.cnn.io/index/fearandgreed/graphdata", headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Accept": "application/json", "Referer": "https://edition.cnn.com/", "Origin": "https://edition.cnn.com"})
    d = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
    f = d["fear_and_greed"]
    keys = [("market_momentum_sp500", "주가 모멘텀"), ("stock_price_strength", "주가 강도"), ("stock_price_breadth", "주가 폭"),
            ("put_call_options", "풋/콜 옵션"), ("market_volatility_vix", "시장 변동성"), ("safe_haven_demand", "안전자산 수요"),
            ("junk_bond_demand", "정크본드 수요")]
    parts = [{"name": n, "v": round(d[k]["score"]), "rating": d[k].get("rating")} for k, n in keys if k in d and "score" in d[k]]
    return {"score": round(f["score"]), "rating": f.get("rating"), "time": f.get("timestamp"),
            "prev": {k: round(f[k]) for k in ("previous_close", "previous_1_week", "previous_1_month", "previous_1_year") if f.get(k) is not None},
            "parts": parts}

def fetch_yahoo(ticker, period, interval):
    t = yf.Ticker(ticker)
    df = t.history(period=period, interval=interval, auto_adjust=False)
    if interval == "1d":
        # 긴 기간 요청은 마지막 하루가 빠질 때가 있어 최근 5일을 한 번 더 받아 합친다
        recent = t.history(period="5d", interval="1d", auto_adjust=False)
        df = pd.concat([df, recent])
        df = df[~df.index.duplicated(keep="last")].sort_index()
        try:  # 개별 종목은 일봉 반영이 늦을 때가 있어 다른 경로로 한 번 더
            dl = yf.download(ticker, period="5d", interval="1d", auto_adjust=False, progress=False)
            if hasattr(dl.columns, "levels"):
                dl.columns = dl.columns.get_level_values(0)
            df = pd.concat([df, dl[["Close"]]])
            df = df[~df.index.duplicated(keep="last")].sort_index()
        except Exception:  # noqa: BLE001
            pass
    df = df.dropna(subset=["Close"])
    if len(df) < 2:
        raise ValueError("데이터 부족")
    # 출처마다 시간대 표기가 달라 같은 날이 두 번 들어올 수 있으므로 날짜 문자열로 하나만 남긴다
    by_day = {}
    for d, v in zip(df.index, df["Close"]):
        by_day[d.strftime("%Y-%m-%d")] = float(v)
    dates = sorted(by_day)
    closes = [by_day[d] for d in dates]
    if interval == "1d":
        try:  # 그래도 비면 정규장 마감가로 마지막 날을 채운다(장 마감 뒤에만)
            info = t.info or {}
            ts, px = info.get("regularMarketTime"), info.get("regularMarketPrice")
            if ts and px:
                ny = datetime.fromtimestamp(ts, ZoneInfo("America/New_York"))
                d = ny.strftime("%Y-%m-%d")
                now_ny = datetime.now(ZoneInfo("America/New_York"))
                closed = now_ny.date() > ny.date() or now_ny.hour * 60 + now_ny.minute >= 16 * 60 + 10
                if d > dates[-1] and closed and ny.weekday() < 5:
                    dates.append(d)
                    closes.append(float(px))
        except Exception:  # noqa: BLE001
            pass
    return dates, closes


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig")


def fetch_treasury_all():
    """재무부 일일 국채 금리(올해+작년). {열 이름: (dates, values)}"""
    rows = []
    year = datetime.now(KST).year
    for y in (year - 1, year):
        url = (
            "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            f"daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve"
            f"&field_tdr_date_value={y}&page&_format=csv"
        )
        rows += list(csv.DictReader(io.StringIO(get(url))))
    cutoff = (datetime.now(KST) - timedelta(days=370)).strftime("%Y-%m-%d")
    out = {}
    for col in ("2 Yr", "10 Yr", "30 Yr"):
        pts = {}
        for row in rows:
            m, d, y = row["Date"].split("/")
            iso = f"{y}-{m}-{d}"
            if iso >= cutoff and row.get(col) not in (None, "", "N/A"):
                pts[iso] = float(row[col])
        out[col] = ([k for k in sorted(pts)], [pts[k] for k in sorted(pts)])
    return out


def fetch_rate_yahoo(ticker):
    dates, vals = fetch_yahoo(ticker, "1y", "1d")
    # 옛 방식으로 10배 값이 오는 경우 보정
    return dates, [v / 10 if v > 20 else v for v in vals]


def fetch_fred(series_id):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = list(csv.reader(io.StringIO(r.read().decode())))[1:]
    cutoff = (datetime.now(KST) - timedelta(days=370)).strftime("%Y-%m-%d")
    pts = [(d, float(v)) for d, v in rows if d >= cutoff and v not in ("", ".")]
    if len(pts) < 2:
        raise ValueError("데이터 부족")
    return [p[0] for p in pts], [p[1] for p in pts]


def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"series": {}}
    series, failed = dict(old.get("series", {})), []

    for key, (ticker, name, period, interval, digits) in YAHOO.items():
        try:
            dates, closes = fetch_yahoo(ticker, period, interval)
            prev = old.get("series", {}).get(key, {})
            if interval == "1d" and prev.get("dates") and prev.get("close"):
                # 야후가 최근 하루를 통째로 빠뜨릴 때가 있어(12/22 사례), 이전에 받아 둔 날은 살려 둔다
                got = dict(zip(dates, closes))
                for d, v in zip(prev["dates"][-15:], prev["close"][-15:]):
                    if d not in got and dates[0] <= d <= dates[-1]:
                        got[d] = v
                dates = sorted(got)
                closes = [got[d] for d in dates]
            series[key] = summarize(name, dates, closes, digits)
        except Exception as e:  # noqa: BLE001 — 한 종목 실패가 전체를 막지 않게
            failed.append(f"{key}: {e}")

    try:
        treasury = fetch_treasury_all()
    except Exception as e:  # noqa: BLE001
        treasury, _ = {}, failed.append(f"treasury: {e}")
    for key, (col, yticker, fred_id, name) in RATES.items():
        sources = [
            ("재무부", lambda: treasury[col]),
            ("Yahoo", lambda: fetch_rate_yahoo(yticker)),
            ("FRED", lambda: fetch_fred(fred_id)),
        ]
        for label, fn in sources:
            try:
                dates, vals = fn()
                if len(dates) < 2:
                    raise ValueError("데이터 부족")
                series[key] = summarize(name, dates, vals, 3)
                series[key]["source"] = label
                break
            except Exception as e:  # noqa: BLE001
                failed.append(f"{key}({label}): {e}")

    # 주식 데이터가 기준(나스닥)보다 날짜가 늦으면 기록해 둔다
    ref = series.get("ixic", {}).get("asOf")
    for key in ("sox", "spx", "dji", "nvda", "avgo", "soxl"):
        if ref and series.get(key, {}).get("asOf", ref) < ref:
            failed.append(f"{key}: {series[key]['asOf']}에 멈춤 (나스닥은 {ref})")

    if "us10y" in series and "us2y" in series:
        series["spread"] = {"name": "장단기 금리차 10Y-2Y", "last": round(series["us10y"]["last"] - series["us2y"]["last"], 2)}

    heatmap = old.get("heat")
    try:
        heatmap = fetch_heat(set(series.get("ixic", {}).get("dates", [])[-10:]), old.get("heat"))
    except Exception as e:  # noqa: BLE001
        failed.append(f"heat: {e}")

    cnn = old.get("cnnfg")
    try:
        cnn = fetch_cnn_fg()
    except Exception as e:  # noqa: BLE001
        failed.append(f"cnnfg: {e}")

    if cnn and cnn.get("time"):
        hp = OUT.parent / "fg_history.json"
        hist = json.loads(hp.read_text(encoding="utf-8")) if hp.exists() else {}
        us_day = (datetime.fromisoformat(cnn["time"].replace("Z", "+00:00")) - timedelta(hours=5)).strftime("%Y-%m-%d")
        lab = {"extreme fear": "극단적 공포", "fear": "공포", "neutral": "중립", "greed": "탐욕", "extreme greed": "극단적 탐욕"}
        hist[us_day] = {"score": cnn["score"], "label": lab.get(cnn.get("rating"), cnn.get("rating"))}
        hp.write_text(json.dumps(dict(sorted(hist.items())[-400:]), ensure_ascii=False, indent=0), encoding="utf-8")

    out = {
        "cnnfg": cnn,
        "heat": heatmap,
        "updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "failed": failed,
        "series": series,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("갱신:", out["updated"], "| 실패:", failed or "없음")
    if not any(k in series for k in YAHOO):
        sys.exit(1)


if __name__ == "__main__":
    main()
