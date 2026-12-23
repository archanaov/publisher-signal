import re

MARKETS = ("India", "Brazil", "Indonesia", "Japan", "Mexico", "United States", "Latin America", "South Korea", "Saudi Arabia")
DEMAND="TapMind brings programmatic demand alongside direct budgets from agencies and brands."

def clean(s):
    return re.sub(r"\W+"," ",s.casefold()).strip()

def banner_floor_case(case, identity, trend=None, modeled_source=None):
    """A read, independently matched historical case; no proposed/current placement assertion."""
    if not (case.get("exact_app") and case.get("monetization") and
            case.get("read_mode") in {"page text","article extract"} and not case.get("context_only")):
        return None
    text=case.get("_text","")
    action=r"\b(?:tested|adjusted|optimized|optimised|trialled|trialed|experimented with)\b"
    floors=r"\b(?:floor prices?|price floors?|eCPM floors?|floor settings?)\b"
    for match in re.finditer(action+r"[^.!?]{0,100}"+floors,text,re.I):
        lead=text[max(0,match.start()-90):match.start()].rsplit(".",1)[-1]
        if re.search(r"\b(?:plans?|planning|planned|would|could|will|not|never|considered|proposed)\b",lead,re.I):continue
        nearby=text[max(0,match.start()-180):match.end()+180]
        if not (re.search(r"\bbanners?\b",nearby,re.I) and re.search(r"\b(?:ad revenue|advertising yield|eCPM|ad yield|net revenue|fill rates?)\b",nearby,re.I)):continue
        guard="without interrupting wake-up tasks" if identity.get("product_features",{}).get("alarm_utility") else "without increasing ad frequency"
        subject=case.get("scope") or identity["app"]
        hook=f"I read about {subject}'s earlier work testing floor prices on banner ads."
        why="A read historical case documents banner floor-price testing. No current placement, floor or yield is established."
        sources=[identity.get("source")]
        if trend and trend.get("actives") is not None and trend.get("ad_rev") is not None and trend["actives"]>-.95 and trend["ad_rev"]-trend["actives"]<=-.15:
            why+=f" Internally modeled ad revenue per active-user proxy changed {((1+trend['ad_rev'])/(1+trend['actives'])-1):+.0%}; this suggests a qualification question, not verified publisher analytics."
            sources.append(modeled_source)
        q=f"If those banners are still active, could TapMind add bid competition to improve yield {guard}?"
        return _option("Historical banner floor testing",103,why,hook+" "+q+" Open to a quick 15-minute call?",case["source"],extra=tuple(sources))
    return None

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
        # Both need to be part of the same documented passage; a global
        # navigation mention of India cannot be paired with an unrelated format.
        paired=bool(market and fmt and re.search(
            r"(?:"+re.escape(market)+r").{0,240}(?:"+re.escape(fmt)+r")|(?:"+re.escape(fmt)+r").{0,240}(?:"+re.escape(market)+r")",
            content,re.I|re.S))
        if paired:
            return ("Regional yield",f"The partner case study describes {fmt} and mentions {market}. It is historical, and the source may discuss formats and markets in aggregate.",f"I saw the work {scope} did on ad monetization across markets. If {market} is still a priority, I’d be interested in where extra demand could lift yield on placements like {fmt} without increasing ad frequency. {DEMAND} Would you be open to 15 minutes to compare where we could improve fill and net revenue per request?")
        if re.search(r"mediat|bidding|auction|fill rates?|admob|ad demand",content,re.I):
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
            "ad_rev":change("Weekly Ad Revenue"),"iap_rev":change("Weekly Iap Revenue"),
            "rating":change("Average Rating"),"through":(days[0]+timedelta(days=6)).isoformat()}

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
    chunks=re.split(r"\s+[-–—|]\s+",app.strip())
    if len(chunks)>1 and re.search(r"\b(?:Google Play|App Store)\b",chunks[-1],re.I):
        app=" - ".join(chunks[:-1])
    if "™" in app:app=app.split("™")[0].strip()
    if "®" in app:app=app.split("®")[0].strip()
    if ":" in app and len(app.split(":",1)[0].strip())>=4:
        app=app.split(":",1)[0].strip()
    base=identity.get("source")
    ag=report.get("source")
    market_status=summaries.get("summary",{}).get("market_status")
    summary_present="summary" in summaries
    known_activity=any(type(metrics.get(k)) in (int,float) and metrics[k]>0 for k in
                       ("Estimated monthly active users","Estimated weekly installs","Estimated monthly installs"))
    # A cached exact store result or detected code alone cannot prove a currently available app.
    # A missing provider snapshot should not be presented as a confirmed removal.
    if market_status=="REMOVED" or (identity.get("availability_unverified") and market_status!="PUBLISHED" and not known_activity) or (
            summary_present and not known_activity and market_status!="PUBLISHED" and not metrics.get("Estimated monthly ad revenue (USD)")):
        removed=market_status=="REMOVED"
        why=("AppGoblin marks this exact listing removed. Do not pitch historical inventory." if removed else
             "Current listing/active-user availability is not established. Historical SDK or cached listing evidence cannot establish present reach.")
        opener=f"Is {app} currently live under this exact listing, or have you moved to another app? I’d be happy to explore ad monetization if it is active."
        result=_option("Hold: verify current app availability",100,why,opener,ag or base,"qualification",extra=(base,))
        result.update(linkedin_opener=opener,alternatives=[],selected_usp={"key":"qualify","score":0,"why":why,"line":""},usp_alternatives=[])
        return result
    tr=trend_snapshot(weeks)
    paid=identity.get("iap_disclosed",False)
    store_ads=identity["ads_disclosed"]
    modeled_ads=metrics.get("Estimated monthly ad revenue (USD)",0)>0 or any(
        isinstance(w.get("Weekly Ad Revenue"),(int,float)) and w["Weekly Ad Revenue"]>0 for w in weeks)
    provider_ads=summaries.get("summary",{}).get("ad_supported") is True
    ad=store_ads or modeled_ads or provider_ads or identity.get("website_ads_documented",False)
    sdk_names=[str(n) for names in sdk.values() for n in names]
    finance=bool(re.search(r"\b(?:investment|investing|stock market|finance|trading|stock simulator|budgeting)\b",
        identity.get("app","")+" "+(identity.get("category") or summaries.get("summary",{}).get("category") or ""),re.I))
    may_hybrid=(metrics.get("Estimated monthly IAP revenue (USD)",0)>0 and
                metrics.get("Estimated monthly ad revenue (USD)",0)>0)
    admob = any("mediat" in category.lower() and any(str(s).lower() in {"admob.com","admob","google admob"} for s in names)
                for category,names in sdk.items())
    features=identity.get("product_features",{})
    options=[]
    for case in evidence:
        if case.get("context_only"):
            continue
        # The user's outreach is exclusively ad monetization; sponsorship evidence
        # is background only and cannot produce a sponsorship or brand deal pitch.
        if ad and case.get("liveops_signal") and case.get("exact_app") and case.get("read_mode") in {"page text","article extract"}:
            growth=bool(tr and tr["installs"] is not None and tr["installs"]>=.18)
            options.append(_option("Segmented LiveOps: monetize non-payers",94 if growth else 90,
                 "A read, exact-app case study describes player segments by paying status and personalized offers. These are IAP/LiveOps outcomes, not proof of an ad-revenue issue."+
                 (" AppGoblin also models recent install growth." if growth else ""),
                 f"I read how {app} segments offers for paying and non-paying players. "+("" if growth else "")+
                 "I'd love to explore ad yield from non-payers without affecting your LiveOps offers. Open to a quick call?",case["source"],extra=(ag,base)))
        if case.get("commercial_offer") or case.get("business_report") or case.get("news_lead") or case.get("liveops_signal") or case.get("product_doc"):
            continue
        specific=banner_floor_case(case,identity,tr,ag)
        if specific:options.append(specific)
        idea=case_hook(case)
        if idea and (ad or case["monetization"]):
            score=(72 if case["monetization"] else 50)+(10 if case["exact_app"] else 0)+(3 if case["date"] else 0)
            options.append(_option(idea[0],score,idea[1],idea[2],case["source"]))
    if identity.get('ad_free_premium_source'):
        question=(f"I noticed {app} offers an ad-free premium experience. Is improving ad yield from the free tier a priority right now? " if ad else f"I noticed {app} offers an ad-free premium experience. Are you currently monetizing the free tier with ads? ")
        options.append(_option("Free-tier yield while protecting the premium plan",89 if ad else 64,
            "The publisher describes an ad-free premium option. This establishes the paid experience, not the active mediation or free-tier impression volume.",
            question+"TapMind can help improve yield from eligible existing ads while preserving the premium experience. Open to a quick call?",identity['ad_free_premium_source'],"evidence_based" if ad else "qualification",extra=(base,ag if modeled_ads or provider_ads else None)))
    placements=identity.get("placement_evidence",[])
    if placements:
        placement=placements[0]
        options.append(_option(
            "Yield on a documented placement",96 if identity.get("placement_source") and (paid or may_hybrid) else 90 if identity.get("placement_source") else 88 if (paid or may_hybrid) else 81,
            f"The {'publisher website' if identity.get('placement_source') else 'listing'} documents {placement}. " + (
              "In-app purchases are also disclosed; protect purchase conversion."
              if paid else "AppGoblin models both ad and purchase revenue; the mix is not verified."
              if may_hybrid else "The rest of the ad layout and current mediation remain unverified."),
            f"I noticed {app} gives users the option to {placement}. We could bring extra demand from Asian agencies and brands, alongside programmatic bids, to make that placement earn more without asking users to watch more ads. " +
            ("I’d look at net ad revenue per request alongside purchase conversion." if (paid or may_hybrid) else "I’d look at fill and net revenue per request together.") +
            " Worth a 15-minute conversation?",identity.get("placement_source") or base,extra=(base,ag) if may_hybrid and not paid else (base,)))
    if ad and tr and tr["actives"] is not None and tr["ad_rev"] is not None:
        # Require agreeing directional signals; absolute publisher revenue is never quoted.
        act,rev=tr["actives"],tr["ad_rev"]
        if act>=.12 and rev-act<=-.15:
            guard=" and keep an eye on purchase conversion" if paid or may_hybrid else ""
            options.append(_option("Earn more from growing usage",86,
              f"AppGoblin modeled weekly active use up {act:.0%} versus modeled ad revenue {rev:+.0%}, four complete weeks versus four through {tr['through']}. That suggests a question, not proof of a yield gap.",
              f"Is ad revenue per active user keeping pace with engagement in {app}? TapMind can bring more regional agency and programmatic demand to compete for your existing impressions. Open to 15 minutes to compare net revenue per request{guard}?",ag,extra=(base,)))
    if ad and tr and tr["installs"] is not None and tr["installs"]>=.18:
        options.append(_option("Monetize recent install growth",69,
          f"AppGoblin modeled installs up {tr['installs']:.0%} in four complete weeks versus the previous four. This is a growth clue, not measured payback or country traffic.",
          f"If new-user growth is a priority for {app} and you monetize those users through ads, would it be useful to compare what each existing ad request earns in the markets you’re growing in? TapMind brings regional advertiser demand alongside programmatic bids, without needing more ad slots. Open to 15 minutes?",ag,extra=(base,)))
    # Compare business economics, rather than treating all detected SDKs as live.
    ad_usd=metrics.get("Estimated monthly ad revenue (USD)")
    iap_usd=metrics.get("Estimated monthly IAP revenue (USD)")
    revenue_share=(ad_usd/(ad_usd+iap_usd) if type(ad_usd) in (int,float)
                   and type(iap_usd) in (int,float) and ad_usd>=0 and iap_usd>=0
                   and ad_usd+iap_usd>0 else None)
    weekly=metrics.get("Estimated weekly installs")
    monthly=metrics.get("Estimated monthly installs")
    ongoing=(type(weekly) in (int,float) and type(monthly) in (int,float)
             and weekly>0 and monthly>0 and .6<=weekly/(monthly/4)<=1.5)
    # A monthly and weekly snapshot can corroborate ongoing acquisition, not growth.
    growth_flat=tr and tr["installs"] is not None and -.20<=tr["installs"]<=.15
    mau=metrics.get("Estimated monthly active users")
    established=(type(mau) in (int,float) and type(monthly) in (int,float) and mau>=25000
                 and monthly>0 and mau/monthly>=10)
    # The ratio is descriptive, not cohort retention, and both figures are modeled.
    if ad and established and features.get("driving_missions"):
        release=features.get("performance_update")
        stunt=features.get("stunt_update")
        if release and stunt:
            hook=f"I noticed the update for {app} adds stunt levels and improves performance."
        elif release:
            hook=f"I noticed {app}'s store update emphasizes performance."
        elif stunt:
            hook=f"I noticed {app}'s update adds stunt levels."
        else:
            hook=f"With the driving missions in {app},"
        body=("TapMind could help improve ad yield through extra demand and a lightweight adapter without interrupting gameplay."
              if release or stunt else "TapMind could bring additional direct and programmatic demand to improve ad yield without interrupting driving sessions.")
        opening=f"{hook} {body} Open to a quick 15-minute call?"
        options.append(_option("Established gameplay audience: yield and performance",93 if release else 90,
          f"AppGoblin estimates {mau:,.0f} MAU versus {monthly:,.0f} recent monthly installs. This suggests an established audience, not a verified retention cohort. The exact listing describes driving missions or stunts."+
          (" Its update section mentions performance improvements." if release else "")+
          (" It reports new stunt levels." if stunt else "")+
          " Extra demand and lightweight integration are proposed; live ad placements are unconfirmed.",opening,base,extra=(ag,)))
    elif ad and established:
        context=("Game progression" if features.get("merge_puzzles") else "The existing product experience")
        hook=f"For {app}, I'd look at earning more from eligible existing ad opportunities."
        if features.get("performance_update"):
            hook=f"I noticed {app}'s update emphasizes performance. I'd prioritize yield without extra integration overhead."
        options.append(_option("Established audience: incremental yield",88 if features.get("performance_update") else 82,
          f"AppGoblin estimates {mau:,.0f} MAU and {monthly:,.0f} monthly installs, so established-audience economics merit attention. This does not prove retention or a monetization gap. {context} should be protected.",
          f"{hook} TapMind can bring additional direct and programmatic demand. Open to a quick call?",ag,extra=(base,)))
    if ad and features.get("battle_progression") and (paid or may_hybrid):
        options.append(_option("Battle progression: protect in-game purchases",89,
          "The exact game listing describes combat progression, gear or armor/potions. A purchase component is disclosed or modeled. A post-battle ad opportunity is a proposal, not a verified placement.",
          f"I noticed {app} builds progression around battles and gear. Could TapMind help improve yield on existing ads outside combat without affecting purchases? Open to a quick 15-minute call?",base,extra=(ag,)))
    if ad and features.get("survival_defence") and (revenue_share is not None and revenue_share>=.85):
        options.append(_option("Survival defence: improve end-of-run yield",89,
          "The listing describes survival/defence gameplay, and AppGoblin estimates an ad-led revenue mix. An end-of-run slot is a proposed existing placement to confirm, not a detected one.",
          f"I noticed {app}'s survival gameplay. If you already monetize end-of-run breaks, could TapMind help improve their yield without interrupting players defending their rooms? Open to a quick call?",base,extra=(ag,)))
    # Product-specific hybrid route, not just a universal ads/IAP template.
    if ad and revenue_share is not None and revenue_share>=.55 and iap_usd>0 and features.get("merge_puzzles") and (ongoing or growth_flat):
        options.append(_option("Merge progression: preserve purchase conversion",85,
          f"AppGoblin models {revenue_share:.0%} of the combined ad and IAP revenue as ads. The exact listing describes a merge/puzzle or story mechanic. No current rewarded placement or conversion data is verified.",
          f"Given {app}'s merge progression, if ads and purchases both matter, I'd love to explore how TapMind could improve ad yield without disrupting the game's progression or purchase experience. Open to a quick chat?",base,extra=(ag,)))
    if ad and revenue_share is not None and revenue_share>=.55 and iap_usd>0 and (ongoing or growth_flat):
        options.append(_option("Improve yield per player while protecting purchases",80,
            f"AppGoblin models ads as {revenue_share:.0%} of combined monthly ad and IAP revenue. "+
            ("Complete-week installs are broadly stable. " if growth_flat else
             "Weekly and monthly install estimates show continuing acquisition; they do not establish a growth rate. ")+
            "The hybrid model supports a yield-per-player conversation rather than adding ads. Actual revenue split and live formats require confirmation.",
            f"If ads and purchases are both important for {app}, I'd love to explore getting more ad revenue per player without compromising purchase conversion. TapMind brings additional direct and programmatic demand. Open to 15 minutes?",
            ag,extra=(base,)))
    if ad and tr and tr["actives"] is not None and tr["ad_rev"] is not None:
        a,r=tr["actives"],tr["ad_rev"]
        if a>-.95 and a>=-.10 and r<0 and (1+r)/(1+a)-1<=-.20:
            if not (a>=.12 and r-a<=-.15):
                options.append(_option("Improve modeled ad yield per active user",85,
                    f"Over four complete weeks through {tr['through']}, modeled ad revenue per weekly-active-user proxy fell {1-(1+r)/(1+a):.0%}. Active-user change {a:+.0%}; modeled ad revenue change {r:+.0%}. This is not measured ARPDAU or proof of a fill issue.",
                    f"How is ad revenue per active user trending in {app} relative to engagement? TapMind could add advertiser demand to improve yield per player without more ads. Open to a quick call?",ag,extra=(base,)))
    detected_count=summaries.get("sdk_scan",{}).get("ad_vendor_count")
    review_flags=identity.get("review_keywords",[])
    rating_decline=bool(tr and tr["rating"] is not None and tr["rating"]<=-.05)
    if ad and type(detected_count) is int and detected_count>=8 and (review_flags or rating_decline):
        options.append(_option("Lightweight demand with performance protection",83,
          f"AppGoblin detects {detected_count} distinct ad vendors. "+
          (f"Listing review text mentions {', '.join(review_flags)}. " if review_flags else "")+
          ("Average rating was lower across the recent four complete weeks. " if rating_decline else "")+
          "Neither SDK presence nor ratings/review text identifies a performance cause or live stack.",
          f"With {app}'s broad ad-tech footprint, I'd prioritize incremental yield while keeping integration overhead low. TapMind's lightweight custom adapter can add direct and programmatic demand. Open to comparing net yield and load time?",ag,extra=(base,)))
    if ad and revenue_share is not None and revenue_share>=.85 and not paid and iap_usd==0:
        options.append(_option("Ad-led revenue efficiency",73,
            f"AppGoblin models {revenue_share:.0%} of combined ad and IAP revenue from ads. This is not verified publisher revenue; subscriptions and other income may be unknown.",
            f"If advertising is a key revenue source for {app}, I'd love to explore how TapMind's advertiser and programmatic demand could improve fill and revenue per active user without adding placements. Open to a quick chat?",ag,extra=(base,)))
    payback=next((c for c in evidence if not c.get("context_only") and c.get("acquisition")
                  and (c.get("exact_app") or clean(c.get("scope",""))==clean(app))
                  and re.search(r"payback|recoup|paid back|\broas\b", c.get("_text",""),re.I)),None)
    if ad and admob and payback:
        options.append(_option("Improve acquisition payback without more ads",79,
              "An acquisition case for this app measures payback or ROAS. AppGoblin separately detected AdMob mediation code. Neither proves live mediation, higher eCPMs or incremental yield.",
              f"I read the case study on acquisition payback for {app}. If AdMob is still your mediation setup, TapMind could bring regional demand through an extra waterfall partner, so you can see whether existing ads can recover more of the acquisition cost without increasing ad frequency. Open to 15 minutes to compare the economics?",payback["source"],extra=(ag,base)))
    if ad and admob:
        options.append(_option("AdMob waterfall fit",56,
          "AppGoblin detected AdMob mediation code. It does not establish live use, format, or whether a waterfall partner is needed.",
          f"If AdMob is still the live setup for {app}, is there an existing placement where an extra waterfall partner could bring bids you don’t already get? TapMind can bring Asian agency and brand budgets alongside programmatic demand using a lightweight custom adapter. Open to 15 minutes to compare net revenue per request and load time?",ag,extra=(base,)))
    regional={"India","Indonesia","Vietnam","Thailand","Philippines","Malaysia"}
    rank=(summaries.get("charts",{}).get("markets") or {})
    ranked_regions=[(market,pos) for market,pos in rank.items() if market in regional and pos<=30]
    if ad and ranked_regions:
        market,pos=min(ranked_regions,key=lambda x:(x[1],x[0]))
        corroboration=next((c for c in evidence if not c.get("context_only") and c.get("monetization")
                            and c.get("source") and not c.get("exact_app")),None)
        context="I also saw your earlier work on ad yield. " if corroboration else ""
        options.append(_option("Regional demand where the app has charted",76+(3 if corroboration else 0),
          f"AppGoblin reports a historical best chart position of {pos} in {market}. That establishes chart visibility only; audience share, ad traffic and placement-level fill remain unknown." +
          (" A separate publisher case gives historical context, not evidence about this market." if corroboration else ""),
          f"{context}If {market} is still a priority for in-app ads, TapMind could bring demand from regional agencies and brands alongside programmatic bids. Open to 15 minutes to compare where we can add bids you don’t already see?",ag,
          extra=(base,corroboration["source"]) if corroboration else (base,)))
    features=identity.get("product_features",{})
    if ad and features.get("immersive_game"):
        options.append(_option("Grow free-player ad yield while protecting game purchases",87,
          "The exact app is an immersive open-world/MMORPG title. "+("Store or modeled evidence indicates a hybrid model. " if paid or may_hybrid else "The purchase model is unconfirmed. ")+"The ad placement and live mediation need confirmation.",
          f"I noticed {app} is built around an immersive game experience. I'd love to explore how TapMind's direct and programmatic demand could improve ad yield from free players without interrupting gameplay"+(" or affecting in-game purchases" if paid or may_hybrid else "")+". Would you be open to a quick chat?",
          base,extra=(ag,) if modeled_ads or provider_ads else ()))
    if ad and features.get("daily_games") and features.get("membership"):
        options.append(_option("Monetize free engagement while protecting membership",92,
          "The exact app listing describes recurring games/puzzles and a membership or members-only offering. Ad placement and free/paid inventory split need confirmation.",
          f"I noticed {app} combines daily games with a membership offering. I'd love to explore how TapMind's direct and programmatic demand could improve ad yield from the free audience without diminishing the value of membership or increasing ad frequency. Would you be open to a quick 15-minute call to compare what that could look like?",
          base,extra=(ag,) if modeled_ads or provider_ads else ()))
    elif ad and features.get("editorial_video"):
        options.append(_option("Monetize original content engagement",80,
          "The listing describes news/editorial content and video. Existing video ad placements and commercial rights require verification.",
          f"I noticed {app} brings editorial content and video together. Is there an opportunity to earn more from ad-supported browsing and video without interrupting readers? TapMind could introduce additional direct and programmatic demand for eligible existing placements. Open to a quick chat?",
          base,extra=(ag,) if modeled_ads or provider_ads else ()))
    if ad and (paid or may_hybrid):
        options.append(_option("Protect purchases while improving ad yield",61,
          "The store discloses ads and in-app purchases." if paid and store_ads else "Purchase features are disclosed or modeled, and AppGoblin indicates advertising; actual ad and purchase revenue mix is unverified.",
          f"For {app}, I’d look at whether ads for free users can earn more without changing what paying users get. TapMind can bring additional advertiser demand alongside programmatic bids. Open to 15 minutes to compare where that might help without adding more ads?",base,extra=(ag,) if may_hybrid and not paid else ()))
    if store_ads:
        if sdk_names:
            options.append(_option("Improve existing ad yield",57,
              "The store confirms advertising and AppGoblin detects ad-related SDK code; neither proves active mediation, current fill or a specific placement.",
              f"I noticed {app} monetizes through ads. I'd love to understand which existing formats or markets have the most room to improve yield, and whether TapMind's direct and programmatic demand could help without increasing ad frequency. Would you be open to a quick conversation?",
              base,extra=(ag,)))
        else:
            options.append(_option("Qualify first",10,"The store discloses ads, but the research did not verify a market, ad format or relevant monetization result.",
                f"Which ad format in {app} would you most like to get more revenue from without showing users more ads?",base,"qualification"))
    if ad and finance:
        options.append(_option("Finance advertiser demand",87,
          ("The store discloses ads." if store_ads else "AppGoblin indicates advertising; actual ad serving is unconfirmed.")+
          " The app name or category indicates finance or investment. Financial advertiser demand is a potential fit, not a verified campaign or guaranteed CPM.",
          f"I noticed {app} focuses on finance and investment. If you're looking to improve yield on the ads your free users already see, TapMind brings demand from banks, brokerages, asset managers and other advertiser categories alongside programmatic demand. Would you be open to a quick 15-minute call to compare where that could add value without increasing ad frequency?",
          base,extra=(ag,) if modeled_ads else ()))
    if ad and sdk_names:
        options.append(_option("Additional demand and lightweight integration",54,
          "AppGoblin detected ad-related SDK code. This is not proof of active mediation, multiple live integrations, or a performance issue.",
          f"For {app}, would it be useful to compare whether TapMind's lightweight integration and additional direct and programmatic demand could improve yield on your existing ad inventory without adding ad frequency or unnecessary SDK overhead? Open to 15 minutes?",
          ag,extra=(base,)))
    if (modeled_ads or provider_ads) and not store_ads:
        options.append(_option("Improve modeled ad yield",58,
          "AppGoblin indicates advertising; this is not publisher-reported performance. Confirm the actual formats and setup.",
          f"If {app} currently earns from ads, would you be open to a 15-minute call to explore where TapMind's direct and programmatic demand could improve yield?",
          ag,extra=(base,)))
    if not options:
        modeled_audience=bool(metrics.get("Estimated monthly active users") or metrics.get("Estimated weekly installs"))
        why="The app is identified, but active ads and suitable placements are not verified."
        extra=(ag,) if modeled_audience or sdk_names else ()
        if modeled_audience:
            why+=" AppGoblin estimates audience size; it does not establish live ad inventory."
        if sdk_names:
            why+=" Ad SDK code is detected but does not establish active mediation."
        options.append(_option("Qualify ad monetization",9,why,
            f"Is in-app ad monetization part of {app}'s current strategy? If so, I'd love to understand which existing ad formats or markets you're focusing on and whether TapMind could bring additional demand. Open to a quick chat?",
            base,"qualification",extra=extra))
    # A matched report adds business timing/context; never assign group figures to an app.
    recent_reports=sorted((c for c in evidence if c.get("business_report") and not c.get("context_only")
                           and c.get("business_signal") and c.get("source")),
                          key=lambda c:c.get("date") or "",reverse=True)
    if ad and recent_reports:
        case=recent_reports[0]
        signals={"programmatic_pressure":"called out softer programmatic volume",
                 "advertising_pressure":"reported softer advertising revenue",
                 "advertising_growth":"reported growth in advertising revenue",
                 "advertising_priority":"highlighted continued strength in advertising"}
        signal=signals.get(case["business_signal"])
        if case.get("business_signal")=="mature_game_lifecycle":
            period=case.get("period","recent")
            options.append(_option("Mature game lifecycle + ad monetization",98,
              f"The issuer's {period} report specifically describes the original game’s long-term operations. This is business context, not a reported increase in ad revenue or a confirmed live mediation stack.",
              f"I noticed in your {period} update that {app} continues to be a strong long-running title. I'd love to explore how TapMind's additional direct and programmatic demand could improve ad yield from free players without disrupting the experience or affecting in-game purchases. Would you be open to a quick conversation?",
              case["source"],extra=tuple(x for x in (base,ag if modeled_ads or provider_ads else None,case.get("ownership_source")) if x)))
        if signal and case.get("signal_window"):
            signal+=" for the "+case["signal_window"]
        if signal:
            period=case.get("period") or "recent"
            if features.get("daily_games") and features.get("membership"):
                app_context=f"With {app}'s daily games and membership offering, I wonder if there's room to increase what the free audience generates from ads without taking value away from members."
            elif features.get("editorial_video"):
                app_context=f"With {app}'s editorial and video content, I wonder if there's room to improve yield from eligible in-app ads without interrupting readers."
            else:
                app_context=f"For {app}, I'd be interested in where additional demand could improve yield from existing ad inventory."
            report_score={"programmatic_pressure":94,"advertising_pressure":93,
                         "advertising_growth":88,"advertising_priority":77}.get(case["business_signal"],82)
            if case.get("exact_app"):report_score+=4
            if features.get("daily_games") and features.get("membership"):report_score+=2
            options.append(_option("Publisher earnings context + app ad monetization",report_score,
              f"The issuer ({case.get('scope','publisher')}) {period} report {signal} at the company level. It does not establish this app's revenue or current mediation. The app has advertising evidence; the proposed next step is incremental demand, not a diagnosed app problem.",
              f"I noticed {'your parent company’s' if case.get('ownership_source') else 'your'} {period} update {signal}. {app_context} TapMind brings direct advertiser demand alongside programmatic demand. Would you be open to a quick 15-minute call to compare where we could add value?",
              case["source"],extra=tuple(x for x in (base,ag if modeled_ads or provider_ads else None,case.get("ownership_source")) if x)))
    if ad:
        for case in evidence:
            if case.get("context_only") or not case.get("news_signal"):continue
            label={"ad_supported_launch":"announced an ad-supported offering",
                   "programmatic_expansion":"announced an expansion of programmatic advertising",
                   "new_ad_format":"announced a new advertising format"}.get(case["news_signal"])
            if not label:continue
            options.append(_option("Recent monetization development",94,
                f"The dated source describes a publisher development: {label}. Scope is {'the app' if case.get('exact_app') else 'the publisher'}; current inventory remains unverified.",
                f"I saw {case['scope']} {label}. If that's still a priority, I'd love to compare how TapMind's additional direct and programmatic demand could improve yield on eligible in-app placements without increasing ad frequency. Open to a 15-minute call?",
                case["source"],extra=(base,)))
    ranked=sorted(options,key=lambda o:o["score"],reverse=True)
    distinct=[]
    for item in ranked:
        if item["angle"] not in {prior["angle"] for prior in distinct}:
            distinct.append(item)
    winner=distinct[0].copy()
    if identity.get("website_ad_source") or identity.get("website_feature_source") or identity.get("ad_free_premium_source"):
        winner["sources"]=list(dict.fromkeys(x for x in [*winner.get("sources",[]),identity.get("website_ad_source"),identity.get("website_feature_source"),identity.get("ad_free_premium_source")] if x))
    usp_options=rank_usps(identity,report,winner,recipient_focus)
    winner["selected_usp"]=usp_options[0]
    winner["usp_alternatives"]=usp_options[1:]
    winner["linkedin_opener"]=smart_linkedin(winner,app,identity,usp_options[0])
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
    winner["alternatives"]=[{"angle":o["angle"],"why":o["why"],"source":o["source"],"score":o["score"]} for o in distinct[1:]]
    return winner


