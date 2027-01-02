"""Bounded, private daily opportunity monitor. Public declarations are not live demand."""
import hashlib,json,re,time,io,ijson,http.client
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qs
from domain_library import SOURCES,ascii_host
import gtm_scout_core as core

# Endpoint host is deliberately separate from the selling system domain.
# These known public directory endpoints are review candidates, not proof
# of permission or the correct canonical ad-system domain.
DOCUMENTED={
    "Google":("google.com",SOURCES["Google"],"https://support.google.com/authorizedbuyers/answer/9895942"),
    "Index Exchange":("indexexchange.com","https://indexexchange.com/sellers.json","https://www.indexexchange.com/index-explains/protect-programmatic-campaigns-mfa-fraud/"),
    "InMobi":("inmobi.com","https://www.inmobi.com/sellers.json","https://support.inmobi.com/monetize/a./supply-chain-transparency"),
    "PubMatic":("pubmatic.com","https://pubmatic.com/sellers.json","https://pubmatic.com/blog/new-ad-quality-initiatives-cleaner-marketplace-supply-chain-object/"),
}
SECONDARY={
    "Digital Turbine / Fyber":("fyber.com","https://www.digitalturbine.com/sellers.json"),
    "BIGO":("bigo.sg","https://bigo.sg/sellers.json"),
    "BidMachine":("bidmachine.io","https://bidmachine.io/sellers.json"),
    "Mintegral":("mintegral.com","https://mintegral.com/sellers.json"),
    "Pangle":("pangleglobal.com","https://www.pangleglobal.com/sellers.json"),
}
CANDIDATES={
    "AppLovin":"applovin.com","Unity":"unity.com","ironSource":"ironsrc.com",
    "Verve":"verve.com","PubNative":"pubnative.net","Magnite":"rubiconproject.com",
    "Liftoff / Vungle":"vungle.com","Chartboost":"chartboost.com","Start.io":"start.io",
    "Smaato":"smaato.com","MobileFuse":"mobilefuse.com","OpenX":"openx.com",
    "Datawrkz":"datawrkz.com","Xapads":"xapads.com",
}
STARTER=[{"label":label,"url":url,"system":system,"approved":False,"status":"Deferred large feed; documented endpoint" if label=="Google" else "Documented endpoint, runtime preflight pending","documentation":doc} for label,(system,url,doc) in DOCUMENTED.items()]
STARTER.extend({"label":label,"url":url,"system":system,"approved":False,"status":"Secondary candidate, namespace/endpoint review pending"} for label,(system,url) in SECONDARY.items())
STARTER.extend({"label":label,"url":"https://"+("www." if system=="start.io" else "")+system+"/sellers.json","system":system,"approved":False,"status":"Candidate only, official endpoint and namespace unverified"} for label,system in CANDIDATES.items())
MAX_FEEDS=30
MAX_ROWS=30000
MAX_TOTAL=300000
FEED_BYTES=32_000_000
DAY=86400
ROLE_RE=re.compile(r"\b(?:ad[ -]?(?:ops|operations)|moneti[sz]ation|programmatic|yield management|ad mediation|header bidding|ad[ -]?tech|advertising technology|advanced advertising)\b",re.I)

AD_ROLE_RE=re.compile(r"\b(?:ad[ -]?(?:ops|operations|moneti[sz]ation|mediation|tech|sales|revenue|yield)|advertising[ -]+(?:moneti[sz]ation|operations|technology|sales|revenue)|programmatic|yield management|header bidding|advanced advertising)\b",re.I)

# Hiring must concern publisher ad monetization. Buyer-side acquisition,
# recruitment and ad-tech recruiting titles are not publisher prospects.
BUYER_ROLE_RE=re.compile(r"\b(?:media buy(?:er|ing)|programmatic buy(?:er|ing)|programmatic trader|demand[ -]side|paid (?:media|search|social|acquisition)|user acquisition|talent acquisition|recruit(?:er|ing|ment)|human resources)\b",re.I)
def publisher_ad_role(title):
    return bool(AD_ROLE_RE.search(str(title or "")) and not BUYER_ROLE_RE.search(str(title or "")))

JOB_OPENINGS={"Current relevant opening (first seen)","New relevant opening (first seen)"}
GREENHOUSE_JOB_HOSTS={"boards.greenhouse.io","job-boards.greenhouse.io","job-boards.eu.greenhouse.io","boards.eu.greenhouse.io"}
LEVER_JOB_HOSTS={"global":"jobs.lever.co","eu":"jobs.eu.lever.co"}
LEVER_API_HOSTS={"global":"api.lever.co","eu":"api.eu.lever.co"}
LEVER_PAGE_SIZE=100
LEVER_MAX_PAGES=3

def valid_job_id(provider,ident):
    if not isinstance(ident,str):return False
    pattern=r"[1-9][0-9]*" if provider=="greenhouse" else r"[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}"
    return provider in {"greenhouse","lever"} and bool(re.fullmatch(pattern,ident))

def exact_job_url(provider,region,token,ident,url):
    if not valid_job_id(provider,ident):return False
    try:u=urlsplit(public_url(url))
    except (TypeError,ValueError):return False
    if provider=="greenhouse":
        return u.hostname in GREENHOUSE_JOB_HOSTS and bool(re.fullmatch(r"/"+re.escape(token)+r"/jobs/"+re.escape(ident)+r"/?",u.path))
    return u.hostname==LEVER_JOB_HOSTS.get(region) and bool(re.fullmatch(r"/"+re.escape(token)+r"/"+re.escape(ident)+r"/?",u.path))

def read_lever_board(net,token,region):
    """Read only published postings via the documented public GET list.
    https://github.com/lever/postings-api#get-a-list-of-job-postings
    There is no documented publication/update date for these records.
    A final short page is required before comparing a bounded snapshot."""
    h=LEVER_API_HOSTS[region]
    if isinstance(net,core.Net):net.approved_hosts.add(h)
    rows=[];seen=set()
    for page in range(LEVER_MAX_PAGES):
        url=f"https://{h}/v0/postings/{token}?mode=json&skip={page*LEVER_PAGE_SIZE}&limit={LEVER_PAGE_SIZE}"
        data=json.loads(net.get(url))
        if not isinstance(data,list) or len(data)>LEVER_PAGE_SIZE:raise ValueError("Invalid published Lever listing")
        for j in data:
            if (not isinstance(j,dict) or not valid_job_id("lever",j.get("id")) or not isinstance(j.get("text"),str)
                    or not j["text"] or not isinstance(j.get("hostedUrl"),str)):
                raise ValueError("Incomplete Lever listing row; baseline retained")
            ident=j["id"]
            if ident in seen:raise ValueError("Duplicate paginated job ID; baseline retained")
            seen.add(ident)
            # Only exact hosted posting URLs; no application page, no
            # applicant data, no descriptions persisted or required.
            if not exact_job_url("lever",region,token,ident,j["hostedUrl"]):raise ValueError("Lever posting scope mismatch; baseline retained")
            rows.append({"id":ident,"title":j["text"],"absolute_url":j["hostedUrl"],"updated_at":""})
        if len(data)<LEVER_PAGE_SIZE:return rows
    raise ValueError("Lever board exceeds three complete pages; baseline retained")


def stamp(t=None):return datetime.fromtimestamp(time.time() if t is None else t,timezone.utc).isoformat(timespec="seconds")
def valid_domain(d):
    return isinstance(d,str) and ascii_host(d)==d and core.host("https://"+d)==d
def public_url(url, path=None):
    u=urlsplit(url)
    if u.scheme!="https" or not u.hostname or not valid_domain(u.hostname) or u.username or u.password or u.port is not None or u.fragment or (path and not u.path.endswith(path)):
        raise ValueError("Use exact public HTTPS source URL")
    return url
def ident_key(system,seller_id):
    return hashlib.sha256((system+"\0"+seller_id).encode()).hexdigest()
def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS scout_state(k text primary key,data text)")
def get(c,k,default):
    r=c.execute("select data from scout_state where k=?",(k,)).fetchone()
    return json.loads(r[0]) if r else default
def put(c,k,v):
    c.execute("insert or replace into scout_state values(?,?)",(k,json.dumps(v,separators=(",",":"),ensure_ascii=True)))
def feed_id(w):
    return hashlib.sha256((w["system"]+"\0"+w["url"]).encode()).hexdigest()[:24]
def watches(c):
    return get(c,"watches",STARTER)
def save_watches(c,rows):
    if len(rows)>MAX_FEEDS:raise ValueError("30 monitored endpoints maximum")
    result=[];seen=set();systems=set()
    for w in rows:
        label=str(w["label"]).strip();url=public_url(str(w["url"]).strip(),"/sellers.json")
        system=str(w.get("system","")).strip().lower();approved=w.get("approved") is True
        if not label or len(label)>100 or urlsplit(url).query or (system and not valid_domain(system)) or (approved and not system):raise ValueError("Supply reviewed ad-system domain and exact feed URL")
        if url in seen or (system and system in systems):raise ValueError("Duplicate endpoint or ad-system domain")
        seen.add(url);systems.add(system)
        result.append(dict(label=label,url=url,system=system,approved=approved,status=str(w.get("status","Operator reviewed source" if approved else "Pending review"))[:150],documentation=str(w.get("documentation",""))[:500]))
    put(c,"watches",result)
