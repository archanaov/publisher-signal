"""Private, server-only Scout RPC authority. Never falls back to local scanning."""
import contextlib,json,os,re,socket,sqlite3,time,uuid
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler
import gtm_scout_core as core
import gtm_scout_feed as feed

EXCLUDED={"network_limits","external_feed","run_request"}
class SharedUnavailable(ValueError):pass
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class RPC:
    def __init__(self,url,key,transport=None):
        parsed=urlsplit(url)
        if parsed.scheme!="https" or not re.fullmatch(r"[a-z0-9]{20}\.supabase\.co",parsed.hostname or "") or parsed.username or parsed.password or parsed.port or parsed.path not in ("","/") or parsed.query or parsed.fragment or not key:
            raise SharedUnavailable("Shared Scout service not configured.")
        self.url=f"https://{parsed.hostname}/rest/v1/rpc/";self.key=key;self.transport=transport
    def call(self,method,params=None):
        if not re.fullmatch(r"scout_(?:claim|read|status|precharge|save|finish|cooldown)",method):raise SharedUnavailable("Invalid Scout operation.")
        try:
            if self.transport:return self.transport(method,params or {})
            headers={"apikey":self.key,"Content-Type":"application/json"}
            # Legacy JWT server credentials also require Authorization.
            if self.key.count(".")==2:headers["Authorization"]="Bearer "+self.key
            request=Request(self.url+method,data=json.dumps(params or {},separators=(",",":")).encode(),headers=headers,method="POST")
            with build_opener(NoRedirect()).open(request,timeout=20) as response:
                data=response.read(34_000_001)
                if len(data)>34_000_000:raise ValueError("cap")
                result=json.loads(data)
                if not isinstance(result,dict):raise ValueError("shape")
                return result
        except Exception:raise SharedUnavailable("Shared Scout service unavailable; no local fallback or retry.") from None

def configuration(st=None):
    def secret(name):
        value=os.environ.get(name)
        if value:return value
        if st is not None:
            try:return st.secrets.get(name)
            except Exception:return None
        return None
    required=secret("SCOUT_SHARED_REQUIRED")
    url=secret("SCOUT_SHARED_URL");key=secret("SCOUT_SHARED_SECRET")
    if required or url or key:
        if required!="1" or not url or not key:raise SharedUnavailable("Shared Scout setup incomplete; scans disabled.")
        return RPC(url,key)
    return None

def snapshot(c):
    return {k:json.loads(v) for k,v in c.execute("select k,data from scout_state") if k not in EXCLUDED}

def hydrate(c,data):
    from gtm_scout_tab import validate_state
    checkpoint=data.get("checkpoint")
    budget=data.get("budget")
    if not isinstance(checkpoint,dict) or set(checkpoint)!={"scout_state"} or not isinstance(checkpoint["scout_state"],dict) or not isinstance(budget,list) or len(budget)>core.GLOBAL_CAP:
        raise SharedUnavailable("Invalid shared state; no scan.")
    state=checkpoint["scout_state"]
    if any(k in EXCLUDED for k in state):raise SharedUnavailable("Invalid shared state scope.")
    for k,v in state.items():validate_state(k,v)
    limits=data.get("network_limits",{})
    validate_state("network_limits",limits)
    if any(type(t) not in (float,int) or not 0<t<=time.time()+60 for t in budget):raise SharedUnavailable("Invalid shared ledger.")
    with c:
        c.execute("delete from scout_state");c.execute("delete from budget")
        c.executemany("insert into budget values(?)",[(t,) for t in budget])
        for k,v in state.items():feed.put(c,k,v)
        feed.put(c,"network_limits",limits)
    return state

def mirror(data):
    c=core.db(":memory:");feed.init(c);c.commit()
    try:hydrate(c,data)
    except BaseException:c.close();raise
    return c

