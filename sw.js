// 내미주 앱: 새 데이터를 먼저 가져오고, 인터넷이 끊기면 마지막으로 본 화면을 보여준다.
// 아침 예보 알림(파이어베이스 클라우드 메시징)도 여기서 받는다.
importScripts("https://www.gstatic.com/firebasejs/10.14.1/firebase-app-compat.js",
              "https://www.gstatic.com/firebasejs/10.14.1/firebase-messaging-compat.js");
firebase.initializeApp({apiKey: "AIzaSyBzyo8qprcrLDPIR6AnTg_WrAY-3GkE9ns", authDomain: "naemiju-213dd.firebaseapp.com",
  projectId: "naemiju-213dd", storageBucket: "naemiju-213dd.firebasestorage.app", messagingSenderId: "830565322562",
  appId: "1:830565322562:web:8e18c6ba86878b9ab002db"});
firebase.messaging();

const CACHE = "naemiju-v2";
const SHELL = ["/", "/index.html", "/favicon.png", "/icons/icon-192.png", "/manifest.webmanifest"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== "GET" || u.origin !== location.origin) return;
  e.respondWith(fetch(r).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(r, copy)); }
    return res;
  }).catch(() => caches.match(r).then(m => m || (r.mode === "navigate" ? caches.match("/index.html") : Response.error()))));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = (e.notification.data && (e.notification.data.FCM_MSG?.notification?.click_action || e.notification.data.link)) || "/?source=push";
  e.waitUntil(clients.matchAll({type: "window", includeUncontrolled: true}).then(ws => {
    for (const w of ws) if (w.url.startsWith(self.registration.scope)) { w.navigate(url); return w.focus(); }
    return clients.openWindow(url);
  }));
});
