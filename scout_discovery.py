"""Bounded, source-backed app discovery through the sole Scout Net."""
import re, json, html, hashlib, email.utils, http.client
from urllib.parse import urlsplit,parse_qs
from datetime import datetime, date
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

STORE=re.compile(r"https://(?:play\.google\.com/store/apps/details\?[^\s\"'<>]+|apps\.apple\.com/[^\s\"'<>]+)")
SIGNAL=re.compile(r"\b(?:launch(?:ed|es)?|release(?:d|s)?|growth|growing|grown|grew|downloads|installs|ad monetization|advertising revenue|rewarded ads|programmatic|funding)\b",re.I)

def store_key(url):
    u=urlsplit(html.unescape(url))
    if u.scheme!="https" or u.username or u.password:return None
    if u.hostname=="play.google.com" and u.path=="/store/apps/details":
        ids=parse_qs(u.query).get("id",[])
        if len(ids)==1 and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+",ids[0]):return ids[0]
    if u.hostname=="apps.apple.com":
        m=re.search(r"/id(\d{5,15})/?$",u.path)
        if m:return m[1]
    return None

class Body(HTMLParser):
    # Prefer article/main content to navigational/related-product links.
    BLOCKS={"p","h1","h2","h3","div","li","section","br"}
    SKIP={"script","style","nav","footer","aside","noscript"}
    def __init__(self):
        super().__init__();self.links=[];self.text=[];self.skip=0
        self.inside=0;self.has_main=False;self.main_links=[];self.main_text=[];self.restricted=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="meta" and a.get("name","").lower() in {"robots","tapmindscout"} and re.search(r"\b(?:noai|noarchive)\b",a.get("content",""),re.I):self.restricted=True
        if tag in self.SKIP:self.skip+=1
        if self.skip:return
        if tag in {"article","main"}:self.inside+=1;self.has_main=True
        if tag in self.BLOCKS:self.handle_data("\n")
        if tag=="a":
            link=a.get("href","")
            if store_key(link):
                self.links.append(link)
                if self.inside:self.main_links.append(link)
    def handle_endtag(self,tag):
        if tag in self.SKIP:self.skip=max(0,self.skip-1);return
        if self.skip:return
        if tag in self.BLOCKS:self.handle_data("\n")
        if tag in {"article","main"}:self.inside=max(0,self.inside-1)
    def handle_data(self,data):
        if not self.skip:
            self.text.append(data)
            if self.inside:self.main_text.append(data)
    def content(self):
        return (" ".join(self.main_text if self.has_main else self.text),
                self.main_links if self.has_main else self.links)

def app_pattern(app):
    # Do not treat a named sequel/edition or longer branded title as the
    # base product. The exact listing link alone does not resolve this.
    title=re.escape(" ".join(str(app).split()))
    return r"(?<!\w)"+title+r"(?!\w|\s*(?:[-:–—]\s*)?(?:[0-9]+|ii|iii|iv|pro|lite|premium|plus|sequel|remastered|classic|anniversary|edition)\b)"

# A publication can be recent while the event it discusses is historical.
HISTORICAL=r"\b(?:previously|formerly|historically|years? ago|back in|at launch|since launch|last year|prior year|previous year|last fiscal year|past calendar year|last calendar year|in its first year)\b"

# Explicit, complete calendar dates can remain fresh across New Year's Day.
# Do not accept ambiguous numeric locale dates, year-only references to prior
# years, or an event later than publication. All explicit dates must fit the
# same recency window: a recent report about old growth is still old.
MONTHS = r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
EXACT_DATE = re.compile(
    rf"(?<![\w/-])(?:"
    rf"(?P<iy>20[0-9]{{2}})-(?P<im>[0-9]{{2}})-(?P<id>[0-9]{{2}})"
    rf"|(?P<month>{MONTHS})\.?\s+(?P<md>[0-9]{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<my>20[0-9]{{2}})"
    rf"|(?P<dm>[0-9]{{1,2}})(?:st|nd|rd|th)?\s+(?P<month2>{MONTHS})\.?[,]?\s+(?P<dy>20[0-9]{{2}})"
    rf")(?![\w/-])", re.I)

def explicit_event_dates(text):
    for match in EXACT_DATE.finditer(text):
        if match["iy"]:
            yield date(int(match["iy"]),int(match["im"]),int(match["id"]))
        else:
            month=(match["month"] or match["month2"])[:3].lower()
            number="jan feb mar apr may jun jul aug sep oct nov dec".split().index(month)+1
            yield date(int(match["my"] or match["dy"]),number,int(match["md"] or match["dm"]))

