"""每日最高溫合約紙上測試。
用 Open-Meteo 系集預報（ECMWF 51 員 + GFS 31 員）算出各溫度區間的機率，
對照 Kalshi 公開報價（當作市場價格的代理，ForecastEx 報價要登入才看得到），
記錄模擬下單，結算後計算 Brier 分數與損益。
用法：python paper_test.py snapshot | settle | report
"""
import csv, datetime as dt, math, os, sys, statistics, time
import requests
from zoneinfo import ZoneInfo

UA = {"User-Agent": "weather-paper-test/0.1"}
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
ENS = "https://ensemble-api.open-meteo.com/v1/ensemble"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SNAP = os.path.join(DATA, "snapshots.csv")
RES = os.path.join(DATA, "results.csv")

# 與 ForecastEx 重疊的測站
STATIONS = {
    "KXHIGHNY":  ("KNYC", 40.7789, -73.9692, "America/New_York"),
    "KXHIGHCHI": ("KMDW", 41.7861, -87.7522, "America/Chicago"),
    "KXHIGHMIA": ("KMIA", 25.7881, -80.3169, "America/New_York"),
    "KXHIGHAUS": ("KAUS", 30.1831, -97.6799, "America/Chicago"),
    "KXHIGHDEN": ("KDEN", 39.8466, -104.6562, "America/Denver"),
    "KXHIGHLAX": ("KLAX", 33.9382, -118.3866, "America/Los_Angeles"),
}
KERNEL_SD = 1.5      # °F，個別成員的不確定度
DEFAULT_BIAS = 1.0   # °F，逐時最高溫通常低於官方連續觀測最高溫
EDGE = 0.05          # 模型機率比報價好 5 美分以上才模擬下單
FEE = 0.02           # 每口保守估計的手續費（美元）

SNAP_COLS = ["run_utc", "series", "station", "target_date", "lead_days", "ticker", "lo", "hi",
             "yes_bid", "yes_ask", "model_p", "ens_mean", "ens_sd", "bias", "n_members", "side", "entry"]


def get(url, params=None, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=30)
            if r.status_code == 200:
                return r.json()
            print("HTTP", r.status_code, url, r.text[:200])
        except Exception as e:
            print("ERR", url, e)
        time.sleep(2 * (i + 1))
    return None


def price(m, side):
    """Kalshi 報價欄位：新版有 *_dollars 字串，舊版是美分整數。"""
    v = m.get(f"{side}_dollars")
    if v not in (None, ""):
        return float(v)
    v = m.get(side)
    return None if v is None else float(v) / 100


def bounds(m):
    """把合約轉成連續溫度區間 [lo, hi)。官方溫度四捨五入到整數。"""
    st, f, c = m.get("strike_type"), m.get("floor_strike"), m.get("cap_strike")
    if st == "greater":
        return f + 0.5, math.inf
    if st == "less":
        return -math.inf, c - 0.5
    if st == "between":
        return f - 0.5, c + 0.5
    return None


def ensemble_max(lat, lon, tz, target):
    js = get(ENS, {"latitude": lat, "longitude": lon, "hourly": "temperature_2m",
                   "models": "ecmwf_ifs025,gfs025", "temperature_unit": "fahrenheit",
                   "timezone": tz, "forecast_days": 4})
    if not js:
        return []
    h = js["hourly"]
    idx = [i for i, t in enumerate(h["time"]) if t.startswith(target)]
    out = []
    for k, vals in h.items():
        if k.startswith("temperature_2m"):
            xs = [vals[i] for i in idx if vals[i] is not None]
            if len(xs) >= 20:
                out.append(max(xs))
    return out


def ncdf(x):
    if x == math.inf:
        return 1.0
    if x == -math.inf:
        return 0.0
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def prob(members, bias, lo, hi):
    return sum(ncdf((hi - m - bias) / KERNEL_SD) - ncdf((lo - m - bias) / KERNEL_SD)
               for m in members) / len(members)


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append(path, cols, rows):
    new = not os.path.exists(path)
    os.makedirs(DATA, exist_ok=True)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        if new:
            w.writeheader()
        w.writerows(rows)


def station_bias(series):
    """用已結算資料的 (實測 - 系集平均) 滾動平均修正偏差，樣本少於 7 天用預設值。"""
    res = {(r["series"], r["target_date"]): float(r["actual"]) for r in read(RES) if r["actual"]}
    diffs = {}
    for s in read(SNAP):
        key = (s["series"], s["target_date"])
        if s["series"] == series and key in res and s["lead_days"] == "1":
            diffs[key] = res[key] - float(s["ens_mean"])
    vals = list(diffs.values())[-30:]
    return statistics.mean(vals) if len(vals) >= 7 else DEFAULT_BIAS


