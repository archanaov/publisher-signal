"""Private, manually triggered GTM Scout tab; never place this before app authentication."""
import contextlib
import fcntl
import hashlib
from datetime import datetime,timezone
import json
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
import gtm_scout_core as core
import gtm_scout_feed as feed

MAX_BACKUP=32_000_000
TABLES={'budget':('t',),'runs':('data',),'reviews':('id','data'),'evidence':('id','kind','url','day','data'),'scout_state':('k','data')}

def init_path():
    p=Path(os.environ.get("GTM_SCOUT_DB",str(Path.home()/".publisher_signal_private"/"gtm-scout.sqlite")))
    p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if p.is_symlink(): raise ValueError("Invalid database path")
    fd=os.open(p,os.O_CREAT|os.O_WRONLY,0o600);os.close(fd)
    os.chmod(p,0o600)
    return p

@contextlib.contextmanager
def private_db(path):
    c=core.db(path)
    feed.init(c);c.commit()
    try:
        with c:yield c
    finally:c.close()

@contextlib.contextmanager
def exclusive(path):
    with open(str(path)+".lock","a") as lock:
        os.chmod(str(path)+".lock",0o600)
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError("Another Scout operation is still active.")
        try:yield
        finally:fcntl.flock(lock,fcntl.LOCK_UN)

def latest(c):
    h=core.history(c)
    return h[-1] if h else dict(apps={},errors={},boards={},files={},at='')

def quota(c):
    return c.execute("select count(*) from budget where t>?",(time.time()-86400,)).fetchone()[0]

def check_hosts(raw):
    result=set()
    for h in raw.splitlines():
        h=h.strip().lower()
        if not h:continue
        if core.host("https://"+h)!=h:raise ValueError("Enter only reviewed exact HTTPS host names.")
        result.add(h)
    if len(result)>20:raise ValueError("At most 20 reviewed hosts.")
    return result

def backup(c):
    # Logical SQLite backup preserving actual budget ledger; bytes never leave authenticated app unless user downloads.
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp)/"backup.sqlite"
        out=sqlite3.connect(p)
        try:c.backup(out)
        finally:out.close()
        return p.read_bytes()

def validate_state(k,d):
    if k in ("watches","cards","job_watches","news_watches","chart_countries","queued_seller_links","discovery_watches","suppressed_publishers") or k.startswith(("news:","discover:")):
        if not isinstance(d,list):raise ValueError("Invalid Scout state")
    elif not isinstance(d,dict):raise ValueError("Invalid Scout state")
    if not (k in ("watches","cards","job_watches","news_watches","chart_countries","apps","attempts","aux_attempts","last_run","external_feed","queued_seller_links","completed_leads","run_request","network_limits","discovery_watches","suppressed_publishers") or re.fullmatch(r"(?:feed|news|discover):[a-f0-9]{24}",k) or re.fullmatch(r"chart:[a-z]{2}|jobs:[A-Za-z0-9_-]{1,75}",k)):raise ValueError("Unknown Scout state key")
    if k=="discovery_watches":
        if len(d)>5:raise ValueError("Discovery source cap")
        for row in d:
            if not isinstance(row,dict) or set(row)!={"url","approved"} or type(row["approved"]) is not bool:raise ValueError("Invalid discovery source")
            feed.public_url(row["url"])
    if k=="suppressed_publishers":
        if len(d)>5000 or any(not isinstance(x,str) or len(x)>250 for x in d):raise ValueError("Invalid publisher suppression")
    if k=="network_limits":
        if len(d)>core.GLOBAL_CAP:raise ValueError("Source ledger limit")
        for h,v in d.items():
            if core.host("https://"+h)!=h or not isinstance(v,dict) or set(v)!={"attempts","until"} or not isinstance(v["attempts"],list) or len(v["attempts"])>core.HOST_CAP or any(type(t) not in (float,int) or not 0<t<=time.time()+60 for t in v["attempts"]) or type(v["until"]) not in (float,int):raise ValueError("Invalid source ledger")
    if k=="completed_leads":
        if len(d)>5000:raise ValueError("Completed lead limit")
        for key,entry in d.items():
            if not re.fullmatch(r"[a-f0-9]{64}",key) or not isinstance(entry,dict) or lead_id(entry.get("card",{}))!=key:raise ValueError("Invalid completed lead")
            validate_state("cards",[entry["card"]])
            if "registered_owner_at_completion" in entry:
                owner=entry["registered_owner_at_completion"]
                if not isinstance(owner,str) or len(owner)>250 or (owner and publisher_key(owner)!=owner):
                    raise ValueError("Invalid completed lead owner snapshot")
    if k=="run_request":
        if set(d)!={"version","requested"} or d["version"]!=1 or type(d["requested"]) not in (float,int) or not 0<d["requested"]<=time.time()+60:raise ValueError("Invalid run request")
    if k=="queued_seller_links":
        if len(d)>30 or len(set(d))!=len(d):raise ValueError("Invalid queued seller links")
        for url in d:validate_seller_link(url)
    if k=="cards":
        if len(d)>1500 or any(not isinstance(x,dict) or not all(y in x for y in ("kind","company","source","observed")) for x in d):raise ValueError("Invalid card list")
        for x in d:feed.public_url(x["source"])
    if re.fullmatch(r"jobs:[A-Za-z0-9_-]{1,75}",k) and d.get("version")==2:
        required={"version","company","company_host","rows","missing"}
        provider=d.get("provider","greenhouse");region=d.get("region","global")
        if (set(d) not in (required,required|{"provider","region"})
                or (provider,region) not in {("greenhouse","global"),("lever","global"),("lever","eu")}
                or not isinstance(d["company"],str) or not 0<len(d["company"])<=250 or not feed.valid_domain(d["company_host"])
                or not isinstance(d["rows"],dict) or len(d["rows"])>3000
                or not isinstance(d["missing"],dict) or len(d["missing"])>1500):
            raise ValueError("Invalid hiring snapshot")
        token=k.split(":",1)[1]
        for ident,row in d["rows"].items():
            if not feed.valid_job_id(provider,ident) or not isinstance(row,dict) or set(row)!={"title","source","updated"} or not feed.publisher_ad_role(row["title"]):
                raise ValueError("Invalid hiring row")
            if not feed.exact_job_url(provider,region,token,ident,row["source"]):raise ValueError("Invalid hiring source")
            if provider=="lever":
                if row["updated"]!="":raise ValueError("Undated Lever record must not be assigned a posting date")
            else:
                try:datetime.fromisoformat(row["updated"])
                except (TypeError,ValueError):raise ValueError("Invalid hiring update date")
        for ident,count in d["missing"].items():
            if not feed.valid_job_id(provider,ident) or type(count) is not int or count not in (1,2):raise ValueError("Invalid hiring closure counter")
    if k.startswith("feed:"):
        if not isinstance(d.get("rows"),dict) or len(d["rows"])>feed.MAX_ROWS:raise ValueError("Invalid seller snapshot")
        for field,maximum in (("rows",feed.MAX_ROWS),("pending",feed.MAX_ROWS),("absent",feed.MAX_ABSENT_HISTORY),("pending_joins",1000)):
            values=d.get(field,{})
            if not isinstance(values,dict) or len(values)>maximum:raise ValueError("Invalid seller snapshot history")
            for key,domain in values.items():
                if not re.fullmatch(r"[a-f0-9]{64}",key) or not feed.valid_domain(domain):raise ValueError("Invalid hash or domain")
        ineligible=d.get("ineligible_history",[])
        if not isinstance(ineligible,list) or len(ineligible)>feed.MAX_ABSENT_HISTORY or any(not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{64}",key) for key in ineligible) or len(set(ineligible))!=len(ineligible) or set(ineligible)&(set(d["rows"])|set(d.get("pending",{}))|set(d.get("absent",{}))):raise ValueError("Invalid formerly public ineligible seller history")
        dates=d.get("pending_join_dates",{})
        if not isinstance(dates,dict) or not set(dates)<=set(d.get("pending_joins",{})):raise ValueError("Invalid seller join date history")
        origins=d.get("pending_join_origins",{})
        if not isinstance(origins,dict) or not set(origins)<=set(d.get("pending_joins",{})) or any(v not in ("added","changed") for v in origins.values()):raise ValueError("Invalid seller join origin history")
        for when in dates.values():
            try:
                dt=datetime.fromisoformat(when)
                if dt.tzinfo is None or not 0<dt.timestamp()<=time.time()+60:raise ValueError()
            except (TypeError,ValueError,OverflowError):raise ValueError("Invalid seller join date")

def restore(c,blob):
    """Only restore into empty local store; no reset/overwrite of prior accounting."""
    if len(blob)>MAX_BACKUP or not blob.startswith(b"SQLite format 3\x00"):raise ValueError("Invalid checkpoint")
    if any(c.execute("SELECT 1 FROM "+t+" LIMIT 1").fetchone() for t in TABLES):
        raise ValueError("Restore only into an empty Scout database; existing state cannot be overwritten.")
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp)/"uploaded.sqlite";p.write_bytes(blob)
        src=sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True)
        try:
            src.execute("PRAGMA trusted_schema=OFF")
            schema=src.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
            expected={('table',t) for t in TABLES}
            if set(schema) not in (expected, expected-{('table','scout_state')}):raise ValueError("Unexpected checkpoint tables or executable schema")
            if src.execute("PRAGMA quick_check").fetchone()[0]!='ok':raise ValueError("Checkpoint fails integrity check")
            rows={}
            for t,cols in TABLES.items():
                if ('table',t) not in set(schema):continue  # legacy V2 backup
                if tuple(x[1] for x in src.execute("PRAGMA table_info("+t+")"))!=cols:raise ValueError("Unexpected schema")
                rows[t]=src.execute("SELECT "+",".join(cols)+" FROM "+t+" LIMIT 20001").fetchall()
                if len(rows[t])>20000:raise ValueError("Checkpoint exceeds row cap")
                for row in rows[t]:
                    if t=='budget':
                        if not isinstance(row[0],(int,float)) or not 0<row[0]<=time.time()+60:raise ValueError("Invalid budget ledger")
                    else:
                        d=json.loads(row[-1])
                        if t=='scout_state':
                            if re.fullmatch(r"jobs:[A-Za-z0-9_-]{1,75}:missing",row[0]):
                                if not isinstance(d,dict) or any(not re.fullmatch(r"[1-9][0-9]*",k) or type(v) is not int or v not in (1,2) for k,v in d.items()):raise ValueError("Invalid legacy hiring closure state")
                            else:validate_state(row[0],d)
                            continue
                        if not isinstance(d,dict):raise ValueError("Invalid checkpoint data")
                        if t=='runs' and not all(k in d for k in ('apps','errors','files','boards','at')):raise ValueError("Invalid scan record")
                        if t!='runs' and not re.fullmatch(r'\d{5,12}',row[0]):raise ValueError("Invalid store ID")
            for t,items in rows.items():
                if t=="scout_state":
                    # Legacy board counters lacked an owner-bound snapshot;
                    # re-establish them only after valid subsequent reads.
                    items=[row for row in items if not re.fullmatch(r"jobs:[A-Za-z0-9_-]{1,75}:missing",row[0])]
                c.executemany("INSERT INTO "+t+" VALUES("+",".join("?" for _ in TABLES[t])+")",items)
            # Verify restored data can be rendered before the transaction commits.
            core.records(c,latest(c))
        finally:src.close()

