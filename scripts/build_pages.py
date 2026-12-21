"""data/market.json으로 검색용 정적 페이지를 만든다.

- forecast/YYYY-MM-DD.html : 거래일마다 하나씩 쌓이는 마감 정리 페이지
- forecast/index.html      : 날짜별 목록
- glossary/*.html          : 용어 설명
- index.html               : <!--AUTO:summary--> 구간에 오늘 핵심 문장을 글자로 넣음
- sitemap.xml, robots.txt
도메인을 바꾸면 SITE만 고치면 된다.
"""
import html
import json
import re
from datetime import date, datetime, timedelta
import hashlib
from pathlib import Path

from glossary import GLOSSARY
import forecast

SITE = "https://naemiju.com"
ROOT = Path(__file__).resolve().parent.parent
BACKFILL = 10  # 처음 만들 때 채울 지난 거래일 수
KEYS = [("ixic", "나스닥"), ("spx", "S&P500"), ("dji", "다우"), ("sox", "반도체 SOX"),
        ("nvda", "엔비디아"), ("avgo", "브로드컴"), ("soxl", "SOXL")]
WD = "월화수목금토일"

STATIC = {
    "about": ("내미주 소개 · 내일 미국주식 예보는 어떻게 만들어지나요", "내미주는 미국주식 장세를 매일 아침 일기예보처럼 정리하는 무료 사이트입니다. 데이터 출처와 갱신 시간, 계산 방법을 설명합니다.", [
        ("내미주는 무엇인가요", ["내미주(내일 미국주식은)는 미국주식에 투자하는 사람이 출근길에 한 번 보고 오늘 시장 분위기를 파악할 수 있도록 만든 무료 브리핑 사이트입니다.", "나스닥·S&P500·반도체 지수와 주요 종목이 최근 1년 고점에서 얼마나 내려와 있는지, 공포지수(VIX), 미국채 금리, 원달러 환율, 그리고 CPI·PCE·FOMC 같은 경제 일정을 한 페이지에 모았습니다."]),
        ("데이터는 어디서 오나요", ["주가·지수·환율·원자재 시세는 Yahoo Finance, 미국채 금리는 미국 재무부가 매일 공개하는 국채 금리 자료를 씁니다.", "미국장 마감 뒤 한국시간 오전 7시 무렵 자동으로 데이터를 받아 숫자와 차트, 날짜별 마감 정리 페이지를 갱신합니다. 자동 수집이라 늦거나 틀릴 수 있으니 중요한 숫자는 원본에서 확인해 주세요."]),
        ("숫자는 어떻게 계산하나요", ["고점 대비 하락률은 그날까지 최근 1년 종가 중 가장 높은 값과 비교한 값입니다.", "예보(맑음·흐림·비)는 지수의 추세, VIX 수준, 다가오는 경제 일정을 정해진 규칙으로 점수화한 참고 지표입니다. 미래를 맞히는 도구가 아니라 지금 위치를 한눈에 보여주는 지도로 봐 주세요."]),
        ("투자 권유가 아닙니다", ["내미주는 정보를 정리해 보여줄 뿐 특정 종목이나 상품을 사고팔라고 권하지 않습니다. 투자 판단과 그 결과의 책임은 투자자 본인에게 있습니다."]),
        ("문의", ["사이트에 대한 의견이나 오류 제보는 네이버 카페 '내미주 - 내일 미국주식은'(cafe.naver.com/naemiju)에 남겨 주세요."]),
    ]),
    "privacy": ("개인정보처리방침 | 내미주", "내미주가 수집하는 정보, 쿠키와 광고, 브라우저 저장소 사용에 대한 안내입니다.", [
        ("수집하는 정보", ["내미주는 회원가입이나 로그인 기능이 없으며, 이름·이메일·전화번호 같은 개인정보를 직접 받지 않습니다."]),
        ("브라우저에 저장하는 정보", ["화면 밝기 설정(밝게·어둡게)과 첫 방문 안내 확인 여부를 방문자의 브라우저(localStorage)에만 저장합니다. 이 정보는 서버로 보내지지 않으며, 브라우저의 사이트 데이터를 지우면 함께 지워집니다."]),
        ("광고와 쿠키", ["내미주는 Google 애드센스 광고를 게재할 수 있습니다. Google을 포함한 제3자 광고 업체는 쿠키를 사용해 이 사이트와 다른 사이트 방문 기록을 바탕으로 광고를 보여줄 수 있습니다.", "Google의 광고 쿠키 사용으로 Google과 파트너가 사용자의 방문 기록에 맞춘 광고를 제공할 수 있습니다. 맞춤 광고는 Google 광고 설정(adssettings.google.com)에서 끌 수 있고, www.aboutads.info에서 제3자 업체의 맞춤 광고 쿠키 사용을 거부할 수 있습니다.", "Google이 데이터를 어떻게 사용하는지는 policies.google.com/technologies/partner-sites 에서 확인할 수 있습니다."]),
        ("방문 통계", ["사이트 개선을 위해 검색엔진(Google Search Console, 네이버 서치어드바이저)이 제공하는 검색 유입 통계를 참고할 수 있습니다. 이 통계는 개별 방문자를 식별하지 않습니다."]),
        ("호스팅", ["이 사이트는 GitHub Pages에서 호스팅됩니다. 사이트 접속 시 GitHub이 보안과 운영을 위해 접속 IP 등 기술 정보를 기록할 수 있으며, 이는 GitHub 개인정보처리방침을 따릅니다."]),
        ("방문 통계", ["방문 수와 많이 본 페이지를 알기 위해 Google 애널리틱스를 사용합니다. 쿠키로 브라우저를 구분하지만 이름이나 연락처 같은 개인정보는 수집하지 않습니다. 브라우저 설정이나 Google 애널리틱스 차단 부가기능으로 거부할 수 있습니다."]),
        ("문의와 변경", ["개인정보 관련 문의는 네이버 카페 '내미주 - 내일 미국주식은'(cafe.naver.com/naemiju)으로 해 주세요. 이 방침이 바뀌면 이 페이지에 시행일과 함께 알립니다.", "시행일: 2026년 12월 20일"]),
    ]),
}

