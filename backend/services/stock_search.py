"""Stock search answered from memory: symbols, company names, old names, nicknames and small typing mistakes."""
import logging
import re
import time
from difflib import SequenceMatcher
from typing import Any, Dict, List

import yfinance as yf

from services import market_table, nse_client
from services.nse_stock_master import TICKER_ALIASES

logger = logging.getLogger(__name__)

NICKNAMES = {"LIC": "LICI", "HUL": "HINDUNILVR", "SBI": "SBIN", "RIL": "RELIANCE", "BOB": "BANKBARODA", "PNB": "PNB",
             "AIRTEL": "BHARTIARTL", "JIO": "JPL", "INDIGO": "INDIGO", "DMART": "DMART", "PAYTM": "PAYTM", "NYKAA": "NYKAA",
             "VI": "IDEA", "HAL": "HAL", "BHEL": "BHEL", "KOTAK": "KOTAKBANK", "MAHINDRA": "M&M", "POLICYBAZAAR": "POLICYBZR"}
EXACT, STARTS, INSIDE = 3, 2, 1
CLOSE_ENOUGH = 0.8
REBUILD_AFTER = 1800

_index: Dict[str, Any] = {"at": 0.0, "rows": []}


def squash(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def words(text: str) -> List[str]:
    return [w for w in re.findall(r"[A-Z0-9]+", text.upper().replace("&", "")) if w not in ("LTD", "LIMITED")]


def build_index() -> None:
    stocks, old_names = nse_client.get_all_stocks(), {}
    aliases = {**nse_client.get_symbol_changes(), **{a.removesuffix(".NS"): t.removesuffix(".NS") for a, t in TICKER_ALIASES.items()}, **NICKNAMES}
    for old, symbol in aliases.items():
        old_names.setdefault(symbol, set()).add(squash(old))
    facts = {r["ticker"]: r for r in market_table.saved()}
    rows = []
    for ticker, meta in stocks.items():
        symbol, fact = ticker.removesuffix(".NS"), facts.get(ticker, {})
        rows.append({
            "size": fact.get("market_cap") or 0, "symbol": squash(symbol), "name": squash(meta["name"]), "words": words(meta["name"]),
            "aliases": old_names.get(symbol, set()),
            "result": {"ticker": ticker, "symbol": symbol, "name": meta["name"],
                       "sector": meta.get("sector") or fact.get("sector") or "", "industry": meta.get("industry") or fact.get("industry") or ""},
        })
    # Without sizes the order is poor, so look for them again soon.
    _index.update(rows=rows, at=time.time() if facts else time.time() - REBUILD_AFTER + 15)


def _level(row: Dict[str, Any], whole: str, parts: List[str]) -> int:
    if whole == row["symbol"] or whole in row["aliases"]:
        return EXACT
    if row["symbol"].startswith(whole) or row["name"].startswith(whole) or any(a.startswith(whole) for a in row["aliases"]):
        return STARTS
    if parts and all(any(w.startswith(p) for w in row["words"]) for p in parts):
        return STARTS
    return INSIDE if len(whole) >= 3 and (whole in row["symbol"] or whole in row["name"]) else 0


def _closeness(row: Dict[str, Any], whole: str) -> float:
    """How alike the query is to the symbol, a word of the name, or the start of the name."""
    best = 0.0
    for text in {row["symbol"], row["name"][: len(whole)], *row["words"], *row["aliases"]}:
        if abs(len(text) - len(whole)) <= 2 and text[:1] == whole[:1]:
            best = max(best, SequenceMatcher(None, whole, text, autojunk=False).ratio())
    return best


def _elsewhere(query: str) -> List[Dict[str, str]]:
    """Companies that are not on the NSE main board, such as those listed only on the BSE."""
    try:
        quotes = yf.Search(query, max_results=10, news_count=0).quotes
    except Exception as error:
        logger.warning("Yahoo search failed: %s", type(error).__name__)
        return []
    return [
        {"ticker": q["symbol"], "symbol": q["symbol"].rsplit(".", 1)[0], "name": q.get("longname") or q.get("shortname") or q["symbol"],
         "sector": q.get("sector") or "", "industry": q.get("industry") or ""}
        for q in quotes if q.get("quoteType") == "EQUITY" and str(q.get("symbol", "")).endswith((".NS", ".BO"))
    ]


def search(query: str, limit: int = 10) -> List[Dict[str, str]]:
    text = re.sub(r"\.(NS|BO)$", "", query.strip().upper())
    whole, parts = squash(text), words(text)
    if not whole:
        return []
    if time.time() - _index["at"] > REBUILD_AFTER:
        build_index()
    scored = [(level, row["size"], row["result"]) for row in _index["rows"] if (level := _level(row, whole, parts))]
    if not scored and len(whole) >= 4:
        scored = [(alike, row["size"], row["result"]) for row in _index["rows"] if (alike := _closeness(row, whole)) >= CLOSE_ENOUGH]
    if not scored and len(whole) >= 3:
        return _elsewhere(query)[:limit]
    # Just after a start the sizes are not known yet; a name that begins with the query then goes first.
    order = lambda s: (-s[0], -s[1], not squash(s[2]["name"]).startswith(whole), s[2]["ticker"])  # noqa: E731
    return [result for *_, result in sorted(scored, key=order)[:limit]]
