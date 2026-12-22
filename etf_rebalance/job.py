"""探測資料來源是否可用。"""
import requests
H = {"User-Agent": "Mozilla/5.0"}
U = [
 "https://www.taiwanindex.com.tw/news", "https://taiwanindex.com.tw/announcements", "https://www.taiwanindex.com.tw/sitemap.xml", "https://www.taiwanindex.com.tw/",
 "https://api.cnyes.com/media/api/v1/search?q=ETF成分股調整&limit=20&page=1",
 "https://ess.api.cnyes.com/ess/api/v1/news/keyword?q=ETF成分股調整&limit=20&page=1",
 "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20240603&type=ALLBUT0999&response=json",
 "https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date=20240603&selectType=ALL&response=json",
 "https://www.twse.com.tw/rwd/zh/fund/T86?date=20240603&selectType=ALLBUT0999&response=json",
 "https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20240601&endDate=20240630&response=json",
 "https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date=2024/06/03&type=EW&response=json",
 "https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date=2024/06/03&response=json",
 "https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date=2024/06/03&response=json",
 "https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate=2024/06/01&endDate=2024/06/30&response=json",
 "https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockDividend&data_id=2330&start_date=2023-01-01",
 "https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockPrice&data_id=2330&start_date=2024-06-01&end_date=2024-06-10",
]
for u in U:
    try:
        r = requests.get(u, headers=H, timeout=25)
        print("\n###", u, r.status_code, len(r.text)); print(r.text[:1500])
    except Exception as e: print("\n###", u, "ERR", repr(e)[:200])
