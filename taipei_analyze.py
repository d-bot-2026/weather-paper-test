"""台北最高溫盤回測分析（讀 data/taipei/，taipei_fetch.py 產生）。
用法：python taipei_analyze.py > data/taipei/report.txt
"""
import os, re, math
import numpy as np
import pandas as pd

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "taipei")
TZ = "Asia/Taipei"
SLIP = 0.01   # 每股滑價（美元）
FEE = 0.01    # taker fee rate：fee = FEE*p*(1-p) 每股


# ---------- 載入 ----------
def load_metar():
    m = pd.read_csv(f"{D}/metar.csv")
    m["t_utc"] = pd.to_datetime(m["valid_utc"], utc=True)
    tt = m["metar"].str.extract(r" (M?\d{2})/(?:M?\d{2}|//)? ")[0]
    m["tc"] = tt.str.replace("M", "-").astype(float)
    m = m.dropna(subset=["tc"]).copy()
    m["t_loc"] = m["t_utc"].dt.tz_convert(TZ)
    m["date"] = m["t_loc"].dt.date.astype(str)
    m["hour"] = m["t_loc"].dt.hour + m["t_loc"].dt.minute / 60
    return m.sort_values("t_utc")


def bucket_range(b):
    """'34°C' -> (34,34)；'28°C or below' -> (-inf,28)；'38°C or higher' -> (38,inf)"""
    n = int(re.search(r"(-?\d+)", str(b)).group(1))
    s = str(b).lower()
    if "below" in s or "lower" in s:
        return -math.inf, n
    if "higher" in s or "above" in s:
        return n, math.inf
    return n, n


def load_markets():
    mk = pd.read_csv(f"{D}/markets.csv", dtype={"yes_token": str, "no_token": str})
    r = mk["bucket"].map(bucket_range)
    mk["lo"], mk["hi"] = r.map(lambda x: x[0]), r.map(lambda x: x[1])
    mk["won"] = (pd.to_numeric(mk["final_yes"], errors="coerce") > 0.5).astype(int)
    return mk


def in_bucket(x, lo, hi):
    return (x >= lo) & (x <= hi)


# ---------- 價格查詢 ----------
class Px:
    def __init__(self):
        p = pd.read_csv(f"{D}/prices.csv")
        p["t"] = pd.to_datetime(p["ts"], unit="s", utc=True)
        self.g = {k: v.sort_values("t") for k, v in p.groupby(["date", "bucket"])}

    def at(self, date, bucket, t):
        s = self.g.get((date, bucket))
        if s is None:
            return np.nan
        s = s[s["t"] <= t]
        if s.empty:
            return np.nan
        if (t - s["t"].iloc[-1]) > pd.Timedelta(hours=12):
            return np.nan
        return float(s["p"].iloc[-1])


def snap_time(date, day_offset, hour):
    return (pd.Timestamp(date, tz=TZ) + pd.Timedelta(days=day_offset, hours=hour)).tz_convert("UTC")


def cost(p):
    return p + SLIP + FEE * p * (1 - p)


def sim(rows, q, edge):
    """rows: DataFrame 有 p(市價), q(我方機率), won；回傳逐筆損益（每股）"""
    out = []
    for _, r in rows.iterrows():
        p, qq = r["p"], r[q]
        if np.isnan(p) or np.isnan(qq):
            continue
        if qq - p > edge and p < 0.97:
            out.append(r["won"] - cost(p))
        elif p - qq > edge and p > 0.03:
            out.append((1 - r["won"]) - cost(1 - p))
    return np.array(out)


def fmt_pnl(a):
    if len(a) == 0:
        return "0 筆"
    return f"{len(a)} 筆，平均每股 {a.mean():+.3f}，勝率 {np.mean(a > 0):.0%}，總和 {a.sum():+.1f}"