def parse_sellers(body,system):
    """Require complete parse and reject conflicting IDs; retain no raw seller ID/name."""
    # ijson iterates completed records rather than allocating the full decoded list.
    stream=io.BytesIO(body.encode("utf-8") if isinstance(body,str) else body)
    rows={};seen={};excluded=set()
    # A sellers object named item, repeated sellers arrays, and truncated JSON
    # must not produce comparable snapshots. Validate top-level array exactly once.
    events=ijson.parse(stream)
    if next(events,None)!=("","start_map",None):raise ValueError("Invalid feed root")
    declared=0
    for prefix,event,value in events:
        if prefix=="" and event=="map_key" and value=="sellers":declared+=1
        if prefix=="sellers" and event not in ("start_array","end_array"):raise ValueError("Invalid sellers array")
    if declared!=1:raise ValueError("Expected exactly one sellers array")
    stream.seek(0)
    try:records=ijson.items(stream,"sellers.item")
    except (ValueError,ijson.JSONError) as e:raise ValueError("Invalid JSON feed") from e
    for record in records:
        if not isinstance(record,dict):raise ValueError("Invalid seller row")
        sid=record.get("seller_id");typ=record.get("seller_type")
        # Some official files (notably Pangle) encode decimal account IDs
        # as JSON integers. Match exact decimal text, never coerce strings,
        # booleans, fractional/exponential numbers, or negative IDs.
        if type(sid) is int and 0<=sid<10**250:sid=str(sid)
        if not isinstance(sid,str) or not re.fullmatch(r"[!-~]{1,250}",sid) or typ not in ("PUBLISHER","INTERMEDIARY","BOTH"):raise ValueError("Invalid seller row")
        confidential=record.get("is_confidential",0)
        if confidential not in (0,1,False,True,"0","1"):raise ValueError("Invalid confidentiality flag")
        private=confidential in (1,True,"1")
        d=record.get("domain","")
        # Confidential records are never stored or announced; BOTH is ambiguous.
        if not isinstance(d,str):raise ValueError("Invalid seller domain")
        d=ascii_host(d) if d else ""
        key=ident_key(system,sid)
        value=(typ,private,d if not private else "")
        if key in seen and seen[key]!=value:raise ValueError("Conflicting duplicate seller identifier")
        seen[key]=value
        if len(seen)>MAX_TOTAL:raise ValueError("Feed exceeds bounded total row cap")
        if typ!="PUBLISHER" or private or not d:
            excluded.add(key);continue
        try:
            if not valid_domain(d):excluded.add(key);continue
        except ValueError:excluded.add(key);continue
        rows[key]=d
        if len(rows)>MAX_ROWS:raise ValueError("Feed exceeds bounded eligible row cap; no comparison")
    if not rows:raise ValueError("No comparable public publisher sellers; no comparison")
    return rows,len(seen),excluded
MAX_ABSENT_HISTORY=3000

def compare(previous,current,count,excluded=()):
    if previous is None:return {"added":[],"removed":[],"changed":[],"returning":[],"pending":{},"absent":{},"ineligible_history":[]}
    old=previous["rows"]
    if count<previous["count"]*.70 or len(current)<len(old)*.70:raise ValueError("Large unexpected contraction; preserve prior baseline")
    pending={k:d for k,d in previous.get("pending",{}).items() if k not in excluded}
    # Keep only opaque hashes of formerly PUBLIC IDs whose later declaration
    # is ineligible. Never retain a private-only ID/domain/name. Reappearance
    # after confidentiality, intermediary or malformed-domain transitions
    # is not an onboarding or a trustworthy new-domain comparison.
    ineligible_history=set(previous.get("ineligible_history",[]))
    ineligible_history.update(set(excluded)&(set(old)|set(previous.get("pending",{}))|set(previous.get("absent",{}))))
    if len(ineligible_history)>MAX_ABSENT_HISTORY:raise ValueError("Former-public ineligible seller history exceeds cap; preserve prior baseline")
    absent={k:d for k,d in previous.get("absent",{}).items() if k not in excluded}
    added=[];removed=[];changed=[];returning=[]
    for key,d in current.items():
        if key in ineligible_history:
            ineligible_history.remove(key);returning.append((key,d))
        elif key in pending:
            prior_domain=pending.pop(key)
            if prior_domain!=d:changed.append((key,d))
        elif key in absent:
            prior_domain=absent.pop(key)
            (returning if prior_domain==d else changed).append((key,d))
        elif key not in old:added.append((key,d))
        elif old[key]!=d:changed.append((key,d))
    for key,d in old.items():
        if key not in current and key not in excluded:pending[key]=d
    for key,d in previous.get("pending",{}).items():
        if key not in current and key not in excluded:
            pending.pop(key,None);removed.append((key,d));absent[key]=d
    if len(absent)>MAX_ABSENT_HISTORY:raise ValueError("Former-public seller history exceeds cap; preserve prior baseline")
    return dict(added=added,removed=removed,changed=changed,returning=returning,pending=pending,absent=absent,ineligible_history=sorted(ineligible_history))
def make_card(kind,label,entity,source,observed,**kwargs):
    # Key includes actual source+event identity, not date for repeat sightings.
    card={"kind":kind,"label":label,"company":entity,"source":source,"observed":observed,
          "app":"","bundle":"","role":"Ad monetization / programmatic","person":"","qualification":"Needs evidence",**kwargs}
    return card
def cards(c):return get(c,"cards",[])
AUTHORIZATION_KINDS={"New exact app-domain authorization","New publisher-domain authorization","New direct app-ads authorization"}

def retire_authorizations(c,source,rows,observed,*,seller=False):
    """A valid comparable read can supersede an earlier prospecting clue.
    Preserve the historical event and never re-present a return as new.
    Failed reads must never call this helper."""
    old=cards(c);dirty=False
    for x in old:
        if x.get("kind") not in AUTHORIZATION_KINDS or x.get("authorization_superseded_at"):continue
        key=x.get("event")
        if not key or x.get("observed","")>=observed:continue
        if seller:
            if x.get("seller_source")!=source:continue
            expected=urlsplit(x.get("source","")).hostname
            if rows.get(key)==expected:continue
            reason="Seller declaration no longer matches the original developer domain in a comparable read."
        else:
            if x.get("source")!=source:continue
            value=rows.get(key)
            if value and value[1]==x.get("relationship"):continue
            reason="Account or relationship no longer matches the original app-ads.txt authorization in a comparable read."
        x.update(authorization_superseded_at=observed,authorization_superseded_reason=reason)
        dirty=True
    if dirty:put(c,"cards",old)

def appointment_identity(x):
    """Same named sell-side role at the same reviewed publisher source.

    A reposted press release can carry a new URL/date, but is not a new
    appointment. Keep the original card (and its lead ID / completion state).
    Different publishers, source hosts, people or materially different roles
    remain separate. Reappointment to the same role needs manual review.
    """
    if x.get("kind")!="Official dated monetization appointment":return None
    host=urlsplit(x.get("source","")).hostname
    owner=publisher_key(x.get("company",""))
    person=" ".join(re.findall(r"\w+",x.get("person","").casefold()))
    role=x.get("role","").casefold()
    role=re.sub(r"\b(?:ad[ -]?ops|ad(?:vertising)? operations)\b","ad operations",role)
    role=re.sub(r"\bmonetisation\b","monetization",role)
    role=re.sub(r"\b(?:vp|vice president)\b","vice president",role)
    role=" ".join(re.findall(r"\w+",role))
    if host and owner and person and role:return (host,owner,person,role)
    return None

def append_cards(c,new):
    def identity(x):
        kind="job opening" if x["kind"] in JOB_OPENINGS else x["kind"]
        # A reassigned board token cannot merge unrelated publishers.
        return (kind,x["source"],x.get("event",""),x.get("bundle",""),publisher_key(x.get("company")) if kind=="job opening" else "")
    old=cards(c);keys={identity(x):x for x in old}
    appointments={appointment_identity(x) for x in old}
    appointments.discard(None)
    for x in new:
        k=identity(x)
        a=appointment_identity(x)
        if k not in keys:
            if a and a in appointments:continue
            old.append(x);keys[k]=x
            if a:appointments.add(a)
        elif x["kind"] in AUTHORIZATION_KINDS:
            # Supersession is permanent for this original authorization event.
            # A newer trusted runner export must retire that same event in the
            # dashboard too; an old packet cannot revive it.
            # Seller-lane corroboration of the same direct authorization
            # must survive trusted checkpoint imports without changing its ID.
            dest=keys[k]
            if (x["kind"]=="New direct app-ads authorization" and x.get("seller_source")
                    and not dest.get("seller_source")
                    and x.get("relationship")==dest.get("relationship")):
                for field in ("seller_source","seller_change_origin","authorization_checked_at"):
                    if x.get(field):dest[field]=x[field]
            retired=x.get("authorization_superseded_at")
            prior=keys[k].get("authorization_superseded_at","")
            if retired and retired>prior:
                keys[k]["authorization_superseded_at"]=retired
                keys[k]["authorization_superseded_reason"]=x.get("authorization_superseded_reason","Comparable authorization changed.")
        elif x["kind"] in JOB_OPENINGS:
            # Reopen only after a newer valid board check. Legacy packets
            # may carry a closure but cannot undo a dated newer observation.
            prior=keys[k]
            checked=x.get("board_checked_at","")
            if checked and checked>prior.get("board_checked_at",""):
                for field in ("board_checked_at","source_updated_at","role"):
                    if x.get(field):prior[field]=x[field]
                if x.get("closed_observed"):prior["closed_observed"]=x["closed_observed"]
                else:prior.pop("closed_observed",None)
            elif not prior.get("board_checked_at") and x.get("closed_observed","")>prior.get("closed_observed",""):
                prior["closed_observed"]=x["closed_observed"]
    put(c,"cards",old[-1500:])
def apps(c):
    return get(c,"apps",{})
def publisher_key(name):
    n=re.sub(r"\b(?:inc|llc|ltd|limited|gmbh|corp|corporation|co)\b","",str(name or "").lower())
    return " ".join(re.findall(r"\w+",n))

CONTACTED_KEY="previously_contacted_v1"
CONTACTED_LABEL="Previously contacted; verify owner/history"

def registration_conflict(c,card,*,app_rows=None):
    """Current exact registered identity can invalidate earlier evidence.

    A changed store owner or developer domain is not proof that a historical
    signal transferred to the new owner. Missing registration is not conflict.
    """
    ident=card.get("bundle","")
    registrations=apps(c) if app_rows is None else app_rows
    known=registrations.get(ident,{}) if ident else {}
    owner=publisher_key(card.get("company",""))
    registered=publisher_key(known.get("company",""))
    if owner and registered and owner!=registered:
        return "Registered store publisher differs from the original signal; verify ownership."
    if card.get("kind") in AUTHORIZATION_KINDS:
        source_domain=urlsplit(card.get("source","")).hostname
        domain=known.get("domain","")
        if source_domain and domain and source_domain!=domain:
            return "Registered developer website differs from the original authorization domain."
        # A domain-only card can lose its original owner after a store
        # registration changes. A shared domain does not by itself prove
        # ownership changes; exact app qualification still requires that
        # the refreshed listing and source agree.
        domain_owners={publisher_key(a.get("company","")) for a in registrations.values()
                       if source_domain and a.get("domain")==source_domain}
        if not ident and domain_owners and owner and owner not in domain_owners:
            return "Registered developer domain no longer matches the original publisher; verify authorization scope."
    return ""

