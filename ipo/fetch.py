"""抓 TWSE 公開申購公告（2021~今）＋ yfinance 撥券日後股價。結果寫入 ipo/data/。"""
import json, os, re, sys, time, datetime as dt
import requests
OUT = os.path.join(os.path.dirname(__file__), "data"); os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}
years = range(2020, dt.date.today().year + 1)
rows, fields = [], None
for y in years:
    ok = False
    for url in [f"https://www.twse.com.tw/rwd/zh/announcement/publicForm?date={y}0101&response=json",
                f"https://www.twse.com.tw/announcement/publicForm?response=json&yy={y}",
                f"https://www.twse.com.tw/rwd/zh/announcement/publicForm?yy={y}&response=json"]:
        try:
            r = requests.get(url, headers=H, timeout=30); j = r.json()
        except Exception as e:
            print("ERR", url, e); continue
        print(y, url, j.get("stat"), len(j.get("data", [])))
        if j.get("data"):
            fields = j.get("fields"); json.dump(j, open(f"{OUT}/publicForm_{y}.json", "w"), ensure_ascii=False)
            rows += j["data"]; ok = True; break
        time.sleep(3)
    time.sleep(3)
print("fields:", fields); print("rows:", len(rows))
if not rows: sys.exit(0)
def idx(*keys):
    for i, f in enumerate(fields):
        if all(k in f for k in keys): return i
    return None
ic, im, ib = idx("代號"), idx("發行市場"), idx("撥券")
def roc(s):
    m = re.match(r"(\d+)[/.-](\d+)[/.-](\d+)", str(s).strip())
    if not m: return None
    y = int(m[1]); y = y + 1911 if y < 1000 else y
    return dt.date(y, int(m[2]), int(m[3]))
import yfinance as yf
prices = {}
for r in rows:
    code = str(r[ic]).strip(); d0 = roc(r[ib]) if ib is not None else None
    if not code or not d0 or d0 > dt.date.today(): continue
    mk = str(r[im]) if im is not None else ""
    sufs = [".TWO", ".TW"] if "櫃" in mk else [".TW", ".TWO"]
    for s in sufs:
        try:
            h = yf.Ticker(code + s).history(start=d0 - dt.timedelta(days=10), end=d0 + dt.timedelta(days=20), auto_adjust=False)
        except Exception as e:
            h = None
        if h is not None and len(h):
            prices[f"{code}|{d0}"] = {"sym": code + s, "bars": [[str(i.date()), float(v.Open), float(v.Close), float(v.High), float(v.Low), float(v.Volume)] for i, v in h.iterrows()]}
            break
    time.sleep(0.3)
print("priced:", len(prices))
json.dump(prices, open(f"{OUT}/prices.json", "w"))
