"""
Which large funds and insurers own what, from the shareholding files companies send to the NSE every quarter.

A company must name each public holder above 1%. Smaller holdings are not named, and the files arrive
up to three weeks after the quarter ends, so this shows who owns a share, not what they are doing today.
"""
import logging
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import Any, Dict, List, Optional

from services import local_store, nse_client
from services.market_table import get_market_table
from services.nse_client import number, parse_date

logger = logging.getLogger(__name__)

KIND = "big_holders_v1"
NAME, SHARE = "NameOfTheShareholder", "ShareholdingAsAPercentageOfTotalNumberOfShares"
MIN_PCT = 1.0
KEPT_PCT = 0.995  # a holding written as 1.00% may be stored as 0.0099...
SCAN_FIRST = 500
PAUSE = 2
RECHECK = 24 * 3600
MIN_STOCKS = 4  # an investor needs this many named holdings to be listed
# Funds, insurers and other institutions only. Private people are left out.
TYPES = (
    ("Mutual fund", re.compile(r"MutualFunds", re.I)), ("Insurer", re.compile(r"InsuranceCompanies", re.I)),
    ("Pension fund", re.compile(r"ProvidentFunds", re.I)), ("Foreign fund", re.compile(r"ForeignPortfolio|SovereignWealth(?!.*Domestic)|OtherInstitutionsForeign|ForeignVenture", re.I)),
    ("Foreign company", re.compile(r"ForeignDirect|ForeignCompan|OverseasCorporate", re.I)),
    ("Indian institution", re.compile(r"AlternateInvestment|AlternativeInvestment|VentureCapital|Banks|OtherInstitutionsDomestic|OtherFinancialInstitutions|NBFC", re.I)),
)
GROUPED = ("Mutual fund", "Insurer", "Pension fund")  # their many schemes are added together under the company's name
PENSION = "National Pension System"  # one trust owns all its schemes, and each file names a different one first
TWO_WORDS = {"aditya", "canara", "mirae", "motilal", "life", "max", "tata", "star", "franklin", "baroda", "bajaj", "new", "general", "national", "white", "bank", "pgim", "icici", "parag"}
SHORT = {"SBI", "HDFC", "ICICI", "UTI", "DSP", "LIC", "HSBC", "PGIM", "NPS", "ITI", "JM", "AIA", "LLP", "LLC", "PLC", "II", "III", "IV", "ETF", "UK", "US", "USA", "EM", "MSCI"}

_scanning = threading.Lock()


def _pretty(name: str) -> str:
    return " ".join(w if w in SHORT else w.capitalize() for w in name.upper().split())


def investor(name: str, kind: str) -> str:
    """One name for all schemes of a fund house. Foreign funds keep their full name, since many start alike."""
    name = re.sub(r"\s+", " ", name).strip(" .-")
    if kind not in GROUPED:
        if re.match(r"vanguard\b", name, re.I):
            return "Vanguard"
        if re.match(r"government pension fund global", name, re.I):
            return "Government Pension Fund Global (Norway)"
        return _pretty(re.sub(r"\s*(-\s*odi|a/c.*)$", "", name, flags=re.I))
    name = re.sub(r"^the\s+", "", name, flags=re.I)
    if kind == "Pension fund":
        return PENSION if re.search(r"\bnps\b|pension", name, re.I) else _pretty(name)
    if re.match(r"cpse\b", name, re.I):
        return "Nippon Mutual Fund"  # it runs the government companies fund
    words = re.split(r"[\s-]+", name)
    if " ".join(words[:3]).lower() == "life insurance corporation" or words[0].lower() in ("lic", "lici"):
        return "LIC Mutual Fund" if kind == "Mutual fund" else "LIC (Life Insurance Corporation)"
    house = " ".join(words[: 2 if words[0].lower() in TWO_WORDS else 1])
    return f"{_pretty(house)} {'Mutual Fund' if kind == 'Mutual fund' else 'Life' if re.search(r'life', name, re.I) and 'life' not in house.lower() else ''}".strip()


def parse_holders(xml: bytes) -> List[Dict[str, Any]]:
    """Institutions named in one file, with their percent of the company."""
    names: Dict[str, str] = {}
    shares: Dict[str, float] = {}
    for element in ET.fromstring(xml):
        tag = element.tag.rsplit("}", 1)[-1]
        if tag not in (NAME, SHARE):
            continue
        # a name and its share have paired references: "D_X_Context15" and "X_Context15", or "X001D" and "X001I" in older files
        ref = re.sub(r"(?<=\d)[DI]$", "", re.sub(r"^[DI]_", "", element.get("contextRef") or ""))
        if tag == NAME:
            names[ref] = (element.text or "").strip()
        elif (value := number(element.text)) is not None:
            shares.setdefault(ref, value)
    whole = max((v for k, v in shares.items() if re.match(r"(PublicShareholding|ShareholdingOfPromoterAndPromoterGroup)(_|I|$)", k)), default=0)
    scale = 100 if whole <= 1.01 else 1
    found: Dict[tuple, float] = defaultdict(float)
    for ref, name in names.items():
        kind = next((label for label, pattern in TYPES if pattern.search(ref)), None)
        pct = shares.get(ref, 0) * scale
        if kind and name and KEPT_PCT <= pct <= 100:
            found[investor(name, kind), kind] += pct
    return [{"name": n, "kind": k, "pct": round(p, 2)} for (n, k), p in sorted(found.items(), key=lambda i: -i[1])]


