"""
Forensic accounting metrics, computed only from reported annual statements.

If any input is missing the metric is returned as unavailable with a reason.
Nothing here is estimated.
"""
from typing import Any, Dict, List, Optional

BENEISH_THRESHOLD = -1.78
FINANCIAL_SECTORS = {"financial services", "financials"}
FINANCIALS_REASON = (
    "Not meaningful for banks and other financial companies, whose balance sheets work differently."
)


def _unavailable(reason: str) -> Dict[str, Any]:
    return {"available": False, "score": None, "status": "unavailable", "description": reason}


def _missing(year: Dict[str, Any], fields: List[str]) -> List[str]:
    return [f.replace("_", " ") for f in fields if year.get(f) is None]


def compute_altman_z(year: Dict[str, Any]) -> Dict[str, Any]:
    """
    Altman Z''-Score, the version for non-manufacturers and emerging markets:
    6.56 WC/TA + 3.26 RE/TA + 6.72 EBIT/TA + 1.05 book equity/total liabilities.
    Above 2.6 is safe, below 1.1 is distress.
    """
    missing = _missing(year, [
        "current_assets", "current_liabilities", "retained_earnings",
        "ebit", "equity", "total_assets", "total_liabilities",
    ])
    if missing:
        return _unavailable(f"Not reported in the data source: {', '.join(missing)}.")
    ta, tl = year["total_assets"], year["total_liabilities"]
    if ta <= 0 or tl <= 0:
        return _unavailable("Total assets or liabilities are not positive.")

    score = round(
        6.56 * (year["current_assets"] - year["current_liabilities"]) / ta
        + 3.26 * year["retained_earnings"] / ta
        + 6.72 * year["ebit"] / ta
        + 1.05 * year["equity"] / tl,
        2,
    )
    if score > 2.6:
        zone, status, desc = "Safe Zone", "positive", "Low probability of financial distress."
    elif score >= 1.1:
        zone, status, desc = "Grey Zone", "neutral", "Moderate solvency margin. Watch working capital and debt."
    else:
        zone, status, desc = "Distress Zone", "negative", "Elevated solvency risk on the latest balance sheet."
    return {
        "available": True, "score": score, "zone": zone, "status": status,
        "description": desc, "as_of": year["date"],
    }


def compute_beneish_m(curr: Dict[str, Any], prev: Dict[str, Any]) -> Dict[str, Any]:
    """Eight-variable Beneish M-Score. Above -1.78 suggests possible earnings manipulation."""
    fields = [
        "revenue", "cogs", "receivables", "current_assets", "ppe", "total_assets",
        "depreciation", "sga", "current_liabilities", "net_income", "operating_cash_flow",
    ]
    # Prior-year profit and cash flow are not part of the formula
    missing = _missing(curr, fields) + [f"prior-year {m}" for m in _missing(prev, fields[:-2])]
    # No long-term debt row in either year means none was reported; in only one year it is a gap
    if (curr.get("long_term_debt") is None) != (prev.get("long_term_debt") is None):
        missing.append("long term debt")
    if missing:
        return _unavailable(f"Not reported in the data source: {', '.join(missing)}.")

    def gross_margin(y): return (y["revenue"] - y["cogs"]) / y["revenue"]
    def soft_assets(y): return 1 - (y["current_assets"] + y["ppe"]) / y["total_assets"]
    def dep_rate(y): return y["depreciation"] / (y["depreciation"] + y["ppe"])
    def leverage(y): return (y["current_liabilities"] + (y.get("long_term_debt") or 0.0)) / y["total_assets"]

    try:
        components = {
            "DSRI": (curr["receivables"] / curr["revenue"]) / (prev["receivables"] / prev["revenue"]),
            "GMI": gross_margin(prev) / gross_margin(curr),
            "AQI": soft_assets(curr) / soft_assets(prev),
            "SGI": curr["revenue"] / prev["revenue"],
            "DEPI": dep_rate(prev) / dep_rate(curr),
            "SGAI": (curr["sga"] / curr["revenue"]) / (prev["sga"] / prev["revenue"]),
            "LVGI": leverage(curr) / leverage(prev),
            "TATA": (curr["net_income"] - curr["operating_cash_flow"]) / curr["total_assets"],
        }
    except ZeroDivisionError:
        return _unavailable("A reported value is zero, so year-on-year ratios can't be computed.")

    c = components
    score = round(
        -4.84 + 0.920 * c["DSRI"] + 0.528 * c["GMI"] + 0.404 * c["AQI"] + 0.892 * c["SGI"]
        + 0.115 * c["DEPI"] - 0.172 * c["SGAI"] + 4.679 * c["TATA"] - 0.327 * c["LVGI"],
        2,
    )
    flagged = score > BENEISH_THRESHOLD
    return {
        "available": True,
        "score": score,
        "flagged": flagged,
        "status": "negative" if flagged else "positive",
        "description": (
            "Above the -1.78 threshold. This is a prompt to read the accounts, not proof of manipulation."
            if flagged else "Below the -1.78 threshold, so the model does not flag manipulation."
        ),
        "components": {k: round(v, 3) for k, v in components.items()},
        "as_of": curr["date"],
    }


