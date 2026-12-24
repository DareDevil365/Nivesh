"""Offline checks of the insider trade reader."""
import unittest

from services import insider_trades as it

XML = """<x xmlns:b="http://b"><b:Symbol contextRef="MainI">ABC</b:Symbol>{}</x>"""


def person(ref, how="Market Purchase", kind="Equity", name="A Sharma", before="0.05", value="1000000"):
    fields = {"NameOfThePerson": name, "CategoryOfPerson": "Promoter Group", "TypeOfInstrument": kind, "ModeOfAcquisitionOrDisposal": how,
              "SecuritiesAcquiredOrDisposedNumberOfSecurity": "1000", "SecuritiesAcquiredOrDisposedValueOfSecurity": value,
              "SecuritiesHeldPriorToAcquisitionOrDisposalPercentageOfShareholding": before}
    return "".join(f'<b:{k} contextRef="{ref}">{v}</b:{k}>' for k, v in fields.items())


class FilingTests(unittest.TestCase):
    def read(self, *people):
        return it.parse_filing(XML.format("".join(people)).encode(), "2026-12-23T09:00:00")

    def test_people_in_one_filing_stay_separate(self):
        trades = self.read(person("D1"), person("D2", how="Market Sale", name="B Rao"))
        self.assertEqual([(t["person"], t["buy"], t["before_pct"], t["promoter"]) for t in trades], [("A Sharma", True, 5.0, True), ("B Rao", False, 5.0, True)])

    def test_gifts_options_and_other_securities_are_left_out(self):
        self.assertEqual(self.read(person("D1", how="ESOP"), person("D2", how="Gift"), person("D3", kind="Warrants")), [])

    def test_percentage_typed_as_a_whole_number(self):
        self.assertEqual(self.read(person("D1", before="8.9"))[0]["before_pct"], 8.9)

    def test_old_list(self):
        row = {"date": "29-Feb-2024 22:27", "acqMode": "Market Sale", "acqName": "M J", "personCategory": "-", "secType": "Equity Shares", "secAcq": "40000",
               "secVal": "29089326", "befAcqSharesPer": "0.01", "afterAcqSharesPer": "0", "acqtoDt": "29-Feb-2024"}
        trade = it.parse_old([row, {**row, "acqMode": "Pledge Creation"}])
        self.assertEqual([(t["filed"], t["traded"], t["role"], t["buy"], t["before_pct"]) for t in trade], [("2024-02-29", "2024-02-29", "Insider", False, 0.01)])


class BuyingTests(unittest.TestCase):
    def trade(self, name, value, buy=True, shares=100.0):
        return {"person": name, "value": value, "buy": buy, "shares": shares}

    def test_only_net_buyers_are_counted(self):
        result = it.net_buyers([self.trade("A. Shah", 50), self.trade("a shah", 30), self.trade("B", 40), self.trade("B", 90, buy=False)])
        self.assertEqual(result, {"net": 30, "buyers": 1})

    def test_mistyped_value_is_worked_out(self):
        self.assertEqual(it.checked_value(self.trade("A", 9e9), 50.0)["value"], 5000)
        self.assertEqual(it.checked_value(self.trade("A", 6000), 50.0)["value"], 6000)

    def test_corrected_filings_are_dropped(self):
        rows = [{"appId": "2", "prevAppId": "1"}, {"appId": "1", "prevAppId": None}]
        self.assertEqual([r["appId"] for r in it.newest_versions(rows)], ["2"])


if __name__ == "__main__":
    unittest.main()
