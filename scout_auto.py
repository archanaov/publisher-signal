"""Bounded private automatic shortlist pilot for an explicit Scout run.

Only reserves after an operator-triggered successful discovery run. The
shared auxiliary-attempt checkpoint already accepts a JSON object; one
versioned nested key provides a durable attempt/dedup ledger without schema
changes. No POC input, raw provider result, credential or external email is stored.
"""
import os,re,time
from datetime import datetime,timezone
from urllib.parse import urlsplit,urlunsplit,parse_qs,urlencode

import gtm_scout_feed as feed
from scout_outreach import audience,draft_plan,plain,upcoming_appointment,authorization_host,target_matches
STATE="outreach_v1"
MAX_DAILY=2
MAX_RECORDS=1500
DAY=86400
PRIORITY={"New exact app-domain authorization":100,"New publisher-domain authorization":97,"New direct app-ads authorization":97,
          "Official dated monetization appointment":95,
          "Recent official commercial news":90,
          "Observed chart rise":85,
          "Verified recent release":80,"Recent verified release":80,
          "Verified app discovery":75,
          "New relevant opening (first seen)":70,"Current relevant opening (first seen)":65}

def limit():
    """An operator can reduce/disable the cap, never increase it above pilot."""
    text=os.environ.get("SCOUT_AUTO_LIMIT","2")
    return int(text) if text in {"0","1","2"} else 0

def free_ready():
    if os.environ.get("APPGOBLIN_FREE_APPROVED")!="1" or not re.fullmatch(r"[A-Za-z0-9._~-]{12,256}",os.environ.get("APPGOBLIN_API_KEY","")):return False
    # Consult existing process-wide cooldowns without a network request.
    from signal_engine import Search
    from geo_batch import SHARED_GATE
    return not Search().blocked_status and SHARED_GATE.clock()>=SHARED_GATE.block_until

def state(c):
    raw=feed.get(c,"aux_attempts",{}).get(STATE)
    if raw is None:return {"version":1,"records":{},"blocked_until":0}
    if not isinstance(raw,dict) or raw.get("version")!=1 or not isinstance(raw.get("records"),dict) or len(raw["records"])>MAX_RECORDS:
        raise ValueError("Automatic Scout ledger needs review; no automatic research.")
    if type(raw.get("blocked_until")) not in (int,float) or raw["blocked_until"]<0:
        raise ValueError("Automatic Scout cooldown invalid; no automatic research.")
    for key,row in raw["records"].items():
        allowed={"at","status","publisher","bundle","qualification","mau","app","angle","evidence_type","why","capability","sources","draft_reason","subject","body","linkedin","linkedin_note"}
        if (not re.fullmatch(r"[a-f0-9]{64}",key) or not isinstance(row,dict) or not set(row)<=allowed
                or type(row.get("at")) not in (int,float) or not 0<row["at"]<=time.time()+60
                or row.get("status") not in {"reserved","ready","hold","error"}
                or not isinstance(row.get("publisher"),str) or not 0<len(row["publisher"])<=250
                or not exact_id(row.get("bundle"))):
            raise ValueError("Automatic Scout attempt ledger invalid; no automatic research.")
        for field in allowed-{"at","mau","sources"}:
            if field in row and (not isinstance(row[field],str) or len(row[field])>4000):raise ValueError("Invalid automatic text field")
        if row.get("mau") is not None and (type(row["mau"]) not in (int,float) or not 0<=row["mau"]<10**13):raise ValueError("Invalid automatic audience")
        if "sources" in row and (not isinstance(row["sources"],list) or len(row["sources"])>8 or any(safe_source(u)!=u or not u for u in row["sources"])):raise ValueError("Invalid automatic source")
        if row.get("status")=="ready" and not all(row.get(k) for k in ("subject","body","linkedin","qualification")):raise ValueError("Incomplete automatic draft")
    return raw

def save(c,value):
    all_aux=feed.get(c,"aux_attempts",{})
    all_aux[STATE]=value
    feed.put(c,"aux_attempts",all_aux)

def exact_id(value):
    return isinstance(value,str) and bool(re.fullmatch(r"(?:[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+|[0-9]{5,15})",value))

