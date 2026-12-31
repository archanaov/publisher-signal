"""Direct, baseline-first app-ads.txt observations for exact tracked domains.
No guessed domains, raw account IDs, provider calls, or separate network quota.
The sole Scout Net performs robots/restriction, MIME, framing and ledger checks.
"""
import hashlib,re,time
from urllib.parse import urlsplit
STATE="appads_v1"
DAY=86400
MAX_ROWS=2000
MAX_STORED=20000
MAX_DOMAINS=150
MAX_BYTES=1_000_000

def groups(c,feed):
    from scout_discovery import store_key
    out={}
    for ident,a in feed.apps(c).items():
        try:
            host=a["domain"]
            if feed.prospect_hold(c,a["company"],ident,host):continue
            if not feed.valid_domain(host) or urlsplit(feed.public_url(a["website"])).hostname!=host:continue
            if store_key(feed.public_url(a["store"]))!=ident or not a.get("app") or not a.get("company"):continue
            out.setdefault(host,[]).append((ident,a))
        except (ValueError,TypeError,KeyError):continue
    return out

def state(c,feed):
    all_aux=feed.get(c,"aux_attempts",{})
    v=all_aux.get(STATE,{"version":1,"domains":{}})
    if not isinstance(v,dict) or v.get("version")!=1 or not isinstance(v.get("domains"),dict) or len(v["domains"])>MAX_DOMAINS:
        raise ValueError("Invalid direct app-ads ledger")
    total=0
    for h,s in v["domains"].items():
        if not feed.valid_domain(h) or not isinstance(s,dict) or type(s.get("attempted")) not in (int,float) or not s["attempted"]>0:
            raise ValueError("Invalid app-ads snapshot")
        if not isinstance(s.get("rows"),dict) or not isinstance(s.get("seen"),list) or len(s["rows"])>MAX_ROWS:
            raise ValueError("Invalid app-ads baseline")
        if any(not isinstance(k,str) or not re.fullmatch(r"[a-f0-9]{64}",k) or not isinstance(vv,list) or len(vv)!=2 or not feed.valid_domain(vv[0]) or vv[1] not in ("DIRECT","RESELLER") for k,vv in s["rows"].items()):
            raise ValueError("Invalid app-ads row")
        if any(not isinstance(k,str) or not re.fullmatch(r"[a-f0-9]{64}",k) for k in s["seen"]) or len(s["seen"])!=len(set(s["seen"])):
            raise ValueError("Invalid app-ads account history")
        total+=len(s["rows"])+len(s["seen"])
    if total>MAX_STORED:raise ValueError("Direct app-ads ledger full")
    return v

def save(c,feed,v):
    a=feed.get(c,"aux_attempts",{});a[STATE]=v;feed.put(c,"aux_attempts",a)

def parse(body,feed,core):
    rows={}
    for line in core.ads(body):
        system,account,rel=line.split(" ")
        key=feed.ident_key(system,account)
        if key in rows and rows[key]!=[system,rel]:raise ValueError("Conflicting authorization relationship")
        rows[key]=[system,rel]
        if len(rows)>MAX_ROWS:raise ValueError("Direct app-ads row cap")
    return rows

def company_key(value):
    s=re.sub(r"\b(?:inc|llc|ltd|limited|gmbh|corp|corporation|co)\b","",value.lower())
    return " ".join(re.findall(r"\w+",s))

def emit(c,host,owners,rows,added,now,feed):
    all_owners=[(i,a) for i,a in feed.apps(c).items() if a.get("domain")==host]
    keys={company_key(a["company"]) for _,a in all_owners}
    if len(all_owners)!=len(owners):return 0
    # Shared domain across distinct registered publishers is too ambiguous.
    if len(keys)!=1 or "" in keys:return 0
    first=owners[0][1];unique=len(owners)==1
    ident=owners[0][0] if unique else ""
    src="https://"+host+"/app-ads.txt"
    existing=feed.cards(c)
    # Re-additions and concurrent seller-lane evidence for the same exact
    # account/domain need not create another direct card.
    old={x.get("event") for x in existing if x.get("source")==src and x.get("kind") in {"New exact app-domain authorization","New publisher-domain authorization","New direct app-ads authorization"}}
    cards=[]
    for k in sorted(added-old)[:25]:
        system,rel=rows[k]
        cards.append(feed.make_card("New direct app-ads authorization",system,first["company"],src,feed.stamp(now),
                app=first["app"] if unique else "",bundle=ident,store=first["store"] if unique else "",
                event=k,relationship=rel,programmatic_evidence=src,
                scope="Developer-domain authorization; may cover multiple apps. Live demand/mediation, exact app usage and volume are unverified.",
                reason=f"First observed {rel} authorization for {system} in the public developer-domain app-ads.txt compared with an earlier complete snapshot. Actual start date is unknown."))
    feed.append_cards(c,cards);return len(cards)

