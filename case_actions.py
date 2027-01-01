"""Completed, exact-app public case experiments with specific test safeguards."""
import re

PROPOSALS={
    "Historical separate rewarded-video auction test": (
        "Incremental rewarded-video demand with purchase safeguards",
        "If those optional videos still run, TapMind could compare additional brand, agency and programmatic demand at the same reward and eligibility, without modifying the offerwall.",
        "Confirm current rewarded-video inventory, compatible mediation and purchase-inactivity eligibility. Randomly assign eligible users before opt-in; keep coin value, reward criteria, frequency, offerwall and paid access fixed. Compare net revenue per assigned user including purchases, reward completion, retention and core task completion. The combined hybrid monetization result is not an isolated rewarded-video or bidder uplift.",
    ),
    "Historical app-specific banner brand demand": (
        "Incremental brand demand on existing banners",
        "If those banners are still eligible, TapMind could test additional brand, agency and programmatic demand without increasing ad frequency or changing the layout.",
        "Confirm the present banner format and compatible demand path; hold placement, ad frequency, eligibility and floor policy fixed. Compare incremental net banner revenue per assigned active user, net yield per eligible request, fill, render rate, latency, retention and purchases; preserve offline gameplay and any ad-free entitlement. Historic eCPM and ARPDAU are distinct measures.",
    ),
    "Historical offerwall diversification": (
        "Supported ad demand separate from offerwalls",
        "If you also have eligible existing ad placements separate from those offerwalls, TapMind could compare additional brand, agency and programmatic demand without changing rewards or ad frequency.",
        "Confirm current non-offerwall inventory and supported adapter/format before proposing a test. Keep offerwall placement, eligibility, reward value and purchase entitlements fixed; compare net revenue per eligible ad request, total net revenue including purchases and reward costs, task completion and retention. The offerwall eCPM is not a rewarded video benchmark.",
    ),
    "Historical opt-in cohort comparison": (
        "Purchase-safe rewarded demand with randomized holdout",
        "If those opt-in placements still run, TapMind could test additional brand, agency and programmatic demand at the same reward value and frequency, without affecting purchases or gameplay.",
        "Randomly assign eligible users before they choose whether to watch. Compare total net revenue per assigned user including IAP, reward completion, purchase conversion, retention and gameplay; keep rewards, eligibility and frequency fixed, exclude ad-free users. Report impression share separately from impression growth.",
    ),
    "Historical publisher brand-demand efficiency": (
        "Distinct brand demand and commercial yield",
        "If compatible with your current setup, TapMind could test incremental brand, agency and programmatic demand on existing eligible ads while protecting ad-free members and ad operations workload.",
        "Hold ad frequency, placements, demand eligibility and floor policy constant; compare net revenue per eligible request after fees, fill, overall CPM separately from programmatic eCPM, bid overlap, operational time, playback stability and retention; exclude ad-free entitlements.",
    ),
    "Historical publisher auction efficiency": (
        "Controlled incremental demand with operational safeguards",
        "If compatible with your current setup, TapMind could test additional brand, agency and programmatic demand on existing eligible placements without adding ad frequency or manual waterfall work.",
        "Confirm the live title's placements and approved integration first. Compare net revenue per eligible request, fill, ad ops time, total revenue including purchases and retention while holding frequency, floor and reward eligibility fixed.",
    ),
    "Historical publisher reward and demand diversification": (
        "Incremental demand without altering reward economics",
        "If opt-in rewards are eligible on this title, TapMind could test additional brand, agency and programmatic demand without changing the reward or adding interruptions.",
        "Confirm existing opt-in placements, mediation and any ad-free purchases. Keep reward, frequency and eligibility fixed; compare net revenue per eligible request, fill, reward completion, total revenue including purchases and retention.",
    ),
    "Historical publisher screen-rule monetization": (
        "Controlled ad yield at existing screen rules",
        "TapMind could compare additional brand, agency and programmatic demand on eligible existing ads, without changing screen rules or ad frequency.",
        "Confirm which rules and placements apply to this title. Compare net revenue per eligible request, show rate, developer maintenance and task completion at unchanged screen triggers, time interval, eligible impressions and ad frequency; protect retention and paid conversion.",
    ),
    "Historical regional yield comparison": (
        "Market-level incremental brand demand",
        "TapMind could compare regional brand, agency and programmatic demand in one eligible market at unchanged ad frequency.",
        "Compare net yield per eligible request, fill, creative quality, IAP conversion and retention in markets with confirmed eligible inventory and compatible mediation, keeping country mix, platform, format, frequency and floors fixed.",
    ),
    "Historical linked-app ad outcome": (
        "Incremental demand without format assumptions",
        "TapMind could compare extra brand, agency and programmatic demand on eligible existing ads without increasing frequency.",
        "First confirm live placements, mediation and commercial eligibility. Compare net revenue per eligible request, fill, show rate and retention at the same frequency; avoid assuming which historical intervention produced the result.",
    ),
    "Historical quality-controlled auction expansion": (
        "Approved routes and creative-quality protection",
        "TapMind could explore eligible brand, agency and programmatic demand through your approved buying routes, keeping creative controls and ad frequency unchanged.",
        "First confirm allowed commercial routes and existing creative/category blocks. Hold floors, frequency and eligibility fixed; compare net revenue per eligible request, creative rejection and complaint rates, retention and paid conversion. Do not add a source to a reserved route or use sensitive customer data.",
    ),
    "Historical controlled rewarded auction experiment": (
        "Incremental rewarded demand with matched control",
        "If those placements still run, TapMind could test extra brand, agency and programmatic demand without changing rewards or frequency.",
        "Randomly split eligible traffic between current and additional demand; hold reward, eligibility, floors and frequency fixed. Compare net revenue per eligible request, total revenue including purchases or subscriptions, reward completion, core-task completion and retention; exclude ad-free users and avoid sensitive data targeting.",
    ),
    "Historical demand concentration experiment": (
        "Independent demand at unchanged ad load",
        "If those interstitial units still run, TapMind could test whether additional brand, agency and programmatic demand reaches buyers your existing sources do not, with the same ad frequency.",
        "Hold placements, frequency and timing fixed; compare net revenue per eligible request, fill and demand concentration by market, total revenue including purchases, retention and gameplay interruptions.",
    ),
    "Historical rewarded connectivity access": (
        "Reward-cost-aware demand",
        "If rewarded interstitial is still active and supported by the current adapter and demand mode, TapMind could explore incremental brand, agency and programmatic demand without changing frequency or the free data benefit.",
        "Confirm exact rewarded interstitial format (not ordinary rewarded video), current OS, mediation adapter, demand mode and region eligibility. Hold reward size, frequency and eligibility fixed; compare net revenue per completed reward after connectivity costs, successful redemption and retention, and protect connection success and paid-plan conversion.",
    ),
    "Historical responsive banner geometry": (
        "Layout-preserving banner demand",
        "If those adaptive banners still run, TapMind could test eligible brand, agency and programmatic demand without changing the screen layout.",
        "Keep banner size policy and placement fixed; compare net revenue per eligible banner request, viewability, render/show rate, retention and purchase conversion across screen sizes and orientations.",
    ),
    "Historical reward economy experiment": (
        "Reward-economy-preserving demand",
        "If those rewarded ads still run, TapMind could test additional demand while keeping the chosen reward amounts and player eligibility fixed.",
        "Hold reward amount, frequency and eligibility fixed; compare net revenue per eligible reward request, completion, reward uptake, total revenue including IAP and retention.",
    ),
    "Historical short-dwell banner yield": (
        "Lightweight fast-render demand",
        "If those banner units are still eligible, TapMind could test compatible brand, agency and programmatic demand while protecting load time rather than adding interruptions.",
        "Compare net revenue per eligible banner request, render/show rate within actual screen dwell time, app stability and task completion; preserve existing ad frequency.",
    ),
    "Historical native yield and feature discovery": (
        "Native yield with isolated measurement",
        "If those Help Center ads still run, TapMind could test brand, agency and programmatic demand outside the core task.",
        "Keep notification cadence and traffic mix fixed; compare net revenue per eligible native request, Help Center visits, total revenue including IAP and retention; exclude ad-free users.",
    ),
    "Historical mediation consolidation and ad quality": (
        "Low-overhead ad-quality protection",
        "If that setup still works for you, TapMind could test compatible brand, agency and programmatic demand on eligible existing placements without adding another mediation platform or increasing ad frequency.",
        "Confirm current mediation and commercial restrictions; compare net revenue per eligible request, ad quality, retention and operational workload at the same frequency.",
    ),
    "Historical banner versus fullscreen yield": (
        "Non-disruptive banner yield",
        "If banners still perform well, TapMind could add brand, agency and programmatic demand to those placements before considering more fullscreen interruptions.",
        "Compare net ad revenue per eligible banner request, total ARPDAU, retention, fullscreen frequency and IAP conversion.",
    ),
    "Historical app-open auction strategy": (
        "App-open compatibility and auction competition",
        "If app-open is still active and the current integration supports TapMind demand, we could explore additional brand, agency and programmatic competition at unchanged frequency.",
        "Confirm current OS, mediation adapter, app-open format and demand mode eligibility. Keep caps, timing and floors fixed; compare net revenue per eligible app-open request, time to first core task, connection success and retention.",
    ),
    "Historical app-open frequency cap": (
        "App-open yield and user-experience protection",
        "If those units still run, TapMind could add brand, agency and programmatic demand while keeping your existing ad cap.",
        "Compare net ad revenue per active user, retention and time to first core task at the current frequency.",
    ),
    "Historical optional feature unlock": (
        "Reward-value protection",
        "If those unlocks still run, TapMind could add brand, agency and programmatic demand without changing rewards or increasing ad frequency.",
        "Compare net revenue per completed reward, reward uptake and purchase conversion.",
    ),
    "Historical auction yield with stability protection": (
        "Lightweight integration and fail-safe",
        "TapMind could test compatible additional demand through lightweight integration while monitoring ad load time and stability.",
        "Confirm current mediation; compare net revenue per eligible request, fill, ad load time and crash rate.",
    ),
    "Historical segmented rewarded rollout": (
        "Purchase-safe incremental rewarded demand",
        "If those placements still run, TapMind could add brand, agency and programmatic demand while preserving eligibility, reward value and cooldown.",
        "Compare total net revenue per player including purchases, rewarded completion, purchase conversion and retention in the same segment and cooldown.",
    ),
}

