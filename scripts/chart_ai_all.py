"""검색용 차트 진단: S&P500·나스닥100 전 종목과 자주 찾는 ETF를 한꺼번에 진단해 data/cai_all.json에 저장.
판정 규칙은 chart_ai.py와 같다. 사이트 검색창에서 이 파일을 읽어 바로 보여준다."""
import io
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
import requests

from chart_ai import analyze, text, H, TICKERS

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "cai_all.json"
UNI = ROOT / "data" / "universe.json"
UA = {"User-Agent": "Mozilla/5.0 (naemiju.com data bot)"}

ETFS = {
    "SPY": "SPDR S&P500", "VOO": "뱅가드 S&P500", "IVV": "아이셰어즈 S&P500", "SPYM": "SPDR S&P500 포트폴리오",
    "QQQ": "인베스코 나스닥100", "QQQM": "인베스코 나스닥100 미니", "QNDX": "나스닥100 저보수", "IQQ": "나스닥100 ETF IQQ",
    "SOXX": "아이셰어즈 반도체", "SOXQ": "인베스코 반도체", "SMH": "반에크 반도체", "SOXL": "반도체 3배 레버리지",
    "TQQQ": "나스닥100 3배 레버리지", "SQQQ": "나스닥100 3배 인버스", "UPRO": "S&P500 3배 레버리지",
    "SCHD": "슈왑 미국 배당", "JEPI": "JP모건 커버드콜", "JEPQ": "JP모건 나스닥 커버드콜", "DIA": "다우30",
    "IWM": "러셀2000", "VTI": "미국 전체 시장", "VT": "전 세계 주식", "TLT": "미국 장기채 20년+", "IEF": "미국 중기채 7~10년",
    "SHY": "미국 단기채", "GLD": "금", "SLV": "은", "USO": "원유", "XLK": "기술 섹터", "XLF": "금융 섹터", "XLE": "에너지 섹터",
    "XLV": "헬스케어 섹터", "ARKK": "ARK 혁신", "IBIT": "비트코인 현물", "BITO": "비트코인 선물", "COWZ": "현금흐름 우량주",
    "VUG": "뱅가드 성장주", "VYM": "뱅가드 고배당", "DGRO": "배당성장", "TSLL": "테슬라 2배", "NVDL": "엔비디아 2배",
}
KR = {t.replace("^", ""): n for t, n, _ in TICKERS}
# 검색창에 한글로 쳐도 찾도록 자주 찾는 종목의 한글 이름
KO = {"PLTR": "팔란티어", "COST": "코스트코", "NFLX": "넷플릭스", "AMD": "AMD 에이엠디", "INTC": "인텔", "QCOM": "퀄컴",
      "MU": "마이크론", "ASML": "ASML", "ARM": "ARM 암홀딩스", "ORCL": "오라클", "CRM": "세일즈포스", "ADBE": "어도비",
      "IBM": "IBM", "CSCO": "시스코", "UBER": "우버", "ABNB": "에어비앤비", "SHOP": "쇼피파이", "PYPL": "페이팔",
      "V": "비자", "MA": "마스터카드", "JPM": "JP모건", "BAC": "뱅크오브아메리카", "GS": "골드만삭스", "BRK-B": "버크셔 해서웨이",
      "KO": "코카콜라", "PEP": "펩시", "MCD": "맥도날드", "SBUX": "스타벅스", "NKE": "나이키", "DIS": "디즈니", "WMT": "월마트",
      "PG": "P&G 프록터앤드갬블", "JNJ": "존슨앤드존슨", "LLY": "일라이릴리", "NVO": "노보노디스크", "UNH": "유나이티드헬스",
      "PFE": "화이자", "MRK": "머크", "ABBV": "애브비", "XOM": "엑슨모빌", "CVX": "셰브론", "O": "리얼티인컴",
      "BA": "보잉", "CAT": "캐터필러", "GE": "GE 제너럴일렉트릭", "LMT": "록히드마틴", "T": "AT&T", "VZ": "버라이즌",
      "TXN": "텍사스인스트루먼트", "AMAT": "어플라이드머티어리얼즈", "LRCX": "램리서치", "KLAC": "KLA", "MRVL": "마벨",
      "SMCI": "슈퍼마이크로", "DELL": "델", "PANW": "팔로알토", "CRWD": "크라우드스트라이크", "SNOW": "스노우플레이크",
      "COIN": "코인베이스", "MSTR": "마이크로스트래티지", "HOOD": "로빈후드", "APP": "앱러빈", "AXON": "액손", "VST": "비스트라",
      "CEG": "컨스텔레이션에너지", "GEV": "GE 버노바", "NEE": "넥스트에라에너지", "RTX": "RTX 레이시온", "ISRG": "인튜이티브서지컬"}


def wiki(url, col_t, col_n):
    html = requests.get(url, headers=UA, timeout=30).text
    for df in pd.read_html(io.StringIO(html)):
        if col_t in df.columns and col_n in df.columns:
            return {str(t).replace(".", "-"): str(n) for t, n in zip(df[col_t], df[col_n])}
    return {}


def universe():
    names = {}
    try:
        names.update(wiki("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "Symbol", "Security"))
        names.update(wiki("https://en.wikipedia.org/wiki/Nasdaq-100", "Ticker", "Company"))
    except Exception as e:  # noqa: BLE001
        print("종목 목록 받기 실패, 저장해 둔 목록 사용:", e)
    if len(names) < 300 and UNI.exists():
        names = json.loads(UNI.read_text(encoding="utf-8"))
    elif len(names) >= 300:
        UNI.write_text(json.dumps(names, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    names.update(ETFS)
    for t, n, _ in TICKERS:
        names[t] = n
    return names


def main():
    import yfinance as yf
    names = universe()
    syms = sorted(names)
    items = {}
    for i in range(0, len(syms), 60):
        chunk = syms[i:i + 60]
        try:
            df = yf.download(chunk, period="max", interval="1d", auto_adjust=True, group_by="ticker",
                             progress=False, threads=True)
        except Exception as e:  # noqa: BLE001
            print("묶음 실패", chunk[0], e)
            continue
        for t in chunk:
            try:
                x = df[t] if len(chunk) > 1 else df
                idx = pd.to_datetime([d.strftime("%Y-%m-%d") for d in x.index])
                c = pd.Series(x["Close"].values, index=idx).dropna()
                o = pd.DataFrame({k: x[k].values for k in ("High", "Low", "Volume")}, index=idx)
                a = analyze(c, o)
            except Exception:  # noqa: BLE001
                continue
            if not a:
                continue
            nm = KR.get(t.replace("^", ""), names[t])
            a.pop("spark", None)
            a["text"] = text(nm, a)
            items[t] = {"n": nm, **({"k": KO[t]} if t in KO else {}), **a}
    if len(items) < 50:
        print("결과가 너무 적어 기존 파일 유지:", len(items))
        return
    kst = datetime.now(timezone(timedelta(hours=9)))
    OUT.write_text(json.dumps({"updated": kst.strftime("%Y-%m-%d %H:%M KST"), "h": H, "items": items},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("검색용 차트 진단", len(items), "종목", round(OUT.stat().st_size / 1024), "KB")


if __name__ == "__main__":
    main()
