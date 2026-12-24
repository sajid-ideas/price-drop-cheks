"""Stock price watcher. Reads stocks.csv, gets each price from Yahoo Finance and sends a
Telegram alert when a stock falls enough today or crosses a price you set. It only notifies; it never trades."""
from __future__ import annotations

import csv
import json
import os
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pricewatch import fetch, send_telegram, to_number

IST = timezone(timedelta(hours=5, minutes=30))
# Yahoo refuses browser-like requests from GitHub (429) but accepts one that says what it is.
HEADERS = {"User-Agent": "price-drop-cheks/1.0 (personal price alert; github.com/sajid-ideas)"}
RETRY_WAIT = 20  # seconds
ROOT = Path(__file__).parent
STOCKS_FILE = Path(os.environ.get("STOCKS_FILE", ROOT / "stocks.csv"))
STATE_FILE = Path(os.environ.get("STOCK_STATE_FILE", ROOT / "stock_state.json"))
REPEAT_STEP = 0.99  # after an alert, alert again the same day only if it falls another 1%


def load_stocks(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        lines = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
    stocks = []
    for row in csv.DictReader(lines):
        if None in row:
            raise ValueError(f"Too many columns in {path.name} (no commas inside numbers): {row}")
        symbol = (row.get("symbol") or "").strip()
        drop, below, above = (to_number(row.get(k)) for k in ("drop_percent", "below_price", "above_price"))
        if not symbol or (drop is None and below is None and above is None):
            raise ValueError(f"Bad row in {path.name}: {row}")
        stocks.append({"name": (row.get("name") or "").strip() or symbol, "symbol": symbol,
                       "drop": drop, "below": below, "above": above})
    return stocks


def parse_quote(body: str) -> dict:
    meta = json.loads(body)["chart"]["result"][0]["meta"]
    return {"price": float(meta["regularMarketPrice"]),
            "previous": float(meta.get("previousClose") or meta["chartPreviousClose"]),
            "time": datetime.fromtimestamp(meta["regularMarketTime"], IST)}


def get_quote(symbol: str) -> dict:
    error = None
    for attempt, host in enumerate(("query1", "query2", "query1")):
        if attempt:
            time.sleep(RETRY_WAIT)
        try:
            return parse_quote(fetch(f"https://{host}.finance.yahoo.com/v8/finance/chart/"
                                     f"{urllib.parse.quote(symbol)}?range=1d&interval=5m", HEADERS))
        except Exception as e:  # noqa: BLE001
            error = e
    raise RuntimeError(f"could not get a price: {error}")


def check_alerts(stock: dict, price: float, previous: float, last: dict, today: str) -> tuple[list[str], dict]:
    """Return the reasons to alert, and the state to save once the alert has been sent."""
    reasons, new = [], dict(last)
    # Price levels: one alert per crossing, ready again once the price has moved 1% back.
    if stock["below"] is not None:
        if price <= stock["below"] and not last.get("below"):
            reasons.append(f"Fell to Rs {stock['below']:,.0f} or lower")
            new["below"] = True
        elif price >= stock["below"] * 1.01:
            new["below"] = False
    if stock["above"] is not None:
        if price >= stock["above"] and not last.get("above"):
            reasons.append(f"Rose to Rs {stock['above']:,.0f} or higher")
            new["above"] = True
        elif price <= stock["above"] * 0.99:
            new["above"] = False
    # Daily fall: once a day, and again only if it falls another 1%.
    if stock["drop"] is not None and price <= previous * (1 - stock["drop"] / 100):
        last_drop = last.get("price") if last.get("date") == today else None
        if last_drop is None or price <= last_drop * REPEAT_STEP:
            reasons.append(f"Down {stock['drop']:g}% or more from the last close")
            new.update(date=today, price=price)
    return reasons, new


def alert_text(stock: dict, price: float) -> str:
    lines = [stock["name"]]
    if stock["below"] is not None:
        lines.append(f"Low limit: ₹{stock['below']:,.0f}")
    if stock["above"] is not None:
        lines.append(f"High limit: ₹{stock['above']:,.0f}")
    lines.append(f"Price now: ₹{price:,.2f}")
    return "\n".join(lines)


def main(now: datetime | None = None) -> int:
    dry = os.environ.get("DRY_RUN", "false").lower() == "true"
    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", "")
    today = (now or datetime.now(IST)).date()
    stocks = load_stocks(STOCKS_FILE)
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    failed = False
    test = os.environ.get("TEST_MESSAGE", "false").lower() == "true"
    lines = []

    for s in stocks:
        try:
            q = get_quote(s["symbol"])
        except Exception as e:  # noqa: BLE001
            print(f"  ! {s['name']}: {e}")
            failed = True
            continue
        price, change = q["price"], (q["price"] / q["previous"] - 1) * 100
        print(f"  {s['name']}: Rs {price:,.2f} ({change:+.2f}%) at {q['time']:%d-%m-%Y %H:%M} IST")
        lines.append(f"{s['name']}: Rs {price:,.2f} ({change:+.2f}%)")
        if q["time"].date() != today and not dry:
            print("    No trading yet today, skipping")
            continue
        last = state.get(s["symbol"], {})
        reasons, new = check_alerts(s, price, q["previous"], last, str(today))
        if not reasons:
            state[s["symbol"]] = new
            continue
        text = alert_text(s, price)
        if dry:
            print("  [DRY RUN] would send:\n    " + text.replace("\n", "\n    "))
        elif send_telegram(token, chat_id, text):
            print("    Alert sent: " + "; ".join(reasons))
            state[s["symbol"]] = new
        else:
            failed = True

    if test:
        ok = send_telegram(token, chat_id, "Test message: stock alerts are set up.\n" + "\n".join(lines))
        print(f"  Test message sent: {ok}")
        failed = failed or not ok

    if not dry:
        STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
