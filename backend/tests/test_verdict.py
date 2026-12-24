import unittest

from services.verdict import judge_business, judge_price, yearly_growth
from tests.test_calculations import year

PROFILE = {"ticker": "X.NS", "sector": "Technology", "pe": 10.0, "current_price": 100.0}


def bands(now, usual):
    return {"current": now, "median": usual, "years": 3.0}


def valuation(pe=None, pb=None, growth=None):
    return {"pe_bands": pe, "pb_bands": pb, "reverse_dcf": {"implied_growth_pct": growth}}


def history(*revenues, **changes):
    return [year(date=f"{2026 - i}-03-31", revenue=r, **changes) for i, r in enumerate(revenues)]


class PriceTests(unittest.TestCase):
    def status(self, value, peers=(), **profile):
        return judge_price({**PROFILE, **profile}, history(1331.0, 1210.0, 1100.0, 1000.0), value, list(peers))["status"]

    def test_clear_answers(self):
        self.assertEqual(self.status(valuation(bands(8, 10), bands(1, 2)), [20, 20, 20, 20]), "cheap")
        self.assertEqual(self.status(valuation(bands(30, 20), bands(5, 2)), pe=30.0), "expensive")
        self.assertEqual(self.status(valuation(bands(10, 10), bands(2, 2))), "fair")
        self.assertEqual(self.status(valuation(bands(5, 10), bands(4, 2)), pe=5.0), "mixed")

    def test_one_check_is_not_enough(self):
        self.assertEqual(self.status(valuation(bands(5, 10)), pe=5.0), "unknown")
        self.assertEqual(self.status(valuation(bands(5, 10)), [20, 20, 20], pe=5.0), "unknown")  # too few peers

    def test_past_is_ignored_after_a_demerger(self):
        # the price now buys a smaller company than the last accounts describe, so the two P/E figures are far apart
        checks = judge_price({**PROFILE, "pe": 20.0}, [], valuation(bands(5, 10)), [])["checks"]
        self.assertEqual(checks, [])

    def test_growth_needed_against_growth_achieved(self):
        # sales grew 10% a year
        for needed, vote in ((15.1, "expensive"), (4.9, "cheap"), (10.0, "fair")):
            checks = judge_price(PROFILE, history(1331.0, 1210.0, 1100.0, 1000.0), valuation(growth=needed), [])["checks"]
            self.assertEqual(checks[0]["vote"], vote)

    def test_usual_price(self):
        result = judge_price(PROFILE, [], valuation(bands(10, 15), bands(2, 1)), [])
        self.assertEqual(result["usual_price"], [50, 150])


class BusinessTests(unittest.TestCase):
    def test_growth(self):
        self.assertAlmostEqual(yearly_growth(history(1331.0, 1210.0, 1100.0, 1000.0), "revenue")["pct"], 10.0)
        self.assertIsNone(yearly_growth(history(1331.0, 1210.0), "revenue"))
        self.assertIsNone(yearly_growth(history(100.0, 50.0, -10.0), "revenue"))

    def test_loss_making_company_is_weak(self):
        result = judge_business(PROFILE, history(1331.0, 1210.0, 1100.0, 1000.0, net_income=-50.0), None)
        self.assertEqual(result["status"], "weak")

    def test_no_figures(self):
        self.assertEqual(judge_business(PROFILE, [], None)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
