"""
What the market is doing: indices, money flows, sectors and industries, and what may lie behind
one stock's move. Reasons are only facts that can be shown (filings, news, results, its sector's own
move), never guesses, and when nothing turns up the answer says so.
"""
import logging
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any, Callable, Dict, List, Optional



from services import filings, nse_client, supply_chain
from services.cache_manager import cache_manager
from services.data_fetcher import normalize_ticker
from services.market_table import get_market_table
from services.news_timeline import get_timeline
from services.price_store import get_prices

logger = logging.getLogger(__name__)

MAIN = ("NIFTY 50", "NIFTY NEXT 50", "NIFTY MIDCAP 100", "NIFTY SMALLCAP 100", "NIFTY BANK", "INDIA VIX")
PERIODS = {"month": 21, "half_year": 126, "year": 252}
LARGE, MID = 100, 250  # how the market regulator divides companies: the 100 largest, the next 150, and the rest
SIZES = ("Large companies", "Mid-size companies", "Small companies")
MIN_MOVER_CAP = 1000e7
SMALL_MOVE, BIG_MOVE = 1.0, 3.0
MIN_GROUP = 3
CHART_MONTHS = 36
FRESH_DAYS = 4


def _try(what: str, action: Callable[[], Any], empty: Any) -> Any:
    try:
        return action()
    except (ValueError, KeyError, TypeError) as error:
        logger.warning("%s unavailable: %s", what, type(error).__name__)
        return empty


def _middle(values: List[Optional[float]], digits: int = 1) -> Optional[float]:
    known = [v for v in values if v is not None]
    return round(median(known), digits) if len(known) >= MIN_GROUP else None


def price_trends() -> Dict[str, Dict[str, float]]:
    """Change in price over a month, half a year and a year, for every stock."""
    data = get_prices()
    key = f"price_trends_v1:{data['at']}"
    cached = cache_manager.get(key)
    if cached:
        return cached
    close = data["close"].astype("float64").ffill(limit=5)
    trends: Dict[str, Dict[str, float]] = {}
    for name, days in PERIODS.items():
        change = (close.iloc[-1] / close.iloc[-1 - days] - 1) * 100
        for ticker, value in change.dropna().items():
            trends.setdefault(ticker, {})[name] = round(float(value), 1)
    cache_manager.set(key, trends, ttl=6 * 3600)
    return trends


def companies() -> List[Dict[str, Any]]:
    trends = _try("Price trends", price_trends, {})
    rows = []
    for rank, row in enumerate(get_market_table()):  # largest first
        size = SIZES[0] if rank < LARGE else SIZES[1] if rank < MID else SIZES[2]
        rows.append({**row, "size": size, **{p: trends.get(row["ticker"], {}).get(p) for p in PERIODS}})
    return rows


