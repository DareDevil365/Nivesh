"""
Deterministic strategy backtester on daily closes.

Signals are evaluated on each day's close and filled at that same close. Costs,
taxes and slippage are not included.
"""
import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from services.data_fetcher import get_price_history

logger = logging.getLogger(__name__)

# Extra history loaded before the start date so indicators are settled on day one
WARMUP_DAYS = 400
DEFAULT_YEARS = 5
MIN_BARS = 10

DEFAULT_PERIODS = {"SMA_CROSS": (20, 50), "EMA_CROSS": (12, 26), "MACD": (12, 26)}
INDICATORS = ("RSI", "SMA_CROSS", "EMA_CROSS", "MACD", "BOLLINGER")
CONDITIONS = ("crosses_above", "crosses_below", "touches_upper", "touches_lower")


def _rsi(close: pd.Series, period: int) -> pd.Series:
    """Wilder's RSI."""
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    return 100 * gain / (gain + loss)


def _ema(close: pd.Series, period: int) -> pd.Series:
    return close.ewm(span=period, adjust=False, min_periods=period).mean()


def _lines(close: pd.Series, rule: Dict[str, Any]) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """(moving line, upper reference, lower reference) for a rule. Only Bollinger's references differ."""
    indicator = str(rule.get("indicator", "RSI")).upper()
    params = rule.get("params") or {}

    if indicator == "RSI":
        value = rule.get("value")
        level = pd.Series(float(30 if value is None else value), index=close.index)
        return _rsi(close, int(params.get("period", 14))), level, level
    if indicator == "BOLLINGER":
        period, width = int(params.get("period", 20)), float(params.get("std_dev", 2.0))
        mid, sd = close.rolling(period).mean(), close.rolling(period).std()
        return close, mid + width * sd, mid - width * sd

    default_fast, default_slow = DEFAULT_PERIODS[indicator]
    fast = int(params.get("fast_period", default_fast))
    slow = int(params.get("slow_period", default_slow))
    if indicator == "SMA_CROSS":
        fast_line, slow_line = close.rolling(fast).mean(), close.rolling(slow).mean()
        return fast_line, slow_line, slow_line
    if indicator == "EMA_CROSS":
        slow_line = _ema(close, slow)
        return _ema(close, fast), slow_line, slow_line
    macd = _ema(close, fast) - _ema(close, slow)
    period = int(params.get("signal_period", 9))
    signal = macd.ewm(span=period, adjust=False, min_periods=period).mean()
    return macd, signal, signal


def compute_signal(close: pd.Series, rule: Dict[str, Any]) -> pd.Series:
    """
    True on the days a rule fires. A cross fires only on the day the line moves
    from one side of its reference to the other, not on every day it stays there.
    """
    line, upper, lower = _lines(close, rule)
    condition = rule.get("condition")
    if condition == "crosses_above":
        return (line > upper) & (line.shift(1) <= upper.shift(1))
    if condition == "crosses_below":
        return (line < lower) & (line.shift(1) >= lower.shift(1))
    if condition == "touches_upper":
        return line >= upper
    return line <= lower


def _validate(rule: Dict[str, Any], name: str) -> Optional[str]:
    if str(rule.get("indicator", "RSI")).upper() not in INDICATORS:
        return f"Unsupported {name} indicator: {rule.get('indicator')}."
    if rule.get("condition") not in CONDITIONS:
        return f"Unsupported {name} condition: {rule.get('condition')}."
    return None


