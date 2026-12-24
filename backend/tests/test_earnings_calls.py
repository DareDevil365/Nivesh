"""Offline checks of the results call reader."""
import unittest
from datetime import date, timedelta
from unittest.mock import patch

from services import earnings_calls as ec
from services.gemini_json import as_object

PAGES = [
    "Example Limited Q2 FY26 Earnings Conference Call. Moderator: Welcome to the call. Asha Rao: Thank you. For the camera business we expect revenue of INR 600 crores to INR 700 crores next year.",
    "Moderator: Next question. Ravi Shah: Can the camera business reach INR 900 crores of revenue by next year? Asha Rao: We will stay with our guidance for the full year EBITDA margin of 22.75% to 24%. Ravi Shah: Thanks.",
]
WHO = ["ASHA RAO"]


def item(quote, page, text="They set a goal.", **more):
    return {"text": text, "quote": quote, "page": page, **more}


class CheckTests(unittest.TestCase):
    def test_management_is_kept_and_the_questioner_is_not(self):
        self.assertTrue(ec.checked(item("we expect revenue of INR 600 crores to INR 700 crores", 1), PAGES, WHO))
        self.assertIsNone(ec.checked(item("Can the camera business reach INR 900 crores of revenue", 2), PAGES, WHO))

    def test_figures_must_be_in_the_quote(self):
        quote = "our guidance for the full year EBITDA margin of 22.75% to 24%"
        self.assertTrue(ec.checked(item(quote, 2, "FY26 margin of 22.75% to 24%."), PAGES, WHO))
        self.assertIsNone(ec.checked(item(quote, 2, "Margin of 25%."), PAGES, WHO))
        self.assertIsNone(ec.checked(item(quote, 2, "FY31 margin of 24%."), PAGES, WHO))
        self.assertIsNone(ec.checked(item("words that were never spoken by anyone", 2), PAGES, WHO))

    def test_subject_must_be_named_near_the_quote(self):
        quote = "we expect revenue of INR 600 crores"
        self.assertTrue(ec.about("camera business", quote, 1, PAGES))
        self.assertFalse(ec.about("display", quote, 1, PAGES))
        self.assertFalse(ec.about(None, quote, 1, PAGES))

    def test_code_decides_met_or_missed(self):
        goal = ec.goal({"low": 22.75, "high": 24, "unit": "%"}, "margin of 22.75% to 24%")
        raw = {"result": 21, "unit": "%", "same_measure_and_period": True}
        self.assertEqual(ec.verdict(goal, raw, "21% for the year"), "missed")
        self.assertEqual(ec.verdict(goal, {**raw, "result": 23}, "23% for the year"), "met")
        self.assertIsNone(ec.verdict(goal, {**raw, "same_measure_and_period": False}, "21% for the quarter"))
        self.assertIsNone(ec.verdict(goal, {**raw, "unit": "crore"}, "21 crore"))
        self.assertIsNone(ec.verdict(goal, {**raw, "result": 25}, "21% for the year"))
        self.assertEqual(ec.verdict({**goal, "lower_is_better": True}, {**raw, "result": 25}, "25%"), "missed")

    def test_units_and_missing_figures(self):
        self.assertEqual(ec.unit_of("INR crores"), ec.unit_of("Crore"))
        self.assertNotEqual(ec.unit_of("%"), ec.unit_of(None))
        self.assertEqual(ec.with_number({"text": "Margin guidance was cut."}, 22.75, 24.0, "%")["text"], "Margin guidance was cut (22.75 to 24%).")

    def test_short_names_are_not_everyday_words(self):
        page = ["Asha Rao: We think it will reach INR 500 crores of revenue in the coming year."]
        self.assertFalse(ec.about("IT business", "will reach INR 500 crores of revenue", 1, page))

    def test_exact_words_on_another_page_are_found(self):
        self.assertEqual(ec.find_quote("our guidance for the full year EBITDA margin", 40, PAGES), 2)

    def test_a_plain_figure_is_not_good_news(self):
        self.assertEqual(ec.kind_of({"kind": "good"}, "orders acquired this year total INR 7,334 crores"), "neutral")
        self.assertEqual(ec.kind_of({"kind": "good"}, "profit grew by 14.8%"), "good")
        self.assertEqual(ec.kind_of({"kind": "bad"}, "margins were hit"), "bad")

    def test_one_sentence_gives_one_target(self):
        rows = [item("order inflow of 25,000 crores", 1, "Orders of 25,000 crores."), item("including QRSAM 50,000 crores", 1, "Orders of 25,000 or 50,000 crores."), item("capex 1,200", 1, "Capex of 1,200 crores.")]
        self.assertEqual(ec.without_repeats(rows), [rows[0], rows[2]])

    def test_other_meetings_are_not_results_calls(self):
        self.assertTrue(ec.is_results_call(tuple(PAGES)))
        self.assertFalse(ec.is_results_call(("Transcript of the 12th Annual General Meeting. Quarterly results were good.",)))


