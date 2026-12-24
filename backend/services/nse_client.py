"""Public data published by the National Stock Exchange: stock list, filings, pledges and IPOs."""
import csv
import io
import logging
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

import httpx

from services.cache_manager import cache_manager
from services.nse_stock_master import NSE_MASTER_LIST

logger = logging.getLogger(__name__)

API = "https://www.nseindia.in/api/"  # the NSE sends the old .com address here
INDUSTRY_URL = "https://nsearchives.nseindia.in/content/indices/ind_nifty500list.csv"
STOCK_LIST_URL = "https://nsearchives.nseindia.in/content/equities/EQUITY_L.csv"
SYMBOL_CHANGE_URL = "https://nsearchives.nseindia.in/content/equities/symbolchange.csv"
FILE_HOSTS = {"nsearchives.nseindia.com", "nsearchives.nseindia.in"}
MAX_FILE_BYTES = 12 * 1024 * 1024
HEADERS = {"user-agent": "Mozilla/5.0", "accept-language": "en-IN,en"}
SYMBOL = re.compile(r"^[A-Z0-9&-]{1,20}$")


class SourceUnavailable(ValueError):
    """The exchange did not answer with usable data."""


def bare_symbol(ticker: str) -> str:
    symbol = ticker.strip().upper().removesuffix(".NS").removesuffix(".BO")
    if not SYMBOL.match(symbol):
        raise ValueError("That is not a valid stock symbol.")
    return symbol


def _api(path: str, params: Dict[str, str], ttl: int) -> Any:
    key = f"nse_v1:{path}:{sorted(params.items())}"
    cached = cache_manager.get(key)
    if cached is not None:
        return cached
    try:
        with httpx.Client(transport=httpx.HTTPTransport(retries=2), headers=HEADERS, timeout=20, follow_redirects=True) as client:
            response = client.get(API + path, params=params)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("NSE %s failed: %s", path, type(error).__name__)
        raise SourceUnavailable("The NSE website is not answering right now. Try again in a few minutes.") from error
    cache_manager.set(key, data, ttl=ttl)
    return data


def number(value: Any) -> Optional[float]:
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def parse_date(value: Any) -> Optional[str]:
    text = str(value or "").strip().title()
    for form in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, form).isoformat()
        except ValueError:
            continue
    return None


def _industries() -> Dict[str, str]:
    """Industry of the 500 largest companies; the full stock list does not carry one."""
    try:
        response = httpx.get(INDUSTRY_URL, headers=HEADERS, timeout=20)
        response.raise_for_status()
        return {r["Symbol"].strip(): r["Industry"].strip() for r in csv.DictReader(io.StringIO(response.text))}
    except (httpx.HTTPError, KeyError, AttributeError):
        return {}


def get_all_stocks() -> Dict[str, Dict[str, str]]:
    """Every company on the NSE main board, keyed by Yahoo ticker."""
    cached = cache_manager.get("nse_stock_list_v1")
    if cached:
        return cached
    try:
        response = httpx.get(STOCK_LIST_URL, headers=HEADERS, timeout=20)
        response.raise_for_status()
        rows = csv.DictReader(io.StringIO(response.text), skipinitialspace=True)
        stocks, industries = {}, _industries()
        for row in rows:
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            ticker = f"{row['SYMBOL']}.NS"
            known = NSE_MASTER_LIST.get(ticker, {})
            stocks[ticker] = {
                "name": known.get("name") or row["NAME OF COMPANY"], "sector": known.get("sector", ""),
                "industry": known.get("industry") or industries.get(row["SYMBOL"], ""), "series": row["SERIES"], "listed": row["DATE OF LISTING"],
            }
        if len(stocks) < 500:
            raise ValueError("stock list is too short")
    except (httpx.HTTPError, ValueError, KeyError) as error:
        logger.warning("NSE stock list failed: %s", type(error).__name__)
        return {t: {**m, "series": "EQ", "listed": ""} for t, m in NSE_MASTER_LIST.items()}
    cache_manager.set("nse_stock_list_v1", stocks, ttl=24 * 3600)
    return stocks


def get_symbol_changes() -> Dict[str, str]:
    """Old symbol to today's symbol, for companies that were renamed."""
    cached = cache_manager.get("nse_symbol_changes_v1")
    if cached:
        return cached
    try:
        response = httpx.get(SYMBOL_CHANGE_URL, headers=HEADERS, timeout=20)
        response.raise_for_status()
        rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(response.text)) if len(row) >= 3]
    except httpx.HTTPError as error:
        logger.warning("NSE symbol changes failed: %s", type(error).__name__)
        return {}
    direct = {row[1]: row[2] for row in rows if SYMBOL.match(row[1]) and SYMBOL.match(row[2])}
    changes = {}
    for old, new in direct.items():
        seen = {old}
        while new in direct and new not in seen:  # some companies changed name more than once
            seen.add(new)
            new = direct[new]
        if new != old:
            changes[old] = new
    cache_manager.set("nse_symbol_changes_v1", changes, ttl=24 * 3600)
    return changes


def get_announcements(ticker: str) -> List[Dict[str, Any]]:
    return _api("corporate-announcements", {"index": "equities", "symbol": bare_symbol(ticker)}, ttl=900)


def get_market_announcements(days: int = 2) -> List[Dict[str, Any]]:
    today = date.today()
    return _api("corporate-announcements", {
        "index": "equities",
        "from_date": (today - timedelta(days=days)).strftime("%d-%m-%Y"), "to_date": today.strftime("%d-%m-%Y"),
    }, ttl=900)