def explicit_shared_brand_portfolio(case, identity):
    """When the app and company share a brand, explicit portfolio-wide
    implementation and outcome statements do not establish title-level scope.
    Preserve verified outcome-link and exact dataset exceptions."""
    if not case.get("partner_case") or case.get("read_mode") not in {"page text","article extract"} or case.get("linked_app_outcome"):
        return False
    label=re.split(r"[:™®]|\s+[-–—|]\s+",str(identity.get("app","")),maxsplit=1)[0]
    owner=re.sub(r"(?:[, .]+(?:inc|limited|ltd|llc|corp))\.?$","",str(identity.get("publisher","")),flags=re.I).strip()
    compact=lambda x:re.sub(r"[^a-z0-9]","",x.casefold())
    if len(compact(label))<5 or compact(label)!=compact(owner):return False
    body=str(case.get("_text",""))
    portfolio=r"\b(?:across|throughout) (?:the |its |their )?(?:app|apps|mobile|game|gaming) portfolio\b"
    action=r"\b(?:implemented|integrated|deployed|adopted|partnered|activated|leveraged|rolled out|monetization approach)\b"
    outcome=r"\b(?:growth|increased|improved|grew|achieved|lift|results?)\b"
    clauses=re.split(r"(?<=[.!?])\s+|[\n\r]+",body)
    if not any(re.search(portfolio,c,re.I) and re.search(action,c,re.I) for c in clauses):return False
    if not any(re.search(portfolio,c,re.I) and re.search(outcome,c,re.I) for c in clauses):return False
    # Exact title-specific intervention or an actual exact store link may
    # establish a separate experiment; avoid a whole-case downgrade then.
    full=str(identity.get("app",""))
    if full!=label and any(re.search(re.escape(full),c,re.I) and re.search(action,c,re.I) for c in clauses):return False
    if identity.get("store_id") and str(identity["store_id"]) in body:return False
    return True


def offerwall_headline(case):
    return bool(case.get("partner_case") and re.search(r"\boffer[- ]?walls?\b",case.get("title", ""),re.I))


def primary_offerwall_case(case):
    """A vendor offerwall rollout is not an ordinary rewarded video trial.

    Use the case's title and evidence of a completed offerwall implementation,
    not a passing mention of a format or a proposed future rollout. The
    source may refer to the broad 'rewarded ads stack'; that label cannot
    establish a TapMind-supported placement or comparable eCPM.
    """
    if not (case.get("source") and case.get("exact_app") and case.get("partner_case")
            and case.get("monetization") and not case.get("context_only")
            and not case.get("outcome_only_scope") and case.get("read_mode") in {"page text","article extract"}):
        return False
    offer=r"\boffer[- ]?walls?\b"
    title=case.get("title", "")
    if not offerwall_headline(case):return False
    body=case.get("_text", "")
    action=r"\b(?:introduced|integrated|implemented|launched|added|tested|adopted|rolled out|deployed)\b[^.!?;]{0,90}"+offer
    result=r"\b(?:revenue|eCPMs?|CPMs?|yield)\b"
    uncertain=r"\b(?:not|never|plans?|planned|planning|would|could|will|considering|proposed|another app|other title)\b"
    return bool(re.search(result,body,re.I) and any(re.search(action,line,re.I) and not re.search(uncertain,line,re.I)
        for line in re.split(r"(?<=[.!?])\s+|[\n\r]+",body)))


