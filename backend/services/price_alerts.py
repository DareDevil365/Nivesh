"""
Alerts set on the Watchlist page. While the backend runs they are checked every few minutes, and
each one goes off once. If the Telegram bot is set up, a message is sent as well.
"""
import logging
import threading
import time
from typing import Any, Dict, Optional

import pandas as pd

from config import settings
from services import alerts, local_store
from services.data_fetcher import get_company_profile
from services.market_table import get_market_table
from services.price_store import PricesNotReady, get_prices

logger = logging.getLogger(__name__)

KIND = "alert"
EVERY = 600
CONDITIONS = {  # what is measured, does it go off at or above the level, how it reads
    "PRICE_ABOVE": ("price", True, "Price is ₹{:,.2f}, at or above ₹{:,.2f}"),
    "PRICE_BELOW": ("price", False, "Price is ₹{:,.2f}, at or below ₹{:,.2f}"),
    "RSI_ABOVE": ("rsi", True, "RSI is {:.0f}, at or above {:.0f}"),
    "RSI_BELOW": ("rsi", False, "RSI is {:.0f}, at or below {:.0f}"),
    "VOLUME_SPIKE": ("volume", True, "Volume was {:.1f} times normal, at or above {:.1f}"),
}
_lock = threading.Lock()


def rsi(close: pd.Series, period: int = 14) -> Optional[float]:
    change = close.dropna().astype("float64").tail(250).diff().dropna()
    if len(change) < period * 3:
        return None
    gain = change.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean().iloc[-1]
    loss = -change.clip(upper=0).ewm(alpha=1 / period, adjust=False).mean().iloc[-1]
    return float(100 * gain / (gain + loss)) if gain + loss > 0 else None


def volume_ratio(volume: pd.Series) -> Optional[float]:
    """The latest day's volume divided by the average of the 20 days before it."""
    recent = volume.dropna().tail(21)
    normal = recent.iloc[:-1].mean() if len(recent) == 21 else 0
    return float(recent.iloc[-1] / normal) if normal > 0 else None


def measure(ticker: str, what: str, live: Dict[str, float]) -> Optional[float]:
    if what == "price":
        return live.get(ticker) if ticker in live else get_company_profile(ticker).get("current_price")
    data = get_prices()  # daily closes, so these two move once a day
    if ticker not in data["close"].columns:
        return None
    return rsi(data["close"][ticker]) if what == "rsi" else volume_ratio(data["volume"][ticker])


def check_alerts() -> None:
    with _lock:
        waiting = [a for a in local_store.every(KIND) if a["active"]]
        if not waiting:
            return
        live = {r["ticker"]: r["current_price"] for r in get_market_table() if r["current_price"]}
        for alert in waiting:
            what, at_least, text = CONDITIONS[alert["condition"]]
            try:
                value = measure(alert["ticker"], what, live)
            except PricesNotReady:
                continue
            except Exception as error:
                logger.warning("An alert could not be checked: %s", type(error).__name__)
                continue
            if value is None or (value < alert["threshold"] if at_least else value > alert["threshold"]):
                continue
            message = text.format(value, alert["threshold"])
            body = {k: v for k, v in alert.items() if k not in ("id", "saved")}
            local_store.put(KIND, {**body, "active": False, "triggered_at": local_store.now(), "message": message}, alert["id"])
            _send(f"Nivesh alert: {alert['ticker'].removesuffix('.NS')}\n{message}")


def _send(text: str) -> None:
    token, chat = settings.ALERTS_TELEGRAM_BOT_TOKEN, settings.ALERTS_TELEGRAM_CHAT_ID
    if not (token and chat):
        return
    try:
        alerts.send(token, chat, text)
    except alerts.AlertError as error:
        logger.warning("Alert message not sent: %s", error)


def create(ticker: str, condition: str, threshold: float) -> Dict[str, Any]:
    if condition not in CONDITIONS:
        raise ValueError("That kind of alert is not known.")
    if not threshold > 0:
        raise ValueError("The level must be above zero.")
    if condition.startswith("RSI") and threshold > 100:
        raise ValueError("RSI only goes from 0 to 100.")
    return local_store.put(KIND, {"ticker": ticker, "condition": condition, "threshold": threshold, "active": True})


def start_checking() -> None:
    def loop() -> None:
        while True:
            try:
                check_alerts()
            except Exception as error:
                logger.warning("Alerts could not be checked: %s", type(error).__name__)
            time.sleep(EVERY)
    threading.Thread(target=loop, daemon=True).start()
