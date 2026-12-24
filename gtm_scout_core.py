import gtm_scout_evidence as ev
import csv,io,json,sqlite3,time,re,ipaddress,socket,http.client,sys,os
from datetime import datetime,timezone,date
from urllib.parse import urlsplit,parse_qs
from http.server import HTTPServer,BaseHTTPRequestHandler
from html import escape
from pathlib import Path
import urllib.request
DB=os.getenv('SCOUT_DB','live.sqlite')
GLOBAL_CAP=300
RUN_CAP=60
HOST_CAP=30
def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def recent(s):
    try:return 0<=(datetime.now(timezone.utc).date()-date.fromisoformat(s[:10])).days<=30
    except:return False
def trusted():return []
def host(s):
    h=urlsplit(s).hostname or ''
    if not re.fullmatch(r'(?:(?!-)[a-z0-9-]{1,63}(?<!-)\.)+[a-z]{2,63}',h) or h.endswith(('.local','.internal','.localhost','.arpa')):raise ValueError('invalid host')
    return h
def allowed(body,path):
    active=False;directives=False
    for line in body.splitlines():
        k,_,v=line.split('#')[0].partition(':')
        k,v=k.lower().strip(),v.strip()
        if k=='user-agent':
            if directives:active=False
            directives=False
            active=active or v.lower() in ('*','tapmindscout')
        elif k:directives=True
        if active and k=='crawl-delay' and float(v)>4:return False
        if active and k=='request-rate':return False
        if active and k=='disallow' and v and re.match(re.escape(v).replace(r'\*','.*').replace(r'\$','$'),path):return False
    return '<html' not in body.lower()
class Net:
    def __init__(self,c,approved_hosts=None):
        self.approved_hosts=set(trusted() if approved_hosts is None else approved_hosts)
        self.c=c;self.rules={};self.stop=set();self.last={};self.run_count=0
        c.execute("create table if not exists scout_state(k text primary key,data text)");c.commit()
    def raw(self,h,path,max_bytes=3000000):
        if h in self.stop:raise ValueError('host stopped')
        count,last=self.c.execute('select count(*),max(t) from budget where t>?',(time.time()-86400,)).fetchone()
        if count>=GLOBAL_CAP:raise ValueError('Scout rolling-day budget exhausted')
        if self.run_count>=RUN_CAP:raise ValueError('Scout per-run budget exhausted')
        time.sleep(max(0,self.last.get(h,0)+4-time.time()))
        self.c.execute('BEGIN IMMEDIATE')
        t=time.time()
        if self.c.execute('select count(*) from budget where t>?',(t-86400,)).fetchone()[0]>=GLOBAL_CAP:
            self.c.rollback();raise ValueError('Scout rolling-day budget exhausted')
        row=self.c.execute("select data from scout_state where k='network_limits'").fetchone()
        limits=json.loads(row[0]) if row else {}
        limits={k:{"attempts":[a for a in v.get("attempts",[]) if a>t-86400],"until":v.get("until",0)} for k,v in limits.items() if v.get("until",0)>t or any(a>t-86400 for a in v.get("attempts",[]))}
        hstate=limits.setdefault(h,{"attempts":[],"until":0})
        if hstate["until"]>t or len(hstate["attempts"])>=HOST_CAP:
            self.c.rollback();raise ValueError('Source cooldown / rolling host budget exhausted')
        hstate["attempts"].append(t)
        self.c.execute("insert or replace into scout_state values('network_limits',?)",(json.dumps(limits),))
        self.c.execute('insert into budget values(?)',(t,));self.c.commit();self.run_count+=1
        self.last[h]=time.time()
        ips=[a[4][0] for a in socket.getaddrinfo(h,443,type=socket.SOCK_STREAM)]
        if not ips or any(not ipaddress.ip_address(i).is_global or ipaddress.ip_address(i).is_multicast for i in ips):raise ValueError('blocked IP')
        conn=http.client.HTTPSConnection(h,timeout=12)
        conn._create_connection=lambda addr,*a,**kw:socket.create_connection((ips[0],443),12)
        proxy=urllib.request.getproxies().get("https")
        if proxy:
            if h not in ('rss.marketingtools.apple.com','itunes.apple.com','boards-api.greenhouse.io') and h not in self.approved_hosts:raise ValueError('proxy needs reviewed domain')
            p=urlsplit(proxy)
            if p.scheme!="http" or p.username:raise ValueError("unsupported proxy")
            conn=http.client.HTTPSConnection(p.hostname,p.port or 80,timeout=12)
            conn.set_tunnel(h,443)
        try:
            if getattr(self,"permit_deadline",float("inf"))<=time.monotonic():raise ValueError("Shared request permit expired before dispatch")
            conn.request('GET',path,headers={'User-Agent':'TapMindScout/1.0','Accept-Encoding':'identity'})
            r=conn.getresponse()
            if r.getheader('X-Robots-Tag') and re.search(r'(?i)(?:^|[^a-z])(?:noai|noarchive)(?:$|[^a-z])',r.getheader('X-Robots-Tag')):raise ValueError('X-Robots-Tag restriction')
            if r.status==404 and path=='/robots.txt':return ''
            if r.status!=200:
                if r.status in (401,403,429,503):
                    from email.utils import parsedate_to_datetime
                    retry=r.getheader('Retry-After','')
                    try:delay=float(retry)
                    except ValueError:
                        try:delay=parsedate_to_datetime(retry).timestamp()-time.time()
                        except (ValueError,TypeError,OverflowError):delay=0
                    hstate["until"]=time.time()+max(86400,delay)
                    self.c.execute("insert or replace into scout_state values('network_limits',?)",(json.dumps(limits),));self.c.commit()
                raise ValueError('HTTP '+str(r.status))
            if path=='/app-ads.txt' and r.headers.get_content_type()!='text/plain':raise ValueError('not text/plain')
            if r.getheader('Content-Range') or r.getheader('Content-Encoding','identity')!='identity':raise ValueError('partial or encoded')
            n=r.length
            if n is not None and n>max_bytes:raise ValueError('feed exceeds byte bound')
            b=r.read(max_bytes+1)
            if len(b)>max_bytes or (n!=None and n!=len(b)) or (n==None and not r.chunked):raise ValueError('size or framing')
            return b.decode('utf-8-sig')
        finally:conn.close()
    def get(self,url,max_bytes=3000000):
        h=host(url);path=url.split(h,1)[1]
        try:
            if h not in self.rules:self.rules[h]=self.raw(h,'/robots.txt')
            if not allowed(self.rules[h],path):raise ValueError('robots restriction')
            return self.raw(h,path,max_bytes) if max_bytes!=3000000 else self.raw(h,path)
        except Exception:
            self.stop.add(h);raise