def get_pledge(ticker: str) -> Optional[Dict[str, Any]]:
    """Share of the promoters' own holding that is pledged or otherwise encumbered."""
    data = _api("corporate-pledgedata", {"index": "equities", "symbol": bare_symbol(ticker)}, ttl=6 * 3600)
    rows = data.get("data") if isinstance(data, dict) else None
    if not rows:
        return None
    pct = number(rows[0].get("percPromoterShares"))
    return None if pct is None else {"pledged_pct": round(pct, 2), "as_of": parse_date(rows[0].get("shp"))}


def _insider(path: str, ticker: Optional[str], start: date, end: date) -> List[Dict[str, Any]]:
    params = {"index": "equities", "from_date": f"{start:%d-%m-%Y}", "to_date": f"{end:%d-%m-%Y}"}
    data = _api(path, {**params, "symbol": bare_symbol(ticker)} if ticker else params, ttl=3 * 3600)
    rows = data.get("data") if isinstance(data, dict) else None
    return rows if isinstance(rows, list) else []


def get_insider_files(ticker: Optional[str], start: date, end: date) -> List[Dict[str, Any]]:
    """Insider filings since late April 2026, newest first, for one company or for all. The trades are inside each file."""
    return _insider("corporates-pit-gg", ticker, start, end)


def get_old_insider_trades(ticker: str, start: date, end: date) -> List[Dict[str, Any]]:
    """Insider trades up to early May 2026."""
    return _insider("corporates-pit", ticker, start, end)


def get_shareholding_files(ticker: str) -> List[Dict[str, Any]]:
    rows = _api("corporate-share-holdings-master", {"index": "equities", "symbol": bare_symbol(ticker)}, ttl=6 * 3600)
    return rows if isinstance(rows, list) else []


def get_promoter_history(ticker: str, quarters: int = 8) -> List[Dict[str, Any]]:
    rows = get_shareholding_files(ticker)
    history: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        when, promoter, public = parse_date(row.get("date")), number(row.get("pr_and_prgrp")), number(row.get("public_val"))
        if when and promoter is not None and when not in history:
            history[when] = {"date": when[:10], "promoter": promoter, "public": public}
    return [history[k] for k in sorted(history, reverse=True)][:quarters]


def get_result_files(ticker: str) -> List[Dict[str, Any]]:
    data = _api("integrated-filing-results", {"index": "equities", "symbol": bare_symbol(ticker), "size": "60", "page": "1"}, ttl=6 * 3600)
    return data.get("data", []) if isinstance(data, dict) else []


def get_old_result_files(ticker: str) -> List[Dict[str, Any]]:
    """Quarterly results filed before the NSE changed its form in 2025."""
    rows = _api("corporates-financial-results", {"index": "equities", "symbol": bare_symbol(ticker), "period": "Quarterly"}, ttl=6 * 3600)
    return rows if isinstance(rows, list) else []


def get_indices() -> List[Dict[str, Any]]:
    data = _api("allIndices", {}, ttl=300)
    return data.get("data") or [] if isinstance(data, dict) else []


def get_fund_flows() -> List[Dict[str, Any]]:
    """Net buying by foreign and Indian funds on the last trading day, in crore."""
    data = _api("fiidiiTradeReact", {}, ttl=1800)
    return data if isinstance(data, list) else []


def get_volume_gainers() -> List[Dict[str, Any]]:
    data = _api("live-analysis-volume-gainers", {}, ttl=600)
    return data.get("data") or [] if isinstance(data, dict) else []


def get_large_deals() -> List[Dict[str, Any]]:
    data = _api("snapshot-capital-market-largedeal", {}, ttl=1800)
    return (data.get("BULK_DEALS_DATA") or []) + (data.get("BLOCK_DEALS_DATA") or []) if isinstance(data, dict) else []


def get_events() -> List[Dict[str, Any]]:
    data = _api("event-calendar", {}, ttl=3600)
    return data if isinstance(data, list) else []


def get_annual_reports(ticker: str) -> List[Dict[str, Any]]:
    data = _api("annual-reports", {"index": "equities", "symbol": bare_symbol(ticker)}, ttl=24 * 3600)
    rows = data.get("data") if isinstance(data, dict) else data
    return rows if isinstance(rows, list) else []


def download_filing(url: str, max_bytes: int = MAX_FILE_BYTES) -> bytes:
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in FILE_HOSTS:
        raise ValueError("Only filings hosted by the NSE can be opened.")
    url = url.replace("https://nsearchives.nseindia.com/", "https://nsearchives.nseindia.in/", 1)  # links saved before the move
    try:
        with httpx.stream("GET", url, headers=HEADERS, timeout=30) as response:
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_bytes():
                content += chunk
                if len(content) > max_bytes:
                    raise ValueError("This filing is too large to read here. Open it on the NSE website.")
    except httpx.HTTPError as error:
        raise SourceUnavailable("The filing could not be downloaded from the NSE.") from error
    return bytes(content)


def get_current_ipos() -> List[Dict[str, Any]]:
    return _api("ipo-current-issue", {}, ttl=600)


def get_upcoming_ipos() -> List[Dict[str, Any]]:
    return _api("all-upcoming-issues", {"category": "ipo"}, ttl=1800)


def get_past_ipos() -> List[Dict[str, Any]]:
    return _api("public-past-issues", {}, ttl=6 * 3600)


def get_ipo_detail(symbol: str, series: str) -> Dict[str, Any]:
    return _api("ipo-detail", {"symbol": bare_symbol(symbol), "series": series}, ttl=600)
