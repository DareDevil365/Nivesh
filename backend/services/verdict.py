"""
Two plain answers about a company: does the price look cheap or expensive, and is the business
strong or weak. Each answer is a vote between separate checks, and every check is shown.
"""
from statistics import median
from typing import Any, Dict, List, Optional

from services import balance_sheet
from services.cache_manager import cache_manager
from services.data_fetcher import get_annual_statements, get_company_profile, get_inr_rates, get_price_history
from services.forensic_engine import FINANCIAL_SECTORS, compute_forensic_metrics
from services.market_table import get_market_table
from services.valuation_bands import compute_valuation

CHEAP_AT, EXPENSIVE_AT = 0.80, 1.25  # today's multiple divided by the normal one
SAME_WITHIN = 1.5  # two sources further apart than this are not describing the same company
GROWTH_GAP = 5.0  # points a year between the growth the price needs and the growth achieved
MIN_PEERS = 4
COLLAPSED = 0.25  # last year's profit is less than a quarter of its usual level
MAX_PEERS = 30


def load_valuation(ticker: str) -> Dict[str, Any]:
    profile = get_company_profile(ticker)
    statements = get_annual_statements(ticker)
    years, bars, rates = statements["years"], [], {}
    if years:
        dates = [y["date"] for y in years]
        bars = get_price_history(ticker, start=min(dates), adjust_dividends=False)
        rates = get_inr_rates(statements["currency"], dates)
    return {"profile": profile, "years": years, "valuation": compute_valuation(profile, years, bars, rates)}


def sector_pes(sector: str, leave_out: str) -> List[float]:
    """P/E of the largest companies in the sector."""
    rows = [r for r in get_market_table() if r["sector"] == sector and r["pe"] and r["ticker"] != leave_out]
    return [r["pe"] for r in sorted(rows, key=lambda r: -r["market_cap"])[:MAX_PEERS]]


def yearly_growth(years: List[Dict[str, Any]], field: str) -> Optional[Dict[str, float]]:
    """Average growth a year between the oldest and newest reported figure, up to four years."""
    known = [y for y in years[:4] if y.get(field) is not None]
    if len(known) < 3 or known[0][field] <= 0 or known[-1][field] <= 0:
        return None
    span = int(known[0]["date"][:4]) - int(known[-1]["date"][:4])
    return {"pct": ((known[0][field] / known[-1][field]) ** (1 / span) - 1) * 100, "years": span} if span >= 2 else None


def past_is_comparable(today: Optional[float], from_accounts: float) -> bool:
    """After a demerger the price is for a smaller company than the last accounts, which makes it look falsely cheap."""
    return not today or today <= 0 or 1 / SAME_WITHIN <= today / from_accounts <= SAME_WITHIN


def profit_trouble(pe: Optional[float], years: List[Dict[str, Any]]) -> Optional[str]:
    """Why today's P/E would mislead, or None. A P/E on almost no profit is huge without saying anything about the price."""
    profits = [y["net_income"] for y in years[:4] if y.get("net_income") is not None]
    if len(profits) >= 3 and median(profits[1:]) > 0 and profits[0] < median(profits[1:]) * COLLAPSED:
        if profits[0] < 0:
            return "It made a loss last year"
        if profits[1] > 0:
            return f"Profit fell {(1 - profits[0] / profits[1]) * 100:.0f}% last year" + (", and the last 12 months are a loss" if pe is None or pe <= 0 else "")
        return "Profit is far below its usual level"
    return "It made a loss over the last 12 months" if profits and profits[0] > 0 and (pe is None or pe <= 0) else None


def judge_price(profile: Dict[str, Any], years: List[Dict[str, Any]], valuation: Dict[str, Any], peers: List[float]) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    financial = (profile.get("sector") or "").lower() in FINANCIAL_SECTORS

    def add(title: str, vote: int, text: str) -> None:
        checks.append({"title": title, "vote": {-1: "expensive", 0: "fair", 1: "cheap"}[vote], "text": text})

    def compare(now: float, normal: float) -> int:
        return 1 if now / normal <= CHEAP_AT else -1 if now / normal >= EXPENSIVE_AT else 0

    price, usual = profile.get("current_price"), []
    trouble = profit_trouble(profile.get("pe"), years)
    for key, label, what in (("pe_bands", "P/E against its own past", "yearly profit"), ("pb_bands", "P/B against its own past", "net worth")):
        band = valuation.get(key) if key != "pe_bands" or not trouble else None
        if band and band["median"] > 0 and past_is_comparable(profile.get(key[:2]), band["current"]):
            add(label, compare(band["current"], band["median"]),
                f"Costs {band['current']} times its {what}. Its usual level over {band['years']} years is {band['median']}.")
            if price:
                usual.append(price * band["median"] / band["current"])
    pe, worth = profile.get("pe"), valuation.get("pb_bands")
    profits = [y["net_income"] for y in years[:4] if y.get("net_income") is not None]
    if trouble:
        average = sum(profits) / len(profits)
        if average > 0 and len(profits) >= 3 and worth and years[0].get("equity") and past_is_comparable(profile.get("pb"), worth["current"]) and len(peers) >= MIN_PEERS:
            times, normal = worth["current"] * years[0]["equity"] / average, median(peers)  # price / yearly profit, without needing the currency
            add("Price against an average year", compare(times, normal),
                f"{trouble}, so the usual P/E says little. The price is {times:.0f} times its average profit of the last {len(profits)} years. "
                f"The middle of its sector is {normal:.0f}. This only helps if profit recovers.")
    elif pe and pe > 0 and len(peers) >= MIN_PEERS:
        normal = median(peers)
        add("P/E against its sector", compare(pe, normal),
            f"P/E is {pe:.0f}. The middle of the {len(peers)} largest others in its sector is {normal:.0f}.")
    needed, achieved = valuation["reverse_dcf"].get("implied_growth_pct"), yearly_growth(years, "revenue")
    if needed is not None and achieved and not financial:
        gap = needed - achieved["pct"]
        add("Growth the price needs", -1 if gap >= GROWTH_GAP else 1 if gap <= -GROWTH_GAP else 0,
            f"Today's price needs cash flow to grow about {needed:.0f}% a year. Sales have grown {achieved['pct']:.0f}% a year.")

    votes = [{"cheap": 1, "fair": 0, "expensive": -1}[c["vote"]] for c in checks]
    if len(votes) < 2:
        status, label = "unknown", "Can't tell"
        summary = f"{trouble}, and there is too little else to value it on." if trouble else "It has no profit to value it on." if (pe is None or pe <= 0) else "Too few checks could be done to give a fair answer."
    else:
        average = sum(votes) / len(votes)
        if average >= 0.5:
            status, label = ("mixed", "Cheap if profit recovers") if trouble else ("cheap", "Looks undervalued")
        elif average <= -0.5:
            status, label = "expensive", "Looks overpriced"
        elif 1 in votes and -1 in votes:
            status, label = "mixed", "Mixed signs"
        else:
            status, label = "fair", "Looks fairly priced"
        parts = [f"{votes.count(v)} {word}" for v, word in ((1, "cheap"), (0, "fair"), (-1, "expensive")) if votes.count(v)]
        summary = f"{len(votes)} checks: {', '.join(parts)}."
    return {"status": status, "label": label, "summary": summary, "checks": checks,
            "usual_price": [round(min(usual)), round(max(usual))] if usual and len(votes) >= 2 and not trouble else None}


