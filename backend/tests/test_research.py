"""Offline checks of the document readers, IPO checks, market moves, owner options, alerts and stock search."""
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from services import balance_sheet, ipo_research, market_trends, owner_options, price_alerts, profit_analysis, report_reader, signal_engine, snowflake, stock_search


class ReaderTests(unittest.TestCase):
    def test_printed_page_numbers_are_removed(self):
        pages = ["Cover"] * 4 + [f"{n} The company makes steel" for n in range(1, 21)]
        self.assertEqual(set(report_reader.drop_printed_numbers(pages)[4:]), {"The company makes steel"})

    def test_quote_must_be_in_the_document(self):
        pages = ["Nothing here.", "We buy most of our coal from Coal India Limited every year."]
        self.assertEqual(report_reader.quoted_page("buy most of our coal from Coal India", 2, pages), 2)
        self.assertIsNone(report_reader.quoted_page("we buy most of our copper from Hindustan", 2, pages))

    def test_figure_must_be_printed_on_its_page(self):
        pages = ["Revenue was 1,234.50 lakh"]
        self.assertEqual(report_reader.to_number("1,234.50"), 1234.5)
        self.assertTrue(report_reader.printed_on(1234.5, 1, pages))
        self.assertFalse(report_reader.printed_on(999.0, 1, pages))


class IpoTests(unittest.TestCase):
    def facts(self, **changes):
        year = lambda period, revenue, profit: {"period": period, "months": 12, "revenue": revenue, "profit": profit, "net_worth": 100.0, "borrowings": 20.0,  # noqa: E731
                                                "operating_cash": 10.0, "debt_equity": None, "page": 1}
        return {"years": [year("2026-03-31", 200.0, 20.0), year("2025-03-31", 150.0, 12.0), year("2024-03-31", 100.0, 8.0)], "financial": False,
                "customers": {"pct": {"1": 5.0, "5": 15.0, "10": 25.0}}, "contingent_liabilities": 2.0, "claims_amount": None, "shares_before": 1e7, "peers": [], **changes}

    def analyse(self, **changes):
        with patch.object(ipo_research, "market_rows", return_value=[]), patch.object(ipo_research, "listed_names", return_value={}):
            return ipo_research.analyse(self.facts(**changes), 100.0, "Fresh Issue of 10,00,000 Equity Shares and Offer for Sale of 10,00,000 Equity Shares")

    def test_offer_is_split_between_company_and_sellers(self):
        split = ipo_research.offer_split("Fresh Issue aggregating up to Rs. 300 crores and Offer for Sale aggregating up to Rs. 100 crores", 100.0)
        self.assertEqual((split["fresh"], split["sale"], split["sale_pct"]), (300.0, 100.0, 25.0))

    def test_healthy_company_scores_well(self):
        result = self.analyse()
        self.assertEqual(result["bad"], 0)
        self.assertGreater(result["score"], 50)
        self.assertEqual(result["value_crore"], 110)  # 1.1 crore shares at ₹100
        self.assertEqual(result["pe"], 5.5)

    def test_unknown_figures_lower_the_rank(self):
        full, fewer = self.analyse(), self.analyse(customers={"pct": {}})
        self.assertLess(fewer["score"], full["score"])

    def test_missing_figures_are_not_ranked(self):
        result = self.analyse(years=[], customers={"pct": {}}, contingent_liabilities=None)
        self.assertIsNone(result["score"])


class BalanceSheetTableTests(unittest.TestCase):
    def test_every_row_the_page_shows_is_sent(self):
        page = (Path(__file__).parents[2] / "frontend/src/components/BalanceSheetAnalysis.tsx").read_text(encoding="utf-8")
        shown = re.findall(r"^  (\w+): \"", page.split("const FIELDS")[1].split("};")[0], re.M)
        self.assertGreater(len(shown), 10)
        self.assertLessEqual(set(shown), set(balance_sheet.TABLE_FIELDS))


class MarketTests(unittest.TestCase):
    def test_move_is_matched_to_its_cause(self):
        kinds = [market_trends.judge_move(*m)["kind"] for m in ((0.1, 0.0, 0.0), (-3.0, -2.0, 0.0), (4.0, 0.1, 3.0), (6.0, 0.2, -1.0), (6.0, None, None))]
        self.assertEqual(kinds, ["quiet", "market", "industry", "own", "own"])

    def test_vanished_companies_join_the_record(self):
        dates = pd.bdate_range("2012-01-02", periods=20)
        frame = pd.DataFrame({"LIVE": 1.0}, index=dates)
        joined = signal_engine.add_vanished(frame, frame)["close"]
        self.assertEqual(list(joined.index), list(dates))
        self.assertGreater(sum(c.startswith("gone:") for c in joined.columns), 100)