def action_candidates(case,app):
    if (case.get("context_only") or not case.get("exact_app") or not case.get("monetization") or not case.get("source") or case.get("read_mode") not in {"page text","article extract"}):
        return []
    t=re.sub(r"\s+"," ",str(case.get("_text","")).replace("–","-").replace("—","-")).strip()
    if not t:return []
    result=r"\b(?:ad revenue|total revenue|overall revenue|eCPMs?|ARPDAU|ARPU|yield|retention|completion rate|purchase conversion|IAP|stability|crash rate)\b"
    done=r"\b(?:increased?|grew|improved|boosted|lifted|achieved|maintained|reduced|preserved|growth|stability rate|steady retention|retention was steady)\b"
    uncertain=r"\b(?:plans?|planned|planning|will|would|could|might|may|considering|intends?|never|not)\b"
    unrelated=r"\b(?:another app|different app|other title|separate app|other game)\b"
    def passage(action,*guards):
        for hit in re.finditer(action,t,re.I):
            sentence=t[max(0,hit.start()-100):hit.start()].rsplit(".",1)[-1]
            if re.search(uncertain,sentence,re.I):continue
            context=t[max(0,hit.start()-550):min(len(t),hit.end()+1100)]
            if re.search(unrelated,context,re.I):continue
            if all(re.search(g,context,re.I) for g in (*guards,result,done)):return context
        return ""
    rows=[]
    def add(angle,hook,why,priority=7):
        rows.append((angle,why+" The historical experiment does not establish the current stack or results.",hook+" "+PROPOSALS[angle][1]+" Open to a quick 15-minute call?",hook,priority))
    # An offerwall headline sometimes describes two independently executed
    # interventions. A named rewarded-video deployment plus purchase gating
    # and a separate bidder experiment is actionable; combined revenue is not.
    # Do not use a vendor's passing mention of rewarded ads or a proposed test.
    if offerwall_headline(case) and case.get("partner_case") and not case.get("outcome_only_scope") and not re.search(r"\b(?:across|throughout) (?:the |its |their )?(?:app|game|mobile) portfolio\b",t,re.I):
        clauses=re.split(r"(?<=[.!?])\s+|[\n\r]+",case.get("_text",""))
        verified=[x for x in clauses if not re.search(uncertain,x,re.I)
                  and not re.search(unrelated,x,re.I)]
        launched=any(re.search(r"\b(?:implemented|introduced|launched|deployed|rolled out)\b[^.!?;]{0,65}\brewarded video ads?\b",x,re.I)
                     and not re.search(r"\boffer[- ]?walls?\b",x,re.I) for x in verified)
        # No purchase activity is a positive eligibility constraint.
        eligibility=any(re.search(r"\b(?:show|serve|display|showed|served|displayed|eligible|eligibility)\b[^.!?;]{0,95}\b(?:after|following)\s+\d+\s+days?\s+of\s+no\s+(?:in[- ]app purchase|IAP)\s+activity\b",x,re.I)
                        and not re.search(r"\b(?:will|would|could|might|may|plans?|planned|never|not)\b",x,re.I) for x in clauses)
        distinct_offerwall=any(re.search(r"\b(?:implemented|introduced|launched|deployed|rolled out|implement)\b[^.!?;]{0,75}\boffer[- ]?walls?\b",x,re.I)
                               and not re.search(r"\brewarded video\b",x,re.I) for x in verified)
        bidder_test=any(re.search(r"\b(?:A/B test(?:ed|ing)?|tested|randomly assigned)\b[^.!?;]{0,100}\b(?:adding|additional|new|added)\b[^.!?;]{0,45}\b(?:networks?|bidders?|demand sources?)\b",x,re.I) for x in verified)
        if launched and eligibility and distinct_offerwall and bidder_test and re.search(result,t,re.I) and re.search(done,t,re.I) and not re.search(unrelated,t,re.I):
            add("Historical separate rewarded-video auction test",f"I read how {app} tested rewarded videos for users inactive on purchases.",
                "The exact-app case separately documents rewarded-video deployment and an executed bidder test, unlike the offerwall-only intervention. Its combined hybrid monetization outcome cannot establish rewarded-video-only or bidder-only growth. Preserve the established purchase eligibility and reward economics.",14)
            return rows
    if primary_offerwall_case(case):
        add("Historical offerwall diversification",f"I read how {app} previously explored monetization through offerwalls.",
            "The executed historical intervention was an offerwall, not a standard rewarded video placement. TapMind offerwall capability is not established; the reported vendor outcome is not a comparable benchmark for supported ad formats. Any test must use independently confirmed, separate eligible inventory rather than modifying the offerwall.",13)
        return rows
    if offerwall_headline(case):return rows
    # A selective auction with reserved demand routes and enforced creative
    # controls changes eligibility, not merely bidder count.  Parse completed
    # statements independently; an intended goal or generic brand-safety
    # claim cannot establish an executed constraint.  When only the outcome
    # app is linked, make the earlier setup portfolio-level, not a claim of
    # app-specific mediation or current supplier exclusivity.
    sentences=re.split(r"(?<=[.!?])\s+|[\n\r]+",case.get("_text", ""))
    certain=[x for x in sentences if not re.search(uncertain,x,re.I) and not re.search(unrelated,x,re.I)]
    route=any(re.search(r"\b(?:used|reserved|restricted|limited|kept)\b[^.!?]{0,100}\b(?:waterfall|auction|buying route|demand route)\b[^.!?]{0,65}\b(?:exclusively|only|reserved)\b",x,re.I) for x in certain)
    # Distinguish enforcing creative-level review from an aspiration.
    creative=any(re.search(r"\b(?:filtered out|screened|blocked|excluded|removed)\b[^.!?]{0,75}\b(?:ad creatives?|ads?|advertiser categories?)\b",x,re.I) for x in certain)
    test=any(re.search(r"\b(?:tested|piloted|trialed|trialled)\b[^.!?]{0,75}\b(?:hybrid setup|hybrid mediation|auction|bidders?|mediation group)\b",x,re.I) for x in certain)
    outcome=any(re.search(r"\b(?:daily earnings|ad revenue|eCPMs?|ad yield|ARPDAU)\b",x,re.I) and re.search(done,x,re.I) for x in certain)
    if (case.get("partner_case") and route and creative and test and outcome
            and not re.search(r"\b(?:another app|different app|other title|separate app|other game)\b",t,re.I)):
        hook=f"I read the earlier {app} case on balancing auction growth with creative quality."
        add("Historical quality-controlled auction expansion",hook,
            "The earlier publisher experiment describes reserved demand routes, screened creatives and a measured auction test. The combined interventions do not establish demand-only uplift. The route restriction belongs to the historical strategy, not a verified current agreement. Confirm commercial and creative eligibility before testing incremental demand.",13)
    # A quantified geographic ad result is about yield, not audience size or
    # geography of today's users. Require title plus actual executed mediation
    # and the regional result locally, with no sibling-title inference.
    brand=re.split(r"[:|–—]|\s+-\s+",app,1)[0].strip()
    title=r"(?<!\w)"+re.escape(brand)+r"(?!\w)"
    regional=r"\b(?:rest[- ]of[- ]world|non[- ](?:US|UK|domestic)|outside (?:of )?(?:the )?(?:United States|US|United Kingdom|UK|home market)|international markets?|overseas markets?)\b"
    metric=r"\b(?:eCPMs?|CPMs?|ad revenue|ARPDAU|ad yield|fill rate)\b"
    actual=r"\b(?:tested|implemented|adopted|rolled out|introduced|switched to|compared)\b"
    measured=r"\b(?:grew|rose|increased|boosted|improved|delivered|lifted|achieved|growth|increase|boost)\b"
    clean_text=re.sub(r"\[([^\]\n]+)\]\(https://[^)]+\)",r"\1",str(case.get("_text","")))
    clean_text=re.split(r"(?im)^\s*#{0,6}\s*(?:Related resources|Related case studies|Related stories)\s*$",clean_text,maxsplit=1)[0]
    parts=re.split(r"(?<=[.!?])\s+|[\n\r]+",clean_text)
    if len(brand)>=4 and case.get("partner_case"):
        for i,line in enumerate(parts):
            if not (re.search(title,line,re.I) and re.search(actual,line,re.I)
                    and re.search(r"\b(?:mediation|bidding|waterfall|ad demand|ad networks?)\b",line,re.I)):
                continue
            # Include only the anchor sentence and its immediate outcome.
            for outcome_line in parts[i:i+2]:
                if re.search(uncertain,line+" "+outcome_line,re.I) or re.search(unrelated,line+" "+outcome_line,re.I):continue
                direct=bool(re.search(title,outcome_line,re.I))
                refers_back=bool(re.match(r"\s*(?:their |the |this )(?:test|experiment|rollout|trial|implementation)\b",outcome_line,re.I))
                if not (direct or refers_back):continue
                clauses=re.split(r",|;|\b(?:and|but)\b",outcome_line,flags=re.I)
                if re.search(measured,outcome_line,re.I) and any(
                        all(re.search(p,clause,re.I) for p in (regional,metric,r"\d+(?:[.,]\d+)?\s*(?:%|percent)"))
                        and re.search(r"\b(?:higher|lower|grew|rose|growth|increased?|boost(?:ed)?|improve(?:d|ment)?|lift(?:ed)?|declined?|changed?)\b",clause,re.I)
                        for clause in clauses):
                    add("Historical regional yield comparison",f"I read how {app} previously measured different ad-yield outcomes across markets.",
                        "A title-linked executed mediation test reports a separate quantified regional advertising outcome. This supports a market-level incremental-demand experiment, not a current underperforming geography, traffic share, or attribution of a before-and-after lift to demand alone.",12)
                    break
            if any(r[0]=="Historical regional yield comparison" for r in rows):break
    if case.get("outcome_only_scope"):
        add("Historical linked-app ad outcome",f"I saw a published ad-yield result for {app}.",
            "The in-text exact store link verifies the historical measured app, but does not assign the whole publisher's strategy or formats to that app. Avoid a placement or mediation assertion.",2)
        return rows
    if p:=passage(r"\b(?:tested|experiment|compared|validate)\b",r"\bnative ads?\b",r"\bbanner ads?\b",r"\b(?:lock screen|short dwell|short sessions)\b",r"\b(?:faster load time|load time is crucial|render time)\b"):
        add("Historical short-dwell banner yield",f"I read how {app} previously compared banners with native ads for a short-dwell screen.","The app-specific experiment identifies rendering speed as a likely reason for prior yield, so favor compatible demand and measure show rate and task performance.",10)
    # Combined product-discovery and native-format interventions cannot
    # attribute the reported uplift to demand or format alone.  Keep visits
    # and notification cadence fixed to isolate incremental demand.
    complete_native=r"\b(?:tested|implemented|redesigned|rolled out|launched)\b[^.!?]{0,100}\bnative ads?\b"
    notifications=r"\b(?:implemented|launched|introduced|sent|rolled out)\b[^.!?]{0,90}\bpush notifications\b"
    measured=r"\bad revenue\b[^.!?]{0,60}\b(?:grew|increased|improved|quadrupled|doubled|rose)\b"
    p=passage(complete_native,r"\bhelp cent(?:er|re)\b",r"\b(?:feature discovery|discover\w*|engagement)\b",r"\b(?:IAP|in[- ]app purchase)\b")
    def completed(regex,ctx):
        for m in re.finditer(regex,ctx,re.I):
            prior=ctx[max(0,m.start()-90):m.start()].rsplit(".",1)[-1]
            if not re.search(uncertain,prior+" "+m.group(),re.I):return True
        return False
    if p and completed(notifications,p) and completed(measured,p) and not re.search(r"\b(?:another|different|other|separate) app(?:'s)?\b",p,re.I):
        add("Historical native yield and feature discovery",f"I read how {app} tested Help Center native ads alongside feature-discovery notifications.","The historical result combined changes to ad design and user engagement; demand uplift cannot be isolated from the reported total, so hold traffic and notification cadence fixed and protect the core task.",10)
    if p:=passage(r"\b(?:integrated|implemented|introduced|launched|deployed|tested|rolled out)\b[^.!?]{0,110}\bapp[- ]open ads?\b",r"\b(?:capp?ed|capping|limited|frequency cap|twice a day|two opens per day)\b",r"\b(?:retention|user experience|listener experience|negative reviews)\b"):
        cap="a two-per-day app-open cap" if re.search(r"\b(?:twice a day|two opens per day|two per day|2 per day|twice daily)\b",p,re.I) else "an app-open ad cap"
        add("Historical app-open frequency cap",f"I read how {app} earlier tested {cap}.","The completed experiment explicitly capped app-open ads and monitored user experience.")
    if p:=passage(r"\b(?:tested|implemented|introduced|enabled|rolled out|launched)\b[^.!?]{0,160}\brewarded (?:video )?(?:ads?|ad placements?|placements?)\b",r"\b(?:non[- ]pay(?:ers?|ing (?:players|users))|free players)\b",r"\b(?:segmentation|cooldown|capping|ad gates|D30\+?)\b"):
        add("Historical segmented rewarded rollout",f"I read how {app} earlier tested rewarded ads for non-paying users with segmentation and frequency controls.","The completed experiment explicitly segmented non-payers with safeguards.",9)
    reward=r"\b(?:voice effects?|effects?|filters?|templates?)\b"
    if p:=passage(r"\b(?:implemented|introduced|offered|provided|used|added|tested|integrated|let|allowed)\b[^.!?]{0,140}\brewarded (?:video )?ads?\b",reward,r"\b(?:one rewarded (?:video )?ad for each|per (?:voice )?effect|unlock|opt[- ]in|option(?:al)?|in exchange|A/B test)\b"):
        # Tie a named feature to an actual unlock, not a random item in the article.
        match=re.search(r"\b(?:unlock(?:ing)?|for each|in exchange for|per)\b[^.!?]{0,55}?("+reward+r")",p,re.I)
        if match:
            item=match.group(1).lower()
            add("Historical optional feature unlock",f"I read how {app} earlier tested optional rewarded ads for {item}.","The case documents a feature-level opt-in value exchange, not a guessed placement.")
    if p:=passage(r"\b(?:implemented|introduced|adopted|switched|moved|tried|tested|integrated|turned to|decided to try|trying out)\b[^.!?]{0,140}\b(?:real[- ]time |in[- ]app )?bidding\b",r"\b(?:crashes?|crash rate|instability|stability|stable|SDKs?|operational hiccups)\b",r"\b(?:eCPMs?|ARPDAU|revenue|operational efficiency)\b"):
        add("Historical auction yield with stability protection",f"I read how {app} earlier tested bidding to improve yield while addressing stability and overhead.","The completed auction work addresses monetization and earlier performance constraints, not current crashes.")
    if p:=passage(r"\b(?:tested|piloted|trialed|implemented|adopted|switched to|moved to)\b[^.!?]{0,120}\bmediation\b",r"\b(?:several|multiple|different) (?:mediation )?platforms\b",r"\b(?:complex workflows|operational workload|complicated workflows|inconsistent[^.!?]{0,50}user experiences)\b",r"\b(?:better ads? quality|improv\w* ads? quality)\b",r"\bretention\b"):
        add("Historical mediation consolidation and ad quality",f"I read how {app} previously consolidated mediation to improve ad quality and retention.","Prior fragmentation harmed the experience; test compatible demand within the existing system rather than ask for another mediation platform.",9)
    if p:=passage(r"\b(?:A/B tests?|A/B tested|tested|testing|evaluated|experimented with)\b[^.!?]{0,130}\bbanner ads?\b",r"\bbanners?(?: ads?)?\b[^.!?]{0,110}\b(?:as much revenue as|comparable revenue to|matched|outperformed|earned more than)\b[^.!?]{0,55}\binterstitials?\b",r"\b(?:user experience|retention|organic downloads|reviews)\b"):
        add("Historical banner versus fullscreen yield",f"I read how {app} previously tested banners alongside interstitials.","The historical format comparison suggests testing existing non-fullscreen yield first, rather than increasing interruption frequency.",9)
    # A reward with a real service delivery cost must cover that cost;
    # additional demand is different from adding forced impressions or increasing the benefit.
    if p:=passage(r"\b(?:implemented|introduced|adopted|tested|rolled out|launched)\b[^.!?]{0,100}\brewarded interstitial ads?\b",r"\b(?:free (?:mobile )?data|internet access at no (?:monetary )?cost|no.cost internet access)\b",r"\b(?:watching an ad|watch an ad|in exchange for|opt[- ]in)\b",r"\b(?:ad frequency|frequency controls?|frequency caps?)\b"):
        add("Historical rewarded connectivity access",f"I read how {app} previously used rewarded interstitial ads to offer free connectivity.","The documented reward is a service with a delivery cost; compare the incremental net yield of the existing opt-in placement, not simply more impressions.",10)
    # A responsive banner's size policy is a distinct UX intervention.
    # Do not attribute its historical format uplift to incremental demand.
    if p:=passage(r"\b(?:adopted|decided to adopt|implemented|tested|introduced|rolled out)\b[^.!?]{0,100}\badaptive banners?\b",r"\b(?:screen sizes?|device orientations?|screen dimensions?)\b",r"\b(?:user experience|engagement|CTR|click.through|layout)\b"):
        add("Historical responsive banner geometry",f"I read how {app} previously adopted adaptive banners for different screen sizes.", "The experiment changes format geometry, not auction demand. Test compatible incremental demand at the same layout and compare rendering, viewability and yield separately from format changes.",10)
    # Reward amount changes alter the supply of completed impressions;
    # the resulting revenue growth cannot be treated as demand uplift.
    if p:=passage(r"\b(?:A/B tests?|A/B tested|tested|experimented with|varied)\b[^.!?]{0,110}\b(?:reward amounts?|reward values?|coin incentives?)\b",r"\brewarded (?:video )?(?:ads?|completion|videos?)\b",r"\b(?:watching rewarded videos|impressions per daily active user|completion|reward uptake|player retention)\b"):
        add("Historical reward economy experiment",f"I read how {app} previously tested reward amounts for opt-in video.", "The completed reward-economy experiment may change uptake and impression volume. Preserve the reward and eligibility while measuring the separate effect of additional demand.",8)
    # Prior concentration and a simultaneous configuration overhaul do not
    # demonstrate incremental demand alone. Evaluate bidder diversity and
    # net yield without replicating the previous ad-load increase.
    if p:=passage(r"\b(?:added|integrated|introduced|expanded|diversified)\b[^.!?]{0,100}\b(?:ad networks?|ad sources?|demand sources?)\b",r"\b(?:concentrat\w+|over[- ]dependen\w+|dependen\w+ on (?:a few|few|two))\b",r"\binterstitials?\b",r"\b(?:frequency|timing|placements?)\b",r"\b(?:impressions|ad requests)\b"):
        add("Historical demand concentration experiment",f"I read how {app} previously diversified its interstitial demand.", "The past case combined more networks and ad configuration changes; it cannot isolate demand incrementality or establish present concentration. Test non-overlapping buyers without adding impressions or interruptions.",10)
    # A randomized auction-vs-waterfall experiment on a previously
    # optimized rewarded format supports an incremental-demand test, not
    # an assumption of current mediation or a replication of past uplift.
    # The denominator is part of the evidence: self-selected viewers
    # vs non-viewers are not a randomized experiment; a provider's share of
    # all rewarded impressions is not incremental impression growth.
    if case.get("partner_case") and not re.search(unrelated,clean_text,re.I):
        cohort_label=re.sub(r"^the\s+","",re.split(r"[:|–—]|\s+-\s+",app,1)[0].strip(),flags=re.I)
        cohort_target=r"(?<!\w)"+re.escape(cohort_label)+r"(?!\w)"
        obs=next((x for i,x in enumerate(parts) if (
            len(cohort_label)>=5 and re.search(cohort_target," ".join(parts[max(0,i-1):i+1]),re.I)
            and re.search(r"\b(?:users?|players?) who opted[ -]in\b",x,re.I)
            and re.search(r"\bretention\b",x,re.I)
            and re.search(r"\b(?:than|vs\.?|versus|compared (?:with|to))\b.{0,80}\b(?:didn['’]t opt[ -]in|did not opt[ -]in|non[- ]opt[ -]in|non[- ]viewers?|did not watch|non[- ]watchers?)\b",x,re.I)
            and re.search(r"\b(?:higher|greater|lower|stronger)\b",x,re.I)
            and not re.search(r"\b(?:might|could|would|if|expect|hope|project|predict)\b",x,re.I))),"")
        intro=any(re.search(r"\b(?:integrated|introduced|launched|rolled out|implemented)\b.{0,65}\brewarded (?:video )?ads?\b",x,re.I)
                  and re.search(cohort_target,x,re.I) and not re.search(uncertain,x,re.I) for x in parts)
        purchase=bool(re.search(r"\b(?:in[- ]app purchases?|IAP|non[- ]purchasers?|purchase conversion)\b",clean_text,re.I))
        if obs and intro and purchase:
            why="The prior retention comparison used self-selected ad viewers versus non-viewers, so selection bias prevents attributing the difference to ads or a demand source."
            if re.search(r"\b(?:accounted for|represented|made up|comprised)\s+\d+\s*%\s+of (?:all |total )?rewarded (?:video |ad )?impressions\b",clean_text,re.I):
                why+=" The reported impression percentage is provider share, not incremental growth."
            add("Historical opt-in cohort comparison",f"I read how {app} previously assessed opt-in rewarded ads alongside purchases and retention.",why,11)
    if p:=passage(r"\b(?:tested|trialed|trialled|piloted|experimented with)\b[^.!?]{0,130}\bbidding\b[^.!?]{0,100}\brewarded (?:video|ads?)\b",
                  r"\b(?:randomly (?:split|assigned|allocated)|randomi[sz]ed|random assignment)\b",
                  r"\b(?:control group|control arm)\b(?:(?!\b(?:not|never|instead|without|no)\b)[^.!?]){0,120}\bwaterfall\b",
                  r"\b(?:experimental group|treatment group|test group|experimental arm)\b(?:(?!\b(?:not|never|instead|without|no)\b)[^.!?]){0,120}\bbidding\b",
                  r"\b(?:rewarded video|rewarded ads?)\b",r"\b(?:ARPDAU|ad revenue|net revenue)\b"):
        add("Historical controlled rewarded auction experiment",f"I read how {app} previously compared bidding with waterfall on rewarded ads in a controlled test.","The prior comparison isolated auction mechanics on an optimized format. Test incremental demand against today's approved auction while protecting the reward, free-user experience and paid conversion.",12)
    return rows

