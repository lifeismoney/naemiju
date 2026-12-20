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
from datetime import date
from pathlib import Path

from glossary import GLOSSARY

SITE = "https://lifeismoney.github.io/naemiju"
ROOT = Path(__file__).resolve().parent.parent
BACKFILL = 10  # 처음 만들 때 채울 지난 거래일 수
KEYS = [("ixic", "나스닥"), ("spx", "S&P500"), ("dji", "다우"), ("sox", "반도체 SOX"),
        ("nvda", "엔비디아"), ("avgo", "브로드컴"), ("soxl", "SOXL")]
WD = "월화수목금토일"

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


def page(title, desc, path, body, extra_head=""):
    url = f"{SITE}/{path}"
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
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
:root{{color-scheme:light dark;--sky:#1D5BD8;--paper:light-dark(#F4F7FD,#0B1430);--sheet:light-dark(#fff,#111D40);--ink:light-dark(#10203F,#E9EEFB);--mute:light-dark(#5A6889,#9EABCB);--rule:light-dark(#D9E2F2,#22305A);--up:light-dark(#E5432F,#FF7A66);--dn:light-dark(#2F6BEB,#7EA6FF)}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:17px/1.75 "Pretendard Variable",Pretendard,system-ui,sans-serif}}
header{{background:var(--sky);color:#fff}}header div,main,footer div{{max-width:760px;margin:0 auto;padding:0 20px}}
header div{{display:flex;align-items:center;gap:12px;padding-block:14px}}header a{{color:#fff;text-decoration:none;font-family:"Do Hyeon",sans-serif;font-size:24px}}
header nav{{margin-left:auto;display:flex;gap:16px;font-size:15px}}header nav a{{font-family:inherit;font-size:15px;opacity:.9}}
main{{padding-block:36px 56px}}h1,h2{{font-family:"Do Hyeon",sans-serif;font-weight:400;line-height:1.2}}h1{{font-size:clamp(30px,6vw,42px);margin:0 0 10px}}h2{{font-size:26px;margin:36px 0 10px}}
p{{margin:0 0 14px}}.lede{{font-size:19px;font-weight:600}}.mute{{color:var(--mute);font-size:15px}}
table{{width:100%;border-collapse:collapse;background:var(--sheet);border-radius:12px;overflow:hidden;font-size:16px}}th,td{{padding:10px 12px;border-bottom:1px solid var(--rule);text-align:right}}th:first-child,td:first-child{{text-align:left}}th{{font-size:14px;color:var(--mute);font-weight:600}}
.up{{color:var(--up)}}.dn{{color:var(--dn)}}a{{color:var(--sky)}}ul.list{{padding-left:20px}}ul.list li{{margin:6px 0}}
.cta{{display:inline-block;margin-top:18px;background:var(--sky);color:#fff;text-decoration:none;font-weight:700;padding:12px 22px;border-radius:24px}}
footer{{border-top:1px solid var(--rule);color:var(--mute);font-size:14px;padding:24px 0 40px}}
</style></head><body>
<header><div><a href="{SITE}/">내미주</a><nav><a href="{SITE}/forecast/">날짜별 기록</a><a href="{SITE}/glossary/">용어 설명</a></nav></div></header>
<main>{body}</main>
<footer><div>내미주는 투자 권유가 아닙니다. 숫자는 공개 데이터(Yahoo Finance, 미국 재무부)로 자동 계산했으며 늦거나 틀릴 수 있습니다.</div></footer>
</body></html>
"""


def fmt(v, d=2):
    return f"{v:,.{d}f}"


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
<a class="cta" href="{SITE}/">오늘 예보 보기</a>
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

    # 메인 페이지 정적 요약
    idx = ROOT / "index.html"
    s = idx.read_text(encoding="utf-8")
    last = all_days[0]
    nq = snapshot(S["ixic"], last)
    links = "".join(f'<li><a href="forecast/{d}.html">{e(titles.get(d, kday(d)))}</a></li>' for d in all_days[:5])
    summary = (f'<!--AUTO:summary--><section class="seo" aria-labelledby="seoH"><div class="in"><h2 id="seoH">최근 마감 정리</h2>'
               f'<p>{e(kday(last))} 나스닥 {fmt(nq["last"])}, 하루 {sgn(nq["chg"])}%, 1년 고점 대비 {nq["dd"]}%.</p>'
               f'<ul>{links}</ul><p><a href="forecast/">날짜별 기록 전체</a> · <a href="glossary/">용어 설명</a></p></div></section><!--/AUTO:summary-->')
    s = re.sub(r"<!--AUTO:summary-->.*?<!--/AUTO:summary-->", lambda _: summary, s, flags=re.S)
    idx.write_text(s, encoding="utf-8")

    urls = [f"{SITE}/", f"{SITE}/forecast/", f"{SITE}/glossary/"] + [f"{SITE}/forecast/{d}.html" for d in all_days] + [f"{SITE}/glossary/{k}.html" for k in GLOSSARY]
    today = date.today().isoformat()
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    print("페이지:", len(titles), "개 생성, 목록", len(all_days), "개")


if __name__ == "__main__":
    main()