def contacted(c):
    rows=get(c,"aux_attempts",{}).get(CONTACTED_KEY,[])
    # Fail closed on damaged state: do not produce new outreach.
    if not isinstance(rows,list) or len(rows)>5000 or any(
            not isinstance(x,dict) or set(x)!={"owner","bundle"} or
            any(not isinstance(v,str) or len(v)>250 for v in x.values()) or
            not (x["owner"] or x["bundle"]) for x in rows):
        raise ValueError("Invalid previous contact history; review private checkpoint.")
    return rows

def set_contacted(c,company="",bundle="",remove=None):
    aux=get(c,"aux_attempts",{})
    rows=contacted(c)
    if remove is not None:
        if remove not in rows:raise ValueError("Contact history changed; review again.")
        rows=[x for x in rows if x!=remove]
    else:
        if any(v in company for v in ("@","://","/")):raise ValueError("Use publisher name, not contact details.")
        owner=publisher_key(company)
        if bundle and not re.fullmatch(r"(?:[0-9]{5,15}|[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)",bundle):
            raise ValueError("Use exact store app ID.")
        if len(owner)>250 or not (owner or bundle):raise ValueError("Use publisher or exact app ID.")
        row={"owner":owner,"bundle":bundle}
        if row not in rows:
            if len(rows)>=5000:raise ValueError("Contact history limit.")
            rows=rows+[row]
    aux[CONTACTED_KEY]=rows
    put(c,"aux_attempts",aux)

def import_contacted_ids(c,raw):
    """Append operator-reviewed IDs atomically; never infer an owner, fetch, or create a lead."""
    if not isinstance(raw,str) or len(raw)>250_000:raise ValueError("Previous-contact list too large.")
    # Accept a copied single spreadsheet column (optionally with an app_id header).
    values=[v.strip() for v in raw.lstrip("\ufeff").splitlines() if v.strip()]
    if values and values[0].casefold()=="app_id":values=values[1:]
    if not 1<=len(values)<=5000:raise ValueError("Paste 1–5000 exact app IDs.")
    if any(len(v)>250 or not re.fullmatch(r"(?:[0-9]{5,15}|[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)",v) for v in values):
        raise ValueError("Invalid app ID; paste only reviewed Android package or numeric iOS IDs.")
    rows=contacted(c)
    known={x["bundle"] for x in rows if x["bundle"]}
    new=[]
    for ident in values:
        if ident not in known:
            known.add(ident)
            new.append({"owner":"","bundle":ident})
    if len(rows)+len(new)>5000:raise ValueError("Previous-contact history limit reached.")
    if new:
        aux=get(c,"aux_attempts",{})
        aux[CONTACTED_KEY]=rows+new
        put(c,"aux_attempts",aux)
    return {"added":len(new),"duplicates":len(values)-len(new)}

def previously_contacted(c,company="",bundle=""):
    registered=apps(c)
    def owners(owner,ident):
        return {v for v in (publisher_key(owner),publisher_key((registered.get(ident) or {}).get("company",""))) if v}
    current=owners(company,bundle)
    for row in contacted(c):
        if bundle and row["bundle"]==bundle:return True
        if not current:continue
        # Most batch records are exact IDs without owner information. Avoid
        # normalizing empty owners or unknown app IDs thousands of times.
        if row["owner"] and publisher_key(row["owner"]) in current:return True
        known=registered.get(row["bundle"])
        if known and publisher_key(known.get("company","")) in current:return True
    return False

def prospect_hold(c,company="",bundle="",domain=""):
    """Private publisher/ID/domain exclusion. Never store contact details."""
    # User explicitly excludes general-purpose AI assistant apps, not all
    # apps by a broad publisher or all domains owned by a conglomerate.
    domain=str(domain or "").casefold()
    if domain in {"chatgpt.com","openai.com","claude.ai","gemini.google.com"} or bundle in {"com.openai.chatgpt","com.anthropic.claude","com.google.android.apps.bard"}:return True
    if previously_contacted(c,company,bundle):return True
    excluded=set(get(c,"suppressed_publishers",[]))
    normalized={publisher_key(x) for x in excluded}
    domains={x.casefold() for x in excluded if "." in x}
    if (company and publisher_key(company) in normalized) or (bundle and bundle in excluded) or (domain and domain in domains):return True
    # One held exact app also holds the same verified publisher, regardless
    # of which of its tracked developer domains generated a later signal.
    if company:
        for ident,a in apps(c).items():
            if (ident in excluded or str(a.get("domain","")).casefold() in domains) and publisher_key(a.get("company"))==publisher_key(company):return True
    # A domain linked to any held publisher is conservatively excluded from
    # shared-domain reads, not treated as an exact per-app relationship.
    if domain:
        for ident,a in apps(c).items():
            if str(a.get("domain","")).casefold()==domain and (ident in excluded or publisher_key(a.get("company")) in normalized):return True
    return False

def coverage(result):
    """Count successful source reads, failures and deferrals, not transport."""
    checked=len(result.get("checked",[]));failed=len(result.get("errors",{}));deferred=len(result.get("deferred",[]))
    for v in result.get("aux",{}).values():
        if isinstance(v,dict):
            checked+=len(v.get("checked",[]));failed+=len(v.get("failed",[]));deferred+=len(v.get("deferred",[]))
        elif v in ("baseline","compared","checked","not modified") or (isinstance(v,str) and v.startswith("checked:")):checked+=1
        elif v=="not due" or (isinstance(v,str) and v.startswith("deferred")):deferred+=1
        else:failed+=1
    status="verified" if checked and not failed else "partial" if checked else "no_valid_reads" if failed else "no_due_sources"
    return {"status":status,"checked":checked,"failed":failed,"deferred":deferred}

def add_app(c,identity,store_id):
    source=public_url(identity["source"]);u=urlsplit(source)
    if store_id.isdigit():
        exact=u.hostname=="apps.apple.com" and u.path.rstrip("/").endswith("/id"+store_id)
    else:
        exact=bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+",store_id)) and u.hostname=="play.google.com" and u.path=="/store/apps/details" and parse_qs(u.query).get("id")==[store_id]
    if not exact or not identity.get("publisher") or not identity.get("app") or identity.get("availability_unverified"):raise ValueError("Exact verified current store listing required")
    links=[x["url"] for x in identity.get("website_links",[]) if x.get("role","").lower() in {"developer website","website","developer site","developer"}]
    # Do not accept privacy-policy/support-only or unrelated third party links.
    if not links:raise ValueError("Verified store-linked developer website required")
    website=public_url(links[0]);h=urlsplit(website).hostname
    if h in {"play.google.com","apps.apple.com","facebook.com","linkedin.com","github.com","sites.google.com"}:raise ValueError("Not a dedicated developer domain")
    current=apps(c)
    if len(current)>=150 and store_id not in current:raise ValueError("150 tracked apps maximum")
    old=current.get(store_id,{})
    ad_source=source if identity.get("ads_disclosed") is True else ""
    if identity.get("website_ads_documented") is True and identity.get("website_ad_source"):
        evidence=public_url(identity["website_ad_source"])
        if urlsplit(evidence).hostname==h:ad_source=evidence
    ad_at=stamp() if ad_source else ""
    if not ad_source and old.get("domain")==h and old.get("company")==identity["publisher"] and core.recent(old.get("ad_evidence_at","")):
        ad_source=old.get("ad_evidence","");ad_at=old.get("ad_evidence_at","")
    current[store_id]=dict(app=identity["app"],company=identity["publisher"],store=source,website=website,domain=h,observed=stamp(),ad_evidence=ad_source,ad_evidence_at=ad_at)
    put(c,"apps",current)
def import_app_watchlist(c,raw):
    """Explicit operator-reviewed exact store→website evidence; private only.
    No data from employer systems and no live calls on import."""
    import csv
    if not isinstance(raw,str) or len(raw)>200_000:raise ValueError("Watchlist size")
    rows=list(csv.DictReader(io.StringIO(raw.lstrip("\ufeff"))))
    required={"app_id","app","publisher","store_url","developer_url","reviewed_date","verified"}
    if not 1<=len(rows)<=100 or set(rows[0])!=required:raise ValueError("Use exact app-watchlist CSV template")
    with c:
        for r in rows:
            if r["verified"].strip().upper()!="YES" or not core.recent(r["reviewed_date"]):raise ValueError("Fresh verification required")
            add_app(c,{"app":r["app"],"publisher":r["publisher"],"source":r["store_url"],"website_links":[{"role":"website","url":r["developer_url"]}]},r["app_id"].strip())
    return len(rows)

def parse_appads(body,system):
    # Existing strict parser verifies all rows, not truncated or invalid files.
    matched={}
    conflicts=set()
    for d,s,rel in (x.split(" ") for x in core.ads(body)):
        if d!=system:continue
        key=ident_key(d,s)
        if key in matched and matched[key]!=rel:conflicts.add(key)
        matched[key]=rel
    return {k:v for k,v in matched.items() if k not in conflicts}
