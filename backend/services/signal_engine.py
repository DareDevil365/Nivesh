"""
Rule-based stock ranking and exit signals for the whole NSE.

The rule, applied once a month: hold the TOP_N stocks with the best 12-month trend per unit
of risk among those that trade enough and sit above their 200-day average. Sell a holding when
it falls below that average or drops out of the best KEEP_N. run_rule() applies exactly this
to past prices, so the record shown in the app is the record of the rule shown in the app.
"""
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from services.data_fetcher import normalize_ticker
from services.nse_client import get_all_stocks
from services.price_store import get_prices

TEST_START = "2010-06-01"
VANISHED = Path(__file__).resolve().parent.parent / "assets" / "vanished_prices.csv.gz"  # see scripts/build_vanished_prices.py
TOP_N = 30
KEEP_N = 60
MIN_TURNOVER_CRORE = 5.0
TREND_DAYS = 200
YEAR_DAYS = 252
SKIP_DAYS = 21  # the latest month is left out of the trend, as short-term moves tend to reverse
RISK_DAYS = 126
NEAR_EXIT_PCT = 3.0
# A one-day move this large is usually a split or demerger the price source has not adjusted for.
JUMP_UP, JUMP_DOWN = 0.60, -0.45
COST_PER_SIDE = 0.005  # brokerage, trading taxes and slippage
SHORT_TERM_TAX, LONG_TERM_TAX = 0.20, 0.125

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": None, "snapshot": None, "record": None, "past": None}