def linkedin_opener(option, app):
    """Keep the decisive signal, TapMind value and one meeting ask; no blind truncation."""
    angle=option["angle"]
    original=option["opener"]
    cta="Open to a quick 15-minute call?"
    compact={
        "Improve yield per player while protecting purchases":
            f"For {app}, I see an opportunity to grow ad yield per player while protecting in-app purchases. TapMind brings additional direct and programmatic demand. {cta}",
        "Earn more from growing usage":
            f"Is ad revenue per active user keeping pace with engagement in {app}? TapMind could bring more demand to improve yield per player. {cta}",
        "Monetize recent install growth":
            f"If new-user growth is a priority for {app}, TapMind could help improve ad revenue per player through extra demand, without increasing ad frequency. {cta}",
        "AdMob waterfall fit":
            f"If AdMob is still the setup for {app}, TapMind could add regional direct and programmatic demand through a lightweight adapter. Would you be open to comparing yield?",
        "Protect purchases while improving ad yield":
            f"Given {app}'s mix of ads and purchases, I'd love to explore how TapMind could grow yield from free players without affecting purchase conversion. {cta}",
        "Finance advertiser demand":
            f"For {app}'s finance-focused audience, TapMind could bring additional demand from banks, brokerages and asset managers alongside programmatic demand. {cta}",
        "Improve existing ad yield":
            f"I noticed {app} monetizes through ads. I'd love to explore which format or market could earn more through TapMind's direct and programmatic demand. {cta}",
        "Additional demand and lightweight integration":
            f"With {app}'s ad-tech footprint, I'd love to explore additional direct and programmatic demand through TapMind's lightweight integration. {cta}",
        "Monetize free engagement while protecting membership":
            f"I noticed {app} combines daily games with membership. TapMind could help improve ad yield from the free audience without reducing membership value. {cta}",
        "Monetize original content engagement":
            f"I noticed {app} combines editorial content and video. TapMind could help improve yield from eligible in-app ads without interrupting readers. {cta}",
        "Grow free-player ad yield while protecting game purchases":
            f"Given {app}'s immersive gameplay, I'd love to explore how TapMind could grow free-player ad yield without disrupting the game experience. {cta}",
        "Improve modeled ad yield":
            f"If {app} currently earns from ads, I'd love to explore where TapMind's direct and programmatic demand could improve yield. {cta}",
        "Qualify ad monetization":
            f"Is in-app ad monetization part of {app}'s current strategy? If so, I'd love to explore whether TapMind could bring additional demand. {cta}",
    }
    if angle in compact:
        return compact[angle]
    first=original.split(". ",1)[0].rstrip(".")
    if angle=="Mature game lifecycle + ad monetization":
        return f"{first}. TapMind could help grow free-player ad yield without disrupting gameplay or purchases. {cta}"
    if angle=="Publisher earnings context + app ad monetization":
        return f"{first}. I'd love to explore how TapMind's additional demand could improve ad yield for {app}. {cta}"
    if angle=="Yield on a documented placement":
        return f"{first}. TapMind could help that placement earn more without increasing ad frequency. {cta}"
    if angle=="Regional demand where the app has charted":
        return f"{first}. If that market remains a priority, TapMind could add regional direct and programmatic demand. {cta}"
    if angle=="Recent monetization development":
        return f"{first}. I'd love to explore how TapMind could improve yield on eligible in-app placements. {cta}"
    if angle=="Regional yield":
        # Retain the historical timing, named market and format from the evidence.
        lead=original.split(DEMAND,1)[0].strip()
        return f"{lead} TapMind brings additional demand. {cta}"
    if angle in {"Improve auction yield","Acquisition payback","Returning-player payback","Improve acquisition payback without more ads"}:
        value="TapMind could bring additional direct and programmatic demand to improve ad yield."
        if angle in {"Acquisition payback","Returning-player payback","Improve acquisition payback without more ads"}:
            value="TapMind could help existing ad impressions recover more acquisition cost."
        return f"{first}. {value} {cta}"
    # Source-specific leading clauses remain unchanged so issuer, period, scope
    # and historical context are preserved. Remove only redundant boilerplate.
    original=original.replace(DEMAND+" ", "TapMind brings additional demand. ")
    original=original.replace("Would you be open to a quick 15-minute call to compare where we could add value?",cta)
    original=original.replace("Would you be open to a quick conversation?",cta)
    original=original.replace("Would you be open to a quick 15-minute call to compare what that could look like?",cta)
    return original