def publisher_screen_rule_case(case, identity):
    """A read company experiment is a question for a target app, not an app outcome."""
    if (case.get("context_only") or not case.get("partner_case") or not case.get("monetization")
        or case.get("exact_app") or case.get("read_mode") not in {"page text","article extract"}):
        return None
    # Use the full store developer label, allowing only a terminal legal suffix.
    owner=re.sub(r"(?:[, .]+(?:inc|limited|ltd|llc|corp|gmbh))\.?$","",str(identity.get("publisher","")),flags=re.I).strip()
    if len(owner)<7 or not case.get("source"):return None
    title=str(case.get("title",""))
    body=re.split(r"(?im)^\s*#{0,6}\s*(?:Related resources|Related case studies|Related stories)\s*$",str(case.get("_text","")),maxsplit=1)[0]
    name=r"(?<!\w)"+re.escape(owner)+r"(?!\w)"
    if not re.search(name,title,re.I) or not re.search(name,body,re.I):return None
    # A company named in a vendor headline must also be the described publisher,
    # not a quoted competitor, another customer or a merely proposed rollout.
    t=re.sub(r"\s+"," ",body)
    if not re.search(name+r"[^.!?]{0,110}\b(?:publisher|app developer|mobile studio|app studio)\b",t,re.I):return None
    challenge=r"\bmanual(?:ly)?\b[^.!?]{0,130}\binterstitial(?: ads?)? (?:triggers?|placements?)\b"
    rollout=r"\b(?:automated|automating|started using|adopted|implemented|switched to)\b[^.!?]{0,140}\b(?:screen (?:count|rules?|monetization)|auto ads|time interval)\b"
    controls=r"\bscreen count\b[^.!?]{0,70}\btime interval\b|\btime interval\b[^.!?]{0,70}\bscreen count\b"
    metric=r"\b(?:ARPDAU|IMPDAU|ad revenue|show rate)\b"
    measured=r"(?:\+?\d+(?:\.\d+)?\s*%[^.!?]{0,50}"+metric+"|"+metric+r"[^.!?]{0,50}\d+(?:\.\d+)?\s*%)"
    if not all(re.search(x,t,re.I) for x in (challenge,rollout,controls,measured)):return None
    if re.search(r"\b(?:plans? to (?:adopt|implement|automate)|will (?:adopt|implement|automate)|another publisher|unrelated publisher|not yet implemented)\b",t,re.I):return None
    hook=f"I read how {owner} previously automated interstitial screen rules."
    why="Verified publisher-level historical deployment and measured outcomes, not evidence that this title uses those triggers or that additional demand caused the uplift. Do not increase impressions to replicate the historical result."
    return "Historical publisher screen-rule monetization",why,hook,PROPOSALS["Historical publisher screen-rule monetization"][1]