def compute_factors(close: pd.DataFrame, volume: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    close = close.astype("float64")
    turnover = (close * volume).rolling(RISK_DAYS, min_periods=60).median() / 1e7
    close = close.ffill(limit=5)
    returns = close.pct_change(fill_method=None)
    jumped = ((returns > JUMP_UP) | (returns < JUMP_DOWN)).rolling(YEAR_DAYS, min_periods=1).max() > 0
    momentum = close.shift(SKIP_DAYS) / close.shift(YEAR_DAYS) - 1
    risk = returns.rolling(RISK_DAYS).std() * np.sqrt(YEAR_DAYS)
    average = close.rolling(TREND_DAYS).mean()
    eligible = (turnover >= MIN_TURNOVER_CRORE) & ~jumped
    score = (momentum / risk).where((close > average) & eligible)
    return {"close": close, "turnover": turnover, "jumped": jumped, "momentum": momentum, "risk": risk,
            "average": average, "eligible": eligible, "score": score.where(score > 0)}


def add_vanished(close: pd.DataFrame, volume: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Adds companies that no longer trade, which Yahoo leaves out, so that past failures and buyouts count too."""
    old = pd.read_csv(VANISHED, parse_dates=["date"], dtype={"symbol": str, "close": "float32", "volume": "float32"})
    old["symbol"] = "gone:" + old["symbol"]
    return {name: pd.concat([frame, old.pivot(index="date", columns="symbol", values=name).reindex(frame.index)], axis=1)
            for name, frame in (("close", close), ("volume", volume))}


def pick(ranked: List[str], held: List[str]) -> List[str]:
    """Keep holdings still in the best KEEP_N, then fill the free places from the top."""
    owned = set(held)
    kept = [t for t in ranked[:KEEP_N] if t in owned][:TOP_N]
    return kept + [t for t in ranked if t not in set(kept)][: TOP_N - len(kept)]


def run_rule(factors: Dict[str, pd.DataFrame], index: pd.Series, start: str = TEST_START) -> Dict[str, pd.Series]:
    """Monthly returns of the rule, of holding every eligible stock equally, and of the Nifty 50."""
    month_ends = index.groupby(index.index.to_period("M")).tail(1).index
    month_ends = month_ends[month_ends >= start]
    score = factors["score"].loc[month_ends]
    close = factors["close"].ffill().loc[month_ends]  # a stock that stops trading is worth its last price
    eligible = factors["eligible"].loc[month_ends]
    weights = pd.Series(0.0, index=close.columns)
    rule, everything = [], []
    for now, later in zip(month_ends[:-1], month_ends[1:]):
        move = (close.loc[later] / close.loc[now] - 1).clip(upper=1.0)
        ranked = list(score.loc[now].dropna().sort_values(ascending=False).index)
        target = pd.Series(0.0, index=close.columns)
        target[pick(ranked, list(weights.index[weights > 0]))] = 1 / TOP_N  # empty places stay in cash
        cost = (target - weights).abs().sum() * COST_PER_SIDE
        rule.append((target * move.fillna(0)).sum() - cost)
        everything.append(move.where(eligible.loc[now]).mean())
        weights = target
    dates = month_ends[1:]
    return {"rule": pd.Series(rule, index=dates), "everything": pd.Series(everything, index=dates).fillna(0),
            "nifty": index[month_ends].pct_change().dropna()}


def stats(returns: pd.Series, taxed_yearly: bool) -> Dict[str, Any]:
    growth = (1 + returns).cumprod()
    years, final = len(returns) / 12, growth.iloc[-1]
    if taxed_yearly:  # frequent trading: each year's net gain is short-term, and losses carry forward
        after_tax, loss = 1.0, 0.0
        for _, year in returns.groupby(returns.index.year):
            grown = after_tax * (1 + year).prod()
            taxable = grown - after_tax - loss
            loss = max(-taxable, 0.0)
            after_tax = grown - max(taxable, 0.0) * SHORT_TERM_TAX
    else:  # bought once and taxed once, when sold at the end
        after_tax = final - max(final - 1, 0.0) * LONG_TERM_TAX
    worst_year = ((1 + returns).rolling(12).apply(np.prod, raw=True) - 1).min()
    return {
        "yearly_pct": round((final ** (1 / years) - 1) * 100, 1),
        "after_tax_pct": round((after_tax ** (1 / years) - 1) * 100, 1),
        "worst_fall_pct": round((growth / growth.cummax().clip(lower=1.0) - 1).min() * 100, 1),
        "worst_year_pct": None if pd.isna(worst_year) else round(worst_year * 100, 1),
    }


def make_snapshot(factors: Dict[str, pd.DataFrame], index: pd.Series, days_ago: int = 0) -> Dict[str, Any]:
    """Everything needed to judge a holding at the close, today or some trading days ago."""
    row, index = -1 - days_ago, index.iloc[: len(index) - days_ago]
    ranked = factors["score"].iloc[row].dropna().sort_values(ascending=False)
    last = {k: factors[k].iloc[row] for k in ("close", "turnover", "jumped", "momentum", "risk", "average", "eligible")}
    return {**last, "ranks": {t: i + 1 for i, t in enumerate(ranked.index)}, "as_of": index.index[-1].strftime("%Y-%m-%d"),
            "nifty": float(index.iloc[-1]), "nifty_average": float(index.tail(TREND_DAYS).mean())}


def _compute() -> Dict[str, Any]:
    data = get_prices()
    with _lock:
        if _cache["at"] != data["at"]:
            factors = compute_factors(data["close"], data["volume"])
            past = add_vanished(data["close"], data["volume"])
            past_factors = compute_factors(past["close"], past["volume"])
            runs = run_rule(past_factors, data["index"])
            calendar = {str(y): {k: round(((1 + r[r.index.year == y]).prod() - 1) * 100, 1) for k, r in runs.items()}
                        for y in sorted(set(runs["rule"].index.year))}
            record = {
                "from": TEST_START[:4], "to": runs["rule"].index[-1].strftime("%Y-%m-%d"),
                "cost_per_side_pct": COST_PER_SIDE * 100,
                "rule": stats(runs["rule"], True), "everything": stats(runs["everything"], False),
                "nifty": stats(runs["nifty"], False), "calendar": calendar,
                "vanished": int(past["close"].shape[1] - data["close"].shape[1]),
            }
            close = past_factors["close"].ffill()
            table = lambda f: f.to_numpy(dtype="float32")  # noqa: E731
            history = {"close": table(close), "nifty": data["index"].to_numpy(dtype="float32"), "gap": table((close / past_factors["average"].ffill() - 1) * 100), "risk": table(past_factors["risk"]),
                       "usable": (past_factors["eligible"] & past_factors["average"].notna()).to_numpy()}
            _cache.update(at=data["at"], past=history, check=data.get("check"), snapshot=make_snapshot(factors, data["index"]), record=record)
        return {"snapshot": _cache["snapshot"], "record": _cache["record"], "check": _cache.get("check")}


def get_snapshot() -> Dict[str, Any]:
    return _compute()["snapshot"]


def get_past() -> Dict[str, np.ndarray]:
    """Every stock's past prices, distance from its average (in %) and risk, one row a day, vanished companies included."""
    _compute()
    return _cache["past"]


def _num(value: Any, digits: int = 1) -> Optional[float]:
    return None if value is None or pd.isna(value) else round(float(value), digits)


def decide(price: float, average: Optional[float], rank: Optional[int], eligible: bool, jumped: bool = False) -> Dict[str, str]:
    """What the rule says about a stock that is already owned."""
    if jumped:
        return {"action": "unknown", "reason": "A very large one-day move in the past year looks like a split or demerger, so the trend cannot be trusted."}
    if average is None or pd.isna(average):
        return {"action": "unknown", "reason": f"Fewer than {TREND_DAYS} days of prices, so the rule cannot judge it yet."}
    gap = (price / average - 1) * 100
    if gap <= 0:
        return {"action": "sell", "reason": f"Price is {abs(gap):.1f}% below its {TREND_DAYS}-day average, so the uptrend is broken."}
    if eligible and (rank is None or rank > KEEP_N):
        place = f"now ranked {rank}" if rank else "it is no longer ranked"
        return {"action": "replace", "reason": f"Still above its {TREND_DAYS}-day average, but {place}. The rule only keeps the best {KEEP_N}."}
    if gap <= NEAR_EXIT_PCT:
        return {"action": "watch", "reason": f"Only {gap:.1f}% above its {TREND_DAYS}-day average, which is the exit level."}
    if not eligible:
        return {"action": "hold", "reason": f"{gap:.1f}% above its {TREND_DAYS}-day average. It trades too little to be ranked, so only the trend is checked."}
    return {"action": "hold", "reason": f"Ranked {rank} and {gap:.1f}% above its {TREND_DAYS}-day average."}


def get_status(tickers: List[str], snapshot: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    snap, stocks, items = snapshot or _compute()["snapshot"], get_all_stocks(), []
    for raw in tickers:
        ticker = normalize_ticker(raw)
        if ticker.endswith(".BO"):  # the same company's NSE listing
            ticker = ticker[:-3] + ".NS"
        base = {"requested": raw, "ticker": ticker, "name": stocks.get(ticker, {}).get("name", ticker), "as_of": snap["as_of"]}
        price = snap["close"].get(ticker)
        if price is None or pd.isna(price):
            items.append({**base, "price": None, "exit_price": None, "rank": None, "action": "unknown",
                          "reason": "No recent NSE price was found for this symbol."})
            continue
        average, rank = snap["average"][ticker], snap["ranks"].get(ticker)
        items.append({**base, "price": round(float(price), 2), "exit_price": _num(average, 2), "rank": rank,
                      "trend_pct": _num(snap["momentum"][ticker] * 100), "turnover_crore": _num(snap["turnover"][ticker]),
                      **decide(float(price), average, rank, bool(snap["eligible"][ticker]), bool(snap["jumped"][ticker]))})
    return items


def get_ideas(count: int = TOP_N) -> Dict[str, Any]:
    computed = _compute()
    snap, stocks = computed["snapshot"], get_all_stocks()
    ideas = []
    for ticker, rank in list(snap["ranks"].items())[:count]:
        price, average, meta = float(snap["close"][ticker]), float(snap["average"][ticker]), stocks.get(ticker, {})
        ideas.append({
            "rank": rank, "ticker": ticker, "name": meta.get("name", ticker), "industry": meta.get("industry") or None,
            "price": round(price, 2), "trend_pct": _num(snap["momentum"][ticker] * 100), "risk_pct": _num(snap["risk"][ticker] * 100),
            "exit_price": round(average, 2), "exit_gap_pct": _num((price / average - 1) * 100),
            "turnover_crore": _num(snap["turnover"][ticker]),
        })
    return {
        "as_of": snap["as_of"], "ideas": ideas, "track_record": computed["record"], "price_check": computed["check"],
        "counts": {"priced": int(snap["close"].notna().sum()), "eligible": int(snap["eligible"].sum()), "in_uptrend": len(snap["ranks"])},
        "rule": {"top_n": TOP_N, "keep_n": KEEP_N, "trend_days": TREND_DAYS, "min_turnover_crore": MIN_TURNOVER_CRORE},
        "market": {"nifty": round(snap["nifty"], 1), "average": round(snap["nifty_average"], 1), "uptrend": snap["nifty"] > snap["nifty_average"]},
    }
