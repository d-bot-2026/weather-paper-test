"""抓證交所＋櫃買全市場未還原日線、本益比/殖利率/淨值比，與除權息參考價。用法：fetch.py 2024a（上半年）/ 2024b"""
import csv, datetime as dt, gzip, os, re, sys, time, requests
D = os.path.dirname(os.path.abspath(__file__)); H = {"User-Agent": "Mozilla/5.0"}
half = sys.argv[1]; y = int(half[:4])
a, b = (dt.date(y, 1, 1), dt.date(y, 6, 30)) if half[4] == "a" else (dt.date(y, 7, 1), dt.date(y, 12, 31))
b = min(b, dt.date.today()); S = requests.Session(); last = {}
def get(url, gap):
    host = url.split("/")[2]
    for t in range(4):
        w = last.get(host, 0) + gap - time.time()
        if w > 0: time.sleep(w)
        last[host] = time.time()
        try:
            r = S.get(url, headers=H, timeout=25)
            if r.status_code == 200: return r.json()
            print("HTTP", r.status_code, url)
        except Exception as e: print("ERR", repr(e)[:120], url)
        time.sleep(8 * (t + 1))
def num(s):
    s = re.sub(r"[,\s]", "", str(s))
    try: float(s); return s
    except ValueError: return ""
ok = lambda c: re.fullmatch(r"\d{4}|00\d{2,4}[A-Z]?", c)
px = gzip.open(f"{D}/px_{half}.csv.gz", "wt", newline=""); P = csv.writer(px)
P.writerow("date mkt code name open high low close vol value shares".split())
pe = gzip.open(f"{D}/pe_{half}.csv.gz", "wt", newline=""); E = csv.writer(pe); E.writerow("date mkt code yield pe pb".split())
d = a; n = 0
while d <= b:
    if True:
        tag = d.strftime("%Y%m%d"); rows = []
        j = get(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={tag}&type=ALLBUT0999&response=json", 2.5) if d.weekday() < 5 or d.month in (1, 2, 9, 10) else None
        for t in (j or {}).get("tables", []):
            f = t.get("fields") or []
            if f and f[0] == "證券代號" and "收盤價" in f:
                ix = {k: f.index(k) for k in ("證券名稱", "開盤價", "最高價", "最低價", "收盤價", "成交股數", "成交金額")}
                for r in t["data"]:
                    if ok(r[0].strip()): rows.append([d, "T", r[0].strip(), r[ix["證券名稱"]].strip()] + [num(r[ix[k]]) for k in ("開盤價", "最高價", "最低價", "收盤價", "成交股數", "成交金額")] + [""])
        if rows:
            P.writerows(rows); n += 1
            j = get(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d:%Y/%m/%d}&type=EW&response=json", 1.5); k = 0
            for t in (j or {}).get("tables", [])[:1]:
                f = [x.strip() for x in t.get("fields", [])]
                ix = [f.index(x) for x in ("開盤", "最高", "最低", "收盤", "成交股數", "成交金額(元)", "發行股數")]
                for r in t.get("data", []):
                    if ok(r[0].strip()): P.writerow([d, "O", r[0].strip(), r[1].strip()] + [num(r[i]) for i in ix]); k += 1
            j = get(f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={tag}&selectType=ALL&response=json", 2.5) or {}
            f = j.get("fields") or []
            if f:
                i1, i2, i3 = f.index("殖利率(%)"), f.index("本益比"), f.index("股價淨值比")
                for r in j["data"]: E.writerow([d, "T", r[0], num(r[i1]), num(r[i2]), num(r[i3])])
            if n % 20 == 1: print(d, len(rows), k, len(j.get("data", [])))
    d += dt.timedelta(1)
px.close(); pe.close(); print("days", n)
with gzip.open(f"{D}/ex_{half}.csv.gz", "wt", newline="") as g:
    W = csv.writer(g); W.writerow("date mkt code prev ref".split())
    def roc(s):
        m = re.findall(r"\d+", s); return dt.date(int(m[0]) + 1911, int(m[1]), int(m[2]))
    m = a
    while m <= b:
        e = min((m.replace(day=28) + dt.timedelta(5)).replace(day=1) - dt.timedelta(1), b)
        j = get(f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={m:%Y%m%d}&endDate={e:%Y%m%d}&response=json", 3) or {}
        for r in j.get("data", []): W.writerow([roc(r[0]), "T", r[1].strip(), num(r[3]), num(r[4])])
        j = get(f"https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={m:%Y/%m/%d}&endDate={e:%Y/%m/%d}&response=json", 3) or {}
        for t in j.get("tables", [])[:1]:
            if m == a: print(t.get("fields"))
            for r in t.get("data", []): W.writerow([roc(r[0]), "O", r[1].strip(), num(r[3]), num(r[4])])
        m = e + dt.timedelta(1)