class OwnerOptionTests(unittest.TestCase):
    def past(self, daily, nifty=0.0):
        """Forty identical stocks, always 20% below their average, moving at a steady rate."""
        days = 400
        close = np.repeat((100 * (1 + daily) ** np.arange(days))[:, None], 40, axis=1)
        return {"close": close, "gap": np.full_like(close, -20.0), "risk": np.full_like(close, 0.4), "usable": np.ones_like(close, dtype=bool),
                "nifty": 100 * (1 + nifty) ** np.arange(days)}

    def judged(self, target=5.0, **kwargs):
        past = self.past(**kwargs)
        return owner_options.judge(past, owner_options.find_cases(past, -20.0, 0.4), target)

    def test_steady_fall_means_sell(self):
        result = self.judged(daily=-0.003)
        self.assertEqual(result["best"], "sell")
        self.assertEqual(result["wait"][2]["reached_pct"], 0)
        self.assertEqual(result["after"][2]["lower_pct"], 100)

    def test_steady_rise_means_hold(self):
        result = self.judged(daily=0.003)
        self.assertEqual(result["best"], "hold")
        self.assertEqual([w["reached_pct"] for w in result["wait"]], [0, 0, 100])  # 5% takes 17 days

    def test_same_as_the_nifty_is_a_tie(self):
        self.assertEqual(self.judged(daily=0.0005, nifty=0.0005)["best"], "tie")

    def test_different_risk_is_not_a_similar_case(self):
        self.assertEqual(len(owner_options.find_cases(self.past(0.0), -20.0, 0.9)["rows"]), 0)


class ProfitTests(unittest.TestCase):
    def test_ac_line_that_disagrees_is_not_used(self):
        main = [{"date": f"{y}-03-31", "revenue": 100.0, "net_income": 10.0, "interest": None} for y in (2024, 2025)]
        second = {"2023-03-31": {"revenue": 90.0, "net_income": 9.0}, "2024-03-31": {"revenue": 100.0, "net_income": 15.0}, "2025-03-31": {"revenue": 100.0, "net_income": 10.0}}
        trusted = profit_analysis.trusted_fields({y["date"]: y for y in main}, second)
        self.assertTrue(trusted["revenue"])
        self.assertFalse(trusted["net_income"])
        self.assertEqual([r["date"] for r in profit_analysis.combine(main, second)], ["2024-03-31", "2025-03-31"])

    def test_change_in_profit_adds_up(self):
        before = {"revenue": 100.0, "net_income": 10.0, "pretax_income": 14.0, "interest": 2.0, "depreciation": 4.0}
        after = {"revenue": 130.0, "net_income": 11.0, "pretax_income": 15.0, "interest": 5.0, "depreciation": 5.0}
        self.assertAlmostEqual(sum(p["amount"] for p in profit_analysis.explain_change(before, after)), 1.0)


class SnowflakeTests(unittest.TestCase):
    def test_missing_figure_is_unknown_and_not_a_fail(self):
        checks = [snowflake.check("A", 10, 5, True, "10", "5", ""), snowflake.check("B", 1, 5, True, "1", "5", ""), snowflake.check("C", None, 5, True, "", "5", "No figure.")]
        self.assertEqual([c["status"] for c in checks], ["pass", "fail", "unknown"])
        side = snowflake.side(checks * 2)
        self.assertEqual((side["passed"], side["known"], side["score"]), (2, 4, 3.0))


class AlertTests(unittest.TestCase):
    def test_rsi_extremes(self):
        self.assertGreater(price_alerts.rsi(pd.Series(np.arange(100, 200.0))), 99)
        self.assertLess(price_alerts.rsi(pd.Series(np.arange(200, 100.0, -1))), 1)

    def test_volume_is_compared_with_the_days_before(self):
        self.assertEqual(price_alerts.volume_ratio(pd.Series([100.0] * 20 + [300.0])), 3.0)

    def test_impossible_levels_are_refused(self):
        for condition, level in (("RSI_ABOVE", 120), ("PRICE_ABOVE", 0), ("OTHER", 5)):
            with self.assertRaises(ValueError):
                price_alerts.create("A.NS", condition, level)


class SearchTests(unittest.TestCase):
    def test_common_searches_find_the_right_company_first(self):
        for query, ticker in (("infosys", "INFY.NS"), ("tcs", "TCS.NS"), ("laurus la", "LAURUSLABS.NS"), ("hdfc bank", "HDFCBANK.NS")):
            found = [r["ticker"] for r in stock_search.search(query)]
            self.assertIn(ticker, found[:1], f"{query}: {found[:3]}")


if __name__ == "__main__":
    unittest.main()
