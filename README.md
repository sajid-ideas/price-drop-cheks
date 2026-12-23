# price-drop-cheks

Watches product pages and sends a Telegram message when a price falls to your target.
Plain Python (no dependencies), runs free on GitHub Actions every 6 hours.

## Add products
Edit `products.csv`, one product per line:

```
name,url,target_price
Sony headphones,https://example.com/product/123,15000
```

`target_price` is a plain number in rupees (no commas). You get an alert when the price is at or
below it, and again only if it falls lower.

## One-time setup
Repo secrets (Settings -> Secrets and variables -> Actions):
- `TELEGRAM_BOT_TOKEN` - from @BotFather
- `TELEGRAM_CHAT_ID` - your chat id (press Start on your bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates`)

## Run it now
Actions -> Price drop check -> Run workflow. Leave "dry run" ticked to just print alerts.
Locally: `DRY_RUN=true python3 pricewatch.py`

## How the price is found
In order: schema.org JSON-LD, `og:price:amount` / `itemprop=price` meta tags, then Amazon-style markup.
Some shops (notably Amazon and Flipkart) block requests from GitHub's servers. If a product shows
"could not read" in the run summary, that site is blocking it or uses a layout the reader does not know.

`state.json` stores the last seen and lowest price per product; the workflow commits it automatically.

## Stock alerts
`stockwatch.py` checks the stocks in `stocks.csv` every 15 minutes while the NSE is open and sends a Telegram
message when one is down `drop_percent` from the last close, falls to `below_price`, or rises to `above_price`.
Each price level alerts once per crossing, and again only after the price has moved 1% back. It uses the same
Telegram secrets, and it never trades. Prices come from Yahoo Finance: unofficial, may be delayed, and may
sometimes block GitHub's servers. Run it now: Actions -> Stock drop check -> Run workflow.

## Watchlist files
- `companies.csv`: the 11 companies being compared, including Reliance
- `shortlisted.csv`: the 6 whose price is near a recent monthly low

These are a snapshot of NSE closing prices (rupees, July to 23 December 2026, from Yahoo Finance; monthly lows and
highs are rounded). They do not update by themselves and do not send alerts: alerts come only from `stocks.csv`.

## HTML report
`index.html` shows `alerts.csv` (stocks with Telegram alerts), then both watchlist files. After changing a CSV, rebuild it with `python3 build_report.py`.
