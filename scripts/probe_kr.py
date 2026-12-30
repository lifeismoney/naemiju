import requests, json
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
j = requests.get("https://m.stock.naver.com/api/stock/418670/etfAnalysis", headers=UA, timeout=20).json()
print("KEYS", list(j.keys()))
for k in j:
    if "op10" in k or "Top" in k: print("TOP", k, json.dumps(j[k], ensure_ascii=False)[:1500])
