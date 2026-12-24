"""Market trends, sector and industry analysis, and why a stock is moving."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from routers.signals import _run
from services import market_trends
from services.data_fetcher import normalize_ticker

router = APIRouter(prefix="/api/market", tags=["market"])
Kind = Literal["sector", "industry", "size"]


@router.get("/overview")
def overview():
    return _run(market_trends.get_overview)


@router.get("/groups")
def groups(kind: Kind = "sector"):
    return {"kind": kind, "items": _run(market_trends.get_groups, kind)}


@router.get("/group")
def group(kind: Kind, name: str = Query(..., min_length=1, max_length=120)):
    try:
        return _run(market_trends.get_group, kind, name)
    except KeyError:
        raise HTTPException(status_code=404, detail="There is no such group.")


@router.get("/why/{ticker}")
def why(ticker: str):
    return _run(market_trends.why_moving, normalize_ticker(ticker))
