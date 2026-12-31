"""Bounded, source-backed app discovery through the sole Scout Net."""
import re, json, html, hashlib, email.utils
from urllib.parse import urlsplit,parse_qs
from datetime import datetime
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

STORE=re.compile(r"https://(?:play\.google\.com/store/apps/details\?[^\s\"'<>]+|apps\.apple\.com/[^\s\"'<>]+)")
SIGNAL=re.compile(r"\b(?:launch(?:ed|es)?|release(?:d|s)?|growth|growing|downloads|installs|ad monetization|advertising revenue|rewarded ads|programmatic|funding)\b",re.I)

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
    def __init__(self):super().__init__();self.links=[];self.text=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","nav","footer"}:self.skip+=1
        if tag=="a" and not self.skip:
            link=dict(attrs).get("href","")
            if store_key(link):self.links.append(link)
    def handle_endtag(self,tag):
        if tag in {"script","style","nav","footer"}:self.skip=max(0,self.skip-1)
    def handle_data(self,data):
        if not self.skip:self.text.append(data)

def exact_android(net,bundle):
    from public_google import Page
    url="https://play.google.com/store/apps/details?id="+bundle+"&hl=en"
    p=Page();p.feed(net.get(url))
    if p.restrictions():return None
    for x in p.structured:
        if not isinstance(x,dict) or x.get("@type")!="SoftwareApplication" or x.get("operatingSystem")!="ANDROID" or store_key(x.get("url",""))!=bundle:continue
        who=x.get("author",{})
        if not isinstance(who,dict) or not x.get("name") or not who.get("name"):continue
        first=re.split(r"\b(?:About this (?:app|game)|Data safety|Ratings and reviews|Similar apps|Similar games)\b"," ".join(p.visible)[:12000],maxsplit=1,flags=re.I)[0]
        if not re.search(r"\bcontains ads\b",first,re.I):return None
        return dict(app=x["name"],publisher=who["name"],source=url,ads_disclosed=True,website_links=[{"url":who["url"],"role":"website"}] if who.get("url") else [])
    return None

def exact_ios(net,ident,known):
    if not known or not known.get("ad_evidence"):return None
    data=json.loads(net.get("https://itunes.apple.com/lookup?id="+ident))
    results=[i for i in data.get("results",[]) if str(i.get("trackId"))==ident and store_key(i.get("trackViewUrl",""))==ident]
    if len(results)!=1:return None
    x=results[0]
    if x.get("artistName")!=known["company"] or not x.get("trackName"):return None
    return dict(app=x["trackName"],publisher=x["artistName"],source=x["trackViewUrl"],website_links=[{"role":"website","url":known["website"]}],ad_evidence=known["ad_evidence"])
def check(c,net,watch,clock,feed,core):
    url=feed.public_url(watch["url"])
    if not watch.get("approved"):raise ValueError("Reviewed official or industry RSS required")
    key="discover:"+hashlib.sha256(url.encode()).hexdigest()[:24]
    state=feed.get(c,"aux_attempts",{})
    if clock-state.get(key,0)<feed.DAY:return "not due"
    state[key]=clock;feed.put(c,"aux_attempts",state);c.commit()
    raw=net.get(url)
    if re.search(r"<!DOCTYPE|<!ENTITY",raw,re.I):raise ValueError("XML entities prohibited")
    tree=ET.fromstring(raw);items=tree.findall("./channel/item") or tree.findall("{http://www.w3.org/2005/Atom}entry")
    seen=set(feed.get(c,key,[]));added=[];reads=0;store_reads=0
    def field(e,k):
        x=e.find(k)
        if x is None:x=e.find("{http://www.w3.org/2005/Atom}"+k)
        return "" if x is None else (x.text or x.attrib.get("href") or "")
    for item in items[:40]:
        headline=field(item,"title");link=field(item,"link");date=field(item,"pubDate") or field(item,"published")
        if not headline or not SIGNAL.search(headline) or not date or not link or link in seen:continue
        try:
            try:day=email.utils.parsedate_to_datetime(date).date().isoformat()
            except (TypeError,ValueError):day=datetime.fromisoformat(date.replace("Z","+00:00")).date().isoformat()
            if not core.recent(day) or urlsplit(feed.public_url(link)).hostname!=urlsplit(url).hostname:continue
        except (TypeError,ValueError):continue
        if reads>=3 or store_reads>=3:break
        reads+=1
        try:
            body=Body();body.feed(net.get(link));text=" ".join(body.text)
            if not SIGNAL.search(text):continue
            for app_url in dict.fromkeys(body.links):
                if store_reads>=3:break
                ident=store_key(app_url)
                if not ident or feed.prospect_hold(c,(feed.apps(c).get(ident) or {}).get("company",""),ident,(feed.apps(c).get(ident) or {}).get("domain","")):continue
                store_reads+=1
                if ident.isdigit():
                    known=feed.apps(c).get(ident,{})
                    if not core.recent(known.get("ad_evidence_at","")):continue
                    i=exact_ios(net,ident,known)
                else:i=exact_android(net,ident)
                if not i or feed.prospect_hold(c,i.get("publisher",""),ident):continue
                if not re.search(r"(?<!\w)"+re.escape(i["app"])+r"(?!\w)",text,re.I):continue
                try:feed.add_app(c,i,ident)
                except ValueError:pass
                added.append(feed.make_card("Verified app discovery","Reviewed public source",i["publisher"],link,feed.stamp(clock),app=i["app"],bundle=ident,store=i["source"],event=day,publication_date=day,programmatic_evidence=i.get("ad_evidence") or i["source"],reason=headline[:160]+"; verified advertising evidence. DAU and traffic GEO remain unknown.",qualification="Research candidate"))
            seen.add(link)
        except (ValueError,TypeError,OSError):continue
    feed.append_cards(c,added);feed.put(c,key,sorted(seen)[-500:]);c.commit()
    return "checked: "+str(len(added))+" app research candidates"
