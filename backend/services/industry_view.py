"""
One company's industry: where it stands, foreign money, and dated headlines about policy, rivals and the outlook.

Nothing here predicts. Every view about the future is a published headline with its source.
"""
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Optional

import httpx

from services import foreign_money, market_trends
from services.cache_manager import cache_manager
from services.data_fetcher import normalize_ticker
from services.press import SearchPaused, company_names, google_search, mentions, merge_stories, short_name

logger = logging.getLogger(__name__)

DAYS, SHOWN, RIVALS = 60, 6, 5
SAME_STORY = 0.5  # share of the shorter headline's words
NOT_NEWS = re.compile(r"\bNFO\b|index fund|\bto visit\b|\bvisits?\b|stocks to (buy|watch)|shares? (jump|fall|surge|slip|gain|tumble|rise)", re.I)
NEWS_TTL, FAILED_TTL = 6 * 3600, 600
POLICY = r"government|govt|polic|ministr|minister|cabinet|budget|parliament|\bbill\b|\bact\b|\bduty|duties|tariff|\bgst\b|\btax|subsid|scheme|\bpli\b|regulat|\brbi\b|\bsebi\b|\birdai\b|\btrai\b|\bcdsco\b|\busfda\b|\bban|trade deal|\bfta\b|centre\b|\bnorms\b|licen[cs]|tender|reform|approv"
OUTLOOK = r"outlook|forecast|expect|\bmay\b|could|likely|to (grow|reach|hit|rise|fall|double)|demand|growth|\bby 20[2-9]\d|\bfy\d\d|slowdown|headwind|tailwind|opportunit|projected|estimate"
# Words newspapers use, by the start of Yahoo's industry name. The first match wins, so special cases come first.
WORDS = [
    ("Oil & Gas", ["oil", "gas", "refiner", "petrol", "crude"]), ("Drug|Pharmaceutical|Biotech", ["pharma", "drug", "medicine"]), ("Medical Care|Healthcare", ["hospital", "healthcare"]),
    ("Medical|Diagnostics|Health Info", ["medical device", "diagnostic", "healthcare"]), ("Banks", ["bank"]), ("Credit|Mortgage", ["nbfc", "microfinance", "housing finance", "lender"]),
    ("Insurance", ["insurance", "insurer"]), ("Asset Management", ["mutual fund", "asset management", "amc"]), ("Capital Markets|Financial Data", ["broker", "stock exchange", "f&o", "capital market"]),
    ("Information Technology|Software", ["it services", "it sector", "it companies", "software", "tech sector"]), ("Auto|Trucking", ["auto", "vehicle", "ev", "car"]), ("Steel", ["steel"]), ("Aluminum", ["aluminium"]),
    ("Copper", ["copper"]), ("Gold|Other Precious|Luxury", ["gold", "jewellery", "jeweller"]), ("Other Industrial Metals|Metal Fab", ["metal", "mining", "minerals"]), ("Thermal Coal", ["coal"]),
    ("Agricultural Inputs", ["fertiliser", "fertilizer", "agrochemical", "pesticide"]), ("Specialty Chemicals|Chemicals", ["chemical"]), ("Building Materials", ["cement"]), ("Building Products", ["tiles", "pipes", "building material"]),
    ("Textile|Apparel Man", ["textile", "garment", "apparel", "cotton"]), ("Aerospace", ["defence", "defense", "aerospace"]), ("Engineering|Infrastructure|Farm & Heavy", ["infrastructure", "highway", "construction", "capex"]),
    ("Real Estate", ["real estate", "realty", "housing"]), ("Solar|Utilities—Renewable", ["solar", "renewable", "wind energy"]), ("Utilities—Regulated Gas", ["city gas", "natural gas", "cng"]), ("Utilities", ["power", "electricity"]),
    ("Electrical Equipment|Specialty Industrial", ["power equipment", "transformer", "capital goods", "machinery", "electrical"]), ("Telecom|Communication", ["telecom", "5g"]),
    ("Electronic|Semiconductor|Consumer Elec|Computer", ["electronics", "semiconductor", "chip"]), ("Packaged Foods|Confection|Household|Food|Grocery|Beverages—Non", ["fmcg", "food", "sugar", "edible oil"]),
    ("Farm Products", ["agriculture", "crop", "farm", "tea", "rice"]), ("Beverages", ["liquor", "alcohol", "beer"]), ("Tobacco", ["tobacco", "cigarette"]), ("Lodging|Resorts|Travel|Leisure", ["hotel", "tourism", "travel"]),
    ("Restaurants", ["restaurant", "food delivery", "quick commerce"]), ("Internet Retail|Internet Con", ["e-commerce", "quick commerce", "online"]), ("Airlines|Airports", ["airline", "aviation", "airport"]), ("Railroads", ["railway"]),
    ("Marine", ["shipping", "ports"]), ("Integrated Freight", ["logistics", "freight"]), ("Paper|Lumber", ["paper industry", "paper import", "paper mill"]), ("Packaging", ["packaging", "plastic"]),
    ("Education", ["education", "edtech"]), ("Entertainment|Broadcasting|Publishing|Advertising", ["media", "film", "broadcast", "entertainment"]), ("Retail|Department|Discount|Apparel Retail|Footwear|Specialty Retail", ["retail", "footwear"]),
    ("Furnishings", ["consumer durable", "appliance", "air conditioner"]), ("Waste|Pollution", ["waste", "recycling"]), ("Staffing", ["staffing", "jobs", "labour code"]),
]


