"""Private AppGoblin estimated install geo batch. No other provider calls."""
import csv
import datetime as dt
import hashlib
import io
import math
import os
import re
import socket
import time
import threading
from contextlib import contextmanager
from email.utils import parsedate_to_datetime
import urllib.error
import urllib.parse
import urllib.request
import json
from dataclasses import dataclass, field

BASE = "https://appgoblin.info"
MIN_INTERVAL = 2.5  # <=24 request starts/minute including errors
MAX_ROWS = 1000
MAX_REQUESTS = 1000
COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$")
SCI_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?[eE][+-]?\d+$")
FIELDNAMES = ("row", "bundle_id", "top_country", "estimated_installs",
              "share_of_comparable_tracked_country_installs_pct", "top_3_countries",
              "comparable_countries", "tracked_countries", "missing_countries",
              "window_start", "window_end_exclusive", "data_as_of",
              "status", "reason", "source_url", "metric")

class StopBatch(RuntimeError):
    """Stop immediately. Don't print exception body or auth data."""

class FreeQuotaStop(RuntimeError):
    """A request was prevented before touching the provider."""


class QuotaGate:
    """Serialize all free AppGoblin calls within this app process.

    Keep the lock until response headers have been checked. This prevents an
    overlapping request from starting while the previous one reports zero quota.
    """
    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self.lock=threading.Lock()
        self.clock=clock
        self.sleep=sleep
        self.last=None
        self.block_until=0.0
        self.reason=""

    @contextmanager
    def request(self):
        with self.lock:
            if self.clock()<self.block_until:
                raise FreeQuotaStop(self.reason)
            if self.last is not None:
                self.sleep(max(0,MIN_INTERVAL-(self.clock()-self.last)))
            self.last=self.clock()
            yield

    def observe_headers(self, headers):
        for field in ("X-RateLimit-Remaining-Day","X-RateLimit-Daily-Remaining",
                      "X-RateLimit-Remaining-Month","X-RateLimit-Monthly-Remaining"):
            if str(headers.get(field,"")).strip()=="0":
                delay=86400
                if "Month" in field:
                    now=dt.datetime.now(dt.timezone.utc)
                    first=dt.datetime(now.year+int(now.month==12),1 if now.month==12 else now.month+1,1,tzinfo=dt.timezone.utc)
                    delay=max(delay,(first-now).total_seconds()+60)
                self.block_until=max(self.block_until,self.clock()+delay)
                self.reason="Free quota exhausted; no further requests"

    def observe_error(self, error):
        if error.code not in (401,402,403,429):
            return
        delay=14400
        retry=error.headers.get("Retry-After") if error.headers else None
        if retry:
            try:delay=max(delay,float(retry))
            except (ValueError,TypeError):
                try:delay=max(delay,parsedate_to_datetime(retry).timestamp()-time.time())
                except (ValueError,TypeError,OverflowError):pass
        self.block_until=max(self.block_until,self.clock()+delay)
        self.reason=f"HTTP {error.code}; free-access review required"


SHARED_GATE=QuotaGate()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalize_id(value):
    """Return (trimmed ID, eligibility reason or None), never repair corrupted IDs."""
    raw = str(value if value is not None else "").strip()
    if not raw: return raw, "missing_id"
    if SCI_RE.fullmatch(raw): return raw, "scientific_notation_id"
    if raw.isascii() and raw.isdigit():
        if not 5 <= len(raw) <= 12 or raw.startswith("0"):
            return raw, "invalid_numeric_id"
        if re.search(r"0{5,}$", raw):
            return raw, "possible_rounded_numeric_id"
        return raw, None
    if not PACKAGE_RE.fullmatch(raw) or len(raw) > 255:
        return raw, "invalid_id"
    return raw, None


def source_url(app_id):
    return f"{BASE}/apps/{urllib.parse.quote(app_id, safe='')}"


