"""融券最後回補日(D)前後事件研究。報酬以漲跌價差/參考價計算（除權息日用官方參考價），超額＝減當日全體普通股等權平均。"""
import glob, pathlib, numpy as np, pandas as pd
P = pathlib.Path(__file__).parent; DATA = P / "data"; COST = 0.5  # % 來回：手續費6折約0.17＋證交稅0.3＋取整
def load():
    fs = []
    for f in sorted(glob.glob(str(DATA / "px_*.parquet"))):
        d = pd.read_parquet(f); d["mk"] = pathlib.Path(f).name.split("_")[1]
        d["code"] = d.code.astype(str); d["date"] = pd.to_datetime(d.date.astype(str)); fs.append(d)
    px = pd.concat(fs, ignore_index=True)
    ex = pd.concat([pd.read_csv(f, dtype={"code": str}, parse_dates=["date"]) for f in glob.glob(str(DATA / "ex_twse_*.csv"))])
    ex = ex.drop_duplicates(["date", "code"])
    px = px.merge(ex[["date", "code", "ref"]], on=["date", "code"], how="left").sort_values(["code", "date"]).reset_index(drop=True)
    g = px.groupby("code"); px["pc"] = g.c.ffill().groupby(px.code).shift(1); px["pn"] = g.nref.shift(1)
    base = px.ref.where(px.mk == "twse").fillna(px.pn.where(px.mk == "otc")).fillna(px.c - px.chg).fillna(px.pc)
    px["base"] = base; px["r"] = (px.c / base - 1) * 100
    px.loc[px.c.isna(), "r"] = 0.0
    px.loc[px.r.abs() > 10.6, "r"] = np.nan          # 減資恢復、新上市無漲跌幅等
    px["to"] = px.c * px.vol / 1e6                   # 成交值 百萬
    px["adv"] = g.vol.transform(lambda s: s.rolling(20, min_periods=10).mean()) / 1000
    px["advv"] = px.groupby("code").to.transform(lambda s: s.rolling(20, min_periods=10).mean())
    px["mkt"] = px.groupby("date").r.transform("mean"); px["ar"] = px.r - px.mkt
    return px
def events(px, lo=-25, hi=15):
    ev = pd.concat([pd.read_csv(f, dtype={"code": str}) for f in glob.glob(str(DATA / "ev_*.csv"))])
    ev = ev[ev.code.str.fullmatch(r"[1-9]\d{3}") & ev.start.notna()].drop_duplicates(["code", "start"])
    ev["start"] = pd.to_datetime(ev.start)
    idx = {c: (g.date.values, g.index.values[0]) for c, g in px.groupby("code")}
    A = {k: px[k].values for k in ("ar", "r", "o", "h", "l", "c", "base", "sbal", "mbal", "adv", "advv", "scover")}
    out, M = [], []
    for e in ev.itertuples():
        if e.code not in idx: continue
        ds, i0 = idx[e.code]; j = np.searchsorted(ds, np.datetime64(e.start))
        if j >= len(ds) or ds[j] != np.datetime64(e.start) or j + lo - 1 < 0 or j + hi >= len(ds): continue
        s = i0 + j; w = slice(s + lo, s + hi + 1); M.append((A["ar"][w], A["r"][w]))
        q = dict(code=e.code, D=e.start, reason=e.reason)
        for k in (5, 10, 20):
            t = s - k   # 訊號：D-k 收盤已知（餘額當晚公布），隔日 D-k+1 開盤可買
            q |= {f"sb{k}": A["sbal"][t], f"mb{k}": A["mbal"][t], f"adv{k}": A["adv"][t], f"advv{k}": A["advv"][t], f"o{k}": A["o"][t + 1], f"base{k}": A["base"][t + 1], f"c{k}": A["c"][t + 1], f"h{k}": A["h"][t+1], f"l{k}": A["l"][t+1]}
        q |= {"sbD": A["sbal"][s], "sbD1": A["sbal"][s - 1]}
        out.append(q)
    E = pd.DataFrame(out); ar = np.array([m[0] for m in M]); rr = np.array([m[1] for m in M])
    col = lambda a, b: slice(a - lo, b - lo + 1)
    for k in (5, 10, 20):
        intr = (E[f"c{k}"] / E[f"o{k}"] - 1) * 100; gap = (E[f"o{k}"] / E[f"base{k}"] - 1) * 100
        for nm, end in (("m1", -1), ("0", 0), ("p1", 1)):
            E[f"ar{k}_{nm}"] = ar[:, col(-k + 1, end)].sum(1) - gap    # 開盤買進，到 D+end 收盤
            E[f"r{k}_{nm}"] = rr[:, col(-k + 1, end)].sum(1) - gap
    E["post5"] = ar[:, col(1, 5)].sum(1); E["post3"] = ar[:, col(1, 3)].sum(1); E["d0"] = ar[:, col(0, 0)].sum(1)
    for k in (5, 10, 20):
        E[f"dtc{k}"] = E[f"sb{k}"] / E[f"adv{k}"]; E[f"sr{k}"] = E[f"sb{k}"] / E[f"mb{k}"].replace(0, np.nan) * 100
    return E, ar
