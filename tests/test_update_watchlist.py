import json, shutil, sys, tempfile, unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parent.parent))
import build_report as br
import update_watchlist as uw


def body(prices):
    return json.dumps({"chart": {"result": [{
        "timestamp": [int(datetime.fromisoformat(d + "T09:15:00+05:30").timestamp()) for d, _ in prices],
        "indicators": {"quote": [{"close": [c for _, c in prices]}]}}]}})


PRICES = [("2026-07-31", 50), ("2026-08-03", 100), ("2026-09-01", 110), ("2026-10-01", 90), ("2026-11-02", 120),
          ("2026-12-01", 130), ("2026-12-31", 125), ("2027-01-01", None), ("2027-01-04", 140.5), ("2027-01-05", 138.25)]


class UpdateTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        for f in uw.FILES + ["stocks.csv"]:
            shutil.copy(uw.ROOT / f, self.dir / f)
        for p in (patch.object(uw, "ROOT", self.dir), patch.object(br, "ROOT", self.dir),
                  patch.object(uw, "RETRY_WAIT", 0), patch.object(uw, "PAUSE", 0)):
            p.start(); self.addCleanup(p.stop)

    def test_new_year_rolls_the_months(self):
        with patch.object(uw, "fetch", return_value=body(PRICES)):
            self.assertEqual(uw.main(), 0)
        row = br.read("companies.csv")[0]
        self.assertEqual([k for k, _ in br.months_of(row)],
                         ["2026-08", "2026-09", "2026-10", "2026-11", "2026-12", "2027-01"])
        self.assertEqual((row["price_now"], row["price_date"]), ("138.25", "2027-01-05"))
        self.assertEqual((row["six_month_low"], row["2026-12_low"], row["2026-12_high"]), ("90", "125", "130"))
        html = (self.dir / "index.html").read_text()
        self.assertIn("5 January 2027", html)
        self.assertIn("Jan so far", html)

    def test_one_failure_changes_nothing(self):
        before = {f: (self.dir / f).read_text() for f in uw.FILES}
        calls = []
        def flaky(url, headers):
            calls.append(url)
            if len(calls) > 3:
                raise OSError("429")
            return body(PRICES)
        with patch.object(uw, "fetch", side_effect=flaky):
            self.assertEqual(uw.main(), 1)
        self.assertEqual(before, {f: (self.dir / f).read_text() for f in uw.FILES})

    def test_never_goes_back_to_an_older_day(self):
        before = {f: (self.dir / f).read_text() for f in uw.FILES}
        with patch.object(uw, "fetch", return_value=body([p for p in PRICES if p[0] < "2026-12-02"])):
            self.assertEqual(uw.main(), 0)
        self.assertEqual(before, {f: (self.dir / f).read_text() for f in uw.FILES})

    def test_latest_day_missing_from_the_list(self):
        data = json.loads(body(PRICES))
        when = int(datetime.fromisoformat("2027-01-06T15:38:00+05:30").timestamp())
        data["chart"]["result"][0]["meta"] = {"regularMarketPrice": 150.5, "regularMarketTime": when}
        self.assertEqual(uw.parse_closes(json.dumps(data))[-2:], [("2027-01-05", 138.25), ("2027-01-06", 150.5)])

    def test_new_company_needs_only_name_and_symbol(self):
        with open(self.dir / "companies.csv", "a") as f:
            f.write("New Co,NEW.NS\n")
        with patch.object(uw, "fetch", return_value=body(PRICES[-3:])):
            self.assertEqual(uw.main(), 0)
        self.assertIn("New Co", (self.dir / "index.html").read_text())

    def test_not_shortlisted_table(self):
        br.main()
        html = (self.dir / "index.html").read_text()
        part = html.split("<h2>Last 6 months: not shortlisted</h2>")[1].split("<h2>")[0]
        picked = {r["company"] for r in br.read("shortlisted.csv")}
        for r in br.read("companies.csv"):
            self.assertEqual(f">{r['company']}<" in part, r["company"] not in picked, r["company"])

    def test_alert_status(self):
        level = {"name": "X", "symbol": "X.NS", "below_price": "1250", "above_price": "1300"}
        for price, text in ((1250, "At or below low alert"), (1275, "Between the two"), (1300, "At or above high alert")):
            self.assertIn(text, br.alert_table([level], {"X.NS": float(price)}))
        self.assertIn("–", br.alert_table([level], {}))


if __name__ == "__main__":
    unittest.main()
