"""Offline checks of the expert views: broker calls, story sorting, sources and the AI budget."""
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

import pandas as pd

from services import expert_views, local_store, press
from services.gemini_json import AIUnavailable, sourced_lines

STOCKS = {
    "BSE.NS": {"name": "BSE Limited"}, "RRKABEL.NS": {"name": "R R Kabel Limited"}, "HDFCBANK.NS": {"name": "HDFC Bank Limited"},
    "TATACAP.NS": {"name": "Tata Capital Limited"}, "TATASTEEL.NS": {"name": "Tata Steel Limited"},
}


class CallTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(expert_views.nse_client, "get_all_stocks", return_value=STOCKS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_reads_a_call(self):
        call = expert_views.read_call("Accumulate Apar Industries; target of Rs 17,818: Prabhudas Lilladher")
        self.assertEqual((call["company"], call["target"], call["broker"], call["tone"]), ("Apar Industries", 17818.0, "Prabhudas Lilladher", "positive"))
        self.assertIsNone(expert_views.read_call("Tata Motors shares: Nomura cuts target price to Rs 511"))

    def test_unclear_company_is_not_guessed(self):
        known = expert_views._tickers()
        self.assertEqual(expert_views.find_ticker("R R Kabel", known), "RRKABEL.NS")
        self.assertEqual(expert_views.find_ticker("BSE", known), "BSE.NS")
        self.assertIsNone(expert_views.find_ticker("Tata", known))

    def test_past_calls_are_measured(self):
        days = pd.bdate_range("2025-01-01", periods=300)
        close = pd.DataFrame({"BSE.NS": [100 + n * 0.1 for n in range(300)], "RRKABEL.NS": [100.0] * 300}, index=days)
        rows = [{"title": f"Buy {name}; target of Rs 120: {broker}", "published": "2025-01-06T10:00:00+05:30"} for name in ("BSE", "R R Kabel") for broker in ("A One", "B Two")]
        with patch.object(expert_views, "MIN_MEASURED", 4):
            result = expert_views.measure_calls(rows, close, pd.Series([1000.0 + n for n in range(300)], index=days))
        self.assertEqual((result["calls"], result["reached_pct"]), (4, 50))


class StoryTests(unittest.TestCase):
    def test_sorting(self):
        for title, kind in (("Emkay's top stock picks for 2027", "stocks"), ("Supreet Chemicals IPO opens: should you subscribe?", "ipos"),
                            ("Supreet Chemicals IPO opens on December 22", None), ("Banks may tighten security with OTPs in 2027", None),
                            ("MCX Zinc: experts see upside", None), ("India market outlook 2027: fund house favours digital", "outlook")):
            self.assertEqual(expert_views.sort_story(title), kind, title)

    def test_point_needs_its_article_and_numbers(self):
        articles = [{"title": "Cipla to gain from launches", "about": "Investec sees 12% growth", "source": "Mint", "url": "https://x", "published": "2026-12-20"}]
        points = [{"about": "Cipla", "text": "Investec sees 12% growth.", "articles": [1]}, {"about": "Cipla", "text": "Investec sees 25% growth.", "articles": [1]},
                  {"about": "Lupin", "text": "Good launches.", "articles": [1]}, {"about": "Cipla", "text": "Good launches.", "articles": [9]}]
        with patch.object(expert_views, "_tickers", return_value={}):
            result = expert_views.checked_points(points, articles)
        self.assertEqual([line["text"] for line in result["lines"]], ["Investec sees 12% growth."])
        self.assertEqual(result["sources"][0]["published"], "2026-12-20")


class SourceTests(unittest.TestCase):
    def test_only_sourced_parts_are_kept(self):
        text = "Intro ₹\n* **UBS:** Buy, ₹550. Reason: made up.\n* **Citi:** Sell\n"
        kept = "**UBS:** Buy, ₹550"
        start = text.encode().index(kept.encode())
        result = sourced_lines(text, {"groundingChunks": [{"web": {"uri": "https://a", "title": "a.in"}}],
                                      "groundingSupports": [{"segment": {"startIndex": start, "endIndex": start + len(kept.encode())}, "groundingChunkIndices": [0]}]})
        self.assertEqual(result["lines"], [{"text": "UBS: Buy, ₹550", "sources": [0]}])
        self.assertEqual(sourced_lines(text, {})["lines"], [])


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.store = {}
        for name, action in (("get", lambda kind, key: self.store.get((kind, key))), ("put", lambda kind, body, key: self.store.__setitem__((kind, key), body))):
            patcher = patch.object(local_store, name, side_effect=action)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(expert_views, "_question", return_value="?")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.asked = 0

    def ask(self, question):
        self.asked += 1
        return {"lines": [], "sources": [{"site": "a", "url": "https://a"}]}

    def test_a_saved_answer_is_reused(self):
        expert_views.read_views("stock", "BSE", self.ask)
        expert_views.read_views("stock", "BSE", self.ask)
        self.assertEqual(self.asked, 1)
        self.store[(expert_views.VIEW_KIND, "stock:BSE")]["read_at"] = (datetime.now(press.IST) - timedelta(days=5)).isoformat()
        expert_views.read_views("stock", "BSE", self.ask)
        self.assertEqual(self.asked, 2)

    def test_daily_limit(self):
        self.store[(expert_views.USE_KIND, str(date.today()))] = {"count": expert_views.DAILY_LIMIT}
        with self.assertRaises(AIUnavailable):
            expert_views.read_views("stock", "BSE", self.ask)
        self.assertEqual(self.asked, 0)


if __name__ == "__main__":
    unittest.main()
