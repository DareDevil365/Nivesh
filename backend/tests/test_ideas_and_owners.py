import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

from services import fair_ideas, foreign_money, industry_view
from services.big_investors import compare, investor, parse_holders
from services.verdict import judge_price, profit_trouble


def company(ticker, **changes):
    return {"ticker": ticker, "sector": "Industrials", "industry": "Steel", "pe": 15.0, "roe": 20.0, "roce": 20.0, "debt_equity": 0.2, "revenue_growth": 15.0, "eps_growth": 15.0, **changes}


class FairIdeaTests(unittest.TestCase):
    def tickers(self, rows, listed=None, below=()):
        names = [r["ticker"] for r in rows]
        snap = {"close": pd.Series({t: 80.0 if t in below else 120.0 for t in names}), "average": pd.Series(100.0, index=names), "eligible": pd.Series(True, index=names)}
        stocks = {t: {"listed": (listed or {}).get(t, "01-JAN-2010")} for t in names}
        return [r["ticker"] for r in fair_ideas.shortlist(rows, snap, stocks, date(2026, 12, 24))]

    def test_weak_dear_new_and_falling_companies_are_left_out(self):
        good = [company(f"G{i}") for i in range(10)]
        bad = [company("LOWROE", roe=5.0), company("DEBT", debt_equity=2.0), company("DEAR", pe=60.0), company("LOSS", pe=None), company("SHRINK", eps_growth=-5.0), company("NEW"), company("FALL")]
        found = self.tickers(good + bad, {"NEW": "01-JAN-2025"}, ("FALL",))
        self.assertEqual(sorted(found), sorted(r["ticker"] for r in good))

    def test_better_company_ranks_first_and_one_off_growth_earns_nothing_extra(self):
        rows = [company(f"G{i}") for i in range(10)] + [company("BEST", roe=35.0, roce=35.0, pe=9.0, eps_growth=30.0)]
        self.assertEqual(self.tickers(rows)[0], "BEST")
        table = fair_ideas.shortlist([company("A", eps_growth=60.0), company("B", eps_growth=9000.0)] + rows, {
            "close": pd.Series(120.0, index=["A", "B"] + [r["ticker"] for r in rows]), "average": pd.Series(100.0, index=["A", "B"] + [r["ticker"] for r in rows]),
            "eligible": pd.Series(True, index=["A", "B"] + [r["ticker"] for r in rows])}, {t: {"listed": "01-JAN-2010"} for t in ["A", "B"] + [r["ticker"] for r in rows]})
        growth = {r["ticker"]: r["growth"] for r in table}
        self.assertEqual(growth["A"], growth["B"])

    def test_bank_without_debt_figure_is_allowed(self):
        rows = [company(f"B{i}", sector="Financial Services", debt_equity=None, roce=None) for i in range(9)]
        self.assertEqual(len(self.tickers(rows)), 9)

    def test_accounts_can_overrule(self):
        verdict = lambda price, business: {"valuation": {"status": price}, "fundamentals": {"status": business}}  # noqa: E731
        self.assertTrue(fair_ideas.keep(verdict("fair", "strong")))
        self.assertFalse(fair_ideas.keep(verdict("expensive", "strong")))
        self.assertFalse(fair_ideas.keep(verdict("cheap", "weak")))
        self.assertFalse(fair_ideas.keep(verdict("unknown", "strong")))


def holding(ref, name, share, old=False):
    pair = (f"{ref}001D", f"{ref}001I") if old else (f"D_{ref}_Context15", f"{ref}_Context15")
    return f'<NameOfTheShareholder contextRef="{pair[0]}">{name}</NameOfTheShareholder><ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="{pair[1]}">{share}</ShareholdingAsAPercentageOfTotalNumberOfShares>'


class HolderTests(unittest.TestCase):
    TOTAL = '<ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="{}">{}</ShareholdingAsAPercentageOfTotalNumberOfShares>'

    def read(self, *parts, public="0.6"):
        return parse_holders(f"<x>{self.TOTAL.format('PublicShareholding_ContextI', public)}{''.join(parts)}</x>".encode())

    def test_institutions_only_and_above_one_percent(self):
        found = self.read(holding("MutualFundsOrUTI", "KOTAK FOCUSED FUND", 0.0235), holding("InsuranceCompanies", "SBI LIFE INSURANCE CO", 0.004),
                          holding("IndividualsOrHUF", "A PERSON", 0.05), holding("DetailsOfSharesHeldByNonResidentIndians", "ANOTHER PERSON", 0.06))
        self.assertEqual(found, [{"name": "Kotak Mutual Fund", "kind": "Mutual fund", "pct": 2.35}])

    def test_older_files_write_percent_directly(self):
        found = self.read(holding("DetailsOfSharesHeldByMutualFundsOrUti", "HDFC MUTUAL FUND - X", 3.1, old=True), public="60")
        self.assertEqual(found[0]["pct"], 3.1)

    def test_names_of_one_house_match(self):
        self.assertEqual(investor("NIPPON LIFE INDIA TRUSTEE LTD-A/C NIPPON INDIA NIF", "Mutual fund"), investor("CPSE ETF", "Mutual fund"))
        self.assertEqual(investor("NPS TRUST A/C UTI PENSION FUND", "Pension fund"), investor("HDFC PENSION FUND SCHEME", "Pension fund"))
        self.assertEqual(investor("Life Insurance Corporation of India", "Insurer"), "LIC (Life Insurance Corporation)")
        self.assertEqual(investor("LICI NEW ENDOWMENT PLUS", "Insurer"), "LIC (Life Insurance Corporation)")

    def test_changes(self):
        row = lambda name, pct: {"name": name, "kind": "Mutual fund", "pct": pct}  # noqa: E731
        found = {h["name"]: h["change"] for h in compare([row("A", 2.0), row("B", 3.0), row("C", 1.2)], [row("A", 2.05), row("B", 2.0), row("D", 1.5)])}
        self.assertEqual(found, {"A": "same", "B": "more", "C": "new", "D": "gone"})
        self.assertEqual(compare([row("A", 2.0)], None)[0]["change"], "unknown")


