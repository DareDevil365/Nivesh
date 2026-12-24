"""Offline checks of the numbers themselves. Run from backend/: python -m unittest discover -s tests"""
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd

from routers.backtest import ParseStrategyRequest, parse_natural_language_strategy
from services import backtest_engine as bt
from services import forensic_engine as fe
from services import valuation_bands as vb

YEAR = {
    "date": "2026-03-31", "revenue": 1000.0, "cogs": 600.0, "ebit": 200.0, "net_income": 120.0,
    "sga": 100.0, "depreciation": 50.0, "total_assets": 2000.0, "current_assets": 800.0,
    "current_liabilities": 400.0, "receivables": 100.0, "inventory": 60.0, "payables": 90.0,
    "ppe": 700.0, "retained_earnings": 500.0, "equity": 1100.0, "total_liabilities": 900.0,
    "long_term_debt": 300.0, "shares": 10.0, "operating_cash_flow": 150.0, "free_cash_flow": 100.0,
}


def year(**changes):
    return {**YEAR, **changes}


def bars(closes, start="2023-01-02"):
    first = date.fromisoformat(start)
    return [
        {"time": (first + timedelta(days=i)).isoformat(), "open": c, "high": c, "low": c, "close": c, "volume": 1}
        for i, c in enumerate(closes)
    ]


class ForensicTests(unittest.TestCase):
    def test_altman_matches_hand_calculation(self):
        # 6.56*0.2 + 3.26*0.25 + 6.72*0.1 + 1.05*(1100/900) = 4.0823
        result = fe.compute_altman_z(YEAR)
        self.assertEqual((result["score"], result["zone"]), (4.08, "Safe Zone"))

    def test_beneish_with_no_year_on_year_change(self):
        # Every index is 1, so M = -4.84 + 2.503... + 4.679*TATA, TATA = (120-150)/2000
        expected = -4.84 + 0.920 + 0.528 + 0.404 + 0.892 + 0.115 - 0.172 - 0.327 + 4.679 * -0.015
        self.assertAlmostEqual(fe.compute_beneish_m(YEAR, YEAR)["score"], expected, places=2)

    def test_beneish_flags_receivables_surge(self):
        self.assertTrue(fe.compute_beneish_m(year(receivables=250.0), YEAR)["flagged"])

    def test_beneish_index_directions(self):
        prev = year(cogs=500.0, sga=80.0, depreciation=70.0)
        c = fe.compute_beneish_m(YEAR, prev)["components"]
        self.assertEqual(c["GMI"], 1.25)
        self.assertEqual(c["SGAI"], 1.25)
        self.assertAlmostEqual(c["DEPI"], (70 / 770) / (50 / 750), places=3)

    def test_cash_conversion_cycle(self):
        c = fe.compute_cash_conversion_cycle(YEAR)
        self.assertEqual((c["dio_days"], c["dso_days"], c["dpo_days"], c["ccc_days"]), (36.5, 36.5, 54.8, 18.2))

    def test_missing_input_is_unavailable_not_estimated(self):
        result = fe.compute_altman_z(year(ebit=None))
        self.assertIsNone(result["score"])
        self.assertIn("ebit", result["description"])
        self.assertIsNone(fe.compute_beneish_m(year(sga=None), YEAR)["score"])
        self.assertIsNone(fe.compute_beneish_m(YEAR, year(long_term_debt=None))["score"])

    def test_no_data_banks_and_pledge(self):
        for profile, years in (({}, []), ({"sector": "Financial Services"}, [YEAR, YEAR])):
            r = fe.compute_forensic_metrics(profile, years)
            self.assertFalse(r["altman_z"]["available"] or r["beneish_m"]["available"])
            self.assertIsNone(r["cash_conversion_cycle"]["ccc_days"])
            self.assertIsNone(r["promoter_pledge"]["pledged_pct"])


class ValuationTests(unittest.TestCase):
    def test_dcf_closed_form(self):
        # Growth equal to terminal growth collapses to a growing perpetuity: 10*1.04/(0.11-0.04)
        self.assertAlmostEqual(vb.dcf_value(10, 0.04, 0.11), 10 * 1.04 / 0.07, places=6)

    def test_implied_growth_recovers_input_and_depends_on_price(self):
        price = vb.dcf_value(5, 0.12, vb.DISCOUNT_RATE)
        self.assertAlmostEqual(vb.implied_growth(price, 5), 0.12, places=6)
        self.assertGreater(vb.implied_growth(price * 2, 5), 0.12)
        self.assertIsNone(vb.implied_growth(1e9, 5))

    def test_earnings_used_only_after_reporting_lag(self):
        years = [year(net_income=200.0), year(date="2025-03-31", net_income=100.0)]
        eps = vb.per_share_history(years, {y["date"]: 1.0 for y in years}, "net_income")
        series = vb.multiple_series(
            [{"time": t, "close": 100.0} for t in ("2025-04-15", "2025-06-30", "2026-05-01", "2026-06-30")], eps)
        self.assertEqual([p["value"] for p in series], [10.0, 10.0, 5.0])

    def test_foreign_currency_statements_are_converted(self):
        self.assertEqual(vb.per_share_history([YEAR], {"2026-03-31": 90.0}, "net_income")[0]["value"], 1080.0)

    def test_bands_need_enough_history_and_positive_earnings(self):
        eps = [{"known_from": "2023-01-01", "value": 10.0}]
        band = vb.compute_bands(bars([100.0, 200.0, 300.0] * 100), eps)
        self.assertEqual((band["median"], band["current"]), (20.0, 30.0))
        self.assertIsNone(vb.compute_bands(bars([100.0] * 50), eps))
        self.assertIsNone(vb.compute_bands(bars([100.0] * 300), [{"known_from": "2023-01-01", "value": -1.0}]))

    def test_reverse_dcf_unavailable_cases(self):
        rates = {"2026-03-31": 1.0}
        self.assertFalse(vb.compute_reverse_dcf(100, "Energy", [year(free_cash_flow=-5.0)], rates)["available"])
        self.assertFalse(vb.compute_reverse_dcf(100, "Financial Services", [YEAR], rates)["available"])
        self.assertFalse(vb.compute_reverse_dcf(None, "Energy", [YEAR], rates)["available"])


