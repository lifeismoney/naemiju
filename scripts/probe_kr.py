import requests, json
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
for u in ["https://m.stock.naver.com/api/stock/069500/etfAnalysis", "https://m.stock.naver.com/api/stock/418670/etfAnalysis"]:
    x = requests.get(u, headers=UA, timeout=20); print("URL", u, x.status_code)
    print("BODY", x.text[:3500].replace("\n", " "))
