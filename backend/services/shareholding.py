"""Who owns a company, from the shareholding file it submits to the NSE every quarter."""
import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any, Dict, List, Optional

from services import nse_client
from services.cache_manager import cache_manager
from services.nse_client import number, parse_date
from services.quarterly import last_quarters

logger = logging.getLogger(__name__)

QUARTERS = 6
SHARE = "ShareholdingAsAPercentageOfTotalNumberOfShares"
CATEGORIES = [("promoter", "Promoter"), ("foreign", "FII"), ("domestic", "DII"), ("public", "Public & Others")]


def parse_holding(xml: bytes) -> Optional[Dict[str, float]]:
    """Percent held by promoters, foreign funds, Indian funds and everyone else."""
    shares: Dict[str, float] = {}
    for element in ET.fromstring(xml):
        if element.tag.rsplit("}", 1)[-1] == SHARE:
            # the reference is "InstitutionsForeign_ContextI" in newer files and "InstitutionsForeignI" in older ones
            name = (element.get("contextRef") or "").removesuffix("_ContextI").removesuffix("I")
            value = number(element.text)
            if value is not None:
                shares.setdefault(name, value)
    promoter, public = shares.get("ShareholdingOfPromoterAndPromoterGroup", 0.0), shares.get("PublicShareholding")
    if public is None:
        return None
    scale = 100 if promoter + public <= 1.01 else 1  # newer files write 51% as 0.51
    # The parts must add up to the public total. If not, the file does not separate Indian and foreign funds.
    parts = ("InstitutionsForeign", "InstitutionsDomestic", "Governments", "Goverments", "NonInstitutions")
    if abs(public - sum(shares.get(p, 0.0) for p in parts)) * scale > 0.5:
        return None
    result = {"promoter": promoter, "foreign": shares.get("InstitutionsForeign", 0.0), "domestic": shares.get("InstitutionsDomestic", 0.0)}
    result = {k: round(v * scale, 2) for k, v in result.items()}
    return {**result, "public": round(max(100 - sum(result.values()), 0.0), 2)}


def get_shareholding(ticker: str) -> Dict[str, Any]:
    symbol = nse_client.bare_symbol(ticker)
    key = f"shareholding_v3:{symbol}"
    cached = cache_manager.get(key)
    if cached:
        return cached
    files: Dict[str, str] = {}
    for row in nse_client.get_shareholding_files(symbol):  # newest first, so a corrected file wins
        end = (parse_date(row.get("date")) or "")[:10]
        if end[5:] in ("03-31", "06-30", "09-30", "12-31") and (row.get("xbrl") or "").endswith(".xml"):
            files.setdefault(end, row["xbrl"])
    ends = sorted(files, reverse=True)[:QUARTERS]
    failed: List[str] = []

    def read(end: str) -> Optional[Dict[str, float]]:
        try:
            return parse_holding(nse_client.download_filing(files[end]))
        except (ValueError, ET.ParseError) as error:
            logger.warning("Shareholding file for %s %s failed: %s", symbol, end, type(error).__name__)
            failed.append(end)
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        found = {e: h for e, h in zip(ends, pool.map(read, ends)) if h}
    if not found or ends[0] not in found:
        return {"ticker": ticker, "quarters": [], "breakdown": [], "data_source": "unavailable",
                "message": "The company's latest shareholding file could not be read from the NSE. Try again in a few minutes."}
    order = [e for e in last_quarters(ends[0], QUARTERS) if e >= min(found)]
    result = {
        "ticker": ticker, "data_source": "nse", "quarters": [date.fromisoformat(e).strftime("%b %Y") for e in order],
        "breakdown": [{"category": label, "pct": found[order[-1]][k], "trend": [found[e][k] if e in found else None for e in order]} for k, label in CATEGORIES],
    }
    cache_manager.set(key, result, ttl=6 * 3600 if not failed else 300)
    return result