def ads(body):
    rows=set()
    for line in body.splitlines():
        line=line.split('#')[0].strip()
        if not line or re.fullmatch(r'[A-Za-z_]+\s*=\s*[^,<>]+',line):continue
        p=[x.strip() for x in line.split(',')]
        if len(p) not in (3,4) or p[2].upper() not in ('DIRECT','RESELLER') or not re.fullmatch(r'[!-~]+',p[1]):raise ValueError('malformed seller file')
        d=p[0].lower().rstrip('.')
        if host('https://'+d)!=d:raise ValueError('seller domain')
        rows.add(' '.join([d,p[1],p[2].upper()]))
    if not rows:raise ValueError('empty seller file')
    return sorted(rows)
def db(path=None):
    c=sqlite3.connect(path if path is not None else DB)
    c.executescript('create table if not exists budget(t real);create table if not exists runs(data text);create table if not exists reviews(id text primary key,data text);')
    c.execute("create table if not exists evidence(id text,kind text,url text,day text,data text,primary key(id,kind,url,day))")
    return c
def history(c):return [json.loads(x[0]) for x in c.execute('select data from runs order by rowid')]
def diff(old,new):
    if old is None:return {}
    return dict(added=sorted(set(new)-set(old)),removed=sorted(set(old)-set(new)))
