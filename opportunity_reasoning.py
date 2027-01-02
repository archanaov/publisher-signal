"""Conservative semantic decision lane: current stated business objectives,
distinct actions and test guardrails. No model/service calls or inferred facts."""
from datetime import date
import re
from urllib.parse import urlsplit

# Each family has a distinct action and measurement, not a renamed demand pitch.
OBJECTIVES = (
    ("performance", r"\b(?:latency|ad load time|show rate|render rate|SDK overhead|SDK footprint|app performance)\b",
     "ad delivery performance", "test additional demand through a lightweight integration", "net revenue per eligible request and ad load time, plus show rate and stability", 5),
    ("purchase", r"\b(?:purchase conversion|subscription conversion|subscriber retention|paid subscription|in-app purchases|IAP conversion|membership value)\b",
     "protecting paid conversion while growing ad revenue", "test eligible free-tier inventory with demand from brands and programmatic partners", "total revenue per active user, paid conversion and retention", 4),
    ("floor", r"\b(?:price floors?|floor prices?|floor optimization|floor optimisation|eCPM floors?)\b",
     "balancing bid floors and fill", "test incremental bid competition at existing floors", "net revenue per eligible request, fill and winning bid prices", 4),
    ("regional", r"\b(?:regional ad demand|regional advertiser demand|local advertiser demand|local advertisers|regional advertisers|under-monetized markets|under-monetised markets)\b",
     "improving regional advertiser coverage", "compare incremental regional brand and agency demand alongside programmatic partners in one eligible market", "net revenue per eligible request and fill by country", 3),
    ("rewarded", r"\b(?:rewarded (?:video )?ads?|rewarded placements?|opt-in ads?)\b",
     "rewarded ad yield", "test extra advertiser competition on existing opt-in placements while keeping rewards unchanged", "net revenue per rewarded request, completion and reward uptake", 3),
    ("auction", r"\b(?:bid competition|bid density|ad fill|fill rates?|unfilled impressions|unfilled ad requests|demand diversification|demand partners?|ad yield)\b",
     "improving yield from existing advertising", "test incremental brand, agency and programmatic demand alongside current partners", "net revenue per eligible request, bid density and fill", 2),
)
# Must be a stated current objective, not any mention of a metric.
PRESENT = re.compile(r"\b(?:remains? (?:a |our |the )?(?:priority|challenge|focus)|(?:top |current |key |main )?(?:priority|challenge|focus|objective) (?:is|remains?)|(?:we|our team) (?:are|is) (?:focused on|working to|looking to|prioritizing|prioritising|trying to)|(?:we|our team) (?:need|aim|want) to)\b", re.I)
NEGATIVE = re.compile(r"\b(?:no longer|not a priority|not currently|was a priority|used to|previously|resolved|solved|successfully fixed|already addressed|other publishers|other apps|industry-wide|in general|for example|hypothetically|(?:could|might) be a priority)\b", re.I)


def verified_publisher_host(url, identity):
    """Trust only the host of an explicitly store-linked developer website.
    Bookmarked commercial links, shared privacy pages and support-only hosts
    do not authorize attribution to a publisher.
    """
    try:
        parsed=urlsplit(url)
        host=(parsed.hostname or "").removeprefix("www.")
        if parsed.scheme!="https" or not host or parsed.username:
            return False
        for link in identity.get("website_links",[]):
            if link.get("role")!="website":
                continue
            official=urlsplit(link.get("url",""))
            domain=(official.hostname or "").removeprefix("www.")
            if official.scheme=="https" and domain and not official.username and (host==domain or host.endswith("."+domain)):
                return True
    except (ValueError, TypeError):
        pass
    return False


