"""候選股的現金股利與股票股利（Yahoo 事件；股票股利以 split 比例表示）。"""
import json, os, requests, time
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"); os.makedirs(D + "/div", exist_ok=True)
typ = {x["stock_id"]: x["type"] for x in json.load(open(D + "/info.json"))}; S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
ds = lambda t: time.strftime("%Y-%m-%d", time.gmtime(t + 28800))
for c in json.load(open(D + "/cand.json")):
    p = f"{D}/div/{c}.json"
    if os.path.exists(p): continue
    r = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{c}.{'TWO' if typ.get(c)=='tpex' else 'TW'}?period1=1609459200&period2=1798000000&interval=1mo&events=div,splits", timeout=30)
    if r.status_code != 200: print(c, r.status_code); continue
    e = r.json()["chart"]["result"][0].get("events", {})
    json.dump({"div": [[ds(v["date"]), v["amount"]] for v in e.get("dividends", {}).values()], "sp": [[ds(v["date"]), v["numerator"] / v["denominator"]] for v in e.get("splits", {}).values()]}, open(p, "w")); time.sleep(.3)
print(len(os.listdir(D + "/div")))