def candidate_bundle(c,x,publisher_key,*,app_rows=None):
    bundle=x.get("bundle")
    if feed.registration_conflict(c,x,app_rows=app_rows):return ""
    if exact_id(bundle):return bundle
    owner=publisher_key(x.get("company",""))
    if not owner:return ""
    # A company signal can be applied automatically only to a unique
    # previously registered exact app of the same publisher. Multiple apps
    # are ambiguous; ask the operator which app instead.
    import gtm_scout_core as core
    domain=authorization_host(x)
    # Missing/expired ad evidence on another known app does not make
    # that app nonexistent or establish the appointment's intended scope.
    # Count all exact registered owner/domain choices before qualifying any.
    matches=[(ident,a) for ident,a in (feed.apps(c) if app_rows is None else app_rows).items()
             if exact_id(ident) and publisher_key(a.get("company",""))==owner
             and target_matches(ident,{"source":a.get("store","")})
             and (not domain or a.get("domain")==domain)]
    if len(matches)!=1:return ""
    ident,a=matches[0]
    return ident if a.get("ad_evidence") and core.recent(a.get("ad_evidence_at","")) else ""

def registered_choices(c,x,publisher_key):
    """Show verified exact store/owner choices for a publisher-level card.
    These are previously registered listings, not proof of current ads or DAU.
    Never select a sibling automatically just because it has the largest audience.
    """
    if x.get("bundle") or feed.registration_conflict(c,x):return {}
    import gtm_scout_core as core
    owner=publisher_key(x.get("company",""))
    domain=authorization_host(x)
    if not owner:return {}
    eligible={}
    for ident,a in feed.apps(c).items():
        if (not exact_id(ident) or publisher_key(a.get("company",""))!=owner
                or not target_matches(ident,{"source":a.get("store","")})
                or (domain and a.get("domain")!=domain)
                or feed.prospect_hold(c,a.get("company",""),ident,a.get("domain",""))):continue
        fresh=bool(a.get("ad_evidence") and core.recent(a.get("ad_evidence_at","")))
        label=f"{plain(a.get('app'),110) or ident} · {ident} · "+("recent registered ad evidence" if fresh else "ad inventory to verify")
        eligible[ident]=(fresh,label)
    return {ident:item[1] for ident,item in sorted(eligible.items(),key=lambda kv:(not kv[1][0],kv[1][1].casefold()))}

def candidate_sort(x):
    return (PRIORITY.get(x.get("kind"),0),x.get("publication_date") or x.get("observed",""),x.get("company",""))

def summary(c,now=None):
    now=time.time() if now is None else now
    v=state(c)
    attempts=sum(row["at"]>now-DAY for row in v["records"].values())
    return {"attempts":attempts,"limit":limit(),"blocked":v["blocked_until"]>now,"records":v["records"]}

def reserve(c,now=None):
    from gtm_scout_tab import lead_id,publisher_key,is_completed
    import gtm_scout_core as core
    now=time.time() if now is None else now
    v=state(c);rows=v["records"]
    if not limit() or v["blocked_until"]>now or len(rows)>=MAX_RECORDS:return None
    if sum(r["at"]>now-DAY for r in rows.values())>=limit():return None
    if any(r["status"]=="reserved" and r["at"]>now-DAY for r in rows.values()):return None
    if c.execute("select count(*) from budget where t>?",(now-DAY,)).fetchone()[0]>=core.GLOBAL_CAP:return None
    used_pub={r["publisher"] for r in rows.values()};used_app={r["bundle"] for r in rows.values()}
    current=list({lead_id(x):x for x in feed.cards(c)+feed.legacy_cards(c)}.values())
    from scout_priority import evaluate
    app_rows=feed.apps(c)
    valid_signals=[y for y in current if not feed.registration_conflict(c,y,app_rows=app_rows)]
    def rank(x):
        bundle=candidate_bundle(c,x,publisher_key,app_rows=app_rows)
        return (evaluate(x,valid_signals,bundle=bundle,app_domain=app_rows.get(bundle,{}).get("domain",""))["score"],candidate_sort(x))
    for x in sorted(current,key=rank,reverse=True):
        key=lead_id(x);pub=publisher_key(x.get("company",""))
        if not pub or pub in used_pub or key in rows or is_completed(c,x):continue
        if not feed.actionable(x) or not feed.fresh_signal(x):continue
        if upcoming_appointment(x) or x.get("effective_month","")>core.now()[:7]:continue
        bundle=candidate_bundle(c,x,publisher_key,app_rows=app_rows)
        if not bundle or bundle in used_app or is_completed(c,dict(x,bundle=bundle)):continue
        rows[key]={"at":now,"status":"reserved","publisher":pub,"bundle":bundle}
        save(c,v)
        return key,dict(x,bundle=bundle)
    return None

