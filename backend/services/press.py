"""Press headlines about one company, from newspaper feeds and Google News search."""
import html
import logging
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx

from services import news_store
from services.cache_manager import cache_manager
from services.nse_client import HEADERS, get_all_stocks

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
FEEDS = {
    "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms": "The Economic Times",
    "https://economictimes.indiatimes.com/markets/stocks/news/rssfeeds/2146843.cms": "The Economic Times",
    "https://www.livemint.com/rss/markets": "Mint",
    "https://www.livemint.com/rss/companies": "Mint",
    "https://www.thehindubusinessline.com/markets/feeder/default.rss": "BusinessLine",
    "https://www.business-standard.com/rss/markets-106.rss": "Business Standard",
    "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml": "CNBC TV18",
    "https://www.thehindu.com/business/markets/feeder/default.rss": "The Hindu",
    "https://www.businesstoday.in/rssfeeds/?id=225346": "Business Today",
}
FEED_TTL = 900
SEARCH_TTL = 1800
SEARCH_LIMIT = 95  # Google returns at most 100 stories, so this many means some are missing
TRUSTED = re.compile(
    r"economic times|\bmint\b|livemint|business ?line|business standard|cnbc|the hindu|business today|reuters|bloomberg|"
    r"moneycontrol|ndtv|financial express|times of india|indian express|hindustan times|press information bureau|"
    r"press trust|\bpti\b|\bani\b|forbes|fortune india|the week|telegraph india|deccan|news18|india today", re.I)

TAGS = [
    ("risk", re.compile(
        r"\b(fraud|scam|probe[sd]?|raid(s|ed)?|sebi|cbi|enforcement directorate|investigat\w+|default(s|ed)?|insolvency|"
        r"resign\w*|steps down|downgrad\w+|pledg\w+|penalt\w+|fined|show[- ]cause|lawsuit|recall(s|ed)?|"
        r"whistleblower|bans?|banned|plung\w+|crash\w*|slump\w*|tumbl\w+|52-week low|net loss|profit (falls|drops|declines|slips))\b", re.I)),
    ("results", re.compile(r"\b(q[1-4]|quarter\w*|results?|earnings|profit|revenue|dividend|guidance)\b", re.I)),
    ("deal", re.compile(r"\b(orders?|contracts?|acqui\w+|stake|merger|deal|bags|wins|partnership|joint venture)\b", re.I)),
]
RUMOUR = re.compile(
    r"(\bsources (say|said)\b|[,:\-–|] ?sources?\b|\bin (early |advanced |final )?talks\b|\bsaid to be\b|\breportedly\b|\bmulls?\b|\bmulling\b|"
    r"\bconsider(s|ing) (a |an )?(sale|bid|stake|buy|merg|acqui|list|ipo|sell|rais)|\bweigh(s|ing) (a |an )?(sale|bid|stake|buy|merg|acqui|ipo|sell)|"
    r"\b(may|could|might) (buy|sell|acquire|merge|exit|raise|bid|hive|demerge|spin)\b|\bexploring\b|\beye(s|ing) (stake|acqui|buyout|merger)|"
    r"\brumou?rs?\b|\bspeculation\b)", re.I)
ANSWER = re.compile(r"\b(clarif\w+|den(y|ies|ied)|dismiss\w*|refutes?|rejects?)\b", re.I)
NOISE = re.compile(
    r"(stock price, news|share price today live|live updates|price, quote|market cap [–-]|outlook for the week|discussion on|"
    r"\b(marathon|chess|25k|golf|cricket|football|kabaddi|tournament|athlet\w+)\b)", re.I)
SUFFIX = re.compile(r"[\s,.]+(ltd|limited|corporation|company|co|inc)\.?$", re.I)
# Everyday names that headlines use instead of the registered one.
ALIASES = {
    "RELIANCE": ["RIL", "Reliance Jio", "Reliance Retail"], "HINDUNILVR": ["HUL"], "SBIN": ["SBI", "State Bank of India"], "LT": ["L&T"],
    "BHARTIARTL": ["Airtel"], "LICI": ["LIC", "Life Insurance Corporation"], "M&M": ["Mahindra & Mahindra"], "ETERNAL": ["Zomato", "Blinkit"],
    "INDIGO": ["IndiGo"], "TMPV": ["Tata Motors", "JLR"], "TMCV": ["Tata Motors"], "MARUTI": ["Maruti"], "BAJAJ-AUTO": ["Bajaj Auto"],
}
NOT_A_NAME = {"BSE", "IDEA", "ACE", "CAMS"}  # stock symbols that headlines use with another meaning

