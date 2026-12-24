"""Turns a broker's CSV file into completed trades. Anything missing is skipped and reported, never filled in."""
import csv
import io
import re
from collections import defaultdict, deque
from datetime import datetime
from typing import Any, Dict, List, Optional

MAX_ROWS = 50_000
COLUMNS = {
    "stock": ("symbol", "ticker", "tradingsymbol", "trading symbol", "scrip", "scrip name", "company", "stock name", "stock"),
    "side": ("trade type", "side", "type", "buy/sell", "transaction type", "action", "buy sell"),
    "qty": ("quantity", "qty", "shares", "traded quantity", "filled quantity"),
    "price": ("price", "trade price", "average price", "avg price", "rate"),
    "value": ("value", "amount", "trade value"),
    "when": ("order execution time", "execution date and time", "trade date", "date", "execution time", "trade date time"),
    "status": ("order status", "status"),
    "buy_date": ("buy date", "purchase date", "entry date"), "buy_price": ("buy price", "buy average", "purchase price", "entry price", "buy rate"),
    "sell_date": ("sell date", "sale date", "exit date"), "sell_price": ("sell price", "sell average", "sale price", "exit price", "sell rate"),
    "segment": ("segment",),
}
DATES = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%Y/%m/%d", "%d-%m-%y", "%d/%m/%y", "%d-%b-%y")


def _heading(text: str) -> str:
    text = re.sub(r"\(.*?\)|[₹*.]", "", text.strip().lower().lstrip("\ufeff"))
    return re.sub(r"[\s_]+", " ", text).strip()


def _number(text: str) -> Optional[float]:
    try:
        value = float(re.sub(r"[,₹\s]|rs\.?", "", text, flags=re.I))
        return value if 0 < value < 1e12 else None
    except ValueError:
        return None


def _date(text: str) -> Optional[str]:
    """ISO date and time. Indian files write the day first, so 05/06/2026 is 5 June."""
    text = text.strip().replace("T", " ")
    match = re.match(r"^(\d{1,4}[-/ ]\w{1,3}[-/ ]\d{2,4})[ ,]*(.*)$", text)
    if not match:
        return None
    for form in DATES:
        try:
            day = datetime.strptime(match[1], form)
        except ValueError:
            continue
        for clock in ("%H:%M:%S", "%H:%M", "%I:%M %p", "%I:%M:%S %p"):
            try:
                return datetime.combine(day.date(), datetime.strptime(match[2].strip().upper(), clock).time()).isoformat()
            except ValueError:
                continue
        return day.isoformat()
    return None


def _find_columns(row: List[str]) -> Dict[str, int]:
    headings = [_heading(c) for c in row]
    return {name: next(headings.index(o) for o in options if o in headings)
            for name, options in COLUMNS.items() if any(o in headings for o in options)}


