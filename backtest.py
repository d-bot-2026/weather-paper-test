"""每日最高溫合約歷史回測（walk-forward，不偷看未來）。

市場：Kalshi 已結算合約 + 歷史 K 線（在固定時點取買賣價）。
預報：Open-Meteo Previous Runs API，取「前一天發布」的 GFS 與 ECMWF 逐時預報算日最高溫，
      避免用到快照時點之後才出來的預報。
模型：預報平均 + 該站過去 60 天的誤差（實測 - 預報）分布，用常態分布算各區間機率。
快照時點：lead 0 = 目標日當地 10:00；lead 1 = 前一天當地 18:00。
用法：python backtest.py [天數，預設 365]
"""
import csv, datetime as dt, math, os, statistics, sys, time
from collections import defaultdict
from zoneinfo import ZoneInfo
import requests

UA = {"User-Agent": "weather-backtest/0.1"}
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
PREV = "https://previous-runs-api.open-meteo.com/v1/forecast"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest")
STATIONS = {
    "KXHIGHNY":  ("KNYC", 40.7789, -73.9692, "America/New_York"),
    "KXHIGHCHI": ("KMDW", 41.7861, -87.7522, "America/Chicago"),
    "KXHIGHMIA": ("KMIA", 25.7881, -80.3169, "America/New_York"),
    "KXHIGHAUS": ("KAUS", 30.1831, -97.6799, "America/Chicago"),
    "KXHIGHDEN": ("KDEN", 39.8466, -104.6562, "America/Denver"),
    "KXHIGHLAX": ("KLAX", 33.9382, -118.3866, "America/Los_Angeles"),
}
WINDOW, MIN_N = 60, 20
EDGES = [0.03, 0.05, 0.10]


def get(url, params=None, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=60)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                time.sleep(5 * (i + 1)); continue
            print("HTTP", r.status_code, url, str(params)[:120], r.text[:150])
            if r.status_code in (400, 404):
                return None
        except Exception as e:
            print("ERR", url, e)
        time.sleep(2 * (i + 1))
    return None


def dollars(d, key):
    """K 線或市場欄位：新版 *_dollars 字串，舊版美分整數。"""
    if d is None:
        return None
    v = d.get(f"{key}_dollars")
    if v not in (None, ""):
        return float(v)
    v = d.get(key)
    return None if v is None else float(v) / 100


def bounds(m):
    st, f, c = m.get("strike_type"), m.get("floor_strike"), m.get("cap_strike")
    if st == "greater":
        return f + 0.5, math.inf
    if st == "less":
        return -math.inf, c - 0.5
    if st == "between":
        return f - 0.5, c + 0.5
    return None


def ncdf(x):
    return 1.0 if x == math.inf else 0.0 if x == -math.inf else 0.5 * (1 + math.erf(x / math.sqrt(2)))


def fee(p):
    """Kalshi taker 手續費：ceil(0.07 * P * (1-P)) 美分。"""
    return math.ceil(0.07 * p * (1 - p) * 100 - 1e-9) / 100


def settled_markets(series, since):
    out, cursor = [], None
    while True:
        params = {"series_ticker": series, "status": "settled", "limit": 1000}
        if cursor:
            params["cursor"] = cursor
        js = get(f"{KALSHI}/markets", params)
        if not js:
            break
        for m in js.get("markets", []):
            try:
                d = dt.datetime.strptime(m["event_ticker"].split("-")[-1], "%y%b%d").date()
            except ValueError:
                continue
            if d >= since:
                m["_date"] = d
                out.append(m)
        cursor = js.get("cursor")
        if not cursor or not js.get("markets"):
            break
    return out


def quote_at(series, ticker, ts):
    js = get(f"{KALSHI}/series/{series}/markets/{ticker}/candlesticks",
             {"start_ts": ts - 4 * 3600, "end_ts": ts, "period_interval": 60})
    if not js:
        return None
    best = None
    for c in js.get("candlesticks", []):
        bid, ask = dollars(c.get("yes_bid"), "close"), dollars(c.get("yes_ask"), "close")
        if bid is not None and ask is not None and 0 <= bid <= ask <= 1 and c.get("end_period_ts", 0) <= ts:
            best = (bid, ask)
    return best


def forecasts(lat, lon, tz, start, end):
    """回傳 {日期: {lead: 預報日最高溫}}，lead 1 用前一天發布的預報，lead 0 也保守用同一份。"""
    js = get(PREV, {"latitude": lat, "longitude": lon, "start_date": start.isoformat(), "end_date": end.isoformat(),
                    "hourly": "temperature_2m_previous_day1,temperature_2m_previous_day2",
                    "models": "gfs_seamless,ecmwf_ifs025", "temperature_unit": "fahrenheit", "timezone": tz})
    if not js:
        return {}
    h = js["hourly"]
    per = defaultdict(lambda: defaultdict(list))   # (date, lead) -> model -> temps
    for k, vals in h.items():
        if not k.startswith("temperature_2m_previous_day"):
            continue
        lead_tag = 1 if "previous_day1" in k else 2
        model = k.split("previous_day")[1][1:] or "default"
        for t, v in zip(h["time"], vals):
            if v is not None:
                per[(t[:10], lead_tag)][model].append(v)
    out = defaultdict(dict)
    for (d, lag), models in per.items():
        maxes = [max(v) for v in models.values() if len(v) >= 20]
        if maxes:
            # lag 1 = 前一天發布，用於 lead 0 與 lead 1 兩種快照（lead 1 的 18:00 快照時已可取得前一天 00Z/12Z 部分 run，
            # 這裡統一用 previous_day1 偏保守）；lag 2 另存供比較
            out[dt.date.fromisoformat(d)][lag] = statistics.mean(maxes)
    return out