def safe_source(url):
    if not isinstance(url,str) or len(url)>800:return ""
    try:
        u=urlsplit(url)
        if u.scheme!="https" or not u.hostname or u.username or u.password:return ""
        # Preserve exact store id only, not arbitrary signed/tracking query data.
        query=urlencode({"id":parse_qs(u.query)["id"][0]}) if u.hostname=="play.google.com" and len(parse_qs(u.query).get("id",[]))==1 else ""
        return urlunsplit((u.scheme,u.netloc,u.path,query,""))
    except ValueError:return ""

def pause_for(brief):
    """Stop subsequent automatic leads on provider access or free quota failure."""
    if brief.get("search_blocked_status") in (401,402,403,429):return True
    errors=list(brief.get("errors") or [])+list((brief.get("appgoblin") or {}).get("errors") or [])
    if (brief.get("appgoblin") or {}).get("status") in {"disabled","invalid_secret"}:return True
    return any(re.search(r"\b(?:401|402|403|429)\b|rate.limit|quota (?:exhaust|exceed)|free quota|too many requests",str(x),re.I) for x in errors)

def outcome(brief,card):
    from gtm_scout_tab import publisher_key
    q=audience(brief,card)
    identity=brief.get("identity") or {}
    if q["exact"] and publisher_key(identity.get("publisher",""))!=publisher_key(card.get("company","")):
        q=dict(q,qualified=False,status="Hold · current store publisher differs from the discovered signal; verify ownership")
    plan=draft_plan(brief,card,q)
    # Only compact evidence-backed fields needed for private rendering,
    # not raw briefs, POC fields, query prompts or provider error content.
    result={"status":"ready" if plan["draft_ready"] else "hold",
            "qualification":plain(q["status"],250),"mau":q["mau"],
            "app":plain(identity.get("app"),150),"angle":plain(plan["angle"],250),
            "evidence_type":plain(plan["evidence_type"],350),"why":plain(plan["reason"],1600),
            "capability":plain(plan["capability"],250),
            "sources":list(dict.fromkeys(s for s in (safe_source(u) for u in plan.get("sources",[])) if s))[:8],
            "draft_reason":plain(plan["draft_reason"],350)}
    if plan["draft_ready"]:
        result.update(subject=plain(plan["subject"],250),body=plan["body"][:4000],
                      linkedin=plain(plan["linkedin"],1000),linkedin_note=plain(plan.get("linkedin_note"),250))
    return result

def complete(c,key,value,blocked=False,now=None):
    now=time.time() if now is None else now
    v=state(c);row=v["records"].get(key)
    if not row or row["status"]!="reserved":raise ValueError("Automatic Scout reservation already finalized")
    row.update(value)
    if blocked:v["blocked_until"]=max(v["blocked_until"],now+DAY)
    save(c,v)

def default_research(bundle):
    from signal_engine import Desk
    from evidence_library import Bookmarks
    book=Bookmarks(os.environ.get("PUBLISHER_SIGNAL_DB","publisher_signal.sqlite"))
    return Desk().research(bundle,recipient_focus="Ad monetization",deep=True,economical=True,reviewed_sources=book.find)

def execute(c,change,*,research=None,ready=None):
    """Explicit operator-run follow-on only. Claim/finish short transactions
    through the shared authority; never keep a lease open while researching.
    Lost reservation writes fail closed; no alternate local ledger."""
    research=research or default_research
    ready=ready or free_ready
    if not ready():return {"finished":0,"status":"free AppGoblin approval/configuration unavailable"}
    finished=0
    for _ in range(limit()):
        if not ready():break
        with change():
            with c:reservation=reserve(c)
        if not reservation:break
        key,card=reservation
        try:
            result=research(card["bundle"])
            value=outcome(result,card)
            blocked=pause_for(result)
        except Exception:
            value={"status":"error","qualification":"Hold · research unavailable; review manually","draft_reason":"No verified result returned."}
            # A provider or processing failure consumes this attempt. Do not
            # start a second lead in an uncertain quota state.
            blocked=True
        with change():
            with c:
                from gtm_scout_tab import is_completed,lead_id
                current_signals=feed.cards(c)+feed.legacy_cards(c)
                source=next((x for x in current_signals if lead_id(x)==key),None)
                if source is None or not feed.actionable(source) or not feed.fresh_signal(source):
                    value={"status":"hold","qualification":"Hold · original opportunity is no longer current",
                           "draft_reason":"The original signal closed, changed, expired or disappeared during research. No outreach draft."}
                elif feed.registration_conflict(c,card):
                    value={"status":"hold","qualification":"Hold · "+feed.registration_conflict(c,card),
                           "draft_reason":"Exact ownership or domain changed during research; no outreach draft."}
                elif is_completed(c,card):
                    value={"status":"hold","qualification":feed.CONTACTED_LABEL if feed.previously_contacted(c,card.get("company",""),card.get("bundle","")) else "Already contacted / on hold · verify owner and timing","draft_reason":"Private relationship hold; no outreach draft."}
                complete(c,key,value,blocked)
        finished+=1
        if blocked:return {"finished":finished,"status":"Provider pause · no further automatic research today"}
    return {"finished":finished,"status":"Automatic shortlist checked within the rolling daily allowance"}

