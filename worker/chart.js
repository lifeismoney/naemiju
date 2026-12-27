// 내미주 차트 진단 서버 (Cloudflare Workers)
// /a?t=티커   → 그 종목 차트 진단 (scripts/chart_ai.py와 같은 규칙)
// /s?q=검색어 → 종목 찾기 (미국·한국 등)
const H = 20;
const ALLOW = ["https://naemiju.com", "https://www.naemiju.com", "https://lifeismoney.github.io"];
const UA = { "User-Agent": "Mozilla/5.0 (compatible; naemiju/1.0)" };

function cors(req) {
  const o = req.headers.get("Origin") || "";
  return { "Access-Control-Allow-Origin": ALLOW.includes(o) ? o : ALLOW[0], "Vary": "Origin" };
}
const J = (req, body, status = 200, maxAge = 0) => new Response(JSON.stringify(body), {
  status, headers: { "Content-Type": "application/json; charset=utf-8", ...cors(req),
    ...(maxAge ? { "Cache-Control": `public, max-age=${maxAge}` } : {}) } });

async function yahoo(t) {
  const u = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(t)}?range=max&interval=1d&events=split`;
  const r = await fetch(u, { headers: UA, cf: { cacheTtl: 3600 } });
  if (!r.ok) throw new Error("yahoo " + r.status);
  const j = await r.json(), x = j.chart && j.chart.result && j.chart.result[0];
  if (!x || !x.timestamp) throw new Error("no data");
  const adj = x.indicators.adjclose && x.indicators.adjclose[0] && x.indicators.adjclose[0].adjclose;
  const cl = adj || x.indicators.quote[0].close, off = (x.meta.gmtoffset || 0) * 1000, by = new Map();
  x.timestamp.forEach((s, i) => { const v = cl[i]; if (v != null && isFinite(v)) by.set(new Date(s * 1000 + off).toISOString().slice(0, 10), v); });
  const d = [...by.keys()].sort();
  return { d, c: d.map(k => by.get(k)), name: x.meta.longName || x.meta.shortName || t, cur: x.meta.currency || "" };
}

async function stooq(t) {  // 야후가 막힐 때 미국 종목 대체
  const s = t.includes(".") ? t.toLowerCase() : t.toLowerCase().replace("-", ".") + ".us";
  const r = await fetch(`https://stooq.com/q/d/l/?s=${s}&i=d`, { headers: UA });
  const rows = (await r.text()).trim().split("\n").slice(1).map(l => l.split(",")).filter(a => a.length > 4 && isFinite(+a[4]));
  if (rows.length < 400) throw new Error("stooq empty");
  return { d: rows.map(a => a[0]), c: rows.map(a => +a[4]), name: t, cur: "USD" };
}

// ---- 계산 (chart_ai.py와 같은 규칙) ----
function sma(c, n) {
  const o = Array(c.length).fill(null); let s = 0;
  for (let i = 0; i < c.length; i++) { s += c[i]; if (i >= n) s -= c[i - n]; if (i >= n - 1) o[i] = s / n; }
  return o;
}
function rsi(c, n) {
  const out = Array(c.length).fill(null); let up = 0, dn = 0;
  for (let i = 1; i < c.length; i++) {
    const g = Math.max(c[i] - c[i - 1], 0), l = Math.max(c[i - 1] - c[i], 0);
    if (i === 1) { up = g; dn = l; } else { up += (g - up) / n; dn += (l - dn) / n; }
    out[i] = 100 - 100 / (1 + up / (dn || 1e-12));
  }
  return out;
}
function stats(fwd, ok) {
  const buf = new Float64Array(fwd.length); let k = 0, w = 0;
  for (let i = 0; i < fwd.length; i++) { const v = fwd[i]; if (v === v && ok(i)) { buf[k++] = v; if (v > 0) w++; } }
  if (k < 30) return null;
  const s = buf.subarray(0, k).sort(), m = k % 2 ? s[(k - 1) / 2] : (s[k / 2 - 1] + s[k / 2]) / 2;
  return { n: k, win: Math.round(w / k * 1000) / 10, med: Math.round(m * 10000) / 100 };
}
function analyze(d, c) {
  const n = c.length; if (n < 400) return null;
  const ma50 = sma(c, 50), ma200 = sma(c, 200), r2 = rsi(c, 2), r14 = rsi(c, 14);
  const V = new Uint8Array(n), T = new Uint8Array(n), M = new Uint8Array(n), S = new Uint8Array(n), fwd = new Float64Array(n).fill(NaN);
  let mom = 0;
  for (let i = 0; i < n; i++) {
    if (i + H < n) fwd[i] = c[i + H] / c[i] - 1;
    if (i >= 252 && ma200[i] != null) { V[i] = 1; mom = c[i - 21] / c[i - 252] - 1; M[i] = mom > 0 ? 1 : 0; T[i] = c[i] > ma200[i] ? 1 : 0; }
    S[i] = r2[i] == null ? 0 : r2[i] < 10 ? 1 : r2[i] > 90 ? 2 : 0;
  }
  const SH = ["보통", "과매도", "과열"], t = n - 1, mom12 = c[t - 21] / c[t - 252] - 1;
  const now = { trend: !!T[t], mom: !!M[t], short: SH[S[t]] }, tt = T[t], mt = M[t], stt = S[t];
  const base = stats(fwd, i => V[i]);
  let st = stats(fwd, i => V[i] && T[i] === tt && M[i] === mt && S[i] === stt);
  if (!st) { st = stats(fwd, i => V[i] && T[i] === tt && M[i] === mt); if (st) st.loose = true; }
  const rules = {
    trend: { on: stats(fwd, i => V[i] && T[i]), off: stats(fwd, i => V[i] && !T[i]) },
    mom: { on: stats(fwd, i => V[i] && M[i]), off: stats(fwd, i => V[i] && !M[i]) },
    dip: { on: stats(fwd, i => V[i] && T[i] && S[i] === 1), off: base },
  };
  let verdict = "중립";
  if (st && base) {
    const gap = st.win - base.win; st.gap = Math.round(gap * 10) / 10;
    verdict = gap >= 4 ? "유리" : gap <= -4 ? "불리" : "중립";
    if (st.n < 150) { verdict = "중립"; st.few = true; }
  }
  let hi = -Infinity, lo = Infinity; for (let i = Math.max(0, n - 252); i < n; i++) { if (c[i] > hi) hi = c[i]; if (c[i] < lo) lo = c[i]; }
  const r1 = x => Math.round(x * 10) / 10, r = x => Math.round(x * 100) / 100;
  return { asOf: d[t], since: d[0].slice(0, 4), last: r(c[t]), ma50: r(ma50[t]), ma200: r(ma200[t]),
    d200: r1((c[t] / ma200[t] - 1) * 100), cross: ma50[t] > ma200[t] ? "골든" : "데드", mom12: r1(mom12 * 100),
    rsi2: Math.round(r2[t]), rsi14: Math.round(r14[t]), hi52: r(hi), lo52: r(lo),
    state: now, verdict, same: st, base, rules };
}
function text(a) {
  const s = a.state, f = x => x.toLocaleString("en-US", { maximumFractionDigits: 2 });
  const p = [`종가가 200일선(${f(a.ma200)})보다 ${Math.abs(a.d200)}% ${s.trend ? "위" : "아래"}`,
    `50일선이 200일선 ${a.cross === "골든" ? "위(골든크로스 상태)" : "아래(데드크로스 상태)"}`,
    `12개월 모멘텀 ${a.mom12 > 0 ? "+" : ""}${a.mom12.toFixed(1)}%`];
  if (s.short !== "보통") p.push(`2일 RSI ${a.rsi2}로 단기 ${s.short}`);
  let o = p.join(", ") + ".";
  const st = a.same, b = a.base;
  if (st && b) {
    o += ` ${a.since}년 이후 ${st.loose ? "추세·모멘텀이 같았던" : "이렇게 세 조건이 같았던"} ${st.n.toLocaleString("en-US")}일 중 ${H}거래일 뒤 오른 날은 ${st.win}%(평소 ${b.win}%), 중간값 ${st.med > 0 ? "+" : ""}${st.med.toFixed(2)}%.`;
    if (st.few) o += " 같은 상태였던 날이 적어 우연일 수 있어 중립으로 봄.";
  }
  return o;
}