def scan(c,country,seeds,limit,net=None,approved_hosts=None):
    if not re.fullmatch('[a-z]{2}',country) or not 1<=limit<=20:raise ValueError('country or limit')
    custom={}
    for line in seeds.strip().splitlines():
        if not line.strip():continue
        i,_,board=line.strip().partition(':')
        if not re.fullmatch('[0-9]{5,12}',i) or not re.fullmatch('[A-Za-z0-9_-]*',board):raise ValueError('use numeric ID:board')
        custom[i]=board
    if len(custom)>20:raise ValueError('20 seeds maximum')
    approved_hosts=set(trusted() if approved_hosts is None else approved_hosts)
    net=net or Net(c,approved_hosts);old=history(c)
    if isinstance(net,Net) and c.execute('select count(*) from budget where t>?',(time.time()-86400,)).fetchone()[0]>=GLOBAL_CAP:raise ValueError('Daily limit reached. Try tomorrow.')
    r=dict(at=now(),country=country,seeds=seeds,limit=limit,apps={},errors={},files={},boards={})
    apps=r['apps']
    url=r['chart']=f'https://rss.marketingtools.apple.com/api/v2/{country}/apps/top-free/25/apps.json'
    try:
        f=json.loads(net.get(url))['feed']
        if f['country'].lower()!=country or len(f['results'])!=25:raise ValueError('incomplete chart')
        r['updated']=f['updated']
        r['ranks']={a['id']:n for n,a in enumerate(f['results'],1)}
        for a in f['results'][:min(limit,20-len(custom))]:
            apps[a['id']]=dict(name=a['name'],publisher=a['artistName'],store=a['url'],launch=a.get('releaseDate',''))
    except Exception as e:r['errors'][url]=str(e)
    for i in custom:apps.setdefault(i,dict(name=i,publisher='Unresolved',store=f'https://apps.apple.com/{country}/app/id{i}'))
    for i,a in list(apps.items()):
        rank=r.get('ranks',{}).get(i)
        if rank:
            a['rank']=rank
            prev=next((x for x in reversed(old) if x['chart']==url and 'ranks' in x),None)
            if prev and i in prev['ranks'] and prev['updated']!=r['updated']:
                a.update(climb=prev['ranks'][i]-rank,prior=prev['at'])
    if apps:
        lookup=r['lookup']='https://itunes.apple.com/lookup?id='+','.join(apps)+'&country='+country
        try:
            for b in json.loads(net.get(lookup))['results']:
                i=str(b.get('trackId'))
                if i not in apps:continue
                a=apps[i]
                a.update(name=b['trackName'],publisher=b['artistName'],artist=b.get('artistId'),launch=b['releaseDate'][:10],update=b.get('currentVersionReleaseDate','')[:10],developer=b.get('sellerUrl',''),store=b['trackViewUrl'])
            r['missing']=[i for i,a in apps.items() if 'update' not in a]
        except Exception as e:r['errors'][lookup]=str(e)
    for i,a in apps.items():
        if custom.get(i):
            u=a['jobs']='https://boards-api.greenhouse.io/v1/boards/'+custom[i]+'/jobs'
            if u not in r['boards']:
                try:
                    r['boards'][u]=[dict(posting_id=j.get('id'),title=j['title'],url=j['absolute_url'],updated=j['updated_at']) for j in json.loads(net.get(u))['jobs'] if re.search(r'\b(ad[ -]?(ops|operations|tech)|moneti[sz]ation|programmatic|ads|yield management|ad mediation|header bidding)\b',j['title'],re.I)]
                except Exception as e:r['errors'][u]=str(e)
        if not a.get('developer'):continue
        try:h=host(a['developer'])
        except:r['errors'][i]='invalid developer site';continue
        u=a['ads']='https://'+h+'/app-ads.txt'
        if u in r['files'] or u in r['errors']:continue
        if h not in approved_hosts:
            r['errors'][u]='Developer domain pending BA approval'
            continue
        try:
            rows=ads(net.get(u))
            prior=next((x for x in reversed(old) if u in x['files']),None)
            r['files'][u]=dict(rows=rows,prior=prior and prior['at'],**diff(prior['files'][u]['rows'] if prior else None,rows))
        except Exception as e:r['errors'][u]=str(e)
    c.execute('insert into runs values(?)',(json.dumps(r),));c.commit()
    return r
if __name__=='__main__' and 'pilot' in sys.argv:
    r=scan(db(),'in','1064216828:reddit\n512939461\n1482155847\n329218549\n657500465\n1195621598\n1105855019',10)
    print(r['errors'],[(a['name'],a.get('developer')) for a in r['apps'].values()],list(r['files']))
    sys.exit()
