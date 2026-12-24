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

## Stock report page
https://sajid-ideas.github.io/price-drop-cheks/ is built from three lists:
- `alerts.csv`: stocks shown at the top. This file does not send alerts; those come only from `stocks.csv`.
- `companies.csv`: all the companies being compared
- `shortlisted.csv`: the shortlisted ones
- `fundamentals.csv`: profit notes for the comparison table, updated by hand

`update_watchlist.py` fills in the latest closing prices and each month's lowest and highest for the last 6 months, then
rebuilds `index.html`. It runs after the market closes, Monday to Friday (Actions -> Update stock report). If any price
cannot be read, nothing changes. To add a company, add a line with its name and Yahoo symbol; to remove one, delete its line.