def parse_ids(text):
    """Plain one-per-line or CSV with ID header (no pandas numeric inference)."""
    text = text.lstrip("\ufeff")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows: return []
    aliases = {"bundleid", "bundle", "package", "packageid", "storeid", "appid", "applicationid"}
    headers = [re.sub("[^a-z0-9]", "", v.lower()) for v in rows[0]]
    match = [i for i, h in enumerate(headers) if h in aliases]
    if match:
        col = match[0]
        out = [r[col] if len(r) > col else "" for r in rows[1:]]
    elif any(len(r) > 1 for r in rows):
        raise ValueError("Use one ID per line or CSV with a Bundle ID, Store ID or Package ID header.")
    else:
        out = [r[0] if r else "" for r in rows]
    if len(out) > MAX_ROWS: raise ValueError(f"Maximum {MAX_ROWS} input rows.")
    return out


def _empty(app_id, status, reason):
    return {k:"" for k in FIELDNAMES} | {
        "bundle_id": app_id, "status":status, "reason":reason,
        "source_url":source_url(app_id) if app_id else "",
        "metric":"estimated installs; NOT user traffic or ad impressions",
    }


def _as_date(value):
    if not isinstance(value, str): return None
    try: return dt.date.fromisoformat(value[:10])
    except (ValueError, TypeError): return None


def _count(value):
    if isinstance(value, bool) or not isinstance(value,(int,float)):
        return None
    if not math.isfinite(value) or value < 0: return None
    return value


def summarize_history(app_id, payload, today=None):
    """Use a shared four-complete-week window; no imputation or zero-filling."""
    if today is None: today = dt.datetime.now(dt.timezone.utc).date()
    if isinstance(payload, dict):
        payload = payload.get("data", payload.get("results", payload.get("history")))
    if not isinstance(payload, list):
        return _empty(app_id, "unavailable", "unexpected_response_shape")
    observations = {}
    countries = set()
    for row in payload:
        if not isinstance(row, dict): continue
        country = str(row.get("country") or "").upper()
        day = _as_date(row.get("week_start"))
        if not COUNTRY_RE.fullmatch(country) or country in {"ZZ","XX","EU","UN"} or not day: continue
        if day + dt.timedelta(days=7) > today: continue  # partial / future week
        countries.add(country)
        # Duplicate equal values okay. Conflicting duplicate once -> permanently invalid.
        key = country, day
        num = _count(row.get("weekly_installs"))
        if key in observations and observations[key] != num:
            observations[key] = None
        else:
            observations[key] = num
    if not observations:
        return _empty(app_id, "unavailable", "no_complete_country_weeks")
    latest = max(day for _,day in observations)
    window = [latest - dt.timedelta(days=7*i) for i in range(4)]
    before = min(window)
    result = _empty(app_id, "unavailable", "")
    result.update(data_as_of=latest.isoformat(),window_start=before.isoformat(),
                  window_end_exclusive=(latest+dt.timedelta(days=7)).isoformat(),
                  tracked_countries=len(countries))
    if (today-(latest+dt.timedelta(days=7))).days > 14:
        result["reason"] = "stale_history"; return result
    # Use only countries with four exactly aligned, valid weeks.
    totals = {}
    for country in countries:
        nums=[observations.get((country, day)) for day in window]
        if all(n is not None for n in nums):
            totals[country] = sum(nums)
    result["comparable_countries"]=len(totals)
    result["missing_countries"]=len(countries)-len(totals)
    if not totals:
        result["reason"]="no_country_with_four_comparable_weeks"; return result
    total=sum(totals.values())
    if total <= 0:
        result["reason"]="no_positive_estimated_installs"; return result
    ordered=sorted(totals.items(),key=lambda x:(-x[1], x[0]))
    top,count=ordered[0]
    result["top_3_countries"]="; ".join(f"{country}:{round(n,2)}" for country,n in ordered[:3])
    if len(ordered)==1:
        # A single observed country isn't proof of market dominance.
        result.update(top_country=top,estimated_installs=count,status="limited",
                      reason="only_one_comparable_country; share not meaningful")
        return result
    if ordered[1][1]==count:
        result.update(status="tie",reason="equal_top_estimated_installs",
                      estimated_installs=count,
                      share_of_comparable_tracked_country_installs_pct=round(100*count/total,2))
        return result
    result.update(top_country=top,estimated_installs=count,
                  share_of_comparable_tracked_country_installs_pct=round(100*count/total,2),
                  status="partial" if len(totals)<len(countries) else "estimated",
                  reason=("some_tracked_countries_lack_comparable_data; " if len(totals)<len(countries) else "")+
                         "share among comparable tracked countries only; not actual traffic")
    return result