choices=dict(owner=['Unverified','Verified'],contact=['Unverified','Verified'],status=['Pending','Researching','Accepted','Rejected'],segment=['App','Website'],quality=['Missing','Estimate','Confirmed'],inventory=['Unknown','Yes','No'],geo=['Unknown','Yes','No'],tier23=['Unknown','Yes','No'],compatible=['Unknown','Yes','No'])
fields=dict(appgoblin_mau='AppGoblin estimated MAU (whole number)',mau_period='AppGoblin estimate date YYYY-MM-DD',mau_source='AppGoblin exact app report URL',audience='Portfolio DAU or web monthly views',mau='MAU with scope & quality',model='Ads / subscriptions / stack & evidence level',source='Evidence URLs & measurement period',person='Verified name · current employer · title',roleURL='Official role evidence URL',route='Public business contact page URL',notes='Review notes / unresolved questions')
def valid_mau_source(url):
    try:
        u=urlsplit(url)
        return u.scheme=="https" and u.hostname=="appgoblin.info" and re.fullmatch(r"/apps/(?:[0-9]{5,15}|[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)/?",u.path) and not u.query and not u.username and not u.fragment
    except ValueError:return False
def assess(a,r,v):
    f=r['files'].get(a.get('ads'),{})
    jobs=ev.postings(a.get('jobs'),r['boards'].get(a.get('jobs'),[]))
    signals=[]
    # Explicit exported AppGoblin estimates are independent of reported DAU.
    for e in reversed(a.get("events",[])):
        if e.get("kind")=="AppGoblin" and e.get("appgoblin_mau") and recent(e.get("as_of","")) and valid_mau_source(e.get("source","")):
            if not v.get("appgoblin_mau"):v={**v,"appgoblin_mau":e["appgoblin_mau"],"mau_period":e["as_of"],"mau_source":e["source"]}
            break
    size=v.get('quality')=='Confirmed'  and bool(v.get('audience'))
    web=v.get('segment')=='Website'
    enough=size and (int(v['audience'])>=500000 if web else int(v['audience'])>5000)
    modeled=bool(not web and re.fullmatch(r"[0-9]{1,14}",str(v.get("appgoblin_mau",""))) and recent(v.get("mau_period","")) and valid_mau_source(v.get("mau_source","")))
    enough=enough or (modeled and int(v["appgoblin_mau"])>7000)
    checks=[v.get(k,'Unknown') for k in ('inventory','geo','tier23','compatible')]
    gate='Below criteria' if 'No' in checks[:2] or (size and (web or modeled) and not enough) else 'Qualified' if enough and checks[:2]==['Yes','Yes'] else 'Needs evidence'
    fit=40*bool(enough)+sum(w for w,x in zip([25,20,10,5],checks) if x=='Yes')
    confidence=sum(bool(x) for x in [a.get('artist'),a.get('launch'),f,size,checks[0]!='Unknown',checks[1]!='Unknown',v.get('person') and v.get('roleURL'),v.get('route')])
    result=dict(audience_basis=("Verified DAU/website pageviews" if size and (int(v['audience'])>=500000 if web else int(v['audience'])>5000) else "AppGoblin modeled MAU" if modeled and int(v["appgoblin_mau"])>7000 else "Unknown or below size criterion"),gate=gate,fit=fit,confidence_of_8=confidence,signals=' / '.join(signals),momentum=len(signals),seller_count=len(f.get('rows',[])),changes=json.dumps({k:x for k,x in f.items() if k!='rows'}),hiring=json.dumps(jobs,ensure_ascii=False))
    return ev.triage(a,r,v,result,recent)
def records(c,r):
    vs=dict(c.execute('select * from reviews'))
    out=[]
    for i,a in ev.enriched(c,r).items():
        v=json.loads(vs.get(i,'{}'))
        out.append(dict(id=i,observed=a['events'][-1]['as_of'] if a.get('offline') else r['at'],chart='' if a.get('offline') else r.get('chart'),lookup='' if a.get('offline') else r.get('lookup'),**(a|v|assess(a,r,v))))
    return sorted(out,key=lambda d:(['Qualified','Research first','Hold','Below criteria','Rejected'].index(d['queue']),-d['priority'],-d['fit'],-d['confidence_of_8']))
