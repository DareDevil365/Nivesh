"""
Check your holdings and send phone alerts. Runs on a schedule from .github/workflows/portfolio-alerts.yml.

  python send_alerts.py --dry-run     show the message here, send nothing
  python send_alerts.py --find-chat   show your chat ID after you press Start in the bot
  python send_alerts.py --test        send a short test message
  python send_alerts.py               check and send
"""
import argparse
import logging
import os
import sys

from config import settings
from services import alerts


def run(args: argparse.Namespace) -> str:
    token, chat = settings.ALERTS_TELEGRAM_BOT_TOKEN, settings.ALERTS_TELEGRAM_CHAT_ID
    if os.getenv("GITHUB_ACTIONS") and (args.dry_run or args.find_chat):
        raise alerts.AlertError("This option shows private details, so it only runs on your own computer.")
    if not args.dry_run and not token:
        raise alerts.AlertError("ALERTS_TELEGRAM_BOT_TOKEN is not set.")
    if args.find_chat:
        chats = alerts.find_chats(token)
        return "\n".join(f"{c['id']}  {c['name']}" for c in chats) or "No chat found. Open your bot, press Start, then try again."
    if not args.dry_run and not chat:
        raise alerts.AlertError("ALERTS_TELEGRAM_CHAT_ID is not set.")
    if args.test:
        alerts.send(token, chat, "Nivesh alerts are connected.")
        return "Test message sent."
    try:
        tickers = alerts.parse_tickers(settings.PORTFOLIO_TICKERS)
    except ValueError:
        raise alerts.AlertError("PORTFOLIO_TICKERS has a symbol that is not valid.") from None
    if not tickers:
        raise alerts.AlertError("PORTFOLIO_TICKERS is not set.")
    try:
        result = alerts.check(tickers)
    except Exception as error:
        # Say so on the phone too: silence would look like "nothing to sell".
        if not args.dry_run:
            alerts.send(token, chat, "Nivesh could not check your holdings today. Open the app to check them yourself.")
        raise alerts.AlertError(f"The check failed ({type(error).__name__}).") from None
    if not result["market_open"]:
        return "No prices for today, so the market was closed. Nothing sent."
    if not result["message"]:
        return "Nothing new. Nothing sent."
    if args.dry_run:
        return result["message"]
    alerts.send(token, chat, result["message"])
    return "Alert sent."


def main() -> int:
    parser = argparse.ArgumentParser(description="Phone alerts for your holdings")
    group = parser.add_mutually_exclusive_group()
    for option in ("--dry-run", "--find-chat", "--test"):
        group.add_argument(option, action="store_true")
    logging.disable(logging.CRITICAL)  # logs of a public repository can be read by anyone
    try:
        print(run(parser.parse_args()))
        return 0
    except alerts.AlertError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
