"""Plain-language reading of a company's annual balance sheet, profit and cash flow."""
from typing import Any, Dict, List, Optional

from services.forensic_engine import FINANCIAL_SECTORS


def _ratio(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or not b else a / b


def _change(now: Optional[float], before: Optional[float]) -> Optional[float]:
    return None if now is None or before is None or before <= 0 else (now / before - 1) * 100


def analyse(years: List[Dict[str, Any]], sector: str = "") -> List[Dict[str, str]]:
    """Findings from the latest year against the one before. Anything not reported is skipped."""
    if len(years) < 2:
        return []
    now, before = years[0], years[1]
    financial = sector.lower() in FINANCIAL_SECTORS
    found: List[Dict[str, str]] = []

    def add(status: str, title: str, text: str) -> None:
        found.append({"status": status, "title": title, "text": text})

    revenue, profit = _change(now["revenue"], before["revenue"]), _change(now["net_income"], before["net_income"])
    if revenue is not None:
        add("good" if revenue >= 10 else "bad" if revenue < 0 else "neutral", "Sales",
            f"Sales {'grew' if revenue >= 0 else 'fell'} {abs(revenue):.0f}% over the year.")
    if now["net_income"] is not None and now["net_income"] < 0:
        add("bad", "Profit", "The company made a loss.")
    elif profit is not None:
        add("good" if profit >= 10 else "bad" if profit < 0 else "neutral", "Profit",
            f"Net profit {'grew' if profit >= 0 else 'fell'} {abs(profit):.0f}% over the year.")
    if now["equity"] is not None and now["equity"] < 0:
        add("bad", "Net worth", "Liabilities are larger than assets, so net worth is negative.")

    shares = _change(now["shares"], before["shares"])
    if shares is not None and shares > 5:
        add("bad", "Dilution", f"Share count rose {shares:.0f}%, so each share owns less of the company.")

    if financial:
        return found  # the checks below do not suit banks and lenders

    cash = _ratio(now["operating_cash_flow"], now["net_income"])
    if cash is not None and now["net_income"] > 0:
        status = "good" if cash >= 0.9 else "bad" if cash < 0.6 else "neutral"
        add(status, "Cash behind profit", f"Every ₹100 of profit came with ₹{cash * 100:.0f} of operating cash.")
    leverage, leverage_before = _ratio(now["total_liabilities"], now["equity"]), _ratio(before["total_liabilities"], before["equity"])
    if leverage is not None and leverage_before is not None and leverage > 0 and leverage_before > 0:
        status = "good" if leverage < 0.8 else "bad" if leverage > 2 else "neutral"
        trend = "up from" if leverage > leverage_before + 0.05 else "down from" if leverage < leverage_before - 0.05 else "about the same as"
        add(status, "Liabilities", f"Owes ₹{leverage:.2f} for each ₹1 of shareholders' money, {trend} ₹{leverage_before:.2f}.")
    liquidity = _ratio(now["current_assets"], now["current_liabilities"])
    if liquidity is not None:
        add("good" if liquidity >= 1.5 else "bad" if liquidity < 1 else "neutral", "Short-term bills",
            f"Has ₹{liquidity:.2f} of short-term assets for each ₹1 due within a year.")
    receivables = _change(now["receivables"], before["receivables"])
    if receivables is not None and revenue is not None and receivables > revenue + 15:
        add("bad", "Unpaid customer bills", f"Money owed by customers grew {receivables:.0f}% while sales changed {revenue:.0f}%.")
    inventory = _change(now["inventory"], before["inventory"])
    if inventory is not None and revenue is not None and inventory > revenue + 20 and (now["inventory"] or 0) > 0.05 * (now["revenue"] or 0):
        add("bad", "Unsold stock", f"Inventory grew {inventory:.0f}% while sales changed {revenue:.0f}%.")
    if now["free_cash_flow"] is not None:
        positive = sum((y["free_cash_flow"] or 0) > 0 for y in years[:4])
        counted = sum(y["free_cash_flow"] is not None for y in years[:4])
        add("good" if positive == counted else "bad" if positive <= counted / 2 else "neutral", "Free cash",
            f"Had cash left after investment in {positive} of the last {counted} years.")
    return found


TABLE_FIELDS = ["revenue", "pretax_income", "net_income", "interest", "depreciation", "operating_cash_flow", "free_cash_flow", "total_assets", "total_liabilities",
                "equity", "current_assets", "current_liabilities", "receivables", "inventory"]


def table(years: List[Dict[str, Any]], rates: Dict[str, float]) -> List[Dict[str, Any]]:
    """Figures in ₹ crore, newest first."""
    rows = []
    for year in years:
        rate = rates.get(year["date"])
        if rate:
            rows.append({"date": year["date"], **{
                f: None if year.get(f) is None else round(year[f] * rate / 1e7, 1) for f in TABLE_FIELDS}})
    return rows
