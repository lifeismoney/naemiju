"""아침 예보가 새로 나오면 구독자에게 알림을 보낸다.

필요한 것: 깃허브 저장소 비밀값 FIREBASE_SA (파이어베이스 서비스 계정 JSON 전체).
없으면 아무것도 하지 않고 끝난다. 같은 예보일에는 한 번만 보낸다(data/push_state.json).
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "push_state.json"
PROJECT = "naemiju-213dd"


def token_from_sa(sa):
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    cred = service_account.Credentials.from_service_account_info(sa, scopes=[
        "https://www.googleapis.com/auth/firebase.messaging", "https://www.googleapis.com/auth/datastore"])
    cred.refresh(Request())
    return cred.token


def call(url, tok, method="GET", body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def subscribers(tok):
    base = f"https://firestore.googleapis.com/v1/projects/{PROJECT}/databases/(default)/documents/subs?pageSize=300"
    out, page = [], ""
    while True:
        d = call(base + (f"&pageToken={page}" if page else ""), tok)
        for doc in d.get("documents", []):
            t = doc.get("fields", {}).get("token", {}).get("stringValue")
            if t:
                out.append((doc["name"], t))
        page = d.get("nextPageToken")
        if not page:
            return out


def main():
    raw = os.environ.get("FIREBASE_SA", "").strip()
    if not raw:
        print("FIREBASE_SA 없음, 알림 건너뜀")
        return
    f = json.loads((ROOT / "data/forecast.json").read_text(encoding="utf-8"))
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if state.get("sent") == f["target"]:
        print("이미 보낸 예보", f["target"])
        return
    tok = token_from_sa(json.loads(raw))
    subs = subscribers(tok)
    title = f'{f["targetLabel"]}: {f["word"]}'
    body = f.get("say", "")
    link = f"https://naemiju.com/?source=push&d={f['target']}"
    sent = gone = 0
    for name, t in subs:
        msg = {"message": {"token": t, "notification": {"title": title, "body": body},
                           "webpush": {"notification": {"icon": "https://naemiju.com/icons/icon-192.png",
                                                        "badge": "https://naemiju.com/icons/icon-192.png", "tag": "naemiju-forecast"},
                                       "fcm_options": {"link": link}}}}
        try:
            call(f"https://fcm.googleapis.com/v1/projects/{PROJECT}/messages:send", tok, "POST", msg)
            sent += 1
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):      # 앱을 지웠거나 알림을 끈 기기: 목록에서 뺀다
                try:
                    call(f"https://firestore.googleapis.com/v1/{name}", tok, "DELETE")
                    gone += 1
                except Exception:  # noqa: BLE001
                    pass
            else:
                print("보내기 실패", e.code)
    STATE.write_text(json.dumps({"sent": f["target"], "count": sent, "removed": gone}, ensure_ascii=False), encoding="utf-8")
    print(f"알림 {sent}건 보냄, 정리 {gone}건")


if __name__ == "__main__":
    main()
