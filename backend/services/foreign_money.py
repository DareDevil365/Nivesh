"""How much foreign funds bought or sold in each industry, from NSDL's report every two weeks."""
import html
import logging
import re
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from services import local_store
from services.cache_manager import cache_manager
from services.market_table import get_market_table
from services.nse_client import get_all_stocks

logger = logging.getLogger(__name__)

KIND = "foreign_money_v1"
SITE = "https://www.fpi.nsdl.co.in/web/"
HEADERS = {"user-agent": "personal-research-reader/1.0"}  # the site refuses unnamed programs
INDEX = SITE + "Reports/FPI_Fortnightly_Selection.aspx"
REPORT = re.compile(r"StaticReports/Fortnightly_Sector_wise_FII_Investment_Data/FIIInvestSector_([A-Za-z]{3}\d{6})\.html")
PERIODS = 6  # about three months
CELLS, GROUP = 98, 12  # two label columns, then eight groups of twelve: four time columns, each in rupees and dollars
NET, HELD = 2 + 4 * GROUP, 2 + 6 * GROUP  # first cell of a group is shares; the rest are bonds and funds
NOT_INDUSTRIES = {"Sovereign", "Others"}


def _cells(row: str) -> List[str]:
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip() for c in re.findall(r"<t[dh].*?</t[dh]>", row, re.S | re.I)]


def _figure(text: str) -> float:
    text = text.replace(",", "").strip()
    return float(f"-{text[1:-1]}" if text.startswith("(") else text or 0)


def parse_report(page: str) -> Dict[str, Any]:
    rows = [_cells(r) for r in re.findall(r"<tr.*?</tr>", page, re.S | re.I)]
    head = next((r for r in rows if len(r) == 6 and r[4].startswith("Net Investment") and r[5].startswith("AUC")), None)
    names = next((r for r in rows if len(r) == CELLS and r[1] == "Sectors"), None)
    if not head or not names or names[NET] != "Equity" or names[HELD] != "Equity":
        raise ValueError("The layout of the foreign investment report has changed.")
    items = {r[1]: {"net": _figure(r[NET]), "held": _figure(r[HELD])} for r in rows if len(r) == CELLS and r[0].isdigit()}
    total = next((r for r in rows if len(r) == CELLS and r[1] == "Grand Total"), None)
    if len(items) < 15 or not total or abs(sum(i["net"] for i in items.values()) - _figure(total[NET])) > len(items):
        raise ValueError("The foreign investment figures do not add up.")
    return {"period": head[4].removeprefix("Net Investment").strip(), "items": items, "total": _figure(total[NET])}


def _download(url: str) -> str:
    response = httpx.get(url, headers=HEADERS, timeout=25, follow_redirects=True)
    response.raise_for_status()
    return response.text


def get_reports() -> List[Dict[str, Any]]:
    """The last few reports, newest first. A report never changes, so each is downloaded once."""
    names = cache_manager.get("foreign_money_index_v1")
    if not names:
        try:
            names = sorted(set(REPORT.findall(_download(INDEX))), key=lambda n: datetime.strptime(n, "%b%d%Y"), reverse=True)[:PERIODS]
        except httpx.HTTPError as error:
            logger.warning("The foreign investment list failed: %s", type(error).__name__)
            names = []
        cache_manager.set("foreign_money_index_v1", names, ttl=12 * 3600 if names else 600)
    reports = []
    for name in names:
        saved = local_store.get(KIND, name)
        if not saved:
            try:
                saved = local_store.put(KIND, parse_report(_download(f"{SITE}StaticReports/Fortnightly_Sector_wise_FII_Investment_Data/FIIInvestSector_{name}.html")), name)
            except (httpx.HTTPError, ValueError) as error:
                logger.warning("Foreign investment report %s failed: %s", name, error)
                continue
        reports.append(saved)
    return reports or sorted(local_store.every(KIND), key=lambda r: datetime.strptime(r["id"], "%b%d%Y"), reverse=True)[:PERIODS]


def get_flows() -> Dict[str, Any]:
    reports = get_reports()
    if not reports:
        raise ValueError("The foreign investment report is unavailable right now.")
    items = []
    for name, latest in reports[0]["items"].items():
        if name in NOT_INDUSTRIES:
            continue
        nets = [r["items"].get(name, {}).get("net") for r in reports]
        known = [n for n in nets if n is not None]
        items.append({"name": name, "net": latest["net"], "held": latest["held"], "sum": round(sum(known)), "history": nets[::-1],
                      "sum_pct": round(sum(known) / latest["held"] * 100, 1) if latest["held"] else None})
    return {"period": reports[0]["period"], "count": len(reports), "since": reports[-1]["period"], "total": reports[0]["total"],
            "items": sorted(items, key=lambda i: -i["sum"]), "source": INDEX}


def official_industry(ticker: str, official: set) -> Optional[str]:
    """The report's name for a company's industry. Where the NSE list gives none, the one most companies of the same Yahoo industry have."""
    stocks, table = get_all_stocks(), get_market_table()
    own = stocks.get(ticker, {}).get("industry")
    if own in official:
        return own
    known: Dict[str, Counter] = defaultdict(Counter)
    for row in table:
        name = stocks.get(row["ticker"], {}).get("industry")
        if name in official:
            known[row["industry"]][name] += 1
    names = known.get(next((r["industry"] for r in table if r["ticker"] == ticker), ""))
    if not names:
        return None
    best, count = names.most_common(1)[0]
    return best if count >= 2 and count / sum(names.values()) >= 0.6 else None
