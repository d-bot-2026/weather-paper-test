import requests,time
H={"User-Agent":"Mozilla/5.0"}
T="https://www.twse.com.tw/";O="https://www.tpex.org.tw/"
def show(u):
    try:
        r=requests.get(u,headers=H,timeout=30);print("\n##",u,r.status_code,len(r.text))
        try:j=r.json()
        except Exception:print(r.text[:200]);return
        print("keys",list(j)[:15],j.get("stat"),j.get("total"))
        for t in [j]+(j.get("tables") or []):
            if t.get("data"):print(t.get("title"),t.get("fields"),len(t["data"]),"\n",t["data"][0],"\n",t["data"][-1])
    except Exception as e:print("ERR",u,e)
    time.sleep(3)
for a,b in(("20150101","20151231"),("20190101","20191231"),("20260701","20261222")):
    show(T+f"rwd/zh/announcement/punish?startDate={a}&endDate={b}&response=json")
    f=lambda s:f"{s[:4]}/{s[4:6]}/{s[6:]}"
    show(O+f"www/zh-tw/bulletin/disposal?startDate={f(a)}&endDate={f(b)}&response=json")
show(T+"rwd/zh/afterTrading/MI_INDEX?date=20190301&type=ALLBUT0999&response=json")
show(T+"rwd/zh/exRight/TWT49U?startDate=20190101&endDate=20191231&response=json")
show(T+"rwd/zh/reducation/TWTAUU?startDate=20190101&endDate=20191231&response=json")
show(T+"rwd/zh/TAIEX/MFI94U?date=20190301&response=json")
show(O+"www/zh-tw/afterTrading/dailyQuotes?date=2019/03/04&id=&response=json")
show(O+"www/zh-tw/afterTrading/otc?date=2019/03/04&type=EW&response=json")
show(O+"www/zh-tw/bulletin/exDailyQ?startDate=2019/01/01&endDate=2019/12/31&response=json")
show(O+"www/zh-tw/bulletin/revivt?startDate=2019/01/01&endDate=2019/12/31&response=json")
