"""Refresh the prices in alerts.csv, companies.csv and shortlisted.csv from Yahoo Finance, then rebuild index.html.
To add or remove a company, edit its line in the CSV: only the company and symbol columns need filling in.
If any price cannot be read, or is older than the saved one, nothing is changed, so the page never mixes old and new prices."""
from __future__ import annotations

import csv
import json
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

import build_report
from pricewatch import fetch
from stockwatch import HEADERS, IST

ROOT = Path(__file__).parent
FILES = ["alerts.csv", "companies.csv", "shortlisted.csv"]
RETRY_WAIT = 20  # seconds
PAUSE = 1        # seconds between stocks


def parse_closes(body: str) -> list[tuple[str, float]]:
    """[('2026-12-23', 1235.0), ...], oldest first"""
    result = json.loads(body)["chart"]["result"][0]
    closes = result["indicators"]["quote"][0]["close"]
    rows = [(f"{datetime.fromtimestamp(t, IST):%Y-%m-%d}", c)
            for t, c in zip(result["timestamp"], closes) if c is not None]
    # Yahoo sometimes leaves the latest day out of the list for a few hours, but still gives its price here.
    meta = result.get("meta", {})
    if rows and meta.get("regularMarketTime") and meta.get("regularMarketPrice"):
        day = f"{datetime.fromtimestamp(meta['regularMarketTime'], IST):%Y-%m-%d}"
        if day > rows[-1][0]:
            rows.append((day, float(meta["regularMarketPrice"])))
    return rows


def get_closes(symbol: str) -> list[tuple[str, float]]:
    error = None
    for attempt, host in enumerate(("query1", "query2", "query1")):
        if attempt:
            time.sleep(RETRY_WAIT)
        try:
            closes = parse_closes(fetch(f"https://{host}.finance.yahoo.com/v8/finance/chart/"
                                        f"{urllib.parse.quote(symbol)}?range=1y&interval=1d", HEADERS))
            if closes:
                return closes
            error = "no prices returned"
        except Exception as e:  # noqa: BLE001
            error = e
    raise RuntimeError(f"{symbol}: could not get prices: {error}")


def last_six_months(day: str) -> list[str]:
    year, month = int(day[:4]), int(day[5:7])
    n = year * 12 + month - 1
    return [f"{k // 12}-{k % 12 + 1:02d}" for k in range(n - 5, n + 1)]


def make_row(company: str, symbol: str, closes: list[tuple[str, float]], months: list[str]) -> dict:
    day, price = closes[-1]
    row = {"company": company, "symbol": symbol, "price_now": f"{price:.2f}", "price_date": day}
    by_month = {m: [c for d, c in closes if d.startswith(m)] for m in months}
    every = [c for values in by_month.values() for c in values]
    row["six_month_low"], row["six_month_high"] = f"{min(every):.0f}", f"{max(every):.0f}"
    for m, values in by_month.items():  # blank if the stock did not trade that month
        row[m + "_low"] = f"{min(values):.0f}" if values else ""
        row[m + "_high"] = f"{max(values):.0f}" if values else ""
    return row


def main() -> int:
    lists = {name: build_report.read(name) for name in FILES}
    symbols = list(dict.fromkeys(r["symbol"] for rows in lists.values() for r in rows))
    closes = {}
    for symbol in symbols:
        try:
            closes[symbol] = get_closes(symbol)
        except RuntimeError as e:
            print(f"  ! {e}\nNothing was changed.", file=sys.stderr)
            return 1
        print(f"  {symbol}: Rs {closes[symbol][-1][1]:,.2f} on {closes[symbol][-1][0]}")
        time.sleep(PAUSE)
    older = [r["symbol"] for rows in lists.values() for r in rows
             if r.get("price_date") and closes[r["symbol"]][-1][0] < r["price_date"]]
    if older:
        print(f"  ! Older prices than the saved ones for {', '.join(dict.fromkeys(older))}. Nothing was changed.")
        return 0
    months = last_six_months(max(c[-1][0] for c in closes.values()))
    for name, rows in lists.items():
        new = [make_row(r["company"], r["symbol"], closes[r["symbol"]], months) for r in rows]
        with open(ROOT / name, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(new[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(new)
    build_report.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
