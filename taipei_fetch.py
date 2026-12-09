"""台北最高溫盤歷史資料抓取（在 GitHub Actions 執行，沙箱連不到這些來源）。
輸出到 data/taipei/：
  markets.csv   每天每個溫度區間：slug、區間、conditionId、token、結算價
  trades.csv    Polymarket 實際成交（時間、區間、方向、價格、股數）
  prices.csv    CLOB 價格歷史（每 10 分鐘）
  metar.csv     RCSS 原始 METAR（IEM 存檔）
  fcst.csv      Open-Meteo previous-runs 預報（前 1、2 天發布的逐時預報）
用法：python taipei_fetch.py [start YYYY-MM-DD] [end YYYY-MM-DD]
"""
import csv, datetime as dt, json, os, sys, time
import requests

UA = {"User-Agent": "weather-backtest/0.1"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "taipei")
GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
DAPI = "https://data-api.polymarket.com"
LAT, LON = 25.0694, 121.5517  # 松山機場 RCSS
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]


def get(url, params=None, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=60)
            if r.status_code == 200:
                return r
            print("HTTP", r.status_code, r.url, r.text[:200], flush=True)
            if r.status_code in (400, 404, 410):
                return None
        except Exception as e:
            print("ERR", url, e, flush=True)
        time.sleep(2 * (i + 1))
    return None


def write(name, cols, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    print(name, len(rows), "rows", flush=True)


def fetch_markets(start, end):
    rows = []
    d = start
    while d <= end:
        slug = f"highest-temperature-in-taipei-on-{MONTHS[d.month-1]}-{d.day}-{d.year}"
        r = get(f"{GAMMA}/events", {"slug": slug})
        evs = r.json() if r else []
        if evs:
            ev = evs[0]
            for m in ev.get("markets", []):
                toks = json.loads(m.get("clobTokenIds") or "[]")
                px = json.loads(m.get("outcomePrices") or "[]")
                rows.append([d.isoformat(), slug, m.get("groupItemTitle") or m.get("question"),
                             m.get("conditionId"), toks[0] if toks else "", toks[1] if len(toks) > 1 else "",
                             px[0] if px else "", m.get("volume"), m.get("closed"),
                             ev.get("startDate"), m.get("endDate"), m.get("description", "")[:600].replace("\n", " ")])
        d += dt.timedelta(days=1)
    write("markets.csv", ["date", "slug", "bucket", "condition_id", "yes_token", "no_token",
                          "final_yes", "volume", "closed", "event_start", "end", "rules"], rows)
    return rows


def fetch_trades(markets):
    """Data API v2：每個事件一次查全部區間（condition 可逗號分隔），cursor 分頁，原始列存 jsonl。"""
    by_date = {}
    for mk in markets:
        by_date.setdefault(mk[0], []).append(mk[3])
    n = 0
    keep = ["proxy_wallet", "side", "token_id", "condition_id", "size", "price", "timestamp", "outcome"]
    with open(os.path.join(OUT, "trades.csv"), "w", newline="") as fh:
        f = csv.writer(fh)
        f.writerow(["date"] + keep)
        for date, cids in by_date.items():
            cursor, first = None, True
            for _ in range(200):
                p = {"condition": ",".join(cids), "limit": 500}
                if cursor:
                    p["cursor"] = cursor
                r = get(f"{DAPI}/v2/trades", p)
                if not r:
                    break
                js = r.json()
                rows = js.get("data", []) if isinstance(js, dict) else js
                if n == 0 and rows:
                    print("trade keys:", list(rows[0].keys()), flush=True)
                    print("sample:", json.dumps(rows[0])[:600], flush=True)
                for t in rows:
                    f.writerow([date] + [t.get(k) for k in keep])
                    n += 1
                cursor = (js.get("pagination") or {}).get("next_cursor") if isinstance(js, dict) else None
                if not cursor:
                    break
    print("trades.csv", n, "rows", flush=True)


def fetch_prices(markets):
    rows = []
    for mk in markets:
        date, bucket, yes_tok = mk[0], mk[2], mk[4]
        if not yes_tok:
            continue
        d = dt.date.fromisoformat(date)
        t0 = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp()) - 4 * 86400
        t1 = t0 + 6 * 86400
        hist = []
        for params in ({"market": yes_tok, "startTs": t0, "endTs": t1, "fidelity": 10},
                       {"market": yes_tok, "interval": "max", "fidelity": 10},
                       {"market": yes_tok, "interval": "max", "fidelity": 60}):
            r = get(f"{CLOB}/prices-history", params)
            hist = (r.json() or {}).get("history", []) if r else []
            if hist:
                break
        for h in hist:
            rows.append([date, bucket, h["t"], h["p"]])
    write("prices.csv", ["date", "bucket", "ts", "p"], rows)


def fetch_metar(start, end):
    s, e = start - dt.timedelta(days=2), end + dt.timedelta(days=2)
    params = [("station", "RCSS"), ("data", "metar"), ("tz", "UTC"), ("format", "onlycomma"),
              ("latlon", "no"), ("missing", "M"), ("direct", "no"),
              ("report_type", "3"), ("report_type", "4"),
              ("year1", s.year), ("month1", s.month), ("day1", s.day),
              ("year2", e.year), ("month2", e.month), ("day2", e.day)]
    r = get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py", params)
    lines = r.text.strip().splitlines() if r else []
    rows = [l.split(",", 2) for l in lines[1:]]
    write("metar.csv", ["station", "valid_utc", "metar"], rows)


def fetch_fcst(start, end):
    rows = []
    models = ["ecmwf_ifs025", "gfs_seamless", "jma_seamless", "icon_seamless"]
    var = ["temperature_2m", "temperature_2m_previous_day1", "temperature_2m_previous_day2"]
    for model in models:
        r = get("https://previous-runs-api.open-meteo.com/v1/forecast",
                {"latitude": LAT, "longitude": LON, "hourly": ",".join(var), "models": model,
                 "timezone": "Asia/Taipei", "start_date": start.isoformat(), "end_date": end.isoformat()})
        if not r:
            continue
        h = r.json().get("hourly", {})
        times = h.get("time", [])
        cols = {v: next((h[k] for k in h if k.startswith(v) and k[len(v):] in ("", f"_{model}")), None) for v in var}
        for i, t in enumerate(times):
            rows.append([model, t] + [(cols[v][i] if cols[v] else None) for v in var])
    write("fcst.csv", ["model", "time_local", "t0", "t_d1", "t_d2"], rows)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    start = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date(2026, 5, 1)
    end = dt.date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else dt.date.today() - dt.timedelta(days=1)
    fetch_metar(start, end)
    fetch_fcst(start, end)
    mk = fetch_markets(start, end)
    fetch_prices(mk)
    fetch_trades(mk)
