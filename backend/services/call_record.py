"""The app's own calls, saved on the day they are made and checked later against the Nifty 50.

A past test can be flattered by hindsight. These calls cannot, because they are written down first and never changed.
"""
import logging
import re
import threading
import time
from datetime import date, datetime, timezone
from statistics import median
from typing import Any, Dict, List, Optional

import pandas as pd

from services import fair_ideas, insider_trades, ipo_research, ipo_service, local_store, market_table, nse_client
from services.price_store import get_prices
from services.signal_engine import COST_PER_SIDE, TOP_N, get_snapshot, pick
from services.snowflake import get_snowflake
from services.verdict import get_verdict

logger = logging.getLogger(__name__)

PAPER, SAMPLE, IPO, INSIDER, FAIR, VISIT = "paper_month_v1", "sample_call_v1", "ipo_call_v1", "insider_call_v1", "fair_call_v1", "page_visit"
SAMPLE_FROM, SAMPLE_STEP = 500, 10  # every 10th of the 500 largest companies, so nobody's taste decides which are judged
PAUSE = 4  # seconds between companies, to stay polite to the data sources
EVERY = 6 * 3600
HORIZONS = {"3 months": 63, "12 months": 247}  # trading days
ENOUGH = 30  # fewer results than this say nothing yet
PAGE = re.compile(r"[a-z-]{1,20}")
_running = threading.Lock()


def _month(day: Optional[str] = None) -> str:
    return (day or str(date.today()))[:7]


def record_paper() -> None:
    """Once a month, the shares the rule would hold. Late starts are saved with their real date, never backdated."""
    snap = get_snapshot()
    month = _month(snap["as_of"])
    if local_store.get(PAPER, month):
        return
    earlier = sorted(local_store.every(PAPER), key=lambda r: r["date"])
    held = earlier[-1]["holdings"] if earlier else []
    local_store.put(PAPER, {"date": snap["as_of"], "holdings": pick(list(snap["ranks"]), held)}, month)


def _pledged(ticker: str) -> Optional[float]:
    try:
        pledge = nse_client.get_pledge(ticker)
        return pledge["pledged_pct"] if pledge else None
    except ValueError:
        return None


def record_sample() -> None:
    """Once a month, the verdicts and Snowflake of a fixed spread of companies. An interrupted run carries on later."""
    snap = get_snapshot()
    month = _month(snap["as_of"])
    done = {r["id"] for r in local_store.every(SAMPLE)}
    for row in market_table.get_market_table()[:SAMPLE_FROM:SAMPLE_STEP]:
        ticker = row["ticker"]
        price = snap["close"].get(ticker)
        if f"{month}:{ticker}" in done or price is None or pd.isna(price):
            continue
        try:
            pledged = _pledged(ticker)
            verdict, flake = get_verdict(ticker, pledged), get_snowflake(ticker, pledged)
        except Exception as error:  # one company without data must not stop the rest
            logger.info("%s was not recorded: %s", ticker, type(error).__name__)
            continue
        local_store.put(SAMPLE, {
            "date": snap["as_of"], "ticker": ticker, "name": row["name"], "price": round(float(price), 2), "snowflake": flake["overall"],
            "price_verdict": verdict["valuation"]["status"], "business_verdict": verdict["fundamentals"]["status"],
        }, f"{month}:{ticker}")
        time.sleep(PAUSE)


def record_ipos() -> None:
    """The first score each IPO gets, saved before it lists."""
    known = {r["id"] for r in local_store.every(IPO)}
    for issue in ipo_research.ranked():
        if issue["score"] is not None and issue["symbol"] not in known:
            local_store.put(IPO, {"date": str(date.today()), "name": issue["name"], "sme": issue["sme"], "score": issue["score"], "good": issue["good"], "bad": issue["bad"]}, issue["symbol"])


def record_insiders() -> None:
    """Companies where insiders bought together, once every 90 days each, as in the past test."""
    insider_trades.scan_market()
    snap = get_snapshot()
    last = {r["ticker"]: r["date"] for r in local_store.every(INSIDER)}
    for item in insider_trades.get_buying()["items"]:
        ticker = item["ticker"]
        price = snap["close"].get(ticker)
        if item["new"] or item["buyers"] < insider_trades.CLUSTER or price is None or pd.isna(price):
            continue
        if ticker not in last or (pd.Timestamp(snap["as_of"]) - pd.Timestamp(last[ticker])).days >= 90:
            local_store.put(INSIDER, {"date": snap["as_of"], "ticker": ticker, "name": item["name"], "price": round(float(price), 2),
                                      "buyers": item["buyers"], "net": item["net"]}, f"{snap['as_of']}:{ticker}")


def record_fair() -> None:
    """Once a month, the business-and-price list. It has no past test, so this is the only way to learn if it works."""
    found = fair_ideas.get_fair_ideas()["list"]
    if not found or (date.today() - date.fromisoformat(found["as_of"])).days > 7:
        return  # still being checked, or old; the next round in a few hours picks it up
    month = _month(found["as_of"])
    if not any(r["id"].startswith(month) for r in local_store.every(FAIR)):
        for item in found["items"]:
            local_store.put(FAIR, {"date": found["as_of"], "ticker": item["ticker"], "name": item["name"], "price": round(item["price"], 2)}, f"{month}:{item['ticker']}")


def record_all() -> None:
    if not _running.acquire(blocking=False):
        return
    try:
        for step in (record_paper, record_ipos, record_insiders, record_fair, record_sample):
            try:
                step()
            except Exception as error:
                logger.warning("%s stopped: %s", step.__name__, type(error).__name__)
    finally:
        _running.release()