class GeoAPI:
    def __init__(self, token, opener=None, clock=time.monotonic, sleep=time.sleep, gate=None):
        if not token or not isinstance(token,str): raise StopBatch("AppGoblin key not configured.")
        self._token=token
        self._opener=opener or urllib.request.build_opener(NoRedirect())
        self._gate=gate or (SHARED_GATE if opener is None else QuotaGate(clock,sleep))
        self.calls=0
        self.exhausted=False

    def fetch(self, app_id):
        app_id,bad=normalize_id(app_id)
        if bad: raise ValueError(bad)
        if self.exhausted or self.calls>=MAX_REQUESTS:
            raise StopBatch("Free quota/call allowance exhausted.")
        url=f"{BASE}/api/v1/apps/{urllib.parse.quote(app_id,safe='')}/country-metrics-history"
        req=urllib.request.Request(url,headers={"Authorization":"Bearer "+self._token,
            "Accept":"application/json","User-Agent":"PublisherSignalGeo/1.0"})
        try:
            with self._gate.request():
                self.calls+=1
                try:
                    with self._opener.open(req,timeout=20) as res:
                        self._gate.observe_headers(res.headers)
                        self.exhausted=self._gate.clock()<self._gate.block_until
                        raw=res.read(8_000_001)
                        if len(raw)>8_000_000: return _empty(app_id,"unavailable","oversized_response")
                        try: payload=json.loads(raw)
                        except (ValueError,UnicodeError): return _empty(app_id,"unavailable","non_json_response")
                except urllib.error.HTTPError as e:
                    self._gate.observe_error(e)
                    if e.code==404: return _empty(app_id,"unavailable","not_found")
                    self.exhausted=e.code in (401,402,403,429)
                    if self.exhausted:
                        raise StopBatch(f"Stopped on HTTP {e.code}; verify account/remaining quota.") from None
                    raise StopBatch(f"Stopped on HTTP {e.code}; no automatic retry.") from None
        except FreeQuotaStop as e:
            self.exhausted=True
            raise StopBatch(str(e)) from None
        except (TimeoutError,socket.timeout,urllib.error.URLError,OSError):
            raise StopBatch("Stopped on network failure/timeout; no automatic retry.") from None
        return summarize_history(app_id,payload)


@dataclass
class Batch:
    ids:list
    cache:dict=field(default_factory=dict)
    attempted:set=field(default_factory=set)
    halted:str=""

    def pending(self):
        return [a for a in dict.fromkeys(normalize_id(x)[0] for x in self.ids)
                if a not in self.attempted and a not in self.cache and normalize_id(a)[1] is None]

    def run(self, api, limit=100, progress=None):
        """Checkpoint every unique completed/attempted ID in session. No retry on attempted error."""
        self.halted=""
        for app_id in self.pending()[:max(0,min(int(limit),MAX_REQUESTS))]:
            if getattr(api,"exhausted",False) or getattr(api,"calls",0)>=MAX_REQUESTS:
                self.halted="Free quota/call allowance exhausted; unrequested IDs remain pending."
                break
            self.attempted.add(app_id)
            try:
                self.cache[app_id]=api.fetch(app_id)
            except StopBatch as e:
                self.cache[app_id]=_empty(app_id,"stopped","request not completed; manual review")
                self.halted=str(e); break
            if progress: progress(len(self.attempted),len(self.attempted)+len(self.pending()))
        return self.rows()

    def rows(self):
        out=[]
        for i,raw in enumerate(self.ids,start=1):
            app_id,bad=normalize_id(raw)
            record=(_empty(app_id,"invalid",bad) if bad else
                    self.cache.get(app_id,_empty(app_id,"pending","not requested")))
            out.append(dict(record,row=i,bundle_id=app_id))
        return out