def safe(x):
    s=str(x)
    return "'"+s if s.lstrip().startswith(('=','-','+','@')) else s
def export(rows,clay):
    buf=io.StringIO()
    keys='id name publisher store developer queue gate priority growth primary fit confidence_of_8 signals checklist status person roleURL route observed'.split() if clay else sorted(set().union(*(d.keys() for d in rows))|set(fields)|set(choices))
    w=csv.writer(buf);w.writerow(keys)
    for d in rows:w.writerow([safe(d.get(k,'')) for k in keys])
    return buf.getvalue()
def E(x):return escape(str(x))
def link(url,label):
    return f'<a target="_blank" rel="noreferrer" href="{E(url)}">{E(label)}</a>' if url and url.startswith('https://') else E(label)
def page(c):
    hist=history(c);r=hist[-1] if hist else dict(apps={},errors={},boards={},files={},at='')
    rows=records(c,r)
    n=sum(d.get('status') in ('Accepted','Rejected') for d in rows)
    yes=sum(d.get('status')=='Accepted' for d in rows)
    s=f'''<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Scout • TapMind</title>
<style>body{{font:16px/1.5 system-ui;background:#eef3f1;color:#153532;max-width:1040px;margin:auto;padding:3%}}article,header{{background:white;border:1px solid #d5e1dd;border-radius:16px;padding:22px;margin:14px 0;overflow-wrap:anywhere}}h1,h2{{margin:0;letter-spacing:-.04em}}small,a{{color:#087265}}button,input,select,textarea{{font:inherit;padding:8px;border:1px solid #abc5bd;border-radius:7px;max-width:96%}}button{{background:#135951;color:white;cursor:pointer}}summary{{cursor:pointer;font-weight:bold;margin:10px 0}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:10px}}label>*{{display:block;width:95%}}b{{background:#def1e9;padding:4px;border-radius:5px}}pre{{white-space:pre-wrap}}</style>
<small>TAPMIND &nbsp; / &nbsp; BA RESEARCH</small><h1>Publisher scout</h1>
<header><form method=post action=/scan><div class=grid><label>Store country<input name=country maxlength=2 value="{E(r.get('country','in'))}"></label><label>Top free apps · 20 total incl. seeds<input type=number min=1 max=20 name=limit value="{r.get('limit',10)}"></label><label>Watchlist · Apple ID[:Greenhouse board]<textarea name=seeds rows=3>{E(r.get('seeds','1064216828:reddit'+chr(10)+'553834731'+chr(10)+'544007664'))}</textarea></label></div>
<button onclick="this.textContent='Scanning… allow several minutes'">Scan pilot</button> &nbsp; <a href=/all.csv>Evidence CSV</a> · <a href=/clay.csv>Clay CSV</a> · <a download href=/history.json>Snapshots</a></form>
<p>{len(rows)} apps · {sum(d['gate']=='Qualified' for d in rows)} qualified · {n} reviewed · {yes} accepted · {len(hist)} scans · {c.execute('select count(*) from budget where t>?',(time.time()-86400,)).fetchone()[0]}/{GLOBAL_CAP} attempts charged in 24h</p>
<small>{E(r.get('at','Ready'))} · {link(r.get('chart'),'Chart')} {E(r.get('updated',''))} · {link(r.get('lookup'),'Lookup')}</small>
<details><summary>Source issues ({len(r['errors'])}) · unmatched IDs {E(r.get('missing',[]))}</summary>{''.join(E(k)+' — '+E(v)+'<br>' for k,v in r['errors'].items())}</details></header>
<header><strong>{' &nbsp; · &nbsp; '.join(str(sum(d['queue']==q for d in rows))+' '+q for q in ['Qualified','Research first','Hold','Below criteria','Rejected'])}</strong>
<details><summary>Import public evidence · offline CSV</summary>
<form action=/import method=post><select name=kind><option>AppGoblin</option><option>BA</option></select>
<p>Use authorized exports only. See included CSV headers. BA rows require verified=YES and dated primary links. AppGoblin never confirms eligibility.</p>
<input type=file accept=".csv" onchange="this.files[0].text().then(x=>document.getElementById('raw').value=x)">
<textarea style="width:100%" rows=5 id=raw name=raw required placeholder="Paste CSV or load a file"></textarea><button>Import evidence</button></form></details>
Research first means an unverified lead has a timely signal. Growth counts release and rank movement only. Priority also includes hiring, seller changes and imported clues. Fit and evidence remain separate.</header> Check India/Asia Tier 2–3 demand, 40% direct / 60% programmatic brand and agency mix, &lt;35 KB adapter and supported waterfalls or mediation.'''
    for d in rows:
        i=d['id'];f=r['files'].get(d.get('ads'),{})
        s+=f'''<article id="a{E(i)}"><small>{E(d['publisher'])} · {E(d.get('status','Pending'))}</small>
<h2>{link(d['store'],d['name'])}</h2><b>{d['queue']}</b> · {d['gate']} · Priority {d['priority']} · Growth {d['growth']}<br> &nbsp; Fit {d['fit']}/100 · Evidence {d['confidence_of_8']}/8 · {d['signals'] or 'No recent signal detected'}
<p>Rank {d.get('rank','—')} · Rise {d.get('climb','—')} · Release {E(d.get('launch','—'))} · Update {E(d.get('update','—'))}</p>
<p><strong>BA checklist</strong> · {E(d['checklist'] or 'Recheck sources before action')}</p>
<small>{link(d['release_source'],'Release evidence')} · {link(d['update_source'],'Update evidence')} · observed {E(d['observed'])} · prior rank observation {E(d.get('prior','—'))}</small>
<p>{d['primary']} primary roles · {d['distinct_titles']} distinct titles · {E(d.get('source',''))} {E(d.get('reviewed',''))}</p>
{''.join('<p>'+link(e['source'],e['kind'])+' · '+E(e['as_of'])+' · '+E(e['name'])+' / '+E(e['publisher'])+' · Release '+E(e['launch'] or 'unknown')+' · '+E(e['context'])+'</p>' for e in json.loads(d['events']))}
<details><summary>{d['seller_count'] if f else 'Unknown'} sellers · {len(json.loads(d['hiring'])) if d.get('jobs') in r['boards'] else 'Unknown'} matching jobs</summary>
{link(d.get('ads'),'Seller file')} · Authorizations only. SDK presence cannot establish live mediation.
<pre>{E(d['changes'] if f.get('prior') else 'No comparison')}</pre>{E(', '.join(f.get('rows',[])))}
<p>{link(d.get('jobs'),'Job board')} · dates are updates</p>'''
        for j in json.loads(d['hiring']):s+=E(j['relevance'])+' #'+E(j['posting_id'])+' '+link(j['url'],j['title'])+' '+E(j['updated'])+'<br>'
        s+=f'</details><details><summary>BA review · {E(d.get("person") or "Verify decision-maker")} · {E(d.get("quality","Missing"))} audience</summary><form method=post action=/review><input type=hidden name=id value="{E(i)}"><div class=grid>'
        for k,opts in choices.items():
            s+=f'<label>{k.title()}<select name={k}>'+''.join('<option '+('selected' if d.get(k)==x else '')+'>'+x+'</option>' for x in opts)+'</select></label>'
        for k,l in fields.items():s+=f'<label>{l}<input name="{k}" value="{E(d.get(k,""))}"></label>'
        s+='</div><p>Public evidence only. Cite sources for claims. No email addresses.</p><button>Save review</button></form></details></article>'
    return s
