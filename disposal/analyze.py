"""依 PREREG.md 檢定處置股出關。用法: analyze.py <日線parquet資料夾>"""
import sys,re,json,glob,pathlib,numpy as np,pandas as pd
PX=pathlib.Path(sys.argv[1]);D=pathlib.Path(__file__).parent/"data";COST=.00885
CN=dict(zip("一二三四五六七八九",range(1,10)))
def cn(s):
    if s.isdigit():return int(s)
    if "十" in s:
        a,b=s.split("十");return (CN[a] if a else 1)*10+(CN[b] if b else 0)
    return CN.get(s)
def roc(s):
    s=str(s).strip();m=re.findall(r"\d+",s)
    if len(m)==1:m=[s[:-4],s[-4:-2],s[-2:]]
    return f"{int(m[0])+1911}-{int(m[1]):02d}-{int(m[2]):02d}"
def num(s):
    try:return float(str(s).replace(",",""))
    except ValueError:return np.nan
def col(f,*k):return next(i for i,x in enumerate(f) if any(y in x for y in k))
def tick(p):return np.select([p<10,p<50,p<100,p<500,p<1000],[.01,.05,.1,.5,1.],5.)
def lim(ref):
    u=ref*1.1;d=ref*.9
    return np.floor(u/tick(u)+1e-6)*tick(u),np.ceil(d/tick(d)-1e-6)*tick(d)
px=[];ov={};ev=[]
for mk in [k for k in("twse","otc") if (D/f"{k}.json").exists() and glob.glob(str(PX/f"px_{k}_*.parquet"))]:
    a=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(PX/f"px_{mk}_*.parquet")))]).assign(mk=mk)
    for k in("date","code"):a[k]=a[k].astype(str)
    px.append(a);j=json.load(open(D/f"{mk}.json"))
    for k in("ex","red"):
        for t in j[k]:
            f=t["fields"];c=col(f,"代號");r=col(f,"除權息參考價","恢復買賣參考價","開始日參考價")
            for x in t["data"]:ov[(roc(x[0]),str(x[c]).strip())]=num(x[r])
    for t in j["punish"]:
        f=t["fields"];ic,ip,iq,it,ir=col(f,"證券代號"),col(f,"起迄","起訖"),col(f,"累計"),col(f,"處置內容"),col(f,"處置條件","處置原因")
        for x in t["data"]:
            c=str(x[ic]).strip()
            if not re.fullmatch(r"[1-9]\d{3}",c):continue
            p=re.split("[~～]",x[ip]);txt=x[it]
            n=re.search(r"([一二三四五六七八九十]+|\d+)\s*個營業日[，(（﹝〔]",txt);iv=re.search(r"約每([一二三四五六七八九十]+|\d+)\s*分鐘",txt)
            ev.append((mk,c,roc(p[0]),roc(p[1]),cn(n[1]) if n else None,cn(iv[1]) if iv else None,int(num(x[iq]) or 1),x[ir]))
px=pd.concat(px).drop_duplicates(["date","code"]).sort_values(["code","date"]).reset_index(drop=True)
for k in("o","h","l","c","chg","nref"):px[k]=px[k].astype(float).round(2)
g=px.groupby("code")
o=np.array([ov.get(k,np.nan) for k in zip(px.date,px.code)])
last=g.c.transform(lambda s:s.ffill().shift())
ref=pd.Series(o).fillna((px.c-px.chg).round(2)).fillna(g.nref.shift()).fillna(last)
px["ref"]=ref.where(ref>0)
px["r"]=(px.c/px.ref-1);px["adjC"]=(1+px.r.fillna(0)).groupby(px.code).cumprod()
px["adjO"]=g.adjC.shift().fillna(1)*px.o/px.ref
px["lu"],px["ld"]=lim(px.ref);e=1e-6
ok=px.r.abs()<.11
m=px[ok].assign(co=px.o/px.ref-1,oc=px.c/px.o-1).groupby("date")[["r","co","oc"]].mean()
days=sorted(px.date.unique());pos={d:i for i,d in enumerate(days)}
C=np.concatenate([[1],(1+m.r.reindex(days).fillna(0)).cumprod().values]);mc=C[1:];mo=C[:-1]*(1+m.co.reindex(days).fillna(0).values)
print("日線",len(px),"檔數",px.code.nunique(),"交易日",len(days),days[0],days[-1],"| |r|>11% 比例",round((~ok&px.r.notna()).mean(),5))
E=pd.DataFrame(ev,columns="mk code s e n iv cum why".split()).drop_duplicates(["code","s","e"])
E=E[(E.e<=days[-1])&(E.s>=days[0])].copy()
def tend(r):
    i=np.searchsorted(days,r.s);j=np.searchsorted(days,r.e,side="right")-1
    return max(j,i+int(r.n)-1) if r.n==r.n and r.n else j