def run_scan(c,country,seeds,limit,hosts,net=None):
    # Never automatically scan from render. One explicitly requested scan per rolling day.
    prior=core.history(c)
    if prior:
        try:
            last=core.datetime.fromisoformat(prior[-1]['at'].replace('Z','+00:00')).timestamp()
            if time.time()-last<86400:raise ValueError("Daily Scout scan already recorded. Wait 24 hours.")
        except KeyError:raise ValueError("Invalid scan checkpoint")
    return core.scan(c,country,seeds,int(limit),net=net,approved_hosts=hosts)

def validate_seller_link(raw):
    """Queue public candidates only, never fetch/approve from a form submission."""
    if not isinstance(raw,str) or len(raw)>500:raise ValueError("Invalid link")
    url=raw.strip()
    if any(ch.isspace() or ord(ch)<32 for ch in url):raise ValueError("Invalid link")
    u=urlsplit(feed.public_url(url,"/sellers.json"))
    if u.query or u.path.endswith("//sellers.json") or "%" in u.netloc or "\\" in url:raise ValueError("Invalid link")
    return "https://"+u.hostname+u.path

def seller_queue(c):
    return feed.get(c,"queued_seller_links",[])

def seller_watchlist(c):
    return feed.get(c,"external_feed",{}).get("watches") or feed.watches(c)

def queue_seller_link(c,raw):
    url=validate_seller_link(raw)
    if any(x["url"]==url for x in seller_watchlist(c)):return "already listed"
    known={x["url"] for x in seller_watchlist(c)}
    pending=[x for x in seller_queue(c) if x not in known]
    if url in pending:return "already queued"
    if len(pending)>=30:raise ValueError("Review existing links before adding more.")
    feed.put(c,"queued_seller_links",pending+[url])
    return "queued"

@contextlib.contextmanager
def change(c,p,shared=None):
    if shared is not None:
        from scout_shared import edit
        with edit(shared,c):yield
    else:
        with exclusive(p):yield
def render_seller_links(st,c,p,shared=None):
    with st.expander("Add a sellers.json link",expanded=False):
        st.caption("Paste the public link. I'll review the source before adding it to daily monitoring.")
        with st.form("scout_quick_seller_link",clear_on_submit=True):
            url=st.text_input("sellers.json link",placeholder="https://example.com/sellers.json",key="scout_pending_url")
            submitted=st.form_submit_button("Add link")
        if submitted:
            try:
                with change(c,p,shared):
                    with c:result=queue_seller_link(c,url)
                st.success("Saved for review." if result=="queued" else ("Already waiting for review." if result=="already queued" else "Already on the watchlist."))
            except (ValueError,TypeError,sqlite3.Error):st.error("Please enter the exact public HTTPS sellers.json URL (no access tokens or extra parameters).")
        watch=seller_watchlist(c)
        known={x["url"]:x for x in watch}
        pending=[u for u in seller_queue(c) if u not in known]
        if pending:
            st.markdown("**Waiting for review**")
            for u in pending:st.write(u)
            st.caption("Saved in this app; daily monitoring starts after the cloud runner verifies and accepts the source. If the app is unavailable, you can send the link in chat.")
        st.caption(f"{sum(bool(x.get('approved')) for x in watch)} approved sources · {len(watch)} watchlist candidates")
        with st.expander("View watchlist"):
            for x in watch:st.write(x["label"]+" — "+("Approved for checks" if x.get("approved") else "Needs review"))

