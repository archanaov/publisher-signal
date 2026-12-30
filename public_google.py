"""Bounded, robots-aware reads of Google public listing metadata and published Google advertising resources.
No Google search, internal endpoints, account, personal data, downloaded app or stored article body.
Google ToS: https://policies.google.com/terms ; Google Play: https://play.google.com/about/play-terms/
"""
import json,re,time,threading,xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlsplit,parse_qs,urljoin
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
_CASE_INSIGHTS={};_CASE_INSIGHTS_TTL=3600;_CASE_INSIGHTS_MAX=40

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

class ResourceLinks(HTMLParser):
    """The published official case hub exposes linked card titles even where
    the URL slug contains no publisher/app name. Never read links cross-host."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.href=None;self.text=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.href=dict(attrs).get("href");self.text=[]
    def handle_data(self,data):
        if self.href:self.text.append(data)
    def handle_endtag(self,tag):
        if tag=="a" and self.href:
            self.links.append((self.href," ".join(self.text)))
            self.href=None;self.text=[]

def norm(s):return " ".join(re.findall(r"\w+",str(s).lower()))
def alias(s):
    s=re.split(r"[:™®]|\s+[-–—|]\s+",s,1)[0]
    return norm(re.sub(r"\b(?:incorporated|inc|limited|ltd|llc|corp|corporation|ab|gmbh|co)\.?$","",s,flags=re.I).strip(" ,."))
def key_match(s,t):
    return len(s)>=5 and f" {s} " in f" {norm(t)} "

def short_lead_match(s,t):
    # URL slugs are leads only; short brands require stronger page proof.
    return len(s)>=3 and f" {s} " in f" {norm(t)} "

def corroborated_brand(identity):
    """Short descriptive title lead backed by the stable bundle or official domain."""
    app=alias(identity.get("app",""))
    words=app.split()
    if len(words)<2:return ""
    parts=identity.get("store_id","").lower().split(".")
    labels=[(urlsplit(link.get("url","")).hostname or "").removeprefix("www.").split(".")[0]
            for link in identity.get("website_links",[])]
    generic={"weather","mobile","android","finance","gaming","puzzle","music","video","photo","online","tracker","scanner","wallet","sports","reader","banking","savings","account"}
    return next((word for word in words if len(word)>=6 and word not in generic and (word in parts or word in labels)),"")

def visible_product_description(page,structured):
    """Read verified listing's own description, never its user reviews."""
    desc=structured.get("description")
    # Google Play's structured description is often a 50-character tagline,
    # not the full product listing. Prefer the labeled primary About body.
    visible=" ".join(page.visible)
    heading=re.search(r"\bAbout this (?:app|game)\b",visible,re.I)
    if heading:
        body=re.split(r"\b(?:Data safety|Ratings and reviews|What's new|What’s new|App support|About the developer|Similar apps|Similar games|More by|Flag as inappropriate)\b",
                      visible[heading.end():],maxsplit=1,flags=re.I)[0]
        if len(body.strip())>=30:return body[:18000]
    if isinstance(desc,str) and desc.strip():
        doc=Page();doc.feed(desc[:18000]);return " ".join(doc.visible)
    for key in ("description","og:description"):
        meta=page.meta.get(key)
        if isinstance(meta,str) and len(meta.strip())>=30:
            doc=Page();doc.feed(meta[:18000]);return " ".join(doc.visible)
    return ""

