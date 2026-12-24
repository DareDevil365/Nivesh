"""
The Snowflake: five sides of a company, each scored 0 to 6 from separate checks.

Every check carries the company's figure and the level it was compared with, so a score can be
followed line by line. A figure that is missing is shown as missing and left out of the score,
and a side with too few figures gets no score at all.
"""
import logging
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Callable, Dict, List, Optional

import yfinance as yf

from services.cache_manager import cache_manager
from services.data_fetcher import get_inr_rates, normalize_ticker
from services.forensic_engine import FINANCIAL_SECTORS
from services.market_table import get_market_table
from services.verdict import MAX_PEERS, MIN_PEERS, load_valuation, past_is_comparable, profit_trouble, yearly_growth

logger = logging.getLogger(__name__)

FULL = 6
MIN_KNOWN = 3
MIN_ANALYSTS = 3
SIDES = {"value": "Value", "future": "Future", "past": "Past", "health": "Health", "dividend": "Dividend"}
Check = Dict[str, Any]


def _ratio(top: Optional[float], bottom: Optional[float], scale: float = 1.0) -> Optional[float]:
    return None if top is None or not bottom or bottom <= 0 else top / bottom * scale


def check(title: str, value: Optional[float], limit: Optional[float], above: bool, show: str, against: str, why_missing: str) -> Check:
    """Passes when value is at least (above) or at most (not above) the limit. show formats the two figures."""
    if value is None or limit is None:
        return {"title": title, "status": "unknown", "figure": None, "needs": None, "text": why_missing}
    passed = value >= limit if above else value <= limit
    return {"title": title, "status": "pass" if passed else "fail", "figure": show.format(value),
            "needs": f"{'at least' if above else 'at most'} {show.format(limit)}", "text": against}


def side(checks: List[Check], note: Optional[str] = None) -> Dict[str, Any]:
    known = [c for c in checks if c["status"] != "unknown"]
    passed = sum(c["status"] == "pass" for c in known)
    scored = len(known) >= MIN_KNOWN
    if not note:
        note = f"Passed {passed} of {len(known)} checks" + (f"; {len(checks) - len(known)} could not be done." if len(known) < len(checks) else ".")
        if not scored:
            note = f"Not scored: only {len(known)} of {len(checks)} checks could be done, and {MIN_KNOWN} are needed."
    return {"score": round(passed / len(known) * FULL, 1) if scored else None, "passed": passed, "known": len(known), "note": note, "checks": checks}


def value_side(p: Dict[str, Any], years: List[Dict[str, Any]], valuation: Dict[str, Any], peers: List[Dict[str, Any]], outlook: Dict[str, Any], financial: bool) -> Dict[str, Any]:
    pe = p.get("pe") if (p.get("pe") or 0) > 0 else None
    middle = lambda field: median(v) if len(v := [r[field] for r in peers if (r[field] or 0) > 0]) >= MIN_PEERS else None  # noqa: E731
    pe_band, pb_band = valuation.get("pe_bands") or {}, valuation.get("pb_bands") or {}
    changed = "Today's figure and the one from its last accounts are far apart, as happens after a demerger or merger, so its past is no guide."
    split = [bool(band) and not past_is_comparable(p.get(field), band["current"]) for band, field in ((pe_band, "pe"), (pb_band, "pb"))]
    needed, achieved = valuation["reverse_dcf"].get("implied_growth_pct"), yearly_growth(years, "revenue")
    growth, basis = outlook.get("profit_next"), "analysts expect next year"
    if growth is None:
        past = yearly_growth(years, "net_income")
        growth, basis = (past["pct"], f"it managed over the last {past['years']} years") if past else (None, "")
    trouble = profit_trouble(p.get("pe"), years)
    eps, last = p.get("eps"), next((y["net_income"] for y in years if y.get("net_income") is not None), None)
    no_profit = "It has no profit to compare the price with."
    if eps is not None and eps < 0:
        no_profit = f"It lost ₹{-eps:.1f} a share over the last 12 months, so there is no profit to compare the price with." + (" It did make a profit in its last full year." if last and last > 0 else "")
    checks = [
        check("Price to profit, against its sector", pe, middle("pe"), False, "{:.1f}", f"P/E compared with the middle of the {len(peers)} largest others in its sector.", no_profit if pe is None else "Too few similar companies to compare with."),
        check("Price to net worth, against its sector", p.get("pb"), middle("pb"), False, "{:.1f}", "P/B compared with the middle of the same companies.", "The net worth figures are missing."),
        check("Price to profit, against its own past", None if split[0] or trouble else pe_band.get("current"), pe_band.get("median"), False, "{:.1f}", f"P/E compared with its own usual level over {pe_band.get('years')} years.", f"{trouble}, so this figure would mislead." if trouble else changed if split[0] else "Not enough profitable years to know its usual level."),
        check("Price to net worth, against its own past", None if split[1] else pb_band.get("current"), pb_band.get("median"), False, "{:.1f}", f"P/B compared with its own usual level over {pb_band.get('years')} years.", changed if split[1] else "Not enough yearly figures to know its usual level."),
        check("Price for the growth (PEG)", _ratio(pe, growth), 1.0, False, "{:.1f}", f"P/E divided by the {growth or 0:.0f}% profit growth {basis}. 1 or less is usually seen as good value.",
              no_profit if pe is None else "There is no growth figure to use."),
    ]
    if pe is not None and growth is not None and growth <= 0:
        checks[-1].update(status="fail", figure=f"{growth:.0f}% growth", needs="some growth", text="Profit is not expected to grow, so there is no growth to pay for.")
    if not financial:
        checks.append(check("Growth the price already expects", needed, achieved and achieved["pct"], False, "{:.0f}% a year",
                            "Growth in cash needed to justify the price, compared with how fast sales have really grown.", "It has no steady free cash flow to work this out from."))
    return side(checks)


