"""Bounded, robots-aware reads of Google public listing metadata and published Google advertising resources.
No Google search, internal endpoints, account, personal data, downloaded app or stored article body.
Google ToS: https://policies.google.com/terms ; Google Play: https://play.google.com/about/play-terms/
"""
import json,re,time,threading,xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlsplit,parse_qs
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from urllib.robotparser import RobotFileParser
from datetime import date
UA="PublisherSignal/1.1 (https://github.com/archanaov/publisher-signal)"
HOSTS={"play.google.com","admob.google.com","admanager.google.com"}
SITEMAP="https://admob.google.com/home/sitemap.xml"
RESOURCE_HUBS=(("admob.google.com", SITEMAP, "resources", "AdMob"),
               ("admanager.google.com", "https://admanager.google.com/home/sitemap.xml", "success-stories", "Google Ad Manager"))
_CACHE={};_PAUSED={};_LOCK=threading.Lock();_LAST={}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect; no alternate route used")

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.visible=[];self.structured=[];self.ld=None;self.skip=0;self.title=[];self.in_title=False
        self.main=[];self.inside=0;self.meta={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="script" and a.get("type")=="application/ld+json":self.ld=[]
        if tag in ("script","style","noscript","svg"):self.skip+=1
        if self.skip:return
        if tag=="title":self.in_title=True
        if tag in ("main","article"):self.inside+=1
        if tag=="meta" and a.get("content"):self.meta[a.get("property") or a.get("name") or a.get("itemprop")]=a["content"]
        if tag in ("br","p","div","h1","h2","h3","li","section"):
            self.visible.append("\n")
            if self.inside:self.main.append("\n")
    def handle_endtag(self,tag):
        if tag=="script" and self.ld is not None:
            try:self.structured.append(json.loads("".join(self.ld)))
            except (ValueError,TypeError):pass
            self.ld=None
        if tag in ("script","style","noscript","svg"):self.skip=max(0,self.skip-1);return
        if tag=="title":self.in_title=False
        if tag in ("main","article"):self.inside=max(0,self.inside-1)
        if not self.skip and tag in ("p","div","h1","h2","h3","li","section"):
            self.visible.append("\n")
            if self.inside:self.main.append("\n")
    def restrictions(self):
        return any(re.search(r"\b(?:noai|noarchive)\b", str(v), re.I) for k,v in self.meta.items() if k and k.lower() in {"robots","googlebot","publishersignal"})
    def handle_data(self,data):
        if self.ld is not None:self.ld.append(data)
        if self.skip:return
        if self.in_title:self.title.append(data)
        self.visible.append(data+" ")
        if self.inside:self.main.append(data+" ")

def norm(s):return " ".join(re.findall(r"\w+",str(s).lower()))
def alias(s):
    s=re.split(r"[:™®]|\s+[-–—|]\s+",s,1)[0]
    return norm(re.sub(r"\b(?:incorporated|inc|limited|ltd|llc|corp|corporation|ab|gmbh|co)\.?$","",s,flags=re.I).strip(" ,."))
def key_match(s,t):
    return len(s)>=5 and f" {s} " in f" {norm(t)} "

def short_lead_match(s,t):
    # URL slugs are leads only; short brands require stronger page proof.
    return len(s)>=3 and f" {s} " in f" {norm(t)} "

def verify_case_identity(app,pub,names,title,body,identity):
    if key_match(app,body) and (key_match(app,title) or any(key_match(n,body) and key_match(n,title) for n in names if n!=app)):
        return True
    if not (3<=len(app)<=12 and short_lead_match(app,title) and short_lead_match(app,body)):
        return False
    body_norm=norm(body)
    if re.search(r"\b"+re.escape(app)+r"\s+(?:2|ii|sequel)\b",norm(title)):return False
    store_id=identity.get("store_id","")
    if store_id and re.search(r"(?<![\w.])"+re.escape(store_id)+r"(?![\w.])",body):return True
    explicit_app=bool(re.search(r"\b"+re.escape(app)+r"\s+(?:(?:mobile|social|video|finance|banking|entertainment|news)\s+){0,2}(?:app|application|platform)\b",body_norm))
    return explicit_app and ((len(pub)>=7 and key_match(pub,body)) or (pub==app and bool(re.search(r"[0-9]",app) and re.search(r"[a-z]",app))))

class GooglePublic:
    hosts=HOSTS
    timeout=12
    def __init__(self,fetch=None):
        self.fetch=fetch;self.calls=0;self.errors=[];self.checked=[];self.feature_parser=None
    def raw(self,url,maxsize):
        p=urlsplit(url)
        if p.scheme!="https" or p.hostname not in self.hosts or p.username or p.password or p.port not in (None,443):raise ValueError("Outside reviewed public Google scope")
        if self.calls>=10:raise RuntimeError("Google public request budget reached")
        if self.fetch:
            self.calls+=1;return self.fetch(url)
        with _LOCK:
            if time.monotonic()<_PAUSED.get(p.hostname,0):raise RuntimeError("Google public host cooldown active")
            time.sleep(max(0,1-(time.monotonic()-_LAST.get(p.hostname,0))))
            _LAST[p.hostname]=time.monotonic();self.calls+=1
        try:
            with build_opener(NoRedirect()).open(Request(url,headers={"User-Agent":UA,"Accept":"text/html,application/xml,text/plain"}),timeout=self.timeout) as r:
                raw=r.read(maxsize+1)
                if len(raw)>maxsize:raise ValueError("Public response exceeded byte budget")
                if "noai" in r.headers.get("X-Robots-Tag","").lower() or "noarchive" in r.headers.get("X-Robots-Tag","").lower():
                    raise ValueError("Source processing restricted")
                return raw
        except HTTPError as e:
            if e.code in (401,403,429):
                try:delay=max(3600,float(e.headers.get("Retry-After","0")))
                except (TypeError,ValueError):delay=3600
                _PAUSED[p.hostname]=time.monotonic()+delay
            raise RuntimeError(f"Google public HTTP {e.code}; no retry") from None
    def robots(self,host):
        key=("robots",host);cached=_CACHE.get(key) if not self.fetch else None
        if cached and time.monotonic()-cached[0]<86400:return cached[1]
        path="https://"+host+"/robots.txt";raw=self.raw(path,150000).decode("utf8","replace")
        if not re.search(r"(?im)^user-agent:",raw):raise ValueError("No valid robots instructions")
        rp=RobotFileParser();rp.set_url(path);rp.parse(raw.splitlines())
        if not self.fetch:_CACHE[key]=(time.monotonic(),rp)
        return rp
    def read(self,url,limit):
        rp=self.robots(urlsplit(url).hostname)
        if not rp.can_fetch(UA,url):raise ValueError("robots.txt excludes exact URL")
        return self.raw(url,limit)
    def listing(self,ident):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+",ident):return None
        url=f"https://play.google.com/store/apps/details?id={ident}&hl=en"
        try:
            page=Page();page.feed(self.read(url,3000000).decode("utf8","replace"))
            if page.restrictions():raise ValueError("Source processing restricted")
            for x in page.structured:
                if not isinstance(x,dict) or x.get("@type")!="SoftwareApplication":continue
                u=urlsplit(x.get("url",""));a=x.get("author",{})
                if u.hostname!="play.google.com" or parse_qs(u.query).get("id")!=[ident] or x.get("operatingSystem")!="ANDROID":continue
                if not x.get("name") or not a.get("name"):continue
                visible=" ".join(page.visible)
                # Only visible listing labels, not reviews or script data.
                first=re.split(r"\b(?:About this (?:app|game)|Data safety|Ratings and reviews|Similar apps|Similar games)\b",visible[:12000],maxsplit=1,flags=re.I)[0]
                site=a.get("url","");h=urlsplit(site)
                if h.scheme!="https" or not h.hostname:site=""
                # JSON-LD description belongs to this exact verified listing;
                # derive product facts locally before spending search RPCs.
                facts={}
                if self.feature_parser and isinstance(x.get("description"),str):
                    doc=Page();doc.feed(x["description"][:18000]);facts=self.feature_parser(" ".join(doc.visible))
                return {"app":x["name"],"publisher":a["name"],"source":url,"platform":"Android","store_id":ident,
                        "category":x.get("applicationCategory"),"ads_disclosed":bool(re.search(r"\bcontains ads\b",first,re.I)),
                        "iap_disclosed":bool(re.search(r"\bin[- ]app purchases\b",first,re.I)),
                        "website_links":[{"url":site,"role":"website"}] if site else [],
                        "official_sites":[h.hostname] if site else [],"product_features":facts.get("product_features",{}),"placement_evidence":facts.get("placement_evidence",[])}
        except (RuntimeError,ValueError,TypeError,KeyError,URLError,TimeoutError,OSError) as e:self.errors.append(str(e)[:160])
        return None
    def resource_urls(self,hub=RESOURCE_HUBS[0]):
        host,sitemap,folder,_=hub
        key=("sitemap",host);cached=_CACHE.get(key) if not self.fetch else None
        if cached and time.monotonic()-cached[0]<86400:return cached[1]
        rp=self.robots(host)
        if sitemap not in (rp.site_maps() or []) or not rp.can_fetch(UA,sitemap):raise ValueError("Google resource sitemap not declared/allowed")
        raw=self.raw(sitemap,5000000)
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("XML entities not supported")
        root=ET.fromstring(raw)
        ns="{http://www.sitemaps.org/schemas/sitemap/0.9}"
        links=[]
        for entry in root.findall(ns+"url"):
            u=entry.findtext(ns+"loc") or "";p=urlsplit(u)
            if p.scheme=="https" and p.hostname==host and re.fullmatch(r"/home/"+folder+r"/[a-zA-Z0-9-]+/?",p.path) and not p.query:links.append(u)
        if not self.fetch:_CACHE[key]=(time.monotonic(),links)
        return links
    def cases(self,identity):
        app=alias(identity.get("app",""));pub=alias(identity.get("publisher",""))
        # Longer legal developer names can contain a distinctive two-word
        # publisher brand. Use URLs only as leads, and verify main page text.
        names=[app,pub]+([" ".join(pub.split()[:2])] if len(pub.split())>=3 else [])+([pub.split()[0]] if pub and len(pub.split()[0])>=6 else [])
        # A stable package's developer token can locate older published
        # case studies after transfers/rebrands. It is only a discovery lead;
        # the read case still must name this exact app.
        package_parts=identity.get("store_id","").split(".")
        package_brand=package_parts[1] if len(package_parts)>=3 and package_parts[0] in {"com","net","org"} else ""
        if re.fullmatch(r"[A-Za-z]{5,30}",package_brand) and package_brand.lower() not in {"android","mobile","games","google","application","example","studio"}:
            names.append(package_brand.lower())
        names=list(dict.fromkeys(n for n in names if len(n)>=5 or (n==app and 3<=len(n)<5)))
        found=[];article_attempts=0
        for hub in RESOURCE_HUBS:
            if found or article_attempts>=3 or self.calls>=10:break
            try:
                links=[u for u in self.resource_urls(hub) if any(short_lead_match(n,urlsplit(u).path.replace("-"," ")) for n in names)]
                links.sort(key=lambda u:(not short_lead_match(app,urlsplit(u).path.replace("-"," ")),not bool(re.search("app-open|native|rewarded|mediation|waterfall|ltv|user-experience|revenue",u)),u))
            except (RuntimeError,ValueError,ET.ParseError,TypeError,URLError,TimeoutError,OSError) as e:
                self.errors.append(str(e)[:160]);continue
            for url in links[:3-article_attempts]:
                if self.calls>=10:break
                article_attempts+=1
                try:
                    page=Page();page.feed(self.read(url,1500000).decode("utf8","replace"))
                    if page.restrictions():raise ValueError("Source processing restricted")
                    title=" ".join(page.title).strip();body=" ".join(page.main)
                    if len(body)<300:continue
                    # Both title and body must support the exact app or
                    # a publisher-bound mention. Reject sequels.
                    if not verify_case_identity(app,pub,names,title,body,identity):continue
                    if re.search(r"\b"+re.escape(app)+r"\s+(?:2|ii|sequel)\b",norm(title)):continue
                    if not (re.search(r"\b(?:ad revenue|revenue|eCPM|ARPDAU|fill rate|ad earnings)\b",body,re.I)
                            and re.search(r"\b(?:grew|increas\w+|improv\w+|boost\w*|doubl\w+|lift\w*|higher)\b",body,re.I)
                            and re.search(r"\b(?:mediation|bidding|rewarded|interstitials?|native ads?|app.open|ad placements?|waterfall|banners?|MREC)\b",body,re.I)):continue
                    d=page.meta.get("article:published_time","")[:10]
                    try:d=date.fromisoformat(d).isoformat() if d else ""
                    except ValueError:d=""
                    found.append({"source":url,"title":title,"scope":identity["app"],"exact_app":True,"date":d,"kind":f"Historical {hub[3]} publisher case","partner_case":True,"monetization":True,"acquisition":False,"context_only":False,"read_mode":"page text","_text":body[:65000]})
                except (RuntimeError,ValueError,ET.ParseError,TypeError,URLError,TimeoutError,OSError) as e:self.errors.append(str(e)[:160])
        return found