def current_objectives(case, identity):
    """Read current, exact-app evidence only. Avoid portfolio and search snippets.
    Date + exact identity + a present objective phrase are jointly required.
    Multiple meaningful goals may compete; one mention does not diagnose a gap.
    """
    if (not case.get("exact_app") or case.get("context_only") or case.get("cached_historical_case")
            or not case.get("monetization") or case.get("first_party") is not True or case.get("partner_case") is not False
            or not verified_publisher_host(case.get("source",""),identity)
            or case.get("read_mode") not in ("page text", "article extract")
            or case.get("business_report") or case.get("commercial_offer") or case.get("product_doc")):
        return []
    try:
        age=(date.today()-date.fromisoformat(case.get("date",""))).days
    except (ValueError, TypeError):
        return []
    if not 0 <= age <= 180:
        return []
    # The evidence row is exact-app but articles may discuss other products.
    # Require the app name in the same sentence; do not carry pronouns across paragraphs.
    app=identity.get("app","").split(":",1)[0].split("™",1)[0].split("®",1)[0].strip()
    if len(app)<4:
        return []
    name=re.compile(r"(?<!\w)"+re.escape(app)+r"(?!\w)",re.I)
    findings={}
    for sentence in re.split(r"(?<=[.!?])\s+|[\n\r]+",case.get("_text","")):
        if not 20 <= len(sentence) <= 420 or not name.search(sentence) or not PRESENT.search(sentence) or NEGATIVE.search(sentence):
            continue
        # Only app-specific objectives described in advertising context.
        if not re.search(r"\b(?:ads?|advertis(?:ing|er|ers|ement)|ad revenue|moneti[sz]ation)\b",sentence,re.I):
            continue
        for key,pattern,label,action,metric,priority in OBJECTIVES:
            if not re.search(pattern,sentence,re.I):
                continue
            # For revenue-model constraints, a subscription mention is not enough:
            # require protective language as part of the statement.
            if key=="purchase" and not re.search(r"\b(?:protect|preserv|maintain|safeguard|without (?:hurting|affecting|reducing))",sentence,re.I):
                continue
            findings[key]={"family":key,"problem":label,"action":action,"metric":metric,"priority":priority,
                "evidence":"Dated exact-app statement of a current objective; not proof of a current revenue gap.",
                "source":case["source"],"date":case["date"]}
    return list(findings.values())


def strategy_family(angle):
    """Compare dissimilar opportunities on the same commercial question."""
    a=angle.casefold()
    if "quality-controlled auction" in a or a.startswith("recent ad feedback") and any(x in a for x in ("sound","close","suitability")): return "quality"
    if a.startswith("recent ad feedback") and "frequency" in a: return "placement"
    if any(k in a for k in ("latency","performance","render-rate","lightweight","sdk")): return "performance"
    if any(k in a for k in ("floor","price floor")): return "floor"
    if any(k in a for k in ("purchase","membership","free-tier","paid","payer","retention","liveops")): return "purchase"
    if re.search(r"\b(?:regions?|regional(?:ly)?|markets?|geos?|geograph(?:y|ic|ical|ically|ies))\b",a): return "regional"
    if any(k in a for k in ("reward","video","banner","native","placement","format","app-open","gameplay")): return "placement"
    if any(k in a for k in ("report","earnings","business")): return "business"
    if any(k in a for k in ("waterfall","bidding","auction","mediation","demand","fill")): return "auction"
    return "general"


def opportunity_evidence(option):
    """Distinguish verified experiment, model, and test hypothesis internally."""
    if option.get("objective"):
        return "Current stated objective"
    if option.get("cached_historical_case"):
        return "Previously read historical case; not re-read today"
    if option.get("case_exact_app"):
        return "Historical exact-app case"
    if option.get("case_hook"):
        return "Historical portfolio case; app scope to check"
    if option.get("review_hypothesis"):
        return "Recent exact-store ad feedback (hypothesis)"
    if option.get("joint_hypothesis"):
        return "Modeled trend plus independent review evidence"
    if option.get("level") == "qualification":
        return "Qualification needed"
    return "Evidence-informed hypothesis"


# The trade-off describes the *test*, not a diagnosis of the publisher.
TRADEOFF_CHECK = {
    "quality": "Confirm approved supply routes and creative/category restrictions before testing demand; measure complaints and net yield.",
    "performance": "Confirm existing ad load time and show rate before changing integration.",
    "floor": "Check whether floors are limiting fill before changing them.",
    "purchase": "Confirm eligible free users and protect IAP or subscription conversion.",
    "regional": "Confirm country-level eligible traffic and genuinely incremental bids.",
    "placement": "Confirm the placement still runs and preserve frequency, reward and experience.",
    "auction": "Confirm compatible mediation and compare net revenue per eligible request at unchanged ad frequency.",
    "business": "Confirm the publisher-level development applies to this app and its eligible inventory.",
    "general": "Confirm an active ad-supported placement before pitching a test.",
}


