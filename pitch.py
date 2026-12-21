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
        if case.get("read_mode") in ("page text","article extract") and re.search(r"payback time|payback period|time to (?:payback|break even)|recoup",content,re.I):
            return ("Acquisition payback",
                    f"The article describes how {scope} assessed acquisition payback. It does not establish ad yield or the current mediation setup.",
                    f"I read about how {scope} tracks acquisition payback. One thing worth looking at is whether the ads players already see could recover more of that cost, without changing ad frequency. {DEMAND} Open to 15 minutes to compare net revenue per ad request?")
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

def trend_snapshot(weeks, today=None):
    """Compare four complete calendar weeks with the previous four; no partial weeks."""
    from datetime import date, datetime, timedelta, timezone
    cutoff = today or datetime.now(timezone.utc).date()
    valid = {}
    for row in weeks:
        try:
            day = date.fromisoformat(row["Week beginning"])
        except (KeyError, TypeError, ValueError):
            continue
        prior = valid.get(day)
        if prior is not None and prior != row:
            return None
        if day + timedelta(days=7) <= cutoff:
            valid[day] = row
    days = sorted(valid,reverse=True)[:8]
    if len(days) != 8 or any((a-b).days!=7 for a,b in zip(days,days[1:])) or (cutoff-days[0]).days>17:
        return None
    def change(key):
        nums=[valid[d].get(key) for d in days]
        if any(type(v) not in (int,float) or not 0<=v<10**13 for v in nums):
            return None
        baseline=sum(nums[4:])
        return (sum(nums[:4])/baseline-1) if baseline>0 else None
    return {"installs":change("Weekly Installs"),"actives":change("Weekly Active Users"),
            "ad_rev":change("Weekly Ad Revenue"),"through":(days[0]+timedelta(days=6)).isoformat()}

def _option(angle, score, why, opener, source, level="evidence_based", extra=()):
    sources = list(dict.fromkeys(u for u in (source,*extra) if u))
    return {"angle":angle,"score":score,"why":why,"opener":opener,"source":source,
            "sources":sources,"level":level}