# ---------- 主程式 ----------
def main():
    met = load_metar()
    mk = load_markets()
    px = Px()
    daily = met.groupby("date")["tc"].max()
    dates = sorted(mk["date"].unique())
    print(f"盤數 {len(dates)} 天（{dates[0]} ~ {dates[-1]}），METAR {len(met)} 筆")

    # 1. 結算對照：METAR 日最高 vs 市場結算區間
    win = mk[mk["won"] == 1].set_index("date")
    ok = n = 0
    miss = []
    for d in dates:
        if d not in win.index or d not in daily.index:
            continue
        w = win.loc[[d]].iloc[0]
        n += 1
        if in_bucket(daily[d], w["lo"], w["hi"]):
            ok += 1
        else:
            miss.append((d, daily[d], w["bucket"]))
    print(f"\n[1] METAR 日最高與結算區間一致：{ok}/{n}")
    for x in miss[:15]:
        print("   不一致", x)

    # 2. 成交量：每日、依台北時段
    tr = pd.read_csv(f"{D}/trades.csv", dtype={"token_id": str})
    tr = tr.merge(mk[["condition_id", "bucket"]], on="condition_id", how="left")
    tr["ts"] = tr["timestamp"]
    tr["wallet"] = tr["proxy_wallet"]
    tr["is_yes"] = tr["outcome"].str.lower() == "yes"
    tr["t"] = pd.to_datetime(tr["ts"], unit="s", utc=True).dt.tz_convert(TZ)
    tr["usd"] = tr["price"] * tr["size"]
    vol = tr.groupby("date")["usd"].sum()
    print(f"\n[2] 每日 taker 成交額：中位數 ${vol.median():,.0f}，平均 ${vol.mean():,.0f}，"
          f"最近 30 天中位數 ${vol.tail(30).median():,.0f}")
    tr["rel_h"] = (tr["t"] - pd.to_datetime(tr["date"]).dt.tz_localize(TZ)).dt.total_seconds() / 3600
    bins = [-200, -24, -12, 0, 8, 12, 14, 16, 18, 24, 200]
    lab = ["D-2 以前", "D-1 00-12", "D-1 12-24", "D 00-08", "D 08-12", "D 12-14", "D 14-16", "D 16-18", "D 18-24", "D+1"]
    share = tr.groupby(pd.cut(tr["rel_h"], bins, labels=lab), observed=False)["usd"].sum()
    print("   成交額分布（台北時間）：" + "，".join(f"{k} {v / share.sum():.0%}" for k, v in share.items()))
    print(f"   不同錢包數 {tr['wallet'].nunique()}；成交額前 10 錢包占 "
          f"{tr.groupby('wallet')['usd'].sum().nlargest(10).sum() / tr['usd'].sum():.0%}")

    # 3. 市價校準（固定時點）
    snaps = {"D-1 20:00": (-1, 20), "D 08:00": (0, 8), "D 12:00": (0, 12)}
    rows = []
    for d in dates:
        sub = mk[mk["date"] == d]
        if sub["won"].sum() != 1:
            continue
        for name, (off, h) in snaps.items():
            t = snap_time(d, off, h)
            for _, r in sub.iterrows():
                rows.append(dict(date=d, snap=name, bucket=r["bucket"], lo=r["lo"], hi=r["hi"],
                                 won=r["won"], p=px.at(d, r["bucket"], t)))
    cal = pd.DataFrame(rows).dropna(subset=["p"])
    print("\n[3] 市價校準（價格區間：平均價 → 實際命中率，筆數）")
    pb = [0, .02, .05, .1, .2, .35, .5, .65, .8, .95, 1.01]
    for name in snaps:
        c = cal[cal["snap"] == name]
        if c.empty:
            continue
        brier = ((c["p"] - c["won"]) ** 2).groupby(c["date"]).sum().mean()
        g = c.groupby(pd.cut(c["p"], pb), observed=True).agg(p=("p", "mean"), hit=("won", "mean"), n=("won", "size"))
        print(f"  {name}（{c['date'].nunique()} 天，每日 Brier 合計 {brier:.3f}）")
        for k, r in g.iterrows():
            print(f"    {str(k):14s} {r['p']:.3f} → {r['hit']:.3f}  n={int(r['n'])}")

    # 4. 模型：previous-runs 前一天發布預報，滾動偏差修正
    fc = pd.read_csv(f"{D}/fcst.csv")
    fc["date"] = fc["time_local"].str[:10]
    dm = fc.groupby(["model", "date"])[["t_d1", "t_d2"]].max().reset_index()
    piv = dm.pivot(index="date", columns="model", values="t_d1")
    print(f"\n[4] 模型（previous_day1 日最高）可用：{dict(piv.notna().sum())}")
    obs = daily.reindex(piv.index)
    err = piv.sub(obs, axis=0)
    for c in piv.columns:
        e = err[c].dropna()
        if len(e):
            print(f"   {c:14s} 平均偏差 {e.mean():+.2f}°C，MAE {e.abs().mean():.2f}，n={len(e)}")
    # 滾動修正：每個模型扣掉過去 14 天平均偏差，再取多模型平均；sd 用過去 30 天殘差
    adj = pd.DataFrame(index=piv.index)
    for c in piv.columns:
        adj[c] = piv[c] - err[c].shift(1).rolling(14, min_periods=5).mean()
    mix = adj.mean(axis=1)
    res = (mix - obs)
    sd = res.shift(1).rolling(30, min_periods=10).std().clip(lower=0.7)
    print(f"   修正後多模型平均 MAE {res.abs().mean():.2f}°C，殘差 sd {res.std():.2f}")

    from math import erf
    Phi = lambda x: 0.5 * (1 + erf(x / math.sqrt(2)))

    def qprob(d, lo, hi):
        mu, s = mix.get(d, np.nan), sd.get(d, np.nan)
        if np.isnan(mu) or np.isnan(s):
            return np.nan
        a = -1 if lo == -math.inf else Phi((lo - 0.5 - mu) / s)
        b = 1 if hi == math.inf else Phi((hi + 0.5 - mu) / s)
        a = 0 if lo == -math.inf else a
        return b - a

    cal["q"] = [qprob(r.date, r.lo, r.hi) for r in cal.itertuples()]
    print("\n[5] 模型 vs 市價（同一批盤、同一時點）")
    for name in snaps:
        c = cal[(cal["snap"] == name)].dropna(subset=["q"])
        if c.empty:
            continue
        bm = ((c["p"] - c["won"]) ** 2).groupby(c["date"]).sum().mean()
        bq = ((c["q"] - c["won"]) ** 2).groupby(c["date"]).sum().mean()
        c = c.assign(qb=0.5 * c["p"] + 0.5 * c["q"])
        bb = ((c["qb"] - c["won"]) ** 2).groupby(c["date"]).sum().mean()
        print(f"  {name}（{c['date'].nunique()} 天）Brier 市價 {bm:.3f}｜模型 {bq:.3f}｜平均 {bb:.3f}")
        for e in (0.05, 0.10, 0.15):
            print(f"    模型與市價差 >{e:.2f} 下注：{fmt_pnl(sim(c, 'q', e))}")

    # 6. 時差／盯盤：台北下午 METAR 已出現的最高溫 X
    met["pub"] = met["t_utc"] + pd.Timedelta(minutes=10)
    # 歷史機率：到 h 點為止最高 X，之後還會再升的機率（只用 METAR，含無盤日）
    rise = []
    for d, g in met.groupby("date"):
        fin = g["tc"].max()
        for h in range(11, 20):
            sofar = g[g["hour"] <= h]["tc"].max()
            if not np.isnan(sofar):
                rise.append((d, h, int(fin > sofar), fin - sofar))
    rise = pd.DataFrame(rise, columns=["date", "h", "rise", "delta"])
    rise["month"] = rise["date"].str[5:7]
    print("\n[6] 到台北 h 點為止的 METAR 最高，之後還會再升的機率：")
    print("    " + "，".join(f"{h}點 {v:.0%}" for h, v in rise.groupby("h")["rise"].mean().items()))

    lag = []
    dead_usd = dead_profit = 0.0
    for d in dates:
        sub = mk[mk["date"] == d]
        g = met[met["date"] == d]
        if sub["won"].sum() != 1 or g.empty:
            continue
        for h in (13, 14, 15, 16, 17, 18):
            t = snap_time(d, 0, h)
            seen = g[g["pub"] <= t]
            if seen.empty:
                continue
            x = seen["tc"].max()
            hist = rise[(rise["h"] == h) & (rise["date"] < d)]
            p_stay = 1 - hist["rise"].mean() if len(hist) >= 20 else np.nan
            for _, r in sub.iterrows():
                if r["hi"] < x:
                    q = 0.0                      # 已出局：最高溫不會往下
                elif in_bucket(x, r["lo"], r["hi"]):
                    q = p_stay if r["hi"] != math.inf else 1.0
                else:
                    q = np.nan                   # 更高區間交給下面不處理
                lag.append(dict(date=d, h=h, bucket=r["bucket"], won=r["won"], q=q,
                                p=px.at(d, r["bucket"], t), dead=r["hi"] < x))
        # 已出局區間成交：METAR 公布後，還有人以 >1.5¢ 買進 YES（或賣出 NO）的金額
        tt = tr[tr["date"] == d]
        for _, r in sub.iterrows():
            seen_x = g.assign(x=g["tc"].cummax())
            first = seen_x[seen_x["x"] > r["hi"]]
            if first.empty:
                continue
            t_dead = first["pub"].iloc[0].tz_convert(TZ)
            x = tt[(tt["bucket"] == r["bucket"]) & (tt["t"] > t_dead)]
            yes_px = np.where(x["is_yes"], x["price"], 1 - x["price"])
            m_ = yes_px > 0.015
            dead_usd += float((x["size"][m_]).sum())
            dead_profit += float((x["size"][m_] * (yes_px[m_] - FEE * yes_px[m_] * (1 - yes_px[m_]))).sum())
    lag = pd.DataFrame(lag).dropna(subset=["p", "q"])
    print(f"  已出局區間在 METAR 公布後仍有成交（YES>1.5¢）：{dead_usd:,.0f} 股，"
          f"當對手方可賺約 ${dead_profit:,.0f}（全期間合計，{len(dates)} 天）")
    for h in (13, 14, 15, 16, 17, 18):
        c = lag[lag["h"] == h]
        dz = c[c["dead"]]
        live = c[~c["dead"]]
        print(f"  {h}:00 已出局區間平均市價 {dz['p'].mean():.3f}（n={len(dz)}）；"
              f"目前區間：模型 {live['q'].mean():.2f} vs 市價 {live['p'].mean():.2f} vs 實際 {live['won'].mean():.2f}"
              f"；差>0.05 下注 {fmt_pnl(sim(live, 'q', 0.05))}")


if __name__ == "__main__":
    main()
