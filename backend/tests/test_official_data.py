import unittest

from services import behavior_engine, quarterly, shareholding, trade_files


def holding(suffix, **values):
    return ("<x>" + "".join(f'<ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="{k}{suffix}">{v}</ShareholdingAsAPercentageOfTotalNumberOfShares>'
                            for k, v in values.items()) + "</x>").encode()


class ShareholdingTests(unittest.TestCase):
    def test_new_and_old_files_give_the_same_percentages(self):
        expected = {"promoter": 51.14, "foreign": 16.98, "domestic": 21.88, "public": 10.0}
        new = holding("_ContextI", ShareholdingOfPromoterAndPromoterGroup=0.5114, InstitutionsForeign=0.1698, InstitutionsDomestic=0.2188, NonInstitutions=0.1, PublicShareholding=0.4886)
        old = holding("I", ShareholdingOfPromoterAndPromoterGroup=51.14, InstitutionsForeign=16.98, InstitutionsDomestic=21.88, NonInstitutions=10, PublicShareholding=48.86)
        self.assertEqual(shareholding.parse_holding(new), expected)
        self.assertEqual(shareholding.parse_holding(old), expected)

    def test_files_without_the_split_are_not_guessed(self):
        self.assertIsNone(shareholding.parse_holding(holding("I", PublicShareholding=48.86, NonInstitutions=10, ShareholdingOfPromoterAndPromoterGroup=51.14)))

    def test_company_without_funds(self):
        result = shareholding.parse_holding(holding("_ContextI", PublicShareholding=0.34, NonInstitutions=0.34, ShareholdingOfPromoterAndPromoterGroup=0.66))
        self.assertEqual(result, {"promoter": 66, "foreign": 0, "domestic": 0, "public": 34})


class QuarterTests(unittest.TestCase):
    def test_only_the_quarter_column_is_read(self):
        def context(name, start, extra=""):
            return f"<context id='{name}'><period><startDate>{start}</startDate><endDate>2024-12-31</endDate></period>{extra}</context>"
        xml = ("<x>" + context("FourD", "2024-10-01") + context("OneD", "2024-10-01") + context("Seg", "2024-10-01", "<explicitMember>a</explicitMember>")
               + "<RevenueFromOperations contextRef='FourD'>900</RevenueFromOperations><RevenueFromOperations contextRef='Seg'>1</RevenueFromOperations>"
               + "<RevenueFromOperations contextRef='OneD'>300</RevenueFromOperations></x>").encode()
        self.assertEqual(quarterly.parse_quarter(xml, "2024-12-31"), {"RevenueFromOperations": 300.0})
        self.assertEqual(quarterly.parse_quarter(xml, "2024-09-30"), {})

    def test_profit_left_at_zero_uses_the_total(self):
        figures = {"RevenueFromOperations": 1e9, "ProfitOrLossAttributableToOwnersOfParent": 0.0, "ProfitLossForPeriod": 1e7}
        table = quarterly.build_table({"2026-03-31": figures}, ["2026-03-31"])
        self.assertEqual(next(r["values"] for r in table["rows"] if r["metric"] == "Net Profit"), [1])

    def test_lender_that_is_not_a_bank_uses_the_company_layout(self):
        table = quarterly.build_table({"2026-03-31": {"InterestEarned": 9e8, "RevenueFromOperations": 1e9}}, ["2026-03-31"])
        self.assertEqual([r["metric"] for r in table["rows"]], ["Sales"])

    def test_missing_quarter_stays_empty(self):
        ends = quarterly.last_quarters("2026-03-31", 4)
        self.assertEqual(ends, ["2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31"])
        figures = {"RevenueFromOperations": 1e9, "Expenses": 8e8, "FinanceCosts": 5e7, "DepreciationDepletionAndAmortisationExpense": 5e7,
                   "ProfitBeforeTax": 2e8, "TaxExpense": 5e7, "ProfitLossForPeriod": 1.5e8}
        table = quarterly.build_table({ends[0]: figures, ends[3]: figures}, ends)
        rows = {r["metric"]: r["values"] for r in table["rows"]}
        self.assertEqual(table["missing"], ["Sep 2025", "Dec 2025"])
        self.assertEqual(rows["Sales"], [100, None, None, 100])
        self.assertEqual((rows["Expenses"][3], rows["Operating Profit"][3], rows["OPM %"][3], rows["Tax %"][3], rows["Net Profit"][3]), (70, 30, 30, 25, 15))


