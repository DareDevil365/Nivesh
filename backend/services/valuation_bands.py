"""
Historical valuation bands and DCF maths, computed from reported statements and
actual prices. Anything that can't be computed is None with a reason.
"""
from statistics import median, stdev
from typing import Any, Dict, List, Optional

import pandas as pd

from services.forensic_engine import FINANCIAL_SECTORS

# Annual results are typically published within about two months of year end. Using
# them only after that avoids pricing in earnings nobody had seen yet.
REPORTING_LAG_DAYS = 60
MIN_OBSERVATIONS = 250  # about one trading year

DISCOUNT_RATE = 0.11
TERMINAL_GROWTH = 0.04
FORECAST_YEARS = 5
SCENARIOS = {
    "bear": {"growth_pct": 8.0, "discount_pct": 12.0},
    "base": {"growth_pct": 12.0, "discount_pct": 11.0},
    "bull": {"growth_pct": 18.0, "discount_pct": 10.0},
}


def per_share_history(years: List[Dict[str, Any]], rates: Dict[str, float], field: str) -> List[Dict[str, Any]]:
    """INR per-share value of `field` for each year that reports it, oldest first."""
    out = []
    for y in years:
        if y.get(field) is None or not y.get("shares") or y["date"] not in rates:
            continue
        out.append({
            "known_from": (pd.Timestamp(y["date"]) + pd.Timedelta(days=REPORTING_LAG_DAYS)).strftime("%Y-%m-%d"),
            "value": y[field] / y["shares"] * rates[y["date"]],
        })
    return sorted(out, key=lambda e: e["known_from"])


def multiple_series(bars: List[Dict[str, Any]], per_share: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Price divided by the latest per-share figure known on each day. Skips losses."""
    series, i = [], -1
    for bar in bars:
        while i + 1 < len(per_share) and per_share[i + 1]["known_from"] <= bar["time"]:
            i += 1
        if i >= 0 and per_share[i]["value"] > 0:
            series.append({"time": bar["time"], "value": bar["close"] / per_share[i]["value"]})
    return series


def compute_bands(bars: List[Dict[str, Any]], per_share: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    series = multiple_series(bars, per_share)
    # The last bar must be covered, otherwise "current" would be stale
    if len(series) < MIN_OBSERVATIONS or series[-1]["time"] != bars[-1]["time"]:
        return None
    values = [p["value"] for p in series]
    mid, sd = median(values), stdev(values)

    def level(k: int) -> Optional[float]:
        v = mid + k * sd
        return round(v, 1) if v > 0 else None

    return {
        "median": round(mid, 1),
        "plus_1sd": level(1), "minus_1sd": level(-1),
        "plus_2sd": level(2), "minus_2sd": level(-2),
        "current": round(values[-1], 1),
        "from": series[0]["time"], "to": series[-1]["time"],
        "years": round((pd.Timestamp(series[-1]["time"]) - pd.Timestamp(series[0]["time"])).days / 365.25, 1),
    }


def dcf_value(fcf_per_share: float, growth: float, discount: float, terminal: float = TERMINAL_GROWTH) -> float:
    """Two-stage DCF value per share: explicit growth, then a Gordon terminal value."""
    pv, fcf = 0.0, fcf_per_share
    for t in range(1, FORECAST_YEARS + 1):
        fcf *= 1 + growth
        pv += fcf / (1 + discount) ** t
    return pv + fcf * (1 + terminal) / (discount - terminal) / (1 + discount) ** FORECAST_YEARS


def implied_growth(price: float, fcf_per_share: float, low: float = -0.5, high: float = 1.0) -> Optional[float]:
    """Growth rate at which the DCF value equals the price, or None if outside the range."""
    if not dcf_value(fcf_per_share, low, DISCOUNT_RATE) <= price <= dcf_value(fcf_per_share, high, DISCOUNT_RATE):
        return None
    for _ in range(60):
        mid = (low + high) / 2
        if dcf_value(fcf_per_share, mid, DISCOUNT_RATE) < price:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def compute_reverse_dcf(
    price: Optional[float], sector: str, years: List[Dict[str, Any]], rates: Dict[str, float]
) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "available": False, "implied_growth_pct": None, "fcf_per_share": None, "matrix": None,
        "discount_rate_wacc_pct": DISCOUNT_RATE * 100, "terminal_growth_pct": TERMINAL_GROWTH * 100,
        "scenarios": SCENARIOS,
    }
    if (sector or "").lower() in FINANCIAL_SECTORS:
        result["explanation"] = "Free cash flow is not a meaningful measure for banks and other financial companies."
        return result

    # Average up to three years, because one year of capex can swing free cash flow heavily
    recent = per_share_history(years, rates, "free_cash_flow")[-3:]
    if not price or not recent:
        result["explanation"] = "Free cash flow is not reported in the data source."
        return result
    fcf = sum(y["value"] for y in recent) / len(recent)
    result["fcf_per_share"] = round(fcf, 2)
    basis = f"{len(recent)}-year average free cash flow of ₹{fcf:.2f} per share"
    if fcf <= 0:
        result["explanation"] = f"The {basis} is not positive, so a DCF can't be computed."
        return result

    result["available"] = True
    result["matrix"] = {
        f"{name}_target": round(dcf_value(fcf, s["growth_pct"] / 100, s["discount_pct"] / 100))
        for name, s in SCENARIOS.items()
    }
    growth = implied_growth(price, fcf)
    if growth is None:
        result["explanation"] = f"At ₹{price}, the implied growth is outside -50% to 100% a year, based on {basis}."
    else:
        result["implied_growth_pct"] = round(growth * 100, 1)
        result["explanation"] = (
            f"₹{price} assumes free cash flow changes by {growth * 100:.1f}% a year for "
            f"{FORECAST_YEARS} years, starting from the {basis}."
        )
    return result


def _zone(pe: Optional[Dict[str, Any]]) -> Dict[str, str]:
    if pe is None:
        return {
            "valuation_zone": "Unavailable", "valuation_status": "unavailable",
            "valuation_comment": "Not enough history with positive reported earnings to build P/E bands.",
        }
    basis = f"P/E of {pe['current']}x on the last annual earnings, against a {pe['years']}-year median of {pe['median']}x."
    if pe["plus_1sd"] is not None and pe["current"] >= pe["plus_1sd"]:
        zone, status = "Above +1SD of its own history", "negative"
    elif pe["minus_1sd"] is not None and pe["current"] <= pe["minus_1sd"]:
        zone, status = "Below -1SD of its own history", "positive"
    else:
        zone, status = "Within 1SD of its median", "neutral"
    return {"valuation_zone": zone, "valuation_status": status, "valuation_comment": basis}


def compute_valuation(
    profile: Dict[str, Any], years: List[Dict[str, Any]], bars: List[Dict[str, Any]], rates: Dict[str, float]
) -> Dict[str, Any]:
    price = profile.get("current_price") or None
    pe_bands = compute_bands(bars, per_share_history(years, rates, "net_income")) if bars else None
    pb_bands = compute_bands(bars, per_share_history(years, rates, "equity")) if bars else None
    return {
        "ticker": profile.get("ticker"),
        "current_price": price,
        "pe_bands": pe_bands,
        "pb_bands": pb_bands,
        **_zone(pe_bands),
        "reverse_dcf": compute_reverse_dcf(price, profile.get("sector") or "", years, rates),
    }