class Session:
    def __init__(self,rpc,kind):
        self.rpc=rpc;self.kind=kind;self.failure=False;self.closed=False
        self.claim=rpc.call("scout_claim",{"p_owner":str(uuid.uuid4()),"p_kind":kind})
        if self.claim.get("status")!="claimed":raise SharedUnavailable("Scout "+str(self.claim.get("status","unavailable")).replace("_"," ")+". No second scan started.")
        self.token=self.claim["token"];self.generation=self.claim["generation"];self.version=self.claim["checkpoint_version"]
        self.last=self.claim["checkpoint"]["scout_state"]
    def common(self,c):
        current=snapshot(c);delta={k:v for k,v in current.items() if self.last.get(k)!=v}
        return current,dict(p_token=self.token,p_generation=self.generation,p_checkpoint={"scout_state":delta},p_checkpoint_version=self.version)
    def accepted(self,result,current,statuses):
        if result.get("status") not in statuses:
            raise SharedUnavailable("Scout "+str(result.get("status","unavailable")).replace("_"," ")+".")
        self.version=result["checkpoint_version"];self.last=current
    def precharge(self,c,host):
        if self.failure:raise SharedUnavailable("Shared authority lost; scan stopped.")
        current,payload=self.common(c);payload["p_host"]=host
        try:
            result=self.rpc.call("scout_precharge",payload)
            # Only retry a non-charged pacing response once, bounded to 4 seconds.
            if result.get("status")=="pace" and type(result.get("retry_seconds")) in (int,float) and 0<result["retry_seconds"]<=4:
                time.sleep(result["retry_seconds"]);result=self.rpc.call("scout_precharge",payload)
            self.accepted(result,current,{"charged"})
            return result["attempt_id"]
        except SharedUnavailable:
            # Host restrictions do not authorize retry. They are isolated
            # to the source; lost authority/global quota stops the run.
            if not isinstance(locals().get("result"),dict) or result.get("status") not in {"host_cap","cooldown","pace"}:self.failure=True
            raise
    def cooldown(self,attempt,sec):
        try:
            result=self.rpc.call("scout_cooldown",dict(p_attempt_id=attempt,p_token=self.token,p_generation=self.generation,p_retry_seconds=max(86400,int(sec))))
            if result.get("status")!="blocked":raise SharedUnavailable("Could not persist source cooldown.")
        except SharedUnavailable:self.failure=True;raise
    def finish(self,c,outcome):
        if self.closed:return
        current,payload=self.common(c);payload["p_outcome"]=outcome
        result=self.rpc.call("scout_finish",payload)
        self.accepted(result,current,{"finished"})
        self.closed=True

class SharedNet(core.Net):
    def __init__(self,c,session):
        super().__init__(c,set());self.session=session
    def raw(self,h,path,max_bytes=3_000_000):
        # Check local source preflight before remote charge. Remote authority
        # still charges every outgoing source request before actual network.
        if h in self.stop:raise SharedUnavailable("Source already stopped in this run.")
        started=time.monotonic()
        attempt=self.session.precharge(self.c,h)
        self.permit_deadline=started+20
        if time.monotonic()>=self.permit_deadline:raise SharedUnavailable("Shared request permit expired before dispatch.")
        try:return super().raw(h,path,max_bytes)
        except BaseException:
            row=self.c.execute("select data from scout_state where k='network_limits'").fetchone()
            state=(json.loads(row[0]) if row else {}).get(h,{})
            until=state.get("until",0)
            if until>time.time():
                seconds=until-time.time()
                self.session.cooldown(attempt,seconds)
            raise
        finally:self.permit_deadline=0

def dns_preflight(c,now=None,resolver=None):
    """Detect a likely host-wide resolver outage before charging HTTP attempts.

    Check only up to two distinct, explicitly approved, currently due seller
    hosts. A single unresolved or non-existent domain is a source-level issue,
    not proof the entire worker lacks network access. Perform no HTTP calls,
    do not weaken runtime public-IP/robots checks, and leave all due timestamps
    and source snapshots untouched when the resolver is temporarily unavailable.
    """
    now=time.time() if now is None else now
    resolver=socket.getaddrinfo if resolver is None else resolver
    state=feed.get(c,"attempts",{})
    due=[w for w in feed.watches(c) if w.get("approved") is True and now-state.get(feed.feed_id(w),{}).get("at",0)>=feed.DAY]
    hosts=[]
    for watch in due:
        try:host=core.host(feed.public_url(watch["url"],"/sellers.json"))
        except (KeyError,ValueError,TypeError):continue
        if host not in hosts:hosts.append(host)
        if len(hosts)==2:break
    if len(hosts)<2:return None
    for host in hosts:
        try:resolver(host,443,type=socket.SOCK_STREAM);return None
        except socket.gaierror as error:
            if error.errno!=socket.EAI_AGAIN:return None
        except OSError:return None
    return {"checked":[],"errors":{"Network preflight":"Temporary DNS failures on two due approved hosts. No HTTP requests started; prior baselines and due times retained."},"deferred":[w["label"] for w in due],"aux":{}}