# Exact-app historical format comparisons must not disappear just because
# both levers are classified as "placement". Different ad formats have
# different opportunity costs; never create a format solely from a case title.
def documented_format(option, family):
    if family != "placement" or not option.get("case_exact_app"):
        return None
    angle=option.get("angle","").casefold()
    if "rewarded connectivity access" in angle or "rewarded interstitial" in angle:return "rewarded-interstitial"
    groups=(
        ("rewarded", r"\breward(?:ed|s)?\b"),
        ("banner", r"\bbanners?\b"),
        ("native", r"\bnative\b"),
        ("app-open", r"\bapp[- ]open\b"),
        ("interstitial", r"\binterstitials?\b"),
        ("video", r"\b(?:in[- ]stream|outstream|video)\b"),
    )
    # Rewarded video is one format; native-in-banner and compound fullscreen
    # strategies remain broad rather than implying two independent placements.
    matches=[name for name,pat in groups if re.search(pat,angle)]
    if "rewarded" in matches or "native" in matches:
        matches=[x for x in matches if x!="video"]
    return matches[0] if len(matches)==1 else None

FORMAT_VALIDATION={
    "rewarded-interstitial":"Verify the exact rewarded interstitial adapter, OS and demand eligibility; keep reward, timing, frequency and opt-in/skip experience fixed; compare net revenue after reward delivery cost, successful redemption and purchase conversion.",
    "rewarded":"Keep reward amount, eligibility and frequency fixed when testing bid demand; compare completion and reward uptake.",
    "banner":"Keep layout and refresh policy constant; compare net revenue, viewability and render performance.",
    "native":"Keep the content flow and layout constant; compare net revenue, viewability and engagement.",
    "app-open":"Verify app-open adapter, OS and demand eligibility; keep placement timing and cap fixed; compare net per eligible app-open request and time to first core task or connection.",
    "interstitial":"Keep natural breaks and frequency unchanged; compare net yield and retention.",
    "video":"Keep ad-break frequency and content playback intact; compare net yield and completion.",
}


def historical_metric_scope(option,body):
    """Recognize only outcome denominators tied to a known selected action.
    Do not reuse percentages across measures, or treat a share as growth."""
    angle=option.get("angle","")
    text=str(body or "")
    if not option.get("case_exact_app"):return None
    change=r"(?:increas\w+|uplift|grew|boost\w+|doubl\w+|growth)"
    if angle=="Historical app-open auction strategy":
        if re.search(r"app[- ]open (?:ad )?revenue[^.!?]{0,70}"+change+"|"+change+r"[^.!?]{0,70}app[- ]open (?:ad )?revenue",text,re.I):
            return "app-open format revenue"
    if angle=="Historical rewarded connectivity access":
        if re.search(r"(?:overall|total) revenue[^.!?]{0,70}"+change+"|"+change+r"[^.!?]{0,70}(?:overall|total) revenue",text,re.I):
            return "overall revenue"
    if angle in {"Historical adaptive banner rollout","Historical responsive banner geometry"}:
        if re.search(r"banner (?:ad )?(?:revenue|eCPMs?)[^.!?]{0,70}"+change+"|"+change+r"[^.!?]{0,70}banner (?:ad )?(?:revenue|eCPMs?)",text,re.I):
            return "banner-format revenue or eCPM"
    return None


def format_economics_reason(selected, alternative, selected_format, alt_format):
    scopes=(selected.get("historical_metric_scope"),alternative.get("historical_metric_scope"))
    if all(scopes) and scopes[0]!=scopes[1]:
        reason=f"Historical outcomes describe {scopes[0]} versus {scopes[1]}; different denominators prevent a numerical comparison or addition. "
    else:reason=""
    if selected_format=="rewarded-interstitial" and alt_format=="app-open":
        reason+="Start with the documented voluntary service benefit rather than risk delaying connection at launch. App-open is a separate bidder-competition hypothesis if it is still active and current connection latency permits it. Compare both on net revenue per assigned eligible user, after reward costs and without changing ad frequency. "
    elif selected_format=="app-open" and alt_format=="rewarded-interstitial":
        reason+="Start with additional competition on the documented existing loading-screen unit only if it does not delay connection; the reward path is an alternative with a separate service-delivery cost. Compare both on net revenue per assigned eligible user after reward cost at unchanged frequency. "
    return reason