def read(c,net,host,now,feed,core):
    """Shared read for independent checks AND seller joins, not repeated within
    a rolling day; a same-day complete result can serve another seller join."""
    known=groups(c,feed)
    if host not in known:raise ValueError("Not an exact tracked developer domain")
    v=state(c,feed);domains=v["domains"];old=domains.get(host)
    if old and now-old["attempted"]<DAY:
        return old["rows"] if old.get("status") in {"baseline","compared"} else None
    if len(domains)>=MAX_DOMAINS and old is None:raise ValueError("Direct app-ads domain limit")
    snapshot=dict(old or {"rows":{},"seen":[]})
    snapshot.update(attempted=now,status="in-flight")
    domains[host]=snapshot;save(c,feed,v);c.commit()
    src="https://"+host+"/app-ads.txt"
    try:
        body=net.get(src,MAX_BYTES) if isinstance(net,core.Net) else net.get(src)
        current=parse(body,feed,core)
        previous=snapshot["rows"]
        if previous and len(previous)>=10 and len(current)<len(previous)*0.75:
            raise ValueError("Large contraction; prior baseline retained")
        seen=set(snapshot["seen"]);added=set(current)-seen if previous else set()
        union=seen|set(current)
        total=sum(len(x["rows"])+len(x["seen"]) for h,x in domains.items() if h!=host)+len(current)+len(union)
        if total>MAX_STORED:raise ValueError("Direct app-ads history limit; prior baseline retained")
        changed=sum(k in previous and previous[k]!=row for k,row in current.items())
        with c:
            if previous:feed.retire_authorizations(c,src,current,feed.stamp(now))
            count=emit(c,host,known[host],current,added,now,feed)
            snapshot.update(rows=current,seen=sorted(union),status="compared" if previous else "baseline",
                            observed=now,added=len(added),reported=count,relationship_changes=changed)
            save(c,feed,v)
        return current
    except (ValueError,OSError,TimeoutError):
        snapshot["status"]="failed";save(c,feed,v);c.commit()
        raise

def check_due(c,net,now,feed,core):
    v=state(c,feed);known=groups(c,feed)
    # Fair rotation: oldest attempt first, never retry within a rolling day.
    candidates=sorted((h for h in known if now-v["domains"].get(h,{}).get("attempted",0)>=DAY),
                      key=lambda h:(v["domains"].get(h,{}).get("attempted",0),h))
    used=c.execute("select count(*) from budget where t>?",(time.time()-DAY,)).fetchone()[0]
    remaining=min(core.GLOBAL_CAP-used,core.RUN_CAP-getattr(net,"run_count",0))
    cap=min(4,max(0,(remaining-8)//2))
    # Leave enough raw request slots for charts/jobs/news; normally two
    # snapshots, four only if there is ample remaining allowance.
    if remaining<24:cap=min(cap,2)
    out={"checked":[],"failed":[],"deferred":[]}
    for host in candidates:
        if len(out["checked"])+len(out["failed"])>=cap:
            out["deferred"].append(host);continue
        limits=feed.get(c,"network_limits",{}).get(host,{})
        if limits.get("until",0)>time.time() or sum(t>time.time()-DAY for t in limits.get("attempts",[]))>=core.HOST_CAP-1:
            out["deferred"].append(host);continue
        used=c.execute("select count(*) from budget where t>?",(time.time()-DAY,)).fetchone()[0]
        if used>=core.GLOBAL_CAP-9 or getattr(net,"run_count",0)>=core.RUN_CAP-9:
            out["deferred"].append(host);continue
        try:
            result=read(c,net,host,now,feed,core)
            if result is not None:out["checked"].append(host)
            else:out["failed"].append(host)
        except Exception:out["failed"].append(host)
    return {**out,"scope":"Tracked exact developer domains only; baseline/authorizations, not live partnerships"}