def judge_business(profile: Dict[str, Any], years: List[Dict[str, Any]], forensic: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    checks: List[Dict[str, str]] = []

    def add(status: str, title: str, text: str) -> None:
        checks.append({"status": status, "title": title, "text": text})

    def grade(value: float, good: float, bad: float) -> str:
        return "good" if value >= good else "bad" if value < bad else "neutral"

    years = [y for y in years if y.get("net_income") is not None and y.get("equity") is not None]
    if years and years[0]["equity"] > 0:
        roe = years[0]["net_income"] / years[0]["equity"] * 100
        add(grade(roe, 15, 8), "Return on equity", f"Earned ₹{roe:.0f} on every ₹100 of shareholders' money last year."
            if roe >= 0 else f"Lost ₹{-roe:.0f} on every ₹100 of shareholders' money last year.")
    for field, title in (("revenue", "Long-term sales growth"), ("net_income", "Long-term profit growth")):
        growth = yearly_growth(years, field)
        if growth:
            add(grade(growth["pct"], 10, 3), title, f"{'Grew' if growth['pct'] >= 0 else 'Fell'} {abs(growth['pct']):.0f}% a year over {growth['years']} years.")
    checks += balance_sheet.analyse(years, profile.get("sector") or "")
    if forensic:
        if forensic["beneish_m"].get("flagged"):
            add("bad", "Accounting check", "The Beneish M-Score flags the accounts for a closer look. It is a warning, not proof.")
        if forensic["altman_z"]["status"] == "negative":
            add("bad", "Bankruptcy risk check", "The Altman Z''-Score is in the danger zone.")
        pledged = forensic["promoter_pledge"].get("pledged_pct")
        if pledged is not None and pledged > 5:
            add("bad", "Pledged shares", f"Promoters pledged {pledged:.0f}% of their shares as loan security.")

    good, bad = (sum(c["status"] == s for c in checks) for s in ("good", "bad"))
    loss = bool(years) and years[0]["net_income"] < 0
    if len(checks) < 4:
        status, label, summary = "unknown", "Can't tell", "Too few yearly figures are available."
    else:
        score = (good - bad) / len(checks)
        if loss or score < 0:
            status, label = "weak", "Weak fundamentals"
        elif score >= 0.4:
            status, label = "strong", "Strong fundamentals"
        else:
            status, label = "average", "Average fundamentals"
        summary = f"{len(checks)} checks: {good} good, {bad} bad, {len(checks) - good - bad} in between."
        if loss:
            summary += " It made a loss last year."
    return {"status": status, "label": label, "summary": summary, "checks": checks}


NOTES = {
    ("cheap", "weak"): "It may be cheap for a good reason. Weak companies often stay cheap or fall further.",
    ("cheap", "strong"): "A good company at a low price is what value investors look for. Find out why others are selling before you decide.",
    ("expensive", "strong"): "A good company can still be a poor buy if you pay too much. The price already expects good news.",
    ("expensive", "weak"): "The price is high while the business is weak. That is a risky mix.",
}


def get_verdict(ticker: str, pledged: Optional[float] = None) -> Dict[str, Any]:
    data = load_valuation(ticker)
    profile = {**data["profile"], "pledged_shares_pct": pledged}
    price = judge_price(profile, data["years"], data["valuation"], sector_pes(profile.get("sector") or "", profile["ticker"]))
    business = judge_business(profile, data["years"], compute_forensic_metrics(profile, data["years"]) if data["years"] else None)
    return {"ticker": profile["ticker"], "price": profile.get("current_price"), "valuation": price, "fundamentals": business,
            "note": NOTES.get((price["status"], business["status"]))}
