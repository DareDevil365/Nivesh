"""
A second list of ideas: good, growing businesses at a price that is not high for their industry.

Unlike the price-trend rule this has no past test, because free sources do not say what each company's
figures were on every past date. Its picks are saved each month by call_record instead.
"""
import logging
import threading
import time
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from services import local_store
from services.forensic_engine import FINANCIAL_SECTORS
from services.market_table import get_market_table
from services.nse_client import get_all_stocks
from services.signal_engine import get_snapshot
from services.verdict import EXPENSIVE_AT, get_verdict

logger = logging.getLogger(__name__)

KIND = "fair_ideas_v1"
MIN_YEARS_LISTED = 3
MIN_ROE, MIN_SALES_GROWTH, MAX_DEBT = 12, 5, 1.0
GROWTH_CAP = 50  # one-off gains create huge growth figures, so more than this earns nothing extra
MIN_PEERS = 8
CHECKED, SHOWN = 60, 20
PAUSE, RETRY_AFTER = 1, 600

_lock = threading.Lock()
_state: Dict[str, Any] = {"working": False, "done": 0, "failed_at": 0.0}


def years_listed(listed: str, today: Optional[date] = None) -> Optional[float]:
    try:
        return ((today or date.today()) - datetime.strptime(listed, "%d-%b-%Y").date()).days / 365.25
    except (TypeError, ValueError):
        return None


def shortlist(rows: List[Dict[str, Any]], snap: Dict[str, Any], stocks: Dict[str, Dict[str, str]], today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Every company that passes the basic checks, best first. Quality, growth and price count equally."""
    table = pd.DataFrame(rows).set_index("ticker", drop=False)
    for field in ("pe", "roe", "roce", "debt_equity", "revenue_growth", "eps_growth"):
        table[field] = pd.to_numeric(table[field], errors="coerce")
    groups = table[table["pe"].notna()].groupby("industry")["pe"]
    usual = table["industry"].map(groups.median()).where(table["industry"].map(groups.count()) >= MIN_PEERS)
    table["compared_with"] = usual.notna().map({True: "industry", False: "sector"})
    table["usual_pe"] = usual.fillna(table["sector"].map(table.groupby("sector")["pe"].median()))
    table["years"] = [years_listed(stocks.get(t, {}).get("listed", ""), today) for t in table.index]
    table["years"] = pd.to_numeric(table["years"], errors="coerce")
    price, average = snap["close"].reindex(table.index), snap["average"].reindex(table.index)
    table["price"], table["average"] = price, average
    financial = table["sector"].str.lower().isin(FINANCIAL_SECTORS)
    table = table[
        snap["eligible"].reindex(table.index).fillna(False).astype(bool) & (price > average) & (table["years"] >= MIN_YEARS_LISTED)
        & (table["roe"] >= MIN_ROE) & (table["revenue_growth"] >= MIN_SALES_GROWTH) & (table["eps_growth"] > 0)
        & (table["pe"] <= table["usual_pe"] * EXPENSIVE_AT) & (financial | (table["debt_equity"] <= MAX_DEBT))
    ].copy()
    if table.empty:
        return []

    def rank(values: pd.Series) -> pd.Series:
        return values.rank(pct=True) * 100

    table["quality"] = pd.concat([rank(table["roe"]), rank(table["roce"])], axis=1).mean(axis=1)  # banks have no ROCE
    table["growth"] = pd.concat([rank(table[f].clip(upper=GROWTH_CAP)) for f in ("revenue_growth", "eps_growth")], axis=1).mean(axis=1)
    table["value"] = 100 - rank(table["pe"] / table["usual_pe"])
    table["score"] = table[["quality", "growth", "value"]].mean(axis=1)
    table = table.sort_values("score", ascending=False)
    fields = ["ticker", "sector", "industry", "price", "average", "pe", "usual_pe", "compared_with", "roe", "revenue_growth", "eps_growth",
              "quality", "growth", "value", "score"]
    return [{k: (round(float(v), 2) if isinstance(v, float) else v) for k, v in row.items()} for row in table[fields].to_dict("records")]


def keep(verdict: Dict[str, Any]) -> bool:
    """The yearly accounts must not contradict the quick figures."""
    return verdict["valuation"]["status"] in ("cheap", "fair", "mixed") and verdict["fundamentals"]["status"] in ("strong", "average")


def build() -> None:
    try:
        snap, stocks = get_snapshot(), get_all_stocks()
        candidates = shortlist(get_market_table(), snap, stocks)
        items, unread = [], 0
        for number, row in enumerate(candidates[:CHECKED], 1):
            try:
                verdict = get_verdict(row["ticker"])
                if keep(verdict):
                    items.append({**row, "name": stocks[row["ticker"]]["name"], "verdict": verdict})
            except Exception as error:  # one company without data must not stop the rest
                logger.info("%s was not checked: %s", row["ticker"], type(error).__name__)
                unread += 1
            _state["done"] = number
            time.sleep(PAUSE)
        checked = min(len(candidates), CHECKED)
        if checked and unread > checked / 2:
            raise ValueError("most company accounts could not be read")
        local_store.put(KIND, {"as_of": snap["as_of"], "passed": len(candidates), "checked": checked - unread, "unread": unread, "kept": len(items),
                               "items": items[:SHOWN]}, "latest")
        _state["failed_at"] = 0.0
    except Exception as error:
        logger.warning("The business-and-price list stopped: %s", error)
        _state["failed_at"] = time.time()
    finally:
        _state["working"] = False


def get_fair_ideas() -> Dict[str, Any]:
    """The last finished list at once. A new trading day starts a new one in the background."""
    saved = local_store.get(KIND, "latest")
    with _lock:
        if not saved or saved["as_of"] != get_snapshot()["as_of"]:
            if not _state["working"] and time.time() - _state["failed_at"] > RETRY_AFTER:
                _state.update(working=True, done=0)
                threading.Thread(target=build, daemon=True).start()
    rules = {"min_years": MIN_YEARS_LISTED, "min_roe": MIN_ROE, "min_sales_growth": MIN_SALES_GROWTH, "max_debt": MAX_DEBT}
    return {"list": saved, "working": _state["working"], "done": _state["done"], "to_check": CHECKED, "failed": bool(_state["failed_at"]), "rules": rules}
