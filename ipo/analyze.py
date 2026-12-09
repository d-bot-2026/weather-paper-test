import json, re, datetime as dt, statistics as st, collections, sys
D = "ipo/data/"
def roc(s):
    m = re.match(r"(\d+)/(\d+)/(\d+)", s.strip()); y = int(m[1]) + 1911
    return dt.date(y, int(m[2]), int(m[3]))
def num(s):
    try: return float(str(s).replace(",", ""))
    except ValueError: return None
RAW = json.load(open(D + "raw_prices.json"))
def raw_bars(typ, code, d0):
    mk = "otc" if "櫃" in typ else "twse"; m1 = d0.replace(day=1); m2 = (m1 + dt.timedelta(days=32)).replace(day=1)
    bars = []
    for m in (m1, m2):
        c = RAW.get(f"{mk}|{code}|{m}")
        if not c or not c["fields"]: continue
        f = c["fields"]; io = next(i for i, x in enumerate(f) if "開盤" in x); ic = next(i for i, x in enumerate(f) if "收盤" in x)
        for row in c["data"]:
            o, cl = num(row[io]), num(row[ic])
            if o and cl: bars.append([str(roc(row[0].replace(" ", "").replace("＊", ""))), o, cl])
    return sorted(bars)
recs = []; bad = []
for y in range(2020, 2027):
    for r in json.load(open(f"{D}publicForm_{y}.json"))["data"]:
        typ = r[4]
        if "公債" in typ or r[17].strip(): continue
        rate, price, sh = num(r[16]), num(r[10]) or num(r[9]), num(r[13])
        if not rate or not price or not sh: continue
        d0 = roc(r[11]); allb = raw_bars(typ, r[3].strip(), d0)
        bars = [b for b in allb if b[0] >= str(d0)]
        pre = [b for b in allb if b[0] < str(d0)]
        if len(bars) < 5: continue
        ipo = "初上" in typ or "轉列" in typ
        recs.append(dict(code=r[3], name=r[2], typ="IPO" if ipo else "增資", draw=roc(r[1]), d0=d0, rate=rate/100,
                         px=price, sh=sh, n=num(r[15]), open1=bars[0][1], close1=bars[0][2], close5=bars[4][2],
                         pre=pre[-1][2] if pre else None))
def pnl(sell, px, sh):  # 中籤後賣出淨利（含郵寄工本費50、手續費0.1425%、證交稅0.3%）
    return (sell - px) * sh - 50 - max(20, sell * sh * 0.001425) - sell * sh * 0.003
out = []
pr = lambda *a: out.append(" ".join(str(x) for x in a))
for k in ["open1", "close1", "close5"]:
    for r in recs: r["ev_" + k] = r["rate"] * pnl(r[k], r["px"], r["sh"]) - 20
pr(f"樣本 {len(recs)} 檔（2020-01 ~ 2026-12，排除公債、取消抽籤、無股價）")
for grp in ["全部", "IPO", "增資"]:
    R = [r for r in recs if grp == "全部" or r["typ"] == grp]
    pr(f"\n== {grp}（{len(R)} 檔）")
    for k, lab in [("open1", "首日開盤賣"), ("close1", "首日收盤賣"), ("close5", "第5日收盤賣")]:
        g = [r[k] / r["px"] - 1 for r in R]; ev = [r["ev_" + k] for r in R]
        pr(f"{lab}: 溢價中位 {st.median(g):+.1%} 平均 {st.mean(g):+.1%} 虧損比例 {sum(x<0 for x in g)/len(g):.0%}"
           f" | 每次申購期望值 平均 {st.mean(ev):+.0f} 中位 {st.median(ev):+.0f} 元 | 合計 {sum(ev):+,.0f}")
    pr(f"中籤率 中位 {st.median(r['rate'] for r in R):.2%} 平均 {st.mean(r['rate'] for r in R):.2%}")