def csv_bytes(rows):
    out=io.StringIO(newline="")
    w=csv.DictWriter(out,fieldnames=FIELDNAMES,extrasaction="ignore")
    w.writeheader()
    # Guard against formula injection in invalid uploaded strings.
    for row in rows:
        safe={k:("'"+v if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v)
              for k,v in row.items()}
        w.writerow(safe)
    return out.getvalue().encode("utf-8-sig")


# Durable checkpoints, stored in the private app server filesystem only.
# They intentionally contain only IDs, statuses and aggregate result fields.
import sqlite3
import uuid
from pathlib import Path

class Checkpoint:
    LEASE_SECONDS = 120
    def __init__(self,path=None):
        if path is None:
            path=os.environ.get("GEO_CHECKPOINT_DB") or str(Path.home()/".publisher_signal_private"/"geo.sqlite3")
        self.path=Path(path)
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.path.is_symlink(): raise ValueError("Checkpoint database must not be a symlink")
        if not self.path.exists():
            try:
                fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                os.close(fd)
            except FileExistsError: pass
        os.chmod(self.path,0o600)
        self._init()

    def _db(self):
        con=sqlite3.connect(self.path,timeout=10)
        con.execute("PRAGMA busy_timeout=10000")
        return con

    def _init(self):
        with self._db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS batches(
                digest TEXT PRIMARY KEY, ids_json TEXT NOT NULL, updated REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS attempts(
                digest TEXT NOT NULL, id TEXT NOT NULL, phase TEXT NOT NULL,
                result_json TEXT, started REAL NOT NULL,
                PRIMARY KEY(digest,id));
            CREATE TABLE IF NOT EXISTS geo_lock(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                owner TEXT, until_ts REAL NOT NULL DEFAULT 0,
                last_start REAL NOT NULL DEFAULT 0);
            INSERT OR IGNORE INTO geo_lock(singleton,until_ts,last_start) VALUES(1,0,0);
            """)

    def start(self,ids):
        if len(ids)>MAX_ROWS: raise ValueError("Too many input rows")
        ids=[normalize_id(x)[0] for x in ids]
        digest=hashlib.sha256(json.dumps(ids).encode()).hexdigest()
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO batches VALUES(?,?,?)",(digest,json.dumps(ids),time.time()))
            db.execute("UPDATE batches SET updated=? WHERE digest=?",(time.time(),digest))
        return digest

    def latest(self):
        with self._db() as db:
            row=db.execute("SELECT digest FROM batches ORDER BY updated DESC LIMIT 1").fetchone()
        return row[0] if row else None

    def load(self,digest):
        if not digest: return None
        with self._db() as db:
            row=db.execute("SELECT ids_json FROM batches WHERE digest=?",(digest,)).fetchone()
            entries=db.execute("SELECT id,phase,result_json FROM attempts WHERE digest=?",(digest,)).fetchall()
        if not row:return None
        b=Batch(json.loads(row[0]))
        for app_id,phase,record in entries:
            b.attempted.add(app_id)
            if phase=="done" and record:
                b.cache[app_id]=json.loads(record)
            else:
                b.cache[app_id]=_empty(app_id,"manual_review",
                      "request may have started before interruption; never retried automatically")
        return b

    def acquire(self,owner):
        now=time.time()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            cur=db.execute("UPDATE geo_lock SET owner=?,until_ts=? WHERE singleton=1 AND (owner IS NULL OR until_ts<=?)",
                 (owner,now+self.LEASE_SECONDS,now))
            return cur.rowcount==1

    def release(self,owner):
        with self._db() as db:
            db.execute("UPDATE geo_lock SET owner=NULL,until_ts=0 WHERE singleton=1 AND owner=?",(owner,))

    def claim(self,digest,app_id,owner):
        """Commit an in-flight record BEFORE any provider call. Primary key is dedup guard."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT owner,until_ts,last_start FROM geo_lock WHERE singleton=1").fetchone()
            now=time.time()
            if not row or row[0]!=owner or row[1]<now:
                raise StopBatch("Checkpoint run lease expired; reconnect and resume only pending IDs.")
            cur=db.execute("INSERT OR IGNORE INTO attempts(digest,id,phase,result_json,started) VALUES(?,?, 'inflight',NULL,?)",
                  (digest,app_id,now))
            if not cur.rowcount:return None
            db.execute("UPDATE batches SET updated=? WHERE digest=?",(now,digest))
            db.execute("UPDATE geo_lock SET until_ts=?,last_start=? WHERE singleton=1",
                 (now+self.LEASE_SECONDS,max(now,row[2]+MIN_INTERVAL)))
            return max(0,row[2]+MIN_INTERVAL-now)

    def finish(self,digest,app_id,result):
        # Explicit projection prevents accidental storage of raw details.
        clean={k:result.get(k,"") for k in FIELDNAMES if k!="row"}
        if any(not isinstance(v,(str,int,float,bool,type(None))) for v in clean.values()):
            raise ValueError("Checkpoint can store aggregate scalars only")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE attempts SET phase='done',result_json=? WHERE digest=? AND id=? AND phase='inflight'",
                       (json.dumps(clean,allow_nan=False),digest,app_id))
            db.execute("UPDATE batches SET updated=? WHERE digest=?",(time.time(),digest))

    def run(self,digest,api,limit=25,progress=None):
        """Bounded synchronous chunk. Claim -> call -> atomic summary; never retries in-flight."""
        owner=uuid.uuid4().hex
        if not self.acquire(owner):return "Another chunk is running or interrupted; wait up to two minutes before resume."
        halt=""
        try:
            b=self.load(digest)
            if b is None: raise ValueError("Unknown checkpoint")
            for app_id in b.pending()[:min(max(0,int(limit)),50)]:
                if getattr(api,"exhausted",False) or getattr(api,"calls",0)>=MAX_REQUESTS:
                    halt="Free allowance exhausted; never-requested IDs remain pending.";break
                wait=self.claim(digest,app_id,owner)
                if wait is None:continue
                if wait:time.sleep(wait)
                try:
                    record=api.fetch(app_id)
                except StopBatch as e:
                    self.finish(digest,app_id,_empty(app_id,"manual_review",
                        "request may have started; no automatic retry"))
                    halt=str(e);break
                self.finish(digest,app_id,record)
                if progress:
                    b=self.load(digest)
                    progress(len(b.attempted),len(b.attempted)+len(b.pending()))
        finally:
            self.release(owner)
        return halt

    def import_csv(self,text):
        """Restore a prior CSV download, labeling saved summaries as imported not reverified."""
        reader=csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
        if not reader.fieldnames or set(reader.fieldnames)!=set(FIELDNAMES):
            raise ValueError("Not a compatible geo-results CSV")
        rows=list(reader)
        if len(rows)>MAX_ROWS:raise ValueError("Too many checkpoint rows")
        if any(r.get("row")!=str(i) for i,r in enumerate(rows,start=1)):
            raise ValueError("Checkpoint row numbering is invalid")
        ids=[]; seen={}; imported={}
        statuses={"pending","invalid","unavailable","estimated","limited","partial","tie","stopped","manual_review"}
        for r in rows:
            app_id,bad=normalize_id(r.get("bundle_id"))
            ids.append(app_id)
            status=r.get("status")
            if status not in statuses: raise ValueError("Unrecognized checkpoint status")
            if bad:
                if status!="invalid":raise ValueError("Invalid bundle ID in checkpoint")
                continue
            if status=="invalid": raise ValueError("Unexpected invalid status in checkpoint")
            compare={k:r.get(k,"") for k in FIELDNAMES if k!="row"}
            if app_id in seen and compare!=seen[app_id]:
                raise ValueError("Conflicting duplicate results in checkpoint")
            seen[app_id]=compare
            if status=="pending":continue
            result=_empty(app_id,"manual_review" if status=="stopped" else status,"")
            for k in ("top_country","estimated_installs","share_of_comparable_tracked_country_installs_pct",
                      "top_3_countries","comparable_countries","tracked_countries","missing_countries",
                      "window_start","window_end_exclusive","data_as_of"):
                result[k]=r.get(k,"")
            # Imported aggregate values stay visibly provenance-labeled, never claimed as fresh evidence.
            result["reason"]=(r.get("reason") or "")+"; restored from user-downloaded CSV, not revalidated"
            imported[app_id]=result
        digest=self.start(ids)
        # Never overwrite local attempts, including uncertain in-flight claims.
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            for app_id,result in imported.items():
                db.execute("INSERT OR IGNORE INTO attempts VALUES(?,?, 'done',?,?)",
                             (digest,app_id,json.dumps(result),time.time()))
        return digest

    def export(self,digest):
        b=self.load(digest)
        if b is None:raise ValueError("Unknown checkpoint")
        return csv_bytes(b.rows())