def run_daily(c,net=None,clock=None,max_checks=8):
    now=time.time() if clock is None else clock
    if not 1<=max_checks<=30:raise ValueError("Bound 1–30 feeds per invocation")
    init(c);approved=[w for w in watches(c) if w["approved"]];state=get(c,"attempts",{})
    joins={"checked":[],"failed":[],"deferred":[]}
    out={"checked":[],"errors":{},"deferred":[],"aux":{"seller authorization checks":joins}}
    n=net or core.Net(c,{urlsplit(x["url"]).hostname for x in approved}|{a["domain"] for a in apps(c).values()})
    due=[w for w in approved if now-state.get(feed_id(w),{}).get("at",0)>=DAY]
    due.sort(key=lambda w:state.get(feed_id(w),{}).get("at",0))
    # Shared quota ledger applies to both legacy BA and new daily work.
    for idx,w in enumerate(due[:max_checks]):
        if c.execute("select count(*) from budget where t>?",(time.time()-DAY,)).fetchone()[0] >=core.GLOBAL_CAP-10:
            out["deferred"].extend(v["label"] for v in due[idx:max_checks]);break
        key=feed_id(w);state[key]={"at":now,"status":"in-flight"};put(c,"attempts",state);c.commit()
        prior=get(c,"feed:"+key,None)
        try:
            payload=n.get(w["url"],FEED_BYTES) if isinstance(n,core.Net) else n.get(w["url"])
            rows,count,excluded=parse_sellers(payload,w["system"])
            delta=compare(prior,rows,count,excluded)
            fresh=dict(rows=rows,count=count,pending=delta["pending"],absent=delta["absent"],ineligible_history=delta["ineligible_history"],at=stamp(now))
            events=[]
            # New domain declarations are research leads; exact app joins are separate.
            for k,d in delta["added"][:100]:
                events.append(make_card("New publisher seller declaration",w["label"],d,w["url"],stamp(now),event=k,reason="New public publisher seller identifier. Verify official company/store and relevant app inventory; no live relationship inferred."))
            for k,d in delta["changed"][:100]:
                events.append(make_card("Seller domain changed",w["label"],d,w["url"],stamp(now),event=k+":"+d,reason="Public declaration changed; re-verify identity."))
            for k,d in delta["removed"][:100]:
                events.append(make_card("Declaration absent twice",w["label"],d,w["url"],stamp(now),event=k,reason="Absent from two comparable valid reads; no evidence of partnership termination."))
            for k,d in delta["returning"][:100]:
                events.append(make_card("Previously seen declaration returned",w["label"],d,w["url"],stamp(now),event=k,reason="Previously public account is visible again; not a newly acquired publisher or proof of live partnership."))
            app_rows=apps(c)
            # Exact join only for registered store-linked domain with a new public ID.
            pending_joins=dict(prior.get("pending_joins",{})) if prior else {}
            first_seen=dict(prior.get("pending_join_dates",{})) if prior else {}
            origins=dict(prior.get("pending_join_origins",{})) if prior else {}
            join_attempts=dict(prior.get("join_attempts",{})) if prior else {}
            # Old checkpoints may lack observation dates. Recover only from
            # exact earlier declaration cards; never relabel an undated old
            # seller as newly discovered. A discovery can remain pending
            # for 30 days, independently of failed authorization reads.
            for card in cards(c):
                if card.get("kind")=="New publisher seller declaration" and card.get("source")==w["url"]:
                    ck=card.get("event")
                    if ck in pending_joins and card.get("company")==pending_joins[ck] and ck not in first_seen:
                        first_seen[ck]=card.get("observed","")
            for origin in ("added","changed"):
                for k,d in delta[origin]:
                    pending_joins[k]=d;first_seen[k]=stamp(now);origins[k]=origin
                    # A different developer domain is a separate match, not a
                    # continuation of exhausted checks against the old domain.
                    join_attempts={ak:v for ak,v in join_attempts.items() if not ak.startswith(k+":")}
            def fresh_join(k,d):
                try:age=now-datetime.fromisoformat(first_seen[k]).timestamp()
                except (KeyError,TypeError,ValueError,OverflowError):return False
                # A single missing comparable read is only a pending absence.
                # Retain the original lineage, but never attempt authorization
                # until the same public account/domain is observed again.
                return (rows.get(k)==d or delta["pending"].get(k)==d) and 0<=age<=30*DAY
            pending_joins={k:d for k,d in pending_joins.items() if fresh_join(k,d)}
            changed={k:d for k,d in pending_joins.items() if rows.get(k)==d}
            import scout_appads
            groups=scout_appads.groups(c,__import__("gtm_scout_feed"))
            for host, owners in groups.items():
                # Evaluate every registered owner, including held ones, to
                # avoid treating a shared developer domain as one publisher.
                all_owners=[(i,a) for i,a in app_rows.items() if a.get("domain")==host]
                names={publisher_key(a.get("company")) for _,a in all_owners}
                if len(names)!=1 or "" in names or len(owners)!=len(all_owners):continue
                unique=len(owners)==1
                app_id,a=owners[0]
                join_key=app_id if unique else "domain"
                matching={k for k,d in changed.items() if d==host and join_attempts.get(k+":"+join_key,0)<3}
                if not matching:continue
                source="https://"+host+"/app-ads.txt"
                if c.execute("select count(*) from budget where t>?",(time.time()-DAY,)).fetchone()[0] >=core.GLOBAL_CAP-10 or getattr(n,"run_count",0)>=core.RUN_CAP-10:
                    if source not in joins["deferred"]:joins["deferred"].append(source)
                    continue
                try:
                    canonical=scout_appads.read(c,n,host,now,__import__("gtm_scout_feed"),core)
                    if canonical is None:
                        if source not in joins["failed"]:joins["failed"].append(source)
                        continue
                    p={k:row[1] for k,row in canonical.items() if row[0]==w["system"]}
                    checked_at=stamp(scout_appads.state(c,__import__("gtm_scout_feed"))["domains"][host]["observed"])
                except Exception:
                    if source not in joins["failed"]:joins["failed"].append(source)
                    continue
                if source not in joins["checked"]:joins["checked"].append(source)
                # The three-match limit counts successful comparable reads,
                # not transient network failures or blocked requests.
                # A shared cached successful read may predate this seller
                # change. Do not join or exhaust attempts with earlier proof.
                matching={k for k in matching if datetime.fromisoformat(checked_at).timestamp()>=datetime.fromisoformat(first_seen[k]).timestamp()}
                for k in matching:join_attempts[k+":"+join_key]=join_attempts.get(k+":"+join_key,0)+1
                existing=cards(c)
                for k in sorted(matching & p.keys()):
                    join_attempts[k+":"+join_key]=3
                    # A direct-lane observation of this account/domain is
                    # already one opportunity. Do not add a duplicate card.
                    duplicates=[x for x in existing+events if x.get("source")==source and x.get("event")==k and x.get("kind") in AUTHORIZATION_KINDS]
                    if duplicates:
                        # The shared direct lane can emit first, even during
                        # this very seller join. Attach the verified seller
                        # lineage to that *same* still-active card; otherwise
                        # a later comparable seller-domain change cannot
                        # retire it. Never revive retired or mismatched scope.
                        for x in duplicates:
                            if (x.get("kind")=="New direct app-ads authorization"
                                    and not x.get("authorization_superseded_at") and not x.get("seller_source")
                                    and x.get("relationship")==p[k]
                                    and publisher_key(x.get("company",""))==publisher_key(a["company"])
                                    and x.get("bundle","")== (app_id if unique else "")):
                                x.update(seller_source=w["url"],seller_change_origin=origins.get(k,"added"),authorization_checked_at=checked_at)
                                append_cards(c,[x])
                        continue
                    for ident,owner in owners:
                        owner["ad_evidence"]=source;owner["ad_evidence_at"]=checked_at
                        app_rows[ident]=owner
                    events.append(make_card("New exact app-domain authorization" if unique else "New publisher-domain authorization",w["label"],a["company"],source,first_seen[k],event=k,authorization_checked_at=checked_at,seller_change_origin=origins.get(k,"added"),app=a["app"] if unique else "",bundle=app_id if unique else "",store=a["store"] if unique else "",seller_source=w["url"],relationship=p[k],programmatic_evidence=source,scope="Developer-domain authorization only; "+("app identity is store-linked, not proof of app-specific integration." if unique else "multiple store-linked apps, so select the exact app before outreach."),reason=f"Seller {'domain change' if origins.get(k)=='changed' else 'declaration'} first observed {first_seen[k][:10]}; exact ad-system/ID authorization in developer app-ads.txt checked {checked_at[:10]}. Actual onboarding date, live demand and placement are unconfirmed."))
            # Keep bounded pending joins so newly tracked apps can be connected later.
            # Prefer candidates with a reviewed store-linked domain if the
            # bounded join queue overflows. Retain original observation dates.
            registered_domains=set(groups)
            fresh["pending_joins"]=dict(sorted(pending_joins.items(),key=lambda pair:(pair[1] in registered_domains,first_seen[pair[0]],pair[0]))[-1000:])
            fresh["pending_join_dates"]={k:first_seen[k] for k in fresh["pending_joins"]}
            fresh["pending_join_origins"]={k:origins.get(k,"added") for k in fresh["pending_joins"]}
            fresh["join_attempts"]={key:v for key,v in join_attempts.items() if key.split(":",1)[0] in fresh["pending_joins"]}
            with c:
                if prior:retire_authorizations(c,w["url"],rows,stamp(now),seller=True)
                put(c,"feed:"+key,fresh);put(c,"apps",app_rows);append_cards(c,events)
                state[key]={"at":now,"status":"baseline" if not prior else "compared","count":count,"eligible":len(rows),"added":len(delta["added"]),"removed":len(delta["removed"]),"changed":len(delta["changed"]),"returning":len(delta["returning"]),"reported":len(events),"unretained_join_candidates":len(pending_joins)-len(fresh["pending_joins"]),"unreported_declarations":sum(max(0,len(delta[k])-100) for k in ("added","changed","removed","returning"))}
                put(c,"attempts",state)
            out["checked"].append(w["label"])
        except (ValueError,OSError,TimeoutError,ijson.JSONError,http.client.HTTPException) as e:
            state[key]={"at":now,"status":"failed; baseline untouched","error":str(e)[:180]};put(c,"attempts",state);c.commit();out["errors"][w["label"]]=str(e)[:180]
    out["deferred"]+= [w["label"] for w in due[max_checks:]]
    return out