class BacktestTests(unittest.TestCase):
    def frame(self, closes):
        df = pd.DataFrame(bars(closes))
        df["time"] = pd.to_datetime(df["time"])
        return df

    def flags(self, n, *on):
        return pd.Series([i in on for i in range(n)])

    def test_trade_arithmetic_and_drawdown(self):
        sim = bt.simulate(self.frame([100, 100, 50, 120]), self.flags(4, 0), self.flags(4, 3), 1000, None, None)
        self.assertEqual((sim["final"], sim["trades"][0]["pnl"], sim["max_drawdown"]), (1200, 200, 50))

    def test_stop_loss_take_profit_and_open_position(self):
        none = self.flags(3)
        stop = bt.simulate(self.frame([100, 94, 200]), self.flags(3, 0), none, 1000, 5, None)
        self.assertEqual(stop["trades"][0]["pnl_pct"], -6)
        profit = bt.simulate(self.frame([100, 116, 50]), self.flags(3, 0), none, 1000, 5, 15)
        self.assertEqual(profit["trades"][0]["pnl_pct"], 16)
        held = bt.simulate(self.frame([100, 101, 102]), self.flags(3, 0), none, 1000, 5, 15)
        self.assertEqual((held["trades"], held["open_position"]["shares"]), ([], 10))

    def test_cross_fires_once_not_every_day(self):
        close = pd.Series([10.0] * 5 + [20.0] * 10)
        rule = {"indicator": "SMA_CROSS", "condition": "crosses_above", "params": {"fast_period": 2, "slow_period": 4}}
        self.assertEqual(list(close.index[bt.compute_signal(close, rule)]), [5])

    def test_every_indicator_can_signal_both_ways(self):
        close = pd.Series([100 + 20 * ((i // 40) % 2 * 2 - 1) * (i % 40) / 40 for i in range(400)])
        for indicator in bt.INDICATORS:
            for condition in ("crosses_above", "crosses_below"):
                with self.subTest(indicator=indicator, condition=condition):
                    self.assertTrue(bt.compute_signal(close, {"indicator": indicator, "condition": condition, "value": 50}).any())

    def test_rsi_extremes(self):
        self.assertEqual(bt._rsi(pd.Series(range(1, 40), dtype=float), 14).iloc[-1], 100)
        self.assertEqual(bt._rsi(pd.Series(range(40, 1, -1), dtype=float), 14).iloc[-1], 0)

    def run_with(self, closes, **kwargs):
        rule = {"indicator": "RSI", "condition": "touches_lower", "value": 100}
        with patch.object(bt, "get_price_history", return_value=bars(closes)) as fetch:
            return bt.run_backtest("X.NS", kwargs.pop("entry", rule), rule, **kwargs), fetch

    def test_requested_dates_are_fetched_and_warmup_is_excluded(self):
        result, fetch = self.run_with([100 + i % 7 for i in range(120)], start_date="2023-03-01", end_date="2023-05-01")
        self.assertLess(fetch.call_args.kwargs["start"], "2023-03-01")
        self.assertEqual(fetch.call_args.kwargs["end"], "2023-05-01")
        self.assertEqual(result["equity_curve"][0]["time"], "2023-03-01")

    def test_clear_errors(self):
        self.assertIn("No price history", self.run_with([], start_date="1992-03-01", end_date="1992-06-30")[0]["error"])
        self.assertIn("Unsupported", self.run_with([1], entry={"indicator": "MAGIC", "condition": "crosses_above"})[0]["error"])
        dates = {"start_date": "2023-02-01", "end_date": "2023-05-01"}
        self.assertIn("not enough", self.run_with([5000 + i % 7 for i in range(120)], initial_capital=100, **dates)[0]["error"])


class ParserTests(unittest.TestCase):
    def parse(self, text):
        with patch("routers.backtest.gemini_rotator.get_active_key", return_value=None):
            return parse_natural_language_strategy(ParseStrategyRequest(text=text))["strategy_json"]

    def test_ticker_is_matched_on_whole_words(self):
        self.assertEqual(self.parse("buy infosys when rsi below 35")["ticker"], "INFY.NS")

    def test_default_period_is_recent(self):
        self.assertEqual(self.parse("buy tcs on macd")["date_range"]["end"], date.today().isoformat())


if __name__ == "__main__":
    unittest.main()