class ForeignMoneyTests(unittest.TestCase):
    def page(self, total):
        line = lambda cells: "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"  # noqa: E731
        def row(number, name, net):
            cells = [number, name] + ["0"] * 96
            cells[foreign_money.NET], cells[foreign_money.HELD] = net, "1,000"
            return line(cells)
        return line(["", "", "AUC as on A", "Net Investment X", "Net Investment December 01-15, 2026", "AUC as on B"]) + line(["Sr. No.", "Sectors"] + ["Equity"] * 96) \
            + "".join(row(str(n), f"S{n}", "-1,200") for n in range(1, 21)) + row("", "Grand Total", total)

    def test_reads_the_latest_column(self):
        found = foreign_money.parse_report(self.page("-24,000"))
        self.assertEqual((found["period"], found["items"]["S1"]), ("December 01-15, 2026", {"net": -1200.0, "held": 1000.0}))

    def test_refuses_figures_that_do_not_add_up(self):
        with self.assertRaises(ValueError):
            foreign_money.parse_report(self.page("5,000"))
        with self.assertRaises(ValueError):
            foreign_money.parse_report("<tr><td>changed</td></tr>")


    def test_company_is_matched_only_to_a_name_in_the_report(self):
        rows = [{"ticker": t, "industry": "Aerospace"} for t in ("A", "B", "C", "D")]
        stocks = {"A": {"industry": "Own words"}, "B": {"industry": "Capital Goods"}, "C": {"industry": "Capital Goods"}, "D": {"industry": "Chemicals"}}
        with patch.object(foreign_money, "get_all_stocks", return_value=stocks), patch.object(foreign_money, "get_market_table", return_value=rows):
            self.assertEqual(foreign_money.official_industry("A", {"Capital Goods", "Chemicals"}), "Capital Goods")
            self.assertEqual(foreign_money.official_industry("D", {"Capital Goods", "Chemicals"}), "Chemicals")
            self.assertIsNone(foreign_money.official_industry("A", set()))


class IndustryNewsTests(unittest.TestCase):
    def story(self, title, day=None, status="reported"):
        return {"title": title, "published": f"{day or date.today()}T10:00:00", "status": status, "url": title}

    def test_only_recent_reported_headlines_about_the_topic(self):
        rows = [self.story("Government raises steel import duty"), self.story("Government raises steel duty on imports again"), self.story("Steel ministry plan", "2020-01-01"),
                self.story("Cabinet clears airport"), self.story("Govt may ban steel", status="rumour"), self.story("Steel maker opens canteen")]
        self.assertEqual([r["title"] for r in industry_view.pick_headlines(rows, ["steel"], industry_view.POLICY)], ["Government raises steel import duty"])

    def test_failed_search_is_not_an_empty_answer(self):
        with patch.object(industry_view, "google_search", side_effect=industry_view.SearchPaused("no")):
            self.assertIsNone(industry_view._news("test:failed", "x", lambda r: r))
        with patch.object(industry_view, "google_search", return_value=[]):
            self.assertEqual(industry_view._news("test:empty", "x", lambda r: r), [])


class ProfitTroubleTests(unittest.TestCase):
    def years(self, *profits):
        return [{"date": f"{2026 - i}-03-31", "net_income": p, "equity": 100.0, "revenue": 100.0} for i, p in enumerate(profits)]

    def test_collapse_and_loss(self):
        self.assertIn("fell 97%", profit_trouble(None, self.years(1.5, 50.0, 48.0)))
        self.assertIn("loss last year", profit_trouble(None, self.years(-5.0, 50.0, 48.0)))
        self.assertIsNone(profit_trouble(20.0, self.years(45.0, 50.0, 48.0)))

    def test_almost_no_profit_is_never_called_undervalued(self):
        bands = {"pe_bands": {"current": 440.0, "median": 25.0, "years": 2}, "pb_bands": {"current": 1.0, "median": 2.0, "years": 2}, "reverse_dcf": {}}
        found = judge_price({"ticker": "X.NS", "sector": "Technology", "pe": None, "pb": 1.0, "current_price": 100.0}, self.years(1.0, 10.0, 10.0, 11.0), bands, [30.0] * 5)
        self.assertEqual((found["status"], found["usual_price"]), ("mixed", None))
        self.assertEqual([c["title"] for c in found["checks"]], ["P/B against its own past", "Price against an average year"])


if __name__ == "__main__":
    unittest.main()