def match_orders(orders: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Pairs each sale with the oldest shares still held. Same-day sales before a buy count as short trades."""
    held: Dict[str, deque] = defaultdict(deque)
    short: Dict[str, deque] = defaultdict(deque)
    pieces: Dict[tuple, Dict[str, float]] = {}
    unmatched: Dict[str, float] = defaultdict(float)

    def close(stock: str, buy: Dict[str, Any], sell: Dict[str, Any], qty: float) -> None:
        piece = pieces.setdefault((stock, buy["when"][:10], sell["when"][:10]), {"qty": 0.0, "bought": 0.0, "sold": 0.0})
        piece["qty"] += qty
        piece["bought"] += qty * buy["price"]
        piece["sold"] += qty * sell["price"]

    for order in sorted(orders, key=lambda o: o["when"]):
        stock, left = order["stock"], order["qty"]
        while short[stock] and short[stock][0]["when"][:10] != order["when"][:10]:
            unmatched[stock] += short[stock].popleft()["qty"]
        waiting = held[stock] if order["side"] == "sell" else short[stock]
        while left > 1e-9 and waiting:
            first = waiting[0]
            qty = min(left, first["qty"])
            close(stock, *((first, order) if order["side"] == "sell" else (order, first)), qty)
            first["qty"] -= qty
            left -= qty
            if first["qty"] <= 1e-9:
                waiting.popleft()
        if left > 1e-9:
            (short if order["side"] == "sell" else held)[stock].append({**order, "qty": left})
    for stock, sales in short.items():
        unmatched[stock] += sum(s["qty"] for s in sales)
    trades = [{
        "ticker": stock, "buy_date": bought, "sell_date": sold, "qty": round(p["qty"], 4),
        "buy_price": round(p["bought"] / p["qty"], 2), "sell_price": round(p["sold"] / p["qty"], 2),
    } for (stock, bought, sold), p in pieces.items()]
    return {"trades": trades, "unmatched": [s for s, q in unmatched.items() if q > 1e-9],
            "open": [s for s, lots in held.items() if sum(lot["qty"] for lot in lots) > 1e-9]}


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def read_trades(text: str) -> Dict[str, Any]:
    sample = "\n".join(text.splitlines()[:30])
    delimiter = max(",;\t", key=sample.count)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in r)]
    if len(rows) > MAX_ROWS:
        raise ValueError(f"This file has more than {MAX_ROWS:,} rows. Export a shorter period.")
    kind, start, at = None, 0, {}
    for number, row in enumerate(rows[:40]):  # brokers put account details above the table
        at = _find_columns(row)
        if {"stock", "qty", "buy_date", "buy_price", "sell_date", "sell_price"} <= at.keys():
            kind = "completed"
        elif {"stock", "qty", "side", "when"} <= at.keys() and ("price" in at or "value" in at):
            kind = "orders"
        if kind:
            start = number + 1
            break
    if not kind:
        raise ValueError(
            "This file's columns were not recognised. Use a tradebook with stock, date, buy or sell, quantity and price, "
            "or a list with buy date, buy price, sell date, sell price and quantity.")

    records, skipped, derivatives = [], 0, 0
    for row in rows[start:]:
        cell = {name: row[i].strip() if i < len(row) else "" for name, i in at.items()}
        if cell.get("segment", "").upper() in ("FO", "F&O", "NFO", "BFO", "CDS", "MCX", "COM", "CUR"):
            derivatives += 1
            continue
        if cell.get("status") and not re.search(r"execut|complete|filled|traded|success", cell["status"], re.I):
            continue  # cancelled and rejected orders are not trades
        stock, qty = cell["stock"].upper(), _number(cell["qty"])
        if kind == "completed":
            record = {"ticker": stock, "qty": qty, **{k: _number(cell[k]) for k in ("buy_price", "sell_price")},
                      **{k: (_date(cell[k]) or "")[:10] for k in ("buy_date", "sell_date")}}
        else:
            side = {"b": "buy", "s": "sell", "p": "buy"}.get(cell["side"][:1].lower())
            price = _number(cell.get("price", ""))
            value = _number(cell.get("value", ""))
            if price is None and value and qty:
                price = value / qty
            record = {"stock": stock, "side": side, "qty": qty, "price": price, "when": _date(cell["when"])}
        if all(record.values()):
            records.append(record)
        else:
            skipped += 1

    result = {"trades": records, "unmatched": [], "open": []} if kind == "completed" else match_orders(records)
    trades = sorted(result["trades"], key=lambda t: (t["sell_date"], t["buy_date"]))
    notes = []
    if skipped:
        notes.append(f"{_count(skipped, 'row was', 'rows were')} skipped because a price, date, quantity or side was missing or unclear.")
    if derivatives:
        notes.append(f"{_count(derivatives, 'futures, options or commodity row was', 'futures, options or commodity rows were')} left out. Only shares are analysed.")
    if result["unmatched"]:
        notes.append(f"Sales without a matching buy in this file were left out: {', '.join(sorted(result['unmatched'])[:8])}. Export a longer period to include them.")
    if result["open"]:
        notes.append(f"Shares you still hold are not counted ({_count(len(result['open']), 'stock', 'stocks')}).")
    fallen = sorted({t["ticker"] for t in trades if t["sell_price"] < 0.55 * t["buy_price"]})
    if fallen:
        notes.append(f"Check {', '.join(fallen[:8])}: the sale is far below the buy price. If the share had a split or bonus in between, that loss is not real.")
    return {"trades": trades, "notes": notes}