def compare_opportunities(options, selected):
    """Compare distinct testable levers and state what evidence would change the decision.

    Heuristic rank is not a calibrated probability or a revenue estimate. Cases
    may be historical, cached or portfolio-wide; no assumed present-day gap.
    """
    selected_family=selected.get("objective",{}).get("family",strategy_family(selected["angle"]))
    selected_format=documented_format(selected,selected_family)
    seen={selected_family}
    compared_formats={selected_format} if selected_format else set()
    result=[]
    chosen_evidence=opportunity_evidence(selected)
    for item in options:
        family=item.get("objective",{}).get("family",strategy_family(item["angle"]))
        alt_format=documented_format(item,family)
        format_comparison=bool(selected_format and alt_format and family==selected_family
                               and alt_format!=selected_format and alt_format not in compared_formats)
        if item["angle"]==selected["angle"] or (family in seen and not format_comparison):
            continue
        seen.add(family)
        if alt_format: compared_formats.add(alt_format)
        evidence=opportunity_evidence(item)
        if item.get("level")=="qualification":
            reason="This option first needs confirmation of eligible inventory."
        elif selected.get("objective") and not item.get("objective"):
            reason="The selected lever follows a current, dated app-specific priority; this alternative is not an equally current stated objective."
        elif selected.get("objective") and item.get("objective"):
            reason="Both are stated priorities. Start with the selected, more directly testable lever, then compare the other under the same conditions."
        elif selected.get("case_exact_app") and not item.get("case_exact_app"):
            reason="The selected lever has a documented test or action for this exact app; this alternative does not."
        elif selected.get("review_hypothesis") and not item.get("review_hypothesis"):
            reason="The selected test follows recent dated app-specific ad feedback. Verify the current concern and compare net yield with the specific UX safeguard; this alternative lacks equally recent supporting feedback."
        elif selected.get("joint_hypothesis") and not item.get("joint_hypothesis"):
            reason="The selected test addresses two converging signals, rather than relying on this alternative alone. Neither establishes a current revenue gap."
        elif evidence.startswith("Previously read") and not chosen_evidence.startswith("Previously read"):
            reason="This alternative relies on an older read that was not refreshed; verify it before prioritizing."
        elif format_comparison:
            reason="The app has two documented historical format strategies, so this is a distinct test rather than more of the same demand. Confirm both placements remain eligible; the historical outcomes use potentially different denominators and cannot be added or interpreted as comparable uplift. "+format_economics_reason(selected,item,selected_format,alt_format)+FORMAT_VALIDATION[selected_format]+" For the alternative: "+FORMAT_VALIDATION[alt_format]
        elif item.get("case_exact_app") and selected.get("case_exact_app"):
            reason="Both refer to documented historical app evidence; compare the chosen experiment first, without assuming either setup is still live."
        elif selected.get("level")=="qualification":
            reason="First establish the live advertising setup; the alternative is not yet actionable."
        else:
            reason="The selected hypothesis ranks higher for the available evidence and fit, not because its uplift is proven."
        result.append({"angle":item["angle"],"family":family,"evidence":evidence,
            "source":item.get("source"),"reason":reason+" "+TRADEOFF_CHECK.get(family, TRADEOFF_CHECK["general"])})
        if len(result)>=3: break
    return result

