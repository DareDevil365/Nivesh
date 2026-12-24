"""Short rule-based strengths and cautions."""
from typing import Any, Dict, List, Tuple


def generate_pros_and_cons(data: Dict[str, Any]) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Generates Screener.in-style rule-based Pros and Cons from actual non-null data."""
    pros = []
    cons = []
    
    pe = data.get("pe")
    pb = data.get("pb")
    roe = data.get("roe")
    roce = data.get("roce")
    debt_equity = data.get("debt_equity")
    div_yield = data.get("div_yield")
    rev_growth = data.get("revenue_growth_yoy")
    promoter_holding = data.get("promoter_holding")
    pledged_pct = data.get("pledged_shares_pct")
    interest_coverage = data.get("interest_coverage")

    # PROS
    if debt_equity is not None:
        if debt_equity == 0.0:
            pros.append({"text": "Company has no debt", "rule": "zero_debt"})
        elif debt_equity < 0.3:
            pros.append({"text": f"Low debt-to-equity ratio of {debt_equity:.2f}", "rule": "low_debt"})
        
    if roe is not None:
        if roe > 20.0:
            pros.append({"text": f"Delivers outstanding Return on Equity ({roe:.1f}%)", "rule": "high_roe"})
        elif roe > 15.0:
            pros.append({"text": f"Good Return on Equity ({roe:.1f}%) track record", "rule": "good_roe"})
        
    if roce is not None and roce > 20.0:
        pros.append({"text": f"High Return on Capital Employed ({roce:.1f}%)", "rule": "high_roce"})
        
    if div_yield is not None and div_yield > 2.0:
        pros.append({"text": f"Healthy dividend yield of {div_yield:.1f}%", "rule": "good_dividend"})
        
    if rev_growth is not None and rev_growth > 15.0:
        pros.append({"text": f"Sales in the latest quarter were {rev_growth:.0f}% higher than a year before", "rule": "high_growth"})

    if promoter_holding is not None and promoter_holding > 60.0:
        pros.append({"text": f"High promoter holding at {promoter_holding:.1f}%", "rule": "high_promoter"})

    # CONS
    if pe is not None and pe > 30.0:
        cons.append({"text": f"Trading at an elevated P/E multiple of {pe:.1f}x", "rule": "high_pe"})
        
    if pb is not None and pb > 6.0:
        cons.append({"text": f"High Price-to-Book value ratio of {pb:.1f}x", "rule": "high_pb"})

    if debt_equity is not None and debt_equity > 1.2:
        cons.append({"text": f"Elevated debt-to-equity ratio of {debt_equity:.2f}", "rule": "high_debt"})
        
    if interest_coverage is not None and interest_coverage < 2.0:
        cons.append({"text": f"Low interest coverage ratio of {interest_coverage:.1f}x", "rule": "low_coverage"})
        
    if pledged_pct is not None and pledged_pct > 5.0:
        cons.append({"text": f"Promoter pledged shares stand at {pledged_pct:.1f}%", "rule": "pledged_risk"})

    if promoter_holding is not None and promoter_holding < 30.0 and promoter_holding > 0:
        cons.append({"text": f"Low promoter holding of {promoter_holding:.1f}%", "rule": "low_promoter"})

    if div_yield is not None and div_yield == 0.0:
        cons.append({"text": "Company does not currently pay a dividend", "rule": "no_dividend"})

    return pros, cons