def future_side(p: Dict[str, Any], outlook: Dict[str, Any]) -> Dict[str, Any]:
    few = f"Fewer than {MIN_ANALYSTS} analysts publish forecasts for it."
    payout, roe = p.get("payout_ratio"), p.get("roe")
    own = None if roe is None or roe <= 0 or payout is None else roe * max(1 - payout / 100, 0)
    who = f"The average forecast of {outlook.get('analysts')} analysts for next year. Forecasts are often too hopeful."
    return side([
        check("Expected profit growth", outlook.get("profit_next"), 10, True, "{:.0f}%", who, few),
        check("Expected sales growth", outlook.get("sales_next"), 10, True, "{:.0f}%", who, few),
        check("Forecasts holding up", outlook.get("revision"), -1, True, "{:+.1f}%", "How much analysts changed this year's profit forecast in the last 90 days.", few),
        check("Sales in the latest quarter", p.get("revenue_growth_yoy"), 10, True, "{:.0f}%", "Compared with the same quarter a year ago.", "The quarterly figures are missing."),
        check("Profit in the latest quarter", p.get("profit_growth_yoy"), 10, True, "{:.0f}%", "Compared with the same quarter a year ago.", "The quarterly figures are missing, or it made a loss."),
        check("Growth it can pay for itself", own, 10, True, "{:.0f}% a year", "Return on equity times the share of profit it keeps instead of paying out.", "The return on equity or the payout is missing."),
    ])


def past_side(years: List[Dict[str, Any]], roce: Optional[float], financial: bool) -> Dict[str, Any]:
    known = [y for y in years[:4] if y.get("net_income") is not None]
    sales, profit = yearly_growth(years, "revenue"), yearly_growth(years, "net_income")
    now, old = (known[0], known[-1]) if len(known) >= 3 else (None, None)
    margin = now and _ratio(now["net_income"], now["revenue"], 100)
    before = old and _ratio(old["net_income"], old["revenue"], 100)
    short = "Fewer than three yearly reports are available."
    checks = [
        check("Sales growth", sales and sales["pct"], 10, True, "{:.0f}% a year", f"Average over {sales['years'] if sales else 0} years.", short),
        check("Profit growth", profit and profit["pct"], 10, True, "{:.0f}% a year", f"Average over {profit['years'] if profit else 0} years.", "It made a loss in the first or last year, so growth cannot be worked out." if now else short),
        check("Profitable every year", float(sum(y["net_income"] > 0 for y in known)) if now else None, float(len(known)), True, "{:.0f} years", f"Years with a profit out of the last {len(known)}.", short),
        check("Return on equity", _ratio(known[0]["net_income"], known[0].get("equity"), 100) if known else None, 15, True, "{:.0f}%", "Last year's profit on every ₹100 of the owners' money.", "Net worth is missing or negative."),
        check("Margin compared with before", margin, before, True, "{:.1f}%", f"Profit kept from every ₹100 of sales, compared with {old['date'][:4] if old else 'before'}.", short),
    ]
    if not financial:
        checks.append(check("Return on all capital (ROCE)", roce, 15, True, "{:.0f}%", "Profit before interest and tax on all the money it uses, borrowed money included.", "The figures needed are missing."))
    return side(checks)


