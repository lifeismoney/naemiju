"""매일 장 마감 후 시세·금리를 받아 data/market.json을 갱신한다.

- 주가·지수·환율·원자재: yfinance (Yahoo Finance)
- 미국채 금리: FRED 공개 CSV (API 키 불필요)
한 종목이 실패해도 나머지는 갱신하고, 실패한 종목은 이전 값을 유지한다.
"""
import csv
import io
import json
import math
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
FRED = {"us10y": ("DGS10", "미국채 10년"), "us2y": ("DGS2", "미국채 2년"), "us30y": ("DGS30", "미국채 30년")}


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


def fetch_yahoo(ticker, period, interval):
    df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
    df = df.dropna(subset=["Close"])
    if len(df) < 2:
        raise ValueError("데이터 부족")
    dates = [d.strftime("%Y-%m-%d") for d in df.index]
    return dates, [float(x) for x in df["Close"]]


def fetch_fred(series_id):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    with urllib.request.urlopen(url, timeout=30) as r:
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
            series[key] = summarize(name, *fetch_yahoo(ticker, period, interval), digits)
        except Exception as e:  # noqa: BLE001 — 한 종목 실패가 전체를 막지 않게
            failed.append(f"{key}: {e}")

    for key, (sid, name) in FRED.items():
        try:
            series[key] = summarize(name, *fetch_fred(sid), 3)
        except Exception as e:  # noqa: BLE001
            failed.append(f"{key}: {e}")

    if "us10y" in series and "us2y" in series:
        series["spread"] = {"name": "장단기 금리차 10Y-2Y", "last": round(series["us10y"]["last"] - series["us2y"]["last"], 2)}

    out = {
        "updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "failed": failed,
        "series": series,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("갱신:", out["updated"], "| 실패:", failed or "없음")
    if len(failed) == len(YAHOO) + len(FRED):
        sys.exit(1)


if __name__ == "__main__":
    main()