def fresh_event_dates(text, day, as_of=None):
    if not day:return True
    try:
        published=date.fromisoformat(day[:10])
        checked=date.fromisoformat((as_of or day)[:10])
        for event in explicit_event_dates(text):
            if event>published or not 0<=(checked-event).days<=30:return False
        remainder=EXACT_DATE.sub("",text)
        # Unsupported date formats are held instead of guessing month/day.
        if re.search(r"\b(?:[0-9]{1,2}[/.-][0-9]{1,2}[/.-]20[0-9]{2}|20[0-9]{2}[/.-][0-9]{1,2}[/.-][0-9]{1,2})\b",remainder):return False
        return not any(int(y)!=published.year for y in re.findall(r"\b20[0-9]{2}\b",remainder))
    except (TypeError, ValueError):return False

def scoped_details(text,app,day="",as_of=None):
    # A random store link and an unrelated growth/funding headline are
    # insufficient: the event wording and exact app must be locally bound.
    # Never promote prospective, negated, or comparison-only claims.
    name=app_pattern(app)
    association=""; dates=[]
    for sentence in re.split(r"[.!?](?=\s+[A-Z]|$)|[\r\n]+",str(text)):
        sentence=" ".join(sentence.split())
        m=re.search(name,sentence,re.I)
        if not m or re.search(HISTORICAL,sentence,re.I):continue
        if not fresh_event_dates(sentence,day,as_of):continue
        for signal in SIGNAL.finditer(sentence):
            lo=min(m.start(),signal.start());hi=max(m.end(),signal.end())
            if hi-lo>180:continue
            if re.search(r"\b(?:will|plans? to|hopes? to|aims? to|could|might|not|never|unrelated|similar (?:app|game)|for example|competitors?|rivals?|versus|compared (?:with|to))\b",sentence,re.I):continue
            association=association or signal.group(0).lower()
            if day:dates.extend(explicit_event_dates(sentence))
            break
    # Earliest accepted explicit date is the conservative limit for this card.
    return association,min(dates).isoformat() if dates else ""

def scoped_signal(text,app,day="",as_of=None):
    return scoped_details(text,app,day,as_of)[0]

def discovery_event(text,app,day,as_of=None):
    """Classify narrowly evidenced, app-scoped article events without
    inferring DAU, ad revenue, present setup or fresh adoption from them."""
    name=app_pattern(app)
    neg=r"\b(?:will|plans? to|hopes? to|aims? to|could|might|not|never|similar (?:app|game)|competitors?|rivals?|versus|compared (?:with|to)|target|forecast|expected|projected|previously|formerly|years? ago|back in|at launch|since launch|historically)\b"
    metric=r"(?:monthly active users|daily active users|active users|MAU|DAU|downloads|installs)"
    verb=r"(?:grew|increased|rose|jumped|surged|expanded)"
    percent=r"([0-9]+(?:\.[0-9]+)?)\s*(?:%|percent)"
    dated_growth=False; launch=False
    for raw in re.split(r"[.!?](?=\s+[A-Z]|$)|[\r\n]+",str(text)):
        line=" ".join(raw.split())
        if not re.search(name,line,re.I) or re.search(neg,line,re.I) or re.search(HISTORICAL,line,re.I):continue
        # Recent source date does not make an explicitly older event recent.
        if not fresh_event_dates(line,day,as_of):continue
        # App itself must own the metric and change; avoid passing on
        # another app's or portfolio-wide metric merely in the same sentence.
        growth=rf"{name}(?:['’]s)?\s+(?:reported\s+|saw\s+)?{metric}\s+(?:have\s+|has\s+)?{verb}\s+(?:by\s+)?{percent}(?![\w.])"
        growth2=rf"{name}\s+(?:has\s+)?{verb}\s+(?:its\s+)?{metric}\s+(?:by\s+)?{percent}(?![\w.])"
        m=re.search(growth,line,re.I) or re.search(growth2,line,re.I)
        if m and float(m.group(1))>0:dated_growth=True
        if re.search(rf"{name}\s+(?:has\s+(?:just\s+)?|was\s+|officially\s+|just\s+)?(?:launched|launches|released)(?!\w)(?!\s+(?:a|an|its|the|new|an?\s+update)\b)",line,re.I):
            launch=True
    if dated_growth:return "reported_numeric_growth"
    if launch:return "reported_launch"
    return ""