def review(c,p):
    i=p['id']
    if i not in ev.enriched(c,(history(c) or [dict(apps={})])[-1]):raise ValueError('unknown app')
    v={k:p.get(k,'').strip() for k in fields}
    for k,opts in choices.items():
        v[k]=p.get(k,opts[0])
        if v[k] not in opts:raise ValueError(k)
    if any(v[k] for k in ("appgoblin_mau","mau_period","mau_source")):
        if not re.fullmatch(r"[0-9]{1,14}",v["appgoblin_mau"]) or not recent(v["mau_period"]) or not valid_mau_source(v["mau_source"]) or urlsplit(v["mau_source"]).path.strip("/").split("/")[-1]!=i:
            raise ValueError("Use current AppGoblin estimated MAU and exact app report")
    if any('@' in s for s in v.values()):raise ValueError('No email addresses')
    if v['quality']!='Missing' and not re.fullmatch('[0-9]{1,14}',v['audience']):raise ValueError('Enter whole audience count')
    if v['quality']=='Missing' and v['audience']:raise ValueError('Select estimate or confirmed')
    if (v['quality']!='Missing' or any(v[k]!='Unknown' for k in ('geo','inventory','tier23','compatible')) or v['model'] or v['mau']) and 'https://' not in v['source']:raise ValueError('Include https evidence URL')
    if v['person'] and not v['roleURL']:raise ValueError('Role evidence needed')
    for k in ('route','roleURL'):
        if v[k] and (not v[k].startswith('https://') or not host(v[k])):raise ValueError('Use https')
    if v['owner']=='Verified' and not v['person']:raise ValueError('Owner name and title required')
    if v['contact']=='Verified' and not v['route']:raise ValueError('Contact page required')
    v['reviewed']=now()
    c.execute('insert or replace into reviews values(?,?)',(i,json.dumps(v)))
