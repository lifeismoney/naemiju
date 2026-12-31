"""올해 수익률 TOP 30: 국내 상장 ETF(네이버 증권 목록) · 미국 상장 ETF(나스닥 트레이더 종목 목록) 전체를 받아
작년 마지막 거래일 종가 대비 수익률로 줄 세우고, 상위 종목은 구성종목 상위 10개까지 붙여 data/etf_rank.json에 저장.
레버리지·인버스를 뺀 순위도 같이 만든다. 거래가 거의 없는 종목은 뺀다."""
import io
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "etf_rank.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"}
KST = timezone(timedelta(hours=9))
TOP = 30
LEV_KR = re.compile(r"레버리지|인버스|2X|곱버스|선물인버스", re.I)
LEV_US = re.compile(r"ultra|leverag|inverse|\bbear\b|\bbull\b|\b[23]x\b|-[123]x\b|\bdaily\b|\bshort\b(?![- ](term|duration|maturity|treasury|bond|tips))", re.I)


def base_close(df_close, year):
    """작년 마지막 거래일 종가와 마지막 종가"""
    end = pd.Timestamp(f"{year}-12-31")
    prev = df_close[df_close.index <= end].dropna()
    cur = df_close.dropna()
    if prev.empty or cur.empty or cur.index[-1] <= end:
        return None
    return float(prev.iloc[-1]), prev.index[-1].strftime("%Y-%m-%d"), float(cur.iloc[-1]), cur.index[-1].strftime("%Y-%m-%d")


def ytd(tickers, year, chunk=150):
    import yfinance as yf
    out = {}
    for i in range(0, len(tickers), chunk):
        part = tickers[i:i + chunk]
        try:
            df = yf.download(part, start=f"{year}-12-15", interval="1d", auto_adjust=False, group_by="ticker",
                             progress=False, threads=True)
        except Exception as e:  # noqa: BLE001
            print("받기 실패", part[0], e)
            continue
        for t in part:
            try:
                x = df[t] if len(part) > 1 else df
                x.index = pd.to_datetime([d.strftime("%Y-%m-%d") for d in x.index])
                b = base_close(x["Adj Close"], year)
                if not b:
                    continue
                jump = x["Close"].dropna().pct_change().abs().max()
                if jump > 0.5:  # 하루 50% 넘게 튄 기록은 데이터 오류일 때가 많아 뺀다
                    continue
                dv = float((x["Close"] * x["Volume"]).tail(20).mean())
                out[t] = {"r": round((b[2] / b[0] - 1) * 100, 2), "base": b[1], "last": round(b[2], 4), "asOf": b[3], "dv": dv}
            except Exception:  # noqa: BLE001
                continue
    return out


# ---------- 국내 ----------
def kr_list():
    r = requests.get("https://finance.naver.com/api/sise/etfItemList.nhn?etfType=0&targetColumn=market_sum&sortOrder=desc",
                     headers=UA, timeout=30)
    r.encoding = "euc-kr"
    items = r.json()["result"]["etfItemList"]
    return {x["itemcode"]: {"n": x["itemname"], "cap": x.get("marketSum"), "amt": x.get("amonut"), "now": x.get("nowVal"),
                            "chg": x.get("changeRate")} for x in items}


def kr_detail(code):
    """네이버 ETF 분석: 올해 수익률(YTD), 총보수, 기초지수, 구성종목 상위 10"""
    try:
        j = requests.get(f"https://m.stock.naver.com/api/stock/{code}/etfAnalysis", headers=UA, timeout=20).json()
        ytd_ = next((x["value"] for x in j.get("returnPerformanceList") or [] if x.get("periodTypeCode") == "YTD"), None)
        if ytd_ is None:
            return None
        h = []
        for x in j.get("etfTop10MajorConstituentAssets") or []:
            w = str(x.get("etfWeight") or "").replace("%", "").replace(",", "")
            try:
                w = round(float(w), 2)
            except ValueError:
                w = None
            h.append([x.get("itemName", "").strip(), w])
        return {"r": round(float(ytd_), 2), "asOf": (j.get("returnPerformanceReferenceDate") or "").replace(".", "-"),
                "fee": j.get("totalFee"), "idx": j.get("etfBaseIndex"), "by": j.get("issuerName"), "aum": j.get("marketValue"), "h": h[:10]}
    except Exception as e:  # noqa: BLE001
        print("국내 상세 실패", code, e)
        return None


