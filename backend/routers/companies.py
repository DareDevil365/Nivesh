import math
from fastapi import APIRouter, HTTPException, Query
import pandas as pd
from services.data_fetcher import (
    get_annual_statements,
    get_company_profile,
    normalize_ticker,
    get_inr_rates,
    get_price_history,
    get_chart_data,
    get_company_financials,
    get_historical_ratios,
)
from services.quarterly import get_quarterly_results
from services.shareholding import get_shareholding
from services.earnings_calls import get_calls, read_call
from services.supply_chain import get_supply_chain
from services.indicators import compute_indicators_df
from services.screener_engine import get_peers
from services.pros_cons import generate_pros_and_cons
from services.snowflake import get_snowflake
from services.stock_search import search

def sanitize_nan_values(obj):
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    elif isinstance(obj, dict):
        return {k: sanitize_nan_values(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_nan_values(v) for v in obj]
    return obj

def _pledged_pct(ticker: str):
    """Pledged share of the promoters' holding, from the NSE. None when it is not available."""
    from services.nse_client import get_pledge
    try:
        pledge = get_pledge(normalize_ticker(ticker))
    except ValueError:
        return None
    return pledge["pledged_pct"] if pledge else None


router = APIRouter(prefix="/api/companies", tags=["companies"])


@router.get("/search")
def search_company_tickers(q: str = Query(..., min_length=1, max_length=80)):
    return {"query": q, "results": search(q)}


@router.get("/{ticker}")
def get_company(ticker: str):
    try:
        profile = get_company_profile(ticker)
        pros, cons = generate_pros_and_cons(profile)

        fundamentals = {
            "pe": profile.get("pe"),
            "pb": profile.get("pb"),
            "eps": profile.get("eps"),
            "book_value": profile.get("book_value"),
            "face_value": profile.get("face_value"),
            "week_high_52": profile.get("week_high_52"),
            "week_low_52": profile.get("week_low_52"),
            "roe": profile.get("roe"),
            "roce": profile.get("roce"),
            "debt_equity": profile.get("debt_equity"),
            "div_yield": profile.get("div_yield"),
            "revenue_growth_yoy": profile.get("revenue_growth_yoy"),
            "profit_growth_yoy": profile.get("profit_growth_yoy"),
            "promoter_holding": profile.get("promoter_holding"),
            "pledged_shares_pct": profile.get("pledged_shares_pct"),
            "market_cap": profile.get("market_cap", 0.0),
            "market_cap_cr": profile.get("market_cap_cr", 0.0),
            "current_price": profile.get("current_price", 0.0),
            "day_change": profile.get("day_change", 0.0),
            "day_change_pct": profile.get("day_change_pct", 0.0),
            "current_ratio": profile.get("current_ratio"),
            "interest_coverage": profile.get("interest_coverage"),
            "payout_ratio": profile.get("payout_ratio"),
        }

        result = dict(profile)
        result["fundamentals"] = fundamentals
        result["pros_cons"] = {"pros": pros, "cons": cons}
        result["pros"] = pros
        result["cons"] = cons
        return result

    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/snowflake")
def get_company_snowflake(ticker: str):
    try:
        return sanitize_nan_values(get_snowflake(ticker, _pledged_pct(ticker)))
    except ValueError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("/{ticker}/chart")
def get_company_chart(
    ticker: str,
    period: str = Query("1y"),
    interval: str = Query("1d"),
):
    try:
        # Map frontend period strings to yfinance period strings
        period_map = {
            "1m": "1mo", "6m": "6mo", "1y": "1y",
            "3y": "3y",  "5y": "5y",  "10y": "10y", "max": "max",
            # pass-through if already correct
            "1mo": "1mo", "6mo": "6mo",
        }
        yf_period = period_map.get(period.lower(), period)

        chart_res = get_chart_data(ticker, period=yf_period, interval=interval)
        bars = chart_res.get("bars", [])
        if not bars:
            return {"ticker": ticker, "bars": [], "data_source": chart_res.get("data_source", "unavailable")}

        df = pd.DataFrame(bars)
        df_indicators = compute_indicators_df(df)
        records = df_indicators.to_dict(orient="records")
        clean_records = sanitize_nan_values(records)

        return {
            "ticker": ticker,
            "period": period,
            "interval": interval,
            "bars": clean_records,
            "data_source": chart_res.get("data_source", "live"),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/peers")
def get_company_peers(ticker: str):
    try:
        peers_list = get_peers(ticker)
        return {"ticker": ticker, "peers": peers_list}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/pros-cons")
def get_company_pros_cons(ticker: str):
    try:
        profile = get_company_profile(ticker)
        pros, cons = generate_pros_and_cons(profile)
        return {"ticker": ticker, "pros": pros, "cons": cons}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/financials")
def get_company_financials_endpoint(ticker: str):
    try:
        return get_company_financials(ticker)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/quarterly-results")
def get_company_quarterly_results(ticker: str):
    """Returns 8-12 quarters of P&L data."""
    try:
        return get_quarterly_results(ticker)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/ratios")
def get_company_ratios(ticker: str):
    """Returns 5-10 years of historical key financial ratios."""
    try:
        return get_historical_ratios(ticker)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/shareholding")
def get_company_shareholding_endpoint(ticker: str):
    try:
        try:
            data = get_shareholding(normalize_ticker(ticker))
        except ValueError as error:
            data = {"ticker": ticker, "quarters": [], "breakdown": [], "data_source": "unavailable", "message": str(error)}
        from services.nse_client import get_promoter_history
        try:
            history = get_promoter_history(normalize_ticker(ticker))
        except ValueError:
            history = []
        return {**data, "pledged_pct": _pledged_pct(ticker), "promoter_history": history}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/forensic")
def get_company_forensic(ticker: str):
    """Altman Z''-Score, Beneish M-Score and cash conversion cycle from annual statements."""
    try:
        profile = {**get_company_profile(ticker), "pledged_shares_pct": _pledged_pct(ticker)}
        from services.forensic_engine import compute_forensic_metrics
        return compute_forensic_metrics(profile, get_annual_statements(ticker)["years"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/valuation-bands")
def get_company_valuation_bands(ticker: str):
    """Historical P/E and P/B bands, and the growth implied by the current price."""
    try:
        from services.verdict import load_valuation
        return load_valuation(ticker)["valuation"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/calls")
def get_company_calls_endpoint(ticker: str):
    """The newest results call in short, and what became of the targets set a year before."""
    try:
        return get_calls(ticker)
    except ValueError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("/{ticker}/calls/one")
def get_one_call_endpoint(ticker: str, filed: str):
    """The summary of any past call, and the questions investors asked in it."""
    try:
        return read_call(ticker, filed)
    except ValueError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("/{ticker}/supply-chain")
def get_company_supply_chain_endpoint(ticker: str):
    """Suppliers and customers from the latest annual report. The first request starts the reading."""
    try:
        return get_supply_chain(ticker)
    except ValueError as error:
        raise HTTPException(status_code=503, detail=str(error))



@router.get("/{ticker}/research-notes")
def get_research_notes(ticker: str):
    """Research digest — rule-based flags + links to official filings."""
    try:
        from services.pseudo_brain import get_company_research_notes
        return get_company_research_notes(ticker)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
