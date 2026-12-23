import urllib.request, re, time
UA = "price-drop-cheks/1.0 (personal price alert; github.com/sajid-ideas)"
for name, url in [("yahoo", "https://query1.finance.yahoo.com/v8/finance/chart/RELIANCE.NS?range=1d&interval=5m"),
                  ("google", "https://www.google.com/finance/quote/RELIANCE:NSE")]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            b = r.read().decode("utf-8", "replace"); print("PROBE", name, r.status, r.geturl(), len(b))
        if name == "yahoo": print("PROBE", b[:900])
        for k in ("data-last-price", "Previous close", "data-last-normal-market-timestamp", '"RELIANCE"'):
            for m in list(re.finditer(re.escape(k), b))[:2]: print("PROBE", k, "::", b[max(0, m.start()-80):m.end()+260].replace("\n", " "))
    except Exception as e: print("PROBE", name, "ERR", e)
    time.sleep(2)
