"""Private, side-effect-free bridge from a Signal brief to a reviewed outreach draft.

Never sends, enriches people, calls providers, or writes POC data to shared storage.
The Signal engine chooses the research angle; this bridge gates audience eligibility,
matches the exact app, and turns the chosen angle into a recipient-specific next step.
"""
import re
from datetime import date
from urllib.parse import urlsplit,parse_qs,unquote

PRIVATE=re.compile(r"\b(?:appgoblin|sensor\s*tower|app\s*magic|similarweb|data\s*ai|apptopia|modeled|modelled|estimated|sdk scan|our research tool)\b",re.I)
EMAIL=re.compile(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+")
def plain(value,limit=200):
    return re.sub(r"[\r\n\t]+"," ",str(value or "")).strip()[:limit]
def norm(value):
    return re.sub(r"[^a-z0-9]","",str(value or "").lower())
def store_id(identity):
    u=urlsplit(identity.get("source") or "")
    if u.scheme!="https":return ""
    if u.hostname=="play.google.com" and u.path=="/store/apps/details":
        return (parse_qs(u.query).get("id") or [""])[0] if len(parse_qs(u.query).get("id",[]))==1 else ""
    if u.hostname=="apps.apple.com":
        m=re.search(r"/id([0-9]{5,15})/?$",u.path)
        if m:return m.group(1)
    return ""
def explicit_target(target):
    """Canonical explicit store identity for manual research; never a company alias."""
    from signal_engine import normalize,PACKAGE,APP_ID
    try:ident=normalize(target)
    except (ValueError,TypeError,AttributeError):return ""
    return ident if PACKAGE.fullmatch(ident) or APP_ID.fullmatch(ident) or (ident.startswith("ios:") and PACKAGE.fullmatch(ident[4:])) else ""

def target_matches(target,identity):
    """Prevent a company-level card and contradictory returned app from qualifying."""
    ident=store_id(identity)
    explicit=explicit_target(target)
    if not explicit:return False
    if explicit.startswith("ios:"):return ident.isdigit() and explicit[4:]==identity.get("bundle_id")
    return explicit==ident

AUTHORIZATION_KINDS={"New exact app-domain authorization","New publisher-domain authorization","New direct app-ads authorization"}

def authorization_host(card):
    """Domain-level seller/app-ads evidence is not portable to another domain."""
    if card.get("kind") not in AUTHORIZATION_KINDS:return ""
    try:
        u=urlsplit(card.get("source") or "")
        if u.scheme!="https" or u.path!="/app-ads.txt" or u.username or u.password or u.port is not None or u.query or u.fragment:return ""
        return u.hostname or ""
    except (ValueError,TypeError,AttributeError):return ""

def scope_matches(card,identity):
    domain=authorization_host(card)
    if not domain:return card.get("kind") not in AUTHORIZATION_KINDS
    return any(urlsplit(x.get("url") or "").scheme=="https"
               and urlsplit(x.get("url") or "").hostname==domain
               and str(x.get("role","")).lower() in {"developer website","website","developer site","developer"}
               for x in identity.get("website_links",[]) if isinstance(x,dict))

def match(card,identity):
    ident=store_id(identity)
    if not ident or not identity.get("app") or not identity.get("publisher") or identity.get("availability_unverified") or not scope_matches(card,identity):return False
    bundle=plain(card.get("bundle"))
    from gtm_scout_feed import publisher_key
    owner=publisher_key(card.get("company"))
    # Scout cards store Android package IDs or numeric iOS IDs. A bare
    # Android-shaped ID matching the iOS bundle name is NOT proof of the
    # same platform inventory. Explicit ios: bundle references can be matched.
    if bundle:return target_matches(bundle,identity) and (not owner or owner==publisher_key(identity.get("publisher")))
    return bool(owner and owner==publisher_key(identity.get("publisher")))
def audience(brief,card,dau=None,dau_confirmed=False,dau_date=None):
    identity=brief.get("identity") or {}
    report=brief.get("appgoblin") or {}
    summary=(report.get("summaries") or {}).get("summary",{})
    exact=match(card,identity)
    ident=store_id(identity)
    ag=urlsplit(report.get("source") or "")
    provider_exact=bool(ident and ag.scheme=="https" and ag.hostname=="appgoblin.info" and unquote(ag.path).rstrip("/")=="/apps/"+ident)
    if not provider_exact or report.get("status") not in {"ok","partial"}:summary={}
    mau=(summary.get("metrics") or {}).get("Estimated monthly active users")
    mau=mau if type(mau) in (int,float) and 0<=mau<10**13 else None
    manual_date=isinstance(dau_date,date) and 0<=(date.today()-dau_date).days<=30
    verified_dau=dau if dau_confirmed and manual_date and type(dau) is int and 0<=dau<10**13 and exact else None
    revenue=(summary.get("metrics") or {}).get("Estimated monthly ad revenue (USD)")
    # Model-implied ad revenue alone cannot override a contradictory provider
    # ad-support flag. A current official ad disclosure is a separate, stronger signal.
    from revenue_model import plan_for_identity
    official_ads=bool((identity.get("ads_disclosed") and identity.get("ad_disclosure_mode") not in {"search preview","search preview only"})
                      or identity.get("website_ads_documented")
                      or (identity.get("store_id")==ident and plan_for_identity(identity)))
    modeled_conflict=(summary.get("ad_supported") is False and type(revenue) in (int,float) and revenue>0)
    ad=bool(official_ads or summary.get("ad_supported") is True
            or (not modeled_conflict and type(revenue) in (int,float) and revenue>0))
    rec=brief.get("recommendation") or {}
    if not scope_matches(card,identity):status="Hold · current store developer website does not match the authorization domain"
    elif not exact:status="Hold · verify exact store identity and publisher match"
    elif rec.get("hold_outreach"):status="Hold · publisher policy against advertising" if rec.get("hold_reason")=="publisher_policy_no_ads" else "Hold · verified publisher outreach exclusion"
    elif summary.get("market_status")=="REMOVED":status="Hold · listing reported removed"
    elif not official_ads and modeled_conflict:status="Hold · contradictory modeled ad-support evidence; verify current inventory"
    elif not ad:status="Hold · verify current ad-supported inventory"
    elif verified_dau is not None and verified_dau>5000:status="Qualified · publisher-confirmed DAU > 5,000"
    elif mau is not None and mau>7000:status="Qualified · estimated MAU > 7,000"
    else:status="Hold · audience threshold not established"
    return {"status":status,"qualified":status.startswith("Qualified"),"dau":verified_dau,"mau":mau,"exact":exact,"ads_supported":ad}
def upcoming_appointment(card, today=None):
    """An announced future or uncertain-month arrival is not a current role."""
    from gtm_scout_feed import appointment_pending
    return appointment_pending(card,today)

def contact_route(title):
    """Only clear role evidence changes the next action, never guesses authority.

    A verified buyer-side/acquisition or internal-service role is a referral
    path, not a reason to pitch a publisher-side demand partnership directly.
    Mixed titles naming ad monetization take precedence over broad role words.
    """
    role=plain(title,120).casefold()
    if not role:return "team"
    if re.search(r"\b(?:ad monetiz\w*|monetiz\w*|ad operations|ad[ -]?ops|publisher[ -]+partnerships?|ad[ -]+yield)\b",role):
        return "direct"
    if re.search(r"\b(?:user acquisition|performance marketing|paid media|media buy\w*|talent acquisition|recruit\w*|human resources|customer support|customer success|people operations|accountant|payroll|legal counsel)\b",role):
        return "referral"
    return "direct"

def recipient_focus(title):
    title=plain(title).lower()
    if contact_route(title)=="referral":return "Ad monetization"
    if re.search(r"engineer|developer|cto|technical|product",title):return "Product / engineering"
    if re.search(r"monetiz|ad.?ops|programmatic|yield|ad tech|advertising",title):return "Ad monetization"
    if re.search(r"founder|ceo|growth|partnership|business|commercial|revenue|sales|marketing",title):return "Business / partnerships"
    return "Ad monetization"
def role_measure(title,angle,decision=None):
    f=recipient_focus(title)
    angle=angle.lower()
    # The ranker already chose a test and its commercial measure. Preserve
    # that rather than introducing an unrelated generic market/format ask.
    validation=plain((decision or {}).get("validation"),450)
    candidate=re.split(r"\s+Run the comparison\b",validation,maxsplit=1)[0].rstrip(". ")
    # Do not export private source labels, URL text, unverifiable estimates,
    # or a qualification instruction from an incomplete decision.
    if (candidate and len(candidate)<=270 and not PRIVATE.search(candidate)
            and not re.search(r"https?://|@|\b(?:confirm|verify) current ad formats\b",candidate,re.I)
            and re.match(r"^(?:(?:Compare|Measure|Track|Test|First confirm)\b|Confirm current mediation;)",candidate,re.I)):
        phrase=candidate[0].lower()+candidate[1:]
        if f=="Product / engineering":
            tail="" if re.search(r"load time|latency|stability|crash|ANR",phrase,re.I) else ", with load time and stability as guardrails"
            return "We could "+phrase+tail+"."
        if f=="Business / partnerships":
            return "We could start with a small test: "+phrase+"."
        return "We could "+phrase+"."
    if re.search(r"purchase|membership|non.payer|subscription|paid ad|hybrid",angle):
        return "On a call, we can look at ad yield alongside purchase conversion or paid-plan retention."
    if f=="Product / engineering":
        return "On a call, we can review which existing placements are eligible, with load time and app stability as guardrails."
    if re.search(r"regional|finance|advertiser vertical",angle) or f=="Business / partnerships":
        return "On a call, we can compare advertiser categories and markets where your existing inventory could attract additional spend."
    if re.search(r"video|reward|interstitial",angle):
        return "On a call, we can review yield per eligible ad opportunity without increasing ad frequency."
    return "On a call, we can compare net revenue per eligible request and fill on the current setup."
def strip_cta(text):
    # The engine's CTA is usually the final sentence. Preserve its first
    # opportunity question, not just a generic company introduction.
    return re.sub(r"\s+(?:Would you be open|Open to|Worth a|Could we|Would a|Are you open|Happy to compare|Can we|Would it be worth a)[^?]*\?\s*$","",text,flags=re.I).strip()
def draft_plan(brief,card,qualification,name="",title="",email="",poc_verified=False):
    identity=brief.get("identity") or {}
    rec=brief.get("recommendation") or {}
    usp=rec.get("selected_usp") or {}
    angle=plain(rec.get("angle"))
    reason=plain(rec.get("why"),1800)
    sources=list(dict.fromkeys(rec.get("sources") or ([rec["source"]] if rec.get("source") else [])))
    evidence=[x for x in brief.get("evidence",[]) if not x.get("context_only") and x.get("read_mode") in {"page text","article extract"}]
    selected_public=[x for x in evidence if (x.get("source") or x.get("url")) in sources]
    if rec.get("objective") and (rec.get("decision") or {}).get("evidence_strength")=="Current dated exact-app objective":
        evidence_type="Documented current app-specific advertising objective; actual unmet need still needs confirmation."
    elif any(x.get("business_signal") in {"advertising_pressure","programmatic_pressure"} for x in selected_public):
        evidence_type="Documented advertising pressure in the issuer's report; app-level causes or current performance are not established."
    elif any(x.get("business_signal") for x in selected_public):
        evidence_type="Documented business priority or financial signal; app-level performance is not established."
    elif any(x.get("news_signal") for x in selected_public):
        evidence_type="Documented publisher or app development; current inventory and pain point need confirmation."
    elif any(x.get("monetization") for x in selected_public) and (rec.get("case_exact_app") or any(x.get("exact_app") for x in selected_public)):
        evidence_type="Documented historical monetization work; today's problem and setup still need confirmation."
    elif "performance" in angle.lower() and identity.get("review_keywords"):
        evidence_type="Store review text reports performance symptoms; the cause, prevalence and relation to ad SDKs are unverified."
    elif rec.get("modeled_trend") or any("appgoblin.info" in str(s) for s in sources):
        evidence_type="Modeled signal / hypothesis; validate performance against publisher analytics."
    else:
        evidence_type="Public product or company evidence supports an opportunity hypothesis; no current pain is diagnosed."
    alternatives=[{"angle":plain(x.get("angle")),"why":plain(x.get("why"),1000),"score":x.get("score"),"source":x.get("source")} for x in rec.get("alternatives",[])[:3]]
    result={"angle":angle,"reason":reason,"evidence_type":evidence_type,"sources":sources,
            "capability":plain(usp.get("key")),"capability_reason":plain(usp.get("why"),1000),
            "alternatives":alternatives,"draft_ready":False,"draft_reason":qualification["status"]}
    if rec.get("hold_outreach"):
        result["draft_reason"]="Hold · verified publisher outreach exclusion"
        return result
    if not qualification["qualified"]:return result
    if upcoming_appointment(card):
        result["draft_reason"]="Hold · announced monetization appointment has not started or the start date is uncertain. Confirm actual start and current role before outreach."
        return result
    if not rec or rec.get("level")=="qualification" or usp.get("key")=="qualify":
        result["draft_reason"]="No sufficiently verified app-specific monetization opener."
        return result
    opener=plain(rec.get("opener") or brief.get("pitch"),2500)
    linkedin=plain(rec.get("linkedin_opener"),1000)
    # Do not rewrite an unsafe provider-derived factual assertion by simply
    # removing the tool name. Hold for review instead.
    if not opener or not linkedin or PRIVATE.search(opener+" "+linkedin):
        result["draft_reason"]="Review needed: no publication-safe opener."
        return result
    if len(linkedin)>300:
        # Shorten the CTA, never truncate an evidence statement mid-sentence.
        linkedin=strip_cta(linkedin)+" Open to a quick call?"
    linkedin_note=""
    if len(linkedin)>300:
        linkedin_note="This evidence-specific LinkedIn message exceeds 300 characters. Shorten it before using as a connection note; it is suitable for an existing connection."
    app=plain(identity.get("app"),110)
    if not app or not re.search(r"\b(?:ad|ads|advertis\w*|monetiz\w*|demand|yield|revenue|mediation)\b",opener,re.I):
        result["draft_reason"]="Review needed: outreach is not ad monetization-specific."
        return result
    # POC is explicitly user-confirmed and never inferred from unrelated data.
    first=plain(name,80).split(" ")[0] if poc_verified and plain(name,80) else ""
    email=plain(email,180) if poc_verified else ""
    email=email if EMAIL.fullmatch(email) else ""
    title=plain(title,120) if poc_verified else ""
    route=contact_route(title)
    if route=="referral":
        # A named POC's unrelated role is an explicit handoff/referral clue.
        # Preserve the researched opportunity internally, not an unsupported
        # assumption about this person's role or the app's performance.
        greeting="Hi "+(first or "Team")
        referral=f"Who would be the best person to speak with about ad monetization partnerships for {app}?"
        linkedin_ref=(greeting+", " if first else "")+referral
        result.update(draft_ready=True,draft_reason="Verified role suggests a referral first; share the researched proposal with the appropriate owner.",
            contact_route="referral",recipient=email,subject=f"Ad monetization contact for {app}",
            body=f"{greeting},\n\n{referral} At TapMind, we work alongside existing monetization partners to explore incremental ad revenue.\n\nThanks,\nArchana",
            linkedin=linkedin_ref,linkedin_note="",recipient_focus="Ad monetization")
        return result
    measure=role_measure(title,angle,rec.get("decision"))
    body=strip_cta(opener)
    # Preserve the engine's best-fit capability in the longer draft where
    # the selected opener has not already mentioned TapMind.
    line=plain(usp.get("line"),350)
    if line and not PRIVATE.search(line) and "tapmind" not in body.lower():
        body+=" "+line
    subject=f"Ad monetization opportunity for {app}"
    result.update(draft_ready=True,draft_reason="Draft uses the chosen angle, not a promise of performance.",contact_route=route,
       recipient=email,subject=subject,body=f"Hi {first or 'Team'},\n\n{body}\n\n{measure} Would you be open to a 15-minute discussion?\n\nBest regards,\nArchana\nTapMind",
       linkedin=linkedin,linkedin_note=linkedin_note,recipient_focus=recipient_focus(title))
    return result