def publisher_title_collision(case,identity):
    """A company and one of its apps can share a brand. Require the actual
    experiment target in the article rather than attributing the headline.
    Only explicit named experiment subjects trigger the negative gate.
    """
    if not case.get("partner_case") or case.get("read_mode") not in {"page text","article extract"}:
        return False
    owner=re.sub(r"(?:[, .]+(?:inc|limited|ltd|llc|corp|gmbh|jsc|ead|plc))\.?$","",str(identity.get("publisher","")),flags=re.I).strip()
    app=re.split(r"\s+[-–—|]\s+|[:™®]",str(identity.get("app","")),maxsplit=1)[0].strip()
    normalize=lambda x: ' '.join(re.findall(r"\w+",x.casefold()))
    if len(owner)<5 or normalize(app)!=normalize(owner):return False
    own=r"(?<!\w)"+re.escape(owner)+r"(?!\w)"
    title=str(case.get("title",""))
    if not re.search(own,title,re.I):return False
    body=re.split(r"(?im)^\s*#{0,6}\s*(?:Related resources|Related case studies|Related stories)\s*$",str(case.get("_text","")),maxsplit=1)[0]
    # Establish that the shared brand in the body is actually the company label.
    if not re.search(own+r"[^.!?\n]{0,100}\b(?:game production company|game developer|mobile app publisher|game studio|app publisher|app developer)\b",body,re.I):return False
    # The following anchored fragments isolate named title from adjacent prose.
    # No fuzzy inference from related links or portfolio lists.
    patterns=(r"\boperational success of\s+(.{3,95}?)(?=,|[.!?\n])",
              r"\b(?:ad strategy|ad monetization strategy|advertising strategy) for\s+(.{3,95}?)(?=,\s+(?:resulting|leading|which|yielding)|[.!?\n])")
    targets=[]
    for pattern in patterns:
        for match in re.finditer(pattern,body,re.I):
            value=match.group(1).strip(" \"“”'’")
            if not re.search(r"\b(?:their|the|our|its|another|all|multiple|players?|users?|apps?|games?|publishers?)\b",value,re.I):
                targets.append(normalize(value))
    if not targets:return False
    # If either target could be the app/brand (including longer variant), retain
    # ordinary exact-app adjudication. Only internally consistent mismatch gates.
    return all(normalize(app) not in x and x not in normalize(app) for x in targets) and len(set(targets))==1