def lead_view(x):
    """Plain-language next action; source clues never become guessed contacts."""
    kind=x["kind"]
    title=(x.get("app") or x["company"])
    if x.get("app") and x["company"]!=title:title+=" · "+x["company"]
    person=x.get("person")
    role=x.get("role") or "Ad monetization lead"
    contact=f"{person} — {role} (check current role)" if person else "Find the current ad monetization lead"
    if kind=="Official dated monetization appointment":
        start=x.get("effective_date") or x.get("effective_month","")
        signal=f"{person} announced as {role} ({x.get('publication_date','')})."
        if start:
            signal+=f" Announced start: {start} (verify actual start)."
            contact=f"{person} — incoming {role}; confirm they have started."
        elif x.get("effective_uncertain")=="yes":
            signal+=" Start date not established."
            contact=f"{person} — incoming {role}; confirm they have started."
        if x.get("scope"):signal+=" "+x["scope"]
        pitch=x.get("outreach_angle") or "Ask about their monetization priorities and where additional brand, agency and programmatic demand could improve ad yield."
        priority="Upcoming / unconfirmed appointment" if feed.appointment_pending(x) else "High · Named appointment"
    elif "opening" in kind:
        signal=f"Recruiting for {role}; no hire identified."
        if x.get("source_updated_at"):signal+=" Posting updated "+x["source_updated_at"][:10]+" (not a hiring start date)."
        elif x.get("job_timing")=="newly observed":signal+=" Newly seen in a later verified board read; publication date unknown."
        elif x.get("job_timing")=="undated baseline":signal+=" Current undated baseline; not a new hiring signal."
        pitch="Ask the existing monetization team whether they are expanding demand partnerships or improving fill and eCPMs."
        priority="Hiring · Find contact"
    elif kind in {"New exact app-domain authorization","New publisher-domain authorization"}:
        signal=f"First observed developer-domain authorization linked to {x.get('label','a demand partner')}; actual start date, per-app integration and live demand not confirmed."
        pitch="Explore whether TapMind can add distinct demand to their existing programmatic setup."
        priority="New demand signal"
        if x.get("seller_change_origin")=="changed":
            signal=f"Observed seller domain change for {x.get('label','a demand partner')}, corroborated by the current developer-domain app-ads.txt. Not proof of new onboarding, per-app integration or live demand."
            priority="Changed seller domain"
    elif kind=="New direct app-ads authorization":
        signal=x.get("reason","New public developer-domain advertising authorization; live mediation unconfirmed.")
        pitch="Confirm whether this authorization is active, then explore incremental demand on eligible existing inventory."
        priority="New app-ads.txt signal"
    elif kind=="Verified app discovery":
        signal=x.get("reason","Recent public signal and verified advertising evidence.")
        pitch="Confirm DAU or estimated MAU, traffic GEOs and current mediation before proposing a relevant TapMind opportunity."
        priority="Research candidate"
        if x.get("discovery_event")=="reported_numeric_growth":
            priority="Reported growth"
            pitch="Check whether growth translates into eligible inventory, then compare net revenue per request without increasing ad frequency."
        elif x.get("discovery_event")=="reported_launch":
            priority="Reported launch"
            pitch="Confirm launch audience and current setup, then identify an incremental-demand test that preserves the new user experience."
    elif kind=="Observed chart rise":
        signal=x.get("reason","App chart rank increased.")+" Advertising evidence is available."
        pitch="Explore improving revenue per player or user as the app grows, without increasing ad frequency."
        priority="Growth signal"
    elif kind in {"Verified recent release","Recent verified release"}:
        signal="Recently released app with advertising evidence."
        pitch="Ask how the publisher plans to scale programmatic ad revenue as the app grows."
        priority="New app"
    else:
        signal=x.get("reason","Public monetization announcement.")
        pitch="Ask how the announced change affects their ad revenue priorities and whether TapMind could complement existing partners."
        priority="Monetization news"
    # A manually reviewed first-party role source is distinct from a hire.
    # Never infer appointment/current ownership from a quoted person alone.
    if x.get("contact_hint") and x.get("contact_source") and not person:
        contact=x["contact_hint"]+" (verify role before outreach)"
    if x.get("outreach_angle"):pitch=x["outreach_angle"]
    if x.get("scope") and kind!="Official dated monetization appointment":signal+=" "+x["scope"]
    return dict(title=title,contact=contact,signal=signal,pitch=pitch,priority=priority)

def lead_id(x):
    kind=x.get("kind","")
    if kind in {"Current relevant opening (first seen)","New relevant opening (first seen)"}:kind="job opening"
    if kind in {"Verified recent release","Recent verified release"}:kind="recent release"
    parts=[kind,x.get("source",""),x.get("event",""),x.get("bundle",""),x.get("company","")]
    return hashlib.sha256(json.dumps(parts,ensure_ascii=True).encode()).hexdigest()

def publisher_key(name):
    return feed.publisher_key(name)

def completed_scope(c,x):
    """Exact registered store-to-owner links only; shared domains do not prove shared ownership."""
    registered=feed.apps(c)
    def keys(card):
        owner=publisher_key(card.get("company",""))
        bundle=card.get("bundle","")
        # Existing verified watchlist entries tie an exact store ID to its
        # named owner. Never infer ownership from a website or similar name.
        known=publisher_key((registered.get(bundle) or {}).get("company",""))
        return bundle,{v for v in (owner,known) if v}
    bundle,owners=keys(x)
    for entry in feed.get(c,"completed_leads",{}).values():
        prior,prior_owners=keys(entry["card"])
        # A completed lead belongs to the owner at completion, not a future
        # acquirer of that app. Keep the exact app held while leaving the
        # new owner's unrelated portfolio available for qualification.
        if "registered_owner_at_completion" in entry:
            prior_owners={v for v in (publisher_key(entry["card"].get("company","")),
                entry["registered_owner_at_completion"]) if v}
        if (bundle and bundle==prior) or owners.intersection(prior_owners):return True
    return False

def is_completed(c,x):
    if completed_scope(c,x):return True
    domain=(feed.apps(c).get(x.get("bundle","")) or {}).get("domain","")
    if not domain and x.get("source","").endswith("/app-ads.txt"):domain=urlsplit(x["source"]).hostname or ""
    return feed.prospect_hold(c,x.get("company",""),x.get("bundle",""),domain)
def set_completed(c,x,done):
    items=feed.get(c,"completed_leads",{})
    key=lead_id(x)
    if done:
        if key not in items and len(items)>=5000:raise ValueError("Completed archive capacity reached. Undo old entries first.")
        registered=feed.apps(c).get(x.get("bundle",""),{})
        items[key]={"card":x,"completed_at":core.now(),
                    "registered_owner_at_completion":publisher_key(registered.get("company",""))}
    else:items.pop(key,None)
    feed.put(c,"completed_leads",items)

def run_pending(c):
    request=feed.get(c,"run_request",{})
    ext=feed.get(c,"external_feed",{})
    last=(ext.get("last_run") or {}).get("at","")
    if not request:return False
    try:return datetime.fromisoformat(last).timestamp()<int(request["requested"])
    except (ValueError,TypeError):return True

def request_run(c):
    if not run_pending(c):feed.put(c,"run_request",{"version":1,"requested":time.time()})
    return feed.get(c,"run_request",{})

def render_run(st,c,p,ext,shared=None):
    if shared:
        from scout_auto import execute,summary as auto_summary
        info=getattr(shared,"last_read",{})
        status=info.get("status","idle")
        st.caption(f"Shared Scout: {status.replace('_',' ')} · {info.get('quota',quota(c))}/{core.GLOBAL_CAP} rolling attempts")
        if info.get("legacy_unknown",0)>=core.HOST_CAP:
            st.info("Historic requests have unknown per-source counts; a cautious source hold remains until those rolling charges expire.")
        blocked=status in {"running","editing","disabled"} or info.get("quota",0)>=core.GLOBAL_CAP or info.get("legacy_unknown",0)>=core.HOST_CAP
        if st.button("Run now",key="scout_run_today",disabled=blocked):
            from scout_shared import run,SharedUnavailable
            try:
                with st.spinner("Checking due sources with the shared Scout worker…"):result=run(shared)
                st.session_state["scout_shared_result"]=result["status"]
                st.session_state.pop("scout_auto_result",None)
                if result["status"]=="completed":
                    try:
                        with st.spinner("Qualifying the highest-priority unresearched leads and drafting outreach…"):
                            automatic=execute(c,lambda:change(c,p,shared))
                        st.session_state["scout_auto_result"]=automatic
                    except (SharedUnavailable,ValueError,OSError,sqlite3.Error):
                        st.session_state["scout_auto_result"]={"finished":0,"status":"Automatic research stopped safely; reserved attempts are not retried."}
                st.rerun()
            except SharedUnavailable:st.warning("Shared Scout is unavailable, already working or at its rolling limit. No duplicate scan started.")
        if st.session_state.get("scout_shared_result"):st.caption("Last requested run: "+st.session_state["scout_shared_result"])
        try:
            a=auto_summary(c)
            st.caption(f"Automatic lead research: {a['attempts']}/{a['limit']} rolling 24-hour starts, including failed attempts. Separate bounded Signal research (up to 10 general-search calls per lead; AppGoblin free quota applies). Drafts only.")
            if a["blocked"]:st.info("Automatic research is paused after a provider limit or failure.")
        except ValueError:
            st.warning("Automatic research ledger needs review; no automatic research.")
        ar=st.session_state.get("scout_auto_result")
        if ar:st.caption(f"Automatic shortlist: {ar['finished']} checked · {ar['status']}")
        return
    if ext:
        if st.button("Run today",key="scout_run_today"):
            with change(c,p,shared):
                with c:request_run(c)
            st.rerun()
        request=feed.get(c,"run_request",{})
        if run_pending(c):
            st.info("Run requested. The private daily runner is the only scanner. Download this request and give it to your runner; no scan has been started by Streamlit.")
            st.download_button("Download private run request",json.dumps(request),file_name="scout-run-request.json",mime="application/json",key="scout_run_request_download")
        elif request:st.caption("A later runner check has been imported. See last checked date; sources may still be deferred.")
    else:
        if st.session_state.get("_signal_verified"):
            st.info("Shared Scout is not configured and the private feed is unavailable. Hosted scans are disabled to protect the authoritative ledger.")
            return
        current=st.checkbox("This is the sole current private Scout ledger; no external worker is running.",key="scout_daily_ledger")
        if st.button("Run today",disabled=not current or quota(c)>=core.GLOBAL_CAP-2,key="scout_run_today"):
            try:
                with change(c,p,shared):feed.daily(c,max_checks=8)
                st.rerun()
            except (ValueError,OSError,sqlite3.Error):st.warning("Check stopped safely.")
        if quota(c)>=core.GLOBAL_CAP-2:st.caption("Rolling request budget exhausted; wait for due checks.")

