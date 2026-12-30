import io, re, requests, pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
code = "069500"
r = requests.get(f"https://finance.naver.com/item/main.naver?code={code}", headers=UA, timeout=20); r.encoding = "euc-kr"
print("main", r.status_code, len(r.text), "구성종목" in r.text, "CU" in r.text)
i = r.text.find("구성종목"); print(r.text[i-300:i+600].replace("\n", " ")[:900])
for k in ["구성", "편입", "비중", "wisereport", "etf", "ETF"]:
    j = r.text.find(k); print("KEY", k, j, r.text[max(0,j-80):j+160].replace("\n"," ") if j>0 else "")
for u in [f"https://navercomp.wisereport.co.kr/v2/ETF/index.aspx?cmp_cd={code}",
          f"https://m.stock.naver.com/api/stock/{code}/integration",
          f"https://m.stock.naver.com/api/etf/{code}/component", f"https://navercomp.wisereport.co.kr/v2/ETF/data/ETF_CU.aspx?cmp_cd={code}", f"https://m.stock.naver.com/api/stock/{code}/etfAnalysis"]:
    try:
        x = requests.get(u, headers=UA, timeout=20); print("URL", u, x.status_code, len(x.text)); print(x.text[:400].replace("\n", " "))
        j = x.text.find("CU"); print("CU@", j, x.text[j-100:j+400].replace("\n"," ") if j > 0 else "")
    except Exception as e: print("ERR", u, e)