e = html.escape


def kday(iso):
    d = date.fromisoformat(iso)
    return f"{d.month}월 {d.day}일({WD[d.weekday()]})"


def snapshot(s, iso, window=252):
    """iso 날짜 기준 종가, 하루 등락, 최근 1년 고점 대비."""
    if iso not in s.get("dates", []):
        return None
    i = s["dates"].index(iso)
    if i < 1:
        return None
    c = s["close"]
    hi = max(c[max(0, i - window + 1): i + 1])
    return {"last": c[i], "chg": round((c[i] / c[i - 1] - 1) * 100, 2), "dd": round((c[i] / hi - 1) * 100, 1), "high": hi}


def sgn(v):
    return f"+{v}" if v > 0 else f"{v}"


AD_UNIT = ('<aside class="adwrap"><p class="adlab">광고</p><ins class="adsbygoogle" style="display:block" '
           'data-ad-client="ca-pub-9320999173846147" data-ad-slot="8914497099" data-ad-format="auto" data-full-width-responsive="true"></ins>'
           '<script>(adsbygoogle=window.adsbygoogle||[]).push({});</script></aside>')

def page(title, desc, path, body, extra_head="", ads=True):
    url = f"{SITE}/{path}"
    ad = AD_UNIT if ads else ""
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="google-adsense-account" content="ca-pub-9320999173846147">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-9320999173846147" crossorigin="anonymous"></script>
<link rel="canonical" href="{url}">
<meta property="og:type" content="article"><meta property="og:site_name" content="내미주 · 내일 미국주식은">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}/og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{SITE}/favicon.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Do+Hyeon&display=swap">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
{extra_head}
<style>
:root{{color-scheme:light;--sky:#1D5BD8;--paper:light-dark(#F4F7FD,#0B1430);--sheet:light-dark(#fff,#111D40);--ink:light-dark(#10203F,#E9EEFB);--mute:light-dark(#5A6889,#9EABCB);--rule:light-dark(#D9E2F2,#22305A);--up:light-dark(#E5432F,#FF7A66);--dn:light-dark(#2F6BEB,#7EA6FF)}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:17px/1.75 "Pretendard Variable",Pretendard,system-ui,sans-serif}}
header{{background:var(--sky);color:#fff}}header div,main,footer div{{max-width:760px;margin:0 auto;padding:0 20px}}
header div{{display:flex;align-items:center;gap:12px;padding-block:14px}}header a{{color:#fff;text-decoration:none;font-family:"Do Hyeon",sans-serif;font-size:24px}}
header nav{{margin-left:auto;display:flex;gap:16px;font-size:15px}}header nav a{{font-family:inherit;font-size:15px;opacity:.9}}
main{{padding-block:36px 56px}}h1,h2{{font-family:"Do Hyeon",sans-serif;font-weight:400;line-height:1.2}}h1{{font-size:clamp(30px,6vw,42px);margin:0 0 10px}}h2{{font-size:26px;margin:36px 0 10px}}
p{{margin:0 0 14px}}.lede{{font-size:19px;font-weight:600}}.mute{{color:var(--mute);font-size:15px}}
table{{width:100%;border-collapse:collapse;background:var(--sheet);border-radius:12px;overflow:hidden;font-size:16px}}th,td{{padding:10px 12px;border-bottom:1px solid var(--rule);text-align:right}}th:first-child,td:first-child{{text-align:left}}th{{font-size:14px;color:var(--mute);font-weight:600}}
.up{{color:var(--up)}}.dn{{color:var(--dn)}}a{{color:var(--sky)}}ul.list{{padding-left:20px}}ul.list li{{margin:6px 0}}
.cta{{display:inline-block;margin-top:18px;background:var(--sky);color:#fff;text-decoration:none;font-weight:700;padding:12px 22px;border-radius:24px}}
.adwrap{{margin-top:40px}}.adlab{{font-size:12px;color:var(--mute);margin:0 0 6px}}.adwrap:has(ins[data-ad-status="unfilled"]){{display:none}}
footer{{border-top:1px solid var(--rule);color:var(--mute);font-size:14px;padding:24px 0 40px}}
</style><script async src="https://www.googletagmanager.com/gtag/js?id=G-TH5CLZ1PWR"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag("js",new Date());gtag("config","G-TH5CLZ1PWR");</script></head><body>
<header><div><a href="{SITE}/">내미주</a><nav><a href="{SITE}/forecast/">날짜별 기록</a><a href="{SITE}/glossary/">용어 설명</a></nav></div></header>
<main>{body}{ad}</main>
<footer><div><a href="{SITE}/about.html">내미주 소개</a> · <a href="{SITE}/privacy.html">개인정보처리방침</a><br>내미주는 투자 권유가 아닙니다. 숫자는 공개 데이터(Yahoo Finance, 미국 재무부)로 자동 계산했으며 늦거나 틀릴 수 있습니다.</div></footer>
</body></html>
"""


def fmt(v, d=2):
    return f"{v:,.{d}f}"


CAFE_BY_DAY = {}


def map_cafe(days):
    """카페 글을 그 글이 다룬 미국장 거래일에 붙인다. 거래일 d의 마감은 한국시간 d+1 오전 6시."""
    p = ROOT / "data/cafe.json"
    if not p.exists():
        return {}
    items = json.loads(p.read_text(encoding="utf-8")).get("items", [])
    out = {}
    for a in items:
        try:
            t = datetime.strptime(a["date"], "%Y-%m-%d %H:%M")
        except (KeyError, ValueError):
            continue
        done = [d for d in days if datetime.fromisoformat(d) + timedelta(days=1, hours=6) <= t]
        if done:
            out.setdefault(done[-1], []).append(a)
    return out



EVENTS = []
FG_HIST = {}


def context_html(m, iso):
    """그날 기록을 두껍게: 흐름, 예보 채점, 그날 일정, 다음 일정, 심리, 관련 용어."""
    S = m["series"]
    nq = S["ixic"]
    d, c = nq["dates"], nq["close"]
    i = d.index(iso)
    out = []
    # 1) 흐름으로 보면
    lines = []
    if i >= 5:
        w5 = (c[i] / c[i - 5] - 1) * 100
        lines.append(f"최근 5거래일 나스닥은 {sgn(round(w5, 2))}% 움직였습니다.")
    if i >= 49:
        ma = sum(c[i - 49:i + 1]) / 50
        gap = (c[i] / ma - 1) * 100
        lines.append(f"50일 평균({fmt(ma, 0)})보다 {abs(round(gap, 1))}% {'위' if gap >= 0 else '아래'}에 있어 {'중기 추세는 살아 있는 편' if gap >= 0 else '중기 추세는 꺾인 상태'}입니다.")
    sn, sp = snapshot(nq, iso), snapshot(nq, d[i - 5]) if i >= 6 else None
    if sn and sp:
        diff = round(sn["dd"] - sp["dd"], 1)
        lines.append(f"고점 대비 하락률은 일주일 전 {sp['dd']}%에서 {sn['dd']}%로 {'좁혀졌습니다' if diff > 0 else '벌어졌습니다' if diff < 0 else '그대로입니다'}.")
    if lines:
        out.append("<h2>흐름으로 보면</h2><p>" + e(" ".join(lines)) + "</p>")
    # 2) 이 날 예보 채점 (전날까지 데이터로 같은 규칙 적용)
    if i >= 60:
        vix = dict(zip(S.get("vix", {}).get("dates", []), S.get("vix", {}).get("close", [])))
        hist = c[:i]
        dd = (hist[-1] / max(hist[-250:]) - 1) * 100
        sc = forecast.rule_score(hist, vix.get(d[i - 1]), dd)
        sky = next(x for x in forecast.SKY if sc >= x[0])
        chg = round((c[i] / c[i - 1] - 1) * 100, 2)
        hit = forecast.judge(sc, chg)
        out.append(f'<h2>이 날 예보 채점</h2><p>전날까지의 데이터로 내미주 규칙을 적용하면 이 날 예보는 <b>{e(sky[1])}</b>(점수 {sc:+d}). 실제 나스닥은 {sgn(chg)}%였고 결과는 <b>{"적중" if hit else "빗나감"}</b>입니다.</p>'
                   f'<p class="mute">채점 기준: 맑음·구름 조금은 상승, 비·폭우는 하락, 흐림은 ±1% 안이면 적중. 하루 방향은 맞히기 어려워 참고용입니다.</p>')
    # 3) 이 날 일정
    today = [x for x in EVENTS if x.get("date") == iso]
    if today:
        li = []
        for x in today:
            bits = [f"<b>{e(x['name'])}</b>" + (f" ({e(x['time'])})" if x.get("time") else "")]
            if x.get("what"):
                bits.append(e(x["what"]))
            if x.get("result"):
                bits.append("결과: " + e(x["result"]))
            if x.get("glossary"):
                bits.append(f'<a href="{SITE}/glossary/{x["glossary"]}.html">용어 설명</a>')
            li.append("<li>" + " ".join(bits) + "</li>")
        out.append("<h2>이 날 일정</h2><ul>" + "".join(li) + "</ul>")
    # 4) 다음 주요 일정
    nxt = [x for x in EVENTS if x.get("date", "") > iso and x.get("kind") == "major"][:2]
    if nxt:
        out.append("<h2>다음에 볼 일정</h2><ul>" + "".join(
            f'<li>{int(x["date"][5:7])}월 {int(x["date"][8:])}일 {e(x.get("time", ""))} <b>{e(x["name"])}</b>' + (f' · 좋게 볼 조건: {e(x["rise"])}' if x.get("rise") else "") + "</li>" for x in nxt) + "</ul>")
    # 5) 심리
    fg = FG_HIST.get(iso)
    if fg:
        out.append(f'<h2>시장 심리</h2><p>CNN 공포·탐욕 지수 {fg["score"]}({e(fg.get("label", ""))}). 0에 가까울수록 공포, 100에 가까울수록 탐욕입니다.</p>')
    # 6) 관련 용어
    terms = [("drawdown", "고점 대비 하락률"), ("vix", "VIX 공포지수")] + [(x["glossary"], x["name"]) for x in today if x.get("glossary")]
    seen, li = set(), []
    for k, n in terms:
        if k not in seen:
            seen.add(k)
            li.append(f'<a href="{SITE}/glossary/{k}.html">{e(n)}</a>')
    out.append('<h2>함께 보면 좋은 설명</h2><p>' + " · ".join(li) + "</p>")
    return "\n".join(out)


def cafe_html(iso):
    posts = CAFE_BY_DAY.get(iso)
    if not posts:
        return ""
    li = "".join(f'<li><a href="{e(a["url"])}" target="_blank" rel="noopener">{e(a["title"])}</a> <span class="mute">{e(a.get("board", ""))}</span></li>' for a in posts)
    return f'<h2>이 날을 다룬 카페 글</h2><ul>{li}</ul>'


def day_page(m, iso, prev_iso, next_iso):
    S = m["series"]
    rows, snap = [], {}
    for k, name in KEYS:
        s = S.get(k)
        sn = snapshot(s, iso) if s else None
        if sn:
            snap[k] = sn
            rows.append(f'<tr><td>{name}</td><td>{fmt(sn["last"])}</td><td class="{"up" if sn["chg"] >= 0 else "dn"}">{sgn(sn["chg"])}%</td><td class="dn">{sn["dd"]}%</td></tr>')
    if "ixic" not in snap:
        return None
    nq, sx = snap["ixic"], snap.get("sox")
    mood = f"{abs(nq['chg'])}% 올랐고" if nq["chg"] > 0 else f"{abs(nq['chg'])}% 내렸고" if nq["chg"] < 0 else "보합이었고"
    lede = f"{kday(iso)} 미국장에서 나스닥은 {mood}, 최근 1년 고점보다 {abs(nq['dd'])}% 아래에서 마감했습니다."
    sents = [lede]
    if sx:
        sents.append(f"반도체지수(SOX)는 하루 {sgn(sx['chg'])}%, 고점 대비 {sx['dd']}%입니다.")
    v = snapshot(S["vix"], iso) if "vix" in S else None
    if v:
        zone = "패닉" if v["last"] >= 30 else "경계" if v["last"] >= 20 else "안정"
        sents.append(f"VIX 공포지수는 {fmt(v['last'])}, {zone} 구간입니다.")
    rates = []
    for k, n in (("us2y", "2년"), ("us10y", "10년"), ("us30y", "30년")):
        r = snapshot(S[k], iso) if k in S else None
        if r:
            rates.append(f"{n} {r['last']:.2f}%")
    others = []
    for k, n, f in (("wti", "WTI 유가", lambda x: f"${fmt(x)}"), ("gold", "금", lambda x: f"${fmt(x, 0)}")):
        o = snapshot(S[k], iso) if k in S else None
        if o:
            others.append(f"{n} {f(o['last'])}({sgn(o['chg'])}%)")
    title = f"{kday(iso)} 미국주식 마감 정리 · 나스닥 {sgn(nq['chg'])}% · 고점 대비 {nq['dd']}%"
    desc = " ".join(sents)[:150]
    nav = []
    if prev_iso:
        nav.append(f'<a href="{prev_iso}.html">이전 거래일 {kday(prev_iso)}</a>')
    if next_iso:
        nav.append(f'<a href="{next_iso}.html">다음 거래일 {kday(next_iso)}</a>')
    body = f"""<p class="mute">{kday(iso)} 미국장 마감 기준</p>
<h1>{e(kday(iso))} 미국주식 마감 정리</h1>
<p class="lede">{e(" ".join(sents))}</p>
<h2>지수와 종목</h2>
<table><thead><tr><th>이름</th><th>종가</th><th>하루</th><th>1년 고점 대비</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p class="mute" style="margin-top:8px">고점 대비는 그날까지 최근 1년 종가 중 최고값 기준입니다. <a href="{SITE}/glossary/drawdown.html">고점 대비 하락률 보는 법</a></p>
<h2>금리와 원자재</h2>
<p>{e("미국채 금리 " + ", ".join(rates) + "." if rates else "")} {e(", ".join(others) + "." if others else "")}</p>
<p class="mute">금리가 오르면 성장주에 부담, 내리면 우호적으로 받아들여지는 경우가 많습니다. <a href="{SITE}/glossary/fomc.html">FOMC와 금리</a></p>
{context_html(m, iso)}
{cafe_html(iso)}<a class="cta" href="{SITE}/">오늘 예보 보기</a> <a class="cta" style="background:#03C75A" href="https://cafe.naver.com/naemiju" target="_blank" rel="noopener">카페 가입하고 매일 예보 받기</a>
<p style="margin-top:28px">{" · ".join(nav)}</p>"""
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": title, "description": desc,
          "datePublished": iso, "dateModified": iso, "inLanguage": "ko",
          "publisher": {"@type": "Organization", "name": "내미주"}, "mainEntityOfPage": f"{SITE}/forecast/{iso}.html"}
    head = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'
    return title, page(title, desc, f"forecast/{iso}.html", body, head)


def main():
    m = json.loads((ROOT / "data/market.json").read_text(encoding="utf-8"))
    S = m.get("series", {})
    if "ixic" not in S:
        print("나스닥 데이터 없음, 건너뜀")
        return
    out = ROOT / "forecast"
    out.mkdir(exist_ok=True)
    days = S["ixic"]["dates"]
    existing = sorted(p.stem for p in out.glob("20*.html"))
    target = sorted(set(existing) | set(days[-BACKFILL:]))
    target = [d for d in target if d in days]  # 데이터가 있는 날만 다시 만든다
    CAFE_BY_DAY.update(map_cafe(days))
    evp = ROOT / "data/events.json"
    if evp.exists():
        EVENTS[:] = sorted(json.loads(evp.read_text(encoding="utf-8")).get("events", []), key=lambda x: (x.get("date", ""), x.get("time", "")))
    fgp = ROOT / "data/fg_history.json"
    if fgp.exists():
        FG_HIST.update(json.loads(fgp.read_text(encoding="utf-8")))
    titles = {}
    for i, iso in enumerate(target):
        res = day_page(m, iso, target[i - 1] if i else None, target[i + 1] if i + 1 < len(target) else None)
        if res:
            titles[iso], htm = res
            (out / f"{iso}.html").write_text(htm, encoding="utf-8")
    # 데이터 범위를 벗어난 옛 페이지는 그대로 두고 목록에만 남긴다
    all_days = sorted(set(existing) | set(titles), reverse=True)
    items = "".join(f'<li><a href="{d}.html">{e(titles.get(d, kday(d) + " 미국주식 마감 정리"))}</a></li>' for d in all_days)
    (out / "index.html").write_text(page("날짜별 미국주식 마감 정리 | 내미주", "거래일마다 나스닥·S&P500·반도체 지수의 하루 등락과 1년 고점 대비 위치를 정리한 기록입니다.",
                                         "forecast/", f"<h1>날짜별 미국주식 마감 정리</h1><p class=\"mute\">거래일마다 자동으로 하나씩 쌓입니다.</p><ul class=\"list\">{items}</ul>"), encoding="utf-8")

    g = ROOT / "glossary"
    g.mkdir(exist_ok=True)
    for slug, (t, lead, paras) in GLOSSARY.items():
        body = f"<h1>{e(t)}</h1><p class=\"lede\">{e(lead)}</p>" + "".join(f"<p>{e(p)}</p>" for p in paras) + f'<a class="cta" href="{SITE}/">오늘 예보 보기</a>'
        (g / f"{slug}.html").write_text(page(f"{t} | 내미주", lead, f"glossary/{slug}.html", body), encoding="utf-8")
    gl = "".join(f'<li><a href="{s}.html">{e(v[0])}</a></li>' for s, v in GLOSSARY.items())
    (g / "index.html").write_text(page("미국주식 용어 설명 | 내미주", "VIX, CPI, PCE, PPI, FOMC 같은 미국주식 뉴스에 자주 나오는 용어를 쉽게 정리했습니다.",
                                       "glossary/", f"<h1>미국주식 용어 설명</h1><ul class=\"list\">{gl}</ul>"), encoding="utf-8")

    for slug, (t, lead, secs) in STATIC.items():
        body = f"<h1>{e(t.split(' | ')[0].split(' · ')[0])}</h1><p class=\"lede\">{e(lead)}</p>" + "".join(f"<h2>{e(h)}</h2>" + "".join(f"<p>{e(p)}</p>" for p in ps) for h, ps in secs)
        (ROOT / f"{slug}.html").write_text(page(t, lead, f"{slug}.html", body, ads=False), encoding="utf-8")

    # 메인 페이지 정적 요약
    idx = ROOT / "index.html"
    s = idx.read_text(encoding="utf-8")
    fc = forecast.main()
    hero = (f'<!--AUTO:hero--><p class="when">{e(fc["targetLabel"])} <a class="ex" href="about.html" style="color:#7A4A00;text-decoration:none">규칙 점수 {fc["score"]:+d}</a></p>'
            f'<h1 class="word{" long" if len(fc["word"]) > 2 else ""}" id="word">{e(fc["word"])}</h1><p class="say">{e(fc["say"])}</p><p class="why">{e(fc["why"])}</p><!--/AUTO:hero-->')
    s = re.sub(r"<!--AUTO:hero-->.*?<!--/AUTO:hero-->", lambda _: hero, s, flags=re.S)
    last = all_days[0]
    nq = snapshot(S["ixic"], last)
    links = "".join(f'<li><a href="forecast/{d}.html">{e(titles.get(d, kday(d)))}</a></li>' for d in all_days[:5])
    summary = (f'<!--AUTO:summary--><section class="seo" aria-labelledby="seoH"><div class="in"><h2 id="seoH">최근 마감 정리</h2>'
               f'<p>{e(kday(last))} 나스닥 {fmt(nq["last"])}, 하루 {sgn(nq["chg"])}%, 1년 고점 대비 {nq["dd"]}%.</p>'
               f'<ul>{links}</ul><p><a href="forecast/">날짜별 기록 전체</a> · <a href="glossary/">용어 설명</a></p></div></section><!--/AUTO:summary-->')
    s = re.sub(r"<!--AUTO:summary-->.*?<!--/AUTO:summary-->", lambda _: summary, s, flags=re.S)
    idx.write_text(s, encoding="utf-8")

    urls = [f"{SITE}/", f"{SITE}/about.html", f"{SITE}/forecast/", f"{SITE}/glossary/"] + [f"{SITE}/forecast/{d}.html" for d in all_days] + [f"{SITE}/glossary/{k}.html" for k in GLOSSARY]
    today = date.today().isoformat()
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    items_xml = "".join(
        f"<item><title>{e(titles.get(d, kday(d)))}</title><link>{SITE}/forecast/{d}.html</link><guid>{SITE}/forecast/{d}.html</guid>"
        f"<pubDate>{date.fromisoformat(d).strftime('%a, %d %b %Y')} 22:00:00 +0000</pubDate></item>" for d in all_days[:30])
    (ROOT / "rss.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>내미주 · 날짜별 미국주식 마감 정리</title>'
                                  f'<link>{SITE}/</link><description>매일 미국장 마감 뒤 나스닥·반도체 고점 대비와 하루 등락을 정리합니다.</description><language>ko</language>{items_xml}</channel></rss>\n', encoding="utf-8")
    build_ics()
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    print("페이지:", len(titles), "개 생성, 목록", len(all_days), "개")


def build_ics():
    """경제 일정을 캘린더 파일로. 한국시간 기준, 30분 전 알림."""
    import re
    ev = json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8")).get("events", [])
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//naemiju//events//KO", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:내미주 미국 경제 일정", "X-WR-TIMEZONE:Asia/Seoul",
             "BEGIN:VTIMEZONE", "TZID:Asia/Seoul", "BEGIN:STANDARD", "DTSTART:19700101T000000",
             "TZOFFSETFROM:+0900", "TZOFFSETTO:+0900", "TZNAME:KST", "END:STANDARD", "END:VTIMEZONE"]
    esc = lambda t: str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    for x in ev:
        d = x["date"].replace("-", "")
        tm = re.search(r"(\d{1,2}):(\d{2})", x.get("time", "") or "")
        uid = f"{d}-{hashlib.md5(x['name'].encode()).hexdigest()[:10]}@naemiju.com"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"SUMMARY:{esc(x['name'])}"]
        if tm:
            lines.append(f"DTSTART;TZID=Asia/Seoul:{d}T{int(tm.group(1)):02d}{tm.group(2)}00")
            lines.append("DURATION:PT30M")
        else:
            lines.append(f"DTSTART;VALUE=DATE:{d}")
        desc = (x.get("what") or "") + (" (" + x["time"] + ")" if x.get("time") and not tm else "")
        lines += [f"DESCRIPTION:{esc(desc + ' 자세히: https://naemiju.com')}", "URL:https://naemiju.com",
                  "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:내미주 일정 알림", "TRIGGER:-PT30M", "END:VALARM", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    (ROOT / "events.ics").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")


if __name__ == "__main__":
    main()