def actionable(card):
    """The main feed is commercial-ad opportunities only, not a generic app feed."""
    kind=card.get("kind","")
    if card.get("closed_observed") or card.get("authorization_superseded_at"):return False
    if kind=="New exact app-domain authorization":
        return bool(card.get("bundle") and card.get("seller_source") and card.get("programmatic_evidence") and card.get("relationship") in {"DIRECT","RESELLER"})
    if kind=="New publisher-domain authorization":
        return bool(card.get("company") and card.get("seller_source") and card.get("programmatic_evidence")==card.get("source") and card.get("relationship") in {"DIRECT","RESELLER"} and card.get("scope") and not card.get("bundle"))
    if kind=="New direct app-ads authorization":
        return bool(card.get("company") and card.get("programmatic_evidence")==card.get("source")
                    and card.get("relationship") in {"DIRECT","RESELLER"} and card.get("scope"))
    if kind in {"Observed chart rise","Verified recent release","Recent verified release"}:
        return bool(card.get("bundle") and card.get("programmatic_evidence"))
    if kind in JOB_OPENINGS:
        return bool(card.get("ownership_source") and publisher_ad_role(card.get("role","")) and card.get("job_timing")!="undated baseline")
    if kind=="Official dated monetization appointment":
        return bool(card.get("person") and card.get("publication_date") and ROLE_RE.search(card.get("role","")))
    if kind=="Verified app discovery":
        return bool(card.get("bundle") and card.get("store") and card.get("publication_date") and card.get("programmatic_evidence"))
    if kind=="Recent official commercial news":
        return bool(card.get("publication_date") and card.get("programmatic_evidence"))
    return False

def legacy_cards(c):
    """Expose previously verified source-backed chart/release/hiring only, no guessed POCs."""
    hist=core.history(c);out=[];tracked=apps(c)
    for r in hist:
        for app_id,a in r.get("apps",{}).items():
            if not a.get("artist") or not a.get("store") or not core.recent(r.get("at","")):continue
            verified=tracked.get(app_id,{})
            ad_source=verified.get("ad_evidence","") if verified.get("company")==a.get("publisher") and core.recent(verified.get("ad_evidence_at","")) else ""
            if core.recent(a.get("launch","")):
                out.append(make_card("Recent verified release","Apple lookup",a["publisher"],a["store"],r["at"],app=a["name"],bundle=app_id,event=a["launch"],programmatic_evidence=ad_source,reason="New release. Check actual ad inventory and GEO."))
            if a.get("climb",0)>=3 and r.get("chart"):
                out.append(make_card("Observed chart rise","Store chart",a["publisher"],r["chart"],r["at"],app=a["name"],bundle=app_id,event=r.get("updated",""),programmatic_evidence=ad_source,reason=f"Chart rank rose {a['climb']} places; not confirmed traffic."))
            # Legacy custom board requires verified company-to-board link, not just a token.
    return out

def check_chart(c,net,country="in",clock=None):
    """Official Apple chart + exact batched lookup; first observation is not rise."""
    t=time.time() if clock is None else clock
    if not re.fullmatch("[a-z]{2}",country):raise ValueError("Store country")
    key="chart:"+country;old=get(c,key,None)
    attempts=get(c,"aux_attempts",{})
    if t-attempts.get(key,0)<DAY:return "not due"
    attempts[key]=t;put(c,"aux_attempts",attempts);c.commit()
    u=f"https://rss.marketingtools.apple.com/api/v2/{country}/apps/top-free/25/apps.json"
    f=json.loads(net.get(u))["feed"];lst=f["results"]
    ids=[str(a["id"]) for a in lst]
    if f["country"].lower()!=country or len(ids)!=25 or len(set(ids))!=25 or any(not re.fullmatch(r"\d{5,15}",i) for i in ids):
        raise ValueError("Incomplete chart")
    updated=f["updated"]
    ranks={i:n for n,i in enumerate(ids,1)}
    if old and updated==old["updated"]:
        if ranks!=old["ranks"]:raise ValueError("Conflicting ranks for same chart revision")
        return "not modified"
    # Lookup only top recent/rising app candidates, all from specific official IDs.
    candidates=[i for i in ids if old and updated!=old["updated"] and i in old["ranks"] and old["ranks"][i]-ranks[i]>=3]
    for a in lst:
        i=str(a["id"])
        if core.recent(a.get("releaseDate","")) and i not in candidates:candidates.append(i)
    ai_ids={str(x.get("id")) for x in lst if str(x.get("name","")).strip().casefold() in {"chatgpt","google gemini","claude by anthropic"}}
    candidates=[i for i in candidates if i not in ai_ids and not prospect_hold(c,(apps(c).get(i) or {}).get("company",""),i,(apps(c).get(i) or {}).get("domain",""))][:10]
    if candidates:
        lookup=f"https://itunes.apple.com/lookup?id={','.join(candidates)}&country={country}"
        b=json.loads(net.get(lookup))
        cards_new=[]
        byid={str(a["trackId"]):a for a in b.get("results",[]) if "trackId" in a}
        if not set(candidates)<=byid.keys():raise ValueError("Incomplete candidate lookup; preserve chart baseline")
        tracked=apps(c)
        for i in candidates:
            a=byid.get(i)
            if not a:continue
            source=a.get("trackViewUrl","")
            try:
                if urlsplit(public_url(source)).hostname!="apps.apple.com" or not urlsplit(source).path.rstrip("/").endswith("/id"+i):continue
                name=a["trackName"];publisher=a["artistName"]
                if not name or not publisher or prospect_hold(c,publisher,i):continue
            except (KeyError,ValueError):continue
            verified=tracked.get(i,{})
            ad_source=verified.get("ad_evidence","") if verified.get("company")==publisher and core.recent(verified.get("ad_evidence_at","")) else ""
            delta=old["ranks"][i]-ranks[i] if old and i in old["ranks"] and updated!=old["updated"] else 0
            if delta>=3:cards_new.append(make_card("Observed chart rise",country.upper()+" store chart",publisher,u,stamp(t),app=name,bundle=i,store=source,event=updated,programmatic_evidence=ad_source,reason=f"Rose {delta} places in this store chart; not actual traffic."))
            release=a.get("releaseDate","")[:10]
            if core.recent(release):cards_new.append(make_card("Verified recent release","Official Apple lookup",publisher,source,stamp(t),app=name,bundle=i,event=release,programmatic_evidence=ad_source,reason="Recent app release; verify ad model and regional demand before outreach."))
            if a.get("sellerUrl"):
                try:add_app(c,dict(app=name,publisher=publisher,source=source,website_links=[{"role":"website","url":a["sellerUrl"]}]),i)
                except ValueError:pass
        append_cards(c,cards_new)
    put(c,key,{"ranks":ranks,"updated":updated,"at":stamp(t)});c.commit()
    return "baseline" if not old else "compared"

def check_jobs(c,net,board,clock=None):
    """A reviewed first-party careers page and its exact public linked board.
    Store comparison history inside the already allowed jobs:<token> key;
    the former jobs:<token>:missing key could not be persisted by the shared
    checkpoint authority. Job postings never identify a hired individual."""
    from html.parser import HTMLParser
    t=time.time() if clock is None else clock
    token=board.get("token","")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,75}",token) or not board.get("approved") or not board.get("company"):raise ValueError("Reviewed company board required")
    company_url=public_url(board["company_url"])
    company=publisher_key(board["company"]);company_host=urlsplit(company_url).hostname
    if not company or len(company)>250:raise ValueError("Reviewed publisher identity required")
    key="jobs:"+token;attempts=get(c,"aux_attempts",{})
    if t-attempts.get(key,0)<DAY:return "not due"
    attempts[key]=t;put(c,"aux_attempts",attempts);c.commit()
    careers=net.get(company_url)
    class BoardLink(HTMLParser):
        def __init__(self):super().__init__();self.found=set();self.skip=0;self.restricted=False
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if tag=="meta" and a.get("name","").lower() in {"robots","tapmindscout"} and re.search(r"\b(?:noai|noarchive)\b",a.get("content",""),re.I):self.restricted=True
            if tag in {"script","style","noscript"}:self.skip+=1
            if tag!="a" or self.skip:return
            try:h=urlsplit(public_url(a.get("href","")))
            except (TypeError,ValueError):return
            if not re.fullmatch(r"/"+re.escape(token)+r"(?:/.*)?",h.path):return
            if h.hostname in GREENHOUSE_JOB_HOSTS:self.found.add(("greenhouse","global"))
            for region,host in LEVER_JOB_HOSTS.items():
                if h.hostname==host:self.found.add(("lever",region))
        def handle_endtag(self,tag):
            if tag in {"script","style","noscript"}:self.skip=max(0,self.skip-1)
    parser=BoardLink();parser.feed(careers)
    if len(parser.found)!=1 or parser.restricted:raise ValueError("Company page did not corroborate this permitted board link unambiguously")
    provider,region=next(iter(parser.found))
    if provider=="lever":
        jobs=read_lever_board(net,token,region)
    else:
        u="https://boards-api.greenhouse.io/v1/boards/"+token+"/jobs"
        data=json.loads(net.get(u))
        if not isinstance(data,dict) or not isinstance(data.get("jobs"),list):raise ValueError("Incomplete job listing")
        jobs=data["jobs"]
        total=(data.get("meta") or {}).get("total")
        if total is not None and (type(total) is not int or total!=len(jobs)):
            raise ValueError("Paginated or incomplete board; previous baseline retained")
        if any(not isinstance(j,dict) or type(j.get("id")) is not int or j["id"]<1 or not isinstance(j.get("title"),str) or not j.get("title") or not isinstance(j.get("absolute_url"),str) or not isinstance(j.get("updated_at"),str) for j in jobs):
            raise ValueError("Incomplete job entry; previous baseline retained")
        if len({j["id"] for j in jobs})!=len(jobs):
            raise ValueError("Duplicate job IDs; previous baseline retained")
    current={}
    for j in jobs:
        if not publisher_ad_role(j["title"]):continue
        ident=str(j["id"]);url=public_url(j["absolute_url"])
        if not exact_job_url(provider,region,token,ident,url):
            raise ValueError("Relevant opening is not an exact public board link; baseline retained")
        updated=""
        if provider=="greenhouse":
            try:updated=datetime.fromisoformat(j["updated_at"].replace("Z","+00:00")).date().isoformat()
            except (ValueError,TypeError):raise ValueError("Invalid posting update timestamp; baseline retained")
            if updated>stamp(t)[:10] and updated>core.now()[:10]:raise ValueError("Future posting update timestamp; baseline retained")
        current[ident]=dict(title=j["title"][:250],source=url,updated=updated)
    if len(current)>3000:raise ValueError("Relevant job count exceeds bounded snapshot")
    prior=get(c,key,{})
    # Legacy or reassigned token: no previous owner-verified comparison.
    same=(prior.get("version")==2 and prior.get("company")==company and prior.get("company_host")==company_host
          and prior.get("provider","greenhouse")==provider and prior.get("region","global")==region)
    old=prior["rows"] if same else {}
    prior_missing=prior["missing"] if same else {}
    # A new identifier observed in a later board read can still be an old
    # listing. Use the actual update timestamp as freshness, not as its
    # publication date, and do not claim the position was just created.
    new=[(i,x,"New relevant opening (first seen)" if same else "Current relevant opening (first seen)") for i,x in current.items()
         if i not in old and (provider=="lever" or core.recent(x["updated"]))]
    next_missing={}
    checked_at=stamp(t)
    changed_cards=cards(c)
    for x in changed_cards:
        if publisher_key(x.get("company"))!=company or x.get("kind") not in JOB_OPENINGS:continue
        if urlsplit(x.get("ownership_source","")).hostname!=company_host:continue
        i=x.get("event","")
        if not exact_job_url(provider,region,token,i,x.get("source","")):continue
        x["board_checked_at"]=checked_at
        if i in current:
            x.pop("closed_observed",None)
            x.update(role=current[i]["title"],source_updated_at=current[i]["updated"])
        else:
            next_missing[i]=min(prior_missing.get(i,0)+1,2)
            if next_missing[i]>=2:x.setdefault("closed_observed",checked_at)
    with c:
        put(c,"cards",changed_cards)
        append_cards(c,[make_card(kind,board["company"],board["company"],x["source"],checked_at,event=i,role=x["title"],
                                  source_updated_at=x["updated"],board_checked_at=checked_at,board_provider=provider,
                                  job_timing="undated baseline" if provider=="lever" and not same else "newly observed" if provider=="lever" else "",
                                  reason=("Current listed role; publication date unavailable. Establish a comparable baseline before treating this as a new signal."
                                          if provider=="lever" and not same else "Newly observed on a later comparable public-board read; publication date unknown. Open role, not a hire."
                                          if provider=="lever" else "Official recruiting evidence; open role, not an employee or confirmed monetization change."),
                                  ownership_source=company_url) for i,x,kind in new])
        put(c,key,{"version":2,"company":company,"company_host":company_host,"provider":provider,"region":region,"rows":current,"missing":next_missing})
        # Legacy local snapshots wrote this separate, unsupported key.
        c.execute("delete from scout_state where k=?",(key+":missing",))
    return "compared" if same else "baseline"

