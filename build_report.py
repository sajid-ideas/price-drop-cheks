"""Build index.html from alerts.csv, companies.csv and shortlisted.csv. Run: python3 build_report.py"""
import csv
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent

CSS = """
:root{--bg:#f6f7f5;--card:#fff;--ink:#17211c;--mute:#5d6a63;--line:#dfe4e0;--accent:#0b6e4f;--pick:#dff1e8}
@media(prefers-color-scheme:dark){:root{--bg:#101513;--card:#18201c;--ink:#e8eeea;--mute:#9aa8a0;--line:#2b3630;--accent:#4cc79a;--pick:#17382c}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1340px;margin:0 auto;padding:32px 16px 48px}
h1{font-size:28px;line-height:1.2;margin:0 0 4px}
h2{font-size:20px;margin:36px 0 10px}
p{margin:0;color:var(--mute)}
.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{font-size:15px;padding:10px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}
tr:last-child>*{border-bottom:0}
thead th{font-size:13px;color:var(--mute);font-weight:600}
th:first-child{text-align:left;position:sticky;left:0;background:var(--card)}
.now>*{font-weight:700;color:var(--accent)}
.total>*{font-weight:600}
.list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.list li{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
.list b,.list span{display:block}
.list span{color:var(--mute);font-variant-numeric:tabular-nums}
.list .pick{background:var(--pick);border-color:var(--accent)}
.key{margin-top:10px;font-size:14px}
.key i{display:inline-block;width:12px;height:12px;border-radius:3px;background:var(--pick);border:1px solid var(--accent);vertical-align:-1px}
.watch{margin-top:24px;padding:20px;background:var(--pick);border:1px solid var(--accent);border-radius:12px;display:grid;grid-template-columns:minmax(200px,1fr) minmax(0,2fr);gap:20px}
.watch h2{margin:0 0 12px;font-size:24px}
.watch .big{font-size:34px;line-height:1.2;font-weight:700;color:var(--accent);margin-bottom:12px;font-variant-numeric:tabular-nums}
@media(max-width:640px){.watch{grid-template-columns:minmax(0,1fr);padding:16px}}
.facts td{white-space:normal;min-width:110px;vertical-align:top}
.note{margin-top:28px;font-size:14px}
"""


def months_of(row):
    """[('2026-07', 'Jul'), ..., ('2026-12', 'Dec so far')] from the CSV column names"""
    keys = [k[:-4] for k in row if k.endswith("_low") and k[:4].isdigit()]
    return [(k, f"{date.fromisoformat(k + '-01'):%b}" + (" so far" if k == keys[-1] else "")) for k in keys]


def low_trend(row):
    """How the monthly low moved over the last three months"""
    lows = [int(row[k + "_low"]) for k, _ in months_of(row)[-3:] if row[k + "_low"]]
    if len(lows) == 3 and lows[0] > lows[1] > lows[2]:
        return "Falling"
    if len(lows) == 3 and lows[0] < lows[1] < lows[2]:
        return "Rising"
    return "Mixed"


def compare_table(rows, facts):
    """Facts to weigh up, side by side. It does not rank or recommend."""
    facts = {f["symbol"]: f for f in facts}
    def above_low(r):
        return f"{max(0, (float(r['price_now']) / float(r['six_month_low']) - 1) * 100):.0f}%"
    def below_high(r):
        return f"{max(0, (1 - float(r['price_now']) / float(r['six_month_high'])) * 100):.0f}%"
    lines = [("Above 6-month low", above_low), ("Below 6-month high", below_high),
             ("Monthly low, last 3 months", low_trend),
             ("Yearly profit", lambda r: escape(facts.get(r["symbol"], {}).get("yearly_profit") or "–")),
             ("Latest quarter", lambda r: escape(facts.get(r["symbol"], {}).get("latest_quarter") or "–"))]
    head = "".join(f"<th scope=col>{escape(r['company'])}</th>" for r in rows)
    body = "".join(f"<tr><th scope=row>{label}</th>" + "".join(f"<td>{f(r)}</td>" for r in rows) + "</tr>\n"
                   for label, f in lines)
    return (f"<div class='wrap facts'><table><thead><tr><th scope=col>Fact</th>{head}</tr></thead>"
            f"<tbody>\n{body}</tbody></table></div>")


