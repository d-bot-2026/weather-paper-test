"""用證交所/櫃買官方日成交資訊抓未還原股價（yfinance 會因配股還原而失真）。"""
import json, os, re, time, datetime as dt, requests
D = os.path.join(os.path.dirname(__file__), "data"); H = {"User-Agent": "Mozilla/5.0"}
def roc(s):
    m = re.match(r"(\d+)/(\d+)/(\d+)", s.strip()); return dt.date(int(m[1]) + 1911, int(m[2]), int(m[3]))
out_p = f"{D}/raw_prices.json"
cache = json.load(open(out_p)) if os.path.exists(out_p) else {}
todo = set()
for y in range(2020, 2027):
    for r in json.load(open(f"{D}/publicForm_{y}.json"))["data"]:
        if "公債" in r[4] or r[17].strip(): continue
        try: d0 = roc(r[11])
        except Exception: continue
        if d0 > dt.date.today(): continue
        mk = "otc" if "櫃" in r[4] else "twse"
        m1 = d0.replace(day=1); m2 = (m1 + dt.timedelta(days=32)).replace(day=1)
        for m in (m1, m2):
            if m <= dt.date.today(): todo.add((mk, r[3].strip(), str(m)))
print("requests:", len(todo), "cached:", len(cache))
n = 0; T0 = time.time()
for mk, code, m in sorted(todo):
    k = f"{mk}|{code}|{m}"
    if k in cache: continue
    if time.time() - T0 > 40*60: print("time budget reached"); break
    d = dt.date.fromisoformat(m)
    if mk == "twse":
        url = f"https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date={d:%Y%m%d}&stockNo={code}&response=json"
    else:
        url = f"https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock?code={code}&date={d:%Y/%m/%d}&response=json"
    for t in range(3):
        try:
            j = requests.get(url, headers=H, timeout=15).json(); break
        except Exception as e:
            print("ERR", k, e); time.sleep(3); j = None
    if j is None: continue
    if mk == "twse": rows, fields = j.get("data", []), j.get("fields")
    else:
        tb = (j.get("tables") or [{}])[0]; rows, fields = tb.get("data", []), tb.get("fields")
    cache[k] = {"fields": fields, "data": rows}
    n += 1
    if n % 50 == 0:
        json.dump(cache, open(out_p, "w"), ensure_ascii=False); print(n, k, len(rows), fields)
    time.sleep(2.2 if mk == "twse" else 1.0)
json.dump(cache, open(out_p, "w"), ensure_ascii=False); print("done", len(cache))
