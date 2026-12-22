"""蒐集歷次換股新聞（鉅亨關鍵字搜尋＋內文）與臺灣指數公司公告頁結構。"""
import json, os, re, time, html, requests
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); H = {"User-Agent": "Mozilla/5.0"}
r = requests.get("https://www.taiwanindex.com.tw/news", headers=H, timeout=30).text
print("TIP links:", sorted(set(re.findall(r'href="(/[^"]*)"', r)))[:120])
print("TIP api:", sorted(set(re.findall(r'https?:[^"\'\s<>]{5,120}', r)))[:80])
print("TIP js:", re.findall(r'src="([^"]+\.js)"', r))
i = r.find("window.__NUXT__"); print("NUXT", r[i:i+6000])
for js in re.findall(r'src="([^"]+\.js)"', r):
    u = js if js.startswith("http") else "https://www.taiwanindex.com.tw" + js
    try: t = requests.get(u, headers=H, timeout=30).text
    except Exception as e: print(u, e); continue
    print("JS", u, len(t), sorted(set(re.findall(r'["\'`](/?(?:api|v1)/[^"\'`\s]{2,90})', t)))[:60])
Q = ["ETF成分股調整", "高股息ETF 換股", "00919 成分股", "00919 換股", "00878 成分股", "00878 換股", "0056 成分股", "0056 換股", "00713 成分股", "00929 成分股", "00929 換股", "00940 成分股", "00940 換股", "00915 成分股", "00918 成分股", "00939 成分股", "00900 成分股", "00934 成分股", "00936 成分股", "00944 成分股", "00946 成分股", "00713 換股", "00915 換股", "00918 換股", "00939 換股", "00900 換股", "00934 換股", "00936 換股", "00944 換股", "00946 換股", "高股息指數 成分股 定期審核", "臺灣指數公司 定期審核", "換股 小摩", "ETF 換股 預測"]
L = {}
def search(q):
    out = []
    for p in range(1, 16):
        try: j = requests.get("https://ess.api.cnyes.com/ess/api/v1/news/keyword", params={"q": q, "limit": 20, "page": p}, headers=H, timeout=30).json()["data"]["items"]
        except Exception as e: print(q, p, repr(e)[:100]); break
        if not j: break
        out += j; time.sleep(.2)
    print(q, len(out)); return out
with ThreadPoolExecutor(6) as ex:
    for o in ex.map(search, Q):
        for a in o: L[a["newsId"]] = (a["publishAt"], re.sub("<.*?>", "", a["title"]))
K = re.compile("成分股|成份股|換股|審核|納入|剔除|刪除|入列")
S = [k for k, v in L.items() if K.search(v[1])]; print("articles", len(L), "kept", len(S))
def body(k):
    for t in range(3):
        try:
            h = requests.get(f"https://news.cnyes.com/news/id/{k}", headers=H, timeout=30).text
            m = re.search(r'<main.*?</main>', h, re.S) or re.search(r'<article.*?</article>', h, re.S)
            x = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style).*?</\1>", "", m[0] if m else h, flags=re.S)))
            return {"id": k, "t": L[k][0], "title": L[k][1], "text": re.sub(r"\s+", " ", x)[:6000]}
        except Exception as e: time.sleep(2)
with ThreadPoolExecutor(6) as ex: R = [x for x in ex.map(body, S) if x]
R.sort(key=lambda x: x["t"]); json.dump(R, open(f"{D}/news.json", "w"), ensure_ascii=False, indent=0); print("saved", len(R))
