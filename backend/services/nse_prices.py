"""
The NSE's own end-of-day price file, used beside Yahoo: it fills recent days Yahoo missed and
checks the days Yahoo has. The file for a day appears in the evening and needs no key.
"""
import io
import logging
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Optional

import httpx
import pandas as pd

from services.nse_client import HEADERS

logger = logging.getLogger(__name__)

URL = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{:%Y%m%d}_F_0000.csv.zip"
DAYS = 8
TOLERANCE = 0.005
MAX_GAP_MOVE = 0.21  # a bigger move on an unconfirmed last day may be a split, so it is not filled


def read_file(content: bytes) -> pd.DataFrame:
    """Close and volume of main-board stocks, by Yahoo ticker."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        frame = pd.read_csv(archive.open(archive.namelist()[0]), usecols=["TckrSymb", "SctySrs", "ClsPric", "TtlTradgVol"])
    frame = frame[frame["SctySrs"].isin(["EQ", "BE", "BZ"])].drop_duplicates("TckrSymb")
    frame.index = frame["TckrSymb"] + ".NS"
    return frame[["ClsPric", "TtlTradgVol"]].rename(columns={"ClsPric": "close", "TtlTradgVol": "volume"})


def _download(day: pd.Timestamp) -> Optional[pd.DataFrame]:
    try:
        response = httpx.get(URL.format(day), headers=HEADERS, timeout=20)
        response.raise_for_status()
        return read_file(response.content)
    except (httpx.HTTPError, zipfile.BadZipFile, ValueError, KeyError, IndexError) as error:
        logger.info("No NSE price file for %s: %s", day.date(), type(error).__name__)
        return None


def merge(close: pd.DataFrame, volume: pd.DataFrame, files: Dict[pd.Timestamp, pd.DataFrame]) -> Dict[str, Any]:
    """
    Yahoo prices win wherever they exist. Yahoo restates old prices for splits and dividends, so a
    filled price is scaled by the Yahoo/NSE ratio of the day before, and only if the next day agrees.
    """
    close, volume = close.copy(), volume.copy()
    days = sorted(day for day in files if day in close.index)
    official = pd.DataFrame({day: files[day]["close"] for day in days}).T.reindex(columns=close.columns)
    ratio = close.loc[days] / official
    compared = int(ratio.notna().sum().sum())
    level = ratio.ffill().bfill()
    # Restating moves a whole run of days together, so only a one-off difference is a disagreement.
    differ = int(((ratio / level.median() - 1).abs() > TOLERANCE).sum().sum())
    filled = 0
    for i, day in enumerate(days):
        if i == 0:
            continue
        gap = close.loc[day].isna() & official.loc[day].notna()
        before = ratio.iloc[:i].ffill().iloc[-1]
        after = ratio.iloc[i + 1:].bfill().iloc[0] if i + 1 < len(days) else pd.Series(float("nan"), index=close.columns)
        previous = official.iloc[:i].ffill().iloc[-1]
        calm = (official.loc[day] / previous - 1).abs() < MAX_GAP_MOVE
        agrees = ((after / before - 1).abs() <= TOLERANCE) | (after.isna() & calm)
        use = gap & before.notna() & agrees
        close.loc[day, use] = (official.loc[day] * before)[use].astype("float32")
        volume.loc[day, use] = files[day]["volume"].reindex(close.columns)[use].astype("float32")
        filled += int(use.sum())
    return {"close": close, "volume": volume,
            "check": {"compared": compared, "differ": differ, "filled": filled, "days": len(days)}}


def fill_and_check(data: Dict[str, pd.DataFrame]) -> Dict[str, Any]:
    days = list(data["close"].index[-DAYS:])
    with ThreadPoolExecutor(max_workers=3) as pool:
        files = {day: frame for day, frame in zip(days, pool.map(_download, days)) if frame is not None}
    if len(files) < 2:
        return {**data, "check": None}
    return merge(data["close"], data["volume"], files)