E["si"]=[int(np.searchsorted(days,s)) for s in E.s];E["ti"]=[tend(r) for r in E.itertuples()]
print("處置公告",len(E),"順延修正",(E.ti!=[np.searchsorted(days,x,side='right')-1 for x in E.e]).sum(),"天數未解析",E.n.isna().sum())
E=E.sort_values(["code","si"]);out=[]
for c,x in E.groupby("code"):
    cur=None
    for r in x.itertuples():
        if cur and r.si<=cur["ti"]+1:cur.update(ti=max(cur["ti"],r.ti),iv=r.iv,cum=max(cur["cum"],r.cum),k=cur["k"]+1)
        else:
            cur=dict(mk=r.mk,code=c,si=r.si,ti=r.ti,iv=r.iv,cum=r.cum,why=r.why,k=1);out.append(cur)
X=pd.DataFrame(out);X=X[X.ti+1<len(days)]
P={c:x.set_index("date") for c,x in px[px.code.isin(set(X.code))].groupby("code")}
SK={}
def skip(k):SK[k]=SK.get(k,0)+1
def trade(p,i,wi,j,wj,name):
    """wi/wj: 'o' 或 'c'；回傳 毛報酬, 市場同期"""
    d=days[i]
    if d not in p.index:skip(name+" 進場日無資料");return None
    q=p.loc[d];pr=q.o if wi=="o" else q.c
    if not pr>0:skip(name+" 進場無成交");return None
    if pr>=q.lu-e:skip(name+" 漲停買不到");return None
    a=q.adjO if wi=="o" else q.adjC;b=mo[i] if wi=="o" else mc[i];w=wj
    while j<len(days):
        if days[j] in p.index:
            z=p.loc[days[j]];s=z.o if w=="o" else z.c
            if s>0 and not s<=z.ld+e:return (z.adjO if w=="o" else z.adjC)/a-1,(mo[j] if w=="o" else mc[j])/b-1
        j+=1;w="o"
    skip(name+" 無法出場");return None
rows=[];prof=[]
for r in X.itertuples():
    p=P.get(r.code)
    if p is None:skip("無日線");continue
    T=r.ti;z=dict(r._asdict());z.pop("Index");z["date"]=days[T+1]
    for nm,a in(("H1",(T-3,"c",T+1,"o")),("H2",(T,"c",T+1,"o")),("H3",(T+1,"o",T+5,"c"))):
        if nm=="H3" and T+5>=len(days):continue
        t=trade(p,*a,nm)
        if t:z[nm],z[nm+"m"]=t
    pre=p.adjC.reindex(days[max(0,r.si-11):r.si]).dropna();z["pre"]=pre.iloc[-1]/pre.iloc[0]-1 if len(pre)>1 else np.nan
    tv=(p.c*p.vol).reindex(days[max(r.si,T-4):T+1]);z["tv"]=tv.fillna(0).mean()
    for k in range(-9,11):
        if 0<=T+k<len(days) and days[T+k] in p.index:prof.append((k,days[T+1],p.r[days[T+k]]-m.r[days[T+k]]))
    rows.append(z)
# 可執行版：T-3 收盤（H1）／T 收盤（H2）只用當時已生效的公告判斷 T，之後若再被處置仍照計畫 T+1 開盤出場
live=[]
for c,x in E.groupby("code"):
    p=P.get(c)
    if p is None:continue
    si=x.si.values;ti=x.ti.values
    for T in sorted(set(ti)):
        if T+1>=len(days):continue
        z=dict(code=c,date=days[T+1],T=T);w=x[x.ti==T].iloc[-1];z.update(iv=w.iv,cum=w["cum"],mk=w.mk,redis=bool(((si<=T+1)&(ti>T)).any()))
        for nm,a in(("H1",(T-3,"c",T+1,"o")),("H2",(T,"c",T+1,"o"))):
            if ti[si<=a[0]].max(initial=-1)!=T:continue
            t=trade(p,*a,"可執行"+nm)
            if t:z[nm],z[nm+"m"]=t
        z["tv"]=(p.c*p.vol).reindex(days[max(0,T-5):T-2]).fillna(0).mean()  # 只用到進場日為止
        live.append(z)
L=pd.DataFrame(live);L["H3"]=np.nan;L["H3m"]=np.nan
R=pd.DataFrame(rows);R.to_csv(D/"events.csv",index=False)
for q in(R,L):q["era"]=np.select([q.date<"2018",q.date<"2023",q.date<"2026-08-10"],["0:2016-17","1:探索2018-22","2:驗證2023-26/8"],"3:新制")
def st(x,by):
    x=x.dropna()
    if len(x)<5:return len(x),np.nan,np.nan,np.nan,np.nan
    mu=x.mean();u=(x-mu).groupby(by[x.index]).sum();G=len(u);se=np.sqrt((u**2).sum()*G/max(G-1,1))/len(x)
    return len(x),mu*100,x.median()*100,(x>0).mean()*100,mu/se
def show(t,df):
    for h in("H1","H2","H3"):
        if df[h].notna().sum()<5:continue
        a=st(df[h]-COST,df.date);b=st(df[h]-df[h+"m"],df.date);w=df[h].dropna()
        tr=w[(w>w.quantile(.01))&(w<w.quantile(.99))].mean()*100 if len(w)>50 else np.nan
        print(f"{t:<22}{h} n={a[0]:<5} 淨均{a[1]:6.2f}% 淨中位{a[2]:6.2f}% 勝率{a[3]:4.0f}% t={a[4]:5.2f} | 超額(未扣成本){b[1]:6.2f}% 中位{b[2]:6.2f}% t={b[4]:5.2f} | 毛均去極端{tr:5.2f}%")