_search_lock = threading.Lock()
_search_state = {"last": 0.0, "blocked_until": 0.0}


class SearchPaused(ValueError):
    """Google News is refusing searches for a while."""


def short_name(name: str) -> str:
    name = re.sub(r"\s*\(.*?\)", "", name).strip()
    while SUFFIX.search(name):
        name = SUFFIX.sub("", name)
    return name.strip()


def tag_headline(title: str) -> str:
    return next((tag for tag, pattern in TAGS if pattern.search(title)), "general")


def classify(title: str, source: str) -> str:
    if RUMOUR.search(title) and not ANSWER.search(title):
        return "rumour"
    return "reported" if TRUSTED.search(source) else "other"


def _name_starts() -> Tuple[Counter, Counter]:
    """How many companies share each first word and each first pair of words."""
    ones, twos = Counter(), Counter()
    for meta in get_all_stocks().values():
        words = short_name(meta["name"]).lower().split()
        ones[" ".join(words[:1])] += 1
        twos[" ".join(words[:2])] += 1
    return ones, twos


def company_names(symbol: str, name: str) -> Dict[str, List[str]]:
    """'sure' names identify the company on their own; 'hint' names only inside a search already made for it."""
    short = short_name(name)
    ones, twos = _name_starts()
    words = short.split()
    sure, hint = [short, *ALIASES.get(symbol, [])], []
    if len(words) > 2 and all(len(w) > 3 and w.isalpha() for w in words[:2]) and twos[" ".join(words[:2]).lower()] == 1:
        sure.append(" ".join(words[:2]))
    if words and len(words[0]) > 4 and ones[words[0].lower()] == 1:
        hint.append(words[0])
    return {"sure": list(dict.fromkeys(sure)), "hint": hint}


def mentions(title: str, symbol: str, names: List[str]) -> bool:
    if len(symbol) > 2 and symbol not in NOT_A_NAME and re.search(rf"(?<![\w&-]){re.escape(symbol)}(?![\w&-])", title):
        return True
    for name in names:
        # short all-capital names such as LIC must match exactly, or they hit ordinary words
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", title, 0 if name.isupper() else re.I):
            return True
    return False


def _when(text: str) -> Optional[datetime]:
    for parse in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            value = parse(text.strip())
            return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(IST)
        except (TypeError, ValueError):
            continue
    return None


def parse_feed(xml: bytes, source: Optional[str] = None) -> List[Dict[str, Any]]:
    entries = []
    for item in ET.fromstring(xml).findall(".//item"):
        title = html.unescape(item.findtext("title") or "").strip()
        paper = source or (item.findtext("source") or "").strip()
        url = (item.findtext("link") or "").strip()
        if paper and title.endswith(f" - {paper}"):
            title = title[: -len(paper) - 3].strip()
        published = _when(item.findtext("pubDate") or "")
        if published and title and url.startswith("https://") and not NOISE.search(title):
            about = "" if "news.google.com" in url else re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(item.findtext("description") or ""))).strip()
            entries.append({"title": title, "source": paper, "url": url, "published": published.isoformat(timespec="seconds"), "about": about[:400]})
    return entries


def _read_paper(feed: Tuple[str, str]) -> bool:
    url, source = feed
    try:
        response = httpx.get(url, headers=HEADERS, timeout=10, follow_redirects=True)
        response.raise_for_status()
        news_store.save("", parse_feed(response.content, source))
        return True
    except (httpx.HTTPError, ET.ParseError) as error:
        logger.info("Newspaper feed from %s failed: %s", source, type(error).__name__)
        return False


def collect_papers() -> List[str]:
    """Save what the newspapers published lately. Returns the papers that did not answer."""
    failed = cache_manager.get("press_feeds_v1")
    if failed is None:
        with ThreadPoolExecutor(max_workers=5) as pool:
            done = list(pool.map(_read_paper, FEEDS.items()))
        failed = sorted({source for source, ok in zip(FEEDS.values(), done) if not ok})
        cache_manager.set("press_feeds_v1", failed, ttl=FEED_TTL)
    return failed


