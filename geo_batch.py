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
    def __init__(self, token, opener=None, clock=time.monotonic, sleep=time.sleep):
        if not token or not isinstance(token,str): raise StopBatch("AppGoblin key not configured.")
        self._token=token
        self._opener=opener or urllib.request.build_opener(NoRedirect())
        self._clock=clock; self._sleep=sleep; self._last=None
        self.calls=0
        self.exhausted=False

    def fetch(self, app_id):
        app_id,bad=normalize_id(app_id)
        if bad: raise ValueError(bad)
        if self.exhausted or self.calls>=MAX_REQUESTS:
            raise StopBatch("Free quota/call allowance exhausted.")
        if self._last is not None:
            self._sleep(max(0,MIN_INTERVAL-(self._clock()-self._last)))
        self._last=self._clock()
        self.calls+=1
        url=f"{BASE}/api/v1/apps/{urllib.parse.quote(app_id,safe='')}/country-metrics-history"
        req=urllib.request.Request(url,headers={"Authorization":"Bearer "+self._token,
            "Accept":"application/json","User-Agent":"PublisherSignalGeo/1.0"})
        try:
            with self._opener.open(req,timeout=20) as res:
                # Never follow redirects with authorization header.
                raw=res.read(8_000_001)
                if len(raw)>8_000_000: return _empty(app_id,"unavailable","oversized_response")
                for name in ("X-RateLimit-Remaining-Day","X-RateLimit-Daily-Remaining",
                             "X-RateLimit-Remaining-Month","X-RateLimit-Monthly-Remaining"):
                    v=res.headers.get(name)
                    if v is not None and v.strip()=="0": self.exhausted=True
                try: payload=json.loads(raw)
                except (ValueError,UnicodeError): return _empty(app_id,"unavailable","non_json_response")
        except urllib.error.HTTPError as e:
            # Never include body/error headers in logs. 404 is a legitimate miss.
            if e.code==404: return _empty(app_id,"unavailable","not_found")
            if e.code in (401,402,403,429):
                raise StopBatch(f"Stopped on HTTP {e.code}; verify account/remaining quota.") from None
            raise StopBatch(f"Stopped on HTTP {e.code}; no automatic retry.") from None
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


def render_geo_tab(st, token=None):
    """Call from the existing passphrase-gated Streamlit app only.
    Pass approved token from existing config (or APPGOBLIN_API_KEY env); never display it.
    No data upload or cache outside private session, no public repo input/output.
    """
    st.header("Estimated app install geography")
    st.caption("AppGoblin's estimated installs by country, not actual active-user traffic or ad impressions. Last four complete available weeks; missing or stale geography is not guessed.")
    if token is None and os.environ.get("APPGOBLIN_FREE_APPROVED")=="1":
        token=os.environ.get("APPGOBLIN_API_KEY")
    upload=st.file_uploader("CSV bundle IDs, optional",type=["csv","txt"],key="geo_batch_input")
    typed=st.text_area("Or enter bundle IDs, one per line",key="geo_batch_text")
    try:
        text=upload.getvalue().decode("utf-8-sig") if upload else typed
        ids=parse_ids(text)
    except (ValueError,UnicodeError) as e:
        st.error(str(e)); return
    if not ids: return
    digest=hashlib.sha256(json.dumps(ids).encode()).hexdigest()
    old=st.session_state.get("geo_batch_state")
    if not old or old[0]!=digest:
        st.session_state["geo_batch_state"]=(digest,Batch(ids))
    batch=st.session_state["geo_batch_state"][1]
    st.write(f"{len(ids)} input rows · {len(batch.attempted)} unique IDs attempted · {len(batch.pending())} valid unique IDs remaining")
    st.caption("Results stay in this browser session; download CSV after a batch. If a runtime restarts, completed results otherwise cannot be recovered. The parent app can supply a private checkpoint store if approved.")
    limit=st.select_slider("Unique IDs in next batch",options=[5,25,50,100,200,500,1000],value=25,key="geo_batch_limit")
    if st.button("Run / resume next batch",disabled=not token or not batch.pending(),key="geo_batch_run"):
        if not token: st.error("AppGoblin API not configured.");return
        # Respect the persistent per-session rate pacing across batch starts, including short batches.
        if st.session_state.get("geo_batch_last_call"):
            time.sleep(max(0,MIN_INTERVAL-(time.monotonic()-st.session_state["geo_batch_last_call"])))
        api=GeoAPI(token)
        bar=st.progress(0)
        def progress(done,total): bar.progress(min(1,done/max(1,total)))
        batch.run(api,limit,progress)
        if api._last is not None: st.session_state["geo_batch_last_call"]=api._last
    if batch.halted: st.warning(batch.halted)
    rows=batch.rows()
    st.dataframe(rows,use_container_width=True)
    st.download_button("Download geo results CSV",csv_bytes(rows),
        file_name="app_install_geography.csv",mime="text/csv",key="geo_batch_download")
