"""IPOs from the NSE: open, upcoming, and how recent listings have done since."""
import html
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from services import nse_client
from services.cache_manager import cache_manager
from services.price_store import bulk_download

RECENT_DAYS = 365
DOCUMENTS = {"Red Herring Prospectus": "Prospectus (RHP)", "Ratios / Basis of Issue Price": "Price basis and ratios",
             "Anchor Allocation Report": "Anchor investors"}
GROUPS = {"1": "Big institutions (QIB)", "2": "Wealthy investors (NII)", "3": "Small investors (retail)"}


def price_range(text: Any) -> Optional[List[float]]:
    values = [float(v.replace(",", "")) for v in re.findall(r"\d[\d,]*(?:\.\d+)?", str(text or ""))]
    return [values[0], values[-1]] if values else None


def _issue(row: Dict[str, Any]) -> Dict[str, Any]:
    band = price_range(row.get("issuePrice"))
    kind = row.get("issueType") or ""
    return {
        "symbol": row.get("symbol"), "name": (row.get("companyName") or "").strip(), "series": row.get("series") or "EQ",
        "sme": (row.get("series") or "").upper() in ("SME", "SM"), "price_band": band,
        "opens": (nse_client.parse_date(row.get("issueStartDate")) or "")[:10] or None,
        "closes": (nse_client.parse_date(row.get("issueEndDate")) or "")[:10] or None,
        "issue_type": kind,
        "only_existing_owners_selling": "offer for sale" in kind.lower() and "fresh" not in kind.lower(),
        "times_subscribed": round(nse_client.number(row.get("noOfTotalMeantcons")) or nse_client.number(row.get("noOfTime")) or 0, 2)
        if row.get("status") == "Active" else None,
    }


def get_ipos() -> Dict[str, Any]:
    current = {r["symbol"]: _issue(r) for r in nse_client.get_current_ipos() if r.get("symbol")}
    upcoming = [_issue(r) for r in nse_client.get_upcoming_ipos() if r.get("symbol") not in current]
    return {"open": list(current.values()), "upcoming": upcoming}


def get_detail(symbol: str, series: str) -> Dict[str, Any]:
    data = nse_client.get_ipo_detail(symbol, series)
    rows = (data.get("issueInfo") or {}).get("dataList") or []
    info = {(r.get("title") or "").strip(): html.unescape(str(r.get("value") or "")).strip(' "') for r in rows if r.get("title")}
    lot = re.search(r"\d[\d,]*", info.get("Bid Lot", ""))
    lot_size = int(lot.group().replace(",", "")) if lot else None
    band = price_range(re.sub(r"Rs\.?|Re\.?", "", info.get("Price Range", "")).split("per")[0])
    category = data.get("activeCat") or {}
    demand = [
        {"group": GROUPS[r["srNo"]], "times": round(nse_client.number(r.get("noOfTotalMeant")) or 0, 2)}
        for r in (category.get("dataList") or []) if r.get("srNo") in GROUPS and nse_client.number(r.get("noOfTotalMeant")) is not None
    ]
    return {
        "symbol": symbol, "issue_size": info.get("Issue Size") or None, "lot_size": lot_size, "price_band": band,
        "minimum_investment": round(lot_size * band[1]) if lot_size and band else None,
        "lead_managers": info.get("Book Running Lead Managers") or None, "demand": demand, "updated": category.get("updateTime"),
        "documents": [
            {"label": label, "url": info[title]} for title, label in DOCUMENTS.items()
            if info.get(title, "").startswith(("https://nsearchives.nseindia.in/", "https://nsearchives.nseindia.com/"))
        ],
    }


def get_recent_performance() -> Dict[str, Any]:
    cached = cache_manager.get("ipo_performance_v1")
    if cached:
        return cached
    cutoff = (datetime.now() - timedelta(days=RECENT_DAYS)).isoformat()
    listed = []
    for row in nse_client.get_past_ipos():
        when, price = nse_client.parse_date(row.get("listingDate")), price_range(row.get("issuePrice"))
        if row.get("securityType") == "Equity" and when and when >= cutoff and price and row.get("symbol"):
            listed.append({"symbol": row["symbol"], "name": (row.get("company") or "").strip(), "listed": when[:10], "issue_price": price[-1]})
    results = []
    if listed:
        tickers = [f"{i['symbol']}.NS" for i in listed]
        # Unadjusted for dividends, but Yahoo still adjusts for splits, so later splits are undone below.
        data = bulk_download(tickers, period="1y", auto_adjust=False, actions=True, group_by="ticker")
        for item, ticker in zip(listed, tickers):
            if ticker not in data.columns.get_level_values(0):
                continue
            frame = data[ticker].dropna(subset=["Close"])
            if frame.empty:
                continue
            splits = frame["Stock Splits"] if "Stock Splits" in frame else None
            factor = float(splits[splits > 0].prod()) if splits is not None and (splits > 0).any() else 1.0
            first, last = float(frame["Close"].iloc[0]) * factor, float(frame["Close"].iloc[-1]) * factor
            results.append({**item, "price": round(last / factor, 2),
                            "first_day_pct": round((first / item["issue_price"] - 1) * 100, 1),
                            "gain_pct": round((last / item["issue_price"] - 1) * 100, 1)})
    results.sort(key=lambda r: r["listed"], reverse=True)
    gains = sorted(r["gain_pct"] for r in results)
    value = {
        "count": len(results), "listed_total": len(listed), "below_issue": sum(g < 0 for g in gains),
        "first_day_up": sum(r["first_day_pct"] > 0 for r in results),
        "median_gain_pct": gains[len(gains) // 2] if gains else None, "items": results,
    }
    if results:
        cache_manager.set("ipo_performance_v1", value, ttl=3 * 3600)
    return value