def snapshot():
    run = dt.datetime.now(dt.timezone.utc)
    rows = []
    for series, (stn, lat, lon, tz) in STATIONS.items():
        js = get(f"{KALSHI}/markets", {"series_ticker": series, "status": "open", "limit": 200})
        if not js:
            continue
        today = run.astimezone(ZoneInfo(tz)).date()
        bias = station_bias(series)
        by_date = {}
        for m in js.get("markets", []):
            ev = m["event_ticker"].split("-")[-1]          # 例：26DEC08
            try:
                d = dt.datetime.strptime(ev, "%y%b%d").date()
            except ValueError:
                continue
            by_date.setdefault(d, []).append(m)
        for d, ms in by_date.items():
            members = ensemble_max(lat, lon, tz, d.isoformat())
            if not members:
                continue
            mu, sd = statistics.mean(members), statistics.pstdev(members)
            for m in ms:
                b = bounds(m)
                bid, ask = price(m, "yes_bid"), price(m, "yes_ask")
                if not b or bid is None or ask is None:
                    continue
                p = prob(members, bias, *b)
                side, entry = "", ""
                if ask > 0 and p - ask - FEE > EDGE:
                    side, entry = "YES", ask
                elif bid < 1 and (1 - p) - (1 - bid) - FEE > EDGE:
                    side, entry = "NO", round(1 - bid, 4)
                rows.append(dict(run_utc=run.isoformat(timespec="minutes"), series=series, station=stn,
                                 target_date=d.isoformat(), lead_days=(d - today).days, ticker=m["ticker"],
                                 lo=b[0], hi=b[1], yes_bid=bid, yes_ask=ask, model_p=round(p, 4),
                                 ens_mean=round(mu, 2), ens_sd=round(sd, 2), bias=round(bias, 2),
                                 n_members=len(members), side=side, entry=entry))
    append(SNAP, SNAP_COLS, rows)
    print(f"snapshot: {len(rows)} 筆，其中模擬下單 {sum(1 for r in rows if r['side'])} 筆")


def settle():
    done = {(r["series"], r["target_date"]) for r in read(RES)}
    need = {(s["series"], s["target_date"]) for s in read(SNAP)} - done
    out = []
    for series in {s for s, _ in need}:
        js = get(f"{KALSHI}/markets", {"series_ticker": series, "status": "settled", "limit": 200})
        if not js:
            continue
        for m in js.get("markets", []):
            ev = m["event_ticker"].split("-")[-1]
            try:
                d = dt.datetime.strptime(ev, "%y%b%d").date().isoformat()
            except ValueError:
                continue
            if (series, d) in need and m.get("result") in ("yes", "no"):
                out.append(dict(series=series, target_date=d, ticker=m["ticker"], result=m["result"],
                                actual=m.get("expiration_value", "")))
    append(RES, ["series", "target_date", "ticker", "result", "actual"], out)
    print(f"settle: 新增 {len(out)} 筆結果")


def report():
    res = {r["ticker"]: r["result"] for r in read(RES)}
    # 偏差修正還在暖機（樣本不足 7 天、用預設值）的快照不計入評估
    snaps = [s for s in read(SNAP) if s["ticker"] in res and float(s["bias"]) != DEFAULT_BIAS]
    if not snaps:
        print(f"還沒有可評估的資料（已結算 {len(res)} 筆，偏差修正需先累積 7 天）")
        return
    # 每個合約、每個提前天數只取最後一次快照，避免重複計算
    last = {}
    for s in snaps:
        last[(s["ticker"], s["lead_days"])] = s
    bm = bk = 0.0
    n = trades = 0
    pnl = 0.0
    for s in last.values():
        y = 1.0 if res[s["ticker"]] == "yes" else 0.0
        mid = (float(s["yes_bid"]) + float(s["yes_ask"])) / 2
        bm += (float(s["model_p"]) - y) ** 2
        bk += (mid - y) ** 2
        n += 1
        if s["side"]:
            e = float(s["entry"])
            win = (y == 1.0) if s["side"] == "YES" else (y == 0.0)
            pnl += (1 - e if win else -e) - FEE
            trades += 1
    print(f"合約數 {n}｜Brier 模型 {bm/n:.4f} vs 市場 {bk/n:.4f}（越低越好）")
    print(f"模擬下單 {trades} 口｜損益 {pnl:+.2f} 美元（每口 1 美元面額，已扣手續費）")


if __name__ == "__main__":
    {"snapshot": snapshot, "settle": settle, "report": report}[sys.argv[1] if len(sys.argv) > 1 else "snapshot"]()
