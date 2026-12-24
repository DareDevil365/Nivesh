"""
For someone who owns a stock: selling now, waiting for a price, or holding on, each with what happened
to stocks that were once in a similar position. These are counts from the past, not a forecast.
"""
from typing import Any, Dict, Optional

import numpy as np

from services.data_fetcher import normalize_ticker
from services.signal_engine import get_past, get_snapshot

GAPS = (3.0, 6.0, 10.0)  # how close, in points, the distance from the 200-day average must be; widened if cases are few
RISK_BAND = 1.4
EVERY = 10  # days between samples, so one long slide is not counted on every single day
MIN_CASES, MAX_CASES = 200, 6000
SHORT, MONTH, QUARTER, HALF_YEAR = 2, 21, 63, 126
BIG_FALL = -10.0
CLEAR_LEAD = 1.0  # points; a smaller average difference is called a tie


def _share(mask: np.ndarray) -> int:
    return round(float(mask.mean()) * 100)


def find_cases(past: Dict[str, np.ndarray], gap: float, risk: float) -> Dict[str, Any]:
    """Past (day, stock) pairs that looked like this one, with a full half year of prices after them."""
    days = slice(0, past["close"].shape[0] - HALF_YEAR, EVERY)
    gaps, risks = past["gap"][days], past["risk"][days]
    alike = past["usable"][days] & (risks > risk / RISK_BAND) & (risks < risk * RISK_BAND)
    for width in GAPS:
        rows, columns = np.nonzero(alike & (np.abs(gaps - gap) <= width))
        if len(rows) >= MIN_CASES:
            break
    if len(rows) > MAX_CASES:
        chosen = np.random.default_rng(0).choice(len(rows), MAX_CASES, replace=False)
        rows, columns = rows[chosen], columns[chosen]
    return {"rows": rows * EVERY, "columns": columns, "width": width}


def judge(past: Dict[str, np.ndarray], cases: Dict[str, Any], target_pct: float) -> Dict[str, Any]:
    rows, columns = cases["rows"], cases["columns"]
    start = past["close"][rows, columns]
    path = (past["close"][rows[:, None] + np.arange(1, HALF_YEAR + 1), columns[:, None]] / start[:, None] - 1) * 100
    above = past["gap"][rows[:, None] + np.arange(1, HALF_YEAR + 1), columns[:, None]] > 0

    def wait(days: int) -> Dict[str, Any]:
        hit = (path[:, :days] >= target_pct).any(axis=1)
        missed = path[~hit, days - 1]
        return {"days": days, "reached_pct": _share(hit), "missed_middle_pct": round(float(np.median(missed)), 1) if len(missed) else None}

    def after(days: int) -> Dict[str, Any]:
        end = path[:, days - 1]
        return {"days": days, "lower_pct": _share(end < 0), "middle_pct": round(float(np.median(end)), 1),
                "bad_pct": round(float(np.percentile(end, 25)), 1), "good_pct": round(float(np.percentile(end, 75)), 1), "big_fall_pct": _share(end <= BIG_FALL)}

    nifty = (past["nifty"][rows[:, None] + np.arange(1, HALF_YEAR + 1)] / past["nifty"][rows][:, None] - 1) * 100
    hit = path[:, :MONTH] >= target_pct
    sold_at = np.where(hit.any(axis=1), hit.argmax(axis=1), MONTH - 1)
    every = np.arange(len(rows))
    waited = np.where(hit.any(axis=1), target_pct, path[every, MONTH - 1])
    # Selling now frees the money, so the other two choices are measured against putting it in the Nifty 50 instead.
    lead = {"wait": round(float((waited - nifty[every, sold_at]).mean()), 1), "hold": round(float((path[:, -1] - nifty[:, -1]).mean()), 1)}
    better = max(lead, key=lambda k: lead[k])
    best = better if lead[better] >= CLEAR_LEAD else "sell" if lead[better] <= -CLEAR_LEAD else "tie"
    return {"against_nifty": lead, "best": best, "wait": [wait(d) for d in (SHORT, 5, MONTH)], "after": [after(d) for d in (MONTH, QUARTER, HALF_YEAR)],
            "recovered_pct": _share(above.any(axis=1))}


def get_options(ticker: str, target: Optional[float] = None) -> Dict[str, Any]:
    ticker, snap, past = normalize_ticker(ticker), get_snapshot(), get_past()
    price, average, risk = (snap[k].get(ticker) for k in ("close", "average", "risk"))
    if any(v is None or v != v or v <= 0 for v in (price, average, risk)):
        return {"available": False, "reason": "It has traded for too short a time to compare it with past cases."}
    if snap["jumped"].get(ticker):
        return {"available": False, "reason": "A very large one-day move in the past year looks like a split or demerger, so its trend cannot be compared."}
    price, average, risk = float(price), float(average), float(risk)
    week = risk / np.sqrt(252) * np.sqrt(5) * 100
    target = target if target and target > price else round(price * (1 + week / 100), 1)
    gap = (price / average - 1) * 100
    cases = find_cases(past, gap, risk)
    if len(cases["rows"]) < MIN_CASES:
        return {"available": False, "reason": "Too few stocks were ever in a similar position to count what happened next."}
    return {
        "available": True, "price": round(price, 2), "average": round(average, 2), "gap_pct": round(gap, 1), "as_of": snap["as_of"],
        "target": target, "target_pct": round((target / price - 1) * 100, 1), "usual_move": {"two_days": round(float(week * np.sqrt(2 / 5)), 1), "week": round(float(week), 1)},
        "cases": len(cases["rows"]), "companies": len(np.unique(cases["columns"])), "gap_range": [round(gap - cases["width"]), round(gap + cases["width"])],
        "below": gap <= 0, **judge(past, cases, (target / price - 1) * 100),
    }
