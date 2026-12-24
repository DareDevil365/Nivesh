"""
Builds assets/vanished_prices.csv.gz: past prices of companies that no longer trade on the NSE.

Yahoo drops a company once it is delisted, so a track record made from Yahoo alone never holds a stock
that later failed or was bought out. The NSE's daily files still list them all.

Usage, from the backend folder (about 4,400 small downloads the first time, kept in the folder given):
    python scripts/build_vanished_prices.py FOLDER_FOR_DAILY_FILES
"""
import io
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from services.nse_client import HEADERS  # noqa: E402
from services.signal_engine import MIN_TURNOVER_CRORE, RISK_DAYS  # noqa: E402

PRICES = BACKEND / "data" / "market_prices.pkl"
OUT = BACKEND / "assets" / "vanished_prices.csv.gz"
NEW_FORMAT = pd.Timestamp("2024-07-08")
COLUMNS = {"TckrSymb": "SYMBOL", "SctySrs": "SERIES", "ClsPric": "CLOSE", "PrvsClsgPric": "PREVCLOSE", "TtlTradgVol": "TOTTRDQTY"}
KEEP = ["SYMBOL", "ISIN", "CLOSE", "PREVCLOSE", "TOTTRDQTY"]
STILL_LISTED_DAYS = 60
LONG_GAP_DAYS = 365  # shares that come back after this were cancelled and issued again, as with DHFL
# A fall to one of these fractions in one day is taken as a split or bonus issue, not a loss.
FRACTIONS = np.array([1 / 2, 1 / 3, 1 / 4, 1 / 5, 1 / 10, 2 / 3, 2 / 5, 3 / 5])


def download(folder: Path, days: pd.DatetimeIndex) -> None:
    client = httpx.Client(headers=HEADERS, timeout=25, follow_redirects=True)

    def one(day: pd.Timestamp) -> None:
        path = folder / f"{day:%Y%m%d}.csv"
        url = (f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip" if day >= NEW_FORMAT else
               f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{day:%Y}/{day:%b}/cm{day:%d%b%Y}bhav.csv.zip".replace(f"{day:%b}", f"{day:%b}".upper()))
        for attempt in range(3):
            try:
                response = client.get(url)
                if response.status_code == 404:
                    return
                response.raise_for_status()
                archive = zipfile.ZipFile(io.BytesIO(response.content))
                frame = pd.read_csv(archive.open(archive.namelist()[0]), skipinitialspace=True)
                frame.columns = frame.columns.str.strip()
                frame = frame.rename(columns=COLUMNS)
                frame[frame["SERIES"].astype(str).str.strip().isin(["EQ", "BE", "BZ"])].reindex(columns=KEEP).to_csv(path, index=False)
                return
            except (httpx.HTTPError, zipfile.BadZipFile):
                time.sleep(1.5 * (attempt + 1))

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, [d for d in days if not (folder / f"{d:%Y%m%d}.csv").exists()]))


def read(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype={"SYMBOL": str, "ISIN": str})
    frame["DATE"] = pd.Timestamp(path.stem)
    return frame


def adjust(close: pd.Series, before: pd.Series, isin: pd.Series) -> pd.Series:
    """Rewrites earlier prices for splits and bonus issues, so that they do not look like losses."""
    ratio = close / before.where(before > 0)
    nearest = pd.Series(FRACTIONS[np.abs(ratio.to_numpy()[:, None] / FRACTIONS - 1).argmin(axis=1)], index=close.index)
    new_isin = (isin != isin.shift()) & isin.notna() & isin.shift().notna()
    split = (ratio < 0.7) & (((ratio / nearest - 1).abs() < 0.06) | new_isin)
    factor = nearest.where(split, 1.0)
    return close * factor[::-1].cumprod()[::-1].shift(-1).fillna(1.0)


def build(folder: Path) -> pd.DataFrame:
    with ThreadPoolExecutor(8) as pool:
        rows = pd.concat(pool.map(read, sorted(folder.glob("*.csv"))), ignore_index=True)
    rows["SYMBOL"] = rows["SYMBOL"].str.strip()
    # The first files carry no ISIN, so take the symbol's first known one.
    rows["ISIN"] = rows["ISIN"].fillna(rows["SYMBOL"].map(rows.dropna(subset=["ISIN"]).drop_duplicates("SYMBOL").set_index("SYMBOL")["ISIN"]))
    rows["COMPANY"] = rows["ISIN"].str[:7].fillna(rows["SYMBOL"])  # the same through splits and changes of name
    rows = rows.sort_values(["COMPANY", "DATE", "TOTTRDQTY"]).drop_duplicates(["COMPANY", "DATE"], keep="last")
    pause = rows.groupby("COMPANY")["DATE"].diff().dt.days > LONG_GAP_DAYS
    later = pause[::-1].groupby(rows["COMPANY"]).cumsum()[::-1] - pause
    rows["COMPANY"] += later.where(later > 0).map(lambda n: f"-before-{n:.0f}", na_action="ignore").fillna("")
    recent = rows[rows["DATE"] > rows["DATE"].max() - pd.Timedelta(days=STILL_LISTED_DAYS)]
    gone = rows[~rows["COMPANY"].isin(recent["COMPANY"]) & (~rows["SYMBOL"].isin(recent["SYMBOL"]) | rows["COMPANY"].str.contains("-before-")) & rows["ISIN"].str.startswith("INE", na=False)]
    known = pd.read_pickle(PRICES)["close"] if PRICES.exists() else pd.DataFrame()
    kept = []
    for _, one in gone.groupby("COMPANY"):
        turnover = (one["CLOSE"] * one["TOTTRDQTY"]).rolling(RISK_DAYS, min_periods=60).median().max() / 1e7
        if not turnover >= MIN_TURNOVER_CRORE:  # the rule could never have bought it
            continue
        ticker = f"{one['SYMBOL'].iloc[-1]}.NS"
        if ticker in known and known[ticker].loc[one["DATE"].iloc[0]:one["DATE"].iloc[-1]].notna().any():
            continue  # Yahoo does have this period
        adjusted = adjust(one["CLOSE"], one["PREVCLOSE"], one["ISIN"])
        volume = one["TOTTRDQTY"] * one["CLOSE"] / adjusted  # keeps price times volume the same
        kept.append(pd.DataFrame({"symbol": one["SYMBOL"].iloc[-1], "date": one["DATE"].dt.strftime("%Y%m%d"), "close": adjusted.round(3), "volume": volume.round()}))
    result = pd.concat(kept, ignore_index=True)
    result["volume"] = result["volume"].astype("int64")
    return result


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    download(target, pd.bdate_range("2009-01-01", pd.Timestamp.today().normalize() - pd.Timedelta(days=1)))
    table = build(target)
    table.to_csv(OUT, index=False, compression={"method": "gzip", "mtime": 0})
    print(f"{table['symbol'].nunique()} vanished companies, {len(table)} prices, {OUT.stat().st_size / 1e6:.1f} MB")