def describe(name: str, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The middle company of a group, so that one giant or one odd figure cannot decide the picture."""
    size = sum(r["market_cap"] for r in rows)
    moved = [r for r in rows if r["day_change_pct"] is not None]
    weight = sum(r["market_cap"] for r in moved)
    return {
        "name": name, "count": len(rows), "market_cap": size,
        "day": round(sum(r["day_change_pct"] * r["market_cap"] for r in moved) / weight, 2) if weight else None,
        "rising": sum(r["day_change_pct"] > 0 for r in moved), "falling": sum(r["day_change_pct"] < 0 for r in moved),
        **{p: _middle([r[p] for r in rows]) for p in PERIODS},
        "sales_growth": _middle([r["revenue_growth"] for r in rows]), "profit_growth": _middle([r["eps_growth"] for r in rows]),
        "pe": _middle([r["pe"] for r in rows]), "pb": _middle([r["pb"] for r in rows]), "roe": _middle([r["roe"] for r in rows]),
        "roce": _middle([r["roce"] for r in rows]), "debt_equity": _middle([r["debt_equity"] for r in rows], 2),
        "top": [{"ticker": r["ticker"], "name": r["name"]} for r in rows[:3]],
    }


def get_groups(kind: str) -> List[Dict[str, Any]]:
    """Every sector, industry or company size, side by side. kind is one of those three words."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for row in companies():
        if row[kind]:
            groups.setdefault(row[kind], []).append(row)
    return sorted((describe(n, r) for n, r in groups.items() if len(r) >= MIN_GROUP), key=lambda g: -g["market_cap"])


def group_chart(tickers: List[str]) -> List[Dict[str, Any]]:
    """₹100 put equally into the group each month, next to the Nifty 50. Today's companies only."""
    data = get_prices()
    close = data["close"]
    close = close[[t for t in tickers if t in close.columns]].astype("float64").ffill(limit=5)
    ends = data["index"].groupby(data["index"].index.to_period("M")).tail(1).index[-CHART_MONTHS - 1:]
    if close.shape[1] < MIN_GROUP or len(ends) < 2:
        return []
    moves = close.loc[ends].pct_change(fill_method=None).iloc[1:].clip(-0.6, 1.0).mean(axis=1).fillna(0)
    group, nifty = (1 + moves).cumprod() * 100, data["index"].loc[ends] / data["index"].loc[ends[0]] * 100
    points = [{"date": ends[0].strftime("%Y-%m-%d"), "group": 100.0, "nifty": 100.0}]
    return points + [{"date": d.strftime("%Y-%m-%d"), "group": round(float(group[d]), 1), "nifty": round(float(nifty[d]), 1)} for d in ends[1:]]


def get_group(kind: str, name: str) -> Dict[str, Any]:
    everything = companies()
    rows = [r for r in everything if r[kind] == name]
    if not rows:
        raise KeyError(name)
    parts: Dict[str, List[Dict[str, Any]]] = {}
    if kind != "industry":
        for row in rows:
            parts.setdefault(row["industry"] or "Other", []).append(row)
    return {
        "kind": kind, "summary": describe(name, rows), "market": describe("Whole market", everything), "companies": rows,
        "parts": sorted((describe(n, r) for n, r in parts.items() if len(r) >= MIN_GROUP), key=lambda g: -g["market_cap"]),
        "chart": _try("Group chart", lambda: group_chart([r["ticker"] for r in rows]), []),
    }


def _index(row: Dict[str, Any]) -> Dict[str, Any]:
    number = nse_client.number
    return {"name": row["index"], "last": number(row.get("last")), "day": number(row.get("percentChange")), "month": number(row.get("perChange30d")),
            "year": number(row.get("perChange365d")), "pe": number(row.get("pe"))}


def get_overview() -> Dict[str, Any]:
    rows = _try("Indices", lambda: nse_client.get_indices(), [])
    by_name = {r["index"]: _index(r) for r in rows}
    table = [r for r in _try("Market table", companies, []) if r["day_change_pct"] is not None]
    large = sorted((r for r in table if r["market_cap"] >= MIN_MOVER_CAP), key=lambda r: r["day_change_pct"])
    slim = lambda r: {k: r[k] for k in ("ticker", "name", "industry", "current_price", "day_change_pct", "month")}  # noqa: E731
    names = {t[:-3]: (t, m["name"]) for t, m in nse_client.get_all_stocks().items()}
    busy = []
    for row in _try("Volume gainers", nse_client.get_volume_gainers, []):
        times = nse_client.number(row.get("week1volChange"))
        if row.get("symbol") in names and times:
            ticker, name = names[row["symbol"]]
            busy.append({"ticker": ticker, "name": name, "times": round(times, 1), "day_change_pct": nse_client.number(row.get("pChange"))})
    today = date.today()
    results = []
    for row in _try("Results calendar", nse_client.get_events, []):
        when = (nse_client.parse_date(row.get("date")) or "")[:10]
        if row.get("symbol") in names and "result" in str(row.get("purpose")).lower() and str(today) <= when <= str(today + timedelta(days=7)):
            ticker, name = names[row["symbol"]]
            if not any(r["ticker"] == ticker for r in results):
                results.append({"ticker": ticker, "name": name, "date": when})
    return {
        "as_of": datetime.now().isoformat(timespec="minutes"),
        "indices": [by_name[n] for n in MAIN if n in by_name],
        "sectors": sorted((_index(r) for r in rows if r.get("key") == "SECTORAL INDICES"), key=lambda i: -(i["day"] or 0)),
        "themes": sorted((_index(r) for r in rows if r.get("key") == "THEMATIC INDICES"), key=lambda i: -(i["month"] or 0)),
        "flows": [{"who": "Foreign funds" if "FII" in r["category"] else "Indian funds", "date": r["date"], "net": nse_client.number(r["netValue"])}
                  for r in _try("Fund flows", nse_client.get_fund_flows, [])],
        "rising": sum(r["day_change_pct"] > 0 for r in table), "falling": sum(r["day_change_pct"] < 0 for r in table),
        "gainers": [slim(r) for r in large[::-1][:10] if r["day_change_pct"] > 0], "losers": [slim(r) for r in large[:10] if r["day_change_pct"] < 0],
        "busy": busy[:10], "results": sorted(results, key=lambda r: r["date"])[:40],
    }


def judge_move(day: float, market: Optional[float], industry: Optional[float]) -> Dict[str, str]:
    """Is the stock moving by itself, or along with its industry or the whole market?"""
    if abs(day) < SMALL_MOVE:
        return {"kind": "quiet", "text": "It has barely moved today, so there is nothing to explain."}
    same = lambda other: other is not None and other * day > 0 and abs(other) >= abs(day) / 2  # noqa: E731
    if same(market):
        return {"kind": "market", "text": f"Most of this looks like the whole market: the Nifty 50 moved {market:+.1f}%."}
    if same(industry):
        return {"kind": "industry", "text": f"Its whole industry is moving: the middle company moved {industry:+.1f}%."}
    return {"kind": "own", "text": "This is mostly its own move. Its industry and the market did not move this much."}


def why_moving(ticker: str) -> Dict[str, Any]:
    ticker = normalize_ticker(ticker)
    rows = companies()
    row = next((r for r in rows if r["ticker"] == ticker), None)
    if row is None or row["day_change_pct"] is None:
        raise ValueError("There is no price change for this company right now.")
    peers = [r for r in rows if r["industry"] == row["industry"] and r["ticker"] != ticker and r["day_change_pct"] is not None and row["industry"]]
    industry = _middle([r["day_change_pct"] for r in peers])
    nifty = next((_index(r)["day"] for r in _try("Indices", nse_client.get_indices, []) if r["index"] == "NIFTY 50"), None)
    since = str(date.today() - timedelta(days=FRESH_DAYS))
    timeline = _try("News", lambda: get_timeline(ticker), {"items": [], "events": []})
    facts = []
    for item in timeline["items"]:
        if item["routine"] or item["published"][:10] < since:
            continue
        filing = item.get("filing")
        facts.append({"kind": "filing" if filing else "news", "title": item["title"], "date": item["published"], "url": filing["url"] if filing else item.get("url"),
                      "text": (filing["summary"] or filing["text"])[:300] if filing else item.get("source")})
    facts.sort(key=lambda f: f["kind"] != "filing")
    busy = next((r for r in _try("Volume gainers", nse_client.get_volume_gainers, []) if f"{r.get('symbol')}.NS" == ticker), None)
    if busy:
        facts.append({"kind": "volume", "title": f"Trading is about {nse_client.number(busy['week1volChange']) or 0:.0f} times its usual level this week", "date": None, "url": None, "text": None})
    for deal in _try("Large deals", nse_client.get_large_deals, []):
        if f"{deal.get('symbol')}.NS" == ticker:
            side = "bought" if str(deal.get("buySell")).upper() == "BUY" else "sold"
            facts.append({"kind": "deal", "title": f"{str(deal.get('clientName')).title()} {side} {nse_client.number(deal.get('qty')) or 0:,.0f} shares at ₹{deal.get('watp')}",
                          "date": deal.get("date"), "url": None, "text": None})
    linked = {c["ticker"]: c for c in supply_chain.connections(ticker)}
    by_ticker = {r["ticker"]: r for r in rows}
    connected = [{**c, "day_change_pct": by_ticker[t]["day_change_pct"], "month": by_ticker[t]["month"]} for t, c in linked.items() if t in by_ticker]
    together = sorted(peers, key=lambda r: -r["market_cap"])[:8]
    move = judge_move(row["day_change_pct"], nifty, industry)
    return {
        "ticker": ticker, "name": row["name"], "industry": row["industry"], "sector": row["sector"], "day": row["day_change_pct"], "month": row["month"], "year": row["year"],
        "nifty_day": nifty, "industry_day": industry, "industry_month": _middle([r["month"] for r in peers]), "move": move, "facts": facts[:12],
        "clear": bool(facts) or move["kind"] in ("market", "industry", "quiet"),
        "connected": connected, "report_read": bool(supply_chain.saved_report(ticker)),
        "peers": [{k: r[k] for k in ("ticker", "name", "day_change_pct", "month", "revenue_growth")} for r in together],
    }
