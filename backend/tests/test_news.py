import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from services import news_store, news_timeline, press

STOCKS = {f"{s}.NS": {"name": n} for s, n in {
    "BEL": "Bharat Electronics Limited", "BHEL": "Bharat Heavy Electricals Limited", "CEINSYS": "Ceinsys Tech Limited",
    "HEROMOTOCO": "Hero MotoCorp Limited", "LICI": "Life Insurance Corporation Of India", "BSE": "BSE Limited"}.items()}


def story(title, source="Mint", when="2026-12-23T10:00:00+05:30"):
    return {"title": title, "source": source, "url": f"https://x/{title}/{source}", "published": when}


def notice(number, kind, text, summary=None, when="21-Dec-2026 10:00:00"):
    return {"seq_id": number, "desc": kind, "attchmntText": text, "voiceSummary": summary, "an_dt": when, "symbol": "ACME", "sm_name": "Acme"}


class PressTests(unittest.TestCase):
    def test_feed_is_cleaned(self):
        def item(title, link="https://news.google.com/x"):
            return f"<item><title>{title} - Mint</title><link>{link}</link><pubDate>Wed, 23 Dec 2026 20:00:00 GMT</pubDate><source>Mint</source></item>"
        feed = f"<rss>{item('Acme wins order')}{item('Acme World 25K marathon results')}{item('Acme bad link', 'javascript:alert(1)')}</rss>"
        items = press.parse_feed(feed.encode())
        self.assertEqual([(i["title"], i["published"]) for i in items], [("Acme wins order", "2026-12-24T01:30:00+05:30")])

    def test_short_name(self):
        self.assertEqual(press.short_name("Tata Motors Ltd (Commercial Vehicles)"), "Tata Motors")

    def test_labels(self):
        for title, source, label in [
            ("Adani in talks with IndiGo co-founder, sources say", "Mint", "rumour"), ("Acme may sell cement unit", "Blog", "rumour"),
            ("Acme wins Rs 500 crore order", "Reuters", "reported"), ("Acme wins Rs 500 crore order", "scanx.trade", "other"),
            ("Acme clarifies report of being in talks to buy Zed", "Mint", "reported"), ("Acme finds new revenue sources", "Mint", "reported"), ("Acme shares may rise 10%, says broker", "Mint", "reported")]:
            self.assertEqual(press.classify(title, source), label, title)

    def test_company_matching(self):
        with patch.object(press, "get_all_stocks", return_value=STOCKS):
            bel = press.company_names("BEL", "Bharat Electronics Limited")
            lic = press.company_names("LICI", "Life Insurance Corporation Of India")
            self.assertEqual(press.company_names("CEINSYS", "Ceinsys Tech Limited")["hint"], ["Ceinsys"])
        self.assertEqual(bel["hint"], [])  # Bharat is shared by several companies
        for title, expected in [("BEL bags new order", True), ("Bharat Electronics up 3%", True), ("BHEL bags order", False), ("Alarm bel rings", False)]:
            self.assertEqual(press.mentions(title, "BEL", bel["sure"]), expected, title)
        self.assertTrue(press.mentions("LIC raises stake", "LICI", lic["sure"]))
        self.assertFalse(press.mentions("Sensex: BSE index ends higher", "BSE", []))

    def test_same_story_is_shown_once_with_the_known_paper(self):
        merged = press.merge_stories([
            story("Acme wins large order from Railways", "scanx.trade", "2026-12-23T08:00:00+05:30"),
            story("Acme wins a large order from Railways", "Mint"), story("Acme wins large order from Railways", "Mint", "2026-11-01T08:00:00+05:30")])
        self.assertEqual([(m["source"], m["also_in"]) for m in merged if m["published"] > "2026-12"], [("Mint", 1)])
        self.assertEqual(len(merged), 2)

    def test_finished_period_is_searched_once(self):
        with TemporaryDirectory() as folder, patch.object(news_store, "PATH", Path(folder) / "news.db"), \
                patch.object(press, "_google", return_value=[story("Acme wins")]) as google:
            for _ in range(2):
                press.cache_manager.lru.cache.clear()
                press.search_window("ACME.NS", ["Acme"], date(2025, 1, 1), date(2025, 4, 1))
            self.assertEqual(google.call_count, 1)
            self.assertEqual(len(news_store.load("ACME.NS", "2025-01-01", "2027-01-01")), 1)
            self.assertEqual(news_store.load("", "2025-01-01", "2027-01-01"), [])

    def test_refused_search_keeps_saved_stories(self):
        with TemporaryDirectory() as folder, patch.object(news_store, "PATH", Path(folder) / "news.db"), \
                patch.object(press, "get_all_stocks", return_value=STOCKS), patch.object(press, "_google", side_effect=press.SearchPaused("no")):
            news_store.save("BEL.NS", [story("BEL wins order", when="2025-02-01T10:00:00+05:30")])
            result = press.get_press("BEL.NS", "Bharat Electronics Limited", date(2025, 1, 1), date(2025, 4, 1))
        self.assertEqual((len(result["items"]), len(result["problems"])), (1, 1))


class TimelineTests(unittest.TestCase):
    ASK = "The Exchange has sought clarification from Acme with respect to recent news item captioned Acme in talks to buy Zed, sources say.  The response from the Company is {}."

    def test_rumour_replies(self):
        items = news_timeline.official_items([
            notice(1, "News Verification", self.ASK.format("awaited")), notice(2, "News Verification", self.ASK.format("attached"), "Acme is not aware of any talks."),
            notice(3, "Rumour Verification - Regulation 30(11)", "x", "These reports are false and baseless."),
            notice(4, "News Verification", "The Exchange has sought clarification from Acme with respect to recent news item captioned Acme raid. The response from the Company is awaited.")])
        self.assertEqual([(i["id"], i["status"]) for i in items], [("nse-2", "replied"), ("nse-3", "denied"), ("nse-4", "asked")])
        news = {"id": "u", "title": "Acme in talks to buy Zed, sources say", "status": "rumour"}
        news_timeline.link_replies([news, *items])
        self.assertEqual(news["reply"]["status"], "replied")

    def test_coming_up_leaves_out_the_past(self):
        def api(path, query, ttl):
            if "board" in path:
                return [{"bm_date": "29-Jan-2027", "bm_desc": "Acme has informed the Exchange about Board Meeting to be held on 29-Jan-2027 to inter-alia consider results ."},
                        {"bm_date": "30-Oct-2026", "bm_desc": "old"}]
            return [{"exDate": "30-Dec-2026", "subject": "Dividend - Rs 3"}, {"exDate": "-", "subject": "x"}]
        with patch.object(news_timeline.nse_client, "_api", side_effect=api):
            events = news_timeline.coming_up("ACME", date(2026, 12, 24))
        self.assertEqual([(e["date"], e["text"]) for e in events], [("2026-12-30", "Dividend - Rs 3"), ("2027-01-29", "Consider results")])

    def test_older_periods_are_calendar_quarters(self):
        self.assertEqual(news_timeline._previous_start(date(2026, 11, 1)), date(2026, 10, 1))
        self.assertEqual(news_timeline._previous_start(date(2026, 1, 1)), date(2025, 10, 1))

    def test_surge(self):
        today = date.today()
        quiet = [str(today - timedelta(days=i * 3)) for i in range(20)]
        self.assertFalse(news_timeline.is_surge(quiet))
        self.assertTrue(news_timeline.is_surge([str(today)] * 15 + quiet))
        self.assertFalse(news_timeline.is_surge([str(today - timedelta(days=60))] * 20))


if __name__ == "__main__":
    unittest.main()
