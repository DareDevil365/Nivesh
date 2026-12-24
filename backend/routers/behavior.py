from datetime import date
from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.behavior_engine import analyze_trades
from services.gemini_json import AIUnavailable, ask_json
from services.trade_files import read_trades

router = APIRouter(prefix="/api/behavior", tags=["behavior"])


class TradeFile(BaseModel):
    text: str = Field(max_length=8_000_000)


class Trade(BaseModel):
    ticker: str = Field(max_length=60)
    buy_date: date
    sell_date: date
    buy_price: float = Field(gt=0)
    sell_price: float = Field(gt=0)
    qty: float = Field(gt=0)


class Trades(BaseModel):
    trades: List[Trade] = Field(max_length=50_000)


@router.post("/upload")
def upload_trade_csv(file: TradeFile):
    """Completed trades found in a broker's file, with notes on anything left out."""
    try:
        return read_trades(file.text)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.post("/analyze")
def analyze_behavior(request: Trades):
    try:
        metrics = analyze_trades([{**t.model_dump(), "buy_date": str(t.buy_date), "sell_date": str(t.sell_date)} for t in request.trades])
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    try:
        answer = ask_json(
            "These measures describe a retail investor's past trades. null means it could not be measured.\n"
            f"{ {k: v for k, v in metrics.items()} }\n"
            "disposition_score: average days losers were held divided by winners. loss_aversion_ratio: average loss divided by average gain. "
            "revenge_score: percent of trades opened larger within 2 days of a loss. position_sizing_cv: spread of trade sizes.\n"
            "In plain English for a beginner, explain what stands out and 2 or 3 habits to work on. Use only these numbers, "
            "do not name stocks, do not promise profits, and mention it if there are few trades.\n"
            'Return JSON: {"advice": "two short paragraphs"}')
        advice = str(answer.get("advice") or "").strip()
    except AIUnavailable:
        advice = ""
    return {"metrics": metrics, "flags": metrics["flags"], "narrative": advice or " ".join(metrics["flags"]), "ai_generated": bool(advice)}