# Policy is different from "no detected advertising": require an affirmative
# current rejection plus a non-commercial model or explicit commitment.
NO_ADS=re.compile(r"\b(?:no (?:in[- ]app )?(?:ads|advertising|advertisements)|(?:do|does) not (?:show|display|serve|run|include|contain|carry|accept) (?:any )?(?:ads|advertising|advertisements)|(?:is|are) (?:entirely |completely )?free (?:of|from) (?:ads|advertising)|(?:will |would )?never (?:show|display|serve|run|include|carry|accept) (?:any )?(?:ads|advertising))\b",re.I)
NONCOMMERCIAL=re.compile(r"\b(?:non[- ]?profit|noncommercial|non-commercial|not[- ]for[- ]profit|funded by (?:grants|donations)|supported by (?:grants|donations)|donation[- ]funded|funding from donations|grants and donations)\b",re.I)
COMMITMENT=re.compile(r"\b(?:never (?:show|display|serve|run|include|carry|accept) (?:any )?(?:ads|advertising)|no (?:ads|advertising)[^.!?]{0,35}(?:ever|period)|(?:oppose|reject|refuse|prohibit|ban) (?:all )?(?:ads|advertising)|(?:won't|will not) (?:ever )?(?:show|display|serve|run|include|carry|accept) (?:any )?(?:ads|advertising))\b",re.I)
POLICY_EXCLUSIONS=re.compile(r"\b(?:premium|paid (?:plan|tier|subscription|members?|version)|subscribers?|ad[- ]free (?:option|plan|tier|upgrade)|remove ads|ad removal|formerly|previously|used to|was|were|until now|at launch|in the past|no longer|(?:could|might|consider|plan|hope|want|aim) to|not (?:true|correct)|only (?:for|with)|(?:some|certain) users|trial|no advertising options|no ads (?:are )?(?:described|listed|detected)|(?:other|another) apps?)\b",re.I)

def publisher_no_ads_policy(row, identity):
    """Exact current app policy, not a missing detection, privacy claim or paid tier.
    A store-linked brand descriptor may be shortened only where the suffix
    describes a generic messaging app, and the brand occurs in the policy.
    """
    if not identity or row.get("context_only") or row.get("read_mode") not in {"page text","article extract"}:
        return None
    if row.get("cached_historical_case") or not verified_publisher_host(row.get("source",row.get("url","")),identity):
        return None
    if row.get("date"):
        try:
            age=(date.today()-date.fromisoformat(row["date"])).days
        except (ValueError,TypeError):
            return None
        if not 0<=age<=365:return None
    else:
        # Undated evergreen product pages are acceptable, not archived pages,
        # blog or dated historical articles with omitted publication dates.
        path=urlsplit(row.get("source",row.get("url",""))).path.lower()
        if re.search(r"(?:^|/)(?:archive|archives|blog|posts?|news|press|case-stud(?:y|ies)|20\d{2})(?:/|$)",path):return None
    app=(identity.get("app") or "").split(":",1)[0].split("™",1)[0].split("®",1)[0].strip()
    alias=re.sub(r"\s+(?:private|secure|encrypted|instant)\s+(?:messenger|messaging app|messaging)$","",app,flags=re.I)
    labels=[x for x in dict.fromkeys([app,alias]) if len(x)>=5]
    if not labels:return None
    pattern=re.compile(r"(?<!\w)(?:"+"|".join(re.escape(x) for x in labels)+r")(?!\w)",re.I)
    body=row.get("_text","")
    # Stay local; the named app must occur in the no-ad statement itself or
    # neighboring sentence, and the alternative model in the same short passage.
    sentences=[x.strip() for x in re.split(r"(?<=[.!?])\s+|[\r\n]+",body) if x.strip()]
    for n,sentence in enumerate(sentences):
        if not NO_ADS.search(sentence) or POLICY_EXCLUSIONS.search(sentence) or sentence.strip().endswith("?") or len(sentence)>350:
            continue
        # A no-ad policy for one surface is not a whole-app policy.
        if re.search(r"\b(?:no ads|no advertising|never (?:show|display|serve) (?:any )?ads)\b[^.!?]{0,45}\b(?:in (?:your |the |private |group )?(?:chats?|inbox|messages?|conversations?)|on (?:the |your )?(?:home screen|lock screen|profile|checkout|payment page)|while (?:chatting|calling|editing|playing)|between messages|during calls)\b",sentence,re.I):
            continue
        near=" ".join(sentences[max(0,n-1):n+2])
        if not pattern.search(near) or POLICY_EXCLUSIONS.search(near):continue
        if re.search(r"\b(?:not|never)\s+(?:say|claim|promise|mean)\b|\b(?:claim|rumou?r|myth|question|whether)\b",near,re.I):continue
        context=" ".join(sentences[max(0,n-3):n+4])
        if not (NONCOMMERCIAL.search(context) or COMMITMENT.search(near)):
            continue
        return {"source":row.get("source") or row.get("url"),"policy":"Current publisher statement rejects advertising and describes a non-commercial model or explicit no-ad commitment."}
    return None