print("出關事件",len(R),R.era.value_counts().sort_index().to_dict());print("剔除",dict(sorted(SK.items())))
print("\n== 主檢定");[show(k,x) for k,x in R.groupby("era")]
O=R[(R.date>="2018")&(R.date<"2026-08-10")]
print("\n== 可執行版（不偷看之後是否再處置）");[show(k,x) for k,x in L.groupby("era")]
V=L[(L.date>="2018")&(L.date<"2026-08-10")]
print("其中之後再被處置",int(V[V.H1.notna()].redis.sum()),"/",int(V.H1.notna().sum()))
for t,q in(("之後又處置",V.redis),("真正出關",~V.redis),("撮合5分",V.iv==5),("撮合20分以上",V.iv>=20),("上市",V.mk=="twse"),("上櫃",V.mk=="otc"),("日成交>500萬",V.tv>5e6),("日成交>5000萬",V.tv>5e7),("日成交<=500萬",V.tv<=5e6)):show("可執行/"+t,V[q])
print("年度");[show("可執行/"+k,x) for k,x in L.groupby(L.date.str[:4])]
for era,q in L[L.H1.notna()].groupby("era"):
    x=(q.H1-COST).sort_values();print("H1可執行",era,"分位1/5/25/75/95/99%",(x.quantile([.01,.05,.25,.75,.95,.99])*100).round(1).tolist(),"去掉最賺前1%%後均值%.2f%%"%(x[:-max(1,len(x)//100)].mean()*100))
L.to_csv(D/"events_live.csv",index=False)
print("\n== 資金模擬：每筆固定金額、日成交>500萬、成本同上；單位為「每筆金額」的倍數")
q=L[L.H1.notna()&(L.tv>5e6)&(L.date>="2018")].copy();q["net"]=q.H1-COST
for y,v in q.groupby(q.date.str[:4]):
    mth=v.groupby(v.date.str[:7]).net.sum();cc=pd.Series(np.zeros(len(days)))
    for t in v["T"]:cc.iloc[t-3:t+2]+=1
    print(y,"筆數",len(v),"年損益%.1f倍"%v.net.sum(),"虧損月 %d/%d"%((mth<0).sum(),len(mth)),"最差月%.1f倍"%mth.min(),"同時持有最多",int(cc.max()),"持有日平均%.1f"%cc[cc>0].mean())
eq=q.groupby("date").net.sum().cumsum();print("最大回撤%.1f倍"%(eq-eq.cummax()).min())
for era,v in L[L.tv>5e6].groupby("era"):show("流動性篩選/"+era,v)
for n,v in(("新制 "+m,L[L.date.str[:7]==m]) for m in("2026-08","2026-09","2026-10","2026-11","2026-12")):show(n,v)
print("\n== 出關後放空（T+1 開盤賣空、T+5 收盤回補，另扣借券費0.1%；僅限有融券餘額且開盤不低於平盤）")
for era,q in R.groupby("era"):
    ok2=[]
    for r in q.itertuples():
        p=P[r.code];d=r.date
        ok2.append(d in p.index and p.sbal[d]>0 and p.o[d]>=p.ref[d]-e)
    y=q[np.array(ok2)];a=st(-y.H3-COST-.001,y.date);print(era,"可空",a[0],"/",len(q),"淨均%.2f%% 中位%.2f%% 勝率%.0f%% t=%.2f"%a[1:],"最差5%%分位%.1f%%"%((-y.H3).quantile(.05)*100))
print("\n== 描述性分組(2018~2026/8)")
for t,s in(("第一次/單段",(O.cum<=1)&(O.k==1)),("再次處置",(O.cum>1)|(O.k>1)),("處置前10日漲",O.pre>0),("處置前10日跌",O.pre<0),("上市",O.mk=="twse"),("上櫃",O.mk=="otc"),("撮合5分",O.iv==5),("撮合20分以上",O.iv>=20),("日成交>500萬",O.tv>5e6),("日成交<=500萬",O.tv<=5e6)):show(t,O[s])
print("\n== 年度");[show(k,x) for k,x in R.groupby(R.date.str[:4])]
print("\n== 相對T的每日超額報酬(%)，2018~2026/8 與新制")
q=pd.DataFrame(prof,columns=["k","d","x"]);q=q[q.x.abs()<.3]
for n,y in(("舊制",q[(q.d>="2018")&(q.d<"2026-08-10")]),("新制",q[q.d>="2026-08-10"])):
    print(n," ".join(f"{k:+d}:{st(v.x,v.d)[1]:.2f}(t{st(v.x,v.d)[4]:.1f})" for k,v in y.groupby("k")))
print("\n日均成交額(萬) 四分位",(O.tv/1e4).quantile([.25,.5,.75]).round().tolist())
