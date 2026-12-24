import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from unittest.mock import patch

import httpx

import send_alerts
from services import alerts, price_store, signal_engine as se
from tests.test_signals import market

TOKEN = "123:SECRET"


def item(ticker, action):
    return {"ticker": ticker, "name": ticker, "price": 100.0, "action": action, "reason": "Because.", "as_of": "2026-12-24"}


class MessageTests(unittest.TestCase):
    def test_only_new_signals_are_sent(self):
        self.assertIsNone(alerts.build_message([item("A", "sell")], [item("A", "sell")], [], False))
        self.assertIsNone(alerts.build_message([item("A", "watch")], [item("A", "hold")], [], False))
        text = alerts.build_message([item("A", "sell"), item("B", "hold")], [item("A", "hold"), item("B", "hold")], [], False)
        self.assertIn("SELL SIGNAL: A", text)
        self.assertNotIn("Hold: B", text)

    def test_weekly_summary_repeats_old_sell_signals(self):
        self.assertIn("SELL SIGNAL: A", alerts.build_message([item("A", "sell")], [item("A", "sell")], [], True))

    def test_failed_filing_check_is_mentioned(self):
        self.assertIn("could not be checked", alerts.build_message([item("A", "sell")], [item("A", "hold")], None, False))

    def test_long_message_fits_telegram(self):
        many = [item("STOCK%03d" % i, "sell") for i in range(300)]
        text = alerts.build_message(many, [], [], True)
        self.assertLess(len(text), 4096)
        self.assertTrue(text.endswith(alerts.FOOTER))

    def test_tickers(self):
        self.assertEqual(alerts.parse_tickers("tcs, INFY.NS\nTCS"), ["TCS.NS", "INFY.NS"])


class CheckTests(unittest.TestCase):
    def prices(self):
        close, volume = market(UP=0.001, FALLS=0.0012)
        close.iloc[-1, 1] *= 0.7  # breaks its average today
        return {"close": close, "volume": volume, "index": close["UP"]}

    def run_check(self, day=None):
        prices = self.prices()
        last = prices["index"].index[-1]
        with patch.object(alerts, "download_recent", return_value=prices), \
                patch.object(se, "get_all_stocks", return_value={}), \
                patch.object(alerts.nse_client, "get_market_announcements", return_value=[]):
            return alerts.check(["UP", "FALLS"], day or datetime(last.year, last.month, last.day, 17, tzinfo=alerts.IST))

    def test_new_break_is_reported_once_and_holidays_are_silent(self):
        with patch.object(se, "normalize_ticker", side_effect=lambda t: t):
            result = self.run_check()
            self.assertIn("SELL SIGNAL: FALLS", result["message"])
            self.assertNotIn("SELL SIGNAL: UP", result["message"])
            self.assertEqual(self.run_check(datetime(2030, 1, 1, tzinfo=alerts.IST)), {"market_open": False, "message": None})


class DownloadTests(unittest.TestCase):
    def test_half_finished_download_is_refused(self):
        close, volume = market(A=0.001)
        with patch.object(price_store, "get_all_stocks", return_value={"A": {}, "B": {}}), \
                patch.object(price_store, "fill_and_check", side_effect=lambda d: d), \
                patch.object(price_store, "_download", return_value={"close": close, "volume": volume}), \
                patch.object(price_store, "bulk_download", return_value={"Close": {price_store.INDEX: close["A"]}}), \
                self.assertRaisesRegex(ValueError, "incomplete"):
            price_store.download_recent()


class PrivacyTests(unittest.TestCase):
    def main(self, *argv, env=None, **patches):
        out = io.StringIO()
        with patch.object(send_alerts.settings, "ALERTS_TELEGRAM_BOT_TOKEN", TOKEN), \
                patch.object(send_alerts.settings, "ALERTS_TELEGRAM_CHAT_ID", "7"), \
                patch.object(send_alerts.settings, "PORTFOLIO_TICKERS", "MYSTOCK"), \
                patch.dict(os.environ, env or {}), patch("sys.argv", ["send_alerts.py", *argv]), \
                patch.object(alerts, "check", **patches), patch.object(alerts, "send") as send, \
                redirect_stdout(out), redirect_stderr(out):
            code = send_alerts.main()
        return code, out.getvalue(), send

    def test_sent_alert_is_not_printed(self):
        code, printed, send = self.main(return_value={"market_open": True, "message": "sell MYSTOCK"})
        self.assertEqual((code, printed.strip()), (0, "Alert sent."))
        self.assertEqual(send.call_args.args[2], "sell MYSTOCK")

    def test_failure_reaches_the_phone_without_leaking(self):
        code, printed, send = self.main(side_effect=ValueError("MYSTOCK broke"))
        self.assertEqual(code, 1)
        self.assertNotIn("MYSTOCK", printed)
        self.assertIn("could not check", send.call_args.args[2])

    def test_dry_run_sends_nothing_and_is_refused_on_github(self):
        result = {"market_open": True, "message": "sell MYSTOCK"}
        code, printed, send = self.main("--dry-run", env={"GITHUB_ACTIONS": ""}, return_value=result)
        self.assertEqual((code, printed.strip()), (0, "sell MYSTOCK"))
        send.assert_not_called()
        code, printed, _ = self.main("--dry-run", env={"GITHUB_ACTIONS": "true"}, return_value=result)
        self.assertEqual(code, 1)
        self.assertNotIn("MYSTOCK", printed)

    def test_telegram_errors_hide_the_token(self):
        for outcome in (httpx.ConnectError(f"https://api.telegram.org/bot{TOKEN}/x"), httpx.Response(401, json={"description": TOKEN})):
            with patch.object(alerts.httpx, "post", side_effect=[outcome]), self.assertRaises(alerts.AlertError) as caught:
                alerts.send(TOKEN, "7", "hi")
            self.assertNotIn(TOKEN, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