def exact_android(net,bundle):
    from public_google import Page
    url="https://play.google.com/store/apps/details?id="+bundle+"&hl=en"
    p=Page();p.feed(net.get(url))
    if p.restrictions():raise ValueError("Store listing restrictions")
    for x in p.structured:
        if not isinstance(x,dict) or x.get("@type")!="SoftwareApplication" or x.get("operatingSystem")!="ANDROID" or store_key(x.get("url",""))!=bundle:continue
        who=x.get("author",{})
        if not isinstance(who,dict) or not x.get("name") or not who.get("name"):continue
        from store_disclosure import store_badges
        if not store_badges(" ".join(p.visible))["ads_disclosed"]:return None
        return dict(app=x["name"],publisher=who["name"],source=url,ads_disclosed=True,website_links=[{"url":who["url"],"role":"website"}] if who.get("url") else [])
    raise ValueError("No exact current Android listing identity")

def exact_ios(net,ident,known):
    if not known or not known.get("ad_evidence"):return None
    data=json.loads(net.get("https://itunes.apple.com/lookup?id="+ident))
    results=[i for i in data.get("results",[]) if str(i.get("trackId"))==ident and store_key(i.get("trackViewUrl",""))==ident]
    if len(results)!=1:return None
    x=results[0]
    if x.get("artistName")!=known["company"] or not x.get("trackName"):return None
    return dict(app=x["trackName"],publisher=x["artistName"],source=x["trackViewUrl"],website_links=[{"role":"website","url":known["website"]}],ad_evidence=known["ad_evidence"])
PROGRESS="discovery_progress_v1"
ARTICLE_LIMIT=40
LINK_LIMIT=100

