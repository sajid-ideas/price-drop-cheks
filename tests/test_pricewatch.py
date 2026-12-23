import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import pricewatch as pw


class PriceWatchTest(unittest.TestCase):
    def test_to_number(self):
        self.assertEqual(pw.to_number("₹1,29,999.00"), 129999.0)
        self.assertEqual(pw.to_number("Rs. 499"), 499.0)
        self.assertIsNone(pw.to_number("free"))

    def test_json_ld(self):
        html = '<script type="application/ld+json">{"@type":"Product","offers":{"@type":"Offer","price":"2499.00","priceCurrency":"INR"}}</script>'
        self.assertEqual(pw.extract_price(html), 2499.0)

    def test_json_ld_list_and_graph(self):
        html = '<script type="application/ld+json">{"@graph":[{"@type":"Product","offers":[{"@type":"Offer","price":1999,"priceCurrency":"INR"}]}]}</script>'
        self.assertEqual(pw.extract_price(html), 1999.0)

    def test_meta_tag(self):
        self.assertEqual(pw.extract_price('<meta property="og:price:amount" content="1,499">'), 1499.0)

    def test_amazon_markup(self):
        self.assertEqual(pw.extract_price('<span class="a-price-whole">12,490<span'), 12490.0)

    def test_no_price(self):
        self.assertIsNone(pw.extract_price("<html>nothing here</html>"))

    def test_decide(self):
        self.assertFalse(pw.decide(1200, 1000, None))   # above target
        self.assertTrue(pw.decide(999, 1000, None))     # first time at target
        self.assertFalse(pw.decide(999, 1000, 999))     # same price, already told you
        self.assertTrue(pw.decide(949, 1000, 999))      # fell further

    def test_products_csv_validation(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write("name,url,target_price\nPhone,https://x.test/p,₹15,000\n")
        with self.assertRaises(ValueError):
            pw.load_products(Path(f.name))


if __name__ == "__main__":
    unittest.main()
