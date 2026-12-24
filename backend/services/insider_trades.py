"""Trades that promoters, directors and staff made in their own company's shares, from the NSE's filings.

The NSE changed its form in the spring of 2026. Older trades come as one list. Newer ones come as a list of files,
and each file has to be opened. The old list now answers with nothing instead of an error, so both are always read.
"""
import logging
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional

from services import local_store, nse_client
from services.cache_manager import cache_manager
from services.official_results import _local
from services.price_store import get_prices
from services.signal_engine import get_snapshot

logger = logging.getLogger(__name__)

OLD_LIST_ENDS = "2026-05-02"
SAVED = "insider_filing_v1"
DAYS = 365
WINDOW = 30  # days in which purchases are added up, as in the past test
MIN_BUYING = 2_500_000  # rupees
MIN_HISTORY = 60  # trading days; the past test left out shares listed more recently
CLUSTER = 3
# From scripts/test_insider_buying.py: ten years of filings to April 2026. Each case is compared, 12 months later, with
# stocks that traded about as much on the same day, including companies that later disappeared.
PAST = {
    "from": "2016", "to": "2026", "tested_on": "2026-12-24",
    "cluster": {"cases": 468, "lead_pct": 12.1, "beat_pct": 57}, "promoter": {"cases": 1662, "lead_pct": 5.5, "beat_pct": 54},
}
MAX_FILES = 40  # newest first, so a company with many staff filings does not slow the page down
FIELDS = {
    "NameOfThePerson": "person", "CategoryOfPerson": "role", "TypeOfInstrument": "kind", "ModeOfAcquisitionOrDisposal": "how",
    "SecuritiesAcquiredOrDisposedTransactionType": "side", "SecuritiesAcquiredOrDisposedNumberOfSecurity": "shares",
    "SecuritiesAcquiredOrDisposedValueOfSecurity": "value", "SecuritiesHeldPriorToAcquisitionOrDisposalPercentageOfShareholding": "before",
    "SecuritiesHeldPostAcquistionOrDisposalPercentageOfShareholding": "after",
    "DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyToDate": "traded",
}


def _percent(value: Any, scale: int) -> Optional[float]:
    n = nse_client.number(value)
    if n is None:
        return None
    return round(n * scale if n * scale <= 100 else n, 2)  # some filers type 8.9 where the form wants 0.089


def _trade(filed: Optional[str], raw: Dict[str, Any], scale: int = 1) -> Optional[Dict[str, Any]]:
    """One trade in shares on the open market. Gifts, staff options and transfers say little and are left out."""
    how = str(raw.get("how") or "").strip().lower()
    if how not in ("market purchase", "market sale") or "equity" not in str(raw.get("kind") or "").lower() or not filed:
        return None
    value, shares = nse_client.number(raw.get("value")), nse_client.number(raw.get("shares"))
    before, after = (_percent(raw.get(k), scale) for k in ("before", "after"))
    return {
        "filed": filed[:10], "traded": raw.get("traded"), "person": str(raw.get("person") or "").strip(), "role": str(raw.get("role") or "").strip(" -") or "Insider",
        "promoter": "promoter" in str(raw.get("role") or "").lower(), "buy": how == "market purchase", "shares": shares, "value": value,
        "before_pct": before, "after_pct": after,
    }


def parse_filing(xml: bytes, filed: str) -> List[Dict[str, Any]]:
    people: Dict[str, Dict[str, Any]] = {}
    for element in ET.fromstring(xml):
        field = FIELDS.get(_local(element.tag))
        if field:
            people.setdefault(element.get("contextRef", ""), {})[field] = element.text
    return [t for raw in people.values() if (t := _trade(filed, raw, scale=100))]  # the files give 0.05 for 5%


