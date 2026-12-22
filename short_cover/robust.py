"""主要檢定：券資比高的事件，與「同樣高券資比但沒有回補日」的對照組比較；逐年、集中度、出場時點、流動性。"""
import numpy as np, pandas as pd
from analyze import load, events, st, show, cat, COST
px = load(); E, ar = events(px); E["cat"] = E.reason.map(cat); E["yr"] = E.D.dt.year
F = E[E.cat.isin(["股東常會", "除息/除權"])]
print("可交易事件數", len(F))
# 對照組：每檔每日，前後無任何停券事件
px["sr"] = px.sbal / px.mbal.replace(0, np.nan) * 100
g = px.groupby("code"); px["i"] = g.cumcount()
evd = E[["code", "D"]].rename(columns={"D": "date"}); evd["ev"] = 1
ev_all = pd.concat([pd.read_csv(f, dtype={"code": str}) for f in __import__("glob").glob("short_cover/data/ev_*.csv")]).dropna(subset=["start"])
ev_all = ev_all[["code", "start"]].drop_duplicates().rename(columns={"start": "date"}); ev_all["date"] = pd.to_datetime(ev_all.date); ev_all["ev"] = 1
px = px.merge(ev_all, on=["code", "date"], how="left"); px["ev"] = px.ev.fillna(0)
g = px.groupby("code")
near = g.ev.transform(lambda s: s[::-1].rolling(26, min_periods=1).sum()[::-1]) + g.ev.transform(lambda s: s.rolling(11, min_periods=1).sum()) - px.ev
gap = (px.o / px.base - 1) * 100
def fwd(k):
    a = g.ar.transform(lambda s: s[::-1].rolling(k, min_periods=k).sum()[::-1])   # t..t+k-1
    a = a.groupby(px.code).shift(-1); return a - gap.groupby(px.code).shift(-1)
bins = ((0, 5), (5, 10), (10, 20), (20, 30), (30, 1e9))
for k in (5, 10):
    px["f"] = fwd(k); C = px[(near == 0) & (px.advv > 10) & (px.sbal >= 50)]
    rows = []
    for a, b in bins:
        for nm in ("股東常會", "除息/除權"):
            s = F[(F.cat == nm) & (F[f"advv{k}"] > 10) & (F[f"sb{k}"] >= 50) & F[f"sr{k}"].between(a, b, inclusive="left")]
            c = C[C.sr.between(a, b, inclusive="left")]
            rows.append({"券資比": f"{a}-{b if b < 1e8 else '+'}", "事件": nm, **st(s[f"ar{k}_0"], s.D), "對照avg": c.f.mean(), "對照n": c.f.notna().sum(), "超過對照": s[f"ar{k}_0"].mean() - c.f.mean(), "D+1~5": s.post5.mean()})
    show(rows, f"事件組 vs 無事件對照，持有 {k} 日 (D-{k-1} 開盤 → D 收盤)，券餘額>=50 張")
for k in (5, 10):
    H = F[(F[f"advv{k}"] > 10) & (F[f"sb{k}"] >= 50) & (F[f"sr{k}"] >= 20)].copy(); x = H[f"ar{k}_0"]
    show([{"年": y, **st(s[f"ar{k}_0"], s.D), "raw": s[f"r{k}_0"].mean()} if len(s) >= 20 else {"年": y, "n": len(s), "avg": s[f"ar{k}_0"].mean(), "raw": s[f"r{k}_0"].mean()} for y, s in H.groupby("yr")] + [{"年": "全", **st(x, H.D), "raw": H[f"r{k}_0"].mean()}], f"主規則：券資比>=20%，持有{k}日，逐年")
    show([{"出場": e, **st(H[f"ar{k}_{e}"], H.D), "raw": H[f"r{k}_{e}"].mean()} for e in ("m1", "0", "p1")], "出場時點 (m1=D-1, 0=D, p1=D+1)")
    v = np.sort(x.dropna())[::-1]; print("去掉最好 5% 後平均", v[int(len(v) * .05):].mean().round(2), " 去掉前後各5%", v[int(len(v) * .05):int(len(v) * .95)].mean().round(2), " 開盤即漲停買不到筆數", (H[f"o{k}"] / H[f"base{k}"] > 1.095).sum())
    show([{"成交值(百萬)": f"{a}-{b}", **st(s[f"ar{k}_0"], s.D)} for a, b in ((10, 50), (50, 200), (200, 1e9)) for s in [H[H[f"advv{k}"].between(a, b)]]], "依流動性")
    show([{"期間": n, **st(s[f"ar{k}_0"], s.D)} for n, s in (("2016-2020", H[H.yr <= 2020]), ("2021-2026", H[H.yr > 2020]))], "前後半")
