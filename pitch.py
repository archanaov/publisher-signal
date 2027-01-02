import re
from case_actions import scoped_revenue_route, board_game_store_alias, scoped_experiment, app_channel_scope, offerwall_headline, action_candidates, PROPOSALS, publisher_screen_rule_case, publisher_title_collision, portfolio_metric_scope, portfolio_metric_proposal, footnote_banner_scope, explicit_shared_brand_portfolio
from store_review_reasoning import review_opportunities
from opportunity_reasoning import historical_metric_scope, current_objectives, compare_opportunities, publisher_no_ads_policy, inventory_adjudication

MARKETS = ("India", "Brazil", "Indonesia", "Japan", "Mexico", "United States", "Latin America", "South Korea", "Saudi Arabia")
DEMAND="TapMind brings programmatic demand alongside direct budgets from agencies and brands."

def outreach_context_allowed(text, url):
    """Do not paste private research-tool findings into outward contact text."""
    if re.search(r"\b(?:appgoblin|sensor\s*tower|app\s*magic|similarweb|data\s*ai|apptopia|modeled|modelled|estimated)\b",text,re.I):return False
    return not re.search(r"(?:appgoblin|sensortower|appmagic|similarweb|data\.ai|apptopia)\.",url,re.I)

def clean(s):
    return re.sub(r"\W+"," ",s.casefold()).strip()

def implemented_format_evidence(text):
    """Executed advertising formats only, not suggested/planned placements.
    Pair a past implementation sentence with its documented UX/yield context.
    This also admits partner cases describing actual format design without a number.
    """
    t=re.sub(r"\s+"," ",text or "")
    executed=r"(?:integrated|added|implemented|launched|incorporated|activated|activating|leveraged|optimized|optimised|introduced|deployed|enabled|expanded|used|adopted|unlocked)"
    neg=r"\b(?:plans?|planning|planned|intends?|propos(?:ed|es)|consider(?:ed|s|ing)|explor(?:ed|es|ing)|would|could|will|not|never|without)\b"
    context=r"\b(?:revenue|yield|eCPMs?|fill rates?|user experience|content flow|content consumption|immersive|seamless|engagement|competition|auction)\b"
    # Ordering favors the most product-specific implementation in the same case.
    families=[
        ("Historical native MREC strategy", r"(?:medium[- ]rectangle\s*(?:\(MREC\))?\s*(?:native\s*)?(?:ad(?:s|vertising)?|format|placements?|units?)|\bMREC\b[^.!?]{0,30}\b(?:native|ads?|format|placements?|units?)\b|native[^.!?]{0,30}\bMREC\b)", "native medium rectangle (MREC) ads"),
        ("Historical native reel/video strategy", r"(?:native\s+(?:reel[- ]style|video)(?:\s+ads?|\s+ad\s+formats?)?|reel[- ]style\s+(?:native\s+)?ads?)", "native reel-style or native video ads"),
        ("Historical fullscreen and rewarded strategy", r"(?:interstitials?(?:\s+ad\s+experiences?)?\s*,?\s*(?:and|alongside|plus|&)\s*rewarded(?:\s+video)?\s*(?:ads?|formats?|experiences?)|rewarded(?:\s+video)?\s*(?:ads?|formats?)\s*(?:and|alongside|plus|&)\s*interstitials?)", "interstitial and rewarded ad formats"),
        ("Historical outstream video strategy", r"(?:outstream\s+(?:video|ads?|video ads?)|video\s+and\s+native\s+demand\s+(?:with|into|in)\s+(?:its |existing |their )?banner\s+supply)", "outstream video and existing display inventory"),
    ]
    for angle,fmt,description in families:
        for m in re.finditer(r"\b"+executed+r"\b[^.!?]{0,155}\b"+fmt+r"\b",t,re.I):
            # Reject modal/future/negated implementation, but don't let a
            # neighboring sentence about future formats poison a past action.
            lead=t[max(0,m.start()-100):m.start()].rsplit(".",1)[-1].rsplit("?",1)[-1].rsplit("!",1)[-1]
            if re.search(neg,lead,re.I):continue
            passage=t[max(0,m.start()-320):min(len(t),m.end()+320)]
            if re.search(context,passage,re.I):
                if angle=="Historical native reel/video strategy":
                    description="native reel-style ads" if re.search(r"reel[- ]style",m.group(),re.I) else "native video ads"
                return angle,description
    return None

def documented_paid_inventory(text):
    """Accept only a completed, locally supported ad-format action.
    This is a conservative general fallback, after the narrower case rules.
    Do not infer active placements, outcomes, or mediation from historical copy.
    """
    families = (
        ("rewarded interstitial", r"rewarded interstitial(?: ads?| placements?| units?| inventory)?"),
        ("rewarded video", r"rewarded (?:video )?ads?|rewarded (?:ad )?(?:placements?|inventory|units?)"),
        ("interstitial", r"(?<!rewarded )interstitial(?: video)? (?:ads?|placements?|units?|inventory)|(?<!rewarded )interstitials"),
        ("banner", r"banner (?:ads?|placements?|units?|inventory)|display banners"),
        ("native", r"native (?:ads?|placements?|units?|inventory)"),
        ("in-stream video", r"(?:in[- ]stream|pre[- ]roll|mid[- ]roll) (?:video )?(?:ads?|placements?|units?|inventory)"),
        ("app-open", r"app[- ]open (?:ads?|placements?|units?|inventory)"),
    )
    action = r"\b(?:introduced|implemented|integrated|adopted|deployed|launched|ran|used|tested|optimized|optimised|monetized|monetised|served|added|enabled|expanded|increased revenue from|improved yield from)\b"
    result = r"\b(?:ad revenue|ad yield|eCPMs?|fill rates?|ad monetization|ad monetisation|ARPDAU|ad earnings|ad performance|revenue growth)\b"
    uncertain = r"\b(?:not|never|could|would|will|should|plans?|planned|planning|consider(?:s|ed|ing)?|propos(?:ed|es)|intends?|potential|example|another app|other apps)\b"
    sentences = re.split(r"(?<=[.!?])\s+|[\n\r]+", text or "")
    for n,sentence in enumerate(sentences):
        if len(sentence) > 600 or re.search(uncertain, sentence, re.I):
            continue
        for label,fmt in families:
            pattern = r"(?:"+action+r"[^.!?;]{0,90}\b(?:"+fmt+r")\b|\b(?:"+fmt+r")\b[^.!?;]{0,65}\b(?:were|was|have been|had been)\s+(?:introduced|implemented|integrated|deployed|launched|tested|optimized|optimised|served|added|enabled)\b)"
            if not re.search(pattern,sentence,re.I):
                continue
            adjacent = " ".join(sentences[max(0,n-1):n+2])
            if re.search(result,adjacent,re.I):
                return label
    return None


def product_ad_guard(identity):
    """Product context from verified store features, never from estimates."""
    f=identity.get("product_features",{})
    return next((guard for feature,guard in (
        ("financial_transactions","without interrupting payments or using sensitive financial data"),
        ("walking_rewards","without interfering with step rewards or using sensitive activity data"),
        ("language_learning","without interrupting lessons or reducing paid learning features"),
        ("live_audio","without interrupting listening or delaying station playback"),
        ("editorial_feed","without disrupting reading or reserved premium campaigns"),
        ("video_entertainment","without increasing playback interruptions"),
        ("alarm_utility","without disrupting wake-up tasks"),
        ("transport_live_status","without delaying live status"),
        ("call_identity","without interrupting calls"),
        ("episodic_audio","without interrupting listening"),
        ("episodic_video","without interrupting episodes"),
        ("document_editing","without disrupting document editing"),
        ("driving_missions","outside active driving sessions"),
        ("vehicle_racing","outside active driving sessions"),
        ("merge_puzzles","without interrupting puzzle progression"),
        ("competitive_matches","without interrupting competitive matches"),
        ("level_puzzles","without interrupting puzzle solving"),
        ("daily_games","without interrupting puzzles"),
        ("live_scores","without slowing live scores"),
        ("weather_alerts","without obscuring weather alerts"),
        ("photo_tools","without interrupting photo tasks"),
        ("health_tracking","without using sensitive health data"),
        ("membership","while protecting membership value"),
    ) if f.get(feature)),
       "without using sensitive financial data or disrupting comparison and purchase decisions" if re.search(r"\b(?:finance|financial)\b",str(identity.get("category") or ""),re.I) else
       "while protecting purchase conversion" if identity.get("iap_disclosed") else
       "without increasing ad frequency")



def named_experiment_text(case,app):
    """An unnamed sibling experiment cannot establish this app's own auction.
    Preserve separately named placement evidence, omit the ambiguous sentence
    and immediately following bidder-experiment references."""
    body=str(case.get("_text",""))
    target=re.split(r"[:™®]|\s+[-–—|]\s+",app,1)[0].strip()
    if len(target)<5:return body
    if not re.search(r"(?<!\w)"+re.escape(target)+r"(?!\w)",body,re.I):return body
    anonymous=r"\b(?:one of (?:its|their|our|the) (?:games|apps|titles)|an unnamed (?:game|app|title)|another (?:game|app|title))\b"
    experiment=r"\b(?:bid(?:ding|ders?)|waterfall|auction)\b"
    sentences=re.split(r"(?<=[.!?])\s+|[\n\r]+",body)
    removed=False; filtered=[]
    for sentence in sentences:
        if re.search(anonymous,sentence,re.I) and re.search(experiment,sentence,re.I):
            removed=True;continue
        if removed and re.search(r"\b(?:the|this|that) (?:bidding|auction) (?:test|experiment|trial)\b",sentence,re.I):continue
        if removed and re.search(r"\b(?:AdMob bidding|bidding implementation|implementation of bidding)\b",sentence,re.I) and not re.search(r"(?<!\w)"+re.escape(target)+r"(?!\w)",sentence,re.I):continue
        filtered.append(sentence)
    return " ".join(filtered) if removed else body

def strategic_case_hooks(case, app, identity):
    """Competing decision candidates with concrete past execution and outcomes.
    Keep evidence scoped; do not promote a strategy merely because its terms
    occur in the same article. These are previous actions, not current claims.
    """
    if (case.get("context_only") or not case.get("exact_app") or not case.get("monetization") or
        case.get("read_mode") not in {"page text","article extract"}):return []
    if case.get("outcome_only_scope") or offerwall_headline(case) or scoped_experiment(case,app) or scoped_revenue_route(case,app):return action_candidates(case,app)
    case={**case,"_text":named_experiment_text(case,app)}
    t=re.sub(r"\s+"," ",case.get("_text",""))
    if not t:return []
    matches=[]
    # An exact app source can describe a test independently of the ad format
    # used elsewhere. Select actual executed action and nearby measured result.
    rules=(
        ("Historical bidding and waterfall strategy",
         r"\b(?:test(?:ed|ing)?|compar(?:ed|ing)|evaluat(?:ed|ing)|migrat(?:ed|ing)|mov(?:ed|ing)|switch(?:ed|ing)|transition(?:ed|ing)|chose)\b",
         r"\bbidding\b",r"\bwaterfall\b",
         r"\b(?:ad revenue|eCPMs?|ARPU|ARPDAU|fill rate|operational efficiency)\b",
         "comparing bidding and waterfall mediation",
         "Could additional compatible demand increase net revenue per eligible request without adding ad frequency?",4),
        ("Historical render-rate optimization",
         r"\b(?:adjust(?:ed|ing)|optim(?:ized|ised|izing|ising)|improv(?:ed|ing)|fixed|resolved|corrected|released|implemented)\b",
         r"\b(?:refresh rate|rendering bugs?|ad request latency|slow ad requests|ad refresh)\b",
         r"\b(?:render rate|ad render(?:ing)?)\b",
         r"\b(?:revenue|CPMs?|eCPMs?|viewability|impressions)\b",
         "improving ad render rate and refresh performance",
         "Could eligible incremental demand improve net yield while keeping ad rendering and load times healthy?",5),
        ("Historical transparent supply-path strategy",
         r"\b(?:implemented|adopted|introduced|enabled|switched|streamlined|made|chose|used|allows?[^.!?]{0,75}pay)\b",
         r"\b(?:Open Bidding Direct Pay|direct settlement|direct payment|commercial supply chain)\b",
         r"\b(?:supply path optimization|supply path optimisation|SPO|transparen\w+|direct buying path)\b",
         r"\b(?:incremental demand|net new advertisers|revenue|eCPMs?)\b",
         "simplifying commercial supply paths and unlocking incremental demand",
         "Could additional eligible advertiser demand complement your approved routes without adding unnecessary intermediaries?",4),
        ("Historical native-in-banner auction strategy",
         r"\b(?:introduced|added|enabled|integrated|incorporated|brought)\s+native (?:ad |advertiser )?demand\s+(?:to|into|in|for)\s+(?:the |existing |their |its )?banner (?:ad )?(?:slots?|placements?|inventory|units?)\b",
         r"\bnative (?:ad |advertiser )?demand\b",
         r"\bbanners? (?:ad )?(?:slots?|placements?|inventory|units?)\b",
         r"\b(?:auction pressure|auction|competition|yield|ad revenue|CPMs?|eCPMs?)\b",
         "bringing native demand into banner placements",
         "Could additional eligible demand improve auction competition without increasing ad density?",5),
        ("Historical adaptive banner rollout",
         r"\b(?:tested|test|evaluated|evaluat\w+|rolled out|roll out|implemented|introduced|deployed)\b",
         r"\badaptive banners?\b",
         r"\b(?:A/?B test|non.adaptive banners?|key.value pairs|roll out|rolled out)\b",
         r"\b(?:revenue|CPMs?|eCPMs?|delivery rate|user experience)\b",
         "testing adaptive banners against existing placements",
         "Could compatible additional demand improve existing banner yield while preserving the layout?",3),
        ("Historical interstitial yield",
         r"\b(?:added|adding|integrated|integrating|introduced|onboarded)\b",
         r"\b(?:ad networks?|network|demand partners?|bidding partners?)\b",
         r"\binterstitial(?: ads?| placements?)?\b",
         r"\b(?:eCPMs?|ad revenue|fill rate|ad yield)\b",
         "adding demand and improving interstitial yield",
         "Could relevant brand, agency and programmatic demand compete for existing interstitial requests without increasing frequency?",3),
        ("Historical privacy-safe native strategy",
         r"\b(?:used|launched|introduced|implemented|integrated|deployed|adopted)\b",
         r"\b(?:custom native ad formats?|native ads?|native banners?)\b",
         r"\b(?:privacy.compliant|privacy.safe|protect(?:ing)? first.party data|brand control|brand integrity)\b",
         r"\b(?:ad revenue|monetization|monetisation|transaction flow|advertising business|user experience)\b",
         "using native ads with privacy and user-experience controls",
         "Could additional approved advertiser demand improve eligible yield without using sensitive financial or account data?",3),
    )
    uncertain=r"\b(?:plans?|planning|planned|intends?|could|would|will|should|never|not)\b"
    past_result=r"\b(?:grew|achieved|increas\w+|improv\w+|boost\w+|higher|lift|uplift|reduc\w+|unlocked|results?|delivered|rolled out)\b"
    for angle,action,one,two,metric,description,question,priority in rules:
        for action_hit in re.finditer(action,t,re.I):
            before=t[max(0,action_hit.start()-90):action_hit.start()].rsplit(".",1)[-1]
            if re.search(uncertain,before,re.I):continue
            region=t[max(0,action_hit.start()-220):action_hit.end()+450]
            # Verified privacy/control design is useful even when its
            # numeric result appears in another paragraph; require the actual
            # executed native format, nearby privacy controls and UX context.
            required=(one,two,metric) if angle=="Historical privacy-safe native strategy" else (one,two,metric,past_result)
            if not all(re.search(p,region,re.I) for p in required):continue
            if re.search(r"\b(?:another app|different app|other title|separate app|other game)\b",region,re.I):continue
            # When an article explicitly describes a different platform or
            # product line as its only intervention, this hypothesis remains
            # historical and is never worded as today's active setup.
            hook=f"I read about {app}'s earlier work on {description}."
            why=f"The read exact-app case documents completed work on {description} and nearby commercial/UX evidence. The live setup and current results are unverified."
            matches.append((angle,why,hook+" "+question+" Open to a quick 15-minute call?",hook,priority))
            break
    return matches+action_candidates(case,app)


