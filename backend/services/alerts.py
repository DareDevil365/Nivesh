"""
Phone alerts for the stocks you own, sent through their own Telegram bot.

A message goes out only when a holding newly gets a sell signal, newly drops out of the kept
list, or files a warning. The first trading day of each week also brings a full summary, so a
missed run is never the end of the story.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

from services import filings, nse_client
from services.data_fetcher import normalize_ticker
from services.price_store import download_recent
from services.signal_engine import compute_factors, get_status, make_snapshot

IST = timezone(timedelta(hours=5, minutes=30))
MAX_MESSAGE = 4000  # Telegram refuses anything over 4096 characters
LABELS = {"sell": "SELL SIGNAL", "replace": "OUT OF TOP LIST", "watch": "Near exit", "hold": "Hold", "unknown": "Can't judge"}
ORDER = list(LABELS)
FOOTER = "This follows a price rule tested on monthly checks. It is not personal advice."


class AlertError(Exception):
    """Safe to show: never contains the bot token or the holdings."""


def parse_tickers(text: str) -> List[str]:
    symbols = text.replace("\n", ",").replace(" ", ",").split(",")
    return list(dict.fromkeys(normalize_ticker(s) for s in symbols if s.strip()))


def _line(item: Dict[str, Any]) -> str:
    price = f" at ₹{item['price']:,.2f}" if item["price"] is not None else ""
    return f"{LABELS[item['action']]}: {item['name']}{price}\n{item['reason']}"


def build_message(today: List[Dict[str, Any]], before: List[Dict[str, Any]], warnings: Optional[List[Dict[str, Any]]],
                  weekly: bool) -> Optional[str]:
    """The text to send, or None when nothing changed."""
    earlier = {i["ticker"]: i["action"] for i in before}
    changed = [i for i in today if i["action"] in ("sell", "replace") and earlier.get(i["ticker"]) != i["action"]]
    if not (changed or warnings or weekly):
        return None
    parts = [f"Nivesh alerts, {datetime.fromisoformat(today[0]['as_of']):%d %b %Y}"]
    if changed:
        parts += ["NEW TODAY"] + [_line(i) for i in sorted(changed, key=lambda i: ORDER.index(i["action"]))]
    if warnings:
        parts += ["COMPANY WARNINGS"] + [f"{w['company']}: {w['kind']}" + (f"\n{w['url']}" if w["url"] else "") for w in warnings]
    if weekly:
        new = {i["ticker"] for i in changed}
        rest = sorted((i for i in today if i["ticker"] not in new), key=lambda i: ORDER.index(i["action"]))
        if rest:
            parts += ["WEEKLY SUMMARY"] + [_line(i) for i in rest]
    if warnings is None:
        parts.append("Company announcements could not be checked today.")
    text = "\n\n".join(parts)
    room = MAX_MESSAGE - len(FOOTER) - 60
    if len(text) > room:
        text = text[:room].rsplit("\n", 1)[0] + "\n\nMore in the app's Portfolio page."
    return f"{text}\n\n{FOOTER}"


def check(tickers: List[str], now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or datetime.now(IST)
    prices = download_recent()
    index = prices["index"]
    if index.index[-1].date() != now.date():
        return {"market_open": False, "message": None}
    factors = compute_factors(prices["close"], prices["volume"])
    today, before = (get_status(tickers, make_snapshot(factors, index, days)) for days in (0, 1))
    symbols = {nse_client.bare_symbol(i["ticker"]) for i in today}
    # Filings since yesterday afternoon, when the previous run looked.
    since = (now - timedelta(days=3 if now.weekday() == 0 else 1)).replace(tzinfo=None).isoformat()
    try:
        rows = nse_client.get_market_announcements(4 if now.weekday() == 0 else 2)
        warnings: Optional[List[Dict[str, Any]]] = [
            f for f in filings.notable(rows, symbols) if f["category"] == "risk" and (f["published"] or "") >= since]
    except (ValueError, httpx.HTTPError):
        warnings = None
    weekly = index.index[-1].isocalendar()[:2] != index.index[-2].isocalendar()[:2]
    return {"market_open": True, "message": build_message(today, before, warnings, weekly)}


def telegram(token: str, method: str, data: Optional[Dict[str, str]] = None) -> Any:
    try:
        response = httpx.post(f"https://api.telegram.org/bot{token}/{method}", data=data or {}, timeout=30)
        body = response.json()
    except (httpx.HTTPError, ValueError, httpx.InvalidURL):
        raise AlertError("Telegram did not answer.") from None  # the original error contains the token
    if response.status_code != 200 or not isinstance(body, dict) or not body.get("ok"):
        hint = {401: "The bot token is wrong.", 404: "The bot token is wrong.", 400: "The chat ID is wrong, or you have not pressed Start in the bot.",
                403: "The bot is blocked. Open it in Telegram and press Start."}.get(response.status_code, "Try again later.")
        raise AlertError(f"Telegram refused the request ({response.status_code}). {hint}")
    return body.get("result")


def find_chats(token: str) -> List[Dict[str, Any]]:
    """Private chats that have messaged the bot recently."""
    chats = {}
    for update in telegram(token, "getUpdates") or []:
        chat = (update.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private":
            chats[chat["id"]] = {"id": chat["id"], "name": chat.get("first_name", "")}
    return list(chats.values())


def send(token: str, chat_id: str, text: str) -> None:
    telegram(token, "sendMessage", {"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"})
