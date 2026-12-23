"""Private, manually triggered GTM Scout tab; never place this before app authentication."""
import contextlib
import fcntl
import json
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path
import gtm_scout_core as core

MAX_BACKUP=8_000_000
TABLES={'budget':('t',),'runs':('data',),'reviews':('id','data'),'evidence':('id','kind','url','day','data')}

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
            if set(schema)!={('table',t) for t in TABLES}:raise ValueError("Unexpected checkpoint tables or executable schema")
            if src.execute("PRAGMA quick_check").fetchone()[0]!='ok':raise ValueError("Checkpoint fails integrity check")
            rows={}
            for t,cols in TABLES.items():
                if tuple(x[1] for x in src.execute("PRAGMA table_info("+t+")"))!=cols:raise ValueError("Unexpected schema")
                rows[t]=src.execute("SELECT "+",".join(cols)+" FROM "+t+" LIMIT 20001").fetchall()
                if len(rows[t])>20000:raise ValueError("Checkpoint exceeds row cap")
                for row in rows[t]:
                    if t=='budget':
                        if not isinstance(row[0],(int,float)) or not 0<row[0]<=time.time()+60:raise ValueError("Invalid budget ledger")
                    else:
                        d=json.loads(row[-1])
                        if not isinstance(d,dict):raise ValueError("Invalid checkpoint data")
                        if t=='runs' and not all(k in d for k in ('apps','errors','files','boards','at')):raise ValueError("Invalid scan record")
                        if t!='runs' and not re.fullmatch(r'\d{5,12}',row[0]):raise ValueError("Invalid store ID")
            for t,items in rows.items():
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

def render_gtm_scout(st,path=None):
    st.header("GTM Scout")
    st.caption("Private publisher opportunity and qualification workflow. iOS chart discovery, approved public seller files, job-board signals and offline BA evidence. No AppGoblin API or people-search calls; no automatic crawling.")
    try:p=Path(path) if path else init_path()
    except (ValueError,OSError):st.error("Private Scout storage unavailable");return
    with private_db(p) as c:
        r=latest(c);records=core.records(c,r)
        st.write(f"{len(records)} candidates · {sum(x['gate']=='Qualified' for x in records)} qualified · {quota(c)}/60 rolling 24-hour attempted requests")
        st.caption("An install/rank or SDK clue never qualifies a publisher. Confirm portfolio DAU or web pageviews, actual ad inventory and eligible GEO. Save the private checkpoint after each change; host storage may disappear on reboot.")
        with st.expander("Scan public sources",expanded=False):
            with st.form("gtm_scout_scan"):
                country=st.text_input("Apple store country (two letters)",r.get("country","in"),max_chars=2,key="gtm_scout_country")
                limit=st.number_input("Chart candidates (up to 20 including seeds)",min_value=1,max_value=20,value=int(r.get("limit",10)),key="gtm_scout_limit")
                seeds=st.text_area("Apple numeric IDs, optional :verified Greenhouse board token",r.get("seeds",""),key="gtm_scout_seeds")
                hosts=st.text_area("Exact reviewed public seller hosts, one per line (optional)",key="gtm_scout_hosts")
                approved=st.checkbox("I have reviewed the listed sources and authorize this bounded public-source scan; no credentials or restricted data.",key="gtm_scout_approve")
                ledger=st.checkbox("The latest Scout checkpoint is loaded, or no previous unrecorded scan occurred in the last 24 hours.",key="gtm_scout_ledger")
                submit=st.form_submit_button("Scan pilot")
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