def verify_case_identity(app,pub,names,title,body,identity):
    brand=corroborated_brand(identity)
    if brand and key_match(brand,title) and key_match(brand,body) and (len(pub)>=7 or pub==brand) and key_match(pub,body):
        if re.search(r"\b"+re.escape(brand)+r"\b[^.!?]{0,115}\b(?:app|application)\b",body,re.I) and not re.search(r"\b"+re.escape(brand)+r"\s+(?:2|ii|sequel)\b",norm(title)):
            return True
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
    def __init__(self,fetch=None,case_cache=None):
        self.fetch=fetch;self.calls=0;self.errors=[];self.checked=[];self.feature_parser=None
        # Process-memory derived observations only; no article body, provider
        # payload, credentials or private user data. Mock fetches use isolated
        # explicit caches, never production shared state.
        self.case_cache=case_cache if case_cache is not None else ({} if fetch else _CASE_INSIGHTS)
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
                if self.feature_parser:
                    description=visible_product_description(page,x)
                    if description:facts=self.feature_parser(description)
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
    def hub_titles(self,hub):
        host,_,folder,_=hub
        cache_key=("hub_titles",host)
        cached=_CACHE.get(cache_key) if not self.fetch else None
        if cached and time.monotonic()-cached[0]<86400:return cached[1]
        hub_url=f"https://{host}/home/{folder}/"
        raw=self.read(hub_url,2000000).decode("utf8","replace")
        page=Page();page.feed(raw)
        if page.restrictions():raise ValueError("Source processing restricted")
        parser=ResourceLinks();parser.feed(raw)
        result=[]
        seen=set()
        for href,label in parser.links:
            url=urljoin(hub_url,href);p=urlsplit(url)
            if p.scheme!="https" or p.hostname!=host or p.username or p.password or p.port not in (None,443) or p.query or p.fragment:continue
            if not re.fullmatch(r"/home/"+re.escape(folder)+r"/[a-zA-Z0-9-]+/?",p.path):continue
            if not label.strip() or url in seen:continue
            seen.add(url);result.append((url,label))
        if not self.fetch:_CACHE[cache_key]=(time.monotonic(),result)
        return result

    def prior_case_insights(self,identity,found):
        """Retain exact-app historical *derived* candidates during a transient
        source outage. A prior read is not a current read or live placement."""
        from pitch import specific_case_hook, strategic_case_hooks
        ident=identity.get("store_id")
        if not ident:return found
        key=(ident,alias(identity.get("app","")),alias(identity.get("publisher","")))
        now=time.monotonic()
        cached=self.case_cache.get(key)
        old=[c for c in cached[1] if now-c.get("_read_monotonic",cached[0])<_CASE_INSIGHTS_TTL] if cached else []
        # Respect changed permission or rate limits; only connection failures
        # support fallback to previously verified, public historical insights.
        issues=" ".join(self.errors).lower()
        transient=bool(re.search(r"timed out|timeout|connection reset|temporarily unavailable|http 50[234]",issues))
        restricted=bool(re.search(r"http (?:401|403|429)|restrict|robots.txt excludes|cooldown",issues))
        derived=[]
        for item in found:
            if not item.get("exact_app"):continue
            specific=specific_case_hook(item,identity["app"])
            candidates=([(specific,0)] if specific else [])+[(c[:4],c[4]) for c in strategic_case_hooks(item,identity["app"],identity)]
            if not candidates:continue
            # Keep derived facts/phrasing, not copied article body.
            clean={k:v for k,v in item.items() if k!="_text"}
            clean["precomputed_specifics"]=candidates
            clean["_read_monotonic"]=now
            derived.append(clean)
        if derived:
            known={c["source"] for c in derived}
            retained=derived+[c for c in old if transient and not restricted and c["source"] not in known]
            self.case_cache[key]=(now,retained[:3])
            if len(self.case_cache)>_CASE_INSIGHTS_MAX:
                self.case_cache.pop(min(self.case_cache,key=lambda k:self.case_cache[k][0]),None)
        if transient and not restricted and old:
            present={r["source"] for r in found}
            more=[]
            for c in old:
                if c["source"] in present:continue
                copy={k:v for k,v in c.items() if k!="_read_monotonic"}
                more.append(dict(copy,kind="Previously read "+str(c["kind"]).lower(),cached_historical_case=True,_text=""))
            return found+more
        return found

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
        names.append(corroborated_brand(identity))
        names=list(dict.fromkeys(n for n in names if len(n)>=5 or (n==app and 3<=len(n)<5)))
        found=[];article_attempts=0
        for hub in RESOURCE_HUBS:
            if found or article_attempts>=3 or self.calls>=10:break
            try:
                links=[u for u in self.resource_urls(hub) if any(short_lead_match(n,urlsplit(u).path.replace("-"," ")) for n in names)]
                if not links and self.calls<9:
                    # A case title on the official hub can name the target
                    # even if its URL is only a numeric or generic outcome.
                    links=[u for u,label in self.hub_titles(hub) if any(short_lead_match(n,label) for n in names)]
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
                            and re.search(r"\b(?:mediation|bidding|rewarded|interstitials?|native ads?|app.open|ad placements?|waterfall|banners?|MREC|render rate|ad refresh|ad request latency|supply path optimization)\b",body,re.I)):continue
                    d=page.meta.get("article:published_time","")[:10]
                    try:d=date.fromisoformat(d).isoformat() if d else ""
                    except ValueError:d=""
                    year_match=re.search(r"\b(?:publisher results|Ad Manager (?:reporting )?data|AdMob (?:reporting )?data)\s+(20[0-9]{2})\b",body,re.I)
                    result_year=int(year_match.group(1)) if year_match and 2000<=int(year_match.group(1))<=date.today().year else None
                    found.append({"source":url,"title":title,"scope":identity["app"],"exact_app":True,"date":d,"result_year":result_year,"kind":f"Historical {hub[3]} publisher case","partner_case":True,"monetization":True,"acquisition":False,"context_only":False,"read_mode":"page text","_text":body[:65000]})
                except (RuntimeError,ValueError,ET.ParseError,TypeError,URLError,TimeoutError,OSError) as e:self.errors.append(str(e)[:160])
        return self.prior_case_insights(identity,found)
