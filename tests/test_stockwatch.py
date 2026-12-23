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
        csv.write_text("name,symbol,drop_percent,target_price\nReliance,RELIANCE.NS,2,\n")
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

    def test_target(self):
        s = {"drop": None, "target": 950}
        self.assertFalse(sw.should_alert(s, 951, 1000, None))
        self.assertTrue(sw.should_alert(s, 950, 1000, None))

    def test_blocked_source_fails_run(self):
        with patch.object(sw, "fetch", side_effect=OSError("429")):
            self.assertEqual(sw.main(NOW), 1)

    def test_test_message(self):
        with patch.dict(os.environ, {"TEST_MESSAGE": "true", "DRY_RUN": "true"}):
            self.assertEqual(self.run_at(1000), (1, 0))

    def test_shipped_csv(self):
        self.assertEqual(sw.load_stocks(sw.ROOT / "stocks.csv")[0]["symbol"], "RELIANCE.NS")


if __name__ == "__main__":
    unittest.main()
