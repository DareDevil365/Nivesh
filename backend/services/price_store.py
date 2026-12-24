"""
Daily closing prices and volumes for every NSE stock.

Kept in backend/data so a restart is instant. The full download takes about three minutes,
so it runs in the background while the previous copy keeps being served.
"""
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import yfinance as yf

from services.nse_client import get_all_stocks
from services.nse_prices import fill_and_check

logger = logging.getLogger(__name__)

INDEX = "^NSEI"
HISTORY_START = "2009-01-01"
MAX_AGE = 8 * 3600
RETRY_AFTER = 600
CHUNK = 150
FILE = Path(__file__).resolve().parent.parent / "data" / "market_prices.pkl"

_download_lock = threading.Lock()  # yfinance bulk downloads share global state
_state_lock = threading.Lock()
_state: Dict[str, Any] = {"data": None, "running": False, "progress": 0, "failed_at": 0.0}


class PricesNotReady(ValueError):
    pass


def bulk_download(tickers: List[str], **options: Any) -> pd.DataFrame:
    with _download_lock:
        return yf.download(tickers, progress=False, **options)


def _download(tickers: List[str], chunk: int, track: bool = False, start_date: str = HISTORY_START) -> Dict[str, pd.DataFrame]:
    """Close and Volume for the tickers that returned prices."""
    parts: Dict[str, List[pd.DataFrame]] = {"Close": [], "Volume": []}
    for start in range(0, len(tickers), chunk):
        frame = bulk_download(tickers[start:start + chunk] + [INDEX], start=start_date, auto_adjust=True, threads=8)
        for field, frames in parts.items():
            frames.append(frame[field].drop(columns=INDEX, errors="ignore").astype("float32"))
        if track:
            _state["progress"] = min(99, round((start + chunk) / len(tickers) * 100))
    close = pd.concat(parts["Close"], axis=1).dropna(axis=1, how="all")
    return {"close": close, "volume": pd.concat(parts["Volume"], axis=1).reindex(columns=close.columns)}


def fill_missing(data: Dict[str, pd.DataFrame], extra: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    """Add the stocks that only extra has. Prices already in data are left alone."""
    new = extra["close"].columns.difference(data["close"].columns)
    return {field: pd.concat([data[field], extra[field][new]], axis=1) for field in ("close", "volume")}


def _build(previous: Optional[Dict[str, Any]] = None, start_date: str = HISTORY_START, min_days: int = 1000) -> Dict[str, Any]:
    tickers = list(get_all_stocks())
    data = _download(tickers, CHUNK, track=True, start_date=start_date)
    missing = [t for t in tickers if t not in data["close"].columns]
    if missing:  # some requests fail in every large download, and usually work the second time
        data = fill_missing(data, _download(missing, 50, start_date=start_date))
    if previous:
        data = fill_missing(data, previous)
    index = bulk_download([INDEX], start=start_date, auto_adjust=True)["Close"][INDEX].dropna()
    data = {field: frame.reindex(index.index) for field, frame in data.items()}
    if len(index) < min_days or data["close"].shape[1] < 0.9 * len(tickers):  # ranks would be wrong
        raise ValueError("price download was incomplete")
    return {"at": time.time(), **fill_and_check(data), "index": index}


def download_recent() -> Dict[str, Any]:
    """Just enough history to rank today's stocks. Used by the scheduled alerts, which keep no files."""
    start = (pd.Timestamp.now() - pd.Timedelta(days=800)).strftime("%Y-%m-%d")
    return _build(start_date=start, min_days=450)


def _refresh() -> None:
    try:
        data = _build(_state["data"])
        _state["data"] = data
        try:
            FILE.parent.mkdir(exist_ok=True)
            temporary = FILE.with_suffix(".tmp")
            pd.to_pickle(data, temporary)
            os.replace(temporary, FILE)
        except OSError as error:
            logger.warning("Prices could not be saved to disk: %s", error)
    except Exception as error:
        logger.warning("Price refresh failed: %s", error)
        _state["failed_at"] = time.time()
    finally:
        _state["running"] = False


def get_prices() -> Dict[str, Any]:
    """The latest saved prices. Starts a background refresh when they are old."""
    with _state_lock:
        if _state["data"] is None and FILE.exists():
            try:
                _state["data"] = pd.read_pickle(FILE)  # written only by _refresh above
            except Exception as error:
                logger.warning("Saved prices could not be read: %s", error)
        data: Optional[Dict[str, Any]] = _state["data"]
        old = data is None or time.time() - data["at"] > MAX_AGE
        if old and not _state["running"] and time.time() - _state["failed_at"] > RETRY_AFTER:
            _state.update(running=True, progress=0)
            threading.Thread(target=_refresh, daemon=True).start()
        if data is None:
            if _state["running"]:
                raise PricesNotReady(f"Downloading prices for every NSE stock: {_state['progress']}% done. The first time takes about 3 minutes.")
            raise PricesNotReady("Prices could not be downloaded. The app will try again in a few minutes.")
        return data
