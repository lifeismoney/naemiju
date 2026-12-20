"""규칙 기반 예보. market.json + events.json → data/forecast.json

점수(-5~+5)
- 추세: 나스닥이 50일 평균 위 +1 / 아래 -1
- 최근 5거래일: +2% 넘게 오르면 +1, -2% 넘게 빠지면 -1
- VIX: 20 아래 +1, 20~30 -1, 30 이상 -2
- 1년 고점 대비: -5% 안쪽 +1, -15%보다 깊으면 -1
- 다음 거래일에 큰 변수(major)가 있으면 -1
점수 → 날씨: 3 이상 맑음, 1~2 구름 조금, 0~-1 흐림, -2~-3 비, -4 이하 폭우
"""
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WD = "월화수목금토일"
SKY = [  # (최소 점수, 날씨 단어, 아이콘, 판정, 한 줄)
    (3, "맑음", "sun", "강세", "하늘이 맑음. 추세와 심리가 같은 방향을 가리킴."),
    (1, "구름 조금", "part", "약한 강세", "대체로 맑지만 구름이 남아 있음. 서두르기보다 나눠서 볼 구간."),
    (-1, "흐림", "cloud", "중립", "비는 그쳤지만 하늘은 아직 무거움. 크게 움직이기보다 지켜볼 구간."),
    (-3, "비", "rain", "약세", "비가 오는 장. 우산(현금 비중)을 챙길 구간."),
    (-99, "폭우", "rain", "강한 약세", "폭우. 무리한 매수보다 소나기가 지나가길 기다릴 구간."),
]


def kd(d):
    return f"{d.month}월 {d.day}일 {WD[d.weekday()]}요일"


def next_session(d, holidays):
    d += timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in holidays:
        d += timedelta(days=1)
    return d


def build(market, ev):
    S = market["series"]
    nq = S["ixic"]
    c = nq["close"]
    as_of = date.fromisoformat(nq["asOf"])
    holidays = set(ev.get("holidays", []))
    early = set(ev.get("early", []))
    events = ev.get("events", [])
    target = next_session(as_of, holidays)

    parts, score = [], 0
    ma50 = sum(c[-50:]) / min(50, len(c))
    if c[-1] >= ma50:
        score += 1
        parts.append(("추세", +1, f"나스닥이 50일 평균({ma50:,.0f}) 위"))
    else:
        score -= 1
        parts.append(("추세", -1, f"나스닥이 50일 평균({ma50:,.0f}) 아래"))
    wk = round((c[-1] / c[-6] - 1) * 100, 1) if len(c) > 6 else 0
    if wk > 2:
        score += 1
        parts.append(("최근 5일", +1, f"최근 5거래일 {wk:+.1f}% 반등"))
    elif wk < -2:
        score -= 1
        parts.append(("최근 5일", -1, f"최근 5거래일 {wk:+.1f}% 하락"))
    else:
        parts.append(("최근 5일", 0, f"최근 5거래일 {wk:+.1f}%로 제자리"))
    if "vix" in S:
        v = S["vix"]["last"]
        if v < 20:
            score += 1
            parts.append(("VIX", +1, f"VIX {v:.1f}로 안정권"))
        elif v < 30:
            score -= 1
            parts.append(("VIX", -1, f"VIX {v:.1f}로 경계 구간"))
        else:
            score -= 2
            parts.append(("VIX", -2, f"VIX {v:.1f}로 패닉 구간"))
    dd = nq["dd"]
    if dd > -5:
        score += 1
        parts.append(("고점 대비", +1, f"1년 고점 대비 {dd}%로 고점 근처"))
    elif dd < -15:
        score -= 1
        parts.append(("고점 대비", -1, f"1년 고점 대비 {dd}%로 깊은 조정"))
    else:
        parts.append(("고점 대비", 0, f"1년 고점 대비 {dd}%"))
    big = [e for e in events if e["date"] == target.isoformat() and e["kind"] == "major"]
    if big:
        score -= 1
        parts.append(("변수", -1, f"{big[0]['name']} 발표"))

    sky = next(s for s in SKY if score >= s[0])
    # 다가오는 큰 변수 (예보일 포함 7일 안)
    soon = [e for e in events if target.isoformat() <= e["date"] <= (target + timedelta(days=7)).isoformat() and e["kind"] == "major"]
    why = ", ".join(p[2] for p in parts if p[1] != 0 and p[0] != "변수")
    if soon:
        s0 = date.fromisoformat(soon[0]["date"])
        why += f". {s0.day}일 {soon[0]['name']} 발표 주목"
    why += "."

    # 5일 예보
    five, d = [], target
    while len(five) < 5:
        if d.weekday() < 5:
            iso = d.isoformat()
            ev_day = [e for e in events if e["date"] == iso]
            if iso in holidays:
                five.append({"wd": WD[d.weekday()], "md": f"{d.month}.{d.day}", "icon": "off", "label": "휴장"})
            elif iso in early:
                five.append({"wd": WD[d.weekday()], "md": f"{d.month}.{d.day}", "icon": sky[2], "label": "조기 폐장"})
            elif any(e["kind"] == "major" for e in ev_day):
                name = next(e for e in ev_day if e["kind"] == "major")["name"]
                short = name.split("·")[0].replace("11월 ", "").replace("12월 ", "").strip()
                five.append({"wd": WD[d.weekday()], "md": f"{d.month}.{d.day}", "icon": "rain", "label": short[:8] + " 변수"})
            else:
                five.append({"wd": WD[d.weekday()], "md": f"{d.month}.{d.day}", "icon": sky[2], "label": sky[1]})
        d += timedelta(days=1)

    # 타임라인: 지난 7일 + 앞으로 14일
    lo, hi = (as_of - timedelta(days=7)).isoformat(), (as_of + timedelta(days=14)).isoformat()
    tl = []
    for e in sorted(events, key=lambda x: x["date"]):
        if not (lo <= e["date"] <= hi):
            continue
        item = dict(e)
        dd_ = date.fromisoformat(e["date"])
        item["md"] = f"{dd_.month}.{dd_.day}"
        item["wd"] = WD[dd_.weekday()] + (" " + e["time"] if e.get("time") else "")
        item["past"] = e["date"] <= nq["asOf"]
        if item["past"] and e["date"] in nq["dates"]:
            i = nq["dates"].index(e["date"])
            ch = round((c[i] / c[i - 1] - 1) * 100, 2)
            item["market"] = f"그날 나스닥 {ch:+.2f}%"
        tl.append(item)

    return {
        "asOf": nq["asOf"], "target": target.isoformat(), "targetLabel": kd(target) + " 미국장 예보",
        "score": score, "word": sky[1], "icon": sky[2], "verdict": sky[3], "say": sky[4], "why": why,
        "parts": [{"name": n, "pt": p, "text": t} for n, p, t in parts], "five": five, "timeline": tl,
    }


def main():
    m = json.loads((ROOT / "data/market.json").read_text(encoding="utf-8"))
    ev = json.loads((ROOT / "data/events.json").read_text(encoding="utf-8"))
    f = build(m, ev)
    (ROOT / "data/forecast.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
    return f


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=1)[:1500])