# A draft is a dated research snapshot, not permanent qualification.
MAX_DRAFT_AGE=7*DAY

def matching(records,x,publisher_key,*,resolved_bundle="",now=None,related_signals=(),conflicted_signals=(),authoritative_signals=None):
    pub=publisher_key(x.get("company",""))
    bundle=x.get("bundle") or resolved_bundle
    now=time.time() if now is None else now
    from gtm_scout_tab import lead_id
    for record_key,row in records.items():
        if not pub or row["publisher"]!=pub:continue
        if bundle and row["bundle"]!=bundle:continue
        def hold(reason):
            return {"status":"hold","qualification":"Hold · "+reason,
                    "draft_reason":"Use Research to refresh the exact app and audience. Automatic attempts stay deduplicated."}
        if not exact_id(bundle):
            return hold("select the exact app; earlier publisher research is not app qualification")
        if row["status"]=="ready":
            if authoritative_signals is not None and record_key!="manual":
                original=next((item for item in authoritative_signals if lead_id(item)==record_key),None)
                today=datetime.fromtimestamp(now,timezone.utc).date()
                if original is None:
                    return hold("original research signal is no longer present")
                if not feed.actionable(original) or not feed.fresh_signal(original,today):
                    if original.get("closed_observed"):
                        return hold("original monetization opening is now closed; confirm the current opportunity")
                    if original.get("authorization_superseded_at"):
                        return hold("earlier supply authorization no longer matches a comparable read")
                    return hold("original research signal is no longer current")
                if upcoming_appointment(original,today):
                    return hold("announced appointment has not started; confirm actual start and current role")
            if upcoming_appointment(x,datetime.fromtimestamp(now,timezone.utc).date()):
                return hold("announced appointment has not started; confirm actual start and current role")
            if now-row["at"]>MAX_DRAFT_AGE:
                return hold("prior research is over seven days old")
            # Do not re-use a draft from an invalidated authorization when
            # the active card represents a different signal for the same app.
            for signal in conflicted_signals:
                if lead_id(signal)==record_key:
                    return hold("original signal has conflicting registered ownership or authorization scope")
            # A higher-ranked old card may hide a newer related event under
            # the publisher deduplication UI. Never let that old card keep a
            # ready draft visible merely because it was observed earlier.
            for signal in (x,*related_signals):
                # A closure of the specific signal that justified a draft
                # invalidates it, even if another older event is still active.
                # Unrelated closed job ads are not evidence against the app.
                original=(lead_id(signal)==record_key or signal is x or
                          (record_key=="manual" and all(signal.get(k)==x.get(k) for k in
                           ("kind","source","event","company"))))
                if original and signal.get("closed_observed"):
                    return hold("original monetization opening is now closed; confirm the current opportunity")
                if signal is not x:
                    if publisher_key(signal.get("company",""))!=pub:continue
                    if signal.get("bundle") and signal["bundle"]!=bundle:continue
                    if signal.get("authorization_superseded_at"):
                        try:
                            retired=datetime.fromisoformat(signal["authorization_superseded_at"].replace("Z","+00:00"))
                            if retired.tzinfo is None:retired=retired.replace(tzinfo=timezone.utc)
                            if retired.timestamp()>row["at"]:return hold("earlier supply authorization no longer matches a comparable read")
                        except (ValueError,TypeError,OverflowError,AttributeError):
                            return hold("cannot verify when earlier supply authorization changed")
                    today=datetime.fromtimestamp(now,timezone.utc).date()
                    if not feed.actionable(signal) or not feed.fresh_signal(signal,today):continue
                    if upcoming_appointment(signal,today) or signal.get("effective_month","")>today.isoformat()[:7]:continue
                try:
                    observed=datetime.fromisoformat(signal.get("observed","").replace("Z","+00:00"))
                    if observed.tzinfo is None:observed=observed.replace(tzinfo=timezone.utc)
                    if observed.timestamp()>row["at"]:
                        return hold("new evidence appeared after the previous research")
                except (ValueError,TypeError,OverflowError,AttributeError):
                    return hold("cannot verify when the current evidence was observed")
        return row
    return None
