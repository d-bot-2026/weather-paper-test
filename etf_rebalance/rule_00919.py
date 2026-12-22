"""只用基準日當天已公開的資料，照公開規則重算 00919 五月名單：市值前 300、日均成交值門檻、本益比>0、已公告股利率排名＋緩衝區。"""
from analyze import *
M = json.load(open(D + "/members_00919.json")); num = lambda s: pd.to_numeric(str(s).replace(",", ""), errors="coerce")
def base(k, d):
    j = json.load(open(f"{D}/base_{k}_{d}.json")); return pd.DataFrame(j["data"], columns=[x.strip() for x in j["fields"]])
print("\n=== 規則重算 00919 五月名單"); CAND = set(); HM = {"中": [], "錯": []}
for B, A in (("2023-05-24", "2023-05-31"), ("2024-05-24", "2024-05-31"), ("2025-05-26", "2025-06-03"), ("2026-05-26", "2026-06-02")):
    try: q, p, o, x = [base(k, B) for k in ("qf", "pe", "ope", "opx")]
    except Exception as e: print(B, "資料缺", repr(e)[:80]); continue
    p = p.set_index("證券代號"); t = pd.DataFrame({"sh": q.set_index("證券代號")["發行股數"].map(num), "px": p["收盤價"].map(num), "y": p["殖利率(%)"].map(num), "pe": p["本益比"].map(num)}).dropna(subset=["px", "sh"])
    o = o.set_index("股票代號"); x = x.set_index("代號")
    t2 = pd.DataFrame({"sh": x["發行股數"].map(num), "px": x["收盤"].map(num), "y": o["殖利率(%)"].map(num), "pe": o["本益比"].map(num)}).dropna(subset=["px", "sh"]); t = pd.concat([t, t2]); t = t[[len(c) == 4 and not c.startswith("00") for c in t.index]]
    t["cap"] = t.sh * t.px; t = t.nlargest(300, "cap"); b = near(B)
    t["v"] = [min(V[c].iloc[b-20:b+1].mean(), V[c].iloc[b-120:b+1].mean()) if c in V else 0 for c in t.index]
    mem = set(M[A]); new = A >= "2025"; n, hi, lo = (40, 20, 60) if new else (30, 15, 45)
    def cash(c, y, p):  # 扣掉股票股利；年配息且今年已除息者剔除
        f = f"{D}/div/{c}.json"
        if not os.path.exists(f): return y
        j = json.load(open(f)); yr = B[:4]; pd_ = [d for d, _ in j["div"] if d[:4] == yr]; last = [d for d, _ in j["div"] if d[:4] == str(int(yr) - 1)]
        if len(last) <= 1 and any(d <= B for d in pd_): return 0
        return y - sum((k - 1) * 10 / p * 100 for d, k in j["sp"] if d[:4] == yr and 1 < k < 1.5)
    t["y"] = [cash(c, y, p) for c, y, p in zip(t.index, t.y, t.px)]
    ok = t[(t.pe > 0) & np.array([bool(v > (6e7 if new and c in mem else 8e7)) for c, v in t.v.items()])].sort_values("y", ascending=False); rk = {c: i + 1 for i, c in enumerate(ok.index)}
    CAND |= {c for c in ok.index if rk[c] <= 85}
    sel = [c for c in ok.index if rk[c] <= hi] + [c for c in ok.index if hi < rk[c] <= lo and c in mem]
    sel = sel[:n] + [c for c in ok.index if rk[c] > hi and c not in mem][:max(0, n - len(sel))]
    e = [z for z in EV if z[0] == "00919" and z[1] == A][0]; act = {cd(s) for s in e[3]}; ad = {cd(s) for s in e[4]}; P = [c for c in sel if c not in mem]; Q = [c for c in mem if c not in sel]
    a = near(A); w = a + e[2]; f = lambda L, j: np.nanmean([seg(c, near(B), j, True) for c in L if c in R], axis=0) * 100 if L else [np.nan]*2
    print(f"{B} 預測新增{len(P)} 猜中{len(set(P)&act)}/{len(act)}；預測刪除{len(Q)} 猜中{len(set(Q)&ad)}/{len(ad)}")
    print("   實際新增的名次:", sorted((rk.get(c, 999), c) for c in act)); print("   猜錯:", [(c, rk[c], ok.y[c]) for c in P if c not in act])
    for c in P:
        if c in R: HM["中" if c in act else "錯"].append(seg(c, near(B), a, True))
    for nm, L in (("整份預測", P), ("完美名單", list(act))): r1, r2 = f(L, a), f(L, w); print(f"   {nm}: 到公布 原始{r1[0]:+.2f}% 超額{r1[1]:+.2f}% | 到換完 原始{r2[0]:+.2f}% 超額{r2[1]:+.2f}%")
for k, v in HM.items(): v = np.array(v) * 100; print("規則重算合計 猜" + k, len(v), "檔 到公布 原始均值%+.2f%% 超額均值%+.2f%% 中位%+.2f%%" % (*np.nanmean(v, 0), np.nanmedian(v[:, 1])))
json.dump(sorted(CAND), open(D + "/cand.json", "w")); print("候選", len(CAND))
