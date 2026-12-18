import re

MARKETS = ("India", "Brazil", "Indonesia", "Japan", "Mexico", "United States", "Latin America", "South Korea", "Saudi Arabia")
DEMAND="TapMind brings programmatic demand alongside direct budgets from agencies and brands."

def clean(s):
    return re.sub(r"\W+"," ",s.casefold()).strip()

def case_hook(case):
    content=case["_text"]
    scope = case["scope"]
    monetization=case["monetization"]
    acquisition=case["acquisition"]
    matched_markets=[m for m in MARKETS if re.search(r"\b"+re.escape(m)+r"\b",content,re.I)]
    if monetization and re.search(r"fill rate|\beCPM\b|ad (?:revenue|yield)",content,re.I):
        market=next(iter(matched_markets),None)
        if "India" in matched_markets:
            market="India"
        market = "the US" if market=="United States" else market
        fmt = next((label for pattern,label in ((r"rewarded (?:video|ad)","rewarded video"),(r"native ad","native"),(r"interstitial","interstitial"),(r"banner","banner")) if re.search(pattern,content,re.I)),None)
        if market and fmt:
            return ("Regional yield",f"The partner case study describes {fmt} and mentions {market}. It is historical, and the source may discuss formats and markets in aggregate.",f"I saw the work {scope} did on ad monetization across markets. If {market} is still a priority, I’d be interested in where extra demand could lift yield on placements like {fmt} without increasing ad frequency. {DEMAND} Would you be open to 15 minutes to compare where we could improve fill and net revenue per request?")
        if re.search(r"mediat|bidding|auction",content,re.I):
            return ("Improve auction yield",f"A partner case study reported historical monetization results for {scope}. It does not establish the live stack.",f"I read how {scope} improved fill by bringing more competition to markets where demand was thin. I’d be curious where that still matters today. {DEMAND} Would you be open to 15 minutes to compare where we could add demand you don’t already see?" if re.search(r"underserved|less mature|low.fill|demand was",content,re.I) else f"I saw the earlier work {scope} did on auction yield. Is there a market where getting more bids on the requests you already have would matter more than raising floors? {DEMAND} Open to 15 minutes to compare?")
    if acquisition:
        if re.search(r"reengag|lapsed|former players|redownload",content,re.I):
            return ("Returning-player payback","The source documents re-acquisition, not in-app ad performance. Better ad yield is a proposed opportunity, not a finding.",f"I liked how {scope} used acquisition campaigns to bring former players back. Once those players return, could their existing ad impressions do more to cover the cost of winning them back? {DEMAND} Open to 15 minutes to see where that might make sense?")
        if re.search(r"on.device|install|user acquisition|payback",content,re.I):
            return ("Acquisition payback","The source measures user acquisition. No ad revenue uplift or current stack was verified.",f"I saw the work on growing installs for {scope}. If payback is a priority, one lever worth a look is what each existing ad request earns, not how many ads players see. {DEMAND} Would you be open to 15 minutes to compare where that could help?")
    return None

def suggest(identity,evidence):
    if not identity:
        return None
    for case in sorted(evidence,key=lambda x:(x["monetization"],x["exact_app"],x["date"] or ""), reverse=True):
        idea=case_hook(case)
        if idea:
            return {"angle":idea[0],"why":idea[1],"opener":idea[2],"source":case["source"],"level":"evidence_based"}
    if identity["ads_disclosed"]:
        return {"angle":"Qualify first","why":"The store discloses ads, but the research did not verify a market, ad format or relevant monetization result.","opener":f"Which ad format in {identity['app']} would you most like to get more revenue from without showing users more ads?","source":identity["source"],"level":"qualification"}
    return None
