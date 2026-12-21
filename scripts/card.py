"""공유용 예보 카드. card/{예보일}.html(미리보기 태그 포함)과 card/{예보일}.png(1200x630)를 만든다.

카카오톡·문자·SNS에 링크를 보내면 받는 사람 화면에 카드 이미지가 미리보기로 뜬다.
이미지는 크롬 헤드리스로 HTML을 찍어서 만든다(깃허브 액션 우분투 러너에 크롬이 있음).
"""
import html
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://naemiju.com"
OUT = ROOT / "card"
e = html.escape

CL = '<path d="M96 262h250a62 62 0 0 0 6-123.7A86 86 0 0 0 186 128a68 68 0 0 0-90 64 35 35 0 0 0 0 70z" fill="{c}"/>'
ART = {
    "sun": '<circle cx="230" cy="170" r="120" fill="#FFC94A" opacity=".22"/><circle cx="230" cy="170" r="88" fill="#FFC94A"/>',
    "part": '<circle cx="318" cy="118" r="70" fill="#FFC94A"/>' + CL.format(c="#fff"),
    "cloud": CL.format(c="#fff"),
    "rain": CL.format(c="#fff") + '<g stroke="#BFD3FA" stroke-width="10" stroke-linecap="round"><path d="M150 290v26M214 298v26M278 290v26"/></g>',
    "storm": CL.format(c="#DCE3F2") + '<g stroke="#BFD3FA" stroke-width="10" stroke-linecap="round"><path d="M140 290v28M300 290v28"/></g><path d="M226 276l-26 46h24l-14 40 40-56h-24l16-30z" fill="#FFC94A"/>',
}