def ingest(c,p):
    def apply(i,row,day,url):
        existing=(history(c) or [dict(apps={})])[-1]['apps'].get(i)
        publisher=row.get('publisher') or row.get('developer_name') or row.get('developer')
        if existing and existing.get('publisher') not in ('Unresolved',publisher):
            raise ValueError('Match the exact store publisher before adding BA evidence')
        current=c.execute('select data from reviews where id=?',(i,)).fetchone()
        old=json.loads(current[0]) if current else {}
        updates={k:row[k.lower()] for k in [*choices,*fields] if k.lower() in row}
        if not updates:return
        for k in ('roleURL','route'):
            if k in updates:ev.source(updates[k])
        if 'audience' in updates or 'quality' in updates:
            if not {'audience','quality'}<=updates.keys():raise ValueError('Include audience and quality together')
        if 'segment' in updates and updates['segment']!=old.get('segment','App') and 'audience' not in updates:raise ValueError('Reconfirm audience for new segment')
        if 'person' in updates and 'roleURL' not in updates:raise ValueError('Source the role')
        if 'person' in updates:updates.setdefault('owner','Unverified')
        if 'route' in updates:updates.setdefault('contact','Unverified')
        updates['source']=(old.get('source','')+' '+day+' '+url+' ['+', '.join(k for k in updates if k!='source')+']').strip()
        review(c,{**old,**updates,'id':i})
    ev.ingest(c,p['raw'],p['kind'],now(),apply)
class Handler(BaseHTTPRequestHandler):
    def valid(self):
        h='127.0.0.1:'+str(self.server.server_port)
        return self.headers.get('Host')==h and (self.command=='GET' or self.headers.get('Origin')=='http://'+h)
    def do_GET(self):
        if not self.valid():return self.send_error(403)
        with db() as c:
            if self.path=='/':body,mime=page(c),'text/html'
            elif self.path=='/history.json':body,mime=json.dumps(history(c)),'application/json'
            elif self.path in ('/clay.csv','/all.csv'):body,mime=export(records(c,(history(c) or [dict(apps={},errors={},boards={},files={},at='')])[-1]),self.path=='/clay.csv'),'text/csv'
            else:return self.send_error(404)
        self.send_response(200);self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers();self.wfile.write(body.encode())
    def do_POST(self):
        if not self.valid():return self.send_error(403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<500000:raise ValueError('size')
            p={k:v[0] for k,v in parse_qs(self.rfile.read(n).decode(),keep_blank_values=True).items()}
            with db() as c:
                if self.path=='/scan':scan(c,p['country'].lower(),p['seeds'],int(p['limit']))
                elif self.path=='/review':review(c,p)
                elif self.path=='/import':ingest(c,p)
                else:return self.send_error(404)
        except Exception as e:return self.send_error(400,'Check form',str(e))
        self.send_response(303);self.send_header('Location','/#a'+(p['id'] if self.path=='/review' else ''));self.end_headers()
if __name__=='__main__':
    if 'backup' in sys.argv:
        with sqlite3.connect(sys.argv[2]) as out:db().backup(out)
    else:
        print('http://127.0.0.1:8765')
        HTTPServer(('127.0.0.1',8765),Handler).serve_forever()
