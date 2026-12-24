"""Quarterly results read from the files companies submit to the NSE, with Yahoo as the fallback."""
import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from services import nse_client
from services.cache_manager import cache_manager
from services.data_fetcher import get_yahoo_quarters, normalize_ticker
from services.nse_client import SourceUnavailable, number, parse_date

logger = logging.getLogger(__name__)

QUARTERS = 8
Figures = Dict[str, float]


def _first(f: Figures, *tags: str) -> Optional[float]:
    return next((f[t] for t in tags if t in f), None)


def _filled(f: Figures, *tags: str) -> Optional[float]:
    """Some companies leave the owners' share at 0 in the file even though they made a profit."""
    return next((f[t] for t in tags if f.get(t)), _first(f, *tags))


def _minus(f: Figures, total: str, *parts: str) -> Optional[float]:
    return f[total] - sum(f.get(p, 0.0) for p in parts) if total in f else None


def _ratio(top: Optional[float], bottom: Optional[float]) -> Optional[float]:
    return top / bottom * 100 if top is not None and bottom and bottom > 0 else None


def _company_costs(f: Figures) -> Optional[float]:
    return _minus(f, "Expenses", "FinanceCosts", "DepreciationDepletionAndAmortisationExpense")


def _company_profit(f: Figures) -> Optional[float]:
    sales, costs = f.get("RevenueFromOperations"), _company_costs(f)
    return None if sales is None or costs is None else sales - costs


Row = Tuple[str, str, Callable[[Figures], Optional[float]]]
EPS_TAGS = (
    "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations", "BasicEarningsLossPerShareFromContinuingOperations",
    "BasicEarningsPerShareAfterExtraordinaryItems", "BasicAndDilutedEPSAfterExtraordinaryItemsNetOfTaxExpenseForThePeriodNotToBeAnnualized",
)
EPS: Row = ("EPS (₹)", "₹", lambda f: _first(f, *EPS_TAGS))

# Each kind of business files a different form. The tag on the left says which one it is.
LAYOUTS: List[Tuple[str, List[Row]]] = [
    ("OperatingProfitBeforeProvisionAndContingencies", [
        ("Interest Earned", "₹ Cr", lambda f: f.get("InterestEarned")),
        ("Interest Paid", "₹ Cr", lambda f: f.get("InterestExpended")),
        ("Net Interest Income", "₹ Cr", lambda f: _minus(f, "InterestEarned", "InterestExpended")),
        ("Other Income", "₹ Cr", lambda f: f.get("OtherIncome")),
        ("Operating Expenses", "₹ Cr", lambda f: f.get("OperatingExpenses")),
        ("Operating Profit", "₹ Cr", lambda f: f.get("OperatingProfitBeforeProvisionAndContingencies")),
        ("Provisions", "₹ Cr", lambda f: f.get("ProvisionsOtherThanTaxAndContingencies")),
        ("Exceptional Items", "₹ Cr", lambda f: f.get("ExceptionalItems")),
        ("Profit Before Tax", "₹ Cr", lambda f: f.get("ProfitLossFromOrdinaryActivitiesBeforeTax")),
        ("Tax %", "%", lambda f: _ratio(f.get("TaxExpense"), f.get("ProfitLossFromOrdinaryActivitiesBeforeTax"))),
        ("Net Profit", "₹ Cr", lambda f: _first(f, "ProfitLossAfterTaxesMinorityInterestAndShareOfProfitLossOfAssociates", "ProfitLossForThePeriod")),
        EPS]),
    ("NetPremiumIncome", [
        ("Net Premium Income", "₹ Cr", lambda f: f.get("NetPremiumIncome")),
        ("Investment Income", "₹ Cr", lambda f: f.get("IncomeFromInvestmentsNet")),
        ("Profit Before Tax", "₹ Cr", lambda f: f.get("ProfitLossBeforeTax")),
        ("Net Profit", "₹ Cr", lambda f: f.get("ProfitLossAfterTaxAndExtraordinaryItems")), EPS]),
    ("PremiumEarned", [
        ("Premium Earned", "₹ Cr", lambda f: f.get("PremiumEarned")),
        ("Investment Income", "₹ Cr", lambda f: f.get("IncomeFromInvestmentsNet")),
        ("Net Profit", "₹ Cr", lambda f: f.get("ProfitLossAfterTax")), EPS]),
    ("RevenueFromOperations", [
        ("Sales", "₹ Cr", lambda f: f.get("RevenueFromOperations")),
        ("Expenses", "₹ Cr", _company_costs),
        ("Operating Profit", "₹ Cr", _company_profit),
        ("OPM %", "%", lambda f: _ratio(_company_profit(f), f.get("RevenueFromOperations"))),
        ("Other Income", "₹ Cr", lambda f: f.get("OtherIncome")),
        ("Interest", "₹ Cr", lambda f: f.get("FinanceCosts")),
        ("Depreciation", "₹ Cr", lambda f: f.get("DepreciationDepletionAndAmortisationExpense")),
        ("Exceptional Items", "₹ Cr", lambda f: f.get("ExceptionalItemsBeforeTax")),
        ("Profit Before Tax", "₹ Cr", lambda f: f.get("ProfitBeforeTax")),
        ("Tax %", "%", lambda f: _ratio(f.get("TaxExpense"), f.get("ProfitBeforeTax"))),
        ("Net Profit", "₹ Cr", lambda f: _filled(f, "ProfitOrLossAttributableToOwnersOfParent", "ProfitLossForPeriod")),
        EPS]),
]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_quarter(xml: bytes, end: str) -> Figures:
    """Company totals for the three months ending on this date, in rupees."""
    root = ET.fromstring(xml)
    periods = []
    for context in (e for e in root if _local(e.tag) == "context"):
        parts = {_local(e.tag): (e.text or "").strip() for e in context.iter()}
        if "explicitMember" in parts or "typedMember" in parts or parts.get("endDate") != end or not parts.get("startDate"):
            continue
        if 80 <= (date.fromisoformat(end) - date.fromisoformat(parts["startDate"])).days <= 100:
            periods.append(context.get("id"))
    if not periods:
        return {}
    # Some files give the year-to-date column the quarter's dates too. "OneD" is always the quarter.
    chosen = "OneD" if "OneD" in periods else periods[0]
    figures: Figures = {}
    for element in root:
        value = number(element.text) if element.get("contextRef") == chosen else None
        if value is not None:
            figures.setdefault(_local(element.tag), value)
    return figures


