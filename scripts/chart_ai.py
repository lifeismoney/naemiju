"""차트 진단: 연구로 효과가 가장 꾸준히 확인된 세 가지 규칙으로 종목별 차트 상태를 읽고,
같은 상태였던 과거 날들의 20거래일 뒤 성적을 그 종목의 전체 역사에서 직접 센다.

- 추세: 종가가 200일 이동평균 위인가 (Faber 2007 등 추세추종)
- 모멘텀: 최근 한 달을 뺀 12개월 수익률이 플러스인가 (Moskowitz·Ooi·Pedersen 2012 시계열 모멘텀)
- 단기 과매도·과열: 2일 RSI가 10 아래 / 90 위인가 (Connors, 상승 추세 속 눌림목)

예측이 아니라 '이런 차트였을 때 과거엔 이랬다'는 통계다. 결과는 data/chart_ai.json.
"""
import json
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "chart_ai.json"
H = 20  # 몇 거래일 뒤 성적을 볼지

TICKERS = [
    ("^GSPC", "S&P500", "AMEX:SPY"), ("^IXIC", "나스닥", "NASDAQ:QQQ"), ("^SOX", "반도체지수", "NASDAQ:SOXX"),
    ("NVDA", "엔비디아", "NASDAQ:NVDA"), ("AVGO", "브로드컴", "NASDAQ:AVGO"), ("TSM", "TSMC", "NYSE:TSM"),
    ("MSFT", "마이크로소프트", "NASDAQ:MSFT"), ("AAPL", "애플", "NASDAQ:AAPL"), ("GOOGL", "알파벳", "NASDAQ:GOOGL"),
    ("AMZN", "아마존", "NASDAQ:AMZN"), ("META", "메타", "NASDAQ:META"), ("TSLA", "테슬라", "NASDAQ:TSLA"),
]


def rsi(c, n):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, 1e-12))


def stats(fwd, mask):
    f = fwd[mask].dropna()
    if len(f) < 30:
        return None
    return {"n": int(len(f)), "win": round(float((f > 0).mean()) * 100, 1), "med": round(float(f.median()) * 100, 2)}


def analyze(c):
    c = c.dropna()
    c = c[~c.index.duplicated(keep="last")]
    if len(c) < 400:
        return None
    ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
    mom = c.shift(21) / c.shift(252) - 1
    r2, r14 = rsi(c, 2), rsi(c, 14)
    fwd = c.shift(-H) / c - 1
    valid = ma200.notna() & mom.notna()
    trend = c > ma200
    momu = mom > 0
    short = pd.Series("보통", index=c.index)
    short[r2 < 10] = "과매도"
    short[r2 > 90] = "과열"

    t = -1
    now = {"trend": bool(trend.iloc[t]), "mom": bool(momu.iloc[t]), "short": short.iloc[t]}
    same = valid & (trend == now["trend"]) & (momu == now["mom"]) & (short == now["short"])
    base = stats(fwd, valid)
    st = stats(fwd, same)
    if st is None:  # 표본이 적으면 단기 조건을 빼고 본다
        same = valid & (trend == now["trend"]) & (momu == now["mom"])
        st = stats(fwd, same)
        st and st.update({"loose": True})
    rules = {
        "trend": {"on": stats(fwd, valid & trend), "off": stats(fwd, valid & ~trend)},
        "mom": {"on": stats(fwd, valid & momu), "off": stats(fwd, valid & ~momu)},
        "dip": {"on": stats(fwd, valid & trend & (short == "과매도")), "off": base},
    }
    verdict = "중립"
    if st and base:
        gap = st["win"] - base["win"]
        verdict = "유리" if gap >= 4 else "불리" if gap <= -4 else "중립"
        if st["n"] < 150:  # 같은 상태가 드물었으면 우연일 수 있어 판단을 미룬다
            verdict, st["few"] = "중립", True
        st["gap"] = round(gap, 1)

    last, m50, m200 = float(c.iloc[t]), float(ma50.iloc[t]), float(ma200.iloc[t])
    yr = c.iloc[-252:]
    tail = 260
    return {
        "asOf": c.index[t].strftime("%Y-%m-%d"), "since": c.index[0].strftime("%Y"),
        "last": round(last, 2), "ma50": round(m50, 2), "ma200": round(m200, 2),
        "d200": round((last / m200 - 1) * 100, 1), "cross": "골든" if m50 > m200 else "데드",
        "mom12": round(float(mom.iloc[t]) * 100, 1), "rsi2": round(float(r2.iloc[t]), 0), "rsi14": round(float(r14.iloc[t]), 0),
        "hi52": round(float(yr.max()), 2), "lo52": round(float(yr.min()), 2),
        "state": now, "verdict": verdict, "same": st, "base": base, "rules": rules,
        "spark": {"c": [round(float(x), 2) for x in c.iloc[-tail:]],
                  "m200": [None if math.isnan(x) else round(float(x), 2) for x in ma200.iloc[-tail:]],
                  "m50": [None if math.isnan(x) else round(float(x), 2) for x in ma50.iloc[-tail:]]},
    }


def text(name, a):
    s = a["state"]
    p = [f"종가가 200일선({a['ma200']:,.2f})보다 {abs(a['d200'])}% {'위' if s['trend'] else '아래'}",
         f"50일선이 200일선 {'위(골든크로스 상태)' if a['cross'] == '골든' else '아래(데드크로스 상태)'}",
         f"12개월 모멘텀 {a['mom12']:+.1f}%"]
    if s["short"] != "보통":
        p.append(f"2일 RSI {a['rsi2']:.0f}로 단기 {s['short']}")
    out = ", ".join(p) + "."
    st, b = a["same"], a["base"]
    if st and b:
        cond = "추세·모멘텀이 같았던" if st.get("loose") else "이렇게 세 조건이 같았던"
        out += (f" {a['since']}년 이후 {cond} {st['n']:,}일 중 {H}거래일 뒤 오른 날은 {st['win']}%"
                f"(평소 {b['win']}%), 중간값 {st['med']:+.2f}%."
                + (" 같은 상태였던 날이 적어 우연일 수 있어 중립으로 봄." if st.get("few") else ""))
    return out


def main():
    import yfinance as yf
    res = []
    for t, name, tv in TICKERS:
        try:
            df = yf.Ticker(t).history(period="max", interval="1d", auto_adjust=True)
            a = analyze(pd.Series(df["Close"].values, index=pd.to_datetime([d.strftime("%Y-%m-%d") for d in df.index])))
        except Exception as e:  # noqa: BLE001
            print("실패", t, e)
            continue
        if a:
            a.update({"t": t, "name": name, "tv": tv, "text": text(name, a)})
            res.append(a)
    if not res:
        print("결과 없음, 기존 파일 유지")
        return
    kst = datetime.now(timezone(timedelta(hours=9)))
    OUT.write_text(json.dumps({"updated": kst.strftime("%Y-%m-%d %H:%M KST"), "h": H, "items": res},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("차트 진단", len(res), "종목")


if __name__ == "__main__":
    main()
