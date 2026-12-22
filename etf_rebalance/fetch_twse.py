"""抓證交所全市場未還原日線（換股季 4/15~7/31、11/1~1/31）、除權息參考價，與審核基準日的本益比/殖利率。可續跑。"""
import csv, datetime as dt, json, os, re, time, requests
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"); S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
def get(u, gap=2.4):
    for t in range(4):
        time.sleep(gap)
        try:
            r = S.get("https://www.twse.com.tw/rwd/zh/" + u + "&response=json", timeout=25)
            if r.status_code == 200: return r.json()
            print("HTTP", r.status_code, u, flush=True)
        except Exception as e: print("ERR", repr(e)[:100], u, flush=True)
        time.sleep(10 * (t + 1))
    raise SystemExit("blocked")
def num(s):
    s = re.sub(r"[,\s]", "", str(s))
    try: return float(s)
    except ValueError: return None
roc = lambda s: (lambda m: f"{int(m[0])+1911}-{m[1]}-{m[2]}")(re.findall(r"\d+", s))
rng = []
for y in range(2022, 2027):
    if y > 2022: rng += [(dt.date(y, 1, 1), dt.date(y, 1, 31)), (dt.date(y, 4, 15), dt.date(y, 7, 31))]
    rng.append((dt.date(y, 11, 1), dt.date(y, 12, 31)))
os.makedirs(D + "/day", exist_ok=True)
for a, b in rng:
    m = a
    while m <= b:
        e = min((m.replace(day=28) + dt.timedelta(5)).replace(day=1) - dt.timedelta(1), b); p = f"{D}/ex_{m:%Y%m}.json"
        if not os.path.exists(p):
            j = get(f"exRight/TWT49U?startDate={m:%Y%m%d}&endDate={e:%Y%m%d}"); json.dump([[roc(r[0]), r[1].strip(), num(r[3]), num(r[4])] for r in j.get("data", [])], open(p, "w"))
        m = e + dt.timedelta(1)
print("ex done", flush=True)
n = 0
for a, b in rng:
    d = a
    while d <= min(b, dt.date(2026, 12, 22)):
        p = f"{D}/day/{d}.json"
        if d.weekday() < 5 and not os.path.exists(p):
            j = get(f"afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999"); o = {}
            for t in j.get("tables", []):
                f = t.get("fields") or []
                if f and f[0] == "證券代號" and "收盤價" in f:
                    ix = [f.index(k) for k in ("證券名稱", "開盤價", "收盤價", "成交股數", "成交金額")]
                    for r in t["data"]:
                        c = r[0].strip()
                        if re.fullmatch(r"\d{4}|0050|0056", c): o[c] = [r[ix[0]].strip()] + [num(r[i]) for i in ix[1:]]
            json.dump(o, open(p, "w"), ensure_ascii=False); n += 1
            if n % 50 == 0: print(d, len(o), flush=True)
        d += dt.timedelta(1)
print("done", flush=True)