pr("\n== 每年（全部申購、首日開盤賣）")
by = collections.defaultdict(list)
for r in recs: by[r["draw"].year].append(r)
for y in sorted(by):
    R = by[y]; ev = sum(r["ev_open1"] for r in R); wins = sum(r["rate"] for r in R)
    pr(f"{y}: {len(R)} 檔, 期望值合計 {ev:+,.0f} 元, 期望中籤 {wins:.1f} 次, 申購費 {20*len(R):,} 元")
pr("\n== 只申購『期望值>0』的事前篩選：用撥券前一日收盤估溢價（增資可事前看市價；IPO 用的是無資料）")
for y in sorted(by):
    R = [r for r in by[y] if r["typ"] == "增資" and r["pre"] and r["rate"] * pnl(r["pre"], r["px"], r["sh"]) - 20 > 0]
    pr(f"{y} 增資篩選後 {len(R)} 檔, 期望值合計 {sum(r['ev_open1'] for r in R):+,.0f}")
pr("\n== 期望值最大的 10 檔（首日開盤賣）")
for r in sorted(recs, key=lambda r: -r["ev_open1"])[:10]:
    pr(f"{r['draw']} {r['name']} {r['typ']} 承銷 {r['px']} 開盤 {r['open1']} 中籤率 {r['rate']:.2%} 中籤賺 {pnl(r['open1'],r['px'],r['sh']):,.0f} EV {r['ev_open1']:+,.0f}")
pr("\n== 扣掉前 10 大後，全部申購每年平均期望值")
top = set(id(r) for r in sorted(recs, key=lambda r: -r["ev_open1"])[:10])
yrs = len(by) - 1 + (dt.date.today().timetuple().tm_yday / 365)
pr(f"含全部 {sum(r['ev_open1'] for r in recs)/yrs:+,.0f} 元/年；扣前10 {sum(r['ev_open1'] for r in recs if id(r) not in top)/yrs:+,.0f} 元/年")
# 資金需求：抽籤前一日扣款到抽籤次日退款，同時佔用最大金額
occ = collections.defaultdict(float)
for r in recs:
    for i in range(-2, 2): occ[r["draw"] + dt.timedelta(days=i)] += r["px"] * r["sh"]
v = sorted(occ.values()); pr(f"\n資金佔用（全部申購）: 中位 {st.median(v):,.0f} 元, 95百分位 {v[int(len(v)*.95)]:,.0f}, 最大 {v[-1]:,.0f}")
open("ipo/report.txt", "w").write("\n".join(out)); print("\n".join(out))

import random
random.seed(1)
pr("\n== 一人一年實際結果分布（蒙地卡羅 2萬次，全部申購、首日開盤賣，2021~2026 各年）")
for y in sorted(by):
    if y < 2021: continue
    sims = []
    for _ in range(20000):
        t = 0
        for r in by[y]:
            t -= 20
            if random.random() < r["rate"]: t += pnl(r["open1"], r["px"], r["sh"])
        sims.append(t)
    sims.sort(); q = lambda p: sims[int(p*len(sims))]
    pr(f"{y}: 中位 {q(.5):+,.0f}  P10 {q(.1):+,.0f}  P90 {q(.9):+,.0f}  虧損機率 {sum(x<0 for x in sims)/len(sims):.0%}")
open("ipo/report.txt", "w").write("\n".join(out)); print("\n".join(out[-8:]))
pr("\n== 資金上限：單筆申購金額 ≤ X 才申購（首日開盤賣，2021~2026 平均每年）")
for cap in [100000, 200000, 500000, 10**9]:
    R = [r for r in recs if r["px"] * r["sh"] <= cap and r["draw"].year >= 2021]
    pr(f"≤{cap:,}: {len(R)/6:.0f} 檔/年, 期望值 {sum(r['ev_open1'] for r in R)/6:+,.0f} 元/年")
open("ipo/report.txt", "w").write("\n".join(out)); print("\n".join(out[-5:]))
