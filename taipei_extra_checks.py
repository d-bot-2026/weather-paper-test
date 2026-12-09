import sys; sys.path.insert(0,'.')
from taipei_analyze import *
met=load_metar(); mk=load_markets()
tr=pd.read_csv(f"{D}/trades.csv",dtype={"token_id":str}).merge(mk[["condition_id","bucket","hi","date"]].rename(columns={"date":"d2"}),on="condition_id")
tr["t"]=pd.to_datetime(tr["timestamp"],unit="s",utc=True)
tr["yes_px"]=np.where(tr["outcome"].str.lower()=="yes",tr["price"],1-tr["price"])
rows=[]
for d,g in met.groupby("date"):
    g=g.assign(x=g["tc"].cummax())
    for b,hi in mk[mk.date==d][["bucket","hi"]].values:
        f=g[g["x"]>hi]
        if f.empty: continue
        rows.append((d,b,f["t_utc"].iloc[0]))
dead=pd.DataFrame(rows,columns=["d2","bucket","t_dead"])
x=tr.merge(dead,on=["d2","bucket"])
x["lag_min"]=(x["t"]-x["t_dead"]).dt.total_seconds()/60
x=x[(x.lag_min>0)&(x.yes_px>0.015)]
x["prof"]=x["size"]*x["yes_px"]
print(len(x), x.prof.sum())
print(x.groupby(pd.cut(x.lag_min,[0,10,20,30,60,120,240,600,3000]),observed=True).agg(n=("prof","size"),usd=("prof","sum"),px=("yes_px","median")))
print(x.groupby("d2").prof.sum().sort_values().tail(10))
print(x.groupby(pd.cut(x.yes_px,[0.015,0.05,0.2,0.5,0.9,1]),observed=True).agg(n=("prof","size"),usd=("prof","sum")))
print(x.groupby("side").prof.sum())
x["month"]=x.d2.str[:7]; print(x.groupby("month").prof.sum())
y=x[x.d2!="2026-05-04"]
print("excl 5/4 total",y.prof.sum())
for lo in (0,15,60):
    z=y[y.lag_min>lo]; print("lag>",lo, z.groupby("month").prof.sum().round(0).to_dict())

# ---- longshot ----
mk=mk[mk.date!="2026-05-04"]
rows=[]
for d in sorted(mk.date.unique()):
    sub=mk[mk.date==d]
    if sub.won.sum()!=1: continue
    for name,(off,h) in {"D-1 20":(-1,20),"D 08":(0,8),"D 12":(0,12)}.items():
        t=snap_time(d,off,h)
        for _,r in sub.iterrows():
            rows.append((d,name,r.bucket,r.won,px.at(d,r.bucket,t)))
c=pd.DataFrame(rows,columns=["date","snap","bucket","won","p"]).dropna()
c["month"]=c.date.str[:7]
for slip in (0.0,0.01,0.02):
  for snap in ["D-1 20","D 08","D 12"]:
    for lo,hi in [(0.02,0.05),(0.05,0.10),(0.02,0.10),(0.10,0.20)]:
        z=c[(c.snap==snap)&(c.p>lo)&(c.p<=hi)]
        q=1-z.p  # NO price
        pnl=(1-z.won)-(q+slip+FEE*q*(1-q))
        print(f"slip{slip} {snap} YES {lo}-{hi}: n={len(z)} 每股 {pnl.mean():+.4f} 報酬 {pnl.sum()/ (q+slip).sum():+.2%} 總 {pnl.sum():+.1f} 損失筆 {int(z.won.sum())}")
z=c[(c.snap=="D-1 20")&(c.p>0.02)&(c.p<=0.10)]
q=1-z.p; z=z.assign(pnl=(1-z.won)-(q+0.01+FEE*q*(1-q)))
print(z.groupby("month").agg(n=("pnl","size"),pnl=("pnl","sum"),lose=("won","sum")))