def compare(now: List[Dict[str, Any]], before: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Adds each holder's change since the file before. Someone not named then may have held just under 1%."""
    if before is None:
        return [{**h, "before": None, "change": "unknown"} for h in now]
    old = {(h["name"], h["kind"]): h["pct"] for h in before}
    rows = []
    for holder in now:
        was = old.pop((holder["name"], holder["kind"]), None)
        move = None if was is None else holder["pct"] - was
        rows.append({**holder, "before": was, "change": "new" if move is None else "more" if move >= 0.1 else "less" if move <= -0.1 else "same"})
    return rows + [{"name": n, "kind": k, "pct": None, "before": p, "change": "gone"} for (n, k), p in old.items()]


def get_holders(ticker: str) -> Dict[str, Any]:
    """The latest file beside the quarter before. Each file is downloaded once."""
    symbol = nse_client.bare_symbol(ticker)
    saved = local_store.get(KIND, symbol)
    if saved and time.time() - saved["checked"] < RECHECK:
        return saved
    files: Dict[str, str] = {}
    for row in nse_client.get_shareholding_files(symbol):  # newest first, so a corrected file wins
        end = (parse_date(row.get("date")) or "")[:10]
        if end[5:] in ("03-31", "06-30", "09-30", "12-31") and (row.get("xbrl") or "").endswith(".xml"):
            files.setdefault(end, row["xbrl"])
    ends = sorted(files, reverse=True)[:2]
    if not ends:
        raise ValueError("The NSE has no readable shareholding file for this company.")
    if saved and saved["quarter"] == ends[0]:
        return local_store.put(KIND, {**{k: v for k, v in saved.items() if k not in ("id", "saved_at")}, "checked": time.time()}, symbol)
    try:
        now = parse_holders(nse_client.download_filing(files[ends[0]]))
        before = parse_holders(nse_client.download_filing(files[ends[1]])) if len(ends) > 1 else None
    except ET.ParseError as error:
        raise ValueError("The shareholding file could not be read.") from error
    return local_store.put(KIND, {"quarter": ends[0], "previous": ends[1] if len(ends) > 1 else None, "holders": compare(now, before), "checked": time.time()}, symbol)


def scan_market() -> None:
    """Reads the largest companies slowly in the background. What is already read is not downloaded again."""
    if not _scanning.acquire(blocking=False):
        return
    try:
        failures = 0
        for row in get_market_table()[:SCAN_FIRST]:
            saved = local_store.get(KIND, nse_client.bare_symbol(row["ticker"]))
            if saved and time.time() - saved["checked"] < 7 * RECHECK:
                continue
            try:
                get_holders(row["ticker"])
                failures = 0
            except Exception as error:
                logger.info("Holders of %s were not read: %s", row["ticker"], type(error).__name__)
                failures += 1
                if failures >= 10:
                    raise ValueError("the NSE is not answering") from error
            time.sleep(PAUSE)
    except Exception as error:
        logger.warning("Reading big holders stopped: %s", error)
    finally:
        _scanning.release()


def keep_scanning() -> None:
    while True:
        scan_market()
        time.sleep(6 * 3600)


def get_portfolios() -> Dict[str, Any]:
    """Every named holding, turned round to show each investor's shares, by value."""
    table = {nse_client.bare_symbol(r["ticker"]): r for r in get_market_table()}
    largest = {nse_client.bare_symbol(r["ticker"]) for r in get_market_table()[:SCAN_FIRST]}
    books: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    quarters, read = [], 0
    for company in local_store.every(KIND):
        row = table.get(company["id"])
        if not row or company["id"] not in largest:
            continue
        read += 1
        quarters.append(company["quarter"])
        for holder in company["holders"]:
            books[holder["name"], holder["kind"]].append({
                "ticker": row["ticker"], "name": row["name"], "industry": row["industry"] or row["sector"], "pct": holder["pct"], "before": holder["before"], "change": holder["change"],
                "value_crore": round(row["market_cap"] * (holder["pct"] or 0) / 100 / 1e7),
            })
    investors = []
    for (name, kind), shares in books.items():
        held = [s for s in shares if s["pct"]]
        if len(held) < MIN_STOCKS:
            continue
        total = sum(s["value_crore"] for s in held)
        by_industry: Dict[str, float] = defaultdict(float)
        for share in held:
            by_industry[share["industry"]] += share["value_crore"]
        investors.append({
            "name": name, "kind": kind, "count": len(held), "value_crore": total, "shares": sorted(shares, key=lambda s: -s["value_crore"]),
            "industries": [{"name": n, "pct": round(v / total * 100)} for n, v in sorted(by_industry.items(), key=lambda i: -i[1])[:6]] if total else [],
        })
    return {"investors": sorted(investors, key=lambda i: -i["value_crore"])[:60], "read": read, "to_read": min(SCAN_FIRST, len(table)),
            "quarter": max(set(quarters), key=quarters.count) if quarters else None}
