"""換股事件研究：各階段報酬減去同期母體（上市、近 20 日均成交值 > 8000 萬）等權報酬。"""
import glob, json, os, sys, numpy as np, pandas as pd
H = os.path.dirname(os.path.abspath(__file__)); D = H + "/data"; sys.path.insert(0, H)
from events import EV, PRED
CODE = json.load(open(D + "/codes.json")); cd = lambda s: CODE.get(s, s)
px = {}
for f in glob.glob(D + "/y/*.json"):
    x = pd.DataFrame(json.load(open(f)), columns=["d", "o", "c", "v", "a"]).drop_duplicates("d").set_index("d"); px[os.path.basename(f)[:-5]] = x
G = lambda k: pd.DataFrame({c: x[k] for c, x in px.items()}).sort_index().astype(float)
C, O, V, A_ = G("c"), G("o"), G("v"), G("a"); keep = C.notna().sum(axis=1) > 100; C, O, V, A_ = C[keep], O[keep], V[keep], A_[keep]
days = list(C.index); R = A_.ffill().pct_change(fill_method=None); OC = C / O - 1; V = (V * C).fillna(0)
# 官方未還原價＋除權息參考價：核對 Yahoo，並補 Yahoo 沒有的下市股
raw = {os.path.basename(f)[:-5]: json.load(open(f)) for f in glob.glob(D + "/day/*.json")}; od = sorted(d for d in raw if raw[d])
oC, oO, oV = [pd.DataFrame({d: {c: v[k] for c, v in raw[d].items()} for d in od}).T.astype(float) for k in (2, 1, 4)]
prev = oC.ffill().shift(1)
for f in glob.glob(D + "/ex_*.json"):
    for d, c, p, r in json.load(open(f)):
        if d in prev.index and c in prev.columns and r: prev.loc[d, c] = r
oR = oC / prev - 1; iy = {d: i for i, d in enumerate(days)}
cont = [d for k, d in enumerate(od) if k and d in iy and od[k-1] in iy and iy[d] == iy[od[k-1]] + 1]
cm = [c for c in R.columns if c in oR.columns]; diff = (R.loc[cont, cm] - oR.loc[cont, cm]).abs()
print(f"核對官方價：{len(cont)} 日 × {len(cm)} 檔，日報酬差 >0.5% 的比例 {np.nanmean((diff > .005).values[diff.notna().values])*100:.3f}%，以官方為準覆蓋")
R.loc[cont, cm] = oR.loc[cont, cm].where(oR.loc[cont, cm].notna(), R.loc[cont, cm])
for c in set(CODE.values()) - set(R.columns):
    if c in oR: R[c] = oR[c].reindex(days).where(pd.Series(days, days).isin(cont)); OC[c] = (oC[c] / oO[c] - 1).reindex(days); V[c] = oV[c].reindex(days).fillna(0); print("以官方價補", c)
print("超過漲跌幅（檢查）:", int((R.abs() > .105).sum().sum()))
R = R.fillna(0).clip(-.101, .101); OC = OC.fillna(0).clip(-.2, .2)
tw = [c for c in R.columns if not c.startswith("00")]
liq = V[tw].rolling(20, min_periods=5).mean().shift(1) > 8e7
bR = R[tw].where(liq).mean(axis=1); bOC = OC[tw].where(liq).mean(axis=1)
ix = {d: i for i, d in enumerate(days)}
def seg(c, i, j, op=False):
    """i 日收盤→j 日收盤；op=True 則為 i+1 日開盤進場。回傳 (原始, 超額)"""
    if j <= i or j >= len(days): return np.nan, np.nan  # 尚未走完的窗口不計
    r, b = R[c].values[i+1:j+1].copy(), bR.values[i+1:j+1].copy()
    if op: r[0], b[0] = OC[c].values[i+1], bOC.values[i+1]
    if len(r) >= 3 and not R[c].values[i+1:j+1].any(): return np.nan, np.nan  # 缺價
    a, m = np.prod(1 + r) - 1, np.prod(1 + b) - 1
    return a, a - m
def near(d): return max(i for x, i in ix.items() if x <= d)
rows = []
for e in EV:
    etf, A, N, add, rem = e[:5]; a = near(A)
    if etf == "0056":
        x = near(e[5]); z = pd.Timestamp(e[5]); b = near(str((z - pd.Timedelta(days=z.weekday()) - pd.Timedelta(weeks=3)).date()))
    else: x, b = a + N, a - 5
    for side, L in (("新增", add), ("刪除", rem)):
        for s in L:
            c = cd(s)
            if c not in R: print("no px", s, c); continue
            f = {"etf": etf, "A": A, "side": side, "c": c, "val": V[c].iloc[max(a-20, 0):a].mean()}
            for k, (i, j, op) in {"基準前20日": (b-20, b, 0), "基準→公布(次日開盤買)": (b, a, 1), "公布隔夜": (a, a+1, 0), "公布→換完(次日開盤買)": (a, x, 1),
                                  "基準→換完": (b, x, 1), "換完後10日": (x, x+10, 0), "換完後20日": (x, x+20, 0), "過渡5日(0056)": (x, x+5, 0) if etf == "0056" else (0, 0, 0)}.items():
                if i < 0: f[k+"|x"] = f[k+"|r"] = np.nan; continue
                f[k+"|r"], f[k+"|x"] = seg(c, i, j, op)
            g = OC[c].values[a+1] if a+1 < len(days) else np.nan
            f["公布隔夜|r"] = (1 + R[c].values[a+1]) / (1 + g) - 1 if a+1 < len(days) else np.nan
            f["公布隔夜|x"] = f["公布隔夜|r"] - ((1 + bR.values[a+1]) / (1 + bOC.values[a+1]) - 1) if a+1 < len(days) else np.nan
            rows.append(f)
T = pd.DataFrame(rows); T.to_csv(H + "/trades.csv", index=False, float_format="%.5f")
def show(t, title):
    print(f"\n=== {title}  個股{len(t)} 次數{t.groupby(['etf','A']).ngroups} 獨立日期{t.A.nunique()}")
    for k in [k for k in T.columns if k.endswith("|x")]:
        u = t.dropna(subset=[k])
        if len(u) < 5: continue
        g = u.groupby("A")[k].mean(); n = len(g); tt = g.mean() / (g.std(ddof=1) / n**.5) if n > 2 else np.nan
        raw_ = u[k[:-1] + "r"]
        print(f"  {k[:-2]:<14} 超額均值{u[k].mean()*100:+6.2f}% 中位{u[k].median()*100:+6.2f}% 個股勝率{(u[k]>0).mean()*100:3.0f}% | 原始均值{raw_.mean()*100:+6.2f}% | 按日期: 均值{g.mean()*100:+6.2f}% t={tt:+.1f} 正的次數{(g>0).sum()}/{n}")
if __name__ == "__main__":
    for s in ("新增", "刪除"):
        show(T[T.side == s], "全部 " + s)
        for etf in T.etf.unique(): show(T[(T.side == s) & (T.etf == etf)], etf + " " + s)
    print("\n=== 00919 新增 逐次"); print((T[(T.side=="新增")&(T.etf=="00919")].groupby("A")[[k for k in T if k.endswith("|x")]].mean()*100).round(2).to_string())
