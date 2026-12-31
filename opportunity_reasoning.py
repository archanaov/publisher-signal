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
    if any(k in a for k in ("latency","performance","render-rate","lightweight","sdk")): return "performance"
    if any(k in a for k in ("floor","price floor")): return "floor"
    if any(k in a for k in ("purchase","membership","free-tier","paid","payer","retention","liveops")): return "purchase"
    if any(k in a for k in ("regional","market","geo")): return "regional"
    if any(k in a for k in ("reward","video","banner","native","placement","format","app-open","gameplay")): return "placement"
    if any(k in a for k in ("report","earnings","business")): return "business"
    if any(k in a for k in ("waterfall","bidding","auction","mediation","demand","fill")): return "auction"
    return "general"


def compare_opportunities(options, selected):
    """Keep one distinct alternative per strategy and explain why it lost.
    Never count paraphrases or multiple mentions from one source as corroboration.
    """
    seen={selected.get("objective",{}).get("family",strategy_family(selected["angle"]))}
    result=[]
    for item in options:
        family=item.get("objective",{}).get("family",strategy_family(item["angle"]))
        if item["angle"]==selected["angle"] or family in seen:
            continue
        seen.add(family)
        exact=bool(item.get("case_exact_app"))
        reason=("Current exact-app stated objective was more timely than this alternative."
                if selected.get("objective") and not item.get("objective") else
                "Both objectives are current; prefer the more directly testable lever first."
                if selected.get("objective") and item.get("objective") else
                "Alternative has lower evidence relevance or less specific commercial fit; revisit if the selected test is not applicable.")
        result.append({"angle":item["angle"],"family":family,"evidence":"Current stated objective" if item.get("objective") else "Historical exact-app case" if exact else "Evidence-informed hypothesis",
            "source":item.get("source"),"reason":reason})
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
    sentences=re.split(r"(?<=[.!?])\s+|[\r\n]+",body)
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