def footnote_banner_scope(case,identity):
    """Only numbered, matching outcome and dataset footnotes scope the result.
    Distinguish the named platform/title from related portfolio products.
    Missing, conflicting or non-matching notes remain context, not proof.
    """
    if not case.get("partner_case") or case.get("read_mode") not in {"page text","article extract"}:return None
    normal=lambda x:re.sub(r"[^a-z0-9]","",str(x).casefold())
    owner=re.sub(r"(?i)[, .]+(?:pte|inc|limited|ltd|llc|corp|gmbh|jsc)\.?$","",str(identity.get("publisher",""))).strip()
    if len(normal(owner))<5 or normal(owner) not in normal(case.get("title","")):return None
    app=re.split(r"\s+[-–—|]\s+|[:™®]",str(identity.get("app","")),maxsplit=1)[0]
    target=normal(app)
    if len(target)<6:return None
    source=str(identity.get("source",""))
    platform="android" if "play.google.com/store/apps/details" in source else ("ios" if "apps.apple.com/" in source or "itunes.apple.com/" in source else "")
    if not platform:return None
    body=re.split(r"(?im)^\s*#{0,6}\s*(?:Related resources|Related case studies|Related stories)\s*$",str(case.get("_text","")),maxsplit=1)[0]
    # Resolve superscript/markdown/plain notes but never infer an unmarked claim.
    body=body.translate(str.maketrans("¹²³⁴⁵⁶⁷⁸⁹","123456789"))
    marker=r"(?:\^\{(\d{1,2})\}|\[(\d{1,2})\]|\((\d{1,2})\)|(?<=\S)(\d{1,2}))"
    notes={}
    for line in body.splitlines():
        m=re.match(r"^\s*(?:\^\{(\d{1,2})\}|\[(\d{1,2})\]|\((\d{1,2})\)|(\d{1,2})[.)]?)[ :]*([^,]{3,100})\s+(?:internal|publisher|first.party) data,\s*([^,\n]{3,100}?)\s+(Android|iOS),\s*([^\n]*\b20\d{2}\b[^\n]*)$",line,re.I)
        if m and normal(m[5])==normal(owner):
            notes.setdefault(next(x for x in m.groups()[:4] if x),set()).add((normal(m[6]),m[7].casefold()))
    if not notes:return None
    refs={}
    for m in re.finditer(r"\bbanner\s+(ARPDAU|eCPM)\s*"+marker,body,re.I):
        # The body needs a completed seller intervention and positive measured outcome.
        if not re.search(r"\d+\s*%[^;.!?]{0,90}\b(?:increase|lift|growth|improvement)\b|\b(?:increase|lift|growth|improvement)\b[^;.!?]{0,90}\d+\s*%",body[max(0,m.start()-100):m.start()],re.I):continue
        refs.setdefault(m[1].casefold(),set()).add(next(x for x in m.groups()[1:] if x))
    if not refs:return "hold"
    # All referenced dataset notes must match. An incomplete outcome is held.
    ids=set().union(*refs.values())
    named=set().union(*(notes.get(i,set()) for i in ids))
    if named and (any(n!=(target,platform) for n in named) or any(i not in notes for i in ids)):return "hold"
    if set(refs)!={"arpdau","ecpm"} or named!={(target,platform)}:return "hold"
    if not re.search(r"\b(?:implemented|integrated|adopted|rolled out)\b[^.!?]{0,100}\b(?:SDK|bidding|auction)\b",body,re.I):return "hold"
    if not re.search(r"\b(?:brand (?:demand|spend)|advertiser diversification)\b",body,re.I):return "hold"
    return "Historical app-specific banner brand demand"


