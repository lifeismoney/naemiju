"""네이버 카페 '내미주' 최신 글 목록을 data/cafe.json에 저장. 제목·날짜·링크만 가져온다."""
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "cafe.json"
CAFE = "naemiju"
KST = timezone(timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Referer": f"https://cafe.naver.com/{CAFE}"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read().decode("utf-8", "replace")


def club_id():
    for url in (f"https://cafe.naver.com/{CAFE}", f"https://m.cafe.naver.com/{CAFE}"):
        try:
            h = get(url)
        except Exception:  # noqa: BLE001
            continue
        m = re.search(r"(?:clubid|clubId|g_sClubId)\W{1,6}(\d{6,})", h)
        if m:
            return m.group(1)
    try:
        d = json.loads(get(f"https://apis.naver.com/cafe-web/cafe2/CafeGateInfo.json?cluburl={CAFE}"))
        return str(d["message"]["result"]["cafeInfoView"]["cafeId"])
    except Exception:  # noqa: BLE001
        return None


def articles(cid):
    url = (f"https://apis.naver.com/cafe-web/cafe2/ArticleListV2dot1.json?search.clubid={cid}"
           "&search.queryType=lastArticle&search.page=1&search.perPage=15&ad=false")
    d = json.loads(get(url))
    out = []
    for a in d["message"]["result"]["articleList"]:
        ts = a.get("writeDateTimestamp")
        out.append({"id": a["articleId"], "title": a["subject"], "board": a.get("menuName", ""),
                    "date": datetime.fromtimestamp(ts / 1000, KST).strftime("%Y-%m-%d %H:%M") if ts else "",
                    "views": a.get("readCount"), "thumb": a.get("representImage") or "",
                    "url": f"https://cafe.naver.com/{CAFE}/{a['articleId']}"})
    return out


def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    cid = old.get("clubid") or club_id()
    print("clubid", cid)
    if not cid:
        raise SystemExit("clubid를 찾지 못함")
    try:
        items = articles(cid)
    except Exception as e:  # noqa: BLE001
        print("목록 실패", e)
        return
    data = {"clubid": cid, "updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "items": items}
    if items != old.get("items"):
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(items), [i["title"] for i in items[:3]])


if __name__ == "__main__":
    main()