def appointment_details(body,title,company,day="",as_of=None):
    """Require a named role explicitly announced; title must also name the person."""
    role=r"(?i:(?:(?:Senior |Global |Regional )?(?:Head|Director|Manager|Vice President|VP|Lead|Chief)(?: of| for)? (?:Ad(?:vertising)?[ -]?(?:Moneti[sz]ation|Ops|Operations|Sales|Technology|Tech)|Programmatic(?: Advertising| Sales)?|Moneti[sz]ation|AdTech)|(?:Senior |Global |Regional )?(?:Ad(?:vertising)?[ -]?(?:Moneti[sz]ation|Ops|Operations|Revenue|Yield)|Programmatic Advertising) (?:Manager|Lead|Director|Specialist|Head)|Managing Director,? Advanced Advertising|(?:Senior )?Vice President(?: of)? Ad Tech))"
    person=r"[A-Z][a-zA-ZÀ-ÖØ-öø-ÿ’'\-]{1,39}(?:\s+[A-Z][a-zA-ZÀ-ÖØ-öø-ÿ’'\-]{1,39}){1,3}"
    for pattern in (r"(?<!\w)(?i:"+re.escape(company)+r")\s+(?i:(?:has\s+)?(?:appointed|appoints|hired|hires|named|names|promoted|promotes|announced the appointment of))\s+(?P<name>"+person+r")\s+(?i:as |to(?: the role of)? )(?P<role>"+role+r")\b",
                    r"\b(?P<name>"+person+r")\s+(?i:joins|joined)\s+(?i:"+re.escape(company)+r")\s+(?i:as)\s+(?P<role>"+role+r")\b"):
        for m in re.finditer(pattern,body):
            name,designation=m["name"],m["role"]
            if name.casefold() not in title.casefold() or BUYER_ROLE_RE.search(designation):continue
            # A new article can recap old hires, or the matched role may
            # be only the prefix of a buyer-side title. Inspect the whole
            # event clause, not just the regex capture.
            from scout_discovery import HISTORICAL, fresh_event_dates, explicit_event_dates
            prefix=re.split(r"[.!?]\s+|[;\r\n]+",body[:m.start()])[-1][-180:]
            suffix=re.split(r"[.!?]\s+|[;\r\n]+",body[m.end():],maxsplit=1)[0][:180]
            # Future effective dates are handled independently by the
            # appointment-start parser; they are not completed hire dates.
            date_suffix=re.split(r"\b(?:effective|taking effect|will join|will start|will begin)\b",suffix,maxsplit=1,flags=re.I)[0]
            clause=prefix+m.group(0)+date_suffix
            if BUYER_ROLE_RE.search(designation+suffix) or re.search(HISTORICAL,clause,re.I):continue
            if re.search(r"\b(?:not|never|may|might|could|would|if|plans? to|hopes? to|seeking|vacancy|open role|candidate for|former|ex-)\b",clause,re.I):continue
            if day and not fresh_event_dates(clause,day,as_of):continue
            dates=list(explicit_event_dates(clause)) if day else []
            if not publisher_ad_role(designation):
                # Bare monetization titles can refer to subscriptions, IAP
                # or payment products. Only accept an explicit responsibility
                # for advertising in the same appointment clause or a
                # named adjacent remit; unrelated ad revenue elsewhere isn't enough.
                local=re.split(r"[.!?]\s+|[\r\n]+",body[m.end():],maxsplit=1)[0][:180]
                if re.search(r"\b(?:not|never|no responsibility for)\b",local,re.I):continue
                if not re.search(r"\b(?:lead|oversee|manage|responsible for|focused on)\b[^.!?]{0,90}?\b(?:ad(?:vertising)? (?:moneti[sz]ation|operations|revenue|sales|technology|yield)|programmatic advertising)\b",local,re.I):
                    remit=r"\b(?:"+re.escape(name)+"|"+re.escape(name.split()[0])+r")\b[^.!?]{0,90}?\b(?:lead|oversee|manage|responsible for|head)\b[^.!?]{0,90}?\b(?:ad(?:vertising)? (?:moneti[sz]ation|operations|revenue|sales|technology|yield)|programmatic advertising)\b"
                    if not re.search(remit,body,re.I):continue
            return name,designation,min(dates).isoformat() if dates else ""
    return None

def appointment(body,title,company):
    match=appointment_details(body,title,company)
    return match[:2] if match else None

def appointment_start_precision(body,name,publication_date):
    """Retain exact dates only when directly tied to the named appointment.
    The article can announce a date in a separate 'the appointment' sentence."""
    months="January February March April May June July August September October November December".split()
    anchors=(re.escape(name),re.escape(name.split()[0]),r"(?i:the appointment|this appointment)")
    marker=r"(?:will\s+(?:join|return|start|take up|assume|begin)|is set to\s+(?:join|return|start|take up|assume|begin)|takes? effect|(?:will be )?effective)"
    found=set()
    try:pub=datetime.fromisoformat(publication_date)
    except (ValueError,TypeError):return ""
    for anchor in anchors:
        stem=r"\b"+anchor+r"\b[^.!?]{0,100}?"+marker+r"\b"
        for m in re.finditer(stem+r"[^.!?]{0,90}?\b(\d{4}-\d{2}-\d{2})\b",body,re.I):
            try:
                day=datetime.fromisoformat(m[1]).date()
                if day>=pub.date():found.add(day.isoformat())
            except ValueError:pass
        for m in re.finditer(stem+r"[^.!?]{0,90}?\b(?:(\d{1,2})(?:st|nd|rd|th)?\s+)?("+"|".join(months)+r")\b(?:\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d))?(?:,?\s+(\d{4}|next year))?",body,re.I):
            month=next(i+1 for i,x in enumerate(months) if x.lower()==m[2].lower())
            year=pub.year if month>=pub.month else pub.year+1
            if m[4]:year=pub.year+1 if m[4].lower()=="next year" else int(m[4])
            if (year,month)<(pub.year,pub.month):continue
            day=m[1] or m[3]
            if day and not (m[1] and m[3]):
                try:
                    exact=datetime(year,month,int(day)).date()
                    if exact>=pub.date():found.add(exact.isoformat())
                    continue
                except ValueError:continue
            found.add(f"{year:04d}-{month:02d}")
    # Same month plus a precise day is not a conflict; incompatible dates
    # remain unknown rather than choosing the earlier one.
    precise={x for x in found if len(x)==10}
    if len(precise)==1 and all(x[:7]==next(iter(precise))[:7] for x in found):return next(iter(precise))
    return next(iter(found)) if len(found)==1 else ""

def uncertain_appointment_start(body,name,start):
    """An announced future transition without a parseable date stays on hold."""
    if start:return False
    anchors=r"(?:"+re.escape(name)+"|"+re.escape(name.split()[0])+r"|the appointment|this appointment|he|she|they)"
    for m in re.finditer(r"\b"+anchors+r"\b[^.!?]{0,100}?\b(?:will\s+(?:join|return|start|take up|assume|begin)|is set to\s+(?:join|return|start|take up|assume|begin)|takes? effect|effective|(?:join|assume|start)(?:s|ing)? the role)\b[^.!?]{0,90}",body,re.I):
        if not re.search(r"\b(?:effective immediately|with immediate effect|effective today)\b",m.group(0),re.I):return True
    # Pronoun-only future transition after a named official appointment:
    # treat this conservatively as uncertain, not a verified effective date.
    return bool(re.search(r"\b(?:he|she|they) will (?:join|assume|take up|start|begin) (?:the |his |her |their )?(?:role|position|duties)\b",body,re.I))

def appointment_start(body,name,publication_date):
    return appointment_start_precision(body,name,publication_date)[:7]

def appointment_pending(card,today=None):
    """Month-only announcements in the current month are still uncertain."""
    from datetime import date
    if card.get("kind")!="Official dated monetization appointment":return False
    if card.get("effective_uncertain")=="yes":return True
    today=today or date.today()
    month=card.get("effective_month","")
    exact=card.get("effective_date","")
    if exact:
        try:
            parsed=date.fromisoformat(exact)
            if parsed.isoformat()[:7]==month:return parsed>today
        except (TypeError,ValueError):pass
    return bool(re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])",month) and month>=today.isoformat()[:7])