def check(c,net,watch,clock,feed,core):
    """Resume bounded article/store validation; never mark an incomplete
    article reviewed or claim complete coverage on failed reads."""
    url=feed.public_url(watch["url"])
    if not watch.get("approved"):raise ValueError("Reviewed official or industry RSS required")
    key="discover:"+hashlib.sha256(url.encode()).hexdigest()[:24]
    state=feed.get(c,"aux_attempts",{})
    if clock-state.get(key,0)<feed.DAY:return "not due"
    histories=state.get(PROGRESS,{})
    if not isinstance(histories,dict):raise ValueError("Invalid discovery progress")
    allowed={key}|{"discover:"+hashlib.sha256(w["url"].encode()).hexdigest()[:24] for w in feed.get(c,"discovery_watches",[]) if w.get("approved")}
    histories={k:v for k,v in histories.items() if k in allowed}
    progress=histories.get(key,{})
    if not isinstance(progress,dict) or len(progress)>ARTICLE_LIMIT:raise ValueError("Invalid discovery progress")
    for digest,record in progress.items():
        if (not re.fullmatch(r"[a-f0-9]{64}",digest) or not isinstance(record,dict)
                or type(record.get("at")) not in (int,float) or not 0<record["at"]<=clock
                or not isinstance(record.get("ids"),list) or len(record["ids"])>LINK_LIMIT
                or any(not isinstance(i,str) or not re.fullmatch(r"(?:[0-9]{5,15}|[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)",i) for i in record["ids"])
                or not isinstance(record.get("waiting_ios",[]),list) or len(record.get("waiting_ios",[]))>LINK_LIMIT
                or any(not isinstance(i,str) or not re.fullmatch(r"[0-9]{5,15}",i) for i in record.get("waiting_ios",[]))):
            raise ValueError("Invalid discovery progress")
    state[key]=clock;feed.put(c,"aux_attempts",state);c.commit()
    raw=net.get(url)
    if re.search(r"<!DOCTYPE|<!ENTITY",raw,re.I):raise ValueError("XML entities prohibited")
    tree=ET.fromstring(raw)
    if tree.tag=="rss" and tree.find("./channel") is not None:items=tree.findall("./channel/item")
    elif tree.tag=="{http://www.w3.org/2005/Atom}feed":items=tree.findall("{http://www.w3.org/2005/Atom}entry")
    else:raise ValueError("Invalid RSS or Atom feed")
    seen=set(feed.get(c,key,[]));added=[];reads=0;store_reads=0
    result={"checked":[url],"failed":[],"deferred":[]}
    def field(e,k):
        x=e.find(k)
        if x is None:x=e.find("{http://www.w3.org/2005/Atom}"+k)
        return "" if x is None else (x.text or x.attrib.get("href") or "")
    candidates={}
    for item in items[:ARTICLE_LIMIT]:
        headline=field(item,"title");link=field(item,"link");date=field(item,"pubDate") or field(item,"published")
        if not headline or not SIGNAL.search(headline) or not date or not link or link in seen:continue
        try:
            try:day=email.utils.parsedate_to_datetime(date).date().isoformat()
            except (TypeError,ValueError):day=datetime.fromisoformat(date.replace("Z","+00:00")).date().isoformat()
            if not core.recent(day) or urlsplit(feed.public_url(link)).hostname!=urlsplit(url).hostname:continue
        except (TypeError,ValueError):continue
        candidates.setdefault(link,(headline,day,hashlib.sha256(link.encode()).hexdigest()))
    present={item[2] for item in candidates.values()}
    progress={k:v for k,v in progress.items() if k in present}
    # Oldest attempted first: a single broken article must not starve all
    # other articles on each future daily scan.
    # Unknown iOS ad support is not a negative finding. Keep only the exact
    # store ID until the operator or another verified lane establishes recent
    # ad evidence. No extra reads of waiting-only articles while it is absent.
    def ios_ready(ident):
        known=feed.apps(c).get(ident,{})
        return bool(known.get("ad_evidence") and core.recent(known.get("ad_evidence_at","")))
    stop=False
    for link,(headline,day,digest) in sorted(candidates.items(),key=lambda x:progress.get(x[1][2],{}).get("at",0)):
        if stop or reads>=3 or store_reads>=3:
            result["deferred"].append(link);continue
        waiting=progress.get(digest,{}).get("waiting_ios",[])
        if waiting and not any(ios_ready(ident) for ident in waiting):
            result["deferred"].append(link);continue
        reads+=1
        prior=progress.setdefault(digest,{"at":clock,"ids":[]})
        prior["at"]=clock
        checked=set(prior["ids"])
        waiting_ios=set()
        try:
            body=Body();body.feed(net.get(link))
            if body.restricted:raise ValueError("Article restrictions")
            text,links=body.content()
        except (ValueError,TypeError,OSError,http.client.HTTPException):
            result["failed"].append(link);stop=True;continue
        result["checked"].append(link)
        if not SIGNAL.search(text):
            seen.add(link);progress.pop(digest,None);continue
        identities=list(dict.fromkeys(i for i in (store_key(v) for v in links) if i))
        if len(identities)>LINK_LIMIT:
            # An unbounded portfolio index is not an exact article signal.
            result["failed"].append(link);continue
        for ident in identities:
            if ident in checked:continue
            known=feed.apps(c).get(ident,{})
            if feed.prospect_hold(c,known.get("company",""),ident,known.get("domain","")):
                checked.add(ident);continue
            if ident.isdigit() and not ios_ready(ident):
                # Do not permanently mark the article or this exact ID seen:
                # it may later get independent registered advertising proof.
                waiting_ios.add(ident);continue
            if store_reads>=3:
                result["deferred"].append(link);break
            store_reads+=1
            try:
                i=exact_ios(net,ident,known) if ident.isdigit() else exact_android(net,ident)
            except (ValueError,TypeError,OSError,http.client.HTTPException):
                result["failed"].append(link);stop=True;break
            checked.add(ident)
            if not i or feed.prospect_hold(c,i.get("publisher",""),ident):continue
            association,event_date=scoped_details(text,i["app"],day,core.now()[:10])
            if not association:continue
            try:feed.add_app(c,i,ident)
            except ValueError:pass
            discovery=discovery_event(text,i["app"],day,core.now()[:10])
            stronger={"reported_numeric_growth":"Dated article reports an explicit relative increase in this app’s users/downloads/installs; not verified DAU or ad traffic.",
                      "reported_launch":"Dated article reports this app launched; not independent proof of launch date or audience."}.get(discovery)
            reason=stronger or f"Article associates {i['app']} with {association} language."
            added.append(feed.make_card("Verified app discovery","Reviewed public source",i["publisher"],link,feed.stamp(clock),app=i["app"],bundle=ident,store=i["source"],event=day,publication_date=day,signal_event_date=event_date,programmatic_evidence=i.get("ad_evidence") or i["source"],discovery_event=discovery,
                reason=reason+" Exact store advertising evidence. Verify the commercial opportunity, DAU and traffic GEO before outreach.",qualification="Research candidate"))
        if set(identities)<=checked:
            seen.add(link);progress.pop(digest,None)
        else:
            prior["ids"]=sorted(checked)
            # Only skip the article entirely if its remaining exact links
            # are all waiting for ad evidence (not unfinished store checks).
            if set(identities)-checked==waiting_ios and waiting_ios:
                prior["waiting_ios"]=sorted(waiting_ios)
                if link not in result["deferred"]:result["deferred"].append(link)
            else:prior.pop("waiting_ios",None)
    histories[key]=progress
    # Re-read aux state in case the shared network ledger updated it.
    state=feed.get(c,"aux_attempts",{});state[PROGRESS]=histories
    feed.append_cards(c,added);feed.put(c,key,sorted(seen)[-500:]);feed.put(c,"aux_attempts",state);c.commit()
    return {**result,"candidates":len(added)}