# ---------- 미국 ----------
def us_list():
    out = {}
    for url, sym_col, name_col in [("https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt", "Symbol", "Security Name"),
                                   ("https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt", "ACT Symbol", "Security Name")]:
        r = requests.get(url, headers=UA, timeout=30)
        df = pd.read_csv(io.StringIO(r.text), sep="|")
        df = df[(df["ETF"] == "Y") & (df["Test Issue"] == "N")]
        for s, n in zip(df[sym_col], df[name_col]):
            if isinstance(s, str) and re.fullmatch(r"[A-Z]{1,5}", s):
                out[s] = {"n": re.sub(r"\s+", " ", str(n)).strip()}
    return out


def us_holdings(t):
    import yfinance as yf
    try:
        fd = yf.Ticker(t).funds_data
        h = fd.top_holdings
        rows = [[str(r.get("Name") or idx), round(float(r.get("Holding Percent", 0)) * 100, 2)] for idx, r in h.iterrows()]
        info = {}
        try:
            ov = fd.fund_overview or {}
            ops = fd.fund_operations
            info["cat"] = ov.get("categoryName")
            if ops is not None and "Annual Report Expense Ratio" in ops.index:
                v = ops.loc["Annual Report Expense Ratio"].iloc[0]
                info["fee"] = round(float(v) * 100, 3) if v == v else None
        except Exception:  # noqa: BLE001
            pass
        return rows[:10], info
    except Exception as e:  # noqa: BLE001
        print("미국 구성종목 실패", t, e)
        return [], {}


def rank(rows, lev_re, names):
    allr = sorted(rows, key=lambda x: -x["r"])
    plain = [x for x in allr if not lev_re.search(names[x["t"]])]
    return [x["t"] for x in allr[:TOP]], [x["t"] for x in plain[:TOP]]


def main():
    now = datetime.now(KST)
    year = now.year - 1  # 작년 마지막 거래일 종가가 기준
    res = {"updated": now.strftime("%Y-%m-%d %H:%M KST"), "year": year + 1, "kr": None, "us": None, "info": {}}

    try:  # 국내
        from concurrent.futures import ThreadPoolExecutor
        kl = kr_list()
        codes = [c for c, v in kl.items() if (v.get("amt") or 0) >= 100]  # 하루 거래대금 1억원 이상 (단위: 백만원)
        print("국내 ETF", len(kl), "거래 되는 것", len(codes))
        with ThreadPoolExecutor(6) as ex:
            det = dict(zip(codes, ex.map(kr_detail, codes)))
        rows = [{"t": c, **d} for c, d in det.items() if d]
        names = {c: kl[c]["n"] for c in kl}
        a, p = rank(rows, LEV_KR, names)
        pick = {x["t"]: x for x in rows if x["t"] in set(a) | set(p)}
        for c in pick:
            pick[c].update(n=names[c], now=kl[c]["now"], chg=kl[c]["chg"])
        res["kr"] = {"all": a, "plain": p, "items": pick, "n": len(rows)}
    except Exception as e:  # noqa: BLE001
        print("국내 실패", e)

    try:  # 미국
        ul = us_list()
        print("미국 ETF", len(ul))
        yu = ytd(sorted(ul), year, chunk=200)
        # 하루 거래대금 500만 달러 이상, 1년 새 10배(+1000%) 넘는 값은 데이터 오류일 가능성이 커 뺀다
        rows = [{"t": t, **v} for t, v in yu.items() if v["dv"] >= 5e6 and v["r"] < 1000]
        names = {t: ul[t]["n"] for t in ul}
        a, p = rank(rows, LEV_US, names)
        pick = {x["t"]: x for x in rows if x["t"] in set(a) | set(p)}
        for t in pick:
            h, info = us_holdings(t)
            pick[t].update(n=names[t], h=h, **{k: v for k, v in info.items() if v is not None})
            pick[t]["dv"] = round(pick[t]["dv"] / 1e6, 1)
        res["us"] = {"all": a, "plain": p, "items": pick, "n": len(rows)}
    except Exception as e:  # noqa: BLE001
        print("미국 실패", e)

    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    for k in ("kr", "us"):  # 한쪽이 실패하면 지난번 것을 유지
        if not res[k] and old.get(k):
            res[k] = old[k]
    if not res["kr"] and not res["us"]:
        print("둘 다 실패, 저장 안 함")
        return
    OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for k in ("kr", "us"):
        if res[k]:
            top = [(t, res[k]["items"][t]["n"][:24], res[k]["items"][t]["r"], len(res[k]["items"][t].get("h", []))) for t in res[k]["all"][:5]]
            print(k, res[k]["n"], "종목 중 상위:", top)


if __name__ == "__main__":
    main()