def rank_usps(identity, report, option, recipient_focus=None):
    """Match a commercially relevant TapMind capability to evidence. The
    capabilities are operator-provided; they are not claimed publisher results."""
    summaries=report.get("summaries",{})
    sdk=summaries.get("sdk_scan",{})
    mediation=set()
    for category,names in sdk.get("detections",{}).items():
        if "mediat" not in category.lower():continue
        for name in names:
            normalized=clean(str(name))
            if normalized in {"admob","admob com","google admob"}:
                mediation.add("AdMob")
            elif normalized in {"applovin","applovin com","applovin max","max","max mediation"}:
                mediation.add("AppLovin MAX")
            elif normalized in {"unity","unity com","unity levelplay","levelplay","ironsource","ironsource com"}:
                mediation.add("Unity LevelPlay")
    single=next(iter(mediation)) if len(mediation)==1 else None
    f=identity.get("product_features",{})
    angle=option["angle"]
    candidates=[]
    def add(key,score,why,line):
        candidates.append({"key":key,"score":score,"why":why,"line":line})
    if option.get("level")=="qualification":
        return [{"key":"qualify","score":0,"why":"No active ads or usable monetization opportunity verified.","line":""}]
    add("Balanced demand",50,"Use the 40/60 mix only when no stronger technical or market-specific capability is supported.",
        "TapMind combines 40% direct advertiser demand with 60% programmatic demand.")
    if angle=="Historical banner floor testing":
        add("Banner yield without extra frequency",110,"Historical banner floor testing; current floors are unknown.", "TapMind could add competition to eligible banner requests.")
    if angle in {"Finance advertiser demand"}:
        add("Financial advertiser verticals",100,"The app is finance-focused; these advertiser categories are a proposed fit.",
            "TapMind brings demand from banks, brokerages and asset managers alongside programmatic bids.")
    if angle in {"Regional yield","Regional demand where the app has charted"}:
        add("Tier 2/3 market demand",94,"Historical chart or case evidence suggests prioritizing regional yields, not proven traffic.",
            "TapMind brings demand from Asian agencies and brands for Tier 2 and Tier 3 markets.")
    performance=bool(f.get("performance_update") or identity.get("review_keywords") or
                     angle in {"Established gameplay audience: yield and performance","Lightweight demand with performance protection"}  )
    sdk_count=sdk.get("ad_vendor_count",0)
    many=type(sdk_count) is int and sdk_count>=8
    if single=="AdMob":
        if performance or many:
            add("Under-35KB AdMob custom adapter",96 if performance else 77,
                "AdMob mediation code was detected, not confirmed live. Performance/SDK footprint makes small integration overhead a relevant discussion.",
                "If AdMob is still your mediation, TapMind's under-35KB custom adapter could bring additional demand while keeping the integration lightweight.")
        add("AdMob waterfall demand",91 if angle=="AdMob waterfall fit" else 69,
            "AdMob code is detected; confirm active mediation before proposing a waterfall integration.",
            "If AdMob is still your setup, TapMind can bring additional waterfall demand through its custom adapter.")
    elif single in {"AppLovin MAX","Unity LevelPlay"}:
        add(single+" compatibility",92 if performance else 78 if many else 76,
            f"{single} is a detected mediation vendor, not verified active. An integration discussion should be conditional.",
            f"If {single} is still your mediation, TapMind could bring additional demand alongside your existing partners.")
    if performance:
        add("Lightweight integration and fail-safe",90,
            "The app has a performance-sensitive product or explicit update/review signal. No current performance problem is diagnosed.",
            "TapMind's lightweight integration and built-in fail-safe are designed to minimize disruption.")
    if angle in {"Ad-led revenue efficiency","Improve modeled ad yield","Earn more from growing usage","Improve modeled ad yield per active user","Improve auction yield","Publisher earnings context + app ad monetization","Survival defence: improve end-of-run yield"}:
        add("Additional auction competition",86,
            "Yield or fill is the dominant research opportunity; use demand diversification and a measurable outcome.",
            "TapMind's mix of direct and programmatic demand can add bid competition and help improve yield.")
    if angle in {"Improve yield per player while protecting purchases","Merge progression: preserve purchase conversion",
                 "Protect purchases while improving ad yield","Monetize free engagement while protecting membership","Battle progression: protect in-game purchases","Segmented LiveOps: monetize non-payers"}:
        add("Purchase-safe yield",85,
            "A hybrid or membership model makes protecting the paid experience relevant. No guarantee of purchase conversion.",
            "TapMind can add new advertiser demand while keeping ad frequency and purchase conversion in focus.")
    if (recipient_focus=="Product / engineering" and single and not performance):
        add("Integration effort",90,"The operator selected a technical recipient; a detected mediation SDK gives a starting point for an integration discussion.",
            "TapMind's typical integration takes under 5 hours, subject to your setup, with a built-in fail-safe.")
    return sorted(candidates,key=lambda x:x["score"],reverse=True)