def health_side(p: Dict[str, Any], years: List[Dict[str, Any]], pledged: Optional[float], financial: bool) -> Dict[str, Any]:
    now = years[0] if years else {}
    pledge = check("Shares pledged by the owners", pledged, 5, False, "{:.1f}%", "Part of the promoters' shares given as security for loans.", "The NSE has no pledge figure for it right now.")
    if financial:
        return side([
            check("Owners' money behind its assets", _ratio(now.get("equity"), now.get("total_assets"), 100), 8, True, "{:.1f}%", "The cushion against bad loans. Normal debt checks do not suit banks and lenders, so this side uses their own.", "The figures needed are missing."),
            check("Return on assets", _ratio(now.get("net_income"), now.get("total_assets"), 100), 1, True, "{:.1f}%", "About 1% or more is seen as healthy for a lender.", "The figures needed are missing."),
            pledge,
        ])
    debt_equity, cash = p.get("debt_equity"), now.get("operating_cash_flow")
    debt = debt_equity * now["equity"] if debt_equity is not None and (now.get("equity") or 0) > 0 else None
    both = [y for y in years[:4] if y.get("operating_cash_flow") is not None and y.get("net_income") is not None]
    earned = sum(y["net_income"] for y in both)
    if debt is not None and debt <= 0:
        repay = {"title": "Cash to repay debt", "status": "pass", "figure": "No debt", "needs": None, "text": "It owes no loans."}
    else:
        repay = check("Cash to repay debt", _ratio(cash, debt, 100), 20, True, "{:.0f}%", "Last year's operating cash as a share of all loans. 20% would repay them in five years.", "The figures needed are missing.")
    return side([
        check("Bills due within a year", _ratio(now.get("current_assets"), now.get("current_liabilities")) or p.get("current_ratio"), 1, True, "{:.1f}", "Short-term assets for every ₹1 due within a year.", "The figures needed are missing."),
        check("Debt", debt_equity, 0.5, False, "₹{:.2f}", "Loans for every ₹1 of the owners' money.", "The debt figure is missing."),
        repay,
        check("Interest it can afford", p.get("interest_coverage"), 3, True, "{:.1f} times", "Profit before interest and tax, compared with the interest it pays.", "No interest figure is reported."),
        check("Real cash behind the profit", _ratio(sum(y["operating_cash_flow"] for y in both), earned, 100) if len(both) >= 2 else None, 80, True, "{:.0f}%", f"Operating cash as a share of profit over {len(both)} years.", "It has not made a profit overall in these years, or figures are missing."),
        pledge,
    ])


def dividend_side(p: Dict[str, Any], years: List[Dict[str, Any]], rate: Optional[float], dividends: Optional[Dict[str, float]], today: datetime, financial: bool) -> Dict[str, Any]:
    if dividends is None:
        return side([], "Not scored: the dividend history could not be loaded.")
    day = lambda back: (today - timedelta(days=back)).strftime("%Y-%m-%d")  # noqa: E731
    paid = lambda start, stop: sum(v for d, v in dividends.items() if day(start) < d <= day(stop))  # noqa: E731
    last = paid(365, 0)
    if last <= 0:
        return side([], "Not scored: it paid no dividend in the last year. Growing companies often keep the money, so this does not lower the overall score.")
    price, now = p.get("current_price"), years[0] if years else {}
    cost = last * now["shares"] / 1e7 if now.get("shares") else None
    free = now["free_cash_flow"] * rate / 1e7 if rate and now.get("free_cash_flow") is not None else None
    earlier = [paid(365 * (n + 1), 365 * n) for n in (1, 2, 3)]
    streak = sum(paid(365 * (n + 1), 365 * n) > 0 for n in range(5))
    checks = [
        check("Dividend for the price", _ratio(last, price, 100), 1.5, True, "{:.1f}%", "Dividends of the last 12 months as a share of the price.", "The price is missing."),
        check("High dividend", _ratio(last, price, 100), 3, True, "{:.1f}%", "The same figure against a high bar.", "The price is missing."),
        check("Share of profit paid out", p.get("payout_ratio") or None, 75, False, "{:.0f}%", "Paying out nearly everything leaves little for bad years.", "The payout figure is missing."),
        check("Not cut", last, sum(earlier) / 3 if all(earlier) else None, True, "₹{:.1f}", "Last 12 months compared with the average of the three years before. One-off special dividends can distort this.", "It has not paid for long enough to tell."),
        check("Paid every year", float(streak), 5, True, "{:.0f} years", "Years with a dividend out of the last five.", ""),
    ]
    if not financial:
        checks.append(check("Paid from real cash", cost, free, False, "₹{:,.0f} crore", "The cost of the dividend compared with last year's free cash flow.", "The cash flow figures are missing."))
    return side(checks)