async function search(q) {
  const u = `https://query2.finance.yahoo.com/v1/finance/search?q=${encodeURIComponent(q)}&quotesCount=8&newsCount=0&lang=ko-KR&region=KR`;
  const r = await fetch(u, { headers: UA, cf: { cacheTtl: 86400 } });
  if (!r.ok) throw new Error("search " + r.status);
  const j = await r.json();
  return (j.quotes || []).filter(x => ["EQUITY", "ETF", "INDEX"].includes(x.quoteType))
    .map(x => ({ t: x.symbol, n: x.longname || x.shortname || x.symbol, ex: x.exchDisp || x.exchange || "" }));
}

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (req.method === "OPTIONS") return new Response(null, { headers: { ...cors(req), "Access-Control-Allow-Methods": "GET" } });
    const cache = caches.default, key = new Request(url.toString(), { method: "GET" });
    const hit = await cache.match(key);
    if (hit) { const h = new Response(hit.body, hit); Object.entries(cors(req)).forEach(([k, v]) => h.headers.set(k, v)); return h; }
    let res;
    try {
      if (url.pathname === "/a") {
        const t = (url.searchParams.get("t") || "").trim().toUpperCase().slice(0, 20);
        if (!/^[\^A-Z0-9.\-=]{1,20}$/.test(t)) return J(req, { error: "티커 형식이 올바르지 않아요" }, 400);
        let p; try { p = await yahoo(t); } catch (e) { p = await stooq(t); }
        const a = analyze(p.d, p.c);
        if (!a) return J(req, { error: "상장한 지 2년이 안 돼 진단할 기록이 부족해요" }, 404, 3600);
        res = J(req, { t, n: p.name, cur: p.cur, h: H, ...a, text: text(a) }, 200, 3 * 3600);
      } else if (url.pathname === "/s") {
        const q = (url.searchParams.get("q") || "").trim().slice(0, 40);
        if (!q) return J(req, { items: [] });
        res = J(req, { items: await search(q) }, 200, 86400);
      } else if (url.pathname === "/dbg") {
        const t = url.searchParams.get("t") || "AAPL", out = {};
        for (const [k, u] of [["y1", `https://query1.finance.yahoo.com/v8/finance/chart/${t}?range=max&interval=1d`], ["y2", `https://query2.finance.yahoo.com/v8/finance/chart/${t}?range=10y&interval=1d`], ["s", `https://query2.finance.yahoo.com/v1/finance/search?q=${t}`], ["st", `https://stooq.com/q/d/l/?s=${t.toLowerCase()}.us&i=d`]]) {
          try { const r = await fetch(u, { headers: UA }); const b = await r.text(); out[k] = [r.status, b.length, b.slice(0, 160)]; } catch (e) { out[k] = String(e); }
        }
        return J(req, out);
      } else return J(req, { ok: true, use: "/a?t=AAPL , /s?q=apple" });
    } catch (e) {
      return J(req, { error: "시세를 가져오지 못했어요. 잠시 뒤 다시 해 주세요." }, 502);
    }
    ctx.waitUntil(cache.put(key, res.clone()));
    return res;
  },
};