def smart_linkedin(option,app,identity,usp):
    """One specific research observation, one matched USP, one call to action."""
    original=linkedin_opener(option,app)
    angle=option["angle"]
    if angle=="Historical banner floor testing":
        return option["opener"]
    if usp["key"]=="qualify":
        return original
    f=identity.get("product_features",{})
    # The lead is app- or source-specific. No unsupported live platform assertion.
    if angle=="Established gameplay audience: yield and performance":
        if f.get("stunt_update") and f.get("performance_update"):
            hook=f"I noticed the update for {app} adds stunt levels and improves performance."
        elif f.get("performance_update"):
            hook=f"I noticed the store update for {app} emphasizes performance."
        else:
            hook=f"Given {app}'s driving missions, I'd prioritize ad yield without interrupting gameplay."
    elif angle=="Established audience: incremental yield":
        hook=f"For {app}, I'd prioritize revenue from existing ad opportunities over increasing frequency."
    elif angle=="Segmented LiveOps: monetize non-payers":
        hook=f"I read how {app} segments offers for paying and non-paying players. I'd explore improving ad yield from non-payers while protecting those LiveOps offers."
    elif angle=="Battle progression: protect in-game purchases":
        hook=f"I noticed {app} builds progression around battles and gear. I'd explore yield on existing ad placements outside combat."
    elif angle=="Survival defence: improve end-of-run yield":
        hook=f"With {app}'s survival gameplay, I'd focus on existing end-of-run ad opportunities, if you have them, rather than interruptions during defence."
    elif angle=="Merge progression: preserve purchase conversion":
        hook=f"Given {app}'s merge progression and in-app purchases, I'd focus on growing ad yield without disrupting the player experience."
    elif angle=="Improve yield per player while protecting purchases":
        hook=f"For {app}, I see room to explore more ad yield per player while protecting purchases."
    elif angle=="Earn more from growing usage":
        hook=f"Is ad revenue per active user keeping pace with engagement in {app}?"
    elif angle=="Improve modeled ad yield per active user":
        hook=f"How is ad revenue per active user trending in {app} relative to engagement?"
    elif angle=="Monetize recent install growth":
        hook=f"If new-user growth is a priority for {app}, I'd be interested in how existing ad impressions could earn more."
    elif angle=="AdMob waterfall fit":
        hook=f"I'd like to explore where additional auction competition could improve {app}'s ad yield."
    elif angle=="Finance advertiser demand":
        hook=f"I noticed {app}'s finance-focused audience and see a potential fit for relevant advertiser demand."
    elif angle=="Monetize free engagement while protecting membership":
        hook=f"I noticed {app}'s daily games and membership offering; I'd explore ad yield from free users without reducing membership value."
    elif angle=="Grow free-player ad yield while protecting game purchases":
        hook=f"Given {app}'s immersive gameplay, I'd explore ad yield from free players without interrupting the game."
    elif angle=="Monetize original content engagement":
        hook=f"I noticed {app}'s editorial content and video; I'd focus on ad yield without interrupting readers."
    elif angle=="Regional demand where the app has charted":
        hook=original.split(" TapMind",1)[0]
    elif angle=="Regional yield":
        hook=original.split(" TapMind",1)[0]
    elif angle in {"Mature game lifecycle + ad monetization","Publisher earnings context + app ad monetization","Recent monetization development",
                   "Improve auction yield","Acquisition payback","Returning-player payback","Improve acquisition payback without more ads",
                   "Yield on a documented placement"}:
        hook=original.split(". ",1)[0].rstrip(".")+"."
        if angle=="Publisher earnings context + app ad monetization":
            hook+=f" I'd love to explore ad yield for {app}."
    elif angle=="Lightweight demand with performance protection":
        hook=f"Given {app}'s performance-sensitive ad-tech footprint, I'd explore yield without adding unnecessary overhead."
    elif angle in {"Protect purchases while improving ad yield"}:
        hook=f"For {app}, I'd focus on earning more from ads without affecting the purchase experience."
    elif angle=="Ad-led revenue efficiency":
        hook=f"If advertising is a key revenue source for {app}, I'd focus on fill and net ad revenue per active user."
    elif angle=="Improve modeled ad yield":
        hook=f"If {app} currently earns from ads, I'd be interested in exploring ad yield."
    else:
        hook=f"I'd love to explore ways to improve ad yield for {app}."
    line=usp["line"]
    if usp["key"]=="Purchase-safe yield" and "protect" in hook:
        line="TapMind can introduce additional advertiser demand without increasing ad frequency."
    return f"{hook} {line} Open to a quick 15-minute call?"
