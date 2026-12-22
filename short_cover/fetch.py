"""抓單一市場、單一年度的官方日線＋融資融券餘額＋停券歷史＋除權息參考價。用法: fetch.py twse|otc YYYY [1|2 上/下半年]"""
import sys, re, time, datetime as dt, requests, pandas as pd, pathlib
mk, yr = sys.argv[1], int(sys.argv[2])
OUT = pathlib.Path(__file__).parent / "data"; OUT.mkdir(exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
T = "https://www.twse.com.tw/rwd/zh/"; O = "https://www.tpex.org.tw/www/zh-tw/"
GAP = 2.2 if mk == "twse" else 1.2
def get(u):
    for t in range(8):
        try:
            r = S.get(u, timeout=20); j = r.json(); time.sleep(GAP); return j
        except Exception as e:
            print("retry", t, u, type(e).__name__, flush=True); time.sleep(3 + 4 * t)
    return None
def num(s):
    try: return float(str(s).replace(",", "").strip())
    except ValueError: return None
def roc(s):
    a = re.findall(r"\d+", s)
    if len(a) < 3: return ""   # 官方表偶有空白日期
    return f"{int(a[0])+1911}-{int(a[1]):02d}-{int(a[2]):02d}"
def tbl(j, must):
    for t in ([j] + (j.get("tables") or [])) if j else []:
        f = [re.sub(r"<[^>]+>|\s", "", x) for x in (t.get("fields") or [])]
        if t.get("data") and all(any(x.startswith(m) for x in f) for m in must): return f, t["data"]
    return None, []
def ix(f, name): return next(i for i, x in enumerate(f) if x.startswith(name))
end = min(dt.date(yr, 12, 31), dt.date.today() - dt.timedelta(days=1))
a, b = dt.date(yr, 1, 1), end
half = sys.argv[3] if len(sys.argv) > 3 else ""; tag = f"{yr}h{half}" if half else str(yr)
lo = dt.date(yr, 7, 1) if half == "2" else a; hi = min(end, dt.date(yr, 6, 30)) if half == "1" else end
# 事件與除權息
if mk == "twse":
    ev = get(T + f"marginTrading/BFI84U2?startDate={a:%Y%m%d}&endDate={b:%Y%m%d}&response=json")
    ex = get(T + f"exRight/TWT49U?startDate={a:%Y%m%d}&endDate={b:%Y%m%d}&response=json")
    f, d = tbl(ex, ["資料日期", "除權息參考價"])
    pd.DataFrame([(roc(r[0]), r[1].strip(), num(r[4]), r[6]) for r in d], columns=["date", "code", "ref", "kind"]).to_csv(OUT / f"ex_{mk}_{yr}.csv", index=False)
else:
    ev = get(O + f"margin/term?startDate={a:%Y/%m/%d}&endDate={yr}/12/31&response=json")
f, d = tbl(ev, ["停券起日"]); print("events", len(d))
pd.DataFrame([(r[0].strip(), r[1].strip(), roc(r[2]), roc(r[3]), r[4].strip()) for r in d], columns=["code", "name", "start", "end", "reason"]).to_csv(OUT / f"ev_{mk}_{yr}.csv", index=False)
rows, miss, day, shown = [], [], lo, False
while day <= hi:
    if day.weekday() < 5:
        if mk == "twse":
            jp = get(T + f"afterTrading/MI_INDEX?date={day:%Y%m%d}&type=ALLBUT0999&response=json")
            fp, dp = tbl(jp, ["證券代號", "收盤價"]); names = ["證券代號", "開盤價", "最高價", "最低價", "收盤價", "漲跌價差", "成交股數"]
        else:
            jp = get(O + f"afterTrading/dailyQuotes?date={day:%Y/%m/%d}&id=&response=json")
            fp, dp = tbl(jp, ["代號", "收盤"]); names = ["代號", "開盤", "最高", "最低", "收盤", "漲跌", "成交股數"]
        if jp is None: miss.append(str(day))
        if dp:
            if not shown: print(fp, dp[0]); shown = True
            if mk == "twse":
                jm = get(T + f"marginTrading/MI_MARGN?date={day:%Y%m%d}&selectType=ALL&response=json")
                _, dm = tbl(jm, ["代號", "次一營業日限額"]); M = {r[0].strip(): (num(r[6]), num(r[11]), num(r[12]), num(r[8])) for r in dm}
            else:
                jm = get(O + f"margin/balance?date={day:%Y/%m/%d}&id=&response=json")
                _, dm = tbl(jm, ["代號", "券餘額"]); M = {r[0].strip(): (num(r[6]), num(r[10]), num(r[14]), num(r[12])) for r in dm}
            if not dm: miss.append(f"M{day}")
            I = [ix(fp, n) for n in names]; sg = ix(fp, "漲跌(+/-)") if mk == "twse" else None
            nr = next((i for i, x in enumerate(fp) if x.startswith("次日參考價")), None)
            for r in dp:
                c = r[I[0]].strip()
                if not re.fullmatch(r"[1-9]\d{3}", c): continue
                chg = num(r[I[5]])
                if sg is not None:
                    s = r[sg]; chg = None if "X" in s else (-chg if chg is not None and "-" in re.sub(r"<[^>]+>", "", s) else chg)
                m = M.get(c, (None,) * 4)
                rows.append((str(day), c, *[num(r[i]) for i in I[1:5]], chg, num(r[I[6]]), num(r[nr]) if nr is not None else None, *m))
    day += dt.timedelta(days=1)
df = pd.DataFrame(rows, columns=["date", "code", "o", "h", "l", "c", "chg", "vol", "nref", "mbal", "sprev", "sbal", "scover"])
df["code"] = df.code.astype("category"); df["date"] = df.date.astype("category")
for k in df.columns[2:]: df[k] = df[k].astype("float32")
df.to_parquet(OUT / f"px_{mk}_{tag}.parquet", compression="zstd", index=False)
print("rows", len(df), "days", df.date.nunique(), "missing", miss)
open(OUT / f"log_{mk}_{tag}.txt", "w").write(f"{len(df)} {df.date.nunique()} missing={miss}\n")