def portfolio_metric_scope(case, identity, *, allow_preview=False):
    """A target named in a buyer-side or introductory passage cannot inherit
    title-specific seller-side results elsewhere. Returns a portfolio action
    only when the actual studio is named and a completed seller-side test is
    separately documented. Paragraphs/sentences mentioning the target never
    borrow action or metric from another sentence."""
    if not case.get("partner_case") or (case.get("read_mode") not in {"page text","article extract"} and not allow_preview):
        return None
    # Some localized store titles do not match Latin article names. Use only
    # the exact listing's printed legal developer and self-described product name.
    # A company-level pre/post comparison remains portfolio evidence, even if
    # the target product is introduced in the story.
    legal=identity.get("store_legal_owner","")
    label=identity.get("store_self_name","")
    if legal and label and identity.get("store_legal_source")==identity.get("source"):
        norm=lambda x:re.sub(r"[^a-z0-9]","",x.lower())
        owner=re.sub(r"(?i)[, .]+(?:co[,. ]+)?(?:ltd|limited|inc|corp|llc)\.?$","",legal).strip()
        title=str(case.get("title",""))
        body=str(case.get("_text",""))
        named_owner=r"(?<!\w)"+re.escape(owner)+r"(?!\w)"
        introduction=re.search(r"(?m)([A-Z][A-Za-z0-9 &'-]{5,60}),\s+operated by ([A-Z][A-Za-z0-9 &'.-]{2,60}),",body)
        if len(owner)>=5 and introduction and re.search(named_owner,title,re.I) and re.search(named_owner,introduction[2],re.I) and re.search(r"\b(?:overall|total)\s+CPM\b",body,re.I) and re.search(r"\bprogrammatic\s+eCPM\b",body,re.I):
            # If a named sister product is the introduction, preserve it as
            # context only. Do not derive scope from the shared legal owner.
            if norm(label)!=norm(introduction[1]):return "hold"
            # Require measured separated denominators plus genuine completed
            # integration and brand-access/operational evidence, not ambitions.
            clauses=re.split(r"(?<=[.!?])\s+|;|\n{2,}",re.sub(r"(?m)^\s*#{1,6}\s*","",body))
            result=bool(re.search(r"(?im)^\s*#{0,6}\s*\d+\s*%\s*#{0,6}\s*(?:overall|total)\s+CPM\b",body)) or any(re.search(r"\b(?:overall|total)\s+CPM\b",x,re.I) and re.search(r"\d+\s*%",x) for x in clauses)
            programmatic=bool(re.search(r"(?im)^\s*#{0,6}\s*\d+\s*%\s*#{0,6}\s*programmatic\s+eCPM\b",body)) or any(re.search(r"\bprogrammatic\s+eCPM\b",x,re.I) and re.search(r"\d+\s*%",x) for x in clauses)
            completed=bool(re.search(r"\b(?:integrated|implemented|adopted|tested|rolled out)\b[^.!?]{0,110}\b(?:mediation|auction|SDK)\b|\bSDK\b[^.!?]{0,100}\b(?:integrated|implemented)\b",body,re.I))
            if (result and programmatic and completed and re.search(r"\b(?:premium|unique)\s+brand (?:spend|demand)\b",body,re.I)
                    and re.search(r"\b(?:ad monetization|ad operations|workforce|operational workload)\b",body,re.I)
                    and re.search(r"\b(?:before and after|pre[- ]and post|(?:three|3) weeks|weeks before)\b",body,re.I)
                    and not re.search(r"\b(?:no increase|did not improve|planned to integrate|not yet integrated)\b",body,re.I) and not any(re.search(r"\b(?:overall|total)\s+CPM\b|\bprogrammatic\s+eCPM\b",x,re.I) and re.search(r"\b(?:decreased|declined|fell|dropped)\b",x,re.I) for x in clauses)):
                return "Historical publisher brand-demand efficiency"
            return "hold"
    owner=re.sub(r"(?:[, .]+(?:pte|inc|limited|ltd|llc|corp|gmbh|jsc))\.?$", "",str(identity.get("publisher","")),flags=re.I).strip()
    owner=re.sub(r"(?:[, .]+(?:pte|inc|limited|ltd|llc|corp|gmbh|jsc))\.?$", "",owner,flags=re.I).strip()
    app=re.split(r"\s+[-–—|]\s+|[:™®]",str(identity.get("app","")),maxsplit=1)[0].strip()
    if len(owner)<5 or len(app)<7 or owner.casefold()==app.casefold():return None
    own=r"(?<!\w)"+re.escape(owner)+r"(?!\w)"
    target=r"(?<!\w)"+re.escape(app)+r"(?!\w|\s+(?:2|II|III)\b)"
    title=str(case.get("title",""))
    body=re.split(r"(?im)^\s*#{0,6}\s*(?:Related resources|Related case studies|Related stories)\s*$",str(case.get("_text","")),maxsplit=1)[0]
    if not re.search(own,title,re.I) or re.search(target,title,re.I) or not re.search(own,body,re.I):return None
    sentences=re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])|\n+",body)
    named=[x for x in sentences if re.search(target,x,re.I)]
    if not named:return None
    buyer=r"\b(?:ROAS|CPI|CVR|user acquisition|ad spend|UA campaigns?|acquisition campaigns?|ad creatives?|creative delivery|video ads? for|campaigns? launch)\b"
    seller=r"\b(?:rewarded ads?|interstitials?|banners?|ad mediation|in-app bidding|ad revenue|eCPM|ARPDAU|ad networks?|ad formats?|ad placements?)\b"
    seller_action=r"\b(?:tested|implemented|integrated|incorporated|introduced|added|expanded|diversified|applied|used|leveraged|adopted|ran|running|increased|improved|earned|generated|contributed|doubled|lift)\b"
    intro=r"\b(?:created|creates|develops?|developed|games? like|titles? like|including|such as|specializes|known for)\b"
    # Exact-target sentence with a seller intervention wins over company scope.
    # A buyer-side result labelled 'ad revenue ROAS' is an acquisition result.
    if any(re.search(seller,x,re.I) and re.search(seller_action,x,re.I) and not re.search(buyer,x,re.I) for x in named):return None
    if not all(re.search(buyer,x,re.I) or re.search(intro,x,re.I) for x in named):return None
    # Exclude named sentences and paid-acquisition sentences before measuring
    # studio-level operational/ad outcomes. Require explicit company scope.
    rest=" ".join(x for x in sentences if x not in named and not re.search(buyer,x,re.I))
    portfolio=r"\b(?:portfolio|their games|their titles|the studio|the team|ad operations)\b"
    if not re.search(seller,rest,re.I):return None
    if not re.search(portfolio,rest,re.I):return "hold"
    metric=r"\b(?:ARPDAU|ad revenue|eCPM|ad operations|resource savings)\b"
    done=r"\b(?:increased?|improved|lift|reduced|doubled|contributed|savings|boosted)\b"
    # Completed positive evidence must be local to a seller outcome,
    # not joined across separate acquisition or unrelated sentences.
    clauses=[x for x in sentences if x not in named and not re.search(buyer,x,re.I)]
    if not any(re.search(metric,x,re.I) and re.search(done,x,re.I) for x in clauses):return "hold"
    if any(re.search(r"\b(?:not yet|never|did not|plans? to|will test|would test|declined|decreased|fell|dropped|no (?:lift|increase|improvement))\b",x,re.I) and re.search(seller,x,re.I) for x in clauses):return "hold"
    if re.search(r"\b(?:applied|tested|implemented|adopted|integrated|using)\b[^.!?]{0,120}\b(?:bidding|bidder)\b",rest,re.I) and re.search(r"\b(?:ad operations|resource savings|manual|time efficiency|waterfalls?)\b",rest,re.I):
        return "Historical publisher auction efficiency"
    if re.search(r"\b(?:incorporated|introduced|implemented|added|integrated|uses?)\b[^.!?]{0,110}\brewarded ads?\b",rest,re.I) and re.search(r"\b(?:opt-in|reward types?|in-game (?:items|currency))\b",rest,re.I) and re.search(r"\b(?:ad networks?|demand sources?)\b",rest,re.I):
        return "Historical publisher reward and demand diversification"
    return "hold"

def portfolio_metric_proposal(case,identity):
    angle=portfolio_metric_scope(case,identity)
    if angle not in PROPOSALS:return None
    owner=identity.get("store_legal_owner") or identity.get("publisher","")
    if angle=="Historical publisher brand-demand efficiency":
        return angle,"The earlier partner case reports publisher-level pre/post overall CPM and programmatic eCPM separately. Premium brand demand and workload savings were concurrent; neither causality nor a current title-level result is established.",f"I read about {owner}'s earlier work on premium brand demand and ad-operations efficiency.",PROPOSALS[angle][1]
    hook=(f"I read about {owner}'s earlier work on bidding efficiency." if angle=="Historical publisher auction efficiency" else f"I read about {owner}'s earlier work on opt-in rewards and demand diversification.")
    why="The named app appears in a paid-acquisition or introductory passage, while the seller-side results belong to the studio. Neither historical figures nor mediation are verified for the target app today."
    return angle,why,hook,PROPOSALS[angle][1]