def compute_cash_conversion_cycle(year: Dict[str, Any]) -> Dict[str, Any]:
    """Days of inventory + receivables - payables, using year-end balances."""
    missing = _missing(year, ["revenue", "cogs", "receivables", "payables"])
    if missing or not year["revenue"] or not year["cogs"]:
        reason = f"Not reported in the data source: {', '.join(missing) or 'revenue or cost of sales'}."
        return {"available": False, "ccc_days": None, "description": reason}
    # Service companies report no inventory row
    dio = (year.get("inventory") or 0.0) / year["cogs"] * 365
    dso = year["receivables"] / year["revenue"] * 365
    dpo = year["payables"] / year["cogs"] * 365
    return {
        "available": True,
        "ccc_days": round(dio + dso - dpo, 1),
        "dio_days": round(dio, 1),
        "dso_days": round(dso, 1),
        "dpo_days": round(dpo, 1),
        "as_of": year["date"],
    }


def _promoter_pledge(pledged_pct: Optional[float]) -> Dict[str, Any]:
    if pledged_pct is None:
        return {
            "available": False, "pledged_pct": None, "label": "Unavailable", "status": "unavailable",
            "description": "The data source does not report pledged shares. Check the NSE shareholding filing.",
        }
    if pledged_pct > 25.0:
        label, status = "High Promoter Pledge Risk", "negative"
    elif pledged_pct > 5.0:
        label, status = "Moderate Promoter Pledge", "neutral"
    else:
        label, status = "Low Promoter Pledge", "positive"
    return {
        "available": True, "pledged_pct": pledged_pct, "label": label, "status": status,
        "description": f"{pledged_pct}% of the promoter holding is pledged.",
    }


def compute_forensic_metrics(profile: Dict[str, Any], years: List[Dict[str, Any]]) -> Dict[str, Any]:
    """`years` is get_annual_statements()["years"], newest first."""
    # Yahoo sometimes lists a year with only a few figures; those can't be the basis year
    usable = [y for y in years if y.get("total_assets") is not None and y.get("net_income") is not None]

    if (profile.get("sector") or "").lower() in FINANCIAL_SECTORS:
        altman = _unavailable(FINANCIALS_REASON)
        beneish = _unavailable(FINANCIALS_REASON)
        ccc = {"available": False, "ccc_days": None, "description": FINANCIALS_REASON}
    elif not usable:
        reason = "No annual statements are available for this company."
        altman, beneish = _unavailable(reason), _unavailable(reason)
        ccc = {"available": False, "ccc_days": None, "description": reason}
    else:
        altman = compute_altman_z(usable[0])
        ccc = compute_cash_conversion_cycle(usable[0])
        beneish = (
            compute_beneish_m(usable[0], usable[1]) if len(usable) > 1
            else _unavailable("Needs two years of statements.")
        )

    return {
        "ticker": profile.get("ticker"),
        "altman_z": altman,
        "beneish_m": beneish,
        "cash_conversion_cycle": ccc,
        "promoter_pledge": _promoter_pledge(profile.get("pledged_shares_pct")),
    }