def simulate(
    df: pd.DataFrame,
    entry: pd.Series,
    exit_: pd.Series,
    initial_capital: float,
    stop_loss_pct: Optional[float],
    take_profit_pct: Optional[float],
) -> Dict[str, Any]:
    """Runs one all-in, long-only position at a time over the given bars."""
    cash, shares = initial_capital, 0
    entry_price, entry_date = 0.0, ""
    unaffordable = False
    trades: List[Dict[str, Any]] = []
    curve: List[Dict[str, Any]] = []
    peak, max_drawdown = initial_capital, 0.0
    first_close = float(df["close"].iloc[0])

    for date, price, enter, leave in zip(df["time"], df["close"].astype(float), entry, exit_):
        day = date.strftime("%Y-%m-%d")
        if shares:
            change = (price - entry_price) / entry_price * 100
            stopped = bool(stop_loss_pct) and change <= -abs(stop_loss_pct)
            target = bool(take_profit_pct) and change >= abs(take_profit_pct)
            if leave or stopped or target:
                pnl = shares * (price - entry_price)
                cash += shares * price
                trades.append({
                    "entry_date": entry_date, "exit_date": day,
                    "entry_price": round(entry_price, 2), "exit_price": round(price, 2),
                    "shares": shares, "pnl": round(pnl, 2), "pnl_pct": round(change, 2), "win": pnl > 0,
                })
                shares = 0
        elif enter:
            shares = int(cash // price)
            if shares:
                cash -= shares * price
                entry_price, entry_date = price, day
            else:
                unaffordable = True

        value = cash + shares * price
        peak = max(peak, value)
        max_drawdown = max(max_drawdown, (peak - value) / peak * 100)
        curve.append({
            "time": day,
            "portfolio_value": round(value, 2),
            "benchmark_value": round(initial_capital * price / first_close, 2),
        })

    return {
        "final": cash + shares * price, "trades": trades, "curve": curve, "max_drawdown": max_drawdown,
        "unaffordable": unaffordable,
        "open_position": {"entry_date": entry_date, "entry_price": round(entry_price, 2), "shares": shares} if shares else None,
    }


def run_backtest(
    ticker: str,
    entry_rule: Dict[str, Any],
    exit_rule: Dict[str, Any],
    initial_capital: float = 100000.0,
    stop_loss_pct: Optional[float] = 5.0,
    take_profit_pct: Optional[float] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    problem = _validate(entry_rule, "entry") or _validate(exit_rule, "exit")
    if problem:
        return {"error": problem}
    if initial_capital <= 0:
        return {"error": "Capital must be greater than zero."}

    end = pd.Timestamp(end_date) if end_date else pd.Timestamp.now().normalize()
    start = pd.Timestamp(start_date) if start_date else end - pd.DateOffset(years=DEFAULT_YEARS)
    if start >= end:
        return {"error": "The start date must be before the end date."}

    bars = get_price_history(
        ticker,
        start=(start - pd.Timedelta(days=WARMUP_DAYS)).strftime("%Y-%m-%d"),
        end=end.strftime("%Y-%m-%d"),
    )
    if not bars:
        return {"error": f"No price history is available for {ticker} in this period. Most NSE history starts in 1996 or later."}

    df = pd.DataFrame(bars)
    df["time"] = pd.to_datetime(df["time"])
    entry = compute_signal(df["close"], entry_rule)
    exit_ = compute_signal(df["close"], exit_rule)
    window = df["time"] >= start
    df, entry, exit_ = df[window], entry[window], exit_[window]
    if len(df) < MIN_BARS:
        return {"error": f"{ticker} has only {len(df)} trading days of prices in this period. At least {MIN_BARS} are needed."}

    sim = simulate(df, entry, exit_, initial_capital, stop_loss_pct, take_profit_pct)
    if sim["unaffordable"] and not sim["trades"] and not sim["open_position"]:
        return {"error": f"₹{initial_capital:,.0f} is not enough to buy one share of {ticker}."}

    final, trades = sim["final"], sim["trades"]
    years = max((df["time"].iloc[-1] - df["time"].iloc[0]).days, 1) / 365.25
    returns = pd.Series([p["portfolio_value"] for p in sim["curve"]]).pct_change().dropna()
    deviation = returns.std()

    return {
        "ticker": ticker,
        "initial_capital": initial_capital,
        "final_capital": round(final, 2),
        "total_return_pct": round((final / initial_capital - 1) * 100, 2),
        "cagr": round(((final / initial_capital) ** (1 / years) - 1) * 100, 2),
        "max_drawdown_pct": round(sim["max_drawdown"], 2),
        "sharpe_ratio": round(float(returns.mean() / deviation * math.sqrt(252)), 2) if deviation > 0 else 0.0,
        "total_trades": len(trades),
        "win_rate_pct": round(sum(t["win"] for t in trades) / len(trades) * 100, 2) if trades else 0.0,
        "trade_log": trades,
        "open_position": sim["open_position"],
        "equity_curve": sim["curve"],
    }