def render_research(st,x,key,c=None):
    conflict=feed.registration_conflict(c,x) if c is not None else ""
    if conflict:
        st.info("Hold · "+conflict+" Review the exact app in Analyze; no outreach draft from this earlier signal.")
        return
    opened=st.button("Research",key="scout_research_"+key)
    if opened:
        st.session_state["scout_selected_research"]=key
    if st.session_state.get("scout_selected_research")!=key:return
    from scout_outreach import audience,draft_plan,recipient_focus,explicit_target,target_matches
    from datetime import date
    from scout_auto import candidate_bundle,registered_choices
    inferred=candidate_bundle(c,x,publisher_key) if c is not None else x.get("bundle","")
    def reset_poc_verification():
        # Verification must apply to the current contact fields and target;
        # editing any one of them invalidates the earlier confirmation.
        st.session_state["scout_poc_verified_"+key]=False
    choices=registered_choices(c,x,publisher_key) if c is not None else {}
    if len(choices)>1 or (choices and not inferred):
        def choose_app():
            picked=st.session_state.get("scout_registered_choice_"+key)
            if picked:
                st.session_state["scout_research_target_"+key]=picked
                reset_poc_verification()
        st.selectbox("Pick a previously verified app (or enter another exact store ID below)",
                     options=[""]+list(choices),format_func=lambda v:choices.get(v,"Select an app…"),
                     key="scout_registered_choice_"+key,on_change=choose_app)
        st.caption("Registered store ownership is a clue, not proof of current inventory or audience. Research checks the selected app again.")
    target=st.text_input("App ID or company (verify identity before outreach)",value=inferred or x.get("company",""),max_chars=250,key="scout_research_target_"+key,on_change=reset_poc_verification)
    if c is not None and (feed.prospect_hold(c,company=target,bundle=target,domain=target) or feed.prospect_hold(c,x.get("company",""),x.get("bundle",""))):
        st.info(feed.CONTACTED_LABEL+" — no draft." if feed.previously_contacted(c,target,target) or feed.previously_contacted(c,x.get("company",""),x.get("bundle","")) else "Already contacted / on hold — verify owner and timing. No draft.")
        return
    exact_target=explicit_target(target)
    # An operator-selected app inherits the original publisher or supply
    # signal only while its current registered owner/domain agrees. A
    # company-level card may still be valid for another sibling, even if
    # this previously selected bundle was transferred.
    if c is not None and exact_target:
        target_conflict=feed.registration_conflict(c,dict(x,bundle=exact_target))
        if target_conflict:
            st.info("Hold · "+target_conflict+" Select another verified app or review the new owner in Analyze; no outreach draft.")
            return
    # Confirmation belongs to a specific entered app, not just the publisher
    # lead. A sibling app must never inherit the prior app's manually entered
    # DAU or date. Aliases for the same exact ID share the same widget key.
    audience_key=key+"_"+hashlib.sha256(exact_target.encode()).hexdigest()[:20]
    with st.expander("Optional verified contact and publisher audience"):
        poc_name=st.text_input("Contact name",key="scout_poc_name_"+key,max_chars=80,on_change=reset_poc_verification)
        poc_title=st.text_input("Contact role",key="scout_poc_title_"+key,max_chars=120,on_change=reset_poc_verification)
        poc_email=st.text_input("Contact email (optional)",key="scout_poc_email_"+key,max_chars=180,on_change=reset_poc_verification)
        poc_verified=st.checkbox("I verified this person's current role and contact details",key="scout_poc_verified_"+key)
        dau=0;dau_date=None;dau_confirmed=False
        if exact_target:
            st.caption("Publisher DAU applies only to "+exact_target+". Changing apps resets this confirmation.")
            dau=st.number_input("Exact app's publisher-confirmed DAU (leave at 0 if unknown)",min_value=0,max_value=999999999,value=0,step=1,key="scout_dau_"+audience_key)
            dau_date=st.date_input("Date of publisher DAU confirmation",value=date.today(),key="scout_dau_date_"+audience_key)
            dau_confirmed=st.checkbox("I have direct publisher confirmation for this exact app's DAU",key="scout_dau_confirmed_"+audience_key)
        else:st.caption("Enter the exact app ID or official store link to supply publisher-confirmed DAU.")
        st.caption("Contact details are optional, stay in this private session, and are not sent to research services. Drafts only.")
    focus=recipient_focus(poc_title if poc_verified else "")
    requested=st.button("Research this lead",key="scout_research_go_"+key)
    if requested or (opened and bool(inferred) and target==inferred):
        st.session_state.pop("scout_research_result",None)
        from signal_engine import Desk
        from brief_cache import key as cache_key,get as cache_get,put as cache_put
        from evidence_library import Bookmarks
        try:
            with st.spinner("Checking public monetization evidence…"):
                book=Bookmarks(os.environ.get("PUBLISHER_SIGNAL_DB","publisher_signal.sqlite"))
                cache=st.session_state.setdefault("completed_briefs",{})
                revision=book.path.stat().st_mtime_ns if book.path.is_file() else 0
                k=cache_key(target,focus,True,True,revision)
                result=cache_get(cache,k)
                # Reopening a cached result must not extend its age. Use the
                # original check time (or start of a real research attempt),
                # not the time the Research button was pressed.
                checked=time.monotonic()
                if result is None:
                    result=Desk().research(target,recipient_focus=focus,deep=True,economical=True,reviewed_sources=book.find)
                    cache_put(cache,k,result,now=checked)
                else:
                    checked=cache[k][0]
                st.session_state["scout_research_result"]=(key,result,target,focus,checked)
                st.session_state["brief"]=result
        except ValueError as e:st.warning(str(e))
    record=st.session_state.get("scout_research_result")
    if not record or record[0]!=key:return
    if len(record)>2 and (record[2]!=target or record[3]!=focus):
        st.info("Research this lead again to apply the updated target or recipient focus.")
        return
    # A browser session can outlast the provider's freshness window. Do
    # not keep actionable drafts on screen indefinitely after research.
    from brief_cache import TTL
    if len(record)<5 or time.monotonic()-record[4]>TTL:
        st.info("Previous research has expired. Research this lead again before outreach.")
        return
    r=record[1]
    identity=r.get("identity") or {}
    if identity:
        st.write("Resolved: "+identity.get("app","")+" · "+identity.get("publisher",""))
        if identity.get("source"):st.link_button("Store evidence",identity["source"])
    else:st.warning("Exact app identity not verified. Enter a store ID to check app-specific inventory and mediation.")
    for error in r.get("errors",[]):st.warning(error)
    if exact_target and not target_matches(target,identity):
        st.warning("Hold · research did not resolve the requested exact app. No audience qualification or draft.")
        return
    q=audience(r,x,int(dau),dau_confirmed and bool(exact_target),dau_date)
    st.write("**Audience qualification:** "+q["status"])
    if q["dau"] is not None:st.caption(f"Publisher-confirmed DAU: {q['dau']:,} · confirmed {dau_date.isoformat()}")
    if q["mau"] is not None:st.caption(f"Estimated monthly active users: {q['mau']:,.0f} (internal estimate; not DAU)")
    st.caption("Research checked: "+datetime.fromtimestamp(time.time()-(time.monotonic()-record[4]),timezone.utc).date().isoformat()+" (UTC; check date, not metric period)")
    from scout_outreach import store_id
    if c is not None and (is_completed(c,dict(company=identity.get("publisher",""),bundle=store_id(identity))) or feed.prospect_hold(c,identity.get("publisher",""),target)):
        st.info(feed.CONTACTED_LABEL+" — no draft." if feed.previously_contacted(c,identity.get("publisher",""),store_id(identity)) else "Resolved app or publisher was already contacted / is on hold — verify owner and timing. No draft.")
        return
    if c is not None and store_id(identity):
        target_conflict=feed.registration_conflict(c,dict(x,bundle=store_id(identity)))
        if target_conflict:
            st.info("Hold · "+target_conflict+" Review the newly registered owner or domain in Analyze; no outreach draft.")
            return
    # The same publisher may acquire a fresh signal while a research panel
    # stays open. Use the authoritative feed's related events just as the
    # automatic shortlist does. A cached result cannot turn new evidence
    # into a fresh pitch or trigger an extra network request.
    if c is not None and q["exact"] and x.get("observed"):
        from scout_outreach import store_id
        from scout_auto import matching
        resolved=store_id(identity)
        current=time.time()
        start=current-(time.monotonic()-record[4])
        old={"publisher":publisher_key(x.get("company","")),"bundle":resolved,
             "at":start,"status":"ready"}
        scope=dict(x,bundle=resolved)
        related=tuple(feed.cards(c)+feed.legacy_cards(c))
        status=matching({"manual":old},scope,publisher_key,now=current,related_signals=related)
        if status is None or status.get("status")!="ready":
            from scout_outreach import upcoming_appointment
            if upcoming_appointment(x):
                st.info("No prior draft is ready: announced monetization appointment has not started or the start date is uncertain. Confirm actual start and current role before outreach.")
            else:
                st.info("New or changed Scout evidence needs a fresh review. No prior draft is ready. "
                        "If a cached result is shown, wait for its 15-minute cache to expire before using Research again.")
            return
    plan=draft_plan(r,x,q,poc_name,poc_title,poc_email,poc_verified)
    if plan["angle"] and q["exact"]:
        st.write("**Best monetization opportunity:** "+plan["angle"])
        st.caption(plan["evidence_type"])
        st.write(plan["reason"])
        if plan["capability"]:st.write("**Why TapMind fits:** "+plan["capability"]+". "+plan["capability_reason"])
        for i,url in enumerate(plan["sources"]):
            if url:st.link_button(f"Internal evidence {i+1}",url)
        if plan["alternatives"]:
            with st.expander("Other ranked opportunities"):
                for alt in plan["alternatives"]:
                    st.write(alt["angle"]+" · "+str(alt["score"]))
                    st.caption(alt["why"])
    if plan["draft_ready"]:
        if plan.get("contact_route")=="referral":
            st.info("Referral first: this verified role appears outside publisher ad monetization. The app is qualified; find the appropriate owner before sharing the detailed proposal.")
        st.success("Lead qualified; copy-ready drafts for review. Nothing is sent.")
        if plan["recipient"]:st.caption("Verified recipient supplied by you: "+plan["recipient"])
        # Draft values can change with optional POC input. Versioned widget
        # keys prevent an old draft being shown against new research.
        version=hashlib.sha256((plan["body"]+plan["linkedin"]).encode()).hexdigest()[:14]
        st.text_input("Email subject",plan["subject"],key="scout_subject_"+key+version)
        st.text_area("Email draft (review and copy)",plan["body"],height=210,key="scout_email_draft_"+key+version)
        st.text_area("LinkedIn opener (draft only)",plan["linkedin"],key="scout_research_draft_"+key+version)
        if plan["linkedin_note"]:st.caption(plan["linkedin_note"])
    else:
        st.info("No sufficiently verified app-specific monetization opener ready for outreach. "+plan["draft_reason"])
    with st.expander("Research evidence and source coverage"):
        for label,status in (r.get("coverage") or {}).items():st.write(label+": "+str(status))
        for item in r.get("evidence",[]):
            st.write(item.get("title") or item.get("kind","Public source"))
            url=item.get("url") or item.get("source")
            if url:st.link_button("Read research source",url)
    st.caption("Full result is also available in Analyze on the next rerun. Research uses the separate bounded Signal workflow (max 10 general-search requests, existing provider free-access gates), not a Scout scan.")

