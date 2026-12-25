import json,datetime
from pricewatch import fetch
from stockwatch import HEADERS,IST
for sym in ("RELIANCE.NS","WIPRO.NS"):
    r=json.loads(fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1y&interval=1d",HEADERS))["chart"]["result"][0]
    c=r["indicators"]["quote"][0]["close"]
    print("PROBE",sym,[(str(datetime.datetime.fromtimestamp(t,IST)),x) for t,x in list(zip(r["timestamp"],c))[-4:]])
    m=r["meta"];print("PROBE meta",m.get("regularMarketPrice"),datetime.datetime.fromtimestamp(m["regularMarketTime"],IST))
