"""上限估計：假設名單 100% 猜中。基準日次日開盤等額買進全部新增股，公布日收盤賣，成本 0.6%。"""
from analyze import *
k = "基準→公布(次日開盤買)"; N = T[T.side == "新增"]
print("\n=== 完美預知名單的上限（到公布就賣）")
g = N.groupby(["A", "etf"])[[k+"|r", k+"|x"]].mean() * 100; g["扣成本"] = g[k+"|r"] - .6; print(g.round(2).to_string())
d = N.groupby("A")[k+"|r"].mean() * 100 - .6; print("按日期 扣成本均值 %.2f%% 中位 %.2f%% 賺錢 %d/%d" % (d.mean(), d.median(), (d > 0).sum(), len(d)))
print("逐年（每次全額投入，不重複計同日）:"); print(d.groupby(d.index.str[:4]).agg(["sum", "count"]).round(2).to_string())
x = N.groupby("A")[k+"|x"].mean() * 100 - .6; s = x.sort_values(); print("超額扣成本均值 %.2f%%；去掉最好兩次 %.2f%%" % (x.mean(), s[:-2].mean()))
for y in ("公布→換完(次日開盤買)", "換完後10日"): e = N.groupby("A")[y+"|r"].mean().dropna() * 100 - .6; q = N.groupby("A")[y+"|x"].mean().dropna()*100-.6; print(y, "原始扣成本 %.2f%% 超額扣成本 %.2f%% 正 %d/%d" % (e.mean(), q.mean(), (q > 0).sum(), len(q)))
v = N.val / 1e8; print("新增股日均成交值中位 %.1f 億, 最低十分位 %.2f 億" % (v.median(), v.quantile(.1)))
