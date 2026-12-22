"""上市櫃個股 Yahoo 還原日線（一次一檔全期間）；之後與證交所官方未還原價＋除權息參考價交叉核對。"""
import glob, json, os, sys, time, requests
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"); S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
os.makedirs(D + "/y", exist_ok=True); W = {}
for f in glob.glob(D + "/day/*.json"):
    for c, v in json.load(open(f)).items():
        if len(c) == 4 and (v[4] or 0) > 8e7: W[c] = W.get(c, 0) + v[4]
typ = {x["stock_id"]: x["type"] for x in json.load(open(D + "/info.json"))}
ev = [c for c in set(json.load(open(D + "/codes.json")).values())]
L = [c for c in ev] + ["0050"] + [c for c in sorted(W, key=W.get, reverse=True) if c not in ev and not c.startswith("00")]
print(len(L), flush=True); n = 0
for c in L:
    p = f"{D}/y/{c}.json"
    if os.path.exists(p): continue
    sfx = "TWO" if typ.get(c) == "tpex" else "TW"
    r = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{c}.{sfx}?period1=1654041600&period2=1798000000&interval=1d", timeout=30)
    if r.status_code != 200:
        print(c, r.status_code, flush=True); time.sleep(20 if r.status_code == 429 else 1); continue
    j = r.json()["chart"]["result"][0]; u = j["indicators"]["quote"][0]; a = j["indicators"]["adjclose"][0]["adjclose"]
    json.dump([[time.strftime("%Y-%m-%d", time.gmtime(t + 28800)), o, k, v, ad] for t, o, k, v, ad in zip(j["timestamp"], u["open"], u["close"], u["volume"], a) if k], open(p, "w")); n += 1; time.sleep(.5)
    if n % 100 == 0: print(n, flush=True)
print("done", flush=True)
