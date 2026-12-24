import logging
from datetime import date
from typing import List, Optional

import httpx
from fastapi import APIRouter, HTTPException, Query

from services import balance_sheet, expert_views, fair_ideas, filings, ipo_research, ipo_service, nse_client
from services.ac_client import compare, cross_check
from services.data_fetcher import get_annual_statements, get_company_profile, get_inr_rates, normalize_ticker
from services.profit_analysis import get_profit_analysis
from services.official_results import get_official_years
from services.owner_options import get_options
from services.signal_engine import get_ideas, get_status
from services.news_timeline import get_social, get_timeline, summarize_news
from services.verdict import get_verdict

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["signals"])

MAX_TICKERS = 50


def _run(action, *args):
    try:
        return action(*args)
    except ValueError as error:
        raise HTTPException(status_code=503, detail=str(error))
    except httpx.HTTPError as error:
        logger.warning("Source request failed: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="The data source is unavailable right now.")


def _symbols(tickers: str) -> List[str]:
    symbols = list(dict.fromkeys(t.strip().upper() for t in tickers.split(",") if t.strip()))
    if not symbols or len(symbols) > MAX_TICKERS:
        raise HTTPException(status_code=400, detail=f"Give between 1 and {MAX_TICKERS} symbols.")
    return symbols


@router.get("/signals/ideas")
def ideas():
    return _run(get_ideas)


@router.get("/signals/fair-ideas")
def fair():
    return _run(fair_ideas.get_fair_ideas)


@router.get("/signals/status")
def status(tickers: str = Query(..., min_length=1, max_length=1500)):
    return {"items": _run(get_status, _symbols(tickers))}


@router.get("/signals/options/{ticker}")
def options(ticker: str, target: Optional[float] = Query(None, gt=0, le=10_000_000)):
    return _run(get_options, ticker, target)


@router.get("/signals/filings")
def notable_filings(tickers: Optional[str] = Query(None, max_length=1500)):
    symbols = {_run(nse_client.bare_symbol, normalize_ticker(t)) for t in _symbols(tickers)} if tickers else None
    return {"items": _run(filings.market_filings, symbols)[:60]}


@router.get("/stocks/{ticker}/filings")
def stock_filings(ticker: str):
    return _run(filings.company_filings, normalize_ticker(ticker))


@router.post("/stocks/{ticker}/filings/{filing_id}/explain")
def explain(ticker: str, filing_id: str):
    return _run(filings.explain_filing, normalize_ticker(ticker), filing_id)


@router.get("/stocks/{ticker}/timeline")
def timeline(ticker: str, before: Optional[date] = None):
    return _run(get_timeline, ticker, before)


@router.get("/stocks/{ticker}/social")
def social(ticker: str):
    return _run(get_social, ticker)


@router.post("/stocks/{ticker}/news/summary")
def news_summary(ticker: str):
    return _run(summarize_news, ticker)


@router.get("/stocks/{ticker}/verdict")
def verdict(ticker: str):
    resolved = normalize_ticker(ticker)
    try:
        pledge = nse_client.get_pledge(resolved)
    except ValueError:
        pledge = None
    return _run(get_verdict, resolved, pledge["pledged_pct"] if pledge else None)


@router.get("/stocks/{ticker}/profit-analysis")
def profit_analysis(ticker: str):
    return _run(get_profit_analysis, normalize_ticker(ticker))


@router.get("/stocks/{ticker}/balance-sheet")
def balance(ticker: str):
    resolved = normalize_ticker(ticker)
    statements = _run(get_annual_statements, resolved)
    years, currency = statements["years"], statements["currency"]
    if not years:
        return {"ticker": resolved, "available": False, "reason": "No annual statements are available for this company."}
    try:
        sector = get_company_profile(resolved).get("sector") or ""
    except ValueError:
        sector = ""
    try:
        official = compare(years, get_official_years(resolved)) if currency == "INR" else {
            "available": False, "reason": f"Yahoo reports this company in {currency}, so it cannot be compared directly with the rupee filing."}
    except ValueError as error:
        official = {"available": False, "reason": str(error)}
    return {
        "ticker": resolved, "available": True, "currency": currency,
        "findings": balance_sheet.analyse(years, sector),
        "table": balance_sheet.table(years, get_inr_rates(currency, [y["date"] for y in years])),
        "sources": {"official": official, "second": cross_check(resolved, years)},
    }


@router.get("/experts")
def experts():
    return {**_run(expert_views.get_experts), "views": expert_views.saved_views("market", "india")}


@router.post("/experts/read")
def read_market_views():
    return _run(expert_views.read_views, "market", "india")


@router.get("/stocks/{ticker}/experts")
def stock_experts(ticker: str):
    return _run(expert_views.get_stock_views, normalize_ticker(ticker))


@router.post("/stocks/{ticker}/experts/read")
def read_stock_views(ticker: str):
    return _run(expert_views.read_views, "stock", nse_client.bare_symbol(normalize_ticker(ticker)))


@router.get("/ipos/{symbol}/experts")
def ipo_experts(symbol: str):
    return _run(expert_views.get_ipo_views, symbol.upper())


@router.post("/ipos/{symbol}/experts/read")
def read_ipo_views(symbol: str):
    return _run(expert_views.read_views, "ipo", symbol.upper())


@router.get("/ipos")
def ipos():
    return _run(ipo_service.get_ipos)


@router.get("/ipos/ranked")
def ranked_ipos():
    return {"items": _run(ipo_research.ranked)}


@router.get("/ipos/recent")
def recent_ipos():
    return _run(ipo_service.get_recent_performance)


@router.get("/ipos/{symbol}")
def ipo_detail(symbol: str, series: str = Query("EQ", pattern="^[A-Za-z]{1,10}$")):
    return _run(ipo_service.get_detail, symbol, series)


@router.get("/ipos/{symbol}/research")
def ipo_research_page(symbol: str, series: str = Query("EQ", pattern="^[A-Za-z]{1,10}$")):
    return _run(ipo_research.research, symbol, series)