def _files(symbol: str) -> List[Dict[str, Any]]:
    """Every quarterly results file, as {end, group, filed, url}."""
    files = []
    for row in nse_client.get_result_files(symbol):
        if "Financials" in (row.get("type") or ""):
            files.append((row.get("qe_Date"), row.get("consolidated"), row.get("creation_Date"), row.get("xbrl")))
    try:
        for row in nse_client.get_old_result_files(symbol):  # results filed before 2025
            files.append((row.get("toDate"), row.get("consolidated"), row.get("exchdisstime"), row.get("xbrl")))
    except SourceUnavailable:
        logger.info("Older results list for %s is unavailable", symbol)
    return [{"end": parse_date(end)[:10], "group": group == "Consolidated", "filed": parse_date(filed) or "", "url": url}
            for end, group, filed, url in files if parse_date(end) and (url or "").endswith(".xml")]


def _month_end(year: int, month: int) -> date:
    if month < 1:
        year, month = year - 1, month + 12
    return (date(year, month, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def last_quarters(latest: str, count: int) -> List[str]:
    ends = [date.fromisoformat(latest)]
    while len(ends) < count:
        ends.append(_month_end(ends[-1].year, ends[-1].month - 3))
    return [str(e) for e in reversed(ends)]


def build_table(by_quarter: Dict[str, Figures], ends: List[str]) -> Optional[Dict[str, Any]]:
    """Rows for consecutive quarters. A quarter without a file stays empty, so columns never shift."""
    latest = next((by_quarter[e] for e in reversed(ends) if by_quarter.get(e)), None)
    layout = next((rows for tag, rows in LAYOUTS if latest and tag in latest), None)
    if not layout:
        return None
    while ends and not by_quarter.get(ends[0]):
        ends = ends[1:]
    rows = []
    for label, unit, calculate in layout:
        values = [calculate(by_quarter[e]) if by_quarter.get(e) else None for e in ends]
        if unit == "₹ Cr":
            values = [None if v is None else round(v / 1e7, 2) for v in values]
        values = [None if v is None else round(v, 1 if unit == "%" else 2) for v in values]
        if any(v is not None for v in values) and not (label == "Exceptional Items" and not any(values)):
            rows.append({"metric": label, "values": values, "unit": unit, "highlight": label in ("Operating Profit", "Net Profit")})
    return {"quarters": [date.fromisoformat(e).strftime("%b %Y") for e in ends], "rows": rows,
            "missing": [date.fromisoformat(e).strftime("%b %Y") for e in ends if not by_quarter.get(e)]}


def get_official_quarters(ticker: str) -> Optional[Dict[str, Any]]:
    symbol = nse_client.bare_symbol(ticker)
    files = _files(symbol)
    if not files:
        return None
    latest = max(f["end"] for f in files)
    group = any(f["group"] for f in files if f["end"] == latest)  # never mix group and single-company figures
    ends = last_quarters(latest, QUARTERS)
    chosen: Dict[str, Dict[str, Any]] = {}
    for file in files:
        if file["group"] == group and file["end"] in ends and (file["end"] not in chosen or file["filed"] > chosen[file["end"]]["filed"]):
            chosen[file["end"]] = file  # the newest version of a corrected result

    failed = []

    def read(file: Dict[str, Any]) -> Figures:
        try:
            return parse_quarter(nse_client.download_filing(file["url"]), file["end"])
        except (ValueError, ET.ParseError) as error:
            logger.warning("Quarterly file for %s %s failed: %s", symbol, file["end"], type(error).__name__)
            failed.append(file["end"])
            return {}

    with ThreadPoolExecutor(max_workers=4) as pool:
        by_quarter = dict(zip(chosen, pool.map(read, chosen.values())))
    table = build_table(by_quarter, ends)
    return table and {**table, "data_source": "nse", "consolidated": group, "complete": not failed}


def get_quarterly_results(ticker: str) -> Dict[str, Any]:
    ticker = normalize_ticker(ticker)
    key = f"quarterly_v4:{ticker}"
    cached = cache_manager.get(key)
    if cached:
        return cached
    try:
        result = get_official_quarters(ticker)
    except ValueError as error:
        logger.info("NSE quarterly results for %s failed: %s", ticker, error)
        result = None
    if not result:
        return get_yahoo_quarters(ticker)
    result = {"ticker": ticker, **result}
    cache_manager.set(key, result, ttl=6 * 3600 if result["complete"] else 300)
    return result