def keep_recording() -> None:
    while True:
        record_all()
        time.sleep(EVERY)


def paper_result(months: List[Dict[str, Any]], close: pd.DataFrame, index: pd.Series) -> Optional[Dict[str, Any]]:
    """Equal money in each holding, changed once a month, with trading costs, beside the Nifty 50."""
    months = sorted(months, key=lambda m: m["date"])
    index = index.astype("float64")
    if not months:
        return None
    close, value, before, steps = close.astype("float64").ffill(), 1.0, set(), []  # prices are stored in a shorter format that cannot be sent
    ends = [m["date"] for m in months[1:]] + [index.index[-1].strftime("%Y-%m-%d")]
    for month, end in zip(months, ends):
        now = set(month["holdings"])
        cost = len(now ^ before) / TOP_N * COST_PER_SIDE
        held = [t for t in month["holdings"] if t in close.columns]
        moves = (close[held].loc[:end].iloc[-1] / close[held].loc[: month["date"]].iloc[-1] - 1).fillna(0)
        value *= 1 + moves.sum() / TOP_N - cost  # empty places stay in cash
        steps.append({"date": month["date"], "bought": len(now - before), "sold": len(before - now)})
        before = now
    start = months[0]["date"]
    return {
        "start": start, "days": (index.index[-1] - pd.Timestamp(start)).days, "rule_pct": round((value - 1) * 100, 1),
        "nifty_pct": round((index.iloc[-1] / index.loc[:start].iloc[-1] - 1) * 100, 1), "months": steps,
        "holdings": months[-1]["holdings"],
    }


LABELS = (
    ("Looks undervalued", lambda r: r["price_verdict"] == "cheap"), ("Looks overpriced", lambda r: r["price_verdict"] == "expensive"),
    ("Strong fundamentals", lambda r: r["business_verdict"] == "strong"), ("Weak fundamentals", lambda r: r["business_verdict"] == "weak"),
    ("Snowflake 4 or more", lambda r: r["snowflake"] is not None and r["snowflake"] >= 4), ("Snowflake below 2.5", lambda r: r["snowflake"] is not None and r["snowflake"] < 2.5),
    ("Every company in the sample", lambda r: True),
)


INSIDER_LABELS = (("3 or more insiders buying", lambda r: True),)
FAIR_LABELS = (("Good business, fair price list", lambda r: True),)


def sample_result(rows: List[Dict[str, Any]], close: pd.DataFrame, index: pd.Series, labels=LABELS) -> List[Dict[str, Any]]:
    """For each label, how those companies did against the Nifty 50 after a fixed time."""
    close, index, leads = close.astype("float64").ffill(), index.astype("float64"), {}
    for row in rows:
        start = int(index.index.searchsorted(pd.Timestamp(row["date"]), side="right")) - 1
        for name, days in HORIZONS.items():
            if start < 0 or start + days >= len(index) or row["ticker"] not in close.columns:
                continue
            path = close[row["ticker"]]
            leads[row["id"], name] = ((path.iloc[start + days] / path.iloc[start]) - index.iloc[start + days] / index.iloc[start]) * 100
    result = []
    for label, fits in labels:
        chosen = [r for r in rows if fits(r)]
        item: Dict[str, Any] = {"label": label, "saved": len(chosen), "results": {}}
        for name in HORIZONS:
            found = [v for r in chosen if (v := leads.get((r["id"], name))) is not None and v == v]
            item["results"][name] = {"count": len(found), "enough": len(found) >= ENOUGH, "lead_pct": round(median(found), 1) if found else None,
                                     "beat_pct": round(100 * sum(v > 0 for v in found) / len(found)) if found else None}
        result.append(item)
    return result


def ipo_result(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    listed = {i["symbol"]: i for i in ipo_service.get_recent_performance()["items"]} if rows else {}
    return sorted(({**r, "symbol": r["id"], **{k: listed.get(r["id"], {}).get(k) for k in ("listed", "first_day_pct", "gain_pct")}} for r in rows), key=lambda r: r["date"], reverse=True)


def visit(page: str) -> None:
    """Counts which pages are opened, on this computer only, to show which ones are worth keeping."""
    if not PAGE.fullmatch(page):
        raise ValueError("Unknown page.")
    saved = local_store.get(VISIT, page) or {"count": 0, "first": str(date.today())}
    local_store.put(VISIT, {"count": saved["count"] + 1, "first": saved["first"], "last": datetime.now(timezone.utc).isoformat(timespec="seconds")}, page)


def get_record() -> Dict[str, Any]:
    data = get_prices()
    close, index = data["close"], data["index"]
    months, sample, ipos = local_store.every(PAPER), local_store.every(SAMPLE), local_store.every(IPO)
    return {
        "as_of": index.index[-1].strftime("%Y-%m-%d"), "paper": paper_result(months, close, index), "sample": sample_result(sample, close, index) + sample_result(local_store.every(INSIDER), close, index, INSIDER_LABELS) + sample_result(local_store.every(FAIR), close, index, FAIR_LABELS),
        "sample_start": min((r["date"] for r in sample), default=None), "ipos": ipo_result(ipos), "enough": ENOUGH,
        "pages": sorted(({"page": v["id"], "count": v["count"], "last": v["last"]} for v in local_store.every(VISIT)), key=lambda v: -v["count"]),
    }


def export() -> Dict[str, Any]:
    """Everything saved, to keep a copy somewhere safe."""
    return {"saved_on": str(date.today()), **{kind: local_store.every(kind) for kind in (PAPER, SAMPLE, IPO, INSIDER, FAIR)}}
