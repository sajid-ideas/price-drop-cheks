import json, os, sys, tempfile, unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parent.parent))
import stockwatch as sw

NOW = datetime(2026, 12, 23, 11, 0, tzinfo=sw.IST)


def body(price, previous=1000, when=NOW):
    return json.dumps({"chart": {"result": [{"meta": {"regularMarketPrice": price,
        "chartPreviousClose": previous, "regularMarketTime": int(when.timestamp())}}]}})


class StockWatchTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        csv = Path(d.name) / "s.csv"
        csv.write_text("name,symbol,drop_percent,below_price,above_price\nReliance,RELIANCE.NS,2,,\n")
        for p in (patch.object(sw, "STOCKS_FILE", csv), patch.object(sw, "STATE_FILE", Path(d.name) / "st.json"),
                  patch.object(sw, "RETRY_WAIT", 0), patch.dict(os.environ, {"DRY_RUN": "false"})):
            p.start(); self.addCleanup(p.stop)

    def run_at(self, price, now=NOW, when=None, ok=True):
        with patch.object(sw, "fetch", return_value=body(price, when=when or now)), \
             patch.object(sw, "send_telegram", return_value=ok) as send:
            code = sw.main(now)
        return send.call_count, code

    def test_alert_sequence(self):
        self.assertEqual(self.run_at(985), (0, 0))   # down 1.5%
        self.assertEqual(self.run_at(980), (1, 0))   # down 2%
        self.assertEqual(self.run_at(978), (0, 0))   # barely lower, no repeat
        self.assertEqual(self.run_at(965), (1, 0))   # another 1%+ lower
        self.assertEqual(self.run_at(980, NOW.replace(day=24)), (1, 0))  # new day

    def test_holiday_skipped(self):
        self.assertEqual(self.run_at(900, when=NOW.replace(day=22)), (0, 0))

    def test_failed_send_is_retried(self):
        self.assertEqual(self.run_at(970, ok=False), (1, 1))
        self.assertEqual(self.run_at(970), (1, 0))

    def test_price_levels(self):
        sw.STOCKS_FILE.write_text("name,symbol,drop_percent,below_price,above_price\nReliance,RELIANCE.NS,,1200,1300\n")
        prices = [(1235, 0), (1200.5, 0), (1199, 1), (1190, 0), (1205, 0), (1198, 0),  # one alert per crossing
                  (1215, 0), (1199, 1),                                               # moved back 1%, so alerts again
                  (1299, 0), (1300, 1), (1320, 0), (1295, 0), (1301, 0), (1280, 0), (1305, 1)]
        for n, (price, expected) in enumerate(prices):
            self.assertEqual(self.run_at(price, NOW.replace(day=21 + n % 5)), (expected, 0), (n, price))

    def test_two_reasons_one_message(self):
        s = {"drop": 2, "below": 1200, "above": 1300}
        reasons, new = sw.check_alerts(s, 1195, 1235, {}, "2026-12-24")
        self.assertEqual(len(reasons), 2)
        self.assertTrue(new["below"])

    def test_message_is_short(self):
        self.assertEqual(sw.alert_text({"name": "Reliance", "below": 1250, "above": 1300}, 1228.8),
                         "Reliance\nLow limit: ₹1,250\nHigh limit: ₹1,300\nPrice now: ₹1,228.80")

    def test_blocked_source_fails_run(self):
        with patch.object(sw, "fetch", side_effect=OSError("429")):
            self.assertEqual(sw.main(NOW), 1)

    def test_test_message(self):
        with patch.dict(os.environ, {"TEST_MESSAGE": "true", "DRY_RUN": "true"}):
            self.assertEqual(self.run_at(1000), (1, 0))

    def test_shipped_csv(self):
        self.assertTrue(sw.load_stocks(sw.ROOT / "stocks.csv"))


if __name__ == "__main__":
    unittest.main()
