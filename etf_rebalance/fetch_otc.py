"""上櫃成分股的未還原日線與除權息參考價（Yahoo 還原收盤價，只算報酬率不用絕對價位），以及名稱代號對照（FinMind）。"""
import json, os, sys, time, requests
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"); sys.path.insert(0, os.path.dirname(D))
from events import EV, PRED
def fm(ds, **k):
    for t in range(3):
        r = requests.get("https://api.finmindtrade.com/api/v4/data", params=dict(dataset=ds, **k), timeout=40)
        if r.status_code == 200: return r.json()["data"]
        print(r.status_code, r.text[:150], flush=True); time.sleep(20)
    raise SystemExit("finmind limit")
p = D + "/info.json"
if not os.path.exists(p): json.dump(fm("TaiwanStockInfo"), open(p, "w"), ensure_ascii=False)
I = json.load(open(p)); typ = {x["stock_id"]: x["type"] for x in I}; nm = {x["stock_name"].replace("*", ""): x["stock_id"] for x in I if len(x["stock_id"]) == 4}
ALIAS = {"台灣高鐵": "2633", "台新金": "2887", "台新新光金": "2887", "華航": "2610", "臺企銀": "2834", "台企銀": "2834", "榮運": "2607", "中租-KY": "5871", "開發金": "2883", "凱基金": "2883"}
code = lambda s: s if s.isdigit() else ALIAS.get(s) or nm.get(s)
S = set(); bad = set()
for e in EV:
    for s in e[3] + e[4]: (S.add(code(s)) if code(s) else bad.add(s))
for q in PRED: S |= set(q[4] + q[5])
print("unmapped", bad); O = sorted(c for c in S if typ.get(c) == "tpex"); print("stocks", len(S), "otc", len(O), [c for c in S if c not in typ])
json.dump({s: code(s) for e in EV for s in e[3] + e[4]}, open(D + "/codes.json", "w"), ensure_ascii=False)
for c in O:
    q = f"{D}/otc_{c}.json"
    if os.path.exists(q): continue
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{c}.TWO?period1=1664600000&period2=1798000000&interval=1d", headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    if r.status_code != 200: print(c, r.status_code); continue
    j = r.json()["chart"]["result"][0]; u = j["indicators"]["quote"][0]; a = j["indicators"]["adjclose"][0]["adjclose"]
    json.dump([[time.strftime("%Y-%m-%d", time.gmtime(t + 28800)), o, cl, v, ad] for t, o, cl, v, ad in zip(j["timestamp"], u["open"], u["close"], u["volume"], a) if cl], open(q, "w")); time.sleep(1)
print("done", len([x for x in os.listdir(D) if x.startswith("otc_")]))