def card_png_html(f, S):
    rows = []
    for k, n in (("ixic", "나스닥"), ("sox", "반도체"), ("vix", "VIX")):
        s = S.get(k)
        if not s:
            continue
        val = f'{s["last"]:.2f}' if k == "vix" else f'고점 대비 {s["dd"]}%'
        rows.append(f'<div class="r"><span>{n}</span><b>{e(val)}</b></div>')
    art = ART.get(f.get("icon"), ART["part"])
    word = f["word"]
    size = 150 if len(word) > 2 else 200
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Do+Hyeon&display=block">
<style>*{{margin:0;box-sizing:border-box}}html,body{{width:1200px;height:630px;overflow:hidden}}
body{{background:#1D5BD8;color:#fff;font-family:"Pretendard Variable",sans-serif;position:relative}}
.when{{position:absolute;left:64px;top:56px;font-size:32px;font-weight:700}}
.word{{position:absolute;left:58px;top:150px;font-family:"Do Hyeon";font-size:{size}px;line-height:1;white-space:nowrap}}
.say{{position:absolute;left:64px;top:{150 + size + 26}px;width:620px;font-size:27px;font-weight:600;line-height:1.45;opacity:.92;word-break:keep-all}}
.art{{position:absolute;right:50px;top:24px;width:400px}}
.rows{{position:absolute;right:64px;bottom:96px;width:430px}}
.r{{display:flex;justify-content:space-between;background:rgba(255,255,255,.15);border-radius:12px;padding:14px 20px;margin-top:10px;font-size:27px;font-weight:700}}
.foot{{position:absolute;left:64px;bottom:44px;font-size:24px;font-weight:600;opacity:.85}}
.url{{position:absolute;right:64px;bottom:40px;font-size:28px;font-weight:800;color:#FFC94A}}</style></head><body>
<p class="when">{e(f["targetLabel"])}</p><p class="word">{e(word)}</p><p class="say">{e(f.get("say", ""))}</p>
<svg class="art" viewBox="40 40 400 300">{art}</svg>
<div class="rows">{"".join(rows)}</div>
<p class="foot">내미주 · 내일 미국주식은 · 투자 권유 아님</p><p class="url">naemiju.com</p></body></html>"""


def card_v_html(f, S):
    """인스타·스레드용 1080x1350 세로 카드."""
    h = card_png_html(f, S)
    word = f["word"]
    size = 200 if len(word) > 2 else 280
    css = f"""<style>html,body{{width:1080px!important;height:1350px!important}}
.when{{left:80px!important;top:90px!important;font-size:40px!important}}
.art{{right:60px!important;top:120px!important;width:480px!important}}
.word{{left:70px!important;top:460px!important;font-size:{size}px!important}}
.say{{left:80px!important;top:{460 + size + 36}px!important;width:920px!important;font-size:36px!important}}
.rows{{left:80px!important;right:80px!important;width:auto!important;bottom:150px!important}}
.r{{font-size:36px!important;padding:20px 28px!important;margin-top:14px!important}}
.foot{{left:80px!important;bottom:70px!important;font-size:30px!important}}.url{{right:80px!important;bottom:66px!important;font-size:36px!important}}</style>"""
    return h.replace("</head>", css + "</head>")


def shot(exe, src, out, w, h):
    subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
                    f"--window-size={w},{h}", "--virtual-time-budget=10000", "--force-device-scale-factor=1",
                    f"--screenshot={out}", src.resolve().as_uri()], check=False, timeout=90,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def share_page(f, iso):
    title = f'{f["targetLabel"]}: {f["word"]}'
    desc = f.get("say", "") + " " + f.get("why", "")
    url = f"{SITE}/card/{iso}.html"
    img = f"{SITE}/card/{iso}.png"
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | 내미주</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{url}"><link rel="icon" href="/favicon.png"><script async src="https://www.googletagmanager.com/gtag/js?id=G-TH5CLZ1PWR"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag("js",new Date());gtag("config","G-TH5CLZ1PWR");</script>
<meta property="og:type" content="article"><meta property="og:site_name" content="내미주"><meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{img}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css">
<style>*{{box-sizing:border-box}}body{{margin:0;background:#F4F7FD;color:#10203F;word-break:keep-all;font-family:"Pretendard Variable",sans-serif;line-height:1.6}}
main{{max-width:760px;margin:0 auto;padding:28px 20px 60px}}img{{width:100%;height:auto;border-radius:20px;display:block}}
p{{font-size:17px}}.why{{color:#5A6889;font-size:15.5px}}
a.b{{display:inline-flex;align-items:center;min-height:48px;padding:0 22px;border-radius:24px;font-weight:800;text-decoration:none;margin:8px 8px 0 0}}
.p{{background:#1D5BD8;color:#fff}}.g{{background:#03C75A;color:#fff}}a.b:focus-visible{{outline:3px solid #FFC94A;outline-offset:2px}}</style></head>
<body><main><img src="{iso}.png" alt="{e(title)}" width="1200" height="630">
<p><b>{e(f.get("say", ""))}</b></p><p class="why">{e(f.get("why", ""))}</p>
<a class="b p" href="{SITE}/">오늘 예보 자세히 보기</a><a class="b g" href="https://cafe.naver.com/naemiju" target="_blank" rel="noopener">카페 가입하고 매일 예보 받기</a>
<p class="why" style="margin-top:24px">규칙으로 계산한 참고용 예보이며 투자 권유가 아닙니다.</p></main></body></html>"""


def chrome():
    for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if shutil.which(c):
            return c
    return None


def main():
    f = json.loads((ROOT / "data/forecast.json").read_text(encoding="utf-8"))
    m = json.loads((ROOT / "data/market.json").read_text(encoding="utf-8"))
    iso = f["target"]
    OUT.mkdir(exist_ok=True)
    (OUT / f"{iso}.html").write_text(share_page(f, iso), encoding="utf-8")
    src = OUT / "_render.html"
    src.write_text(card_png_html(f, m.get("series", {})), encoding="utf-8")
    exe = chrome()
    if exe:
        shot(exe, src, OUT / f"{iso}.png", 1200, 630)
        src.write_text(card_v_html(f, m.get("series", {})), encoding="utf-8")
        shot(exe, src, OUT / f"{iso}_v.png", 1080, 1350)
    src.unlink(missing_ok=True)
    (ROOT / "data/share.json").write_text(json.dumps({"target": iso, "url": f"{SITE}/card/{iso}.html"}, ensure_ascii=False), encoding="utf-8")
    print("card", iso, (OUT / f"{iso}.png").exists())


if __name__ == "__main__":
    main()