def st(x, d):
    """平均、以事件日所在週分群的 t 值、中位數、勝率"""
    ok = x.notna(); x, d = x[ok], d[ok]; n = len(x)
    if n < 20: return dict(n=n)
    m = x.mean(); u = (x - m).groupby(d.dt.to_period("W")).sum(); g = len(u); se = np.sqrt((u**2).sum() * g / (g - 1)) / n
    return dict(n=n, avg=m, t=m / se, med=x.median(), win=(x > COST).mean() * 100, net=m - COST, p5=x.quantile(.05))
def show(rows, title):
    print("\n## " + title); print(pd.DataFrame(rows).round(2).to_string(index=False))
def cat(r):
    return "股東常會" if "常會" in r or r.strip() == "股東會" else "除息/除權" if ("息" in r or "除權" in r) else "現金增資" if "增資" in r else "其他"
if __name__ == "__main__":
    px = load(); E, ar = events(px); E["cat"] = E.reason.map(cat); E["yr"] = E.D.dt.year
    E.to_pickle("/tmp/E.pkl"); np.save("/tmp/ar.npy", ar)
    print("檔案", len(glob.glob(str(DATA / "px_*.parquet"))), "日線", len(px), "事件", len(E)); print(E.groupby(["cat", "reason"]).size().to_string()); print(E.groupby(["yr", "cat"]).size().unstack().to_string())
    q = E.sb10 > 0
    print("券餘額>0 比例", q.mean().round(3), " D日收盤餘額/D-10 餘額 中位", (E.sbD / E.sb10)[q].median(), " D-1:", (E.sbD1 / E.sb10)[q].median())
    for c in ["股東常會", "除息/除權", "現金增資"]:
        for k in (5, 10, 20):
            S = E[(E.cat == c) & (E[f"advv{k}"] > 10)]   # 用進場前已知的成交值篩選，避免偷看
            rows = []
            for lab, s in [("全部", S), ("券=0", S[S[f"sb{k}"] == 0])] + [(f"券資比{a}-{b}%", S[S[f"sr{k}"].between(a, b, inclusive="left") & (S[f"sb{k}"] > 0)]) for a, b in ((0, 5), (5, 20), (20, 40), (40, 1e9))] + [(f"回補天數{a}-{b}", S[S[f"dtc{k}"].between(a, b, inclusive="left") & (S[f"sb{k}"] > 0)]) for a, b in ((0, .2), (.2, 1), (1, 3), (3, 1e9))]:
                rows.append({"組": lab, **st(s[f"ar{k}_0"], s.D), "raw": s[f"r{k}_0"].mean(), "D+1~5": s.post5.mean()})
            show(rows, f"{c}：D-{k-1} 開盤買、D 收盤賣，超額報酬%")
