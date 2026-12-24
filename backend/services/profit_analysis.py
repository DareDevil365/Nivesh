"""
Where a company's sales go, why its profit changed, and how good its returns are.

Yahoo is the main source. The AC data is asked for again each time and fills a gap only on lines
where it agreed with Yahoo in every year both have, so old or wrong AC figures cannot slip in.
"""
from datetime import date
from typing import Any, Dict, List, Optional

from services import ac_client
from services.data_fetcher import get_annual_statements, get_company_profile, get_inr_rates
from services.forensic_engine import FINANCIAL_SECTORS

MIN_SHARED_YEARS = 2
NEEDED = ("revenue", "net_income")
COSTS = {"running": "Running costs", "interest": "Interest", "depreciation": "Wear and tear (depreciation)", "tax": "Tax and other"}


def trusted_fields(main: Dict[str, Dict[str, Any]], second: Dict[str, Dict[str, float]]) -> Dict[str, bool]:
    result = {}
    for field in ac_client.FIELDS:
        pairs = [(main[d].get(field), row.get(field)) for d, row in second.items() if d in main]
        pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
        if pairs:
            result[field] = len(pairs) >= MIN_SHARED_YEARS and all(ac_client.agrees(a, b) for a, b in pairs)
    return result


def combine(years: List[Dict[str, Any]], second: Dict[str, Dict[str, float]]) -> List[Dict[str, Any]]:
    """Yahoo's years, with gaps and older years filled from trusted AC lines. Oldest first."""
    main = {y["date"]: y for y in years}
    trusted = {f for f, ok in trusted_fields(main, second).items() if ok}
    newest, rows = max(main, default=""), []
    for day in sorted({*main, *(d for d in second if d < newest)}):
        row, filled = dict(main.get(day, {"date": day})), []
        for field in trusted:
            if row.get(field) is None and second.get(day, {}).get(field) is not None:
                row[field] = second[day][field]
                filled.append(field)
        if all(row.get(f) is not None for f in NEEDED):
            rows.append({**row, "date": day, "from_ac": sorted(filled)})
    return rows


def split_sales(row: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """The parts of sales that did not become profit. They add up to sales minus net profit."""
    pretax, interest, wear = row.get("pretax_income"), row.get("interest"), row.get("depreciation")
    if pretax is None or wear is None or row["revenue"] <= 0:
        return None
    interest = interest or 0.0
    return {"running": row["revenue"] - pretax - interest - wear, "interest": interest, "depreciation": wear, "tax": pretax - row["net_income"]}


def explain_change(before: Dict[str, Any], after: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    """Splits the change in net profit into more sales and each cost taking a different share of them."""
    old, new = split_sales(before), split_sales(after)
    if not old or not new:
        return None
    parts = [{"label": "Change in sales", "amount": (after["revenue"] - before["revenue"]) * before["net_income"] / before["revenue"]}]
    for key, label in COSTS.items():
        parts.append({"label": label, "amount": -(new[key] / after["revenue"] - old[key] / before["revenue"]) * after["revenue"]})
    return parts


def _ratio(top: Optional[float], bottom: Optional[float], scale: float = 100) -> Optional[float]:
    return round(top / bottom * scale, 1) if top is not None and bottom and bottom > 0 else None


def measures(row: Dict[str, Any], financial: bool) -> Dict[str, Any]:
    parts = None if financial else split_sales(row)
    before_tax_and_interest = row["pretax_income"] + (row.get("interest") or 0) if row.get("pretax_income") is not None else None
    return {
        "net_margin": _ratio(row["net_income"], row["revenue"]),
        "operating_margin": None if financial else _ratio(before_tax_and_interest, row["revenue"]),
        "roe": _ratio(row["net_income"], row.get("equity")),
        "asset_turns": _ratio(row["revenue"], row.get("total_assets"), 1),
        "leverage": _ratio(row.get("total_assets"), row.get("equity"), 1),
        "cash_backing": None if financial else _ratio(row.get("operating_cash_flow"), row["net_income"]),
        "per_100": {k: round(v / row["revenue"] * 100, 1) for k, v in parts.items()} if parts else None,
    }


def _yearly_growth(rows: List[Dict[str, Any]], field: str) -> Optional[float]:
    first, last, span = rows[0][field], rows[-1][field], int(rows[-1]["date"][:4]) - int(rows[0]["date"][:4])
    return round(((last / first) ** (1 / span) - 1) * 100, 1) if span > 0 and first > 0 and last > 0 else None


def ac_report(years: List[Dict[str, Any]], second: Optional[Dict[str, Dict[str, float]]], rows: List[Dict[str, Any]], currency: str) -> Dict[str, Any]:
    if currency != "INR":
        return {"used": False, "reason": f"Yahoo reports this company in {currency}, so the two could not be compared."}
    if second is None:
        return {"used": False, "reason": "It did not answer, or does not cover this company."}
    check = ac_client.compare(years, second)
    latest, newest = max(second, default=None), max((y["date"] for y in years), default=None)
    trusted = trusted_fields({y["date"]: y for y in years}, second)
    return {
        "used": any(r["from_ac"] for r in rows), "reason": None, "checked": check["checked"], "matched": check["matched"],
        "latest": latest, "months_old": (date.today() - date.fromisoformat(latest)).days // 30 if latest else None,
        "behind": bool(latest and newest and latest < newest),
        "rejected": sorted(f for f, ok in trusted.items() if not ok),
        "added_years": [r["date"] for r in rows if "revenue" in r["from_ac"]],
    }


def get_profit_analysis(ticker: str) -> Dict[str, Any]:
    statements = get_annual_statements(ticker)
    years, currency = statements["years"], statements["currency"]
    if not years:
        raise ValueError("No yearly accounts are available for this company.")
    second = ac_client.fetch_years(ticker) if currency == "INR" else None
    rows = combine(years, second or {})
    if not rows:
        raise ValueError("The yearly accounts do not show both sales and profit.")
    try:
        financial = (get_company_profile(ticker).get("sector") or "").lower() in FINANCIAL_SECTORS
    except ValueError:
        financial = False
    rates = get_inr_rates(currency, [r["date"] for r in rows])
    crore = lambda row, value: round(value * rates[row["date"]] / 1e7, 1)  # noqa: E731
    change = explain_change(rows[-2], rows[-1]) if len(rows) > 1 and not financial and currency == "INR" else None
    return {
        "ticker": ticker, "financial": financial,
        "years": [{"date": r["date"], "revenue": crore(r, r["revenue"]), "net_income": crore(r, r["net_income"]), "from_ac": r["from_ac"],
                   **measures(r, financial)} for r in rows],
        "growth": {"years": int(rows[-1]["date"][:4]) - int(rows[0]["date"][:4]), "revenue": _yearly_growth(rows, "revenue"),
                   "net_income": _yearly_growth(rows, "net_income")} if currency == "INR" else None,
        "change": [{**p, "amount": crore(rows[-1], p["amount"])} for p in change] if change else None,
        "ac": ac_report(years, second, rows, currency),
    }
