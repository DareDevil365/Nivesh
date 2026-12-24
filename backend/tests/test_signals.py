"""Offline checks of the ranking rule, filings, balance sheet reading, cross-checks and IPO parsing."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import numpy as np
import pandas as pd

from services import ac_client, balance_sheet, filings, ipo_service, nse_client, official_results, price_store
from services import signal_engine as se
from tests.test_calculations import year


def market(days=900, **paths):
    """Prices that compound daily at the given rate, with a little noise, and enough volume to be eligible."""
    dates = pd.bdate_range("2020-01-01", periods=days)
    noise = np.where(np.arange(days) % 2, 0.004, -0.004)
    close = pd.DataFrame({n: 100 * np.cumprod(1 + r + noise) for n, r in paths.items()}, index=dates)
    return close, pd.DataFrame(1e7, index=dates, columns=close.columns)


class RankingTests(unittest.TestCase):
    def test_only_uptrends_are_ranked_best_first(self):
        score = se.compute_factors(*market(FAST=0.002, SLOW=0.0005, DOWN=-0.001))["score"].iloc[-1]
        self.assertEqual(list(score.dropna().sort_values(ascending=False).index), ["FAST", "SLOW"])

    def test_thinly_traded_stock_is_not_eligible(self):
        close, volume = market(BIG=0.001, SMALL=0.001)
        volume["SMALL"] = 10.0
        eligible = se.compute_factors(close, volume)["eligible"].iloc[-1]
        self.assertTrue(eligible["BIG"])
        self.assertFalse(eligible["SMALL"])

    def test_unadjusted_split_is_excluded_for_a_year_only(self):
        close, volume = market(A=0.001, B=0.001)
        close.iloc[-100:, 0] /= 2
        self.assertTrue(se.compute_factors(close, volume)["jumped"].iloc[-1]["A"])
        close, volume = market(A=0.001, B=0.001)
        close.iloc[-400:, 0] /= 2
        self.assertFalse(se.compute_factors(close, volume)["jumped"].iloc[-1]["A"])

    def test_ranking_never_uses_later_prices(self):
        close, volume = market(A=0.001, B=0.0008)
        before = se.compute_factors(close.iloc[:600], volume.iloc[:600])["score"].iloc[-1]
        changed = close.copy()
        changed.iloc[600:] *= 5
        after = se.compute_factors(changed, volume)["score"].iloc[599]
        pd.testing.assert_series_equal(before, after)

    def test_pick_keeps_holdings_until_they_leave_the_wider_list(self):
        ranked = [f"S{i}" for i in range(100)]
        chosen = se.pick(ranked, ["S59", "S60", "GONE"])
        self.assertEqual(len(chosen), se.TOP_N)
        self.assertIn("S59", chosen)
        self.assertNotIn("S60", chosen)
        self.assertNotIn("GONE", chosen)

    def test_rule_charges_costs_and_leaves_empty_places_in_cash(self):
        close, volume = market(UP=0.001)
        factors = se.compute_factors(close, volume)
        runs = se.run_rule(factors, close["UP"], start="2021-06-01")
        ends = close["UP"].groupby(close.index.to_period("M")).tail(1)
        ends = ends[ends.index >= "2021-06-01"]
        first = ends.iloc[1] / ends.iloc[0] - 1
        self.assertAlmostEqual(runs["rule"].iloc[0], (first - se.COST_PER_SIDE) / se.TOP_N, places=9)

    def test_stats(self):
        dates = pd.date_range("2020-01-31", periods=24, freq="ME")
        flat = pd.Series([0.10] + [0.0] * 11 + [-0.10] + [0.0] * 11, index=dates)
        result = se.stats(flat, taxed_yearly=True)
        self.assertEqual(result["worst_fall_pct"], -10.0)
        self.assertAlmostEqual(result["after_tax_pct"], ((1.08 * 0.9) ** 0.5 - 1) * 100, places=1)

    def test_loss_is_carried_forward_before_tax(self):
        dates = pd.date_range("2020-01-31", periods=24, freq="ME")
        recovered = pd.Series([-0.5] + [0.0] * 11 + [1.0] + [0.0] * 11, index=dates)
        self.assertEqual(se.stats(recovered, taxed_yearly=True)["after_tax_pct"], 0.0)

    def test_decisions(self):
        cases = [((90, 100, 1, True), "sell"), ((120, 100, 61, True), "replace"), ((120, 100, None, True), "replace"),
                 ((102, 100, 5, True), "watch"), ((120, 100, 60, True), "hold"), ((120, 100, None, False), "hold"),
                 ((120, None, None, True), "unknown"), ((90, 100, 1, True, True), "unknown")]
        for args, action in cases:
            with self.subTest(args=args):
                self.assertEqual(se.decide(*args)["action"], action)


class PriceStoreTests(unittest.TestCase):
    def test_failed_downloads_keep_their_older_prices(self):
        def frames(**columns):
            frame = pd.DataFrame(columns)
            return {"close": frame, "volume": frame}

        merged = price_store.fill_missing(frames(A=[1, 2]), frames(A=[9, 9], B=[3, 4]))
        self.assertEqual(merged["close"].to_dict("list"), {"A": [1, 2], "B": [3, 4]})


class FilingTests(unittest.TestCase):
    def test_categories(self):
        cases = {
            ("Bagging/Receiving of orders/contracts", ""): "contract", ("Resignation of Director/KMP/SMP", ""): "risk",
            ("Corporate Insolvency Resolution Process", ""): "risk", ("Trading Window", "closure for financial results"): "routine",
            ("Outcome of Board Meeting", ""): "results", ("Dividend", ""): "capital", ("Acquisition", ""): "deal",
            ("Analysts/Institutional Investor Meet/Con. Call Updates", "about Schedule of meet"): "routine",
            ("General Updates", "nothing special"): "other",
        }
        for (kind, text), expected in cases.items():
            with self.subTest(kind=kind):
                self.assertEqual(filings.categorize(kind, text), expected)

    def test_only_nse_files_can_be_downloaded(self):
        for url in ("https://example.com/a.pdf", "http://nsearchives.nseindia.com/a.pdf", "file:///etc/passwd",
                    "https://nsearchives.nseindia.com.evil.com/a.pdf", "https://nsearchives.nseindia.com@evil.com/a.pdf"):
            with self.subTest(url=url), patch.object(nse_client.httpx, "stream", side_effect=AssertionError("fetched")):
                with self.assertRaisesRegex(ValueError, "Only filings hosted by the NSE"):
                    nse_client.download_filing(url)

    def test_symbols_are_validated(self):
        self.assertEqual(nse_client.bare_symbol("m&m.ns"), "M&M")
        for bad in ("../x", "A B", "", "TCS?x=1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                nse_client.bare_symbol(bad)


class BalanceSheetTests(unittest.TestCase):
    def status(self, now, before=None, sector=""):
        return {f["title"]: f["status"] for f in balance_sheet.analyse([now, before or year(date="2025-03-31")], sector)}

    def test_warnings(self):
        found = self.status(year(receivables=200.0, operating_cash_flow=20.0, current_liabilities=900.0, shares=12.0))
        for title in ("Unpaid customer bills", "Cash behind profit", "Short-term bills", "Dilution"):
            self.assertEqual(found[title], "bad", title)

    def test_missing_figures_are_skipped_and_banks_get_fewer_checks(self):
        blank = {k: None for k in year() if k != "date"}
        self.assertEqual(balance_sheet.analyse([year(**blank), year()]), [])
        self.assertNotIn("Short-term bills", self.status(year(), sector="Financial Services"))

    def test_table_is_in_crore(self):
        self.assertEqual(balance_sheet.table([year(revenue=5e7)], {"2026-03-31": 2.0})[0]["revenue"], 10.0)


class CrossCheckTests(unittest.TestCase):
    def test_two_percent_tolerance_and_mismatch(self):
        result = ac_client.compare([year()], {"2026-03-31": {"revenue": 1015.0, "equity": 1300.0}})
        self.assertEqual((result["checked"], result["matched"]), (2, 1))
        self.assertEqual(result["mismatches"][0]["field"], "equity")

    def test_inventory_is_never_read(self):
        self.assertNotIn("inventory", ac_client.FIELDS)

    def test_second_source_is_asked_every_time(self):
        with patch.object(ac_client.settings, "AC_API_KEY", "test"), \
                patch.object(ac_client.settings, "AC_API_BASE_URL", "https://example.test"), \
                patch.object(ac_client, "_fetch", return_value=[{"date": "2026-03-31", "revenue": "1000"}]) as fetch:
            ac_client.cross_check("X.NS", [year()])
            ac_client.cross_check("X.NS", [year()])
        self.assertEqual(fetch.call_count, 2)

    def test_official_file_uses_the_full_year_and_company_total(self):
        xml = b"""<x xmlns:i="urn:i"><i:context id="Q"><p><startDate>2026-01-01</startDate><endDate>2026-03-31</endDate></p></i:context>
        <i:context id="Y"><p><startDate>2025-04-01</startDate><endDate>2026-03-31</endDate></p></i:context>
        <i:context id="S"><e><explicitMember>seg</explicitMember></e><p><startDate>2025-04-01</startDate><endDate>2026-03-31</endDate></p></i:context>
        <i:context id="D"><p><instant>2026-03-31</instant></p></i:context>
        <i:RevenueFromOperations contextRef="Q">10</i:RevenueFromOperations><i:RevenueFromOperations contextRef="S">20</i:RevenueFromOperations>
        <i:RevenueFromOperations contextRef="Y">40</i:RevenueFromOperations><i:Assets contextRef="D">90</i:Assets></x>"""
        self.assertEqual(official_results.parse_year(xml, "2026-03-31"), {"revenue": 40.0, "total_assets": 90.0})


class IpoTests(unittest.TestCase):
    def test_price_range(self):
        self.assertEqual(ipo_service.price_range("Rs.1,129 to Rs.1,136.50"), [1129.0, 1136.5])
        self.assertEqual(ipo_service.price_range("   425"), [425.0, 425.0])
        self.assertIsNone(ipo_service.price_range("-"))

    def test_offer_for_sale_only(self):
        self.assertTrue(ipo_service._issue({"issueType": "Offer for Sale"})["only_existing_owners_selling"])
        self.assertFalse(ipo_service._issue({"issueType": "Offer for Sale + Fresh Issue"})["only_existing_owners_selling"])


if __name__ == "__main__":
    unittest.main()
