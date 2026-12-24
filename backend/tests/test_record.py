"""Offline checks of the record of the app's own calls."""
import json
import unittest

import numpy as np
import pandas as pd

from services import call_record

DAYS = pd.bdate_range("2026-01-01", periods=100)
INDEX = pd.Series(np.linspace(100, 110, 100), index=DAYS)
CLOSE = pd.DataFrame({"UP.NS": np.linspace(100, 200, 100), "FLAT.NS": 100.0, "GONE.NS": [100.0] * 10 + [50.0] + [np.nan] * 89}, index=DAYS)
day = lambda n: DAYS[n].strftime("%Y-%m-%d")  # noqa: E731


class PaperTests(unittest.TestCase):
    def test_starts_at_zero_less_costs(self):
        result = call_record.paper_result([{"date": day(99), "holdings": ["UP.NS"] * 1}], CLOSE, INDEX)
        self.assertEqual((result["rule_pct"], result["nifty_pct"], result["days"]), (0.0, 0.0, 0))

    def test_full_basket_and_a_change(self):
        holdings = [f"S{n}.NS" for n in range(30)]
        close = pd.DataFrame({t: np.linspace(100, 200, 100) for t in holdings}, index=DAYS)
        self.assertEqual(call_record.paper_result([{"date": day(0), "holdings": holdings}], close, INDEX)["rule_pct"], 99.5)
        result = call_record.paper_result([{"date": day(50), "holdings": holdings[:29]}, {"date": day(0), "holdings": holdings}], close, INDEX)
        self.assertEqual([m["sold"] for m in result["months"]], [0, 1])

    def test_results_can_be_sent(self):
        close, index = CLOSE.astype("float32"), INDEX.astype("float32")
        json.dumps(call_record.paper_result([{"date": day(0), "holdings": ["UP.NS"]}], close, index))
        json.dumps(call_record.sample_result([{"id": "a", "ticker": "UP.NS", "date": day(0), "price_verdict": "cheap", "business_verdict": "weak", "snowflake": 5.0}], close, index))

    def test_a_vanished_share_keeps_its_last_price(self):
        close = pd.DataFrame({f"G{n}.NS": CLOSE["GONE.NS"] for n in range(30)}, index=DAYS)
        self.assertEqual(call_record.paper_result([{"date": day(0), "holdings": list(close.columns)}], close, INDEX)["rule_pct"], -50.5)


class SampleTests(unittest.TestCase):
    def rows(self, start):
        base = {"business_verdict": "average", "snowflake": None}
        return [{"id": t, "ticker": t, "date": day(start), "price_verdict": v, **base} for t, v in (("UP.NS", "cheap"), ("FLAT.NS", "expensive"), ("GONE.NS", "expensive"))]

    def test_labels_are_compared_with_the_nifty(self):
        result = {r["label"]: r["results"]["3 months"] for r in call_record.sample_result(self.rows(0), CLOSE, INDEX)}
        self.assertEqual((result["Looks undervalued"]["count"], result["Looks undervalued"]["beat_pct"]), (1, 100))
        self.assertEqual((result["Looks overpriced"]["count"], result["Looks overpriced"]["beat_pct"]), (2, 0))
        self.assertFalse(result["Every company in the sample"]["enough"])

    def test_calls_not_yet_due_are_not_counted(self):
        result = call_record.sample_result(self.rows(90), CLOSE, INDEX)
        self.assertEqual({r["results"]["3 months"]["count"] for r in result}, {0})

    def test_only_plain_page_names_are_counted(self):
        with self.assertRaises(ValueError):
            call_record.visit("../stock")


if __name__ == "__main__":
    unittest.main()
