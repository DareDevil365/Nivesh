from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Any, Dict

from routers.backtest import execute_backtest
from services import local_store
from services.pseudo_brain import get_company_research_notes

router = APIRouter(tags=["research"])


class SaveStrategyRequest(BaseModel):
    name: str = Field(max_length=80)
    strategy: Dict[str, Any]


@router.get("/api/companies/{ticker}/research-notes")
def get_research_notes(ticker: str):
    try:
        notes = get_company_research_notes(ticker)
        return notes
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/api/companies/{ticker}/documents")
def get_documents(ticker: str):
    notes = get_company_research_notes(ticker)
    return {"ticker": ticker, "documents": notes["announcements"]}

@router.get("/api/companies/{ticker}/insider-activity")
def get_insider_activity(ticker: str):
    symbol_bare = ticker.upper().replace(".NS", "").replace(".BO", "")
    return {
        "ticker": ticker,
        "source_url": f"https://www.nseindia.com/companies-listing/corporate-filings-insider-disclosures?symbol={symbol_bare}",
        "message": "Insider trades are not read here yet. The link opens the NSE's own list."
    }

@router.get("/api/leaderboard")
def get_saved_strategies():
    rows = local_store.every("strategy")
    return {"leaderboard": sorted(rows, key=lambda r: -r["result"]["sharpe_ratio"])}


@router.post("/api/leaderboard")
def save_strategy(request: SaveStrategyRequest):
    """Runs the test again here, so a saved result always belongs to the saved rules."""
    result = execute_backtest(request.strategy)
    if result.get("error"):
        raise HTTPException(status_code=422, detail=result["error"])
    curve = result["equity_curve"]
    held = (curve[-1]["benchmark_value"] / curve[0]["benchmark_value"] - 1) * 100
    kept = ("ticker", "total_return_pct", "cagr", "max_drawdown_pct", "sharpe_ratio", "total_trades", "win_rate_pct")
    return local_store.put("strategy", {"name": request.name.strip() or "My strategy", "strategy": request.strategy,
                                        "result": {**{k: result[k] for k in kept}, "buy_and_hold_pct": round(held, 2)}})


@router.delete("/api/leaderboard/{strategy_id}")
def delete_strategy(strategy_id: str):
    return {"removed": local_store.remove("strategy", strategy_id)}

@router.get("/api/keepalive")
def keepalive_cron():
    return {
        "status": "active",
        "message": "Keep-alive ping successful.",
        "timestamp": "live"
    }

