"""Price drop watcher. Reads products.csv, fetches each page, finds the price and
sends a Telegram alert when it is at or below your target (or hits a new low)."""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-IN,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml",
}

ROOT = Path(__file__).parent
PRODUCTS_FILE = Path(os.environ.get("PRODUCTS_FILE", ROOT / "products.csv"))
STATE_FILE = Path(os.environ.get("STATE_FILE", ROOT / "state.json"))


def to_number(text) -> float | None:
    """'₹1,29,999.00' -> 129999.0, 'Rs. 499' -> 499.0"""
    if text is None:
        return None
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(text))
    if not m:
        return None
    value = float(m.group(0).replace(",", ""))
    return value if value > 0 else None


def _walk(node):
    """Yield every dict inside nested JSON-LD."""
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def extract_price(html: str) -> float | None:
    """Try the common places a page publishes its price, most reliable first."""
    # 1) schema.org JSON-LD: offers.price / lowPrice
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        for d in _walk(data):
            for key in ("price", "lowPrice"):
                if key in d and ("priceCurrency" in d or "Offer" in str(d.get("@type", ""))):
                    p = to_number(d[key])
                    if p:
                        return p
    # 2) meta tags (Open Graph / product)
    for pat in (r'property=["\'](?:og|product):price:amount["\'][^>]*content=["\']([^"\']+)',
                r'content=["\']([^"\']+)["\'][^>]*property=["\'](?:og|product):price:amount["\']',
                r'itemprop=["\']price["\'][^>]*content=["\']([^"\']+)',
                r'content=["\']([^"\']+)["\'][^>]*itemprop=["\']price["\']'):
        m = re.search(pat, html, re.I)
        if m and to_number(m.group(1)):
            return to_number(m.group(1))
    # 3) Amazon-style markup
    m = re.search(r'class="a-price-whole">\s*([\d,]+)', html)
    if m:
        return to_number(m.group(1))
    return None


def fetch(url: str, headers: dict = HEADERS) -> str:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def load_products(path: Path) -> list[dict]:
    products = []
    with open(path, newline="", encoding="utf-8") as f:
        lines = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
    for row in csv.DictReader(lines):
        if None in row:
            raise ValueError(f"Too many columns in {path.name} (put a number with no commas in target_price): {row}")
        name, url, target = (row.get("name") or "").strip(), (row.get("url") or "").strip(), to_number(row.get("target_price"))
        if not name or not url.startswith("http") or target is None:
            raise ValueError(f"Bad row in {path.name}: {row}")
        products.append({"name": name, "url": url, "target": target})
    return products


def decide(price: float, target: float, last_alert: float | None) -> bool:
    """Alert when at/below target, but not again unless it fell further since the last alert."""
    if price > target:
        return False
    return last_alert is None or price < last_alert


def send_telegram(token: str, chat_id: str, text: str) -> bool:
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage", data=data), timeout=30) as r:
            return '"ok":true' in r.read().decode()
    except Exception as e:  # noqa: BLE001
        print(f"  Telegram failed: {e}", file=sys.stderr)
        return False


def main() -> int:
    dry = os.environ.get("DRY_RUN", "false").lower() == "true"
    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN", ""), os.environ.get("TELEGRAM_CHAT_ID", "")
    products = load_products(PRODUCTS_FILE)
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    print(f"Checking {len(products)} product(s) | dry run: {dry}")
    summary, problems = [], 0

    for p in products:
        key = p["url"]
        st = state.setdefault(key, {"name": p["name"]})
        st["name"] = p["name"]
        try:
            price = extract_price(fetch(p["url"]))
        except Exception as e:  # noqa: BLE001
            price, err = None, str(e)
        else:
            err = "price not found on page (site may be blocking or uses a different layout)"
        if price is None:
            problems += 1
            print(f"  ! {p['name']}: {err}")
            summary.append(f"| {p['name']} | - | {p['target']:,.0f} | could not read |")
            continue

        st["price"] = price
        st["lowest"] = min(price, st.get("lowest", price))
        st["checked"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
        alert = decide(price, p["target"], st.get("last_alert"))
        print(f"  {p['name']}: Rs {price:,.0f} (target {p['target']:,.0f}){'  -> ALERT' if alert else ''}")
        summary.append(f"| {p['name']} | {price:,.0f} | {p['target']:,.0f} | {'DROP' if alert else ('below target' if price <= p['target'] else 'waiting')} |")
        if alert:
            text = (f"Price drop: {p['name']}\nNow Rs {price:,.0f} (your target Rs {p['target']:,.0f}, "
                    f"lowest seen Rs {st['lowest']:,.0f})\n{p['url']}")
            if dry:
                print("  [DRY RUN] would send:\n    " + text.replace("\n", "\n    "))
            elif send_telegram(token, chat_id, text):
                st["last_alert"] = price
            else:
                problems += 1
        if p is not products[-1]:
            time.sleep(2)  # be polite to the shop

    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("## Price check\n\n| Product | Price (Rs) | Target (Rs) | Status |\n|---|---|---|---|\n"
                    + "\n".join(summary) + "\n")
    # fail only if nothing could be read at all, so a single blocked site doesn't turn every run red
    return 1 if products and problems == len(products) else 0


if __name__ == "__main__":
    sys.exit(main())
