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


# ---- 고수 기법 체크 (부자회사원 '2026년 기법별 총정리'에서 일봉 데이터로 판정 가능한 것만) ----
# 각 신호: 오늘 켜졌는지 + 과거에 켜졌던 날의 20거래일 뒤 성적(오른 비율·중간값)과 그 사이 -10% 손절선에 닿은 비율
PRO = [
    ("arr", "추세추종", "정배열", "종가가 60일선 위, 60일선이 120일선 위 (전황)"),
    ("hi52", "추세추종", "52주 신고가 + 거래량", "52주 최고가를 넘고 거래량이 50일 평균의 2배 이상 (돌파는 거래량 필수)"),
    ("box", "추세추종", "박스권 돌파", "반년 동안 고저 차이 35% 안의 횡보 뒤 그 위로 마감 (듀크·전황)"),
    ("d55", "추세추종", "55일 신고가", "55일 최고 종가 돌파, 20일 신저가에 판다 (오션)"),
    ("pull", "추세추종", "10~20일선 눌림", "20일선이 60일선 위인 상승 추세에서 장중 20일선까지 내려왔다 그 위로 마감 (남석관)"),
    ("base", "추세추종", "베이스·변동성 축소", "고점 대비 12~40% 조정, 최근 10일 변동폭이 줄고 거래량도 줄며 50일선 근처 (손잡이컵·VCP)"),
    ("grow", "추세추종", "성장주 30% 조정 지지", "1년 고점 대비 5~30% 조정인데 100일선(월봉 20선) 위, 100일선은 오르는 중 (부자회사원 성장주 공식)"),
    ("rsi30", "역추세", "RSI 30 아래", "14일 RSI 30 아래 과매도"),
    ("bb", "역추세", "볼린저 하단 이탈", "20일 볼린저 밴드 하단 아래로 마감"),
    ("env", "역추세", "엔벨로프 하단", "20일선보다 20% 이상 아래"),
    ("exit", "매도 신호", "20일 신저가", "최근 20일 최저 종가 아래로 마감, 추세추종의 대표 매도 신호 (오션)"),
]


def pro_signals(c, h, l, v):
    ma20, ma50, ma60, ma100, ma120 = (c.rolling(n).mean() for n in (20, 50, 60, 100, 120))
    sd20 = c.rolling(20).std()
    hi252 = h.rolling(252).max().shift(1)
    v50 = v.rolling(50).mean().shift(1)
    hasv = v.fillna(0).rolling(50).sum() > 0
    peak = c.rolling(252).max()
    dd = c / peak - 1
    rng = lambda n: (h.rolling(n).max() - l.rolling(n).min()) / c  # noqa: E731
    sig = {
        "arr": (c > ma60) & (ma60 > ma120),
        "hi52": (c > hi252) & hasv & (v >= 2 * v50),
        "box": (c.shift(1).rolling(120).max() / c.shift(1).rolling(120).min() <= 1.35) & (c > c.shift(1).rolling(120).max()),
        "d55": c > c.shift(1).rolling(55).max(),
        "pull": (ma20 > ma60) & (l <= ma20 * 1.005) & (c >= ma20) & (dd > -0.15),
        "base": (dd <= -0.12) & (dd >= -0.40) & (rng(10) < rng(30) * 0.5) & hasv & (v.rolling(10).mean() < v50 * 0.8) & ((c / ma50 - 1).abs() < 0.05),
        "grow": (dd >= -0.30) & (dd < -0.05) & (c > ma100) & (ma100 > ma100.shift(20)),
        "rsi30": rsi(c, 14) < 30,
        "bb": c < ma20 - 2 * sd20,
        "env": c < ma20 * 0.8,
        "exit": c < c.shift(1).rolling(20).min(),
    }
    fwd = c.shift(-H) / c - 1
    lowf = l[::-1].rolling(H, min_periods=H).min()[::-1].shift(-1)
    stop = (lowf / c - 1) <= -0.10
    ok = ma120.notna() & fwd.notna()
    out = {}
    for k, *_ in PRO:
        s = sig[k].fillna(False)
        m = ok & s
        n = int(m.sum())
        r = {"on": bool(s.iloc[-1])}
        if n >= 20:
            f = fwd[m]
            r.update(n=n, win=round(float((f > 0).mean()) * 100, 1), med=round(float(f.median()) * 100, 2),
                     sl=round(float(stop[m].mean()) * 100, 1))
        else:
            r["n"] = n
        out[k] = r
    base = fwd[ok]
    out["_base"] = {"win": round(float((base > 0).mean()) * 100, 1), "sl": round(float(stop[ok].mean()) * 100, 1)}
    return out


def stats(fwd, mask):
    f = fwd[mask].dropna()
    if len(f) < 30:
        return None
    return {"n": int(len(f)), "win": round(float((f > 0).mean()) * 100, 1), "med": round(float(f.median()) * 100, 2)}


def analyze(c, ohlc=None):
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

    pro = None
    if ohlc is not None:
        try:
            o = ohlc[~ohlc.index.duplicated(keep="last")].reindex(c.index)
            pro = pro_signals(c, o["High"].fillna(c), o["Low"].fillna(c), o["Volume"])
        except Exception as e:  # noqa: BLE001
            print("기법 체크 실패", e)
    last, m50, m200 = float(c.iloc[t]), float(ma50.iloc[t]), float(ma200.iloc[t])
    yr = c.iloc[-252:]
    tail = 260
    return {
        "asOf": c.index[t].strftime("%Y-%m-%d"), "since": c.index[0].strftime("%Y"),
        "last": round(last, 2), "ma50": round(m50, 2), "ma200": round(m200, 2),
        "d200": round((last / m200 - 1) * 100, 1), "cross": "골든" if m50 > m200 else "데드",
        "mom12": round(float(mom.iloc[t]) * 100, 1), "rsi2": round(float(r2.iloc[t]), 0), "rsi14": round(float(r14.iloc[t]), 0),
        "hi52": round(float(yr.max()), 2), "lo52": round(float(yr.min()), 2),
        "state": now, "verdict": verdict, "same": st, "base": base, "rules": rules, "pro": pro,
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
            idx = pd.to_datetime([d.strftime("%Y-%m-%d") for d in df.index])
            o = pd.DataFrame({k: df[k].values for k in ("High", "Low", "Volume")}, index=idx)
            a = analyze(pd.Series(df["Close"].values, index=idx), o)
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