def historical_supplier_constraint(identity, title, body):
    """Exact-app trusted partner case, explicitly exclusive ad supply.

    Limit association to one or two adjacent sentences. Do not infer current
    exclusivity, contract expiry, or succession from an old case.
    """
    def norm(s):
        return " ".join(re.findall(r"[a-z0-9]+",str(s or "").casefold()))
    app=norm(identity.get("app"))
    owner=norm(identity.get("publisher"))
    if len(app)<8 or not owner:
        return None
    # A brand-only title is not enough. Refuse misleading variants.
    sentences=re.split(r"(?<=[.!?])\s+|[\n\r]+",str(body or ""))
    claim=r"\b(?:exclusive|sole|only)\s+(?:in[- ]app\s+)?(?:ad|advertising)\s+(?:supplier|provider|partner|network)\b"
    actual=r"\b(?:worked|working|partnered|served|used|using|selected|chosen|chose|relied|signed|entered)\b"
    negative=r"\b(?:not|never|no longer|non[- ]exclusive|plans?|planning|would|could|might|will|considering|proposed|potential)\b"
    for i,s in enumerate(sentences):
        if not re.search(claim,s,re.I) or not re.search(actual,s,re.I) or re.search(negative,s,re.I):
            continue
        near=" ".join(sentences[max(0,i-1):i+1])
        text=norm(near)
        if f" {app} " not in f" {text} " or re.search(r"\b"+re.escape(app)+r" (?:pro|lite|premium|[0-9]+|ii|sequel|remastered)\b",text):
            continue
        if re.search(r"\b(?:another|different|other|separate) (?:app|game|title)\b",near,re.I) or re.search(negative,near,re.I):
            continue
        # Require explicitly historical implementation, rather than a generic
        # exclusivity statement, marketing tagline or opt-out ad policy.
        if not re.search(r"\b(?:during development|previously|earlier|at launch|when (?:the|they|we)|worked|partnered|signed|selected|chose|used|was)\b",near,re.I):
            continue
        owner_short=re.sub(r" (?:ltd|limited|inc|llc|corp|corporation)$","",owner)
        matches=len(owner_short)>=5 and f" {owner_short} " in f" {text} "
        return {"current_listing_publisher_mentioned":bool(matches)}
    return None


def inventory_adjudication(identity, summary, weeks, sdk):
    """Separate current disclosure from modeled and historical signals.

    An absent badge is unknown. An explicit negative provider ad-support flag
    is just a conflicting modeled observation, not evidence of a no-ad policy.
    Give a directly read official positive disclosure precedence; do not use
    contradictory modeled yield/SDK metrics to choose a monetization lever.
    A preview or old case cannot override a current provider disagreement.
    """
    from revenue_model import plan_for_identity
    official=bool(plan_for_identity(identity) or identity.get("website_ads_documented") or
        (identity.get("ads_disclosed") and (identity.get("ad_disclosure_mode") or identity.get("store_read_mode")) not in {"search preview","search preview only"} and not identity.get("availability_unverified")))
    metrics=summary.get("metrics") or {}
    revenue=metrics.get("Estimated monthly ad revenue (USD)")
    model_positive=(type(revenue) in (int,float) and revenue>0 or any(
        type(row.get("Weekly Ad Revenue")) in (int,float) and row["Weekly Ad Revenue"]>0 for row in weeks))
    if summary.get("ad_supported") is not False:
        return {"direct_official_positive":official,"negative_model":False,"conflict":False,"model_positive":model_positive}
    return {"direct_official_positive":official,"negative_model":True,
            "model_positive":model_positive,
            "conflict":bool(official or identity.get("ads_disclosed") or model_positive or any(sdk.values())),
            "reason":("Current official ad disclosure conflicts with a negative modeled ad-support flag. Use the official disclosure for eligibility only; exclude inconsistent ad-yield and SDK-derived opportunities from ranking. Actual active formats and serving need confirmation."
                      if official else "A negative modeled ad-support flag conflicts with other possible ad signals. Without a current direct official ad disclosure, neither those estimates, detected SDKs nor historical campaigns verify live publisher inventory.")}