def num(value):
    return f"{int(value):,}" if value else "–"


def span(row, key):
    low, high = row[key + "_low"], row[key + "_high"]
    return f"{int(low):,}–{int(high):,}" if low else "–"


def table(rows):
    """Company names across the top, months going down."""
    def row(label, cells, cls=""):
        return f"<tr{cls}><th scope=row>{label}</th>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>\n"
    body = row("Price now", [f"{float(r['price_now']):,.2f}" for r in rows], " class=now")
    for key, label in months_of(rows[0]):
        body += row(label, [span(r, key) for r in rows])
    body += row("6 months", [span(r, "six_month") for r in rows], " class=total")
    head = "".join(f"<th scope=col>{escape(r['company'])}</th>" for r in rows)
    return f"<div class=wrap><table><thead><tr><th scope=col>Month</th>{head}</tr></thead><tbody>\n{body}</tbody></table></div>"


def company_list(rows, short):
    picked = {r["symbol"] for r in short}
    return "<ol class=list>" + "".join(
        f"<li{' class=pick' if r['symbol'] in picked else ''}><b>{escape(r['company'])}</b>"
        f"<span>₹{float(r['price_now']):,.2f}</span></li>" for r in rows) + "</ol>"


def watch_card(r, levels):
    """One stock that has Telegram alerts: price now, alert prices, then each month's lowest and highest."""
    level = levels.get(r["symbol"], {})
    alerts = [f"falls to ₹{float(level[k]):,.0f}" if k == "below_price" else f"rises to ₹{float(level[k]):,.0f}"
              for k in ("below_price", "above_price") if level.get(k)]
    body = "".join(f"<tr><th scope=row>{m}</th><td>{num(r[k + '_low'])}</td><td>{num(r[k + '_high'])}</td></tr>\n"
                   for k, m in months_of(r))
    body += (f"<tr class=total><th scope=row>6 months</th><td>{int(r['six_month_low']):,}</td>"
             f"<td>{int(r['six_month_high']):,}</td></tr>")
    return (f"<section class=watch><div><h2>{escape(r['company'])}</h2><p>Price now</p>"
            f"<p class=big>₹{float(r['price_now']):,.2f}</p>"
            + (f"<p>Telegram alert when it {' or '.join(alerts)}</p>" if alerts else "")
            + f"</div><div class=wrap><table><thead><tr><th scope=col>Month</th><th scope=col>Lowest</th>"
              f"<th scope=col>Highest</th></tr></thead><tbody>\n{body}</tbody></table></div></section>")


def read(name):
    with open(ROOT / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if line.strip() and not line.startswith("#")))


def main():
    companies, short = read("companies.csv"), read("shortlisted.csv")
    levels = {r["symbol"]: r for r in read("stocks.csv")}
    watch = "\n".join(watch_card(r, levels) for r in read("alerts.csv"))
    day = date.fromisoformat(max(r["price_date"] for r in companies))
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Stock report</title><style>{CSS}</style></head><body><main>
<h1>Stock report</h1>
<p>NSE closing prices in rupees, {day.day} {day:%B %Y}</p>
{watch}
<h2>Companies ({len(companies)})</h2>
{company_list(companies, short)}
<p class="key"><i></i> Shortlisted ({len(short)})</p>
<h2>Last 6 months: all companies</h2>
{table(companies)}
<h2>Last 6 months: shortlisted</h2>
{table(short)}
<h2>Compare the shortlisted companies</h2>
{compare_table(short, read("fundamentals.csv"))}
<p class="key">These are facts to weigh up, not a recommendation to buy. "Falling" means each month's low was lower than
the month before. Yearly profit compares the year to March 2026 with the year before; latest quarter is July to
September 2026. Profit figures are updated by hand.</p>
<p class="note">Each month shows its lowest–highest closing price. Prices update after the market closes, Monday to
Friday; if an update fails, the last saved prices stay with their date at the top. Source: Yahoo Finance. A price near
its low can keep falling. This is not investment advice.</p>
</main></body></html>
"""
    (ROOT / "index.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