sel = F[(F.advv10 > 10) & (F.sb10 >= 50)]; hi = ar[sel.index[sel.sr10 >= 20]]; lo = ar[sel.index[sel.sr10 < 5]]
print("\n逐日平均超額 D-10..D+10"); print(pd.DataFrame({"日": range(-10, 11), "券資比>=20%": np.nanmean(hi, 0)[15:36], "券資比<5%": np.nanmean(lo, 0)[15:36]}).round(2).to_string(index=False))
# ---- 可執行規則：日期當下已公開。股東常會日期早已公告→提前9日；除息官方預告約 5~7 個交易日前才出現→提前4日
A = F[(F.cat == "股東常會") & (F.advv10 > 50) & (F.sb10 >= 50) & (F.sr10 >= 20)].assign(x=lambda d: d.ar10_0, raw=lambda d: d.r10_0, hold=9)
B = F[(F.cat == "除息/除權") & (F.advv5 > 50) & (F.sb5 >= 50) & (F.sr5 >= 20)].assign(x=lambda d: d.ar5_0, raw=lambda d: d.r5_0, hold=4)
R = pd.concat([A, B]).dropna(subset=["x"]).sort_values("D").reset_index(drop=True)
show([{"組": n, **st(s.x, s.D), "raw淨": s.raw.mean() - COST} for n, s in (("股東會", A), ("除息", B), ("合計", R))] + [{"組": y, **(st(s.x, s.D) if len(s) >= 20 else {"n": len(s), "avg": s.x.mean()}), "raw淨": s.raw.mean() - COST} for y, s in R.groupby("yr")], "可執行規則（成交值>5000萬、券資比>=20%）")
R["pnl_h"] = (R.x - COST) * 1000; R["pnl_r"] = (R.raw - COST) * 1000      # 每筆 10 萬
Y = R.groupby("yr")[["pnl_h", "pnl_r"]].sum().round(0); Y["筆數"] = R.groupby("yr").size()
cal = np.sort(px.date.unique()); pos = pd.Series(0, index=cal)
for e in R.itertuples():
    j = np.searchsorted(cal, np.datetime64(e.D)); pos.iloc[max(0, j - e.hold + 0):j + 1] += 1
Y["最多同時持有"] = pos.groupby(pd.DatetimeIndex(pos.index).year).max(); print("\n每筆 10 萬，年損益（對沖大盤 / 不對沖）"); print(Y.to_string()); print(Y.mean().round(1).to_string())
# ---- 資金有限：50 萬、最多 5 檔各 10 萬，同日優先挑券資比最高，隨機性用打散同分處理
R["sr"] = np.where(R.hold == 9, R.sr10, R.sr5); R["j"] = np.searchsorted(cal, R.D.values); R["i0"] = R.j - R.hold
free, take = [], []
for i0, gp in R.groupby("i0"):
    free = [x for x in free if x >= i0]                                    # 收盤賣出，隔日資金才可用
    for e in gp.sort_values("sr", ascending=False).itertuples():
        if len(free) < 5: free.append(e.j); take.append(e.Index)
K = R.loc[take]; Z = K.groupby("yr")[["pnl_h", "pnl_r"]].sum().round(0); Z["筆數"] = K.groupby("yr").size()
print("\n50 萬本金、最多 5 檔：年損益"); print(Z.to_string()); print(Z.mean().round(0).to_string()); print("每筆超額淨平均", (K.x.mean() - COST).round(2), "虧損年數(對沖/不對沖)", (Z.pnl_h < 0).sum(), (Z.pnl_r < 0).sum())
show([{"市場": m, **st(s.x, s.D)} for m, s in R.assign(mk=R.code.map(px.groupby("code").mk.last())).groupby("mk")], "可執行規則：上市 vs 上櫃")