def main(days):
    os.makedirs(OUT, exist_ok=True)
    today = dt.date.today()
    since = today - dt.timedelta(days=days)
    rows = []
    for series, (stn, lat, lon, tz) in STATIONS.items():
        ms = settled_markets(series, since)
        print(series, "settled markets:", len(ms))
        if not ms:
            continue
        actual = {}
        for m in ms:
            try:
                actual[m["_date"]] = float(m.get("expiration_value"))
            except (TypeError, ValueError):
                pass
        dates = sorted(actual)
        fc = {}
        # Previous Runs API 一次抓一段，分批避免回應太大
        s = dates[0] - dt.timedelta(days=WINDOW + 5)
        while s <= dates[-1]:
            e = min(s + dt.timedelta(days=120), dates[-1])
            fc.update(forecasts(lat, lon, tz, s, e))
            s = e + dt.timedelta(days=1)
        print(series, "forecast days:", len(fc))
        resid = {d: actual[d] - fc[d][1] for d in dates if d in fc and 1 in fc[d]}
        zone = ZoneInfo(tz)
        for m in ms:
            d = m["_date"]
            b = bounds(m)
            if not b or d not in fc or 1 not in fc[d] or m.get("result") not in ("yes", "no"):
                continue
            hist = [resid[x] for x in resid if d - dt.timedelta(days=WINDOW) <= x < d - dt.timedelta(days=1)]
            if len(hist) < MIN_N:
                continue
            mu = fc[d][1] + statistics.mean(hist)
            sd = max(statistics.pstdev(hist), 0.8)
            p = ncdf((b[1] - mu) / sd) - ncdf((b[0] - mu) / sd)
            y = 1 if m["result"] == "yes" else 0
            for lead, when in ((0, dt.datetime.combine(d, dt.time(10, 0), zone)),
                               (1, dt.datetime.combine(d - dt.timedelta(days=1), dt.time(18, 0), zone))):
                q = quote_at(series, m["ticker"], int(when.timestamp()))
                if not q:
                    continue
                rows.append(dict(series=series, station=stn, date=d.isoformat(), lead=lead, ticker=m["ticker"],
                                 lo=b[0], hi=b[1], bid=q[0], ask=q[1], model_p=round(p, 4), mu=round(mu, 2),
                                 sd=round(sd, 2), actual=actual.get(d), y=y))
            time.sleep(0.1)
        print(series, "rows so far:", len(rows))
    with open(os.path.join(OUT, "rows.csv"), "w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)
    summarize(rows)


def summarize(rows):
    lines = [f"回測期間資料 {len(rows)} 筆（合約 × 快照時點）", ""]
    groups = defaultdict(list)
    for r in rows:
        groups[("ALL", r["lead"])].append(r)
        groups[(r["station"], r["lead"])].append(r)
    lines.append("站點 | lead | 筆數 | Brier 模型 | Brier 市場 | Brier 平均 | " +
                 " | ".join(f"門檻{int(e*100)}¢ 口數/損益/每口" for e in EDGES))
    for key in sorted(groups, key=lambda k: (k[0] != "ALL", k[0], k[1])):
        g = groups[key]
        bm = sum((r["model_p"] - r["y"]) ** 2 for r in g) / len(g)
        mk = [((r["bid"] + r["ask"]) / 2) for r in g]
        bk = sum((m - r["y"]) ** 2 for m, r in zip(mk, g)) / len(g)
        bb = sum(((r["model_p"] + m) / 2 - r["y"]) ** 2 for m, r in zip(mk, g)) / len(g)
        cells = []
        for e in EDGES:
            n = 0; pnl = 0.0
            for r in g:
                p, bid, ask, y = r["model_p"], r["bid"], r["ask"], r["y"]
                if 0 < ask < 1 and p - ask - fee(ask) > e:
                    n += 1; pnl += (1 - ask if y else -ask) - fee(ask)
                elif 0 < bid < 1 and (1 - p) - (1 - bid) - fee(1 - bid) > e:
                    c = 1 - bid
                    n += 1; pnl += (1 - c if not y else -c) - fee(c)
            cells.append(f"{n}/{pnl:+.2f}/{(pnl/n if n else 0):+.3f}")
        lines.append(f"{key[0]} | {key[1]} | {len(g)} | {bm:.4f} | {bk:.4f} | {bb:.4f} | " + " | ".join(cells))
    lines += ["", "說明：損益以每口 1 美元面額計，已扣 Kalshi taker 手續費；以快照當時的買賣價成交，未計滑價與掛單深度。"]
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(OUT, "summary.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 365)