def render_geo_tab(st,token=None):
    """Private gated UI. Explicit chunks only; SQLite persists across browser reconnect."""
    st.header("Estimated app install geography")
    st.caption("AppGoblin estimated recent installs, not actual active-user traffic or ad impressions.")
    if token is None and os.environ.get("APPGOBLIN_FREE_APPROVED")=="1":
        token=os.environ.get("APPGOBLIN_API_KEY")
    try: cp=Checkpoint()
    except (OSError,sqlite3.Error,ValueError):
        st.error("Private checkpoint storage unavailable; no live requests will run.");return
    restore=st.file_uploader("Restore previously downloaded geo results CSV (optional)",type=["csv"],key="geo_checkpoint_restore")
    if restore:
        confirmed=st.checkbox("This backup is from after the last executed chunk, with no subsequent unrecorded calls.",key="geo_checkpoint_latest_confirm")
    else:
        confirmed=False
    if restore and st.button("Restore checkpoint",disabled=not confirmed,key="geo_checkpoint_restore_button"):
        try:
            st.session_state["geo_digest"]=cp.import_csv(restore.getvalue().decode("utf-8-sig"))
            st.success("Checkpoint restored. Saved results will not be fetched again.")
        except (ValueError,UnicodeError,sqlite3.Error):
            st.error("Checkpoint incompatible or invalid; nothing restored.")
    source=st.file_uploader("New CSV bundle ID list (optional)",type=["csv","txt"],key="geo_batch_input")
    typed=st.text_area("Or enter new IDs, one per line",key="geo_batch_text")
    if source or typed:
        try:
            ids=parse_ids(source.getvalue().decode("utf-8-sig") if source else typed)
            if ids and st.button("Load new list / reopen matching checkpoint",key="geo_checkpoint_start"):
                st.session_state["geo_digest"]=cp.start(ids)
        except (ValueError,UnicodeError):
            st.error("Invalid bundle input.")
    digest=st.session_state.get("geo_digest") or cp.latest()
    b=cp.load(digest)
    if not b: return
    st.session_state["geo_digest"]=digest
    st.write(f"{len(b.ids)} input rows · {len(b.attempted)} distinct IDs attempted · {len(b.pending())} valid unique IDs never requested.")
    st.caption("Each ID checkpoints before and after its request. Interrupted or uncertain requests require manual review and are never retried. The server's local file survives browser reconnect but can disappear on host restart; download a checkpoint after each chunk. Only restore a CSV made after the last executed chunk. A stale backup cannot prove that its pending IDs were never requested.")
    size=st.select_slider("Unique IDs in next explicit chunk",options=[5,10,25,50],value=25,key="geo_batch_limit")
    if st.button("Run / resume never-requested IDs",disabled=not token or not b.pending(),key="geo_batch_run"):
        if not token:return
        bar=st.progress(0)
        def progress(done,total):bar.progress(min(1,done/max(1,total)))
        try:
            halt=cp.run(digest,GeoAPI(token),size,progress)
            if halt:st.warning(halt)
        except (OSError,sqlite3.Error,ValueError,StopBatch):
            st.warning("Chunk interrupted. In-flight ID needs manual review; untouched IDs remain available.")
        b=cp.load(digest)
    if b:
        st.dataframe(b.rows(),use_container_width=True)
        st.download_button("Download results / backup checkpoint CSV",cp.export(digest),
            file_name="app_install_geography_checkpoint.csv",mime="text/csv",key="geo_batch_download")