def ranked_suggest(identity, evidence, appgoblin=None, recipient_focus=None):
    if not identity:
        return None
    report=appgoblin or {}
    summaries=report.get("summaries",{})
    metrics=summaries.get("summary",{}).get("metrics",{})
    weeks=summaries.get("weekly_global_estimates",{}).get("weeks",[])
    sdk=summaries.get("sdk_scan",{}).get("detections",{})
    app=identity["app"]
    if ":" in app and len(app.split(":",1)[0].strip())>=4:
        app=app.split(":",1)[0].strip()
    base=identity.get("source")
    ag=report.get("source")
    tr=trend_snapshot(weeks)
    paid=identity.get("iap_disclosed",False)
    ad=identity["ads_disclosed"]
    may_hybrid=(metrics.get("Estimated monthly IAP revenue (USD)",0)>0 and
                metrics.get("Estimated monthly ad revenue (USD)",0)>0)
    admob = any("mediat" in category.lower() and any(str(s).lower() in {"admob.com","admob","google admob"} for s in names)
                for category,names in sdk.items())
    options=[]
    for case in evidence:
        if case.get("context_only"):
            continue
        if case.get("commercial_offer"):
            offer=case["commercial_offer"]
            options.append(_option("Brand partnerships",90,
                f"The publisher documents {offer} for its platform. This does not establish in-app ad inventory or active mediation.",
                f"I saw {app} offers {offer}. Would it be worth comparing which Asian brands TapMind could bring to those events without interrupting the experience? Open to a 15-minute conversation?",
                case["source"],extra=(base,)))
            continue
        idea=case_hook(case)
        if idea:
            score=(72 if case["monetization"] else 50)+(10 if case["exact_app"] else 0)+(3 if case["date"] else 0)
            options.append(_option(idea[0],score,idea[1],idea[2],case["source"]))
    placements=identity.get("placement_evidence",[])
    if placements:
        placement=placements[0]
        options.append(_option(
            "Yield on a documented placement",88 if (paid or may_hybrid) else 81,
            f"The listing documents {placement}. " + (
              "In-app purchases are also disclosed; protect purchase conversion."
              if paid else "AppGoblin models both ad and purchase revenue; the mix is not verified."
              if may_hybrid else "The rest of the ad layout and current mediation remain unverified."),
            f"I noticed {app} gives users the option to {placement}. We could bring extra demand from Asian agencies and brands, alongside programmatic bids, to make that placement earn more without asking users to watch more ads. " +
            ("I’d look at net ad revenue per request alongside purchase conversion." if (paid or may_hybrid) else "I’d look at fill and net revenue per request together.") +
            " Worth a 15-minute conversation?",base,extra=(ag,) if may_hybrid and not paid else ()))
    if ad and tr and tr["actives"] is not None and tr["ad_rev"] is not None:
        # Require agreeing directional signals; absolute publisher revenue is never quoted.
        act,rev=tr["actives"],tr["ad_rev"]
        if act>=.12 and rev-act<=-.15:
            guard=" and keep an eye on purchase conversion" if paid or may_hybrid else ""
            options.append(_option("Earn more from growing usage",86,
              f"AppGoblin modeled weekly active use up {act:.0%} versus modeled ad revenue {rev:+.0%}, four complete weeks versus four through {tr['through']}. That suggests a question, not proof of a yield gap.",
              f"AppGoblin’s trend for {app} suggests usage may be growing faster than ad revenue. Does that line up with what you’re seeing? TapMind can bring more regional agency and programmatic demand to compete for your existing impressions. Open to 15 minutes to compare net revenue per request{guard}?",ag,extra=(base,)))
    if ad and tr and tr["installs"] is not None and tr["installs"]>=.18:
        options.append(_option("Monetize recent install growth",69,
          f"AppGoblin modeled installs up {tr['installs']:.0%} in four complete weeks versus the previous four. This is a growth clue, not measured payback or country traffic.",
          f"AppGoblin’s recent install trend for {app} caught my eye. As new users come in, would it be useful to compare what your existing ads earn in the markets you’re growing in? TapMind brings regional advertiser demand alongside programmatic bids, without needing more ad slots. Open to 15 minutes?",ag,extra=(base,)))
    payback=next((c for c in evidence if not c.get("context_only") and c.get("acquisition")
                  and (c.get("exact_app") or clean(c.get("scope",""))==clean(app))
                  and re.search(r"payback|recoup|paid back|\broas\b", c.get("_text",""),re.I)),None)
    if ad and admob and payback:
        options.append(_option("Improve acquisition payback without more ads",79,
              "An acquisition case for this app measures payback or ROAS. AppGoblin separately detected AdMob mediation code. Neither proves live mediation, higher eCPMs or incremental yield.",
              f"I read the case study on acquisition payback for {app}. If AdMob is still your mediation setup, TapMind could bring regional demand through an extra waterfall partner, so you can see whether existing ads can recover more of the acquisition cost without increasing ad frequency. Open to 15 minutes to compare the economics?",payback["source"],extra=(ag,base)))
    if ad and admob:
        options.append(_option("AdMob waterfall fit",66,
          "AppGoblin detected AdMob mediation code. It does not establish live use, format, or whether a waterfall partner is needed.",
          f"If AdMob is still the live setup for {app}, is there an existing placement where an extra waterfall partner could bring bids you don’t already get? TapMind can bring Asian agency and brand budgets alongside programmatic demand using a lightweight custom adapter. Open to 15 minutes to compare net revenue per request and load time?",ag,extra=(base,)))
    regional={"India","Indonesia","Vietnam","Thailand","Philippines","Malaysia"}
    rank=(summaries.get("charts",{}).get("markets") or {})
    ranked_regions=[(market,pos) for market,pos in rank.items() if market in regional and pos<=30]
    if ad and ranked_regions:
        market,pos=min(ranked_regions,key=lambda x:(x[1],x[0]))
        corroboration=next((c for c in evidence if not c.get("context_only") and c.get("monetization")
                            and c.get("source") and not c.get("exact_app")),None)
        context=" I also saw your earlier work on ad yield." if corroboration else ""
        options.append(_option("Regional demand where the app has charted",76+(3 if corroboration else 0),
          f"AppGoblin reports a historical best chart position of {pos} in {market}. That establishes chart visibility only; audience share, ad traffic and placement-level fill remain unknown." +
          (" A separate publisher case gives historical context, not evidence about this market." if corroboration else ""),
          f"I noticed {app} has charted in {market}.{context} If {market} is still a priority, TapMind could bring demand from regional agencies and brands alongside programmatic bids. Open to 15 minutes to compare where we can add bids you don’t already see?",ag,
          extra=(base,corroboration["source"]) if corroboration else (base,)))
    if ad and (paid or may_hybrid):
        options.append(_option("Protect purchases while improving ad yield",61,
          "The store discloses ads and in-app purchases." if paid else "The store discloses ads and AppGoblin models both ad and purchase revenue; actual mix is unverified.",
          f"For {app}, I’d look at whether ads for free users can earn more without changing what paying users get. TapMind can bring additional advertiser demand alongside programmatic bids. Open to 15 minutes to compare where that might help without adding more ads?",base,extra=(ag,) if may_hybrid and not paid else ()))
    if ad:
        options.append(_option("Qualify first",10,"The store discloses ads, but the research did not verify a market, ad format or relevant monetization result.",
            f"Which ad format in {app} would you most like to get more revenue from without showing users more ads?",base,"qualification"))
    if not options:
        modeled_audience=bool(metrics.get("Estimated monthly active users") or metrics.get("Estimated weekly installs"))
        why="The app is verified, but active ads and suitable placements are not."
        if modeled_audience:
            why+=" AppGoblin estimates audience size; it does not establish live ad inventory."
        topic="the free experience while keeping paid features unchanged" if paid else "the app without interrupting users"
        options.append(_option("Check whether brand partnerships fit",9,why,
            f"For {app}, are brand partnerships something you’d consider for {topic}, or is that off the roadmap?",
            base,"qualification",extra=(ag,) if modeled_audience else ()))
    ranked=sorted(options,key=lambda o:o["score"],reverse=True)
    distinct=[]
    for item in ranked:
        if item["angle"] not in {prior["angle"] for prior in distinct}:
            distinct.append(item)
    winner=distinct[0].copy()
    # Recipient focus is supplied by the operator. It changes the metric or ask, never facts about the person.
    focus={
        "Product / engineering":"I’d also check load time and stability before suggesting any change.",
        "Business / partnerships":"I’d start by comparing which markets and advertiser categories we could add.",
        "Ad monetization":"I’d compare fill and net revenue per 1,000 eligible requests.",
    }.get(recipient_focus)
    if focus and winner["level"]!="qualification":
        first,sep,last=winner["opener"].rpartition(". ")
        if sep and last.endswith("?"):
            winner["opener"]=f"{first}. {focus} {last}"
    winner["alternatives"]=[{"angle":o["angle"],"why":o["why"],"source":o["source"]} for o in distinct[1:4]]
    return winner