def parse_old(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    found = []
    for r in rows:
        filed = nse_client.parse_date(str(r.get("date") or "").split(" ")[0])
        traded = nse_client.parse_date(r.get("acqtoDt"))
        trade = _trade(filed, {"person": r.get("acqName"), "role": r.get("personCategory"), "kind": r.get("secType"), "how": r.get("acqMode"), "shares": r.get("secAcq"),
                               "value": r.get("secVal"), "before": r.get("befAcqSharesPer"), "after": r.get("afterAcqSharesPer"), "traded": traded and traded[:10]})
        if trade:
            found.append(trade)
    return found


def _read(row: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    url, filed = row.get("xmlFileName") or "", nse_client.parse_date(row.get("broadcastDateTime"))
    name = url.rsplit("/", 1)[-1]
    saved = local_store.get(SAVED, name)
    if saved:
        return saved["trades"]
    try:
        trades = parse_filing(nse_client.download_filing(url), filed or "")
    except (ValueError, ET.ParseError) as error:
        logger.info("Insider filing %s was not read: %s", name, type(error).__name__)
        return None
    local_store.put(SAVED, {"trades": trades}, name)  # a filing never changes; a correction is a new file
    return trades


def newest_versions(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Leaves out filings that a later filing corrected."""
    replaced = {str(r.get("prevAppId")) for r in rows if r.get("prevAppId")}
    return [r for r in rows if str(r.get("appId")) not in replaced]


def total(trades: List[Dict[str, Any]], buy: bool) -> float:
    return sum(t["value"] or 0 for t in trades if t["buy"] == buy)


def net_buyers(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Purchases less sales, for the company and for each person."""
    people: Dict[str, float] = {}
    for t in trades:
        name = "".join(c for c in t["person"].lower() if c.isalnum())
        people[name] = people.get(name, 0) + (t["value"] or 0) * (1 if t["buy"] else -1)
    return {"net": sum(people.values()), "buyers": sum(v > 0 for v in people.values())}


def scan_market(pause: float = 0.4) -> None:
    """Opens the filings of the last month that were not read before. Runs in the background."""
    today = date.today()
    for row in newest_versions(nse_client.get_insider_files(None, today - timedelta(days=WINDOW), today)):
        if not local_store.get(SAVED, (row.get("xmlFileName") or "").rsplit("/", 1)[-1]):
            _read(row)
            time.sleep(pause)


def checked_value(trade: Dict[str, Any], price: Optional[float]) -> Dict[str, Any]:
    """A stated value far from shares times price is a typing mistake in the filing, so it is worked out instead."""
    if not price or not trade["shares"]:
        return trade
    expected = trade["shares"] * price
    return trade if expected / 3 <= (trade["value"] or 0) <= expected * 3 else {**trade, "value": expected}


def get_buying() -> Dict[str, Any]:
    """Companies whose insiders bought more than they sold in the last month, from the filings already read."""
    prices, history = get_snapshot()["close"], get_prices()["close"]
    today = date.today()
    rows = newest_versions(nse_client.get_insider_files(None, today - timedelta(days=WINDOW), today))
    read, companies = {r["id"]: r["trades"] for r in local_store.every(SAVED)}, {}
    for row in rows:
        found = read.get((row.get("xmlFileName") or "").rsplit("/", 1)[-1])
        if found:
            companies.setdefault(row.get("symbol"), {"name": row.get("companyName"), "trades": []})["trades"] += found
    items = []
    for symbol, company in companies.items():
        price = prices.get(f"{symbol}.NS")
        if price is None or price != price:
            continue
        result = net_buyers([checked_value(t, float(price)) for t in company["trades"]])
        if result["net"] >= MIN_BUYING and result["buyers"]:
            items.append({"ticker": f"{symbol}.NS", "name": company["name"], "net": result["net"], "buyers": result["buyers"], "new": int(history[f"{symbol}.NS"].count()) < MIN_HISTORY,
                          "promoter": any(t["promoter"] and t["buy"] for t in company["trades"]), "latest": max(t["filed"] for t in company["trades"] if t["buy"])})
    items.sort(key=lambda i: (not i["new"], min(i["buyers"], CLUSTER), i["net"]), reverse=True)
    unread = sum((r.get("xmlFileName") or "").rsplit("/", 1)[-1] not in read for r in rows)
    return {"items": items, "filings": len(rows), "unread": unread, "days": WINDOW, "cluster": CLUSTER, "past": PAST}


def get_insider_trades(ticker: str) -> Dict[str, Any]:
    symbol = nse_client.bare_symbol(ticker)
    key = f"insider_trades_v1:{symbol}"
    cached = cache_manager.get(key)
    if cached is not None:
        return cached
    today, start = date.today(), date.today() - timedelta(days=DAYS)
    rows = newest_versions(nse_client.get_insider_files(symbol, start, today))
    with ThreadPoolExecutor(4) as pool:
        read = list(pool.map(_read, rows[:MAX_FILES]))
    trades = [t for found in read if found for t in found]
    first_new = min((t["filed"] for t in trades), default=OLD_LIST_ENDS)
    if start.isoformat() < OLD_LIST_ENDS:
        # Both lists cover a few weeks of spring 2026, so the old one is used only up to where the new one starts.
        old = parse_old(nse_client.get_old_insider_trades(symbol, start, datetime.fromisoformat(OLD_LIST_ENDS).date()))
        trades += [t for t in old if t["filed"] < first_new]
    trades.sort(key=lambda t: (t["filed"], t["value"] or 0), reverse=True)
    groups = {"promoters": [t for t in trades if t["promoter"]], "others": [t for t in trades if not t["promoter"]]}
    result = {
        "since": start.isoformat(), "trades": trades[:60], "unread": sum(found is None for found in read) + max(0, len(rows) - MAX_FILES),
        "source_url": f"https://www.nseindia.in/companies-listing/corporate-filings-insider-trading?symbol={symbol}",
        "past": PAST, "recent": net_buyers([t for t in trades if t["filed"] >= (today - timedelta(days=WINDOW)).isoformat()]),
        "totals": {name: {"bought": total(group, True), "sold": total(group, False)} for name, group in groups.items()},
    }
    cache_manager.set(key, result, ttl=3 * 3600 if not result["unread"] else 600)
    return result
