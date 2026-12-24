import math
from typing import Any, Dict, List

from services.data_fetcher import normalize_ticker
from services.market_table import get_market_table

PRESET_SCREENS = {
    "quality_compounders": {
        "name": "Quality Compounders",
        "description": "High ROE & ROCE companies with low debt and steady growth",
        "filters": {"min_roe": 15.0, "min_roce": 15.0, "max_debt_equity": 0.5, "min_revenue_growth": 10.0}
    },
    "deep_value": {
        "name": "Deep Value",
        "description": "Stocks trading at attractive P/E and P/B valuation multiples",
        "filters": {"max_pe": 20.0, "max_pb": 3.0, "min_div_yield": 1.0}
    },
    "high_dividend": {
        "name": "High Dividend Yield",
        "description": "Companies providing generous dividend payouts with strong profitability",
        "filters": {"min_div_yield": 1.5, "min_roe": 10.0}
    },
    "low_debt_growth": {
        "name": "Low Debt + High Growth",
        "description": "Virtually debt-free companies expanding profits rapidly",
        "filters": {"max_debt_equity": 0.15, "min_eps_growth": 12.0}
    },
    "sector_leaders": {
        "name": "Sector Leaders",
        "description": "Large-cap industry market leaders with robust ROCE",
        "filters": {"min_market_cap": 500000000000, "min_roce": 14.0}
    },
    "garp": {
        "name": "GARP (Growth at Reasonable Price)",
        "description": "Reasonable valuation combined with solid profit growth",
        "filters": {"max_pe": 30.0, "min_eps_growth": 12.0, "min_roe": 14.0}
    },
    "cash_flow_kings": {
        "name": "Cash Flow Kings",
        "description": "Highly capital efficient businesses generating surplus returns",
        "filters": {"min_roce": 18.0, "max_debt_equity": 0.4}
    }
}

# filter name: (figure, is it a minimum)
LIMITS = {
    "min_pe": ("pe", True), "max_pe": ("pe", False), "min_pb": ("pb", True), "max_pb": ("pb", False),
    "min_roe": ("roe", True), "min_roce": ("roce", True), "max_debt_equity": ("debt_equity", False),
    "min_div_yield": ("div_yield", True), "min_revenue_growth": ("revenue_growth", True), "min_eps_growth": ("eps_growth", True),
    "min_market_cap": ("market_cap", True), "max_market_cap": ("market_cap", False),
}
SORTABLE = {"market_cap", "pe", "pb", "roe", "roce", "debt_equity", "div_yield", "revenue_growth", "eps_growth"}
PEERS = 9


def filter_stocks(filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Companies that meet every limit. One with a missing figure cannot meet a limit on it."""
    limits = [(*LIMITS[name], float(value)) for name, value in filters.items() if name in LIMITS and value is not None]
    sector = (filters.get("sector") or "").lower()
    found = [
        row for row in get_market_table()
        if (not sector or row["sector"].lower() == sector)
        and all(row[field] is not None and (row[field] >= limit if at_least else row[field] <= limit) for field, at_least, limit in limits)
    ]
    key = filters.get("sort_by")
    key = key if key in SORTABLE else "market_cap"
    descending = filters.get("order", "desc") == "desc"
    return sorted(found, key=lambda r: (r[key] is None, -(r[key] or 0) if descending else r[key] or 0))


def get_peers(ticker: str) -> List[Dict[str, Any]]:
    """The company and those closest to it in size within its industry, or its sector if the industry is too small."""
    rows, ticker = get_market_table(), normalize_ticker(ticker)
    own = next((r for r in rows if r["ticker"] == ticker), None)
    if not own:
        return []
    others = [r for r in rows if r["industry"] == own["industry"] and r is not own]
    if len(others) < 3:
        others = [r for r in rows if r["sector"] == own["sector"] and r is not own]
    others.sort(key=lambda r: abs(math.log(r["market_cap"] / own["market_cap"])))
    return sorted([own, *others[:PEERS]], key=lambda r: -r["market_cap"])


def get_sector_heatmap() -> List[Dict[str, Any]]:
    sectors: Dict[str, List[Dict[str, Any]]] = {}
    for row in get_market_table():
        sectors.setdefault(row["sector"], []).append(row)
    result = []
    for sector, rows in sectors.items():
        rows.sort(key=lambda r: -r["market_cap"])
        total = sum(r["market_cap"] for r in rows)
        result.append({
            "sector": sector, "total_market_cap": total, "stock_count": len(rows),
            "avg_change_pct": round(sum((r["day_change_pct"] or 0) * r["market_cap"] for r in rows) / total, 2),
            "top_stocks": [{"ticker": r["ticker"], "name": r["name"], "change_pct": r["day_change_pct"] or 0} for r in rows[:4]],
        })
    return sorted(result, key=lambda r: -r["total_market_cap"])