def render_daily_feed(st,c,p,advanced=False,shared=None):
    st.subheader("Who should I contact?")
    ext=feed.get(c,"external_feed",{})
    last=ext.get("last_run") or feed.get(c,"last_run",{})
    render_run(st,c,p,ext,shared)
    if not shared and not ext and st.session_state.get("_signal_verified") and not feed.cards(c):
        st.info("Dashboard connection pending. Your private lead data has not been loaded; this is not a report of zero new leads.")
        return
    completed=feed.get(c,"completed_leads",{})
    all_signals=list({lead_id(x):x for x in feed.cards(c)+feed.legacy_cards(c)}.values())
    updates=[x for x in all_signals if is_completed(c,x) and lead_id(x) not in completed and feed.actionable(x) and feed.fresh_signal(x)]
    all_signals=[x for x in all_signals if not is_completed(c,x)]
    opportunities=[x for x in all_signals if feed.actionable(x) and feed.fresh_signal(x)]
    archive=[x for x in all_signals if not (feed.actionable(x) and feed.fresh_signal(x))]
    from scout_auto import summary as auto_summary,matching as auto_matching,candidate_sort,candidate_bundle
    try:auto_records=auto_summary(c)["records"]
    except ValueError:auto_records={}
    app_rows=feed.apps(c)
    def safe_prepared(x):
        conflict=feed.registration_conflict(c,x,app_rows=app_rows)
        if conflict:
            return {"status":"hold","qualification":"Hold · "+conflict,
                    "draft_reason":"Review the exact app in Analyze before using any earlier outreach."}
        prepared=auto_matching(auto_records,x,publisher_key,resolved_bundle=candidate_bundle(c,x,publisher_key,app_rows=app_rows),related_signals=draft_signals,conflicted_signals=conflicted_signals,authoritative_signals=all_signals)
        if prepared and is_completed(c,dict(x,bundle=prepared.get("bundle",""))):
            return {"status":"hold","qualification":feed.CONTACTED_LABEL if feed.previously_contacted(c,x.get("company",""),prepared.get("bundle","")) else "Existing relationship / on hold","draft_reason":"Verify owner and timing; no outreach draft."}
        return prepared
    from scout_priority import evaluate
    conflicted_signals=tuple(x for x in all_signals if feed.registration_conflict(c,x,app_rows=app_rows))
    ranking_signals=tuple(x for x in opportunities if not feed.registration_conflict(c,x,app_rows=app_rows))
    draft_signals=ranking_signals+tuple(x for x in archive if (x.get("authorization_superseded_at") or x.get("closed_observed")) and not feed.registration_conflict(c,x,app_rows=app_rows))
    def assessment(x):
        bundle=candidate_bundle(c,x,publisher_key,app_rows=app_rows)
        return evaluate(x,ranking_signals,bundle=bundle,app_domain=app_rows.get(bundle,{}).get("domain",""))
    def rank(x):
        prepared=safe_prepared(x)
        return ((prepared or {}).get("status")=="ready",
                (prepared or {}).get("status") not in {"hold","error"},
                assessment(x)["score"],candidate_sort(x))
    opportunities.sort(key=rank,reverse=True)
    unique=[];publishers=set();bundles=set();related=[]
    for x in opportunities:
        pub=publisher_key(x["company"]);bundle=x.get("bundle")
        if pub in publishers or (bundle and bundle in bundles):related.append(x);continue
        publishers.add(pub)
        if bundle:bundles.add(bundle)
        unique.append(x)
    opportunities=unique
    if related:
        with st.expander(f"Related evidence for listed publishers ({len(related)})"):
            for x in related[:30]:
                st.write(lead_view(x)["title"]+" · "+x["kind"]);st.link_button("Related source",x["source"])
    if last.get("at"):
        st.caption("Last attempted: "+last["at"][:10])
        cov=last.get("result",{}).get("coverage",feed.coverage(last.get("result",{})))
        msg=f"Source coverage: {cov['checked']} valid · {cov['failed']} failed · {cov['deferred']} deferred."
        if cov["status"]=="no_valid_reads":st.warning(msg+" No valid source reads. Prior baselines retained; no new changes verified.")
        elif cov["status"]=="partial":st.warning(msg+" Partial coverage; no claims for failed sources.")
        elif cov["status"]=="no_due_sources":st.info(msg+" No due-source observations this run.")
        else:st.caption(msg)
    st.caption("Discovery checks reviewed public sources and tracked apps. A seller or hiring signal is not proof of live mediation, audience size, or available contact.")
    ready_count=sum((safe_prepared(x) or {}).get("status")=="ready" for x in opportunities)
    st.caption(f"{ready_count} qualified, draft-ready · {len(opportunities)-ready_count} candidates to qualify. Audience qualification is required before outreach.")
    if opportunities:
        for x in opportunities[:30]:
            v=lead_view(x)
            st.markdown("### "+v["title"])
            a=assessment(x)
            dates="Observed "+x["observed"][:10]
            if x.get("publication_date"):
                dates+=" · Source dated "+x["publication_date"][:10]
            if x.get("authorization_checked_at"):
                dates+=" · Authorization checked "+x["authorization_checked_at"][:10]
            st.caption(a["priority"]+" · "+v["priority"]+" | "+dates)
            st.write("**Why prioritize:** "+a["reason"])
            if not safe_prepared(x):st.caption("Next: "+a["next_action"])
            st.write("**Why now:** "+v["signal"])
            st.write("**Who to contact:** "+v["contact"])
            prepared=safe_prepared(x)
            if prepared:
                st.write("**Qualification:** "+prepared.get("qualification","Research attempt recorded; result not available."))
                if prepared.get("app"):st.caption("App checked: "+prepared["app"])
                if prepared.get("at"):st.caption("Research checked: "+datetime.fromtimestamp(prepared["at"],timezone.utc).date().isoformat()+" (UTC)")
                if prepared.get("mau") is not None:st.caption(f"Estimated MAU: {prepared['mau']:,.0f} (internal model; not DAU)")
                if prepared.get("angle"):
                    st.write("**Best opportunity:** "+prepared["angle"])
                    st.caption(prepared.get("evidence_type",""))
                    st.write(prepared.get("why",""))
                    if prepared.get("capability"):st.write("**How TapMind could help:** "+prepared["capability"])
                if prepared["status"]=="ready":
                    with st.expander("Email and LinkedIn drafts — copy and review",expanded=True):
                        version=hashlib.sha256(json.dumps([prepared["subject"],prepared["body"],prepared["linkedin"],prepared["at"]]).encode()).hexdigest()[:14]
                        st.text_input("Email subject",prepared["subject"],key="scout_auto_subject_"+lead_id(x)+version)
                        st.text_area("Email draft",prepared["body"],height=200,key="scout_auto_email_"+lead_id(x)+version)
                        st.text_area("LinkedIn draft",prepared["linkedin"],key="scout_auto_li_"+lead_id(x)+version)
                        if prepared.get("linkedin_note"):st.caption(prepared["linkedin_note"])
                else:st.info(prepared.get("draft_reason","Research pending; no automatic retry."))
                if prepared.get("sources"):
                    with st.expander("Research source provenance"):
                        for j,url in enumerate(prepared["sources"]):st.link_button(f"Internal source {j+1}",url)
            else:
                st.write("**Starting hypothesis (research to qualify):** "+v["pitch"])
                if not candidate_bundle(c,x,publisher_key,app_rows=app_rows):st.caption("Qualification question: which exact app's ad inventory and audience should we review?")
            st.link_button("See source",x["source"])
            if x.get("bundle"):
                st.caption("App ID (copy into Analyze): "+x["bundle"])
            if x.get("seller_source") or x.get("contact_source") or (x.get("programmatic_evidence") and x["programmatic_evidence"]!=x["source"]):
                with st.expander("More evidence"):
                    if x.get("seller_source"):st.link_button("Seller declaration",x["seller_source"])
                    if x.get("contact_source"):st.link_button("Role evidence",x["contact_source"])
                    if x.get("programmatic_evidence") and x["programmatic_evidence"]!=x["source"]:st.link_button("Advertising evidence",x["programmatic_evidence"])
            key=lead_id(x)
            render_research(st,x,key,c)
            if st.button("Previously contacted — review history",key="scout_contacted_"+key):
                with change(c,p,shared):
                    with c:feed.set_contacted(c,x["company"],x.get("bundle",""))
                st.rerun()
            if st.button("Already in discussion / testing — hold",key="scout_hold_"+key):
                with change(c,p,shared):
                    with c:
                        held=feed.get(c,"suppressed_publishers",[])
                        additions=[publisher_key(x["company"])]
                        if x.get("bundle"):additions.append(x["bundle"])
                        new=list(dict.fromkeys(held+additions))
                        if len(new)>5000:raise ValueError("Hold limit reached")
                        feed.put(c,"suppressed_publishers",new)
                        st.session_state.pop("scout_private_hold",None)
                st.rerun()
            if st.button("Mark done",key="scout_done_"+key):
                with change(c,p,shared):
                    with c:set_completed(c,x,True)
                st.rerun()
            st.divider()
        st.download_button("Download leads",core.export(opportunities,False),file_name="gtm-opportunities.csv",key="scout_daily_csv")
    else:st.info("No outreach opportunities in the saved feed. This does not establish that no new signals exist.")
    with st.expander(f"Completed leads ({len(completed)})"):
        for key,item in reversed(list(completed.items())):
            x=item["card"]
            st.write(lead_view(x)["title"])
            st.caption("Completed "+item["completed_at"][:10])
            if st.button("Undo",key="scout_undo_"+key):
                with change(c,p,shared):
                    with c:set_completed(c,x,False)
                st.rerun()
    if updates:
        with st.expander(f"Hold / verify owner and timing — updates for previously contacted publishers ({len(updates)})"):
            for x in updates[:30]:
                st.write(lead_view(x)["title"]+" · "+x["kind"])
                if feed.previously_contacted(c,x.get("company",""),x.get("bundle","")):
                    st.caption(feed.CONTACTED_LABEL+" — no outreach draft.")
                st.link_button("Source update",x["source"])
    with st.expander("Previously contacted — verify owner/history"):
        st.caption("Record only a publisher name or exact app ID. No private contact details; new seller changes stay visible for review, not cold outreach.")
        prior=feed.contacted(c)
        st.caption(f"{len(prior)} private history records. Showing the latest 20; search all records in the review selector below.")
        for row in reversed(prior[-20:]):
            st.write((row["owner"] or row["bundle"])+(" · "+row["bundle"] if row["owner"] and row["bundle"] else ""))
            st.caption(feed.CONTACTED_LABEL)
        with st.form("scout_history_add"):
            owner=st.text_input("Previously contacted publisher",max_chars=250)
            bundle=st.text_input("Previously contacted exact app ID (optional)",max_chars=250)
            if st.form_submit_button("Save previous contact"):
                try:
                    with change(c,p,shared):
                        with c:feed.set_contacted(c,owner,bundle.strip())
                    st.rerun()
                except ValueError:st.warning("Enter a publisher or valid exact store app ID.")
        with st.form("scout_history_batch",clear_on_submit=True):
            raw_ids=st.text_area("Paste previously contacted app IDs (one per line)",key="scout_history_batch_ids",max_chars=250_000,help="Copy only the reviewed app ID column, not an entire contact sheet. Android package IDs or numeric iOS IDs; optional app_id header. No names, emails, links or other fields.")
            confirmed=st.checkbox("These exact app IDs were previously contacted; suppress new outreach until reviewed.")
            if st.form_submit_button("Import previous contacts"):
                if not confirmed:st.warning("Confirm the reviewed IDs before saving.")
                else:
                    try:
                        with change(c,p,shared):
                            with c:result=feed.import_contacted_ids(c,raw_ids)
                        st.session_state["scout_history_import_result"]=result
                        st.rerun()
                    except ValueError:st.warning("No changes saved. Paste only reviewed exact app IDs (1–5000, within the remaining history limit).")
        result=st.session_state.pop("scout_history_import_result",None)
        if result is not None:st.success(f"Saved {result['added']} new app IDs; skipped {result['duplicates']} duplicates.")
        if prior:
            sel=st.selectbox("Review record before clearing",range(len(prior)),format_func=lambda j:(prior[j]["owner"]+" "+prior[j]["bundle"]).strip(),key="scout_history_select")
            if st.button("Clear reviewed previous contact",key="scout_history_clear"):
                with change(c,p,shared):
                    with c:feed.set_contacted(c,remove=prior[sel])
                st.rerun()
    with st.expander("Private outreach holds / existing relationships"):
        st.caption("Already in discussion, testing, live, or not a prospect: verify owner and timing. Held publishers stay out of new drafts even after a new seller signal.")
        raw=st.text_area("Publisher names, exact app IDs or developer domains (one per line)", "\n".join(feed.get(c,"suppressed_publishers",[])),key="scout_private_hold")
        if st.button("Save private outreach holds",key="scout_hold_save"):
            try:
                excluded=list(dict.fromkeys(publisher_key(n) if not re.fullmatch(r"(?:[0-9]{5,15}|[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)",n) else n for n in (x.strip() for x in raw.splitlines()) if n))
                tracked=feed.apps(c)
                domain_keys={a["domain"].casefold() for a in tracked.values() if a.get("domain")}
                excluded=list(dict.fromkeys(n.casefold() if n not in tracked and n.casefold() in domain_keys else n for n in excluded))
                if len(excluded)>5000 or any(len(n)>250 for n in excluded):raise ValueError("Hold limit")
                with change(c,p,shared):feed.put(c,"suppressed_publishers",excluded)
                st.rerun()
            except ValueError:st.warning("Invalid hold list.")
    if completed:st.caption("Completed status survives daily feed imports and is kept in the private checkpoint. Download it before a hosted reset.")
    if not shared:st.download_button("Download private SQLite checkpoint (includes completed leads)",backup(c),file_name="gtm-scout-checkpoint.sqlite",key="scout_quick_backup")
    if not advanced:return
    with st.expander(f"Unqualified research archive ({len(archive)} signals)"):
        st.caption("These are source clues, stale signals, or openings no longer listed. They are not current outreach priorities.")
        for x in archive[:30]:
            st.write(x["kind"]+" · "+(x.get("app") or x["company"]))
            st.caption(x.get("reason",""))
            if x.get("authorization_superseded_at"):st.caption(x["authorization_superseded_reason"]+" This is not proof of terminated live demand.")
            if x.get("closed_observed"):st.caption("Absent from two comparable official job-board reads (as of "+x["closed_observed"][:10]+").")
            st.link_button("Source clue",x["source"])
    w=ext.get("watches") or feed.watches(c);states=ext.get("attempts") or feed.get(c,"attempts",{})
    st.caption(f"{sum(x['approved'] for x in w)} approved / {len(w)} configured seller endpoints · {quota(c)}/{core.GLOBAL_CAP} rolling-day HTTP attempts.")
    with st.expander("Competitor watchlist and data-source status"):
        for x in w:
            detail=states.get(feed.feed_id(x),{})
            st.write({"competitor":x["label"],"ad system":x["system"] or "Review exact system domain","endpoint":x["url"],"status":detail.get("status","Not checked" if x["approved"] else x.get("status","Pending review")),"observed_count":detail.get("count"),"public_publishers":detail.get("eligible"),"added":detail.get("added"),"removed_twice":detail.get("removed"),"changed_domains":detail.get("changed"),"returning":detail.get("returning"),"bounded-out join candidates":detail.get("unretained_join_candidates",0),"unreported declarations":detail.get("unreported_declarations",0),"issue":detail.get("error",""),"documentation":x.get("documentation","")})
        raw=st.text_area("Reviewed watchlist JSON (label, url, system, approved)",json.dumps(w,indent=2),key="scout_daily_watches")
        grant=st.checkbox("I verified any enabled endpoint's published authorization, exact ad-system domain and permitted public use.",key="scout_daily_watch_review")
        if st.button("Save reviewed watchlist",disabled=not grant,key="scout_daily_save"):
            try:
                with change(c,p,shared):
                    with c:feed.save_watches(c,json.loads(raw))
                st.success("Saved.");st.rerun()
            except (ValueError,TypeError,KeyError,sqlite3.Error):st.error("Invalid watchlist; no changes saved.")
        st.caption("Unreviewed, oversized, partial or blocked endpoints never generate additions/removals. Up to 30 watches; all calls share 300-request global budget, with per-host and per-run limits, so some may be deferred.")
    with st.expander("App discovery sources and contacted publishers"):
        raw=st.text_area("Reviewed publisher and industry RSS URLs (one per line)", "\n".join(x["url"] for x in feed.get(c,"discovery_watches",[])),key="scout_discovery_urls")
        approved=st.checkbox("I have reviewed these source URLs and permitted public use",key="scout_discover_confirm")
        if st.button("Save discovery and exclusions",disabled=not approved,key="scout_discover_save"):
            try:
                urls=list(dict.fromkeys(feed.public_url(u.strip()) for u in raw.splitlines() if u.strip()))
                if len(urls)>5:raise ValueError("Maximum 5 discovery feeds")
                with change(c,p,shared):
                    with c:feed.put(c,"discovery_watches",[dict(url=u,approved=True) for u in urls])
                st.success("Saved privately. External scans require the same configuration in the authoritative runner.");st.rerun()
            except ValueError:st.warning("Invalid reviewed discovery configuration.")
    with st.expander("Approved official hiring and newsroom feeds"):
        jobs=st.text_area("Company-linked hiring boards JSON",json.dumps(feed.get(c,"job_watches",[]),indent=2),key="scout_jobs_cfg",help='Each row: company, company_url (official careers page linking the board), token, approved. Greenhouse or Lever (global/EU) is recognized from the actual link; undated initial Lever openings are baseline clues, not new hires.')
        news=st.text_area("Official publisher RSS JSON",json.dumps(feed.get(c,"news_watches",[]),indent=2),key="scout_news_cfg",help="Each row: company, url (reviewed official RSS), approved")
        countries=st.text_input("Apple charts (up to three country codes)",",".join(feed.get(c,"chart_countries",["in"])),key="scout_chart_cfg")
        r=st.checkbox("Official endpoints and source use reviewed",key="scout_aux_review")
        if st.button("Save source configuration",disabled=not r,key="scout_aux_save"):
            try:
                j,n=json.loads(jobs),json.loads(news)
                cs=list(dict.fromkeys(x.strip().lower() for x in countries.split(",") if x.strip()))
                if not isinstance(j,list) or not isinstance(n,list) or len(j)>20 or len(n)>20 or len(cs)>3 or any(not re.fullmatch("[a-z]{2}",x) for x in cs):raise ValueError("Source limit")
                if len({x["token"] for x in j})!=len(j):raise ValueError("Duplicate board token")
                for x in j:
                    feed.public_url(x["company_url"])
                    if not re.fullmatch(r"[A-Za-z0-9_-]{1,75}",x["token"]) or not x["company"]:raise ValueError("Board")
                for x in n:feed.public_url(x["url"]);assert x["company"]
                with change(c,p,shared):
                    with c:
                        feed.put(c,"job_watches",j);feed.put(c,"news_watches",n);feed.put(c,"chart_countries",cs)
                st.success("Saved.");st.rerun()
            except (ValueError,TypeError,KeyError,sqlite3.Error,AssertionError):st.error("Invalid source configuration.")
    if st.session_state.get("brief",{}).get("identity"):
        brief=st.session_state["brief"];identity=brief["identity"]
        if st.button("Watch last verified Analyze app",key="scout_add_current_app"):
            try:
                with change(c,p,shared):
                    with c:feed.add_app(c,identity,str(identity.get("store_id") or brief["input"]))
                st.success("App linked to its exact developer website.")
            except (ValueError,TypeError,KeyError):st.warning("Requires exact store identity and store-linked developer website.")
    with st.expander("Import private verified app watchlist"):
        st.download_button("Watchlist CSV template","app_id,app,publisher,store_url,developer_url,reviewed_date,verified\n",file_name="scout-app-watchlist.csv",key="scout_app_template")
        uploaded=st.file_uploader("Verified store/developer links CSV",type=["csv"],key="scout_app_watchlist")
        confirmed=st.checkbox("These are my authorized exact app and developer-site links checked on the store; no employer contact data.",key="scout_app_confirm")
        if st.button("Import verified app watchlist",disabled=not uploaded or not confirmed,key="scout_app_import"):
            try:
                with change(c,p,shared):count=feed.import_app_watchlist(c,uploaded.getvalue().decode("utf-8-sig"))
                st.success(f"Imported {count} verified app links.");st.rerun()
            except (ValueError,TypeError,KeyError,UnicodeError):st.error("Watchlist rejected. Provide the current exact store and developer link.")
    st.caption(f"{len(feed.apps(c))} exact store-linked apps tracked; seller files alone cannot enumerate their apps.")
    if shared:
        if last:
            with st.expander("Daily run details"):st.write(last.get("result",{}))
        return
    with st.expander("Import latest private daily opportunity feed"):
        packet=st.file_uploader("Daily dashboard JSON from the private runner",type=["json"],key="scout_external_feed_file")
        accept=st.checkbox("This is my trusted private runner export. The runner is the sole network worker; this dashboard is read-only for future scans.",key="scout_external_confirm")
        if st.button("Import latest opportunity feed",disabled=not packet or not accept,key="scout_external_import"):
            try:
                with change(c,p,shared):feed.import_daily(c,packet.getvalue())
                st.success("New cards and rolling budget merged. Prior BA records unchanged.");st.rerun()
            except (ValueError,TypeError,KeyError,sqlite3.Error):st.error("Import rejected; prior state unchanged.")
    if ext:st.info("External daily runner owns the network ledger. This dashboard does not run parallel scans.")
    if last:
        with st.expander("Daily run details"):st.write(last.get("result",{}))

