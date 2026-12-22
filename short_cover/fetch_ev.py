"""補抓單一年度上市停券歷史（查詢迄日不可晚於今天）。用法: fetch_ev.py YYYY"""
import sys, re, datetime as dt, requests, pandas as pd, pathlib
yr = int(sys.argv[1]); b = min(dt.date(yr, 12, 31), dt.date.today())
def roc(s):
    a = re.findall(r"\d+", s); return f"{int(a[0])+1911}-{int(a[1]):02d}-{int(a[2]):02d}" if len(a) > 2 else ""
j = requests.get(f"https://www.twse.com.tw/rwd/zh/marginTrading/BFI84U2?startDate={yr}0101&endDate={b:%Y%m%d}&response=json", headers={"User-Agent": "Mozilla/5.0"}, timeout=30).json()
print(j.get("stat"), len(j.get("data", [])))
pd.DataFrame([(r[0].strip(), r[1].strip(), roc(r[2]), roc(r[3]), r[4].strip()) for r in j["data"]], columns=["code", "name", "start", "end", "reason"]).to_csv(pathlib.Path(__file__).parent / f"data/ev_twse_{yr}.csv", index=False)