class ListTests(unittest.TestCase):
    def test_picks_transcripts_and_the_call_a_year_before(self):
        def row(day, text="informed the Exchange about Transcript"):
            return {"an_dt": f"{day:%d-%b-%Y} 10:00:00", "attchmntText": text, "attchmntFile": "https://nsearchives.nseindia.in/a.pdf"}
        today = date(2026, 11, 5)
        calls = ec.list_calls([row(today - timedelta(days=d)) for d in (0, 90, 270, 368, 460)] + [row(today, "Link of Recording")])
        self.assertEqual(len(calls), 5)
        self.assertEqual([(today - ec._day(c)).days for c in ec.pick_earlier(calls, calls[0])], [368])

    def test_updates_go_to_their_target_and_call(self):
        call = {"filed": "2026-05-15", "url": "u"}
        pages, origin = ec.join_calls([(call, PAGES)])
        targets = [{"text": "a", "goal": None, "subject": "display"}, {"text": "b", "goal": ec.goal({"low": 20, "unit": "%"}, "20%"), "subject": "EBITDA margin"}]
        update = item("full year EBITDA margin of 22.75% to 24%", 2, target=2, result=24, unit="%", same_measure_and_period=True)
        found = ec.compared(targets, {"updates": [update, {**update, "target": 1}, {**update, "target": 9}]}, pages, origin, WHO)
        self.assertIsNone(found[0]["later"])
        self.assertEqual((found[1]["later"]["verdict"], found[1]["later"]["page"], found[1]["later"]["filed"]), ("met", 2, "2026-05-15"))

    def test_a_result_is_preferred_to_a_new_target(self):
        page = ["Asha Rao: The EBITDA margin was 21% for the year. We expect the EBITDA margin to be 18.5% to 20% this year."]
        pages, origin = ec.join_calls([({"filed": "2026-05-15", "url": "u"}, page)])
        targets = [{"text": "a", "goal": ec.goal({"low": 22.75, "unit": "%"}, "22.75%"), "subject": "EBITDA margin"}]
        plan = item("We expect the EBITDA margin to be 18.5% to 20% this year", 1, target=1, result=18.5, unit="%", same_measure_and_period=True)
        final = item("The EBITDA margin was 21% for the year", 1, target=1, result=21, unit="%", same_measure_and_period=True)
        only_plan = ec.compared(targets, {"updates": [plan]}, pages, origin, WHO)[0]["later"]
        self.assertEqual((only_plan["new_target"], only_plan["verdict"]), (True, None))
        both = ec.compared(targets, {"updates": [plan, final]}, pages, origin, WHO)[0]["later"]
        self.assertEqual((both["new_target"], both["verdict"]), (False, "missed"))

    def test_only_passages_about_the_target_are_sent(self):
        pages = ["Talk about cricket. " * 60, "The camera business sold 600 crores for the full year."]
        self.assertEqual([n for n, _ in ec.relevant([{"subject": "camera"}], pages)], [2])

    def test_a_bare_list_from_gemini_is_accepted(self):
        self.assertEqual(as_object([{"target": 1}], "updates"), {"updates": [{"target": 1}]})
        self.assertEqual(as_object([{"updates": []}], "updates"), {"updates": []})

    def test_questions_come_from_outside_and_answers_from_management(self):
        raw = {"asker": "Ravi Shah", "firm": "Unknown Capital", "question": "Can the camera business reach INR 900 crores?", "question_quote": "Can the camera business reach INR 900 crores of revenue",
               "question_page": 2, "answer": "They kept their guidance.", "answer_quote": "We will stay with our guidance for the full year", "answer_page": 2}
        self.assertEqual(ec.checked_question(raw, PAGES, WHO)["asker"], "Ravi Shah")
        self.assertIsNone(ec.checked_question({**raw, "answer_quote": raw["question_quote"]}, PAGES, WHO))
        self.assertIsNone(ec.checked_question({**raw, "question_quote": raw["answer_quote"]}, PAGES, WHO))

    def test_history_joins_the_files_of_one_call(self):
        def row(day, text, name):
            return {"an_dt": f"{day}-2026 10:00:00", "attchmntText": text, "attchmntFile": f"https://nsearchives.nseindia.in/{name}.pdf"}
        rows = [row("30-Oct", "Transcript", "t"), row("27-Oct", "Link of Recording", "r"), row("26-Oct", "Presentation", "p"), row("20-Dec", "Link of Recording", "new")]
        history = ec.call_history(rows)
        self.assertEqual([(h["transcript"] is not None, h["recording"][-5:], bool(h["presentation"])) for h in history], [(False, "w.pdf", False), (True, "r.pdf"[-5:], True)])

    def test_small_company_without_calls(self):
        with patch.object(ec.nse_client, "get_announcements", return_value=[]):
            self.assertEqual(ec.get_calls("ABC")["summary"]["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