def fresh_signal(x,today=None):
    """Keep recent events, not repeated sightings; upcoming hires remain
    visible through the announced start month and for 30 days thereafter."""
    from datetime import date,timedelta
    today=today or date.today()
    try:
        day=date.fromisoformat((x.get("publication_date") or x.get("observed",""))[:10])
        if day>today:return False
        if x.get("kind") in {"Verified app discovery","Official dated monetization appointment"} and x.get("signal_event_date"):
            actual=date.fromisoformat(x["signal_event_date"])
            if actual>day or not 0<=(today-actual).days<=30:return False
            day=actual
        start=x.get("effective_month","")
        if start and re.fullmatch(r"\d{4}-\d{2}",start):
            first=date.fromisoformat(start+"-01")
            after=(first.replace(day=28)+timedelta(days=4)).replace(day=1)
            if -31<=(first-day).days<=366 and today<after+timedelta(days=30):return True
        return 0<=(today-day).days<=30
    except (ValueError,TypeError):return False

# A timely corporate article may mention old advertising results or discuss
# an unrelated market. Require a publisher-led commercial change in the
# read article, not a mention of advertising adjacent to a new headline.
_NEWS_AD = re.compile(r"\b(?:ad revenue|ad moneti[sz]ation|programmatic|advertising revenue|ad demand|ad operations|advertising partnership|ad tech|ad yield|ad inventory)\b",re.I)
_NEWS_CHANGE = re.compile(r"\b(?:announc(?:es|ed|ing)|launch(?:es|ed|ing)|introduc(?:es|ed|ing)|expand(?:s|ed|ing)|integrat(?:es|ed|ing)|adopt(?:s|ed|ing)|implement(?:s|ed|ing)|roll(?:s|ed|ing)? out|partner(?:s|ed|ing)? with|sign(?:s|ed|ing)|report(?:s|ed|ing))\b",re.I)
_NEWS_GUARD = re.compile(r"\b(?:previously|historically|back in|years ago|in the past|former(?:ly)?|used to|no longer|not (?:launch|announc|expand|implement|integrat|adopt|partner|sign)\w*|did not|has not|will not|never|cancel(?:led|ed)|abandon(?:ed|s)|could|might|may (?:consider|launch|expand|integrate)|hypothetical|rumou?r|forecast\w*|project(?:s|ed|ing|ion|ions)|plans? to|intend\w* to|aim\w* to|expect\w* to|propos\w*|will (?:launch|expand|integrate|adopt|implement|roll out)|next year|next quarter|industry-wide|industry average|other publishers|competitors?)\b",re.I)
_NEWS_BUYER = re.compile(r"\b(?:user acquisition|paid acquisition|media buy(?:ing|er)|advertiser acquisition|campaign acquisition|install campaigns|ad spend|ROAS|cost per install)\b",re.I)

def commercial_news_fact(body, company, publication_date):
    """Conservative evidence of a publisher-led current ad business change.

    The announcement is publisher-level, not proof of exact app inventory,
    realized revenue or current stack. Don't treat background boilerplate,
    forecasts or an old case recounted in newly dated news as a new lead.
    """
    from datetime import date
    try: year=date.fromisoformat(publication_date).year
    except (ValueError,TypeError):return ""
    owner=r"(?<!\w)"+re.escape(company)+r"(?!\w)"
    # A direct publisher subject avoids treating a quoted partner or another
    # publisher mentioned in a clause as the owner of the change.
    actor=re.compile(r"^\s*(?:"+owner+r")\s+(?:(?:has|have|today|now|recently|officially)\s+){0,3}",re.I)
    for fact in re.split(r"(?<=[.!?])\s+|[;\r\n]+",body):
        if not 18<=len(fact)<=450:continue
        m=actor.match(fact)
        if not m:continue
        action=_NEWS_CHANGE.match(fact,m.end())
        if not action or not _NEWS_AD.search(fact[action.end():]):continue
        if _NEWS_GUARD.search(fact) or _NEWS_BUYER.search(fact):continue
        if re.search(r"\b(?:appointment|appointed|appoints|promoted|promotes|promotion|new CEO|new CFO|new executive)\b",fact,re.I):continue
        if re.search(r"\b(?:raised|funding|financing|investment round|acquisition)\b",fact,re.I) and re.search(r"\b(?:aim|plan|hope|intend|expect|will|to support|to invest|to expand|to launch|to improve|to develop)\w*\b",fact,re.I):continue
        # A stated prior year in the same event sentence is ambiguous. Reject
        # rather than refresh it indefinitely from new corporate announcements.
        if any(int(y)<year for y in re.findall(r"\b(?:in|during|since|from|back in)\s+(20\d{2})\b",fact,re.I)):continue
        # Reporting alone is not a specific event without a reported change.
        if re.match(r"report",action[0],re.I) and not re.search(r"\b(?:grew|growth|increas(?:e|ed|ing)|declin(?:e|ed|ing)|fell|decreas(?:e|ed|ing)|expanded|new|launch(?:ed)?|changed|restructur(?:e|ed|ing))\b",fact[action.end():],re.I):continue
        return fact
    return ""

def check_news(c,net,watch,clock=None):
    """Operator-reviewed official RSS/Atom; require a read same-host article and
    app/publisher + explicit commercial event. A dated appointment is not a
    verified current employment record."""
    import xml.etree.ElementTree as ET
    import email.utils
    from html.parser import HTMLParser
    t=time.time() if clock is None else clock
    u=public_url(watch["url"])
    if not watch.get("approved") or not watch.get("company"):raise ValueError("Reviewed official RSS required")
    h=urlsplit(u).hostname
    key="news:"+hashlib.sha256(u.encode()).hexdigest()[:24]
    a=get(c,"aux_attempts",{})
    if t-a.get(key,0)<DAY:return "not due"
    a[key]=t;put(c,"aux_attempts",a);c.commit()
    raw=net.get(u)
    if re.search(r"<!DOCTYPE|<!ENTITY",raw,re.I):raise ValueError("XML entities prohibited")
    root=ET.fromstring(raw)
    items=root.findall("./channel/item") or root.findall("{http://www.w3.org/2005/Atom}entry")
    if not items:raise ValueError("No comparable news feed articles")
    seen=set(get(c,key,[]));new_seen=seen.copy();events=[];reads=0;failures=0
    def field(item,name):
        x=item.find(name)
        if x is None:x=item.find("{http://www.w3.org/2005/Atom}"+name)
        return "" if x is None else (x.text or x.attrib.get("href") or "")
    for item in items[:60]:
        link=field(item,"link");title=field(item,"title");dated=field(item,"pubDate") or field(item,"published")
        if not dated or not title or not link:continue
        try:
            try:day=email.utils.parsedate_to_datetime(dated).date().isoformat()
            except (ValueError,TypeError):day=datetime.fromisoformat(dated.replace("Z","+00:00")).date().isoformat()
            if not core.recent(day) or urlsplit(public_url(link)).hostname!=h or link in seen:continue
        except (ValueError,TypeError):continue
        if not re.search(r"\b(?:monetization|monetisation|ad revenue|advertising|programmatic|partnership|appoint(?:s|ed|ment)?|names|named|promot(?:es|ed|ion)|hir(?:es|ed|ing)|join(?:s|ed)|launch(?:es|ed)?|funding|quarterly)\b",title,re.I):continue
        if reads>=3:break
        reads+=1
        try:
            from scout_discovery import Body as ArticleBody
            parser=ArticleBody();parser.feed(net.get(link))
            if parser.restricted:raise ValueError("Article restrictions")
            body=" ".join(parser.content()[0].split())
        except (OSError,ValueError):
            failures+=1
            break  # same host; honor stop/cooldown, no more article attempts
        new_seen.add(link)
        company=watch["company"]
        if len(company)<4 or not re.search(r"\b"+re.escape(company)+r"\b",body,re.I):continue
        if not re.search(r"\b(?:ad revenue|ad monetization|ad monetisation|programmatic|advertising revenue|ad demand|ad[ -]?(?:ops|operations)|advertising partnership|ad tech)\b",body,re.I):continue
        # No name extraction from ambiguous prose or titles. The official
        # dated article supplies the role and exact source for a human/current
        # employment verification step.
        role="Ad monetization / programmatic"
        match=ROLE_RE.search(body)
        if match:role=match[0]
        appointed=appointment_details(body,title,company,day,core.now()[:10])
        if appointed:
            name,designation,event_day=appointed
            start=appointment_start_precision(body,name,day)
            uncertain=uncertain_appointment_start(body,name,start)
            events.append(make_card("Official dated monetization appointment",company,company,link,stamp(t),event=day,role=designation,person=name,reason=f"Official announcement dated {day}; verify actual start and current role before contacting.",publication_date=day,signal_event_date=event_day,effective_month=start[:7],effective_date=start if len(start)==10 else "",effective_uncertain="yes" if uncertain else ""))
        else:
            if re.search(r"\b(?:appointed|appoints|hired|hires|hiring|promoted|promotes|joins|joined|appointment of)\b",title,re.I):continue
            fact=commercial_news_fact(body,company,day)
            if not fact:continue
            events.append(make_card("Recent official commercial news",company,company,link,stamp(t),event=day,role=role,reason=f"{title[:160]} ({day}). Publisher-led advertising change identified in article; verify exact app, current decision-maker and realized monetization.",publication_date=day,programmatic_evidence=link))
        new_seen.add(link)
    append_cards(c,events);put(c,key,sorted(new_seen)[-500:]);c.commit()
    return "failed: no valid article reads" if reads and failures==reads else "failed: partial article coverage" if failures else "checked"