def build(p: Dict[str, Any], years: List[Dict[str, Any]], valuation: Dict[str, Any], peers: List[Dict[str, Any]], outlook: Dict[str, Any],
          dividends: Optional[Dict[str, float]], pledged: Optional[float], rate: Optional[float], today: datetime) -> Dict[str, Any]:
    financial = (p.get("sector") or "").lower() in FINANCIAL_SECTORS
    sides = {
        "value": value_side(p, years, valuation, peers, outlook, financial), "future": future_side(p, outlook),
        "past": past_side(years, p.get("roce"), financial), "health": health_side(p, years, pledged, financial),
        "dividend": dividend_side(p, years, rate, dividends, today, financial),
    }
    scores = [s["score"] for s in sides.values() if s["score"] is not None]
    return {
        "sides": [{"id": k, "label": SIDES[k], **v} for k, v in sides.items()],
        "overall": round(sum(scores) / len(scores), 1) if len(scores) >= MIN_KNOWN else None, "scored": len(scores), "out_of": FULL,
        "passed": sum(s["passed"] for s in sides.values()), "known": sum(s["known"] for s in sides.values()),
    }


def _optional(what: str, action: Callable[[], Any]) -> Any:
    try:
        return action()
    except Exception as error:  # Yahoo raises many kinds of errors for companies it covers thinly
        logger.info("%s unavailable: %s", what, type(error).__name__)
        return None


def get_outlook(stock: yf.Ticker) -> Dict[str, Any]:
    """Analyst forecasts, only where enough analysts publish one."""
    def cell(frame: Any, row: str, column: str) -> Optional[float]:
        try:
            value = float(frame.loc[row, column])
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        return value if value == value else None

    profit = _optional("Profit forecast", lambda: stock.earnings_estimate)
    analysts = cell(profit, "+1y", "numberOfAnalysts") or 0
    if analysts < MIN_ANALYSTS:
        return {}
    sales, trend = _optional("Sales forecast", lambda: stock.revenue_estimate), _optional("Forecast changes", lambda: stock.eps_trend)
    percent = lambda v: None if v is None else round(v * 100, 1)  # noqa: E731
    now, before = cell(trend, "0y", "current"), cell(trend, "0y", "90daysAgo")
    return {
        "analysts": int(analysts), "profit_next": percent(cell(profit, "+1y", "growth")) if (cell(profit, "+1y", "yearAgoEps") or 0) > 0 else None,
        "sales_next": percent(cell(sales, "+1y", "growth")) if (cell(sales, "+1y", "numberOfAnalysts") or 0) >= MIN_ANALYSTS else None,
        "revision": round((now / before - 1) * 100, 1) if now is not None and before and before > 0 else None,
    }


def get_snowflake(ticker: str, pledged: Optional[float] = None) -> Dict[str, Any]:
    ticker = normalize_ticker(ticker)
    key = f"snowflake_v2:{ticker}"
    cached = cache_manager.get(key)
    if cached:
        return cached
    data, stock = load_valuation(ticker), yf.Ticker(ticker)
    p, years = data["profile"], data["years"]
    rows = [r for r in get_market_table() if r["sector"] == p.get("sector") and r["ticker"] != ticker][:MAX_PEERS]
    paid = _optional("Dividends", lambda: stock.dividends)
    dividends = None if paid is None else {i.strftime("%Y-%m-%d"): float(v) for i, v in paid.items()}
    rate = None
    if years:
        currency = _optional("Currency", lambda: (stock.info or {}).get("financialCurrency")) or "INR"
        rate = get_inr_rates(currency, [years[0]["date"]]).get(years[0]["date"])
    result = {"ticker": ticker, **build(p, years, data["valuation"], rows, get_outlook(stock), dividends, pledged, rate, datetime.now())}
    cache_manager.set(key, result, ttl=3600)
    return result
