import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services import local_store, price_alerts
from services.data_fetcher import get_company_profile, normalize_ticker
from services.market_table import get_market_table

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])
KIND = "watch"


class WatchRequest(BaseModel):
    ticker: str


class AlertRequest(BaseModel):
    ticker: str
    condition: str
    threshold: float


def _known_ticker(raw: str) -> str:
    try:
        ticker = normalize_ticker(raw)
        if not get_company_profile(ticker).get("current_price"):
            raise ValueError
        return ticker
    except ValueError:
        raise HTTPException(status_code=422, detail=f"No stock was found for {raw.strip().upper()[:20]}.")


@router.get("")
def get_watchlist():
    try:
        table = {r["ticker"]: r for r in get_market_table()}
    except ValueError:
        table = {}
    items = []
    for item in local_store.every(KIND):
        ticker = item["id"]
        row = table.get(ticker)
        if row is None:
            try:
                row = get_company_profile(ticker)
            except ValueError:
                row = {}
        items.append({"ticker": ticker, "name": row.get("name") or ticker,
                      **{k: row.get(k) for k in ("sector", "current_price", "day_change_pct", "pe", "roe")}})
    return {"items": items}


@router.post("/item")
def add_watchlist_item(request: WatchRequest):
    ticker = _known_ticker(request.ticker)
    local_store.put(KIND, {}, ticker)
    return {"ticker": ticker}


@router.delete("/item")
def remove_watchlist_item(ticker: str):
    return {"removed": local_store.remove(KIND, ticker.upper().strip())}


@router.get("/alerts")
def get_alerts():
    try:
        price_alerts.check_alerts()
    except ValueError as error:
        logger.warning("Alerts could not be checked: %s", error)
    return {"alerts": local_store.every(price_alerts.KIND)[::-1]}


@router.post("/alerts")
def create_alert(request: AlertRequest):
    try:
        return {"alert": price_alerts.create(_known_ticker(request.ticker), request.condition, request.threshold)}
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: str):
    return {"removed": local_store.remove(price_alerts.KIND, alert_id)}