def search_words(industry: str) -> List[str]:
    for pattern, words in WORDS:
        if re.match(pattern, industry):
            return words
    return [re.split(r"—|&", industry)[0].strip().lower()] if industry else []


def recent(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Known newspapers, newest first. Google sometimes returns stories older than it was asked for."""
    since = str(date.today() - timedelta(days=DAYS))
    return sorted((r for r in rows if r["status"] == "reported" and r["published"][:10] >= since), key=lambda r: r["published"], reverse=True)


def one_each(rows: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    """The same event is reported by many papers under different headlines."""
    kept: List[tuple] = []
    for row in rows:
        words = set(re.findall(r"[a-z0-9]{3,}", row["title"].lower()))
        if words and not any(len(words & w) / min(len(words), len(w)) >= SAME_STORY for _, w in kept):
            kept.append((row, words))
    return [row for row, _ in kept][:limit]


def pick_headlines(rows: List[Dict[str, Any]], words: List[str], topic: str) -> List[Dict[str, Any]]:
    """Known newspapers only, and only headlines that name both the industry and the topic."""
    about = re.compile("|".join(rf"\b{re.escape(w)}{'' if len(w) <= 3 else '[a-z]*'}\b" for w in words), re.I)
    wanted = re.compile(topic, re.I)
    return one_each([r for r in recent(rows) if about.search(r["title"]) and wanted.search(r["title"]) and not NOT_NEWS.search(r["title"])], SHOWN)


def _news(key: str, query: str, pick: Callable[[List[Dict[str, Any]]], List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
    """None means the search failed, which is different from finding nothing."""
    saved = cache_manager.get(key)
    if saved is not None:
        return saved["items"]
    try:
        items: Optional[List[Dict[str, Any]]] = pick(merge_stories(google_search(f"{query} when:{DAYS}d")))
    except (SearchPaused, httpx.HTTPError, ET.ParseError) as error:
        logger.info("Industry news failed: %s", type(error).__name__)
        items = None
    cache_manager.set(key, {"items": items}, ttl=NEWS_TTL if items is not None else FAILED_TTL)
    return items


def _find(ticker: str) -> tuple:
    rows = market_trends.companies()
    row = next((r for r in rows if r["ticker"] == ticker), None)
    if not row or not row["industry"]:
        raise ValueError("The industry of this company is not known.")
    return row, [r for r in rows if r["industry"] == row["industry"]], rows


def get_position(ticker: str) -> Dict[str, Any]:
    row, group, rows = _find(normalize_ticker(ticker))
    try:
        flows = foreign_money.get_flows()
        official = foreign_money.official_industry(row["ticker"], {i["name"] for i in flows["items"]})
        money = next(({**i, "period": flows["period"], "count": flows["count"], "since": flows["since"]} for i in flows["items"] if i["name"] == official), None)
    except ValueError:
        money = None
    own = {"month": row["month"], "year": row["year"], "sales_growth": row["revenue_growth"], "profit_growth": row["eps_growth"], "pe": row["pe"], "roe": row["roe"]}
    return {
        "industry": row["industry"], "company": own, "group": market_trends.describe(row["industry"], group), "market": market_trends.describe("All companies", rows),
        "rank": group.index(row) + 1, "money": money,
        "rivals": [{k: r[k] for k in ("ticker", "name", "market_cap", "year", "revenue_growth", "eps_growth", "pe")} for r in group if r is not row][:RIVALS],
    }


def get_news(ticker: str) -> Dict[str, Any]:
    row, group, _ = _find(normalize_ticker(ticker))
    words = search_words(row["industry"])
    any_word = " OR ".join(f'"{w}"' for w in words[:4])
    key = f"industry_news_v1:{row['industry']}"
    policy = _news(f"{key}:policy", f"India ({any_word}) (government OR policy OR duty OR tariff OR scheme OR ministry OR GST OR regulator)", lambda r: pick_headlines(r, words, POLICY))
    outlook = _news(f"{key}:outlook", f"India ({any_word}) (industry OR sector) (outlook OR forecast OR demand OR growth OR slowdown)", lambda r: pick_headlines(r, words, OUTLOOK))
    seen = {i["url"] for i in policy or []}

    # a very short name, such as BPL, also means other things in headlines
    rivals = [r for r in group if r is not row and len(short_name(r["name"])) > 4][:RIVALS]
    names = {r["ticker"]: company_names(r["ticker"].removesuffix(".NS"), r["name"])["sure"] for r in rivals}

    def about_rivals(stories: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        kept, count = [], {}
        for story in recent(stories):
            rival = next((r for r in rivals if mentions(story["title"], r["ticker"].removesuffix(".NS"), names[r["ticker"]])), None)
            if not rival or story["tag"] == "general" or count.get(rival["ticker"], 0) >= 2:
                continue  # at most two each, so one busy company cannot fill the list
            count[rival["ticker"]] = count.get(rival["ticker"], 0) + 1
            kept.append({**story, "rival": {"ticker": rival["ticker"], "name": rival["name"]}})
        return one_each(kept, SHOWN + 2)

    rival_news: Optional[List[Dict[str, Any]]] = []
    if rivals:
        quoted = " OR ".join(f'"{names[r["ticker"]][0]}"' for r in rivals)
        rival_news = _news(f"rival_news_v1:{row['ticker']}", f"({quoted}) (order OR acquires OR plant OR capacity OR expansion OR launch OR stake OR contract OR results)", about_rivals)
    return {"days": DAYS, "policy": policy, "outlook": None if outlook is None else [i for i in outlook if i["url"] not in seen], "rivals": rival_news}