def _google(names: List[str], start: date, stop: date) -> List[Dict[str, Any]]:
    quoted = " OR ".join(f'"{n}"' for n in names[:3])
    query = (f"({quoted}) (shares OR stock OR results OR profit OR order OR stake OR deal OR talks OR SEBI OR brokerage) "
             f"after:{start - timedelta(days=1)} before:{stop}")
    return google_search(query)


def google_search(query: str) -> List[Dict[str, Any]]:
    with _search_lock:  # one search at a time, spaced out, because Google refuses quick bursts
        if time.time() < _search_state["blocked_until"]:
            raise SearchPaused("Google News is refusing searches for now.")
        time.sleep(max(0.0, _search_state["last"] + 1 - time.time()))
        try:
            response = httpx.get("https://news.google.com/rss/search", timeout=12, follow_redirects=True,
                                 params={"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
        finally:
            _search_state["last"] = time.time()
        if response.status_code in (429, 503):
            _search_state["blocked_until"] = time.time() + 600
            raise SearchPaused("Google News is refusing searches for now.")
    response.raise_for_status()
    return parse_feed(response.content)


def _months(start: date, stop: date) -> List[Tuple[date, date]]:
    parts = []
    while start < stop:
        end = min((start.replace(day=1) + timedelta(days=32)).replace(day=1), stop)
        parts.append((start, end))
        start = end
    return parts


def search_window(ticker: str, names: List[str], start: date, stop: date) -> None:
    """Search one period and save it. A finished period is never searched again."""
    if news_store.was_searched(ticker, str(start), str(stop)):
        return
    key = f"press_search_v1:{ticker}:{start}:{stop}"
    if cache_manager.get(key):
        return
    found = _google(names, start, stop)
    news_store.save(ticker, found)
    if len(found) >= SEARCH_LIMIT and (stop - start).days > 31:
        for part in _months(start, stop):
            news_store.save(ticker, _google(names, *part))
    if stop < date.today() - timedelta(days=2):
        news_store.mark_searched(ticker, str(start), str(stop))
    cache_manager.set(key, True, ttl=SEARCH_TTL)


def _words(title: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 2}


def similar(a: set, b: set) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) > 0.55


def merge_stories(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One entry per story, led by a known newspaper, with the number of others that carried it."""
    kept: List[Dict[str, Any]] = []
    for row in sorted(rows, key=lambda r: (not TRUSTED.search(r["source"]), r["published"])):
        words, day = _words(row["title"]), datetime.fromisoformat(row["published"])
        match = next((k for k in kept if abs((k["day"] - day).days) <= 3 and similar(words, k["words"])), None)
        if match:
            match["others"].add(row["source"])
        elif words:
            kept.append({**row, "words": words, "day": day, "others": set()})
    return [{
        **{f: k[f] for f in news_store.FIELDS}, "status": classify(k["title"], k["source"]), "tag": tag_headline(k["title"]),
        "also_in": len(k["others"] - {k["source"]}),
    } for k in kept]


def get_press(ticker: str, name: str, start: date, stop: date) -> Dict[str, Any]:
    """Stories from start up to, but not including, stop."""
    symbol = ticker.removesuffix(".NS").removesuffix(".BO")
    names = company_names(symbol, name)
    problems = []
    if stop > date.today():
        failed = collect_papers()
        if len(failed) > 3:
            problems.append("Several newspaper feeds did not answer.")
    try:
        search_window(ticker, names["sure"], start, stop)
    except (SearchPaused, httpx.HTTPError, ET.ParseError) as error:
        logger.info("Google News search failed: %s", type(error).__name__)
        problems.append("Google News is not answering, so some press stories may be missing. Try again in 10 minutes.")
    period = (str(start), str(stop))
    rows = [r for r in news_store.load(ticker, *period) if mentions(r["title"], symbol, names["sure"] + names["hint"])]
    rows += [r for r in news_store.load("", *period) if mentions(r["title"], symbol, names["sure"])]
    return {"items": merge_stories(rows), "problems": problems}