def concrete_reward_value(text):
    """Extract a named opt-in benefit tied to a completed rewarded-ad design.
    Treat the benefit as historical, not a currently live placement. Do not
    attach an unrelated format or planned reward from another paragraph.
    """
    sentences=re.split(r"(?<=[.!?])\s+|[\n\r]+",text or "")
    rewarded=r"\brewarded (?:video )?ad(?:s| units?| placements?)?\b"
    past=r"\b(?:implemented|introduced|offered|added|launched|used|tried|rolled out|filled|enabled|allowed|let|gave)\b"
    uncertain=r"\b(?:plans?|planning|planned|would|could|will|might|may|not|never|consider(?:ed|ing)|other apps?|another app|different game)\b"
    choice=r"\b(?:in exchange|for watching|option to watch|choose|choice|opt[- ]in|reward(?:s|ed)?)\b"
    values=(
        (r"\b(?:try|test.drive) new cars?\b","the option to try new cars"),
        (r"\bunlock (?:a |new |additional )?(?:chapters?|episodes?|levels?)\b",None),
        (r"\b(?:a )?(?:free|extra) (?:life|lives)\b",None),
        (r"\b(?:free |extra )?(?:coins|hints?|boosters?)\b",None),
        (r"\bin[- ]game (?:currency|items?|boosters?)\b",None),
    )
    for i,sentence in enumerate(sentences):
        if not re.search(rewarded,sentence,re.I) or len(sentence)>650 or re.search(uncertain,sentence,re.I):continue
        preceding=sentences[i-1] if i else ""
        if not re.search(past,sentence,re.I) and not (re.search(rewarded,preceding,re.I) and re.search(past,preceding,re.I) and not re.search(uncertain,preceding,re.I)):continue
        passages=[sentence]
        if i+1<len(sentences) and re.match(r"\s*(?:these|those|the) (?:rewarded )?ads?\b",sentences[i+1],re.I):
            passages.append(sentences[i+1])
        for passage in passages:
            if re.search(uncertain,passage,re.I) or not re.search(choice,passage,re.I):continue
            for pattern,label in values:
                hit=re.search(pattern,passage,re.I)
                if hit:return label or hit.group().lower()
    return None


def specific_case_hook(case, app):
    """Derive one historical, placement-specific opportunity from read evidence.
    No source title, search snippet or benchmark identity is enough.
    """
    if (case.get("context_only") or case.get("outcome_only_scope") or not case.get("monetization") or
        case.get("read_mode") not in {"page text","article extract"}):
        return None
    if offerwall_headline(case) or scoped_experiment(case,app):return None
    t=named_experiment_text(case,app)
    if not t:return None
    # A named, actual opt-in benefit is stronger than generic natural breaks.
    if case.get("exact_app") and (value:=concrete_reward_value(t)):
        if value.startswith("unlock "):
            hook=f"I read how {app} earlier let users {value} through rewarded ads."
        else:
            hook=f"I read how {app} earlier offered {value} through rewarded ads."
        return "Historical reward value exchange","The read exact-app case ties opt-in ads to a concrete user benefit; today's placement and reward economics are unverified.",hook+" If those ads still run, I'd test incremental yield without changing the reward. Open to a quick 15-minute call?",hook
    # A documented natural break is more meaningful than just a format name.
    if case.get("exact_app"):
        for sentence in re.split(r"(?<=[.!?])\s+|[\n\r]+",t):
            if re.search(r"\b(?:natural (?:pauses?|breaks?)|between (?:levels?|rounds?|sessions?))\b",sentence,re.I) and re.search(r"\brewarded (?:video )?ad",sentence,re.I) and re.search(r"\b(?:filled|implemented|introduced|added|placed|inserted|launched|implemented)\b",sentence,re.I) and not re.search(r"\b(?:could|would|will|plans?|not|never|considered)\b",sentence,re.I):
                hook=f"I read about {app}'s earlier rewarded ads at natural breaks in gameplay."
                why="The read exact-app case describes actual implementation at natural gameplay breaks. Current placements and results are not verified."
                return "Historical rewarded natural-break strategy",why,hook+" Could additional demand improve yield from those opt-in opportunities without adding interruptions, if still active? Open to a quick 15-minute call?",hook
    # A publisher-scoped case may inform a portfolio discussion only when
    # the collector independently established that the source names this
    # publisher/brand and states a completed ad format strategy. Never map it
    # to the target app's live placements or numeric results.
    implemented=implemented_format_evidence(t)
    if implemented and (case.get("exact_app") or case.get("verified_format_scope")):
        angle,description=implemented
        subject=app if case.get("exact_app") else case.get("scope",app)
        scope_note="the app" if case.get("exact_app") else "the publisher or portfolio, not the target app in isolation"
        portfolio=not case.get("exact_app") and bool(re.search(r"\b(?:app|apps|application|game|gaming|mobile)\s+portfolio\b",t,re.I))
        hook=f"I read the earlier case on {subject}'s use of {description}"+(" across its portfolio." if portfolio else ".")
        if angle=="Historical native MREC strategy":
            hook=f"I saw {subject}'s earlier native MREC integration"+(" across its portfolio." if portfolio else ".")
        why=f"The verified historical case documents implemented {description} for {scope_note}. Current placements, mediation and outcomes are unverified."
        opener=hook+" If those formats are still active, could more relevant ad demand improve their yield without increasing ad frequency? Open to a quick 15-minute call?"
        return angle,why,opener,hook
    # Avoid claiming an intervention is still live. Each observation is
    # historical, and all proposed benefits are questions or hypotheses.
    patterns=[
        ("Historical managed header-bidding migration",
         r"\b(?:migrated|transitioned|launched|switched|moved)\b[^.!?]{0,150}\b(?:Prebid(?: Server)?|header bidding|Google Ad Manager|GAM)\b",
         r"\b(?:managed Prebid|Prebid Server|bidder onboarding|SDK maintenance|engineering team|SDK vendor|server.to.server)\b",
         "modernizing header bidding and reducing operational complexity",
         "if that setup is still running, could additional compatible demand improve yield without creating more maintenance?"),
        ("Historical banner floor testing",
         r"\b(?:tested|testing|optimized|optimised|adjusted|experimented with|trialled|trialed)\b[^.!?]{0,100}\b(?:floor prices?|price floors?|eCPM floors?|floor settings?)\b",
         r"\bbanners?\b",
         "testing floor prices on banner ads",
         "could added bidder competition improve net banner yield without changing ad frequency?"),
        ("Historical controlled ad rollout",
         r"\b(?:A/?B test(?:ing)?|split test(?:ing)?|test(?:ed|ing))\b[^.!?]{0,110}\b(?:small (?:user )?groups?|cohorts?|placements?|ad experiences?)\b",
         r"\b(?:brand safety|brand integrity|retention|engagement|ad quality|user experience|customer trust)\b",
         "testing ad placements in controlled groups while protecting brand trust",
         "could additional relevant demand improve eligible ad yield without affecting core user tasks?"),
        ("Historical banner placement optimization",
         r"\b(?:optimized|optimised|adjusted|adjusting|optimizing|optimising|redesigned|relocated|changed)\b[^.!?]{0,70}\b(?:banner ads?|banner ad placements?|banner location|banner ad location)\b",
         r"\b(?:ad revenue|revenue|ad yield|eCPMs?|user experience|engagement|retention)\b",
         "optimizing existing banner ad placements",
         "could more competitive demand improve yield while preserving the layout and ad frequency?"),
        ("Historical native-in-banner auction strategy",
         r"\b(?:introduced|added|enabled|integrated|incorporated|brought)\s+native (?:ad |advertiser )?demand\s+(?:to|into|in|for)\s+(?:the |existing |their |its )?banner (?:ad )?(?:slots?|placements?|inventory|units?)\b",
         r"auction|bidding|mediat|competition|eCPM|ad revenue",
         "bringing native demand into banner placements",
         "could extra demand improve yield from that inventory without increasing ad density?"),
        ("Historical content video monetization strategy",
         r"\b(?:introduced|added|implemented|launched|integrated|supported)\b[^.!?]{0,100}\b(?:pre[- ]roll|in[- ]stream) (?:video )?(?:ad|advertising|inventory|units?)\w*|\b(?:video|news|editorial) content\s+supported by\s+(?:pre[- ]roll|in[- ]stream) (?:video )?ads?\b",
         r"ad revenue|eCPM|monetiz|user experience|ad placements?",
         "monetizing video content with in-stream or pre-roll ads",
         "could more relevant video advertiser demand improve yield without adding interruptions?"),
        ("Historical rewarded content unlock strategy",
         r"rewarded (?:video )?ads?\s+(?:allowed|enabled|let|gave)\b[\s\S]{0,150}\bunlock\b",
         r"episodes?|shorts|chapters?|content|video",
         "using rewarded ads to let viewers unlock content",
         "could additional demand improve rewarded yield while preserving the value of each unlock?"),
        ("Historical rewarded non-payer strategy",
         r"rewarded(?: video)? ads?|rewarded placements?",
         r"non[- ]pay(?:ers?|ing users|ing players)|nonpaying|free players",
         "rewarded ads for non-paying players",
         "could extra advertiser competition improve rewarded yield while preserving purchase conversion?"),
        ("Historical app-open auction strategy",
         r"app[- ]open(?: ads?| revenue| format| placements?| mediation| waterfalls?)",
         r"waterfall|mediat|auction|bidding|eCPM floors?",
         "app-open ad auctions",
         "could an additional demand partner improve net yield per app-open request without more impressions?"),
        ("Historical SDK latency strategy",
         r"\b(?:ad (?:request )?latency|ad load time|time to load ads|ad loading speed)\b",
         r"\b(?:SDK|app footprint|technical overhead|match rate|show rate|browsing speed)\b",
         "reducing ad latency and integration overhead",
         "could compatible additional demand improve yield without sacrificing the performance you optimized for?"),
        ("Historical operational auction efficiency",
         r"\b(?:bidding|waterfall|mediation)\b",
         r"\b(?:operational (?:costs?|work|effort)| manual testing|time spent managing|time consuming|time-consuming|less time managing|reduced management overhead|operational workload)\b",
         "improving auction yield while reducing mediation management effort",
         "could compatible additional demand bring incremental yield without creating more manual work?"),
        ("Historical SDK efficiency strategy",
         r"SDK (?:load|footprint|size|bloat)|(?:reduce|reducing|lower|fewer|minimiz\w*)[^.\n]{0,100}SDKs?|lighter[^.\n]{0,70}(?:app|SDK)|memory[- ]intensive",
         r"mediat|auction|bidding|ad revenue|eCPM",
         "balancing ad yield with SDK overhead",
         "could additional demand improve yield without materially increasing integration overhead?"),
        ("Historical native placement strategy",
         r"native ads?|native placements?",
         r"help cent(?:er|re)|settings|content feed|article feed|layout|user experience",
         "native ad placement and user experience",
         "could those eligible native impressions earn more without changing the layout?"),
        ("Historical bidder diversification",
         r"\b(?:chose|adopted|implemented|integrated|switched|moved|transitioned|introduced|expanded|widened)\b[^.!?]{0,150}\b(?:Prebid(?:[- ]based)?|header[- ]bidding|OpenWrap|bidder pool)\b|\b(?:expanded|broadened|widened|increased)\b[^.!?]{0,85}\b(?:selection|pool|number)\s+of\s+(?:in[- ]app\s+)?(?:bidding partners|bidders|demand partners)\b",
         r"\b(?:bidders?|bidder competition|transparency|demand sources?|auction|yield|fill rates?|ad revenue)\b",
         "broadening bidder competition through header bidding",
         "could differentiated advertiser demand complement your eligible auctions without adding placements?"),
        ("Historical interstitial yield",
         r"\b(?:increas(?:ed|e|ing)|improv(?:ed|ement|ing)|uplift|lift|rose|grew)\b[^.!?]{0,100}\b(?:eCPMs?[^.!?]{0,65}interstitial(?: ads?| placements?)?|interstitial(?: ads?| placements?)?[^.!?]{0,65}eCPMs?)\b|\binterstitial(?: ads?| placements?)?[^.!?]{0,50}eCPMs?[^.!?]{0,70}\b(?:increased|improved|rose|grew)\b",
         r"\b(?:ad network|ad quality|ad experience|mediat|auction|demand|ad revenue)\w*\b",
         "improving interstitial eCPM with advertiser competition",
         "if interstitial ads are still part of the experience, could differentiated, brand-appropriate demand improve yield without more ads?"),
        ("Historical mediation network diversification",
         r"\b(?:added|adding|integrated|integrating|onboarded|introduced|expanded|diversified)\b[^.!?]{0,90}\b(?:ad networks?|advertising networks?|demand partners?|bidding partners?|audience network)\b|\b(?:added|adding|integrated|integrating)\b[^.!?]{0,60}\b(?:more|additional|new) networks?\b[^.!?]{0,65}\bmediation\b",
         r"\b(?:mediation|ad revenue|eCPMs?|fill rate|auction|yield|ARPDAU)\b",
         "diversifying demand partners in mediation",
         "could an additional compatible advertiser source bring incremental yield without changing the placements?"),
        ("Historical bidding and waterfall strategy",
         r"\b(?:integrated|implemented|introduced|combined|transitioned|switched|moved|adopted|tested|deployed|used)\b[^.!?]{0,140}\b(?:in-app bidding|real-time bidding|bidding|waterfall)\b|\b(?:conducted|ran|performed|completed)\b[^.!?]{0,50}\b(?:A/?B test|split test|experiment)\b",
         r"\b(?:waterfall|bidding|retention|LTV|ARPDAU|ad revenue|subscription)\b",
         "combining or evolving bidding and waterfall monetization",
         "could extra compatible demand improve net ad yield while protecting user retention and paid conversion?"),
    ]
    for angle, signal, context, description, question in patterns:
        # Require a nearby pair in the actual case text, rather than joining
        # unrelated references in navigation, separate product examples, etc.
        pairs=[(a,b) for a in re.finditer(signal,t,re.I) for b in re.finditer(context,t,re.I)
               if max(a.start(),b.start())-min(a.end(),b.end())<=360]
        if angle=="Historical bidding and waterfall strategy":
            # Both auction methods must be explicitly present in the same
            # documented passage; a mention of bidding alone is insufficient.
            pairs=[(a,b) for a,b in pairs if re.search(r"\bbidding\b",t[max(0,min(a.start(),b.start())-240):max(a.end(),b.end())+240],re.I)
                   and re.search(r"\bwaterfall\b",t[max(0,min(a.start(),b.start())-240):max(a.end(),b.end())+240],re.I)]
        if angle in {"Historical banner floor testing","Historical bidder diversification","Historical bidding and waterfall strategy","Historical interstitial yield","Historical mediation network diversification"}:
            pairs=[(a,b) for a,b in pairs if not re.search(r"\b(?:plans?|planning|would|could|will|not|never)\b",t[max(0,a.start()-75):a.start()].rsplit(".",1)[-1],re.I)]
        if pairs:
            if not case.get("exact_app"):
                # Portfolio-level evidence can still inform a general company
                # pitch, but cannot identify a placement in the target app.
                continue
            subject=app if case.get("exact_app") else case.get("scope",app)
            if angle=="Historical native placement strategy" and any(re.search(r"help cent(?:er|re)",b.group(),re.I) for a,b in pairs):
                description="native ads in the Help Center"
            hook=f"I read about {subject}'s earlier work on {description}."
            if angle=="Historical banner floor testing":
                hook=f"I saw the earlier case on {subject} testing floor prices on banner ads."
            elif angle=="Historical bidder diversification":
                hook=f"I read how {subject} earlier broadened bidder competition through header bidding."
            elif angle=="Historical mediation network diversification" and re.search(r"\b(?:without (?:adding|introducing|showing) (?:more |extra |new )?(?:ads?|ad placements?|placements?|formats?)|existing ad inventory)\b",t,re.I) and re.search(r"\b(?:competition|bidding against|same ad space|ad requests)\b",t,re.I):
                hook=f"I read how {subject} earlier diversified mediation demand rather than add more ads."
                question="could we test whether compatible additional demand improves net revenue per eligible request at the same ad frequency?"
            elif angle=="Historical bidding and waterfall strategy":
                hook=f"I saw {subject}'s earlier bidding and waterfall work."
            elif angle=="Historical SDK latency strategy" and re.search(r"\bshow rate\b",t,re.I):
                hook=f"I read about {subject}'s earlier work on reducing ad latency and improving show rate."
            elif angle=="Historical controlled ad rollout":
                explicit_trust=any(re.search(r"brand safety|brand integrity|customer trust|ad quality",b.group(),re.I) for a,b in pairs)
                hook=f"I saw how {subject} earlier tested ads in controlled groups to protect "+("brand trust." if explicit_trust else "the user experience.")
            elif angle=="Historical banner placement optimization":
                hook=f"I read how {subject} earlier optimized banner ad placements."
            if angle=="Historical app-open auction strategy" and re.search(r"\bdoubl(?:ed|es|ing)\b.{0,90}app[- ]open (?:ad )?revenue|app[- ]open (?:ad )?revenue.{0,90}\bdoubl(?:ed|es|ing)\b",case.get("title",""),re.I) and re.search(r"\bdoubl(?:ed|es|ing)\b.{0,100}app[- ]open (?:ad )?revenue|app[- ]open (?:ad )?revenue.{0,100}\bdoubl(?:ed|es|ing)\b",t,re.I|re.S):
                hook=f"I read the earlier AdMob case on how {subject} doubled app-open revenue." if "admob.google.com" in case.get("source","") else f"I read the earlier partner case on how {subject} doubled app-open revenue."
            why=f"A read historical case describes {description}; this does not establish the current stack or placement performance."
            return angle,why,hook+" "+question[:1].upper()+question[1:]+" Open to a quick 15-minute call?",hook
    if case.get("exact_app"):
        fmt=documented_paid_inventory(t)
        if fmt:
            hook=f"I read the earlier case about {fmt} advertising in {app}."
            return ("Historical documented "+fmt+" advertising",
                    f"The read, exact-app case documents a completed {fmt} ad action with nearby monetization context. Live inventory and current results remain unverified.",
                    hook+" If those placements still run, could additional advertiser competition improve their yield without increasing ad frequency? Open to a quick 15-minute call?",hook)
    return None