class TradeFileTests(unittest.TestCase):
    HEAD = "symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time\n"

    def row(self, side, qty, price, when, stock="TCS", segment="EQ"):
        return f"{stock},X,{when[:10]},NSE,{segment},EQ,{side},false,{qty},{price},1,1,{when}\n"

    def test_zerodha_orders_are_paired_oldest_first(self):
        result = trade_files.read_trades(self.HEAD + self.row("sell", 15, 120, "2026-03-01T10:00:00")
                                         + self.row("buy", 10, 100, "2026-01-01T10:00:00") + self.row("buy", 10, 110, "2026-02-01T10:00:00"))
        self.assertEqual([(t["buy_date"], t["qty"], t["buy_price"], t["sell_price"]) for t in result["trades"]],
                         [("2026-01-01", 10, 100, 120), ("2026-02-01", 5, 110, 120)])
        self.assertIn("still hold", " ".join(result["notes"]))

    def test_nothing_is_invented(self):
        result = trade_files.read_trades(self.HEAD + self.row("sell", 5, 120, "2026-03-01T10:00:00") + self.row("buy", 5, "", "2026-01-01T10:00:00")
                                         + self.row("buy", 5, 90, "2026-01-01T10:00:00", "NIFTYFUT", "FO"))
        self.assertEqual(result["trades"], [])
        notes = " ".join(result["notes"])
        for text in ("1 row was skipped", "without a matching buy", "futures, options"):
            self.assertIn(text, notes)

    def test_same_day_short_trade(self):
        result = trade_files.read_trades(self.HEAD + self.row("sell", 5, 120, "2026-03-01T10:00:00") + self.row("buy", 5, 110, "2026-03-01T14:00:00"))
        self.assertEqual([(t["buy_price"], t["sell_price"]) for t in result["trades"]], [(110, 120)])

    def test_order_history_with_lines_above_and_total_value(self):
        text = ('Name,Someone\n\nStock name,Symbol,ISIN,Type,Quantity,Value,Exchange,Order Id,Execution date and time,Order status\n'
                'Tata,TCS,X,BUY,10,"25,000",NSE,1,05-06-2026 09:30 AM,Executed\nTata,TCS,X,SELL,10,"26,000",NSE,2,07-06-2026 09:30 AM,Executed\n'
                'Tata,TCS,X,BUY,10,"25,000",NSE,3,08-06-2026 09:30 AM,Cancelled\n')
        result = trade_files.read_trades(text)
        self.assertEqual(result["trades"], [{"ticker": "TCS", "buy_date": "2026-06-05", "sell_date": "2026-06-07", "qty": 10, "buy_price": 2500, "sell_price": 2600}])
        self.assertEqual(result["notes"], [])

    def test_completed_list_and_unknown_file(self):
        result = trade_files.read_trades("Stock Name,ISIN,Buy Date,Buy Price,Sell Date,Sell Price,Quantity\nACME,X,01/02/2026,100,03/02/2026,110,4\nBAD,X,01/02/2026,,03/02/2026,110,4\n")
        self.assertEqual([(t["buy_date"], t["sell_price"]) for t in result["trades"]], [("2026-02-01", 110)])
        with self.assertRaises(ValueError):
            trade_files.read_trades("a,b\n1,2\n")


class BehaviorTests(unittest.TestCase):
    def trade(self, buy, sell, bought, sold, qty=10):
        return {"ticker": "A", "buy_price": buy, "sell_price": sell, "buy_date": bought, "sell_date": sold, "qty": qty}

    def test_measures(self):
        result = behavior_engine.analyze_trades([
            self.trade(100, 110, "2026-01-01", "2026-01-05"), self.trade(100, 80, "2026-01-01", "2026-01-10"), self.trade(100, 110, "2026-01-11", "2026-01-15", 20)])
        self.assertEqual((result["disposition_score"], result["loss_aversion_ratio"], result["expectancy_pct"]), (2.0, 2.0, 0.0))
        self.assertEqual(result["revenge_score"], 33.3)

    def test_unknown_is_none_not_a_default(self):
        result = behavior_engine.analyze_trades([self.trade(100, 110, "2026-01-01", "2026-01-05")] * 2)
        self.assertIsNone(result["avg_loss_pct"])
        self.assertIsNone(result["disposition_score"])
        with self.assertRaises(ValueError):
            behavior_engine.analyze_trades([self.trade(100, 110, "2026-01-01", "2026-01-05")])


if __name__ == "__main__":
    unittest.main()
