"""Did shares do better after insiders bought them? Prints the figures kept in services/insider_trades.py.

    python scripts/test_insider_buying.py download   (about 5 minutes, once)
    python scripts/test_insider_buying.py

A case starts at the first close after the day of the filing, never the day of the trade, because nobody else knew of
it before. It is compared with every share in the same fifth by trading value on that day. A company counts once in 90
days. Companies that disappeared are included at their last price. The rule was fixed before the results were seen;
the group of three or more buyers was the best of six versions tried, so expect less from it in future.
"""
import calendar
import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from services import nse_client  # noqa: E402
from services.insider_trades import CLUSTER, MIN_BUYING, WINDOW  # noqa: E402
from services.signal_engine import add_vanished, compute_factors  # noqa: E402

FOLDER = ROOT / "data" / "insider"
FIELDS = ("symbol", "date", "acqMode", "acqName", "personCategory", "secAcq", "secVal", "secType")
YEAR, QUIET, MIN_TURNOVER, MAX_GAIN = 247, 90, 1, 3.0


def download() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    with httpx.Client(headers=nse_client.HEADERS, timeout=40, follow_redirects=True) as client:
        for year, month in [(y, m) for y in range(2016, 2027) for m in range(1, 13) if (y, m) <= (2026, 5)]:
            file = FOLDER / f"{year}-{month:02}.json"
            if file.exists():
                continue
            answer = client.get(nse_client.API + "corporates-pit", params={
                "index": "equities", "from_date": f"01-{month:02}-{year}", "to_date": f"{calendar.monthrange(year, month)[1]}-{month:02}-{year}"})
            rows = answer.raise_for_status().json()["data"]
            kept = [{k: r.get(k) for k in FIELDS} for r in rows if str(r.get("acqMode")).strip().lower() in ("market purchase", "market sale")]
            file.write_text(json.dumps(kept), encoding="utf-8")
            print(file.name, len(kept))
            time.sleep(1.2)


def load(columns: pd.Index, days: pd.DatetimeIndex, close: np.ndarray) -> pd.DataFrame:
    rows = pd.DataFrame([{k: r.get(k) for k in FIELDS} for f in sorted(FOLDER.glob("*.json")) for r in json.loads(f.read_text(encoding="utf-8"))]).drop_duplicates()
    place, changes = {c: i for i, c in enumerate(columns)}, nse_client.get_symbol_changes()

    def find(symbol: str):
        for _ in range(4):
            if f"{symbol}.NS" in place or symbol not in changes:
                break
            symbol = changes[symbol]
        return place.get(f"{symbol}.NS", place.get(f"gone:{symbol}"))

    rows["column"] = rows["symbol"].map({s: find(str(s).strip()) for s in rows["symbol"].unique()})
    rows["filed"] = pd.to_datetime(rows["date"], format="%d-%b-%Y %H:%M", errors="coerce")
    rows = rows[rows["column"].notna() & rows["filed"].notna() & rows["secType"].astype(str).str.contains("equity", case=False)].copy()
    rows["row"] = days.searchsorted(rows["filed"].dt.normalize(), side="right")
    rows = rows[rows["row"] < len(days)]
    value, shares = (pd.to_numeric(rows[c].astype(str).str.replace(",", ""), errors="coerce") for c in ("secVal", "secAcq"))
    price = close[(rows["row"] - 1).clip(lower=0), rows["column"].astype(int)]
    rows["money"] = value.where(value > 0, shares * price) * np.where(rows["acqMode"].str.strip().str.lower() == "market purchase", 1, -1)
    rows["promoter"] = rows["personCategory"].astype(str).str.contains("promoter", case=False)
    rows["person"] = rows["acqName"].astype(str).str.lower().str.replace(r"\W+", "", regex=True)
    return rows


def find_cases(rows: pd.DataFrame, people: int) -> list:
    cases = []
    for column, group in rows.sort_values("row").groupby("column"):
        items, first, last = list(group[["filed", "row", "money", "person"]].itertuples(index=False)), 0, None
        for n, item in enumerate(items):
            while (item.filed - items[first].filed).days >= WINDOW:
                first += 1
            if (n + 1 < len(items) and items[n + 1].row == item.row) or (last is not None and (item.filed - last).days < QUIET):
                continue
            net: dict = {}
            for past in items[first:n + 1]:
                net[past.person] = net.get(past.person, 0) + past.money
            if sum(net.values()) >= MIN_BUYING and sum(v > 0 for v in net.values()) >= people:
                cases.append((item.row, int(column)))
                last = item.filed
    return cases


def main() -> None:
    saved = pd.read_pickle(ROOT / "data" / "market_prices.pkl")
    joined = add_vanished(saved["close"], saved["volume"])
    factors = compute_factors(joined["close"], joined["volume"])
    days, close = factors["close"].index, factors["close"].ffill().to_numpy(float)
    turnover, usable = factors["turnover"].to_numpy(float), (factors["close"].notna() & ~factors["jumped"]).to_numpy()
    rows = load(factors["close"].columns, days, close)
    for name, cases in (("cluster", find_cases(rows, CLUSTER)), ("promoter", find_cases(rows[rows["promoter"]], 1))):
        results = []
        for start, column in cases:
            if start + YEAR >= len(days):
                continue
            gain = np.clip(close[start + YEAR] / close[start] - 1, -1, MAX_GAIN)
            ok = usable[start] & (turnover[start] >= MIN_TURNOVER) & np.isfinite(gain)
            if ok[column]:
                fifth = np.full(len(gain), -1)
                fifth[ok] = pd.qcut(turnover[start][ok], 5, labels=False, duplicates="drop")
                similar = gain[fifth == fifth[column]]
                results.append((days[start].year, gain[column] - similar.mean(), gain[column] > np.median(similar)))
        table = pd.DataFrame(results, columns=["year", "lead", "beat"])
        print(name, {"cases": len(table), "lead_pct": round(table["lead"].mean() * 100, 1), "beat_pct": round(table["beat"].mean() * 100)})
        print((table.groupby("year")["lead"].mean() * 100).round(1).to_dict())


if __name__ == "__main__":
    download() if "download" in sys.argv else main()
