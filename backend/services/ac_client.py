"""
Second source for yearly accounts (the AC financial API).

It is asked again on every request and never replaces the main source: its figures are compared
with it, and profit_analysis uses them only for gaps. In December 2026 its newest year was still
March 2025. Its inventory, receivables and operating profit often differ, so they are never read.
"""
import logging
from typing import Any, Dict, List, Optional

import httpx

from config import settings
from services.nse_client import bare_symbol, get_symbol_changes, number

logger = logging.getLogger(__name__)

TOLERANCE = 0.02
FIELDS = {
    "revenue": "revenue", "net_income": "netIncome", "pretax_income": "incomeBeforeTax", "interest": "interestExpense",
    "depreciation": "depreciationAndAmortization", "total_assets": "totalAssets", "equity": "totalStockholdersEquity",
    "current_assets": "totalCurrentAssets", "current_liabilities": "totalCurrentLiabilities", "operating_cash_flow": "operatingCashFlow",
}


def agrees(ours: float, theirs: float) -> bool:
    return abs(ours - theirs) <= TOLERANCE * max(abs(ours), abs(theirs), 1)


def _fetch(symbol: str) -> Optional[List[Dict[str, Any]]]:
    base = settings.AC_API_BASE_URL.rstrip("/")
    try:
        response = httpx.get(f"{base}/server/company/{symbol}.NS", headers={"x-api-key": settings.AC_API_KEY}, timeout=12)
        response.raise_for_status()
        rows = response.json().get("data")
        return [r for r in rows if isinstance(r, dict) and r.get("period") == "FY"] if isinstance(rows, list) else None
    except (httpx.HTTPError, ValueError, AttributeError) as error:
        logger.warning("AC API failed: %s", type(error).__name__)
        return None


def fetch_years(ticker: str) -> Optional[Dict[str, Dict[str, float]]]:
    """Yearly figures by date, or None when there is no key, no answer or no such company."""
    if not settings.AC_API_KEY or not settings.AC_API_BASE_URL.startswith("https://"):
        return None
    symbol = bare_symbol(ticker)
    rows = _fetch(symbol)
    if not rows:  # it still lists renamed companies under their old symbol
        old = [before for before, now in get_symbol_changes().items() if now == symbol]
        rows = _fetch(old[-1]) if old else None
    if not rows:
        return None
    years: Dict[str, Dict[str, float]] = {}
    for row in rows:
        values = {field: number(row.get(name)) for field, name in FIELDS.items()}
        # A zero here usually means "not known".
        years[str(row.get("date"))[:10]] = {f: v for f, v in values.items() if v}
    return years


def compare(years: List[Dict[str, Any]], second: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    checks = []
    for year in years:
        other = second.get(year["date"])
        for field in FIELDS:
            ours, theirs = year.get(field), (other or {}).get(field)
            if ours is None or theirs is None:
                continue
            checks.append({"date": year["date"], "field": field, "main": ours, "second": theirs, "matches": agrees(ours, theirs)})
    dates = sorted({c["date"] for c in checks}, reverse=True)
    return {
        "available": bool(checks), "checked": len(checks), "matched": sum(c["matches"] for c in checks),
        "mismatches": [c for c in checks if not c["matches"]], "years": dates,
        "latest_year_covered": bool(years and dates and dates[0] == years[0]["date"]),
        "reason": None if checks else "The second source has no matching figures for this company.",
    }


def cross_check(ticker: str, years: List[Dict[str, Any]]) -> Dict[str, Any]:
    second = fetch_years(ticker)
    if second is None:
        return {"available": False, "reason": "The second source is not set up, did not answer, or does not cover this company."}
    return compare(years, second)