def case_hook(case):
    if case.get("context_only") or case.get("outcome_only_scope") or case.get("read_mode") in {"search preview","search preview only"}:return None
    if offerwall_headline(case):return None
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
            return ("Improve auction yield",f"A partner case study reported historical monetization results for {scope}. It does not establish the live stack.",f"I read about {scope}'s earlier work on auction yield in markets where demand was thin. I’d be curious where extra competition could help today. {DEMAND} Would you be open to 15 minutes to compare where we could add demand you don’t already see?" if re.search(r"underserved|less mature|low.fill|demand was",content,re.I) else f"I saw the earlier work {scope} did on auction yield. Is there a market where getting more bids on the requests you already have would matter more than raising floors? {DEMAND} Open to 15 minutes to compare?")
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

def assessment(option, identity):
    """Separate proposed test from observed signal; avoid promises of uplift."""
    angle=option["angle"].casefold()
    guard=product_ad_guard(identity)
    if option.get("angle") in PROPOSALS:
        return PROPOSALS[option["angle"]][2]+" Run the comparison "+guard+"."
    if option.get("objective"):
        return "Compare "+option["objective"]["metric"]+". Run the comparison "+guard+"."
    if option.get("joint_hypothesis"):
        return "Compare "+option["joint_hypothesis"]["metric"]+". Run the comparison "+guard+"."
    if option.get("review_hypothesis"):
        return "Compare "+option["review_hypothesis"]["metric"]+" at unchanged ad frequency and eligibility; confirm the reported concern in current analytics first."
    if option.get("level")=="qualification":
        return "Confirm current ad formats, eligible ad volume and mediation before proposing a test."
    if "health" in angle or "finance" in angle or "brand" in angle:
        objective="Compare compliant advertiser eligibility and net revenue per eligible impression."
    elif "rewarded" in angle or "reward value exchange" in angle:
        objective="Compare net revenue per rewarded impression, completion rate and reward uptake"+(", alongside purchase conversion." if identity.get("iap_disclosed") else ".")
    elif "waterfall" in angle or "bidding" in angle or "auction" in angle or "mediation" in angle:
        objective="Compare net revenue per eligible ad request, bid rate, fill and load time alongside current partners."
    elif "banner" in angle or "native" in angle:
        objective="Compare net revenue per existing placement, fill and ad load latency."
    elif "video" in angle or "episod" in angle:
        objective="Compare eligible video ad yield and completion while holding ad frequency constant."
    elif "purchase" in angle or "membership" in angle or "iap" in angle or "non-payers" in angle:
        objective="Compare total revenue per active user (ads and purchases), retention and purchase conversion."
    elif "regional" in angle or "market" in angle:
        objective="First confirm traffic by country; compare net yield and fill for one eligible market."
    elif "performance" in angle or "lightweight" in angle or "latency" in angle or "render-rate" in angle:
        objective="Compare net ad revenue and ad load time while checking crash and ANR rates."
    else:
        objective="Compare net ad revenue per active user and retention at the current ad frequency."
    return objective+" Run the comparison "+guard+"."


