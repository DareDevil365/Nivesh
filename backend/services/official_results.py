"""Audited yearly figures read straight from the results file each company submits to the NSE."""
import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any, Dict, List, Optional

from services import nse_client
from services.cache_manager import cache_manager

logger = logging.getLogger(__name__)

# Our field -> tags to try, in order, and whether it covers a period or a single day.
TAGS = {
    "revenue": (("RevenueFromOperations",), "period"),
    "net_income": (("ProfitOrLossAttributableToOwnersOfParent", "ProfitLossForPeriod", "ProfitLossForThePeriod"), "period"),
    "operating_cash_flow": (("CashFlowsFromUsedInOperatingActivities",), "period"),
    "total_assets": (("Assets",), "day"),
    "equity": (("EquityAttributableToOwnersOfParent", "Equity"), "day"),
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_year(xml: bytes, year_end: str) -> Dict[str, float]:
    """Full-year figures for the year ending on year_end, in rupees."""
    root = ET.fromstring(xml)
    contexts: Dict[str, str] = {}
    for context in (e for e in root if _local(e.tag) == "context"):
        if any(_local(e.tag) in ("explicitMember", "typedMember") for e in context.iter()):
            continue  # a segment or other breakdown, not the company total
        dates = {_local(e.tag): (e.text or "").strip() for e in context.iter()}
        if dates.get("instant") == year_end:
            contexts[context.get("id", "")] = "day"
        elif dates.get("endDate") == year_end and dates.get("startDate"):
            if 350 <= (date.fromisoformat(year_end) - date.fromisoformat(dates["startDate"])).days <= 380:
                contexts[context.get("id", "")] = "period"
    values: Dict[tuple, float] = {}
    for element in root:
        kind = contexts.get(element.get("contextRef", ""))
        value = nse_client.number(element.text) if kind else None
        if value is not None:
            values.setdefault((_local(element.tag), kind), value)
    result = {}
    for field, (tags, kind) in TAGS.items():
        filed = [values[(t, kind)] for t in tags if (t, kind) in values]
        # Some companies leave the owners' share at 0 in the file, so a filled-in total is preferred.
        found = next((v for v in filed if v), filed[0] if filed else None)
        if found is not None:
            result[field] = found
    return result


def get_official_years(ticker: str) -> Dict[str, Dict[str, float]]:
    symbol = nse_client.bare_symbol(ticker)
    key = f"official_years_v1:{symbol}"
    cached = cache_manager.get(key)
    if cached is not None:
        return cached
    chosen: Dict[str, Dict[str, Any]] = {}
    for row in nse_client.get_result_files(symbol):
        year_end = (nse_client.parse_date(row.get("qe_Date")) or "")[:10]
        if "Financials" not in (row.get("type") or "") or not year_end:
            continue
        # Some companies label their March results "Un-Audited", though those files still hold the full year.
        if row.get("audited") != "Audited" and not year_end.endswith("-03-31"):
            continue
        if year_end not in chosen or (row.get("consolidated") == "Consolidated" and chosen[year_end].get("consolidated") != "Consolidated"):
            chosen[year_end] = row

    def read(item) -> Optional[Dict[str, float]]:
        try:
            return parse_year(nse_client.download_filing(item[1].get("xbrl") or ""), item[0])
        except (ValueError, ET.ParseError) as error:
            logger.warning("Results file for %s could not be read: %s", symbol, type(error).__name__)
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        years = {d: v for d, v in zip(chosen, pool.map(read, chosen.items())) if v and len(v) >= 2}
    cache_manager.set(key, years, ttl=24 * 3600)
    return years
