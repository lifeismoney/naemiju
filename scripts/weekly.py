"""매주 월요일 갱신하는 참고 자료. data/weekly.json

1) 지금과 닮은 과거: 나스닥 종합지수의 최근 60거래일 흐름(로그 가격)과
   상관계수가 가장 높은 과거 구간을 찾고, 그 뒤 1개월·3개월 수익률을 적는다.
2) 체력 점수: 미국 대형주 30개를 주주환원·성장·가격·재무 4개 항목으로
   서로 비교해 각 25점, 합계 100점으로 매긴다(같은 묶음 안의 상대 순위).
"""
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "weekly.json"
KST = timezone(timedelta(hours=9))

UNIVERSE = [
    ("AAPL", "애플"), ("MSFT", "마이크로소프트"), ("NVDA", "엔비디아"), ("GOOGL", "알파벳"), ("AMZN", "아마존"),
    ("META", "메타"), ("TSLA", "테슬라"), ("AVGO", "브로드컴"), ("TSM", "TSMC"), ("AMD", "AMD"),
    ("MU", "마이크론"), ("ASML", "ASML"), ("LRCX", "램리서치"), ("AMAT", "어플라이드"), ("KLAC", "KLA"),
    ("QCOM", "퀄컴"), ("ORCL", "오라클"), ("ADBE", "어도비"), ("CRM", "세일즈포스"), ("NFLX", "넷플릭스"),
    ("PLTR", "팔란티어"), ("COST", "코스트코"), ("WMT", "월마트"), ("HD", "홈디포"), ("LLY", "일라이릴리"),
    ("UNH", "유나이티드헬스"), ("V", "비자"), ("MA", "마스터카드"), ("JPM", "JP모건"), ("XOM", "엑슨모빌"),
]

W = 60          # 비교할 최근 거래일 수
AFTER = (21, 63)  # 그 뒤 1개월, 3개월


def similar():
    s = yf.Ticker("^IXIC").history(period="max", auto_adjust=False)["Close"].dropna()
    c = np.log(s.values.astype(float))
    dates = [d.strftime("%Y-%m-%d") for d in s.index]
    cur = c[-W:]
    cur = (cur - cur.mean()) / cur.std()
    last_ok = len(c) - W - 252          # 최근 1년은 제외(지금과 겹치지 않게)
    scores = []
    for end in range(W, last_ok):
        if end + AFTER[1] >= len(c):
            break
        win = c[end - W:end]
        sd = win.std()
        if sd == 0:
            continue
        r = float(np.dot((win - win.mean()) / sd, cur) / W)
        scores.append((r, end))
    scores.sort(reverse=True)
    picks = []
    for r, end in scores:
        if all(abs(end - e) > W for _, e in picks):
            picks.append((r, end))
        if len(picks) == 3:
            break
    out = []
    for r, end in picks:
        base = math.exp(c[end - 1])
        ret = {f"d{n}": round((math.exp(c[end - 1 + n]) / base - 1) * 100, 1) for n in AFTER}
        out.append({"start": dates[end - W], "end": dates[end - 1], "sim": round(r * 100), **ret})
    avg = {f"d{n}": round(sum(o[f"d{n}"] for o in out) / len(out), 1) for n in AFTER} if out else {}
    return {"window": W, "asOf": dates[-1], "from": dates[0], "matches": out, "avg": avg}


def num(x):
    try:
        x = float(x)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def buyback(t, mcap):
    try:
        cf = t.cashflow
        for key in ("Repurchase Of Capital Stock", "Common Stock Payments"):
            if key in cf.index:
                v = num(cf.loc[key].dropna().iloc[0])
                if v is not None and mcap:
                    return max(0.0, -v) / mcap * 100
    except Exception:  # noqa: BLE001
        pass
    return 0.0


def metrics(tk):
    t = yf.Ticker(tk)
    i = t.info or {}
    mcap = num(i.get("marketCap"))
    dy = num(i.get("dividendYield")) or 0.0
    if dy and dy < 0.3:      # 버전에 따라 0.005(비율) 또는 0.5(%)로 옴
        dy *= 100
    rev = num(i.get("revenueGrowth"))
    eps = num(i.get("earningsGrowth"))
    fpe = num(i.get("forwardPE"))
    peg = num(i.get("trailingPegRatio")) or num(i.get("pegRatio"))
    roe = num(i.get("returnOnEquity"))
    fcf, sales = num(i.get("freeCashflow")), num(i.get("totalRevenue"))
    de = num(i.get("debtToEquity"))
    return {
        "shr": dy + buyback(t, mcap),                       # 배당+자사주 매입 수익률(%)
        "grw": [rev, eps],                                   # 매출·이익 성장률
        "val": [(-fpe if fpe and fpe > 0 else None), (-peg if peg and peg > 0 else None)],  # 낮을수록 좋음
        "fin": [roe, (fcf / sales if fcf and sales else None), (-de if de is not None else None)],
        "fpe": fpe, "rev": rev, "roe": roe,
    }


def pct_rank(vals):
    """None은 중간(0.5) 취급. 클수록 높은 순위."""
    xs = sorted(v for v in vals if v is not None)
    out = []
    for v in vals:
        if v is None or len(xs) < 2:
            out.append(0.5)
        else:
            below = sum(1 for x in xs if x < v)
            same = sum(1 for x in xs if x == v)
            out.append((below + (same - 1) / 2) / (len(xs) - 1))
    return out


def health():
    rows = []
    for tk, name in UNIVERSE:
        try:
            rows.append((tk, name, metrics(tk)))
        except Exception:  # noqa: BLE001
            continue
    if len(rows) < 10:
        return None

    def cat(get, k):
        cols = list(zip(*[get(r[2]) for r in rows]))
        ranks = [pct_rank(list(col)) for col in cols]
        return [sum(rk[j] for rk in ranks) / len(ranks) * 25 for j in range(len(rows))]

    shr = cat(lambda m: [m["shr"]], 1)
    grw = cat(lambda m: m["grw"], 2)
    val = cat(lambda m: m["val"], 2)
    fin = cat(lambda m: m["fin"], 3)
    table = []
    for j, (tk, name, m) in enumerate(rows):
        table.append({"t": tk, "n": name, "total": round(shr[j] + grw[j] + val[j] + fin[j]),
                      "shr": round(shr[j]), "grw": round(grw[j]), "val": round(val[j]), "fin": round(fin[j]),
                      "fpe": round(m["fpe"], 1) if m["fpe"] else None,
                      "rev": round(m["rev"] * 100, 1) if m["rev"] is not None else None,
                      "roe": round(m["roe"] * 100, 1) if m["roe"] is not None else None})
    table.sort(key=lambda r: -r["total"])
    return {"n": len(rows), "top": table[:5], "all": table}


def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    out = {"updated": datetime.now(KST).strftime("%Y-%m-%d"), "failed": []}
    for key, fn in (("similar", similar), ("health", health)):
        try:
            out[key] = fn() or old.get(key)
        except Exception as e:  # noqa: BLE001
            out["failed"].append(f"{key}: {e}")
            out[key] = old.get(key)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "health"}, ensure_ascii=False)[:800])
    if out.get("health"):
        print([(r["t"], r["total"]) for r in out["health"]["top"]])


if __name__ == "__main__":
    main()