def outreach_app_name(identity):
    """Display only: keep the exact title, URL and evidence matching unchanged."""
    app=board_game_store_alias(str(identity.get("app") or "").strip())
    alias=str(identity.get("store_self_name") or "").strip()
    if (len(app)>20 and re.search(r"[^\x00-\x7f]",app) and 4<=len(alias)<=60
            and len(alias)<len(app) and identity.get("source")
            and identity.get("store_legal_source")==identity.get("source")
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 &'-]+",alias)):
        return alias
    # In localized storefront titles a separator need not have surrounding
    # whitespace. Remove only a clearly promotional category suffix. Never
    # remove sequel/edition or a named subtitle on punctuation alone.
    native=re.fullmatch(r"(.{4,32}?)[-–—｜|：](.{10,100})",app)
    if native and re.search(r"[\u3040-\u30ff\u3400-\u9fff]",native[1]) and re.search(
            r"(?:見放題|使い放題|無料で|公式アプリ|動画配信アプリ|便利なアプリ|下載|免费看|免费观看|免费使用|官方应用)",native[2]):
        app=native[1].strip()
    chunks=re.split(r"\s+[-–—|]\s+",app.strip())
    if len(chunks)>1 and re.search(r"\b(?:Google Play|App Store)\b",chunks[-1],re.I):
        app=" - ".join(chunks[:-1])
    elif len(chunks)==2 and len(chunks[0].strip())>=5 and re.search(r"\b(?:alarm clock|sleep tracker|short dramas?|photo editor|video editor|free tools|daily puzzles?|word games?|mobile app|weather forecast)\b",chunks[1],re.I):
        # Keep exact store title in the report; use a concise branded name
        # only when the suffix is a category descriptor, not a game sequel.
        app=chunks[0].strip()
    if "™" in app:app=app.split("™")[0].strip()
    if "®" in app:app=app.split("®")[0].strip()
    if ":" in app and len(app.split(":",1)[0].strip())>=4:
        first,suffix=app.split(":",1)
        # Colon can introduce a distinctive franchise subtitle, not just a
        # storefront descriptor. Shorten only explicitly descriptive suffixes.
        if re.fullmatch(r"\s*(?:the )?(?:alarm clock|sleep tracker|short dramas?|photo editor|video editor|free tools|daily puzzles?|word games?|mobile app|weather forecast|music|puzzles?\s*(?:&|and)\s*stor(?:y|ies))(?: app)?\s*",suffix,re.I):
            app=first.strip()
    return app or "your app"

def ranked_suggest(identity, evidence, appgoblin=None, recipient_focus=None):
    if not identity:
        return None
    # Suppress utility false positives when the exact store identifies
    # a game. A publisher footer or in-game photo feature is not a gallery app.
    original_features=identity.get("product_features",{})
    game_category=bool(re.search(r"\b(?:games?|role[- ]playing|RPG|puzzle|arcade|simulation|strategy|casual|board game)\b",str(identity.get("category") or ""),re.I))
    if game_category or original_features.get("gameplay_identity"):
        features=dict(original_features)
        for flag in ("photo_tools","photo_sharing","image_makeover"):
            features[flag]=False
        identity={**identity,"product_features":features}
    evidence=[dict(row,exact_app=False,scope=identity.get("publisher") or row.get("scope"))
              if explicit_shared_brand_portfolio(row,identity) else row
              for row in evidence if not publisher_title_collision(row,identity) and not app_channel_scope(row,identity)]
    report=appgoblin or {}
    summaries=report.get("summaries",{})
    metrics=summaries.get("summary",{}).get("metrics",{})
    weeks=summaries.get("weekly_global_estimates",{}).get("weeks",[])
    sdk=summaries.get("sdk_scan",{}).get("detections",{})
    app=outreach_app_name(identity)
    base=identity.get("source")
    ag=report.get("source")
    lifecycle=next((row for row in evidence if row.get("lifecycle_end") and row.get("exact_app") and not row.get("context_only") and row.get("read_mode") in {"page text","article extract"}),None)
    if lifecycle:
        why=f"The official app notice gives an end-of-service date of {lifecycle['lifecycle_end']}. Hold prospecting; older monetization results do not override a closure notice."
        result=_option("Hold: publisher announced app closure",100,why,"",lifecycle["source"],"qualification",extra=(base,))
        result.update(linkedin_opener="",hold_outreach=True,alternatives=[],selected_usp={"key":"qualify","score":0,"why":why,"line":""},usp_alternatives=[])
        return result
    no_ads=next((policy for row in evidence if (policy:=publisher_no_ads_policy(row,identity))),None)
    if no_ads:
        why=no_ads["policy"]+" Hold ad monetization outreach; historic SDK detections, estimated audience and older advertising cases do not override this policy."
        result=_option("Hold: publisher policy against advertising",100,why,"",no_ads["source"],"qualification",extra=(base,))
        result.update(linkedin_opener="",hold_outreach=True,hold_reason="publisher_policy_no_ads",alternatives=[],selected_usp={"key":"qualify","score":0,"why":why,"line":""},usp_alternatives=[])
        return result
    # A currently child-directed product is a commercial/compliance gate,
    # not merely another scoring feature. Even modeled yield and a positive
    # historical case cannot establish that our supply is approved for these
    # users. No claim that TapMind fails policy or that all ads are prohibited.
    if identity.get("product_features",{}).get("child_directed"):
        ios=(identity.get("platform")=="iOS" or "apps.apple.com" in str(base))
        policy=("https://developer.apple.com/app-store/review/guidelines/" if ios else
                "https://support.google.com/googleplay/android-developer/answer/9893335?hl=en")
        why="The exact store listing identifies a child-directed audience or declares Families-policy participation. An earlier ad experiment, declared ad support or modeled traffic does not prove that a new demand source can serve this audience. Confirm current age eligibility, permitted ad formats, creative controls and supplier approval first."
        result=_option("Hold: verify child-audience advertising eligibility",100,why,"",base,"qualification",extra=(policy,))
        result.update(linkedin_opener="",hold_outreach=True,hold_reason="child_audience_eligibility",alternatives=[],selected_usp={"key":"qualify","score":0,"why":why,"line":""},usp_alternatives=[],decision={"evidence_strength":"Exact-store audience safety signal; supplier eligibility unverified","validation":"Confirm applicable store policy and eligible adult-only inventory, or permitted child-directed ad service and required supplier/format approvals, with the publisher and compliance team. Do not use child data or personalized targeting. Preserve protected learning/play sessions. No demand test until approved."})
        return result
    # Past exclusivity is a commercial eligibility question, never proof of
    # present restrictions. An older publisher in the case is not assumed to
    # have transferred its agreement to the current store operator.
    constraint=next((r for r in evidence if r.get("supplier_constraint") and r.get("exact_app") and r.get("partner_case") and not r.get("context_only") and r.get("read_mode") in {"page text","article extract"}),None)
    if constraint:
        same=constraint["supplier_constraint"].get("current_listing_publisher_mentioned")
        why="A historical exact-app case describes exclusive ad supply. "
        why+=("The current listed publisher is mentioned in the historical passage. " if same else "The case passage does not establish an agreement with the current listed publisher. ")
        why+="Current exclusivity, expiry and permission to add demand are unverified; confirm eligibility before outreach."
        result=_option("Hold: confirm commercial eligibility",100,why,"",constraint["source"],"qualification",extra=(base,))
        result.update(linkedin_opener="",hold_outreach=True,hold_reason="historical_supplier_restriction",alternatives=[],selected_usp={"key":"qualify","score":0,"why":why,"line":""},usp_alternatives=[],decision={"evidence_strength":"Historical exact-app commercial restriction","validation":"Confirm whether the current publisher may test other demand under its live agreements; then evaluate eligible placements."})
        return result
    market_status=summaries.get("summary",{}).get("market_status")
    summary_present="summary" in summaries
    known_activity=any(type(metrics.get(k)) in (int,float) and metrics[k]>0 for k in
                       ("Estimated monthly active users","Estimated weekly installs","Estimated monthly installs"))
    # A cached exact store result or detected code alone cannot prove a currently available app.
    # A missing provider snapshot should not be presented as a confirmed removal.
    if market_status=="REMOVED" or (identity.get("availability_unverified") and market_status!="PUBLISHED" and not known_activity) or (
            summary_present and not known_activity and market_status!="PUBLISHED" and not metrics.get("Estimated monthly ad revenue (USD)")):
        removed=market_status=="REMOVED"
        why=("The modeled listing status is removed despite a direct store identity. Verify current availability before outreach; historical inventory does not settle this conflict." if removed and identity.get("store_read_mode") in {"page text","article extract","official metadata"} else
             "AppGoblin marks this exact listing removed. Do not pitch historical inventory." if removed else
             "Current listing/active-user availability is not established. Historical SDK or cached listing evidence cannot establish present reach.")
        opener=f"Is {app} currently live under this exact listing, or have you moved to another app? I’d be happy to explore ad monetization if it is active."
        result=_option("Hold: verify current app availability",100,why,opener,ag or base,"qualification",extra=(base,))
        result.update(linkedin_opener=opener,alternatives=[],selected_usp={"key":"qualify","score":0,"why":why,"line":""},usp_alternatives=[])
        return result
    # Resolve source disagreements before comparing numerical hypotheses.
    # Keep original source data visible to the operator; only the decision
    # input is filtered. No provider negative flag is represented as fact.
    adjudication=inventory_adjudication(identity,summaries.get("summary",{}),weeks,sdk)
    historical_ads=any(row.get("exact_app") and row.get("monetization") and not row.get("context_only") and row.get("read_mode") in {"page text","article extract"} for row in evidence)
    if adjudication["negative_model"] and not adjudication["direct_official_positive"] and (adjudication["conflict"] or historical_ads):
        historical_sources=[row.get("source") for row in evidence if row.get("exact_app") and row.get("monetization") and not row.get("context_only") and row.get("read_mode") in {"page text","article extract"}]
        why=adjudication["reason"]+" Hold the value-based pitch until current ad-supported inventory is independently confirmed."
        result=_option("Hold: reconcile ad-inventory evidence",100,why,"",base,"qualification",extra=(ag,*historical_sources))
        result.update(linkedin_opener="",hold_outreach=True,hold_reason="ad_inventory_conflict",alternatives=[],selected_usp={"key":"qualify","score":0,"why":why,"line":""},usp_alternatives=[],decision={"evidence_strength":"Conflicting or stale ad-inventory signals","source_conflicts":[adjudication["reason"]],"validation":"Confirm the exact app currently serves eligible publisher-controlled ads and which format is active. Check mediation and demand compatibility before proposing a trial."})
        return result
    if adjudication["negative_model"]:
        # Positive current store evidence can override the disputed *support*
        # flag, not rescue estimates from the same conflicting source. Keep
        # audience/install observations but exclude ad revenue and SDK-derived
        # diagnoses from ranking and USP selection.
        metrics={k:v for k,v in metrics.items() if k not in {"Estimated monthly ad revenue (USD)"}}
        weeks=[{k:v for k,v in row.items() if k!="Weekly Ad Revenue"} for row in weeks]
        sdk={}
        summaries={k:v for k,v in summaries.items() if k!="sdk_scan"}
        report={**report,"summaries":summaries}
    from revenue_model import plan_for_identity, incompatible, subscription_guard, PLAN_TEST
    plan=plan_for_identity(identity)
    tr=trend_snapshot(weeks)
    paid=identity.get("iap_disclosed",False)
    store_ads=identity["ads_disclosed"]
    modeled_ads=metrics.get("Estimated monthly ad revenue (USD)",0)>0 or any(
        isinstance(w.get("Weekly Ad Revenue"),(int,float)) and w["Weekly Ad Revenue"]>0 for w in weeks)
    provider_ads=summaries.get("summary",{}).get("ad_supported") is True
    ad=bool(plan or store_ads or modeled_ads or provider_ads or identity.get("website_ads_documented",False))
    sdk_names=[str(n) for names in sdk.values() for n in names]
    finance=bool(identity.get("product_features",{}).get("financial_transactions") or re.search(r"\b(?:investment|investing|stock market|finance|trading|stock simulator|budgeting)\b",
        identity.get("app","")+" "+(identity.get("category") or summaries.get("summary",{}).get("category") or ""),re.I))
    may_hybrid=(metrics.get("Estimated monthly IAP revenue (USD)",0)>0 and
                metrics.get("Estimated monthly ad revenue (USD)",0)>0)
    admob = any("mediat" in category.lower() and any(str(s).lower() in {"admob.com","admob","google admob"} for s in names)
                for category,names in sdk.items())
    features=identity.get("product_features",{})
    options=[]
    for case in evidence:
        scoped_banner=footnote_banner_scope(case,identity)
        if scoped_banner:
            if ad and not case.get("context_only") and scoped_banner in PROPOSALS:
                hook=f"I read about {app}'s earlier work on growing banner yield through brand demand."
                why="The case's numbered dataset notes identify the exact app and platform for banner ARPDAU and eCPM outcomes; the historical outcome is not evidence of today's stack. Compare incremental net yield, not historic percentages or CPM alone."
                opt=_option(scoped_banner,97,why,hook+" "+PROPOSALS[scoped_banner][1]+" Open to a quick 15-minute call?",case["source"],extra=(base,))
                opt["case_hook"]=hook
                opt["case_exact_app"]=True
                options.append(opt)
            continue
        metric_scope=portfolio_metric_scope(case,identity)
        if metric_scope:
            if ad and not case.get("context_only") and (portfolio:=portfolio_metric_proposal(case,identity)):
                angle,why,hook,line=portfolio
                opt=_option(angle,93,why,hook+" "+line+" Open to a quick 15-minute call?",case["source"],extra=(base,))
                opt["case_hook"]=hook
                opt["case_exact_app"]=False
                options.append(opt)
            continue
        if case.get("context_only") or case.get("read_mode") in {"search preview","search preview only"}:
            continue
        if case.get("sdk_performance"):
            if ad and case.get("exact_app") and case.get("partner_case"):
                angle="Historical ad-SDK performance migration"
                hook=f"I read how {app} previously tested app performance with an ad-SDK migration."
                why="An exact-app completed ad-SDK migration reported measured performance improvements, not revenue uplift. Preserve the gains in a compatible incremental-demand test; neither current performance nor mediation is established."
                opt=_option(angle,96,why,hook+" "+PROPOSALS[angle][1]+" Open to a quick 15-minute call?",case["source"],extra=(base,))
                opt["case_hook"]=hook
                opt["case_exact_app"]=True
                options.append(opt)
            continue
        if case.get("historical_ad_design")=="rewarded_opt_in" and case.get("exact_app") and case.get("read_mode") in {"page text","article extract"}:
            options.append(_option("Historical opt-in rewarded ad design",92,
                "A publisher-authored article documents the earlier opt-in rewarded format design. It does not establish active placements, current ads or measured yield.",
                f"I read how {app} designed rewarded videos around player choice. If that format is still part of your strategy, TapMind could improve bid competition without compromising that opt-in experience. Open to a quick 15-minute call?",
                case["source"],"evidence_based" if ad else "qualification",extra=(base,)))
            continue
        if ad:
            for objective in current_objectives(case,identity):
                if plan and objective["family"]=="purchase":
                    objective={**objective,"action":"test demand from brands and programmatic partners on eligible paid ad-supported inventory",
                               "metric":"net ad yield, total revenue per subscriber, cancellation and plan conversion"}
                angle="Current publisher objective: "+objective["problem"]
                message=(f"I read that {app} is focusing on {objective['problem']}. "
                         f"TapMind could {objective['action']} {product_ad_guard(identity)}. "
                         "Open to a quick 15-minute call?")
                option=_option(angle,101+objective["priority"],objective["evidence"],message,
                               objective["source"],extra=(base,))
                option["objective"]=objective
                options.append(option)
        # The user's outreach is exclusively ad monetization; sponsorship evidence
        # is background only and cannot produce a sponsorship or brand deal pitch.
        if ad and case.get("liveops_signal") and case.get("exact_app") and case.get("read_mode") in {"page text","article extract"}:
            growth=bool(tr and tr["installs"] is not None and tr["installs"]>=.18)
            options.append(_option("Segmented LiveOps: monetize non-payers",94 if growth else 90,
                 "A read, exact-app case study describes player segments by paying status and personalized offers. These are IAP/LiveOps outcomes, not proof of an ad-revenue issue."+
                 (" AppGoblin also models recent install growth." if growth else ""),
                 f"I read about {app}'s earlier work on offers for paying and non-paying players. "+
                 "I'd love to explore ad yield from non-payers without affecting your LiveOps offers. Open to a quick call?",case["source"],extra=(ag if growth else None,base)))
        if case.get("commercial_offer") or case.get("business_report") or case.get("news_lead") or case.get("liveops_signal") or case.get("product_doc"):
            continue
        if ad and (portfolio:=publisher_screen_rule_case(case,identity)):
            angle,why,hook,line=portfolio
            opt=_option(angle,93,why,hook+" "+line+" Open to a quick 15-minute call?",case["source"],extra=(base,))
            opt["case_hook"]=hook
            opt["case_exact_app"]=False
            options.append(opt)
        specific=specific_case_hook(case,app)
        specific_candidates=([(specific,0)] if specific else [])+[(candidate[:4],candidate[4]) for candidate in strategic_case_hooks(case,app,identity)]
        if case.get("cached_historical_case"):
            specific_candidates=case.get("precomputed_specifics",[])
        for specific,strategic_priority in specific_candidates:
            angle,why,opener,hook=specific
            from datetime import date
            try:
                age_days=(date.today()-date.fromisoformat(case.get("date") or "")).days
            except (TypeError, ValueError):
                age_days=None
            # Historical cases remain useful, but recent verified business
            # developments and exact current placement evidence can supersede.
            score=99 if age_days is not None and 0<=age_days<=730 else 94
            if not case.get("exact_app") and case.get("verified_format_scope"):
                # A verified portfolio or brand strategy is preferable to a
                # generic fallback but must not displace stronger exact-app
                # and current recorded evidence purely on age.
                score=96 if age_days is not None and 0<=age_days<=730 else 92
            if angle=="Historical native reel/video strategy" and age_days is None:
                score=97 if case.get("exact_app") else 95
            if angle=="Historical managed header-bidding migration" and re.search(
                    r"\b(?:from|through|during|in)\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)(?:[^.!?]{0,70})\b"+str(date.today().year)+r"\b",case.get("_text",""),re.I):
                # Explicit time period in the case, not a guessed publication date.
                score=98 if score==94 else score
            # Result-period evidence may inform relevance without claiming an
            # exact publication date. A demonstrated strategic experiment
            # beats a bare format mention when both came from the same source.
            result_year=case.get("result_year")
            if type(result_year) is int and date.today().year-1<=result_year<=date.today().year:
                score=max(score,96)
            score=min(99,score+strategic_priority)
            opt=_option(angle,score,why,opener,case["source"],extra=(base,ag if report.get("summaries") else None))
            opt["strategic_priority"]=strategic_priority
            opt["case_result_year"]=result_year if type(result_year) is int else 0
            if case.get("cached_historical_case"):
                opt["cached_historical_case"]=True
                opt["why"]+=" A previous public case read was retained because the current source request failed temporarily; the source was not re-read today."
            opt["case_hook"]=hook
            opt["case_exact_app"]=bool(case.get("exact_app"))
            if metric_scope:=historical_metric_scope(opt,case.get("_text","")):opt["historical_metric_scope"]=metric_scope
            options.append(opt)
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
              f"Is improving ad revenue per active user a priority for {app}, while preserving the existing user experience? TapMind can bring more regional agency and programmatic demand to compete for your existing impressions. Open to 15 minutes to compare net revenue per request{guard}?",ag,extra=(base,)))
    if ad and tr and tr["installs"] is not None and tr["installs"]>=.18:
        options.append(_option("Monetize recent install growth",69,
          f"AppGoblin modeled installs up {tr['installs']:.0%} in four complete weeks versus the previous four. This is a growth clue, not measured payback or country traffic.",
          f"If growing {app}'s user base is a priority, would it be useful to compare how much each eligible existing ad request earns? TapMind brings regional advertiser demand alongside programmatic bids, without needing more ad slots. Open to 15 minutes?",ag,extra=(base,)))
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
            hook=f"Given the driving missions in {app},"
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
        hook=f"For {app}, I'd look at whether eligible ad opportunities could earn more without additional interruptions."
        if features.get("performance_update"):
            hook=f"I noticed {app}'s update emphasizes performance. I'd prioritize yield without extra integration overhead."
        options.append(_option("Established audience: incremental yield",88 if features.get("performance_update") else 82,
          f"AppGoblin estimates {mau:,.0f} MAU and {monthly:,.0f} monthly installs, so established-audience economics merit attention. This does not prove retention or a monetization gap. {context} should be protected.",
          f"{hook} TapMind can bring additional direct and programmatic demand. Open to a quick call?",ag,extra=(base,)))
    if ad and features.get("driving_missions") and not established:
        options.append(_option("Driving gameplay: protect driving sessions",90,
            "The exact listing describes driving, racing or vehicle gameplay in missions/free-roam/open-world context. Current ad slots are unverified.",
            f"Given {app}'s driving gameplay, could eligible ad inventory earn more without interrupting driving sessions? Open to a quick chat?",base,extra=(ag,)))
    if ad and features.get("battle_progression") and (paid or may_hybrid) and not (features.get("driving_missions") and identity.get("category")=="GAME_RACING"):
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
          f"Given {app}'s merge progression, if ads and purchases are both part of your strategy, I'd love to explore how TapMind could improve ad yield without disrupting the game's progression or purchase experience. Open to a quick chat?",base,extra=(ag,)))
    if ad and revenue_share is not None and revenue_share>=.55 and iap_usd>0 and (ongoing or growth_flat):
        options.append(_option("Improve yield per player while protecting purchases",80,
            f"AppGoblin models ads as {revenue_share:.0%} of combined monthly ad and IAP revenue. "+
            ("Complete-week installs are broadly stable. " if growth_flat else
             "Weekly and monthly install estimates show continuing acquisition; they do not establish a growth rate. ")+
            "The hybrid model supports a yield-per-player conversation rather than adding ads. Actual revenue split and live formats require confirmation.",
            f"If ads and purchases are both part of {app}'s strategy, I'd love to explore getting more ad revenue per player without compromising purchase conversion. TapMind brings additional direct and programmatic demand. Open to 15 minutes?",
            ag,extra=(base,)))
    if ad and tr and tr["actives"] is not None and tr["ad_rev"] is not None:
        a,r=tr["actives"],tr["ad_rev"]
        if a>-.95 and a>=-.10 and r<0 and (1+r)/(1+a)-1<=-.20:
            if not (a>=.12 and r-a<=-.15):
                options.append(_option("Improve modeled ad yield per active user",85,
                    f"Over four complete weeks through {tr['through']}, modeled ad revenue per weekly-active-user proxy fell {1-(1+r)/(1+a):.0%}. Active-user change {a:+.0%}; modeled ad revenue change {r:+.0%}. This is not measured ARPDAU or proof of a fill issue.",
                    f"Is improving ad revenue per active user a priority for {app} right now? TapMind could add advertiser demand to improve yield per player without more ads. Open to a quick call?",ag,extra=(base,)))
    detected_count=summaries.get("sdk_scan",{}).get("ad_vendor_count")
    review_flags=identity.get("review_keywords",[])
    rating_decline=bool(tr and tr["rating"] is not None and tr["rating"]<=-.05)
    # Cross-source decision: a modeled yield gap alone calls for a revenue test.
    # When store reviews independently flag performance and a broad SDK footprint
    # is detected, prioritize a low-overhead delivery test over more ad volume.
    # No causal inference from the estimate, code scan, or reviews.
    if ad and tr and review_flags and type(detected_count) is int and detected_count>=8:
        active,rev=tr.get("actives"),tr.get("ad_rev")
        if type(active) in (int,float) and type(rev) in (int,float) and active>=-.10 and (1+rev)/(1+active)-1<=-.20:
            guard=product_ad_guard(identity)
            option=_option("Converging yield and performance signals",93,
                f"Modeled ad revenue per weekly active user fell {1-(1+rev)/(1+active):.0%} through {tr['through']}. "
                f"The SDK scan detects {detected_count} ad vendors and independent listing reviews mention {', '.join(review_flags)}. "
                "This convergence prioritizes a low-overhead test over greater ad frequency; it does not establish a cause, live SDK stack or measured ARPDAU.",
                f"For {app}, could the existing ads earn more {guard}? TapMind could run a lightweight demand test and compare net revenue per request with load time, without adding more ads. Worth a quick chat?",
                ag,extra=(base,))
            option["joint_hypothesis"]={"family":"performance","action":"Test additional demand through a lightweight integration on existing placements, retaining current ad frequency.",
                "metric":"Net revenue per eligible request, show rate, ad load time, crash and ANR rates"+(", total revenue per active user and purchase conversion" if paid or may_hybrid else "")}
            options.append(option)
    if ad and type(detected_count) is int and detected_count>=8 and (review_flags or rating_decline):
        options.append(_option("Lightweight demand with performance protection",83,
          f"AppGoblin detects {detected_count} distinct ad vendors. "+
          (f"Listing review text mentions {', '.join(review_flags)}. " if review_flags else "")+
          ("Average rating was lower across the recent four complete weeks. " if rating_decline else "")+
          "Neither SDK presence nor ratings/review text identifies a performance cause or live stack.",
          f"If keeping integration overhead low matters for {app}, I'd prioritize net ad yield alongside load time. TapMind's lightweight custom adapter can add direct and programmatic demand. Open to comparing net yield and load time?",ag,extra=(base,)))
    if ad and revenue_share is not None and revenue_share>=.85 and not paid and iap_usd==0:
        options.append(_option("Ad-led revenue efficiency",73,
            f"AppGoblin models {revenue_share:.0%} of combined ad and IAP revenue from ads. This is not verified publisher revenue; subscriptions and other income may be unknown.",
            f"If advertising is a key revenue source for {app}, I'd love to explore how TapMind's advertiser and programmatic demand could improve fill and revenue per active user without adding placements. Open to a quick chat?",ag,extra=(base,)))
    payback=next((c for c in evidence if not c.get("context_only") and c.get("read_mode") not in {"search preview","search preview only"} and c.get("acquisition")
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
    # A recent, aligned install estimate is a distinct signal from chart rank.
    geo=summaries.get("country_history",{}) or {}
    market={"IN":"India","ID":"Indonesia","VN":"Vietnam","TH":"Thailand","PH":"Philippines","MY":"Malaysia"}.get(geo.get("top_country"))
    share=geo.get("share_of_comparable_tracked_country_installs_pct")
    count=geo.get("estimated_installs")
    if (ad and market and geo.get("status")=="estimated" and
        geo.get("comparable_countries",0)>=3 and type(share) in (float,int) and 20<=share<=100 and
        type(count) in (float,int) and count>=500):
        options.append(_option("Regional demand matched to recent estimated installs",90,
            f"AppGoblin estimates {market} accounts for {share:.0f}% of installs among comparable tracked countries, {geo.get('window_start')} to {geo.get('window_end_exclusive')} (exclusive). This is not traffic share, user activity or impressions.",
            f"Is {market} a priority market for {app}'s ad monetization? If so, TapMind could bring demand from Asian agencies and brands alongside your existing partners. Would you be open to a quick 15-minute call to compare net yield for those users?",ag,extra=(base,)))
    ranked_regions=[(market,pos) for market,pos in rank.items() if market in regional and pos<=30]
    if ad and ranked_regions:
        market,pos=min(ranked_regions,key=lambda x:(x[1],x[0]))
        corroboration=next((c for c in evidence if not c.get("context_only") and c.get("read_mode") not in {"search preview","search preview only"} and c.get("monetization")
                            and c.get("source") and not c.get("exact_app")),None)
        context="I also saw your earlier work on ad yield. " if corroboration else ""
        options.append(_option("Regional demand where the app has charted",76+(3 if corroboration else 0),
          f"AppGoblin reports a historical best chart position of {pos} in {market}. That establishes chart visibility only; audience share, ad traffic and placement-level fill remain unknown." +
          (" A separate publisher case gives historical context, not evidence about this market." if corroboration else ""),
          f"{context}If {market} is a priority for in-app ads, TapMind could bring demand from regional agencies and brands alongside programmatic bids. Open to 15 minutes to compare where we can add bids you don’t already see?",ag,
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
    # Product-context candidates when there is no stronger case/placement.
    # Each uses a store-documented feature, and the opportunity is a question
    # about eligible existing inventory, never a claimed placement or flaw.
    product_routes=(
        ("walking_rewards","Walking rewards: protect reward economics","walking incentives and activity tracking","eligible existing ads outside step counting and reward redemption, if available","without changing reward value or using sensitive activity data"),
        ("language_learning","Education: protect lesson flow","short learning lessons and practice","eligible ads between completed lessons, if available","without interrupting learning or reducing paid-plan value"),
        ("live_audio","Live audio: protect listening","radio station listening and streaming","eligible existing ads around station discovery, if available","without interrupting playback"),
        ("editorial_feed","News feed: protect readership","curated news and article browsing","eligible existing feed or article ads, if available","without adding reading interruptions or competing with reserved campaigns"),
        ("video_entertainment","Video entertainment: protect viewing","streaming video and entertainment","eligible existing video ads, if available","without increasing interruptions or weakening paid access"),
        ("episodic_audio","Audio series: protect listening flow","serialized audio and listening","existing ad opportunities between listening sessions, if you have them","without interrupting playback"),
        ("episodic_video","Short-form drama: protect episode viewing","bite-sized drama or film episodes","eligible existing video or rewarded inventory","without adding episode interruptions or weakening paid access"),
        ("alarm_utility","Alarm utility: protect wake-up experience","alarm and wake-up features","eligible existing ads outside the wake-up flow","without disrupting alarm dismissal or wake-up tasks"),
        ("transport_live_status","Transport utility: protect live status","live transit status","eligible existing browsing and timetable ads","without delaying live status or navigation"),
        ("document_editing","Document utility: protect editing flow","document editing and office tools","eligible existing free-tier ads outside editing or exporting","without disrupting document work or paid plans"),
        ("weather_alerts","Weather utility: protect time-sensitive information","forecasts and weather alerts","eligible ads outside urgent weather information","without slowing forecasts or obscuring alerts"),
        ("live_scores","Sports updates: protect live-score experience","live score or match updates","eligible existing match-centre or browsing inventory","without slowing live scores"),
        ("vpn_connection","Connectivity utility: preserve connection flow","VPN or secure connection features","eligible existing non-connection-critical ad placements","without slowing connection or disrupting the core service"),
        ("call_identity","Caller ID: preserve call experience","caller ID and call-management features","eligible existing non-call-critical ad placements","without interrupting calls"),
        ("image_makeover","AI image tools: protect creation flow","AI makeover or face-editing tools","eligible existing ads outside image generation","without interrupting creation or using face data for ad targeting"),
        ("timed_cooking_game","Cooking games: protect timed gameplay","cooking and serving gameplay","existing between-level ad opportunities, if present","without interrupting gameplay or paid progression"),
        ("cooking_game","Cooking games: protect serving flow","cooking and serving gameplay","eligible existing ads outside active serving, if available","without interrupting gameplay or paid progression"),
        ("daily_games","Daily puzzles: protect repeat play","daily games or puzzles","eligible existing ads around completed puzzles","without interrupting play"),
        ("competitive_matches","Competitive games: protect match flow","competitive matches and progression","eligible existing ads between matches, if available","without interrupting live competition"),
        ("level_puzzles","Level puzzles: protect puzzle flow","level-based puzzles","eligible existing ads after completed levels, if available","without interrupting puzzle solving"),
        ("runner_game","Runner games: protect run flow","running and obstacle gameplay","eligible existing ads between runs, if available","without interrupting active runs or paid progression"),
        ("vehicle_racing","Vehicle games: protect driving experience","driving or racing gameplay","eligible existing ads outside active driving, if available","without interrupting driving sessions"),
        ("photo_tools","Photo tools: preserve editing and browsing flow","photo or gallery tools","eligible ads outside core editing or recovery actions","without interrupting users' work"),
        ("health_tracking","Health utility: contextual ad yield","health or wellness tracking","eligible contextual ad inventory","without relying on sensitive health data or interrupting logging"),
    )
    if ad:
        for feature,angle,observed,target,protection in product_routes:
            if not features.get(feature):continue
            if feature=="editorial_feed" and (features.get("weather_alerts") or features.get("live_scores") or features.get("live_audio")):continue
            if feature=="video_entertainment" and (features.get("episodic_video") or features.get("episodic_audio") or features.get("live_audio")):continue
            signal="The verified listing or linked product page documents "+observed+". The format is a proposed discussion, not a detected placement."
            if established:
                signal+=f" AppGoblin estimates {mau:,.0f} monthly active users; this is modeled and not a traffic or placement measurement."
            opt=_option(angle,89 if established else 79,signal,
                f"I noticed {app} focuses on {observed}. Could TapMind help improve yield from {target}, {protection}? Open to a quick 15-minute call?",
                identity.get("website_feature_source") or base,extra=(base,ag if established else None))
            opt["product_proposal"]={"target":target,"protection":protection}
            options.append(opt)
    # Public product-level ad feedback supplies a current UX hypothesis
    # even for new/small apps lacking a case study. A single anonymous
    # complaint is not adequate: require same-symptom publisher acknowledgment
    # or multiple distinct recent reviews. Compare yield with the applicable
    # user-experience safeguard, never prescribe more ad load or blame an SDK.
    if ad:
        for review in review_opportunities(identity):
            acknowledged=review["publisher_acknowledged"]
            rank=review["priority"]
            corroborated=False
            if tr and type(tr.get("actives")) in (int,float) and type(tr.get("ad_rev")) in (int,float):
                a,r=tr["actives"],tr["ad_rev"]
                if a>=-.10 and (1+r)/(1+a)-1<=-.20:
                    rank=min(97,rank+2);corroborated=True
            why=("The exact public store includes recent ad-related feedback with an explicit same-symptom publisher acknowledgment." if acknowledged else
                 "The exact public store includes reports of the same ad-related symptom on multiple recent review dates.")
            why+=" This is not evidence of a widespread, unresolved or SDK-caused defect. Confirm the current symptom and eligible inventory before an incremental demand test."
            if corroborated:why+=" An independent modeled ad-yield-per-active-user direction also supports measurement, not a causal claim or measured ARPDAU."
            hook=(f"I saw your team acknowledge feedback about {review['label']} in {app}." if acknowledged else
                  f"I noticed recent store feedback about {review['label']} in {app}.")
            opener=hook+f" TapMind could {review['action']}. Open to a quick 15-minute call?"
            opt=_option("Recent ad feedback: "+review["label"],rank,why,opener,review["source"],extra=(base,ag if corroborated else None))
            opt["review_hypothesis"]=review
            opt["review_recency"]=review["latest_date"]
            options.append(opt)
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
    if features.get("financial_transactions") and ad:
        options.append(_option("Finance transaction flow: compliant ad yield",91,
          "The exact listing describes bank/wallet services and payment/transfer tasks. Advertising evidence is available, but active placements and advertiser permissions remain unverified. The proposed angle is category-appropriate demand without interfering with transactions or relying on account data.",
          f"Given {app}'s payments and wallet experience, could eligible existing non-transactional ads earn more without disrupting payments? TapMind could explore approved brand, agency and programmatic demand. Open to a quick 15-minute call?",
          base,extra=(ag,) if modeled_ads else ()))
    elif features.get("financial_transactions") and not ad:
        options.append(_option("Finance transaction flow: qualify ad inventory",12,
           "The listing confirms banking and payment functionality but not eligible live ads. Ask about current publisher ad inventory and approvals rather than assuming advertiser data access.",
           f"Is monetizing eligible existing ads outside the core payment flow a priority for {app}? If so, TapMind could explore approved brand, agency and programmatic demand without interrupting transactions or using sensitive account data. Open to a quick 15-minute call?",
           base,"qualification"))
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
          f"If {app} currently monetizes through ads, would you be open to a 15-minute call to explore where TapMind's direct and programmatic demand could improve yield?",
          ag,extra=(base,)))
    if not ad and features.get("walking_rewards") and not any(x.get("level")!="qualification" for x in options):
        options.append(_option("Walking rewards: qualify ad inventory",12,
            "The exact listing documents step rewards. Current publisher ad inventory is not verified; propose a discussion without suggesting reward or activity-data changes.",
            f"Is improving eligible existing ad yield part of {app}'s reward strategy? If so, TapMind could explore approved brand, agency and programmatic demand without changing reward value or relying on activity data. Open to a quick 15-minute call?",base,"qualification"))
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
    if not ad and recent_reports:
        case=recent_reports[0]
        direction={"advertising_growth":"growth in advertising revenue","advertising_pressure":"softer advertising revenue",
                   "programmatic_pressure":"pressure on programmatic volume","advertising_priority":"strength in advertising"}.get(case.get("business_signal"))
        if direction:
            segment=case.get("signal_segment")
            scope=f" in the {segment}" if segment else ""
            change=case.get("reported_change")
            if change and change.get("basis") in {"year-over-year","quarter-over-quarter"}:
                direction=f"a {change['percent']:g}% {change['basis']} {change['direction']} in advertising revenue"
                if segment=="digital advertising business":
                    direction=direction.replace("advertising revenue","digital ad revenue");scope=""
            period=case.get("period") or "recent"
            options.append(_option("Issuer advertising context: qualify app inventory",60,
                 "The issuer report describes advertising at company or segment level. It does not establish that this app currently serves ads.",
                 f"I noticed your {period} update reported {direction}{scope}. Is improving in-app ad yield for {app} a current priority? TapMind brings additional direct and programmatic demand. Open to a quick 15-minute call?",
                 case["source"],"qualification",extra=(base,case.get("ownership_source"))))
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
        if signal and case.get("reported_change") and case["reported_change"].get("basis") in {"year-over-year","quarter-over-quarter"}:
            change=case["reported_change"]
            signal=f"reported a {change['percent']:g}% {change['basis']} {change['direction']} in advertising revenue"
            if case.get("signal_segment")=="digital advertising business":
                signal=signal.replace("advertising revenue","digital ad revenue")
        if signal and case.get("signal_segment") and not (case.get("reported_change") and case["signal_segment"]=="digital advertising business"):
            segment=case["signal_segment"]
            signal+=" in the "+segment+("" if segment.endswith("business") else " segment")
        if signal and case.get("signal_window"):
            signal+=" for the "+case["signal_window"]
        if signal:
            period=case.get("period") or "recent"
            if features.get("daily_games") and features.get("membership"):
                app_context=f"With {app}'s daily games and membership offering, I wonder if there's room to increase what the free audience generates from ads without taking value away from members."
            elif features.get("editorial_video"):
                app_context=f"With {app}'s editorial and video content, I wonder if there's room to improve yield from eligible in-app ads without interrupting readers."
            elif identity.get("ad_free_premium_source"):
                app_context=f"For {app}, I'd focus on improving free-tier ad yield while preserving its ad-free premium experience."
            else:
                app_context=f"For {app}, I'd be interested in where additional demand could improve yield from existing ad inventory."
            report_score={"programmatic_pressure":94,"advertising_pressure":93,
                         "advertising_growth":88,"advertising_priority":77}.get(case["business_signal"],82)
            if case.get("exact_app"):report_score+=4
            # A recent, quantified app-brand segment report provides more
            # specific commercial timing than a generic free/premium model.
            from datetime import date
            try:age=(date.today()-date.fromisoformat(case.get("date") or "")).days
            except (TypeError,ValueError):age=9999
            brand=clean(app)
            segment=clean(case.get("signal_segment") or "")
            if 0<=age<=180 and len(brand)>=5 and f" {brand} " in f" {segment} " and case.get("reported_change"):
                report_score+=6
            if features.get("daily_games") and features.get("membership"):report_score+=2
            options.append(_option("Publisher earnings context + app ad monetization",report_score,
              f"The issuer ({case.get('scope','publisher')}) {period} report {signal} at the company level. It does not establish this app's revenue or current mediation. The app has advertising evidence; the proposed next step is incremental demand, not a diagnosed app problem.",
              f"I noticed {'your parent company’s' if case.get('ownership_source') else 'your'} {period} update {signal}. {app_context} TapMind brings direct advertiser demand alongside programmatic demand. Would you be open to a quick 15-minute call to compare where we could add value?",
              case["source"],extra=tuple(x for x in (base,ag if modeled_ads or provider_ads else None,case.get("ownership_source")) if x)))
    if ad:
        for case in evidence:
            if case.get("context_only") or not case.get("news_signal"):continue
            if case.get("news_signal") in {"ad_free_benefit_update","ad_free_benefit_announcement"} and case.get("exact_app"):
                announced=case["news_signal"]=="ad_free_benefit_announcement"
                age_score=98
                from datetime import date
                try:
                    if (date.today()-date.fromisoformat(case.get("date",""))).days<=90:age_score=100
                except (TypeError,ValueError):pass
                options.append(_option("Recent ad-free benefit update",age_score,
                    "A dated publisher notice documents "+("announced upcoming" if announced else "changed")+" ad-removal benefits for the exact app. Availability, live free-tier formats and impact are unverified.",
                    f"I noticed {app} recently "+("announced changes to" if announced else "updated")+" its ad-removal benefits. Could TapMind help improve yield from eligible free-user ads without reducing the value of paid ad skips? Open to a quick 15-minute call?",
                    case["source"],extra=(base,ag if report.get("summaries") else None)))
                continue
            label={"ad_supported_launch":"announced an ad-supported offering",
                   "programmatic_expansion":"announced an expansion of programmatic advertising",
                   "new_ad_format":"announced a new advertising format"}.get(case["news_signal"])
            if not label:continue
            options.append(_option("Recent monetization development",94,
                f"The dated source describes a publisher development: {label}. Scope is {'the app' if case.get('exact_app') else 'the publisher'}; current inventory remains unverified.",
                f"I saw {case['scope']} {label}. If that's still a priority, I'd love to compare how TapMind's additional direct and programmatic demand could improve yield on eligible in-app placements without increasing ad frequency. Open to a 15-minute call?",
                case["source"],extra=(base,)))
    if ad and plan:
        # A free-versus-paying-user assumption is not justified by actual
        # paid ad tiers. Compare the remaining evidence-backed levers instead.
        options=[o for o in options if not incompatible(o) and o["angle"]!="Ad-led revenue efficiency"]
        opt=_option("Paid ad-supported plan yield",93,
            plan["scope"]+" Improve demand competition rather than increasing ad load. Preserve subscription benefits, rights and playback; do not assume any free-tier volume.",
            f"I noticed {app} offers paid ad-supported and ad-free plan choices. TapMind could test brand, agency and programmatic demand on eligible ad-supported inventory while preserving playback and paid entitlements. Open to a quick 15-minute call?",
            plan["source"],extra=(base,))
        opt["plan_constraint"]=True
        options.append(opt)
    ranked=sorted(options,key=lambda o:(o["score"],bool(o.get("case_exact_app")),o.get("case_result_year",0),o.get("strategic_priority",0),o.get("review_recency","")),reverse=True)
    distinct=[]
    for item in ranked:
        if item["angle"] not in {prior["angle"] for prior in distinct}:
            distinct.append(item)
    winner=distinct[0].copy()
    if tr and winner["angle"] in {"Earn more from growing usage","Improve modeled ad yield per active user","Monetize recent install growth"}:
        winner["modeled_trend"]=tr
    # Complement a verified, exact-app historical case with a recent,
    # substantial model trend only if both describe ad monetization. The
    # model is not measured ARPDAU, a causal claim, or a guaranteed uplift.
    if tr and ad and ag and winner.get("case_exact_app") and winner.get("case_hook"):
        a,r=tr.get("actives"),tr.get("ad_rev")
        if type(a) in (int,float) and type(r) in (int,float) and a>=-.10 and r<0 and (1+r)/(1+a)-1<=-.20:
            decline=1-(1+r)/(1+a)
            winner["case_yield_proxy_decline"]=decline
            winner["sources"]=list(dict.fromkeys([*winner["sources"],ag]))
            winner["why"]+=f" AppGoblin models ad revenue per weekly active user down {decline:.0%} over four complete weeks through {tr['through']}; confirm this against publisher analytics."
            winner["modeled_trend"]=tr
    if identity.get("website_ad_source") or identity.get("website_feature_source") or identity.get("ad_free_premium_source"):
        winner["sources"]=list(dict.fromkeys(x for x in [*winner.get("sources",[]),identity.get("website_ad_source"),identity.get("website_feature_source"),identity.get("ad_free_premium_source")] if x))
    if winner.get("plan_constraint"):
        usp_options=[{"key":"Subscription-safe incremental demand","score":100,
            "why":"The documented paid ad-supported tier calls for a controlled yield comparison, not a free-user or new-ad-load pitch.",
            "line":"TapMind could add brand, agency and programmatic demand on eligible ad-supported inventory while preserving paid entitlements."}]
    elif winner.get("objective"):
        objective=winner["objective"]
        usp_options=[{"key":objective["family"],"score":100,"why":"Matches the publisher’s dated stated objective rather than a generic demand pitch.","line":"TapMind could "+objective["action"]+"."}]
    elif winner.get("review_hypothesis"):
        review=winner["review_hypothesis"]
        usp_options=[{"key":review["capability"],"score":100,"why":"Matches the recent exact-app ad-experience evidence; verify the live concern and current control settings rather than assuming a problem.","line":"TapMind could "+review["action"]+"."}]
    elif winner.get("joint_hypothesis"):
        usp_options=[{"key":"Lightweight demand integration","score":100,"why":"Usage/yield estimates and independently reported review concerns favor an overhead-controlled test, not more ad opportunities.","line":winner["joint_hypothesis"]["action"]}]
    else:
        usp_options=rank_usps(identity,report,winner,recipient_focus)
    winner["selected_usp"]=usp_options[0]
    winner["usp_alternatives"]=usp_options[1:]
    winner["linkedin_opener"]=winner["opener"] if winner.get("objective") or winner.get("joint_hypothesis") or winner.get("review_hypothesis") or winner.get("plan_constraint") else smart_linkedin(winner,app,identity,usp_options[0])
    if winner["angle"] in PROPOSALS:
        winner["opener"]=winner["linkedin_opener"]
    elif (winner.get("case_hook") or winner["angle"] in {route[1] for route in product_routes}) and usp_options[0].get("line"):
        ask="Open to a quick 15-minute call?"
        winner["opener"]=winner["opener"].removesuffix(ask).rstrip()+" "+usp_options[0]["line"]+" "+ask
    if (winner["angle"]=="Historical reward value exchange" and "try new cars" in winner.get("case_hook","")) or (winner["angle"]=="Historical mediation network diversification" and "rather than add more ads" in winner.get("case_hook","")):
        winner["opener"]=winner["linkedin_opener"]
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
    if ad and plan and not winner.get("plan_constraint") and winner["level"]!="qualification":
        winner["opener"]=subscription_guard(winner["opener"])
        winner["linkedin_opener"]=subscription_guard(winner["linkedin_opener"])
    winner["alternatives"]=[{"angle":o["angle"],"why":o["why"],"source":o["source"],"score":o["score"]} for o in distinct[1:]]
    # Explain the decision internally, rather than expose modeled data in outreach.
    winner["decision"]={
        "selected_angle":winner["angle"],
        "evidence_strength":("Current exact-store subscription choices; eligible inventory unverified" if winner.get("plan_constraint") else "Current exact-store ad feedback; test hypothesis, not diagnosed defect" if winner.get("review_hypothesis") else
            "Converging modeled and independent store evidence; hypothesis only" if winner.get("joint_hypothesis") else
            "Current dated exact-app objective" if winner.get("objective") else
            "Previously read historical evidence; current read unavailable" if winner.get("cached_historical_case") else
            "Read exact-app historical evidence" if winner.get("case_exact_app") else
            "Read historical evidence; scope to verify" if winner.get("case_hook") else
            "Qualified hypothesis, not observed problem" if winner.get("level")=="qualification" else
            "Evidence-informed hypothesis; verify live setup"),
        "why_this_capability":usp_options[0].get("why") or usp_options[0].get("reason") or usp_options[0].get("name"),
        "validation":assessment(winner,identity),
        "runner_up":distinct[1]["angle"] if len(distinct)>1 else None,
        "competing_strategies":compare_opportunities(distinct,winner),
        "test_action":winner.get("objective",{}).get("action") or winner.get("joint_hypothesis",{}).get("action") or winner.get("review_hypothesis",{}).get("action") or usp_options[0].get("line"),
        "current_problem":winner.get("objective",{}).get("problem"),
    }
    if ad and plan:
        winner["decision"]["revenue_model"]=plan["scope"]
        winner["decision"]["validation"]=PLAN_TEST if winner.get("plan_constraint") else winner["decision"]["validation"].split(" Run the comparison",1)[0]+" Protect ad-free entitlements; track total revenue per subscriber, cancellation and plan conversion at unchanged ad load."
        winner["sources"]=list(dict.fromkeys([*winner["sources"],plan["source"]]))
        winner["why"]+=" Paid ad-supported plan eligibility is explicit; no assumption of free-tier traffic."
    if adjudication["negative_model"] and adjudication["direct_official_positive"]:
        winner["decision"]["source_conflicts"]=[adjudication["reason"]]
        winner["why"]+=" Evidence reconciliation: "+adjudication["reason"]
    winner["why"]+=" Suggested validation: "+winner["decision"]["validation"]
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
            f"Is improving ad revenue per active user a priority for {app}? TapMind could bring more demand to improve yield per player. {cta}",
        "Monetize recent install growth":
            f"If growing {app}'s user base is a priority, TapMind could help improve yield from eligible existing ads without increasing ad frequency. {cta}",
        "AdMob waterfall fit":
            f"If AdMob is still the setup for {app}, TapMind could add regional direct and programmatic demand through a lightweight adapter. Would you be open to comparing yield?",
        "Protect purchases while improving ad yield":
            f"If ads and purchases are both part of {app}'s strategy, I'd love to explore how TapMind could grow yield from free players without affecting purchase conversion. {cta}",
        "Finance advertiser demand":
            f"For {app}'s finance-focused audience, TapMind could bring additional demand from banks, brokerages and asset managers alongside programmatic demand. {cta}",
        "Improve existing ad yield":
            f"I noticed {app} monetizes through ads. I'd love to explore which format or market could earn more through TapMind's direct and programmatic demand. {cta}",
        "Additional demand and lightweight integration":
            f"For {app}, if minimizing integration overhead is a priority, I'd love to explore additional direct and programmatic demand through TapMind's lightweight integration. {cta}",
        "Monetize free engagement while protecting membership":
            f"I noticed {app} combines daily games with membership. TapMind could help improve ad yield from the free audience without reducing membership value. {cta}",
        "Monetize original content engagement":
            f"I noticed {app} combines editorial content and video. TapMind could help improve yield from eligible in-app ads without interrupting readers. {cta}",
        "Grow free-player ad yield while protecting game purchases":
            f"Given {app}'s immersive gameplay, I'd love to explore how TapMind could grow free-player ad yield without disrupting the game experience. {cta}",
        "Improve modeled ad yield":
            f"If {app} currently monetizes through ads, I'd love to explore where TapMind's direct and programmatic demand could improve yield. {cta}",
        "Qualify ad monetization":
            f"Is in-app ad monetization part of {app}'s current strategy? If so, I'd love to explore whether TapMind could bring additional demand. {cta}",
    }
    if angle in compact:
        return compact[angle]
    first=original.split(". ",1)[0].rstrip(".")
    if angle=="Mature game lifecycle + ad monetization":
        return f"{first}. TapMind could help grow free-player ad yield without disrupting gameplay or purchases. {cta}"
    if angle=="Publisher earnings context + app ad monetization":
        if "ad-free premium experience" in original:
            return f"{first}. Could TapMind help improve free-tier ad yield for {app} while preserving the ad-free premium experience? {cta}"
        return f"{first}. I'd love to explore how TapMind's additional demand could improve ad yield for {app}. {cta}"
    if angle=="Yield on a documented placement":
        return f"{first}. TapMind could help that placement earn more without increasing ad frequency. {cta}"
    if angle=="Regional demand where the app has charted":
        return f"{original.split(' TapMind',1)[0]} TapMind could add regional direct and programmatic demand. {cta}"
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
    if angle in PROPOSALS:
        key,line,_=PROPOSALS[angle]
        add(key,101,"Matches the completed experiment and its documented safeguards; confirm the active setup.",line)
    elif angle=="Historical render-rate optimization":
        add("Lightweight integration and fail-safe",100,"The verified case identifies render performance and ad refresh as the prior optimization focus, not a current defect.",
            "TapMind could add compatible demand with lightweight integration and a fail-safe, preserving the product experience and rendering metrics.")
    elif angle=="Historical transparent supply-path strategy":
        add("Compatible advertiser demand through approved routes",100,"The historical case focuses on supply-path transparency and bidder access; no current commercial settlement relationship is inferred.",
            "TapMind could explore relevant brand, agency and programmatic demand through your approved buying routes without disrupting existing commercial arrangements.")
    elif angle=="Historical adaptive banner rollout":
        add("Adaptive banner yield",99,"The reported test and rollout concern existing banner inventory, not a current ad problem.",
            "TapMind could add compatible demand to eligible banner auctions without increasing ad density or changing layout.")
    elif angle=="Historical privacy-safe native strategy":
        add("Privacy-conscious contextual native demand",100,"The finance/consumer case documented privacy-oriented native advertising; this is not authorization to use personal financial data.",
            "TapMind could bring relevant approved brand, agency and programmatic demand to existing native inventory without using sensitive customer or financial data.")
    elif angle=="Historical managed header-bidding migration":
        add("Low-overhead demand integration",98,"The case documents a header-bidding or ad-server migration with an operational or engineering objective, not today's stack.",
            "TapMind could explore compatible demand through your current auction setup while keeping engineering effort low.")
    elif angle=="Historical SDK latency strategy":
        add("Lightweight integration and fail-safe",98,"Prior case addresses ad latency and SDK or app-performance overhead; no current latency estimate is inferred.",
            "TapMind could test incremental demand through a lightweight integration with a fail-safe, while monitoring ad load time.")
    elif angle=="Historical operational auction efficiency":
        add("Low-overhead demand integration",98,"Earlier case describes bidding/mediation and reducing operational work; current stack not established.",
            "TapMind could explore compatible advertiser demand while keeping engineering and mediation maintenance effort low.")
    elif angle=="Historical SDK efficiency strategy":
        add("Lightweight integration and fail-safe",98,"The case explicitly identifies SDK footprint as an optimization objective.",
            "TapMind’s lightweight integration and built-in fail-safe are designed to minimize disruption.")
    elif angle=="Historical rewarded content unlock strategy":
        add("Rewarded content yield",98,"The earlier case describes viewers choosing rewarded ads to unlock content, not active volume today.",
            "If those rewarded unlocks are still active, TapMind could add relevant advertiser demand to improve their yield without increasing ad frequency.")
    elif angle=="Historical rewarded non-payer strategy":
        add("Purchase-safe yield",98,"Rewarded advertising targeted non-payers in the documented case.",
            "TapMind could bring additional advertiser competition to rewarded inventory while protecting purchase conversion.")
    elif angle=="Historical app-open auction strategy":
        add("App-open auction competition",98,"The case describes app-open auction or waterfall performance.",
            "TapMind could add competition for eligible app-open requests and improve net yield without more ads.")
    elif angle=="Historical native-in-banner auction strategy":
        add("Native and banner auction competition",98,"The case explicitly documents native advertiser demand added to banner slots, not present-day placement availability.",
            "If those slots are still active, TapMind can add direct and programmatic demand to improve competition without adding ad slots.")
    elif angle=="Historical content video monetization strategy":
        add("In-stream video demand",98,"The historical case explicitly documents in-stream or pre-roll inventory; confirm present format and integration.",
            "TapMind could bring additional video advertiser demand to eligible existing slots without increasing ad frequency.")
    elif angle=="Historical native MREC strategy":
        add("Native MREC demand",98,"The historical case documents native medium rectangle advertising, not current placement use.",
            "If those units still run, TapMind could bring compatible brand, agency and programmatic demand while preserving the content flow.")
    elif angle=="Historical controlled ad rollout":
        add("Brand-safe advertiser competition",98,"The previous case documented small-group testing, ad quality and engagement/retention guardrails.",
            "TapMind could explore compliant, relevant brand, agency and programmatic demand on eligible existing placements while protecting user experience.")
    elif angle=="Historical banner placement optimization":
        add("Banner placement yield",98,"The earlier case described banner placement optimization, not proof of the current placement configuration.",
            "TapMind could bring extra bid competition to eligible banners without increasing ad frequency.")
    elif angle=="Historical banner floor testing":
        add("Banner yield without extra frequency",98,"The historical case documents testing banner floor prices. No current floor, fill or eCPM gap is established.",
            "If those banners still run, TapMind could bring additional bid competition while keeping ad frequency unchanged.")
    elif angle=="Historical bidder diversification":
        add("Diversified auction demand",98,"The case describes widening bidder competition; today's partners and auction routes require confirmation.",
            "TapMind could explore additional brand, agency and programmatic demand through eligible existing auction routes.")
    elif angle=="Historical interstitial yield":
        add("Interstitial yield and ad quality",98,"The case documents historical interstitial eCPM improvement; current placement and outcome are unverified.",
            "If interstitials are still active, TapMind could bring direct, agency and programmatic competition while protecting ad quality and frequency.")
    elif angle=="Historical mediation network diversification":
        add("Diversified auction demand",98,"The earlier case reports adding demand partners to diversify mediation; current configuration is not verified.",
            "TapMind could bring distinct direct, agency and programmatic advertiser demand to eligible existing auctions without adding placements.")
    elif angle=="Historical bidding and waterfall strategy":
        add("Compatible auction demand",98,"The case explicitly describes both bidding and waterfall. Current mediation and retention are not verified.",
            "TapMind could explore compatible extra demand while protecting user retention and paid conversion.")
    elif angle=="Historical native reel/video strategy":
        add("Native video demand",98,"The earlier verified case describes native/reel-style video advertisements intended to fit the content flow.",
            "If those formats are still active, TapMind could bring relevant brand, agency and programmatic demand to improve yield without interrupting the feed.")
    elif angle=="Historical fullscreen and rewarded strategy":
        add("Interstitial and rewarded auction yield",98,"The historical case describes full-screen and rewarded formats; current placements are not established.",
            "If those formats still run, TapMind could bring direct and programmatic demand to improve yield without increasing ad frequency.")
    elif angle=="Historical outstream video strategy":
        add("Outstream video and native demand",98,"The earlier case describes video monetization within existing display inventory.",
            "If that inventory is still active, TapMind could add video advertiser demand without increasing ad density.")
    elif angle=="Historical reward value exchange":
        add("Rewarded demand while preserving reward value",99,
            "The historical case describes an actual opt-in reward rather than a hypothesized placement; maintain reward and purchase economics.",
            "If these opt-in ads still run, TapMind could add relevant brand, agency and programmatic demand without changing the reward or purchase experience.")
    elif angle=="Historical rewarded natural-break strategy":
        add("Rewarded demand at natural breaks",99,
            "The historical case describes actual rewarded ads at natural pauses; preserve that experience rather than increase ad frequency.",
            "If those opt-in placements are still active, TapMind could add relevant brand, agency and programmatic demand without disrupting gameplay.")
    elif angle.startswith("Historical documented "):
        fmt=angle.removeprefix("Historical documented ").removesuffix(" advertising")
        add(fmt.capitalize()+" demand and yield",98,
            "The read historical exact-app case documents a completed ad-format action; today's inventory is unconfirmed.",
            f"If those placements are still active, TapMind could bring relevant brand, agency and programmatic demand to improve their yield {product_ad_guard(identity)}.")
    elif angle=="Historical native placement strategy":
        add("Native placement yield",98,"The case documents native ads and a product or placement objective.",
            "If those native placements are still active, TapMind could bring incremental demand without changing the layout.")
    if angle in {"Audio series: protect listening flow","Short-form drama: protect episode viewing","Sports updates: protect live-score experience"}:
        add("Relevant video and brand demand",91,"Content or live sports context makes advertiser and format relevance useful; actual eligible formats must be confirmed.","TapMind could add brand, agency and programmatic demand to eligible existing inventory without increasing ad interruptions.")
    if angle in {"Weather utility: protect time-sensitive information","Connectivity utility: preserve connection flow","Caller ID: preserve call experience","Photo tools: preserve editing and browsing flow","AI image tools: protect creation flow","Alarm utility: protect wake-up experience","Transport utility: protect live status","Document utility: protect editing flow"}:
        add("Lightweight integration and fail-safe",94,"The product performs a time-sensitive or performance-dependent task, so minimizing overhead is relevant.","TapMind's lightweight integration and fail-safe are designed to minimize disruption while adding ad demand.")
    if angle in {"Cooking games: protect timed gameplay","Cooking games: protect serving flow","Daily puzzles: protect repeat play","Driving gameplay: protect driving sessions","Competitive games: protect match flow","Level puzzles: protect puzzle flow","Runner games: protect run flow","Vehicle games: protect driving experience"}:
        add("Game progression and ad yield",94,"The observed gameplay supports improving eligible inventory around natural breaks, not inserting new interruptions.","TapMind could bring direct and programmatic demand to improve yield without increasing ad frequency.")
    if angle=="Finance transaction flow: compliant ad yield":
        add("Approved financial and contextual advertiser demand",100,"Regulated transaction screens need a seamless user experience and publisher-controlled advertiser eligibility; existing display formats require confirmation.",
            "TapMind could explore approved brand, agency and programmatic demand across relevant verticals outside payment flows, without sensitive account data.")
    if angle=="Walking rewards: protect reward economics":
        add("Reward-value and privacy protection",98,"The visible product uses step rewards; proposed ads should preserve reward economics rather than target health or activity data.",
            "TapMind could bring additional eligible brand, agency and programmatic demand without changing reward value or using sensitive activity data.")
    if angle in {"Education: protect lesson flow","News feed: protect readership","Video entertainment: protect viewing"}:
        add("Relevant advertiser demand without added frequency",96,"Documented content consumption suggests preserving the learning/read/playback flow and reserved campaigns.",
            "TapMind could add relevant brand, agency and programmatic demand to eligible existing inventory without interrupting the experience.")
    if angle=="Health utility: contextual ad yield":
        add("Contextual advertiser fit",94,"Health information can be sensitive; benefit should not depend on targeting sensitive health data.","TapMind could explore relevant contextual advertiser demand on eligible inventory without using sensitive health data.")
    if angle=="Free-tier yield while protecting the premium plan":
        add("Free-tier yield with premium protection",98,"The published subscription benefit means only eligible free-tier ad inventory should be evaluated.",
            "TapMind could bring brand, agency and programmatic demand to existing free-tier ads without increasing frequency or reducing the paid experience.")
    if angle=="Recent ad-free benefit update":
        add("Preserve paid ad-removal value",98,"A dated exact-app notice documents changed paid ad-removal benefits.",
            "TapMind could bring additional demand to eligible free-user ads without reducing the value of paid ad skips.")
    if angle in {"Finance advertiser demand"}:
        add("Financial advertiser verticals",100,"The app is finance-focused; these advertiser categories are a proposed fit.",
            "TapMind brings demand from banks, brokerages and asset managers alongside programmatic bids.")
    if angle in {"Regional yield","Regional demand where the app has charted","Regional demand matched to recent estimated installs"}:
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
    trend=option.get("modeled_trend") or {}
    if usp["key"]=="qualify":
        return original
    f=identity.get("product_features",{})
    # The lead is app- or source-specific. No unsupported live platform assertion.
    if option.get("case_hook"):
        hook=option["case_hook"]
    elif angle=="Established gameplay audience: yield and performance":
        if f.get("stunt_update") and f.get("performance_update"):
            hook=f"I noticed the update for {app} adds stunt levels and improves performance."
        elif f.get("performance_update"):
            hook=f"I noticed the store update for {app} emphasizes performance."
        else:
            hook=f"Given {app}'s driving missions, I'd prioritize ad yield without interrupting gameplay."
    elif angle=="Established audience: incremental yield":
        hook=f"For {app}, I'd prioritize revenue from existing ad opportunities over increasing frequency."
    elif angle=="Segmented LiveOps: monetize non-payers":
        hook=f"I read about {app}'s earlier work on offers for paying and non-paying players. I'd explore improving ad yield from non-payers while protecting those LiveOps offers."
    elif angle=="Driving gameplay: protect driving sessions":
        hook=f"Given {app}'s driving gameplay, I'd explore ad yield without interrupting driving sessions."
    elif angle=="Battle progression: protect in-game purchases":
        hook=f"I noticed {app} builds progression around battles and gear. I'd explore yield on existing ad placements outside combat."
    elif angle=="Survival defence: improve end-of-run yield":
        hook=f"With {app}'s survival gameplay, I'd focus on existing end-of-run ad opportunities, if you have them, rather than interruptions during defence."
    elif angle=="Merge progression: preserve purchase conversion":
        hook=f"Given {app}'s merge progression, if purchases are part of your strategy, I'd focus on growing ad yield without disrupting the player experience."
    elif angle=="Improve yield per player while protecting purchases":
        hook=f"For {app}, I see room to explore more ad yield per player while protecting purchases."
    elif angle in {"Earn more from growing usage","Improve modeled ad yield per active user","Monetize recent install growth"}:
        # Research-tool estimates decide what to ask about, not what to claim.
        # Use verified store product context when available.
        guard=next((text for key,text in (
            ("alarm_utility","without disrupting wake-up tasks"),
            ("transport_live_status","without delaying live status"),
            ("call_identity","without interrupting calls"),
            ("episodic_audio","without interrupting listening"),
            ("episodic_video","without interrupting episodes"),
            ("document_editing","without disrupting document editing"),
            ("driving_missions","without interrupting gameplay"),
            ("daily_games","without interrupting puzzles"),
            ("live_scores","without slowing live scores"),
            ("weather_alerts","without obscuring weather alerts"),
            ("photo_tools","without interrupting photo tasks"),
            ("health_tracking","without relying on sensitive health data"),
        ) if f.get(key)),"without showing users more ads")
        if angle=="Monetize recent install growth":
            hook=f"If acquiring new users is a priority for {app}, could eligible ads earn more {guard}?"
        else:
            hook=f"Is improving ad revenue per active user for {app} {guard} a priority?"
    elif angle=="AdMob waterfall fit":
        hook=f"I'd like to explore where additional auction competition could improve {app}'s ad yield."
    elif angle=="Finance transaction flow: compliant ad yield":
        hook=f"I noticed {app} combines banking and everyday payments. I'd focus on eligible ad yield outside the payment flow."
    elif angle=="Finance advertiser demand":
        hook=f"I noticed {app}'s finance-focused audience and see a potential fit for relevant advertiser demand."
    elif angle=="Monetize free engagement while protecting membership":
        hook=f"I noticed {app}'s daily games and membership offering; I'd explore ad yield from free users without reducing membership value."
    elif angle=="Grow free-player ad yield while protecting game purchases":
        hook=f"Given {app}'s immersive gameplay, I'd explore ad yield from free players without interrupting the game."
    elif angle=="Monetize original content engagement":
        hook=f"I noticed {app}'s editorial content and video; I'd focus on ad yield without interrupting readers."
    elif angle=="Regional demand matched to recent estimated installs":
        hook=original.split("? ",1)[0]+"?"
    elif angle=="Regional demand where the app has charted":
        hook=original.split(" TapMind",1)[0]
    elif angle=="Regional yield":
        hook=original.split(" TapMind",1)[0]
    elif angle in {"Mature game lifecycle + ad monetization","Publisher earnings context + app ad monetization","Recent monetization development",
                   "Improve auction yield","Acquisition payback","Returning-player payback","Improve acquisition payback without more ads",
                   "Yield on a documented placement"}:
        hook=original.split(". ",1)[0].rstrip(".")+"."
        if angle=="Improve auction yield":
            hook+=f" I'd explore more yield from {app}'s eligible ads {product_ad_guard(identity)}."
        if angle=="Publisher earnings context + app ad monetization":
            if f.get("call_identity"):
                hook+=f" I'd explore extra ad yield for {app} without interrupting caller ID."
            elif f.get("daily_games") and f.get("membership"):
                hook+=f" I'd explore free-player ad yield while protecting {app}'s membership value."
            else:
                hook+=(f" I'd explore free-tier ad yield for {app} while protecting its premium experience." if identity.get("ad_free_premium_source") else f" I'd love to explore ad yield for {app}.")
    elif angle in {"Audio series: protect listening flow","Short-form drama: protect episode viewing","Weather utility: protect time-sensitive information","Sports updates: protect live-score experience","Connectivity utility: preserve connection flow","Caller ID: preserve call experience","Photo tools: preserve editing and browsing flow","Health utility: contextual ad yield","AI image tools: protect creation flow","Cooking games: protect timed gameplay","Cooking games: protect serving flow","Daily puzzles: protect repeat play","Alarm utility: protect wake-up experience","Transport utility: protect live status","Document utility: protect editing flow","Competitive games: protect match flow","Level puzzles: protect puzzle flow","Runner games: protect run flow","Vehicle games: protect driving experience","Walking rewards: protect reward economics","Education: protect lesson flow","News feed: protect readership","Video entertainment: protect viewing"}:
        hook=option["opener"].split(" Open to a quick",1)[0].replace("Could TapMind help improve yield from", "I'd focus on yield from").rstrip("?.")+"."
    elif angle=="Lightweight demand with performance protection":
        hook=f"If integration overhead matters for {app}, I'd explore yield without adding unnecessary overhead."
    elif angle=="Recent ad-free benefit update":
        hook=original.split(". ",1)[0]+"."
    elif angle=="Free-tier yield while protecting the premium plan":
        hook=f"I noticed {app} offers an ad-free premium option; I'd focus on improving yield from the free tier while preserving that experience."
    elif angle in {"Protect purchases while improving ad yield"}:
        hook=f"For {app}, I'd focus on earning more from ads without affecting the purchase experience."
    elif angle=="Ad-led revenue efficiency":
        hook=f"If advertising is a key revenue source for {app}, I'd focus on fill and net ad revenue per active user."
    elif angle=="Improve modeled ad yield":
        hook=f"Is ad monetization a current priority for {app}?"
    else:
        hook=f"I'd love to explore ways to improve ad yield for {app}."
    line=usp["line"]
    if angle=="Historical separate rewarded-video auction test" and f.get("episodic_audio"):
        line="If still active, TapMind could test brand, agency and programmatic demand at the same reward and eligibility, protecting listening and paid access."
    if angle=="Historical offerwall diversification" and f.get("episodic_audio"):
        line="If you also have eligible ads separate from offerwalls, TapMind could test extra brand, agency and programmatic demand while protecting listening flow, rewards and paid access."
    if usp["key"]=="Purchase-safe yield" and "protect" in hook:
        line="TapMind can introduce additional advertiser demand without increasing ad frequency."
    if angle=="Historical mediation network diversification" and "rather than add more ads" in hook:
        line="TapMind could test extra brand, agency and programmatic demand on existing placements and compare net revenue per request."
    if angle=="Historical reward value exchange" and "try new cars" in hook:
        line="If still active, TapMind could test brand and programmatic demand on those opt-in ads without changing rewards or interrupting driving."
    if angle=="Historical SDK latency strategy" and f.get("document_editing"):
        line="TapMind could test extra demand via a lightweight integration on eligible ads, measuring load time without interrupting editing or saving."
    elif angle=="Historical SDK latency strategy" and "show rate" in hook:
        line="TapMind could test incremental demand via a lightweight integration while monitoring show rate and net revenue per request."
    if angle in {"Historical publisher auction efficiency","Historical publisher reward and demand diversification"}:
        line=f"For {app}, "+("we could compare compatible incremental brand, agency and programmatic demand at unchanged ad frequency while monitoring operational overhead." if angle=="Historical publisher auction efficiency" else "we could compare incremental brand, agency and programmatic demand on eligible opt-in ads at unchanged rewards and frequency.")
    if angle=="Historical publisher screen-rule monetization":
        line=f"If those rules apply to {app}, we could compare eligible brand, agency and programmatic demand at unchanged screen rules and frequency."
    if angle=="Historical native MREC strategy" and (f.get("photo_tools") or f.get("photo_sharing")):
        line="If those units still run, TapMind could add compatible brand, agency and programmatic demand while preserving photo sharing."
    if angle=="Historical native reel/video strategy" and f.get("call_identity"):
        line="If those units still run, TapMind could add compatible brand, agency and programmatic demand without interrupting caller ID or call management."
    if angle=="Historical bidder diversification" and f.get("editorial_video"):
        line="TapMind could explore additional brand, agency and programmatic demand on eligible feed inventory without changing ad frequency."
    if angle=="Historical controlled ad rollout" and "finance" in str(identity.get("category","")).lower():
        line="TapMind could explore compliant financial, agency and programmatic demand on eligible placements without affecting account management or transfers."
    if angle=="Historical banner placement optimization" and f.get("transport_live_status"):
        line="TapMind could bring additional demand to eligible banners while keeping live status and navigation fast."
    if angle=="Historical banner floor testing" and f.get("alarm_utility"):
        line="Could TapMind add bid competition to eligible banners without interrupting wake-up tasks?"
    elif angle=="Historical banner floor testing" and f.get("transport_live_status"):
        line="Could TapMind add India-focused demand if India is a priority, while keeping live status fast?" if "india" in hook.lower() else "Could TapMind add bid competition to eligible banners while keeping live status fast?"
    elif angle=="Historical banner floor testing" and f.get("health_tracking"):
        line="TapMind could add bid competition on eligible banners without using sensitive health information."
    if angle=="Historical bidding and waterfall strategy" and f.get("episodic_video"):
        line="Could TapMind add compatible demand while protecting episode completion and retention?"
    elif angle=="Historical bidding and waterfall strategy" and f.get("document_editing"):
        line="Could TapMind add compatible demand on eligible free-tier ads without interrupting editing or reducing paid-plan value?"
    if option.get("case_hook") and (f.get("financial_transactions") or re.search(r"\b(?:finance|financial)\b",str(identity.get("category") or ""),re.I)) and "sensitive" not in line:
        line=line.rstrip(".")+(" while protecting payments and sensitive account data." if f.get("financial_transactions") else " without using sensitive financial data.")
    elif option.get("case_hook") and (f.get("health_tracking") or f.get("walking_rewards")) and "sensitive" not in line:
        line=line.rstrip(".")+(" and" if "without " in line.lower() else "")+" without using sensitive health or activity data."
    elif option.get("case_hook") and f.get("weather_alerts") and "weather alerts" not in line:
        line=line.rstrip(".")+" while keeping urgent forecasts and weather alerts clear."
    elif angle=="Historical rewarded content unlock strategy" and identity.get("iap_disclosed"):
        line=line.rstrip(".")+" while preserving the paid viewing experience."
    message=f"{hook} {line} Open to a quick 15-minute call?"
    if len(message)>300 and option.get("angle")=="Historical publisher brand-demand efficiency":
        # Explicitly publisher-level historical evidence; retain operational
        # workload, paid access and technical compatibility, not uplift.
        message=f"{hook} Could TapMind test extra brand, agency and programmatic demand on eligible ads, if compatible, protecting ad-free members and ad ops workload? Open to 15 minutes?"
    if len(message)>300 and (proposal:=option.get("product_proposal")):
        # For longer product titles, fold the selected USP into one value
        # question, retaining the original conditional placement and safeguard.
        target=proposal["target"]
        guard=proposal["protection"]
        demand=("lightweight demand integration" if usp["key"]=="Lightweight integration and fail-safe"
                else "brand, agency and programmatic demand")
        message=f"For {app}, could TapMind's {demand} improve yield from {target}, {guard}? Open to 15 minutes?"
    return message
