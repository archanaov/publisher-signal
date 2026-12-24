"""Offline evidence ingestion. Never fetch a URL supplied by an analyst."""
import csv, io, json, re
from datetime import date
from urllib.parse import urlsplit

PRIMARY = re.compile(r'\b(?:ad[ -]?(?:ops|operations)|moneti[sz]ation|programmatic|yield management|ad mediation|header bidding)\b', re.I)

def postings(board, jobs):
    result = {}
    for job in jobs:
        url = urlsplit(job['url'])
        match = re.fullmatch(r'/([^/]+)/jobs/(\d+)/?', url.path)
        valid = (match and url.scheme=='https' and url.hostname in
                 ('boards.greenhouse.io','job-boards.greenhouse.io','job-boards.eu.greenhouse.io')
                 and match[1]==board.split('/')[-2])
        identifier = match[2] if valid else str(job.get('posting_id') or '')
        valid = bool(valid and str(job.get('posting_id') or identifier)==identifier)
        role = PRIMARY.search(job['title'])
        level = 'primary' if valid and role else 'adjacent' if not role else 'verify ID'
        key = identifier or job['url']
        entry = dict(job,posting_id=identifier,relevance=level,match=role[0] if role else '')
        if key not in result or entry['updated']>result[key]['updated']:
            result[key]=entry
    return list(result.values())

def dated(value):
    if date.fromisoformat(value)>date.today() or len(value)!=10:
        raise ValueError('Use YYYY-MM-DD through today')
    return value

def source(url):
    u=urlsplit(url)
    if u.scheme!='https' or not u.hostname or '.' not in u.hostname or u.username or u.query or any(x in url for x in (' ','@','\\')):
        raise ValueError('Use public HTTPS links without query strings or credentials')
    return url

def ingest(c, raw, kind, stamp, apply_review):
    if kind not in ('AppGoblin','BA'):raise ValueError('Select import type')
    rows=list(csv.DictReader(io.StringIO(raw.strip().lstrip('\ufeff'))))
    if not 1<=len(rows)<=100:raise ValueError('Paste a CSV header and 1–100 records')
    for number,row in enumerate(rows,2):
        if None in row or None in row.values():raise ValueError(f'CSV column mismatch on line {number}')
        row={k.strip().lower():v.strip() for k,v in row.items() if v.strip()}
        def read(*keys):
            return next((row[k] for k in keys if k in row),'')
        i=read('id','store_id','app_id','itunes_id')
        if not re.fullmatch(r'\d{5,12}',i):raise ValueError('Use numeric iOS store IDs')
        name=read('name','app_name','title')
        pub=read('publisher','developer_name','developer')
        url=source(read('source','source_url','url'))
        when=dated(read('as_of','observed','date'))
        if not (name and pub):raise ValueError('Provide app name and publisher')
        launch=read('launch','release_date','released')
        if launch and dated(launch)>when:raise ValueError('Release after observation')
        event=dict(kind=kind,name=name,publisher=pub,source=url,as_of=when,launch=launch,
                   context=read('context','sdk','sdks','sdk_names','notes'),imported=stamp)
        if kind=="AppGoblin" and read("appgoblin_mau","estimated_mau"):
            mau=read("appgoblin_mau","estimated_mau")
            u=urlsplit(url)
            if not re.fullmatch(r"[0-9]{1,14}",mau) or u.hostname!="appgoblin.info" or u.path.rstrip("/")!="/apps/"+i:raise ValueError("Estimated MAU must have exact AppGoblin report and numeric value")
            event["appgoblin_mau"]=mau
        if '@' in json.dumps(event):raise ValueError('Remove email addresses')
        if kind=='BA' and read('verified')!='YES':raise ValueError('Human verification required for BA records')
        c.execute('insert or replace into evidence values(?,?,?,?,?)',(i,kind,url,when,json.dumps(event)))
        if kind=='BA':
            apply_review(i,row,when,url)

def enriched(c,r):
    data={i:dict(a) for i,a in r['apps'].items()}
    for i,body in c.execute('select id,data from evidence order by day'):
        e=json.loads(body)
        a=data.setdefault(i,dict(name=e['name'],publisher=e['publisher'],store=e['source'],offline=True))
        a.setdefault('events',[]).append(e)
        if e['launch'] and e['kind']=='BA' and (a.get('offline') or not a.get('launch')):
            a.update(launch=e['launch'],release_source=e['source'])
    return data

def triage(a,r,v,d,recent):
    jobs=json.loads(d['hiring'])
    primary=[j for j in jobs if j['relevance']=='primary']
    events=a.get('events',[])
    growth=0
    signals=[]
    if recent(a.get('launch','')):
        growth+=2
        signals.append('Recent release')
    if a.get('climb',0)>0 and recent(r['at']):
        growth+=3
        signals.append('Chart rise')
    priority=growth
    if recent(r['at']) and any(recent(j['updated']) for j in primary):
        priority+=3
        signals.append('Primary job updated')
    change=json.loads(d['changes'])
    if recent(r['at']) and (change.get('added') or change.get('removed')):
        priority+=2
        signals.append('Authorization change')
    if any(recent(e['as_of']) and e['kind']=='AppGoblin' and (e['context'] or recent(e['launch'])) for e in events):
        signals.append('Check imported signal')
        priority+=1
    if any(j['relevance']=='adjacent' and recent(j['updated']) for j in jobs) and recent(r['at']):
        signals.append('Adjacent ads hiring')
        priority+=1
    tasks=[]
    if v.get('quality')!='Confirmed' and d.get('audience_basis')!='AppGoblin modeled MAU':
        tasks.append('Source monthly pageviews' if v.get('segment')=='Website' else 'Confirm deduplicated portfolio DAU')
    for key,label in [('inventory','Confirm sellable inventory'),('geo','Verify eligible GEO audience'),('tier23','Check Tier 2/3 share'),('compatible','Check waterfall and adapter fit')]:
        if v.get(key,'Unknown')=='Unknown':tasks.append(label)
    if not v.get('person') or v.get('owner')!='Verified':tasks.append('Verify current monetization owner')
    if not v.get('route') or v.get('contact')!='Verified':tasks.append('Verify business route')
    if jobs:tasks.append('Check board ownership and open roles')
    if events:tasks.append('Reconcile imported identity and dates')
    queue={'Qualified':'Qualified','Below criteria':'Below criteria'}.get(d['gate'],'Research first' if priority else 'Hold')
    if v.get('status')=='Rejected':queue='Rejected'
    d.update(queue=queue,growth=growth,priority=priority,signals=' / '.join(signals),momentum=len(signals),
             primary=len(primary),unique_postings=len(jobs),distinct_titles=len({' '.join(j['title'].lower().split()) for j in jobs}),
             checklist=' · '.join(tasks),events=json.dumps(events,ensure_ascii=False),
             release_source=a.get('release_source') or (r.get('lookup') if a.get('artist') else r.get('chart')) if a.get('launch') else '',
             update_source=r.get('lookup') if a.get('update') else '')
    return d