def render_gtm_scout(st,path=None):
    st.header("GTM Scout")
    st.caption("Find new programmatic ad monetization opportunities. No manual search needed.")
    advanced=st.checkbox("Show advanced settings",value=False,key="scout_show_advanced")
    from scout_shared import configuration,mirror,SharedUnavailable
    try:shared=configuration(st)
    except SharedUnavailable:st.error("Shared Scout configuration incomplete. Scanning disabled.");return
    if shared:
        try:
            shared.last_read=shared.call("scout_read")
            c=mirror(shared.last_read)
            try:
                render_seller_links(st,c,None,shared=shared)
                render_daily_feed(st,c,None,advanced=advanced,shared=shared)
            finally:c.close()
        except (SharedUnavailable,ValueError,KeyError,sqlite3.Error):st.warning("Shared Scout is unavailable or busy. No local fallback.")
        return
    try:p=Path(path) if path else init_path()
    except (ValueError,OSError):st.error("Private Scout storage unavailable");return
    with private_db(p) as c:
        r=latest(c);records=core.records(c,r)
        render_seller_links(st,c,p)
        render_daily_feed(st,c,p,advanced=advanced)
        if not advanced:return
        with st.expander("Advanced BA qualification and prior pilot",expanded=False):
            st.write(f"{len(records)} candidates · {sum(x['gate']=='Qualified' for x in records)} qualified · {quota(c)}/{core.GLOBAL_CAP} rolling 24-hour attempted requests")
            st.caption("An install/rank or SDK clue never qualifies a publisher. Confirm portfolio DAU or web pageviews, actual ad inventory and eligible GEO. Save the private checkpoint after each change; host storage may disappear on reboot.")
            with st.expander("Scan public sources",expanded=False):
                with st.form("gtm_scout_scan"):
                    country=st.text_input("Apple store country (two letters)",r.get("country","in"),max_chars=2,key="gtm_scout_country")
                    limit=st.number_input("Chart candidates (up to 20 including seeds)",min_value=1,max_value=20,value=int(r.get("limit",10)),key="gtm_scout_limit")
                    seeds=st.text_area("Apple numeric IDs, optional :verified Greenhouse board token",r.get("seeds",""),key="gtm_scout_seeds")
                    hosts=st.text_area("Exact reviewed public seller hosts, one per line (optional)",key="gtm_scout_hosts")
                    approved=st.checkbox("I have reviewed the listed sources and authorize this bounded public-source scan; no credentials or restricted data.",key="gtm_scout_approve")
                    ledger=st.checkbox("The latest Scout checkpoint is loaded, or no previous unrecorded scan occurred in the last 24 hours.",key="gtm_scout_ledger")
                    submit=st.form_submit_button("Scan pilot",disabled=bool(feed.get(c,"external_feed",{})) or bool(st.session_state.get("_signal_verified")))
                if submit:
                    if not approved or not ledger:st.warning("Source review and current budget-checkpoint confirmations required.")
                    else:
                        try:
                            with exclusive(p):run_scan(c,country.strip().lower(),seeds,limit,check_hosts(hosts))
                            st.success("Scan saved.");st.rerun()
                        except (ValueError,OSError,sqlite3.Error):st.error("Scan unavailable, restricted or daily limit reached. No automatic retry.")
            if r.get("errors"):
                with st.expander("Source issues"):
                    st.write(r["errors"])
            with st.expander("Import authorized public evidence"):
                kind=st.selectbox("Import type",["AppGoblin","BA"],key="gtm_scout_kind")
                st.download_button("Download input template",("store_id,app_name,developer_name,source_url,as_of,release_date,sdks\n" if kind=="AppGoblin" else "id,name,publisher,source,as_of,verified,audience,quality,inventory,geo,person,roleURL,owner,route,contact\n"),file_name="scout-input.csv",key="gtm_scout_template")
                f=st.file_uploader("Evidence CSV, max 100 records",type=["csv"],key="gtm_scout_import_file")
                raw=st.text_area("Or paste evidence CSV",key="gtm_scout_import_text")
                if st.button("Import evidence",key="gtm_scout_import"):
                    try:
                        body=f.getvalue().decode("utf-8-sig") if f else raw
                        if len(body.encode())>500000:raise ValueError("CSV exceeds size cap")
                        with exclusive(p):
                            with c:core.ingest(c,{"kind":kind,"raw":body})
                        st.success("Evidence saved.");st.rerun()
                    except (ValueError,sqlite3.Error,UnicodeError):st.error("Evidence rejected. Check dated sources, schema, identifiers and verified=YES.")
            if records:
                st.dataframe([{k:d.get(k,'') for k in ('id','name','publisher','queue','gate','priority','growth','fit','confidence_of_8','checklist')} for d in records],use_container_width=True)
                selected=st.selectbox("Select a candidate for evidence and review",[d["id"] for d in records],format_func=lambda i:next(d['name'] for d in records if d['id']==i)+" · "+i,key="gtm_scout_select")
                d=next(x for x in records if x['id']==selected)
                st.write(d["checklist"]);st.write("Store:",d.get("store",""))
                with st.expander("Evidence, jobs, authorization changes"):
                    st.write({k:d.get(k) for k in ("observed","release_source","update_source","launch","update","rank","hiring","events","changes","seller_count")})
                with st.form("gtm_scout_review_"+selected):
                    v={}
                    for k,options in core.choices.items():
                        default=d.get(k,options[0]);v[k]=st.selectbox(k.title(),options,index=options.index(default) if default in options else 0,key="gtm_scout_"+selected+"_"+k)
                    for k,label in core.fields.items():
                        v[k]=st.text_input(label,str(d.get(k,"")),key="gtm_scout_"+selected+"_"+k)
                    saved=st.form_submit_button("Save BA review")
                if saved:
                    try:
                        with exclusive(p):
                            with c:core.review(c,{"id":selected,**v})
                        st.success("Review saved.");st.rerun()
                    except (ValueError,sqlite3.Error):st.error("Review rejected: checked evidence URL and qualification fields are required.")
            st.download_button("Download evidence CSV",core.export(records,False),file_name="gtm-scout-evidence.csv",key="gtm_scout_all")
            st.download_button("Download shortlist CSV",core.export(records,True),file_name="gtm-scout-shortlist.csv",key="gtm_scout_clay")
        st.download_button("Download private SQLite checkpoint",backup(c),file_name="gtm-scout-checkpoint.sqlite",key="gtm_scout_backup")
        with st.expander("Restore private checkpoint after host restart"):
            f=st.file_uploader("Latest SQLite backup (no later requests)",type=["sqlite","db"],key="gtm_scout_restore_file")
            confirm=st.checkbox("This is the latest authorized personal checkpoint, with no later unrecorded scans. Keep one active copy.",key="gtm_scout_restore_confirm")
            if st.button("Restore into empty database",disabled=not f or not confirm,key="gtm_scout_restore"):
                try:
                    with exclusive(p):
                        with c:restore(c,f.getvalue())
                    st.success("Checkpoint restored.");st.rerun()
                except (ValueError,OSError,sqlite3.Error):st.error("Restore rejected; existing data remains unchanged.")