def run(rpc):
    session=Session(rpc,"run")
    try:c=mirror(session.claim)
    except BaseException:
        try:
            rpc.call("scout_finish",dict(p_token=session.token,p_generation=session.generation,p_checkpoint={"scout_state":{}},p_checkpoint_version=session.version,p_outcome="failed"))
        except SharedUnavailable:pass
        raise
    try:
        result=dns_preflight(c)
        if result is None:
            n=SharedNet(c,session)
            result=feed.daily(c,net=n,max_checks=8)
        else:
            result["coverage"]=feed.coverage(result)
            feed.put(c,"last_run",{"at":feed.stamp(),"result":result});c.commit()
        source_coverage=result.get("coverage",feed.coverage(result))
        success=source_coverage["status"]=="verified" and not session.failure
        session.finish(c,"completed" if not session.failure and source_coverage["status"] in ("verified","no_due_sources") else "failed")
        return {"status":"completed" if success else "partial","result":result,"coverage":source_coverage}
    except BaseException:
        if not session.closed:
            try:session.finish(c,"failed")
            except SharedUnavailable:pass
        raise
    finally:c.close()

@contextlib.contextmanager
def edit(rpc,c):
    session=Session(rpc,"edit")
    try:
        hydrate(c,session.claim)
        with c:yield
        session.finish(c,"completed")
    except BaseException:
        if not session.closed:
            # Failed edit is never published, even if a lower layer made
            # several local commits. Rehydrate claimed state before release.
            try:
                hydrate(c,session.claim)
                session.finish(c,"aborted")
            except SharedUnavailable:pass
        raise

def daily_worker(rpc,*,qualify=False):
    """Unattended entry point. Scan first, then optionally use the same
    bounded, shared reservation ledger as the authenticated Run now UI.
    No fallback; no outreach sending; a partial scan never starts research.
    A missing approved provider config skips research, not the scan."""
    scan=run(rpc)
    result={"status":scan["status"],"research":{"finished":0,"status":"not_requested"}}
    if "coverage" in scan:result["coverage"]=scan["coverage"]
    if not qualify:return result
    if scan["status"]!="completed":
        result["research"]["status"]="scan_incomplete"
        return result
    from scout_auto import execute,free_ready
    if not free_ready():
        result["research"]["status"]="free_configuration_unavailable"
        return result
    try:
        c=mirror(rpc.call("scout_read"))
        try:
            automatic=execute(c,lambda:edit(rpc,c))
        finally:c.close()
        result["research"]={"finished":int(automatic["finished"]),"status":automatic["status"]}
    except (SharedUnavailable,ValueError,OSError,sqlite3.Error):
        # A lost reservation or authority is not retried. Report the scan
        # independently; no local records or provider credentials are printed.
        result["research"]["status"]="stopped_safely"
    return result

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description="Shared Scout worker. No local fallback.")
    p.add_argument("--run",action="store_true")
    p.add_argument("--qualify",action="store_true",help="Optionally draft for qualified leads; requires approved free provider configuration.")
    args=p.parse_args()
    if not args.run:raise SystemExit("Run must be requested")
    try:
        rpc=configuration()
        if rpc is None:raise SharedUnavailable("Shared Scout not configured")
        result=daily_worker(rpc,qualify=args.qualify)
        print(json.dumps(result))
        if result["status"]!="completed":raise SystemExit(1)
    except SharedUnavailable as error:raise SystemExit(str(error))
