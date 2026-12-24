"""Trading habits measured from completed trades. A measure that cannot be worked out is None, never a default."""
from datetime import date
from statistics import mean, stdev
from typing import Any, Dict, List, Optional

MIN_TRADES = 2
FEW_TRADES = 20


def _divide(top: Optional[float], bottom: Optional[float], digits: int = 2) -> Optional[float]:
    return round(top / bottom, digits) if top is not None and bottom else None


def analyze_trades(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    if len(trades) < MIN_TRADES:
        raise ValueError("At least 2 completed trades are needed.")
    rows = []
    for t in trades:
        bought, sold = date.fromisoformat(t["buy_date"][:10]), date.fromisoformat(t["sell_date"][:10])
        rows.append({
            "opened": min(bought, sold), "closed": max(bought, sold), "value": t["buy_price"] * t["qty"],
            "pct": (t["sell_price"] / t["buy_price"] - 1) * 100, "days": abs((sold - bought).days),
        })
    wins, losses = [r for r in rows if r["pct"] > 0], [r for r in rows if r["pct"] < 0]
    win, loss = (mean(r["pct"] for r in g) if g else None for g in (wins, losses))
    win = win if win is None else round(win, 2)
    loss = loss if loss is None else round(-loss, 2)
    # Counting the first day keeps same-day trades from dividing by zero.
    held_wins, held_losses = (mean(r["days"] + 1 for r in g) if g else None for g in (wins, losses))

    after_loss = [r for r in rows if any(
        p is not r and p["pct"] < 0 and 0 <= (r["opened"] - p["closed"]).days <= 2 for p in rows)]
    revenge = [r for r in after_loss if any(
        p is not r and p["pct"] < 0 and 0 <= (r["opened"] - p["closed"]).days <= 2 and r["value"] >= 1.2 * p["value"] for p in rows)]

    result = {
        "total_trades": len(rows), "win_rate_pct": round(len(wins) / len(rows) * 100, 1),
        "expectancy_pct": round(mean(r["pct"] for r in rows), 2), "avg_win_pct": win, "avg_loss_pct": loss,
        "disposition_score": _divide(held_losses, held_wins), "loss_aversion_ratio": _divide(loss, win),
        "revenge_score": round(len(revenge) / len(rows) * 100, 1),
        "position_sizing_cv": round(stdev(r["value"] for r in rows) / mean(r["value"] for r in rows), 2),
    }
    flags = []
    if (result["disposition_score"] or 0) > 1.5:
        flags.append(f"You held losing trades {result['disposition_score']} times as long as winning ones.")
    if (result["loss_aversion_ratio"] or 0) > 1.5:
        flags.append(f"Your average loss is {result['loss_aversion_ratio']} times your average gain.")
    if result["revenge_score"] > 20:
        flags.append(f"{result['revenge_score']}% of your trades were at least 20% larger and opened within 2 days of a loss.")
    if result["position_sizing_cv"] > 0.4:
        flags.append("The amount you put into each trade varies a lot.")
    if not flags:
        flags.append("None of the four warning signs was found in these trades.")
    if len(rows) < FEW_TRADES:
        flags.append(f"Only {len(rows)} completed trades were found. With fewer than {FEW_TRADES}, luck can explain most of these numbers.")
    return {**result, "flags": flags}
