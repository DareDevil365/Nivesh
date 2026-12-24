"""Price, valuation and quality figures for every NSE main-board company, from Yahoo's own screener."""
import logging
import threading
import time
from typing import Any, Dict, List, Optional

from yfinance.data import YfData

from services.cache_manager import cache_manager
from services.nse_client import get_all_stocks

logger = logging.getLogger(__name__)

URL = "https://query1.finance.yahoo.com/v1/finance/screener"
PARAMS = {"formatted": "false", "useRecordsResponse": "true", "lang": "en-US", "region": "US", "corsDomain": "finance.yahoo.com"}
FIELDS = [
    "ticker", "companyshortname", "sector", "industry", "intradayprice", "percentchange", "intradaymarketcap",
    "peratio.lasttwelvemonths", "pricebookratio.quarterly", "returnonequity.lasttwelvemonths",
    "returnontotalcapital.lasttwelvemonths", "totaldebtequity.lasttwelvemonths", "forward_dividend_yield",
    "totalrevenues1yrgrowth.lasttwelvemonths", "epsgrowth.lasttwelvemonths",
]
PAGE = 250
KEY, TTL = "market_table_v1", 1800
MIN_SHARE = 0.8
# Yahoo's return on capital assumes 37.5% tax. ROCE is normally quoted before tax.
AFTER_TAX = 0.625
MAX_DAY_MOVE = 25  # the NSE stops trading at 20% for most stocks, so more is a split, bonus or demerger

_lock = threading.Lock()


def _value(record: Dict[str, Any], field: str, scale: float = 1.0) -> Optional[float]:
    value = record.get(field)
    return round(value * scale, 2) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def read_record(record: Dict[str, Any], names: Dict[str, Dict[str, str]]) -> Optional[Dict[str, Any]]:
    ticker = record.get("ticker")
    if ticker not in names or not record.get("marketCap"):
        return None  # small-company board, funds and unlisted lines
    pe = _value(record, "peRatioLtm")
    day = _value(record, "regularMarketChangePercent")
    if day is not None and abs(day) > MAX_DAY_MOVE:
        day = None
    return {
        "ticker": ticker, "name": names[ticker]["name"], "sector": record.get("sector") or "Other", "industry": record.get("industry") or "",
        "current_price": _value(record, "regularMarketPrice"), "day_change_pct": day,
        "market_cap": record["marketCap"], "pe": pe if pe and pe > 0 else None, "pb": _value(record, "priceBookRatioQuarterly"),
        "roe": _value(record, "returnOnEquityPercentLtm"), "roce": _value(record, "returnOnTotalCapitalLtm", 1 / AFTER_TAX),
        "debt_equity": _value(record, "totalDebtEquityPercentLtm", 0.01), "div_yield": _value(record, "forwardDividendYieldPercent"),
        "revenue_growth": _value(record, "totalRevenue1YrGrowthPercentLtm"), "eps_growth": _value(record, "epsGrowthPercentLtm"),
    }


def _page(offset: int) -> Dict[str, Any]:
    body = {
        "offset": offset, "size": PAGE, "sortField": "intradaymarketcap", "sortType": "DESC", "quoteType": "EQUITY",
        "userId": "", "userIdType": "guid", "includeFields": FIELDS,
        "query": {"operator": "AND", "operands": [
            {"operator": "EQ", "operands": ["region", "in"]}, {"operator": "EQ", "operands": ["exchange", "NSI"]}]},
    }
    for wait in (1, 3, None):  # a dropped connection should not lose the whole table
        try:
            return YfData().post(URL, body=body, params=PARAMS).json()["finance"]["result"][0]
        except Exception:
            if wait is None:
                raise
            time.sleep(wait)


def _download() -> List[Dict[str, Any]]:
    names, rows, offset, total = get_all_stocks(), {}, 0, 1
    while offset < total:
        page = _page(offset)
        total = page["total"]
        for record in page["records"]:
            row = read_record(record, names)
            if row:
                rows[row["ticker"]] = row
        offset += PAGE
    if len(rows) < MIN_SHARE * len(names):
        raise ValueError(f"only {len(rows)} companies were returned")
    return list(rows.values())


def saved() -> List[Dict[str, Any]]:
    """The last copy, however old, without waiting for a download."""
    return cache_manager.get(KEY) or cache_manager.get(KEY + ":last") or []


def get_market_table() -> List[Dict[str, Any]]:
    """Every company, largest first. If Yahoo stops answering, the last good copy is served."""
    with _lock:
        rows = cache_manager.get(KEY)
        if rows:
            return rows
        try:
            rows = _download()
        except Exception as error:
            logger.warning("Market table failed: %s", error)
            rows = cache_manager.get(KEY + ":last")
            if not rows:
                raise ValueError("Yahoo is not answering right now. Try again in a few minutes.") from error
            cache_manager.set(KEY, rows, ttl=300)
            return rows
        cache_manager.set(KEY, rows, ttl=TTL)
        cache_manager.set(KEY + ":last", rows, ttl=7 * 24 * 3600)
        return rows