def daily(c,clock=None,net=None,max_checks=8):
    """One resumable bounded command, independent of Streamlit sessions."""
    init(c)
    t=time.time() if clock is None else clock
    approved=[w for w in watches(c) if w["approved"]]
    boards=get(c,"job_watches",[]);news=get(c,"news_watches",[]);discovery=get(c,"discovery_watches",[])
    hosts={urlsplit(w["url"]).hostname for w in approved+news+discovery if w["approved"]}
    hosts|={a["domain"] for a in apps(c).values()}
    hosts|={urlsplit(b["company_url"]).hostname for b in boards if b["approved"]}
    if any(w.get("approved") for w in discovery):hosts.add("play.google.com")
    n=net or core.Net(c,hosts)
    if isinstance(n,core.Net):n.approved_hosts.update(hosts)
    import scout_discovery
    discovery_results={}
    discovery_state=get(c,"aux_attempts",{})
    due_discovery=sorted((w for w in discovery if w.get("approved")
                          and t-discovery_state.get("discover:"+hashlib.sha256(w["url"].encode()).hexdigest()[:24],0)>=DAY),
                         key=lambda w:discovery_state.get("discover:"+hashlib.sha256(w["url"].encode()).hexdigest()[:24],0))
    deferred=[]
    for index,w in enumerate(due_discovery):
        if index or c.execute("select count(*) from budget where t>?",(time.time()-DAY,)).fetchone()[0]>core.GLOBAL_CAP-6:
            deferred.append(w["url"]);continue
        try:discovery_results["app discovery "+w["url"]]=scout_discovery.check(c,n,w,t,__import__(__name__) if __name__!="__main__" else __import__("gtm_scout_feed"),core)
        except Exception as e:discovery_results["app discovery "+w["url"]]="failed: "+str(e)[:150]
    if deferred:discovery_results["discovery rotation"]={"checked":[],"failed":[],"deferred":deferred}
    out=run_daily(c,n,t,max_checks);out["aux"].update(discovery_results)
    import scout_appads
    try:out["aux"]["direct app-ads.txt"]=scout_appads.check_due(c,n,t,__import__("gtm_scout_feed"),core)
    except ValueError:out["aux"]["direct app-ads.txt"]="Ledger needs review; no independent comparisons."
    remaining=lambda:c.execute("select count(*) from budget where t>?",(time.time()-DAY,)).fetchone()[0]<=core.GLOBAL_CAP-6
    # A 30-feed universe may fill the entire request allowance; rotate due
    # sellers and explicitly report deferred lanes rather than exceed quota.
    for country in get(c,"chart_countries",["in"]):
        if not remaining():break
        try:out["aux"]["chart "+country]=check_chart(c,n,country,t)
        except Exception as e:out["aux"]["chart "+country]="failed: "+str(e)[:150]
    checked_boards=get(c,"aux_attempts",{})
    due_boards=sorted((b for b in boards if b.get("approved") and t-checked_boards.get("jobs:"+b["token"],0)>=DAY),
                      key=lambda b:checked_boards.get("jobs:"+b["token"],0))
    board_deferred=[]
    for b in due_boards:
        # Two hosts' robots + careers page + up to three Lever pages.
        # Do not consume a due timestamp for a scan we cannot start.
        if not remaining() or getattr(n,"run_count",0)>core.RUN_CAP-6:
            board_deferred.append(b["company"]);continue
        label="jobs "+b["company"]+" ("+b["token"]+")"
        try:out["aux"][label]=check_jobs(c,n,b,t)
        except Exception as e:out["aux"][label]="failed: "+str(e)[:150]
    if board_deferred:out["aux"]["hiring rotation"]={"checked":[],"failed":[],"deferred":board_deferred}
    for w in news:
        if not remaining():break
        if not w.get("approved"):continue
        try:out["aux"]["news "+w["company"]]=check_news(c,n,w,t)
        except Exception as e:out["aux"]["news "+w["company"]]="failed: "+str(e)[:150]
    out["coverage"]=coverage(out)
    put(c,"last_run",{"at":stamp(t),"result":out});c.commit()
    return out

def daily_export(c,issued=None):
    """Read-only dashboard feed. Full private checkpoint remains the runner's source of truth."""
    t=time.time() if issued is None else issued
    payload={"version":1,"issued":t,"cards":cards(c),"last_run":get(c,"last_run",{}),
             "attempts":get(c,"attempts",{}),"watches":watches(c),
             "budget":[x[0] for x in c.execute("select t from budget where t>? order by t",(t-DAY,))]}
    raw=json.dumps(payload,ensure_ascii=True,separators=(",",":")).encode()
    if len(raw)>4_000_000:raise ValueError("Feed export exceeds cap")
    return raw

def import_daily(c,raw,clock=None):
    """Import trusted personal feed + ledger only; never replace legacy records or
    local snapshots. Switch hosted network routines to external-runner mode.
    No network action is performed here."""
    from collections import Counter
    t=time.time() if clock is None else clock
    if not isinstance(raw,bytes) or len(raw)>4_000_000:raise ValueError("Feed import size")
    d=json.loads(raw)
    if not isinstance(d,dict) or set(d)!={"version","issued","cards","last_run","attempts","watches","budget"} or d["version"]!=1:raise ValueError("Unsupported daily feed format")
    issued=d["issued"]
    if type(issued) not in (float,int) or not 0<issued<=t+60:raise ValueError("Invalid feed timestamp")
    prior=get(c,"external_feed",{})
    if issued<prior.get("issued",0):raise ValueError("Stale dashboard feed")
    if not isinstance(d["cards"],list) or len(d["cards"])>1500 or not isinstance(d["attempts"],dict) or len(d["attempts"])>MAX_FEEDS or not isinstance(d["watches"],list) or len(d["watches"])>MAX_FEEDS or not isinstance(d["last_run"],dict):raise ValueError("Invalid dashboard feed shape")
    for x in d["cards"]:
        if not isinstance(x,dict) or not all(k in x for k in ("kind","label","company","source","observed","reason")) or any(not isinstance(v,str) or len(v)>2000 for v in x.values()):raise ValueError("Invalid card")
        for k in ("source","seller_source","store","ownership_source","programmatic_evidence","contact_source"):
            if x.get(k):public_url(x[k])
        if x.get("bundle") and not re.fullmatch(r"(?:\d{5,15}|[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)",x["bundle"]):raise ValueError("Invalid exact app identifier")
        if x.get("person") and x["kind"]!="Official dated monetization appointment":raise ValueError("Unexpected named contact")
    if not isinstance(d["budget"],list) or len(d["budget"])>core.GLOBAL_CAP or any(type(x) not in (int,float) or not issued-DAY<x<=issued+60 for x in d["budget"]):raise ValueError("Invalid rolling budget")
    # Never decrease local accounting; repeated import is idempotent even if
    # several actual calls share an identical timestamp.
    incoming=Counter(d["budget"]);local=Counter(x[0] for x in c.execute("select t from budget where t>?",(issued-DAY,)))
    missing=list((incoming-local).elements())
    with c:
        c.executemany("insert into budget values(?)",[(x,) for x in missing])
        append_cards(c,d["cards"])
        # External source status displayed separately, no authorization or
        # local snapshot/config overwrite and no local network calls enabled.
        put(c,"external_feed",{"issued":issued,"last_run":d["last_run"],"attempts":d["attempts"],"watches":d["watches"]})
    return {"cards":len(cards(c)),"added_ledger":len(missing)}

if __name__=="__main__":
    import argparse
    from gtm_scout_tab import exclusive,private_db,backup
    from pathlib import Path
    import os
    p=argparse.ArgumentParser(description="Private Scout daily runner; no automatic scheduling or external upload.")
    p.add_argument("--db",required=True)
    p.add_argument("--run-request",help="Private Streamlit run-request JSON, consumed as one due-source check")
    p.add_argument("--run",action="store_true",help="Run one bounded due check")
    p.add_argument("--configure-reviewed",action="store_true",help="Private configuration only: enable three documented sources for runtime robots preflight, defer large Google; no requests")
    p.add_argument("--checkpoint",required=True)
    p.add_argument("--dashboard-feed",help="Optional private dashboard JSON export")
    p.add_argument("--current-ledger",action="store_true",help="Confirm this is the sole current checkpoint; no unknown later calls")
    args=p.parse_args()
    if os.environ.get("SCOUT_SHARED_REQUIRED")=="1":raise SystemExit("Shared authority configured; use python -m scout_shared --run")
    if not args.current_ledger:raise SystemExit("Explicit latest ledger confirmation required")
    path=Path(args.db)
    if Path(args.checkpoint).exists() or (args.dashboard_feed and Path(args.dashboard_feed).exists()):raise SystemExit("Choose new output paths before running")
    if not path.is_file() or path.is_symlink():raise SystemExit("Existing private Scout DB required")
    request=None
    if args.run_request:
        request_path=Path(args.run_request)
        if request_path.stat().st_size>1024:raise SystemExit("Invalid run request size")
        request=json.loads(request_path.read_bytes())
        if not isinstance(request,dict) or set(request)!={"version","requested"} or request["version"]!=1 or type(request["requested"]) not in (float,int) or not 0<request["requested"]<=time.time()+60:raise SystemExit("Invalid run request")
        args.run=True
    if args.configure_reviewed and args.run:raise SystemExit("Configure first without network; run separately after budget permits")
    with exclusive(path),private_db(path) as c:
        if args.configure_reviewed:
            current=watches(c)
            for watch in current:
                if watch["label"] in {"InMobi","PubMatic","Index Exchange"} and DOCUMENTED.get(watch["label"],())[:2]==(watch["system"],watch["url"]):
                    watch["approved"]=True;watch["status"]="Official endpoint approved for runtime preflight; not yet accessed"
                elif watch["label"]=="Google" and DOCUMENTED["Google"][:2]==(watch["system"],watch["url"]):
                    watch["approved"]=False;watch["status"]="Deferred: large feed outside current verified network bounds"
            with c:save_watches(c,current)
        # A request never forces an early retry or bypasses the rolling ledger.
        if request:
            try:already=datetime.fromisoformat(get(c,"last_run",{}).get("at","")).timestamp()>=int(request["requested"])
            except (ValueError,TypeError):already=False
            if already:args.run=False
        result=daily(c,max_checks=30) if args.run else {"status":"configured reviewed sources; export only" if args.configure_reviewed else "export only"}
        # Omit raw evidence and IDs from terminal output.
        print(json.dumps(result))
        dest=Path(args.checkpoint)
        if dest.exists():raise SystemExit("Choose a new checkpoint filename")
        fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as f:f.write(backup(c))
        if args.dashboard_feed:
            fd=os.open(Path(args.dashboard_feed),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:f.write(daily_export(c))
