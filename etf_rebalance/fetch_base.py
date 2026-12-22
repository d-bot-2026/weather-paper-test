"""00919 五月審核基準日的發行股數、殖利率（證交所＋櫃買）。"""
import json, os, re, time, requests
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"); S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
U = {"qf": lambda d: f"https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?date={d.replace('-','')}&selectType=ALLBUT0999&response=json",
     "pe": lambda d: f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={d.replace('-','')}&selectType=ALL&response=json",
     "ope": lambda d: f"https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date={d.replace('-','/')}&cate=&response=json",
     "opx": lambda d: f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d.replace('-','/')}&type=EW&response=json"}
for d in ("2023-05-24", "2024-05-24", "2025-05-26", "2026-05-26"):
    for k, u in U.items():
        p = f"{D}/base_{k}_{d}.json"
        if os.path.exists(p): continue
        try:
            r = S.get(u(d), timeout=40); j = r.json(); t = j.get("tables", [j])[0]
            json.dump({"fields": t.get("fields"), "data": t.get("data")}, open(p, "w"), ensure_ascii=False); print(d, k, len(t.get("data") or []), t.get("fields"), flush=True)
        except Exception as e: print(d, k, repr(e)[:120], flush=True)
        time.sleep(5)
