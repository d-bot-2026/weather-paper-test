"""照公告前公開的預測名單下單（含猜錯的）：發表/基準日後次日開盤買，公布日收盤賣；另列換完才賣。成本 0.6%。"""
from analyze import *
print("\n=== 照公開預測名單交易")
for d, etf, A, src, add, rem in PRED:
    e = [x for x in EV if x[0] == etf and x[1] == A][0]; act = {cd(s) for s in e[3]}; a = near(A); x = near(e[5]) if etf == "0056" else a + e[2]; i = near(d)
    if etf in ("00919", "00940"): i = max(i, a - 5)
    for nm, L in (("整份名單", add), ("猜中", [c for c in add if c in act]), ("猜錯", [c for c in add if c not in act])):
        L = [c for c in L if c in R]
        if not L: continue
        p = np.array([seg(c, i, a, True) for c in L]); q = np.array([seg(c, i, x, True) for c in L])
        print(f"{src} {etf} {days[i]}→{A} {nm}{len(L)}檔: 到公布 原始{np.nanmean(p[:,0])*100:+.2f}% 超額{np.nanmean(p[:,1])*100:+.2f}% 扣成本{np.nanmean(p[:,0])*100-.6:+.2f}% | 到換完 原始{np.nanmean(q[:,0])*100:+.2f}% 超額{np.nanmean(q[:,1])*100:+.2f}%")
