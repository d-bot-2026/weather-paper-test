import requests,re,json,time
H={"User-Agent":"Mozilla/5.0"}
T="https://www.twse.com.tw/";O="https://www.tpex.org.tw/"
def show(u):
    try:
        r=requests.get(u,headers=H,timeout=20);print("\n##",u,r.status_code,len(r.text))
        try:j=r.json()
        except Exception:print(r.text[:200]);return
        print("keys",list(j)[:15],j.get("stat"),j.get("total"))
        for t in [j]+(j.get("tables") or []):
            if t.get("data"):print(t.get("title"),t.get("fields"),t.get("groups"),len(t["data"]),"\n",t["data"][0],"\n",t["data"][-1])
    except Exception as e:print("ERR",u,e)
    time.sleep(3)
def page(u,pat):
    try:
        r=requests.get(u,headers=H,timeout=20);print("\n##",u,r.status_code,len(r.text))
        print(sorted(set(re.findall(pat,r.text)))[:80])
        for m in re.finditer(r"停券",r.text):print(r.text[max(0,m.start()-150):m.end()+60].replace("\n"," "))
    except Exception as e:print("ERR",u,e)
    time.sleep(3)
page(T+"zh/trading/margin/bfi84u-history.html",r'(?:action|data-api|src)="[^"]+"')
for p in("BFI84U2","BFI84U"):
    show(T+f"rwd/zh/marginTrading/{p}?startDate=20180101&endDate=20181231&response=json")
show(T+"rwd/zh/marginTrading/MI_MARGN?date=20180302&selectType=ALL&response=json")
show(T+"rwd/zh/afterTrading/MI_INDEX?date=20180302&type=ALLBUT0999&response=json")
show(T+"rwd/zh/exRight/TWT49U?startDate=20180101&endDate=20181231&response=json")
show(O+"www/zh-tw/afterTrading/dailyQuotes?date=2018/03/02&id=&response=json")
show(O+"www/zh-tw/afterTrading/otc?date=2018/03/02&type=EW&response=json")
show(O+"www/zh-tw/margin/balance?date=2018/03/02&id=&response=json")
show(O+"www/zh-tw/bulletin/exDailyQ?startDate=2018/01/01&endDate=2018/12/31&response=json")
for n in("term","termHistory","suspend","suspendHistory","stopHistory","halt"):
    show(O+f"www/zh-tw/margin/{n}?startDate=2018/01/01&endDate=2018/12/31&response=json")
page(O+"zh-tw/mainboard/trading/margin-trading/transactions.html",r'(?:href|action|data-api)="[^"]*margin[^"]*"')
