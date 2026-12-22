"""抓 2016~2026 處置公告、除權息與減資參考價。用法: fetch.py twse|otc；日線共用 short_cover/fetch.py 的輸出。"""
import sys,json,time,datetime as dt,requests,pathlib
mk=sys.argv[1];OUT=pathlib.Path(__file__).parent/"data";OUT.mkdir(exist_ok=True)
S=requests.Session();S.headers["User-Agent"]="Mozilla/5.0"
T="https://www.twse.com.tw/rwd/zh/";O="https://www.tpex.org.tw/www/zh-tw/"
def get(u):
    for t in range(8):
        try:
            j=S.get(u,timeout=30).json();time.sleep(2.5);return j
        except Exception as e:print("retry",u,type(e).__name__,flush=True);time.sleep(4+4*t)
    print("FAILED",u);return None
res={"punish":[],"red":[],"ex":[]}
def add(k,j,u):
    n=0
    for t in ([j]+(j.get("tables") or [])) if j else []:
        if t.get("data"):res[k].append({"fields":t["fields"],"data":t["data"]});n+=len(t["data"])
    print(k,u[-70:],n,flush=True)
for y in range(2016,2027):
    for a,b in(("01-01","06-30"),("07-01","12-31")):
        a,b=f"{y}-{a}",min(f"{y}-{b}",str(dt.date.today()))
        if a>b:continue
        if mk=="twse":
            p=f"?startDate={a.replace('-','')}&endDate={b.replace('-','')}&response=json"
            L=[("punish",T+"announcement/punish"+p),("red",T+"reducation/TWTAUU"+p),("ex",T+"exRight/TWT49U"+p)]
        else:
            p=f"?startDate={a.replace('-','/')}&endDate={b.replace('-','/')}&response=json"
            L=[("punish",O+"bulletin/disposal"+p),("red",O+"bulletin/revivt"+p),("ex",O+"bulletin/exDailyQ"+p)]
        for k,u in L:add(k,get(u),u)
json.dump(res,open(OUT/f"{mk}.json","w"),ensure_ascii=False)
